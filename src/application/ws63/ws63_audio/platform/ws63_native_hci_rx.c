#include "ws63_native_hci_rx.h"
#include "soc_osal.h"
#include "ws63_native_hci_timer.h"
#include <stddef.h>
#ifdef WS63_AUDIO_PARENT_AUTH
#include "ws63_native_security_queue.h"
#include "ws63_native_sm_timer.h"
#endif
/* Pinned Host/common/controller ABI; reconnect-order-abi artifacts. The common
 * native external ring has20 entries. RX envelopes and parameter requests use
 * the same metadata bound, not another data queue. Slots remain occupied until
 * BOTH the native consumer/cancel and the enqueue call have returned. */
#define HANDLES 32u
#define SLOTS 20u
typedef void (*event_fn)(void *,uint32_t,void *);
extern void *hci_fsminst;
extern void *g_gle_fsminst;
extern void *gle_device_link_get_by_rmt_addr(const uint8_t *);
extern void gle_connection_param_update(void *,uint32_t,void *);
extern void gle_fsm_free_arg(void *,uint32_t,void *);
extern uint8_t g_max_nb_active_link;
extern void *evt_task_comm_env_get(uint16_t);
extern uint8_t em_get_sed_type(uint16_t);
extern void hci_tl_gle_recv_acb_data_proc(void *,uint32_t,void *);
extern void fsm_free(void *,uint32_t,void *);
extern void gle_hci_clear_recv_buffer(void *);
extern void *__real_gle_device_link_remove(void *);
extern void __real_fsm_event_func_external(void *,event_fn,event_fn,void *,uint32_t);
typedef struct {
    void *instance,*argument,*env,*link;
    uint32_t epoch;
    uint16_t handle;
    uint8_t used,valid,parameter,sending,finished;
} packet;
static packet packets[SLOTS];
static uint32_t epochs[HANDLES];
static uint8_t closing[HANDLES];
static uint8_t context_fault;
static ws63_native_hci_rx_stats stats;
static ws63_native_hci_rx_stats parameter_queue_stats;
#ifdef WS63_AUDIO_HCI_FRAGMENT_PROBE
extern void *btos_new(uint32_t);
extern void __real_btos_free(void *);
extern void *gle_device_link_get_by_handle(uint16_t);
extern uint32_t gle_hci_acb_data_recv(void *,void *,uint32_t);
static struct {
    void *link,*payload,*node;
    uint32_t attempted,retained,payload_free,node_free,during_remove;
    unsigned clearing;
} probe;
void __wrap_btos_free(void *p)
{
    unsigned key=osal_irq_lock();
    if(p && p==probe.payload) {
        ++probe.payload_free;probe.payload=NULL;
        if(probe.clearing)++probe.during_remove;
    }
    if(p && p==probe.node) {
        ++probe.node_free;probe.node=NULL;
        if(probe.clearing)++probe.during_remove;
    }
    osal_irq_restore(key);__real_btos_free(p);
}
#endif
static uint16_t u16(const uint8_t *p) { return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
/* Pinned gle_dm_link_ui/gle_hci_data: native fragment-list head/tail at76/80.
 * Inspect only the two32-bit fields, never walk or independently free nodes. */
static int fragment_list_nonempty(const uint8_t *link)
{
    uint8_t any=0;
    for(unsigned i=76;i<84;++i)any|=link[i];
    return any!=0;
}
void *__wrap_gle_device_link_remove(void *link)
{
    unsigned key=osal_irq_lock();
    ++stats.link_removes;
    int valid=!osal_in_interrupt() && link &&
        (!stats.consumer_tid || stats.consumer_tid==osal_get_current_tid());
    if(valid && !stats.remove_tid)stats.remove_tid=osal_get_current_tid();
    int fragments=valid && fragment_list_nonempty(link);
    if(fragments)++stats.fragment_links;
    /* A retained fragment must have passed our native HCI consumer first. */
    if(fragments && !stats.consumer_tid)valid=0;
    if(!valid) { ++stats.fragment_faults;context_fault=1; }
    osal_irq_restore(key);
    if(valid && fragments) {
        /* The native synchronous removal still owns the live link here.
         * Do not run heap/list cleanup under IRQ lock or in an application
         * callback. Original clear frees payload+list node, then drains head. */
#ifdef WS63_AUDIO_HCI_FRAGMENT_PROBE
        if(probe.link==link)probe.clearing=1;
#endif
        gle_hci_clear_recv_buffer(link);
#ifdef WS63_AUDIO_HCI_FRAGMENT_PROBE
        probe.clearing=0;
#endif
        key=osal_irq_lock();
        if(fragment_list_nonempty(link)) { ++stats.fragment_faults;context_fault=1; }
        else ++stats.fragment_cleared;
        osal_irq_restore(key);
    }
    /* Keep native QoS cleanup, unlinking and return value. Its caller owns and
     * frees the link afterward. Wrong context preserves native behavior but
     * forbids a new audio generation; it is not a successful fragment repair. */
    return __real_gle_device_link_remove(link);
}
/* Actual queued buffer: size/offset followed by data. HCI type has already
 * been consumed. This only identifies the handle; original validates payload. */
static int identify(const uint8_t *buffer,uint16_t *handle)
{
    if(!buffer)return 0;
    uint16_t size=u16(buffer),offset=u16(buffer+2);
    if(size<offset || (unsigned)(size-offset)<5u)return 0;
    const uint8_t *p=buffer+4u+offset;
    if(u16(p+2)!=(unsigned)(size-offset)-4u)return 0;
    *handle=(uint16_t)(u16(p)&0xfffu);return 1;
}
static int current(const packet *q)
{
    return q->valid && q->handle<HANDLES && q->handle<g_max_nb_active_link &&
        !closing[q->handle] && epochs[q->handle]!=UINT32_MAX && epochs[q->handle]==q->epoch &&
        evt_task_comm_env_get(q->handle)==q->env && em_get_sed_type(q->handle)==7 &&
        (!q->parameter || gle_device_link_get_by_rmt_addr((const uint8_t *)q->argument+4)==q->link);
}
static void packet_retire(packet *q,ws63_native_hci_rx_stats *st)
{
    if(q->finished && !q->sending) { q->argument=NULL;q->used=0;--st->pending; }
}
static void hci_rx_finish(packet *q,void *instance,uint32_t event,int cancelled)
{
    unsigned key=osal_irq_lock();
    ws63_native_hci_rx_stats *st=q->parameter?&parameter_queue_stats:&stats;
    if(osal_in_interrupt()) {
        ++st->context_errors;context_fault=1;osal_irq_restore(key);return;
    }
    if(!q->used || q->finished) { ++st->context_errors;context_fault=1;osal_irq_restore(key);return; }
    if(!cancelled) {
        if(!st->consumer_tid)st->consumer_tid=osal_get_current_tid();
        if((stats.remove_tid && stats.remove_tid!=st->consumer_tid) ||
           (stats.consumer_tid && stats.consumer_tid!=st->consumer_tid) ||
           (parameter_queue_stats.consumer_tid && parameter_queue_stats.consumer_tid!=st->consumer_tid)) {
            ++st->context_errors;context_fault=1;osal_irq_restore(key);return;
        }
        if(st->consumer_tid!=osal_get_current_tid()) {
            ++st->context_errors;context_fault=1;osal_irq_restore(key);return;
        }
    }
    int valid=!cancelled && !context_fault && instance && instance==q->instance &&
        instance==(q->parameter?g_gle_fsminst:hci_fsminst) && current(q);
    void *argument=q->argument;
    int parameter=q->parameter;
    if(valid)++st->executed;
    else { ++st->discarded;if(cancelled)++st->cancelled; }
    osal_irq_restore(key);
    if(parameter) {
        if(valid)gle_connection_param_update(instance,event,argument);
        else gle_fsm_free_arg(instance,event,argument);
    } else {
        if(valid)hci_tl_gle_recv_acb_data_proc(instance,event,argument);
        else fsm_free(instance,event,argument);
    }
    /* The native consumer may TRANSFER fragments to its link's list or emit a
     * TM envelope. Never free the buffer again after invoking that consumer. */
    key=osal_irq_lock();q->finished=1;packet_retire(q,st);osal_irq_restore(key);
}
static void hci_rx_execute(void *instance,uint32_t event,void *argument)
{ hci_rx_finish(argument,instance,event,0); }
static void hci_rx_cancel(void *instance,uint32_t event,void *argument)
{ hci_rx_finish(argument,instance,event,1); }
void __wrap_fsm_event_func_external(void *instance,event_fn run,event_fn cleanup,void *argument,uint32_t flag)
{
    if(ws63_native_hci_timer_fallback(instance,run,cleanup,argument,flag))return;
#ifdef WS63_AUDIO_PARENT_AUTH
    if(ws63_native_sm_timer_fallback(instance,run,cleanup,argument,flag))return;
    if(ws63_native_security_queue_post(instance,run,cleanup,argument,flag))return;
#endif
    int parameter=run==gle_connection_param_update;
    if(run!=hci_tl_gle_recv_acb_data_proc && !parameter) {
        __real_fsm_event_func_external(instance,run,cleanup,argument,flag);return;
    }
    unsigned key=osal_irq_lock();
    ws63_native_hci_rx_stats *st=parameter?&parameter_queue_stats:&stats;
    int irq=osal_in_interrupt();
    int bad_abi=cleanup!=(parameter?gle_fsm_free_arg:fsm_free) || flag!=1 || g_max_nb_active_link>HANDLES;
    if(irq || bad_abi) {
        ++st->context_errors;context_fault=1;
    }
    packet *q=NULL;
    for(unsigned i=0;i<SLOTS;++i)if(!packets[i].used) { q=&packets[i];break; }
    if(!q) {
        ++st->rejected;
        if(irq || parameter)context_fault=1;
        osal_irq_restore(key);
        /* Same single-buffer ownership as native ring cancellation. An invalid
         * ISR producer cannot release heap storage: latch failure, require reset. */
        if(!irq && !bad_abi)cleanup(NULL,221,argument);
        return;
    }
    q->used=1;q->instance=instance;q->argument=argument;q->env=NULL;q->link=NULL;q->valid=0;q->handle=UINT16_MAX;q->epoch=0;
    q->sending=1;q->finished=0;
    q->parameter=(uint8_t)parameter;
    ++st->pending;if(st->pending>st->high)st->high=st->pending;
    if(irq || bad_abi) { osal_irq_restore(key);return; } /* retained; no guessed cleanup */
    if(!st->producer_tid)st->producer_tid=osal_get_current_tid();
    else if(parameter && st->producer_tid!=osal_get_current_tid())st->producer_tid=-1;
    uint16_t handle=0;
    int identified=0;
    if(parameter && argument) {
        /* Pinned native23B request: peer address at4. Resolve the native link
         * under the IRQ lock, capture its ACB and existing destruction epoch.
         * Never infer lifetime from a reusable address/handle alone. The
         * original consumer owns/frees the request and may enqueue HCI work;
         * return here covers ONLY this first queue, not HCI/LLCP completion. */
        const uint8_t *link=gle_device_link_get_by_rmt_addr((const uint8_t *)argument+4);
        if(link) { q->link=(void *)link;handle=u16(link+18);identified=1; }
    } else if(!parameter)identified=identify(argument,&handle);
    if(identified && handle<HANDLES && handle<g_max_nb_active_link) {
        q->handle=handle;q->epoch=epochs[handle];q->env=evt_task_comm_env_get(handle);
        q->valid=(uint8_t)(q->env && !closing[handle] && epochs[handle]!=UINT32_MAX && em_get_sed_type(handle)==7);
    }
    if(!q->valid)++st->invalid;
    ++st->queued;osal_irq_restore(key);
    __real_fsm_event_func_external(instance,hci_rx_execute,hci_rx_cancel,q,flag);
    key=osal_irq_lock();q->sending=0;packet_retire(q,st);osal_irq_restore(key);
}
void ws63_native_parameter_queue_get_stats(ws63_native_hci_rx_stats *out)
{
    if(!out)return;
    unsigned key=osal_irq_lock();*out=parameter_queue_stats;osal_irq_restore(key);
}
void ws63_native_hci_rx_retire(uint16_t acb)
{
    unsigned key=osal_irq_lock();
    if(acb<HANDLES) {
        closing[acb]=1;
        if(epochs[acb]!=UINT32_MAX)++epochs[acb];
        if(epochs[acb]==UINT32_MAX)++stats.epoch_exhausted;
    }
    osal_irq_restore(key);
}
void ws63_native_hci_rx_retire_all(void)
{
    unsigned key=osal_irq_lock();
    for(unsigned i=0;i<HANDLES;++i) {
        closing[i]=1;
        if(epochs[i]!=UINT32_MAX)++epochs[i];
        if(epochs[i]==UINT32_MAX)++stats.epoch_exhausted;
    }
    osal_irq_restore(key);
}
void ws63_native_hci_rx_retired(uint16_t acb)
{
    unsigned key=osal_irq_lock();
    if(acb<HANDLES) {
        if(acb>=g_max_nb_active_link || !evt_task_comm_env_get(acb) || em_get_sed_type(acb)!=7)closing[acb]=0;
        else { ++stats.context_errors;context_fault=1; } /* destructor did not establish absence */
    }
    osal_irq_restore(key);
}
void ws63_native_hci_rx_retired_all(void)
{
    for(uint16_t i=0;i<HANDLES;++i)ws63_native_hci_rx_retired(i);
}
audio_result ws63_native_hci_rx_quiescent(uint16_t acb)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(context_fault || (stats.consumer_tid && stats.consumer_tid!=osal_get_current_tid()) ||
       (parameter_queue_stats.consumer_tid && parameter_queue_stats.consumer_tid!=osal_get_current_tid()))r=AUDIO_E_CONTEXT;
    else if(acb>=HANDLES || g_max_nb_active_link>HANDLES || epochs[acb]==UINT32_MAX)r=AUDIO_E_RESOURCE;
    else if(closing[acb])r=AUDIO_E_BUSY;
    else for(unsigned i=0;i<SLOTS;++i)if(packets[i].used && packets[i].handle==acb) { r=AUDIO_E_BUSY;break; }
    osal_irq_restore(key);return r;
}
audio_result ws63_native_hci_rx_all_quiescent(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(context_fault || (stats.consumer_tid && stats.consumer_tid!=osal_get_current_tid()) ||
       (parameter_queue_stats.consumer_tid && parameter_queue_stats.consumer_tid!=osal_get_current_tid()))r=AUDIO_E_CONTEXT;
    else if(g_max_nb_active_link>HANDLES)r=AUDIO_E_RESOURCE;
    else {
        for(unsigned i=0;i<HANDLES;++i) {
            if(epochs[i]==UINT32_MAX) { r=AUDIO_E_RESOURCE;break; }
            if(closing[i])r=AUDIO_E_BUSY;
        }
        if(r==AUDIO_OK)for(unsigned i=0;i<SLOTS;++i)if(packets[i].used) { r=AUDIO_E_BUSY;break; }
    }
    osal_irq_restore(key);return r;
}
void ws63_native_hci_rx_get_stats(ws63_native_hci_rx_stats *out)
{
    if(!out)return;
    unsigned key=osal_irq_lock();*out=stats;osal_irq_restore(key);
}
#ifdef WS63_AUDIO_HCI_FRAGMENT_PROBE
audio_result ws63_native_hci_fragment_probe(uint16_t acb)
{
    if(osal_in_interrupt() || !stats.consumer_tid || stats.consumer_tid!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(probe.attempted || context_fault)return AUDIO_E_STATE;
    audio_result quiet=ws63_native_hci_rx_quiescent(acb);
    if(quiet!=AUDIO_OK)return quiet;
    uint8_t *link=gle_device_link_get_by_handle(acb);
    if(!link || fragment_list_nonempty(link))return AUDIO_E_BUSY;
    ++probe.attempted;probe.link=link;
    /* Pinned native buffer ABI: size4,offset0,four test payload bytes. Flag1
     * retains an incomplete first fragment; it cannot reach SSAP/TM or PCM.
     * Called after public audio RELEASE, before normal parent disconnect. */
    uint8_t *payload=btos_new(8);
    if(!payload)return AUDIO_E_RESOURCE;
    payload[0]=4;payload[1]=0;payload[2]=0;payload[3]=0;
    payload[4]=0x71;payload[5]=0x63;payload[6]=0xa5;payload[7]=0x5a;
    probe.payload=payload;
    uint32_t native=gle_hci_acb_data_recv(link,payload,1);
    if(native || probe.payload_free || !fragment_list_nonempty(link))return AUDIO_E_RESOURCE;
    uint32_t head=(uint32_t)u16(link+76)|((uint32_t)u16(link+78)<<16);
    uint32_t tail=(uint32_t)u16(link+80)|((uint32_t)u16(link+82)<<16);
    if(head<8 || head!=tail || link[34]!=1)return AUDIO_E_RESOURCE;
    probe.node=(void *)(uintptr_t)(head-8u);probe.retained=1;
    osal_printk("[AUDIOCTRL] HCI_FRAGMENT_PROBE acb=%u retained=1 payload_bytes=4 fragment_flag=1 tid=%ld scope=native-only irq=0\r\n",acb,osal_get_current_tid());
    return AUDIO_OK; /* Native owns both allocations; no probe-side free. */
}
audio_result ws63_native_hci_fragment_probe_report(void)
{
    if(osal_in_interrupt() || stats.consumer_tid!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    int ok=probe.attempted==1 && probe.retained==1 && probe.payload_free==1 &&
        probe.node_free==1 && probe.during_remove==2 && !probe.payload && !probe.node;
    osal_printk("[AUDIOCTRL] HCI_FRAGMENT_PROBE_RESULT attempted=%u retained=%u payload_free=%u node_free=%u during_remove=%u pass=%u scope=native-only irq=0\r\n",
        probe.attempted,probe.retained,probe.payload_free,probe.node_free,probe.during_remove,(unsigned)ok);
    return ok?AUDIO_OK:AUDIO_E_RESOURCE;
}
#endif
