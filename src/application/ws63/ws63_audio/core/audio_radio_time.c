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
    /* The guard above proves |delta|<=1s. Use signed32-bit quotient and
     * remainder only AFTER that proof, retaining negative floor and wraps.
     * Avoid two software64-bit divisions on the WS63 task hot path. */
    _Static_assert(AUDIO_RADIO_PROJECTION_MAX_TICKS<=INT32_MAX/AUDIO_RADIO_TICK_US,
        "radio projection bound must fit signed32-bit microseconds");
    int32_t bounded=(int32_t)delta;
    int32_t coarse=bounded/125;
    int32_t fine=bounded%125;
    if(fine<0) { fine+=AUDIO_RADIO_TICK_US;--coarse; }
    audio_radio_instant value={
        (uint32_t)((int64_t)r->remote_tick+coarse)&AUDIO_RADIO_MASK,(uint16_t)fine};
    *out=value;return AUDIO_OK;
}

static int shifted(uint64_t base,int64_t delta,uint64_t *out)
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
/* Private bounded multi-target worker. Inputs are one immutable capture and
 * one now value, never a cache spanning task turns or reference revisions.
 * The caller provides private scratch when more than one output is needed. */
static __attribute__((noinline)) audio_result task_project(const audio_radio_task_sample *s,uint32_t generation,
    uint64_t now,const audio_radio_instant *targets,unsigned count,const audio_radio_task_limits *l,audio_radio_task_window *out)
{
    if(!s || !l || !out || !targets || !count || count>3 || !generation ||
       targets[0].coarse>AUDIO_RADIO_MASK || targets[0].fine_us>=125u ||
       !l->max_distance_us || l->max_distance_us>1000000u || l->rate_error_ppm>1000000u ||
       l->association_error_us>0xffffffu || l->read_error_us>0xffffffu)return AUDIO_E_ARGUMENT;
    if(!s->before_us || s->after_us<s->before_us || s->after_us-s->before_us>1000u)return AUDIO_E_DATA;
    if(now<s->after_us || now-s->after_us>AUDIO_RADIO_REFERENCE_MAX_AGE_US)return AUDIO_E_STALE;
    audio_radio_instant mapped;
    audio_result result=audio_radio_unproject(&s->reference,generation,s->after_us,
        (audio_radio_instant){s->local_tick,0},&mapped);
    if(result!=AUDIO_OK)return result;
    if(mapped.coarse!=s->remote.coarse || mapped.fine_us!=s->remote.fine_us)return AUDIO_E_DATA;
    for(unsigned i=0;i<count;i++) {
        audio_radio_instant target=targets[i];
        if(target.coarse>AUDIO_RADIO_MASK || target.fine_us>=125u)return AUDIO_E_ARGUMENT;
        uint32_t distance=(target.coarse-mapped.coarse)&AUDIO_RADIO_MASK;
        int64_t ticks=distance;if(distance>=UINT32_C(0x20000000))ticks-=(INT64_C(1)<<30);
        int64_t delta=ticks*125+target.fine_us-mapped.fine_us;
        uint64_t magnitude=(uint64_t)(delta<0?-delta:delta);
        if(magnitude>l->max_distance_us)return AUDIO_E_ARGUMENT;
        /* Include the unknown coarse phase in the relative-rate term, round
         * upward, and retain both TCXO endpoints rather than a guessed midpoint. */
        /* Zero is the explicit nominal model, not calibrated perfect clocks.
         * Its expansion is identically zero; nonzero bounds retain ceil64 math. */
        uint64_t rate=l->rate_error_ppm?
            ((magnitude+125u)*l->rate_error_ppm+999999u)/1000000u:0;
        uint64_t margin=rate+l->association_error_us+l->read_error_us;
        uint64_t low,high;
        if(!shifted(s->before_us,delta,&low) || !shifted(s->after_us,delta,&high) ||
           low<125u+margin || margin>UINT64_MAX-high)return AUDIO_E_DATA;
        audio_radio_task_window value={low-125u-margin,high+margin,delta,(uint32_t)margin};
        out[i]=value;
    }
    return AUDIO_OK;
}

audio_result audio_radio_task_project(const audio_radio_task_sample *s,uint32_t generation,
    uint64_t now,audio_radio_instant target,const audio_radio_task_limits *l,audio_radio_task_window *out)
{ return task_project(s,generation,now,&target,1,l,out); }

audio_result audio_radio_task_project3(const audio_radio_task_sample *s,uint32_t generation,
    uint64_t now,const audio_radio_instant targets[3],const audio_radio_task_limits *l,audio_radio_task_window out[3])
{
    if(!out)return AUDIO_E_ARGUMENT;
    audio_radio_task_window scratch[3];
    audio_result r=task_project(s,generation,now,targets,3,l,scratch);
    /* All-or-nothing, including a failing second or third target. No caller
     * can publish a partially projected collection window. */
    if(r==AUDIO_OK)for(unsigned i=0;i<3;i++)out[i]=scratch[i];
    return r;
}
