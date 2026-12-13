/* Real public core + application callback. The complementary query_media
 * fixture runs the SSAP, channel and session backend that issue cancellation. */
#define WS63_AUDIO_QUERY_MEDIA 1
#define main retained_endpoint_models
#include "test_pcm_endpoint.c"
#undef main

static void cancel_wait(unsigned node,audio_result cancel_error)
{
    memset(&endpoint,0,sizeof(endpoint));
    clock_us=TEST_PCM_INITIAL_CLOCK_US;
    transmissions=hold_control=deadline_active=0;
    cancel_result=AUDIO_OK;
    audio_backend b={.capabilities=(AUDIO_BACKEND_REQUIRED^AUDIO_BACKEND_SECURITY)|AUDIO_BACKEND_PLAINTEXT_EXPERIMENT,
        .tx_credits=2,.lock=lock,.unlock=unlock,.now_us=clock_now,.in_isr=isr,.request=request,.transmit=transmit};
    assert(audio_core_init(&core,&b,audio_pcm_endpoint_callbacks())==AUDIO_OK);
    assert(audio_pcm_endpoint_init(&core,node)==AUDIO_OK);
    assert(audio_pcm_endpoint_attach(1)==AUDIO_OK);
    for(unsigned i=0;i<3;i++) {
        assert(!audio_pcm_endpoint_poll() && audio_poll(&core)==AUDIO_OK);
    }
    hold_control=1;
    assert(!audio_pcm_endpoint_poll() && audio_poll(&core)==AUDIO_OK);
    assert(endpoint.phase==START && endpoint.pending && core.pending && core.operation==AUDIO_START);
    deadline_active=1;cancel_result=cancel_error;
    assert(audio_backend_complete(&core,core.generation,core.token,AUDIO_E_CANCELLED)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK);
    assert(!transmissions && !endpoint.source_attempts && !endpoint.trace_start);
    if(node==1 || cancel_error!=AUDIO_OK) {
        assert(endpoint.fault==(node==1?AUDIO_E_CANCELLED:cancel_error));return;
    }
    assert(!endpoint.pending && !endpoint.fault && !deadline_active && endpoint.phase==WAIT_RELEASE);
    assert(!audio_pcm_endpoint_poll() && !core.pending && audio_get_state(&core)==AUDIO_READY);
    hold_control=0;
    assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(endpoint.phase==DONE && !endpoint.fault && audio_get_state(&core)==AUDIO_DISCONNECTED);
    assert(!transmissions && core.stats.credits==2 && !core.stats.tx_used && !core.stats.rx_used);
}

int main(void)
{
    cancel_wait(2,AUDIO_OK);
    cancel_wait(2,AUDIO_E_RESOURCE);
    cancel_wait(1,AUDIO_OK);
    return 0;
}
