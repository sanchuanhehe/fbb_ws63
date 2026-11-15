#ifndef WS63_PARENT_AUTH_H
#define WS63_PARENT_AUTH_H
#include "ws63_native_llcp.h"
#include "sle_connection_manager.h"
#include "ws63_parent_crypto.h"

/* One normal SDK pairing attempt on one live parent. Caller zero-initializes
 * and retains this storage through disconnect. No rearm/reuse: SDK security
 * callbacks carry no generation and the full SM late-producer fence is not
 * established yet. RETIRED is this adapter's drain, not whole-SM certification.
 * This API does not derive ISO keys or permit encrypted PCM. */
typedef enum { WS63_AUTH_IDLE, WS63_AUTH_ARMED, WS63_AUTH_WAITING,
    WS63_AUTH_CONFIRMED, WS63_AUTH_FAILED, WS63_AUTH_RETIRED } ws63_parent_auth_state;
#ifdef WS63_AUDIO_PCM_AUTH_BUDGET
/* Diagnostic samples only, no secret/native pointers or scheduling authority.
 * t0 before lock, t1 after lock, t2 guards, t3 queues, t4 observe, t5 seal,
 * t6 before restore, t7 after restore. Missing stages have clear mask bits. */
typedef struct {
    uint64_t t[8];
    uint32_t call,phase;
    audio_result result;
    uint8_t before,after,mask,invalid;
} ws63_auth_budget_record;
typedef struct {
    ws63_auth_budget_record last,maximum;
    uint64_t inner_max_us,outer_max_us,last_return_us;
    uint32_t attempts,valid,invalid,reentered,confirmed,waiting,other,media_valid;
    uint32_t bins[8],outer_serial,phase;
    uint8_t active,saturated;
} ws63_auth_budget;
#endif
typedef struct {
    ws63_parent_crypto material; /* private native SK/IV, never log/dump */
    ws63_iob_parent observed; /* owner workspace, not callback stack storage */
    sle_addr_t peer;
    long task;
    uint64_t requested_us,deadline_us,last_us,completed_us;
    uint32_t generation,api_status,auth_status,pair_status,foreign_callbacks;
    uint16_t connection,acb,protection;
    audio_result fault;
    ws63_parent_auth_state state;
    uint8_t issuing,initiator,auth_seen,pair_seen,notification_error;
    uint8_t crypto_algo,key_deriv_algo,integr_chk_ind,is_bond;
    uint8_t authenticated,encrypted,initial_authenticated,before_media,crypto_scope_bound;
#ifdef WS63_AUDIO_PCM_AUTH_BUDGET
    ws63_auth_budget budget; /* same retained parent owner, not a payload pool */
#endif
} ws63_parent_auth;
#ifdef WS63_AUDIO_PCM_AUTH_BUDGET
audio_result ws63_parent_auth_budget_phase(ws63_parent_auth *,unsigned);
/* Task-only copy; active/reentrant observations reject without changing out. */
audio_result ws63_parent_auth_budget_read(const ws63_parent_auth *,ws63_auth_budget *);
#endif
audio_result ws63_parent_auth_arm(ws63_parent_auth *,uint16_t connection,
    uint16_t acb,uint32_t generation,const sle_addr_t *peer);
/* Bind private material before exposing the peer service so an early remote
 * pairing cannot run before its material owner exists. Empty/retired media only;
 * errors and cancellation retain this mode for the same retirement barrier. */
audio_result ws63_parent_auth_arm_before_media(ws63_parent_auth *,uint16_t connection,
    uint16_t acb,uint32_t generation,const sle_addr_t *peer);
/* Requires actual audio service/native IOB retirement, not just RELEASE reply.
 * initiate=1 issues sle_pair_remote_device; 0 waits for the peer. Both use the
 * same 10s deadline. OK is request acceptance only. SDK link keys are not copied;
 * private native session material is owned separately until failure/retirement. */
audio_result ws63_parent_auth_begin(ws63_parent_auth *,int initiate,uint64_t now_us);
void ws63_parent_auth_notify(ws63_parent_auth *,uint16_t,const sle_addr_t *,errcode_t,
    const sle_auth_info_evt_t *);
void ws63_parent_auth_pair_notify(ws63_parent_auth *,uint16_t,const sle_addr_t *,errcode_t);
audio_result ws63_parent_auth_poll(ws63_parent_auth *,uint64_t now_us);
audio_result ws63_parent_auth_cancel(ws63_parent_auth *);
audio_result ws63_parent_auth_retire(ws63_parent_auth *);
#endif
