/* Real public core + application callback. The complementary query_media
 * fixture runs the SSAP, channel and session backend that issue cancellation. */
#define WS63_AUDIO_QUERY_MEDIA 1
static void check_retired_tx(const char *line);
#define TEST_PCM_PRINT_HOOK(line) check_retired_tx(line)
#define main retained_endpoint_models
#include "test_pcm_endpoint.c"
#undef main

static unsigned final_reports;
static void check_retired_tx(const char *line)
{
    if(!strstr(line,"[AUDIOPCM] FAULT_TX_FINAL "))return;
    assert(endpoint.phase==PARKED && !irq && !endpoint.callback_depth && !deadline_active);
    assert(fault_source_parent_ready==AUDIO_OK && fault_source_lines==1);
    assert(core.state==AUDIO_DISCONNECTED && core.stats.credits==2 && !core.stats.tx_used);
    assert(retired_reports.slots[0].stats.tx_used==1 && !retired_reports.slots[0].stats.tx_cancelled);
    assert(strstr(line,"version=1 parent=1 session=1 generation=1 slot=0 captured_us="));
    assert(strstr(line,"initial_used=1 submitted=1 dispatch=1 invalid=0 completed=0 unconfirmed=0 expired=0 cancelled=1 failed=0 irq=0"));
    ++final_reports;
}

static void cancel_wait(unsigned node,audio_result cancel_error)
{
    memset(&endpoint,0,sizeof(endpoint));
    clock_us=TEST_PCM_INITIAL_CLOCK_US;
    transmissions=hold_control=deadline_active=0;
    cancel_result=AUDIO_OK;
    audio_backend b={.capabilities=(AUDIO_BACKEND_REQUIRED^AUDIO_BACKEND_SECURITY)|AUDIO_BACKEND_PLAINTEXT_EXPERIMENT,
        .tx_credits=2,.lock=lock,.unlock=unlock,.now_us=clock_now,.in_isr=isr,.request=request,.transmit=transmit};
    assert(audio_core_init(&core,&b,audio_pcm_endpoint_callbacks())==AUDIO_OK);
    assert(audio_pcm_endpoint_init(&core,node)==AUDIO_OK);
    assert(audio_pcm_endpoint_attach(1)==AUDIO_OK);
    for(unsigned i=0;i<3;i++) {
        assert(!audio_pcm_endpoint_poll() && audio_poll(&core)==AUDIO_OK);
    }
    hold_control=1;
    assert(!audio_pcm_endpoint_poll() && audio_poll(&core)==AUDIO_OK);
    assert(endpoint.phase==START && endpoint.pending && core.pending && core.operation==AUDIO_START);
    deadline_active=1;cancel_result=cancel_error;
    assert(audio_backend_complete(&core,core.generation,core.token,AUDIO_E_CANCELLED)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK);
    assert(!transmissions && !endpoint.source_attempts && !endpoint.trace_start);
    if(node==1 || cancel_error!=AUDIO_OK) {
        assert(endpoint.fault==(node==1?AUDIO_E_CANCELLED:cancel_error));return;
    }
    assert(!endpoint.pending && !endpoint.fault && !deadline_active && endpoint.phase==WAIT_RELEASE);
    assert(!audio_pcm_endpoint_poll() && !core.pending && audio_get_state(&core)==AUDIO_READY);
    hold_control=0;
    assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(endpoint.phase==DONE && !endpoint.fault && audio_get_state(&core)==AUDIO_DISCONNECTED);
    assert(!transmissions && core.stats.credits==2 && !core.stats.tx_used && !core.stats.rx_used);
}

static void fault_source_gate(void)
{
    /* An off-owner failure must not stamp the active stream. */
    init(2);irq=1;endpoint_fault_set(AUDIO_E_CONTEXT,__LINE__);irq=0;
    assert(!endpoint.source_run.stop_kind && !endpoint.first_failure.result);
    init(2);task_id=42;endpoint_fault_set(AUDIO_E_CONTEXT,__LINE__);task_id=15;
    assert(!endpoint.source_run.stop_kind && !endpoint.first_failure.result);
    init(2);++endpoint.source_run.generation;
    endpoint_fault_set(AUDIO_E_STALE,__LINE__);
    assert(!endpoint.source_run.stop_kind);

    /* Source already ended locally. A later timeout must not retime it. */
    init(2);clock_us+=SOURCE_DURATION_US;
    assert(!audio_pcm_endpoint_poll() && endpoint.source_run.stop_kind==1);
    const uint64_t end=endpoint.source_run.stop_observed_us;
    clock_us+=10000;
    endpoint_fault_set(AUDIO_E_TIMEOUT,__LINE__);
    assert(endpoint.source_run.stop_kind==1 && endpoint.source_run.stop_observed_us==end);

    /* Fault before the first frame is real, without inventing a sample. */
    init(2);endpoint_fault_set(AUDIO_E_TIMEOUT,__LINE__);
    const uint64_t closed=clock_us;
    clock_us+=10000;endpoint_fault_set(AUDIO_E_STATE,__LINE__);
    assert(!endpoint.source_run.generated && !endpoint.source_run.first_us && !endpoint.source_run.last_us &&
           endpoint.source_run.stop_kind==4 && endpoint.source_run.stop_observed_us==closed);
    assert(!endpoint.report_captured && !report_count && !transmissions && !final_reports);
}

int main(void)
{
    cancel_wait(2,AUDIO_OK);
    cancel_wait(2,AUDIO_E_RESOURCE);
    cancel_wait(1,AUDIO_OK);
    assert(!final_reports);
    fault_source_gate();
    fault_rearm_endpoint(2);
    assert(final_reports==1);
    return 0;
}
