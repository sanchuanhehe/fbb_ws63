#ifndef WS63_NATIVE_AES_TASKS_H
#define WS63_NATIVE_AES_TASKS_H
#include "ws63_audio.h"
/* Native AES64 task custody. The original algorithm/ISR/native callback
 * affinity is retained. Not an engine/owner-message/future-producer fence. */
typedef struct {
    uint32_t requested,allocated,allocation_failed,published,completed,cancelled,abandoned,freed;
    uint32_t pending,producing,high,callbacks,irq_calls,empty_irqs,cancel_requests,deferred;
    uint32_t init_calls,binds,resets,deinits,rejected,faults,serial,bound;
    long owner_tid;
} ws63_native_aes_tasks_stats;
audio_result ws63_native_aes_tasks_quiescent(void);
void ws63_native_aes_tasks_get_stats(ws63_native_aes_tasks_stats *);
void ws63_native_aes_tasks_cancel(uint32_t);
void ws63_native_aes_submit(const void *,const void *,uint32_t,
    void (*)(const void *,uint32_t,uint32_t));
void ws63_native_aes_irq(void *,uint32_t);
/* 1=checked source binding, 2=acknowledged idle native deinit, 0=not ready. */
int ws63_native_aes_tasks_binding_mode(void);
int ws63_native_aes_in_native_callback(void);
#endif
