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
static ws63_native_security_queue_stats stats,event_stats;
extern void *hci_fsminst;
extern void fsm_free(void *,uint32_t,void *);
extern void hci_tl_gle_recv_event_proc(void *,uint32_t,void *);
extern void __real_fsm_event_func_internal(void *,ws63_security_event,ws63_security_event,void *,uint32_t);
/* Same20 metadata slots, not another native/PCM queue. used1=SM,2=HCI event.
 * Native internal list is dynamically allocated:20 is OUR bound, not its ABI. */
static ws63_native_security_queue_stats *queue_stats(unsigned kind)
{ return kind==2?&event_stats:&stats; }
static uint32_t event_u32(const uint8_t *p)
{ return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
static int hci_event_envelope(const uint8_t *p)
{
    if(!p)return 0;
    /* Pinned native12B envelope: opaque transport +0, copied bytes +4, end +8.
     * Only non-key bounds metadata; original handler validates event contents. */
    uint32_t begin=event_u32(p+4),end=event_u32(p+8);
    return begin && end>=begin && end-begin<=UINT16_MAX;
}
static __attribute__((noinline)) void hci_event_dispose(uint32_t event,void *argument)
{
    /* Pinned native NULL-instance branch frees BOTH copied bytes and envelope.
     * fsm_free alone frees only envelope. Never execute protocol work here. */
    hci_tl_gle_recv_event_proc(NULL,event,argument);
}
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
        t->argument=NULL;t->run=t->cleanup=NULL;t->instance=NULL;--queue_stats(t->used)->pending;t->used=0;
    }
}
static void security_finish(void *instance,uint32_t event,void *arg,int cancel,unsigned kind)
{
    unsigned k=osal_irq_lock();ticket *t=security_find((uintptr_t)arg);
    ws63_native_security_queue_stats *st=queue_stats(kind),*other=queue_stats(kind==1?2:1);
    if(!t || t->used!=kind || t->finished || t->executing) {
        ++st->stale;++st->failures;osal_irq_restore(k);return;
    }
    if(osal_in_interrupt() || (!cancel && (instance!=t->instance ||
       instance!=(kind==2?hci_fsminst:g_gle_fsminst))) ||
       (cancel && instance && instance!=t->instance) ||
       (!cancel && ((st->consumer_tid && st->consumer_tid!=osal_get_current_tid()) ||
        (other->consumer_tid && other->consumer_tid!=osal_get_current_tid())))) {
        ++st->failures;osal_irq_restore(k);return; /* retain ownership; never claim drained */
    }
    if(!cancel && !st->consumer_tid)st->consumer_tid=osal_get_current_tid();
    t->executing=1;
    /* Native cancellation passes NULL: queue shutdown event204, dispatcher
     * unavailable event221, or the original event after instance removal. */
    ws63_security_event fn=cancel?t->cleanup:t->run;void *payload=t->argument;
    osal_irq_restore(k);
    /* Preserve native run/cancel and event ordering. Only native handler owns
     * freeing/transferring payload; this adapter never reads keys or peers.
     * A handler can preempt its producer or synchronously post another command. */
    if(kind==2 && cancel)hci_event_dispose(event,payload);
    else fn(instance,event,payload);
    k=osal_irq_lock();t->executing=0;t->finished=1;
    if(cancel)++st->cancelled;else ++st->executed;
    security_release(t);osal_irq_restore(k);
}
static void security_execute(void *i,uint32_t e,void *a) { security_finish(i,e,a,0,1); }
static void security_cancel(void *i,uint32_t e,void *a) { security_finish(i,e,a,1,1); }
static void hci_event_execute(void *i,uint32_t e,void *a) { security_finish(i,e,a,0,2); }
static void hci_event_cancel(void *i,uint32_t e,void *a) { security_finish(i,e,a,1,2); }
/* Caller holds IRQ exclusion. No cleanup or native calls under this lock. */
static __attribute__((noinline)) ticket *security_claim(void *i,ws63_security_event run,ws63_security_event cleanup,void *arg,unsigned kind)
{
    ws63_native_security_queue_stats *st=queue_stats(kind);
    unsigned slot=0;while(slot<SLOTS && tickets[slot].used)++slot;
    if(slot==SLOTS || serial==TOKEN_MAX) { ++st->rejected;++st->failures;return NULL; }
    ticket *t=&tickets[slot];
    *t=(ticket){.instance=i,.argument=arg,.run=run,.cleanup=cleanup,
        .token=(++serial<<5)|slot,.used=(uint8_t)kind,.sending=1};
    ++st->pending;if(st->pending>st->high)st->high=st->pending;
    return t;
}
int ws63_native_security_queue_post(void *i,ws63_security_event run,ws63_security_event cleanup,void *arg,uint32_t flag)
{
    unsigned n=0;for(;n<sizeof(selected)/sizeof(selected[0]);++n)if(run==selected[n])break;
    if(n==sizeof(selected)/sizeof(selected[0]))return 0;
    unsigned k=osal_irq_lock();
    int valid=!osal_in_interrupt() && i && i==g_gle_fsminst && cleanup==gle_fsm_free_arg && flag==1;
    if(!valid)++stats.failures;
    ticket *t=security_claim(i,run,cleanup,arg,1);
    if(!t) {
        osal_irq_restore(k);
        /* Only the audited cancellation ABI permits disposal. Invalid/IRQ
         * requests remain quarantined by sticky failure; no guessed free. */
        if(valid)cleanup(NULL,221,arg);
        return 1;
    }
    if(!valid) { t->sending=0;osal_irq_restore(k);return 1; }
    long tid=osal_get_current_tid();
    if(!stats.producer_tid)stats.producer_tid=tid;
    else if(stats.producer_tid!=tid)stats.producer_tid=-1;
    ++stats.submitted;uintptr_t token=t->token;osal_irq_restore(k);
    __real_fsm_event_func_external(i,security_execute,security_cancel,(void *)token,flag);
    k=osal_irq_lock();t->sending=0;security_release(t);osal_irq_restore(k);return 1;
}
void __wrap_fsm_event_func_internal(void *i,ws63_security_event run,ws63_security_event cleanup,void *arg,uint32_t flag)
{
    if(run!=hci_tl_gle_recv_event_proc) {
        __real_fsm_event_func_internal(i,run,cleanup,arg,flag);return;
    }
    unsigned k=osal_irq_lock();
    int valid=!osal_in_interrupt() && i && i==hci_fsminst && cleanup==fsm_free && flag==1;
    if(valid)valid=hci_event_envelope(arg);
    if(!valid)++event_stats.failures;
    ticket *t=security_claim(i,run,cleanup,arg,2);
    if(!t) {
        osal_irq_restore(k);
        if(valid)hci_event_dispose(221,arg);
        return;
    }
    if(!valid) { t->sending=0;osal_irq_restore(k);return; } /* uncertain storage retained */
    long tid=osal_get_current_tid();
    if(!event_stats.producer_tid)event_stats.producer_tid=tid;
    else if(event_stats.producer_tid!=tid)event_stats.producer_tid=-1;
    ++event_stats.submitted;uintptr_t token=t->token;osal_irq_restore(k);
    __real_fsm_event_func_internal(i,hci_event_execute,hci_event_cancel,(void *)token,flag);
    k=osal_irq_lock();t->sending=0;security_release(t);osal_irq_restore(k);
}
audio_result ws63_native_security_queue_quiescent(void)
{
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(osal_in_interrupt() || (stats.consumer_tid && stats.consumer_tid!=osal_get_current_tid()) ||
       (event_stats.consumer_tid && event_stats.consumer_tid!=osal_get_current_tid()))r=AUDIO_E_CONTEXT;
    else if(stats.failures || event_stats.failures)r=AUDIO_E_RESOURCE;
    else if(stats.pending || event_stats.pending)r=AUDIO_E_BUSY;
    osal_irq_restore(k);return r;
}
void ws63_native_security_queue_get_stats(ws63_native_security_queue_stats *out)
{
    if(!out)return;
    unsigned k=osal_irq_lock();*out=stats;osal_irq_restore(k);
}
void ws63_native_hci_event_get_stats(ws63_native_security_queue_stats *out)
{
    if(!out)return;
    unsigned k=osal_irq_lock();*out=event_stats;osal_irq_restore(k);
}
