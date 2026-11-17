/* Real public engine/endpoint; radio/control are Host models, not RF evidence. */
#define WS63_AUDIO_PCM_RESTART 1
#define main single_cycle_models_unused
#include "test_pcm_endpoint.c"
#undef main
static void reset_restart(unsigned node)
{
    memset(cycles,0,sizeof(cycles));completed_cycles=0;init(node);
}
static void one_cycle(unsigned node,unsigned c)
{
    audio_stream_handle old=endpoint.rx;
    assert(endpoint.phase==STREAM && endpoint.tx.generation==c+1);
    for(unsigned i=0;i<100;i++) {
        clock_us=endpoint.origin+(uint64_t)i*10000;
        assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);inject(i,(c*1000)+i,0);
    }
    clock_us=endpoint.origin+1000000;
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else {
        assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
        assert(audio_pcm_endpoint_poll()==0 && deadline_active); /* sink drain wake, source is closed */
    }
    assert(poll_stop_tail()==AUDIO_OK && completed_cycles==c+1 && !endpoint.fault);
    assert(cycles[c].generation==c+1 && cycles[c].submitted==100*(c+1) && cycles[c].received==100*(c+1));
    assert(cycles[c].consumed==100*(c+1) && !cycles[c].cancel_after);
    assert(!cycles[c].tx_used && !cycles[c].rx_used && cycles[c].credits==2 && cycles[c].sample_count==4);
    assert(!deadline_active && !stream_prints && !endpoint.bad && !endpoint.duplicates);
    uint8_t pcm[320]={0};audio_rx_info info={.sequence=999,.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    assert(audio_backend_receive(&core,old,pcm,&info)==AUDIO_E_STALE);
    if(c==0) {
        uint64_t previous_trace_start=endpoint.trace_start,previous_trace_end=endpoint.trace_end;
        assert(endpoint.phase==START);clock_us+=1000;
        assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);
        assert(endpoint.phase==STREAM && deadline_active && deadline_gen==2);
        assert(endpoint.trace_start==clock_us && endpoint.trace_start>previous_trace_start &&
            endpoint.trace_start>previous_trace_end && !endpoint.trace_end);
        uint64_t new_trace_start=endpoint.trace_start;
        source_query_advance=1; /* producer IRQ may advance inside query on restart */
        align_source();
        source_query_advance=0;
        assert(endpoint.trace_start==new_trace_start && endpoint.trace_start<endpoint.origin);
        assert(cycles[0].alignment.attempts==1 && cycles[0].alignment.generation==1 &&
            endpoint.alignment.attempts==1 && endpoint.alignment.generation==2 &&
            endpoint.alignment.producer_us>endpoint.alignment.before_us && !endpoint.first_failure.result);
    }
}
static void pending_start_ingress(unsigned node)
{
    reset_restart(node);
    assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && poll_stop_tail()==AUDIO_OK && completed_cycles==1);
    clock_us+=1000;hold_control=1;
    assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK && core.pending && core.operation==AUDIO_START);
    uint8_t pcm[320];uint32_t base=node==1?0x8006u:0x1005u;
    assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,base,pcm,sizeof(pcm))==AUDIO_OK);
    audio_rx_info info={.sequence=0,.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    audio_stream_handle h={.generation=core.generation,.id=2};
    assert(audio_backend_receive(&core,h,pcm,&info)==AUDIO_OK);
    assert(audio_backend_complete(&core,core.generation,core.token,AUDIO_OK)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    hold_control=0;
    assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && poll_stop_tail()==AUDIO_OK && completed_cycles==2);
    const pcm_cycle_core *s=&cycles[1].core;
    assert(s->valid && s->frozen && s->rx_accepted==1 && s->rx_delivered==1 && !s->rx_cancel_after &&
        s->consumed==1 && !endpoint.bad && cycles[1].request_us<=cycles[1].trace_start);
}
int main(void)
{
    pending_start_ingress(1);pending_start_ingress(2);
    application_stop(1);application_stop(2);
    fault_rearm_endpoint(1);fault_rearm_endpoint(2);
    for(unsigned node=1;node<=2;node++) {
        reset_restart(node);one_cycle(node,0);one_cycle(node,1);
        assert(audio_pcm_endpoint_duration_ms()==cycles[1].submitted*10u); /* both100-SDU source windows */
        if(node==1)assert(audio_pcm_endpoint_poll()==0);
        else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
        assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==1 && !endpoint.fault);
        assert(core.generation==4 && !core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2);
        assert(cycles[0].samples[0].crc!=cycles[1].samples[0].crc); /* independent per-generation content */
    }
    reset_restart(1);one_cycle(1,0);
    uint8_t previous[320];assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,0x8002,previous,320)==AUDIO_OK);
    audio_rx_info info={.sequence=1000,.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    unsigned before=endpoint.received;
    assert(audio_backend_receive(&core,endpoint.rx,previous,&info)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && endpoint.bad==1 && endpoint.received==before);
    puts("two formal public STOP/START generation models PASS; no RF/recovery acceptance");return 0;
}
