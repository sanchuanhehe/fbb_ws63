/* Real work-slot/IRQ observation C; FSM, kernel and time remain fixtures. */
#define WS63_AUDIO_PCM_RELAY_SOURCE 1
#define WS63_AUDIO_PCM_SERVICE_TIMING 1
#define WS63_AUDIO_PCM_SOURCE_JOBS 1
#define WS63_AUDIO_PCM_SOURCE_BUDGET 1
#define WS63_AUDIO_PCM_POST_PHASES 1
#define WS63_AUDIO_PCM_R1_FAILURES 1
#include "../platform/ws63_native_work.c"
#define main legacy_native_relay_models
#include "test_native_relay_source.c"
#undef main
static unsigned source_release_clock_reads;
uint64_t uapi_tcxo_get_us(void) { ++source_release_clock_reads;return 1000; }
static ws63_source_release captured;
static uint32_t requested_generation=2;
static uint64_t requested_due=2020;
static void capture_release(void *unused)
{
    assert(unused==&user && ws63_native_work_producer_owned());
    assert(ws63_native_work_source_release_read(requested_generation,requested_due,&captured)==AUDIO_OK);
}
static void fire_note(uint32_t gen,uint32_t token,uint64_t due,uint64_t fired)
{ irq=1;ws63_native_work_observe_deadline(gen,token,due,fired,0);irq=0; }
static void capture_once(void)
{
    assert(ws63_native_work_kick()==AUDIO_OK);run(0);
    assert(!depth && !irq);
}
#ifdef WS63_SOURCE_DISPATCH_MODE
int unused_source_release_models(void)
#else
int main(void)
#endif
{
    ws63_source_release out={.flags=99},saved=out;
    assert(ws63_native_work_source_release_read(2,2020,NULL)==AUDIO_E_ARGUMENT);
    assert(ws63_native_work_source_release_read(0,2020,&out)==AUDIO_E_ARGUMENT);
    assert(ws63_native_work_source_release_read(2,0,&out)==AUDIO_E_ARGUMENT);
    assert(ws63_native_work_source_release_read(2,2020,&out)==AUDIO_E_CONTEXT && out.flags==99 && !out.serial);
    g_gle_fsminst=&fsm1;
    assert(ws63_native_work_configure(host,&user)==AUDIO_OK);
    assert(ws63_native_work_signal_enable()==AUDIO_OK);
    assert(ws63_native_work_set_producer(capture_release,&user)==AUDIO_OK);
    capture_once();assert(!captured.flags && !captured.serial);
    for(unsigned i=1;i<=20;i++)fire_note(2,i,2000+i,2010+i);
    /* The old first16 prefix is full. Latest metadata must still advance. */
    assert(timing.stats.samples==16 && timing.stats.overflow==4);
    capture_once();assert(captured.flags==1 && captured.serial==20 && captured.generation==2 &&
        captured.token==20 && captured.due_us==2020 && captured.fired_us==2030);
    saved=captured;fire_note(3,1,3000,3010);
    assert(!memcmp(&captured,&saved,sizeof(saved))); /* frozen job never follows latest */
    requested_generation=3;requested_due=3000;
    capture_once();assert(captured.generation==3 && captured.token==1 && captured.serial==21);
    fire_note(3,2,3000,3020);capture_once();
    assert(captured.token==1 && captured.serial==21 && captured.fired_us==3010);
    /* An invalid unmatched newest input cannot silently lend an old note. */
    requested_generation=9;requested_due=4000;
    fire_note(0,2,4000,4010);capture_once();
    assert(captured.serial==23 && !captured.flags && !captured.generation && !captured.fired_us);
    for(unsigned i=0;i<9;i++)fire_note(3,10+i,5000+i,5010+i);
    requested_generation=2;requested_due=2020;fire_note(2,30,2020,6000);capture_once();
    assert(captured.flags==5 && captured.cache_evicted>0); /* no false earliest after eviction */
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    unsigned wakes=timing.stats.seen;
    uint32_t source_token=WS63_SOURCE_TIMER_TOKEN_BIT+1u;
    ws63_native_work_observe_arm(3,source_token,8200,8050,8055,150);
    ws63_native_work_observe_arm(3,31,8100,8056,8060,50);
    fire_note(3,31,8100,8101);
    fire_note(3,source_token,8200,8201);
    requested_generation=3;requested_due=8200;capture_once();
    assert(timing.stats.seen==wakes+1 && captured.token==source_token &&
        captured.arm_flags==1 && captured.arm_begin_us==8050 && captured.arm_return_us==8055);
    requested_due=8100;capture_once();
    assert(captured.token==31 && captured.arm_flags==1 && captured.arm_begin_us==8056);
    timing.release_serial=UINT32_MAX-1u;
#else
    timing.stats.seen=UINT32_MAX-1u;
#endif
    requested_generation=3;requested_due=9000;
    fire_note(3,2,9000,4999);capture_once();
    assert(captured.serial==UINT32_MAX && captured.flags==3 && captured.fired_us==4999);
    requested_due=10000;fire_note(3,3,10000,6001);capture_once();assert(captured.serial==UINT32_MAX && captured.flags==3);
    assert(ws63_native_work_stop()==AUDIO_OK);
    assert(ws63_native_work_source_release_read(3,10000,&out)==AUDIO_E_CONTEXT && out.flags==99 && !out.serial);
    puts("source release: actual bounded IRQ/work custody C PASS; scheduling/timer are fixtures");
    return 0;
}
