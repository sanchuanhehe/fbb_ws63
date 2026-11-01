#ifndef WS63_NATIVE_CONNECTION_H
#define WS63_NATIVE_CONNECTION_H
#include "ws63_audio.h"
#include <stdint.h>
typedef struct {
    uint32_t submitted,completed,rejected,pending,high,faults;
    long producer_tid,consumer_tid;
} ws63_native_connection_stats;
/* Connection-state and SSAP notification drain, not an all-Host event fence.
 * BUSY includes the native consumer's work AFTER the application callback and
 * an enqueue call which has not returned. Faults prohibit treating loss as idle. */
audio_result ws63_native_connection_quiescent(void);
void ws63_native_connection_get_stats(ws63_native_connection_stats *out);
void ws63_native_service_notifications_get_stats(ws63_native_connection_stats *out);
#endif
