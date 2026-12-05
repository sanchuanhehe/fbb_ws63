#ifndef AUDIO_IOB_PLAN_H
#define AUDIO_IOB_PLAN_H
#include "audio_iob_wire.h"
#include "audio_radio_time.h"
#include "audio_iob_frame.h"

/* Section6.5.3.2 periodic traffic arithmetic, NOT a radio service or latency
 * proof. Spans use the negotiated reference/anchor and discard-cycle values;
 * source_span is the standard collection/reference span, not measured waiting.
 * A caller must still place individual service opportunities and deadlines. */
typedef struct {
    uint32_t collection_span_us,source_span_us,delivery_offset_us,discard_span_us;
    uint8_t sdus_per_group,pdus_per_sdu,required_new_pdus;
} audio_iob_periodic_budget;
/* Read-only measurement of one direction from ESTABLISH values (first=1,
 * second=0). Checks only periodic dimensions/encoded widths; unrelated wire
 * fields need not be populated. No AUDIO_MAX_SDU or native pool assertion:
 * 1440B arithmetic does not enable a1440B data path. Rejects nonintegral
 * periods or more than15 required new PDUs, the selected IND field limit.
 * Output unchanged on any failure; input/output must not overlap. */
audio_result audio_iob_periodic_measure(const audio_iob_wire *,unsigned first,
    audio_iob_periodic_budget *);
/* Explicit BUSINESS geometry for a proven/declared framed boundary. Wire PDU
 * remains its independent negotiated/model length, NOT a DATA quota. Same
 * period/FT/collection/delivery rules as legacy measure; SDU must match.
 * Geometry can come from extent_get for an explicit complete-PDU model.
 * Neither function supplies framing/native/PHY admission or proof flags. */
audio_result audio_iob_periodic_measure_geometry(const audio_iob_wire *,unsigned first,
    const audio_iob_periodic_geometry *,audio_iob_periodic_budget *);
/* Admit the existing single-SDU/PDU, BN1/FT1 wire timing model using the
 * encoded PDU limit. On success the source span is the reference delay. */
audio_result audio_iob_periodic_admit_single_wire(const audio_iob_wire *,unsigned first);
/* Validate the selected wire direction against a codec-validated single
 * fragment view. Requires one SDU/group, BN1 and FT1. Only admission is
 * returned; collection, native capacity, deadlines and ownership are separate. */
audio_result audio_iob_periodic_admit_single_view(const audio_iob_wire *,unsigned first,
    const audio_iob_periodic_view *);
/* Explicit periodic batch-counter origin, NOT a timestamp/nonce guarantee.
 * base is the first PDU counter of the ORIGINAL collection group, relative to
 * caller-verified origin. Do not pass an unverified retransmission/flush head.
 * Current native caller is the audited zero-origin BN1/FT1 path only.
 * Wider periodic layouts here are arithmetic, not native capacity admission. */
typedef struct audio_iob_periodic_identity {
    uint64_t counter,sdu,group;
    audio_radio_instant group_start,delivery;
    uint8_t ordinal,sdu_in_group,fragment,sdus_per_group,pdus_per_sdu;
} audio_iob_periodic_identity;
/* Requires BN exactly equal to the measured nonempty PDU demand. Validates
 *39bit counters, aligned group base and ordinal; output unchanged on failure.
 * Delivery is the standard G-radio target, NOT TCXO time or source generation.
 * No allocation/device/reference lookup, callback, admission or proof bits. */
audio_result audio_iob_periodic_identify(const audio_iob_wire *,unsigned first,
    uint64_t origin,uint64_t base,uint8_t ordinal,audio_iob_periodic_identity *);
/* origin remains the PDU counter origin. group_origin is the GLOBAL group
 * named by this wire.instant after an actual radio update; only radio times
 * subtract it. Counter/group/SDU identity is continuous. Before that anchor
 * returns STALE, without guessing a previous wire. No stream epoch reset or
 * support for changing aggregation/fragment geometry is implied. */
audio_result audio_iob_periodic_identify_at(const audio_iob_wire *,unsigned first,
    uint64_t origin,uint64_t group_origin,uint64_t base,uint8_t ordinal,audio_iob_periodic_identity *);
audio_result audio_iob_periodic_identify_geometry_at(const audio_iob_wire *,unsigned first,
    const audio_iob_periodic_geometry *,uint64_t origin,uint64_t group_origin,
    uint64_t base,uint8_t ordinal,audio_iob_periodic_identity *);

/* Standard fields normalized for a local single-member, periodic, unicast
 * Controller adapter. All times below are us, never native packed bitfields.
 * first/second are transmission order; TX/RX depend on BOTH G/T and the IND's
 * receiver_order. This must not be inferred from application client/server. */
typedef struct {
    uint32_t logical_id, crc_initial, period_us, max_frame_us, flush_us;
    /* Section6.5.2.2: maximum start-to-start offset already includes the
     * following gap and slot alignment. max_frame_us=offset-gap is the
     * conservative PHY frame budget, never the encoded offset itself. */
    uint32_t max_offset_us, following_gap_us;
    /* storage_bytes is the complete model PHY-data extent (PDU + MIC),
     * not necessarily the bytes residing in the Controller's input buffer.
     * buffer_bytes follows the explicitly selected input-buffer contract. */
    uint16_t sdu_max, pdu_max, storage_bytes, buffer_bytes;
    uint8_t frame, bandwidth, pilot, crc_type, feedback, new_packets, flush_groups;
    audio_iob_periodic_budget periodic;
} audio_iob_direction;
typedef struct {
    uint32_t generation, reference_sequence;
    uint32_t group_us, event_us, occupied_us, reserved_us;
    uint16_t group_ticks, event_ticks, intra_us, inter_us;
    uint8_t events, set_id, group_id, local_first;
    audio_radio_instant anchor; /* local RADIO GROUP START, not SDU delivery anchor */
    uint32_t reference_delay_us;
    audio_iob_direction tx,rx;
    /* Keep exact negotiated wire values, including ignored upper CRC24 bits,
     * for procedure identity/duplicate matching; do not re-encode normalized
     * direction fields as a changed peer configuration. */
    audio_iob_wire negotiated;
} audio_iob_plan;

/* Limits are supplied by a version-verified radio adapter, not advertised
 * capabilities. WS63 supplies a restricted standard GFSK airtime calculation;
 * hardware mapping and resource validation remain separate. The oracle includes MAC/PHY overhead,
 * CRC, feedback and MIC for this direction's maximum PDU and must return a
 * conservative upper bound, not a lower bound or average. It must be read-only,
 * bounded and return UNSUPPORTED for unverified combinations. A nominal bit
 * rate division is not a valid oracle. No allocation/scheduling in this call. */
typedef audio_result (*audio_iob_airtime)(void *user,const audio_iob_direction *,uint32_t *required_us);
enum {
    AUDIO_IOB_BUFFER_COMPLETE_PDU=0,
    /* Proven adapter boundary: one complete business SDU per native input.
     * This neither generates headers nor subtracts them from PHY airtime.
     * Fragmented inputs require their own mapping; never infer one here. */
    AUDIO_IOB_BUFFER_SINGLE_SDU=1
};
/* Pure length accounting, no encoding/MMIO/allocation. The selected PDU is
 * still the exact negotiated/model value; this does not determine its header
 * generator. Failure leaves output unchanged, including unsupported mappings. */
audio_result audio_iob_buffer_measure(uint32_t sdu,uint32_t pdu,uint8_t mic,
    uint8_t layout,uint16_t *buffer_bytes);
typedef struct {
    void *user; audio_iob_airtime airtime;
    uint16_t max_sdu, max_pdu, buffer_bytes, frame_mask;
    uint8_t bandwidth_mask, pilot_mask, crc_mask, mic_bytes;
    uint32_t parent_reserved_us, guard_us;
    uint8_t buffer_layout; /* default COMPLETE_PDU; native adapter opts in */
} audio_iob_limits;

/* Compile only ESTABLISH IND parameters, never raw REQ/RSP (+1 conventions
 * differ). Initially125us slots, periodic SDUs once/group
 * and unicast feedback. Equal directional IDs are not forbidden by this profile. Other valid standard modes return UNSUPPORTED.
 * Checks geometry, required new-PDU/event counts and reported airtime bounds
 * atomically. Event/new-PDU limits are necessary, not a per-frame service proof;
 * extra events must not be counted as extra guaranteed new traffic.
 * OK is a validated PLAN, not admission, resource reservation, authentication,
 * installed native fields, dispatch-time freshness, or established ISO. The
 * caller must still reserve against live ACB scheduling, install all fields,
 * revalidate timing and wait for actual native completion. No fallback to
 * native hardcoded values, truncation, private headers or synthetic success. */
audio_result audio_iob_plan_build(const audio_iob_wire *ind,uint8_t local_role,
    const audio_radio_reference *reference,uint32_t generation,uint64_t now_us,
    const audio_iob_limits *limits,audio_iob_plan *out);
#endif
