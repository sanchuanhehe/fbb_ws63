#ifndef WS63_AUDIO_MEDIA_H
#define WS63_AUDIO_MEDIA_H
#include "ws63_audio.h"

/* Ordered DLI-fragment assembly primitive. Each instance belongs to exactly
 * one connection+direction+generation. This is NOT an air-PDU defragmenter or
 * a wire-DLI parser: native wire dispatch/layout is still an M0 integration gate. */
typedef enum { AUDIO_FRAGMENT_COMPLETE, AUDIO_FRAGMENT_FIRST,
               AUDIO_FRAGMENT_MIDDLE, AUDIO_FRAGMENT_LAST } audio_fragment;
typedef struct {
    uint32_t generation;
    uint16_t sequence, expected, used;
    uint64_t deadline_us;
    uint8_t active;
    uint8_t bytes[AUDIO_MAX_SDU];
} audio_reassembly;
void audio_reassembly_reset(audio_reassembly *assembly, uint32_t generation);
audio_result audio_reassembly_push(audio_reassembly *assembly, uint32_t generation,
                                   audio_fragment fragment, uint16_t sequence,
                                   uint16_t total, const uint8_t *bytes, uint16_t length,
                                   uint64_t now_us, uint64_t deadline_us,
                                   const uint8_t **sdu, uint16_t *sdu_length);
int audio_reassembly_expire(audio_reassembly *assembly, uint64_t now_us);

/* A calibrated affine map, NOT a clock synchronizer. A platform must supply
 * a measured offset/rate and conservative uncertainty. Remote ticks here are
 * 32-bit microseconds (convert native 30-bit/125us+fine before this boundary).
 * Anchors have a <=10s validity horizon; rollover is handled modulo 2^32.
 * Samples before the anchor or outside the horizon are rejected, not guessed. */
typedef struct {
    uint64_t local_anchor_us;
    uint32_t remote_anchor_us, error_us, rate_error_ppm, horizon_us;
    int32_t rate_ppm;
    uint8_t valid;
} audio_clock_map;
audio_result audio_clock_calibrate(audio_clock_map *map, uint32_t remote_us, uint64_t local_us,
                                    int32_t rate_ppm, uint32_t error_us,
                                    uint32_t rate_error_ppm, uint32_t horizon_us);
audio_result audio_clock_convert(const audio_clock_map *map, uint32_t remote_us,
                                  uint64_t *local_us, uint32_t *error_us);
#endif
