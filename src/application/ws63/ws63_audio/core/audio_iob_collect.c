#include "audio_iob_collect.h"
static audio_radio_instant shift(audio_radio_instant t,int32_t us)
{
    /* Private callers below have N=1 and encoded24-bit reference /20-bit
     * period, so us+fine fits signed32. Normalize only this bounded offset;
     * no64-bit absolute clock modulo or division is needed. */
    int32_t delta=us+(int32_t)t.fine_us;
    int32_t coarse=delta/125,fine=delta%125;
    if(fine<0){fine+=125;--coarse;}
    return (audio_radio_instant){(t.coarse+(uint32_t)coarse)&AUDIO_RADIO_MASK,(uint16_t)fine};
}
audio_result audio_iob_collect_at_origin(const audio_iob_wire *w,unsigned first,uint64_t group_origin,
    const audio_radio_task_sample *sample,uint32_t generation,uint64_t now,
    const audio_radio_task_limits *limits,uint64_t counter,uint32_t setup,audio_iob_collect_window *out)
{
    if(!w || !sample || !limits || !out || first>1 || !setup || setup>10000u ||
       group_origin>=(UINT64_C(1)<<39) || counter>=(UINT64_C(1)<<39)-1u)return AUDIO_E_ARGUMENT;
    audio_iob_periodic_budget b;audio_result r=audio_iob_periodic_measure(w,first,&b);
    if(r!=AUDIO_OK)return r;
    if(b.sdus_per_group!=1 || b.pdus_per_sdu!=1 ||
       (first?w->first_new_packets:w->second_new_packets)!=1 ||
       (first?w->first_flush:w->second_flush)!=1 || w->instant>AUDIO_RADIO_MASK)return AUDIO_E_UNSUPPORTED;
    if(counter<group_origin)return AUDIO_E_STALE;
    audio_iob_collect_window v={.counter=counter,
        .group_start={(uint32_t)((w->instant+(counter-group_origin)*w->group_interval)&AUDIO_RADIO_MASK),0}};
    r=audio_radio_task_project(sample,generation,now,v.group_start,limits,&v.group);
    if(r!=AUDIO_OK)return r;
    audio_radio_instant opening=shift(v.group_start,-(int32_t)b.source_span_us);
    r=audio_radio_task_project(sample,generation,now,opening,limits,&v.opening);
    if(r!=AUDIO_OK)return r;
    uint32_t period=first?w->first_period_us:w->second_period_us;
    r=audio_radio_task_project(sample,generation,now,shift(opening,(int32_t)period),limits,&v.next_opening);
    if(r!=AUDIO_OK)return r;
    if(v.group.earliest_us<setup)return AUDIO_E_DATA;
    v.after_us=v.opening.latest_us;
    v.through_us=v.group.earliest_us-setup;
    if(v.next_opening.earliest_us<v.through_us)v.through_us=v.next_opening.earliest_us;
    if(v.after_us>=v.through_us)return AUDIO_E_UNSUPPORTED;
    *out=v;return AUDIO_OK;
}
audio_result audio_iob_collect_select_origin(const audio_iob_wire *w,unsigned first,uint64_t group_origin,
    const audio_radio_task_sample *sample,uint32_t generation,uint64_t now,
    const audio_radio_task_limits *limits,uint64_t current,uint32_t setup,audio_iob_collect_window *out)
{
    if(!out || current>(UINT64_C(1)<<39)-4u)return AUDIO_E_ARGUMENT;
    for(unsigned i=0;i<3;i++) {
        audio_iob_collect_window v;
        audio_result r=audio_iob_collect_at_origin(w,first,group_origin,sample,generation,now,limits,current+i,setup,&v);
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
