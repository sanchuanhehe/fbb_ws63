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
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
void (*g_pfnUsrTskSwitchHook)(uint32_t,uint32_t);
void LOS_TaskSwitchHookReg(void (*hook)(uint32_t,uint32_t))
{ assert(depth);g_pfnUsrTskSwitchHook=hook; }
extern void OsIntConsumeTimeEnter(uint32_t,uint32_t);
extern void OsIntConsumeTimeExit(uint32_t,uint32_t);
static void foreign_hook(uint32_t a,uint32_t b){(void)a;(void)b;}
#endif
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
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
    clock_us=1300;
    if(trial==3)g_pfnUsrTskSwitchHook=foreign_hook;
#endif
    audio_result recorded=ws63_native_work_source_dispatch(stream,index+1,1300);
    assert(recorded==(index<4?AUDIO_OK:AUDIO_E_UNSUPPORTED));
    if(index<4)assert(ws63_native_work_source_dispatch(stream,index+1,1400)==AUDIO_E_BUSY);
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
    assert(clock_calls==calls+(unsigned)(index<4 && trial!=3));
    if(index<4 && trial!=3) {
        assert(g_pfnUsrTskSwitchHook);
    }
    calls=clock_calls;
#else
    assert(clock_calls==calls);
#endif
#endif
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
    ws63_native_work_source_preclaim(stream+1,index+1,WS63_PRECLAIM_ORIGIN);
    ws63_native_work_source_preclaim(stream,index+2,WS63_PRECLAIM_ORIGIN);
    tid=8;ws63_native_work_source_preclaim(stream,index+1,WS63_PRECLAIM_ORIGIN);tid=7;
    irq=1;ws63_native_work_source_preclaim(stream,index+1,WS63_PRECLAIM_ORIGIN);irq=0;
    assert(clock_calls==calls);
    if(index<4) {
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
        if(trial==1) {
            clock_us=1310;
            ws63_native_work_source_preclaim(stream,index+1,WS63_PRECLAIM_ABORT);
            assert(!g_pfnUsrTskSwitchHook && clock_calls==calls+1u);
        } else if(trial!=5) {
#endif
        unsigned limit=trial==1?2u:WS63_PRECLAIM_POINTS;
        for(unsigned i=0;i<limit;i++) {
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
            clock_us=trial==2?1299:1310u+i;
#else
            clock_us=trial==2?1299:1301u+i;
#endif
            ws63_native_work_source_preclaim(stream,index+1,(ws63_preclaim_stage)i);
            if(trial==2)break;
        }
        assert(clock_calls==calls+(trial==2?1u:limit));
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
        calls=clock_calls;
        assert(ws63_native_work_source_tx_timing(21,stream,index+1,1)==AUDIO_E_UNSUPPORTED);
        assert(ws63_native_work_source_tx_timing(20,stream+1,index+1,1)==AUDIO_E_UNSUPPORTED);
        assert(ws63_native_work_source_tx_timing(20,stream,index+2,1)==AUDIO_E_UNSUPPORTED);
        tid=8;assert(ws63_native_work_source_tx_timing(20,stream,index+1,1)==AUDIO_E_UNSUPPORTED);tid=7;
        irq=1;assert(ws63_native_work_source_tx_timing(20,stream,index+1,1)==AUDIO_E_UNSUPPORTED);irq=0;
        assert(clock_calls==calls);
        if(trial==0) {
            assert(g_pfnUsrTskSwitchHook);
            clock_us=1330;g_pfnUsrTskSwitchHook(7,8);
            irq=1;clock_us=1331;OsIntConsumeTimeEnter(47,1234);
            clock_us=1333;OsIntConsumeTimeExit(47,1234);irq=0;
            clock_us=1334;g_pfnUsrTskSwitchHook(8,7);
            ws63_irq_cost untouched={.begin_us=11};
            assert(ws63_irq_cost_split(20,stream,index+2,&untouched)==AUDIO_E_STALE && untouched.begin_us==11);
            __typeof__(g_pfnUsrTskSwitchHook) hook=g_pfnUsrTskSwitchHook;
            g_pfnUsrTskSwitchHook=foreign_hook;
            assert(ws63_irq_cost_split(20,stream,index+1,&untouched)==AUDIO_E_STATE && untouched.begin_us==11);
            assert(g_pfnUsrTskSwitchHook==foreign_hook);
            g_pfnUsrTskSwitchHook=hook;
            clock_us=1333;assert(ws63_irq_cost_split(20,stream,index+1,&untouched)==AUDIO_E_DATA);
            assert(g_pfnUsrTskSwitchHook==hook && untouched.begin_us==11);
        }
        clock_us=1340;
        audio_result handoff=ws63_native_work_source_tx_timing(20,stream,index+1,trial==0);
        calls=clock_calls;assert(!preclaim_irq_active);
        assert(ws63_native_work_source_tx_timing(20,stream,index+1,1)==AUDIO_E_UNSUPPORTED);
        assert(clock_calls==calls);
        if(trial==0) {
            assert(handoff==AUDIO_OK && g_pfnUsrTskSwitchHook);
            assert(ws63_irq_cost_begin(20,stream,index+1)==AUDIO_E_BUSY);
            irq=1;clock_us=1343;OsIntConsumeTimeEnter(47,1234);
            clock_us=1346;OsIntConsumeTimeExit(47,1234);irq=0;
            ws63_irq_cost rest;
            clock_us=1350;assert(ws63_irq_cost_end(20,stream,index+1,&rest,NULL)==AUDIO_OK);
            assert(rest.valid && rest.begin_us==1340 && rest.end_us==1350 && rest.total_us==3 && !rest.away_us);
        } else assert(handoff==AUDIO_E_UNSUPPORTED);
        }
        if(trial==5)assert(g_pfnUsrTskSwitchHook);
        else {
            assert(g_pfnUsrTskSwitchHook==(trial==3?foreign_hook:NULL));
            if(trial==3)g_pfnUsrTskSwitchHook=NULL;
            clock_us=1400;assert(ws63_irq_cost_begin(20,stream,index+1)==AUDIO_OK);
            clock_us=1401;assert(ws63_irq_cost_end(20,stream,index+1,NULL,NULL)==AUDIO_OK);
        }
#endif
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
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
    assert((g_pfnUsrTskSwitchHook!=NULL)==(index<4));
#endif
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
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
    const ws63_source_preclaim_irq *q=&d.preclaim_irq[0];
    assert(q->start_result==AUDIO_OK && q->end_result==AUDIO_OK && q->valid);
    assert(q->begin_us==1300 && q->end_us==1340 && q->handoff);
    assert(d.preclaim[0].us[WS63_PRECLAIM_ORIGIN]==1310 && d.preclaim[0].us[WS63_PRECLAIM_UPDATE_LEAVE]==1314);
    assert(q->irq_begin_us==1331 && q->task_begin_us==1330);
    assert(q->irq_us==2 && q->away_us==4 && q->irq_id==47 && q->task==8);
    assert(d.preclaim_irq[3].start_result==AUDIO_E_BUSY);
    assert(!g_pfnUsrTskSwitchHook);
#else
    assert(d.preclaim[0].us[WS63_PRECLAIM_ORIGIN]==1301 && d.preclaim[0].us[WS63_PRECLAIM_UPDATE_LEAVE]==1305);
#endif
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
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
    stream=3;job_index=0;trial=5;invoke();tid=7;
    assert(ws63_native_work_source_core_read(20,3,&d)==AUDIO_OK);
    assert(d.preclaim[0].used==0 && d.preclaim_irq[0].valid && d.preclaim_irq[0].end_us==1500 &&
           !d.preclaim_irq[0].handoff);
    ws63_post_tx_cost after;
    assert(ws63_native_work_post_tx_cost_read(0,&after)==AUDIO_OK &&
           after.cost.begin_us==1500 && after.cost.end_us==2500 && after.cost.valid);
    assert(!g_pfnUsrTskSwitchHook);
#endif
    assert(old.jobs==5 && old.generation==1 && old.samples==4);
    assert(ws63_native_work_stop()==AUDIO_OK && !depth && !irq);
    puts("existing core-entry metadata: owner,clock-free,partial,stale,overflow,STOP/new scope;not RF or latency proof");
}
