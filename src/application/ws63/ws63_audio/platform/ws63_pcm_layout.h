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
#ifdef WS63_AUDIO_PCM_TX_ENVELOPE
/* One first-TX record per boot. These are native input/installed snapshots,
 * NOT decoded standard headers, an atomic hardware image, or an air result.
 * Callers hold the exact TX resource owner across each bounded copy. */
typedef struct {
    uint64_t counter,generated_us,accepted_us,programmed_us;
    uint32_t generation,source_generation,ticket,em_size;
    uint16_t handle,index,block,stride,original,offset,capacity,pd,sed,length;
    uint8_t role,env264,env265,new_packets;
} ws63_pcm_envelope_meta;
int ws63_pcm_envelope_wanted(void);
/* Invalid geometry is retained as an observation fault, never a media fault.
 * em is the validated whole Controller EM extent, node is owned RAM (8B).
 * No address in a descriptor is followed. */
void ws63_pcm_envelope_begin(const ws63_pcm_envelope_meta *,const volatile uint8_t *em,
    const uint8_t *node,uint64_t now);
int ws63_pcm_envelope_pending(uint16_t handle,uint32_t generation,uint32_t *ticket);
int ws63_pcm_envelope_bounds(uint32_t em_size,uint32_t block,uint16_t stride,
    uint16_t original,uint16_t offset,uint16_t capacity,uint32_t pd,uint32_t sed);
/* terminal reason:0=copy after original START;1=owner no longer in flight;
 *2=resource metadata changed. Missing/failed evidence never certifies framing.
 * owner supplies the same validated whole EM; no pointer survives the call. */
void ws63_pcm_envelope_installed(unsigned reason,const volatile uint8_t *em,
    uint16_t callback_event,uint16_t env_event,int native_result,uint64_t begin);
#ifdef WS63_AUDIO_PCM_TX_BLOCK_START
/* Two value-only records AFTER the real allocator free returned. before/after
 * were read from still-owned RAM before free; no freed pointer is followed. */
void ws63_pcm_envelope_buffer_freed(uint16_t handle,uint32_t generation,uint16_t index,
    uint16_t frame,uint16_t original,uint16_t before,uint16_t restored);
#endif
#endif
#ifdef WS63_AUDIO_PCM_RX_ENVELOPE
#ifndef WS63_AUDIO_PCM_TX_ENVELOPE
#error RX envelope requires the existing paired TX envelope diagnostic
#endif
/* Exactly the first checked RX copy already retained by PCM_LAYOUT. Capture
 * before the original RXPD free, under the same owner/IRQ exclusion. No raw
 * descriptor pointer is followed, no prefix before the RX block is read, and
 * this metadata is NOT a decoded standard SDU identity. No reset/rearm. */
typedef struct {
    ws63_pcm_layout_meta layout;
    uint32_t em_size,pd,sed;
    uint16_t buffer_size,sed_group;
    uint8_t role,metadata_valid,env264,env265;
} ws63_pcm_rx_envelope_meta;
int ws63_pcm_rx_envelope_wanted(void);
void ws63_pcm_rx_envelope_capture(const ws63_pcm_rx_envelope_meta *,const volatile uint8_t *em);
/* Raw identity audit, same explicit RX-envelope build and checked RXPD owner.
 * First checked copy plus native events253..258, at most8 scalar records per
 * boot. Word14 is deliberately UNCLASSIFIED; no standard group/SDU claim.
 * pd is exactly the caller-owned descriptor, not an address loaded from it.
 * No retained pointer, PCM copy, print, allocation or media decision. */
void ws63_pcm_rx_identity_capture(const ws63_pcm_layout_meta *,uint16_t sed_group,
    uint8_t role,uint8_t metadata_valid,const volatile uint8_t *pd,size_t available);
#endif
#endif
