#ifdef WS63_AUDIO_PCM_GPIO_TRACE
#include "ws63_pcm_gpio.h"
#endif
#include "ws63_service_channel.h"
#include "audio_zero_trace.h"
#include "ws63_native_work.h"
#include "ws63_audio_backend.h"
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
#include "ws63_native_deadline.h"
#endif
#ifdef WS63_AUDIO_PCM_SCHEDULE_TRACE
#include "ws63_schedule_trace.h"
#endif
#include "audio_ws63_profile.h"
#ifdef WS63_AUDIO_PCM_PRE_TX_INGRESS
#include "audio_internal.h"
#if !defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE) || !defined(WS63_AUDIO_PCM_BODY_PERIODIC)
#error Pre-TX ingress requires the existing timed BODY owner
#endif
#endif
#include "audio_iob_update.h"
#ifdef WS63_AUDIO_PCM_SECURE
#include "ws63_parent_crypto.h"
#endif
#define OPEN_STR_(v) #v
#define OPEN_STR(v) OPEN_STR_(v)
const char *ws63_service_channel_open_profile(void)
{ return "radio_profile=" AUDIO_WS63_PROFILE_NAME " iob_open_lead_events=" OPEN_STR(WS63_AUDIO_IOB_OPEN_LEAD_EVENTS); }

#include "ws63_native_tx.h"
#include "soc_osal.h"
#include "ws63_retired_output.h"
#include "tcxo.h"
#include <string.h>
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
#include "ws63_trace_hex.h"
#endif
static uint64_t clock_us(void *u) { (void)u;return uapi_tcxo_get_us(); }
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
static audio_result receive_clock(void *u,uint64_t *out)
{
    (void)u;uint64_t value=uapi_tcxo_get_us();if(!value)return AUDIO_E_DATA;
    *out=value;return AUDIO_OK;
}
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
static __attribute__((noinline)) void receive_failures(ws63_service_channel *s)
{
    ws63_r1_failure_trace *t=&s->r1_failures;const audio_periodic_timing_stats *r=&s->rx.timing;
    if(r->failures<t->epoch_seen || r->failure_samples>4 || t->cursor>r->failure_samples) {
        if(t->invalid!=UINT32_MAX)++t->invalid;else t->saturated=1;
        return;
    }
    uint32_t delta=r->failures-t->epoch_seen;t->epoch_seen=r->failures;
    if(delta>UINT32_MAX-t->seen){t->seen=UINT32_MAX;t->saturated=1;}else t->seen+=delta;
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
    const uint32_t counts[4]={r->rejected_late,r->late,r->incomplete,
        r->late_errors>UINT32_MAX?UINT32_MAX:(uint32_t)r->late_errors};
    if(r->late_errors>UINT32_MAX)t->saturated=1;
#else
    const uint32_t counts[3]={r->rejected_late,r->late,r->incomplete};
#endif
    for(unsigned i=0;i<WS63_R1_TYPES;i++) {
        if(counts[i]<t->epoch_count[i]){if(t->invalid!=UINT32_MAX)++t->invalid;else t->saturated=1;continue;}
        delta=counts[i]-t->epoch_count[i];t->epoch_count[i]=counts[i];
        if(delta>UINT32_MAX-t->count[i]){t->count[i]=UINT32_MAX;t->saturated=1;}else t->count[i]+=delta;
    }
    if(r->failure_saturated)t->saturated=1;
    while(t->cursor<r->failure_samples) {
        unsigned ordinal=t->cursor++;
        if(t->used>=4)continue;
        ws63_r1_failure_sample *p=&t->sample[t->used++];memset(p,0,sizeof(*p));
        p->failure=r->failure[ordinal];p->parent=s->generation;p->generation=s->stream_generation;
        p->epoch=t->epoch;p->ordinal=ordinal;
        /* Both snapshots share ONE IRQ-exclusion interval. The TCXO capture
         * occurs after the failure/callback; keep that observation gap. */
        unsigned key=osal_irq_lock();
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
        if(s->due_guard.current.active)p->due_guard=s->due_guard.current;
#endif
        p->timer_result=ws63_native_deadline_snapshot(&p->timer);
        p->host_result=ws63_native_work_snapshot(&p->host);
#ifdef WS63_AUDIO_PCM_SCHEDULE_TRACE
        p->schedule_result=ws63_schedule_trace_freeze(p->parent,p->generation,p->epoch,p->ordinal,
            p->failure.delivery,p->failure.observed,&p->schedule_handle);
#endif
        osal_irq_restore(key);
    }
    t->omitted=t->seen>=t->used?t->seen-t->used:0;
}
#ifdef WS63_AUDIO_PCM_RX_ADMISSION_TRACE
static void receive_chain(ws63_service_channel *s,const ws63_native_rx *r,
    const audio_iob_periodic_identity *id,unsigned begin,uint64_t preproject,uint64_t projected)
{
    /* Associate ONLY newly captured failures from this exact push. A later
     * poll/dispatch cannot attach another queue entry to an earlier failure.
     * Missing capacity remains in the existing lifetime omission counters. */
    for(unsigned i=begin;i<s->r1_failures.used;i++) {
        ws63_r1_failure_sample *p=&s->r1_failures.sample[i];
        if(p->failure.kind!=AUDIO_PERIODIC_LATE_PUSH || p->failure.group!=id->group ||
           p->parent!=r->generation || p->generation!=s->stream_generation || p->epoch!=r->stream_epoch)continue;
        p->rx_chain=(ws63_rx_admission_sample){.enqueue_before_us=r->enqueue_before_us,
            .enqueue_after_us=r->enqueue_after_us,.dequeued_us=r->dequeued_us,
            .preproject_us=preproject,.projected_us=projected,.native_base=r->native_base,
            .native_parent=r->generation,.native_rx_epoch=r->stream_epoch,.handle=r->handle,
            .event=r->native_event,.sed_group=r->group_counter,.air_control=r->air_control,.present=1,
            .time_valid=(uint8_t)(r->enqueue_before_us>0 && r->enqueue_before_us<=r->enqueue_after_us &&
                r->enqueue_after_us<=r->dequeued_us && r->dequeued_us<=preproject &&
                preproject<=projected && projected<=p->failure.observed)};
#ifdef WS63_RX_WAKE_TRACE
        /* Retain only this late push and the Host lease that borrowed it.
         * Observation failures must never alter admission or the old chain. */
        p->rx_chain.wake=r->wake;
        if(!p->rx_chain.time_valid || p->host_result!=AUDIO_OK || !p->host.running ||
           !p->host.pending || p->host.post!=r->wake.take_post || !r->wake.take_token ||
           !r->wake.reserve_us || r->wake.reserve_us>p->host.enqueue_begin_us ||
           p->host.enqueue_begin_us>p->host.host_enter_us || !p->host.host_enter_us ||
           p->host.host_enter_us>r->dequeued_us)p->rx_chain.wake.valid=0;
#ifdef WS63_AUDIO_PCM_HOST_WALL
        ws63_native_work_rx_entry(&p->rx_chain.wake,&p->rx_chain.entry);
#endif
#ifdef WS63_RX_NOTIFY_STAGE
        /* Never lend a newer stage to an older failure or to a cancelled wake. */
        if(p->rx_chain.wake.valid && !r->wake.cancelled && r->notify_stage &&
           r->notify_stage<=WS63_HOST_STAGE_LAST && r->notify_age_us<r->enqueue_after_us &&
#ifdef WS63_AUDIO_PCM_HOST_WALL
           p->rx_chain.entry.token==r->wake.notify_token && p->rx_chain.entry.post==r->wake.notify_post &&
           p->rx_chain.entry.at_us && p->rx_chain.entry.at_us<=r->enqueue_after_us-r->notify_age_us &&
#endif
           r->enqueue_after_us-r->notify_age_us<=r->enqueue_before_us) {
            p->rx_chain.notify_stage=r->notify_stage;
            p->rx_chain.notify_age_us=r->notify_age_us;
        }
#endif
#endif
    }
}
#endif
#endif
static audio_result receive_init(ws63_service_channel *s,uint32_t generation);
static int context(const ws63_service_channel *s)
{ return s && s->bound && !osal_in_interrupt() && s->task==osal_get_current_tid(); }
static void configure_admit(void *user,uint8_t ap,const audio_as_configuration *candidate,
    const audio_as_configuration *other,audio_as_outcome *out)
{
    ws63_service_channel *s=user;
    /* Static format/pair checks, shared with OPEN. Never treat a transient
     * parent window/queue/resource shortage as unsupported configuration. */
    if(!context(s) || ap<1 || ap>2) { *out=(audio_as_outcome){.code=12};return; }
    if(audio_ws63_pcm_compatible_configuration(candidate,other)!=AUDIO_OK)
        *out=(audio_as_outcome){.code=7,.information={3},.length=1};
}
static audio_result admit(void *user,const audio_as_channel_request *r)
{
    ws63_service_channel *s=user;
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(s->fault || s->working || r->generation!=s->generation)return AUDIO_E_STATE;
    if(r->queued_us>UINT64_MAX-2000000u)return AUDIO_E_UNSUPPORTED;
    if(r->opcode==AUDIO_AS_START || r->opcode==AUDIO_AS_STOP) {
        if(!s->media_enabled || !s->ready || !s->tx_open)return AUDIO_E_STATE;
        if(r->opcode==AUDIO_AS_START)return r->mask==2 && !s->receiving && s->rx_epoch!=UINT32_MAX &&
            s->stream_generation>s->rx_started_generation?AUDIO_OK:AUDIO_E_STATE;
        return r->mask && !(r->mask&~3u)?AUDIO_OK:AUDIO_E_STATE;
    }
    if(r->mask!=3)return AUDIO_E_UNSUPPORTED;
    if(r->opcode==AUDIO_AS_OPEN) {
        if(s->parent_update_pending)return AUDIO_E_BUSY;
        if(s->ready || s->native.owned || s->tx_open)return AUDIO_E_BUSY;
        return audio_ws63_pcm_pair(r->ap);
    }
    return r->opcode==AUDIO_AS_RELEASE && s->ready?AUDIO_OK:AUDIO_E_STATE;
}
/* The native owner holds the accepted immutable wire until retirement.
 * Direction mapping is wireless G/T, independent of application source/sink.
 * Narrow only after profile/native admission bounded SDU<=640 and PDU<=2047. */
static uint16_t tx_sdu(const ws63_service_channel *s)
{ return (uint16_t)(s->role?s->native.wire.second_sdu:s->native.wire.first_sdu); }
static uint16_t rx_sdu(const ws63_service_channel *s)
{ return (uint16_t)(s->role?s->native.wire.first_sdu:s->native.wire.second_sdu); }
static uint16_t rx_pdu(const ws63_service_channel *s)
{ return (uint16_t)(s->role?s->native.wire.first_pdu:s->native.wire.second_pdu); }
#ifdef WS63_AUDIO_PCM_BODY_TRANSPORT
/* Diagnostic standard BODY carried through the EXISTING opaque native input.
 * This establishes software responsibility only, not uniqueness of an RF head.
 * Keep the accepted wire/airtime and320B business format unchanged. */
static inline int body_profile(const audio_iob_wire *w,unsigned first)
{
    return (first?w->first_sdu:w->second_sdu)==320 &&
        (first?w->first_pdu:w->second_pdu)==327 &&
        (first?w->first_period_us:w->second_period_us)==10000 &&
        (first?w->first_new_packets:w->second_new_packets)==1 &&
        (first?w->first_flush:w->second_flush)==1;
}

static audio_result body_extent(const ws63_service_channel *s,unsigned transmit,audio_iob_periodic_extent *out)
{
    unsigned first=transmit?!s->role:s->role;
    const audio_iob_wire *w=&s->native.wire;
    if(!body_profile(w,first))return AUDIO_E_UNSUPPORTED;
    uint16_t sdu=(uint16_t)(first?w->first_sdu:w->second_sdu);
    uint16_t pdu=(uint16_t)(first?w->first_pdu:w->second_pdu);
    const audio_iob_periodic_layout layout={1,1,1,AUDIO_WS63_MIC_BYTES};
    audio_result r=audio_iob_periodic_extent_get(sdu,pdu,&layout,out);
    return r!=AUDIO_OK?r:out->fragments!=1 || out->body_bytes!=323?AUDIO_E_UNSUPPORTED:AUDIO_OK;
}
#endif
static audio_result radio_poll(ws63_service_channel *s);
static audio_result fail_at(ws63_service_channel *s,audio_result r,uint32_t site);
#define fail(channel,result) fail_at((channel),(result),__LINE__)
static audio_result receive_admission(ws63_service_channel *s);
static void identity_count(ws63_rx_identity_observation *o,uint32_t *value)
{ if(*value!=UINT32_MAX)++*value;else o->saturated=1; }
static inline __attribute__((always_inline)) audio_result derive_identity(ws63_service_channel *s,const ws63_native_rx *r,
    audio_iob_periodic_identity *id,const audio_iob_wire **wire)
{
    ws63_rx_identity_observation *o=&s->rx_identity;identity_count(o,&o->seen);
    /* Normal native installation still admits only BN1/FT1. Its zero-origin
     * SED batch count is distinct from the post-increment TX software count.
     * Never reset the PDU origin at START or infer it from the first PCM.
     * Radio anchor origin advances only with a verified accepted update. */
    const audio_iob_wire *accepted=&s->native.wire;uint64_t origin=s->native.origin_group;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    if(s->update.install.bound) {
        audio_result axis=ws63_native_iob_update_rx_axis(&s->update.install,r->native_base,&accepted,&origin);
        if(axis!=AUDIO_OK){identity_count(o,&o->invalid);return axis;}
    }
#endif
    audio_result result=audio_iob_periodic_identify_at(accepted,s->role?1u:0u,0,origin,
        r->native_base,(uint8_t)((r->air_control>>3)&31u),id);
    if(result!=AUDIO_OK){identity_count(o,&o->invalid);return result;}
    identity_count(o,&o->derived);
    if((uint16_t)id->group==r->native_event)identity_count(o,&o->event_match);
    if((uint16_t)id->group==r->group_counter)identity_count(o,&o->sed_match);
    *wire=accepted;return AUDIO_OK;
}
static inline __attribute__((always_inline)) audio_result project_identity(ws63_service_channel *s,const ws63_native_rx *r,
    uint64_t host_us,const audio_iob_periodic_identity *id,const audio_iob_wire *accepted)
{
    ws63_rx_identity_observation *o=&s->rx_identity;
    audio_radio_instant local={r->coarse,r->fine};ws63_radio_event_time remote={0};
    audio_result clock=AUDIO_E_DATA;int64_t phase=0;
    unsigned diagnose=1;
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    /* Only this readonly diagnostic projection is prefix sampled. The real
     * timed projection below remains mandatory/fresh for EVERY derived SDU. */
    diagnose=o->used<WS63_RX_IDENTITY_SAMPLES;
    identity_count(o,diagnose?&o->diagnostic_attempts:&o->diagnostic_omitted);
#endif
    if(diagnose && local.coarse<=AUDIO_RADIO_MASK && local.fine_us<=125u) {
        /*125us is an exact carry, not a discarded timestamp or invented phase. */
        if(local.fine_us==125u){local.coarse=(local.coarse+1u)&AUDIO_RADIO_MASK;local.fine_us=0;}
        clock=ws63_native_llcp_event_time(s->acb,s->generation,local,&remote);
    }
    if(diagnose) {
    if(clock==AUDIO_OK) {
        identity_count(o,&o->mapped);
        uint32_t ticks=(remote.remote.coarse-id->group_start.coarse)&AUDIO_RADIO_MASK;
        int64_t signed_ticks=ticks;if(ticks>=UINT32_C(0x20000000))signed_ticks-=(INT64_C(1)<<30);
        phase=signed_ticks*125+remote.remote.fine_us;
        if(phase>=0 && (uint64_t)phase<(uint64_t)accepted->group_interval*125u)
            identity_count(o,&o->phase_in_group);
    } else identity_count(o,&o->clock_errors);
    }
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    identity_count(o,&o->projection_attempts);
#endif
#ifdef WS63_AUDIO_PCM_RX_CLOCK_TRACE
    const ws63_rx_clock_identity trace_id={.sdu=id->sdu,.counter=id->counter,.group=id->group,.native_base=r->native_base,.host_us=host_us,
#ifdef WS63_AUDIO_PCM_RX_ADMISSION_TRACE
        .enqueue_before_us=r->enqueue_before_us,.enqueue_after_us=r->enqueue_after_us,.dequeued_us=r->dequeued_us,
#endif
        .stream=s->stream_generation,.rx_epoch=s->rx_epoch,.native_epoch=s->native.epoch,
        .event=r->native_event,.sed_group=r->group_counter};
    audio_result timed=ws63_service_timing_project_rx(&s->timing,s->acb,s->generation,id->delivery,&trace_id);
#else
    audio_result timed=ws63_service_timing_project(&s->timing,s->acb,s->generation,id->delivery);
#endif
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    if(timed!=AUDIO_OK)identity_count(o,&o->projection_failures);
#endif
#endif
    if(o->used<WS63_RX_IDENTITY_SAMPLES) {
        ws63_rx_identity_sample *p=&o->sample[o->used++];
        *p=(ws63_rx_identity_sample){.identity=*id,.raw={r->coarse,r->fine},.local=local,.remote=remote.remote,.group_phase_us=phase,
            .base=r->native_base,.generation=r->generation,.source_generation=s->stream_generation,
            .epoch=s->native.epoch,.instant=accepted->instant,.group_ticks=accepted->group_interval,
            .reference=remote.reference_sequence,.native_event=r->native_event,.sed_group=r->group_counter,
            .control=r->air_control,.length=r->length,.clock_result=clock,.first=s->role,
            .period_us=s->role?accepted->first_period_us:accepted->second_period_us,
            .sdu_bytes=rx_sdu(s),.pdu_bytes=rx_pdu(s),.anchor_us=accepted->anchor_delay_us,
            .reference_us=accepted->reference_delay_us,
            .new_packets=(uint8_t)(s->role?accepted->first_new_packets:accepted->second_new_packets),
            .flush=(uint8_t)(s->role?accepted->first_flush:accepted->second_flush)};
        /* Four owned real captures only. Nominal offset-only expansion has
         * no measured oscillator/association bound and MUST NOT authorize
         * A/R, timed delivery or calibrated public timestamps. */
        p->host_observed_us=host_us;
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
        p->task_result=p->window_result=timed;
        p->task_clock=s->timing.clock;
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
        p->controller=s->timing.rx_clock.current.provider;p->controller_result=s->timing.rx_clock.current.task_result;
#elif defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE)
        p->controller=s->timing.controller.trace;p->controller_result=s->timing.controller.result;
#endif
        if(timed==AUDIO_OK)p->task_window=s->timing.projected;
#else
        const audio_radio_task_limits limits={1000000u,0,0,1};
        p->task_result=ws63_native_llcp_task_clock(s->acb,s->generation,&p->task_clock);
        p->window_result=p->task_result;
        if(p->task_result==AUDIO_OK)p->window_result=audio_radio_task_project(&p->task_clock,
            s->generation,p->task_clock.after_us,id->delivery,&limits,&p->task_window);
#endif
    }
    /* Current baseline is LOCAL immediate delivery. A missing clock or an
     * unverified event/phase relation does not fabricate timing or authorize
     * nonzero A/R; only counter layout/ordinal validation gates this path. */
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    return timed;
#else
    return AUDIO_OK;
#endif
}
static __attribute__((noinline)) audio_result receive_identity(ws63_service_channel *s,const ws63_native_rx *r,
    uint64_t host_us,audio_iob_periodic_identity *id,const audio_iob_wire **accepted)
{
    const audio_iob_wire *wire=NULL;audio_result result=derive_identity(s,r,id,&wire);
#ifndef WS63_AUDIO_PCM_READY_PROJECT
    (void)accepted;
    return result==AUDIO_OK?project_identity(s,r,host_us,id,wire):result;
#else
    (void)host_us;if(result==AUDIO_OK)*accepted=wire;return result;
#endif
}
#ifdef WS63_AUDIO_PCM_READY_PROJECT
#if !defined(WS63_AUDIO_PCM_BODY_PERIODIC) || !defined(WS63_AUDIO_PCM_RECEIVE_BUDGET) || !defined(WS63_AUDIO_PCM_SERVICE_TIMING)
#error Complete-before-projection requires the explicit timed budgeted BODY owner
#endif
typedef struct {
    ws63_service_channel *channel;
    const ws63_native_rx *record;
    const audio_iob_wire *wire;
    uint64_t host_us,projected_us,due;
#ifdef WS63_RX_PRIOR_HISTORY
    uint64_t complete_us;
#endif
} receive_resolution;
static audio_result resolve_receive(void *user,const audio_iob_periodic_identity *identity,
    audio_delivery_projection *projection,uint64_t *deadline)
{
    receive_resolution *q=user;ws63_service_channel *s=q->channel;const ws63_native_rx *r=q->record;
    if(s->fault || s->closing || !s->receiving || s->local_receive_closed || s->radio_lost ||
       r->generation!=s->generation || r->stream_epoch!=s->rx_epoch || r->handle!=s->native.handle)
        return AUDIO_E_STALE;
#ifdef WS63_RX_PRIOR_HISTORY
    /* The resolved assembler last observed this SDU immediately after its
     * copy. Preserve that admission operand independently of decision. */
    q->complete_us=s->rx.last_observation;
#endif
    /* Read-only STOP fence: never invoke receive_admission while the assembler
     * holds its synchronous scratch slot. That owner retires it after return. */
    if(s->media_context) {
        audio_stop_observation stop;audio_result gate=audio_backend_stop_snapshot(s->media_context,&stop);
        if(gate!=AUDIO_OK)return gate;
        if(stop.current_generation!=s->stream_generation || stop.state==AUDIO_STOPPING)return AUDIO_E_CANCELLED;
    }
    audio_result result=project_identity(s,r,q->host_us,identity,q->wire);
    if(result!=AUDIO_OK)return result;
    q->due=s->timing.projected.latest_us;q->projected_us=uapi_tcxo_get_us();
    if(q->due>UINT64_MAX-AUDIO_WS63_PERIODIC_DISPATCH_WINDOW_US)return AUDIO_E_DATA;
    *projection=(audio_delivery_projection){.earliest_us=s->timing.projected.earliest_us,.latest_us=q->due,
        .protocol_tick=identity->delivery.coarse,.protocol_fine_us=identity->delivery.fine_us,
        .mapping_sequence=s->timing.clock.reference.sequence,.schedule_epoch=s->native.epoch,
        .kind=AUDIO_DELIVERY_CONDITIONAL_PROJECTION};
    *deadline=q->due+AUDIO_WS63_PERIODIC_DISPATCH_WINDOW_US;return AUDIO_OK;
}
#endif
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
static __attribute__((noinline)) void zero_receive(ws63_service_channel *s,const ws63_native_rx *r,
    const audio_iob_periodic_identity *identity,uint64_t target,uint64_t observed,audio_result result)
{
    /* Metadata only. The default untimed path has no protocol delivery target:
     * preserve target0 rather than relabelling entry/arrival as physical r1. */
    audio_zero_evidence zero={.generation=s->stream_generation,.sequence=(uint16_t)identity->counter,
        .counter=identity->counter,.native_epoch=s->native.epoch,.rx_epoch=r->stream_epoch,
        .enqueue_before_us=r->enqueue_before_us,.enqueue_after_us=r->enqueue_after_us,
        .dequeued_us=r->dequeued_us,.target_us=target,.host_us=observed,
        .push_result=result,.push_seen=1,.native_valid=(uint8_t)(r->metadata_valid &&
            r->enqueue_before_us && r->enqueue_after_us>=r->enqueue_before_us &&
            r->dequeued_us>=r->enqueue_after_us)};
    audio_zero_native(s->media_context,&zero);
}
#endif
#ifdef WS63_RX_FIFO_WAIT
#ifdef WS63_RX_NOTIFY_STAGE
#ifdef WS63_TURN_OLD_AXIS
enum fifo_barrier {
    BLOCK_HELD_DUE=1, BLOCK_HELD_SOON, BLOCK_SINK_DUE, BLOCK_NO_HINT, BLOCK_PAST_HINT, BLOCK_SINK_SOON
};
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
/* Hold a witness, not the entry. No timer, wake or lifetime action.
 * A later visit to this same head cannot overwrite the first barrier. */
static void fifo_barrier(ws63_service_channel *s,unsigned slot,unsigned edge,unsigned reason,
    uint64_t counter,uint64_t queued,uint64_t at)
{
    ws63_rx_fifo_wait *p=&s->fifo_wait[slot];
    struct ws63_rx_delay *m=&p->first;
    if(!queued || queued>at || counter==UINT64_MAX) {
        if(p->unresolved==UINT16_MAX)s->fifo_overflow=1;else ++p->unresolved;
        return;
    }
    if(m->reason) {
        if(m->counter==counter && m->queued_us==queued && m->handle==s->native.handle &&
           m->epoch==s->rx_epoch && m->parent==s->generation && m->stream==s->stream_generation)return;
        if(p->unresolved==UINT16_MAX)s->fifo_overflow=1;else ++p->unresolved;
    }
    m->counter=counter;m->queued_us=queued;m->seen_us=at;
    m->parent=s->generation;m->stream=s->stream_generation;m->epoch=s->rx_epoch;
    m->handle=s->native.handle;m->reason=(uint8_t)reason;m->edge=(uint8_t)edge;
}
#endif
#endif
#ifdef WS63_RX_PRIOR_HISTORY
/* Use the previous Host's complete history only from its direct successor.
 * The old record is read after the push and before clearing the checkpoint. */
static __attribute__((noinline)) void fifo_cross(ws63_rx_fifo_wait *p,
    const receive_resolution *q,uint32_t us)
{
    struct ws63_rx_cross_sample *v=&p->peak;
    if(v->calls++ && us<=v->delay_us)return;
    const ws63_native_rx *r=q->record;
    v->delay_us=us;v->group=r->native_base;v->queued_us=r->enqueue_after_us;
    v->take_us=r->dequeued_us;v->parsed_us=q->host_us;v->complete_us=q->complete_us;
    v->projected_us=q->projected_us;v->target_us=q->due;v->decision_us=q->channel->rx.last_observation;
    const ws63_rx_wake_trace *w=&r->wake;
    v->notify_token=w->notify_token;v->notify_post=w->notify_post;
    v->take_token=w->take_token;v->take_post=w->take_post;v->stage=r->notify_stage;
    v->check_us=0;v->edge=0;v->reason=0;
    v->result=ws63_native_work_rx_prior(w,r->enqueue_before_us,r->enqueue_after_us,
        r->dequeued_us,r->notify_stage,r->notify_age_us,&v->prior);
    v->tx_matches=0;
    if(v->result!=AUDIO_OK || !v->prior.tx_ticket)return;
    for(unsigned i=0;i<2;++i) {
        const ws63_recent_publish *tx=&q->channel->timing.recent[i];
        if(tx->ticket==v->prior.tx_ticket && tx->parent==v->prior.tx_parent &&
           tx->stream==v->prior.tx_stream) {
            ++v->tx_matches;v->tx=*tx;
        }
    }
}
#endif
#ifdef WS63_TURN_OLD_AXIS
static void fifo_history(ws63_service_channel *s,ws63_rx_fifo_wait *p,const ws63_native_rx *r,
    uint64_t due,unsigned late)
{
    struct ws63_rx_delay *m=&p->first;
    if(m->reason) {
        if(m->counter==r->native_base && m->queued_us==r->enqueue_after_us &&
           m->seen_us<=r->dequeued_us && m->epoch==r->stream_epoch && m->stream==s->stream_generation &&
           m->parent==r->generation && m->handle==r->handle && m->reason<=BLOCK_SINK_SOON && m->edge<3) {
            unsigned k=m->reason-1u;
            ++p->deferred[k];++p->by_edge[m->edge];
#ifdef WS63_RX_PRIOR_HISTORY
            if(p->peak.calls && p->peak.group==r->native_base && p->peak.queued_us==r->enqueue_after_us &&
               p->peak.take_us==r->dequeued_us) {
                p->peak.check_us=m->seen_us;p->peak.reason=m->reason;p->peak.edge=m->edge;
            }
#endif
            if(late) {
                ++p->late_deferred[k];++p->late_edge[m->edge];
                if(due && m->seen_us<due)++p->seen_before;
                else if(due)++p->late_at_first;
            }
        } else {
            if(p->unresolved==UINT16_MAX)s->fifo_overflow=1;else ++p->unresolved;
            if(late)++p->without_check;
        }
        m->reason=0;
    } else if(late)++p->without_check;
#if defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE) && defined(WS63_AUDIO_PCM_RX_LAST_GOOD)
    /* A rejected ISR span can cover a projected deadline even though
     * projection with the previous sample succeeds. It is not CPU time. */
    const ws63_rx_clock_failure *f=&s->timing.rx_clock.current;
    if(f->provider.retained_after_span && f->parent==r->generation &&
       f->identity.rx_epoch==r->stream_epoch && f->identity.native_epoch==s->native.epoch &&
       f->identity.stream==s->stream_generation && f->identity.native_base==r->native_base &&
       f->identity.enqueue_after_us==r->enqueue_after_us && f->identity.dequeued_us==r->dequeued_us) {
        const ws63_controller_pair_reject *b=&f->provider.rejected;
        ++p->retained;
        if(!late || !f->provider.valid || f->result!=AUDIO_OK || b->condition!=WS63_PAIR_SPAN ||
           !due || r->dequeued_us<due || b->after_us<=b->before_us)++p->irq_unknown;
        else if(r->enqueue_after_us<=b->before_us && b->before_us<=due &&
                due<b->after_us && b->after_us<=r->dequeued_us)++p->irq_covers;
        else ++p->irq_after;
    }
#endif
}
#endif
#endif
/* Only after the existing owner, handle, epoch and identity checks and
 * synchronous periodic push. Skips pre-decoder rejects, includes late pushes.
 * No time reads, locks, dispatches or changes to the borrowed queue record. */
static void fifo_wait(ws63_service_channel *s,const receive_resolution *q)
{
    const ws63_native_rx *r=q->record;
    uint64_t observed=q->host_us,due=q->due;
    unsigned slot=s->rx_totals.epochs;
    if(slot>=2 || s->rx_resyncs || !s->stream_generation || !s->rx_epoch) {
        s->fifo_overflow=1;return;
    }
    ws63_rx_fifo_wait *p=&s->fifo_wait[slot];
    uint32_t seen=(uint32_t)p->samples+p->errors;
    uint64_t attempts=s->rx.causes.push_attempts;
    if(attempts==seen)return;
    if(attempts!=seen+1u || seen>=UINT16_MAX ||
       (seen && (p->stream!=s->stream_generation || p->epoch!=r->stream_epoch))) {
        s->fifo_overflow=1;return;
    }
    if(!seen){p->stream=s->stream_generation;p->epoch=r->stream_epoch;}
    if(!r->enqueue_before_us || r->enqueue_before_us>r->enqueue_after_us ||
       r->enqueue_after_us>r->dequeued_us || r->dequeued_us>observed) {++p->errors;return;}
    uint64_t delta=r->dequeued_us-r->enqueue_after_us;
    if(delta>UINT32_MAX){++p->errors;s->fifo_overflow=1;return;}
    uint32_t us=(uint32_t)delta;
    const ws63_rx_wake_trace *w=&r->wake;
    if(!p->samples || us>p->max_us) {
        p->max_us=us;p->event=r->native_event;
        p->notify_post=w->notify_post;p->take_post=w->take_post;p->route=w->valid?w->route:0;
    }
    ++p->samples;
    ++p->bins[us<250?0:us<500?1:us<1000?2:us<2000?3:us<3000?4:5];
#ifdef WS63_RX_NOTIFY_STAGE
    uint64_t total=s->rx.causes.push_late;
    unsigned late=total!=p->late;
    if(late) {
        if(total!=p->late+1u){s->fifo_overflow=1;return;}
        ++p->late;
        if(!due)++p->no_target;
        else if(r->dequeued_us>=due)++p->at_take;
        else ++p->after_take;
    }

#else
    (void)due;
#endif
    /* Only ACTIVE has a running notify owner. A pending producer can still
     * report the preceding post. Never infer a stage from take_post. */
    if(!w->valid || w->cancelled || w->route<WS63_RX_WAKE_ACTIVE || w->route>WS63_RX_WAKE_WRITE)
        ++p->unknown;
    else if(w->route==WS63_RX_WAKE_ACTIVE) {
        if((w->state&(WS63_RX_PENDING|WS63_RX_ACTIVE|WS63_RX_PRODUCING))!=(WS63_RX_PENDING|WS63_RX_ACTIVE) ||
           !w->notify_post || !w->notify_token)++p->unknown;
        else {
            unsigned cross;
            if(w->notify_post==w->take_post && w->notify_token==w->take_token) {
                ++p->same;cross=0;
            } else if(w->take_post && w->take_token && w->notify_post==w->take_post-1u &&
                    w->notify_token==w->take_token-1u) {
                ++p->cross;cross=1;
            } else {++p->unknown;cross=2;}
#ifdef WS63_RX_NOTIFY_STAGE
            if(cross<2) {
                unsigned m=r->notify_stage;
                unsigned k=!m || m>WS63_HOST_STAGE_LAST?0:m==WS63_STAGE_PERIODIC?1:
                    m==WS63_STAGE_PUBLIC?2:m==WS63_STAGE_FLUSH?3:m==WS63_STAGE_ROOT_RX?4:5;
                ++p->phase[cross][k];
                if(late)++p->phase_late[cross][k];
#ifdef WS63_RX_PRIOR_HISTORY
                if(late && cross)fifo_cross(p,q,us);
#endif
            }
#else
            (void)cross;
#endif
        }
    }
#if defined(WS63_RX_NOTIFY_STAGE) && defined(WS63_TURN_OLD_AXIS)
    fifo_history(s,p,r,due,late);
#endif
}
#endif
static void rx(const ws63_native_rx *r,void *user)
{
    ws63_service_channel *s=user;
    if(!context(s))return; /* No unsafe write from a foreign context. */
    ++s->rx_seen;
    if(r->generation!=s->generation || r->handle!=s->native.handle) { ++s->rx_foreign;return; }
    if(s->fault || s->closing) { ++s->rx_faulted;return; }
    if(receive_admission(s)!=AUDIO_OK) { ++s->rx_faulted;return; }
    if(s->local_receive_closed || ((s->owner->queued || s->owner->inflight) && s->owner->request.opcode==AUDIO_AS_STOP &&
        (s->owner->request.mask&2u)) || (s->rx_epoch && !s->receiving)) { ++s->rx_stopped;return; }
    if(!s->media_enabled || !s->receiving) { ++s->prestart_rx;return; }
    if(radio_poll(s)!=AUDIO_OK || s->radio_lost) { ++s->rx_sync_dropped;return; }
    if(r->stream_epoch!=s->rx_epoch) { ++s->stale_media_rx;return; }
    if(!r->metadata_valid || !(r->status&0x8000u) || (r->status&0x3b3fu)) { ++s->invalid_media_rx;return; }
    uint64_t now=uapi_tcxo_get_us();
    if(now>UINT64_MAX-20000u || r->native_base>UINT64_MAX-31u) { ++s->invalid_media_rx;return; }
    audio_iob_periodic_identity identity;
#ifdef WS63_AUDIO_PCM_READY_PROJECT
    const audio_iob_wire *accepted=NULL;
    if(receive_identity(s,r,now,&identity,&accepted)!=AUDIO_OK){++s->invalid_media_rx;return;}
#else
    if(receive_identity(s,r,now,&identity,NULL)!=AUDIO_OK){++s->invalid_media_rx;return;}
#endif
    /* Air metadata only, never a sequence or private header read from PCM. */
#if defined(WS63_AUDIO_PCM_BODY_TRANSPORT) && !defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    audio_result result=audio_periodic_push_identified_local(&s->rx,s->stream_generation,&identity,
        r->payload,r->length,now,now+20000u);
#elif defined(WS63_AUDIO_PCM_SERVICE_TIMING)
#ifndef WS63_AUDIO_PCM_READY_PROJECT
    uint64_t due=s->timing.projected.latest_us;
    if(due>UINT64_MAX-AUDIO_WS63_PERIODIC_DISPATCH_WINDOW_US){++s->invalid_media_rx;return;}
    const audio_delivery_projection projection={.earliest_us=s->timing.projected.earliest_us,
        .latest_us=due,.protocol_tick=identity.delivery.coarse,.protocol_fine_us=identity.delivery.fine_us,
        .mapping_sequence=s->timing.clock.reference.sequence,.schedule_epoch=s->native.epoch,
        .kind=AUDIO_DELIVERY_CONDITIONAL_PROJECTION};
#endif
    uint32_t clock_errors=s->rx.timing.clock_errors,backwards=s->rx.timing.clock_backwards;
#ifdef WS63_AUDIO_PCM_RX_ADMISSION_TRACE
    unsigned chain_begin=s->r1_failures.used;
#ifndef WS63_AUDIO_PCM_READY_PROJECT
    uint64_t projected_us=uapi_tcxo_get_us();
#endif
#endif
#ifdef WS63_AUDIO_PCM_READY_PROJECT
    receive_resolution resolution={.channel=s,.record=r,.wire=accepted,.host_us=now};
    audio_result result=audio_periodic_push_identified_resolved(&s->rx,s->stream_generation,&identity,
        r->payload,r->length,resolve_receive,&resolution);
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
    uint64_t due=resolution.due;
#endif
#ifdef WS63_AUDIO_PCM_RX_ADMISSION_TRACE
    uint64_t projected_us=resolution.projected_us;
#endif
#elif defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    audio_result result=audio_periodic_push_identified(&s->rx,s->stream_generation,&identity,
        r->payload,r->length,due,due+AUDIO_WS63_PERIODIC_DISPATCH_WINDOW_US,&projection);
#else
    audio_result result=audio_periodic_push_projected(&s->rx,s->stream_generation,
        identity.counter,r->payload,r->length,due,due+AUDIO_WS63_PERIODIC_DISPATCH_WINDOW_US,&projection);
#endif
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
    zero_receive(s,r,&identity,due,uapi_tcxo_get_us(),result);
#endif
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
    if(clock_errors!=s->rx.timing.clock_errors || backwards!=s->rx.timing.clock_backwards) {
        ++s->rx_push_failed;(void)fail(s,result);return;
    }
#else
    (void)clock_errors;(void)backwards;
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    receive_failures(s);
#ifdef WS63_AUDIO_PCM_RX_ADMISSION_TRACE
    receive_chain(s,r,&identity,chain_begin,now,projected_us);
#ifdef WS63_RX_FIFO_WAIT
    fifo_wait(s,&resolution);
#endif
#endif
#endif
#else
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
    /* The untimed assembler may deliver to its Host callback in this call.
     * Stamp before admission; do not order a later observation before it. */
    uint64_t zero_enter=uapi_tcxo_get_us();
#endif
    audio_result result=audio_periodic_push(&s->rx,s->stream_generation,
        identity.counter,r->payload,r->length,now,now+20000u);
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
    zero_receive(s,r,&identity,0,zero_enter,result);
#endif
#endif
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
    /* Only accepted, timed, single-PDU controller groups can provide
     * the next ordering point. A cutover may already be serving a
     * prepared wire while the original channel is still installed. */
    if(result==AUDIO_OK && (s->native.origin_group>s->timing.turn.anchor_group ||
       s->native.wire.instant!=s->timing.turn.anchor_tick
#ifdef WS63_TURN_RX_GAP
       || (!s->role && s->native.origin_group==s->timing.turn.anchor_group &&
           s->native.wire.instant==s->timing.turn.anchor_tick)
#endif
       ) &&
       identity.counter==identity.group && identity.group==r->native_base &&
       (uint16_t)identity.group==r->native_event && r->native_event==r->group_counter &&
       identity.group>=s->native.origin_group && !s->radio_lost &&
#ifdef WS63_AUDIO_PCM_READY_PROJECT
       accepted==&s->native.wire &&
#endif
       s->native.wire.group_interval && s->native.wire.first_new_packets==1 &&
       s->native.wire.second_new_packets==1 && s->native.wire.first_flush==1 &&
       s->native.wire.second_flush==1 && s->timing.projected.earliest_us &&
       s->timing.projected.latest_us-s->timing.projected.earliest_us<=AUDIO_WS63_PERIODIC_CLOCK_US) {
        s->rx_order=(struct ws63_rx_order_point){
            .group=identity.group,.origin=s->native.origin_group,.due_us=s->timing.projected.latest_us,
            .observed_us=s->timing.clock.after_us,.parent=s->generation,.stream=s->stream_generation,
            .epoch=s->rx_epoch,.native_epoch=s->native.epoch,.instant=s->native.wire.instant,
            .period_us=s->native.wire.group_interval*AUDIO_WS63_SLOT_US};
    }
#endif
    if(result!=AUDIO_OK)++s->rx_push_failed;else ++s->rx_pushed;
}
/* Called only by the serialized Host owner. Archive exactly after successful
 * stop: callback borrowers must have returned and partial slots been cancelled.
 * The next init may clear per-epoch statistics, never these lifetime totals. */
static audio_result rx_stop(ws63_service_channel *s)
{
    audio_result r=audio_periodic_stop(&s->rx);
    if(r!=AUDIO_OK)return r;
#if defined(WS63_AUDIO_PCM_RX_ENTRY) && defined(WS63_AUDIO_PCM_SOURCE_TIMER)
    s->rx_cover_pending=0;
#endif
    if(s->rx_epoch_active) {
#define ACCUMULATE(k) s->rx_totals.k+=s->rx.stats.k
        ACCUMULATE(accepted);ACCUMULATE(delivered);ACCUMULATE(duplicates);
        ACCUMULATE(stale);ACCUMULATE(invalid);ACCUMULATE(expired);
        ACCUMULATE(overflow);ACCUMULATE(cancelled);
#undef ACCUMULATE
#define ACCUMULATE_CAUSE(k) s->rx_totals.causes.k+=s->rx.causes.k;
        AUDIO_PERIODIC_CAUSE_FIELDS(ACCUMULATE_CAUSE)
#undef ACCUMULATE_CAUSE
#ifdef WS63_AUDIO_PCM_READY_PROJECT
        s->rx_totals.ready_projections+=s->rx.timing.ready_projections;
        s->rx_totals.ready_late_bind+=s->rx.timing.ready_late_bind;
        s->rx_totals.ready_rejected+=s->rx.timing.ready_rejected;
        s->rx_totals.ready_rollbacks+=s->rx.timing.ready_rollbacks;
#endif
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
        s->rx_totals.late.checked+=s->rx.timing.late_checked;
        s->rx_totals.late.kept+=s->rx.timing.late_kept;
        s->rx_totals.late.budget+=s->rx.timing.late_budget;
        s->rx_totals.late.unavailable+=s->rx.timing.late_unavailable;
        s->rx_totals.late.errors+=s->rx.timing.late_errors;
#endif
        if(s->rx.stats.high_water>s->rx_totals.high_water)
            s->rx_totals.high_water=s->rx.stats.high_water;
        ++s->rx_totals.epochs;s->rx_epoch_active=0;
    }
    return AUDIO_OK;
}
static __attribute__((noinline)) audio_result receive_admission(ws63_service_channel *s)
{
    if(!s->media_context || !s->receiving || s->local_receive_closed)return AUDIO_OK;
    audio_stop_observation stop;
    audio_result observed=audio_backend_stop_snapshot(s->media_context,&stop);
    if(observed!=AUDIO_OK)return fail(s,observed);
    if(stop.current_generation!=s->stream_generation)return fail(s,AUDIO_E_STALE);
    if(stop.state!=AUDIO_STOPPING)return AUDIO_OK;
    if(!stop.active)return fail(s,AUDIO_E_STATE);
    if(s->receive_admission.closures==UINT32_MAX ||
       s->receive_admission.cancelled>UINT32_MAX-AUDIO_RX_SLOTS)return fail(s,AUDIO_E_RESOURCE);
    /* Only this task owns the assembler copies. Do not alter native RX epoch,
     * TX pause/retirement, owner.streaming or protocol operation completion. */
    uint64_t before=uapi_tcxo_get_us(),cancelled=s->rx.stats.cancelled;
    uint32_t relation[4]={0},late_ready=0,total=0;uint8_t captured=0;
    for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)if(s->rx.slots[i].active) {
        const audio_periodic_slot *p=&s->rx.slots[i];unsigned kind=3;
        if(s->rx.timed && p->delivery<p->deadline && stop.clock_valid) {
            if(stop.accepted.after_us<p->delivery)kind=0;
            else if(stop.accepted.before_us>=p->deadline)kind=2;
            else if(stop.accepted.before_us>=p->delivery && stop.accepted.after_us<p->deadline)kind=1;
        }
        ++total;++relation[kind];
        if(kind==2 && p->ready && p->status==AUDIO_RX_VALID)++late_ready;
        if((unsigned)s->receive_admission.samples+captured<4) {
            s->receive_admission.sample[s->receive_admission.samples+captured++]=(ws63_stop_cancel_sample){
                .group=p->group,.target_us=p->delivery,.deadline_us=p->deadline,
                .stop_before_us=stop.accepted.before_us,.stop_after_us=stop.accepted.after_us,
                .generation=s->stream_generation,.token=stop.accepted.token,.closure=s->receive_admission.closures+1u,
                .timed=s->rx.timed,.ready=p->ready,.status=p->status,.kind=(uint8_t)kind};
        }
    }
    if(s->rx.initialized) {
        audio_result r=rx_stop(s);if(r!=AUDIO_OK)return fail(s,r);
    }
    uint64_t after=uapi_tcxo_get_us(),delta=s->rx.stats.cancelled-cancelled;
    if(delta>AUDIO_RX_SLOTS || delta!=total)return fail(s,AUDIO_E_DATA);
    s->local_receive_closed=1;++s->receive_admission.closures;
    s->receive_admission.cancelled+=(uint32_t)delta;
    s->receive_admission.generation=s->stream_generation;s->receive_admission.state=AUDIO_STOPPING;
    s->receive_admission.before_us=before;s->receive_admission.after_us=after;
    s->receive_admission.clock_valid=(uint32_t)(before>0 && after>=before);
    s->receive_admission.stop_before_us=stop.accepted.before_us;s->receive_admission.stop_after_us=stop.accepted.after_us;
    s->receive_admission.stop_token=stop.accepted.token;s->receive_admission.stop_clock_valid=stop.clock_valid;
    s->receive_admission.before_target+=relation[0];s->receive_admission.in_window+=relation[1];
    s->receive_admission.after_deadline+=relation[2];s->receive_admission.unknown+=relation[3];
    s->receive_admission.late_ready+=late_ready;s->receive_admission.samples=(uint8_t)(s->receive_admission.samples+captured);
    return AUDIO_OK;
}
static audio_result radio_fence(ws63_service_channel *s,int lost)
{
    if(s->rx_epoch==UINT32_MAX)return fail(s,AUDIO_E_RESOURCE);
    audio_result r=ws63_native_iob_rx_epoch(s->native.handle,s->generation,s->rx_epoch+1u);
    if(r!=AUDIO_OK)return fail(s,r);
    ++s->rx_epoch;
    if(s->rx.initialized && (r=rx_stop(s))!=AUDIO_OK)return fail(s,r);
    if(!lost) {
        if(s->rx_resyncs==UINT32_MAX)return fail(s,AUDIO_E_RESOURCE);
        uint64_t highest=s->rx.highest,completed=s->rx.completed;uint8_t have=s->rx.have_highest;
        r=receive_init(s,s->stream_generation);
        if(r!=AUDIO_OK)return fail(s,r);
        /* Same stream: old completed SDUs remain duplicates after radio
         * recovery. Only partial payload ownership and time mapping reset. */
        s->rx.highest=highest;s->rx.completed=completed;s->rx.have_highest=have;
        s->rx_epoch_active=1;++s->rx_resyncs;
    }
    s->radio_lost=(uint8_t)lost;
    if(s->callbacks.event) {
        audio_event e={AUDIO_EVENT_SYNC,AUDIO_START,AUDIO_OK,AUDIO_STREAMING,
            lost?AUDIO_SYNC_LOST:AUDIO_SYNC_NONE,s->stream_generation};
        s->callbacks.event(s->callbacks.user,&e); /* private task bridge only */
    }
    return AUDIO_OK;
}
static audio_result radio_poll(ws63_service_channel *s)
{
    ws63_iob_sync_status status;
    audio_result r=ws63_native_iob_sync_status(s->native.handle,s->generation,&status);
    if(r!=AUDIO_OK)return fail(s,r);
    if(!status.active)return AUDIO_OK; /* legacy/non-PCM has no radio watch */
    if(status.expired)return fail(s,AUDIO_E_TIMEOUT);
    if(status.recovered>status.losses || status.losses-status.recovered!=status.lost)return fail(s,AUDIO_E_DATA);
    if(status.losses<s->radio_losses || status.recovered<s->radio_recovered)return fail(s,AUDIO_E_STALE);
    if(status.losses!=s->radio_losses || (status.lost && !s->radio_lost)) {
        r=radio_fence(s,1);if(r!=AUDIO_OK)return r;
    }
    if(!status.lost && s->radio_lost) { r=radio_fence(s,0);if(r!=AUDIO_OK)return r; }
    s->radio_losses=status.losses;s->radio_recovered=status.recovered;
    return AUDIO_OK;
}
static void open_count(ws63_open_admission_trace *t,uint32_t *n)
{ if(*n!=UINT32_MAX)++*n;else t->saturated=1; }
static void open_capture(ws63_service_channel *s,ws63_open_admission_sample *p,uint8_t stage,audio_result r)
{
    memset(p,0,sizeof(*p));p->observed_us=uapi_tcxo_get_us();
    p->stage=stage;p->result=r;p->control=s->open_control;p->held=s->open_control_held;
    p->sent=s->sent;p->received=s->received;p->acked=s->acked;p->native_state=(uint8_t)s->native.state;
    p->probe_result=ws63_native_llcp_open_probe(s->acb,s->generation,&p->map);
}
static void open_progress(ws63_service_channel *s,uint8_t stage,audio_result r)
{
    ws63_open_admission_trace *t=&s->open_admission;
    if(t->epoch!=s->work.epoch || t->have_terminal || stage>=WS63_OPEN_STAGES)return;
    open_count(t,&t->checks);open_count(t,&t->stages[stage]);
    t->last_stage=stage;t->last_result=r;t->last_us=uapi_tcxo_get_us();
    if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE || r==AUDIO_E_NO_CREDIT) {
        open_count(t,&t->waits);
        if(!t->have_first){open_capture(s,&t->first,stage,r);t->have_first=1;}
    }
}
static void open_terminal(ws63_service_channel *s,audio_result r)
{
    ws63_open_admission_trace *t=&s->open_admission;
    if(!s->working || s->work.opcode!=AUDIO_AS_OPEN || t->epoch!=s->work.epoch || t->have_terminal)return;
    open_capture(s,&t->terminal,t->last_stage,r);t->have_terminal=1;
}
static __attribute__((noinline)) audio_result fail_at(ws63_service_channel *s,audio_result r,uint32_t site)
{
    if(s->fault==AUDIO_OK && !s->first_failure.seen) {
        ws63_channel_first_failure *f=&s->first_failure;
        *f=(ws63_channel_first_failure){.site=site,.generation=s->generation,
            .stream=s->stream_generation,.epoch=s->native.epoch,.backend_site=s->backend_fault_site,
            .result=r,.seen=1,
            .ready=s->ready,.closing=s->closing,.working=s->working,
            .receiving=s->receiving,.transmitting=s->transmitting,
            .owner_active=s->owner?s->owner->active:0};
        f->parent_read=ws63_native_llcp_parent_failure(s->acb,s->generation,&f->parent_live);
    }
    if(s->fault==AUDIO_OK)open_terminal(s,r); /* Capture before fault/teardown. */
    if(s->fault==AUDIO_OK)s->fault=r;
    if(s->working)(void)audio_as_owner_channel_fault(s->owner,s->generation,s->work.epoch,s->fault);
    s->ready=0;s->closing=1;s->receiving=s->transmitting=0;
    /* A transmitted/received indication may have made the peer own an event.
     * Parent teardown is required, including before local construction. */
    s->needs_parent_close=1;
    return s->fault;
}
#ifdef WS63_AUDIO_IOB_PARAMETERS
enum { PARAMETER_NONE,PARAMETER_OPEN,PARAMETER_LOCAL,PARAMETER_PEER };
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
static void parameter_trace_drop(ws63_service_channel *s,int invalid)
{
    uint32_t *n=invalid?&s->parameter_trace.invalid:&s->parameter_trace.overflow;
    if(*n==UINT32_MAX)s->parameter_trace.saturated=1;else ++*n;
}
static ws63_parameter_trace_record *parameter_trace_next(ws63_service_channel *s,uint8_t kind)
{
    ws63_parameter_trace *t=&s->parameter_trace;
    if(t->reported || t->used>=16) { parameter_trace_drop(s,0);return NULL; }
    uint64_t now=uapi_tcxo_get_us();
    if(!now || (t->used && now<t->record[t->used-1u].captured_us)) {
        parameter_trace_drop(s,1);return NULL;
    }
    ws63_parameter_trace_record *r=&t->record[t->used++];
    *r=(ws63_parameter_trace_record){.captured_us=now,.epoch=s->parameters.epoch,
        .stream=s->stream_generation,.sequence=s->parameters.sequence,.kind=kind,
        .tag=s->parameters.tag,.origin=s->parameter_origin,
        .media=(uint8_t)((s->transmitting?1u:0u)|(s->receiving?2u:0u))};
    return r;
}
audio_result ws63_service_channel_parameter_trace_report(ws63_service_channel *s)
{
    if(!s || osal_in_interrupt() || s->task!=osal_get_current_tid() || s->busy)return AUDIO_E_CONTEXT;
    if(!s->generation)return AUDIO_E_STATE;
    if(s->parameters.active || s->native.owned || s->tx_open || s->rx.initialized || s->working ||
       s->owner->associated || s->owner->queued || s->owner->inflight)return AUDIO_E_BUSY;
    ws63_parameter_trace *t=&s->parameter_trace;
    if(t->reported)return AUDIO_OK;
    t->reported=1;
    osal_printk("[AUDIOCTRL] IOB_PARAMETER_TRACE version=1 generation=%u role=%u records=%u overflow=%u invalid=%u saturated=%u retired=1 render=whole-line irq=0\r\n",
        s->generation,s->role,t->used,t->overflow,t->invalid,t->saturated);
    for(unsigned i=0;i<t->used;i++) {
        const ws63_parameter_trace_record *r=&t->record[i];
        osal_printk("[AUDIOCTRL] IOB_PARAMETER_TRACE_ROW version=1 generation=%u ordinal=%u captured_us=%llu epoch=%u stream=%u sequence=%u kind=%u tag=%u origin=%u media=%u result=%d irq=0\r\n",
            s->generation,i,(unsigned long long)r->captured_us,r->epoch,r->stream,r->sequence,
            r->kind,r->tag,r->origin,r->media,r->result);
        if(!r->kind) {
            char text[105];
            if(!ws63_trace_hex(text,sizeof(text),r->value.bytes,r->length))return AUDIO_E_DATA;
            osal_printk("[AUDIOCTRL] IOB_PARAMETER_PACKET generation=%u epoch=%u side=%s opcode=%u length=%u irq=0 bytes=%s\r\n",
                s->generation,r->epoch,r->side?"rx":"tx",r->opcode,r->length,text);
        } else {
            const uint32_t *c=r->value.counts;
            osal_printk("[AUDIOCTRL] IOB_PARAMETERS_SCOPE version=2 generation=%u epoch=%u role=%u sequence=%u tag=%u result=%d accepted=%u requests=%u responses=%u acks=%u cancelled=%u timeouts=%u parent_close=%u origin=%u iso_update=0 irq=0\r\n",
                s->generation,r->epoch,s->role,r->sequence,r->tag,r->result,r->accepted,
                c[0],c[1],c[2],c[3],c[4],r->parent_close,r->origin);
        }
    }
    return AUDIO_OK;
}
#endif
#ifdef WS63_AUDIO_IOB_PARAMETER_TIMING
static ws63_parameter_time_sample parameter_time_begin(const ws63_service_channel *s,uint16_t opcode)
{
    return (ws63_parameter_time_sample){.before_us=uapi_tcxo_get_us(),.epoch=s->parameters.epoch,
        .stream=s->stream_generation,.sequence=s->parameters.sequence,.opcode=opcode,
        .tag=s->parameters.tag,.origin=s->parameter_origin,
        .media=(uint8_t)((s->transmitting?1u:0u)|(s->receiving?2u:0u))};
}
#endif
static void parameter_packet(ws63_service_channel *s,const char *side,uint16_t op,const audio_iob_wire *w)
{
    if(s->parameter_records>=8) {
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
        parameter_trace_drop(s,0);
#endif
        return;
    }
#ifdef WS63_AUDIO_IOB_PARAMETER_TIMING
    ws63_parameter_time_sample sample=parameter_time_begin(s,op);
#endif
    uint8_t bytes[52];size_t n=0;
    if(op!=3 && audio_iob_wire_encode(op,w,bytes,sizeof(bytes),&n)!=AUDIO_OK) {
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
        parameter_trace_drop(s,1);
#endif
        return;
    }
    ++s->parameter_records;
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
    ws63_parameter_trace_record *record=parameter_trace_next(s,0);
    if(record) {
        record->opcode=op;record->side=(uint8_t)(side[0]=='r');record->length=(uint8_t)n;
        memcpy(record->value.bytes,bytes,n);
    }
#else
    osal_printk("[AUDIOCTRL] IOB_PARAMETER_PACKET generation=%u epoch=%u side=%s opcode=%u length=%u irq=0 bytes=",
        s->generation,s->parameters.epoch,side,op,(unsigned)n);
    for(size_t i=0;i<n;i++)osal_printk("%02x",bytes[i]);
    osal_printk("\r\n");
#endif
#ifdef WS63_AUDIO_IOB_PARAMETER_TIMING
    ws63_parameter_timing_record(&s->parameter_timing,WS63_PARAMETER_PACKET_TIME,&sample,uapi_tcxo_get_us(),AUDIO_OK);
#endif
}
static audio_result parameter_send(void *user,uint16_t op,const audio_iob_wire *w)
{
    ws63_service_channel *s=user;
    uint64_t now=uapi_tcxo_get_us();
    if(!now || now<s->parameters.last_us)return AUDIO_E_DATA;
    if(now>=s->parameters.deadline_us)return AUDIO_E_TIMEOUT;
    audio_result r=op==3?ws63_native_llcp_reject(s->acb,AUDIO_IOB_PARAMETERS_REQ,14):
        ws63_native_llcp_send(s->acb,op,w);
    if(r==AUDIO_OK)parameter_packet(s,"tx",op,w);
    return r;
}
static audio_result parameter_quiet(void *user)
{
    ws63_service_channel *s=user;
    return ws63_native_llcp_tx_quiescent(s->acb,s->generation);
}
#ifdef WS63_AUDIO_IOB_PARAMETER_TIMING
static __attribute__((noinline)) audio_result parameter_validate_body(void *user,const audio_iob_wire *w)
#else
static __attribute__((noinline)) audio_result parameter_validate(void *user,const audio_iob_wire *w)
#endif
{
    ws63_service_channel *s=user;const audio_iob_wire *old=&s->native.wire;
    if(!context(s) || s->closing || s->fault || s->native.state!=WS63_CHANNEL_LINK_READY ||
       s->parameters.epoch!=s->native.epoch)return AUDIO_E_STATE;
    /* A radio label cannot silently reconfigure PCM or change lane/security
     * identities. The present native update installer is phase-only; reject
     * a broader shape before accepting/publishing its label, not at0x26. */
    if(w->set_id!=old->set_id || w->group_id!=old->group_id || w->first_id!=old->first_id ||
       w->second_id!=old->second_id || w->receiver_order!=old->receiver_order ||
       w->first_sdu!=old->first_sdu || w->second_sdu!=old->second_sdu ||
       w->first_period_us!=old->first_period_us || w->second_period_us!=old->second_period_us)
        return AUDIO_E_UNSUPPORTED;
    s->parameter_trial=*w;s->parameter_trial.slot=old->slot;
    uint8_t accepted[56];size_t length=0;
    if(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,old,accepted,sizeof(accepted),&length)!=AUDIO_OK || length!=56)
        return AUDIO_E_DATA;
    audio_result scope=audio_iob_update_phase_match(accepted,&s->parameter_trial);
    if(scope!=AUDIO_OK)return scope;
    if(s->parent_update_pending)return AUDIO_E_BUSY;
    ws63_iob_sync_status sync;audio_result r=ws63_native_iob_sync_status(s->native.handle,s->generation,&sync);
    if(r!=AUDIO_OK)return r;
    if(!sync.active || sync.lost || sync.expired)return AUDIO_E_BUSY;
#ifdef WS63_AUDIO_PCM_SECURE
    r=ws63_native_iob_secure(s->native.handle,s->generation);if(r!=AUDIO_OK)return r;
#endif
    ws63_iob_parent *p=&s->parameter_parent;
    r=ws63_native_llcp_parent(s->acb,s->generation,p);if(r!=AUDIO_OK)return r;
    if(p->reference.role!=s->role || s->native.plan.phase_us%125u)return AUDIO_E_STALE;
    /* Preview placement only: no scheduler, reservation, nonce or clock latch.
     * The future real UPDATE must compute its own last-old-group instant. */
    s->parameter_trial.instant=(p->reference.remote_tick+20u*p->reference.interval_ticks+
        s->native.plan.phase_us/125u)&AUDIO_RADIO_MASK;
#ifdef WS63_AUDIO_PCM_SECURE
    r=ws63_native_iob_translate_owned(&s->parameter_trial,p,uapi_tcxo_get_us(),s->native.crypto_epoch,&s->parameter_plan);
#else
    r=ws63_native_iob_translate(&s->parameter_trial,p,uapi_tcxo_get_us(),&s->parameter_plan);
#endif
    if(r!=AUDIO_OK)return r;
    audio_radio_reference current;
    r=ws63_native_llcp_parent_validate(p,&current);if(r!=AUDIO_OK)return r;
    uint64_t now=uapi_tcxo_get_us();
    if(!now || now<s->parameters.last_us)return AUDIO_E_DATA;
    return now>=s->parameters.deadline_us?AUDIO_E_TIMEOUT:AUDIO_OK;
}
#ifdef WS63_AUDIO_IOB_PARAMETER_TIMING
static __attribute__((noinline)) audio_result parameter_validate(void *user,const audio_iob_wire *w)
{
    ws63_service_channel *s=user;ws63_parameter_time_sample sample=parameter_time_begin(s,0);
    audio_result r=parameter_validate_body(user,w);
    ws63_parameter_timing_record(&s->parameter_timing,WS63_PARAMETER_VALIDATE_TIME,&sample,uapi_tcxo_get_us(),r);
    return r;
}
audio_result ws63_service_channel_parameter_timing_report(ws63_service_channel *s)
{
    if(!s || osal_in_interrupt() || s->task!=osal_get_current_tid() || s->busy)return AUDIO_E_CONTEXT;
    if(!s->generation)return AUDIO_E_STATE;
    if(s->parameters.active || s->native.owned || s->tx_open || s->rx.initialized || s->working ||
       s->owner->associated || s->owner->queued || s->owner->inflight)return AUDIO_E_BUSY;
    ws63_parameter_timing *t=&s->parameter_timing;
    if(t->reported)return AUDIO_OK;
    t->reported=1;
    osal_printk("[AUDIOCTRL] IOB_PARAMETER_TIMING version=1 generation=%u role=%u buckets=6 invalid_stage=%u scope=wall-includes-preemption-not-WCET"
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
        " output=retired"
#endif
        " irq=0\r\n",
        s->generation,s->role,t->invalid_stage);
    for(unsigned stage=0;stage<WS63_PARAMETER_TIME_STAGES;stage++)for(unsigned phase=0;phase<2;phase++) {
        const ws63_parameter_time_bucket *b=&t->bucket[stage][phase];const ws63_parameter_time_sample *m=&b->maximum;
        osal_printk("[AUDIOCTRL] IOB_PARAMETER_TIMING_ROW version=1 generation=%u role=%u stage=%u phase=%u calls=%u valid=%u invalid=%u saturated=%u min_us=%llu total_us=%llu max_us=%llu before_us=%llu after_us=%llu epoch=%u stream=%u sequence=%u tag=%u opcode=%u origin=%u media=%u result=%d irq=0\r\n",
            s->generation,s->role,stage,phase,b->calls,b->valid,b->invalid,b->saturated,
            (unsigned long long)b->minimum_us,(unsigned long long)b->total_us,
            (unsigned long long)(b->valid?m->after_us-m->before_us:0),
            (unsigned long long)m->before_us,(unsigned long long)m->after_us,m->epoch,m->stream,
            m->sequence,m->tag,m->opcode,m->origin,m->media,m->result);
    }
    return AUDIO_OK;
}
#endif
/* One control progression per normal Host pass. Core take is consumed here,
 * independently of OPEN/media work and of the local result reader. A passive
 * peer transaction therefore never waits for an application to drain a queue. */
static audio_result parameter_progress(ws63_service_channel *s,int ready)
{
    audio_iob_labels *m=&s->parameters;
    audio_result r=audio_iob_labels_poll(m,uapi_tcxo_get_us(),ready);
    if(m->needs_parent_close)s->needs_parent_close=1;
    if(r!=AUDIO_OK && r!=AUDIO_E_BUSY)return fail(s,r);
    if(!m->finished) {
        if(m->needs_parent_close && !s->closing)return fail(s,m->result==AUDIO_OK?AUDIO_E_STATE:m->result);
        return AUDIO_E_BUSY;
    }
    uint32_t sequence;audio_result result;
    r=audio_iob_labels_take(m,s->generation,&sequence,&result);if(r!=AUDIO_OK)return fail(s,r);
    if(s->parameter_reports<8) {
        ++s->parameter_reports;
#ifdef WS63_AUDIO_IOB_PARAMETER_TIMING
        ws63_parameter_time_sample sample=parameter_time_begin(s,0);
#endif
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
        ws63_parameter_trace_record *record=parameter_trace_next(s,1);
        if(record) {
            record->sequence=sequence;record->result=result;
            record->accepted=(uint8_t)(result==AUDIO_OK && m->labels[m->tag].valid);
            record->parent_close=m->needs_parent_close;
            record->value.counts[0]=m->stats.requests;record->value.counts[1]=m->stats.responses;
            record->value.counts[2]=m->stats.acks;record->value.counts[3]=m->stats.cancelled;
            record->value.counts[4]=m->stats.timeouts;
        }
#else
        osal_printk("[AUDIOCTRL] IOB_PARAMETERS_SCOPE version=2 generation=%u epoch=%u role=%u sequence=%u tag=%u result=%d accepted=%u requests=%u responses=%u acks=%u cancelled=%u timeouts=%u parent_close=%u origin=%u iso_update=0 irq=0\r\n",
            s->generation,m->epoch,s->role,sequence,m->tag,result,result==AUDIO_OK && m->labels[m->tag].valid,
            m->stats.requests,m->stats.responses,m->stats.acks,m->stats.cancelled,m->stats.timeouts,m->needs_parent_close,s->parameter_origin);
#endif
#ifdef WS63_AUDIO_IOB_PARAMETER_TIMING
        ws63_parameter_timing_record(&s->parameter_timing,WS63_PARAMETER_SCOPE_TIME,&sample,uapi_tcxo_get_us(),result);
#endif
    }
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
    else parameter_trace_drop(s,0);
#endif
    uint8_t origin=s->parameter_origin;s->parameter_origin=PARAMETER_NONE;
    if(origin==PARAMETER_LOCAL) {
        s->parameter_result=(ws63_parameter_result){.generation=s->generation,.epoch=m->epoch,
            .sequence=sequence,.result=result,.tag=m->tag,.accepted=result==AUDIO_OK && m->labels[m->tag].valid};
        s->parameter_result_pending=1;
    }
    if(origin==PARAMETER_OPEN) {
        if(result==AUDIO_OK)s->parameter_completed_epoch=m->epoch;
        return result;
    }
    /* A safely rejected/unsent local request need not destroy healthy PCM.
     * Publication followed by cancellation/failure does require parent cleanup. */
    if(m->needs_parent_close && !s->closing)return fail(s,result==AUDIO_OK?AUDIO_E_STATE:result);
    return AUDIO_OK;
}
static __attribute__((noinline)) audio_result parameter_gate(ws63_service_channel *s)
{
    audio_iob_labels *m=&s->parameters;
    if(s->parameter_completed_epoch==s->work.epoch)return AUDIO_OK;
    uint64_t now=uapi_tcxo_get_us();audio_result r;
    if(!s->role && s->parameter_requested_epoch!=s->work.epoch) {
        unsigned tag=0;while(tag<16 && (m->used_tags&(1u<<tag)))++tag;
        if(tag==16)return AUDIO_E_RESOURCE;
        s->parameter_trial=s->native.wire;s->parameter_trial.tag=tag;
        r=audio_iob_labels_request(m,s->generation,&s->parameter_trial,now,s->deadline_us);
        if(r!=AUDIO_OK)return r;
        s->parameter_origin=PARAMETER_OPEN;
        s->parameter_requested_epoch=s->work.epoch;
    }
    return parameter_progress(s,1);
}

audio_result ws63_service_channel_parameters_request(ws63_service_channel *s,uint32_t gen,
    uint32_t epoch,const audio_iob_wire *w,uint32_t *sequence)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(gen!=s->generation || epoch!=s->native.epoch)return AUDIO_E_STALE;
    if(!w || !sequence)return AUDIO_E_ARGUMENT;
    if(s->role || !s->ready || s->fault || s->closing || s->parameters.poisoned)return AUDIO_E_STATE;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(s->update.install.core.active || s->update.install.core.finished)return AUDIO_E_BUSY;
#endif
    if(s->working || s->owner->queued || s->owner->inflight || s->parent_update_pending ||
       s->parameter_result_pending || s->parameter_origin!=PARAMETER_NONE)return AUDIO_E_BUSY;
    uint64_t now=uapi_tcxo_get_us();if(!now || now>UINT64_MAX-2000000u)return AUDIO_E_DATA;
    audio_result r=audio_iob_labels_request(&s->parameters,gen,w,now,now+2000000u);
    if(r==AUDIO_OK){s->parameter_origin=PARAMETER_LOCAL;*sequence=s->parameters.sequence;}
    return r;
}
audio_result ws63_service_channel_parameters_take(ws63_service_channel *s,uint32_t gen,
    uint32_t sequence,ws63_parameter_result *out)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(gen!=s->generation)return AUDIO_E_STALE;
    if(!sequence || !out)return AUDIO_E_ARGUMENT;
    if(!s->parameter_result_pending)return AUDIO_E_BUSY;
    if(sequence!=s->parameter_result.sequence)return AUDIO_E_STALE;
    *out=s->parameter_result;s->parameter_result_pending=0;return AUDIO_OK;
}
#endif
audio_result ws63_service_channel_bind(ws63_service_channel *s,audio_as_owner *owner,uint16_t acb,
    uint8_t role,uint32_t id,const audio_callbacks *cb)
{
    if(!s || !owner || !cb || !cb->receive || role>1 || !id || id>0xffffffu)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(s->bound || s->parent_update_owner || s->native.owned || s->tx_open || s->rx.initialized || !owner->active)return AUDIO_E_BUSY;
    if(owner->queued || owner->inflight || owner->associated)return AUDIO_E_BUSY;
    if(!ws63_native_llcp_parent_alive(acb,owner->generation))return AUDIO_E_STATE;
    if(!s->io_registered) {
        audio_result r=ws63_native_iob_init(rx,s);if(r!=AUDIO_OK)return r;
        s->io_registered=1;
    }
    /* Preserve a caller's callback alias before clearing the inactive owner.
     * Avoid a full aggregate temporary when optional control workspaces grow. */
    audio_callbacks callbacks=*cb;
    memset(s,0,sizeof(*s));s->owner=owner;s->callbacks=callbacks;s->task=osal_get_current_tid();
    s->generation=owner->generation;s->acb=acb;s->role=role;s->logical_id=id;s->bound=s->io_registered=1;
#ifdef WS63_AUDIO_IOB_PARAMETERS
    audio_iob_label_ops ops={s,parameter_validate,parameter_send,parameter_quiet};
    audio_result prepared=audio_iob_labels_bind(&s->parameters,s->generation,role,&ops);
    if(prepared!=AUDIO_OK){s->bound=0;return prepared;}
#endif
    audio_result r=audio_as_owner_channel_backend(owner,s->generation,admit,s);
    if(r!=AUDIO_OK) { s->bound=0;return r; }
    owner->configure=configure_admit;owner->clock_us=clock_us;return AUDIO_OK;
}
static __attribute__((noinline)) audio_result media(ws63_service_channel *s,uint32_t generation,const audio_callbacks *cb,audio_context *core)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(!generation || !cb || !cb->receive || !cb->sent)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
    if(!core)return AUDIO_E_UNSUPPORTED; /* explicit policy needs the formal axis */
#endif
    if(s->fault || s->closing)return AUDIO_E_STATE;
    if(s->working || s->receiving || s->transmitting || s->rx_drain_held)return AUDIO_E_BUSY;
    if(generation<=s->stream_generation)return AUDIO_E_STALE;
    if(core && generation!=audio_backend_generation(core))return AUDIO_E_STALE;
    /* Rebinding changes the generation used by TX callbacks. A DONE node is
     * still owned until Host take, even when the radio no longer references it. */
    if(s->rx.busy || s->rx.stats.used)return AUDIO_E_BUSY;
    if(ws63_service_tx_quiet(&s->tx_sdus)!=AUDIO_OK)return AUDIO_E_BUSY;
    if(s->tx_open) {
        audio_result quiet=ws63_native_tx_quiescent(s->native.handle,s->generation);
        if(quiet!=AUDIO_OK)return quiet;
    }
#ifdef WS63_AUDIO_PCM_SECURE
    /* A second media generation must reuse the retained, still-secure ISO;
     * empty queues alone do not certify its live child/crypto identity. Do not
     * publish new callbacks/generation before this check. Initial pre-OPEN
     * binding has no child yet and retains the coordinator's parent guard. */
    if(s->stream_generation || s->ready || s->tx_open || s->native.owned) {
        if(!s->ready || !s->owner->associated ||
           ((s->owner->associated&1u) && !s->tx_open) || !s->native.owned || !s->native.epoch ||
           s->native.state!=WS63_CHANNEL_LINK_READY || s->native.native_retired ||
           s->native.stop_requested)return AUDIO_E_STATE;
        if(s->native.generation!=s->generation)return AUDIO_E_STALE;
        if(!s->native.crypto_epoch)return AUDIO_E_SECURITY;
        audio_result secure=ws63_native_iob_secure(s->native.handle,s->generation);
        if(secure!=AUDIO_OK)return secure;
    }
#endif
    audio_result r=audio_as_owner_media_backend(s->owner,s->generation,1);
    if(r!=AUDIO_OK)return r;
    s->callbacks=*cb;s->stream_generation=generation;s->media_enabled=1;
    s->media_context=core;s->local_receive_closed=0;return AUDIO_OK;
}
audio_result ws63_service_channel_media(ws63_service_channel *s,uint32_t generation,const audio_callbacks *cb)
{ return media(s,generation,cb,NULL); }
audio_result ws63_service_channel_media_context(ws63_service_channel *s,uint32_t generation,const audio_callbacks *cb,audio_context *core)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(!core || !cb || !generation || !cb->receive || !cb->sent)return AUDIO_E_ARGUMENT;
    if(s->fault || s->closing)return AUDIO_E_STATE;
    /* Idempotent only for the exact current owner and all callback identities.
     * Never assume an equal stream number installed this formal core guard. */
    if(generation==s->stream_generation && s->media_context==core && s->media_enabled &&
       generation==audio_backend_generation(core) && s->callbacks.user==cb->user &&
       s->callbacks.receive==cb->receive && s->callbacks.sent==cb->sent &&
       s->callbacks.event==cb->event && s->callbacks.consume==cb->consume)return AUDIO_OK;
    return media(s,generation,cb,core);
}
audio_result ws63_service_channel_source_start(ws63_service_channel *s,uint32_t generation)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(generation!=s->stream_generation)return AUDIO_E_STALE;
    if(!s->media_enabled || !s->ready || s->fault || s->closing || s->transmitting ||
       generation<=s->tx_started_generation)return AUDIO_E_STATE;
    if(s->working || s->owner->queued || s->owner->inflight)return AUDIO_E_BUSY;
    if(ws63_service_tx_quiet(&s->tx_sdus)!=AUDIO_OK)return AUDIO_E_BUSY;
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    if(s->timing.busy)return AUDIO_E_CONTEXT;
#endif
    audio_result r=ws63_native_tx_resume(s->native.handle,s->generation);
    if(r!=AUDIO_OK)return r;
    r=audio_as_owner_source_started(s->owner,s->generation);
    if(r!=AUDIO_OK) { (void)ws63_native_tx_pause(s->native.handle,s->generation);return r; }
    s->transmitting=1;s->tx_started_generation=generation;s->tx_startup_count=0;
#ifdef WS63_AUDIO_VENDOR_TX_RETIRE
#ifdef WS63_AUDIO_QUERY_RESTART
    ws63_tx_retire_start(&s->tx_retire,generation);
#else
    ws63_tx_retire_reset(&s->tx_retire);
#endif
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    s->timing.source_generation=generation;s->timing.origin_valid=s->timing.tx_used=0;
    s->timing.tx_attempts=s->timing.tx_accepted=s->timing.tx_rejected=s->timing.origin_checks=0;
    s->timing.selection_checked=s->timing.selection_late=s->timing.selection_invalid=s->timing.selection_saturated=0;
    s->timing.rejection_used=0;
#ifdef WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG
    memset(&s->timing.source_clock,0,sizeof(s->timing.source_clock));
#endif
    s->timing.receipt_assigned=s->timing.receipt_entry_late=s->timing.receipt_clock_late=0;
    memset(s->timing.reject_stage,0,sizeof(s->timing.reject_stage));
    memset(s->timing.reject_code,0,sizeof(s->timing.reject_code));
    memset(s->timing.rejection,0,sizeof(s->timing.rejection));
#ifdef WS63_AUDIO_PCM_SOURCE_BUDGET
    s->timing.source_phase_checks=s->timing.source_phase_failures=0;
    memset(&s->timing.source_budget,0,sizeof(s->timing.source_budget));
#endif
#endif
    memset(s->tx_startup,0,sizeof(s->tx_startup));return AUDIO_OK;
}
#if defined(WS63_AUDIO_PCM_RETAINED_RESTART) || defined(WS63_AUDIO_PCM_SERVICE_TIMING)
static int retained_alias(const void *a,size_t n,const void *b,size_t m)
{ uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;return x<=y?y-x<n:x-y<m; }
#endif
#ifdef WS63_AUDIO_PCM_RETAINED_RESTART
audio_result ws63_service_channel_retained(ws63_service_channel *s,uint32_t generation,int stopped,
    ws63_retained_stream_observation *out)
{
    if(!out || !generation || (stopped!=0 && stopped!=1))return AUDIO_E_ARGUMENT;
    if(!context(s) || s->busy || s->rx.busy)return AUDIO_E_CONTEXT;
    if(retained_alias(out,sizeof(*out),s,sizeof(*s)) ||
       retained_alias(out,sizeof(*out),s->owner,sizeof(*s->owner)))return AUDIO_E_ARGUMENT;
    if(generation!=s->stream_generation)return AUDIO_E_STALE;
    if(s->fault || s->closing || !s->ready || !s->tx_open || !s->native.owned ||
       s->native.native_retired || s->native.stop_requested ||
       s->native.state!=WS63_CHANNEL_LINK_READY || s->native.generation!=s->generation ||
       !s->native.epoch || !s->native.crypto_epoch)return AUDIO_E_STATE;
    if(s->working || s->owner->queued || s->owner->inflight || s->owner->associated!=3)return AUDIO_E_BUSY;
    if(stopped && (s->receiving || s->transmitting || s->owner->streaming ||
        s->rx.initialized || s->rx_epoch_active || s->rx.stats.used))return AUDIO_E_BUSY;
    if(stopped && ws63_service_tx_quiet(&s->tx_sdus)!=AUDIO_OK)return AUDIO_E_BUSY;
    if(!stopped && (!s->receiving || !s->transmitting || s->owner->streaming!=3))return AUDIO_E_BUSY;
    audio_result r=ws63_native_iob_secure(s->native.handle,s->generation);if(r!=AUDIO_OK)return r;
    ws63_retained_stream_observation value={.before_us=uapi_tcxo_get_us(),
        .parent=s->generation,.generation=generation,.native_epoch=s->native.epoch,
        .crypto_epoch=s->native.crypto_epoch,.rx_epoch=s->rx_epoch,.acb=s->acb,.role=s->role,
        .associated=s->owner->associated,.streaming=s->owner->streaming,
        .receiving=s->receiving,.transmitting=s->transmitting,.stopped=(uint8_t)stopped};
    r=ws63_native_tx_checkpoint_get(s->native.handle,s->generation,&value.tx);if(r!=AUDIO_OK)return r;
    if(stopped && (!value.tx.paused || value.tx.free!=WS63_TX_CREDITS || value.tx.queued ||
       value.tx.inflight || value.tx.done || value.tx.submitted!=value.tx.collected))return AUDIO_E_BUSY;
    r=ws63_native_iob_secure(s->native.handle,s->generation);if(r!=AUDIO_OK)return r;
    value.after_us=uapi_tcxo_get_us();
    if(!value.before_us || value.after_us<value.before_us)return AUDIO_E_DATA;
    *out=value;return AUDIO_OK;
}
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
audio_result ws63_service_channel_stopped(ws63_service_channel *s,uint32_t generation,
    ws63_stopped_stream_observation *out)
{
    if(!out || !generation)return AUDIO_E_ARGUMENT;
    if(!context(s) || s->busy || s->rx.busy || s->timing.busy)return AUDIO_E_CONTEXT;
    if(retained_alias(out,sizeof(*out),s,sizeof(*s)) ||
       retained_alias(out,sizeof(*out),s->owner,sizeof(*s->owner)))return AUDIO_E_ARGUMENT;
    if(generation!=s->stream_generation || generation!=s->timing.source_generation)return AUDIO_E_STALE;
    if(!s->bound || !s->ready || !s->tx_open || s->fault || s->closing)return AUDIO_E_STATE;
    if(s->working || s->receiving || s->transmitting || s->owner->streaming ||
       s->owner->queued || s->owner->inflight || s->rx.initialized || s->rx_epoch_active || s->rx.stats.used)
        return AUDIO_E_BUSY;
    audio_result r=ws63_service_tx_quiet(&s->tx_sdus);if(r!=AUDIO_OK)return r;
    r=ws63_native_tx_quiescent(s->native.handle,s->generation);
    if(r!=AUDIO_OK)return r;
    ws63_native_tx_capacity capacity;
    r=ws63_native_tx_capacity_get(s->native.handle,s->generation,&capacity);
    if(r!=AUDIO_OK)return r;
    if(capacity.generation!=s->generation || !capacity.paused || capacity.free!=WS63_TX_CREDITS ||
       capacity.queued || capacity.inflight || capacity.done)return AUDIO_E_BUSY;
    uint64_t captured=uapi_tcxo_get_us();if(!captured)return AUDIO_E_DATA;
    memset(out,0,sizeof(*out));out->captured_us=captured;
    out->parent=s->generation;out->generation=generation;out->native_epoch=s->native.epoch;out->rx_epoch=s->rx_epoch;
    out->tx_attempts=s->timing.tx_attempts;out->tx_accepted=s->timing.tx_accepted;out->tx_rejected=s->timing.tx_rejected;
    _Static_assert(WS63_STOP_REJECT_STAGES==4 && WS63_STOP_REJECT_CODES==WS63_REJECT_CODES,"retired rejection schema changed");
    /* Same serialized Host owner, after TX quiet and before the next source
     * generation resets these existing counters. No native/RX reads or IRQ
     * exclusion are added, and an inconsistent observation never changes STOP. */
    memcpy(out->tx_rejections.stage,s->timing.reject_stage,sizeof(out->tx_rejections.stage));
    memcpy(out->tx_rejections.code,s->timing.reject_code,sizeof(out->tx_rejections.code));
    out->tx_rejections.assigned=s->timing.receipt_assigned;
    out->tx_rejections.entry_late=s->timing.receipt_entry_late;
    out->tx_rejections.clock_late=s->timing.receipt_clock_late;
    uint64_t stages=0,codes=0;
    for(unsigned i=0;i<WS63_STOP_REJECT_STAGES;i++)stages+=out->tx_rejections.stage[i];
    for(unsigned i=0;i<WS63_STOP_REJECT_CODES;i++)codes+=out->tx_rejections.code[i];
    out->tx_rejections.valid=(uint8_t)(stages==out->tx_rejected && codes==out->tx_rejected &&
        (uint64_t)out->tx_accepted+out->tx_rejected==out->tx_attempts &&
        out->tx_accepted<=out->tx_rejections.assigned && out->tx_rejections.assigned<=out->tx_attempts &&
        (uint64_t)out->tx_rejections.entry_late+out->tx_rejections.clock_late<=out->tx_rejections.code[WS63_REJECT_EXPIRED] &&
        (uint64_t)out->tx_rejections.entry_late+out->tx_rejections.clock_late<=out->tx_rejections.assigned);

#ifdef WS63_AUDIO_PCM_TX_CUTOFF_TRACE
    out->cutoff_result=ws63_native_tx_cutoff_get(s->native.handle,s->generation,&out->cutoff_total);
#endif
    out->rx_mapped_total=s->timing.rx_mapped;out->clock_errors_total=s->timing.clock_errors;
    out->source_valid=s->timing.origin_valid;
    if(out->source_valid) {
        out->source_observed_us=s->timing.origin.observed_us;out->source_after_us=s->timing.origin.choice.after_us;
        out->source_counter=s->timing.origin.choice.counter;
    }
    out->capacity=capacity;
    out->rx_accepted=s->rx_totals.accepted;out->rx_delivered=s->rx_totals.delivered;
    out->rx_expired=s->rx_totals.expired;out->rx_cancelled=s->rx_totals.cancelled;
    out->causes=s->rx_totals.causes;out->rx_epochs=s->rx_totals.epochs;
#if defined(WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE) && defined(WS63_AUDIO_PCM_BODY_RESTART)
    /* Normal STOP already completed. Observer failure is recorded, not used
     * to alter STOP, release a cache, or authorize the next START. */
    out->identity_result=ws63_parent_crypto_identity_progress_read(s->acb,s->generation,
        s->native.crypto_epoch,s->native.handle,&out->identity);
#endif
    return AUDIO_OK;
}
#endif
#ifndef WS63_AUDIO_PCM_BODY_TRANSPORT
static audio_result submit_native(ws63_service_channel *s,uint32_t generation,uint32_t ticket,
    const uint8_t *p,uint16_t n,uint64_t generated,uint64_t deadline,int known)
{
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    if(!known)return AUDIO_E_UNSUPPORTED;
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
    s->timing.zero_last.generation=0;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    audio_result result=ws63_service_update_submit(s,generation,ticket,p,n,generated,deadline);
#else
    audio_result result=ws63_service_timing_submit(&s->timing,s->acb,s->native.handle,s->generation,&s->native.wire,
        s->role?0u:1u,s->native.origin_group,generation,ticket,p,n,generated,deadline);
#endif
    if(s->timing.zero_last.generation==generation && s->timing.zero_last.ticket==ticket)
        audio_zero_tx_window(s->media_context,generation,ticket,s->timing.zero_last.counter,
            s->timing.zero_last.flags,s->timing.zero_last.stage,result);
    return result;
#else
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    return ws63_service_update_submit(s,generation,ticket,p,n,generated,deadline);
#else
    return ws63_service_timing_submit(&s->timing,s->acb,s->native.handle,s->generation,&s->native.wire,
        s->role?0u:1u,s->native.origin_group,generation,ticket,p,n,generated,deadline);
#endif
#endif
#else
    return known?ws63_native_tx_submit_origin(s->native.handle,s->generation,ticket,p,n,generation,generated,deadline):
        ws63_native_tx_submit(s->native.handle,s->generation,ticket,p,n,deadline);
#endif
}
#else
static __attribute__((noinline)) audio_result body_submit(ws63_service_channel *s,uint32_t generation,uint32_t ticket,
    const uint8_t *p,uint16_t n,uint64_t generated,uint64_t deadline)
{
    if(!body_profile(&s->native.wire,!s->role))return AUDIO_E_UNSUPPORTED;
    if(!s->tx_open || !s->tx_body_epoch || s->tx_body_epoch!=s->native.epoch)return AUDIO_E_STALE;
    const ws63_service_tx_sdu request={.geometry=s->tx_body,.data=p,.generated_us=generated,.deadline_us=deadline,
        .parent=s->generation,.generation=generation,.ticket=ticket,.part_ticket={ticket,0},.handle=s->native.handle,.length=n};
    audio_result r;
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    r=ws63_service_update_submit_periodic(s,&request);
#else
    r=ws63_service_timing_submit_periodic(&s->timing,s->acb,&s->native.wire,!s->role,
        s->native.origin_group,&s->tx_sdus,&request);
#endif
#else
    r=ws63_service_tx_submit_periodic_fifo(&s->tx_sdus,&request);
#endif
    /* DATA may include post-accept metadata corruption. Retain native owned
     * resources and enter the ordinary fault/retirement path, never reset. */
    return r==AUDIO_E_DATA?fail(s,r):r;
}
#endif
static audio_result submit(ws63_service_channel *s,uint32_t generation,uint32_t ticket,
    const uint8_t *p,uint16_t n,uint64_t generated,uint64_t deadline,int known)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(generation!=s->stream_generation)return AUDIO_E_STALE;
    if(!s->ready || !s->transmitting || s->fault || s->closing || s->working || s->owner->queued)return AUDIO_E_STATE;
    if(n!=tx_sdu(s))return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_PCM_BODY_TRANSPORT
    if(!known)return AUDIO_E_UNSUPPORTED;
    return body_submit(s,generation,ticket,p,n,generated,deadline);
#else
    /* Current proven adapter mode remains one opaque native input per SDU.
     * Reserve identity BEFORE native acceptance, then publish or abort only
     * after its zero-accept failure boundary. Pair callers use the same map. */
    const ws63_service_tx_plan plan={.parent=s->generation,.generation=generation,.ticket=ticket,
        .part={{ticket,n}},.count=1};
    ws63_service_tx_lease lease;
    audio_result result=ws63_service_tx_prepare(&s->tx_sdus,&plan,&lease);
    if(result!=AUDIO_OK)return result;
    result=submit_native(s,generation,ticket,p,n,generated,deadline,known);
    audio_result recorded=result==AUDIO_OK?ws63_service_tx_publish(&s->tx_sdus,&lease):
        ws63_service_tx_abort(&s->tx_sdus,&lease);
    return recorded==AUDIO_OK?result:fail(s,recorded);
#endif
}
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
static __attribute__((noinline)) audio_result receive_late_window(void *user,audio_stream_handle stream,
    uint16_t sequence,const audio_delivery_projection *projection,audio_periodic_late_grant *out)
{
    ws63_service_channel *s=user;
    if(!context(s) || !s->busy || !s->rx.busy)return AUDIO_E_CONTEXT;
    if(!projection || !out || !s->media_context)return AUDIO_E_ARGUMENT;
    if(stream.generation!=s->stream_generation || projection->schedule_epoch!=s->native.epoch)
        return AUDIO_E_STALE;
    if(s->fault || s->closing || !s->ready || !s->receiving || s->local_receive_closed || s->radio_lost ||
       s->native.state!=WS63_CHANNEL_LINK_READY || s->native.stop_requested || !s->owner->active ||
       s->owner->queued || s->owner->inflight)return AUDIO_E_BUSY;
    if(!ws63_native_llcp_parent_alive(s->acb,s->generation))return AUDIO_E_STATE;
    /* Normal outer channel/security/radio gates remain in force. This query
     * reserves nothing; the session bridge repeats security/STOP before copy. */
    audio_playout_window window;
    audio_result result=audio_backend_playout_window(s->media_context,stream,projection->schedule_epoch,sequence,
        WS63_AUDIO_PCM_LATE_RESPONSE_US,WS63_AUDIO_PCM_LATE_CLOCK_ERROR_US,&window);
    if(result!=AUDIO_OK)return result;
    if(window.version!=AUDIO_PLAYOUT_WINDOW_VERSION || window.generation!=stream.generation ||
       window.schedule_epoch!=projection->schedule_epoch || window.sequence!=sequence ||
       window.response_us!=WS63_AUDIO_PCM_LATE_RESPONSE_US ||
       window.clock_error_us!=WS63_AUDIO_PCM_LATE_CLOCK_ERROR_US)return AUDIO_E_DATA;
    *out=(audio_periodic_late_grant){.observed_us=window.observed_us,.play_us=window.play_us,
        .response_us=window.response_us,.clock_error_us=window.clock_error_us};return AUDIO_OK;
}
#endif
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
static void update_receive(void *user,audio_stream_handle h,const uint8_t *pcm,const audio_rx_info *info)
{
    ws63_service_channel *s=user;
    s->callbacks.receive(s->callbacks.user,h,pcm,info);
    ws63_service_update_delivered(s,h,pcm,info);
}
#endif
static audio_result receive_init(ws63_service_channel *s,uint32_t generation)
{
    const audio_callbacks *callbacks=&s->callbacks;
#ifdef WS63_AUDIO_PCM_BODY_TRANSPORT
    audio_iob_periodic_extent extent;audio_result framed=body_extent(s,0,&extent);
    if(framed!=AUDIO_OK)return framed;
    uint16_t receive_data=extent.data.max_fragment_data_bytes;
#else
    uint16_t receive_data=rx_pdu(s);
#endif
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    const audio_callbacks media_callbacks={.user=s,.receive=update_receive};
    callbacks=&media_callbacks;
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
    audio_result r=audio_periodic_init_late_budgeted(&s->rx,(audio_stream_handle){generation,2},rx_sdu(s),receive_data,
        callbacks,receive_clock,s,(uint32_t)s->owner->ap[1].qos.buffer_ms*1000u,receive_late_window,s);
#else
    audio_result r=audio_periodic_init_budgeted(&s->rx,(audio_stream_handle){generation,2},rx_sdu(s),receive_data,
        callbacks,receive_clock,s,(uint32_t)s->owner->ap[1].qos.buffer_ms*1000u);
#endif
#else
    audio_result r=audio_periodic_init_timed(&s->rx,(audio_stream_handle){generation,2},rx_sdu(s),receive_data,callbacks,receive_clock,s);
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    if(r==AUDIO_OK){
        s->r1_failures.cursor=0;s->r1_failures.epoch_seen=0;
        s->r1_failures.epoch=s->rx_epoch;
        memset(s->r1_failures.epoch_count,0,sizeof(s->r1_failures.epoch_count));
        if(s->r1_failures.epochs!=UINT32_MAX)++s->r1_failures.epochs;else s->r1_failures.saturated=1;
    }
#endif
    return r;
#else
    return audio_periodic_init(&s->rx,(audio_stream_handle){generation,2},rx_sdu(s),receive_data,callbacks);
#endif
}
audio_result ws63_service_channel_next_delivery(ws63_service_channel *s,uint32_t generation,uint64_t *out)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(!out)return AUDIO_E_ARGUMENT;
    if(generation!=s->stream_generation)return AUDIO_E_STALE;
    if(!s->ready || !s->receiving || s->local_receive_closed || s->radio_lost || s->closing || s->fault || !s->rx.timed)return AUDIO_E_BUSY;
    return audio_periodic_next_delivery(&s->rx,out);
}
audio_result ws63_service_channel_submit(ws63_service_channel *s,uint32_t gen,uint32_t ticket,
    const uint8_t *p,uint16_t n,uint64_t deadline)
{ return submit(s,gen,ticket,p,n,0,deadline,0); }
audio_result ws63_service_channel_submit_origin(ws63_service_channel *s,uint32_t gen,uint32_t ticket,
    const uint8_t *p,uint16_t n,uint64_t generated,uint64_t deadline)
{ return submit(s,gen,ticket,p,n,generated,deadline,1); }
static audio_result tx_completions(ws63_service_channel *s,uint16_t *collected)
{
    if(!s->tx_open)return AUDIO_OK;
    for(unsigned i=0;i<WS63_TX_CREDITS;i++) {
        ws63_native_tx_result result;audio_result r=ws63_native_tx_take(s->native.handle,s->generation,&result);
        if(r==AUDIO_E_BUSY)break;
        if(r!=AUDIO_OK)return fail(s,r);
        if(collected)++*collected;
        if(result.generated_valid>1)return fail(s,AUDIO_E_DATA);
        if(result.generation!=s->generation ||
           (result.generated_valid && result.source_generation!=s->stream_generation))
            return fail(s,AUDIO_E_STALE);
        ws63_service_tx_completion done;
        r=ws63_service_tx_collected(&s->tx_sdus,&result,&done);if(r!=AUDIO_OK)return fail(s,r);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        /* Account only after successful ownership checks and native take.
         * Do not read the clock or retain any slot/payload references. */
        ws63_queue_slack *p=s->queue_slack;
        if(p->stream && p->stream!=result.source_generation)++p;
        if(!result.source_generation || (p->stream && p->stream!=result.source_generation) ||
           p->valid==UINT32_MAX || p->invalid==UINT32_MAX) {
            if(s->queue_slack_overflow!=UINT32_MAX)++s->queue_slack_overflow;
        } else {
            p->stream=result.source_generation;
            if(!result.targeted || !result.collection_valid || !result.accepted_valid ||
               !result.accepted_us || result.submitted_us>result.accepted_us ||
               result.accepted_us<=result.collect_after_us || result.accepted_us>result.collect_through_us ||
               result.collect_through_us-result.accepted_us>UINT32_MAX)++p->invalid;
            else {
                uint32_t slack=(uint32_t)(result.collect_through_us-result.accepted_us);
                if(!p->valid || slack<p->min_us)p->min_us=slack;
                if(slack>p->max_us)p->max_us=slack;
                ++p->valid;++p->bins[slack<250?0:slack<500?1:slack<1000?2:slack<2000?3:4];
            }
        }
#endif
#ifdef WS63_AUDIO_PCM_GPIO_TRACE
        ws63_pcm_gpio_native(s->stream_generation,&result);
#endif
        if(s->tx_started_generation && s->tx_startup_count<4)
            s->tx_startup[s->tx_startup_count++]=result;
#ifdef WS63_AUDIO_VENDOR_TX_RETIRE
        if(s->tx_started_generation)ws63_tx_retire_record(&s->tx_retire,&result,s->generation,
                                                        s->tx_started_generation,s->native.handle);
#endif
        if(done.ready && s->media_enabled)s->callbacks.sent(s->callbacks.user,
            (audio_stream_handle){done.generation,1},done.ticket,done.result);
    }
    return AUDIO_OK;
}
static __attribute__((noinline)) audio_result rx_drain_finish(ws63_service_channel *s)
{
    if(s->rx.busy)return AUDIO_E_BUSY;
    if(s->rx.initialized || s->rx.stats.used || s->rx_epoch_active)return AUDIO_E_STATE;
    audio_result r=ws63_native_iob_rx_drain_quiescent(&s->rx_drain);
    if(r==AUDIO_OK)r=ws63_native_iob_rx_drain_end(&s->rx_drain,0);
    if(r==AUDIO_OK) { s->rx_drain_held=0;++s->rx_drains_ended; }
    return r;
}
static __attribute__((noinline)) audio_result tx_drain_finish(ws63_service_channel *s)
{
    audio_result r=tx_completions(s,NULL);if(r!=AUDIO_OK)return r;
    r=ws63_native_tx_drain_quiescent(&s->tx_drain);if(r!=AUDIO_OK)return r;
    r=ws63_service_tx_quiet(&s->tx_sdus);if(r!=AUDIO_OK)return r;
    r=ws63_native_tx_drain_end(&s->tx_drain,0);
    if(r==AUDIO_OK)s->tx_drain_held=0;
    return r;
}
audio_result ws63_service_channel_collect_tx(ws63_service_channel *s,uint32_t generation,uint16_t *collected)
{
    if(!collected)return AUDIO_E_ARGUMENT;
    *collected=0;
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(generation!=s->stream_generation)return AUDIO_E_STALE;
    if(!s->media_enabled || !s->tx_open || !s->callbacks.sent)return AUDIO_E_STATE;
    s->busy=1;audio_result result=tx_completions(s,collected);s->busy=0;return result;
}
static audio_result proposal(const ws63_service_channel *s,const ws63_iob_parent *p,audio_iob_wire *w)
{
    const uint32_t busy=p->duration_88_ticks>p->duration_92_ticks?p->duration_88_ticks:p->duration_92_ticks;
    if(busy>UINT16_MAX)return AUDIO_E_DATA;
    uint32_t id=s->logical_id;
#ifdef WS63_AUDIO_PCM_SECURE
    audio_result r=ws63_parent_crypto_reserve_iob(s->acb,s->generation,s->work.epoch,0,&id);
    if(r!=AUDIO_OK)return r;
#endif
    return audio_ws63_pcm_initial_proposal(s->work.ap,id,&p->reference,(uint16_t)busy,
        WS63_AUDIO_IOB_OPEN_LEAD_EVENTS,w);
}
static void open_timing_begin(ws63_service_channel *s,const audio_as_channel_request *r)
{
    if(s->open_timing.epoch!=r->epoch) {
        memset(&s->open_timing,0,sizeof(s->open_timing));
        s->open_timing.epoch=r->epoch;s->open_timing.queued=r->queued_us;s->open_timing.seen=1u;
    }
}
static audio_result open_ack_identity(ws63_service_channel *s,uint16_t opcode)
{
    ws63_llcp_delivery d;
    audio_result r=ws63_native_llcp_delivery(s->acb,s->generation,&d);
    if(r!=AUDIO_OK)return r;
    const ws63_llcp_tx_token *a=&s->open_control,*b=&d.token;
    return s->open_control_held && d.owned && d.association==WS63_LLCP_ASSOC_NATIVE_ACK &&
        d.opcode==opcode && a->generation==b->generation && a->scope==b->scope &&
        a->procedure==b->procedure && a->serial==b->serial?AUDIO_OK:AUDIO_E_STALE;
}
static audio_result open_control_release(ws63_service_channel *s)
{
    if(!s->open_control_held)return AUDIO_OK;
    audio_result r=ws63_native_llcp_release_owned(s->acb,&s->open_control);
    if(r!=AUDIO_OK && !ws63_native_llcp_parent_alive(s->acb,s->generation) &&
       ws63_native_llcp_quiescent(s->acb,s->generation)==AUDIO_OK)r=AUDIO_OK;
    if(r==AUDIO_OK)s->open_control_held=0;
    return r;
}
audio_result ws63_service_channel_event(ws63_service_channel *s,uint32_t gen,ws63_llcp_event event,
    uint16_t opcode,const audio_iob_wire *w,audio_result result)
{
    if(!context(s))return AUDIO_E_CONTEXT;
    if(gen!=s->generation)return AUDIO_E_STALE;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(event==WS63_LLCP_RX && opcode==AUDIO_IOB_PARAMETERS_REQ &&
       (s->update.install.core.active || s->update.install.core.finished)) {
        audio_result r=ws63_service_update_event(s,gen,event,opcode,w,result);
        return r==AUDIO_OK || r==AUDIO_E_BUSY?r:fail(s,r);
    }
    if(opcode==AUDIO_IOB_UPDATE_REQ || opcode==AUDIO_IOB_UPDATE_IND ||
       (event==WS63_LLCP_FAULT && s->update.install.core.active)) {
        audio_result r=ws63_service_update_event(s,gen,event,opcode,w,result);
        return r==AUDIO_E_STALE?AUDIO_OK:(r==AUDIO_OK || r==AUDIO_E_BUSY)?r:fail(s,r);
    }
#endif
#ifdef WS63_AUDIO_IOB_PARAMETERS
    if(opcode==AUDIO_IOB_PARAMETERS_REQ || opcode==AUDIO_IOB_PARAMETERS_RSP ||
       (event==WS63_LLCP_TX_ACK && opcode==3 && s->parameters.active && s->parameters.tx_opcode==3)) {
        if(s->busy)return AUDIO_E_CONTEXT;
        if(result!=AUDIO_OK && !(event==WS63_LLCP_PEER_UNKNOWN && result==AUDIO_E_UNSUPPORTED))return fail(s,result);
        audio_iob_label_event e=event==WS63_LLCP_TX_ACK?AUDIO_LABEL_TX_ACK:
            (event==WS63_LLCP_PEER_REJECT || event==WS63_LLCP_PEER_UNKNOWN)?AUDIO_LABEL_REJECT:AUDIO_LABEL_RX;
        uint64_t now=uapi_tcxo_get_us(),deadline=s->parameters.deadline_us;
        int opening=s->working && s->work.opcode==AUDIO_AS_OPEN;
        int starting=!s->parameters.active && e==AUDIO_LABEL_RX && opcode==AUDIO_IOB_PARAMETERS_REQ;
        if(starting) {
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
            if(s->update.install.core.active || s->update.install.core.finished)return AUDIO_E_BUSY;
#endif
            /* Fence before accepting, including a STOP/RELEASE not yet taken.
             * Existing ACK/quiet retirement still routes while closing. */
            if(s->closing || s->fault || (!opening && (!s->ready || s->working ||
               s->owner->queued || s->owner->inflight || s->parent_update_pending)))return AUDIO_E_BUSY;
            if(!now || now>UINT64_MAX-2000000u)return fail(s,AUDIO_E_DATA);
            deadline=opening?s->deadline_us:now+2000000u;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
            /* A label received while the preceding update was retiring was
             * copied with original callback provenance; never renew its clock. */
            if(s->update.deferred.valid && s->update.deferred.opcode==opcode) {
                if(s->update.deferred.generation!=gen || s->update.deferred.epoch!=s->native.epoch ||
                   now>=s->update.deferred.deadline_us)return fail(s,AUDIO_E_TIMEOUT);
                deadline=s->update.deferred.deadline_us;
            }
#endif
        }
        audio_result r=audio_iob_labels_event(&s->parameters,gen,e,opcode,w,now,deadline);
        if(r==AUDIO_OK && starting && s->parameters.active)
            s->parameter_origin=opening?PARAMETER_OPEN:PARAMETER_PEER;
        if(r==AUDIO_OK && event==WS63_LLCP_RX)parameter_packet(s,"rx",opcode,w);
        return r==AUDIO_E_STALE?AUDIO_OK:(r==AUDIO_OK || r==AUDIO_E_BUSY)?r:fail(s,r);
    }
#endif
    if(result!=AUDIO_OK)return fail(s,result);
    if(event==WS63_LLCP_TX_ACK && s->reject_pending && s->reject_sent && !s->reject_acked && opcode==3) {
        audio_result r=open_ack_identity(s,opcode);if(r!=AUDIO_OK)return fail(s,r);
        s->reject_acked=1;return AUDIO_OK;
    }
    if(event==WS63_LLCP_TX_ACK && !s->role && s->sent && !s->acked && opcode==AUDIO_IOB_ESTABLISH) {
        audio_result r=open_ack_identity(s,opcode);if(r!=AUDIO_OK)return fail(s,r);
        s->acked=1;
        if(s->open_timing.epoch==s->work.epoch && !(s->open_timing.seen&4u)) {
            s->open_timing.accepted=uapi_tcxo_get_us();s->open_timing.seen|=4u;
        }
        return AUDIO_OK;
    }
    if(event==WS63_LLCP_RX && s->role && w && opcode==AUDIO_IOB_ESTABLISH && !s->received &&
       ((s->working && s->work.opcode==AUDIO_AS_OPEN) || (s->owner->queued && s->owner->request.opcode==AUDIO_AS_OPEN))) {
#ifdef WS63_AUDIO_VENDOR_INSTALL
        if(s->vendor_open_epoch)return fail(s,AUDIO_E_DATA);
#endif
        s->wire=*w;s->received=1;
        open_timing_begin(s,s->working?&s->work:&s->owner->request);
        if(!(s->open_timing.seen&4u)) {
            s->open_timing.accepted=uapi_tcxo_get_us();s->open_timing.instant=w->instant;
            s->open_timing.seen|=4u;
        }
        return AUDIO_OK;
    }
    return fail(s,AUDIO_E_DATA);
}
static audio_result retire(ws63_service_channel *s)
{
#ifdef WS63_AUDIO_IOB_PARAMETERS
    if(s->parameters.active) {
        (void)audio_iob_labels_cancel(&s->parameters,s->fault?s->fault:AUDIO_E_CANCELLED);
    }
    if(s->parameters.active || s->parameters.finished)(void)parameter_progress(s,0);
#endif
    /* Unsupported establishment gets a real standard rejection before parent
     * teardown. Its native packet remains owned until actual ACK or destruction;
     * submission is never treated as completion. Deadline is the original work
     * deadline, so NO_CREDIT cannot extend cancellation indefinitely. */
    if(s->reject_pending && !s->needs_parent_close &&
       ws63_native_llcp_parent_alive(s->acb,s->generation)) {
        if(!s->reject_sent) {
            audio_result r=ws63_native_llcp_reject_owned(s->acb,s->generation,s->work.epoch,1,
                AUDIO_IOB_ESTABLISH,14,s->deadline_us,&s->open_control);
            if(r==AUDIO_E_BUSY || r==AUDIO_E_NO_CREDIT)return AUDIO_E_BUSY;
            if(r!=AUDIO_OK)return fail(s,r);
            s->reject_sent=1;s->open_control_held=1;
        }
        if(!s->reject_acked)return AUDIO_E_BUSY;
        /* G may already have constructed after its indication was link-ACKed.
         * Parent destruction is still required to prove peer retirement. */
        s->needs_parent_close=1;
    }
    audio_result control=open_control_release(s);
    if(control!=AUDIO_OK)return control==AUDIO_E_BUSY?control:fail(s,control);
    if(s->native.state!=WS63_CHANNEL_EMPTY) {
        if(s->native.state!=WS63_CHANNEL_CLOSED && !s->native.stop_requested && s->closing)
            (void)ws63_native_channel_close(&s->native,s->native.epoch,0x16,s->fault==AUDIO_OK);
        audio_result r=ws63_native_channel_poll(&s->native);
        if(r!=AUDIO_OK && r!=AUDIO_E_BUSY && !s->fault)(void)fail(s,r);
        if(s->native.needs_parent_close)s->needs_parent_close=1;
    }
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    /* Native END/destruction above progresses even while the update retains
     * its scheduler/TX/RX leases. Release them before ordinary path teardown. */
    audio_result updated=ws63_service_update_poll(s,1);
    if(updated!=AUDIO_OK && updated!=AUDIO_E_BUSY && !s->fault)(void)fail(s,updated);
    if(!ws63_service_update_quiet(s))return AUDIO_E_BUSY;
#endif
    if(s->rx_drain_held) {
        if(s->rx.initialized) {
            audio_result r=rx_stop(s);if(r!=AUDIO_OK)return r==AUDIO_E_BUSY?r:fail(s,r);
        }
        audio_result r=rx_drain_finish(s);
        if(r!=AUDIO_OK)return r==AUDIO_E_BUSY?r:fail(s,r);
    }
    if(s->native.native_retired && s->tx_open) {
        audio_result completed=tx_completions(s,NULL);if(completed!=AUDIO_OK)return completed;
        if(s->tx_drain_held) {
            audio_result drained=tx_drain_finish(s);
            if(drained!=AUDIO_OK)return drained==AUDIO_E_BUSY?drained:fail(s,drained);
        }
        ws63_native_tx_stats_get(&s->tx_final);
        if(ws63_service_tx_quiet(&s->tx_sdus)!=AUDIO_OK)return AUDIO_E_BUSY;
        audio_result r=ws63_native_tx_close(s->native.handle,s->generation);
        if(r==AUDIO_E_BUSY)return AUDIO_E_BUSY;
        if(r!=AUDIO_OK)return fail(s,r);
        s->tx_open=0;s->tx_final_valid=1;
#ifdef WS63_AUDIO_PCM_BODY_TRANSPORT
        s->tx_body_epoch=0;
#endif
    }
    if(s->native.native_retired && s->rx.initialized) {
        audio_result r=rx_stop(s);if(r!=AUDIO_OK)return fail(s,r);
    }
    if(s->native.state!=WS63_CHANNEL_EMPTY)(void)ws63_native_channel_poll(&s->native);
    if(s->native.owned || s->tx_open || s->rx.initialized || s->rx_drain_held)return AUDIO_E_BUSY;
#ifdef WS63_AUDIO_IOB_PARAMETERS
    if(s->parameters.active)return AUDIO_E_BUSY;
#endif
    if(s->needs_parent_close && ws63_native_llcp_parent_alive(s->acb,s->generation))return AUDIO_E_BUSY;
    if(s->working) {
        audio_result r=audio_as_owner_channel_finish(s->owner,s->generation,s->work.epoch,s->fault);
        if(r!=s->fault)return fail(s,r);
        s->working=0;
    }
    if(s->owner->associated) {
        audio_result r=audio_as_owner_channel_lost(s->owner,s->generation,s->owner->associated,
            s->fault);
        if(r!=AUDIO_OK)return fail(s,r);
    }
    s->ready=0;s->closing=0;s->sent=s->received=s->acked=0;return s->fault;
}
/* Keep branch-local transactional objects off unrelated/recursive paths.
 * These functions share the existing Host owner and busy guard; no new global
 * workspace or buffer lifetime. noinline makes this stack boundary explicit. */
static __attribute__((noinline)) audio_result send_proposal(ws63_service_channel *s,const ws63_iob_parent *p,uint64_t now)
{
    audio_result r;

    r=proposal(s,p,&s->wire);open_progress(s,WS63_OPEN_PROPOSAL,r);
    if(r==AUDIO_E_BUSY)return r;
    if(r!=AUDIO_OK)return fail(s,r);
    ws63_native_iob_start_plan plan;
#ifdef WS63_AUDIO_PCM_SECURE
    r=ws63_native_iob_translate_owned(&s->wire,p,now,s->work.epoch,&plan);
#else
    r=ws63_native_iob_translate(&s->wire,p,now,&plan);
#endif
    open_progress(s,WS63_OPEN_TRANSLATE,r);
    if(r==AUDIO_E_BUSY)return r;
    if(r!=AUDIO_OK)return fail(s,r);
    r=ws63_native_llcp_send_owned(s->acb,s->generation,s->work.epoch,1,
        AUDIO_IOB_ESTABLISH,&s->wire,s->deadline_us,&s->open_control);
    open_progress(s,WS63_OPEN_SEND,r);
    if(r==AUDIO_E_BUSY || r==AUDIO_E_NO_CREDIT)return AUDIO_E_BUSY;
    if(r!=AUDIO_OK)return fail(s,r);
    s->sent=1;s->open_control_held=1;
    if(s->open_timing.epoch==s->work.epoch && !(s->open_timing.seen&2u)) {
        s->open_timing.proposed=uapi_tcxo_get_us();s->open_timing.reference_tick=p->reference.remote_tick;
        s->open_timing.instant=s->wire.instant;s->open_timing.seen|=2u;
    }
    return AUDIO_OK;
}
static __attribute__((noinline)) audio_result work_media(ws63_service_channel *s)
{
    audio_result r=ws63_native_channel_poll(&s->native);
    if(r!=AUDIO_OK && r!=AUDIO_E_BUSY)return fail(s,r);
    if(s->native.native_retired || s->native.state!=WS63_CHANNEL_LINK_READY)return fail(s,AUDIO_E_STATE);
    if(s->work.opcode==AUDIO_AS_START) {
        r=ws63_native_iob_rx_epoch(s->native.handle,s->generation,s->rx_epoch+1u);
        if(r!=AUDIO_OK)return fail(s,r);
        ++s->rx_epoch;
        if(s->rx.initialized && rx_stop(s)!=AUDIO_OK)return fail(s,AUDIO_E_BUSY);
        r=receive_init(s,s->stream_generation);
        if(r!=AUDIO_OK)return fail(s,r);
        ws63_iob_sync_status status;
        r=ws63_native_iob_sync_status(s->native.handle,s->generation,&status);
        if(r!=AUDIO_OK)return fail(s,r);
        s->radio_losses=status.losses;s->radio_recovered=status.recovered;s->radio_lost=0;
        r=ws63_native_iob_rx_resume(s->native.handle,s->generation);
        if(r!=AUDIO_OK)return fail(s,r);
        s->rx_epoch_active=1;s->receiving=1;
    } else {
        uint64_t entered=uapi_tcxo_get_us();
        /* TX can remain BUSY after RX is already quiet. Keep this completion
         * tied to the accepted service transaction; a later poll must not
         * reacquire the RX lease for the same STOP. A newer work epoch still
         * needs its own gate/borrower/periodic proof. */
        if((s->work.mask&2u) && s->rx_stop_completed_epoch!=s->work.epoch) {
            s->receiving=0;
            if(s->rx.initialized && rx_stop(s)!=AUDIO_OK)return fail(s,AUDIO_E_BUSY);
            if(!s->rx_drain_held) {
                if(s->rx_drains_started==UINT32_MAX)return fail(s,AUDIO_E_RESOURCE);
                r=ws63_native_iob_rx_pause(s->native.handle,s->generation);
                if(r==AUDIO_OK)r=ws63_native_iob_rx_drain_begin(s->native.handle,s->generation,
                    WS63_RX_DRAIN_STOP,&s->rx_drain);
                if(r==AUDIO_E_BUSY)return r;
                if(r!=AUDIO_OK)return fail(s,r);
                s->rx_drain_held=1;s->rx_drain_epoch=s->native.epoch;++s->rx_drains_started;
            }
            r=rx_drain_finish(s);
            if(r==AUDIO_E_BUSY)return r;
            if(r!=AUDIO_OK)return fail(s,r);
            s->rx_stop_completed_epoch=s->work.epoch;
        }
        if(s->work.mask&1u) {
            s->transmitting=0;
            if(!s->tx_drain_held) {
                r=ws63_native_tx_pause(s->native.handle,s->generation);
                if(r==AUDIO_OK)r=ws63_native_tx_drain_begin(s->native.handle,s->generation,WS63_TX_DRAIN_STOP,&s->tx_drain);
                if(r==AUDIO_E_BUSY)return r;
                if(r!=AUDIO_OK)return fail(s,r);
                s->tx_drain_held=1;
            }
            WS63_HOST_STAGE(WS63_STAGE_TX_COMPLETION);
            r=tx_drain_finish(s);
            if(r==AUDIO_E_BUSY)return r;
            if(r!=AUDIO_OK)return fail(s,r);
        }
        /* Completion callbacks can consume wall time. Use a fresh clock before
         * reporting STOP success, never the poll's pre-callback timestamp. */
        uint64_t ended=uapi_tcxo_get_us();
        if(!entered || !ended || ended<entered)return fail(s,AUDIO_E_DATA);
        if(ended>=s->deadline_us)return fail(s,AUDIO_E_TIMEOUT);
    }
    r=audio_as_owner_channel_finish(s->owner,s->generation,s->work.epoch,AUDIO_OK);
    if(r!=AUDIO_OK)return fail(s,r);
    if(s->work.opcode==AUDIO_AS_START)s->rx_started_generation=s->stream_generation;
    s->working=0;return AUDIO_OK;
    }
static __attribute__((noinline)) void review_business(ws63_service_channel *s,const ws63_iob_parent *parent)
{
    ws63_radio_planner *planner=&s->radio_planner;
    if(planner->last_epoch==s->work.epoch)return;
    audio_result r=AUDIO_OK;
    {
    ws63_native_tx_capacity before,after;ws63_native_stats rx_before,rx_after;
    r=ws63_native_tx_capacity_get(s->native.handle,s->generation,&before);
    if(r!=AUDIO_OK)goto unavailable;
    ws63_native_iob_stats(&rx_before);
    if(rx_before.used>AUDIO_RX_SLOTS || s->rx.stats.used>AUDIO_RX_SLOTS) {r=AUDIO_E_DATA;goto unavailable;}
    ws63_radio_review_input *in=&s->radio_input;memset(in,0,sizeof(*in));
    uint64_t now=uapi_tcxo_get_us();
    if(!now || now>UINT64_MAX-100000u || parent->reference.interval_ticks>UINT16_MAX) {r=AUDIO_E_DATA;goto unavailable;}
    in->accepted=s->native.wire;
    in->snapshot=(audio_radio_snapshot){s->generation,s->work.epoch,s->work.epoch,now,now+100000u};
    if(in->snapshot.valid_until_us>s->deadline_us)in->snapshot.valid_until_us=s->deadline_us;
    in->reference_sequence=parent->reference.sequence;in->tx_maximum_sdu=before.maximum_sdu;
    /* Pool ceilings are real; no bound on safe native retirement, DONE->take
     * or public completion has yet been proved. In particular the2s STOP
     * guard is NOT a promise that a live reference will retire in2s. */
    in->tx_lease.native_capacity=(uint16_t)(before.free+before.queued+before.inflight+before.done);
    in->tx_lease.native_unavailable=(uint16_t)(before.queued+before.inflight+before.done);
    in->tx_lease.public_capacity=AUDIO_TX_SLOTS;
    in->tx_lease.known=0;
    /* The formal core has its own generation and credit ceiling. No formal
     * owner or no consistent snapshot leaves the submit gate unknown. */
    if(s->media_enabled && s->media_context)
        (void)audio_backend_submit_credit(s->media_context,s->stream_generation,&in->tx_lease.submit);
    /* Three copies have three owners/release points. Public occupancy is not
     * exposed by this channel, and neither arrival nor processing/retirement
     * bounds are established. Keep SNAPSHOT and every timing bit unknown;
     * partial local counts below never authorize a complete RX lease proof. */
    in->rx_lease=(audio_iob_rx_lease_policy){.native_capacity=AUDIO_RX_SLOTS,
        .native_unavailable=rx_before.used,.periodic_capacity=AUDIO_RX_SLOTS,
        .periodic_unavailable=s->rx.stats.used,.public_capacity=AUDIO_RX_SLOTS};
    in->first_direction=s->role?1u:0u;
    unsigned tx=s->role?1u:0u,receive=1u-tx;
    in->available_pdus[tx]=in->available_sdus[tx]=before.free;
    in->available_pdus[receive]=(uint8_t)(AUDIO_RX_SLOTS-rx_before.used);
    in->available_sdus[receive]=(uint8_t)(AUDIO_RX_SLOTS-s->rx.stats.used);
    uint32_t busy=parent->duration_88_ticks>parent->duration_92_ticks?parent->duration_88_ticks:parent->duration_92_ticks;
    if(busy>UINT16_MAX) {r=AUDIO_E_DATA;goto unavailable;}
    in->limits=(audio_iob_limits){.airtime=audio_ws63_radio_airtime,.max_sdu=AUDIO_MAX_SDU,
        .max_pdu=AUDIO_MAX_SDU+7u,.buffer_bytes=before.buffer_bytes,.mic_bytes=AUDIO_WS63_MIC_BYTES,
        .buffer_layout=AUDIO_IOB_BUFFER_SINGLE_SDU,
        .frame_mask=AUDIO_WS63_RADIO_FRAME_MASK,.bandwidth_mask=AUDIO_WS63_RADIO_BW_MASK,
        .pilot_mask=AUDIO_WS63_RADIO_PILOT_MASK,.crc_mask=1,.parent_reserved_us=busy*125u,
        .guard_us=AUDIO_WS63_GUARD_BEFORE_US+AUDIO_WS63_GUARD_AFTER_US};
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    in->limits.buffer_layout=AUDIO_IOB_BUFFER_COMPLETE_PDU;
    in->tx_body_input=1; /* same BODY input passed to ws63_native_tx_open */
    in->frame_layout[0]=in->frame_layout[1]=(audio_iob_periodic_layout){1,1,1,AUDIO_WS63_MIC_BYTES};
#endif
    /* Reuse the actual accepted preflight phase, not unsigned modulo of an
     * already-past instant (the30bit wrap is not a multiple of parent period). */
    in->parent=(audio_iob_parent_window){.group_ticks=(uint16_t)in->accepted.group_interval,
        .parent_ticks=(uint16_t)parent->reference.interval_ticks,.parent_busy_ticks=(uint16_t)busy,
        .advance_ticks=(uint16_t)(s->role?AUDIO_WS63_T_ADVANCE_TICKS:0u),.phase_us=s->native.plan.phase_us,
        .before_us=AUDIO_WS63_GUARD_BEFORE_US,.after_us=AUDIO_WS63_GUARD_AFTER_US};
#ifdef WS63_AUDIO_PCM_SECURE
    in->security_ready=(uint8_t)(ws63_native_iob_secure(s->native.handle,s->generation)==AUDIO_OK);
#endif
    audio_business_contract *business=&s->radio_business;memset(business,0,sizeof(*business));
    business->schema_version=1;business->revision=s->work.epoch;business->quality_locked=1;
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
    business->schema_version=AUDIO_BUSINESS_RECEIVE_VERSION;
#endif
    business->security_required=AUDIO_WS63_MIC_BYTES?1u:0u;
    for(unsigned d=0;d<2;d++) {
        const audio_as_configuration *a=&s->work.ap[d];
        /* Explicit baseline observer contract, not a new QoS inference or the
         * final stereo5ms/30ms target. No advertised capability is expanded. */
        business->direction[d]=(audio_business_direction){.enabled=1,.sample_rate_hz=a->format.sample_rate_hz,
            .valid_bits=a->format.bits,.channels=a->format.channels,.signed_samples=1,.little_endian=1,
            .period_count=1,.period_us={a->format.interval_us},.preferred_period_us=a->format.interval_us,
            .deadline_us=100000,.playout_target_us=(uint32_t)a->qos.buffer_ms*1000u,.burst_sdu_limit=1};
        in->source[d]=(audio_iob_business_source){.ready_phase_us=250,.submit_us=3000,.host_us=3000,
            .producer_cutoff_us=-1000}; /* declared/ideal-clock MODEL, no proof bits */
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
        business->direction[d].playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;
        /* Actual receive mode starts its cache at owned completion. Keep the
         * unestablished complete/dispatch/consume/clock response intervals
         * UNKNOWN. A finite sample maximum is not a certified upper bound;
         * the new service model returns BUSY instead of treating zeros as
         * measured/ideal inputs. This shadow path never installs or grants AUTO. */
        in->source[d].timing_specified=0;
#endif
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
        /* SAME explicitly declared inputs as initial A/R derivation. These
         * known model values do not set execution/clock/resource proof bits. */
        in->source[d]=(audio_iob_business_source){
            .ready_phase_us=AUDIO_WS63_PERIODIC_READY_PHASE_US,
            .jitter_us=AUDIO_WS63_PERIODIC_READY_JITTER_US,.submit_us=AUDIO_WS63_PERIODIC_HANDOFF_US,
            .host_us=AUDIO_WS63_PERIODIC_HOST_US,.clock_error_us=AUDIO_WS63_PERIODIC_CLOCK_US,
            .producer_cutoff_us=-AUDIO_WS63_PERIODIC_SETUP_US,.delivery_response_us=AUDIO_WS63_PERIODIC_RESPONSE_US,
            .complete_before_delivery=AUDIO_WS63_STRICT_PERIODIC,
            .consume_response_us=AUDIO_WS63_PERIODIC_CONSUME_US,.timing_specified=AUDIO_SERVICE_RX_ALL};
#endif
    }
    r=ws63_radio_planner_review(planner,in,business);
    if(!planner->busy)goto unavailable;
    audio_radio_reference reference;
    int fresh=ws63_native_llcp_parent_validate(parent,&reference)==AUDIO_OK;
    fresh &= ws63_native_tx_capacity_get(s->native.handle,s->generation,&after)==AUDIO_OK;
    if(fresh)fresh=before.generation==after.generation && before.maximum_sdu==after.maximum_sdu &&
        before.buffer_bytes==after.buffer_bytes && before.free==after.free && before.queued==after.queued &&
        before.inflight==after.inflight && before.done==after.done;
    const audio_submit_credit *submit=&in->tx_lease.submit;
    if(submit->generation) {
        audio_submit_credit checked;
        fresh &= s->media_enabled && s->media_context && s->stream_generation==submit->generation &&
            audio_backend_submit_credit(s->media_context,s->stream_generation,&checked)==AUDIO_OK &&
            checked.capacity==submit->capacity && checked.owned==submit->owned;
    }
    ws63_native_iob_stats(&rx_after);fresh &= rx_before.used==rx_after.used && rx_before.queued==rx_after.queued;
    (void)ws63_radio_planner_finish(planner,s->generation,s->work.epoch,uapi_tcxo_get_us(),fresh);
    return; /* Shadow results NEVER choose/install or complete the service operation. */
    }
unavailable:
    if(planner->unavailable!=UINT32_MAX)++planner->unavailable;
    planner->input_error=r;
}
static __attribute__((noinline)) audio_result work_open(ws63_service_channel *s)
{
    ws63_iob_parent p;audio_result r=ws63_native_llcp_parent(s->acb,s->generation,&p);
    open_progress(s,WS63_OPEN_PARENT,r);
    if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE)return AUDIO_E_BUSY;
    if(r!=AUDIO_OK || p.reference.role!=s->role)return fail(s,r!=AUDIO_OK?r:AUDIO_E_STALE);
    /* The capture may refresh observed_us beyond work()'s entry timestamp.
     * Validate against a later clock and keep the service request's ORIGINAL
     * deadline, including T's received proposal before native construction. */
    uint64_t now=uapi_tcxo_get_us();
    if(now>=s->deadline_us)return fail(s,AUDIO_E_TIMEOUT);
#ifdef WS63_AUDIO_VENDOR_FT2
    /* Stock T only. A standard indication arriving before B0/B2 must not
     * substitute the local FT2 template for the guarded stock transaction. */
    if(!s->role || s->received)return fail(s,AUDIO_E_UNSUPPORTED);
#endif
    if(!s->role && !s->sent) {
        r=send_proposal(s,&p,now);if(r!=AUDIO_OK)return r;
    }
    int vendor=0;
#ifdef WS63_AUDIO_VENDOR_INSTALL
    if(s->role && !s->received) {
        /* The SSAP method owns the lifetime. Do not synthesize a received
         * 0x22, a control ACK, or a new deadline for a delayed stock pair. */
        if(!s->vendor_open_epoch) {
            r=ws63_vendor_open_plan(s->acb,s->generation,s->work.epoch,s->work.queued_us,s->work.ap,&s->wire);
            open_progress(s,WS63_OPEN_PEER,r);
            if(r==AUDIO_E_BUSY)return r;
            if(r!=AUDIO_OK)return fail(s,r);
            s->vendor_open_epoch=s->work.epoch;
            s->open_timing.accepted=uapi_tcxo_get_us();s->open_timing.instant=s->wire.instant;
            s->open_timing.seen|=4u;
        }
        if(s->vendor_open_epoch!=s->work.epoch)return fail(s,AUDIO_E_STALE);
        vendor=1;
    }
#endif
    if(s->role?(!s->received && !vendor):!s->acked){open_progress(s,WS63_OPEN_PEER,AUDIO_E_BUSY);return AUDIO_E_BUSY;}
    r=open_control_release(s);
    open_progress(s,WS63_OPEN_RELEASE_CONTROL,r);
    if(r==AUDIO_E_BUSY)return r;
    if(r!=AUDIO_OK)return fail(s,r);
    if(s->native.state==WS63_CHANNEL_EMPTY || s->native.state==WS63_CHANNEL_CLOSED) {
        if(!vendor && !audio_ws63_pcm_peer_supported(s->work.ap,s->role,&s->wire)) {
            if(!s->role)return fail(s,AUDIO_E_UNSUPPORTED);
            s->fault=AUDIO_E_UNSUPPORTED;s->closing=1;s->reject_pending=1;
            (void)audio_as_owner_channel_fault(s->owner,s->generation,s->work.epoch,s->fault);
            return retire(s);
        }
#ifdef WS63_AUDIO_PCM_SECURE
        if(s->role) {
            uint32_t id=0;
            r=ws63_parent_crypto_reserve_iob(s->acb,s->generation,s->work.epoch,s->wire.first_id,&id);
            if(r==AUDIO_E_BUSY)return r;
            if(r!=AUDIO_OK || id!=s->wire.first_id)return fail(s,r!=AUDIO_OK?r:AUDIO_E_SECURITY);
        }
        r=ws63_native_channel_open_secure(&s->native,s->work.epoch,&s->wire,&p);
#else
        r=ws63_native_channel_open(&s->native,s->work.epoch,&s->wire,&p);
#endif
#ifdef WS63_AUDIO_VENDOR_INSTALL
        if(vendor && r==AUDIO_OK && s->native.deadline_us>s->deadline_us)
            s->native.deadline_us=s->deadline_us;
#endif
        open_progress(s,WS63_OPEN_CONSTRUCT,r);
        if(r==AUDIO_E_BUSY)return r;
        if(r!=AUDIO_OK)return fail(s,r);
    }
    r=ws63_native_channel_poll(&s->native);
    open_progress(s,WS63_OPEN_OBSERVE,r==AUDIO_OK && s->native.state!=WS63_CHANNEL_LINK_READY?AUDIO_E_BUSY:r);
    if(r!=AUDIO_OK && r!=AUDIO_E_BUSY)return fail(s,r);
    if(s->native.owned && s->open_timing.epoch==s->work.epoch && !(s->open_timing.seen&8u)) {
        s->open_timing.constructed=uapi_tcxo_get_us();s->open_timing.seen|=8u;
    }
    if(s->native.state!=WS63_CHANNEL_LINK_READY)return AUDIO_E_BUSY;
    if(!s->role) {
        /* Valid native peer observation, not transport ACK, ends this OPEN
         * critical section. Deferred native map requests resume normally. */
        r=ws63_native_llcp_open_map_release(s->acb,&s->open_control);
        if(r!=AUDIO_OK)return fail(s,r);
    }
#ifdef WS63_AUDIO_IOB_PARAMETERS
    r=parameter_gate(s);
    open_progress(s,WS63_OPEN_PARAMETERS,r);
    if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE || r==AUDIO_E_NO_CREDIT)return AUDIO_E_BUSY;
    if(r!=AUDIO_OK)return fail(s,r);
#endif
    if(s->open_timing.epoch==s->work.epoch && !(s->open_timing.seen&16u)) {
        s->open_timing.ready=uapi_tcxo_get_us();s->open_timing.seen|=16u;
    }
    if(!s->tx_open) {
        uint16_t maximum=tx_sdu(s);
#ifdef WS63_AUDIO_PCM_BODY_TRANSPORT
        audio_iob_periodic_extent extent;r=body_extent(s,1,&extent);
        if(r!=AUDIO_OK)return fail(s,r);
        maximum=extent.body_bytes;
#endif
        r=ws63_native_tx_open(s->native.handle,s->generation,maximum);
        if(r!=AUDIO_OK)return fail(s,r);
        s->tx_open=1;s->tx_final_valid=0;
        r=ws63_native_tx_pause(s->native.handle,s->generation);
        if(r!=AUDIO_OK)return fail(s,r);
#ifdef WS63_AUDIO_PCM_BODY_TRANSPORT
        s->tx_body=extent.data;
        s->tx_body_epoch=s->native.epoch;
#endif
    }
    r=receive_init(s,s->generation);
    if(r!=AUDIO_OK)return fail(s,r);
#ifdef WS63_AUDIO_PCM_BODY_TRANSPORT
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    osal_printk("[AUDIOCTRL] BODY_TRANSPORT version=2 parent=%u epoch=%u role=%u business=320 body=323 mic=%u native=opaque source=software-body-only RF_unique_head=unknown timing=conditional policy=%u anchor=%u reference=%u irq=0\r\n",
        s->generation,s->native.epoch,s->role,AUDIO_WS63_MIC_BYTES,AUDIO_WS63_PERIODIC_POLICY_VERSION,s->native.wire.anchor_delay_us,s->native.wire.reference_delay_us);
#else
    osal_printk("[AUDIOCTRL] BODY_TRANSPORT version=1 parent=%u epoch=%u role=%u business=320 body=323 mic=%u native=opaque source=software-body-only RF_unique_head=unknown timing=local irq=0\r\n",
        s->generation,s->native.epoch,s->role,AUDIO_WS63_MIC_BYTES);
#endif
#endif
    review_business(s,&p);
    if(uapi_tcxo_get_us()>=s->deadline_us)return fail(s,AUDIO_E_TIMEOUT);
    r=audio_as_owner_channel_finish(s->owner,s->generation,s->work.epoch,AUDIO_OK);
    if(r!=AUDIO_OK)return fail(s,r);
#ifdef WS63_AUDIO_PCM_GPIO_TRACE
    ws63_pcm_gpio_bind(s->generation,s->work.epoch,s->wire.first_id,s->wire.instant);
#endif
    open_progress(s,WS63_OPEN_READY,AUDIO_OK);open_terminal(s,AUDIO_OK);
    s->working=0;s->ready=1;return AUDIO_OK;
    }
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
static audio_result channel_due_checkpoint(ws63_service_channel *,unsigned);
#endif
#if defined(WS63_AUDIO_PCM_RX_ENTRY) && defined(WS63_AUDIO_PCM_SOURCE_TIMER)
static __attribute__((noinline)) audio_result cover_rx_after_poll(ws63_service_channel *s,ws63_rx_wake_origin origin)
{
    if(s->fault || s->closing || s->local_receive_closed || s->radio_lost ||
       !s->media_context || !s->media_enabled || !s->receiving || !s->rx.initialized ||
       !s->rx.timed || s->parent_update_pending ||
       !s->owner->active || s->owner->queued || s->owner->inflight ||
       s->native.state!=WS63_CHANNEL_LINK_READY || s->native.stop_requested || s->native.native_retired ||
       audio_get_state(s->media_context)!=AUDIO_STREAMING)return AUDIO_OK;
    /* Both task drains have returned native FIFO custody. A newly held
     * absolute RX target can wake this owner before its ordinary tail. */
    uint64_t due=0;
    audio_result r=audio_periodic_next_delivery(&s->rx,&due);
    s->rx_cover_pending=0;
    if(r==AUDIO_OK) {
        r=ws63_native_deadline_cover_rx(s->stream_generation,due,origin);
        s->rx_cover_pending=(uint8_t)(r==AUDIO_E_BUSY);
    }
    return r==AUDIO_E_BUSY?AUDIO_OK:r;
}
#endif
static __attribute__((noinline)) audio_result work(ws63_service_channel *s)
{
    uint64_t now=uapi_tcxo_get_us();
    if(!s->working && s->owner->queued) {
        audio_result r=audio_as_owner_channel_take(s->owner,s->generation,&s->work);
        if(r!=AUDIO_OK)return r;
        s->working=1;s->deadline_us=s->work.queued_us+2000000u;
        if(s->work.opcode==AUDIO_AS_OPEN) {
            ws63_open_admission_trace *t=&s->open_admission;
            if(t->epoch && !t->reported)open_count(t,&t->overflow);
            else { uint32_t overflow=t->overflow;memset(t,0,sizeof(*t));t->overflow=overflow;t->epoch=s->work.epoch;t->deadline_us=s->deadline_us; }
#ifdef WS63_AUDIO_IOB_PARAMETERS
            r=audio_iob_labels_scope(&s->parameters,s->work.epoch);
            if(r!=AUDIO_OK)return fail(s,r);
#endif
            s->sent=s->acked=0;
            open_timing_begin(s,&s->work);
            /* Previous channel resources already retired before a fresh OPEN
             * is admitted. Keep lifetime totals, reset native-epoch baselines. */
            s->tx_final_valid=0;
            s->radio_losses=s->radio_recovered=0;s->radio_lost=0;
        }
        else if(s->work.opcode==AUDIO_AS_RELEASE) { s->ready=0;s->closing=1;s->receiving=s->transmitting=0; }
    }
    if(!ws63_native_llcp_parent_alive(s->acb,s->generation)) {
        if(s->working || s->native.owned || s->owner->associated)(void)fail(s,AUDIO_E_STATE);
        else return AUDIO_E_STATE;
    }
    if(s->working && now>=s->deadline_us)(void)fail(s,AUDIO_E_TIMEOUT);
    if(s->closing)return retire(s);
#ifdef WS63_AUDIO_IOB_PARAMETERS
    if(s->working && s->work.opcode==AUDIO_AS_STOP && s->parameters.active) {
        (void)audio_iob_labels_cancel(&s->parameters,AUDIO_E_CANCELLED);
        audio_result r=parameter_progress(s,0);
        if(s->closing)return retire(s);
        if(r!=AUDIO_OK)return r;
    }
#endif
    if(s->working && (s->work.opcode==AUDIO_AS_START || s->work.opcode==AUDIO_AS_STOP))
        return work_media(s);
    if(s->working && s->work.opcode==AUDIO_AS_OPEN)return work_open(s);
    if(s->ready) {
        WS63_HOST_STAGE(WS63_STAGE_ADMISSION);
        audio_result r=receive_admission(s);if(r!=AUDIO_OK)return r;
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
        WS63_HOST_STAGE(WS63_STAGE_CHECK_BEFORE);
        r=channel_due_checkpoint(s,0);if(r!=AUDIO_OK)return r;
#endif
        WS63_HOST_STAGE(WS63_STAGE_NATIVE_CHANNEL);
#if defined(WS63_AUDIO_PCM_RX_ENTRY) && defined(WS63_AUDIO_PCM_SOURCE_TIMER)
        uint32_t pushed=s->rx_pushed;
#endif
        r=ws63_native_channel_poll(&s->native);
        if(r!=AUDIO_OK && r!=AUDIO_E_BUSY)return fail(s,r);
        if(s->native.native_retired || s->native.state==WS63_CHANNEL_CLOSED) {
            s->ready=0;s->closing=1;s->receiving=s->transmitting=0;return retire(s);
        }
#if defined(WS63_AUDIO_PCM_RX_ENTRY) && defined(WS63_AUDIO_PCM_SOURCE_TIMER)
        if(s->rx_pushed!=pushed) {
            r=cover_rx_after_poll(s,WS63_RX_WAKE_FULL_POLL);
            if(r!=AUDIO_OK)return fail(s,r);
        }
#endif
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
        WS63_HOST_STAGE(WS63_STAGE_CHECK_AFTER);
        r=channel_due_checkpoint(s,1);if(r!=AUDIO_OK)return r;
#endif
        WS63_HOST_STAGE(WS63_STAGE_TX_COMPLETION);
        r=tx_completions(s,NULL);if(r!=AUDIO_OK)return r;
        if(s->receiving && !s->local_receive_closed) {
            WS63_HOST_STAGE(WS63_STAGE_RADIO);
            r=radio_poll(s);if(r!=AUDIO_OK)return r;
            if(!s->radio_lost) {
                WS63_HOST_STAGE(WS63_STAGE_PERIODIC);
#if defined(WS63_AUDIO_PCM_RX_ENTRY) && defined(WS63_AUDIO_PCM_SOURCE_TIMER)
                unsigned held=s->rx.stats.used;
#endif
                r=s->rx.timed?audio_periodic_poll_timed(&s->rx):audio_periodic_poll(&s->rx,now);
#ifdef WS63_AUDIO_PCM_R1_FAILURES
                if(s->rx.timed)receive_failures(s);
#endif
#if defined(WS63_AUDIO_PCM_RX_ENTRY) && defined(WS63_AUDIO_PCM_SOURCE_TIMER)
                if(r==AUDIO_OK && (s->rx_cover_pending || (s->rx.stats.used && s->rx.stats.used<held)))
                    r=cover_rx_after_poll(s,WS63_RX_WAKE_RETRY);
#endif
                if(r!=AUDIO_OK)return fail(s,r);
            }
        }
#ifdef WS63_AUDIO_IOB_PARAMETERS
        /* PCM deadlines/retirements above retain priority; one bounded control
         * step afterwards, even if the peer accepted a request after OPEN. */
        if(s->parameters.active || s->parameters.finished) {
            r=parameter_progress(s,1);if(r!=AUDIO_OK && r!=AUDIO_E_BUSY)return r;
        }
#endif
    }
    return s->ready?AUDIO_OK:AUDIO_E_BUSY;
}
audio_result ws63_service_channel_poll(ws63_service_channel *s)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    s->busy=1;audio_result r=work(s);s->busy=0;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if((r==AUDIO_OK || r==AUDIO_E_BUSY) && s->ready && !s->closing) {
        audio_result updated=ws63_service_update_poll(s,0);
        if(updated!=AUDIO_OK && updated!=AUDIO_E_BUSY)return fail(s,updated);
    }
#endif
    return r;
}
#ifdef WS63_AUDIO_PCM_RX_ENTRY
static void rx_entry_count(ws63_service_channel *s,uint32_t *value)
{ if(*value!=UINT32_MAX)++*value;else s->rx_entry.saturated=1; }
__attribute__((noinline)) audio_result ws63_service_channel_poll_rx_entry(ws63_service_channel *s)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    rx_entry_count(s,&s->rx_entry.checks);
    if(!s->ready || !s->media_enabled || !s->receiving || !s->rx.initialized || !s->rx.timed ||
       s->fault || s->closing || s->working || s->local_receive_closed || s->parent_update_pending ||
       !s->owner->active || s->owner->queued || s->owner->inflight ||
       s->native.state!=WS63_CHANNEL_LINK_READY || s->native.stop_requested) {
        rx_entry_count(s,&s->rx_entry.gated);return AUDIO_OK;
    }
    s->busy=1;
    audio_result r=receive_admission(s); /* public async STOP fence, unchanged */
    if(r==AUDIO_OK && !s->local_receive_closed) {
        rx_entry_count(s,&s->rx_entry.runs);
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        uint32_t pushed=s->rx_pushed;
#endif
        r=ws63_native_iob_poll_budget(1); /* existing ownership/reentry/cascade path */
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        if(r==AUDIO_OK && s->rx_pushed!=pushed)r=cover_rx_after_poll(s,WS63_RX_WAKE_ENTRY);
#endif
    } else rx_entry_count(s,&s->rx_entry.gated);
    if(r==AUDIO_OK && s->fault)r=s->fault;
    s->busy=0;
    if(r!=AUDIO_OK)rx_entry_count(s,&s->rx_entry.errors);
    return r;
}
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
static inline __attribute__((always_inline)) audio_result ingress_head(ws63_service_channel *s,ws63_rx_checkpoint *counter)
{
    rx_entry_count(s,&counter->ready);
    WS63_HOST_STAGE(WS63_STAGE_ROOT_RX);

    /* Only the task advances the FIFO tail. The IRQ may append, but the
     * original budget-one receiver still owns all live guards and borrowing. */
    uint32_t runs=s->rx_entry.runs,pushed=s->rx_pushed;
    audio_result r=ws63_service_channel_poll_rx_entry(s);
    if(s->rx_entry.runs!=runs)rx_entry_count(s,&counter->runs);
    if(s->rx_pushed!=pushed)rx_entry_count(s,&counter->accepted);
    if(r!=AUDIO_OK)rx_entry_count(s,&counter->errors);
    return r;
}
#ifdef WS63_AUDIO_PCM_TX_RESERVE
/* For the committed BN1 layout only. This is a scheduling hint. The
 * Controller clock, identity and admission projection still run on every
 * complete BODY. A changed anchor, earlier counter or missing stamp must
 * fall back to the protected bounded ingress, never invent a deadline. */
static uint64_t rx_target_hint(ws63_service_channel *s,uint64_t counter,uint64_t now,
    struct ws63_ingress_pass *pass)
{
    const ws63_service_timing *t=&s->timing;
    if(t->turn.parent!=s->generation || t->turn.stream!=s->stream_generation ||
       !t->turn.first_rx_us || !t->turn.period_us || s->rx_resyncs ||
       counter<t->turn.first_pdu || counter>=(UINT64_C(1)<<39))return 0;
    if(t->turn.anchor_group!=s->native.origin_group || t->turn.anchor_tick!=s->native.wire.instant) {
        /* The original START projection cannot span a new instant. Learn
         * from one already accepted group on the committed replacement axis.
         * Never bridge a hole, a pending update, a resync or another START. */
        const struct ws63_rx_order_point *a=&s->rx_order;
        const ws63_native_channel *n=&s->native;
        const audio_iob_wire *w=&n->wire;
        if(s->fault || s->closing || s->parent_update_pending || s->local_receive_closed ||
           !s->ready || n->stop_requested || n->native_retired || n->fault ||
           n->state!=WS63_CHANNEL_LINK_READY || n->generation!=s->generation ||
           !n->owned || n->acb!=s->acb || !s->media_enabled || !s->bound ||
           !a->stream || a->stream!=s->stream_generation || a->parent!=s->generation ||
           !a->epoch || a->epoch!=s->rx_epoch || !a->native_epoch || a->native_epoch!=n->epoch ||
           a->instant!=w->instant || a->origin!=n->origin_group || a->origin<=t->turn.anchor_group ||
           a->group<a->origin || !counter || counter-1u!=a->group ||
           a->period_us!=10000u || a->period_us!=t->turn.period_us ||
           a->period_us!=w->group_interval*AUDIO_WS63_SLOT_US ||
           a->period_us!=w->first_period_us || a->period_us!=w->second_period_us ||
           !a->observed_us || now<a->observed_us || a->due_us<=a->observed_us ||
           now<a->due_us || a->due_us>UINT64_MAX-a->period_us || now>=a->due_us+a->period_us)return 0;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
        if(!ws63_service_update_quiet(s) || s->update.fault
#ifdef WS63_TURN_OLD_AXIS
           || s->update.request_pending ||
           s->update.label_pending || s->update.radio_wait
#endif
          )return 0;
#endif
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
        if(now-a->observed_us>WS63_CONTROLLER_CLOCK_MAX_AGE_US)return 0;
#endif
        /* Only an ordering hint. No fabricated radio time, reservation
         * or callback. ingress_head still resolves this exact SDU. */
        if(pass)rx_entry_count(s,&pass->adjacent);
        return a->due_us+a->period_us;
    }
    if(counter<t->turn.anchor_group)return 0;
    uint64_t base_pdu=t->turn.anchor_pdu>=t->turn.first_pdu?t->turn.anchor_pdu:t->turn.first_pdu;
    if(counter>=base_pdu) {
        uint64_t delta=counter-base_pdu;
        if(delta>UINT32_MAX)return 0;
        uint64_t step=(uint64_t)(uint32_t)delta*t->turn.period_us;
        if(step>UINT64_MAX-t->turn.first_rx_us)return 0;
        return t->turn.first_rx_us+step;
    }
    uint64_t back=base_pdu-counter;
    if(back>UINT32_MAX)return 0;
    uint64_t step=(uint64_t)(uint32_t)back*t->turn.period_us;
    return t->turn.first_rx_us>step?t->turn.first_rx_us-step:0;
}
#ifdef WS63_TURN_RX_GAP
static int gap_refused(ws63_turn_stream *row,enum ws63_gap_refusal why)
{
    ws63_turn_count(&row->edge[1],&row->gap_blocked[why]);
    return 0;
}
/* Same task, immediately after an ordinary post-PUBLIC EARLY decision.
 * The prior RX must be released by the assembler AND the actual application.
 * The original TX reservation, clock, ticket and submission checks remain. */
int ws63_service_channel_reserve_gap(ws63_service_channel *s,uint32_t ordinal,uint64_t now,
    ws63_turn_edge *trace,const ws63_turn_callback *cb)
{
    if(!context(s) || s->role || !cb || !cb->callback || cb->callback>now ||
       s->busy || s->working || s->body_task_service.running || !s->receiving ||
       !s->transmitting || !s->media_context || s->local_receive_closed || !s->rx_epoch_active ||
       s->rx_resyncs || s->parent_update_pending || s->radio_lost || s->closing || s->fault ||
       s->native.stop_requested || s->native.native_retired)return 0;
    ws63_service_timing *t=&s->timing;
    if(t->turn.decision!=TURN_EARLY || t->busy || t->turn.ticket || t->turn.overflow ||
       !t->turn.used || t->turn.used>2 || trace!=&t->turn.rows[t->turn.used-1u].edge[1] ||
       t->turn.rows[t->turn.used-1u].stream!=t->turn.stream ||
       t->turn.parent!=s->generation || t->turn.stream!=s->stream_generation ||
       t->turn.stream!=t->source_generation || t->turn.first_pdu>=(UINT64_C(1)<<39)-1u-ordinal)return 0;
    const ws63_native_channel *n=&s->native;
    const audio_iob_wire *w=&n->wire;
    const struct ws63_rx_order_point *a=&s->rx_order;
    const uint32_t period=t->turn.period_us,A=w->anchor_delay_us,R=w->reference_delay_us;
    ws63_turn_stream *row=&t->turn.rows[t->turn.used-1u];
    const uint64_t target=t->turn.first_pdu+ordinal,step=(uint64_t)ordinal*period;
    if(period!=10000u || !A || A>=period || !R || R>period-A ||
       w->group_interval!=period/AUDIO_WS63_SLOT_US || w->first_period_us!=period ||
       w->second_period_us!=period || w->first_frame!=1 || w->second_frame!=1 ||
       w->first_bw!=2 || w->second_bw!=2 || !a->epoch || a->epoch!=s->rx_epoch ||
       !a->native_epoch || a->native_epoch!=n->epoch || a->origin!=n->origin_group ||
       a->instant!=w->instant || a->period_us!=period || a->parent!=s->generation ||
       a->stream!=s->stream_generation)return gap_refused(row,GAP_LINEAGE);
    if(!target || a->group!=target-1u)return gap_refused(row,GAP_NEIGHBOR);
    if(!a->observed_us || a->observed_us>=a->due_us || cb->target!=a->due_us ||
       cb->parent!=a->parent || cb->stream!=a->stream || cb->epoch!=a->native_epoch ||
       cb->sequence!=(uint16_t)a->group || cb->target>cb->callback ||
       !cb->earliest || cb->earliest>cb->target || cb->target-cb->earliest>AUDIO_WS63_PERIODIC_CLOCK_US)return gap_refused(row,GAP_DELIVERY);
    /* highest also records LOST. Require the callback above and an actual
     * returned, timed dispatch, not an empty FIFO or a guessed group. */
    const audio_periodic_rx *r=&s->rx;
    if(!r->initialized || !r->timed || r->busy || r->stats.used || !r->have_highest ||
       r->highest!=a->group || !(r->completed&1u) || !r->causes.dispatch_valid)return gap_refused(row,GAP_HELD);

    int rejoined=n->origin_group!=t->turn.anchor_group || w->instant!=t->turn.anchor_tick;
    if(rejoined) {
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
        if(!ws63_service_update_rejoined(s,a->group,now))return gap_refused(row,GAP_LINEAGE);
#else
        return gap_refused(row,GAP_LINEAGE);
#endif
    }

    /* R<=P, so next opening cannot precede group.earliest - setup.
     * Require a strict opening and inclusive cutoff on BOTH axes. */
    const uint32_t clock=AUDIO_WS63_PERIODIC_CLOCK_US,setup=AUDIO_WS63_PERIODIC_SETUP_US;
    if(step>now || now-step<t->turn.prepare_us || now-step<=t->turn.after_us ||
       now>UINT64_MAX-period || t->turn.first_rx_us>UINT64_MAX-step ||
       t->turn.first_rx_us<=A+R || t->turn.first_rx_us-A-R!=t->turn.after_us ||
       t->turn.first_rx_us<=A+setup || t->turn.first_rx_us-A-setup<t->turn.through_us ||
       t->turn.first_rx_us-A-setup-t->turn.through_us>clock)return gap_refused(row,GAP_CLOCKS);
    uint64_t initial=t->turn.first_rx_us+step,next=cb->target+period;
    if((initial>next?initial-next:next-initial)>clock || now<=next-A-R)return gap_refused(row,GAP_CLOCKS);
    uint64_t start_low=t->turn.through_us+step+setup+A,adjacent_low=cb->earliest+period;
    if((start_low>adjacent_low?start_low-adjacent_low:adjacent_low-start_low)>clock)return gap_refused(row,GAP_CLOCKS);
    uint64_t earliest=start_low<adjacent_low?start_low:adjacent_low;
    uint64_t sink=0;
    if(earliest<=A+setup || audio_backend_next_playout(s->media_context,s->stream_generation,&sink)!=AUDIO_OK ||
       !sink || audio_get_state(s->media_context)!=AUDIO_STREAMING ||
       ws63_native_iob_rx_head_matches(n->handle,s->generation,s->rx_epoch))return gap_refused(row,GAP_PENDING);
    const uint32_t span=AUDIO_WS63_PERIODIC_SOURCE_WORK_US+clock+AUDIO_WS63_PERIODIC_HANDOFF_US;
    uint64_t at=uapi_tcxo_get_us();
    if(at<now || at>UINT64_MAX-span || at<a->observed_us || at-a->observed_us>period)return gap_refused(row,GAP_AGE);
    uint64_t finish=at+span;
    audio_ws63_receive_order order=audio_ws63_receive_starts(earliest,0,sink);
    if(finish-step-t->turn.prepare_us>=period || finish>earliest-A-setup ||
       finish>=order.admission || finish>=order.consume ||
       finish>=audio_ws63_latest_start(sink,AUDIO_WS63_PERIODIC_HOST_US+clock))return gap_refused(row,GAP_SLACK);
    row->rejoin_candidate=(uint8_t)rejoined;
    if(rejoined)ws63_turn_count(trace,&row->rejoin_fit);
    ws63_turn_count(trace,&row->gap_fit);
    t->turn.ordinal=ordinal;t->turn.expected=target;
    return 1;
}
#endif
/* A receive IRQ can run after channel_poll drained the FIFO, while this
 * same Host is collecting completions or dispatching the previous SDU.
 * Check only after that owner has returned. Never wait for a future head,
 * acknowledge unrelated wake reasons, recurse into a public poll or drain
 * more than one record here. */
audio_result ws63_service_channel_rx_checkpoint(ws63_service_channel *s,uint32_t parent,unsigned edge)
{
    if(!context(s) || s->busy || s->body_task_service.running)return AUDIO_E_CONTEXT;
    if(!parent || parent!=s->generation)return AUDIO_E_STALE;
    if(!s->rx_epoch_active || !s->media_context || !s->receiving || s->radio_lost)return AUDIO_OK;
    if(edge>=3)return AUDIO_E_ARGUMENT;
    unsigned slot=s->rx_totals.epochs;
    if(slot>=2u || s->rx_resyncs) {
        /* An unarchivable epoch still gets service. Never silently certify it. */
        s->rx_entry.saturated=1;
        slot=1;
    }
    struct ws63_ingress_pass *pass=&s->ingress[slot][edge];
    ws63_rx_checkpoint *t=&pass->count;
    rx_entry_count(s,&t->checks);
    uint64_t counter=UINT64_MAX,sink=0,held=0;
    uint64_t queued=0;
    int head=ws63_native_iob_rx_head_counter(s->native.handle,parent,s->rx_epoch,&counter,&queued);
    if(!head && (edge || !s->rx.stats.used)) {
        rx_entry_count(s,&pass->empty);
        return AUDIO_OK;
    }
    audio_result p=audio_backend_next_playout(s->media_context,s->stream_generation,&sink);
    if((p!=AUDIO_OK && p!=AUDIO_E_BUSY) ||
       (s->rx.stats.used && audio_periodic_next_delivery(&s->rx,&held)!=AUDIO_OK)) {
        rx_entry_count(s,&pass->invalid);
        return AUDIO_OK;
    }
    uint64_t at=uapi_tcxo_get_us();
    if(!at || at>UINT64_MAX-AUDIO_WS63_PERIODIC_HANDOFF_US ||
       audio_get_state(s->media_context)!=AUDIO_STREAMING) {
        rx_entry_count(s,&pass->invalid);
        return AUDIO_OK;
    }
    /* A matching ring entry bars a speculative TX until the true owner
     * retires it. Drain one, then let the pre-PUBLIC claim recheck the new
     * periodic slot and sink. Never poll a callback from inside ingress. */
    audio_ws63_receive_order order=audio_ws63_receive_starts(0,held,p==AUDIO_OK?sink:0);
    uint64_t dispatch=order.dispatch,play=order.consume;
#if defined(WS63_RX_FIFO_WAIT) && defined(WS63_RX_NOTIFY_STAGE) && defined(WS63_TURN_OLD_AXIS)
#define RECORD_BARRIER(why) do {if(head)fifo_barrier(s,slot,edge,(why),counter,queued,at);}while(0)
#else
    (void)queued;
#define RECORD_BARRIER(why) ((void)0)
#endif
    if(held && held<=at && dispatch<=play) {
        RECORD_BARRIER(BLOCK_HELD_DUE);
        rx_entry_count(s,&pass->held);
        /* Only the original pre-PUBLIC held owner can dispatch here. The
         * additional two edges do not execute any application callback. */
        return edge?AUDIO_OK:ws63_service_channel_body_held_rx(s,s->stream_generation);
    }
    if(!head) {rx_entry_count(s,&pass->empty);return AUDIO_OK;}
    int sink_due_urgent=0;
    if(p==AUDIO_OK && sink<=at) {
        const uint32_t margin=AUDIO_WS63_PERIODIC_HOST_US+AUDIO_WS63_PERIODIC_CLOCK_US+
            AUDIO_WS63_PERIODIC_CONSUME_US;
        uint64_t target=(s->timing.turn.period_us>margin &&
            at-sink<s->timing.turn.period_us-margin)?rx_target_hint(s,counter,at,NULL):0;
        if(!target || target<=at ||
           audio_ws63_receive_starts(target,0,0).admission>at+AUDIO_WS63_PERIODIC_HANDOFF_US) {
            RECORD_BARRIER(BLOCK_SINK_DUE);
            rx_entry_count(s,&pass->play_due);
            rx_entry_count(s,&pass->play);return AUDIO_OK;
        }
        sink_due_urgent=1;
    }
    if(dispatch<=at+AUDIO_WS63_PERIODIC_HANDOFF_US) {
        RECORD_BARRIER(BLOCK_HELD_SOON);
        rx_entry_count(s,&pass->held);
        return AUDIO_OK;
    }
    /* An earlier pending consumption cannot be run early. Protect its last
     * handoff instead and let PUBLIC service it at the real playout edge. */
    if(sink_due_urgent) {
        (void)rx_target_hint(s,counter,at,pass);
    } else if(play<=at+AUDIO_WS63_PERIODIC_HANDOFF_US) {
        uint64_t target=rx_target_hint(s,counter,at,pass);
        if(!target)rx_entry_count(s,&pass->no_target);
        /* A stale or unknown hint cannot displace protected playout. The
         * normal owner still projects and admits or rejects this exact head. */
        if(target<=at || play<=audio_ws63_receive_starts(target,0,0).admission) {
            RECORD_BARRIER(!target?BLOCK_NO_HINT:target<=at?BLOCK_PAST_HINT:BLOCK_SINK_SOON);
            rx_entry_count(s,&pass->play);
            return AUDIO_OK;
        }
    }
#undef RECORD_BARRIER
    uint64_t late=s->rx.causes.push_late;
    audio_result result=ingress_head(s,t);
    if(s->rx.causes.push_late!=late)rx_entry_count(s,&pass->late);
    return result;
}
/* Called by the serialized Host, never with a borrowed descriptor. The
 * two TX claim sites cannot play through an outstanding native head. The
 * ordinary tail is different: no more TX decisions this turn. If a due
 * sink would block the last FIFO check, serve exactly that sink first. */
enum play_site { PLAY_PUBLIC, PLAY_AUTH, PLAY_REARM };
static audio_result play_owned(ws63_service_channel *s,uint32_t parent,uint32_t stream,enum play_site site)
{
    if(!context(s) || s->busy || s->body_task_service.running)return AUDIO_E_CONTEXT;
    if(!parent || !stream || parent!=s->generation || stream!=s->stream_generation)
        return AUDIO_E_STALE;
    if(!s->bound || !s->ready || s->working || !s->receiving || !s->media_context ||
       !s->media_enabled || !s->owner || !s->owner->active || s->owner->queued || s->owner->inflight ||
       s->fault || s->radio_lost || s->closing || s->local_receive_closed || s->parent_update_pending ||
       !s->rx_epoch_active || s->rx_totals.epochs>=2 || s->rx_resyncs ||
       s->native.state!=WS63_CHANNEL_LINK_READY || s->native.stop_requested || s->native.native_retired ||
       !ws63_native_llcp_parent_alive(s->acb,parent))return AUDIO_E_BUSY;
    const uint32_t epoch=s->rx_epoch;
    const uint16_t handle=s->native.handle;
    uint64_t head=UINT64_MAX;
    if(site==PLAY_REARM) {
        if(s->rx.stats.used || !s->transmitting || !s->tx_open || !s->native.owned || s->native.fault ||
           s->native.needs_parent_close || s->owner->streaming!=3 || s->owner->associated!=3 ||
           !ws63_native_iob_rx_head_counter(handle,parent,epoch,&head,NULL) || head==UINT64_MAX)
            return AUDIO_E_BUSY;
    } else if(ws63_native_iob_rx_head_matches(handle,parent,epoch))return AUDIO_E_BUSY;
    if(site==PLAY_REARM || s->rx.stats.used) {
        uint64_t due=0,at;
        const uint32_t lead=AUDIO_WS63_PERIODIC_HOST_US+AUDIO_WS63_PERIODIC_CLOCK_US;
        if(audio_backend_next_playout(s->media_context,stream,&due)!=AUDIO_OK ||
           !due || (at=uapi_tcxo_get_us())<due)return AUDIO_E_BUSY;
        if(site!=PLAY_REARM) {
            if(!at || at>UINT64_MAX-lead ||
               audio_periodic_next_delivery(&s->rx,&head)!=AUDIO_OK || !head)return AUDIO_E_BUSY;
            if(head<=at+lead &&
               !(site==PLAY_PUBLIC && head<=at &&
                 audio_ws63_latest_start(due,AUDIO_WS63_PERIODIC_CONSUME_US)<audio_ws63_dispatch_start(head)))
                return AUDIO_E_BUSY;
        }
    }
#ifdef WS63_AUDIO_PCM_SECURE
    audio_result live=ws63_native_iob_secure(s->native.handle,parent);
    if(live!=AUDIO_OK)return live;
#endif
    const unsigned slot=s->rx_totals.epochs;
    struct ws63_play_counts *counts=site==PLAY_REARM?&s->tail_play[slot]:
        site==PLAY_AUTH?&s->auth_play[slot]:NULL;
    if(counts)rx_entry_count(s,&counts->checked);
    s->busy=1;
    audio_result r=audio_backend_consume_due(s->media_context,stream);
    if(r==AUDIO_OK) {
        /* Count consumption even if its callback immediately requests STOP.
         * open is a local post-callback check, never a TX admission. */
        rx_entry_count(s,counts?&counts->consumed:&s->early_play[slot]);
        r=receive_admission(s);
        if(r==AUDIO_OK && s->local_receive_closed)r=AUDIO_E_BUSY;
        if(site==PLAY_REARM && r==AUDIO_OK) {
            /* An IRQ can append, not replace the borrowed-by-nobody head.
             * No comparison across epochs or after cancellation. */
            uint64_t current=UINT64_MAX;
            if(parent!=s->generation || stream!=s->stream_generation || handle!=s->native.handle ||
               !s->rx_epoch_active || epoch!=s->rx_epoch || s->closing || !s->receiving ||
               !ws63_native_iob_rx_head_counter(handle,parent,epoch,&current,NULL) || current!=head)
                r=AUDIO_E_BUSY;
        }
        if(counts && r==AUDIO_OK)rx_entry_count(s,&counts->open);
    }
    s->busy=0;return r;
}

audio_result ws63_service_channel_play_due(ws63_service_channel *s,uint32_t parent,uint32_t stream,unsigned after_auth)
{ return play_owned(s,parent,stream,after_auth?PLAY_AUTH:PLAY_PUBLIC); }

audio_result ws63_service_channel_play_before_rearm(ws63_service_channel *s,uint32_t parent,uint32_t stream)
{ return play_owned(s,parent,stream,PLAY_REARM); }

/* Channel polling can admit due periodic RX slots (state 1) and native TX
 * completions (state 3) without running their task callbacks yet. Retire
 * both on the same Host owner before the pre-PUBLIC TX turn inspects sink
 * readiness and public credits. */
__attribute__((noinline)) audio_result ws63_service_channel_before_public(ws63_service_channel *s,uint32_t parent)
{
    if(!context(s) || s->busy || s->body_task_service.running)return AUDIO_E_CONTEXT;
    if(!parent || parent!=s->generation)return AUDIO_E_STALE;
    audio_context *c=s->media_context;
    if(!c || !s->bound || !s->ready || !s->media_enabled || s->working || s->closing ||
       s->fault || s->radio_lost || s->local_receive_closed || s->parent_update_pending ||
       !s->owner || !s->owner->active || s->owner->queued || s->owner->inflight ||
       s->native.state!=WS63_CHANNEL_LINK_READY || s->native.stop_requested ||
       s->native.native_retired || audio_get_state(c)!=AUDIO_STREAMING)
        return AUDIO_OK;
    const uint32_t stream=s->stream_generation;
    unsigned rx_pending=0,tx_done=0;
    uintptr_t key=c->backend.lock?c->backend.lock(c->backend.user):0;
    if(!c->polling && c->generation==stream && c->state==AUDIO_STREAMING &&
       !c->pending && !c->completed && !c->backend_fault && !c->radio_lost &&
       !c->sync_notice_loss && !c->sync_notice_restore) {
#ifdef WS63_AUDIO_PCM_RX_TASK_DISPATCH
        for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)if(c->rx[i].state==1){rx_pending=1;break;}
#endif
        for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)if(c->tx[i].state==3){tx_done=1;break;}
    }
    if(c->backend.unlock)c->backend.unlock(c->backend.user,key);
    if(!rx_pending && !tx_done)return AUDIO_OK;
    if(!ws63_native_llcp_parent_alive(s->acb,parent))return AUDIO_OK;
#ifdef WS63_AUDIO_PCM_SECURE
    audio_result live=ws63_native_iob_secure(s->native.handle,parent);
    if(live!=AUDIO_OK)return live==AUDIO_E_BUSY?AUDIO_OK:live;
#endif
    audio_result r=AUDIO_OK;
    s->busy=1;
#ifdef WS63_AUDIO_PCM_RX_TASK_DISPATCH
    if(rx_pending) {
        r=audio_backend_poll_rx(c,stream);
        if(r==AUDIO_E_BUSY)r=AUDIO_OK;
        if(r==AUDIO_OK)r=receive_admission(s);
    }
#endif
    if(r==AUDIO_OK && tx_done && !s->local_receive_closed && audio_get_state(c)==AUDIO_STREAMING) {
        r=audio_backend_poll_tx_completions(c,stream);
        if(r==AUDIO_OK)r=receive_admission(s);
    }
    s->busy=0;
    return r;
}

/* The caller has returned from PUBLIC and the optional one-record
 * ingress. A held delivery may now be due even with a totally empty
 * native FIFO. Re-enter only the protected task dispatch, never ingress. */
audio_result ws63_service_channel_after_public(ws63_service_channel *s,uint32_t parent)
{
    if(!context(s) || s->busy || s->body_task_service.running)return AUDIO_E_CONTEXT;
    if(!parent || parent!=s->generation)return AUDIO_E_STALE;
    unsigned slot=s->rx_totals.epochs;
    if(!s->rx.stats.used || !s->rx_epoch_active || slot>=2 || s->rx_resyncs ||
       s->fault || s->closing || s->parent_update_pending || !s->ready ||
       !s->receiving || s->local_receive_closed || s->radio_lost || !s->media_context)
        return AUDIO_OK;
    uint64_t held=0,sink=0;
    if(audio_periodic_next_delivery(&s->rx,&held)!=AUDIO_OK || !held)return AUDIO_OK;
    uint64_t at=uapi_tcxo_get_us();
    if(at<held)return AUDIO_OK;
    audio_result p=audio_backend_next_playout(s->media_context,s->stream_generation,&sink);
    if(p!=AUDIO_OK && p!=AUDIO_E_BUSY)return AUDIO_OK;
    if(p==AUDIO_OK && sink<=at &&
       audio_ws63_latest_start(sink,AUDIO_WS63_PERIODIC_CONSUME_US)<audio_ws63_dispatch_start(held))
        return AUDIO_OK;
    /* Readiness only orders work. Recheck the current radio, STOP,
     * generation and security, including the unchanged dispatch cutoff. */
    uint64_t accepted=s->rx.stats.delivered,late=s->rx.timing.late;
    rx_entry_count(s,&s->after_public[slot].due);
    audio_result r=ws63_service_channel_body_held_rx(s,s->stream_generation);
    if(s->rx.stats.delivered!=accepted)rx_entry_count(s,&s->after_public[slot].delivered);
    if(s->rx.timing.late!=late)rx_entry_count(s,&s->after_public[slot].late);
    return r;
}
#endif
audio_result ws63_service_channel_poll_rx_after_llcp(ws63_service_channel *s)
{
    if(!context(s) || s->busy || s->body_task_service.running)return AUDIO_E_CONTEXT;
    if(!s->rx_epoch_active || !s->media_context || audio_get_state(s->media_context)!=AUDIO_STREAMING)
        return AUDIO_OK;
    rx_entry_count(s,&s->rx_after_llcp.checks);
    if(!ws63_native_iob_rx_head_matches(s->native.handle,s->generation,s->rx_epoch)) {
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        /* A completed SDU can become due during LLCP even with an empty
         * native FIFO. Retire that existing obligation before trying the
         * prepared source. This clock is a hint only. The normal held path
         * rechecks the actual deadline, parent, STOP and security. */
        uint64_t due;
        if(s->rx.stats.used && audio_periodic_next_delivery(&s->rx,&due)==AUDIO_OK &&
           uapi_tcxo_get_us()>=due) {
            uint32_t before=s->rx.timing.dispatches,late=s->rx.timing.late;
            audio_result held=ws63_service_channel_body_held_rx(s,s->stream_generation);
            rx_entry_count(s,&s->reserved_rx.due);
            if(before!=s->rx.timing.dispatches)rx_entry_count(s,&s->reserved_rx.advanced);
            if(late!=s->rx.timing.late)rx_entry_count(s,&s->reserved_rx.late);
            return held;
        }
#endif
        return AUDIO_OK;
    }
    return ingress_head(s,&s->rx_after_llcp);
}
#endif
#endif
#ifdef WS63_AUDIO_PCM_PRE_TX_INGRESS
static void pre_tx_count(ws63_service_channel *s,uint32_t *value)
{ if(*value==UINT32_MAX)s->pre_tx_ingress.saturated=1;else ++*value; }
__attribute__((noinline)) audio_result ws63_service_channel_poll_rx_pre_tx(ws63_service_channel *s,uint32_t generation)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    audio_context *c=s->media_context;
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
    unsigned tx_queued=0;
#endif
    if(c) {
        uintptr_t key=c->backend.lock?c->backend.lock(c->backend.user):0;unsigned polling=c->polling;
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
        if(!polling)for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)
            if(c->tx[i].state==1 && c->tx[i].generation==generation)tx_queued=1;
#endif
        if(c->backend.unlock)c->backend.unlock(c->backend.user,key);
        if(polling)return AUDIO_E_CONTEXT; /* never nest inside core TX/RX callbacks */
    }
    pre_tx_count(s,&s->pre_tx_ingress.checks);
    if(!c || audio_get_state(c)!=AUDIO_STREAMING || !s->media_enabled || !s->ready || s->closing || s->working ||
       !s->owner->active || s->owner->queued || s->owner->inflight || s->parent_update_pending) {
        pre_tx_count(s,&s->pre_tx_ingress.gated);return AUDIO_OK;
    }
    if(generation!=s->stream_generation) {pre_tx_count(s,&s->pre_tx_ingress.errors);return AUDIO_E_STALE;}
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
    if(tx_queued) {
        uint64_t now=uapi_tcxo_get_us();
        if(now && ws63_service_timing_tx_urgent(&s->timing,s->generation,generation,now,
           AUDIO_WS63_PERIODIC_SOURCE_WORK_US+AUDIO_WS63_PERIODIC_CLOCK_US)) {
            uint64_t counter=UINT64_MAX;
            if(!ws63_native_iob_rx_head_matches(s->native.handle,s->generation,s->rx_epoch)) {
                pre_tx_count(s,&s->pre_tx_ingress.gated);
                return AUDIO_OK;
            }
            if(ws63_native_iob_rx_head_counter(s->native.handle,s->generation,s->rx_epoch,&counter,NULL)) {
                uint64_t target=rx_target_hint(s,counter,now,NULL);
                if(target>now &&
                   audio_ws63_receive_starts(target,0,0).admission>now+AUDIO_WS63_PERIODIC_HANDOFF_US) {
                    pre_tx_count(s,&s->pre_tx_ingress.gated);
                    return AUDIO_OK;
                }
            }
        }
    }
#endif
    uint32_t runs=s->rx_entry.runs;
    /* Original FIFO/custody/parent/security/sync/STOP path, budget1. Timed
     * ingress holds BODY in the assembler; no periodic/core poll is invoked. */
    audio_result r=ws63_service_channel_poll_rx_entry(s);
    if(r!=AUDIO_OK)pre_tx_count(s,&s->pre_tx_ingress.errors);
    else if(s->rx_entry.runs!=runs)pre_tx_count(s,&s->pre_tx_ingress.runs);
    else pre_tx_count(s,&s->pre_tx_ingress.gated);
    return r;
}
#endif
#if defined(WS63_AUDIO_PCM_DUE_PRIORITY) || defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
static __attribute__((noinline)) void due_guard_begin(ws63_due_guard_trace *t,uint64_t now)
{
    if(t->started==UINT32_MAX){t->saturated=1;return;}
    ++t->started;
    t->current=(ws63_due_guard_sample){.phase_us={now},.serial=t->started,.steps=1,.active=1};
}
static __attribute__((noinline)) void due_guard_stamp(ws63_due_guard_trace *t)
{
    ws63_due_guard_sample *p=&t->current;
    if(!p->active || p->clock_error || !p->steps || p->steps>=6)return;
    uint64_t now=uapi_tcxo_get_us();
    if(!now || now<p->phase_us[p->steps-1]) {
        p->clock_error=1;
        if(t->clock_errors!=UINT32_MAX)++t->clock_errors;else t->saturated=1;
        return; /* observer failure never changes a protocol result */
    }
    p->phase_us[p->steps++]=now;
}
#endif
static __attribute__((noinline)) audio_result due_owned(ws63_service_channel *s,uint32_t generation
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
    ,ws63_due_priority_stats *counts
#endif
)
{
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
#define DUE_RETURN(value) do { audio_result due_result=(value);s->due_guard.current.active=0;return due_result; } while(0)
    s->due_guard.current.active=0;
#else
#define DUE_RETURN(value) return (value)
#endif
    if(generation!=s->stream_generation)DUE_RETURN(AUDIO_E_STALE);
    if(s->fault || s->closing)DUE_RETURN(s->fault?s->fault:AUDIO_E_BUSY);
    audio_result gated=receive_admission(s);if(gated!=AUDIO_OK)DUE_RETURN(gated);
    if(!s->ready || !s->receiving || s->local_receive_closed || !s->media_enabled || !s->rx.initialized || !s->rx.timed ||
       s->working || s->owner->queued || s->owner->inflight || !s->owner->active)
        DUE_RETURN(AUDIO_E_BUSY);
    if(!ws63_native_llcp_parent_alive(s->acb,s->generation))DUE_RETURN(fail(s,AUDIO_E_STATE));
    uint64_t due=0;audio_result r=audio_periodic_next_delivery(&s->rx,&due);
    if(r!=AUDIO_OK)DUE_RETURN(r);
    uint64_t now=uapi_tcxo_get_us();
    if(!now)DUE_RETURN(fail(s,AUDIO_E_DATA));
    if(now<due) {
#if defined(WS63_AUDIO_PCM_RX_ENTRY) && defined(WS63_AUDIO_PCM_SOURCE_TIMER)
        /* The earlier timer may have fired since this frame was first held.
         * Retry only the current assembler target at the existing checkpoint. */
        if(s->rx_cover_pending) {
            r=cover_rx_after_poll(s,WS63_RX_WAKE_RETRY);
            if(r!=AUDIO_OK)DUE_RETURN(fail(s,r));
        }
#endif
        DUE_RETURN(AUDIO_E_BUSY);
    }
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
    due_guard_begin(&s->due_guard,now);
#endif
    r=ws63_native_channel_poll_control(&s->native);
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
    due_guard_stamp(&s->due_guard);
#endif
    if(r!=AUDIO_OK)DUE_RETURN(r==AUDIO_E_BUSY?r:fail(s,r));
    if(s->native.native_retired || s->native.state!=WS63_CHANNEL_LINK_READY || s->native.stop_requested)
        DUE_RETURN(AUDIO_E_BUSY);
    uint8_t terminal=0;r=ws63_native_iob_terminal(s->native.handle,s->generation,&terminal);
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
    due_guard_stamp(&s->due_guard);
#endif
    if(r!=AUDIO_OK)DUE_RETURN(fail(s,r));
    if(terminal)DUE_RETURN(AUDIO_E_BUSY);
#ifdef WS63_AUDIO_PCM_SECURE
    r=ws63_native_iob_secure(s->native.handle,s->generation);
#endif
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
    due_guard_stamp(&s->due_guard);
#endif
#ifdef WS63_AUDIO_PCM_SECURE
    if(r!=AUDIO_OK)DUE_RETURN(fail(s,r));
#endif
    r=radio_poll(s);if(r!=AUDIO_OK)DUE_RETURN(r);
    if(s->radio_lost || !s->receiving || !s->rx.initialized)DUE_RETURN(AUDIO_E_BUSY);
    if(!ws63_native_llcp_parent_alive(s->acb,s->generation))DUE_RETURN(fail(s,AUDIO_E_STATE));
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
#define DUE_COUNT(field) counts->field
#else
#define DUE_COUNT(field) s->due_priority.field
#endif
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
    due_guard_stamp(&s->due_guard);
#endif
    ++DUE_COUNT(runs);
    uint32_t delivered=s->rx.stats.delivered,late=s->rx.timing.late,incomplete=s->rx.timing.incomplete;
#if defined(WS63_AUDIO_PCM_RX_ENTRY) && defined(WS63_AUDIO_PCM_SOURCE_TIMER)
    unsigned held=s->rx.stats.used;
#endif
    r=audio_periodic_poll_timed(&s->rx); /* actual current clock and unchanged deadline */
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
    due_guard_stamp(&s->due_guard);
#endif
    DUE_COUNT(delivered)+=s->rx.stats.delivered-delivered;
    DUE_COUNT(late)+=s->rx.timing.late-late;
    DUE_COUNT(incomplete)+=s->rx.timing.incomplete-incomplete;
#undef DUE_COUNT
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    receive_failures(s);
#endif
#if defined(WS63_AUDIO_PCM_RX_ENTRY) && defined(WS63_AUDIO_PCM_SOURCE_TIMER)
    /* The previous earliest slot could have been covered exactly, with no
     * pending retry. Once it leaves the assembler, cover the next held
     * target before returning to unrelated work or dispatching public RX. */
    if(r==AUDIO_OK && s->rx.stats.used && s->rx.stats.used<held)
        r=cover_rx_after_poll(s,WS63_RX_WAKE_RETRY);
#endif
    DUE_RETURN(r==AUDIO_OK?r:fail(s,r));
#undef DUE_RETURN
}
#ifdef WS63_AUDIO_PCM_BODY_TASK_SERVICE
__attribute__((noinline))
#endif
audio_result ws63_service_channel_poll_due(ws63_service_channel *s,uint32_t generation)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    /* One call can dispatch at most AUDIO_RX_SLOTS slots. Prevent every
     * diagnostic counter from wrapping without adding an unbounded observer. */
    if(s->due_priority.checks==UINT32_MAX || s->due_priority.delivered>UINT32_MAX-AUDIO_RX_SLOTS ||
       s->due_priority.late>UINT32_MAX-AUDIO_RX_SLOTS || s->due_priority.incomplete>UINT32_MAX-AUDIO_RX_SLOTS)
        return fail(s,AUDIO_E_RESOURCE);
    ++s->due_priority.checks;s->busy=1;
    audio_result r=due_owned(s,generation
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
        ,&s->due_priority
#endif
    );
    if(r==AUDIO_E_BUSY)++s->due_priority.deferred;
    else if(r!=AUDIO_OK)++s->due_priority.errors;
    s->busy=0;return r;
}
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
/* Called only inside work(), with the normal owner/busy lock already held.
 * It services ONLY frames already in the assembler. It cannot preempt native
 * polling or revive a missed deadline, and never owns TX or changes credit. */
static __attribute__((noinline)) audio_result channel_due_checkpoint(ws63_service_channel *s,unsigned stage)
{
    ws63_due_priority_stats *counts=&s->channel_due[stage].counts;
    if(counts->checks==UINT32_MAX || counts->delivered>UINT32_MAX-AUDIO_RX_SLOTS ||
       counts->late>UINT32_MAX-AUDIO_RX_SLOTS || counts->incomplete>UINT32_MAX-AUDIO_RX_SLOTS)
        return fail(s,AUDIO_E_RESOURCE);
    uint64_t before=uapi_tcxo_get_us();if(!before)return fail(s,AUDIO_E_DATA);
    ++counts->checks;
    audio_result r=due_owned(s,s->stream_generation,counts);
    /* A task callback may accept asynchronous STOP. Close its RX admission
     * fence before returning to unrelated native/TX work, never free TX here. */
    if(r==AUDIO_OK || r==AUDIO_E_BUSY) {
        audio_result fenced=receive_admission(s);if(fenced!=AUDIO_OK)r=fenced;
    }
    if(r==AUDIO_E_BUSY)++counts->deferred;
    else if(r!=AUDIO_OK)++counts->errors;
    uint64_t after=uapi_tcxo_get_us();
    if(after<before)return fail(s,AUDIO_E_DATA);
    uint64_t elapsed=after-before;
    if(elapsed>s->channel_due[stage].max_us)s->channel_due[stage].max_us=elapsed;
    return r==AUDIO_E_BUSY?AUDIO_OK:r;
}
#endif
#endif
#ifdef WS63_AUDIO_PCM_BODY_TASK_SERVICE
static void body_service_count(ws63_body_task_service_stats *t,uint32_t *v)
{ if(*v==UINT32_MAX)t->saturated=1;else ++*v; }
#ifdef WS63_AUDIO_PCM_BODY_CONTROL_SERVICE
static __attribute__((noinline)) audio_result body_control_ready(ws63_service_channel *s)
{
    ws63_body_task_service_stats *t=&s->body_task_service;
    /* This read-only query can defer work, NEVER authorize delivery or attest
     * parent/security health. Only this Host task mutates the held assembler;
     * the normal channel/control pass still follows even when nothing is due.
     * Exceptional RX states retain the exact existing full-guard result. */
    if(s->fault || !s->receiving || s->local_receive_closed || !s->rx.initialized || !s->rx.timed) {
        body_service_count(t,&t->ready_fallback);return AUDIO_OK;
    }
    uint64_t due=0;
    audio_result r=audio_periodic_next_delivery(&s->rx,&due);
    if(r==AUDIO_E_BUSY) {body_service_count(t,&t->ready_empty);return r;}
    if(r!=AUDIO_OK) {body_service_count(t,&t->ready_errors);return r;}
    uint64_t now=uapi_tcxo_get_us();
    if(!now) {body_service_count(t,&t->ready_errors);return AUDIO_E_DATA;}
    if(now<due) {body_service_count(t,&t->ready_future);return AUDIO_E_BUSY;}
    body_service_count(t,&t->ready_due);return AUDIO_OK;
}
#endif
#ifdef WS63_AUDIO_PCM_BODY_DUE_FIRST
/* Keep the shared guarded path an explicit sized boundary in this candidate;
 * GCC otherwise folds its busy-store/argument setup into internal thunks. */
static __attribute__((noinline)) audio_result body_dispatch_owned(ws63_service_channel *s,int task_pass)
#else
static inline __attribute__((always_inline)) audio_result body_dispatch_owned(ws63_service_channel *s,int task_pass)
#endif
{
    ws63_body_task_service_stats *t=&s->body_task_service;
    audio_result r=ws63_service_channel_poll_due(s,s->stream_generation);
    if(r==AUDIO_E_BUSY) {
        /* Includes pending control, no due frame, native retirement or
         * radio notices. BUSY is never permission to call the application. */
        if(task_pass)body_service_count(t,&t->deferred);
        r=AUDIO_OK;
    } else if(r==AUDIO_OK) {
        /* Dispatch the SAME fixed public slots, without unrelated TX or
         * another full session/control traversal in this urgent pass. */
        s->busy=1;r=audio_backend_poll_rx(s->media_context,s->stream_generation);
        if(r==AUDIO_E_BUSY) {
            if(task_pass)body_service_count(t,&t->deferred);
            task_pass=0;
            r=AUDIO_OK;
        } else if(r==AUDIO_OK && task_pass)body_service_count(t,&t->dispatch_runs);
        /* An app callback may accept async STOP. Close assembler admission
         * immediately; the normal core retains/drains committed sink data. */
        if(r==AUDIO_OK)r=receive_admission(s);
        s->busy=0;
    }
    return r;
}
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
audio_result ws63_service_channel_body_held_rx(ws63_service_channel *s,uint32_t generation)
{
    if(!context(s) || s->busy || s->body_task_service.running)return AUDIO_E_CONTEXT;
    if(generation!=s->stream_generation)return AUDIO_E_STALE;
    if(!s->media_context || !s->bound || s->parent_update_pending ||
       audio_get_state(s->media_context)!=AUDIO_STREAMING)return AUDIO_OK;

    ws63_body_task_service_stats *t=&s->body_task_service;
    t->running=1;
    audio_result r=body_dispatch_owned(s,0);
    t->running=0;
    return r;
}
#endif
__attribute__((noinline)) audio_result ws63_service_channel_body_task_service(ws63_service_channel *s,unsigned boundary)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(boundary>=WS63_BODY_SERVICE_BOUNDARIES)return AUDIO_E_ARGUMENT;
    ws63_body_task_service_stats *t=&s->body_task_service;
    if(t->running) {body_service_count(t,&t->reentry);return AUDIO_E_CONTEXT;}
    body_service_count(t,&t->calls[boundary]);
    if(!s->media_context || !s->bound || !s->ready || !s->media_enabled || s->working || s->closing ||
       s->parent_update_pending || !s->owner->active || s->owner->queued || s->owner->inflight ||
       audio_get_state(s->media_context)!=AUDIO_STREAMING) {
#ifdef WS63_AUDIO_PCM_BODY_CONTROL_SERVICE
        if(boundary>=2)body_service_count(t,&t->ready_gated);
#endif
        body_service_count(t,&t->gated);return AUDIO_OK;
    }
    t->running=1;
#ifdef WS63_AUDIO_PCM_BODY_DUE_FIRST
    if(boundary==0) {
        body_service_count(t,&t->held_queries);
        uint64_t due=0;audio_result ready=audio_periodic_next_delivery(&s->rx,&due);
        if(ready==AUDIO_OK) {
            uint64_t at=uapi_tcxo_get_us();
            if(!at) {body_service_count(t,&t->errors);t->running=0;return AUDIO_E_DATA;}
            if(at>=due) {
                body_service_count(t,&t->held_due);
                /* Readiness is only a task-local ordering hint. Full live
                 * parent/security/radio/STOP checks remain in this SAME
                 * delivery path. No native FIFO record is taken early. */
                audio_result held=body_dispatch_owned(s,1);
                if(held==AUDIO_OK)body_service_count(t,&t->held_completed);
                if(held!=AUDIO_OK || s->local_receive_closed ||
                   audio_get_state(s->media_context)!=AUDIO_STREAMING) {
                    if(held!=AUDIO_OK)body_service_count(t,&t->errors);
                    t->running=0;return held;
                }
            }
        } else if(ready!=AUDIO_E_BUSY) {
            body_service_count(t,&t->errors);t->running=0;return ready;
        }
    }
#endif
    /* The original ingress repeats its STOP/parent/security/sync checks and
     * retains native FIFO custody until the copy callback returns. */
    audio_result r=AUDIO_OK;
#ifdef WS63_AUDIO_PCM_BODY_CONTROL_SERVICE
    /* Mid-control checkpoints may only service an already-held SDU.
     * Do not take additional native FIFO custody or move RX admission phase.
     * due_owned still repeats current parent/STOP/security/radio checks. */
    if(boundary>=2) {
        r=body_control_ready(s);
        if(r==AUDIO_E_BUSY) {
            body_service_count(t,&t->deferred);t->running=0;return AUDIO_OK;
        }
        /* Ready is only permission to run the SAME fresh complete guards.
         * Do not reuse its time/sample as the dispatch or security decision. */
    } else
#endif
        r=ws63_service_channel_poll_rx_entry(s);
    if(r==AUDIO_OK)r=body_dispatch_owned(s,1);
    if(r!=AUDIO_OK)body_service_count(t,&t->errors);
    t->running=0;return r;
}
#endif
audio_result ws63_service_channel_unbind(ws63_service_channel *s)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(!ws63_service_update_quiet(s))return AUDIO_E_BUSY;
#endif
#ifdef WS63_AUDIO_IOB_PARAMETERS
    if(s->parameters.active)return AUDIO_E_BUSY;
#endif
    if(s->working || s->open_control_held || s->rx_drain_held || s->native.polling ||
       (s->native.build.retained && !s->native.native_retired) ||
       s->native.owned || s->tx_open || s->rx.initialized || s->owner->associated || s->owner->queued || s->owner->inflight ||
       ws63_service_tx_quiet(&s->tx_sdus)!=AUDIO_OK)return AUDIO_E_BUSY;
    audio_result r=audio_as_owner_channel_backend(s->owner,s->generation,NULL,NULL);
    if(r==AUDIO_OK) {
        s->bound=0;s->closing=0; /* Detached after real retirement; retain faults. */
    }
    return r;
}
audio_result ws63_service_channel_abort(ws63_service_channel *s,audio_result reason)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(reason>=AUDIO_OK)return AUDIO_E_ARGUMENT;
    return fail(s,reason);
}
