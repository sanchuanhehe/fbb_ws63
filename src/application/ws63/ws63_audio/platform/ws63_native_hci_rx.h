#ifndef WS63_NATIVE_HCI_RX_H
#define WS63_NATIVE_HCI_RX_H
#include "ws63_audio.h"
/* PCM build only. Queue provenance, not proof of complete Host/controller
 * retirement. Native fragment storage remains owned by the original consumer. */
typedef struct {
    uint32_t queued,executed,discarded,cancelled,rejected,pending,high;
    uint32_t invalid,context_errors,epoch_exhausted;
    long producer_tid,consumer_tid;
    uint32_t link_removes,fragment_links,fragment_cleared,fragment_faults;
    long remove_tid;
} ws63_native_hci_rx_stats;
void ws63_native_hci_rx_retire(uint16_t acb);
void ws63_native_hci_rx_retire_all(void);
/* Called only AFTER the original native destructor returns. */
void ws63_native_hci_rx_retired(uint16_t acb);
void ws63_native_hci_rx_retired_all(void);
audio_result ws63_native_hci_rx_quiescent(uint16_t acb);
/* Conservative global queue/epoch fence when an early failed attempt never
 * acquired an ACB identity. Does not claim all Controller resources are free. */
audio_result ws63_native_hci_rx_all_quiescent(void);
void ws63_native_hci_rx_get_stats(ws63_native_hci_rx_stats *out);
/* Same bounded queue/parent epochs protect native23B parameter-update requests.
 * Counts end when the original Host consumer or cancel returns; downstream
 * HCI commands, LLCP procedure/timers and update notifications are NOT covered.
 * Shared quiescence above includes both queues. No interval activation claim. */
void ws63_native_parameter_queue_get_stats(ws63_native_hci_rx_stats *out);
#ifdef WS63_AUDIO_HCI_FRAGMENT_PROBE
void ws63_native_hci_fragment_free_observe(void *);
/* Diagnostic-only native reassembly retention, never a PCM/RF receive path. */
audio_result ws63_native_hci_fragment_probe(uint16_t acb);
audio_result ws63_native_hci_fragment_probe_report(void);
#endif
#endif
