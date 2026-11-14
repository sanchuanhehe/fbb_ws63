#ifndef WS63_NATIVE_IOB_UPDATE_H
#define WS63_NATIVE_IOB_UPDATE_H
#include "ws63_native_channel.h"
#include "audio_iob_update_owner.h"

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
    uint32_t revision;
    uint64_t origin_group;
    int16_t phase_ticks; /* owning policy, frozen while a transaction is active */
    long task;
    uint8_t accepted[56],bound,busy;
    ws63_llcp_tx_token control_token;
    uint32_t control_sequence;
    uint16_t control_opcode;
    uint8_t control_owned,control_acked,needs_parent_close,map_owned;
} ws63_native_iob_update;

/* Bind the initial schedule at native group0/revision1. Zero-init storage;
 * no rebind of a borrowed live channel. No owner may advertise/install with this
 * partial backend: arm/readback/old-reference retirement are not provided. */
audio_result ws63_native_iob_update_select_bind(ws63_native_iob_update *,
    ws63_native_channel *,const ws63_iob_update_window *);
/* Adopt ONLY a completed successful update owner's unconsumed result, AFTER
 * the full backend has actually installed/read back/retired and committed the
 * channel's wire + full plan. This helper performs no install, native release,
 * application callback or protocol success; it synchronizes this selector's
 * revision/origin/immutable bytes for the NEXT update without resetting global
 * event, EEQ, SDU or nonce identities. Old pending ACK/failed/partial/active
 * updates cannot advance it. Call before update_take clears finished; failures
 * leave all inputs/selector unchanged and must not be hidden by rebind. */
audio_result ws63_native_iob_update_commit(ws63_native_iob_update *,const audio_iob_update_owner *);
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
/* Real control-transport callbacks for audio_iob_update_ops. send stores the
 * owner's sequence separately from the transport's monotonic publication
 * procedure. quiet safely releases only that exact lease after native ACK
 * delivery/real parent retirement; neither callback reports ISO application.
 * New send requires live child guard before/after native allocation. */
audio_result ws63_native_iob_update_send(void *,uint16_t,const audio_iob_wire *,uint32_t,uint64_t);
audio_result ws63_native_iob_update_control_quiet(void *);
/* End only the finite map lease after target handoff or cancellation barrier. */
audio_result ws63_native_iob_update_map_retire(ws63_native_iob_update *);
/* Called only from this parent's existing LLCP callback, not a second
 * consumer. RX carries procedure0; ACK uses the stored original token/owner
 * sequence. Opcode-only reject/UNKNOWN never becomes exact REJECT: ambiguous
 * current response cancels fail-closed and requests parent cleanup. Stale
 * tokens remain STALE. Caller must honor owner/needs_parent_close and handle
 * other errors via normal fault cleanup. ACKs may drain after STOP/fault.
 * No registration/default native arm/readback backend is provided here. */
audio_result ws63_native_iob_update_control_event(ws63_native_iob_update *,audio_iob_update_owner *,
    uint32_t,ws63_llcp_event,uint16_t,const audio_iob_wire *,audio_result,uint64_t,uint64_t);
#endif
