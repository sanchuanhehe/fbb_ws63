/* Real core, fake monotonic clock/backend. No RF or peer-delivery claim. */
#define main legacy_audio_test_main
#include "test_audio.c"
#undef main

static unsigned sink_calls;
static uint64_t sink_delay;
static int reverse_sink_clock;
static uint16_t sink_sequences[16];
static uint64_t sink_due[16];
static int trace_borrow_check;
static void tail_sink(void *u,const uint8_t *p,uint16_t n,uint16_t seq,uint64_t due,int missing)
{
    if(trace_borrow_check) {
        fixture *f=u;audio_stop_trace q={.token=99},before=q;
        assert(audio_backend_stop_trace(&f->core,f->core.stop_status.generation,f->core.stop_status.token,0,NULL,&q)==AUDIO_E_BUSY);
        assert(!memcmp(&q,&before,sizeof(q)));
    }
    assert(!missing && sink_calls<16);sink_sequences[sink_calls]=seq;sink_due[sink_calls++]=due;
    consumed(u,p,n,seq,due,missing);((fixture *)u)->time+=sink_delay;
    if(reverse_sink_clock)--((fixture *)u)->time;
}
static void setup(fixture *f)
{
    init(f,2);start(f,10000);f->core.callbacks.consume=tail_sink;
    sink_calls=0;sink_delay=0;reverse_sink_clock=trace_borrow_check=0;
}
static void frame(fixture *f,uint16_t seq,int dispatch)
{
    uint8_t p[320]={0x63};assert(receive_frame(f,seq,p,AUDIO_TIME_LOCAL)==AUDIO_OK);
    if(dispatch)assert(audio_poll(&f->core)==AUDIO_OK);
}
static audio_stop_status status(fixture *f)
{
    audio_stop_status s;assert(audio_get_stop_status(&f->core,&s)==AUDIO_OK);
    assert(s.version==1);return s;
}
static void normal_and_restart(void)
{
    fixture f;setup(&f);frame(&f,65535,1);uint64_t first=f.core.next_playout;
    f.time+=10000;frame(&f,0,1);f.time+=10000;frame(&f,1,0);
    audio_stream_handle old=rx_handle(&f);uint32_t token;
    uint8_t p[320]={0};unsigned backend=f.request_calls;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    audio_stop_status s=status(&f);assert(s.eligible==2 && s.phase==AUDIO_STOPPING_DRAIN);
    assert(audio_submit(&f.core,(audio_stream_handle){old.generation,1},p,320,f.time,&token)==AUDIO_E_STATE);
    audio_rx_info info={.sequence=2,.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    assert(audio_backend_receive(&f.core,old,p,&info)==AUDIO_E_STATE);
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_STOPPING && f.received==2);
    assert(status(&f).native_quiet && status(&f).cancel_before==1);
    assert(audio_request(&f.core,AUDIO_START,NULL)==AUDIO_E_BUSY);
    f.time=first;assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_STOPPING);
    f.time=first+10000;assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_READY);
    s=status(&f);assert(s.consumed==2 && s.tail_result==AUDIO_OK && s.channel_associated &&
        !s.cancel_after && !s.expired && !f.zeros && !f.core.stats.rx_used && !f.core.stats.tx_used);
    assert(sink_sequences[0]==65535 && sink_sequences[1]==0 && sink_due[0]==first && sink_due[1]==first+10000);
    assert(s.completed_us>=s.tail_done_us && s.last_consume_us<=s.tail_done_us);
    op(&f,AUDIO_START,NULL);assert(f.request_calls==backend+2 && status(&f).restarted_us);
    /* No DISCOVER, CONFIGURE, ENABLE or RELEASE between STOP and START. */
    assert(audio_backend_receive(&f.core,old,p,&info)==AUDIO_E_STALE);
    assert(audio_request_stop(&f.core,AUDIO_STOP_CANCEL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    op(&f,AUDIO_RELEASE,NULL);s=status(&f);
    assert(!s.channel_associated && s.released_us && f.core.stats.credits==2);
}
/* Each STOP snapshot follows one retained channel. Replacing the channel
 * or recovering the context ends that association. */
static void replacement_identity(void)
{
    fixture f;setup(&f);frame(&f,65535,1);sink_delay=17000;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    f.time=f.core.next_playout;assert(audio_poll(&f.core)==AUDIO_OK);
    audio_stop_status stopped=status(&f);
    assert(stopped.channel_associated && stopped.consumed==1 && stopped.consume_tardiness_max_us==17000);
    audio_pcm_format fmt=audio_pcm_16k(10000);
    op(&f,AUDIO_CONFIGURE,&fmt);op(&f,AUDIO_ENABLE,NULL);
    assert(f.core.state==AUDIO_READY && !status(&f).channel_associated);
    op(&f,AUDIO_START,NULL);f.time+=1000;
    audio_stop_status prior=status(&f);
    assert(prior.generation==stopped.generation && prior.token==stopped.token && prior.consumed==1);
    assert(!prior.restarted_us && !prior.released_us);

    /* The first restart was real. A new parent must not rewrite its time. */
    op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_START,NULL);
    prior=status(&f);assert(prior.channel_associated && prior.restarted_us==f.time);
    assert(audio_backend_fault(&f.core,AUDIO_E_DATA)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    assert(status(&f).channel_associated); /* no quiescence certificate yet */
    assert(audio_backend_rearm(&f.core)==AUDIO_OK);
    f.time+=1000;start(&f,10000);
    audio_stop_status recovered=status(&f);
    assert(recovered.generation==prior.generation && recovered.token==prior.token);
    assert(!recovered.channel_associated && recovered.restarted_us==prior.restarted_us && !recovered.released_us);

    setup(&f);op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
    uint64_t released=status(&f).released_us;assert(released==f.time);
    f.time+=1000;op(&f,AUDIO_DISCOVER,NULL);op(&f,AUDIO_RELEASE,NULL);
    assert(status(&f).released_us==released);
}
static void delayed_backend_and_deadlines(void)
{
    fixture f;setup(&f);frame(&f,1,1);f.hold_control=1;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    f.time=f.core.next_playout;assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_STOPPING);
    assert(status(&f).consumed==1 && !status(&f).native_quiet);
    uint64_t last=f.time;
    assert(status(&f).phase==AUDIO_STOP_TAIL_DONE && status(&f).tail_done_us==last);
    f.time=status(&f).drain_deadline_us+1;
    assert(audio_backend_complete(&f.core,f.core.generation,f.core.token,AUDIO_OK)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_READY);
    assert(status(&f).tail_result==AUDIO_OK && status(&f).tail_done_us==last);

    /* An empty queue after skipping the final slot still records the miss.
     * A late backend completion must not retime the decision. */
    setup(&f);frame(&f,1,1);f.hold_control=1;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    f.time=f.core.next_playout+10000;last=f.time;
    assert(audio_poll(&f.core)==AUDIO_OK && status(&f).phase==AUDIO_STOP_TAIL_DONE);
    assert(status(&f).tail_done_us==last && status(&f).expired==1 && !sink_calls);
    f.time=status(&f).drain_deadline_us;
    assert(audio_backend_complete(&f.core,f.core.generation,f.core.token,AUDIO_OK)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_READY);
    assert(status(&f).tail_result==AUDIO_E_TIMEOUT && status(&f).tail_done_us==last);

    /* A later fault still outranks the drained local result. */
    setup(&f);frame(&f,1,1);f.hold_control=1;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    f.time=f.core.next_playout;last=f.time;
    assert(audio_poll(&f.core)==AUDIO_OK && status(&f).phase==AUDIO_STOP_TAIL_DONE);
    assert(audio_backend_fault(&f.core,AUDIO_E_SECURITY)==AUDIO_OK);
    ++f.time;
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_FAULTED);
    assert(status(&f).tail_result==AUDIO_E_SECURITY && status(&f).tail_done_us==last);
    assert(!status(&f).native_quiet && !status(&f).completed_us);

    setup(&f);frame(&f,1,1);assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    f.time=status(&f).drain_deadline_us;assert(audio_poll(&f.core)==AUDIO_OK);
    assert(f.core.state==AUDIO_READY && status(&f).tail_result==AUDIO_E_TIMEOUT &&
        status(&f).cancel_after==1 && !status(&f).consumed && !f.zeros);

    setup(&f);frame(&f,1,1);audio_stream_handle tx,rx;uint32_t ticket;uint8_t p[320]={0};
    assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
    assert(audio_submit(&f.core,tx,p,320,f.time,&ticket)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    f.hold_control=1;assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK);f.time=f.core.operation_deadline;
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_FAULTED);
    assert(f.core.stats.tx_used==1 && f.core.stats.credits==1 && status(&f).cancel_after==1);
    assert(audio_backend_tx_done(&f.core,tx.generation,ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && !f.core.stats.tx_used && f.core.stats.credits==2);

    /* A fault reported during sent() has the same priority as one at poll
     * entry. An independent control timeout cannot undo completed playout. */
    for(unsigned fault=0;fault<2;++fault) {
        setup(&f);assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
        assert(audio_submit(&f.core,tx,p,sizeof(p),f.time,&ticket)==AUDIO_OK);
        frame(&f,1,1);f.hold_control=1;
        assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
        f.time=f.core.next_playout;last=f.time;
        assert(audio_poll(&f.core)==AUDIO_OK && status(&f).consumed==1);
        ++f.time;
        if(fault)f.fault_in_sent=1;else f.sent_delay_us=2000000;
        assert(audio_backend_complete(&f.core,tx.generation,f.core.token,AUDIO_OK)==AUDIO_OK);
        assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_FAULTED);
        assert(f.last_control.result==(fault?AUDIO_E_DATA:AUDIO_E_TIMEOUT) && status(&f).tail_done_us==last);
        assert(status(&f).tail_result==(fault?AUDIO_E_DATA:AUDIO_OK));
    }
}
static void immediate_fault_and_borrows(void)
{
    fixture f;setup(&f);frame(&f,1,1);
    assert(audio_request_stop(&f.core,AUDIO_STOP_CANCEL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    assert(status(&f).cancel_after==1 && status(&f).tail_result==AUDIO_E_CANCELLED && !sink_calls);
    setup(&f);frame(&f,1,1);f.hold_control=1;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    uint32_t token=f.core.token;uint64_t deadline=f.core.operation_deadline;
    assert(audio_request_stop(&f.core,AUDIO_STOP_CANCEL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    assert(f.core.token==token && f.core.operation_deadline==deadline && status(&f).cancel_after==1 &&
        status(&f).tail_result==AUDIO_E_CANCELLED && !sink_calls);
    assert(audio_backend_complete(&f.core,f.core.generation,token,AUDIO_OK)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    assert(f.core.state==AUDIO_READY && status(&f).native_quiet);
    setup(&f);frame(&f,1,1);assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_backend_fault(&f.core,AUDIO_E_SECURITY)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    assert(f.core.state==AUDIO_FAULTED && status(&f).cancel_after==1 && !sink_calls);
    setup(&f);f.stop_in_rx=1;frame(&f,1,1);
    assert(f.core.state==AUDIO_STOPPING && status(&f).eligible==1 && !f.core.rx_borrowed);
    f.time=f.core.next_playout;assert(audio_poll(&f.core)==AUDIO_OK && status(&f).consumed==1);
    setup(&f);frame(&f,1,1);f.stop_in_sink=1;f.time=f.core.next_playout;
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_STOPPING && !status(&f).eligible);
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_READY && !status(&f).consumed && f.consumed==1);
}
static void stop_in_retirement(void *u,audio_stream_handle h,uint32_t ticket,audio_result r)
{
    fixture *f=u;
    assert(audio_request(&f->core,AUDIO_STOP,NULL)==AUDIO_OK);
    sent(u,h,ticket,r); /* Only the time after acceptance crosses the boundary. */
}

static void retirement_before_sink(void)
{
    for(unsigned i=0;i<4;i++) {
        fixture f;setup(&f);audio_stream_handle tx,rx;uint32_t ticket;uint8_t p[320]={0};
        f.core.callbacks.sent=stop_in_retirement;
        if(i==0)f.core.callbacks.consume=NULL;
        assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
        assert(audio_submit(&f.core,tx,p,sizeof(p),f.time,&ticket)==AUDIO_OK);
        frame(&f,10,1);
        f.time=f.core.next_playout;
        if(i==1) {
            assert(audio_poll(&f.core)==AUDIO_OK && sink_calls==1);
            frame(&f,11,0); /* Awaiting RX at STOP. Cross the next slot during sent(). */
            f.time=f.core.next_playout+9999;
            f.sent_delay_us=1;
        } else if(i==2)f.sent_delay_us=100000;
        assert(audio_backend_tx_done(&f.core,tx.generation,ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
        assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_STOPPING && f.sent==1);
        audio_stop_status s=status(&f);
        assert(!s.native_quiet && s.tail_done_us==f.time && s.eligible==(i!=1));
        assert(s.eligible==s.consumed+s.expired+s.cancel_after && !s.expired);
        assert(s.cancel_before==(i==1) && s.cancel_after==(i==0 || i==2));
        assert(s.consumed==(i==3) && f.received==1 && sink_calls==(i==1 || i==3));
        assert(!f.zeros && !f.core.stats.rx_used && !f.core.stats.rx_late &&
            !f.core.stats.rx_expire_before && f.core.stats.consumed==sink_calls);
        assert(s.tail_result==(i==0?AUDIO_E_UNSUPPORTED:i==2?AUDIO_E_TIMEOUT:AUDIO_OK));
        assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_READY);
        assert(status(&f).native_quiet && f.core.stats.credits==2 && !f.core.stats.tx_used);
        audio_stop_trace trace;
        assert(audio_backend_stop_trace(&f.core,s.generation,s.token,0,NULL,&trace)==AUDIO_OK);
        assert(trace.records==s.eligible && !trace.fault);
    }
}

static void fault_while_retiring_stop(void)
{
    /* STOP has an outstanding formal RX copy when the worker releases its
     * lock. A failed request has no TX certificate. A failure inside sent()
     * follows an actual certificate and must not undo that retirement. */
    for(unsigned i=0;i<3;++i) {
        fixture f;setup(&f);audio_stream_handle tx,rx;uint32_t ticket;uint8_t p[320]={0};
        assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
        assert(audio_submit(&f.core,tx,p,sizeof(p),f.time,&ticket)==AUDIO_OK);
        frame(&f,10,1);
        assert(f.received==1 && !sink_calls && f.core.stats.credits==1 && f.borrowed);
        if(i==0)f.sent_delay_us=2000000;
        else if(i==1)f.fault_in_sent=1;
        else f.control_result=AUDIO_E_DATA;
        audio_result reason=i==0?AUDIO_E_TIMEOUT:AUDIO_E_DATA;
        assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
        audio_stop_status s=status(&f);
        assert(f.core.state==AUDIO_FAULTED && f.last_control.type==AUDIO_EVENT_FAULT &&
            f.last_control.result==reason && !s.completed_us && !s.channel_associated);
        assert(s.eligible==1 && s.cancel_after==1 && !s.consumed && !s.expired && !f.core.stats.rx_used);
        assert(s.phase==AUDIO_STOP_TAIL_DONE && s.tail_done_us==f.time && s.tail_result==reason);
        audio_stop_trace_row row;
        assert(audio_backend_stop_trace(&f.core,s.generation,s.token,0,&row,NULL)==AUDIO_OK &&
            row.outcome==AUDIO_STOP_TRACE_CANCELLED && row.decision_us==s.tail_done_us);
        if(i==2) {
            assert(!s.native_quiet && !s.tx_retired_us && !f.sent && f.core.stats.credits==1);
            assert(audio_backend_rearm(&f.core)==AUDIO_E_BUSY);
            assert(audio_backend_tx_done(&f.core,tx.generation,ticket,AUDIO_E_CANCELLED)==AUDIO_OK);
            assert(audio_poll(&f.core)==AUDIO_OK);
        } else assert(s.native_quiet && s.tx_retired_us==f.time);
        assert(f.sent==1 && f.last_sent_result==AUDIO_E_CANCELLED && f.core.stats.credits==2);
        assert(audio_backend_rearm(&f.core)==AUDIO_OK && status(&f).tail_done_us==s.tail_done_us);
    }
}

static void slow_sink_and_gaps(void)
{
    fixture f;setup(&f);frame(&f,1,1);frame(&f,3,1);uint64_t first=f.core.next_playout;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    f.time=first;assert(audio_poll(&f.core)==AUDIO_OK);f.time=first+10000;
    assert(audio_poll(&f.core)==AUDIO_OK && !f.zeros && sink_calls==1);
    f.time=first+20000;assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_READY);
    assert(sink_calls==2 && sink_sequences[1]==3 && sink_due[1]==first+20000);
    setup(&f);frame(&f,1,1);frame(&f,2,1);first=f.core.next_playout;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);sink_delay=50000;f.time=first;
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_READY);
    assert(status(&f).consumed==1 && status(&f).cancel_after==1 && status(&f).tail_result==AUDIO_E_TIMEOUT);
    assert(status(&f).last_consume_due_us==first && status(&f).consume_tardiness_max_us==50000);
    setup(&f);frame(&f,1,1);f.core.callbacks.consume=NULL;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    assert(!status(&f).consumed && status(&f).cancel_after==1 && status(&f).tail_result==AUDIO_E_UNSUPPORTED);
    assert(audio_request_stop(&f.core,(audio_stop_policy)2)==AUDIO_E_ARGUMENT);
    setup(&f);frame(&f,1,1);assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    f.time=f.core.next_playout;reverse_sink_clock=1;assert(audio_poll(&f.core)==AUDIO_OK);
    assert(status(&f).consumed==1 && !status(&f).clock_valid && status(&f).tail_result==AUDIO_E_TIMEOUT);
}
static void rebuffer_wrap_and_missed_cursor(void)
{
    fixture f;setup(&f);f.time=UINT64_C(4294950000);frame(&f,65535,1);
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);f.time=f.core.next_playout;
    assert(f.time>UINT32_MAX && audio_poll(&f.core)==AUDIO_OK && status(&f).consumed==1);
    setup(&f);frame(&f,1,1);frame(&f,2,1);uint64_t due=f.core.next_playout;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);f.time=due+10000;
    assert(audio_poll(&f.core)==AUDIO_OK && status(&f).expired==1 && status(&f).consumed==1 &&
        status(&f).tail_result==AUDIO_E_TIMEOUT && sink_sequences[0]==2 && sink_due[0]==due+10000);
    setup(&f);uint32_t gen=f.core.generation;
    assert(audio_backend_radio(&f.core,gen,1)==AUDIO_OK && audio_backend_radio(&f.core,gen,0)==AUDIO_OK);
    frame(&f,9,1);due=f.core.rebuffer_due;assert(f.core.rebuffering && f.core.rebuffer_ready);
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);f.time=due;
    assert(audio_poll(&f.core)==AUDIO_OK && status(&f).consumed==1 && sink_due[0]==due);
    setup(&f);frame(&f,1,1);assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_backend_radio(&f.core,f.core.generation,1)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    assert(!sink_calls && status(&f).cancel_after==1 && status(&f).tail_result==AUDIO_E_CANCELLED);
}
static audio_stop_failure failure(fixture *f)
{
    audio_stop_failure s;
    assert(audio_backend_stop_failure(&f->core,f->core.stop_status.generation,f->core.stop_status.token,&s)==AUDIO_OK);
    assert(s.version==1);return s;
}
static void actual_failure_decisions(void)
{
    fixture f;setup(&f);audio_stop_failure untouched,copy;
    memset(&untouched,0x63,sizeof(untouched));copy=untouched;
    assert(audio_backend_stop_failure(&f.core,1,1,&untouched)==AUDIO_E_BUSY && !memcmp(&untouched,&copy,sizeof(copy)));
    frame(&f,65535,1);frame(&f,0,1);uint64_t due=f.core.next_playout;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK && !failure(&f).seen);
    f.time=due+10000;assert(audio_poll(&f.core)==AUDIO_OK);
    audio_stop_failure s=failure(&f);assert(s.seen==1 && !s.overflow && s.reason==AUDIO_STOP_FAILURE_CURSOR);
    assert(s.sequence==65535 && s.axis_sequence==65535 && s.axis_due_us==due && s.frame_due_us==due &&
        s.frame_due_valid && s.decision_us==f.time && s.poll_us==f.time && s.missed==1 &&
        s.slot_state==2 && s.time_quality==AUDIO_TIME_LOCAL && s.previous_sink_us<s.decision_us);
    assert(status(&f).expired==1 && status(&f).consumed==1 && sink_sequences[0]==0);
    f.irq=1;assert(audio_backend_stop_failure(&f.core,s.generation,s.token,&untouched)==AUDIO_E_CONTEXT);
    f.irq=0;assert(audio_backend_stop_failure(&f.core,s.generation+1,s.token,&untouched)==AUDIO_E_STALE);
    assert(!memcmp(&untouched,&copy,sizeof(copy)));
    op(&f,AUDIO_START,NULL);assert(failure(&f).decision_us==s.decision_us); /* historical identity */
    frame(&f,3,1);assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK && !failure(&f).seen);
    assert(audio_backend_stop_failure(&f.core,s.generation,s.token,&untouched)==AUDIO_E_STALE);
    f.time=f.core.next_playout;assert(audio_poll(&f.core)==AUDIO_OK && !failure(&f).seen);

    setup(&f);frame(&f,1,1);frame(&f,2,1);frame(&f,3,1);due=f.core.next_playout;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);f.time=due+20000;
    assert(audio_poll(&f.core)==AUDIO_OK);s=failure(&f);
    assert(s.seen==2 && s.overflow==1 && s.sequence==1 && s.axis_due_us==due && s.missed==2 &&
        status(&f).expired==2 && status(&f).consumed==1); /* immutable first, explicit overflow */

    setup(&f);frame(&f,1,1);assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    f.time=status(&f).drain_deadline_us;assert(audio_poll(&f.core)==AUDIO_OK);s=failure(&f);
    assert(s.reason==AUDIO_STOP_FAILURE_DRAIN_LIMIT && s.decision_us==s.drain_deadline_us &&
        status(&f).cancel_after==1 && !status(&f).expired && !status(&f).consumed);

    setup(&f);frame(&f,1,1);assert(audio_request_stop(&f.core,AUDIO_STOP_CANCEL)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && !failure(&f).seen); /* intentional cancellation is separate */

    setup(&f);frame(&f,1,1);assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    f.core.rx[0].arrival_us=f.core.next_playout+1; /* actual deadline predicate: future arrival */
    f.time=f.core.next_playout;assert(audio_poll(&f.core)==AUDIO_OK);s=failure(&f);
    assert(s.reason==AUDIO_STOP_FAILURE_FRAME_DEADLINE && s.arrival_us>s.decision_us &&
        status(&f).expired==1 && !status(&f).consumed);

    setup(&f);frame(&f,1,1);assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    sink_delay=50000;f.time=f.core.next_playout;assert(audio_poll(&f.core)==AUDIO_OK);s=failure(&f);
    assert(s.reason==AUDIO_STOP_FAILURE_CONSUME_RETURN && status(&f).consumed==1 && !status(&f).expired &&
        s.decision_us==f.time && !s.previous_consume_us); /* consumed, not dropped */
}
static void full_tail_trace(void)
{
    fixture f;setup(&f);frame(&f,65535,1);frame(&f,0,1);frame(&f,1,1);
    uint64_t due=f.core.next_playout;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    audio_stop_status stop=status(&f);audio_stop_trace q;
    assert(audio_backend_stop_trace(&f.core,stop.generation,stop.token,0,NULL,&q)==AUDIO_OK &&
        q.eligible==3 && !q.records && !q.fault);
    sink_delay=120000;trace_borrow_check=1;f.time=due;
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_READY);
    stop=status(&f);assert(stop.tail_result==AUDIO_E_TIMEOUT && stop.consumed==1 && stop.cancel_after==2);
    assert(failure(&f).seen==3 && failure(&f).overflow==2); /* old first-only contract unchanged */
    assert(audio_backend_stop_trace(&f.core,stop.generation,stop.token,0,NULL,&q)==AUDIO_OK &&
        q.records==q.eligible && q.consumed==1 && q.cancelled==2 && !q.expired && !q.fault && q.clock_valid);
    for(unsigned i=0;i<3;i++) {
        audio_stop_trace_row row;
        assert(audio_backend_stop_trace(&f.core,stop.generation,stop.token,i,&row,NULL)==AUDIO_OK);
        assert(row.sequence==(uint16_t)(65535u+i) && row.due_valid && row.due_us==due+i*10000u &&
            row.decision_us==f.time && row.decision_us>=stop.drain_deadline_us);
        assert(row.outcome==(i?AUDIO_STOP_TRACE_CANCELLED:AUDIO_STOP_TRACE_CONSUMED));
        assert(row.reason==(i?AUDIO_STOP_FAILURE_DRAIN_LIMIT:AUDIO_STOP_FAILURE_CONSUME_RETURN));
    }
    audio_stop_trace_row row={.sequence=99},before=row;audio_stop_trace saved=q;
    assert(audio_backend_stop_trace(&f.core,stop.generation,stop.token,3,&row,&q)==AUDIO_E_ARGUMENT);
    assert(!memcmp(&row,&before,sizeof(row)) && !memcmp(&q,&saved,sizeof(q)));
    f.irq=1;assert(audio_backend_stop_trace(&f.core,stop.generation,stop.token,0,NULL,&q)==AUDIO_E_CONTEXT);f.irq=0;
    assert(audio_backend_stop_trace(&f.core,stop.generation,stop.token+1u,0,NULL,&q)==AUDIO_E_STALE);
    assert(audio_request(&f.core,AUDIO_START,NULL)==AUDIO_OK);
    assert(audio_backend_stop_trace(&f.core,stop.generation,stop.token,0,NULL,&q)==AUDIO_E_STALE);
    assert(audio_poll(&f.core)==AUDIO_OK);
    /* A later START/fault must never revive an old observation key. */
    assert(audio_backend_fault(&f.core,AUDIO_E_DATA)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    assert(f.core.state==AUDIO_FAULTED);
    assert(audio_backend_stop_trace(&f.core,stop.generation,stop.token,0,NULL,&q)==AUDIO_E_STALE);
    assert(!memcmp(&q,&saved,sizeof(q)));
    setup(&f);frame(&f,4,1);frame(&f,5,1);
    assert(audio_request_stop(&f.core,AUDIO_STOP_CANCEL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    stop=status(&f);assert(audio_backend_stop_trace(&f.core,stop.generation,stop.token,0,NULL,&q)==AUDIO_OK);
    assert(q.records==2 && q.cancelled==2 && !q.consumed && !q.fault);
    for(unsigned i=0;i<2;i++) {
        assert(audio_backend_stop_trace(&f.core,stop.generation,stop.token,i,&row,NULL)==AUDIO_OK);
        assert(row.outcome==AUDIO_STOP_TRACE_CANCELLED && row.reason==AUDIO_STOP_TRACE_POLICY_CANCEL);
    }
}
int main(void)
{
    normal_and_restart();replacement_identity();delayed_backend_and_deadlines();
    immediate_fault_and_borrows();retirement_before_sink();fault_while_retiring_stop();slow_sink_and_gaps();
    rebuffer_wrap_and_missed_cursor();
    actual_failure_decisions();
    full_tail_trace();
    puts("PASS host-only STOP drain/cancel, async native retirement, original axis/wrap, callback borrows, timeout and restart");
}
