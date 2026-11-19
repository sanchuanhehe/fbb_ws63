#include "ws63_native_security_queue.h"
#include "soc_osal.h"
#include <stddef.h>
#include <string.h>
#define SLOTS 20u
#define PAIR_HANDLES 32u
#define TOKEN_MAX (UINT32_MAX >> 5)
extern void *g_gle_fsminst;
extern void gle_fsm_free_arg(void *,uint32_t,void *);
extern void *gle_dm_secu_link_find_by_rmt_addr(const uint8_t *);
extern void *gle_dm_secu_link_find_by_handle(uint16_t);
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
    void *node;long node_tid;
    void *pair_record,*pair_parent;
    uint32_t pair_epoch;
    uint16_t pair_handle;
    uint8_t used,sending,executing,life,hci_context;
} ticket;
enum { FINISHED=1u,NODE_ISSUED=2u,NODE_FREEING=4u };
static ticket tickets[SLOTS];
static ws63_native_security_node_stats nodes;
extern void *btos_new(uint32_t);
extern void *__real__list_s_node_new(uint32_t);
static int node_valid(const ticket *);
static ws63_native_security_queue_stats stats,event_stats;
static uint32_t pair_epochs[PAIR_HANDLES];
/* Odd epochs cover native release entry through return. A request admitted
 * inside that interval must not become current even after exact-address ABA. */
static uint8_t pair_releasing[PAIR_HANDLES];
static uint16_t pair_handle(const void *parent)
{ const uint8_t *p=parent;return (uint16_t)(p[18]|((uint16_t)p[19]<<8)); }
#ifdef WS63_AUDIO_NATIVE_TEST
extern void *ws63_security_pair_test_parent(const void *);
#define pair_parent(record) ws63_security_pair_test_parent(record)
#else
/* Pinned gle_sm_pairing_start_core uses security-record+88 as the parent;
 * parent+18 is the native ACB handle, as in gle_sm_link_release. No key read. */
static void *pair_parent(const void *record)
{ uint32_t p;memcpy(&p,(const uint8_t *)record+88,4);return (void *)(uintptr_t)p; }
#endif
static void pair_fault(void) { if(stats.failures!=UINT32_MAX)++stats.failures; }
static int pair_bump(uint32_t *value)
{ if(*value==UINT32_MAX){pair_fault();return 0;}++*value;return 1; }
/* QUERY has NULL/no connection payload. Timer fallback has a separate owner.
 * Do not infer a handle from either. These three native creators instead
 * allocate 22/20/2B and place the handle in their first two bytes. */
static unsigned security_context_kind(ws63_security_event run)
{
    if(run==gle_sm_pairing_start_core)return 1;
    return run==gle_sm_cmd_enable_encryption || run==gle_sm_cmd_encrypt_param_req_reply ||
        run==gle_sm_cmd_encrypt_param_req_negative_reply?2u:0u;
}
static __attribute__((noinline)) void security_secret_clear(ws63_security_event run,void *argument)
{
    if(!argument || (run!=gle_sm_cmd_enable_encryption && run!=gle_sm_cmd_encrypt_param_req_reply))return;
    /* Only the known native-owned parameter copy, never the SM key cache.
     * Volatile stores preserve the erase before the original cleanup/free.
     * No key value is read, copied or printed. The 2B handle stays intact. */
    volatile uint8_t *p=(volatile uint8_t *)argument+2;
    for(unsigned n=16;n;n--)*p++=0;
    unsigned k=osal_irq_lock();(void)pair_bump(&stats.secret_cleared);osal_irq_restore(k);
}
/* Called under IRQ exclusion. The native lookup is a nonallocating list walk;
 * snapshot only after the original enqueue ABI has been validated. */
static __attribute__((noinline)) int security_pair_capture(ticket *t)
{
    unsigned kind=security_context_kind(t->run);if(!kind)return 1;
    if(!t->argument){pair_fault();return 0;}
    uint16_t handle=kind==2?(uint16_t)(((const uint8_t *)t->argument)[0]|((uint16_t)((const uint8_t *)t->argument)[1]<<8)):UINT16_MAX;
    if(kind==2 && handle>=PAIR_HANDLES){pair_fault();return 0;}
    t->pair_record=kind==1?gle_dm_secu_link_find_by_rmt_addr((const uint8_t *)t->argument+1):gle_dm_secu_link_find_by_handle(handle);
    t->pair_parent=t->pair_record?pair_parent(t->pair_record):NULL;
    t->pair_handle=kind==2?handle:t->pair_parent?pair_handle(t->pair_parent):UINT16_MAX;
    if(kind==2 || t->pair_parent) {
        if(t->pair_handle>=PAIR_HANDLES || pair_epochs[t->pair_handle]==UINT32_MAX){pair_fault();return 0;}
        t->pair_epoch=pair_epochs[t->pair_handle];
    }
    return pair_bump(kind==1?&stats.pair_captured:&stats.handle_captured);
}
static __attribute__((noinline)) int security_pair_current(const ticket *t)
{
    unsigned kind=security_context_kind(t->run);
    if(!kind || !pair_bump(kind==1?&stats.pair_checked:&stats.handle_checked) || stats.failures)return 0;
    if(kind==2 && (uint16_t)(((const uint8_t *)t->argument)[0]|((uint16_t)((const uint8_t *)t->argument)[1]<<8))!=t->pair_handle)return 0;
    void *record=kind==1?gle_dm_secu_link_find_by_rmt_addr((const uint8_t *)t->argument+1):
        gle_dm_secu_link_find_by_handle((uint16_t)(((const uint8_t *)t->argument)[0]|((uint16_t)((const uint8_t *)t->argument)[1]<<8)));
    if(record!=t->pair_record)return 0;
    void *parent=record?pair_parent(record):NULL;
    if(parent!=t->pair_parent)return 0;
    if(!parent)return kind==1; /* only pairing-start has a native missing-link error path */
    return t->pair_handle<PAIR_HANDLES && !(t->pair_epoch&1u) && !pair_releasing[t->pair_handle] && pair_handle(parent)==t->pair_handle &&
        pair_epochs[t->pair_handle]!=UINT32_MAX && pair_epochs[t->pair_handle]==t->pair_epoch;
}
audio_result ws63_native_security_link_release_begin(void *parent,ws63_security_pair_release *out)
{
    unsigned k=osal_irq_lock();audio_result result=AUDIO_OK;
    if(!parent || !out)result=AUDIO_E_ARGUMENT;
    else if(osal_in_interrupt() || osal_get_current_tid()<=0 ||
       (stats.consumer_tid && stats.consumer_tid!=osal_get_current_tid()))result=AUDIO_E_CONTEXT;
    else {
        uint16_t handle=pair_handle(parent);
        if(handle>=PAIR_HANDLES)result=AUDIO_E_ARGUMENT;
        else if(pair_releasing[handle] || pair_epochs[handle]>UINT32_MAX-2u)result=AUDIO_E_RESOURCE;
        else if(!pair_bump(&stats.pair_release_entries) || !pair_bump(&stats.pair_release_pending))result=AUDIO_E_RESOURCE;
        else {
            pair_releasing[handle]=1;++pair_epochs[handle];
            *out=(ws63_security_pair_release){.epoch=pair_epochs[handle],.handle=handle,.owner_tid=osal_get_current_tid()};
        }
    }
    if(result!=AUDIO_OK)pair_fault();
    osal_irq_restore(k);return result;
}
audio_result ws63_native_security_link_release_end(const ws63_security_pair_release *lease)
{
    unsigned k=osal_irq_lock();audio_result result=AUDIO_OK;
    if(!lease)result=AUDIO_E_ARGUMENT;
    else if(osal_in_interrupt() || osal_get_current_tid()<=0 || lease->owner_tid!=osal_get_current_tid() ||
       (stats.consumer_tid && stats.consumer_tid!=osal_get_current_tid()))result=AUDIO_E_CONTEXT;
    else if(lease->handle>=PAIR_HANDLES || lease->epoch==UINT32_MAX || !(lease->epoch&1u) || !pair_releasing[lease->handle] ||
            pair_epochs[lease->handle]!=lease->epoch || !stats.pair_release_pending)result=AUDIO_E_STALE;
    else {
        ++pair_epochs[lease->handle];pair_releasing[lease->handle]=0;--stats.pair_release_pending;
        if(!pair_bump(&stats.pair_release_returns))result=AUDIO_E_RESOURCE;
    }
    if(result!=AUDIO_OK)pair_fault();
    osal_irq_restore(k);return result;
}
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
#ifdef WS63_AUDIO_HCI_EVENT_TEST
/* Host64 model maps its synthetic RV32 copied-buffer address to owned bytes. */
extern const uint8_t *ws63_security_hci_test_bytes(uint32_t);
#define hci_event_bytes(address) ws63_security_hci_test_bytes(address)
#else
static const uint8_t *hci_event_bytes(uint32_t address)
{return (const uint8_t *)(uintptr_t)address;}
#endif
/* Pinned Controller opcode0x30011 -> api_c2h_write low16 -> pack_msg_ptr:
 * [event LE16][length LE16][handle LE16][status][flag]. Inspect only the
 * four-byte header and selected handle, never a key or another event payload.
 * 0=other event (native parser unchanged),1=selected,-1=malformed selected. */
static __attribute__((noinline)) int hci_encrypt_identity(const uint8_t *p,uint16_t *handle)
{
    if(!hci_event_envelope(p))return -1;
    uint32_t begin=event_u32(p+4),length=event_u32(p+8)-begin;
    if(length<2)return 0;
    const uint8_t *d=hci_event_bytes(begin);
    if(d[0]!=0x11 || d[1])return 0;
    if(length!=8 || d[2]!=4 || d[3])return -1;
    *handle=(uint16_t)(d[4]|((uint16_t)d[5]<<8));
    return *handle<PAIR_HANDLES?1:-1;
}
static int hci_context_bump(uint32_t *value)
{
    if(*value==UINT32_MAX){if(event_stats.failures!=UINT32_MAX)++event_stats.failures;return 0;}
    ++*value;return 1;
}
/* Same native release epoch and same20 tickets as SM commands. This fences
 * enqueue -> dispatch only, not an old Controller producer after a rebind. */
static __attribute__((noinline)) int hci_encrypt_capture(ticket *t)
{
    uint16_t handle=UINT16_MAX;int kind=hci_encrypt_identity(t->argument,&handle);
    if(!kind)return 1;
    if(kind<0 || pair_epochs[handle]==UINT32_MAX) {
        if(event_stats.failures!=UINT32_MAX)++event_stats.failures;
        return 0;
    }
    t->hci_context=1;t->pair_handle=handle;t->pair_epoch=pair_epochs[handle];
    t->pair_record=gle_dm_secu_link_find_by_handle(handle);
    t->pair_parent=t->pair_record?pair_parent(t->pair_record):NULL;
    return hci_context_bump(&event_stats.handle_captured);
}
static __attribute__((noinline)) int hci_encrypt_current(const ticket *t)
{
    uint16_t handle=UINT16_MAX;
    if(!hci_context_bump(&event_stats.handle_checked) || stats.failures || event_stats.failures ||
       hci_encrypt_identity(t->argument,&handle)!=1 || handle!=t->pair_handle)return 0;
    void *record=gle_dm_secu_link_find_by_handle(handle);
    if(!record || record!=t->pair_record)return 0;
    void *parent=pair_parent(record);
    return parent && parent==t->pair_parent && pair_handle(parent)==handle &&
        !(t->pair_epoch&1u) && !pair_releasing[handle] && pair_epochs[handle]!=UINT32_MAX &&
        pair_epochs[handle]==t->pair_epoch;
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
    if((t->life&FINISHED) && !t->sending && !t->executing && !t->node && !(t->life&NODE_FREEING)) {
        t->argument=NULL;t->run=t->cleanup=NULL;t->instance=NULL;--queue_stats(t->used)->pending;t->used=0;
    }
}
static void security_finish(void *instance,uint32_t event,void *arg,int cancel,unsigned kind)
{
    unsigned k=osal_irq_lock();ticket *t=security_find((uintptr_t)arg);
    ws63_native_security_queue_stats *st=queue_stats(kind),*other=queue_stats(kind==1?2:1);
    if(!t || t->used!=kind || (t->life&FINISHED) || t->executing) {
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
    unsigned context_kind=kind==1?security_context_kind(t->run):0;
    int stale_pair=!cancel && context_kind && !security_pair_current(t);
    int stale_event=!cancel && kind==2 && t->hci_context && !hci_encrypt_current(t);
    if(stale_pair) {
        cancel=1;(void)pair_bump(context_kind==1?&stats.pair_cancelled:&stats.handle_cancelled);
    }
    if(stale_event) {cancel=1;(void)hci_context_bump(&event_stats.handle_cancelled);}
    /* Native cancellation passes NULL: queue shutdown event204, dispatcher
     * unavailable event221, or the original event after instance removal. */
    ws63_security_event fn=cancel?t->cleanup:t->run;void *payload=t->argument;
    osal_irq_restore(k);
    /* Preserve native run/cancel and event ordering. Only native handler owns
     * freeing/transferring payload; only audited identity fields are inspected.
     * Cancellation erases the known parameter key copy before native cleanup.
     * A handler can preempt its producer or synchronously post another command. */
    if(kind==2 && cancel)hci_event_dispose(event,payload);
    else {
        if(cancel)security_secret_clear(t->run,payload);
        fn(stale_pair?NULL:instance,event,payload);
    }
    k=osal_irq_lock();t->executing=0;t->life|=FINISHED;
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
        if(valid) {security_secret_clear(run,arg);cleanup(NULL,221,arg);}
        return 1;
    }
    if(valid && !security_pair_capture(t)) {
        /* The native enqueue ABI/owner is known and nothing was published.
         * Dispose this owned request instead of leaking a rejected key copy;
         * the sticky fault remains and cannot certify a new session. */
        ++stats.rejected;t->executing=1;osal_irq_restore(k);
        security_secret_clear(run,arg);cleanup(NULL,221,arg);
        k=osal_irq_lock();t->executing=0;t->life|=FINISHED;t->sending=0;
        security_release(t);osal_irq_restore(k);return 1;
    }
    if(!valid) { t->sending=0;osal_irq_restore(k);return 1; }
    long tid=osal_get_current_tid();
    if(!stats.producer_tid)stats.producer_tid=tid;
    else if(stats.producer_tid!=tid)stats.producer_tid=-1;
    ++stats.submitted;uintptr_t token=t->token;osal_irq_restore(k);
    __real_fsm_event_func_external(i,security_execute,security_cancel,(void *)token,flag);
    k=osal_irq_lock();t->sending=0;security_release(t);osal_irq_restore(k);return 1;
}
/* Pinned list allocator returns data+4 after an unchecked btos_new(size+4).
 * Own one24B native-format node before irreversible native enqueue; handle OOM
 * before calling that helper. The same native allocator/free and list ABI stay.
 * No extra allocation: selected _list_s_node_new consumes this reservation. */
static __attribute__((noinline)) int hci_node_prepare(ticket *t)
{
    long tid=osal_get_current_tid();
    if(tid<=0) {unsigned k=osal_irq_lock();++nodes.faults;++event_stats.failures;osal_irq_restore(k);return 0;}
    void *raw=btos_new(24u);
    if(raw)memset(raw,0,24u);
    unsigned k=osal_irq_lock();
    if(!raw) {
        ++nodes.allocation_failed;++event_stats.rejected;++event_stats.failures;
        osal_irq_restore(k);return 0;
    }
    t->node=(uint8_t *)raw+4;t->node_tid=tid;
    ++nodes.allocated;++nodes.pending;if(nodes.pending>nodes.high)nodes.high=nodes.pending;
    osal_irq_restore(k);return 1;
}
void *__wrap__list_s_node_new(uint32_t size)
{
    unsigned k=osal_irq_lock();ticket *match=NULL;unsigned count=0;
    if(size==20u && !osal_in_interrupt())
        for(unsigned n=0;n<SLOTS;n++) {
            ticket *t=&tickets[n];
            if(t->used==2 && t->sending && t->node && !(t->life&NODE_ISSUED) && t->node_tid==osal_get_current_tid()) {match=t;++count;}
        }
    if(count==1) {
        match->life|=NODE_ISSUED;++nodes.issued;void *node=match->node;
        osal_irq_restore(k);return node;
    }
    if(count>1) {++nodes.faults;++event_stats.failures;}
    osal_irq_restore(k);return __real__list_s_node_new(size);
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
    if(!hci_encrypt_capture(t)) {
        ++event_stats.rejected;t->executing=1;osal_irq_restore(k);
        hci_event_dispose(221,arg);
        k=osal_irq_lock();t->executing=0;t->life|=FINISHED;t->sending=0;
        security_release(t);osal_irq_restore(k);return;
    }
    long tid=osal_get_current_tid();
    if(!event_stats.producer_tid)event_stats.producer_tid=tid;
    else if(event_stats.producer_tid!=tid)event_stats.producer_tid=-1;
    osal_irq_restore(k);
    if(!hci_node_prepare(t)) {
        hci_event_dispose(221,arg);k=osal_irq_lock();t->life|=FINISHED;t->sending=0;
        security_release(t);osal_irq_restore(k);return;
    }
    k=osal_irq_lock();++event_stats.submitted;uintptr_t token=t->token;osal_irq_restore(k);
    __real_fsm_event_func_internal(i,hci_event_execute,hci_event_cancel,(void *)token,flag);
    k=osal_irq_lock();
    if(!(t->life&NODE_ISSUED) || (t->node && !(t->life&NODE_FREEING) && !node_valid(t))) {
        ++nodes.faults;++event_stats.failures;
    }
    t->sending=0;security_release(t);osal_irq_restore(k);
}
audio_result ws63_native_security_queue_quiescent(void)
{
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(osal_in_interrupt() || (stats.consumer_tid && stats.consumer_tid!=osal_get_current_tid()) ||
       (event_stats.consumer_tid && event_stats.consumer_tid!=osal_get_current_tid()))r=AUDIO_E_CONTEXT;
    else if(stats.failures || event_stats.failures || nodes.faults)r=AUDIO_E_RESOURCE;
    else if(stats.pending || event_stats.pending || nodes.pending || stats.pair_release_pending)r=AUDIO_E_BUSY;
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

static int node_valid(const ticket *t)
{
    const uint8_t *p=t->node;
    return p && event_u32(p)==(uint32_t)(uintptr_t)t->instance && event_u32(p+4)==t->token &&
        event_u32(p+8)==(uint32_t)(uintptr_t)hci_event_execute &&
        event_u32(p+12)==(uint32_t)(uintptr_t)hci_event_cancel && p[16]==1;
}
/* Only compare addresses of our own live reservations. No arbitrary heap scan
 * or dereference of a retired/freed node. Token pins metadata across real free. */
int ws63_native_security_node_free_begin(void *raw,uint32_t *token)
{
    unsigned k=osal_irq_lock();ticket *t=NULL;
    if(raw && nodes.pending)for(unsigned n=0;n<SLOTS;n++)
        if(tickets[n].used==2 && tickets[n].node && (uint8_t *)tickets[n].node-4==raw) {t=&tickets[n];break;}
    if(!t) {osal_irq_restore(k);return 0;}
    if(!token || osal_in_interrupt() || !(t->life&FINISHED) || !(t->life&NODE_ISSUED) ||
       (t->life&NODE_FREEING) || t->executing || !node_valid(t)) {
        ++nodes.faults;++event_stats.failures;osal_irq_restore(k);return -1;
    }
    /* Transfer the address to the native allocator NOW. Its storage may be
     * reused before this task resumes from free; the immutable token, not a
     * dangling address, keeps the retirement debt until free_end. */
    t->life|=NODE_FREEING;t->node=NULL;*token=t->token;osal_irq_restore(k);return 1;
}
void ws63_native_security_node_free_end(uint32_t token)
{
    unsigned k=osal_irq_lock();ticket *t=security_find(token);
    if(!t || t->used!=2 || osal_in_interrupt() || !(t->life&NODE_FREEING) || t->node) {
        ++nodes.faults;++event_stats.failures;osal_irq_restore(k);return;
    }
    /* Original free has RETURNED. Address was handed off at begin; never
     * inspect it again, even if another allocation now occupies that address. */
    t->node=NULL;t->life&=(uint8_t)~NODE_FREEING;++nodes.freed;--nodes.pending;
    security_release(t);osal_irq_restore(k);
}
void ws63_native_security_node_get_stats(ws63_native_security_node_stats *out)
{
    if(!out)return;
    unsigned k=osal_irq_lock();*out=nodes;osal_irq_restore(k);
}
