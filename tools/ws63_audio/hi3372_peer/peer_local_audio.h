#ifndef HI3372_PEER_LOCAL_AUDIO_H
#define HI3372_PEER_LOCAL_AUDIO_H
#include <stdint.h>
#include <stdbool.h>

/* One authenticated parent per boot. The SSAP read callback holds the CM
 * IRQ lock. It sees either the complete published pair or unconfigured APs. */
bool hi3372_local_ap_read_locked(uint32_t generation,uint16_t conn,uint8_t ap,
    uint8_t *out,uint16_t *length);
/* Serialized application task. Keep the two actual, accepted configuration
 * bodies in local direction order. Never derive a remote AP from a local ID. */
bool hi3372_local_accept(uint32_t generation,uint16_t conn,uint8_t local_ap,uint8_t remote_ap,
    uint8_t media,const uint8_t *request,uint16_t length);
bool hi3372_local_prepare(uint32_t generation,uint16_t conn,uint8_t local_media,uint8_t remote_media);
bool hi3372_local_associate(uint32_t generation,uint16_t conn);
bool hi3372_local_release(uint32_t generation,uint16_t conn);

#ifdef HI3372_NATIVE_MEDIA
/* The same AS task owns the methods, production, sink drain and removal. */
bool hi3372_local_start_member_locked(uint32_t gen,uint16_t conn,uint32_t *member);
bool hi3372_local_recheck_paths(uint32_t gen,uint16_t conn,uint32_t member);
bool hi3372_local_source_started(uint32_t gen,uint16_t conn);
bool hi3372_local_duplex(uint32_t gen,uint16_t conn);
bool hi3372_local_stop(uint32_t gen,uint16_t conn);
#ifdef HI3372_MEDIA_RESTART
/* Single AS task, after local and remote STOP and before the next START. */
bool hi3372_local_rearm(uint32_t gen,uint16_t conn,uint32_t member);
#endif
bool hi3372_local_quiet(uint32_t gen,uint16_t conn);
/* AS task, IRQ lock held. Caller separately verifies the same CM disconnect,
 * member DOWN and both cancelled path borrows. This read does not retire them. */
bool hi3372_local_fault_quiet_locked(uint32_t gen,uint16_t conn,uint16_t member,
    uint32_t *accepted,uint32_t *initial_credit);
/* Only after checking the same AS owner, generation, connection and member
 * under this lock. Each source window must have stopped producing. */
#ifdef HI3372_MEDIA_RESTART
typedef uint32_t hi3372_local_tx_mask[2*((300+31)/32)];
#else
typedef uint32_t hi3372_local_tx_mask[(300+31)/32];
#endif
bool hi3372_local_fault_tx_matches_locked(const hi3372_local_tx_mask *bits);
enum hi3372_media_phase {
    MEDIA_SOURCE_LINKED=1, MEDIA_DUPLEX_EXIT, MEDIA_LOCAL_STOP_EXIT, MEDIA_PEER_STOP_EXIT
};
void hi3372_local_sample(uint32_t gen,uint16_t conn,enum hi3372_media_phase phase);
#endif
#endif
