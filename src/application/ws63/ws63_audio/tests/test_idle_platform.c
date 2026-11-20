/* Actual public core/platform/coordinator. Service/native completion are the
 * existing fixture; this tests fresh pending/queue state,not a cached hint. */
#define WS63_AUDIO_PCM_IDLE_TIMEOUT 1
#define main unused_session_backend_model
#include "test_session_backend.c"
#undef main
audio_result audio_service_session_pcm_next_delivery(uint32_t g,uint64_t *out)
{(void)g;(void)out;return AUDIO_E_BUSY;}
int main(void)
{
    audio_callbacks cb={.event=event,.receive=rx,.sent=tx,.consume=sink};
    assert(audio_ws63_init_policy(&cb,AUDIO_SECURITY_PLAINTEXT_EXPERIMENT,&context)==AUDIO_OK);
    assert(audio_ws63_host_attach(0,1)==AUDIO_OK);establish(0);start(0);
    uint32_t gen=context->generation;tid=16;
    assert(audio_ws63_relay_idle_ready(15,gen));
    assert(!audio_ws63_relay_idle_ready(16,gen) && !audio_ws63_relay_idle_ready(15,gen+1));
    irq=1;assert(!audio_ws63_relay_idle_ready(15,gen));irq=0;
    uint8_t pcm[TEST_PCM_BYTES];memset(pcm,0x63,sizeof(pcm));
    audio_stream_handle h={gen,1};uint32_t ticket=0;
    assert(audio_submit(context,h,pcm,sizeof(pcm),now,&ticket)==AUDIO_OK);
    assert(!audio_ws63_relay_idle_ready(15,gen)); /* queued TX */
    tid=15;assert(audio_ws63_host_flush_submissions()==AUDIO_OK);tid=16;
    assert(audio_ws63_relay_idle_ready(15,gen)); /* in-flight uses real completion wake */
    media.sent(media.user,h,ticket,AUDIO_E_TX_UNCONFIRMED);
    assert(!audio_ws63_relay_idle_ready(15,gen)); /* public completion awaiting task */
    tid=15;poll();assert(sent==1);tid=16;assert(audio_ws63_relay_idle_ready(15,gen));
    audio_rx_info info={.sequence=1,.length=TEST_PCM_BYTES,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    media.receive(media.user,(audio_stream_handle){gen,2},pcm,&info);
    assert(!audio_ws63_relay_idle_ready(15,gen)); /* formal callback still queued */
    tid=15;poll();tid=16;assert(received==1 && audio_ws63_relay_idle_ready(15,gen));
    /* STOP need not have emitted a native notification yet: fresh public
     * pending/state alone prevents suppressing the original timeout poll. */
    assert(audio_request(context,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(!audio_ws63_relay_idle_ready(15,gen));
    tid=15;poll();finish_stop();assert(!audio_ws63_relay_idle_ready(15,context->generation));
    puts("actual platform idle snapshot: queued TX/completion/RX/control,owner,generation,IRQ and STOP gates; service/native fixtures,no RF");
    return 0;
}
