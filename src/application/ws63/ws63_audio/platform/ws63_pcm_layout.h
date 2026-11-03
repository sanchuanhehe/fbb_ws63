#ifndef WS63_PCM_LAYOUT_H
#define WS63_PCM_LAYOUT_H
#include <stddef.h>
#include <stdint.h>
/* Explicit test build only. Two immutable samples per BOOT, not per stream.
 * Callers validate ownership and supply the available size of THEIR buffer.
 * Never follows an untrusted descriptor address or changes the data path. */
enum { WS63_LAYOUT_TX=0,WS63_LAYOUT_RX=1,WS63_LAYOUT_CAPACITY=648 };
typedef struct {
    uint64_t counter;
    uint32_t generation,ticket,epoch;
    uint16_t handle,index,buffer_offset,pd_buffer_offset;
    uint16_t raw_length,length,status,control,event;
} ws63_pcm_layout_meta;
void ws63_pcm_layout_capture(unsigned kind,const ws63_pcm_layout_meta *,
    const volatile uint8_t *buffer,size_t available);
/* Task-only, once after native media retirement. Seals missing slots as absent.
 * No CRC/format interpretation in ISR; bytes after length are raw observations,
 * not known-valid PCM/MIC. There is deliberately no reset/rearm API. */
void ws63_pcm_layout_report(void);
#endif
