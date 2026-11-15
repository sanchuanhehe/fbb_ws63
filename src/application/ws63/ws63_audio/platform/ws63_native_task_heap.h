#ifndef WS63_NATIVE_TASK_HEAP_H
#define WS63_NATIVE_TASK_HEAP_H
#include "ws63_native_crypto_tasks.h"
/* One receipt inside each already owned task ticket. No allocation, payload
 * pool or new queue. Address identity is surrendered before kernel free. */
enum { WS63_HEAP_LIVE,WS63_HEAP_EXPECTED,WS63_HEAP_KERNEL,WS63_HEAP_OK,WS63_HEAP_FAILED };
typedef struct {void *base;uint8_t prefix,state;} ws63_task_heap_receipt;
typedef struct {uint32_t calls,freed,failed,blocked,irq,last_result;} ws63_task_heap_class;
typedef struct {ws63_task_heap_class ram,aes;uint32_t pending,faults;} ws63_native_task_heap_stats;
int ws63_task_heap_attach(ws63_task_heap_receipt *,void *);
int ws63_task_heap_prepare(ws63_task_heap_receipt *);
int ws63_task_heap_match(const ws63_task_heap_receipt *,void *);
int ws63_task_heap_claim(ws63_task_heap_receipt *,void *,void *,int);
int ws63_task_heap_finish(ws63_task_heap_receipt *,void *,uint32_t);
int ws63_task_heap_ok(const ws63_task_heap_receipt *);
/* Claim:0 unrelated,1 kernel loan started,-1 uncertain/rejected. Called with
 * IRQ exclusion. Finish uses immutable slot/serial, never a recycled address. */
int ws63_crypto_task_heap_claim(void *,void *,ws63_crypto_task_token *);
int ws63_crypto_task_heap_finish(ws63_crypto_task_token,void *,uint32_t);
int ws63_aes_task_heap_claim(void *,void *,ws63_crypto_task_token *);
int ws63_aes_task_heap_finish(ws63_crypto_task_token,void *,uint32_t);
uint32_t ws63_native_task_heap_free(void *,void *);
audio_result ws63_native_task_heap_quiescent(void);
void ws63_native_task_heap_get_stats(ws63_native_task_heap_stats *);
#endif
