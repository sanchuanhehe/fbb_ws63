/* Real work implementation; kernel/event/FSM dispatch are fixtures.
 * Exercise the normal (no Host-continuation) publication boundary directly. */
#include "ws63_native_work.h"
#include "los_event.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static unsigned depth,irq,calls,posts,produces,immediate_cancel,inject_old;
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
static unsigned abandon;
#endif
static long tid=1;
static int fsm,test_user;
void *g_gle_fsminst=&fsm;
typedef void (*queued_fn)(void *,uint32_t,void *);
static queued_fn queued,cleanup,old_run,old_cancel;
static void *test_argument,*old_argument;
unsigned osal_irq_lock(void){return depth++;}
void osal_irq_restore(unsigned key){assert(depth==key+1);depth=key;}
int osal_in_interrupt(void){return (int)irq;}
long osal_get_current_tid(void){return tid;}
unsigned LOS_EventInit(EVENT_CB_S *e){assert(depth);e->bits=0;return LOS_OK;}
unsigned LOS_EventWrite(EVENT_CB_S *e,unsigned b){assert(depth && b==1);e->bits|=b;return LOS_OK;}
unsigned LOS_EventRead(EVENT_CB_S *e,unsigned m,unsigned flags,unsigned ticks)
{(void)e;(void)m;(void)flags;(void)ticks;assert(0);return 0;}
void fsm_event_func_external(void *p,queued_fn run,queued_fn cancel,void *a,uint32_t flag)
{
    assert(!irq && !depth && tid==1 && p==&fsm && flag==1 && !queued);++posts;
    if(immediate_cancel){cancel(NULL,221,a);return;}
    queued=run;cleanup=cancel;test_argument=a;
}
#include "../platform/ws63_native_work.c"
static void stale(void)
{
    unsigned pending=work.pending,before=calls,errors=work.stats.context_errors;
    unsigned cancelled_before=work.stats.cancelled,executed=work.stats.executed,dirty=work.dirty;
    long saved=tid;
    /* Even an old callback arriving in a wrong task/IRQ must not disable or
     * cancel the current publication. Native cancellation may pass NULL. */
    tid=9;old_run(&fsm,0,old_argument);old_cancel(NULL,221,old_argument);
    irq=1;old_run(&fsm,0,old_argument);old_cancel(NULL,221,old_argument);irq=0;
    tid=saved;
    assert(work.pending==pending && calls==before && work.stats.context_errors==errors &&
        work.stats.cancelled==cancelled_before && work.stats.executed==executed && work.dirty==dirty);
}
static void host(void *p)
{assert(p==&test_user && !irq && !depth && tid==7);assert(ws63_native_work_kick()==AUDIO_E_BUSY);++calls;}
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
static void produce(void *p)
{
    assert(p==&test_user && ws63_native_work_producer_owned());++produces;
    if(inject_old){stale();assert(ws63_native_work_producer_owned());}
    if(abandon)assert(ws63_native_work_stop()==AUDIO_E_BUSY);
}
#endif
static void begin(void)
{
    assert(ws63_native_work_configure(host,&test_user)==AUDIO_OK);
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    assert(ws63_native_work_set_producer(produce,&test_user)==AUDIO_OK);
#endif
}
static void finish(void)
{
    queued_fn fn=queued;assert(fn);queued=NULL;tid=7;fn(&fsm,0,test_argument);tid=1;
}
int main(void)
{
    (void)produces;begin();assert(ws63_native_work_kick()==AUDIO_OK);
    old_run=queued;old_cancel=cleanup;old_argument=test_argument;finish();assert(calls==1);
    inject_old=1;assert(ws63_native_work_kick()==AUDIO_OK);stale();
    assert(work.pending && queued);finish();assert(calls==2);
    /* Same static slot, same parent pointer and callback/test_user after a complete
     * stop/configure must still have a fresh publication identity. */
    assert(ws63_native_work_stop()==AUDIO_OK);begin();
    assert(ws63_native_work_kick()==AUDIO_OK);stale();finish();assert(calls==3);
    immediate_cancel=1;assert(ws63_native_work_kick()==AUDIO_OK && !work.pending && !queued);
    immediate_cancel=0;assert(ws63_native_work_kick()==AUDIO_OK);stale();finish();assert(calls==4);
#if defined(WS63_WORK_PUBLICATION_TOKEN_VERSION) && WS63_WORK_PUBLICATION_TOKEN_VERSION==1
    assert(work.publication>work.stats.posted-1u);
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    unsigned native_posts=posts;uint32_t previous_token=work.publication;
    abandon=1;assert(ws63_native_work_kick()==AUDIO_E_STATE && !work.pending && !queued);
    assert(posts==native_posts && work.publication==previous_token+1u);
    old_argument=(void *)(uintptr_t)work.publication; /* never published; never reusable */
    abandon=0;assert(ws63_native_work_stop()==AUDIO_OK);begin();
    assert(ws63_native_work_kick()==AUDIO_OK && work.publication==previous_token+2u);
    stale();finish();
#endif
    unsigned before_posts=posts,before_produces=produces;
    unsigned before_calls=calls;
    work.publication=UINT32_MAX-1u;assert(ws63_native_work_kick()==AUDIO_OK);
    assert((uintptr_t)test_argument==UINT32_MAX);finish();assert(calls==before_calls+1u);
    assert(ws63_native_work_kick()==AUDIO_E_RESOURCE && !work.pending && !queued &&
        posts==before_posts+1u && produces<=before_produces+1u);
    assert(ws63_native_work_stop()==AUDIO_OK);begin();
    assert(ws63_native_work_kick()==AUDIO_E_RESOURCE && !work.pending && !queued);
#endif
    assert(ws63_native_work_stop()==AUDIO_OK && !depth && !irq);
    puts("actual normal Host publication: old execution/cancel cannot claim new work; fixture scheduler, no hardware claim");
    return 0;
}
