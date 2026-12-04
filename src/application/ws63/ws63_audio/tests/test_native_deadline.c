/* One bounded native timer lease; this model is not ROM or RF execution. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../platform/ws63_native_deadline.c"
static unsigned depth,irq,creates,starts,stops,signals,running,fail_create,fail_start,fail_stop;
static long tid=25;
static uint64_t now=1000000;
static uint32_t delay;
static uint64_t stop_advance;
static uint64_t start_advance;
static unsigned stop_clock_reset;
static int native;
static timer_callback_t callback;
static uintptr_t argument;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
static unsigned source_hints,fire_on_unlock;
static void fire(void);
void ws63_native_work_request_source_due(void) { assert(!irq && depth && running);++source_hints; }
#endif
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
uint32_t LOS_CurTaskIDGet(void){assert(depth && irq);return (uint32_t)tid;}
uint16_t LOS_TaskPriGet(uint32_t id){assert(depth && irq && id==(uint32_t)tid);return 11;}
#endif
#ifdef WS63_AUDIO_PCM_KERNEL_CONTEXT
void ws63_kernel_context_read(uint32_t id,uint32_t priority,ws63_kernel_context *out)
{
    assert(depth && irq && id==(uint32_t)tid && priority==11);
    *out=(ws63_kernel_context){.flags=WS63_KERNEL_TASK,.tid=id,.priority=priority,.entry=0x240000};
}
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
static unsigned observations;
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
static unsigned arm_observations;
static uint32_t arm_generation,arm_token,arm_wait;
static uint64_t arm_due,arm_begin,arm_return;
void ws63_native_work_observe_arm(uint32_t generation,uint32_t token,uint64_t due,
    uint64_t begin,uint64_t returned,uint32_t wait)
{
    assert(!irq && depth && generation==deadline.stats.generation && token==deadline.token &&
        due==deadline.due && begin<=returned && returned==now && wait==delay && running);
    ++arm_observations;arm_generation=generation;arm_token=token;arm_due=due;
    arm_begin=begin;arm_return=returned;arm_wait=wait;
}
#endif
void ws63_native_work_observe_deadline(uint32_t generation,uint32_t token,uint64_t due,uint64_t fired,
    unsigned shared_source)
{
    assert(!shared_source);
    assert(irq && depth && generation==deadline.stats.generation && token==deadline.token && due==deadline.due && fired==now);
    ++observations;assert(observations==signals+1);
}
#endif
unsigned osal_irq_lock(void) { return depth++; }
void osal_irq_restore(unsigned k)
{
    assert(depth==k+1);depth=k;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    if(!depth && fire_on_unlock) {
        fire_on_unlock=0;now+=delay;fire();
    }
#endif
}
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
uint64_t uapi_tcxo_get_us(void) { return now; }
uint32_t uapi_timer_get_max_us(void) { return 1000000; }
unsigned uapi_timer_create(timer_index_t i,timer_handle_t *t)
{ assert(!irq && depth && i==1);++creates;if(fail_create){*t=NULL;return 1;}*t=&native;return 0; }
unsigned uapi_timer_start(timer_handle_t t,uint32_t n,timer_callback_t cb,uintptr_t data)
{ assert(!irq && depth && t==&native && !running && n>=50);++starts;if(fail_start)return 1;running=1;delay=n;callback=cb;argument=data;now+=start_advance;return 0; }
unsigned uapi_timer_stop(timer_handle_t t)
{ assert(!irq && depth && t==&native);++stops;if(fail_stop)return 1;running=0;now=stop_clock_reset?0:now+stop_advance;return 0; }
void ws63_native_work_notify_deadline(void) { assert(irq && depth);++signals; }
static void fire(void) { assert(running);running=0;irq=1;callback(argument);irq=0; }
static void reset(void)
{ memset(&deadline,0,sizeof(deadline));depth=irq=creates=starts=stops=signals=running=fail_create=fail_start=fail_stop=0;tid=25;now=1000000;stop_advance=start_advance=0;stop_clock_reset=0;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
source_hints=fire_on_unlock=0;
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
observations=0;
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
arm_observations=0;
#endif
#endif
}
int main(void)
{
    reset();assert(ws63_native_deadline_quiescent()==AUDIO_E_RESOURCE);fail_create=1;assert(ws63_native_deadline_init()==AUDIO_E_RESOURCE);
    fail_create=0;assert(ws63_native_deadline_init()==AUDIO_OK && creates==2);
    assert(ws63_native_deadline_init()==AUDIO_OK && creates==2);
    assert(ws63_native_deadline_quiescent()==AUDIO_OK);
    tid=15;assert(ws63_native_deadline_begin(1)==AUDIO_OK);
    assert(ws63_native_deadline_ensure(1)==AUDIO_OK);
    assert(ws63_native_deadline_begin(1)==AUDIO_E_BUSY); /* old strict contract */
    assert(ws63_native_deadline_ensure(2)==AUDIO_E_STALE);
    tid=16;assert(ws63_native_deadline_ensure(1)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(ws63_native_deadline_ensure(1)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_native_deadline_quiescent()==AUDIO_E_BUSY);
    assert(ws63_native_deadline_at(1,1010000)==AUDIO_OK && delay==10000);
    uintptr_t old=argument;timer_callback_t cb=callback;
    unsigned starts_before=starts,stops_before=stops;uint32_t token_before=deadline.token;
    assert(ws63_native_deadline_ensure(1)==AUDIO_OK && starts==starts_before && stops==stops_before &&
        deadline.stats.armed && deadline.token==token_before && deadline.due==1010000);
    now+=100;assert(ws63_native_deadline_at(1,1010000)==AUDIO_OK && starts==1);
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
    assert(arm_observations==1 && arm_generation==1 && arm_token==old && arm_due==1010000 &&
        arm_begin==1000000 && arm_return==1000000 && arm_wait==10000);
#endif
    assert(ws63_native_deadline_at(2,1011000)==AUDIO_E_STALE);
    assert(ws63_native_deadline_at(1,1011000)==AUDIO_OK && stops==1 && delay==10900);
    irq=1;cb(old);irq=0;assert(!signals && deadline.stats.stale==1);
    now=1011050;fire();assert(signals==1 && deadline.stats.late_max_us==50);
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    ws63_deadline_snapshot snapshot,saved;
    assert(ws63_native_deadline_snapshot(&snapshot)==AUDIO_OK);
    assert(snapshot.generation==snapshot.fire_generation && snapshot.generation==1 &&
        snapshot.token==snapshot.fire_token && snapshot.fire_us==now && snapshot.fire_due_us==1011000 &&
        snapshot.armed_us==1000100 && snapshot.active && !snapshot.armed && !snapshot.fault);
    saved=snapshot;irq=1;assert(ws63_native_deadline_snapshot(&snapshot)==AUDIO_E_CONTEXT);irq=0;
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    assert(snapshot.fire_tid==15 && snapshot.fire_priority==11 && snapshot.fire_irq==1 &&
        snapshot.notify_begin_us==now && snapshot.notify_return_us==now);
#ifdef WS63_AUDIO_PCM_KERNEL_CONTEXT
    assert(snapshot.kernel.flags==WS63_KERNEL_TASK && snapshot.kernel.tid==15 &&
        snapshot.kernel.priority==11 && snapshot.kernel.begin_us==now && snapshot.kernel.end_us==now);
#endif
#endif
    ws63_deadline_fire compact,saved_compact;
    assert(ws63_native_deadline_fire_read(&compact)==AUDIO_OK && compact.fire_token==snapshot.fire_token && compact.fire_us==snapshot.fire_us);
    saved_compact=compact;tid=9;assert(ws63_native_deadline_fire_read(&compact)==AUDIO_E_CONTEXT && !memcmp(&compact,&saved_compact,sizeof(compact)));tid=15;
    irq=1;assert(ws63_native_deadline_fire_read(&compact)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_native_deadline_fire_read(NULL)==AUDIO_E_ARGUMENT);
    tid=9;assert(ws63_native_deadline_snapshot(&snapshot)==AUDIO_E_CONTEXT);tid=15;
    assert(!memcmp(&snapshot,&saved,sizeof(snapshot)));
    assert(ws63_native_deadline_snapshot(NULL)==AUDIO_E_ARGUMENT);
#endif
    assert(ws63_native_deadline_at(1,1010000)==AUDIO_OK && delay==50); /* overdue: no spin */
    now+=50;fire();assert(signals==2);
    assert(ws63_native_deadline_at(1,1020000)==AUDIO_OK);now=1019999;fire();assert(deadline.stats.early==1);
    assert(ws63_native_deadline_at(1,1020000)==AUDIO_OK && delay==50);old=argument;
    assert(ws63_native_deadline_cancel()==AUDIO_OK && !running && !deadline.stats.active);
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    assert(ws63_native_deadline_snapshot(&snapshot)==AUDIO_OK && !snapshot.active && !snapshot.armed &&
        snapshot.fire_us==1019999 && snapshot.fire_due_us==1020000 && snapshot.token>snapshot.fire_token);
#endif
    irq=1;cb(old);irq=0;assert(signals==3 && deadline.stats.stale==2);
    assert(ws63_native_deadline_quiescent()==AUDIO_OK);
    irq=1;assert(ws63_native_deadline_quiescent()==AUDIO_E_CONTEXT);irq=0;
    tid=9;assert(ws63_native_deadline_quiescent()==AUDIO_E_CONTEXT);tid=15;
    assert(ws63_native_deadline_begin(2)==AUDIO_OK);
    irq=1;cb(old);assert(ws63_native_deadline_at(2,1030000)==AUDIO_E_CONTEXT);irq=0;
    tid=9;assert(ws63_native_deadline_cancel()==AUDIO_E_CONTEXT);tid=15;
    assert(ws63_native_deadline_at(2,1030000)==AUDIO_OK);old=argument;
    fail_stop=1;assert(ws63_native_deadline_cancel()==AUDIO_E_RESOURCE && deadline.stats.armed);
    irq=1;cb(old);irq=0;assert(signals==3); /* failed stop suppresses admission, retains storage */
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    assert(ws63_native_deadline_snapshot(&snapshot)==AUDIO_OK && snapshot.fault && !snapshot.active && snapshot.armed && snapshot.fire_generation==1 && snapshot.generation==2);
#endif
    assert(ws63_native_deadline_begin(3)==AUDIO_E_RESOURCE);
    fail_stop=0;assert(ws63_native_deadline_cancel()==AUDIO_OK && !deadline.stats.armed);
    assert(ws63_native_deadline_quiescent()==AUDIO_E_RESOURCE); /* sticky even after successful stop */
    reset();assert(ws63_native_deadline_init()==AUDIO_OK);tid=15;assert(ws63_native_deadline_begin(1)==AUDIO_OK);
    fail_start=1;assert(ws63_native_deadline_at(1,1010000)==AUDIO_E_RESOURCE);
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
    assert(!arm_observations); /* failed start cannot publish a successful arm */
#endif
    assert(deadline.stats.armed && !deadline.stats.active && ws63_native_deadline_begin(2)==AUDIO_E_RESOURCE);
    assert(ws63_native_deadline_cancel()==AUDIO_OK && !deadline.stats.armed);
    reset();assert(ws63_native_deadline_init()==AUDIO_OK);tid=15;
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
    assert(ws63_native_deadline_begin(1)==AUDIO_OK);start_advance=25;
    assert(ws63_native_deadline_at(1,1001000)==AUDIO_OK && delay==1000);
    assert(arm_begin==1000000 && arm_return==1000025 && arm_wait==1000 && arm_due==1001000);
    assert(ws63_native_deadline_cancel()==AUDIO_OK);
    assert(ws63_native_deadline_begin(2)==AUDIO_OK);
    assert(ws63_native_deadline_at(2,1000000)==AUDIO_OK && delay==50);
    assert(arm_generation==2 && arm_begin>arm_due && arm_return-arm_begin==25 && arm_wait==50);
    assert(ws63_native_deadline_cancel()==AUDIO_OK);
    reset();assert(ws63_native_deadline_init()==AUDIO_OK);tid=15;
#endif
    for(unsigned i=1;i<=1000;i++) {
        assert(ws63_native_deadline_begin(i)==AUDIO_OK);
        assert(ws63_native_deadline_at(i,now+10000)==AUDIO_OK);
        assert(ws63_native_deadline_cancel()==AUDIO_OK);
    }
    assert(creates==1 && starts==1000 && stops==1000 && !running && !signals);
    /* Replacing an absolute arm must not add time spent stopping the old
     * native arm to the new relative delay. No IRQ/app work is done here. */
    reset();assert(ws63_native_deadline_init()==AUDIO_OK);tid=15;
    assert(ws63_native_deadline_begin(1)==AUDIO_OK);
    assert(ws63_native_deadline_at(1,1020000)==AUDIO_OK);
    stop_advance=500;
    assert(ws63_native_deadline_at(1,1010000)==AUDIO_OK);
    assert(now==1000500 && delay==9500 && now+delay==1010000);
    /* Same target does not stop/restart, even when unrelated work wakes us. */
    unsigned before_stops=stops,before_starts=starts;
    assert(ws63_native_deadline_at(1,1010000)==AUDIO_OK && stops==before_stops && starts==before_starts);
    /* Invalid far target leaves the existing valid arm intact. */
    assert(ws63_native_deadline_at(1,now+1000001)==AUDIO_E_ARGUMENT && running &&
        stops==before_stops && starts==before_starts);
    /* Stop crosses the requested deadline: bounded overdue correction, never
     * grant a new full relative interval or spin/arm zero. */
    stop_advance=1000;
    assert(ws63_native_deadline_at(1,1001000)==AUDIO_OK && now==1001500 && delay==50);
    assert(ws63_native_deadline_cancel()==AUDIO_OK);
    /* A bad fresh clock after safe stop cannot publish another timer/token.
     * The old callback is fenced; fixed lease storage is retained, fault sticky. */
    reset();assert(ws63_native_deadline_init()==AUDIO_OK);tid=15;
    assert(ws63_native_deadline_begin(1)==AUDIO_OK && ws63_native_deadline_at(1,1010000)==AUDIO_OK);
    old=argument;cb=callback;before_starts=starts;stop_clock_reset=1;
    assert(ws63_native_deadline_at(1,1020000)==AUDIO_E_DATA && starts==before_starts &&
        !running && !deadline.stats.armed && !deadline.stats.active && deadline.fault);
    irq=1;cb(old);irq=0;assert(!signals && deadline.stats.stale==1);
    assert(ws63_native_deadline_cancel()==AUDIO_OK && ws63_native_deadline_quiescent()==AUDIO_E_RESOURCE);
    reset();assert(ws63_native_deadline_init()==AUDIO_OK);tid=15;
    assert(ws63_native_deadline_begin(1001)==AUDIO_OK);deadline.token=UINT32_MAX;
    assert(ws63_native_deadline_at(1001,now+10000)==AUDIO_E_RESOURCE);
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    reset();assert(ws63_native_deadline_init()==AUDIO_OK);tid=15;
    assert(ws63_native_deadline_begin(7)==AUDIO_OK);
    assert(ws63_native_deadline_at_source(7,now+20)==AUDIO_OK && !source_hints && delay==50);
    assert(ws63_native_deadline_at_source(8,now)==AUDIO_E_STALE && !source_hints);
    assert(ws63_native_deadline_at(7,now)==AUDIO_OK && !source_hints); /* host-only deadline */
    uint64_t due=now;
    assert(ws63_native_deadline_at_source(7,due)==AUDIO_OK && source_hints==1 && !signals && delay==50);
    assert(ws63_native_deadline_at_source(7,due)==AUDIO_OK && source_hints==1);
    now+=delay;fire();assert(signals==1); /* retain the real fallback IRQ */
    assert(ws63_native_deadline_at_source(7,due)==AUDIO_OK && source_hints==1);
    fire_on_unlock=1;
    assert(ws63_native_deadline_at_source(7,due+1)==AUDIO_OK && source_hints==2 && signals==2);
    assert(ws63_native_deadline_cancel()==AUDIO_OK && ws63_native_deadline_begin(8)==AUDIO_OK);
    assert(ws63_native_deadline_at_source(8,due)==AUDIO_OK && source_hints==3);
    stop_advance=100;
    assert(ws63_native_deadline_at_source(8,now+50)==AUDIO_OK && source_hints==4 && delay==50);
    fail_start=1;
    assert(ws63_native_deadline_at_source(8,now-1)==AUDIO_E_RESOURCE && source_hints==4);
#endif
    puts("native deadline Host model PASS; no timer/PCM hardware acceptance");return 0;
}
