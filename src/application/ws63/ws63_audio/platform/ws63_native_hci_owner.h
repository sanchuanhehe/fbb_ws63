#ifndef WS63_NATIVE_HCI_OWNER_H
#define WS63_NATIVE_HCI_OWNER_H
#include "ws63_audio.h"
#include "ws63_native_hci_security.h"
/* PCM-only native command-node lifetime fence. Tracks parent update/reply and
 * classification commands and, in parent-auth builds, four pinned security
 * commands. Not all HCI work, Controller procedures or future event producers.
 * Callback observed != storage retired. Never frees or changes native data. */
typedef struct {
    uint32_t submitted,retired,removed,cleared,pending,high,faults;
    long owner_tid;
#ifdef WS63_AUDIO_PARENT_AUTH
    struct { uint32_t submitted,retired; } security[WS63_HCI_SECURITY_COUNT];
#endif
} ws63_native_hci_owner_stats;
audio_result ws63_native_hci_owner_quiescent(void);
void ws63_native_hci_owner_get_stats(ws63_native_hci_owner_stats *out);
/* Existing registered completion hook calls this before its native fallback.
 * During clear this identifies which nodes were actually visited, excluding
 * commands still waiting in the internal FSM queue. */
void ws63_native_hci_owner_completion(void *node);
#if defined(WS63_AUDIO_VENDOR_AC1) || (defined(WS63_AUDIO_PCM_GFSK2M_AC1) && WS63_AUDIO_PCM_GFSK2M_AC1 == 2)
#define WS63_AUDIO_COLD_AC1_RESPONDER 1
/* Single cold, pre-discovery diagnostic. No live link reconfiguration. */
audio_result ws63_native_hci_select_ac1(uint32_t generation);
int ws63_native_hci_ac1_current(uint32_t generation);
#endif
#ifdef WS63_AUDIO_VENDOR_AC2
#if WS63_AUDIO_VENDOR_AC2 != 1 || defined(WS63_AUDIO_COLD_AC1_RESPONDER) || defined(WS63_AUDIO_PCM_GFSK2M_AC1)
#error "The stock AC2 responder cannot own an AC1 policy"
#endif
/* Only observe the native query and the untouched cold SM policy. */
audio_result ws63_native_hci_observe_ac2(uint32_t generation);
int ws63_native_hci_ac2_current(uint32_t generation);
#endif
/* Private command identity; claim only a unique selected native node whose
 * initial timer has not yet been published. Never export these to applications. */
audio_result ws63_native_hci_owner_timer_claim(uint16_t,void **,uint32_t *);
int ws63_native_hci_owner_timer_current(void *,uint32_t,uint16_t);
#endif
