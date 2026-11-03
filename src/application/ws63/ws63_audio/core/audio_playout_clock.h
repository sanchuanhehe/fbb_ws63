#ifndef AUDIO_PLAYOUT_CLOCK_H
#define AUDIO_PLAYOUT_CLOCK_H
#include "ws63_audio.h"
/* Receiver-local phase follower, NOT a remote-clock calibration. Per stream,
 * serialized task ownership. Reset at stop/loss/rebuffer or time-quality change.
 * No PCM storage, allocation or changes to sequence/sample counts. */
typedef struct {
    uint64_t arrival_us;
    uint16_t sequence;
    int32_t fraction;
    uint8_t valid;
} audio_playout_clock;
/* Only future deadlines may move. Bounds: <=32 sequence steps, <=one-period
 * worker age, plausible arrival spacing, <=half-period phase residual. A phase
 * gain of1/64 and slew <=period/1000 per observation reject instantaneous jumps.
 * Returns OK for an anchor/accepted observation, STALE for ignored observations.
 * Neither result asserts synchronized audio or verified end-to-end latency. */
audio_result audio_playout_adjust(audio_playout_clock *clock,uint16_t sequence,
    uint64_t arrival_us,uint64_t now_us,uint16_t next_sequence,uint32_t period_us,
    uint64_t *next_due_us,int32_t *adjustment_us,audio_playout_reject_reason *reason);
#endif
