/* Actual Host/source window + actual IRQ/task collector; scheduler/TCXO fixtures. */
#define main legacy_source_models
#include "test_native_work.c"
#undef main
void (*g_pfnUsrTskSwitchHook)(uint32_t,uint32_t);
void LOS_TaskSwitchHookReg(void (*hook)(uint32_t,uint32_t))
{ assert(depth);g_pfnUsrTskSwitchHook=hook; }
extern void OsIntConsumeTimeEnter(uint32_t,uint32_t);
extern void OsIntConsumeTimeExit(uint32_t,uint32_t);
static unsigned cost_index,foreign_selected;
static void other_hook(uint32_t a,uint32_t b){(void)a;(void)b;}
static void cost_tick(void *user)
{
    assert(user==&fsm2 && tid==7 && !depth && !irq);
    assert(ws63_native_work_source_scope(888,888,3000)==AUDIO_OK);
    uint64_t start=uapi_tcxo_get_us(),generated=uapi_tcxo_get_us();
    assert(ws63_native_work_source_inputs(888,888,cost_index,start,generated,1)==AUDIO_OK);
    assert(ws63_native_work_source_mark(888,888,cost_index,100+cost_index,start,generated,AUDIO_OK)==AUDIO_OK);
    assert(ws63_native_work_flush_begin()==AUDIO_OK);
    assert(ws63_native_work_flush_step(0)==AUDIO_OK);
    if(foreign_selected)g_pfnUsrTskSwitchHook=other_hook;
    assert(ws63_native_work_flush_step(1)==AUDIO_OK);
    ws63_post_tx_cost out;memset(&out,0x55,sizeof(out));ws63_post_tx_cost before=out;
    assert(ws63_native_work_post_tx_cost_read(0,&out)==AUDIO_E_BUSY && !memcmp(&before,&out,sizeof(out)));
    if(!foreign_selected) {
        trace_now+=50;irq=1;OsIntConsumeTimeEnter(47,0x14d400);irq=0;
        trace_now+=100;irq=1;OsIntConsumeTimeExit(47,0x14d400);irq=0;
        trace_now+=30;g_pfnUsrTskSwitchHook(7,6);
        trace_now+=80;g_pfnUsrTskSwitchHook(6,7);
    }
    assert(ws63_native_work_flush_step(2)==AUDIO_OK);
    assert(ws63_native_work_flush_end(AUDIO_OK)==AUDIO_OK);
}
static void cold_tick(void *user)
{
    assert(user==&fsm2 && !depth && !irq && tid==7);
    ws63_post_tx_cost row;
    assert(ws63_native_work_post_tx_cost_read(0,&row)==AUDIO_OK && row.finished);
}
int main(void)
{
    assert(legacy_source_models()==0);
    assert(ws63_native_work_stop()==AUDIO_OK);
    assert(ws63_native_work_configure(cost_tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    ws63_post_tx_cost out;
    assert(ws63_native_work_post_tx_cost_read(0,&out)==AUDIO_OK);
    assert(out.parent==888 && out.generation==888 && out.ticket==100 && out.post>0 && out.started && out.finished);
    assert(out.begin_result==AUDIO_OK && out.end_result==AUDIO_OK && out.cost.valid && out.cost.calls==1 &&
        out.cost.completed==1 && out.cost.maximum_irq==47 && out.cost.total_us>=100 && out.cost.away_us>=80);
    assert(!g_pfnUsrTskSwitchHook);
    irq=1;assert(ws63_native_work_post_tx_cost_read(0,&out)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_native_work_post_tx_cost_read(1,&out)==AUDIO_E_ARGUMENT);
    assert(ws63_native_work_stop()==AUDIO_OK);
    assert(ws63_native_work_configure(cold_tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    assert(ws63_native_work_stop()==AUDIO_OK);
    assert(ws63_native_work_configure(cost_tick,&fsm2)==AUDIO_OK);
    foreign_selected=1;++cost_index;
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    assert(ws63_native_work_post_tx_cost_read(1,&out)==AUDIO_OK);
    assert(out.begin_result==AUDIO_E_BUSY && !out.started && !out.finished && g_pfnUsrTskSwitchHook==other_hook);
    g_pfnUsrTskSwitchHook=NULL;
    assert(ws63_native_work_stop()==AUDIO_OK);
    puts("Actual source post-TX cost: exclusive existing hook, owner/sample/cold guards; TCXO/kernel/scheduler fixtures, no RF");
    return 0;
}
