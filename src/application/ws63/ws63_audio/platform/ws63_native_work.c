#include "ws63_native_work.h"
#include "soc_osal.h"
#include <stddef.h>
/* Pinned Host library: external enqueue(instance, function, cancellation,
 * borrowed argument, functional-event flag1). Cancellation must not free our
 * static slot. Original SSAP callbacks use the same three-argument function ABI. */
extern void *g_gle_fsminst;
typedef void (*native_callback)(void *,uint32_t,void *);
extern void fsm_event_func_external(void *,native_callback,native_callback,void *,uint32_t);
static struct {
    void (*callback)(void *); void *user,*instance;
    long host_tid; unsigned enabled,pending,have_tid;
    ws63_native_work_stats stats;
} work;
static void cancel(void *instance,uint32_t event,void *argument)
{
    (void)instance; (void)event;
    unsigned int key=osal_irq_lock();
    if(argument==&work && work.pending) { work.pending=0; ++work.stats.cancelled; }
    osal_irq_restore(key);
}
static void execute(void *instance,uint32_t event,void *argument)
{
    (void)event;
    unsigned int key=osal_irq_lock();
    if(argument!=&work || !work.pending) { osal_irq_restore(key); return; }
    if(osal_in_interrupt() || (work.have_tid && work.host_tid!=osal_get_current_tid())) {
        ++work.stats.context_errors; work.enabled=0; work.pending=0;
        osal_irq_restore(key); return;
    }
    if(!work.enabled || instance!=work.instance || instance!=g_gle_fsminst) {
        work.pending=0; ++work.stats.cancelled; osal_irq_restore(key); return;
    }
    work.host_tid=osal_get_current_tid(); work.have_tid=1;
    void (*callback)(void *)=work.callback; void *user=work.user;
    osal_irq_restore(key);
    callback(user); /* pending stays set: no concurrent/reentrant slot reuse */
    key=osal_irq_lock(); ++work.stats.executed; work.pending=0; osal_irq_restore(key);
}
audio_result ws63_native_work_configure(void (*callback)(void *),void *user)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(!callback) return AUDIO_E_ARGUMENT;
    unsigned int key=osal_irq_lock();
    if(work.pending || work.enabled) { osal_irq_restore(key); return AUDIO_E_BUSY; }
    work.callback=callback; work.user=user; work.enabled=1; work.have_tid=0;
    osal_irq_restore(key); return AUDIO_OK;
}
audio_result ws63_native_work_kick(void)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    unsigned int key=osal_irq_lock();
    if(!work.enabled || !g_gle_fsminst) { osal_irq_restore(key); return AUDIO_E_STATE; }
    if(work.pending) { ++work.stats.coalesced; osal_irq_restore(key); return AUDIO_E_BUSY; }
    work.pending=1; work.instance=g_gle_fsminst; ++work.stats.posted;
    void *instance=work.instance; osal_irq_restore(key);
    fsm_event_func_external(instance,execute,cancel,&work,1);
    return AUDIO_OK; /* enqueue attempted; completion/cancellation is observed separately */
}
audio_result ws63_native_work_stop(void)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    unsigned int key=osal_irq_lock(); work.enabled=0;
    audio_result r=work.pending?AUDIO_E_BUSY:AUDIO_OK; osal_irq_restore(key); return r;
}
void ws63_native_work_get_stats(ws63_native_work_stats *out)
{
    if(!out) return;
    unsigned int key=osal_irq_lock(); *out=work.stats; osal_irq_restore(key);
}
