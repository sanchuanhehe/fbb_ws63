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
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
static enum { AUTH_OFF, AUTH_BLOCKED, AUTH_EMPTY, AUTH_DEFER, AUTH_TAKE, AUTH_MISSING,
    AUTH_CROSSED, AUTH_SATURATE, AUTH_DUPLICATE } probe;
#endif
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
    ws63_source_job_sample job={.parent=20,.generation=stream,.index=job_index,
        .ticket=job_index+1u,.due_us=100,.producer_enter_us=105,.generation_enter_us=110,
        .generated_us=200,.submit_enter_us=201,.submitted_us=700,.producer_exit_us=950,
        .phase_mask=1,.result=AUDIO_OK};
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
    if(probe) {
        unsigned before=clock_calls;
        ws63_native_work_auth_note(21,stream,1,1,job_index,1);
        ws63_native_work_auth_note(20,stream-1,1,1,job_index,1);
        irq=1;ws63_native_work_auth_note(20,stream,1,1,job_index,1);irq=0;
        if(probe==AUTH_SATURATE)auth_claim.stats.checks=UINT32_MAX;
        ws63_native_work_auth_note(20,stream,probe!=AUTH_BLOCKED,probe>=AUTH_DEFER,
            job_index+(probe==AUTH_CROSSED),probe>=AUTH_TAKE);
        if(probe==AUTH_DUPLICATE)ws63_native_work_auth_note(20,stream,1,1,job_index,1);
        assert(clock_calls==before && !depth);
        if(probe==AUTH_MISSING) { clock_us=2500;return; }
        if(probe>=AUTH_TAKE) {
            if(probe!=AUTH_SATURATE) {
                ws63_auth_source_stats receipt;
                assert(ws63_native_work_auth_read(20,stream,&receipt)==AUDIO_E_BUSY);
            }
            job.host_claim_us=1005;job.submit_enter_us=1010;job.submitted_us=1020;
        }
    }
#endif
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
static void check_distribution_boundaries(void)
{
    static const uint64_t delta[]={0,1,249,250,499,500,999,1000,1999,2000,3999,4000,7999,8000,UINT64_C(1)<<32};
    static const uint8_t expected[]={0,1,1,2,2,3,3,4,4,5,5,6,6,7,7};
    const unsigned count=sizeof(expected)/sizeof(expected[0]);
    const unsigned calls=clock_calls;
    ws63_source_distribution saved=source_distribution;
    for(unsigned start=0;start<count;start++) {
        uint64_t at[WS63_SOURCE_PHASES+1u]={123};
        for(unsigned i=0;i<WS63_SOURCE_PHASES;i++)at[i+1]=at[i]+delta[(start+i)%count];
        ws63_source_job_sample r={.valid=1,.phase_mask=7,.due_us=at[0],.generation_enter_us=at[1],
            .generated_us=at[2],.host_enter_us=at[3],.flush_enter_us=at[4],
            .flush_return_us=at[5],.host_exit_us=at[6]};
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
        r.host_claim_us=at[3];r.host_enter_us=at[0];
#endif
        source_distribution=(ws63_source_distribution){0};
        source_distribution_finish(&r);
        assert(source_distribution.complete==1 && source_distribution.sum_job_us==at[6]-at[0]);
        for(unsigned i=0;i<WS63_SOURCE_PHASES;i++) {
            const ws63_source_phase_distribution *p=&source_distribution.phase[i];
            const unsigned k=(start+i)%count;
            assert(p->sum_us==delta[k] && p->minimum_us==delta[k] && p->maximum_us==delta[k]);
            for(unsigned j=0;j<8;j++)assert(p->bins[j]==(unsigned)(j==expected[k]));
        }
        /* Failure in the last interval cannot publish any earlier interval. */
        const unsigned last=WS63_SOURCE_PHASES-1u,idx=(start+last)%count;
        if(start%2 && delta[idx])source_distribution.phase[last].sum_us=UINT64_MAX;
        else source_distribution.phase[last].bins[expected[idx]]=UINT32_MAX;
        ws63_source_distribution before=source_distribution;
        source_distribution_finish(&r);
        assert(source_distribution.jobs==2 && source_distribution.saturated && source_distribution.complete==1);
        assert(source_distribution.sum_job_us==before.sum_job_us);
        assert(!memcmp(source_distribution.phase,before.phase,sizeof(before.phase)));
    }
    assert(clock_calls==calls);
    source_distribution=saved;
}
int main(void)
{
    check_distribution_boundaries();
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
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
    ws63_auth_source_stats receipt;
    ++stream;index_in_scope=0;
    probe=AUTH_BLOCKED;invoke();
    probe=AUTH_EMPTY;invoke();
    probe=AUTH_DEFER;invoke();
    probe=AUTH_TAKE;invoke();partial_job=1;invoke();partial_job=0;invoke();tid=7;
    assert(ws63_native_work_auth_read(20,stream,&receipt)==AUDIO_OK);
    assert(receipt.checks==6 && receipt.blocked==1 && receipt.empty==1 && receipt.ready==4);
    assert(receipt.deferred==1 && receipt.taken==3 && receipt.calls==3 && receipt.accepted==3);
    assert(receipt.flushed==2 && receipt.samples==2 && !receipt.saturated && !receipt.errors);
    assert(receipt.sample[0].frame==3 && receipt.sample[1].frame==4 &&
        receipt.sample[0].post<receipt.sample[1].post && receipt.sample[0].ticket==4 &&
        receipt.sample[0].mask==7 && receipt.sample[0].flush==2000 &&
        receipt.sample[1].mask==1 && !receipt.sample[1].flush);
    for(probe=AUTH_MISSING;probe<=AUTH_DUPLICATE;probe++) {
        ++stream;index_in_scope=0;invoke();tid=7;
        assert(ws63_native_work_auth_read(20,stream-1,&receipt)==AUDIO_E_STALE);
        assert(ws63_native_work_auth_read(20,stream,&receipt)==AUDIO_OK);
        assert(receipt.errors==(probe!=AUTH_SATURATE) && receipt.saturated==(probe==AUTH_SATURATE));
        assert(receipt.samples==(probe==AUTH_DUPLICATE) && work.enabled);
    }
#endif
    assert(ws63_native_work_stop()==AUDIO_OK);assert(!depth && !irq);
    puts("source phases: actual owner/return, exhaustive intervals and failed evidence; clock/FSM fixtures,not PCM/RF");
}
