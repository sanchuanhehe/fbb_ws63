#ifndef WS63_NATIVE_IOB_H
#define WS63_NATIVE_IOB_H
#include <stdint.h>
#include "ws63_audio.h"

/* Version-pinned Controller integration API, not an application API. A bind
 * must come from successful normal ISO negotiation, with its parent ACB and
 * peer-visible 24-bit logical link id. Never derive the logical id from a
 * local SED handle. Formal bind uses the parent LLCP session generation.
 * Current probe/manual anchors are not negotiation evidence. */
typedef struct {
    uint64_t native_base;
    uint32_t generation, coarse,stream_epoch;
    uint16_t handle, length, status, fine;
    uint16_t native_event,group_counter,air_control;
    uint8_t metadata_valid;
    uint8_t payload[AUDIO_MAX_SDU];
} ws63_native_rx;
typedef void (*ws63_native_rx_callback)(const ws63_native_rx *, void *user);
typedef struct {
    uint32_t queued, delivered, overflow, invalid, released, quarantined;
    uint32_t terminate_queued, terminate_failed, terminate_acked, terminate_received, callback_in_irq;
    uint32_t stale_rx, retired, valid_observation, invalid_observation, late_terminate_ack;
    uint32_t cascade_queued, cascade_alloc_failed;
    uint32_t runtime_faults,fault_stops,valid_frames;
    uint32_t rx_descriptors,rx_error_frames;
    uint16_t last_rx_status;
    uint16_t used, high_water;
    /* Raw descriptor diagnostics only: missing bit15 and mask0x3b3f may
     * overlap. Do not name these CRC/MIC or count valid_frames as PCM SDUs. */
    uint32_t rx_missing_done,rx_masked;
    uint16_t rx_error_or,rx_first_error;
} ws63_native_stats;
audio_result ws63_native_iob_init(ws63_native_rx_callback callback, void *user);
audio_result ws63_native_iob_bind(uint16_t iob, uint16_t acb, uint32_t logical_id, uint32_t generation);
/* RX-only installation for incremental data-path tests; DOES NOT enable LLCP
 * termination and is not evidence of a negotiated/standard ISO connection. */
audio_result ws63_native_iob_bind_rx(uint16_t iob, uint32_t generation);
audio_result ws63_native_iob_unbind(uint16_t iob);
/* Host-only monotonic RX barrier. ISR records capture this epoch under the same
 * lock; queued old records keep their original epoch. No wire fields changed.
 * Caller checks epoch before assembly/application delivery. Not clock sync. */
audio_result ws63_native_iob_rx_epoch(uint16_t iob,uint32_t generation,uint32_t epoch);
/* Asynchronous native FSM request; OK means enqueued, never stopped. Duplicate
 * requests return BUSY. signal_peer=0 is local cascade/cancel after parent loss.
 * Caller must await native destruction + drained RX/TX before unbind succeeds. */
audio_result ws63_native_iob_stop(uint16_t iob,uint32_t generation,uint8_t reason,int signal_peer);
/* Also queues bounded, retryable local child stops after native parent loss. */
audio_result ws63_native_iob_poll(void);
void ws63_native_iob_stats(ws63_native_stats *out);
/* Private per-binding terminal evidence, available until unbind: bit0 actual
 * peer termination dispatched, bit1 actual owned termination packet ACKed.
 * Return the latched runtime fault; absence/old generation never means success.
 * Task-only bounded snapshot; no native pointers or global counter inference. */
audio_result ws63_native_iob_terminal(uint16_t iob,uint32_t generation,uint8_t *flags);
typedef struct {
    uint32_t generation, coarse;
    uint16_t fine, status;
} ws63_native_iob_observation;
/* First full-error-checked native RX, including an empty radio frame. Task-only
 * observation, NOT application SDU reception, encryption or ISO data-path proof. */
audio_result ws63_native_iob_observed(uint16_t iob,uint32_t generation,
    ws63_native_iob_observation *out);
/* Native lifecycle hooks: invalidate before free, retain owned queued records
 * until the worker drains them. Retirement is asynchronous: a callback already
 * admitted may finish; unbind remains BUSY until it and queued records drain.
 * Parent TX ownership retires only after native
 * parent destruction completes, not merely on an API close/disconnect request. */
void ws63_native_iob_retire(uint16_t iob);
void ws63_native_iob_retire_all(void);
void ws63_native_iob_parent_retire(uint16_t acb,int complete);
/* ISR-safe fault publication; suppress new RX delivery and request bounded,
 * retryable native local stop from the Host worker. Never frees resources. */
void ws63_native_iob_fail(uint16_t iob,uint32_t generation,audio_result reason);
/* Internal admission guard for the bounded native data path; IRQ-safe. */
int ws63_native_iob_tx_live(uint16_t iob,uint32_t generation);

/* Exact local symbol replacements; installed by the audited archive overlay.
 * No application callbacks or allocations in the RX interrupt path. */
/* Native third argument is event_info+8's uint16 event counter, not a pointer. */
void evt_task_gle_iob_process_rx_content_isr(void *env, uint8_t index, uint16_t event_count);
void evt_task_gle_iob_connection_established(void *env, uint8_t index);
void evt_task_gle_iob_process_rx_desc_isr(void *env,uint8_t index,uint16_t event_count);
void lm_gle_send_llcp_iob_terminate_ind(uint16_t iob, uint8_t reason);
void lm_gle_iob_send_terminate_process(void *lm_env, uint16_t iob, uint8_t reason);
int __wrap_hci_gle_rx_icb_data(void *message, uint16_t transport_length);
void evt_task_gle_acb_tx_ack_tx_node(void *env, void *node, const void *txpd, uint32_t fsm_id);
int __wrap_lm_gle_llcp_terminate_act(void *message);
#endif
