#ifndef WS63_SCHEDULE_TRACE_H
#define WS63_SCHEDULE_TRACE_H
#include "ws63_audio.h"
#include "ws63_kernel_context.h"
#if defined(WS63_AUDIO_PCM_TX_REJECT_COST) && !defined(WS63_AUDIO_PCM_TX_IRQ_COST)
#error Rejected TX cost requires the same selected IRQ collector
#endif
#if defined(WS63_AUDIO_PCM_IRQ_QUEUE) && !defined(WS63_AUDIO_PCM_TX_REJECT_COST)
#error IRQ queue observation requires the existing accepted/rejected collector
#endif
#if defined(WS63_AUDIO_PCM_IRQ_IOB_SPAN) && !defined(WS63_AUDIO_PCM_IRQ_QUEUE)
#error IRQ IOB span requires the existing observed outer IRQ
#endif
#define WS63_SCHEDULE_EVENTS 16u
#define WS63_SCHEDULE_FAILURES 4u
typedef struct {
    uint64_t observed_us;
    uint32_t sequence,old_entry,new_entry;
    uint32_t old_tid,new_tid;
    uint8_t old_priority,new_priority,flags,reserved;
} ws63_schedule_event;
typedef struct {
    uint64_t due_us,observed_us,capture_begin_us,capture_end_us;
    uint32_t parent,generation,epoch,ordinal,seen,installation;
    uint8_t count,active,reserved[2];
    ws63_schedule_event events[WS63_SCHEDULE_EVENTS];
} ws63_schedule_frozen;
typedef struct {
    uint64_t maximum_hook_us,maximum_capture_us;
    uint32_t installed,active,calls,seen,invalid,clock_errors,reentered,saturated;
    uint32_t installations,removals,lost,snapshots,omitted;
    audio_result begin_result,end_result;
} ws63_schedule_stats;
/* Isolated diagnostic, one existing kernel hook slot. Never replace a nonnull
 * hook. No task priority, queue, timer or application callback changes. Ring is
 * module-owned under IRQ exclusion; first4 frozen failures have permanent
 * lifetime, unique handles, and explicit parent/stream/epoch ownership. */
audio_result ws63_schedule_trace_begin(void);
audio_result ws63_schedule_trace_end(void);
audio_result ws63_schedule_trace_freeze(uint32_t parent,uint32_t generation,uint32_t epoch,
    uint32_t ordinal,uint64_t due,uint64_t observed,uint32_t *handle);
/* Task-only immutable borrow, no copying of the ring to a task stack. */
const ws63_schedule_frozen *ws63_schedule_trace_frozen(uint32_t handle);
audio_result ws63_schedule_trace_stats(ws63_schedule_stats *);

/* Isolated accepted-TX observation. A single synchronous owning-task window;
 * no payload/Controller reference or event queue. A task hook is borrowed only
 * from an empty slot and removed only while still owned.
 * IRQ time covers only the actual InterruptHandle pre/post hook bracket.
 * Nested time is counted once in total_us; the maximum identifies its outer
 * IRQ, not necessarily the nested handler responsible for that residence. */
#ifdef WS63_AUDIO_PCM_IRQ_QUEUE
typedef struct {
    uint32_t head,offset,em_bytes,before0,before1,after0,after1,callback_before,callback_after;
    uint8_t capacity,before_index,after_index,state;
} ws63_irq_queue;
_Static_assert(sizeof(ws63_irq_queue)==40,"IRQ queue observation fixed layout");
#ifdef WS63_AUDIO_NATIVE_PERIOD_IRQ_CLOCK
typedef struct {
    uint64_t before_us,after_us;
    uint32_t sequence;
} ws63_irq_entry_span;
#endif
#ifdef WS63_AUDIO_PCM_IRQ_IOB_SPAN
typedef struct {
    uint64_t begin_us,delegate_us,end_us;
    uint16_t handle,event;
    uint8_t calls;
    int result;
} ws63_irq_iob_span;

/* The existing observed outer IRQ owns at most one complete START span. */
int ws63_irq_iob_begin(uint32_t parent,uint16_t handle,uint16_t event);
void ws63_irq_iob_delegate(void);
void ws63_irq_iob_end(int result);
#endif
#endif
typedef struct {
    uint64_t begin_us,end_us,total_us,maximum_begin_us,maximum_end_us;
    uint64_t away_us,task_begin_us,task_end_us;
    uint32_t parent,generation,ticket,calls,completed,nested,maximum_depth;
    uint32_t maximum_irq,maximum_handler,errors,overflow,valid;
    uint32_t switches,maximum_task;
#ifdef WS63_AUDIO_PCM_TX_REJECT_COST
    uint32_t task_entry,task_state,task_priority,task_valid;
#endif
#ifdef WS63_AUDIO_PCM_IRQ_QUEUE
    ws63_irq_queue maximum_queue;
#ifdef WS63_AUDIO_NATIVE_PERIOD_IRQ_CLOCK
    ws63_irq_entry_span maximum_entry_span;
#endif
#ifdef WS63_AUDIO_PCM_IRQ_IOB_SPAN
    ws63_irq_iob_span maximum_iob_span;
#endif
#endif
} ws63_irq_cost;
audio_result ws63_irq_cost_begin(uint32_t parent,uint32_t generation,uint32_t ticket);
audio_result ws63_irq_cost_end(uint32_t parent,uint32_t generation,uint32_t ticket,
    ws63_irq_cost *,uint64_t *finished_us);
/* Same task and ticket. Save the first window and begin the second at the
 * exact same instant, retaining hook ownership. Errors leave it active. */
audio_result ws63_irq_cost_split(uint32_t parent,uint32_t generation,uint32_t ticket,ws63_irq_cost *);
#ifdef WS63_AUDIO_PCM_HOST_WALL
/* The snapshot layout is shared by all readers. Only the producers build
 * the runtime counter hooks. Nested spans belong to their outer IRQ. */
typedef struct {
    uint32_t completed,gle_us,timer1_us,other_us;
} ws63_irq_parts;
#endif
#ifdef WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS
/* Enable the cumulative handler clock after the real Host task starts. */
void ws63_irq_runtime_enable(void);
#ifdef WS63_AUDIO_PCM_HOST_WALL
int ws63_irq_runtime_read_locked(uint32_t *total_us,ws63_irq_parts *parts);
#endif
#endif
#endif
