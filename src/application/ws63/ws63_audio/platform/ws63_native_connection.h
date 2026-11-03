#ifndef WS63_NATIVE_CONNECTION_H
#define WS63_NATIVE_CONNECTION_H
#include "ws63_audio.h"
#include <stdint.h>
typedef struct {
    uint32_t submitted,completed,rejected,pending,high,faults;
    long producer_tid,consumer_tid;
} ws63_native_connection_stats;
/* Connection-state, parameter update, auth/encryption/removal and SSAP notification drain. Not an
 * all-Host/security-FSM fence or evidence of authenticated ISO admission.
 * BUSY includes the native consumer's work AFTER the application callback and
 * an enqueue call which has not returned. Faults prohibit treating loss as idle. */
audio_result ws63_native_connection_quiescent(void);
void ws63_native_connection_get_stats(ws63_native_connection_stats *out);
void ws63_native_service_notifications_get_stats(ws63_native_connection_stats *out);
/* Security producer_tid:0=none,positive=one task,-1=mixed task producers.
 * Allocation-failure auth notifications can originate on the API caller. */
void ws63_native_security_notifications_get_stats(ws63_native_connection_stats *out);
/* Native parameter-request/update notification ownership only. Completion of
 * these callbacks does not prove interval activation or an idle Host FSM. */
void ws63_native_parameter_notifications_get_stats(ws63_native_connection_stats *out);
#endif
