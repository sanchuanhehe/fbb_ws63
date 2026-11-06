#define main retained_session_models
#include "test_session_backend.c"
#undef main
int main(void)
{
    audio_callbacks cb={.event=event,.receive=rx,.sent=tx,.consume=sink};
    assert(audio_ws63_init_policy(&cb,AUDIO_SECURITY_PLAINTEXT_EXPERIMENT,&context)==AUDIO_OK);
    assert(audio_ws63_host_attach(0,1)==AUDIO_OK);establish(0);start(0);
    audio_stream_handle h,receive_h;assert(audio_get_streams(context,&h,&receive_h)==AUDIO_OK);
    uint8_t pcm[TEST_PCM_BYTES];memset(pcm,0x63,sizeof(pcm));uint32_t ticket;
    assert(audio_submit(context,h,pcm,sizeof(pcm),now,&ticket)==AUDIO_OK);
    audio_rx_info info={.sequence=65535,.length=TEST_PCM_BYTES,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    media.receive(media.user,receive_h,pcm,&info);
    assert(received==1 && !native_submitted && !consumed && context->stats.credits==1 &&
        context->stats.tx_used==1 && context->stats.rx_task_delivered==1);
    assert(audio_ws63_host_flush_submissions()==AUDIO_OK && native_submitted==1 && received==1);
    info.sequence=0;context->polling=1;media.receive(media.user,receive_h,pcm,&info);context->polling=0;
    assert(received==1 && context->stats.rx_task_busy==1);poll();assert(received==2);
    info.sequence=1;tid=16;media.receive(media.user,receive_h,pcm,&info);tid=15;
    assert(received==2);poll();assert(received==3); /* owner required for direct dispatch */
    info.sequence=2;irq=1;media.receive(media.user,receive_h,pcm,&info);irq=0;
    assert(received==3);poll();assert(received==4); /* ordinary ISR copy contract retained */
    unsigned before=local_calls[AUDIO_AS_STOP];stop_in_rx=1;info.sequence=3;
    media.receive(media.user,receive_h,pcm,&info);
    assert(received==5 && audio_get_state(context)==AUDIO_STOPPING && context->pending &&
        local_calls[AUDIO_AS_STOP]==before && context->stats.tx_used==1 && context->stats.credits==1);
    poll(); /* dispatch accepted async core STOP; native transaction follows */
    finish_stop();assert(!context->stats.tx_used && !context->stats.rx_used && context->stats.credits==2);
    start(0);assert(audio_get_streams(context,&h,&receive_h)==AUDIO_OK);
    before=received;unsigned native_stops=local_calls[AUDIO_AS_STOP];
    observation.pending_opcode=AUDIO_AS_STOP;info.sequence=4;
    media.receive(media.user,receive_h,pcm,&info);
    assert(received==before && audio_get_state(context)==AUDIO_STOPPING && context->pending &&
        local_calls[AUDIO_AS_STOP]==native_stops); /* same peer STOP gate before callback */
    puts("Actual coordinator/core immediate RX: queued TX, nested poll, async STOP and peer STOP; service native boundary modeled");return 0;
}
