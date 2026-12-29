/* Existing core contracts plus bounded task delivery, never a radio result. */
#define main retained_core_models
#include "test_audio.c"
#undef main
#include "receive_budget_fixture.h"
static fixture task;
static uint8_t pcm[320];
static void witness_receive(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    fixture *f=u;
    assert(audio_backend_rx_returned(&f->core,h,i)==AUDIO_E_BUSY);
    received(u,h,p,i); /* actual application callback, still borrowed */
    assert(audio_backend_rx_returned(&f->core,h,i)==AUDIO_E_BUSY);
}
static void formal_receipt(void)
{
    init(&task,2);start(&task,10000);audio_stream_handle h=rx_handle(&task);
    task.core.callbacks.receive=witness_receive;
    audio_rx_info info=frame_info(65535,task.time-10u,task.time);
    assert(audio_backend_receive(&task.core,h,pcm,&info)==AUDIO_OK);
    assert(audio_backend_rx_returned(&task.core,h,&info)==AUDIO_E_BUSY && !task.received);
    assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_OK && task.received==1);
    audio_stats before=task.core.stats;
    assert(audio_backend_rx_returned(&task.core,h,&info)==AUDIO_OK);
    assert(!memcmp(&before,&task.core.stats,sizeof(before))); /* read-only */
    audio_rx_info wrong=info;++wrong.delivery.complete_after_us;
    assert(audio_backend_rx_returned(&task.core,h,&wrong)==AUDIO_E_BUSY);
    wrong=info;++wrong.delivery.projection.schedule_epoch;
    assert(audio_backend_rx_returned(&task.core,h,&wrong)==AUDIO_E_BUSY);
    assert(audio_backend_rx_returned(&task.core,(audio_stream_handle){h.generation+1u,2},&info)==AUDIO_E_STALE);
    task.irq=1;assert(audio_backend_rx_returned(&task.core,h,&info)==AUDIO_E_CONTEXT);task.irq=0;
    task.time=task.core.next_playout;
    assert(audio_poll(&task.core)==AUDIO_OK && task.consumed==1);
    assert(audio_backend_rx_returned(&task.core,h,&info)==AUDIO_E_BUSY); /* no history */
    info=frame_info(0,task.time-10u,task.time);
    assert(audio_backend_receive(&task.core,h,pcm,&info)==AUDIO_OK);
    assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_OK && task.received==2);
    assert(audio_backend_rx_returned(&task.core,h,&info)==AUDIO_OK);
    op(&task,AUDIO_STOP,NULL);
    assert(audio_backend_rx_returned(&task.core,h,&info)==AUDIO_E_STALE);
}
/* A receive-only wake projects the absolute cursor without advancing it.
 * At the exact second boundary even sequence zero has lost its slot. */
static void rx_only_cursor_boundary(void)
{
    for (int edge=-1; edge<=1; ++edge) {
        init(&task,2);start(&task,10000);
        audio_stream_handle h=rx_handle(&task);
        assert(receive_frame(&task,65534,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
        task.time=task.core.next_playout;
        assert(audio_poll(&task.core)==AUDIO_OK && task.consumed==1);
        uint64_t due=task.core.next_playout;
        task.time=due+(uint32_t)(20000+edge);
        assert(receive_frame(&task,65535,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
        assert(receive_frame(&task,0,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
        assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_OK);
        assert(task.core.next_sequence==65535 && task.core.next_playout==due);
        assert(task.consumed==1 && !task.zeros && !task.core.stats.consumer_skipped);
        unsigned live=edge<0;
        assert(task.received==1+live && task.core.stats.rx_expire_before==2-live);
        assert(task.core.stats.rx_used==live && !task.core.stats.rx_expire_after);
        assert(audio_poll(&task.core)==AUDIO_OK && task.received==1+live);
        assert(task.consumed==1+live && task.zeros==1-live && !task.core.stats.rx_used);
        assert(task.core.stats.consumer_skipped==2-live && task.core.next_sequence==2-live);
        assert(task.core.next_playout==due+(3-live)*10000u);
        op(&task,AUDIO_STOP,NULL);op(&task,AUDIO_RELEASE,NULL);
        assert(task.core.stats.credits==2);
    }
}
#ifdef AUDIO_RX_PENDING_MASK
static unsigned releases,inject_at,stall;
static unsigned order[3];
static void pending_irq(fixture *f,uint16_t seq)
{
    audio_rx_info info={.sequence=seq,.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    assert(!f->locked && !f->irq);f->irq=1;
    assert(audio_backend_receive(&f->core,(audio_stream_handle){f->core.generation,2},pcm,&info)==AUDIO_OK);
    f->irq=0;
}
static void pending_release(void *u,uintptr_t key)
{
    fixture *f=u;unsigned expected=0;
    for(unsigned i=0;i<AUDIO_RX_SLOTS;++i)if(f->core.rx[i].state==1)expected|=1u<<i;
    assert(f->core.rx_pending==expected);
    give(u,key);
    if(++releases==inject_at) { inject_at=0;pending_irq(f,0); }
}
static void pending_receive(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    fixture *f=u;
    assert(f->core.rx_borrowed && (f->core.rx_pending&(1u<<(f->core.rx_borrowed-1u))));
    assert(audio_backend_poll_rx(&f->core,h.generation)==AUDIO_E_BUSY);
    assert(f->received<3);order[f->received]=info->sequence;
    if(info->sequence==1) { pending_irq(f,2);pending_irq(f,3); }
    received(u,h,p,info);
    if(stall && info->sequence==3)f->time+=20000;
}
static void pending_cases(void)
{
    init(&task,2);start(&task,10000);task.core.backend.unlock=pending_release;
    uint32_t g=task.core.generation;
    releases=0;assert(audio_backend_poll_rx(&task.core,g)==AUDIO_OK && releases==3);
    releases=0;inject_at=2; /* after the empty suffix was sampled */
    assert(audio_backend_poll_rx(&task.core,g)==AUDIO_OK && !inject_at && !task.received && task.core.rx_pending==1);
    for(unsigned i=0;i<AUDIO_RX_SLOTS;i++) {
        if(i)pending_irq(&task,(uint16_t)i);
        assert(task.core.rx_pending==(1u<<i));
        releases=0;
        assert(audio_backend_poll_rx(&task.core,g)==AUDIO_OK && task.received==i+1u);
        /* Entry, borrow, return, optional empty suffix, exit, plus three
         * checks made by the fixture inside the application callback. */
        assert(releases==(i+1u==AUDIO_RX_SLOTS?7u:8u));
    }
    assert(task.core.stats.rx_used==AUDIO_RX_SLOTS && !task.core.rx_pending);
    releases=0;assert(audio_backend_poll_rx(&task.core,g)==AUDIO_OK && releases==3);
    op(&task,AUDIO_STOP,NULL);
    assert(audio_request(&task.core,AUDIO_START,NULL)==AUDIO_OK);
    pending_irq(&task,10);task.control_result=AUDIO_E_UNSUPPORTED;
    assert(audio_poll(&task.core)==AUDIO_OK && task.core.state==AUDIO_READY && !task.core.rx_pending);
    task.control_result=AUDIO_OK;op(&task,AUDIO_START,NULL);
    for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)pending_irq(&task,(uint16_t)i);
    assert(task.core.rx_pending==AUDIO_RX_PENDING_MASK);
    assert(audio_backend_radio(&task.core,task.core.generation,1)==AUDIO_OK && !task.core.rx_pending);

    for(unsigned full=0;full<2;full++) {
        init(&task,2);start(&task,10000);task.core.backend.unlock=pending_release;
        task.core.callbacks.receive=pending_receive;stall=full;
        pending_irq(&task,0);pending_irq(&task,1);
        task.time=task.core.next_playout+10000; /* expires slot 0 just before borrowing slot 1 */
        if(full)assert(audio_poll(&task.core)==AUDIO_OK);
        else assert(audio_backend_poll_rx(&task.core,task.core.generation)==AUDIO_OK);
        /* Callback 1 fills slots 0 and 2. Only 2 is ahead of the cursor. */
        assert(task.received==2 && order[0]==1 && order[1]==3);
        if(full)assert(!task.core.rx_pending && task.core.stats.rx_expire_before==2 && task.consumed==1);
        else {
            assert(task.core.rx_pending==1 && task.core.stats.rx_expire_before==1);
            assert(audio_backend_poll_rx(&task.core,task.core.generation)==AUDIO_OK);
            assert(!task.core.rx_pending && task.core.stats.rx_expire_before==1 && task.received==3 && order[2]==2);
        }
    }
}
#endif
int main(void)
{
#ifdef AUDIO_RX_PENDING_MASK
    pending_cases();
#endif
    assert(retained_core_models()==0);
    formal_receipt();
    rx_only_cursor_boundary();
    init(&task,2);start(&task,10000);audio_stream_handle h=rx_handle(&task);
    uint32_t ticket=0;audio_stream_handle txh={h.generation,1};
    assert(audio_submit(&task.core,txh,pcm,sizeof(pcm),task.time,&ticket)==AUDIO_OK);
    assert(receive_frame(&task,65535,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    uint64_t playout=task.core.next_playout;
    assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_OK && task.received==1 && !task.transmit_calls &&
        !task.consumed && task.core.stats.tx_used==1 && task.core.stats.credits==1 && task.core.next_playout==playout);
    assert(task.core.stats.rx_task_calls==1 && task.core.stats.rx_task_runs==1 && task.core.stats.rx_task_delivered==1);
    assert(audio_poll(&task.core)==AUDIO_OK && task.transmit_calls==1 && task.received==1);
    assert(audio_backend_tx_done(&task.core,h.generation,ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_OK && task.core.stats.credits==1 && !task.sent);
    assert(audio_poll(&task.core)==AUDIO_OK && task.core.stats.credits==2 && task.sent==1);
    assert(receive_frame(&task,0,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    task.irq=1;assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_E_CONTEXT && task.received==1);task.irq=0;
    task.core.polling=1;assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_E_BUSY && task.received==1);task.core.polling=0;
    assert(audio_backend_poll_rx(&task.core,h.generation+1)==AUDIO_E_STALE && task.received==1);
    assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_OK && task.received==2 && task.core.next_playout==playout);
    assert(task.core.stats.rx_task_busy==1 && task.core.stats.rx_task_context==1 && task.core.stats.rx_task_stale==1);

    init(&task,2);start(&task,10000);h=rx_handle(&task);txh=(audio_stream_handle){h.generation,1};
    assert(audio_submit(&task.core,txh,pcm,sizeof(pcm),task.time,&ticket)==AUDIO_OK);
    assert(audio_poll(&task.core)==AUDIO_OK && task.core.stats.credits==1 && task.borrowed);
    assert(receive_frame(&task,65535,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
#ifdef AUDIO_RX_PENDING_MASK
    task.core.backend.unlock=pending_release;
#endif
    assert(receive_frame(&task,0,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);task.stop_in_rx=1;
    assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_OK && task.received==1 &&
        task.core.state==AUDIO_STOPPING && task.core.pending && task.core.stats.rx_used==2 &&
        task.core.stats.tx_used==1 && task.core.stats.credits==1 && !task.sent && task.transmit_calls==1);
    assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_E_BUSY && task.core.stats.rx_task_state==1);
    /* Native certificate retires TX independently; only the committed formal
     * callback tail survives until its original playback opportunity. */
    assert(audio_poll(&task.core)==AUDIO_OK && task.core.state==AUDIO_STOPPING && task.core.stats.rx_used==1 &&
        task.core.stats.credits==2 && task.core.stats.rx_cancel_before==1 && !task.core.stats.rx_cancel_after);
    task.time=task.core.next_playout;
    assert(audio_poll(&task.core)==AUDIO_OK && task.core.state==AUDIO_READY && !task.core.stats.rx_used && task.consumed==1);
    assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_E_STALE && task.received==1);

    init(&task,2);start(&task,10000);h=rx_handle(&task);
    assert(receive_frame(&task,1,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK && receive_frame(&task,2,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    playout=task.core.next_playout;task.rx_delay_us=100001;
    assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_OK && task.received==1 &&
        task.core.stats.rx_expire_before==1 && !task.consumed && task.core.next_playout==playout);

    init(&task,2);start(&task,10000);h=rx_handle(&task);
    assert(receive_frame(&task,1,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    const uint64_t bad_clock[]={task.time,task.time,task.time-1};
    stop_clock_script=bad_clock;stop_clock_index=0;
    assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_E_DATA && task.received==1 &&
        task.core.stats.rx_task_errors==1 && task.core.stats.rx_task_delivered==1 && !task.core.polling);
    stop_clock_script=NULL;
    assert(audio_poll(&task.core)==AUDIO_OK && task.received==1); /* no retry/double delivery */
    /* Loss+restore can both arrive before the next full poll. The application
     * must see the pending loss first and may STOP there, before any new RX. */
    init(&task,2);start(&task,10000);h=rx_handle(&task);
    assert(receive_frame(&task,0,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(audio_backend_radio(&task.core,h.generation,1)==AUDIO_OK && !task.core.stats.rx_used);
    assert(audio_backend_radio(&task.core,h.generation,0)==AUDIO_OK);
    assert(receive_frame(&task,1,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);task.stop_in_sync=1;
    assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_E_BUSY && !task.received && !task.sync_events);
    assert(audio_poll(&task.core)==AUDIO_OK && !task.received && task.core.state==AUDIO_STOPPING && task.core.pending &&
        task.sync_events==1 && task.sync_log[0]==AUDIO_SYNC_LOST);
    /* Even when loss has already been reported, restore notification precedes
     * new media. The RX-only entry must not itself run state-event callbacks. */
    init(&task,2);start(&task,10000);h=rx_handle(&task);
    assert(audio_backend_radio(&task.core,h.generation,1)==AUDIO_OK);
    assert(audio_poll(&task.core)==AUDIO_OK && task.sync_events==1);
    assert(audio_backend_radio(&task.core,h.generation,0)==AUDIO_OK);
    assert(receive_frame(&task,1,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_E_BUSY && !task.received && task.sync_events==1);
    assert(audio_poll(&task.core)==AUDIO_OK && task.received==1 && task.sync_log[1]==AUDIO_SYNC_NONE);
    puts("RX task-only public delivery: same core gates/borrow/STOP; no TX, sink or RF success inferred");return 0;
}
