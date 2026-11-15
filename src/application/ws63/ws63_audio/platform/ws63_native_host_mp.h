#ifndef WS63_NATIVE_HOST_MP_H
#define WS63_NATIVE_HOST_MP_H
#include "ws63_audio.h"
/* The pinned ROM has ONE global MP workspace. Its task-owned loan spans
 * wrapped init through wrapped free return. No keys or scratch bytes are read.
 * Boot custody only: ROM-internal calls/future producers are not all fenced. */
typedef struct {
    uint32_t init_calls,init_returns,free_calls,free_returns,allocated,retired;
    uint32_t kernel_calls,kernel_freed,kernel_failed,last_kernel,pending;
    uint32_t checks,busy,faults,serial,phase,prefix,cache_state;
    long owner_tid;
} ws63_native_host_mp_stats;
audio_result ws63_native_host_mp_quiescent(void);
void ws63_native_host_mp_get_stats(ws63_native_host_mp_stats *);
/* handled=0 preserves unrelated allocations; handled=1 means an exact owned
 * allocation was returned to the real kernel, or retained on uncertainty. */
uint32_t ws63_native_host_mp_kernel_free(void *,void *,int *handled);
#endif
