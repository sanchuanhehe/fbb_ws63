/* Actual native FIFO and callback ownership, with modeled ROM/EM boundaries. */
#define WS63_RX_PREFIX_TEST 1
#define main retained_native_models
#include "test_native.c"
#undef main

#ifndef WS63_RX_PREFIX_STUB_TEST
static uint32_t prefix_cookie;
static unsigned prefix_seen;
static ws63_native_rx_prefix prefix_read(uint64_t through)
{
    ws63_native_rx_prefix p;
    assert(ws63_native_iob_rx_prefix_read(3,11,1,prefix_cookie,through,&p)==AUDIO_OK);
    assert(p.generation==11 && p.epoch==1 && p.handle==3 && p.cookie && p.through_wire_counter==through);
    if(prefix_cookie)assert(p.cookie==prefix_cookie);else prefix_cookie=p.cookie;
    return p;
}
#endif
static void prefix_reject(uint16_t h,uint32_t g,uint32_t epoch,uint32_t cookie,uint64_t through,audio_result want)
{
    ws63_native_rx_prefix p,saved;memset(&saved,0xa5,sizeof(saved));p=saved;
    assert(ws63_native_iob_rx_prefix_read(h,g,epoch,cookie,through,&p)==want && !memcmp(&p,&saved,sizeof(p)));
}
#ifndef WS63_RX_PREFIX_STUB_TEST
static void prefix_borrowed(const ws63_native_rx *loan)
{
    assert(!nesting && !in_irq && loan->handle==3 && loan->generation==11 && loan->stream_epoch==1);
    ws63_native_rx_prefix p=prefix_read(99);++prefix_seen;
    /* Still counted while borrowed. New data can queue behind the loan, and
     * a read from the callback cannot release or forget this tail. */
    if(loan->native_base==99) {
        assert(p.old_copies==1);
        prefix_base=101;interrupt_feed();p=prefix_read(99);
        assert(p.old_copies==1 && p.later_copies==2);
        assert(ws63_native_iob_rx_prefix_read(3,11,1,prefix_cookie,99,(void *)loan)==AUDIO_E_ARGUMENT);
        ws63_native_rx *injected=(ws63_native_rx *)(uintptr_t)loan;
        injected->metadata_valid=0;prefix_reject(3,11,1,prefix_cookie,99,AUDIO_E_DATA);injected->metadata_valid=1;
        injected->native_base=UINT64_C(1)<<39;prefix_reject(3,11,1,prefix_cookie,99,AUDIO_E_DATA);injected->native_base=99;
        injected->stream_epoch=2;prefix_reject(3,11,1,prefix_cookie,99,AUDIO_E_STALE);injected->stream_epoch=1;
    } else assert(!p.old_copies && p.later_copies);
}
#endif
int main(void)
{
    /* Preserve and execute the entire existing native lifetime model too. */
    assert(retained_native_models()==0);
    present=parent_present=1;parent_closing=0;env[265]=env[118]=0;length=7;rx_tid=15;
    assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    assert(ws63_native_iob_rx_epoch(3,11,1)==AUDIO_OK);
#ifdef WS63_RX_PREFIX_STUB_TEST
    prefix_reject(3,11,1,0,99,AUDIO_E_UNSUPPORTED);
    ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    puts("Default media RX prefix is UNSUPPORTED, output unchanged; no receive-path mutation");return 0;
#else
    prefix_callback=prefix_borrowed;
    ws63_native_stats before,after;ws63_native_iob_stats(&before);
    ws63_native_rx_prefix p=prefix_read(99);assert(!p.old_copies && !p.later_copies && !p.foreign_copies);
    ws63_native_iob_stats(&after);assert(!memcmp(&before,&after,sizeof(before)));
    prefix_reject(4,11,1,0,99,AUDIO_E_STATE);prefix_reject(3,12,1,0,99,AUDIO_E_STALE);
    prefix_reject(3,11,2,0,99,AUDIO_E_STALE);prefix_reject(3,11,1,prefix_cookie+1u,99,AUDIO_E_STALE);
    prefix_reject(3,11,0,0,99,AUDIO_E_ARGUMENT);prefix_reject(3,0,1,0,99,AUDIO_E_ARGUMENT);
    prefix_reject(3,11,1,0,(UINT64_C(1)<<39)-1u,AUDIO_E_ARGUMENT);
    rx_tid=16;prefix_reject(3,11,1,0,99,AUDIO_E_CONTEXT);rx_tid=15;
    in_irq=1;prefix_reject(3,11,1,0,99,AUDIO_E_CONTEXT);in_irq=0;
    void *aliases[]={env,lm,parent};
    for(unsigned i=0;i<sizeof(aliases)/sizeof(aliases[0]);i++)
        assert(ws63_native_iob_rx_prefix_read(3,11,1,0,99,aliases[i])==AUDIO_E_ARGUMENT);
    prefix_base=99;interrupt_feed();prefix_base=100;interrupt_feed();
    p=prefix_read(99);assert(p.old_copies==1 && p.later_copies==1);
    assert(ws63_native_iob_poll_budget(0)==AUDIO_OK);p=prefix_read(99);assert(p.old_copies==1 && p.later_copies==1);
    assert(ws63_native_iob_poll_budget(1)==AUDIO_OK && prefix_seen==1);
    p=prefix_read(99);assert(!p.old_copies && p.later_copies==2); /* later queue need not be empty */
    assert(ws63_native_iob_poll()==AUDIO_OK && prefix_seen==3);
    /* Wrap the actual ring repeatedly; no pause, epoch bump or synthetic FREE. */
    for(unsigned round=0;round<3;round++) {
        for(unsigned i=0;i<AUDIO_RX_SLOTS;i++) {prefix_base=100u+i;interrupt_feed();}
        p=prefix_read(99);assert(!p.old_copies && p.later_copies==AUDIO_RX_SLOTS);
        assert(ws63_native_iob_poll()==AUDIO_OK);
    }
    second_present=1;second_env[6]=0x83;second_env[40]=4;
    assert(ws63_native_iob_bind_rx(4,12)==AUDIO_OK);
    fill();in_irq=1;evt_task_gle_iob_process_rx_content_isr(second_env,0,7);in_irq=0;
    p=prefix_read(99);assert(!p.old_copies && !p.later_copies && p.foreign_copies==1);
    ws63_native_rx_drain other;assert(ws63_native_iob_rx_drain_begin(4,12,0,&other)==AUDIO_OK);
    assert(ws63_native_iob_poll()==AUDIO_OK && ws63_native_iob_rx_drain_end(&other,0)==AUDIO_OK);
    ws63_native_iob_retire(4);second_present=0;assert(ws63_native_iob_unbind(4)==AUDIO_OK);
    ws63_native_rx_drain own;assert(ws63_native_iob_rx_drain_begin(3,11,1,&own)==AUDIO_OK);
    prefix_reject(3,11,1,prefix_cookie,99,AUDIO_E_STATE);
    assert(ws63_native_iob_rx_drain_end(&own,0)==AUDIO_OK);
    prefix_reject(3,11,1,prefix_cookie,99,AUDIO_E_STATE);
    ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    present=1;assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    assert(ws63_native_iob_rx_epoch(3,11,1)==AUDIO_OK);
    prefix_reject(3,11,1,prefix_cookie,99,AUDIO_E_STALE);prefix_cookie=0;p=prefix_read(99);
    parent_closing=1;prefix_reject(3,11,1,prefix_cookie,99,AUDIO_E_STATE);parent_closing=0;
    ws63_native_iob_fail(3,11,AUDIO_E_DATA);prefix_reject(3,11,1,prefix_cookie,99,AUDIO_E_STATE);
    ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    puts("Native RX prefix model PASS: old borrowers included, later/foreign copies continue, exact cookie/epoch, no pause/credit/ownership change");return 0;
#endif
}
