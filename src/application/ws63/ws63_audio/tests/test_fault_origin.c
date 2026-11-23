/* Real public core/fixture backend; no native,RF or scheduler timing proof. */
#define main legacy_core_models_not_run
#include "test_audio.c"
#undef main
static void watchdog_boundary(unsigned tx_only)
{
    fixture f;init(&f,2);start(&f,10000);audio_core_fault_observation out={.seen=99},saved=out;
    assert(audio_backend_fault_snapshot(&f.core,&out)==AUDIO_E_BUSY && !memcmp(&out,&saved,sizeof(out)));
    f.time+=100;uint8_t pcm[320]={0};assert(receive_frame(&f,65535,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.received==1);uint64_t last=f.core.last_rx_us;
    unsigned requests=f.request_calls;
    f.time=last+999999;
    assert((tx_only?audio_backend_poll_tx(&f.core,f.core.generation):audio_poll(&f.core))==AUDIO_OK);
    assert(audio_backend_fault_snapshot(&f.core,&out)==AUDIO_E_BUSY);
    f.time=last+1000000;
    assert((tx_only?audio_backend_poll_tx(&f.core,f.core.generation):audio_poll(&f.core))==AUDIO_OK);
    assert(audio_backend_fault_snapshot(&f.core,&out)==AUDIO_OK && out.seen &&
        out.origin==AUDIO_FAULT_RX_WATCHDOG && out.result==AUDIO_E_TIMEOUT && out.clock_valid &&
        out.observed_us==f.time && out.last_rx_us==last && out.state==AUDIO_STREAMING &&
        out.generation==1 && out.highest_sequence==65535 && out.have_highest &&
        out.rx_accepted==1 && out.rx_delivered==1 && !out.pending && !out.deadline_expired);
    assert(out.operation==AUDIO_START && f.request_calls==requests &&
        f.last_control.type==AUDIO_EVENT_FAULT && f.last_control.operation==AUDIO_STOP &&
        f.last_control.result==AUDIO_E_TIMEOUT && f.last_control.state==AUDIO_FAULTED);
    saved=out;assert(audio_backend_fault(&f.core,AUDIO_E_CANCELLED)==AUDIO_OK);
    assert(audio_backend_fault_snapshot(&f.core,&out)==AUDIO_OK && !memcmp(&saved,&out,sizeof(out)));
    audio_core_fault_observation raw=f.core.first_core_fault;
    assert(audio_backend_fault_snapshot(&f.core,&f.core.first_core_fault)==AUDIO_E_ARGUMENT &&
        !memcmp(&raw,&f.core.first_core_fault,sizeof(raw)));
}
static void backend_and_rearm(void)
{
    fixture f;init(&f,2);start(&f,10000);audio_core_fault_observation out={.seen=77},saved=out;
    f.irq=1;assert(audio_backend_fault(&f.core,AUDIO_E_SECURITY)==AUDIO_OK);
    assert(audio_backend_fault_snapshot(&f.core,&out)==AUDIO_E_CONTEXT && !memcmp(&out,&saved,sizeof(out)));
    f.irq=0;assert(audio_backend_fault_snapshot(&f.core,&out)==AUDIO_OK && out.origin==AUDIO_FAULT_BACKEND_NOTICE &&
        out.result==AUDIO_E_SECURITY && !out.clock_valid && !out.observed_us && !out.deadline_expired);
    saved=out;assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_FAULTED);
    assert(audio_backend_rearm(&f.core)==AUDIO_OK);
    assert(audio_backend_fault_snapshot(&f.core,&out)==AUDIO_OK && !memcmp(&saved,&out,sizeof(out)));
    start(&f,10000);assert(f.core.generation==2);
    assert(audio_backend_fault_snapshot(&f.core,&out)==AUDIO_E_BUSY && !memcmp(&saved,&out,sizeof(out)));
    assert(audio_backend_fault(&f.core,AUDIO_E_DATA)==AUDIO_OK);
    assert(audio_backend_fault_snapshot(&f.core,&out)==AUDIO_OK && out.generation==2 && out.result==AUDIO_E_DATA);
}
static void control_timeouts(void)
{
    for(unsigned local=0;local<2;local++) {
        fixture f;init(&f,2);f.hold_control=local;f.control_result=AUDIO_E_TIMEOUT;
        assert(audio_request(&f.core,AUDIO_DISCOVER,NULL)==AUDIO_OK);
        uint64_t deadline=f.core.operation_deadline;
        assert(audio_poll(&f.core)==AUDIO_OK);
        if(local){f.time=deadline;assert(audio_poll(&f.core)==AUDIO_OK);}
        audio_core_fault_observation out;
        assert(audio_backend_fault_snapshot(&f.core,&out)==AUDIO_OK && out.origin==AUDIO_FAULT_CONTROL_TIMEOUT &&
            out.result==AUDIO_E_TIMEOUT && out.clock_valid && out.pending && out.dispatched &&
            out.deadline_expired==local && out.operation_deadline_us==deadline && out.observed_us==f.time &&
            out.completed==!local && !f.core.pending && f.core.state==AUDIO_FAULTED);
    }
}
int main(void)
{
    watchdog_boundary(0);watchdog_boundary(1);backend_and_rearm();control_timeouts();
    assert(audio_backend_fault_snapshot(NULL,NULL)==AUDIO_E_ARGUMENT);
    puts("Core fault actual predicate/time: watchdog boundary,backend notice without fabricated clock,control timeout vs deadline,read-only/ISR/alias,rearm and generation isolation; native/clock are fixtures.");
}
