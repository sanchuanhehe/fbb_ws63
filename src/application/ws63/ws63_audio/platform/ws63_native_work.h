#ifndef WS63_NATIVE_WORK_H
#define WS63_NATIVE_WORK_H
#include "ws63_audio.h"
/* Single coalesced work item. configure/kick/stop are task-only; callback runs
 * on native Host FSM, never on the caller or an ISR. user must remain alive
 * until stop returns OK. The native queue may allocate; not a PCM data path. */
typedef struct {
    uint32_t posted, executed, cancelled, coalesced, context_errors;
    uint32_t signals,wakes,rearms,wait_timeouts,signal_errors;
    uint32_t submit_signals;
    uint32_t deadline_signals;
    uint32_t control_signals;
} ws63_native_work_stats;
audio_result ws63_native_work_configure(void (*callback)(void *),void *user);
audio_result ws63_native_work_kick(void);
audio_result ws63_native_work_stop(void);
/* Optional completion wake for the configure caller (existing bridge task).
 * One static LiteOS event, one waiter, no IRQ enqueue/allocation/app callback.
 * signal_enable/wait are task-only; notify is IRQ-safe and only sets an event.
 * wait sleeps at most one kernel tick, preserving the periodic fallback. Stop
 * disables notification and wakes the waiter; configure cannot race a waiter.
 * Host functional enqueue still occurs ONLY in task through kick(). */
audio_result ws63_native_work_signal_enable(void);
void ws63_native_work_notify(void); /* native TX retirement only */
void ws63_native_work_notify_control(void); /* task-only copied control event/request, not TX */
void ws63_native_work_notify_deadline(void); /* bounded timer IRQ wake only */
void ws63_native_work_notify_submission(void); /* task-only successful admission */
audio_result ws63_native_work_wait(void);
void ws63_native_work_get_stats(ws63_native_work_stats *out);
#endif
