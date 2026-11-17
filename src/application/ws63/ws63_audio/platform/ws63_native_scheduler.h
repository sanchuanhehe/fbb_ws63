#ifndef WS63_NATIVE_SCHEDULER_H
#define WS63_NATIVE_SCHEDULER_H
#include "ws63_iob_update_profile.h"
#include "ws63_audio.h"
#include <stdint.h>

/* PRIVATE hash-pinned owned0x83/periodic/EE2 scheduler boundary. Pointers are
 * observation identities, never public handles. Caller owns the real live
 * environment and its generation/installation lifetime; this helper does not
 * acquire an IOB/map/security/Host lease or infer protocol admission. */
typedef struct {
    uintptr_t environment,node,configuration;
    uint32_t task_id,period,tick,duration8_us,duration12_us;
    uint32_t pending_period,pending_tick;
    uint16_t event,fine,processed_event,pending_event,pending_fine;
    uint8_t pending;
} ws63_native_schedule_view;
typedef struct {
    uint32_t period,tick;
    uint16_t event,fine;
    uint64_t deadline_us;
} ws63_native_schedule_request;
/* Internal, IRQ-excluded, bounded identity/security/lease/real-radio check.
 * No application code, allocation, wait, publication or reentry. */
typedef audio_result (*ws63_native_schedule_guard)(void *);
/* Exact36-byte argument supplied by the PINNED original IOB constructor to
 * evt_task_comm_task_start. Keep all non-geometry fields, including priority
 * profile and raw flags. It is not a public request or a future-time token. */
typedef struct { _Alignas(4) uint8_t bytes[36]; } ws63_native_schedule_template;
_Static_assert(sizeof(ws63_native_schedule_template)==36,"pinned native scheduler argument extent");
typedef struct {
    uint32_t period,duration8_us,duration12_us;
    uint64_t deadline_us;
} ws63_native_geometry_request;
typedef audio_result (*ws63_native_geometry_guard)(void *,unsigned phase);
/* PRIVATE IMMEDIATE full native update, NOT an effective-event installer.
 * Caller must own the actual environment/lifetime and exclude old/new native
 * events with a real scheduling/resource barrier. phase0/1 guards run under
 * IRQ exclusion, no application callbacks, allocation, printing or waits.
 * Checks actual task byte7 and native copy lists+44/+56/+68 before and after
 * its internal guard; original32B copies share the config pointer. Busy before
 * the native call has no geometry write; new references after it mean STATE
 * with retained1. This partial gate does not create the accepted event/map/
 * resource/nonce barrier or authorize media/AUTO updates.
 * Only period and two independently named microsecond duration fields change
 * in the captured template; other fields are never reconstructed from guesses.
 * Native recomputes shared es_dur_params/coex state and resets priority aging;
 * these effects are not merely owner-local writes. OK needs
 * exact geometry/identity readback, not just native return0. From the native
 * call onward retained=1 even on failure; never blindly rollback/free/retry.
 * Inputs must be immutable/nonoverlapping; retained initially0. No normal
 * protocol, future event, radio-field, nonce or application success implied. */
audio_result ws63_native_schedule_geometry(void *,const ws63_native_schedule_view *,
    const ws63_native_schedule_template *,const ws63_native_geometry_request *,
    ws63_native_geometry_guard,void *,uint8_t *retained);
/* Read-only bounded local copy via the same actual task list/predicate as
 * native update. Native list traversal has no proven whole-system WCET bound.
 * IRQ/task safe only under the caller's live environment ownership. Failure
 * leaves output unchanged. No physical timestamp/calibration guarantee. */
audio_result ws63_native_schedule_read(void *environment,ws63_native_schedule_view *);
/* Fixed diagnostic values from ORIGINAL reads, not a new read/clock bound.
 * mismatch bits: environment,node,configuration,task,period,tick,duration8,
 * duration12,event,fine,processed,pending,pending_event/period/tick/fine. */
typedef struct {
    uint32_t period,tick,duration8_us,duration12_us,pending_period,pending_tick;
    uint16_t event,fine,processed_event,pending_event,pending_fine;
    uint8_t pending;
} ws63_schedule_cursor;
typedef struct {
    ws63_schedule_cursor expected,current;
    uint32_t mismatch;
    audio_result result;
    uint8_t publication_stage,stage,seen;
} ws63_schedule_attempt;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
/* Same original publication/result; observer must be owned nonoverlapping
 * storage. Not an application callback and does not grant retry permission. */
audio_result ws63_native_schedule_future_observe(void *,const ws63_native_schedule_view *,
    const ws63_native_schedule_request *,ws63_native_schedule_guard,void *,uint8_t *,ws63_schedule_attempt *);
#endif

/* Compare the exact previously observed primary task/config/cursor, reject
 * existing pending, require a future16-bit event and30-bit/125us target (1s
 * arithmetic horizon). Never enter native immediate/late/reschedule branches.
 * Guard, fresh snapshot and final actual TCXO deadline check precede native
 * publication under one IRQ exclusion. No pending-field writes here.
 * Caller initializes retained=0; prepublication failures leave it unchanged.
 * retained=1 from the native call onward, INCLUDING any error/readback mismatch;
 * caller must cancel/drain actual references, not retry/free/clear them.
 * OK proves the native future tuple was accepted and read back, NOT event
 * execution/config install/old resources retirement/ISO application. Even a
 * later pending=0 snapshot proves none of those: native prepares ahead.
 * Caller serializes immutable inputs. retained must not overlap any input or
 * owned environment. No public feature/default update owner is enabled. */
audio_result ws63_native_schedule_future(void *environment,const ws63_native_schedule_view *,
    const ws63_native_schedule_request *,ws63_native_schedule_guard,void *user,uint8_t *retained);
#endif
