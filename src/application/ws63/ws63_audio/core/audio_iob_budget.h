#ifndef AUDIO_IOB_BUDGET_H
#define AUDIO_IOB_BUDGET_H
#include "ws63_audio.h"

/* Single-member125us-slot geometry, not a Controller service proof. The
 * caller supplies a conservative COMPLETE PHY airtime, including coding,
 * pilots, control, feedback, CRC and actual security overhead. A zero-SDU
 * direction still needs its feedback airtime; frame_us must never be zero.
 * extra_ticks is a separately justified processing/turnaround policy, not
 * PHY airtime. offset_ticks=0 derives it; nonzero checks an exact peer value.
 * required_new comes from periodic SDU/fragment demand, not event count. */
typedef struct {
    uint32_t frame_us, gap_us;
    uint16_t extra_ticks, offset_ticks;
    uint8_t required_new, new_cap;
} audio_iob_slot_direction;
typedef struct {
    audio_iob_slot_direction direction[2]; /* transmission order, not TX/RX */
    uint16_t group_ticks, event_ticks; /* event0=tightly packed exchange */
    uint8_t events;
    uint32_t parent_reserved_us, guard_us; /* aggregate check only */
} audio_iob_slot_request;
typedef struct {
    uint16_t phy_ticks[2], offset_ticks[2], exchange_ticks, event_ticks;
    uint32_t occupied_us, reserved_us;
} audio_iob_slot_budget;
/* Atomic output; no allocation, mutation of inputs, clock or device access.
 * DATA=invalid exact geometry, UNSUPPORTED=encoded capacity/airtime limit,
 * RESOURCE=otherwise valid aggregate reservation cannot currently fit.
 * Every direction includes its following gap exactly once; the final gap is
 * reserved too. Does not prove retry success, ready/deadline/queue service,
 * native multi-SDU supply, security counters or physical airtime accuracy. */
audio_result audio_iob_slots_measure(const audio_iob_slot_request *,audio_iob_slot_budget *);

/* Current WS63 adapter's conservative placement policy: integer group/parent
 * ratio and the WHOLE reservation between successive parent events. These are
 * explicit adapter limits, not universal standard/chip restrictions. T's
 * receive advance shifts the start; it is not hidden inside the front guard.
 * Exact nominal radio phase is independent of SDU synchronization delays. Output unchanged on
 * failure. Live owner/map/security/freshness checks remain the caller's job. */
typedef struct {
    uint16_t group_ticks, parent_ticks, parent_busy_ticks, advance_ticks;
    uint32_t phase_us, occupied_us, before_us, after_us;
} audio_iob_parent_window;
typedef struct {
    uint32_t start_us, end_us, before_slack_us, after_slack_us;
    uint16_t reservation_ticks;
} audio_iob_parent_budget;
audio_result audio_iob_parent_measure(const audio_iob_parent_window *,audio_iob_parent_budget *);
typedef struct { uint16_t first_tick,last_tick; } audio_iob_parent_phase_range;
/* Same geometry as measure(). phase_us is ignored here. The returned closed
 * interval contains only wire-representable125us phases. An empty intersection
 * is RESOURCE. No resource reservation or clock/map validation. */
audio_result audio_iob_parent_phase_bounds(const audio_iob_parent_window *,audio_iob_parent_phase_range *);

/* Place one source job inside its real collection cutoff AND before the next
 * receive delivery on the SAME serialized Host. Bounds are caller-declared
 * wall-time policies (including preemption), not estimates from naked bitrate
 * or proof obtained by this arithmetic. Radio/task uncertainty must already
 * be included in opening_latest/rx_earliest. Never extends a deadline. */
typedef enum { AUDIO_SOURCE_PHASE_LATEST=0, AUDIO_SOURCE_PHASE_MAX_SLACK=1 } audio_source_phase_objective;
typedef struct {
    uint64_t opening_latest_us, cutoff_us, rx_earliest_us;
    uint32_t period_us, minimum_phase_us, preferred_phase_us, quantum_us;
    uint32_t source_work_us, handoff_us;
    /* Optional half-open serialized Host exclusion interval. Zero/zero means
     * absent; a job including handoff must finish before it or start after it. */
    uint64_t blocked_begin_us,blocked_end_us;
    audio_source_phase_objective objective;
} audio_iob_source_phase_request;
typedef struct {
    uint64_t source_due_us, source_end_us, rx_ready_us;
    uint64_t collection_slack_us, receive_slack_us;
    uint32_t phase_us;
} audio_iob_source_phase_budget;
/* LATEST (default0) chooses the latest feasible aligned phase. MAX_SLACK
 * chooses the earliest feasible phase: both residual slacks decrease with
 * phase, so this maximizes their minimum within the SAME window. Neither
 * policy changes endpoints or makes declared work a verified bound. Fail
 * atomically when no phase fits. Pure bounded model,
 * no clock/device/heap/callback, no runtime or AUDIO_PROOF_* authorization. */
audio_result audio_iob_source_phase_measure(const audio_iob_source_phase_request *,audio_iob_source_phase_budget *);
#endif
