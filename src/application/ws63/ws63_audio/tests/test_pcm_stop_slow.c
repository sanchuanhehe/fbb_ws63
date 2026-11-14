/* Real core/endpoint callbacks and per-slot dispositions; fake backend/clock.
 * Explicit controlled consumer delay is not RF or normal on-time success. */
#define WS63_AUDIO_PCM_RESTART 1
#define WS63_AUDIO_PCM_STOP_SLOW_US 120000
#define main retained_endpoint_models
#include "test_pcm_endpoint.c"
#undef main
static void run_stream(unsigned node,unsigned index)
{
    for(unsigned i=0;i<100;i++) {
        clock_us=endpoint.origin+(uint64_t)i*10000u;
        assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);inject(i,index*1000u+i,0);
    }
    clock_us=endpoint.origin+1000000u;
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && audio_pcm_endpoint_poll()==0);
    assert(poll_stop_tail()==AUDIO_OK && completed_cycles==index+1u && core.state==AUDIO_READY && !endpoint.fault);
    const pcm_stop_trial *q=&cycles[index].stop_trial;const audio_stop_status *s=&cycles[index].stop_status;
    assert(q->capture_result==AUDIO_OK && !q->trace.fault && q->trace.records==s->eligible && s->eligible>1 &&
        q->trace.consumed==s->consumed && q->trace.cancelled==s->cancel_after && q->trace.expired==s->expired);
    if(node==WS63_AUDIO_PCM_STOP_SLOW_NODE) {
        assert(q->injected && q->return_us-q->entry_us==WS63_AUDIO_PCM_STOP_SLOW_US &&
            q->entry_us<s->drain_deadline_us && q->return_us>=s->drain_deadline_us);
        assert(s->tail_result==AUDIO_E_TIMEOUT && s->consumed==1 && s->cancel_after==s->eligible-1u && !s->expired);
        assert(cycles[index].stop_failure.core.seen==s->eligible &&
            cycles[index].stop_failure.core.overflow==s->eligible-1u); /* retain original overflow */
    } else assert(!q->injected && s->tail_result==AUDIO_OK && s->consumed==s->eligible && !s->cancel_after);
    assert(!core.stats.rx_used && !core.stats.tx_used && core.stats.credits==2 && !stream_prints);
    if(!index) {
        ++clock_us;assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK && endpoint.phase==STREAM);
        align_source();
    }
}
int main(void)
{
    for(unsigned node=1;node<=2;node++) {
        memset(cycles,0,sizeof(cycles));completed_cycles=0;init(node);assert(restart_declarations==1);
        run_stream(node,0);run_stream(node,1);
        if(node==1)assert(audio_pcm_endpoint_poll()==0);else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
        assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==1 && !endpoint.fault);
        assert(audio_pcm_endpoint_reports_flush()==AUDIO_OK && !endpoint.bad && !endpoint.duplicates && !endpoint.irq);
    }
    puts("controlled slow sink deadline/complete slot outcomes/reuse MODEL, not normal drain or RF PASS");return 0;
}
