/* Actual kernel hook/queue capture C. Native dispatch/DMA/IRQ/clock are fixtures. */
#define main original_irq_cost_model
#include "test_irq_cost.c"
#undef main
#include "ws63_controller_clock.h"
uint8_t ws63_irq_test_em[1024] __attribute__((aligned(4)));
uint8_t *g_gle_isr_queue_head;
uint8_t g_gle_isr_queue_idx,g_gle_isr_queue_max_deep,g_em_gle_int_queue_cnt;
uint16_t g_em_gle_int_queue_offset;
uint32_t g_em_size,g_gle_isr_process_tbl[25];
void dts_osal_gle_isr(void) {}
static ws63_gle_irq_clock stamp;
static unsigned stamp_reads;
audio_result ws63_native_llcp_irq_clock_read(ws63_gle_irq_clock *out)
{
    assert(irq && depth);
    ++stamp_reads;
    if(!stamp.sequence)return AUDIO_E_BUSY;
    *out=stamp;return AUDIO_OK;
}
static uint32_t *head(void)
{ return (uint32_t *)(ws63_irq_test_em+g_em_gle_int_queue_offset+(unsigned)g_gle_isr_queue_idx*8u); }
static void setup(unsigned type)
{
    stamp=(ws63_gle_irq_clock){0};
    memset(ws63_irq_test_em,0,sizeof(ws63_irq_test_em));
    g_em_size=sizeof(ws63_irq_test_em);g_em_gle_int_queue_offset=64;
    g_gle_isr_queue_head=ws63_irq_test_em+64;g_gle_isr_queue_max_deep=4;
    g_em_gle_int_queue_cnt=4;g_gle_isr_queue_idx=3;
    for(unsigned i=0;i<25;++i)g_gle_isr_process_tbl[i]=0x130000u+i*4u;
    head()[0]=UINT32_C(0x80000000)|(type<<25)|0x170001u;head()[1]=0x12345678;
    clock_us+=1000;assert(ws63_irq_cost_begin(7,19,3)==AUDIO_OK);
}
static void gle_enter(void)
{ ++clock_us;irq=1;OsIntConsumeTimeEnter(47,(uint32_t)(uintptr_t)dts_osal_gle_isr);irq=0; }
static void gle_leave(void)
{ clock_us+=100;irq=1;OsIntConsumeTimeExit(47,(uint32_t)(uintptr_t)dts_osal_gle_isr);irq=0; }
int main(void)
{
    assert(original_irq_cost_model()==0);
    setup(7);uint8_t before[sizeof(ws63_irq_test_em)];memcpy(before,ws63_irq_test_em,sizeof(before));
    unsigned n=reads;gle_enter();assert(reads==n+1 && !memcmp(before,ws63_irq_test_em,sizeof(before)));
    stamp=(ws63_gle_irq_clock){.before_us=clock_us+5,.after_us=clock_us+12,.sequence=9};
    uint32_t w=head()[0];head()[0]&=UINT32_C(0x7fffffff);g_gle_isr_queue_idx=0;
    memcpy(before,ws63_irq_test_em,sizeof(before));n=reads;gle_leave();assert(reads==n+1);
    assert(!memcmp(before,ws63_irq_test_em,sizeof(before)));++clock_us;ws63_irq_cost out=end();
    const ws63_irq_queue *q=&out.maximum_queue;
    assert(out.valid && q->state==1 && q->capacity==4 && q->before_index==3 && !q->after_index &&
        q->before0==w && q->after0==(w&UINT32_C(0x7fffffff)) && q->before1==0x12345678 && q->after1==q->before1 &&
        q->callback_before==g_gle_isr_process_tbl[7] && q->callback_after==q->callback_before);
    assert(stamp_reads==1 && out.maximum_entry_span.sequence==9);
    assert(out.maximum_entry_span.before_us==out.maximum_begin_us+5 &&
        out.maximum_entry_span.after_us==out.maximum_begin_us+12);
    for(unsigned bad=0;bad<4;++bad) {
        setup(7);gle_enter();
        stamp=(ws63_gle_irq_clock){.before_us=clock_us+5,.after_us=clock_us+12,.sequence=10};
        if(bad==0)stamp.before_us=clock_us;
        if(bad==1)stamp.after_us=clock_us+101;
        if(bad==2)stamp.after_us=clock_us+4;
        if(bad==3)stamp.saturated=1;
        gle_leave();++clock_us;out=end();
        assert(out.valid && !out.maximum_entry_span.sequence &&
            !out.maximum_entry_span.before_us && !out.maximum_entry_span.after_us);
    }
    setup(7);gle_enter();
    stamp=(ws63_gle_irq_clock){.before_us=clock_us+5,.after_us=clock_us+12,.sequence=11};
    enter(3,clock_us+6);leave(3,clock_us+7);
    n=stamp_reads;gle_leave();++clock_us;out=end();
    assert(out.valid && out.maximum_irq==47 && out.nested==1 && stamp_reads==n && !out.maximum_entry_span.sequence);
    setup(7);gle_enter();
    stamp=(ws63_gle_irq_clock){.before_us=clock_us+5,.after_us=clock_us+5,.sequence=12};
    gle_leave();enter(3,clock_us+5);leave(3,clock_us+200);
    ++clock_us;out=end();
    assert(out.valid && out.maximum_irq==3 && !out.maximum_entry_span.sequence);
    /* Guard failures are observation failures, never changes to the IRQ result. */
    for(unsigned bad=0;bad<5;++bad) {
        setup(7);
        if(bad==0)g_gle_isr_queue_head=(uint8_t *)(uintptr_t)0x123;
        if(bad==1)g_em_gle_int_queue_offset=1020;
        if(bad==2)g_em_size=65537;
        if(bad==3)g_gle_isr_queue_idx=4;
        if(bad==4)g_em_gle_int_queue_cnt=5;
        gle_enter();gle_leave();++clock_us;out=end();assert(out.valid && out.maximum_queue.state==2);
    }
    setup(7);gle_enter();g_gle_isr_queue_idx=4;gle_leave();++clock_us;out=end();
    assert(out.valid && out.maximum_queue.state==3);
    setup(25);gle_enter();gle_leave();++clock_us;out=end();
    assert(out.valid && out.maximum_queue.state==1 && !out.maximum_queue.callback_before && !out.maximum_queue.callback_after);
    setup(7);head()[0]&=UINT32_C(0x7fffffff);gle_enter();gle_leave();++clock_us;out=end();
    assert(out.valid && out.maximum_queue.state==1 && !out.maximum_queue.callback_before);
    setup(7);enter(3,clock_us+1);gle_enter();gle_leave();leave(3,clock_us+1);++clock_us;out=end();
    assert(out.valid && out.maximum_irq==3 && !out.maximum_queue.state); /* no nested-as-outer claim */
#ifdef WS63_AUDIO_PCM_IRQ_IOB_SPAN
    setup(5);gle_enter();
    const uint64_t origin=clock_us;unsigned saved_reads=reads;
    enter(3,origin+1);
    unsigned key=osal_irq_lock();assert(!ws63_irq_iob_begin(7,1,41));osal_irq_restore(key);
    leave(3,origin+2);
    clock_us=origin+4;
    key=osal_irq_lock();
    assert(!ws63_irq_iob_begin(8,1,41));
    assert(ws63_irq_iob_begin(7,1,0)); /* valid wrapped event number */
    assert(!ws63_irq_iob_begin(7,1,1)); /* retain first; disclose multiple */
    osal_irq_restore(key);
    clock_us=origin+17;ws63_irq_iob_delegate();
    clock_us=origin+56;ws63_irq_iob_end(-1);
    assert(reads==saved_reads+5); /* two nested hook reads and three span reads */
    gle_leave();++clock_us;out=end();
    assert(out.valid && out.maximum_iob_span.calls==2 && out.maximum_iob_span.handle==1 &&
        out.maximum_iob_span.event==0 && out.maximum_iob_span.result==-1 &&
        out.maximum_iob_span.begin_us==origin+4 && out.maximum_iob_span.delegate_us==origin+17 &&
        out.maximum_iob_span.end_us==origin+56);
    setup(5);gle_enter();++clock_us;
    key=osal_irq_lock();assert(ws63_irq_iob_begin(7,1,44));osal_irq_restore(key);
    gle_leave();++clock_us;out=end();
    assert(out.valid && out.maximum_iob_span.calls==1 && out.maximum_iob_span.begin_us &&
        !out.maximum_iob_span.delegate_us && !out.maximum_iob_span.end_us);
    setup(5);gle_enter();gle_leave();++clock_us;out=end();
    assert(out.valid && !out.maximum_iob_span.calls && !out.maximum_iob_span.begin_us);
#endif
    assert(!depth);puts("actual bounded IRQ queue peek C PASS; no native callback count,CPU/WCET or RF proof");return 0;
}
