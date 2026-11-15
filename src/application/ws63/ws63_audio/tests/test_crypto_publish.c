#include <assert.h>
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include "ws63_native_crypto_tasks.h"
/* Task-custody APIs are stubs in this publication-order fixture. Production
 * custody, cancel and callback/free paths have their own composed C tests. */

typedef void (*hash_callback)(const void *,uint32_t,uint32_t);
void encrypt_set_hash_task(uint32_t,const void *,const void *,uint32_t,hash_callback);
uint8_t g_sm3_queue[12];
static void *queue[8],*messages[8];
static unsigned count,sent,allocated,freed,msg_allocated,msg_freed,locked,fail_task,fail_message,callbacks;
static uint8_t first[16],second[16];
static uint32_t get(const uint8_t *p)
{return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);}
static void callback(const void *data,uint32_t len,uint32_t tag)
{assert(data && len==16 && tag && !locked && count);++callbacks;}
void *dts_malloc(uint32_t size)
{assert(size==80 && !locked);if(fail_task)return NULL;++allocated;return malloc(size);}
void dts_free(void *p)
{
    assert(!locked && p);
    for(unsigned n=0;n<count;n++)assert(queue[n]!=p); /* a linked free is unsafe */
    ++freed;free(p);
}
audio_result ws63_crypto_task_begin(uint32_t tag,uintptr_t callback,ws63_crypto_task_token *out)
{assert(tag && callback && out && !locked);*out=(ws63_crypto_task_token){0,1};return AUDIO_OK;}
audio_result ws63_crypto_task_attach(ws63_crypto_task_token id,void *p)
{assert(id.serial==1 && p && !locked);return AUDIO_OK;}
audio_result ws63_crypto_task_publish(ws63_crypto_task_token id)
{assert(id.serial==1 && locked);return AUDIO_OK;}
void ws63_crypto_task_private_free(ws63_crypto_task_token id,void *p)
{assert(id.serial==1 && !locked);dts_free(p);}
void ws63_crypto_task_allocation_failed(ws63_crypto_task_token id)
{assert(id.serial==1 && !locked);}
void ws63_crypto_task_producer_end(ws63_crypto_task_token id)
{assert(id.serial==1 && !locked);}
void fsm_msg_buf_free(void *p) {assert(!locked && p);free(p);++msg_freed;}
void *fsm_msg_alloc(uint32_t size)
{assert(size==1 && !locked);if(fail_message)return NULL;++msg_allocated;return malloc(size);}
void dts_disable_int(void) {assert(!locked);locked=1;}
void dts_enable_int(void) {assert(locked);locked=0;}
void list_insert_back(void *list,void *task)
{
    assert(list==g_sm3_queue && locked && count<8);
    queue[count++]=task;
}
int memcpy_s(void *dst,size_t capacity,const void *src,size_t len)
{assert(dst && src && capacity==16 && len==16);memcpy(dst,src,len);return 0;}
int fsm_send_msg(uint32_t src,uint32_t dst,uint32_t event,void *p)
{
    assert(!locked && src==0x39ffff && dst==src && event==0xb004d && p && *(uint8_t *)p==0);
    assert(count>sent && sent<8);messages[sent++]=p;return 0;
}
static void retire(unsigned algorithm,uint32_t tag)
{
    /* Model of original consumer, not a second operational implementation.
     *Check byte-for-byte native inputs/tag/callback before consuming/freeing.
     *The adapter does not execute callbacks or retire storage itself. */
    assert(!locked && count && sent==count);
    uint8_t *p=queue[0];
    assert(!memcmp(p+4,first,16) && !memcmp(p+20,second,16));
    assert(get(p+52)==tag && get(p+56)==(uint32_t)(uintptr_t)callback && !p[60] && p[61]==algorithm);
    callback(first,16,tag);
    free(messages[0]);++msg_freed;
    --count;--sent;
    memmove(queue,queue+1,count*sizeof(queue[0]));memmove(messages,messages+1,sent*sizeof(messages[0]));
    dts_free(p);
}
static void native_order_failure_model(void)
{
    /* Minimal transcription of pinned publication/failure control flow only.
     *NOT execution of the RISC-V binary and NOT a hardware OOM reproduction.
     *Run explicitly with --native-order-red to exercise the unsafe free. */
    void *p=dts_malloc(80);assert(p);
    dts_disable_int();list_insert_back(g_sm3_queue,p);dts_enable_int();
    void *m=fsm_msg_alloc(1);
    if(!m)dts_free(p);
}
int main(int argc,char **argv)
{
    for(unsigned n=0;n<16;n++) {first[n]=(uint8_t)(0x30+n);second[n]=(uint8_t)(0xf0-n);}
    if(argc==2 && !strcmp(argv[1],"--native-order-red")) {fail_message=1;native_order_failure_model();return 0;}
    assert(argc==1);
    fail_task=1;encrypt_set_hash_task(0,first,second,0x500001,callback);
    assert(!allocated && !freed && !count && !sent && !msg_allocated);
    fail_task=0;fail_message=1;
    encrypt_set_hash_task(0,first,second,0x500001,callback);
    assert(allocated==freed && !count && !sent && !msg_allocated && !callbacks);
    fail_message=0;encrypt_set_hash_task(0,first,second,0x500001,callback);
    assert(count==1 && sent==1 && allocated==freed+1 && !callbacks);
    fail_message=1;encrypt_set_hash_task(1,first,second,0x500002,callback);
    assert(count==1 && sent==1 && allocated==freed+1); /* unrelated owner untouched */
    fail_message=0;encrypt_set_hash_task(1,first,second,0x500002,callback);
    assert(count==2 && sent==2);retire(0,0x500001);retire(1,0x500002);
    assert(!count && !sent && allocated==freed && msg_allocated==msg_freed && callbacks==2);
    for(unsigned n=0;n<1000;n++) {
        fail_message=1;encrypt_set_hash_task(0,first,second,0x500001,callback);
        assert(!count && !sent && allocated==freed);
        fail_message=0;encrypt_set_hash_task(0,first,second,0x500001,callback);retire(0,0x500001);
    }
    assert(!locked && !count && !sent && allocated==freed && msg_allocated==msg_freed && callbacks==1002);
    return 0;
}
