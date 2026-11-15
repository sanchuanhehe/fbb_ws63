#include "ws63_native_aes_quiet.h"
#include "ws63_native_crypto_tasks.h"
#include "soc_osal.h"
#include <stddef.h>
#ifdef WS63_AUDIO_AES_TASK_CUSTODY
#include "ws63_native_aes_tasks.h"
#endif
#ifndef WS63_AUDIO_NATIVE_TEST
#include "los_config.h"
#ifdef LOSCFG_KERNEL_SMP
#error Native AES snapshot requires the pinned single-core WS63
#endif
_Static_assert(sizeof(void *)==4 && sizeof(ws63_crypto_queue)==12,"Pinned native AES layout");
#endif
extern volatile ws63_crypto_queue g_aes_queue;
extern volatile uint8_t g_aes_state;
extern volatile uint32_t g_ble_isr_process_tbl[25],g_encrypt_key_deriv_tab[12];
extern void encrypt_set_aes_task(void),encrypt_start_aes(void),encrypt_done_aes(void);
enum {BINDING_FAULT=1,QUEUE_FAULT=2,STATE_FAULT=4,COUNTER_FAULT=8};
static ws63_native_aes_quiet_stats stats;
static void bump(uint32_t *n)
{if(*n==UINT32_MAX)stats.faults|=COUNTER_FAULT;else ++*n;}
audio_result ws63_native_aes_quiescent(void)
{
    unsigned key=osal_irq_lock();audio_result result=AUDIO_E_BUSY;
    if(osal_in_interrupt() || osal_get_current_tid()<0) {
        bump(&stats.context_errors);result=AUDIO_E_CONTEXT;
    } else {
        bump(&stats.checks);
        /* No queue traversal, pointer dereference or engine register access.
         * The native AES interrupt still owns its callback and free path. */
        uintptr_t first=(uintptr_t)g_aes_queue.first,last=(uintptr_t)g_aes_queue.last;
        stats.queue_count=g_aes_queue.count;stats.state=g_aes_state;
        if(stats.queue_count>stats.max_queued)stats.max_queued=stats.queue_count;
        uint32_t callback=g_ble_isr_process_tbl[13];
#ifdef WS63_AUDIO_AES_TASK_CUSTODY
        int mode=ws63_native_aes_tasks_binding_mode();
        stats.callback_bound=mode && callback==(uint32_t)(mode==1?(uintptr_t)ws63_native_aes_irq:(uintptr_t)encrypt_done_aes);
#else
        stats.callback_bound=callback==(uint32_t)(uintptr_t)encrypt_done_aes;
#endif
        stats.table_bound=g_encrypt_key_deriv_tab[6]==(uint32_t)(uintptr_t)&g_aes_state &&
            g_encrypt_key_deriv_tab[7]==(uint32_t)(uintptr_t)&g_aes_queue &&
#ifdef WS63_AUDIO_AES_TASK_CUSTODY
            mode && g_encrypt_key_deriv_tab[8]==(uint32_t)(mode==1?(uintptr_t)ws63_native_aes_submit:(uintptr_t)encrypt_set_aes_task) &&
#else
            g_encrypt_key_deriv_tab[8]==(uint32_t)(uintptr_t)encrypt_set_aes_task &&
#endif
            g_encrypt_key_deriv_tab[9]==(uint32_t)(uintptr_t)encrypt_start_aes &&
            !g_encrypt_key_deriv_tab[10] && !g_encrypt_key_deriv_tab[11];
        if(!callback) {bump(&stats.uninitialized);bump(&stats.busy);}
        else {
            if(!stats.callback_bound || !stats.table_bound)stats.faults|=BINDING_FAULT;
            if((first&3u) || (last&3u) ||
                (!stats.queue_count && (first || last)) ||
                (stats.queue_count && (!first || !last)) ||
                (stats.queue_count==1 && first!=last) ||
                (stats.queue_count>1 && first==last))stats.faults|=QUEUE_FAULT;
            if(stats.state>1)stats.faults|=STATE_FAULT;
            if(stats.faults) {bump(&stats.invalid);result=AUDIO_E_RESOURCE;}
            else if(stats.queue_count || stats.state)bump(&stats.busy);
            else {bump(&stats.quiet);result=AUDIO_OK;}
        }
        /* Saturation or an earlier fault must never become quiet when a
         * later snapshot happens to be empty or uninitialized. */
        if(stats.faults)result=AUDIO_E_RESOURCE;
    }
    osal_irq_restore(key);return result;
}
void ws63_native_aes_quiet_get_stats(ws63_native_aes_quiet_stats *out)
{
    if(!out)return;
    unsigned key=osal_irq_lock();*out=stats;osal_irq_restore(key);
}
