#include "audio_iob_update.h"
#include "audio_radio_time.h"

audio_result audio_iob_update_phase_match(const uint8_t accepted[56],const audio_iob_wire *candidate)
{
    if(!accepted || !candidate)return AUDIO_E_ARGUMENT;
    uint8_t encoded[56];size_t length=0;
    if(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,candidate,encoded,sizeof(encoded),&length)!=AUDIO_OK || length!=56)
        return AUDIO_E_DATA;
    for(unsigned i=0;i<56;i++)if((i<2 || i>=6) && encoded[i]!=accepted[i])return AUDIO_E_UNSUPPORTED;
    return AUDIO_OK;
}

audio_result audio_iob_update_prepare_at(const audio_iob_wire *old,uint64_t origin,uint64_t ordinal,
    uint16_t op,const audio_iob_wire *parameters,const audio_iob_wire *update,audio_iob_update_preparation *out)
{
    if(!old || !parameters || !update || !out)return AUDIO_E_ARGUMENT;
    if(ordinal<origin || ordinal==UINT64_MAX)return AUDIO_E_ARGUMENT;
    if(op!=AUDIO_IOB_PARAMETERS_REQ && op!=AUDIO_IOB_PARAMETERS_RSP)return AUDIO_E_UNSUPPORTED;
    uint8_t bytes[AUDIO_IOB_WIRE_MAX];size_t written=0;
    if(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,old,bytes,sizeof(bytes),&written)!=AUDIO_OK ||
       audio_iob_wire_encode(AUDIO_IOB_UPDATE_IND,update,bytes,sizeof(bytes),&written)!=AUDIO_OK ||
       audio_iob_parameters_encode(op,parameters,bytes,sizeof(bytes),&written)!=AUDIO_OK)
        return AUDIO_E_DATA;
    if(old->slot!=4)return AUDIO_E_UNSUPPORTED;
    if(parameters->set_id!=old->set_id || parameters->group_id!=old->group_id ||
       update->set_id!=old->set_id || update->group_id!=old->group_id || update->tag!=parameters->tag)
        return AUDIO_E_DATA;
    if(parameters->first_id!=old->first_id || parameters->second_id!=old->second_id ||
       (parameters->receiver_order^(op==AUDIO_IOB_PARAMETERS_RSP))!=old->receiver_order)return AUDIO_E_UNSUPPORTED;
    if(!old->group_interval || !old->events)return AUDIO_E_DATA;
    uint32_t exchange=old->first_max_time+old->second_max_time;
    if(old->events>1 && old->event_interval<exchange)return AUDIO_E_DATA;
    uint32_t occupied=(old->events-1u)*old->event_interval+exchange;
    if(occupied>old->group_interval || update->update_offset<occupied)return AUDIO_E_DATA;
    uint64_t relative=ordinal-origin;
    if(relative>(UINT64_MAX-old->instant)/old->group_interval)return AUDIO_E_ARGUMENT;
    uint32_t last=(uint32_t)((old->instant+relative*old->group_interval)&AUDIO_RADIO_MASK);
    if(update->instant!=last)return AUDIO_E_STALE;
    uint32_t effective=(last+update->update_offset)&AUDIO_RADIO_MASK;
    audio_iob_wire candidate=*parameters;
    candidate.receiver_order^=op==AUDIO_IOB_PARAMETERS_RSP;
    candidate.instant=effective;candidate.slot=old->slot;
    /* ESTABLISH's actual counts have narrower maxima than a valid response. */
    if(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&candidate,bytes,sizeof(bytes),&written)!=AUDIO_OK)
        return AUDIO_E_UNSUPPORTED;
    audio_result r=audio_iob_wire_decode(AUDIO_IOB_ESTABLISH,bytes,written,&candidate);
    if(r!=AUDIO_OK)return r;
    out->establish=candidate;out->last_old_group=ordinal;
    out->last_old_tick=last;out->effective_tick=effective;
    out->old_occupied_ticks=occupied;out->idle_ticks=update->update_offset-occupied;
    return AUDIO_OK;
}
audio_result audio_iob_update_prepare(const audio_iob_wire *old,uint64_t ordinal,
    uint16_t op,const audio_iob_wire *parameters,const audio_iob_wire *update,audio_iob_update_preparation *out)
{ return audio_iob_update_prepare_at(old,0,ordinal,op,parameters,update,out); }
