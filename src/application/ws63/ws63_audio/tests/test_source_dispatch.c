/* Actual OsIntHandle cost hooks + work custody; IRQ/TCXO/kernel are fixtures. */
#define WS63_AUDIO_PCM_TX_IRQ_COST 1
#define WS63_SOURCE_DISPATCH_MODE 1
#include "test_source_release.c"
#include "../platform/ws63_schedule_trace.c"
cost_switch_hook g_pfnUsrTskSwitchHook;
void LOS_TaskSwitchHookReg(cost_switch_hook hook)
{ assert(depth);g_pfnUsrTskSwitchHook=hook; }
static void enter_timer(uint32_t handler)
{ irq=1;OsIntConsumeTimeEnter(27,handler);irq=0; }
static void leave_timer(uint32_t handler)
{ irq=1;OsIntConsumeTimeExit(27,handler);irq=0; }
static void next_note(uint64_t due,uint64_t fired)
{
    requested_due=due;fire_note(2,1,due,fired);capture_once();
    assert(captured.generation==2 && captured.due_us==due && captured.fired_us==fired);
}
int main(void)
{
    assert(WS63_SOURCE_RELEASE_VERSION==2u && sizeof(ws63_source_release)==88);
    g_gle_fsminst=&fsm1;
    assert(ws63_native_work_configure(host,&user)==AUDIO_OK);
    assert(ws63_native_work_signal_enable()==AUDIO_OK);
    assert(ws63_native_work_set_producer(capture_release,&user)==AUDIO_OK);
    irq=1;OsIntConsumeTimeEnter(47,1234);irq=0;
    assert(!source_release_clock_reads);
    next_note(2020,2030);assert(!captured.entry_flags && !captured.entered_us);
    unsigned entry_before=source_release_clock_reads;enter_timer(0x10aabc);
    assert(source_release_clock_reads==entry_before+1u);next_note(2030,2040);
    assert(captured.entry_flags==1 && captured.entered_us==1000 && captured.irq_id==27 && captured.irq_handler==0x10aabc);
    ws63_source_release saved=captured;leave_timer(0x10aabc);
    assert(!memcmp(&saved,&captured,sizeof(saved))); /* source job owns its immutable copy */
    next_note(2040,2050);assert(!captured.entry_flags && !captured.entered_us); /* no previous IRQ lending */
    enter_timer(0x10aabe);next_note(2050,2060);
    assert(captured.entry_flags==2);leave_timer(0x10aabe);
    enter_timer(0x10aabc);enter_timer(0x10aabc);next_note(2060,2070);
    assert(captured.entry_flags==2);leave_timer(0x10aabc);leave_timer(0x10aabc);
    enter_timer(0x10aabc);next_note(2070,999);assert(captured.entry_flags==5);leave_timer(0x10aabc);
    enter_timer(0x10aabc);next_note(2080,2090);leave_timer(0x10aabc);
    assert(captured.entry_flags==1);
    enter_timer(0x10aabc);fire_note(2,2,2080,2100);leave_timer(0x10aabc);capture_once();
    assert(captured.fired_us==2090); /* duplicate arm keeps the first callback AND its entry */
    unsigned arm_reads=source_release_clock_reads;
    ws63_native_work_observe_arm(2,1,2090,900,910,50);
    assert(source_release_clock_reads==arm_reads); /* arm observer itself never reads a clock */
    enter_timer(0x10aabc);next_note(2090,2110);leave_timer(0x10aabc);
    assert(captured.arm_flags==1 && captured.arm_begin_us==900 && captured.arm_return_us==910 && captured.arm_wait_us==50);
    saved=captured;ws63_native_work_observe_arm(2,2,2090,920,930,50);
    enter_timer(0x10aabc);fire_note(2,2,2090,2120);leave_timer(0x10aabc);capture_once();
    assert(!memcmp(&saved,&captured,sizeof(saved))); /* first-fire arm is frozen too */
    ws63_native_work_observe_arm(3,1,2100,900,910,50);
    enter_timer(0x10aabc);next_note(2100,2130);leave_timer(0x10aabc);
    assert(!captured.arm_flags && !captured.arm_begin_us); /* no other-generation loan */
    ws63_native_work_observe_arm(2,2,2110,900,910,50);
    enter_timer(0x10aabc);next_note(2110,2140);leave_timer(0x10aabc);
    assert(!captured.arm_flags); /* no other-token loan */
    ws63_native_work_observe_arm(2,1,2120,910,900,50);
    enter_timer(0x10aabc);next_note(2120,2150);leave_timer(0x10aabc);assert(captured.arm_flags==2);
    irq=1;ws63_native_work_observe_arm(2,1,2130,900,910,50);irq=0;
    enter_timer(0x10aabc);next_note(2130,2160);leave_timer(0x10aabc);assert(captured.arm_flags==2);
    /* A bad sample invalidates last_fire only. No dispatch, arm or owner
     * fields may leak into the next unmatched read, even after a full note. */
    saved=captured;
    assert(saved.entry_flags && saved.entered_us && saved.irq_handler);
    fire_note(0,1,2140,2170);
    const ws63_source_release *last=&timing.last_fire;
    assert(last->serial==saved.serial+1u && !last->generation && !last->token && !last->flags);
    assert(!last->due_us && !last->fired_us && !last->entered_us && !last->irq_handler &&
           !last->irq_id && !last->entry_flags && !last->cache_evicted);
    assert(!last->arm_begin_us && !last->arm_return_us && !last->arm_wait_us && !last->arm_flags);
    capture_once();
    assert(!memcmp(&saved,&captured,sizeof(saved))); /* prior first fire still owns 2130 */
    next_note(2150,2180);
    assert(captured.serial==saved.serial+2u && !captured.entry_flags && !captured.arm_flags);
    assert(ws63_irq_cost_begin(7,2,3)==AUDIO_OK);
    unsigned before=source_release_clock_reads;enter_timer(0x10aabc);
    assert(source_release_clock_reads==before+1u); /* one existing clock shared by both observers */
    leave_timer(0x10aabc);ws63_irq_cost cost;uint64_t ended=0;
    assert(ws63_irq_cost_end(7,2,3,&cost,&ended)==AUDIO_OK && cost.calls==1 && cost.completed==1 && cost.valid);
    assert(ws63_native_work_stop()==AUDIO_OK && !depth && !irq && !g_pfnUsrTskSwitchHook);
    puts("source dispatch: actual hooks/work custody PASS; ROM/IRQ/time are fixtures");
    return 0;
}
