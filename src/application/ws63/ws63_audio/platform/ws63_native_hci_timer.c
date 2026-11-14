#include "ws63_native_hci_timer.h"
#include "ws63_native_hci_owner.h"
#include "soc_osal.h"
#include "cmsis_os2.h"
#ifdef WS63_AUDIO_PARENT_AUTH
#include "ws63_native_sm_timer.h"
#endif
#include <stddef.h>
/* Selected pinned Host command timers only. Kernel and Host queues carry an
 * immutable integer token, never a freed native timer-node/payload pointer. */
#define TIMER_SLOTS 8u
#define TOKEN_MAX (UINT32_MAX>>3)
extern void *hci_fsminst,*g_gle_fsminst;
extern void gle_hci_command_rtx(void *,uint32_t,void *);
extern void gle_fsm_free_arg(void *,uint32_t,void *);
extern void *gle_hci_command_error_new(void *,uint32_t);
extern void gle_hci_command_remove(void *,void *,uint32_t,uint32_t);
extern void btos_free(void *);
extern uint32_t LOS_MS2Tick(uint32_t);
extern void __real_fsm_event_func_external(void *,ws63_hci_timer_event,ws63_hci_timer_event,void *,uint32_t);
extern void *__real_timer_add_lite(void *,uint32_t,uint32_t,ws63_hci_timer_event,void *,const char *,uint32_t);
extern void *__real_timer_del_lite(void *);
extern void __real_timer_del_free_lite(void **);
extern void *__real_timer_restart_lite(void *,void *,uint32_t,uint32_t,ws63_hci_timer_event,void *,const char *,uint32_t);
typedef struct {
    void *node,*argument,*instance;
    osTimerId_t kernel;
    uint32_t node_serial,token,event;
    uint16_t opcode;
    uint8_t used,creating,armed,queued,sending,executing,deleting,failed_create,callbacks;
} timer_ticket;
static timer_ticket timers[TIMER_SLOTS];
static ws63_native_hci_timer_stats timer_stats;
static uint32_t token_serial;
static uint16_t opcode_of(const void *argument)
{
    const uint8_t *p=argument;
    return p?(uint16_t)(p[2]|((uint16_t)p[3]<<8)):0;
}
static int timer_selected(ws63_hci_timer_event fn,const void *arg)
{
    if(fn!=gle_hci_command_rtx)return 0;
    uint16_t op=opcode_of(arg);
    return (op==0x1807u || op==0x1808u || op==0x409u
#ifdef WS63_AUDIO_PARENT_AUTH
        || ws63_hci_security_opcode_class(op)<WS63_HCI_SECURITY_COUNT
#endif
        );
}
static int host_context(void)
{
    if(osal_in_interrupt() || (timer_stats.owner_tid && timer_stats.owner_tid!=osal_get_current_tid())) {
        ++timer_stats.failures;return 0;
    }
    return 1;
}
static timer_ticket *by_token(uintptr_t token)
{
    if(token>UINT32_MAX || !token)return NULL;
    timer_ticket *t=&timers[token&7u];
    return t->used && t->token==(uint32_t)token?t:NULL;
}
static timer_ticket *by_handle(void *handle)
{
    if(!handle)return NULL;
    for(unsigned i=0;i<TIMER_SLOTS;++i)if(timers[i].used && timers[i].kernel==handle)return &timers[i];
    return NULL;
}
static void timer_release(timer_ticket *t)
{
    if(t->used && !t->argument && !t->kernel && !t->creating && !t->queued &&
       !t->sending && !t->executing && !t->deleting && !t->callbacks) {
#ifdef WS63_AUDIO_PARENT_AUTH
        unsigned security=ws63_hci_security_opcode_class(t->opcode);
        if(security<WS63_HCI_SECURITY_COUNT)++timer_stats.security[security].finished;
#endif
        t->used=0;--timer_stats.pending;
    }
}
static int delete_kernel(timer_ticket *t)
{
    unsigned k=osal_irq_lock();osTimerId_t handle=t->kernel;
    if(!handle) { osal_irq_restore(k);return 1; }
    if(t->deleting) { ++timer_stats.failures;osal_irq_restore(k);return 0; }
    t->deleting=1;t->armed=0;osal_irq_restore(k);
    osStatus_t r=osTimerDelete(handle);
    k=osal_irq_lock();t->deleting=0;
    if(r==osOK) { t->kernel=NULL;++timer_stats.deleted; }
    else ++timer_stats.failures; /* keep possibly referenced resource */
    osal_irq_restore(k);return r==osOK;
}
static void timer_finish(void *instance,uint32_t event,void *argument,int cancelled)
{
    (void)event;unsigned k=osal_irq_lock();timer_ticket *t=by_token((uintptr_t)argument);
    if(!t || !t->queued) { ++timer_stats.stale;osal_irq_restore(k);return; }
    if(osal_in_interrupt() || t->creating || t->executing || (!cancelled && !host_context())) {
        ++timer_stats.failures;osal_irq_restore(k);return;
    }
    t->queued=0;t->executing=1;
    void *payload=t->argument,*node=t->node;
    int valid=!cancelled && instance==t->instance &&
        (instance==hci_fsminst || instance==g_gle_fsminst) && payload &&
        ws63_native_hci_owner_timer_current(node,t->node_serial,t->opcode);
    t->argument=NULL;
    if(cancelled) { ++timer_stats.cancelled;++timer_stats.failures; }
    else if(!valid && payload)++timer_stats.stale;
    osal_irq_restore(k);
    /* No opcode search: the native error packet/removal operate on the exact
     * still-owned command. Mirror pinned rtx's payload/error/free ordering. */
    if(payload)btos_free(payload);
    if(valid) {
        void *response=gle_hci_command_error_new(node,13);
        if(response) {
            ((uint8_t *)node)[8]=0xee;((uint8_t *)node)[9]=0;
            gle_hci_command_remove(node,response,6,258);
            k=osal_irq_lock();++timer_stats.executed;
#ifdef WS63_AUDIO_PARENT_AUTH
            unsigned security=ws63_hci_security_opcode_class(t->opcode);
            if(security<WS63_HCI_SECURITY_COUNT)++timer_stats.security[security].timeout;
#endif
            osal_irq_restore(k);
        } else { k=osal_irq_lock();++timer_stats.failures;osal_irq_restore(k); }
    }
    /* Normal remove calls our delete first; cancellation and stale expiry
     * also retire their kernel timer without executing a new command. */
    (void)delete_kernel(t);
    k=osal_irq_lock();t->executing=0;timer_release(t);osal_irq_restore(k);
}
static void timer_execute(void *i,uint32_t e,void *a) { timer_finish(i,e,a,0); }
static void timer_cancel(void *i,uint32_t e,void *a) { timer_finish(i,e,a,1); }
static void timer_enqueue(timer_ticket *t)
{
    unsigned k=osal_irq_lock();
    if(t->queued || t->sending || t->executing) { ++timer_stats.failures;osal_irq_restore(k);return; }
    t->queued=1;t->sending=1;++timer_stats.queued;
    void *instance=t->instance;uintptr_t token=t->token;osal_irq_restore(k);
    __real_fsm_event_func_external(instance,timer_execute,timer_cancel,(void *)token,1);
    k=osal_irq_lock();t->sending=0;timer_release(t);osal_irq_restore(k);
}
static void timer_expired(void *argument)
{
    unsigned k=osal_irq_lock();timer_ticket *t=by_token((uintptr_t)argument);
    if(!t || !t->armed) { ++timer_stats.stale;osal_irq_restore(k);return; }
    if(osal_in_interrupt()) { ++timer_stats.failures;osal_irq_restore(k);return; }
    t->armed=0;++t->callbacks;osal_irq_restore(k);timer_enqueue(t);
    k=osal_irq_lock();--t->callbacks;timer_release(t);osal_irq_restore(k);
}
static void *timer_add_owned(void *instance,uint32_t ms,uint32_t event,void *argument,uint32_t flag,
                 void *node,uint32_t node_serial)
{
    unsigned k=osal_irq_lock();
    if(!host_context() || instance!=hci_fsminst || !ms || event!=1 || flag!=1 || !node || !node_serial) {
        ++timer_stats.failures;osal_irq_restore(k);return NULL;
    }
    if(!timer_stats.owner_tid)timer_stats.owner_tid=osal_get_current_tid();
    /* Native publishes node+28 only after add returns. Reject a reentrant
     * second add during that gap; a retired queued token may share identity
     * with a restart only after both payload and kernel were relinquished. */
    for(unsigned n=0;n<TIMER_SLOTS;++n) {
        timer_ticket *prior=&timers[n];
        if(prior->used && prior->node==node && prior->node_serial==node_serial &&
           (prior->argument || prior->kernel || prior->creating || prior->executing)) {
            ++timer_stats.failures;osal_irq_restore(k);return NULL;
        }
    }
    unsigned slot=0;while(slot<TIMER_SLOTS && timers[slot].used)++slot;
    if(slot==TIMER_SLOTS || token_serial==TOKEN_MAX) {
        ++timer_stats.failures;osal_irq_restore(k);return NULL;
    }
    timer_ticket *t=&timers[slot];
    *t=(timer_ticket){.used=1,.creating=1,.node=node,.node_serial=node_serial,
        .instance=instance,.argument=argument,.event=event,.opcode=opcode_of(argument),
        .token=(++token_serial<<3)|slot};
    ++timer_stats.pending;if(timer_stats.pending>timer_stats.high)timer_stats.high=timer_stats.pending;
    uintptr_t token=t->token;osal_irq_restore(k);
    osTimerId_t handle=osTimerNew(timer_expired,osTimerOnce,(void *)token,NULL);
    k=osal_irq_lock();t->kernel=handle;t->armed=handle!=NULL;osal_irq_restore(k);
    osStatus_t started=handle?osTimerStart(handle,LOS_MS2Tick(ms)):osErrorResource;
    if(started!=osOK && handle)(void)delete_kernel(t);
    k=osal_irq_lock();t->creating=0;
    if(started==osOK)++timer_stats.created;
    else { ++timer_stats.create_failed;t->armed=0;t->failed_create=1;handle=NULL; }
#ifdef WS63_AUDIO_PARENT_AUTH
    unsigned security=ws63_hci_security_opcode_class(t->opcode);
    if(security<WS63_HCI_SECURITY_COUNT) {
        if(started==osOK)++timer_stats.security[security].started;
        else ++timer_stats.security[security].create_failed;
    }
#endif
    osal_irq_restore(k);return handle; /* NULL preserves original queued fallback */
}
void *__wrap_timer_add_lite(void *i,uint32_t ms,uint32_t event,ws63_hci_timer_event fn,
                           void *arg,const char *name,uint32_t flag)
{
#ifdef WS63_AUDIO_PARENT_AUTH
    void *sm_handle=NULL;
    if(ws63_native_sm_timer_add(i,ms,event,fn,arg,flag,&sm_handle))return sm_handle;
#endif
    if(!timer_selected(fn,arg))return __real_timer_add_lite(i,ms,event,fn,arg,name,flag);
    void *node=NULL;uint32_t serial=0;
    if(ws63_native_hci_owner_timer_claim(opcode_of(arg),&node,&serial)!=AUDIO_OK) {
        unsigned k=osal_irq_lock();++timer_stats.failures;osal_irq_restore(k);return NULL;
    }
    return timer_add_owned(i,ms,event,arg,flag,node,serial);
}
void *__wrap_timer_del_lite(void *handle)
{
#ifdef WS63_AUDIO_PARENT_AUTH
    int sm_deleted=0;
    if(ws63_native_sm_timer_delete(handle,&sm_deleted))return NULL;
#endif
    unsigned k=osal_irq_lock();timer_ticket *t=by_handle(handle);
    if(!t) { osal_irq_restore(k);return __real_timer_del_lite(handle); }
    if(!host_context()) { osal_irq_restore(k);return NULL; }
    t->armed=0;osal_irq_restore(k);
    if(!delete_kernel(t))return NULL;
    k=osal_irq_lock();void *arg=t->argument;t->argument=NULL;timer_release(t);osal_irq_restore(k);
    return arg; /* original remove/clear owns this free, queued token owns none */
}
void __wrap_timer_del_free_lite(void **reference)
{
    /* The native helper calls timer_del_lite inside fsm.c.obj; --wrap on only
     * the inner symbol does not intercept that edge. Do not hand an owned
     * kernel handle to the native helper's 28-byte-node interpretation. */
    if(!reference)return;
#ifdef WS63_AUDIO_PARENT_AUTH
    if(ws63_native_sm_timer_dispose(reference))return;
#endif
    unsigned k=osal_irq_lock();void *handle=*reference;timer_ticket *t=by_handle(handle);
    if(!t) { osal_irq_restore(k);__real_timer_del_free_lite(reference);return; }
    if(!host_context()) { osal_irq_restore(k);return; }
    uint32_t token=t->token;osal_irq_restore(k);
    void *argument=__wrap_timer_del_lite(handle);
    k=osal_irq_lock();
    /* A failed deletion must retain the native field and possibly referenced
     * payload. Token comparison also rejects unexpected slot reuse/reentry. */
    if(t->token==token && !t->kernel && *reference==handle)*reference=NULL;
    else ++timer_stats.failures;
    osal_irq_restore(k);
    if(argument)btos_free(argument);
}
void *__wrap_timer_restart_lite(void *old,void *i,uint32_t ms,uint32_t event,
    ws63_hci_timer_event fn,void *arg,const char *name,uint32_t flag)
{
#ifdef WS63_AUDIO_PARENT_AUTH
    void *sm_handle=NULL;
    if(ws63_native_sm_timer_restart(old,i,ms,event,fn,arg,flag,&sm_handle))return sm_handle;
#endif
    if(!timer_selected(fn,arg)) {
        unsigned k=osal_irq_lock();int owned=by_handle(old)!=NULL;
        if(owned)++timer_stats.failures;
        osal_irq_restore(k);
        return owned?NULL:__real_timer_restart_lite(old,i,ms,event,fn,arg,name,flag);
    }
    if(!old)return __wrap_timer_add_lite(i,ms,event,fn,arg,name,flag);
    unsigned k=osal_irq_lock();timer_ticket *t=by_handle(old);
    if(!t || !host_context() || !ws63_native_hci_owner_timer_current(t->node,t->node_serial,opcode_of(arg))) {
        ++timer_stats.failures;osal_irq_restore(k);return NULL;
    }
    void *node=t->node;uint32_t serial=t->node_serial;osal_irq_restore(k);
    void *previous=__wrap_timer_del_lite(old);if(previous)btos_free(previous);
    k=osal_irq_lock();int deleted=!t->kernel;osal_irq_restore(k);
    if(!deleted)return NULL;
    return timer_add_owned(i,ms,event,arg,flag,node,serial);
}
int ws63_native_hci_timer_fallback(void *i,ws63_hci_timer_event fn,ws63_hci_timer_event cleanup,void *arg,uint32_t flag)
{
    if(!timer_selected(fn,arg))return 0;
    unsigned k=osal_irq_lock();timer_ticket *t=NULL;
    for(unsigned n=0;n<TIMER_SLOTS;++n)if(timers[n].used && timers[n].argument==arg && timers[n].failed_create) { t=&timers[n];break; }
    int valid=host_context() && flag==1 && cleanup==gle_fsm_free_arg && i==g_gle_fsminst;
    if(t && valid) { t->failed_create=0;t->instance=i;osal_irq_restore(k);timer_enqueue(t);return 1; }
    ++timer_stats.failures;osal_irq_restore(k);
    /* ABI-valid unqueued payload has no future native reader; malformed/ISR
     * ownership remains quarantined. Never invoke original opcode-only rtx. */
    if(!t && valid)cleanup(NULL,221,arg);
    return 1;
}
audio_result ws63_native_hci_timer_quiescent(void)
{
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(osal_in_interrupt() || (timer_stats.owner_tid && timer_stats.owner_tid!=osal_get_current_tid()))r=AUDIO_E_CONTEXT;
    else if(timer_stats.failures)r=AUDIO_E_RESOURCE;
    else if(timer_stats.pending)r=AUDIO_E_BUSY;
    osal_irq_restore(k);return r;
}
void ws63_native_hci_timer_get_stats(ws63_native_hci_timer_stats *out)
{
    if(!out)return;
    unsigned k=osal_irq_lock();*out=timer_stats;osal_irq_restore(k);
}
