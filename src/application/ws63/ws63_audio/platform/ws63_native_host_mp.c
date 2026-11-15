#include "ws63_native_host_mp.h"
#include "soc_osal.h"
#include <stddef.h>
#ifndef WS63_AUDIO_NATIVE_TEST
#include "los_config.h"
#ifdef LOSCFG_KERNEL_SMP
#error Host MP custody requires the pinned single-core WS63
#endif
_Static_assert(sizeof(void *)==4,"Pinned Host MP ABI");
#endif
extern uint8_t *volatile s_pubkey_mpint_par,*volatile s_pubkey_proj_par,*volatile s_pubkey_affine_par;
extern volatile uint8_t g_ecdh_ecc_calc_state;
extern volatile uint32_t g_bth_global_heap_statistic_enable;
extern uint8_t *m_aucSysMem0;
extern void __real_mp_var_init(void),__real_mp_var_free(void);
extern uint32_t __real_LOS_MemFree(void *,void *);
enum {MP_IDLE,MP_CREATING,MP_LIVE,MP_FREEING,MP_KERNEL,MP_KERNEL_OK,MP_FAILED};
enum {MP_COUNTER=1,MP_CONTEXT=2,MP_SHAPE=4,MP_REENTRY=8,MP_ALLOCATOR=16,MP_RELEASE=32};
static ws63_native_host_mp_stats stats={.owner_tid=-1};
/* Metadata for the one native shared workspace; IRQ protected, never reset
 * while borrowed. A failed kernel address is quarantined, never dereferenced. */
static void *raw,*base;
static uintptr_t kernel_key;
static uint8_t mp_prefix(void) {return g_bth_global_heap_statistic_enable==1?4u:0u;}
static int mp_task(void) {return !osal_in_interrupt() && osal_get_current_tid()>=0;}
static int mp_owner(void) {return mp_task() && osal_get_current_tid()==stats.owner_tid;}
static void mp_bump(uint32_t *p) {if(*p==UINT32_MAX)stats.faults|=MP_COUNTER;else ++*p;}
static int mp_views(void)
{
    return raw && s_pubkey_mpint_par==raw &&
        (uintptr_t)s_pubkey_proj_par==(uintptr_t)raw+1472u &&
        (uintptr_t)s_pubkey_affine_par==(uintptr_t)raw+2240u;
}
/* These native void calls have no safe rejection result: returning without
 * init would make their caller dereference absent/foreign scratch. Preserve
 * safety on unsupported reentry instead of pretending init succeeded. This
 * fatal boundary is not graceful recovery or a new protocol success path. */
static __attribute__((noreturn,noinline)) void mp_fatal(void)
{
    osal_panic("%s:%d %s",__func__,__LINE__,"Host MP ownership");
    for(;;) { }
}
void __wrap_mp_var_init(void)
{
    unsigned k=osal_irq_lock();
    if(!mp_task() || stats.faults || stats.pending || stats.phase!=MP_IDLE || raw || base || kernel_key ||
       s_pubkey_mpint_par || g_ecdh_ecc_calc_state>2 || stats.serial==UINT32_MAX) {
        stats.faults|=mp_task()?MP_REENTRY:MP_CONTEXT;osal_irq_restore(k);mp_fatal();
    }
    stats.owner_tid=osal_get_current_tid();++stats.serial;mp_bump(&stats.init_calls);
    stats.pending=1;stats.phase=MP_CREATING;stats.prefix=mp_prefix();osal_irq_restore(k);
    __real_mp_var_init(); /* original 2368B allocation and native view setup */
    k=osal_irq_lock();raw=s_pubkey_mpint_par;
    if(!mp_owner() || stats.phase!=MP_CREATING || !stats.pending || !raw ||
       ((uintptr_t)raw&3u) || (uintptr_t)raw<stats.prefix || (uintptr_t)raw>UINTPTR_MAX-2240u ||
       stats.prefix!=mp_prefix() || !mp_views()) {
        stats.faults|=MP_SHAPE;stats.phase=MP_FAILED;osal_irq_restore(k);mp_fatal();
    }
    base=(void *)((uintptr_t)raw-stats.prefix);stats.phase=MP_LIVE;
    mp_bump(&stats.allocated);mp_bump(&stats.init_returns);osal_irq_restore(k);
}
void __wrap_mp_var_free(void)
{
    unsigned k=osal_irq_lock();
    if(!mp_owner() || stats.faults || stats.phase!=MP_LIVE || !stats.pending || !base ||
       stats.prefix!=mp_prefix() || !mp_views()) {
        stats.faults|=MP_RELEASE;osal_irq_restore(k);mp_fatal();
    }
    stats.phase=MP_FREEING;mp_bump(&stats.free_calls);osal_irq_restore(k);
    __real_mp_var_free(); /* void, and clears base even if kernel free fails */
    k=osal_irq_lock();mp_bump(&stats.free_returns);
    if(!mp_owner() || stats.faults || stats.phase!=MP_KERNEL_OK || base || kernel_key ||
       s_pubkey_mpint_par || stats.prefix!=mp_prefix()) {
        stats.faults|=MP_RELEASE;stats.phase=MP_FAILED;
        /* Do not retry, clear ownership, or call the native void return success. */
    } else {
        raw=NULL;stats.pending=0;stats.phase=MP_IDLE;mp_bump(&stats.retired);
    }
    osal_irq_restore(k);
}
uint32_t ws63_native_host_mp_kernel_free(void *pool,void *p,int *handled)
{
    if(!handled)return UINT32_MAX;
    unsigned k=osal_irq_lock();*handled=0;
    int expected_call=stats.phase==MP_FREEING && mp_owner();
    if(!stats.pending || (!expected_call && (!p || (p!=base && (uintptr_t)p!=kernel_key && p!=raw)))) {
        osal_irq_restore(k);return 0;
    }
    *handled=1;
    if(!mp_owner() || stats.faults || stats.phase!=MP_FREEING || !base || p!=base ||
       pool!=m_aucSysMem0 || stats.prefix!=mp_prefix() || !mp_views()) {
        stats.faults|=MP_ALLOCATOR;osal_irq_restore(k);return UINT32_MAX;
    }
    uint32_t serial=stats.serial;kernel_key=(uintptr_t)p;base=NULL;raw=NULL;stats.phase=MP_KERNEL;
    mp_bump(&stats.kernel_calls);osal_irq_restore(k);
    uint32_t result=__real_LOS_MemFree(pool,p);
    k=osal_irq_lock();stats.last_kernel=result;
    if(stats.serial!=serial || stats.phase!=MP_KERNEL || kernel_key!=(uintptr_t)p || base || raw) {
        stats.faults|=MP_RELEASE;stats.phase=MP_FAILED;
    } else if(result) {
        base=p;kernel_key=0;stats.phase=MP_FAILED;stats.faults|=MP_RELEASE;mp_bump(&stats.kernel_failed);
    } else {
        kernel_key=0;stats.phase=MP_KERNEL_OK;mp_bump(&stats.kernel_freed);
    }
    osal_irq_restore(k);return result;
}
audio_result ws63_native_host_mp_quiescent(void)
{
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    mp_bump(&stats.checks);stats.cache_state=g_ecdh_ecc_calc_state;
    if(!mp_task())r=AUDIO_E_CONTEXT;
    else if(stats.faults)r=AUDIO_E_RESOURCE;
    else if(stats.cache_state>2) {stats.faults|=MP_SHAPE;r=AUDIO_E_RESOURCE;}
    else if(stats.pending || stats.phase!=MP_IDLE || raw || base || kernel_key || s_pubkey_mpint_par || stats.cache_state==1) {
        mp_bump(&stats.busy);r=AUDIO_E_BUSY;
    }
    if(stats.faults && r==AUDIO_OK)r=AUDIO_E_RESOURCE;
    osal_irq_restore(k);return r;
}
void ws63_native_host_mp_get_stats(ws63_native_host_mp_stats *out)
{if(out){unsigned k=osal_irq_lock();*out=stats;osal_irq_restore(k);}}
