#include "ws63_native_work.h"
#include "los_event.h"
#include "ws63_response_policy.h"
#include <assert.h>
#include <stdio.h>
#ifdef WS63_AUDIO_PCM_SOURCE_JOBS
#include <string.h>
#endif
static unsigned depth,irq,posts,calls,drop_immediately,stop_in_callback;
static unsigned event_writes,signal_in_callback,stop_in_wait,event_failure;
static long tid=1;
#ifdef WS63_AUDIO_PCM_SCHEDULE_TRACE
#include "ws63_schedule_trace.h"
static unsigned observer_begins,observer_ends;
audio_result ws63_schedule_trace_begin(void){assert(depth && !irq);++observer_begins;return AUDIO_E_BUSY;}
audio_result ws63_schedule_trace_end(void){assert(depth && !irq);++observer_ends;return AUDIO_E_STALE;}
#endif
static int fsm1,fsm2;
void *g_gle_fsminst;
typedef void (*test_work_handler)(void *,uint32_t,void *);
static test_work_handler queued,cancelled;
static void *queued_instance,*queued_arg;
#if defined(WS63_AUDIO_PCM_RESPONSE_PRIORITY) || defined(WS63_AUDIO_PCM_RELAY_READY_PRIORITY)
static unsigned wrong_relay_priority,wrong_host_priority;
#endif
#define TEST_RELAY_PRIORITY WS63_AUDIO_RELAY_PRIORITY
#define TEST_HOST_PRIORITY WS63_AUDIO_HOST_PRIORITY
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
uint16_t LOS_TaskPriGet(uint32_t id)
{
    assert(depth);
#if defined(WS63_AUDIO_PCM_RESPONSE_PRIORITY) || defined(WS63_AUDIO_PCM_RELAY_READY_PRIORITY)
    if(id==1 && wrong_relay_priority)return TEST_RELAY_PRIORITY+1u;
    if(id==7 && wrong_host_priority)return TEST_HOST_PRIORITY+1u;
#endif
    return id==1?TEST_RELAY_PRIORITY:id==7?TEST_HOST_PRIORITY:UINT16_MAX;
}
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
static uint64_t trace_now=10000;
static unsigned fire_in_callback,run_inside_enqueue;
uint64_t uapi_tcxo_get_us(void) { trace_now+=10;return trace_now; }
static void trace_fire(uint32_t token)
{
    irq=1;ws63_native_work_observe_deadline(99,token,trace_now-50,trace_now,0);
    ws63_native_work_notify_deadline();irq=0;
}
#endif
static void run(void);
unsigned int osal_irq_lock(void) { return depth++; }
void osal_irq_restore(unsigned int key) { assert(depth==key+1); depth=key; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
unsigned LOS_EventInit(EVENT_CB_S *e) { assert(!irq && depth);e->bits=0;return LOS_OK; }
unsigned LOS_EventWrite(EVENT_CB_S *e,unsigned bits)
{ assert(depth && bits==1);++event_writes;if(event_failure)return 99;e->bits|=bits;return LOS_OK; }
unsigned LOS_EventRead(EVENT_CB_S *e,unsigned mask,unsigned mode,unsigned ticks)
{
    assert(!irq && !depth && tid==1 && mask==1 && mode==3 && ticks==1);
    if(stop_in_wait) {
        stop_in_wait=0;assert(ws63_native_work_stop()==AUDIO_OK);
        assert(ws63_native_work_configure(NULL,NULL)==AUDIO_E_ARGUMENT);
    }
    if(e->bits&mask) { e->bits&=~mask;return 1; }
    return LOS_ERRNO_EVENT_READ_TIMEOUT;
}
void fsm_event_func_external(void *instance,test_work_handler execute,test_work_handler cancel,void *arg,uint32_t flag)
{
    assert(!depth && !irq && flag==1 && !queued); ++posts;
    if(drop_immediately) { cancel(NULL,221,arg); return; }
    queued=execute; cancelled=cancel; queued_arg=arg; queued_instance=instance;
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    if(run_inside_enqueue) { run_inside_enqueue=0;tid=7;queued=NULL;execute(instance,0,arg);tid=1; }
#endif
}
static void run(void)
{ test_work_handler fn=queued; queued=NULL; assert(fn); tid=7; fn(queued_instance,0,queued_arg); tid=1; }
static void tick(void *user)
{
    assert(user==&fsm2 && !irq && !depth && tid==7); ++calls;
    assert(ws63_native_work_kick()==AUDIO_E_BUSY);
    if(signal_in_callback) {
        signal_in_callback=0;irq=1;ws63_native_work_notify();irq=0;
        /* Simulate producer consuming wake while Host work still holds slot. */
        tid=1;assert(ws63_native_work_wait()==AUDIO_OK);
        assert(ws63_native_work_kick()==AUDIO_E_BUSY);tid=7;
    }
    if(stop_in_callback) assert(ws63_native_work_stop()==AUDIO_E_BUSY);
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    if(fire_in_callback) { fire_in_callback=0;trace_now+=200;trace_fire(3); }
#endif
}
#ifdef WS63_AUDIO_PCM_SOURCE_JOBS
static uint32_t job_parent=7,job_generation=19,job_index,job_budget=3000;
static unsigned job_guards,job_fire,job_delay;
#ifdef WS63_AUDIO_PCM_POST_PHASES
static unsigned job_phase_partial,job_phase_badclock,job_skip_submit,job_phase_zero;
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
static unsigned job_expect_partial;
#endif
static audio_result job_result;
static void source_tick(void *user)
{
    assert(user==&fsm2 && !irq && !depth && tid==7);
    assert(ws63_native_work_source_scope(job_parent,job_generation,job_budget)==AUDIO_OK);
    if(job_guards) {
        assert(ws63_native_work_source_scope(job_parent,job_generation,job_budget+1)==AUDIO_E_STALE);
        assert(ws63_native_work_source_scope(job_parent,job_generation,job_budget)==AUDIO_OK);
        assert(ws63_native_work_source_scope(job_parent,job_generation-1,job_budget)==AUDIO_E_STALE);
        assert(ws63_native_work_source_mark(job_parent-1,job_generation,job_index,42,1,trace_now,0)==AUDIO_E_STALE);
        assert(ws63_native_work_source_mark(job_parent,job_generation,job_index-1,42,1,trace_now,0)==AUDIO_E_STALE);
        assert(ws63_native_work_source_mark(job_parent,job_generation,job_index,0,1,trace_now,0)==AUDIO_E_ARGUMENT);
    }
    uint64_t due=trace_now-100;
#ifdef WS63_AUDIO_PCM_POST_PHASES
    uint64_t started=uapi_tcxo_get_us();
    trace_now+=150;
#endif
    uint64_t generated=uapi_tcxo_get_us();
#ifdef WS63_AUDIO_PCM_POST_PHASES
    assert(ws63_native_work_source_inputs(0,job_generation,job_index,started,generated,1)==AUDIO_E_ARGUMENT);
    assert(ws63_native_work_source_inputs(job_parent+1,job_generation,job_index,started,generated,1)==AUDIO_E_STALE);
    assert(ws63_native_work_source_inputs(job_parent,job_generation,job_index,started,generated,0)==AUDIO_E_ARGUMENT);
    assert(ws63_native_work_source_inputs(job_parent,job_generation,job_index,started,(job_skip_submit || job_phase_zero)?0:generated,!job_skip_submit)==AUDIO_OK);
    assert(ws63_native_work_source_inputs(job_parent,job_generation,job_index,started,generated,1)==AUDIO_E_BUSY);
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    ws63_host_snapshot h;
    assert(ws63_native_work_snapshot(&h)==AUDIO_OK && h.running && h.pending && h.post>h.previous_post);
#ifdef WS63_AUDIO_PCM_POST_PHASES
    assert(h.source_kind!=1); /* exact previous is labeled separately, never current */
    if(h.source_kind==2)assert(h.source.post==h.previous_post && h.source.host_exit_us==h.previous_exit_us && h.source.valid);
    else assert(!h.source.post && !h.source.generated_us);
    assert(ws63_native_work_flush_begin()==AUDIO_E_BUSY);
#endif
    assert(h.enqueue_begin_us>0 && h.enqueue_begin_us<=h.host_enter_us && h.host_enter_us<=generated && h.captured_us>=generated);
    assert(h.previous_exit_us<=h.host_enter_us);
    if(job_expect_partial)assert(!h.enqueue_end_us);
    else assert(h.enqueue_end_us>=h.enqueue_begin_us);
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    assert(h.relay_tid==1 && h.relay_priority==TEST_RELAY_PRIORITY && h.host_priority==TEST_HOST_PRIORITY);
    if(h.wait_sequence)assert(h.wait_begin_us<=h.wait_return_us && h.wait_return_us<=h.enqueue_begin_us);
    else assert(!h.wait_begin_us && !h.wait_return_us);
#endif
#endif
    assert(ws63_native_work_source_mark(job_parent,job_generation,job_index,job_result?0:42+job_index,
        due,generated,job_result)==AUDIO_OK);
#ifdef WS63_AUDIO_PCM_POST_PHASES
    assert(ws63_native_work_snapshot(&h)==AUDIO_OK && h.source_kind==1 && h.source.phase_mask==(job_skip_submit?0u:1u) &&
        h.source.post==h.post && h.source.index==job_index && h.source.generated_us==generated &&
        (job_skip_submit?!h.source.submitted_us:h.source.submitted_us>=generated) && !h.source.valid && !h.source.host_exit_us);
    if(job_skip_submit)assert(!h.source.submit_enter_us && ws63_native_work_flush_begin()==AUDIO_E_STATE);
    else {
    assert(ws63_native_work_flush_end(AUDIO_OK)==AUDIO_E_STATE);
    trace_now+=100;uint64_t forward_clock=trace_now;
    if(job_phase_badclock)trace_now=generated-100;
    assert(ws63_native_work_flush_begin()==AUDIO_OK);
    assert(ws63_native_work_flush_begin()==AUDIO_E_STATE);
    if(job_phase_badclock)trace_now=forward_clock+100;
    assert(ws63_native_work_snapshot(&h)==AUDIO_OK && h.source.phase_mask==3 &&
        (job_phase_badclock || h.source.flush_enter_us>=h.source.submitted_us) && !h.source.flush_return_us);
    irq=1;assert(ws63_native_work_flush_end(AUDIO_OK)==AUDIO_E_CONTEXT);irq=0;
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
    assert(ws63_native_work_flush_step(1)==AUDIO_E_STATE);
    irq=1;assert(ws63_native_work_flush_step(0)==AUDIO_E_CONTEXT);irq=0;
    for(unsigned step=0;step<3;step++) {
        trace_now+=20u+step;assert(ws63_native_work_flush_step(step)==AUDIO_OK);
        assert(ws63_native_work_flush_step(step)==AUDIO_E_STATE);
    }
    assert(ws63_native_work_flush_step(3)==AUDIO_E_STATE);
#endif
    trace_now+=200;
    if(!job_phase_partial) {
        assert(ws63_native_work_flush_end(AUDIO_E_NO_CREDIT)==AUDIO_OK);
        assert(ws63_native_work_flush_end(AUDIO_OK)==AUDIO_E_STATE);
        assert(ws63_native_work_snapshot(&h)==AUDIO_OK && h.source.phase_mask==7 &&
            h.source.flush_return_us>=h.source.flush_enter_us+200 && h.source.flush_result==AUDIO_E_NO_CREDIT &&
            h.source.result==job_result); /* resource rejection != changed submit result */
    }
    }
#endif
    ws63_source_job_stats stats,unchanged;ws63_source_job_sample row,saved;
    memset(&stats,0x5a,sizeof(stats));unchanged=stats;
    memset(&row,0x6a,sizeof(row));saved=row;
    assert(ws63_native_work_source_read(0,&stats,&row)==AUDIO_E_BUSY);
    assert(!memcmp(&stats,&unchanged,sizeof(stats)) && !memcmp(&row,&saved,sizeof(row)));
    if(job_guards) {
        assert(ws63_native_work_source_mark(job_parent,job_generation,job_index,42,due,generated,0)==AUDIO_E_BUSY);
        assert(ws63_native_work_source_scope(job_parent+1,1,job_budget)==AUDIO_E_BUSY);
    }
    if(job_fire){job_fire=0;trace_fire(100);}
    trace_now+=job_delay;
}
static void source_tests(void)
{
    ws63_source_job_stats stats,saved;ws63_source_job_sample row,unchanged;
    assert(ws63_native_work_configure(source_tick,&fsm2)==AUDIO_OK && ws63_native_work_signal_enable()==AUDIO_OK);
    assert(ws63_native_work_source_scope(7,19,3000)==AUDIO_E_CONTEXT);
    /* An ordinary post generates a source BEFORE a same-due IRQ can enqueue
     * its future callback. Direct ownership must remain this actual post. */
    job_fire=1;assert(ws63_native_work_kick()==AUDIO_OK);
    ws63_native_work_stats native;ws63_native_work_get_stats(&native);uint32_t first_post=native.posted;
    run();tid=7;
    assert(ws63_native_work_source_read(0,&stats,&row)==AUDIO_OK);
    assert(stats.marks==1 && stats.completed==1 && stats.samples==1 && !stats.rejected);
#ifdef WS63_AUDIO_PCM_POST_PHASES
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
    assert(stats.flush_profiled==1 && !stats.flush_partial && !stats.flush_invalid && row.flush_steps==3 &&
        row.flush_step_us[0]>=row.flush_enter_us && row.flush_step_us[2]<=row.flush_return_us);
#endif
    assert(stats.phase_submitted==1 && stats.phase_flushed==1 && !stats.phase_invalid &&
        stats.max_generation_us>=150 && stats.max_flush_us>=200 && row.phase_mask==7 && row.flush_return_us<=row.host_exit_us);
#endif
    assert(row.post==first_post && row.index==0 && row.parent==7 && row.generation==19 && row.valid);
    assert(row.due_us<row.host_enter_us && row.host_enter_us<row.generated_us && row.generated_us<row.host_exit_us);
    uint64_t first_duration=row.host_exit_us-row.due_us;
    assert(stats.max_job_us==first_duration && !stats.overrun);
    tid=1;job_index=1;job_guards=1;assert(ws63_native_work_kick()==AUDIO_OK);run();tid=7;
    assert(ws63_native_work_source_read(1,&stats,&row)==AUDIO_OK);
    assert(row.post>first_post && stats.marks==2 && stats.completed==2 && stats.rejected==7 && stats.setup_result==AUDIO_E_BUSY);
    job_guards=0;tid=1;
    /* Aggregate continues after the first four raw samples; a later overrun
     * and a rejected submission remain observed rather than being censored. */
    for(job_index=2;job_index<6;job_index++) {
        job_delay=job_index==5?3500:0;job_result=job_index==4?AUDIO_E_NO_CREDIT:AUDIO_OK;
        assert(ws63_native_work_kick()==AUDIO_OK);run();
    }
    tid=7;assert(ws63_native_work_source_read(0,&stats,&row)==AUDIO_OK);
    assert(stats.marks==6 && stats.completed==6 && stats.samples==4 && stats.overrun==1 && stats.max_job_us>3500);
    assert(stats.max_job_us>first_duration && stats.max_callback_us>3500 && stats.rejected==7 && !stats.setup_result);
    saved=stats;unchanged=row;
    assert(ws63_native_work_source_read(4,&stats,&row)==AUDIO_E_ARGUMENT);
    assert(!memcmp(&stats,&saved,sizeof(stats)) && !memcmp(&row,&unchanged,sizeof(row)));
    assert(ws63_native_work_source_read(0,NULL,&row)==AUDIO_E_ARGUMENT);
    irq=1;assert(ws63_native_work_source_read(0,&stats,&row)==AUDIO_E_CONTEXT);irq=0;
    tid=1;assert(ws63_native_work_source_read(0,&stats,&row)==AUDIO_E_CONTEXT);
    /* New parent generation may restart stream numbering, old scope cannot
     * overwrite it, and same-scope configure must not erase observations. */
    job_parent=8;job_generation=1;job_index=0;job_delay=0;job_result=AUDIO_E_NO_CREDIT;
    assert(ws63_native_work_kick()==AUDIO_OK);run();tid=7;
    assert(ws63_native_work_source_read(0,&stats,&row)==AUDIO_OK);
    assert(stats.parent==8 && stats.generation==1 && stats.marks==1 && stats.completed==1 && !stats.rejected);
    assert(row.ticket==0 && row.result==AUDIO_E_NO_CREDIT && row.valid);
    assert(ws63_native_work_source_scope(7,20,3000)==AUDIO_E_CONTEXT);
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    ws63_host_snapshot h,unchanged_host;
    assert(ws63_native_work_snapshot(&h)==AUDIO_OK && !h.running && !h.pending && !h.host_enter_us && h.previous_post==h.post && h.previous_exit_us>0);
#ifdef WS63_AUDIO_PCM_POST_PHASES
    assert(!h.source_kind && !h.source.post && ws63_native_work_flush_begin()==AUDIO_E_CONTEXT);
#endif
    unchanged_host=h;irq=1;assert(ws63_native_work_snapshot(&h)==AUDIO_E_CONTEXT);irq=0;
    assert(!memcmp(&h,&unchanged_host,sizeof(h)));
    tid=1;assert(ws63_native_work_snapshot(&h)==AUDIO_E_CONTEXT);
    assert(!memcmp(&h,&unchanged_host,sizeof(h)));
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    ws63_relay_stats relay_stats;
    tid=7;assert(ws63_native_work_relay_read(&relay_stats)==AUDIO_OK && relay_stats.relay_tid==1 &&
        relay_stats.host_tid==7 && relay_stats.relay_initial_priority==TEST_RELAY_PRIORITY && relay_stats.host_initial_priority==TEST_HOST_PRIORITY &&
        relay_stats.relay_priority==TEST_RELAY_PRIORITY && relay_stats.host_priority==TEST_HOST_PRIORITY && relay_stats.waits>0 && !relay_stats.clock_errors);
    irq=1;assert(ws63_native_work_relay_read(&relay_stats)==AUDIO_E_CONTEXT);irq=0;
    tid=1;assert(ws63_native_work_relay_read(&relay_stats)==AUDIO_E_CONTEXT);
    audio_result wait_result=ws63_native_work_wait();
    assert(wait_result==AUDIO_OK || wait_result==AUDIO_E_TIMEOUT);
#endif
    job_index=1;job_expect_partial=1;run_inside_enqueue=1;
    assert(ws63_native_work_kick()==AUDIO_OK);job_expect_partial=0;
#endif
#ifdef WS63_AUDIO_PCM_POST_PHASES
    tid=1;job_index=2;job_phase_partial=1;assert(ws63_native_work_kick()==AUDIO_OK);run();tid=7;
    assert(ws63_native_work_source_read(2,&stats,&row)==AUDIO_OK && row.phase_mask==3 && !row.flush_return_us &&
        !stats.phase_invalid && stats.phase_flushed+1==stats.phase_submitted);
    tid=1;job_index=3;job_phase_partial=0;job_phase_badclock=1;assert(ws63_native_work_kick()==AUDIO_OK);run();tid=7;
    assert(ws63_native_work_source_read(3,&stats,&row)==AUDIO_OK && row.valid && stats.phase_invalid==1 &&
        stats.max_flush_us<1000000 && stats.phase_flushed+2==stats.phase_submitted);
    job_phase_badclock=0;
    tid=1;job_index=4;job_skip_submit=1;job_result=AUDIO_E_ARGUMENT;assert(ws63_native_work_kick()==AUDIO_OK);run();tid=7;
    assert(ws63_native_work_source_read(0,&stats,NULL)==AUDIO_OK && stats.phase_attempts==stats.completed &&
        stats.phase_submitted+1==stats.phase_attempts && stats.phase_invalid==1);
    job_skip_submit=0;
    tid=1;job_index=5;job_phase_zero=1;assert(ws63_native_work_kick()==AUDIO_OK);run();tid=7;
    assert(ws63_native_work_source_read(0,&stats,NULL)==AUDIO_OK && stats.phase_invalid==2 &&
        stats.phase_submitted+1==stats.phase_attempts); /* failed clock was a call, not a skip */
    job_phase_zero=0;
#endif
    tid=1;assert(ws63_native_work_stop()==AUDIO_OK);
}
#endif
int main(void)
{
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_E_STATE);
    g_gle_fsminst=&fsm1;
    assert(ws63_native_work_kick()==AUDIO_OK);
    for(unsigned i=0;i<100;++i) assert(ws63_native_work_kick()==AUDIO_E_BUSY);
    assert(posts==1 && !calls); run(); assert(calls==1);
    assert(ws63_native_work_kick()==AUDIO_OK); assert(ws63_native_work_stop()==AUDIO_E_BUSY);
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_E_BUSY);
    run(); assert(calls==1 && ws63_native_work_stop()==AUDIO_OK);
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_OK); g_gle_fsminst=&fsm2; run(); assert(calls==1);
    drop_immediately=1; assert(ws63_native_work_kick()==AUDIO_OK && !queued); drop_immediately=0;
    assert(ws63_native_work_kick()==AUDIO_OK); test_work_handler cancel=cancelled; queued=NULL; cancel(NULL,221,queued_arg);
    stop_in_callback=1; assert(ws63_native_work_kick()==AUDIO_OK); run(); assert(calls==2);
    assert(ws63_native_work_stop()==AUDIO_OK);
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_OK);
    irq=1; assert(ws63_native_work_kick()==AUDIO_E_CONTEXT); irq=0;
    assert(ws63_native_work_kick()==AUDIO_OK); irq=1; run(); irq=0;
    assert(calls==2 && ws63_native_work_kick()==AUDIO_E_STATE);
    ws63_native_work_stats s; ws63_native_work_get_stats(&s);
    assert(s.posted==7 && s.executed==2 && s.cancelled==4 && s.context_errors==1 && s.coalesced==102);
    /* Fixed event never calls enqueue in IRQ, coalesces wakeups, and re-arms
     * a signal consumed by the producer while the Host callback was running. */
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_wait()==AUDIO_E_STATE);
    tid=2;assert(ws63_native_work_signal_enable()==AUDIO_E_CONTEXT);tid=1;
    assert(ws63_native_work_signal_enable()==AUDIO_OK);
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    unsigned old_posts=posts;
    irq=1;ws63_native_work_notify();ws63_native_work_notify_receive();
    assert(ws63_native_work_wait()==AUDIO_E_CONTEXT);irq=0;
    assert(posts==old_posts && event_writes==2);
    ws63_native_work_get_stats(&s);assert(s.receive_signals==1);
    assert(ws63_native_work_wait()==AUDIO_OK);
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    stop_in_callback=0;signal_in_callback=1;
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    assert(ws63_native_work_wait()==AUDIO_OK); /* exit re-arm */
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT); /* no stale replay */
    event_failure=1;irq=1;ws63_native_work_notify();irq=0;event_failure=0;
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT); /* periodic kick still usable */
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    stop_in_wait=1;assert(ws63_native_work_wait()==AUDIO_E_STATE);
    old_posts=event_writes;irq=1;ws63_native_work_notify();irq=0;
    assert(event_writes==old_posts && ws63_native_work_wait()==AUDIO_E_STATE);
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_wait()==AUDIO_E_STATE); /* explicit opt-in each configure */
    ws63_native_work_get_stats(&s);
    assert(s.signals==4 && s.rearms==1 && s.signal_errors==1 && s.wakes==4 && s.wait_timeouts==5);
    assert(ws63_native_work_signal_enable()==AUDIO_OK);
    old_posts=posts;ws63_native_work_notify_submission();
    assert(posts==old_posts && ws63_native_work_wait()==AUDIO_OK);
    ws63_native_work_get_stats(&s);assert(s.signals==5 && s.submit_signals==1);
    irq=1;ws63_native_work_notify_submission();irq=0;
    ws63_native_work_get_stats(&s);assert(s.submit_signals==1 && s.context_errors==2);
    old_posts=posts;irq=1;ws63_native_work_notify_deadline();irq=0;
    assert(posts==old_posts && ws63_native_work_wait()==AUDIO_OK);
    ws63_native_work_get_stats(&s);assert(s.deadline_signals==1 && s.signals==6);
    /* Control uses the same bounded wake, but cannot impersonate TX retirement.
     * Two requests coalesce in the event while both sources remain accounted. */
    old_posts=posts;unsigned old_writes=event_writes;
    ws63_native_work_notify_control();ws63_native_work_notify_control();
    assert(posts==old_posts && event_writes==old_writes+2);
    assert(ws63_native_work_wait()==AUDIO_OK);
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    ws63_native_work_get_stats(&s);
    assert(s.signals==8 && s.control_signals==2 && s.submit_signals==1 && s.deadline_signals==1);
    irq=1;ws63_native_work_notify_control();irq=0;
    ws63_native_work_get_stats(&s);assert(s.signals==8 && s.control_signals==2 && s.context_errors==3);
    assert(ws63_native_work_stop()==AUDIO_OK);
    old_writes=event_writes;ws63_native_work_notify_control();
    ws63_native_work_get_stats(&s);assert(s.signals==8 && s.control_signals==2 && event_writes==old_writes);
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
    irq=1;ws63_native_work_notify_proposal();irq=0;
    assert(event_writes==old_writes);
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_signal_enable()==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_OK);
    old_posts=posts;
    irq=1;ws63_native_work_notify_proposal();ws63_native_work_notify_proposal();irq=0;
    assert(posts==old_posts && event_writes==old_writes+2);
    assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    ws63_native_work_get_stats(&s);
    assert(s.signals==10 && s.control_signals==4 && s.receive_signals==1 && s.context_errors==3);
    run();
    assert(ws63_native_work_stop()==AUDIO_OK);
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    ws63_native_work_wake_stats timing;ws63_native_work_wake_sample a,b,c;
    assert(ws63_native_work_wake_read(0,&timing,NULL)==AUDIO_OK && !timing.samples);
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_signal_enable()==AUDIO_OK);
    trace_fire(1);trace_now+=200;assert(ws63_native_work_kick()==AUDIO_OK);
    /* This IRQ joins an existing queued item, not a fictitious future post. */
    trace_now+=100;trace_fire(2);fire_in_callback=1;trace_now+=200;run();
    assert(ws63_native_work_wake_read(0,&timing,&a)==AUDIO_OK && a.state==WS63_WAKE_FINISHED);
    assert(ws63_native_work_wake_read(1,&timing,&b)==AUDIO_OK && b.state==WS63_WAKE_FINISHED);
    assert(!a.joined_existing && b.joined_existing && a.post==b.post && a.generation==99 && a.token==1 && b.token==2);
    assert(a.fired_us<a.enqueue_begin_us && a.enqueue_begin_us<=a.enqueue_end_us && a.enqueue_end_us<a.host_enter_us && a.host_enter_us<a.host_exit_us);
    assert(b.enqueue_end_us<b.fired_us && b.fired_us<b.host_enter_us && b.host_enter_us==a.host_enter_us);
    assert(ws63_native_work_wake_read(2,&timing,&c)==AUDIO_OK && c.token==3 && c.state==WS63_WAKE_WAITING && !c.post);
    trace_now+=100;assert(ws63_native_work_kick()==AUDIO_OK);run();
    assert(ws63_native_work_wake_read(2,&timing,&c)==AUDIO_OK && c.state==WS63_WAKE_FINISHED && c.post>a.post && !c.joined_existing);
    /* Cancellation inside enqueue and Host preemption before enqueue returns. */
    trace_fire(4);drop_immediately=1;assert(ws63_native_work_kick()==AUDIO_OK);drop_immediately=0;
    assert(ws63_native_work_wake_read(3,&timing,&c)==AUDIO_OK && c.state==WS63_WAKE_CANCELLED && !c.host_enter_us && c.enqueue_begin_us<c.cancel_us && c.cancel_us<c.enqueue_end_us);
    trace_fire(5);run_inside_enqueue=1;assert(ws63_native_work_kick()==AUDIO_OK);
    assert(ws63_native_work_wake_read(4,&timing,&c)==AUDIO_OK && c.state==WS63_WAKE_FINISHED && c.enqueue_begin_us<c.host_enter_us && c.host_exit_us<c.enqueue_end_us);
    assert(ws63_native_work_stop()==AUDIO_OK);trace_fire(6);
    assert(ws63_native_work_wake_read(5,&timing,&c)==AUDIO_OK && c.state==WS63_WAKE_DISABLED && !c.post);
    /* Metadata survives configure; full capacity never changes work progress. */
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_OK && ws63_native_work_signal_enable()==AUDIO_OK);
    for(unsigned i=7;i<=20;i++)trace_fire(i);
    assert(ws63_native_work_wake_read(0,&timing,NULL)==AUDIO_OK && timing.samples==16 && timing.seen==20 && timing.overflow==4);
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    assert(ws63_native_work_wake_read(15,&timing,&c)==AUDIO_OK && c.state==WS63_WAKE_FINISHED && c.token==16);
    irq=1;assert(ws63_native_work_wake_read(0,&timing,&c)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_native_work_wake_read(16,&timing,&c)==AUDIO_E_ARGUMENT);
    assert(ws63_native_work_wake_read(0,NULL,&c)==AUDIO_E_ARGUMENT);
    ws63_native_work_observe_deadline(99,21,trace_now,trace_now,0);
    assert(ws63_native_work_wake_read(0,&timing,NULL)==AUDIO_OK && timing.invalid==1 && !timing.clock_errors);
    assert(ws63_native_work_stop()==AUDIO_OK);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_JOBS
    source_tests();
#endif
#ifdef WS63_AUDIO_PCM_SCHEDULE_TRACE
    assert(observer_begins && observer_ends); /* observer rejection cannot alter queue/stop semantics */
#endif
    puts("coalesced native Host work model passed; no hardware claim"); return 0;
}
