/* Real service/deadline/assembler. Device boundaries modeled, not RF. */
#include "test_service_due_priority.c"
audio_result ws63_native_work_stage(unsigned stage)
{ assert(!irq && tid==15 && stage);return AUDIO_OK; }
static void traced(void)
{
    held();now+=2000;
    guard_delay[0]=100;guard_delay[1]=20;guard_delay[2]=30;guard_delay[3]=40;
}
int main(void)
{
    assert(due_priority_main()==0); /* retain all original safety/STOP cases */
    traced();callback_delay=100;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_OK && status_seen==AUDIO_RX_VALID);
    const uint64_t want[6]={1002000,1002100,1002120,1002150,1002190,1002290};
    assert(channel.due_guard.started==1 && !channel.due_guard.clock_errors && !channel.due_guard.saturated);
    assert(channel.due_guard.current.serial==1 && channel.due_guard.current.steps==6 &&
        !channel.due_guard.current.active && !memcmp(channel.due_guard.current.phase_us,want,sizeof(want)));
    assert(!channel.r1_failures.used);
    /* Guard checks cross the unchanged hard deadline. Original LOST remains;
     * exact active invocation is frozen before the return clears it. */
    traced();guard_delay[0]=2100;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_OK && status_seen==AUDIO_RX_LOST);
    assert(channel.due_guard.current.steps==6 && !channel.due_guard.current.active && channel.r1_failures.used==1);
    const ws63_due_guard_sample *f=&channel.r1_failures.sample[0].due_guard;
    assert(f->active==1 && f->steps==6 && f->serial==1 && !f->clock_error &&
        channel.r1_failures.sample[0].failure.observed==1004190 && f->phase_us[4]==1004190);
    assert(!memcmp(f->phase_us,channel.due_guard.current.phase_us,sizeof(want)));
    /* Other owners/ISR/reentrant entry cannot overwrite the live observation. */
    ws63_due_guard_trace saved=channel.due_guard;
    irq=1;assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_CONTEXT);irq=0;
    tid=14;assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_CONTEXT);tid=15;
    assert(!memcmp(&saved,&channel.due_guard,sizeof(saved)));
    /* A rejected early invocation clears activity, not lifetime counters or
     * frozen prior records; a later normal poll never attaches an old trace. */
    assert(ws63_service_channel_poll_due(&channel,2)==AUDIO_E_STALE && !channel.due_guard.current.active);
    assert(channel.r1_failures.sample[0].due_guard.active && channel.due_guard.started==1);
    held();unsigned reads=guard_clock_reads;now+=1999;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_BUSY && !channel.due_guard.started &&
        !channel.due_guard.current.active && guard_clock_reads==reads+1);
    for(unsigned fault=1;fault<=2;fault++) {
        traced();guard_delay[0]=0;guard_fault_after_control=fault;
        assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_OK && status_seen==AUDIO_RX_VALID);
        assert(channel.due_guard.clock_errors==1 && channel.due_guard.current.clock_error &&
            channel.due_guard.current.steps==1 && !channel.due_guard.current.active && !channel.closing);
    }
    traced();secure_result=AUDIO_E_SECURITY;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_SECURITY && channel.closing && !callback_count &&
        channel.due_guard.current.steps==4 && !channel.due_guard.current.active);
    traced();test_terminal=1;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_BUSY && !callback_count &&
        channel.due_guard.current.steps==3 && !channel.due_guard.current.active);
    traced();channel.due_guard.started=UINT32_MAX;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_OK && status_seen==AUDIO_RX_VALID &&
        channel.due_guard.saturated && !channel.due_guard.current.active && !channel.r1_failures.used);
    puts("Due guard boundaries: MODEL ONLY; unchanged guards/results and unavailable clocks explicit");return 0;
}
