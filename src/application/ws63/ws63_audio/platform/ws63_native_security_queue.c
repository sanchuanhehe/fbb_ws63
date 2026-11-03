#include "ws63_native_security_queue.h"
#include "soc_osal.h"
#include <stddef.h>
#define SLOTS 20u
#define TOKEN_MAX (UINT32_MAX >> 5)
extern void *g_gle_fsminst;
extern void gle_fsm_free_arg(void *,uint32_t,void *);
#define EVENT(name) extern void name(void *,uint32_t,void *)
EVENT(gle_sm_pairing_start_core);
EVENT(gle_sm_pairing_remove_core);
EVENT(gle_sm_pairing_remove_all_core);
EVENT(gle_sm_set_all_unpaired_core);
EVENT(gle_sm_recover_key_core);
EVENT(gle_sm_cmd_enable_encryption);
EVENT(gle_sm_cmd_encrypt_param_req_reply);
EVENT(gle_sm_cmd_encrypt_param_req_negative_reply);
EVENT(gle_sm_cmd_read_support_crypto_algo);
EVENT(gle_sm_timer_rtx);
#undef EVENT
extern void __real_fsm_event_func_external(void *,ws63_security_event,ws63_security_event,void *,uint32_t);
static const ws63_security_event selected[] = {
    gle_sm_pairing_start_core,gle_sm_pairing_remove_core,gle_sm_pairing_remove_all_core,
    gle_sm_set_all_unpaired_core,gle_sm_recover_key_core,gle_sm_cmd_enable_encryption,
    gle_sm_cmd_encrypt_param_req_reply,gle_sm_cmd_encrypt_param_req_negative_reply,
    gle_sm_cmd_read_support_crypto_algo,gle_sm_timer_rtx
};
typedef struct {
    void *instance,*argument;
    ws63_security_event run,cleanup;
    uint32_t token;
    uint8_t used,sending,executing,finished;
} ticket;
static ticket tickets[SLOTS];
static ws63_native_security_queue_stats stats;
static uint32_t serial;
static ticket *security_find(uintptr_t token)
{
    unsigned slot=(unsigned)(token&31u);
    if(!token || token>UINT32_MAX || slot>=SLOTS)return NULL;
    ticket *t=&tickets[slot];
    return t->used && t->token==(uint32_t)token?t:NULL;
}
static void security_release(ticket *t)
{
    if(t->finished && !t->sending && !t->executing) {
        t->argument=NULL;t->run=t->cleanup=NULL;t->instance=NULL;t->used=0;--stats.pending;
    }
}
static void security_finish(void *instance,uint32_t event,void *arg,int cancel)
{
    unsigned k=osal_irq_lock();ticket *t=security_find((uintptr_t)arg);
    if(!t || t->finished || t->executing) {
        ++stats.stale;++stats.failures;osal_irq_restore(k);return;
    }
    if(osal_in_interrupt() || (!cancel && instance!=t->instance) ||
       (cancel && instance && instance!=t->instance) ||
       (!cancel && stats.consumer_tid && stats.consumer_tid!=osal_get_current_tid())) {
        ++stats.failures;osal_irq_restore(k);return; /* retain ownership; never claim drained */
    }
    if(!cancel && !stats.consumer_tid)stats.consumer_tid=osal_get_current_tid();
    t->executing=1;
    /* Native cancellation passes NULL: queue shutdown event204, dispatcher
     * unavailable event221, or the original event after instance removal. */
    ws63_security_event fn=cancel?t->cleanup:t->run;void *payload=t->argument;
    osal_irq_restore(k);
    /* Preserve native run/cancel and event ordering. Only native handler owns
     * freeing/transferring payload; this adapter never reads keys or peers.
     * A handler can preempt its producer or synchronously post another command. */
    fn(instance,event,payload);
    k=osal_irq_lock();t->executing=0;t->finished=1;
    if(cancel)++stats.cancelled;else ++stats.executed;
    security_release(t);osal_irq_restore(k);
}
static void security_execute(void *i,uint32_t e,void *a) { security_finish(i,e,a,0); }
static void security_cancel(void *i,uint32_t e,void *a) { security_finish(i,e,a,1); }
int ws63_native_security_queue_post(void *i,ws63_security_event run,ws63_security_event cleanup,void *arg,uint32_t flag)
{
    unsigned n=0;for(;n<sizeof(selected)/sizeof(selected[0]);++n)if(run==selected[n])break;
    if(n==sizeof(selected)/sizeof(selected[0]))return 0;
    unsigned k=osal_irq_lock();
    int valid=!osal_in_interrupt() && i && i==g_gle_fsminst && cleanup==gle_fsm_free_arg && flag==1;
    if(!valid)++stats.failures;
    unsigned slot=0;while(slot<SLOTS && tickets[slot].used)++slot;
    if(slot==SLOTS || serial==TOKEN_MAX) {
        ++stats.rejected;++stats.failures;osal_irq_restore(k);
        /* Only the audited cancellation ABI permits disposal. Invalid/IRQ
         * requests remain quarantined by the sticky failure; no guessed free. */
        if(valid)cleanup(NULL,221,arg);
        return 1;
    }
    ticket *t=&tickets[slot];
    *t=(ticket){.instance=i,.argument=arg,.run=run,.cleanup=cleanup,
        .token=(++serial<<5)|slot,.used=1,.sending=1};
    ++stats.pending;if(stats.pending>stats.high)stats.high=stats.pending;
    if(!valid) { t->sending=0;osal_irq_restore(k);return 1; }
    long tid=osal_get_current_tid();
    if(!stats.producer_tid)stats.producer_tid=tid;
    else if(stats.producer_tid!=tid)stats.producer_tid=-1;
    ++stats.submitted;uintptr_t token=t->token;osal_irq_restore(k);
    __real_fsm_event_func_external(i,security_execute,security_cancel,(void *)token,flag);
    k=osal_irq_lock();t->sending=0;security_release(t);osal_irq_restore(k);return 1;
}
audio_result ws63_native_security_queue_quiescent(void)
{
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(osal_in_interrupt() || (stats.consumer_tid && stats.consumer_tid!=osal_get_current_tid()))r=AUDIO_E_CONTEXT;
    else if(stats.failures)r=AUDIO_E_RESOURCE;
    else if(stats.pending)r=AUDIO_E_BUSY;
    osal_irq_restore(k);return r;
}
void ws63_native_security_queue_get_stats(ws63_native_security_queue_stats *out)
{
    if(!out)return;
    unsigned k=osal_irq_lock();*out=stats;osal_irq_restore(k);
}
