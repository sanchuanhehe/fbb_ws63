/* Actual native owner, original allocator/list/security/copy/clock fixtures.
 * No ROM/cipher/RF or IRQ timing execution is claimed. Reuse the full owner's
 * existing fixtures; do not duplicate its simulated EM/retirement behavior. */
#define main fixture_legacy_main
#define uapi_tcxo_get_us fixture_legacy_clock_us
#include "test_native_tx.c"
#undef uapi_tcxo_get_us
#undef main
static uint64_t attempt_clocks[8];
static unsigned attempt_count,attempt_cursor;
static ws63_native_tx_pair_window *caller_window_after_unlock;
uint64_t uapi_tcxo_get_us(void)
{
    if(caller_window_after_unlock && attempt_cursor==1) {
        /* Change only caller metadata, after the intake lock was released. */
        assert(!depth);
        *caller_window_after_unlock=(ws63_native_tx_pair_window){0};
        caller_window_after_unlock=NULL;
    }
    if(attempt_cursor<attempt_count)clock_us=attempt_clocks[attempt_cursor++];
    return clock_us;
}
static void script(const uint64_t *times,unsigned count)
{ assert(count<=8);memcpy(attempt_clocks,times,count*sizeof(*times));attempt_count=count;attempt_cursor=0; }
static void quiet(void)
{
    assert(attempt_cursor==attempt_count);attempt_count=0;
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);ws63_native_tx_result r;
    while(ws63_native_tx_take(1,11,&r)==AUDIO_OK)assert(r.result==AUDIO_E_CANCELLED);
    assert(ws63_native_tx_resume(1,11)==AUDIO_OK);
}
extern void ws63_native_tx_test_attempt_serial(uint32_t);
int main(void)
{
    native_profile(1);live=present=1;clock_us=1000;assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    uint8_t data[320];memset(data,0x63,sizeof(data));
    ws63_native_tx_attempt out,canary;memset(&canary,0xa5,sizeof(canary));out=canary;
    assert(ws63_native_tx_attempt_read(1,11,99,1,&out)==AUDIO_E_BUSY && !memcmp(&out,&canary,sizeof(out)));
    const uint64_t times[][6]={{1000,1010,1020,1030,1040,1050},
        {2000,2010,2200,2210,0,0},{3000,3010,3020,3200,3210,0},
        {4000,4010,4020,4030,4200,4210},{5000,5010,5020,5030,0,0},
        {6000,6010,6020,0,0,0}};
    const unsigned counts[]={6,4,5,6,4,3};
    const uint8_t flags[]={15,1,3,7,1,0};
    const audio_result results[]={AUDIO_OK,AUDIO_E_TIMEOUT,AUDIO_E_TIMEOUT,AUDIO_E_TIMEOUT,AUDIO_E_DATA,AUDIO_E_ARGUMENT};
    for(unsigned i=0;i<6;i++) {
        script(times[i],counts[i]);copy_fail=i==4;
        ws63_native_tx_window window={.counter=100,.after_us=900,.through_us=times[i][0]+150u,.bounded=1};
        uint8_t before[4096];memcpy(before,ws63_test_em,sizeof(before));unsigned copies=copy_calls;
        assert(ws63_native_tx_submit_window(1,11,i+1,data,(uint16_t)(i==5?321:320),99,900,20000,&window)==results[i]);
        assert(attempt_cursor==attempt_count);
        assert(ws63_native_tx_attempt_read(1,11,99,i+1,&out)==AUDIO_OK);
        assert(out.valid && out.serial==i+1 && out.generation==11 && out.source_generation==99 && out.ticket==i+1 &&
            out.handle==1 && out.enter_us==times[i][0] && out.locked_us==times[i][1] && out.flags==flags[i] && out.result==results[i]);
        assert(out.unlock_us==times[i][counts[i]-1]);
        if(i==1 || i==5)assert(copy_calls==copies && !memcmp(before,ws63_test_em,sizeof(before)));
        ws63_native_tx_stats stats;ws63_native_tx_stats_get(&stats);
        assert(stats.submitted==1 && stats.queued==(i==0?1u:0u) && stats.free==(i==0?1u:2u));
        ws63_native_tx_attempt saved=out;out=canary;
        assert(ws63_native_tx_attempt_read(1,11,98,i+1,&out)==AUDIO_E_STALE && !memcmp(&out,&canary,sizeof(out)));
        out=saved;quiet();
    }
    copy_fail=0;
    void *aliases[]={env,lm,nodes[0],aux[0],buffers[0],ws63_test_em+4000};
    for(unsigned i=0;i<sizeof(aliases)/sizeof(aliases[0]);i++)
        assert(ws63_native_tx_attempt_read(1,11,99,6,aliases[i])==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_attempt_read(1,12,99,6,&out)==AUDIO_E_STALE);
    tid=99;assert(ws63_native_tx_attempt_read(1,11,99,6,&out)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(ws63_native_tx_attempt_read(1,11,99,6,&out)==AUDIO_E_CONTEXT);irq=0;
    const uint64_t rejected[]={7000};script(rejected,1);tid=99;
    assert(ws63_native_tx_submit_origin(1,11,77,data,320,99,900,20000)==AUDIO_E_CONTEXT);tid=15;
    assert(ws63_native_tx_attempt_read(1,11,99,6,&out)==AUDIO_OK && out.serial==6);
    /* Exhaustion disables observation, never submission or serial wrap. */
    ws63_native_tx_test_attempt_serial(UINT32_MAX);
    const uint64_t exhausted[]={8000,8010,8020,8030,8040};script(exhausted,5);
    ws63_native_tx_window exhausted_window={.counter=100,.after_us=900,.through_us=10000,.bounded=1};
    assert(ws63_native_tx_submit_window(1,11,88,data,320,99,900,20000,&exhausted_window)==AUDIO_OK);
    out=canary;assert(ws63_native_tx_attempt_read(1,11,99,88,&out)==AUDIO_E_BUSY && !memcmp(&out,&canary,sizeof(out)));
    quiet();retired_close();live=present=1;clock_us=10000;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    assert(ws63_native_tx_attempt_read(1,11,99,6,&out)==AUDIO_E_BUSY); /* no old open's trace */
    /* A bad diagnostic clock does not change the ORIGINAL acceptance test;
     * independent observation must reject the nonmonotonic metadata instead. */
    const uint64_t backward[]={10000,9900,10020,10030,10040,10050};script(backward,6);
    assert(ws63_native_tx_submit_origin(1,11,7,data,320,99,900,20000)==AUDIO_OK);
    assert(ws63_native_tx_attempt_read(1,11,99,7,&out)==AUDIO_OK && out.serial==1 && out.enter_us>out.locked_us);
    quiet();retired_close();out=canary;
    assert(ws63_native_tx_attempt_read(1,11,99,7,&out)==AUDIO_E_STATE && !memcmp(&out,&canary,sizeof(out)));
    /* Actual composed BODY input uses two more task samples before the
     * existing native attempt, never a second owner/queue or a new deadline. */
    live=present=1;clock_us=11000;assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    ws63_native_tx_input input={.data=data,.ticket=101,.length=320,.prefix={0x11,0x22,0x33},.prefix_length=3};
    ws63_native_tx_pair_window body_window={.target={.counter=100,.after_us=10000,.through_us=12000,.bounded=1},
        .received_before_us=10900,.received_after_us=10901};
    const uint64_t prepared[]={11000,11010,11020,11030,11040,11050,11060,11070};script(prepared,8);
    const ws63_native_tx_pair_window received=body_window;
    caller_window_after_unlock=&body_window;
    assert(ws63_native_tx_submit_input_window(1,11,&input,99,9000,20000,&body_window)==AUDIO_OK);
    assert(!caller_window_after_unlock && !body_window.target.bounded);
    assert(ws63_native_tx_attempt_read(1,11,99,101,&out)==AUDIO_OK && out.input_enter_us==11000 &&
        out.input_exit_us==11010 && out.enter_us==11020 && out.locked_us==11030 && out.flags==15);
    assert(attempt_cursor==attempt_count);attempt_count=0;
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    ws63_native_tx_result retired;
    assert(ws63_native_tx_take(1,11,&retired)==AUDIO_OK && retired.result==AUDIO_E_CANCELLED &&
        retired.ticket==101 && retired.targeted && retired.collection_valid &&
        retired.target_wire_counter==received.target.counter && retired.collect_after_us==received.target.after_us &&
        retired.collect_through_us==received.target.through_us);
    assert(ws63_native_tx_resume(1,11)==AUDIO_OK);
    uint8_t unchanged[4096];memcpy(unchanged,ws63_test_em,sizeof(unchanged));unsigned copied=copy_calls;
    body_window=received;
    input.ticket=102;body_window.target.through_us=11025;script(prepared,5);
    assert(ws63_native_tx_submit_input_window(1,11,&input,99,9000,20000,&body_window)==AUDIO_E_TIMEOUT);
    assert(ws63_native_tx_attempt_read(1,11,99,102,&out)==AUDIO_OK && out.input_enter_us==11000 &&
        out.input_exit_us==11010 && out.flags==1 && copy_calls==copied && !memcmp(unchanged,ws63_test_em,sizeof(unchanged)));
    quiet();
    input.ticket=103;input.data=ws63_test_em+512;script(prepared,2);
    assert(ws63_native_tx_submit_input_window(1,11,&input,99,9000,20000,&body_window)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_attempt_read(1,11,99,103,&out)==AUDIO_E_STALE && !memcmp(unchanged,ws63_test_em,sizeof(unchanged)));
    input.data=data;input.ticket=104;
    body_window=received;body_window.received_before_us=body_window.target.after_us;script(prepared,2);
    assert(ws63_native_tx_submit_input_window(1,11,&input,99,9000,20000,&body_window)==AUDIO_E_BUSY);
    assert(attempt_cursor==attempt_count);
    body_window=received;body_window.received_after_us=body_window.target.through_us+1;script(prepared,2);
    assert(ws63_native_tx_submit_input_window(1,11,&input,99,9000,20000,&body_window)==AUDIO_E_TIMEOUT);
    assert(ws63_native_tx_attempt_read(1,11,99,104,&out)==AUDIO_E_STALE && copy_calls==copied &&
        !memcmp(unchanged,ws63_test_em,sizeof(unchanged)));
#ifdef WS63_AUDIO_PCM_TX_CUTOFF_TRACE
    assert(attempt_cursor==attempt_count);attempt_count=0;
    ws63_tx_cutoff_snapshot snap={0},previous={0};
    assert(ws63_native_tx_cutoff_get(1,11,&snap)==AUDIO_E_BUSY);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    assert(ws63_native_tx_cutoff_get(1,11,&snap)==AUDIO_OK && snap.before_copy==1 &&
        snap.points.locked==1 && !snap.points.unknown && snap.receipt==1 && !snap.saturated);
    previous=snap;
    assert(ws63_native_tx_cutoff_get(1,12,&snap)==AUDIO_E_STALE && !memcmp(&snap,&previous,sizeof(snap)));
    assert(ws63_native_tx_cutoff_get(1,11,(void *)(ws63_test_em+512))==AUDIO_E_ARGUMENT);
    irq=1;assert(ws63_native_tx_cutoff_get(1,11,&snap)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_native_tx_resume(1,11)==AUDIO_OK);
    /* A sample exactly at the inclusive end is still on time. */
    const uint64_t ends[]={10999,11000,11010,11020,11030};
    body_window=received;
    for(unsigned i=0;i<5;i++) {
        input.ticket=105+i;body_window.target.through_us=ends[i];script(prepared,6);
        assert(ws63_native_tx_submit_input_window(1,11,&input,100,9000,20000,&body_window)==AUDIO_E_TIMEOUT);
        assert(attempt_cursor==attempt_count);
    }
    const uint64_t reversed[]={11010,11000,11020,11030,11040,11050};
    input.ticket=110;script(reversed,6);
    assert(ws63_native_tx_submit_input_window(1,11,&input,100,9000,20000,&body_window)==AUDIO_E_TIMEOUT);
    assert(attempt_cursor==attempt_count && copy_calls==copied && !memcmp(unchanged,ws63_test_em,sizeof(unchanged)));
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    assert(ws63_native_tx_cutoff_get(1,11,&snap)==AUDIO_OK && snap.before_copy==7 && snap.receipt==1 &&
           !snap.after_copy && !snap.publication && !snap.saturated);
    assert(snap.points.input_enter==1 && snap.points.input_exit==1 && snap.points.native_enter==1 &&
           snap.points.locked==previous.points.locked+1 && snap.points.eligible==1 && snap.points.unknown==1);
    assert(ws63_native_tx_resume(1,11)==AUDIO_OK);
#endif
    quiet();retired_close();
    assert(!depth);
    puts("native TX attempt: actual owner; clocks/security/copy/allocator/retirement modeled, no RF");return 0;
}
