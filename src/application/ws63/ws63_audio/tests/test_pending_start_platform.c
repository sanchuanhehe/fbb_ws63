#define main retained_coordinator_models
#include "test_session_backend.c"
#undef main
static uint64_t held_due;
static audio_result held_result=AUDIO_E_BUSY;
audio_result audio_service_session_pcm_next_delivery(uint32_t gen,uint64_t *due)
{assert(!irq && !depth && tid==15 && gen==context->generation);if(held_result==AUDIO_OK)*due=held_due;return held_result;}
int main(int argc,char **argv)
{
    assert(argc==2);unsigned role=(unsigned)(argv[1][0]-'0');assert(role<=1);
    audio_callbacks cb={.event=event,.receive=rx,.sent=tx,.consume=sink};
    assert(audio_ws63_init_policy(&cb,AUDIO_SECURITY_PLAINTEXT_EXPERIMENT,&context)==AUDIO_OK);
    observation.role=(uint8_t)role;
    assert(audio_ws63_host_attach((uint8_t)role,1)==AUDIO_OK);establish((int)role);
    uint32_t gen=999;uint64_t due=888;
    assert(audio_ws63_host_pending_start_receive(&gen,&due)==AUDIO_E_BUSY && gen==999 && due==888);
    assert(audio_ws63_host_pending_start_receive(NULL,&due)==AUDIO_E_ARGUMENT);
    request(AUDIO_START);poll();observation.streaming=2;held_due=now+1000;held_result=AUDIO_OK;
    assert(context->pending && audio_get_state(context)==AUDIO_READY);
    assert(audio_ws63_host_pending_start_receive(&gen,&due)==AUDIO_OK && gen==context->generation && due==held_due);
    tid=16;assert(audio_ws63_host_pending_start_receive(&gen,&due)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(audio_ws63_host_pending_start_receive(&gen,&due)==AUDIO_E_CONTEXT);irq=0;
    context->polling=1;assert(audio_ws63_host_pending_start_receive(&gen,&due)==AUDIO_E_CONTEXT);context->polling=0;
    unsigned callbacks=received;uint8_t pcm[TEST_PCM_BYTES];memset(pcm,0x63,sizeof(pcm));
    audio_rx_info info={.sequence=65535,.length=TEST_PCM_BYTES,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    media.receive(media.user,(audio_stream_handle){gen,2},pcm,&info);
    assert(received==callbacks && context->stats.rx_used==1 && context->pending);
    observation.pending_opcode=AUDIO_AS_STOP;assert(audio_ws63_host_pending_start_receive(&gen,&due)==AUDIO_E_BUSY);observation.pending_opcode=0;
    ++observation.stream_generation;assert(audio_ws63_host_pending_start_receive(&gen,&due)==AUDIO_E_STALE);--observation.stream_generation;
    held_result=AUDIO_E_BUSY;gen=999;due=888;
    assert(audio_ws63_host_pending_start_receive(&gen,&due)==AUDIO_E_BUSY && gen==999 && due==888);
    held_result=AUDIO_OK;respond();assert(received==callbacks+1 && !context->pending && audio_get_state(context)==AUDIO_STREAMING);
    assert(audio_ws63_host_pending_start_receive(&gen,&due)==AUDIO_E_BUSY);
    uint32_t previous=context->generation;
    request(AUDIO_STOP);finish_stop();
    assert(audio_get_state(context)==AUDIO_READY && context->generation==previous+1 && observation.stream_generation==previous);
    request(AUDIO_START); /* backend accepted, normal bind_media poll has NOT run */
    assert(context->pending && observation.stream_generation==previous && !observation.streaming);
    gen=999;due=888;
    assert(audio_ws63_host_pending_start_receive(&gen,&due)==AUDIO_E_BUSY && gen==999 && due==888);
    poll(); /* actual next normal coordinator poll binds this generation */
    observation.streaming=2;held_due=now+1000;
    assert(audio_ws63_host_pending_start_receive(&gen,&due)==AUDIO_OK && gen==previous+1);
    respond();assert(audio_get_state(context)==AUDIO_STREAMING);
    puts("Actual pending START coordinator/core query model; no RF claim");return 0;
}
