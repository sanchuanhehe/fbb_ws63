#include "ws63_native_deadline.h"
#include "ws63_native_work.h"
#include "soc_osal.h"
#include "timer.h"
#include "tcxo.h"
#include <limits.h>
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
#include "los_task.h"
#endif
static struct {
    timer_handle_t timer;
    uint64_t due;
    uint32_t token,maximum_us;
    long owner;
    unsigned have_owner,fault;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    uint64_t source_hint_due;
    unsigned armed_overdue;
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    uint64_t armed_us,fire_due_us,fire_us;
    uint32_t fire_generation,fire_token;
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    uint64_t notify_begin_us,notify_return_us;
    uint32_t fire_tid,fire_priority,fire_irq;
#ifdef WS63_AUDIO_PCM_KERNEL_CONTEXT
    ws63_kernel_context kernel;
#endif
#endif
#endif
    ws63_native_deadline_stats stats;
} deadline;
static void expired(uintptr_t token)
{
    unsigned key=osal_irq_lock();
    if(!deadline.stats.active || !deadline.stats.armed || token!=deadline.token || deadline.fault) {
        ++deadline.stats.stale;osal_irq_restore(key);return;
    }
    deadline.stats.armed=0;++deadline.stats.fired;
    uint64_t now=uapi_tcxo_get_us();
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    deadline.fire_due_us=deadline.due;deadline.fire_us=now;
    deadline.fire_generation=deadline.stats.generation;deadline.fire_token=deadline.token;
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    /* Direct kernel getters have no error logging/allocation path. The task
     * is the interrupted task, not proof of which nested IRQ blocked relay. */
    deadline.fire_tid=LOS_CurTaskIDGet();deadline.fire_priority=LOS_TaskPriGet(deadline.fire_tid);
    deadline.fire_irq=(uint32_t)!!osal_in_interrupt();
#ifdef WS63_AUDIO_PCM_KERNEL_CONTEXT
    uint64_t context_begin=uapi_tcxo_get_us();
    ws63_kernel_context_read(deadline.fire_tid,deadline.fire_priority,&deadline.kernel);
    deadline.kernel.begin_us=context_begin;deadline.kernel.end_us=uapi_tcxo_get_us();
#endif
#endif
#endif
    if(now<deadline.due)++deadline.stats.early;
    else if(now-deadline.due>deadline.stats.late_max_us)deadline.stats.late_max_us=now-deadline.due;
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    ws63_native_work_observe_deadline(deadline.stats.generation,deadline.token,deadline.due,now);
#endif
    /* No timer re-arm, Host enqueue, user callback, logging or allocation. */
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    deadline.notify_begin_us=uapi_tcxo_get_us();
#endif
    ws63_native_work_notify_deadline();
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    deadline.notify_return_us=uapi_tcxo_get_us();
#endif
    osal_irq_restore(key);
}
audio_result ws63_native_deadline_init(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();
    if(deadline.timer) { osal_irq_restore(key);return AUDIO_OK; }
    uint32_t max=uapi_timer_get_max_us();
    if(max<10000 || uapi_timer_create(TIMER_INDEX_1,&deadline.timer)!=ERRCODE_SUCC || !deadline.timer) {
        ++deadline.stats.errors;osal_irq_restore(key);return AUDIO_E_RESOURCE;
    }
    deadline.maximum_us=max;deadline.stats.allocated=1;
    osal_irq_restore(key);return AUDIO_OK;
}
audio_result ws63_native_deadline_begin(uint32_t generation)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(deadline.have_owner && deadline.owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(!deadline.timer || deadline.fault)r=AUDIO_E_RESOURCE;
    else if(deadline.stats.active || deadline.stats.armed)r=AUDIO_E_BUSY;
    else {
        deadline.owner=osal_get_current_tid();deadline.have_owner=1;
        deadline.stats.generation=generation;deadline.stats.active=1;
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
    else if(!deadline.timer || deadline.fault)r=AUDIO_E_RESOURCE;
    else if(deadline.stats.active)r=deadline.stats.generation==generation?AUDIO_OK:AUDIO_E_STALE;
    else if(deadline.stats.armed)r=AUDIO_E_STATE;
    osal_irq_restore(key);
    return r==AUDIO_E_BUSY?ws63_native_deadline_begin(generation):r;
}
static inline __attribute__((always_inline)) audio_result deadline_at(uint32_t generation,uint64_t due,int source)
{
#ifndef WS63_AUDIO_PCM_SOURCE_OWNER
    (void)source;
#endif
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!deadline.have_owner || deadline.owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(!deadline.stats.active || deadline.fault)r=AUDIO_E_STATE;
    else if(generation!=deadline.stats.generation)r=AUDIO_E_STALE;
    else if(deadline.stats.armed && deadline.due==due) { /* unrelated wakes do not postpone the deadline */ }
    else if(deadline.token==UINT32_MAX) { deadline.fault=1;++deadline.stats.errors;r=AUDIO_E_RESOURCE; }
    else {
        uint64_t now=uapi_tcxo_get_us();uint64_t wait=due>now?due-now:0;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
        uint64_t sampled=now;
#endif
        /* Bound early-fire correction and overdue scheduling; never spin/arm0.
         * Always recompute from the absolute source deadline, not last firing. */
        if(wait<50)wait=50;
        if(wait>deadline.maximum_us)r=AUDIO_E_ARGUMENT;
        else {
            /* ROM start updates elapsed time of existing running timers. Stop
             * our old arm before replacing it so that update cannot subtract
             * old elapsed time from the newly installed relative duration. */
            if(deadline.stats.armed && uapi_timer_stop(deadline.timer)!=ERRCODE_SUCC) {
                deadline.stats.active=0;deadline.fault=1;++deadline.stats.errors;
                osal_irq_restore(key);return AUDIO_E_RESOURCE;
            }
            if(deadline.stats.armed) {
                ++deadline.stats.cancelled;deadline.stats.armed=0;
                /* wait was checked before changing a live arm. Stopping it
                 * takes time too: retain the absolute target, not that stale
                 * relative duration. Do not restart an unrelated same-due wake. */
                uint64_t stopped=uapi_tcxo_get_us();
                if(!stopped || stopped<now) {
                    deadline.stats.active=0;deadline.fault=1;++deadline.stats.errors;
                    osal_irq_restore(key);return AUDIO_E_DATA;
                }
                wait=due>stopped?due-stopped:0;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
                sampled=stopped;
#endif
                if(wait<50)wait=50;
            }
            ++deadline.token;deadline.due=due;deadline.stats.armed=1;
#ifdef WS63_AUDIO_PCM_R1_FAILURES
            deadline.armed_us=now;
#endif
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
            uint64_t arm_begin=uapi_tcxo_get_us();
#endif
            if(uapi_timer_start(deadline.timer,(uint32_t)wait,expired,deadline.token)!=ERRCODE_SUCC) {
                deadline.stats.active=0;deadline.fault=1;++deadline.stats.errors;r=AUDIO_E_RESOURCE;
                /* Could retain native state: cancel must confirm stop, no free. */
            } else {
                ++deadline.stats.arms;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
                deadline.armed_overdue=sampled && sampled>=due;
#endif
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
                /* Same successful token and relative wait, before restoring
                 * IRQs. The two reads observe software API boundaries, not
                 * timer hardware installation or a physical IRQ assertion.
                 * Do not recompute/retarget the original schedule here. */
                ws63_native_work_observe_arm(generation,deadline.token,due,arm_begin,
                    uapi_tcxo_get_us(),(uint32_t)wait);
#endif
            }
        }
    }
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    /* Reuse the successful arm's original (or post-stop) clock under the
     * same exclusion. A source target is monotone within its lease. Its
     * timer remains the fallback if the software wake is already pending. */
    if(source && r==AUDIO_OK && deadline.armed_overdue && due>deadline.source_hint_due) {
        deadline.source_hint_due=due;
        ws63_native_work_request_source_due();
    }
#endif
    osal_irq_restore(key);return r;
}
audio_result ws63_native_deadline_at(uint32_t generation,uint64_t due)
{ return deadline_at(generation,due,0); }
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
audio_result ws63_native_deadline_at_source(uint32_t generation,uint64_t due)
{ return deadline_at(generation,due,1); }
#endif
audio_result ws63_native_deadline_cancel(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(deadline.have_owner && deadline.owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else {
        deadline.stats.active=0;
        if(deadline.stats.armed) {
            if(uapi_timer_stop(deadline.timer)!=ERRCODE_SUCC) {
                deadline.fault=1;++deadline.stats.errors;r=AUDIO_E_RESOURCE;
            } else { deadline.stats.armed=0;++deadline.stats.cancelled; }
        }
    }
    osal_irq_restore(key);return r;
}
void ws63_native_deadline_get_stats(ws63_native_deadline_stats *out)
{
    if(out) { unsigned key=osal_irq_lock();*out=deadline.stats;osal_irq_restore(key); }
}
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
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
        .armed=deadline.stats.armed,.fault=deadline.fault,.fire_generation=deadline.fire_generation,
        .fire_token=deadline.fire_token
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
    else if(!deadline.timer || deadline.fault || deadline.token==UINT32_MAX)r=AUDIO_E_RESOURCE;
    else if(deadline.stats.active || deadline.stats.armed)r=AUDIO_E_BUSY;
    osal_irq_restore(key);return r;
}
