#ifndef WS63_AUDIO_PERIODIC_H
#define WS63_AUDIO_PERIODIC_H
#include "ws63_audio.h"
/* T/XS10002-2025 6.5.3.2 periodic air-PDU assembly, NOT DLI fragmentation.
 * Caller supplies the independently verified extended air payload counter and
 * local assembly deadline. No sequence is read from payload bytes. Exactly
 * ceil(max_sdu/max_pdu) PDUs belong to one SDU; sequence is counter/fragments
 * modulo16 bits. These counters do not calibrate source-generation time.
 * One serialized task owns this object. Callback storage is borrowed until
 * return; reentry/reset from the callback is rejected. Stop from callbacks
 * must be asynchronous in the owning session. No allocations. */
#define AUDIO_PERIODIC_FRAGMENTS 15u
typedef struct {
    uint64_t group,deadline;
    uint16_t mask,lengths[AUDIO_PERIODIC_FRAGMENTS];
    uint8_t active;
    uint8_t bytes[AUDIO_MAX_SDU];
} audio_periodic_slot;
typedef struct {
    uint32_t accepted,delivered,duplicates,stale,invalid,expired,overflow,cancelled;
    uint16_t used,high_water;
} audio_periodic_stats;
typedef struct {
    audio_stream_handle stream;
    audio_callbacks callbacks;
    uint16_t max_sdu,max_pdu;
    uint8_t fragments,initialized,busy,have_highest;
    uint64_t highest,completed;
    audio_periodic_stats stats;
    audio_periodic_slot slots[AUDIO_RX_SLOTS];
} audio_periodic_rx;
/* Object must initially be zeroed. Reinitializing a live object is BUSY. */
audio_result audio_periodic_init(audio_periodic_rx *rx,audio_stream_handle stream,
    uint16_t max_sdu,uint16_t max_pdu,const audio_callbacks *callbacks);
audio_result audio_periodic_push(audio_periodic_rx *rx,uint32_t generation,
    uint64_t counter,const uint8_t *pdu,uint16_t length,uint64_t now_us,uint64_t deadline_us);
/* Expires only SDUs with at least one fragment. Whole missing SDUs require
 * the session's negotiated playout timeline; this assembler cannot infer them. */
audio_result audio_periodic_poll(audio_periodic_rx *rx,uint64_t now_us);
/* Cancels owned partial copies; no native references exist in this object. */
audio_result audio_periodic_stop(audio_periodic_rx *rx);
#endif
