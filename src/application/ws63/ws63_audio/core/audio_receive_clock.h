#ifndef AUDIO_RECEIVE_CLOCK_H
#define AUDIO_RECEIVE_CLOCK_H
#include "ws63_audio.h"
/* One stream, task-owned values only. Offset binds the first completion-based
 * play target to a protocol target; later Host arrival times cannot move it.
 * Conditional radio projections discipline only FUTURE local opportunities.
 * Not a physical clock calibration or verified end-to-end bound. */
typedef struct {
    uint64_t protocol_to_play_us,last_target_us;
    audio_delivery_projection pending;
    uint32_t buffer_us,schedule_epoch,mapping_sequence;
    uint16_t sequence;
    int32_t fraction;
    uint8_t valid;
} audio_receive_clock;
/* Shared strict budget: work plus declared conversion uncertainty must fit
 * BEFORE the absolute play target. Equality is exhausted. Zero inputs are an
 * explicit ideal/local model, not proof. Output unchanged on rejection. */
audio_result audio_receive_response_slack(uint64_t available_us,uint32_t response_us,
    uint32_t clock_error_us,uint64_t *slack_us);
typedef struct {
    uint64_t play_us,admit_before_us,slack_us;
} audio_receive_window;
/* Project a frame onto the EXISTING sequence/cursor axis, even if sink_poll
 * has not caught up yet. Never rebase from arrival or completion. Half-range
 * ambiguous/old sequences refuse; checked arithmetic never wraps local time.
 * Value-only model: no pool/credit reservation, generation or epoch authority.
 * Caller binds those identities atomically. Output unchanged on failure. */
audio_result audio_receive_clock_window(uint16_t next_sequence,uint64_t next_due_us,
    uint16_t sequence,uint32_t period_us,uint64_t now_us,uint32_t response_us,
    uint32_t clock_error_us,audio_receive_window *);
/* Validate v2/v3 before acquiring public storage. v3 requires an established
 * clock and still needs the core's capability/current sequence-axis recheck.
 * Unknown metadata
 * never falls back to arrival+buffer. Outputs/state unchanged on failure. */
audio_result audio_receive_clock_check(const audio_receive_clock *,const audio_rx_info *,uint64_t now_us);
/* First frame/rebuffer only, v2; v3 cannot start or rebase an axis.
 * Target=completion BEFORE + accepted receive
 * budget, so bracket/preemption uncertainty cannot grant extra waiting.
 * Refuse exhausted budget; do not rebase it to the admission clock. */
audio_result audio_receive_clock_begin(audio_receive_clock *,const audio_rx_info *,uint32_t period_us,
    uint64_t now_us,uint64_t *due_us);
/* Interval residual to protocol projection, never to arrival. Keep the same
 * phase offset, even after ignored gaps. No SDU/sample/counter/nonce change. */
audio_result audio_receive_clock_adjust(audio_receive_clock *,uint16_t sequence,
    const audio_delivery_projection *,uint16_t next_sequence,uint32_t period_us,uint64_t now_us,
    uint64_t *next_due_us,int32_t *shift_us);
#endif
