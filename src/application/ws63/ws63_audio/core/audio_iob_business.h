#ifndef AUDIO_IOB_BUSINESS_H
#define AUDIO_IOB_BUSINESS_H
#include "audio_radio_select.h"
#include "audio_iob_budget.h"
#include "audio_iob_service.h"

/* Bounds/evidence belong to this candidate and clock mapping. These inputs
 * cannot be inferred from PHY bitrate or borrowed from a different chip. */
typedef struct {
    uint32_t ready_phase_us, jitter_us, submit_us, host_us, clock_error_us;
    int32_t producer_cutoff_us;
    uint32_t delivery_response_us,consume_response_us;
    uint8_t timing_specified,complete_before_delivery;
} audio_iob_business_source;
typedef struct {
    const audio_radio_query *query;
    /* Versioned radio template: group/PHY/PDU/FT/A/R and allowed new-PDU caps.
     * events is the minimum total opportunities, max_events the adapter cap.
     * SDU sizes/periods, offsets and event spacing are DERIVED, never taken
     * from stale business-specific fields in this template. Extra events do
     * not imply a retry guarantee. IDs/instant are only candidate placeholders;
     * the accepted transaction must install and revalidate its own identity. */
    const audio_iob_wire *profile;
    audio_iob_limits limits;
    audio_iob_parent_window parent;
    audio_iob_business_source source[2]; /* logical business direction order */
    /* Presently available batch slots at query.snapshot.resource_epoch. This
     * necessary snapshot check is not a lease or a cross-group peak proof. */
    uint8_t available_new_pdus[2], available_sdu_slots[2]; /* radio order */
    uint16_t extra_ticks[2]; /* first/second radio order; separately justified */
    uint8_t first_direction, max_events;
    /* Explicit complete-MAC-PDU layout model per RADIO direction, or NULL
     * for unchanged legacy quota semantics. BODY models require the complete
     * PDU buffer policy and MIC matching limits. Derives DATA geometry from
     * this query's actual PCM SDU; does NOT select/prove a WS63 wire mode. */
    const audio_iob_periodic_layout *layout[2];
    /* Explicit INITIAL-candidate timing policy. NULL preserves the template
     * A/R exactly. Derivation failure never falls back to stale constants.
     * Selected A/R travels in the same resulting wire, not private fields. */
    const audio_iob_timing_limits *timing_limits;
} audio_iob_business_request;
typedef struct {
    audio_business_plan business;
    audio_iob_wire wire;
    audio_iob_slot_request slots;
    audio_iob_slot_budget geometry;
    audio_iob_parent_budget parent;
    audio_iob_service_request service;
    audio_iob_periodic_geometry data_geometry[2]; /* owned service inputs */
} audio_iob_business_workspace;
typedef struct {
    uint32_t business_revision, candidate_id, candidate_version;
    audio_radio_snapshot snapshot;
    uint32_t frame_us[2]; /* radio first/second */
    audio_iob_wire wire;
    audio_iob_slot_budget geometry;
    audio_iob_parent_budget parent;
    audio_iob_service_budget service;
} audio_iob_business_budget;
typedef enum {
    AUDIO_BUSINESS_BUDGET_OK, AUDIO_BUSINESS_BUDGET_QUERY,
    AUDIO_BUSINESS_BUDGET_PROFILE, AUDIO_BUSINESS_BUDGET_CAPACITY,
    AUDIO_BUSINESS_BUDGET_AIRTIME, AUDIO_BUSINESS_BUDGET_SLOTS,
    AUDIO_BUSINESS_BUDGET_PARENT, AUDIO_BUSINESS_BUDGET_SERVICE,
    AUDIO_BUSINESS_BUDGET_RESOURCES,
    AUDIO_BUSINESS_BUDGET_STORAGE /* explicit unsupported native length mapping */
} audio_iob_business_stage;
typedef struct {
    audio_iob_business_stage stage;
    uint8_t direction; /* radio order except QUERY */
    audio_iob_service_error service;
} audio_iob_business_error;

/* Shared bounded candidate budget for business AUTO evaluation. Rebuilds PCM
 * demand, maps logical directions, derives airtime/slots/new-event assignment,
 * checks exact current parent window and EVERY SDU's declared service bound.
 * No heap/static scratch/MMIO/application callback/negotiation; airtime is a
 * bounded read-only oracle. Caller serializes an owned
 * workspace; inputs/workspace/output/error must be disjoint. Workspace changes
 * on failure, output does not. Large SDU result stays in caller-owned output,
 * not on the shared Host stack. Zero clock error is an ideal-model assumption.
 * OK is MODEL feasibility, never executable admission, native multi-PDU/FT/A/R
 * support, fresh resource reservation, RF proof or AUDIO_PROOF_ALL. Current
 * native unsupported-mode gates and explicit diagnostic profiles stay intact.
 * The selector/planner must bind proven native/resources/security/peer/update
 * support to the SAME snapshot before it can authorize real execution. */
audio_result audio_iob_business_measure(const audio_iob_business_request *,
    audio_iob_business_workspace *,audio_iob_business_budget *,audio_iob_business_error *);
#endif
