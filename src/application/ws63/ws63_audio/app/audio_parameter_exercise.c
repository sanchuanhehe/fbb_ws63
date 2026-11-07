#ifdef WS63_AUDIO_IOB_PARAMETERS
#include "audio_parameter_exercise.h"
#include "soc_osal.h"
static int context(const ws63_service_channel *s)
{ return s && s->bound && !s->busy && !osal_in_interrupt() && s->task==osal_get_current_tid(); }
static audio_result finish(audio_parameter_exercise *x,audio_parameter_exercise_record *r,audio_result result,uint64_t now)
{
    r->result=result;r->finished=1;r->finished_us=now;x->armed=x->pending=0;
    if(result!=AUDIO_OK && result!=AUDIO_E_CANCELLED)x->fault=result;
    return x->fault;
}
audio_result audio_parameter_exercise_poll(audio_parameter_exercise *x,ws63_service_channel *s,uint64_t now)
{
    if(!x || !context(s))return AUDIO_E_CONTEXT;
    if(s->role)return AUDIO_OK; /* T uses only the real passive service owner. */
    if(!now || now<x->last_us)return AUDIO_E_DATA;
    x->last_us=now;
    if(x->pending) {
        audio_parameter_exercise_record *r=&x->records[x->used-1u];ws63_parameter_result receipt;
        audio_result got=ws63_service_channel_parameters_take(s,r->parent,r->sequence,&receipt);
        if(got==AUDIO_E_BUSY)return AUDIO_OK;
        if(got!=AUDIO_OK)return got;
        if(receipt.epoch!=r->epoch || receipt.tag!=r->tag || receipt.accepted!=(receipt.result==AUDIO_OK))return AUDIO_E_DATA;
        r->accepted=receipt.accepted;return finish(x,r,receipt.result,now);
    }
    if(x->fault || x->reported)return x->fault;
    int streaming=s->ready && !s->fault && !s->closing && !s->working && !s->owner->queued && !s->owner->inflight &&
        s->transmitting && s->receiving && s->stream_generation &&
        s->tx_started_generation==s->stream_generation && s->rx_started_generation==s->stream_generation;
    if(!x->armed) {
        if(!streaming || x->used==2 || s->stream_generation==x->stream || s->tx_startup_count<4 || s->rx.stats.delivered<4)return AUDIO_OK;
        if(s->stream_generation<x->stream)return AUDIO_E_STALE;
        if(now>UINT64_MAX-AUDIO_PARAMETER_EXERCISE_DELAY_US-1000000u)return AUDIO_E_DATA;
        x->stream=s->stream_generation;x->armed=1;
        x->records[x->used++]=(audio_parameter_exercise_record){.parent=s->generation,.epoch=s->native.epoch,
            .stream=x->stream,.eligible_us=now+AUDIO_PARAMETER_EXERCISE_DELAY_US,
#ifdef WS63_AUDIO_IOB_PARAMETER_PHASE_MS
            .armed_us=now,
#endif
            .result=AUDIO_E_BUSY};
    }
    audio_parameter_exercise_record *r=&x->records[x->used-1u];
    if(!streaming || r->parent!=s->generation || r->epoch!=s->native.epoch || r->stream!=s->stream_generation)
        return finish(x,r,AUDIO_E_CANCELLED,now);
    if(now>=r->eligible_us+1000000u)return finish(x,r,AUDIO_E_TIMEOUT,now);
    if(now<r->eligible_us)return AUDIO_OK;
    unsigned tag=0;while(tag<16 && (s->parameters.used_tags&(1u<<tag)))++tag;
    if(tag==16)return finish(x,r,AUDIO_E_RESOURCE,now);
    /* Reuse the existing Host-owned preview workspace; request synchronously
     * copies into the actual control owner before later validation reuses it. */
    s->parameter_trial=s->native.wire;s->parameter_trial.tag=tag;
    audio_result got=ws63_service_channel_parameters_request(s,r->parent,r->epoch,&s->parameter_trial,&r->sequence);
    if(got==AUDIO_E_BUSY)return AUDIO_OK;
    if(got!=AUDIO_OK)return finish(x,r,got,now);
    r->tag=tag;r->requested_us=s->parameters.last_us;r->deadline_us=s->parameters.deadline_us;
    r->startup_returns=s->tx_startup_count;r->periodic_delivered=s->rx.stats.delivered;
    x->pending=1;x->armed=0;return AUDIO_OK;
}
audio_result audio_parameter_exercise_report(audio_parameter_exercise *x,const ws63_service_channel *s)
{
    if(!x || !context(s))return AUDIO_E_CONTEXT;
    if(x->reported)return AUDIO_OK;
    if(s->parameters.active || s->native.owned || s->tx_open || s->rx.initialized || s->owner->associated ||
       s->working || s->owner->queued || s->owner->inflight || x->pending || x->armed)return AUDIO_E_BUSY;
    x->reported=1;
#ifdef WS63_AUDIO_IOB_PARAMETER_PHASE_MS
    /* Configuration evidence only, at the existing quiescent task exit.
     * Actual accepted request/eligibility/finish times remain per-record below. */
    osal_printk("[AUDIOCTRL] IOB_PARAMETER_PHASE version=1 generation=%u role=%u delay_us=%u records=%u irq=0\r\n",
        s->generation,s->role,(unsigned)AUDIO_PARAMETER_EXERCISE_DELAY_US,x->used);
#endif
    osal_printk("[AUDIOCTRL] IOB_PARAMETER_EXERCISE version=1 generation=%u role=%u records=%u fault=%d iso_update=0 irq=0\r\n",
        s->generation,s->role,x->used,x->fault);
    for(unsigned i=0;i<x->used;i++) {
        const audio_parameter_exercise_record *r=&x->records[i];
        osal_printk("[AUDIOCTRL] IOB_PARAMETER_RUNTIME version=1 generation=%u epoch=%u stream=%u sequence=%u tag=%u startup_returns=%u periodic_delivered=%llu eligible_us=%llu requested_us=%llu deadline_us=%llu finished_us=%llu result=%d accepted=%u finished=%u iso_update=0 irq=0\r\n",
            r->parent,r->epoch,r->stream,r->sequence,r->tag,r->startup_returns,(unsigned long long)r->periodic_delivered,
            (unsigned long long)r->eligible_us,(unsigned long long)r->requested_us,(unsigned long long)r->deadline_us,
            (unsigned long long)r->finished_us,r->result,r->accepted,r->finished);
#ifdef WS63_AUDIO_IOB_PARAMETER_PHASE_MS
        osal_printk("[AUDIOCTRL] IOB_PARAMETER_PHASE_ROW version=1 generation=%u epoch=%u stream=%u sequence=%u armed_us=%llu irq=0\r\n",
            r->parent,r->epoch,r->stream,r->sequence,(unsigned long long)r->armed_us);
#endif
    }
    return AUDIO_OK;
}
#endif
