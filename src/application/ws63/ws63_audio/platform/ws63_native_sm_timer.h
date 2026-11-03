#ifndef WS63_NATIVE_SM_TIMER_H
#define WS63_NATIVE_SM_TIMER_H
#include "ws63_native_hci_timer.h"
typedef struct {
    uint32_t created,create_failed,queued,executed,cancelled,deleted,stale,failures,pending,high,freed;
    long owner_tid;
} ws63_native_sm_timer_stats;
/* Selected SM timers use tagged immutable handles, not native timer nodes.
 * Return1 means selected/handled, including a retained failure. */
int ws63_native_sm_timer_add(void *,uint32_t,uint32_t,ws63_hci_timer_event,void *,uint32_t,void **);
int ws63_native_sm_timer_restart(void *,void *,uint32_t,uint32_t,ws63_hci_timer_event,void *,uint32_t,void **);
int ws63_native_sm_timer_delete(void *,int *);
int ws63_native_sm_timer_dispose(void **);
int ws63_native_sm_timer_fallback(void *,ws63_hci_timer_event,ws63_hci_timer_event,void *,uint32_t);
audio_result ws63_native_sm_timer_quiescent(void);
void ws63_native_sm_timer_get_stats(ws63_native_sm_timer_stats *);
#endif
