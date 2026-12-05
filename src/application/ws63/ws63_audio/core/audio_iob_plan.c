#include "audio_iob_plan.h"
#include "audio_iob_syncword.h"
#include "audio_iob_budget.h"
#include <string.h>

audio_result audio_iob_buffer_measure(uint32_t sdu,uint32_t pdu,uint8_t mic,
    uint8_t layout,uint16_t *out)
{
    if(!out || !sdu || sdu>4095 || !pdu || pdu>2047 ||
       (mic!=0 && mic!=4) || layout>AUDIO_IOB_BUFFER_SINGLE_SDU)return AUDIO_E_ARGUMENT;
    if(pdu+mic>2047)return AUDIO_E_UNSUPPORTED;
    if(layout==AUDIO_IOB_BUFFER_SINGLE_SDU && sdu>pdu)return AUDIO_E_UNSUPPORTED;
    *out=(uint16_t)((layout==AUDIO_IOB_BUFFER_SINGLE_SDU?sdu:pdu)+mic);
    return AUDIO_OK;
}

static inline __attribute__((always_inline)) audio_result periodic_measure(const audio_iob_wire *w,unsigned first,
    uint32_t data_pdu,audio_iob_periodic_budget *out)
{
    if(!w || first>1)return AUDIO_E_ARGUMENT;
    uint32_t sdu=first?w->first_sdu:w->second_sdu;
    uint32_t pdu=first?w->first_pdu:w->second_pdu;
    uint32_t period=first?w->first_period_us:w->second_period_us;
    uint32_t flush=first?w->first_flush:w->second_flush;
    if(!w->group_interval || w->group_interval>65535 || !sdu || sdu>4095 ||
       !pdu || pdu>2047 || !data_pdu || data_pdu>2047 || !period || period>0xfffff || !flush || flush>255 ||
       w->anchor_delay_us>0xffffff || w->reference_delay_us>0xffffff)return AUDIO_E_DATA;
    if(first?w->first_adaptation:w->second_adaptation)return AUDIO_E_UNSUPPORTED;
    uint32_t group=w->group_interval*125u;
    /* A caller with a complete one-fragment view needs eligibility, not
     * timing spans. The cardinality predicates reduce to these comparisons. */
    if(!out)
        return group==period && sdu<=data_pdu && flush==1 &&
            (first?w->first_new_packets:w->second_new_packets)==1?AUDIO_OK:AUDIO_E_UNSUPPORTED;
    uint32_t count=1;
    if(group!=period) {
        count=group/period;
        /* The floor quotient times period cannot exceed group. */
        if(count*period!=group)return AUDIO_E_UNSUPPORTED;
    }
    uint32_t fragments=sdu<=data_pdu?1u:(sdu+data_pdu-1u)/data_pdu;
    if(!count || count>15 || fragments>15 || count*fragments>15)return AUDIO_E_UNSUPPORTED;
    audio_iob_periodic_budget p={0};
    p.sdus_per_group=(uint8_t)count;p.pdus_per_sdu=(uint8_t)fragments;
    p.required_new_pdus=(uint8_t)(count*fragments);
    p.collection_span_us=(count-1u)*period;
    /* Encoded maxima bound all three sums/products below UINT32_MAX:
     * group<=65535*125, flush<=255, delays<=0xffffff. */
    p.source_span_us=p.collection_span_us+w->reference_delay_us;
    p.delivery_offset_us=w->anchor_delay_us+(flush-1u)*group;
    p.discard_span_us=flush*group;
    *out=p;return AUDIO_OK;
}

audio_result audio_iob_periodic_measure(const audio_iob_wire *w,unsigned first,
    audio_iob_periodic_budget *out)
{
    if(!w || !out || first>1)return AUDIO_E_ARGUMENT;
    return periodic_measure(w,first,first?w->first_pdu:w->second_pdu,out);
}

audio_result audio_iob_periodic_admit_single_wire(const audio_iob_wire *w,unsigned first)
{
    if(!w || first>1)return AUDIO_E_ARGUMENT;
    return periodic_measure(w,first,first?w->first_pdu:w->second_pdu,NULL);
}

audio_result audio_iob_periodic_admit_single_view(const audio_iob_wire *w,unsigned first,
    const audio_iob_periodic_view *view)
{
    if(!w || !view || first>1 || view->fragments!=1 || !view->data_capacity ||
       view->data_capacity>AUDIO_IOB_DATA_MAX)return AUDIO_E_ARGUMENT;
    /* For a complete single fragment, the codec's data capacity is the
     * configured full SDU size, regardless of the current payload length. */
    if(view->data_capacity!=(first?w->first_sdu:w->second_sdu))return AUDIO_E_DATA;
    return periodic_measure(w,first,view->data_capacity,NULL);
}
static int axis_alias(const void *a,size_t an,const void *b,size_t bn)
{
    uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    return an>UINTPTR_MAX-x || bn>UINTPTR_MAX-y || (an && bn && x<y+bn && y<x+an);
}
audio_result audio_iob_periodic_measure_geometry(const audio_iob_wire *w,unsigned first,
    const audio_iob_periodic_geometry *g,audio_iob_periodic_budget *out)
{
    if(!w || !g || !out || first>1 || axis_alias(w,sizeof(*w),out,sizeof(*out)) ||
       axis_alias(g,sizeof(*g),out,sizeof(*out)))return AUDIO_E_ARGUMENT;
    audio_iob_periodic_shape shape;
    audio_result result=audio_iob_periodic_shape_get(g,0,&shape);if(result!=AUDIO_OK)return result;
    if(g->max_sdu_bytes!=(first?w->first_sdu:w->second_sdu))return AUDIO_E_DATA;
    return periodic_measure(w,first,g->max_fragment_data_bytes,out);
}
static inline __attribute__((always_inline)) audio_result periodic_identify(const audio_iob_wire *w,unsigned first,
    uint64_t origin,uint64_t group_origin,uint64_t base,uint8_t ordinal,
    const audio_iob_periodic_budget *b,audio_iob_periodic_identity *out)
{
    uint32_t bn=first?w->first_new_packets:w->second_new_packets;
    if(bn!=b->required_new_pdus)return AUDIO_E_UNSUPPORTED;
    if(w->instant>AUDIO_RADIO_MASK || ordinal>=bn)return AUDIO_E_DATA;
    if(base<origin)return AUDIO_E_STALE;
    uint64_t relative=base-origin;
    /* measure + BN equality prove1..15. In the native BN1 hot path the
     *39-bit counter is already its group; do not run software64-bit divide.
     * General BN keeps full-width alignment and quotient, never truncation. */
    uint64_t group=relative;
    if(bn!=1u) {
        if(relative%bn)return AUDIO_E_DATA;
        group=relative/bn;
    }
    if(group<group_origin)return AUDIO_E_STALE;
    if(base>((UINT64_C(1)<<39)-1u)-(bn-1u))return AUDIO_E_DATA;
    audio_iob_periodic_identity id={.counter=base+ordinal,.group=group,.ordinal=ordinal,
        .sdus_per_group=b->sdus_per_group,.pdus_per_sdu=b->pdus_per_sdu};
    if(bn!=1u) {
        id.sdu_in_group=(uint8_t)(ordinal/b->pdus_per_sdu);
        id.fragment=(uint8_t)(ordinal%b->pdus_per_sdu);
    }
    id.sdu=id.group*b->sdus_per_group+id.sdu_in_group;
    /* Only the low30 radio bits are used: unsigned32 wrap before that mask
     * is identical to the original full-width product, even for39-bit groups.
     * Encoded maxima bound delay by0xffffff+254*65535*125+14*0xfffff
     * =2112193515, so its125us normalization also fits uint32 exactly. */
    /* A successful radio update changes the anchor, not counter/group/SDU
     * identities. The new instant names group_origin, not group zero. */
    uint32_t start=w->instant+(uint32_t)(id.group-group_origin)*w->group_interval;
    uint32_t delay=b->delivery_offset_us+id.sdu_in_group*(first?w->first_period_us:w->second_period_us);
    id.group_start=(audio_radio_instant){(uint32_t)(start&AUDIO_RADIO_MASK),0};
    id.delivery=(audio_radio_instant){(uint32_t)((start+delay/125u)&AUDIO_RADIO_MASK),(uint16_t)(delay%125u)};
    *out=id;return AUDIO_OK;
}
audio_result audio_iob_periodic_identify_at(const audio_iob_wire *w,unsigned first,
    uint64_t origin,uint64_t group_origin,uint64_t base,uint8_t ordinal,audio_iob_periodic_identity *out)
{
    if(!w || !out || first>1 || origin>=(UINT64_C(1)<<39) ||
       group_origin>=(UINT64_C(1)<<39) || base>=(UINT64_C(1)<<39))return AUDIO_E_ARGUMENT;
    audio_iob_periodic_budget b;audio_result result=audio_iob_periodic_measure(w,first,&b);
    if(result!=AUDIO_OK)return result;
    return periodic_identify(w,first,origin,group_origin,base,ordinal,&b,out);
}
audio_result audio_iob_periodic_identify_geometry_at(const audio_iob_wire *w,unsigned first,
    const audio_iob_periodic_geometry *g,uint64_t origin,uint64_t group_origin,
    uint64_t base,uint8_t ordinal,audio_iob_periodic_identity *out)
{
    if(!w || !g || !out || first>1 || origin>=(UINT64_C(1)<<39) ||
       group_origin>=(UINT64_C(1)<<39) || base>=(UINT64_C(1)<<39) ||
       axis_alias(w,sizeof(*w),out,sizeof(*out)) || axis_alias(g,sizeof(*g),out,sizeof(*out)))return AUDIO_E_ARGUMENT;
    audio_iob_periodic_budget b;audio_result result=audio_iob_periodic_measure_geometry(w,first,g,&b);
    if(result!=AUDIO_OK)return result;
    return periodic_identify(w,first,origin,group_origin,base,ordinal,&b,out);
}
audio_result audio_iob_periodic_identify(const audio_iob_wire *w,unsigned first,
    uint64_t origin,uint64_t base,uint8_t ordinal,audio_iob_periodic_identity *out)
{ return audio_iob_periodic_identify_at(w,first,origin,0,base,ordinal,out); }

static audio_result direction(const audio_iob_wire *w,int first,const audio_iob_limits *lim,
                              audio_iob_direction *d)
{
#define VALUE(n) (first?w->first_##n:w->second_##n)
    uint32_t sdu=VALUE(sdu),pdu=VALUE(pdu),frame=VALUE(frame),bw=VALUE(bw),pilot=VALUE(pilot);
    uint32_t crc=VALUE(crc_type),feedback=VALUE(feedback),storage=pdu+lim->mic_bytes;
    if(!sdu || !pdu || !VALUE(period_us)) return AUDIO_E_DATA;
    uint16_t buffer=0;
    audio_result measured=audio_iob_buffer_measure(sdu,pdu,lim->mic_bytes,lim->buffer_layout,&buffer);
    if(measured!=AUDIO_OK)return measured;
    if(sdu>lim->max_sdu || pdu>lim->max_pdu || buffer>lim->buffer_bytes ||
       !(lim->frame_mask&(UINT32_C(1)<<frame)) || !(lim->bandwidth_mask&(1u<<bw)) ||
       !(lim->pilot_mask&(1u<<pilot)) || !(lim->crc_mask&(1u<<crc))) return AUDIO_E_UNSUPPORTED;
    /* Other feedback values encode multicast, not this unicast profile. */
    if((first && feedback!=0 && feedback!=26) || (!first && feedback!=6 && feedback!=7))
        return AUDIO_E_UNSUPPORTED;
    if(frame<=1 && audio_iob_syncword_validate(VALUE(id),(uint8_t)frame)!=AUDIO_OK) return AUDIO_E_DATA;
    d->logical_id=VALUE(id);d->crc_initial=VALUE(crc)&(crc?UINT32_MAX:0xffffffu);
    d->period_us=VALUE(period_us);d->max_offset_us=VALUE(max_time)*125u;
    d->following_gap_us=first?w->intra_us:w->inter_us;
    if(d->max_offset_us<=d->following_gap_us) return AUDIO_E_DATA;
    d->max_frame_us=d->max_offset_us-d->following_gap_us;
    d->sdu_max=(uint16_t)sdu;d->pdu_max=(uint16_t)pdu;d->storage_bytes=(uint16_t)storage;d->buffer_bytes=buffer;
    d->frame=(uint8_t)frame;d->bandwidth=(uint8_t)bw;d->pilot=(uint8_t)pilot;
    d->crc_type=(uint8_t)crc;d->feedback=(uint8_t)feedback;
    d->new_packets=(uint8_t)VALUE(new_packets);d->flush_groups=(uint8_t)VALUE(flush);
#undef VALUE
    return AUDIO_OK;
}

audio_result audio_iob_plan_build(const audio_iob_wire *ind,uint8_t role,
    const audio_radio_reference *reference,uint32_t generation,uint64_t now,
    const audio_iob_limits *limits,audio_iob_plan *out)
{
    if(!ind || !reference || !limits || !out || role>1 || !generation) return AUDIO_E_ARGUMENT;
    /* First validate ALL encoded widths/enumerations before shifts/narrowing.
     * Reuse the exact standard codec, not a diverging second field table. */
    audio_iob_plan p={0};
    audio_iob_wire *w=&p.negotiated;
    uint8_t encoded[AUDIO_IOB_WIRE_MAX];size_t length=0;
    if(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,ind,encoded,sizeof(encoded),&length)!=AUDIO_OK)
        return AUDIO_E_DATA;
    /* Discard fields belonging only to REQ/RSP/update/terminate, so procedure
     * identity uses exactly what the peer could observe on this IND. */
    if(audio_iob_wire_decode(AUDIO_IOB_ESTABLISH,encoded,length,w)!=AUDIO_OK) return AUDIO_E_DATA;
    if(reference->generation!=generation) return AUDIO_E_STALE;
    if(reference->role!=role) return AUDIO_E_STATE;
    const audio_iob_limits *lim=limits;
    if(!lim->max_sdu || lim->max_sdu>AUDIO_MAX_SDU || !lim->max_pdu || lim->max_pdu>2047 ||
       !lim->buffer_bytes || !lim->frame_mask || !lim->bandwidth_mask || (lim->bandwidth_mask&~7u) ||
       !lim->pilot_mask || (lim->pilot_mask&~15u) || !lim->crc_mask || (lim->crc_mask&~3u) ||
       (lim->mic_bytes!=0 && lim->mic_bytes!=4) || lim->buffer_layout>AUDIO_IOB_BUFFER_SINGLE_SDU) return AUDIO_E_ARGUMENT;
    if(!lim->airtime) return AUDIO_E_UNSUPPORTED;
    if(!w->group_interval || !w->event_interval || !w->events) return AUDIO_E_DATA;
    if(w->slot!=4 || w->first_adaptation || w->second_adaptation)
        return AUDIO_E_UNSUPPORTED;
    /* Build both directions in the transactional output; publish only at end. */
    audio_iob_direction *first=&p.tx,*second=&p.rx;
    audio_result r=direction(w,1,lim,first);
    if(r!=AUDIO_OK) return r;
    r=direction(w,0,lim,second);
    if(r!=AUDIO_OK) return r;
    p.group_us=w->group_interval*125u;p.event_us=w->event_interval*125u;
    r=audio_iob_periodic_measure(w,1,&first->periodic);if(r!=AUDIO_OK)return r;
    r=audio_iob_periodic_measure(w,0,&second->periodic);if(r!=AUDIO_OK)return r;
    /* Current executable adapter remains one SDU/group. Measure more general
     * traffic for planning without silently opening the native producer. */
    if(first->periodic.sdus_per_group!=1 || second->periodic.sdus_per_group!=1)
        return AUDIO_E_UNSUPPORTED;
    /* A new-PDU cap is independent of event opportunities. This is only the
     * minimum no-retry demand; real feedback/phase/deadline service is separate. */
    if(first->periodic.required_new_pdus>first->new_packets ||
       second->periodic.required_new_pdus>second->new_packets ||
       first->periodic.required_new_pdus>w->events || second->periodic.required_new_pdus>w->events)
        return AUDIO_E_UNSUPPORTED;
    first->flush_us=first->periodic.discard_span_us;
    second->flush_us=second->periodic.discard_span_us;
    /* ESTABLISH instant locates the radio group. The standard synchronization
     * anchor delay is a delivery offset INSIDE that group (6.5.3.2.2), not a
     * fine-time correction of its start. Keep it only in periodic delivery. */
    r=audio_radio_project(reference,generation,now,w->instant,0,&p.anchor);
    if(r!=AUDIO_OK) return r;
    /* Check both maximum frame budgets with the radio adapter's bounded-airtime oracle. A
     * successful parameter encode or a large TXPD length mask is not capacity. */
    audio_iob_slot_request request={.group_ticks=(uint16_t)w->group_interval,
        .event_ticks=(uint16_t)w->event_interval,.events=(uint8_t)w->events,
        .parent_reserved_us=lim->parent_reserved_us,.guard_us=lim->guard_us};
    for(unsigned i=0;i<2;i++) {
        const audio_iob_direction *d=i?second:first;
        audio_iob_slot_direction *s=&request.direction[i];
        r=lim->airtime(lim->user,d,&s->frame_us);
        if(r!=AUDIO_OK)return r;
        if(!s->frame_us)return AUDIO_E_DATA;
        s->gap_us=d->following_gap_us;
        s->offset_ticks=(uint16_t)(d->max_offset_us/125u);
        s->required_new=d->periodic.required_new_pdus;s->new_cap=d->new_packets;
    }
    audio_iob_slot_budget budget;r=audio_iob_slots_measure(&request,&budget);
    if(r!=AUDIO_OK)return r;
    p.occupied_us=budget.occupied_us;p.reserved_us=budget.reserved_us;
    p.generation=generation;p.reference_sequence=reference->sequence;
    p.group_ticks=(uint16_t)w->group_interval;p.event_ticks=(uint16_t)w->event_interval;
    p.intra_us=(uint16_t)w->intra_us;p.inter_us=(uint16_t)w->inter_us;
    p.events=(uint8_t)w->events;p.set_id=(uint8_t)w->set_id;p.group_id=(uint8_t)w->group_id;
    p.local_first=(uint8_t)(role?w->receiver_order==0:w->receiver_order==1);
    if(!p.local_first) { audio_iob_direction swap=p.tx;p.tx=p.rx;p.rx=swap; }
    p.reference_delay_us=w->reference_delay_us;
    *out=p;return AUDIO_OK;
}
