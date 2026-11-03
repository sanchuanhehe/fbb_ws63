#ifndef WS63_PARENT_CRYPTO_H
#define WS63_PARENT_CRYPTO_H
#include "ws63_audio.h"

/* Private platform workspace. Never include bytes in telemetry/snapshots.
 * Copies of actual native setter inputs, NOT the SDK long-term link key.
 * One bound parent at a time; other parents keep their original native path.
 * No reuse until the full security producer fence is implemented. No ISO
 * installation/export API: nonce lifetime and secure airtime remain pending. */
typedef struct {
    uint32_t generation;
    uint16_t acb;
    uint8_t bound,retired,key_seen,iv_seen,sealed,algorithm;
    audio_result fault;
    uint8_t session_key[16],iv_basis[8];
} ws63_parent_crypto;
audio_result ws63_parent_crypto_bind(ws63_parent_crypto *,uint16_t,uint32_t);
audio_result ws63_parent_crypto_seal(ws63_parent_crypto *);
void ws63_parent_crypto_invalidate(ws63_parent_crypto *,audio_result);
/* Caller MUST first prove parent/native security record and queues retired. */
audio_result ws63_parent_crypto_retire(ws63_parent_crypto *);
int ws63_parent_crypto_cleared(const ws63_parent_crypto *);
#endif
