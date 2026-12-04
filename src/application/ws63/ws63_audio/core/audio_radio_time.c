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

static inline int32_t coarse_delta(uint32_t target,uint32_t base)
{
    const uint32_t half=(AUDIO_RADIO_MASK+1u)/2u;
    uint32_t wrapped=(target-base)&AUDIO_RADIO_MASK;
    return (int32_t)(wrapped^half)-(int32_t)half;
}

static inline int inverse_distance_valid(int32_t ticks,int32_t fine)
{
    const int32_t limit=(int32_t)AUDIO_RADIO_PROJECTION_MAX_TICKS;
    return ticks>=-limit && (ticks<limit || (ticks==limit && !fine));
}

audio_result audio_radio_unproject(const audio_radio_reference *r,uint32_t generation,
    uint64_t now,audio_radio_instant local,audio_radio_instant *out)
{
    if(!r || !out || !generation || local.coarse>AUDIO_RADIO_MASK ||
       local.fine_us>=AUDIO_RADIO_TICK_US) return AUDIO_E_ARGUMENT;
    audio_result result=reference_valid(r,generation,now);
    if(result!=AUDIO_OK) return result;
    int32_t ticks=coarse_delta(local.coarse,r->local_tick);
    /* A validated G reference has equal ticks and zero fine offset. The
     * distance gate still applies, including at the coarse counter wrap. */
    if(!r->role) {
        if(!inverse_distance_valid(ticks,local.fine_us))return AUDIO_E_ARGUMENT;
        *out=local;
        return AUDIO_OK;
    }
    int32_t fine=(int32_t)local.fine_us-r->local_fine_us;
    /* Fine phases span less than one tick. One borrow gives the floor
     * representation and lets us check the closed range lexicographically. */
    if(fine<0) { fine+=(int32_t)AUDIO_RADIO_TICK_US;--ticks; }
    if(!inverse_distance_valid(ticks,fine))return AUDIO_E_ARGUMENT;
    audio_radio_instant value={
        (r->remote_tick+(uint32_t)ticks)&AUDIO_RADIO_MASK,(uint16_t)fine};
    *out=value;return AUDIO_OK;
}

static int shifted(uint64_t base,int32_t delta,uint64_t *out)
{
    if(delta>=0) {
        if((uint64_t)delta>UINT64_MAX-base)return 0;
        *out=base+(uint64_t)delta;
    } else {
        uint64_t magnitude=(uint64_t)(-delta); /* bounded to1s by caller */
        if(magnitude>base)return 0;
        *out=base-magnitude;
    }
    return 1;
}
audio_result audio_radio_task_project(const audio_radio_task_sample *s,uint32_t generation,
    uint64_t now,audio_radio_instant target,const audio_radio_task_limits *l,audio_radio_task_window *out)
{
    if(!s || !l || !out || !generation || target.coarse>AUDIO_RADIO_MASK || target.fine_us>=125u ||
       !l->max_distance_us || l->max_distance_us>1000000u || l->rate_error_ppm>1000000u ||
       l->association_error_us>0xffffffu || l->read_error_us>0xffffffu)return AUDIO_E_ARGUMENT;
    if(!s->before_us || s->after_us<s->before_us || s->after_us-s->before_us>1000u)return AUDIO_E_DATA;
    if(now<s->after_us || now-s->after_us>AUDIO_RADIO_REFERENCE_MAX_AGE_US)return AUDIO_E_STALE;
    audio_radio_instant mapped;
    audio_result result=audio_radio_unproject(&s->reference,generation,s->after_us,
        (audio_radio_instant){s->local_tick,0},&mapped);
    if(result!=AUDIO_OK)return result;
    if(mapped.coarse!=s->remote.coarse || mapped.fine_us!=s->remote.fine_us)return AUDIO_E_DATA;
    const int32_t limit=(int32_t)AUDIO_RADIO_PROJECTION_MAX_TICKS;
    _Static_assert(AUDIO_RADIO_PROJECTION_MAX_TICKS==1000000u/AUDIO_RADIO_TICK_US,
        "coarse precheck must cover the entire task projection distance");
    int32_t ticks=coarse_delta(target.coarse,mapped.coarse);
    /* One whole tick beyond the limit cannot be recovered by a fine phase
     * difference of at most124us. Keep the exact microsecond check below. */
    if(ticks < -limit || ticks > limit)return AUDIO_E_ARGUMENT;
    int32_t delta=ticks*(int32_t)AUDIO_RADIO_TICK_US+target.fine_us-mapped.fine_us;
    uint32_t magnitude=(uint32_t)(delta<0?-delta:delta);
    if(magnitude>l->max_distance_us)return AUDIO_E_ARGUMENT;
    /* Include the unknown coarse phase in the relative-rate term, round
     * upward, and retain both TCXO endpoints rather than a guessed midpoint. */
    /* Zero is the explicit nominal model, not calibrated perfect clocks.
     * Its expansion is identically zero; nonzero bounds retain ceil64 math. */
    uint64_t rate=l->rate_error_ppm?
        ((uint64_t)(magnitude+125u)*l->rate_error_ppm+999999u)/1000000u:0;
    uint64_t margin=rate+l->association_error_us+l->read_error_us;
    uint64_t low,high;
    if(!shifted(s->before_us,delta,&low) || !shifted(s->after_us,delta,&high) ||
       low<125u+margin || margin>UINT64_MAX-high)return AUDIO_E_DATA;
    audio_radio_task_window value={low-125u-margin,high+margin,delta,(uint32_t)margin};
    *out=value;return AUDIO_OK;
}
