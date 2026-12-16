#ifndef WS63_AUDIO_H
#define WS63_AUDIO_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Internal storage ABI: every component TU must use the same build selection.
 * Enlarging fixed pools does not advertise/accept additional PCM formats. */
#ifdef WS63_AUDIO_PCM_1440_POOL
#if WS63_AUDIO_PCM_1440_POOL != 1
#error "WS63_AUDIO_PCM_1440_POOL must be explicitly1 or absent"
#endif
#define AUDIO_MAX_SDU 1440u
#define AUDIO_POOL_PROFILE "pcm_pool_max_sdu=1440"
#else
#define AUDIO_MAX_SDU 640u
#define AUDIO_POOL_PROFILE "pcm_pool_max_sdu=640"
#endif
#ifdef WS63_AUDIO_PCM_1440_SESSION
#if WS63_AUDIO_PCM_1440_SESSION != 1 || !defined(WS63_AUDIO_PCM_1440_POOL) || !defined(WS63_AUDIO_PCM_PSK4M) || !defined(WS63_AUDIO_PCM_SECURE)
#error "1440B session requires explicit1440B storage and secure PSK4M"
#endif
#define AUDIO_PCM_CAP_PROFILE "pcm1440-experimental"
#else
#define AUDIO_PCM_CAP_PROFILE "unchanged"
#endif
#define AUDIO_RX_SLOTS 12u
#define AUDIO_TX_SLOTS 8u

typedef enum {
    AUDIO_OK = 0, AUDIO_E_ARGUMENT = -1, AUDIO_E_UNSUPPORTED = -2,
    AUDIO_E_STATE = -3, AUDIO_E_BUSY = -4, AUDIO_E_NO_CREDIT = -5,
    AUDIO_E_QUEUE_FULL = -6, AUDIO_E_STALE = -7, AUDIO_E_TIMEOUT = -8,
    AUDIO_E_CANCELLED = -9, AUDIO_E_SECURITY = -10, AUDIO_E_DATA = -11,
    AUDIO_E_CONTEXT = -12, AUDIO_E_RESOURCE = -13,
    /* TX buffer is no longer borrowed, but backend cannot certify air outcome.
     * Neither success nor deadline expiry; never proof of peer delivery. */
    AUDIO_E_TX_UNCONFIRMED = -14,
    /* Local radio/task clock capture exhausted its acquisition budget before
     * native SDU acceptance. Not SDU expiry or an air result; no retry implied. */
    AUDIO_E_CLOCK_SAMPLE = -15
} audio_result;

typedef enum {
    AUDIO_DISCONNECTED, AUDIO_DISCOVERED, AUDIO_CONFIGURED, AUDIO_READY,
    AUDIO_STREAMING, AUDIO_STOPPING, AUDIO_RECOVERING, AUDIO_FAULTED
} audio_state;

typedef enum {
    AUDIO_DISCOVER, AUDIO_CONFIGURE, AUDIO_ENABLE, AUDIO_START,
    AUDIO_STOP, AUDIO_RELEASE
} audio_operation;

/* Receiver-local policy, never encoded in standard STOP. DRAIN closes new
 * submissions/RX callbacks immediately, then consumes only already committed
 * formal callback copies on their existing absolute axis. It does not agree
 * a final SDU with the peer. CANCEL is for preemption/explicit immediate stop;
 * backend fault/disconnect always overrides DRAIN with immediate cancellation. */
typedef enum { AUDIO_STOP_DRAIN, AUDIO_STOP_CANCEL } audio_stop_policy;
typedef enum { AUDIO_STOP_TAIL_IDLE, AUDIO_STOPPING_DRAIN, AUDIO_STOP_TAIL_DONE } audio_stop_phase;
#define AUDIO_STOP_STATUS_VERSION 1u
#define AUDIO_STOP_DRAIN_LIMIT_US 100000u
typedef struct {
    uint64_t accepted_us,drain_deadline_us,tx_retired_us,tail_done_us;
    uint64_t last_consume_us,last_consume_due_us,consume_tardiness_max_us;
    /* Last STOP only. START and explicit RELEASE timestamps describe that
     * retained channel. Successful replacement or Host rearm ends the
     * association without fabricating a RELEASE completion. */
    uint64_t completed_us,restarted_us,released_us;
    uint32_t generation,token,eligible,consumed,cancel_before,cancel_after,expired;
    audio_result tail_result;
    uint8_t version,policy,phase,native_quiet,channel_associated,clock_valid;
} audio_stop_status;

typedef enum { AUDIO_TIME_LOCAL, AUDIO_TIME_CALIBRATED } audio_time_quality;
typedef enum { AUDIO_RX_VALID, AUDIO_RX_INVALID, AUDIO_RX_LOST } audio_rx_status;
/* Local evidence, not air/Controller status. UNKNOWN includes legacy reports.
 * INCOMPLETE does not locate the missing fragment on the radio or Host path. */
typedef enum {
    AUDIO_DELIVERY_UNKNOWN, AUDIO_DELIVERY_VALID, AUDIO_DELIVERY_CONTENT_INVALID,
    AUDIO_DELIVERY_INCOMPLETE, AUDIO_DELIVERY_HOST_LATE, AUDIO_DELIVERY_REASON_COUNT
} audio_delivery_reason;
#define AUDIO_RX_DELIVERY_VERSION 1u
#define AUDIO_RX_RECEIVE_BUDGET_VERSION 2u
/* Explicit local retained-complete experiment. Content validity and protocol
 * timeliness are independent: reason stays HOST_LATE, old cutoff unchanged. */
#define AUDIO_RX_LATE_COMPLETE_VERSION 3u
enum { AUDIO_DELIVERY_NO_PROJECTION=0,AUDIO_DELIVERY_CONDITIONAL_PROJECTION=1 };
typedef struct {
    /* kind0 unavailable; kind1 offset-only conditional projection, NEVER a
     * verified physical clock bound. Protocol target is a30bit125us tick and
     * fine0..124us in the accepted G clock, distinct from both local endpoints. */
    uint64_t earliest_us,latest_us;
    uint32_t protocol_tick,mapping_sequence,schedule_epoch;
    uint16_t protocol_fine_us;
    uint8_t kind;
} audio_delivery_projection;
typedef struct {
    /* Receiver monotonic-us execution target and local cutoff, NOT exact r1,
     * source generation, actual application entry or a physical error bound.
     * observed_us is the clock read BEFORE the periodic dispatch decision. */
    uint64_t target_us,deadline_us,observed_us;
    audio_delivery_projection projection;
    uint8_t version,reason,assembly_status;
    /* v2/v3: last-fragment append/validation is bracketed by real local
     * clock reads. This is software SDU completion, not RF arrival. */
    uint8_t completion_valid;
    uint64_t complete_before_us,complete_after_us;
    uint32_t receive_buffer_us;
    /* v3 only, same receiver monotonic domain. The CURRENT absolute sequence
     * target must still equal play_us at ingress/dispatch. Declared response
     * and clock budgets are not WCET/calibration. No arrival-based extension. */
    struct { uint64_t play_us;uint32_t response_us,clock_error_us; } playout;
} audio_rx_delivery;
typedef enum { AUDIO_SYNC_NONE, AUDIO_SYNC_LOCKED, AUDIO_SYNC_STARVED, AUDIO_SYNC_LOST } audio_sync_state;
typedef enum { AUDIO_EVENT_COMPLETE, AUDIO_EVENT_FAILED, AUDIO_EVENT_SYNC, AUDIO_EVENT_FAULT } audio_event_type;

typedef struct {
    uint32_t sample_rate_hz;
    uint32_t interval_us;
    uint16_t sdu_bytes;
    uint8_t bits, channels, signed_samples, little_endian;
} audio_pcm_format;

typedef struct {
    uint16_t max_sdu;
    uint32_t interval_us, transport_deadline_us, buffer_us;
    uint8_t retransmissions;
} audio_qos;

/* The id identifies a local direction, never a Controller address/handle. */
typedef struct { uint32_t generation; uint16_t id; } audio_stream_handle;

typedef struct {
    uint16_t sequence, length;
    audio_rx_status status;
    audio_time_quality time_quality;
    /* Source-generation instant mapped into the LOCAL monotonic domain.
     * Meaningful only with CALIBRATED and a conservative conversion error. */
    uint64_t reference_us;
    uint32_t time_error_us;
    /* version0: unavailable. version1: all three local stamps valid, with
     * primary reason and the assembly status before the dispatch cutoff.
     * This metadata never changes source reference/time_quality semantics. */
    audio_rx_delivery delivery;
} audio_rx_info;

typedef struct {
    audio_event_type type;
    /* COMPLETE/FAILED identify a requested operation. For FAULT with no
     * pending request, AUDIO_STOP is the legacy notification fallback; it
     * does not prove a STOP request, STOP deadline or normal channel stop. */
    audio_operation operation;
    audio_result result;
    audio_state state;
    audio_sync_state sync;
    uint32_t generation;
} audio_event;

/* Local phase-observer rejection categories, not wire/Controller status. */
typedef enum {
    AUDIO_PLAYOUT_AGE, AUDIO_PLAYOUT_ORDER, AUDIO_PLAYOUT_GAP,
    AUDIO_PLAYOUT_SPACING, AUDIO_PLAYOUT_CURSOR, AUDIO_PLAYOUT_PHASE,
    AUDIO_PLAYOUT_BOUNDS, AUDIO_PLAYOUT_ARGUMENT, AUDIO_PLAYOUT_REJECT_COUNT
} audio_playout_reject_reason;

typedef struct {
    uint64_t submitted, tx_completed, tx_failed, tx_cancelled, tx_expired;
    uint64_t tx_unconfirmed;
    /* Admission->first backend attempt on the local clock, excluding copies
     * cancelled/expired before dispatch. Not native acceptance or radio time. */
    uint64_t tx_dispatch_samples,tx_dispatch_invalid,tx_dispatch_sum_us,tx_dispatch_max_us;
    uint64_t rx_accepted, rx_delivered, rx_bytes, rx_invalid, rx_late;
    uint64_t rx_duplicate, rx_reordered, rx_overflow, stale_events;
    uint64_t consumed, zero_filled, consumer_skipped, callback_in_isr;
    /* over_deadline counts copies refused at consumption because the calibrated
     * age upper bound OR local residence exceeds 100ms. Local time alone never
     * increments verified or proves that remaining frames meet E2E latency. */
    uint64_t latency_verified, latency_unverified, latency_over_deadline;
    uint64_t latency_upper_max_us, local_residence_max_us;
    /* Local playout phase follower observations/slew, not clock calibration. */
    uint64_t playout_observations,playout_ignored,playout_advance_us,playout_delay_us;
    uint64_t playout_reject[AUDIO_PLAYOUT_REJECT_COUNT];
    uint64_t rx_cancelled; /* Owned copies discarded on stop, rejected START or fault. */
    /* Valid-argument ingress attempts and mutually exclusive rejection reasons.
     * Separate from legacy rx_late, which also counts owned copy expiry. */
    uint64_t rx_ingress,rx_reject_state,rx_reject_stale,rx_reject_invalid;
    /* Partition nonvalid reports rejected by the public ingress validity gate.
     * They are NOT formal valid application delivery or air-loss counts. */
    uint64_t rx_delivery_rejected[AUDIO_DELIVERY_REASON_COUNT];
    uint64_t receive_budget_anchors,receive_budget_invalid,receive_budget_expired;
    /* v3 local policy observations; accepted is an owned copy, dispatched a
     * formal callback. Neither proves protocol timing or digital consumption. */
    uint64_t late_complete_accepted,late_complete_dispatched;
    uint64_t late_complete_expired,late_complete_refused_before,late_complete_budget_before;
    /* Owned v3 copy retirement. Selection is not a callback or content/timing
     * guarantee; returned counts only a real consumer callback returning. */
    uint64_t late_complete_sink_selected,late_complete_sink_returned;
    uint64_t late_complete_cancel_before,late_complete_cancel_after;
    uint64_t late_complete_expire_before,late_complete_expire_after;
    uint64_t receive_bracket_max_us,receive_dispatch_wait_max_us;
    uint64_t receive_clock_observations,receive_clock_ignored,receive_clock_advance_us,receive_clock_delay_us;
    uint64_t receive_cache_samples,receive_cache_min_us,receive_cache_max_us,receive_cache_over_target;
    uint64_t consume_tardiness_max_us;
    /* v1 decision-time counters above remain unchanged. These v2 local
     * observations end AFTER the digital consume callback returns; missing
     * callbacks or backwards clocks never count as observed consumption. */
    uint64_t consume_return_samples,consume_return_invalid;
    uint64_t consume_return_cache_min_us,consume_return_cache_max_us,consume_return_over_target;
    uint64_t consume_return_tardiness_max_us,consume_callback_max_us;
    uint64_t rx_reject_late,rx_reject_duplicate,rx_reject_full;
    /* Partition rx_reject_state in gate order: backend fault, radio loss,
     * STOPPING, READY without accepted START, then other inactive states.
     * Observation only; a stop rejection must never reopen admission. */
    uint64_t rx_state_fault,rx_state_radio_lost,rx_state_stopping,rx_state_ready,rx_state_other;
    /* Owned copies retired before/after formal receive callback, respectively.
     * Cancellation is not delivery/consumption; expiry is not ingress rejection. */
    uint64_t rx_cancel_before,rx_cancel_after,rx_expire_before,rx_expire_after;
#ifdef WS63_AUDIO_PCM_RX_TASK_DISPATCH
    /* Core-lifetime task-only dispatch observations, not radio or sink time.
     * Calls partition into runs/busy/state/stale/context/errors. */
    uint64_t rx_task_calls,rx_task_runs,rx_task_delivered,rx_task_busy,rx_task_state;
    uint64_t rx_task_stale,rx_task_context,rx_task_errors,rx_task_max_us;
    uint32_t rx_task_first_generation,rx_task_last_generation;
#endif
    uint32_t tx_used, rx_used, tx_high_water, rx_high_water, credits;
} audio_stats;

typedef struct audio_context audio_context;
typedef struct {
    void (*event)(void *user, const audio_event *event);
    /* Borrowed PCM remains valid ONLY until callback returns. No ISR callbacks. */
    void (*receive)(void *user, audio_stream_handle stream, const uint8_t *pcm,
                    const audio_rx_info *info);
    /* Task-only retirement notification: credit and owned copy are reusable.
     * AUDIO_OK is backend-certified TX completion, not peer application RX.
     * TX_UNCONFIRMED means safe retirement with unknown air outcome; callers
     * must not treat it as success, TIMEOUT, or permission for a late retry.
     * CLOCK_SAMPLE is local pre-native admission failure, counted in tx_failed,
     * not tx_expired. Its copy/credit can be reclaimed because no native
     * reference was accepted, not because a transmission completed. */
    void (*sent)(void *user, audio_stream_handle stream, uint32_t ticket, audio_result result);
    /* missing=1 means synthesized zero samples, never successful reception. */
    void (*consume)(void *user, const uint8_t *pcm, uint16_t length,
                    uint16_t sequence, uint64_t due_us, int missing);
    void *user;
} audio_callbacks;

/* Thread-safe, nonblocking admission. Completion is asynchronous, emitted by
 * the single audio worker. Requests are not protocol-success indications.
 * STOP may be requested in a callback; poll/wait/reinitialization may not.
 * CONFIGURE from READY replaces the old channel: success invalidates its
 * stream handles. It has a fixed3s outer deadline (retirement<=2s, configure
 * <=1s); backend support/admission remains required. STOP/RELEASE allow2s.
 * Unsupported configuration leaves the old format unchanged; a failure after
 * destructive replacement begins may fault and require safe teardown. */
audio_result audio_request(audio_context *ctx, audio_operation op, const audio_pcm_format *format);
/* audio_request(STOP) selects DRAIN. No new protocol fields or path removal.
 * The local drain bound is100ms, inside the existing2s native STOP bound.
 * A drain timeout is reported independently in status.tail_result; after safe
 * native retirement STOP can still reach READY, with failed/cancelled tail.
 * It never certifies that every tail frame was consumed. Faults retain the
 * normal FAULTED/resource-ownership contract. CANCEL during pending STOP
 * coalesces into that operation (one completion, unchanged identity/deadlines)
 * and cancels at the next worker boundary after active borrows return. */
audio_result audio_request_stop(audio_context *ctx,audio_stop_policy policy);
audio_result audio_get_stop_status(audio_context *ctx,audio_stop_status *out);
/* Dispatch follows ticket order, skipping expired or cancelled copies.
 * A submit from a sent callback is eligible on a later TX pass. Retirement
 * callbacks follow observed completions and may arrive in a different order. */
audio_result audio_submit(audio_context *ctx, audio_stream_handle stream,
                          const void *pcm, uint16_t length, uint64_t generated_us,
                          uint32_t *ticket);
audio_result audio_get_streams(audio_context *ctx, audio_stream_handle *tx, audio_stream_handle *rx);
audio_state audio_get_state(audio_context *ctx);
uint16_t audio_pool_capacity(void); /* Compiled storage only, not capability. */
void audio_get_stats(audio_context *ctx, audio_stats *stats);
audio_pcm_format audio_pcm_16k(uint32_t interval_us);
/* Build-selected preferred format; never an arbitrary capability query. */
audio_pcm_format audio_pcm_default_format(void);
/* Deployed PCM engine subset, not the full wire codec's representations. */
audio_result audio_pcm_validate(const audio_pcm_format *format);

/* T/XS 30003-2025 §11.1 codec-specific TLVs only, NOT a complete SSAP PDU.
 * Capability and configuration encodings are different. Codec id is 0 (PCM).
 * Configuration/check-peer can represent16/48kHz signed LE16/24/32 with one
 * None-Location channel or two M+030/M-030 channels (lane0/lane1 respectively).
 * Exact integral SDU duration is derived from length; no in-SDU timestamp.
 * This does NOT advertise/enable those modes: validate(), local capability
 * encoding, platform CONFIGURE admission, memory and radio remain separate. */
audio_result audio_pcm_encode_capability(uint8_t *out, size_t capacity, size_t *length);
audio_result audio_pcm_encode_config(const audio_pcm_format *format, uint8_t *out,
                                     size_t capacity, size_t *length);
audio_result audio_pcm_decode_config(const uint8_t *tlv, size_t length, audio_pcm_format *format);
audio_result audio_pcm_check_peer(const uint8_t *tlv, size_t length, const audio_pcm_format *format);

typedef enum { AUDIO_PCM_ZERO, AUDIO_PCM_RAMP, AUDIO_PCM_RANDOM, AUDIO_PCM_SINE } audio_pcm_pattern;
/* Compact signed LE integer layout, independent of advertised codec/radio
 * capabilities and AUDIO_MAX_SDU. Supports16/24/32bits, one/two interleaved
 * channels; never includes32bit DMA padding for24bit PCM. Exact integral
 * sample count and sdu_bytes are required. Measurement is not CONFIGURE. */
typedef struct {
    uint32_t samples_per_channel;
    uint16_t frame_bytes;
    uint8_t sample_bytes,channels;
} audio_pcm_layout;
audio_result audio_pcm_measure_layout(const audio_pcm_format *,audio_pcm_layout *);
/* first_sample is per-channel sample time; scalar word index is
 * first_sample*channels+channel. Refuse counter overflow before writing.
 * All inputs/output must not overlap. Failure leaves the destination intact.
 * audio_pcm_validate and emitted local capabilities remain the deployed subset. */
audio_result audio_pcm_generate_frame(const audio_pcm_format *,audio_pcm_pattern,
    uint32_t seed,uint64_t first_sample,uint8_t *out,size_t capacity);
/* No frame-sized scratch/copy. Content mismatch reports its first byte and
 * AUDIO_E_DATA; success reports SIZE_MAX. Other failures leave index intact.
 * Digital pattern verification only, not transport CRC or callback proof. */
audio_result audio_pcm_verify_frame(const audio_pcm_format *,audio_pcm_pattern,
    uint32_t seed,uint64_t first_sample,const uint8_t *pcm,size_t length,size_t *first_mismatch);
/* Stateless indexed samples: reproducible across losses/role exchange. Seed is
 * out-of-band test configuration, never a private header in the PCM SDU. */
audio_result audio_pcm_generate(audio_pcm_pattern pattern, uint32_t seed, uint64_t first_sample,
                               uint8_t *out, size_t bytes);

#ifdef __cplusplus
}
#endif
#endif
