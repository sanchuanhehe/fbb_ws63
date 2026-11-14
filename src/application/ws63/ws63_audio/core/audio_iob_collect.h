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
#endif
