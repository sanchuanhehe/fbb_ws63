#ifndef WS63_START_OBSERVATION_H
#define WS63_START_OBSERVATION_H
#include "ws63_audio.h"
/* One normal coordinator START, task-local TCXO observations only. The remote
 * result timestamp follows the service API (including source_start), not wire
 * arrival. completed_us follows queuing core completion, not app notification.
 * Clock errors/saturation invalidate evidence; they never alter protocol flow. */
/* Explicit completion-hold fixture observations, not wire timestamps. A zero
 * effective_us means the peer comparison. Timer history is read-only; absence
 * or stale history invalidates coverage, never grants protocol success. */
typedef struct {
    uint64_t ready_us,until_us,deadline_us,accepted_before,accepted_after,delivered_before,delivered_after;
    uint64_t fire_due_us,fire_us;
    uint32_t effective_us,polls,have_pending,first_pending_sequence;
    uint32_t timer_generation,fire_generation,fire_token;
    audio_result timer_result;
} ws63_start_hold_observation;
typedef struct {
    uint64_t request_us,first_poll_us,last_poll_us,request_first_us,request_last_us;
    uint64_t reject_last_us,response_us,sink_us,source_us,completed_us,gap_us[3],clock_us;
    uint32_t parent,generation,token,polls[3],attempts,rejections,clock_errors;
    uint8_t valid,complete,saturated;
    ws63_start_hold_observation hold;
} ws63_start_observation;
#endif
