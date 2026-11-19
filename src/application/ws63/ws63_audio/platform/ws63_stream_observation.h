#ifndef WS63_STREAM_OBSERVATION_H
#define WS63_STREAM_OBSERVATION_H
#include "ws63_audio_periodic.h"
#include "ws63_native_tx.h"
#if defined(WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE) && defined(WS63_AUDIO_PCM_BODY_RESTART)
#include "ws63_parent_crypto.h"
#endif
#ifdef WS63_AUDIO_PCM_RETAINED_RESTART
/* Two START/STOP boundaries only. Local identities, no material or addresses.
 * This does not freeze the Controller or promise future crypto validity. */
typedef struct {
    ws63_native_tx_checkpoint tx;
    uint64_t before_us,after_us;
    uint32_t parent,generation,native_epoch,crypto_epoch,rx_epoch;
    uint16_t acb;
    uint8_t role,associated,streaming,receiving,transmitting,stopped;
} ws63_retained_stream_observation;
#endif
/* Value-only STOP boundary. TX is paused/taken, assembler epochs archived;
 * native ISO/RX remains installed. This does NOT claim ISR/RF quiescence,
 * native descriptor release, a calibrated clock or a successful air outcome.
 * RX counters are parent-owner cumulative; TX counters belong to this stream. */
typedef struct {
    uint64_t captured_us,source_observed_us,source_after_us,source_counter;
    uint32_t parent,generation,native_epoch,rx_epoch;
    uint32_t tx_attempts,tx_accepted,tx_rejected,rx_mapped_total,clock_errors_total;
    uint64_t rx_accepted,rx_delivered,rx_expired,rx_cancelled;
    audio_periodic_causes causes;
    ws63_native_tx_capacity capacity;
    uint32_t rx_epochs;
    uint8_t source_valid;
#if defined(WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE) && defined(WS63_AUDIO_PCM_BODY_RESTART)
    audio_result identity_result;
    ws63_crypto_identity_progress identity;
#endif
} ws63_stopped_stream_observation;
#endif
