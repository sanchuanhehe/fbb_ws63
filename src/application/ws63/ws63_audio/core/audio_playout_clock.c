#include "audio_playout_clock.h"
#include "audio_receive_cache_profile.h"

static audio_result ignored(audio_playout_reject_reason *out,audio_playout_reject_reason reason)
{ if(out)*out=reason;return AUDIO_E_STALE; }

audio_result audio_playout_adjust(audio_playout_clock *c,uint16_t seq,
    uint64_t arrival,uint64_t now,uint16_t next_seq,uint32_t period,
    uint64_t *due,int32_t *shift,audio_playout_reject_reason *reason)
{
    if(reason)*reason=AUDIO_PLAYOUT_ARGUMENT;
    if(!c || !due || !shift || (period!=10000 && period!=20000))return AUDIO_E_ARGUMENT;
    if(reason)*reason=AUDIO_PLAYOUT_REJECT_COUNT;
    *shift=0;
    if(now<arrival || now-arrival>period || arrival>UINT64_MAX-AUDIO_RECEIVE_CACHE_US)return ignored(reason,AUDIO_PLAYOUT_AGE);
    if(!c->valid) {
        *c=(audio_playout_clock){.arrival_us=arrival,.sequence=seq,.valid=1};return AUDIO_OK;
    }
    uint16_t steps=(uint16_t)(seq-c->sequence);
    if(!steps || steps>=32768u || arrival<=c->arrival_us)return ignored(reason,AUDIO_PLAYOUT_ORDER);
    if(steps>32 || arrival-c->arrival_us>1000000u) {
        /* A discontinuity cannot reuse the old phase residual. Re-anchor only;
         * media/radio watchdogs separately determine whether recovery is needed. */
        *c=(audio_playout_clock){.arrival_us=arrival,.sequence=seq,.valid=1};return ignored(reason,AUDIO_PLAYOUT_GAP);
    }
    uint64_t expected=(uint64_t)steps*period,actual=arrival-c->arrival_us;
    uint64_t spacing_error=actual>expected?actual-expected:expected-actual;
    if(spacing_error>period/2u+expected/100u)return ignored(reason,AUDIO_PLAYOUT_SPACING);
    uint16_t ahead=(uint16_t)(seq-next_seq);
    if(ahead>32 || *due<=now || *due>UINT64_MAX-(uint64_t)ahead*period)return ignored(reason,AUDIO_PLAYOUT_CURSOR);
    uint64_t prediction=*due+(uint64_t)ahead*period,target=arrival+AUDIO_RECEIVE_CACHE_US;
    uint64_t magnitude=target>prediction?target-prediction:prediction-target;
    if(magnitude>period/2u)return ignored(reason,AUDIO_PLAYOUT_PHASE);
    int32_t error=(int32_t)magnitude;if(target<prediction)error=-error;
    int32_t total=error+c->fraction,step=total/64,limit=(int32_t)(period/1000u);
    int32_t fraction=total%64;
    if(step>limit) { step=limit;fraction=0; }
    if(step< -limit) { step=-limit;fraction=0; }
    if((step<0 && (uint32_t)(-step)>=*due-now) ||
       (step>0 && *due>UINT64_MAX-(uint32_t)step))return ignored(reason,AUDIO_PLAYOUT_BOUNDS);
    *due=step<0?*due-(uint32_t)(-step):*due+(uint32_t)step;
    c->arrival_us=arrival;c->sequence=seq;c->fraction=fraction;*shift=step;return AUDIO_OK;
}
