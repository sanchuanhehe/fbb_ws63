/* Same normal owner/proposal/OPEN and PCM helpers, now with the production
 * raw RX FIFO linked to the production service callback. No direct RX records.
 * Controller negotiation/TX/clock/security/EM allocator remain fixtures. */
#ifndef WS63_TEST_REAL_NATIVE_RX
#error This composition requires the actual native RX test linkage
#endif
#define main unused_direct_record_model
#include "test_body_periodic_channel.c"
#undef main
static ws63_native_rx_custody native_custody(void)
{
    ws63_native_rx_custody q;assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK);
    assert(!q.saturated && q.offered==q.freed+q.quarantined &&
        q.freed==q.copied+q.blocked+q.stale+q.invalid+q.full &&
        q.copied==q.copy_retired+q.used && q.copy_retired==q.delivered+q.copy_cancelled &&
        q.borrowed<=q.used && q.borrowed<=1 && q.active_bindings==q.binds-q.unbinds);return q;
}
static void stop_arrival(void)
{model_rx_feed(owned_body,current_group,sequence,0);}
int main(int argc,char **argv)
{
    assert(argc==2 || (argc==3 && !strcmp(argv[2],"entry")));unsigned early=(unsigned)(argc==3);
    unsigned created=0;audio_iob_service_timing timing=open_model_channel((unsigned)strtoul(argv[1],NULL,10),&created);
    assert(model_rx_live && native_rx && native_user==&channel);
    const audio_backend backend={.capabilities=AUDIO_BACKEND_REQUIRED|AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT,.tx_credits=2,
        .lock=lock,.unlock=unlock,.in_isr=interrupt,.now_us=clock_now,.request=request,.transmit=transmit};
    const audio_callbacks cb={.receive=app_rx,.consume=app_sink,.sent=app_sent};
    assert(audio_core_init(&core,&backend,&cb)==AUDIO_OK);
    for(audio_operation op=AUDIO_DISCOVER;op<=AUDIO_ENABLE;op=(audio_operation)(op+1))operation(op);
    /* Real native epoch0 capture, task callback; service state rejects it. */
    memset(owned_body,0,323);owned_body[1]=10;model_rx_feed(owned_body,5,5,0);
    assert(ws63_service_channel_poll(&channel)==AUDIO_OK && channel.prestart_rx==1 && !received);
    capture();audio_stream_handle old_stream={0};unsigned stopped_callbacks=0,head_rejected=0,duplicates=0;
    for(unsigned cycle=0;cycle<2;cycle++) {
        generation=cycle+1u;sequence=(uint16_t)(cycle?13:5);current_group=sequence;
        uint64_t group_begin=group5_begin+(current_group-5u)*10000u;now=group_begin-timing.reference_us-1000u;
#ifdef WS63_T_PREPARE_LEAD_US
        /* Reserve this group's T scratch with the normal arm margin. */
        if(role_now)now-=2000u;
#endif
        operation(AUDIO_START);const audio_callbacks bridge={.receive=media_rx,.sent=media_sent};
        assert(ws63_service_channel_media_context(&channel,generation,&bridge,&core)==AUDIO_OK);
        uint8_t start[]={AUDIO_AS_START,1,2},answer[6];uint16_t answer_length=sizeof(answer);
        assert(!audio_as_owner_method(&owner,owner.generation,17,0,start,sizeof(start),answer,&answer_length) && !answer[3]);
        assert(ws63_service_channel_poll(&channel)==AUDIO_OK && ws63_service_channel_source_start(&channel,generation)==AUDIO_OK &&
            rx_epoch==channel.rx_epoch && tx_opens==created+1u);
        audio_stream_handle tx,receive;assert(audio_get_streams(&core,&tx,&receive)==AUDIO_OK);
        if(cycle) {uint32_t stale_ticket=0;assert(audio_submit(&core,old_stream,pcm,320,now,&stale_ticket)==AUDIO_E_STALE);}
        uint64_t source_due=0,producer=0;assert(ws63_service_timing_origin(&channel.timing,0,3,owner.generation,&channel.native.wire,
            !role_now,channel.native.origin_group,&source_due,&producer)==AUDIO_OK && channel.timing.choice.counter==current_group);
        now=source_due+1000u;for(unsigned n=0;n<320;n++)pcm[n]=value(n);
#ifdef WS63_T_PREPARE_LEAD_US
        if(role_now) {
            assert(source_due+1500u==channel.timing.choice.after_us && now<channel.timing.choice.after_us);
            assert(ws63_service_timing_window_open(&channel.timing,owner.generation,generation,
                source_due,0,now)==-1 && !tx_inflight && core.stats.credits==2);
            now=channel.timing.source_budget.source_due_us;
        }
#endif
        uint32_t ticket=0;assert(audio_submit(&core,tx,pcm,320,now,&ticket)==AUDIO_OK && audio_poll(&core)==AUDIO_OK &&
            tx_inflight && submitted.target.counter==current_group && core.stats.credits==1);old_stream=tx;memset(pcm,0xd7,320);
        uint32_t airtime=0;const audio_iob_direction phy={.frame=AUDIO_WS63_FRAME,.bandwidth=AUDIO_WS63_BANDWIDTH,.pilot=AUDIO_WS63_PILOT,.pdu_max=327,.storage_bytes=327+AUDIO_WS63_MIC_BYTES};
        assert(audio_ws63_radio_airtime(NULL,&phy,&airtime)==AUDIO_OK);
        complete_us=group_begin+(role_now?0u:channel.native.wire.first_max_time*125u)+airtime+500u;now=complete_us;
        for(unsigned bad=0;bad<2;bad++) {
            uint32_t failed=channel.rx_push_failed;uint8_t malformed[323];memcpy(malformed,owned_body,323);if(bad)malformed[0]|=2;else malformed[2]=1;
            model_rx_feed(malformed,current_group,sequence,0);memset(malformed,0x7e,323);
            assert(ws63_service_channel_poll(&channel)==AUDIO_OK && received==cycle && !channel.rx.stats.used && !core.stats.rx_used && !channel.fault && channel.rx_push_failed==failed+1u);++head_rejected;
        }
        model_rx_feed(owned_body,current_group,sequence,0);
        if(early) {
            uint32_t runs=channel.rx_entry.runs;channel.parent_update_pending=1;
            assert(ws63_service_channel_poll_rx_entry(&channel)==AUDIO_OK && native_custody().used==1 && channel.rx_entry.runs==runs);
            channel.parent_update_pending=0;
            assert(ws63_service_channel_poll_rx_entry(&channel)==AUDIO_OK && channel.rx_entry.runs==runs+1u && !native_custody().used && received==cycle);
        } else assert(ws63_service_channel_poll(&channel)==AUDIO_OK);
        model_rx_feed(owned_body,current_group,sequence,0);
        assert((early?ws63_service_channel_poll_rx_entry(&channel):ws63_service_channel_poll(&channel))==AUDIO_OK);
        assert(channel.rx.stats.accepted==1 && !channel.rx.stats.delivered && channel.rx.stats.duplicates==1 && received==cycle && !native_custody().used);
        duplicates+=channel.rx.stats.duplicates;
        uint64_t due=0;assert(ws63_service_channel_next_delivery(&channel,generation,&due)==AUDIO_OK && due>now);
        /* Entry admits before target; bulk work may resume after it. The
         * original target/cutoff stay fixed and formal dispatch stays tasked. */
        now=due+(early?100u:0u);assert(ws63_service_channel_poll(&channel)==AUDIO_OK && audio_poll(&core)==AUDIO_OK && received==cycle+1u);
        play_us=complete_us+60000u;assert(core.next_playout==play_us && consumed==cycle);
        /* STOP already queued: one callback is rejected by the service. An
         * IRQ after native poll then races the actual pause/borrower fence. */
        model_rx_feed(owned_body,current_group,sequence,0);uint32_t stopped=channel.rx_stopped;
        operation(AUDIO_STOP);assert(core.state==AUDIO_STOPPING && stop_token);
        if(early) {uint32_t runs=channel.rx_entry.runs;
            assert(ws63_service_channel_poll_rx_entry(&channel)==AUDIO_OK && channel.rx_entry.runs==runs && native_custody().used==1);}
        model_rx_after_poll=stop_arrival;
        assert(ws63_service_channel_poll(&channel)==AUDIO_E_BUSY && channel.rx_stopped==stopped+1u && channel.rx_drain_held);
        ++stopped_callbacks;ws63_native_rx_custody held=native_custody();assert(held.used==1 && !held.borrowed);
        /* Already paused: free descriptor, publish no new copy. */
        model_rx_feed(owned_body,current_group,sequence,0);assert(native_custody().blocked==cycle+1u);
        assert(ws63_service_channel_poll(&channel)==AUDIO_E_BUSY && !native_custody().used && !channel.rx_drain_held &&
            native_custody().copy_cancelled==cycle+1u && !channel.fault && tx_inflight);
        now=play_us;assert(audio_poll(&core)==AUDIO_OK && consumed==cycle+1u && core.state==AUDIO_STOPPING);
        test_returns[0]=(ws63_native_tx_result){.generation=owner.generation,.source_generation=generation,
            .ticket=ticket,.length=323,.result=AUDIO_E_TX_UNCONFIRMED,.wire_counter=current_group,.targeted=1,
            .target_wire_counter=current_group,.generated_valid=1};test_return_count=1;test_return_cursor=0;tx_inflight=tx_done=0;
        assert(ws63_service_channel_poll(&channel)==AUDIO_OK && channel.ready && tx_live && tx_paused &&
            ws63_service_tx_quiet(&channel.tx_sdus)==AUDIO_OK);
        assert(audio_backend_complete(&core,stop_gen,stop_token,AUDIO_OK)==AUDIO_OK && audio_poll(&core)==AUDIO_OK &&
            core.state==AUDIO_READY && core.stats.credits==2 && sent_count==cycle+1u && !core.stats.rx_used);
    }
    method(&owner,AUDIO_AS_RELEASE,0);assert(ws63_service_channel_poll(&channel)==AUDIO_E_BUSY);
    retired=1;assert(ws63_service_channel_poll(&channel)==AUDIO_OK && !channel.ready && !tx_live && !model_rx_live && tx_opens==created+1u);
    operation(AUDIO_RELEASE);ws63_native_rx_custody q=native_custody();
    assert(q.offered==15 && q.freed==15 && q.copied==13 && q.delivered==11 && q.copy_retired==13 &&
        q.copy_cancelled==2 && q.blocked==2 && !q.used && !q.borrowed && q.binds==1 && q.unbinds==1 &&
        !q.active_bindings && model_rx_callbacks==11 && model_rx_notified==13 && model_rx_freed==15 &&
        stopped_callbacks==2 && head_rejected==4 && duplicates==2 && model_rx_registrations==1 && !core.stats.zero_filled && !core.stats.rx_used && !core.stats.tx_used);
    printf("NATIVE_BODY_SERVICE role=%u mic_query=%u formal=%u consumed=%u TX_UNCONFIRMED=%u offered=%u freed=%u copied=%u task_callbacks=%u cancelled=%u blocked=%u prestart=%u STOP_CALLBACK_REJECT=%u head_rejected=%u duplicates=%u paths=%u registrations=%u RX_QUIET=1 IRQ_app=0 clock=fixture\n",
        role_now,AUDIO_WS63_MIC_BYTES,received,consumed,sent_count,q.offered,q.freed,q.copied,q.delivered,q.copy_cancelled,q.blocked,
        channel.prestart_rx,stopped_callbacks,head_rejected,duplicates,tx_opens-created,model_rx_registrations);return 0;
}
