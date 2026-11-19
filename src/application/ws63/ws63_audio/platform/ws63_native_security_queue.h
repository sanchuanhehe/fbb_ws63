#ifndef WS63_NATIVE_SECURITY_QUEUE_H
#define WS63_NATIVE_SECURITY_QUEUE_H
#include "ws63_audio.h"
typedef void (*ws63_security_event)(void *,uint32_t,void *);
typedef struct {
    uint32_t submitted,executed,cancelled,rejected,pending,high,failures,stale;
    long producer_tid,consumer_tid;
    uint32_t pair_captured,pair_checked,pair_cancelled,pair_release_entries,pair_release_returns,pair_release_pending;
    uint32_t handle_captured,handle_checked,handle_cancelled,secret_cleared;
} ws63_native_security_queue_stats;
/* Tracks the ten audited external SM command/fallback consumers. No key or
 * payload inspection beyond pairing-start address and three handle-command
 * identities; canceled START/REPLY copies clear their audited 16B key region
 * before native cleanup, without reading/logging it. No heap
 * allocations. Pairing-start and the three handle commands snapshot their native
 * record/parent/handle and observed release epoch, checked before dispatch. Does NOT cover all SMP sources,
 * armed timers,
 * ordinary timer expiry or establish generation-safe reuse. Quiescence also
 * includes the audited internal HCI event envelopes, sharing these20 tickets;
 * encryption-change event0x11 also captures/rechecks its native handle/record/
 * parent/release epoch before dispatch. No key payload is inspected. This is
 * enqueue-to-dispatch protection, not a late-producer generation fence;
 * neither a zero snapshot nor this queue gate fences future/Controller producers. */
int ws63_native_security_queue_post(void *,ws63_security_event,ws63_security_event,void *,uint32_t);
audio_result ws63_native_security_queue_quiescent(void);
void ws63_native_security_queue_get_stats(ws63_native_security_queue_stats *);
/* Called by the existing SM release wrapper BEFORE the native release. Only
 * invalidates selected queued SM and encryption-change context snapshots; not a parent-generation or
 * whole HCI/crypto producer fence. Never resets epochs to enable reuse. */
typedef struct { uint32_t epoch;uint16_t handle;long owner_tid; } ws63_security_pair_release;
audio_result ws63_native_security_link_release_begin(void *parent,ws63_security_pair_release *);
audio_result ws63_native_security_link_release_end(const ws63_security_pair_release *);
/* HCI event counters are boot-global. handle_{captured,checked,cancelled} here
 * refer ONLY to the selected inbound encryption-change context, not SM commands
 * or per-parent authentication. The original SM stats retain their meaning. */
void ws63_native_hci_event_get_stats(ws63_native_security_queue_stats *);
typedef struct {
    uint32_t allocated,issued,freed,allocation_failed,pending,high,faults;
} ws63_native_security_node_stats;
/* Internal API: begin1 owns a token,0 preserves an unrelated free,-1 retains
 * uncertain storage. End must run only AFTER the native free returns. */
int ws63_native_security_node_free_begin(void *,uint32_t *);
void ws63_native_security_node_free_end(uint32_t);
void ws63_native_security_node_get_stats(ws63_native_security_node_stats *);
#endif
