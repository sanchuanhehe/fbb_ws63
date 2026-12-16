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

#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
#include "ws63_native_work.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <limits.h>
/* The pinned linked kernel's two weak functions are empty. This isolated
 * build supplies their documented signatures; the build audit must prove
 * that OsIntHandle actually brackets its original handler with these calls.
 * No pre/post registration slot is changed. The task-switch slot is borrowed
 * only when empty; a foreign replacement is never overwritten on exit. */
typedef void (*cost_switch_hook)(uint32_t,uint32_t);
extern cost_switch_hook g_pfnUsrTskSwitchHook;
extern void LOS_TaskSwitchHookReg(cost_switch_hook);
#ifdef WS63_AUDIO_PCM_IRQ_QUEUE
extern uint8_t *g_gle_isr_queue_head;
extern uint8_t g_gle_isr_queue_idx,g_gle_isr_queue_max_deep,g_em_gle_int_queue_cnt;
extern uint16_t g_em_gle_int_queue_offset;
extern uint32_t g_em_size,g_gle_isr_process_tbl[];
extern void dts_osal_gle_isr(void);
#ifdef WS63_AUDIO_NATIVE_TEST
extern uint8_t ws63_irq_test_em[];
#define IRQ_EM_BASE ((uintptr_t)ws63_irq_test_em)
#else
#define IRQ_EM_BASE UINT32_C(0x49010000)
#endif
/* Pinned 017a gle_isr:8B EM entries,ready31,type30:25,25 dispatch slots.
 * Read only the SAME head slot before/after the outer handler. Its modulo
 * index does not prove a unique dequeue count or one callback's CPU time.
 * No pending/clock/control register,arbitrary pointer traversal or extra clock. */
static __attribute__((noinline)) void irq_queue_before(ws63_irq_queue *q)
{
    uintptr_t head=(uintptr_t)g_gle_isr_queue_head;
    uint32_t offset=g_em_gle_int_queue_offset,size=g_em_size;
    uint8_t capacity=g_gle_isr_queue_max_deep,index=g_gle_isr_queue_idx;
    *q=(ws63_irq_queue){.head=(uint32_t)head,.offset=offset,.em_bytes=size,
        .capacity=capacity,.before_index=index,.state=2};
    if(size>65536u || offset>size || (uint32_t)capacity*8u>size-offset ||
       head!=IRQ_EM_BASE+offset || (head&3u) || !capacity ||
       capacity!=g_em_gle_int_queue_cnt || index>=capacity)return;
    const volatile uint32_t *p=(const volatile uint32_t *)(head+(uintptr_t)index*8u);
    q->before0=p[0];q->before1=p[1];q->state=1;
    unsigned type=(q->before0>>25)&63u;
    if((q->before0&UINT32_C(0x80000000)) && type<25u)q->callback_before=g_gle_isr_process_tbl[type];
}
static __attribute__((noinline)) void irq_queue_after(ws63_irq_queue *q)
{
    if(q->state!=1)return;
    q->after_index=g_gle_isr_queue_idx;
    if(q->head!=(uint32_t)(uintptr_t)g_gle_isr_queue_head || q->offset!=g_em_gle_int_queue_offset ||
       q->em_bytes!=g_em_size || q->capacity!=g_gle_isr_queue_max_deep ||
       q->capacity!=g_em_gle_int_queue_cnt || q->after_index>=q->capacity) {q->state=3;return;}
    const volatile uint32_t *p=(const volatile uint32_t *)(IRQ_EM_BASE+q->offset+(uintptr_t)q->before_index*8u);
    q->after0=p[0];q->after1=p[1];
    unsigned type=(q->before0>>25)&63u;
    if((q->before0&UINT32_C(0x80000000)) && type<25u)q->callback_after=g_gle_isr_process_tbl[type];
}
#ifdef WS63_AUDIO_NATIVE_PERIOD_IRQ_CLOCK
#include "ws63_controller_clock.h"
/* With no nested dispatch, a strictly internal sample can only come from
 * this GLE handler's link-audited entry clock call. Copy after the original
 * end timestamp. An older or saturated stamp leaves the bracket unknown. */
static __attribute__((noinline)) void irq_entry_span(ws63_irq_entry_span *out,
    uint64_t begin,uint64_t end,int owned_gle)
{
    out->before_us=0;out->after_us=0;out->sequence=0;
    if(!owned_gle)return;
    ws63_gle_irq_clock sample;
    if(ws63_native_llcp_irq_clock_read(&sample)!=AUDIO_OK || sample.saturated ||
       !sample.sequence || sample.before_us<=begin || sample.after_us<sample.before_us ||
       sample.after_us>end)return;
    out->before_us=sample.before_us;out->after_us=sample.after_us;out->sequence=sample.sequence;
}
#endif
#endif
static struct {
    ws63_irq_cost cost;
    uint64_t outer_begin_us,previous_us,away_begin_us,task_since_us;
    uint32_t ids[4],handlers[4],depth,active;
    long owner;
#ifdef WS63_AUDIO_PCM_TX_REJECT_COST
    ws63_kernel_task away_task; /* same switch-in interval, no TaskCB borrow */
#endif
#ifdef WS63_AUDIO_PCM_IRQ_IOB_SPAN
    ws63_irq_iob_span outer_iob;
#endif
#ifdef WS63_AUDIO_PCM_IRQ_QUEUE
    ws63_irq_queue outer_queue;
#endif
} irq_window;
#ifdef WS63_AUDIO_PCM_IRQ_IOB_SPAN
static int observing_gle(void)
{
    return irq_window.active && irq_window.depth==1 && irq_window.ids[0]==47u &&
        irq_window.handlers[0]==(uint32_t)(uintptr_t)dts_osal_gle_isr;
}

/* The caller already holds the native START lock. Entries nested in other
 * interrupts and foreign parent generations cannot consume this record. */
int ws63_irq_iob_begin(uint32_t parent,uint16_t handle,uint16_t event)
{
    if(!observing_gle() || irq_window.cost.parent!=parent)return 0;
    ws63_irq_iob_span *s=&irq_window.outer_iob;
    if(s->calls<UINT8_MAX)++s->calls;
    if(s->calls!=1)return 0;
    s->handle=handle;s->event=event;s->begin_us=uapi_tcxo_get_us();
    return 1;
}

void ws63_irq_iob_delegate(void)
{
    unsigned key=osal_irq_lock();
    if(observing_gle())irq_window.outer_iob.delegate_us=uapi_tcxo_get_us();
    osal_irq_restore(key);
}

void ws63_irq_iob_end(int result)
{
    unsigned key=osal_irq_lock();
    if(observing_gle()) {
        irq_window.outer_iob.result=result;
        irq_window.outer_iob.end_us=uapi_tcxo_get_us();
    }
    osal_irq_restore(key);
}
#endif
#ifdef WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS
#include "ws63_audio_nmi.h"
/* Publish the live counters at most every 100 ms during normal RTC/TCXO
 * progress. AP1 brackets the published record, not the hot IRQ counters. */
static volatile struct {
    uint32_t sequence,enabled,completed,errors,total_us,gle_us,timer1_us,other_us,rtc;
} irq_runtime_progress;
_Static_assert(sizeof(irq_runtime_progress)==36,"fixed AP1 IRQ progress record");
static struct {
    uint64_t begin_us,last_publish_us;
    uint32_t depth,id,handler;
    uint32_t completed,errors,total_us,gle_us,timer1_us,other_us;
} irq_runtime;

#ifdef WS63_AUDIO_PCM_HOST_WALL
/* Task only, under the caller's existing lock. Never sample a partial IRQ. */
int ws63_irq_runtime_read_locked(uint32_t *total_us,ws63_irq_parts *parts)
{
    if(!irq_runtime_progress.enabled || irq_runtime.depth || irq_runtime.errors) {
        if(parts)*parts=(ws63_irq_parts){0};
        return 0;
    }
    *total_us=irq_runtime.total_us;
    if(parts) {
        parts->completed=irq_runtime.completed;
        parts->gle_us=irq_runtime.gle_us;
        parts->timer1_us=irq_runtime.timer1_us;
        parts->other_us=irq_runtime.other_us;
    }
    return 1;
}
#endif

void ws63_irq_runtime_enable(void)
{
    if(irq_runtime_progress.enabled || osal_in_interrupt())return;
    unsigned key=osal_irq_lock();
    irq_runtime_progress.enabled=1;
    osal_irq_restore(key);
}

static void runtime_irq_enter(uint32_t id,uint32_t handler,uint64_t now)
{
    if(!irq_runtime_progress.enabled)return;
    if(irq_runtime.depth++==0){
        irq_runtime.begin_us=now;irq_runtime.id=id;irq_runtime.handler=handler;
    }
}

static void runtime_irq_publish(uint64_t now)
{
    uint64_t previous=irq_runtime.last_publish_us;
    if(!now || (previous && now>=previous && now-previous<100000u))return;
    irq_runtime.last_publish_us=now;
    uint32_t rtc=ws63_audio_nmi_rtc_now();
    ++irq_runtime_progress.sequence;
    irq_runtime_progress.completed=irq_runtime.completed;
    irq_runtime_progress.errors=irq_runtime.errors;
    irq_runtime_progress.total_us=irq_runtime.total_us;
    irq_runtime_progress.gle_us=irq_runtime.gle_us;
    irq_runtime_progress.timer1_us=irq_runtime.timer1_us;
    irq_runtime_progress.other_us=irq_runtime.other_us;
    irq_runtime_progress.rtc=rtc;
    ++irq_runtime_progress.sequence;
}

static void runtime_irq_exit(uint32_t id,uint32_t handler,uint64_t now)
{
    if(!irq_runtime_progress.enabled)return;
    unsigned had_entry=irq_runtime.depth!=0;
    if(had_entry && --irq_runtime.depth)return;

    uint64_t begin=irq_runtime.begin_us;
    if(!had_entry || !begin || now<begin || now-begin>UINT32_MAX ||
       irq_runtime.id!=id || irq_runtime.handler!=handler) {
        ++irq_runtime.errors;
    } else {
        uint32_t span=(uint32_t)(now-begin);
        irq_runtime.total_us+=span;
        if(id==47u)irq_runtime.gle_us+=span;
        else if(id==27u)irq_runtime.timer1_us+=span;
        else irq_runtime.other_us+=span;
        ++irq_runtime.completed;
    }
    runtime_irq_publish(now);
}
#endif
static void irq_count(uint32_t *value)
{ if(*value==UINT32_MAX)irq_window.cost.overflow=1;else ++*value; }
static void irq_cost_switched(uint32_t old_id,uint32_t new_id)
{
    unsigned key=osal_irq_lock();
    if(irq_window.active) {
        ws63_irq_cost *c=&irq_window.cost;uint64_t now=uapi_tcxo_get_us();
        irq_count(&c->switches);
        if(!now || now<irq_window.previous_us || old_id==new_id || old_id>=128u || new_id>=128u || irq_window.depth)
            irq_count(&c->errors);
        irq_window.previous_us=now;
        if(old_id==(uint32_t)irq_window.owner) {
            if(irq_window.away_begin_us)irq_count(&c->errors);
            irq_window.away_begin_us=now;irq_window.task_since_us=now;
        } else {
            uint64_t since=irq_window.task_since_us;
            if(!irq_window.away_begin_us || !since || now<since)irq_count(&c->errors);
            else if(now-since>c->task_end_us-c->task_begin_us) {
                c->maximum_task=old_id;c->task_begin_us=since;c->task_end_us=now;
#ifdef WS63_AUDIO_PCM_TX_REJECT_COST
                c->task_entry=irq_window.away_task.entry;c->task_state=irq_window.away_task.state;
                c->task_priority=irq_window.away_task.priority;c->task_valid=irq_window.away_task.valid;
#endif
            }
            irq_window.task_since_us=now;
        }
        if(new_id==(uint32_t)irq_window.owner) {
            uint64_t since=irq_window.away_begin_us;
            if(!since || now<since || now-since>UINT64_MAX-c->away_us)irq_count(&c->errors);
            else c->away_us+=now-since;
            irq_window.away_begin_us=irq_window.task_since_us=0;
        }
#ifdef WS63_AUDIO_PCM_TX_REJECT_COST
        irq_window.away_task=(ws63_kernel_task){0};
        if(new_id!=(uint32_t)irq_window.owner)(void)ws63_kernel_task_read(new_id,&irq_window.away_task);
#endif
    }
    osal_irq_restore(key);
}
void OsIntConsumeTimeEnter(uint32_t id,uint32_t handler)
{
    unsigned key=osal_irq_lock();
    unsigned sample=irq_window.active;
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
    sample|=id==27u;
#endif
#ifdef WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS
    sample|=irq_runtime_progress.enabled && !irq_runtime.depth;
#endif
    uint64_t entry_us=sample?uapi_tcxo_get_us():0;
#ifdef WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS
    runtime_irq_enter(id,handler,entry_us);
#endif
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
    if(id==27u)ws63_native_work_source_irq_enter(id,handler,entry_us);
#endif
    if(irq_window.active) {
        ws63_irq_cost *c=&irq_window.cost;uint64_t now=entry_us;
        irq_count(&c->calls);
        if(!now || now<c->begin_us || now<irq_window.previous_us)irq_count(&c->errors);
        irq_window.previous_us=now;
        if(!irq_window.depth) {
            irq_window.outer_begin_us=now;
#ifdef WS63_AUDIO_PCM_IRQ_QUEUE
            irq_window.outer_queue=(ws63_irq_queue){0};
            if(id==47u && handler==(uint32_t)(uintptr_t)dts_osal_gle_isr)
                irq_queue_before(&irq_window.outer_queue);
#endif
#ifdef WS63_AUDIO_PCM_IRQ_IOB_SPAN
            irq_window.outer_iob=(ws63_irq_iob_span){0};
#endif
        }
        else irq_count(&c->nested);
        if(irq_window.depth<4u) {
            irq_window.ids[irq_window.depth]=id;irq_window.handlers[irq_window.depth]=handler;
        } else c->overflow=1;
        if(irq_window.depth==UINT32_MAX)c->overflow=1;else ++irq_window.depth;
        if(irq_window.depth>c->maximum_depth)c->maximum_depth=irq_window.depth;
    }
    osal_irq_restore(key);
}
void OsIntConsumeTimeExit(uint32_t id,uint32_t handler)
{
    unsigned key=osal_irq_lock();
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
    if(id==27u)ws63_native_work_source_irq_exit(id,handler);
#endif
    unsigned sample=irq_window.active;
#ifdef WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS
    sample|=irq_runtime_progress.enabled && irq_runtime.depth==1;
#endif
    uint64_t now=sample?uapi_tcxo_get_us():0;
#ifdef WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS
    runtime_irq_exit(id,handler,now);
#endif
    if(irq_window.active) {
        ws63_irq_cost *c=&irq_window.cost;
        irq_count(&c->completed);
        if(!now || now<irq_window.previous_us)irq_count(&c->errors);
        irq_window.previous_us=now;
        if(!irq_window.depth)irq_count(&c->errors);
        else {
            --irq_window.depth;
            if(irq_window.depth<4u && (irq_window.ids[irq_window.depth]!=id ||
               irq_window.handlers[irq_window.depth]!=handler))irq_count(&c->errors);
            if(!irq_window.depth) {
                uint64_t begin=irq_window.outer_begin_us;
                if(!begin || now<begin || now-begin>UINT64_MAX-c->total_us)irq_count(&c->errors);
                else {
                    uint64_t span=now-begin;c->total_us+=span;
                    if(span>c->maximum_end_us-c->maximum_begin_us) {
                        c->maximum_begin_us=begin;c->maximum_end_us=now;
                        c->maximum_irq=id;c->maximum_handler=handler;
#ifdef WS63_AUDIO_PCM_IRQ_QUEUE
                        /* End timestamp is the ORIGINAL hook read above.
                         * This post-handler peek/copy is outside that bracket,
                         * but remains inside full source-job wall time. */
                        irq_queue_after(&irq_window.outer_queue);
                        c->maximum_queue=irq_window.outer_queue;
#ifdef WS63_AUDIO_PCM_IRQ_IOB_SPAN
                        c->maximum_iob_span=irq_window.outer_iob;
#endif
#ifdef WS63_AUDIO_NATIVE_PERIOD_IRQ_CLOCK
                        irq_entry_span(&c->maximum_entry_span,begin,now,
                            id==47u && handler==(uint32_t)(uintptr_t)dts_osal_gle_isr && !c->nested);
#endif
#endif
                    }
                }
            }
        }
    }
    osal_irq_restore(key);
}
audio_result ws63_irq_cost_begin(uint32_t parent,uint32_t generation,uint32_t ticket)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!parent || !generation || !ticket)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(irq_window.active || g_pfnUsrTskSwitchHook)r=AUDIO_E_BUSY;
    else {
        irq_window.cost=(ws63_irq_cost){.parent=parent,.generation=generation,.ticket=ticket,
            .begin_us=uapi_tcxo_get_us()};
        irq_window.depth=0;irq_window.outer_begin_us=0;irq_window.previous_us=irq_window.cost.begin_us;irq_window.owner=osal_get_current_tid();
        irq_window.away_begin_us=irq_window.task_since_us=0;
#ifdef WS63_AUDIO_PCM_TX_REJECT_COST
        irq_window.away_task=(ws63_kernel_task){0};
#endif
        if(!irq_window.cost.begin_us)r=AUDIO_E_DATA;
        else {
            LOS_TaskSwitchHookReg(irq_cost_switched);
            if(g_pfnUsrTskSwitchHook!=irq_cost_switched)r=AUDIO_E_RESOURCE;
            else irq_window.active=1;
        }
    }
    osal_irq_restore(key);return r;
}
static audio_result finish_cost(uint32_t parent,uint32_t generation,uint32_t ticket,
    ws63_irq_cost *out,uint64_t *finished,int split)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;ws63_irq_cost *c=&irq_window.cost;
    if(!irq_window.active)r=AUDIO_E_STATE;
    else if(irq_window.owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(c->parent!=parent || c->generation!=generation || c->ticket!=ticket)r=AUDIO_E_STALE;
    else if(split && (g_pfnUsrTskSwitchHook!=irq_cost_switched || irq_window.depth || irq_window.away_begin_us))
        r=AUDIO_E_STATE;
    else {
        uint64_t at=uapi_tcxo_get_us();
        if(split && (!at || at<c->begin_us || at<irq_window.previous_us)) {
            osal_irq_restore(key);return AUDIO_E_DATA;
        }
        c->end_us=at;
        if(!split) {
            irq_window.active=0;
            if(g_pfnUsrTskSwitchHook==irq_cost_switched)LOS_TaskSwitchHookReg(NULL);
            else irq_count(&c->errors); /* preserve the foreign owner */
        }
        if(irq_window.depth || irq_window.away_begin_us || c->away_us>c->end_us-c->begin_us || c->end_us<c->begin_us || c->end_us<irq_window.previous_us || c->total_us>c->end_us-c->begin_us ||
           c->calls!=c->completed)irq_count(&c->errors);
        c->valid=(uint32_t)(!c->errors && !c->overflow);
        if(out)*out=*c;
        if(finished)*finished=c->end_us;
        if(split) {
            *c=(ws63_irq_cost){.parent=parent,.generation=generation,.ticket=ticket,.begin_us=at};
            irq_window.previous_us=at;
        }
    }
    osal_irq_restore(key);return r;
}
audio_result ws63_irq_cost_end(uint32_t parent,uint32_t generation,uint32_t ticket,
    ws63_irq_cost *out,uint64_t *finished)
{ return finish_cost(parent,generation,ticket,out,finished,0); }

audio_result ws63_irq_cost_split(uint32_t parent,uint32_t generation,uint32_t ticket,ws63_irq_cost *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    return finish_cost(parent,generation,ticket,out,NULL,1);
}
#endif
