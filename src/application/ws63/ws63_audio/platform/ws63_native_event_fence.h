#ifndef WS63_NATIVE_EVENT_FENCE_H
#define WS63_NATIVE_EVENT_FENCE_H
#include "ws63_audio.h"
#include <stdint.h>

/* Internal EEQ reference ledger, not RX delivery/TX retirement/air success.
 * A bit is an ACTUAL START which still needs an original END/LATE/SKET.
 * CANCEL settles without an EEQ reference. At most32 unresolved ordinals;
 * overflow/unknown/duplicate never grants a fence or changes native media.
 * Owner supplies serialized, generation-fenced native receipts. */
typedef struct {
    uint64_t next_group,settled_before;
    uint32_t pending,completed,normal,late,skipped,cancelled;
    audio_result fault;
    uint8_t active;
} ws63_native_event_fence;
enum { WS63_EVENT_NORMAL=0,WS63_EVENT_LATE=1,WS63_EVENT_SKIPPED=2 };
void ws63_native_event_program(ws63_native_event_fence *,uint64_t group,int cancelled,uint8_t native_active);
void ws63_native_event_complete(ws63_native_event_fence *,uint16_t event,unsigned kind,uint8_t native_active);
audio_result ws63_native_event_check(const ws63_native_event_fence *,uint64_t through_group,uint8_t native_active);
void ws63_native_event_invalid(ws63_native_event_fence *,audio_result);
#endif
