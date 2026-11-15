/* Production adapter; allocator/kernel/ROM lifecycle are models, not RF. */
#include "ws63_native_crypto_worker.h"
#include <assert.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef void (*entry_fn)(void *);
void *dts_task_create(const char *,entry_fn,uint32_t,uint32_t);
void dts_task_destroy(void *);
void __wrap_bt_crypto_thread_handle(void *p) {(void)p;assert(0);}
static void ordinary_entry(void *p) {(void)p;assert(0);}
static _Alignas(4) uint8_t tasks[8*108];
uint8_t *g_osTaskCBArray=tasks,*m_aucSysMem0=(uint8_t *)tasks;
uint32_t g_taskMaxNum=8;
void *g_btc_crypto_task;
uint8_t g_btc_crypto_task_exist,g_btc_crypto_task_need_delete;
static unsigned locks,scheduler,irq,native_create,native_destroy,deletes,frees;
static unsigned fail_create,fail_delete,fail_free,preempt_create,preempt_free;
static long current=6;
static void *allocation;
static uint32_t ordinary;
static void put(unsigned off,uint32_t value) {memcpy(tasks+3*108+off,&value,4);}
unsigned osal_irq_lock(void) {return locks++;}
void osal_irq_restore(unsigned key) {assert(locks==key+1);locks=key;}
int osal_in_interrupt(void) {return (int)irq;}
long osal_get_current_tid(void) {return current;}
void osal_kthread_lock(void) {assert(!locks);++scheduler;}
void osal_kthread_unlock(void) {assert(!locks && scheduler==1);--scheduler;}
static void stats(ws63_native_crypto_worker_stats *s)
{memset(s,0xa5,sizeof(*s));ws63_native_crypto_worker_get_stats(s);}
void *native_dts_task_create(const char *name,entry_fn entry,uint32_t depth,uint32_t priority)
{
    assert(!locks && name && depth==2048 && priority==5);++native_create;
    if(entry==ordinary_entry)return &ordinary;
    assert(entry==__wrap_bt_crypto_thread_handle);
    assert(ws63_native_crypto_worker_quiescent()==AUDIO_E_BUSY);
    if(preempt_create)assert(!dts_task_create(name,entry,depth,priority));
    if(fail_create)return NULL;
    assert(!allocation);allocation=malloc(4);assert(allocation);*(uint32_t *)allocation=3;
    memset(tasks,0,sizeof(tasks));put(4,4);put(8,1);put(20,3);
    put(24,(uint32_t)(uintptr_t)__wrap_bt_crypto_thread_handle);return allocation;
}
void native_dts_task_destroy(void *p)
{assert(!locks && (p==&ordinary || !p));++native_destroy;}
uint32_t LOS_TaskDelete(uint32_t tid)
{
    assert(!locks && scheduler==1 && tid==3 && allocation);++deletes;
    assert(ws63_native_crypto_worker_quiescent()==AUDIO_E_BUSY);
    if(fail_delete)return 0x02000212u;
    put(4,1);return 0;
}
uint32_t LOS_MemFree(void *heap,void *handle)
{
    assert(!locks && scheduler==1 && heap==m_aucSysMem0 && handle==allocation);++frees;
    uint16_t state;memcpy(&state,tasks+3*108+4,2);assert(state&1u);
    assert(ws63_native_crypto_worker_quiescent()==AUDIO_E_BUSY);
    ws63_native_crypto_worker_stats s;stats(&s);assert(s.pending==1 && s.allocated==s.freed+1);
    if(preempt_free)assert(!dts_task_create("crypto",__wrap_bt_crypto_thread_handle,2048,5));
    if(fail_free)return 0x02000101u;
    free(handle);allocation=NULL;return 0;
}
static void *create(void)
{
    void *p=dts_task_create("crypto",__wrap_bt_crypto_thread_handle,2048,5);
    if(p) {g_btc_crypto_task=p;g_btc_crypto_task_exist=1;}
    return p;
}
static void reap(void *p)
{
    g_btc_crypto_task_need_delete=1;dts_task_destroy(p);
    /* Actual native ROM clears globals even when its void destructor fails.
     * Adapter must retain the independent debt/fault rather than trust zeros. */
    g_btc_crypto_task=NULL;g_btc_crypto_task_exist=g_btc_crypto_task_need_delete=0;
}
int main(int argc,char **argv)
{
    assert(argc==2);const char *mode=argv[1];ws63_native_crypto_worker_stats s;
    assert(ws63_native_crypto_worker_quiescent()==AUDIO_OK);
    if(!strcmp(mode,"ordinary")) {
        assert(dts_task_create("other",ordinary_entry,2048,5)==&ordinary);
        dts_task_destroy(&ordinary);dts_task_destroy(NULL);stats(&s);
        assert(native_create==1 && native_destroy==2 && !s.requested && !s.pending);return 0;
    }
    if(!strcmp(mode,"create-failure")) {
        fail_create=1;assert(!create());stats(&s);
        assert(s.requested==1 && s.create_failed==1 && !s.pending && !s.faults);
        fail_create=0;void *p=create();assert(p);reap(p);
        assert(ws63_native_crypto_worker_quiescent()==AUDIO_OK);return 0;
    }
    if(!strcmp(mode,"isr-create")) {
        irq=1;assert(!create() && !native_create);
        assert(ws63_native_crypto_worker_quiescent()==AUDIO_E_CONTEXT);irq=0;
        assert(ws63_native_crypto_worker_quiescent()==AUDIO_E_RESOURCE);return 0;
    }
    if(!strcmp(mode,"create-reentrant")) {
        preempt_create=1;assert(create());reap(allocation);stats(&s);
        assert(s.faults && s.pending==1 && allocation && !deletes && !frees);
        assert(ws63_native_crypto_worker_quiescent()==AUDIO_E_RESOURCE);return 0;
    }
    if(!strcmp(mode,"normal") || !strcmp(mode,"already-gone")) {
        for(unsigned n=0;n<1000;n++) {
            void *p=create();assert(p && ws63_native_crypto_worker_quiescent()==AUDIO_E_BUSY);
            if(!strcmp(mode,"already-gone"))put(4,1);
            g_btc_crypto_task_need_delete=1;dts_task_destroy(p);
            assert(!allocation && ws63_native_crypto_worker_quiescent()==AUDIO_E_BUSY);
            g_btc_crypto_task=NULL;g_btc_crypto_task_exist=g_btc_crypto_task_need_delete=0;
            assert(ws63_native_crypto_worker_quiescent()==AUDIO_OK);
        }
        stats(&s);assert(s.allocated==1000 && s.freed==1000 && !s.pending && !s.faults);
        assert(s.serial==1000 && !locks && !scheduler && !native_destroy);
        assert(s.already_gone==(!strcmp(mode,"already-gone")?1000u:0u));return 0;
    }
    void *p=create();assert(p);
    if(!strcmp(mode,"delete-failure"))fail_delete=1;
    else if(!strcmp(mode,"free-failure"))fail_free=1;
    else if(!strcmp(mode,"wrong-entry"))put(24,(uint32_t)(uintptr_t)ordinary_entry);
    else if(!strcmp(mode,"wrong-id"))put(20,4);
    else if(!strcmp(mode,"system-task"))put(8,2);
    else if(!strcmp(mode,"joinable-task"))put(8,0);
    else if(!strcmp(mode,"self"))current=3;
    else if(!strcmp(mode,"wrong-owner"))current=9;
    else if(!strcmp(mode,"isr-destroy"))irq=1;
    else if(!strcmp(mode,"free-reentrant"))preempt_free=1;
    else if(!strcmp(mode,"missing-delete-request")) {
        dts_task_destroy(p);stats(&s);assert(s.pending==1 && s.faults && !deletes && !frees);return 0;
    }
    else assert(0);
    reap(p);irq=0;current=6;stats(&s);
    assert(s.faults && ws63_native_crypto_worker_quiescent()==AUDIO_E_RESOURCE);
    if(preempt_free)assert(!s.pending && !allocation && s.freed==1);
    else assert(s.pending==1 && allocation && !s.freed);
    if(fail_delete)assert(deletes==1 && !frees && s.last_delete==0x02000212u);
    else if(fail_free)assert(deletes==1 && frees==1 && s.last_free==0x02000101u);
    else if(!preempt_free)assert(!deletes && !frees);
    assert(!dts_task_create("crypto",__wrap_bt_crypto_thread_handle,2048,5));
    assert(!locks && !scheduler && !native_destroy);return 0;
}
