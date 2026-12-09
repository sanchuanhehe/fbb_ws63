#ifndef WS63_CONTROLLER_CLOCK_H
#define WS63_CONTROLLER_CLOCK_H
#include "audio_radio_time.h"
#if defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK) && (!defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE) || !defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE) || defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET))
#error RX-only Controller source requires native capture/own trace, excludes other providers
#endif
#if defined(WS63_AUDIO_PCM_RX_LAST_GOOD) && !defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
#error Last-good SPAN policy requires the explicit RX-only Controller owner
#endif
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE
#define WS63_CONTROLLER_CLOCK_TEXT "2"
#define WS63_CONTROLLER_CLOCK_EXECUTE "1"
#else
#define WS63_CONTROLLER_CLOCK_TEXT "1"
#define WS63_CONTROLLER_CLOCK_EXECUTE "0"
#endif
/* Pinned native gle_isr's one existing clock call. Final-ELF audit must verify
 * the return offset, ROM callee and wrapper. No other caller supplies samples. */
#define WS63_CONTROLLER_CLOCK_RETURN_OFFSET 24u
/* Engineering observation limits, NOT physical clock uncertainty bounds. */
#define WS63_CONTROLLER_CLOCK_MAX_SPAN_US 1000u
#define WS63_CONTROLLER_CLOCK_MAX_AGE_US 15000u
enum { WS63_CC_OK,WS63_CC_EMPTY,WS63_CC_REFERENCE,WS63_CC_AGE,WS63_CC_PAIR,
       WS63_CC_PROJECT,WS63_CC_ADMISSION,WS63_CC_REASONS };
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
/* First failed predicate in the existing admission guard, not a usable clock.
 * Original ISR arguments only: no extra clock read/request or reference work. */
enum { WS63_PAIR_ZERO_BEFORE=1,WS63_PAIR_REVERSED,WS63_PAIR_SPAN,
       WS63_PAIR_COARSE,WS63_PAIR_SEQUENCE };
typedef struct {
    uint64_t before_us,after_us;
    uint32_t coarse,seen,sequence,condition;
} ws63_controller_pair_reject;
#endif
typedef struct {
    uint64_t now_us,before_us,after_us;
    uint32_t sequence,reference_sequence,current_reference,local_tick;
    uint32_t seen,stored,invalid;
    uint8_t reason,valid;
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
    /* Candidate, not a new sample or retagged reference. Consistency is only
     * a necessary coarse/TCXO check, never a calibrated physical error bound. */
    uint8_t retained_after_span,retained_consistent;
#endif
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
    ws63_controller_pair_reject rejected;
#endif
} ws63_controller_clock_trace;
/* ISR producer: private copies only; no Host lookup, callback, allocation,
 * radio MMIO, clock request or reference refresh. At most two bound parents. */
void ws63_native_llcp_clock_observed(uint32_t,uint64_t,uint64_t);
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
/* Last already-observed GLE ISR entry bracket. Raw diagnostic, NOT a clock
 * provider or a claim about the current callback's CPU time. No fresh latch. */
typedef struct {
    uint64_t before_us,after_us;
    uint32_t coarse,sequence;
    uint8_t saturated;
} ws63_gle_irq_clock;
/* ISR with IRQ exclusion only; exact native wrapper provenance is link-audited.
 * Empty/error leaves output unchanged. Does not follow a parent/reference. */
audio_result ws63_native_llcp_irq_clock_read(ws63_gle_irq_clock *);
#endif
/* Host-owner snapshot; out unchanged on ANY error. Trace is written only after
 * live-parent admission. Exact current reference sequence is required; an old
 * snapshot cannot cross a native ACB reference update. Never fall back to a
 * Host latch. The diagnostic caller must NOT use this as a physical error bound. */
audio_result ws63_native_llcp_controller_clock(uint16_t,uint32_t,
    audio_radio_task_sample *,ws63_controller_clock_trace *);
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
/* RX-only variant may return an already valid same-reference copy after SPAN.
 * TX and diagnostic callers keep the strict entry above. */
audio_result ws63_native_llcp_rx_controller_clock(uint16_t,uint32_t,
    audio_radio_task_sample *,ws63_controller_clock_trace *);
#endif
uint32_t __wrap_dts_gle_read_cur_clock(void);
#endif
#if defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE) && !defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE)
#error "Controller clock provider requires the pinned capture and owned metadata"
#endif
#endif
