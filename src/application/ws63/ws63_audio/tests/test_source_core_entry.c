/* Actual work record/owner/flush steps. Clock,FSM and core stamp are fixtures;
 * the separate actual-core TX test proves entry stamp preservation. */
#define user model_user
#define argument model_argument
#define instance model_instance
#define main legacy_slot_models
#include "test_native_relay_source.c"
#undef main
#undef user
#undef argument
#undef instance
#include <string.h>
#include "../platform/ws63_native_work.c"
static uint64_t clock_us;
static unsigned clock_calls,trial,job_index;
static uint32_t stream=1;
uint64_t uapi_tcxo_get_us(void){++clock_calls;return clock_us;}
static void measured(void *p)
{
    assert(p==&model_user && tid==7);
    assert(ws63_native_work_source_scope(20,stream,3000)==AUDIO_OK);
    uint32_t index=job_index++;
    ws63_source_job_sample job={.parent=20,.generation=stream,.index=index,
        .ticket=index+1u,.due_us=100,.producer_enter_us=105,.generation_enter_us=110,
        .generated_us=200,.submit_enter_us=201,.submitted_us=700,.producer_exit_us=950,
        .phase_mask=1,.result=AUDIO_OK};
    assert(ws63_native_work_source_external(&job)==AUDIO_OK);
    clock_us=1050;assert(ws63_native_work_flush_begin()==AUDIO_OK);
    unsigned calls=clock_calls;
    assert(ws63_native_work_source_core_entry(stream,1200,AUDIO_OK)==AUDIO_E_STATE);
    assert(clock_calls==calls);
    clock_us=1100;assert(ws63_native_work_flush_step(0)==AUDIO_OK);calls=clock_calls;
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
    assert(ws63_native_work_source_dispatch(stream+1,index+1,1300)==AUDIO_E_STALE);
    assert(ws63_native_work_source_dispatch(stream,index+2,1300)==AUDIO_E_STALE);
    tid=8;assert(ws63_native_work_source_dispatch(stream,index+1,1300)==AUDIO_E_CONTEXT);tid=7;
    irq=1;assert(ws63_native_work_source_dispatch(stream,index+1,1300)==AUDIO_E_CONTEXT);irq=0;
    audio_result recorded=ws63_native_work_source_dispatch(stream,index+1,1300);
    assert(recorded==(index<4?AUDIO_OK:AUDIO_E_UNSUPPORTED));
    if(index<4)assert(ws63_native_work_source_dispatch(stream,index+1,1400)==AUDIO_E_BUSY);
    assert(clock_calls==calls);
#endif
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
    ws63_native_work_source_preclaim(stream+1,index+1,WS63_PRECLAIM_ORIGIN);
    ws63_native_work_source_preclaim(stream,index+2,WS63_PRECLAIM_ORIGIN);
    tid=8;ws63_native_work_source_preclaim(stream,index+1,WS63_PRECLAIM_ORIGIN);tid=7;
    irq=1;ws63_native_work_source_preclaim(stream,index+1,WS63_PRECLAIM_ORIGIN);irq=0;
    assert(clock_calls==calls);
    if(index<4) {
        unsigned limit=trial==1?2u:WS63_PRECLAIM_POINTS;
        for(unsigned i=0;i<limit;i++) {
            clock_us=trial==2?1299:1301u+i;
            ws63_native_work_source_preclaim(stream,index+1,(ws63_preclaim_stage)i);
            if(trial==2)break;
        }
        assert(clock_calls==calls+(trial==2?1u:limit));
    } else {
        ws63_native_work_source_preclaim(stream,index+1,WS63_PRECLAIM_ORIGIN);
        assert(clock_calls==calls);
    }
    calls=clock_calls;
#endif
    ws63_source_core_entry out,old;memset(&out,0xa5,sizeof(out));old=out;
    assert(ws63_native_work_source_core_read(20,stream,&out)==AUDIO_E_BUSY && !memcmp(&out,&old,sizeof(out)));
    assert(ws63_native_work_source_core_entry(stream+1,1200,AUDIO_OK)==AUDIO_E_STALE);
    tid=8;assert(ws63_native_work_source_core_entry(stream,1200,AUDIO_OK)==AUDIO_E_CONTEXT);tid=7;
    irq=1;assert(ws63_native_work_source_core_entry(stream,1200,AUDIO_OK)==AUDIO_E_CONTEXT);irq=0;
    if(trial!=1) {
        assert(ws63_native_work_source_core_entry(stream,trial==3?1099:1200,trial==2?AUDIO_E_STATE:AUDIO_OK)==AUDIO_OK);
        assert(ws63_native_work_source_core_entry(stream,9999,AUDIO_OK)==AUDIO_E_BUSY);
    }
    assert(clock_calls==calls); /* hook/getter never read TCXO */
    clock_us=1500;assert(ws63_native_work_flush_step(1)==AUDIO_OK);
    clock_us=1800;assert(ws63_native_work_flush_step(2)==AUDIO_OK);
    clock_us=2000;assert(ws63_native_work_flush_end(AUDIO_OK)==AUDIO_OK);clock_us=2500;
}
static void invoke(void)
{clock_us=1000;tid=1;assert(ws63_native_work_kick()==AUDIO_OK);run(0);}
int main(void)
{
    g_gle_fsminst=&fsm1;assert(ws63_native_work_configure(measured,&model_user)==AUDIO_OK);
    for(trial=0;trial<5;trial++)invoke();
    tid=7;ws63_source_core_entry d,old;
    assert(ws63_native_work_source_core_read(20,1,&d)==AUDIO_OK);
    assert(d.jobs==5 && d.complete==2 && d.partial==2 && d.invalid==1 && !d.saturated && d.samples==4);
    assert(d.sum_us[0]==200 && d.sum_us[1]==600 && d.max_us[0]==100 && d.max_us[1]==300);
    assert(d.sample[0].entry_us==1200 && d.sample[1].entry_us==0 && d.sample[2].entry_us==0 && d.sample[2].result==AUDIO_E_STATE);
    assert(d.sample[3].entry_us==1099);old=d;unsigned calls=clock_calls;
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
    assert(d.dispatch_us[0]==1300 && !d.dispatch_us[1] && !d.dispatch_us[2] && d.dispatch_us[3]==1300);
#endif
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
    assert(d.preclaim[0].used==WS63_PRECLAIM_POINTS && !d.preclaim[0].invalid);
    assert(d.preclaim[0].us[WS63_PRECLAIM_ORIGIN]==1301 && d.preclaim[0].us[WS63_PRECLAIM_UPDATE_LEAVE]==1305);
    assert(!d.preclaim[1].used && !d.preclaim[2].used); /* invalid core result cannot publish stamps */
    assert(d.preclaim[3].used==WS63_PRECLAIM_POINTS);
    ws63_native_work_source_preclaim(1,5,WS63_PRECLAIM_ORIGIN);
    assert(clock_calls==calls);
#endif
    assert(ws63_native_work_source_core_read(20,2,&d)==AUDIO_E_STALE && !memcmp(&old,&d,sizeof(d)));
    tid=9;assert(ws63_native_work_source_core_read(20,1,&d)==AUDIO_E_CONTEXT);tid=7;
    irq=1;assert(ws63_native_work_source_core_read(20,1,&d)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_native_work_source_core_entry(1,1200,AUDIO_OK)==AUDIO_E_CONTEXT && clock_calls==calls);
    source_core.jobs=UINT32_MAX;source_core_finish(&source_jobs.current);assert(source_core.saturated);
    source_core=old;source_core.sum_us[0]=UINT64_MAX;source_core_finish(&source_jobs.current);assert(source_core.saturated);
    source_core=old;stream=2;job_index=0;trial=0;invoke();tid=7;
    assert(ws63_native_work_source_core_read(20,1,&d)==AUDIO_E_STALE);
    assert(ws63_native_work_source_core_read(20,2,&d)==AUDIO_OK && d.jobs==1 && d.complete==1 && d.samples==1);
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
    assert(d.preclaim[0].used==WS63_PRECLAIM_POINTS && !d.preclaim[1].used);
#endif
    assert(old.jobs==5 && old.generation==1 && old.samples==4);
    assert(ws63_native_work_stop()==AUDIO_OK && !depth && !irq);
    puts("existing core-entry metadata: owner,clock-free,partial,stale,overflow,STOP/new scope;not RF or latency proof");
}
