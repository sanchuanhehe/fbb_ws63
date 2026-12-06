#include "ws63_native_deadline.h"
#include "ws63_native_work.h"
#include "soc_osal.h"
#include "timer.h"
#include "tcxo.h"
#include <limits.h>
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
#include "los_task.h"
#endif
typedef struct {
    timer_handle_t timer;
    uint64_t due;
    uint32_t token,maximum_us;
    long owner;
    unsigned have_owner,fault;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    uint64_t source_hint_due;
    unsigned armed_overdue;
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
    uint64_t source_fired_due;
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    unsigned carries_source; /* Host lane's current arm also owns a source wake */
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    uint64_t armed_us,fire_due_us,fire_us;
    uint32_t fire_generation,fire_token,arm_origin,fire_origin;
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    uint64_t notify_begin_us,notify_return_us;
    uint32_t fire_tid,fire_priority,fire_irq;
#ifdef WS63_AUDIO_PCM_KERNEL_CONTEXT
    ws63_kernel_context kernel;
#endif
#endif
#endif
    ws63_native_deadline_stats stats;
} deadline_state;
static deadline_state deadline;
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
#ifndef WS63_AUDIO_PCM_SOURCE_OWNER
#error A separate source timer requires the retained source owner
#endif
static deadline_state source_deadline;
#endif

static inline __attribute__((always_inline)) void deadline_expired(deadline_state *d,uintptr_t token)
{
    unsigned key=osal_irq_lock();
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    /* A fault in either lane invalidates this stream's wake admission. */
    if(!deadline.stats.active || deadline.fault || source_deadline.fault) {
        ++d->stats.stale;osal_irq_restore(key);return;
    }
#endif
    if(!d->stats.active || !d->stats.armed || token!=d->token || d->fault) {
        ++d->stats.stale;osal_irq_restore(key);return;
    }
    d->stats.armed=0;++d->stats.fired;
    uint64_t now=uapi_tcxo_get_us();
#if defined(WS63_AUDIO_PCM_SOURCE_WAKE_ONCE) || defined(WS63_AUDIO_PCM_SERVICE_TIMING)
    unsigned shared_source=0;
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    shared_source=d==&deadline && d->carries_source;
    d->carries_source=0;
#endif
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
    if((d==&source_deadline || shared_source) && now>=d->due) {
        if(d->due>source_deadline.source_fired_due)source_deadline.source_fired_due=d->due;
        if(shared_source && d->stats.shared_source_fired!=UINT32_MAX)++d->stats.shared_source_fired;
    }
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    d->fire_due_us=d->due;d->fire_us=now;
    d->fire_generation=d->stats.generation;d->fire_token=d->token;
    d->fire_origin=d->arm_origin;
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    /* Direct kernel getters have no error logging/allocation path. The task
     * is the interrupted task, not proof of which nested IRQ blocked relay. */
    d->fire_tid=LOS_CurTaskIDGet();d->fire_priority=LOS_TaskPriGet(d->fire_tid);
    d->fire_irq=(uint32_t)!!osal_in_interrupt();
#ifdef WS63_AUDIO_PCM_KERNEL_CONTEXT
    uint64_t context_begin=uapi_tcxo_get_us();
    ws63_kernel_context_read(d->fire_tid,d->fire_priority,&d->kernel);
    d->kernel.begin_us=context_begin;d->kernel.end_us=uapi_tcxo_get_us();
#endif
#endif
#endif
    if(now<d->due)++d->stats.early;
    else if(now-d->due>d->stats.late_max_us)d->stats.late_max_us=now-d->due;
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    ws63_native_work_observe_deadline(d->stats.generation,d->token,d->due,now,shared_source);
#endif
    /* No timer re-arm, Host enqueue, user callback, logging or allocation. */
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    d->notify_begin_us=uapi_tcxo_get_us();
#endif
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
    if(d==&deadline && !shared_source)ws63_native_work_notify_host_deadline();
    else
#endif
        ws63_native_work_notify_deadline();
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    d->notify_return_us=uapi_tcxo_get_us();
#endif
    osal_irq_restore(key);
}
static void expired(uintptr_t token)
{ deadline_expired(&deadline,token); }
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
static void source_expired(uintptr_t token)
{ deadline_expired(&source_deadline,token); }
#endif

audio_result ws63_native_deadline_init(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();
    if(!deadline.timer) {
        uint32_t max=uapi_timer_get_max_us();
        if(max<10000 || uapi_timer_create(TIMER_INDEX_1,&deadline.timer)!=ERRCODE_SUCC || !deadline.timer) {
            ++deadline.stats.errors;osal_irq_restore(key);return AUDIO_E_RESOURCE;
        }
        deadline.maximum_us=max;deadline.stats.allocated=1;
    }
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    if(!source_deadline.timer) {
        /* Keep the first lease on a partial allocation; a retry may only
         * acquire the still-missing slot in the shared timer1 pool. */
        if(uapi_timer_create(TIMER_INDEX_1,&source_deadline.timer)!=ERRCODE_SUCC || !source_deadline.timer) {
            ++source_deadline.stats.errors;osal_irq_restore(key);return AUDIO_E_RESOURCE;
        }
        source_deadline.maximum_us=deadline.maximum_us;source_deadline.stats.allocated=1;
        source_deadline.token=WS63_SOURCE_TIMER_TOKEN_BIT;
    }
#endif
    osal_irq_restore(key);return AUDIO_OK;
}
static int deadline_healthy(void)
{
    return deadline.timer && !deadline.fault
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        && source_deadline.timer && !source_deadline.fault
#endif
        ;
}
audio_result ws63_native_deadline_begin(uint32_t generation)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(deadline.have_owner && deadline.owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(!deadline_healthy())r=AUDIO_E_RESOURCE;
    else if(deadline.stats.active || deadline.stats.armed)r=AUDIO_E_BUSY;
    else {
        deadline.owner=osal_get_current_tid();deadline.have_owner=1;
        deadline.stats.generation=generation;deadline.stats.active=1;
#ifdef WS63_AUDIO_PCM_R1_FAILURES
        deadline.arm_origin=WS63_ARM_UNKNOWN; /* before the first arm of this lease */
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        deadline.carries_source=0;
        source_deadline.stats.generation=generation;source_deadline.stats.active=1;
        source_deadline.source_hint_due=0;
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
        source_deadline.source_fired_due=0;
#endif
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
        deadline.source_hint_due=0;
#endif
    }
    osal_irq_restore(key);return r;
}
audio_result ws63_native_deadline_ensure(uint32_t generation)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_E_BUSY;
    if(deadline.have_owner && deadline.owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(!deadline_healthy())r=AUDIO_E_RESOURCE;
    else if(deadline.stats.active)r=deadline.stats.generation==generation?AUDIO_OK:AUDIO_E_STALE;
    else if(deadline.stats.armed)r=AUDIO_E_STATE;
    osal_irq_restore(key);
    return r==AUDIO_E_BUSY?ws63_native_deadline_begin(generation):r;
}
typedef enum { ARM_NORMAL,ARM_SOURCE_HINT,ARM_PRESERVE_FUTURE } deadline_arm_mode;
enum { MINIMUM_ARM_US=50 };

static inline __attribute__((always_inline)) audio_result deadline_arm_locked(deadline_state *d,uint32_t generation,
    uint64_t due,timer_callback_t callback,deadline_arm_mode mode,unsigned preserve_host_irq,
    ws63_deadline_arm_origin origin)
{
#ifndef WS63_AUDIO_SOURCE_IRQ_ENTRY
    (void)generation;
#endif
#ifndef WS63_AUDIO_PCM_R1_FAILURES
    (void)origin;
#endif
    audio_result r=AUDIO_OK;
    if(d->stats.armed && d->due==due) { /* unrelated wakes do not postpone the deadline */ }
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    else if(d==&deadline && d->token==WS63_SOURCE_TIMER_TOKEN_BIT-1u) {
        d->fault=1;++d->stats.errors;r=AUDIO_E_RESOURCE;
    }
#endif
    else if(d->token==UINT32_MAX) { d->fault=1;++d->stats.errors;r=AUDIO_E_RESOURCE; }
    else {
        uint64_t now=uapi_tcxo_get_us();uint64_t wait=due>now?due-now:0;
        /* Moving a still-live shared source onto a second lease must not
         * replace an imminent IRQ with a new minimum-duration timer. */
        if(mode==ARM_PRESERVE_FUTURE) {
            if(!now)return AUDIO_E_DATA;
            if(d->stats.armed || wait<MINIMUM_ARM_US)return AUDIO_E_BUSY;
        }
        /* An RX target can replace a Host-only wake while the source lane is
         * idle. Leave a due or imminent old IRQ live: the timer's minimum
         * duration would otherwise risk postponing work already about to run. */
        if(preserve_host_irq && (!now || d->due<=now || d->due-now<=MINIMUM_ARM_US))
            return AUDIO_E_BUSY;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
        uint64_t sampled=now;
#endif
        /* Bound early-fire correction and overdue scheduling; never spin/arm0.
         * Always recompute from the absolute source deadline, not last firing. */
        if(wait<MINIMUM_ARM_US)wait=MINIMUM_ARM_US;
        if(wait>d->maximum_us)r=AUDIO_E_ARGUMENT;
        else {
            /* ROM start updates elapsed time of existing running timers. Stop
             * our old arm before replacing it so that update cannot subtract
             * old elapsed time from the newly installed relative duration. */
            if(mode!=ARM_PRESERVE_FUTURE && d->stats.armed && uapi_timer_stop(d->timer)!=ERRCODE_SUCC) {
                d->stats.active=0;d->fault=1;++d->stats.errors;
                return AUDIO_E_RESOURCE;
            }
            if(mode!=ARM_PRESERVE_FUTURE && d->stats.armed) {
                ++d->stats.cancelled;d->stats.armed=0;
                /* wait was checked before changing a live arm. Stopping it
                 * takes time too: retain the absolute target, not that stale
                 * relative duration. Do not restart an unrelated same-due wake. */
                uint64_t stopped=uapi_tcxo_get_us();
                if(!stopped || stopped<now) {
                    d->stats.active=0;d->fault=1;++d->stats.errors;
                    return AUDIO_E_DATA;
                }
                wait=due>stopped?due-stopped:0;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
                sampled=stopped;
#endif
                if(wait<MINIMUM_ARM_US)wait=MINIMUM_ARM_US;
            }
            ++d->token;d->due=due;d->stats.armed=1;
#ifdef WS63_AUDIO_PCM_R1_FAILURES
            d->armed_us=now;d->arm_origin=WS63_ARM_UNKNOWN;
#endif
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
            uint64_t arm_begin=uapi_tcxo_get_us();
#endif
            if(uapi_timer_start(d->timer,(uint32_t)wait,callback,d->token)!=ERRCODE_SUCC) {
                d->stats.active=0;d->fault=1;++d->stats.errors;r=AUDIO_E_RESOURCE;
                /* Could retain native state: cancel must confirm stop, no free. */
            } else {
                ++d->stats.arms;
#ifdef WS63_AUDIO_PCM_R1_FAILURES
                d->arm_origin=(uint32_t)origin;
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
                d->armed_overdue=sampled && sampled>=due;
#endif
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
                /* Same successful token and relative wait, before restoring
                 * IRQs. The two reads observe software API boundaries, not
                 * timer hardware installation or a physical IRQ assertion.
                 * Do not recompute/retarget the original schedule here. */
                ws63_native_work_observe_arm(generation,d->token,due,arm_begin,
                    uapi_tcxo_get_us(),(uint32_t)wait);
#endif
            }
        }
    }
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    /* Reuse the successful arm's original (or post-stop) clock under the
     * same exclusion. A source target is monotone within its lease. Its
     * timer remains the fallback if the software wake is already pending. */
    if(mode==ARM_SOURCE_HINT && r==AUDIO_OK && d->armed_overdue && due>d->source_hint_due) {
        d->source_hint_due=due;
        ws63_native_work_request_source_due();
    }
#endif
    return r;
}
static audio_result deadline_stop_locked(deadline_state *d)
{
    if(!d->stats.armed)return AUDIO_OK;
    if(uapi_timer_stop(d->timer)!=ERRCODE_SUCC) {
        d->fault=1;++d->stats.errors;return AUDIO_E_RESOURCE;
    }
    d->stats.armed=0;++d->stats.cancelled;return AUDIO_OK;
}

static inline __attribute__((always_inline)) audio_result deadline_at(uint32_t generation,uint64_t due,int source)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!deadline.have_owner || deadline.owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(!deadline.stats.active || !deadline_healthy())r=AUDIO_E_STATE;
    else if(generation!=deadline.stats.generation)r=AUDIO_E_STALE;
    else {
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        /* Pending START and STOP/DRAIN use the original Host-only lane. */
        uint64_t now=uapi_tcxo_get_us();
        if(!now)r=AUDIO_E_DATA;
        else if(due>now && due-now>deadline.maximum_us)r=AUDIO_E_ARGUMENT;
        else r=deadline_stop_locked(&source_deadline);
#endif
        if(r==AUDIO_OK)r=deadline_arm_locked(&deadline,generation,due,expired,source?ARM_SOURCE_HINT:ARM_NORMAL,0,
            source?WS63_ARM_SOURCE:WS63_ARM_DIRECT);
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        if(r==AUDIO_OK)deadline.carries_source=(unsigned)source;
#endif
    }
    osal_irq_restore(key);return r;
}
audio_result ws63_native_deadline_at(uint32_t generation,uint64_t due)
{ return deadline_at(generation,due,0); }
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
audio_result ws63_native_deadline_at_source(uint32_t generation,uint64_t due)
{ return deadline_at(generation,due,1); }
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
static __attribute__((noinline)) audio_result cover_shared_source(uint32_t generation)
{
    /* The old Host token remains live until the independent arm succeeds.
     * Never displace a different obligation already running on that lane. */
    if(source_deadline.stats.armed)
        return source_deadline.due==deadline.due?AUDIO_OK:AUDIO_E_BUSY;
    return deadline_arm_locked(&source_deadline,generation,deadline.due,source_expired,ARM_PRESERVE_FUTURE,0,WS63_ARM_SOURCE);
}

audio_result ws63_native_deadline_cover_rx(uint32_t generation,uint64_t due,ws63_rx_wake_origin origin)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !due)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(deadline.have_owner && deadline.owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(!deadline_healthy())r=AUDIO_E_STATE;
    else if(!deadline.stats.active)r=AUDIO_E_BUSY;
    else if(deadline.stats.generation!=generation)r=AUDIO_E_STALE;
    else {
        if(origin==WS63_RX_WAKE_FULL_POLL && deadline.stats.rx_full_calls<UINT32_MAX)
            ++deadline.stats.rx_full_calls;
        if(deadline.stats.armed && due>=deadline.due) {
            if(due>deadline.due) {
                if(origin!=WS63_RX_WAKE_RETRY && deadline.stats.rx_earlier<UINT32_MAX)++deadline.stats.rx_earlier;
                r=AUDIO_E_BUSY;
            }
            osal_irq_restore(key);return r;
        }
        if(origin==WS63_RX_WAKE_FULL_POLL) {
            /* The ordinary channel pass resolves due RX itself after this
             * check. Do not displace either live lane to post it again. */
            uint64_t now=uapi_tcxo_get_us();
            if(!now || due<=now) {
                if(now && deadline.stats.rx_full_due<UINT32_MAX)++deadline.stats.rx_full_due;
                osal_irq_restore(key);
                return AUDIO_E_BUSY;
            }
        }
        unsigned shared=deadline.stats.armed && deadline.carries_source;
        unsigned host_only=deadline.stats.armed && !shared && !source_deadline.stats.armed;
        if(shared)r=cover_shared_source(generation);
        ws63_deadline_arm_origin arm=WS63_ARM_RX_ENTRY;
        if(origin==WS63_RX_WAKE_FULL_POLL)arm=WS63_ARM_RX_FULL;
        if(origin==WS63_RX_WAKE_RETRY)arm=WS63_ARM_RX_RETRY;
        if(r==AUDIO_OK)r=deadline_arm_locked(&deadline,generation,due,expired,ARM_NORMAL,host_only,
            arm);
        if(r==AUDIO_OK) {
            deadline.carries_source=0;
            if(shared && deadline.stats.rx_entry_splits<UINT32_MAX)++deadline.stats.rx_entry_splits;
            if(host_only && deadline.stats.rx_entry_host_only<UINT32_MAX)++deadline.stats.rx_entry_host_only;
            if(origin==WS63_RX_WAKE_FULL_POLL && deadline.stats.rx_full_arms<UINT32_MAX)
                ++deadline.stats.rx_full_arms;
            if(origin==WS63_RX_WAKE_RETRY && deadline.stats.rx_retry_arms<UINT32_MAX)
                ++deadline.stats.rx_retry_arms;
            if(deadline.stats.rx_entry_arms<UINT32_MAX)++deadline.stats.rx_entry_arms;
        }
    }
    osal_irq_restore(key);return r;
}
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
audio_result ws63_native_deadline_prearm_source(uint32_t generation,uint64_t due,uint64_t host_due)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!due)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r;
    if(!deadline.have_owner || deadline.owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(!deadline.stats.active || !deadline_healthy())r=AUDIO_E_STATE;
    else if(generation!=deadline.stats.generation)r=AUDIO_E_STALE;
    else {
        uint64_t now=uapi_tcxo_get_us();
        if(!now)r=AUDIO_E_DATA;
        else if((host_due && (!deadline.stats.armed || deadline.due!=host_due || host_due<=now)) ||
            (!host_due && deadline.stats.armed) || due<=now || due<=source_deadline.source_fired_due ||
            (source_deadline.stats.armed && source_deadline.due>due))
            r=AUDIO_E_BUSY;
        else if(deadline.stats.armed && deadline.due==due) {
            r=source_deadline.stats.armed?AUDIO_E_BUSY:AUDIO_OK;
            if(r==AUDIO_OK)deadline.carries_source=1;
        }
        else r=deadline_arm_locked(&source_deadline,generation,due,source_expired,ARM_NORMAL,0,WS63_ARM_SOURCE);
    }
    osal_irq_restore(key);return r;
}

static __attribute__((noinline)) audio_result deadline_roll_source_locked(uint32_t generation,
    uint64_t old_due,uint64_t host_due,uint64_t now,uint32_t period,unsigned *shared)
{
    uint64_t elapsed=now-old_due;
    uint64_t current=elapsed<period?old_due:now-elapsed%period;
    if(current>UINT64_MAX-period)return AUDIO_E_RESOURCE;
    uint64_t next=current+period;
    deadline_state *source=&source_deadline;
    if(old_due<=source->source_fired_due && old_due!=host_due && source->stats.repeat_skipped!=UINT32_MAX)
        ++source->stats.repeat_skipped;

    audio_result r=AUDIO_OK;
    /* A callback already pending for this slot can make its own offer.
     * Preserve any independently armed later source target as well. */
    int pending=source->stats.armed && source->due==current;
    if(!pending && !(source->stats.armed && source->due>next)) {
        if(next==host_due) {
            r=deadline_stop_locked(source);
            *shared=1;
        }
        else {
            int replacing=!source->stats.armed || source->due!=next;
            r=deadline_arm_locked(source,generation,next,source_expired,ARM_NORMAL,0,WS63_ARM_SOURCE);
            if(r==AUDIO_OK && replacing && source->stats.cadence_arms!=UINT32_MAX)
                ++source->stats.cadence_arms;
        }
    }
    /* The source task still decides its index from time and the real lease.
     * Offer at most once per current slot, only after urgent Host work gives
     * way. Never synthesize PCM, replay an old frame or alter its deadline. */
    if(r==AUDIO_OK && !pending && current>source->source_hint_due && (!host_due || now<host_due)) {
        source->source_hint_due=current;
        ws63_native_work_request_source_due();
    }
    return r;
}
#endif
audio_result ws63_native_deadline_stream_at(uint32_t generation,uint64_t source_due,uint64_t host_due,
    uint32_t period)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!source_due || !period)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!deadline.have_owner || deadline.owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(!deadline.stats.active || !deadline_healthy())r=AUDIO_E_STATE;
    else if(generation!=deadline.stats.generation)r=AUDIO_E_STALE;
    else {
        uint64_t now=uapi_tcxo_get_us();
        if(!now)r=AUDIO_E_DATA;
        else if(period>deadline.maximum_us || (source_due>now && source_due-now>deadline.maximum_us) ||
                (host_due>now && host_due-now>deadline.maximum_us))r=AUDIO_E_ARGUMENT;
        else {
            unsigned shared=0;
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
            if(source_due<=now && (source_due<=source_deadline.source_fired_due || now-source_due>=period))
                r=deadline_roll_source_locked(generation,source_due,host_due,now,period,&shared);
            else
#endif
            if(source_due==host_due) {
                /* Coalesce coincident targets without suppressing Host duty. */
                r=deadline_stop_locked(&source_deadline);
                shared=1;
            }
            else r=deadline_arm_locked(&source_deadline,generation,source_due,source_expired,ARM_SOURCE_HINT,0,WS63_ARM_SOURCE);
            if(r==AUDIO_OK)r=host_due?deadline_arm_locked(&deadline,generation,host_due,expired,ARM_NORMAL,0,WS63_ARM_STREAM):
                deadline_stop_locked(&deadline);
            if(r==AUDIO_OK)deadline.carries_source=shared;
        }
    }
    osal_irq_restore(key);return r;
}

void ws63_native_deadline_get_source_stats(ws63_native_deadline_stats *out)
{
    if(out) { unsigned key=osal_irq_lock();*out=source_deadline.stats;osal_irq_restore(key); }
}
#endif

audio_result ws63_native_deadline_cancel(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(deadline.have_owner && deadline.owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else {
        deadline.stats.active=0;
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        deadline.carries_source=0;
        source_deadline.stats.active=0;
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
        source_deadline.source_fired_due=0;
#endif
        r=deadline_stop_locked(&source_deadline);
#endif
        audio_result host=deadline_stop_locked(&deadline);
        if(r==AUDIO_OK)r=host;
    }
    osal_irq_restore(key);return r;
}
void ws63_native_deadline_get_stats(ws63_native_deadline_stats *out)
{
    if(out) { unsigned key=osal_irq_lock();*out=deadline.stats;osal_irq_restore(key); }
}
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
static int idle_pair_installed(uint32_t generation,uint64_t source_due,uint64_t host_due)
{
    if(!generation || !source_due || !deadline_healthy() ||
       !deadline.stats.active || !source_deadline.stats.active ||
       deadline.stats.generation!=generation || source_deadline.stats.generation!=generation ||
       !!deadline.stats.armed!=(host_due!=0) || (host_due && deadline.due!=host_due))return 0;
    if(source_due==host_due)return deadline.carries_source && !source_deadline.stats.armed;
    return !deadline.carries_source && source_deadline.stats.armed && source_deadline.due==source_due;
}

audio_result ws63_native_deadline_idle_pair(uint32_t generation,uint64_t source_due,
    uint64_t host_due,ws63_deadline_idle_pair *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_E_BUSY;
    if(!deadline.have_owner || deadline.owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(idle_pair_installed(generation,source_due,host_due)) {
        *out=(ws63_deadline_idle_pair){.source_due=source_due,.host_due=host_due,
            .generation=generation,.source_token=source_deadline.token,.host_token=deadline.token};
        r=AUDIO_OK;
    }
    osal_irq_restore(key);return r;
}

audio_result ws63_native_deadline_future(long owner,const ws63_deadline_idle_pair *lease,uint64_t now)
{
    if(!lease)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_E_BUSY;
    if(deadline.have_owner && deadline.owner==owner && now &&
       lease->source_token==source_deadline.token && lease->host_token==deadline.token &&
       lease->source_due>now && lease->source_due-now<=10000u &&
       (!lease->host_due || lease->host_due>now) &&
       idle_pair_installed(lease->generation,lease->source_due,lease->host_due))r=AUDIO_OK;
    osal_irq_restore(key);return r;
}
#else
audio_result ws63_native_deadline_future(long owner,uint32_t generation,uint32_t token,uint64_t due,uint64_t now)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();
    audio_result r=AUDIO_E_BUSY;
    if(deadline.have_owner && deadline.owner==owner && deadline.timer && !deadline.fault &&
       deadline.stats.active && deadline.stats.armed && generation && token && token!=UINT32_MAX &&
       deadline.stats.generation==generation && deadline.token==token && deadline.due==due &&
       now && now<due && due-now<=10000u)r=AUDIO_OK;
    osal_irq_restore(key);return r;
}
#endif
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
audio_result ws63_native_deadline_fire_read(ws63_deadline_fire *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!deadline.have_owner || deadline.owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(!deadline.timer)r=AUDIO_E_RESOURCE;
    if(r==AUDIO_OK)*out=(ws63_deadline_fire){.fire_due_us=deadline.fire_due_us,.fire_us=deadline.fire_us,
        .generation=deadline.stats.generation,.fire_generation=deadline.fire_generation,.fire_token=deadline.fire_token};
    osal_irq_restore(key);return r;
}
audio_result ws63_native_deadline_snapshot(ws63_deadline_snapshot *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!deadline.have_owner || deadline.owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(!deadline.timer)r=AUDIO_E_RESOURCE;
    if(r==AUDIO_OK)*out=(ws63_deadline_snapshot){.due_us=deadline.due,.armed_us=deadline.armed_us,
        .fire_due_us=deadline.fire_due_us,.fire_us=deadline.fire_us,
        .generation=deadline.stats.generation,.token=deadline.token,.active=deadline.stats.active,
        .armed=deadline.stats.armed,.fault=(uint32_t)!deadline_healthy(),.fire_generation=deadline.fire_generation,
        .fire_token=deadline.fire_token,.arm_origin=deadline.arm_origin,.fire_origin=deadline.fire_origin
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
        ,.notify_begin_us=deadline.notify_begin_us,.notify_return_us=deadline.notify_return_us,
        .fire_tid=deadline.fire_tid,.fire_priority=deadline.fire_priority,.fire_irq=deadline.fire_irq
#ifdef WS63_AUDIO_PCM_KERNEL_CONTEXT
        ,.kernel=deadline.kernel
#endif
#endif
    };
    osal_irq_restore(key);return r;
}
#endif

audio_result ws63_native_deadline_quiescent(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(deadline.have_owner && deadline.owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(!deadline_healthy() || deadline.token==UINT32_MAX
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        || source_deadline.token==UINT32_MAX
#endif
        )r=AUDIO_E_RESOURCE;
    else if(deadline.stats.active || deadline.stats.armed
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        || source_deadline.stats.active || source_deadline.stats.armed
#endif
        )r=AUDIO_E_BUSY;
    osal_irq_restore(key);return r;
}
