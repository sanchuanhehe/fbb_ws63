#include "ws63_service_timing.h"
#include "ws63_native_llcp.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static uint64_t now=1000000;
static unsigned queries,legacy_reads,publications;
static audio_result query_result,group_result,publish_result;
static audio_radio_task_sample sample;
static ws63_native_tx_window installed;
#ifdef WS63_COLLECT_CUTOVER_TEST
static uint64_t cutover_native_group=5;
#endif
uint64_t uapi_tcxo_get_us(void) { return now; }
audio_result ws63_native_llcp_task_clock(uint16_t acb,uint32_t gen,ws63_radio_task_sample *out)
{ assert(acb==2 && gen==7);++legacy_reads;*out=sample;return AUDIO_OK; }
audio_result ws63_native_llcp_controller_clock(uint16_t acb,uint32_t gen,
    audio_radio_task_sample *out,ws63_controller_clock_trace *t)
{
    assert(acb==2);++queries;
    *t=(ws63_controller_clock_trace){.now_us=now,.reason=WS63_CC_REFERENCE};
    if(gen!=7)return AUDIO_E_STALE;
    if(query_result!=AUDIO_OK)return query_result;
    t->reason=WS63_CC_AGE;
    if(now<sample.after_us || now-sample.after_us>15000)return AUDIO_E_STALE;
    *out=sample;
    *t=(ws63_controller_clock_trace){.now_us=now,.before_us=sample.before_us,.after_us=sample.after_us,
        .reference_sequence=4,.current_reference=4,.sequence=3,.seen=3,.stored=3,
        .local_tick=sample.local_tick,.reason=WS63_CC_OK,.valid=1};
    return AUDIO_OK;
}
audio_result ws63_native_tx_current_group(uint16_t h,uint32_t gen,ws63_native_tx_group_reference *out)
{ assert(h==3 && gen);if(group_result!=AUDIO_OK)return group_result;
#ifdef WS63_COLLECT_CUTOVER_TEST
  *out=(ws63_native_tx_group_reference){cutover_native_group,now-5000,80};
#else
  *out=(ws63_native_tx_group_reference){5,now-5000,80};
#endif
  return AUDIO_OK; }
audio_result ws63_native_tx_submit_window(uint16_t h,uint32_t gen,uint32_t ticket,
    const uint8_t *data,uint16_t n,uint32_t stream,uint64_t generated,uint64_t deadline,const ws63_native_tx_window *w)
{
    assert(h==3 && gen==7 && ticket && data && n==1440 && stream==19 && generated<now && deadline>now);
    assert(w->bounded && w->after_us<now && now<=w->through_us);++publications;
    if(publish_result!=AUDIO_OK)return publish_result;
    installed=*w;return AUDIO_OK;
}
int main(void)
{
    const audio_iob_wire wire={.instant=1000,.group_interval=80,.first_period_us=10000,.second_period_us=10000,
        .first_sdu=1440,.second_sdu=1440,.first_pdu=1447,.second_pdu=1447,.first_new_packets=1,
        .second_new_packets=1,.first_flush=1,.second_flush=1,.anchor_delay_us=8000,.reference_delay_us=6000};
    sample=(audio_radio_task_sample){.reference={.generation=7,.sequence=4,.remote_tick=1288,.local_tick=1288,
        .observed_us=989000,.interval_ticks=80},.remote={1288,0},.local_tick=1288,.before_us=989995,.after_us=989999};
    static uint8_t data[1440];static ws63_service_timing s;
    for(unsigned first=0;first<2;first++) {
        memset(&s,0,sizeof(s));s.source_generation=19;
        unsigned old=legacy_reads,pub=publications;
        assert(ws63_service_timing_submit(&s,2,3,7,&wire,first,0,19,55,data,1440,now-100,now+100000)==AUDIO_OK);
        assert(legacy_reads==old && publications==pub+1 && installed.counter==5 &&
            installed.after_us==998000 && installed.through_us==1002869);
        assert(s.tx_used==1 && s.tx[0].clock.before_us<now-100 && s.tx[0].controller.sequence==3 &&
            s.tx[0].controller.reference_sequence==4 && s.tx[0].controller_result==AUDIO_OK);
        assert(ws63_service_timing_project(&s,2,7,(audio_radio_instant){1400,0})==AUDIO_OK &&
            s.projected.earliest_us==1003869 && s.projected.latest_us==1004000 && legacy_reads==old);
        const audio_result failures[]={AUDIO_E_BUSY,AUDIO_E_STALE,AUDIO_E_STATE,AUDIO_E_CONTEXT};
        audio_radio_task_sample saved=s.clock;audio_radio_task_window projected=s.projected;
        pub=publications;
        for(unsigned i=0;i<4;i++) {
            query_result=failures[i];
            assert(ws63_service_timing_submit(&s,2,3,7,&wire,first,0,19,56+i,data,1440,now-100,now+100000)==query_result);
            assert(ws63_service_timing_project(&s,2,7,(audio_radio_instant){1400,0})==query_result);
            assert(!memcmp(&saved,&s.clock,sizeof(saved)) && !memcmp(&projected,&s.projected,sizeof(projected)));
            assert(s.rejection[i].stage==WS63_REJECT_CLOCK && s.rejection[i].flags==1 &&
                s.rejection[i].raw_result==query_result && s.rejection[i].controller.result==query_result);
            assert(!s.rejection[i].clock_capture.valid); /* no synthetic Host transaction */
        }
        assert(legacy_reads==old && publications==pub);
        query_result=AUDIO_OK;unsigned q=queries;
        group_result=AUDIO_E_STALE;
        assert(ws63_service_timing_submit(&s,2,3,7,&wire,first,0,19,60,data,1440,now-100,now+100000)==AUDIO_E_STALE && queries==q);
        group_result=AUDIO_OK;
        now=sample.after_us+15000;
        assert(ws63_service_timing_project(&s,2,7,(audio_radio_instant){1400,0})==AUDIO_OK);
        ++now;assert(ws63_service_timing_project(&s,2,7,(audio_radio_instant){1400,0})==AUDIO_E_STALE);
        now=1000000;publish_result=AUDIO_E_NO_CREDIT;
        assert(ws63_service_timing_submit(&s,2,3,7,&wire,first,0,19,61,data,1440,now-100,now+100000)==AUDIO_E_NO_CREDIT);
        publish_result=AUDIO_OK;
        assert(s.tx[0].controller.sequence==3 && s.tx[0].controller.reason==WS63_CC_OK); /* held by value */
        s.busy=1;q=queries;
        assert(ws63_service_timing_project(&s,2,7,(audio_radio_instant){1400,0})==AUDIO_E_CONTEXT && queries==q);
        s.busy=0;
        uint64_t origin=0,producer=0;
        assert(ws63_service_timing_origin(&s,2,3,7,&wire,first,0,&origin,&producer)==AUDIO_OK && legacy_reads==old+1);
    }
    puts("Controller provider MODEL: async timestamps, no data-plane Host latch/fallback, old origin, rejection and credit semantics preserved");
    return 0;
}
