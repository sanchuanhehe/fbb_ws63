#include "audio_internal.h"
#include "audio_submit_credit.h"
#include "audio_pcm_source.h"
#include "audio_receive_cache_profile.h"
#include <limits.h>
#include <string.h>
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
/* Diagnostic only: reuse the existing core clock, before lending the input.
 * The work owner records a bounded same-ticket prefix, never a TX decision. */
extern audio_result ws63_audio_source_dispatch(const audio_context *,uint32_t,uint32_t,uint64_t);
#endif

uint16_t audio_pool_capacity(void) { return AUDIO_MAX_SDU; }

static uintptr_t lock(audio_context *c) { return c->backend.lock(c->backend.user); }
static void unlock(audio_context *c, uintptr_t k) { c->backend.unlock(c->backend.user, k); }
static uint64_t now(audio_context *c) { return c->backend.now_us(c->backend.user); }
static int isr(audio_context *c) { return c->backend.in_isr(c->backend.user); }
/* Called only while the existing core lock is held. No new clock request,
 * callback, allocation, PCM copy or native observation. Failure path only. */
#if defined(__GNUC__) && !defined(__clang__)
__attribute__((noinline,noclone))
#else
__attribute__((noinline))
#endif
static void core_fault_record(audio_context *c,unsigned origin,audio_result result,uint64_t t)
{
    audio_core_fault_observation *f=&c->first_core_fault;
    if(f->seen && f->generation==c->generation)return;
    memset(f,0,sizeof(*f));
    f->observed_us=t;f->clock_valid=(uint32_t)(t!=0);f->last_rx_us=c->last_rx_us;
    f->streaming_since_us=c->streaming_since;f->poll_time_us=c->poll_time;
    f->operation_deadline_us=c->operation_deadline;f->rx_accepted=c->stats.rx_accepted;f->rx_delivered=c->stats.rx_delivered;
    f->generation=c->generation;f->token=c->token;f->origin=origin;f->result=result;f->state=c->state;f->operation=c->operation;
    f->highest_sequence=c->highest_sequence;f->next_sequence=c->next_sequence;f->tx_used=c->stats.tx_used;f->rx_used=c->stats.rx_used;f->credits=c->stats.credits;
    f->pending=c->pending;f->dispatched=c->dispatched;f->completed=c->completed;f->polling=c->polling;
    f->radio_lost=c->radio_lost;f->rebuffering=c->rebuffering;f->have_playout=c->have_playout;f->have_highest=c->have_highest;
    f->deadline_expired=(uint8_t)(t && c->pending && t>=c->operation_deadline);f->seen=1;
}
static int seq_delta(uint16_t a, uint16_t b)
{
    uint16_t d = (uint16_t)(a-b);
    return d < 32768 ? d : (int)d-65536;
}

audio_result audio_core_init(audio_context *c, const audio_backend *b, const audio_callbacks *cb)
{
    if (!c || !b || !cb || !b->lock || !b->unlock || !b->in_isr || !b->now_us ||
        b->tx_credits > AUDIO_TX_SLOTS) { return AUDIO_E_ARGUMENT; }
    if (b->in_isr(b->user)) { return AUDIO_E_CONTEXT; }
    /* Init is for virgin/static storage only. Reinitializing a live engine is
     * not a way to escape a failed stop; its native references may still live. */
    if((b->capabilities&AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT) &&
       (b->capabilities&AUDIO_BACKEND_PLAYOUT_TRACKING_EXPERIMENT))return AUDIO_E_UNSUPPORTED;
    if((b->capabilities&AUDIO_BACKEND_LATE_COMPLETE_EXPERIMENT) &&
       !(b->capabilities&AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT))return AUDIO_E_UNSUPPORTED;
    memset(c, 0, sizeof(*c));
    c->backend = *b; c->callbacks = *cb; c->generation = 1;
    c->format = audio_pcm_default_format(); c->stats.credits = b->tx_credits;
    return AUDIO_OK;
}

static int allowed(audio_state s, audio_operation op)
{
    switch (op) {
    case AUDIO_DISCOVER: return s == AUDIO_DISCONNECTED;
    case AUDIO_CONFIGURE: return s == AUDIO_DISCOVERED || s == AUDIO_CONFIGURED || s == AUDIO_READY;
    case AUDIO_ENABLE: return s == AUDIO_CONFIGURED;
    case AUDIO_START: return s == AUDIO_READY;
    case AUDIO_STOP: return s == AUDIO_STREAMING || s == AUDIO_READY || s == AUDIO_RECOVERING;
    case AUDIO_RELEASE: return s == AUDIO_DISCOVERED || s == AUDIO_CONFIGURED || s == AUDIO_READY;
    }
    return 0;
}

static audio_result request_policy(audio_context *c, audio_operation op, const audio_pcm_format *f,audio_stop_policy policy)
{
    if (!c || op < AUDIO_DISCOVER || op > AUDIO_RELEASE) { return AUDIO_E_ARGUMENT; }
    if (isr(c)) { return AUDIO_E_CONTEXT; }
    if (op == AUDIO_CONFIGURE) {
        audio_result r = audio_pcm_validate(f);
        if (r != AUDIO_OK) { return r; }
    }
    uintptr_t k = lock(c);
    audio_result r = AUDIO_OK;
    uint32_t caps=c->backend.capabilities;
    uint64_t request_now=now(c);
    uint64_t budget=op==AUDIO_CONFIGURE && c->state==AUDIO_READY?3000000u:
        (op==AUDIO_STOP || op==AUDIO_RELEASE)?2000000u:1000000u;
    if(op==AUDIO_CONFIGURE && (caps&AUDIO_BACKEND_PERIOD_SWITCH_EXPERIMENT))budget+=2000000u;
    if ((caps & (AUDIO_BACKEND_REQUIRED ^ AUDIO_BACKEND_SECURITY)) != (AUDIO_BACKEND_REQUIRED ^ AUDIO_BACKEND_SECURITY) ||
        !(caps & (AUDIO_BACKEND_SECURITY | AUDIO_BACKEND_PLAINTEXT_EXPERIMENT)) ||
        !c->backend.request || !c->backend.transmit) { r = AUDIO_E_UNSUPPORTED; }
    else if(c->backend_fault) { r=AUDIO_E_STATE; }
    else if (c->pending) {
        /* Preemption may close an already draining local tail. Coalesce into
         * the same accepted STOP, without another wire transaction, token,
         * completion callback or extension of either deadline. */
        if(op==AUDIO_STOP && policy==AUDIO_STOP_CANCEL && c->operation==AUDIO_STOP && c->state==AUDIO_STOPPING)
            c->stop_status.policy=AUDIO_STOP_CANCEL;
        else r=AUDIO_E_BUSY;
    }
    else if (!allowed(c->state, op)) { r = AUDIO_E_STATE; }
    else if (c->token == UINT32_MAX) { r = AUDIO_E_RESOURCE; }
    else if(request_now>UINT64_MAX-budget) { r=AUDIO_E_RESOURCE; }
    else {
        c->pending = 1; c->dispatched = 0; c->completed = 0;
        c->operation = op; c->token++;
        c->pending_format = op == AUDIO_CONFIGURE ? *f : c->format;
        /* READY reconfiguration includes at most2s native retirement followed
         * by1s configuration. The explicit period-switch policy adds2s for
         * actual parent activation. Backend phase deadlines remain independent;
         * retries cannot move this outer deadline. */
        c->operation_deadline=request_now+budget;
        if (op == AUDIO_STOP) {
            c->last_stop=(audio_stop_record){.before_us=now(c),.generation=c->generation,.token=c->token};
            c->state = AUDIO_STOPPING;
            c->last_stop.after_us=now(c);
            c->stop_status=(audio_stop_status){.version=AUDIO_STOP_STATUS_VERSION,.policy=(uint8_t)policy,
                .generation=c->generation,.token=c->token,.accepted_us=c->last_stop.after_us,
                .drain_deadline_us=request_now+AUDIO_STOP_DRAIN_LIMIT_US,
                .clock_valid=(uint8_t)(c->last_stop.before_us>=request_now && c->last_stop.before_us>0 &&
                    c->last_stop.after_us>=c->last_stop.before_us),
                .phase=policy==AUDIO_STOP_DRAIN?AUDIO_STOPPING_DRAIN:AUDIO_STOP_TAIL_IDLE};
            c->stop_failure=(audio_stop_failure){.version=AUDIO_STOP_FAILURE_VERSION,
                .generation=c->generation,.token=c->token};
            c->stop_trace_fault=0;
            for(unsigned i=0;i<AUDIO_RX_SLOTS;i++) {
                c->rx[i].stop_outcome=c->rx[i].stop_reason=c->rx[i].stop_due_valid=0;
                c->rx[i].stop_decision_us=c->rx[i].stop_due_us=0;
                /* A committed receive borrow may request STOP itself. Keep
                 * that copy until it returns. An already selected consume
                 * borrow finishes normally and is not counted twice as tail. */
                c->rx[i].stop_tail=(uint8_t)(c->sink_borrowed!=i+1u &&
                    (c->rx[i].state==2 || c->rx_borrowed==i+1u));
                c->stop_status.eligible+=c->rx[i].stop_tail;
            }
        }
    }
    unlock(c,k); return r;
}
audio_result audio_request(audio_context *c,audio_operation op,const audio_pcm_format *f)
{ return request_policy(c,op,f,AUDIO_STOP_DRAIN); }
audio_result audio_request_stop(audio_context *c,audio_stop_policy policy)
{
    if(policy!=AUDIO_STOP_DRAIN && policy!=AUDIO_STOP_CANCEL)return AUDIO_E_ARGUMENT;
    return request_policy(c,AUDIO_STOP,NULL,policy);
}
audio_result audio_get_stop_status(audio_context *c,audio_stop_status *out)
{
    if(!c || !out)return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t k=lock(c);*out=c->stop_status;unlock(c,k);return AUDIO_OK;
}
audio_result audio_backend_stop_failure(audio_context *c,uint32_t generation,uint32_t token,audio_stop_failure *out)
{
    if(!c || !out || !generation || !token)return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t k=lock(c);audio_result r=AUDIO_OK;
    if(!c->stop_failure.version)r=AUDIO_E_BUSY;
    else if(c->stop_failure.generation!=generation || c->stop_failure.token!=token)r=AUDIO_E_STALE;
    if(r==AUDIO_OK)*out=c->stop_failure;
    unlock(c,k);return r;
}
audio_result audio_backend_stop_trace(audio_context *c,uint32_t generation,uint32_t token,unsigned index,
    audio_stop_trace_row *row,audio_stop_trace *out)
{
    if(!c || !generation || !token || (!row && !out) || (!row && index))return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t k=lock(c);audio_result r=AUDIO_OK;
    if(c->stop_status.generation!=generation || c->stop_status.token!=token || c->token!=token ||
       (c->state!=AUDIO_STOPPING && c->state!=AUDIO_READY && c->state!=AUDIO_FAULTED) ||
       (c->pending && c->operation!=AUDIO_STOP))r=AUDIO_E_STALE;
    else if(c->rx_borrowed || c->sink_borrowed)r=AUDIO_E_BUSY;
    audio_stop_trace q={.version=AUDIO_STOP_TRACE_VERSION,.generation=generation,.token=token,
        .eligible=(uint8_t)c->stop_status.eligible,.fault=c->stop_trace_fault,.clock_valid=c->stop_status.clock_valid};
    if(c->stop_status.eligible>AUDIO_RX_SLOTS)q.fault=1;
    const audio_rx_slot *selected=NULL;
    if(r==AUDIO_OK)for(unsigned i=0;i<AUDIO_RX_SLOTS;i++) {
        const audio_rx_slot *s=&c->rx[i];if(!s->stop_outcome)continue;
        if(q.records==index)selected=s;
        ++q.records;
        if(s->stop_outcome==AUDIO_STOP_TRACE_CONSUMED)++q.consumed;
        else if(s->stop_outcome==AUDIO_STOP_TRACE_CANCELLED)++q.cancelled;
        else if(s->stop_outcome==AUDIO_STOP_TRACE_EXPIRED)++q.expired;
        else q.fault=1;
        if(!s->stop_decision_us || s->stop_reason>AUDIO_STOP_TRACE_NO_CONSUMER)q.fault=1;
    }
    if(q.records>q.eligible)q.fault=1;
    if(r==AUDIO_OK && row && !selected)r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK) {
        if(row)*row=(audio_stop_trace_row){.decision_us=selected->stop_decision_us,.due_us=selected->stop_due_us,
            .sequence=selected->info.sequence,.outcome=selected->stop_outcome,.reason=selected->stop_reason,
            .due_valid=selected->stop_due_valid};
        if(out)*out=q;
    }
    unlock(c,k);return r;
}

audio_state audio_get_state(audio_context *c)
{
    if (!c) { return AUDIO_FAULTED; }
    uintptr_t k = lock(c); audio_state s = c->state; unlock(c,k); return s;
}
audio_result audio_backend_stop_snapshot(audio_context *c,audio_stop_observation *out)
{
    if(!c || !out)return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t k=lock(c);
    *out=(audio_stop_observation){.accepted=c->last_stop,.current_generation=c->generation,.state=c->state,
        .active=(uint8_t)(c->state==AUDIO_STOPPING && c->pending && c->operation==AUDIO_STOP &&
            c->last_stop.generation==c->generation && c->last_stop.token==c->token),
        .clock_valid=(uint8_t)(c->last_stop.before_us>0 && c->last_stop.after_us>=c->last_stop.before_us)};
    unlock(c,k);return AUDIO_OK;
}
/* One backend owns every live TX copy. The copy stays charged through
 * completion until tx_complete accounts for its public credit. Caller holds
 * the core lock. The pressure report has room for only two ticket details. */
static audio_result tx_snapshot_locked(const audio_context *c,uint32_t generation,int pressure)
{
    if(c->polling)return AUDIO_E_CONTEXT;
    if(c->generation!=generation)return AUDIO_E_STALE;
    if(c->backend_fault)return AUDIO_E_STATE;
    const uint16_t capacity=c->backend.tx_credits;
    if(pressure) {
        if(c->state!=AUDIO_STREAMING || c->pending)return AUDIO_E_STATE;
        if(capacity>2 || c->stats.tx_used>2)return AUDIO_E_UNSUPPORTED;
    } else if((c->state!=AUDIO_CONFIGURED && c->state!=AUDIO_READY && c->state!=AUDIO_STREAMING) ||
              (c->pending && c->operation!=AUDIO_ENABLE))return AUDIO_E_STATE;
    if(capacity>AUDIO_TX_SLOTS || c->stats.credits>capacity)return AUDIO_E_DATA;
    unsigned used=0;
    for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)if(c->tx[i].state) {
        if(c->tx[i].state>3 || c->tx[i].generation!=generation || !c->tx[i].ticket)return AUDIO_E_DATA;
        ++used;
    }
    if(used!=c->stats.tx_used || used+c->stats.credits!=capacity)return AUDIO_E_DATA;
    return AUDIO_OK;
}

static int tx_snapshot_arguments(const audio_context *c,uint32_t generation,const void *out,size_t bytes)
{
    if(!c || !out || !generation)return 0;
    uintptr_t a=(uintptr_t)c,b=(uintptr_t)out;
    return sizeof(*c)<=UINTPTR_MAX-a && bytes<=UINTPTR_MAX-b &&
           (a<=b?b-a>=sizeof(*c):a-b>=bytes);
}

/* OPEN can precede STREAMING. No clock, callback, PCM copy or state change. */
audio_result audio_backend_submit_credit(audio_context *c,uint32_t generation,audio_submit_credit *out)
{
    if(!tx_snapshot_arguments(c,generation,out,sizeof(*out)))return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t key=lock(c);audio_result r=tx_snapshot_locked(c,generation,0);
    if(r==AUDIO_OK)*out=(audio_submit_credit){generation,c->backend.tx_credits,(uint16_t)c->stats.tx_used};
    unlock(c,key);return r;
}
audio_result audio_backend_tx_pressure(audio_context *c,uint32_t generation,audio_tx_pressure *out)
{
    if(!tx_snapshot_arguments(c,generation,out,sizeof(*out)))return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t key=lock(c);audio_result r=tx_snapshot_locked(c,generation,1);
    if(r==AUDIO_OK) {
        memset(out,0,sizeof(*out));out->generation=generation;out->credits=c->stats.credits;out->used=c->stats.tx_used;
        unsigned at=0;
        for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)if(c->tx[i].state) {
            const audio_tx_slot *s=&c->tx[i];audio_tx_pressure_slot *v=&out->slot[at++];
            v->ticket=s->ticket;v->state=s->state;v->generated_us=s->generated_us;
            v->submitted_us=s->submitted_us;v->deadline_us=s->deadline_us;
            if(s->state==1)++out->queued;else if(s->state==2)++out->inflight;else ++out->completed;
        }
    }
    unlock(c,key);return r;
}
audio_result audio_backend_start_snapshot(audio_context *c,uint32_t generation,uint32_t token,audio_start_snapshot *out)
{
    if(!c || !out || !generation || !token)return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t k=lock(c);audio_result r=AUDIO_OK;
    if(c->generation!=generation || c->token!=token)r=AUDIO_E_STALE;
    else if(c->state!=AUDIO_READY || !c->pending || c->operation!=AUDIO_START || c->completed ||
        c->backend_fault || c->radio_lost || c->sync_notice_loss || c->sync_notice_restore)r=AUDIO_E_STATE;
    if(r==AUDIO_OK) {
        audio_start_snapshot value={.accepted=c->stats.rx_accepted,.delivered=c->stats.rx_delivered,.deadline_us=c->operation_deadline};
        for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)if(c->rx[i].state==1) {
            value.first_sequence=c->rx[i].info.sequence;value.have_queued=1;break;
        }
        *out=value;
    }
    unlock(c,k);return r;
}
void audio_get_stats(audio_context *c, audio_stats *s)
{
    if (!c || !s) { return; }
    uintptr_t k = lock(c); *s = c->stats; unlock(c,k);
}
audio_result audio_get_streams(audio_context *c, audio_stream_handle *tx, audio_stream_handle *rx)
{
    if (!c || !tx || !rx) { return AUDIO_E_ARGUMENT; }
    uintptr_t k = lock(c);
    if (c->state != AUDIO_READY && c->state != AUDIO_STREAMING) { unlock(c,k); return AUDIO_E_STATE; }
    *tx = (audio_stream_handle){c->generation, 1}; *rx = (audio_stream_handle){c->generation, 2};
    unlock(c,k); return AUDIO_OK;
}

typedef struct {
    const audio_pcm_source *owner;
    const audio_tx_source_stamp *stamp;
} audio_source_copy;

static audio_result submit(audio_context *c, audio_stream_handle h, const void *pcm,
    uint16_t length,uint64_t generated,uint64_t deadline,int fixed_default,
    const audio_source_copy *attempt,uint32_t *ticket)
{
    if (!c || !pcm || !ticket) { return AUDIO_E_ARGUMENT; }
    if (isr(c)) { return AUDIO_E_CONTEXT; }
    uintptr_t k = lock(c);
    audio_result r = AUDIO_OK;
    uint64_t t = now(c);
    const audio_tx_source_stamp *source=attempt?attempt->stamp:NULL;
    const audio_pcm_source *owner=attempt?attempt->owner:NULL;
    if (h.id != 1 || h.generation != c->generation) { r = AUDIO_E_STALE; }
    else if (c->state != AUDIO_STREAMING || c->pending || c->backend_fault) { r = AUDIO_E_STATE; }
    else if (length != c->format.sdu_bytes || length>AUDIO_MAX_SDU) { r = AUDIO_E_ARGUMENT; }
    else if (generated > t || t-generated >= 100000) { r = AUDIO_E_TIMEOUT; }
    else if (fixed_default && generated>UINT64_MAX-100000u) { r=AUDIO_E_RESOURCE; }
    else if (!fixed_default && (deadline<=generated || deadline-generated>100000u)) { r=AUDIO_E_ARGUMENT; }
    else if (!fixed_default && deadline<=t) { r=AUDIO_E_TIMEOUT; }
    else if(source && (source->version!=AUDIO_TX_SOURCE_VERSION || !source->owner ||
        source->owner>c->source_serial || !source->lease || source->index==UINT32_MAX || !source->scheduled_us ||
        source->scheduled_us>UINT64_MAX-100000u || deadline!=source->scheduled_us+100000u ||
        source->entered_us<source->scheduled_us || generated<source->entered_us ||
        source->submit_us<generated || source->submit_us>t)) { r=AUDIO_E_ARGUMENT; }
    else if(owner && (owner->context!=c || owner->id!=source->owner ||
        owner->config.stream.id!=h.id || owner->config.stream.generation!=h.generation ||
        owner->scratch!=pcm || owner->config.format.sdu_bytes!=length ||
        !c->source_borrows || !owner->status.busy || owner->status.lease!=source->lease ||
        owner->status.next!=source->index+1u)) { r=AUDIO_E_STALE; }
    else if(owner && !owner->status.active) { r=AUDIO_E_CANCELLED; }
    else if (c->stats.tx_used == AUDIO_TX_SLOTS) { r = AUDIO_E_QUEUE_FULL; }
    else if (!c->stats.credits) { r = AUDIO_E_NO_CREDIT; }
    else if (c->ticket == UINT32_MAX) { r = AUDIO_E_RESOURCE; }
    else if (c->tx_tail>AUDIO_TX_SLOTS || c->tx_head>AUDIO_TX_SLOTS ||
             (!c->tx_head != !c->tx_tail) ||
             (c->tx_tail && (c->tx[c->tx_tail-1u].state!=1 ||
                             c->tx[c->tx_tail-1u].next_queued))) { r=AUDIO_E_DATA; }
    else {
        for (size_t i=0; i<AUDIO_TX_SLOTS; ++i) {
            audio_tx_slot *s = &c->tx[i];
            if (s->state) { continue; }
            memcpy(s->data, pcm, length);
            s->state = 1; s->ticket = ++c->ticket; s->generation = c->generation;
            s->deadline_us = fixed_default?generated+100000:deadline;
            s->submitted_us=t;s->generated_us=generated; *ticket = s->ticket;
            /* Publish identity with the owned bytes, before notify_submit can
             * preempt this producer and drain/free the slot on the Host. */
            s->source=source?*source:(audio_tx_source_stamp){0};
            /* Free slots may be reused in any order, including from sent().
             * Link the owned copy while still holding the publication lock. */
            _Static_assert(AUDIO_TX_SLOTS<=UINT8_MAX,"one-based TX slot");
            uint8_t id=(uint8_t)(i+1u);
            s->next_queued=0;
            if(c->tx_tail)c->tx[c->tx_tail-1u].next_queued=id;
            else c->tx_head=id;
            c->tx_tail=id;
            c->stats.credits--; c->stats.submitted++; c->stats.tx_used++;
            if (c->stats.tx_used > c->stats.tx_high_water) { c->stats.tx_high_water = c->stats.tx_used; }
            break;
        }
    }
    unlock(c,k);
    if(r==AUDIO_OK && c->backend.notify_submit)c->backend.notify_submit(c->backend.user);
    return r;
}
audio_result audio_submit(audio_context *c,audio_stream_handle h,const void *p,uint16_t n,uint64_t generated,uint32_t *ticket)
{ return submit(c,h,p,n,generated,0,1,NULL,ticket); }
audio_result audio_submit_before(audio_context *c,audio_stream_handle h,const void *p,uint16_t n,
    uint64_t generated,uint64_t deadline,uint32_t *ticket)
{ return submit(c,h,p,n,generated,deadline,0,NULL,ticket); }
audio_result audio_submit_source_before(audio_context *c,audio_stream_handle h,const void *p,uint16_t n,
    uint64_t generated,uint64_t deadline,const audio_pcm_source *owner,
    const audio_tx_source_stamp *source,uint32_t *ticket)
{
    if(!owner || !source)return AUDIO_E_ARGUMENT;
    uintptr_t a=(uintptr_t)source;
    const void *ranges[3]={c,p,ticket};const size_t sizes[3]={sizeof(*c),n,sizeof(*ticket)};
    if(sizeof(*source)>UINTPTR_MAX-a)return AUDIO_E_ARGUMENT;
    for(unsigned i=0;i<3;i++) {
        uintptr_t b=(uintptr_t)ranges[i];
        if(sizes[i]>UINTPTR_MAX-b || (a<b+sizes[i] && b<a+sizeof(*source)))return AUDIO_E_ARGUMENT;
    }
    uintptr_t o=(uintptr_t)owner,b=(uintptr_t)ticket;
    if(sizeof(*owner)>UINTPTR_MAX-o || (o<b+sizeof(*ticket) && b<o+sizeof(*owner)))return AUDIO_E_ARGUMENT;
    const audio_source_copy attempt={.owner=owner,.stamp=source};
    return submit(c,h,p,n,generated,deadline,0,&attempt,ticket);
}
audio_result audio_backend_tx_source_stamp(audio_context *c,uint32_t generation,uint32_t ticket,
    audio_tx_source_stamp *out)
{
    if(!c || !out || !generation || !ticket)return AUDIO_E_ARGUMENT;
    uintptr_t p=(uintptr_t)out,b=(uintptr_t)c;
    if(sizeof(*out)>UINTPTR_MAX-p || sizeof(*c)>UINTPTR_MAX-b ||
       (p<b+sizeof(*c) && b<p+sizeof(*out)))return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t k=lock(c);audio_result r=AUDIO_E_STALE;
    if(generation==c->generation)for(size_t i=0;i<AUDIO_TX_SLOTS;i++) {
        const audio_tx_slot *s=&c->tx[i];
        if(!s->state || s->generation!=generation || s->ticket!=ticket)continue;
        r=s->source.version==0?AUDIO_E_UNSUPPORTED:
            s->source.version!=AUDIO_TX_SOURCE_VERSION || !s->source.owner ||
            s->source.owner>c->source_serial || !s->source.lease || s->state>3?AUDIO_E_DATA:AUDIO_OK;
        if(r==AUDIO_OK)*out=s->source;
        break;
    }
    unlock(c,k);return r;
}

audio_result audio_backend_tx_origin(audio_context *c,uint32_t gen,uint32_t ticket,uint64_t *generated)
{
    if(!c || !gen || !ticket || !generated)return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t k=lock(c);audio_result result=AUDIO_E_STATE;
    if(gen!=c->generation)result=AUDIO_E_STALE;
    else if(c->polling && c->state==AUDIO_STREAMING && !c->pending && !c->backend_fault) {
        for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)if(c->tx[i].state==2 &&
            c->tx[i].generation==gen && c->tx[i].ticket==ticket) {
            *generated=c->tx[i].generated_us;result=AUDIO_OK;break;
        }
    }
    unlock(c,k);return result;
}
audio_result audio_backend_complete(audio_context *c, uint32_t gen, uint32_t token, audio_result r)
{
    if (!c) { return AUDIO_E_ARGUMENT; }
    uintptr_t k = lock(c);
    if (!c->pending || !c->dispatched || gen != c->generation || token != c->token || c->completed) {
        c->stats.stale_events++; unlock(c,k); return AUDIO_E_STALE;
    }
    c->completion = r; c->completed = 1; unlock(c,k); return AUDIO_OK;
}

audio_result audio_backend_tx_done(audio_context *c, uint32_t gen, uint32_t ticket, audio_result r)
{
    if (!c) { return AUDIO_E_ARGUMENT; }
    uintptr_t k = lock(c);
    for (size_t i=0; i<AUDIO_TX_SLOTS; ++i) {
        audio_tx_slot *s = &c->tx[i];
        if (s->state == 2 && s->generation == gen && s->ticket == ticket) {
            s->result = r; s->state = 3; unlock(c,k); return AUDIO_OK;
        }
    }
    c->stats.stale_events++; unlock(c,k); return AUDIO_E_STALE;
}

/* Current owned sequence axis, not a reusable grant or arrival-based rebase.
 * Used under the core lock both before copying and before formal dispatch. */
static audio_result late_receive_window(const audio_context *c,const audio_rx_info *info,uint64_t t)
{
    if(!(c->backend.capabilities&AUDIO_BACKEND_LATE_COMPLETE_EXPERIMENT) ||
       !c->have_playout || !c->receive_clock.valid || c->rebuffering ||
       c->sync_notice_loss || c->sync_notice_restore)return AUDIO_E_STATE;
    if(info->delivery.projection.schedule_epoch!=c->receive_clock.schedule_epoch)return AUDIO_E_STALE;
    audio_receive_window window;
    audio_result r=audio_receive_clock_window(c->next_sequence,c->next_playout,info->sequence,
        c->format.interval_us,t,info->delivery.playout.response_us,info->delivery.playout.clock_error_us,&window);
    if(r==AUDIO_OK && window.play_us!=info->delivery.playout.play_us)return AUDIO_E_DATA;
    return r;
}

audio_result audio_backend_receive(audio_context *c, audio_stream_handle h,
                                    const uint8_t *pcm, const audio_rx_info *info)
{
    if (!c || !info || (!pcm && info->length)) { return AUDIO_E_ARGUMENT; }
    uintptr_t k = lock(c);
    uint64_t t = now(c);
    ++c->stats.rx_ingress;
    if (h.id != 2 || h.generation != c->generation) {
        c->stats.stale_events++;c->stats.rx_reject_stale++; unlock(c,k); return AUDIO_E_STALE;
    }
    if (c->backend_fault || c->radio_lost || (c->state != AUDIO_STREAMING &&
        !(c->state==AUDIO_READY && c->pending && c->operation==AUDIO_START))) {
        ++c->stats.rx_reject_state;
        if(c->backend_fault)++c->stats.rx_state_fault;
        else if(c->radio_lost)++c->stats.rx_state_radio_lost;
        else if(c->state==AUDIO_STOPPING)++c->stats.rx_state_stopping;
        else if(c->state==AUDIO_READY)++c->stats.rx_state_ready;
        else ++c->stats.rx_state_other;
        unlock(c,k); return AUDIO_E_STATE;
    }
    if (info->status != AUDIO_RX_VALID || info->length != c->format.sdu_bytes || info->length>AUDIO_MAX_SDU ||
        (info->time_quality != AUDIO_TIME_LOCAL && info->time_quality != AUDIO_TIME_CALIBRATED)) {
        unsigned reason=AUDIO_DELIVERY_UNKNOWN;
        if(info->status!=AUDIO_RX_VALID && (info->delivery.version==AUDIO_RX_DELIVERY_VERSION ||
           info->delivery.version==AUDIO_RX_RECEIVE_BUDGET_VERSION) &&
           info->delivery.reason>=AUDIO_DELIVERY_CONTENT_INVALID && info->delivery.reason<AUDIO_DELIVERY_REASON_COUNT)
            reason=info->delivery.reason;
        ++c->stats.rx_delivery_rejected[reason];
        c->stats.rx_invalid++;c->stats.rx_reject_invalid++; unlock(c,k); return AUDIO_E_DATA;
    }
    int late=info->delivery.version==AUDIO_RX_LATE_COMPLETE_VERSION;
    if(late && (!(c->backend.capabilities&AUDIO_BACKEND_LATE_COMPLETE_EXPERIMENT) || isr(c) || c->polling)) {
        ++c->stats.rx_invalid;++c->stats.rx_reject_invalid;
        audio_result rejected=(isr(c) || c->polling)?AUDIO_E_CONTEXT:AUDIO_E_UNSUPPORTED;
        unlock(c,k);return rejected;
    }
    if (info->time_quality == AUDIO_TIME_CALIBRATED &&
        (info->reference_us > t || t-info->reference_us >= 100000 || info->time_error_us >= 100000)) {
        c->stats.rx_late++;c->stats.rx_reject_late++; unlock(c,k); return AUDIO_E_TIMEOUT;
    }
    if(t>UINT64_MAX-AUDIO_RECEIVE_CACHE_US-c->format.interval_us) {
        c->stats.rx_late++;c->stats.rx_reject_late++;unlock(c,k);return AUDIO_E_TIMEOUT;
    }
    if (c->have_playout && !c->rebuffering && seq_delta(info->sequence, c->next_sequence) < 0) {
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
        audio_zero_late_locked(c,h.generation,info->sequence,t);
#endif
        c->stats.rx_late++;c->stats.rx_reject_late++; unlock(c,k); return AUDIO_E_TIMEOUT;
    }
    for (size_t i=0; i<AUDIO_RX_SLOTS; ++i) {
        if (c->rx[i].state && c->rx[i].info.sequence == info->sequence) {
            c->stats.rx_duplicate++;c->stats.rx_reject_duplicate++; unlock(c,k); return AUDIO_E_DATA;
        }
    }
    /* Slot reclamation is performed only by the worker: an ingress ISR must
     * never invalidate storage currently borrowed by an application callback. */
    if (c->stats.rx_used == AUDIO_RX_SLOTS) { c->stats.rx_overflow++;c->stats.rx_reject_full++; unlock(c,k); return AUDIO_E_QUEUE_FULL; }
    int budgeted=(c->backend.capabilities&AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT)!=0;
    uint64_t budget_due=0;
    if(budgeted) {
#ifdef WS63_AUDIO_PCM_RECEIVE_CACHE_MS
        /* This isolated profile has one accepted QoS per build. Reject an
         * inconsistent first anchor, not just later changes to a valid axis. */
        if(info->delivery.receive_buffer_us!=AUDIO_RECEIVE_CACHE_US) {
            ++c->stats.receive_budget_invalid;++c->stats.rx_invalid;++c->stats.rx_reject_invalid;
            ++c->stats.rx_delivery_rejected[AUDIO_DELIVERY_UNKNOWN];unlock(c,k);return AUDIO_E_DATA;
        }
#endif
        audio_result r=audio_receive_clock_check(&c->receive_clock,info,t);
        if(r==AUDIO_OK && late)r=late_receive_window(c,info,t);
        int anchor=!c->have_playout || (c->rebuffering && !c->rebuffer_ready);
        if(r==AUDIO_OK && anchor)r=audio_receive_clock_begin(&c->receive_clock,info,c->format.interval_us,t,&budget_due);
        if(r!=AUDIO_OK) {
            if(r==AUDIO_E_TIMEOUT){++c->stats.receive_budget_expired;++c->stats.rx_late;++c->stats.rx_reject_late;
                if(late)++c->stats.late_complete_expired;}
            else {++c->stats.receive_budget_invalid;++c->stats.rx_invalid;++c->stats.rx_reject_invalid;
                ++c->stats.rx_delivery_rejected[AUDIO_DELIVERY_UNKNOWN];}
            unlock(c,k);return r;
        }
        if(anchor)++c->stats.receive_budget_anchors;
        uint64_t span=info->delivery.complete_after_us-info->delivery.complete_before_us;
        uint64_t wait=info->delivery.observed_us-info->delivery.complete_after_us;
        if(span>c->stats.receive_bracket_max_us)c->stats.receive_bracket_max_us=span;
        if(wait>c->stats.receive_dispatch_wait_max_us)c->stats.receive_dispatch_wait_max_us=wait;
    }
    for (size_t i=0; i<AUDIO_RX_SLOTS; ++i) {
        audio_rx_slot *s = &c->rx[i];
        if (s->state) { continue; }
        s->info = *info; s->arrival_us = t; memcpy(s->data,pcm,info->length); s->stop_tail=0;s->state = 1;
#ifdef AUDIO_RX_PENDING_MASK
        c->rx_pending|=(uint16_t)(1u<<i);
#endif
        c->stats.rx_used++; c->stats.rx_accepted++;
        if(late)++c->stats.late_complete_accepted;
        if (c->stats.rx_used > c->stats.rx_high_water) { c->stats.rx_high_water = c->stats.rx_used; }
        if (c->have_highest && seq_delta(info->sequence,c->highest_sequence)<0) { c->stats.rx_reordered++; }
        if (!c->have_highest || seq_delta(info->sequence,c->highest_sequence)>0) {
            c->highest_sequence=info->sequence;
            /* Ingress only publishes the newest accepted observation. All
             * filtering/deadline adjustment runs later in the owner task. */
            c->playout_observed=1;c->playout_observed_sequence=info->sequence;
            c->playout_observed_us=t;c->playout_observed_local=info->time_quality==AUDIO_TIME_LOCAL;
            if(budgeted)c->receive_clock.pending=info->delivery.projection;
        }
        c->have_highest = 1; c->last_rx_us = t;
        if(c->rebuffering && !c->rebuffer_ready) {
            c->rebuffer_ready=1;c->rebuffer_sequence=info->sequence;
            c->rebuffer_due=budgeted?budget_due:(info->time_quality==AUDIO_TIME_CALIBRATED?info->reference_us:t)+AUDIO_RECEIVE_CACHE_US;
            if(c->have_playout && !budgeted) {
                /* Keep the digital sink's absolute cadence through silence
                 * and rebuffering; round up by less than one interval. */
                if(c->rebuffer_due<=c->next_playout)c->rebuffer_due=c->next_playout;
                else {
                    uint64_t remainder=(c->rebuffer_due-c->next_playout)%c->format.interval_us;
                    if(remainder)c->rebuffer_due+=c->format.interval_us-remainder;
                }
            }
        }
        if (!c->have_playout) {
            c->have_playout = 1; c->next_sequence = info->sequence;
            c->next_playout = budgeted?budget_due:(info->time_quality == AUDIO_TIME_CALIBRATED ? info->reference_us : t) + AUDIO_RECEIVE_CACHE_US;
        }
        break;
    }
    unlock(c,k); return AUDIO_OK;
}
audio_result audio_backend_fault(audio_context *c,audio_result reason)
{
    if(!c || reason>=AUDIO_OK)return AUDIO_E_ARGUMENT;
    uintptr_t k=lock(c);
    if(!c->backend_fault) {
        core_fault_record(c,AUDIO_FAULT_BACKEND_NOTICE,reason,0);c->backend_fault=reason;
    }
    unlock(c,k);return AUDIO_OK;
}
audio_result audio_backend_fault_snapshot(audio_context *c,audio_core_fault_observation *out)
{
    if(!c || !out)return AUDIO_E_ARGUMENT;
    uintptr_t a=(uintptr_t)c,b=(uintptr_t)out;
    if(sizeof(*c)>UINTPTR_MAX-a || sizeof(*out)>UINTPTR_MAX-b ||
       (a<=b?b-a<sizeof(*c):a-b<sizeof(*out)))return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t k=lock(c);audio_result r=c->first_core_fault.seen?AUDIO_OK:AUDIO_E_BUSY;
    if(r==AUDIO_OK)*out=c->first_core_fault;
    unlock(c,k);return r;
}
audio_result audio_backend_failure(audio_context *c)
{
    if(!c)return AUDIO_E_ARGUMENT;
    uintptr_t k=lock(c);audio_result r=c->backend_fault;unlock(c,k);return r;
}
audio_result audio_backend_rearm(audio_context *c)
{
    if(!c)return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t k=lock(c);audio_result r=AUDIO_OK;
    if(c->polling)r=AUDIO_E_CONTEXT;
    else if(c->state!=AUDIO_FAULTED)r=AUDIO_E_STATE;
    else if(c->pending || c->completed || c->source_borrows || c->tx_head || c->tx_tail ||
            c->stats.tx_used || c->stats.rx_used ||
            c->stats.credits!=c->backend.tx_credits)r=AUDIO_E_BUSY;
    else if(c->generation==UINT32_MAX)r=AUDIO_E_RESOURCE;
    if(r==AUDIO_OK) {
        /* Counters alone are insufficient: inspect every actual slot too. */
        for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)if(c->tx[i].state)r=AUDIO_E_BUSY;
        for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)if(c->rx[i].state)r=AUDIO_E_BUSY;
    }
    if(r==AUDIO_OK) {
        ++c->generation;c->state=AUDIO_DISCONNECTED;c->sync=AUDIO_SYNC_NONE;
        /* Safe rearm ends the association. Preserve the original STOP
         * and any genuine restart without claiming a normal RELEASE. */
        c->stop_status.channel_associated=0;
        c->backend_fault=c->completion=AUDIO_OK;c->dispatched=0;
        c->have_playout=c->have_highest=0;c->next_sequence=c->highest_sequence=0;
        c->radio_lost=c->sync_notice_loss=c->sync_notice_restore=c->rebuffering=c->rebuffer_ready=0;
        c->operation_deadline=c->next_playout=c->last_rx_us=c->streaming_since=0;
        c->playout_clock=(audio_playout_clock){0};c->playout_observed=0;
        c->receive_clock=(audio_receive_clock){0};
    }
    unlock(c,k);return r;
}
uint32_t audio_backend_generation(audio_context *c)
{
    if(!c)return 0;
    uintptr_t k=lock(c);uint32_t generation=c->generation;unlock(c,k);return generation;
}

static void notify(audio_context *c, audio_event_type type, audio_operation op, audio_result r)
{
    uintptr_t k = lock(c);
    audio_event e = {type,op,r,c->state,c->sync,c->generation};
    unlock(c,k);
    if (c->callbacks.event) { c->callbacks.event(c->callbacks.user,&e); }
}

/* Worker only, with lock held and no borrowed application callback active.
 * RX copies never belong to the Controller. TX in-flight storage does. */
static void stop_failure_record(audio_context *c,const audio_rx_slot *slot,unsigned reason,
    uint64_t t,uint16_t axis_sequence,uint64_t axis_due,uint64_t missed,uint64_t previous_sink)
{
    if(!slot->stop_tail)return;
    audio_stop_failure *s=&c->stop_failure;
    if(s->seen) {
        if(s->seen!=UINT32_MAX)++s->seen;
        if(s->overflow!=UINT32_MAX)++s->overflow;
        return;
    }
    s->seen=1;s->reason=(uint8_t)reason;s->decision_us=t;s->poll_us=c->poll_time;
    s->previous_sink_us=previous_sink;s->axis_due_us=axis_due;s->axis_sequence=axis_sequence;
    s->have_axis=c->have_playout;s->period_us=c->format.interval_us;s->missed=missed;
    s->arrival_us=slot->arrival_us;s->reference_us=slot->info.reference_us;
    s->time_quality=(uint8_t)slot->info.time_quality;s->time_error_us=slot->info.time_error_us;
    s->schedule_epoch=slot->info.delivery.projection.schedule_epoch;s->sequence=slot->info.sequence;
    s->slot_state=slot->state;s->drain_deadline_us=c->stop_status.drain_deadline_us;
    s->previous_consume_us=c->stop_status.last_consume_us;
    int delta=seq_delta(slot->info.sequence,axis_sequence);
    /* Half-range is ambiguous. Checked arithmetic is evidence only and must
     * never move the real cursor or recover an expired frame. */
    if(c->have_playout && delta!=-32768) {
        uint64_t span=(uint64_t)(delta<0?-delta:delta)*c->format.interval_us;
        if(delta<0 && axis_due>=span) {s->frame_due_us=axis_due-span;s->frame_due_valid=1;}
        else if(delta>=0 && axis_due<=UINT64_MAX-span) {s->frame_due_us=axis_due+span;s->frame_due_valid=1;}
    }
}
static void stop_trace_mark(audio_context *c,audio_rx_slot *slot,unsigned outcome,unsigned reason,uint64_t t)
{
    if(!slot->stop_tail)return;
    if(slot->stop_outcome) {c->stop_trace_fault=1;return;} /* never replace a decision */
    slot->stop_outcome=(uint8_t)outcome;slot->stop_reason=(uint8_t)reason;slot->stop_decision_us=t;
    int delta=seq_delta(slot->info.sequence,c->next_sequence);
    if(c->have_playout && delta!=-32768) {
        uint64_t span=(uint64_t)(delta<0?-delta:delta)*c->format.interval_us;
        if(delta<0 && c->next_playout>=span) {slot->stop_due_us=c->next_playout-span;slot->stop_due_valid=1;}
        else if(delta>=0 && c->next_playout<=UINT64_MAX-span) {slot->stop_due_us=c->next_playout+span;slot->stop_due_valid=1;}
    }
}
static void clear_receive(audio_context *c,uint64_t t,unsigned reason)
{
    for(size_t i=0;i<AUDIO_RX_SLOTS;i++) {
        if(c->rx[i].state) {
            stop_trace_mark(c,&c->rx[i],AUDIO_STOP_TRACE_CANCELLED,reason,t);
            if(c->state==AUDIO_STOPPING || c->rx[i].stop_tail) {
                if(c->rx[i].state==1)++c->stop_status.cancel_before;
                else ++c->stop_status.cancel_after;
            }
            ++c->stats.rx_cancelled;
            if(c->rx[i].state==1)++c->stats.rx_cancel_before;
            else ++c->stats.rx_cancel_after;
            if(c->rx[i].info.delivery.version==AUDIO_RX_LATE_COMPLETE_VERSION) {
                if(c->rx[i].state==1)++c->stats.late_complete_cancel_before;
                else ++c->stats.late_complete_cancel_after;
            }
        }
        c->rx[i].state=c->rx[i].stop_tail=0;
    }
#ifdef AUDIO_RX_PENDING_MASK
    c->rx_pending=0;
#endif
    c->stats.rx_used=0;c->have_playout=c->have_highest=0;
    c->rebuffering=c->rebuffer_ready=0;
    c->playout_clock=(audio_playout_clock){0};c->playout_observed=0;
    c->receive_clock=(audio_receive_clock){0};
}
/* Under the core lock, after the last borrow returns. This latches only
 * local RX exhaustion. STOP still needs native quiescence and TX retirement. */
static void stop_tail_empty(audio_context *c,uint64_t t)
{
    audio_stop_status *s=&c->stop_status;
    if(!c->stats.rx_used && s->phase!=AUDIO_STOP_TAIL_DONE) {
        s->phase=AUDIO_STOP_TAIL_DONE;s->tail_done_us=t;
    }
}
/* Worker only, between application borrows. No new receive callbacks or zero
 * synthesis in this phase; uncommitted copies are cancelled separately. */
static void stop_tail_progress(audio_context *c,uint64_t t)
{
    if(c->state!=AUDIO_STOPPING)return;
    audio_stop_status *s=&c->stop_status;
    if(c->backend_fault || c->radio_lost || s->policy==AUDIO_STOP_CANCEL ||
       (s->phase!=AUDIO_STOP_TAIL_DONE && t>=s->drain_deadline_us)) {
        if(c->backend_fault)s->tail_result=c->backend_fault;
        else if(c->radio_lost || s->policy==AUDIO_STOP_CANCEL)s->tail_result=AUDIO_E_CANCELLED;
        else {
            s->tail_result=AUDIO_E_TIMEOUT;
            for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)if(c->rx[i].stop_tail)
                stop_failure_record(c,&c->rx[i],AUDIO_STOP_FAILURE_DRAIN_LIMIT,t,
                    c->next_sequence,c->next_playout,0,c->previous_sink_us);
        }
        clear_receive(c,t,c->backend_fault || c->radio_lost?AUDIO_STOP_TRACE_FAULT:
            s->policy==AUDIO_STOP_CANCEL?AUDIO_STOP_TRACE_POLICY_CANCEL:AUDIO_STOP_FAILURE_DRAIN_LIMIT);
    } else {
        for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)if(c->rx[i].state==1) {
            ++c->stats.rx_cancelled;++c->stats.rx_cancel_before;++s->cancel_before;
            if(c->rx[i].info.delivery.version==AUDIO_RX_LATE_COMPLETE_VERSION)
                ++c->stats.late_complete_cancel_before;
            c->rx[i].state=c->rx[i].stop_tail=0;--c->stats.rx_used;
        }
#ifdef AUDIO_RX_PENDING_MASK
        c->rx_pending=0;
#endif
        if(c->stats.rx_used && !c->callbacks.consume) {
            s->tail_result=AUDIO_E_UNSUPPORTED;clear_receive(c,t,AUDIO_STOP_TRACE_NO_CONSUMER);
        }
    }
    stop_tail_empty(c,t);
}
audio_result audio_backend_radio(audio_context *c,uint32_t generation,int lost)
{
    if(!c || (lost!=0 && lost!=1))return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t k=lock(c);audio_result r=AUDIO_OK;
    if(c->polling)r=AUDIO_E_CONTEXT;
    else if(generation!=c->generation)r=AUDIO_E_STALE;
    else if(c->backend_fault || (c->state!=AUDIO_STREAMING && c->state!=AUDIO_STOPPING &&
        !(c->state==AUDIO_READY && c->pending && c->operation==AUDIO_START)))r=AUDIO_E_STATE;
    else if(c->state==AUDIO_STOPPING) {
        if(lost)c->radio_lost=1; /* worker cancels tail; never reopens admission */
        else r=AUDIO_E_STATE;
    }
    else if(lost && !c->radio_lost) {
        uint8_t have=c->have_playout;
        clear_receive(c,0,AUDIO_STOP_TRACE_FAULT);c->have_playout=have; /* no STOP tail in STREAMING */
        c->radio_lost=1;c->sync_notice_loss=1;c->sync_notice_restore=0;
    } else if(!lost && c->radio_lost) {
        c->radio_lost=0;c->sync_notice_restore=1;c->rebuffering=1;c->rebuffer_ready=0;
    }
    unlock(c,k);return r;
}
static void clear_tx_quiescent(audio_context *c)
{
    c->tx_head=c->tx_tail=0;
    for (size_t i=0; i<AUDIO_TX_SLOTS; ++i) {
        c->tx[i].next_queued=0;
        if (c->tx[i].state && c->tx[i].state != 3) {
            c->tx[i].state = 3; c->tx[i].result = AUDIO_E_CANCELLED;
        }
    }
}
static void clear_quiescent(audio_context *c,uint64_t t)
{
    clear_tx_quiescent(c);clear_receive(c,t,AUDIO_STOP_TRACE_FAULT);c->sync=AUDIO_SYNC_NONE;
    c->radio_lost=c->sync_notice_loss=c->sync_notice_restore=0;
}
static void radio_poll(audio_context *c)
{
    uintptr_t k=lock(c);
    int lost=c->state==AUDIO_STREAMING && !c->backend_fault && c->sync_notice_loss;
    if(lost) { c->sync_notice_loss=0;c->sync=AUDIO_SYNC_LOST; }
    unlock(c,k);
    if(lost)notify(c,AUDIO_EVENT_SYNC,AUDIO_START,AUDIO_OK);
    k=lock(c);
    int restored=c->state==AUDIO_STREAMING && !c->backend_fault && !c->radio_lost && c->sync_notice_restore;
    if(restored) { c->sync_notice_restore=0;c->sync=AUDIO_SYNC_NONE; }
    unlock(c,k);
    if(restored)notify(c,AUDIO_EVENT_SYNC,AUDIO_START,AUDIO_OK);
}
static void tx_poll(audio_context *c);

static void control_poll(audio_context *c)
{
    uintptr_t k = lock(c);
    uint64_t progress_now=now(c);stop_tail_progress(c,progress_now);
    int quiet=c->pending && c->completed && c->completion==AUDIO_OK &&
        (c->operation==AUDIO_STOP || c->operation==AUDIO_RELEASE ||
         (c->operation==AUDIO_CONFIGURE && c->state==AUDIO_READY));
    /* Preserve an already latched quiescence certificate even when a separate
     * backend fault wins the public result. It must not strand safe TX copies. */
    if(c->backend_fault && c->state!=AUDIO_FAULTED && !quiet) {
        audio_result error=c->backend_fault;audio_operation op=c->pending?c->operation:AUDIO_STOP;
        c->pending=c->completed=0;c->state=AUDIO_FAULTED;c->sync=AUDIO_SYNC_LOST;
        clear_receive(c,progress_now,AUDIO_STOP_TRACE_FAULT); /* Never release native TX here. */
        unlock(c,k);notify(c,AUDIO_EVENT_FAULT,op,error);return;
    }
    if (!c->pending) { unlock(c,k); return; }
    audio_operation op = c->operation;
    uint32_t gen = c->generation, token = c->token;
    audio_pcm_format fmt = c->pending_format;
    uint64_t t=now(c);
    /* A queued request that expired before dispatch must not start new work. */
    if (!c->dispatched && t<c->operation_deadline) {
        c->dispatched = 1; unlock(c,k);
        audio_result r = c->backend.request(c->backend.user, op, gen, token, &fmt);
        if (r != AUDIO_OK) { (void)audio_backend_complete(c,gen,token,r); }
        k = lock(c);
    }
    t=now(c); /* request may complete synchronously after spending task time */
    if (!c->backend_fault && !c->completed && t<c->operation_deadline) { unlock(c,k); return; }
    audio_result r=c->backend_fault?c->backend_fault:
        t>=c->operation_deadline?AUDIO_E_TIMEOUT:c->completed?c->completion:AUDIO_E_TIMEOUT;
    quiet=c->completed && c->completion==AUDIO_OK &&
        (op==AUDIO_STOP || op==AUDIO_RELEASE || (op==AUDIO_CONFIGURE && c->state==AUDIO_READY));
    if(quiet) {
        /* A matching successful backend completion certifies native quiescence,
         * even when too late for public success. Retire copies only on that
         * certificate, never because the deadline expired. Keep pending during
         * callbacks; generation/format are not published until they return. */
        if(op==AUDIO_STOP)clear_tx_quiescent(c);
        else clear_quiescent(c,t);
        unlock(c,k);tx_poll(c);k=lock(c);
        t=now(c);
        if(op==AUDIO_STOP && !c->stop_status.native_quiet) {
            c->stop_status.native_quiet=1;c->stop_status.tx_retired_us=t;
        }
        if(c->backend_fault)r=c->backend_fault;
        else if(t>=c->operation_deadline)r=AUDIO_E_TIMEOUT;
        if(r==AUDIO_OK && c->generation==UINT32_MAX)r=AUDIO_E_RESOURCE;
    }
    if(op==AUDIO_STOP && r==AUDIO_OK) {
        stop_tail_progress(c,t);
        if(c->stop_status.phase!=AUDIO_STOP_TAIL_DONE) {unlock(c,k);return;}
    }
    /* Native quiescence is independent of a producer still executing outside
     * this lock. Let it return; never publish STOP/RELEASE/reconfigure success
     * or reuse the generation while its owned attempt can still touch data.
     * The ORIGINAL operation deadline faults instead of force-clearing it. */
    if(quiet && r==AUDIO_OK && c->source_borrows) {unlock(c,k);return;}
    if(r==AUDIO_OK) {
        switch(op) {
        case AUDIO_DISCOVER: c->state=AUDIO_DISCOVERED;break;
        case AUDIO_CONFIGURE:
            if(quiet) {
                /* READY reconfiguration replaced the retained channel. */
                c->stop_status.channel_associated=0;
                ++c->generation;
            }
            c->format=c->pending_format;c->state=AUDIO_CONFIGURED;break;
        case AUDIO_ENABLE: c->state=AUDIO_READY;break;
        case AUDIO_START:
            memset(&c->first_core_fault,0,sizeof(c->first_core_fault));
            c->state=AUDIO_STREAMING;c->streaming_since=c->last_rx_us=t;
            if(c->stop_status.channel_associated)c->stop_status.restarted_us=t;
            break;
        case AUDIO_STOP: case AUDIO_RELEASE:
            clear_receive(c,t,AUDIO_STOP_TRACE_FAULT);c->sync=AUDIO_SYNC_NONE;
            c->radio_lost=c->sync_notice_loss=c->sync_notice_restore=0;
            if(op==AUDIO_STOP) {c->stop_status.completed_us=t;c->stop_status.channel_associated=1;}
            else if(c->stop_status.channel_associated) {
                c->stop_status.released_us=t;c->stop_status.channel_associated=0;
            }
            ++c->generation;c->state=op==AUDIO_STOP?AUDIO_READY:AUDIO_DISCONNECTED;break;
        }
    } else if(quiet || c->backend_fault || op==AUDIO_STOP || op==AUDIO_RELEASE || r==AUDIO_E_TIMEOUT) {
        /* A request or sent callback can fail after the initial drain check.
         * As at poll entry, a backend fault overrides a finished tail. A
         * later control timeout alone does not change its local result. */
        if(op==AUDIO_STOP && (c->backend_fault || c->stop_status.phase!=AUDIO_STOP_TAIL_DONE))
            c->stop_status.tail_result=r;
        if(r==AUDIO_E_TIMEOUT && !c->backend_fault) {
            core_fault_record(c,AUDIO_FAULT_CONTROL_TIMEOUT,r,t);c->backend_fault=AUDIO_E_TIMEOUT;
        }
        c->state=AUDIO_FAULTED; /* Without a certificate, native TX stays held. */
        /* Preserve an operation-deadline fault for the coordinator's next
         * poll, just as the streaming watchdog does. Otherwise it sees only
         * FAULTED + no cause and incorrectly substitutes STATE. This is a
         * reason latch, never a native retirement/cancellation certificate. */
        clear_receive(c,t,AUDIO_STOP_TRACE_FAULT);c->sync=AUDIO_SYNC_LOST;
        if(op==AUDIO_STOP)stop_tail_empty(c,t);
    } else if(op==AUDIO_START) {
        /* Early receive copies cannot survive a rejected START. */
        clear_receive(c,t,AUDIO_STOP_TRACE_FAULT);
        c->radio_lost=c->sync_notice_loss=c->sync_notice_restore=0;
    }
    c->pending=0;c->completed=0;
    audio_event_type type=r==AUDIO_OK?AUDIO_EVENT_COMPLETE:
        c->state==AUDIO_FAULTED?AUDIO_EVENT_FAULT:AUDIO_EVENT_FAILED;
    unlock(c,k);notify(c,type,op,r);
}

#ifdef WS63_AUDIO_PCM_CORE_SCAN
#if UINTPTR_MAX == UINT32_MAX
_Static_assert(offsetof(audio_context,backend)==0 && offsetof(audio_backend,lock)==12 &&
    offsetof(audio_backend,unlock)==16,"RV32 core scan primitive layout");
#endif
/* Only bounded slot-state reads share an exclusion interval. Return with the
 * original lock held for the normal per-slot work; no clock, payload copy or
 * callback runs in this scan. Restore between groups even if all slots idle. */
static __attribute__((noinline)) size_t core_scan_tx(audio_context *c,size_t at,uintptr_t *key)
{
    while(at<AUDIO_TX_SLOTS) {
        *key=lock(c);
        for(unsigned n=0;n<4u && at<AUDIO_TX_SLOTS;++n,++at)
            if(c->tx[at].state==1 || c->tx[at].state==3)return at;
        unlock(c,*key);
    }
    return AUDIO_TX_SLOTS; /* No lock is held. */
}
static __attribute__((noinline)) size_t core_scan_rx(audio_context *c,size_t at,uintptr_t *key)
{
    while(at<AUDIO_RX_SLOTS) {
        *key=lock(c);
        for(unsigned n=0;n<4u && at<AUDIO_RX_SLOTS;++n,++at)
            if(c->rx[at].state==1)return at;
        unlock(c,*key);
    }
    return AUDIO_RX_SLOTS;
}
#endif

/* Caller holds the lock for a completed slot. Release before application
 * code can request STOP or submit again. Both TX polls share this ledger. */
static inline __attribute__((always_inline)) void tx_complete(audio_context *c,audio_tx_slot *s,uintptr_t k)
{
    audio_result r = s->result; uint32_t ticket = s->ticket;
    audio_stream_handle h = {s->generation,1};
    s->state = 0;s->source=(audio_tx_source_stamp){0}; c->stats.tx_used--; c->stats.credits++;
    if (r == AUDIO_OK) { c->stats.tx_completed++; }
    else if (r == AUDIO_E_CANCELLED) { c->stats.tx_cancelled++; }
    else if (r == AUDIO_E_TIMEOUT) { c->stats.tx_expired++; }
    else if (r == AUDIO_E_TX_UNCONFIRMED) { c->stats.tx_unconfirmed++; }
    else { c->stats.tx_failed++; }
    unlock(c,k);
    if (c->callbacks.sent) { c->callbacks.sent(c->callbacks.user,h,ticket,r); }
}

static void tx_poll(audio_context *c)
{
    uint32_t through=UINT32_MAX;
    int corrupt=0;
    for (size_t at=0; at<AUDIO_TX_SLOTS;) {
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && !defined(WS63_AUDIO_PCM_CORE_SCAN)
        /* First-free allocation charges one credit under the same lock.
         * Filling index N would require N charged slots and one credit
         * left. Only the immutable capacity bounds the reachable prefix,
         * never tx_used. Scan the whole pool after an order fault. */
        if(at==c->backend.tx_credits && !corrupt)break;
#endif
#ifdef WS63_AUDIO_PCM_CORE_SCAN
        uintptr_t k=0;at=core_scan_tx(c,at,&k);if(at==AUDIO_TX_SLOTS)break;
#else
        uintptr_t k = lock(c);
#endif
        audio_tx_slot *s = &c->tx[at++];
        if (s->state == 1) {
            /* A callback can refill even the slot just visited. Tickets never
             * wrap. Leave later submissions for the next Host turn, but still
             * retire completions and honour STOP/fault cancellation. */
            if(corrupt || (s->ticket>through && c->state==AUDIO_STREAMING && !c->backend_fault)) {
                unlock(c,k);continue;
            }
            /* The scan finds work, not its order. Revisit this position if a
             * different slot owns the oldest ticket. Each pop removes one
             * distinct handoff from the bounded batch. */
#ifdef WS63_AUDIO_PCM_CORE_SCAN
            /* Do not touch a fifth slot under the scan lock. Only this poll
             * can pop the head. A producer may append during the handoff. */
            if(c->tx_head!=at) {
                unlock(c,k);k=lock(c);
            }
#endif
            unsigned head=c->tx_head;
            if(!head || head>AUDIO_TX_SLOTS || !c->tx_tail || c->tx_tail>AUDIO_TX_SLOTS ||
               c->tx[head-1u].state!=1 || c->tx[head-1u].ticket>s->ticket ||
               c->tx[head-1u].next_queued>AUDIO_TX_SLOTS || c->tx[head-1u].next_queued==head ||
               (!c->tx[head-1u].next_queued != (head==c->tx_tail))) {
                /* Never lend a corrupt index or retire a possibly native copy. */
                if(!c->backend_fault) {
                    core_fault_record(c,AUDIO_FAULT_TX_ORDER,AUDIO_E_DATA,0);
                    c->backend_fault=AUDIO_E_DATA;
                }
                corrupt=1; /* Keep scanning for independent state-3 completions. */
                unlock(c,k);continue;
            }
            if(head!=at)--at;
            s=&c->tx[head-1u];
            c->tx_head=s->next_queued;
            if(!c->tx_head)c->tx_tail=0;
            s->next_queued=0;
            /* Earlier completion callbacks may have taken arbitrary task time.
             * One fresh sample at the locked handoff gates expiry and timestamps
             * dispatch. The backend still checks its later deadline. */
            uint64_t dispatch=now(c);
            if (c->backend_fault || c->state != AUDIO_STREAMING) {
                s->state = 3; s->result = AUDIO_E_CANCELLED;
            } else if (dispatch >= s->deadline_us) {
                s->state = 3; s->result = AUDIO_E_TIMEOUT;
            } else {
                s->state = 2;
                if(dispatch<s->submitted_us || c->stats.tx_dispatch_samples==UINT64_MAX ||
                   dispatch-s->submitted_us>UINT64_MAX-c->stats.tx_dispatch_sum_us) {
                    if(c->stats.tx_dispatch_invalid!=UINT64_MAX)++c->stats.tx_dispatch_invalid;
                } else {
                    uint64_t delay=dispatch-s->submitted_us;
                    ++c->stats.tx_dispatch_samples;c->stats.tx_dispatch_sum_us+=delay;
                    if(delay>c->stats.tx_dispatch_max_us)c->stats.tx_dispatch_max_us=delay;
                }
                uint32_t ticket=s->ticket, gen=s->generation;
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
                (void)ws63_audio_source_dispatch(c,gen,ticket,dispatch);
#endif
                unlock(c,k);
                audio_result r = c->backend.transmit(c->backend.user,gen,ticket,s->data,c->format.sdu_bytes,s->deadline_us);
                if (r != AUDIO_OK) { (void)audio_backend_tx_done(c,gen,ticket,r); }
                k = lock(c);
            }
        }
        if (s->state != 3) { unlock(c,k); continue; }
        /* Producers can append during transmit while all existing copies
         * remain charged. Freeze before the first reuse, not at poll entry:
         * at most AUDIO_TX_SLOTS copies can enter this handoff batch. */
        if(through==UINT32_MAX)through=c->ticket;
        tx_complete(c,s,k);
    }
}

/* Local residence is a lower bound on end-to-end age even without a remote
 * clock calibration. Never play a copy already older than the full budget.
 * This does not establish E2E timing or discipline the digital sink clock.
 * Subtract before comparing uncertainty to avoid overflowing an age sum. */
static int rx_past_deadline(const audio_rx_slot *s,uint64_t t)
{
    if(t<s->arrival_us || t-s->arrival_us>100000u)return 1;
    if(s->info.time_quality!=AUDIO_TIME_CALIBRATED)return 0;
    return s->info.reference_us>t || s->info.time_error_us>100000u ||
        t-s->info.reference_us>100000u-s->info.time_error_us;
}

static void playout_poll(audio_context *c)
{
    uintptr_t k=lock(c);
    if(c->playout_observed) {
        c->playout_observed=0;
        if((c->backend.capabilities&AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT) &&
           !c->rebuffering && !c->radio_lost && !c->backend_fault && c->state==AUDIO_STREAMING) {
            int32_t shift=0;++c->stats.receive_clock_observations;
            audio_result r=audio_receive_clock_adjust(&c->receive_clock,c->playout_observed_sequence,
                &c->receive_clock.pending,c->next_sequence,c->format.interval_us,now(c),&c->next_playout,&shift);
            if(r!=AUDIO_OK)++c->stats.receive_clock_ignored;
            else if(shift<0)c->stats.receive_clock_advance_us+=(uint32_t)(-shift);
            else c->stats.receive_clock_delay_us+=(uint32_t)shift;
        } else if(!c->playout_observed_local || c->rebuffering || c->radio_lost ||
           c->backend_fault || c->state!=AUDIO_STREAMING) {
            c->playout_clock=(audio_playout_clock){0};
        } else if(c->backend.capabilities&AUDIO_BACKEND_PLAYOUT_TRACKING_EXPERIMENT) {
            int32_t shift=0;audio_playout_reject_reason reason=AUDIO_PLAYOUT_ARGUMENT;
            /* Capture pre-adjust reference: GAP may re-anchor it even though
             * the observation is rejected. No PCM/native ownership is saved. */
            audio_playout_clock previous=c->playout_clock;
            uint64_t due=c->next_playout,observed=now(c);
            ++c->stats.playout_observations;
            audio_result r=audio_playout_adjust(&c->playout_clock,c->playout_observed_sequence,
                c->playout_observed_us,observed,c->next_sequence,c->format.interval_us,&c->next_playout,&shift,&reason);
            if(r!=AUDIO_OK) {
                ++c->stats.playout_ignored;
                unsigned index=(unsigned)reason<AUDIO_PLAYOUT_REJECT_COUNT?reason:AUDIO_PLAYOUT_ARGUMENT;
                ++c->stats.playout_reject[index];
                if(!(c->playout_sample_mask&(1u<<index))) {
                    audio_playout_reject_sample *s=&c->playout_samples[index];
                    s->arrival_us=c->playout_observed_us;s->observed_us=observed;
                    s->previous_us=previous.arrival_us;s->due_us=due;
                    s->observation=c->stats.playout_observations;s->generation=c->generation;
                    s->period_us=c->format.interval_us;s->fraction=previous.fraction;
                    s->sequence=c->playout_observed_sequence;s->next_sequence=c->next_sequence;
                    s->previous_sequence=previous.sequence;s->previous_valid=previous.valid;s->reason=(uint8_t)index;
                    c->playout_sample_mask|=(uint8_t)(1u<<index);
                }
            }
            else if(shift<0)c->stats.playout_advance_us+=(uint32_t)(-shift);
            else c->stats.playout_delay_us+=(uint32_t)shift;
        }
    }
    unlock(c,k);
}

#ifdef AUDIO_RX_PENDING_MASK
/* Input is a nonzero 16-bit suffix. Keep the scan bounded inside the
 * existing lock without an out-of-line compiler support call on RV32. */
static inline __attribute__((always_inline)) unsigned pending_offset(unsigned bits)
{
    unsigned offset=0;
    if(!(bits&0xffu)) { offset+=8u;bits>>=8; }
    if(!(bits&0x0fu)) { offset+=4u;bits>>=4; }
    if(!(bits&0x03u)) { offset+=2u;bits>>=2; }
    return offset+!(bits&1u);
}
#endif
#ifdef WS63_AUDIO_PCM_RX_TASK_DISPATCH
static __attribute__((noinline)) void rx_poll(audio_context *c)
#else
static void rx_poll(audio_context *c)
#endif
{
    for (size_t i=0; i<AUDIO_RX_SLOTS; ++i) {
#ifdef WS63_AUDIO_PCM_CORE_SCAN
        uintptr_t k=0;i=core_scan_rx(c,i,&k);if(i==AUDIO_RX_SLOTS)break;
        audio_rx_slot *s=&c->rx[i];
#else
        uintptr_t k = lock(c);
#ifdef AUDIO_RX_PENDING_MASK
        /* Skip the empty prefix under this slot's lock. Never carry a mask
         * across an unlock. A refill below i still waits for the next poll. */
        unsigned bits=(c->rx_pending&AUDIO_RX_PENDING_MASK)>>i;
        if(!bits) { unlock(c,k);break; }
        i+=pending_offset(bits);
#endif
        audio_rx_slot *s = &c->rx[i];
#endif
        if (c->backend_fault || c->radio_lost || c->state != AUDIO_STREAMING || s->state != 1) { unlock(c,k); continue; }
        uint64_t t=now(c);
        int delta=seq_delta(s->info.sequence,c->next_sequence);
        int expired = !c->rebuffering && delta<0;
        /* sink_poll has not advanced the absolute playout cursor yet. Project
         * the same bounded catch-up here so a slow previous callback cannot
         * cause delivery of copies whose playout opportunity has passed. */
        /* The slot closes at (delta+1)*period. Compare elapsed time so
         * the absolute clock cannot overflow. delta is at most 32767. */
        if(!c->rebuffering && c->have_playout && t>=c->next_playout && delta>=0 &&
           t-c->next_playout >= (uint64_t)(delta+1)*c->format.interval_us)expired=1;
        if (rx_past_deadline(s,t) ||
            (s->info.time_quality == AUDIO_TIME_CALIBRATED && t-s->info.reference_us >= 100000)) { expired=1; }
        int late=s->info.delivery.version==AUDIO_RX_LATE_COMPLETE_VERSION;
        audio_result late_result=late?late_receive_window(c,&s->info,t):AUDIO_OK;
        if(late_result!=AUDIO_OK)expired=1;
        if (expired) { c->stats.rx_expire_before++;s->state=0; c->stats.rx_used--; c->stats.rx_late++;
#ifdef AUDIO_RX_PENDING_MASK
            c->rx_pending&=(uint16_t)~(1u<<i);
#endif
            if(late) {
                ++c->stats.late_complete_expire_before;
                ++c->stats.late_complete_refused_before;
                if(late_result==AUDIO_E_TIMEOUT)++c->stats.late_complete_budget_before;
            }
            unlock(c,k); continue; }
        audio_stream_handle h = {c->generation,2};
        /* The slot remains occupied through the callback; ingress cannot reuse. */
        c->rx_borrowed=(uint8_t)(i+1u);unlock(c,k);
        if (c->callbacks.receive) { c->callbacks.receive(c->callbacks.user,h,s->data,&s->info); }
        k=lock(c);c->rx_borrowed=0;s->state=2; c->stats.rx_delivered++; c->stats.rx_bytes+=s->info.length;
#ifdef AUDIO_RX_PENDING_MASK
        c->rx_pending&=(uint16_t)~(1u<<i);
#endif
        if(late)++c->stats.late_complete_dispatched;
        unlock(c,k);
    }
}

#ifdef WS63_AUDIO_PCM_RX_TASK_DISPATCH
audio_result audio_backend_poll_rx(audio_context *c,uint32_t generation)
{
    if(!c || !generation)return AUDIO_E_ARGUMENT;
    if(isr(c)) {
        uintptr_t k=lock(c);++c->stats.rx_task_calls;++c->stats.rx_task_context;unlock(c,k);
        return AUDIO_E_CONTEXT;
    }
    uintptr_t k=lock(c);++c->stats.rx_task_calls;
    if(generation!=c->generation) {++c->stats.rx_task_stale;unlock(c,k);return AUDIO_E_STALE;}
    if(c->polling) {++c->stats.rx_task_busy;unlock(c,k);return AUDIO_E_BUSY;}
    if(c->state!=AUDIO_STREAMING || c->backend_fault || c->radio_lost || c->sync_notice_loss || c->sync_notice_restore) {
        ++c->stats.rx_task_state;unlock(c,k);return AUDIO_E_BUSY;
    }
    uint64_t before=now(c),delivered=c->stats.rx_delivered;
    if(!before || before<c->poll_time) {++c->stats.rx_task_errors;unlock(c,k);return AUDIO_E_DATA;}
    c->polling=1;unlock(c,k);
    rx_poll(c); /* Same owned slots, fresh per-slot clock and callback contract. */
    k=lock(c);uint64_t after=now(c),count=c->stats.rx_delivered-delivered;
    c->polling=0;
    if(count>AUDIO_RX_SLOTS || generation!=c->generation) {
        ++c->stats.rx_task_errors;unlock(c,k);return AUDIO_E_DATA;
    }
    c->stats.rx_task_delivered+=count; /* A later bad clock cannot undo callbacks. */
    if(after<before) {++c->stats.rx_task_errors;unlock(c,k);return AUDIO_E_DATA;}
    ++c->stats.rx_task_runs;
    if(!c->stats.rx_task_first_generation)c->stats.rx_task_first_generation=generation;
    c->stats.rx_task_last_generation=generation;
    if(after-before>c->stats.rx_task_max_us)c->stats.rx_task_max_us=after-before;
    unlock(c,k);return AUDIO_OK;
}
#endif

audio_result audio_backend_rx_returned(audio_context *c,audio_stream_handle h,const audio_rx_info *info)
{
    if(!c || !info || h.id!=2)return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    const audio_rx_delivery *d=&info->delivery;
    if(info->status!=AUDIO_RX_VALID || !d->completion_valid || !d->complete_before_us ||
       d->complete_after_us<d->complete_before_us ||
       (d->version!=AUDIO_RX_RECEIVE_BUDGET_VERSION && d->version!=AUDIO_RX_LATE_COMPLETE_VERSION))return AUDIO_E_DATA;
    uintptr_t k=lock(c);
    if(h.generation!=c->generation){unlock(c,k);return AUDIO_E_STALE;}
    if(!c->callbacks.receive){unlock(c,k);return AUDIO_E_STATE;}
    for(unsigned i=0;i<AUDIO_RX_SLOTS;i++) {
        const audio_rx_slot *s=&c->rx[i];const audio_rx_info *q=&s->info;const audio_rx_delivery *e=&q->delivery;
        /* state2 is published only after the registered application callback
         * returns. Absolute completion stamps distinguish sequence wrap/reuse;
         * the caller still owns the original full native group separately. */
        if(s->state==2 && q->sequence==info->sequence && q->length==info->length && q->status==info->status &&
           q->time_quality==info->time_quality && q->reference_us==info->reference_us && q->time_error_us==info->time_error_us &&
           e->version==d->version && e->completion_valid==d->completion_valid &&
           e->complete_before_us==d->complete_before_us && e->complete_after_us==d->complete_after_us &&
           e->target_us==d->target_us && e->deadline_us==d->deadline_us &&
           e->projection.schedule_epoch==d->projection.schedule_epoch && e->projection.mapping_sequence==d->projection.mapping_sequence) {
            unlock(c,k);return AUDIO_OK;
        }
    }
    unlock(c,k);return AUDIO_E_BUSY;
}

static audio_result sink_poll(audio_context *c,uint32_t due_generation)
{
    static const uint8_t silence[AUDIO_MAX_SDU] = {0};
    /* Never run unbounded catch-up or burst stale PCM after worker starvation. */
    uintptr_t k=lock(c);
    /* RX and completion callbacks have returned. Never backdate consumption
     * or calibrated deadline accounting to this poll's entry timestamp. */
    uint64_t t=now(c);
    /* An early task pass may serve only an already delivered, on-axis
     * slot. Use this SAME lock and fresh sample. Do not move the playback
     * cursor for a miss, catch-up, sync change or an asynchronous STOP. */
    if(due_generation) {
        if(c->generation!=due_generation){unlock(c,k);return AUDIO_E_STALE;}
        if(c->polling || c->rx_borrowed || c->sink_borrowed || c->pending || c->completed ||
           c->state!=AUDIO_STREAMING || c->sync_notice_loss || c->sync_notice_restore ||
           c->radio_lost || c->backend_fault || c->rebuffering || !c->have_playout ||
           !c->callbacks.consume || !t || t<c->poll_time || t<c->next_playout ||
           t-c->next_playout>=c->format.interval_us) {
            unlock(c,k);return AUDIO_E_BUSY;
        }
    }
    /* A callback may have requested STOP after control_poll. Settle copies
     * and the drain deadline before advancing the playback cursor. */
    if(c->state==AUDIO_STOPPING)stop_tail_progress(c,t);
    uint64_t previous_sink=c->previous_sink_us;
    if(!due_generation)c->previous_sink_us=t;
    int draining=c->state==AUDIO_STOPPING && c->stop_status.policy==AUDIO_STOP_DRAIN &&
        c->stop_status.phase==AUDIO_STOPPING_DRAIN;
    if((c->state==AUDIO_STREAMING || draining) && c->rebuffering && c->rebuffer_ready && t>=c->rebuffer_due && !c->radio_lost) {
        c->next_sequence=c->rebuffer_sequence;c->next_playout=c->rebuffer_due;
        c->have_playout=1;c->rebuffering=c->rebuffer_ready=0;
    }
    if (c->backend_fault || (c->state != AUDIO_STREAMING && !draining) ||
        !c->have_playout || t<c->next_playout) { unlock(c,k); return AUDIO_E_BUSY; }
    uint16_t axis_sequence=c->next_sequence;uint64_t axis_due=c->next_playout;
    /* A normal wake still belongs to the current absolute slot. Keep the
     * full-width quotient for actual catch-up, including slow callbacks. */
    uint64_t elapsed=t-c->next_playout, missed=0;
    if (elapsed>=c->format.interval_us) {
        missed=elapsed/c->format.interval_us;
        c->stats.consumer_skipped += missed;
        c->next_sequence = (uint16_t)(c->next_sequence + missed);
        c->next_playout += missed*c->format.interval_us;
    }
    audio_rx_slot *selected = NULL;
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
    unsigned zero_index=UINT_MAX,zero_match=0,zero_used=c->stats.rx_used;
    for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)if(c->rx[i].state && c->rx[i].info.sequence==c->next_sequence)
        zero_match=c->rx[i].state;
#endif
    for (size_t i=0; !c->radio_lost && !c->rebuffering && i<AUDIO_RX_SLOTS; ++i) {
        audio_rx_slot *s=&c->rx[i];
        if (!s->state) { continue; }
        int delta=seq_delta(s->info.sequence,c->next_sequence);
        if(due_generation && (delta<0 || (!delta && s->state!=2))) {unlock(c,k);return AUDIO_E_BUSY;}
        if (delta<0) {
            if(s->stop_tail) {
                stop_failure_record(c,s,AUDIO_STOP_FAILURE_CURSOR,t,axis_sequence,axis_due,missed,previous_sink);
                stop_trace_mark(c,s,AUDIO_STOP_TRACE_EXPIRED,AUDIO_STOP_FAILURE_CURSOR,t);
                ++c->stop_status.expired;c->stop_status.tail_result=AUDIO_E_TIMEOUT;s->stop_tail=0;
            }
            if(s->state==1)++c->stats.rx_expire_before;else ++c->stats.rx_expire_after;
            if(s->info.delivery.version==AUDIO_RX_LATE_COMPLETE_VERSION) {
                if(s->state==1)++c->stats.late_complete_expire_before;
                else ++c->stats.late_complete_expire_after;
            }
            s->state=0; c->stats.rx_used--; c->stats.rx_late++;
#ifdef AUDIO_RX_PENDING_MASK
            c->rx_pending&=(uint16_t)~(1u<<i);
#endif
        } else if (s->state==2 && s->info.sequence==c->next_sequence) { selected=s; }
    }
    if(due_generation) {
        if(!selected || selected->stop_tail || rx_past_deadline(selected,t)) {
            unlock(c,k);return AUDIO_E_BUSY;
        }
        c->polling=1;c->previous_sink_us=t;
    } else if (selected && rx_past_deadline(selected,t)) {
        if(selected->stop_tail) {
            stop_failure_record(c,selected,AUDIO_STOP_FAILURE_FRAME_DEADLINE,t,axis_sequence,axis_due,missed,previous_sink);
            stop_trace_mark(c,selected,AUDIO_STOP_TRACE_EXPIRED,AUDIO_STOP_FAILURE_FRAME_DEADLINE,t);
            ++c->stop_status.expired;c->stop_status.tail_result=AUDIO_E_TIMEOUT;selected->stop_tail=0;
        }
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
        zero_match=3; /* matching copy was present but consumption expired */
#endif
        c->stats.rx_expire_after++;
        if(selected->info.delivery.version==AUDIO_RX_LATE_COMPLETE_VERSION)++c->stats.late_complete_expire_after;
        selected->state=0; c->stats.rx_used--; c->stats.rx_late++; c->stats.latency_over_deadline++;
        selected=NULL;
    }
    uint16_t seq=c->next_sequence++, size=c->format.sdu_bytes;
    uint64_t due=c->next_playout; c->next_playout+=c->format.interval_us;
    if (selected) {
        c->stats.consumed++;
        if(selected->info.delivery.version==AUDIO_RX_LATE_COMPLETE_VERSION)++c->stats.late_complete_sink_selected;
        if(c->backend.capabilities&AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT) {
            uint64_t age=t-selected->info.delivery.complete_before_us;
            if(!c->stats.receive_cache_samples || age<c->stats.receive_cache_min_us)c->stats.receive_cache_min_us=age;
            ++c->stats.receive_cache_samples;
            if(age>c->stats.receive_cache_max_us)c->stats.receive_cache_max_us=age;
            if(age>selected->info.delivery.receive_buffer_us)++c->stats.receive_cache_over_target;
            if(t-due>c->stats.consume_tardiness_max_us)c->stats.consume_tardiness_max_us=t-due;
        }
        uint64_t local=t-selected->arrival_us;
        if (local>c->stats.local_residence_max_us) { c->stats.local_residence_max_us=local; }
        if (selected->info.time_quality==AUDIO_TIME_CALIBRATED) {
            uint64_t upper=t-selected->info.reference_us+selected->info.time_error_us;
            c->stats.latency_verified++;
            if (upper>c->stats.latency_upper_max_us) { c->stats.latency_upper_max_us=upper; }
        } else { c->stats.latency_unverified++; }
    } else if(!draining) {
        c->stats.zero_filled++;
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
        zero_index=audio_zero_decision_locked(c,t,missed,zero_match,zero_used);
#endif
    }
    if(draining && !selected) {
        stop_tail_empty(c,t); /* A skipped or expired slot may have been last. */
        unlock(c,k);return AUDIO_E_BUSY; /* no synthetic STOP tail */
    }
    int observe_return=selected && (c->backend.capabilities&AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT);
    int tail=selected && selected->stop_tail;
    if(selected)c->sink_borrowed=(uint8_t)(selected-c->rx+1);
    unlock(c,k);
    uint64_t enter=(observe_return || tail)?now(c):0;
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
    uint64_t zero_enter=zero_index!=UINT_MAX?now(c):0;
#endif
    if (c->callbacks.consume) { c->callbacks.consume(c->callbacks.user,selected?selected->data:silence,size,seq,due,!selected); }
    uint64_t returned=(observe_return || tail)?now(c):0;
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
    if(zero_index!=UINT_MAX) {
        uint64_t zero_return=now(c);k=lock(c);
        audio_zero_return_locked(c,zero_index,zero_enter,zero_return,c->callbacks.consume!=NULL);
        unlock(c,k);
    }
#endif
    if (selected) {
        k=lock(c);
        c->sink_borrowed=0;
        if(tail && c->callbacks.consume) {
            if(enter<t || returned<enter)c->stop_status.clock_valid=0;
            if(returned<due || returned>=c->stop_status.drain_deadline_us || rx_past_deadline(selected,returned)) {
                stop_failure_record(c,selected,AUDIO_STOP_FAILURE_CONSUME_RETURN,returned,seq,due,0,previous_sink);
                c->stop_status.tail_result=AUDIO_E_TIMEOUT;
                stop_trace_mark(c,selected,AUDIO_STOP_TRACE_CONSUMED,AUDIO_STOP_FAILURE_CONSUME_RETURN,returned);
            }
            else stop_trace_mark(c,selected,AUDIO_STOP_TRACE_CONSUMED,0,returned);
            ++c->stop_status.consumed;c->stop_status.last_consume_due_us=due;
            c->stop_status.last_consume_us=returned;
            if(returned>=due && returned-due>c->stop_status.consume_tardiness_max_us)
                c->stop_status.consume_tardiness_max_us=returned-due;
        }
        if(c->callbacks.consume && selected->info.delivery.version==AUDIO_RX_LATE_COMPLETE_VERSION)
            ++c->stats.late_complete_sink_returned;
        if(observe_return) {
            if(!c->callbacks.consume || enter<t || returned<enter || returned<selected->info.delivery.complete_after_us) {
                ++c->stats.consume_return_invalid;
            } else {
                uint64_t age=returned-selected->info.delivery.complete_before_us;
                if(!c->stats.consume_return_samples || age<c->stats.consume_return_cache_min_us)c->stats.consume_return_cache_min_us=age;
                ++c->stats.consume_return_samples;
                if(age>c->stats.consume_return_cache_max_us)c->stats.consume_return_cache_max_us=age;
                if(age>selected->info.delivery.receive_buffer_us)++c->stats.consume_return_over_target;
                if(returned-due>c->stats.consume_return_tardiness_max_us)c->stats.consume_return_tardiness_max_us=returned-due;
                if(returned-enter>c->stats.consume_callback_max_us)c->stats.consume_callback_max_us=returned-enter;
            }
        }
        selected->state=selected->stop_tail=0;c->stats.rx_used--;
        /* Backend STOP can finish in a later poll, past the drain limit.
         * Preserve the callback's actual return and any recorded timeout. */
        if(tail)stop_tail_empty(c,returned);
        if(due_generation)c->polling=0;
        unlock(c,k);
    }
    return AUDIO_OK;
}

#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_TASK_DISPATCH)
audio_result audio_backend_consume_due(audio_context *c,uint32_t generation)
{
    if(!c || !generation)return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    return sink_poll(c,generation);
}
#endif

/* Called with the core lock held at a fresh task-poll entry. */
static void receive_watchdog(audio_context *c,uint64_t t)
{
    if(c->state==AUDIO_STREAMING && c->callbacks.receive && !c->backend_fault &&
       t>=c->last_rx_us && t-c->last_rx_us>=1000000u) {
        core_fault_record(c,AUDIO_FAULT_RX_WATCHDOG,AUDIO_E_TIMEOUT,t);c->backend_fault=AUDIO_E_TIMEOUT;
    }
}

audio_result audio_poll(audio_context *c)
{
    if (!c) { return AUDIO_E_ARGUMENT; }
    if (isr(c)) { return AUDIO_E_CONTEXT; }
    uintptr_t k=lock(c);
    if (c->polling) { unlock(c,k); return AUDIO_E_CONTEXT; }
    uint64_t t=now(c);
    if (t<c->poll_time) { unlock(c,k); return AUDIO_E_ARGUMENT; }
    /* Duplex receive watchdog, independent of valid native radio observations.
     * STARVED at100ms remains recoverable;1s without accepted media requests
     * the existing fault/retirement path. Never return borrowed TX credits here.
     * An ISR may have admitted newer media after this poll captured its clock. */
    receive_watchdog(c,t);
    c->poll_time=t; c->polling=1; unlock(c,k);
    /* Retire the due consumption first. An RX-driven wake may already be past
     * that cursor; rejecting its clock observation before advancing the cursor
     * can suppress tracking indefinitely. Only future playback is slewed. */
    control_poll(c); radio_poll(c); tx_poll(c); rx_poll(c); (void)sink_poll(c,0); playout_poll(c);
    k=lock(c);
    int finish_stop=c->state==AUDIO_STOPPING && c->pending && c->completed;
    unlock(c,k);
    if(finish_stop)control_poll(c); /* final tail returned; no recursive poll */
    k=lock(c);
    t=now(c); /* Includes time spent in all task callbacks above. */
    audio_sync_state previous=c->sync;
    if (c->state==AUDIO_STREAMING) {
        c->sync=audio_rx_sync_at(c,t);
    }
    int changed=c->sync!=previous; unlock(c,k);
    if (changed) { notify(c,AUDIO_EVENT_SYNC,AUDIO_START,AUDIO_OK); }
    k=lock(c); c->polling=0; unlock(c,k); return AUDIO_OK;
}

audio_result audio_backend_poll_tx(audio_context *c,uint32_t generation)
{
    if(!c)return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t k=lock(c);
    if(c->polling){unlock(c,k);return AUDIO_E_CONTEXT;}
    if(generation!=c->generation){unlock(c,k);return AUDIO_E_STALE;}
    uint64_t t=now(c);
    if(t<c->poll_time){unlock(c,k);return AUDIO_E_ARGUMENT;}
    /* Same fresh watchdog/control gate as the full poll. In particular a
     * source flush must not bypass pending STOP, fault or the RX watchdog. */
    receive_watchdog(c,t);
    c->poll_time=t;c->polling=1;unlock(c,k);
    control_poll(c);tx_poll(c);
    k=lock(c);c->polling=0;unlock(c,k);return AUDIO_OK;
}

audio_result audio_backend_poll_tx_completions(audio_context *c,uint32_t generation)
{
    if(!c)return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t k=lock(c);
    if(c->polling){unlock(c,k);return AUDIO_E_CONTEXT;}
    if(generation!=c->generation){unlock(c,k);return AUDIO_E_STALE;}
    c->polling=1;unlock(c,k);
    for(size_t i=0;i<AUDIO_TX_SLOTS;++i) {
        k=lock(c);
        if(c->tx[i].state==3)tx_complete(c,&c->tx[i],k);
        else unlock(c,k);
    }
    k=lock(c);c->polling=0;unlock(c,k);return AUDIO_OK;
}

audio_result audio_backend_next_playout(audio_context *c,uint32_t generation,uint64_t *due)
{
    if(!c || !due)return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t k=lock(c);audio_result r=AUDIO_OK;
    if(c->polling)r=AUDIO_E_CONTEXT;
    else if(generation!=c->generation)r=AUDIO_E_STALE;
    else if(c->backend_fault)r=AUDIO_E_STATE;
    else if((c->state!=AUDIO_STREAMING && !(c->state==AUDIO_STOPPING &&
        c->stop_status.phase==AUDIO_STOPPING_DRAIN)) || !c->have_playout)r=AUDIO_E_BUSY;
    if(r==AUDIO_OK) {
        *due=c->next_playout;
        /* A recovered receive-budget anchor may fall between the retained
         * silence ticks. Wake for it before the next old tick; the worker,
         * not this read-only query, commits the new axis at its original due.
         * Normal ingress publishes ready and have_playout in one lock. */
        if(c->rebuffering && c->rebuffer_ready && !c->radio_lost && c->rebuffer_due<*due)
            *due=c->rebuffer_due;
        if(c->state==AUDIO_STOPPING && c->stop_status.drain_deadline_us<*due)
            *due=c->stop_status.drain_deadline_us;
    }
    unlock(c,k);return r;
}

audio_result audio_backend_playout_window(audio_context *c,audio_stream_handle stream,
    uint32_t epoch,uint16_t sequence,uint32_t response,uint32_t error,audio_playout_window *out)
{
    if(!c || !out || !stream.generation || !epoch)return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t k=lock(c);audio_result r=AUDIO_OK;
    if(c->polling)r=AUDIO_E_CONTEXT;
    else if(stream.generation!=c->generation || stream.id!=2)r=AUDIO_E_STALE;
    else if(!(c->backend.capabilities&AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT))r=AUDIO_E_UNSUPPORTED;
    else if(c->backend_fault)r=AUDIO_E_STATE;
    else if(c->state!=AUDIO_STREAMING || c->radio_lost || c->sync_notice_loss ||
            c->sync_notice_restore || c->rebuffering || !c->have_playout || !c->receive_clock.valid)
        r=AUDIO_E_BUSY;
    else if(epoch!=c->receive_clock.schedule_epoch)r=AUDIO_E_STALE;
    uint64_t observed=0;audio_receive_window window;
    if(r==AUDIO_OK) {
        observed=now(c);
        if(!observed || observed<c->poll_time || observed<c->last_rx_us)r=AUDIO_E_DATA;
        else r=audio_receive_clock_window(c->next_sequence,c->next_playout,sequence,
            c->format.interval_us,observed,response,error,&window);
    }
    if(r==AUDIO_OK)*out=(audio_playout_window){.observed_us=observed,.play_us=window.play_us,
        .admit_before_us=window.admit_before_us,.slack_us=window.slack_us,
        .generation=c->generation,.schedule_epoch=epoch,.mapping_sequence=c->receive_clock.mapping_sequence,
        .response_us=response,.clock_error_us=error,.sequence=sequence,.version=AUDIO_PLAYOUT_WINDOW_VERSION};
    unlock(c,k);return r;
}

audio_result audio_backend_playout_sample(audio_context *c,unsigned reason,audio_playout_reject_sample *out)
{
    if(!c || !out || reason>=AUDIO_PLAYOUT_REJECT_COUNT)return AUDIO_E_ARGUMENT;
    if(isr(c))return AUDIO_E_CONTEXT;
    uintptr_t k=lock(c);audio_result r=c->polling?AUDIO_E_CONTEXT:
        (c->playout_sample_mask&(1u<<reason))?AUDIO_OK:AUDIO_E_BUSY;
    if(r==AUDIO_OK)*out=c->playout_samples[reason];
    unlock(c,k);return r;
}
