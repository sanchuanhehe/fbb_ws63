#ifndef WS63_PARAMETER_TIMING_H
#define WS63_PARAMETER_TIMING_H
#include "ws63_audio.h"
enum { WS63_PARAMETER_PACKET_TIME,WS63_PARAMETER_SCOPE_TIME,WS63_PARAMETER_VALIDATE_TIME,
    WS63_PARAMETER_TIME_STAGES };
typedef struct {
    uint64_t before_us,after_us;
    uint32_t epoch,stream,sequence;
    audio_result result;
    uint16_t opcode;
    uint8_t tag,origin,media;
} ws63_parameter_time_sample;
typedef struct {
    ws63_parameter_time_sample maximum;
    uint64_t minimum_us,total_us;
    uint32_t calls,valid,invalid,saturated;
} ws63_parameter_time_bucket;
/* Single Host owner, parent lifetime. Six maxima, never PCM/native pointers.
 * phase0 has no local media; phase1 has TX or RX enabled. Max is an observed
 * wall interval including preemption/IRQ, never a response/WCET guarantee. */
typedef struct {
    ws63_parameter_time_bucket bucket[WS63_PARAMETER_TIME_STAGES][2];
    uint32_t invalid_stage;
    uint8_t reported;
} ws63_parameter_timing;
/* Measurement only, no clock reads/callback/allocator/device/return result.
 * Invalid clocks and saturation do not change the measured protocol operation. */
void ws63_parameter_timing_record(ws63_parameter_timing *,unsigned stage,
    const ws63_parameter_time_sample *,uint64_t after_us,audio_result);
#endif
