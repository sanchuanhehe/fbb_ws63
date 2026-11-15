#ifndef WS63_NATIVE_CRYPTO_MESSAGES_H
#define WS63_NATIVE_CRYPTO_MESSAGES_H
#include "ws63_audio.h"
/* Boot-global metadata for messages to/from native encrypt service0x39ffff.
 * No key/payload copy, native queue expansion or future-producer fence. */
typedef struct {
    uint32_t enrolled,redispatched,handlers,exceptions,framework_free,freed;
    uint32_t retained,free_failed,rejected,faults,pending,high,serial;
    uint32_t dispatch_calls,dispatching,freeing,queue_count,queue_selected;
    uint32_t scans,scan_incomplete,last_free;
    long owner_tid;
} ws63_native_crypto_messages_stats;
audio_result ws63_native_crypto_messages_quiescent(void);
void ws63_native_crypto_messages_get_stats(ws63_native_crypto_messages_stats *);
#endif
