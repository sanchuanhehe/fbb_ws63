#include "ws63_native_hci_rx.h"
#include "soc_osal.h"
#include <stddef.h>
/* Pinned Host/common/controller ABI; reconnect-order-abi artifacts. The common
 * native external ring has20 entries. This is metadata only, not another data
 * queue. A slot remains occupied through the original callback's return. */
#define HANDLES 32u
#define SLOTS 20u
typedef void (*event_fn)(void *,uint32_t,void *);
extern void *hci_fsminst;
extern uint8_t g_max_nb_active_link;
extern void *evt_task_comm_env_get(uint16_t);
extern uint8_t em_get_sed_type(uint16_t);
extern void hci_tl_gle_recv_acb_data_proc(void *,uint32_t,void *);
extern void fsm_free(void *,uint32_t,void *);
extern void gle_hci_clear_recv_buffer(void *);
extern void *__real_gle_device_link_remove(void *);
extern void __real_fsm_event_func_external(void *,event_fn,event_fn,void *,uint32_t);
typedef struct {
    void *instance,*argument,*env;
    uint32_t epoch;
    uint16_t handle;
    uint8_t used,valid;
} packet;
static packet packets[SLOTS];
static uint32_t epochs[HANDLES];
static uint8_t closing[HANDLES];
static uint8_t context_fault;
static ws63_native_hci_rx_stats stats;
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
        evt_task_comm_env_get(q->handle)==q->env && em_get_sed_type(q->handle)==7;
}
static void hci_rx_finish(packet *q,void *instance,uint32_t event,int cancelled)
{
    unsigned key=osal_irq_lock();
    if(osal_in_interrupt()) {
        ++stats.context_errors;context_fault=1;osal_irq_restore(key);return;
    }
    if(!q->used) { ++stats.context_errors;context_fault=1;osal_irq_restore(key);return; }
    if(!cancelled) {
        if(!stats.consumer_tid)stats.consumer_tid=osal_get_current_tid();
        if(stats.remove_tid && stats.remove_tid!=stats.consumer_tid) {
            ++stats.context_errors;context_fault=1;
        }
        if(stats.consumer_tid!=osal_get_current_tid()) {
            ++stats.context_errors;context_fault=1;osal_irq_restore(key);return;
        }
    }
    int valid=!cancelled && !context_fault && instance && instance==q->instance && instance==hci_fsminst && current(q);
    void *argument=q->argument;
    if(valid)++stats.executed;
    else { ++stats.discarded;if(cancelled)++stats.cancelled; }
    osal_irq_restore(key);
    if(valid)hci_tl_gle_recv_acb_data_proc(instance,event,argument);
    else fsm_free(instance,event,argument);
    /* The native consumer may TRANSFER fragments to its link's list or emit a
     * TM envelope. Never free the buffer again after invoking that consumer. */
    key=osal_irq_lock();q->argument=NULL;q->used=0;--stats.pending;osal_irq_restore(key);
}
static void hci_rx_execute(void *instance,uint32_t event,void *argument)
{ hci_rx_finish(argument,instance,event,0); }
static void hci_rx_cancel(void *instance,uint32_t event,void *argument)
{ hci_rx_finish(argument,instance,event,1); }
void __wrap_fsm_event_func_external(void *instance,event_fn run,event_fn cleanup,void *argument,uint32_t flag)
{
    if(run!=hci_tl_gle_recv_acb_data_proc) {
        __real_fsm_event_func_external(instance,run,cleanup,argument,flag);return;
    }
    unsigned key=osal_irq_lock();
    int irq=osal_in_interrupt();
    int bad_abi=cleanup!=fsm_free || flag!=1 || g_max_nb_active_link>HANDLES;
    if(irq || bad_abi) {
        ++stats.context_errors;context_fault=1;
    }
    packet *q=NULL;
    for(unsigned i=0;i<SLOTS;++i)if(!packets[i].used) { q=&packets[i];break; }
    if(!q) {
        ++stats.rejected;
        if(irq)context_fault=1;
        osal_irq_restore(key);
        /* Same single-buffer ownership as native ring cancellation. An invalid
         * ISR producer cannot release heap storage: latch failure, require reset. */
        if(!irq && !bad_abi)fsm_free(NULL,221,argument);
        return;
    }
    q->used=1;q->instance=instance;q->argument=argument;q->env=NULL;q->valid=0;q->handle=UINT16_MAX;q->epoch=0;
    ++stats.pending;if(stats.pending>stats.high)stats.high=stats.pending;
    if(irq || bad_abi) { osal_irq_restore(key);return; } /* retained; no guessed cleanup */
    if(!stats.producer_tid)stats.producer_tid=osal_get_current_tid();
    uint16_t handle=0;
    if(identify(argument,&handle) && handle<HANDLES && handle<g_max_nb_active_link) {
        q->handle=handle;q->epoch=epochs[handle];q->env=evt_task_comm_env_get(handle);
        q->valid=(uint8_t)(q->env && !closing[handle] && epochs[handle]!=UINT32_MAX && em_get_sed_type(handle)==7);
    }
    if(!q->valid)++stats.invalid;
    ++stats.queued;osal_irq_restore(key);
    __real_fsm_event_func_external(instance,hci_rx_execute,hci_rx_cancel,q,flag);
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
    if(context_fault || (stats.consumer_tid && stats.consumer_tid!=osal_get_current_tid()))r=AUDIO_E_CONTEXT;
    else if(acb>=HANDLES || g_max_nb_active_link>HANDLES || epochs[acb]==UINT32_MAX)r=AUDIO_E_RESOURCE;
    else if(closing[acb])r=AUDIO_E_BUSY;
    else for(unsigned i=0;i<SLOTS;++i)if(packets[i].used && packets[i].handle==acb) { r=AUDIO_E_BUSY;break; }
    osal_irq_restore(key);return r;
}
audio_result ws63_native_hci_rx_all_quiescent(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(context_fault || (stats.consumer_tid && stats.consumer_tid!=osal_get_current_tid()))r=AUDIO_E_CONTEXT;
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
