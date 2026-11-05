#ifndef AUDIO_DISTRIBUTION_REPORT_H
#define AUDIO_DISTRIBUTION_REPORT_H
#include "ws63_audio_distribution.h"
#include "soc_osal.h"
/* Cold serialized reports only. Shared field contract; no clock, payload or
 * ownership changes. Keep printk's frame off live OPEN/RX callback paths. */
static __attribute__((noinline,unused)) void audio_distribution_report(const char *prefix,
    const char *tag,const char *scope,uint32_t parent,uint32_t generation,uint32_t epoch,
    const audio_delivery_distribution *d)
{
    osal_printk("[%s] %s version=1 parent=%u generation=%u epoch=%u first_generation=%u last_generation=%u samples=%u invalid=%u early=%u cutoff=%u saturated=%u min_us=%llu max_us=%llu b0=%u b1=%u b2=%u b3=%u b4=%u b5=%u b6=%u b7=%u max_generation=%u max_sequence=%u max_target_us=%llu max_observed_us=%llu scope=%s physical_bound_verified=0 irq=0\r\n",
        prefix,tag,parent,generation,epoch,d->first_generation,d->last_generation,
        d->samples,d->invalid,d->early,d->cutoff,d->saturated,
        (unsigned long long)d->min_us,(unsigned long long)d->max_us,
        d->bins[0],d->bins[1],d->bins[2],d->bins[3],d->bins[4],d->bins[5],d->bins[6],d->bins[7],
        d->max_generation,d->max_sequence,(unsigned long long)d->max_target_us,
        (unsigned long long)d->max_observed_us,scope);
}
#endif
