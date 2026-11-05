#include "ws63_audio_distribution.h"
void audio_delivery_distribution_observe(audio_delivery_distribution *d,
    uint32_t generation,uint16_t sequence,uint64_t target,uint64_t cutoff,
    uint64_t observed,int metadata_valid)
{
    if(d->samples==UINT32_MAX){d->saturated=1;return;}
    int first=d->samples==d->invalid+d->early;
    if(!d->samples)d->first_generation=generation;
    d->last_generation=generation;++d->samples;
    if(!metadata_valid || !generation || cutoff<=target){++d->invalid;return;}
    if(observed<target){++d->early;return;}
    uint64_t delta=observed-target;
    unsigned bin=delta==0?0u:delta<250?1u:delta<500?2u:delta<1000?3u:
        delta<2000?4u:delta<4000?5u:delta<8000?6u:7u;
    ++d->bins[bin];if(observed>=cutoff)++d->cutoff;
    if(first || delta<d->min_us)d->min_us=delta;
    if(first || delta>d->max_us) {
        d->max_us=delta;d->max_generation=generation;d->max_sequence=sequence;
        d->max_target_us=target;d->max_observed_us=observed;
    }
}
