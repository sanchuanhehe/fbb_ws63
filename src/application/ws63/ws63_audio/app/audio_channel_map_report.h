#ifndef AUDIO_CHANNEL_MAP_REPORT_H
#define AUDIO_CHANNEL_MAP_REPORT_H
#include "ws63_native_channel.h"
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
