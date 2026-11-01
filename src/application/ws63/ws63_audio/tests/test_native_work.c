#include "ws63_native_work.h"
#include "los_event.h"
#include <assert.h>
#include <stdio.h>
static unsigned depth,irq,posts,calls,drop_immediately,stop_in_callback;
static unsigned event_writes,signal_in_callback,stop_in_wait,event_failure;
static long tid=1;
static int fsm1,fsm2;
void *g_gle_fsminst;
typedef void (*callback)(void *,uint32_t,void *);
static callback queued,cancelled;
static void *queued_instance,*queued_arg;
unsigned int osal_irq_lock(void) { return depth++; }
void osal_irq_restore(unsigned int key) { assert(depth==key+1); depth=key; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
unsigned LOS_EventInit(EVENT_CB_S *e) { assert(!irq && depth);e->bits=0;return LOS_OK; }
unsigned LOS_EventWrite(EVENT_CB_S *e,unsigned bits)
{ assert(depth && bits==1);++event_writes;if(event_failure)return 99;e->bits|=bits;return LOS_OK; }
unsigned LOS_EventRead(EVENT_CB_S *e,unsigned mask,unsigned mode,unsigned ticks)
{
    assert(!irq && !depth && tid==1 && mask==1 && mode==3 && ticks==1);
    if(stop_in_wait) {
        stop_in_wait=0;assert(ws63_native_work_stop()==AUDIO_OK);
        assert(ws63_native_work_configure(NULL,NULL)==AUDIO_E_ARGUMENT);
    }
    if(e->bits&mask) { e->bits&=~mask;return 1; }
    return LOS_ERRNO_EVENT_READ_TIMEOUT;
}
void fsm_event_func_external(void *instance,callback run,callback cancel,void *arg,uint32_t flag)
{
    assert(!depth && !irq && flag==1 && !queued); ++posts;
    if(drop_immediately) { cancel(NULL,221,arg); return; }
    queued=run; cancelled=cancel; queued_arg=arg; queued_instance=instance;
}
static void run(void)
{ callback fn=queued; queued=NULL; assert(fn); tid=7; fn(queued_instance,0,queued_arg); tid=1; }
static void tick(void *user)
{
    assert(user==&fsm2 && !irq && !depth && tid==7); ++calls;
    assert(ws63_native_work_kick()==AUDIO_E_BUSY);
    if(signal_in_callback) {
        signal_in_callback=0;irq=1;ws63_native_work_notify();irq=0;
        /* Simulate producer consuming wake while Host work still holds slot. */
        tid=1;assert(ws63_native_work_wait()==AUDIO_OK);
        assert(ws63_native_work_kick()==AUDIO_E_BUSY);tid=7;
    }
    if(stop_in_callback) assert(ws63_native_work_stop()==AUDIO_E_BUSY);
}
int main(void)
{
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_E_STATE);
    g_gle_fsminst=&fsm1;
    assert(ws63_native_work_kick()==AUDIO_OK);
    for(unsigned i=0;i<100;++i) assert(ws63_native_work_kick()==AUDIO_E_BUSY);
    assert(posts==1 && !calls); run(); assert(calls==1);
    assert(ws63_native_work_kick()==AUDIO_OK); assert(ws63_native_work_stop()==AUDIO_E_BUSY);
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_E_BUSY);
    run(); assert(calls==1 && ws63_native_work_stop()==AUDIO_OK);
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_OK); g_gle_fsminst=&fsm2; run(); assert(calls==1);
    drop_immediately=1; assert(ws63_native_work_kick()==AUDIO_OK && !queued); drop_immediately=0;
    assert(ws63_native_work_kick()==AUDIO_OK); callback cancel=cancelled; queued=NULL; cancel(NULL,221,queued_arg);
    stop_in_callback=1; assert(ws63_native_work_kick()==AUDIO_OK); run(); assert(calls==2);
    assert(ws63_native_work_stop()==AUDIO_OK);
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_OK);
    irq=1; assert(ws63_native_work_kick()==AUDIO_E_CONTEXT); irq=0;
    assert(ws63_native_work_kick()==AUDIO_OK); irq=1; run(); irq=0;
    assert(calls==2 && ws63_native_work_kick()==AUDIO_E_STATE);
    ws63_native_work_stats s; ws63_native_work_get_stats(&s);
    assert(s.posted==7 && s.executed==2 && s.cancelled==4 && s.context_errors==1 && s.coalesced==102);
    /* Fixed event never calls enqueue in IRQ, coalesces wakeups, and re-arms
     * a signal consumed by the producer while the Host callback was running. */
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_wait()==AUDIO_E_STATE);
    tid=2;assert(ws63_native_work_signal_enable()==AUDIO_E_CONTEXT);tid=1;
    assert(ws63_native_work_signal_enable()==AUDIO_OK);
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    unsigned old_posts=posts;
    irq=1;ws63_native_work_notify();ws63_native_work_notify();
    assert(ws63_native_work_wait()==AUDIO_E_CONTEXT);irq=0;
    assert(posts==old_posts && event_writes==2);
    assert(ws63_native_work_wait()==AUDIO_OK);
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    stop_in_callback=0;signal_in_callback=1;
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    assert(ws63_native_work_wait()==AUDIO_OK); /* exit re-arm */
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT); /* no stale replay */
    event_failure=1;irq=1;ws63_native_work_notify();irq=0;event_failure=0;
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT); /* periodic kick still usable */
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    stop_in_wait=1;assert(ws63_native_work_wait()==AUDIO_E_STATE);
    old_posts=event_writes;irq=1;ws63_native_work_notify();irq=0;
    assert(event_writes==old_posts && ws63_native_work_wait()==AUDIO_E_STATE);
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_wait()==AUDIO_E_STATE); /* explicit opt-in each configure */
    ws63_native_work_get_stats(&s);
    assert(s.signals==4 && s.rearms==1 && s.signal_errors==1 && s.wakes==4 && s.wait_timeouts==5);
    assert(ws63_native_work_signal_enable()==AUDIO_OK);
    old_posts=posts;ws63_native_work_notify_submission();
    assert(posts==old_posts && ws63_native_work_wait()==AUDIO_OK);
    ws63_native_work_get_stats(&s);assert(s.signals==5 && s.submit_signals==1);
    irq=1;ws63_native_work_notify_submission();irq=0;
    ws63_native_work_get_stats(&s);assert(s.submit_signals==1 && s.context_errors==2);
    old_posts=posts;irq=1;ws63_native_work_notify_deadline();irq=0;
    assert(posts==old_posts && ws63_native_work_wait()==AUDIO_OK);
    ws63_native_work_get_stats(&s);assert(s.deadline_signals==1 && s.signals==6);
    /* Control uses the same bounded wake, but cannot impersonate TX retirement.
     * Two requests coalesce in the event while both sources remain accounted. */
    old_posts=posts;unsigned old_writes=event_writes;
    ws63_native_work_notify_control();ws63_native_work_notify_control();
    assert(posts==old_posts && event_writes==old_writes+2);
    assert(ws63_native_work_wait()==AUDIO_OK);
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    ws63_native_work_get_stats(&s);
    assert(s.signals==8 && s.control_signals==2 && s.submit_signals==1 && s.deadline_signals==1);
    irq=1;ws63_native_work_notify_control();irq=0;
    ws63_native_work_get_stats(&s);assert(s.signals==8 && s.control_signals==2 && s.context_errors==3);
    assert(ws63_native_work_stop()==AUDIO_OK);
    old_writes=event_writes;ws63_native_work_notify_control();
    ws63_native_work_get_stats(&s);assert(s.signals==8 && s.control_signals==2 && event_writes==old_writes);
    puts("coalesced native Host work model passed; no hardware claim"); return 0;
}
