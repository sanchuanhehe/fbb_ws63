#ifndef WS63_NATIVE_CRYPTO_TASKS_H
#define WS63_NATIVE_CRYPTO_TASKS_H
#include "ws63_audio.h"
/* Internal RAM80B task custody only. Not a public audio handle, AES64B engine,
 * owner-message/free-dispatch or future-producer fence. No payload cache. */
typedef struct { uint32_t slot,serial; } ws63_crypto_task_token;
typedef struct {void *first,*last;uint32_t count;} ws63_crypto_queue;
typedef struct {
    uint32_t requested,allocated,published,completed,cancelled,abandoned,freed;
    uint32_t allocation_failed,pending,high,producing,callbacks,notifications;
    uint32_t cancel_requests,deferred,rejected,faults,serial;
    long producer_tid,consumer_tid;
    uint32_t queue_count,state,triggered;
} ws63_native_crypto_tasks_stats;
audio_result ws63_crypto_task_begin(uint32_t,uintptr_t,ws63_crypto_task_token *);
audio_result ws63_crypto_task_attach(ws63_crypto_task_token,void *);
audio_result ws63_crypto_task_publish(ws63_crypto_task_token);
void ws63_crypto_task_private_free(ws63_crypto_task_token,void *);
void ws63_crypto_task_allocation_failed(ws63_crypto_task_token);
void ws63_crypto_task_producer_end(ws63_crypto_task_token);
audio_result ws63_native_crypto_tasks_quiescent(void);
void ws63_native_crypto_tasks_get_stats(ws63_native_crypto_tasks_stats *);
#if defined(WS63_AUDIO_VENDOR_RECEIPT) || defined(WS63_AUDIO_VENDOR_BMIC_INPUT)
/* Non-mutating diagnostic. Caller holds the parent IRQ lock. */
int ws63_crypto_task_ac2_delivery_locked(uint16_t acb,uint32_t generation);
#endif
#endif
