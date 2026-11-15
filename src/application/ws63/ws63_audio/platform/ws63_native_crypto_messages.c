#include "ws63_native_crypto_messages.h"
#include "ws63_native_host_mp.h"
#include "ws63_native_task_heap.h"
#include "soc_osal.h"
#include <stddef.h>
#include <stdint.h>

extern uint8_t g_fsm_main[];
extern uint32_t g_macro_cfg_flags;
extern uint8_t *m_aucSysMem0;
extern void *list_head(void *),*list_tail(void *),*list_pop(void *);
extern uint32_t list_size(void *);
extern void *fsm_find_tbl_by_id(uint32_t);
extern void dts_disable_int(void),dts_enable_int(void),dts_free(void *);
extern uint32_t __real_LOS_MemFree(void *,void *);
typedef int (*message_handler)(void *,void *);
typedef void (*message_exception)(void *);
#ifndef WS63_AUDIO_NATIVE_TEST
_Static_assert(sizeof(void *)==4 && sizeof(message_handler)==4,"Pinned RV32 Controller message ABI");
#else
extern void *ws63_test_message_next(void *);
extern message_handler ws63_test_message_handler(void *);
extern void *ws63_test_message_context(void *);
extern message_exception ws63_test_message_exception(void);
#endif
#define CRYPTO_SERVICE 0x39ffffu
#define MESSAGE_SLOTS 20u
enum { MESSAGE_UNUSED,MESSAGE_LIVE,MESSAGE_FREEING,MESSAGE_FREED,MESSAGE_FAILED };
typedef struct {
    void *raw,*base;
    uint32_t serial;
    uint8_t phase,active,prefix;
} message_ticket;
static message_ticket messages[MESSAGE_SLOTS];
static ws63_native_crypto_messages_stats stats={.owner_tid=-1};
static uint8_t allocator_mode,allocator_known;
static void crypto_message_fault(void)
{unsigned k=osal_irq_lock();if(stats.faults!=UINT32_MAX)++stats.faults;osal_irq_restore(k);}
static int crypto_message_bump(uint32_t *v)
{
    unsigned k=osal_irq_lock();int ok=*v!=UINT32_MAX;
    if(ok)++*v;else crypto_message_fault();osal_irq_restore(k);return ok;
}
static uint32_t crypto_message_word(const void *p) {return *(const uint32_t *)p;}
static void *crypto_message_queue(void) {return g_fsm_main+12;}
static uint8_t crypto_message_prefix(void) {return (g_macro_cfg_flags&(1u<<12))?12u:0u;}
static int crypto_message_address(void *p)
{
    uintptr_t n=(uintptr_t)p;
#ifndef WS63_AUDIO_NATIVE_TEST
    /* Native messages are dts_malloc(20+payload) from the checked OSAL heap. */
    return !(n&3u) && n>=0xa00000u && n<=0xb00000u-20u;
#else
    return n && !(n&3u);
#endif
}
static void *crypto_message_next(void *p)
{
#ifdef WS63_AUDIO_NATIVE_TEST
    return ws63_test_message_next(p);
#else
    return (void *)(uintptr_t)crypto_message_word(p);
#endif
}
static int crypto_message_selected(void *p)
{return crypto_message_word((uint8_t *)p+8)==CRYPTO_SERVICE ||
        crypto_message_word((uint8_t *)p+12)==CRYPTO_SERVICE;}
static message_ticket *crypto_message_find(void *p)
{
    for(unsigned i=0;i<MESSAGE_SLOTS;i++)if(messages[i].phase==MESSAGE_LIVE && messages[i].raw==p)return &messages[i];
    return NULL;
}
static __attribute__((noinline)) void crypto_message_retired(message_ticket *t)
{
    if(t->phase==MESSAGE_FREED && !t->active) {
        *t=(message_ticket){0};--stats.pending;
    }
}
/* Called with native IRQ exclusion, BEFORE popping the existing native queue.
 * Capacity/identity failure leaves its head owned by that queue, never dropped. */
static __attribute__((noinline)) message_ticket *crypto_message_enroll(void *p)
{
    message_ticket *t=crypto_message_find(p);
    if(t) {
        if(t->active){crypto_message_fault();return NULL;}
        t->active=1;(void)crypto_message_bump(&stats.redispatched);return t;
    }
    if(!crypto_message_selected(p))return NULL;
    for(unsigned i=0;i<MESSAGE_SLOTS;i++)if(messages[i].phase==MESSAGE_UNUSED){t=&messages[i];break;}
    if(!t || stats.serial==UINT32_MAX) {crypto_message_fault();(void)crypto_message_bump(&stats.rejected);return NULL;}
    uint8_t prefix=crypto_message_prefix();
    if(!allocator_known || prefix!=allocator_mode){crypto_message_fault();return NULL;}
    *t=(message_ticket){.raw=p,.base=(uint8_t *)p-prefix,.serial=++stats.serial,
        .phase=MESSAGE_LIVE,.active=1,.prefix=prefix};
    (void)crypto_message_bump(&stats.enrolled);++stats.pending;
    if(stats.pending>stats.high)stats.high=stats.pending;
    return t;
}
/* Non-message allocations route through task custody, or preserve the original
 * kernel call/result when neither owner recognizes the exact allocation.
 * For selected messages, surrender address identity before the actual free;
 * pending and immutable ticket/serial survive allocator reuse and callbacks. */
uint32_t __wrap_LOS_MemFree(void *pool,void *p)
{
    unsigned k=osal_irq_lock();message_ticket *t=NULL;
    for(unsigned i=0;i<MESSAGE_SLOTS;i++) {
        message_ticket *v=&messages[i];
        if(v->phase==MESSAGE_FAILED && p==v->base) {
            crypto_message_fault();osal_irq_restore(k);return UINT32_MAX;
        }
        if(v->phase!=MESSAGE_LIVE)continue;
        if(p==v->base) {t=v;break;}
    }
    if(!t){
        osal_irq_restore(k);int handled=0;
        uint32_t result=ws63_native_host_mp_kernel_free(pool,p,&handled);
        return handled?result:ws63_native_task_heap_free(pool,p);
    }
    if(pool!=m_aucSysMem0 || p!=t->base || crypto_message_prefix()!=t->prefix) {
        crypto_message_fault();(void)crypto_message_bump(&stats.rejected);
        osal_irq_restore(k);return UINT32_MAX; /* uncertain allocation retained */
    }
    uint32_t serial=t->serial;t->raw=t->base=NULL;t->phase=MESSAGE_FREEING;++stats.freeing;
    osal_irq_restore(k);
    uint32_t result=__real_LOS_MemFree(pool,p);
    k=osal_irq_lock();stats.last_free=result;
    if(t->serial!=serial || t->phase!=MESSAGE_FREEING)crypto_message_fault();
    else {
        --stats.freeing;
        if(result) {
            /* Quarantine only: never retry or infer that a failed free has
             * made this address reusable. No payload/header dereference. */
            t->base=p;t->phase=MESSAGE_FAILED;crypto_message_fault();(void)crypto_message_bump(&stats.free_failed);
        }
        else {t->phase=MESSAGE_FREED;(void)crypto_message_bump(&stats.freed);crypto_message_retired(t);}
    }
    osal_irq_restore(k);return result;
}
static message_handler crypto_message_handler(void *table,void **context)
{
#ifdef WS63_AUDIO_NATIVE_TEST
    *context=ws63_test_message_context(table);return ws63_test_message_handler(table);
#else
    *context=(void *)(uintptr_t)crypto_message_word((uint8_t *)table+16);
    return (message_handler)(uintptr_t)crypto_message_word((uint8_t *)table+12);
#endif
}
static message_exception crypto_message_exception(void)
{
#ifdef WS63_AUDIO_NATIVE_TEST
    return ws63_test_message_exception();
#else
    return (message_exception)(uintptr_t)crypto_message_word(g_fsm_main+24);
#endif
}
static __attribute__((noinline)) void crypto_message_dispatch(void *p,message_ticket *t)
{
    uint32_t serial=t?t->serial:0;void *context=NULL;
    void *table=fsm_find_tbl_by_id(crypto_message_word((uint8_t *)p+12));
    int result=0;
    if(table) {
        message_handler handler=crypto_message_handler(table,&context);
        if(handler) {if(t)(void)crypto_message_bump(&stats.handlers);result=handler(context,p);}
    }
    if(!table || result<0 || result>=3) {
        message_exception except=crypto_message_exception();
        if(t && (t->serial!=serial || t->phase!=MESSAGE_LIVE || crypto_message_prefix()!=t->prefix)) {
            /* A handler cannot surrender its allocation and then ask the
             * exception policy to read/free that recycled message again. */
            crypto_message_fault();
        } else if(except) {
            if(t)(void)crypto_message_bump(&stats.exceptions);
            except(p);
        } else crypto_message_fault(); /* same ownership, no invented free */
    } else if(result==0) {
        if(!t) dts_free(p);
        else if(t->serial!=serial || t->phase!=MESSAGE_LIVE || crypto_message_prefix()!=t->prefix) {
            /* Handler freed but returned framework-free, or changed allocator.
             * Never free a recycled address a second time. Fault stays sticky. */
            crypto_message_fault();
        } else {(void)crypto_message_bump(&stats.framework_free);dts_free(p);}
    } else if(t && t->phase==MESSAGE_LIVE)(void)crypto_message_bump(&stats.retained);
    if(t) {
        unsigned k=osal_irq_lock();
        if(t->serial!=serial || !t->active)crypto_message_fault();
        else {t->active=0;crypto_message_retired(t);}
        osal_irq_restore(k);
    }
}
/* Translation of pinned ROM0x13f510..13f562. Native dispatch, handler results,
 * exception policy, FIFO and dts_free are preserved. Only selected metadata
 * and fail-closed ownership guards differ; no application/PCM work here. */
int __wrap_fsm_common_msg_process(void)
{
    dts_disable_int();long tid=osal_get_current_tid();
    if(osal_in_interrupt() || tid<0 || stats.dispatching || stats.faults ||
       (stats.owner_tid!=-1 && stats.owner_tid!=tid)) {
        crypto_message_fault();(void)crypto_message_bump(&stats.rejected);dts_enable_int();return 0;
    }
    if(stats.owner_tid==-1){stats.owner_tid=tid;allocator_mode=crypto_message_prefix();allocator_known=1;}
    if(crypto_message_prefix()!=allocator_mode) {crypto_message_fault();dts_enable_int();return 0;}
    stats.dispatching=1;(void)crypto_message_bump(&stats.dispatch_calls);
    for(;;) {
        void *p=list_head(crypto_message_queue());
        if(!p){stats.dispatching=0;dts_enable_int();return 0;}
        if(!crypto_message_address(p)){crypto_message_fault();stats.dispatching=0;dts_enable_int();return 0;}
        int selected=crypto_message_selected(p) || crypto_message_find(p)!=NULL;
        message_ticket *t=crypto_message_enroll(p);
        if(selected && !t){stats.dispatching=0;dts_enable_int();return 0;}
        if(list_pop(crypto_message_queue())!=p){crypto_message_fault();stats.dispatching=0;dts_enable_int();return 0;}
        dts_enable_int();crypto_message_dispatch(p,t);dts_disable_int();
        /* Do not lose the next queued node following a custody failure. */
        if(stats.faults){stats.dispatching=0;dts_enable_int();return 0;}
    }
}
audio_result ws63_native_crypto_messages_quiescent(void)
{
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(osal_in_interrupt())r=AUDIO_E_CONTEXT;
    else if(stats.faults)r=AUDIO_E_RESOURCE;
    else if(stats.owner_tid==-1 || stats.dispatching || stats.pending || stats.freeing)r=AUDIO_E_BUSY;
    else {
        (void)crypto_message_bump(&stats.scans);
        void *q=crypto_message_queue(),*p=list_head(q),*tail=list_tail(q),*last=NULL;
        uint32_t count=list_size(q);stats.queue_count=count;stats.queue_selected=0;
        if((!count && (p || tail)) || (count && (!p || !tail)) || crypto_message_prefix()!=allocator_mode) {
            crypto_message_fault();r=AUDIO_E_RESOURCE;
        } else if(count>MESSAGE_SLOTS) {(void)crypto_message_bump(&stats.scan_incomplete);r=AUDIO_E_BUSY;}
        else {
            for(uint32_t i=0;i<count;i++) {
                if(!crypto_message_address(p)){crypto_message_fault();r=AUDIO_E_RESOURCE;break;}
                if(crypto_message_selected(p))++stats.queue_selected;
                last=p;p=crypto_message_next(p);
            }
            if(r==AUDIO_OK && (p || last!=tail)) {crypto_message_fault();r=AUDIO_E_RESOURCE;}
            if(r==AUDIO_OK && stats.queue_selected)r=AUDIO_E_BUSY;
        }
    }
    if(stats.faults && r==AUDIO_OK)r=AUDIO_E_RESOURCE;
    osal_irq_restore(k);return r;
}
void ws63_native_crypto_messages_get_stats(ws63_native_crypto_messages_stats *out)
{if(out){unsigned k=osal_irq_lock();*out=stats;osal_irq_restore(k);}}
