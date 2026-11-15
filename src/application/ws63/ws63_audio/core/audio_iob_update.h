#ifndef AUDIO_IOB_UPDATE_H
#define AUDIO_IOB_UPDATE_H
#include "audio_iob_wire.h"
/* Explicit scope of the CURRENT phase-only installer, not standard legality
 * or final AUTO capability. accepted is the owner's immutable canonical56B
 * ESTABLISH cache. Compare every encoded parameter except its32bit instant
 * (bytes2..5 after set/group IDs). Tag/non-IND fields are not install fields.
 * No mutation/publication/reservation; the caller MUST separately recheck
 * current-cache identity, real timing, parent, security and resources. */
audio_result audio_iob_update_phase_match(const uint8_t accepted[56],const audio_iob_wire *candidate);

/* Standard7.3.2.41: instant is the LAST OLD group's start, not the new start.
 * Old slot4=125us only. Expanded ordinals belong to the exact native
 * installation; each schedule has an explicit origin within it. Never derive
 * an ordinal by dividing a wrapped clock distance or reset it on update.
 * No label registry, peer acceptance, fresh clock, lease or installation is
 * inferred. Caller serializes immutable inputs and owns their provenance. */
typedef struct {
    audio_iob_wire establish; /* normalized ESTABLISH at the effective start */
    uint64_t last_old_group;
    uint32_t last_old_tick,effective_tick,old_occupied_ticks,idle_ticks;
} audio_iob_update_preparation;

/* actual_parameters must be normalized by audio_iob_parameters_decode, not
 * raw RSP fields. parameter_opcode identifies their source (REQ G->T or RSP
 * T->G): the RSP's receiver_order is inverted for ESTABLISH's T receiver.
 * Verify set/group/tag and preserve logical lane IDs/physical order.
 * Check the old nominal event reservation ends by the new nominal start;
 * RX advance, parent placement and resource retirement need separate checks.
 * No assumption
 * that update_offset equals old/new period. Unsupported512/16/256 actual
 * counts never truncate to an ESTABLISH value. Atomic output, no heap/device/
 * callback/clock access. Inputs/output must not overlap.
 * This is preparation, not a state transition or execution permission. Feed
 * establish through the full PHY/parent/service/resource planner, obtain real
 * peer acceptance and recheck a fresh clock before any native publication.
 * Cannot use it to reset counters, nonces or retire old in-flight resources. */
audio_result audio_iob_update_prepare(const audio_iob_wire *current,uint64_t last_old_group,
    uint16_t parameter_opcode,const audio_iob_wire *actual_parameters,const audio_iob_wire *indication,
    audio_iob_update_preparation *out);
/* Same calculation after an actual update. current.instant belongs to the
 * GLOBAL native origin_group, not necessarily group0. Expanded event/EEQ and
 * packet identities never restart when the accepted schedule changes. The
 * legacy entry above is exactly origin0; neither function grants execution. */
audio_result audio_iob_update_prepare_at(const audio_iob_wire *current,uint64_t origin_group,
    uint64_t last_old_group,uint16_t parameter_opcode,const audio_iob_wire *actual_parameters,
    const audio_iob_wire *indication,audio_iob_update_preparation *out);
#endif
