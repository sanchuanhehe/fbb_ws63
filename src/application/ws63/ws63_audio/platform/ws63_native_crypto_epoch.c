#include "ws63_native_crypto_epoch.h"
#include "ws63_native_crypto_tasks.h"
#include "ws63_native_aes_tasks.h"
#include "ws63_native_aes_quiet.h"
#include "ws63_native_crypto_worker.h"
#include "ws63_native_crypto_messages.h"
#include "ws63_native_task_heap.h"
#include "ws63_native_ecc_boundary.h"
#include "ws63_native_host_mp.h"
#include "soc_osal.h"
#include <stddef.h>
extern void lm_gle_acb_retrieve_sk(const void *,uint32_t,uint32_t);
extern int ws63_native_llcp_parent_alive(uint16_t,uint32_t);
enum { EPOCH_EMPTY,EPOCH_OPEN,EPOCH_CLOSING,EPOCH_RETIRED };
/* Pinned lm_gle_acb_set_sk_hash_task: lui s1,0x500; or s1,s1,acb.
 * 0x500 <<12 is0x00500000, NOT0x05000000. Callback identity is also required. */
#define PARENT_KDF_TAG 0x00500000u
static ws63_native_crypto_epoch_stats stats={.owner_tid=-1};
static void epoch_fault(void) {if(stats.faults!=UINT32_MAX)++stats.faults;}
static int epoch_bump(uint32_t *n)
{if(*n==UINT32_MAX){epoch_fault();return 0;}++*n;return 1;}
static int epoch_owner(void)
{return !osal_in_interrupt() && osal_get_current_tid()>=0 && (stats.owner_tid==-1 || stats.owner_tid==osal_get_current_tid());}
static int epoch_identity(uint16_t acb,uint32_t generation)
{return generation && stats.phase && stats.acb==acb && stats.generation==generation;}
static int epoch_current(uint32_t tag,uint32_t generation)
{
    if(!generation)return 1; /* original nonparent native consumer */
    return !stats.faults && stats.phase==EPOCH_OPEN && tag==(PARENT_KDF_TAG|stats.acb) &&
        generation==stats.generation && ws63_native_llcp_parent_alive((uint16_t)stats.acb,generation);
}
audio_result ws63_crypto_epoch_bind(uint16_t acb,uint32_t generation)
{
    if(!generation || acb==UINT16_MAX)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!epoch_owner())r=AUDIO_E_CONTEXT;
    else if(stats.faults || stats.unscoped)r=AUDIO_E_RESOURCE;
    else if(stats.phase)r=AUDIO_E_STATE; /* including retired: no unsafe reopen */
    else if(!ws63_native_llcp_parent_alive(acb,generation))r=AUDIO_E_STALE;
    else {
        stats.owner_tid=osal_get_current_tid();stats.acb=acb;stats.generation=generation;
        stats.phase=EPOCH_OPEN;if(!epoch_bump(&stats.binds))r=AUDIO_E_RESOURCE;
    }
    osal_irq_restore(k);return r;
}
audio_result ws63_crypto_epoch_close(uint16_t acb,uint32_t generation)
{
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!epoch_owner())r=AUDIO_E_CONTEXT;
    else if(!epoch_identity(acb,generation))r=AUDIO_E_STALE;
    else if(stats.faults)r=AUDIO_E_RESOURCE;
    else if(stats.phase==EPOCH_OPEN) {
        if(ws63_native_llcp_parent_alive(acb,generation))r=AUDIO_E_BUSY;
        else {stats.phase=EPOCH_CLOSING;if(!epoch_bump(&stats.closed))r=AUDIO_E_RESOURCE;}
    }
    osal_irq_restore(k);return r;
}
audio_result ws63_crypto_epoch_admit(uint32_t tag,uintptr_t callback,uint32_t *generation)
{
    if(!generation)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;*generation=0;
    int parent_callback=callback==(uintptr_t)lm_gle_acb_retrieve_sk;
    if(parent_callback && (tag&0xffff0000u)!=PARENT_KDF_TAG) {epoch_fault();r=AUDIO_E_DATA;}
    else if(parent_callback && !stats.phase) {
        /* Preserve pre-arm native behavior, but do not later claim this work
         * had a generation: bind fails explicitly after any such submission. */
        if(!epoch_bump(&stats.unscoped))r=AUDIO_E_RESOURCE;
    } else if(parent_callback && (uint16_t)tag!=stats.acb) {
        if(!epoch_bump(&stats.foreign))r=AUDIO_E_RESOURCE; /* no ownership claim */
    } else if(parent_callback) {
        if(!epoch_current(tag,stats.generation)) {
            (void)epoch_bump(&stats.denied);r=stats.faults?AUDIO_E_RESOURCE:AUDIO_E_CANCELLED;
        } else if(!epoch_bump(&stats.admitted))r=AUDIO_E_RESOURCE;
        else *generation=stats.generation;
    }
    /* A tag without this exact callback is not assigned invented parent
     * identity. Other native consumers retain original behavior. */
    osal_irq_restore(k);return r;
}
int ws63_crypto_epoch_current(uint32_t tag,uint32_t generation)
{unsigned k=osal_irq_lock();int ok=epoch_current(tag,generation);osal_irq_restore(k);return ok;}
int ws63_crypto_epoch_callback(uint32_t tag,uint32_t generation)
{
    unsigned k=osal_irq_lock();int ok=epoch_current(tag,generation);
    if(generation && !epoch_bump(ok?&stats.callbacks:&stats.callback_blocked))ok=0;
    osal_irq_restore(k);return ok;
}
audio_result ws63_crypto_epoch_retire(uint16_t acb,uint32_t generation)
{
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!epoch_owner())r=AUDIO_E_CONTEXT;
    else if(!epoch_identity(acb,generation))r=AUDIO_E_STALE;
    else if(stats.faults)r=AUDIO_E_RESOURCE;
    else if(stats.phase==EPOCH_RETIRED)r=AUDIO_OK;
    else if(stats.phase!=EPOCH_CLOSING || ws63_native_llcp_parent_alive(acb,generation))r=AUDIO_E_BUSY;
    else {
        r=ws63_native_crypto_tasks_quiescent();
        if(r==AUDIO_OK)r=ws63_native_aes_tasks_quiescent();
        if(r==AUDIO_OK)r=ws63_native_aes_quiescent();
        if(r==AUDIO_OK)r=ws63_native_crypto_worker_quiescent();
        if(r==AUDIO_OK)r=ws63_native_crypto_messages_quiescent();
        if(r==AUDIO_OK)r=ws63_native_task_heap_quiescent();
        if(r==AUDIO_OK)r=ws63_native_ecc_quiescent();
        if(r==AUDIO_OK)r=ws63_native_host_mp_quiescent();
        if(r==AUDIO_OK){stats.phase=EPOCH_RETIRED;if(!epoch_bump(&stats.retired))r=AUDIO_E_RESOURCE;}
    }
    osal_irq_restore(k);return r;
}
void ws63_native_crypto_epoch_get_stats(ws63_native_crypto_epoch_stats *out)
{if(out){unsigned k=osal_irq_lock();*out=stats;osal_irq_restore(k);}}
