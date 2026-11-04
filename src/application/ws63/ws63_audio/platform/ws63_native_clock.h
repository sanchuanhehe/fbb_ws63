#ifndef WS63_NATIVE_CLOCK_H
#define WS63_NATIVE_CLOCK_H
#include "audio_radio_time.h"
/* Private pinned-ROM coarse latch transaction, bounded to256 busy reads.
 * Caller MUST hold IRQ exclusion and have validated a live bound parent.
 * Never call idle, from arbitrary application tasks, or to set either clock.
 * Only the low30bit coarse clock is interpreted; no fine phase, TCXO mapping,
 * oscillator bound, event origin or native resource permission is inferred.
 * Output untouched on failure. No shared mutable state/allocation/callback. */
audio_result ws63_native_clock_latch(uint32_t *);
#endif
