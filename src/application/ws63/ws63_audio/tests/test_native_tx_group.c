/* Real native queue/programming/retirement functions; allocator/RF modeled. */
#define main retained_fifo_models
#include "test_native_tx.c"
#undef main
static uint8_t pcm[320];
static audio_result submit_group(uint32_t ticket,uint64_t group)
{
    return ws63_native_tx_submit_group(1,11,ticket,pcm,sizeof(pcm),21,900,50000,group);
}
static void open_group(void)
{
    live=present=1;mic=0;counter=100;clock_us=1000;clock_count=clock_cursor=0;
    native_profile(1);memset(pcm,0x63,sizeof(pcm));
    assert(ws63_native_tx_open(1,11,sizeof(pcm))==AUDIO_OK);
}
static void waits_and_exact_group(void)
{
    open_group();unsigned before=programs,signals=completion_signals;
    /* Future first, current second: choose by target, not arrival order. */
    assert(submit_group(2,100)==AUDIO_OK);produce_current_group();
    assert(programs==before && completion_signals==signals);
    ws63_native_tx_stats stats;ws63_native_tx_stats_get(&stats);
    assert(stats.queued==1 && stats.target_waits==1 && !stats.counter_used);
    assert(submit_group(9,100)==AUDIO_E_BUSY); /* duplicate target, other ticket */
    assert(ws63_native_tx_submit(1,11,3,pcm,sizeof(pcm),50000)==AUDIO_E_STATE);
    assert(submit_group(1,99)==AUDIO_OK);program();
    assert(programs==before+1);ws63_native_tx_stats_get(&stats);
    assert(stats.inflight==1 && stats.queued==1 && stats.free==0);
    assert(submit_group(3,101)==AUDIO_E_NO_CREDIT);
    returned(0,0);ws63_native_tx_result done;
    assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.ticket==1 &&
        done.targeted && done.target_wire_counter==99 && done.wire_counter==99 &&
        done.packet_counter==100 && done.result==AUDIO_E_TX_UNCONFIRMED);
    assert(submit_group(3,99)==AUDIO_E_STALE); /* safe retirement is no reuse permit */
    program();assert(programs==before+2);returned(0,0);
    assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.ticket==2 && done.wire_counter==100);
    ws63_native_tx_stats_get(&stats);assert(stats.free==2 && stats.submitted==stats.returned &&
        stats.submitted==stats.collected && stats.target_rejected==3);
    retired_close();
    open_group();counter=1;assert(submit_group(1,0)==AUDIO_OK);program();returned(0,0);
    assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.targeted && done.target_wire_counter==0 && done.wire_counter==0);
    retired_close();
}
static void skipped_and_old_targets(void)
{
    open_group();unsigned before=programs;
    assert(submit_group(1,100)==AUDIO_OK);counter=103;program();
    assert(programs==before);ws63_native_tx_result done;
    assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.ticket==1 && done.targeted &&
        done.target_wire_counter==100 && !done.raw_valid && !done.programmed_us && done.result==AUDIO_E_TIMEOUT);
    ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
    assert(s.target_missed==1 && s.expired==1 && s.returned==0 && s.collected==1 && s.free==2);
    assert(submit_group(1,103)==AUDIO_OK);program();returned(0,0);
    assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.ticket==1 && done.wire_counter==103);
    retired_close();
    open_group();before=programs;
    /* Retire an old target and still service the current target this call. */
    assert(submit_group(1,98)==AUDIO_OK && submit_group(2,99)==AUDIO_OK);program();
    assert(programs==before+1);
    assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.ticket==1 && done.result==AUDIO_E_TIMEOUT);
    returned(0,0);assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.ticket==2 && done.wire_counter==99);
    retired_close();
}
static void cancel_expire_mode_and_counter_boundaries(void)
{
    open_group();unsigned before=programs;
    assert(submit_group(1,110)==AUDIO_OK);assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    ws63_native_tx_result done;assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.result==AUDIO_E_CANCELLED);
    assert(ws63_native_tx_quiescent(1,11)==AUDIO_OK && ws63_native_tx_resume(1,11)==AUDIO_OK);
    assert(ws63_native_tx_submit(1,11,1,pcm,sizeof(pcm),50000)==AUDIO_E_STATE);
    assert(submit_group(1,110)==AUDIO_OK);clock_us=50000;program();
    assert(programs==before && ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.result==AUDIO_E_TIMEOUT);
    retired_close();
    open_group();
    assert(submit_group(1,(UINT64_C(1)<<39)-1u)==AUDIO_E_ARGUMENT);
    assert(submit_group(1,UINT64_MAX)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_submit_group(1,11,1,pcm,sizeof(pcm),0,900,50000,99)==AUDIO_E_UNSUPPORTED);
    ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);assert(s.submitted==0 && s.free==2);
    counter=(UINT64_C(1)<<39)-1u;
    assert(submit_group(1,counter-1u)==AUDIO_OK);program();returned(0,0);
    assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.wire_counter==(UINT64_C(1)<<39)-2u);
    retired_close();
    open_group();assert(ws63_native_tx_submit(1,11,1,pcm,sizeof(pcm),50000)==AUDIO_OK);
    assert(submit_group(2,99)==AUDIO_E_STATE);retired_close();
    live=present=1;native_profile(2);assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    assert(submit_group(1,99)==AUDIO_E_UNSUPPORTED);retired_close();native_profile(1);
}
static void security_and_retirement_preserve_ownership(void)
{
    open_group();unsigned before=programs;
    assert(submit_group(1,101)==AUDIO_OK && submit_group(2,102)==AUDIO_OK);
    env[264]=1;program();assert(programs==before);env[264]=0;
    ws63_native_tx_result done;
    assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.ticket==1 && done.result==AUDIO_E_SECURITY);
    assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.ticket==2 && done.result==AUDIO_E_CANCELLED);
    retired_close();
    open_group();assert(submit_group(1,99)==AUDIO_OK);program();
    live=present=0;
    assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY); /* still referenced */
    returned(0,0);assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.result==AUDIO_E_CANCELLED);
    assert(ws63_native_tx_close(1,11)==AUDIO_OK);
}
int main(void)
{
    waits_and_exact_group();skipped_and_old_targets();cancel_expire_mode_and_counter_boundaries();
    security_and_retirement_preserve_ownership();
    assert(!depth && !irq);puts("Exact group PDU queue/retirement MODEL PASS; no SDU collector, A/R, RF or AUTO admission");return 0;
}
