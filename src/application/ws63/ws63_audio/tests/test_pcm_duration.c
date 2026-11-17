/* Actual core/endpoint with modeled transport and clock; no RF evidence. */
#ifndef WS63_AUDIO_PCM_DURATION_MS
#define WS63_AUDIO_PCM_DURATION_MS 60000
#endif
#define main default_endpoint_models_unused
#include "test_pcm_endpoint.c"
#undef main
static void duration_cycle(unsigned node)
{
    init(node);
    const unsigned frames=WS63_AUDIO_PCM_DURATION_MS/10u;
    for(unsigned i=0;i<frames;i++) {
        clock_us=endpoint.origin+(uint64_t)i*10000;
        assert(audio_poll(&core)==AUDIO_OK); /* normal Host pass precedes producer */
        assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
        inject(i,65000+i,0); /* Both ramp and standard16-bit SDU sequence wrap. */
        assert(!endpoint.bad && !endpoint.duplicates && !endpoint.fault);
    }
    assert(endpoint.received==frames && endpoint.submitted==frames && endpoint.sent==frames);
    assert(core.stats.rx_bytes==(uint64_t)frames*320u && core.stats.rx_accepted==frames && core.stats.rx_delivered==frames);
    assert(endpoint.consumed==frames-6u && !endpoint.zero && !endpoint.skipped && !endpoint.rejected);
    assert(endpoint.sample_count==4 && !stream_prints && core.stats.rx_reordered==0);
    assert(deadline_due==endpoint.origin+SOURCE_DURATION_US);
    assert(transmissions==frames && endpoint.source_attempts==frames);
    assert(endpoint.source_sample_count==4 && !endpoint.skip_events);
    assert(endpoint.source_run.generated==frames && endpoint.source_run.generation==endpoint.tx.generation &&
        endpoint.source_run.first_index==0 && endpoint.source_run.last_index==frames-1 &&
        endpoint.source_run.first_us==endpoint.origin && endpoint.source_run.last_us==endpoint.origin+(uint64_t)(frames-1)*10000 &&
        !endpoint.source_run.stop_kind && !endpoint.source_run.clock_errors);
    assert(endpoint.poll_gap_max==10000 && !endpoint.phase_sum && !endpoint.phase_max);
    clock_us=endpoint.origin+SOURCE_DURATION_US;
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(poll_stop_tail()==AUDIO_OK && !deadline_active);
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==1);
    assert(!core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2);
    assert(!core.stats.rx_cancel_after && !core.stats.rx_cancel_before && core.stats.consumed==frames);
    assert(core.stats.tx_high_water<=2 && core.stats.rx_high_water<=AUDIO_RX_SLOTS);
    assert(endpoint.received==frames && !endpoint.bad && !endpoint.duplicates);
    assert(endpoint.trace_end>=endpoint.origin+SOURCE_DURATION_US && endpoint.trace_end<endpoint.origin+SOURCE_DURATION_US+100000);
    assert(endpoint.source_run.stop_observed_us>=endpoint.origin+SOURCE_DURATION_US && endpoint.source_run.stop_observed_us<=endpoint.trace_end &&
        endpoint.source_run.stop_kind==(node==1?1u:5u));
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
    printf("%u ms endpoint and modulo/SDU wraps PASS; Host models only\n",
        (unsigned)WS63_AUDIO_PCM_DURATION_MS);return 0;
}
