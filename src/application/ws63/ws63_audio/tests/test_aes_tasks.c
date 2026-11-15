/* Composed production RAM/AES adapters. Native heap, IRQ, algorithm and FSM
 * are models; no AES computation, original RISC-V execution or RF claim. */
#include "ws63_native_aes_tasks.h"
#include "ws63_native_aes_quiet.h"
#include "ws63_native_crypto_tasks.h"
#include "ws63_native_crypto_epoch.h"
#include "ws63_native_task_heap.h"
extern uint8_t *m_aucSysMem0;
extern uint32_t g_macro_cfg_flags;
#include <assert.h>
#include <stdlib.h>
#include <string.h>
typedef void (*callback_fn)(const void *,uint32_t,uint32_t);
void __wrap_encrypt_init(void),__wrap_encrypt_reset(void),__wrap_encrypt_deinit(void);
void __wrap_encrypt_cancel_key_deriv_algo_tasks(uint32_t);
void encrypt_set_hash_task(uint32_t,const void *,const void *,uint32_t,callback_fn);
void ws63_native_aes_callback_proxy(const void *,uint32_t,uint32_t);
void encrypt_done_aes(void);
ws63_crypto_queue g_aes_queue,g_sm3_queue;
uint8_t g_aes_state,g_sm3_state,g_sm3_triggered;
volatile uint32_t g_ble_isr_process_tbl[25],g_encrypt_key_deriv_tab[12];
typedef struct {void *p,*next;unsigned size,live;} block;
static block blocks[1100];static unsigned count,locks,irq;
static unsigned alloc_fail,msg_fail,bad_init,cancel_alloc,cancel_message,early_irq,free_reenter;
static unsigned callbacks,actual_free,owner_messages,self_messages,msg_live,callback_mode;
static unsigned original_inits,original_resets,original_deinits,real_cancels,kick_oom,heap_fail,heap_bypass;
static uint8_t input[16],*reuse;
static uint32_t tag=0x5000001u;
static long tid=6;
static audio_result worker=AUDIO_OK,ecc=AUDIO_OK;
audio_result ws63_native_ecc_quiescent(void) {return ecc;}
audio_result ws63_native_ecc_lifecycle_ready(int cold) {(void)cold;return ecc;}
extern int ws63_test_crypto_parent_alive;
static unsigned parent_callback,close_epoch_alloc,close_epoch_message;
static unsigned epoch_owner_messages;
audio_result ws63_native_crypto_messages_quiescent(void)
{return epoch_owner_messages?AUDIO_E_BUSY:AUDIO_OK;}
static void cb(const void *,uint32_t,uint32_t);
void lm_gle_acb_retrieve_sk(const void *p,uint32_t n,uint32_t owner) {cb(p,n,owner);}
void encrypt_done_sm3(void);
static void epoch_open_model(void)
{
    long old=tid;tid=15;assert(ws63_crypto_epoch_bind(3,9)==AUDIO_OK);tid=old;
}
static void epoch_close_model(void)
{
    long old=tid;tid=15;ws63_test_crypto_parent_alive=0;
    assert(ws63_crypto_epoch_close(3,9)==AUDIO_OK);tid=old;
}
static void epoch_retire_model(void)
{
    long old=tid;tid=15;
    if(epoch_owner_messages) {
        assert(ws63_crypto_epoch_retire(3,9)==AUDIO_E_BUSY);
        epoch_owner_messages=0; /* separately modeled native owner-message free */
    }
    assert(ws63_crypto_epoch_retire(3,9)==AUDIO_OK);tid=old;
}
unsigned osal_irq_lock(void) {return locks++;}
void osal_irq_restore(unsigned k) {assert(locks==k+1);locks=k;}
int osal_in_interrupt(void) {return (int)irq;}
long osal_get_current_tid(void) {return tid;}
audio_result ws63_native_crypto_worker_quiescent(void) {return worker;}
static block *lookup(void *p)
{for(unsigned i=count;i;i--)if(blocks[i-1].p==p && blocks[i-1].live)return &blocks[i-1];assert(0);return NULL;}
void *list_head(void *q) {return ((ws63_crypto_queue *)q)->first;}
void list_init(void *q) {memset(q,0,sizeof(ws63_crypto_queue));}
void list_insert_back(void *q,void *p)
{
    ws63_crypto_queue *l=q;block *b=lookup(p);assert(!b->next);
    if(l->last)lookup(l->last)->next=p;else l->first=p;l->last=p;++l->count;
}
void *list_pop(void *q)
{
    ws63_crypto_queue *l=q;void *p=l->first;if(!p)return NULL;block *b=lookup(p);
    l->first=b->next;b->next=NULL;assert(l->count);if(!--l->count)l->last=NULL;return p;
}
int memcpy_s(void *a,size_t cap,const void *b,size_t n)
{assert(a && b && n<=cap);memcpy(a,b,n);return 0;}
static ws63_native_aes_tasks_stats snapshot(void)
{ws63_native_aes_tasks_stats s;ws63_native_aes_tasks_get_stats(&s);return s;}
static void submit(uint32_t);
static void finish(void)
{
    uint8_t *p=g_aes_queue.first;assert(p);p[60]=1;g_aes_state=1;
    unsigned before=irq;irq=1;ws63_native_aes_irq(NULL,0);irq=before;
    /* Original queued self-kick is a separate Controller task/state write. */
    if(!kick_oom) {g_aes_state=g_aes_queue.count?1u:0u;if(g_aes_queue.first)((uint8_t *)g_aes_queue.first)[60]=1;}
}
void *dts_malloc(uint32_t size)
{
    assert((size==64 || size==80) && !locks && count<1100);
    if(close_epoch_alloc) {close_epoch_alloc=0;epoch_close_model();}
    if(size==64) {
        ws63_native_aes_tasks_stats s=snapshot();assert(s.producing && s.pending);
        assert(ws63_native_aes_tasks_quiescent()!=AUDIO_OK);
        if(cancel_alloc) {cancel_alloc=0;__wrap_encrypt_cancel_key_deriv_algo_tasks(tag);}
        if(alloc_fail)return NULL;
    }
    void *p=reuse?reuse:malloc(size);reuse=NULL;assert(p);memset(p,0,size);
    blocks[count++]=(block){.p=p,.size=size,.live=1};return p;
}
uint32_t __real_LOS_MemFree(void *pool,void *p)
{
    assert(pool==m_aucSysMem0);
    block *b=lookup(p);assert(!b->next);
    for(void *v=g_aes_queue.first;v;v=lookup(v)->next)assert(v!=p);
    for(void *v=g_sm3_queue.first;v;v=lookup(v)->next)assert(v!=p);
    if(b->size==64) {ws63_native_aes_tasks_stats s=snapshot();assert(s.pending && s.allocated>s.freed);}
    if(heap_fail)return 0x3344;
    b->live=0;++actual_free;
    if(free_reenter) {
        free_reenter=0;reuse=p;unsigned held=locks,was_irq=irq;locks=irq=0;
        submit(tag+1u);locks=held;irq=was_irq;assert(!reuse);
    } else free(p);
    return 0;
}
void dts_free(void *p) {if(heap_bypass)(void)__real_LOS_MemFree(m_aucSysMem0,p);else (void)ws63_native_task_heap_free(m_aucSysMem0,p);}
void *fsm_msg_alloc(uint32_t n)
{
    assert(n==1 && !locks);
    if(close_epoch_message) {close_epoch_message=0;epoch_close_model();}
    if(cancel_message) {cancel_message=0;__wrap_encrypt_cancel_key_deriv_algo_tasks(tag);}
    if(msg_fail)return NULL;
    void *p=malloc(1);assert(p);++msg_live;return p;
}
void fsm_msg_buf_free(void *p) {assert(p && !locks && msg_live);--msg_live;free(p);}
void dts_disable_int(void) {(void)osal_irq_lock();}
void dts_enable_int(void) {assert(locks);--locks;}
int fsm_send_msg(uint32_t from,uint32_t to,uint32_t event,void *p)
{
    assert(!locks && from==0x39ffff && to==from && event==0xb004d && p);
    fsm_msg_buf_free(p);
    if(early_irq) {
        early_irq=0;finish();ws63_native_aes_tasks_stats s=snapshot();
        assert(s.pending==1 && s.producing==1 && s.freed==1);
    }
    return 0;
}
int fsm_send_basic_msg(uint32_t a,uint32_t b,uint32_t e)
{(void)b;assert(a==0x39ffff && e==0xb004f);++owner_messages;return 0;}
void __real_encrypt_cancel_key_deriv_algo_tasks(uint32_t t)
{(void)t;assert(locks && !g_aes_queue.count && !g_sm3_queue.count);++real_cancels;}
void native_encrypt_clear_sm3_tasks(void) {assert(!g_sm3_queue.count);}
void encrypt_set_aes_task(void) {assert(0);}
void encrypt_start_aes(void) {assert(0);}
void __real_encrypt_init(void)
{
    assert(!locks);++original_inits;list_init(&g_aes_queue);g_aes_state=0;
    g_encrypt_key_deriv_tab[6]=(uint32_t)(uintptr_t)&g_aes_state;
    g_encrypt_key_deriv_tab[7]=(uint32_t)(uintptr_t)&g_aes_queue;
    g_encrypt_key_deriv_tab[8]=(uint32_t)(uintptr_t)encrypt_set_aes_task;
    g_encrypt_key_deriv_tab[9]=(uint32_t)(uintptr_t)encrypt_start_aes;
    g_ble_isr_process_tbl[13]=(uint32_t)(uintptr_t)encrypt_done_aes+(bad_init?4u:0u);
}
void __real_encrypt_reset(void) {assert(!locks && !g_aes_queue.count);++original_resets;g_aes_state=0;}
void __real_encrypt_deinit(void) {assert(!locks && !g_aes_queue.count);++original_deinits;g_aes_state=0;}
void encrypt_done_aes(void)
{
    assert(irq && !locks);uint8_t *p=g_aes_queue.first;
    if(p && p[60]) {
        for(unsigned n=0;n<16;n++)p[36+n]=(uint8_t)n;
        uint32_t stored,owner;memcpy(&stored,p+56,4);memcpy(&owner,p+52,4);
        assert(stored==(uint32_t)(uintptr_t)ws63_native_aes_callback_proxy);
        ws63_native_aes_callback_proxy(p+36,16,owner);
        ++owner_messages; /* native owner message still happens after cancel */
        if(parent_callback)++epoch_owner_messages;
        assert(list_pop(&g_aes_queue)==p);dts_free(p);
    }
    if(!kick_oom)++self_messages;
}
static void cb(const void *p,uint32_t size,uint32_t owner)
{
    assert(irq && !locks && size==16 && owner==tag);
    for(unsigned n=0;n<size;n++)assert(((const uint8_t *)p)[n]==n);
    ++callbacks;assert(ws63_native_aes_in_native_callback());
    void *head=g_aes_queue.first;assert(lookup(head)->live);
    if(callback_mode==1)__wrap_encrypt_cancel_key_deriv_algo_tasks(owner);
    else if(callback_mode==2)submit(owner+1u);
    else if(callback_mode==3)ws63_native_aes_irq(NULL,0);
    else if(callback_mode==4)__wrap_encrypt_reset();
    else if(callback_mode==5)assert(ws63_native_task_heap_free(m_aucSysMem0,head)==UINT32_MAX);
    assert(lookup(head)->live && g_aes_queue.first==head);
}
static void ram_cb(const void *p,uint32_t n,uint32_t t) {(void)p;(void)n;(void)t;assert(0);}
callback_fn ws63_test_crypto_callback(uint32_t n) {(void)n;return ram_cb;}
static void submit(uint32_t t) {ws63_native_aes_submit(input,input,t,parent_callback?lm_gle_acb_retrieve_sk:cb);}
static void quiet(unsigned expected)
{
    ws63_native_aes_tasks_stats s=snapshot();assert(!locks && !msg_live && !s.pending && !s.producing && !s.faults);
    assert(s.allocated==s.freed && actual_free==expected && !g_aes_queue.count && !g_sm3_queue.count);
    assert(ws63_native_aes_tasks_quiescent()==AUDIO_OK && ws63_native_aes_quiescent()==AUDIO_OK);
}
int main(int argc,char **argv)
{
    assert(argc==2);const char *mode=argv[1];ws63_native_aes_tasks_stats s;
    memset(input,0xa5,sizeof(input));
    if(!strcmp(mode,"cold-cancel")) {__wrap_encrypt_cancel_key_deriv_algo_tasks(tag);assert(real_cancels==1);return 0;}
    if(!strcmp(mode,"bad-init")) {bad_init=1;__wrap_encrypt_init();assert(!snapshot().bound);goto failed;}
    if(!strcmp(mode,"ecc-busy-init")) {ecc=AUDIO_E_BUSY;__wrap_encrypt_init();assert(!original_inits);goto failed;}
    __wrap_encrypt_init();assert(snapshot().bound && ws63_native_aes_tasks_binding_mode()==1);quiet(0);
    if(!strncmp(mode,"heap-",5)) {
        if(!strcmp(mode,"heap-kernel-failure"))heap_fail=1;
        else if(!strcmp(mode,"heap-unobserved-free"))heap_bypass=1;
        else if(!strcmp(mode,"heap-callback-free"))callback_mode=5;
        else assert(!strcmp(mode,"heap-mode-before-free"));
        submit(tag);void *p=g_aes_queue.first;
        if(!strcmp(mode,"heap-mode-before-free"))g_macro_cfg_flags=0x1000u;
        finish();s=snapshot();assert(s.pending==1 && s.faults && !s.freed && !s.completed && !locks);
        assert(actual_free==(heap_bypass?1u:0u));
        if(heap_fail) {
            ws63_native_task_heap_stats h;ws63_native_task_heap_get_stats(&h);
            assert(h.aes.calls==1 && h.aes.failed==1 && !h.aes.freed && h.aes.last_result==0x3344 && h.aes.irq==1);
            assert(ws63_native_task_heap_free(m_aucSysMem0,p)==UINT32_MAX);
        }
        assert(ws63_native_aes_tasks_quiescent()==AUDIO_E_RESOURCE);return 0;
    } else if(!strncmp(mode,"epoch-",6)) {
        tag=0x500003;parent_callback=1;epoch_open_model();
        if(!strcmp(mode,"epoch-normal")) {submit(tag);finish();assert(callbacks==1);epoch_close_model();quiet(1);}
        else if(!strcmp(mode,"epoch-close-private")) {
            close_epoch_alloc=1;submit(tag);quiet(1);assert(snapshot().cancelled==1 && !callbacks && !snapshot().published);
        } else if(!strcmp(mode,"epoch-close-active")) {
            submit(tag);g_aes_state=1;((uint8_t *)g_aes_queue.first)[60]=1;epoch_close_model();finish();quiet(1);
            assert(!callbacks && snapshot().cancelled==1 && owner_messages==1);
        } else if(!strcmp(mode,"epoch-ram-private")) {
            close_epoch_message=1;encrypt_set_hash_task(0,input,input,tag,lm_gle_acb_retrieve_sk);quiet(1);
            ws63_native_crypto_tasks_stats ram;ws63_native_crypto_tasks_get_stats(&ram);
            assert(ram.cancelled==1 && !ram.published && !ram.pending && !ram.notifications && !ram.faults);
        } else if(!strcmp(mode,"epoch-ram-active")) {
            encrypt_set_hash_task(0,input,input,tag,lm_gle_acb_retrieve_sk);epoch_close_model();
            ((uint8_t *)g_sm3_queue.first)[60]=1;g_sm3_state=1;encrypt_done_sm3();
            assert(ws63_crypto_epoch_retire(3,9)==AUDIO_E_CONTEXT); /* Controller is not Host owner */
            g_sm3_state=0; /* separate native FSM self-processing, not an adapter write */
            quiet(1);ws63_native_crypto_tasks_stats ram;ws63_native_crypto_tasks_get_stats(&ram);
            assert(ram.cancelled==1 && !ram.callbacks && !ram.notifications && !ram.pending && !ram.faults);
        } else if(!strcmp(mode,"epoch-late-both")) {epoch_close_model();quiet(0);}
        else assert(0);
        epoch_retire_model();unsigned before=actual_free;
        submit(tag);encrypt_set_hash_task(0,input,input,tag,lm_gle_acb_retrieve_sk);
        quiet(before);assert(snapshot().rejected==1 && !snapshot().faults);
        ws63_native_crypto_epoch_stats e;ws63_native_crypto_epoch_get_stats(&e);
        assert(e.phase==3 && e.binds==1 && e.closed==1 && e.retired==1 && e.denied==2 && !e.faults && !e.unscoped);
        return 0;
    } else if(!strcmp(mode,"normal")) {
        for(unsigned i=0;i<1000;i++) {submit(tag);finish();quiet(i+1u);}
        s=snapshot();assert(s.completed==1000 && s.callbacks==1000 && s.irq_calls==1000 && s.high==1);
    } else if(!strcmp(mode,"allocation-failure")) {
        alloc_fail=1;submit(tag);quiet(0);assert(snapshot().allocation_failed==1);
    } else if(!strcmp(mode,"message-failure")) {
        msg_fail=1;submit(tag);quiet(1);assert(snapshot().abandoned==1);
    } else if(!strcmp(mode,"cancel-private-alloc") || !strcmp(mode,"cancel-private-message")) {
        cancel_alloc=!strcmp(mode,"cancel-private-alloc");cancel_message=!cancel_alloc;
        submit(tag);quiet(1);assert(snapshot().cancelled==1 && !snapshot().published);
    } else if(!strcmp(mode,"cancel-queued")) {
        submit(tag);submit(tag+1u);submit(tag);void *last=lookup(g_aes_queue.first)->next;
        __wrap_encrypt_cancel_key_deriv_algo_tasks(tag);assert(g_aes_queue.first==last && g_aes_queue.count==1);
        ++tag;finish();quiet(3);assert(snapshot().cancelled==2 && callbacks==1);
    } else if(!strcmp(mode,"cancel-active")) {
        submit(tag);((uint8_t *)g_aes_queue.first)[60]=1;g_aes_state=1;
        __wrap_encrypt_cancel_key_deriv_algo_tasks(tag);assert(!actual_free && snapshot().deferred==1);
        finish();quiet(1);assert(!callbacks && owner_messages==1 && self_messages==1 && snapshot().cancelled==1);
    } else if(!strcmp(mode,"cancel-callback") || !strcmp(mode,"mixed-callback-cancel")) {
        callback_mode=1;submit(tag);
        if(!strcmp(mode,"mixed-callback-cancel"))encrypt_set_hash_task(0,input,input,tag,ram_cb);
        finish();quiet(!strcmp(mode,"mixed-callback-cancel")?2u:1u);assert(callbacks==1 && snapshot().cancelled==1);
    } else if(!strcmp(mode,"callback-next")) {
        callback_mode=2;submit(tag);finish();assert(g_aes_queue.count==1);callback_mode=0;++tag;finish();quiet(2);
    } else if(!strcmp(mode,"completion-before-producer")) {early_irq=1;submit(tag);quiet(1);}
    else if(!strcmp(mode,"address-handoff")) {submit(tag);free_reenter=1;finish();++tag;finish();quiet(2);}
    else if(!strcmp(mode,"idle-lifecycle")) {
        __wrap_encrypt_reset();quiet(0);__wrap_encrypt_deinit();assert(ws63_native_aes_tasks_binding_mode()==2);quiet(0);
        __wrap_encrypt_init();quiet(0);assert(original_inits==2 && original_resets==1 && original_deinits==1);
    } else if(!strcmp(mode,"self-kick-failure")) {
        kick_oom=1;submit(tag);finish();s=snapshot();assert(s.freed==1 && !s.pending && !self_messages);
        assert(ws63_native_aes_tasks_quiescent()==AUDIO_E_BUSY);return 0;
    } else {
        if(!strcmp(mode,"capacity")) {for(unsigned i=0;i<9;i++)submit(tag);assert(snapshot().allocated==8 && snapshot().rejected==1);}
        else if(!strcmp(mode,"wrong-owner")) {tid=7;submit(tag);assert(!count);}
        else if(!strcmp(mode,"isr-submission")) {irq=1;submit(tag);irq=0;assert(!count);}
        else if(!strcmp(mode,"overlap-init")) {__wrap_encrypt_init();assert(original_inits==1);}
        else if(!strcmp(mode,"busy-reset")) {submit(tag);__wrap_encrypt_reset();assert(!original_resets && !actual_free);}
        else if(!strcmp(mode,"ecc-busy-reset")) {ecc=AUDIO_E_BUSY;__wrap_encrypt_reset();assert(!original_resets);}
        else if(!strcmp(mode,"ecc-fault-deinit")) {ecc=AUDIO_E_RESOURCE;__wrap_encrypt_deinit();assert(!original_deinits);}
        else if(!strcmp(mode,"other-worker-reset")) {worker=AUDIO_E_BUSY;__wrap_encrypt_reset();assert(!original_resets);}
        else if(!strcmp(mode,"reentrant-irq") || !strcmp(mode,"callback-reset")) {
            callback_mode=!strcmp(mode,"reentrant-irq")?3u:4u;submit(tag);finish();assert(actual_free==1 && !original_resets);
        } else if(!strcmp(mode,"binding-changed")) {g_encrypt_key_deriv_tab[8]^=4;submit(tag);assert(!count);}
        else if(!strcmp(mode,"binding-query-sticky") || !strcmp(mode,"deinit-binding-sticky")) {
            if(!strcmp(mode,"deinit-binding-sticky"))__wrap_encrypt_deinit();
            g_encrypt_key_deriv_tab[8]^=4;assert(ws63_native_aes_tasks_quiescent()==AUDIO_E_RESOURCE);
            g_encrypt_key_deriv_tab[8]^=4;assert(ws63_native_aes_tasks_quiescent()==AUDIO_E_RESOURCE);
        } else if(!strcmp(mode,"binding-mode-sticky")) {
            g_encrypt_key_deriv_tab[8]^=4;assert(!ws63_native_aes_tasks_binding_mode());
            g_encrypt_key_deriv_tab[8]^=4;assert(!ws63_native_aes_tasks_binding_mode());
        }
        else assert(0);
failed:
        s=snapshot();assert(s.faults && ws63_native_aes_tasks_quiescent()==AUDIO_E_RESOURCE);
    }
    assert(!locks);return 0;
}
