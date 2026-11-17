/* Kernel/native SM are models; actual ownership adapter, including callbacks
 * captured before delete and slot/kernel address reuse. No RF acceptance. */
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#define WS63_AUDIO_NATIVE_TEST 1
#include "../platform/ws63_native_sm_timer.c"
static unsigned locks,irq,allocated,freed,native_runs,global_runs,release_runs;
static unsigned new_fail,start_fail,delete_fail,immediate,inline_queue,cancel_queue,queue_count;
static long tid=15;
static uint8_t instance[8],global[100],records[2][300],parents[2][24];
static void *parent_ptr[2],*record_handle[2],*global_handle;
static unsigned live[2],state5;
void *g_gle_fsminst=instance;
static unsigned pair_release_calls;
static unsigned pair_release_active;
audio_result ws63_native_security_link_release_begin(void *parent,ws63_security_pair_release *out)
{ assert(!irq && tid==15 && sm_publication && parent && !pair_release_active);++pair_release_calls;
  pair_release_active=1;*out=(ws63_security_pair_release){.epoch=pair_release_calls*2u-1u,.owner_tid=tid};return AUDIO_OK; }
audio_result ws63_native_security_link_release_end(const ws63_security_pair_release *lease)
{ assert(!irq && tid==15 && sm_publication && pair_release_active && lease->owner_tid==tid && lease->epoch==pair_release_calls*2u-1u);
  pair_release_active=0;return AUDIO_OK; }
static struct { unsigned used;osTimerFunc_t fn;void *arg; } kernel[16];
static struct { void *i,*arg;ws63_hci_timer_event run,drop; } queue[64];
unsigned osal_irq_lock(void) { return locks++; }
void osal_irq_restore(unsigned k) { assert(locks==k+1);locks=k; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
uint32_t LOS_MS2Tick(uint32_t ms) { return ms/10; }
void *ws63_sm_test_pointer(const void *p,unsigned at)
{
    if(p==instance) { assert(at==0);return global; }
    if(p==global) { assert(at==72);return global_handle; }
    for(unsigned n=0;n<2;n++)if(p==records[n]) {
        assert(at==88 || at==292);return at==88?parent_ptr[n]:record_handle[n];
    }
    assert(0);return NULL;
}
void ws63_sm_test_set_pointer(void *p,unsigned at,void *value)
{
    for(unsigned n=0;n<2;n++)if(p==records[n]) { assert(at==292);record_handle[n]=value;return; }
    assert(0);
}
void *gle_dm_secu_link_find_by_handle(uint16_t h)
{
    for(unsigned n=0;n<2;n++)if(live[n] && parent_ptr[n] && native_u16(parent_ptr[n],18)==h)return records[n];
    return NULL;
}
static void *payload(unsigned index)
{ uint8_t *p=malloc(2);assert(p);p[0]=(uint8_t)(index+3);p[1]=0;++allocated;return p; }
void btos_free(void *p) { assert(!locks && p);++freed;free(p); }
void gle_fsm_free_arg(void *i,uint32_t event,void *p)
{ assert(!i && event==221);btos_free(p); }
static void deliver(unsigned n,int cancelled)
{
    assert(n<queue_count);long old=tid;tid=15;
    if(cancelled)queue[n].drop(NULL,204,queue[n].arg);else queue[n].run(queue[n].i,1,queue[n].arg);
    tid=old;
}
void __real_fsm_event_func_external(void *i,ws63_hci_timer_event run,ws63_hci_timer_event drop,void *arg,uint32_t flag)
{
    assert(!locks && flag==1 && queue_count<64);unsigned n=queue_count++;
    queue[n].i=i;queue[n].run=run;queue[n].drop=drop;queue[n].arg=arg;
    if(inline_queue)deliver(n,(int)cancel_queue);
}
osTimerId_t osTimerNew(osTimerFunc_t fn,osTimerType_t type,void *arg,const osTimerAttr_t *attr)
{
    assert(!locks && type==osTimerOnce && !attr);
    if(new_fail)return NULL;
    for(unsigned n=0;n<16;n++)if(!kernel[n].used) {
        kernel[n].used=1;kernel[n].fn=fn;kernel[n].arg=arg;return &kernel[n];
    }
    return NULL;
}
static void fire(unsigned n)
{ assert(kernel[n].used);long old=tid;tid=2;kernel[n].fn(kernel[n].arg);tid=old; }
osStatus_t osTimerStart(osTimerId_t handle,uint32_t ticks)
{
    assert(!locks && handle && (ticks==3000 || ticks==100));
    for(unsigned n=0;n<16;n++)if(handle==&kernel[n] && immediate)fire(n);
    return start_fail?osErrorResource:osOK;
}
osStatus_t osTimerDelete(osTimerId_t handle)
{
    assert(!locks && handle);if(delete_fail)return osErrorResource;
    for(unsigned n=0;n<16;n++)if(handle==&kernel[n]) { assert(kernel[n].used);kernel[n].used=0;return osOK; }
    assert(0);return osError;
}
void __real_gle_sm_timer_link_restart(void *record)
{
    unsigned n=record==records[0]?0:1;assert(record==records[n] && parent_ptr[n]);
    void *arg=payload(n),*result=NULL;
    assert(ws63_native_sm_timer_restart(record_handle[n],g_gle_fsminst,30000,1,gle_sm_timer_rtx,arg,1,&result));
    /* Host consumer must not run while this publication has not happened. */
    if(immediate)assert(!native_runs);
    record_handle[n]=result;
    if(!result)assert(ws63_native_sm_timer_fallback(g_gle_fsminst,gle_sm_timer_rtx,gle_fsm_free_arg,arg,1));
}
void __real_gle_sm_timer_repeated_attempts(unsigned state)
{
    if(state==0) {
        void *result=NULL;
        assert(ws63_native_sm_timer_restart(global_handle,g_gle_fsminst,1000,2,gle_sm_timer_rtx,NULL,3,&result));
        global_handle=result;
    } else if(global_handle)assert(ws63_native_sm_timer_dispose(&global_handle));
}
void __real_gle_sm_link_release(void *parent)
{
    assert(pair_release_active);
    ++release_runs;
    for(unsigned n=0;n<2;n++)if(parent==parents[n]) {
        parent_ptr[n]=NULL;
        if(!state5 && record_handle[n]) { int deleted=0;assert(ws63_native_sm_timer_delete(record_handle[n],&deleted));record_handle[n]=NULL; }
    }
    if(global_handle) { int deleted=0;assert(ws63_native_sm_timer_delete(global_handle,&deleted));global_handle=NULL; }
}
void gle_sm_timer_rtx(void *i,uint32_t e,void *arg)
{
    assert(!locks && tid==15 && !sm_publication && i==g_gle_fsminst);
    if(e==2) { assert(!arg);++global_runs;__real_gle_sm_timer_repeated_attempts(2);return; }
    assert(e==1 && arg);uint16_t handle=native_u16(arg,0);void *record=gle_dm_secu_link_find_by_handle(handle);
    assert(record);unsigned n=record==records[0]?0:1;++native_runs;
    if(record_handle[n]) { int deleted=0;assert(ws63_native_sm_timer_delete(record_handle[n],&deleted) && deleted); }
    record_handle[n]=NULL;btos_free(arg);
}
static void reset_model(void)
{
    assert(!locks && allocated==freed);memset(sm_timers,0,sizeof(sm_timers));memset(&sm_stats,0,sizeof(sm_stats));
    memset(kernel,0,sizeof(kernel));memset(queue,0,sizeof(queue));memset(records,0,sizeof(records));memset(parents,0,sizeof(parents));
    assert(!pair_release_active);pair_release_calls=0;
    sm_serial=sm_publication=irq=allocated=freed=native_runs=global_runs=release_runs=0;
    new_fail=start_fail=delete_fail=immediate=inline_queue=cancel_queue=queue_count=state5=0;tid=15;
    for(unsigned n=0;n<2;n++) { live[n]=1;parent_ptr[n]=parents[n];record_handle[n]=NULL;parents[n][18]=(uint8_t)(n+3); }
    global_handle=NULL;
}
static void arm(unsigned n) { __wrap_gle_sm_timer_link_restart(records[n]); }
int main(void)
{
    reset_model();arm(0);assert(record_handle[0] && sm_stats.pending==1);
    void *old=kernel[0].arg;osTimerFunc_t old_fn=kernel[0].fn;
    assert(ws63_native_sm_timer_dispose(&record_handle[0]));assert(!record_handle[0] && allocated==freed && !sm_stats.pending);
    arm(0);void *fresh=record_handle[0];old_fn(old);
    int deleted=0;assert(ws63_native_sm_timer_delete(old,&deleted) && deleted);
    assert(record_handle[0]==fresh && !native_runs && sm_stats.pending==1);
    fire(0);assert(!native_runs && sm_stats.pending==1);deliver(0,0);
    assert(native_runs==1 && allocated==freed && ws63_native_sm_timer_quiescent()==AUDIO_OK);
    reset_model();arm(0);fire(0);state5=1;__wrap_gle_sm_link_release(parents[0]);
    assert(!record_handle[0] && !parent_ptr[0] && allocated==freed && sm_stats.pending==1);
    parent_ptr[0]=parents[0];arm(0);fresh=record_handle[0];deliver(0,0);
    assert(!native_runs && record_handle[0]==fresh);fire(0);deliver(1,0);assert(native_runs==1 && allocated==freed);
    reset_model();arm(0);fire(0);live[0]=0;assert(ws63_native_sm_timer_dispose(&record_handle[0]));
    live[0]=1;arm(0);deliver(0,0);assert(!native_runs);assert(ws63_native_sm_timer_dispose(&record_handle[0]));assert(allocated==freed);
    reset_model();arm(0);arm(1);__wrap_gle_sm_timer_repeated_attempts(0);
    assert(sm_stats.pending==3);fire(2);deliver(0,0);assert(global_runs==1 && !global_handle && sm_stats.pending==2);
    fire(0);deliver(1,0);fire(1);deliver(2,0);assert(native_runs==2 && allocated==freed && !sm_stats.pending);
    for(unsigned f=0;f<2;f++) {
        reset_model();new_fail=!f;start_fail=f;arm(0);
        assert(!record_handle[0] && sm_stats.pending==1 && queue_count==1);
        deliver(0,0);assert(native_runs==1 && allocated==freed && !sm_stats.pending && sm_stats.create_failed==1);
    }
    reset_model();immediate=inline_queue=1;arm(0);
    assert(native_runs==1 && !record_handle[0] && allocated==freed && !sm_stats.pending);
    /* Expiry producer saw publication=0, then another Host operation entered
     * publication before enqueue. It must defer, not latch a false failure. */
    reset_model();arm(0);old=record_handle[0];
    sm_timers[0].armed=0;sm_timers[0].expired=1;sm_publication=1;sm_enqueue(old);
    assert(!sm_stats.failures && !queue_count && sm_timers[0].expired);
    sm_leave();assert(queue_count==1);deliver(0,0);
    assert(native_runs==1 && allocated==freed && !sm_stats.pending);
    /* Queue rejection/cleanup on another task only retires this ticket. It
     * must not depend on an unrelated timer's publication guard. */
    reset_model();arm(0);fire(0);sm_publication=1;tid=2;
    queue[0].drop(NULL,221,queue[0].arg);tid=15;
    assert(!sm_stats.failures && allocated==freed && !sm_stats.pending && !native_runs);
    sm_leave();assert(sm_stats.cancelled==1);
    /* The timer task and publication loop may capture the same token. The
     * second producer must neither duplicate the queue nor target slot reuse. */
    reset_model();arm(0);old=record_handle[0];fire(0);sm_enqueue(old);
    assert(queue_count==1 && !sm_stats.failures);deliver(0,0);
    arm(0);fresh=record_handle[0];sm_enqueue(old);
    assert(queue_count==1 && record_handle[0]==fresh && !sm_stats.failures);
    assert(ws63_native_sm_timer_dispose(&record_handle[0]));assert(allocated==freed);
    reset_model();inline_queue=cancel_queue=1;arm(0);fire(0);
    assert(!native_runs && allocated==freed && !sm_stats.pending && sm_stats.cancelled==1);
    reset_model();arm(0);fire(0);tid=2;queue[0].drop(NULL,221,queue[0].arg);tid=15;
    assert(!native_runs && allocated==freed && !sm_stats.pending && sm_stats.cancelled==1);
    reset_model();arm(0);fire(0);parent_ptr[0]=parents[1];parents[1][18]=3;deliver(0,0);
    assert(!native_runs && allocated==freed && !sm_stats.pending && sm_stats.stale==1);
    reset_model();arm(0);record_handle[0]=(void *)0x1234;fire(0);deliver(0,0);
    assert(!native_runs && allocated==freed && !sm_stats.pending && record_handle[0]==(void *)0x1234);
    reset_model();arm(0);fresh=record_handle[0];delete_fail=1;
    assert(ws63_native_sm_timer_dispose(&record_handle[0]));assert(record_handle[0]==fresh && !freed && sm_stats.pending==1);
    delete_fail=0;assert(ws63_native_sm_timer_dispose(&record_handle[0]));assert(!record_handle[0] && allocated==freed);
    assert(ws63_native_sm_timer_quiescent()==AUDIO_E_RESOURCE);
    reset_model();arm(0);fire(0);arm(0);fresh=record_handle[0];deliver(0,0);
    assert(!native_runs && record_handle[0]==fresh);assert(ws63_native_sm_timer_dispose(&record_handle[0]));assert(allocated==freed);
    reset_model();for(unsigned n=0;n<16;n++) { arm(0);fire(0);assert(ws63_native_sm_timer_dispose(&record_handle[0])); }
    arm(0);assert(!record_handle[0] && sm_stats.failures && allocated==freed);
    for(unsigned n=0;n<16;n++)deliver(n,0);
    assert(!sm_stats.pending && sm_stats.high==16 && !native_runs);
    reset_model();sm_serial=SM_SERIAL_MAX;arm(0);assert(!record_handle[0] && allocated==freed && sm_stats.failures);
    reset_model();arm(0);tid=7;assert(ws63_native_sm_timer_dispose(&record_handle[0]));tid=15;
    assert(record_handle[0] && !freed);assert(ws63_native_sm_timer_dispose(&record_handle[0]));assert(allocated==freed);
    reset_model();arm(0);fresh=record_handle[0];irq=1;
    assert(ws63_native_sm_timer_dispose(&record_handle[0]));irq=0;
    assert(record_handle[0]==fresh && !freed);assert(ws63_native_sm_timer_dispose(&record_handle[0]));assert(allocated==freed);
    reset_model();start_fail=delete_fail=1;arm(0);assert(sm_stats.pending==1 && sm_stats.failures);
    deliver(0,0);assert(native_runs==1 && allocated==freed && sm_stats.pending==1);
    delete_fail=0;int release_ok=0;
    assert(ws63_native_sm_timer_delete((void *)(uintptr_t)sm_timers[0].token,&release_ok) && release_ok);
    assert(!sm_stats.pending && ws63_native_sm_timer_quiescent()==AUDIO_E_RESOURCE);
    reset_model();new_fail=1;__wrap_gle_sm_timer_repeated_attempts(0);
    assert(!global_handle && !sm_stats.pending && ws63_native_sm_timer_quiescent()==AUDIO_E_RESOURCE);
    reset_model();void *out=NULL;
    assert(!ws63_native_sm_timer_add(NULL,1,0,NULL,NULL,0,&out));
    assert(!ws63_native_sm_timer_restart(NULL,NULL,1,0,NULL,NULL,0,&out));
    assert(!ws63_native_sm_timer_delete(NULL,&deleted) && !ws63_native_sm_timer_dispose(&out));
    ws63_native_sm_timer_stats copy;ws63_native_sm_timer_get_stats(&copy);assert(!memcmp(&copy,&sm_stats,sizeof(copy)));
    puts("SM timer ownership/publication/release/reuse: PASS (host model only)");return 0;
}
