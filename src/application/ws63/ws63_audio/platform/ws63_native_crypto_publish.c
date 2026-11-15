#include <stdint.h>
#include <stddef.h>

/* Pinned enc_kd_sm3_ram task ABI. Only change publication ordering: native
 *80B task,16B inputs,52B tag,56B callback,60B active,61B algorithm and1B
 *message are unchanged. No key observation or new queue/capacity. */
typedef void (*hash_callback)(const void *,uint32_t,uint32_t);
extern void *dts_malloc(uint32_t);
extern void dts_free(void *);
extern void *fsm_msg_alloc(uint32_t);
extern int fsm_send_msg(uint32_t,uint32_t,uint32_t,void *);
extern void dts_disable_int(void),dts_enable_int(void);
extern void list_insert_back(void *,void *);
extern uint8_t g_sm3_queue[];
extern int memcpy_s(void *,size_t,const void *,size_t);
#ifndef WS63_AUDIO_NATIVE_TEST
_Static_assert(sizeof(void *)==4 && sizeof(hash_callback)==4,"Pinned Controller requires RV32");
#endif
static void word(uint8_t *p,uint32_t value)
{ for(unsigned n=0;n<4;n++)p[n]=(uint8_t)(value>>(8u*n)); }

void encrypt_set_hash_task(uint32_t algorithm,const void *first,const void *second,
    uint32_t tag,hash_callback callback)
{
    uint8_t *task=dts_malloc(80u);
    if(!task)return;
    /* Preserve original secure-copy behavior and native callback/tag ABI. */
    (void)memcpy_s(task+4,16u,first,16u);
    (void)memcpy_s(task+20,16u,second,16u);
    word(task+52,tag);word(task+56,(uint32_t)(uintptr_t)callback);
    task[60]=0;task[61]=(uint8_t)algorithm;
    uint8_t *message=fsm_msg_alloc(1u);
    if(!message) {dts_free(task);return;} /* still private, never linked */
    message[0]=0;
    dts_disable_int();list_insert_back(g_sm3_queue,task);dts_enable_int();
    /* Pinned sender takes the non-NULL payload into its native queue; it has
     *no later allocation/failure branch for this valid payload. Original
     *Controller owns task/message from here, including cancel/completion.
     *This does NOT fence callbacks, engine work or future submissions. */
    (void)fsm_send_msg(0x39ffffu,0x39ffffu,0xb004du,message);
}
