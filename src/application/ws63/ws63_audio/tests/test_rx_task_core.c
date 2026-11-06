/* Existing core contracts plus bounded task delivery, never a radio result. */
#define main retained_core_models
#include "test_audio.c"
#undef main
static fixture task;
static uint8_t pcm[320];
int main(void)
{
    assert(retained_core_models()==0);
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
    assert(receive_frame(&task,0,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);task.stop_in_rx=1;
    assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_OK && task.received==1 &&
        task.core.state==AUDIO_STOPPING && task.core.pending && task.core.stats.rx_used==2 &&
        task.core.stats.tx_used==1 && task.core.stats.credits==1 && !task.sent && task.transmit_calls==1);
    assert(audio_backend_poll_rx(&task.core,h.generation)==AUDIO_E_BUSY && task.core.stats.rx_task_state==1);
    /* Only the existing STOP quiescence certificate, processed by full poll,
     * retires borrowed TX and cancels both before/after-callback RX copies. */
    assert(audio_poll(&task.core)==AUDIO_OK && task.core.state==AUDIO_READY && !task.core.stats.rx_used &&
        task.core.stats.credits==2 && task.core.stats.rx_cancel_before==1 && task.core.stats.rx_cancel_after==1);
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
    puts("RX task-only public delivery: same core gates/borrow/STOP; no TX, sink or RF success inferred");return 0;
}
