#ifndef WS63_NATIVE_ECC_BOUNDARY_H
#define WS63_NATIVE_ECC_BOUNDARY_H
#include "ws63_audio.h"
/* Native ECC constructor/completion loans plus queue/state/scratch snapshot.
 * Not a kernel-free receipt, algorithm test, pending-message or future-source
 * fence. No key, result, payload or allocator pointer is exposed in stats. */
typedef struct {
    uint32_t init_calls,binds,submissions,submit_returns,done_calls,done_returns;
    uint32_t producing,completing,checks,quiet,busy,context_errors,faults;
    uint32_t max_queued,queue_count,state,scratch,bound,table_bound;
    long owner_tid;
} ws63_native_ecc_boundary_stats;
audio_result ws63_native_ecc_quiescent(void);
/* Original global init is allowed before ECC's first binding only while cold
 * native storage is empty. Reset/deinit still require the normal bound gate. */
audio_result ws63_native_ecc_lifecycle_ready(int cold_allowed);
void ws63_native_ecc_boundary_get_stats(ws63_native_ecc_boundary_stats *);
void ws63_native_ecc_submit(const void *,const void *,uint32_t,
    void (*)(const void *,uint32_t,uint32_t));
void ws63_native_ecc_done(void);
#endif
