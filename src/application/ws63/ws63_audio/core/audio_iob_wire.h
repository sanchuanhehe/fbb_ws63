#ifndef AUDIO_IOB_WIRE_H
#define AUDIO_IOB_WIRE_H
#include <stddef.h>
#include <stdint.h>
#include "ws63_audio.h"

/* T/XS 10002-2025 V2.2.0, sections 7.3.2.32,37..41. Payload ONLY:
 * no opcode, length, native FSM header, or private application header.
 * The older WS63 descriptor for 0x22 is NOT compatible with this format.
 * All values are wire values. In particular max_time/new_packets/flush are
 * raw fields: the standard's REQ/RSP tables use different +1 conventions.
 * Scheduling policy must interpret these with the opcode, not silently cast
 * this struct to the old Controller layout. This codec starts no link. */
enum {
    AUDIO_IOB_TERMINATE=0x1e, AUDIO_IOB_ESTABLISH=0x22,
    AUDIO_IOB_PARAMETERS_REQ=0x23, AUDIO_IOB_PARAMETERS_RSP=0x24,
    AUDIO_IOB_UPDATE_REQ=0x25, AUDIO_IOB_UPDATE_IND=0x26,
    AUDIO_IOB_WIRE_MAX=56
};
typedef struct {
    uint32_t set_id, group_id, instant, group_interval, event_interval;
    uint32_t intra_us, inter_us, events, anchor_delay_us, reference_delay_us;
    uint32_t slot, tag, receiver_order, first_adaptation, second_adaptation;
    uint32_t first_id, second_id, first_frame, second_frame;
    uint32_t first_bw, second_bw, first_pilot, second_pilot;
    uint32_t first_sdu, second_sdu, first_period_us, second_period_us;
    uint32_t first_pdu, second_pdu, first_max_time, second_max_time;
    uint32_t first_new_packets, second_new_packets, first_crc, second_crc;
    uint32_t first_flush, second_flush, first_crc_type, second_crc_type;
    uint32_t first_feedback, second_feedback, update_offset, logical_id, reason;
} audio_iob_wire;

size_t audio_iob_wire_size(uint16_t opcode);
/* Exact input length; no partial output on error, including aliased buffers.
 * Width/reserved/enumerated value checks only, NOT admission, security, radio
 * capacity, instant freshness, association, or supported PCM validation. */
audio_result audio_iob_wire_decode(uint16_t opcode, const uint8_t *payload,
    size_t length, audio_iob_wire *out);
audio_result audio_iob_wire_encode(uint16_t opcode, const audio_iob_wire *value,
    uint8_t *payload, size_t capacity, size_t *written);
/* Both ESTABLISH values must encode legally. Compare every encoded field
 * except instant, using the SAME schema as the codec; non-ESTABLISH members
 * (tag/update_offset/logical_id/reason) are ignored. No encoding, mutation or
 * cross-call cache. Pure shape check only, not update/instant/live admission. */
audio_result audio_iob_wire_establish_phase_match(const audio_iob_wire *before,
    const audio_iob_wire *after);

/* Parameter exchange only (0x23/0x24), with ACTUAL counts in the value:
 * REQ flush=raw+1; RSP max_time/new_packets/flush=raw+1. The raw codec above
 * keeps its existing wire-value ABI. A valid RSP can represent512 slots,
 *16 new packets or256 flush groups; this does NOT enable those native modes
 * or make them encodable in ESTABLISH. Only counts are normalized:
 * receiver_order still describes THIS message's receiver, not a G/T identity.
 * No negotiation/acceptance is implied.
 * Exact lengths, byte aliasing and atomic failure follow the raw codec. */
audio_result audio_iob_parameters_decode(uint16_t opcode,const uint8_t *payload,
    size_t length,audio_iob_wire *actual);
audio_result audio_iob_parameters_encode(uint16_t opcode,const audio_iob_wire *actual,
    uint8_t *payload,size_t capacity,size_t *written);
#endif
