#include "ws63_service_timing.h"
#include "ws63_native_llcp.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static uint64_t now=1000000;
static unsigned queries,host_reads,publications;
static audio_result copy_result,host_result,group_result,publish_result;
static unsigned reason;
static uint64_t host_delay;
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
static uint64_t copy_delay,local_deadline=1100000;
#endif
static audio_radio_task_sample sample;
static ws63_native_tx_window installed;
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
static unsigned retained_mode;
#endif
uint64_t uapi_tcxo_get_us(void){return now;}
audio_result ws63_native_llcp_task_clock(uint16_t acb,uint32_t gen,ws63_radio_task_sample *out)
{ assert(acb==2 && gen==7);++host_reads;now+=host_delay;if(host_result==AUDIO_OK)*out=sample;return host_result; }
static audio_result controller_clock_fixture(uint16_t acb,uint32_t gen,audio_radio_task_sample *out,ws63_controller_clock_trace *t)
{
    assert(acb==2 && gen==7);++queries;
    *t=(ws63_controller_clock_trace){.now_us=now,.reason=(uint8_t)reason};
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
    now+=copy_delay;
#endif
    if(copy_result==AUDIO_OK){*out=sample;t->valid=1;t->reason=0;t->before_us=sample.before_us;t->after_us=sample.after_us;}
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
    t->retained_after_span=(uint8_t)retained_mode;
    if(retained_mode && t->valid) {
        t->retained_consistent=1;t->sequence=3;t->reference_sequence=t->current_reference=4;t->local_tick=sample.local_tick;
        t->rejected=(ws63_controller_pair_reject){.before_us=now-5000,.after_us=now-1000,
            .coarse=sample.local_tick+56u,.sequence=3,.seen=4,.condition=WS63_PAIR_SPAN};
    }
#endif
    return copy_result;
}
#if !defined(WS63_AUDIO_PCM_RX_LAST_GOOD) || defined(WS63_AUDIO_PCM_TX_CLOCK_FALLBACK)
audio_result ws63_native_llcp_controller_clock(uint16_t acb,uint32_t gen,audio_radio_task_sample *out,ws63_controller_clock_trace *t)
{
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
    assert(!retained_mode);
#endif
    return controller_clock_fixture(acb,gen,out,t);
}
#endif
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
audio_result ws63_native_llcp_rx_controller_clock(uint16_t acb,uint32_t gen,audio_radio_task_sample *out,ws63_controller_clock_trace *t)
{ return controller_clock_fixture(acb,gen,out,t); }
#endif
audio_result ws63_native_tx_current_group(uint16_t h,uint32_t g,ws63_native_tx_group_reference *out)
{assert(h==3 && g);if(group_result!=AUDIO_OK)return group_result;*out=(ws63_native_tx_group_reference){5,now-5000,80};return AUDIO_OK;}
audio_result ws63_native_tx_submit_window(uint16_t h,uint32_t g,uint32_t ticket,const uint8_t *data,uint16_t n,uint32_t stream,uint64_t generated,uint64_t deadline,const ws63_native_tx_window *w)
{assert(h==3 && g==7 && ticket && data && n==320 && stream==19 && generated<=now && deadline>now);++publications;if(publish_result!=AUDIO_OK)return publish_result;installed=*w;return AUDIO_OK;}
static const audio_iob_wire wire={.instant=1000,.group_interval=80,.first_period_us=10000,.second_period_us=10000,
    .first_sdu=320,.second_sdu=320,.first_pdu=323,.second_pdu=323,.first_new_packets=1,.second_new_packets=1,
    .first_flush=1,.second_flush=1,.anchor_delay_us=8000,.reference_delay_us=6000};
static uint8_t data[320];
static audio_result submit(ws63_service_timing *s,unsigned first,uint32_t ticket)
{return ws63_service_timing_submit(s,2,3,7,&wire,first,0,19,ticket,data,320,999900,
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
    local_deadline
#else
    1100000
#endif
    );}
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
static audio_result publish_owned(void *owner,const ws63_native_tx_pair_window *w)
{
    const audio_iob_sdu_receipt *receipt=owner;
    assert(w->received_before_us==receipt->before_us && w->received_after_us==receipt->after_us);
    ++publications;installed=w->target;
    return publish_result;
}
int main(void)
{
    static ws63_service_timing s;
    const audio_iob_sdu_receipt receipt={999995,1000000};
    sample=(audio_radio_task_sample){.reference={.generation=7,.sequence=4,.remote_tick=1288,.local_tick=1288,
        .observed_us=989000,.interval_ticks=80},.remote={1288,0},.local_tick=1288,.before_us=989995,.after_us=989999};
    s.borrowed_receipt=&receipt;s.borrowed_publish=publish_owned;s.borrowed_publish_user=(void *)&receipt;
    assert(submit(&s,0,10)==AUDIO_OK && host_reads==1 && !queries && publications==1);
    ws63_native_tx_window original=installed;
    host_result=AUDIO_E_TIMEOUT;
    assert(submit(&s,1,11)==AUDIO_E_CLOCK_SAMPLE && host_reads==2 && !queries && publications==1);
    assert(submit(&s,0,12)==AUDIO_OK && host_reads==3 && queries==1 && publications==2);
    assert(installed.counter==original.counter && installed.after_us==original.after_us &&
        installed.through_us==original.through_us && s.tx_clock_fallback.first_counter==installed.counter);
    assert(s.tx_clock_fallback.first_ticket==12 && s.tx_clock_fallback.first_stream==19);
    copy_result=AUDIO_E_STALE;reason=WS63_CC_REFERENCE;
    assert(submit(&s,0,13)==AUDIO_E_CLOCK_SAMPLE && host_reads==4 && queries==2 && publications==2);
    host_result=AUDIO_E_BUSY;
    assert(submit(&s,0,14)==AUDIO_E_BUSY && host_reads==5 && queries==2 && publications==2);
    host_result=AUDIO_E_TIMEOUT;copy_result=AUDIO_OK;copy_delay=10000;
    assert(submit(&s,0,15)==AUDIO_E_TIMEOUT && queries==3 && publications==2 && s.receipt_clock_late==1);
    now=1000000;copy_delay=5000;local_deadline=1001000;
    assert(submit(&s,0,16)==AUDIO_E_TIMEOUT && queries==4 && publications==2);
    assert(submit(&s,0,17)==AUDIO_E_TIMEOUT && queries==4 && publications==2);
    now=1000000;copy_delay=0;local_deadline=1100000;publish_result=AUDIO_E_NO_CREDIT;
    assert(submit(&s,0,18)==AUDIO_E_NO_CREDIT && queries==5 && publications==3);
    unsigned offered=host_reads;
    s.borrowed_receipt=NULL;s.borrowed_publish=NULL;s.borrowed_publish_user=NULL;
    assert(submit(&s,0,19)==AUDIO_E_CLOCK_SAMPLE && host_reads==offered+1 && queries==5 && publications==3);
    assert(s.tx_clock_fallback.attempted==5 && s.tx_clock_fallback.usable==3 &&
        s.tx_clock_fallback.published==1 && !s.tx_clock_fallback.saturated);
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
    ws63_rx_clock_identity id={.stream=19,.counter=5};
    retained_mode=1;
    assert(ws63_service_timing_project_rx(&s,2,7,(audio_radio_instant){1400,0},&id)==AUDIO_OK);
    assert(s.rx_retention.considered==1 && s.rx_retention.usable==1 && s.tx_clock_fallback.attempted==5);
#endif
    puts("Actual C T-side timeout fallback retains receipt, window and one publication. Clock and native owners are fixtures.");
}
#elif !defined(WS63_AUDIO_PCM_RX_LAST_GOOD)
int main(void)
{
    sample=(audio_radio_task_sample){.reference={.generation=7,.sequence=4,.remote_tick=1288,.local_tick=1288,
        .observed_us=989000,.interval_ticks=80},.remote={1288,0},.local_tick=1288,.before_us=989995,.after_us=989999};
    for(unsigned first=0;first<2;first++) {
        static ws63_service_timing s;memset(&s,0,sizeof(s));s.source_generation=19;now=1000000;
        copy_result=host_result=group_result=publish_result=AUDIO_OK;reason=0;host_delay=0;
        unsigned old=host_reads;
        assert(submit(&s,first,10)==AUDIO_OK && host_reads==old && installed.counter==5);
        assert(s.tx[0].tx_clock.route==WS63_TX_CLOCK_COPY && s.tx[0].receipt.after_us==1000000);
        const unsigned misses[]={WS63_CC_EMPTY,WS63_CC_PAIR,WS63_CC_REFERENCE,WS63_CC_AGE};
        for(unsigned i=0;i<4;i++) {
            reason=misses[i];copy_result=i<2?AUDIO_E_BUSY:AUDIO_E_STALE;
            assert(submit(&s,first,11+i)==AUDIO_OK && host_reads==++old && installed.counter==5);
            assert(s.tx_clock.route==WS63_TX_CLOCK_HOST && s.tx_clock.copy_result==copy_result && !s.tx_clock.host_result);
        }
        /* Valid copy bypasses a failing Host getter. Ordinary miss preserves
         * Host failure, original receipt/target and TIMEOUT classification. */
        host_result=AUDIO_E_TIMEOUT;copy_result=AUDIO_OK;
        assert(submit(&s,first,20)==AUDIO_OK && host_reads==old);
        copy_result=AUDIO_E_STALE;reason=WS63_CC_REFERENCE;
        unsigned pub=publications;
        assert(submit(&s,first,21)==AUDIO_E_CLOCK_SAMPLE && host_reads==++old && publications==pub && s.rejection[0].raw_result==AUDIO_E_TIMEOUT);
        host_result=AUDIO_OK;host_delay=10000;
        assert(submit(&s,first,22)==AUDIO_E_TIMEOUT && host_reads==++old && publications==pub && s.receipt_clock_late==1 && s.rejection[1].target==5 && s.rejection[1].receipt.after_us==1000000);
        host_delay=0;now=1000000;
        const audio_result hard[]={AUDIO_E_CONTEXT,AUDIO_E_STATE,AUDIO_E_ARGUMENT,AUDIO_E_STALE,AUDIO_E_BUSY};
        const unsigned hard_reason[]={WS63_CC_ADMISSION,WS63_CC_ADMISSION,WS63_CC_ADMISSION,WS63_CC_PROJECT,WS63_CC_REFERENCE};
        for(unsigned i=0;i<5;i++) {
            copy_result=hard[i];reason=hard_reason[i];audio_radio_task_sample saved=s.clock;
            assert(submit(&s,first,30+i)==copy_result && host_reads==old && publications==pub && s.tx_clock.route==WS63_TX_CLOCK_BLOCKED);
            assert(!memcmp(&saved,&s.clock,sizeof(saved)));
        }
        group_result=AUDIO_E_STALE;unsigned q=queries;
        assert(submit(&s,first,40)==AUDIO_E_STALE && queries==q && s.tx_clock.route==WS63_TX_CLOCK_NONE);
        group_result=AUDIO_OK;copy_result=AUDIO_OK;reason=0;publish_result=AUDIO_E_NO_CREDIT;
        assert(submit(&s,first,41)==AUDIO_E_NO_CREDIT && publications==pub+1 && installed.counter==5);
        publish_result=AUDIO_OK;
        uint64_t origin,producer;
        assert(ws63_service_timing_origin(&s,2,3,7,&wire,first,0,&origin,&producer)==AUDIO_OK && host_reads==++old);
        ws63_rx_clock_identity id={.stream=19};copy_result=AUDIO_E_BUSY;reason=WS63_CC_PAIR;
        assert(ws63_service_timing_project_rx(&s,2,7,(audio_radio_instant){1400,0},&id)==AUDIO_E_BUSY && host_reads==old);
        q=queries;s.busy=1;assert(submit(&s,first,42)==AUDIO_E_CONTEXT && queries==q);s.busy=0;
        assert(s.tx_clock_calls==s.tx_clock_routes[1]+s.tx_clock_routes[2]+s.tx_clock_routes[3] && s.tx_clock_host_failed==1);
    }
    puts("Actual C TX-only copy route: same immutable receipt/window, bounded original fallback on ordinary misses only; RX fail-closed/origin Host unchanged. Native clock/transport/retirement are fixtures.");
}
#else
int main(void)
{
    static ws63_service_timing s;s.source_generation=19;
    sample=(audio_radio_task_sample){.reference={.generation=7,.sequence=4,.remote_tick=1288,.local_tick=1288,
        .observed_us=989000,.interval_ticks=80},.remote={1288,0},.local_tick=1288,.before_us=989995,.after_us=989999};
    retained_mode=1;copy_result=host_result=group_result=publish_result=AUDIO_OK;
    ws63_rx_clock_identity id={.stream=19,.counter=5};
    assert(ws63_service_timing_project_rx(&s,2,7,(audio_radio_instant){1400,0},&id)==AUDIO_OK);
    assert(!host_reads && s.rx_retention.considered==1 && s.rx_retention.usable==1 && s.rx_retention.used==1 &&
        !s.rx_retention.projection_failed && s.rx_retention.points[0].counter==5 &&
        s.rx_retention.points[0].reference_generation==7 && s.rx_retention.points[0].reference_observed_us==989000);
    copy_result=AUDIO_E_STALE;reason=WS63_CC_REFERENCE;id.counter=6;
    assert(ws63_service_timing_project_rx(&s,2,7,(audio_radio_instant){1400,0},&id)==AUDIO_E_STALE);
    assert(s.rx_retention.considered==2 && s.rx_retention.usable==1 && s.rx_retention.used==1 &&
        s.rx_retention.reasons[WS63_CC_REFERENCE]==1);
    copy_result=AUDIO_OK;id.counter=7;
    assert(ws63_service_timing_project_rx(&s,2,7,(audio_radio_instant){AUDIO_RADIO_MASK+1u,0},&id)!=AUDIO_OK);
    assert(s.rx_retention.considered==3 && s.rx_retention.usable==2 && s.rx_retention.used==2 &&
        s.rx_retention.projection_failed==1 && s.rx_retention.points[1].projection_result!=AUDIO_OK);
    id.counter=8;assert(ws63_service_timing_project_rx(&s,2,7,(audio_radio_instant){1400,0},&id)==AUDIO_OK);
    assert(s.rx_retention.considered==4 && s.rx_retention.usable==3 && s.rx_retention.used==2 && !s.rx_retention.saturated);
    unsigned old=queries;
    assert(submit(&s,0,10)==AUDIO_OK && queries==old && host_reads==1 && publications==1);
    s.busy=1;assert(ws63_service_timing_project_rx(&s,2,7,(audio_radio_instant){1400,0},&id)==AUDIO_E_CONTEXT);
    assert(s.rx_retention.considered==4 && queries==old);
    puts("Actual C RX projection/metadata path: bounded old-copy records, failed projection separate, original TX Host getter. Controller/transport fixtures; no radio or formal PCM success.");
}
#endif
