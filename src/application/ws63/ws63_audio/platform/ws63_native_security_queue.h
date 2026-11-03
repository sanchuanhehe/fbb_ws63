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
 * ordinary timer expiry, HCI/ROM producers or establish generation-safe reuse. */
int ws63_native_security_queue_post(void *,ws63_security_event,ws63_security_event,void *,uint32_t);
audio_result ws63_native_security_queue_quiescent(void);
void ws63_native_security_queue_get_stats(ws63_native_security_queue_stats *);
#endif
