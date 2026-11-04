#ifndef WS63_SERVICE_TIMING_H
#define WS63_SERVICE_TIMING_H
#include "audio_iob_collect.h"
#include "ws63_native_tx.h"
typedef struct {
    audio_radio_task_sample clock;
    audio_iob_collect_window choice;
    uint64_t observed_us,current_counter;
    uint32_t ticket,stream_generation;
} ws63_service_timing_sample;
/* One serialized channel owner, fixed workspace, no payload/reference owner.
 * Explicit conditional experimental policy, never a calibrated clock proof. */
typedef struct {
    audio_radio_task_sample clock;
    audio_radio_task_window projected;
    audio_iob_collect_window choice;
    ws63_service_timing_sample tx[4];
    ws63_service_timing_sample origin;
    uint32_t tx_attempts,tx_accepted,tx_rejected,rx_mapped,clock_errors,origin_checks;
    uint32_t source_generation;
    uint8_t busy,tx_used,origin_valid;
} ws63_service_timing;
audio_result ws63_service_timing_project(ws63_service_timing *,uint16_t acb,uint32_t generation,audio_radio_instant);
audio_result ws63_service_timing_submit(ws63_service_timing *,uint16_t acb,uint16_t handle,
    uint32_t generation,const audio_iob_wire *,unsigned first,uint32_t stream,uint32_t ticket,
    const uint8_t *,uint16_t,uint64_t generated,uint64_t deadline);
audio_result ws63_service_timing_origin(ws63_service_timing *,uint16_t acb,uint16_t handle,
    uint32_t generation,const audio_iob_wire *,unsigned first,uint64_t *,uint64_t *);
#endif
