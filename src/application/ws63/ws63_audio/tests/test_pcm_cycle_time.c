/* Actual core/endpoint callbacks and STOP snapshots; native/control/time are
 * fixtures. No normal coordinator, RF, encryption or hardware timing claim. */
#define WS63_AUDIO_PCM_RESTART 1
#define main legacy_pcm_endpoint_main
#include "test_pcm_endpoint.c"
#undef main
#include "receive_budget_fixture.h"

static void frame(unsigned index,uint16_t sequence,uint64_t completion,int late)
{
    uint8_t pcm[320];
    assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(3-endpoint.node)+(uint64_t)index*160u,pcm,sizeof(pcm))==AUDIO_OK);
    audio_rx_info info=frame_info(sequence,completion,completion+8000u);
    clock_us=completion+(late?12000u:10000u);
    if(late) {
        info.delivery.version=AUDIO_RX_LATE_COMPLETE_VERSION;info.delivery.reason=AUDIO_DELIVERY_HOST_LATE;
        info.delivery.observed_us=clock_us;info.delivery.playout.play_us=completion+60000u;
        info.delivery.playout.response_us=1000;info.delivery.playout.clock_error_us=100;
    }
    assert(audio_backend_receive(&core,endpoint.rx,pcm,&info)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK);
}
static void run_stream(unsigned cycle)
{
    uint64_t origin=endpoint.origin;
    uint8_t pcm[320]={0};
    audio_stream_handle old=endpoint.rx;
    for(unsigned f=0;f<12;f++) {
        uint64_t source_at=origin+(uint64_t)f*10000u;
        if(clock_us<source_at)clock_us=source_at;
        assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
        frame(f,(uint16_t)(65530u+f),source_at,f>=8);
    }
    assert(endpoint.source_run.generated==12);
    if(!cycle)for(unsigned f=13;f<=17;f++) {
        clock_us=origin+(uint64_t)f*10000u;assert(audio_poll(&core)==AUDIO_OK);
    }
    else { /* Deliberate Host starvation: old frames expire; never slide due. */
        clock_us=origin+170000u;assert(audio_poll(&core)==AUDIO_OK);
    }
    assert(cycles[cycle].callback_deviation.samples==12);
    if(cycle) {
        audio_rx_info rejected=frame_info(18,clock_us-10000,clock_us-2000);
        rejected.status=AUDIO_RX_LOST;
        for(unsigned reason=AUDIO_DELIVERY_UNKNOWN;reason<AUDIO_DELIVERY_REASON_COUNT;reason++) {
            if(reason==AUDIO_DELIVERY_VALID)continue;
            rejected.delivery.reason=(uint8_t)reason;
            assert(audio_backend_receive(&core,endpoint.rx,pcm,&rejected)==AUDIO_E_DATA);
        }
    }
    assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(completed_cycles==cycle+1u && !endpoint.fault);
    const pcm_cycle_core *s=&cycles[cycle].core;
    assert(s->valid && s->frozen && s->rx_accepted==12 && s->rx_delivered==12 && s->consumed==12u-cycle*4u);
    assert(s->consume_return_samples==s->consumed && !s->consume_return_invalid);
    assert(s->late_complete_accepted==4 && s->late_complete_dispatched==4 && s->late_complete_sink_returned==4u-cycle*3u);
    assert(!s->rx_cancel_before && !s->rx_cancel_after && !s->rx_expire_before && s->rx_expire_after==cycle*4u &&
        s->consumer_skipped==cycle*4u);
    assert(s->rejected[AUDIO_DELIVERY_UNKNOWN]==cycle && s->rejected[AUDIO_DELIVERY_VALID]==0 &&
        s->rejected[AUDIO_DELIVERY_HOST_LATE]==cycle && s->rejected[AUDIO_DELIVERY_INCOMPLETE]==cycle &&
        s->rejected[AUDIO_DELIVERY_CONTENT_INVALID]==cycle);
    assert(cycles[cycle].source_run.generation==cycle+1u && cycles[cycle].source_run.generated==12 &&
        cycles[cycle].source_run.first_us==origin && cycles[cycle].source_run.last_us<cycles[cycle].end);
    assert(cycles[cycle].callback_deviation.first_generation==cycle+1u &&
        cycles[cycle].callback_deviation.last_generation==cycle+1u);
    audio_rx_info info=frame_info(19,clock_us-10000,clock_us-2000);
    assert(audio_backend_receive(&core,old,pcm,&info)==AUDIO_E_STALE);
    if(!cycle) {
        pcm_source_run saved=cycles[0].source_run;
        clock_us+=1000;
        assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK && endpoint.phase==STREAM);
        assert(endpoint.source_run.generation==2 && !endpoint.source_run.generated);
        align_source();assert(!memcmp(&saved,&cycles[0].source_run,sizeof(saved)));
    }
}
int main(void)
{
    for(unsigned node=1;node<=2;node++) {
        printf("CYCLE_TIME_HOST_MODEL node=%u begin\n",node);
        init(node);
        memset(receive_budget_samples,0,sizeof(receive_budget_samples));
        receive_budget_used=receive_budget_reported=0;
        core.backend.capabilities|=AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT|AUDIO_BACKEND_LATE_COMPLETE_EXPERIMENT;
        run_stream(0);run_stream(1);
        assert(receive_budget_used==4);
        for(unsigned c=0;c<2;c++) {
            assert(receive_budget_samples[c*2].generation==c+1 && receive_budget_samples[c*2].frame==0 &&
                receive_budget_samples[c*2+1].generation==c+1 && receive_budget_samples[c*2+1].frame==8 &&
                receive_budget_samples[c*2].consumed && receive_budget_samples[c*2+1].consumed==(c==0));
        }
        assert(endpoint.callback_deviation.samples==24 && endpoint.callback_deviation.first_generation==1 &&
            endpoint.callback_deviation.last_generation==2); /* lifetime scope unchanged */
        if(node==1)assert(audio_pcm_endpoint_poll()==0);
        else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
        assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==1);
        assert(!stream_prints && core.stats.credits==2 && !core.stats.rx_used && !core.stats.tx_used);
        pcm_cycle_core bad={.valid=1,.rx_accepted=core.stats.rx_accepted+1u};
        audio_get_stats(&core,&cycle_snapshot);cycle_core_end(&bad);
        assert(!bad.valid && !bad.rx_accepted); /* no unsigned rollback */
        printf("CYCLE_TIME_HOST_MODEL node=%u end\n",node);
    }
    puts("Per-stream source/callback/retirement observation MODEL PASS; no hardware or E2E claim");return 0;
}
