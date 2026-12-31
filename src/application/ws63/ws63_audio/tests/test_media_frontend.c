#define WS63_TEST_UPDATE_FRONTEND 1
#define WS63_TEST_MEDIA_INSTALL 1
#define WS63_TEST_MEDIA_FRONTEND 1
#define main retained_empty_frontend_models
#ifdef WS63_AUDIO_PCM_TX_RESERVE
static void active_phase_return(unsigned side);
#endif
#include "test_update_install.c"
#undef main
#include "media_install_stubs.h"
#include "audio_internal.h"
#include "receive_budget_fixture.h"
static audio_context context;
static unsigned submit_views;
static unsigned returned_callbacks;
static uintptr_t core_lock(void *u) { (void)u;return 0; }
static void core_unlock(void *u,uintptr_t key) { (void)u;(void)key; }
static int core_isr(void *u) { (void)u;return (int)irq; }
static void modeled_receive(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{ (void)u;(void)h;(void)p;(void)i;++returned_callbacks; }
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
static uint64_t core_now(void *u) { (void)u;return now; }
#endif
static void media_frontend_setup(void)
{
    context=(audio_context){.state=AUDIO_STREAMING,.generation=21};
    context.backend.lock=core_lock;context.backend.unlock=core_unlock;
    context.backend.in_isr=core_isr;
    context.callbacks.receive=modeled_receive;
    service.media_context=&context;service.media_enabled=service.receiving=service.transmitting=1;
    service.stream_generation=21;service.rx_epoch=1;service.rx.timed=1;
    service.timing.tx_accepted=service.rx.stats.delivered=5;
#ifdef WS63_TEST_REAL_TIMING_REANCHOR
    channel.wire.reference_delay_us=channel.wire.anchor_delay_us=10000u;
    service.wire=channel.wire;channel.plan.plan.negotiated=channel.wire;
    label(4);label(5);label_owner.labels[5].valid=0;
    memset(&service.timing.turn,0,sizeof(service.timing.turn));
    service.timing.source_generation=service.stream_generation;
    service.timing.turn.used=1;
    service.timing.turn.parent=service.generation;
    service.timing.turn.stream=service.stream_generation;
    service.timing.turn.rows[0].stream=service.stream_generation;
    service.timing.turn.first_pdu=cursor.next_group;
    service.timing.turn.anchor_pdu=cursor.next_group;
    service.timing.turn.anchor_group=channel.origin_group;
    service.timing.turn.anchor_tick=channel.wire.instant;
    service.timing.turn.prepare_us=now;
    service.timing.turn.period_us=10000u;
    service.timing.turn.expected=cursor.next_group+30u;
    service.timing.turn.ticket=77u;
#endif
}
static void media_frontend_group(uint64_t group)
{
    audio_periodic_slot *p=&service.rx.slots[0];p->group=group;p->active=0;service.rx.busy=1;
    audio_rx_info info=frame_info((uint16_t)p->group,now-10u,now);
    /* Controlled completed-consumer boundary; real callback routing has its
     * independent actual service model and final firmware link audit. */
    context.rx[0]=(audio_rx_slot){.state=1,.info=info};
    service.update.formal_valid=0;
    ws63_service_update_delivered(&service,(audio_stream_handle){21,2},p->bytes,&info);
    assert(!service.update.formal_valid); /* Host/core acceptance is not return */
    context.rx[0].state=2; /* completed consumer is an explicit MODEL boundary */
    ws63_service_update_delivered(&service,(audio_stream_handle){21,2},p->bytes,&info);
    assert(service.update.formal_valid);
    service.rx.busy=0;++service.timing.tx_accepted;++service.rx.stats.delivered;
}
static void media_frontend_frame(void)
{ media_frontend_group(service.update.record[service.update.used-1u].origin); }
static void first_retired(void)
{
    frontend_setup(0);radio_read_delay=release_delay=0;
    for(unsigned n=0;n<100 && !service.update.radio_wait;n++) {
        assert(ws63_service_update_poll(&service,0)==AUDIO_OK);
        if(m.core.sent && !m.core.acked) {
            assert(audio_iob_update_on_event(&m.core,9,7,m.core.sequence,AUDIO_UPDATE_TX_ACK,
                m.core.tx_opcode,NULL,now,m.core.deadline_us)==AUDIO_OK);
            m.select.control_acked=1;
        }
        if(published && !programmed.verified) {
            media_frontend_group(programmed.last_old_group+1u);native_finish();
        }
    }
    assert(service.update.used==1 && service.update.radio_wait && !service.update.formal_valid);
    assert(ws63_service_update_quiet(&service) && !m.core.active && !m.core.finished);
}
static void retirement_boundaries(void)
{
    first_retired();ws63_service_update_record *v=&service.update.record[0];
    assert(now==v->completed_us && now==v->barrier_us);
    /* Same-us pre-barrier callbacks were discarded; a subsequent actual
     * borrowed consumer at that same timestamp is accepted, without delaying
     * the media or sliding either timeline. */
    ++radio_valid;assert(ws63_service_update_poll(&service,0)==AUDIO_OK && service.update.radio_wait);
    media_frontend_frame();assert(service.update.formal_us==v->barrier_us);
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && !service.update.radio_wait);
    assert(v->formal_us==v->barrier_us && v->radio_us==v->formal_us);
    first_retired();media_frontend_frame();++radio_valid;
    uint64_t deadline=service.update.deadline_us;
    /* A read entered before the deadline but completed at it cannot publish
     * continuation or roll a new two-second budget forward. */
    radio_read_delay=deadline-now;
    assert(ws63_service_update_poll(&service,0)==AUDIO_E_TIMEOUT);
    assert(service.update.radio_wait && !service.update.done && !service.update.record[0].radio_us);
    assert(service.update.deadline_us==deadline && service.needs_parent_close && ws63_service_update_quiet(&service));
    first_retired();media_frontend_frame();++radio_valid;
    now=v->completed_us-1u;
    assert(ws63_service_update_poll(&service,0)==AUDIO_E_DATA && service.needs_parent_close);
    assert(!service.update.record[0].radio_us && ws63_service_update_quiet(&service));
}
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
static void deferred_BODY_return(void)
{
    first_retired();ws63_service_update_record *v=&service.update.record[0];
    memset(context.rx,0,sizeof(context.rx)); /* earlier native-consumer fixture */
    context.format=audio_pcm_default_format();context.backend.now_us=core_now;
    context.backend.capabilities=AUDIO_BACKEND_REQUIRED|AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT;
    audio_stream_handle h={21,2};audio_periodic_slot *p=&service.rx.slots[0];
    p->group=v->origin;p->active=0;service.rx.busy=1;
    audio_rx_info info=frame_info((uint16_t)p->group,now-10u,now);
    info.delivery.observed_us=now;
    audio_result admitted=audio_backend_receive(&context,h,p->bytes,&info);
    if(admitted!=AUDIO_OK)fprintf(stderr,"BODY deferred fixture ingress=%d state=%u format=%u now=%llu invalid=%llu late=%llu duplicate=%llu\n",
        admitted,(unsigned)context.state,context.format.sdu_bytes,(unsigned long long)now,
        (unsigned long long)context.stats.rx_invalid,(unsigned long long)context.stats.rx_late,(unsigned long long)context.stats.rx_duplicate);
    assert(admitted==AUDIO_OK);
    ws63_service_update_delivered(&service,h,p->bytes,&info);
    assert(!service.update.formal_valid);service.rx.busy=0;
    ++radio_valid;
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && service.update.radio_wait && !service.update.formal_valid);
    unsigned before=returned_callbacks;
    assert(audio_poll(&context)==AUDIO_OK && returned_callbacks==before+1u);
    assert(audio_backend_rx_returned(&context,h,&info)==AUDIO_OK);
    now+=5; /* query is an upper observation bound, not exact callback time */
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && !service.update.radio_wait);
    assert(v->formal_group==p->group && v->formal_queued_us==v->barrier_us && v->formal_us==now &&
        v->formal_queued_us<v->formal_us && !service.update.formal_pending.valid);
}
#endif
#ifdef WS63_TEST_REAL_TIMING_REANCHOR
#define TIMING_SUBMIT_FN(name) __wrap_##name
audio_result ws63_native_llcp_task_clock(uint16_t acb,uint32_t g,ws63_radio_task_sample *out)
{
    assert(acb==1 && g==9 && !irq && out);
    parent.reference.observed_us=now;
    *out=(ws63_radio_task_sample){.reference=parent.reference,.local_tick=parent.reference.local_tick,
        .remote={parent.reference.remote_tick,0},.before_us=now,.after_us=now};
    return AUDIO_OK;
}
#else
#define TIMING_SUBMIT_FN(name) name
#endif
audio_result TIMING_SUBMIT_FN(ws63_service_timing_submit)(ws63_service_timing *s,uint16_t acb,uint16_t h,uint32_t g,
    const audio_iob_wire *w,unsigned first,uint64_t origin,uint32_t stream,uint32_t ticket,
    const uint8_t *pcm,uint16_t length,uint64_t generated,uint64_t deadline)
{
    (void)first;(void)origin;(void)ticket;(void)pcm;(void)length;(void)generated;(void)deadline;
    assert(s==&service.timing && acb==1 && h==4 && g==9 && stream==21 && w==&channel.wire);
    return AUDIO_E_NO_CREDIT;
}
audio_result TIMING_SUBMIT_FN(ws63_service_timing_submit_cutover)(ws63_service_timing *s,uint16_t acb,uint16_t h,uint32_t g,
    const audio_iob_collect_cutover *t,unsigned first,uint32_t stream,uint32_t ticket,
    const uint8_t *pcm,uint16_t length,uint64_t generated,uint64_t deadline)
{
    (void)first;(void)ticket;(void)pcm;(void)length;(void)generated;(void)deadline;
    assert(s==&service.timing && acb==1 && h==4 && g==9 && stream==21 &&
        t->new_origin>t->old_origin && t->before==&channel.wire && t->after==&m.core.prepared.establish);
    ++submit_views;return AUDIO_E_NO_CREDIT;
}
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
audio_result TIMING_SUBMIT_FN(ws63_service_timing_submit_periodic_cutover)(ws63_service_timing *s,uint16_t acb,
    const audio_iob_collect_cutover *t,unsigned first,ws63_service_tx *owner,const ws63_service_tx_sdu *r)
{
    assert(owner==&service.tx_sdus && r->geometry.max_sdu_bytes==320 && r->parent==9 && r->handle==4);
    return TIMING_SUBMIT_FN(ws63_service_timing_submit_cutover)(s,acb,r->handle,r->parent,t,first,r->generation,r->ticket,
        r->data,r->length,r->generated_us,r->deadline_us);
}
audio_result TIMING_SUBMIT_FN(ws63_service_timing_submit_periodic)(ws63_service_timing *s,uint16_t acb,
    const audio_iob_wire *w,unsigned first,uint64_t origin,ws63_service_tx *owner,const ws63_service_tx_sdu *r)
{
    assert(owner==&service.tx_sdus && r->geometry.max_sdu_bytes==320);
    return TIMING_SUBMIT_FN(ws63_service_timing_submit)(s,acb,r->handle,r->parent,w,first,origin,r->generation,r->ticket,
        r->data,r->length,r->generated_us,r->deadline_us);
}
#endif
#undef TIMING_SUBMIT_FN
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_TURN_OLD_AXIS)
/* The transport is modelled, but parameter acceptance, deferred IND,
 * and the two different ACK owners are real. */
static audio_result old_validate(void *user,const audio_iob_wire *w)
{ (void)user;assert(w && w->tag==0);return AUDIO_OK; }
static audio_result old_send(void *user,uint16_t op,const audio_iob_wire *w)
{ assert(op==AUDIO_IOB_PARAMETERS_RSP);return old_validate(user,w); }
static audio_result old_quiet(void *user)
{ (void)user;return label_owner.acked?AUDIO_OK:AUDIO_E_BUSY; }
static void active_phase_return(unsigned side)
{
    ws63_service_timing *t=&service.timing;
    t->turn.parent=service.generation;t->turn.stream=service.stream_generation;
    t->turn.anchor_tick=service.wire.instant;
    ws63_service_update_record *v=&service.update.record[1];
    uint64_t group=v->formal_group;
    if(side) { assert(!ws63_service_update_rejoined(&service,group,now));return; }

    /* Both jobs really committed, including actual Host completion and
     * delivery under the replacement epoch. Break one witness at a time. */
    assert(ws63_service_update_rejoined(&service,group,now));
    assert(!ws63_service_update_rejoined(&service,group-1u,now));
    assert(!ws63_service_update_rejoined(&service,UINT64_C(1)<<39,now));
    assert(!ws63_service_update_rejoined(&service,group,v->radio_us-1u));
#define REFUSE_CHANGE(what,wrong) do { \
    const __typeof__(what) saved_value=(what); \
    (what)=(wrong);assert(!ws63_service_update_rejoined(&service,group,now)); \
    (what)=saved_value; \
} while(0)
    REFUSE_CHANGE(context.state,AUDIO_STOPPING);
    REFUSE_CHANGE(service.owner->queued,1);
    REFUSE_CHANGE(service.update.radio_wait,1);
    REFUSE_CHANGE(service.update.label_pending,1);
    REFUSE_CHANGE(service.update.request_pending,1);
    REFUSE_CHANGE(service.update.used,1);
    REFUSE_CHANGE(m.retired,0);
    REFUSE_CHANGE(m.media_epoch,m.media_epoch+1u);
    REFUSE_CHANGE(m.core.active,1);
    REFUSE_CHANGE(m.select.map_owned,1);
    REFUSE_CHANGE(v->native.verified,0);
    REFUSE_CHANGE(v->native.map_verified,0);
    REFUSE_CHANGE(v->native.installation,0);
    REFUSE_CHANGE(v->native.handle,0);
    REFUSE_CHANGE(v->result.new_revision,0);
    REFUSE_CHANGE(v->result.tag,0);
    REFUSE_CHANGE(v->formal_us,0);
    REFUSE_CHANGE(v->valid_after,0);
    REFUSE_CHANGE(service.native.crypto_epoch,service.native.crypto_epoch+1u);
    REFUSE_CHANGE(service.native.origin_group,0);
    REFUSE_CHANGE(service.native.wire.first_sdu,0);
    REFUSE_CHANGE(t->turn.anchor_tick,t->turn.anchor_tick+1u);
    REFUSE_CHANGE(service.stream_generation,0);
    REFUSE_CHANGE(service.rx_epoch,0);
    REFUSE_CHANGE(service.generation,0);
    REFUSE_CHANGE(m.core.sequence,m.core.sequence+1u);
    REFUSE_CHANGE(m.core.origin_group,0);
    REFUSE_CHANGE(m.core.current.instant,m.core.current.instant+1u);
    REFUSE_CHANGE(service.native.build.map_installation,service.native.build.map_installation+1u);
#undef REFUSE_CHANGE
    uint32_t old=service.wire.instant;
    service.wire.instant=t->turn.anchor_tick=old+1u; /* interval alone is insufficient */
    assert(!ws63_service_update_rejoined(&service,group,now));
    service.wire.instant=t->turn.anchor_tick=old;
    assert(ws63_service_update_rejoined(&service,group,now));
}


static void passive_wait(int defer_ind)
{
    frontend_setup(1);
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && m.bound);
    label_owner.ops=(audio_iob_label_ops){.validate=old_validate,.send=old_send,.quiet=old_quiet};
    audio_iob_wire raw;uint8_t bytes[AUDIO_IOB_PARAMETER_BYTES];size_t size=0;
    assert(audio_iob_parameters_encode(AUDIO_IOB_PARAMETERS_REQ,&channel.wire,bytes,sizeof(bytes),&size)==AUDIO_OK);
    assert(audio_iob_wire_decode(AUDIO_IOB_PARAMETERS_REQ,bytes,size,&raw)==AUDIO_OK);
    assert(audio_iob_labels_event(&label_owner,9,AUDIO_LABEL_RX,AUDIO_IOB_PARAMETERS_REQ,
        &raw,now,now+100000u)==AUDIO_OK);
    assert(audio_iob_labels_poll(&label_owner,now,1)==AUDIO_E_BUSY && label_owner.sent);
    if(defer_ind)incoming(AUDIO_IOB_UPDATE_IND,0,1);
    assert(service.update.deferred.valid==defer_ind && !label_owner.labels[0].valid && !m.core.received);
    assert(!ws63_service_update_old_turn(&service,1,now));
    assert(audio_iob_labels_event(&label_owner,9,AUDIO_LABEL_TX_ACK,AUDIO_IOB_PARAMETERS_RSP,
        NULL,now,0)==AUDIO_OK);
    assert(!label_owner.labels[0].valid && !ws63_service_update_old_turn(&service,1,now));
    assert(audio_iob_labels_poll(&label_owner,now,1)==AUDIO_OK && label_owner.labels[0].valid);
    uint32_t seq=0;audio_result accepted=AUDIO_E_STATE;
    assert(audio_iob_labels_take(&label_owner,9,&seq,&accepted)==AUDIO_OK && accepted==AUDIO_OK);
    if(!defer_ind)incoming(AUDIO_IOB_UPDATE_IND,0,1);
    ws63_service_timing *t=&service.timing;
    t->turn.parent=9;t->turn.stream=21;t->turn.first_pdu=cursor.next_group;
    t->turn.anchor_group=channel.origin_group;t->turn.anchor_tick=channel.wire.instant;
    for(unsigned n=0;n<30 && !published;n++) {
        assert(!ws63_service_update_old_turn(&service,1,now));
        assert(ws63_service_update_poll(&service,0)==AUDIO_OK);
        ++now;
    }
    assert(published && m.published && !m.programmed.published);
    assert(!ws63_service_update_old_turn(&service,1,now));
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK);
    assert(m.programmed.published && !programmed.configured);
    assert(label_owner.acked && m.core.received && !m.core.sent && !m.core.acked && !service.update.deferred.valid);
    uint32_t last=(uint32_t)(programmed.last_old_group-t->turn.first_pdu);
    assert(last>=2 && ws63_service_update_old_turn(&service,last-1,now));
    assert(!ws63_service_update_old_turn(&service,last,now));
    assert(!ws63_service_update_old_turn(&service,last+1,now));
    assert(!ws63_service_update_old_turn(&service,0,m.core.deadline_us));
#define OLD_REFUSE(what,wrong) do { \
    const __typeof__(what) saved_value=(what); \
    (what)=(wrong);assert(!ws63_service_update_old_turn(&service,1,now)); \
    (what)=saved_value; \
} while(0)
    OLD_REFUSE(context.state,AUDIO_STOPPING);
    OLD_REFUSE(service.owner->queued,1);
    OLD_REFUSE(service.role,0);
    OLD_REFUSE(m.core.received,0);
    OLD_REFUSE(m.core.sent,1);
    OLD_REFUSE(m.core.acked,1);
    OLD_REFUSE(m.core.cancel_requested,1);
    OLD_REFUSE(m.core.armed,0);
    OLD_REFUSE(m.core.negative,1);
    OLD_REFUSE(m.core.crypto_epoch,m.core.crypto_epoch+1u);
    OLD_REFUSE(m.schedule_held,0);
    OLD_REFUSE(m.programmed.sequence,0);
    OLD_REFUSE(m.programmed.configured,1);
    OLD_REFUSE(m.programmed.writing,1);
    OLD_REFUSE(m.programmed.fault,AUDIO_E_DATA);
    OLD_REFUSE(m.programmed.last_old_group,1);
    OLD_REFUSE(t->turn.first_pdu,(UINT64_C(1)<<39)-1);
    OLD_REFUSE(t->turn.stream,1);
    OLD_REFUSE(t->turn.anchor_tick,t->turn.anchor_tick+1u);
    OLD_REFUSE(service.rx_epoch,2);
    OLD_REFUSE(service.update.request_pending,1);
    OLD_REFUSE(service.update.deferred.valid,1);
#undef OLD_REFUSE
    assert(ws63_service_update_old_turn(&service,1,now));
    assert(!ws63_service_update_quiet(&service));
    /* A changed native status must close the hint before the next poll. */
    if(defer_ind) {
        programmed.fault=AUDIO_E_DATA;
        assert(!m.programmed.fault && !ws63_service_update_old_turn(&service,1,now));
        assert(m.core.active && !m.core.applied && m.schedule_held);
        return;
    }
    native_finish();
    assert(!m.programmed.configured && !ws63_service_update_old_turn(&service,1,now));
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK);
    assert(!ws63_service_update_old_turn(&service,1,now));
}
#elif defined(WS63_AUDIO_PCM_TX_RESERVE)
static void active_phase_return(unsigned side)
{
    (void)side;
    ws63_service_timing *t=&service.timing;
    assert(t->turn.parent==service.generation && t->turn.stream==service.stream_generation);
    assert(t->turn.anchor_group==service.native.origin_group &&
        t->turn.anchor_tick==service.native.wire.instant &&
        t->turn.anchor_pdu==service.native.origin_group &&
        t->turn.period_us==10000u && t->turn.first_rx_us>0u &&
        t->turn.after_us<t->turn.through_us);
    assert(!t->turn.ticket && t->turn.stale==1u);

    assert(t->turn.anchor_pdu>t->turn.first_pdu);
    const uint32_t old_ordinal=(uint32_t)(t->turn.anchor_pdu-1u-t->turn.first_pdu);
    t->turn.prepare_us=1000000u;
    assert(!ws63_service_timing_turn_preload(t,9,21,t->turn.prepare_us,old_ordinal,
        t->turn.prepare_us+(uint64_t)old_ordinal*10000u+100u) && t->turn.decision==TURN_OWNER);

    const uint64_t target_pdu=t->turn.anchor_pdu+2u;
    const uint32_t ordinal=(uint32_t)(target_pdu-t->turn.first_pdu);
    const uint64_t open_us=t->turn.after_us+20000u,close_us=t->turn.through_us+20000u;
    assert(open_us+4000u<close_us);

    t->turn.prepare_us=open_us-500u-(uint64_t)ordinal*10000u;
    assert(!ws63_service_timing_turn_preload(t,9,21,t->turn.prepare_us,ordinal,open_us) &&
        t->turn.decision==TURN_EARLY);
    assert(!ws63_service_timing_turn(t,9,21,t->turn.prepare_us,ordinal,open_us+1u) &&
        t->turn.decision==TURN_EARLY);
    assert(ws63_service_timing_turn_preload(t,9,21,t->turn.prepare_us,ordinal,open_us+1u)==1);
    assert(t->turn.ordinal==ordinal && t->turn.expected==target_pdu);

    t->turn.prepare_us=close_us-5000u-(uint64_t)ordinal*10000u;
    assert(!ws63_service_timing_turn_preload(t,9,21,t->turn.prepare_us,ordinal,close_us+1u) &&
        t->turn.decision==TURN_EXPIRED);

    /* Quiet-window phase-lock, pre-opening guard and TX-urgency helpers. */
    const uint64_t nominal_due=t->turn.prepare_us+(uint64_t)ordinal*10000u;
    assert(ws63_service_timing_window_open(t,9,21,t->turn.prepare_us,ordinal,open_us)==-1);
    assert(ws63_service_timing_window_open(t,9,21,t->turn.prepare_us,ordinal,open_us+62u)==-1);
    assert(ws63_service_timing_window_open(t,9,21,t->turn.prepare_us,ordinal,open_us+63u)==1);
    assert(ws63_service_timing_window_open(t,9,21,t->turn.prepare_us,ordinal,close_us)==1);
    assert(ws63_service_timing_window_open(t,9,21,t->turn.prepare_us,ordinal,close_us+1u)==0);
    assert(ws63_service_timing_claim_due(t,9,21,t->turn.prepare_us,ordinal,open_us)==open_us+63u);
    assert(ws63_service_timing_claim_due(t,9,21,t->turn.prepare_us,ordinal,open_us+62u)==open_us+63u);
    assert(!ws63_service_timing_claim_due(t,9,21,t->turn.prepare_us,ordinal,open_us+63u));
    assert(!ws63_service_timing_tx_urgent(t,9,21,close_us-3251u,3250u));
    assert(ws63_service_timing_tx_urgent(t,9,21,close_us-3250u,3250u)==1);
    for(uint32_t early=0;early<4u;++early)
        assert(ws63_service_timing_wake_due(t,9,21,t->turn.prepare_us,early,10000u)==
            t->turn.prepare_us+(uint64_t)early*10000u);
    if(ordinal>=4u) {
        t->turn.prepare_us=open_us-100u-(uint64_t)ordinal*10000u;
        const uint64_t shifted_nominal=t->turn.prepare_us+(uint64_t)ordinal*10000u;
        assert(ws63_service_timing_wake_due(t,9,21,t->turn.prepare_us,ordinal,10000u)==open_us+250u);
        assert(open_us+250u==shifted_nominal+350u);
        t->turn.prepare_us=open_us-1750u-(uint64_t)ordinal*10000u;
        const uint64_t boundary_nominal=t->turn.prepare_us+(uint64_t)ordinal*10000u;
        assert(ws63_service_timing_wake_due(t,9,21,t->turn.prepare_us,ordinal,10000u)==open_us+250u);
        assert(open_us+250u==boundary_nominal+2000u);
        t->turn.prepare_us=open_us-1751u-(uint64_t)ordinal*10000u;
        const uint64_t over_nominal=t->turn.prepare_us+(uint64_t)ordinal*10000u;
        assert(ws63_service_timing_wake_due(t,9,21,t->turn.prepare_us,ordinal,10000u)==over_nominal);
        t->turn.prepare_us=nominal_due-(uint64_t)ordinal*10000u;
    }
}
static void t_update_window_and_turn_lifecycle(void)
{
    frontend_setup(1);
    ws63_service_timing *t=&service.timing;
    t->turn.after_us=now+20000u;
    t->turn.through_us=now+25361u;
    t->turn.prepare_us=t->turn.after_us-1500u;
    const uint64_t base_open=t->turn.after_us,base_close=t->turn.through_us;
    const uint32_t ord1=1u;
    const uint64_t open1=base_open+10000u,close1=base_close+10000u;

    /* Before bind: deferred PARAMETERS_REQ keeps old axis live; deferred IND holds. */
    service.update.deferred.opcode=AUDIO_IOB_PARAMETERS_REQ;
    service.update.deferred.generation=9;
    service.update.deferred.epoch=7;
    service.update.deferred.deadline_us=open1+500000u;
    service.update.deferred.valid=1;
    assert(!ws63_service_update_quiet(&service));
    assert(ws63_service_update_t_turn_live(&service,21,ord1,open1+100u)==1);
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,ord1,open1+62u)==-1);
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,ord1,open1+63u)==1);
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,ord1,close1+1u)==0);
    service.update.deferred.opcode=AUDIO_IOB_UPDATE_IND;
    assert(!ws63_service_update_t_turn_live(&service,21,ord1,open1+100u));
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,ord1,open1+100u)==-1);
    service.update.deferred.valid=0;

    /* Update #1: G-IND (+1 tick = +125 us). */
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && m.bound);
    label(0);incoming(AUDIO_IOB_UPDATE_IND,0,1);
    assert(m.core.active && m.core.received && !m.core.prepared_valid);
    /* Received IND before prepare() resolves last_old_group must hold. */
    assert(!ws63_service_update_t_turn_live(&service,21,ord1,now));
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,ord1,open1+100u)==-1);

    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && m.core.prepared_valid && !m.published);
    const uint32_t last_ord=(uint32_t)(m.core.prepared.last_old_group-t->turn.first_pdu);
    assert(last_ord>=2u);
    const uint64_t prev_open=base_open+(uint64_t)(last_ord-1u)*10000u;
    const uint64_t last_open=base_open+(uint64_t)last_ord*10000u;
    const uint64_t last_close=base_close+(uint64_t)last_ord*10000u;
    const uint64_t new_open=last_open+10000u+125u;
    const uint64_t new_close=last_close+10000u+125u;

    /* Prepared but not yet armed: old axis open, boundary turn blocked, new_origin held. */
    assert(ws63_service_update_t_turn_live(&service,21,last_ord-1u,prev_open+100u)==1);
    assert(!ws63_service_update_t_turn_live(&service,21,last_ord,last_open+100u));
    assert(!ws63_service_update_t_turn_live(&service,21,last_ord+1u,new_open+100u));
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,last_ord-1u,prev_open+62u)==-1);
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,last_ord-1u,prev_open+63u)==1);
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,last_ord,last_open+63u)==1);
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,last_ord+1u,new_open+200u)==-1);

    for(unsigned n=0;n<30 && !m.published;n++) {
        ++now;
        assert(ws63_service_update_poll(&service,0)==AUDIO_OK);
    }
    assert(m.published && m.core.armed && m.schedule_held);
    /* Armed (+125 us): new_origin opens only after shifted open + 62 us; turn still blocks cutover. */
    assert(ws63_service_update_t_turn_live(&service,21,last_ord-1u,prev_open+100u)==1);
    assert(!ws63_service_update_t_turn_live(&service,21,last_ord,last_open+100u));
    assert(!ws63_service_update_t_turn_live(&service,21,last_ord+1u,new_open+100u));
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,last_ord+1u,new_open+62u)==-1);
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,last_ord+1u,new_open+63u)==1);
    assert(ws63_service_update_t_claim_due(&service,21,t->turn.prepare_us,last_ord+1u,new_open-1000u)==new_open+63u);
    assert(ws63_service_update_t_claim_due(&service,21,t->turn.prepare_us,last_ord+1u,new_open+62u)==new_open+63u);
    assert(!ws63_service_update_t_claim_due(&service,21,t->turn.prepare_us,last_ord+1u,new_open+63u));
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,last_ord+1u,new_close)==1);
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,last_ord+1u,new_close+1u)==0);
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,last_ord+4u,new_open+30100u)==-1);

#define T_UPD_REFUSE(what,wrong) do { \
    const __typeof__(what) saved_v=(what); \
    (what)=(wrong); \
    assert(!ws63_service_update_t_turn_live(&service,21,last_ord-1u,prev_open+100u)); \
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,last_ord-1u,prev_open+100u)==-1); \
    (what)=saved_v; \
} while(0)
    T_UPD_REFUSE(service.role,0);
    T_UPD_REFUSE(service.update.fault,AUDIO_E_DATA);
    T_UPD_REFUSE(m.cancelling,1);
    T_UPD_REFUSE(m.programmed.fault,AUDIO_E_DATA);
    T_UPD_REFUSE(t->turn.anchor_tick,t->turn.anchor_tick+1u);
    T_UPD_REFUSE(m.media_epoch,m.media_epoch+1u);
#undef T_UPD_REFUSE

    /* Complete Update #1 and verify Update #2 (T-REQ -> G-IND, -1 tick = -125 us). */
    media_frontend_group(programmed.last_old_group+1u);
    native_finish();
    for(unsigned n=0;n<20 && !service.update.radio_wait;n++) {
        ++now;
        assert(ws63_service_update_poll(&service,0)==AUDIO_OK);
    }
    assert(service.update.used==1 && service.update.radio_wait);
    media_frontend_frame();++radio_valid;++now;
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && !service.update.radio_wait);

    label(1);++now;
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && m.core.active && !m.core.received);
    ++now;
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && m.core.sent &&
        m.core.tx_opcode==AUDIO_IOB_UPDATE_REQ && !m.core.received);
    /* T-REQ sent, waiting for G-IND: committed Update #1 axis remains live,
     * while any pre-cutover ordinal (< anchor_group) stays rejected. */
    assert(t->turn.first_pdu<t->turn.anchor_group);
    const uint32_t stale_ord=(uint32_t)(t->turn.anchor_group-1u-t->turn.first_pdu);
    const uint32_t req_ord=(uint32_t)(t->turn.anchor_pdu+1u-t->turn.first_pdu);
    const uint64_t req_open=t->turn.after_us+10000u;
    assert(!ws63_service_update_t_turn_live(&service,21,stale_ord,req_open+100u));
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,stale_ord,req_open+100u)==-1);
    assert(ws63_service_update_t_turn_live(&service,21,req_ord,req_open+100u)==1);
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,req_ord,req_open+62u)==-1);
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,req_ord,req_open+63u)==1);

    assert(audio_iob_update_on_event(&m.core,9,7,m.core.sequence,AUDIO_UPDATE_TX_ACK,
        m.core.tx_opcode,NULL,++now,m.core.deadline_us)==AUDIO_OK);
    m.select.control_acked=1;
    published=0;
    incoming(AUDIO_IOB_UPDATE_IND,m.core.tag,-1);
    for(unsigned n=0;n<30 && !m.published;n++) {
        ++now;
        assert(ws63_service_update_poll(&service,0)==AUDIO_OK);
    }
    assert(m.published && m.core.armed && m.schedule_held);
    const uint32_t last2_ord=(uint32_t)(m.core.prepared.last_old_group-t->turn.first_pdu);
    const uint64_t delta2=(uint64_t)(m.core.prepared.last_old_group-t->turn.anchor_pdu);
    const uint64_t last2_open=t->turn.after_us+delta2*10000u;
    const uint64_t last2_close=t->turn.through_us+delta2*10000u;
    const uint64_t new2_open=last2_open+10000u-125u;
    const uint64_t new2_close=last2_close+10000u-125u;
    assert(ws63_service_update_t_turn_live(&service,21,last2_ord-1u,last2_open-9900u)==1);
    assert(!ws63_service_update_t_turn_live(&service,21,last2_ord,last2_open+100u));
    /* At last_old_group with -125 us next opening, close_through shrinks conservatively by 125 us. */
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,last2_ord,last2_close-125u)==1);
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,last2_ord,last2_close-124u)==0);
    /* At new_origin (-125 us), window opens 125 us earlier after 62 us guard. */
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,last2_ord+1u,new2_open+62u)==-1);
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,last2_ord+1u,new2_open+63u)==1);
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,last2_ord+1u,new2_close)==1);
    assert(ws63_service_update_t_window_open(&service,21,t->turn.prepare_us,last2_ord+1u,new2_close+1u)==0);
}
#endif
int main(void)
{
    media_test=1;old_tx_pending=old_rx_pending=later_copies=0;
    for(unsigned side=0;side<2;side++)frontend_normal(side);
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_TURN_OLD_AXIS)
    passive_wait(0);passive_wait(1);
#elif defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_TEST_REAL_TIMING_REANCHOR)
    t_update_window_and_turn_lifecycle();
#endif
    retirement_boundaries();
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    deferred_BODY_return();
#endif
    deferred_ingress();
    frontend_setup(0);assert(ws63_service_update_poll(&service,0)==AUDIO_OK && m.bound);
    for(unsigned n=0;n<30 && !m.core.armed;n++) {
        assert(ws63_service_update_poll(&service,0)==AUDIO_OK);
        if(m.core.sent && !m.core.acked) {
            assert(audio_iob_update_on_event(&m.core,9,7,m.core.sequence,AUDIO_UPDATE_TX_ACK,m.core.tx_opcode,NULL,++now,m.core.deadline_us)==AUDIO_OK);
            m.select.control_acked=1;
        }
    }
    assert(m.core.armed && !rx_held && !tx_held && epoch==1);
    assert(!ws63_service_update_quiet(&service));
    uint8_t pcm[320]={0};
    assert(ws63_service_update_submit(&service,21,5,pcm,320,now-10,now+1000)==AUDIO_E_NO_CREDIT && submit_views==1);
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    ws63_service_tx_sdu body={.geometry={320,320},.data=pcm,.generated_us=now-10,.deadline_us=now+1000,
        .parent=9,.generation=21,.ticket=5,.part_ticket={5,0},.handle=4,.length=320};
    assert(ws63_service_update_submit_periodic(&service,&body)==AUDIO_E_NO_CREDIT && submit_views==2);
    ++body.generation;
    assert(ws63_service_update_submit_periodic(&service,&body)==AUDIO_E_STALE && submit_views==2);
    --body.generation;++service.rx_epoch;
    assert(ws63_service_update_submit_periodic(&service,&body)==AUDIO_E_STALE && submit_views==2);
    --service.rx_epoch;
#endif
    /* An already accepted public STOP must fail the real START resource
     * guard even before the service has queued/taken its STOP operation. */
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && published);
    context.state=AUDIO_STOPPING;native_finish();assert(programmed.fault==AUDIO_E_STATE);
    assert(!prints && !service.owner->queued && !service.owner->inflight);
    puts("Actual media frontend/installer MODEL: two normal jobs per role, exact callback-slot group, no EMPTY drain, STOP-before-dispatch guard; native/consumer boundaries modeled");return 0;
}
