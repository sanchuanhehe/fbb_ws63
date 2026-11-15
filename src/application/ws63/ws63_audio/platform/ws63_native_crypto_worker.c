#include "ws63_native_crypto_worker.h"
#include "soc_osal.h"
#include <stddef.h>
#include <stdint.h>
#ifndef WS63_AUDIO_NATIVE_TEST
#include "los_config.h"
#ifdef LOSCFG_KERNEL_SMP
#error Crypto worker identity/delete exclusion is verified only for single-core WS63
#endif
#endif

typedef void (*crypto_entry)(void *);
extern void *native_dts_task_create(const char *,crypto_entry,uint32_t,uint32_t);
extern void native_dts_task_destroy(void *);
extern void __wrap_bt_crypto_thread_handle(void *);
extern void *g_btc_crypto_task;
extern uint8_t g_btc_crypto_task_exist,g_btc_crypto_task_need_delete;
extern uint8_t *g_osTaskCBArray,*m_aucSysMem0;
extern uint32_t g_taskMaxNum;
extern uint32_t LOS_TaskDelete(uint32_t),LOS_MemFree(void *,void *);
#ifndef WS63_AUDIO_NATIVE_TEST
_Static_assert(sizeof(void *)==4 && sizeof(crypto_entry)==4,"Pinned RV32 worker ABI");
#endif
/* Native osal_task contains one RV32 task-ID word. Kernel fields below are
 * mandatory saved-ELF audit witnesses, not sizeof an unverified kernel header.
 * Metadata remains private even if the ROM reaper clears its globals on error. */
static struct {void *handle;uint32_t tid;uint8_t creating,deleting;} worker;
static ws63_native_crypto_worker_stats stats={.owner_tid=-1};
static void fault(void) {if(stats.faults!=UINT32_MAX)++stats.faults;}
static int context(void)
{
    long tid=osal_get_current_tid();
    if(osal_in_interrupt() || tid<0 || (stats.owner_tid!=-1 && stats.owner_tid!=tid)) {
        fault();return 0;
    }
    return 1;
}
static int bump(uint32_t *v)
{if(*v==UINT32_MAX){fault();return 0;}++*v;return 1;}
static uint32_t word(const void *p) {return *(const volatile uint32_t *)p;}
static uint16_t half(const void *p) {return *(const volatile uint16_t *)p;}
/* Scheduler locked by caller: a detached slot cannot be reused between this
 * bounded identity read and deletion. No task names, stacks or keys are read. */
static __attribute__((noinline)) int ws63_crypto_worker_identity(uint32_t tid)
{
    uintptr_t base=(uintptr_t)g_osTaskCBArray;
    if(!g_taskMaxNum || g_taskMaxNum>128u || tid>=g_taskMaxNum || (base&3u) ||
       tid==(uint32_t)osal_get_current_tid())return -1;
#ifndef WS63_AUDIO_NATIVE_TEST
    if(base<0xa00000u || base>0xb00000u || (size_t)g_taskMaxNum*108u>0xb00000u-base)return -1;
#else
    if(!base)return -1;
#endif
    const uint8_t *task=(const uint8_t *)(base+(uintptr_t)tid*108u);
    if(word(task+20)!=tid)return -1;
    if(half(task+4)&1u)return 0; /* actual UNUSED under scheduler lock */
    /* Native OSAL creates DETACHED (bit0), never SYSTEM (bit1). A joinable
     * task can become a zombie on successful delete and is not this owner. */
    if((word(task+8)&3u)!=1u || word(task+24)!=(uint32_t)(uintptr_t)__wrap_bt_crypto_thread_handle)return -1;
    return 1;
}
void *dts_task_create(const char *name,crypto_entry entry,uint32_t depth,uint32_t priority)
{
    if(entry!=__wrap_bt_crypto_thread_handle)
        return native_dts_task_create(name,entry,depth,priority);
    unsigned k=osal_irq_lock();
    if(!context() || stats.faults || stats.pending || worker.creating || worker.deleting ||
       g_btc_crypto_task || g_btc_crypto_task_exist || g_btc_crypto_task_need_delete ||
       stats.serial==UINT32_MAX) {
        fault();(void)bump(&stats.rejected);osal_irq_restore(k);return NULL;
    }
    if(stats.owner_tid==-1)stats.owner_tid=osal_get_current_tid();
    if(!bump(&stats.requested) || !bump(&stats.serial)) {osal_irq_restore(k);return NULL;}
    worker.creating=1;stats.pending=1;uint32_t serial=stats.serial;osal_irq_restore(k);
    void *handle=native_dts_task_create(name,entry,depth,priority);
    k=osal_irq_lock();
    if(!worker.creating || stats.serial!=serial)fault();
    if(handle) {
        worker.handle=handle;worker.tid=word(handle);(void)bump(&stats.allocated);
    } else {(void)bump(&stats.create_failed);stats.pending=0;}
    worker.creating=0;osal_irq_restore(k);return handle;
}
void dts_task_destroy(void *handle)
{
    unsigned k=osal_irq_lock();
    int selected=handle && (handle==worker.handle || handle==g_btc_crypto_task);
    if(!selected) {osal_irq_restore(k);native_dts_task_destroy(handle);return;}
    if(!context() || stats.faults || !stats.pending || worker.creating || worker.deleting ||
       handle!=worker.handle || handle!=g_btc_crypto_task ||
       g_btc_crypto_task_exist!=1 || g_btc_crypto_task_need_delete!=1) {
        fault();osal_irq_restore(k);return; /* uncertain task/handle remains owned */
    }
    worker.deleting=1;uint32_t tid=worker.tid,serial=stats.serial;osal_irq_restore(k);
    /* Preserve scheduling outside metadata locks. Lock task scheduling across
     * identity/delete/free so an UNUSED task ID cannot become another task.
     * Never destroy the current task; native Controller performs the reap. */
    osal_kthread_lock();
    int live=ws63_crypto_worker_identity(tid);uint32_t result=UINT32_MAX;
    if(live==1)result=LOS_TaskDelete(tid);
    k=osal_irq_lock();
    int valid=worker.deleting && stats.serial==serial && worker.handle==handle;
    if(!valid || live<0 || (live==1 && result)) {
        stats.last_delete=result;fault();worker.deleting=0;osal_irq_restore(k);
        osal_kthread_unlock();return;
    }
    stats.last_delete=live==0?0x0200020au:result;
    if(live==0)(void)bump(&stats.already_gone);else (void)bump(&stats.deleted);
    /* Detach address before native free, but keep debt until its actual return.
     * No dereference of the handle after LOS_MemFree, including failure paths. */
    worker.handle=NULL;osal_irq_restore(k);
    uint32_t freed=LOS_MemFree(m_aucSysMem0,handle);
    k=osal_irq_lock();stats.last_free=freed;
    if(freed) {worker.handle=handle;fault();} /* failure retains allocation */
    else {(void)bump(&stats.freed);stats.pending=0;}
    worker.deleting=0;osal_irq_restore(k);osal_kthread_unlock();
}
audio_result ws63_native_crypto_worker_quiescent(void)
{
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(osal_in_interrupt())r=AUDIO_E_CONTEXT;
    else if(stats.faults)r=AUDIO_E_RESOURCE;
    else if(stats.pending || worker.creating || worker.deleting || worker.handle ||
            g_btc_crypto_task || g_btc_crypto_task_exist || g_btc_crypto_task_need_delete)r=AUDIO_E_BUSY;
    osal_irq_restore(k);return r;
}
void ws63_native_crypto_worker_get_stats(ws63_native_crypto_worker_stats *out)
{
    if(!out)return;
    unsigned k=osal_irq_lock();*out=stats;osal_irq_restore(k);
}
