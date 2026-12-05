#include "ws63_native_ssap.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <string.h>

/* Audited in control-abi: fixed SSAP protocol1, link+22=LCID,+26=protocol,
 * +30=connected state2,+31 bit0=task active,+4=transaction,+8=task-list head.
 * RX borrowed message10bytes; buffer pointerLE32+6, buffer{u16size,u16offset,data}.
 * TX allocation n+20: u16size=n+16,u16offset=16,kind byte8=1,PDU at+20.
 * Native send consumes this allocation on EVERY audited result path. */
extern void *cs_tl_find_by_lcid(uint8_t protocol,uint16_t lcid);
extern void *cs_find_tl_by_addr(uint8_t protocol,const uint8_t *address);
extern void *cs_find_item_by_handle(void *head,uint16_t handle);
extern void *g_ssap_item_list[2];
extern void native_cs_task_send(void *link); /* original alias in pinned overlay */
extern void __real_ssap_recv_tm_data_cbk(uint32_t type,void *message);
typedef void (*native_event_fn)(void *,uint32_t,void *);
extern void *g_gle_fsminst;
extern void fsm_event_func_external(void *,native_event_fn,native_event_fn,void *,uint32_t);
extern void ssap_recv_data_ind_cbk(void *,uint32_t,void *);
extern void native_gle_tm_data_recv(void *);
extern void gle_tm_data_recv_core(void *,uint32_t,void *);
extern void *gle_dm_trans_find_lcid_node_by_lcid(uint16_t);
extern void __real_gle_ssap_delete_tl_link_by_addr(const uint8_t *,uint32_t,uint32_t);
extern void __real_ssapc_exchange_info_rsp_handle(void *,const uint8_t *,uint32_t);
extern void __real_ssaps_exchange_info_req_handle(void *,const uint8_t *,uint32_t);
extern void native_ssapc_exchange_info_task_send(void *,void *);
extern void cs_pdu_error_rsp(void *,uint8_t,uint16_t,uint8_t);
extern void *btos_new(uint32_t length);
extern void btos_free(void *);
typedef int (*native_send_fn)(void *buffer,void *link);
extern native_send_fn cs_protocol_send_pdu_cbk_get(uint8_t protocol);
#ifdef WS63_AUDIO_NATIVE_TEST
extern void *ws63_ssap_test_pointer(uint32_t address);
extern uint32_t ws63_ssap_test_address(void *pointer);
#define DECODE_POINTER(n) ws63_ssap_test_pointer(n)
#define ENCODE_POINTER(p) ws63_ssap_test_address(p)
#else
_Static_assert(sizeof(void *)==4,"WS63 native Host ABI requires 32-bit pointers");
#define DECODE_POINTER(n) ((void *)(uintptr_t)(n))
#define ENCODE_POINTER(p) ((uint32_t)(uintptr_t)(p))
#endif

typedef struct {
    uint32_t generation; uint16_t length; uint8_t data[AUDIO_SSAP_MTU];
} ingress_packet;
typedef struct binding binding;
typedef struct {
    binding *owner; void *message,*buffer,*instance,*tm_node;
    /* One derived indication from this exact TM envelope. It cannot be posted
     * until the original consumer returns and has released its allocations. */
    void *next_message,*next_buffer;
    uint32_t generation; uint8_t tm,executing;
} native_packet;
struct binding {
    audio_ssap core; audio_ssap_ops application;
    void *link; long task; uint16_t lcid; uint8_t used, deferred;
    uint8_t head,count; audio_result ingress_error;
    ingress_packet ingress[AUDIO_SSAP_QUEUE];
    uint8_t native_pending,detach_requested;
    uint8_t watching,watch_closing,watch_lcid_known,peer[6];
    uint32_t watch_generation;
    native_packet native[AUDIO_SSAP_QUEUE];
};
static binding bindings[2];
static ws63_native_ssap_stats stats;
static uint8_t polling;
/* Native HCI calls the TM producer from its FSM. An ISR entry violates this
 * ABI: retain bounded diagnostic references, never allocate/free/post in ISR.
 * Fault stays latched even after task disposal; overflow requires reset. */
static uint8_t tm_context_fault;
static void *tm_quarantine[AUDIO_SSAP_QUEUE];
static uint16_t u16(const uint8_t *p) { return (uint16_t)((uint16_t)p[0]|((uint16_t)p[1]<<8)); }
static uint32_t u32(const uint8_t *p) { return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
static void put16(uint8_t *p,uint16_t v) { p[0]=(uint8_t)v; p[1]=(uint8_t)(v>>8); }
static void put32(uint8_t *p,uint32_t v) { for(unsigned i=0;i<4;++i)p[i]=(uint8_t)(v>>(8u*i)); }
static uint64_t now_ms(void) { return uapi_tcxo_get_us()/1000u; }
static binding *find(uint16_t lcid)
{
    for (unsigned i=0;i<2;++i) if (bindings[i].used && bindings[i].lcid==lcid) return &bindings[i];
    return NULL;
}
static int task(void *user)
{
    binding *b=user;
    return !osal_in_interrupt() && osal_get_current_tid()==b->task;
}
static int same_link(binding *b) { return cs_tl_find_by_lcid(1,b->lcid)==b->link; }
static binding *watched_peer(const uint8_t peer[6])
{
    for(unsigned i=0;i<2;++i)if(bindings[i].watching && !memcmp(bindings[i].peer,peer,6))return &bindings[i];
    return NULL;
}
static binding *watched_ingress(uint16_t lcid)
{
    /* Keep the old LCID claimed through native deletion and queue drainage.
     * Pointer equality alone is insufficient if native TL storage is reused. */
    for(unsigned i=0;i<2;++i)if(bindings[i].watching && bindings[i].watch_lcid_known && bindings[i].lcid==lcid)
        return &bindings[i];
    uint8_t *link=cs_tl_find_by_lcid(1,lcid);
    if(!link || link[26]!=1 || u16(link+22)!=lcid)return NULL;
    binding *b=watched_peer(link+16);
    if(!b)return NULL;
    if(!task(b)) { ++stats.wrong_task;b->ingress_error=AUDIO_E_CONTEXT;return b; }
    if(!b->watch_closing && !b->link) { b->link=link;b->lcid=lcid;b->watch_lcid_known=1; }
    return b;
}
audio_result ws63_native_ssap_watch_peer(const uint8_t peer[6],uint32_t generation)
{
    if(osal_in_interrupt() || polling)return AUDIO_E_CONTEXT;
    if(tm_context_fault)return AUDIO_E_CONTEXT;
    if(!peer || !generation)return AUDIO_E_ARGUMENT;
    for(unsigned i=0;i<2;++i)if((bindings[i].used || bindings[i].watching) && !task(&bindings[i]))return AUDIO_E_CONTEXT;
    binding *b=watched_peer(peer);
    if(b) {
        if(!task(b))return AUDIO_E_CONTEXT;
        return b->watch_generation==generation && !b->watch_closing?b->ingress_error:AUDIO_E_STALE;
    }
    /* Reserve before the connection/TL exists. Do not retrofit untracked
     * earlier native queued messages into a supposedly complete lifetime. */
    if(cs_find_tl_by_addr(1,peer))return AUDIO_E_BUSY;
    for(unsigned i=0;i<2;++i)if(bindings[i].watch_generation && !memcmp(bindings[i].peer,peer,6)) {
        b=&bindings[i];
        if(b->used || b->watching || b->native_pending)return AUDIO_E_BUSY;
        if(generation<=b->watch_generation || generation<=b->core.generation)return AUDIO_E_STALE;
        break;
    }
    if(!b)for(unsigned i=0;i<2;++i)if(!bindings[i].used && !bindings[i].watching && !bindings[i].native_pending &&
        generation>bindings[i].core.generation && generation>bindings[i].watch_generation) { b=&bindings[i];break; }
    if(!b)return AUDIO_E_RESOURCE;
    b->task=osal_get_current_tid();b->watch_generation=generation;memcpy(b->peer,peer,6);
    b->watching=1;b->watch_closing=0;b->watch_lcid_known=0;b->link=NULL;b->ingress_error=AUDIO_OK;
    return AUDIO_OK;
}
audio_result ws63_native_ssap_watch_status(const uint8_t peer[6],uint32_t generation)
{
    if(osal_in_interrupt() || polling)return AUDIO_E_CONTEXT;
    if(tm_context_fault)return AUDIO_E_CONTEXT;
    if(!peer || !generation)return AUDIO_E_ARGUMENT;
    binding *b=watched_peer(peer);
    if(!b || b->watch_generation!=generation)return AUDIO_E_STALE;
    if(!task(b))return AUDIO_E_CONTEXT;
    return b->ingress_error;
}
audio_result ws63_native_ssap_watch_quiescent(const uint8_t peer[6],uint32_t generation)
{
    if(osal_in_interrupt() || polling)return AUDIO_E_CONTEXT;
    if(tm_context_fault)return AUDIO_E_CONTEXT;
    if(!peer || !generation)return AUDIO_E_ARGUMENT;
    binding *b=watched_peer(peer);
    if(!b || b->watch_generation!=generation)return AUDIO_E_STALE;
    if(!task(b))return AUDIO_E_CONTEXT;
    if(b->used || b->native_pending || cs_find_tl_by_addr(1,peer))return AUDIO_E_BUSY;
    return AUDIO_OK;
}
audio_result ws63_native_ssap_watch_retire(const uint8_t peer[6],uint32_t generation)
{
    audio_result r=ws63_native_ssap_watch_quiescent(peer,generation);
    if(r!=AUDIO_OK)return r;
    binding *b=watched_peer(peer);
    /* No transport existed on an early failed attempt, or actual native delete
     * already completed. Fault evidence is retained until a later watch starts. */
    b->watching=0;b->link=NULL;return AUDIO_OK;
}
#ifdef WS63_AUDIO_PCM_COLD_CONTROL
__attribute__((noinline))
#endif
static int native_idle(binding *b)
{
    const uint8_t *p=b->link;
    return !u32(p+4) && !u32(p+8) && !(p[31]&1u);
}
/* Optional bounded fixture observation. No protocol decisions or ownership. */
__attribute__((weak)) void ws63_native_ssap_event_trace(int sent,uint16_t lcid,const uint8_t *p,uint16_t n)
{ (void)sent;(void)lcid;(void)p;(void)n; }
static audio_result send_packet(void *user,const uint8_t *p,uint16_t n)
{
    binding *b=user;
    if (!task(b)) return AUDIO_E_CONTEXT;
    if (!same_link(b) || ((uint8_t *)b->link)[30]!=2) return AUDIO_E_STATE;
    native_send_fn send=cs_protocol_send_pdu_cbk_get(1);
    if (!send) return AUDIO_E_STATE;
    if (!p || n<2 || n>b->core.mtu) return AUDIO_E_ARGUMENT;
    uint8_t *buffer=btos_new((uint32_t)n+20u);
    if (!buffer) return AUDIO_E_NO_CREDIT; /* no transfer occurred */
    memset(buffer,0,20); put16(buffer,(uint16_t)(n+16u)); put16(buffer+2,16); buffer[8]=1;
    memcpy(buffer+20,p,n);
    int r=send(buffer,b->link); /* ownership transfers, including failed sends */
    if (r==0) { ++stats.send_accepted;ws63_native_ssap_event_trace(1,b->lcid,p,n);return AUDIO_OK; }
    ++stats.send_failed; return AUDIO_E_DATA; /* never retry a transferred PDU */
}
static uint8_t access_method(void *user,uint16_t handle)
{
    binding *b=user; return b->application.access(b->application.user,handle);
}
static uint8_t invoke(void *user,uint16_t handle,int command,const uint8_t *p,uint16_t n,uint8_t *reply,uint16_t *length)
{
    binding *b=user; return b->application.method(b->application.user,handle,command,p,n,reply,length);
}
static void complete(void *user,uint32_t generation,uint16_t handle,audio_result r,uint8_t error,const uint8_t *p,uint16_t n)
{
    binding *b=user; b->application.complete(b->application.user,generation,handle,r,error,p,n);
}
static void fault(void *user,audio_result r)
{
    binding *b=user; b->application.fault(b->application.user,r);
}
static void ingress_fault(binding *b,audio_result r)
{
    (void)audio_ssap_transport_failed(&b->core,r);
}
static void native_execute(void *,uint32_t,void *);
static void native_cancel(void *,uint32_t,void *);
static void native_pending_add(binding *b)
{
    ++b->native_pending;
    if(b->native_pending>stats.native_pending_high)stats.native_pending_high=b->native_pending;
}
/* The pinned original producer allocates envelope10 + buffer(size+4), then
 * queues ssap_recv_data_ind_cbk. That consumer frees BOTH allocations, whereas
 * gle_fsm_free_arg only frees the envelope. Keep its sole protocol consumer;
 * wrap the queued borrow with a bounded lifetime/epoch owner. No PCM heap use. */
static void native_finish(native_packet *q,void *instance,uint32_t event,int cancelled)
{
    binding *b=q->owner;
    if(osal_in_interrupt()) { ++stats.wrong_task;b->ingress_error=AUDIO_E_CONTEXT;return; }
    int owner_live=b->used?(b->core.active && !b->core.closing && !b->core.faulted && b->core.generation==q->generation):
        (b->watching && !b->watch_closing && b->watch_generation==q->generation && b->ingress_error==AUDIO_OK);
    int valid=!cancelled && instance && instance==q->instance && instance==g_gle_fsminst &&
        task(b) && owner_live && same_link(b);
    if(valid && q->tm && gle_dm_trans_find_lcid_node_by_lcid(b->lcid)!=q->tm_node)valid=0;
    if(valid) {
        if(q->tm) {
            ++stats.tm_delivered;
            q->executing=1;
            gle_tm_data_recv_core(instance,event,q->message); /* consumes both */
            q->executing=0;
        } else {
            ++stats.native_delivered;if(!b->used)++stats.prebind_delivered;
            ssap_recv_data_ind_cbk(instance,event,q->message); /* consumes both */
        }
    } else {
        if(q->tm) { ++stats.tm_discarded;if(cancelled)++stats.tm_cancelled; }
        else {
            ++stats.native_discarded;if(!b->used)++stats.prebind_discarded;
            if(cancelled)++stats.native_cancelled;
        }
        btos_free(q->buffer);btos_free(q->message);
        if(b->ingress_error==AUDIO_OK && ((b->used && b->core.active && !b->core.closing) || (b->watching && !b->watch_closing)))
            b->ingress_error=cancelled?AUDIO_E_CANCELLED:AUDIO_E_STALE;
    }
    /* Retire only after the original consumer returned. A derived indication
     * already owns its copy and pending count, but has not been posted. Reuse
     * THIS custody slot; no second slot and no early reuse of the parent. */
    unsigned key=osal_irq_lock();
    q->message=q->next_message;q->buffer=q->next_buffer;
    q->next_message=NULL;q->next_buffer=NULL;q->executing=0;
    q->tm=0;q->tm_node=NULL;--b->native_pending;
    int next=q->message!=NULL;
    osal_irq_restore(key);
    if(next) {
        /* The FSM may execute/cancel synchronously. Do not touch q afterward. */
        fsm_event_func_external(q->instance,native_execute,native_cancel,q,1);
    }
}
static void native_execute(void *instance,uint32_t event,void *argument)
{ native_finish(argument,instance,event,0); }
static void native_cancel(void *instance,uint32_t event,void *argument)
{ native_finish(argument,instance,event,1); }
static void native_enqueue(binding *b,const uint8_t *message,const uint8_t *buffer,uint16_t size)
{
    /* Borrowed ingress is serialized on Host, like native link teardown. */
    if(!task(b)) { ++stats.wrong_task;b->ingress_error=AUDIO_E_CONTEXT;return; }
    int owner_live=b->used?(b->core.active && !b->core.closing && !b->core.faulted):
        (b->watching && !b->watch_closing && b->ingress_error==AUDIO_OK);
    if(!b->link || !same_link(b) || !owner_live) { ++stats.stale;return; }
    native_packet *q=NULL;int chained=0;
    /* The pinned TM consumer calls its registered borrowed callback once with
     * its own envelope, then frees envelope+buffer. Recognize exact pointers,
     * not just the current binding/task; unrelated ingress still needs a slot. */
    for(unsigned i=0;i<AUDIO_SSAP_QUEUE;++i) {
        native_packet *p=&b->native[i];
        if(p->tm && p->executing && p->message==message) {
            if(p->buffer!=buffer || p->next_message) {
                ++stats.invalid;++stats.tm_handoff_rejected;b->ingress_error=AUDIO_E_DATA;return;
            }
            q=p;chained=1;break;
        }
    }
    if(!q)for(unsigned i=0;i<AUDIO_SSAP_QUEUE;++i)if(!b->native[i].message) { q=&b->native[i];break; }
    if(!q) { ++stats.queue_overflow;++stats.indication_slot_full;b->ingress_error=AUDIO_E_QUEUE_FULL;return; }
    uint8_t *copy=btos_new(10);
    void *payload=copy?btos_new((uint32_t)size+4u):NULL;
    if(!payload) {
        if(copy)btos_free(copy);
        ++stats.native_alloc_failed;b->ingress_error=AUDIO_E_NO_CREDIT;return;
    }
    memcpy(copy,message,10);memcpy(payload,buffer,(size_t)size+4u);
    put32(copy+6,ENCODE_POINTER(payload));
    if(chained) {
        unsigned key=osal_irq_lock();q->next_message=copy;q->next_buffer=payload;
        native_pending_add(b);++stats.tm_handoffs;++stats.native_queued;
        if(!b->used)++stats.prebind_queued;
        osal_irq_restore(key);return;
    }
    q->owner=b;q->message=copy;q->buffer=payload;q->instance=g_gle_fsminst;q->generation=b->used?b->core.generation:b->watch_generation;
    q->tm=0;q->tm_node=NULL;q->next_message=NULL;q->next_buffer=NULL;q->executing=0;
    native_pending_add(b);++stats.native_queued;if(!b->used)++stats.prebind_queued;
    /* FSM may cancel synchronously when shut down. Slot remains live until
     * either callback returns. Do not touch it after handing it to the FSM. */
    fsm_event_func_external(q->instance,native_execute,native_cancel,q,1);
}
static void tm_dispose(void *instance,uint32_t event,void *argument)
{
    (void)instance;(void)event;
    const uint8_t *message=argument;
    if(!message)return;
    void *buffer=DECODE_POINTER(u32(message+6));
    if(buffer)btos_free(buffer);
    btos_free(argument);
}
/* Unlike ssap_recv_tm_data_cbk, this native callback owns BOTH allocations.
 * Same-object gle_tm_init registration is redirected by a pinned weak alias.
 * This covers the TM queue only: earlier HCI handle lookup is a separate fence. */
void gle_tm_data_recv(void *argument)
{
    uint8_t *message=argument;
    if(osal_in_interrupt()) {
        unsigned key=osal_irq_lock();tm_context_fault=1;++stats.wrong_task;++stats.tm_rejected;
        unsigned i=0;for(;i<AUDIO_SSAP_QUEUE;++i)if(!tm_quarantine[i]) { tm_quarantine[i]=argument;break; }
        if(i==AUDIO_SSAP_QUEUE)++stats.tm_quarantine_overflow;
        osal_irq_restore(key);return;
    }
    if(!message) { ++stats.invalid;return; }
    uint16_t lcid=u16(message);
    binding *b=find(lcid);if(!b)b=watched_ingress(lcid);
    if(!b) { native_gle_tm_data_recv(argument);return; }
    if(!task(b)) {
        ++stats.wrong_task;b->ingress_error=AUDIO_E_CONTEXT;
        ++stats.tm_rejected;tm_dispose(NULL,0,argument);return;
    }
    void *buffer=DECODE_POINTER(u32(message+6));
    void *node=gle_dm_trans_find_lcid_node_by_lcid(lcid);
    int live=b->used?(b->core.active && !b->core.closing && !b->core.faulted):
        (b->watching && !b->watch_closing && b->ingress_error==AUDIO_OK);
    if(!buffer || !node || !b->link || !same_link(b) || !live) {
        ++stats.tm_rejected;tm_dispose(NULL,0,argument);return;
    }
    native_packet *q=NULL;
    for(unsigned i=0;i<AUDIO_SSAP_QUEUE;++i)if(!b->native[i].message) { q=&b->native[i];break; }
    if(!q) {
        ++stats.queue_overflow;++stats.tm_rejected;++stats.tm_slot_full;b->ingress_error=AUDIO_E_QUEUE_FULL;
        tm_dispose(NULL,0,argument);return;
    }
    q->owner=b;q->message=argument;q->buffer=buffer;q->instance=g_gle_fsminst;
    q->generation=b->used?b->core.generation:b->watch_generation;q->tm=1;q->tm_node=node;
    q->next_message=NULL;q->next_buffer=NULL;q->executing=0;
    native_pending_add(b);++stats.tm_queued;
    fsm_event_func_external(q->instance,native_execute,native_cancel,q,1);
}
void cs_task_send(void *link)
{
    for (unsigned i=0;i<2;++i) {
        binding *b=&bindings[i];
        if (!b->used || b->link!=link) continue;
        if (!task(b)) { ++stats.wrong_task; return; }
        if (b->core.pending || b->core.closing || b->core.faulted || !b->core.active) {
            b->deferred=1; ++stats.native_deferred; return;
        }
    }
    native_cs_task_send(link);
}
audio_result ws63_native_ssap_bind(uint16_t lcid,uint32_t generation,uint16_t mtu,int fragmentation,const audio_ssap_ops *app)
{
    if (osal_in_interrupt() || polling) return AUDIO_E_CONTEXT;
    if(tm_context_fault)return AUDIO_E_CONTEXT;
    if (!app || !app->access || !app->method || !app->complete || !app->fault) return AUDIO_E_ARGUMENT;
    /* Normal SSAP default in the pinned SDK is251. Small model packet budgets
     * are deliberately not valid native MTU negotiation results. */
    if (mtu<251 || mtu>AUDIO_SSAP_MTU) return AUDIO_E_ARGUMENT;
    for (unsigned i=0;i<2;++i) if ((bindings[i].used || bindings[i].watching) && !task(&bindings[i])) return AUDIO_E_CONTEXT;
    if (find(lcid)) return AUDIO_E_BUSY;
    void *link=cs_tl_find_by_lcid(1,lcid);
    if (!link || ((uint8_t *)link)[26]!=1 || ((uint8_t *)link)[30]!=2 || u16((uint8_t *)link+22)!=lcid || u16((uint8_t *)link+28)!=mtu)
        return AUDIO_E_STATE;
    binding *b=watched_peer((uint8_t *)link+16);
    if(b) {
        if(b->watch_generation!=generation || b->watch_closing || (b->link && b->link!=link))return AUDIO_E_STALE;
        if(b->ingress_error!=AUDIO_OK)return b->ingress_error;
        if(b->native_pending)return AUDIO_E_BUSY;
    } else for(unsigned i=0;i<2;++i)if(!bindings[i].used && !bindings[i].watching) { b=&bindings[i];break; }
    if (!b) return AUDIO_E_RESOURCE;
    b->link=link;
    if (!native_idle(b)) { if(!b->watching)b->link=NULL; return AUDIO_E_BUSY; }
    b->lcid=lcid; b->task=osal_get_current_tid(); b->application=*app;
    audio_ssap_ops ops={b,task,send_packet,access_method,invoke,complete,fault};
    /* Preserve generation history across detach/rebind to reject old ingress. */
    uint32_t previous=b->core.generation;
    audio_result r=audio_ssap_init(&b->core,&ops);
    b->core.generation=previous;
    if (r==AUDIO_OK) r=audio_ssap_open(&b->core,generation,mtu,fragmentation,now_ms());
    if (r!=AUDIO_OK) { if(!b->watching)b->link=NULL; return r; }
    unsigned int key=osal_irq_lock();
    b->head=0; b->count=0; b->ingress_error=AUDIO_OK;
    b->used=1; b->deferred=0;b->detach_requested=0;if(b->watching)b->watch_lcid_known=1; osal_irq_restore(key); return AUDIO_OK;
}
audio_result ws63_native_ssap_call(uint16_t lcid,uint16_t handle,int command,const uint8_t *p,uint16_t n)
{
    binding *b=find(lcid);
    if (!b) return AUDIO_E_STATE;
    if (!task(b)) return AUDIO_E_CONTEXT;
    if (!same_link(b)) return AUDIO_E_STALE;
    if (!command && !native_idle(b)) return AUDIO_E_BUSY;
    return audio_ssap_call(&b->core,handle,command,p,n,now_ms());
}
audio_result ws63_native_ssap_catalog(uint16_t lcid,const audio_ssap_member *m,uint8_t count,audio_ssap_found found,void *user)
{
    binding *b=find(lcid);if(!b)return AUDIO_E_STATE;
    if(!task(b))return AUDIO_E_CONTEXT;
    if(!same_link(b))return AUDIO_E_STALE;
    return audio_ssap_catalog(&b->core,m,count,found,user);
}
audio_result ws63_native_ssap_discover(uint16_t lcid,uint8_t type,uint16_t first,uint16_t last)
{
    binding *b=find(lcid);if(!b)return AUDIO_E_STATE;
    if(!task(b))return AUDIO_E_CONTEXT;
    if(!same_link(b))return AUDIO_E_STALE;
    if(!native_idle(b))return AUDIO_E_BUSY;
    return audio_ssap_discover(&b->core,type,first,last,now_ms());
}
audio_result ws63_native_ssap_events(uint16_t lcid,const uint16_t *handles,uint8_t count,audio_ssap_event event,void *user)
{
    binding *b=find(lcid);if(!b)return AUDIO_E_STATE;
    if(!task(b))return AUDIO_E_CONTEXT;
    if(!same_link(b))return AUDIO_E_STALE;
    return audio_ssap_events(&b->core,handles,count,event,user);
}
audio_result ws63_native_ssap_notify(uint16_t lcid,uint16_t handle,const uint8_t *p,uint16_t n)
{
    binding *b=find(lcid);if(!b)return AUDIO_E_STATE;
    if(!task(b))return AUDIO_E_CONTEXT;
    if(!same_link(b))return AUDIO_E_STALE;
    /* Notifications require no ACK and may coexist with pending native
     * requests/indications (20001 7.4.2). Do not borrow the request idle gate. */
    return audio_ssap_notify(&b->core,handle,p,n);
}
audio_result ws63_native_ssap_defer(uint16_t lcid,audio_ssap_response_token *token)
{
    binding *b=find(lcid);if(!b)return AUDIO_E_STATE;
    if(!task(b))return AUDIO_E_CONTEXT;
    if(!same_link(b))return AUDIO_E_STALE;
    return audio_ssap_defer(&b->core,token);
}
audio_result ws63_native_ssap_respond(uint16_t lcid,audio_ssap_response_token token,uint8_t error,
    const uint8_t *p,uint16_t n)
{
    binding *b=find(lcid);if(!b)return AUDIO_E_STATE;
    if(!task(b) || polling)return AUDIO_E_CONTEXT;
    if(!same_link(b))return AUDIO_E_STALE;
    return audio_ssap_respond(&b->core,token,error,p,n);
}
audio_result ws63_native_ssap_bind_peer(const uint8_t address[6],uint32_t generation,
    const audio_ssap_ops *app,uint16_t *lcid)
{
    if (osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if (!address || !lcid) return AUDIO_E_ARGUMENT;
    const uint8_t *link=cs_find_tl_by_addr(1,address);
    if (!link) return AUDIO_E_STATE;
    uint16_t id=u16(link+22);
    /* Base fragmentation is part of base SSAP; extended fragment sequence
     * numbers/transaction IDs are never advertised by this native revision. */
    audio_result r=ws63_native_ssap_bind(id,generation,u16(link+28),1,app);
    if (r==AUDIO_OK) *lcid=id;
    return r;
}
int ws63_native_ssap_handle_exists(uint16_t handle)
{
    if (osal_in_interrupt()) return 0;
    return cs_find_item_by_handle(g_ssap_item_list[0],handle)!=NULL;
}
audio_result ws63_native_ssap_poll(void)
{
    if (osal_in_interrupt() || polling) return AUDIO_E_CONTEXT;
    for (unsigned i=0;i<2;++i) if ((bindings[i].used || bindings[i].watching) && !task(&bindings[i])) return AUDIO_E_CONTEXT;
    polling=1;
    if(tm_context_fault) {
        for(unsigned i=0;i<AUDIO_SSAP_QUEUE;++i) {
            unsigned key=osal_irq_lock();void *message=tm_quarantine[i];tm_quarantine[i]=NULL;osal_irq_restore(key);
            if(message)tm_dispose(NULL,0,message);
        }
        polling=0;return AUDIO_E_CONTEXT;
    }
    audio_result result=AUDIO_OK;
    for (unsigned i=0;i<2;++i) {
        binding *b=&bindings[i]; if (!b->used) continue;
        if (!same_link(b) && !b->core.closing && b->core.active) (void)audio_ssap_close(&b->core);
        unsigned int key=osal_irq_lock();
        audio_result ingress_error=b->ingress_error; b->ingress_error=AUDIO_OK;
        unsigned budget=b->count; osal_irq_restore(key);
        if (ingress_error!=AUDIO_OK) ingress_fault(b,ingress_error);
        while (budget--) {
            ingress_packet packet;
            key=osal_irq_lock(); packet=b->ingress[b->head];
            b->head=(uint8_t)((b->head+1u)%AUDIO_SSAP_QUEUE); --b->count;
            osal_irq_restore(key);
            if (!b->core.active || b->core.closing || packet.generation!=b->core.generation) {
                ++stats.stale; continue;
            }
            audio_result r=audio_ssap_receive(&b->core,packet.generation,packet.data,packet.length);
            if (r!=AUDIO_OK) ingress_fault(b,r);
        }
        if (b->core.active) {
            audio_result r=audio_ssap_poll(&b->core,now_ms()); if (r!=AUDIO_OK) result=r;
        }
        if (b->deferred && b->core.active && !b->core.pending && !b->core.closing && !b->core.faulted && same_link(b)) {
            b->deferred=0; ++stats.native_resumed; native_cs_task_send(b->link);
        }
    }
    polling=0;
    for(unsigned i=0;i<2;++i)if(bindings[i].used && bindings[i].detach_requested)
        (void)ws63_native_ssap_detach(bindings[i].lcid); /* pending FSM copies may still own it */
    return result;
}
audio_result ws63_native_ssap_close(uint16_t lcid)
{
    binding *b=find(lcid); return b?audio_ssap_close(&b->core):AUDIO_E_STATE;
}
audio_result ws63_native_ssap_detach(uint16_t lcid)
{
    binding *b=find(lcid); if (!b) return AUDIO_E_STATE;
    if (!task(b) || polling) return AUDIO_E_CONTEXT;
    if (same_link(b) || b->core.active || b->core.polling || b->native_pending) return AUDIO_E_BUSY;
    unsigned int key=osal_irq_lock();
    if (b->count) { osal_irq_restore(key); return AUDIO_E_BUSY; }
    b->used=0; b->link=NULL; b->deferred=0; osal_irq_restore(key); return AUDIO_OK;
}
audio_result ws63_native_ssap_quiescent(uint16_t lcid,uint32_t generation)
{
    if(osal_in_interrupt() || polling)return AUDIO_E_CONTEXT;
    if(tm_context_fault)return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    binding *b=find(lcid);
    if(b) {
        if(!task(b))return AUDIO_E_CONTEXT;
        return b->core.generation==generation?AUDIO_E_BUSY:AUDIO_E_STALE;
    }
    for(unsigned i=0;i<2;++i)if(bindings[i].watching && bindings[i].watch_lcid_known && bindings[i].lcid==lcid) {
        if(!task(&bindings[i]))return AUDIO_E_CONTEXT;
        if(bindings[i].watch_generation!=generation)return AUDIO_E_STALE;
        if(bindings[i].native_pending)return AUDIO_E_BUSY;
    }
    return cs_tl_find_by_lcid(1,lcid)?AUDIO_E_BUSY:AUDIO_OK;
}
audio_result ws63_native_ssap_local_idle(uint16_t lcid,uint32_t generation)
{
    if(osal_in_interrupt() || polling || tm_context_fault)return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    binding *b=find(lcid);if(!b)return AUDIO_E_STATE;
    if(!task(b))return AUDIO_E_CONTEXT;
    if(b->core.generation!=generation)return AUDIO_E_STALE;
    if(!same_link(b))return AUDIO_E_STALE;
    const audio_ssap *s=&b->core;
    if(b->ingress_error!=AUDIO_OK)return b->ingress_error;
    if(!s->active || s->closing || s->faulted || s->transport_error!=AUDIO_OK ||
       ((const uint8_t *)b->link)[30]!=2)return AUDIO_E_STATE;
    if(b->deferred || b->detach_requested || b->count || b->native_pending ||
       s->polling || s->invoking || s->pending || s->peer_pending || s->rx_count ||
       s->tx_count || s->deferred_serial || s->notification.active || !native_idle(b))return AUDIO_E_BUSY;
    for(unsigned i=0;i<3;i++)if(s->assembly[i].active)return AUDIO_E_BUSY;
    return AUDIO_OK;
}
/* Read-only bounded control tracing is supplied only by an explicit fixture.
 * The buffer remains borrowed; never retain or mutate it. */
__attribute__((weak)) void ws63_native_ssap_observe(uint16_t lcid,const uint8_t *p,uint16_t n)
{ (void)lcid;(void)p;(void)n; }
void __wrap_ssap_recv_tm_data_cbk(uint32_t type,void *message)
{
    /* This is the BORROWED transport indication before the vendor creates its
     * asynchronous copies. Copy owned methods/discovery/event NTF, generation at
     * ingress. Caller still owns/frees its envelope and buffer. Bound unowned
     * PDUs keep the original consumer behind a generation-checked FSM event. */
    if (!message) { ++stats.invalid; return; }
    uint8_t *msg=message;
    unsigned int key=osal_irq_lock();
    binding *b=find(u16(msg));
    if(!b)b=watched_ingress(u16(msg));
    if (!b) {
        osal_irq_restore(key); ++stats.delegated;
        __real_ssap_recv_tm_data_cbk(type,message); return;
    }
    if (osal_in_interrupt()) {
        ++stats.wrong_task; b->ingress_error=AUDIO_E_CONTEXT;
        osal_irq_restore(key); return; /* no allocator or application in ISR */
    }
    uint8_t *buffer=DECODE_POINTER(u32(msg+6));
    if (type!=7 || !buffer) {
        ++stats.invalid; b->ingress_error=AUDIO_E_DATA; osal_irq_restore(key); return;
    }
    uint16_t size=u16(buffer),offset=u16(buffer+2);
    if (size>1500 || offset>=size) {
        ++stats.invalid; b->ingress_error=AUDIO_E_DATA; osal_irq_restore(key); return;
    }
    const uint8_t *p=buffer+4u+offset;
    uint16_t length=(uint16_t)(size-offset);
#ifdef WS63_AUDIO_QUERY_RESPONDER
    ws63_query_responder_ingress(b->watch_generation,u16(msg),p,length);
#endif
    if(!b->used) { osal_irq_restore(key);++stats.delegated;native_enqueue(b,msg,buffer,size);return; }
    int owned=audio_ssap_owns(&b->core,p,length);
    if (!owned) {
        osal_irq_restore(key); ++stats.delegated;
        ws63_native_ssap_observe(u16(msg),p,length);
        native_enqueue(b,msg,buffer,size); return;
    }
    if (length>b->core.mtu) {
        ++stats.invalid; b->ingress_error=AUDIO_E_DATA; osal_irq_restore(key); return;
    }
    if (b->count==AUDIO_SSAP_QUEUE) {
        ++stats.queue_overflow;++stats.core_rx_full; b->ingress_error=AUDIO_E_QUEUE_FULL; osal_irq_restore(key); return;
    }
    ingress_packet *q=&b->ingress[(b->head+b->count)%AUDIO_SSAP_QUEUE];
    q->generation=b->core.generation; q->length=length; memcpy(q->data,p,length);
    ++b->count; ++stats.received; osal_irq_restore(key);
    ws63_native_ssap_event_trace(0,b->lcid,p,length);
}
void ws63_native_ssap_get_stats(ws63_native_ssap_stats *out)
{
    if (!out) return;
    unsigned int key=osal_irq_lock(); *out=stats; osal_irq_restore(key);
}
void __wrap_gle_ssap_delete_tl_link_by_addr(const uint8_t *address,uint32_t length,uint32_t reason)
{
    /* Both normal disconnect and device cleanup call this external boundary.
     * Close before native task callbacks/free; retain the gate during native
     * queue cancellation. Detach before the same LCID/address can be reused. */
    if (!address || length!=6) {
        __real_gle_ssap_delete_tl_link_by_addr(address,length,reason); return;
    }
    uint8_t peer[6]; memcpy(peer,address,sizeof(peer));
    binding *watch=watched_peer(peer);
    if(watch) {
        if(!task(watch) || polling) { watch->ingress_error=AUDIO_E_CONTEXT;++stats.wrong_task;++stats.detach_failed;return; }
        watch->watch_closing=1; /* invalidate BEFORE native deletion/callbacks */
    }
    uint16_t closing[2]; unsigned count=0;
    for (unsigned i=0;i<2;++i) {
        binding *b=&bindings[i];
        if (!b->used || !same_link(b) || memcmp((uint8_t *)b->link+16,peer,6)) continue;
        /* These native entry points must be serialized on Host. Do not run
         * application callbacks recursively or in an interrupt. A violating
         * caller cannot safely release a live referenced object. */
        if (!task(b) || polling) {
            unsigned int key=osal_irq_lock(); b->ingress_error=AUDIO_E_CONTEXT;
            ++stats.wrong_task; ++stats.detach_failed; osal_irq_restore(key); return;
        }
        closing[count++]=b->lcid;
        (void)audio_ssap_close(&b->core);
    }
    if (count) {
        ++stats.native_disconnect;
        (void)ws63_native_ssap_poll();
    }
    __real_gle_ssap_delete_tl_link_by_addr(peer,length,reason);
    for (unsigned i=0;i<count;++i) {
        binding *b=find(closing[i]);if(b)b->detach_requested=1;
        audio_result r=ws63_native_ssap_detach(closing[i]);
        if(r==AUDIO_E_BUSY)++stats.detach_deferred;
        else if(r!=AUDIO_OK)++stats.detach_failed;
    }
}
static int info_normalize(const uint8_t *link,const uint8_t *p,uint32_t n,uint8_t opcode,uint8_t out[6])
{
    /* Standard optional fields are packed, unlike this native revision's fixed
     * offsets. Normalize only the internal view, never rewrite the received
     * wire buffer or advertise unsupported extension/reliable capabilities. */
    if (!link || !p || n<2 || p[0]!=opcode) return 0;
    uint32_t expected=2u+((p[1]&1u)?2u:0u)+((p[1]&2u)?2u:0u)+((p[1]&4u)?4u:0u);
    if (n!=expected) return 0;
    unsigned offset=2;
    uint16_t mtu=u16(link+28),version=0;
    if (p[1]&1u) { mtu=u16(p+offset); offset+=2; }
    if (p[1]&2u) version=u16(p+offset);
    if (mtu<251 || u16(link+28)<251 || u16(link+28)>1500) return 0;
    /* The native local maximum is1500. A larger legal peer receive capacity
     * must not trigger its erroneous fallback to251; min(local,peer) is equal
     * to min(local,1500) here. The peer value on the wire is left untouched. */
    if (mtu>1500) mtu=1500;
    out[0]=opcode; out[1]=3; put16(out+2,mtu); put16(out+4,version);
    return 1;
}
static void info_mtu_changed(void *link,uint16_t lcid)
{
    if (cs_tl_find_by_lcid(1,lcid)!=link) return; /* callback may have closed it */
    binding *b=find(lcid);
    if (!b || b->link!=link) return;
    uint16_t mtu=u16((const uint8_t *)link+28);
    if (mtu<251 || mtu>AUDIO_SSAP_MTU) ingress_fault(b,AUDIO_E_UNSUPPORTED);
    else b->core.mtu=mtu;
}
void __wrap_ssapc_exchange_info_rsp_handle(void *link,const uint8_t *p,uint32_t n)
{
    if (!link || osal_in_interrupt()) { ++stats.wrong_task; return; }
    uint32_t address=u32((const uint8_t *)link+8);
    uint16_t lcid=u16((const uint8_t *)link+22);
    const uint8_t *native_task=address?DECODE_POINTER(address):NULL;
    /* The native dispatcher calls response handlers even without a matching
     * transaction. Never complete the head of a different client request. */
    if (!native_task || !(((const uint8_t *)link)[31]&1u) || (uintptr_t)DECODE_POINTER(u32(native_task+24))!=(uintptr_t)native_ssapc_exchange_info_task_send) {
        ++stats.info_unsolicited; return;
    }
    uint8_t normalized[6];
    if (!info_normalize(link,p,n,3,normalized)) {
        ++stats.info_rejected;
        __real_ssapc_exchange_info_rsp_handle(link,NULL,0); /* native failure completion */
        return;
    }
    ++stats.info_validated;
    __real_ssapc_exchange_info_rsp_handle(link,normalized,sizeof(normalized));
    info_mtu_changed(link,lcid);
}
void __wrap_ssaps_exchange_info_req_handle(void *link,const uint8_t *p,uint32_t n)
{
    if (!link || osal_in_interrupt()) { ++stats.wrong_task; return; }
    uint16_t lcid=u16((const uint8_t *)link+22);
    uint8_t normalized[6];
    if (!info_normalize(link,p,n,2,normalized)) {
        ++stats.info_rejected; cs_pdu_error_rsp(link,2,0,1); /* invalid PDU; leave MTU unchanged */
        return;
    }
    ++stats.info_validated;
    __real_ssaps_exchange_info_req_handle(link,normalized,sizeof(normalized));
    info_mtu_changed(link,lcid);
}
