#ifndef WS63_NATIVE_CLOCK_H
#define WS63_NATIVE_CLOCK_H
#include "audio_radio_time.h"
#if defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET) && !defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
#error RX clock budget requires its bounded trace owner
#endif
/* Private pinned-ROM coarse latch transaction, bounded to256 busy reads.
 * Caller MUST hold IRQ exclusion and have validated a live bound parent.
 * Never call idle, from arbitrary application tasks, or to set either clock.
 * Only the low30bit coarse clock is interpreted; no fine phase, TCXO mapping,
 * oscillator bound, event origin or native resource permission is inferred.
 * Output untouched on failure. No shared mutable state/allocation/callback. */
audio_result ws63_native_clock_latch(uint32_t *);
#if defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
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
#if defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
enum { WS63_CLOCK_CONTINUE_NONE=0,WS63_CLOCK_CONTINUE_COMPLETE,
    WS63_CLOCK_CONTINUE_TIME,WS63_CLOCK_CONTINUE_INVALID,WS63_CLOCK_CONTINUE_LIMIT,
    WS63_CLOCK_CONTINUE_READOUT_BUSY };
#define WS63_CLOCK_ACQUISITION_US 1000u
#define WS63_CLOCK_HARD_POLLS 4096u
typedef struct {
    uint64_t checked_us;
    uint32_t busy_at_256;
    uint16_t checks;
    uint8_t stop,valid;
    uint32_t ready_word;
    uint8_t final_reads;
} ws63_clock_continuation;
/* Continue ONLY the caller's still-pending256-read transaction, under the SAME
 * IRQ exclusion. Never write/reissue/cancel the request. Each further MMIO is
 * preceded by a monotonic TCXO check against before_us+1000. A stopped clock
 * is additionally bounded by4096 status polls, not a physical timing bound.
 * After ready, one final MMIO read mirrors ROM13659e. Retain both words; a
 * busy final word fails closed, never reissue. This extra read is NOT a poll.
 * Clock output untouched on failure; admitted capture records terminal facts.
 * Caller must still validate the final bracket/reference/window before publish. */
audio_result ws63_native_clock_continue(uint32_t *,ws63_clock_latch_capture *,
    uint64_t before_us,ws63_clock_continuation *);
#endif
#ifdef WS63_AUDIO_PCM_CLOCK_DEADLINE
#define WS63_CLOCK_CAPTURE_TEXT "3"
#else
#define WS63_CLOCK_CAPTURE_TEXT "1"
#endif
#endif
#endif
