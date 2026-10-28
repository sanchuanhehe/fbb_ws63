#include "audio_radio_time.h"

static audio_result reference_valid(const audio_radio_reference *r,uint32_t generation,uint64_t now)
{
    if(r->generation!=generation) return AUDIO_E_STALE;
    if(!r->sequence || !r->observed_us || r->role>1 || !r->interval_ticks || r->interval_ticks>65535u ||
       r->remote_tick>AUDIO_RADIO_MASK || r->local_tick>AUDIO_RADIO_MASK ||
       r->local_fine_us>=AUDIO_RADIO_TICK_US ||
       (!r->role && (r->remote_tick!=r->local_tick || r->local_fine_us))) return AUDIO_E_DATA;
    if(now<r->observed_us || now-r->observed_us>AUDIO_RADIO_REFERENCE_MAX_AGE_US)
        return AUDIO_E_STALE;
    return AUDIO_OK;
}

audio_result audio_radio_project(const audio_radio_reference *r,uint32_t generation,
    uint64_t now,uint32_t instant,uint32_t delay,audio_radio_instant *out)
{
    if(!r || !out || !generation || instant>AUDIO_RADIO_MASK || delay>0xffffffu)
        return AUDIO_E_ARGUMENT;
    audio_result result=reference_valid(r,generation,now);
    if(result!=AUDIO_OK) return result;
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

/* Signed modular distance is explicitly converted in int64_t: do not rely on
 * implementation-defined unsigned-to-signed narrowing at the30-bit wrap. */
audio_result audio_radio_unproject(const audio_radio_reference *r,uint32_t generation,
    uint64_t now,audio_radio_instant local,audio_radio_instant *out)
{
    if(!r || !out || !generation || local.coarse>AUDIO_RADIO_MASK ||
       local.fine_us>=AUDIO_RADIO_TICK_US) return AUDIO_E_ARGUMENT;
    audio_result result=reference_valid(r,generation,now);
    if(result!=AUDIO_OK) return result;
    uint32_t distance=(local.coarse-r->local_tick)&AUDIO_RADIO_MASK;
    int64_t ticks=distance;
    if(distance>=UINT32_C(0x20000000)) ticks-=(INT64_C(1)<<30);
    int64_t delta=ticks*AUDIO_RADIO_TICK_US+local.fine_us-r->local_fine_us;
    const int64_t limit=(int64_t)AUDIO_RADIO_PROJECTION_MAX_TICKS*AUDIO_RADIO_TICK_US;
    if(delta < -limit || delta > limit) return AUDIO_E_ARGUMENT;
    /* Floor, not truncation toward zero, determines the coarse tick before a
     * reference. A1us negative displacement is previous tick+124us. */
    int64_t coarse=delta/AUDIO_RADIO_TICK_US;
    int64_t fine=delta%AUDIO_RADIO_TICK_US;
    if(fine<0) { fine+=AUDIO_RADIO_TICK_US;--coarse; }
    audio_radio_instant value={
        (uint32_t)((int64_t)r->remote_tick+coarse)&AUDIO_RADIO_MASK,(uint16_t)fine};
    *out=value;return AUDIO_OK;
}
