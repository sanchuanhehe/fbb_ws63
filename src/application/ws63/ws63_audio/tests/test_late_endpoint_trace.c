/* Real public core, formal endpoint validation and actual digital callback.
 * Device/time boundaries only use the established endpoint fixture. */
#define main legacy_pcm_endpoint_main
#include "test_pcm_endpoint.c"
#undef main
#include "receive_budget_fixture.h"

static void trace_reset(void)
{
    memset(receive_budget_samples,0,sizeof(receive_budget_samples));
    receive_budget_used=receive_budget_reported=receive_budget_ordinary=receive_budget_late=0;
}
static void trace_frame(uint32_t frame,uint16_t seq,uint64_t completion,int late)
{
    uint8_t pcm[320];
    assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(3-endpoint.node)+(uint64_t)frame*160u,pcm,sizeof(pcm))==AUDIO_OK);
    audio_rx_info info=frame_info(seq,completion,completion+8000);
    clock_us=completion+(late?12000u:10000u);
    if(late) {
        info.delivery.version=AUDIO_RX_LATE_COMPLETE_VERSION;
        info.delivery.reason=AUDIO_DELIVERY_HOST_LATE;
        info.delivery.observed_us=clock_us;
        info.delivery.playout.play_us=completion+60000;
        info.delivery.playout.response_us=1000;info.delivery.playout.clock_error_us=100;
    }
    assert(audio_backend_receive(&core,endpoint.rx,pcm,&info)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK);
}
int main(void)
{
    for(unsigned node=1;node<=2;node++) {
        init_for_parent(node,7);trace_reset();
        core.backend.capabilities|=AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT|AUDIO_BACKEND_LATE_COMPLETE_EXPERIMENT;
        uint64_t base=clock_us;
        for(unsigned f=0;f<12;f++)trace_frame(f,(uint16_t)(65530u+f),base+(uint64_t)f*10000u,f>=8);
        assert(receive_budget_used==4 && receive_budget_ordinary==2 && receive_budget_late==2);
        assert(receive_budget_samples[0].frame==0 && receive_budget_samples[1].frame==1 &&
            receive_budget_samples[2].frame==8 && receive_budget_samples[3].frame==9);
        assert(core.stats.late_complete_dispatched==4);
        clock_us=base+180000;assert(audio_poll(&core)==AUDIO_OK);
        /* Starvation expires captured late frames; cannot label them consumed. */
        assert(!receive_budget_samples[2].consumed && !receive_budget_samples[3].consumed &&
            core.stats.late_complete_expire_after>0);
        assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
        assert(!core.stats.rx_used && core.stats.credits==2);

        init_for_parent(node,7);trace_reset();
        core.backend.capabilities|=AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT|AUDIO_BACKEND_LATE_COMPLETE_EXPERIMENT;
        base=clock_us;
        for(unsigned f=0;f<12;f++) {
            trace_frame(f,(uint16_t)(65530u+f),base+(uint64_t)f*10000u,f>=8);
            if(f>=5)assert(audio_poll(&core)==AUDIO_OK);
        }
        for(unsigned f=13;f<=17;f++){clock_us=base+(uint64_t)f*10000u;assert(audio_poll(&core)==AUDIO_OK);}
        assert(core.stats.late_complete_sink_returned==4);
        for(unsigned i=2;i<4;i++) {
            assert(receive_budget_samples[i].consumed && receive_budget_samples[i].parent==7 &&
                receive_budget_samples[i].generation==endpoint.rx.generation &&
                receive_budget_samples[i].due_us==receive_budget_samples[i].delivery.playout.play_us &&
                receive_budget_samples[i].consume_enter_us>=receive_budget_samples[i].due_us);
        }
        /* Same bytes/seq/frame under another parent cannot consume a sample. */
        receive_budget_samples[2].consumed=0;++receive_budget_samples[2].parent;
        uint8_t pcm[320];assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(3-node)+8u*160u,pcm,sizeof(pcm))==AUDIO_OK);
        consumed(NULL,pcm,sizeof(pcm),2,receive_budget_samples[2].due_us,0);
        assert(!receive_budget_samples[2].consumed);
        --receive_budget_samples[2].parent;
        ++endpoint.rx.generation;consumed(NULL,pcm,sizeof(pcm),2,receive_budget_samples[2].due_us,0);
        assert(!receive_budget_samples[2].consumed);--endpoint.rx.generation;
        consumed(NULL,pcm,sizeof(pcm),3,receive_budget_samples[2].due_us,0);
        assert(!receive_budget_samples[2].consumed);
        uint8_t zero[320]={0};consumed(NULL,zero,sizeof(zero),2,receive_budget_samples[2].due_us,1);
        assert(!receive_budget_samples[2].consumed);
        consumed(NULL,pcm,sizeof(pcm),2,receive_budget_samples[2].due_us,0);
        assert(receive_budget_samples[2].consumed);
        assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    }
    puts("Bounded two ordinary/two late formal-to-sink trace MODEL PASS; no physical timing claim");return 0;
}
