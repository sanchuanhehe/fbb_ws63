#ifndef AUDIO_SYNC_WATCH_H
#define AUDIO_SYNC_WATCH_H
#include "ws63_audio.h"
/* Serialized owner-local supervision. Event numbers are native16-bit values;
 * step is events per group, not microseconds. Time is local monotonic TCXO.
 * Call observe only for a validated descriptor in the current group. Neither
 * packet delivery nor a producer callback is evidence of synchronization. */
typedef struct {
    uint64_t last_us,lost_us;
    uint32_t closed,missing,losses,recovered;
    uint16_t event;
    uint8_t step,active,observed,lost,expired;
} audio_sync_watch;
audio_result audio_sync_watch_event(audio_sync_watch *s,uint16_t event,uint8_t step,uint64_t now);
audio_result audio_sync_watch_observe(audio_sync_watch *s,uint16_t event,uint64_t now);
#endif
