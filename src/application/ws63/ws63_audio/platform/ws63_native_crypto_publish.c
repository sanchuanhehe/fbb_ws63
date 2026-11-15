#include <stdint.h>
#include <stddef.h>
#include "ws63_native_crypto_tasks.h"

/* Pinned enc_kd_sm3_ram task ABI, with private/public producer custody: native
 *80B task,16B inputs,52B tag,56B callback,60B active,61B algorithm and1B
 *message are unchanged. No key observation or additional payload queue. */
typedef void (*hash_callback)(const void *,uint32_t,uint32_t);
extern void *dts_malloc(uint32_t);
extern void *fsm_msg_alloc(uint32_t);
extern void fsm_msg_buf_free(void *);
extern int fsm_send_msg(uint32_t,uint32_t,uint32_t,void *);
extern void dts_disable_int(void),dts_enable_int(void);
extern void list_insert_back(void *,void *);
extern ws63_crypto_queue g_sm3_queue;
extern int memcpy_s(void *,size_t,const void *,size_t);
#ifndef WS63_AUDIO_NATIVE_TEST
_Static_assert(sizeof(void *)==4 && sizeof(hash_callback)==4,"Pinned Controller requires RV32");
#endif
static void word(uint8_t *p,uint32_t value)
{ for(unsigned n=0;n<4;n++)p[n]=(uint8_t)(value>>(8u*n)); }

void encrypt_set_hash_task(uint32_t algorithm,const void *first,const void *second,
    uint32_t tag,hash_callback callback)
{
    ws63_crypto_task_token token;
    if(ws63_crypto_task_begin(tag,(uintptr_t)callback,&token)!=AUDIO_OK)return;
    uint8_t *task=dts_malloc(80u);
    if(!task) {
        ws63_crypto_task_allocation_failed(token);ws63_crypto_task_producer_end(token);return;
    }
    if(ws63_crypto_task_attach(token,task)!=AUDIO_OK) {
        /* Unexpected native address/token collision: preserve uncertain owner.
         * The adapter latches a fault; never free another active allocation. */
        ws63_crypto_task_producer_end(token);return;
    }
    /* Preserve original secure-copy behavior and native callback/tag ABI. */
    (void)memcpy_s(task+4,16u,first,16u);
    (void)memcpy_s(task+20,16u,second,16u);
    word(task+52,tag);word(task+56,(uint32_t)(uintptr_t)callback);
    task[60]=0;task[61]=(uint8_t)algorithm;
    uint8_t *message=fsm_msg_alloc(1u);
    if(!message) {
        ws63_crypto_task_private_free(token,task);ws63_crypto_task_producer_end(token);return;
    }
    message[0]=0;
    dts_disable_int();
    audio_result published=ws63_crypto_task_publish(token);
    if(published==AUDIO_OK)list_insert_back(&g_sm3_queue,task);
    dts_enable_int();
    if(published!=AUDIO_OK) {
        fsm_msg_buf_free(message);ws63_crypto_task_private_free(token,task);
        ws63_crypto_task_producer_end(token);return;
    }
    /* Pinned sender takes the non-NULL payload into its native queue; it has
     *no later allocation/failure branch for this valid payload. Original
     *RAM task custody now spans the consumer/callback and actual free return.
     *This does NOT fence the AES engine, message dispatch or future submissions. */
    (void)fsm_send_msg(0x39ffffu,0x39ffffu,0xb004du,message);
    ws63_crypto_task_producer_end(token);
}
