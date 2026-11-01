#ifndef WS63_NATIVE_DEADLINE_H
#define WS63_NATIVE_DEADLINE_H
#include "ws63_audio.h"
/* One system-lifetime lease from the already initialized timer1 fixed pool.
 * Never initializes/adapts/deinitializes shared hardware. Task-only init;
 * begin/at/cancel belong to one Host owner. IRQ only signals native_work.
 * Each arm has a non-reused token. Stop invalidates admission before stopping
 * the native timer; failed stop retains its storage and reports a fault. */
typedef struct {
    uint32_t arms,fired,cancelled,stale,errors,early;
    uint32_t allocated,active,armed,generation;
    uint64_t late_max_us;
} ws63_native_deadline_stats;
audio_result ws63_native_deadline_init(void);
audio_result ws63_native_deadline_begin(uint32_t generation);
audio_result ws63_native_deadline_at(uint32_t generation,uint64_t absolute_us);
audio_result ws63_native_deadline_cancel(void);
/* Healthy retained timer, no live arm/admission; sticky timer faults reject. */
audio_result ws63_native_deadline_quiescent(void);
void ws63_native_deadline_get_stats(ws63_native_deadline_stats *out);
#endif
