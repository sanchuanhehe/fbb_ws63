/* Endpoint/core integration. Service/backend retirement is tested separately;
 * these task-local model boundaries do not constitute hardware reconfiguration. */
#define WS63_AUDIO_PCM_RECONFIGURE 1
#define main single_cycle_models_unused
#include "test_pcm_endpoint.c"
#undef main
static unsigned follow_policy,peer_configured;
audio_result audio_ws63_host_follow(int enable)
{ assert(!irq && task_id==15 && endpoint.node==2);follow_policy=(unsigned)enable;return AUDIO_OK; }
audio_result audio_ws63_host_peer_format(audio_pcm_format *out)
{
    assert(!irq && task_id==15 && endpoint.node==2 && follow_policy && core.state==AUDIO_DISCOVERED);
    if(!peer_configured)return AUDIO_E_BUSY;
    #ifdef WS63_AUDIO_PCM_PERIOD_SWITCH
    *out=audio_pcm_16k(completed_cycles==1?20000u:10000u);
#else
    *out=audio_pcm_16k(10000);
#endif
    return AUDIO_OK;
}
static void one_stream(unsigned node,unsigned cycle)
{
    assert(endpoint.phase==STREAM && core.generation==cycle*2u+1u);
    assert(audio_pcm_endpoint_request_stop(clock_us)==AUDIO_E_UNSUPPORTED); /* fixed two-cycle fixture */
    audio_stream_handle previous=endpoint.rx;
    uint32_t period=10000,expected_total=100u*(cycle+1u);
#ifdef WS63_AUDIO_PCM_PERIOD_SWITCH
    static const uint32_t periods[]={10000,20000,10000},totals[]={100,150,250};
    period=periods[cycle];expected_total=totals[cycle];
#endif
    assert(core.format.interval_us==period && endpoint.format.interval_us==period);
    for(unsigned i=0;i<1000000u/period;i++) {
        clock_us=endpoint.origin+(uint64_t)i*period;
        assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);inject(i,i,0);
    }
    clock_us=endpoint.origin+1000000;
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && completed_cycles==cycle+1);
    assert(cycles[cycle].submitted==expected_total && cycles[cycle].received==expected_total);
    assert(cycles[cycle].trace_start<cycles[cycle].origin && cycles[cycle].end>cycles[cycle].origin);
    assert(!cycles[cycle].tx_used && !cycles[cycle].rx_used && cycles[cycle].credits==2);
    assert(!deadline_active && !endpoint.bad && !endpoint.duplicates);
    assert(cycles[cycle].period_us==period && cycles[cycle].bytes==period*32u/1000u);
    uint8_t pcm[320]={0};audio_rx_info info={.sequence=300,.length=320,.status=AUDIO_RX_VALID};
    assert(audio_backend_receive(&core,previous,pcm,&info)==AUDIO_E_STALE);
}
static void replacement(unsigned node)
{
    if(node==2) {
        assert(endpoint.phase==WAIT_RELEASE && follow_policy);
        assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
        assert(endpoint.phase==FOLLOW_DISCOVER && audio_pcm_endpoint_poll()==0 && core.state==AUDIO_DISCONNECTED);
        /* The real backend owns this DISCOVER; the endpoint must not echo it. */
        assert(audio_request(&core,AUDIO_DISCOVER,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
        assert(endpoint.phase==FOLLOW_CONFIG && !endpoint.pending);
        uint64_t deadline=endpoint.reconfigure_due;
        for(unsigned i=0;i<3;i++) { clock_us+=1000;assert(audio_pcm_endpoint_poll()==0 && !endpoint.pending); }
        assert(endpoint.reconfigure_due==deadline && core.state==AUDIO_DISCOVERED);
        peer_configured=1;
    } else assert(endpoint.phase==CONFIGURE && core.state==AUDIO_READY);
    for(unsigned i=0;i<3;i++)assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
    assert(endpoint.phase==STREAM && core.generation==completed_cycles*2u+1u && !endpoint.fault &&
        follow_policy==(node==2 && completed_cycles<PCM_CYCLE_LIMIT-1u));
    assert(endpoint.parent_generation==1 && !rearm_calls);align_source();
}
int main(void)
{
    for(unsigned node=1;node<=2;node++) {
        follow_policy=peer_configured=0;init(node);
        assert(audio_pcm_endpoint_duration_ms()==PCM_CYCLE_LIMIT*1000u);
        for(unsigned cycle=0;cycle<PCM_CYCLE_LIMIT;cycle++) {
            if(cycle) { peer_configured=0;replacement(node); }
            one_stream(node,cycle);
        }
        if(node==1)assert(audio_pcm_endpoint_poll()==0);
        else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
        assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==1 && core.generation==PCM_CYCLE_LIMIT*2u+1u);
#ifndef WS63_AUDIO_PCM_COLD_CONTROL
        assert(!endpoint.report_emitted && !reported_windows);
        assert(audio_pcm_endpoint_reports_flush()==AUDIO_OK && endpoint.report_emitted);
#endif
        assert(cycles[0].samples[0].crc!=cycles[1].samples[0].crc && !stream_prints);
        assert(reported_windows==PCM_CYCLE_LIMIT);
        for(unsigned i=0;i<PCM_CYCLE_LIMIT;i++) {
            assert(reported_periods[i]==cycles[i].period_us && reported_bytes[i]==cycles[i].bytes);
            assert(reported_generations[i]==cycles[i].generation);
        }
        assert(!core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2);
    }
    follow_policy=peer_configured=0;init(2);one_stream(2,0);
    assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(audio_request(&core,AUDIO_DISCOVER,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(endpoint.phase==FOLLOW_CONFIG);clock_us=endpoint.reconfigure_due;
    assert(audio_pcm_endpoint_poll()==AUDIO_E_TIMEOUT && !endpoint.pending && !deadline_active);
    assert(core.state==AUDIO_DISCOVERED && !core.stats.tx_used && !core.stats.rx_used);
    puts("Bounded normal public configuration cycles, passive wait and timeout: HOST MODEL ONLY");return 0;
}
