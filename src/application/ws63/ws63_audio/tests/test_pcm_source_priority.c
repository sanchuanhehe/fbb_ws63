/* Actual endpoint/public core; backend/timer/clock/retirement are fixtures. */
#define WS63_AUDIO_PCM_SOURCE_PRIORITY 1
#define main legacy_endpoint_models
#include "test_pcm_endpoint.c"
#undef main
int main(void)
{
    assert(legacy_endpoint_models()==0);
    unsigned ran=99;init_for_parent(1,7);uint64_t origin=endpoint.origin;
    assert(audio_pcm_endpoint_handoff_ready(7)==1);
    assert(audio_pcm_endpoint_handoff_ready(8)==AUDIO_E_STALE);
    endpoint.stop_requested=1;assert(!audio_pcm_endpoint_handoff_ready(7));endpoint.stop_requested=0;
    endpoint.busy=1;assert(audio_pcm_endpoint_handoff_ready(7)==AUDIO_E_CONTEXT);endpoint.busy=0;
    irq=1;assert(audio_pcm_endpoint_handoff_ready(7)==AUDIO_E_CONTEXT);irq=0;
    clock_us=origin-1;
    assert(audio_pcm_endpoint_poll_priority(7,&ran,NULL)==0 && !ran && !endpoint.submitted);
    clock_us=origin;
    assert(audio_pcm_endpoint_poll_priority(7,&ran,NULL)==0 && ran && endpoint.submitted==1 && !transmissions);
    assert(core.tx[0].generated_us==origin && core.tx[0].deadline_us==origin+100000);
    assert(audio_pcm_endpoint_poll_priority(7,&ran,NULL)==0 && !ran && endpoint.submitted==1);
    assert(audio_poll(&core)==AUDIO_OK && transmissions==1);
    unsigned before=endpoint.priority.checks;ran=99;
    irq=1;assert(audio_pcm_endpoint_poll_priority(7,&ran,NULL)==AUDIO_E_CONTEXT && ran==99);irq=0;
    task_id=99;assert(audio_pcm_endpoint_poll_priority(7,&ran,NULL)==AUDIO_E_CONTEXT && ran==99);task_id=15;
    endpoint.callback_depth=1;assert(audio_pcm_endpoint_poll_priority(7,&ran,NULL)==AUDIO_E_CONTEXT && ran==99);endpoint.callback_depth=0;
    endpoint.busy=1;assert(audio_pcm_endpoint_poll_priority(7,&ran,NULL)==AUDIO_E_CONTEXT && ran==99);endpoint.busy=0;
    assert(audio_pcm_endpoint_poll_priority(8,&ran,NULL)==AUDIO_E_STALE && ran==99);
    assert(audio_pcm_endpoint_poll_priority(0,&ran,NULL)==AUDIO_E_ARGUMENT && ran==99);
    assert(audio_pcm_endpoint_poll_priority(7,NULL,NULL)==AUDIO_E_ARGUMENT && endpoint.priority.checks==before);
    clock_us=origin+10000;collect_stops=1;
    assert(audio_pcm_endpoint_poll_priority(7,&ran,NULL)==0 && ran && endpoint.phase==WAIT_STOP && endpoint.submitted==1);
    assert(audio_pcm_endpoint_poll_priority(7,&ran,NULL)==0 && !ran && endpoint.submitted==1);
    init(1);endpoint.source_alignment_pending=1;
    assert(audio_pcm_endpoint_poll_priority(1,&ran,NULL)==0 && !ran && !endpoint.submitted);
    init(1);assert(audio_pcm_endpoint_request_stop(clock_us)==AUDIO_OK);
    assert(audio_pcm_endpoint_poll_priority(1,&ran,NULL)==0 && !ran && !endpoint.submitted);
    assert(audio_pcm_endpoint_poll()==0 && audio_get_state(&core)==AUDIO_STOPPING);
    init(1);clock_us=endpoint.origin+SOURCE_DURATION_US;
    assert(audio_pcm_endpoint_poll_priority(1,&ran,NULL)==0 && !ran && !endpoint.submitted);
    assert(audio_pcm_endpoint_poll()==0 && audio_get_state(&core)==AUDIO_STOPPING);
    init(1);generation_delay=15000;
    assert(audio_pcm_endpoint_poll_priority(1,&ran,NULL)==0 && ran && endpoint.source_attempts==1 && endpoint.next==1);
    generation_delay=0;assert(core.tx[0].deadline_us==endpoint.origin+100000); /* unchanged absolute axis */
    init(1);clock_us=0;
    assert(audio_pcm_endpoint_poll_priority(1,&ran,NULL)==AUDIO_E_DATA && !ran && !endpoint.submitted && endpoint.priority.query_errors==1);
    init(1);endpoint.origin=UINT64_MAX-100;endpoint.next=1;clock_us=UINT64_MAX-50;
    assert(audio_pcm_endpoint_poll_priority(1,&ran,NULL)==AUDIO_E_DATA && !ran && !endpoint.submitted);
    init(1);core.generation++;
    assert(audio_pcm_endpoint_poll_priority(1,&ran,NULL)==AUDIO_E_DATA && !ran && !endpoint.submitted);
    init(1);collect_error=AUDIO_E_STALE;
    assert(audio_pcm_endpoint_poll_priority(1,&ran,NULL)==AUDIO_E_STALE && ran && endpoint.priority.poll_errors==1 && !endpoint.submitted);
    puts("Actual endpoint/core due-priority guards PASS; control traversal/native clock/transport are fixtures, no RF");
    return 0;
}
