#include "audio_iob_labels.h"
#include <string.h>
static int context(audio_iob_labels *m)
{ return m && m->bound && !m->busy; }
static audio_result clock_valid(audio_iob_labels *m,uint64_t now)
{
    if(!now || now<m->last_us)return AUDIO_E_DATA;
    m->last_us=now;return AUDIO_OK;
}
static audio_result canonical(audio_iob_labels *m,uint16_t op,const audio_iob_wire *raw,uint8_t *out)
{
    uint8_t bytes[AUDIO_IOB_PARAMETER_BYTES];size_t n=0;
    audio_result r=audio_iob_wire_encode(op,raw,bytes,sizeof(bytes),&n);if(r!=AUDIO_OK)return AUDIO_E_DATA;
    r=audio_iob_parameters_decode(op,bytes,n,&m->scratch);if(r!=AUDIO_OK)return r;
    if(op==AUDIO_IOB_PARAMETERS_RSP)m->scratch.receiver_order^=1u;
    return audio_iob_parameters_encode(AUDIO_IOB_PARAMETERS_REQ,&m->scratch,out,AUDIO_IOB_PARAMETER_BYTES,&n);
}
static audio_result begin(audio_iob_labels *m,uint64_t now,uint64_t deadline)
{
    if(m->active || m->finished)return AUDIO_E_BUSY;
    if(m->poisoned)return AUDIO_E_STATE;
    if(!m->epoch || !now || deadline<=now || deadline-now>2000000u || m->sequence==UINT32_MAX)return AUDIO_E_ARGUMENT;
    audio_result r=clock_valid(m,now);if(r!=AUDIO_OK)return r;
    ++m->sequence;m->deadline_us=deadline;m->active=1;
    m->sent=m->acked=m->received=m->negative=m->aborting=0;m->tx_opcode=0;m->result=AUDIO_OK;
    return AUDIO_OK;
}
audio_result audio_iob_labels_bind(audio_iob_labels *m,uint32_t gen,uint8_t role,const audio_iob_label_ops *ops)
{
    if(!m || !gen || role>1 || !ops || !ops->validate || !ops->send || !ops->quiet)return AUDIO_E_ARGUMENT;
    if(m->bound)return AUDIO_E_BUSY;
    memset(m,0,sizeof(*m));m->generation=gen;m->role=role;m->ops=*ops;m->bound=1;return AUDIO_OK;
}
audio_result audio_iob_labels_scope(audio_iob_labels *m,uint32_t epoch)
{
    if(!context(m))return AUDIO_E_CONTEXT;
    if(!epoch || epoch<m->epoch)return AUDIO_E_STALE;
    if(m->active || m->finished)return AUDIO_E_BUSY;
    m->epoch=epoch;return AUDIO_OK;
}
audio_result audio_iob_labels_request(audio_iob_labels *m,uint32_t gen,const audio_iob_wire *p,uint64_t now,uint64_t deadline)
{
    if(!context(m))return AUDIO_E_CONTEXT;
    if(gen!=m->generation)return AUDIO_E_STALE;
    if(m->role || !p || p->tag>=AUDIO_IOB_LABEL_COUNT)return AUDIO_E_ARGUMENT;
    if(m->used_tags&(1u<<p->tag))return AUDIO_E_STALE;
    uint8_t bytes[AUDIO_IOB_PARAMETER_BYTES];size_t n=0;
    audio_result r=audio_iob_parameters_encode(AUDIO_IOB_PARAMETERS_REQ,p,bytes,sizeof(bytes),&n);if(r!=AUDIO_OK)return r;
    r=begin(m,now,deadline);if(r!=AUDIO_OK)return r;
    memcpy(m->request,bytes,sizeof(bytes));m->tag=(uint8_t)p->tag;
    m->used_tags|=(uint16_t)(1u<<m->tag);++m->stats.requests;return AUDIO_OK;
}
static void quarantine(audio_iob_labels *m,audio_result result)
{
    if(!m->negative)m->result=result;
    m->negative=1;
    if(m->sent){m->poisoned=1;m->needs_parent_close=1;}
}
audio_result audio_iob_labels_event(audio_iob_labels *m,uint32_t gen,audio_iob_label_event event,
    uint16_t op,const audio_iob_wire *raw,uint64_t now,uint64_t deadline)
{
    if(!context(m))return AUDIO_E_CONTEXT;
    if(gen!=m->generation)return AUDIO_E_STALE;
    if(event==AUDIO_LABEL_TX_ACK) {
        if(!m->active || !m->sent || m->acked || op!=m->tx_opcode)return AUDIO_E_STALE;
        m->acked=1;++m->stats.acks;return AUDIO_OK;
    }
    audio_result r=clock_valid(m,now);if(r!=AUDIO_OK)return r;
    if(event==AUDIO_LABEL_REJECT) {
        if(m->role || !m->active || !m->sent || op!=AUDIO_IOB_PARAMETERS_REQ)return AUDIO_E_STALE;
        m->received=1;m->negative=1;m->result=AUDIO_E_UNSUPPORTED;++m->stats.rejections;return AUDIO_OK;
    }
    if(event!=AUDIO_LABEL_RX)return AUDIO_E_ARGUMENT;
    if(!raw)return AUDIO_E_ARGUMENT;
    uint8_t bytes[AUDIO_IOB_PARAMETER_BYTES];
    if(m->role && op==AUDIO_IOB_PARAMETERS_REQ) {
        r=canonical(m,op,raw,bytes);if(r!=AUDIO_OK)return r;
        if(m->active) {
            if(!memcmp(bytes,m->request,sizeof(bytes))){++m->stats.duplicates;return AUDIO_OK;}
            return AUDIO_E_BUSY;
        }
        r=begin(m,now,deadline);if(r!=AUDIO_OK)return r;
        m->tag=(uint8_t)m->scratch.tag;
        memcpy(m->request,bytes,sizeof(bytes));++m->stats.requests;
        /* Exact repeats are idempotent; replacing accepted tag contents is not. */
        if((m->used_tags&(1u<<m->tag)) &&
           (!m->labels[m->tag].valid || memcmp(bytes,m->labels[m->tag].bytes,sizeof(bytes))))
            quarantine(m,AUDIO_E_UNSUPPORTED);
        m->used_tags|=(uint16_t)(1u<<m->tag);return AUDIO_OK;
    }
    if(!m->role && op==AUDIO_IOB_PARAMETERS_RSP) {
        if(!m->active || !m->sent)return AUDIO_E_STALE;
        if(raw->tag!=m->tag){++m->stats.stale;return AUDIO_E_STALE;}
        r=canonical(m,op,raw,bytes);
        if(r!=AUDIO_OK || memcmp(bytes,m->request,sizeof(bytes))) {
            quarantine(m,r!=AUDIO_OK?r:AUDIO_E_UNSUPPORTED);return AUDIO_OK;
        }
        if(m->received){++m->stats.duplicates;return AUDIO_OK;}
        memcpy(m->response,bytes,sizeof(bytes));m->received=1;++m->stats.responses;return AUDIO_OK;
    }
    return AUDIO_E_UNSUPPORTED;
}
audio_result audio_iob_labels_cancel(audio_iob_labels *m,audio_result reason)
{
    if(!context(m))return AUDIO_E_CONTEXT;
    if(reason==AUDIO_OK || reason==AUDIO_E_BUSY)return AUDIO_E_ARGUMENT;
    if(!m->active)return AUDIO_OK;
    if(!m->negative)++m->stats.cancelled;
    m->aborting=1;
    quarantine(m,reason);return AUDIO_OK;
}
audio_result audio_iob_labels_poll(audio_iob_labels *m,uint64_t now,int ready)
{
    if(!context(m))return AUDIO_E_CONTEXT;
    if(!m->active)return AUDIO_OK;
    audio_result r=clock_valid(m,now);if(r!=AUDIO_OK){m->aborting=1;quarantine(m,r);}
    if(!m->negative && now>=m->deadline_us){++m->stats.timeouts;m->aborting=1;quarantine(m,AUDIO_E_TIMEOUT);}
    if(m->negative && (!m->role || m->sent || m->aborting)) {
        m->busy=1;r=m->sent?m->ops.quiet(m->ops.user):AUDIO_OK;m->busy=0;
        if(r!=AUDIO_OK)return r==AUDIO_E_CONTEXT?r:AUDIO_E_BUSY;
        m->active=0;m->finished=1;++m->stats.completed;return AUDIO_OK;
    }
    if(!ready)return AUDIO_E_BUSY;
    if(!m->sent) {
        m->busy=1;
        r=audio_iob_parameters_decode(AUDIO_IOB_PARAMETERS_REQ,m->request,sizeof(m->request),&m->scratch);
        if(r==AUDIO_OK && !m->negative)r=m->ops.validate(m->ops.user,&m->scratch);
        m->busy=0;
        if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE || r==AUDIO_E_NO_CREDIT)return AUDIO_E_BUSY;
        if(r!=AUDIO_OK)quarantine(m,r);
        if(!m->role && m->negative)return AUDIO_E_BUSY;
        uint16_t op=m->role?AUDIO_IOB_PARAMETERS_RSP:AUDIO_IOB_PARAMETERS_REQ;
        if(m->role && m->negative)op=3;
        else {
            uint8_t bytes[AUDIO_IOB_PARAMETER_BYTES];size_t n=0;
            if(m->role)m->scratch.receiver_order^=1u;
            r=audio_iob_parameters_encode(op,&m->scratch,bytes,sizeof(bytes),&n);
            if(r==AUDIO_OK)r=audio_iob_wire_decode(op,bytes,n,&m->scratch);
            if(r!=AUDIO_OK){quarantine(m,r);return AUDIO_E_BUSY;}
        }
        m->busy=1;r=m->ops.send(m->ops.user,op,&m->scratch);m->busy=0;
        if(r==AUDIO_E_BUSY || r==AUDIO_E_NO_CREDIT)return AUDIO_E_BUSY;
        if(r!=AUDIO_OK){m->aborting=1;quarantine(m,r);return AUDIO_E_BUSY;}
        m->sent=1;m->tx_opcode=op;
        if(op==AUDIO_IOB_PARAMETERS_RSP)++m->stats.responses;
        else if(op==3)++m->stats.rejections;
        return AUDIO_E_BUSY;
    }
    if(!m->acked || (!m->role && !m->received))return AUDIO_E_BUSY;
    m->busy=1;r=m->ops.quiet(m->ops.user);m->busy=0;if(r!=AUDIO_OK)return AUDIO_E_BUSY;
    m->busy=1;
    r=audio_iob_parameters_decode(AUDIO_IOB_PARAMETERS_REQ,m->request,sizeof(m->request),&m->scratch);
    if(r==AUDIO_OK)r=m->ops.validate(m->ops.user,&m->scratch);
    m->busy=0;
    if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE || r==AUDIO_E_NO_CREDIT)return AUDIO_E_BUSY;
    if(r!=AUDIO_OK){quarantine(m,r);return AUDIO_E_BUSY;}
    memcpy(m->labels[m->tag].bytes,m->request,sizeof(m->request));
    m->labels[m->tag].epoch=m->epoch;m->labels[m->tag].valid=1;
    m->active=0;m->finished=1;++m->stats.completed;return AUDIO_OK;
}
audio_result audio_iob_labels_take(audio_iob_labels *m,uint32_t gen,uint32_t *sequence,audio_result *result)
{
    if(!context(m))return AUDIO_E_CONTEXT;
    if(gen!=m->generation)return AUDIO_E_STALE;
    if(!sequence || !result)return AUDIO_E_ARGUMENT;
    if(!m->finished)return AUDIO_E_BUSY;
    *sequence=m->sequence;*result=m->result;m->finished=0;return AUDIO_OK;
}
