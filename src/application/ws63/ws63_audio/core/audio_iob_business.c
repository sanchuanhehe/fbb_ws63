#include "audio_iob_business.h"
#include <string.h>

static audio_result reject(audio_iob_business_error *e,audio_iob_business_stage stage,
    unsigned direction,audio_result r)
{
    if(e){memset(e,0,sizeof(*e));e->stage=stage;e->direction=(uint8_t)direction;}
    return r;
}
audio_result audio_iob_business_measure(const audio_iob_business_request *r,
    audio_iob_business_workspace *w,audio_iob_business_budget *out,audio_iob_business_error *error)
{
    if(!r || !w || !out || !r->query || !r->query->business || !r->query->candidate ||
       !r->query->snapshot || !r->profile || r->first_direction>1)
        return reject(error,AUDIO_BUSINESS_BUDGET_QUERY,0,AUDIO_E_ARGUMENT);
    const audio_radio_query *q=r->query;const audio_iob_limits *lim=&r->limits;
    /* One unicast context cannot silently mix legacy quota and framed-length
     * interpretations, or linked/nonlinked/type-index modes by direction. */
    if((r->layout[0]!=NULL)!=(r->layout[1]!=NULL) || (r->layout[0] &&
       (r->layout[0]->version!=r->layout[1]->version || r->layout[0]->linked!=r->layout[1]->linked ||
        r->layout[0]->type_index!=r->layout[1]->type_index || r->layout[0]->mic_bytes!=r->layout[1]->mic_bytes)))
        return reject(error,AUDIO_BUSINESS_BUDGET_PROFILE,0,AUDIO_E_UNSUPPORTED);
    /* Recompute selected business demand, never trust a stale cached SDU size. */
    audio_result result=audio_business_prepare(&q->business->normalized,&w->business,NULL);
    if(result!=AUDIO_OK)return reject(error,AUDIO_BUSINESS_BUDGET_QUERY,0,result);
    if(!q->candidate->id || !q->candidate->version || !lim->airtime ||
       !lim->max_sdu || lim->max_sdu>4095 || !lim->max_pdu || lim->max_pdu>2047 ||
       !lim->buffer_bytes || (lim->mic_bytes!=0 && lim->mic_bytes!=4) ||
       lim->buffer_layout>AUDIO_IOB_BUFFER_SINGLE_SDU ||
       !r->max_events || !r->profile->events || r->profile->events>r->max_events)
        return reject(error,AUDIO_BUSINESS_BUDGET_PROFILE,0,AUDIO_E_ARGUMENT);
    unsigned mhz=q->candidate->bandwidth_mhz;
    if((mhz!=1 && mhz!=2 && mhz!=4) ||
       (w->business.normalized.required_bandwidth_mhz &&
        w->business.normalized.required_bandwidth_mhz!=mhz) ||
       (w->business.normalized.security_required && lim->mic_bytes!=4))
        return reject(error,AUDIO_BUSINESS_BUDGET_PROFILE,0,AUDIO_E_UNSUPPORTED);
    w->wire=*r->profile;
    /* Ignore old business values before codec validation, but validate every
     * retained PHY/identity field before any narrowing, shifts or arithmetic. */
    w->wire.first_sdu=w->wire.second_sdu=1;
    w->wire.first_period_us=w->wire.second_period_us=1;
    w->wire.first_max_time=w->wire.second_max_time=1;w->wire.event_interval=1;
    uint8_t encoded[AUDIO_IOB_WIRE_MAX];size_t length=0;
    if(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&w->wire,encoded,sizeof(encoded),&length)!=AUDIO_OK ||
       w->wire.slot!=4 || !w->wire.group_interval || w->wire.first_adaptation || w->wire.second_adaptation)
        return reject(error,AUDIO_BUSINESS_BUDGET_PROFILE,0,AUDIO_E_UNSUPPORTED);
    memset(&w->slots,0,sizeof(w->slots));memset(&w->service,0,sizeof(w->service));
    w->slots.group_ticks=(uint16_t)w->wire.group_interval;w->slots.events=(uint8_t)w->wire.events;
    w->slots.parent_reserved_us=lim->parent_reserved_us;w->slots.guard_us=lim->guard_us;
    w->service.wire=&w->wire;
    for(unsigned d=0;d<2;d++) {
        unsigned logical=d?1u-r->first_direction:r->first_direction;
        const audio_business_direction *b=&w->business.normalized.direction[logical];
        unsigned index=q->period_index[logical];
        if(!b->enabled || index>=w->business.direction[logical].period_count)
            return reject(error,AUDIO_BUSINESS_BUDGET_QUERY,logical,AUDIO_E_UNSUPPORTED);
        const audio_business_period *p=&w->business.direction[logical].period[index];
        if(d){w->wire.second_sdu=p->sdu_bytes;w->wire.second_period_us=p->period_us;}
        else {w->wire.first_sdu=p->sdu_bytes;w->wire.first_period_us=p->period_us;}
        uint32_t pdu=d?w->wire.second_pdu:w->wire.first_pdu;
        audio_iob_periodic_extent extent;
        if(r->layout[d]) {
            if(p->sdu_bytes>4095u)return reject(error,AUDIO_BUSINESS_BUDGET_STORAGE,d,AUDIO_E_UNSUPPORTED);
            if(lim->buffer_layout!=AUDIO_IOB_BUFFER_COMPLETE_PDU)
                return reject(error,AUDIO_BUSINESS_BUDGET_STORAGE,d,AUDIO_E_UNSUPPORTED);
            if(r->layout[d]->mic_bytes!=lim->mic_bytes)
                return reject(error,AUDIO_BUSINESS_BUDGET_STORAGE,d,AUDIO_E_SECURITY);
            result=audio_iob_periodic_extent_get((uint16_t)p->sdu_bytes,(uint16_t)pdu,r->layout[d],&extent);
            if(result!=AUDIO_OK)return reject(error,AUDIO_BUSINESS_BUDGET_STORAGE,d,result);
            w->data_geometry[d]=extent.data;w->service.geometry[d]=&w->data_geometry[d];
        }
        audio_iob_periodic_budget periodic;
        result=r->layout[d]?audio_iob_periodic_measure_geometry(&w->wire,d?0u:1u,&extent.data,&periodic):
            audio_iob_periodic_measure(&w->wire,d?0u:1u,&periodic);
        if(result!=AUDIO_OK)return reject(error,AUDIO_BUSINESS_BUDGET_CAPACITY,d,result);
        uint32_t frame=d?w->wire.second_frame:w->wire.first_frame,bw=d?w->wire.second_bw:w->wire.first_bw;
        uint32_t pilot=d?w->wire.second_pilot:w->wire.first_pilot,crc=d?w->wire.second_crc_type:w->wire.first_crc_type;
        uint32_t feedback=d?w->wire.second_feedback:w->wire.first_feedback;
        uint32_t cap=d?w->wire.second_new_packets:w->wire.first_new_packets;
        uint16_t buffer=0;
        result=audio_iob_buffer_measure(p->sdu_bytes,pdu,lim->mic_bytes,lim->buffer_layout,&buffer);
        if(result!=AUDIO_OK)return reject(error,AUDIO_BUSINESS_BUDGET_STORAGE,d,result);
        if(p->sdu_bytes>lim->max_sdu || pdu>lim->max_pdu || buffer>lim->buffer_bytes ||
           !(lim->frame_mask&(1u<<frame)) ||
           !(lim->bandwidth_mask&(1u<<bw)) || (1u<<bw)!=mhz ||
           !(lim->pilot_mask&(1u<<pilot)) || !(lim->crc_mask&(1u<<crc)) ||
           (d?(feedback!=6 && feedback!=7):(feedback!=0 && feedback!=26)) ||
           periodic.required_new_pdus>cap || periodic.required_new_pdus>r->max_events)
            return reject(error,AUDIO_BUSINESS_BUDGET_CAPACITY,d,AUDIO_E_UNSUPPORTED);
        if(periodic.required_new_pdus>r->available_new_pdus[d] ||
           periodic.sdus_per_group>r->available_sdu_slots[d])
            return reject(error,AUDIO_BUSINESS_BUDGET_RESOURCES,d,AUDIO_E_RESOURCE);
        audio_iob_direction phy={.sdu_max=(uint16_t)p->sdu_bytes,
            .pdu_max=r->layout[d]?extent.pdu_bytes:(uint16_t)pdu,
            .storage_bytes=r->layout[d]?extent.phy_data_bytes:(uint16_t)(pdu+lim->mic_bytes),.buffer_bytes=buffer,
            .frame=(uint8_t)frame,.bandwidth=(uint8_t)bw,.pilot=(uint8_t)pilot,
            .crc_type=(uint8_t)crc,.feedback=(uint8_t)feedback};
        result=lim->airtime(lim->user,&phy,&w->service.frame_us[d]);
        if(result!=AUDIO_OK)return reject(error,AUDIO_BUSINESS_BUDGET_AIRTIME,d,result);
        w->slots.direction[d]=(audio_iob_slot_direction){.frame_us=w->service.frame_us[d],
            .gap_us=d?w->wire.inter_us:w->wire.intra_us,.extra_ticks=r->extra_ticks[d],
            .required_new=periodic.required_new_pdus,.new_cap=(uint8_t)cap};
        if(periodic.required_new_pdus>w->slots.events)w->slots.events=periodic.required_new_pdus;
        if(d)w->wire.second_new_packets=periodic.required_new_pdus;
        else w->wire.first_new_packets=periodic.required_new_pdus;
        const audio_iob_business_source *s=&r->source[logical];
        audio_iob_service_policy *policy=&w->service.direction[d];
        *policy=(audio_iob_service_policy){.first_ready_phase_us=s->ready_phase_us,
            .source_jitter_us=s->jitter_us,.submit_bound_us=s->submit_us,.host_bound_us=s->host_us,
            .clock_error_us=s->clock_error_us,.producer_cutoff_us=s->producer_cutoff_us,
            .deadline_us=b->deadline_us,
            .sink_delay_us=b->playout_origin==AUDIO_PLAYOUT_FROM_DELIVERY?b->playout_target_us:0,
            .receive_buffer_us=b->playout_origin==AUDIO_PLAYOUT_FROM_COMPLETION?b->playout_target_us:0,
            .playout_origin=b->playout_origin,.delivery_response_us=s->delivery_response_us,
            .consume_response_us=s->consume_response_us,.timing_specified=s->timing_specified,
            .complete_before_delivery=s->complete_before_delivery,
            .burst_sdu_limit=b->burst_sdu_limit,.event_count=periodic.required_new_pdus};
        for(unsigned k=0;k<periodic.required_new_pdus;k++)policy->new_event[k]=(uint8_t)k;
    }
    result=audio_iob_slots_measure(&w->slots,&w->geometry);
    if(result!=AUDIO_OK)return reject(error,AUDIO_BUSINESS_BUDGET_SLOTS,0,result);
    w->wire.events=w->slots.events;w->wire.event_interval=w->geometry.event_ticks;
    w->wire.first_max_time=w->geometry.offset_ticks[0];w->wire.second_max_time=w->geometry.offset_ticks[1];
    audio_iob_parent_window parent=r->parent;
    if(parent.group_ticks!=w->wire.group_interval)
        return reject(error,AUDIO_BUSINESS_BUDGET_PARENT,0,AUDIO_E_DATA);
    parent.occupied_us=w->geometry.occupied_us;
    result=audio_iob_parent_measure(&parent,&w->parent);
    if(result!=AUDIO_OK)return reject(error,AUDIO_BUSINESS_BUDGET_PARENT,0,result);
    /* Last fallible operation writes only its transactional output subobject.
     * No large local result copy, partial output publication or static scratch. */
    audio_iob_service_error service_error;
    if(r->timing_limits) {
        audio_iob_service_timing selected;
        result=audio_iob_service_derive(&w->service,r->timing_limits,&selected,&service_error);
        if(result!=AUDIO_OK) {
            reject(error,AUDIO_BUSINESS_BUDGET_SERVICE,service_error.direction,result);
            if(error)error->service=service_error;
            return result;
        }
        w->wire.anchor_delay_us=selected.anchor_us;w->wire.reference_delay_us=selected.reference_us;
    }
    result=audio_iob_service_measure(&w->service,&out->service,&service_error);
    if(result!=AUDIO_OK) {
        reject(error,AUDIO_BUSINESS_BUDGET_SERVICE,service_error.direction,result);
        if(error)error->service=service_error;
        return result;
    }
    out->business_revision=w->business.normalized.revision;
    out->candidate_id=q->candidate->id;out->candidate_version=q->candidate->version;out->snapshot=*q->snapshot;
    out->frame_us[0]=w->service.frame_us[0];out->frame_us[1]=w->service.frame_us[1];
    out->wire=w->wire;out->geometry=w->geometry;out->parent=w->parent;
    if(error)memset(error,0,sizeof(*error));
    return AUDIO_OK;
}
