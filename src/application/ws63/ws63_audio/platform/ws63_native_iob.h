#ifndef WS63_NATIVE_IOB_H
#define WS63_NATIVE_IOB_H
#include <stdint.h>
#include "ws63_audio.h"

/* Version-pinned Controller integration API, not an application API. A bind
 * must come from successful normal ISO negotiation, with its parent ACB and
 * peer-visible 24-bit logical link id. Never derive the logical id from a
 * local SED handle. Current probe/manual anchors are not negotiation evidence. */
typedef struct {
    uint32_t generation, coarse;
    uint16_t handle, length, status, fine;
    uint8_t payload[AUDIO_MAX_SDU];
} ws63_native_rx;
typedef void (*ws63_native_rx_callback)(const ws63_native_rx *, void *user);
typedef struct {
    uint32_t queued, delivered, overflow, invalid, released, quarantined;
    uint32_t terminate_queued, terminate_failed, terminate_acked, terminate_received, callback_in_irq;
    uint16_t used, high_water;
} ws63_native_stats;
audio_result ws63_native_iob_init(ws63_native_rx_callback callback, void *user);
audio_result ws63_native_iob_bind(uint16_t iob, uint16_t acb, uint32_t logical_id, uint32_t generation);
/* RX-only installation for incremental data-path tests; DOES NOT enable LLCP
 * termination and is not evidence of a negotiated/standard ISO connection. */
audio_result ws63_native_iob_bind_rx(uint16_t iob, uint32_t generation);
audio_result ws63_native_iob_unbind(uint16_t iob);
audio_result ws63_native_iob_poll(void);
void ws63_native_iob_stats(ws63_native_stats *out);

/* Exact local symbol replacements; installed by the audited archive overlay.
 * No application callbacks or allocations in the RX interrupt path. */
void evt_task_gle_iob_process_rx_content_isr(void *env, uint8_t index, const void *event_info);
void lm_gle_send_llcp_iob_terminate_ind(uint16_t iob, uint8_t reason);
void lm_gle_iob_send_terminate_process(void *lm_env, uint16_t iob, uint8_t reason);
int __wrap_hci_gle_rx_icb_data(void *message, uint16_t transport_length);
void evt_task_gle_acb_tx_ack_tx_node(void *env, void *node, const void *txpd, uint32_t fsm_id);
int __wrap_lm_gle_llcp_terminate_act(void *message);
#endif
