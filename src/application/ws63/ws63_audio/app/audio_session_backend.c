#include "audio_ws63_profile.h"
#include "audio_session_backend.h"
#include "audio_service_session.h"
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
#include "ws63_native_work.h"
#endif
#ifdef WS63_AUDIO_PCM_START_HOLD
#include "ws63_native_deadline.h"
#endif
#ifdef WS63_AUDIO_PCM_RX_TASK_DISPATCH
#include "soc_osal.h"
#endif
extern uint64_t uapi_tcxo_get_us(void);
#ifdef WS63_AUDIO_MEDIA_LOSS_PROBE
#include "audio_media_loss_probe.h"
#endif

static int retry(audio_result r)
{ return r==AUDIO_E_BUSY || r==AUDIO_E_NO_CREDIT || r==AUDIO_E_QUEUE_FULL; }
static void start_count(ws63_start_observation *o,uint32_t *v)
{ if(*v==UINT32_MAX)o->saturated=1;else ++*v; }
static uint64_t start_clock(ws63_start_observation *o)
{
    uint64_t now=uapi_tcxo_get_us();
    if(!now || now<o->clock_us) {
        o->valid=0;start_count(o,&o->clock_errors);
    } else o->clock_us=now;
    return now;
}
static void start_seen(audio_session_backend *b,const audio_session_observation *s,uint64_t now)
{
    ws63_start_observation *o=&b->start_observation;
    if(s->stream_generation!=b->generation)return;
    if((s->streaming&2u) && !o->sink_us)o->sink_us=now;
    if((s->streaming&1u) && !o->source_us)o->source_us=now;
}
audio_result audio_session_backend_start_observe(const audio_session_backend *b,uint32_t generation,
    ws63_start_observation *out)
{
    if(!b || !out || !generation)return AUDIO_E_ARGUMENT;
    if(!b->attached || !b->context)return AUDIO_E_STATE;
    if(generation!=b->start_observation.generation || generation!=audio_backend_generation(b->context) ||
       b->parent_generation!=b->start_observation.parent)return AUDIO_E_STALE;
    *out=b->start_observation;return AUDIO_OK;
}
static __attribute__((noinline)) audio_result fault_at(audio_session_backend *b,audio_result r,uint32_t site)
{
    if(!b->fault) {b->fault=r;b->fault_site=site;}
#ifdef WS63_AUDIO_MEDIA_LOSS_PROBE
    audio_media_loss_probe_report(b->parent_generation,b->generation,b->fault,uapi_tcxo_get_us());
#endif
    audio_service_session_abort_at(b->parent_generation,b->generation,b->fault,b->fault_site);
    (void)audio_backend_fault(b->context,b->fault);return b->fault;
}
#define fault(backend,result) fault_at((backend),(result),__LINE__)
#if defined(WS63_AUDIO_PCM_RX_TASK_DISPATCH) && !defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
static __attribute__((noinline)) void session_rx_task_dispatch(audio_session_backend *b)
{
    if(osal_in_interrupt() || b->rx_task_owner!=osal_get_current_tid() || b->active ||
       audio_get_state(b->context)!=AUDIO_STREAMING)return;
    /* Only steady-state NORMAL poll: preserve parent/security and peer STOP.
     * No active operation can install/submit while the service owns RX. */
    if(audio_session_backend_poll(b)!=AUDIO_OK)return;
    audio_result r=audio_backend_poll_rx(b->context,b->generation);
    if(r!=AUDIO_OK && r!=AUDIO_E_BUSY && r!=AUDIO_E_CONTEXT)(void)fault(b,r);
}
#endif
static void received(void *user,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    audio_session_backend *b=user;
    if(!b->attached || b->released || h.generation!=b->generation ||
       h.generation!=audio_backend_generation(b->context)) { ++b->stale_ingress;return; }
#ifdef WS63_AUDIO_PCM_SECURE
    audio_result security=audio_service_session_security_ready(b->parent_generation);
    if(security!=AUDIO_OK) { (void)fault(b,security);return; }
#endif
#ifdef WS63_AUDIO_MEDIA_LOSS_PROBE
    if(audio_get_state(b->context)==AUDIO_STREAMING &&
       audio_media_loss_probe_drop(b->parent_generation,h.generation,uapi_tcxo_get_us()))return;
#endif
    audio_result r=audio_backend_receive(b->context,h,p,info);
#ifdef WS63_AUDIO_MEDIA_LOSS_PROBE
    if(r==AUDIO_OK && audio_get_state(b->context)==AUDIO_STREAMING)
        audio_media_loss_probe_accepted(b->parent_generation,h.generation,uapi_tcxo_get_us());
#endif
    /* Old generations were rejected above. Queue/late/invalid drops are
     * counted by the core; a wrong stream ID in this generation is a fault. */
    if(r==AUDIO_E_STALE)(void)fault(b,r);
#if defined(WS63_AUDIO_PCM_RX_TASK_DISPATCH) && !defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
    /* Only the steady-state branch of the NORMAL backend poll is eligible:
     * no active control operation may install/submit while the service channel
     * owns its RX callback. It rechecks the same parent/session/security and
     * peer STOP before formal RX. A nested core poll simply leaves the copy
     * for its existing RX phase; neither TX nor a sink is driven here. */
    if(r==AUDIO_OK)session_rx_task_dispatch(b);
#endif
}
static void sent(void *user,audio_stream_handle h,uint32_t ticket,audio_result result)
{
    audio_session_backend *b=user;
    if(!b->attached || b->released || h.generation!=b->generation ||
       h.generation!=audio_backend_generation(b->context)) { ++b->stale_ingress;return; }
    audio_result r=audio_backend_tx_done(b->context,h.generation,ticket,result);
    if(r!=AUDIO_OK)(void)fault(b,r);
}
static void radio_event(void *user,const audio_event *event)
{
    audio_session_backend *b=user;
    if(!b->attached || b->released || event->generation!=b->generation ||
       event->generation!=audio_backend_generation(b->context)) { ++b->stale_ingress;return; }
    if(event->type!=AUDIO_EVENT_SYNC || event->result!=AUDIO_OK ||
       (event->sync!=AUDIO_SYNC_LOST && event->sync!=AUDIO_SYNC_NONE)) { (void)fault(b,AUDIO_E_DATA);return; }
    audio_result r=audio_backend_radio(b->context,event->generation,event->sync==AUDIO_SYNC_LOST);
    /* STOP may have been admitted before a final channel poll. It already
     * suppresses new media; a late radio transition cannot reopen it. */
    if(r!=AUDIO_OK && !(r==AUDIO_E_STATE && audio_get_state(b->context)==AUDIO_STOPPING)) (void)fault(b,r);
}
static __attribute__((noinline)) audio_result bind_media(audio_session_backend *b,const audio_session_observation *s)
{
    (void)s;
    audio_callbacks cb={.event=radio_event,.receive=received,.sent=sent,.user=b};
    return audio_service_session_pcm_bind_context(b->generation,&cb,b->context);
}
audio_result audio_session_backend_attach(audio_session_backend *b,audio_context *ctx,uint8_t role,int initiator)
{
    if(!b || !ctx || role>1 || (initiator!=0 && initiator!=1))return AUDIO_E_ARGUMENT;
    if(b->active || (b->attached && !b->released))return AUDIO_E_BUSY;
    if(audio_get_state(ctx)==AUDIO_FAULTED)return AUDIO_E_STATE;
    audio_session_observation s;audio_result r=audio_service_session_observe(&s);
    if(r!=AUDIO_OK)return r;
    if(s.fault || s.role!=role || s.generation<=b->parent_generation)return AUDIO_E_STALE;
#ifdef WS63_AUDIO_PCM_SECURE
    r=audio_service_session_security_ready(s.generation);if(r!=AUDIO_OK)return r;
#endif
    *b=(audio_session_backend){.context=ctx,.parent_generation=s.generation,.attached=1,.stale_ingress=b->stale_ingress,
#ifdef WS63_AUDIO_PCM_RX_TASK_DISPATCH
        .rx_task_owner=osal_get_current_tid(),
#endif
        .role=role,.initiator=(uint8_t)initiator};return AUDIO_OK;
}
audio_result audio_session_backend_rearm(audio_session_backend *b,uint32_t parent_generation)
{
    if(!b || !parent_generation)return AUDIO_E_ARGUMENT;
    if(!b->attached || !b->context)return AUDIO_E_STATE;
    /* A new DISCOVER on the released parent checks security before reuse.
     * Keep ingress closed if that check faults. Only the latched fault may
     * retire here, still subject to the old parent and all ownership checks. */
    if(b->released && (!b->fault || audio_get_state(b->context)!=AUDIO_FAULTED))
        return AUDIO_E_STATE;
    if(parent_generation!=b->parent_generation)return AUDIO_E_STALE;
    audio_result r=audio_service_session_quiescent(parent_generation);
    if(r!=AUDIO_OK)return r;
    r=audio_backend_rearm(b->context);
    if(r==AUDIO_OK) {
        /* Retain identity, counters and history until a strictly newer parent
         * attaches. Released blocks all old ingress, including before attach. */
        b->released=1;b->active=0;
        /* The old parent is quiescent. Only a new attach can own follow
         * again. Normal RELEASE without fault rearm still keeps follow. */
        b->follow=0;
    }
    return r;
}
audio_result audio_session_backend_request(void *user,audio_operation op,uint32_t gen,uint32_t token,
    const audio_pcm_format *format)
{
    audio_session_backend *b=user;
    if(!b || !gen || !token || !format || op<AUDIO_DISCOVER || op>AUDIO_RELEASE)return AUDIO_E_ARGUMENT;
    if(!b->attached || b->fault)return AUDIO_E_STATE;
    if(b->active)return AUDIO_E_BUSY;
#ifdef WS63_AUDIO_PCM_SECURE
    if(op!=AUDIO_STOP && op!=AUDIO_RELEASE) {
        audio_result security=audio_service_session_security_ready(b->parent_generation);
        if(security!=AUDIO_OK)return fault(b,security);
    }
#endif
    if(b->released) {
        /* Successful RELEASE ended media, not the actual SSAP/parent binding.
         * Reopen only by an explicit new DISCOVER after real resource checks.
         * Fault/rearm keeps b->fault, so it still requires a new parent attach. */
        if(op!=AUDIO_DISCOVER || b->operation!=AUDIO_RELEASE ||
           audio_get_state(b->context)!=AUDIO_DISCONNECTED)return AUDIO_E_STATE;
        audio_result r=audio_service_session_reuse(b->parent_generation);
        if(r!=AUDIO_OK)return r;
    }
    /* DISCOVER carries the engine's initial format, not a negotiated request.
     * Apply radio policy at CONFIGURE; later operations use the accepted
     * format and remain subject to the owner's state/resource checks. */
    if(audio_pcm_validate(format)!=AUDIO_OK ||
       (op==AUDIO_CONFIGURE && audio_ws63_pcm_format_supported(format)!=AUDIO_OK))return AUDIO_E_UNSUPPORTED;
    uint8_t reconfiguring=op==AUDIO_CONFIGURE && audio_get_state(b->context)==AUDIO_READY;
    /* A passive coordinator still follows the peer's normal RELEASE. It must
     * not initiate a competing replacement transaction without an app policy. */
    if(reconfiguring && !b->initiator)return AUDIO_E_UNSUPPORTED;
    uint64_t t=reconfiguring?uapi_tcxo_get_us():0;
#ifdef WS63_AUDIO_PCM_PERIOD_SWITCH
    if(op==AUDIO_CONFIGURE)t=uapi_tcxo_get_us();
    if(op==AUDIO_CONFIGURE && t>UINT64_MAX-(reconfiguring?5000000u:3000000u))return AUDIO_E_RESOURCE;
#else
    if(reconfiguring && t>UINT64_MAX-3000000u)return AUDIO_E_RESOURCE;
#endif
    b->generation=gen;b->token=token;b->operation=op;b->requested_format=*format;
    b->step=0;b->active=1;b->released=0;b->reconfiguring=reconfiguring;
    b->phase_deadline=reconfiguring?t+2000000u:0;
    if(op==AUDIO_START) {
        b->start_observation=(ws63_start_observation){.parent=b->parent_generation,
            .generation=gen,.token=token,.valid=1};
        b->start_observation.request_us=start_clock(&b->start_observation);
#ifdef WS63_AUDIO_PCM_START_HOLD
        audio_start_snapshot snapshot;
        audio_result observed=audio_backend_start_snapshot(b->context,gen,token,&snapshot);
        if(observed!=AUDIO_OK)return fault(b,observed);
        ws63_start_hold_observation *hold=&b->start_observation.hold;
        hold->effective_us=WS63_AUDIO_PCM_START_HOLD_US;hold->deadline_us=snapshot.deadline_us;
        hold->accepted_before=hold->accepted_after=snapshot.accepted;
        hold->delivered_before=hold->delivered_after=snapshot.delivered;
        hold->timer_result=AUDIO_E_UNSUPPORTED;
#endif
    }
#ifdef WS63_AUDIO_PCM_PERIOD_SWITCH
    if(op==AUDIO_CONFIGURE && !reconfiguring)b->phase_deadline=t+1000000u;
#endif
    return AUDIO_OK;
}
static audio_result transmit(void *user,uint32_t gen,uint32_t ticket,const uint8_t *p,
    uint16_t n,uint64_t generated,uint64_t deadline,int known)
{
    audio_session_backend *b=user;
    if(!b || !b->attached || b->released || b->fault || b->active)return AUDIO_E_STATE;
#ifdef WS63_AUDIO_PCM_SECURE
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
    if(known)ws63_native_work_source_preclaim(gen,ticket,WS63_PRECLAIM_SECURITY_ENTER);
#endif
    audio_result security=audio_service_session_security_ready(b->parent_generation);
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
    if(known)ws63_native_work_source_preclaim(gen,ticket,WS63_PRECLAIM_SECURITY_LEAVE);
#endif
    if(security!=AUDIO_OK)return fault(b,security);
#endif
    return known?audio_service_session_pcm_submit_origin(gen,ticket,p,n,generated,deadline):
        audio_service_session_pcm_submit(gen,ticket,p,n,deadline);
}
audio_result audio_session_backend_transmit(void *u,uint32_t gen,uint32_t ticket,const uint8_t *p,uint16_t n,uint64_t deadline)
{ return transmit(u,gen,ticket,p,n,0,deadline,0); }
audio_result audio_session_backend_transmit_origin(void *u,uint32_t gen,uint32_t ticket,const uint8_t *p,uint16_t n,
    uint64_t generated,uint64_t deadline)
{ return transmit(u,gen,ticket,p,n,generated,deadline,1); }
#ifdef WS63_AUDIO_PCM_START_HOLD
__attribute__((noinline))
#endif
static audio_result finish(audio_session_backend *b)
{
    audio_result r=audio_backend_complete(b->context,b->generation,b->token,AUDIO_OK);
    if(r!=AUDIO_OK)return fault(b,r);
    if(b->operation==AUDIO_START) {
        b->start_observation.completed_us=start_clock(&b->start_observation);
        b->start_observation.complete=1;
    }
    b->active=0;if(b->operation==AUDIO_RELEASE)b->released=1;return AUDIO_OK;
}
audio_result audio_session_backend_follow(audio_session_backend *b,int enable)
{
    if(!b || (enable!=0 && enable!=1))return AUDIO_E_ARGUMENT;
    if(!b->attached || b->initiator || b->fault)return AUDIO_E_STATE;
    if(enable && (b->active || b->released))return AUDIO_E_BUSY;
    audio_result r=audio_service_session_follow(b->parent_generation,enable);
    if(r==AUDIO_OK) {
        b->follow=(uint8_t)enable;
        if(!enable) {
            audio_session_observation s;r=audio_service_session_observe(&s);
            if(r!=AUDIO_OK || s.generation!=b->parent_generation || s.fault)
                return fault(b,r!=AUDIO_OK?r:s.fault?s.fault:AUDIO_E_STALE);
        }
    }
    return r;
}
static audio_result release_channel(audio_session_backend *b,const audio_session_observation *s);
audio_result audio_session_backend_peer_format(audio_session_backend *b,audio_pcm_format *out)
{
    if(!b || !out)return AUDIO_E_ARGUMENT;
    if(!b->attached || b->initiator || !b->follow || b->released || b->fault)return AUDIO_E_STATE;
    if(b->active || audio_get_state(b->context)!=AUDIO_DISCOVERED)return AUDIO_E_BUSY;
    audio_session_observation s;audio_result r=audio_service_session_observe(&s);
    if(r!=AUDIO_OK)return r;
    if(s.generation!=b->parent_generation)return AUDIO_E_STALE;
    if(s.fault)return s.fault;
    if(s.follow_epoch || s.pending_opcode || s.configured!=3)return AUDIO_E_BUSY;
    if(audio_ws63_pcm_format_supported(&s.format[0])!=AUDIO_OK ||
       audio_ws63_pcm_format_supported(&s.format[1])!=AUDIO_OK ||
       s.format[0].interval_us!=s.format[1].interval_us || s.format[0].sdu_bytes!=s.format[1].sdu_bytes)
        return AUDIO_E_UNSUPPORTED;
    *out=s.format[0];return AUDIO_OK;
}
static __attribute__((noinline)) audio_result configure_finish(audio_session_backend *b)
{
#ifdef WS63_AUDIO_PCM_PERIOD_SWITCH
    uint64_t t=uapi_tcxo_get_us();
    if(b->step!=3) {
        if(t>UINT64_MAX-2000000u)return AUDIO_E_RESOURCE;
        b->step=3;b->phase_deadline=t+2000000u;
    }
    if(t>=b->phase_deadline)return AUDIO_E_TIMEOUT;
    audio_result r=audio_service_session_parent_align(b->parent_generation,b->token,&b->requested_format);
    if(r!=AUDIO_OK)return r;
#else
    b->step=3; /* response consumed; readback polling must not consume it again */
#endif
#ifdef WS63_AUDIO_PEER_SESSION
    if(b->initiator) {
        audio_result verified=audio_service_session_peer_readback(b->parent_generation,b->generation,
            b->token,&b->requested_format);
        if(verified!=AUDIO_OK)return verified;
    }
#endif
    return finish(b);
}
static audio_result configure(audio_session_backend *b,const audio_session_observation *s)
{
#ifdef WS63_AUDIO_PCM_PERIOD_SWITCH
    if(uapi_tcxo_get_us()>=b->phase_deadline)return AUDIO_E_TIMEOUT;
#endif
    if(b->step==3)return configure_finish(b); /* consumed response; poll same native/readback transaction */
    if(b->reconfiguring) {
        uint64_t t=uapi_tcxo_get_us();
        if(t>=b->phase_deadline)return AUDIO_E_TIMEOUT;
        if(b->reconfiguring==1) {
            audio_result r=release_channel(b,s);if(r!=AUDIO_OK)return r;
            r=audio_service_session_reuse(b->parent_generation);if(r!=AUDIO_OK)return r;
            b->step=0;b->reconfiguring=2;b->phase_deadline=t+1000000u;
            return AUDIO_E_BUSY; /* refresh actual AP/retirement observation */
        }
    }
    audio_result r;
#ifdef WS63_AUDIO_PEER_SESSION
    if(b->initiator && !b->step) {
        r=audio_service_session_peer_prepare(b->parent_generation,b->generation,b->token,&b->requested_format);
        if(r!=AUDIO_OK)return r;
    }
#endif
    r=bind_media(b,s);if(r!=AUDIO_OK)return r;
    if(!b->initiator) {
        if(s->configured!=3)return AUDIO_E_BUSY;
        for(unsigned i=0;i<2;i++)if(audio_pcm_validate(&s->format[i])!=AUDIO_OK ||
            s->format[i].interval_us!=b->requested_format.interval_us ||
            s->format[i].sdu_bytes!=b->requested_format.sdu_bytes)return AUDIO_E_UNSUPPORTED;
        return configure_finish(b);
    }
    if(!b->step) {
        r=audio_service_session_configure(1,&b->requested_format);if(r!=AUDIO_OK)return r;
        b->step=1;
    }
    if(b->step==1) {
        r=audio_service_session_configure(0,&b->requested_format);if(r!=AUDIO_OK)return r;
        b->step=2;return AUDIO_E_BUSY;
    }
    r=audio_service_session_remote_result();if(r!=AUDIO_OK)return r;
    /* A successful response cannot substitute for the local owner's actual
     * committed settings. Both APs must match the accepted request. */
    if(s->configured!=3)return AUDIO_E_DATA;
    for(unsigned i=0;i<2;i++)if(audio_pcm_validate(&s->format[i])!=AUDIO_OK ||
        s->format[i].interval_us!=b->requested_format.interval_us ||
        s->format[i].sdu_bytes!=b->requested_format.sdu_bytes)return AUDIO_E_DATA;
    return configure_finish(b);
}
static audio_result enable(audio_session_backend *b,const audio_session_observation *s)
{
    if(!b->initiator)return s->ready && s->associated==3?finish(b):AUDIO_E_BUSY;
    audio_result r;
    if(!b->step) {
        if(b->role) { r=audio_service_session_local(AUDIO_AS_OPEN);if(r!=AUDIO_OK)return r; }
        b->step=1;
    }
    if(b->step==1) {
        r=audio_service_session_remote(AUDIO_AS_OPEN);if(r!=AUDIO_OK)return r;
        b->step=2;return AUDIO_E_BUSY;
    }
    if(b->step==2) {
        r=audio_service_session_remote_result();if(r!=AUDIO_OK)return r;
        if(!b->role) { r=audio_service_session_local(AUDIO_AS_OPEN);if(r!=AUDIO_OK)return r; }
        b->step=3;return AUDIO_E_BUSY;
    }
    return s->ready && s->associated==3?finish(b):AUDIO_E_BUSY;
}
#ifdef WS63_AUDIO_PCM_START_HOLD
/* Called only AFTER the ordinary real readiness/security checks. Absolute
 * first-ready gate; never extends the public deadline or replays a response. */
static __attribute__((noinline)) audio_result start_hold_gate(audio_session_backend *b)
{
    ws63_start_observation *o=&b->start_observation;
    ws63_start_hold_observation *h=&o->hold;
    uint64_t now=start_clock(o);
    if(!now || !o->valid || o->clock_errors)return AUDIO_E_DATA;
    if(!h->ready_us) {
        if(now>UINT64_MAX-h->effective_us)return AUDIO_E_RESOURCE;
        h->ready_us=now;h->until_us=now+h->effective_us;
    }
    audio_start_snapshot snapshot;
    audio_result r=audio_backend_start_snapshot(b->context,b->generation,b->token,&snapshot);
    if(r!=AUDIO_OK)return r;
    if(snapshot.deadline_us!=h->deadline_us)return AUDIO_E_STALE;
    if(now>=snapshot.deadline_us)return AUDIO_E_TIMEOUT;
    h->accepted_after=snapshot.accepted;h->delivered_after=snapshot.delivered;
    if(snapshot.have_queued && !h->have_pending) {
        h->have_pending=1;h->first_pending_sequence=snapshot.first_sequence;
    }
    if(now<h->until_us) {
        if(h->polls==UINT32_MAX)return AUDIO_E_RESOURCE;
        ++h->polls;return AUDIO_E_BUSY;
    }
    if(h->effective_us) {
        ws63_deadline_fire timer;
        h->timer_result=ws63_native_deadline_fire_read(&timer);
        if(h->timer_result==AUDIO_OK) {
            h->timer_generation=timer.generation;h->fire_generation=timer.fire_generation;
            h->fire_token=timer.fire_token;h->fire_due_us=timer.fire_due_us;h->fire_us=timer.fire_us;
        }
    }
    return AUDIO_OK;
}
#endif
#ifdef WS63_AUDIO_PCM_START_HOLD
__attribute__((noinline))
#endif
static audio_result start(audio_session_backend *b,const audio_session_observation *s)
{
    ws63_start_observation *o=&b->start_observation;
    uint64_t now=start_clock(o);
    unsigned step=b->step<2?b->step:2;
    if(o->last_poll_us && now>=o->last_poll_us && now-o->last_poll_us>o->gap_us[step])
        o->gap_us[step]=now-o->last_poll_us;
    if(!o->first_poll_us)o->first_poll_us=now;
    o->last_poll_us=now;start_count(o,&o->polls[step]);start_seen(b,s,now);
#ifdef WS63_AUDIO_QUERY_MEDIA
    /* G starts our sink first. Do not issue the reverse method until the
     * channel has committed that real request and its deferred reply. Keep
     * the public START token/deadline while waiting; a STOP or RELEASE must
     * not reactivate the source via a late method result. */
    if(s->generation!=b->parent_generation)return AUDIO_E_STALE;
#ifndef WS63_AUDIO_QUERY_RESTART
    if(s->stream_generation!=b->generation)return AUDIO_E_STALE;
#endif
    if(b->initiator || b->role!=1 || s->role!=1 || s->follow_epoch)
        return AUDIO_E_STATE;
    audio_start_snapshot pending;
    audio_result snapshot=audio_backend_start_snapshot(b->context,b->generation,b->token,&pending);
    if(snapshot!=AUDIO_OK)return snapshot;
    if(!now || now>=pending.deadline_us)return AUDIO_E_TIMEOUT;
#ifdef WS63_AUDIO_QUERY_RESTART
    if(s->stream_generation!=b->generation) {
        /* A single, exact successor is admissible only behind the real
         * retained STOP response. The service verifies that ownership. */
        if(b->step || !s->stream_generation || b->generation!=s->stream_generation+1u ||
           !s->ready || s->associated!=3 || s->streaming || s->pending_opcode || s->peer_release)
            return AUDIO_E_STALE;
        audio_result rebound=bind_media(b,s);
        return rebound==AUDIO_OK?AUDIO_E_BUSY:rebound; /* refresh before accepting the reciprocal START */
    }
#endif
    /* While waiting for the first inbound START we own only a public
     * request. Do not rebind a closing channel or send a reverse method.
     * The existing passive RELEASE path still waits for real retirement. */
    if(!b->step && !s->streaming && s->peer_release) {
        audio_result cancelled=audio_backend_complete(b->context,b->generation,b->token,AUDIO_E_CANCELLED);
        if(cancelled==AUDIO_OK)b->active=0;
        return cancelled;
    }
    if(!s->ready || s->associated!=3 || (s->pending_opcode && s->pending_opcode!=AUDIO_AS_START))
        return AUDIO_E_STATE;
#endif
    audio_result r=bind_media(b,s);if(r!=AUDIO_OK)return r;
#ifdef WS63_AUDIO_QUERY_MEDIA
    if(!b->step && (s->pending_opcode || !s->streaming))return AUDIO_E_BUSY;
    if(b->step<=1 && (s->pending_opcode || s->streaming!=2 || s->completed_result!=AUDIO_OK))
        return AUDIO_E_STATE;
#endif
    if(!b->step) {
        r=audio_service_session_remote(AUDIO_AS_START);if(r!=AUDIO_OK)return r;
        now=start_clock(o);if(!o->request_first_us)o->request_first_us=now;
        o->request_last_us=now;start_count(o,&o->attempts);
        b->step=1;return AUDIO_E_BUSY;
    }
    audio_session_observation committed;
    if(b->step==1) {
        r=audio_service_session_remote_result();
        if(r==AUDIO_E_STATE) {
            o->reject_last_us=start_clock(o);start_count(o,&o->rejections);
            ++b->start_rejections;
#ifdef WS63_AUDIO_QUERY_MEDIA
            return r; /* one reciprocal START per authenticated attempt */
#else
            b->step=0;return AUDIO_E_BUSY;
#endif
        }
        if(r!=AUDIO_OK)return r;
        o->response_us=start_clock(o);b->step=2;
        /* remote_result commits source_start. The observation at poll entry
         * predates that side effect. Re-read the real owner, rather than force
         * an otherwise unnecessary full Host turn or invent streaming bits. */
        r=audio_service_session_observe(&committed);if(r!=AUDIO_OK)return r;
        s=&committed;start_seen(b,s,start_clock(o));
    }
    if(s->generation!=b->parent_generation || s->stream_generation!=b->generation)return AUDIO_E_STALE;
    if(s->fault)return s->fault;
    if(!s->ready || s->associated!=3 || s->streaming!=3 || s->pending_opcode || s->follow_epoch)
        return AUDIO_E_BUSY;
#ifdef WS63_AUDIO_PCM_SECURE
    r=audio_service_session_security_ready(b->parent_generation);if(r!=AUDIO_OK)return r;
#endif
#ifdef WS63_AUDIO_PCM_START_HOLD
    r=start_hold_gate(b);if(r!=AUDIO_OK)return r;
#endif
    return finish(b);
}
static audio_result stop(audio_session_backend *b,const audio_session_observation *s)
{
    if(!s->ready || s->associated!=3)return AUDIO_E_STATE;
    audio_result r;
    if(!b->step) {
        if(s->pending_opcode==AUDIO_AS_STOP) { b->step=4;return AUDIO_E_BUSY; }
        if(!s->streaming && !s->pending_opcode && s->ready)return finish(b);
        b->epoch=s->completed_epoch;
        r=audio_service_session_local(AUDIO_AS_STOP);if(r!=AUDIO_OK)return r;
        b->step=1;return AUDIO_E_BUSY;
    }
    if(b->step==1 || b->step==4) {
        if(s->pending_opcode || s->streaming)return AUDIO_E_BUSY;
        if(s->completed_result!=AUDIO_OK)return s->completed_result;
        if(b->step==4)return finish(b); /* actual peer-owned STOP */
        if(s->completed_epoch<=b->epoch)return AUDIO_E_BUSY;
        b->step=2;
    }
    if(b->step==2) {
        r=audio_service_session_remote(AUDIO_AS_STOP);if(r!=AUDIO_OK)return r;
        b->step=3;return AUDIO_E_BUSY;
    }
    r=audio_service_session_remote_result();return r==AUDIO_OK?finish(b):r;
}
static audio_result release_channel(audio_session_backend *b,const audio_session_observation *s)
{
    audio_result r;
    if(!b->step && s->associated) {
        r=audio_service_session_remote(AUDIO_AS_RELEASE);if(r!=AUDIO_OK)return r;
        b->step=1;return AUDIO_E_BUSY;
    }
    if(b->step==1) {
        r=audio_service_session_remote_result();if(r!=AUDIO_OK)return r;
        b->step=2;
    }
    if(!s->associated && !s->pending_opcode) {
        if(s->configured) { r=audio_service_session_local(AUDIO_AS_RELEASE);if(r!=AUDIO_OK)return r; }
        return AUDIO_OK;
    }
    return AUDIO_E_BUSY; /* actual native retirement, not the method response */
}
static audio_result release(audio_session_backend *b,const audio_session_observation *s)
{
    audio_result r=release_channel(b,s);return r==AUDIO_OK?finish(b):r;
}
audio_result audio_session_backend_poll(audio_session_backend *b)
{
    if(!b || !b->attached)return AUDIO_OK;
    const int released=b->released && !b->follow;
    const audio_state poll_state=audio_get_state(b->context);
    /* RELEASE may finish before the core checks its deadline. A subsequent
     * DISCOVER can also expire before its first dispatch. Report either
     * fault once to the same owner. Keep a rearmed old parent silent. */
    if(released && poll_state!=AUDIO_FAULTED)return AUDIO_OK;
    if(b->fault) {
        if(!released)audio_service_session_abort(b->fault);
        return b->fault;
    }
    audio_session_observation s;
    if(poll_state==AUDIO_FAULTED) {
        audio_result reason=audio_backend_failure(b->context);
        if(reason==AUDIO_OK)reason=AUDIO_E_STATE;
        if(released && (audio_service_session_observe(&s)!=AUDIO_OK || s.generation!=b->parent_generation)) {
            /* abort_at also cleans the current owner, even for stale metadata. */
            b->fault=reason;b->fault_site=__LINE__;
            return reason;
        }
        return fault(b,reason);
    }
    audio_result r=audio_service_session_observe(&s);
    if(r!=AUDIO_OK || s.generation!=b->parent_generation)return fault(b,r!=AUDIO_OK?r:AUDIO_E_STALE);
    if(s.fault)return fault(b,s.fault);
#ifdef WS63_AUDIO_PCM_SECURE
    /* Continue actual STOP/RELEASE and completion retirement after security
     * loss. During active media or setup, fail before the public core can
     * dispatch previously queued RX. No runtime conversion to plaintext. */
    audio_state security_state=audio_get_state(b->context);
    if(security_state!=AUDIO_STOPPING &&
       (security_state==AUDIO_STREAMING || security_state==AUDIO_RECOVERING ||
        (b->active && b->operation<=AUDIO_START))) {
        r=audio_service_session_security_ready(b->parent_generation);
        if(r!=AUDIO_OK)return fault(b,r);
    }
#endif
    if(b->follow && s.follow_epoch) {
        audio_state state=audio_get_state(b->context);
        if(b->released) {
            /* RELEASE completion is queued: wait until core has drained its
             * own pools/callbacks and actually reached DISCONNECTED. */
            if(state!=AUDIO_DISCONNECTED)return AUDIO_OK;
            r=audio_request(b->context,AUDIO_DISCOVER,NULL);
            return r==AUDIO_OK || retry(r)?r:fault(b,r);
        }
        if(state==AUDIO_DISCOVERED) {
            /* Bind the fresh public generation while the successful RELEASE
             * response is still held. A peer may CONFIGURE/OPEN immediately
             * after that response; it must not inherit old media callbacks. */
            r=bind_media(b,&s);
            if(r!=AUDIO_OK)return retry(r)?r:fault(b,r);
            r=audio_service_session_follow_ready(b->parent_generation,s.follow_epoch);
            if(r!=AUDIO_OK)return retry(r)?r:fault(b,r);
        }
    }
    if(b->released)return AUDIO_OK;
    if(!b->active) {
        audio_state state=audio_get_state(b->context);
        if(state==AUDIO_STREAMING && (s.pending_opcode==AUDIO_AS_STOP || !s.streaming))
            return audio_request(b->context,AUDIO_STOP,NULL);
        if(state==AUDIO_READY && s.retired)return audio_request(b->context,AUDIO_RELEASE,NULL);
        return AUDIO_OK;
    }
    switch(b->operation) {
    case AUDIO_DISCOVER:r=finish(b);break; /* actual discovery established attach */
    case AUDIO_CONFIGURE:r=configure(b,&s);break;
    case AUDIO_ENABLE:r=enable(b,&s);break;
    case AUDIO_START:r=start(b,&s);break;
    case AUDIO_STOP:r=stop(b,&s);break;
    case AUDIO_RELEASE:r=release(b,&s);break;
    default:r=AUDIO_E_ARGUMENT;break;
    }
    return r==AUDIO_OK || retry(r)?r:fault(b,r);
}
