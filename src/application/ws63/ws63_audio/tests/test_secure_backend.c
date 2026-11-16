/* Real public engine/platform/coordinator, modeled live service security.
 * Separate processes cover irreversible fault latches; no hardware claim. */
#define main retained_plain_backend_models
#include "test_session_backend.c"
#undef main
static audio_result security_result=AUDIO_E_SECURITY;
static unsigned security_calls;
audio_result audio_service_session_security_ready(uint32_t generation)
{
    assert(!irq && !depth && tid==15 && generation==observation.generation);
    ++security_calls;return security_result;
}
int main(int argc,char **argv)
{
    assert(argc==2);const char *mode=argv[1];
    audio_callbacks cb={.event=event,.receive=rx,.sent=tx,.consume=sink};
    assert(audio_ws63_init_policy(&cb,AUDIO_SECURITY_PLAINTEXT_EXPERIMENT,&context)==AUDIO_E_SECURITY && !context);
    irq=1;assert(audio_ws63_init(&cb,&context)==AUDIO_E_CONTEXT);irq=0;
    assert(audio_ws63_init(&cb,&context)==AUDIO_OK);
    assert(context->backend.capabilities&AUDIO_BACKEND_SECURITY);
    assert(!(context->backend.capabilities&AUDIO_BACKEND_PLAINTEXT_EXPERIMENT));
    assert(strstr(audio_ws63_backend_status(),"security-required"));
    assert(audio_ws63_host_attach(0,1)==AUDIO_E_SECURITY && !aborts);
    security_result=AUDIO_E_STALE;assert(audio_ws63_host_attach(0,1)==AUDIO_E_STALE && !aborts);
    security_result=AUDIO_OK;assert(audio_ws63_host_attach(0,1)==AUDIO_OK);
    if(!strcmp(mode,"request")) {
        security_result=AUDIO_E_SECURITY;
        assert(audio_request(context,AUDIO_DISCOVER,NULL)==AUDIO_OK);
        (void)audio_ws63_host_poll();
        assert(aborts && audio_backend_failure(context)==AUDIO_E_SECURITY && !configuration_requests);
        return 0;
    }
    establish(0);start(0);
    uint8_t pcm[TEST_PCM_BYTES];memset(pcm,0x63,sizeof(pcm));
    audio_stream_handle h,rh;assert(audio_get_streams(context,&h,&rh)==AUDIO_OK);uint32_t ticket=0;
    assert(audio_submit(context,h,pcm,sizeof(pcm),now,&ticket)==AUDIO_OK);
    assert(audio_ws63_host_flush_submissions()==AUDIO_OK && native_submitted==1);
    assert(context->stats.tx_used==1 && context->stats.credits==1);
    audio_rx_info info={.sequence=1,.status=AUDIO_RX_VALID,.length=TEST_PCM_BYTES,
        .reference_us=now,.time_quality=AUDIO_TIME_LOCAL};
    if(!strcmp(mode,"normal") || !strcmp(mode,"cleanup") || !strcmp(mode,"restart")) {
        media.sent(media.user,h,ticket,AUDIO_E_TX_UNCONFIRMED);poll();
        assert(sent==1 && context->stats.tx_used==0 && context->stats.credits==2);
        request(AUDIO_STOP);
        if(!strcmp(mode,"cleanup"))security_result=AUDIO_E_SECURITY;
        finish_stop();
        if(!strcmp(mode,"restart")) {
            unsigned opened=local_calls[AUDIO_AS_OPEN],configured=configuration_requests;
            uint32_t old_generation=h.generation;
            assert(context->generation>old_generation && observation.associated==3 && !aborts);
            start(0);assert(audio_get_streams(context,&h,&rh)==AUDIO_OK && h.generation>old_generation);
            unsigned stale=sent;
            media.sent(media.user,(audio_stream_handle){old_generation,1},ticket,AUDIO_E_TX_UNCONFIRMED);
            assert(sent==stale && !aborts && context->stats.tx_used==0 && context->stats.credits==2);
            assert(audio_submit(context,h,pcm,sizeof(pcm),now,&ticket)==AUDIO_OK);
            assert(audio_ws63_host_flush_submissions()==AUDIO_OK && native_submitted==2);
            media.sent(media.user,h,ticket,AUDIO_E_TX_UNCONFIRMED);poll();
            assert(sent==2 && !context->stats.tx_used && context->stats.credits==2 && context->stats.tx_unconfirmed==2);
            unsigned before_rx=received,before_sink=consumed;
            media.receive(media.user,(audio_stream_handle){old_generation,2},pcm,&info);
            assert(received==before_rx && !context->stats.rx_used);
            info.reference_us=now;
            media.receive(media.user,rh,pcm,&info);poll();
            assert(received==before_rx+1 && context->stats.rx_used==1);
            now+=60000;poll();assert(consumed==before_sink+1 && !context->stats.rx_used);
            assert(local_calls[AUDIO_AS_OPEN]==opened && configuration_requests==configured);
            request(AUDIO_STOP);finish_stop();
        }
        request(AUDIO_RELEASE);poll();
        observation.ready=0;observation.associated=0;observation.retired=1;
        respond();assert(audio_get_state(context)==AUDIO_DISCONNECTED && !aborts);
    } else {
        if(!strcmp(mode,"queued-rx")) {
#ifdef WS63_AUDIO_PCM_RX_TASK_DISPATCH
            /* A real nested-poll ingress must remain queued, so subsequent
             * security loss can still suppress its formal task callback. */
            context->polling=1;
#endif
            media.receive(media.user,(audio_stream_handle){h.generation,2},pcm,&info);
#ifdef WS63_AUDIO_PCM_RX_TASK_DISPATCH
            context->polling=0;
#endif
        }
        security_result=AUDIO_E_SECURITY;
        if(!strcmp(mode,"transmit")) {
            /* Exercise a real borrowed TX slot. A direct call with a made-up
             * ticket is now rejected before dispatch/origin lookup. */
            uint32_t rejected=0;
            assert(audio_submit(context,h,pcm,sizeof(pcm),now,&rejected)==AUDIO_OK && rejected!=ticket);
            (void)audio_poll(context); /* bypass coordinator poll: test the TX security gate */
            assert(native_submitted==1 && audio_backend_failure(context)==AUDIO_E_SECURITY);
        }
        if(!strcmp(mode,"rx"))media.receive(media.user,(audio_stream_handle){h.generation,2},pcm,&info);
        /* Native completion still returns the accepted slot after security
         * loss; a late result is not a new media submission or RF ACK. */
        media.sent(media.user,h,ticket,AUDIO_E_TX_UNCONFIRMED);
        (void)audio_ws63_host_poll();
        assert(!received && aborts && audio_backend_failure(context)==AUDIO_E_SECURITY);
        assert(!context->stats.tx_used && context->stats.credits==2);
        assert(audio_submit(context,h,pcm,sizeof(pcm),now,&ticket)!=AUDIO_OK);
        quiescent_result=AUDIO_E_BUSY;
        assert(audio_ws63_host_rearm(observation.generation)==AUDIO_E_BUSY);
    }
    assert(security_calls);puts("Required-security admission/retirement model only");return 0;
}
