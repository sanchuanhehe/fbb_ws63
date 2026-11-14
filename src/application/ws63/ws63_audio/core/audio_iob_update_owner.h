#ifndef AUDIO_IOB_UPDATE_OWNER_H
#define AUDIO_IOB_UPDATE_OWNER_H
#include "audio_iob_update.h"
#include "audio_iob_labels.h"

/* Serialized Host control owner for standard0x25/0x26. A backend is mandatory;
 * this module neither writes Controller memory nor supplies a successful stub.
 * All callbacks run with busy set: bounded, no application callbacks/reentry.
 * Labels and backend storage remain borrowed until full parent retirement. */
typedef struct {
    uint32_t generation,iso_epoch,old_revision,new_revision,effective_tick,crypto_epoch;
    uint64_t last_old_group,tx_identity_before,tx_identity_after,rx_identity_before,rx_identity_after;
    uint8_t establish[56]; /* actual post-install readback, canonical0x22 shape */
} audio_iob_update_readback;
typedef struct {
    void *user;
    audio_result (*clock)(void *,uint64_t *); /* actual owning Host clock, not a cached poll time */
    /* Pure preview from a REAL expanded old-schedule ordinal, never division
     * of a wrapped timestamp. choose fills standard0x26; resolve verifies it. */
    audio_result (*choose)(void *,const audio_iob_wire *,uint32_t,uint8_t,audio_iob_wire *,uint64_t *);
    audio_result (*resolve)(void *,const audio_iob_wire *,uint32_t,const audio_iob_wire *,uint64_t *);
    audio_result (*validate)(void *,const audio_iob_update_preparation *,uint32_t,uint64_t deadline_us);
    /* Non-OK transfers no packet ownership; native FSM publication must make
     * its own final live deadline/identity check, not rely on poll's old now. */
    audio_result (*send)(void *,uint16_t,const audio_iob_wire *,uint32_t procedure,uint64_t deadline_us);
    audio_result (*control_quiet)(void *);
    /* OK only accepts a future atomic install. Preserve PDU/nonce identity,
     * old/new timelines and old in-flight ownership. No init_sed shortcut.
     * retained=1 means references may exist even on error. Such an error must
     * cancel/drain, never retry the install. OK requires retained=1. The backend
     * checks the real protocol instant/deadline again at atomic publication. */
    audio_result (*arm)(void *,const audio_iob_update_preparation *,uint32_t,uint32_t,uint64_t deadline_us,uint8_t *retained);
    /* BUSY until actual native application + validated readback. Returned
     * counters are normalized local monotonic identities, NOT descriptor bits
     * or SDU success. Platform must prove their ABI and security continuity. */
    audio_result (*readback)(void *,audio_iob_update_readback *);
    audio_result (*cancel)(void *,uint32_t);
    /* Real fence for this update's timers/old resources/callbacks. Ongoing
     * new PCM is allowed; queued old events must not mutate the new revision. */
    audio_result (*retired)(void *,uint32_t);
} audio_iob_update_ops;
typedef enum { AUDIO_UPDATE_RX,AUDIO_UPDATE_TX_ACK,AUDIO_UPDATE_REJECT } audio_iob_update_event;
typedef struct {
    uint32_t generation,iso_epoch,sequence,old_revision,new_revision,committed_revision;
    audio_result result;
    uint8_t tag,applied,needs_parent_close; /* applied=validated readback;0 can mean UNKNOWN */
} audio_iob_update_result;
typedef struct {
    audio_iob_wire current,scratch,indication;
    audio_iob_update_preparation prepared;
    audio_iob_update_readback observed;
    audio_iob_labels *labels;
    audio_iob_update_ops ops;
    /* current.instant is the start of GLOBAL origin_group; commit advances
     * it only after actual readback AND old-reference retirement succeed. */
    uint64_t deadline_us,last_us,tx_identity_floor,rx_identity_floor,origin_group;
    uint32_t generation,iso_epoch,revision,crypto_epoch,sequence,procedure_revision;
    audio_result result;
    uint8_t bound,busy,role,active,finished,poisoned,needs_parent_close,tag;
    uint8_t sent,acked,received,prepared_valid,armed,applied,cancel_requested,negative,declined,identity_floor_valid;
    uint16_t tx_opcode;
} audio_iob_update_owner;

/* Initialize once on an actual accepted ISO schedule; not a wire capability.
 * generation/epoch are checked against the existing committed label owner.
 * Only full parent retirement permits storage reuse. */
audio_result audio_iob_update_bind(audio_iob_update_owner *,audio_iob_labels *,
    const audio_iob_wire *,uint32_t revision,uint32_t crypto_epoch,const audio_iob_update_ops *);
/* G initiates IND; T initiates REQ. A valid committed tag is required on both
 * paths. OK means asynchronous acceptance only, never parameter application. */
audio_result audio_iob_update_request(audio_iob_update_owner *,uint32_t generation,
    uint32_t iso_epoch,uint8_t tag,uint64_t now_us,uint64_t deadline_us);
audio_result audio_iob_update_on_event(audio_iob_update_owner *,uint32_t generation,
    uint32_t iso_epoch,uint32_t procedure,audio_iob_update_event,uint16_t,const audio_iob_wire *,uint64_t now_us,uint64_t deadline_us);
/* procedure is0 for wire RX. ACK/reject must carry the original send's local
 * token, captured with TX ownership at its producer, not looked up at delivery.
 * It is not added to the standard payload. A backend lacking this late-event
 * fence cannot enable the update owner. */
/* One submission/arm/query per call; fixed absolute <=2s deadline. Transport
 * ACK, arm acceptance, actual application and safe retirement stay separate.
 * Publication followed by ambiguous failure poisons owner and requires parent
 * cleanup, even if local resources later become quiet. No forced reclamation. */
audio_result audio_iob_update_poll(audio_iob_update_owner *,uint64_t now_us,int ready);
audio_result audio_iob_update_cancel(audio_iob_update_owner *,audio_result);
audio_result audio_iob_update_take(audio_iob_update_owner *,uint32_t,uint32_t,audio_iob_update_result *);
#endif
