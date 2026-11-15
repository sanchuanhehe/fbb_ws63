#ifndef WS63_NATIVE_CRYPTO_EPOCH_H
#define WS63_NATIVE_CRYPTO_EPOCH_H
#include "ws63_audio.h"
/* Parent KDF admission only. Persistent tombstone; reopening/rebinding is
 * deliberately unsupported until native future-source fencing is complete. */
typedef struct {
    uint32_t generation,acb,phase,binds,closed,retired,admitted,unscoped,foreign;
    uint32_t denied,callbacks,callback_blocked,faults;
    long owner_tid;
} ws63_native_crypto_epoch_stats;
audio_result ws63_crypto_epoch_bind(uint16_t,uint32_t);
audio_result ws63_crypto_epoch_close(uint16_t,uint32_t);
audio_result ws63_crypto_epoch_retire(uint16_t,uint32_t);
audio_result ws63_crypto_epoch_admit(uint32_t,uintptr_t,uint32_t *);
int ws63_crypto_epoch_current(uint32_t,uint32_t);
int ws63_crypto_epoch_callback(uint32_t,uint32_t);
void ws63_native_crypto_epoch_get_stats(ws63_native_crypto_epoch_stats *);
#endif
