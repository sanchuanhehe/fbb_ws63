#ifndef WS63_NATIVE_HCI_OWNER_H
#define WS63_NATIVE_HCI_OWNER_H
#include "ws63_audio.h"
/* PCM-only native command-node lifetime fence. Tracks parent update/reply and
 * classification commands, not all HCI work, Controller procedures or timers.
 * Callback observed != storage retired. Never frees or changes native data. */
typedef struct {
    uint32_t submitted,retired,removed,cleared,pending,high,faults;
    long owner_tid;
} ws63_native_hci_owner_stats;
audio_result ws63_native_hci_owner_quiescent(void);
void ws63_native_hci_owner_get_stats(ws63_native_hci_owner_stats *out);
/* Existing registered completion hook calls this before its native fallback.
 * During clear this identifies which nodes were actually visited, excluding
 * commands still waiting in the internal FSM queue. */
void ws63_native_hci_owner_completion(void *node);
#endif
