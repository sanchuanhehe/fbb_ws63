/* Public core + actual endpoint exercise. Fake backend/time/peer, not RF. */
#define WS63_AUDIO_PCM_RESTART 1
#define WS63_AUDIO_PCM_STOP_CANCEL 1
#define main retained_endpoint_models
#include "test_pcm_endpoint.c"
#undef main
static void cycle_policy(unsigned node,unsigned index)
{
    assert(endpoint.phase==STREAM && endpoint.tx.generation==index+1u);
    for(unsigned i=0;i<100;i++) {
        clock_us=endpoint.origin+(uint64_t)i*10000u;
        assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
        inject(i,index*1000u+i,0);
    }
    clock_us=endpoint.origin+1000000u;
    if(node==1) {
        /* Only the real endpoint source-complete branch selects CANCEL. */
        assert(audio_pcm_endpoint_poll()==0);
        audio_stop_status s;assert(audio_get_stop_status(&core,&s)==AUDIO_OK);
        assert(s.policy==AUDIO_STOP_CANCEL && s.eligible>0 && !s.native_quiet);
    } else {
        assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
        assert(audio_pcm_endpoint_poll()==0);
    }
    assert(poll_stop_tail()==AUDIO_OK && completed_cycles==index+1u && !endpoint.fault);
    const audio_stop_status *s=&cycles[index].stop_status;
    assert(s->eligible>0 && s->native_quiet && s->phase==AUDIO_STOP_TAIL_DONE && s->channel_associated);
    if(node==1)assert(s->policy==AUDIO_STOP_CANCEL && s->tail_result==AUDIO_E_CANCELLED &&
        s->cancel_after==s->eligible && !s->consumed && !s->expired);
    else assert(s->policy==AUDIO_STOP_DRAIN && s->tail_result==AUDIO_OK &&
        s->consumed==s->eligible && !s->cancel_after && !s->expired);
    assert(cycles[index].core.rx_delivered==cycles[index].core.consumed+cycles[index].core.rx_cancel_after);
    assert(core.stats.credits==2 && !core.stats.tx_used && !core.stats.rx_used && !deadline_active);
    assert(!stream_prints && !endpoint.bad && !endpoint.duplicates);
    if(!index) {
        assert(endpoint.phase==START);++clock_us;
        assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK && endpoint.phase==STREAM);
        align_source();
    }
}
int main(void)
{
    for(unsigned node=1;node<=2;node++) {
        memset(cycles,0,sizeof(cycles));completed_cycles=0;init(node);
        assert(restart_declarations==1); /* real BOOT advertisement stays unique */
        cycle_policy(node,0);cycle_policy(node,1);
        if(node==1)assert(audio_pcm_endpoint_poll()==0);
        else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
        assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==1 && !endpoint.fault);
        assert(core.generation==4 && !core.stats.rx_used && !core.stats.tx_used && core.stats.credits==2);
    }
    puts("actual local CANCEL/peer DRAIN STOP-START-RELEASE model; native/peer/time modeled, no RF pass");return 0;
}
