#include "ws63_native_iob_update_install.h"
#include "ws63_audio_placement.h"
#include "ws63_native_iob_update_internal.h"
#include "audio_iob_budget.h"
#include "audio_ws63_profile.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <stddef.h>
#include <string.h>

_Static_assert(offsetof(ws63_iob_update_install,select)==0,"update control owner user identity");
/* Same owner as the native lease. Host checkpoints run outside IRQs; native
 * guard writes only two fixed scalar records. No scheduling/result changes. */
static audio_result install_observe(ws63_iob_update_install *m,unsigned step,uint64_t entered,audio_result r)
{
    ws63_update_wait_record *v=&m->progress.wait[step];
    if(!v->calls)v->first_us=entered;
    v->last_us=uapi_tcxo_get_us();v->result=r;
    if(v->calls==UINT32_MAX)m->progress.saturated=1;else ++v->calls;
    if(r==AUDIO_E_BUSY) {if(v->busy==UINT32_MAX)m->progress.saturated=1;else ++v->busy;}
    return r;
}
static ws63_iob_update_install *install_instance(void *p) { return p; }
static int install_media(const ws63_iob_update_install *m)
{
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    return m->media;
#else
    (void)m;return 0;
#endif
}
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
static audio_result install_media_prefix(ws63_iob_update_install *m,uint64_t through,int final)
{
    if(!m->media_generation || !m->media_epoch || *m->rx_epoch!=m->media_epoch)return AUDIO_E_STALE;
    /* This first execution profile has construction-zero, one PDU per group.
     * Do NOT generalize group == SED to other origins/BN/versions. Capture both
     * actual counters with interrupts excluded, then verify the mapping anew. */
    unsigned key=osal_irq_lock();
    audio_result r=ws63_iob_update_position(&m->select,&m->media_position);
    if(r==AUDIO_OK)r=ws63_native_tx_prefix_read(m->select.channel->handle,m->select.generation,
        m->media_generation,through,&m->media_tx);
    if(r==AUDIO_OK && (m->media_position.tx_counter!=m->media_position.next_group ||
       m->media_tx.current_wire_counter+1u!=m->media_position.tx_counter))r=AUDIO_E_UNSUPPORTED;
    if(r==AUDIO_OK)r=ws63_native_iob_rx_prefix_read(m->select.channel->handle,m->select.generation,
        m->media_epoch,m->media_rx.cookie,through,&m->media_rx);
    if(r==AUDIO_OK && final && (!m->media_tx.old_collected || m->media_rx.old_copies))r=AUDIO_E_BUSY;
    osal_irq_restore(key);return r;
}
#endif
static audio_result install_map_retire(ws63_iob_update_install *m)
{
    audio_result r=ws63_native_iob_update_map_retire(&m->select);
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(r==AUDIO_OK && !m->select.channel->plan.config.role &&
       m->select.control_sequence==m->core.sequence && m->select.control_opcode==AUDIO_IOB_UPDATE_IND) {
        m->progress.map_result=ws63_native_llcp_update_map_read(m->select.channel->acb,m->select.generation,&m->progress.map_control);
        const ws63_open_map_status *o=&m->progress.map_control;const ws63_llcp_tx_token *t=&m->select.control_token;
        if(m->progress.map_result==AUDIO_OK && (o->scope!=t->scope || o->procedure!=t->procedure || o->serial!=t->serial))
            m->progress.map_result=AUDIO_E_STALE;
        m->progress.map_observed=(uint8_t)(m->progress.map_result==AUDIO_OK);
        if(!m->core.negative && !m->cancelling && (m->progress.map_result!=AUDIO_OK || o->held || o->ended!=1 || o->fault || o->saturated || o->map_queued_held))
            r=m->progress.map_result?m->progress.map_result:AUDIO_E_DATA;
    }
#endif
    return r;
}
static audio_result install_control_quiet(void *p)
{
    ws63_iob_update_install *m=install_instance(p);
    /* core serializes its callbacks; this boundary precedes arm and also runs
     * on cancellation. Never clear evidence on retry/cleanup of the same job. */
    if(m->progress_sequence!=m->core.sequence) {
        memset(&m->progress,0,sizeof(m->progress));m->progress_sequence=m->core.sequence;
    }
    uint64_t entered=uapi_tcxo_get_us();
    audio_result r=ws63_native_iob_update_control_quiet(&m->select);
    if(r==AUDIO_OK && m->core.negative && (!m->core.armed || m->cancelling))r=install_map_retire(m);
    return install_observe(m,WS63_UPDATE_CONTROL_QUIET,entered,r);
}
static audio_result install_live(ws63_iob_update_install *m)
{
    ws63_native_iob_update *s=&m->select;ws63_native_channel *c=s->channel;
    if(!m->bound || !s->bound || !c)return AUDIO_E_STATE;
    if(c->generation!=s->generation || c->epoch!=s->epoch || c->task!=s->task ||
       c->build.map_installation!=s->installation || c->crypto_epoch!=s->crypto_epoch)return AUDIO_E_STALE;
    if(c->state!=WS63_CHANNEL_LINK_READY || !c->owned || c->native_retired || c->stop_requested ||
       c->fault || c->needs_parent_close || m->cancelling)return AUDIO_E_STATE;
    return m->resource_guard(m->resource_user,0);
}
static audio_result install_clock_read(void *p,uint64_t *out)
{
    ws63_iob_update_install *m=install_instance(p);audio_result r=ws63_iob_update_enter(&m->select);
    if(r!=AUDIO_OK)return r;
    r=install_live(m);uint64_t now=uapi_tcxo_get_us();
    if(r==AUDIO_OK && !now)r=AUDIO_E_DATA;
    if(r==AUDIO_OK)*out=now;
    m->select.busy=0;return r;
}
static audio_result install_shape(ws63_iob_update_install *m,const audio_iob_update_preparation *p)
{
    if(p->last_old_group>=UINT64_MAX-1u)return AUDIO_E_UNSUPPORTED;
    uint8_t bytes[56];size_t n=0;
    audio_result r=audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&m->select.channel->wire,bytes,56,&n);
    if(r!=AUDIO_OK || n!=56)return AUDIO_E_DATA;
    /* Preserve the complete old cache identity, INCLUDING old instant. The
     * shared scope predicate only ignores the candidate's new instant. */
    if(memcmp(bytes,m->select.accepted,56))return AUDIO_E_STALE;
    return audio_iob_update_phase_match(m->select.accepted,&p->establish);
}
static audio_result install_tx_idle(ws63_iob_update_install *m)
{
    ws63_native_tx_capacity c;
    audio_result r=ws63_native_tx_capacity_get(m->select.channel->handle,m->select.generation,&c);
    if(r!=AUDIO_OK)return r;
    if(!c.paused)return AUDIO_E_STATE;
    if(c.free!=WS63_TX_CREDITS || c.queued || c.inflight || c.done)return AUDIO_E_BUSY;
    return AUDIO_OK;
}
static audio_result install_validate(void *p,const audio_iob_update_preparation *prepared,uint32_t revision,uint64_t deadline)
{
    ws63_iob_update_install *m=install_instance(p);audio_result r=ws63_iob_update_enter(&m->select);
    if(r!=AUDIO_OK)return r;
    r=install_live(m);
    if(r==AUDIO_OK && revision!=m->select.revision)r=AUDIO_E_STALE;
    if(r==AUDIO_OK)r=install_shape(m,prepared);
    if(r==AUDIO_OK) {
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
        if(m->media)r=install_media_prefix(m,prepared->last_old_group,0);
        else
#endif
        r=install_tx_idle(m);
    }
    if(r==AUDIO_OK && ((!install_media(m) && *m->rx_epoch==UINT32_MAX) ||
       (uint32_t)(m->select.window.last+1u)*prepared->establish.group_interval>AUDIO_RADIO_PROJECTION_MAX_TICKS))r=AUDIO_E_UNSUPPORTED;
    if(r==AUDIO_OK)r=ws63_native_llcp_parent(m->select.channel->acb,m->select.generation,&m->parent);
    if(r==AUDIO_OK && m->parent.map_pending)r=AUDIO_E_BUSY;
    uint64_t now=uapi_tcxo_get_us();
    if(r==AUDIO_OK && (!now || now>=deadline))r=now?AUDIO_E_TIMEOUT:AUDIO_E_DATA;
    if(r==AUDIO_OK)r=ws63_native_iob_translate_owned(&prepared->establish,&m->parent,now,m->select.crypto_epoch,&m->plan);
    if(r==AUDIO_OK && (m->plan.config.reservation_ticks!=m->select.channel->plan.config.reservation_ticks ||
       m->plan.config.first_offset_ticks!=m->select.channel->plan.config.first_offset_ticks ||
       m->plan.config.event_ticks!=m->select.channel->plan.config.event_ticks ||
       m->plan.config.phy_profile!=m->select.channel->plan.config.phy_profile))r=AUDIO_E_UNSUPPORTED;
    m->select.busy=0;return r;
}
/* Guards use actual native local placement, not the constructor's initial
 * T500us acquisition advance or an application clock guessed from UART. */
static audio_result WS63_NATIVE_PREP_TEXT install_actual_parent_budget(ws63_iob_update_install *m,const audio_radio_reference *r)
{
    audio_radio_instant remote;
    audio_result mapped=audio_radio_unproject(r,m->select.generation,uapi_tcxo_get_us(),m->first.local_begin,&remote);
    if(mapped!=AUDIO_OK)return mapped;
    uint32_t raw=(remote.coarse-r->remote_tick)&AUDIO_RADIO_MASK;
    int32_t delta=raw<(1u<<29)?(int32_t)raw:-(int32_t)((1u<<30)-raw);
    if(delta>(int32_t)AUDIO_RADIO_PROJECTION_MAX_TICKS || delta<-(int32_t)AUDIO_RADIO_PROJECTION_MAX_TICKS)return AUDIO_E_STALE;
    int32_t us=delta*125+(int32_t)remote.fine_us;
    int32_t period=(int32_t)r->interval_ticks*125;
    if(period<=0)return AUDIO_E_DATA;
    int32_t phase=us%period;if(phase<0)phase+=period;
    uint32_t busy=m->parent.duration_88_ticks>m->parent.duration_92_ticks?m->parent.duration_88_ticks:m->parent.duration_92_ticks;
    audio_iob_parent_window w={.group_ticks=m->plan.config.group_ticks,.parent_ticks=(uint16_t)r->interval_ticks,
        .parent_busy_ticks=(uint16_t)busy,.phase_us=(uint32_t)phase,.occupied_us=m->first.span_us,
        .before_us=AUDIO_WS63_GUARD_BEFORE_US,.after_us=AUDIO_WS63_GUARD_AFTER_US};
    audio_iob_parent_budget result;return audio_iob_parent_measure(&w,&result);
}
static audio_result WS63_NATIVE_PREP_TEXT install_publication_guard(void *p,unsigned phase)
{
    ws63_iob_update_install *m=install_instance(p);ws63_native_iob_update *s=&m->select;
    const audio_iob_update_owner *o=&m->core;const ws63_native_channel *c=s->channel;
    if(!m->bound || !o->active || o->negative || o->poisoned || o->needs_parent_close || m->cancelling ||
       o->sequence!=m->sequence || o->revision!=m->old_revision ||
       o->generation!=s->generation || o->iso_epoch!=s->epoch || c->stop_requested || c->fault ||
       c->generation!=s->generation || c->epoch!=s->epoch || c->build.map_installation!=s->installation ||
       c->crypto_epoch!=s->crypto_epoch || (!install_media(m) && (!m->rx_held || !m->tx_held)) || !m->schedule_held){m->progress.guard_checkpoint[phase]=1;m->progress.guard_result[phase]=AUDIO_E_STALE;return AUDIO_E_STALE;}
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    if(m->media && (*m->rx_epoch!=m->media_epoch || !m->media_rx.cookie ||
       m->media_tx.source_generation!=m->media_generation))return AUDIO_E_STALE;
#endif
    if(phase && !o->armed){m->progress.guard_checkpoint[phase]=1;m->progress.guard_result[phase]=AUDIO_E_STATE;return AUDIO_E_STATE;}
    m->progress.guard_checkpoint[phase]=2;
    audio_result r=m->resource_guard(m->resource_user,phase);
    if(r==AUDIO_OK)m->progress.guard_checkpoint[phase]=3;
    if(r==AUDIO_OK && (!o->active || o->negative || o->poisoned || m->cancelling ||
       o->sequence!=m->sequence || o->revision!=m->old_revision ||
       o->prepared.last_old_group!=m->prepared.last_old_group ||
       o->prepared.effective_tick!=m->prepared.effective_tick ||
       memcmp(&o->prepared.establish,&m->prepared.establish,sizeof(audio_iob_wire))))r=AUDIO_E_STALE;
    audio_radio_reference reference;
    if(r==AUDIO_OK){m->progress.guard_checkpoint[phase]=4;r=ws63_native_llcp_update_guard_observe(&m->parent,&m->first,&reference,&m->progress.parent[phase]);}
    if(r==AUDIO_OK){m->progress.guard_checkpoint[phase]=5;r=install_actual_parent_budget(m,&reference);}
    if(r==AUDIO_OK)m->progress.guard_checkpoint[phase]=6;
    m->progress.guard_result[phase]=r;
    return r;
}
static audio_result install_arm(void *p,const audio_iob_update_preparation *prepared,uint32_t old_revision,
    uint32_t new_revision,uint64_t deadline,uint8_t *retained)
{
    ws63_iob_update_install *m=install_instance(p);audio_result r=ws63_iob_update_enter(&m->select);
    if(r!=AUDIO_OK)return r;
    r=install_live(m);
    if(r==AUDIO_OK && (m->rx_held || m->tx_held || m->schedule_held || m->published))r=AUDIO_E_BUSY;
    if(r==AUDIO_OK && (old_revision!=m->select.revision || new_revision!=old_revision+1u))r=AUDIO_E_STALE;
    if(r==AUDIO_OK)r=install_shape(m,prepared);
    uint64_t now=uapi_tcxo_get_us();
    if(r==AUDIO_OK && (!now || now>=deadline))r=now?AUDIO_E_TIMEOUT:AUDIO_E_DATA;
    if(r==AUDIO_OK) {
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
        if(m->media) {
            r=install_media_prefix(m,prepared->last_old_group,0);
            if(r==AUDIO_OK)r=ws63_native_iob_schedule_claim(m->select.channel->handle,m->select.generation,
                m->select.installation,deadline,&m->lease,&m->view);
            if(r==AUDIO_OK){m->schedule_held=1;*retained=1;}
        } else
#endif
        r=install_tx_idle(m);
    }
    /* Resource STOP-kind preserves the pre-existing paused data path. It is
     * not an SSAP STOP, native termination or channel release. */
    if(r==AUDIO_OK && !install_media(m)) {
        r=ws63_native_tx_drain_begin(m->select.channel->handle,m->select.generation,WS63_TX_DRAIN_STOP,&m->tx);
        if(r==AUDIO_OK){m->tx_held=1;*retained=1;}
    }
    if(r==AUDIO_OK && !install_media(m))r=ws63_native_iob_rx_drain_begin(m->select.channel->handle,m->select.generation,WS63_RX_DRAIN_UPDATE,&m->rx);
    if(m->tx_held || (install_media(m) && m->schedule_held)) {
        m->deadline_us=deadline;m->old_revision=old_revision;m->new_revision=new_revision;
        m->sequence=m->core.sequence;m->prepared=*prepared;
        /* A new job may fail before publication. Never expose the previous
         * job's verified install_readback as evidence for this retained TX lease. */
        memset(&m->programmed,0,sizeof(m->programmed));
        m->progress.armed_us=now;
        memset(&m->before,0,sizeof(m->before));memset(&m->after,0,sizeof(m->after));
        memset(&m->first,0,sizeof(m->first));memset(&m->view,0,sizeof(m->view));
        memset(&m->request,0,sizeof(m->request));
        m->epoch_advanced=m->retired=m->cancelling=0;
    }
    if(r==AUDIO_OK && !install_media(m)) {
        m->rx_held=1;*retained=1;m->prepared=*prepared;m->deadline_us=deadline;
        m->old_revision=old_revision;m->new_revision=new_revision;m->sequence=m->core.sequence;
        m->epoch_advanced=m->retired=m->cancelling=0;
        if(m->rx.epoch!=*m->rx_epoch || m->rx.epoch==UINT32_MAX)r=AUDIO_E_STALE;
    }
    m->select.busy=0;return r;
}
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
/* Original first comparison only. Read-only primary preparation and raw54
 * can advance between refresh and publication. Neither is an RF/END result.
 * Identities/geometry/fine/pending must remain exact. Native still returns
 * STALE; the caller repeats ALL admissions at the same target/deadline. */
static int install_cursor_retry(const ws63_period_attempt *a)
{
    const ws63_schedule_attempt *s=&a->scheduler;const ws63_schedule_cursor *x=&s->expected,*y=&s->current;
    if(a->observed!=1 || a->stage!=9 || a->result!=AUDIO_E_STALE || a->retained ||
       s->publication_stage!=7 || s->stage!=3 || s->result!=AUDIO_E_STALE || s->seen!=1 ||
       !s->mismatch || (s->mismatch&~0x520u) ||
       !x->period || x->period!=y->period || x->duration8_us!=y->duration8_us || x->duration12_us!=y->duration12_us ||
       x->fine!=y->fine || x->pending || y->pending ||
       a->last_old_group==UINT64_MAX || a->completed_groups>a->last_old_group ||
       a->request.event!=(uint16_t)(a->last_old_group+1u))return 0;
    uint16_t advance=(uint16_t)(y->event-x->event),remaining=(uint16_t)(a->request.event-y->event);
    uint16_t processed=(uint16_t)(y->processed_event-x->processed_event);
    uint64_t ticks=(uint64_t)advance*x->period;
    uint32_t target=(a->request.tick-y->tick)&AUDIO_RADIO_MASK;
    if(s->mismatch&0x120u) {
        if((s->mismatch&0x120u)!=0x120u || !advance || advance>=0x8000u ||
           ticks>AUDIO_RADIO_PROJECTION_MAX_TICKS || ((y->tick-x->tick)&AUDIO_RADIO_MASK)!=ticks)return 0;
    } else if(advance || y->tick!=x->tick)return 0;
    if(s->mismatch&0x400u) {
        /* Pinned es_set_processed_sn writes a prepared node SN into cfg54.
         * Anchor its modulo16 value to OUR full native program cursor. No
         * backward/half-range/startup sentinel or unrelated progress accepted.
         * completed_groups here counts START/CANCEL programming, not RF END. */
        if(!processed || processed>=0x8000u || !a->completed_groups ||
           y->processed_event!=(uint16_t)(a->completed_groups-1u) ||
           processed>a->completed_groups-1u)return 0;
    } else if(processed)return 0;
    return remaining && remaining<0x8000u && target && target<=AUDIO_RADIO_PROJECTION_MAX_TICKS;
}
static int install_same_target(const ws63_native_schedule_request *a,const ws63_native_schedule_request *b)
{
    return a->period==b->period && a->tick==b->tick && a->event==b->event && a->fine==b->fine &&
        a->deadline_us==b->deadline_us;
}
#endif
static audio_result install_target(ws63_iob_update_install *m)
{
    ws63_iob_schedule_position pos;audio_result r=ws63_iob_update_position(&m->select,&pos);
    if(r!=AUDIO_OK)return r;
    uint16_t raw=(uint16_t)(m->view.event-pos.next_event);
    int32_t delta=raw<0x8000u?(int32_t)raw:(int32_t)raw-65536;
    if(delta<0 && pos.next_group<(uint64_t)(-delta))return AUDIO_E_STALE;
    if(delta>=0 && pos.next_group>UINT64_MAX-(uint32_t)delta)return AUDIO_E_DATA;
    uint64_t view_group=delta<0?pos.next_group-(uint32_t)(-delta):pos.next_group+(uint32_t)delta;
    uint64_t first_new=m->prepared.last_old_group+1u;
    if(first_new<=pos.next_group || view_group>first_new || first_new-view_group>=0x8000u)return AUDIO_E_STALE;
    uint32_t old_period=m->select.channel->wire.group_interval;
    int64_t ticks=(int64_t)(first_new-view_group)*old_period+
        (int64_t)m->core.indication.update_offset-old_period;
    if(ticks<=0 || ticks>AUDIO_RADIO_PROJECTION_MAX_TICKS)return AUDIO_E_STALE;
    m->request=(ws63_native_schedule_request){.period=m->plan.config.group_ticks,
        .tick=(m->view.tick+(uint32_t)ticks)&AUDIO_RADIO_MASK,.fine=m->view.fine,
        .event=(uint16_t)first_new,.deadline_us=m->deadline_us};
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    /* Rebuild all admissions from the fresh primary cursor, but never slide
     * the already agreed local target or extend its original deadline. */
    if(m->progress.cursor_retries && (!install_same_target(&m->request,&m->progress.first_cursor_retry.request) ||
       m->view.environment!=m->retry_environment || m->view.node!=m->retry_node ||
       m->view.configuration!=m->retry_configuration || m->view.task_id!=m->retry_task))return AUDIO_E_STALE;
#endif
    return ws63_native_llcp_first_map(m->select.channel->acb,m->select.generation,
        /* Match the REAL reservation used by the native START map hook:
         * START-125us through reservation+125us, including coarse wrap. */
        (audio_radio_instant){(m->request.tick-1u)&AUDIO_RADIO_MASK,m->request.fine},
        (uint32_t)m->plan.config.reservation_ticks*125u+250u,&m->first);
}
static audio_result install_progress(ws63_iob_update_install *m)
{
    uint64_t entered;audio_result r=install_live(m);if(r!=AUDIO_OK)return r;
    uint64_t now=uapi_tcxo_get_us();if(!now || now>=m->deadline_us)return now?AUDIO_E_TIMEOUT:AUDIO_E_DATA;
    if(!m->published) {
        entered=uapi_tcxo_get_us();
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
        if(m->media)r=install_media_prefix(m,m->prepared.last_old_group,0);
        else
#endif
        r=ws63_native_tx_drain_quiescent(&m->tx);
        r=install_observe(m,WS63_UPDATE_TX_QUIET,entered,r);if(r!=AUDIO_OK)return r;
        entered=uapi_tcxo_get_us();
        if(!install_media(m))r=ws63_native_iob_rx_drain_quiescent(&m->rx);
        r=install_observe(m,WS63_UPDATE_RX_QUIET,entered,r);if(r!=AUDIO_OK)return r;
        if(!m->schedule_held) {
            entered=uapi_tcxo_get_us();r=ws63_native_iob_schedule_claim(m->select.channel->handle,m->select.generation,m->select.installation,
                m->deadline_us,&m->lease,&m->view);
            r=install_observe(m,WS63_UPDATE_RESERVE,entered,r);
            if(r!=AUDIO_OK)return r;
            m->schedule_held=1;
        }
        entered=uapi_tcxo_get_us();r=ws63_native_iob_update_checkpoint(&m->lease,1,&m->before,&m->progress.ended[0]);
        r=install_observe(m,WS63_UPDATE_IDENTITY,entered,r);if(r!=AUDIO_OK)return r;
        entered=uapi_tcxo_get_us();r=ws63_native_iob_schedule_refresh(&m->lease,&m->view);
        r=install_observe(m,WS63_UPDATE_REFRESH,entered,r);if(r!=AUDIO_OK)return r;
        entered=uapi_tcxo_get_us();r=install_target(m);
        r=install_observe(m,WS63_UPDATE_TARGET,entered,r);if(r!=AUDIO_OK)return r;
        uint8_t retained=0;
        entered=uapi_tcxo_get_us();
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
        r=ws63_native_iob_period_arm_observe(&m->lease,&m->view,&m->request,m->prepared.last_old_group,
            install_publication_guard,m,&retained,&m->progress.attempt);
#else
        r=ws63_native_iob_period_arm(&m->lease,&m->view,&m->request,m->prepared.last_old_group,install_publication_guard,m,&retained);
#endif
        r=install_observe(m,WS63_UPDATE_PUBLISH,entered,r);
        if(retained)m->published=1;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
        if(!retained && r==AUDIO_E_STALE && install_cursor_retry(&m->progress.attempt)) {
            if(m->progress.cursor_retries==UINT32_MAX){m->progress.saturated=1;return AUDIO_E_RESOURCE;}
            if(!m->progress.cursor_retries) {
                m->progress.first_cursor_retry=m->progress.attempt;
                m->retry_environment=m->view.environment;m->retry_node=m->view.node;
                m->retry_configuration=m->view.configuration;m->retry_task=m->view.task_id;
            }
            ++m->progress.cursor_retries;
            /* Keep the SAME owner, leases, wire/last_old/target and deadline.
             * Next ordinary Host poll redoes quiet/checkpoint/refresh/target,
             * actual map/parent/budget/crypto guards and exact publication. */
            return AUDIO_E_BUSY;
        }
#endif
        if(r!=AUDIO_OK)return r;
        return AUDIO_E_BUSY;
    }
    entered=uapi_tcxo_get_us();r=ws63_native_iob_period_read(&m->lease,&m->programmed);
    r=install_observe(m,WS63_UPDATE_READBACK,entered,r);if(r!=AUDIO_OK)return r;
    if(m->programmed.fault)return m->programmed.fault;
    if(!m->programmed.verified)return AUDIO_E_BUSY;
    if(!m->programmed.map_verified || m->programmed.map_revision!=m->first.revision ||
       m->programmed.map_effective!=m->first.instant || memcmp(m->programmed.sed_map,m->first.sed_map,10))return AUDIO_E_DATA;
    if(m->programmed.local_tick!=m->request.tick || m->programmed.fine!=m->request.fine ||
       m->programmed.event!=m->request.event || m->programmed.new_period!=m->plan.config.group_ticks)return AUDIO_E_DATA;
    entered=uapi_tcxo_get_us();r=ws63_native_iob_update_checkpoint(&m->lease,m->prepared.last_old_group+2u,&m->after,&m->progress.ended[1]);
    r=install_observe(m,WS63_UPDATE_AFTER_IDENTITY,entered,r);
    if(r!=AUDIO_OK)return r;
    if(m->after.group_ticks!=m->plan.config.group_ticks || m->after.position.tx_counter<m->before.position.tx_counter ||
       m->after.rx_base<m->before.rx_base)return AUDIO_E_DATA;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    if(m->media)return install_media_prefix(m,m->prepared.last_old_group,1);
#endif
    return AUDIO_OK;
}
static audio_result install_readback(void *p,audio_iob_update_readback *out)
{
    ws63_iob_update_install *m=install_instance(p);audio_result r=ws63_iob_update_enter(&m->select);
    if(r!=AUDIO_OK)return r;
    r=install_progress(m);
    if(r==AUDIO_OK) {
        audio_iob_update_readback b={.generation=m->select.generation,.iso_epoch=m->select.epoch,
            .old_revision=m->old_revision,.new_revision=m->new_revision,.effective_tick=m->prepared.effective_tick,
            .crypto_epoch=m->select.crypto_epoch,.last_old_group=m->prepared.last_old_group,
            .tx_identity_before=m->before.position.tx_counter,.tx_identity_after=m->after.position.tx_counter,
            .rx_identity_before=m->before.rx_base,.rx_identity_after=m->after.rx_base};
        size_t n=0;r=audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&m->prepared.establish,b.establish,56,&n);
        if(r==AUDIO_OK && n==56)*out=b;else r=AUDIO_E_DATA;
    }
    m->select.busy=0;return r;
}
static audio_result install_cancel(void *p,uint32_t revision)
{
    ws63_iob_update_install *m=install_instance(p);audio_result r=ws63_iob_update_enter(&m->select);
    if(r!=AUDIO_OK)return r;
    if(revision!=m->new_revision)r=AUDIO_E_STALE;
    else {
        m->cancelling=1;
        /* A native fault can invalidate live() before Host readback runs.
         * Preserve the exact retained status before releasing its lease; a
         * fault snapshot is not a successful install or a cleanup permission. */
        if(m->published && m->schedule_held) {
            (void)ws63_native_iob_period_read(&m->lease,&m->programmed);
        }
        if(m->published) {
            r=ws63_native_channel_close(m->select.channel,m->select.epoch,0x13,1);
            if(r==AUDIO_E_BUSY)r=AUDIO_OK;
        }
    }
    m->select.busy=0;return r;
}
static audio_result install_retired(void *p,uint32_t revision)
{
    ws63_iob_update_install *m=install_instance(p);audio_result r=ws63_iob_update_enter(&m->select);
    if(r!=AUDIO_OK)return r;
    if(revision!=m->new_revision)r=AUDIO_E_STALE;
    if(r==AUDIO_OK && m->retired){m->select.busy=0;return AUDIO_OK;}
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    if(r==AUDIO_OK && m->media && !m->cancelling)r=install_media_prefix(m,m->prepared.last_old_group,1);
#endif
    if(r==AUDIO_OK && m->rx_held)r=ws63_native_iob_rx_drain_quiescent(&m->rx);
    if(r==AUDIO_OK && m->tx_held)r=ws63_native_tx_drain_quiescent(&m->tx);
    if(r==AUDIO_OK && m->schedule_held) {
        r=ws63_native_iob_schedule_release(&m->lease);
        if(r==AUDIO_OK)m->schedule_held=0;
    }
    if(r==AUDIO_OK && !m->cancelling)r=install_live(m);
    if(r==AUDIO_OK && m->rx_held && !m->cancelling && !m->epoch_advanced) {
        r=ws63_native_iob_rx_epoch(m->select.channel->handle,m->select.generation,m->rx.epoch+1u);
        if(r==AUDIO_OK)m->epoch_advanced=1;
    }
    if(r==AUDIO_OK && m->rx_held) {
        r=ws63_native_iob_rx_drain_end(&m->rx,!m->cancelling);
        if(r==AUDIO_OK){m->rx_held=0;if(!m->cancelling)*m->rx_epoch=m->rx.epoch+1u;}
    }
    if(r==AUDIO_OK && m->tx_held) {
        r=ws63_native_tx_drain_end(&m->tx,0);
        if(r==AUDIO_OK)m->tx_held=0;
    }
    if(r==AUDIO_OK) {
        m->select.busy=0;r=install_map_retire(m);m->select.busy=1;
    }
    if(r==AUDIO_OK && !m->cancelling) {
        ws63_native_channel *c=m->select.channel;
        m->plan.config.first_map=c->plan.config.first_map; /* original construction proof */
        c->wire=m->prepared.establish;c->origin_group=m->prepared.last_old_group+1u;
        c->plan=m->plan;c->parent=m->parent;
    }
    if(r==AUDIO_OK){m->retired=1;m->published=0;}
    m->select.busy=0;return r;
}
audio_result ws63_native_iob_update_install_bind(ws63_iob_update_install *m,ws63_native_channel *c,
    audio_iob_labels *labels,const ws63_iob_update_window *window,ws63_iob_empty_guard guard,void *user,uint32_t *epoch)
{
    if(!m || !c || !labels || !window || !guard || !epoch)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt() || c->task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(m->bound || m->core.bound || m->select.bound)return AUDIO_E_BUSY;
    audio_result r=guard(user,0);if(r!=AUDIO_OK)return r;
    r=ws63_native_iob_update_select_bind(&m->select,c,window);if(r!=AUDIO_OK)return r;
    m->resource_guard=guard;m->resource_user=user;m->rx_epoch=epoch;m->bound=1;
    audio_iob_update_ops ops={.user=&m->select,.clock=install_clock_read,
        .choose=ws63_native_iob_update_choose,.resolve=ws63_native_iob_update_resolve,.validate=install_validate,
        .send=ws63_native_iob_update_send,.control_quiet=install_control_quiet,
        .arm=install_arm,.readback=install_readback,.cancel=install_cancel,.retired=install_retired};
    r=audio_iob_update_bind(&m->core,labels,&c->wire,1,c->crypto_epoch,&ops);
    if(r!=AUDIO_OK)memset(m,0,sizeof(*m)); /* no resources/callbacks acquired by bind */
    return r;
}
audio_result ws63_native_iob_update_install_bind_media(ws63_iob_update_install *m,ws63_native_channel *c,
    audio_iob_labels *labels,const ws63_iob_update_window *window,ws63_iob_empty_guard guard,void *user,uint32_t *epoch,uint32_t source)
{
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    if(!epoch || !*epoch || !source)return AUDIO_E_ARGUMENT;
    audio_result r=ws63_native_iob_update_install_bind(m,c,labels,window,guard,user,epoch);
    if(r!=AUDIO_OK)return r;
    m->media=1;m->media_generation=source;m->media_epoch=*epoch;
    ws63_iob_schedule_position position;r=ws63_iob_update_position(&m->select,&position);
    if(r==AUDIO_OK)r=install_media_prefix(m,position.next_group,0);
    if(r!=AUDIO_OK)memset(m,0,sizeof(*m)); /* bind owns no native/control resources */
    return r;
#else
    (void)m;(void)c;(void)labels;(void)window;(void)guard;(void)user;(void)epoch;(void)source;
    return AUDIO_E_UNSUPPORTED;
#endif
}
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
audio_result ws63_native_iob_update_timeline(ws63_iob_update_install *m,audio_iob_collect_cutover *out)
{
    if(!m || !out || !m->bound || !m->media)return AUDIO_E_STATE;
    if(osal_in_interrupt() || m->select.task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    const audio_iob_update_owner *o=&m->core;ws63_native_channel *c=m->select.channel;
    if(!c || c->generation!=m->select.generation || c->epoch!=m->select.epoch ||
       c->build.map_installation!=m->select.installation || c->crypto_epoch!=m->select.crypto_epoch)return AUDIO_E_STALE;
    if(c->fault || c->stop_requested || c->state!=WS63_CHANNEL_LINK_READY || c->native_retired)return AUDIO_E_STATE;
    audio_iob_collect_cutover v={.before=&c->wire,.after=&c->wire,.old_origin=c->origin_group,.new_origin=c->origin_group};
    /* No cutover is represented by equal origins; caller uses its unchanged
     * current path. A REQ/proposal alone never becomes an accepted RX axis. */
    if(o->active) {
        if(o->negative || o->poisoned || m->cancelling || !m->media_generation || *m->rx_epoch!=m->media_epoch)
            return AUDIO_E_STATE;
        if(o->prepared_valid && (o->received || (o->sent && o->tx_opcode==AUDIO_IOB_UPDATE_IND))) {
            if(o->prepared.last_old_group>=((UINT64_C(1)<<39)-2u))return AUDIO_E_UNSUPPORTED;
            v.after=&o->prepared.establish;v.new_origin=o->prepared.last_old_group+1u;
            if(v.new_origin<=v.old_origin)return AUDIO_E_STALE;
            v.new_tx_ready=(uint8_t)(m->published && o->armed);
        }
    }
    *out=v;return AUDIO_OK;
}
audio_result ws63_native_iob_update_rx_axis(ws63_iob_update_install *m,uint64_t counter,
    const audio_iob_wire **wire,uint64_t *origin)
{
    if(!wire || !origin)return AUDIO_E_ARGUMENT;
    audio_iob_collect_cutover t;audio_result r=ws63_native_iob_update_timeline(m,&t);
    if(r!=AUDIO_OK)return r;
    if(counter<t.old_origin)return AUDIO_E_STALE;
    if(t.new_origin>t.old_origin && counter>=t.new_origin) {
        if(!t.new_tx_ready || !m->schedule_held)return AUDIO_E_BUSY;
        r=ws63_native_iob_period_read(&m->lease,&m->programmed);
        if(r!=AUDIO_OK)return r;
        if(m->programmed.fault)return m->programmed.fault;
        if(!m->programmed.verified || !m->programmed.configured || !m->programmed.map_verified)return AUDIO_E_BUSY;
        if(m->programmed.last_old_group+1u!=t.new_origin || m->programmed.event!=m->request.event ||
           m->programmed.local_tick!=m->request.tick || m->programmed.fine!=m->request.fine ||
           m->programmed.new_period!=t.after->group_interval || m->programmed.generation!=m->select.generation ||
           m->programmed.installation!=m->select.installation || m->programmed.sequence!=m->lease.sequence ||
           m->programmed.handle!=m->select.channel->handle || m->programmed.published!=1 ||
           m->programmed.map_revision!=m->first.revision || m->programmed.map_effective!=m->first.instant ||
           memcmp(m->programmed.sed_map,m->first.sed_map,10))return AUDIO_E_STALE;
        *wire=t.after;*origin=t.new_origin;
    } else {*wire=t.before;*origin=t.old_origin;}
    return AUDIO_OK;
}
#endif
