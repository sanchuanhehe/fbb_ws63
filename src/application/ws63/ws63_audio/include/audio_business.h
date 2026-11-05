#ifndef AUDIO_BUSINESS_H
#define AUDIO_BUSINESS_H
#include "ws63_audio.h"

/* Internal configuration ABI v1/v2, NOT a standard wire packet or a supported
 * PCM capability declaration. Logical directions are mapped to G/T later. */
#define AUDIO_BUSINESS_VERSION 1u
#define AUDIO_BUSINESS_RECEIVE_VERSION 2u
#define AUDIO_BUSINESS_PERIODS 4u
#define AUDIO_BUSINESS_CANONICAL_BYTES 112u
#define AUDIO_BUSINESS_RECEIVE_CANONICAL_BYTES 120u
enum { AUDIO_PLAYOUT_FROM_DELIVERY=0, AUDIO_PLAYOUT_FROM_COMPLETION=1 };
typedef struct {
    uint32_t sample_rate_hz, period_us[AUDIO_BUSINESS_PERIODS], preferred_period_us;
    uint32_t deadline_us, playout_target_us, interruption_budget_us;
    uint16_t burst_sdu_limit;
    uint8_t enabled, valid_bits, channels, signed_samples, little_endian, period_count;
    /* v1 requires DELIVERY. v2 makes the nominal target's origin explicit;
     * COMPLETION means the owned assembler's before/after completion bracket,
     * not RF arrival, source generation or a fresh per-frame arrival timer. */
    uint8_t playout_origin;
} audio_business_direction;
typedef struct {
    uint32_t schema_version, revision;
    uint8_t required_bandwidth_mhz, security_required;
    /* v1 is quality locked; downgrade requires a future explicit allowlist. */
    uint8_t quality_locked;
    audio_business_direction direction[2];
} audio_business_contract;
typedef struct {
    uint32_t period_us, samples_per_channel, sdu_bytes;
} audio_business_period;
typedef struct {
    uint64_t payload_bits_per_second, payload_bytes_per_second;
    uint64_t burst_bytes_max;
    uint32_t max_sdu_bytes;
    uint8_t period_count;
    audio_business_period period[AUDIO_BUSINESS_PERIODS];
} audio_business_demand;
typedef struct {
    audio_business_contract normalized;
    audio_business_demand direction[2];
    uint64_t duplex_payload_bits_per_second;
} audio_business_plan;
typedef enum {
    AUDIO_BUSINESS_VALID, AUDIO_BUSINESS_BAD_VERSION, AUDIO_BUSINESS_BAD_CONTRACT,
    AUDIO_BUSINESS_BAD_FORMAT, AUDIO_BUSINESS_BAD_PERIOD, AUDIO_BUSINESS_FRACTIONAL_SAMPLE,
    AUDIO_BUSINESS_OVERFLOW, AUDIO_BUSINESS_BAD_DEADLINE
} audio_business_reason;
typedef struct { audio_business_reason reason; uint8_t direction, period; } audio_business_error;

/* Bounded pure preparation. Success means representable declared demand, NOT
 * radio/standard/peer/pool/deadline admission. Output unchanged on rejection.
 * PCM is compact signed little-endian16/24/32bit; no DMA padding in wire demand.
 * Unused periods/disabled directions are canonical zero, periods sorted.
 * Input/output/error must not overlap. No heap, clock, radio or policy mutation. */
audio_result audio_business_prepare(const audio_business_contract *,audio_business_plan *,audio_business_error *);
/* Canonical versioned little-endian bytes, excluding C padding. Call prepare
 * internally; external artifact SHA256 can identify this configuration, never
 * authorizes a transaction. No private header is added to PCM. */
audio_result audio_business_encode(const audio_business_contract *,uint8_t *,size_t,size_t *);
#endif
