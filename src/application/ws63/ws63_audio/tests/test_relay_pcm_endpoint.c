/* Actual endpoint/public core/work slot; native transport, timer/kernel are fixtures. */
static void interrupt_generation(void);
static void collect_poll_hook(void);
#define TEST_PCM_GENERATION_HOOK interrupt_generation
#define TEST_PCM_COLLECT_HOOK collect_poll_hook
#define main legacy_endpoint_models_not_run
#include "test_pcm_endpoint.c"
#undef main
#include "los_event.h"
typedef void (*native_cb)(void *,uint32_t,void *);
static native_cb relay_queued,relay_cancel;
static void *relay_instance,*relay_arg;
static int relay_fsm;
void *g_gle_fsminst=&relay_fsm;
static unsigned irq_depth,relay_ran,relay_callbacks,scope_only,request_start,close_on_generation;
static audio_result expected_source_error;
static uint32_t next_parent=30;
unsigned osal_irq_lock(void){return irq_depth++;}
void osal_irq_restore(unsigned k){assert(irq_depth==k+1);irq_depth=k;}
unsigned LOS_EventInit(EVENT_CB_S *e){assert(irq_depth);e->bits=0;return LOS_OK;}
unsigned LOS_EventWrite(EVENT_CB_S *e,unsigned bits){assert(irq_depth && bits==1);e->bits|=bits;return LOS_OK;}
unsigned LOS_EventRead(EVENT_CB_S *e,unsigned m,unsigned mode,unsigned ticks)
{(void)e;(void)m;(void)mode;(void)ticks;assert(0);return 0;}
void fsm_event_func_external(void *p,native_cb run,native_cb cancel,void *arg,uint32_t flag)
{
    assert(!irq_depth && !irq && task_id==11 && flag==1 && !relay_queued);
    relay_instance=p;relay_arg=arg;relay_queued=run;relay_cancel=cancel;
}
audio_result audio_ws63_host_next_receive(uint32_t generation,uint64_t *due)
{assert(task_id==15 && generation==core.generation && due);return AUDIO_E_BUSY;}
audio_result ws63_native_deadline_snapshot(ws63_deadline_snapshot *p)
{(void)p;return AUDIO_E_BUSY;}
static void interrupt_generation(void)
{
    if(!close_on_generation)return;
    close_on_generation=0;
    assert(task_id==11 && endpoint.relay_running && !irq);
    task_id=15;assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);task_id=11;
}
/* The real legacy collection helper may run a full public poll when credit
 * is exhausted. Model its side effect, not a harmless counter-only stub. */
static void collect_poll_hook(void)
{ assert(audio_poll(&core)==AUDIO_OK); }
static void relay_host(void *unused)
{
    (void)unused;assert(task_id==15 && !irq_depth && !irq);++relay_callbacks;
    if(scope_only) {
        assert(ws63_native_work_source_scope(endpoint.parent_generation,endpoint.tx.generation,3000)==AUDIO_OK);return;
    }
    if(request_start) {
        request_start=0;assert(audio_request(&core,AUDIO_START,NULL)==AUDIO_OK);
        assert(audio_poll(&core)==AUDIO_OK);return;
    }
    unsigned ran=0;
    unsigned collected_before=collect_requests,transmitted_before=transmissions;
    int result=audio_pcm_endpoint_poll_priority(endpoint.parent_generation,&ran);
    assert(collect_requests==collected_before && transmissions==transmitted_before);
    if(expected_source_error) {
        assert(result==expected_source_error);expected_source_error=AUDIO_OK;clock_us+=500;return;
    }
    assert(result>=0);
    relay_ran=ran;
    if(ran)assert(ws63_native_work_flush_begin()==AUDIO_OK);
    if(!ran)assert(audio_pcm_endpoint_poll()>=0);
    clock_us+=500;assert(audio_poll(&core)==AUDIO_OK);
    if(ran)assert(ws63_native_work_flush_end(AUDIO_OK)==AUDIO_OK);
}
static void relay_run(int cancel)
{
    assert(relay_queued);native_cb cb=cancel?relay_cancel:relay_queued;relay_queued=NULL;
    task_id=15;cb(relay_instance,0,relay_arg);task_id=11;
}
static void relay_setup(unsigned node)
{
    task_id=11;assert(ws63_native_work_configure(relay_host,NULL)==AUDIO_OK);
    assert(ws63_native_work_signal_enable()==AUDIO_OK);
    assert(ws63_native_work_set_producer(audio_pcm_endpoint_produce,NULL)==AUDIO_OK);
    task_id=15;init_for_parent(node,next_parent++);
    /* The fixture bootstraps the endpoint outside execute. Establish its
     * observed scope in a real Host item BEFORE the future absolute source. */
    uint64_t origin=endpoint.origin;clock_us=origin-1000;
    task_id=11;scope_only=1;
    assert(ws63_native_work_kick()==AUDIO_OK);relay_run(0);scope_only=0;
    clock_us=origin;
    generation_delay=250;relay_ran=0;
}
static void relay_finish(void)
{
    assert(!relay_queued && !endpoint.relay_running && !endpoint.relay_pending);
    task_id=11;assert(ws63_native_work_stop()==AUDIO_OK);generation_delay=0;
}
static void source_and_cancel(unsigned node)
{
    relay_setup(node);uint64_t origin=endpoint.origin;
    unsigned arms=deadline_at_calls,collects=collect_requests;
    task_id=11;assert(ws63_native_work_kick()==AUDIO_OK);
    assert(endpoint.relay_pending && endpoint.submitted==1 && endpoint.source_run.generated==1);
    assert(endpoint.relay_job.generated_us==origin+250 && !transmissions);
    assert(deadline_at_calls==arms && collect_requests==collects); /* no Host/timer use */
    uint8_t preserved[320];memcpy(preserved,core.tx[0].data,sizeof(preserved));
    memset(endpoint_pcm,0,sizeof(endpoint_pcm)); /* public submission owns its copy */
    /* A cancelled queued Host item must retain the source metadata/copy; a new
     * kick cannot generate the same SDU or overwrite its pending note. */
    relay_run(1);assert(endpoint.relay_pending && core.stats.tx_used==1);
    clock_us+=100;assert(ws63_native_work_kick()==AUDIO_OK);relay_run(0);
    assert(relay_ran==1 && !endpoint.relay_pending && endpoint.submitted==1 && transmissions==1);
    assert(!memcmp(preserved,last_copy,sizeof(preserved)) && core.stats.credits==2);
    task_id=15;ws63_source_job_stats stats;ws63_source_job_sample sample;
    assert(ws63_native_work_source_read(0,&stats,&sample)==AUDIO_OK && sample.valid);
    assert(sample.producer_enter_us==origin && sample.producer_exit_us==origin+250 &&
        sample.host_enter_us==origin+350 && sample.host_exit_us==origin+850);
    assert(stats.max_job_us==850 && stats.max_callback_us==500 && stats.max_producer_us==250 &&
        stats.max_producer_to_host_us==100 && !stats.phase_invalid && !stats.rejected);
    relay_finish();
}
static void priority_and_epochs(void)
{
    relay_setup(1);uint64_t due=endpoint.origin;
    ws63_native_work_notify_receive();assert(ws63_native_work_kick()==AUDIO_OK);
    assert(!endpoint.relay_pending && !endpoint.submitted);relay_run(0);
    assert(!relay_ran && endpoint.relay_deferred);
    endpoint.relay_host_due_us=clock_us;
    assert(ws63_native_work_kick()==AUDIO_OK && !endpoint.submitted);relay_run(0);
    endpoint.relay_host_due_us=0;
    assert(ws63_native_work_kick()==AUDIO_OK && endpoint.relay_pending);relay_run(0);
    assert(endpoint.submitted==1 && endpoint.relay_job.due_us==due); /* target never moved */
    uint32_t saved=endpoint.tx.generation;++endpoint.tx.generation;
    clock_us=endpoint.origin+10000;
    assert(ws63_native_work_kick()==AUDIO_OK && !endpoint.relay_pending);
    /* Native epoch admission is not bypassed by a stale source plan. */
    endpoint.tx.generation=saved;relay_run(0);assert(endpoint.submitted==1);
    relay_finish();
}
static void stop_before_host(unsigned node)
{
    relay_setup(node);assert(ws63_native_work_kick()==AUDIO_OK && endpoint.relay_pending);
    task_id=15;assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
    task_id=11;relay_run(0);
    assert(!endpoint.relay_pending && transmissions==0 && core.stats.tx_cancelled==1 && core.stats.credits==2);
    unsigned produced=endpoint.relay_produced;
    assert(core.stats.tx_used==0);
    /* Normal STOP retained READY/configuration. START through the same work
     * and public backend creates a new stream epoch, with no DISCOVER/OPEN. */
    uint32_t generation=core.generation;request_start=1;
    clock_us+=10000;
    assert(ws63_native_work_kick()==AUDIO_OK);relay_run(0);
    assert(core.state==AUDIO_STREAMING && endpoint.tx.generation==generation && !endpoint.relay_pending &&
        endpoint.relay_produced==produced);
    assert(ws63_native_work_kick()==AUDIO_OK);relay_run(0); /* future source alignment */
    assert(!endpoint.source_alignment_pending);
    clock_us=endpoint.origin;assert(ws63_native_work_kick()==AUDIO_OK);relay_run(0);
    assert(endpoint.relay_produced==produced+1 && transmissions==1 && core.stats.credits==2);
    task_id=15;assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && core.state==AUDIO_READY);
    assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(core.state==AUDIO_DISCONNECTED && !core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2);
    relay_finish();
}
static void generation_stop_and_credit(void)
{
    relay_setup(1);close_on_generation=1;
    assert(ws63_native_work_kick()==AUDIO_OK && endpoint.relay_pending);
    assert(endpoint.rejected==1 && endpoint.reject_state==1 && !core.stats.tx_used && !endpoint.submitted);
    assert(endpoint.source_rejects[0].planned_us==endpoint.origin);
    relay_run(0);assert(core.state==AUDIO_READY && !endpoint.fault && core.stats.credits==2);
    relay_finish();
    relay_setup(1);
    uint8_t bytes[320]={0};uint32_t tickets[2];
    assert(audio_submit_before(&core,endpoint.tx,bytes,sizeof(bytes),clock_us,clock_us+100000,&tickets[0])==AUDIO_OK);
    assert(audio_submit_before(&core,endpoint.tx,bytes,sizeof(bytes),clock_us,clock_us+100000,&tickets[1])==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_OK && endpoint.reject_credit==1 && endpoint.relay_pending);
    assert(core.stats.tx_used==2 && core.stats.credits==0 && !endpoint.submitted && !endpoint.fault);
    assert(endpoint.source_rejects[0].planned_us==endpoint.origin);
    relay_run(0);assert(core.stats.credits==2 && !core.stats.tx_used && transmissions==2);
    relay_finish();
}
static void actual_total_budget(void)
{
    relay_setup(1);generation_delay=100000;
    assert(ws63_native_work_kick()==AUDIO_OK && endpoint.relay_pending);
    assert(endpoint.reject_expired==1 && !endpoint.submitted && !core.stats.tx_used && core.stats.credits==2);
    expected_source_error=AUDIO_E_TIMEOUT;relay_run(0);task_id=15;
    ws63_source_job_stats stats;ws63_source_job_sample sample;
    assert(ws63_native_work_source_read(0,&stats,&sample)==AUDIO_OK);
    assert(stats.overrun==1 && stats.max_job_us==100500 && stats.max_callback_us==500 &&
        stats.max_producer_us==100000 && sample.result==AUDIO_E_TIMEOUT);
    relay_finish();
}
int main(void)
{
    source_and_cancel(1);source_and_cancel(2);priority_and_epochs();stop_before_host(1);stop_before_host(2);
    generation_stop_and_credit();
    actual_total_budget();
    assert(!irq_depth && !locked && !irq);
    puts("actual relay endpoint/core/work: copy, total time, cancellation, urgent Host and STOP gates pass; native/kernel fixtures");
}
