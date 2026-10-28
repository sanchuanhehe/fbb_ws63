#include "audio_radio_time.h"

audio_result audio_radio_project(const audio_radio_reference *r,uint32_t generation,
    uint64_t now,uint32_t instant,uint32_t delay,audio_radio_instant *out)
{
    if(!r || !out || !generation || instant>AUDIO_RADIO_MASK || delay>0xffffffu)
        return AUDIO_E_ARGUMENT;
    if(r->generation!=generation) return AUDIO_E_STALE;
    if(!r->sequence || !r->observed_us || r->role>1 || !r->interval_ticks || r->interval_ticks>65535u ||
       r->remote_tick>AUDIO_RADIO_MASK || r->local_tick>AUDIO_RADIO_MASK ||
       r->local_fine_us>=AUDIO_RADIO_TICK_US ||
       (!r->role && (r->remote_tick!=r->local_tick || r->local_fine_us))) return AUDIO_E_DATA;
    if(now<r->observed_us || now-r->observed_us>AUDIO_RADIO_REFERENCE_MAX_AGE_US)
        return AUDIO_E_STALE;
    uint32_t lead=(instant-r->remote_tick)&AUDIO_RADIO_MASK;
    if(!lead || lead>AUDIO_RADIO_PROJECTION_MAX_TICKS ||
       (uint64_t)lead*AUDIO_RADIO_TICK_US+delay>
       (uint64_t)AUDIO_RADIO_PROJECTION_MAX_TICKS*AUDIO_RADIO_TICK_US) return AUDIO_E_ARGUMENT;
    uint32_t fine=r->local_fine_us+delay;
    audio_radio_instant value={
        (r->local_tick+lead+fine/AUDIO_RADIO_TICK_US)&AUDIO_RADIO_MASK,
        (uint16_t)(fine%AUDIO_RADIO_TICK_US)};
    *out=value;return AUDIO_OK;
}
