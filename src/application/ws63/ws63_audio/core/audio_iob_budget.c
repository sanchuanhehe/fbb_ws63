#include "audio_iob_budget.h"

audio_result audio_iob_slots_measure(const audio_iob_slot_request *r,audio_iob_slot_budget *out)
{
    if(!r || !out)return AUDIO_E_ARGUMENT;
    if(!r->group_ticks || !r->events)return AUDIO_E_DATA;
    audio_iob_slot_budget b={0};
    for(unsigned i=0;i<2;i++) {
        const audio_iob_slot_direction *d=&r->direction[i];
        if(!d->frame_us || d->gap_us>65535u || !d->new_cap || d->new_cap>15u ||
           d->required_new>15u || d->offset_ticks>511u)return AUDIO_E_DATA;
        if(d->required_new>d->new_cap || d->required_new>r->events)return AUDIO_E_UNSUPPORTED;
        /* Use64bit before addition/rounding: a caller or oracle may present
         * UINT32_MAX. Never truncate a huge frame into a plausible slot. */
        uint64_t phy=((uint64_t)d->frame_us+d->gap_us+124u)/125u;
        uint64_t needed=phy+d->extra_ticks;
        if(needed>511u)return AUDIO_E_UNSUPPORTED;
        uint32_t chosen=d->offset_ticks?d->offset_ticks:(uint32_t)needed;
        if(chosen<needed)return AUDIO_E_UNSUPPORTED;
        b.phy_ticks[i]=(uint16_t)phy;b.offset_ticks[i]=(uint16_t)chosen;
    }
    b.exchange_ticks=(uint16_t)(b.offset_ticks[0]+b.offset_ticks[1]);
    b.event_ticks=r->event_ticks?r->event_ticks:b.exchange_ticks;
    if(b.event_ticks<b.exchange_ticks)return AUDIO_E_DATA;
    uint64_t occupied=((uint64_t)(r->events-1u)*b.event_ticks+b.exchange_ticks)*125u;
    if(occupied>(uint64_t)r->group_ticks*125u)return AUDIO_E_DATA;
    uint64_t reserved=occupied+r->parent_reserved_us+r->guard_us;
    if(reserved>(uint64_t)r->group_ticks*125u)return AUDIO_E_RESOURCE;
    b.occupied_us=(uint32_t)occupied;b.reserved_us=(uint32_t)reserved;
    *out=b;return AUDIO_OK;
}

static audio_result parent_phase_limits(const audio_iob_parent_window *w,uint32_t *first,uint32_t *last)
{
    if(!w->group_ticks || !w->parent_ticks || !w->parent_busy_ticks ||
       w->parent_busy_ticks>w->parent_ticks || !w->occupied_us || w->occupied_us%125u)return AUDIO_E_DATA;
    if(w->group_ticks%w->parent_ticks)return AUDIO_E_UNSUPPORTED;
    const uint64_t earliest=((uint64_t)w->parent_busy_ticks+w->advance_ticks)*125u+w->before_us;
    const uint64_t tail=(uint64_t)w->occupied_us+w->after_us;
    const uint32_t parent=(uint32_t)w->parent_ticks*125u;
    if(earliest+tail>parent)return AUDIO_E_RESOURCE;
    *first=(uint32_t)earliest;*last=parent-(uint32_t)tail;
    return AUDIO_OK;
}

audio_result audio_iob_parent_phase_bounds(const audio_iob_parent_window *w,audio_iob_parent_phase_range *out)
{
    if(!w || !out)return AUDIO_E_ARGUMENT;
    uint32_t first,last;
    audio_result r=parent_phase_limits(w,&first,&last);
    if(r!=AUDIO_OK)return r;
    first=(first+124u)/125u;last/=125u;
    if(first>last)return AUDIO_E_RESOURCE;
    *out=(audio_iob_parent_phase_range){(uint16_t)first,(uint16_t)last};
    return AUDIO_OK;
}

audio_result audio_iob_parent_measure(const audio_iob_parent_window *w,audio_iob_parent_budget *out)
{
    if(!w || !out)return AUDIO_E_ARGUMENT;
    if(w->phase_us>=(uint32_t)w->parent_ticks*125u)return AUDIO_E_DATA;
    uint32_t first,last;
    audio_result r=parent_phase_limits(w,&first,&last);
    if(r!=AUDIO_OK)return r;
    if(w->phase_us<first || w->phase_us>last)return AUDIO_E_RESOURCE;
    uint64_t reservation=w->occupied_us/125u+w->advance_ticks;
    if(reservation>UINT16_MAX)return AUDIO_E_UNSUPPORTED;
    audio_iob_parent_budget b={
        .start_us=w->phase_us-(uint32_t)w->advance_ticks*125u,
        .end_us=w->phase_us+w->occupied_us,
        .before_slack_us=w->phase_us-first,.after_slack_us=last-w->phase_us,
        .reservation_ticks=(uint16_t)reservation};
    *out=b;return AUDIO_OK;
}

audio_result audio_iob_source_phase_measure(const audio_iob_source_phase_request *r,audio_iob_source_phase_budget *out)
{
    if(!r || !out)return AUDIO_E_ARGUMENT;
    if(!r->opening_latest_us || !r->period_us || r->period_us>0xfffffu ||
       !r->minimum_phase_us || r->minimum_phase_us>r->preferred_phase_us ||
       r->preferred_phase_us>=r->period_us || !r->quantum_us || r->quantum_us>=r->period_us ||
       !r->source_work_us || !r->handoff_us ||
       (r->objective!=AUDIO_SOURCE_PHASE_LATEST && r->objective!=AUDIO_SOURCE_PHASE_MAX_SLACK) ||
       ((r->blocked_begin_us || r->blocked_end_us) && (!r->blocked_begin_us || r->blocked_begin_us>=r->blocked_end_us)))return AUDIO_E_ARGUMENT;
    /* This is the NEXT periodic RX obligation, not an arbitrarily postponed
     * deadline which could make a source job longer than its period fit. */
    if(r->rx_earliest_us>r->opening_latest_us &&
       r->rx_earliest_us-r->opening_latest_us>r->period_us)return AUDIO_E_ARGUMENT;
    uint64_t minimum=((uint64_t)r->minimum_phase_us+r->quantum_us-1u)/r->quantum_us*r->quantum_us;
    uint64_t work=r->source_work_us, receive=work+r->handoff_us, opening=r->opening_latest_us;
    if(r->cutoff_us<=opening || r->rx_earliest_us<=opening ||
       r->cutoff_us-opening<work || r->rx_earliest_us-opening<receive)return AUDIO_E_TIMEOUT;
    uint64_t latest=r->cutoff_us-opening-work;
    if(r->rx_earliest_us-opening-receive<latest)latest=r->rx_earliest_us-opening-receive;
    if(r->preferred_phase_us<latest)latest=r->preferred_phase_us;
    latest=latest/r->quantum_us*r->quantum_us;
    if(latest<minimum)return AUDIO_E_TIMEOUT;
    uint64_t chosen=r->objective==AUDIO_SOURCE_PHASE_MAX_SLACK?minimum:latest;
    /* A preceding RX dispatch can still own this same Host after collection
     * opens. Constrain the actual job interval, not just its next deadline.
     * One exclusion splits the feasible grid into at most two intervals. */
    if(r->blocked_end_us && opening+chosen<r->blocked_end_us &&
       opening+chosen+receive>r->blocked_begin_us) {
        if(r->objective==AUDIO_SOURCE_PHASE_MAX_SLACK) {
            if(r->blocked_end_us>opening+latest)return AUDIO_E_TIMEOUT;
            uint64_t after=r->blocked_end_us-opening;
            chosen=((after+r->quantum_us-1u)/r->quantum_us)*r->quantum_us;
            if(chosen>latest)return AUDIO_E_TIMEOUT;
        } else {
            if(r->blocked_begin_us<opening || r->blocked_begin_us-opening<receive)return AUDIO_E_TIMEOUT;
            chosen=(r->blocked_begin_us-opening-receive)/r->quantum_us*r->quantum_us;
            if(chosen<minimum)return AUDIO_E_TIMEOUT;
        }
    }
    /* Both additions are bounded by the checked absolute endpoints above. */
    audio_iob_source_phase_budget b={.source_due_us=opening+chosen,
        .source_end_us=opening+chosen+work,.rx_ready_us=opening+chosen+receive,
        .collection_slack_us=r->cutoff_us-(opening+chosen+work),
        .receive_slack_us=r->rx_earliest_us-(opening+chosen+receive),.phase_us=(uint32_t)chosen};
    *out=b;return AUDIO_OK;
}
