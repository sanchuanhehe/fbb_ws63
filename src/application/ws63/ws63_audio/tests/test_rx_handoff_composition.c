/* Actual native ISR/FIFO + actual work lease/notify/execute/handoff code.
 * Kernel, Controller, EM and memcpy_s implementation are boundary fixtures.
 * The receive callback below is NATIVE, not a formal PCM/application success. */
#define WS63_TEST_REAL_WORK 1
#define main unused_native_baseline_models
#include "test_native.c"
#undef main
#include "ws63_native_work.h"
#include "los_event.h"
static int fsm;
void *g_gle_fsminst=&fsm;
typedef void (*work_callback)(void *,uint32_t,void *);
static work_callback pending_execute,pending_cancel,old_cancel;
static void *pending_instance,*pending_argument,*old_instance,*old_argument;
static unsigned producer_calls,host_calls,native_callbacks,event_writes,posts;
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
static unsigned timer_irq_injection;
#endif
static uint64_t work_clock=100000;
uint64_t uapi_tcxo_get_us(void) {work_clock+=10;return work_clock;}
unsigned LOS_EventInit(EVENT_CB_S *e)
{assert(nesting && !in_irq);e->bits=0;return LOS_OK;}
unsigned LOS_EventWrite(EVENT_CB_S *e,unsigned bits)
{
    assert(nesting && bits==1);
    if(in_irq
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
       && !timer_irq_injection
#endif
    ) {
        ws63_native_stats s;ws63_native_iob_stats(&s);
        assert(s.used && s.released==freed); /* PD retired before notification */
    }
    ++event_writes;e->bits|=bits;return LOS_OK;
}
unsigned LOS_EventRead(EVENT_CB_S *e,unsigned mask,unsigned mode,unsigned ticks)
{
    assert(!in_irq && !nesting && rx_tid==14 && mask==1 && mode==3 && ticks==1);
    if(e->bits&mask){e->bits&=~mask;return 1;}
    return LOS_ERRNO_EVENT_READ_TIMEOUT;
}
void fsm_event_func_external(void *instance,work_callback run,work_callback cancel,void *argument,uint32_t flag)
{
    assert(!in_irq && !nesting && instance==&fsm && flag==1 && !pending_execute);
    pending_execute=run;pending_cancel=cancel;pending_instance=instance;pending_argument=argument;++posts;
}
static void receive_native(const ws63_native_rx *r,void *unused)
{
    (void)unused;assert(!in_irq && !nesting && rx_tid==15 && r->handle==3 && r->generation==11);
    assert(r->length==323 && !memcmp(r->payload,expected,323) && ws63_test_em[rx_offset]==0xee);
    assert(!ws63_native_work_producer_owned());++native_callbacks;
}
static void feed(void)
{
    fill();in_irq=1;evt_task_gle_iob_process_rx_content_isr(env,0,7);in_irq=0;
}
static void producer(void *unused)
{
    (void)unused;assert(!in_irq && !nesting && rx_tid==14 && ws63_native_work_producer_owned());
    ++producer_calls;assert(ws63_native_work_kick()==AUDIO_E_BUSY);
    if(producer_calls==2)return; /* original deferred control work, no new SDU */
    if(producer_calls==4) {
        old_cancel(old_instance,0,old_argument); /* old publication cannot cancel this borrow */
        assert(ws63_native_work_producer_owned());
    }
    unsigned before=native_callbacks;feed();assert(native_callbacks==before && !pending_execute);
    ws63_native_stats s;ws63_native_iob_stats(&s);
    assert(s.used==(producer_calls==3?0u:1u));
    assert(ws63_native_work_producer_owned());
}
static void host(void *unused)
{
    (void)unused;assert(!in_irq && !nesting && rx_tid==15 && !ws63_native_work_producer_owned());++host_calls;
    if(host_calls==4)assert(ws63_native_iob_rx_pause(3,11)==AUDIO_OK); /* queued old RX is cancelled */
    assert(ws63_native_iob_poll()==AUDIO_OK);
    if(host_calls!=1)return;
    assert(native_callbacks==1);
    assert(ws63_native_work_source_scope(11,1,3000)==AUDIO_OK);
    uint64_t due=uapi_tcxo_get_us(),generated=uapi_tcxo_get_us();
    assert(ws63_native_work_source_inputs(11,1,1,due,generated,1)==AUDIO_OK);
    assert(ws63_native_work_source_mark(11,1,1,77,due,generated,AUDIO_OK)==AUDIO_OK);
    assert(ws63_native_work_flush_begin()==AUDIO_OK && ws63_native_work_flush_end(AUDIO_OK)==AUDIO_OK);
    assert(ws63_native_work_defer_control()==AUDIO_OK); /* existing slot, no second enqueue */
    assert(ws63_native_work_defer_control()==AUDIO_E_BUSY && posts==1);
    feed();assert(native_callbacks==1); /* checked copy while Host holds the same slot */
}
static void execute_host(void)
{
    assert(pending_execute && !in_irq && !nesting);work_callback run=pending_execute;pending_execute=NULL;
    rx_tid=15;run(pending_instance,0,pending_argument);rx_tid=14;
}
#ifndef WS63_RX_COMPOSITION_MAIN
#define WS63_RX_COMPOSITION_MAIN main
#endif
int WS63_RX_COMPOSITION_MAIN(void)
{
    rx_tid=15;length=323;env[6]=0x83;env[40]=3;lm[0]=3;lm[2]=0x20;lm[58]=0xa0;lm[59]=0x0f;
    for(unsigned i=0;i<sizeof(expected);i++)expected[i]=(uint8_t)(i*37u+11u);
    assert(ws63_native_iob_init(receive_native,NULL)==AUDIO_OK);
    assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK && ws63_native_iob_rx_epoch(3,11,1)==AUDIO_OK);
    rx_tid=14;assert(ws63_native_work_configure(host,NULL)==AUDIO_OK);
    assert(ws63_native_work_signal_enable()==AUDIO_OK && ws63_native_work_set_producer(producer,NULL)==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_OK);old_cancel=pending_cancel;old_instance=pending_instance;old_argument=pending_argument;
    execute_host();assert(native_callbacks==1 && ws63_native_work_wait()==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_OK);execute_host();assert(native_callbacks==2 && ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    copy_failure=1;assert(ws63_native_work_kick()==AUDIO_OK);execute_host();copy_failure=0;
    assert(native_callbacks==2 && ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    assert(ws63_native_work_kick()==AUDIO_OK);execute_host();assert(native_callbacks==2);
    assert(ws63_native_work_stop()==AUDIO_OK);
    feed();assert(native_callbacks==2 && !pending_execute); /* paused descriptors release without publication */
    rx_tid=15;ws63_native_rx_custody q=custody_check();
    assert(q.offered==5 && q.freed==5 && q.copied==3 && q.delivered==2 && q.copy_cancelled==1 &&
        q.invalid==1 && q.blocked==1 && !q.used && !q.borrowed && copy_calls==4);
    ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    q=custody_check();assert(!q.active_bindings);
    ws63_native_work_stats st;ws63_native_work_get_stats(&st);
    assert(st.posted==4 && st.executed==4 && !st.cancelled && !st.context_errors && !st.signal_errors);
    assert(producer_calls==4 && host_calls==4 && event_writes>0);
    puts("Actual checked RX/work composition: copy-before-free, exclusive producer, pending Host, stale cancel, partial failure, pause/retirement; kernel/Controller/ROM-copy modeled, not formal PCM or RF");
    return 0;
}
