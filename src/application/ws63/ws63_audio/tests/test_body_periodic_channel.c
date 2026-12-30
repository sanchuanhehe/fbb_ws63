/* Normal owner/configuration/OPEN/START + actual timed BODY consumer/core.
 * Controller/SSAP delivery/clock/owned transport/retirement are fixtures. */
#define WS63_TEST_CUSTOM_BODY_WINDOW 1
#include "service_channel_stubs.h"
#include "audio_internal.h"
#include "audio_ws63_profile.h"
#include "ws63_radio_review_pcm.h"
#include <stdlib.h>
#ifdef WS63_RX_FIFO_WAIT
static unsigned fixture_irq_lock;
#ifdef WS63_RX_NOTIFY_STAGE
audio_result ws63_native_work_stage(unsigned stage)
{assert(stage>=WS63_STAGE_ENTRY && stage<=WS63_HOST_STAGE_LAST);return AUDIO_OK;}
#endif
unsigned osal_irq_lock(void){assert(!fixture_irq_lock);fixture_irq_lock=1;return 0;}
void osal_irq_restore(unsigned key){assert(!key && fixture_irq_lock);fixture_irq_lock=0;}
audio_result ws63_native_deadline_snapshot(ws63_deadline_snapshot *out)
{(void)out;return AUDIO_E_BUSY;}
audio_result ws63_native_work_snapshot(ws63_host_snapshot *out)
{(void)out;return AUDIO_E_BUSY;}
#endif
static audio_context core;
static ws63_service_channel channel;
static audio_as_owner owner;
static uint8_t pcm[320],owned_body[323];
static ws63_native_tx_pair_window submitted;
static uint64_t current_group,group5_begin=1020000,complete_us,play_us;
static uint32_t generation,stop_gen,stop_token;
static unsigned received,consumed,sent_count,locked,role_now;
static uint16_t sequence;
static uint8_t value(unsigned i) { return (uint8_t)(i*37u+generation*19u+role_now*91u); }
#ifdef WS63_TEST_APPLICATION_OUTPUT
#include <stdarg.h>
static unsigned model_stream_output;
int osal_printk(const char *format,...)
{
    assert(!irq && tid==15);if(core.state==AUDIO_STREAMING)++model_stream_output;
    va_list args;va_start(args,format);int result=vprintf(format,args);va_end(args);return result;
}
#else
int osal_printk(const char *format,...)
{assert(!irq && tid==15 && strstr(format,"BODY_TRANSPORT version=2"));return 0;}
#endif
audio_result ws63_native_tx_current_group(uint16_t h,uint32_t g,ws63_native_tx_group_reference *out)
{assert(h==3 && g && !tx_paused);*out=(ws63_native_tx_group_reference){current_group,now-5000,80};return AUDIO_OK;}
audio_result ws63_native_tx_submit_window(uint16_t h,uint32_t g,uint32_t ticket,const uint8_t *p,uint16_t n,
    uint32_t stream,uint64_t generated,uint64_t deadline,const ws63_native_tx_window *w)
{(void)h;(void)g;(void)ticket;(void)p;(void)n;(void)stream;(void)generated;(void)deadline;(void)w;assert(0);return AUDIO_E_STATE;}
audio_result ws63_native_tx_submit_input_window(uint16_t h,uint32_t g,const ws63_native_tx_input *p,
    uint32_t stream,uint64_t generated,uint64_t deadline,const ws63_native_tx_pair_window *w)
{
    assert(!irq && !locked && p && w && p->prefix_length==3 && p->length==323 &&
        p->prefix[0]==0 && p->prefix[1]==10 && !p->prefix[2] && w->target.bounded &&
        w->target.counter==current_group && w->received_before_us==now && w->received_after_us==now &&
        w->target.after_us<now && now<=w->target.through_us);
    audio_result r=ws63_native_tx_submit_origin(h,g,p->ticket,p->data,320,stream,generated,deadline);
    if(r==AUDIO_OK){submitted=*w;memcpy(owned_body,p->prefix,3);memcpy(owned_body+3,p->data,320);}
    return r;
}
#ifdef WS63_AUDIO_PCM_SECURE
audio_result ws63_native_channel_open_secure(ws63_native_channel *c,uint32_t e,const audio_iob_wire *w,const ws63_iob_parent *p)
{audio_result r=ws63_native_channel_open(c,e,w,p);if(r==AUDIO_OK)c->crypto_epoch=e;return r;}
audio_result ws63_parent_crypto_reserve_iob(uint16_t acb,uint32_t gen,uint32_t epoch,uint32_t proposed,uint32_t *id)
{assert(!acb && gen && epoch);*id=proposed?proposed:3;return AUDIO_OK;}
audio_result ws63_native_iob_translate_owned(const audio_iob_wire *w,const ws63_iob_parent *p,uint64_t t,
    uint32_t epoch,ws63_native_iob_start_plan *out)
{assert(epoch);return ws63_native_iob_translate(w,p,t,out);}
#endif
static uintptr_t lock(void *u){(void)u;assert(!locked);locked=1;return 0;}
static void unlock(void *u,uintptr_t key){(void)u;(void)key;assert(locked);locked=0;}
static uint64_t clock_now(void *u){(void)u;return now;}
static int interrupt(void *u){(void)u;return irq;}
static void check(const uint8_t *p){for(unsigned i=0;i<320;i++)assert(p[i]==value(i));}
static void app_rx(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    (void)u;assert(!locked && !irq && h.generation==generation && h.id==2 && i->sequence==sequence &&
        i->status==AUDIO_RX_VALID && i->length==320 && !i->reference_us && i->time_quality==AUDIO_TIME_LOCAL &&
        i->delivery.version==2 && i->delivery.projection.kind==AUDIO_DELIVERY_CONDITIONAL_PROJECTION &&
        i->delivery.projection.schedule_epoch==channel.native.epoch && i->delivery.completion_valid &&
        i->delivery.complete_before_us==complete_us && i->delivery.complete_after_us==complete_us);
    check(p);++received;
}
static void app_sink(void *u,const uint8_t *p,uint16_t n,uint16_t seq,uint64_t due,int missing)
{(void)u;assert(!locked && !irq && !missing && n==320 && seq==sequence && due==play_us && now>=due);check(p);++consumed;}
static void app_sent(void *u,audio_stream_handle h,uint32_t ticket,audio_result result)
{(void)u;assert(!locked && !irq && h.generation==generation && ticket && result==AUDIO_E_TX_UNCONFIRMED);++sent_count;}
static void media_rx(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{(void)u;assert(audio_backend_receive(&core,h,p,i)==AUDIO_OK);}
static void media_sent(void *u,audio_stream_handle h,uint32_t ticket,audio_result r)
{(void)u;assert(audio_backend_tx_done(&core,h.generation,ticket,r)==AUDIO_OK);}
static audio_result transmit(void *u,uint32_t gen,uint32_t ticket,const uint8_t *p,uint16_t n,uint64_t deadline)
{
    (void)u;uint64_t origin=0;assert(audio_backend_tx_origin(&core,gen,ticket,&origin)==AUDIO_OK);
    return ws63_service_channel_submit_origin(&channel,gen,ticket,p,n,origin,deadline);
}
static audio_result request(void *u,audio_operation op,uint32_t gen,uint32_t token,const audio_pcm_format *f)
{
    (void)u;(void)f;assert(!locked && !irq);
    if(op==AUDIO_STOP){method(&owner,AUDIO_AS_STOP,0);stop_gen=gen;stop_token=token;return AUDIO_OK;}
    return audio_backend_complete(&core,gen,token,AUDIO_OK);
}
static void operation(audio_operation op)
{
    audio_pcm_format f=audio_pcm_16k(10000);
    assert(audio_request(&core,op,op==AUDIO_CONFIGURE?&f:NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
}
static void capture(void)
{
    uint32_t remote=(channel.native.wire.instant+320u)&AUDIO_RADIO_MASK;
    rx_task_result=AUDIO_OK;
    rx_task_sample=(audio_radio_task_sample){.reference={.generation=owner.generation,.sequence=8,
        .remote_tick=remote,.local_tick=remote,.interval_ticks=80,.observed_us=group5_begin-10000,.role=(uint8_t)role_now},
        .local_tick=remote,.remote={remote,0},.before_us=group5_begin-10000,.after_us=group5_begin-9996};
}
#if defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE) || defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
static unsigned controller_queries;
/* Actual provider admission is covered separately by native_controller_clock.
 * This device fixture supplies a consistent older coarse/TCXO pair, not a
 * second Host latch. It may fail without publishing either output or data. */
audio_result ws63_native_llcp_controller_clock(uint16_t acb,uint32_t parent_generation,
    audio_radio_task_sample *out,ws63_controller_clock_trace *trace)
{
    assert(!irq && !acb && parent_generation && out && trace);++controller_queries;
    *trace=(ws63_controller_clock_trace){.now_us=now,.reason=WS63_CC_REFERENCE};
    if(rx_task_result!=AUDIO_OK)return rx_task_result;
    audio_radio_task_sample p=rx_task_sample;
    if(now>p.after_us+500u) {
        uint64_t delta=((now-p.after_us-500u)/125u)*125u;
        assert(delta/125u<UINT32_MAX);
        p.before_us+=delta;p.after_us+=delta;
        p.local_tick=(p.local_tick+(uint32_t)(delta/125u))&AUDIO_RADIO_MASK;
        p.remote.coarse=(p.remote.coarse+(uint32_t)(delta/125u))&AUDIO_RADIO_MASK;
    }
    assert(p.after_us<now && now-p.after_us<=15000u);
    *out=p;*trace=(ws63_controller_clock_trace){.now_us=now,.before_us=p.before_us,.after_us=p.after_us,
        .reference_sequence=p.reference.sequence,.current_reference=p.reference.sequence,
        .sequence=3,.seen=3,.stored=3,.local_tick=p.local_tick,.reason=WS63_CC_OK,.valid=1};
    return AUDIO_OK;
}
#endif
static audio_result phase_model(uint32_t anchor,uint32_t reference)
{
    uint32_t next=(anchor+reference)%10000u;if(!next)next=10000;
    audio_iob_source_phase_request request={.opening_latest_us=1000250,
        .cutoff_us=1000000u+reference-1250u,.rx_earliest_us=1000000u+next-250u,.period_us=10000,
        .minimum_phase_us=250,.preferred_phase_us=2000,.quantum_us=125,.source_work_us=3000,.handoff_us=500};
#ifdef WS63_AUDIO_PCM_SOURCE_SLACK
    request.blocked_begin_us=1000000u+next-10250u;
    request.blocked_end_us=1000000u+next-9750u+2000u;
#endif
    audio_iob_source_phase_budget b;return audio_iob_source_phase_measure(&request,&b);
}
#ifdef WS63_AUDIO_PCM_BODY_PSK4M
/* Keep the accepted 320 B wire and actual resources. Only the separate
 * shadow planner sees the high-format request. */
static void source_gap_review(const ws63_radio_review_record *base)
{
    static ws63_radio_planner probe;
    const unsigned deadline=1u<<AUDIO_ADMIT_DEADLINE;
    assert(!(base->decisions[1].reasons&deadline));
    assert(!(base->decisions[1].reasons&(1u<<AUDIO_ADMIT_PEER)));
    /* The real 320B service row can be projected. Preserve this pair
     * unchanged across rejected high-format trials on these same inputs. */
    audio_pcm_format pair[2],before[2];
    assert(ws63_radio_review_pcm(base,1,pair)==AUDIO_OK);
    for(unsigned d=0;d<2;d++) {
        uint8_t item[67];size_t used=0;
        assert(pair[d].sdu_bytes==320 && pair[d].interval_us==10000);
        assert(audio_ws63_pcm_format_supported(&pair[d])==AUDIO_OK);
        assert(audio_as_encode_pcm_configuration(&pair[d],&owner.ap[d].qos,1,item,sizeof(item),&used)==AUDIO_OK &&
            used==sizeof(item));
    }
    memcpy(before,pair,sizeof(pair));
    static const struct {uint32_t tx,rx,alternative;int blocked;} cases[]={
        {5000,5000,0,1}, {5000,5875,0,1}, {5000,6000,0,0},
        {5000,10000,0,0}, {10000,5000,0,1}, {5000,5000,10000,0}, {5000,5000,5875,1}};
    for(unsigned i=0;i<sizeof(cases)/sizeof(cases[0]);i++) {
        audio_business_contract b=base->business;
        for(unsigned d=0;d<2;d++) {
            audio_business_direction *v=&b.direction[d];
            v->sample_rate_hz=48000;v->valid_bits=24;v->channels=2;
            v->deadline_us=30000;v->playout_target_us=10000;
            v->period_us[0]=v->preferred_period_us=d?cases[i].rx:cases[i].tx;
        }
        if(cases[i].alternative) {
            b.direction[1].period_count=2;b.direction[1].period_us[1]=cases[i].alternative;
        }
        memset(&probe,0,sizeof(probe));
        const ws63_radio_review_input *in=&base->input;
        assert(ws63_radio_planner_review(&probe,in,&b)==AUDIO_OK);
        assert(ws63_radio_planner_finish(&probe,in->snapshot.peer_epoch,in->snapshot.configuration_epoch,
            in->snapshot.captured_us,1)==AUDIO_OK);
        const ws63_radio_review_record *r=&probe.records[0];
        const ws63_radio_review_row *row=&r->rows[1];
        const unsigned reasons=r->decisions[1].reasons;
        assert(row->calls==b.direction[1].period_count && !row->feasible && !r->selected && !r->execution_authorized);
        assert(reasons&(1u<<AUDIO_ADMIT_NATIVE));
        assert(reasons&(1u<<AUDIO_ADMIT_PEER)); /* even when capacity fails first */
        assert(ws63_radio_review_pcm(r,1,pair)==AUDIO_E_STATE && !memcmp(pair,before,sizeof(pair)));
        assert((row->decision==AUDIO_ADMIT_CAPACITY || row->decision==AUDIO_ADMIT_RESOURCE) &&
            (reasons&(1u<<row->decision)));
#ifdef WS63_AUDIO_PCM_SOURCE_SLACK
        /* Local RX is logical direction 1 even on T. A 10 ms alternative
         * defeats this particular all-period bound, not the native refusal. */
        assert(!!(reasons&deadline)==cases[i].blocked);
#else
        assert(!(reasons&deadline));
#endif
    }
#ifdef WS63_AUDIO_PCM_SOURCE_SLACK
    /* A favorable, aligned case at exactly the bound. Reuse the real
     * placement test. Equality allows touching, not overlapping, RX. */
    audio_iob_source_phase_request req={.opening_latest_us=10000,.cutoff_us=20000,
        .blocked_begin_us=9000,.blocked_end_us=11500,.rx_earliest_us=15000,
        .period_us=6000,.minimum_phase_us=250,.preferred_phase_us=2000,.quantum_us=125,
        .source_work_us=3000,.handoff_us=500,.objective=AUDIO_SOURCE_PHASE_MAX_SLACK};
    audio_iob_source_phase_budget fit;
    assert(audio_iob_source_phase_measure(&req,&fit)==AUDIO_OK && fit.source_due_us==11500 &&
        fit.rx_ready_us==15000 && fit.receive_slack_us==0);
    --req.period_us;--req.rx_earliest_us;
    assert(audio_iob_source_phase_measure(&req,&fit)==AUDIO_E_TIMEOUT);
    req.period_us=5000;req.rx_earliest_us=14000;
    /* Even zero projection width leaves less than the job needs. */
    req.blocked_end_us=11000;
    assert(audio_iob_source_phase_measure(&req,&fit)==AUDIO_E_TIMEOUT);
#endif
}
#endif
static audio_iob_service_timing open_model_channel(unsigned role,unsigned *initial_opens)
{
    role_now=role;assert(role_now<2 && initial_opens);now=1000000;
    setup(&channel,&owner,(uint8_t)role_now,40u+role_now);*initial_opens=tx_opens;
    parent.duration_88_ticks=parent.duration_92_ticks=8;
    assert(audio_ws63_pcm_pair(owner.ap)==AUDIO_OK);
    method(&owner,AUDIO_AS_OPEN,0);
    if(role_now) {
#ifdef WS63_AUDIO_PCM_SECURE
        const uint32_t id=3;
#else
        const uint32_t id=0x123456;
#endif
        assert(audio_ws63_pcm_proposal(owner.ap,0,id,parent.reference.remote_tick+
            WS63_AUDIO_IOB_OPEN_LEAD_EVENTS*80u+20u,&sent)==AUDIO_OK);
    }
    if(role_now)assert(ws63_service_channel_event(&channel,owner.generation,WS63_LLCP_RX,AUDIO_IOB_ESTABLISH,&sent,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&channel)==AUDIO_E_BUSY);
    if(!role_now)assert(ws63_service_channel_event(&channel,owner.generation,WS63_LLCP_TX_ACK,AUDIO_IOB_ESTABLISH,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;assert(ws63_service_channel_poll(&channel)==AUDIO_OK && channel.ready && channel.rx.timed && channel.rx.receive_buffer_us==60000);
    audio_iob_service_timing t;assert(audio_ws63_pcm_periodic_timing(&channel.native.wire,&t)==AUDIO_OK &&
        t.anchor_us==channel.native.wire.anchor_delay_us && t.reference_us==(AUDIO_WS63_PERIODIC_HOST_US==2000?6500u:AUDIO_WS63_MIC_BYTES?7125u:7375u) && t.reference_us==channel.native.wire.reference_delay_us);
#ifdef WS63_AUDIO_PCM_BODY_PSK4M
    assert(channel.native.wire.first_frame==1 && channel.native.wire.second_frame==1 &&
        channel.native.wire.first_bw==2 && channel.native.wire.second_bw==2 &&
        channel.native.wire.first_pilot==2 && channel.native.wire.second_pilot==2 &&
        channel.native.wire.event_interval==8 && channel.native.wire.first_max_time==4 &&
        channel.native.wire.second_max_time==4 && t.anchor_us==3125 && t.reference_us==6500);
    audio_iob_wire other_phy=channel.native.wire;other_phy.first_frame=0;
    assert(!audio_ws63_pcm_peer_supported(owner.ap,(uint8_t)role_now,&other_phy));
#endif
    assert(audio_ws63_pcm_peer_supported(owner.ap,(uint8_t)role_now,&channel.native.wire));
    const ws63_radio_review_record *review=&channel.radio_planner.records[0];
    const ws63_radio_review_row *selected_phy=&review->rows[AUDIO_WS63_FRAME];
#ifdef WS63_AUDIO_PCM_BODY_PSK4M
    source_gap_review(review);
#endif
    assert(review->input.tx_body_input && review->input.tx_maximum_sdu==323 &&
        selected_phy->frame_extent[role_now].body_bytes==323);
    assert(selected_phy->feasible && !review->selected && !review->execution_authorized && !selected_phy->quote.proofs &&
        review->input.frame_layout[0].version==1 && review->input.source[0].ready_phase_us==2625 && review->input.source[0].jitter_us==2375 &&
        review->input.source[0].clock_error_us==250 && review->input.accepted.anchor_delay_us==t.anchor_us);
    const audio_iob_timing_limits lower_limits={.version=1,.quantum_us=125,.anchor_max_us=20000,.reference_max_us=20000};
    audio_iob_service_timing lower;
    assert(audio_iob_service_derive(&channel.radio_planner.workspace.service,&lower_limits,&lower,NULL)==AUDIO_OK &&
        lower.reference_us==6500 &&
        (AUDIO_WS63_PERIODIC_HOST_US==2000 ? t.anchor_us==
#ifdef WS63_AUDIO_PCM_BODY_PSK4M
            3125u
#else
            8125u
#endif
            && t.reference_us==lower.reference_us :
         phase_model(lower.anchor_us,lower.reference_us)==AUDIO_E_TIMEOUT &&
         phase_model(t.anchor_us,t.reference_us-125u)==AUDIO_E_TIMEOUT) && phase_model(t.anchor_us,t.reference_us)==AUDIO_OK);
    assert(channel.radio_planner.budget.service.direction[0].sdu[0].ready_earliest_us==250-(int64_t)t.reference_us &&
        channel.radio_planner.budget.service.direction[0].sdu[0].ready_latest_us==5000-(int64_t)t.reference_us);
    audio_as_configuration invalid[2]={owner.ap[0],owner.ap[1]};invalid[0].format=audio_pcm_16k(20000);
    audio_iob_wire untouched,previous;memset(&previous,0xa5,sizeof(previous));untouched=previous;
    assert(audio_ws63_pcm_proposal(invalid,0,0x123456,1000,&untouched)==AUDIO_E_UNSUPPORTED &&
        !memcmp(&untouched,&previous,sizeof(previous)));
    audio_iob_wire wrong=channel.native.wire;++wrong.reference_delay_us;
    assert(!audio_ws63_pcm_peer_supported(owner.ap,(uint8_t)role_now,&wrong));
    return t;
}
#if defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE) && !defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
static void rx_clock_failure_model(void)
{
    static ws63_service_timing probe;
    const ws63_rx_clock_identity id={.sdu=5,.counter=5,.group=5,.native_base=5,
        .stream=1,.rx_epoch=1,.native_epoch=1,.host_us=now,.event=5,.sed_group=5};
    audio_radio_instant target=rx_task_sample.remote;target.coarse=(target.coarse+32u)&AUDIO_RADIO_MASK;
    ws63_task_clock_capture good={.valid=1,.time_valid=1,.phase=WS63_CLOCK_COMPLETE,
        .result=AUDIO_OK,.reference_sequence=8,.before_us=rx_task_sample.before_us,
        .after_us=rx_task_sample.after_us,.latch={.valid=1,.polls=2,.requested=1}};
    rx_task_capture=good;
    assert(ws63_service_timing_project_rx(&probe,0,owner.generation,target,&id)==AUDIO_OK);
    audio_radio_task_window saved=probe.projected;
    assert(probe.rx_clock.attempts==1 && probe.rx_clock.succeeded==1 && !probe.rx_clock.used);
    const audio_result results[]={AUDIO_E_BUSY,AUDIO_E_TIMEOUT,AUDIO_E_STALE,AUDIO_E_TIMEOUT};
    const uint8_t phases[]={WS63_CLOCK_LATCH,WS63_CLOCK_LATCH,WS63_CLOCK_REFERENCE,WS63_CLOCK_SPAN};
    for(unsigned n=0;n<6;n++) {
        rx_task_capture=good;
        if(n<4) {
            rx_task_result=results[n];rx_task_capture.result=results[n];rx_task_capture.phase=phases[n];
            rx_task_capture.latch=(ws63_clock_latch_capture){.valid=1,.initial=n?0:UINT32_C(0x80000000),
                .last=UINT32_C(0x80000000),.polls=(uint16_t)(n==1?256:0),.requested=(uint8_t)(n==1)};
        } else { rx_task_result=AUDIO_OK;rx_task_sample.remote.coarse^=1u; }
        assert(ws63_service_timing_project_rx(&probe,0,owner.generation,target,&id)!=AUDIO_OK);
        if(n>=4)rx_task_sample.remote.coarse^=1u;
        assert(!memcmp(&probe.projected,&saved,sizeof(saved)) && !probe.busy);
        assert(probe.rx_clock.current.sample_valid==(n>=4) && probe.rx_clock.current.stage==(n>=4?2:1));
        if(n<4)assert(!probe.rx_clock.current.sample.reference.generation); /* never stale prior success */
    }
    assert(probe.rx_clock.attempts==7 && probe.rx_clock.failed[0]==4 && probe.rx_clock.failed[1]==2 &&
        probe.rx_clock.used==4 && probe.rx_clock.overflow==2 && probe.clock_errors==6 && probe.rx_mapped==1 &&
        probe.rx_clock.cause[0][WS63_REJECT_BUSY]==1 && probe.rx_clock.cause[0][WS63_REJECT_EXPIRED]==2 &&
        probe.rx_clock.cause[0][WS63_REJECT_STALE]==1 && probe.rx_clock.cause[1][WS63_REJECT_DATA]==2);
    for(unsigned n=0;n<4;n++)assert(probe.rx_clock.records[n].identity.stream==1 &&
        probe.rx_clock.records[n].identity.sdu==5 && probe.rx_clock.records[n].parent==owner.generation);
    probe.busy=1;unsigned calls=rx_task_calls;
    assert(ws63_service_timing_project_rx(&probe,0,owner.generation,target,&id)==AUDIO_E_CONTEXT && rx_task_calls==calls);
    probe.busy=0;
    assert(ws63_service_timing_project_rx(&probe,0,owner.generation,target,NULL)==AUDIO_E_ARGUMENT && rx_task_calls==calls);
    assert(ws63_service_timing_project_rx(NULL,0,owner.generation,target,&id)==AUDIO_E_ARGUMENT && rx_task_calls==calls);
    /* Parent-lifetime ledger keeps old source identity; new source uses a new
     * per-call borrow, never an old clock sample. Ordinary callers not traced. */
    ws63_rx_clock_identity next=id;next.stream=2;next.rx_epoch=2;
    rx_task_capture=good;rx_task_result=AUDIO_OK;
    assert(ws63_service_timing_project_rx(&probe,0,owner.generation,target,&next)==AUDIO_OK &&
        probe.rx_clock.attempts==8 && probe.rx_clock.succeeded==2 && probe.rx_clock.records[0].identity.stream==1);
    assert(ws63_service_timing_project(&probe,0,owner.generation,target)==AUDIO_OK && probe.rx_clock.attempts==8);
#ifdef WS63_AUDIO_PCM_RX_CLOCK_BUDGET
    rx_task_capture=good;
    rx_task_capture.latch.polls=300;
    rx_task_capture.continuation=(ws63_clock_continuation){.valid=1,.stop=WS63_CLOCK_CONTINUE_COMPLETE,
        .checks=44,.busy_at_256=UINT32_C(0x80000000),.checked_us=good.after_us,.ready_word=rx_task_sample.local_tick,.final_reads=1};
    for(unsigned n=0;n<3;n++) {
        next.counter=next.sdu=next.group=6u+n;
        assert(ws63_service_timing_project_rx(&probe,0,owner.generation,target,&next)==AUDIO_OK);
    }
    assert(probe.rx_clock.continued==3 && probe.rx_clock.completed==3 && probe.rx_clock.usable==3 &&
        probe.rx_clock.stops[WS63_CLOCK_CONTINUE_COMPLETE]==3 && probe.rx_clock.rescue_used==2 &&
        probe.rx_clock.rescued[0].identity.counter==6 && probe.rx_clock.rescued[1].identity.counter==7 &&
        probe.rx_clock.rescued[0].sample_valid && probe.rx_clock.rescued[0].result==AUDIO_OK);
    rx_task_capture.phase=WS63_CLOCK_SPAN;rx_task_capture.result=rx_task_result=AUDIO_E_TIMEOUT;
    rx_task_capture.after_us=rx_task_capture.before_us+1001u;rx_task_capture.span_over=1;
    assert(ws63_service_timing_project_rx(&probe,0,owner.generation,target,&next)==AUDIO_E_TIMEOUT &&
        probe.rx_clock.continued==4 && probe.rx_clock.completed==4 && probe.rx_clock.usable==3 &&
        probe.rx_clock.rescue_used==2 && probe.rx_clock.current.sample_valid==0);
    rx_task_capture=good;rx_task_result=AUDIO_OK;
#endif
    probe.rx_clock.attempts=UINT32_MAX;
    assert(ws63_service_timing_project_rx(&probe,0,owner.generation,target,&id)==AUDIO_OK &&
        probe.rx_clock.attempts==UINT32_MAX && probe.rx_clock.saturated);
    rx_task_capture=(ws63_task_clock_capture){0};
}
#endif
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
static void rx_copy_failure_model(void)
{
    uint64_t saved_now=now;now=rx_task_sample.after_us+500u;
    static ws63_service_timing probe;
    const ws63_rx_clock_identity id={.sdu=5,.counter=5,.group=5,.native_base=5,
        .stream=1,.rx_epoch=1,.native_epoch=1,.host_us=now,.event=5,.sed_group=5};
    audio_radio_instant target=rx_task_sample.remote;target.coarse=(target.coarse+32u)&AUDIO_RADIO_MASK;
    unsigned host_before=rx_task_calls,queries_before=controller_queries;
    assert(ws63_service_timing_project_rx(&probe,0,owner.generation,target,&id)==AUDIO_OK);
    audio_radio_task_window saved=probe.projected;
    assert(probe.rx_clock.current.provider.valid && probe.rx_clock.current.sample_valid);
    const audio_result errors[]={AUDIO_E_BUSY,AUDIO_E_STALE,AUDIO_E_TIMEOUT,AUDIO_E_CONTEXT};
    for(unsigned n=0;n<6;n++) {
        if(n<4)rx_task_result=errors[n];else rx_task_sample.remote.coarse^=1u;
        assert(ws63_service_timing_project_rx(&probe,0,owner.generation,target,&id)!=AUDIO_OK);
        if(n>=4)rx_task_sample.remote.coarse^=1u;
        assert(!memcmp(&probe.projected,&saved,sizeof(saved)) && !probe.busy);
        assert(probe.rx_clock.current.sample_valid==(n>=4));
        if(n<4)assert(!probe.rx_clock.current.sample.reference.generation);
        rx_task_result=AUDIO_OK;
    }
    assert(rx_task_calls==host_before && controller_queries==queries_before+7u &&
        probe.rx_clock.attempts==7 && probe.rx_clock.failed[0]==4 && probe.rx_clock.failed[1]==2 &&
        probe.rx_clock.used==4 && probe.rx_clock.overflow==2 && probe.rx_clock.succeeded==1 &&
        probe.rx_clock.provider_reason[WS63_CC_OK]==3 && probe.rx_clock.provider_reason[WS63_CC_REFERENCE]==4);
    probe.busy=1;
    assert(ws63_service_timing_project_rx(&probe,0,owner.generation,target,&id)==AUDIO_E_CONTEXT);
    probe.busy=0;
    assert(ws63_service_timing_project_rx(&probe,0,owner.generation,target,NULL)==AUDIO_E_ARGUMENT &&
        controller_queries==queries_before+7u && rx_task_calls==host_before);
    ws63_rx_clock_identity next=id;next.stream=2;next.rx_epoch=2;
    assert(ws63_service_timing_project_rx(&probe,0,owner.generation,target,&next)==AUDIO_OK &&
        probe.rx_clock.attempts==8 && probe.rx_clock.records[0].identity.stream==1);
    unsigned q=controller_queries;
    assert(ws63_service_timing_project(&probe,0,owner.generation,target)==AUDIO_OK &&
        rx_task_calls==host_before+1u && controller_queries==q && probe.rx_clock.attempts==8);
    now=saved_now;
}
#endif
int main(int argc,char **argv)
{
    assert(argc==2);unsigned role=(unsigned)strtoul(argv[1],NULL,10),created=0;
    audio_iob_service_timing t=open_model_channel(role,&created);
    const audio_backend backend={.capabilities=AUDIO_BACKEND_REQUIRED|AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT,.tx_credits=2,
        .lock=lock,.unlock=unlock,.in_isr=interrupt,.now_us=clock_now,.request=request,.transmit=transmit};
    const audio_callbacks callbacks={.receive=app_rx,.consume=app_sink,.sent=app_sent};
    assert(audio_core_init(&core,&backend,&callbacks)==AUDIO_OK);
    for(audio_operation op=AUDIO_DISCOVER;op<=AUDIO_ENABLE;op=(audio_operation)(op+1))operation(op);
    capture();
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
    rx_copy_failure_model();
#elif defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
    rx_clock_failure_model();
#endif
    ws63_native_rx old={0};audio_stream_handle old_stream={0};
    for(unsigned cycle=0;cycle<2;cycle++) {
        generation=cycle+1u;sequence=(uint16_t)(cycle?13:5);current_group=sequence;
        uint64_t group_begin=group5_begin+(current_group-5u)*10000u;now=group_begin-t.reference_us-1000;
#ifdef WS63_T_PREPARE_LEAD_US
        if(role_now)now-=2000u;
#endif
        operation(AUDIO_START);
        const audio_callbacks bridge={.receive=media_rx,.sent=media_sent};
        assert(ws63_service_channel_media_context(&channel,generation,&bridge,&core)==AUDIO_OK);
        uint8_t start[]={AUDIO_AS_START,1,2},answer[6];uint16_t answer_length=sizeof(answer);
        assert(!audio_as_owner_method(&owner,owner.generation,17,0,start,sizeof(start),answer,&answer_length) && !answer[3]);
        assert(ws63_service_channel_poll(&channel)==AUDIO_OK);
        assert(ws63_service_channel_source_start(&channel,generation)==AUDIO_OK && tx_opens==created+1u);
        audio_stream_handle tx,receive;assert(audio_get_streams(&core,&tx,&receive)==AUDIO_OK);
        if(cycle){uint32_t stale=channel.stale_media_rx;native_rx(&old,native_user);assert(channel.stale_media_rx==stale+1u);
            uint32_t ticket=0;assert(audio_submit(&core,old_stream,pcm,320,now,&ticket)==AUDIO_E_STALE);}
        uint64_t source_due=0,producer=0;
        assert(ws63_service_timing_origin(&channel.timing,0,3,owner.generation,&channel.native.wire,!role_now,
            channel.native.origin_group,&source_due,&producer)==AUDIO_OK && channel.timing.choice.counter==current_group &&
            channel.timing.source_budget.phase_us>=AUDIO_WS63_PERIODIC_SOURCE_MIN_PHASE_US &&
            channel.timing.source_budget.source_end_us<=channel.timing.choice.through_us &&
            channel.timing.source_budget.rx_ready_us<=channel.timing.source_rx.earliest_us);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        uint64_t prior=channel.timing.source_rx.latest_us-10000u;
        assert(channel.timing.source_budget.source_due_us>=prior+AUDIO_WS63_PERIODIC_HANDOFF_US &&
               channel.timing.source_budget.source_due_us<prior+AUDIO_WS63_PERIODIC_RESPONSE_US);
        ws63_service_timing *grid=&channel.timing;
        uint64_t end=grid->choice.through_us;
        assert(grid->turn.prepare_us==source_due && grid->turn.first_pdu==current_group);
#ifdef WS63_T_PREPARE_LEAD_US
        uint64_t opening=grid->choice.after_us;
        if(role_now) {
            assert(source_due+1500u==opening && source_due>=now+1000u &&
                source_due+500u<=grid->source_rx.earliest_us-10000u && source_due>end-10000u);
            assert(ws63_service_timing_window_open(grid,owner.generation,generation,source_due,0,source_due)==-1);
            assert(!ws63_service_timing_turn_preload(grid,owner.generation,generation,source_due,0,opening));
            assert(grid->turn.decision==TURN_EARLY && !grid->turn.ticket);
            assert(ws63_service_timing_turn_preload(grid,owner.generation,generation,source_due,0,opening+1u));
            assert(grid->turn.expected==current_group);
        } else assert(source_due==opening+250u);
#endif
        assert(!ws63_service_timing_turn(grid,owner.generation,generation,source_due,0,source_due));
        assert(!ws63_service_timing_turn(grid,owner.generation+1,generation,source_due,0,end-1));
        assert(!ws63_service_timing_turn(grid,owner.generation,generation+1,source_due,0,end-1));
        assert(!ws63_service_timing_turn(grid,owner.generation,generation,source_due,0,end+1));
        assert(!ws63_service_timing_turn(grid,owner.generation,generation,source_due,2,end));
        assert(ws63_service_timing_turn(grid,owner.generation,generation,source_due,2,end+20000));
        assert(grid->turn.expected==current_group+2 && grid->turn.ordinal==2);
        assert(ws63_service_timing_turn(grid,owner.generation,generation,source_due,0,end-1));
        assert(grid->turn.expected==current_group && !grid->turn.ticket);
#elif defined(WS63_AUDIO_PCM_SOURCE_SLACK)
        assert(channel.timing.source_budget.source_due_us>=channel.timing.source_rx.latest_us-10000u+AUDIO_WS63_PERIODIC_RESPONSE_US);
#endif
        now=source_due+1000; /* fixture job takes1ms, NOT its3ms declared maximum */
#ifdef WS63_T_PREPARE_LEAD_US
        if(role_now) {
            /* The old START query is too late to arm this T scratch.
             * A late search must select the next whole group. */
            ws63_service_timing late=*grid;
            uint64_t next_due=0;
            assert(ws63_service_timing_origin(&late,0,3,owner.generation,&channel.native.wire,0,
                channel.native.origin_group,&next_due,&producer)==AUDIO_OK);
            assert(late.choice.counter==current_group+1 && next_due==late.choice.after_us-1500u);
            now=grid->source_budget.source_due_us+1000u;
        }
#endif
        for(unsigned i=0;i<320;i++)pcm[i]=value(i);
        rx_task_result=AUDIO_E_BUSY;
        assert(ws63_service_channel_submit_origin(&channel,generation,900,pcm,320,now,now+100000)==AUDIO_E_BUSY &&
            !tx_inflight && core.stats.credits==2 && ws63_service_tx_quiet(&channel.tx_sdus)==AUDIO_OK);
        rx_task_result=AUDIO_OK;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        /* The exact same receipt selects the current group. An appointment
         * for its successor must fail before TXPD publication, never slide. */
        grid->turn.expected=current_group+1;grid->turn.ticket=902;
        uint64_t original_after=grid->turn.after_us;
        assert(ws63_service_channel_submit_origin(&channel,generation,902,pcm,320,now,now+100000)==AUDIO_E_STALE);
        assert(grid->turn.anchor_pdu==current_group && grid->turn.after_us==original_after);
        assert(grid->turn.different==cycle+1u && grid->turn.stale==cycle+1u && !grid->turn.ticket &&
            !tx_inflight && core.stats.credits==2 && ws63_service_tx_quiet(&channel.tx_sdus)==AUDIO_OK);
        assert(ws63_service_timing_turn(grid,owner.generation,generation,source_due,0,end-1));
#endif
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE
        unsigned old_latches=rx_task_calls,old_queries=controller_queries;
        rx_task_result=AUDIO_E_STALE;
        assert(ws63_service_channel_submit_origin(&channel,generation,901,pcm,320,now,now+100000)==AUDIO_E_STALE &&
            !tx_inflight && core.stats.credits==2 && ws63_service_tx_quiet(&channel.tx_sdus)==AUDIO_OK);
        rx_task_result=AUDIO_OK;
#endif
        uint32_t ticket=0;assert(audio_submit(&core,tx,pcm,320,now,&ticket)==AUDIO_OK);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        grid->turn.ticket=ticket;
        assert(!ws63_service_timing_turn(grid,owner.generation,generation,source_due,0,end-1));
#endif
        assert(audio_poll(&core)==AUDIO_OK &&
            core.stats.credits==1 && tx_inflight && channel.timing.tx_accepted==1 && submitted.target.counter==current_group);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        assert(!grid->turn.ticket && grid->turn.matched==cycle+1u && grid->turn.different==cycle+1u);
#endif
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE
        assert(rx_task_calls==old_latches && controller_queries>old_queries &&
            channel.timing.tx[0].controller.after_us<now && channel.timing.tx[0].controller_result==AUDIO_OK);
#endif
        memset(pcm,0xd7,sizeof(pcm)); /* only the component-owned view survives */
        uint32_t frame=0;const audio_iob_direction phy={.frame=AUDIO_WS63_FRAME,.bandwidth=AUDIO_WS63_BANDWIDTH,.pilot=AUDIO_WS63_PILOT,.pdu_max=327,
            .storage_bytes=327+AUDIO_WS63_MIC_BYTES};assert(audio_ws63_radio_airtime(NULL,&phy,&frame)==AUDIO_OK);
        complete_us=group_begin+(role_now?0u:channel.native.wire.first_max_time*125u)+frame+500u;now=complete_us;
        ws63_native_rx input={.generation=owner.generation,.handle=3,.stream_epoch=rx_epoch,.metadata_valid=1,
            .status=0x8000,.length=323,.native_base=current_group,.native_event=sequence,.group_counter=sequence};
        memcpy(input.payload,owned_body,323);
#ifdef WS63_RX_FIFO_WAIT
#ifdef WS63_RX_NOTIFY_STAGE
        input.notify_stage=WS63_STAGE_PERIODIC;
#endif
        input.enqueue_before_us=now-4029u;input.enqueue_after_us=now-4028u;input.dequeued_us=now;
        input.wake=(ws63_rx_wake_trace){.notify_token=215,.notify_post=215,.take_token=216,
            .take_post=216,.valid=1,.state=WS63_RX_PENDING|WS63_RX_ACTIVE,.route=WS63_RX_WAKE_ACTIVE};
#endif
        for(unsigned bad=0;bad<2;bad++) {
            ws63_native_rx malformed=input;
            if(bad)malformed.payload[0]|=2;else malformed.payload[2]=1;
            native_rx(&malformed,native_user);
            assert(received==cycle && !channel.rx.stats.used && !core.stats.rx_used && !channel.fault);
        }
#ifdef WS63_RX_NOTIFY_STAGE
#ifdef WS63_TURN_OLD_AXIS
        /* Same native head, except the second stream sees an old epoch.
         * Never charge a stale witness to a fresh admission. */
        channel.fifo_wait[cycle].first=(struct ws63_rx_delay){
            .counter=input.native_base,.queued_us=input.enqueue_after_us,.seen_us=now-500u,
            .parent=input.generation,.stream=generation,.epoch=cycle?rx_epoch-1u:rx_epoch,
            .handle=input.handle,.reason=6,.edge=1};
#endif
#endif
        native_rx(&input,native_user);old=input;old_stream=tx;
#ifdef WS63_RX_FIFO_WAIT
#ifdef WS63_RX_NOTIFY_STAGE
        input.notify_stage=WS63_STAGE_PUBLIC;
#endif
        input.enqueue_after_us=now-250u;input.wake.notify_post=216;input.wake.notify_token=216;
#endif
        native_rx(&input,native_user); /* same standard identity: never double-deliver */
#ifdef WS63_RX_FIFO_WAIT
        const ws63_rx_fifo_wait *fifo=&channel.fifo_wait[cycle];
        assert(!channel.fifo_overflow && fifo->stream==generation && fifo->epoch==rx_epoch &&
               fifo->samples==2 && fifo->samples==channel.rx.causes.push_attempts && !fifo->errors &&
               fifo->bins[1]==1 && fifo->bins[5]==1 && fifo->max_us==4028 && fifo->event==sequence &&
               fifo->notify_post==215 && fifo->take_post==216 && fifo->route==WS63_RX_WAKE_ACTIVE &&
               fifo->same==1 && fifo->cross==1 && !fifo->unknown);
#ifdef WS63_RX_NOTIFY_STAGE
#ifdef WS63_TURN_OLD_AXIS
        assert(!fifo->first.reason && fifo->unresolved==(cycle!=0) &&
               fifo->deferred[5]==(cycle==0) && fifo->by_edge[1]==(cycle==0) &&
               !fifo->without_check && !fifo->late_deferred[5]);
#endif
        assert(fifo->phase[1][1]==1 && fifo->phase[0][2]==1 && !fifo->late &&
            !fifo->at_take && !fifo->after_take && !fifo->no_target);
#endif
#endif
        assert(channel.rx.stats.accepted==1 && !channel.rx.stats.delivered && received==cycle);
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE
        assert(rx_task_calls==old_latches && controller_queries>old_queries &&
            channel.rx_identity.sample[0].controller_result==AUDIO_OK);
#endif
        uint64_t due=0;assert(ws63_service_channel_next_delivery(&channel,generation,&due)==AUDIO_OK && due>now);
        now=due-1;assert(ws63_service_channel_poll(&channel)==AUDIO_OK && received==cycle);
        now=due;assert(ws63_service_channel_poll(&channel)==AUDIO_OK && audio_poll(&core)==AUDIO_OK && received==cycle+1u);
        play_us=complete_us+60000u;assert(core.next_playout==play_us && core.next_playout!=due+60000u && consumed==cycle);
        operation(AUDIO_STOP);assert(core.state==AUDIO_STOPPING && stop_token);
        assert(ws63_service_channel_poll(&channel)==AUDIO_E_BUSY && channel.ready && tx_live && tx_inflight);
        uint32_t stopped=channel.rx_stopped;native_rx(&old,native_user);assert(channel.rx_stopped==stopped+1u);
#ifdef WS63_RX_FIFO_WAIT
        assert(fifo->samples==2 && !fifo->errors);
#endif
        now=play_us;assert(audio_poll(&core)==AUDIO_OK && consumed==cycle+1u && core.state==AUDIO_STOPPING);
        test_returns[0]=(ws63_native_tx_result){.generation=owner.generation,.source_generation=generation,
            .ticket=ticket,.length=323,.result=AUDIO_E_TX_UNCONFIRMED,.wire_counter=current_group,.targeted=1,
            .target_wire_counter=current_group,.generated_valid=1};
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        test_returns[0].collection_valid=1;test_returns[0].accepted_valid=1;
        test_returns[0].collect_after_us=now-1;
        test_returns[0].submitted_us=now;test_returns[0].accepted_us=now;
        test_returns[0].collect_through_us=now+cycle*500u;
#endif
        test_return_count=1;test_return_cursor=0;tx_inflight=tx_done=0;
        assert(ws63_service_channel_poll(&channel)==AUDIO_OK && channel.ready && tx_live && tx_paused &&
            ws63_service_tx_quiet(&channel.tx_sdus)==AUDIO_OK);
        assert(audio_backend_complete(&core,stop_gen,stop_token,AUDIO_OK)==AUDIO_OK && audio_poll(&core)==AUDIO_OK &&
            core.state==AUDIO_READY && core.stats.credits==2 && sent_count==cycle+1u && !core.stats.rx_used);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        const ws63_queue_slack *queue=&channel.queue_slack[cycle];
        assert(!channel.queue_slack_overflow && queue->stream==generation && !queue->invalid &&
               queue->valid==1 && queue->bins[cycle?2:0]==1 && queue->min_us==cycle*500u);
#endif
    }
    method(&owner,AUDIO_AS_RELEASE,0);assert(ws63_service_channel_poll(&channel)==AUDIO_E_BUSY);
    retired=1;assert(ws63_service_channel_poll(&channel)==AUDIO_OK && !channel.ready && !tx_live && tx_opens==created+1u);
    operation(AUDIO_RELEASE);
    printf("NORMAL_BODY_PERIODIC_MODEL role=%u mic_query=%u A=%u R=%u formal=%u consume=%u retired=%u STOP_START=2 path_open=1; native/transport/clock/security fixtures, no RF/calibration proof\n",
        role_now,AUDIO_WS63_MIC_BYTES,t.anchor_us,t.reference_us,received,consumed,sent_count);
    return 0;
}
