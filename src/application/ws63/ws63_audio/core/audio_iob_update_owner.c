#include "audio_iob_update_owner.h"
#include <string.h>

static int context(const audio_iob_update_owner *m)
{ return m && m->bound && !m->busy; }
static audio_result clock_valid(audio_iob_update_owner *m,uint64_t now)
{
    if(!now || now<m->last_us)return AUDIO_E_DATA;
    m->last_us=now;return AUDIO_OK;
}
static int retry(audio_result r)
{ return r==AUDIO_E_BUSY || r==AUDIO_E_NO_CREDIT; }
static audio_result refresh(audio_iob_update_owner *m)
{
    uint64_t now=0;m->busy=1;audio_result r=m->ops.clock(m->ops.user,&now);m->busy=0;
    if(r==AUDIO_OK)r=clock_valid(m,now);
    if(r==AUDIO_OK && now>=m->deadline_us)r=AUDIO_E_TIMEOUT;
    return r;
}
static audio_result label(audio_iob_update_owner *m,uint8_t tag)
{
    audio_iob_labels *l=m->labels;
    if(l->generation!=m->generation || l->epoch!=m->iso_epoch)return AUDIO_E_STALE;
    if(l->busy || l->active || l->finished)return AUDIO_E_BUSY;
    if(l->poisoned || tag>=AUDIO_IOB_LABEL_COUNT || !l->labels[tag].valid ||
       l->labels[tag].epoch!=m->iso_epoch)return AUDIO_E_STATE;
    audio_result r=audio_iob_parameters_decode(AUDIO_IOB_PARAMETERS_REQ,l->labels[tag].bytes,
        AUDIO_IOB_PARAMETER_BYTES,&m->scratch);
    if(r==AUDIO_OK && (m->scratch.tag!=tag || m->scratch.set_id!=m->current.set_id ||
       m->scratch.group_id!=m->current.group_id))return AUDIO_E_DATA;
    return r;
}
static audio_result begin(audio_iob_update_owner *m,uint8_t tag,uint64_t now,uint64_t deadline)
{
    if(m->active || m->finished)return AUDIO_E_BUSY;
    if(m->poisoned)return AUDIO_E_STATE;
    if(!now || deadline<=now || deadline-now>2000000u || m->sequence==UINT32_MAX || m->revision==UINT32_MAX)
        return AUDIO_E_ARGUMENT;
    audio_result r=label(m,tag);if(r!=AUDIO_OK)return r;
    r=clock_valid(m,now);if(r!=AUDIO_OK)return r;
    ++m->sequence;m->procedure_revision=m->revision;m->deadline_us=deadline;m->tag=tag;m->active=1;m->result=AUDIO_OK;
    m->sent=m->acked=m->received=m->prepared_valid=m->armed=m->applied=m->cancel_requested=m->negative=m->declined=0;
    m->tx_opcode=0;return AUDIO_OK;
}
static void failure(audio_iob_update_owner *m,audio_result r)
{
    if(!m->negative)m->result=r;
    m->negative=1;
    if(m->armed || m->received || (m->sent && !m->declined)) {
        m->poisoned=1;m->needs_parent_close=1;
    }
}
audio_result audio_iob_update_bind(audio_iob_update_owner *m,audio_iob_labels *l,
    const audio_iob_wire *current,uint32_t revision,uint32_t crypto_epoch,const audio_iob_update_ops *ops)
{
    if(!m || !l || !current || !revision || !ops || !ops->clock || !ops->choose || !ops->resolve || !ops->validate ||
       !ops->send || !ops->control_quiet || !ops->arm || !ops->readback || !ops->cancel || !ops->retired)
        return AUDIO_E_ARGUMENT;
    if(m->bound)return AUDIO_E_BUSY;
    if(!l->bound || !l->generation || !l->epoch || l->role>1 || l->busy || l->active || l->finished || l->poisoned)
        return AUDIO_E_STATE;
    if(current->slot!=4)return AUDIO_E_UNSUPPORTED;
    uint8_t bytes[56];size_t n=0;
    audio_result r=audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,current,bytes,sizeof(bytes),&n);
    if(r!=AUDIO_OK)return r;
    memset(m,0,sizeof(*m));m->current=*current;m->labels=l;m->ops=*ops;
    m->generation=l->generation;m->iso_epoch=l->epoch;m->role=l->role;m->revision=revision;
    m->crypto_epoch=crypto_epoch;m->bound=1;return AUDIO_OK;
}
audio_result audio_iob_update_request(audio_iob_update_owner *m,uint32_t generation,
    uint32_t epoch,uint8_t tag,uint64_t now,uint64_t deadline)
{
    if(!context(m))return AUDIO_E_CONTEXT;
    if(generation!=m->generation || epoch!=m->iso_epoch)return AUDIO_E_STALE;
    return begin(m,tag,now,deadline);
}
static int same_indication(const audio_iob_wire *a,const audio_iob_wire *b)
{
    return a->tag==b->tag && a->set_id==b->set_id && a->group_id==b->group_id &&
        a->instant==b->instant && a->update_offset==b->update_offset;
}
audio_result audio_iob_update_on_event(audio_iob_update_owner *m,uint32_t generation,
    uint32_t epoch,uint32_t procedure,audio_iob_update_event e,uint16_t op,const audio_iob_wire *w,uint64_t now,uint64_t deadline)
{
    if(!context(m))return AUDIO_E_CONTEXT;
    if(generation!=m->generation || epoch!=m->iso_epoch)return AUDIO_E_STALE;
    if(e!=AUDIO_UPDATE_RX && e!=AUDIO_UPDATE_TX_ACK && e!=AUDIO_UPDATE_REJECT)return AUDIO_E_ARGUMENT;
    if(e==AUDIO_UPDATE_RX && procedure)return AUDIO_E_ARGUMENT;
    if(e!=AUDIO_UPDATE_RX && procedure!=m->sequence)return AUDIO_E_STALE;
    audio_result r=clock_valid(m,now);if(r!=AUDIO_OK){if(m->active)failure(m,r);return r;}
    if(e==AUDIO_UPDATE_TX_ACK) {
        if(!m->active || !m->sent || m->acked || op!=m->tx_opcode)return AUDIO_E_STALE;
        m->acked=1;return AUDIO_OK;
    }
    if(e==AUDIO_UPDATE_REJECT) {
        if(!m->active || !m->sent || op!=m->tx_opcode || m->received || m->armed)return AUDIO_E_STALE;
        m->declined=1;failure(m,AUDIO_E_UNSUPPORTED);return AUDIO_OK;
    }
    if(!w || (op!=AUDIO_IOB_UPDATE_REQ && op!=AUDIO_IOB_UPDATE_IND))return AUDIO_E_ARGUMENT;
    if((op==AUDIO_IOB_UPDATE_REQ && m->role) || (op==AUDIO_IOB_UPDATE_IND && !m->role))return AUDIO_E_STATE;
    uint8_t bytes[9];size_t n=0;
    if(audio_iob_wire_encode(op,w,bytes,sizeof(bytes),&n)!=AUDIO_OK)return AUDIO_E_DATA;
    if(w->set_id!=m->current.set_id || w->group_id!=m->current.group_id)return AUDIO_E_STALE;
    if(m->active) {
        if(w->tag!=m->tag) {
            if(op==AUDIO_IOB_UPDATE_IND){m->received=1;failure(m,AUDIO_E_DATA);return AUDIO_E_DATA;}
            return AUDIO_E_BUSY;
        }
        if(m->received) {
            if(op==AUDIO_IOB_UPDATE_IND && same_indication(&m->indication,w))return AUDIO_OK;
            failure(m,AUDIO_E_DATA);return AUDIO_E_DATA;
        }
        if(op==AUDIO_IOB_UPDATE_REQ)return AUDIO_OK; /* native duplicate request; do not renew deadline */
    } else {
        r=begin(m,(uint8_t)w->tag,now,deadline);
        if(r!=AUDIO_OK) {
            /* Peer has already announced a change we cannot safely honor.
             * No successful take/implicit old-schedule continuation. */
            if(op==AUDIO_IOB_UPDATE_IND){m->poisoned=1;m->needs_parent_close=1;}
            return r;
        }
    }
    if(op==AUDIO_IOB_UPDATE_IND) {m->indication=*w;m->received=1;}
    return AUDIO_OK;
}
audio_result audio_iob_update_cancel(audio_iob_update_owner *m,audio_result reason)
{
    if(!context(m))return AUDIO_E_CONTEXT;
    if(reason==AUDIO_OK || retry(reason))return AUDIO_E_ARGUMENT;
    if(m->active)failure(m,reason);
    return AUDIO_OK;
}
static audio_result abort_poll(audio_iob_update_owner *m)
{
    audio_result r;
    if(m->armed && !m->cancel_requested) {
        m->busy=1;r=m->ops.cancel(m->ops.user,m->revision+1u);m->busy=0;
        if(r!=AUDIO_OK)return AUDIO_E_BUSY;
        m->cancel_requested=1;return AUDIO_E_BUSY;
    }
    m->busy=1;r=m->ops.control_quiet(m->ops.user);
    if(r==AUDIO_OK && m->armed)r=m->ops.retired(m->ops.user,m->revision+1u);
    m->busy=0;if(r!=AUDIO_OK)return AUDIO_E_BUSY;
    m->active=0;m->finished=1;return AUDIO_OK;
}
static audio_result prepare(audio_iob_update_owner *m)
{
    audio_result r=label(m,m->tag);if(r!=AUDIO_OK)return r;
    uint64_t ordinal=0;m->busy=1;
    if(!m->role)r=m->ops.choose(m->ops.user,&m->current,m->revision,m->tag,&m->indication,&ordinal);
    else r=m->ops.resolve(m->ops.user,&m->current,m->revision,&m->indication,&ordinal);
    m->busy=0;if(r!=AUDIO_OK)return r;
    if(m->indication.tag!=m->tag)return AUDIO_E_DATA;
    r=audio_iob_update_prepare_at(&m->current,m->origin_group,ordinal,AUDIO_IOB_PARAMETERS_REQ,&m->scratch,&m->indication,&m->prepared);
    if(r!=AUDIO_OK)return r;
    m->busy=1;r=m->ops.validate(m->ops.user,&m->prepared,m->revision,m->deadline_us);m->busy=0;
    if(r==AUDIO_OK)m->prepared_valid=1;
    return r;
}
static audio_result readback(audio_iob_update_owner *m)
{
    m->busy=1;audio_result r=m->ops.readback(m->ops.user,&m->observed);m->busy=0;
    if(r!=AUDIO_OK)return r;
    const audio_iob_update_readback *b=&m->observed;uint8_t bytes[56];size_t n=0;
    r=audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&m->prepared.establish,bytes,sizeof(bytes),&n);
    if(r!=AUDIO_OK || b->generation!=m->generation || b->iso_epoch!=m->iso_epoch ||
       b->old_revision!=m->revision || b->new_revision!=m->revision+1u ||
       b->effective_tick!=m->prepared.effective_tick || b->last_old_group!=m->prepared.last_old_group ||
       b->crypto_epoch!=m->crypto_epoch || b->tx_identity_after<b->tx_identity_before ||
       b->rx_identity_after<b->rx_identity_before ||
       (m->identity_floor_valid && (b->tx_identity_before<m->tx_identity_floor || b->rx_identity_before<m->rx_identity_floor)) ||
       memcmp(b->establish,bytes,sizeof(bytes)))return AUDIO_E_DATA;
    m->tx_identity_floor=b->tx_identity_after;m->rx_identity_floor=b->rx_identity_after;
    m->identity_floor_valid=1;m->applied=1;return AUDIO_OK;
}
audio_result audio_iob_update_poll(audio_iob_update_owner *m,uint64_t now,int ready)
{
    if(!context(m))return AUDIO_E_CONTEXT;
    if(!m->active)return AUDIO_OK;
    audio_result r=clock_valid(m,now);if(r!=AUDIO_OK)failure(m,r);
    if(!m->negative && now>=m->deadline_us)failure(m,AUDIO_E_TIMEOUT);
    if(m->negative)return abort_poll(m);
    if(!ready)return AUDIO_E_BUSY;
    /* Labels cannot start another transaction while their update is active;
     * the platform's shared owner must enforce that serialization as well. */
    if(m->labels->generation!=m->generation || m->labels->epoch!=m->iso_epoch || m->labels->poisoned) {
        failure(m,AUDIO_E_STALE);return AUDIO_E_BUSY;
    }
    if(m->labels->busy || m->labels->active || m->labels->finished)return AUDIO_E_BUSY;
    if(m->role && !m->sent && !m->received) {
        m->indication=(audio_iob_wire){.set_id=m->current.set_id,.group_id=m->current.group_id,.tag=m->tag};
        r=refresh(m);if(r!=AUDIO_OK){failure(m,r);return AUDIO_E_BUSY;}
        m->busy=1;r=m->ops.send(m->ops.user,AUDIO_IOB_UPDATE_REQ,&m->indication,m->sequence,m->deadline_us);m->busy=0;
        if(retry(r))return AUDIO_E_BUSY;
        if(r!=AUDIO_OK){failure(m,r);return AUDIO_E_BUSY;}
        m->sent=1;m->tx_opcode=AUDIO_IOB_UPDATE_REQ;return AUDIO_E_BUSY;
    }
    if(m->role && !m->received)return AUDIO_E_BUSY;
    if(!m->prepared_valid) {
        r=prepare(m);if(retry(r))return AUDIO_E_BUSY;
        if(r!=AUDIO_OK)failure(m,r);
        return AUDIO_E_BUSY;
    }
    if(!m->role && !m->sent) {
        /* Recheck actual parent/resource/time state immediately before send. */
        m->busy=1;r=m->ops.validate(m->ops.user,&m->prepared,m->revision,m->deadline_us);m->busy=0;
        if(r==AUDIO_OK)r=refresh(m);
        if(r==AUDIO_OK) {
            m->busy=1;r=m->ops.send(m->ops.user,AUDIO_IOB_UPDATE_IND,&m->indication,m->sequence,m->deadline_us);m->busy=0;
        }
        if(retry(r))return AUDIO_E_BUSY;
        if(r!=AUDIO_OK){failure(m,r);return AUDIO_E_BUSY;}
        m->sent=1;m->tx_opcode=AUDIO_IOB_UPDATE_IND;return AUDIO_E_BUSY;
    }
    if(m->sent && !m->acked)return AUDIO_E_BUSY;
    if(!m->armed) {
        uint8_t retained=0;
        m->busy=1;r=m->ops.control_quiet(m->ops.user);
        if(r==AUDIO_OK)r=m->ops.validate(m->ops.user,&m->prepared,m->revision,m->deadline_us);
        m->busy=0;
        if(r==AUDIO_OK)r=refresh(m);
        if(r==AUDIO_OK) {
            m->busy=1;r=m->ops.arm(m->ops.user,&m->prepared,m->revision,m->revision+1u,m->deadline_us,&retained);m->busy=0;
            if(retained || r==AUDIO_OK)m->armed=1; /* fail closed on malformed ownership */
            if(retained>1 || (r==AUDIO_OK && !retained))r=AUDIO_E_DATA;
            if(retry(r) && m->armed)r=AUDIO_E_STATE;
        }
        if(retry(r))return AUDIO_E_BUSY;
        if(r!=AUDIO_OK){failure(m,r);return AUDIO_E_BUSY;}
        m->armed=1;return AUDIO_E_BUSY;
    }
    if(!m->applied) {
        r=readback(m);if(r==AUDIO_OK)r=refresh(m);
        if(retry(r))return AUDIO_E_BUSY;
        if(r!=AUDIO_OK)failure(m,r);
        return AUDIO_E_BUSY;
    }
    m->busy=1;r=m->ops.retired(m->ops.user,m->revision+1u);m->busy=0;
    if(r==AUDIO_OK)r=refresh(m);
    if(r!=AUDIO_OK){if(!retry(r))failure(m,r);return AUDIO_E_BUSY;}
    m->current=m->prepared.establish;m->origin_group=m->prepared.last_old_group+1u;
    ++m->revision;m->active=0;m->finished=1;return AUDIO_OK;
}
audio_result audio_iob_update_take(audio_iob_update_owner *m,uint32_t gen,uint32_t epoch,audio_iob_update_result *out)
{
    if(!context(m))return AUDIO_E_CONTEXT;
    if(gen!=m->generation || epoch!=m->iso_epoch)return AUDIO_E_STALE;
    if(!out)return AUDIO_E_ARGUMENT;
    if(!m->finished)return AUDIO_E_BUSY;
    *out=(audio_iob_update_result){.generation=gen,.iso_epoch=epoch,.sequence=m->sequence,
        .old_revision=m->procedure_revision,.new_revision=m->procedure_revision+1u,.committed_revision=m->revision,
        .result=m->result,.tag=m->tag,.applied=m->applied,
        .needs_parent_close=m->needs_parent_close};
    m->finished=0;return AUDIO_OK;
}
