#include "ws63_native_work.h"
#include <assert.h>
#include <stdio.h>
static unsigned depth,irq,posts,calls,drop_immediately,stop_in_callback;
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
    puts("coalesced native Host work model passed; no hardware claim"); return 0;
}
