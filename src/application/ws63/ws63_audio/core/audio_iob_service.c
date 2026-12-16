#include "audio_iob_service.h"
#include "audio_iob_budget.h"
#include "audio_receive_clock.h"
#include <string.h>

static audio_result reject(audio_iob_service_error *error,audio_iob_service_reason reason,
    unsigned direction,unsigned sdu,audio_result result)
{
    if(error)*error=(audio_iob_service_error){reason,(uint8_t)direction,(uint8_t)sdu};
    return result;
}
static void frame(const audio_iob_service_request *r,const audio_iob_wire *w,const audio_iob_periodic_budget *b,
    unsigned direction,unsigned sdu,int64_t completion_phase,audio_iob_sdu_service *out)
{
    const audio_iob_service_policy *p=&r->direction[direction];
    uint32_t period=direction?w->second_period_us:w->first_period_us;
    unsigned first=sdu*b->pdus_per_sdu,last=first+b->pdus_per_sdu-1u;
    int64_t ready=-(int64_t)b->source_span_us+p->first_ready_phase_us+(int64_t)sdu*period;
    int64_t delivery=(int64_t)b->delivery_offset_us+(int64_t)sdu*period;
    int64_t end=(int64_t)p->new_event[last]*w->event_interval*125u+
        (direction?(int64_t)w->first_max_time*125u:0)+r->frame_us[direction];
    int64_t consume=delivery+(p->playout_origin==AUDIO_PLAYOUT_FROM_COMPLETION?
        completion_phase+p->receive_buffer_us+p->consume_response_us:p->sink_delay_us);
    /* Encoded maxima and32bit policy values keep every signed intermediate
     * within int64. Rejected negative durations are not narrowed to unsigned. */
    *out=(audio_iob_sdu_service){.ready_earliest_us=ready-p->source_jitter_us,
        .ready_latest_us=ready+p->source_jitter_us,.radio_end_us=end,
        .delivery_us=delivery,.consume_us=consume,.first_event=p->new_event[first],
        .last_event=p->new_event[last]};
    if(consume>=out->ready_earliest_us)
        out->ready_to_consume_bound_us=(uint64_t)(consume-out->ready_earliest_us)+p->clock_error_us;
}
static void phases(const audio_iob_service_request *r,const audio_iob_wire *w,const audio_iob_periodic_budget *b,
    unsigned d,int64_t *early,int64_t *late)
{
    const audio_iob_service_policy *p=&r->direction[d];
    *early=*late=0;if(p->playout_origin!=AUDIO_PLAYOUT_FROM_COMPLETION)return;
    uint32_t period=d?w->second_period_us:w->first_period_us;
    for(unsigned s=0;s<b->sdus_per_group;s++) {
        unsigned last=(s+1u)*b->pdus_per_sdu-1u;
        int64_t delivery=(int64_t)b->delivery_offset_us+(int64_t)s*period;
        int64_t start=(int64_t)p->new_event[last]*w->event_interval*125u+
            (d?(int64_t)w->first_max_time*125u:0);
        /* The full conservative PHY time is an UPPER end, never a lower RF
         * completion bound. Earliest before-append is no earlier than the last
         * fragment's opportunity start. The common envelope covers any first
         * valid/rebuffer SDU in the batch and all later absolute sequence steps.
         * Only declared NEW opportunities are modeled; unassigned retries are
         * not manufactured. Native/nonce/update/clock proofs remain separate. */
        int64_t lo=start-delivery,hi=start+r->frame_us[d]+p->host_bound_us-delivery;
        if(!s || lo<*early)*early=lo;
        if(!s || hi>*late)*late=hi;
    }
}

static audio_result layout(const audio_iob_service_request *r,const audio_iob_wire *w,
    audio_iob_periodic_budget periodic[2],audio_iob_service_error *error)
{
    uint8_t encoded[AUDIO_IOB_WIRE_MAX];size_t length=0;
    if(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,w,encoded,sizeof(encoded),&length)!=AUDIO_OK)
        return reject(error,AUDIO_SERVICE_FIELDS,0,0,AUDIO_E_DATA);
    if(w->slot!=4 || !w->first_sdu || !w->second_sdu)
        return reject(error,AUDIO_SERVICE_FIELDS,0,0,AUDIO_E_UNSUPPORTED);
    audio_iob_slot_request slots={.group_ticks=(uint16_t)w->group_interval,
        .event_ticks=(uint16_t)w->event_interval,.events=(uint8_t)w->events};
    for(unsigned d=0;d<2;d++) {
        audio_result result=r->geometry[d]?audio_iob_periodic_measure_geometry(w,d?0u:1u,r->geometry[d],&periodic[d]):
            audio_iob_periodic_measure(w,d?0u:1u,&periodic[d]);
        if(result!=AUDIO_OK)return reject(error,AUDIO_SERVICE_CAPACITY,d,0,result);
        slots.direction[d]=(audio_iob_slot_direction){.frame_us=r->frame_us[d],
            .gap_us=d?w->inter_us:w->intra_us,
            .offset_ticks=(uint16_t)(d?w->second_max_time:w->first_max_time),
            .required_new=periodic[d].required_new_pdus,
            .new_cap=(uint8_t)(d?w->second_new_packets:w->first_new_packets)};
    }
    audio_iob_slot_budget geometry;audio_result result=audio_iob_slots_measure(&slots,&geometry);
    if(result!=AUDIO_OK)return reject(error,AUDIO_SERVICE_GEOMETRY,0,0,result);
    return AUDIO_OK;
}

static audio_result policy(const audio_iob_service_request *r,const audio_iob_wire *w,
    const audio_iob_periodic_budget *b,unsigned d,audio_iob_service_error *error)
{
    const audio_iob_service_policy *p=&r->direction[d];
    uint32_t period=d?w->second_period_us:w->first_period_us;
    if(!p->first_ready_phase_us || p->first_ready_phase_us>period || !p->deadline_us)
        return reject(error,AUDIO_SERVICE_FIELDS,d,0,AUDIO_E_DATA);
    if(p->source_jitter_us>=p->first_ready_phase_us ||
       (uint64_t)p->first_ready_phase_us+p->source_jitter_us>period)
        return reject(error,AUDIO_SERVICE_SOURCE_WINDOW,d,0,AUDIO_E_UNSUPPORTED);
    if(p->burst_sdu_limit!=1)return reject(error,AUDIO_SERVICE_BURST,d,0,AUDIO_E_UNSUPPORTED);
    if(p->event_count!=b->required_new_pdus)
        return reject(error,AUDIO_SERVICE_EVENT_MAP,d,0,AUDIO_E_UNSUPPORTED);
    for(unsigned k=0;k<p->event_count;k++) {
        if(p->new_event[k]>=w->events || (k && p->new_event[k]<=p->new_event[k-1u]))
            return reject(error,AUDIO_SERVICE_EVENT_MAP,d,k/b->pdus_per_sdu,AUDIO_E_DATA);
    }
    if(p->playout_origin>AUDIO_PLAYOUT_FROM_COMPLETION || (p->timing_specified&~AUDIO_SERVICE_RX_ALL) ||
       p->complete_before_delivery>1)
        return reject(error,AUDIO_SERVICE_FIELDS,d,0,AUDIO_E_DATA);
    if(p->playout_origin==AUDIO_PLAYOUT_FROM_COMPLETION) {
        if(!p->receive_buffer_us || p->sink_delay_us)
            return reject(error,AUDIO_SERVICE_FIELDS,d,0,AUDIO_E_DATA);
        if(p->timing_specified!=AUDIO_SERVICE_RX_ALL)
            return reject(error,AUDIO_SERVICE_TIMING_UNKNOWN,d,0,AUDIO_E_BUSY);
    } else if(p->receive_buffer_us || p->delivery_response_us || p->consume_response_us || p->timing_specified)
        return reject(error,AUDIO_SERVICE_FIELDS,d,0,AUDIO_E_DATA);
    return AUDIO_OK;
}

/* Integer microseconds: for the open interval, completion + 1 <= target.
 * Keep completion, real airtime and the accepted target themselves intact. */
static int64_t delivery_deficit(const audio_iob_service_policy *p,const audio_iob_sdu_service *f)
{
    return f->radio_end_us+p->host_bound_us+p->clock_error_us+p->complete_before_delivery-f->delivery_us;
}

static audio_result measure(const audio_iob_service_request *r,const audio_iob_wire *w,
    audio_iob_service_budget *out,audio_iob_service_error *error)
{
    audio_iob_periodic_budget periodic[2];
    audio_result result=layout(r,w,periodic,error);if(result!=AUDIO_OK)return result;
    /* First pass validates both directions, all SDUs, and all fragments. Keep
     * only small summaries on stack; never a transactional copy of the large
     * output/SDU array. No output is changed before this entire pass succeeds. */
    uint64_t maximum[2]={0};
    for(unsigned d=0;d<2;d++) {
        const audio_iob_service_policy *p=&r->direction[d];
        const audio_iob_periodic_budget *b=&periodic[d];
        result=policy(r,w,b,d,error);if(result!=AUDIO_OK)return result;
        int64_t earliest,latest;phases(r,w,b,d,&earliest,&latest);
        audio_iob_sdu_service last;frame(r,w,b,d,b->sdus_per_group-1u,latest,&last);
        if(last.ready_latest_us+p->submit_bound_us>p->producer_cutoff_us)
            return reject(error,AUDIO_SERVICE_SOURCE_SETUP,d,b->sdus_per_group-1u,AUDIO_E_TIMEOUT);
        int64_t first_start=(int64_t)p->new_event[0]*w->event_interval*125u+
            (d?(int64_t)w->first_max_time*125u:0);
        if(p->producer_cutoff_us>first_start)
            return reject(error,AUDIO_SERVICE_EVENT_MAP,d,0,AUDIO_E_DATA);
        for(unsigned s=0;s<b->sdus_per_group;s++) {
            audio_iob_sdu_service f;frame(r,w,b,d,s,latest,&f);
            if(delivery_deficit(p,&f)>0)
                return reject(error,AUDIO_SERVICE_DELIVERY,d,s,AUDIO_E_TIMEOUT);
            if(p->playout_origin==AUDIO_PLAYOUT_FROM_COMPLETION) {
                /* Same strict response budget as the task-owned absolute
                 * cursor query. earliest is relative to delivery, possibly
                 * negative; never narrow a negative interval to uint64. */
                int64_t available=earliest+p->receive_buffer_us;uint64_t slack=0;
                if(available<=0 || audio_receive_response_slack((uint64_t)available,
                   p->delivery_response_us,p->clock_error_us,&slack)!=AUDIO_OK)
                    return reject(error,AUDIO_SERVICE_PLAYOUT,d,s,AUDIO_E_TIMEOUT);
            }
            if(f.consume_us<f.ready_earliest_us || f.ready_to_consume_bound_us>p->deadline_us)
                return reject(error,AUDIO_SERVICE_DEADLINE,d,s,AUDIO_E_TIMEOUT);
            if(f.ready_to_consume_bound_us>maximum[d])maximum[d]=f.ready_to_consume_bound_us;
        }
    }
    /* Infallible publication with the same serialized immutable inputs. */
    if(out)memset(out,0,sizeof(*out));
    for(unsigned d=0;out && d<2;d++) {
        audio_iob_service_direction *v=&out->direction[d];
        const audio_iob_periodic_budget *b=&periodic[d];
        v->max_ready_to_consume_us=maximum[d];v->sdus=b->sdus_per_group;
        v->fragments=b->pdus_per_sdu;v->new_pdus=b->required_new_pdus;
        v->batch_payload_bytes=(uint32_t)b->sdus_per_group*(d?w->second_sdu:w->first_sdu);
        v->delivery_offset_us=b->delivery_offset_us;
        phases(r,w,b,d,&v->completion_phase_min_us,&v->completion_phase_max_us);
        for(unsigned s=0;s<v->sdus;s++)frame(r,w,b,d,s,v->completion_phase_max_us,&v->sdu[s]);
    }
    if(error)*error=(audio_iob_service_error){AUDIO_SERVICE_OK,0,0};
    return AUDIO_OK;
}

audio_result audio_iob_service_measure(const audio_iob_service_request *r,
    audio_iob_service_budget *out,audio_iob_service_error *error)
{
    if(!r || !r->wire || !out)return reject(error,AUDIO_SERVICE_FIELDS,0,0,AUDIO_E_ARGUMENT);
    return measure(r,r->wire,out,error);
}

static int overlap(const void *a,size_t an,const void *b,size_t bn)
{
    uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    return an>UINTPTR_MAX-x || bn>UINTPTR_MAX-y || (an && bn && x<y+bn && y<x+an);
}
static int output_alias(const void *p,size_t n,const audio_iob_service_request *r,
    const audio_iob_timing_limits *limits)
{
    if(overlap(p,n,r,sizeof(*r)) || overlap(p,n,r->wire,sizeof(*r->wire)) || overlap(p,n,limits,sizeof(*limits)))return 1;
    for(unsigned d=0;d<2;d++)if(r->geometry[d] && overlap(p,n,r->geometry[d],sizeof(*r->geometry[d])))return 1;
    return 0;
}
static audio_result rounded(int64_t need,uint32_t minimum,uint32_t maximum,uint32_t quantum,uint32_t *out)
{
    uint64_t value=need>0?(uint64_t)need:0;
    if(value<minimum)value=minimum;
    value=((value+quantum-1u)/quantum)*quantum;
    if(value>maximum)return AUDIO_E_UNSUPPORTED;
    *out=(uint32_t)value;return AUDIO_OK;
}
audio_result audio_iob_service_derive(const audio_iob_service_request *r,const audio_iob_timing_limits *limits,
    audio_iob_service_timing *out,audio_iob_service_error *error)
{
    if(!r || !r->wire || !limits || !out)return AUDIO_E_ARGUMENT;
    /* Do not modify an aliased error/output, even on malformed input. */
    if(output_alias(out,sizeof(*out),r,limits) || (error &&
       (output_alias(error,sizeof(*error),r,limits) || overlap(out,sizeof(*out),error,sizeof(*error)))))return AUDIO_E_ARGUMENT;
    if(limits->version!=1)return reject(error,AUDIO_SERVICE_FIELDS,0,0,AUDIO_E_UNSUPPORTED);
    if(!limits->quantum_us || limits->quantum_us>0xffffffu ||
       limits->anchor_min_us>limits->anchor_max_us || limits->anchor_max_us>0xffffffu ||
       limits->reference_min_us>limits->reference_max_us || limits->reference_max_us>0xffffffu)
        return reject(error,AUDIO_SERVICE_FIELDS,0,0,AUDIO_E_ARGUMENT);
    if(r->wire->anchor_delay_us>0xffffffu || r->wire->reference_delay_us>0xffffffu)
        return reject(error,AUDIO_SERVICE_FIELDS,0,0,AUDIO_E_DATA);
    /* Candidate copy is small and transactional. Never alter the accepted
     * wire, instant, event map, PHY or period to make timing fit. */
    audio_iob_wire candidate=*r->wire;
    candidate.anchor_delay_us=candidate.reference_delay_us=0;
    audio_iob_periodic_budget periodic[2];
    audio_result result=layout(r,&candidate,periodic,error);if(result!=AUDIO_OK)return result;
    int64_t reference=0,anchor=0;unsigned reference_d=0,reference_s=0,anchor_d=0,anchor_s=0;
    for(unsigned d=0;d<2;d++) {
        result=policy(r,&candidate,&periodic[d],d,error);if(result!=AUDIO_OK)return result;
        const audio_iob_service_policy *p=&r->direction[d];
        int64_t first_start=(int64_t)p->new_event[0]*candidate.event_interval*125u+
            (d?(int64_t)candidate.first_max_time*125u:0);
        if(p->producer_cutoff_us>first_start)
            return reject(error,AUDIO_SERVICE_EVENT_MAP,d,0,AUDIO_E_DATA);
        for(unsigned i=0;i<periodic[d].sdus_per_group;i++) {
            audio_iob_sdu_service f;frame(r,&candidate,&periodic[d],d,i,0,&f);
            int64_t source=f.ready_latest_us+p->submit_bound_us-p->producer_cutoff_us;
            int64_t delivery=delivery_deficit(p,&f);
            if(source>reference){reference=source;reference_d=d;reference_s=i;}
            if(delivery>anchor){anchor=delivery;anchor_d=d;anchor_s=i;}
        }
    }
    audio_iob_service_timing selected;
    result=rounded(reference,limits->reference_min_us,limits->reference_max_us,limits->quantum_us,&selected.reference_us);
    if(result!=AUDIO_OK)return reject(error,AUDIO_SERVICE_SOURCE_SETUP,reference_d,reference_s,result);
    result=rounded(anchor,limits->anchor_min_us,limits->anchor_max_us,limits->quantum_us,&selected.anchor_us);
    if(result!=AUDIO_OK)return reject(error,AUDIO_SERVICE_DELIVERY,anchor_d,anchor_s,result);
    candidate.anchor_delay_us=selected.anchor_us;candidate.reference_delay_us=selected.reference_us;
    /* SAME full checker: playout/deadline/field failures cannot be hidden by
     * satisfying only source and RX lower bounds. No large output on stack. */
    result=measure(r,&candidate,NULL,error);if(result!=AUDIO_OK)return result;
    *out=selected;return AUDIO_OK;
}
