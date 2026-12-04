/* Production work owner and return bookkeeping. Kernel/clock/FSM are fixtures. */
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
static unsigned clock_calls,partial_job,index_in_scope;
static uint32_t stream=1;
uint64_t uapi_tcxo_get_us(void){++clock_calls;return clock_us;}
static void fire_source(uint32_t token,uint64_t at)
{
    unsigned calls=clock_calls;
    irq=1;ws63_native_work_observe_deadline(stream,token,1000,at,0);irq=0;
    assert(clock_calls==calls && !depth);
}
static void source_irq_producer(void *p)
{
    assert(p==&model_user && ws63_native_work_producer_owned());
    fire_source(WS63_SOURCE_TIMER_TOKEN_BIT+1u,1000);
}
static void measured_host(void *p)
{
    assert(p==&model_user && tid==7);
    fire_source(WS63_SOURCE_TIMER_TOKEN_BIT+2u,1000);
    assert(ws63_native_work_stage(WS63_STAGE_CONTROL)==AUDIO_OK);
    fire_source(WS63_SOURCE_TIMER_TOKEN_BIT+3u,1000);
    assert(ws63_native_work_source_scope(20,stream,3000)==AUDIO_OK);
    uint32_t job_index=index_in_scope++;
    const ws63_source_job_sample job={.parent=20,.generation=stream,.index=job_index,
        .ticket=job_index+1u,.due_us=100,.producer_enter_us=105,.generation_enter_us=110,
        .generated_us=200,.submit_enter_us=201,.submitted_us=700,.producer_exit_us=950,
        .phase_mask=1,.result=AUDIO_OK};
    assert(ws63_native_work_source_external(&job)==AUDIO_OK);
    ws63_source_distribution out,old;memset(&out,0xa5,sizeof(out));old=out;
    assert(ws63_native_work_source_distribution_read(20,stream,&out)==AUDIO_E_BUSY && !memcmp(&out,&old,sizeof(out)));
    if(!partial_job) {
        clock_us=1050;assert(ws63_native_work_flush_begin()==AUDIO_OK);
        clock_us=2000;assert(ws63_native_work_flush_end(AUDIO_OK)==AUDIO_OK);
    }
    clock_us=2500;
}
static void invoke(void)
{
    clock_us=1000;tid=1;assert(ws63_native_work_kick()==AUDIO_OK);
    fire_source(WS63_SOURCE_TIMER_TOKEN_BIT+4u,1000);
    run(0);
}
int main(void)
{
    g_gle_fsminst=&fsm1;assert(ws63_native_work_configure(measured_host,&model_user)==AUDIO_OK);
    assert(ws63_native_work_set_producer(source_irq_producer,&model_user)==AUDIO_OK);
    fire_source(1u,1000); /* Host token never counts */
    fire_source(WS63_SOURCE_TIMER_TOKEN_BIT+5u,1000);
    fire_source(WS63_SOURCE_TIMER_TOKEN_BIT+6u,999);
    fire_source(WS63_SOURCE_TIMER_TOKEN_BIT+7u,0);
    invoke();tid=7;ws63_source_distribution d,old;
    ws63_source_irq_custody custody;
    assert(ws63_native_work_source_irq_custody(&custody)==AUDIO_OK);
    assert(custody.free==1 && custody.producing==1 && custody.in_flight==1);
    assert(custody.early==1 && custody.invalid==1 && !custody.saturated);
    assert(custody.stage[0]==1 && custody.stage[WS63_STAGE_CONTROL]==1);
    tid=1;assert(ws63_native_work_source_irq_custody(&custody)==AUDIO_E_CONTEXT);tid=7;
    assert(ws63_native_work_source_distribution_read(20,1,&d)==AUDIO_OK);
    const uint64_t expected[6]={10,90,800,50,950,500};uint64_t sum=0;
    assert(d.jobs==1 && d.complete==1 && !d.partial && !d.invalid && !d.saturated);
    for(unsigned i=0;i<6;i++) {assert(d.phase[i].sum_us==expected[i]);sum+=expected[i];}
    assert(sum==d.sum_job_us && sum==2400);old=d;
    unsigned calls=clock_calls;
    assert(ws63_native_work_source_scope(20,1,3000)==AUDIO_E_CONTEXT); /* not inside callback */
    assert(ws63_native_work_source_distribution_read(20,1,&d)==AUDIO_OK && clock_calls==calls);
    assert(ws63_native_work_source_distribution_read(20,2,&d)==AUDIO_E_STALE && !memcmp(&old,&d,sizeof(d)));
    irq=1;assert(ws63_native_work_source_distribution_read(20,1,&d)==AUDIO_E_CONTEXT);irq=0;
    tid=1;assert(ws63_native_work_source_distribution_read(20,1,&d)==AUDIO_E_CONTEXT);
    partial_job=1;invoke();tid=7;
    assert(ws63_native_work_source_distribution_read(20,1,&d)==AUDIO_OK);
    assert(d.jobs==2 && d.complete==1 && d.partial==1 && !d.invalid && d.sum_job_us==2400);
    /* Counter and time saturation invalidate evidence, never media state. */
    ws63_source_distribution saved=source_distribution;
    source_distribution.jobs=UINT32_MAX;source_distribution_finish(&source_jobs.current);
    assert(source_distribution.saturated && work.enabled && !source_jobs.marked);
    source_distribution=saved;source_distribution.sum_job_us=UINT64_MAX;
    ws63_source_job_sample valid=source_jobs.current;valid.phase_mask=7;valid.flush_enter_us=1050;valid.flush_return_us=2000;
    source_distribution_finish(&valid);assert(source_distribution.saturated && source_distribution.complete==1);
    source_distribution=saved;valid.generation_enter_us=99;
    source_distribution_finish(&valid);assert(source_distribution.invalid==1 && source_distribution.complete==1);
    source_distribution=saved;
    /* Exactly one new scope; frozen old copy remains available independently. */
    old=d;stream=2;index_in_scope=0;partial_job=0;invoke();tid=7;
    assert(ws63_native_work_source_distribution_read(20,1,&d)==AUDIO_E_STALE);
    assert(ws63_native_work_source_distribution_read(20,2,&d)==AUDIO_OK && d.jobs==1 && d.complete==1 && d.partial==0);
    assert(old.generation==1 && old.jobs==2 && old.complete==1 && old.partial==1);
    assert(ws63_native_work_source_irq_custody(&custody)==AUDIO_OK);
    assert(custody.stage[0]==3 && custody.stage[WS63_STAGE_CONTROL]==3);
    source_irq_custody.free=UINT32_MAX;
    fire_source(WS63_SOURCE_TIMER_TOKEN_BIT+8u,1000);
    assert(ws63_native_work_source_irq_custody(&custody)==AUDIO_OK);
    assert(custody.free==UINT32_MAX && custody.saturated && work.enabled);
    assert(ws63_native_work_stop()==AUDIO_OK);assert(!depth && !irq);
    puts("source phases: actual owner/return, exhaustive intervals and failed evidence; clock/FSM fixtures,not PCM/RF");
}
