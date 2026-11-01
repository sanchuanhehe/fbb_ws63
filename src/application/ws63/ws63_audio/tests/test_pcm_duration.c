/* Actual core/endpoint with modeled transport and clock; no RF evidence. */
#define WS63_AUDIO_PCM_DURATION_MS 60000
#define main default_endpoint_models_unused
#include "test_pcm_endpoint.c"
#undef main
static void duration_cycle(unsigned node)
{
    init(node);
    for(unsigned i=0;i<6000;i++) {
        clock_us=endpoint.origin+(uint64_t)i*10000;
        assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
        inject(i,65000+i,0); /* Both ramp and standard16-bit SDU sequence wrap. */
        assert(!endpoint.bad && !endpoint.duplicates && !endpoint.fault);
    }
    assert(endpoint.received==6000 && endpoint.submitted==6000 && endpoint.sent==6000);
    assert(endpoint.consumed==5994 && !endpoint.zero && !endpoint.skipped && !endpoint.rejected);
    assert(endpoint.sample_count==4 && !stream_prints && core.stats.rx_reordered==0);
    assert(deadline_due==endpoint.origin+UINT64_C(60000000));
    clock_us=endpoint.origin+SOURCE_DURATION_US;
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && !deadline_active);
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==1);
    assert(!core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2);
    assert(endpoint.received==6000 && !endpoint.bad && !endpoint.duplicates);
}
static void ramp_window(void)
{
    init(1);
    for(unsigned i=0;i<70000;i++)assert(ramp_observe(i%2048u)==0);
    assert(ramp_observe(69999u%2048u)==1);
    assert(ramp_observe(69936u%2048u)==1); /* oldest retained */
    assert(ramp_observe(69935u%2048u)==-1);
    endpoint.seen=0;endpoint.ramp_valid=0;
    assert(ramp_observe(2046)==0 && ramp_observe(0)==0);
    assert(ramp_observe(2047)==0 && ramp_observe(2047)==1); /* reordered unseen */
    assert(ramp_observe(65)==0 && ramp_observe(0)==-1); /* large advance resets window */
    assert(ramp_observe((65+1024)%2048)==-1); /* ambiguous half-period */
}
int main(void)
{
    duration_cycle(1);duration_cycle(2);ramp_window();
    init(2);clock_us=endpoint.origin+SOURCE_DURATION_US+UINT64_C(7000000)-1;
    assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);
    clock_us++;assert(audio_pcm_endpoint_poll()==AUDIO_E_TIMEOUT && !deadline_active);
    puts("60s endpoint and modulo/SDU wraps PASS; Host models only");return 0;
}
