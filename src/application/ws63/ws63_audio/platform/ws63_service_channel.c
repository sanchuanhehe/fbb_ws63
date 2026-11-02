#include "ws63_service_channel.h"
#define OPEN_STR_(v) #v
#define OPEN_STR(v) OPEN_STR_(v)
const char *ws63_service_channel_open_profile(void)
{ return "iob_open_lead_events=" OPEN_STR(WS63_AUDIO_IOB_OPEN_LEAD_EVENTS); }

#include "ws63_native_tx.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <string.h>
static uint64_t clock_us(void *u) { (void)u;return uapi_tcxo_get_us(); }
static int context(const ws63_service_channel *s)
{ return s && s->bound && !osal_in_interrupt() && s->task==osal_get_current_tid(); }
static audio_result single_profile(const audio_as_configuration *a)
{
    const audio_as_sle_qos *q=&a->qos;
    if(a->present!=7 || audio_pcm_validate(&a->format)!=AUDIO_OK || a->format.interval_us!=10000 ||
       a->format.sdu_bytes!=320 || q->maximum_sdu!=320 || q->interval_us!=10000 ||
       q->adaptation || q->retransmissions || q->transport_ms!=20 || q->buffer_ms!=60 ||
       !q->set_id || !q->group_id)return AUDIO_E_UNSUPPORTED;
    return AUDIO_OK;
}
static int same_group(const audio_as_configuration *a,const audio_as_configuration *b)
{ return a->qos.set_id==b->qos.set_id && a->qos.group_id==b->qos.group_id; }
static audio_result profile(const audio_as_configuration ap[2])
{
    return single_profile(&ap[0])==AUDIO_OK && single_profile(&ap[1])==AUDIO_OK &&
        same_group(&ap[0],&ap[1])?AUDIO_OK:AUDIO_E_UNSUPPORTED;
}
static void configure_admit(void *user,uint8_t ap,const audio_as_configuration *candidate,
    const audio_as_configuration *other,audio_as_outcome *out)
{
    ws63_service_channel *s=user;
    /* Static format/pair checks, shared with OPEN. Never treat a transient
     * parent window/queue/resource shortage as unsupported configuration. */
    if(!context(s) || ap<1 || ap>2) { *out=(audio_as_outcome){.code=12};return; }
    if(single_profile(candidate)!=AUDIO_OK ||
       (other->present==AUDIO_AS_CONFIGURED && !same_group(candidate,other)))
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
        return profile(r->ap);
    }
    return r->opcode==AUDIO_AS_RELEASE && s->ready?AUDIO_OK:AUDIO_E_STATE;
}
static audio_result radio_poll(ws63_service_channel *s);
static audio_result fail(ws63_service_channel *s,audio_result r);
static void rx(const ws63_native_rx *r,void *user)
{
    ws63_service_channel *s=user;
    if(!context(s))return; /* No unsafe write from a foreign context. */
    ++s->rx_seen;
    if(r->generation!=s->generation || r->handle!=s->native.handle) { ++s->rx_foreign;return; }
    if(s->fault || s->closing) { ++s->rx_faulted;return; }
    if(((s->owner->queued || s->owner->inflight) && s->owner->request.opcode==AUDIO_AS_STOP &&
        (s->owner->request.mask&2u)) || (s->rx_epoch && !s->receiving)) { ++s->rx_stopped;return; }
    if(!s->media_enabled || !s->receiving) { ++s->prestart_rx;return; }
    if(radio_poll(s)!=AUDIO_OK || s->radio_lost) { ++s->rx_sync_dropped;return; }
    if(r->stream_epoch!=s->rx_epoch) { ++s->stale_media_rx;return; }
    if(!r->metadata_valid || !(r->status&0x8000u) || (r->status&0x3b3fu)) { ++s->invalid_media_rx;return; }
    uint64_t now=uapi_tcxo_get_us();
    if(now>UINT64_MAX-20000u || r->native_base>UINT64_MAX-31u) { ++s->invalid_media_rx;return; }
    /* Air metadata only, never a sequence or private header read from PCM. */
    audio_result result=audio_periodic_push(&s->rx,s->stream_generation,
        r->native_base+((r->air_control>>3)&31u),r->payload,r->length,now,now+20000u);
    if(result!=AUDIO_OK)++s->rx_push_failed;else ++s->rx_pushed;
}
/* Called only by the serialized Host owner. Archive exactly after successful
 * stop: callback borrowers must have returned and partial slots been cancelled.
 * The next init may clear per-epoch statistics, never these lifetime totals. */
static audio_result rx_stop(ws63_service_channel *s)
{
    audio_result r=audio_periodic_stop(&s->rx);
    if(r!=AUDIO_OK)return r;
    if(s->rx_epoch_active) {
#define ACCUMULATE(k) s->rx_totals.k+=s->rx.stats.k
        ACCUMULATE(accepted);ACCUMULATE(delivered);ACCUMULATE(duplicates);
        ACCUMULATE(stale);ACCUMULATE(invalid);ACCUMULATE(expired);
        ACCUMULATE(overflow);ACCUMULATE(cancelled);
#undef ACCUMULATE
        if(s->rx.stats.high_water>s->rx_totals.high_water)
            s->rx_totals.high_water=s->rx.stats.high_water;
        ++s->rx_totals.epochs;s->rx_epoch_active=0;
    }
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
        r=audio_periodic_init(&s->rx,(audio_stream_handle){s->stream_generation,2},320,327,&s->callbacks);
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
static audio_result fail(ws63_service_channel *s,audio_result r)
{
    if(s->fault==AUDIO_OK)s->fault=r;
    if(s->working)(void)audio_as_owner_channel_fault(s->owner,s->generation,s->work.epoch,s->fault);
    s->ready=0;s->closing=1;s->receiving=s->transmitting=0;
    /* A transmitted/received indication may have made the peer own an event.
     * Parent teardown is required, including before local construction. */
    s->needs_parent_close=1;
    return s->fault;
}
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
    *s=(ws63_service_channel){.owner=owner,.callbacks=*cb,.task=osal_get_current_tid(),
        .generation=owner->generation,.acb=acb,.role=role,.logical_id=id,.bound=1,.io_registered=1};
    audio_result r=audio_as_owner_channel_backend(owner,s->generation,admit,s);
    if(r!=AUDIO_OK) { s->bound=0;return r; }
    owner->configure=configure_admit;owner->clock_us=clock_us;return AUDIO_OK;
}
audio_result ws63_service_channel_media(ws63_service_channel *s,uint32_t generation,const audio_callbacks *cb)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(!generation || !cb || !cb->receive || !cb->sent)return AUDIO_E_ARGUMENT;
    if(s->fault || s->closing)return AUDIO_E_STATE;
    if(s->working || s->receiving || s->transmitting)return AUDIO_E_BUSY;
    if(generation<=s->stream_generation)return AUDIO_E_STALE;
    /* Rebinding changes the generation used by TX callbacks. A DONE node is
     * still owned until Host take, even when the radio no longer references it. */
    if(s->rx.busy || s->rx.stats.used)return AUDIO_E_BUSY;
    if(s->tx_open) {
        audio_result quiet=ws63_native_tx_quiescent(s->native.handle,s->generation);
        if(quiet!=AUDIO_OK)return quiet;
    }
    audio_result r=audio_as_owner_media_backend(s->owner,s->generation,1);
    if(r!=AUDIO_OK)return r;
    s->callbacks=*cb;s->stream_generation=generation;s->media_enabled=1;return AUDIO_OK;
}
audio_result ws63_service_channel_source_start(ws63_service_channel *s,uint32_t generation)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(generation!=s->stream_generation)return AUDIO_E_STALE;
    if(!s->media_enabled || !s->ready || s->fault || s->closing || s->transmitting ||
       generation<=s->tx_started_generation)return AUDIO_E_STATE;
    if(s->working || s->owner->queued || s->owner->inflight)return AUDIO_E_BUSY;
    audio_result r=ws63_native_tx_resume(s->native.handle,s->generation);
    if(r!=AUDIO_OK)return r;
    r=audio_as_owner_source_started(s->owner,s->generation);
    if(r!=AUDIO_OK) { (void)ws63_native_tx_pause(s->native.handle,s->generation);return r; }
    s->transmitting=1;s->tx_started_generation=generation;s->tx_startup_count=0;
    memset(s->tx_startup,0,sizeof(s->tx_startup));return AUDIO_OK;
}
audio_result ws63_service_channel_submit(ws63_service_channel *s,uint32_t generation,uint32_t ticket,
    const uint8_t *p,uint16_t n,uint64_t deadline)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(generation!=s->stream_generation)return AUDIO_E_STALE;
    if(!s->ready || !s->transmitting || s->fault || s->closing || s->working || s->owner->queued)return AUDIO_E_STATE;
    if(n!=320)return AUDIO_E_ARGUMENT;
    return ws63_native_tx_submit(s->native.handle,s->generation,ticket,p,n,deadline);
}
static audio_result tx_completions(ws63_service_channel *s)
{
    if(!s->tx_open)return AUDIO_OK;
    for(unsigned i=0;i<WS63_TX_CREDITS;i++) {
        ws63_native_tx_result result;audio_result r=ws63_native_tx_take(s->native.handle,s->generation,&result);
        if(r==AUDIO_E_BUSY)break;
        if(r!=AUDIO_OK)return fail(s,r);
        if(s->tx_started_generation && s->tx_startup_count<4)
            s->tx_startup[s->tx_startup_count++]=result;
        if(s->media_enabled)s->callbacks.sent(s->callbacks.user,
            (audio_stream_handle){s->stream_generation,1},result.ticket,result.result);
    }
    return AUDIO_OK;
}
static void proposal(const ws63_service_channel *s,const ws63_iob_parent *p,audio_iob_wire *w)
{
    const audio_as_configuration *a=s->work.ap;memset(w,0,sizeof(*w));
    w->set_id=a[0].qos.set_id;w->group_id=a[0].qos.group_id;
    w->instant=(p->reference.remote_tick+(uint32_t)WS63_AUDIO_IOB_OPEN_LEAD_EVENTS*p->reference.interval_ticks+20u)&AUDIO_RADIO_MASK;
    w->group_interval=a[0].qos.interval_us/125u;w->event_interval=46;w->events=1;
    w->intra_us=w->inter_us=125;w->slot=4;w->receiver_order=1;
    w->first_id=w->second_id=s->logical_id;w->first_pilot=w->second_pilot=3;
    unsigned first=s->role?1u:0u,second=1u-first;
    w->first_sdu=a[first].qos.maximum_sdu;w->second_sdu=a[second].qos.maximum_sdu;
    w->first_period_us=a[first].qos.interval_us;w->second_period_us=a[second].qos.interval_us;
    w->first_pdu=w->first_sdu+7u;w->second_pdu=w->second_sdu+7u;
    w->first_max_time=w->second_max_time=23;w->first_new_packets=w->second_new_packets=1;
    w->first_flush=w->second_flush=1;w->first_crc=w->second_crc=0x555555;
    w->first_feedback=26;w->second_feedback=7;
}
static __attribute__((noinline)) int peer_profile(const ws63_service_channel *s,const audio_iob_wire *w)
{
    /* Compare serialized fields, not C padding. T accepts G's actual future
     * instant and logical identifier; all admitted QoS/radio fields must match. */
    ws63_iob_parent p={0};audio_iob_wire expected;proposal(s,&p,&expected);
    expected.instant=w->instant;expected.first_id=expected.second_id=w->first_id;
    uint8_t a[56],b[56];size_t na=0,nb=0;
    return w->first_id && audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,w,a,sizeof(a),&na)==AUDIO_OK &&
        audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&expected,b,sizeof(b),&nb)==AUDIO_OK && na==nb && !memcmp(a,b,na);
}
audio_result ws63_service_channel_event(ws63_service_channel *s,uint32_t gen,ws63_llcp_event event,
    uint16_t opcode,const audio_iob_wire *w,audio_result result)
{
    if(!context(s))return AUDIO_E_CONTEXT;
    if(gen!=s->generation)return AUDIO_E_STALE;
    if(result!=AUDIO_OK)return fail(s,result);
    if(event==WS63_LLCP_TX_ACK && s->reject_pending && s->reject_sent && !s->reject_acked && opcode==3) {
        s->reject_acked=1;return AUDIO_OK;
    }
    if(event==WS63_LLCP_TX_ACK && !s->role && s->sent && !s->acked && opcode==AUDIO_IOB_ESTABLISH) {
        s->acked=1;
        if(s->open_timing.epoch==s->work.epoch && !(s->open_timing.seen&4u)) {
            s->open_timing.accepted=uapi_tcxo_get_us();s->open_timing.seen|=4u;
        }
        return AUDIO_OK;
    }
    if(event==WS63_LLCP_RX && s->role && w && opcode==AUDIO_IOB_ESTABLISH && !s->received &&
       ((s->working && s->work.opcode==AUDIO_AS_OPEN) || (s->owner->queued && s->owner->request.opcode==AUDIO_AS_OPEN))) {
        s->wire=*w;s->received=1;
        if((!s->open_timing.epoch || s->open_timing.epoch==s->work.epoch) && !(s->open_timing.seen&4u)) {
            s->open_timing.accepted=uapi_tcxo_get_us();s->open_timing.instant=w->instant;
            s->open_timing.seen|=4u;
        }
        return AUDIO_OK;
    }
    return fail(s,AUDIO_E_DATA);
}
static audio_result retire(ws63_service_channel *s)
{
    /* Unsupported establishment gets a real standard rejection before parent
     * teardown. Its native packet remains owned until actual ACK or destruction;
     * submission is never treated as completion. Deadline is the original work
     * deadline, so NO_CREDIT cannot extend cancellation indefinitely. */
    if(s->reject_pending && !s->needs_parent_close &&
       ws63_native_llcp_parent_alive(s->acb,s->generation)) {
        if(!s->reject_sent) {
            audio_result r=ws63_native_llcp_reject(s->acb,AUDIO_IOB_ESTABLISH,14);
            if(r==AUDIO_E_BUSY || r==AUDIO_E_NO_CREDIT)return AUDIO_E_BUSY;
            if(r!=AUDIO_OK)return fail(s,r);
            s->reject_sent=1;
        }
        if(!s->reject_acked)return AUDIO_E_BUSY;
        /* G may already have constructed after its indication was link-ACKed.
         * Parent destruction is still required to prove peer retirement. */
        s->needs_parent_close=1;
    }
    if(s->native.state!=WS63_CHANNEL_EMPTY) {
        if(s->native.state!=WS63_CHANNEL_CLOSED && !s->native.stop_requested && s->closing)
            (void)ws63_native_channel_close(&s->native,s->native.epoch,0x16,s->fault==AUDIO_OK);
        audio_result r=ws63_native_channel_poll(&s->native);
        if(r!=AUDIO_OK && r!=AUDIO_E_BUSY && !s->fault)(void)fail(s,r);
        if(s->native.needs_parent_close)s->needs_parent_close=1;
    }
    if(s->native.native_retired && s->tx_open) {
        audio_result completed=tx_completions(s);if(completed!=AUDIO_OK)return completed;
        ws63_native_tx_stats_get(&s->tx_final);
        audio_result r=ws63_native_tx_close(s->native.handle,s->generation);
        if(r==AUDIO_E_BUSY)return AUDIO_E_BUSY;
        if(r!=AUDIO_OK)return fail(s,r);
        s->tx_open=0;s->tx_final_valid=1;
    }
    if(s->native.native_retired && s->rx.initialized) {
        audio_result r=rx_stop(s);if(r!=AUDIO_OK)return fail(s,r);
    }
    if(s->native.state!=WS63_CHANNEL_EMPTY)(void)ws63_native_channel_poll(&s->native);
    if(s->native.owned || s->tx_open || s->rx.initialized)return AUDIO_E_BUSY;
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

    proposal(s,p,&s->wire);ws63_native_iob_start_plan plan;
    r=ws63_native_iob_translate(&s->wire,p,now,&plan);
    if(r==AUDIO_E_BUSY)return r;
    if(r!=AUDIO_OK)return fail(s,r);
    r=ws63_native_llcp_send(s->acb,AUDIO_IOB_ESTABLISH,&s->wire);
    if(r==AUDIO_E_BUSY || r==AUDIO_E_NO_CREDIT)return AUDIO_E_BUSY;
    if(r!=AUDIO_OK)return fail(s,r);
    s->sent=1;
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
        r=audio_periodic_init(&s->rx,(audio_stream_handle){s->stream_generation,2},320,327,&s->callbacks);
        if(r!=AUDIO_OK)return fail(s,r);
        ws63_iob_sync_status status;
        r=ws63_native_iob_sync_status(s->native.handle,s->generation,&status);
        if(r!=AUDIO_OK)return fail(s,r);
        s->radio_losses=status.losses;s->radio_recovered=status.recovered;s->radio_lost=0;
        s->rx_epoch_active=1;s->receiving=1;
    } else {
        if(s->work.mask&2u) {
            s->receiving=0;
            if(s->rx.initialized && rx_stop(s)!=AUDIO_OK)return fail(s,AUDIO_E_BUSY);
        }
        if(s->work.mask&1u) {
            s->transmitting=0;r=ws63_native_tx_pause(s->native.handle,s->generation);
            if(r!=AUDIO_OK)return fail(s,r);
            r=tx_completions(s);if(r!=AUDIO_OK)return r;
            r=ws63_native_tx_quiescent(s->native.handle,s->generation);
            if(r==AUDIO_E_BUSY)return r;
            if(r!=AUDIO_OK)return fail(s,r);
        }
    }
    r=audio_as_owner_channel_finish(s->owner,s->generation,s->work.epoch,AUDIO_OK);
    if(r!=AUDIO_OK)return fail(s,r);
    if(s->work.opcode==AUDIO_AS_START)s->rx_started_generation=s->stream_generation;
    s->working=0;return AUDIO_OK;
    }
static __attribute__((noinline)) audio_result work_open(ws63_service_channel *s,uint64_t now)
{
    ws63_iob_parent p;audio_result r=ws63_native_llcp_parent(s->acb,s->generation,&p);
    if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE)return AUDIO_E_BUSY;
    if(r!=AUDIO_OK || p.reference.role!=s->role)return fail(s,r!=AUDIO_OK?r:AUDIO_E_STALE);
    if(!s->role && !s->sent) {
        r=send_proposal(s,&p,now);if(r!=AUDIO_OK)return r;
    }
    if(s->role?!s->received:!s->acked)return AUDIO_E_BUSY;
    if(s->native.state==WS63_CHANNEL_EMPTY || s->native.state==WS63_CHANNEL_CLOSED) {
        if(!peer_profile(s,&s->wire)) {
            if(!s->role)return fail(s,AUDIO_E_UNSUPPORTED);
            s->fault=AUDIO_E_UNSUPPORTED;s->closing=1;s->reject_pending=1;
            (void)audio_as_owner_channel_fault(s->owner,s->generation,s->work.epoch,s->fault);
            return retire(s);
        }
        r=ws63_native_channel_open(&s->native,s->work.epoch,&s->wire,&p);
        if(r==AUDIO_E_BUSY)return r;
        if(r!=AUDIO_OK)return fail(s,r);
    }
    r=ws63_native_channel_poll(&s->native);
    if(r!=AUDIO_OK && r!=AUDIO_E_BUSY)return fail(s,r);
    if(s->native.owned && s->open_timing.epoch==s->work.epoch && !(s->open_timing.seen&8u)) {
        s->open_timing.constructed=uapi_tcxo_get_us();s->open_timing.seen|=8u;
    }
    if(s->native.state!=WS63_CHANNEL_LINK_READY)return AUDIO_E_BUSY;
    if(s->open_timing.epoch==s->work.epoch && !(s->open_timing.seen&16u)) {
        s->open_timing.ready=uapi_tcxo_get_us();s->open_timing.seen|=16u;
    }
    if(!s->tx_open) {
        r=ws63_native_tx_open(s->native.handle,s->generation,320);
        if(r!=AUDIO_OK)return fail(s,r);
        s->tx_open=1;s->tx_final_valid=0;
        r=ws63_native_tx_pause(s->native.handle,s->generation);
        if(r!=AUDIO_OK)return fail(s,r);
    }
    r=audio_periodic_init(&s->rx,(audio_stream_handle){s->generation,2},320,327,&s->callbacks);
    if(r!=AUDIO_OK)return fail(s,r);
    r=audio_as_owner_channel_finish(s->owner,s->generation,s->work.epoch,AUDIO_OK);
    if(r!=AUDIO_OK)return fail(s,r);
    s->working=0;s->ready=1;return AUDIO_OK;
    }
static __attribute__((noinline)) audio_result work(ws63_service_channel *s)
{
    uint64_t now=uapi_tcxo_get_us();
    if(!s->working && s->owner->queued) {
        audio_result r=audio_as_owner_channel_take(s->owner,s->generation,&s->work);
        if(r!=AUDIO_OK)return r;
        s->working=1;s->deadline_us=s->work.queued_us+2000000u;
        if(s->work.opcode==AUDIO_AS_OPEN) {
            s->sent=s->acked=0;
            if(!s->open_timing.epoch) {
                s->open_timing.epoch=s->work.epoch;s->open_timing.queued=s->work.queued_us;
                s->open_timing.seen|=1u;
            }
        }
        else if(s->work.opcode==AUDIO_AS_RELEASE) { s->ready=0;s->closing=1;s->receiving=s->transmitting=0; }
    }
    if(!ws63_native_llcp_parent_alive(s->acb,s->generation)) {
        if(s->working || s->native.owned || s->owner->associated)(void)fail(s,AUDIO_E_STATE);
        else return AUDIO_E_STATE;
    }
    if(s->working && now>=s->deadline_us)(void)fail(s,AUDIO_E_TIMEOUT);
    if(s->closing)return retire(s);
    if(s->working && (s->work.opcode==AUDIO_AS_START || s->work.opcode==AUDIO_AS_STOP))
        return work_media(s);
    if(s->working && s->work.opcode==AUDIO_AS_OPEN)return work_open(s,now);
    if(s->ready) {
        audio_result r=ws63_native_channel_poll(&s->native);
        if(r!=AUDIO_OK && r!=AUDIO_E_BUSY)return fail(s,r);
        if(s->native.native_retired || s->native.state==WS63_CHANNEL_CLOSED) {
            s->ready=0;s->closing=1;s->receiving=s->transmitting=0;return retire(s);
        }
        r=tx_completions(s);if(r!=AUDIO_OK)return r;
        if(s->receiving) {
            r=radio_poll(s);if(r!=AUDIO_OK)return r;
            if(!s->radio_lost)(void)audio_periodic_poll(&s->rx,now);
        }
    }
    return s->ready?AUDIO_OK:AUDIO_E_BUSY;
}
audio_result ws63_service_channel_poll(ws63_service_channel *s)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    s->busy=1;audio_result r=work(s);s->busy=0;return r;
}
audio_result ws63_service_channel_unbind(ws63_service_channel *s)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(s->working || s->native.owned || s->tx_open || s->rx.initialized || s->owner->associated || s->owner->queued || s->owner->inflight)return AUDIO_E_BUSY;
    audio_result r=audio_as_owner_channel_backend(s->owner,s->generation,NULL,NULL);
    if(r==AUDIO_OK)s->bound=0;
    return r;
}
audio_result ws63_service_channel_abort(ws63_service_channel *s,audio_result reason)
{
    if(!context(s) || s->busy)return AUDIO_E_CONTEXT;
    if(reason>=AUDIO_OK)return AUDIO_E_ARGUMENT;
    return fail(s,reason);
}
