#include "ws63_service_channel.h"
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
#include "soc_osal.h"
#include "ws63_retired_output.h"
#include "ws63_audio_backend.h"
#include "tcxo.h"
#include <string.h>
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
#include "ws63_native_work.h"
#endif

/* Internal resource policy only; also called under IRQ exclusion at native
 * START. No Host lookups, application callbacks, printing or waits here. */
static audio_result update_empty_guard(void *user,unsigned phase)
{
    const ws63_service_channel *s=user;(void)phase;
    if(!s->bound || !s->ready || s->fault || s->closing || s->needs_parent_close ||
       !s->owner || !s->owner->active || s->owner->generation!=s->generation)return AUDIO_E_STATE;
    if(s->working || s->owner->queued || s->owner->inflight || s->parent_update_pending ||
       s->parameters.active || s->parameters.finished)return AUDIO_E_BUSY;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    if(s->owner->associated!=3 || !s->media_enabled || !s->media_context || !s->receiving || !s->transmitting ||
       !s->stream_generation || !s->tx_open || !s->rx.initialized || !s->rx.timed ||
       s->local_receive_closed || s->radio_lost || s->tx_drain_held || s->rx_drain_held)return AUDIO_E_STATE;
    /* Production core locks use the same bounded IRQ exclusion. These reads
     * execute no application callback, wait or clock. In particular detect
     * STOP acceptance before its asynchronous service dispatch. */
    unsigned key=osal_irq_lock();
    int live=audio_get_state(s->media_context)==AUDIO_STREAMING &&
        audio_backend_generation(s->media_context)==s->stream_generation;
    osal_irq_restore(key);if(!live)return AUDIO_E_STATE;
    if(s->update.install.bound && (s->stream_generation!=s->update.install.media_generation ||
       s->rx_epoch!=s->update.install.media_epoch))return AUDIO_E_STALE;
#else
    if(s->owner->associated!=3 || s->media_enabled || s->media_context || s->receiving ||
       s->transmitting || s->stream_generation || !s->tx_open || !s->rx.initialized ||
       s->rx.stats.used || s->rx.busy || s->tx_drain_held || s->rx_drain_held)return AUDIO_E_STATE;
#endif
    return AUDIO_OK;
}
static audio_result update_bad(ws63_service_channel *s,audio_result r)
{
    ws63_service_update *u=&s->update;
    if(!u->fault)u->fault=r;
    if(u->install.core.active)(void)audio_iob_update_cancel(&u->install.core,r);
    s->needs_parent_close=1;return r;
}
int ws63_service_update_quiet(const ws63_service_channel *s)
{
    const ws63_service_update *u=&s->update;const ws63_iob_update_install *m=&u->install;
    return !m->core.active && !m->core.finished && !m->select.control_owned && !m->select.map_owned &&
        !m->rx_held && !m->tx_held && !m->schedule_held && !m->published && !u->deferred.valid;
}
static audio_result update_radio_read(ws63_service_channel *s,uint32_t *valid)
{
    ws63_service_update *u=&s->update;
    audio_result r=ws63_native_iob_rx_phase_read(s->native.handle,s->generation,&u->radio,0,NULL);
    if(r!=AUDIO_OK)return r;
    if(u->radio.generation!=s->generation || u->radio.saturated ||
       u->radio.errors>u->radio.descriptors)return AUDIO_E_DATA;
    *valid=u->radio.descriptors-u->radio.errors;return AUDIO_OK;
}
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) && defined(WS63_AUDIO_PCM_BODY_PERIODIC)
static __attribute__((noinline)) void body_formal_returned(ws63_service_channel *s,uint64_t now)
{
    ws63_service_update *u=&s->update;
    if(!u->radio_wait || !u->used || u->used>2 || !u->formal_pending.valid || !s->media_context)return;
    const ws63_service_update_record *v=&u->record[u->used-1u];
    if(u->formal_pending.generation!=s->stream_generation || u->formal_pending.epoch!=s->rx_epoch ||
       u->formal_pending.generation!=v->source_generation || u->formal_pending.epoch!=v->media_epoch ||
       u->formal_pending.group<v->origin || u->formal_pending.queued_us<v->barrier_us ||
       now<u->formal_pending.queued_us || audio_get_state(s->media_context)!=AUDIO_STREAMING)return;
    audio_stream_handle h={u->formal_pending.generation,2};
    if(audio_backend_rx_returned(s->media_context,h,&u->formal_pending.info)!=AUDIO_OK)return;
    uint64_t checked=uapi_tcxo_get_us();
    if(checked<now || checked>=u->deadline_us)return;
    /* Query time bounds the observation AFTER return, not its exact instant.
     * No callback is invoked here and no public/native pool state changes. */
    u->formal_group=u->formal_pending.group;u->formal_us=checked;
    u->formal_generation=h.generation;u->formal_epoch=u->formal_pending.epoch;
    u->formal_queued_us=u->formal_pending.queued_us;u->formal_valid=1;u->formal_pending.valid=0;
}
#endif
static audio_result update_finished(ws63_service_channel *s)
{
    ws63_service_update *u=&s->update;ws63_iob_update_install *m=&u->install;
    if(u->used>=2){++u->overflow;return update_bad(s,AUDIO_E_RESOURCE);}
    audio_result r=AUDIO_OK;
    if(m->core.result==AUDIO_OK && m->core.applied) {
        r=ws63_native_iob_update_commit(&m->select,&m->core);
        if(r==AUDIO_E_BUSY)return r;
        if(r!=AUDIO_OK)return update_bad(s,r);
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) && defined(WS63_AUDIO_PCM_TX_RESERVE) && \
    !defined(WS63_TURN_OLD_AXIS)
        if(s->media_enabled && s->transmitting && s->stream_generation)
            (void)ws63_service_timing_reanchor_turn(&s->timing,s->acb,s->generation,
                &s->native.wire,s->role?0u:1u,s->native.origin_group);
#endif
    }
    ws63_service_update_record *v=&u->record[u->used];
    memset(v,0,sizeof(*v));v->native=m->programmed;v->map=m->first;v->progress=m->progress;
    v->before=m->before;v->after=m->after;v->completed_us=uapi_tcxo_get_us();
    v->origin=m->core.origin_group;v->rx_epoch=s->rx_epoch;
    v->rx_held=m->rx_held;v->tx_held=m->tx_held;v->schedule_held=m->schedule_held;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    v->tx_prefix=m->media_tx;v->rx_prefix=m->media_rx;
    v->native_next=m->media_position.next_group;v->native_tx=m->media_position.tx_counter;
    v->source_generation=m->media_generation;v->media_epoch=m->media_epoch;
    v->tx_before=u->tx_before;v->rx_before=u->rx_before;
    v->tx_after=s->timing.tx_accepted;v->rx_after=s->rx.stats.delivered;
#endif
    memcpy(v->label,s->parameters.labels[m->core.tag].bytes,52);
    /* Initial accepted OPEN remains s->wire; subsequent old update_bytes are the
     * previous actual canonical readback, never reconstructed from T time. */
    if(u->used)memcpy(v->old_wire,u->record[u->used-1u].new_wire,56);
    else {size_t n=0;r=audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&s->wire,v->old_wire,56,&n);if(r!=AUDIO_OK || n!=56)return update_bad(s,AUDIO_E_DATA);}
    memcpy(v->new_wire,m->core.observed.establish,56);
    size_t n=0;r=audio_iob_wire_encode(AUDIO_IOB_UPDATE_IND,&m->core.indication,v->indication,9,&n);
    if(r==AUDIO_OK && n==9)v->indication_length=(uint8_t)n;
    r=audio_iob_update_take(&m->core,s->generation,s->native.epoch,&v->result);
    if(r!=AUDIO_OK)return update_bad(s,r);
    ++u->used;u->seen_tags|=1u<<v->result.tag;u->request_pending=0;
    if(v->result.result!=AUDIO_OK || !v->result.applied || v->result.needs_parent_close)
        return update_bad(s,v->result.result?v->result.result:AUDIO_E_STATE);
    r=update_radio_read(s,&v->valid_before);if(r!=AUDIO_OK)return update_bad(s,r);
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    /* One Host owner, after commit/take and the valid-counter baseline. A
     * previously returned new-group consumer is not post-retirement proof.
     * Clearing validity also disambiguates callbacks in the same TCXO us. */
    u->formal_valid=0;v->barrier_us=uapi_tcxo_get_us();
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    u->formal_pending.valid=0;u->formal_queued_us=0;
#endif
    if(v->barrier_us<v->completed_us || v->barrier_us>UINT64_MAX-2000000u)
        return update_bad(s,AUDIO_E_DATA);
#endif
    u->radio_wait=1;return AUDIO_OK;
}
static audio_result update_progress(ws63_service_channel *s,int cancelling)
{
    ws63_service_update *u=&s->update;audio_iob_update_owner *o=&u->install.core;
    if(!u->install.bound)return AUDIO_OK;
    if(cancelling && o->active)(void)audio_iob_update_cancel(o,s->fault?s->fault:AUDIO_E_CANCELLED);
    if(cancelling)u->deferred.valid=0; /* value-only ingress, no native ownership */
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) && defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    if(cancelling)u->formal_pending.valid=0; /* value-only witness, never free PCM */
#endif
    if(o->active) {
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
        if(u->sampled_sequence!=o->sequence) {
            u->sampled_sequence=o->sequence;u->tx_before=s->timing.tx_accepted;u->rx_before=s->rx.stats.delivered;
        }
#endif
        audio_result r=audio_iob_update_poll(o,uapi_tcxo_get_us(),!cancelling);
        if(o->needs_parent_close || u->install.select.needs_parent_close)s->needs_parent_close=1;
        if(r!=AUDIO_OK && r!=AUDIO_E_BUSY)return update_bad(s,r);
    }
    if(o->finished) {
        /* Failure is retained too, but never try to adopt its revision. */
        audio_result r=update_finished(s);if(r!=AUDIO_OK && r!=AUDIO_E_BUSY)return r;
    }
    return AUDIO_OK;
}
audio_result ws63_service_update_poll(ws63_service_channel *s,int cancelling)
{
    if(!s || osal_in_interrupt() || s->task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    ws63_service_update *u=&s->update;ws63_iob_update_install *m=&u->install;
    if(cancelling)return update_progress(s,1);
    if(!s->ready || s->working)return AUDIO_OK;
    if(u->fault)return u->fault;
    uint64_t now=uapi_tcxo_get_us();if(!now || now>UINT64_MAX-2000000u)return update_bad(s,AUDIO_E_DATA);
    if(!m->bound) {
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
        /* Wait for real supply/formal receive, not an arbitrary delay. */
        if(!s->media_context || audio_get_state(s->media_context)!=AUDIO_STREAMING ||
           !s->timing.tx_accepted || !s->rx.stats.delivered)return AUDIO_OK;
#endif
        audio_result r=update_empty_guard(s,0);if(r==AUDIO_E_BUSY)return AUDIO_OK;
        if(r!=AUDIO_OK)return update_bad(s,r);
        const ws63_iob_update_window w={2,20,48};
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
        r=ws63_native_iob_update_install_bind_media(m,&s->native,&s->parameters,&w,update_empty_guard,s,&s->rx_epoch,s->stream_generation);
        if(r==AUDIO_E_BUSY)return AUDIO_OK;
#else
        r=ws63_native_iob_update_install_bind(m,&s->native,&s->parameters,&w,update_empty_guard,s,&s->rx_epoch);
#endif
        if(r!=AUDIO_OK)return update_bad(s,r);
        for(unsigned i=0;i<AUDIO_IOB_LABEL_COUNT;i++)if(s->parameters.labels[i].valid)u->seen_tags|=1u<<i;
        u->deadline_us=now+2000000u;m->select.phase_ticks=1;
    }
    if(u->done)return AUDIO_OK;
    if(now>=u->deadline_us)return update_bad(s,AUDIO_E_TIMEOUT);
    if(u->label_pending && !s->parameters.active && !s->parameters.finished) {
        ws63_parameter_result result;
        audio_result r=ws63_service_channel_parameters_take(s,s->generation,u->label_sequence,&result);
        if(r!=AUDIO_E_BUSY) {
            if(r!=AUDIO_OK || result.result!=AUDIO_OK || !result.accepted)return update_bad(s,r?r:result.result?result.result:AUDIO_E_DATA);
            u->label_pending=0;u->request_pending=1;
        }
    }
    if(u->deferred.valid && !s->parameters.active && !s->parameters.finished &&
       (u->deferred.opcode!=AUDIO_IOB_PARAMETERS_REQ || (!m->core.active && !m->core.finished))) {
        if(u->deferred.generation!=s->generation || u->deferred.epoch!=s->native.epoch ||
           now>=u->deferred.deadline_us)return update_bad(s,AUDIO_E_STALE);
        audio_result r=u->deferred.opcode==AUDIO_IOB_PARAMETERS_REQ?
            ws63_service_channel_event(s,u->deferred.generation,WS63_LLCP_RX,u->deferred.opcode,&u->deferred.wire,AUDIO_OK):
            audio_iob_update_on_event(&m->core,u->deferred.generation,u->deferred.epoch,0,
                AUDIO_UPDATE_RX,u->deferred.opcode,&u->deferred.wire,now,u->deferred.deadline_us);
        if(r==AUDIO_E_BUSY)return AUDIO_OK;
        if(r!=AUDIO_OK)return update_bad(s,r);
        u->deferred.valid=0;
    }
    audio_result r=update_progress(s,0);if(r!=AUDIO_OK)return r;
    /* Progress can complete much later than this poll's entry (including
     * preemption). Never backdate a later receipt or extend an expired job. */
    now=uapi_tcxo_get_us();
    if(!now || now>UINT64_MAX-2000000u)return update_bad(s,AUDIO_E_DATA);
    if(now>=u->deadline_us)return update_bad(s,AUDIO_E_TIMEOUT);
    if(m->core.active || m->core.finished)return AUDIO_OK;
    if(u->radio_wait) {
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) && defined(WS63_AUDIO_PCM_BODY_PERIODIC)
        body_formal_returned(s,now);
#endif
        ws63_service_update_record *v=&u->record[u->used-1u];uint32_t valid=0;
        r=update_radio_read(s,&valid);if(r!=AUDIO_OK)return update_bad(s,r);
        now=uapi_tcxo_get_us();
        if(!now || now>UINT64_MAX-2000000u)return update_bad(s,AUDIO_E_DATA);
        if(now<v->completed_us)return update_bad(s,AUDIO_E_DATA);
        if(now>=u->deadline_us)return update_bad(s,AUDIO_E_TIMEOUT);
        if(valid<=v->valid_before)return AUDIO_OK;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
        if(!u->formal_valid || u->formal_generation!=v->source_generation || u->formal_epoch!=v->media_epoch ||
           u->formal_group<v->origin || u->formal_us<v->barrier_us)return AUDIO_OK;
        if(u->formal_us>now)return update_bad(s,AUDIO_E_DATA);
        v->formal_group=u->formal_group;v->formal_us=u->formal_us;
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
        v->formal_queued_us=u->formal_queued_us;
#endif
#endif
        v->valid_after=valid;v->radio_us=now;u->radio_wait=0;
        if(u->used==2){u->done=1;return AUDIO_OK;}
        u->deadline_us=now+2000000u;
    }
    if(s->parameters.active || s->parameters.finished)return AUDIO_OK;
    if(u->label_pending)return AUDIO_OK;
    if(!s->role && !u->request_pending) {
        unsigned tag=0;while(tag<AUDIO_IOB_LABEL_COUNT && (u->seen_tags&(1u<<tag)))++tag;
        if(tag==AUDIO_IOB_LABEL_COUNT)return update_bad(s,AUDIO_E_RESOURCE);
        /* Freeze policy before publishing label2: T may send REQ immediately
         * after its real response ACK, before this Host takes the receipt. */
        m->select.phase_ticks=(int16_t)(u->used?-1:1);
        u->label_trial=s->native.wire;u->label_trial.tag=tag;
        r=ws63_service_channel_parameters_request(s,s->generation,s->native.epoch,&u->label_trial,&u->label_sequence);
        if(r==AUDIO_E_BUSY || r==AUDIO_E_NO_CREDIT)return AUDIO_OK;
        if(r!=AUDIO_OK)return update_bad(s,r);
        u->label_pending=1;return AUDIO_OK;
    }
    /* Trial1 G-IND, trial2 T-REQ -> G-IND. No new wire or fixed delay. */
    if((!s->role && !u->used && u->request_pending) || (s->role && u->used==1)) {
        unsigned tag=0;while(tag<AUDIO_IOB_LABEL_COUNT &&
            ((u->seen_tags&(1u<<tag)) || !s->parameters.labels[tag].valid ||
             s->parameters.labels[tag].epoch!=s->native.epoch))++tag;
        if(tag==AUDIO_IOB_LABEL_COUNT)return AUDIO_OK;
        r=audio_iob_update_request(&m->core,s->generation,s->native.epoch,(uint8_t)tag,now,u->deadline_us);
        if(r!=AUDIO_OK)return update_bad(s,r);
        u->request_pending=1;
    }
    return AUDIO_OK;
}
audio_result ws63_service_update_event(ws63_service_channel *s,uint32_t generation,ws63_llcp_event event,
    uint16_t op,const audio_iob_wire *w,audio_result result)
{
    ws63_service_update *u=&s->update;uint64_t now=uapi_tcxo_get_us();
    if(generation!=s->generation)return AUDIO_E_STALE;
    /* This finite driver owns exactly two jobs. Do not accept a third RX
     * that done would otherwise leave unpolled until the later RELEASE. */
    if(event==WS63_LLCP_RX && (u->done || u->fault || s->closing || s->fault))return update_bad(s,AUDIO_E_STATE);
    if(!now || now>UINT64_MAX-2000000u)return update_bad(s,AUDIO_E_DATA);
    if(event==WS63_LLCP_RX && (s->parameters.active || s->parameters.finished || !u->install.bound || op==AUDIO_IOB_PARAMETERS_REQ)) {
        ws63_llcp_delivery d;audio_result r=ws63_native_llcp_delivery(s->acb,generation,&d);
        if(r!=AUDIO_OK || result!=AUDIO_OK || !w || d.opcode!=op || d.token.generation!=generation ||
           d.association!=WS63_LLCP_ASSOC_NONE || d.owned || d.token.scope || d.token.procedure || d.token.serial)
            return update_bad(s,r?r:AUDIO_E_STALE);
        if(u->deferred.valid) {
            const audio_iob_wire *a=&u->deferred.wire;
            if(u->deferred.opcode==op && a->set_id==w->set_id && a->group_id==w->group_id &&
               a->tag==w->tag && a->instant==w->instant && a->update_offset==w->update_offset)return AUDIO_OK;
            ++u->overflow;return update_bad(s,AUDIO_E_RESOURCE);
        }
        u->deferred.wire=*w;u->deferred.opcode=op;u->deferred.generation=generation;
        u->deferred.epoch=s->native.epoch;u->deferred.received_us=now;u->deferred.deadline_us=now+2000000u;
        u->deferred.valid=1;++u->deferred_count;return AUDIO_OK;
    }
    if(!u->install.bound)return update_bad(s,AUDIO_E_STATE);
    uint64_t deadline=u->install.core.active?u->install.core.deadline_us:u->deadline_us;
    audio_result r=ws63_native_iob_update_control_event(&u->install.select,&u->install.core,generation,
        event,op,w,result,now,deadline);
    if(r==AUDIO_E_STALE)return r;
    return r==AUDIO_OK || r==AUDIO_E_BUSY?r:update_bad(s,r);
}
static void update_bytes(const uint8_t *p,unsigned n)
{ for(unsigned i=0;i<n;i++)osal_printk("%02x",p[i]); }
static void update_attempt_report(unsigned i,uint32_t sequence,const ws63_period_attempt *attempt,int first)
{
    const ws63_schedule_attempt *sched=&attempt->scheduler;
        osal_printk("[AUDIOCTRL] %s version=1 index=%u sequence=%u observed=%u stage=%u result=%d retained=%u groups=%llu last_old=%llu request_period=%u request_tick=%u request_event=%u request_fine=%u publication=%u future=%u future_result=%d mismatch=%u seen=%u irq=0\r\n",
            first?"IOB_UPDATE_RETRY_ATTEMPT":"IOB_UPDATE_ATTEMPT",i,sequence,attempt->observed,attempt->stage,attempt->result,attempt->retained,
            attempt->completed_groups,attempt->last_old_group,attempt->request.period,attempt->request.tick,
            attempt->request.event,attempt->request.fine,sched->publication_stage,sched->stage,sched->result,sched->mismatch,sched->seen);
        for(unsigned side=0;side<2;side++) {
            const ws63_schedule_cursor *c=side?&sched->current:&sched->expected;
            osal_printk("[AUDIOCTRL] %s version=1 index=%u sequence=%u side=%u period=%u tick=%u duration8=%u duration12=%u event=%u fine=%u processed=%u pending=%u pending_period=%u pending_tick=%u pending_event=%u pending_fine=%u irq=0\r\n",
                first?"IOB_UPDATE_RETRY_CURSOR":"IOB_UPDATE_CURSOR",i,sequence,side,c->period,c->tick,c->duration8_us,c->duration12_us,c->event,c->fine,c->processed_event,
                c->pending,c->pending_period,c->pending_tick,c->pending_event,c->pending_fine);
        }
}
audio_result ws63_service_update_report(ws63_service_channel *s)
{
    if(osal_in_interrupt() || s->task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    ws63_service_update *u=&s->update;if(u->reported)return AUDIO_OK;
    if(s->native.owned || s->tx_open || s->rx.initialized || s->working || !ws63_service_update_quiet(s))return AUDIO_E_BUSY;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    osal_printk("[AUDIOCTRL] IOB_UPDATE_MEDIA version=1 parent=%u epoch=%u role=%u used=%u done=%u fault=%d deferred=%u overflow=%u irq=0 scope=running-PCM-phase-only\r\n",
#else
    osal_printk("[AUDIOCTRL] IOB_UPDATE_EMPTY version=1 parent=%u epoch=%u role=%u used=%u done=%u fault=%d deferred=%u overflow=%u irq=0 scope=empty-ISO-phase-only\r\n",
#endif
        s->generation,s->native.epoch,s->role,u->used,u->done,u->fault,u->deferred_count,u->overflow);
    for(unsigned i=0;i<u->used;i++) {
        const ws63_service_update_record *v=&u->record[i];const ws63_iob_period_status *n=&v->native;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
        osal_printk("[AUDIOCTRL] IOB_UPDATE_MEDIA_PREFIX version=3 index=%u generation=%u rx_epoch=%u cookie=%u through=%llu wire=%llu native_next=%llu native_tx=%llu old_queued=%u old_inflight=%u old_done=%u old_collected=%u later_queued=%u later_inflight=%u later_done=%u rx_old=%u rx_later=%u tx_before=%u tx_after=%u rx_before=%u rx_after=%u formal_group=%llu formal_us=%llu barrier_us=%llu irq=0\r\n",
            i,v->source_generation,v->media_epoch,v->rx_prefix.cookie,v->tx_prefix.through_wire_counter,
            v->tx_prefix.current_wire_counter,v->native_next,v->native_tx,v->tx_prefix.old_queued,v->tx_prefix.old_inflight,v->tx_prefix.old_done,
            v->tx_prefix.old_collected,v->tx_prefix.later_queued,v->tx_prefix.later_inflight,v->tx_prefix.later_done,
            v->rx_prefix.old_copies,v->rx_prefix.later_copies,v->tx_before,v->tx_after,v->rx_before,v->rx_after,
            v->formal_group,v->formal_us,v->barrier_us);
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
        osal_printk("[AUDIOCTRL] IOB_UPDATE_BODY_RETURN version=1 index=%u generation=%u rx_epoch=%u group=%llu queued_us=%llu checked_us=%llu scope=exact-core-return-query-not-callback-timestamp irq=0\r\n",
            i,v->source_generation,v->media_epoch,v->formal_group,v->formal_queued_us,v->formal_us);
#endif
#endif
        osal_printk("[AUDIOCTRL] IOB_UPDATE_APPLIED version=1 parent=%u epoch=%u role=%u index=%u sequence=%u tag=%u result=%d applied=%u parent_close=%u old_revision=%u new_revision=%u committed=%u origin=%llu rx_epoch=%u completed_us=%llu radio_us=%llu valid_before=%u valid_after=%u rx_held=%u tx_held=%u schedule_held=%u irq=0\r\n",
            s->generation,s->native.epoch,s->role,i,v->result.sequence,v->result.tag,v->result.result,v->result.applied,v->result.needs_parent_close,
            v->result.old_revision,v->result.new_revision,v->result.committed_revision,v->origin,v->rx_epoch,v->completed_us,v->radio_us,v->valid_before,v->valid_after,v->rx_held,v->tx_held,v->schedule_held);
        osal_printk("[AUDIOCTRL] IOB_UPDATE_NATIVE version=1 index=%u handle=%u installation=%u lease=%u last_old=%llu event=%u tick=%u fine=%u old_period=%u new_period=%u programmed_us=%llu published=%u configured=%u verified=%u fault=%d packet_before=%llu packet_after=%llu tx_before=%llu tx_after=%llu rx_before=%llu rx_after=%llu map_revision=%u effective=%u map_verified=%u span_us=%u map=",
            i,n->handle,n->installation,n->sequence,n->last_old_group,n->event,n->local_tick,n->fine,n->old_period,n->new_period,n->programmed_us,n->published,n->configured,n->verified,n->fault,n->packet_before,n->packet_after,
            v->before.position.tx_counter,v->after.position.tx_counter,v->before.rx_base,v->after.rx_base,n->map_revision,n->map_effective,n->map_verified,v->map.span_us);
        update_bytes(n->sed_map,10);osal_printk(" irq=0\r\n");
        const ws63_update_progress *d=&v->progress;
#ifdef WS63_AUDIO_NATIVE_PERIOD_COST
        osal_printk("[AUDIOCTRL] IOB_UPDATE_COST version=1 index=%u parent=%u child=%u installation=%u handle=%u lease=%u event=%u tick=%u fine=%u mask=%u invalid=%u callback_irq=%u install_enter_us=%llu install_return_us=%llu native_enter_us=%llu native_return_us=%llu wrapper_return_us=%llu programmed_us=%llu native_result=%d wrapper_result=%d scope=prepare-wall-not-EEQ-commit irq=0\r\n",
            i,s->generation,s->native.epoch,n->installation,n->handle,n->sequence,n->event,n->local_tick,n->fine,
            n->cost.mask,n->cost.invalid,n->cost.in_interrupt,
            (unsigned long long)n->cost.stamp[0],(unsigned long long)n->cost.stamp[1],
            (unsigned long long)n->cost.stamp[2],(unsigned long long)n->cost.stamp[3],
            (unsigned long long)n->cost.stamp[4],(unsigned long long)n->programmed_us,
            n->cost.native_result,n->cost.wrapper_result);
        const ws63_iob_period_cost *e=&n->cost;
        osal_printk("[AUDIOCTRL] IOB_UPDATE_EEQ version=1 index=%u parent=%u child=%u installation=%u handle=%u lease=%u event=%u tick=%u fine=%u seen=%u done=%u invalid=%u overflow=%u callback_irq=%u node=%u configuration=%u word12=%u word16=%u word20=%u word28=%u sed_index=%u sed_offset=%u offset=%u capacity=%u before=%u after=%u urgent=%u entry0=%u entry1=%u entry2=%u control=%u return_us=%llu scope=post-original-push-readback-not-HW-time irq=0\r\n",
            i,s->generation,s->native.epoch,n->installation,n->handle,n->sequence,n->event,n->local_tick,n->fine,
            e->push_seen,e->push_done,e->push_invalid,e->push_overflow,e->push_irq,e->node,e->configuration,e->word12,e->word16,e->word20,e->word28,e->sed_index,e->sed_offset,
            e->offset,e->capacity,e->index_before,e->index_after,e->urgent,e->entry[0],e->entry[1],e->entry[2],e->control,(unsigned long long)e->push_return_us);
#ifdef WS63_AUDIO_NATIVE_PERIOD_IRQ_CLOCK
        for(unsigned phase=0;phase<2;phase++) {
            const ws63_gle_irq_clock *clock=&e->irq_clock[phase];
            osal_printk("[AUDIOCTRL] IOB_UPDATE_IRQ_CLOCK version=1 index=%u parent=%u child=%u installation=%u handle=%u lease=%u event=%u tick=%u fine=%u phase=%u seen=%u result=%d sequence=%u coarse=%u before_us=%llu after_us=%llu at_us=%llu saturated=%u scope=last-native-ISR-read-not-callback-entry irq=0\r\n",
                i,s->generation,s->native.epoch,n->installation,n->handle,n->sequence,n->event,n->local_tick,n->fine,
                phase,(e->irq_seen>>phase)&1u,e->irq_result[phase],clock->sequence,clock->coarse,
                (unsigned long long)clock->before_us,(unsigned long long)clock->after_us,
                (unsigned long long)(phase?e->push_return_us:e->stamp[0]),clock->saturated);
        }
#endif
#endif
        osal_printk("[AUDIOCTRL] IOB_UPDATE_PROGRESS version=7 index=%u sequence=%u armed_us=%llu native_checkpoint=%u guard0=%u result0=%d guard1=%u result1=%d saturated=%u irq=0\r\n",
            i,v->result.sequence,d->armed_us,n->checkpoint,d->guard_checkpoint[0],d->guard_result[0],d->guard_checkpoint[1],d->guard_result[1],d->saturated);
        update_attempt_report(i,v->result.sequence,&d->attempt,0);
        osal_printk("[AUDIOCTRL] IOB_UPDATE_RETRY version=1 index=%u sequence=%u count=%u deadline_us=%llu first_deadline_us=%llu irq=0\r\n",
            i,v->result.sequence,d->cursor_retries,d->attempt.request.deadline_us,d->first_cursor_retry.request.deadline_us);
        update_attempt_report(i,v->result.sequence,&d->first_cursor_retry,1);
        const ws63_open_map_status *arb=&d->map_control;
        osal_printk("[AUDIOCTRL] IOB_UPDATE_MAP_ARBITER version=1 index=%u sequence=%u observed=%u result=%d parent=%u scope=%u procedure=%u serial=%u held=%u ended=%u deferred=%u restores=%u fault=%d started_us=%llu deadline_us=%llu released_us=%llu queued_held=%u saturated=%u irq=0\r\n",
            i,v->result.sequence,d->map_observed,d->map_result,arb->generation,arb->scope,arb->procedure,arb->serial,
            arb->held,arb->ended,arb->deferred,arb->restores,arb->fault,arb->started_us,arb->deadline_us,arb->released_us,arb->map_queued_held,arb->saturated);
        for(unsigned phase=0;phase<2;phase++) {
            const ws63_iob_identity_receipt *e=&d->ended[phase];
            osal_printk("[AUDIOCTRL] IOB_UPDATE_END version=1 index=%u sequence=%u phase=%u parent=%u installation=%u lease=%u next=%llu event=%u normal=%u captured_us=%llu irq=0\r\n",
                i,v->result.sequence,phase,e->generation,e->installation,e->sequence,e->next_group,e->event,e->normal,e->captured_us);
        }
        for(unsigned phase=0;phase<2;phase++) {
            const ws63_parent_guard_trace *g=&d->parent[phase];
            osal_printk("[AUDIOCTRL] IOB_UPDATE_PARENT version=1 index=%u sequence=%u phase=%u observed=%u step=%u result=%d sampled_us=%llu parent=%u acb=%u head=%u effective=%u tail=%u tail_effective=%u approved=%u settled=%u truncated=%u first_head=%u first_revision=%u first_effective=%u selected=%u selected_effective=%u local=%u fine=%u span=%u remote=%u remote_fine=%u ref=%u connection_fsm=%u map_fsm=%u expected=",
                i,v->result.sequence,phase,g->observed,g->step,g->result,g->sampled_us,g->generation,g->acb,
                g->head_revision,g->head_instant,g->tail_revision,g->tail_instant,g->approved,g->settled,g->truncated,
                g->first_head,g->first_revision,g->first_instant,g->selected_revision,g->selected_instant,
                g->local_tick,g->local_fine,g->span_us,g->remote_tick,g->remote_fine,g->reference,g->connection_fsm,g->map_fsm);
            update_bytes(g->expected_map,10);osal_printk(" selected_map=");update_bytes(g->selected_map,10);osal_printk(" irq=0\r\n");
        }
        for(unsigned step=0;step<WS63_UPDATE_WAIT_COUNT;step++) {
            const ws63_update_wait_record *t=&d->wait[step];
            osal_printk("[AUDIOCTRL] IOB_UPDATE_WAIT version=1 index=%u sequence=%u step=%u first_us=%llu last_us=%llu calls=%u busy=%u result=%d irq=0\r\n",
                i,v->result.sequence,step,t->first_us,t->last_us,t->calls,t->busy,t->result);
        }
        osal_printk("[AUDIOCTRL] IOB_UPDATE_WIRE version=1 index=%u label=",i);update_bytes(v->label,52);
        osal_printk(" old=");update_bytes(v->old_wire,56);osal_printk(" new=");update_bytes(v->new_wire,56);
        osal_printk(" indication=");update_bytes(v->indication,v->indication_length);osal_printk(" irq=0\r\n");
    }
    u->reported=1;return AUDIO_OK;
}
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
#ifdef WS63_AUDIO_PCM_TX_RESERVE
#ifdef WS63_AUDIO_TURN_RX_GAP
/* G may reuse its original scheduling hint after the finite pair of normal
 * updates only if the installed instant really returns to that axis. The
 * bound lease has already been released: use its captured readback, never
 * a live read through the old lease. Actual TX selection and publication
 * still validate the Controller clock and resources. */
int ws63_service_update_rejoined(ws63_service_channel *s,uint64_t previous,uint64_t now)
{
    ws63_service_update *u=&s->update;
    ws63_iob_update_install *m=&u->install;
    const ws63_native_channel *n=&s->native;
    const ws63_service_timing *t=&s->timing;
    if(!now || s->role || !u->done || u->used!=2 || u->fault || u->overflow || u->radio_wait ||
       u->request_pending || u->label_pending || !ws63_service_update_quiet(s) ||
       !m->retired || m->cancelling || m->select.busy || m->select.needs_parent_close ||
       m->select.channel!=n || !n->owned || m->rx_epoch!=&s->rx_epoch ||
       n->generation!=s->generation || !n->build.map_installation ||
       t->turn.parent!=s->generation || t->turn.stream!=s->stream_generation ||
       !n->origin_group || !n->wire.group_interval || t->turn.anchor_group ||
       t->turn.anchor_tick!=s->wire.instant || previous>=(UINT64_C(1)<<39))return 0;

    const ws63_service_update_record *v=&u->record[1];
    const audio_iob_update_result *r=&v->result;
    const ws63_iob_period_status *p=&v->native;
    const audio_iob_update_owner *o=&m->core;
    if(!r->applied || r->result || r->needs_parent_close || !r->sequence ||
       r->sequence!=m->sequence || m->sequence!=o->sequence || r->tag!=o->tag ||
       r->generation!=s->generation || r->iso_epoch!=n->epoch ||
       r->old_revision!=u->record[0].result.committed_revision ||
       r->new_revision!=r->committed_revision || r->committed_revision!=m->select.revision ||
       r->committed_revision!=o->revision || o->current.instant!=n->wire.instant ||
       o->origin_group!=n->origin_group || m->select.origin_group!=n->origin_group ||
       !p->published || !p->configured || !p->verified || !p->map_verified || p->fault || p->writing ||
       p->generation!=s->generation || p->handle!=n->handle || p->installation!=m->select.installation ||
       p->old_period!=p->new_period || p->new_period!=n->wire.group_interval ||
       p->event!=(uint16_t)n->origin_group || p->local_tick!=n->wire.instant || p->fine ||
       p->last_old_group!=n->origin_group-1u)return 0;
    if(v->origin!=n->origin_group || v->source_generation!=s->stream_generation ||
       v->media_epoch!=s->rx_epoch || v->rx_epoch!=s->rx_epoch ||
       !v->barrier_us || v->barrier_us<v->completed_us || v->formal_us<v->barrier_us ||
       v->formal_us>v->radio_us || v->radio_us>now || v->formal_group<v->origin ||
       previous<v->formal_group || v->valid_after<=v->valid_before)return 0;

    /* Full group for the ordering check. Only the 30-bit instant wraps. */
    uint32_t expected=(uint32_t)(t->turn.anchor_tick+n->origin_group*n->wire.group_interval)&AUDIO_RADIO_MASK;
    audio_iob_collect_cutover axis;
    return n->wire.instant==expected && ws63_native_iob_update_timeline(m,&axis)==AUDIO_OK &&
        axis.old_origin==axis.new_origin && axis.old_origin==n->origin_group &&
        update_empty_guard(s,0)==AUDIO_OK &&
        audio_iob_wire_establish_phase_match(&s->wire,&n->wire)==AUDIO_OK;
}
#endif

#ifdef WS63_TURN_OLD_AXIS
/* A scheduling hint, never an installation or publication grant. Only
 * the passive T has no control TX or map lease of its own. Its received
 * IND must already be waiting for application, with one poll's genuine
 * publication readback. Leave the last old group to the ordinary path:
 * its next opening is on the new axis. Do not extrapolate across it. */
int ws63_service_update_old_turn(ws63_service_channel *s,uint32_t ordinal,uint64_t now)
{
    ws63_service_update *u=&s->update;
    ws63_iob_update_install *m=&u->install;
    const audio_iob_update_owner *o=&m->core;
    const ws63_iob_period_status *p=&m->programmed;
    const ws63_service_timing *t=&s->timing;
    if(s->role!=1 || u->used || u->fault || u->done || u->label_pending || u->request_pending ||
       u->radio_wait || u->deferred.valid || u->overflow || !now || now>=u->deadline_us ||
       !m->bound || !m->media || !m->published || !m->schedule_held || m->cancelling ||
       m->rx_held || m->tx_held || m->retired || m->select.busy || m->select.needs_parent_close ||
       m->select.control_owned || m->select.map_owned || m->select.channel!=&s->native ||
       m->rx_epoch!=&s->rx_epoch || !o->bound || !o->active || o->busy || o->finished ||
       o->role!=s->role || o->generation!=s->generation || o->iso_epoch!=s->native.epoch ||
       o->crypto_epoch!=s->native.crypto_epoch || o->sequence!=u->sampled_sequence ||
       !o->received || o->sent || o->acked || !o->armed || !o->prepared_valid ||
       o->cancel_requested || o->applied || o->needs_parent_close || o->declined ||
       now<o->last_us || now>=o->deadline_us)return 0;
    if(!p->published || p->configured || p->writing || p->verified || p->fault ||
       p->generation!=s->generation || p->installation!=m->select.installation ||
       p->handle!=s->native.handle || !p->sequence || p->sequence!=m->lease.sequence ||
       p->generation!=m->lease.generation || p->installation!=m->lease.installation ||
       p->handle!=m->lease.handle || p->last_old_group!=o->prepared.last_old_group ||
       p->old_period!=s->native.wire.group_interval || p->new_period!=p->old_period ||
       t->turn.parent!=s->generation || t->turn.stream!=s->stream_generation ||
       t->turn.anchor_group!=s->native.origin_group || t->turn.anchor_tick!=s->native.wire.instant ||
       t->turn.first_pdu<t->turn.anchor_group || t->turn.first_pdu>=(UINT64_C(1)<<39)-ordinal)return 0;
    audio_iob_collect_cutover axis;
    return update_empty_guard(s,0)==AUDIO_OK &&
        ws63_native_iob_update_timeline(m,&axis)==AUDIO_OK && axis.new_tx_ready &&
        axis.old_origin==t->turn.anchor_group && axis.new_origin==(p->last_old_group+1u) &&
        (uint16_t)axis.new_origin==m->request.event && t->turn.first_pdu+ordinal<p->last_old_group &&
        /* START can run after the Host READBACK poll. Refresh the same
         * owner copy as the RX axis, only after a previous pending
         * receipt and all old-axis checks. No install progress here.
         * period_read checks generation/installation/sequence/handle. */
        ws63_native_iob_period_read(&m->lease,&m->programmed)==AUDIO_OK &&
        p->published && !p->writing && !p->configured && !p->verified && !p->fault &&
        p->last_old_group==o->prepared.last_old_group &&
        p->old_period==s->native.wire.group_interval && p->new_period==p->old_period;
}
#else
static int update_t_axis_shifts(ws63_service_channel *s,uint32_t stream,uint64_t origin,
    uint32_t ordinal,uint64_t now,int allow_cutover,int32_t *open_shift_us,int32_t *close_shift_us)
{
    ws63_service_update *u=&s->update;
    ws63_iob_update_install *m=&u->install;
    const audio_iob_update_owner *o=&m->core;
    const ws63_service_timing *t=&s->timing;
    if(s->role!=1 || u->used>=2 || u->done || u->fault!=AUDIO_OK || u->overflow ||
       !now || (u->deadline_us && now>=u->deadline_us) ||
       !t->turn.used || t->busy || t->turn.parent!=s->generation ||
       t->turn.stream!=stream || stream!=s->stream_generation ||
       stream!=t->source_generation || !origin || origin!=t->turn.prepare_us ||
       !t->turn.period_us || !t->turn.after_us || t->turn.through_us<=t->turn.after_us ||
       t->turn.anchor_group!=s->native.origin_group ||
       t->turn.anchor_tick!=s->native.wire.instant ||
       t->turn.first_pdu>=(UINT64_C(1)<<39)-ordinal)return 0;
    uint64_t target=t->turn.first_pdu+ordinal;
    if(target<t->turn.anchor_group)return 0;
    if(u->deferred.valid &&
       (u->deferred.opcode!=AUDIO_IOB_PARAMETERS_REQ ||
        u->deferred.generation!=s->generation ||
        u->deferred.epoch!=s->native.epoch ||
        now>=u->deferred.deadline_us))return 0;
    if(!m->bound) {
        if(o->active || o->finished || m->rx_held || m->tx_held ||
           m->schedule_held || m->published || !u->deferred.valid)return 0;
        *open_shift_us=0;
        *close_shift_us=0;
        return 1;
    }
    if(!m->media || m->cancelling || m->rx_held || m->tx_held ||
       m->select.needs_parent_close || m->select.channel!=&s->native ||
       m->rx_epoch!=&s->rx_epoch || m->media_generation!=stream ||
       m->media_epoch!=s->rx_epoch ||
       o->finished || o->negative || o->poisoned || o->cancel_requested ||
       o->needs_parent_close || o->declined)return 0;
    if(o->active &&
       (!o->bound || o->role!=s->role || o->generation!=s->generation ||
        o->iso_epoch!=s->native.epoch || o->crypto_epoch!=s->native.crypto_epoch ||
        now<o->last_us || now>=o->deadline_us))return 0;
    audio_iob_collect_cutover axis;
    if(ws63_native_iob_update_timeline(m,&axis)!=AUDIO_OK ||
       axis.old_origin!=t->turn.anchor_group)return 0;
    if(axis.new_origin==axis.old_origin) {
        if(o->active && (o->received || o->armed || m->published || m->schedule_held))return 0;
        *open_shift_us=0;
        *close_shift_us=0;
        return 1;
    }
    if(!o->active || !o->received || !o->prepared_valid ||
       axis.new_origin<=axis.old_origin ||
       axis.new_origin!=o->prepared.last_old_group+1u ||
       !axis.before || !axis.after || !axis.before->group_interval ||
       axis.before->group_interval!=axis.after->group_interval ||
       m->programmed.fault!=AUDIO_OK)return 0;
    uint32_t ticks=axis.before->group_interval;
    uint32_t predicted=(o->prepared.last_old_tick+ticks)&AUDIO_RADIO_MASK;
    uint32_t raw=(axis.after->instant-predicted)&AUDIO_RADIO_MASK;
    const uint32_t half=(AUDIO_RADIO_MASK+1u)/2u;
    int32_t phase_ticks=(int32_t)(raw^half)-(int32_t)half;
    if(phase_ticks<=-(int32_t)ticks || phase_ticks>=(int32_t)ticks)return 0;
    int32_t phase_us=phase_ticks*125;
    if(target+1u<axis.new_origin) {
        if(!allow_cutover && (m->programmed.configured || m->programmed.verified))return 0;
        *open_shift_us=0;
        *close_shift_us=0;
        return 1;
    }
    if(!allow_cutover)return 0;
    if(target+1u==axis.new_origin) {
        *open_shift_us=0;
        *close_shift_us=phase_us<0?phase_us:0;
        return 1;
    }
    if(!axis.new_tx_ready || !m->schedule_held || target-axis.new_origin>2u)return 0;
    *open_shift_us=phase_us;
    *close_shift_us=phase_us;
    return 1;
}
int ws63_service_update_t_turn_live(ws63_service_channel *s,uint32_t stream,
    uint32_t ordinal,uint64_t now)
{
    int32_t open_shift_us=0,close_shift_us=0;
    return s!=NULL && update_t_axis_shifts(s,stream,s->timing.turn.prepare_us,
        ordinal,now,0,&open_shift_us,&close_shift_us);
}
int ws63_service_update_t_window_open(ws63_service_channel *s,uint32_t stream,
    uint64_t origin,uint32_t ordinal,uint64_t now)
{
    int32_t open_shift_us=0,close_shift_us=0;
    if(!s || !update_t_axis_shifts(s,stream,origin,ordinal,now,1,&open_shift_us,&close_shift_us))
        return -1;
    return ws63_service_timing_window_open_shifted(&s->timing,s->generation,stream,
        origin,ordinal,open_shift_us,close_shift_us,now);
}
uint64_t ws63_service_update_t_claim_due(ws63_service_channel *s,uint32_t stream,
    uint64_t origin,uint32_t ordinal,uint64_t now)
{
    int32_t open_shift_us=0,close_shift_us=0;
    if(!s || !update_t_axis_shifts(s,stream,origin,ordinal,now,1,&open_shift_us,&close_shift_us))
        return 0;
    return ws63_service_timing_claim_due_shifted(&s->timing,s->generation,stream,
        origin,ordinal,open_shift_us,close_shift_us,now);
}
#endif
#endif
audio_result ws63_service_update_submit_periodic(ws63_service_channel *s,const ws63_service_tx_sdu *request)
{
    if(!s || !request)return AUDIO_E_ARGUMENT;
    if(request->parent!=s->generation || request->generation!=s->stream_generation ||
       request->handle!=s->native.handle)return AUDIO_E_STALE;
    ws63_iob_update_install *m=&s->update.install;
    const unsigned bound=m->bound;
    audio_iob_collect_cutover t;
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
    ws63_native_work_source_preclaim(request->generation,request->ticket,WS63_PRECLAIM_UPDATE_ENTER);
#endif
    if(bound) {
        if(m->core.active && (request->generation!=m->media_generation || s->rx_epoch!=m->media_epoch))return AUDIO_E_STALE;
        audio_result r=ws63_native_iob_update_timeline(m,&t);
        if(r!=AUDIO_OK)return r;
    }
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
    ws63_native_work_source_preclaim(request->generation,request->ticket,WS63_PRECLAIM_UPDATE_LEAVE);
#endif
    if(bound && t.new_origin>t.old_origin)return ws63_service_timing_submit_periodic_cutover(&s->timing,s->acb,
        &t,!s->role,&s->tx_sdus,request);
    return ws63_service_timing_submit_periodic(&s->timing,s->acb,&s->native.wire,!s->role,
        s->native.origin_group,&s->tx_sdus,request);
}
#endif
audio_result ws63_service_update_submit(ws63_service_channel *s,uint32_t generation,uint32_t ticket,
    const uint8_t *pcm,uint16_t length,uint64_t generated,uint64_t deadline)
{
    ws63_iob_update_install *m=&s->update.install;
    if(m->bound) {
        if(m->core.active && (generation!=m->media_generation || s->rx_epoch!=m->media_epoch))return AUDIO_E_STALE;
        audio_iob_collect_cutover t;audio_result r=ws63_native_iob_update_timeline(m,&t);
        if(r!=AUDIO_OK)return r;
        if(t.new_origin>t.old_origin)return ws63_service_timing_submit_cutover(&s->timing,s->acb,s->native.handle,
            s->generation,&t,s->role?0u:1u,generation,ticket,pcm,length,generated,deadline);
    }
    return ws63_service_timing_submit(&s->timing,s->acb,s->native.handle,s->generation,&s->native.wire,
        s->role?0u:1u,s->native.origin_group,generation,ticket,pcm,length,generated,deadline);
}
void ws63_service_update_delivered(ws63_service_channel *s,audio_stream_handle h,const uint8_t *pcm,const audio_rx_info *info)
{
    if(!info || !pcm || info->status!=AUDIO_RX_VALID || h.generation!=s->stream_generation || !s->rx.busy)return;
    /* received() may reject ingress or defer formal RX. A Host callback return
     * alone is not evidence that this exact application consumer has run. */
    if(!s->media_context)return;
    audio_result returned=audio_backend_rx_returned(s->media_context,h,info);
#ifndef WS63_AUDIO_PCM_BODY_PERIODIC
    if(returned!=AUDIO_OK)return;
#endif
    /* Actual lent fixed-slot identity: never unwrap a16bit sequence by
     * proximity or inspect a private header in standard PCM. */
    for(unsigned i=0;i<AUDIO_RX_SLOTS;i++) {
        const audio_periodic_slot *p=&s->rx.slots[i];
        if(pcm==p->bytes && !p->active && (uint16_t)p->group==info->sequence) {
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
            ws63_service_update *u=&s->update;uint64_t now=uapi_tcxo_get_us();
            body_formal_returned(s,now); /* check the earlier copy before replacing it */
            if(returned!=AUDIO_OK) {
                if(returned==AUDIO_E_BUSY && u->radio_wait && u->used && u->used<=2 && !u->formal_valid) {
                    const ws63_service_update_record *v=&u->record[u->used-1u];
                    if(h.generation==v->source_generation && s->rx_epoch==v->media_epoch &&
                       p->group>=v->origin && now>=v->barrier_us) {
                        u->formal_pending.info=*info;u->formal_pending.group=p->group;
                        u->formal_pending.queued_us=now;u->formal_pending.generation=h.generation;
                        u->formal_pending.epoch=s->rx_epoch;u->formal_pending.valid=1;
                    }
                }
                return;
            }
            u->formal_queued_us=now;u->formal_group=p->group;u->formal_us=now;
#else
            ws63_service_update *u=&s->update;u->formal_group=p->group;u->formal_us=uapi_tcxo_get_us();
#endif
            u->formal_generation=h.generation;u->formal_epoch=s->rx_epoch;u->formal_valid=1;return;
        }
    }
    ++s->update.overflow;
}
#endif

#endif
