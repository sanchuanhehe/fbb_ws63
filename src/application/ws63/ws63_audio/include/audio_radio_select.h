#ifndef AUDIO_RADIO_SELECT_H
#define AUDIO_RADIO_SELECT_H
#include "audio_business.h"

#define AUDIO_RADIO_CANDIDATES 8u
/* Candidate IDs resolve to immutable ABI/profile/evidence records owned by the
 * platform. A raw PHY bitrate is never a capacity proof. This API is dry-run
 * only: it cannot install, negotiate or authorize a runtime change. */
enum { AUDIO_RADIO_STANDARD=1u, AUDIO_RADIO_NATIVE=2u,
       AUDIO_RADIO_PEER=4u, AUDIO_RADIO_BENCH=8u };
typedef struct {
    uint32_t id, version;
    uint8_t bandwidth_mhz, evidence;
} audio_radio_candidate;
typedef struct {
    uint32_t peer_epoch, resource_epoch, configuration_epoch;
    uint64_t captured_us, valid_until_us;
} audio_radio_snapshot;
typedef enum {
    AUDIO_ADMIT_OK, AUDIO_ADMIT_STANDARD, AUDIO_ADMIT_NATIVE,
    AUDIO_ADMIT_PEER, AUDIO_ADMIT_UNVERIFIED, AUDIO_ADMIT_BANDWIDTH,
    AUDIO_ADMIT_CAPACITY, AUDIO_ADMIT_DEADLINE, AUDIO_ADMIT_RESOURCE,
    AUDIO_ADMIT_STALE, AUDIO_ADMIT_UNKNOWN, AUDIO_ADMIT_MALFORMED,
    AUDIO_ADMIT_REASON_COUNT
} audio_admit_reason;
/* These attestations must be produced by the versioned full platform planner
 * for this exact query. They do not replace its evidence. Service covers every
 * SDU deadline AND declared burst, not an average bitrate check; timeline covers
 * parent phase, slot placement, guards and retry/flush opportunities. */
enum { AUDIO_PROOF_AIRTIME=1u, AUDIO_PROOF_SERVICE=2u,
       AUDIO_PROOF_TIMELINE=4u, AUDIO_PROOF_RESOURCES=8u,
       AUDIO_PROOF_SECURITY=16u, AUDIO_PROOF_ALL=31u };
typedef struct {
    const audio_business_plan *business;
    const audio_radio_candidate *candidate;
    const audio_radio_snapshot *snapshot;
    uint8_t period_index[2]; /* 0 for disabled direction */
} audio_radio_query;
typedef struct {
    uint32_t planner_version, evidence_id, business_revision;
    uint32_t candidate_id, candidate_version;
    audio_radio_snapshot snapshot;
    uint32_t period_us[2], sdu_bytes[2];
    uint32_t ready_to_consume_bound_us[2]; /* includes playout and clock error */
    uint32_t reservation_us, horizon_us; /* sum all directions, overhead included */
    uint8_t proofs;
} audio_radio_quote;
/* Pure bounded callback, no device writes/allocation, must not mutate inputs.
 * Called at most 8*4*4 times. Failure need not initialize quote. */
typedef audio_admit_reason (*audio_radio_planner)(void *,const audio_radio_query *,audio_radio_quote *);
typedef struct {
    uint32_t version;
    uint8_t allowed_bandwidths; /* bit0=1MHz, bit1=2MHz, bit2=4MHz */
    uint8_t include_unverified; /* explicit shadow experiments only */
} audio_radio_policy;
typedef struct {
    uint32_t candidate_id, reasons; /* bit per audio_admit_reason; OK excluded */
    uint16_t evaluated, admitted;
} audio_radio_candidate_report;
typedef struct {
    uint32_t policy_version, business_revision;
    uint8_t selected, candidate_count, needs_bench_validation;
    /* Always zero in this dry-run API. Actual execution requires a separate
     * asynchronous transaction and fresh resource/timing/security checks. */
    uint8_t execution_authorized;
    audio_radio_quote choice;
    audio_radio_candidate_report candidate[AUDIO_RADIO_CANDIDATES];
} audio_radio_selection;
/* Recomputes on every call from current business, no fixed business-name buckets.
 * Ranking: lower reservation fraction, then preferred period, then lower worst
 * deadline bound, then stable candidate/period order. Never trades hard constraints.
 * AUDIO_OK means dry-run completed; selected may be zero with per-candidate reasons.
 * Invalid arguments/business leave output unchanged. All inputs/output nonoverlap. */
audio_result audio_radio_select(const audio_business_contract *,
    const audio_radio_candidate *,size_t,const audio_radio_policy *,
    const audio_radio_snapshot *,uint64_t now_us,audio_radio_planner,void *,audio_radio_selection *);
/* Explicit shadow review. Requires include_unverified=1 and invokes the pure
 * planner even when native/peer/bench evidence is missing, to retain capacity
 * and deadline diagnostics. Missing evidence AND ALL proof gates still prevent
 * admission; execution_authorized remains zero. Standard/bandwidth gates stay
 * hard. Never use this as permission to install or change a live link. */
audio_result audio_radio_review(const audio_business_contract *,
    const audio_radio_candidate *,size_t,const audio_radio_policy *,
    const audio_radio_snapshot *,uint64_t now_us,audio_radio_planner,void *,audio_radio_selection *);
#endif
