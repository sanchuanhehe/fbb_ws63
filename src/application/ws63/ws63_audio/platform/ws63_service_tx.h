#ifndef WS63_SERVICE_TX_H
#define WS63_SERVICE_TX_H
#include "ws63_native_tx.h"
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
typedef struct {
    ws63_service_tx_entry entry[WS63_TX_CREDITS];
    uint32_t serial;
} ws63_service_tx;
_Static_assert(sizeof(ws63_service_tx)<=104,"two-PDU metadata only; no payload pool");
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
#endif
