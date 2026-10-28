#ifndef WS63_NATIVE_WORK_H
#define WS63_NATIVE_WORK_H
#include "ws63_audio.h"
/* Single coalesced work item. configure/kick/stop are task-only; callback runs
 * on native Host FSM, never on the caller or an ISR. user must remain alive
 * until stop returns OK. The native queue may allocate; not a PCM data path. */
typedef struct { uint32_t posted, executed, cancelled, coalesced, context_errors; } ws63_native_work_stats;
audio_result ws63_native_work_configure(void (*callback)(void *),void *user);
audio_result ws63_native_work_kick(void);
audio_result ws63_native_work_stop(void);
void ws63_native_work_get_stats(ws63_native_work_stats *out);
#endif
