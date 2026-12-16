#ifndef WS63_RADIO_PLANNER_H
#define WS63_RADIO_PLANNER_H
#include "audio_iob_business.h"
#include "audio_ws63_profile.h"
#include "audio_iob_resource.h"

#define WS63_RADIO_REVIEWS 4u
#if defined(WS63_AUDIO_VENDOR_GFSK2M) && defined(WS63_AUDIO_PCM_PSK4M)
#define WS63_RADIO_ROWS 3u
#else
#define WS63_RADIO_ROWS 2u
#endif
/* Value-only input from the serialized Host owner AFTER actual reservation.
 * Local TX and RX capacities are distinct; neither is a remote credit or a
 * cross-group lease. Source/Host bounds below remain DECLARED/uncalibrated. */
typedef struct {
    audio_iob_wire accepted;
    audio_iob_limits limits; /* user=NULL, shared catalog oracle only */
    audio_iob_parent_window parent;
    audio_radio_snapshot snapshot;
    audio_iob_business_source source[2]; /* local TX, local RX */
    uint32_t reference_sequence;
    uint16_t tx_maximum_sdu; /* reserved native INPUT limit, before any MIC */
    uint8_t available_pdus[2],available_sdus[2]; /* radio order */
    /* A frame layout alone describes geometry, not software ownership. */
    uint8_t first_direction,security_ready,tx_body_input;
    audio_iob_tx_lease_policy tx_lease; /* local TX only; unknown bounds explicit */
    audio_iob_rx_lease_policy rx_lease; /* local RX; all three pools stay distinct */
    /* RADIO order, owned values only. All-zero selects unchanged opaque quota
     * semantics. Version1 explicitly selects the core complete-MAC-PDU model;
     * both directions must agree. This is NOT a framing-owner/hardware proof,
     * a native BODY capability or permission to change the accepted wire. */
    audio_iob_periodic_layout frame_layout[2];
} ws63_radio_review_input;
typedef struct {
    uint32_t calls,feasible;
    audio_result model_result;
    audio_iob_business_error error;
    audio_radio_quote quote; /* first feasible, otherwise first rejected */
    uint32_t frame_us[2];
    uint16_t first_ticks,second_ticks,event_ticks;
    uint8_t events,new_pdus[2];
    audio_admit_reason decision;
    audio_result lease_result;
    audio_iob_tx_lease_budget lease;
    audio_result rx_lease_result;
    audio_iob_rx_lease_budget rx_lease;
    /* Service geometry alone cannot prove the local poll deadline.
     * STATE = unassessed, BUSY = callback bound insufficient, OK = fits
     * under the stated assumptions. No case grants execution. */
    audio_result poll_result;
    int64_t completion_phase_min_us[2],completion_phase_max_us[2]; /* radio order, only feasible rows */
    /* Same successful query as quote/service/leases; zero in opaque mode or
     * on failure. Never reconstruct DATA geometry from a legacy PDU quota. */
    audio_iob_periodic_extent frame_extent[2];
} ws63_radio_review_row;
typedef struct {
    audio_business_contract business;
    ws63_radio_review_input input;
    audio_radio_snapshot snapshot;
    /* Both arrays use the same dense enumeration order, including rejected
     * candidates that never reach the budget query. IDs may be sparse. */
    ws63_radio_review_row rows[WS63_RADIO_ROWS];
    audio_radio_candidate_report decisions[WS63_RADIO_ROWS];
    uint64_t finished_us;
    uint32_t reference_sequence,group_ticks,phase_us,anchor_us,reference_us;
    audio_result result;
    uint8_t count,selected,execution_authorized,fresh;
} ws63_radio_review_record;
/* One channel-owned workspace, no global scratch or retained caller pointers.
 * First4 records survive all OPENs on that parent; later attempts are counted.
 * No install, allocator, clock read, callbacks or device access here. */
typedef struct {
    ws63_radio_review_input input;
    audio_iob_business_workspace workspace;
    audio_iob_business_budget budget;
    audio_iob_resource_request lease_workspace;
    audio_iob_rx_lease_budget rx_lease_work; /* serialized query scratch, not a deep Host local */
    audio_iob_periodic_extent frame_extent[2];
    audio_iob_wire trial;
    audio_radio_selection selection;
    ws63_radio_review_record records[WS63_RADIO_REVIEWS],discard;
    ws63_radio_review_record *current;
    uint64_t maximum_us;
    uint32_t generation,reviews,omitted,last_epoch,unavailable;
    audio_result input_error;
    uint8_t used,busy;
    /* Review-only evidence from normalized periods, shared across PHY rows. */
    uint8_t native_body_blocked;
    uint16_t fragment_data_limit[2]; /* RADIO order, after the live PDU clamp */
} ws63_radio_planner;
/* Explicit shadow review with unchanged ALL-proof/evidence admission gates.
 * Caller holds the channel's owning-Host/busy guard, immutable input and
 * business; all inputs and planner storage must be disjoint. */
audio_result ws63_radio_planner_review(ws63_radio_planner *,const ws63_radio_review_input *,
    const audio_business_contract *);
/* Complete the same review after a fresh parent/resource recheck. A stale or
 * backward snapshot is reported, never silently upgraded to a live quote. */
audio_result ws63_radio_planner_finish(ws63_radio_planner *,uint32_t,uint32_t,uint64_t,int fresh);
#endif
