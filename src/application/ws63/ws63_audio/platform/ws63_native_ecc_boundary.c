#include "ws63_native_ecc_boundary.h"
#include "ws63_native_crypto_tasks.h"
#include "soc_osal.h"
#include <stddef.h>
#ifndef WS63_AUDIO_NATIVE_TEST
#include "los_config.h"
#ifdef LOSCFG_KERNEL_SMP
#error ECC native boundary requires the pinned single-core WS63
#endif
_Static_assert(sizeof(void *)==4 && sizeof(ws63_crypto_queue)==12,"Pinned ECC layout");
#endif
typedef void (*ecc_callback)(const void *,uint32_t,uint32_t);
extern volatile ws63_crypto_queue g_ecc_queue;
extern volatile uint8_t g_ecc_state;
extern void *volatile g_current_ke_task_data;
extern volatile uint32_t g_encrypt_key_exchange_tab[12];
extern void encrypt_set_ecc_task(const void *,const void *,uint32_t,ecc_callback);
extern void encrypt_start_ecc(void),encrypt_execute_ecc(void),encrypt_done_ecc(void);
extern void __real_encrypt_init_ext(void);
static ws63_native_ecc_boundary_stats stats={.owner_tid=-1};
static uint8_t initializing;
enum {COUNTER_FAULT=1,BINDING_FAULT=2,SHAPE_FAULT=4,CONTEXT_FAULT=8,REENTRY_FAULT=16};
static void ecc_bump(uint32_t *n)
{if(*n==UINT32_MAX)stats.faults|=COUNTER_FAULT;else ++*n;}
static int ecc_owner(void)
{return !osal_in_interrupt() && osal_get_current_tid()>=0 && osal_get_current_tid()==stats.owner_tid;}
static __attribute__((noinline)) int ecc_binding(int original)
{
    return g_encrypt_key_exchange_tab[6]==(uint32_t)(uintptr_t)&g_ecc_state &&
        g_encrypt_key_exchange_tab[7]==(uint32_t)(uintptr_t)&g_ecc_queue &&
        g_encrypt_key_exchange_tab[8]==(uint32_t)(original?(uintptr_t)encrypt_set_ecc_task:(uintptr_t)ws63_native_ecc_submit) &&
        g_encrypt_key_exchange_tab[9]==(uint32_t)(uintptr_t)encrypt_start_ecc &&
        g_encrypt_key_exchange_tab[10]==(uint32_t)(uintptr_t)encrypt_execute_ecc &&
        g_encrypt_key_exchange_tab[11]==(uint32_t)(original?(uintptr_t)encrypt_done_ecc:(uintptr_t)ws63_native_ecc_done);
}
static int ecc_empty(void)
{return !g_ecc_queue.count && !g_ecc_queue.first && !g_ecc_queue.last && !g_ecc_state && !g_current_ke_task_data;}
void __wrap_encrypt_init_ext(void)
{
    unsigned k=osal_irq_lock();
    if(osal_in_interrupt() || osal_get_current_tid()<0 || initializing || stats.producing || stats.completing ||
       stats.faults || !ecc_empty() || (stats.bound && (!ecc_owner() || !ecc_binding(0)))) {
        stats.faults|=REENTRY_FAULT;osal_irq_restore(k);return;
    }
    initializing=1;ecc_bump(&stats.init_calls);osal_irq_restore(k);
    __real_encrypt_init_ext(); /* original replaces only ECC start/execute with RAM functions */
    k=osal_irq_lock();
    if(stats.faults || !ecc_empty() || !(ecc_binding(1) || (stats.bound && ecc_binding(0))))stats.faults|=BINDING_FAULT;
    else {
        g_encrypt_key_exchange_tab[8]=(uint32_t)(uintptr_t)ws63_native_ecc_submit;
        g_encrypt_key_exchange_tab[11]=(uint32_t)(uintptr_t)ws63_native_ecc_done;
        if(!ecc_binding(0))stats.faults|=BINDING_FAULT;
        else {stats.bound=1;stats.owner_tid=osal_get_current_tid();ecc_bump(&stats.binds);}
    }
    initializing=0;osal_irq_restore(k);
}
void ws63_native_ecc_submit(const void *private_key,const void *public_key,uint32_t tag,ecc_callback callback)
{
    unsigned k=osal_irq_lock();
    if(!ecc_owner() || initializing || stats.faults || !stats.bound || !ecc_binding(0) ||
       stats.producing || !callback || stats.submissions==UINT32_MAX) {
        stats.faults|=CONTEXT_FAULT;osal_irq_restore(k);return;
    }
    ecc_bump(&stats.submissions);stats.producing=1;osal_irq_restore(k);
    /* Native private allocation, secure copies, queue publication and event
     * are unchanged. Native void return is NOT proof of allocation/free. */
    encrypt_set_ecc_task(private_key,public_key,tag,callback);
    k=osal_irq_lock();
    if(!stats.producing)stats.faults|=REENTRY_FAULT;
    else {stats.producing=0;ecc_bump(&stats.submit_returns);}
    osal_irq_restore(k);
}
void ws63_native_ecc_done(void)
{
    unsigned k=osal_irq_lock();
    if(!ecc_owner() || initializing || stats.faults || !stats.bound || !ecc_binding(0) ||
       stats.completing || stats.done_calls==UINT32_MAX) {
        stats.faults|=CONTEXT_FAULT;osal_irq_restore(k);return;
    }
    ecc_bump(&stats.done_calls);stats.completing=1;osal_irq_restore(k);
    /* Original pops BEFORE callback: keep this loan across callback, owner
     * message publication and dts_free return, even when the queue is empty. */
    encrypt_done_ecc();
    k=osal_irq_lock();
    if(!stats.completing)stats.faults|=REENTRY_FAULT;
    else {stats.completing=0;ecc_bump(&stats.done_returns);}
    osal_irq_restore(k);
}
static audio_result ecc_snapshot(int cold_allowed)
{
    if(osal_in_interrupt() || osal_get_current_tid()<0) {
        ecc_bump(&stats.context_errors);return AUDIO_E_CONTEXT;
    }
    ecc_bump(&stats.checks);
    uintptr_t first=(uintptr_t)g_ecc_queue.first,last=(uintptr_t)g_ecc_queue.last;
    stats.queue_count=g_ecc_queue.count;stats.state=g_ecc_state;
    stats.scratch=g_current_ke_task_data!=NULL;
    if(stats.queue_count>stats.max_queued)stats.max_queued=stats.queue_count;
    stats.table_bound=stats.bound && ecc_binding(0);
    if(stats.bound && !stats.table_bound)stats.faults|=BINDING_FAULT;
    if((first&3u) || (last&3u) || ((uintptr_t)g_current_ke_task_data&3u) ||
       (!stats.queue_count && (first || last)) || (stats.queue_count && (!first || !last)) ||
       (stats.queue_count==1 && first!=last) || (stats.queue_count>1 && first==last) || stats.state>1)
        stats.faults|=SHAPE_FAULT;
    if(stats.faults)return AUDIO_E_RESOURCE;
    if(initializing || stats.producing || stats.completing || stats.queue_count || stats.state || stats.scratch ||
       (!stats.bound && !cold_allowed)) {ecc_bump(&stats.busy);return AUDIO_E_BUSY;}
    ecc_bump(&stats.quiet);return AUDIO_OK;
}
audio_result ws63_native_ecc_quiescent(void)
{unsigned k=osal_irq_lock();audio_result r=ecc_snapshot(0);osal_irq_restore(k);return r;}
audio_result ws63_native_ecc_lifecycle_ready(int cold_allowed)
{unsigned k=osal_irq_lock();audio_result r=ecc_snapshot(cold_allowed!=0);osal_irq_restore(k);return r;}
void ws63_native_ecc_boundary_get_stats(ws63_native_ecc_boundary_stats *out)
{if(out){unsigned k=osal_irq_lock();*out=stats;osal_irq_restore(k);}}
