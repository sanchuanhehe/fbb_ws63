#define WS63_PAIR_TEST_MAIN unbounded_pair_models
#include "test_native_tx_pair.c"
static ws63_native_tx_pair_window window;
static void window_setup(void)
{
    setup();window=(ws63_native_tx_pair_window){.target={98,500,2000,1},
        .received_before_us=900,.received_after_us=950};
}
static audio_result bound_pair(void)
{ return ws63_native_tx_submit_pair_window(1,11,inputs,21,900,10000,&window); }
static void cancel_and_close(void)
{
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    take(101,AUDIO_E_CANCELLED);take(102,AUDIO_E_CANCELLED);retired_close();
}
static void future(void)
{
    window.target.counter=100;assert(bound_pair()==AUDIO_OK);produce_current_group();
    assert(!programs && stats().queued==2 && stats().target_waits==1);
    counter=102;produce_current_group();assert(programs==2);
    finish(1);ws63_native_tx_result b=take(102,AUDIO_E_TX_UNCONFIRMED);
    finish(0);ws63_native_tx_result a=take(101,AUDIO_E_TX_UNCONFIRMED);
    assert(a.targeted && b.targeted && a.collection_valid && b.collection_valid &&
        a.target_wire_counter==100 && b.target_wire_counter==101 && a.wire_counter==100 && b.wire_counter==101 &&
        a.collect_after_us==500 && b.collect_through_us==2000 && a.generated_us==900 && a.accepted_us==b.accepted_us);
    assert(bound_pair()==AUDIO_E_STALE && stats().free==2);retired_close();
}
static void missed(void)
{
    assert(bound_pair()==AUDIO_OK);counter=102;produce_current_group();
    assert(!programs && stats().completed==2 && stats().target_missed==2);
    ws63_native_tx_result a=take(101,AUDIO_E_TIMEOUT),b=take(102,AUDIO_E_TIMEOUT);
    assert(!a.programmed_us && !b.programmed_us && !a.raw_valid && !b.raw_valid &&
        a.target_wire_counter==98 && b.target_wire_counter==99 && stats().free==2);
    assert(bound_pair()==AUDIO_E_STALE);retired_close();
}
static void cutoff(unsigned mode)
{
    pair_clock_count=4;for(unsigned n=0;n<4;n++)pair_clocks[n]=1000+n;
    window.target.through_us=mode==2?1003:1000u+mode-3u;
    audio_result expected=mode==2?AUDIO_OK:AUDIO_E_TIMEOUT;
    assert(bound_pair()==expected);pair_reads=pair_clock_count=0;clock_us=1004;
    if(mode==2) {
        produce_current_group();finish(0);finish(1);
        ws63_native_tx_result a=take(101,AUDIO_E_TX_UNCONFIRMED),b=take(102,AUDIO_E_TX_UNCONFIRMED);
        assert(a.accepted_us==1003 && b.accepted_us==1003 && a.collect_through_us==1003);
    } else {
        no_debt();assert(pair()==AUDIO_OK);assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
        assert(!take(101,AUDIO_E_CANCELLED).targeted && !take(102,AUDIO_E_CANCELLED).targeted);
    }
    retired_close();
}
static void prevalidation(void)
{
    const ws63_native_tx_pair_window original=window;
    for(unsigned n=0;n<12;n++) {
        window=original;audio_result expected=AUDIO_E_ARGUMENT;
        if(n==0){window.target.after_us=900;expected=AUDIO_E_BUSY;}
        if(n==1){window.target.after_us=901;expected=AUDIO_E_BUSY;}
        if(n==2){window.received_after_us=2001;expected=AUDIO_E_TIMEOUT;}
        if(n==3)window.received_after_us=899;
        if(n==4)window.received_before_us=0;
        if(n==5)window.received_before_us=899;
        if(n==6)window.received_after_us=1001;
        if(n==7)window.target.counter=99;
        if(n==8)window.target.counter=(UINT64_C(1)<<39)-2u;
        if(n==9)window.target.bounded=0;
        if(n==10)window.target.through_us=10001;
        if(n==11)window.target.after_us=2000;
        memcpy(em_before,ws63_test_em,sizeof(em_before));assert(bound_pair()==expected);no_debt();
        assert(!memcmp(em_before,ws63_test_em,sizeof(em_before)));
    }
    window=original;assert(bound_pair()==AUDIO_OK);cancel_and_close();
}
static void partial_stop(void)
{
    assert(bound_pair()==AUDIO_OK);pair_reads=0;pair_clock_count=8;
    for(unsigned n=0;n<8;n++)pair_clocks[n]=n<4?1000:10000;
    produce_current_group();pair_reads=pair_clock_count=0;assert(programs==1);
    take(102,AUDIO_E_TIMEOUT);finish(0);take(101,AUDIO_E_TX_UNCONFIRMED);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK && ws63_native_tx_resume(1,11)==AUDIO_OK);
    assert(bound_pair()==AUDIO_E_STALE);window.target.counter=100;
    assert(bound_pair()==AUDIO_OK && pair()==AUDIO_E_STATE);produce_current_group();assert(programs==1);
    counter=102;produce_current_group();assert(programs==3);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);live=present=0;
    assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);finish(0);finish(1);
    assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
    take(101,AUDIO_E_CANCELLED);take(102,AUDIO_E_CANCELLED);retired_close();
}
static void last_counter(void)
{
    window.target.counter=(UINT64_C(1)<<39)-4u;counter=window.target.counter+2u;
    assert(bound_pair()==AUDIO_OK);produce_current_group();finish(0);finish(1);
    ws63_native_tx_result a=take(101,AUDIO_E_TX_UNCONFIRMED),b=take(102,AUDIO_E_TX_UNCONFIRMED);
    assert(a.packet_counter==(UINT64_C(1)<<39)-2u && b.packet_counter==(UINT64_C(1)<<39)-1u);
    assert(bound_pair()==AUDIO_E_STALE);window.target.counter+=2;assert(bound_pair()==AUDIO_E_ARGUMENT);
    retired_close();
}
int main(int argc,char **argv)
{
    assert(argc==2);unsigned mode=(unsigned)strtoul(argv[1],NULL,10);assert(mode<12);window_setup();
    if(mode==0)future();else if(mode==1)missed();else if(mode<6)cutoff(mode);
    else if(mode==6)prevalidation();else if(mode==7)partial_stop();else if(mode==8)last_counter();
    else if(mode==9) {
        assert(pair()==AUDIO_OK && bound_pair()==AUDIO_E_STATE);
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK);take(101,AUDIO_E_CANCELLED);take(102,AUDIO_E_CANCELLED);
        assert(ws63_native_tx_resume(1,11)==AUDIO_OK && bound_pair()==AUDIO_E_STATE);retired_close();
    } else if(mode==10) {
        assert(ws63_native_tx_submit_pair_window(1,12,inputs,21,900,10000,&window)==AUDIO_E_STALE);
        tid=99;assert(bound_pair()==AUDIO_E_CONTEXT);tid=15;irq=1;assert(bound_pair()==AUDIO_E_CONTEXT);irq=0;
        void *aliases[]={env,lm,aux[0],buffers[0],ws63_test_em+512};
        for(unsigned n=0;n<sizeof(aliases)/sizeof(aliases[0]);n++)
            assert(ws63_native_tx_submit_pair_window(1,11,inputs,21,900,10000,aliases[n])==AUDIO_E_ARGUMENT);
        no_debt();retired_close();
    } else {
        const ws63_native_tx_pair_window before=window;memcpy(em_before,ws63_test_em,sizeof(em_before));clock_us=2500;
        assert(bound_pair()==AUDIO_E_TIMEOUT && !memcmp(&window,&before,sizeof(window)) &&
            !memcmp(em_before,ws63_test_em,sizeof(em_before)));no_debt();retired_close();
    }
    assert(!irq && !depth);return 0;
}
