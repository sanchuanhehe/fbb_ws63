#ifndef AUDIO_IOB_SERVICE_H
#define AUDIO_IOB_SERVICE_H
#include "audio_iob_plan.h"
#include "audio_business.h"

#define AUDIO_IOB_SERVICE_PDUS 15u
enum { AUDIO_SERVICE_RX_COMPLETE=1u,AUDIO_SERVICE_RX_DISPATCH=2u,
    AUDIO_SERVICE_RX_CONSUME=4u,AUDIO_SERVICE_RX_CLOCK=8u,AUDIO_SERVICE_RX_ALL=15u };
/* One continuous periodic source per direction, one batch-load cutoff/group.
 * All times are relative to ONE common radio group start, not timestamps from
 * two unsynchronized boards. Source ready phase is strictly after the standard
 * collection threshold, in(0,P]; jitter must stay in that same source window.
 * submit_bound includes generation-complete -> owned/copy ready for producer.
 * host_bound includes RX processing/reassembly/task handoff before delivery.
 * sink_delay is EXTRA waiting after standard delivery, not the anchor delay.
 * clock_error bounds the complete timing conversion uncertainty; zero is an
 * explicit ideal-model assumption, never proof of real clock calibration.
 * new_event enumerates the declared new-capable opportunity for EACH PDU in
 * source order. Unassigned events are NOT assumed to provide new/retry service.
 * Bounds/map are platform inputs requiring independent evidence before use in
 * an executable admission decision. This API does not manufacture that proof. */
typedef struct {
    uint32_t first_ready_phase_us, source_jitter_us, submit_bound_us;
    uint32_t host_bound_us, sink_delay_us, clock_error_us, deadline_us;
    int32_t producer_cutoff_us;
    uint16_t burst_sdu_limit; /* v1 supports exactly1, other bursts rejected */
    uint8_t event_count, new_event[AUDIO_IOB_SERVICE_PDUS];
    /* DELIVERY=legacy extra sink_delay only. COMPLETION=receive_buffer from
     * the first/rebuffer completion phase, advanced by SDU sequence, never
     * per-frame arrival+B. host_bound then bounds last new-PDU RF end through
     * owned completion (including native/Host queue and bracket processing).
     * delivery_response bounds target->formal callback availability;
     * consume_response bounds planned due->consume callback RETURN.
     * Clock error also covers future phase tracking. Zero is meaningful only
     * with an explicitly specified bit (e.g. ideal model). Bits certify NO
     * hardware/WCET/proof; unspecified inputs return BUSY, not a zero bound. */
    uint32_t receive_buffer_us,delivery_response_us,consume_response_us;
    uint8_t playout_origin,timing_specified;
    /* A receiver which closes admission at delivery requires a strictly
     * earlier completion. Zero preserves inclusive model-only budgets. */
    uint8_t complete_before_delivery;
} audio_iob_service_policy;
typedef struct {
    const audio_iob_wire *wire; /* ESTABLISH fields; immutable for the call */
    uint32_t frame_us[2]; /* complete conservative PHY times, not naked bitrate */
    audio_iob_service_policy direction[2]; /* first/second transmission order */
    /* Optional explicit DATA geometry, e.g. from a versioned standard layout.
     * NULL retains historical wire-quota arithmetic. Never mix that legacy
     * interpretation with a complete-PDU model; frame_us must cover the SAME
     * selected full PHY extent. Geometry/body owner is not proven here. */
    const audio_iob_periodic_geometry *geometry[2];
} audio_iob_service_request;
typedef struct {
    int64_t ready_earliest_us, ready_latest_us, radio_end_us;
    int64_t delivery_us, consume_us;
    uint64_t ready_to_consume_bound_us;
    uint8_t first_event, last_event;
} audio_iob_sdu_service;
typedef struct {
    uint64_t max_ready_to_consume_us;
    uint32_t batch_payload_bytes, delivery_offset_us;
    /* First/rebuffer complete-before phase envelope relative to r1+kP,
     * shared by the whole absolute sequence axis. Not per-frame retiming. */
    int64_t completion_phase_min_us,completion_phase_max_us;
    uint8_t sdus, fragments, new_pdus;
    audio_iob_sdu_service sdu[AUDIO_IOB_SERVICE_PDUS];
} audio_iob_service_direction;
typedef struct { audio_iob_service_direction direction[2]; } audio_iob_service_budget;
typedef enum {
    AUDIO_SERVICE_OK, AUDIO_SERVICE_FIELDS, AUDIO_SERVICE_CAPACITY,
    AUDIO_SERVICE_GEOMETRY, AUDIO_SERVICE_SOURCE_WINDOW, AUDIO_SERVICE_BURST,
    AUDIO_SERVICE_EVENT_MAP, AUDIO_SERVICE_SOURCE_SETUP, AUDIO_SERVICE_DELIVERY,
    AUDIO_SERVICE_DEADLINE,AUDIO_SERVICE_TIMING_UNKNOWN,AUDIO_SERVICE_PLAYOUT
} audio_iob_service_reason;
typedef struct { audio_iob_service_reason reason; uint8_t direction, sdu; } audio_iob_service_error;
/* Bounded necessary service conditions for the declared continuous pattern.
 * OK is a model result, NOT RF success, parent admission, native multi-SDU/nonce
 * support, credit/pool capacity, runtime update, clock calibration or proof bits.
 * No heap/device/clock/application callback. Task/planner-owned output workspace
 * is deliberately large; never copy it into a deep stack frame or call in ISR.
 * Output unchanged on any rejection. Two bounded passes validate before writing;
 * caller must serialize immutable inputs and keep all inputs/output/error disjoint.
 * Error is optional and written on both success/failure. */
audio_result audio_iob_service_measure(const audio_iob_service_request *,
    audio_iob_service_budget *,audio_iob_service_error *);
/* Component-wise minimum A/R for this FIXED event map/source model, rounded
 * upward to an explicit engineering quantum within encoded24bit bounds.
 * No instant/period/PHY/event-map changes, retiming of an accepted transaction,
 * resource admission, clock calibration or native support is implied. */
typedef struct {
    uint32_t quantum_us,anchor_min_us,anchor_max_us,reference_min_us,reference_max_us;
    uint8_t version;
} audio_iob_timing_limits;
typedef struct { uint32_t anchor_us,reference_us; } audio_iob_service_timing;
/* Optional error: reason/direction/SDU identify an unmet static constraint.
 * Unknown completion/dispatch/consume/clock inputs remain BUSY. Minima beyond
 * the declared ranges return UNSUPPORTED, full-check deadline failures retain
 * TIMEOUT as MODEL rejection, not a packet-expiry event. No larger A/R can fix
 * the fixed model's deadline/playout deficit; vary the schedule only by a new
 * separately negotiated candidate. Inputs/output/error disjoint; aliases are
 * rejected without writing. Output unchanged on ANY failure; no heap/static
 * workspace/clock/callback. Planner/task use only, not a new ISR operation. */
audio_result audio_iob_service_derive(const audio_iob_service_request *,const audio_iob_timing_limits *,
    audio_iob_service_timing *,audio_iob_service_error *);
#endif
