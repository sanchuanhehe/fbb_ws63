#include "ws63_audio_media.h"
#include <string.h>

void audio_reassembly_reset(audio_reassembly *a, uint32_t generation)
{
    if (!a) { return; }
    memset(a,0,sizeof(*a)); a->generation=generation;
}
int audio_reassembly_expire(audio_reassembly *a, uint64_t now)
{
    if (a && a->active && now>=a->deadline_us) { a->active=0; a->used=0; return 1; }
    return 0;
}
audio_result audio_reassembly_push(audio_reassembly *a, uint32_t gen, audio_fragment f,
                                   uint16_t seq, uint16_t total, const uint8_t *bytes,
                                   uint16_t length, uint64_t now, uint64_t deadline,
                                   const uint8_t **sdu, uint16_t *sdu_length)
{
    if (!a || !bytes || !length || !sdu || !sdu_length || f>AUDIO_FRAGMENT_LAST || f<AUDIO_FRAGMENT_COMPLETE) {
        return AUDIO_E_ARGUMENT;
    }
    *sdu=NULL; *sdu_length=0;
    if (gen!=a->generation) { return AUDIO_E_STALE; }
    (void)audio_reassembly_expire(a,now);
    if (f==AUDIO_FRAGMENT_COMPLETE || f==AUDIO_FRAGMENT_FIRST) {
        /* A new SDU cancels any incomplete predecessor, never concatenates it. */
        a->active=0; a->used=0;
        if (deadline<=now) { return AUDIO_E_TIMEOUT; }
        if (!total || total>AUDIO_MAX_SDU || length>total ||
            (f==AUDIO_FRAGMENT_COMPLETE && length!=total) ||
            (f==AUDIO_FRAGMENT_FIRST && length==total)) { return AUDIO_E_DATA; }
        a->expected=total; a->sequence=seq; a->deadline_us=deadline;
    } else {
        if (!a->active) { return AUDIO_E_STATE; }
        /* The dispatch layer supplies the first fragment's sequence/total.
         * A stream switch or unexpected metadata discards the WHOLE SDU. */
        if (seq!=a->sequence || total!=a->expected || length>a->expected-a->used ||
            (f==AUDIO_FRAGMENT_MIDDLE && length==a->expected-a->used) ||
            (f==AUDIO_FRAGMENT_LAST && length!=a->expected-a->used)) {
            a->active=0; a->used=0; return AUDIO_E_DATA;
        }
    }
    memcpy(a->bytes+a->used,bytes,length); a->used=(uint16_t)(a->used+length);
    a->active=f==AUDIO_FRAGMENT_FIRST || f==AUDIO_FRAGMENT_MIDDLE;
    if (!a->active) { *sdu=a->bytes; *sdu_length=a->used; }
    return AUDIO_OK;
}

audio_result audio_clock_calibrate(audio_clock_map *m, uint32_t remote, uint64_t local,
                                    int32_t rate, uint32_t error, uint32_t rate_error, uint32_t horizon)
{
    if (!m || rate < -1000 || rate > 1000 || rate_error>1000 || error>=100000 ||
        !horizon || horizon>10000000 || local>UINT64_MAX-11000000) { return AUDIO_E_ARGUMENT; }
    *m=(audio_clock_map){local,remote,error,rate_error,horizon,rate,1};
    return AUDIO_OK;
}
audio_result audio_clock_convert(const audio_clock_map *m, uint32_t remote,
                                  uint64_t *local, uint32_t *error)
{
    if (!m || !local || !error || !m->valid) { return AUDIO_E_ARGUMENT; }
    uint32_t delta=remote-m->remote_anchor_us;
    if (delta>m->horizon_us) { return AUDIO_E_TIMEOUT; }
    int64_t correction=(int64_t)delta*m->rate_ppm/1000000;
    *local=m->local_anchor_us+(uint64_t)((int64_t)delta+correction);
    /* Include one microsecond rounding error, grow uncertainty conservatively. */
    *error=m->error_us+1+(uint32_t)(((uint64_t)delta*m->rate_error_ppm+999999)/1000000);
    return AUDIO_OK;
}
