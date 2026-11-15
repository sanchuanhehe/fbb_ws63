#ifndef WS63_NATIVE_AES_QUIET_H
#define WS63_NATIVE_AES_QUIET_H
#include "ws63_audio.h"
/* Read-only native AES queue/state admission, NOT an allocator, engine,
 * callback, owner-message or future-producer lifetime fence. Boot counters. */
typedef struct {
    uint32_t checks,quiet,busy,invalid,uninitialized,context_errors,faults;
    uint32_t max_queued,queue_count,state,callback_bound,table_bound;
} ws63_native_aes_quiet_stats;
audio_result ws63_native_aes_quiescent(void);
void ws63_native_aes_quiet_get_stats(ws63_native_aes_quiet_stats *);
#endif
