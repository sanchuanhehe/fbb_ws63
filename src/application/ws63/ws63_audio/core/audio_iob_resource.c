#include "audio_iob_resource.h"
#include <string.h>

static uint32_t phase(int64_t t,uint32_t group)
{
    int64_t value=t%(int64_t)group;
    return (uint32_t)(value<0?value+group:value);
}
audio_result audio_iob_resource_measure(const audio_iob_resource_request *r,audio_iob_resource_budget *out)
{
    if(!r || !out || !r->group_us || !r->capacity || r->unavailable>r->capacity ||
       !r->count || r->count>AUDIO_IOB_LEASES)return AUDIO_E_ARGUMENT;
    /* Limiting each relative endpoint to +/-UINT32_MAX also makes subtraction,
     * weighted counts and accumulation provably fit64 bits. No signed wrap. */
    uint64_t longest=0;
    for(unsigned i=0;i<r->count;i++) {
        const audio_iob_lease *l=&r->lease[i];
        if(!l->units || l->acquire_us<-(int64_t)UINT32_MAX || l->release_us>(int64_t)UINT32_MAX ||
           l->release_us<=l->acquire_us)return AUDIO_E_ARGUMENT;
        uint64_t hold=(uint64_t)(l->release_us-l->acquire_us);
        if(hold>longest)longest=hold;
    }
    uint64_t peak=0;uint32_t witness=0;
    /* A periodic closed-interval occupancy can increase only at an acquire.
     * Whole periods contribute a constant; the residual is a circular arc.
     * Include the coincident release endpoint, even for an exact multiple. */
    for(unsigned i=0;i<r->count;i++) {
        uint32_t at=phase(r->lease[i].acquire_us,r->group_us);uint64_t used=r->unavailable;
        for(unsigned j=0;j<r->count;j++) {
            const audio_iob_lease *l=&r->lease[j];
            uint64_t hold=(uint64_t)(l->release_us-l->acquire_us);
            uint32_t start=phase(l->acquire_us,r->group_us);
            uint64_t elapsed=((uint64_t)at+r->group_us-start)%r->group_us;
            used+=(hold/r->group_us+(elapsed<=hold%r->group_us?1u:0u))*l->units;
        }
        if(used>peak){peak=used;witness=at;}
    }
    *out=(audio_iob_resource_budget){.peak_units=peak,.longest_hold_us=longest,
        .witness_phase_us=witness,.capacity=r->capacity,.unavailable=r->unavailable,
        .fits=(uint8_t)(peak<=r->capacity)};
    return AUDIO_OK;
}

audio_result audio_iob_tx_lease_measure(const audio_iob_service_request *r,
    const audio_iob_service_budget *service,unsigned direction,const audio_iob_tx_lease_policy *p,
    audio_iob_resource_request *scratch,audio_iob_tx_lease_budget *out)
{
    if(!r || !r->wire || !service || !p || !scratch || !out || direction>1 ||
       (p->known&~AUDIO_TX_LEASE_ALL))return AUDIO_E_ARGUMENT;
    if(p->known!=AUDIO_TX_LEASE_ALL)return AUDIO_E_BUSY;
    const audio_iob_wire *w=r->wire;const audio_iob_service_direction *s=&service->direction[direction];
    const audio_iob_service_policy *policy=&r->direction[direction];
    audio_iob_periodic_budget periodic;
    audio_result result=audio_iob_periodic_measure(w,direction?0u:1u,&periodic);
    if(result!=AUDIO_OK)return result;
    if(!w->events || w->events>255 || !w->event_interval || w->event_interval>65535 ||
       w->first_max_time>511 || !r->frame_us[direction] ||
       s->sdus!=periodic.sdus_per_group || s->fragments!=periodic.pdus_per_sdu ||
       s->new_pdus!=periodic.required_new_pdus)return AUDIO_E_DATA;
    uint32_t flush=direction?w->second_flush:w->first_flush;
    if(!flush || !w->group_interval)return AUDIO_E_DATA;
    uint64_t group=(uint64_t)w->group_interval*125u;
    uint64_t last=(uint64_t)(flush-1u)*group+(uint64_t)(w->events-1u)*w->event_interval*125u+
        (direction?(uint64_t)w->first_max_time*125u:0u)+r->frame_us[direction];
    uint64_t release=last+policy->clock_error_us+p->retire_us+p->take_us;
    if(group>UINT32_MAX || release+p->callback_us>UINT32_MAX)return AUDIO_E_UNSUPPORTED;
    memset(scratch,0,sizeof(*scratch));scratch->group_us=(uint32_t)group;
    scratch->capacity=p->native_capacity;scratch->unavailable=p->native_unavailable;scratch->count=s->sdus;
    for(unsigned i=0;i<s->sdus;i++) {
        int64_t acquire=s->sdu[i].ready_earliest_us-(int64_t)policy->clock_error_us;
        if(acquire<-(int64_t)UINT32_MAX || acquire>=(int64_t)release)return AUDIO_E_DATA;
        scratch->lease[i]=(audio_iob_lease){acquire,(int64_t)release,s->fragments};
    }
    /* Small two-pool summaries only; scratch owns the large lease array. */
    audio_iob_tx_lease_budget value;
    result=audio_iob_resource_measure(scratch,&value.native);if(result!=AUDIO_OK)return result;
    for(unsigned i=0;i<s->sdus;i++) {
        scratch->lease[i].units=1;scratch->lease[i].release_us+=(int64_t)p->callback_us;
    }
    scratch->capacity=p->public_capacity;scratch->unavailable=p->public_unavailable;
    result=audio_iob_resource_measure(scratch,&value.public_tx);if(result!=AUDIO_OK)return result;
    *out=value;return AUDIO_OK;
}
