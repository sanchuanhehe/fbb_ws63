#ifndef WS63_NATIVE_CRYPTO_WORKER_H
#define WS63_NATIVE_CRYPTO_WORKER_H
#include "ws63_audio.h"
/* Boot-global native crypto-worker handle custody, not a parent-generation,
 * AES engine, crypto task queue or future-message fence. One existing worker;
 * no new task, heap allocation, queue or key observation. */
typedef struct {
    uint32_t requested,allocated,create_failed,deleted,already_gone,freed;
    uint32_t pending,faults,rejected,last_delete,last_free,serial;
    long owner_tid;
} ws63_native_crypto_worker_stats;
audio_result ws63_native_crypto_worker_quiescent(void);
void ws63_native_crypto_worker_get_stats(ws63_native_crypto_worker_stats *);
#endif
