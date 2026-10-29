#include "ws63_audio_periodic.h"
#include <string.h>
static void remember(audio_periodic_rx *r,uint64_t group)
{
    if(!r->have_highest) { r->highest=group;r->completed=1;r->have_highest=1; }
    else if(group>r->highest) {
        uint64_t gap=group-r->highest;
        r->completed=gap>=64?1:(r->completed<<gap)|1;r->highest=group;
    } else if(r->highest-group<64)r->completed|=UINT64_C(1)<<(r->highest-group);
}
static void deliver(audio_periodic_rx *r,audio_periodic_slot *s,audio_rx_status status,uint16_t length)
{
    audio_rx_info info={.sequence=(uint16_t)s->group,.length=length,.status=status,
        .time_quality=AUDIO_TIME_LOCAL};
    remember(r,s->group);s->active=0;--r->stats.used;
    if(status==AUDIO_RX_VALID)++r->stats.delivered;
    /* busy stays set, including while storage is borrowed by the callback. */
    r->callbacks.receive(r->callbacks.user,r->stream,length?s->bytes:NULL,&info);
}
static void expire(audio_periodic_rx *r,uint64_t now)
{
    for(unsigned n=0;n<AUDIO_RX_SLOTS;n++)if(r->slots[n].active && now>=r->slots[n].deadline) {
        ++r->stats.expired;deliver(r,&r->slots[n],AUDIO_RX_LOST,0);
    }
}
audio_result audio_periodic_init(audio_periodic_rx *r,audio_stream_handle stream,
    uint16_t maximum,uint16_t pdu,const audio_callbacks *callbacks)
{
    if(!r || !stream.generation || !stream.id || !maximum || maximum>AUDIO_MAX_SDU ||
       !pdu || pdu>2047 || !callbacks || !callbacks->receive)return AUDIO_E_ARGUMENT;
    if(r->busy)return AUDIO_E_CONTEXT;
    if(r->initialized)return AUDIO_E_BUSY;
    unsigned fragments=((unsigned)maximum+pdu-1u)/pdu;
    if(fragments>AUDIO_PERIODIC_FRAGMENTS)return AUDIO_E_UNSUPPORTED;
    memset(r,0,sizeof(*r));r->stream=stream;r->callbacks=*callbacks;
    r->max_sdu=maximum;r->max_pdu=pdu;r->fragments=(uint8_t)fragments;r->initialized=1;
    return AUDIO_OK;
}
audio_result audio_periodic_push(audio_periodic_rx *r,uint32_t generation,
    uint64_t counter,const uint8_t *pdu,uint16_t length,uint64_t now,uint64_t deadline)
{
    if(!r || (!pdu && length))return AUDIO_E_ARGUMENT;
    if(r->busy)return AUDIO_E_CONTEXT;
    if(!r->initialized)return AUDIO_E_STATE;
    if(generation!=r->stream.generation)return AUDIO_E_STALE;
    unsigned fragment=(unsigned)(counter%r->fragments),offset=fragment*r->max_pdu;
    if(length>r->max_pdu || length>r->max_sdu-offset) { ++r->stats.invalid;return AUDIO_E_DATA; }
    r->busy=1;expire(r,now);
    uint64_t group=counter/r->fragments;audio_result result=AUDIO_OK;
    if(deadline<=now)result=AUDIO_E_TIMEOUT;
    else if(r->have_highest && group<=r->highest && r->highest-group>=64) { ++r->stats.stale;result=AUDIO_E_STALE; }
    else if(r->have_highest && group<=r->highest && (r->completed&(UINT64_C(1)<<(r->highest-group)))) {
        ++r->stats.duplicates;result=AUDIO_E_STALE;
    }
    audio_periodic_slot *slot=NULL,*free_slot=NULL;
    if(result==AUDIO_OK)for(unsigned n=0;n<AUDIO_RX_SLOTS;n++) {
        if(r->slots[n].active && r->slots[n].group==group)slot=&r->slots[n];
        else if(!r->slots[n].active && !free_slot)free_slot=&r->slots[n];
    }
    if(result==AUDIO_OK && !slot) {
        if(!free_slot) { ++r->stats.overflow;result=AUDIO_E_QUEUE_FULL; }
        else {
            slot=free_slot;memset(slot,0,sizeof(*slot));slot->group=group;
            slot->active=1;slot->deadline=deadline;++r->stats.used;
            if(r->stats.used>r->stats.high_water)r->stats.high_water=r->stats.used;
        }
    }
    if(result==AUDIO_OK) {
        uint16_t bit=(uint16_t)(1u<<fragment);
        if(slot->mask&bit) {
            ++r->stats.duplicates;
            if(slot->lengths[fragment]!=length || (length && memcmp(slot->bytes+offset,pdu,length))) {
                ++r->stats.invalid;deliver(r,slot,AUDIO_RX_INVALID,0);result=AUDIO_E_DATA;
            } else result=AUDIO_E_STALE;
        } else {
            if(deadline<slot->deadline)slot->deadline=deadline; /* cannot extend a partial SDU */
            if(length)memcpy(slot->bytes+offset,pdu,length);
            slot->lengths[fragment]=length;slot->mask|=bit;++r->stats.accepted;
            if(slot->mask==(uint16_t)((1u<<r->fragments)-1u)) {
                unsigned total=0;int padding=0,invalid=0;
                for(unsigned n=0;n<r->fragments;n++) {
                    if(padding && slot->lengths[n])invalid=1;
                    total+=slot->lengths[n];
                    if(slot->lengths[n]<r->max_pdu)padding=1;
                }
                if(invalid) { ++r->stats.invalid;deliver(r,slot,AUDIO_RX_INVALID,0);result=AUDIO_E_DATA; }
                else deliver(r,slot,AUDIO_RX_VALID,(uint16_t)total);
            }
        }
    }
    r->busy=0;return result;
}
audio_result audio_periodic_poll(audio_periodic_rx *r,uint64_t now)
{
    if(!r)return AUDIO_E_ARGUMENT;
    if(r->busy)return AUDIO_E_CONTEXT;
    if(!r->initialized)return AUDIO_E_STATE;
    r->busy=1;expire(r,now);r->busy=0;return AUDIO_OK;
}
audio_result audio_periodic_stop(audio_periodic_rx *r)
{
    if(!r)return AUDIO_E_ARGUMENT;
    if(r->busy)return AUDIO_E_CONTEXT;
    if(!r->initialized)return AUDIO_E_STATE;
    for(unsigned n=0;n<AUDIO_RX_SLOTS;n++)if(r->slots[n].active) { ++r->stats.cancelled;r->slots[n].active=0; }
    r->stats.used=0;r->initialized=0;return AUDIO_OK;
}
