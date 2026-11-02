#ifndef WS63_PARENT_UPDATE_H
#define WS63_PARENT_UPDATE_H
#include "ws63_service_channel.h"
#include "sle_connection_manager.h"
/* Private PCM Host adapter. Zero-initialize once, retain until RETIRED.
 * SDK completions have no operation token. begin requires a new parent;
 * next permits an alternating interval only after successful application and
 * explicit native/Host/media fences. Failed/cancelled requests still require
 * actual old-parent retirement and a newer generation.
 * This is not IOB label switching or an assertion of 640B admission. */
typedef enum { WS63_PARENT_IDLE, WS63_PARENT_WAITING, WS63_PARENT_APPLIED,
    WS63_PARENT_FAILED, WS63_PARENT_RETIRED } ws63_parent_update_state;
typedef struct {
    ws63_service_channel *channel;
    ws63_iob_parent observed; /* Host workspace; never touched by notification */
    long task;
    uint64_t requested_us,deadline_us,last_us,completed_us;
    uint32_t generation,revision,api_status,callback_status,reference_sequence;
    uint16_t connection,acb,target_interval,timeout_native;
    sle_connection_param_update_evt_t completion;
    ws63_parent_update_state state;
    audio_result fault;
    uint8_t issuing,notified,notification_error,needs_parent_close;
} ws63_parent_update;
/* Actual service must be bound but have no queued/control/media/native work.
 * interval is the pinned WS63 native125us unit; currently80/160 only.
 * Preserve parent supervision, request zero latency. Caller supplies the real
 * SDK connection ID from its connection callback, not the native ACB handle.
 * OK means the SDK accepted a request, not that either device switched.
 * A non-OK result after submission can still retain ownership: inspect state. */
audio_result ws63_parent_update_begin(ws63_parent_update *,ws63_service_channel *,
    uint16_t connection,uint16_t interval,uint64_t now_us);
/* Same live parent, exact last APPLIED revision, opposite80/160 interval.
 * Requires a fully closed IOB, no media borrowers/work, drained native request,
 * HCI/timer/notification owners and absent Controller parameter procedure.
 * revision is a Host request guard, NOT a token supplied by SDK callbacks.
 * Rejection before issue preserves the completed transaction and lease.
 * This primitive alone does not implement audio service reconfiguration. */
audio_result ws63_parent_update_next(ws63_parent_update *,uint32_t completed_revision,
    uint16_t interval,uint64_t now_us);
/* Forward the SDK callback here while its borrowed data is valid. Bounded copy
 * only; accepts SLE task preemption before the submit API returns. No app call.
 * Unmatched conn/idle/retired callbacks are ignored, not retagged to a session. */
void ws63_parent_update_notify(ws63_parent_update *,uint16_t connection,errcode_t,
    const sle_connection_param_update_evt_t *);
audio_result ws63_parent_update_poll(ws63_parent_update *,uint64_t now_us);
/* Asynchronous cancellation: caller disconnects parent via normal lifecycle.
 * Never extends deadline, frees a native node or reports a successful update. */
audio_result ws63_parent_update_cancel(ws63_parent_update *);
/* After real channel and parent teardown, fence LLCP, HCI requests/commands/
 * timers and native notifications. Only then release the failed update hold.
 * Success here means retired, not that a failed operation became successful. */
audio_result ws63_parent_update_retire(ws63_parent_update *);
#endif
