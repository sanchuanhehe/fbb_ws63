#ifndef AUDIO_RADIO_TIME_H
#define AUDIO_RADIO_TIME_H
#include "ws63_audio.h"

#define AUDIO_RADIO_MASK UINT32_C(0x3fffffff)
#define AUDIO_RADIO_TICK_US 125u
#define AUDIO_RADIO_REFERENCE_MAX_AGE_US 100000u
#define AUDIO_RADIO_PROJECTION_MAX_TICKS 8000u

/* Controller clock association, NOT calibrated application/TCXO time. The
 * observed TCXO timestamp only ages a sample; ISR latency is not a known bound.
 * G: local coarse clock identity. T: actual ACB sync packet observation.
 * No pointer, scheduler reservation, RX window advance, or native resource. */
typedef struct {
    uint32_t generation, sequence, remote_tick, local_tick, interval_ticks;
    uint16_t local_fine_us, event_count;
    uint8_t role;
    uint64_t observed_us;
} audio_radio_reference;
typedef struct { uint32_t coarse; uint16_t fine_us; } audio_radio_instant;

/* Map a future G coarse instant plus an explicit physical offset.
 * This arithmetic offset is NOT the standard SDU synchronization anchor delay.
 * Both the instant and delayed endpoint must be <=1s beyond the observation;
 * wrap is modular30-bit, half-range/old/zero leads are rejected. This is ONLY
 * arithmetic: it does not prove the instant is still future at radio dispatch,
 * reserve airtime, compensate drift, or authorize native IOB construction.
 * Output untouched on failure; caller must supply the live session generation. */
audio_result audio_radio_project(const audio_radio_reference *reference,
    uint32_t generation,uint64_t now_us,uint32_t instant,uint32_t physical_offset_us,
    audio_radio_instant *out);
/* Inverse local->G association, allowing either side of the reference, zero,
 * and wraps. Both endpoints must be within1s in microseconds. No drift/rate
 * estimate or uncertainty bound is invented: this is an offset projection
 * from a fresh observation, NOT calibrated application latency. The input is
 * the actual local point of interest; RX window advance must be handled by the
 * caller before comparison with a protocol instant. Output untouched on error. */
audio_result audio_radio_unproject(const audio_radio_reference *reference,
    uint32_t generation,uint64_t now_us,audio_radio_instant local,
    audio_radio_instant *out);

/* One real coarse latch bracketed by TCXO reads. remote is the projection of
 * local_tick+0fine using this exact reference; it is NOT the latch's unknown
 * phase within its125us tick, nor the ISR observation time. */
typedef struct {
    audio_radio_reference reference;
    audio_radio_instant remote;
    uint32_t local_tick;
    uint64_t before_us,after_us;
} audio_radio_task_sample;
/* Explicit CONDITIONAL model inputs, not proof that a bound is calibrated.
 * rate_error_ppm bounds TCXO-us per radio-us error; association_error_us
 * covers the G/local association in TCXO-equivalent us, read_error_us each
 * bracket endpoint. They are additive TCXO-domain terms, not raw PHY units.
 * The caller owns the evidence for these bounds. Zero is an explicit nominal
 * offset-only model, never an assertion of perfect oscillators/synchrony. */
typedef struct {
    uint32_t max_distance_us,rate_error_ppm,association_error_us,read_error_us;
} audio_radio_task_limits;
typedef struct {
    uint64_t earliest_us,latest_us;
    int64_t delta_us;
    uint32_t model_margin_us;
} audio_radio_task_window;
/* G target -> conditional TCXO window. Covers past/future targets and30bit
 * wraps, the entire125us coarse phase, capture/read uncertainty and explicit
 * model expansion. Validates the exact sample projection, generation and
 * freshness; out unchanged on failure. No clock read, allocation, callbacks,
 * calibration/proof bit or native admission. Inputs/output must not overlap. */
audio_result audio_radio_task_project(const audio_radio_task_sample *,uint32_t generation,
    uint64_t now_us,audio_radio_instant target,const audio_radio_task_limits *,audio_radio_task_window *);
/* Three endpoints of ONE immutable collection calculation. Same results and
 * first error as three sequential single projections, with one sample/limits
 * freshness and association check for the shared inputs. All outputs remain
 * untouched on failure. No persisted projection, clock read or relaxed bound;
 * inputs/output must not overlap. This is not a service/physical time proof. */
audio_result audio_radio_task_project3(const audio_radio_task_sample *,uint32_t generation,
    uint64_t now_us,const audio_radio_instant targets[3],const audio_radio_task_limits *,audio_radio_task_window out[3]);
#endif
