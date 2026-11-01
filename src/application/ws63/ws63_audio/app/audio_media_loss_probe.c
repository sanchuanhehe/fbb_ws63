#include "audio_media_loss_probe.h"
#include "soc_osal.h"
#ifndef WS63_AUDIO_MEDIA_LOSS_PROBE
#error "This source is test-only and must not enter normal PCM builds"
#endif
static struct {
    uint32_t parent,generation,accepted,dropped;
    uint64_t start,end,first,last,max_gap;
    long owner;
    uint8_t claimed,armed,reported;
} probe;
static int owner(void)
{
    if(osal_in_interrupt())return 0;
    long tid=osal_get_current_tid();
    if(tid<=0 || (probe.claimed && probe.owner!=tid))return 0;
    if(!probe.claimed) { probe.owner=tid;probe.claimed=1; }
    return 1;
}
int audio_media_loss_probe_drop(uint32_t parent,uint32_t generation,uint64_t now)
{
    if(!owner() || !probe.armed || parent!=probe.parent || generation!=probe.generation ||
       now<probe.start || now>=probe.end)return 0;
    if(probe.last && now<probe.last)return 0;
    if(!probe.dropped)probe.first=now;
    else if(now-probe.last>probe.max_gap)probe.max_gap=now-probe.last;
    probe.last=now;++probe.dropped;return 1;
}
void audio_media_loss_probe_accepted(uint32_t parent,uint32_t generation,uint64_t now)
{
    if(!owner() || !parent || !generation || probe.armed || now>UINT64_MAX-1500000u)return;
    if(parent!=probe.parent || generation!=probe.generation) {
        probe.parent=parent;probe.generation=generation;probe.accepted=0;
    }
    if(++probe.accepted<20)return;
    probe.armed=1;probe.start=now;probe.end=now+1500000u;
    osal_printk("[AUDIOPCM] MEDIA_LOSS_ARM parent=%u generation=%u accepted=%u start_us=%llu end_us=%llu irq=0\r\n",
        parent,generation,probe.accepted,(unsigned long long)probe.start,(unsigned long long)probe.end);
}
void audio_media_loss_probe_report(uint32_t parent,uint32_t generation,audio_result reason,uint64_t now)
{
    if(!owner() || !probe.armed || probe.reported || parent!=probe.parent || generation!=probe.generation)return;
    probe.reported=1;
    osal_printk("[AUDIOPCM] MEDIA_LOSS_FAULT parent=%u generation=%u reason=%d dropped=%u first_us=%llu last_us=%llu max_gap_us=%llu fault_us=%llu irq=0\r\n",
        parent,generation,reason,probe.dropped,(unsigned long long)probe.first,(unsigned long long)probe.last,
        (unsigned long long)probe.max_gap,(unsigned long long)now);
}
