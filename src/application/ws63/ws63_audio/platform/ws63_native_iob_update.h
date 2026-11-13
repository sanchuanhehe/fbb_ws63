#ifndef WS63_NATIVE_IOB_UPDATE_H
#define WS63_NATIVE_IOB_UPDATE_H
#include "ws63_native_channel.h"

/* Private original-schedule selection backend for audio_iob_update_ops.
 * Explicit owner policy, NOT standard tolerances or supported radio modes.
 * minimum/lead/last are offsets from the next unprocessed old group. G uses
 * lead; T accepts minimum..last. Last is at most64 and the entire window plus
 * one old interval must fit the existing1s arithmetic projection horizon.
 * The final parent/time/map/lease/security and real install checks remain
 * mandatory. No publication, scheduler update or resource ownership here. */
typedef struct { uint16_t minimum,lead,last; } ws63_iob_update_window;
typedef struct {
    ws63_native_channel *channel; /* borrowed until actual channel retirement */
    ws63_iob_update_window window;
    uint32_t generation,epoch,installation,crypto_epoch;
    long task;
    uint8_t accepted[56],bound,busy;
} ws63_native_iob_update;

/* Single initial schedule only (revision1). Zero-init storage; no rebind of a
 * borrowed live channel. No update owner may advertise/install with just this
 * partial backend: arm/readback/old-reference retirement are not provided. */
audio_result ws63_native_iob_update_select_bind(ws63_native_iob_update *,
    ws63_native_channel *,const ws63_iob_update_window *);
/* Exact audio_iob_update_ops choose/resolve signatures. Host task only, no
 * application callbacks/ISR/allocation. Outputs unchanged on any failure and
 * must not overlap inputs, owner storage or each other. Candidate instant is
 * the last OLD group, offset is one old interval; full validation may reject
 * that policy. resolve enumerates real expanded ordinals in the bounded
 * window; it never divides a wrapped timestamp to invent a group number.
 * A final live cursor read fences stale computation before returning. */
audio_result ws63_native_iob_update_choose(void *,const audio_iob_wire *,uint32_t,
    uint8_t,audio_iob_wire *,uint64_t *);
audio_result ws63_native_iob_update_resolve(void *,const audio_iob_wire *,uint32_t,
    const audio_iob_wire *,uint64_t *);
#endif
