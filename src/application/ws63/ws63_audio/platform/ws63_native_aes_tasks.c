#include "ws63_native_aes_tasks.h"
#include "ws63_native_crypto_tasks.h"
#include "ws63_native_crypto_worker.h"
#include "ws63_native_crypto_epoch.h"
#include "ws63_native_task_heap.h"
#include "ws63_native_ecc_boundary.h"
#include "ws63_native_host_mp.h"
#include "soc_osal.h"
#include <stddef.h>
#include <string.h>
#ifndef WS63_AUDIO_NATIVE_TEST
#include "los_config.h"
#ifdef LOSCFG_KERNEL_SMP
#error AES task custody requires pinned single-core WS63
#endif
_Static_assert(sizeof(void *)==4 && sizeof(ws63_crypto_queue)==12,"Pinned native AES ABI");
#endif
typedef void (*callback_fn)(const void *,uint32_t,uint32_t);
extern ws63_crypto_queue g_aes_queue;
extern uint8_t g_aes_state;
extern volatile uint32_t g_ble_isr_process_tbl[25],g_encrypt_key_deriv_tab[12];
extern void encrypt_set_aes_task(void),encrypt_start_aes(void),encrypt_done_aes(void);
extern void __real_encrypt_init(void),__real_encrypt_reset(void),__real_encrypt_deinit(void);
extern void __real_encrypt_cancel_key_deriv_algo_tasks(uint32_t);
extern void *dts_malloc(uint32_t),*fsm_msg_alloc(uint32_t),*list_head(void *),*list_pop(void *);
extern void dts_free(void *),fsm_msg_buf_free(void *),list_init(void *),list_insert_back(void *,void *);
extern int memcpy_s(void *,size_t,const void *,size_t);
extern int fsm_send_msg(uint32_t,uint32_t,uint32_t,void *);
#define AES_SLOTS 8u /* custody metadata/admission, not PCM or native payload storage */
enum {PRIVATE=1,QUEUED,COMPLETING,FREEING,FREED};
enum {COMPLETE=1,CANCEL,ABANDON};
typedef struct {void *task;callback_fn callback;uint32_t tag,serial,generation;uint8_t phase,producer,cancel;ws63_task_heap_receipt heap;} ticket;
static ticket tasks[AES_SLOTS];
static ws63_native_aes_tasks_stats stats={.owner_tid=-1};
static uint8_t changing,irq_active;
static ws63_crypto_task_token completion;
static void *borrow;
static uint8_t callback_seen;
static void aes_fault(void) {if(stats.faults!=UINT32_MAX)++stats.faults;}
static void aes_bump(uint32_t *n) {if(*n==UINT32_MAX)aes_fault();else ++*n;}
static uint32_t aes_word(const uint8_t *p)
{return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);}
static void aes_put(uint8_t *p,uint32_t n)
{for(unsigned i=0;i<4;i++)p[i]=(uint8_t)(n>>(i*8u));}
static ticket *aes_token(ws63_crypto_task_token id)
{
    if(id.slot>=AES_SLOTS || !id.serial || !tasks[id.slot].phase || tasks[id.slot].serial!=id.serial) {aes_fault();return NULL;}
    return &tasks[id.slot];
}
static ticket *aes_find(void *p)
{if(p)for(unsigned i=0;i<AES_SLOTS;i++)if(tasks[i].phase && tasks[i].task==p)return &tasks[i];return NULL;}
static void aes_release(ticket *t)
{if(t->phase==FREED && !t->producer) {memset(t,0,sizeof(*t));--stats.pending;}}
static int aes_bindings(void)
{
    return g_encrypt_key_deriv_tab[6]==(uint32_t)(uintptr_t)&g_aes_state &&
        g_encrypt_key_deriv_tab[7]==(uint32_t)(uintptr_t)&g_aes_queue &&
        g_encrypt_key_deriv_tab[8]==(uint32_t)(uintptr_t)ws63_native_aes_submit &&
        g_encrypt_key_deriv_tab[9]==(uint32_t)(uintptr_t)encrypt_start_aes &&
        !g_encrypt_key_deriv_tab[10] && !g_encrypt_key_deriv_tab[11] &&
        g_ble_isr_process_tbl[13]==(uint32_t)(uintptr_t)ws63_native_aes_irq;
}
static int aes_original_bindings(void)
{
    return g_encrypt_key_deriv_tab[6]==(uint32_t)(uintptr_t)&g_aes_state &&
        g_encrypt_key_deriv_tab[7]==(uint32_t)(uintptr_t)&g_aes_queue &&
        g_encrypt_key_deriv_tab[8]==(uint32_t)(uintptr_t)encrypt_set_aes_task &&
        g_encrypt_key_deriv_tab[9]==(uint32_t)(uintptr_t)encrypt_start_aes &&
        !g_encrypt_key_deriv_tab[10] && !g_encrypt_key_deriv_tab[11] &&
        g_ble_isr_process_tbl[13]==(uint32_t)(uintptr_t)encrypt_done_aes;
}
static int aes_idle(void)
{return !stats.pending && !stats.producing && !irq_active && !g_aes_state && !g_aes_queue.count && !g_aes_queue.first && !g_aes_queue.last;}
static int aes_owner(void)
{return !osal_in_interrupt() && osal_get_current_tid()>=0 && osal_get_current_tid()==stats.owner_tid;}
static int aes_other_owned_idle(void)
{return ws63_native_crypto_tasks_quiescent()==AUDIO_OK && ws63_native_crypto_worker_quiescent()==AUDIO_OK &&
    ws63_native_host_mp_quiescent()==AUDIO_OK;}
void __wrap_encrypt_init(void)
{
    unsigned k=osal_irq_lock();
    if(osal_in_interrupt() || osal_get_current_tid()<0 || changing || stats.bound || stats.faults || !aes_idle() || !aes_other_owned_idle() || ws63_native_ecc_lifecycle_ready(1)!=AUDIO_OK) {
        aes_fault();osal_irq_restore(k);return;
    }
    changing=1;aes_bump(&stats.init_calls);osal_irq_restore(k);
    __real_encrypt_init(); /* actual Controller init, before DM/LM/HCI init */
    k=osal_irq_lock();
    if(!aes_idle() || !aes_original_bindings() || stats.faults)aes_fault();
    else {
        g_encrypt_key_deriv_tab[8]=(uint32_t)(uintptr_t)ws63_native_aes_submit;
        g_ble_isr_process_tbl[13]=(uint32_t)(uintptr_t)ws63_native_aes_irq;
        if(!aes_bindings())aes_fault();
        else {stats.bound=1;stats.owner_tid=osal_get_current_tid();aes_bump(&stats.binds);}
    }
    changing=0;osal_irq_restore(k);
}
static void aes_lifecycle(int deinit)
{
    unsigned k=osal_irq_lock();
    if(!aes_owner() || changing || stats.faults || !stats.bound || !aes_idle() || !aes_bindings() || !aes_other_owned_idle() || ws63_native_ecc_lifecycle_ready(0)!=AUDIO_OK) {
        aes_fault();osal_irq_restore(k);return;
    }
    changing=1;osal_irq_restore(k);
    if(deinit)__real_encrypt_deinit();else __real_encrypt_reset();
    k=osal_irq_lock();
    if(!aes_idle() || !aes_bindings())aes_fault();
    else if(deinit) {
        g_encrypt_key_deriv_tab[8]=(uint32_t)(uintptr_t)encrypt_set_aes_task;
        g_ble_isr_process_tbl[13]=(uint32_t)(uintptr_t)encrypt_done_aes;
        stats.bound=0;aes_bump(&stats.deinits);
    } else aes_bump(&stats.resets);
    changing=0;osal_irq_restore(k);
}
void __wrap_encrypt_reset(void) {aes_lifecycle(0);}
void __wrap_encrypt_deinit(void) {aes_lifecycle(1);}
static void aes_retired(ticket *t,unsigned outcome)
{
    t->phase=FREED;aes_bump(&stats.freed);
    aes_bump(outcome==COMPLETE?&stats.completed:outcome==CANCEL?&stats.cancelled:&stats.abandoned);aes_release(t);
}
static void aes_task_free(ticket *t,unsigned outcome)
{
    ws63_crypto_task_token id={(uint32_t)(t-tasks),t->serial};void *p=t->task;
    t->task=NULL;t->phase=FREEING;
    if(!ws63_task_heap_prepare(&t->heap)){aes_fault();return;}
    dts_free(p);t=aes_token(id);
    if(t && t->phase==FREEING && ws63_task_heap_ok(&t->heap))aes_retired(t,outcome);else aes_fault();
}
int ws63_aes_task_heap_claim(void *pool,void *p,ws63_crypto_task_token *out)
{
    for(unsigned i=0;i<AES_SLOTS;i++) {
        ticket *t=&tasks[i];if(!t->phase || !ws63_task_heap_match(&t->heap,p))continue;
        int permitted=t->phase==FREEING || (t->phase==COMPLETING && irq_active && callback_seen && !borrow &&
            completion.slot==i && completion.serial==t->serial);
        int r=ws63_task_heap_claim(&t->heap,pool,p,permitted);
        if(r==1)*out=(ws63_crypto_task_token){i,t->serial};else aes_fault();
        return r;
    }
    return 0;
}
int ws63_aes_task_heap_finish(ws63_crypto_task_token id,void *p,uint32_t result)
{
    ticket *t=aes_token(id);
    if(!t || (t->phase!=FREEING && t->phase!=COMPLETING)){aes_fault();return 0;}
    int valid=ws63_task_heap_finish(&t->heap,p,result);
    if(!valid || result)aes_fault();
    return valid;
}
void ws63_native_aes_callback_proxy(const void *data,uint32_t length,uint32_t tag)
{
    unsigned k=osal_irq_lock();ticket *t=aes_token(completion);callback_fn cb=NULL;
    if(!irq_active || !borrow || callback_seen || !t || t->phase!=COMPLETING ||
        t->tag!=tag || length!=16u || data!=(uint8_t *)borrow+36 || !osal_in_interrupt())aes_fault();
    else {
        callback_seen=1;
        if(!t->cancel && !ws63_crypto_epoch_callback(t->tag,t->generation))t->cancel=1;
        if(!t->cancel) {cb=t->callback;aes_bump(&stats.callbacks);}
    }
    osal_irq_restore(k);
    if(cb)cb(data,length,tag); /* original native callback, original ISR affinity */
    k=osal_irq_lock();borrow=NULL;osal_irq_restore(k);
}
void ws63_native_aes_submit(const void *first,const void *second,uint32_t tag,callback_fn cb)
{
    ws63_crypto_task_token id;ticket *t=NULL;uint8_t *p=NULL,*message=NULL;
    unsigned k=osal_irq_lock();aes_bump(&stats.requested);
    if((!aes_owner() && !(irq_active && osal_in_interrupt() && borrow && callback_seen)) ||
        changing || !stats.bound || stats.faults || !cb || !aes_bindings() || stats.serial==UINT32_MAX)aes_fault();
    else for(unsigned i=0;i<AES_SLOTS;i++)if(!tasks[i].phase){t=&tasks[i];break;}
    if(!t) {aes_bump(&stats.rejected);aes_fault();osal_irq_restore(k);return;}
    uint32_t generation=0;audio_result admitted=ws63_crypto_epoch_admit(tag,(uintptr_t)cb,&generation);
    if(admitted!=AUDIO_OK) {
        aes_bump(&stats.rejected);if(admitted!=AUDIO_E_CANCELLED)aes_fault();osal_irq_restore(k);return;
    }
    *t=(ticket){.tag=tag,.callback=cb,.serial=++stats.serial,.generation=generation,.phase=PRIVATE,.producer=1};
    id=(ws63_crypto_task_token){(uint32_t)(t-tasks),t->serial};
    aes_bump(&stats.pending);aes_bump(&stats.producing);if(stats.pending>stats.high)stats.high=stats.pending;
    osal_irq_restore(k);
    p=dts_malloc(64u);k=osal_irq_lock();t=aes_token(id);
    if(!t || t->phase!=PRIVATE) {aes_fault();osal_irq_restore(k);return;}
    if(!p) {aes_bump(&stats.allocation_failed);t->phase=FREED;goto end;}
    if(aes_find(p) || borrow==p) {aes_fault();goto end;}
    t->task=p;aes_bump(&stats.allocated);
    if(!ws63_task_heap_attach(&t->heap,p)){aes_fault();goto end;}
    osal_irq_restore(k);
    (void)memcpy_s(p+4,16u,first,16u);(void)memcpy_s(p+20,16u,second,16u);
    aes_put(p+52,tag);aes_put(p+56,(uint32_t)(uintptr_t)ws63_native_aes_callback_proxy);p[60]=0;
    message=fsm_msg_alloc(1u);k=osal_irq_lock();t=aes_token(id);
    if(!t || t->phase!=PRIVATE) {aes_fault();osal_irq_restore(k);return;}
    if(!ws63_crypto_epoch_current(t->tag,t->generation))t->cancel=1;
    if(!message || t->cancel || changing || stats.faults || !aes_bindings()) {
        if(message) {osal_irq_restore(k);fsm_msg_buf_free(message);k=osal_irq_lock();t=aes_token(id);}
        if(t)aes_task_free(t,t->cancel?CANCEL:ABANDON);
        goto end;
    }
    message[0]=1;t->phase=QUEUED;aes_bump(&stats.published);list_insert_back(&g_aes_queue,p);osal_irq_restore(k);
    (void)fsm_send_msg(0x39ffffu,0x39ffffu,0xb004du,message);
    k=osal_irq_lock();t=aes_token(id);
end:
    if(!t || !t->producer)aes_fault();
    else {t->producer=0;--stats.producing;aes_release(t);}
    osal_irq_restore(k);
}
void ws63_native_aes_irq(void *descriptor,uint32_t clock)
{
    (void)descriptor;(void)clock;
    unsigned k=osal_irq_lock();aes_bump(&stats.irq_calls);
    if(!osal_in_interrupt() || !stats.bound || changing || irq_active || !aes_bindings()) {
        aes_fault();osal_irq_restore(k);return;
    }
    uint8_t *p=list_head(&g_aes_queue);ticket *t=p?aes_find(p):NULL;
    if(p && !t) {aes_fault();osal_irq_restore(k);return;}
    if(!p || !p[60]) {aes_bump(&stats.empty_irqs);osal_irq_restore(k);encrypt_done_aes();return;}
    if(!t || t->phase!=QUEUED || t->tag!=aes_word(p+52) || aes_word(p+56)!=(uint32_t)(uintptr_t)ws63_native_aes_callback_proxy) {
        aes_fault();osal_irq_restore(k);return;
    }
    if(!ws63_task_heap_prepare(&t->heap)){aes_fault();osal_irq_restore(k);return;}
    completion=(ws63_crypto_task_token){(uint32_t)(t-tasks),t->serial};
    t->task=NULL;t->phase=COMPLETING;borrow=p;callback_seen=0;irq_active=1;osal_irq_restore(k);
    encrypt_done_aes(); /* pinned callback -> owner message -> pop/free -> self kick */
    k=osal_irq_lock();t=aes_token(completion);
    if(!t || t->phase!=COMPLETING || !callback_seen || borrow || !ws63_task_heap_ok(&t->heap))aes_fault();
    else aes_retired(t,t->cancel?CANCEL:COMPLETE); /* actual kernel success AND native return */
    irq_active=0;completion=(ws63_crypto_task_token){0,0};osal_irq_restore(k);
}
void ws63_native_aes_tasks_cancel(uint32_t tag)
{
    unsigned k=osal_irq_lock();
    if(!stats.bound && !changing && aes_idle()) {
        __real_encrypt_cancel_key_deriv_algo_tasks(tag);osal_irq_restore(k);return;
    }
    if(changing || (!aes_owner() && !(irq_active && osal_in_interrupt()))) {aes_fault();osal_irq_restore(k);return;}
    changing=1;
    for(unsigned i=0;i<AES_SLOTS;i++) {
        ticket *t=&tasks[i];
        if(t->phase && t->phase<FREEING && t->tag==tag && !t->cancel) {
            t->cancel=1;aes_bump(&stats.cancel_requests);
            if(t->phase==COMPLETING || (t->task && ((uint8_t *)t->task)[60]))aes_bump(&stats.deferred);
        }
    }
    if(g_aes_queue.count>AES_SLOTS)aes_fault();
    else for(uint32_t n=g_aes_queue.count;n;n--) {
        uint8_t *p=list_head(&g_aes_queue);ticket *t=p?aes_find(p):NULL;
        if(t && t->phase==QUEUED) {
            if(list_pop(&g_aes_queue)!=p) {aes_fault();break;}
            if(t->cancel && !p[60])aes_task_free(t,CANCEL);else list_insert_back(&g_aes_queue,p);
        } else if(irq_active && p==borrow) {
            if(list_pop(&g_aes_queue)!=p) {aes_fault();break;}
            list_insert_back(&g_aes_queue,p); /* full rotation restores borrowed head */
        }
        else {aes_fault();break;}
    }
    /* RAM caller already hides its queue. Hide AES too so native tag cancel
     * cannot free an active or borrowed task; only two pinned queues exist. */
    ws63_crypto_queue saved=g_aes_queue;list_init(&g_aes_queue);
    __real_encrypt_cancel_key_deriv_algo_tasks(tag);g_aes_queue=saved;
    changing=0;osal_irq_restore(k);
}
audio_result ws63_native_aes_tasks_quiescent(void)
{
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(osal_in_interrupt())r=AUDIO_E_CONTEXT;
    else if(stats.faults)r=AUDIO_E_RESOURCE;
    else if((stats.bound && !aes_bindings()) || (!stats.bound && stats.deinits && !aes_original_bindings())) {
        aes_fault();r=AUDIO_E_RESOURCE;
    }
    else if(changing || !aes_idle() || (!stats.bound && (!stats.deinits || !aes_original_bindings())))r=AUDIO_E_BUSY;
    osal_irq_restore(k);return r;
}
void ws63_native_aes_tasks_get_stats(ws63_native_aes_tasks_stats *out)
{if(out){unsigned k=osal_irq_lock();*out=stats;osal_irq_restore(k);}}
int ws63_native_aes_tasks_binding_mode(void)
{
    unsigned k=osal_irq_lock();int mode=0;
    if(!changing && !stats.faults) {
        if(stats.bound) {if(aes_bindings())mode=1;else aes_fault();}
        else if(stats.deinits && aes_idle()) {if(aes_original_bindings())mode=2;else aes_fault();}
    }
    osal_irq_restore(k);return mode;
}
int ws63_native_aes_in_native_callback(void)
{return irq_active && osal_in_interrupt() && borrow && callback_seen;}
