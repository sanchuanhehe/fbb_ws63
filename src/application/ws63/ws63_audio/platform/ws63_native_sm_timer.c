#include "ws63_native_sm_timer.h"
#include "ws63_native_security_queue.h"
#include "soc_osal.h"
#include "cmsis_os2.h"
#include <stddef.h>
#include <string.h>
#define SM_SLOTS 16u
#define SM_TAG UINT32_C(0x80000000)
#define SM_SERIAL_MAX UINT32_C(0x07ffffff)
extern void *g_gle_fsminst;
extern void *gle_dm_secu_link_find_by_handle(uint16_t);
extern void gle_sm_timer_rtx(void *,uint32_t,void *);
extern void gle_fsm_free_arg(void *,uint32_t,void *);
extern void btos_free(void *);
extern uint32_t LOS_MS2Tick(uint32_t);
extern void __real_fsm_event_func_external(void *,ws63_hci_timer_event,ws63_hci_timer_event,void *,uint32_t);
extern void __real_gle_sm_timer_link_restart(void *);
extern void __real_gle_sm_timer_repeated_attempts(unsigned);
extern void __real_gle_sm_link_release(void *);
typedef struct {
    void *instance,*record,*parent,*argument;
    osTimerId_t kernel;
    uint32_t token,event;
    uint16_t acb;
    uint8_t used,creating,armed,expired,queued,sending,executing,deleting,callbacks,failed,retired;
} sm_timer;
static sm_timer sm_timers[SM_SLOTS];
static ws63_native_sm_timer_stats sm_stats;
static uint32_t sm_serial;
static unsigned sm_publication;
/* Native fields are32-bit regardless of the host test pointer width. Tests
 * provide pointer accessors; production uses the pinned WS63 ABI. */
#ifdef WS63_AUDIO_NATIVE_TEST
extern void *ws63_sm_test_pointer(const void *,unsigned);
extern void ws63_sm_test_set_pointer(void *,unsigned,void *);
#define native_pointer ws63_sm_test_pointer
#define native_set_pointer ws63_sm_test_set_pointer
#else
static void *native_pointer(const void *p,unsigned at)
{ uint32_t v;memcpy(&v,(const uint8_t *)p+at,4);return (void *)(uintptr_t)v; }
static void native_set_pointer(void *p,unsigned at,void *v)
{ uint32_t n=(uint32_t)(uintptr_t)v;memcpy((uint8_t *)p+at,&n,4); }
#endif
static uint16_t native_u16(const void *p,unsigned at)
{ const uint8_t *b=p;return (uint16_t)(b[at]|((uint16_t)b[at+1]<<8)); }
static int sm_context(void)
{
    if(osal_in_interrupt() || (sm_stats.owner_tid && sm_stats.owner_tid!=osal_get_current_tid())) {
        ++sm_stats.failures;return 0;
    }
    if(!sm_stats.owner_tid)sm_stats.owner_tid=osal_get_current_tid();
    return 1;
}
static int sm_tagged(void *h)
{ uintptr_t v=(uintptr_t)h;return v<=UINT32_MAX && (v&SM_TAG)!=0; }
static sm_timer *sm_find(void *h)
{
    if(!sm_tagged(h))return NULL;
    sm_timer *t=&sm_timers[(uintptr_t)h&15u];
    return t->used && t->token==(uint32_t)(uintptr_t)h?t:NULL;
}
static void sm_release(sm_timer *t)
{
    if(t->used && !t->kernel && !t->argument && !t->creating && !t->queued && !t->sending &&
       !t->executing && !t->deleting && !t->callbacks && !t->expired) {
        t->used=0;--sm_stats.pending;
    }
}
static void sm_free(void *p)
{ if(p) { btos_free(p);unsigned k=osal_irq_lock();++sm_stats.freed;osal_irq_restore(k); } }
static int sm_delete_kernel(sm_timer *t)
{
    unsigned k=osal_irq_lock();osTimerId_t h=t->kernel;
    if(!h) { osal_irq_restore(k);return 1; }
    if(t->deleting) { ++sm_stats.failures;osal_irq_restore(k);return 0; }
    t->deleting=1;t->armed=0;osal_irq_restore(k);
    osStatus_t r=osTimerDelete(h);
    k=osal_irq_lock();t->deleting=0;
    if(r==osOK) { t->kernel=NULL;++sm_stats.deleted; }else ++sm_stats.failures;
    osal_irq_restore(k);return r==osOK;
}
static int sm_identity(sm_timer *t)
{
    if(t->retired || t->instance!=g_gle_fsminst)return 0;
    void *record=t->event==2?native_pointer(g_gle_fsminst,0):gle_dm_secu_link_find_by_handle(t->acb);
    if(!record || record!=t->record)return 0;
    if(t->event==1 && native_pointer(record,88)!=t->parent)return 0;
    void *handle=native_pointer(record,t->event==2?72u:292u);
    return handle==(t->failed?NULL:(void *)(uintptr_t)t->token);
}
static void sm_finish(void *instance,uint32_t event,void *token,int cancelled)
{
    (void)event;unsigned k=osal_irq_lock();sm_timer *t=sm_find(token);
    if(!t || !t->queued) { ++sm_stats.stale;osal_irq_restore(k);return; }
    if(osal_in_interrupt() || (!cancelled && (!sm_context() || sm_publication)) || t->creating || t->executing ||
       (!cancelled && instance!=t->instance)) {
        ++sm_stats.failures;osal_irq_restore(k);return;
    }
    t->queued=0;t->executing=1;
    int valid=!cancelled && sm_identity(t);
    void *argument=t->argument;t->argument=NULL;uint32_t native_event=t->event;
    if(cancelled) { ++sm_stats.cancelled;t->retired=1; }
    if(!valid && !cancelled)++sm_stats.stale;
    osal_irq_restore(k);
    if(valid) {
        /* Original handler owns its2B argument on event1; event2 has NULL.
         * Its self-deletion now sees no argument, so cannot free it twice. */
        gle_sm_timer_rtx(instance,native_event,argument);
        k=osal_irq_lock();++sm_stats.executed;if(argument)++sm_stats.freed;osal_irq_restore(k);
    } else sm_free(argument);
    (void)sm_delete_kernel(t);
    k=osal_irq_lock();t->executing=0;sm_release(t);osal_irq_restore(k);
}
static void sm_execute(void *i,uint32_t e,void *a) { sm_finish(i,e,a,0); }
static void sm_cancel(void *i,uint32_t e,void *a) { sm_finish(i,e,a,1); }
static void sm_enqueue(void *token)
{
    unsigned k=osal_irq_lock();sm_timer *t=sm_find(token);
    /* Publication completion and the timer task may both observe expiry.
     * Claim it once under the lock; never retain an unpinned slot pointer
     * across that race or let an old producer enqueue a reused slot. */
    if(!t || !t->expired || t->retired) { osal_irq_restore(k);return; }
    /* A different Host timer can enter publication after the producer's
     * readiness check. Keep expiry pending for sm_leave; this is not a fault. */
    if(sm_publication || t->creating) { osal_irq_restore(k);return; }
    if(t->queued || t->sending || t->executing) {
        ++sm_stats.failures;osal_irq_restore(k);return;
    }
    t->expired=0;t->queued=1;t->sending=1;++sm_stats.queued;
    void *i=t->instance;osal_irq_restore(k);
    __real_fsm_event_func_external(i,sm_execute,sm_cancel,token,1);
    k=osal_irq_lock();t->sending=0;sm_release(t);osal_irq_restore(k);
}
static void sm_expired(void *token)
{
    unsigned k=osal_irq_lock();sm_timer *t=sm_find(token);
    if(!t || !t->armed) { ++sm_stats.stale;osal_irq_restore(k);return; }
    if(osal_in_interrupt()) { ++sm_stats.failures;osal_irq_restore(k);return; }
    t->armed=0;t->expired=1;++t->callbacks;
    int ready=!sm_publication && !t->creating;osal_irq_restore(k);
    if(ready)sm_enqueue(token);
    k=osal_irq_lock();--t->callbacks;sm_release(t);osal_irq_restore(k);
}
int ws63_native_sm_timer_delete(void *handle,int *deleted)
{
    if(!sm_tagged(handle))return 0;
    *deleted=0;unsigned k=osal_irq_lock();sm_timer *t=sm_find(handle);
    if(!sm_context()) { osal_irq_restore(k);return 1; }
    /* A retired opaque token can never name a newly reused kernel address. */
    if(!t) { ++sm_stats.stale;*deleted=1;osal_irq_restore(k);return 1; }
    t->retired=1;t->armed=0;t->expired=0;osal_irq_restore(k);
    if(!sm_delete_kernel(t))return 1;
    k=osal_irq_lock();void *argument=t->argument;t->argument=NULL;t->executing++;
    osal_irq_restore(k);sm_free(argument);
    k=osal_irq_lock();--t->executing;*deleted=1;sm_release(t);osal_irq_restore(k);return 1;
}
int ws63_native_sm_timer_dispose(void **reference)
{
    if(!reference || !sm_tagged(*reference))return 0;
    void *old=*reference;int deleted=0;
    (void)ws63_native_sm_timer_delete(old,&deleted);
    unsigned k=osal_irq_lock();
    if(deleted && *reference==old)*reference=NULL;
    else if(deleted)++sm_stats.failures;
    osal_irq_restore(k);return 1;
}
int ws63_native_sm_timer_add(void *instance,uint32_t ms,uint32_t event,ws63_hci_timer_event fn,
    void *argument,uint32_t flag,void **out)
{
    if(fn!=gle_sm_timer_rtx)return 0;
    *out=NULL;unsigned k=osal_irq_lock();
    if(!sm_context() || !sm_publication || !instance || instance!=g_gle_fsminst || !ms ||
       !((event==1 && flag==1 && argument) || (event==2 && flag==3 && !argument))) {
        ++sm_stats.failures;osal_irq_restore(k);return 1;
    }
    uint16_t acb=event==1?native_u16(argument,0):0;
    void *record=event==1?gle_dm_secu_link_find_by_handle(acb):native_pointer(instance,0);
    void *parent=event==1 && record?native_pointer(record,88):NULL;
    if(!record || (event==1 && !parent)) { ++sm_stats.failures;osal_irq_restore(k);return 1; }
    unsigned slot=0;while(slot<SM_SLOTS && sm_timers[slot].used)++slot;
    if(slot==SM_SLOTS || sm_serial==SM_SERIAL_MAX) { ++sm_stats.failures;osal_irq_restore(k);return 1; }
    sm_timer *t=&sm_timers[slot];
    *t=(sm_timer){.used=1,.creating=1,.record=record,.parent=parent,.instance=instance,.argument=argument,
        .event=event,.acb=acb,.token=SM_TAG|(++sm_serial<<4)|slot};
    ++sm_stats.pending;if(sm_stats.pending>sm_stats.high)sm_stats.high=sm_stats.pending;
    void *token=(void *)(uintptr_t)t->token;osal_irq_restore(k);
    osTimerId_t kernel=osTimerNew(sm_expired,osTimerOnce,token,NULL);
    k=osal_irq_lock();t->kernel=kernel;t->armed=kernel!=NULL;osal_irq_restore(k);
    osStatus_t started=kernel?osTimerStart(kernel,LOS_MS2Tick(ms)):osErrorResource;
    if(started!=osOK && kernel)(void)sm_delete_kernel(t);
    k=osal_irq_lock();t->creating=0;
    if(started==osOK) { ++sm_stats.created;*out=token; }
    else {
        ++sm_stats.create_failed;t->armed=t->expired=0;t->failed=1;
        /* event1's native caller posts the same argument as a fallback.
         * event2 has no fallback or payload; delete failure remains retained. */
        if(event==2) { ++sm_stats.failures;sm_release(t); }
    }
    osal_irq_restore(k);return 1;
}
int ws63_native_sm_timer_restart(void *old,void *i,uint32_t ms,uint32_t event,
    ws63_hci_timer_event fn,void *arg,uint32_t flag,void **out)
{
    if(fn!=gle_sm_timer_rtx) {
        if(!sm_tagged(old))return 0;
        unsigned k=osal_irq_lock();++sm_stats.failures;osal_irq_restore(k);*out=NULL;return 1;
    }
    *out=NULL;
    if(old) {
        int deleted=0;
        if(!ws63_native_sm_timer_delete(old,&deleted) || !deleted) {
            unsigned k=osal_irq_lock();++sm_stats.failures;osal_irq_restore(k);return 1;
        }
    }
    return ws63_native_sm_timer_add(i,ms,event,fn,arg,flag,out);
}
int ws63_native_sm_timer_fallback(void *i,ws63_hci_timer_event fn,ws63_hci_timer_event cleanup,void *arg,uint32_t flag)
{
    if(fn!=gle_sm_timer_rtx)return 0;
    unsigned k=osal_irq_lock();sm_timer *t=NULL;
    for(unsigned n=0;n<SM_SLOTS;n++)if(sm_timers[n].used && sm_timers[n].failed && sm_timers[n].argument==arg) { t=&sm_timers[n];break; }
    int valid=sm_context() && i==g_gle_fsminst && cleanup==gle_fsm_free_arg && flag==1 && arg;
    if(valid && t) { t->expired=1;int ready=!sm_publication;void *token=(void *)(uintptr_t)t->token;osal_irq_restore(k);if(ready)sm_enqueue(token);return 1; }
    ++sm_stats.failures;osal_irq_restore(k);
    if(valid && !t)sm_free(arg);
    return 1;
}
static int sm_enter(void)
{ unsigned k=osal_irq_lock();int ok=sm_context();if(ok)++sm_publication;osal_irq_restore(k);return ok; }
static void sm_leave(void)
{
    unsigned k=osal_irq_lock();--sm_publication;int ready=!sm_publication;osal_irq_restore(k);
    if(!ready)return;
    for(unsigned n=0;n<SM_SLOTS;n++) {
        k=osal_irq_lock();sm_timer *t=&sm_timers[n];int send=t->used && t->expired && !t->queued && !t->executing;
        void *token=(void *)(uintptr_t)t->token;
        osal_irq_restore(k);if(send)sm_enqueue(token);
    }
}
void __wrap_gle_sm_timer_link_restart(void *record)
{ if(sm_enter()) { __real_gle_sm_timer_link_restart(record);sm_leave(); } }
void __wrap_gle_sm_timer_repeated_attempts(unsigned state)
{ if(sm_enter()) { __real_gle_sm_timer_repeated_attempts(state);sm_leave(); } }
void __wrap_gle_sm_link_release(void *parent)
{
    if(!sm_enter())return;
    /* Invalidate queued pairing-start identity before native state5/6 retains
     * or clears the record. The original native release still owns cleanup. */
    ws63_security_pair_release pair_release={0};
    audio_result pair_result=ws63_native_security_link_release_begin(parent,&pair_release);
    /* Invalidate before native clear/rebind, including states5/6 which retain
     * their security record. Do not require list membership during delete. */
    for(unsigned n=0;n<SM_SLOTS;n++) {
        unsigned k=osal_irq_lock();sm_timer *t=&sm_timers[n];
        int match=t->used && t->event==1 && t->parent==parent;
        void *token=(void *)(uintptr_t)t->token,*record=t->record;
        if(match)t->retired=1;
        osal_irq_restore(k);
        if(match) {
            int deleted=0;(void)ws63_native_sm_timer_delete(token,&deleted);
            k=osal_irq_lock();
            if(deleted && record==gle_dm_secu_link_find_by_handle(native_u16(parent,18)) &&
               native_pointer(record,292)==token)native_set_pointer(record,292,NULL);
            osal_irq_restore(k);
        }
    }
    __real_gle_sm_link_release(parent);
    if(pair_result==AUDIO_OK)(void)ws63_native_security_link_release_end(&pair_release);
    sm_leave();
}
audio_result ws63_native_sm_timer_quiescent(void)
{
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(osal_in_interrupt() || (sm_stats.owner_tid && sm_stats.owner_tid!=osal_get_current_tid()))r=AUDIO_E_CONTEXT;
    else if(sm_stats.failures)r=AUDIO_E_RESOURCE;
    else if(sm_stats.pending || sm_publication)r=AUDIO_E_BUSY;
    osal_irq_restore(k);return r;
}
void ws63_native_sm_timer_get_stats(ws63_native_sm_timer_stats *out)
{ if(out) { unsigned k=osal_irq_lock();*out=sm_stats;osal_irq_restore(k); } }
