#ifndef AUDIO_MAP_TIMELINE_H
#define AUDIO_MAP_TIMELINE_H
#include "audio_radio_time.h"
#define AUDIO_MAP_HISTORY 4u
typedef struct {
    uint64_t observed_us;
    uint32_t revision,instant;
    uint8_t old_map[10],new_map[10],approved,settled;
} audio_map_transition;
typedef struct {
    audio_map_transition entries[AUDIO_MAP_HISTORY];
    uint8_t count,truncated;
    audio_result fault;
} audio_map_timeline;
typedef struct { uint32_t revision,instant;uint8_t map[10]; } audio_map_selection;
/* Caller serializes and validates each instant is within +/-1s of a fresh
 * real radio observation. observed_us is monotonic TCXO, not a wire clock.
 * Same revision updates the live transaction; old-map identity is immutable. */
audio_result audio_map_record(audio_map_timeline *,const audio_map_transition *);
/* A complete half-open on-air reservation must use one map. Input local/G
 * projection must be within +/-1s of NOW. Cross-instant BUSY and evicted history
 * STALE leave output unchanged. No guesses from an unACKed union map. */
audio_result audio_map_select(const audio_map_timeline *,audio_radio_instant begin,
    uint32_t span_us,uint64_t now_us,audio_map_selection *);
#endif
