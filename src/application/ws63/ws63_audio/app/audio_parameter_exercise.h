#ifndef AUDIO_PARAMETER_EXERCISE_H
#define AUDIO_PARAMETER_EXERCISE_H
#include "ws63_service_channel.h"
#ifdef WS63_AUDIO_IOB_PARAMETERS
#ifdef WS63_AUDIO_IOB_PARAMETER_PHASE_MS
#if WS63_AUDIO_IOB_PARAMETER_PHASE_MS != 250 && WS63_AUDIO_IOB_PARAMETER_PHASE_MS != 500 && WS63_AUDIO_IOB_PARAMETER_PHASE_MS != 750
#error Unsupported diagnostic parameter phase
#endif
#define AUDIO_PARAMETER_EXERCISE_DELAY_US (WS63_AUDIO_IOB_PARAMETER_PHASE_MS * 1000u)
#else
#define AUDIO_PARAMETER_EXERCISE_DELAY_US 500000u
#endif
/* Isolated two-stream exercise, not a business selector or ISO installer.
 * One object per actual parent owner, reset only after parent retirement. */
typedef struct {
    uint32_t parent,epoch,stream,sequence,tag,startup_returns;
    uint64_t periodic_delivered,eligible_us,requested_us,deadline_us,finished_us;
#ifdef WS63_AUDIO_IOB_PARAMETER_PHASE_MS
    uint64_t armed_us;
#endif
    audio_result result;
    uint8_t accepted,finished;
} audio_parameter_exercise_record;
typedef struct {
    audio_parameter_exercise_record records[2];
    uint64_t last_us;
    uint32_t stream;
    uint8_t used,pending,armed,reported;
    audio_result fault;
} audio_parameter_exercise;
/* Owner-task only. Normal channel_poll must run first, including on faults.
 * Does not poll/retire control itself: consumes only the formal request receipt.
 * Starts after four native TX returns, four periodic deliveries and500ms;
 * the isolated phase build selects250/500/750ms, not a radio timing change.
 * at most one request per stream, two per parent. Never changes accepted wire. */
audio_result audio_parameter_exercise_poll(audio_parameter_exercise *,ws63_service_channel *,uint64_t now_us);
/* Value-only report after real media/control ownership retires, once/parent. */
audio_result audio_parameter_exercise_report(audio_parameter_exercise *,const ws63_service_channel *);
#endif
#endif
