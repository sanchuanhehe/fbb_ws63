/* Original pool/producer/free/take implementation, not radio/EEQ proof. */
#define WS63_TX_PREFIX_TEST 1
#define main retained_fifo_models
#include "test_native_tx.c"
#undef main
#ifdef WS63_TX_PREFIX_STUB_TEST
int main(void)
{
    ws63_native_tx_prefix p,saved;memset(&saved,0xa5,sizeof(saved));p=saved;
    assert(ws63_native_tx_prefix_read(1,11,21,99,&p)==AUDIO_E_UNSUPPORTED && !memcmp(&p,&saved,sizeof(p)));
    native_profile(1);live=present=1;clock_us=1000;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    ws63_native_tx_stats before,after;ws63_native_tx_stats_get(&before);
    assert(ws63_native_tx_prefix_read(1,11,21,99,&p)==AUDIO_E_UNSUPPORTED && !memcmp(&p,&saved,sizeof(p)));
    ws63_native_tx_stats_get(&after);assert(!memcmp(&before,&after,sizeof(before)));retired_close();
    puts("unregistered media prefix default returns UNSUPPORTED without output/owner side effects");return 0;
}
#else
static uint8_t pcm[320];
static void open_group(void)
{
    live=present=1;mic=0;counter=100;clock_us=1000;clock_count=clock_cursor=0;
    native_profile(1);p16(env+100,80);p16(env+102,0);memset(pcm,0x63,sizeof(pcm));
    assert(ws63_native_tx_open(1,11,sizeof(pcm))==AUDIO_OK);
}

static audio_result bounded(uint32_t ticket,uint64_t wire)
{
    ws63_native_tx_window w={.counter=wire,.after_us=800,.through_us=40000,.bounded=1};
    return ws63_native_tx_submit_window(1,11,ticket,pcm,sizeof(pcm),21,900,50000,&w);
}
static ws63_native_tx_prefix read_prefix(uint64_t through)
{
    ws63_native_tx_prefix p;
    assert(ws63_native_tx_prefix_read(1,11,21,through,&p)==AUDIO_OK);
    assert(p.generation==11 && p.source_generation==21 && p.handle==1 && p.through_wire_counter==through);
    return p;
}
static void reject(uint16_t h,uint32_t g,uint32_t stream,uint64_t through,audio_result want)
{
    ws63_native_tx_prefix p,saved;memset(&saved,0xa5,sizeof(saved));p=saved;
    assert(ws63_native_tx_prefix_read(h,g,stream,through,&p)==want && !memcmp(&p,&saved,sizeof(p)));
}
static void continuous_pool(void)
{
    open_group();unsigned allocations=alloc_calls,freed=free_calls;
    assert(bounded(1,99)==AUDIO_OK && bounded(2,100)==AUDIO_OK);program();
    ws63_native_tx_stats before_read,after_read;ws63_native_tx_stats_get(&before_read);
    ws63_native_tx_prefix p=read_prefix(99);ws63_native_tx_stats_get(&after_read);
    assert(!memcmp(&before_read,&after_read,sizeof(before_read)));
    assert(p.old_inflight==1 && p.later_queued==1 && !p.old_collected && !p.free);
    void *old=last_node;
    program();void *later=last_node;
    assert(old!=later);
    model_prog[1]=model_prog[0];reject(1,11,21,99,AUDIO_E_DATA);model_prog[1]=later;
    p=read_prefix(99);
    assert(p.current_wire_counter==101 && p.old_inflight==1 && p.later_inflight==1 && !p.old_collected);
    last_node=old;returned(0x80,0x80);p=read_prefix(99);
    assert(p.old_done==1 && p.later_inflight==1 && !p.old_collected); /* safe return != credit */
    ws63_native_tx_result done;
    assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.ticket==1 && done.result==AUDIO_E_TX_UNCONFIRMED);
    p=read_prefix(99);assert(p.old_collected && p.free==1 && p.later_inflight==1);
    assert(bounded(3,101)==AUDIO_OK);program(); /* producer continues while laterPD is live */
    void *newest=last_node;
    p=read_prefix(99);assert(p.old_collected && p.later_inflight==2 && !p.free);
    last_node=later;returned(0,0);p=read_prefix(99);assert(p.old_collected && p.later_done==1 && p.later_inflight==1);
    assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.ticket==2);
    last_node=newest;returned(0,0);assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.ticket==3);
    p=read_prefix(101);assert(p.old_collected && p.free==2);
    assert(alloc_calls==allocations && free_calls==freed);
    ws63_native_tx_stats stats;ws63_native_tx_stats_get(&stats);
    assert(!stats.paused && !stats.drain_held && stats.free==2 && stats.submitted==3 && stats.collected==3 &&
        stats.programmed==3 && stats.returned==3 && !stats.cancelled);
    retired_close();
}
static void invalid_and_cancelled(void)
{
    open_group();reject(1,11,21,99,AUDIO_E_UNSUPPORTED); /* no accepted targeted mode */
    assert(bounded(1,99)==AUDIO_OK);produce_current_group();
    reject(2,11,21,99,AUDIO_E_STATE);reject(1,12,21,99,AUDIO_E_STALE);
    reject(1,11,22,99,AUDIO_E_STALE);reject(1,11,0,99,AUDIO_E_ARGUMENT);
    reject(1,11,21,(UINT64_C(1)<<39)-1u,AUDIO_E_ARGUMENT);
    tid=99;reject(1,11,21,99,AUDIO_E_CONTEXT);tid=15;
    irq=1;reject(1,11,21,99,AUDIO_E_CONTEXT);irq=0;
    void *aliases[]={env,lm,nodes[0],aux[0],buffers[0],ws63_test_em+u16(buffers[0]+4)};
    for(unsigned i=0;i<sizeof(aliases)/sizeof(aliases[0]);i++)
        assert(ws63_native_tx_prefix_read(1,11,21,99,aliases[i])==AUDIO_E_ARGUMENT);
    mic=1;reject(1,11,21,99,AUDIO_E_SECURITY);mic=0;
    legacy_queue=1;reject(1,11,21,99,AUDIO_E_STATE);legacy_queue=0;
    ++model_count_extra;reject(1,11,21,99,AUDIO_E_DATA);--model_count_extra;
    model_count_extra=3;reject(1,11,21,99,AUDIO_E_DATA);model_count_extra=0;
    void *saved=model_prog[0];model_prog[0]=(void *)99;reject(1,11,21,99,AUDIO_E_DATA);model_prog[0]=saved;
    model_tail=saved;reject(1,11,21,99,AUDIO_E_DATA);model_tail=NULL; /* cycle, no unbounded traversal */
    ++clock_us;clock_us+=20000;reject(1,11,21,99,AUDIO_E_STALE);clock_us=1000;
    returned(0,0);ws63_native_tx_result done;assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK);
    assert(bounded(2,103)==AUDIO_OK);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);reject(1,11,21,99,AUDIO_E_STATE);
    assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.result==AUDIO_E_CANCELLED);
    assert(ws63_native_tx_quiescent(1,11)==AUDIO_OK && ws63_native_tx_resume(1,11)==AUDIO_OK);
    produce_current_group();ws63_native_tx_prefix p=read_prefix(99);
    assert(!p.old_collected && p.current_wire_counter==99); /* equality is not past */
    counter=101;produce_current_group();p=read_prefix(99);assert(p.old_collected && p.free==2);
    present=0;reject(1,11,21,99,AUDIO_E_STATE);present=1;
    retired_close();
    open_group();
    assert(ws63_native_tx_submit_group(1,11,1,pcm,sizeof(pcm),21,900,50000,110)==AUDIO_OK);
    produce_current_group();reject(1,11,21,99,AUDIO_E_UNSUPPORTED);retired_close();
    open_group();counter=(UINT64_C(1)<<39)-2u;
    assert(bounded(1,counter-1u)==AUDIO_OK);program();returned(0,0);
    assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK);
    p=read_prefix((UINT64_C(1)<<39)-3u);assert(p.old_collected && p.free==2);
    ++counter;produce_current_group();reject(1,11,21,99,AUDIO_E_DATA);retired_close();
}
int main(void)
{
    continuous_pool();invalid_and_cancelled();
    puts("bounded TX prefix accounting: actual pool/program/return/take MODEL PASS; not native EEQ/RF or update grant");
    return 0;
}

#endif
