#ifndef WS63_NATIVE_HCI_TIMER_H
#define WS63_NATIVE_HCI_TIMER_H
#include "ws63_audio.h"
#include "ws63_native_hci_security.h"
typedef void (*ws63_hci_timer_event)(void *,uint32_t,void *);
typedef struct {
    uint32_t created,create_failed,queued,executed,cancelled,deleted,stale,failures,pending,high;
    long owner_tid;
#ifdef WS63_AUDIO_PARENT_AUTH
    struct {uint32_t started,create_failed,finished,timeout;} security[WS63_HCI_SECURITY_COUNT];
#endif
} ws63_native_hci_timer_stats;
/* Return1 only when selected HCI allocation-failure timeout is owned here. */
int ws63_native_hci_timer_fallback(void *,ws63_hci_timer_event,ws63_hci_timer_event,void *,uint32_t);
audio_result ws63_native_hci_timer_quiescent(void);
void ws63_native_hci_timer_get_stats(ws63_native_hci_timer_stats *);
#endif
