/* Real public engine/coordinator. The separately tested SDK readback boundary
 * is modeled here; a consumed CONFIGURE response must not be consumed twice. */
#define main retained_backend_models
#include "test_session_backend.c"
#undef main
static unsigned readbacks,prepares;
static audio_result prepare_result=AUDIO_E_BUSY;
static uint32_t readback_generation,readback_token;
static audio_result readback_result=AUDIO_E_BUSY;
audio_result audio_service_session_peer_prepare(uint32_t parent,uint32_t generation,uint32_t token,
    const audio_pcm_format *format)
{
    assert(!irq && !depth && tid==15 && parent==observation.generation && generation==context->generation);
    assert(token && format->sdu_bytes==320 && format->interval_us==10000 && !remote_op && !configuration_requests);
    ++prepares;return prepare_result;
}
audio_result audio_service_session_peer_readback(uint32_t parent,uint32_t generation,uint32_t token,
    const audio_pcm_format *format)
{
    assert(!irq && !depth && tid==15 && parent==observation.generation && generation==context->generation);
    assert(token && format->sdu_bytes==320 && format->interval_us==10000 && !remote_op);
    if(readbacks)assert(generation==readback_generation && token==readback_token);
    readback_generation=generation;readback_token=token;++readbacks;return readback_result;
}
int main(int argc,char **argv)
{
    const char *mode=argc==2?argv[1]:"normal";assert(argc<=2);
    int passive=!strcmp(mode,"passive");
    audio_callbacks cb={.event=event,.receive=rx,.sent=tx,.consume=sink};
    assert(audio_ws63_init_policy(&cb,AUDIO_SECURITY_PLAINTEXT_EXPERIMENT,&context)==AUDIO_OK);
    assert(audio_ws63_host_attach(0,!passive)==AUDIO_OK);
    request(AUDIO_DISCOVER);poll();assert(audio_get_state(context)==AUDIO_DISCOVERED);
    request(AUDIO_CONFIGURE);poll();
    if(passive) {
        assert(!remote_op && !readbacks && !prepares);
        observation.configured=3;observation.format[0]=observation.format[1]=audio_pcm_16k(10000);
        poll();assert(audio_get_state(context)==AUDIO_CONFIGURED && !readbacks && !configuration_requests);
    } else {
        assert(prepares && !remote_op && !configuration_requests && !readbacks && context->pending);
        for(unsigned i=0;i<10;++i) { now+=10;poll(); }
        assert(prepares>=11 && !remote_op && !configuration_requests && !readbacks);
        if(!strcmp(mode,"prepare-negative"))prepare_result=AUDIO_E_UNSUPPORTED;
        else if(!strcmp(mode,"prepare-timeout"))now=context->operation_deadline;
        else prepare_result=AUDIO_OK;
        now+=100;audio_result prepared=audio_ws63_host_poll();
        if(!strcmp(mode,"prepare-negative") || !strcmp(mode,"prepare-timeout")) {
            assert(audio_get_state(context)==AUDIO_FAULTED && !remote_op && !configuration_requests && !readbacks);
            if(!strcmp(mode,"prepare-negative"))assert(prepared==AUDIO_E_UNSUPPORTED && aborts);
            else {
                assert(audio_backend_failure(context)==AUDIO_E_TIMEOUT);
                prepare_result=AUDIO_OK;
                assert(audio_ws63_host_poll()==AUDIO_E_TIMEOUT && aborts);
            }
            puts("pre-CONFIGURE revalidation fails before any remote/local configuration; host model only");return 0;
        }
        assert(prepared==AUDIO_OK || prepared==AUDIO_E_BUSY); /* remote CONFIGURE is still pending */
        assert(remote_op==AUDIO_AS_CONFIGURE);respond();
        assert(!remote_op && readbacks && context->pending && audio_get_state(context)==AUDIO_DISCOVERED);
        assert(audio_request(context,AUDIO_ENABLE,NULL)==AUDIO_E_BUSY);
        for(unsigned i=0;i<10;++i) { now+=10;poll(); }
        assert(readbacks>=11 && configuration_requests==2 && !local_calls[AUDIO_AS_OPEN] && !remote_calls[AUDIO_AS_OPEN]);
        if(!strcmp(mode,"negative"))readback_result=AUDIO_E_DATA;
        else if(!strcmp(mode,"timeout"))now=context->operation_deadline;
        else readback_result=AUDIO_OK;
        now+=1000;audio_result result=audio_ws63_host_poll();
        if(!strcmp(mode,"negative"))assert(result==AUDIO_E_DATA && aborts && audio_get_state(context)==AUDIO_FAULTED);
        else if(!strcmp(mode,"timeout")) {
            assert(audio_get_state(context)==AUDIO_FAULTED);
            assert(audio_backend_failure(context)==AUDIO_E_TIMEOUT);
            /* Core timeout precedes the coordinator's next fault observation.
             * A late successful readback cannot resurrect the operation. */
            readback_result=AUDIO_OK;
            assert(audio_ws63_host_poll()==AUDIO_E_TIMEOUT && aborts && audio_get_state(context)==AUDIO_FAULTED);
        } else assert(result==AUDIO_OK && !aborts && audio_get_state(context)==AUDIO_CONFIGURED && !context->pending);
        assert(!local_calls[AUDIO_AS_OPEN] && !remote_calls[AUDIO_AS_OPEN]);
    }
    puts("Actual public CONFIGURE waits for readback without repeated response/OPEN; host boundary model only");return 0;
}
