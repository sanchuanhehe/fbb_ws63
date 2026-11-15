#include "ws63_native_task_heap.h"
#include "soc_osal.h"
#include <stddef.h>
extern uint32_t g_macro_cfg_flags;
extern uint8_t *m_aucSysMem0;
extern uint32_t __real_LOS_MemFree(void *,void *);
static ws63_native_task_heap_stats stats;
static uint8_t task_heap_prefix(void) {return (g_macro_cfg_flags&(1u<<12))?12u:0u;}
static void task_heap_fault(void) {if(stats.faults!=UINT32_MAX)++stats.faults;}
static void task_heap_bump(uint32_t *p) {if(*p==UINT32_MAX)task_heap_fault();else ++*p;}
int ws63_task_heap_attach(ws63_task_heap_receipt *r,void *raw)
{
    if(!r || !raw || r->base || r->state!=WS63_HEAP_LIVE || ((uintptr_t)raw&3u))return 0;
    r->prefix=task_heap_prefix();r->base=(uint8_t *)raw-r->prefix;return 1;
}
int ws63_task_heap_prepare(ws63_task_heap_receipt *r)
{
    if(!r || !r->base || r->state!=WS63_HEAP_LIVE || r->prefix!=task_heap_prefix()) {
        if(r)r->state=WS63_HEAP_FAILED;
        return 0;
    }
    r->state=WS63_HEAP_EXPECTED;return 1;
}
int ws63_task_heap_match(const ws63_task_heap_receipt *r,void *p)
{
    if(!r || !r->base || r->state==WS63_HEAP_KERNEL || r->state==WS63_HEAP_OK)return 0;
    /* Only the exact owned kernel allocation. An adjacent allocation must
     * never be claimed by guessing an alternative debug-header address. */
    return p==r->base;
}
int ws63_task_heap_claim(ws63_task_heap_receipt *r,void *pool,void *p,int permitted)
{
    if(!ws63_task_heap_match(r,p))return 0;
    if(!permitted || r->state!=WS63_HEAP_EXPECTED || pool!=m_aucSysMem0 || p!=r->base || r->prefix!=task_heap_prefix()) {
        r->state=WS63_HEAP_FAILED;return -1;
    }
    r->base=NULL;r->state=WS63_HEAP_KERNEL;return 1;
}
int ws63_task_heap_finish(ws63_task_heap_receipt *r,void *p,uint32_t result)
{
    if(!r || r->state!=WS63_HEAP_KERNEL || r->base)return 0;
    if(result){r->base=p;r->state=WS63_HEAP_FAILED;} /* quarantine only; no dereference/retry */
    else r->state=WS63_HEAP_OK;
    return 1;
}
int ws63_task_heap_ok(const ws63_task_heap_receipt *r)
{return r && r->state==WS63_HEAP_OK && !r->base;}
uint32_t ws63_native_task_heap_free(void *pool,void *p)
{
    unsigned k=osal_irq_lock();ws63_crypto_task_token token={0,0};unsigned kind=0;
    int claimed=ws63_crypto_task_heap_claim(pool,p,&token);
    if(claimed)kind=1;
    else {claimed=ws63_aes_task_heap_claim(pool,p,&token);if(claimed)kind=2;}
    if(!kind){osal_irq_restore(k);return __real_LOS_MemFree(pool,p);}
    ws63_task_heap_class *c=kind==1?&stats.ram:&stats.aes;
    if(claimed<0) {
        task_heap_bump(&c->blocked);task_heap_fault();osal_irq_restore(k);return UINT32_MAX;
    }
    task_heap_bump(&c->calls);if(osal_in_interrupt())task_heap_bump(&c->irq);++stats.pending;
    osal_irq_restore(k);
    uint32_t result=__real_LOS_MemFree(pool,p);
    k=osal_irq_lock();
    int finished=kind==1?ws63_crypto_task_heap_finish(token,p,result):ws63_aes_task_heap_finish(token,p,result);
    c->last_result=result;
    if(!finished)task_heap_fault();
    else if(result){task_heap_bump(&c->failed);task_heap_fault();}
    else task_heap_bump(&c->freed);
    --stats.pending;osal_irq_restore(k);return result;
}
audio_result ws63_native_task_heap_quiescent(void)
{
    unsigned k=osal_irq_lock();audio_result r=osal_in_interrupt()?AUDIO_E_CONTEXT:
        stats.faults?AUDIO_E_RESOURCE:stats.pending?AUDIO_E_BUSY:AUDIO_OK;
    osal_irq_restore(k);return r;
}
void ws63_native_task_heap_get_stats(ws63_native_task_heap_stats *out)
{if(out){unsigned k=osal_irq_lock();*out=stats;osal_irq_restore(k);}}
