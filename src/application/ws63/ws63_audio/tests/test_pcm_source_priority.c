/* Actual endpoint/public core; backend/timer/clock/retirement are fixtures. */
#define WS63_AUDIO_PCM_SOURCE_PRIORITY 1
#define main legacy_endpoint_models
#include "test_pcm_endpoint.c"
#undef main

/* TX checks one tick before D. Model the remaining Host work and a delayed
 * continuation at the end of the current slot. Only the full poll consumes. */
static void handoff_playout_edge(unsigned late)
{
    init_for_parent(2,7);inject(0,329,0);
    uint64_t due=core.next_playout;
    unsigned expired=late>=core.format.interval_us;
    if(expired)inject(1,330,0); /* D is stale but D+period still owns a copy. */
    unsigned ran=0;
    clock_us=due-1;
    assert(audio_pcm_endpoint_poll_priority(7,&ran,NULL)==0 && ran);
    assert(audio_backend_poll_tx(&core,endpoint.tx.generation)==AUDIO_OK);
    assert(transmissions==1 && endpoint.sent==1 && !core.stats.tx_used && core.stats.credits==2);
    assert(endpoint.received==1+expired && !endpoint.consumed && core.stats.rx_used==1+expired);
    assert(core.next_sequence==329 && !core.pending && audio_rx_sync_at(&core,clock_us)==core.sync);
    assert(audio_pcm_endpoint_handoff_ready(7)==1);

    clock_us=due+late;
    uint64_t armed=deadline_due;
    audio_context before=core;
    int yield=audio_pcm_endpoint_handoff_ready(7);
    assert(!memcmp(&core,&before,sizeof(core)) && deadline_due==armed && !locked);
    assert(yield==0 || yield==1);
    if(yield)clock_us=due+(1+expired)*core.format.interval_us;
    assert(audio_poll(&core)==AUDIO_OK);
    fprintf(stderr,"handoff late_us=%u yield=%d consumed=%u skipped=%llu expired_after=%llu\n",
        late,yield,endpoint.consumed,(unsigned long long)core.stats.consumer_skipped,
        (unsigned long long)core.stats.rx_expire_after);
    assert(endpoint.consumed==1 && !endpoint.zero && !endpoint.bad && !core.stats.rx_used);
    assert(core.stats.consumer_skipped==expired && core.stats.rx_expire_after==expired);
    assert(!core.stats.rx_expire_before && !core.stats.latency_over_deadline);
    assert(!yield && transmissions==1 && endpoint.sent==1 && core.stats.credits==2);
    assert(core.next_sequence==330+expired && audio_pcm_endpoint_handoff_ready(7)==1);
}

static void handoff_playout_guards(void)
{
    init_for_parent(2,7);
    assert(!core.have_playout && audio_pcm_endpoint_handoff_ready(7)==1);
    inject(0,329,0);
    clock_us=0;assert(!audio_pcm_endpoint_handoff_ready(7));
    clock_us=endpoint.last_poll-1;assert(!audio_pcm_endpoint_handoff_ready(7));
    clock_us=endpoint.origin;
    unsigned ran=0;
    generation_delay=250;
    assert(audio_pcm_endpoint_poll_priority(7,&ran,NULL)==0 && ran);
    generation_delay=0;
    assert(audio_backend_poll_tx(&core,endpoint.tx.generation)==AUDIO_OK);
    assert(endpoint.source_run.last_us==clock_us && endpoint.last_poll+250==clock_us);
    --clock_us;assert(!audio_pcm_endpoint_handoff_ready(7)); /* after source poll, before generation ended */
    clock_us=core.next_playout-1;
    endpoint.callback_depth=1;assert(audio_pcm_endpoint_handoff_ready(7)==AUDIO_E_CONTEXT);endpoint.callback_depth=0;
    endpoint.tx.generation++;
    assert(audio_pcm_endpoint_handoff_ready(7)==AUDIO_E_STALE);
    endpoint.tx.generation--;
    assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && !audio_pcm_endpoint_handoff_ready(7));
    assert(core.stats.rx_used==1 && !endpoint.consumed);
    init_for_parent(2,7);
    assert(audio_backend_fault(&core,AUDIO_E_DATA)==AUDIO_OK);
    assert(!audio_pcm_endpoint_handoff_ready(7) && audio_backend_failure(&core)==AUDIO_E_DATA);
}

int main(void)
{
    assert(legacy_endpoint_models()==0);
    handoff_playout_edge(0);
    handoff_playout_edge(TEST_PCM_INTERVAL_US-1);
    handoff_playout_edge(TEST_PCM_INTERVAL_US);
    handoff_playout_guards();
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
