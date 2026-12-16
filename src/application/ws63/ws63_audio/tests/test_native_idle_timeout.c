/* Actual work + deadline implementations; FSM/event/timer/time are fixtures.
 * No real IRQ scheduling, PCM quality or timer latency claim. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "ws63_native_work.h"
#include "ws63_native_deadline.h"
#include "los_event.h"
#include "timer.h"
static unsigned lock_depth,in_irq,post_count,producer_count,host_count,timer_starts,timer_stops;
static unsigned notify_on_unlock,do_offer=1,fail_stop;
static unsigned public_ready=1;
static long task_id=1;
static uint64_t test_now=1000000,next_due=1005000;
static uint32_t test_stream=2;
static int native_fsm,native_timers[2];
static unsigned timers_created;
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
static unsigned host_absent;
static uint64_t host_offset;
#endif
void *g_gle_fsminst=&native_fsm;
typedef void (*test_fn)(void *,uint32_t,void *);
static test_fn queued_run,queued_cancel;
static void *queued_argument;
static timer_callback_t timer_fn;
static uintptr_t timer_argument;
unsigned osal_irq_lock(void){return lock_depth++;}
void osal_irq_restore(unsigned key)
{
    assert(lock_depth==key+1u);lock_depth=key;
    if(!lock_depth && notify_on_unlock) {
        notify_on_unlock=0;in_irq=1;ws63_native_work_notify_receive();in_irq=0;
    }
}
int osal_in_interrupt(void){return (int)in_irq;}
long osal_get_current_tid(void){return task_id;}
uint64_t uapi_tcxo_get_us(void){return test_now;}
unsigned LOS_EventInit(EVENT_CB_S *e){assert(lock_depth);e->bits=0;return LOS_OK;}
unsigned LOS_EventWrite(EVENT_CB_S *e,unsigned bits){assert(lock_depth && bits==1);e->bits|=bits;return LOS_OK;}
unsigned LOS_EventRead(EVENT_CB_S *e,unsigned bits,unsigned mode,unsigned ticks)
{
    assert(!lock_depth && !in_irq && task_id==1 && bits==1 && mode==3 && ticks==1);
    if(e->bits&1u){e->bits=0;return 1;}return LOS_ERRNO_EVENT_READ_TIMEOUT;
}
uint32_t uapi_timer_get_max_us(void){return 1000000;}
unsigned uapi_timer_create(timer_index_t i,timer_handle_t *out)
{assert(lock_depth && !in_irq && i==1 && timers_created<2);*out=&native_timers[timers_created++];return 0;}
unsigned uapi_timer_start(timer_handle_t t,uint32_t us,timer_callback_t fn,uintptr_t a)
{assert(lock_depth && !in_irq && (t==&native_timers[0] || t==&native_timers[1]) && us>=50);timer_fn=fn;timer_argument=a;++timer_starts;return 0;}
unsigned uapi_timer_stop(timer_handle_t t)
{assert(lock_depth && !in_irq && (t==&native_timers[0] || t==&native_timers[1]));++timer_stops;return fail_stop?1u:0u;}
void fsm_event_func_external(void *i,test_fn run,test_fn cancel,void *a,uint32_t flag)
{
    assert(!lock_depth && !in_irq && task_id==1 && i==&native_fsm && flag==1 && !queued_run);
    queued_run=run;queued_cancel=cancel;queued_argument=a;++post_count;
}
int audio_ws63_relay_idle_ready(long owner,uint32_t generation)
{assert(lock_depth && !in_irq && owner==7 && generation==test_stream);return (int)public_ready;}
#include "../platform/ws63_native_work.c"
#include "../platform/ws63_native_deadline.c"
static void producer(void *p){assert(!p && ws63_native_work_producer_owned());++producer_count;}
static void host(void *p)
{
    assert(!p && task_id==7 && !lock_depth && !in_irq);++host_count;
    assert(ws63_native_deadline_init()==AUDIO_OK);
    if(!deadline.stats.active || deadline.stats.generation!=test_stream) {
        assert(ws63_native_deadline_cancel()==AUDIO_OK);
        assert(ws63_native_deadline_begin(test_stream)==AUDIO_OK);
    }
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    uint64_t host_due=host_absent?0:next_due+host_offset;
    assert(ws63_native_deadline_stream_at(test_stream,next_due,host_due,10000)==AUDIO_OK);
    assert(ws63_native_work_receive_drained()==AUDIO_OK);
    if(do_offer)assert(ws63_native_work_idle_offer(test_stream,next_due,host_due)==AUDIO_OK);
#else
    assert(ws63_native_deadline_at(test_stream,next_due)==AUDIO_OK);
    if(do_offer)assert(ws63_native_work_idle_offer(test_stream,deadline.token,deadline.due)==AUDIO_OK);
#endif
}
static void finish(void)
{test_fn f=queued_run;assert(f);queued_run=NULL;task_id=7;f(&native_fsm,0,queued_argument);task_id=1;}
static void arm_again(void)
{
    next_due=test_now+5000;
    assert(ws63_native_work_kick()==AUDIO_OK);finish();
}
static void skipped(void)
{
    unsigned posts_before=post_count,produced_before=producer_count,starts_before=timer_starts,stops_before=timer_stops;
    uint32_t token_before=deadline.token;uint64_t due_before=deadline.due;
    assert(ws63_native_work_kick_timeout()==AUDIO_E_BUSY && !queued_run && !work.pending);
    assert(post_count==posts_before && producer_count==produced_before && timer_starts==starts_before &&
        timer_stops==stops_before && deadline.token==token_before && deadline.due==due_before);
}
static void fallback(void)
{unsigned before=post_count;assert(ws63_native_work_kick_timeout()==AUDIO_OK && queued_run && post_count==before+1u);finish();}
int main(void)
{
    assert(ws63_native_work_configure(host,NULL)==AUDIO_OK);
    assert(ws63_native_work_signal_enable()==AUDIO_OK);
    assert(ws63_native_work_set_producer(producer,NULL)==AUDIO_OK);
    /* No grant at bootstrap: original producer + native publication. */
    assert(ws63_native_work_idle_offer(2,1,next_due)==AUDIO_E_CONTEXT);fallback();
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT);skipped();
    test_now=deadline.due-1u;skipped();
    /* Exactly due/past due run even if the IRQ never arrived. */
    next_due=test_now+5000;test_now=deadline.due;fallback();
    test_now=deadline.due+1u;next_due=test_now+5000;fallback();
    public_ready=0;fallback();public_ready=1; /* pending public work needs no new IRQ */
    /* Every existing dirty source defeats the hint; no consumed signal. */
    for(unsigned n=0;n<5;n++) {
        if(n==0){in_irq=1;ws63_native_work_notify();in_irq=0;}
        if(n==1)ws63_native_work_notify_submission();
        if(n==2){in_irq=1;ws63_native_work_notify_deadline();in_irq=0;}
        if(n==3)ws63_native_work_notify_control();
        if(n==4){in_irq=1;ws63_native_work_notify_receive();in_irq=0;}
        assert(wake.bits&1u);fallback();
    }
    /* Actual timer replacement/cancel/new generation invalidate the offer. */
    task_id=7;assert(ws63_native_deadline_at(test_stream,next_due+100)==AUDIO_OK);task_id=1;fallback();
    task_id=7;assert(ws63_native_deadline_cancel()==AUDIO_OK);task_id=1;fallback();
    task_id=7;assert(ws63_native_deadline_cancel()==AUDIO_OK);++test_stream;
    assert(ws63_native_deadline_begin(test_stream)==AUDIO_OK);
    assert(ws63_native_deadline_at(test_stream,next_due)==AUDIO_OK);task_id=1;fallback();
    /* Early or normal real callback clears armed and notifies; still no skip. */
    in_irq=1;timer_fn(timer_argument);in_irq=0;assert(!deadline.stats.armed);fallback();
    /* Wrong caller/ISR cannot read or alter offered state. */
    task_id=9;assert(ws63_native_work_kick_timeout()==AUDIO_E_CONTEXT);task_id=1;
    in_irq=1;assert(ws63_native_work_kick_timeout()==AUDIO_E_CONTEXT);in_irq=0;
    /* Too-distant timer is not authority to suppress a fallback. */
    next_due=test_now+10001;assert(ws63_native_work_kick()==AUDIO_OK);finish();fallback();
    arm_again();test_now=0;assert(ws63_native_work_kick_timeout()==AUDIO_OK);test_now=1006000;next_due=test_now+5000;finish();
    idle.last_clock=test_now+1u;fallback();idle.last_clock=test_now;
    /* An IRQ immediately AFTER the atomic decision survives into next wait. */
    wake.bits=0;notify_on_unlock=1;skipped();assert(work.dirty&16u);
    assert(ws63_native_work_wait()==AUDIO_OK);
#if defined(WS63_AUDIO_PCM_SUBMIT_DRAIN) || defined(WS63_AUDIO_PCM_RX_WAKE_DRAIN)
    assert(ws63_native_work_kick_notified()==AUDIO_OK);
#else
    assert(ws63_native_work_kick()==AUDIO_OK);
#endif
    finish();
    /* Missing renewal on a new Host turn revokes the old offer. */
    do_offer=0;assert(ws63_native_work_kick()==AUDIO_OK);finish();fallback();do_offer=1;arm_again();
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    /* Shared, split and deliberately idle Host lane all carry exact proofs. */
    assert(deadline.carries_source && !source_deadline.stats.armed);
    host_offset=1200;arm_again();skipped();
    task_id=7;
    assert(ws63_native_deadline_stream_at(test_stream,next_due+2,next_due+host_offset,10000)==AUDIO_OK);
    task_id=1;fallback(); /* changing just the source arm revokes the old pair */
    task_id=7;
    assert(ws63_native_deadline_cover_rx(test_stream,next_due+700,WS63_RX_WAKE_ENTRY)==AUDIO_OK);
    task_id=1;fallback(); /* changing just the Host arm revokes the old pair */
    host_absent=1;arm_again();skipped();
    task_id=7;
    assert(ws63_native_deadline_stream_at(test_stream,next_due,next_due+700,10000)==AUDIO_OK);
    task_id=1;fallback(); /* an absent lane being installed is also a change */
    work.prepare_due=next_due;fallback(); /* prepared source is actionable without a new IRQ */
    uint64_t due=source_deadline.due;
    test_now=due;next_due=due+5000;fallback(); /* source at deadline with no Host timer */
    uint32_t prior_token=source_deadline.token;
    task_id=7;
    assert(ws63_native_deadline_stream_at(test_stream,next_due,next_due+100,10000)==AUDIO_OK);
    in_irq=1;source_expired(prior_token-1u);in_irq=0;
    task_id=1;fallback(); /* old IRQ cannot make a changed Host arm eligible */
#endif
    /* Read-only lease validation never grants ownership or masks sticky fault. */
    task_id=7;fail_stop=1;assert(ws63_native_deadline_cancel()==AUDIO_E_RESOURCE);task_id=1;
    assert(ws63_native_work_kick_timeout()==AUDIO_OK);test_fn drop=queued_cancel;queued_run=NULL;drop(NULL,221,queued_argument);
    ws63_work_idle_stats s,canary;memset(&canary,0xa5,sizeof(canary));s=canary;
    assert(ws63_native_work_idle_read(&s)==AUDIO_E_CONTEXT && !memcmp(&s,&canary,sizeof(s)));
    task_id=7;assert(ws63_native_work_idle_read(&s)==AUDIO_OK);
    assert(s.checks==s.skipped+s.state+s.dirty+s.lease+s.clock && s.clock==2 && !s.invalid && !s.saturated);
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    assert(s.skipped==5);
#else
    assert(s.skipped==3);
#endif
    task_id=1;assert(ws63_native_work_stop()==AUDIO_OK && !idle.generation && !lock_depth);
    puts("actual idle guard + deadline lease: notifications/due/fault/lifecycle preserve fallback; fixture kernel/native timer, no latency or hardware claim");
    return 0;
}
