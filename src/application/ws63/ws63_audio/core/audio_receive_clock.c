#include "audio_receive_clock.h"

audio_result audio_receive_clock_check(const audio_receive_clock *c,const audio_rx_info *info,uint64_t now)
{
    if(!c || !info)return AUDIO_E_ARGUMENT;
    const audio_rx_delivery *d=&info->delivery;const audio_delivery_projection *p=&d->projection;
    if(info->status!=AUDIO_RX_VALID || d->version!=AUDIO_RX_RECEIVE_BUDGET_VERSION ||
       d->reason!=AUDIO_DELIVERY_VALID || d->assembly_status!=AUDIO_RX_VALID || d->completion_valid!=1 ||
       !d->receive_buffer_us || d->receive_buffer_us>100000u ||
       d->complete_before_us>d->complete_after_us || d->complete_after_us>d->observed_us ||
       d->observed_us>now || d->target_us>d->observed_us || d->observed_us>=d->deadline_us ||
       p->kind!=AUDIO_DELIVERY_CONDITIONAL_PROJECTION || p->earliest_us>p->latest_us ||
       p->latest_us!=d->target_us || p->protocol_tick>UINT32_C(0x3fffffff) ||
       p->protocol_fine_us>=125u || !p->mapping_sequence || !p->schedule_epoch)return AUDIO_E_DATA;
    if(c->valid && (c->buffer_us!=d->receive_buffer_us || c->schedule_epoch!=p->schedule_epoch))
        return AUDIO_E_DATA; /* requires normal stop/new session or radio fence */
    return AUDIO_OK;
}
audio_result audio_receive_clock_begin(audio_receive_clock *c,const audio_rx_info *info,uint32_t period,
    uint64_t now,uint64_t *due)
{
    if(!due || period<1000u || period>100000u)return AUDIO_E_ARGUMENT;
    audio_result r=audio_receive_clock_check(c,info,now);if(r!=AUDIO_OK)return r;
    const audio_rx_delivery *d=&info->delivery;
    if(d->complete_before_us>UINT64_MAX-d->receive_buffer_us)return AUDIO_E_RESOURCE;
    uint64_t target=d->complete_before_us+d->receive_buffer_us;
    if(target<=now || target<d->projection.latest_us)return AUDIO_E_TIMEOUT;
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
