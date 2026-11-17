/* Real endpoint/core at640B/20ms; modeled backend, not radio admission. */
#define TEST_PCM_INTERVAL_US 20000u
#define WS63_AUDIO_PCM_DURATION_MS 60000
#define main baseline_endpoint_models_unused
#include "test_pcm_endpoint.c"
#undef main

static void cycle(unsigned node)
{
    init(node);
    for(unsigned i=0;i<3000;i++) {
        clock_us=endpoint.origin+(uint64_t)i*20000;
        assert(audio_poll(&core)==AUDIO_OK); /* Host pass before producer */
        assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
        inject(i,65000+i,0);
        assert(!endpoint.bad && !endpoint.duplicates && !endpoint.fault);
    }
    assert(endpoint.submitted==3000 && endpoint.received==3000 && endpoint.sent==3000);
    assert(endpoint.consumed==2997 && !endpoint.zero && !endpoint.rejected && !endpoint.skipped);
    assert(core.stats.rx_bytes==UINT64_C(1920000) && core.stats.rx_reordered==0);
    assert(deadline_due==endpoint.origin+SOURCE_DURATION_US && !stream_prints);
    clock_us=endpoint.origin+SOURCE_DURATION_US;
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(poll_stop_tail()==AUDIO_OK && !deadline_active);
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==1);
    assert(!core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2);
}
static void content_and_history(void)
{
    init(1);uint8_t p[640];uint32_t frame;
    for(unsigned i=0;i<4096;i++) {
        assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(2)+(uint64_t)i*320,p,sizeof(p))==AUDIO_OK);
        assert(validate(p,sizeof(p),&frame) && frame==i%1024u);
        assert(!validate(p,320,&frame));
        p[639]^=1;assert(!validate(p,sizeof(p),&frame));p[639]^=1;
        assert(ramp_observe(i%1024u)==0);
    }
    assert(ramp_observe(1023)==1 && ramp_observe(960)==1 && ramp_observe(959)==-1);
    endpoint.seen=0;endpoint.ramp_valid=0;
    assert(ramp_observe(1022)==0 && ramp_observe(0)==0 && ramp_observe(1023)==0);
    assert(ramp_observe(1023)==1 && ramp_observe(512)==-1);
    assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(1),p,sizeof(p))==AUDIO_OK);
    assert(!validate(p,sizeof(p),&frame));
}
static void invalid_configuration(void)
{
    memset(&endpoint,0,sizeof(endpoint));audio_pcm_format f=audio_pcm_16k(20000);
    f.sdu_bytes=320;
    assert(audio_pcm_endpoint_init_format(&core,1,&f)==AUDIO_E_UNSUPPORTED && !endpoint.context);
    assert(audio_pcm_endpoint_init_format(&core,1,NULL)==AUDIO_E_ARGUMENT && !endpoint.context);
}
static void rearm_preserves_format(void)
{
    init(1);
    assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);inject(0,0,0);
    assert(audio_backend_fault(&core,AUDIO_E_DATA)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(audio_pcm_endpoint_rearm(1)==AUDIO_OK && endpoint.phase==PARKED);
    assert(endpoint.format.interval_us==20000 && endpoint.format.sdu_bytes==640);
    assert(retired_reports.used==1 && retired_reports.slots[0].endpoint.format.sdu_bytes==640);
    attached_parent=2;assert(audio_pcm_endpoint_resume(2)==AUDIO_OK);
    for(unsigned i=0;i<4;i++)assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
    align_source();assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
    inject(0,0,0);assert(endpoint.received==1 && !endpoint.bad && !endpoint.duplicates);
}
int main(void)
{
    source_alignment_query_bracket();
    rx_before_local_source(1);rx_before_local_source(2);
    invalid_configuration();cycle(1);cycle(2);content_and_history();rearm_preserves_format();
    init(1);held=1;
    for(unsigned i=0;i<3;i++) {
        clock_us=endpoint.origin+(uint64_t)i*20000;
        assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
    }
    assert(endpoint.submitted==2 && endpoint.rejected==1 && core.stats.tx_used==2);
    clock_us+=80000;assert(audio_pcm_endpoint_poll()==0);
    assert(endpoint.skipped==3 && endpoint.rejected==2);
    assert(audio_pcm_endpoint_poll()==0 && endpoint.rejected==2); /* No catch-up burst. */
    puts("640B/20ms endpoint lifecycle, content/wrap and backpressure PASS; Host only");return 0;
}
