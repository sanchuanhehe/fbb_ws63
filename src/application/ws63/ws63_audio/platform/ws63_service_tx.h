#ifndef WS63_SERVICE_TX_H
#define WS63_SERVICE_TX_H
#include "ws63_native_tx.h"
#include "audio_iob_frame.h"
/* Host-task metadata only. No sender, payload pool, native credit or callback.
 * The channel serializes prepare -> native submit -> publish/abort, then feeds
 * each REAL native take here. A partial SDU does not hold its retired native
 * credit: take already returned it. Public SDU completion waits for ALL parts.
 * Current one-owner/two-PDU limit matches the existing native owner, not a
 * general ISO fragmentation capability. Never clear live entries to stop.
 * Public generation/ticket must be unique within the owning channel lifetime;
 * native identities must not be reused before their actual take. This module
 * validates active identities, not a historical replay log or Controller ABI. */
typedef struct { uint32_t ticket;uint16_t length; } ws63_service_tx_part;
typedef struct {
    uint32_t parent,generation,ticket;
    ws63_service_tx_part part[WS63_TX_CREDITS];
    uint8_t count;
} ws63_service_tx_plan;
typedef struct { uint32_t parent,serial;uint8_t index; } ws63_service_tx_lease;
typedef struct {
    ws63_service_tx_plan plan;
    audio_result result[WS63_TX_CREDITS];
    uint32_t serial;
    uint8_t state,returned;
} ws63_service_tx_entry;
#ifdef WS63_AUDIO_PCM_PUBLISH_ATOMIC
#if !defined(WS63_AUDIO_NATIVE_TEST) && (!defined(WS63_AUDIO_PCM_BODY_PSK4M) || !defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK) || !defined(WS63_AUDIO_PCM_PREPARED_TX_FIRST) || defined(WS63_AUDIO_PCM_TX_CONTROLLER_FIRST) || defined(WS63_AUDIO_PCM_INTERNAL_HANDOFF) || defined(WS63_AUDIO_PCM_INPUT_SINGLE_LOCK))
#error Atomic publication requires isolated PSK4M/prepared/strict RX baseline
#endif
/* Finite measurement gate, NOT a proven IRQ/ROM WCET. No media/reference owner. */
enum { WS63_PUBLISH_ATOMIC_GATE_US=400 };
typedef struct {
    uint64_t maximum_us,begin_us,end_us;
    uint32_t calls,over_gate,invalid,parent,generation,ticket;
    audio_result result;
} ws63_publish_atomic_trace;
#endif
typedef struct {
    ws63_service_tx_entry entry[WS63_TX_CREDITS];
    uint32_t serial;
#ifdef WS63_AUDIO_PCM_PUBLISH_ATOMIC
    ws63_publish_atomic_trace publication;
#endif
} ws63_service_tx;
#ifdef WS63_AUDIO_PCM_PUBLISH_ATOMIC
_Static_assert(sizeof(ws63_service_tx)<=168,"two-PDU metadata plus scalar IRQ bracket; no payload pool");
#else
_Static_assert(sizeof(ws63_service_tx)<=104,"two-PDU metadata only; no payload pool");
#endif
typedef struct {
    uint32_t generation,ticket;
    audio_result result;
    uint8_t ready;
} ws63_service_tx_completion;
/* Zero-initialize only with a quiescent new channel. Prepare reserves metadata
 * before native submit. Rejects aliases, duplicate identities and capacity;
 * lease/state unchanged on failure. Serial never wraps within this owner. */
audio_result ws63_service_tx_prepare(ws63_service_tx *,const ws63_service_tx_plan *,ws63_service_tx_lease *);
/* Publish ONLY after native acceptance; abort ONLY after zero-accept rejection.
 * An accepted PDU cannot be aborted here. Stale leases leave state unchanged. */
audio_result ws63_service_tx_publish(ws63_service_tx *,const ws63_service_tx_lease *);
audio_result ws63_service_tx_abort(ws63_service_tx *,const ws63_service_tx_lease *);
/* Result order does not change aggregation: first hard error in PDU order,
 * otherwise UNCONFIRMED if any, else OK. This is a local completion summary,
 * not an air/ACK/peer-delivery claim. Partial success gives ready=0. Wrong or
 * duplicate native identities/lengths leave metadata and output unchanged. */
audio_result ws63_service_tx_collected(ws63_service_tx *,const ws63_native_tx_result *,ws63_service_tx_completion *);
audio_result ws63_service_tx_quiet(const ws63_service_tx *);
/* Explicit periodic-BODY software boundary for a future verified adapter,
 * not a board mode selector. The normal channel remains opaque/single PDU.
 * Owner must admit the exact framing/length/PHY mapping, public SDU credits,
 * group/native identity and immutable complete-SDU receipt window first.
 * One SDU/group, BN1/BN2/FT1 only: sdu_in_group must be0; other legal codec ordinals
 * are unsupported here. This helper uses views, native owned copy and SAME metadata
 * join. No body staging/payload pool, application callback or retargeting. */
typedef struct {
    audio_iob_periodic_geometry geometry;
    const uint8_t *data;
    const ws63_native_tx_pair_window *window;
    uint64_t generated_us,deadline_us;
    uint32_t parent,generation,ticket,part_ticket[WS63_TX_CREDITS];
    uint16_t handle,length; /* length is BUSINESS SDU bytes, not body/MIC/PHY */
    uint8_t sdu_in_group;
} ws63_service_tx_sdu;
/* Task-only; source/request/window borrowed until return. Success owns all
 * selected copies and metadata. Ordinary rejection owns neither; an unexpected metadata
 * corruption after native acceptance is a fault with resources RETAINED, never
 * aborted/cleared. Caller must use the existing safe fault/retirement path. */
audio_result ws63_service_tx_submit_periodic(ws63_service_tx *,const ws63_service_tx_sdu *);
/* Internal timed bridge only. The prepared input borrows this exact request's
 * payload and is used synchronously on the caller's stack. Preparation owns
 * no resources. Live capacity, lease and native checks still run at submit. */
typedef struct {
    ws63_native_tx_input input;
    ws63_service_tx_plan plan;
    uint16_t maximum;
} ws63_service_tx_prepared_sdu;
audio_result ws63_service_tx_prepare_periodic_view(const ws63_service_tx_sdu *,
    const audio_iob_periodic_view *,ws63_service_tx_prepared_sdu *);
audio_result ws63_service_tx_submit_periodic_prepared(ws63_service_tx *,const ws63_service_tx_sdu *,
    const ws63_native_tx_pair_window *,const ws63_service_tx_prepared_sdu *);
/* Explicit untargeted counterpart: request.window MUST be NULL. Same standard
 * codec, owned copy and retirement join; NO collection-window/r1 claim. Used
 * only after the owner has independently established its native framing and
 * timing contract, not as a fallback when an exact target was rejected. */
audio_result ws63_service_tx_submit_periodic_fifo(ws63_service_tx *,const ws63_service_tx_sdu *);
#endif
