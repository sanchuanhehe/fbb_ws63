/* Real fixed-pool producer and retirement; modeled native ABI, not RF/SDUs. */
#define main retained_tx_fixture
#define evt_task_gle_iob_get_base fixture_get_base
#define evt_task_gle_iob_prog_tx_node fixture_program_node
#define em_alloc_gle_pri_tx_buff fixture_batch_buffer
#include "test_native_tx.c"
#undef main
#undef evt_task_gle_iob_get_base
#undef evt_task_gle_iob_prog_tx_node
#undef em_alloc_gle_pri_tx_buff
static unsigned pending_nodes[2],corrupt_readback,lose_security,mutate_on_alloc;
void *em_alloc_gle_pri_tx_buff(void)
{ void *p=fixture_batch_buffer();if(mutate_on_alloc)env[353]=1;return p; }
#ifdef WS63_AUDIO_PCM_SECURE
static audio_result private_health=AUDIO_OK;
audio_result ws63_native_iob_secure(uint16_t h,uint32_t gen)
{ assert(depth && h==1 && gen==11);return private_health; }
#endif
uint64_t evt_task_gle_iob_get_base(uint16_t h,unsigned rx) { return fixture_get_base(h,rx); }
void evt_task_gle_iob_prog_tx_node(void *e,void *node)
{
    fixture_program_node(e,node);unsigned i=u16((uint8_t *)node+4);
    assert(!pending_nodes[i]);pending_nodes[i]=1;
    if(corrupt_readback)p16(ws63_test_em+64+28*i+2,7);
    if(lose_security) {
#ifdef WS63_AUDIO_PCM_SECURE
        private_health=AUDIO_E_SECURITY;
#else
        mic=1;
#endif
    }
}
static void finish(unsigned i)
{ assert(pending_nodes[i]);last_node=nodes[i];returned(0,0);pending_nodes[i]=0; }
static void submit(uint32_t ticket,uint64_t deadline)
{
    uint8_t data[320];memset(data,0x63,sizeof(data));
    assert(ws63_native_tx_submit(1,11,ticket,data,sizeof(data),deadline)==AUDIO_OK);
}
static ws63_native_tx_result take(uint32_t ticket,audio_result result)
{
    ws63_native_tx_result r;assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK);
    assert(r.ticket==ticket && r.result==result);return r;
}
static ws63_native_tx_stats snapshot(void)
{ ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);return s; }
static void close_all(void)
{
    live=present=0;
    for(unsigned i=0;i<2;i++)if(pending_nodes[i])finish(i);
    retired_close();assert(!depth && !irq);
}
int main(int argc,char **argv)
{
    assert(argc==2);native_profile(2);
#ifdef WS63_AUDIO_PCM_SECURE
    mic=1;
#endif
    if(!strcmp(argv[1],"repeat"))native_profile(1);
    if(!strcmp(argv[1],"carry"))counter=UINT64_C(0x100000000);
    if(!strcmp(argv[1],"limit"))counter=(UINT64_C(1)<<39)-2;
    if(!strcmp(argv[1],"profile")) {
        unsigned allocations=alloc_calls;
        env[353]=3;assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);
        native_profile(2);p16(env+346,1);assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);
        native_profile(2);env[351]=2;assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);
        native_profile(2);env[49]=2;assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);
        assert(alloc_calls==allocations);native_profile(2);
    }
    if(!strcmp(argv[1],"reconfigure")) {
        mutate_on_alloc=1;assert(ws63_native_tx_open(1,11,320)==AUDIO_E_STALE);
        for(unsigned i=0;i<2;i++)assert(!allocated[i] && !buffer_used[i]);
        mutate_on_alloc=0;native_profile(2);
    }
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    unsigned allocations=alloc_calls;
    if(!strcmp(argv[1],"batch") || !strcmp(argv[1],"carry") || !strcmp(argv[1],"limit")) {
        uint64_t base=counter;submit(1,10000);submit(2,10000);produce_current_group();
        ws63_native_tx_stats s=snapshot();assert(programs==2 && s.inflight==2 && s.counter_used==2 &&
            s.new_packets==2 && s.batch_high==2 && s.program_groups==1 && !s.counter_faults);
        uint8_t data[320];memset(data,0x63,sizeof(data));
        assert(ws63_native_tx_submit(1,11,3,data,sizeof(data),10000)==AUDIO_E_NO_CREDIT);
        finish(1);assert(ws63_native_tx_submit(1,11,3,data,sizeof(data),10000)==AUDIO_E_NO_CREDIT);
        ws63_native_tx_result b=take(2,AUDIO_E_TX_UNCONFIRMED);
        finish(0);ws63_native_tx_result a=take(1,AUDIO_E_TX_UNCONFIRMED);
        assert(a.packet_counter==base && b.packet_counter==base+1 &&
            a.wire_counter==base-2 && b.wire_counter==base-1 &&
            a.wire_sequence==0 && b.wire_sequence==1);
        submit(3,10000);produce_current_group();
        s=snapshot();assert(programs==2 && s.queued==1 && s.group_quota_waits==1 && !s.counter_faults);
        counter+=2;produce_current_group();
        if(!strcmp(argv[1],"limit")) {
            s=snapshot();assert(programs==2 && !live && s.counter_faults==1);
            assert(!take(3,AUDIO_E_CANCELLED).raw_valid);
        } else {
            assert(programs==3);finish(0);a=take(3,AUDIO_E_TX_UNCONFIRMED);
            assert(a.packet_counter==base+2 && a.wire_counter==base && a.wire_sequence==0);
        }
    } else if(!strcmp(argv[1],"repeat")) {
        submit(1,10000);submit(2,10000);produce_current_group();assert(programs==1);
        produce_current_group();assert(programs==1 && snapshot().group_quota_waits==1);
        finish(0);ws63_native_tx_result a=take(1,AUDIO_E_TX_UNCONFIRMED);
        produce_current_group();assert(programs==1 && snapshot().group_quota_waits==2);
        ++counter;produce_current_group();finish(1);ws63_native_tx_result b=take(2,AUDIO_E_TX_UNCONFIRMED);
        assert(b.wire_counter==a.wire_counter+1 && b.packet_counter==a.packet_counter+1);
    } else if(!strcmp(argv[1],"pause")) {
        submit(1,10000);produce_current_group();finish(0);
        ws63_native_tx_result a=take(1,AUDIO_E_TX_UNCONFIRMED);
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK && ws63_native_tx_quiescent(1,11)==AUDIO_OK);
        assert(ws63_native_tx_resume(1,11)==AUDIO_OK);submit(2,10000);produce_current_group();
        finish(0);ws63_native_tx_result b=take(2,AUDIO_E_TX_UNCONFIRMED);
        assert(b.wire_counter==a.wire_counter+1 && b.wire_sequence==1 && snapshot().counter_used==2);
        submit(3,10000);produce_current_group();assert(programs==2);
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK);take(3,AUDIO_E_CANCELLED);
    } else if(!strcmp(argv[1],"expire")) {
        submit(1,1100);submit(2,10000);clock_us=1200;produce_current_group();
        ws63_native_tx_result a=take(1,AUDIO_E_TIMEOUT);
        assert(!a.raw_valid && !a.packet_counter && programs==1 && snapshot().counter_used==1);
        finish(1);a=take(2,AUDIO_E_TX_UNCONFIRMED);
        assert(a.wire_counter==98 && !a.wire_sequence);
    } else if(!strcmp(argv[1],"backward") || !strcmp(argv[1],"profile")) {
        submit(1,10000);produce_current_group();submit(2,10000);
        if(!strcmp(argv[1],"backward"))counter-=2;else env[353]=1;
        unsigned signals=completion_signals;
        produce_current_group();ws63_native_tx_stats s=snapshot();
        assert(!live && programs==1 && s.inflight==1 && s.counter_faults==1 && completion_signals>signals);
        live=present=0;assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
        assert(!take(2,AUDIO_E_CANCELLED).raw_valid);finish(0);take(1,AUDIO_E_CANCELLED);
    } else if(!strcmp(argv[1],"readback") || !strcmp(argv[1],"security")) {
        if(!strcmp(argv[1],"readback"))corrupt_readback=1;else lose_security=1;
        submit(1,10000);submit(2,10000);unsigned signals=completion_signals;produce_current_group();
        ws63_native_tx_stats s=snapshot();assert(!live && programs==1 && s.inflight==1 &&
            s.counter_used==1 && s.reserved_txpd==2 && s.reserved_buffers==2 && completion_signals>signals);
        take(2,corrupt_readback?AUDIO_E_CANCELLED:AUDIO_E_SECURITY);
        present=0;assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
        finish(0);take(1,AUDIO_E_CANCELLED);
    } else {
        assert(!strcmp(argv[1],"stop") || !strcmp(argv[1],"reconfigure"));
        submit(1,10000);submit(2,10000);produce_current_group();
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK && ws63_native_tx_quiescent(1,11)==AUDIO_E_BUSY);
        live=present=0;assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
        finish(0);finish(1);assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
        take(1,AUDIO_E_CANCELLED);take(2,AUDIO_E_CANCELLED);
        assert(ws63_native_tx_quiescent(1,11)==AUDIO_OK);
    }
    assert(alloc_calls==allocations);close_all();
    puts("Bounded native PDU counter/credit batch model; NOT multi-SDU RF acceptance");return 0;
}
