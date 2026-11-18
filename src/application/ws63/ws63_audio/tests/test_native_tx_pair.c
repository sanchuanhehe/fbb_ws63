/* Actual native owner; allocator, clock, MMIO, security/retirement are fixtures.
 * Pair input is opaque. This does not enable a standard framing mode on boards. */
#define main original_single_owner_models
#define uapi_tcxo_get_us fixture_clock
#ifdef WS63_PAIR_DYNAMIC_PAYLOAD
#define evt_task_gle_iob_prog_tx_node fixture_program_node
#endif
#include "test_native_tx.c"
#ifdef WS63_PAIR_DYNAMIC_PAYLOAD
#undef evt_task_gle_iob_prog_tx_node
void evt_task_gle_iob_prog_tx_node(void *e,void *node)
{
    unsigned n=u16((uint8_t *)node+4);
    programmed_length=u16(aux[n]+4);programmed_first=ws63_test_em[u16(buffers[n]+4)];
    fixture_program_node(e,node);
}
#endif
#undef uapi_tcxo_get_us
#undef main
#include <stdlib.h>
static uint64_t pair_clocks[8];
static unsigned pair_reads,pair_clock_count,mutate_clock;
#ifdef WS63_PAIR_CLOCK_DEPTH_TRACE
static unsigned pair_depths[8],pair_depth_count;
#endif
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
static unsigned fail_second_copy;
#endif
#ifdef WS63_AUDIO_PCM_SECURE
static audio_result pair_security=AUDIO_OK;
audio_result ws63_native_iob_secure(uint16_t h,uint32_t g)
{ assert(depth && h==1 && g==11);return pair_security; }
#endif
uint64_t uapi_tcxo_get_us(void)
{
#ifdef WS63_PAIR_CLOCK_DEPTH_TRACE
    if(pair_depth_count<8)pair_depths[pair_depth_count++]=depth;
#endif
    uint64_t value=pair_reads<pair_clock_count?pair_clocks[pair_reads]:fixture_clock();
    ++pair_reads;
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
    if(fail_second_copy && pair_reads==2)copy_fail=1;
#endif
    if(mutate_clock==pair_reads) {
#ifdef WS63_AUDIO_PCM_SECURE
        pair_security=AUDIO_E_SECURITY;
#else
        mic=1;
#endif
    }
    return value;
}
static uint8_t first[320],second[320],em_before[4096];
static ws63_native_tx_input inputs[2];
static void setup(void)
{
    native_profile(2);live=present=1;clock_us=1000;counter=100;
    pair_reads=pair_clock_count=mutate_clock=clock_count=clock_cursor=0;
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
    fail_second_copy=copy_fail=copy_calls=0;
#endif
#ifdef WS63_AUDIO_PCM_SECURE
    mic=1;pair_security=AUDIO_OK;
#else
    mic=0;
#endif
    memset(first,0x63,sizeof(first));memset(second,0x63,sizeof(second));
    inputs[0]=(ws63_native_tx_input){.data=first,.ticket=101,.length=sizeof(first)};
    inputs[1]=(ws63_native_tx_input){.data=second,.ticket=102,.length=sizeof(second)};
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
}
static audio_result pair(void)
{ return ws63_native_tx_submit_pair(1,11,inputs,21,900,10000); }
static ws63_native_tx_stats stats(void)
{ ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);return s; }
static void no_debt(void)
{
    ws63_native_tx_stats s=stats();
    assert(!s.submitted && !s.programmed && !s.returned && !s.collected && s.free==2 &&
        !s.queued && !s.inflight && !s.completed && !s.program_groups);
}
static void producer_rejected(audio_result expected)
{
    ws63_native_tx_producer_reference out,before;memset(&out,0xa5,sizeof(out));before=out;
    ws63_native_tx_stats was=stats();memcpy(em_before,ws63_test_em,sizeof(em_before));
    uint8_t prior_env[sizeof(env)];memcpy(prior_env,env,sizeof(env));
    assert(ws63_native_tx_producer(1,11,&out)==expected && !memcmp(&out,&before,sizeof(out)));
    ws63_native_tx_stats after=stats();
    assert(!memcmp(&was,&after,sizeof(was)) && !memcmp(em_before,ws63_test_em,sizeof(em_before)) &&
        !memcmp(prior_env,env,sizeof(env)) && !depth);
}
static void producer_reference(void)
{
    for(unsigned count=1;count<=2;count++) {
        setup();if(count==1){retired_close();live=present=1;native_profile(1);assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);}
        p16(env+100,80);p16(env+102,0);producer_rejected(AUDIO_E_BUSY);
        produce_current_group();no_debt();
        ws63_native_tx_producer_reference out;assert(ws63_native_tx_producer(1,11,&out)==AUDIO_OK &&
            out.first_wire_pdu==100u-count && out.new_pdus==count && out.producer_us==1000 &&
            out.observed_us==1000 && out.group_ticks==80 && out.generation==11 && out.handle==1);
        ws63_native_tx_group_reference legacy={0};
        assert(ws63_native_tx_current_group(1,11,&legacy)==(count==1?AUDIO_OK:AUDIO_E_BUSY));
        if(count==1)assert(legacy.counter==out.first_wire_pdu && legacy.producer_us==out.producer_us && legacy.group_ticks==out.group_ticks);
        assert(ws63_native_tx_producer(1,11,NULL)==AUDIO_E_ARGUMENT);
        assert(ws63_native_tx_producer(1,11,(void *)(UINTPTR_MAX-1u))==AUDIO_E_ARGUMENT);
        memcpy(em_before,ws63_test_em,sizeof(em_before));
        assert(ws63_native_tx_producer(1,11,(void *)env)==AUDIO_E_ARGUMENT &&
            ws63_native_tx_producer(1,11,(void *)nodes[0])==AUDIO_E_ARGUMENT &&
            ws63_native_tx_producer(1,11,(void *)ws63_test_em)==AUDIO_E_ARGUMENT &&
            !memcmp(em_before,ws63_test_em,sizeof(em_before)));
        tid=99;producer_rejected(AUDIO_E_CONTEXT);tid=15;irq=1;producer_rejected(AUDIO_E_CONTEXT);irq=0;
        ws63_native_tx_producer_reference saved=out;
        assert(ws63_native_tx_producer(1,12,&out)==AUDIO_E_STALE && !memcmp(&out,&saved,sizeof(out)));
        p16(env+346,(uint16_t)(count+1u));producer_rejected(AUDIO_E_STALE);p16(env+346,(uint16_t)count);
        env[351]=2;producer_rejected(AUDIO_E_STALE);env[351]=1;
        env[49]=2;producer_rejected(AUDIO_E_STALE);env[49]=1;
        env[353]=(uint8_t)(count==1?2:1);producer_rejected(AUDIO_E_STALE);env[353]=(uint8_t)count;
        p16(env+100,81);producer_rejected(AUDIO_E_STALE);p16(env+100,80);
        clock_us=999;producer_rejected(AUDIO_E_STALE);clock_us=16001;producer_rejected(AUDIO_E_STALE);
        clock_us=16000;assert(ws63_native_tx_producer(1,11,&out)==AUDIO_OK && out.observed_us==16000);
        clock_us=1000;
        if(count==2){counter=101;producer_rejected(AUDIO_E_DATA);counter=100;}
        counter=(UINT64_C(1)<<39)-2u+count;
        assert(ws63_native_tx_producer(1,11,&out)==AUDIO_OK && out.first_wire_pdu==(UINT64_C(1)<<39)-2u);
        counter=(UINT64_C(1)<<39)+count;producer_rejected(AUDIO_E_DATA);counter=100;
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK);producer_rejected(AUDIO_E_STATE);
        assert(ws63_native_tx_resume(1,11)==AUDIO_OK);live=0;producer_rejected(AUDIO_E_STATE);live=1;
        no_debt();retired_close();producer_rejected(AUDIO_E_STATE);
    }
    puts("PRODUCER_REFERENCE_MODEL BN1_BN2=1 legacy_BN1_only=1 errors_unchanged=1 resources_unchanged=1 clock_counter_security=fixtures no_RF=1");
}
static void finish(unsigned n)
{ last_node=nodes[n];returned(0,0); }
static ws63_native_tx_result take(unsigned ticket,audio_result result)
{
    ws63_native_tx_result r;assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK &&
        r.ticket==ticket && r.result==result);return r;
}
static void normal(void)
{
    setup();assert(pair()==AUDIO_OK);
    ws63_native_tx_stats s=stats();assert(s.submitted==2 && s.queued==2 && !s.free);
    assert(pair()==AUDIO_E_NO_CREDIT);
    assert(ws63_native_tx_submit(1,11,999,first,320,10000)==AUDIO_E_STATE);
    produce_current_group();assert(stats().programmed==2 && stats().counter_used==2);
    finish(1);assert(pair()==AUDIO_E_NO_CREDIT);
    ws63_native_tx_result b=take(102,AUDIO_E_TX_UNCONFIRMED);
    assert(pair()==AUDIO_E_NO_CREDIT); /* first still in-flight */
    finish(0);ws63_native_tx_result a=take(101,AUDIO_E_TX_UNCONFIRMED);
    assert(a.source_generation==b.source_generation && a.source_generation==21 &&
        a.wire_counter==98 && b.wire_counter==99 && a.accepted_valid && b.accepted_valid &&
        a.accepted_us==b.accepted_us && a.submitted_us<=a.accepted_us && b.submitted_us<=b.accepted_us);
    assert(pair()==AUDIO_OK);produce_current_group();assert(stats().programmed==2);
    counter+=2;produce_current_group();assert(stats().programmed==4);
    finish(0);finish(1);take(101,AUDIO_E_TX_UNCONFIRMED);take(102,AUDIO_E_TX_UNCONFIRMED);
    assert(stats().free==2 && stats().submitted==stats().collected);retired_close();
}
static void rejection(unsigned mode)
{
    setup();audio_result expected=AUDIO_E_ARGUMENT;
    if(mode==1)inputs[1].ticket=inputs[0].ticket;
    if(mode==2)inputs[1].length=321;
    if(mode==3)inputs[1].data=ws63_test_em+u16(buffers[0]+4);
    if(mode==4)inputs[1].data=env;
    if(mode==5) { native_profile(1);expected=AUDIO_E_STALE; }
    if(mode==6) { assert(ws63_native_tx_pause(1,11)==AUDIO_OK);expected=AUDIO_E_STATE; }
    if(mode==7) { tid=99;expected=AUDIO_E_CONTEXT; }
    if(mode==8) { irq=1;expected=AUDIO_E_CONTEXT; }
    if(mode==9) { clock_us=10000;expected=AUDIO_E_TIMEOUT; }
    if(mode==10){clock_us=0;expected=AUDIO_E_DATA;}
    if(mode==11){env[265]=1;expected=AUDIO_E_SECURITY;}
    memcpy(em_before,ws63_test_em,sizeof(em_before));
    assert(pair()==expected);
    tid=15;irq=0;env[265]=0;native_profile(2);
    no_debt();assert(!memcmp(em_before,ws63_test_em,sizeof(em_before)));
    inputs[1]=(ws63_native_tx_input){.data=second,.ticket=102,.length=sizeof(second)};
    if(mode==6)assert(ws63_native_tx_resume(1,11)==AUDIO_OK);
    clock_us=1000;assert(pair()==AUDIO_OK);assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    take(101,AUDIO_E_CANCELLED);take(102,AUDIO_E_CANCELLED);retired_close();
}
static void copy_clock_failure(unsigned mode)
{
    setup();pair_clock_count=4;
    for(unsigned i=0;i<4;i++)pair_clocks[i]=1000+i;
    audio_result expected=AUDIO_E_TIMEOUT;
    if(mode<3)pair_clocks[mode+1u]=10000; /* either copy or tentative publication */
    else if(mode==3){pair_clocks[2]=999;expected=AUDIO_E_DATA;}
    else {mutate_clock=3;expected=AUDIO_E_SECURITY;}
    assert(pair()==expected);no_debt();assert(!programs);
    pair_clock_count=pair_reads=mutate_clock=0;
#ifdef WS63_AUDIO_PCM_SECURE
    pair_security=AUDIO_OK;
#else
    mic=0;
#endif
    assert(pair()==AUDIO_OK);assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    take(101,AUDIO_E_CANCELLED);take(102,AUDIO_E_CANCELLED);retired_close();
}
static void stop_after_partial_program(void)
{
    setup();assert(pair()==AUDIO_OK);
    /* One actual programmed fragment, then the shared deadline expires. */
    pair_clock_count=8;pair_reads=0;
    for(unsigned i=0;i<8;i++)pair_clocks[i]=i<4?1000:10000;
    produce_current_group();pair_clock_count=pair_reads=0;assert(stats().programmed==1);
    take(102,AUDIO_E_TIMEOUT);finish(0);take(101,AUDIO_E_TX_UNCONFIRMED);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK && ws63_native_tx_quiescent(1,11)==AUDIO_OK);
    assert(ws63_native_tx_resume(1,11)==AUDIO_OK && pair()==AUDIO_OK);
    unsigned before=programs;produce_current_group();assert(programs==before && stats().queued==2);
    counter+=2;produce_current_group();assert(programs==before+2);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);live=present=0;
    assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
    finish(0);finish(1);assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
    take(101,AUDIO_E_CANCELLED);take(102,AUDIO_E_CANCELLED);
    assert(ws63_native_tx_quiescent(1,11)==AUDIO_OK);retired_close();
}
static void existing_fifo_is_not_reinterpreted_as_a_pair(void)
{
    setup();assert(ws63_native_tx_submit_origin(1,11,777,first,320,21,900,10000)==AUDIO_OK);
    ws63_native_tx_stats before=stats();
    assert(pair()==AUDIO_E_STATE);
    ws63_native_tx_stats after=stats();assert(!memcmp(&before,&after,sizeof(before)));
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);take(777,AUDIO_E_CANCELLED);
    assert(ws63_native_tx_resume(1,11)==AUDIO_OK && pair()==AUDIO_E_STATE && stats().free==2);
    retired_close();
}
#ifndef WS63_PAIR_TEST_MAIN
#define WS63_PAIR_TEST_MAIN main
#endif
int WS63_PAIR_TEST_MAIN(int argc,char **argv)
{
    assert(argc==2);unsigned mode=(unsigned)strtoul(argv[1],NULL,10);
    if(mode==20)producer_reference();
    else if(!mode)normal();else if(mode<12)rejection(mode);else if(mode<17)copy_clock_failure(mode-12);
    else if(mode==17)stop_after_partial_program();
    else if(mode==19)existing_fifo_is_not_reinterpreted_as_a_pair();
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
    else {
        assert(mode==18);setup();fail_second_copy=1;
        assert(pair()==AUDIO_E_DATA && copy_calls==2);no_debt();
        fail_second_copy=copy_fail=0;pair_reads=0;
        assert(pair()==AUDIO_OK && ws63_native_tx_pause(1,11)==AUDIO_OK);
        take(101,AUDIO_E_CANCELLED);take(102,AUDIO_E_CANCELLED);retired_close();
    }
#else
    else assert(0);
#endif
    assert(!irq && !depth);return 0;
}
