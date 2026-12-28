/* Production RAM task adapter + publisher. Native heap, IRQ, callbacks and
 * intrusive lists are models; this does not execute crypto or certify RF. */
#include "ws63_native_crypto_tasks.h"
#include "ws63_native_crypto_epoch.h"
#include "ws63_native_task_heap.h"
extern uint8_t *m_aucSysMem0;
extern uint32_t g_macro_cfg_flags;
#include <assert.h>
#include <stdlib.h>
#include <string.h>
typedef void (*callback_fn)(const void *,uint32_t,uint32_t);
void encrypt_set_hash_task(uint32_t,const void *,const void *,uint32_t,callback_fn);
void encrypt_done_sm3(void),encrypt_clear_sm3_tasks(void);
void __wrap_encrypt_cancel_key_deriv_algo_tasks(uint32_t);
ws63_crypto_queue g_sm3_queue;
uint8_t g_sm3_state,g_sm3_triggered;
typedef struct {void *p,*next;unsigned live;} block;
static block blocks[1100];
static unsigned block_count,locks,irq,alloc_fail,msg_fail,msg_allocs,msg_frees;
static unsigned actual_frees,owner_messages,rom_cancels,rom_clears,callbacks;
static unsigned cancel_alloc,cancel_msg,early_done,free_reenter,callback_mode;
static uint32_t expected_tag=0x5000001u,expected_length=32;
static long tid=6;
static uint8_t input[16],*reuse;
static unsigned aes_live,heap_fail,heap_bypass;
static uint32_t aes_tag;
unsigned osal_irq_lock(void) {return locks++;}
void osal_irq_restore(unsigned key) {assert(locks==key+1);locks=key;}
int osal_in_interrupt(void) {return (int)irq;}
long osal_get_current_tid(void) {return tid;}
int ws63_native_aes_in_native_callback(void) {return 0;}
static block *lookup(void *p)
{for(unsigned n=block_count;n;n--)if(blocks[n-1].live && blocks[n-1].p==p)return &blocks[n-1];assert(0);return NULL;}
void *list_head(void *q) {return ((ws63_crypto_queue *)q)->first;}
void list_init(void *q) {memset(q,0,sizeof(ws63_crypto_queue));}
void list_insert_back(void *q,void *p)
{
    ws63_crypto_queue *l=q;block *b=lookup(p);assert(!b->next);
    if(l->last)lookup(l->last)->next=p;else l->first=p;
    l->last=p;++l->count;
}
void *list_pop(void *q)
{
    ws63_crypto_queue *l=q;void *p=l->first;if(!p)return NULL;
    block *b=lookup(p);l->first=b->next;b->next=NULL;assert(l->count);--l->count;
    if(!l->count)l->last=NULL;
    return p;
}
int memcpy_s(void *dst,size_t cap,const void *src,size_t size)
{assert(dst && src && size<=cap);memcpy(dst,src,size);return 0;}
static ws63_native_crypto_tasks_stats snapshot(void)
{ws63_native_crypto_tasks_stats s;ws63_native_crypto_tasks_get_stats(&s);return s;}
static void submit(uint32_t tag,unsigned algorithm);
static void finish(void)
{
    uint8_t *p=g_sm3_queue.first;assert(p);p[60]=1;
    for(unsigned n=0;n<16;n++) {p[36+n]=(uint8_t)n;p[62+n]=(uint8_t)(16+n);}
    g_sm3_triggered=1;encrypt_done_sm3();
}
void *dts_malloc(uint32_t size)
{
    assert(size==80 && !locks && block_count<1100);
    ws63_native_crypto_tasks_stats s=snapshot();assert(s.producing && s.pending);
    assert(ws63_native_crypto_tasks_quiescent()==AUDIO_E_BUSY);
    if(cancel_alloc) {cancel_alloc=0;__wrap_encrypt_cancel_key_deriv_algo_tasks(expected_tag);}
    if(alloc_fail)return NULL;
    void *p=reuse?reuse:malloc(size);reuse=NULL;assert(p);memset(p,0,size);
    blocks[block_count++]=(block){.p=p,.live=1};return p;
}
uint32_t __real_LOS_MemFree(void *pool,void *p)
{
    assert(pool==m_aucSysMem0);
    block *b=lookup(p);assert(p && !b->next);
    for(void *v=g_sm3_queue.first;v;v=lookup(v)->next)assert(v!=p);
    ws63_native_crypto_tasks_stats s=snapshot();assert(s.pending && s.allocated>s.freed);
    assert(ws63_native_crypto_tasks_quiescent()!=AUDIO_OK);
    if(heap_fail)return 0x3344;
    b->live=0;++actual_frees;
    if(free_reenter) {
        /* Forced address handoff model, not evidence that this preemption
         * occurs under the production single-core IRQ exclusion. */
        free_reenter=0;reuse=p;
        unsigned held=locks;locks=0;submit(expected_tag+1u,0);locks=held;
        assert(!reuse && lookup(p)->live);
    } else free(p);
    return 0;
}
void dts_free(void *p) {if(heap_bypass)(void)__real_LOS_MemFree(m_aucSysMem0,p);else (void)ws63_native_task_heap_free(m_aucSysMem0,p);}
void *fsm_msg_alloc(uint32_t size)
{
    assert(size==1 && !locks);
    if(cancel_msg) {cancel_msg=0;__wrap_encrypt_cancel_key_deriv_algo_tasks(expected_tag);}
    if(msg_fail)return NULL;
    ++msg_allocs;return malloc(1);
}
void fsm_msg_buf_free(void *p) {assert(!locks && p);++msg_frees;free(p);}
void dts_disable_int(void) {(void)osal_irq_lock();}
void dts_enable_int(void) {assert(locks);--locks;}
int fsm_send_msg(uint32_t from,uint32_t to,uint32_t event,void *p)
{
    assert(!locks && from==0x39ffff && to==from && event==0xb004d && p && !*(uint8_t *)p);
    ++msg_frees;free(p);
    if(early_done) {
        early_done=0;finish();ws63_native_crypto_tasks_stats s=snapshot();
        assert(s.producing==1 && s.pending==1 && s.freed==1);
        assert(ws63_native_crypto_tasks_quiescent()==AUDIO_E_BUSY);
    }
    return 0;
}
int fsm_send_basic_msg(uint32_t from,uint32_t to,uint32_t event)
{
    assert(!locks && from==0x39ffff && to==expected_tag && event==0xb004f);
    ws63_native_crypto_tasks_stats s=snapshot();assert(s.pending && s.callbacks>owner_messages);
    assert(ws63_native_crypto_tasks_quiescent()!=(audio_result)AUDIO_OK);++owner_messages;return 0;
}
void ws63_native_aes_tasks_cancel(uint32_t tag)
{
    assert(locks && !g_sm3_queue.first && !g_sm3_queue.last && !g_sm3_queue.count);++rom_cancels;
    assert(ws63_native_crypto_tasks_quiescent()!=AUDIO_OK);
    if(aes_live && tag==aes_tag)aes_live=0; /* AES computation/free NOT modeled */
}
void native_encrypt_clear_sm3_tasks(void)
{assert(locks && !g_sm3_queue.count);++rom_clears;}
static void callback(const void *data,uint32_t len,uint32_t tag)
{
    assert(!locks && !irq && tag==expected_tag && len==expected_length);
    for(unsigned n=0;n<len;n++)assert(((const uint8_t *)data)[n]==n);
    ++callbacks;assert(ws63_native_crypto_tasks_quiescent()==AUDIO_E_BUSY);
    uint8_t *borrowed=g_sm3_queue.first;assert(lookup(borrowed)->live);
    if(callback_mode==1)__wrap_encrypt_cancel_key_deriv_algo_tasks(tag);
    else if(callback_mode==2)submit(tag+1u,0);
    else if(callback_mode==3)encrypt_done_sm3();
    else if(callback_mode==4)encrypt_clear_sm3_tasks();
    else if(callback_mode==5)assert(ws63_native_task_heap_free(m_aucSysMem0,borrowed)==UINT32_MAX);
    assert(lookup(borrowed)->live && g_sm3_queue.first==borrowed);
}
void lm_gle_acb_retrieve_sk(const void *data,uint32_t len,uint32_t tag)
{
    unsigned k=osal_irq_lock();
    assert(ws63_crypto_task_ac2_delivery_locked(1,9)==(len==16));
    assert(!ws63_crypto_task_ac2_delivery_locked(0,9));
    assert(!ws63_crypto_task_ac2_delivery_locked(1,8));
    irq=1;assert(!ws63_crypto_task_ac2_delivery_locked(1,9));irq=0;
    ++tid;assert(!ws63_crypto_task_ac2_delivery_locked(1,9));--tid;
    osal_irq_restore(k);
    callback(data,len,tag);
}
callback_fn ws63_test_crypto_callback(uint32_t value)
{
    if(value==(uint32_t)(uintptr_t)lm_gle_acb_retrieve_sk)return lm_gle_acb_retrieve_sk;
    assert(value==(uint32_t)(uintptr_t)callback);return callback;
}
static void submit(uint32_t tag,unsigned algorithm)
{encrypt_set_hash_task(algorithm,input,input,tag,callback);}
static void quiet(unsigned count)
{
    ws63_native_crypto_tasks_stats s=snapshot();assert(!locks && !s.pending && !s.producing && !s.faults);
    assert(s.allocated==count && s.freed==count && actual_frees==count && msg_allocs==msg_frees);
    assert(!g_sm3_queue.count && ws63_native_crypto_tasks_quiescent()==AUDIO_OK);
}
int main(int argc,char **argv)
{
    assert(argc==2);const char *mode=argv[1];ws63_native_crypto_tasks_stats s;
    memset(input,0xa5,sizeof(input));assert(ws63_native_crypto_tasks_quiescent()==AUDIO_OK);
    if(!strcmp(mode,"receipt-source") || !strcmp(mode,"receipt-other-algorithm")) {
        unsigned algorithm=(unsigned)!strcmp(mode,"receipt-source");
        expected_tag=0x00500001u;
        expected_length=algorithm?16u:32u;
        assert(ws63_crypto_epoch_bind(1,9)==AUDIO_OK);
        encrypt_set_hash_task(algorithm,input,input,expected_tag,lm_gle_acb_retrieve_sk);
        unsigned k=osal_irq_lock();
        assert(!ws63_crypto_task_ac2_delivery_locked(1,9));osal_irq_restore(k);
        finish();quiet(1);assert(callbacks==1 && owner_messages==1);
        k=osal_irq_lock();
        assert(!ws63_crypto_task_ac2_delivery_locked(1,9));osal_irq_restore(k);
        return 0;
    }
    if(!strncmp(mode,"heap-",5)) {
        if(!strcmp(mode,"heap-kernel-failure"))heap_fail=1;
        else if(!strcmp(mode,"heap-unobserved-free"))heap_bypass=1;
        else if(!strcmp(mode,"heap-callback-free"))callback_mode=5;
        else assert(!strcmp(mode,"heap-mode-before-free"));
        submit(expected_tag,0);void *p=g_sm3_queue.first;
        if(!strcmp(mode,"heap-mode-before-free"))g_macro_cfg_flags=0x1000u;
        finish();s=snapshot();assert(s.pending==1 && s.faults && !s.freed && !s.completed && !locks);
        assert(actual_frees==(heap_bypass?1u:0u));
        if(heap_fail) {
            ws63_native_task_heap_stats h;ws63_native_task_heap_get_stats(&h);
            assert(h.ram.calls==1 && h.ram.failed==1 && !h.ram.freed && h.ram.last_result==0x3344);
            assert(ws63_native_task_heap_free(m_aucSysMem0,p)==UINT32_MAX);
        }
        assert(ws63_native_crypto_tasks_quiescent()==AUDIO_E_RESOURCE);return 0;
    } else if(!strcmp(mode,"normal") || !strcmp(mode,"algorithm1")) {
        unsigned alg=!strcmp(mode,"algorithm1");expected_length=alg?16u:32u;
        for(unsigned n=0;n<1000;n++) {submit(expected_tag,alg);finish();quiet(n+1u);}
        s=snapshot();assert(s.completed==1000 && s.callbacks==1000 && s.notifications==1000 && s.high==1);
    } else if(!strcmp(mode,"allocation-failure")) {
        alloc_fail=1;submit(expected_tag,0);quiet(0);s=snapshot();assert(s.allocation_failed==1 && !s.published);
    } else if(!strcmp(mode,"message-failure")) {
        msg_fail=1;submit(expected_tag,0);quiet(1);s=snapshot();assert(s.abandoned==1 && !s.published);
    } else if(!strcmp(mode,"cancel-private-alloc") || !strcmp(mode,"cancel-private-message")) {
        cancel_alloc=!strcmp(mode,"cancel-private-alloc");cancel_msg=!cancel_alloc;
        submit(expected_tag,0);quiet(1);s=snapshot();assert(s.cancelled==1 && !s.published && rom_cancels==1);
    } else if(!strcmp(mode,"cancel-queued-order")) {
        submit(expected_tag+1u,0);submit(expected_tag,0);submit(expected_tag+2u,0);
        void *first=g_sm3_queue.first,*last=g_sm3_queue.last;
        __wrap_encrypt_cancel_key_deriv_algo_tasks(expected_tag);
        assert(g_sm3_queue.count==2 && g_sm3_queue.first==first && g_sm3_queue.last==last);
        __wrap_encrypt_cancel_key_deriv_algo_tasks(expected_tag+1u);
        __wrap_encrypt_cancel_key_deriv_algo_tasks(expected_tag+2u);quiet(3);
    } else if(!strcmp(mode,"cancel-active") || !strcmp(mode,"aes-isolation")) {
        submit(expected_tag,0);((uint8_t *)g_sm3_queue.first)[60]=1;
        aes_live=1;aes_tag=expected_tag;
        __wrap_encrypt_cancel_key_deriv_algo_tasks(expected_tag);
        assert(!aes_live && !actual_frees && g_sm3_queue.count==1);
        s=snapshot();assert(s.pending==1 && s.deferred==1 && !s.callbacks);
        finish();quiet(1);s=snapshot();assert(s.cancelled==1 && !callbacks && !owner_messages);
    } else if(!strcmp(mode,"cancel-in-callback")) {
        callback_mode=1;submit(expected_tag,0);finish();quiet(1);
        s=snapshot();assert(callbacks==1 && !owner_messages && s.deferred==1 && s.cancelled==1);
    } else if(!strcmp(mode,"submit-in-callback")) {
        callback_mode=2;submit(expected_tag,0);finish();assert(g_sm3_queue.count==1);
        callback_mode=0;++expected_tag;finish();quiet(2);assert(callbacks==2 && owner_messages==2);
    } else if(!strcmp(mode,"consumer-before-producer-return")) {
        early_done=1;submit(expected_tag,0);quiet(1);
    } else if(!strcmp(mode,"free-address-handoff")) {
        submit(expected_tag,0);free_reenter=1;finish();s=snapshot();
        assert(s.pending==1 && s.allocated==2 && s.freed==1 && !s.faults);
        ++expected_tag;finish();quiet(2);
    } else if(!strcmp(mode,"idle-clear")) {
        encrypt_clear_sm3_tasks();assert(rom_clears==1);quiet(0);
    } else if(!strcmp(mode,"empty-done")) {
        g_sm3_triggered=1;encrypt_done_sm3();quiet(0);assert(!g_sm3_triggered);
    } else if(!strcmp(mode,"inactive-done")) {
        submit(expected_tag,0);encrypt_done_sm3();assert(!actual_frees && !callbacks);
        __wrap_encrypt_cancel_key_deriv_algo_tasks(expected_tag);quiet(1);
    } else if(!strcmp(mode,"state-and-trigger")) {
        g_sm3_state=1;assert(ws63_native_crypto_tasks_quiescent()==AUDIO_E_BUSY);
        g_sm3_state=0;g_sm3_triggered=1;assert(ws63_native_crypto_tasks_quiescent()==AUDIO_E_BUSY);
        g_sm3_triggered=0;quiet(0);
    } else {
        if(!strcmp(mode,"capacity")) {
            for(unsigned n=0;n<8;n++)submit(expected_tag,0);
            submit(expected_tag,0);s=snapshot();assert(s.pending==8 && s.rejected==1 && s.allocated==8);
            __wrap_encrypt_cancel_key_deriv_algo_tasks(expected_tag);assert(actual_frees==8);
        } else if(!strcmp(mode,"isr-producer")) {
            irq=1;submit(expected_tag,0);assert(!block_count);irq=0;
        } else if(!strcmp(mode,"wrong-consumer") || !strcmp(mode,"isr-consumer")) {
            encrypt_done_sm3();submit(expected_tag,0);
            if(!strcmp(mode,"wrong-consumer"))tid=7;else irq=1;
            finish();assert(!actual_frees && !callbacks);irq=0;
        } else if(!strcmp(mode,"callback-reentrant-done") || !strcmp(mode,"callback-clear")) {
            callback_mode=!strcmp(mode,"callback-clear")?4u:3u;
            submit(expected_tag,0);finish();assert(actual_frees==1 && !rom_clears);
        } else if(!strcmp(mode,"busy-clear")) {
            submit(expected_tag,0);encrypt_clear_sm3_tasks();assert(!rom_clears && !actual_frees);
        } else if(!strcmp(mode,"unknown-head")) {
            void *p=malloc(80);assert(p);memset(p,0,80);blocks[block_count++]=(block){.p=p,.live=1};
            list_insert_back(&g_sm3_queue,p);((uint8_t *)p)[60]=1;encrypt_done_sm3();
            __wrap_encrypt_cancel_key_deriv_algo_tasks(expected_tag);assert(!actual_frees && g_sm3_queue.first==p);
        } else if(!strcmp(mode,"stale-token")) {
            ws63_crypto_task_token old,current;
            assert(ws63_crypto_task_begin(expected_tag,0,&old)==AUDIO_OK);
            ws63_crypto_task_allocation_failed(old);ws63_crypto_task_producer_end(old);
            assert(ws63_crypto_task_begin(expected_tag,0,&current)==AUDIO_OK && current.serial!=old.serial);
            ws63_crypto_task_producer_end(old);s=snapshot();assert(s.pending==1 && s.producing==1);
        } else assert(0);
        s=snapshot();assert(s.faults && ws63_native_crypto_tasks_quiescent()==AUDIO_E_RESOURCE);
    }
    assert(!locks);return 0;
}
