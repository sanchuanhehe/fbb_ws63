/* Actual native FIFO + BODY channel + public task callback + digital sink.
 * Controller, crypto state, clock, owned TX and retirement are fixtures. */
#define main retained_body_periodic_model
#include "test_body_periodic_channel.c"
#undef main
static unsigned callback_stop,slow_callback,ordinary_callback;
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
static unsigned urgent_count,held_play_count;
static void held_play_callback(void *u,const uint8_t *p,uint16_t n,uint16_t seq,uint64_t due,int missing)
{
    audio_context *c=u;
    assert(!locked && !irq && !missing && n==320 && seq==sequence && due==play_us && now==due);
    assert(c->polling && c->sink_borrowed);
    check(p);++held_play_count;
}
static void urgent_callback(void *u,const uint8_t *p,uint16_t n,uint16_t seq,uint64_t due,int missing)
{
    audio_context *c=u;
    assert(!locked && !irq && !missing && n==320 && seq==sequence && due==play_us && now==due);
    assert(c->polling && c->sink_borrowed && audio_poll(c)==AUDIO_E_CONTEXT);
    assert(audio_backend_consume_due(c,generation)==AUDIO_E_BUSY);
    check(p);++urgent_count;
    assert(audio_request(c,AUDIO_STOP,NULL)==AUDIO_OK);
}
static void verify_playout_order(unsigned tail)
{
    /* Clone a fully dispatched, authenticated fixture; no synthetic slot
     * can grant the late pass permission to play or to fill silence. */
    audio_context c=core;
    c.callbacks.consume=urgent_callback;c.callbacks.user=&c;
    uint64_t saved=now;
    urgent_count=0;
    now=play_us-1;
    assert(audio_backend_consume_due(&c,generation)==AUDIO_E_BUSY);
    now=play_us;
    irq=1;assert(audio_backend_consume_due(&c,generation)==AUDIO_E_CONTEXT);irq=0;
    assert(audio_backend_consume_due(&c,generation+1)==AUDIO_E_STALE);
    c.sync_notice_loss=1;assert(audio_backend_consume_due(&c,generation)==AUDIO_E_BUSY);c.sync_notice_loss=0;
    c.pending=1;assert(audio_backend_consume_due(&c,generation)==AUDIO_E_BUSY);c.pending=0;
    c.rebuffering=1;assert(audio_backend_consume_due(&c,generation)==AUDIO_E_BUSY);c.rebuffering=0;
    ++c.next_sequence;assert(audio_backend_consume_due(&c,generation)==AUDIO_E_BUSY);--c.next_sequence;
    now+=10000;assert(audio_backend_consume_due(&c,generation)==AUDIO_E_BUSY);
    assert(!c.polling && c.next_playout==play_us && !urgent_count && !c.stats.zero_filled);
    now=play_us;
    assert(audio_backend_consume_due(&c,generation)==AUDIO_OK);
    assert(c.state==AUDIO_STOPPING && !c.polling && !c.sink_borrowed && urgent_count==1);
    assert(c.next_playout==play_us+10000 && c.stats.rx_used==0 && !c.stats.zero_filled);
    assert(audio_backend_consume_due(&c,generation)==AUDIO_E_BUSY);
    /* The real channel can observe STOP after the consumer returns. It
     * must report BUSY to the claimant, while retaining the consumption. */
    c=core;c.callbacks.consume=urgent_callback;c.callbacks.user=&c;
    ws63_service_channel clone=channel;
    clone.media_context=&c;
    if(tail) {
        assert(ws63_service_channel_play_due(&clone,clone.generation,generation,1)==AUDIO_E_BUSY);
        assert(!clone.auth_play[0].checked && urgent_count==1);
        assert(ws63_service_channel_play_before_rearm(&clone,clone.generation,generation)==AUDIO_E_BUSY);
        assert(clone.tail_play[0].checked==1 && clone.tail_play[0].consumed==1 && !clone.tail_play[0].open);
    } else {
        assert(ws63_service_channel_play_due(&clone,clone.generation,generation,1)==AUDIO_E_BUSY);
        assert(clone.auth_play[0].checked==1 && clone.auth_play[0].consumed==1 && !clone.auth_play[0].open);
    }
    assert(c.state==AUDIO_STOPPING && !c.polling && !c.sink_borrowed && urgent_count==2);
    assert(clone.local_receive_closed && !clone.busy && !clone.early_play[0]);
    assert(!c.stats.zero_filled && !c.stats.rx_used && c.next_playout==play_us+10000u);
    if(!tail) {
        const uint32_t lead=AUDIO_WS63_PERIODIC_HOST_US+AUDIO_WS63_PERIODIC_CLOCK_US;
        /* Far-future held RX (> now + lead) permits AUTH and pre-PUBLIC due playout;
         * near-future held RX (<= now + lead) refuses both; due held RX (<= now)
         * permits pre-PUBLIC when sink deadline precedes RX dispatch. */
        c=core;c.callbacks.consume=held_play_callback;c.callbacks.user=&c;
        clone=channel;clone.media_context=&c;held_play_count=0;
        assert(audio_periodic_push_timed(&clone.rx,generation,(uint16_t)(sequence+1u),
            owned_body+3u,320,play_us+lead,play_us+lead+2000u)==AUDIO_OK);
        assert(ws63_service_channel_play_due(&clone,clone.generation,generation,1)==AUDIO_E_BUSY);
        assert(ws63_service_channel_play_due(&clone,clone.generation,generation,0)==AUDIO_E_BUSY);
        assert(!held_play_count && !clone.auth_play[0].checked && !clone.early_play[0]);

        c=core;c.callbacks.consume=held_play_callback;c.callbacks.user=&c;
        clone=channel;clone.media_context=&c;
        assert(audio_periodic_push_timed(&clone.rx,generation,(uint16_t)(sequence+1u),
            owned_body+3u,320,play_us+lead+1u,play_us+lead+2001u)==AUDIO_OK);
        assert(ws63_service_channel_play_due(&clone,clone.generation,generation,1)==AUDIO_OK);
        assert(held_play_count==1 && clone.auth_play[0].checked==1 &&
            clone.auth_play[0].consumed==1 && clone.auth_play[0].open==1 && clone.rx.stats.used==1);

        c=core;c.callbacks.consume=held_play_callback;c.callbacks.user=&c;
        clone=channel;clone.media_context=&c;
        now=play_us-1u;
        assert(audio_periodic_push_timed(&clone.rx,generation,(uint16_t)(sequence+1u),
            owned_body+3u,320,play_us,play_us+2000u)==AUDIO_OK);
        now=play_us;
        assert(ws63_service_channel_play_due(&clone,clone.generation,generation,1)==AUDIO_E_BUSY);
        assert(ws63_service_channel_play_due(&clone,clone.generation,generation,0)==AUDIO_OK);
        assert(held_play_count==2 && clone.early_play[0]==1 && clone.rx.stats.used==1);

        /* Post-channel before_public settles undispatched state == 1 RX slots and
         * completed state == 3 TX credits without weakening audio_core state == 2 guard. */
        c=core;c.callbacks.consume=held_play_callback;c.callbacks.user=&c;
        c.callbacks.receive=NULL;c.callbacks.sent=NULL;
        unsigned due_idx=AUDIO_RX_SLOTS,free_idx=AUDIO_RX_SLOTS;
        for(unsigned i=0;i<AUDIO_RX_SLOTS;i++) {
            if(c.rx[i].state==2 && c.rx[i].info.sequence==sequence)due_idx=i;
            else if(!c.rx[i].state && free_idx==AUDIO_RX_SLOTS)free_idx=i;
        }
        assert(due_idx<AUDIO_RX_SLOTS && free_idx<AUDIO_RX_SLOTS);
        c.rx[free_idx]=c.rx[due_idx];
        c.rx[free_idx].state=1;
        c.rx[free_idx].info.sequence=(uint16_t)(sequence+6u);
        c.rx[free_idx].info.delivery.target_us=now;
        c.rx[free_idx].info.delivery.deadline_us=now+2000u;
#ifdef AUDIO_RX_PENDING_MASK
        c.rx_pending|=(uint16_t)(1u<<free_idx);
#endif
        c.stats.rx_used++;
        c.tx[0]=(audio_tx_slot){.state=3,.generation=generation,.ticket=99u,.result=AUDIO_E_TX_UNCONFIRMED};
        c.stats.credits=1;
        clone=channel;clone.media_context=&c;
        assert(ws63_service_channel_play_due(&clone,clone.generation,generation,0)==AUDIO_E_BUSY);
        assert(ws63_service_channel_before_public(&clone,clone.generation)==AUDIO_OK);
        assert(c.rx[free_idx].state==2 && !c.tx[0].state && c.stats.credits==2);
        assert(ws63_service_channel_play_due(&clone,clone.generation,generation,0)==AUDIO_OK);
        assert(held_play_count==3 && clone.early_play[0]==1 && !c.rx[due_idx].state && c.stats.rx_used==1);
    }
    now=saved;
}
#endif

#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
#include "ws63_native_deadline.h"
static unsigned covered,covered_full,recovered,earlier_host_arm;
static uint64_t covered_due;
audio_result ws63_native_deadline_cover_rx(uint32_t stream_generation,uint64_t due,ws63_rx_wake_origin origin)
{
    ws63_native_rx_custody q;
    assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && !q.borrowed);
    assert(!irq && channel.busy && !core.polling && stream_generation==generation && now<due);
    if(origin==WS63_RX_WAKE_ENTRY || origin==WS63_RX_WAKE_FULL_POLL) {
        if(origin==WS63_RX_WAKE_FULL_POLL)++covered_full;
        ++covered;
    } else {
        assert(origin==WS63_RX_WAKE_RETRY);
        if(!earlier_host_arm)++recovered;
    }
    covered_due=due;
    return earlier_host_arm?AUDIO_E_BUSY:AUDIO_OK;
}
#endif
#ifdef WS63_TURN_RX_GAP
static ws63_service_timing start_axis;
static ws63_turn_callback returned;
static void capture_gap_axis(void)
{
    /* Consistent fresh task-clock pair on the fixture's original axis.
     * Retain the same real origin search used by the service. */
    rx_task_sample.before_us+=10000u;rx_task_sample.after_us+=10000u;
    rx_task_sample.local_tick=(rx_task_sample.local_tick+80u)&AUDIO_RADIO_MASK;
    rx_task_sample.remote.coarse=(rx_task_sample.remote.coarse+80u)&AUDIO_RADIO_MASK;
    start_axis=channel.timing;
    uint64_t origin=0,producer=0;
    assert(ws63_service_timing_origin(&start_axis,channel.acb,channel.native.handle,channel.generation,
        &channel.native.wire,!role_now,channel.native.origin_group,&origin,&producer)==AUDIO_OK);
    assert(start_axis.turn.first_pdu==current_group+1u && start_axis.turn.stream==generation);
}
static void reserve_after_rx(void)
{
    const uint64_t saved=now;
    ws63_service_channel c=channel;
    audio_context sink=core;c.media_context=&sink;
    ws63_service_timing *t=&c.timing;
    t->turn=start_axis.turn;
    ws63_turn_edge *post=&t->turn.rows[0].edge[1];
    now=t->turn.prepare_us+400u;
    assert(!ws63_service_timing_turn(t,c.generation,generation,t->turn.prepare_us,0,now));
    assert(t->turn.decision==TURN_EARLY && !t->turn.ticket);
    assert(!ws63_service_channel_reserve_gap(&c,0,now,post-1,&returned));
    assert(!ws63_service_channel_reserve_gap(&c,0,now,post,NULL));
    if(role_now || callback_stop) {
        assert(!ws63_service_channel_reserve_gap(&c,0,now,post,&returned));
        now=saved;return;
    }
    assert(returned.callback && returned.target==c.rx_order.due_us && returned.sequence==current_group);
    assert(ws63_service_channel_reserve_gap(&c,0,now,post,&returned));
    assert(t->turn.expected==current_group+1u && !t->turn.ticket && !t->turn.ordinal);
    for(unsigned i=0;i<24;i++) {
        ws63_service_channel v=c;
        audio_context b=sink;v.media_context=&b;
        ws63_turn_callback cb=returned;
        switch(i) {
            case 0:++v.rx_order.epoch;break;
            case 1:++v.rx_order.native_epoch;break;
            case 2:++v.native.origin_group;break;
            case 3:--v.rx_order.group;break;
            case 4:++v.rx.highest;break;
            case 5:++v.rx.stats.used;break;
            case 6:v.rx.causes.dispatch_valid=0;break;
            case 7:v.local_receive_closed=1;break;
            case 8:v.parent_update_pending=1;break;
            case 9:v.role=1;break;
            case 10:b.have_playout=0;break;
            case 11:b.next_playout=now+3750u+2250u;break;
            case 12:v.timing.turn.first_rx_us+=251u;break;
            case 13:v.timing.turn.ticket=42;break;
            case 14:v.rx_order.observed_us=now-10001u;break;
            case 15:assert(audio_request_stop(&b,AUDIO_STOP_DRAIN)==AUDIO_OK);break;
            case 16:cb.callback=0;break;
            case 17:++cb.sequence;break;
            case 18:++cb.target;break;
            case 19:++cb.epoch;break;
            case 20:++cb.stream;break;
            case 21:cb.earliest=cb.target-251u;break;
            case 22:v.timing.turn.first_pdu=(UINT64_C(1)<<39)-1u;
                v.rx_order.group=v.rx.highest=v.timing.turn.first_pdu-1u;cb.sequence=(uint16_t)v.rx.highest;break;
            case 23:v.rx.completed=0;break;
        }
        v.timing.turn.expected=123;
        assert(!ws63_service_channel_reserve_gap(&v,0,now,&v.timing.turn.rows[0].edge[1],&cb));
        assert(v.timing.turn.expected==123 && !v.timing.turn.ordinal);
        if(i==3 || i==4 || i==11 || i==14 || i==17) {
            unsigned reason=i==3?GAP_NEIGHBOR:i==4?GAP_HELD:i==11?GAP_SLACK:i==14?GAP_AGE:GAP_DELIVERY;
            assert(v.timing.turn.rows[0].gap_blocked[reason]==c.timing.turn.rows[0].gap_blocked[reason]+1u);
        }
    }
    sink.next_playout=now+3750u+2251u;
    assert(ws63_service_channel_reserve_gap(&c,0,now,post,&returned));
    sink.next_playout=core.next_playout;
    /* A 1us earlier lower bound wins even when START is still early.
     * Inclusive cutoff is legal; one microsecond later must reject. */
    ws63_turn_callback earlier=returned;
    --earlier.earliest;
    now=t->turn.through_us-3751u;
    assert(ws63_service_channel_reserve_gap(&c,0,now,post,&earlier));
    ++now;
    assert(!ws63_service_channel_reserve_gap(&c,0,now-1u,post,&earlier));
    assert(ws63_service_timing_turn(t,c.generation,generation,t->turn.prepare_us,0,now));
    assert(!ws63_service_channel_reserve_gap(&c,0,now,post,&returned));
    now=saved;
}
#endif
static void task_rx(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    app_rx(u,h,p,i);
#ifdef WS63_TURN_RX_GAP
    ws63_turn_received(&returned,channel.generation,h,i,now);
#endif
    if(ordinary_callback)assert(!channel.body_task_service.running);
    else assert(ws63_service_channel_body_task_service(&channel,0)==AUDIO_E_CONTEXT);
    if(slow_callback)now+=3000; /* bounded adversarial task callback, not a clock calibration */
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    if(callback_stop)channel.rx_cover_pending=1; /* test STOP with already deferred timer work */
#endif
    if(callback_stop)assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
}
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
static void llcp_receive(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    (void)u;
    audio_result r=audio_backend_receive(&core,h,p,i);
    assert(i->status==AUDIO_RX_VALID?r==AUDIO_OK:r==AUDIO_E_DATA);
}

static void after_llcp_case(audio_iob_service_timing t,int checkpoint)
{
    generation=1;current_group=5;sequence=5;now=group5_begin-t.reference_us-1000u;
    operation(AUDIO_START);
    const audio_callbacks bridge={.receive=llcp_receive,.sent=media_sent};
    assert(ws63_service_channel_media_context(&channel,generation,&bridge,&core)==AUDIO_OK);
    uint8_t start[]={AUDIO_AS_START,1,2},answer[6];
    uint16_t length=sizeof(answer);
    assert(audio_as_owner_method(&owner,owner.generation,17,0,start,sizeof(start),answer,&length)==AUDIO_OK && !answer[3]);
    assert(ws63_service_channel_poll(&channel)==AUDIO_OK && ws63_service_channel_source_start(&channel,generation)==AUDIO_OK);

    if(checkpoint==8) {
        /* Model an installed change one tick from the original schedule.
         * This fixture exercises ordering, not over-air negotiation. */
        channel.native.origin_group=4;
        channel.native.wire.instant=(channel.native.wire.instant+4u*channel.native.wire.group_interval+1u)&AUDIO_RADIO_MASK;
    }
    audio_iob_periodic_identity id;
    assert(audio_iob_periodic_identify_at(&channel.native.wire,role_now?1u:0u,0,
        channel.native.origin_group,current_group,0,&id)==AUDIO_OK);
    ws63_service_timing projection=channel.timing;
    assert(ws63_service_timing_project(&projection,channel.acb,channel.generation,id.delivery)==AUDIO_OK);
    uint64_t due=projection.projected.latest_us;
    assert(due>now+1800u);

    /* The root RX entry has already run. Publication occurs during the
     * modeled control interval, about 1.8 ms before the protocol target. */
    now=due-2000u;
    assert(ws63_service_channel_body_task_service(&channel,0)==AUDIO_OK);
    unsigned rx_runs=channel.rx_entry.runs;
    assert(ws63_service_channel_poll_rx_after_llcp(&channel)==AUDIO_OK && channel.rx_entry.runs==rx_runs);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    unsigned arm=checkpoint==8?1u:checkpoint>5?(unsigned)(checkpoint-5):0;
    if(checkpoint>=4) {
        /* Normal channel drained the old FIFO before this IRQ. */
        assert(ws63_service_channel_poll(&channel)==AUDIO_OK);
        assert(ws63_service_channel_rx_checkpoint(&channel,channel.generation,arm)==AUDIO_OK);
        assert(!channel.ingress[0][arm].count.ready && channel.rx_entry.runs==rx_runs);
    }
#endif
    memset(owned_body,0,3);owned_body[1]=10;
    for(unsigned i=0;i<320;i++)owned_body[i+3u]=value(i);
    now=due-1800u;
#ifdef WS63_TURN_RX_GAP
    if(checkpoint==6)capture_gap_axis();
#endif
    model_rx_feed(owned_body,current_group,sequence,0);
    assert(ws63_native_iob_rx_head_matches(channel.native.handle,channel.generation,channel.rx_epoch));
    assert(!ws63_native_iob_rx_head_matches((uint16_t)(channel.native.handle+1u),channel.generation,channel.rx_epoch) &&
        !ws63_native_iob_rx_head_matches(channel.native.handle,channel.generation+1u,channel.rx_epoch) &&
        !ws63_native_iob_rx_head_matches(channel.native.handle,channel.generation,channel.rx_epoch+1u));

    rx_task_delay=360u; /* injected projection wall time, not CPU or hardware evidence */
    if(checkpoint) {
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        const unsigned pending=0;
#else
        const unsigned pending=1;
#endif
        if(pending)model_rx_feed(owned_body,current_group,sequence,0);
        now=due-450u;complete_us=now+rx_task_delay;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        if(checkpoint>=4) {
            uint32_t active_parent=channel.generation;
            assert(ws63_service_channel_rx_checkpoint(&channel,active_parent,3)==AUDIO_E_ARGUMENT);
            irq=1;assert(ws63_service_channel_rx_checkpoint(&channel,active_parent,arm)==AUDIO_E_CONTEXT);irq=0;
            tid=77;assert(ws63_service_channel_rx_checkpoint(&channel,active_parent,arm)==AUDIO_E_CONTEXT);tid=15;
            channel.busy=1;assert(ws63_service_channel_rx_checkpoint(&channel,active_parent,arm)==AUDIO_E_CONTEXT);
            channel.busy=0;
            assert(ws63_service_channel_rx_checkpoint(&channel,active_parent+1,arm)==AUDIO_E_STALE);
            ++channel.rx_epoch;
            assert(ws63_service_channel_rx_checkpoint(&channel,active_parent,arm)==AUDIO_OK);
            --channel.rx_epoch;
            core.have_playout=1;core.next_playout=now;
            assert(ws63_service_channel_rx_checkpoint(&channel,active_parent,arm)==AUDIO_OK);
            uint64_t hint=0,queued=0;
            assert(ws63_native_iob_rx_head_counter(channel.native.handle,active_parent,channel.rx_epoch,&hint,&queued) &&
                hint==current_group);
#ifdef WS63_RX_NOTIFY_STAGE
            assert(queued && queued<=now);
#endif
            uint64_t sentinel=UINT64_MAX;
            assert(!ws63_native_iob_rx_head_counter(channel.native.handle,active_parent+1u,channel.rx_epoch,&hint,&sentinel)
                && hint==current_group && sentinel==UINT64_MAX);
            /* Equal latest start: retain the existing play handoff. Pull
             * the admission hint earlier by 1 us and ingress wins instead. */
            core.next_playout=now+AUDIO_WS63_PERIODIC_CONSUME_US;
            channel.timing.turn.parent=active_parent;channel.timing.turn.stream=generation;
            channel.timing.turn.anchor_pdu=channel.timing.turn.first_pdu=current_group-1u;
            channel.timing.turn.anchor_group=channel.native.origin_group;
            channel.timing.turn.anchor_tick=channel.native.wire.instant;
            channel.timing.turn.period_us=10000;
            /* No valid anchor, or no remaining admission interval. */
            channel.timing.turn.first_rx_us=0;
            assert(ws63_service_channel_rx_checkpoint(&channel,active_parent,arm)==AUDIO_OK && channel.rx_entry.runs==rx_runs);
            channel.timing.turn.first_rx_us=now-10000u;
            assert(ws63_service_channel_rx_checkpoint(&channel,active_parent,arm)==AUDIO_OK && channel.rx_entry.runs==rx_runs);
            channel.timing.turn.first_rx_us=now+AUDIO_WS63_PERIODIC_HOST_US+AUDIO_WS63_PERIODIC_CLOCK_US+1u-10000u;
            assert(ws63_service_channel_rx_checkpoint(&channel,active_parent,arm)==AUDIO_OK && channel.rx_entry.runs==rx_runs);
            --channel.timing.turn.first_rx_us;
            if(checkpoint==8) {
                channel.timing.turn.anchor_group=0;
                channel.timing.turn.anchor_tick=(channel.native.wire.instant-
                    4u*channel.native.wire.group_interval-1u)&AUDIO_RADIO_MASK;
                struct ws63_rx_order_point a={.group=4,.origin=4,.due_us=due-10000u,
                    .observed_us=due-11000u,.stream=generation,.parent=active_parent,
                    .epoch=channel.rx_epoch,.native_epoch=channel.native.epoch,
                    .instant=channel.native.wire.instant,.period_us=10000u};
                for(unsigned j=0;j<12;++j) {
                    struct ws63_rx_order_point v=a;
                    switch(j) {
                        case 0:v=channel.rx_order;break;
                        case 1:++v.stream;break;
                        case 2:++v.parent;break;
                        case 3:++v.epoch;break;
                        case 4:++v.native_epoch;break;
                        case 5:--v.instant;break;
                        case 6:--v.origin;break;
                        case 7:--v.group;break;
                        case 8:++v.group;break;
                        case 9:v.observed_us=now+1;break;
                        case 10:v.due_us=now-10000u;break;
                        default:++v.period_us;break;
                    }
                    channel.rx_order=v;
                    assert(ws63_service_channel_rx_checkpoint(&channel,active_parent,arm)==AUDIO_OK &&
                        channel.rx_entry.runs==rx_runs && !channel.ingress[0][arm].adjacent);
                }
                channel.rx_order=a;
            }
            channel.parent_update_pending=1;
            assert(ws63_service_channel_rx_checkpoint(&channel,active_parent,arm)==AUDIO_OK && channel.rx_entry.runs==rx_runs);
            channel.parent_update_pending=0;
            assert(ws63_native_iob_rx_head_matches(channel.native.handle,active_parent,channel.rx_epoch));
#if defined(WS63_AUDIO_PCM_PRE_TX_INGRESS) && !defined(WS63_TURN_OLD_AXIS)
            if(checkpoint==4) {
                ws63_service_timing saved_timing=channel.timing;
                channel.timing.source_generation=generation;
                channel.timing.turn.used=1;
                channel.timing.turn.parent=active_parent;
                channel.timing.turn.stream=generation;
                channel.timing.turn.first_pdu=current_group;
                channel.timing.turn.anchor_pdu=current_group+1u;
                channel.timing.turn.anchor_group=channel.native.origin_group;
                channel.timing.turn.anchor_tick=channel.native.wire.instant;
                channel.timing.turn.period_us=10000u;
                channel.timing.turn.prepare_us=now-300u;
                channel.timing.turn.after_us=now+10000u-500u;
                channel.timing.turn.through_us=now+10000u+2000u;
                channel.timing.turn.first_rx_us=now+15000u;
                core.tx[0].state=1;
                core.tx[0].generation=generation;
                uint32_t pre_gated=channel.pre_tx_ingress.gated;
                assert(ws63_service_channel_poll_rx_pre_tx(&channel,generation)==AUDIO_OK);
                assert(channel.pre_tx_ingress.gated==pre_gated+1u && channel.rx_entry.runs==rx_runs);
                assert(ws63_native_iob_rx_head_matches(channel.native.handle,active_parent,channel.rx_epoch));
                core.tx[0].state=0;
                core.tx[0].generation=0;
                channel.timing=saved_timing;
            }
#endif
#ifndef WS63_TURN_OLD_AXIS
            core.next_playout=now-(10000u-AUDIO_WS63_PERIODIC_HOST_US-AUDIO_WS63_PERIODIC_CLOCK_US-AUDIO_WS63_PERIODIC_CONSUME_US);
            assert(ws63_service_channel_rx_checkpoint(&channel,active_parent,arm)==AUDIO_OK &&
                channel.rx_entry.runs==rx_runs);
            core.next_playout=now-(10000u-AUDIO_WS63_PERIODIC_HOST_US-AUDIO_WS63_PERIODIC_CLOCK_US-AUDIO_WS63_PERIODIC_CONSUME_US)+1u;
#endif
            assert(ws63_service_channel_rx_checkpoint(&channel,active_parent,arm)==AUDIO_OK && now==complete_us);
            if(checkpoint==8) {
                assert(channel.ingress[0][arm].adjacent==1 && channel.rx_order.group==current_group &&
                    channel.rx_order.due_us==due && channel.timing.turn.anchor_group==0);
            }
            core.have_playout=0;core.next_playout=0;
            assert(!received && channel.rx.stats.used==1 && channel.ingress[0][arm].count.runs==1 &&
                channel.ingress[0][arm].count.accepted==1 && !channel.rx_after_llcp.runs);
        } else
#endif
        {
            irq=1;assert(ws63_service_channel_poll_rx_after_llcp(&channel)==AUDIO_E_CONTEXT);irq=0;
            tid=77;assert(ws63_service_channel_poll_rx_after_llcp(&channel)==AUDIO_E_CONTEXT);tid=15;
            channel.parent_update_pending=1;
            assert(ws63_service_channel_poll_rx_after_llcp(&channel)==AUDIO_OK && channel.rx_entry.runs==rx_runs);
            channel.parent_update_pending=0;
            assert(ws63_service_channel_poll_rx_after_llcp(&channel)==AUDIO_OK && now==complete_us &&
                !received && channel.rx.stats.used==1 && channel.rx_after_llcp.runs==1 && channel.rx_after_llcp.accepted==1);
        }
        ws63_native_rx_custody q;
        assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && q.used==pending && !q.borrowed);
        rx_task_delay=0;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        /* The held SDU is no longer in the FIFO. A ready source must not
         * overtake it at the LLCP checkpoint, or cause repeat delivery. */
        now=due-1u;
        assert(ws63_service_channel_poll_rx_after_llcp(&channel)==AUDIO_OK && !received);
        now=due;
        channel.parent_update_pending=1;
        assert(ws63_service_channel_poll_rx_after_llcp(&channel)==AUDIO_OK && !received);
        channel.parent_update_pending=0;
        unsigned before=channel.rx_entry.runs;
        if(checkpoint==2)now=due+1999u;
        if(checkpoint==3)now=due+2000u;
        unsigned valid=checkpoint!=3;
        if(arm) {
            assert(ws63_service_channel_rx_checkpoint(&channel,channel.generation,arm)==AUDIO_OK && !received);
            const struct ws63_ingress_pass *p=&channel.ingress[0][arm];
            assert(p->count.checks==p->empty+p->held+p->play+p->invalid+p->count.ready);
            assert(p->count.accepted==1 && !p->late && p->play && p->empty && !p->count.errors);
        }
        if(checkpoint==5) {
            core.have_playout=1;core.next_playout=now;
            assert(ws63_service_channel_rx_checkpoint(&channel,channel.generation,arm)==AUDIO_OK && !received);
            core.next_playout=0;core.have_playout=0;
            assert(ws63_service_channel_rx_checkpoint(&channel,channel.generation,arm)==AUDIO_OK && received==valid);
        } else if(arm==1) {
            assert(ws63_service_channel_after_public(&channel,channel.generation+1)==AUDIO_E_STALE);
            channel.parent_update_pending=1;
            assert(ws63_service_channel_after_public(&channel,channel.generation)==AUDIO_OK && !received);
            channel.parent_update_pending=0;
            assert(ws63_service_channel_after_public(&channel,channel.generation)==AUDIO_OK && received==valid);
            assert(channel.after_public[0].due==1 && channel.after_public[0].delivered==1);
        } else assert(ws63_service_channel_poll_rx_after_llcp(&channel)==AUDIO_OK && received==valid);
        assert(ws63_service_channel_poll_rx_after_llcp(&channel)==AUDIO_OK && received==valid &&
            channel.rx_entry.runs==before && !channel.body_task_service.running);
#ifdef WS63_TURN_RX_GAP
        if(checkpoint==6)reserve_after_rx();
#endif
        assert(channel.reserved_rx.advanced==(checkpoint!=5 && arm!=1) && channel.reserved_rx.late==!valid &&
            !channel.rx_entry.saturated && channel.rx.timing.late==!valid);
#else
        now=due;
        assert(ws63_service_channel_body_held_rx(&channel,generation)==AUDIO_OK && received==1);
#endif
        assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && q.used==pending && !q.borrowed);
        if(callback_stop) {
            assert(core.state==AUDIO_STOPPING && channel.local_receive_closed);
            assert(ws63_service_channel_poll_rx_after_llcp(&channel)==AUDIO_OK);
            assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && q.used==pending && !q.borrowed);
        }
    } else {
        now=due+44u;
        assert(ws63_service_channel_poll(&channel)==AUDIO_OK && !received && !channel.rx.stats.used &&
            channel.rx.timing.rejected_late==1);
        rx_task_delay=0;
    }
    if(core.state!=AUDIO_STOPPING)operation(AUDIO_STOP);
    else assert(audio_poll(&core)==AUDIO_OK);
    assert(stop_token && ws63_service_channel_poll(&channel)==AUDIO_OK);
    if(checkpoint && checkpoint!=3) {
        play_us=complete_us+60000u;now=play_us;
        assert(audio_poll(&core)==AUDIO_OK && consumed==1);
    }
    assert(audio_backend_complete(&core,stop_gen,stop_token,AUDIO_OK)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(core.state==AUDIO_READY && core.stats.credits==2);
    method(&owner,AUDIO_AS_RELEASE,0);assert(ws63_service_channel_poll(&channel)==AUDIO_E_BUSY);
    retired=1;assert(ws63_service_channel_poll(&channel)==AUDIO_OK);operation(AUDIO_RELEASE);
    ws63_native_rx_custody q;
    assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && !q.used && !q.borrowed && !q.active_bindings &&
        q.offered==q.freed && q.copied==q.copy_retired && !core.stats.rx_used && !core.stats.tx_used);
}
#endif
int main(int argc,char **argv)
{
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
    int mode=argc==4 && !strcmp(argv[3],"llcp");
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    if(argc==4 && !strcmp(argv[3],"on-time"))mode=2;
    if(argc==4 && !strcmp(argv[3],"cutoff"))mode=3;
    if(argc==4 && !strcmp(argv[3],"before-public"))mode=4;
    if(argc==4 && !strcmp(argv[3],"dispatch-public"))mode=5;
    if(argc==4 && !strcmp(argv[3],"after-public"))mode=6;
    if(argc==4 && !strcmp(argv[3],"after-source"))mode=7;
    if(argc==4 && !strcmp(argv[3],"adjacent"))mode=8;
#endif
    int llcp=argc==4 && (mode || !strcmp(argv[3],"llcp-baseline"));
    assert(argc==3 || (argc==4 && (!strcmp(argv[3],"tail") || llcp)));
    unsigned tail=argc==4 && !llcp;
#else
    assert(argc==3 || (argc==4 && !strcmp(argv[3],"tail")));
    unsigned tail=argc==4;
#endif
#else
    assert(argc==3);
#endif
    unsigned role=(unsigned)strtoul(argv[1],NULL,10),created=0;
    unsigned expected_service_errors=0;
    callback_stop=(unsigned)strtoul(argv[2],NULL,10);assert(callback_stop<=1);
    audio_iob_service_timing t=open_model_channel(role,&created);capture();
    const audio_backend b={.capabilities=AUDIO_BACKEND_REQUIRED|AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT,
        .tx_credits=2,.lock=lock,.unlock=unlock,.in_isr=interrupt,.now_us=clock_now,.request=request,.transmit=transmit};
    const audio_callbacks cb={.receive=task_rx,.consume=app_sink,.sent=app_sent};
    assert(audio_core_init(&core,&b,&cb)==AUDIO_OK);
    for(audio_operation op=AUDIO_DISCOVER;op<=AUDIO_ENABLE;op=(audio_operation)(op+1))operation(op);
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
    if(llcp) {
        after_llcp_case(t,mode);
        return 0;
    }
#endif
    assert(ws63_service_channel_body_task_service(&channel,0)==AUDIO_OK && !received);
    for(unsigned cycle=0;cycle<2;cycle++) {
        generation=cycle+1u;sequence=(uint16_t)(cycle?13:5);current_group=sequence;
        uint64_t begin=group5_begin+(current_group-5u)*10000u;now=begin-t.reference_us-1000u;
        operation(AUDIO_START);const audio_callbacks bridge={.receive=media_rx,.sent=media_sent};
        assert(ws63_service_channel_media_context(&channel,generation,&bridge,&core)==AUDIO_OK);
        uint8_t start[]={AUDIO_AS_START,1,2},answer[6];uint16_t len=sizeof(answer);
        assert(!audio_as_owner_method(&owner,owner.generation,17,0,start,sizeof(start),answer,&len) && !answer[3]);
        assert(ws63_service_channel_poll(&channel)==AUDIO_OK && ws63_service_channel_source_start(&channel,generation)==AUDIO_OK);
        assert(tx_opens==created+1u); /* STOP/START reused the actual modeled data path */
        /* Match the negotiated direction. A fixed GFSK airtime puts both
         * copies past r1 when this test selects the shorter PSK4M anchor. */
        const audio_iob_wire *wire=&channel.native.wire;
        const audio_iob_direction phy={.frame=AUDIO_WS63_FRAME,.bandwidth=AUDIO_WS63_BANDWIDTH,
            .pilot=AUDIO_WS63_PILOT,.pdu_max=327,.storage_bytes=327+AUDIO_WS63_MIC_BYTES};
        assert(phy.frame==(role_now?wire->first_frame:wire->second_frame) &&
            phy.bandwidth==(role_now?wire->first_bw:wire->second_bw) &&
            phy.pilot==(role_now?wire->first_pilot:wire->second_pilot) &&
            phy.pdu_max==(role_now?wire->first_pdu:wire->second_pdu));
        uint32_t airtime=0;
        assert(audio_ws63_radio_airtime(NULL,&phy,&airtime)==AUDIO_OK);
        complete_us=begin+(role_now?0u:channel.native.wire.first_max_time*125u)+airtime+500u;now=complete_us;
        memset(owned_body,0,3);owned_body[1]=10;for(unsigned i=0;i<320;i++)owned_body[i+3u]=value(i);
        model_rx_feed(owned_body,current_group,sequence,0);model_rx_feed(owned_body,current_group,sequence,0);
        ws63_native_rx_custody q;assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && q.used==2);
        uint32_t calls=channel.body_task_service.calls[0];
        irq=1;assert(ws63_service_channel_body_task_service(&channel,0)==AUDIO_E_CONTEXT);irq=0;
        tid=77;assert(ws63_service_channel_body_task_service(&channel,0)==AUDIO_E_CONTEXT);tid=15;
        assert(ws63_service_channel_body_task_service(&channel,WS63_BODY_SERVICE_BOUNDARIES)==AUDIO_E_ARGUMENT && channel.body_task_service.calls[0]==calls);
#ifdef WS63_AUDIO_PCM_BODY_CONTROL_SERVICE
        /* Neither mid-control boundary is a second native receive entry. Even
         * with two valid FIFO records present they can only service held SDU. */
        uint32_t guard_checks=channel.due_priority.checks;
        assert(ws63_service_channel_body_task_service(&channel,2)==AUDIO_OK && received==cycle);
        assert(ws63_service_channel_body_task_service(&channel,3)==AUDIO_OK && received==cycle);
        assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && q.used==2);
        assert(channel.due_priority.checks==guard_checks && channel.body_task_service.ready_empty>=2);
        if(!cycle) {
            channel.rx.busy=1;
            assert(ws63_service_channel_body_task_service(&channel,2)==AUDIO_E_CONTEXT);
            channel.rx.busy=0;++expected_service_errors;
            assert(!channel.body_task_service.running && channel.due_priority.checks==guard_checks);
        }
#endif
        channel.parent_update_pending=1;assert(ws63_service_channel_body_task_service(&channel,0)==AUDIO_OK);
        assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && q.used==2);channel.parent_update_pending=0;
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        earlier_host_arm=1;
        if(cycle) {
            /* The next copies arrive after the bounded entry checkpoint.
             * The ordinary channel pass must cover the freshly held SDU
             * before it returns to the remaining Host work. */
            assert(ws63_service_channel_poll(&channel)==AUDIO_OK && received==cycle);
            assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && !q.used && !q.borrowed);
            assert(covered==2 && covered_full==1 && covered_due>now && !core.stats.rx_used);
        } else
#endif
        {
#ifdef WS63_AUDIO_PCM_PRE_TX_INGRESS
            core.polling=1;assert(ws63_service_channel_poll_rx_pre_tx(&channel,generation)==AUDIO_E_CONTEXT);core.polling=0;
            irq=1;assert(ws63_service_channel_poll_rx_pre_tx(&channel,generation)==AUDIO_E_CONTEXT);irq=0;
            tid=77;assert(ws63_service_channel_poll_rx_pre_tx(&channel,generation)==AUDIO_E_CONTEXT);tid=15;
            assert(ws63_service_channel_poll_rx_pre_tx(&channel,generation+1u)==AUDIO_E_STALE);
            assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && q.used==2);
            channel.parent_update_pending=1;assert(ws63_service_channel_poll_rx_pre_tx(&channel,generation)==AUDIO_OK);
            assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && q.used==2);channel.parent_update_pending=0;
            assert(ws63_service_channel_poll_rx_pre_tx(&channel,generation)==AUDIO_OK && received==cycle && !core.stats.rx_used);
#else
            assert(ws63_service_channel_body_task_service(&channel,0)==AUDIO_OK && received==cycle);
#endif
            assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && q.used==1); /* exactly one record */
        }
#ifdef WS63_AUDIO_PCM_BODY_CONTROL_SERVICE
        assert(ws63_service_channel_body_task_service(&channel,2)==AUDIO_OK && received==cycle);
        assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && q.used==1);
        if(!cycle) {
            uint64_t good_now=now;now=0;
            assert(ws63_service_channel_body_task_service(&channel,3)==AUDIO_E_DATA);
            now=good_now;++expected_service_errors;
            assert(!channel.body_task_service.running && channel.body_task_service.ready_errors==expected_service_errors);
        }
#endif
        assert(ws63_service_channel_body_task_service(&channel,1)==AUDIO_OK && received==cycle);
        assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && !q.used && channel.rx.stats.duplicates==1);
        uint64_t due=0;assert(ws63_service_channel_next_delivery(&channel,generation,&due)==AUDIO_OK);
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        assert(covered==cycle+1u && covered_due==due);
#endif
        now=due-1;
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        /* The earlier Host timer has fired, with no new native record. The
         * next guarded checkpoint must cover the frame we already own. */
        earlier_host_arm=0;
        if(cycle)assert(ws63_service_channel_poll(&channel)==AUDIO_OK && received==cycle);
        else assert(ws63_service_channel_body_task_service(&channel,0)==AUDIO_OK && received==cycle);
        assert(recovered==cycle+1 && covered_due==due && !channel.rx_cover_pending);
#else
        assert(ws63_service_channel_body_task_service(&channel,0)==AUDIO_OK && received==cycle);
#endif
#ifdef WS63_AUDIO_PCM_BODY_CONTROL_SERVICE
        guard_checks=channel.due_priority.checks;
        assert(ws63_service_channel_body_task_service(&channel,3)==AUDIO_OK && received==cycle);
        assert(channel.due_priority.checks==guard_checks && channel.body_task_service.ready_future>0);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        /* An already held successor did not acquire separate coverage while
         * the first target was the earliest RX slot. Seed it at the timed
         * assembler boundary using the same bytes and the next absolute slot. */
        uint64_t successor_due=due+10000u;
        if(cycle) {
            assert(audio_periodic_push_timed(&channel.rx,generation,sequence+1u,owned_body+3u,320,
                successor_due,successor_due+2000u)==AUDIO_OK);
            assert(channel.rx.stats.used==2 && covered_due==due && !channel.rx_cover_pending);
        }
#endif
        now=due;channel.parent_update_pending=1;
        assert(ws63_service_channel_body_task_service(&channel,0)==AUDIO_OK && received==cycle);channel.parent_update_pending=0;
        owner.queued=1;assert(ws63_service_channel_body_task_service(&channel,0)==AUDIO_OK && received==cycle);owner.queued=0;
#ifdef WS63_AUDIO_PCM_PRE_TX_INGRESS
        assert(ws63_service_channel_poll_rx_pre_tx(&channel,generation)==AUDIO_OK && received==cycle && !core.stats.rx_used);
#endif
        slow_callback=cycle;unsigned polls=ordinary_polls;
#ifdef WS63_AUDIO_PCM_BODY_CONTROL_SERVICE
        unsigned secure_checks=model_child_secure_checks;
#endif
        unsigned delivery_boundary=0;
#ifdef WS63_AUDIO_PCM_BODY_CONTROL_SERVICE
        delivery_boundary=2u+cycle;
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        if(tail && !cycle) {
            /* A ready RX crossed its target after the prior RX traversal.
             * Use the rearm-only pass while another native descriptor waits. */
            now=due+1750u;
            model_rx_feed(owned_body,current_group,sequence,0);
            assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && q.used==1 && !q.borrowed);
            unsigned entries=channel.rx_entry.runs;
            unsigned dispatches=channel.body_task_service.dispatch_runs;
            assert(ws63_service_channel_body_held_rx(&channel,generation+1u)==AUDIO_E_STALE);
            irq=1;assert(ws63_service_channel_body_held_rx(&channel,generation)==AUDIO_E_CONTEXT);irq=0;
            channel.parent_update_pending=1;
            assert(ws63_service_channel_body_held_rx(&channel,generation)==AUDIO_OK && !received);
            channel.parent_update_pending=0;
            assert(ws63_service_channel_body_held_rx(&channel,generation)==AUDIO_OK && received==1);
            assert(channel.rx_entry.runs==entries && channel.body_task_service.dispatch_runs==dispatches);
            assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && q.used==1 && !q.borrowed);
        } else if(cycle && !callback_stop) {
            assert(ws63_service_channel_poll(&channel)==AUDIO_OK && received==cycle && ordinary_polls==polls+1u);
            ordinary_callback=1;
            assert(audio_backend_poll_rx(&core,generation)==AUDIO_OK && received==cycle+1u);
            ordinary_callback=0;
        } else
#endif
            assert(ws63_service_channel_body_task_service(&channel,delivery_boundary)==AUDIO_OK && received==cycle+1u && ordinary_polls==polls);
        assert(core.stats.rx_task_delivered==cycle+1u && !channel.body_task_service.running && channel.body_task_service.errors==expected_service_errors);
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        if(cycle) {
            assert(channel.rx.stats.used==!callback_stop && covered_due==successor_due && recovered==3);
            assert(now<successor_due && !channel.rx_cover_pending);
        }
#endif
#ifdef WS63_AUDIO_PCM_BODY_CONTROL_SERVICE
        assert(model_child_secure_checks>secure_checks && channel.body_task_service.ready_due>=cycle+1u);
#endif
        play_us=complete_us+60000u;assert(core.next_playout==play_us && consumed==cycle && core.stats.credits==2);
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
        if(!cycle && !callback_stop && tail) {
            /* A real unborrowed FIFO head survives both the callback STOP
             * on the clone and the on-time consumption on the live owner. */
            verify_playout_order(1);
            const uint32_t p=channel.generation;
            now=play_us-1;
            assert(ws63_service_channel_play_before_rearm(&channel,p,generation)==AUDIO_E_BUSY);
            now=play_us;
            irq=1;assert(ws63_service_channel_play_before_rearm(&channel,p,generation)==AUDIO_E_CONTEXT);irq=0;
            assert(ws63_service_channel_play_before_rearm(&channel,p+1,generation)==AUDIO_E_STALE);
            assert(ws63_service_channel_play_before_rearm(&channel,p,generation+1)==AUDIO_E_STALE);
            ++channel.rx_epoch;
            assert(ws63_service_channel_play_before_rearm(&channel,p,generation)==AUDIO_E_BUSY);
            --channel.rx_epoch;
            channel.rx.stats.used=1;
            assert(ws63_service_channel_play_before_rearm(&channel,p,generation)==AUDIO_E_BUSY);
            channel.rx.stats.used=0;
            assert(ws63_service_channel_play_due(&channel,p,generation,role)==AUDIO_E_BUSY);
            assert(!consumed && !channel.tail_play[0].checked && !channel.auth_play[0].checked);
            assert(ws63_service_channel_play_before_rearm(&channel,p,generation)==AUDIO_OK);
            assert(channel.tail_play[0].checked==1 && channel.tail_play[0].consumed==1 && channel.tail_play[0].open==1);
            assert(consumed==1 && core.next_playout==now+10000u && !core.stats.zero_filled);
            assert(ws63_service_channel_play_before_rearm(&channel,p,generation)==AUDIO_E_BUSY);
            assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && q.used==1 && !q.borrowed);
        } else if(!cycle && !callback_stop) {
            verify_playout_order(0);
            now=play_us;
            assert(ws63_service_channel_play_before_rearm(&channel,channel.generation,generation)==AUDIO_E_BUSY);
            assert(!channel.tail_play[0].checked);
            const uint32_t parent_id=channel.generation;
            now=play_us-1;
            assert(ws63_service_channel_play_due(&channel,parent_id,generation,role)==AUDIO_E_BUSY);
            now=play_us;
            assert(ws63_service_channel_play_due(&channel,parent_id,generation+1,role)==AUDIO_E_STALE);
            channel.parent_update_pending=1;
            assert(ws63_service_channel_play_due(&channel,parent_id,generation,role)==AUDIO_E_BUSY);
            channel.parent_update_pending=0;
            assert(!consumed && core.next_playout==now);
            assert(ws63_service_channel_play_due(&channel,parent_id,generation,role)==AUDIO_OK);
            assert(channel.early_play[0]==!role && consumed==1 && core.next_playout==now+10000u);
            assert(channel.auth_play[0].consumed==role && channel.auth_play[0].open==role);
            assert(channel.auth_play[0].checked==2u*role);
            assert(ws63_service_channel_play_due(&channel,parent_id,generation,role)==AUDIO_E_BUSY);
        }
#endif
        if(callback_stop) {
            assert(core.state==AUDIO_STOPPING && channel.local_receive_closed);
            assert(audio_poll(&core)==AUDIO_OK); /* normal control still owns STOP submission */
        } else {
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
            channel.rx_cover_pending=1;
#endif
            operation(AUDIO_STOP);
        }
        assert(core.state==AUDIO_STOPPING && stop_token);
        assert(ws63_service_channel_body_task_service(&channel,1)==AUDIO_OK && received==cycle+1u);
#ifdef WS63_AUDIO_PCM_BODY_CONTROL_SERVICE
        assert(ws63_service_channel_body_task_service(&channel,2)==AUDIO_OK && received==cycle+1u);
        assert(ws63_service_channel_body_task_service(&channel,3)==AUDIO_OK && received==cycle+1u);
#endif
        for(unsigned i=0;i<4;i++) {
            audio_result r=ws63_service_channel_poll(&channel);assert(r==AUDIO_OK || r==AUDIO_E_BUSY);
            if(r==AUDIO_OK)break;
        }
        now=play_us;assert(audio_poll(&core)==AUDIO_OK && consumed==cycle+1u);
        assert(audio_backend_complete(&core,stop_gen,stop_token,AUDIO_OK)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
        assert(core.state==AUDIO_READY && tx_live && tx_paused && core.stats.credits==2 && !core.stats.rx_used);
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        assert(!channel.rx_cover_pending && recovered==cycle+1+cycle);
#endif
    }
    method(&owner,AUDIO_AS_RELEASE,0);assert(ws63_service_channel_poll(&channel)==AUDIO_E_BUSY && channel.native.owned);
    retired=1; /* explicit native retirement completion fixture, not an API acceptance */
    assert(ws63_service_channel_poll(&channel)==AUDIO_OK && !channel.native.owned);
    operation(AUDIO_RELEASE);ws63_native_rx_custody q;assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK);
    assert(received==2 && consumed==2 && !q.used && !q.borrowed && !q.active_bindings && q.offered==q.freed && q.copied==q.copy_retired);
    assert(!core.stats.rx_used && !core.stats.tx_used && core.stats.credits==2 && !channel.body_task_service.running);
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    assert(covered==2 && covered_full==1);
#endif
#ifdef WS63_AUDIO_PCM_BODY_CONTROL_SERVICE
    const ws63_body_task_service_stats *c=&channel.body_task_service;
    assert(c->calls[2]+c->calls[3]==c->ready_gated+c->ready_empty+c->ready_future+c->ready_due+c->ready_fallback+c->ready_errors);
    assert(c->ready_errors==expected_service_errors && expected_service_errors==2);
#endif
    printf("BODY_TASK_SERVICE actual native FIFO/periodic/public callback/sink role=%u MIC=%u callback_STOP=%u formal=%u consumed=%u injected_query_errors=%u IRQ_app=0 source/crypto/controller/clock/retire=fixtures\n",role,AUDIO_WS63_MIC_BYTES,callback_stop,received,consumed,expected_service_errors);
    return 0;
}
