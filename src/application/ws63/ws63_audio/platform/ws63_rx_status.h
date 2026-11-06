#ifndef WS63_RX_STATUS_H
#define WS63_RX_STATUS_H
#include <stdint.h>
#include <limits.h>
/* Pinned WS63 parser gates only, NOT named hardware error meanings.
 * Keep DONE and the native rejection mask; discard unrelated status bits. */
enum { WS63_RX_STATUS_BINS=8,WS63_RX_STATUS_MASK=0x3b3f,WS63_RX_STATUS_DONE=0x8000 };
typedef struct {
    uint32_t generation,descriptors,errors,missing_done,overflow,used,saturated;
} ws63_rx_status_summary;
typedef struct { uint32_t count;uint16_t signature,reserved; } ws63_rx_status_bin;
typedef struct { ws63_rx_status_summary summary;ws63_rx_status_bin bins[WS63_RX_STATUS_BINS]; } ws63_rx_status;
/* One bounded call under the owning channel's IRQ lock. Valid descriptors
 * never traverse bins; no clock, payload, register write, allocator or callback. */
static __attribute__((unused,noinline)) void ws63_rx_status_record(ws63_rx_status *s,uint16_t status)
{
    if(s->summary.used>WS63_RX_STATUS_BINS || s->summary.descriptors==UINT32_MAX){s->summary.saturated=1;return;}
    ++s->summary.descriptors;
    uint16_t signature=(uint16_t)(status&(WS63_RX_STATUS_MASK|WS63_RX_STATUS_DONE));
    if(signature==WS63_RX_STATUS_DONE)return;
    ++s->summary.errors;
    if(!(signature&WS63_RX_STATUS_DONE))++s->summary.missing_done;
    for(unsigned i=0;i<s->summary.used;i++)if(s->bins[i].signature==signature) {
        ++s->bins[i].count;return;
    }
    if(s->summary.used<WS63_RX_STATUS_BINS) {
        ws63_rx_status_bin *b=&s->bins[s->summary.used++];b->signature=signature;b->count=1;return;
    }
    /* Count unrepresented descriptors, not distinct signatures. Later hits
     * on an existing bin still count there after the dictionary fills. */
    ++s->summary.overflow;
}
#endif
