#include "ws63_audio_placement.h"
#include "audio_iob_collect.h"
#include "audio_iob_collect_internal.h"
static audio_radio_instant shift(audio_radio_instant t,int32_t us)
{
    /* Private callers below have one SDU/group and encoded24-bit reference /20-bit
     * period, so us+fine fits signed32. Normalize only this bounded offset;
     * no64-bit absolute clock modulo or division is needed. */
    int32_t delta=us+(int32_t)t.fine_us;
    int32_t coarse=delta/125,fine=delta%125;
    if(fine<0){fine+=125;--coarse;}
    return (audio_radio_instant){(t.coarse+(uint32_t)coarse)&AUDIO_RADIO_MASK,(uint16_t)fine};
}
/* A completed neighbour has already validated the same sample and reference
 * in this single synchronous search. Under the offset-only model one group
 * shifts both bounds by its period, with the same fine phase and margin.
 * The previous delta was in [-distance,distance]. For a positive increment
 * only the upper limit and latest endpoint can overflow. Validated
 * distance <= 1000000 and period <= 0xfffff keep the sum in int32_t. */
static inline int can_advance(const audio_radio_task_window *v,uint32_t period,uint32_t distance)
{
    return (int32_t)v->delta_us+(int32_t)period<=(int32_t)distance && v->latest_us<=UINT64_MAX-period;
}
static inline void advance_window(audio_radio_task_window *out,const audio_radio_task_window *v,uint32_t period)
{
    out->delta_us=(int32_t)v->delta_us+(int32_t)period;
    out->earliest_us=v->earliest_us+period;out->latest_us=v->latest_us+period;
    out->model_margin_us=v->model_margin_us;
}
/* A validated nominal group has a signed delta bounded by 1 s. Its
 * 24-bit reference and 20-bit period cannot reach a half radio wrap.
 * Both openings keep the same margin. Check the leftmost and rightmost
 * distance and TCXO endpoints before publishing either private point. */
static inline int nominal_openings(audio_iob_collect_window *v,uint32_t ref,uint32_t period,uint32_t distance)
{
    int32_t delta=(int32_t)v->group.delta_us-(int32_t)ref;
    if(delta<-(int32_t)distance || delta+(int32_t)period>(int32_t)distance ||
       v->group.earliest_us<ref || v->group.latest_us-ref>UINT64_MAX-period)return 0;
    uint64_t low=v->group.earliest_us-ref,high=v->group.latest_us-ref;
    uint32_t margin=v->group.model_margin_us;
    v->opening=(audio_radio_task_window){low,high,delta,margin};
    v->next_opening=(audio_radio_task_window){low+period,high+period,delta+(int32_t)period,margin};
    return 1;
}
WS63_SUBMIT_SPEED WS63_SUBMIT_TEXT __attribute__((noinline)) audio_result audio_iob_collect_project_origin(const audio_iob_wire *w,unsigned first,uint64_t group_origin,
    const audio_radio_task_sample *sample,uint32_t generation,uint64_t now,
    const audio_radio_task_limits *limits,uint64_t counter,uint32_t setup,
    const audio_radio_task_window *prior_opening,audio_iob_collect_window *out)
{
    if(!w || !sample || !limits || !out || first>1 || !setup || setup>10000u ||
       group_origin>=(UINT64_C(1)<<39) || counter>=(UINT64_C(1)<<39)-1u)return AUDIO_E_ARGUMENT;
    /* Only a completed predecessor in this receipt search can supply both
     * the opening and the immutable single-wire check. Every new receipt
     * and the first group after cutover enter with no predecessor. */
    int adjacent=prior_opening==&out->next_opening && counter>group_origin && out->counter==counter-1u;
    audio_result r;
    if(!adjacent) {
        r=audio_iob_periodic_admit_single_wire(w,first);
        if(r!=AUDIO_OK)return r;
    }
    if(w->instant>AUDIO_RADIO_MASK)return AUDIO_E_UNSUPPORTED;
    if(counter<group_origin)return AUDIO_E_STALE;
    out->counter=counter;
    out->group_start=(audio_radio_instant){(uint32_t)((w->instant+(counter-group_origin)*w->group_interval)&AUDIO_RADIO_MASK),0};
    uint32_t period=first?w->first_period_us:w->second_period_us;
    if(adjacent && !limits->rate_error_ppm &&
       can_advance(&out->group,period,limits->max_distance_us) &&
       can_advance(&out->next_opening,period,limits->max_distance_us)) {
        out->opening=*prior_opening;
        advance_window(&out->group,&out->group,period);
        advance_window(&out->next_opening,&out->next_opening,period);
    } else {
        /* Each fresh axis needs its own validated group. Any unproven
         * translation uses the original projections in rejection order. */
        r=audio_radio_task_project(sample,generation,now,out->group_start,limits,&out->group);
        if(r!=AUDIO_OK)return r;
        if(adjacent || limits->rate_error_ppm ||
           !nominal_openings(out,w->reference_delay_us,period,limits->max_distance_us)) {
            audio_radio_instant opening=shift(out->group_start,-(int32_t)w->reference_delay_us);
            if(adjacent)out->opening=*prior_opening;
            else {
                r=audio_radio_task_project(sample,generation,now,opening,limits,&out->opening);
                if(r!=AUDIO_OK)return r;
            }
            r=audio_radio_task_project(sample,generation,now,shift(opening,(int32_t)period),limits,&out->next_opening);
            if(r!=AUDIO_OK)return r;
        }
    }
    if(out->group.earliest_us<setup)return AUDIO_E_DATA;
    out->after_us=out->opening.latest_us;
    out->through_us=out->group.earliest_us-setup;
    if(out->next_opening.earliest_us<out->through_us)out->through_us=out->next_opening.earliest_us;
    return out->after_us<out->through_us?AUDIO_OK:AUDIO_E_UNSUPPORTED;
}
WS63_SUBMIT_TEXT audio_result audio_iob_collect_at_origin(const audio_iob_wire *w,unsigned first,uint64_t group_origin,
    const audio_radio_task_sample *sample,uint32_t generation,uint64_t now,
    const audio_radio_task_limits *limits,uint64_t counter,uint32_t setup,audio_iob_collect_window *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    audio_iob_collect_window candidate;
    audio_result r=audio_iob_collect_project_origin(w,first,group_origin,sample,generation,now,limits,counter,setup,NULL,&candidate);
    if(r==AUDIO_OK)*out=candidate;
    return r;
}
audio_result audio_iob_collect_select_origin(const audio_iob_wire *w,unsigned first,uint64_t group_origin,
    const audio_radio_task_sample *sample,uint32_t generation,uint64_t now,
    const audio_radio_task_limits *limits,uint64_t current,uint32_t setup,audio_iob_collect_window *out)
{
    if(!out || current>(UINT64_C(1)<<39)-4u)return AUDIO_E_ARGUMENT;
    for(unsigned i=0;i<3;i++) {
        audio_iob_collect_window v;
        audio_result r=audio_iob_collect_project_origin(w,first,group_origin,sample,generation,now,limits,current+i,setup,NULL,&v);
        if(r!=AUDIO_OK)return r;
        if(now<=v.after_us)return AUDIO_E_BUSY; /* strict opening; no origin fit */
        if(now<=v.next_opening.earliest_us) {
            if(now>v.through_us)return AUDIO_E_TIMEOUT;
            *out=v;return AUDIO_OK;
        }
    }
    return AUDIO_E_STALE;
}

audio_result audio_iob_collect_next_receive_origin(const audio_iob_wire *w,unsigned first,uint64_t group_origin,
    const audio_radio_task_sample *sample,uint32_t generation,uint64_t now,
    const audio_radio_task_limits *limits,const audio_iob_collect_window *choice,audio_radio_task_window *out)
{
    if(!w || !sample || !limits || !choice || !out || first>1 ||
       group_origin>=(UINT64_C(1)<<39))return AUDIO_E_ARGUMENT;
    audio_iob_periodic_budget tx,rx;
    audio_result r=audio_iob_periodic_measure(w,first,&tx);if(r!=AUDIO_OK)return r;
    r=audio_iob_periodic_measure(w,1u-first,&rx);if(r!=AUDIO_OK)return r;
    if(tx.sdus_per_group!=1 || tx.pdus_per_sdu!=1 || rx.sdus_per_group!=1 || rx.pdus_per_sdu!=1 ||
       w->first_new_packets!=1 || w->second_new_packets!=1 || w->first_flush!=1 || w->second_flush!=1 ||
       w->instant>AUDIO_RADIO_MASK)return AUDIO_E_UNSUPPORTED;
    if(choice->counter<group_origin)return AUDIO_E_STALE;
    if(choice->counter>=(UINT64_C(1)<<39)-1u || choice->group_start.fine_us ||
       choice->group_start.coarse!=((w->instant+(choice->counter-group_origin)*w->group_interval)&AUDIO_RADIO_MASK) ||
       choice->after_us!=choice->opening.latest_us || choice->after_us>=choice->through_us)return AUDIO_E_DATA;
    uint32_t period=w->group_interval*125u;
    /* Encoded24-bit A/R and N1 bound this sum below2^25. Neither PCM frame
     * duration nor RF event spacing is substituted for either SDU period. */
    uint32_t delta=(rx.delivery_offset_us+tx.source_span_us)%period;
    if(!delta)delta=period;
    audio_radio_instant due=shift(choice->group_start,(int32_t)delta-(int32_t)tx.source_span_us);
    return audio_radio_task_project(sample,generation,now,due,limits,out);
}

WS63_SUBMIT_SPEED WS63_SUBMIT_TEXT audio_result audio_iob_collect_assign_received_origin(const audio_iob_wire *w,unsigned first,uint64_t origin,
    const audio_radio_task_sample *s,uint32_t generation,uint64_t now,const audio_radio_task_limits *l,
    uint64_t current,uint32_t setup,const audio_iob_sdu_receipt *receipt,audio_iob_collect_window *out)
{
    audio_result r=receipt_validate(receipt,now,s,l,out);if(r!=AUDIO_OK)return r;
    if(!w || current>(UINT64_C(1)<<39)-4u || receipt_alias(w,sizeof(*w),out,sizeof(*out)))return AUDIO_E_ARGUMENT;
    audio_iob_collect_window v;
    for(unsigned i=0;i<3;i++) {
        /* The preceding candidate is fully validated before STALE can move
         * us forward. The worker consumes the borrowed point before writing v. */
        r=audio_iob_collect_project_origin(w,first,origin,s,generation,now,l,current+i,setup,
            i?&v.next_opening:NULL,&v);
        if(r!=AUDIO_OK)return r;
        r=receipt_candidate(receipt,&v);
        if(r==AUDIO_E_STALE) {
            /* STALE already proves before > next.latest. Under the
             * nominal model, one period preserves the complete window,
             * including min(group.earliest - setup, next.earliest).
             * Prove the other receipt edge and both full projections
             * before writing. Otherwise walk the original next candidate. */
            if(i==2 || l->rate_error_ppm)continue;
            uint32_t p=first?w->first_period_us:w->second_period_us;
            if(!can_advance(&v.group,p,l->max_distance_us) ||
               !can_advance(&v.next_opening,p,l->max_distance_us) ||
               receipt->after_us>v.next_opening.earliest_us+p)continue;
            out->counter=v.counter+1u;
            out->group_start=(audio_radio_instant){(v.group_start.coarse+w->group_interval)&AUDIO_RADIO_MASK,0};
            out->after_us=v.next_opening.latest_us;out->through_us=v.through_us+p;
            advance_window(&out->opening,&v.next_opening,0);
            advance_window(&out->group,&v.group,p);
            advance_window(&out->next_opening,&v.next_opening,p);
            return AUDIO_OK;
        }
        if(r!=AUDIO_OK)return r;
        *out=v;return AUDIO_OK;
    }
    return AUDIO_E_STALE;
}

/* Legacy callers explicitly retain the initial OPEN anchor (global group0). */
audio_result audio_iob_collect_at(const audio_iob_wire *w,unsigned first,
    const audio_radio_task_sample *s,uint32_t generation,uint64_t now,
    const audio_radio_task_limits *l,uint64_t counter,uint32_t setup,audio_iob_collect_window *out)
{ return audio_iob_collect_at_origin(w,first,0,s,generation,now,l,counter,setup,out); }
audio_result audio_iob_collect_select(const audio_iob_wire *w,unsigned first,
    const audio_radio_task_sample *s,uint32_t generation,uint64_t now,
    const audio_radio_task_limits *l,uint64_t counter,uint32_t setup,audio_iob_collect_window *out)
{ return audio_iob_collect_select_origin(w,first,0,s,generation,now,l,counter,setup,out); }
audio_result audio_iob_collect_next_receive(const audio_iob_wire *w,unsigned first,
    const audio_radio_task_sample *s,uint32_t generation,uint64_t now,
    const audio_radio_task_limits *l,const audio_iob_collect_window *choice,audio_radio_task_window *out)
{ return audio_iob_collect_next_receive_origin(w,first,0,s,generation,now,l,choice,out); }

static int collect_alias(const void *a,size_t an,const void *b,size_t bn)
{
    uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    return an>UINTPTR_MAX-x || bn>UINTPTR_MAX-y || (x<y+bn && y<x+an);
}
audio_result audio_iob_collect_pair_at(const audio_iob_pair_collect_request *r,audio_iob_pair_collect_window *out)
{
    if(!r || !out || collect_alias(r,sizeof(*r),out,sizeof(*out)))return AUDIO_E_ARGUMENT;
    if(!r->wire || !r->sample || !r->limits || r->first>1 || !r->setup_us || r->setup_us>10000u ||
       collect_alias(r->wire,sizeof(*r->wire),out,sizeof(*out)) ||
       collect_alias(r->sample,sizeof(*r->sample),out,sizeof(*out)) ||
       collect_alias(r->limits,sizeof(*r->limits),out,sizeof(*out)) ||
       r->group_origin>=(UINT64_C(1)<<39) || r->group_counter>=(UINT64_C(1)<<39) ||
       (r->first_pdu_origin&1u) || r->first_pdu_origin>(UINT64_C(1)<<39)-4u ||
       !r->received_before_us || r->received_after_us<r->received_before_us ||
       r->received_after_us>r->now_us)return AUDIO_E_ARGUMENT;
    if(r->group_counter<r->group_origin)return AUDIO_E_STALE;
    uint64_t groups=r->group_counter-r->group_origin;
    if(groups>((UINT64_C(1)<<39)-4u-r->first_pdu_origin)/2u)return AUDIO_E_DATA;
    const audio_iob_wire *w=r->wire;audio_iob_periodic_budget b;
    audio_iob_periodic_shape shape;
    audio_result result=audio_iob_periodic_shape_get(&r->geometry,0,&shape);if(result!=AUDIO_OK)return result;
    if(r->geometry.max_sdu_bytes!=(r->first?w->first_sdu:w->second_sdu))return AUDIO_E_DATA;
    result=audio_iob_periodic_measure_geometry(w,r->first,&r->geometry,&b);if(result!=AUDIO_OK)return result;
    /* The SAME business geometry supplies demand and timing; wire PDU is
     * still an independent limit, not a payload quota or PHY proof. */
    if(b.sdus_per_group!=1 || shape.fragments!=2 ||
       (r->first?w->first_new_packets:w->second_new_packets)!=2 ||
       (r->first?w->first_flush:w->second_flush)!=1 || w->instant>AUDIO_RADIO_MASK)return AUDIO_E_UNSUPPORTED;
    audio_iob_pair_collect_window v={.first_pdu_counter=r->first_pdu_origin+groups*2u,
        .received_before_us=r->received_before_us,.received_after_us=r->received_after_us};
    v.group.counter=r->group_counter;
    v.group.group_start=(audio_radio_instant){(uint32_t)((w->instant+groups*w->group_interval)&AUDIO_RADIO_MASK),0};
    result=audio_radio_task_project(r->sample,r->generation,r->now_us,v.group.group_start,r->limits,&v.group.group);
    if(result!=AUDIO_OK)return result;
    audio_radio_instant opening=shift(v.group.group_start,-(int32_t)b.source_span_us);
    result=audio_radio_task_project(r->sample,r->generation,r->now_us,opening,r->limits,&v.group.opening);
    if(result!=AUDIO_OK)return result;
    uint32_t period=r->first?w->first_period_us:w->second_period_us;
    result=audio_radio_task_project(r->sample,r->generation,r->now_us,shift(opening,(int32_t)period),r->limits,&v.group.next_opening);
    if(result!=AUDIO_OK)return result;
    if(v.group.group.earliest_us<r->setup_us)return AUDIO_E_DATA;
    v.group.after_us=v.group.opening.latest_us;v.group.through_us=v.group.group.earliest_us-r->setup_us;
    if(v.group.next_opening.earliest_us<v.group.through_us)v.group.through_us=v.group.next_opening.earliest_us;
    if(v.group.after_us>=v.group.through_us)return AUDIO_E_UNSUPPORTED;
    if(r->received_before_us<=v.group.after_us)return AUDIO_E_BUSY;
    if(r->received_after_us>v.group.next_opening.earliest_us || r->now_us>v.group.through_us)return AUDIO_E_TIMEOUT;
    *out=v;return AUDIO_OK;
}

static int difference_point(uint64_t a,uint64_t b,int64_t *out)
{
    if(a>=b) {
        if(a-b>INT64_MAX)return 0;
        *out=(int64_t)(a-b);
    } else {
        if(b-a>INT64_MAX)return 0;
        *out=-(int64_t)(b-a);
    }
    return 1;
}
audio_result audio_iob_collect_compare(const audio_iob_collect_point *a,const audio_iob_collect_point *b,
    uint32_t ticks,audio_iob_collect_deviation *out)
{
    if(!a || !b || !out || !ticks || ticks>65535u ||
       collect_alias(a,sizeof(*a),out,sizeof(*out)) || collect_alias(b,sizeof(*b),out,sizeof(*out)) ||
       a->counter>=(UINT64_C(1)<<39) || b->counter>=(UINT64_C(1)<<39) ||
       a->start.coarse>AUDIO_RADIO_MASK || b->start.coarse>AUDIO_RADIO_MASK ||
       !a->earliest_us || a->latest_us<a->earliest_us || !b->earliest_us || b->latest_us<b->earliest_us)
        return AUDIO_E_ARGUMENT;
    if(a->start.fine_us || b->start.fine_us)return AUDIO_E_UNSUPPORTED;
    if(b->counter<a->counter)return AUDIO_E_STALE;
    /*39bit counters *16bit group ticks fit signed64 after *125. */
    uint64_t nominal=(b->counter-a->counter)*ticks;
    uint32_t predicted=(uint32_t)((a->start.coarse+nominal)&AUDIO_RADIO_MASK);
    uint32_t raw=(b->start.coarse-predicted)&AUDIO_RADIO_MASK;
    /* The signed 30-bit phase fits int32_t. A phase of either full
     * period is invalid; accepted phases also fit int32_t after *125. */
    int32_t phase_us=0;
    if(raw) {
        const uint32_t half=(AUDIO_RADIO_MASK+1u)/2u;
        int32_t phase=(int32_t)(raw^half)-(int32_t)half;
        if(phase<=-(int32_t)ticks || phase>=(int32_t)ticks)return AUDIO_E_UNSUPPORTED;
        phase_us=phase*125;
    }
    int64_t delta=(int64_t)(nominal*125u)+phase_us;
    /* The validated interval is ordered. A common translation can
     * underflow only at the low end or overflow only at the high end.
     * As before, zero is not a valid translated timestamp. */
    if(delta<0 ? (uint64_t)(-delta)>=a->earliest_us :
       (uint64_t)delta>UINT64_MAX-a->latest_us)return AUDIO_E_DATA;
    audio_iob_collect_deviation v={.phase_us=phase_us,
        .expected_earliest_us=a->earliest_us+(uint64_t)delta,
        .expected_latest_us=a->latest_us+(uint64_t)delta};
    if(!difference_point(b->earliest_us,v.expected_latest_us,&v.lower_us) ||
       !difference_point(b->latest_us,v.expected_earliest_us,&v.upper_us))return AUDIO_E_DATA;
    *out=v;return AUDIO_OK;
}
