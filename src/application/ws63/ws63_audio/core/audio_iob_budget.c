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

audio_result audio_iob_parent_measure(const audio_iob_parent_window *w,audio_iob_parent_budget *out)
{
    if(!w || !out)return AUDIO_E_ARGUMENT;
    if(!w->group_ticks || !w->parent_ticks || !w->parent_busy_ticks ||
       w->parent_busy_ticks>w->parent_ticks || !w->occupied_us || w->occupied_us%125u ||
       w->phase_us>=(uint32_t)w->parent_ticks*125u)return AUDIO_E_DATA;
    if(w->group_ticks%w->parent_ticks)return AUDIO_E_UNSUPPORTED;
    uint64_t advance=(uint64_t)w->advance_ticks*125u;
    uint64_t earliest=(uint64_t)w->parent_busy_ticks*125u+advance+w->before_us;
    uint64_t end=(uint64_t)w->phase_us+w->occupied_us;
    uint64_t parent=(uint64_t)w->parent_ticks*125u;
    if(w->phase_us<earliest || end+w->after_us>parent)return AUDIO_E_RESOURCE;
    uint64_t reservation=w->occupied_us/125u+w->advance_ticks;
    if(reservation>UINT16_MAX)return AUDIO_E_UNSUPPORTED;
    audio_iob_parent_budget b={
        .start_us=(uint32_t)(w->phase_us-advance),.end_us=(uint32_t)end,
        .before_slack_us=(uint32_t)(w->phase_us-earliest),
        .after_slack_us=(uint32_t)(parent-end-w->after_us),
        .reservation_ticks=(uint16_t)reservation};
    *out=b;return AUDIO_OK;
}
