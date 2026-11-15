/* Actual boundary C; native ECC, allocator, task scheduler and algorithm are
 * models. In particular a native void return is not a kernel-free proof. */
#include "ws63_native_ecc_boundary.h"
#include "ws63_native_crypto_tasks.h"
#include <assert.h>
#include <string.h>
volatile ws63_crypto_queue g_ecc_queue;
volatile uint8_t g_ecc_state;
void *volatile g_current_ke_task_data;
volatile uint32_t g_encrypt_key_exchange_tab[12];
static unsigned locks,irq,init_native,submitted_native,done_native;
static long tid=6;
static const char *scenario;
static uint32_t storage[4];
void __wrap_encrypt_init_ext(void);
unsigned osal_irq_lock(void) {return locks++;}
void osal_irq_restore(unsigned k) {assert(locks==k+1);locks=k;}
int osal_in_interrupt(void) {return (int)irq;}
long osal_get_current_tid(void) {return tid;}
void encrypt_start_ecc(void) {assert(0);}
void encrypt_execute_ecc(void) {assert(0);}
static ws63_native_ecc_boundary_stats snapshot(void)
{ws63_native_ecc_boundary_stats s;ws63_native_ecc_boundary_get_stats(&s);return s;}
static void quiet_host(audio_result expected)
{long previous=tid;tid=15;assert(ws63_native_ecc_quiescent()==expected);tid=previous;}
static void enqueue(void)
{g_ecc_queue.first=storage;g_ecc_queue.last=storage;g_ecc_queue.count=1;}
static void clear_queue(void)
{g_ecc_queue.first=NULL;g_ecc_queue.last=NULL;g_ecc_queue.count=0;}
static void callback(const void *p,uint32_t length,uint32_t tag)
{(void)p;assert(!irq && tid==6 && length==32 && tag==0x600003);}
void encrypt_set_ecc_task(const void *private_key,const void *public_key,uint32_t tag,
    void (*cb)(const void *,uint32_t,uint32_t))
{
    assert(!locks && tid==6 && !irq && !private_key && !public_key && tag==0x600003 && cb==callback);
    ++submitted_native;
    if(!strcmp(scenario,"private-submit")) {
        assert(!g_ecc_queue.count && snapshot().producing==1);quiet_host(AUDIO_E_BUSY);
        assert(ws63_native_ecc_lifecycle_ready(0)==AUDIO_E_BUSY);
    }
    if(!strcmp(scenario,"reentrant-submit")) {
        ws63_native_ecc_submit(NULL,NULL,tag,cb);assert(submitted_native==1 && snapshot().faults);return;
    }
    if(!strcmp(scenario,"init-in-submit")) {
        __wrap_encrypt_init_ext();assert(init_native==1 && snapshot().faults);return;
    }
    if(strcmp(scenario,"native-void-no-allocation-proof"))enqueue();
}
void encrypt_done_ecc(void)
{
    assert(!locks && tid==6 && !irq);++done_native;clear_queue();
    if(!strcmp(scenario,"pop-before-callback")) {
        assert(!g_ecc_queue.count && !g_ecc_state && !g_current_ke_task_data);
        assert(snapshot().completing==1);quiet_host(AUDIO_E_BUSY);
        assert(ws63_native_ecc_lifecycle_ready(0)==AUDIO_E_BUSY);
        callback(NULL,32,0x600003);
    }
    if(!strcmp(scenario,"callback-next")) {
        callback(NULL,32,0x600003);
        if(done_native==1)ws63_native_ecc_submit(NULL,NULL,0x600003,callback);
    }
    if(!strcmp(scenario,"reentrant-done")) {
        ws63_native_ecc_done();assert(done_native==1 && snapshot().faults);
    }
    if(!strcmp(scenario,"init-in-done")) {
        __wrap_encrypt_init_ext();assert(init_native==1 && snapshot().faults);
    }
}
void __real_encrypt_init_ext(void)
{
    assert(!locks);++init_native;
    if(!strcmp(scenario,"init-preempt"))quiet_host(AUDIO_E_BUSY);
    g_encrypt_key_exchange_tab[9]=(uint32_t)(uintptr_t)encrypt_start_ecc;
    g_encrypt_key_exchange_tab[10]=(uint32_t)(uintptr_t)encrypt_execute_ecc;
    if(!strcmp(scenario,"bad-init"))g_encrypt_key_exchange_tab[10]=0;
}
int main(int argc,char **argv)
{
    assert(argc==2);scenario=argv[1];
    g_encrypt_key_exchange_tab[6]=(uint32_t)(uintptr_t)&g_ecc_state;
    g_encrypt_key_exchange_tab[7]=(uint32_t)(uintptr_t)&g_ecc_queue;
    g_encrypt_key_exchange_tab[8]=(uint32_t)(uintptr_t)encrypt_set_ecc_task;
    g_encrypt_key_exchange_tab[11]=(uint32_t)(uintptr_t)encrypt_done_ecc;
    quiet_host(AUDIO_E_BUSY);assert(ws63_native_ecc_lifecycle_ready(1)==AUDIO_OK);
    if(!strcmp(scenario,"wrong-context-init")) {
        irq=1;__wrap_encrypt_init_ext();irq=0;
        assert(!init_native && snapshot().faults);quiet_host(AUDIO_E_RESOURCE);return 0;
    }
    __wrap_encrypt_init_ext();
    if(!strcmp(scenario,"bad-init")) {
        assert(!snapshot().bound && snapshot().faults);quiet_host(AUDIO_E_RESOURCE);return 0;
    }
    assert(snapshot().bound && snapshot().owner_tid==6);quiet_host(AUDIO_OK);
    if(!strcmp(scenario,"normal") || !strcmp(scenario,"private-submit") ||
       !strcmp(scenario,"pop-before-callback") || !strcmp(scenario,"callback-next")) {
        unsigned cycles=!strcmp(scenario,"normal")?1000u:1u;
        for(unsigned i=0;i<cycles;i++) {
            ws63_native_ecc_submit(NULL,NULL,0x600003,callback);quiet_host(AUDIO_E_BUSY);
            ws63_native_ecc_done();
            if(!strcmp(scenario,"callback-next")) {quiet_host(AUDIO_E_BUSY);ws63_native_ecc_done();}
            quiet_host(AUDIO_OK);
        }
        assert(snapshot().submissions==snapshot().submit_returns && snapshot().done_calls==snapshot().done_returns);
        assert(submitted_native==done_native && !snapshot().producing && !snapshot().completing);
    } else if(!strcmp(scenario,"scratch-with-empty-queue") || !strcmp(scenario,"state-with-empty-queue")) {
        if(scenario[1]=='c')g_current_ke_task_data=storage;else g_ecc_state=1;
        quiet_host(AUDIO_E_BUSY);g_current_ke_task_data=NULL;g_ecc_state=0;quiet_host(AUDIO_OK);
    } else if(!strcmp(scenario,"multiple-no-arbitrary-cap")) {
        g_ecc_queue.first=storage;g_ecc_queue.last=storage+1;g_ecc_queue.count=123;
        quiet_host(AUDIO_E_BUSY);assert(snapshot().max_queued==123);clear_queue();quiet_host(AUDIO_OK);
    } else if(!strcmp(scenario,"init-preempt")) {
        quiet_host(AUDIO_OK);
    } else if(!strcmp(scenario,"context-query")) {
        irq=1;assert(ws63_native_ecc_quiescent()==AUDIO_E_CONTEXT);irq=0;
        tid=-1;assert(ws63_native_ecc_quiescent()==AUDIO_E_CONTEXT);tid=6;
        assert(snapshot().context_errors==2);quiet_host(AUDIO_OK);
    } else if(!strcmp(scenario,"repeat-init")) {
        __wrap_encrypt_init_ext();assert(snapshot().binds==2 && init_native==2);quiet_host(AUDIO_OK);
    } else if(!strcmp(scenario,"native-void-no-allocation-proof")) {
        ws63_native_ecc_submit(NULL,NULL,0x600003,callback);quiet_host(AUDIO_OK);
        assert(snapshot().submissions==1 && !done_native); /* not an allocation or free counter */
    } else if(!strcmp(scenario,"empty-done")) {
        ws63_native_ecc_done();assert(snapshot().done_calls==1 && done_native==1);quiet_host(AUDIO_OK);
    } else {
        if(!strcmp(scenario,"wrong-owner-submit")) {tid=7;ws63_native_ecc_submit(NULL,NULL,0x600003,callback);tid=6;assert(!submitted_native);}
        else if(!strcmp(scenario,"isr-submit")) {irq=1;ws63_native_ecc_submit(NULL,NULL,0x600003,callback);irq=0;assert(!submitted_native);}
        else if(!strcmp(scenario,"wrong-owner-done")) {tid=7;ws63_native_ecc_done();tid=6;assert(!done_native);}
        else if(!strcmp(scenario,"reentrant-submit") || !strcmp(scenario,"init-in-submit"))ws63_native_ecc_submit(NULL,NULL,0x600003,callback);
        else if(!strcmp(scenario,"reentrant-done") || !strcmp(scenario,"init-in-done"))ws63_native_ecc_done();
        else if(!strncmp(scenario,"wrong-table-",12)) {
            unsigned index=(unsigned)(scenario[12]-'0');assert(index<6);
            uint32_t saved=g_encrypt_key_exchange_tab[6+index];g_encrypt_key_exchange_tab[6+index]=0;
            quiet_host(AUDIO_E_RESOURCE);g_encrypt_key_exchange_tab[6+index]=saved;
        } else if(!strcmp(scenario,"state-invalid"))g_ecc_state=2;
        else if(!strcmp(scenario,"empty-dangling-head"))g_ecc_queue.first=storage;
        else if(!strcmp(scenario,"nonempty-no-tail")) {g_ecc_queue.first=storage;g_ecc_queue.count=1;}
        else if(!strcmp(scenario,"single-different-tail")) {g_ecc_queue.first=storage;g_ecc_queue.last=storage+1;g_ecc_queue.count=1;}
        else if(!strcmp(scenario,"multiple-same-tail")) {enqueue();g_ecc_queue.count=2;}
        else if(!strcmp(scenario,"unaligned-scratch"))g_current_ke_task_data=(uint8_t *)storage+1;
        else assert(0);
        quiet_host(AUDIO_E_RESOURCE);g_ecc_state=0;g_current_ke_task_data=NULL;clear_queue();
        quiet_host(AUDIO_E_RESOURCE);assert(snapshot().faults);return 0;
    }
    assert(!locks && !snapshot().faults);return 0;
}
