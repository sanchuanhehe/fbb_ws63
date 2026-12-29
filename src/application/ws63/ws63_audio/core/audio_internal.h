#ifndef AUDIO_INTERNAL_H
#define AUDIO_INTERNAL_H
#include "audio_zero_trace.h"
#include "ws63_audio_backend.h"
#include "audio_playout_clock.h"
#include "audio_receive_clock.h"

/* Private source-to-Host handoff, NOT a wire SDU/PDU number or air result.
 * Copied with PCM under the same core lock before the submission wake. */
#define AUDIO_TX_SOURCE_VERSION 1u
typedef struct {
    uint64_t scheduled_us,entered_us,submit_us;
    uint32_t version,owner,lease,index;
} audio_tx_source_stamp;
_Static_assert(sizeof(audio_tx_source_stamp)==40,"bounded metadata in the existing TX slot");
typedef struct {
    uint8_t state; /* 0 free, 1 queued, 2 native in-flight, 3 completion pending */
    uint8_t next_queued; /* index + 1, only for state 1 */
    uint32_t ticket, generation;
    uint64_t deadline_us,submitted_us,generated_us;
    audio_result result;
    audio_tx_source_stamp source;
    uint8_t data[AUDIO_MAX_SDU];
} audio_tx_slot;
typedef struct {
    uint8_t state; /* 0 free, 1 formal callback pending, 2 delivered */
    uint8_t stop_tail; /* member of this STOP's committed formal-callback tail */
    uint8_t stop_outcome,stop_reason,stop_due_valid; /* metadata, not another queue */
    uint64_t stop_decision_us,stop_due_us;
    uint64_t arrival_us;
    audio_rx_info info;
    uint8_t data[AUDIO_MAX_SDU];
} audio_rx_slot;

#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_TASK_DISPATCH) && !defined(WS63_AUDIO_PCM_CORE_SCAN)
_Static_assert(AUDIO_RX_SLOTS<=16u,"bounded RX bitmap");
#define AUDIO_RX_PENDING_MASK ((1u<<AUDIO_RX_SLOTS)-1u)
#endif

struct audio_context {
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
    audio_zero_trace zero_trace;
#endif
    audio_backend backend;
    audio_callbacks callbacks;
    audio_pcm_format format, pending_format;
    audio_stats stats;
    audio_state state;
    audio_sync_state sync;
    uint32_t generation, token, ticket;
    uint32_t source_serial; /* boot/context lifetime; rearm must not reset it */
    uint32_t source_borrows; /* executing source attempts,not TX/native credit */
    uint8_t pending, dispatched, completed, polling, have_playout, have_highest;
    uint8_t radio_lost,sync_notice_loss,sync_notice_restore,rebuffering,rebuffer_ready;
    audio_operation operation;
    audio_result completion,backend_fault;
    uint64_t operation_deadline, next_playout, last_rx_us, streaming_since;
    audio_stop_record last_stop;
    audio_stop_status stop_status;
    audio_stop_failure stop_failure;
    audio_core_fault_observation first_core_fault;
    uint64_t previous_sink_us;
    uint8_t rx_borrowed,sink_borrowed,stop_trace_fault; /* slot index+1 / trace fault */
    uint8_t tx_head,tx_tail; /* pending handoffs in acceptance order, index + 1 */
#ifdef AUDIO_RX_PENDING_MASK
    uint16_t rx_pending; /* bit i iff rx[i].state==1, including a callback borrow */
#endif
    uint64_t poll_time;
    uint64_t rebuffer_due;
    uint16_t rebuffer_sequence;
    uint16_t next_sequence, highest_sequence;
    audio_playout_clock playout_clock;
    audio_receive_clock receive_clock;
    uint64_t playout_observed_us;
    uint16_t playout_observed_sequence;
    uint8_t playout_observed,playout_observed_local;
    uint8_t playout_sample_mask;
    audio_playout_reject_sample playout_samples[AUDIO_PLAYOUT_REJECT_COUNT];
    audio_tx_slot tx[AUDIO_TX_SLOTS];
    audio_rx_slot rx[AUDIO_RX_SLOTS];
};
/* Owned by the platform/static singleton or host-test fixture. Not public ABI. */
audio_result audio_core_init(audio_context *ctx, const audio_backend *backend,
                              const audio_callbacks *callbacks);
struct audio_pcm_source;
/* Same public copy/credit/state/deadline implementation. Revalidate the
 * claimed lease under the copy lock. The producer object is borrowed for
 * this call alone, while its source attempt holds it alive. */
audio_result audio_submit_source_before(audio_context *,audio_stream_handle,const void *,uint16_t,
    uint64_t generated,uint64_t deadline,const struct audio_pcm_source *,
    const audio_tx_source_stamp *,uint32_t *ticket);
/* Task-only, outside the core lock. Borrowed native/public copies are not
 * retired by this read. Output unchanged on failure, including untagged SDUs. */
audio_result audio_backend_tx_source_stamp(audio_context *,uint32_t generation,uint32_t ticket,
    audio_tx_source_stamp *);
/* Shared derived state for the full poll and task-drain readiness query.
 * Caller holds the core lock; this is not a clock calibration or event. */
static inline audio_sync_state audio_rx_sync_at(const audio_context *c,uint64_t t)
{
    return c->radio_lost?AUDIO_SYNC_LOST:c->rebuffering?AUDIO_SYNC_NONE:
        t>=c->last_rx_us && t-c->last_rx_us>=100000?AUDIO_SYNC_STARVED:
        c->have_playout?AUDIO_SYNC_LOCKED:AUDIO_SYNC_NONE;
}
#endif
