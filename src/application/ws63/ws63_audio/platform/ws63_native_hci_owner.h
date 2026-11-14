#ifndef WS63_NATIVE_HCI_OWNER_H
#define WS63_NATIVE_HCI_OWNER_H
#include "ws63_audio.h"
/* PCM-only native command-node lifetime fence. Tracks parent update/reply and
 * classification commands and, in parent-auth builds, the pinned encryption
 * command. Not all HCI work, Controller procedures or future event producers.
 * Callback observed != storage retired. Never frees or changes native data. */
typedef struct {
    uint32_t submitted,retired,removed,cleared,pending,high,faults;
    long owner_tid;
#ifdef WS63_AUDIO_PARENT_AUTH
    uint32_t encryption_submitted,encryption_retired;
#endif
} ws63_native_hci_owner_stats;
/* Pinned pack_hci_gle_par a0 -> node+4; a2=0x11c03 is DIFFERENT metadata.
 * Native command manager masks the raw value to the16-bit timer opcode. */
#define WS63_HCI_ENCRYPT_RAW 0x119c03u
#define WS63_HCI_ENCRYPT_OPCODE 0x1c03u
audio_result ws63_native_hci_owner_quiescent(void);
void ws63_native_hci_owner_get_stats(ws63_native_hci_owner_stats *out);
/* Existing registered completion hook calls this before its native fallback.
 * During clear this identifies which nodes were actually visited, excluding
 * commands still waiting in the internal FSM queue. */
void ws63_native_hci_owner_completion(void *node);
/* Private command identity; claim only a unique selected native node whose
 * initial timer has not yet been published. Never export these to applications. */
audio_result ws63_native_hci_owner_timer_claim(uint16_t,void **,uint32_t *);
int ws63_native_hci_owner_timer_current(void *,uint32_t,uint16_t);
#endif
