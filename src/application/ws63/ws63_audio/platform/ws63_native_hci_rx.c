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
        gle_hci_clear_recv_buffer(link);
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
void ws63_native_hci_rx_get_stats(ws63_native_hci_rx_stats *out)
{
    if(!out)return;
    unsigned key=osal_irq_lock();*out=stats;osal_irq_restore(key);
}
