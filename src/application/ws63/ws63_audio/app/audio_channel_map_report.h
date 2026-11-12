#ifndef AUDIO_CHANNEL_MAP_REPORT_H
#define AUDIO_CHANNEL_MAP_REPORT_H
#include "ws63_native_channel.h"
#include "ws63_service_channel.h"
/* Owner-task value snapshot at actual media retirement, before delayed output
 * lets the live parent timeline advance. Same four rows, never admission or
 * an expanded working history. Explicit capture result survives failure. */
typedef struct {
    uint64_t captured_us;
    uint32_t generation,epoch,installation,latest;
    long task;
    audio_result result;
    uint8_t captured,count,truncated;
    ws63_native_map_snapshot maps[AUDIO_MAP_HISTORY];
    audio_map_transition transitions[AUDIO_MAP_HISTORY];
} audio_channel_parent_snapshot;
audio_result audio_channel_map_capture(const ws63_native_channel *,audio_channel_parent_snapshot *);
audio_result audio_channel_map_report_saved(const ws63_native_channel *,const audio_channel_parent_snapshot *);
/* Named first-wait/terminal OPEN metadata. Task-only, after resources/work
 * retire; no live Controller read, allocation or cleanup. Fault outlet uses
 * it before LLCP close. Normal hot RELEASE output is deliberately unchanged. */
audio_result audio_channel_open_admission_report(ws63_service_channel *);
/* Single owning Host task, retired child only; does not reset/free anything. */
audio_result audio_channel_map_report(const ws63_native_channel *);
/* Same owner, quiescent CLOSED/FAULTED outlet. Only retained metadata, not
 * native map/clock reads, retirement, or a successful event assertion. */
audio_result audio_channel_clock_retry_report(const ws63_native_channel *);
/* Same serialized task, genuinely retired FAULTED child only. The caller has
 * fenced media/queues and supplies its existing bounded phase workspace.
 * Emits failure evidence, never a successful first event/normal retirement. */
audio_result audio_channel_map_fault_report(const ws63_native_channel *,audio_result,
    const ws63_iob_rx_phase_stats *);
#endif
