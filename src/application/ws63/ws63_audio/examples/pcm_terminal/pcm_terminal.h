#ifndef PCM_TERMINAL_H
#define PCM_TERMINAL_H

#include "ws63_audio.h"
#include <stdbool.h>
#include <stddef.h>

/* Zero-initialize once. The Host supplies context and serializes this example
 * with its callbacks. No native handles or media buffers live here. */
typedef struct {
    audio_context *context;
    audio_stream_handle tx, rx;
    bool waiting, host_fault;
    audio_result failure;
    /* Read tail_result only with a nonzero stopped_generation. */
    uint32_t stopped_generation;
    audio_result tail_result;
    uint32_t last_ticket, tx_completed, tx_unconfirmed, tx_cancelled, tx_failed;
    uint32_t tx_expired;
    uint32_t received, consumed, missing;
    uint16_t receive_peak, play_peak;
    /* Optional per-ticket notification on the same Host task. */
    void (*retired)(void *user, audio_stream_handle stream, uint32_t ticket, audio_result result);
    void *retired_user;
    /* Optional sink on the same task. Borrowed PCM expires on return. */
    void (*play)(void *user, audio_stream_handle stream, const uint8_t *pcm, uint16_t length,
                 uint16_t sequence, uint64_t due_us, int missing);
    void *play_user;
} pcm_terminal;

audio_callbacks pcm_terminal_callbacks(pcm_terminal *terminal);

/* Call once per Host turn, outside callbacks. BUSY means wait for the owner
 * to make progress. OK means the requested state has been reached. */
audio_result pcm_terminal_step(pcm_terminal *terminal, audio_state target);
/* Pass the complete byte count from the source, without narrowing it first. */
audio_result pcm_terminal_send(pcm_terminal *terminal, const uint8_t *pcm, size_t length,
                               uint64_t generated_us, uint32_t *ticket);

#endif
