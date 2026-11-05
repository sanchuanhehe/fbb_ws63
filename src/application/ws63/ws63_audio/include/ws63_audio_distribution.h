#ifndef WS63_AUDIO_DISTRIBUTION_H
#define WS63_AUDIO_DISTRIBUTION_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Serialized owner, zero-initialized. Bounded metadata, no allocation/clock
 * reads. Local execution-target deviation, NEVER a physical r1/E2E bound.
 * bins: [0], [1,249], [250,499], [500,999], [1000,1999], [2000,3999],
 * [4000,7999], [8000,UINT64_MAX]. Early/invalid are separate partitions.
 * cutoff is a subset of nonnegative observations, using each SDU's cutoff;
 * the bin edges are observation ranges, not standard tolerances.
 * Freeze at UINT32_MAX attempts; saturated means coverage is incomplete. */
typedef struct {
    uint64_t min_us,max_us,max_target_us,max_observed_us;
    uint32_t samples,invalid,early,cutoff,saturated,bins[8];
    uint32_t first_generation,last_generation,max_generation;
    uint16_t max_sequence;
} audio_delivery_distribution;
void audio_delivery_distribution_observe(audio_delivery_distribution *,
    uint32_t generation,uint16_t sequence,uint64_t target,uint64_t cutoff,
    uint64_t observed,int metadata_valid);
#ifdef __cplusplus
}
#endif
#endif
