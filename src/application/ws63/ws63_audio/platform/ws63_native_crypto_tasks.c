#include "ws63_native_crypto_tasks.h"
#include "ws63_native_crypto_epoch.h"
#include "ws63_native_task_heap.h"
#include "soc_osal.h"
#include <stddef.h>
#include <string.h>
#ifndef WS63_AUDIO_NATIVE_TEST
#include "los_config.h"
#ifdef LOSCFG_KERNEL_SMP
#error RAM crypto queue isolation requires pinned single-core WS63
#endif
_Static_assert(sizeof(ws63_crypto_queue)==12 && sizeof(void *)==4,"Pinned native queue ABI");
#endif
extern ws63_crypto_queue g_sm3_queue;
extern uint8_t g_sm3_state,g_sm3_triggered;
extern void *list_head(void *),*list_pop(void *);
extern void list_init(void *),list_insert_back(void *,void *),dts_free(void *);
extern void ws63_native_aes_tasks_cancel(uint32_t);
extern int ws63_native_aes_in_native_callback(void);
extern void native_encrypt_clear_sm3_tasks(void);
extern int fsm_send_basic_msg(uint32_t,uint32_t,uint32_t);
extern int memcpy_s(void *,size_t,const void *,size_t);
typedef void (*crypto_callback)(const void *,uint32_t,uint32_t);
#ifdef WS63_AUDIO_NATIVE_TEST
extern crypto_callback ws63_test_crypto_callback(uint32_t);
#endif
#define TASK_SLOTS 8u /* metadata/admission bound, not a larger native queue */
enum {PRIVATE=1,QUEUED,COMPLETING,FREEING,FREED};
enum {COMPLETE=1,CANCEL,ABANDON};
typedef struct {void *task;uint32_t tag,serial,generation;uint8_t phase,producer,cancel,outcome;ws63_task_heap_receipt heap;} ticket;
static ticket tasks[TASK_SLOTS];
static uint8_t mutating;
static ws63_native_crypto_tasks_stats stats={.producer_tid=-1,.consumer_tid=-1};
static void fault(void) {if(stats.faults!=UINT32_MAX)++stats.faults;}
static void bump(uint32_t *p) {if(*p==UINT32_MAX)fault();else ++*p;}
/* Keep the RAM80 tag and callback offsets visible at the audited load sites.
 * The additional receipt observer otherwise makes -Os outline this helper. */
static inline __attribute__((always_inline)) uint32_t word(const uint8_t *p)
{return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);}
static ticket *token(ws63_crypto_task_token id)
{
    if(id.slot>=TASK_SLOTS || !id.serial || !tasks[id.slot].phase || tasks[id.slot].serial!=id.serial) {
        fault();return NULL;
    }
    return &tasks[id.slot];
}
static ticket *find(const void *task)
{
    if(!task)return NULL;
    for(unsigned n=0;n<TASK_SLOTS;n++)if(tasks[n].phase && tasks[n].task==task)return &tasks[n];
    return NULL;
}
#if defined(WS63_AUDIO_VENDOR_RECEIPT) || defined(WS63_AUDIO_VENDOR_BMIC_INPUT)
int ws63_crypto_task_ac2_delivery_locked(uint16_t acb,uint32_t generation)
{
    /* Only epoch_admit can bind a nonzero generation, for the exact native
     * parent callback. Neither the cipher notification nor a global count
     * proves this setter was called from that callback. Inspect metadata only. */
    if(!generation || osal_in_interrupt() || stats.faults || stats.consumer_tid<0 ||
       osal_get_current_tid()!=stats.consumer_tid)return 0;
    const uint8_t *p=g_sm3_queue.first;
    const ticket *t=find(p);
    return t && t->phase==COMPLETING && !t->cancel && t->generation==generation &&
        (uint16_t)t->tag==acb && t->tag==word(p+52) && p[60] && p[61]==1u;
}
#endif
static void release(ticket *t)
{
    if(t->phase==FREED && !t->producer) {memset(t,0,sizeof(*t));--stats.pending;}
}
static int consumer(void)
{
    long tid=osal_get_current_tid();
    if(osal_in_interrupt() || tid<0 || (stats.consumer_tid!=-1 && stats.consumer_tid!=tid)) {
        fault();return 0;
    }
    stats.consumer_tid=tid;return 1;
}
audio_result ws63_crypto_task_begin(uint32_t tag,uintptr_t callback,ws63_crypto_task_token *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;ticket *t=NULL;
    bump(&stats.requested);
    if(osal_in_interrupt() || osal_get_current_tid()<0)r=AUDIO_E_CONTEXT;
    else if(stats.faults || mutating || stats.serial==UINT32_MAX)r=AUDIO_E_RESOURCE;
    uint32_t generation=0;
    if(r==AUDIO_OK)r=ws63_crypto_epoch_admit(tag,callback,&generation);
    if(r==AUDIO_OK)for(unsigned i=0;i<TASK_SLOTS;i++)if(!tasks[i].phase){t=&tasks[i];break;}
    if(r==AUDIO_OK && !t)r=AUDIO_E_RESOURCE;
    if(r!=AUDIO_OK) {if(r!=AUDIO_E_CANCELLED)fault();bump(&stats.rejected);}
    else {
        long tid=osal_get_current_tid();
        if(stats.producer_tid==-1)stats.producer_tid=tid;
        else if(stats.producer_tid!=tid)stats.producer_tid=-2;
        *t=(ticket){.tag=tag,.serial=++stats.serial,.generation=generation,.phase=PRIVATE,.producer=1};
        bump(&stats.pending);bump(&stats.producing);if(stats.pending>stats.high)stats.high=stats.pending;
        *out=(ws63_crypto_task_token){(uint32_t)(t-tasks),t->serial};
    }
    osal_irq_restore(k);return r;
}
audio_result ws63_crypto_task_attach(ws63_crypto_task_token id,void *task)
{
    unsigned k=osal_irq_lock();ticket *t=token(id);audio_result r=AUDIO_E_RESOURCE;
    if(t && t->phase==PRIVATE && !t->task && task && !find(task)) {
        t->task=task;bump(&stats.allocated);
        if(ws63_task_heap_attach(&t->heap,task))r=AUDIO_OK;else fault();
    } else fault();
    osal_irq_restore(k);return r;
}
audio_result ws63_crypto_task_publish(ws63_crypto_task_token id)
{
    unsigned k=osal_irq_lock();ticket *t=token(id);audio_result r=AUDIO_E_RESOURCE;
    if(t && t->phase==PRIVATE && t->task && !mutating && !stats.faults) {
        if(!ws63_crypto_epoch_current(t->tag,t->generation))t->cancel=1;
        if(t->cancel)r=AUDIO_E_CANCELLED;
        else {t->phase=QUEUED;bump(&stats.published);r=AUDIO_OK;}
    }
    osal_irq_restore(k);return r;
}
/* Begin address handoff before calling the original native allocator. Retire
 * by immutable token after return, never by a possibly recycled address. */
static void free_owned(ticket *t,unsigned outcome)
{
    ws63_crypto_task_token id={(uint32_t)(t-tasks),t->serial};void *p=t->task;
    t->phase=FREEING;t->task=NULL;t->outcome=(uint8_t)outcome;
    if(!ws63_task_heap_prepare(&t->heap)){fault();return;}
    /* Caller holds IRQ exclusion for list mutation/cancel. A completion/private
     * caller may also hold it; native dts_free supports nested native exclusion. */
    dts_free(p);
    t=token(id);
    if(!t || t->phase!=FREEING)return;
    if(!ws63_task_heap_ok(&t->heap)){fault();return;}
    t->phase=FREED;bump(&stats.freed);
    bump(outcome==COMPLETE?&stats.completed:outcome==CANCEL?&stats.cancelled:&stats.abandoned);
    release(t);
}
int ws63_crypto_task_heap_claim(void *pool,void *p,ws63_crypto_task_token *out)
{
    for(unsigned i=0;i<TASK_SLOTS;i++) {
        ticket *t=&tasks[i];if(!t->phase || !ws63_task_heap_match(&t->heap,p))continue;
        int r=ws63_task_heap_claim(&t->heap,pool,p,t->phase==FREEING);
        if(r==1)*out=(ws63_crypto_task_token){i,t->serial};else fault();
        return r;
    }
    return 0;
}
int ws63_crypto_task_heap_finish(ws63_crypto_task_token id,void *p,uint32_t result)
{
    ticket *t=token(id);
    if(!t || t->phase!=FREEING){fault();return 0;}
    int valid=ws63_task_heap_finish(&t->heap,p,result);
    if(!valid || result)fault();
    return valid;
}
void ws63_crypto_task_private_free(ws63_crypto_task_token id,void *task)
{
    unsigned k=osal_irq_lock();ticket *t=token(id);
    if(!t || t->phase!=PRIVATE || t->task!=task)fault();
    else free_owned(t,t->cancel?CANCEL:ABANDON);
    osal_irq_restore(k);
}
void ws63_crypto_task_allocation_failed(ws63_crypto_task_token id)
{
    unsigned k=osal_irq_lock();ticket *t=token(id);
    if(!t || t->phase!=PRIVATE || t->task)fault();
    else {bump(&stats.allocation_failed);t->phase=FREED;release(t);}
    osal_irq_restore(k);
}
void ws63_crypto_task_producer_end(ws63_crypto_task_token id)
{
    unsigned k=osal_irq_lock();ticket *t=token(id);
    if(!t || !t->producer)fault();
    else {t->producer=0;--stats.producing;release(t);}
    osal_irq_restore(k);
}
void encrypt_done_sm3(void)
{
    uint8_t scratch[32];unsigned k=osal_irq_lock();
    if(!consumer() || mutating) {fault();osal_irq_restore(k);return;}
    g_sm3_triggered=0;
    uint8_t *p=list_head(&g_sm3_queue);
    if(!p || !p[60]) {osal_irq_restore(k);return;}
    ticket *t=find(p);
    if(!t || t->phase!=QUEUED || t->tag!=word(p+52)) {fault();osal_irq_restore(k);return;}
    ws63_crypto_task_token id={(uint32_t)(t-tasks),t->serial};t->phase=COMPLETING;
    uint32_t tag=t->tag;unsigned length=p[61]?16u:32u;
    crypto_callback cb=NULL;int notify=0;
    if(!t->cancel && !ws63_crypto_epoch_callback(t->tag,t->generation))t->cancel=1;
    if(!t->cancel) {
#ifdef WS63_AUDIO_NATIVE_TEST
        cb=ws63_test_crypto_callback(word(p+56));
#else
        cb=(crypto_callback)(uintptr_t)word(p+56);
#endif
        if(!cb) {fault();t->phase=QUEUED;osal_irq_restore(k);return;}
        (void)memcpy_s(scratch,16u,p+36,16u);
        if(length==32u)(void)memcpy_s(scratch+16,16u,p+62,16u);
        bump(&stats.callbacks);
    }
    osal_irq_restore(k);
    if(cb)cb(scratch,length,tag); /* native callback, original task context */
    k=osal_irq_lock();t=token(id);
    if(!t || t->phase!=COMPLETING || t->task!=p || list_head(&g_sm3_queue)!=p) {
        fault();osal_irq_restore(k);goto wipe;
    }
    notify=!t->cancel;osal_irq_restore(k);
    if(notify) {(void)fsm_send_basic_msg(0x39ffffu,tag,0xb004fu);k=osal_irq_lock();bump(&stats.notifications);osal_irq_restore(k);}
    k=osal_irq_lock();t=token(id);
    if(!t || t->phase!=COMPLETING || t->task!=p || list_head(&g_sm3_queue)!=p)fault();
    else if(list_pop(&g_sm3_queue)!=p)fault();
    else free_owned(t,t->cancel?CANCEL:COMPLETE);
    osal_irq_restore(k);
wipe:
    for(unsigned i=0;i<sizeof(scratch);i++)((volatile uint8_t *)scratch)[i]=0;
}
void __wrap_encrypt_cancel_key_deriv_algo_tasks(uint32_t tag)
{
    unsigned k=osal_irq_lock();
    if(mutating) {fault();osal_irq_restore(k);return;}
    int matched=0;
    for(unsigned i=0;i<TASK_SLOTS;i++)if(tasks[i].phase && tasks[i].phase<FREEING && tasks[i].tag==tag)matched=1;
    if((matched || g_sm3_queue.count) && !ws63_native_aes_in_native_callback() && !consumer()) {osal_irq_restore(k);return;}
    mutating=1;
    for(unsigned i=0;i<TASK_SLOTS;i++) {
        ticket *t=&tasks[i];
        if(t->phase && t->phase<FREEING && t->tag==tag && !t->cancel) {
            t->cancel=1;bump(&stats.cancel_requests);
            if(t->phase==COMPLETING || (t->phase==QUEUED && t->task && ((uint8_t *)t->task)[60]))bump(&stats.deferred);
        }
    }
    if(g_sm3_queue.count>TASK_SLOTS)fault();
    else {
        uint32_t count=g_sm3_queue.count;
        for(uint32_t n=0;n<count;n++) {
            uint8_t *p=list_head(&g_sm3_queue);ticket *t=p?find(p):NULL;
            if(!t || (t->phase!=QUEUED && t->phase!=COMPLETING)) {fault();break;}
            if(list_pop(&g_sm3_queue)!=p) {fault();break;}
            if(t->cancel && !p[60] && t->phase==QUEUED)free_owned(t,CANCEL);
            else list_insert_back(&g_sm3_queue,p); /* active/callback retains original head/order */
        }
    }
    /* The AES adapter preserves native cancellation without freeing a deferred
     * RAM80B task. Single-core IRQ exclusion spans this empty-view window;
     * original cancel only touches native lists/allocator, not callbacks. */
    ws63_crypto_queue saved=g_sm3_queue;list_init(&g_sm3_queue);
    ws63_native_aes_tasks_cancel(tag);
    g_sm3_queue=saved;mutating=0;osal_irq_restore(k);
}
void encrypt_clear_sm3_tasks(void)
{
    unsigned k=osal_irq_lock();
    if(osal_in_interrupt() || stats.pending || stats.producing || mutating || g_sm3_queue.count || g_sm3_state || g_sm3_triggered)fault();
    else native_encrypt_clear_sm3_tasks(); /* idle global operation only, never per-parent clear */
    osal_irq_restore(k);
}
audio_result ws63_native_crypto_tasks_quiescent(void)
{
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(osal_in_interrupt())r=AUDIO_E_CONTEXT;
    else if(stats.faults)r=AUDIO_E_RESOURCE;
    else if(stats.pending || stats.producing || mutating || g_sm3_queue.count || g_sm3_state || g_sm3_triggered)r=AUDIO_E_BUSY;
    osal_irq_restore(k);return r;
}
void ws63_native_crypto_tasks_get_stats(ws63_native_crypto_tasks_stats *out)
{
    if(!out)return;
    unsigned k=osal_irq_lock();*out=stats;out->queue_count=g_sm3_queue.count;
    out->state=g_sm3_state;out->triggered=g_sm3_triggered;osal_irq_restore(k);
}
