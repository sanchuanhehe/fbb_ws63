#ifndef AUDIO_IOB_COLLECT_H
#define AUDIO_IOB_COLLECT_H
#include "audio_iob_plan.h"
/* One complete SDU/PDU/group only. An explicit conditional clock model is not
 * calibration or RF/service admission. Full SDU acceptance must be checked
 * against these immutable bounds again AFTER owned copy/publication. */
typedef struct {
    uint64_t counter,after_us,through_us;
    audio_radio_instant group_start;
    audio_radio_task_window group,opening,next_opening;
} audio_iob_collect_window;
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
#endif
