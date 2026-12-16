#ifndef WS63_PARENT_CRYPTO_H
#define WS63_PARENT_CRYPTO_H
#include "ws63_audio.h"

/* Diagnostic boundaries only, never air/MIC results or permission to retry.
 * Parent origins record the actual first invalidating predicate before erase. */
enum {
    WS63_CRYPTO_ORIGIN_OTHER=1, WS63_CRYPTO_PARENT_GONE=10,
    WS63_CRYPTO_PARENT_SED=11, WS63_CRYPTO_PARENT_PROTECTION=12,
    WS63_CRYPTO_PARENT_AUTH=13, WS63_CRYPTO_PARENT_ENCRYPTION=14,
    WS63_CRYPTO_LIVE_PARENT=20, WS63_CRYPTO_LIVE_IDENTITY=21,
    WS63_CRYPTO_LIVE_CACHE=22, WS63_CRYPTO_CHILD_INACTIVE=30,
    WS63_CRYPTO_CHILD_HANDLE=31, WS63_CRYPTO_CHILD_EPOCH=32,
    WS63_CRYPTO_CHILD_ID=33, WS63_CRYPTO_CHILD_SED=34,
    WS63_CRYPTO_CHILD_ENV=35, WS63_CRYPTO_CHILD_ENV_CHANGED=36,
    WS63_CRYPTO_CHILD_TYPE=37, WS63_CRYPTO_CHILD_PROTECTION=38,
    WS63_CRYPTO_CHILD_SYNCWORD=39, WS63_CRYPTO_CHILD_READBACK=40
};

/* Non-secret, bounded observations. No key, IV, derived mask or native pointer.
 * Live checks count calls, not packets, successful airtime or peer delivery. */
typedef struct {
    uint32_t generation,epoch,id,attempted,installed,retired,task_checks,isr_checks,live_failures;
    uint16_t acb,iob,parent_protection,child_protection;
    uint8_t role,counters_zero,saturated;
    audio_result install_result,first_live_failure;
    uint64_t first_live_us;
    uint32_t first_live_reason,first_live_origin,first_invalidation_reason;
    uint8_t first_live_irq;
#ifdef WS63_AUDIO_PCM_GFSK2M_AC1
    uint16_t parent_selector,child_selector;
    uint32_t selector_checks,selector_diffs;
#endif
#ifdef WS63_AUDIO_VENDOR_INSTALL_CHECK
    /* Owner-only equality checks. An absent sample has no pass semantics. */
    uint32_t setup_checked,setup_matched,task_sampled,task_mismatch;
    uint64_t first_sample_us,last_sample_us;
#ifdef WS63_AUDIO_VENDOR_LINK_CHECK
    /* Public SED fields from the first check and aggregate boolean results.
     * No copy of either installed input, the mask or the basis. */
    uint32_t link_checks,link_unreadable,link_changed,selector_match,parent_match,child_match;
    uint32_t parent_sync,child_sync;
    uint16_t parent_control,child_control;
    uint8_t parent_sel168,parent_sel154,child_sel168,child_sel154;
#endif
#endif
#ifdef WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE
    uint32_t cache_installs,cache_hits,cache_misses,cache_rejected,cache_clears;
#endif
} ws63_parent_crypto_observation;

#ifdef WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE
/* Pure type1 identity, computed/revalidated by the cold constructor. No key
 * or IV; private owner storage, never telemetry. Every lookup matches all
 * inputs and every live check still reads native identities/cipher state. */
typedef struct {
    uint32_t generation,epoch,id,mask;
    uint16_t acb;
    uint8_t valid;
} ws63_crypto_identity_cache;
/* Read-only task observation of an owned retained child, no key/IV/mask.
 * Counts include task/ISR checks during installed ISO gaps, not only PCM.
 * Neither valid nor tuple_valid authorizes use of the child or proves SED
 * security. The ordinary live check must still run before every native use. */
typedef struct {
    uint64_t before_us,after_us;
    uint32_t epoch;
    uint16_t acb,handle;
    uint32_t valid,tuple_valid,installs,hits,misses,rejected,clears,task,isr,saturated;
} ws63_crypto_identity_progress;
audio_result ws63_parent_crypto_identity_progress_read(uint16_t acb,uint32_t parent,
    uint32_t epoch,uint16_t handle,ws63_crypto_identity_progress *out);
#endif

/* Private platform workspace. Never include bytes in telemetry/snapshots.
 * Copies of actual native setter inputs, NOT the SDK long-term link key.
 * One bound parent at a time; other parents keep their original native path.
 * No reuse until the full security producer fence is implemented. ISO inputs
 * stay private; installation requires a reserved, never-reused link identity.
 * This API alone neither schedules ISO nor declares secure PCM support. */
typedef struct {
    uint32_t generation;
    uint16_t acb;
    uint8_t bound,retired,key_seen,iv_seen,sealed,algorithm,iv_complete;
    audio_result fault;
    uint8_t session_key[16],iv_basis[8];
    uint32_t parent_mask,last_id,claim_epoch,claim_id;
    uint16_t iso_handle;
    uint8_t iso_active,claim_installed;
    void *iso_env;
#ifdef WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE
    ws63_crypto_identity_cache identity_cache;
#endif
    ws63_parent_crypto_observation observation;
} ws63_parent_crypto;
audio_result ws63_parent_crypto_bind(ws63_parent_crypto *,uint16_t,uint32_t);
audio_result ws63_parent_crypto_seal(ws63_parent_crypto *);
void ws63_parent_crypto_invalidate(ws63_parent_crypto *,audio_result);
/* Caller MUST first prove parent/native security record and queues retired. */
audio_result ws63_parent_crypto_retire(ws63_parent_crypto *);
int ws63_parent_crypto_cleared(const ws63_parent_crypto *);
/* Task-only copy from retained owner storage, including after private erasure. */
audio_result ws63_parent_crypto_observe(const ws63_parent_crypto *,ws63_parent_crypto_observation *);
/* Task-only current authenticated parent/material admission. */
audio_result ws63_parent_crypto_ready(uint16_t acb,uint32_t generation);
/* Private Host construction APIs. proposed=0 selects the next valid type1
 * logical ID; nonzero validates the peer ID. Strictly increasing IDs within
 * one native key/IV epoch, excluding the parent's actual IV mask. Failed
 * attempts burn IDs; same transaction may retry before installation only.
 * Output is unchanged on failure; finite namespace exhaustion is explicit. */
audio_result ws63_parent_crypto_reserve_iob(uint16_t acb,uint32_t generation,
    uint32_t transaction,uint32_t proposed,uint32_t *id);
/* Native constructor only, AFTER native SED initialization and BEFORE any
 * scheduler publication. Requires zero counters, type1/G-first role geometry.
 * No plaintext fallback. A failed/partially installed child remains owned. */
audio_result ws63_parent_crypto_install_iob(uint16_t acb,uint32_t generation,
    uint32_t transaction,uint32_t id,uint16_t iob,uint8_t role);
/* ISR: sealed task admission, native identities, epoch and cipher bits only;
 * task callers also recheck Host authentication/encryption. No Host list in ISR. */
audio_result ws63_parent_crypto_iob_live(uint16_t acb,uint32_t generation,
    uint32_t transaction,uint32_t id,uint16_t iob);
/* Only releases private child ownership after both native environments gone;
 * never resets the burned-ID watermark or a hardware payload counter. */
audio_result ws63_parent_crypto_retire_iob(uint16_t acb,uint32_t generation,
    uint32_t transaction,uint16_t iob);
/* Ownership query also succeeds for a faulted, partially installed child. */
int ws63_parent_crypto_iob_owned(uint16_t acb,uint32_t generation,
    uint32_t transaction,uint16_t iob);
#ifdef WS63_AUDIO_PCM_WRONG_KEY_ROLE
/* Negative-test count only; no key/IV bytes or mutation API. */
uint32_t ws63_parent_crypto_wrong_key_installs(void);
#endif
#endif
