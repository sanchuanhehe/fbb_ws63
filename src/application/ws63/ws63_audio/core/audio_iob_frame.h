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
#endif
