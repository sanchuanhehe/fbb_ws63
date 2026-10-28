#ifndef WS63_IOB_RX_H
#define WS63_IOB_RX_H
#include <stdint.h>

#define WS63_IOB_RX_CAPACITY 16u
#define WS63_IOB_RX_MAX_PAYLOAD 1532u

typedef struct {
    uint32_t generation;
    uint32_t coarse;
    uint16_t fine;
    uint16_t handle;
    uint16_t length;
    uint16_t status;
    uint16_t event_counter; /* Native RX event counter; copied, not a payload field. */
    volatile uint32_t guard_before;
    uint8_t payload[WS63_IOB_RX_MAX_PAYLOAD];
    volatile uint32_t guard_after;
} ws63_iob_rx_message;

typedef struct {
    uint32_t accepted, empty, errors, malformed, overflow;
    uint32_t queued, delivered, callback_in_irq, used, high_water;
    uint32_t attached, generation, guard_errors;
} ws63_iob_rx_stats;

typedef struct {
    uint32_t state, observations, updates, update_errors, invalid_time;
    uint32_t losses, reacquired, window_us, last_counter, max_gap;
    int32_t drift_ppm, innovation_us;
    uint32_t clock_adjustments, phase_injections;
    int32_t clock_shift;
    uint32_t scheduled_events, event_counter_wraps;
    uint32_t stale_injected, stale_rejected, stale_preserved;
    uint32_t stale_counter, stale_actual_coarse, stale_fault_coarse;
    uint32_t stale_before_coarse, stale_before_counter, stale_after_coarse, stale_after_counter;
} ws63_iob_sync_stats;
typedef struct {
    uint32_t event, counter, coarse, fine, rx_coarse, rx_fine, rx_counter, window_word;
} ws63_iob_sync_trace;
int ws63_iob_rx_get_sync_trace(uint16_t handle, uint32_t index, ws63_iob_sync_trace *trace);
/* Optional local-ABI synchronization candidate. Wide control is the default.
 * Enable only before the first event; state0=off,1=acquiring,2=tracking,3=lost.
 * No application code is run by the timing controller in IRQ context. */
int ws63_iob_rx_enable_tracking(uint16_t handle, uint16_t tracking_window_us);
void ws63_iob_rx_get_sync(uint16_t handle, ws63_iob_sync_stats *stats);
/* Diagnostic only: move the T window1500us until the lost-state recovery
 * clears the injected phase error. Does not fabricate RX observations. */
int ws63_iob_rx_inject_phase_loss(uint16_t handle);
/* Diagnostic fault: feed one actual RX observation to the synchronizer with
 * its coarse timestamp160ms old. Does not alter EM, payload or app timestamps. */
int ws63_iob_rx_inject_stale_timestamp(uint16_t handle);

/* Callback runs only in the iob_rx_host task. Message memory is borrowed until
 * callback return; copy it to retain it. Do not stop/drain this adapter from its
 * callback. The adapter owns the copied buffer and reclaims it after return. */
typedef void (*ws63_iob_rx_callback)(const ws63_iob_rx_message *message, void *context);
/* Optional task-context idle work, woken by native event completion even when
 * no payload arrives. Set only while detached; detach waits for it to finish. */
int ws63_iob_rx_set_idle_callback(void (*callback)(void *));
int ws63_iob_rx_init(ws63_iob_rx_callback callback, void *context);
/* Attach after native event creation, before its first scheduled event. */
int ws63_iob_rx_attach(uint16_t handle);
/* Call only after native stop acknowledgement has removed the environment.
 * Waits for queued callbacks to finish; a timeout retains adapter ownership. */
int ws63_iob_rx_detach(uint16_t handle, uint32_t timeout_ms);
int ws63_iob_rx_reset_stats(void);
void ws63_iob_rx_get_stats(ws63_iob_rx_stats *stats);
#endif
