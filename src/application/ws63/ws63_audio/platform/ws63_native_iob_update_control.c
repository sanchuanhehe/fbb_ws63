#include "ws63_native_iob_update_internal.h"

static audio_result update_control_identity(const ws63_native_iob_update *m)
{
    const ws63_native_channel *c=m->channel;
    return c->task==m->task && c->generation==m->generation && c->epoch==m->epoch &&
        c->build.map_installation==m->installation?AUDIO_OK:AUDIO_E_STALE;
}
static audio_result publish_guard(void *user)
{
    ws63_native_iob_update *m=user;ws63_iob_schedule_position p;
    return ws63_iob_update_position(m,&p);
}
static int same_token(const ws63_llcp_tx_token *a,const ws63_llcp_tx_token *b)
{ return a->generation==b->generation && a->scope==b->scope && a->procedure==b->procedure && a->serial==b->serial; }
audio_result ws63_native_iob_update_send(void *user,uint16_t op,const audio_iob_wire *w,
    uint32_t sequence,uint64_t deadline)
{
    ws63_native_iob_update *m=user;
    if(!w || !sequence || !deadline)return AUDIO_E_ARGUMENT;
    if(op!=AUDIO_IOB_UPDATE_REQ && op!=AUDIO_IOB_UPDATE_IND)return AUDIO_E_UNSUPPORTED;
    audio_result r=ws63_iob_update_enter(m);if(r!=AUDIO_OK)return r;
    r=update_control_identity(m);
    if(r==AUDIO_OK && m->control_owned)r=AUDIO_E_BUSY;
    if(r==AUDIO_OK && sequence<=m->control_sequence)r=AUDIO_E_STALE;
    if(r==AUDIO_OK && (w->set_id!=m->channel->wire.set_id || w->group_id!=m->channel->wire.group_id))r=AUDIO_E_STALE;
    ws63_iob_schedule_position position;
    if(r==AUDIO_OK)r=ws63_iob_update_live(m,&m->channel->wire,m->revision,&position);
    ws63_llcp_tx_token token;
    if(r==AUDIO_OK)r=ws63_native_llcp_send_update_owned(m->channel->acb,m->generation,m->epoch,
        op,w,deadline,publish_guard,m,&token);
    /* Native non-OK means no publication/ownership; only actual success may
     * advance this mapping. ACK publication in IRQ cannot run Host delivery
     * until this serialized call has recorded the original producer token. */
    if(r==AUDIO_OK) {
        m->control_token=token;m->control_sequence=sequence;m->control_opcode=op;
        m->control_owned=1;m->control_acked=0;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
        if(op==AUDIO_IOB_UPDATE_IND && !m->channel->plan.config.role)m->map_owned=1;
#endif
    }
    m->busy=0;return r;
}
audio_result ws63_native_iob_update_control_quiet(void *user)
{
    ws63_native_iob_update *m=user;audio_result r=ws63_iob_update_enter(m);if(r!=AUDIO_OK)return r;
    r=update_control_identity(m);
    if(r==AUDIO_OK && m->control_owned) {
        r=ws63_native_llcp_release_owned(m->channel->acb,&m->control_token);
        if(r==AUDIO_E_STATE && ws63_native_llcp_quiescent(m->channel->acb,m->generation)==AUDIO_OK)r=AUDIO_OK;
        if(r==AUDIO_OK)m->control_owned=0;
    }
    if(r==AUDIO_OK) {
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
        r=ws63_native_llcp_update_map_idle(m->channel->acb,m->generation,m->map_owned?&m->control_token:NULL);
#else
        r=ws63_native_llcp_control_idle(m->channel->acb,m->generation);
#endif
        if(r==AUDIO_E_STATE && ws63_native_llcp_quiescent(m->channel->acb,m->generation)==AUDIO_OK)r=AUDIO_OK;
    }
    m->busy=0;return r;
}
audio_result ws63_native_iob_update_map_retire(ws63_native_iob_update *m)
{
    audio_result r=ws63_iob_update_enter(m);if(r!=AUDIO_OK)return r;
    r=update_control_identity(m);
    if(r==AUDIO_OK && m->map_owned) {
        if(m->control_owned)r=AUDIO_E_BUSY;
        else {
            r=ws63_native_llcp_update_map_release(m->channel->acb,&m->control_token);
            if(r==AUDIO_E_STATE && ws63_native_llcp_quiescent(m->channel->acb,m->generation)==AUDIO_OK)r=AUDIO_OK;
            if(r==AUDIO_OK)m->map_owned=0;
        }
    }
    m->busy=0;return r;
}

audio_result ws63_native_iob_update_control_event(ws63_native_iob_update *m,audio_iob_update_owner *owner,
    uint32_t generation,ws63_llcp_event event,uint16_t op,const audio_iob_wire *w,audio_result result,
    uint64_t now,uint64_t deadline)
{
    if(!owner)return AUDIO_E_ARGUMENT;
    audio_result r=ws63_iob_update_enter(m);if(r!=AUDIO_OK)return r;
    r=update_control_identity(m);
    if(r==AUDIO_OK && (generation!=m->generation || owner->generation!=m->generation || owner->iso_epoch!=m->epoch))r=AUDIO_E_STALE;
    if(r==AUDIO_OK && (!owner->bound || owner->ops.user!=m || owner->crypto_epoch!=m->crypto_epoch ||
       owner->role!=m->channel->plan.config.role))r=AUDIO_E_STATE;
    if(r!=AUDIO_OK){m->busy=0;return r;}
    if(event!=WS63_LLCP_FAULT && op!=AUDIO_IOB_UPDATE_REQ && op!=AUDIO_IOB_UPDATE_IND){m->busy=0;return AUDIO_E_STALE;}
    ws63_llcp_delivery delivery;
    r=ws63_native_llcp_delivery(m->channel->acb,generation,&delivery);
    if(r==AUDIO_OK && (delivery.opcode!=op || delivery.token.generation!=generation))r=AUDIO_E_STALE;
    if(r==AUDIO_OK && event==WS63_LLCP_FAULT) {
        if(op || delivery.association!=WS63_LLCP_ASSOC_NONE || delivery.token.serial || result==AUDIO_OK)r=AUDIO_E_STALE;
        else {
            m->needs_parent_close=1;(void)audio_iob_update_cancel(owner,AUDIO_E_STATE);r=AUDIO_E_STATE;
        }
    } else if(r==AUDIO_OK && event==WS63_LLCP_TX_ACK) {
        if(!owner->active || !owner->sent || owner->sequence!=m->control_sequence ||
           m->control_opcode!=op || !m->control_owned || m->control_acked || !delivery.owned ||
           delivery.association!=WS63_LLCP_ASSOC_NATIVE_ACK || !same_token(&delivery.token,&m->control_token))r=AUDIO_E_STALE;
        else if(result!=AUDIO_OK)r=result;
        else {
            m->control_acked=1;
            r=audio_iob_update_on_event(owner,generation,m->epoch,m->control_sequence,AUDIO_UPDATE_TX_ACK,op,NULL,now,deadline);
        }
    } else if(r==AUDIO_OK && event==WS63_LLCP_RX) {
        if(delivery.association!=WS63_LLCP_ASSOC_NONE || delivery.token.scope || delivery.token.procedure || delivery.token.serial)r=AUDIO_E_STALE;
        else if(result!=AUDIO_OK)r=result;
        else r=audio_iob_update_on_event(owner,generation,m->epoch,0,AUDIO_UPDATE_RX,op,w,now,deadline);
    } else if(r==AUDIO_OK && (event==WS63_LLCP_PEER_REJECT || event==WS63_LLCP_PEER_UNKNOWN)) {
        if(!owner->active || !owner->sent || owner->sequence!=m->control_sequence || m->control_opcode!=op)r=AUDIO_E_STALE;
        else if(delivery.association==WS63_LLCP_ASSOC_REJECT_CANDIDATE &&
                !same_token(&delivery.token,&m->control_token))r=AUDIO_E_STALE;
        else {
            /* Opcode-only wire cannot establish the exact response identity.
             * No fabricated REJECT/declined or successful rollback. */
            m->needs_parent_close=1;(void)audio_iob_update_cancel(owner,AUDIO_E_STATE);r=AUDIO_E_STATE;
        }
    } else if(r==AUDIO_OK)r=AUDIO_E_ARGUMENT;
    if(owner->needs_parent_close)m->needs_parent_close=1;
    m->busy=0;return r;
}
