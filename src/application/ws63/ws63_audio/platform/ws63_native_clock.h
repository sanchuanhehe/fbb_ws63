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
#ifdef WS63_AUDIO_PCM_CLOCK_CAPTURE
#if defined(__GNUC__) && !defined(__clang__)
#define WS63_CLOCK_CAPTURE_ENTRY __attribute__((noinline,noclone))
#else
#define WS63_CLOCK_CAPTURE_ENTRY __attribute__((noinline))
#endif
typedef struct {
    uint32_t initial,last;
    uint16_t polls;
    uint8_t requested,valid;
} ws63_clock_latch_capture;
/* Same transaction/budget. Record only values already read; no extra MMIO.
 * Capture is caller-owned, written once on terminal paths, no shared scratch.
 * Both outputs untouched on invalid out; clock output untouched on failure. */
audio_result ws63_native_clock_latch_observed(uint32_t *,ws63_clock_latch_capture *);
#endif
#endif
