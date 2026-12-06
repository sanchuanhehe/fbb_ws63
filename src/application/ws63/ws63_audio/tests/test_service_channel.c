#include "service_channel_stubs.h"
static audio_sync_state sync_events[8];static unsigned sync_count;
static void sync_event(void *user,const audio_event *e)
{
    (void)user;assert(!irq && tid==15 && e->generation==1 && e->type==AUDIO_EVENT_SYNC && sync_count<8);
    sync_events[sync_count++]=e->sync;
}
static void radio_delivery(void)
{
    for(uint8_t role=0;role<2;role++) {
        static ws63_service_channel s;audio_as_owner o;setup(&s,&o,role,20+role);sync_count=0;
        method(&o,2,0);
        if(role)assert(ws63_service_channel_event(&s,o.generation,WS63_LLCP_RX,34,&sent,AUDIO_OK)==AUDIO_OK);
        assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
        if(!role)assert(ws63_service_channel_event(&s,o.generation,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
        observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
        assert(s.open_timing.seen==(role?29u:31u) && s.open_timing.accepted==now);
        audio_callbacks cb={.event=sync_event,.receive=receive,.sent=sent_pcm};
        assert(ws63_service_channel_media(&s,1,&cb)==AUDIO_OK);
        uint8_t req[3]={3,1,2},response[6];uint16_t length=sizeof(response);
        assert(!audio_as_owner_method(&o,o.generation,17,0,req,3,response,&length));
        radio_status.active=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
        ws63_native_rx input={.generation=o.generation,.handle=3,.stream_epoch=rx_epoch,
            .metadata_valid=1,.status=0x8000,.length=320,.native_base=1000,
            .native_event=1000,.group_counter=1000,.coarse=AUDIO_RADIO_MASK,.fine=125};
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
        input.enqueue_before_us=now-3u;input.enqueue_after_us=now-2u;input.dequeued_us=now-1u;
#endif
        rx_clock_result=AUDIO_OK;rx_remote=(ws63_radio_event_time){
            .remote={(s.native.wire.instant+1000u*s.native.wire.group_interval+4u)&AUDIO_RADIO_MASK,0},
            .reference_sequence=8};
        uint32_t group_tick=(s.native.wire.instant+1000u*s.native.wire.group_interval)&AUDIO_RADIO_MASK;
        rx_task_result=AUDIO_OK;rx_task_sample=(ws63_radio_task_sample){
            .reference={.generation=o.generation,.sequence=8,.remote_tick=group_tick,
                .local_tick=group_tick,.interval_ticks=80,.observed_us=now},
            .local_tick=group_tick,.remote={group_tick,0},
            .before_us=now,.after_us=now+5u};
        unsigned before=delivered;native_rx(&input,native_user);assert(delivered==before+1);
        assert(rx_clock_calls==1 && !rx_local.coarse && !rx_local.fine_us && s.rx_identity.derived==1 &&
            s.rx_identity.mapped==1 && s.rx_identity.phase_in_group==1 && s.rx_identity.event_match==1 &&
            s.rx_identity.sed_match==1 && s.rx_identity.sample[0].identity.sdu==1000 &&
            s.rx_identity.sample[0].source_generation==1 && s.rx_identity.sample[0].epoch==s.native.epoch &&
            s.rx_identity.sample[0].raw.coarse==AUDIO_RADIO_MASK && s.rx_identity.sample[0].raw.fine_us==125 &&
            !s.rx_identity.sample[0].local.coarse && !s.rx_identity.sample[0].local.fine_us);
        assert(rx_task_calls==1 && s.rx_identity.sample[0].task_result==AUDIO_OK &&
            s.rx_identity.sample[0].window_result==AUDIO_OK &&
            s.rx_identity.sample[0].host_observed_us==now &&
            s.rx_identity.sample[0].task_window.earliest_us==now-126u &&
            s.rx_identity.sample[0].task_window.latest_us==now+6u);
        input.air_control=8;native_rx(&input,native_user); /* BN1 cannot carry ordinal1 */
        assert(delivered==before+1 && s.invalid_media_rx==1 && s.rx_identity.invalid==1 && rx_clock_calls==1);
        input.air_control=0;rx_clock_result=rx_task_result=AUDIO_E_BUSY; /* LOCAL baseline remains usable */
        radio_status.losses=radio_status.lost=1;
        assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.radio_lost && !s.rx.initialized && rx_epoch==2);
        assert(sync_count==1 && sync_events[0]==AUDIO_SYNC_LOST && s.rx_totals.delivered==1);
        native_rx(&input,native_user);assert(s.rx_sync_dropped==1 && delivered==before+1);
        radio_status.lost=0;radio_status.recovered=1;
        assert(ws63_service_channel_poll(&s)==AUDIO_OK && !s.radio_lost && s.rx.initialized && rx_epoch==3);
        native_rx(&input,native_user);assert(s.stale_media_rx==1 && delivered==before+1);
        input.stream_epoch=rx_epoch;native_rx(&input,native_user);
        assert(s.rx.stats.duplicates==1 && delivered==before+1);
        input.native_base++;native_rx(&input,native_user);assert(delivered==before+2);
        /* Loss + recovery entirely between task visits still fences backlog. */
        radio_status.losses=radio_status.recovered=2;native_rx(&input,native_user);
        assert(rx_epoch==5 && s.stale_media_rx==2 && delivered==before+2 && sync_count==4);
        assert(sync_events[1]==AUDIO_SYNC_NONE && sync_events[2]==AUDIO_SYNC_LOST && sync_events[3]==AUDIO_SYNC_NONE);
        input.stream_epoch=rx_epoch;input.native_base++;native_rx(&input,native_user);assert(delivered==before+3);
        assert(rx_task_calls==4 && s.rx_identity.used==4 &&
            s.rx_identity.sample[1].task_result==AUDIO_E_BUSY && s.rx_identity.sample[1].window_result==AUDIO_E_BUSY);
        input.native_base++;native_rx(&input,native_user);
        assert(delivered==before+4 && rx_task_calls==4); /* no steady-state latches */
        radio_status.losses=3;radio_status.lost=1;radio_status.expired=1;
        assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT && s.native.owned && tx_live);
        parent_alive=0;retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT);
        assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    }
}
static void proposal_clock_order(void)
{
    static ws63_service_channel s;audio_as_owner o;
    setup(&s,&o,0,40);method(&o,2,0);
    parent.reference.local_tick=parent.reference.remote_tick;
    parent.reference.sequence=1;parent.reference.observed_us=now;
    parent.duration_92_ticks=11;
    project_parent_time=refresh_parent_time=1;parent_capture_delay=5;
    unsigned before=sends;uint64_t entered=now;
    audio_result r=ws63_service_channel_poll(&s);
    if(r!=AUDIO_E_BUSY || sends!=before+1)fprintf(stderr,
        "proposal snapshot timing: entry=%llu translated=%llu observed=%llu actual=%llu result=%d fault=%d\n",
        (unsigned long long)entered,(unsigned long long)translated_us,
        (unsigned long long)parent.reference.observed_us,(unsigned long long)now,r,s.fault);
    assert(r==AUDIO_E_BUSY && sends==before+1 && !s.fault && translated_us==now);
    assert(sent.instant==parent.reference.remote_tick+WS63_AUDIO_IOB_OPEN_LEAD_EVENTS*80u+23u);
    parent_capture_delay=0;parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_STATE);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    setup(&s,&o,0,41);method(&o,2,0);before=sends;unsigned opens_before_rejection=opens;
    parent.duration_92_ticks=80;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_RESOURCE && s.fault==AUDIO_E_RESOURCE &&
        sends==before && opens==opens_before_rejection && !s.native.owned);
    parent_alive=0;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_RESOURCE);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* The service transaction's earlier two-second deadline is distinct from
     * the native owner's later construction deadline. Capture cannot extend it. */
    for(uint8_t role=0;role<2;role++) {
        setup(&s,&o,role,50u+role);method(&o,2,0);before=sends;unsigned before_opens=opens;
        if(role)assert(ws63_service_channel_event(&s,o.generation,WS63_LLCP_RX,34,&sent,AUDIO_OK)==AUDIO_OK);
        uint64_t deadline=o.request.queued_us+2000000u;
        parent_capture_delay=deadline-now;
        assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT && s.fault==AUDIO_E_TIMEOUT && sends==before && opens==before_opens);
        assert(s.deadline_us==deadline && !s.native.owned);
        parent_capture_delay=0;parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT);
        assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    }
    for(unsigned stale=0;stale<2;stale++) {
        setup(&s,&o,0,42+stale);method(&o,2,0);before=sends;
        parent.reference.local_tick=parent.reference.remote_tick;parent.reference.sequence=1;
        project_parent_time=1;refresh_parent_time=!stale;parent_reference_future=1;
        parent.reference.observed_us=now-1;parent_capture_delay=stale?100001:5;
        assert(ws63_service_channel_poll(&s)==AUDIO_E_STALE && s.fault==AUDIO_E_STALE && sends==before);
        parent_capture_delay=0;parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_STALE);
        assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    }
}
static void open_failure_capture(void)
{
    for(uint8_t role=0;role<2;role++) {
        static ws63_service_channel s;audio_as_owner o;setup(&s,&o,role,80u+role);method(&o,2,0);
        send_result=AUDIO_E_NO_CREDIT;
        assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && !s.fault && open_probe_calls==1);
        assert(s.open_admission.have_first && !s.open_admission.have_terminal &&
            s.open_admission.first.stage==(role?WS63_OPEN_PEER:WS63_OPEN_SEND) &&
            s.open_admission.first.result==(role?AUDIO_E_BUSY:AUDIO_E_NO_CREDIT));
        uint64_t deadline=s.deadline_us;
        ws63_open_admission_sample first=s.open_admission.first;
        assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && open_probe_calls==1);
        now=deadline;
        assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.fault==AUDIO_E_TIMEOUT && open_probe_calls==2);
        assert(s.open_admission.have_terminal && s.open_admission.terminal.result==AUDIO_E_TIMEOUT &&
            s.open_admission.terminal.map.live && s.open_admission.terminal.observed_us==deadline &&
            s.open_admission.terminal.map.timeline_fault==AUDIO_E_BUSY &&
            s.open_admission.deadline_us==deadline && !memcmp(&first,&s.open_admission.first,sizeof(first)));
        ws63_open_admission_trace saved=s.open_admission;
        parent_alive=0;open_probe_result=AUDIO_E_STATE;
        assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT && open_probe_calls==2 &&
            !memcmp(&saved,&s.open_admission,sizeof(saved)) && !s.native.owned);
        assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    }
}
static void stop_completion_deadline(void)
{
    for(uint8_t role=0;role<2;role++)for(unsigned late=0;late<2;late++) {
        static ws63_service_channel s;audio_as_owner o;setup(&s,&o,role,100u+role*2u+late);
        method(&o,2,0);
        if(role)assert(ws63_service_channel_event(&s,o.generation,WS63_LLCP_RX,34,&sent,AUDIO_OK)==AUDIO_OK);
        assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
        if(!role)assert(ws63_service_channel_event(&s,o.generation,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
        observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
        audio_callbacks cb={.receive=receive,.sent=sent_pcm};assert(ws63_service_channel_media(&s,1,&cb)==AUDIO_OK);
        uint8_t req[3]={3,1,2},answer[6];uint16_t n=sizeof(answer);
        assert(!audio_as_owner_method(&o,o.generation,17,0,req,3,answer,&n));
        assert(ws63_service_channel_poll(&s)==AUDIO_OK);
        assert(ws63_service_channel_source_start(&s,1)==AUDIO_OK);
        uint8_t data[320]={0};assert(ws63_service_channel_submit(&s,1,1,data,320,now+10000)==AUDIO_OK);
        tx_done=1;method(&o,4,0);uint64_t accepted=now;
        sent_delay=late?2000000u:1999999u;
        assert(ws63_service_channel_poll(&s)==(late?AUDIO_E_TIMEOUT:AUDIO_OK));
        assert(now==accepted+sent_delay && !s.tx_drain_held && !drain_held &&
            drain_started==1 && drain_ended==1 && drain_callback_blocks==1 && !tx_inflight && !tx_done && tx_paused);
        if(late)assert(s.fault==AUDIO_E_TIMEOUT && o.inflight && o.channel_fault==AUDIO_E_TIMEOUT);
        else assert(!s.working && !o.inflight && !o.streaming && o.completed_result==AUDIO_OK);
        sent_delay=0;parent_alive=0;retired=1;
        assert(ws63_service_channel_poll(&s)==(late?AUDIO_E_TIMEOUT:AUDIO_E_STATE));
        assert(!tx_live && s.tx_final_valid && s.tx_final.drains_started==1 &&
            s.tx_final.drains_ended==1 && !s.tx_final.drain_held);
        assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    }
}
static void rx_stop_fence(void)
{
    for(uint8_t role=0;role<2;role++)for(unsigned timeout=0;timeout<2;timeout++) {
        static ws63_service_channel s;audio_as_owner o;setup(&s,&o,role,200u+role*2u+timeout);
        method(&o,2,0);
        if(role)assert(ws63_service_channel_event(&s,o.generation,WS63_LLCP_RX,34,&sent,AUDIO_OK)==AUDIO_OK);
        assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
        if(!role)assert(ws63_service_channel_event(&s,o.generation,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
        observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
        audio_callbacks cb={.receive=receive,.sent=sent_pcm};assert(ws63_service_channel_media(&s,1,&cb)==AUDIO_OK);
        uint8_t request[3]={3,1,2},answer[6];uint16_t n=sizeof(answer);
        assert(!audio_as_owner_method(&o,o.generation,17,0,request,3,answer,&n));
        assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.receiving && rx_epoch==1);
        assert(ws63_service_channel_source_start(&s,1)==AUDIO_OK);
        rx_drain_pending=1;method(&o,4,0);
        assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.rx_drain_held && rx_drain_held &&
            s.rx_drains_started==1 && !s.rx_drains_ended && !s.rx.initialized && !s.receiving && o.inflight);
        assert(ws63_service_channel_unbind(&s)==AUDIO_E_BUSY);
        assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.rx_drains_started==1);
        if(timeout) {
            now+=2000000u;
            assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.fault==AUDIO_E_TIMEOUT &&
                s.rx_drain_held && rx_drain_held && !s.rx_drains_ended && o.inflight);
            parent_alive=0;retired=1;
            assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.rx_drain_held);
        }
        rx_drain_pending=0;
        assert(ws63_service_channel_poll(&s)==(timeout?AUDIO_E_TIMEOUT:AUDIO_OK));
        assert(s.rx_drains_started==1 && s.rx_drains_ended==1 && !s.rx_drain_held && !rx_drain_held && rx_drain_paused);
        if(!timeout) {
            assert(!o.inflight && !s.working && !o.streaming);
            assert(ws63_service_channel_media(&s,2,&cb)==AUDIO_OK);
            n=sizeof(answer);assert(!audio_as_owner_method(&o,o.generation,17,0,request,3,answer,&n));
            assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.receiving && rx_epoch==2 && !rx_drain_paused);
            parent_alive=0;retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_E_STATE);
        }
        assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    }
}
int main(void)
{
    static ws63_service_channel s;audio_as_owner o;
    setup(&s,&o,0,1);
    s.parent_update_owner=&o;s.parent_update_pending=1;method(&o,2,12);
    assert(!o.queued && !s.ready && !sends); /* Pending parent request cannot OPEN. */
    s.parent_update_pending=0;method(&o,2,0);assert(o.queued && !s.ready && !sends);
    s.parent_update_owner=NULL; /* Independent fixture, manager lifetime tested separately. */
    send_result=AUDIO_E_NO_CREDIT;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && !sends);
    send_result=AUDIO_OK;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && sends==1 && !opens);
    assert(sent.set_id==2 && sent.group_id==3 && sent.group_interval==80 && sent.first_period_us==10000);
    assert(((sent.instant-parent.reference.remote_tick)&AUDIO_RADIO_MASK)==
        (uint32_t)WS63_AUDIO_IOB_OPEN_LEAD_EVENTS*parent.reference.interval_ticks+20u);
    assert(s.open_timing.seen==3 && s.open_timing.epoch==s.work.epoch);
    assert(s.open_timing.proposed==now && s.open_timing.reference_tick==parent.reference.remote_tick);

    assert(ws63_service_channel_event(&s,99,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_E_STALE && !s.acked);
    assert(ws63_service_channel_event(&s,1,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && opens==1 && !o.associated && !tx_opens);
    observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && o.associated==3 && s.tx_open && s.rx.initialized && tx_opens==1);
    assert(s.open_timing.seen==31 && s.open_timing.accepted==now && s.open_timing.constructed==now && s.open_timing.ready==now);
    ws63_native_rx input={.generation=1,.handle=3};native_rx(&input,native_user);assert(s.prestart_rx==1 && !delivered);
    input.generation=99;native_rx(&input,native_user);input.generation=1;
    s.rx_epoch=1;native_rx(&input,native_user);s.rx_epoch=0;
    s.fault=AUDIO_E_DATA;native_rx(&input,native_user);s.fault=AUDIO_OK;
    assert(s.rx_seen==4 && s.prestart_rx==1 && s.rx_foreign==1 && s.rx_stopped==1 && s.rx_faulted==1);
    assert(!s.rx_pushed && !s.rx_push_failed && !delivered);
    method(&o,5,0);assert(o.ap[0].present==7);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && closes==1 && s.native.owned && !tx_closes);
    assert(ws63_service_channel_unbind(&s)==AUDIO_E_BUSY);
    retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && !s.native.owned && !s.tx_open && !s.rx.initialized && !o.ap[0].present && !o.associated);
    assert(s.tx_final_valid && s.tx_final.submitted==7 && s.tx_final.collected==7 && s.tx_final.free==2);
    /* The same parent can start a fresh channel after clean release. The
     * native owner must receive a new epoch, not stale received/ACK flags. */
    for(unsigned i=0;i<2;i++)o.ap[i]=s.work.ap[i];
    uint32_t epoch=s.native.epoch;observed=retired=0;method(&o,2,0);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && !s.acked && !s.received);
    assert(ws63_service_channel_event(&s,1,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.native.epoch>epoch && !s.native.native_retired);
    observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && o.associated==3 && !s.tx_final_valid);
    method(&o,5,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    now+=2000000;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.fault==AUDIO_E_TIMEOUT);
    assert(o.inflight && o.associated==3 && s.tx_open && s.rx.initialized && o.ap[0].present==7);
    retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && o.inflight && s.needs_parent_close);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT && !o.inflight && !o.associated);
    assert(o.ap[0].present==7 && o.channel_fault==AUDIO_E_TIMEOUT);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* T copies an actual indication arriving after acceptance but before take. */
    setup(&s,&o,1,2);method(&o,2,0);audio_iob_wire w=sent;
    assert(ws63_service_channel_event(&s,2,WS63_LLCP_RX,34,&w,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && !o.associated);
    observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && o.associated==3);
    retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && !o.associated && o.channel_fault==AUDIO_OK && o.ap[0].present==7);
    uint32_t t_epoch=s.native.epoch;uint64_t t_ready=s.open_timing.ready;
    observed=retired=0;now+=1000;method(&o,2,0);w.instant+=80;
    /* T receives the new indication before Host takes OPEN. Preserve this
     * epoch's accepted time while discarding the prior OPEN timing fields. */
    assert(ws63_service_channel_event(&s,2,WS63_LLCP_RX,34,&w,AUDIO_OK)==AUDIO_OK);
    assert(s.open_timing.epoch==o.request.epoch && s.open_timing.seen==5 &&
        s.open_timing.accepted==now && !s.open_timing.ready);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.native.epoch>t_epoch);
    observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.open_timing.seen==29 &&
        s.open_timing.ready>t_ready);
    retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && !o.associated);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* Queue time belongs to the accepted operation, not its first poll. */
    setup(&s,&o,0,3);method(&o,2,0);unsigned before=sends;now+=2000000;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.fault==AUDIO_E_TIMEOUT && s.needs_parent_close && sends==before && o.inflight);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT && !o.inflight && !o.associated);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* TX allocation failure retains native ownership until actual destruction. */
    setup(&s,&o,0,4);method(&o,2,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    assert(ws63_service_channel_event(&s,4,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;tx_result=AUDIO_E_RESOURCE;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_RESOURCE && s.native.owned && !o.associated && o.inflight);
    parent_alive=0;retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_E_RESOURCE && !s.native.owned && !o.inflight);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* Wrong profile cannot construct even after a valid-looking indication. */
    setup(&s,&o,1,5);method(&o,2,0);w=sent;w.first_period_us=20000;before=opens;
    assert(ws63_service_channel_event(&s,5,WS63_LLCP_RX,34,&w,AUDIO_OK)==AUDIO_OK);
    reject_result=AUDIO_E_NO_CREDIT;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && opens==before && !o.associated && !rejects && !s.needs_parent_close);
    reject_result=AUDIO_OK;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && rejects==1 && s.reject_sent && o.inflight);
    assert(ws63_service_channel_event(&s,5,WS63_LLCP_TX_ACK,3,NULL,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.needs_parent_close && o.inflight);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_UNSUPPORTED && !o.inflight);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* Cancellation while native admission is BUSY must not construct later. */
    setup(&s,&o,0,7);method(&o,2,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    assert(ws63_service_channel_event(&s,7,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    construct_blocked=1;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.native.state==WS63_CHANNEL_OPENING && !s.native.owned);
    now+=2000000;construct_blocked=0;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.native.stop_requested && !s.native.owned && o.inflight);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT && !o.inflight && !s.native.owned);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* Rejection backpressure expires against the accepted OPEN deadline. */
    setup(&s,&o,1,8);method(&o,2,0);w=sent;w.first_period_us=20000;
    assert(ws63_service_channel_event(&s,8,WS63_LLCP_RX,34,&w,AUDIO_OK)==AUDIO_OK);
    reject_result=AUDIO_E_NO_CREDIT;before=rejects;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && !s.needs_parent_close);
    now+=2000000;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.needs_parent_close && rejects==before);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_UNSUPPORTED && !o.inflight);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    setup(&s,&o,0,6);o.ap[0].format=audio_pcm_16k(20000);method(&o,2,12);assert(!o.queued);
    irq=1;assert(ws63_service_channel_poll(&s)==AUDIO_E_CONTEXT);irq=0;tid=16;assert(ws63_service_channel_poll(&s)==AUDIO_E_CONTEXT);tid=15;
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* STOP timeout cannot free an in-flight TX, clear its association or turn
     * a late native return into successful STOP. Retire on parent loss only. */
    setup(&s,&o,0,9);method(&o,2,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    assert(ws63_service_channel_event(&s,9,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
    audio_callbacks cb={.receive=receive,.sent=sent_pcm};
    assert(ws63_service_channel_media(&s,1,&cb)==AUDIO_OK);
    uint8_t start[3]={3,1,2},answer[6];uint16_t length=sizeof(answer);
    assert(!audio_as_owner_method(&o,9,17,0,start,3,answer,&length));
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && o.streaming==2);
    s.tx_startup_count=4;
    assert(ws63_service_channel_source_start(&s,1)==AUDIO_OK && o.streaming==3 && !s.tx_startup_count);
    uint8_t pcm[320]={0};
    for(unsigned i=1;i<=6;i++) {
        assert(ws63_service_channel_submit(&s,1,i,pcm,320,now+10000)==AUDIO_OK);
        tx_done=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
        assert(s.tx_startup_count==(i<4?i:4));
    }
    for(unsigned i=0;i<4;i++)assert(s.tx_startup[i].ticket==i+1 && s.tx_startup[i].generation==9 &&
        s.tx_startup[i].result==AUDIO_E_TIMEOUT && !s.tx_startup[i].raw_valid);
    assert(ws63_service_channel_source_start(&s,2)==AUDIO_E_STALE && s.tx_startup_count==4);
    assert(ws63_service_channel_submit(&s,1,7,pcm,320,now+10000)==AUDIO_OK);
    /* Modeled two-fragment partial SDU: cancellation must survive subsequent
     * TX STOP timeout/parent retirement without being counted twice. */
    assert(audio_periodic_stop(&s.rx)==AUDIO_OK);
    assert(audio_periodic_init(&s.rx,(audio_stream_handle){1,2},640,327,&cb)==AUDIO_OK);
    uint8_t part[327]={0};
    assert(audio_periodic_push(&s.rx,1,0,part,sizeof(part),now,now+20000)==AUDIO_OK);
    assert(s.rx.stats.used==1 && s.rx_epoch_active);
    method(&o,4,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    assert(s.tx_drain_held && drain_held && drain_started==1 && !drain_ended);
    assert(s.rx_drains_started==1 && s.rx_drains_ended==1 && !s.rx_drain_held);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.tx_drain_held);
    assert(s.rx_drains_started==1 && s.rx_drains_ended==1 && !s.rx_drain_held);
    assert(s.rx_totals.epochs==1 && s.rx_totals.accepted==1 && s.rx_totals.cancelled==1 && !s.rx_totals.delivered && !s.rx_epoch_active);
    now+=2000000;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.fault==AUDIO_E_TIMEOUT);
    assert(s.tx_drain_held && drain_held && !drain_ended);
    assert(o.inflight && o.associated==3 && o.streaming==3 && tx_live && tx_inflight);
    assert(ws63_service_channel_unbind(&s)==AUDIO_E_BUSY);
    retired=1;tx_done=1;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && o.inflight);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT && !o.inflight && !o.associated && !o.streaming);
    assert(o.completed_result==AUDIO_E_TIMEOUT && !tx_live && !s.rx.initialized);
    assert(!s.tx_drain_held && !drain_held && drain_started==drain_ended);
    assert(s.rx_totals.epochs==1 && s.rx_totals.cancelled==1 && s.rx_totals.high_water==1);
    /* Control abort can arrive after native retirement but before detach.
     * closing is a pending operation, while the fault/native state is history. */
    assert(ws63_service_channel_abort(&s,AUDIO_E_TIMEOUT)==AUDIO_E_TIMEOUT && s.closing);
    unsigned prior_state=s.native.state;
    s.native.build.retained=1;s.native.native_retired=0;
    assert(ws63_service_channel_unbind(&s)==AUDIO_E_BUSY && s.bound && s.closing);
    s.native.native_retired=1;s.native.polling=1;
    assert(ws63_service_channel_unbind(&s)==AUDIO_E_BUSY && s.bound && s.closing);
    s.native.polling=0;
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK && !s.bound && !s.closing &&
        s.fault==AUDIO_E_TIMEOUT && (unsigned)s.native.state==prior_state);
    radio_delivery();
    proposal_clock_order();
    open_failure_capture();
    stop_completion_deadline();
    rx_stop_fence();
    puts("Service consumer boundary models: real owner state, mocked native radio; no hardware claim");return 0;
}
