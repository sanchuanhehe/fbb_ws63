#include "ws63_kernel_context.h"
#if defined(WS63_AUDIO_PCM_KERNEL_CONTEXT) || defined(WS63_AUDIO_PCM_TX_REJECT_COST)
#include "soc_osal.h"
#include <stddef.h>
extern uint8_t *g_osTaskCBArray,*g_newTask,*g_osSwtmrCBArray;
extern uint32_t g_taskMaxNum;
extern uint8_t g_percpu[];
extern void OsSwtmrTask(void);
/* These are the ACTUAL linked kernel offsets, not sizeof(LosTaskCB) from a
 * potentially mismatched header configuration. build audit is mandatory. */
static int ram(uintptr_t address,size_t size)
{ return address>=0xa00000u && address<=0xb00000u && size<=0xb00000u-address; }
static uint32_t word(const uint8_t *p)
{ return *(const volatile uint32_t *)(const void *)p; }
static uint16_t half(const uint8_t *p)
{ return *(const volatile uint16_t *)(const void *)p; }
int ws63_kernel_task_read(uint32_t tid,ws63_kernel_task *out)
{
    if(!out)return 0;
    *out=(ws63_kernel_task){0};
    uintptr_t base=(uintptr_t)g_osTaskCBArray;
    if(!g_taskMaxNum || g_taskMaxNum>128u || tid>=g_taskMaxNum || (base&3u) ||
       !ram(base,(size_t)g_taskMaxNum*108u))return 0;
    const uint8_t *task=(const uint8_t *)(base+(uintptr_t)tid*108u);
    uint16_t state=half(task+4),priority=half(task+6);
    if(word(task+20)!=tid || (state&1u) || priority>31u)return 0;
    *out=(ws63_kernel_task){.entry=word(task+24),.state=state,.priority=priority,.valid=1};return 1;
}
void ws63_kernel_context_read(uint32_t tid,uint32_t priority,ws63_kernel_context *out)
{
    if(!out)return;
    *out=(ws63_kernel_context){.tid=tid,.priority=priority};
    if(!osal_in_interrupt() || !g_taskMaxNum || g_taskMaxNum>128u || tid>=g_taskMaxNum || priority>31u)return;
    uintptr_t base=(uintptr_t)g_osTaskCBArray,task=base+(uintptr_t)tid*108u;
    if((base&3u) || !ram(base,(size_t)g_taskMaxNum*108u) || (uintptr_t)g_newTask!=task)return;
    const uint8_t *t=(const uint8_t *)task;
    if(word(t+20)!=tid || half(t+6)!=priority || (half(t+4)&1u))return;
    out->flags=WS63_KERNEL_TASK;out->entry=word(t+24);out->task_state=half(t+4);
    if(out->entry!=(uint32_t)(uintptr_t)OsSwtmrTask)return; /* linked RV32 code address */
    out->flags|=WS63_KERNEL_SWT;
    out->head=half(g_percpu+16);out->tail=half(g_percpu+18);out->free_nodes=word(g_percpu+20);
    uintptr_t buffer=word(g_percpu+24);
    if(out->head>=16u || out->tail>=16u || out->free_nodes>=16u ||
       (buffer&3u) || !ram(buffer,16u*4u))return;
    /* free_nodes==0 is a full ring; empty is exactly16. A full ring with
     * head==tail must not be mistaken for empty. */
    out->flags|=WS63_KERNEL_RING;
    uintptr_t cb=word((const uint8_t *)buffer+out->head*4u),pool=(uintptr_t)g_osSwtmrCBArray;
    if((pool&3u) || !ram(pool,16u*36u) || cb<pool || cb-pool>=16u*36u || (cb-pool)%36u)return;
    const uint8_t *c=(const uint8_t *)cb;
    out->cb=(uint32_t)cb;out->in_process=c[15];out->timer_id=half(c+16);
    if(!out->in_process || (out->timer_id&15u)!=(cb-pool)/36u)return;
    out->flags|=WS63_KERNEL_CB;out->handler=word(c+32);out->interval=word(c+20);out->expiry=word(c+24);
    if(out->handler && !(out->handler&1u))out->flags|=WS63_KERNEL_HANDLER_SEEN;
}
#endif
