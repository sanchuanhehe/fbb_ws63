#ifndef WS63_NATIVE_SECURITY_QUEUE_H
#define WS63_NATIVE_SECURITY_QUEUE_H
#include "ws63_audio.h"
typedef void (*ws63_security_event)(void *,uint32_t,void *);
typedef struct {
    uint32_t submitted,executed,cancelled,rejected,pending,high,failures,stale;
    long producer_tid,consumer_tid;
} ws63_native_security_queue_stats;
/* Tracks the ten audited external SM command/fallback consumers. No key or
 * argument inspection; no heap allocations. Does NOT cover armed timers,
 * ordinary timer expiry or establish generation-safe reuse. Quiescence also
 * includes the audited internal HCI event envelopes, sharing these20 tickets;
 * neither a zero snapshot nor this queue gate fences future/Controller producers. */
int ws63_native_security_queue_post(void *,ws63_security_event,ws63_security_event,void *,uint32_t);
audio_result ws63_native_security_queue_quiescent(void);
void ws63_native_security_queue_get_stats(ws63_native_security_queue_stats *);
/* HCI event envelope counters are boot-global, not per-parent authentication. */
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
