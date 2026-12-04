#include "ws63_audio_placement.h"
#include "audio_iob_collect.h"
#include "audio_iob_collect_internal.h"

/* Arithmetic checks only. Full wire shape, acceptance, map/security/resource
 * ownership and actual installation are separate mandatory owner checks. */
static audio_result cutover_shape(const audio_iob_collect_cutover *t,unsigned first)
{
    if(!t || !t->before || !t->after || first>1 || t->new_tx_ready>1 ||
       t->old_origin>=t->new_origin || t->new_origin>=(UINT64_C(1)<<39)-1u)return AUDIO_E_ARGUMENT;
    const audio_iob_wire *a=t->before,*b=t->after;
    if(a->instant>AUDIO_RADIO_MASK || b->instant>AUDIO_RADIO_MASK)return AUDIO_E_ARGUMENT;
    if(a->group_interval!=b->group_interval || a->first_period_us!=b->first_period_us ||
       a->second_period_us!=b->second_period_us || a->anchor_delay_us!=b->anchor_delay_us ||
       a->reference_delay_us!=b->reference_delay_us)return AUDIO_E_UNSUPPORTED;
    if(a->first_new_packets!=1 || a->second_new_packets!=1 || a->first_flush!=1 || a->second_flush!=1 ||
       b->first_new_packets!=1 || b->second_new_packets!=1 || b->first_flush!=1 || b->second_flush!=1)
        return AUDIO_E_UNSUPPORTED;
    return AUDIO_OK;
}
static WS63_SUBMIT_TEXT __attribute__((noinline)) audio_result collect_at_cutover(const audio_iob_collect_cutover *t,unsigned first,
    const audio_radio_task_sample *sample,uint32_t generation,uint64_t now,
    const audio_radio_task_limits *limits,uint64_t counter,uint32_t setup,
    const audio_radio_task_window *prior_opening,audio_iob_collect_window *out)
{
    if(!out || !sample || !limits || counter>=(UINT64_C(1)<<39)-1u)return AUDIO_E_ARGUMENT;
    audio_result r=cutover_shape(t,first);if(r!=AUDIO_OK)return r;
    if(counter<t->old_origin)return AUDIO_E_STALE;
    int newer=counter>=t->new_origin;
    if(newer && !t->new_tx_ready)return AUDIO_E_BUSY;
    const audio_iob_wire *w=newer?t->after:t->before;
    uint64_t origin=newer?t->new_origin:t->old_origin;
    /* Evaluate both sides independently at the exact negotiated cutover. */
    r=audio_iob_collect_project_origin(w,first,origin,sample,generation,now,limits,counter,setup,
        counter!=t->new_origin?prior_opening:NULL,out);
    if(r!=AUDIO_OK)return r;
    if(!newer && counter+1u==t->new_origin) {
        audio_iob_periodic_budget b;r=audio_iob_periodic_measure(t->after,first,&b);
        if(r!=AUDIO_OK)return r;
        if(b.sdus_per_group!=1 || b.pdus_per_sdu!=1)return AUDIO_E_UNSUPPORTED;
        /* source_span is the accepted A/R-derived bound, NOT PCM length or
         * RF airtime. Split coarse/fine without fitting any clock origin. */
        uint32_t ticks=b.source_span_us/125u,rem=b.source_span_us%125u;
        audio_radio_instant opening={
            (t->after->instant-ticks-(rem!=0u))&AUDIO_RADIO_MASK,
            (uint16_t)(rem?125u-rem:0u)};
        r=audio_radio_task_project(sample,generation,now,opening,limits,&out->next_opening);
        if(r!=AUDIO_OK)return r;
        out->through_us=out->group.earliest_us-setup;
        if(out->next_opening.earliest_us<out->through_us)out->through_us=out->next_opening.earliest_us;
        if(out->after_us>=out->through_us)return AUDIO_E_UNSUPPORTED;
    }
    return AUDIO_OK;
}
WS63_SUBMIT_TEXT audio_result audio_iob_collect_at_cutover(const audio_iob_collect_cutover *t,unsigned first,
    const audio_radio_task_sample *sample,uint32_t generation,uint64_t now,
    const audio_radio_task_limits *limits,uint64_t counter,uint32_t setup,audio_iob_collect_window *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    audio_iob_collect_window candidate;
    audio_result r=collect_at_cutover(t,first,sample,generation,now,limits,counter,setup,NULL,&candidate);
    if(r==AUDIO_OK)*out=candidate;
    return r;
}
audio_result audio_iob_collect_select_cutover(const audio_iob_collect_cutover *t,unsigned first,
    const audio_radio_task_sample *sample,uint32_t generation,uint64_t now,
    const audio_radio_task_limits *limits,uint64_t current,uint32_t setup,audio_iob_collect_window *out)
{
    if(!out || current>(UINT64_C(1)<<39)-4u)return AUDIO_E_ARGUMENT;
    for(unsigned i=0;i<3;i++) {
        audio_iob_collect_window v;
        audio_result r=collect_at_cutover(t,first,sample,generation,now,limits,current+i,setup,NULL,&v);
        if(r!=AUDIO_OK)return r;
        if(now<=v.after_us)return AUDIO_E_BUSY;
        if(now<=v.next_opening.earliest_us) {
            if(now>v.through_us)return AUDIO_E_TIMEOUT;
            *out=v;return AUDIO_OK;
        }
    }
    return AUDIO_E_STALE;
}

WS63_SUBMIT_TEXT audio_result audio_iob_collect_assign_received_cutover(const audio_iob_collect_cutover *t,unsigned first,
    const audio_radio_task_sample *s,uint32_t generation,uint64_t now,const audio_radio_task_limits *l,
    uint64_t current,uint32_t setup,const audio_iob_sdu_receipt *receipt,audio_iob_collect_window *out)
{
    audio_result r=receipt_validate(receipt,now,s,l,out);if(r!=AUDIO_OK)return r;
    if(!t || !t->before || !t->after || current>(UINT64_C(1)<<39)-4u ||
       receipt_alias(t,sizeof(*t),out,sizeof(*out)) || receipt_alias(t->before,sizeof(*t->before),out,sizeof(*out)) ||
       receipt_alias(t->after,sizeof(*t->after),out,sizeof(*out)))return AUDIO_E_ARGUMENT;
    audio_iob_collect_window v;
    for(unsigned i=0;i<3;i++) {
        r=collect_at_cutover(t,first,s,generation,now,l,current+i,setup,i?&v.next_opening:NULL,&v);
        if(r!=AUDIO_OK)return r;
        r=receipt_candidate(receipt,&v);if(r==AUDIO_E_STALE)continue;
        if(r!=AUDIO_OK)return r;
        *out=v;return AUDIO_OK;
    }
    return AUDIO_E_STALE;
}
