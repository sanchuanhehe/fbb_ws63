#ifndef AUDIO_IOB_COLLECT_H
#define AUDIO_IOB_COLLECT_H
#include "audio_iob_plan.h"
#include "audio_iob_frame.h"
/* Immutable bounds for one group. The legacy functions use one SDU/PDU/group;
 * pair_at below explicitly uses one SDU/two PDUs. A conditional clock model is not
 * calibration or RF/service admission. Full SDU acceptance must be checked
 * against these immutable bounds again AFTER owned copy/publication. */
typedef struct {
    uint64_t counter,after_us,through_us;
    audio_radio_instant group_start;
    audio_radio_task_window group,opening,next_opening;
} audio_iob_collect_window;
/* Observation only: compare two ALREADY projected remote group points.
 * Counter supplies nominal whole groups; explicit remote tick phase changes
 * smaller than one group are accounted separately, not labelled clock drift.
 * No projection, clock read, admission, calibration or r1 change. */
typedef struct {
    uint64_t counter,earliest_us,latest_us;
    audio_radio_instant start;
} audio_iob_collect_point;
typedef struct {
    uint64_t expected_earliest_us,expected_latest_us;
    int64_t lower_us,upper_us,phase_us;
} audio_iob_collect_deviation;
audio_result audio_iob_collect_compare(const audio_iob_collect_point *origin,
    const audio_iob_collect_point *current,uint32_t group_ticks,audio_iob_collect_deviation *);
audio_result audio_iob_collect_at(const audio_iob_wire *,unsigned first,
    const audio_radio_task_sample *,uint32_t generation,uint64_t now_us,
    const audio_radio_task_limits *,uint64_t counter,uint32_t setup_us,audio_iob_collect_window *);
/* Searches only the current counter and next two groups. No origin fitting,
 * reordering, mutation or resource lease. Ambiguity/too-early is BUSY; a group
 * whose load cutoff has passed is TIMEOUT, not reassigned to a different SDU. */
audio_result audio_iob_collect_select(const audio_iob_wire *,unsigned first,
    const audio_radio_task_sample *,uint32_t generation,uint64_t now_us,
    const audio_radio_task_limits *,uint64_t current_counter,uint32_t setup_us,audio_iob_collect_window *);
/* Nearest strictly subsequent periodic RX r1 after this TX opening, using the
 * accepted opposite direction's timeline and the SAME frozen clock capture.
 * Single-SDU/PDU, equal-period BN1/FT1 only. choice must be the immutable result
 * of collect_at for these exact wire/capture inputs; this is a source placement
 * model, not a substitute for accepted transaction/native/resource validation.
 * A virtual previous group is used at counter0 so the phase remains safe for
 * later periodic jobs; no nonexistent RX payload or delivered SDU is invented. */
audio_result audio_iob_collect_next_receive(const audio_iob_wire *,unsigned first,
    const audio_radio_task_sample *,uint32_t generation,uint64_t now_us,
    const audio_radio_task_limits *,const audio_iob_collect_window *,audio_radio_task_window *);
/* One SDU/group, two fixed PDU fragments, BN2/FT1. Group ordinals and native
 * PDU counters are DIFFERENT units. wire.instant names group_origin;
 * first_pdu_origin is the independently verified FIRST wire PDU of that group,
 * not a descriptor base, nonce, application sequence or guessed group*2.
 * Receipt is a recorded complete-SDU access-layer bracket, not generation,
 * later Host processing or native copy time. The owner must establish that
 * boundary/epoch and the conditional clock assumptions before using this model.
 * geometry counts BUSINESS bytes using the shared TX/RX shape. wire PDU max
 * is not silently interpreted as that data quota: its native/PHY mapping,
 * framing ownership/capacity and resource admission remain owner obligations.
 * All request inputs immutable/disjoint from output for the serialized call. */
typedef struct {
    const audio_iob_wire *wire;
    const audio_radio_task_sample *sample;
    const audio_radio_task_limits *limits;
    audio_iob_periodic_geometry geometry;
    uint64_t group_origin,first_pdu_origin,group_counter;
    uint64_t received_before_us,received_after_us,now_us;
    uint32_t generation,setup_us;
    uint8_t first;
} audio_iob_pair_collect_request;
typedef struct {
    audio_iob_collect_window group; /* counter is the GROUP ordinal only */
    uint64_t first_pdu_counter,received_before_us,received_after_us;
} audio_iob_pair_collect_window;
/* Computes/checks ONLY the requested group, never searches/reassigns on late
 * Host work. Entire receipt bracket must be after the conservative opening;
 * now must still fit the producer cutoff. Initial/reanchored mappings and
 * 30bit radio wrap supported; native39bit counters never wrap. Output unchanged
 * on failure. No clock read, heap, native admission, framing or proof flag. */
audio_result audio_iob_collect_pair_at(const audio_iob_pair_collect_request *,audio_iob_pair_collect_window *);
/* After an actual update, wire.instant names group_origin. All counters in
 * choices/publication remain GLOBAL; only radio projection subtracts origin.
 * Old/queued counters before this anchor are STALE: caller must select their
 * retained accepted timeline, never project them onto the new wire. The same
 * origin must accompany at/select/next_receive. No pending-cutover selection,
 * stream generation reset or new native capability is provided here. */
audio_result audio_iob_collect_at_origin(const audio_iob_wire *,unsigned first,uint64_t group_origin,
    const audio_radio_task_sample *,uint32_t generation,uint64_t now_us,
    const audio_radio_task_limits *,uint64_t counter,uint32_t setup_us,audio_iob_collect_window *);
audio_result audio_iob_collect_select_origin(const audio_iob_wire *,unsigned first,uint64_t group_origin,
    const audio_radio_task_sample *,uint32_t generation,uint64_t now_us,
    const audio_radio_task_limits *,uint64_t current_counter,uint32_t setup_us,audio_iob_collect_window *);
audio_result audio_iob_collect_next_receive_origin(const audio_iob_wire *,unsigned first,uint64_t group_origin,
    const audio_radio_task_sample *,uint32_t generation,uint64_t now_us,
    const audio_radio_task_limits *,const audio_iob_collect_window *,audio_radio_task_window *);
/* Borrowed, immutable, ALREADY ACCEPTED phase-change views. The owner must
 * retain both until old native copies/borrowers and TX/EEQ prefixes retire.
 * This calculator neither accepts a control transaction nor installs anything.
 * new_origin is the first global group on after; source/SDU/RX epochs stay
 * continuous. new_tx_ready requires actual publication/arming by that owner,
 * not a sent request or a shadow plan. It gates loading NEW groups only. */
typedef struct {
    const audio_iob_wire *before,*after;
    uint64_t old_origin,new_origin;
    uint8_t new_tx_ready;
} audio_iob_collect_cutover;
/* At the last old group, next_opening comes from the accepted NEW anchor,
 * including before it is loadable. Every projection uses the same frozen
 * clock. Equal-period BN1/FT1, no fragmentation/format or period transition. */
audio_result audio_iob_collect_at_cutover(const audio_iob_collect_cutover *,unsigned first,
    const audio_radio_task_sample *,uint32_t generation,uint64_t now_us,
    const audio_radio_task_limits *,uint64_t counter,uint32_t setup_us,audio_iob_collect_window *);
audio_result audio_iob_collect_select_cutover(const audio_iob_collect_cutover *,unsigned first,
    const audio_radio_task_sample *,uint32_t generation,uint64_t now_us,
    const audio_radio_task_limits *,uint64_t current_counter,uint32_t setup_us,audio_iob_collect_window *);
/* First complete-SDU claim at the Controller adapter, on this task clock.
 * Not public-pool acceptance, generation, native publication or calibration.
 * Freeze BEFORE a clock transaction; never replace by its completion time. */
typedef struct { uint64_t before_us,after_us; } audio_iob_sdu_receipt;
/* Assignment ONLY, using the existing at_origin/at_cutover projections. Search
 * current..current+2 by the immutable receipt, not later Host execution. An
 * entire bracket must belong to one conservative collection interval. A
 * straddling/too-early bracket is BUSY, no fitting or reassignment. The caller
 * MUST separately check receipt.after_us AND now against choice.through_us;
 * OK preserves even an expired group's identity and is NOT load admission.
 * now is used for capture validity, never to select a newer SDU group.
 * Output unchanged on failure; all inputs immutable/disjoint from output.
 * Same BN1/FT1 and accepted-cutover restrictions as the existing calculators. */
audio_result audio_iob_collect_assign_received_origin(const audio_iob_wire *,unsigned first,uint64_t group_origin,
    const audio_radio_task_sample *,uint32_t generation,uint64_t now_us,
    const audio_radio_task_limits *,uint64_t current_counter,uint32_t setup_us,
    const audio_iob_sdu_receipt *,audio_iob_collect_window *);
audio_result audio_iob_collect_assign_received_cutover(const audio_iob_collect_cutover *,unsigned first,
    const audio_radio_task_sample *,uint32_t generation,uint64_t now_us,
    const audio_radio_task_limits *,uint64_t current_counter,uint32_t setup_us,
    const audio_iob_sdu_receipt *,audio_iob_collect_window *);
#endif
