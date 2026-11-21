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
    native_profile(1);p16(env+100,80);p16(env+102,0);memset(pcm,0x63,sizeof(pcm));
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
static void immutable_collection_bounds(void)
{
    for(unsigned variant=0;variant<2;variant++) {
        open_group();memset(ws63_test_em+512,0xa7,1024);
        clocks(1000,1010,1020,3,0);
        ws63_native_tx_window w={.counter=99,.after_us=variant?900u:1000u,
            .through_us=variant?999u:2000u,.bounded=1};
        unsigned before=programs;
        assert(ws63_native_tx_submit_window(1,11,1,pcm,sizeof(pcm),21,900,50000,&w)==
            (variant?AUDIO_E_TIMEOUT:AUDIO_E_BUSY));
        assert(clock_cursor==1);clock_count=clock_cursor=0;
        for(unsigned i=0;i<1024;i++)assert(ws63_test_em[512+i]==0xa7);
        ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
        assert(s.free==2 && !s.submitted && !s.queued && !s.inflight && !s.completed &&
            s.target_rejected==1 && programs==before);
        assert(s.reject_window_before_copy==variant && !s.reject_window_receipt &&
            !s.reject_window_after_copy && !s.reject_window_publication &&
            !s.reject_expired_before_copy && !s.reject_expired_after_copy);
        /* Rejecting before copy creates no native credit/target debt. */
        assert(ws63_native_tx_submit(1,11,1,pcm,sizeof(pcm),50000)==AUDIO_OK);retired_close();
    }
    for(unsigned variant=0;variant<3;variant++) {
        open_group();clock_values[0]=1000;clock_values[1]=1010;clock_values[2]=1020;
        clock_count=3;clock_cursor=0;
        ws63_native_tx_window w={.counter=99,.after_us=variant==0?1010u:999u,
            .through_us=variant==1?1019u:1020u,.bounded=1};
        audio_result expected=variant==0?AUDIO_E_BUSY:variant==1?AUDIO_E_TIMEOUT:AUDIO_OK;
        assert(ws63_native_tx_submit_window(1,11,1,pcm,sizeof(pcm),21,900,50000,&w)==expected);
        clock_count=clock_cursor=0;
        ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
        assert(s.reject_window_publication==(variant==1) && !s.reject_window_after_copy &&
            !s.reject_window_before_copy && !s.reject_expired_before_copy && !s.reject_expired_after_copy);
        if(variant<2) {
            assert(s.free==2 && !s.queued && !s.submitted && !s.completed);
            assert(ws63_native_tx_submit(1,11,1,pcm,sizeof(pcm),50000)==AUDIO_OK); /* mode unclaimed */
            retired_close();
        } else {
            program();returned(0,0);ws63_native_tx_result done;
            assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.collection_valid && done.collect_after_us==999 &&
                done.collect_through_us==1020 && done.submitted_us==1010 && done.accepted_us==1020);
            retired_close();
        }
    }
    open_group();ws63_native_tx_group_reference r,before;
    memset(&r,0xa5,sizeof(r));before=r;
    assert(ws63_native_tx_current_group(1,11,&r)==AUDIO_E_BUSY && !memcmp(&r,&before,sizeof(r)));
    produce_current_group();assert(ws63_native_tx_current_group(1,11,&r)==AUDIO_OK &&
        r.counter==99 && r.producer_us==1000 && r.group_ticks==80);
    before=r;clock_us=17001;
    assert(ws63_native_tx_current_group(1,11,&r)==AUDIO_E_STALE && !memcmp(&r,&before,sizeof(r)));
    retired_close();
}
static void collection_reason_boundaries(void)
{
    open_group();memset(ws63_test_em+512,0xa7,1024);
    ws63_native_tx_input input={.data=pcm,.ticket=1,.length=sizeof(pcm)};
    ws63_native_tx_pair_window pair={.target={.counter=99,.after_us=900,.through_us=1100,.bounded=1},
        .received_before_us=1000,.received_after_us=1101};
    assert(ws63_native_tx_submit_input_window(1,11,&input,21,900,50000,&pair)==AUDIO_E_TIMEOUT);
    ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
    assert(s.reject_window_receipt==1 && !s.target_rejected && !s.submitted && s.free==2);
    for(unsigned i=0;i<1024;i++)assert(ws63_test_em[512+i]==0xa7);
    pair.received_after_us=999; /* Invalid interval, not a window timeout. */
    assert(ws63_native_tx_submit_input_window(1,11,&input,21,900,50000,&pair)==AUDIO_E_ARGUMENT);
    ws63_native_tx_stats_get(&s);assert(s.reject_window_receipt==1 && s.free==2);retired_close();
    open_group();clocks(1000,1010,1020,3,0);
    ws63_native_tx_window w={.counter=99,.after_us=900,.through_us=1005,.bounded=1};
    assert(ws63_native_tx_submit_window(1,11,1,pcm,sizeof(pcm),21,900,50000,&w)==AUDIO_E_TIMEOUT);
    ws63_native_tx_stats_get(&s);
    assert(s.reject_window_after_copy==1 && !s.reject_window_receipt && !s.reject_window_before_copy &&
        !s.reject_window_publication && !s.reject_expired_before_copy && !s.reject_expired_after_copy &&
        !s.submitted && !s.queued && s.free==2);
    clock_count=clock_cursor=0;retired_close();
    open_group();clocks(1000,1010,1020,3,0);
    /* Both bounds exceeded: preserve the original final-deadline priority. */
    w.through_us=999;
    assert(ws63_native_tx_submit_window(1,11,1,pcm,sizeof(pcm),21,900,1000,&w)==AUDIO_E_TIMEOUT);
    ws63_native_tx_stats_get(&s);
    assert(s.reject_expired_before_copy==1 && !s.reject_window_before_copy && !s.reject_window_after_copy &&
        !s.reject_window_publication && !s.submitted && s.free==2);
    clock_count=clock_cursor=0;retired_close();
}
int main(void)
{
    waits_and_exact_group();skipped_and_old_targets();cancel_expire_mode_and_counter_boundaries();
    security_and_retirement_preserve_ownership();
    immutable_collection_bounds();collection_reason_boundaries();
    assert(!depth && !irq);puts("Exact group PDU queue/retirement MODEL PASS; no SDU collector, A/R, RF or AUTO admission");return 0;
}
