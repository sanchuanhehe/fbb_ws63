/* Real core/endpoint, fake normal session service; no RF acceptance. */
#define main existing_endpoint_main
#include "test_pcm_endpoint.c"
#undef main
static uint64_t receive_due;
static unsigned channel_calls,core_calls,stop_in_channel,stop_in_core,recurse,inject_in_channel;
static audio_result next_result=AUDIO_E_BUSY,channel_result,core_result;
static uint64_t query_delay;
#ifdef WS63_AUDIO_PCM_CONTROL_DUE
static uint64_t control_cutoff;
static unsigned control_lost;
#endif
static unsigned query_clock_error,channel_clock_error;
audio_result audio_ws63_host_next_receive(uint32_t generation,uint64_t *due)
{
    assert(generation==core.generation && task_id==15 && !irq);
    if(next_result==AUDIO_OK)*due=receive_due;
    clock_us=query_clock_error?0:clock_us+query_delay;
    return next_result;
}
audio_result audio_service_session_channel_poll(void)
{
    ++channel_calls;assert(endpoint.busy && !endpoint.callback_depth);
    if(recurse)assert(audio_pcm_endpoint_service_due()==AUDIO_E_CONTEXT);
#ifdef WS63_AUDIO_PCM_DUE_AFTER_SOURCE
    if(recurse)assert(audio_pcm_endpoint_service_after_source()==AUDIO_E_CONTEXT);
#endif
#ifdef WS63_AUDIO_PCM_DUE_BEFORE_SOURCE
    if(recurse)assert(audio_pcm_endpoint_service_before_source()==AUDIO_E_CONTEXT);
#endif
    if(stop_in_channel)assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
#ifdef WS63_AUDIO_PCM_CONTROL_DUE
    if(recurse)assert(audio_pcm_endpoint_service_control(0)==AUDIO_E_CONTEXT);
    if(control_cutoff && clock_us>=control_cutoff)++control_lost;
    if(inject_in_channel && (!control_cutoff || clock_us<control_cutoff)) {
#else
    if(inject_in_channel) {
#endif
        uint8_t pcm[AUDIO_MAX_SDU];
        assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(2),pcm,core.format.sdu_bytes)==AUDIO_OK);
        audio_rx_info info={.sequence=0,.length=core.format.sdu_bytes,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
        assert(audio_backend_receive(&core,endpoint.rx,pcm,&info)==AUDIO_OK);
    }
    next_result=AUDIO_E_BUSY;clock_us=channel_clock_error?0:clock_us+100;
    return channel_result;
}
#ifdef WS63_AUDIO_PCM_DUE_PRIORITY
audio_result audio_service_session_channel_poll_due(uint32_t generation)
{ assert(generation==core.generation);return audio_service_session_channel_poll(); }
#endif
audio_result audio_ws63_host_poll(void)
{
    ++core_calls;assert(endpoint.busy && !endpoint.callback_depth);
    if(stop_in_core)assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
    clock_us+=50;
    return core_result?core_result:audio_poll(&core);
}
static void setup(void)
{
    next_result=AUDIO_E_BUSY;channel_calls=core_calls=stop_in_channel=stop_in_core=recurse=inject_in_channel=query_clock_error=0;
    query_delay=0;channel_clock_error=0;generation_delay=0;
#ifdef WS63_AUDIO_PCM_CONTROL_DUE
    control_cutoff=0;control_lost=0;
#endif
    channel_result=core_result=AUDIO_OK;init(1);
    next_result=AUDIO_OK;receive_due=clock_us;
}
#ifdef WS63_AUDIO_PCM_DUE_AFTER_SOURCE
static void retained_stop_sink_wake(void)
{
    /* Same real endpoint_poll -> after_source order as audio_control. Formal
     * copies still owe consumption, so STOP must retain the absolute sink
     * wake even when source/receive-due service correctly does no more work. */
    setup();next_result=AUDIO_E_BUSY;inject(0,65535,0);inject(1,0,0);
    uint64_t first=core.next_playout;uint32_t generation=core.generation;
    unsigned submitted=endpoint.submitted;
    assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_pcm_endpoint_poll()==0 && endpoint.phase==WAIT_STOP && !endpoint.pending && deadline_active && deadline_due==first);
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_OK && deadline_active && deadline_due==first);
    assert(endpoint.submitted==submitted && !channel_calls && !core_calls && !endpoint.after_cancels);
    clock_us=first;assert(audio_poll(&core)==AUDIO_OK && core.state==AUDIO_STOPPING && endpoint.consumed==1);
    assert(audio_pcm_endpoint_poll()==0 && deadline_due==first+10000);
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_OK && deadline_active && deadline_due==first+10000);
    clock_us=deadline_due;assert(audio_poll(&core)==AUDIO_OK && core.state==AUDIO_READY && endpoint.consumed==2);
    assert(core.stop_status.consumed==2 && !core.stop_status.expired && !core.stop_status.cancel_after &&
        !core.stats.zero_filled && core.stats.credits==2 && core.stop_status.generation==generation);
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_OK && !deadline_active);

    /* Application stop closes the producer too; its normal DRAIN wake is not
     * overridden by stop_requested. A failed arm is not accepted as success. */
    setup();next_result=AUDIO_E_BUSY;inject(0,10,0);first=core.next_playout;
    assert(audio_pcm_endpoint_request_stop(clock_us)==AUDIO_OK);
    assert(audio_pcm_endpoint_poll()==0 && core.state==AUDIO_STOPPING && deadline_due==first);
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_OK && deadline_active && deadline_due==first);
    deadline_at_result=AUDIO_E_RESOURCE;
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_E_RESOURCE && endpoint.fault==AUDIO_E_RESOURCE);

    /* Immediate policy and absent media clocks still cancel; this does not
     * keep arbitrary source timers alive or create a new tail axis. */
    setup();next_result=AUDIO_E_BUSY;inject(0,10,0);
    assert(audio_request_stop(&core,AUDIO_STOP_CANCEL)==AUDIO_OK);
    assert(audio_pcm_endpoint_poll()==0 && !deadline_active);
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_OK && !deadline_active);
    assert(audio_poll(&core)==AUDIO_OK && core.stop_status.cancel_after==1 && !core.stop_status.consumed);
}
#endif
int main(void)
{
#ifdef WS63_AUDIO_PCM_DUE_AFTER_SOURCE
    retained_stop_sink_wake();
#endif
    setup();unsigned submissions=endpoint.submitted;uint32_t next=endpoint.next;
    unsigned arms_before=deadline_at_calls;
    recurse=inject_in_channel=1;
    assert(audio_pcm_endpoint_service_due()==AUDIO_OK && channel_calls==1 && core_calls==1);
    assert(endpoint.received==1 && !endpoint.bad && !endpoint.busy && endpoint.due.runs==1 && endpoint.due.maximum_us==150);
    assert(endpoint.submitted==submissions && endpoint.next==next && !endpoint.due.errors);
    assert(deadline_at_calls==arms_before+(WS63_AUDIO_PCM_DUE_ENTRY?0u:1u));
    assert(deadline_due==endpoint.origin+(uint64_t)endpoint.next*endpoint.format.interval_us);
    assert(audio_pcm_endpoint_service_due()==AUDIO_OK && channel_calls==1); /* no spin on empty */
    setup();receive_due=clock_us+1;
    assert(audio_pcm_endpoint_service_due()==AUDIO_OK && !channel_calls && !core_calls);
    receive_due=clock_us;irq=1;assert(audio_pcm_endpoint_service_due()==AUDIO_E_CONTEXT);irq=0;
    task_id=14;assert(audio_pcm_endpoint_service_due()==AUDIO_E_CONTEXT);task_id=15;
    endpoint.callback_depth=1;assert(audio_pcm_endpoint_service_due()==AUDIO_E_CONTEXT);endpoint.callback_depth=0;
    endpoint.stop_requested=1;assert(audio_pcm_endpoint_service_due()==AUDIO_OK && !channel_calls);
    setup();stop_in_channel=1;
    assert(audio_pcm_endpoint_service_due()==AUDIO_OK && !deadline_active && endpoint.phase==RELEASE);
    setup();channel_result=AUDIO_E_SECURITY;
    assert(audio_pcm_endpoint_service_due()==AUDIO_E_SECURITY && !core_calls && endpoint.fault==AUDIO_E_SECURITY && !endpoint.busy);
    setup();core_result=AUDIO_E_STALE;
    assert(audio_pcm_endpoint_service_due()==AUDIO_E_STALE && endpoint.due.errors==1 && !endpoint.busy);
    setup();channel_result=AUDIO_E_SECURITY;channel_clock_error=1;
    assert(audio_pcm_endpoint_service_due()==AUDIO_E_SECURITY && endpoint.fault==AUDIO_E_SECURITY);
    setup();channel_result=AUDIO_E_BUSY;
    assert(audio_pcm_endpoint_service_due()==AUDIO_OK && endpoint.due.busy==1 && core_calls==1);
    setup();next_result=AUDIO_E_STALE;
    assert(audio_pcm_endpoint_service_due()==AUDIO_E_STALE && !channel_calls);
#if WS63_AUDIO_PCM_DUE_ENTRY
    /* A preemptable next-delivery query may return after its target became
     * due. Do not decide using the timestamp captured before that query. */
    setup();receive_due=clock_us+25;query_delay=100;
    assert(audio_pcm_endpoint_service_due()==AUDIO_OK && channel_calls==1 && core_calls==1 && endpoint.due.maximum_us==250);
    setup();query_clock_error=1;
    assert(audio_pcm_endpoint_service_due()==AUDIO_E_DATA && !channel_calls && !core_calls);
    /* At callback entry the original trace origin may precede initial source
     * alignment. Only the regular endpoint poll may select/arm the new origin. */
    setup();endpoint.source_alignment_pending=endpoint.source_origin_wait=1;endpoint.origin=1;
    arms_before=deadline_at_calls;
    assert(audio_pcm_endpoint_service_due()==AUDIO_OK && deadline_at_calls==arms_before && !endpoint.submitted);
    assert(audio_pcm_endpoint_poll()==0 && !endpoint.source_alignment_pending && deadline_due==endpoint.origin &&
        endpoint.origin>clock_us && !endpoint.submitted && deadline_at_calls==arms_before+1u);
#endif
#ifdef WS63_AUDIO_PCM_DUE_AFTER_SOURCE
    /* Real endpoint source generation crosses the target after an empty entry
     * pass. The second service must deliver through the real public callback,
     * without generating/submitting another source frame or moving its phase. */
    setup();receive_due=clock_us+50;
    assert(audio_pcm_endpoint_service_due()==AUDIO_OK && !channel_calls);
    generation_delay=100;
    assert(audio_pcm_endpoint_poll()==0 && endpoint.submitted==1 && endpoint.next==1);
    generation_delay=0;inject_in_channel=recurse=1;submissions=endpoint.submitted;next=endpoint.next;
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_OK && endpoint.received==1 && !endpoint.bad);
    assert(endpoint.after_due.runs==1 && !endpoint.due.runs && endpoint.after_rearms==1 &&
        endpoint.submitted==submissions && endpoint.next==next && endpoint.source_attempts==1 &&
        deadline_due==endpoint.origin+endpoint.format.interval_us);
    /* A target can cross during source/flush AFTER a successful entry check.
     * Separate counters retain the two real pass locations, one source index. */
    setup();endpoint.next=1;receive_due=clock_us+50;
    assert(audio_pcm_endpoint_service_due()==AUDIO_OK && !channel_calls && endpoint.due.checks==1);
    clock_us+=100;inject_in_channel=recurse=1;arms_before=deadline_at_calls;
    submissions=endpoint.submitted;next=endpoint.next;
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_OK && endpoint.received==1 && !endpoint.bad);
    assert(endpoint.due.runs==0 && endpoint.after_due.runs==1 && endpoint.after_due.maximum_us==150 &&
        endpoint.after_maximum_us==150 && endpoint.after_rearms==1 && !endpoint.after_cancels);
    assert(endpoint.submitted==submissions && endpoint.next==next && deadline_at_calls==arms_before+1u &&
        deadline_due==endpoint.origin+(uint64_t)endpoint.next*endpoint.format.interval_us);
    arms_before=deadline_at_calls;
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_OK && channel_calls==1 && deadline_at_calls==arms_before);
    setup();endpoint.next=1;stop_in_core=1;arms_before=deadline_at_calls;
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_OK && !deadline_active &&
        endpoint.after_cancels==1 && !endpoint.after_rearms && deadline_at_calls==arms_before);
    setup();assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);arms_before=deadline_at_calls;
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_OK && !deadline_active &&
        !channel_calls && endpoint.after_cancels==1 && deadline_at_calls==arms_before);
    setup();endpoint.source_alignment_pending=1;endpoint.origin=1;endpoint.next=1;arms_before=deadline_at_calls;
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_OK && endpoint.after_alignment_waits==1 &&
        !endpoint.after_rearms && deadline_at_calls==arms_before); /* old trace origin never armed */
    setup();endpoint.next=1;channel_result=AUDIO_E_SECURITY;arms_before=deadline_at_calls;
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_E_SECURITY && endpoint.fault==AUDIO_E_SECURITY &&
        endpoint.after_due.errors==1 && !endpoint.busy && deadline_at_calls==arms_before);
    setup();channel_result=AUDIO_E_SECURITY;channel_clock_error=1;
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_E_SECURITY && endpoint.fault==AUDIO_E_SECURITY &&
        endpoint.after_due.errors==1 && !endpoint.busy);
    setup();endpoint.next=1;deadline_at_result=AUDIO_E_RESOURCE;
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_E_RESOURCE && endpoint.fault==AUDIO_E_RESOURCE &&
        endpoint.after_due.errors==1 && !endpoint.after_rearms && !endpoint.busy);
    setup();endpoint.stop_requested=1;cancel_result=AUDIO_E_RESOURCE;
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_E_RESOURCE && endpoint.fault==AUDIO_E_RESOURCE &&
        endpoint.after_due.errors==1 && !endpoint.after_cancels && deadline_active); /* not falsely stopped */
    setup();next_result=AUDIO_E_STALE;
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_E_STALE && endpoint.fault==AUDIO_E_STALE &&
        endpoint.after_due.errors==1 && !channel_calls);
    setup();endpoint.next=1;endpoint.origin=UINT64_MAX;arms_before=deadline_at_calls;
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_E_RESOURCE && endpoint.fault==AUDIO_E_RESOURCE &&
        endpoint.after_due.errors==1 && !endpoint.busy && deadline_at_calls==arms_before);
    setup();endpoint.after_calls=UINT32_MAX;
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_E_RESOURCE && endpoint.after_calls==UINT32_MAX);
    setup();irq=1;assert(audio_pcm_endpoint_service_after_source()==AUDIO_E_CONTEXT);irq=0;
    task_id=14;assert(audio_pcm_endpoint_service_after_source()==AUDIO_E_CONTEXT);task_id=15;
    endpoint.callback_depth=1;assert(audio_pcm_endpoint_service_after_source()==AUDIO_E_CONTEXT);endpoint.callback_depth=0;
    assert(!endpoint.after_calls && !channel_calls);
#endif
#ifdef WS63_AUDIO_PCM_DUE_BEFORE_SOURCE
    /* Regular Host work crosses a held target without generating a source.
     * This additional single pass delivers before the later producer work;
     * neither it nor a second empty check arms a timer or creates PCM. */
    setup();receive_due=clock_us+50;
    assert(audio_pcm_endpoint_service_due()==AUDIO_OK && !channel_calls);
    clock_us+=100;inject_in_channel=recurse=1;submissions=endpoint.submitted;next=endpoint.next;arms_before=deadline_at_calls;
    assert(audio_pcm_endpoint_service_before_source()==AUDIO_OK && endpoint.received==1 && !endpoint.bad);
    assert(endpoint.before_due.runs==1 && !endpoint.due.runs && !endpoint.after_due.runs &&
        endpoint.before_due.maximum_us==150 && endpoint.submitted==submissions && endpoint.next==next && deadline_at_calls==arms_before);
    assert(audio_pcm_endpoint_service_before_source()==AUDIO_OK && channel_calls==1 && deadline_at_calls==arms_before);
    setup();stop_in_core=1;arms_before=deadline_at_calls;
    assert(audio_pcm_endpoint_service_before_source()==AUDIO_OK && audio_get_state(&core)!=AUDIO_STREAMING && deadline_at_calls==arms_before);
    setup();channel_result=AUDIO_E_SECURITY;
    assert(audio_pcm_endpoint_service_before_source()==AUDIO_E_SECURITY && endpoint.before_due.errors==1 && !core_calls && !endpoint.busy);
    setup();endpoint.stop_requested=1;
    assert(audio_pcm_endpoint_service_before_source()==AUDIO_OK && !channel_calls && !endpoint.before_due.checks);
    setup();irq=1;assert(audio_pcm_endpoint_service_before_source()==AUDIO_E_CONTEXT);irq=0;
    task_id=14;assert(audio_pcm_endpoint_service_before_source()==AUDIO_E_CONTEXT);task_id=15;
    endpoint.callback_depth=1;assert(audio_pcm_endpoint_service_before_source()==AUDIO_E_CONTEXT);endpoint.callback_depth=0;
#endif
#ifdef WS63_AUDIO_PCM_CONTROL_DUE
    /* Entry is early; an unchanged2ms gate rejects after a modeled long
     * control prefix. The extra boundary can consume the same held frame
     * between completed operations before that prefix finishes. */
    setup();receive_due=clock_us+500;control_cutoff=receive_due+2000;inject_in_channel=1;
    assert(audio_pcm_endpoint_service_due()==AUDIO_OK && !channel_calls);
    clock_us+=2600;
    assert(audio_pcm_endpoint_service_before_source()==AUDIO_OK && control_lost==1 && !endpoint.received);
    setup();receive_due=clock_us+500;control_cutoff=receive_due+2000;inject_in_channel=recurse=1;
    assert(audio_pcm_endpoint_service_due()==AUDIO_OK && !channel_calls);
    clock_us+=600;arms_before=deadline_at_calls;submissions=endpoint.submitted;next=endpoint.next;
    assert(audio_pcm_endpoint_service_control(0)==AUDIO_OK && endpoint.received==1 && !endpoint.bad && !control_lost);
    assert(endpoint.control_due[0].checks==1 && endpoint.control_due[0].runs==1 &&
        !endpoint.control_due[1].checks && endpoint.submitted==submissions && endpoint.next==next &&
        deadline_at_calls==arms_before);
    clock_us+=2000;
    assert(audio_pcm_endpoint_service_control(1)==AUDIO_OK && channel_calls==1 && endpoint.received==1 &&
        endpoint.control_due[1].checks==1 && !endpoint.control_due[1].runs && deadline_at_calls==arms_before);
    assert(audio_pcm_endpoint_service_before_source()==AUDIO_OK && channel_calls==1);
    /* A new checkpoint cannot revive a frame whose cutoff was already met. */
    setup();control_cutoff=clock_us;inject_in_channel=1;
    assert(audio_pcm_endpoint_service_control(1)==AUDIO_OK && control_lost==1 && !endpoint.received);
    setup();receive_due=clock_us+1;
    assert(audio_pcm_endpoint_service_control(0)==AUDIO_OK && !channel_calls && endpoint.control_due[0].checks==1);
    setup();query_delay=100;receive_due=clock_us+25;inject_in_channel=1;
    assert(audio_pcm_endpoint_service_control(1)==AUDIO_OK && endpoint.received==1);
    setup();stop_in_channel=1;arms_before=deadline_at_calls;
    assert(audio_pcm_endpoint_service_control(0)==AUDIO_OK && !deadline_active && endpoint.phase==RELEASE &&
        deadline_at_calls==arms_before); /* normal core handles STOP, never rearm */
    setup();channel_result=AUDIO_E_SECURITY;
    assert(audio_pcm_endpoint_service_control(1)==AUDIO_E_SECURITY && !core_calls &&
        endpoint.control_due[1].errors==1 && endpoint.fault==AUDIO_E_SECURITY && !endpoint.busy);
    /* A queued operation/STOP can leave core STREAMING until normal control
     * applies it. BUSY at this earlier boundary must not pump core callbacks. */
    setup();channel_result=AUDIO_E_BUSY;stop_in_core=1;
    assert(audio_pcm_endpoint_service_control(0)==AUDIO_OK && channel_calls==1 && !core_calls &&
        endpoint.control_due[0].busy==1 && audio_get_state(&core)==AUDIO_STREAMING && !endpoint.fault);
    setup();next_result=AUDIO_E_STALE;
    assert(audio_pcm_endpoint_service_control(0)==AUDIO_E_STALE && !channel_calls);
    setup();endpoint.stop_requested=1;
    assert(audio_pcm_endpoint_service_control(1)==AUDIO_OK && !channel_calls && !endpoint.control_due[1].checks);
    setup();endpoint.control_due[0].checks=UINT32_MAX;
    assert(audio_pcm_endpoint_service_control(0)==AUDIO_E_RESOURCE && !channel_calls);
    setup();assert(audio_pcm_endpoint_service_control(2)==AUDIO_E_ARGUMENT && !endpoint.control_due[0].checks &&
        !endpoint.control_due[1].checks);
    irq=1;assert(audio_pcm_endpoint_service_control(0)==AUDIO_E_CONTEXT);irq=0;
    task_id=14;assert(audio_pcm_endpoint_service_control(0)==AUDIO_E_CONTEXT);task_id=15;
    endpoint.callback_depth=1;assert(audio_pcm_endpoint_service_control(0)==AUDIO_E_CONTEXT);endpoint.callback_depth=0;
#endif
    puts("bounded due service: task/STOP/fault/reentry/normal PCM callback/rearm passed; host model only");return 0;
}
