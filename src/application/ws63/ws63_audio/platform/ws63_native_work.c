#include "ws63_native_work.h"
#include "soc_osal.h"
#include "los_event.h"
#include "ws63_response_policy.h"
#include <stddef.h>
#ifdef WS63_AUDIO_SYSTEM_NMI
#include "ws63_audio_nmi.h"
#endif
#if defined(WS63_AUDIO_PCM_PRECLAIM_IRQ) || defined(WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS)
#include "ws63_schedule_trace.h"
#endif
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
#include "ws63_native_deadline.h"
#include "ws63_platform.h"
#endif
#if defined(WS63_AUDIO_PCM_HOST_HISTORY) && (!defined(WS63_AUDIO_PCM_HOST_STAGES) || !defined(WS63_AUDIO_PCM_SOURCE_JOBS) || !defined(WS63_AUDIO_PCM_R1_FAILURES))
#error "Host history requires existing source/Host-stage/R1 observation owners"
#endif
#ifdef WS63_AUDIO_PCM_SCHEDULE_TRACE
#include "ws63_schedule_trace.h"
#endif
#if defined(WS63_AUDIO_PCM_RELAY_BUDGET) || defined(WS63_AUDIO_PCM_RELAY_READY_PRIORITY)
#include "los_task.h"
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_JOBS
#include <string.h>
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
#include "tcxo.h"
#include <limits.h>
#endif
/* Pinned Host library: external enqueue(instance, function, cancellation,
 * borrowed argument, functional-event flag1). Cancellation must not free our
 * static slot. Original SSAP callbacks use the same three-argument function ABI. */
extern void *g_gle_fsminst;
typedef void (*native_callback)(void *,uint32_t,void *);
extern void fsm_event_func_external(void *,native_callback,native_callback,void *,uint32_t);
static struct {
    void (*callback)(void *); void *user,*instance;
    long host_tid,producer_tid; unsigned enabled,pending,have_tid;
    unsigned signal_ready,signal_enabled,dirty,waiting;
#ifdef WS63_AUDIO_PCM_RX_WAKE_DRAIN
    unsigned callback_active;
#endif
    uint32_t publication; /* boot lifetime; reserved before a producer borrow */
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
    unsigned tail_budget,tail_kind,tail_enqueuing;
    ws63_host_continuation_stats continuation;
#endif
    ws63_native_work_stats stats;
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    void (*producer)(void *);void *producer_user;
    unsigned producing,producer_started;
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
    audio_result (*prepare)(uint32_t,uint64_t);
    uint64_t prepare_due;
    uint32_t prepare_generation;
    unsigned preparing;
#endif
#ifdef WS63_RX_WAKE_TRACE
    uint64_t reserve_us;
    uint32_t prepare_kicks,rx_serial;
    uint8_t rx_route;
#endif
#ifdef WS63_AUDIO_PCM_RELAY_SUBMIT_DEFER
    uint32_t deferred_submit_publication;
#endif
} work;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
enum { SOURCE_DEADLINE_WAKE = 1u << 2 };
#endif
#if defined(WS63_AUDIO_PCM_SOURCE_PREPARE) && defined(WS63_AUDIO_PCM_SOURCE_OWNER) && \
    defined(WS63_AUDIO_PCM_HOST_SOURCE_CLAIM) && !defined(WS63_AUDIO_PCM_RELAY_SUBMIT_DEFER)
/* Keep the independent producer-submit deferral experiment unchanged. */
#define RETAIN_SOURCE_EDGE
#endif
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
enum { HOST_DEADLINE_SOURCE = 6u }; /* Bit 5 is the internal-control reason. */
#endif
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
static struct {
    uint64_t last_clock;
    uint32_t generation,post;
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    ws63_deadline_idle_pair pair;
#else
    uint64_t due;
    uint32_t token;
#endif
    ws63_work_idle_stats stats;
} idle;
static void idle_count(uint32_t *n)
{ if(*n==UINT32_MAX)idle.stats.saturated=1;else ++*n; }
static inline void idle_revoke(void) { idle.generation=0; }
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
audio_result ws63_native_work_idle_offer(uint32_t generation,uint64_t source_due,uint64_t host_due)
#else
audio_result ws63_native_work_idle_offer(uint32_t generation,uint32_t token,uint64_t due)
#endif
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!work.enabled || !work.pending || !work.have_tid || work.host_tid!=osal_get_current_tid() ||
       work.producing || work.instance!=g_gle_fsminst)r=AUDIO_E_CONTEXT;
    else {
        idle_revoke();
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        if(generation || source_due || host_due) {
            if(!generation || !source_due) {idle_count(&idle.stats.invalid);r=AUDIO_E_ARGUMENT;}
            else r=ws63_native_deadline_idle_pair(generation,source_due,host_due,&idle.pair);
            if(r==AUDIO_OK) {
                idle.generation=generation;idle.post=work.stats.posted;
                idle_count(&idle.stats.offers);
            }
        }
#else
        if(generation || token || due) {
            if(!generation || !token || token==UINT32_MAX || !due) {
                idle_count(&idle.stats.invalid);r=AUDIO_E_ARGUMENT;
            } else {
                idle.generation=generation;idle.token=token;idle.due=due;idle.post=work.stats.posted;
                idle_count(&idle.stats.offers);
            }
        }
#endif
    }
    osal_irq_restore(key);return r;
}
__attribute__((noinline)) audio_result ws63_native_work_kick_timeout(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();
    if(work.producer_tid!=osal_get_current_tid()) {osal_irq_restore(key);return AUDIO_E_CONTEXT;}
    idle_count(&idle.stats.checks);unsigned skip=0;
    if(!work.enabled || !work.signal_enabled || !work.have_tid || work.pending ||
       !idle.generation || idle.post!=work.stats.posted || work.instance!=g_gle_fsminst
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
       || work.prepare_due || work.preparing
#endif
       )
        idle_count(&idle.stats.state);
    else if(work.dirty)idle_count(&idle.stats.dirty);
    else {
        uint64_t now=uapi_tcxo_get_us();
        if(!now || now<idle.last_clock) {
            idle_count(&idle.stats.clock);idle_revoke();
        } else {
            idle.last_clock=now;
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
            if(ws63_native_deadline_future(work.host_tid,&idle.pair,now)!=AUDIO_OK)
#else
            if(ws63_native_deadline_future(work.host_tid,idle.generation,idle.token,idle.due,now)!=AUDIO_OK)
#endif
                idle_count(&idle.stats.lease);
            else if(!audio_ws63_relay_idle_ready(work.host_tid,idle.generation))
                idle_count(&idle.stats.state);
            else {skip=1;idle_count(&idle.stats.skipped);}
        }
    }
    osal_irq_restore(key);
    return skip?AUDIO_E_BUSY:ws63_native_work_kick();
}
audio_result ws63_native_work_idle_read(ws63_work_idle_stats *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!work.have_tid || work.host_tid!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else {*out=idle.stats;out->hint=(uint32_t)(idle.generation!=0);out->timeouts=work.stats.wait_timeouts;}
    osal_irq_restore(key);return r;
}
#endif
#ifdef WS63_AUDIO_PCM_RX_WAKE_DRAIN
static ws63_receive_drain_stats receive_drain;
static void receive_count(uint32_t *value)
{ if(*value==UINT32_MAX)receive_drain.saturated=1;else ++*value; }
audio_result ws63_native_work_receive_drained(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!work.enabled || !work.signal_enabled)r=AUDIO_E_STATE;
    else if(!work.have_tid || !work.pending || work.producing ||
        work.host_tid!=osal_get_current_tid() || work.instance!=g_gle_fsminst)r=AUDIO_E_CONTEXT;
    if(r==AUDIO_OK) {
        receive_count(&receive_drain.checks);
        if(work.dirty&16u)receive_count(&receive_drain.cleared);
        work.dirty&=~16u;
        if(work.dirty)receive_count(&receive_drain.preserved);
    } else receive_count(&receive_drain.rejected);
    osal_irq_restore(key);return r;
}
audio_result ws63_native_work_receive_stats(ws63_receive_drain_stats *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!work.have_tid || work.host_tid!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else {*out=receive_drain;out->source_mask=work.dirty;}
    osal_irq_restore(key);return r;
}
#endif
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
static void continuation_count(uint32_t *v)
{ if(*v==UINT32_MAX)work.continuation.overflow=1;else ++*v; }
#endif
static inline void *work_argument(void)
{
    /* The pinned native queue only returns this scalar unchanged. Never lend
     * mutable work memory to two publications or let a late old callback
     * cancel a newer publication. An abandoned producer consumes its identity
     * without counting as a posted native item. Neither counter may wrap. */
    return (void *)(uintptr_t)work.publication;
}
static inline int work_claim(void *argument)
{
    return work.publication && argument==work_argument();
}
/* Permanent lifetime: stop never destroys storage possibly referenced by IRQ.
 * Only the configure caller can wait, so kernel waiter traversal is bounded1. */
static EVENT_CB_S wake;
#ifdef WS63_AUDIO_PCM_HOST_STAGES
static struct {
    uint64_t begin_us;
    uint32_t stage,post,marks,errors;
} host_stage;
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
static ws63_source_irq_custody source_irq_custody;
static void observe_source_irq(uint64_t due,uint64_t fired,int valid);
#endif
#ifdef WS63_AUDIO_PCM_HOST_HISTORY
#ifdef WS63_RX_PRIOR_HISTORY
static ws63_host_stage_history history_pair[2];
static ws63_host_stage_history *active_history;
#define host_history (*active_history)
static struct {
    uint64_t entered_us;
    long tid;
    uint32_t token,tx_parent,tx_stream,tx_ticket,tx_index;
} prior_owner;
#else
static ws63_host_stage_history host_history;
#endif
_Static_assert(sizeof(ws63_host_stage_point)==16,"Host history point RV32/host layout");
#endif
#endif
#ifdef WS63_AUDIO_PCM_SUBMIT_DRAIN
static ws63_submit_drain_stats submit_drain;
static void drain_count(uint32_t *value)
{ if(*value==UINT32_MAX)submit_drain.saturated=1;else ++*value; }
#endif
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
static struct {
    ws63_relay_stats stats;
    uint64_t wait_begin_us,wait_return_us,post_wait_begin_us,post_wait_return_us;
    uint32_t post_wait_sequence;
    audio_result wait_result,post_wait_result;
} relay;
static __attribute__((noinline)) uint64_t relay_clock(void)
{
    uint64_t value=uapi_tcxo_get_us();
    if(!value){if(relay.stats.clock_errors!=UINT32_MAX)++relay.stats.clock_errors;else relay.stats.saturated=1;}
    return value;
}
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
static struct {
    ws63_native_work_wake_sample rows[WS63_WORK_WAKE_SAMPLES];
    ws63_native_work_wake_stats stats;
    unsigned unposted,begin,end;
    uint64_t enqueue_begin,enqueue_end;
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
    ws63_source_release last_fire;
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    uint32_t release_serial;
#endif
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
    struct {
        uint64_t due_us,begin_us,return_us;
        uint32_t generation,token,wait_us,flags;
    } arm[1
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        +1
#endif
    ];
#endif
    /* Eight distinct absolute targets; repeated arms of an overdue source
     * retain its FIRST observed IRQ instead of attributing a later retry as
     * timer latency. Evictions are explicit and cannot create a false first. */
    ws63_source_release first_fire[8];
    uint64_t evicted_due;
    uint32_t fire_evicted;
    uint8_t first_used,first_next;
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
    struct { uint64_t entered_us;uint32_t depth,id,handler,flags; } dispatch;
#endif
#endif
} timing;
static void trace_increment(uint32_t *value) { if(*value<UINT32_MAX)++*value; }
static uint64_t trace_clock(void)
{
    uint64_t value=uapi_tcxo_get_us();if(!value)trace_increment(&timing.stats.clock_errors);
    return value;
}
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
static unsigned timer_arm_lane(uint32_t token)
{
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    return !!(token&WS63_SOURCE_TIMER_TOKEN_BIT);
#else
    (void)token;return 0;
#endif
}
void ws63_native_work_observe_arm(uint32_t generation,uint32_t token,uint64_t due,
    uint64_t begin,uint64_t returned,uint32_t wait)
{
    unsigned key=osal_irq_lock();
    unsigned lane=timer_arm_lane(token);
    timing.arm[lane].due_us=due;timing.arm[lane].generation=generation;timing.arm[lane].token=token;
    timing.arm[lane].begin_us=begin;timing.arm[lane].return_us=returned;timing.arm[lane].wait_us=wait;
    timing.arm[lane].flags=!osal_in_interrupt() && generation && token && due && begin &&
        returned>=begin && wait>=50u?1u:2u;
    osal_irq_restore(key);
}
void ws63_native_work_source_irq_enter(uint32_t id,uint32_t handler,uint64_t now)
{
    if(id!=27u)return; /* actual linked main and pinned ROM timer1, not a source comment */
    unsigned key=osal_irq_lock();
    if(timing.dispatch.depth) {
        timing.dispatch.flags=2u; /* a nested/replaced timer handler cannot lend an old entry */
        if(timing.dispatch.depth<UINT32_MAX)++timing.dispatch.depth;
    } else {
        timing.dispatch.depth=1;timing.dispatch.entered_us=now;
        timing.dispatch.id=id;timing.dispatch.handler=handler;
        timing.dispatch.flags=osal_in_interrupt() && handler==0x10aabcu && now?1u:2u;
    }
    osal_irq_restore(key);
}
void ws63_native_work_source_irq_exit(uint32_t id,uint32_t handler)
{
    if(id!=27u)return;
    unsigned key=osal_irq_lock();
    if(timing.dispatch.depth) {
        if(handler!=timing.dispatch.handler)timing.dispatch.flags=2u;
        --timing.dispatch.depth;
        if(!timing.dispatch.depth)timing.dispatch.flags=0;
    }
    osal_irq_restore(key);
}
#endif
void ws63_native_work_observe_deadline(uint32_t generation,uint32_t token,uint64_t due,uint64_t fired,
    unsigned shared_source)
{
#ifndef WS63_AUDIO_PCM_SOURCE_PREPARE
    (void)shared_source;
#endif
    unsigned key=osal_irq_lock();
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    int independent=!!(token&WS63_SOURCE_TIMER_TOKEN_BIT);
    if(!independent)trace_increment(&timing.stats.seen);
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
    trace_increment(&timing.release_serial);
    uint32_t serial=timing.release_serial;
#endif
#else
    trace_increment(&timing.stats.seen);
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
    uint32_t serial=timing.stats.seen;
#endif
#endif
    int valid=osal_in_interrupt() && generation && token && due && fired;
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
    int can_hint=!work.producing;
#ifdef RETAIN_SOURCE_EDGE
    /* A producer may already have sampled a pre-due clock. Retain only a
     * hint for the next relay kick, never borrow the producer recursively.
     * A shared Host deadline keeps its original priority. */
    if(independent && work.signal_enabled)can_hint=1;
#endif
    if((independent || shared_source) && valid && fired>=due && work.pending && can_hint && work.prepare) {
        work.prepare_due=due;
        work.prepare_generation=generation;
    }
#endif
#if defined(WS63_AUDIO_PCM_SOURCE_WAKE_ONCE) && defined(WS63_AUDIO_PCM_HOST_STAGES)
    if(independent)observe_source_irq(due,fired,valid);
#endif
    if(!valid) {
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
        /* Invalidate stale dispatch/arm data only on this exit. The valid
         * path initializes the complete record under the same IRQ lock. */
        timing.last_fire=(ws63_source_release){.serial=serial};
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        if(!independent)
#endif
        trace_increment(&timing.stats.invalid);
        osal_irq_restore(key);return;
    }
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
    timing.last_fire=(ws63_source_release){.due_us=due,.fired_us=fired,
        .generation=generation,.token=token,.serial=serial,
        .flags=serial==UINT32_MAX?3u:1u};
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
    const __typeof__(timing.arm[0]) *arm=&timing.arm[timer_arm_lane(token)];
    if(arm->generation==generation && arm->token==token && arm->due_us==due) {
        timing.last_fire.arm_begin_us=arm->begin_us;
        timing.last_fire.arm_return_us=arm->return_us;
        timing.last_fire.arm_wait_us=arm->wait_us;timing.last_fire.arm_flags=arm->flags;
        if(arm->return_us>fired)timing.last_fire.arm_flags=2u;
    }
    if(timing.dispatch.depth) {
        timing.last_fire.entered_us=timing.dispatch.entered_us;
        timing.last_fire.irq_id=timing.dispatch.id;timing.last_fire.irq_handler=timing.dispatch.handler;
        timing.last_fire.entry_flags=timing.dispatch.flags;
        if(!timing.dispatch.entered_us || timing.dispatch.entered_us>fired)
            timing.last_fire.entry_flags|=4u;
    }
#endif
    unsigned i=0;
    for(;i<timing.first_used;i++)
        if(timing.first_fire[i].generation==generation && timing.first_fire[i].due_us==due)break;
    if(i==timing.first_used) {
        if(timing.first_used<8u)i=timing.first_used++;
        else {
            i=timing.first_next;timing.first_next=(uint8_t)((i+1u)%8u);
            if(timing.first_fire[i].due_us>timing.evicted_due)timing.evicted_due=timing.first_fire[i].due_us;
            trace_increment(&timing.fire_evicted);
        }
        timing.first_fire[i]=timing.last_fire;
        if(due<=timing.evicted_due)timing.first_fire[i].flags|=4u;
    }
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    /* Independent source tokens can fire in another order than they were
     * armed. Retain their exact release witness without misordering the
     * original single-lane WAKE_SAMPLE sequence. */
    if(independent) {osal_irq_restore(key);return;}
#endif
    if(timing.stats.samples>=WS63_WORK_WAKE_SAMPLES) {
        trace_increment(&timing.stats.overflow);osal_irq_restore(key);return;
    }
    ws63_native_work_wake_sample *r=&timing.rows[timing.stats.samples++];
    *r=(ws63_native_work_wake_sample){.generation=generation,.token=token,.due_us=due,.fired_us=fired,
        .state=work.enabled && work.signal_enabled?WS63_WAKE_WAITING:WS63_WAKE_DISABLED};
    osal_irq_restore(key);
}
static void trace_post_begin(void)
{
    /* Capture even an empty prefix while the diagnostic window is open:
     * an IRQ can join this already posted item before execute starts. */
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    timing.enqueue_begin=trace_clock(); /* current-post metadata beyond prefix */
#else
    timing.enqueue_begin=timing.stats.samples<WS63_WORK_WAKE_SAMPLES || timing.begin<timing.end?trace_clock():0;
#endif
    timing.enqueue_end=0;
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    relay.post_wait_begin_us=relay.wait_begin_us;relay.post_wait_return_us=relay.wait_return_us;
    relay.post_wait_sequence=relay.wait_begin_us?relay.stats.waits:0;relay.post_wait_result=relay.wait_result;
#endif
    for(unsigned i=timing.begin;i<timing.end;i++) {
        ws63_native_work_wake_sample *r=&timing.rows[i];
        if(r->state==WS63_WAKE_DISABLED)continue;
        r->post=work.stats.posted;r->enqueue_begin_us=timing.enqueue_begin;r->state=WS63_WAKE_POSTED;
    }
}
static void trace_post_end(uint32_t post)
{
    if(!timing.enqueue_begin)return;
    uint64_t now=trace_clock();
    if(post==work.stats.posted)timing.enqueue_end=now;
    /* Host priority can preempt the bridge INSIDE enqueue and finish before
     * enqueue returns. Include rows joined at that Host entry, without
     * overwriting a subsequent post or assigning a callback-running IRQ. */
    for(unsigned i=0;i<timing.stats.samples;i++)if(timing.rows[i].post==post && timing.rows[i].enqueue_begin_us)
        timing.rows[i].enqueue_end_us=now;
}
static void trace_host(unsigned begin,unsigned end,int finish)
{
    if(begin==end)return;
    uint64_t now=trace_clock();
    for(unsigned i=begin;i<end;i++) {
        ws63_native_work_wake_sample *r=&timing.rows[i];
        if(!finish && r->state==WS63_WAKE_POSTED) { r->host_enter_us=now;r->state=WS63_WAKE_RUNNING; }
        if(finish && r->state==WS63_WAKE_RUNNING) { r->host_exit_us=now;r->state=WS63_WAKE_FINISHED; }
    }
}
static void trace_join_pending(void)
{
    for(unsigned i=timing.end;i<timing.stats.samples;i++) {
        ws63_native_work_wake_sample *r=&timing.rows[i];
        if(r->state!=WS63_WAKE_WAITING)continue;
        r->post=work.stats.posted;r->state=WS63_WAKE_POSTED;r->joined_existing=1;
        r->enqueue_begin_us=timing.enqueue_begin;r->enqueue_end_us=timing.enqueue_end;
    }
    timing.end=timing.stats.samples;timing.unposted=timing.end;
}
static void trace_cancel(unsigned state)
{
    if(timing.begin==timing.end)return;
    uint64_t now=trace_clock();
    for(unsigned i=timing.begin;i<timing.end;i++)if(timing.rows[i].state==WS63_WAKE_POSTED) {
        timing.rows[i].cancel_us=now;timing.rows[i].state=state;
    }
}
audio_result ws63_native_work_wake_read(unsigned index,ws63_native_work_wake_stats *stats,ws63_native_work_wake_sample *row)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!stats)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();*stats=timing.stats;
    audio_result result=row && index>=timing.stats.samples?AUDIO_E_ARGUMENT:AUDIO_OK;
    if(result==AUDIO_OK && row)*row=timing.rows[index];
    osal_irq_restore(key);return result;
}
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_JOBS
static struct {
    ws63_source_job_stats stats;
    ws63_source_job_sample sample[WS63_SOURCE_JOB_SAMPLES],current;
#if defined(WS63_AUDIO_PCM_RELAY_SOURCE) && defined(WS63_AUDIO_SOURCE_FLUSH_PROFILE)
    ws63_source_partial partial[WS63_SOURCE_JOB_SAMPLES];
#endif
    uint64_t entered_us;
    uint32_t post;
    unsigned running,marked;
#ifdef WS63_AUDIO_PCM_POST_PHASES
    uint64_t generation_enter_us,submit_enter_us;
    uint32_t generation_index,generation_started,submit_called;
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    uint64_t previous_exit_us;
    uint32_t previous_post;
#endif
} source_jobs;
#if defined(WS63_AUDIO_SOURCE_DISTRIBUTION) || defined(WS63_AUDIO_PCM_RELAY_SOURCE)
static inline uint64_t source_service_us(const ws63_source_job_sample *r)
{
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    if(r->host_claim_us)return r->host_claim_us;
#endif
    return r->host_enter_us;
}
#endif
#ifdef WS63_AUDIO_SOURCE_DISTRIBUTION
static ws63_source_distribution source_distribution;
static uint8_t source_distribution_bin(uint64_t n)
{ return !n?0u:n<250u?1u:n<500u?2u:n<1000u?3u:n<2000u?4u:n<4000u?5u:n<8000u?6u:7u; }
/* IRQ exclusion is already held by execute's normal return. No extra clock,
 * queue, callback, live-state caching or new media decision. */
static __attribute__((noinline)) void source_distribution_finish(const ws63_source_job_sample *r)
{
    ws63_source_distribution *d=&source_distribution;
    if(d->saturated)return;
    if(d->jobs==UINT32_MAX){d->saturated=1;return;}
    ++d->jobs;
    if(!r->valid){++d->invalid;return;}
    if(r->phase_mask!=7){++d->partial;return;}
    const uint64_t at[WS63_SOURCE_PHASES+1u]={r->due_us,r->generation_enter_us,r->generated_us,source_service_us(r),
        r->flush_enter_us,r->flush_return_us,r->host_exit_us};
    for(unsigned i=0;i<WS63_SOURCE_PHASES;i++)if(!at[i] || at[i+1]<at[i]){++d->invalid;return;}
    const uint64_t elapsed=at[WS63_SOURCE_PHASES]-at[0];
    if(d->complete==UINT32_MAX || UINT64_MAX-d->sum_job_us<elapsed){d->saturated=1;return;}
    /* Keep the chosen bins only for this record. Do not publish an early
     * phase if a later phase would overflow its counter or total. */
    uint8_t bucket[WS63_SOURCE_PHASES];
    for(unsigned i=0;i<WS63_SOURCE_PHASES;i++) {
        uint64_t n=at[i+1]-at[i];const ws63_source_phase_distribution *p=&d->phase[i];
        if(UINT64_MAX-p->sum_us<n){d->saturated=1;return;}
        bucket[i]=source_distribution_bin(n);
        if(p->bins[bucket[i]]==UINT32_MAX){d->saturated=1;return;}
    }
    for(unsigned i=0;i<WS63_SOURCE_PHASES;i++) {
        uint64_t n=at[i+1]-at[i];ws63_source_phase_distribution *p=&d->phase[i];
        p->sum_us+=n;++p->bins[bucket[i]];
        if(!d->complete || n<p->minimum_us)p->minimum_us=n;
        if(n>p->maximum_us)p->maximum_us=n;
    }
    ++d->complete;d->sum_job_us+=elapsed;
}
audio_result ws63_native_work_source_distribution_read(uint32_t parent,uint32_t generation,ws63_source_distribution *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!work.have_tid || work.host_tid!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(source_jobs.marked)r=AUDIO_E_BUSY;
    else if(!parent || !generation || parent!=source_distribution.parent || generation!=source_distribution.generation)r=AUDIO_E_STALE;
    else *out=source_distribution;
    osal_irq_restore(key);return r;
}
#endif
static void source_count(uint32_t *v)
{ if(*v==UINT32_MAX)source_jobs.stats.saturated=1;else ++*v; }
static audio_result source_reject(audio_result result)
{ source_count(&source_jobs.stats.rejected);return result; }
static int source_context(void)
{ return !osal_in_interrupt() && source_jobs.running && work.have_tid && work.host_tid==osal_get_current_tid(); }
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
static struct {
    ws63_auth_source_stats stats;
    uint32_t post,index;
    unsigned pending;
} auth_claim;

/* Only the serial Host task can claim this slot. No callback, scheduling
 * change or time read. An unimported note is a missing observation. */
void ws63_native_work_auth_note(uint32_t parent,uint32_t generation,unsigned live,
    unsigned prepared,uint32_t index,int result)
{
    ws63_auth_source_stats *s=&auth_claim.stats;
    if(!source_context() || !s->generation || parent!=s->parent || generation!=s->generation)return;
    if(source_jobs.marked || auth_claim.pending || result<0 || result>1 ||
       (s->checks && auth_claim.post==source_jobs.post) ||
       (!live && prepared) || (result && !prepared)) {
        s->errors=1;
        return;
    }
    if(s->checks==UINT32_MAX){s->saturated=1;return;}
    auth_claim.post=source_jobs.post;
    ++s->checks;
    if(!live){++s->blocked;return;}
    if(!prepared){++s->empty;return;}
    ++s->ready;
    if(!result){++s->deferred;return;}
    ++s->taken;
    auth_claim.index=index;
    auth_claim.pending=1;
}

/* Called under the normal return lock. Require the exact job imported
 * in this post. Other claim sites must never populate this trace. */
static void auth_claim_finish(const ws63_source_job_sample *r)
{
    ws63_auth_source_stats *s=&auth_claim.stats;
    auth_claim.pending=0;
    if(!r || !r->valid || r->parent!=s->parent || r->generation!=s->generation ||
       r->post!=auth_claim.post || r->index!=auth_claim.index ||
       !r->host_claim_us || r->host_claim_us<r->generated_us ||
       (r->phase_mask!=0 && r->phase_mask!=1 && r->phase_mask!=3 && r->phase_mask!=7)) {
        s->errors=1;
        return;
    }
    if(r->phase_mask) {
        ++s->calls;
        if(r->result==AUDIO_OK)++s->accepted;
        if(r->phase_mask==7)++s->flushed;
    }
    if(s->samples<WS63_AUTH_SOURCE_SAMPLES) {
        ws63_auth_source_sample *x=&s->sample[s->samples++];
        x->post=r->post;x->frame=r->index;x->ticket=r->ticket;
        x->due=r->due_us;x->generated=r->generated_us;x->claimed=r->host_claim_us;
        x->submitted=r->submitted_us;x->flush=r->flush_return_us;
        x->mask=r->phase_mask;x->result=r->result;x->status=r->flush_result;
    }
}

audio_result ws63_native_work_auth_read(uint32_t parent,uint32_t generation,ws63_auth_source_stats *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt() || !work.have_tid || work.host_tid!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(source_jobs.marked || auth_claim.pending)return AUDIO_E_BUSY;
    if(!parent || !generation || parent!=auth_claim.stats.parent ||
       generation!=auth_claim.stats.generation)return AUDIO_E_STALE;
    *out=auth_claim.stats;
    return AUDIO_OK;
}
#endif
#ifdef WS63_AUDIO_SOURCE_CORE_ENTRY
static ws63_source_core_entry source_core;
static struct { uint64_t entry;audio_result result;unsigned seen; } source_core_point;
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
static struct { uint64_t at;uint32_t post;unsigned seen; } source_dispatch_point;
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
static ws63_source_preclaim preclaim;
static unsigned preclaim_active;
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
static ws63_source_preclaim_irq preclaim_irq;
static ws63_irq_cost preclaim_irq_scratch;
static unsigned preclaim_irq_active;

static __attribute__((noinline)) audio_result preclaim_irq_end(const ws63_source_job_sample *job,int handoff)
{
    if(!preclaim_irq_active)return AUDIO_E_UNSUPPORTED;
    ws63_irq_cost *c=&preclaim_irq_scratch;
    audio_result split=handoff?ws63_irq_cost_split(job->parent,job->generation,job->ticket,c):AUDIO_E_UNSUPPORTED;
    preclaim_irq.end_result=split==AUDIO_OK?AUDIO_OK:
        ws63_irq_cost_end(job->parent,job->generation,job->ticket,c,NULL);
    if(preclaim_irq.end_result!=AUDIO_OK)return preclaim_irq.end_result;
    __atomic_store_n(&preclaim_irq_active,0,__ATOMIC_RELAXED);
    preclaim_irq.begin_us=c->begin_us;preclaim_irq.end_us=c->end_us;
    preclaim_irq.irq_us=c->total_us;preclaim_irq.away_us=c->away_us;
    preclaim_irq.irq_begin_us=c->maximum_begin_us;preclaim_irq.irq_end_us=c->maximum_end_us;
    preclaim_irq.task_begin_us=c->task_begin_us;preclaim_irq.task_end_us=c->task_end_us;
    preclaim_irq.calls=c->calls;preclaim_irq.switches=c->switches;
    preclaim_irq.irq_id=c->maximum_irq;preclaim_irq.handler=c->maximum_handler;
    preclaim_irq.task=c->maximum_task;preclaim_irq.valid=(uint8_t)(c->valid!=0);
    preclaim_irq.handoff=(uint8_t)(split==AUDIO_OK);
    return split;
}

audio_result ws63_native_work_source_tx_timing(uint32_t parent,uint32_t generation,uint32_t ticket,int measure)
{
    if(!__atomic_load_n(&preclaim_irq_active,__ATOMIC_RELAXED))return AUDIO_E_UNSUPPORTED;
    unsigned key=osal_irq_lock();
    const ws63_source_job_sample *job=&source_jobs.current;
    audio_result result=AUDIO_E_UNSUPPORTED;
    if(source_context() && source_jobs.marked && job->post==source_jobs.post &&
       job->parent==parent && job->generation==generation && job->ticket==ticket)
        result=preclaim_irq_end(job,measure);
    osal_irq_restore(key);
    return result;
}
#endif

void ws63_native_work_source_preclaim(uint32_t generation,uint32_t ticket,ws63_preclaim_stage stage)
{
    /* Any call after the retained prefix costs only this check. The owning
     * Host performs all writes, with the same exclusion as source dispatch. */
    if(!__atomic_load_n(&preclaim_active,__ATOMIC_RELAXED))return;
    unsigned key=osal_irq_lock();
    const ws63_source_job_sample *job=&source_jobs.current;
    if(source_context() && source_jobs.marked && source_dispatch_point.post==source_jobs.post &&
       job->post==source_jobs.post && job->generation==generation && job->ticket==ticket &&
       preclaim_active) {
        unsigned i=(unsigned)stage;
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
        if(stage==WS63_PRECLAIM_ABORT) {
            preclaim_irq_end(job,0);
            __atomic_store_n(&preclaim_active,0,__ATOMIC_RELAXED);
            osal_irq_restore(key);return;
        }
#endif
        if(i!=preclaim.used || i>=WS63_PRECLAIM_POINTS)preclaim.invalid=1;
        else {
            uint64_t at=uapi_tcxo_get_us();
            uint64_t previous=i?preclaim.us[i-1]:source_dispatch_point.at;
            if(!at || at<previous)preclaim.invalid=1;
            else {preclaim.us[i]=at;++preclaim.used;}
        }
        if(preclaim.invalid || preclaim.used==WS63_PRECLAIM_POINTS)
            __atomic_store_n(&preclaim_active,0,__ATOMIC_RELAXED);
    }
    osal_irq_restore(key);
}
#endif
audio_result ws63_native_work_source_dispatch(uint32_t generation,uint32_t ticket,uint64_t at)
{
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!source_context())r=AUDIO_E_CONTEXT;
    else if(!source_jobs.marked || source_jobs.current.post!=source_jobs.post ||
        source_jobs.current.phase_mask!=3 || source_jobs.current.flush_steps!=1)r=AUDIO_E_STATE;
    else if(generation!=source_jobs.current.generation || ticket!=source_jobs.current.ticket)r=AUDIO_E_STALE;
    else if(source_core.samples>=WS63_SOURCE_JOB_SAMPLES)r=AUDIO_E_UNSUPPORTED;
    else if(source_dispatch_point.seen)r=AUDIO_E_BUSY;
    else if(!at)r=AUDIO_E_ARGUMENT;
    else source_dispatch_point=(__typeof__(source_dispatch_point)){at,source_jobs.post,1};
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
    if(r==AUDIO_OK) {
        preclaim=(ws63_source_preclaim){0};
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
        if(!preclaim_irq_active) {
            preclaim_irq=(ws63_source_preclaim_irq){.end_result=AUDIO_E_STATE};
            preclaim_irq.start_result=ws63_irq_cost_begin(source_jobs.current.parent,generation,ticket);
            __atomic_store_n(&preclaim_irq_active,preclaim_irq.start_result==AUDIO_OK,__ATOMIC_RELAXED);
        }
#endif
        __atomic_store_n(&preclaim_active,1,__ATOMIC_RELAXED);
    }
#endif
    osal_irq_restore(key);return r;
}
#endif
audio_result ws63_native_work_source_core_entry(uint32_t generation,uint64_t entry,audio_result result)
{
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!source_context())r=AUDIO_E_CONTEXT;
    else if(!source_jobs.marked || source_jobs.current.post!=source_jobs.post ||
        source_jobs.current.phase_mask!=3 || source_jobs.current.flush_steps!=1)r=AUDIO_E_STATE;
    else if(generation!=source_jobs.current.generation)r=AUDIO_E_STALE;
    else if(source_core_point.seen)r=AUDIO_E_BUSY;
    else {source_core_point.entry=result==AUDIO_OK?entry:0;source_core_point.result=result;source_core_point.seen=1;}
    osal_irq_restore(key);return r;
}
static __attribute__((noinline)) void source_core_finish(const ws63_source_job_sample *r)
{
    ws63_source_core_entry *d=&source_core;
    if(d->saturated)return;
    if(d->jobs==UINT32_MAX){d->saturated=1;return;}
    ++d->jobs;
    if(d->samples<WS63_SOURCE_JOB_SAMPLES) {
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
        if(source_dispatch_point.seen && source_dispatch_point.post==r->post &&
           source_core_point.seen && source_core_point.result==AUDIO_OK &&
           source_core_point.entry<=source_dispatch_point.at && source_dispatch_point.at<=r->flush_step_us[1])
        {
            d->dispatch_us[d->samples]=source_dispatch_point.at;
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
            d->preclaim[d->samples]=preclaim;
#endif
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
            d->preclaim_irq[d->samples]=preclaim_irq;
#endif
        }
#endif
        d->sample[d->samples++]=(ws63_source_core_sample){.backend_us=r->flush_step_us[0],
            .entry_us=source_core_point.entry,.return_us=r->flush_step_us[1],.index=r->index,
            .ticket=r->ticket,.post=r->post,.result=source_core_point.seen?source_core_point.result:AUDIO_E_STATE};
    }
    if(!source_core_point.seen || source_core_point.result!=AUDIO_OK || r->phase_mask!=7 || r->flush_steps!=3) {
        ++d->partial;return;
    }
    uint64_t b=r->flush_step_us[0],e=source_core_point.entry,t=r->flush_step_us[1];
    if(!r->valid || r->flush_error || !b || b<r->flush_enter_us || e<b || t<e ||
        r->flush_step_us[2]<t || r->flush_return_us<r->flush_step_us[2] || r->host_exit_us<r->flush_return_us) {
        ++d->invalid;return;
    }
    const uint64_t part[2]={e-b,t-e};
    for(unsigned i=0;i<2;i++)if(UINT64_MAX-d->sum_us[i]<part[i]){d->saturated=1;return;}
    for(unsigned i=0;i<2;i++){d->sum_us[i]+=part[i];if(part[i]>d->max_us[i])d->max_us[i]=part[i];}
    ++d->complete;
}
audio_result ws63_native_work_source_core_read(uint32_t parent,uint32_t generation,ws63_source_core_entry *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!work.have_tid || work.host_tid!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(source_jobs.marked)r=AUDIO_E_BUSY;
    else if(!parent || !generation || parent!=source_core.parent || generation!=source_core.generation)r=AUDIO_E_STALE;
    else *out=source_core;
    osal_irq_restore(key);return r;
}
#endif
#ifdef WS63_AUDIO_PCM_HOST_WALL
#if !defined(WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS) || !defined(WS63_AUDIO_PCM_HOST_HISTORY) || !defined(WS63_RX_WAKE_TRACE)
#error "Host wall observation requires the existing IRQ, Host and RX wake witnesses"
#endif
#include "ws63_host_wall.h"
static ws63_wall_report host_wall_report __attribute__((used));
static ws63_wall_cursor wall_cursor;
static ws63_reserve_irq reserve_irq;
/* The single Host writer retains two adjacent post identities. A pending
 * producer may not have incremented posted yet. Never index by notify_post. */
static ws63_entry_irq host_entry[2];
void ws63_native_work_rx_entry(const ws63_rx_wake_trace *wake,ws63_entry_irq *out)
{
    if(!out)return;
    *out=(ws63_entry_irq){0};
    if(!wake || !wake->valid || wake->cancelled || !(wake->state&WS63_RX_PENDING) ||
       !wake->notify_token || !wake->take_post || !wake->take_token ||
       osal_in_interrupt() || !work.have_tid || work.host_tid!=osal_get_current_tid())return;
    /* Called only from this Host callback. Another writer cannot run until
     * return. No IRQ, producer or cancellation path writes host_entry. */
    if(!source_jobs.running || wake->take_post!=source_jobs.post ||
       wake->take_token!=work.publication)return;
    uint32_t post=wake->take_post;
    if(wake->notify_token!=wake->take_token) {
        if(!(wake->state&WS63_RX_ACTIVE) || wake->notify_token+1u!=wake->take_token ||
           !wake->notify_post || wake->notify_post+1u!=post ||
           wake->notify_post!=source_jobs.previous_post)return;
        post=wake->notify_post;
    } else if((wake->state&WS63_RX_PRODUCING) ?
              wake->notify_post+1u!=post : wake->notify_post!=post)return;
    const ws63_entry_irq *entry=&host_entry[post&1u];
    if(entry->token==wake->notify_token && entry->post==post && entry->at_us)*out=*entry;
}
static void host_wall_stamp(unsigned next,uint64_t now)
{
    uint32_t irq;
    if(!ws63_irq_runtime_read_locked(&irq,NULL))wall_invalid(&host_wall_report,&wall_cursor);
    else wall_boundary(&host_wall_report,&wall_cursor,next,now,irq);
}
#endif
static __attribute__((noinline)) int source_host_enter(void)
{
    if(source_jobs.running){(void)source_reject(AUDIO_E_CONTEXT);return 0;}
    source_jobs.running=1;source_jobs.post=work.stats.posted;source_jobs.entered_us=trace_clock();
#ifdef WS63_AUDIO_PCM_HOST_WALL
    /* Same task-side exclusion and TCXO stamp as the wall sample. Keep
     * collecting only these counters once the separate AP1 report seals. */
    ws63_entry_irq *entry=&host_entry[source_jobs.post&1u];
    uint32_t irq=0;
    int measured=ws63_irq_runtime_read_locked(&irq,&entry->parts);
    entry->at_us=source_jobs.entered_us;entry->post=source_jobs.post;
    entry->token=measured?work.publication:0;entry->total_us=irq;
    if(!host_wall_report.sealed && (host_wall_report.posts || source_jobs.stats.completed)) {
        if(!measured)wall_invalid(&host_wall_report,&wall_cursor);
        else wall_enter(&host_wall_report,&wall_cursor,source_jobs.stats.parent,source_jobs.stats.generation,
            source_jobs.post,WS63_HOST_STAGE_LAST,source_jobs.entered_us,irq,work.stats.host_timer_signals);
    }
#endif
#ifdef WS63_AUDIO_SOURCE_CORE_ENTRY
    source_core_point.seen=0;source_core_point.entry=0;source_core_point.result=AUDIO_E_STATE;
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
    source_dispatch_point=(__typeof__(source_dispatch_point)){0};
#endif
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
    __atomic_store_n(&preclaim_active,0,__ATOMIC_RELAXED);
#endif
#endif
#ifdef WS63_AUDIO_PCM_HOST_STAGES
    host_stage.stage=host_stage.post=0;host_stage.begin_us=0;
#ifdef WS63_AUDIO_PCM_HOST_HISTORY
#ifdef WS63_RX_PRIOR_HISTORY
    active_history=&history_pair[source_jobs.post&1u]; /* select once, never in the marker */
#endif
    /* Only used points can escape; no per-post clearing of the array. */
    host_history.post=source_jobs.post;host_history.used=host_history.seen=host_history.errors=0;
#endif
#endif
#ifdef WS63_AUDIO_PCM_POST_PHASES
    source_jobs.generation_enter_us=source_jobs.submit_enter_us=0;source_jobs.generation_started=source_jobs.submit_called=0;
#endif
    return 1;
}
#if defined(WS63_AUDIO_PCM_SOURCE_WAKE_ONCE) && defined(WS63_AUDIO_PCM_HOST_STAGES)
/* Called inside the existing timer observer's exclusion. Read current work
 * identity only, with one saturating increment and no new clock sampling. */
static void observe_source_irq(uint64_t due,uint64_t fired,int valid)
{
    uint32_t *count;
    if(!valid)count=&source_irq_custody.invalid;
    else if(fired<due)count=&source_irq_custody.early;
    else if(work.producing)count=&source_irq_custody.producing;
    else if(!work.pending)count=&source_irq_custody.free;
    else if(!source_jobs.running || source_jobs.post!=work.stats.posted)
        count=&source_irq_custody.in_flight;
    else {
        unsigned stage=host_stage.post==source_jobs.post && host_stage.stage<=WS63_HOST_STAGE_LAST?
            host_stage.stage:0;
        count=&source_irq_custody.stage[stage];
    }
    if(*count==UINT32_MAX)source_irq_custody.saturated=1;
    else ++*count;
}
audio_result ws63_native_work_source_irq_custody(ws63_source_irq_custody *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();
    audio_result r=AUDIO_OK;
    if(!work.have_tid || work.host_tid!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else *out=source_irq_custody;
    osal_irq_restore(key);
    return r;
}
#endif
#ifdef WS63_AUDIO_PCM_POST_PHASES
static __attribute__((noinline)) void source_phase_finish(uint64_t now)
{
    const ws63_source_job_sample *s=&source_jobs.current;ws63_source_job_stats *st=&source_jobs.stats;
    source_count(&st->phase_attempts);
    if(s->phase_mask)source_count(&st->phase_submitted);
    if((s->phase_mask!=0 && s->phase_mask!=1 && s->phase_mask!=3 && s->phase_mask!=7) ||
       !s->generation_enter_us || s->generation_enter_us<
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
           (s->producer_enter_us?s->producer_enter_us:s->host_enter_us) ||
#else
           s->host_enter_us ||
#endif
       s->generated_us<s->generation_enter_us ||
       (s->phase_mask==0 && (s->submit_enter_us || s->submitted_us || s->flush_enter_us || s->flush_return_us || s->result==AUDIO_OK)) ||
       (s->phase_mask && (!s->submit_enter_us || s->submit_enter_us<s->generated_us || s->submitted_us<s->submit_enter_us || now<s->submitted_us)) ||
       (s->phase_mask>=3 && (!s->flush_enter_us || s->flush_enter_us<s->submitted_us || now<s->flush_enter_us)) ||
       (s->phase_mask==7 && (!s->flush_return_us || s->flush_return_us<s->flush_enter_us || now<s->flush_return_us))) {
        source_count(&st->phase_invalid);return;
    }
    uint64_t generation=s->generated_us-s->generation_enter_us;
    if(generation>st->max_generation_us)st->max_generation_us=generation;
    if(s->phase_mask) {
        uint64_t submit=s->submitted_us-s->submit_enter_us;
        if(submit>st->max_submit_us)st->max_submit_us=submit;
    }
    if(s->phase_mask>=3) {
        uint64_t wait=s->flush_enter_us-s->submitted_us;
        if(wait>st->max_before_flush_us)st->max_before_flush_us=wait;
    }
    if(s->phase_mask==7) {
        source_count(&st->phase_flushed);uint64_t duration=s->flush_return_us-s->flush_enter_us;
        if(duration>st->max_flush_us)st->max_flush_us=duration;
    }
}
#endif
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
static __attribute__((noinline)) void source_flush_finish(void)
{
    const ws63_source_job_sample *p=&source_jobs.current;
    ws63_source_job_stats *s=&source_jobs.stats;
    if(p->flush_error || p->flush_steps>3) {source_count(&s->flush_invalid);return;}
    if(p->flush_steps<3 || p->phase_mask!=7) {
        source_count(&s->flush_partial);
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
        if(s->partial_samples<WS63_SOURCE_JOB_SAMPLES) {
            source_jobs.partial[s->partial_samples++]=(ws63_source_partial){
                .due_us=p->due_us,.generated_us=p->generated_us,.host_enter_us=p->host_enter_us,.host_exit_us=p->host_exit_us,
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
                .host_claim_us=p->host_claim_us,
#endif
                .parent=p->parent,.generation=p->generation,.index=p->index,.ticket=p->ticket,.post=p->post,.valid=p->valid,
                .steps=p->flush_steps,.mask=p->phase_mask,.result=p->result,.flush_result=p->flush_result};
        } else source_count(&s->partial_overflow);
#endif
        return;
    }
    uint64_t previous=p->flush_enter_us;
    if(!p->valid || !previous || previous<p->submitted_us) {source_count(&s->flush_invalid);return;}
    for(unsigned i=0;i<4;i++) {
        uint64_t at=i<3?p->flush_step_us[i]:p->flush_return_us;
        if(!at || at<previous || at>p->host_exit_us) {source_count(&s->flush_invalid);return;}
        previous=at;
    }
    previous=p->flush_enter_us;
    for(unsigned i=0;i<4;i++) {
        uint64_t at=i<3?p->flush_step_us[i]:p->flush_return_us;
        if(at-previous>s->max_flush_part_us[i])s->max_flush_part_us[i]=at-previous;
        previous=at;
    }
    source_count(&s->flush_profiled);
}
#endif
#ifdef WS63_AUDIO_PCM_POST_TX_COST
static struct { ws63_post_tx_cost rows[WS63_SOURCE_JOB_SAMPLES];unsigned active,slot; } post_tx_cost;
static __attribute__((noinline)) void post_tx_cost_begin(void)
{
    if(source_jobs.stats.samples>=WS63_SOURCE_JOB_SAMPLES || post_tx_cost.active)return;
    unsigned slot=source_jobs.stats.samples;const ws63_source_job_sample *s=&source_jobs.current;
    ws63_post_tx_cost *p=&post_tx_cost.rows[slot];
    *p=(ws63_post_tx_cost){.parent=s->parent,.generation=s->generation,.index=s->index,.ticket=s->ticket,.post=s->post,
        .begin_result=AUDIO_E_STATE,.end_result=AUDIO_E_STATE};
    p->begin_result=ws63_irq_cost_begin(p->parent,p->generation,p->ticket);
    if(p->begin_result==AUDIO_OK){p->started=1;post_tx_cost.slot=slot;post_tx_cost.active=1;}
}
static __attribute__((noinline)) void post_tx_cost_end(void)
{
    if(!post_tx_cost.active)return;
    ws63_post_tx_cost *p=&post_tx_cost.rows[post_tx_cost.slot];uint64_t ended=0;
    p->end_result=ws63_irq_cost_end(p->parent,p->generation,p->ticket,&p->cost,&ended);
    p->finished=(uint32_t)(p->end_result==AUDIO_OK);post_tx_cost.active=0;
}
audio_result ws63_native_work_post_tx_cost_read(unsigned index,ws63_post_tx_cost *out)
{
    if(!out || index>=WS63_SOURCE_JOB_SAMPLES)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(osal_in_interrupt())r=AUDIO_E_CONTEXT;
    else if(source_jobs.marked || post_tx_cost.active)r=AUDIO_E_BUSY;
    else if(index>=source_jobs.stats.samples)r=AUDIO_E_ARGUMENT;
    else *out=post_tx_cost.rows[index];
    osal_irq_restore(key);return r;
}
#endif
static __attribute__((noinline)) void source_host_leave(void)
{
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
    __atomic_store_n(&preclaim_active,0,__ATOMIC_RELAXED);
#endif
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
    if(source_jobs.marked)preclaim_irq_end(&source_jobs.current,0);
#endif
#ifdef WS63_AUDIO_PCM_POST_TX_COST
    post_tx_cost_end(); /* existing task/IRQ slot released before cold readers */
#endif
    uint64_t now=trace_clock();
#ifdef WS63_AUDIO_PCM_HOST_WALL
    /* Copy the counter under the same exclusion as the exit stamp. Keep
     * recording after the separate 192-post AP1 sample has been sealed. */
    uint32_t irq_us=0;
    int measured=ws63_irq_runtime_read_locked(&irq_us,&reserve_irq.exit_parts);
    reserve_irq.parent=source_jobs.stats.parent;
    reserve_irq.generation=source_jobs.stats.generation;
    reserve_irq.exit_token=measured?work.publication:0;
    reserve_irq.exit_irq_us=irq_us;
    if(wall_cursor.active) {
        if(!measured)wall_invalid(&host_wall_report,&wall_cursor);
        else wall_boundary(&host_wall_report,&wall_cursor,0,now,irq_us);
        wall_finish(&host_wall_report,&wall_cursor,source_jobs.stats.parent,source_jobs.stats.generation,
            source_jobs.post,source_jobs.marked!=0,work.dirty,work.stats.host_timer_signals);
    }
#endif
#ifdef WS63_RX_PRIOR_HISTORY
    prior_owner.tx_ticket=0;
#endif
    if(source_jobs.marked) {
        ws63_source_job_sample *r=&source_jobs.current;r->host_exit_us=now;
#ifdef WS63_RX_PRIOR_HISTORY
        if(r->post==source_jobs.post && r->ticket) {
            prior_owner.tx_ticket=r->ticket;prior_owner.tx_index=r->index;
            prior_owner.tx_parent=r->parent;prior_owner.tx_stream=r->generation;
        }
#endif
        r->valid=now>=r->generated_us && now>=r->host_enter_us && now>=r->due_us;
        source_count(&source_jobs.stats.completed);
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
            if(r->valid && r->producer_enter_us) {
                uint64_t service=source_service_us(r);
                r->valid=r->producer_exit_us>=r->producer_enter_us && service>=r->producer_exit_us &&
                    service>=r->host_enter_us && service<=now &&
                    r->generated_us>=r->producer_enter_us && r->generated_us<=r->producer_exit_us;
                if(r->valid) {
                    uint64_t cost=r->producer_exit_us-r->producer_enter_us,gap=service-r->producer_exit_us;
                    if(cost>source_jobs.stats.max_producer_us)source_jobs.stats.max_producer_us=cost;
                    if(gap>source_jobs.stats.max_producer_to_host_us)source_jobs.stats.max_producer_to_host_us=gap;
                }
            }
#endif
        if(r->valid) {
            uint64_t duration=now-r->due_us,callback=now-r->host_enter_us;
            if(duration>source_jobs.stats.max_job_us)source_jobs.stats.max_job_us=duration;
            if(callback>source_jobs.stats.max_callback_us)source_jobs.stats.max_callback_us=callback;
            if(duration>source_jobs.stats.budget_us)source_count(&source_jobs.stats.overrun);
        } else source_count(&source_jobs.stats.clock_errors);
#ifdef WS63_AUDIO_PCM_POST_PHASES
        source_phase_finish(now);
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
        source_flush_finish();
#endif
#endif
#ifdef WS63_AUDIO_SOURCE_DISTRIBUTION
        source_distribution_finish(r);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
        if(auth_claim.pending)auth_claim_finish(r);
#endif
#ifdef WS63_AUDIO_SOURCE_CORE_ENTRY
        source_core_finish(r);
#endif
        if(source_jobs.stats.samples<WS63_SOURCE_JOB_SAMPLES)
            source_jobs.sample[source_jobs.stats.samples++]=*r;
        source_jobs.marked=0;
    }
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    source_jobs.previous_exit_us=now;source_jobs.previous_post=source_jobs.post;
#ifdef WS63_RX_PRIOR_HISTORY
    prior_owner.entered_us=source_jobs.entered_us;
    prior_owner.tid=work.host_tid;prior_owner.token=work.publication;
#endif
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
    if(auth_claim.pending)auth_claim_finish(NULL);
#endif
    source_jobs.running=0;
}
audio_result ws63_native_work_source_scope(uint32_t parent,uint32_t generation,uint32_t budget)
{
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!source_context())r=source_reject(AUDIO_E_CONTEXT);
    else if(!parent || !generation || !budget)r=source_reject(AUDIO_E_ARGUMENT);
    else if(source_jobs.marked)r=source_reject(AUDIO_E_BUSY);
    else if(parent==source_jobs.stats.parent && generation==source_jobs.stats.generation) {
        if(budget!=source_jobs.stats.budget_us)r=source_reject(AUDIO_E_STALE);
    } else if(parent<source_jobs.stats.parent ||
        (parent==source_jobs.stats.parent && generation<source_jobs.stats.generation))r=source_reject(AUDIO_E_STALE);
    else {
        memset(&source_jobs.stats,0,sizeof(source_jobs.stats));
        memset(source_jobs.sample,0,sizeof(source_jobs.sample));
#ifdef WS63_AUDIO_PCM_POST_TX_COST
        memset(&post_tx_cost,0,sizeof(post_tx_cost)); /* marked-source guard excludes an active old scope */
#endif
        source_jobs.stats.parent=parent;source_jobs.stats.generation=generation;source_jobs.stats.budget_us=budget;
#ifdef WS63_AUDIO_SOURCE_DISTRIBUTION
        source_distribution=(ws63_source_distribution){.parent=parent,.generation=generation};
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
        memset(&auth_claim,0,sizeof(auth_claim));
        auth_claim.stats.parent=parent;auth_claim.stats.generation=generation;
#endif
#ifdef WS63_AUDIO_SOURCE_CORE_ENTRY
        source_core=(ws63_source_core_entry){.parent=parent,.generation=generation};
#endif
    }
    source_jobs.stats.setup_result=r;osal_irq_restore(key);return r;
}
audio_result ws63_native_work_source_mark(uint32_t parent,uint32_t generation,uint32_t index,uint32_t ticket,
    uint64_t due,uint64_t generated,audio_result result)
{
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!source_context())r=source_reject(AUDIO_E_CONTEXT);
    else if(!parent || parent!=source_jobs.stats.parent || !generation || generation!=source_jobs.stats.generation)
        r=source_reject(AUDIO_E_STALE);
    else if(source_jobs.marked)r=source_reject(AUDIO_E_BUSY);
    else if(source_jobs.stats.marks && index<=source_jobs.current.index)r=source_reject(AUDIO_E_STALE);
    else if(!due || !source_jobs.entered_us || generated<due || generated<source_jobs.entered_us ||
        !source_jobs.post || result>AUDIO_OK || (result==AUDIO_OK && !ticket))r=source_reject(AUDIO_E_ARGUMENT);
    else {
        source_jobs.current=(ws63_source_job_sample){.due_us=due,.generated_us=generated,.host_enter_us=source_jobs.entered_us,
            .parent=parent,.generation=generation,.index=index,.ticket=ticket,.post=source_jobs.post,.result=result};
#ifdef WS63_AUDIO_PCM_POST_PHASES
        source_jobs.current.generation_enter_us=source_jobs.generation_started && source_jobs.generation_index==index?
            source_jobs.generation_enter_us:0;
        source_jobs.current.submit_enter_us=source_jobs.generation_started && source_jobs.generation_index==index?
            source_jobs.submit_enter_us:0;
        if(source_jobs.generation_started && source_jobs.generation_index==index && source_jobs.submit_called) {
            source_jobs.current.submitted_us=trace_clock();source_jobs.current.phase_mask=1;
        }
#endif
        source_jobs.marked=1;source_count(&source_jobs.stats.marks);
    }
    osal_irq_restore(key);return r;
}
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
#ifdef WS63_AUDIO_PCM_TX_RESERVE
/* Caller has finished the ordinary source pass. A real RX indication is
 * expected; it remains pending. Never authorize TX from this predicate. */
int ws63_native_work_host_tail_allowed(uint32_t parent,uint32_t generation)
{
    unsigned key=osal_irq_lock();
    int ok=source_context() && work.enabled && work.pending && !work.producing &&
        !source_jobs.marked && !(work.dirty&8u) && source_jobs.stats.budget_us &&
        parent==source_jobs.stats.parent && generation==source_jobs.stats.generation;
    osal_irq_restore(key);
    return ok;
}
#endif
int ws63_native_work_host_source_allowed(uint32_t parent,uint32_t generation,unsigned *dirty)
{
    unsigned key=osal_irq_lock();
    int eligible=source_context() && work.enabled && work.pending && !work.producing && !source_jobs.marked;
    unsigned reasons=eligible?(work.dirty&24u):0;
    int allowed=eligible && !reasons && source_jobs.stats.budget_us &&
        parent==source_jobs.stats.parent && generation==source_jobs.stats.generation;
    osal_irq_restore(key);
    if(dirty)*dirty=reasons;
    return allowed;
}
#endif
audio_result ws63_native_work_source_external(const ws63_source_job_sample *p)
{
    if(!p)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    uint64_t entry=source_jobs.entered_us,submit_floor=p->generated_us,submit_cap=p->producer_exit_us;
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    if(p->host_claim_us) {
        entry=p->host_claim_us;
        submit_floor=entry;
        submit_cap=UINT64_MAX; /* actual Host return still caps the post-phase validation */
    }
#endif
    if(!source_context())r=source_reject(AUDIO_E_CONTEXT);
    else if(!p->parent || p->parent!=source_jobs.stats.parent || !p->generation ||
        p->generation!=source_jobs.stats.generation)r=source_reject(AUDIO_E_STALE);
    else if(source_jobs.marked)r=source_reject(AUDIO_E_BUSY);
    else if(source_jobs.stats.marks && p->index<=source_jobs.current.index)r=source_reject(AUDIO_E_STALE);
    else if(!p->due_us || !p->producer_enter_us || p->producer_enter_us<p->due_us || p->generated_us<p->due_us ||
        p->generated_us<p->producer_enter_us || p->producer_exit_us<p->generated_us ||
        p->producer_exit_us>entry || entry<source_jobs.entered_us || p->result>AUDIO_OK ||
        (p->result==AUDIO_OK && !p->ticket) || (p->phase_mask!=0 && p->phase_mask!=1) ||
        p->generation_enter_us<p->producer_enter_us || p->generated_us<p->generation_enter_us ||
        (p->phase_mask==0 && (p->result==AUDIO_OK || p->submit_enter_us || p->submitted_us)) ||
        (p->phase_mask==1 && (p->submit_enter_us<submit_floor ||
            p->submitted_us<p->submit_enter_us || p->submitted_us>submit_cap)) ||
        p->flush_enter_us || p->flush_return_us)
        r=source_reject(AUDIO_E_ARGUMENT);
    else {
        source_jobs.current=*p;source_jobs.current.host_enter_us=source_jobs.entered_us;
        source_jobs.current.host_exit_us=0;source_jobs.current.post=source_jobs.post;
        source_jobs.marked=1;source_count(&source_jobs.stats.marks);
    }
    osal_irq_restore(key);return r;
}
#endif
#ifdef WS63_AUDIO_PCM_POST_PHASES
audio_result ws63_native_work_source_inputs(uint32_t parent,uint32_t generation,uint32_t index,uint64_t at,uint64_t submit,int called)
{
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!source_context())r=AUDIO_E_CONTEXT;
    else if(!parent || !generation)r=AUDIO_E_ARGUMENT;
    else if(parent!=source_jobs.stats.parent || generation!=source_jobs.stats.generation)r=AUDIO_E_STALE;
    else if(source_jobs.marked || source_jobs.generation_started)r=AUDIO_E_BUSY;
    else if(!at || at<source_jobs.entered_us || called<0 || called>1 || (!called && submit) || (submit && submit<at))r=AUDIO_E_ARGUMENT;
    else {source_jobs.generation_started=1;source_jobs.generation_enter_us=at;source_jobs.submit_enter_us=submit;
        source_jobs.submit_called=(uint32_t)called;source_jobs.generation_index=index;}
    osal_irq_restore(key);return r;
}
audio_result ws63_native_work_flush_begin(void)
{
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!source_context())r=AUDIO_E_CONTEXT;
    else if(!source_jobs.marked || source_jobs.current.post!=source_jobs.post)r=AUDIO_E_BUSY;
    else if(source_jobs.current.phase_mask!=1)r=AUDIO_E_STATE;
    else {source_jobs.current.flush_enter_us=trace_clock();source_jobs.current.phase_mask=3;}
    osal_irq_restore(key);return r;
}
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
__attribute__((noinline)) audio_result ws63_native_work_flush_step(unsigned step)
{
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    ws63_source_job_sample *p=&source_jobs.current;
    if(!source_context())r=AUDIO_E_CONTEXT;
    else if(!source_jobs.marked || p->post!=source_jobs.post)r=AUDIO_E_BUSY;
    else if(p->phase_mask!=3 || step>=3 || step!=p->flush_steps)r=AUDIO_E_STATE;
    else {
        uint64_t at=trace_clock(),previous=step?p->flush_step_us[step-1u]:p->flush_enter_us;
        if(!at || at<previous) {p->flush_error=1;r=AUDIO_E_DATA;}
        else {p->flush_step_us[step]=at;++p->flush_steps;
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
            if(step==1)preclaim_irq_end(p,0); /* exceptional path missed the receipt */
#endif
#ifdef WS63_AUDIO_PCM_POST_TX_COST
            if(step==1)post_tx_cost_begin(); /* original TX collector has already ended */
#endif
        }
    }
    osal_irq_restore(key);return r;
}
#endif
audio_result ws63_native_work_flush_end(audio_result result)
{
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!source_context())r=AUDIO_E_CONTEXT;
    else if(!source_jobs.marked || source_jobs.current.post!=source_jobs.post)r=AUDIO_E_BUSY;
    else if(source_jobs.current.phase_mask!=3)r=AUDIO_E_STATE;
    else if(result>AUDIO_OK)r=AUDIO_E_ARGUMENT;
    else {source_jobs.current.flush_return_us=trace_clock();source_jobs.current.flush_result=result;source_jobs.current.phase_mask=7;}
    osal_irq_restore(key);return r;
}
#endif
audio_result ws63_native_work_source_read(unsigned index,ws63_source_job_stats *stats,ws63_source_job_sample *sample)
{
    if(osal_in_interrupt() || !work.have_tid || work.host_tid!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(!stats)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(source_jobs.marked)r=AUDIO_E_BUSY;
    else if(sample && index>=source_jobs.stats.samples)r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK){*stats=source_jobs.stats;if(sample)*sample=source_jobs.sample[index];}
    osal_irq_restore(key);return r;
}
#if defined(WS63_AUDIO_PCM_RELAY_SOURCE) && defined(WS63_AUDIO_SOURCE_FLUSH_PROFILE)
audio_result ws63_native_work_source_partial_read(unsigned index,ws63_source_partial *out)
{
    if(osal_in_interrupt() || !work.have_tid || work.host_tid!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(!out || index>=WS63_SOURCE_JOB_SAMPLES)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(source_jobs.marked)r=AUDIO_E_BUSY;
    else if(index>=source_jobs.stats.partial_samples)r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK)*out=source_jobs.partial[index];
    osal_irq_restore(key);return r;
}
#endif
#endif
#ifdef WS63_AUDIO_PCM_HOST_STAGES
#ifdef WS63_AUDIO_PCM_HOST_HISTORY
#ifdef WS63_RX_PRIOR_HISTORY
/* Single Host writer. The previous post is immutable until this callback
 * returns. No IRQ, clock read, new exclusion or full-history temporary. */
audio_result ws63_native_work_rx_prior(const ws63_rx_wake_trace *w,uint64_t before,
    uint64_t after,uint64_t dequeued,uint8_t stage,uint32_t age,ws63_rx_prior *out)
{
    if(!w || !out)return AUDIO_E_ARGUMENT;
    if(!source_context() || !work.pending || !work.callback_active || work.producing)return AUDIO_E_CONTEXT;
    memset(out,0,offsetof(ws63_rx_prior,points));
    if(w->valid!=1 || w->cancelled || !w->notify_token || !w->notify_post ||
       !w->take_token || !w->take_post || w->notify_token!=prior_owner.token ||
       prior_owner.tid!=work.host_tid || w->notify_post!=source_jobs.previous_post ||
       w->take_post!=source_jobs.post || w->take_token!=work.publication ||
       w->notify_token+1u!=w->take_token || w->notify_post+1u!=w->take_post ||
       w->reserve_us!=work.reserve_us ||
       (w->state&(WS63_RX_PENDING|WS63_RX_ACTIVE|WS63_RX_PRODUCING))!=(WS63_RX_PENDING|WS63_RX_ACTIVE) ||
       w->route!=((w->state&WS63_RX_PREPARE_DUE)?WS63_RX_WAKE_WRITE:WS63_RX_WAKE_ACTIVE))return AUDIO_E_STALE;
    const ws63_host_stage_history *h=&history_pair[w->notify_post&1u];
    if(h->post!=w->notify_post)return AUDIO_E_STALE;
    if(h->errors || !h->used || h->used>WS63_HOST_HISTORY_POINTS || h->seen<h->used ||
       (h->seen>h->used && h->used!=WS63_HOST_HISTORY_POINTS) ||
       stage<WS63_STAGE_ENTRY || stage>WS63_HOST_STAGE_LAST || !prior_owner.entered_us ||
       after<age || after-age<prior_owner.entered_us || after-age>before || before>after ||
       after>source_jobs.previous_exit_us || source_jobs.previous_exit_us>w->reserve_us ||
       w->reserve_us>source_jobs.entered_us || source_jobs.entered_us>dequeued)return AUDIO_E_DATA;
    unsigned at=h->used;
    for(unsigned i=0;i<h->used;i++) {
        const ws63_host_stage_point *p=&h->points[i];
        if(!p->mark || p->stage<WS63_STAGE_ENTRY || p->stage>WS63_HOST_STAGE_LAST ||
           p->at_us<prior_owner.entered_us || p->at_us>source_jobs.previous_exit_us ||
           (i && (p->mark!=h->points[i-1u].mark+1u || p->at_us<h->points[i-1u].at_us)))return AUDIO_E_DATA;
        if(p->stage==stage && p->at_us==after-age) {
            if(at!=h->used)return AUDIO_E_STALE; /* an equal-time duplicate is ambiguous */
            at=i;
        }
    }
    /* FIFO notice and enqueue are inside the same exclusion. Require a
     * unique anchor, including against any omitted tail at the same time. */
    if(h->seen>h->used && (at==h->used || h->points[h->used-1u].at_us<=after))return AUDIO_E_RESOURCE;
    if(at==h->used || (at+1u<h->used && h->points[at+1u].at_us<after))return AUDIO_E_STALE;
    out->entered_us=prior_owner.entered_us;out->exit_us=source_jobs.previous_exit_us;
    out->notify_token=w->notify_token;out->notify_post=w->notify_post;
    out->take_token=w->take_token;out->take_post=w->take_post;
    if(prior_owner.tx_ticket) {
        out->tx_ticket=prior_owner.tx_ticket;out->tx_index=prior_owner.tx_index;
        out->tx_parent=prior_owner.tx_parent;out->tx_stream=prior_owner.tx_stream;
    }
    out->before_us=before;out->age_us=age;out->reserve_us=w->reserve_us;
    out->next_enter_us=source_jobs.entered_us;
    out->notify=h->points[at];out->total=h->seen-at-1u;
    out->history_overflow=h->seen>h->used;
    for(unsigned i=at+1u;i<h->used && out->used<WS63_RX_PRIOR_POINTS;i++)
        out->points[out->used++]=h->points[i];
    out->overflow=out->total>out->used;
    return AUDIO_OK;
}
#endif
/* Consume the marker's existing clock value, never read another clock. */
static __attribute__((noinline)) void host_history_mark(unsigned stage,uint64_t now)
{
    if(host_history.seen==UINT32_MAX){host_history.errors=1;return;}
    ++host_history.seen;
    if(host_history.used<WS63_HOST_HISTORY_POINTS)
        host_history.points[host_history.used++]=(ws63_host_stage_point){now,stage,host_stage.marks};
}
static __attribute__((noinline)) void host_history_copy(ws63_host_stage_history *out)
{
    out->post=out->used=out->seen=out->errors=0;
    if(!source_jobs.running || host_history.post!=source_jobs.post)return;
    out->post=host_history.post;out->seen=host_history.seen;
    out->used=host_history.used>WS63_HOST_HISTORY_POINTS?WS63_HOST_HISTORY_POINTS:host_history.used;
    out->errors=(host_history.errors || host_history.used>WS63_HOST_HISTORY_POINTS)?1u:0u;
    for(unsigned i=0;i<out->used;i++)out->points[i]=host_history.points[i];
}
#endif
__attribute__((noinline)) audio_result ws63_native_work_stage(unsigned stage)
{
    unsigned key=osal_irq_lock();audio_result result=AUDIO_OK;
    if(!source_context()) { osal_irq_restore(key);return AUDIO_E_CONTEXT; }
    if(stage<WS63_STAGE_ENTRY || stage>WS63_HOST_STAGE_LAST)result=AUDIO_E_ARGUMENT;
    else if(host_stage.marks==UINT32_MAX)result=AUDIO_E_RESOURCE;
    else {
        uint64_t now=trace_clock();
        if(!now || now<source_jobs.entered_us || now<host_stage.begin_us)result=AUDIO_E_DATA;
        else {
            host_stage.begin_us=now;host_stage.stage=stage;host_stage.post=source_jobs.post;++host_stage.marks;
#ifdef WS63_AUDIO_PCM_HOST_WALL
            if(wall_cursor.active)host_wall_stamp(stage,now);
#endif
#ifdef WS63_AUDIO_PCM_HOST_HISTORY
            host_history_mark(stage,now);
#endif
        }
    }
    if(result!=AUDIO_OK) {
#ifdef WS63_AUDIO_PCM_HOST_WALL
        if(wall_cursor.active)wall_invalid(&host_wall_report,&wall_cursor);
#endif
        host_stage.stage=host_stage.post=0;host_stage.begin_us=0;
        if(host_stage.errors!=UINT32_MAX)++host_stage.errors;
#ifdef WS63_AUDIO_PCM_HOST_HISTORY
        host_history.errors=1;
#endif
    }
    osal_irq_restore(key);return result;
}
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
audio_result ws63_native_work_snapshot(ws63_host_snapshot *out)
{
    if(osal_in_interrupt() || !work.have_tid || work.host_tid!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(!out)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();uint64_t now=trace_clock();audio_result r=now?AUDIO_OK:AUDIO_E_DATA;
    if(r==AUDIO_OK) {
#ifdef WS63_AUDIO_PCM_HOST_HISTORY
        /* No large compound temporary on the shared Host stack. Clear only
         * the old prefix; the history publishes only its bounded prefix. */
        memset(out,0,offsetof(ws63_host_snapshot,history));
        out->captured_us=now;out->enqueue_begin_us=timing.enqueue_begin;out->enqueue_end_us=timing.enqueue_end;
        out->host_enter_us=source_jobs.running?source_jobs.entered_us:0;out->previous_exit_us=source_jobs.previous_exit_us;
        out->post=work.stats.posted;out->previous_post=source_jobs.previous_post;
#ifdef WS63_AUDIO_PCM_HOST_WALL
        if(source_jobs.running && work.pending && !work.producing)out->gap=reserve_irq;
#endif
        out->running=source_jobs.running;out->pending=work.pending;out->dirty=!!work.dirty;
        out->stage_begin_us=source_jobs.running?host_stage.begin_us:0;
        out->stage=source_jobs.running?host_stage.stage:0;out->stage_post=source_jobs.running?host_stage.post:0;
        out->stage_marks=host_stage.marks;out->stage_errors=host_stage.errors;
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
        out->wait_begin_us=relay.post_wait_begin_us;out->wait_return_us=relay.post_wait_return_us;
        out->wait_sequence=relay.post_wait_sequence;out->wait_result=relay.post_wait_result;
        out->relay_tid=(uint32_t)work.producer_tid;out->relay_priority=LOS_TaskPriGet((uint32_t)work.producer_tid);
        out->host_priority=LOS_TaskPriGet((uint32_t)work.host_tid);
#endif
        host_history_copy(&out->history);
#else
        *out=(ws63_host_snapshot){.captured_us=now,.enqueue_begin_us=timing.enqueue_begin,
        .enqueue_end_us=timing.enqueue_end,.host_enter_us=source_jobs.running?source_jobs.entered_us:0,
        .previous_exit_us=source_jobs.previous_exit_us,.post=work.stats.posted,
        .previous_post=source_jobs.previous_post,.running=source_jobs.running,.pending=work.pending,
#ifdef WS63_AUDIO_PCM_HOST_STAGES
        .stage_begin_us=source_jobs.running?host_stage.begin_us:0,
        .stage=source_jobs.running?host_stage.stage:0,.stage_post=source_jobs.running?host_stage.post:0,
        .stage_marks=host_stage.marks,.stage_errors=host_stage.errors,
#endif
#ifdef WS63_AUDIO_PCM_SUBMIT_DRAIN
        .dirty=!!work.dirty /* preserve the existing boolean snapshot ABI */
#else
        .dirty=work.dirty
#endif
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
        ,.wait_begin_us=relay.post_wait_begin_us,.wait_return_us=relay.post_wait_return_us,
        .wait_sequence=relay.post_wait_sequence,.wait_result=relay.post_wait_result,
        .relay_tid=(uint32_t)work.producer_tid,.relay_priority=LOS_TaskPriGet((uint32_t)work.producer_tid),
        .host_priority=LOS_TaskPriGet((uint32_t)work.host_tid)
#endif
        };
#endif
    }
#ifdef WS63_AUDIO_PCM_POST_PHASES
    if(r==AUDIO_OK && source_jobs.running && source_jobs.marked && source_jobs.current.post==source_jobs.post) {
        out->source_kind=1;out->source=source_jobs.current;
    } else if(r==AUDIO_OK && source_jobs.running && !source_jobs.marked &&
        source_jobs.current.post && source_jobs.current.post==source_jobs.previous_post) {
        out->source_kind=2;out->source=source_jobs.current;
    }
#endif
    osal_irq_restore(key);return r;
}
#endif
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
audio_result ws63_native_work_relay_read(ws63_relay_stats *out)
{
    if(osal_in_interrupt() || !work.have_tid || work.host_tid!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(!out)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();*out=relay.stats;
    out->relay_priority=LOS_TaskPriGet((uint32_t)work.producer_tid);
    out->host_priority=LOS_TaskPriGet((uint32_t)work.host_tid);
    osal_irq_restore(key);return AUDIO_OK;
}
#endif
#ifdef WS63_RX_WAKE_TRACE
static __attribute__((noinline)) uint8_t signal_locked(void)
{
    if(LOS_EventWrite(&wake,1)==LOS_OK)return WS63_RX_WAKE_WRITE;
    ++work.stats.signal_errors;return WS63_RX_WAKE_WRITE_ERROR;
}
#else
static void signal_locked(void)
{
    if(LOS_EventWrite(&wake,1)!=LOS_OK)++work.stats.signal_errors;
}
#endif
#ifdef WS63_AUDIO_PCM_RELAY_SUBMIT_DEFER
/* IRQs excluded. Cancellation already wakes dirty work. Restore the same
 * notification if the producer or queued callback loses its FSM instead. */
static void restore_submit_locked(void)
{
    if(work.enabled && work.signal_enabled && (work.dirty&2u) &&
       work.publication && work.deferred_submit_publication==work.publication) {
        receive_count(&work.stats.relay_submit_restored);
        signal_locked();
    }
}
#endif
audio_result ws63_native_work_signal_enable(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!work.enabled || work.pending || work.waiting)r=AUDIO_E_STATE;
    else if(work.producer_tid!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else {
        if(!work.signal_ready) {
            if(LOS_EventInit(&wake)!=LOS_OK)r=AUDIO_E_RESOURCE;
            else work.signal_ready=1;
        }
        if(r==AUDIO_OK)work.signal_enabled=1;
    }
    osal_irq_restore(key);return r;
}
#ifdef WS63_RX_WAKE_TRACE
__attribute__((noinline))
#endif
static void notify(unsigned source)
{
#ifdef WS63_RX_WAKE_TRACE
    uint8_t route=WS63_RX_WAKE_OFF;
#endif
    unsigned key=osal_irq_lock();
    if(work.enabled && work.signal_enabled) {
        ++work.stats.signals;if(source==1)++work.stats.submit_signals;
        if(source==2)++work.stats.deadline_signals;
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
        if(source==HOST_DEADLINE_SOURCE) {
            ++work.stats.deadline_signals;
            receive_count(&work.stats.host_timer_signals);
        }
#endif
        if(source==3)++work.stats.control_signals;
        if(source==4)++work.stats.receive_signals;
#if defined(WS63_AUDIO_PCM_SUBMIT_DRAIN) || defined(WS63_AUDIO_PCM_RELAY_SOURCE)
        work.dirty|=1u<<source; /* 0=retirement,1=submit,2=source/shared deadline,3=control,4=RX,6=Host-only */
#else
        work.dirty=1;
#endif
#ifdef WS63_AUDIO_PCM_RX_WAKE_DRAIN
        unsigned held=work.callback_active;
#ifdef WS63_AUDIO_PCM_RX_QUEUED_WAKE_DEFER
        /* The producer has already handed off this slot. The relay cannot
         * take it again. If the vendor cancels it, cancel() rearms dirty work. */
        unsigned queued=!held && work.pending && !work.producing &&
            work.instance && work.instance==g_gle_fsminst;
        held|=queued;
#endif
        /* Keep deadline and available source preparation wakes immediate.
         * RX custody and reasons still belong to the normal Host lifecycle. */
#ifdef WS63_AUDIO_PCM_RELAY_SUBMIT_DEFER
        /* Only the producer itself, inside this exact reservation. A write
         * would wake the same task after its mandatory enqueue and can only
         * find its own pending slot. Preserve SUBMIT and every other reason.
         * Timers, control, RX, retirement and foreign callers are unchanged. */
        if(source==1 && work.producing && work.pending && work.producer && work.have_tid &&
           !work.waiting && !work.callback_active && !work.prepare_due && !work.preparing &&
           work.instance && work.instance==g_gle_fsminst && work.publication &&
           work.producer_tid==osal_get_current_tid()) {
            work.deferred_submit_publication=work.publication;
            receive_count(&work.stats.relay_submit_deferred);
        } else
#endif
        if(source!=2 && held
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
           && !work.prepare_due
#endif
        ) {
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
            if(source==HOST_DEADLINE_SOURCE)
                receive_count(queued?&work.stats.host_timer_queued:&work.stats.host_timer_active);
#endif
#ifdef WS63_AUDIO_PCM_RX_QUEUED_WAKE_DEFER
#ifdef WS63_RX_WAKE_TRACE
            route=queued?WS63_RX_WAKE_QUEUED:WS63_RX_WAKE_ACTIVE;
#endif
            if(queued)receive_count(&receive_drain.queued_deferred);
            else
#endif
            if(source==4)receive_count(&receive_drain.deferred);
            else receive_count(&receive_drain.relay_deferred);
        } else
#endif
        {
#ifdef WS63_RX_WAKE_TRACE
            route=signal_locked();
#else
            signal_locked();
#endif
        }
    }
#ifdef WS63_RX_WAKE_TRACE
    if(source==4) {
        work.rx_route=route;
        if(work.rx_serial!=UINT32_MAX)++work.rx_serial;
    }
#endif
    osal_irq_restore(key);
}
void ws63_native_work_notify(void) { notify(0); }
void ws63_native_work_notify_receive(void) { notify(4); }
#ifdef WS63_RX_WAKE_TRACE
/* Both reservation paths run in task context, after taking a new publication
 * token and before releasing the existing IRQ lock. No extra TCXO read. */
static inline void stamp_reservation(void)
{
    work.reserve_us=uapi_tcxo_get_us();
#ifdef WS63_AUDIO_PCM_HOST_WALL
    uint32_t irq_us=0;
    reserve_irq.reserve_token=ws63_irq_runtime_read_locked(&irq_us,&reserve_irq.reserve_parts)?work.publication:0;
    reserve_irq.reserve_irq_us=irq_us;
#endif
}
uint32_t ws63_native_work_rx_notice_locked(ws63_rx_wake_trace *r)
{
    r->notify_token=work.publication;r->notify_post=work.stats.posted;
    r->dirty=(uint8_t)work.dirty;
    r->state=(uint8_t)((work.pending?WS63_RX_PENDING:0) |
        (work.producing?WS63_RX_PRODUCING:0) | (work.callback_active?WS63_RX_ACTIVE:0) |
        (work.prepare_due?WS63_RX_PREPARE_DUE:0) | (work.waiting?WS63_RX_WAITING:0) |
        (work.preparing?WS63_RX_PREPARING:0));
    r->coalesced=work.stats.coalesced;r->prepare_kicks=work.prepare_kicks;
    r->cancelled=work.stats.cancelled;r->valid=(uint8_t)(work.dirty<=UINT8_MAX);
    return work.rx_serial;
}
#ifdef WS63_RX_NOTIFY_STAGE
uint8_t ws63_native_work_rx_stage_locked(const ws63_rx_wake_trace *r,uint64_t enqueued,uint32_t *age)
{
    *age=0; /* the same FIFO slot may last have carried another post */
    if(!r->valid || !r->notify_token || r->notify_token!=work.publication ||
       !r->notify_post || r->notify_post!=work.stats.posted ||
       (r->state&(WS63_RX_PENDING|WS63_RX_ACTIVE|WS63_RX_PRODUCING))!=(WS63_RX_PENDING|WS63_RX_ACTIVE) ||
       !source_jobs.running || source_jobs.post!=r->notify_post || host_stage.post!=r->notify_post ||
       !source_jobs.entered_us || host_stage.begin_us<source_jobs.entered_us ||
       host_stage.stage<WS63_STAGE_ENTRY || host_stage.stage>WS63_HOST_STAGE_LAST ||
       enqueued<host_stage.begin_us || enqueued-host_stage.begin_us>UINT32_MAX)return 0;
    *age=(uint32_t)(enqueued-host_stage.begin_us);
    return (uint8_t)host_stage.stage; /* last marker, not an interrupted PC */
}
#endif
uint8_t ws63_native_work_rx_route_locked(uint32_t before)
{
    /* Consume synchronously under the outer FIFO lock. Never borrow the
     * subsequent publication's result on nesting or counter exhaustion. */
    if(work.rx_serial==UINT32_MAX || work.rx_serial!=before+1u)return 0;
    return work.rx_route;
}
void ws63_native_work_rx_take_locked(ws63_rx_wake_trace *r)
{
    /* These are interval counts across ALL wake sources, never proof that
     * this RX triggered a kick. Keep stale, saturated and non-owner data raw. */
    r->take_token=work.publication;r->take_post=work.stats.posted;
    r->reserve_us=work.reserve_us;
    if(!r->route || !work.pending || !work.callback_active || work.producing || !work.reserve_us ||
       work.stats.coalesced<r->coalesced || work.prepare_kicks<r->prepare_kicks ||
       work.prepare_kicks==UINT32_MAX || work.stats.cancelled<r->cancelled)r->valid=0;
    r->coalesced=work.stats.coalesced-r->coalesced;
    r->prepare_kicks=work.prepare_kicks-r->prepare_kicks;
    r->cancelled=work.stats.cancelled-r->cancelled;
    if(r->prepare_kicks>r->coalesced || r->notify_token>r->take_token ||
       r->notify_post>r->take_post || !r->take_token || !r->take_post)r->valid=0;
}
#endif
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
void ws63_native_work_notify_proposal(void) { notify(3); }
#endif
void ws63_native_work_notify_deadline(void) { notify(2); }
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
void ws63_native_work_notify_host_deadline(void) { notify(HOST_DEADLINE_SOURCE); }
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
void ws63_native_work_request_source_due(void)
{
    unsigned key=osal_irq_lock();
    if(osal_in_interrupt() || !work.have_tid || work.host_tid!=osal_get_current_tid() ||
       !work.pending || work.producing || work.instance!=g_gle_fsminst) {
        ++work.stats.context_errors;
    } else if(work.enabled && work.signal_enabled && !(work.dirty&SOURCE_DEADLINE_WAKE)) {
        work.dirty|=SOURCE_DEADLINE_WAKE;
        ++work.stats.overdue_source_requests;
    }
    osal_irq_restore(key);
}
#endif
static void notify_task(unsigned source)
{
    if(osal_in_interrupt()) {
        unsigned key=osal_irq_lock();++work.stats.context_errors;osal_irq_restore(key);return;
    }
    notify(source);
}
void ws63_native_work_notify_submission(void) { notify_task(1); }
void ws63_native_work_notify_control(void) { notify_task(3); }
#ifdef WS63_AUDIO_PCM_SOURCE_HANDOFF
static uint32_t control_handoff_post;
audio_result ws63_native_work_defer_control(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!work.enabled || !work.signal_ready || !work.signal_enabled || !work.pending ||
       !work.have_tid || !work.stats.posted || !source_jobs.running || !source_jobs.marked ||
       source_jobs.current.phase_mask!=7 || source_jobs.post!=work.stats.posted ||
       work.instance!=g_gle_fsminst)r=AUDIO_E_STATE;
    else if(work.host_tid!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(control_handoff_post==work.stats.posted)r=AUDIO_E_BUSY;
    else {
        unsigned previous=work.dirty;
#if defined(WS63_AUDIO_PCM_SUBMIT_DRAIN) || defined(WS63_AUDIO_PCM_RELAY_SOURCE)
#ifdef WS63_AUDIO_PCM_INTERNAL_HANDOFF
        work.dirty|=WS63_WORK_INTERNAL_CONTROL_REASON;
#else
        work.dirty|=1u<<3;
#endif
#else
        work.dirty=1;
#endif
        if(LOS_EventWrite(&wake,1)!=LOS_OK) {
            work.dirty=previous;++work.stats.signal_errors;r=AUDIO_E_RESOURCE;
        } else {
            ++work.stats.signals;++work.stats.control_signals;
            control_handoff_post=work.stats.posted;
        }
    }
    osal_irq_restore(key);return r;
}
#endif
audio_result ws63_native_work_wait(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();
    if(work.producer_tid!=osal_get_current_tid() || work.waiting) { osal_irq_restore(key);return AUDIO_E_CONTEXT; }
    if(!work.enabled || !work.signal_enabled) { osal_irq_restore(key);return AUDIO_E_STATE; }
    work.waiting=1;
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    relay.wait_begin_us=relay_clock();
#endif
    osal_irq_restore(key);
    unsigned result=LOS_EventRead(&wake,1,LOS_WAITMODE_OR|LOS_WAITMODE_CLR,1);
    key=osal_irq_lock();work.waiting=0;audio_result r=AUDIO_OK;
    if(result==1)++work.stats.wakes;
    else if(result==LOS_ERRNO_EVENT_READ_TIMEOUT) { ++work.stats.wait_timeouts;r=AUDIO_E_TIMEOUT; }
    else { ++work.stats.signal_errors;r=AUDIO_E_RESOURCE; }
    if(!work.enabled)r=AUDIO_E_STATE;
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    relay.wait_return_us=relay_clock();relay.wait_result=r;
    if(relay.stats.waits==UINT32_MAX)relay.stats.saturated=1;else ++relay.stats.waits;
#endif
    osal_irq_restore(key);return r;
}
static void cancel(void *instance,uint32_t event,void *argument)
{
    (void)instance; (void)event;
    unsigned int key=osal_irq_lock();
    if(!work_claim(argument)) {
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
        continuation_count(&work.continuation.stale);
#endif
        osal_irq_restore(key);return;
    }
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    /* No item has been enqueued for a reserved producer. A stale callback
     * must not release that lease or let another kick reuse its storage. */
    if(work_claim(argument) && work.producing) {++work.stats.context_errors;osal_irq_restore(key);return;}
#endif
    if(work_claim(argument) && work.pending) {
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
        if(work.tail_kind){continuation_count(&work.continuation.cancelled);work.tail_kind=0;}
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
        trace_cancel(WS63_WAKE_CANCELLED);
#endif
        work.pending=0; ++work.stats.cancelled;
        if(work.enabled && work.signal_enabled && work.dirty)signal_locked();
    }
    osal_irq_restore(key);
}
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
static void host_continue(void);
#endif
static void execute(void *instance,uint32_t event,void *argument)
{
    (void)event;
    unsigned int key=osal_irq_lock();
    if(!work_claim(argument)) {
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
        continuation_count(&work.continuation.stale);
#endif
        osal_irq_restore(key);return;
    }
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
    if(work.tail_enqueuing) {
        /* A supported native call queues; do not recursively execute user
         * work if a changed/fixture implementation invokes us inline. */
        continuation_count(&work.continuation.inline_refused);
        if(work.pending && work.tail_kind){continuation_count(&work.continuation.cancelled);++work.stats.cancelled;}
        work.tail_kind=0;work.pending=0;
        if(work.enabled && work.signal_enabled && work.dirty)signal_locked();
        osal_irq_restore(key);return;
    }
#endif
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    if(work_claim(argument) && work.producing) {++work.stats.context_errors;osal_irq_restore(key);return;}
#endif
    if(!work_claim(argument) || !work.pending) { osal_irq_restore(key); return; }
    if(osal_in_interrupt() || (work.have_tid && work.host_tid!=osal_get_current_tid())
#if defined(WS63_AUDIO_PCM_RESPONSE_PRIORITY) || defined(WS63_AUDIO_PCM_RELAY_READY_PRIORITY)
       || LOS_TaskPriGet((uint32_t)osal_get_current_tid())!=WS63_AUDIO_HOST_PRIORITY
#endif
    ) {
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
        trace_cancel(WS63_WAKE_CONTEXT);
#endif
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
        if(work.tail_kind){continuation_count(&work.continuation.cancelled);work.tail_kind=0;}
#endif
        ++work.stats.context_errors; work.enabled=0; work.pending=0;
        osal_irq_restore(key); return;
    }
    if(!work.enabled || instance!=work.instance || instance!=g_gle_fsminst) {
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
        trace_cancel(WS63_WAKE_DISABLED);
#endif
#ifdef WS63_AUDIO_PCM_RELAY_SUBMIT_DEFER
        restore_submit_locked();
#endif
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
        if(work.tail_kind){continuation_count(&work.continuation.cancelled);work.tail_kind=0;}
#endif
        work.pending=0; ++work.stats.cancelled; osal_irq_restore(key); return;
    }
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
    if(work.tail_kind){continuation_count(&work.continuation.executed);work.tail_kind=0;}
#endif
    work.host_tid=osal_get_current_tid();
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    if(!work.have_tid){relay.stats.host_tid=(uint32_t)work.host_tid;relay.stats.host_initial_priority=LOS_TaskPriGet((uint32_t)work.host_tid);}
#endif
    work.have_tid=1;
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
    idle_revoke(); /* no offer from an older executing/queued publication */
#endif
    /* Entering a callback is not proof that its budget consumed the FIFO.
     * Keep RX pending until that owner's atomic empty/custody acknowledgement.
     * Other reasons retain the original per-invocation consumption semantics. */
    unsigned keep=0;
#ifdef WS63_AUDIO_PCM_RX_WAKE_DRAIN
    keep|=16u;
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    /* The producer runs BEFORE enqueue. An IRQ for a later source opportunity
     * can arrive while this older Host item is pending. Only a new producer
     * reservation may consume that wake; Host entry has not offered it. */
    keep|=SOURCE_DEADLINE_WAKE;
    if((work.dirty&SOURCE_DEADLINE_WAKE) && work.stats.deadline_preserved!=UINT32_MAX)
        ++work.stats.deadline_preserved;
#endif
    work.dirty&=keep;
    void (*callback)(void *)=work.callback; void *user=work.user;
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    trace_join_pending();
    unsigned trace_begin=timing.begin,trace_end=timing.end;
    trace_host(trace_begin,trace_end,0);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_JOBS
    int source_traced=source_host_enter();
#endif
#ifdef WS63_AUDIO_PCM_RX_WAKE_DRAIN
    work.callback_active=1;
#endif
    osal_irq_restore(key);
#ifdef WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS
    ws63_irq_runtime_enable();
#endif
#ifdef WS63_AUDIO_SYSTEM_NMI
    ws63_audio_nmi_host_enter();
#endif
    callback(user); /* pending stays set: no concurrent/reentrant slot reuse */
#ifdef WS63_AUDIO_SYSTEM_NMI
    ws63_audio_nmi_host_exit();
#endif
    key=osal_irq_lock(); ++work.stats.executed; work.pending=0;
#ifdef WS63_AUDIO_PCM_RX_WAKE_DRAIN
    work.callback_active=0;
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_JOBS
    if(source_traced)source_host_leave();
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    trace_host(trace_begin,trace_end,1);
#endif
    /* Completion can interrupt the callback after it drained TX; the bridge
     * may already have consumed its wake and got BUSY. Re-arm after release. */
    if(work.enabled && work.signal_enabled && work.dirty) { ++work.stats.rearms;signal_locked(); }
    osal_irq_restore(key);
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
    host_continue(); /* after the original callback, job and trace have left */
#endif
}
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
static __attribute__((noinline)) void host_continue(void)
{
    unsigned key=osal_irq_lock();continuation_count(&work.continuation.checks);
    unsigned reasons=work.dirty&28u; /* deadline, control and native RX only */
    if(!reasons || !work.enabled || !work.signal_enabled || work.pending || work.producing ||
       osal_in_interrupt() || !work.have_tid || work.host_tid!=osal_get_current_tid() ||
       !work.instance || work.instance!=g_gle_fsminst) {osal_irq_restore(key);return;}
    if(!work.tail_budget || work.stats.posted==UINT32_MAX || work.publication==UINT32_MAX) {
        continuation_count(&work.continuation.deferred);
        if(work.stats.posted==UINT32_MAX || work.publication==UINT32_MAX)work.continuation.overflow=1;
        osal_irq_restore(key);return; /* original dirty relay wake remains */
    }
    work.tail_budget=0;work.tail_kind=1;work.tail_enqueuing=1;work.pending=1;
    ++work.publication;++work.stats.posted;
#ifdef WS63_RX_WAKE_TRACE
    stamp_reservation();
#endif
    continuation_count(&work.continuation.posted);
    if(reasons&4u)continuation_count(&work.continuation.deadline);
    if(reasons&8u)continuation_count(&work.continuation.control);
    if(reasons&16u)continuation_count(&work.continuation.receive);
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    timing.begin=timing.unposted;timing.end=timing.stats.samples;timing.unposted=timing.end;
    uint32_t post=work.stats.posted;trace_post_begin();
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    relay.post_wait_begin_us=relay.post_wait_return_us=0;relay.post_wait_sequence=0;relay.post_wait_result=AUDIO_E_STATE;
#endif
#endif
    void *instance=work.instance,*argument=work_argument();osal_irq_restore(key);
    fsm_event_func_external(instance,execute,cancel,argument,1); /* queue only, no producer */
    key=osal_irq_lock();work.tail_enqueuing=0;
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    trace_post_end(post);
#endif
    osal_irq_restore(key);
}
audio_result ws63_native_work_continuation_read(ws63_host_continuation_stats *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt() || !work.have_tid || work.host_tid!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();*out=work.continuation;out->queued=work.pending && work.tail_kind;
    out->epoch=work.stats.posted;osal_irq_restore(key);return AUDIO_OK;
}
#endif
audio_result ws63_native_work_configure(void (*callback)(void *),void *user)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(!callback) return AUDIO_E_ARGUMENT;
    unsigned int key=osal_irq_lock();
    if(work.pending || work.enabled || work.waiting) { osal_irq_restore(key); return AUDIO_E_BUSY; }
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
    if(work.preparing) { osal_irq_restore(key); return AUDIO_E_BUSY; }
    work.prepare=NULL;work.prepare_due=0;
#endif
#if defined(WS63_AUDIO_PCM_RESPONSE_PRIORITY) || defined(WS63_AUDIO_PCM_RELAY_READY_PRIORITY)
    /* Creation API return values alone are not proof of the applied priority.
     * Reject before publishing this owner or installing its optional hook. */
    if(LOS_TaskPriGet((uint32_t)osal_get_current_tid())!=WS63_AUDIO_RELAY_PRIORITY) {
        osal_irq_restore(key);return AUDIO_E_STATE;
    }
#endif
    work.callback=callback; work.user=user; work.enabled=1; work.have_tid=0;
#ifdef WS63_RX_PRIOR_HISTORY
    prior_owner.token=0; /* never join across a registration boundary */
#endif
    work.producer_tid=osal_get_current_tid();work.dirty=0;work.signal_enabled=0;
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
    idle_revoke();
#endif
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    work.producer=NULL;work.producer_user=NULL;work.producing=0;work.producer_started=0;
#endif
#ifdef WS63_AUDIO_PCM_SCHEDULE_TRACE
    (void)ws63_schedule_trace_begin(); /* optional observer, no admission power */
#endif
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    relay.stats.relay_tid=(uint32_t)work.producer_tid;
    relay.stats.relay_initial_priority=LOS_TaskPriGet((uint32_t)work.producer_tid);
    relay.wait_begin_us=relay.wait_return_us=0;relay.wait_result=AUDIO_OK;
#endif
    osal_irq_restore(key); return AUDIO_OK;
}
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
audio_result ws63_native_work_set_producer(void (*producer)(void *),void *user)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!producer)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!work.enabled || work.producer_tid!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(work.pending || work.producer_started || work.producer)r=AUDIO_E_BUSY;
    else {work.producer=producer;work.producer_user=user;}
    osal_irq_restore(key);return r;
}
int ws63_native_work_producer_owned(void)
{
    unsigned key=osal_irq_lock();
    int owned=!osal_in_interrupt() && work.enabled && work.pending && work.producing &&
        work.producer && work.producer_tid==osal_get_current_tid();
    osal_irq_restore(key);return owned;
}
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
audio_result ws63_native_work_set_source_prepare(audio_result (*prepare)(uint32_t,uint64_t))
{
    if(!prepare)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();
    audio_result r=AUDIO_OK;
    if(!work.enabled || work.producer_tid!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(!work.producer || work.producer_started || work.prepare)r=AUDIO_E_BUSY;
    else work.prepare=prepare;
    osal_irq_restore(key);return r;
}
static void count_source_preparation(audio_result result)
{
    if(work.stats.prepare_calls!=UINT32_MAX)++work.stats.prepare_calls;
    if(result==AUDIO_OK && work.stats.prepare_ready!=UINT32_MAX)++work.stats.prepare_ready;
}
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
void ws63_native_work_note_source_preparation(audio_result result)
{
    unsigned key=osal_irq_lock();count_source_preparation(result);osal_irq_restore(key);
}
#endif
void ws63_native_work_note_prepared_source(void)
{
    unsigned key=osal_irq_lock();
    if(work.stats.prepare_used!=UINT32_MAX)++work.stats.prepare_used;
    osal_irq_restore(key);
}
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
void ws63_native_work_note_host_prepared_source(void)
{
    unsigned key=osal_irq_lock();
    if(work.stats.prepare_used!=UINT32_MAX)++work.stats.prepare_used;
    if(work.stats.host_prepare_used!=UINT32_MAX)++work.stats.host_prepare_used;
    osal_irq_restore(key);
}
#endif
#endif
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
audio_result ws63_native_work_source_release_read(uint32_t generation,uint64_t due,ws63_source_release *out)
{
    if(!out || !generation || !due)return AUDIO_E_ARGUMENT;
    if(!ws63_native_work_producer_owned()
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
       && !source_context()
#endif
       )return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();*out=timing.last_fire;
    for(unsigned i=0;i<timing.first_used;i++)
        if(timing.first_fire[i].generation==generation && timing.first_fire[i].due_us==due) {
            *out=timing.first_fire[i];break;
        }
    out->cache_evicted=timing.fire_evicted;
    if(
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
       timing.release_serial==UINT32_MAX ||
#else
       timing.stats.seen==UINT32_MAX ||
#endif
       timing.fire_evicted==UINT32_MAX)out->flags|=2u;
    osal_irq_restore(key);
    return AUDIO_OK;
}
#endif
audio_result ws63_native_work_producer_reasons(uint32_t *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!ws63_native_work_producer_owned())r=AUDIO_E_CONTEXT;
    else *out=work.dirty;
    osal_irq_restore(key);return r;
}
#endif
audio_result ws63_native_work_kick(void)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    unsigned int key=osal_irq_lock();
    if(!work.enabled || !g_gle_fsminst) { osal_irq_restore(key); return AUDIO_E_STATE; }
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
    if(work.preparing) { osal_irq_restore(key); return AUDIO_E_BUSY; }
    if(work.pending && work.prepare_due && work.prepare && !work.producing &&
       work.producer_tid==osal_get_current_tid() && work.instance==g_gle_fsminst) {
        const uint32_t generation=work.prepare_generation;
        const uint64_t due=work.prepare_due;
        audio_result (*prepare)(uint32_t,uint64_t)=work.prepare;
        work.prepare_due=0;work.preparing=1;++work.stats.coalesced;
#ifdef WS63_RX_WAKE_TRACE
        if(work.prepare_kicks!=UINT32_MAX)++work.prepare_kicks;
#endif
        osal_irq_restore(key);
        audio_result result=prepare(generation,due);
        key=osal_irq_lock();work.preparing=0;
        count_source_preparation(result);
        osal_irq_restore(key);return AUDIO_E_BUSY;
    }
#endif
    if(work.pending) { ++work.stats.coalesced; osal_irq_restore(key); return AUDIO_E_BUSY; }
    if(work.stats.posted==UINT32_MAX || work.publication==UINT32_MAX) {
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
        work.continuation.overflow=1;
#endif
        osal_irq_restore(key);return AUDIO_E_RESOURCE;
    }
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    if(work.producer_tid!=osal_get_current_tid()) {osal_irq_restore(key);return AUDIO_E_CONTEXT;}
#endif
    /* Invalidate the previous queued identity BEFORE opening the producer
     * borrow. A stale execute/cancel cannot name this pending reservation,
     * even when the old instance/static slot address has been reused. */
    ++work.publication;
#ifdef WS63_RX_WAKE_TRACE
    stamp_reservation();
#endif
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
    idle_revoke();
#endif
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    /* Reserve before opening IRQs: a notification never queues a concurrent
     * Host item, and a recursive kick observes this exact borrowed slot. */
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
    work.prepare_due=0;
#endif
    work.pending=1;work.producing=1;work.producer_started=1;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    /* Coalesced/BUSY kicks never reach this acknowledgement. A timer IRQ
     * after this point sets the level again and survives the new Host item. */
    if(work.dirty&SOURCE_DEADLINE_WAKE) {
        work.dirty&=~(unsigned)SOURCE_DEADLINE_WAKE;
        if(work.stats.deadline_offers!=UINT32_MAX)++work.stats.deadline_offers;
    }
#endif
    void *producer_instance=g_gle_fsminst;
    void (*producer)(void *)=work.producer;void *producer_user=work.producer_user;
    osal_irq_restore(key);
    if(producer)producer(producer_user);
    key=osal_irq_lock();work.producing=0;
#ifdef RETAIN_SOURCE_EDGE
    /* prepare_due was cleared at reservation. Discard this optional hint
     * on SUBMIT, control, RX or Host timer work. Retain the dirty wake in
     * every case. The owner rechecks generation, ordinal and expiry. */
    if(work.prepare_due && (work.dirty&~(1u|SOURCE_DEADLINE_WAKE)))work.prepare_due=0;
#endif
    if(!work.enabled || !g_gle_fsminst || g_gle_fsminst!=producer_instance) {
#ifdef WS63_AUDIO_PCM_RELAY_SUBMIT_DEFER
        restore_submit_locked();
#endif
        work.pending=0;osal_irq_restore(key);return AUDIO_E_STATE;
    }
#endif
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
    work.tail_budget=1;work.tail_kind=0;
#endif
    work.pending=1; work.instance=g_gle_fsminst; ++work.stats.posted;
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    timing.begin=timing.unposted;timing.end=timing.stats.samples;timing.unposted=timing.end;
    uint32_t trace_post_id=work.stats.posted;
    trace_post_begin();
#endif
    void *instance=work.instance,*argument=work_argument(); osal_irq_restore(key);
    fsm_event_func_external(instance,execute,cancel,argument,1);
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    key=osal_irq_lock();trace_post_end(trace_post_id);osal_irq_restore(key);
#endif
    return AUDIO_OK; /* enqueue attempted; completion/cancellation is observed separately */
}
#if defined(WS63_AUDIO_PCM_SUBMIT_DRAIN) || defined(WS63_AUDIO_PCM_RX_WAKE_DRAIN)
audio_result ws63_native_work_kick_notified(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!work.enabled || !work.signal_enabled)r=AUDIO_E_STATE;
    else if(work.producer_tid!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(!work.dirty){
#ifdef WS63_AUDIO_PCM_SUBMIT_DRAIN
        drain_count(&submit_drain.empty_wakes);
#endif
#ifdef WS63_AUDIO_PCM_RX_WAKE_DRAIN
        receive_count(&receive_drain.empty_wakes);
#endif
        r=AUDIO_E_BUSY;
    }
    if(r==AUDIO_E_STATE || r==AUDIO_E_CONTEXT) {
#ifdef WS63_AUDIO_PCM_SUBMIT_DRAIN
        drain_count(&submit_drain.rejected);
#endif
#ifdef WS63_AUDIO_PCM_RX_WAKE_DRAIN
        receive_count(&receive_drain.rejected);
#endif
    }
    osal_irq_restore(key);
    /* Reuse normal slot reservation/coalescing/queueing. A Host preemption
     * after this read may leave a redundant post, never lost work; holding
     * IRQ exclusion across the external allocator/enqueue would be unsafe. */
    return r==AUDIO_OK?ws63_native_work_kick():r;
}
#endif
#ifdef WS63_AUDIO_PCM_SUBMIT_DRAIN
audio_result ws63_native_work_submission_drained(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!work.enabled || !work.signal_enabled)r=AUDIO_E_STATE;
    else if(!work.have_tid || !work.pending || work.host_tid!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    if(r==AUDIO_OK) {
        drain_count(&submit_drain.checks);
        if(work.dirty&2u)drain_count(&submit_drain.cleared);
        work.dirty&=~2u;
        if(work.dirty)drain_count(&submit_drain.preserved);
    } else drain_count(&submit_drain.rejected);
    osal_irq_restore(key);return r;
}
void ws63_native_work_submission_stats(ws63_submit_drain_stats *out)
{
    if(out){unsigned key=osal_irq_lock();*out=submit_drain;out->source_mask=work.dirty;osal_irq_restore(key);}
}
#endif
audio_result ws63_native_work_stop(void)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    unsigned int key=osal_irq_lock(); work.enabled=0;
    work.signal_enabled=0;work.dirty=0;
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
    idle_revoke();
#endif
#ifdef WS63_AUDIO_PCM_SCHEDULE_TRACE
    (void)ws63_schedule_trace_end();
#endif
    if(work.waiting && work.signal_ready)signal_locked();
    unsigned busy=work.pending;
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
    work.prepare_due=0;busy|=work.preparing;
#endif
    audio_result r=busy?AUDIO_E_BUSY:AUDIO_OK; osal_irq_restore(key); return r;
}
void ws63_native_work_get_stats(ws63_native_work_stats *out)
{
    if(!out) return;
    unsigned int key=osal_irq_lock(); *out=work.stats; osal_irq_restore(key);
}
