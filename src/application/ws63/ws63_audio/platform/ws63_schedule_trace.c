#include "ws63_schedule_trace.h"
#ifdef WS63_AUDIO_PCM_SCHEDULE_TRACE
#ifndef WS63_AUDIO_PCM_KERNEL_CONTEXT
#error "Schedule trace requires the checked kernel context ABI"
#endif
#include "soc_osal.h"
#include "tcxo.h"
#include <limits.h>
typedef void (*switch_hook)(uint32_t,uint32_t);
extern switch_hook g_pfnUsrTskSwitchHook;
extern void LOS_TaskSwitchHookReg(switch_hook);
static struct {
    ws63_schedule_stats stats;
    ws63_schedule_event ring[WS63_SCHEDULE_EVENTS];
    ws63_schedule_frozen frozen[WS63_SCHEDULE_FAILURES];
    ws63_kernel_task old_task,new_task; /* hook-only scratch under IRQ exclusion */
    uint64_t previous_us;
    uint32_t head,count,busy;
} trace;
_Static_assert(sizeof(ws63_schedule_event)==32,"RV32/host event layout must agree");
static void increment(uint32_t *n)
{ if(*n==UINT32_MAX)trace.stats.saturated=1;else ++*n; }
static __attribute__((noinline)) void ws63_schedule_switched(uint32_t old_id,uint32_t new_id)
{
    unsigned key=osal_irq_lock();
    if(!trace.stats.active){osal_irq_restore(key);return;}
    increment(&trace.stats.calls);
    if(trace.busy){increment(&trace.stats.reentered);osal_irq_restore(key);return;}
    trace.busy=1;uint64_t now=uapi_tcxo_get_us();
    if(!now || now<trace.previous_us) {increment(&trace.stats.clock_errors);goto done;}
    if(trace.stats.seen==UINT32_MAX){trace.stats.saturated=1;trace.stats.active=0;goto done;}
    {
    int old_valid=ws63_kernel_task_read(old_id,&trace.old_task);
    int new_valid=ws63_kernel_task_read(new_id,&trace.new_task);
    if(old_id>=128u || new_id>=128u || old_id==new_id || !new_valid)increment(&trace.stats.invalid);
    ws63_schedule_event *event=&trace.ring[trace.head];
    *event=(ws63_schedule_event){.observed_us=now,.sequence=++trace.stats.seen,
        .old_entry=trace.old_task.entry,.new_entry=trace.new_task.entry,
        .old_tid=old_id,.new_tid=new_id,
        .old_priority=(uint8_t)(old_valid?trace.old_task.priority:255u),
        .new_priority=(uint8_t)(new_valid?trace.new_task.priority:255u),
        .flags=(uint8_t)((old_valid?1u:0u)|(new_valid?2u:0u))};
    trace.head=(trace.head+1u)%WS63_SCHEDULE_EVENTS;
    if(trace.count<WS63_SCHEDULE_EVENTS)++trace.count;
    trace.previous_us=now;
    {
        uint64_t end=uapi_tcxo_get_us();
        if(end<now)increment(&trace.stats.clock_errors);
        else if(end-now>trace.stats.maximum_hook_us)trace.stats.maximum_hook_us=end-now;
    }
    }
done:
    trace.busy=0;osal_irq_restore(key);
}
audio_result ws63_schedule_trace_begin(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(trace.stats.installed)r=g_pfnUsrTskSwitchHook==ws63_schedule_switched?AUDIO_OK:AUDIO_E_STALE;
    else if(g_pfnUsrTskSwitchHook)r=AUDIO_E_BUSY;
    else if(trace.stats.saturated)r=AUDIO_E_RESOURCE;
    else {
        trace.head=trace.count=0;trace.previous_us=0;
        LOS_TaskSwitchHookReg(ws63_schedule_switched);
        if(g_pfnUsrTskSwitchHook!=ws63_schedule_switched)r=AUDIO_E_RESOURCE;
        else {trace.stats.installed=trace.stats.active=1;increment(&trace.stats.installations);}
    }
    trace.stats.begin_result=r;osal_irq_restore(key);return r;
}
audio_result ws63_schedule_trace_end(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;trace.stats.active=0;
    if(trace.stats.installed) {
        if(g_pfnUsrTskSwitchHook!=ws63_schedule_switched){increment(&trace.stats.lost);r=AUDIO_E_STALE;}
        else {LOS_TaskSwitchHookReg(NULL);increment(&trace.stats.removals);}
        trace.stats.installed=0;
    }
    trace.stats.end_result=r;osal_irq_restore(key);return r;
}
audio_result ws63_schedule_trace_freeze(uint32_t parent,uint32_t generation,uint32_t epoch,
    uint32_t ordinal,uint64_t due,uint64_t observed,uint32_t *handle)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!parent || !generation || !epoch || !due || observed<due || !handle)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!trace.stats.installed || !trace.stats.active || g_pfnUsrTskSwitchHook!=ws63_schedule_switched)r=AUDIO_E_STATE;
    else if(trace.stats.snapshots>=WS63_SCHEDULE_FAILURES){increment(&trace.stats.omitted);r=AUDIO_E_RESOURCE;}
    else {
        ws63_schedule_frozen *f=&trace.frozen[trace.stats.snapshots];
        uint64_t begin=uapi_tcxo_get_us();
        if(!begin || begin<observed)r=AUDIO_E_DATA;
        else {
            f->parent=parent;f->generation=generation;f->epoch=epoch;f->ordinal=ordinal;
            f->due_us=due;f->observed_us=observed;f->capture_begin_us=begin;
            f->seen=trace.stats.seen;f->installation=trace.stats.installations;
            f->count=(uint8_t)trace.count;f->active=(uint8_t)trace.stats.active;
            for(unsigned i=0;i<trace.count;i++)
                f->events[i]=trace.ring[(trace.head+WS63_SCHEDULE_EVENTS-trace.count+i)%WS63_SCHEDULE_EVENTS];
            f->capture_end_us=uapi_tcxo_get_us();
            if(f->capture_end_us<begin)r=AUDIO_E_DATA;
            else {
                uint64_t span=f->capture_end_us-begin;
                if(span>trace.stats.maximum_capture_us)trace.stats.maximum_capture_us=span;
                *handle=++trace.stats.snapshots;
            }
        }
    }
    osal_irq_restore(key);return r;
}
const ws63_schedule_frozen *ws63_schedule_trace_frozen(uint32_t handle)
{
    if(osal_in_interrupt())return NULL;
    unsigned key=osal_irq_lock();
    const ws63_schedule_frozen *f=handle && handle<=trace.stats.snapshots?&trace.frozen[handle-1u]:NULL;
    osal_irq_restore(key);return f;
}
audio_result ws63_schedule_trace_stats(ws63_schedule_stats *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();*out=trace.stats;osal_irq_restore(key);return AUDIO_OK;
}
#endif
