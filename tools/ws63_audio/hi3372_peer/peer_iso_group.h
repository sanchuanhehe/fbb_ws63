#ifndef HI3372_PEER_ISO_GROUP_H
#define HI3372_PEER_ISO_GROUP_H
#include <stdbool.h>
#include <stdint.h>

/* The peer's existing application task owns one unicast set per boot.
 * The returned pair is used for both directions of the next AS transaction. */
bool hi3372_peer_iso_group_reserve(uint32_t generation, uint16_t conn);
bool hi3372_peer_iso_group_ids(uint32_t generation, uint16_t conn, uint8_t *set, uint8_t *group);
#ifdef HI3372_NATIVE_MEDIA
#include "pcm_path.h"
bool hi3372_peer_media_live_locked(uint32_t gen,uint16_t conn,uint8_t set,uint8_t slot,uint16_t member);
/* Serialized STOP owner under the existing IRQ lock, with new TX barred.
 * A matching credit count alone cannot authorize path teardown. */
bool hi3372_peer_media_drained_locked(uint32_t gen,uint16_t conn,uint16_t member,
    uint32_t accepted,uint32_t initial_credit,uint32_t *observed_credit);
#ifdef HI3372_MEDIA_RESTART
/* Same serialized AS owner after both STOPs, before committing the second
 * START. One successful transition per boot. No cleanup on failure. All
 * subsequent drain and fault accounting uses cumulative accepted counts. */
bool hi3372_peer_media_restart_locked(uint32_t gen,uint16_t conn,uint16_t member,
    uint32_t accepted_first,uint32_t initial_credit);
#ifdef HI3372_RESTART_SLOTS
/* Bind the second source once, on the retained installation. No controller write. */
bool hi3372_peer_media_slots_locked(uint32_t gen,uint16_t conn,uint16_t member,uint16_t base);
#endif
#endif
/* Serialized AS owner only. parent_down comes from the matching CM callback.
 * Cancels local offers without removing paths or claiming retirement. */
bool hi3372_peer_media_cancel_lost_locked(uint32_t gen,uint16_t conn,bool parent_down);
const struct hi3372_pcm_path *hi3372_peer_iso_borrow(uint32_t gen,uint16_t conn,
    uint8_t set,uint8_t slot,uint16_t member,enum hi3372_pcm_direction direction);
#endif
#ifdef HI3372_PEER_CONTROL
bool hi3372_peer_iso_paths_current(uint32_t generation,uint16_t conn,uint8_t set,uint8_t slot,uint16_t *handle);
#endif
bool hi3372_peer_iso_group_retire(uint32_t generation, uint16_t conn);
#ifdef HI3372_NATIVE_CONTROLLER_GROUP
#include "audio_service_wire.h"
bool hi3372_peer_iso_group_program(uint32_t generation, uint16_t conn, const audio_as_sle_qos *qos);
#endif
#ifdef HI3372_NATIVE_OPEN_CONTROL
#ifdef HI3372_NATIVE_HOST_SDU
/* One application task controls the linked member. Close before AS RELEASE,
 * including after partial setup. A timeout does not release ownership. */
bool hi3372_peer_iso_paths_open(uint32_t generation, uint16_t conn);
bool hi3372_peer_iso_paths_close(uint32_t generation, uint16_t conn);
#endif
bool hi3372_peer_iso_member_open(uint32_t generation, uint16_t conn);
bool hi3372_peer_iso_member_retire(uint32_t generation, uint16_t conn);
#ifdef HI3372_NATIVE_INCOMING_CONTROL
#ifdef HI3372_INCOMING_LABEL_OBSERVE
bool hi3372_peer_iso_arm_label_observation(uint32_t generation,uint16_t conn);
#endif
bool hi3372_peer_iso_incoming_arm(uint32_t generation,uint16_t conn,const audio_as_sle_qos *qos);
#endif
#endif
#ifdef HI3372_STOCK_ACB_OFFSET
/* One stock setup request after stack enable and before scanning. */
bool hi3372_peer_apply_stock_acb_offset(void);
#ifdef HI3372_STOCK_ACB_OFFSET_PHASE_CONTROL
bool hi3372_peer_stock_acb_offset_phase_retired(void);
#endif
#endif
#ifdef HI3372_STOCK_PEER_SCHEDULE
bool hi3372_peer_schedule_register(uint32_t generation, const uint8_t address[6]);
void hi3372_peer_schedule_finish(uint32_t generation, bool parent_quiet);
#endif
#endif
