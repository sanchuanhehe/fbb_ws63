#ifndef AUDIO_IOB_FRAME_H
#define AUDIO_IOB_FRAME_H
#include "ws63_audio.h"
#include <stddef.h>

/* SLE V2.2.0 7.3.3.3/.4 PERIODIC adaptation body only:
 * B0/B1 segmentation+N, then one group-local SDU ordinal byte, then N data
 * bytes. No type index, linked PDU/group prefix, MIC, CRC or PHY framing.
 * The caller must establish which of these the Controller generates/strips;
 * these functions do NOT authorize prepending bytes to the WS63 EM input.
 * SDU table specifies five bits; the figure's ambiguous bit5 is rejected as
 * unsupported, never assigned a guessed meaning. Aperiodic is unsupported.
 * No allocation, clock, MMIO, callback or global state. */
enum { AUDIO_IOB_PERIODIC_BODY_HEAD=3, AUDIO_IOB_DATA_MAX=2047 };
enum { AUDIO_IOB_SEG_COMPLETE=0, AUDIO_IOB_SEG_FIRST=1,
       AUDIO_IOB_SEG_MIDDLE=2, AUDIO_IOB_SEG_LAST=3 };
enum { AUDIO_IOB_PERIODIC_FRAGMENT_LIMIT=15 };
typedef struct {
    const uint8_t *data;
    uint16_t length;
    uint8_t segment,sdu_in_group;
} audio_iob_periodic_frame;

/* N counts only data; zero is legal. Exact decode extent, reserved bits and
 * aliases checked. Output/view/written unchanged on any failure. Encode does
 * not accept overlapping source/destination or output metadata. Decode borrows
 * the input body until the caller releases it; it does not transfer ownership.
 * Group-local ordinal is not a global audio sequence or a session identity. */
audio_result audio_iob_periodic_frame_encode(const audio_iob_periodic_frame *,
    uint8_t *body,size_t capacity,size_t *written);
audio_result audio_iob_periodic_frame_decode(const uint8_t *body,size_t length,
    audio_iob_periodic_frame *);

/* Both dimensions count BUSINESS DATA bytes, not native input, HCI, PHY or
 * wire fields with an unverified unit mapping. One fixed periodic SDU uses
 * ceil(max_sdu_bytes/max_fragment_data_bytes) PDUs, including empty tail PDUs
 * when actual SDU length is shorter. This is the existing periodic model's
 * fixed geometry, not DLI fragmentation or arbitrary variable PDU geometry. */
typedef struct {
    uint16_t max_sdu_bytes,max_fragment_data_bytes;
} audio_iob_periodic_geometry;
/* Explicit standard-layout MODEL: maximum_pdu counts the complete MAC PDU,
 * including applicable type/link/adaptation fields, excluding MIC/CRC/PHY.
 * This interpretation is selected by the caller, never inferred from a WS63
 * register, a private H value or a legacy wire quota. Version1 is periodic
 * only. linked and type_index select the standard's independent outer fields.
 * It does not identify who generates/strips them or authorize a native mode. */
typedef struct { uint8_t version,linked,type_index,mic_bytes; } audio_iob_periodic_layout;
typedef struct {
    audio_iob_periodic_geometry data;
    uint16_t pdu_limit,body_bytes,pdu_bytes,body_with_mic_bytes,phy_data_bytes;
    uint8_t outer_bytes,fragments;
} audio_iob_periodic_extent;
/* One shared shape/length result, no copy or allocation. body is exactly the
 * codec's3B head+DATA. pdu adds ONLY selected type/link fields. body_with_mic
 * is the candidate opaque BODY-native extent, not a universal descriptor ABI;
 * phy_data adds MIC to the complete PDU, CRC/PHY coding remain airtime inputs.
 * Maximum actual extent can be below the negotiated PDU limit for a short SDU.
 * Output unchanged on rejection, including aliases. Native capacity, framing
 * owner, parameter admission and full PHY limits are independent checks. */
audio_result audio_iob_periodic_extent_get(uint16_t maximum_sdu,uint16_t maximum_pdu,
    const audio_iob_periodic_layout *,audio_iob_periodic_extent *);
/* Borrowed DATA slice plus exactly the standard adaptation head. No payload
 * staging/copy, EM/address preparation or native-mode assertion. Entire source
 * SDU must stay immutable through its eventual owned-copy submit. */
typedef struct {
    const uint8_t *data;
    uint16_t length; /* business DATA only; native body would add sizeof(head) */
    uint16_t data_capacity; /* configured slice maximum, not current short N */
    uint8_t head[AUDIO_IOB_PERIODIC_BODY_HEAD];
    uint8_t fragments;
} audio_iob_periodic_view;
audio_result audio_iob_periodic_sdu_view(const audio_iob_periodic_geometry *,
    uint8_t sdu_in_group,unsigned fragment,const uint8_t *sdu,size_t length,audio_iob_periodic_view *);
/* The transport's cap limits the complete SDU, even when requesting only its
 * first view. SUCCESS returns that view and the validated total fragment count. */
audio_result audio_iob_periodic_sdu_view_bounded(const audio_iob_periodic_geometry *,
    uint8_t sdu_in_group,unsigned fragment,const uint8_t *sdu,size_t length,
    unsigned fragment_cap,audio_iob_periodic_view *);
typedef struct {
    uint16_t data_offset,data_capacity,body_capacity;
    uint8_t fragments,segment;
} audio_iob_periodic_shape;
/* Pure shared shape: TX and RX use the SAME segmentation rule. No Controller
 * capacity/admission/airtime, scheduling or supported-mode assertion. A body
 * capacity includes exactly the3B adaptation head, never an implicit MIC.
 * Output unchanged on failure; cannot alias geometry. */
audio_result audio_iob_periodic_shape_get(const audio_iob_periodic_geometry *,
    unsigned fragment,audio_iob_periodic_shape *);
/* Encode one selected PDU from a complete borrowed SDU (0..configured max).
 * No queue, cursor, allocation or implicit submit; the existing owner keeps
 * the SDU until all PDUs are safely handled. Valid geometry supplies the
 * fixed fragment count, segmentation and source offset, never side logs.
 * Even overlap with an UNSELECTED part of the SDU is rejected before writing,
 * so encoding one PDU cannot corrupt the next. No EM/alignment assumption is
 * introduced: a real backend must prove its buffer/layout/retirement contract.
 * Output/written and the entire SDU/geometry unchanged on failure. */
audio_result audio_iob_periodic_sdu_encode(const audio_iob_periodic_geometry *,
    uint8_t sdu_in_group,unsigned fragment,const uint8_t *sdu,size_t length,
    uint8_t *body,size_t capacity,size_t *written);
#endif
