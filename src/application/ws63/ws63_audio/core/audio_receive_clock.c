#include "audio_receive_clock.h"

audio_result audio_receive_response_slack(uint64_t available,uint32_t response,
    uint32_t error,uint64_t *slack)
{
    if(!slack)return AUDIO_E_ARGUMENT;
    uint64_t reserved=(uint64_t)response+error;
    if(available<=reserved)return AUDIO_E_TIMEOUT;
    *slack=available-reserved;return AUDIO_OK;
}
audio_result audio_receive_clock_window(uint16_t next,uint64_t due,uint16_t seq,
    uint32_t period,uint64_t now,uint32_t response,uint32_t error,audio_receive_window *out)
{
    if(!out || !due || period<1000u || period>100000u)return AUDIO_E_ARGUMENT;
    uint16_t ahead=(uint16_t)(seq-next);
    if(ahead>=32768u)return AUDIO_E_STALE;
    uint64_t offset=(uint64_t)ahead*period;
    if(offset>UINT64_MAX-due)return AUDIO_E_RESOURCE;
    uint64_t target=due+offset,slack=0;
    if(target<=now)return AUDIO_E_TIMEOUT;
    audio_result r=audio_receive_response_slack(target-now,response,error,&slack);
    if(r!=AUDIO_OK)return r;
    *out=(audio_receive_window){.play_us=target,
        .admit_before_us=target-((uint64_t)response+error),.slack_us=slack};
    return AUDIO_OK;
}

audio_result audio_receive_clock_check(const audio_receive_clock *c,const audio_rx_info *info,uint64_t now)
{
    if(!c || !info)return AUDIO_E_ARGUMENT;
    const audio_rx_delivery *d=&info->delivery;const audio_delivery_projection *p=&d->projection;
    int late=d->version==AUDIO_RX_LATE_COMPLETE_VERSION;
    if(info->status!=AUDIO_RX_VALID || (!late && d->version!=AUDIO_RX_RECEIVE_BUDGET_VERSION) ||
       d->reason!=(late?AUDIO_DELIVERY_HOST_LATE:AUDIO_DELIVERY_VALID) ||
       d->assembly_status!=AUDIO_RX_VALID || d->completion_valid!=1 ||
       !d->receive_buffer_us || d->receive_buffer_us>100000u ||
       d->complete_before_us>d->complete_after_us || d->complete_after_us>d->observed_us ||
       d->observed_us>now || d->target_us>d->observed_us || d->deadline_us<=d->target_us ||
       (late?d->observed_us<d->deadline_us:d->observed_us>=d->deadline_us) ||
       p->kind!=AUDIO_DELIVERY_CONDITIONAL_PROJECTION || p->earliest_us>p->latest_us ||
       p->latest_us!=d->target_us || p->protocol_tick>UINT32_C(0x3fffffff) ||
       p->protocol_fine_us>=125u || !p->mapping_sequence || !p->schedule_epoch)return AUDIO_E_DATA;
    if(c->valid && (c->buffer_us!=d->receive_buffer_us || c->schedule_epoch!=p->schedule_epoch))
        return AUDIO_E_DATA; /* requires normal stop/new session or radio fence */
    if(late) {
        if(!c->valid)return AUDIO_E_DATA; /* no late first/rebuffer anchor */
        uint64_t slack=0;
        if(d->playout.play_us<=now || audio_receive_response_slack(d->playout.play_us-now,
           d->playout.response_us,d->playout.clock_error_us,&slack)!=AUDIO_OK)return AUDIO_E_TIMEOUT;
    }
    return AUDIO_OK;
}
audio_result audio_receive_clock_begin(audio_receive_clock *c,const audio_rx_info *info,uint32_t period,
    uint64_t now,uint64_t *due)
{
    if(!due || period<1000u || period>100000u)return AUDIO_E_ARGUMENT;
    if(info && info->delivery.version==AUDIO_RX_LATE_COMPLETE_VERSION)return AUDIO_E_STATE;
    audio_result r=audio_receive_clock_check(c,info,now);if(r!=AUDIO_OK)return r;
    const audio_rx_delivery *d=&info->delivery;
    if(d->complete_before_us>UINT64_MAX-d->receive_buffer_us)return AUDIO_E_RESOURCE;
    uint64_t target=d->complete_before_us+d->receive_buffer_us;
    uint64_t slack=0;
    if(target<now || target<d->projection.latest_us ||
       audio_receive_response_slack(target-now,0,0,&slack)!=AUDIO_OK)return AUDIO_E_TIMEOUT;
    if(target>UINT64_MAX-period)return AUDIO_E_RESOURCE;
    /* Infallible publication after every check, no large transactional copy. */
    c->protocol_to_play_us=target-d->projection.latest_us;c->last_target_us=d->projection.latest_us;
    c->buffer_us=d->receive_buffer_us;c->schedule_epoch=d->projection.schedule_epoch;
    c->mapping_sequence=d->projection.mapping_sequence;c->sequence=info->sequence;
    c->fraction=0;c->valid=1;c->pending=d->projection;*due=target;return AUDIO_OK;
}
audio_result audio_receive_clock_adjust(audio_receive_clock *c,uint16_t seq,const audio_delivery_projection *p,
    uint16_t next_seq,uint32_t period,uint64_t now,uint64_t *due,int32_t *shift)
{
    if(!c || !p || !due || !shift || period<1000u || period>100000u)return AUDIO_E_ARGUMENT;
    *shift=0;
    if(!c->valid || p->kind!=AUDIO_DELIVERY_CONDITIONAL_PROJECTION || p->schedule_epoch!=c->schedule_epoch ||
       !p->mapping_sequence || p->earliest_us>p->latest_us)return AUDIO_E_DATA;
    uint16_t steps=(uint16_t)(seq-c->sequence),ahead=(uint16_t)(seq-next_seq);
    uint32_t references=p->mapping_sequence-c->mapping_sequence;
    if(!steps || steps>=32768u || p->latest_us<=c->last_target_us || references>=UINT32_C(0x80000000))
        return AUDIO_E_STALE;
    if(steps>32u) {
        c->sequence=seq;c->last_target_us=p->latest_us;c->mapping_sequence=p->mapping_sequence;c->fraction=0;
        return AUDIO_E_STALE; /* retain original phase offset; not arrival rebuffer */
    }
    if(ahead>32u || *due<=now || *due>UINT64_MAX-(uint64_t)ahead*period ||
       p->latest_us>UINT64_MAX-c->protocol_to_play_us)return AUDIO_E_STALE;
    uint64_t prediction=*due+(uint64_t)ahead*period;
    uint64_t low=p->earliest_us+c->protocol_to_play_us,high=p->latest_us+c->protocol_to_play_us;
    uint64_t target=prediction<low?low:prediction>high?high:prediction;
    uint64_t magnitude=target>prediction?target-prediction:prediction-target;
    if(magnitude>period/2u)return AUDIO_E_STALE;
    int32_t error=(int32_t)magnitude;if(target<prediction)error=-error;
    int32_t total=error+c->fraction,step=total/64,limit=(int32_t)(period/1000u),fraction=total%64;
    if(step>limit){step=limit;fraction=0;}if(step< -limit){step=-limit;fraction=0;}
    if((step<0 && (uint32_t)(-step)>=*due-now) || (step>0 && *due>UINT64_MAX-(uint32_t)step))return AUDIO_E_STALE;
    *due=step<0?*due-(uint32_t)(-step):*due+(uint32_t)step;
    c->sequence=seq;c->last_target_us=p->latest_us;c->mapping_sequence=p->mapping_sequence;c->fraction=fraction;
    *shift=step;return AUDIO_OK;
}
