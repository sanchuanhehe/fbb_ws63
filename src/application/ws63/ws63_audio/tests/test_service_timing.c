#include "service_channel_stubs.h"
#include "audio_ws63_profile.h"
static ws63_native_tx_window saved_window;
#ifdef WS63_TEST_SELECTION_CLOCK
static unsigned legacy_calls;
#endif
static audio_result group_result,publish_result;
static uint64_t timing_model_group=5;
#ifdef WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG
static ws63_service_timing *source_order_owner;
#endif
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE
static audio_result controller_result=AUDIO_E_BUSY;
static unsigned controller_reads;
audio_result ws63_native_llcp_controller_clock(uint16_t acb,uint32_t parent_generation,
    audio_radio_task_sample *out,ws63_controller_clock_trace *trace)
{
    assert(!acb && parent_generation && !irq);++controller_reads;
    *trace=(ws63_controller_clock_trace){.reason=WS63_CC_EMPTY,.now_us=now};
    if(controller_result==AUDIO_OK) {
        *out=rx_task_sample;out->before_us=now-10000;out->after_us=now-9990;
        *trace=(ws63_controller_clock_trace){.reason=WS63_CC_OK,.valid=1,.now_us=now,
            .before_us=out->before_us,.after_us=out->after_us,.sequence=1,
            .reference_sequence=out->reference.sequence,.current_reference=out->reference.sequence};
    }
    return controller_result;
}
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
static unsigned irq_depth;
unsigned osal_irq_lock(void){return irq_depth++;}
void osal_irq_restore(unsigned key){assert(irq_depth==key+1);irq_depth=key;}
audio_result ws63_native_work_snapshot(ws63_host_snapshot *out)
{
    assert(!irq && irq_depth && tid==15);
    *out=(ws63_host_snapshot){.captured_us=now,.post=200,.running=1,.pending=1,
        .enqueue_begin_us=now-3000,.enqueue_end_us=now-2990,.host_enter_us=now-2500,
        .previous_post=199,.previous_exit_us=now-3100
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
        ,.wait_sequence=1,.wait_begin_us=now-5000,.wait_return_us=now-3100,.wait_result=AUDIO_OK,
        .relay_tid=14,.relay_priority=25,.host_priority=11
#endif
    };return AUDIO_OK;
}
audio_result ws63_native_deadline_snapshot(ws63_deadline_snapshot *out)
{
    assert(!irq && irq_depth && tid==15);
    *out=(ws63_deadline_snapshot){.generation=1,.token=42,.active=1,.due_us=now-2800,
        .armed_us=now-5000,.fire_generation=1,.fire_token=42,.fire_due_us=now-2800,.fire_us=now-2750
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
        ,.notify_begin_us=now-2740,.notify_return_us=now-2730,.fire_tid=15,.fire_priority=11,.fire_irq=1
#endif
    };return AUDIO_OK;
}
#endif
audio_result ws63_native_channel_open_secure(ws63_native_channel *c,uint32_t e,const audio_iob_wire *w,const ws63_iob_parent *p)
{
    audio_result r=ws63_native_channel_open(c,e,w,p);
    if(r==AUDIO_OK)c->crypto_epoch=e; /* explicit secure-constructor fixture */
    return r;
}
audio_result ws63_parent_crypto_reserve_iob(uint16_t acb,uint32_t gen,uint32_t epoch,uint32_t proposed,uint32_t *id)
{ assert(!acb && gen && epoch);*id=proposed?proposed:3;return AUDIO_OK; }
audio_result ws63_native_iob_translate_owned(const audio_iob_wire *w,const ws63_iob_parent *p,uint64_t t,
    uint32_t epoch,ws63_native_iob_start_plan *out)
{ assert(epoch);return ws63_native_iob_translate(w,p,t,out); }
audio_result ws63_native_tx_current_group(uint16_t h,uint32_t g,ws63_native_tx_group_reference *out)
{ assert(h==3 && g && !tx_paused);if(group_result!=AUDIO_OK)return group_result;
  *out=(ws63_native_tx_group_reference){timing_model_group,now-5000,80};return AUDIO_OK; }
audio_result ws63_native_tx_submit_window(uint16_t h,uint32_t gen,uint32_t ticket,const uint8_t *p,uint16_t n,
    uint32_t stream,uint64_t generated,uint64_t deadline,const ws63_native_tx_window *window)
{
    assert(stream && generated<=now && window->bounded==1 && window->after_us<now && now<=window->through_us);
#ifdef WS63_TEST_SELECTION_CLOCK
    ++legacy_calls;
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG
    if(source_order_owner) {
        uint32_t assigned=source_order_owner->receipt_assigned;
        assert(assigned);
#ifdef WS63_AUDIO_PCM_SOURCE_TRACE_DEFER
        assert(source_order_owner->source_clock.attempts==assigned-1u);
#else
        assert(source_order_owner->source_clock.attempts==assigned);
#endif
    }
#endif
    saved_window=*window;if(publish_result!=AUDIO_OK)return publish_result;
    return ws63_native_tx_submit(h,gen,ticket,p,n,deadline);
}
static void capture(uint32_t generation,uint8_t role,uint32_t tick)
{
    rx_task_result=AUDIO_OK;
    rx_task_sample=(ws63_radio_task_sample){.reference={.generation=generation,.sequence=8,
        .remote_tick=tick,.local_tick=tick,.interval_ticks=80,.observed_us=now-10,.role=role},
        .local_tick=tick,.remote={tick,0},.before_us=now-5,.after_us=now-1};
}
/* Model a verified accepted wire/anchor pair, not an active native update.
 * Exercise the ACTUAL service submit/RX/periodic callback, with unchanged
 * stream generation and RX epoch. Running cutover ownership stays gated. */
static audio_rx_info updated_info;
static unsigned updated_received;
static void updated_receive(void *user,audio_stream_handle handle,const uint8_t *data,const audio_rx_info *info)
{
    (void)user;assert(handle.id==2 && handle.generation==1 && data && info);
    updated_info=*info;++updated_received;
}
static void updated_service_anchor(uint8_t role)
{
    static ws63_service_channel s;audio_as_owner owner;now=2000000;test_sdu=1440;timing_model_group=5;
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE
    controller_result=AUDIO_E_BUSY;
#endif
    setup(&s,&owner,role,30+role);
    for(unsigned i=0;i<2;i++){owner.ap[i].format=audio_pcm_default_format();owner.ap[i].qos.maximum_sdu=1440;}
    method(&owner,2,0);
    if(role) {
        assert(audio_ws63_pcm_proposal(owner.ap,role,3,1000+40*80+20,&sent)==AUDIO_OK);
        assert(ws63_service_channel_event(&s,owner.generation,WS63_LLCP_RX,34,&sent,AUDIO_OK)==AUDIO_OK);
    }
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    if(!role)assert(ws63_service_channel_event(&s,owner.generation,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
    audio_callbacks cb={.receive=updated_receive,.sent=sent_pcm};
    assert(ws63_service_channel_media(&s,1,&cb)==AUDIO_OK);
    uint8_t req[]={3,1,2},response[6];uint16_t length=sizeof(response);
    assert(!audio_as_owner_method(&owner,owner.generation,17,0,req,sizeof(req),response,&length));
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.receiving);
    assert(ws63_service_channel_source_start(&s,1)==AUDIO_OK);
    const uint32_t initial=s.native.wire.instant;uint32_t first=(initial+33u*80u+1u)&AUDIO_RADIO_MASK;
    uint32_t epoch=s.rx_epoch;unsigned callbacks=updated_received;
    static uint8_t pcm[1440];publish_result=group_result=AUDIO_OK;
    for(unsigned round=0;round<2;round++) {
        uint64_t anchor=round?36u:33u,global=35u+round;
        s.native.origin_group=anchor;
        s.native.wire.instant=round?(first+3u*80u-1u)&AUDIO_RADIO_MASK:first;
        timing_model_group=global;
        uint32_t tick=(s.native.wire.instant+(uint32_t)(global-anchor)*80u)&AUDIO_RADIO_MASK;
        capture(owner.generation,role,(tick-32u)&AUDIO_RADIO_MASK);
        uint64_t origin=0,producer=0;
        assert(ws63_service_timing_origin(&s.timing,0,3,owner.generation,&s.native.wire,role?0u:1u,
            s.native.origin_group,&origin,&producer)==AUDIO_OK && s.timing.choice.counter==global+1u);
        assert(ws63_service_channel_submit_origin(&s,1,101u+round,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_OK &&
            saved_window.counter==global && s.timing.choice.group_start.coarse==tick);
        capture(owner.generation,role,(tick+32u)&AUDIO_RADIO_MASK);
        ws63_native_rx input={.generation=owner.generation,.handle=3,.stream_epoch=epoch,
            .metadata_valid=1,.status=0x8000,.length=1440,.native_base=global,
            .native_event=(uint16_t)global,.group_counter=(uint16_t)global};
        native_rx(&input,native_user);uint64_t due=0;
        assert(ws63_service_channel_next_delivery(&s,1,&due)==AUDIO_OK && due==now+4000u);
        tx_done=1; /* modeled safe retirement; real Host take must free the credit */
        now=due;assert(ws63_service_channel_poll(&s)==AUDIO_OK && !tx_inflight && updated_received==callbacks+round+1u &&
            updated_info.sequence==(uint16_t)global && s.rx_epoch==epoch && s.stream_generation==1);
        uint32_t invalid=s.invalid_media_rx;
        input.native_base=anchor-1u;input.native_event=(uint16_t)input.native_base;
        native_rx(&input,native_user);
        assert(s.invalid_media_rx==invalid+1u && updated_received==callbacks+round+1u && s.rx_epoch==epoch);
        now+=6000u;
    }
    retired=1;tx_inflight=0;s.closing=1;
    assert(ws63_service_channel_poll(&s)==AUDIO_OK || s.native.native_retired);
}
static void delayed_complete_sdu(void)
{
    const audio_iob_wire wire={.instant=1000,.group_interval=80,.first_period_us=10000,.second_period_us=10000,
        .first_sdu=320,.second_sdu=320,.first_pdu=320,.second_pdu=320,.first_new_packets=1,
        .second_new_packets=1,.first_flush=1,.second_flush=1,.anchor_delay_us=8000,.reference_delay_us=6000};
    static ws63_service_timing trial;static uint8_t pcm[320];
    now=1000000;test_sdu=320;timing_model_group=5;tx_paused=0;
    capture(7,0,1288);rx_task_sample.before_us-=10000;rx_task_sample.after_us-=10000;
    rx_task_sample.reference.observed_us-=10000;group_result=publish_result=AUDIO_OK;
    ws63_native_tx_window saved=saved_window;
    rx_task_delay=10000;
    audio_result debug=ws63_service_timing_submit(&trial,0,3,7,&wire,1,0,19,91,pcm,sizeof(pcm),999900,1100000);
    if(debug!=AUDIO_E_TIMEOUT)fprintf(stderr,"delayed result=%d stage=%u flags=%u now=%llu\n",debug,trial.rejection[0].stage,trial.rejection[0].flags,(unsigned long long)now);
    assert(debug==AUDIO_E_TIMEOUT);
    rx_task_delay=0;
    assert(trial.tx_attempts==1 && !trial.tx_accepted && trial.tx_rejected==1 && trial.receipt_assigned==1 &&
        trial.receipt_clock_late==1 && !trial.receipt_entry_late && trial.rejection_used==1 &&
        trial.rejection[0].receipt.before_us==1000000 && trial.rejection[0].receipt.after_us==1000000 &&
        trial.rejection[0].target==5 && trial.rejection[0].receipt_assigned==1 && trial.rejection[0].stage==WS63_REJECT_SELECT &&
        trial.rejection[0].flags==3 && !memcmp(&saved,&saved_window,sizeof(saved)));
    now=1000000;capture(7,0,1288);rx_task_sample.before_us-=10000;rx_task_sample.after_us-=10000;
    rx_task_sample.reference.observed_us-=10000;
    assert(ws63_service_timing_submit(&trial,0,3,7,&wire,1,0,19,92,pcm,sizeof(pcm),999900,1100000)==AUDIO_OK && saved_window.counter==5);
    assert(trial.tx_used==1 && trial.tx[0].receipt.before_us==1000000 && trial.tx[0].receipt.after_us==1000000 && trial.tx[0].ticket==92);
    /* NO_CREDIT is a result for this one attempt, not a silent retry/retarget. */
    publish_result=AUDIO_E_NO_CREDIT;
    assert(ws63_service_timing_submit(&trial,0,3,7,&wire,1,0,19,93,pcm,sizeof(pcm),999900,1100000)==AUDIO_E_NO_CREDIT);
    assert(trial.tx_attempts==3 && trial.tx_accepted==1 && trial.tx_rejected==2 &&
        trial.rejection[1].ticket==93 && trial.rejection[1].stage==WS63_REJECT_PUBLISH && trial.rejection[1].target==5);
    publish_result=AUDIO_OK;
    puts("Actual timing adapter MODEL: 10ms clock wait retains complete-SDU group5, rejects before native; unchanged320B control accepts5");
}
int main(void)
{
    delayed_complete_sdu();
    for(uint8_t role=0;role<2;role++) {
        static ws63_service_channel s;audio_as_owner owner;now=1000000;test_sdu=1440;
        setup(&s,&owner,role,20+role);
        for(unsigned i=0;i<2;i++){owner.ap[i].format=audio_pcm_default_format();owner.ap[i].qos.maximum_sdu=1440;}
        method(&owner,2,0);
        if(role) {
            assert(audio_ws63_pcm_proposal(owner.ap,role,3,1000+40*80+20,&sent)==AUDIO_OK);
            assert(ws63_service_channel_event(&s,owner.generation,WS63_LLCP_RX,34,&sent,AUDIO_OK)==AUDIO_OK);
        }
        assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
        if(!role)assert(ws63_service_channel_event(&s,owner.generation,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
        observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
        assert(s.native.wire.anchor_delay_us==8000 && s.native.wire.reference_delay_us==6000 && s.rx.timed);
        audio_callbacks cb={.receive=receive,.sent=sent_pcm};
        assert(ws63_service_channel_media(&s,1,&cb)==AUDIO_OK);
        uint8_t req[]={3,1,2},response[6];uint16_t length=sizeof(response);
        assert(!audio_as_owner_method(&owner,owner.generation,17,0,req,sizeof(req),response,&length));
        assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.receiving && s.rx.timed);
        assert(ws63_service_channel_source_start(&s,1)==AUDIO_OK);
        uint32_t group=(s.native.wire.instant+5u*80u)&AUDIO_RADIO_MASK;
#ifdef WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG
        /* This fixture later submits to group5. Choose the real origin while
         * that group is still upcoming, rather than sending before origin6. */
        capture(owner.generation,role,(group-72u)&AUDIO_RADIO_MASK);
#else
        capture(owner.generation,role,(group-32u)&AUDIO_RADIO_MASK);
#endif
        uint64_t origin=0,producer=0;
        assert(ws63_service_timing_origin(&s.timing,0,3,owner.generation,&s.native.wire,role?0u:1u,s.native.origin_group,&origin,&producer)==AUDIO_OK);
#ifdef WS63_AUDIO_PCM_SOURCE_BUDGET
        assert(origin==now+8250 && producer==now-5000 && s.timing.source_budget.phase_us==250);
        assert(s.timing.source_budget.rx_ready_us<=s.timing.source_rx.earliest_us);
#else
#ifdef WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG
        assert(origin==now+5000 && producer==now-5000);
#else
        assert(origin==now+10000 && producer==now-5000);
#endif
#endif
        /* A native head naming an upcoming group must not force an extraG. */
        ws63_service_timing upcoming={0};capture(owner.generation,role,(group-72u)&AUDIO_RADIO_MASK);
        assert(ws63_service_timing_origin(&upcoming,0,3,owner.generation,&s.native.wire,role?0u:1u,s.native.origin_group,&origin,&producer)==AUDIO_OK &&
            upcoming.choice.counter==5);
#ifdef WS63_AUDIO_PCM_SOURCE_BUDGET
        assert(origin==now+3250 && upcoming.source_budget.phase_us==250);
#else
        assert(origin==now+5000);
#endif
        capture(owner.generation,role,(group-32u)&AUDIO_RADIO_MASK);
        static uint8_t pcm[1440];
#ifdef WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG
        source_order_owner=&s.timing;
        /* Keep the old scratch field for layout compatibility only. */
        memset(&s.timing.source_clock.work,0xa5,sizeof(s.timing.source_clock.work));
        unsigned char scratch[sizeof(s.timing.source_clock.work)];
        memcpy(scratch,&s.timing.source_clock.work,sizeof(scratch));
#endif
        assert(ws63_service_channel_submit(&s,1,1,pcm,sizeof(pcm),now+100000)==AUDIO_E_UNSUPPORTED);
        assert(ws63_service_channel_submit_origin(&s,1,1,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_OK && saved_window.counter==5);
        assert(s.timing.tx_used==1 && s.timing.tx[0].ticket==1 && s.timing.tx_accepted==1);
        group_result=AUDIO_E_STALE;
        assert(ws63_service_channel_submit_origin(&s,1,2,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_STALE);
        group_result=AUDIO_OK;rx_task_result=AUDIO_E_DATA;
        assert(ws63_service_channel_submit_origin(&s,1,3,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_DATA);
        capture(owner.generation,role,(group-8u)&AUDIO_RADIO_MASK);
        assert(ws63_service_channel_submit_origin(&s,1,4,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_TIMEOUT);
        capture(owner.generation,role,(group-32u)&AUDIO_RADIO_MASK);publish_result=AUDIO_E_NO_CREDIT;
        assert(ws63_service_channel_submit_origin(&s,1,5,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_NO_CREDIT);
        publish_result=AUDIO_OK;
        assert(s.timing.tx_attempts==5 && s.timing.tx_accepted==1 && s.timing.tx_rejected==4 && s.timing.rejection_used==4);
        for(unsigned i=0;i<4;i++) {
            assert(s.timing.reject_stage[i]==1 && s.timing.rejection[i].stage==i && s.timing.rejection[i].ticket==i+2);
            assert(s.timing.rejection[i].flags==(i==0?0u:i==1?1u:i==2?3u:7u));
            assert(s.timing.rejection[i].finished_us>=s.timing.rejection[i].observed_us);
            assert(s.timing.rejection[i].selected_us==(i>=2?s.timing.rejection[i].observed_us:0));
        }
        assert(s.timing.reject_code[WS63_REJECT_EXPIRED]==1 && s.timing.reject_code[WS63_REJECT_CREDIT]==1);
#ifdef WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG
        const ws63_source_clock_trace *trace=&s.timing.source_clock;
        assert(trace->active && trace->parent==owner.generation && trace->stream==1 && trace->group_ticks==80);
        assert(trace->attempts==s.timing.receipt_assigned && trace->compared==trace->attempts && trace->compared==3);
        assert(!trace->failed && !trace->saturated && trace->record[2].ticket==5);
        for(unsigned n=0;n<3;n++) {
            const ws63_source_clock_point *point=&trace->record[n];
            assert(point->ticket && point->generated_us==now-100 && point->point.counter==5);
            assert(point->deviation.lower_us<=point->deviation.upper_us && !point->deviation.phase_us);
        }
        assert(!memcmp(scratch,&trace->work,sizeof(scratch)));
        unsigned char records[sizeof(trace->record)];
        memcpy(records,trace->record,sizeof(records));
        /* A stale owner is diagnostic failure only: original credit rejection
         * and the immutable selected group remain unchanged. */
        uint32_t assigned=s.timing.receipt_assigned;uint32_t saved_parent=s.timing.source_clock.parent;
        ++s.timing.source_clock.parent;
        assert(ws63_service_channel_submit_origin(&s,1,6,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_NO_CREDIT);
        assert(trace->attempts==assigned+1 && trace->compared==3 && trace->failed==1 &&
            trace->bad_ticket==6 && trace->bad_result==AUDIO_E_STALE && saved_window.counter==5);
        s.timing.source_clock.parent=saved_parent;
        assert(!memcmp(records,trace->record,sizeof(records)));
        /* Reach compare with a valid owner. The first shifted bound fits but
         * the second overflows, so no partial deviation may become visible. */
        audio_iob_collect_point saved_origin=trace->origin;
        audio_iob_collect_point *bad=&s.timing.source_clock.origin;
        *bad=trace->record[2].point;
        --bad->counter;
        bad->start.coarse=(bad->start.coarse-trace->group_ticks)&AUDIO_RADIO_MASK;
        bad->latest_us=UINT64_MAX;
        assert(ws63_service_channel_submit_origin(&s,1,7,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_NO_CREDIT);
        assert(trace->attempts==assigned+2 && trace->compared==3 && trace->failed==2 &&
            trace->bad_ticket==7 && trace->bad_result==AUDIO_E_DATA && saved_window.counter==5);
        assert(!memcmp(records,trace->record,sizeof(records)));
        *bad=saved_origin;
        assert(ws63_service_channel_submit_origin(&s,1,8,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_NO_CREDIT);
        assert(trace->attempts==assigned+3 && trace->compared==4 && trace->failed==2 &&
            trace->record[2].ticket==8 && !memcmp(scratch,&trace->work,sizeof(scratch)));
        source_order_owner=NULL;
#endif

#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE
        assert(s.timing.controller_calls[0]==4 && s.timing.controller_reason[0][WS63_CC_EMPTY]==4 &&
            s.timing.controller_used[0]==4 && s.timing.controller_sample[0][0].ticket==1 &&
            !s.timing.rejection[0].controller.parent && s.timing.rejection[2].controller.ticket==4);
        controller_result=AUDIO_OK;capture(owner.generation,role,(group-32u)&AUDIO_RADIO_MASK);
        assert(ws63_service_channel_submit_origin(&s,1,6,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_NO_CREDIT);
        assert(s.timing.controller.trace.valid && s.timing.controller_max_age[0]==9990 &&
            s.timing.controller_max_span[0]==10 && s.timing.clock.before_us==now-5 &&
            s.timing.controller.clock.before_us<now-100);
        /* Paired snapshot can predate generation; old actual clock/window stay
         * unchanged. No dynamic cache result can rescue or reject the SDU. */
        controller_result=AUDIO_E_BUSY;
#endif
        /* Clock acquisition has its own local budget. With almost100ms SDU
         * budget remaining it must not report SDU expiry or invoke publish.
         * The four original failures stay frozen; no retry/group shift. */
        static ws63_service_timing clock_trial;
        memset(&clock_trial,0,sizeof(clock_trial));
        ws63_native_tx_window before_window=saved_window;
        rx_task_result=AUDIO_E_TIMEOUT;
#ifdef WS63_AUDIO_PCM_CLOCK_CAPTURE
        rx_task_capture=(ws63_task_clock_capture){.before_us=now-20,.after_us=now-5,.reference_sequence=8,
            .result=AUDIO_E_TIMEOUT,.phase=WS63_CLOCK_LATCH,.valid=1,.time_valid=1,
            .latch={.initial=1140,.last=0x80000000u,.polls=256,.requested=1,.valid=1}};
#endif
        assert(ws63_service_timing_submit(&clock_trial,0,3,owner.generation,&s.native.wire,role?0u:1u,s.native.origin_group,
            1,77,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_CLOCK_SAMPLE);
        assert(clock_trial.tx_attempts==1 && !clock_trial.tx_accepted && clock_trial.tx_rejected==1 &&
            clock_trial.reject_stage[WS63_REJECT_CLOCK]==1 &&
            clock_trial.reject_code[WS63_REJECT_CLOCK_SAMPLE]==1 && !clock_trial.reject_code[WS63_REJECT_EXPIRED]);
        assert(clock_trial.rejection_used==1 && clock_trial.rejection[0].flags==1 &&
            clock_trial.rejection[0].raw_result==AUDIO_E_TIMEOUT && clock_trial.rejection[0].result==AUDIO_E_CLOCK_SAMPLE &&
            !memcmp(&saved_window,&before_window,sizeof(saved_window)));
#ifdef WS63_AUDIO_PCM_CLOCK_CAPTURE
        assert(clock_trial.rejection[0].clock_capture.valid && clock_trial.rejection[0].clock_capture.latch.polls==256 &&
            clock_trial.rejection[0].clock_capture.after_us==now-5);
        rx_task_capture=(ws63_task_clock_capture){0};
        assert(clock_trial.rejection[0].clock_capture.latch.last==0x80000000u); /* by-value, not a borrowed scratch */
#endif
        rx_task_result=AUDIO_E_STALE;
        assert(ws63_service_timing_submit(&clock_trial,0,3,owner.generation,&s.native.wire,role?0u:1u,s.native.origin_group,
            1,78,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_STALE);
        assert(clock_trial.rejection[1].raw_result==AUDIO_E_STALE && clock_trial.rejection[1].result==AUDIO_E_STALE);
        /* Equality/past the separately observed SDU deadline stays expiry. */
        rx_task_result=AUDIO_E_TIMEOUT;
        for(unsigned past=0;past<2;past++)
            assert(ws63_service_timing_submit(&clock_trial,0,3,owner.generation,&s.native.wire,role?0u:1u,s.native.origin_group,
                1,79+past,pcm,sizeof(pcm),now-100,now-past)==AUDIO_E_TIMEOUT);
        assert(clock_trial.reject_code[WS63_REJECT_CLOCK_SAMPLE]==1 && clock_trial.reject_code[WS63_REJECT_EXPIRED]==2 &&
            clock_trial.rejection[2].raw_result==AUDIO_E_TIMEOUT && clock_trial.rejection[2].result==AUDIO_E_TIMEOUT &&
            clock_trial.rejection[3].raw_result==AUDIO_E_TIMEOUT && clock_trial.rejection[3].result==AUDIO_E_TIMEOUT &&
            !memcmp(&saved_window,&before_window,sizeof(saved_window)));
#ifdef WS63_AUDIO_PCM_CLOCK_DEADLINE
        /* A usable extended clock is not a successful native SDU publication.
         * Retain its by-value witness even when the later resource gate refuses. */
        static ws63_service_timing rescue_trial;memset(&rescue_trial,0,sizeof(rescue_trial));
        capture(owner.generation,role,(group-32u)&AUDIO_RADIO_MASK);
        rx_task_capture=(ws63_task_clock_capture){.before_us=now-20,.after_us=now-5,.reference_sequence=8,
            .result=AUDIO_OK,.phase=WS63_CLOCK_COMPLETE,.valid=1,.time_valid=1,
            .latch={1140,1140,257,1,1},
            .continuation={.checked_us=now-6,.busy_at_256=0x80000000u,.checks=1,
                .stop=WS63_CLOCK_CONTINUE_COMPLETE,.valid=1,.ready_word=1140,.final_reads=1}};
        publish_result=AUDIO_E_NO_CREDIT;
        for(unsigned i=0;i<6;i++)assert(ws63_service_timing_submit(&rescue_trial,0,3,owner.generation,
            &s.native.wire,role?0u:1u,s.native.origin_group,1,90+i,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_NO_CREDIT);
        assert(rescue_trial.clock_calls==6 && rescue_trial.clock_continued==6 && rescue_trial.clock_completed==6 &&
            rescue_trial.clock_usable==6 && rescue_trial.clock_rescue_used==4 && !rescue_trial.tx_accepted);
        rx_task_capture.continuation.checked_us=0;
        assert(rescue_trial.clock_rescue[0].capture.continuation.checked_us==now-6 &&
            rescue_trial.clock_rescue[0].ticket==90 && rescue_trial.clock_rescue[3].ticket==93);
        rx_task_capture.phase=WS63_CLOCK_SPAN;rx_task_capture.result=AUDIO_E_TIMEOUT;
        rx_task_result=AUDIO_E_TIMEOUT;
        assert(ws63_service_timing_submit(&rescue_trial,0,3,owner.generation,&s.native.wire,role?0u:1u,s.native.origin_group,
            1,96,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_CLOCK_SAMPLE);
        assert(rescue_trial.clock_completed==7 && rescue_trial.clock_usable==6 && rescue_trial.clock_rescue_used==4);
        rx_task_capture.phase=WS63_CLOCK_LATCH;rx_task_capture.result=AUDIO_E_BUSY;
        rx_task_capture.continuation.stop=WS63_CLOCK_CONTINUE_READOUT_BUSY;
        rx_task_result=AUDIO_E_BUSY;
        assert(ws63_service_timing_submit(&rescue_trial,0,3,owner.generation,&s.native.wire,role?0u:1u,s.native.origin_group,
            1,97,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_BUSY);
        assert(rescue_trial.clock_completed==8 && rescue_trial.clock_readout_busy==1 && rescue_trial.clock_usable==6);
        publish_result=AUDIO_OK;rx_task_capture=(ws63_task_clock_capture){0};
#endif
        now+=10000;capture(owner.generation,role,(group+32u)&AUDIO_RADIO_MASK);
        ws63_native_rx input={.generation=owner.generation,.handle=3,.stream_epoch=rx_epoch,
            .metadata_valid=1,.status=0x8000,.length=1440,.native_base=5,.native_event=5};
        unsigned before=delivered;native_rx(&input,native_user);
        assert(s.rx.stats.used==1 && delivered==before && s.rx.timing.held==1);
        uint64_t due=0;assert(ws63_service_channel_next_delivery(&s,1,&due)==AUDIO_OK && due==now+4000);
        now=due-1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && delivered==before);
        now=due;assert(ws63_service_channel_poll(&s)==AUDIO_OK && delivered==before+1 && s.rx.stats.used==0);
        assert(s.rx.timing.samples==1 && s.rx.timing.sample[0].group==5 && s.rx.timing.sample[0].observed==due);
        assert(ws63_service_channel_next_delivery(&s,1,&due)==AUDIO_E_BUSY);
#ifdef WS63_AUDIO_PCM_R1_FAILURES
#ifdef WS63_AUDIO_PCM_RX_ADMISSION_TRACE
        /* Cross the unchanged admission boundary during the clock-provider
         * model. Exact target is rejected, even with2ms dispatch slack. Keep
         * the queue entry's own parent/RX epoch and the original decision. */
        for(unsigned n=6;n<11;n++) {
            ++now;input.native_base=n;input.native_event=(uint16_t)n;
            input.group_counter=(uint16_t)n;input.air_control=0;
            input.enqueue_before_us=now-100;input.enqueue_after_us=now-90;input.dequeued_us=now-80;
            if(n==8)input.enqueue_before_us=0; /* invalid observation cannot change media policy */
            uint64_t preproject=now;
            group=(s.native.wire.instant+n*80u)&AUDIO_RADIO_MASK;
            capture(owner.generation,role,(group+32u)&AUDIO_RADIO_MASK);
            rx_project_delay=4000u+(n-6u)*100u;
            native_rx(&input,native_user);rx_project_delay=0;
            assert(!s.rx.stats.used && delivered==before+1 && s.rx_push_failed==n-5u);
            if(n<10) {
                const ws63_r1_failure_sample *f=&s.r1_failures.sample[n-6u];
                const ws63_rx_admission_sample *c=&f->rx_chain;
                assert(f->failure.kind==AUDIO_PERIODIC_LATE_PUSH && f->failure.group==n &&
                    f->failure.delivery==preproject+4000 && f->failure.observed==now &&
                    f->failure.deadline==preproject+6000 && c->present && c->time_valid==(n!=8));
                assert(c->native_parent==owner.generation && c->native_rx_epoch==rx_epoch &&
                    c->native_base==n && c->event==n && c->sed_group==n && c->handle==3 &&
                    c->preproject_us==preproject && c->projected_us==now &&
                    c->enqueue_before_us==input.enqueue_before_us && c->dequeued_us==preproject-80);
            }
        }
        assert(s.r1_failures.seen==5 && s.r1_failures.used==4 && s.r1_failures.omitted==1 &&
            s.r1_failures.count[0]==5 && !s.r1_failures.invalid && !s.r1_failures.count[1]);
        radio_status=(ws63_iob_sync_status){.active=1,.losses=1,.lost=1};
        assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.radio_lost && !s.rx.initialized);
        radio_status.recovered=1;radio_status.lost=0;
        assert(ws63_service_channel_poll(&s)==AUDIO_OK && !s.radio_lost && s.rx.initialized);
        for(unsigned n=0;n<4;n++)assert(s.r1_failures.sample[n].rx_chain.native_rx_epoch==input.stream_epoch);
        uint32_t stale=s.stale_media_rx;
        native_rx(&input,native_user);
        assert(s.stale_media_rx==stale+1 && delivered==before+1 && s.r1_failures.used==4);
        input.stream_epoch=rx_epoch;
#else
        /* Exhaust the successful-dispatch prefix before any failure. Every
         * subsequent late SDU retains its actual epoch/group and Host/timer
         * snapshots; after4 rows totals/omission must still advance. */
        for(unsigned n=6;n<15;n++) {
            ++now;input.native_base=n;input.native_event=(uint16_t)n;
            group=(s.native.wire.instant+n*80u)&AUDIO_RADIO_MASK;
            capture(owner.generation,role,(group+32u)&AUDIO_RADIO_MASK);
            native_rx(&input,native_user);
            assert(ws63_service_channel_next_delivery(&s,1,&due)==AUDIO_OK);
            now=due+(n>=10?2000u:0u);
            assert(ws63_service_channel_poll(&s)==AUDIO_OK);
        }
        assert(s.rx.timing.samples==4 && s.rx.timing.late==5 && s.r1_failures.seen==5 &&
            s.r1_failures.used==4 && s.r1_failures.omitted==1 && !s.r1_failures.invalid &&
            !s.r1_failures.saturated && s.r1_failures.count[1]==5);
        assert(s.rx.causes.push_attempts==10 && s.rx.causes.push_accepted==10 &&
            s.rx.causes.dispatches==10 && s.rx.causes.dispatch_valid==5 && s.rx.causes.dispatch_late==5);
        for(unsigned i=0;i<4;i++) {
            const ws63_r1_failure_sample *f=&s.r1_failures.sample[i];
            assert(f->failure.group==10u+i && f->failure.kind==AUDIO_PERIODIC_LATE_DISPATCH &&
                f->failure.observed==f->failure.deadline && f->host.captured_us==f->failure.observed);
            assert(f->parent==owner.generation && f->generation==1 && f->epoch==rx_epoch && f->ordinal==i &&
                f->host_result==AUDIO_OK && f->timer_result==AUDIO_OK && f->host.running && f->host.post==200);
        }
        radio_status=(ws63_iob_sync_status){.active=1,.losses=1,.lost=1};
        assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.radio_lost && !s.rx.initialized);
        assert(s.r1_failures.epoch==1 && s.rx_epoch==2 && s.r1_failures.epoch_seen==5);
        radio_status.recovered=1;radio_status.lost=0;
        assert(ws63_service_channel_poll(&s)==AUDIO_OK && !s.radio_lost && s.rx.initialized);
        assert(s.r1_failures.epoch==3 && s.rx_epoch==3 && !s.r1_failures.epoch_seen &&
            s.r1_failures.seen==5 && s.r1_failures.used==4 && s.r1_failures.count[1]==5);
        assert(s.rx_totals.causes.dispatches==10 && s.rx_totals.causes.dispatch_valid==5 &&
            s.rx_totals.causes.dispatch_late==5 && !s.rx.causes.dispatches && !s.rx.causes.push_attempts);
        for(unsigned i=0;i<4;i++)assert(s.r1_failures.sample[i].epoch==1);
        uint32_t stale=s.stale_media_rx;unsigned delivered_before=delivered;
        native_rx(&input,native_user); /* old native epoch must be fenced */
        assert(s.stale_media_rx==stale+1 && delivered==delivered_before);
        input.stream_epoch=rx_epoch; /* subsequent clock-failure probe is NEW */
        before=delivered-1u;
#endif
#endif
        /* Clock failure cannot become immediate delivery. */
        input.native_base=6;input.native_event=6;rx_task_result=AUDIO_E_STALE;
        native_rx(&input,native_user);assert(delivered==before+1 && s.invalid_media_rx==1);
        retired=1;tx_inflight=0;s.closing=1;
        assert(ws63_service_channel_poll(&s)==AUDIO_OK || s.native.native_retired);
    }
    updated_service_anchor(0);updated_service_anchor(1);
    puts("Real service collection/timed assembler/deadline query MODEL PASS; native clock/EM/RF modeled");return 0;
}
