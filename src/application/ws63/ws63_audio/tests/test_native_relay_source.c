/* Actual work-slot implementation; kernel/FSM scheduling below are fixtures. */
#include "ws63_native_work.h"
#include "los_event.h"
#include <assert.h>
#include <stdio.h>
typedef void (*native_callback)(void *,uint32_t,void *);
static native_callback queued,cancelled,previous_run,previous_cancel;
static void *argument,*instance,*previous_argument,*previous_instance;
static unsigned depth,irq,posts,produces,hosts,mode;
static long tid=1;
static int fsm1,fsm2,user;
void *g_gle_fsminst;
unsigned osal_irq_lock(void){return depth++;}
void osal_irq_restore(unsigned key){assert(depth==key+1);depth=key;}
int osal_in_interrupt(void){return (int)irq;}
long osal_get_current_tid(void){return tid;}
#ifdef WS63_AUDIO_PCM_RELAY_READY_PRIORITY
/* Only scheduling/getter fixtures. The actual pending/producer lease,
 * cancellation,IRQ coalescing and stale-publication code executes below. */
uint16_t LOS_TaskPriGet(uint32_t id)
{assert(depth);return id==1?10u:id==7?11u:UINT16_MAX;}
#endif
unsigned LOS_EventInit(EVENT_CB_S *e){assert(depth);e->bits=0;return LOS_OK;}
unsigned LOS_EventWrite(EVENT_CB_S *e,unsigned b){assert(depth && b==1);e->bits|=b;return LOS_OK;}
unsigned LOS_EventRead(EVENT_CB_S *e,unsigned m,unsigned flags,unsigned ticks)
{(void)e;(void)m;(void)flags;(void)ticks;assert(0);return 0;}
void fsm_event_func_external(void *p,native_callback run,native_callback on_cancel,void *a,uint32_t flag)
{
    assert(!depth && !irq && tid==1 && flag==1 && !queued);
    assert(!ws63_native_work_producer_owned());
    instance=p;queued=run;cancelled=on_cancel;argument=a;++posts;
}
static void host(void *p)
{
    assert(p==&user && tid==7 && !irq && !depth);
    assert(!ws63_native_work_producer_owned());++hosts;
    assert(ws63_native_work_kick()==AUDIO_E_BUSY);
}
static void relay_fixture_producer(void *p)
{
    assert(p==&user && tid==1 && !irq && !depth && !queued);
    assert(ws63_native_work_producer_owned());++produces;
    assert(ws63_native_work_kick()==AUDIO_E_BUSY);
    assert(ws63_native_work_set_producer(relay_fixture_producer,p)==AUDIO_E_BUSY);
    assert(ws63_native_work_configure(host,p)==AUDIO_E_BUSY);
    irq=1;assert(!ws63_native_work_producer_owned());
    assert(ws63_native_work_kick()==AUDIO_E_CONTEXT);
    ws63_native_work_notify_deadline();irq=0;
    uint32_t reasons=0;
    assert(ws63_native_work_producer_reasons(&reasons)==AUDIO_OK && (reasons&4u));
    ws63_native_work_notify_receive();ws63_native_work_notify_control();ws63_native_work_notify_submission();ws63_native_work_notify();
    assert(ws63_native_work_producer_reasons(&reasons)==AUDIO_OK && reasons==31u);
    if(previous_run) {
        unsigned before=hosts;
        tid=7;previous_run(previous_instance,0,previous_argument);
        previous_cancel(previous_instance,0,previous_argument);tid=1;
        assert(hosts==before && ws63_native_work_producer_owned());
        assert(ws63_native_work_kick()==AUDIO_E_BUSY);
    }
    if(mode==1)assert(ws63_native_work_stop()==AUDIO_E_BUSY);
    if(mode==2)g_gle_fsminst=&fsm2;
}
static void run(int cancel)
{
    assert(queued);native_callback f=cancel?cancelled:queued;
    previous_run=queued;previous_cancel=cancelled;
    previous_argument=argument;previous_instance=instance;queued=NULL;
    tid=7;f(instance,0,argument);tid=1;
}
static void start(void)
{
    g_gle_fsminst=&fsm1;
    assert(ws63_native_work_configure(host,&user)==AUDIO_OK);
    assert(ws63_native_work_signal_enable()==AUDIO_OK);
    assert(ws63_native_work_set_producer(NULL,NULL)==AUDIO_E_ARGUMENT);
    irq=1;assert(ws63_native_work_set_producer(relay_fixture_producer,&user)==AUDIO_E_CONTEXT);irq=0;
    tid=9;assert(ws63_native_work_set_producer(relay_fixture_producer,&user)==AUDIO_E_CONTEXT);tid=1;
    assert(ws63_native_work_set_producer(relay_fixture_producer,&user)==AUDIO_OK);
}
int main(void)
{
    uint32_t unchanged=123;
    assert(ws63_native_work_producer_reasons(&unchanged)==AUDIO_E_CONTEXT && unchanged==123);
    assert(ws63_native_work_producer_reasons(NULL)==AUDIO_E_ARGUMENT);
    assert(!ws63_native_work_producer_owned());start();
    assert(ws63_native_work_kick()==AUDIO_OK && produces==1 && posts==1 && hosts==0);
    assert(ws63_native_work_set_producer(relay_fixture_producer,&user)==AUDIO_E_BUSY);
    run(0);assert(hosts==1);
    /* Queued cancellation returns custody only after the producer completed. */
    assert(ws63_native_work_kick()==AUDIO_OK && produces==2);run(1);
    assert(hosts==1 && ws63_native_work_kick()==AUDIO_OK);run(0);assert(hosts==2);
    assert(ws63_native_work_stop()==AUDIO_OK);
    start();mode=1;unsigned before=posts;
    assert(ws63_native_work_kick()==AUDIO_E_STATE && posts==before && !queued);
    assert(!ws63_native_work_producer_owned() && ws63_native_work_stop()==AUDIO_OK);
    start();mode=2;
    assert(ws63_native_work_kick()==AUDIO_E_STATE && posts==before && !queued);
    assert(!ws63_native_work_producer_owned() && ws63_native_work_stop()==AUDIO_OK);
    /* Legacy configuration under the candidate still uses the same Host slot. */
    mode=0;g_gle_fsminst=&fsm1;
    assert(ws63_native_work_configure(host,&user)==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_OK);run(0);
    assert(ws63_native_work_set_producer(relay_fixture_producer,&user)==AUDIO_E_BUSY);
    assert(ws63_native_work_stop()==AUDIO_OK);
    assert(!depth && !irq);puts("relay producer/Host single-slot ownership: pass (FSM/kernel fixtures)");
    return 0;
}
