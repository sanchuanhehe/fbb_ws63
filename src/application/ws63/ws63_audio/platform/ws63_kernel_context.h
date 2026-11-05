#ifndef WS63_KERNEL_CONTEXT_H
#define WS63_KERNEL_CONTEXT_H
#include <stdint.h>
/* Diagnostic ABI v1, checked against the linked WS63 kernel before flashing.
 * A head CB is an observation near a callback, not a callback-duration proof.
 * No callback argument, payload or task-name pointer is dereferenced. */
typedef struct {
    uint32_t flags,tid,priority,entry,task_state;
    uint32_t head,tail,free_nodes,cb,handler,interval,expiry,in_process,timer_id;
    uint64_t begin_us,end_us;
} ws63_kernel_context;
enum { WS63_KERNEL_TASK=1u,WS63_KERNEL_SWT=2u,WS63_KERNEL_RING=4u,
       WS63_KERNEL_CB=8u,WS63_KERNEL_HANDLER_SEEN=16u };
typedef struct { uint32_t entry,state;uint16_t priority;uint8_t valid,reserved; } ws63_kernel_task;
/* Caller holds IRQ exclusion. Bounded identity read for a scheduler-hook ID;
 * no current-task assumption. Clears output on failure. Never reads a name,
 * stack or callback argument. Validity is an identity, not execution time. */
int ws63_kernel_task_read(uint32_t tid,ws63_kernel_task *);
/* Caller is the actual timer IRQ under its existing IRQ lock. Constant loads,
 * checks and one fixed output; no queue traversal, allocation, clock or calls
 * to kernel/application callbacks. Source validates RAM bounds and pool index;
 * executable handler validation/symbolization belongs to the exact ELF reader. */
void ws63_kernel_context_read(uint32_t tid,uint32_t priority,ws63_kernel_context *);
#endif
