#include "ws63_schedule_trace.h"
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#ifdef WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS
#include "../platform/ws63_schedule_trace.c"
#endif
static unsigned depth,irq,reads;
static long tid=15;
static uint64_t clock_us=100;
#ifdef WS63_AUDIO_PCM_TX_REJECT_COST
static uint32_t invalid_task=UINT32_MAX;
int ws63_kernel_task_read(uint32_t id,ws63_kernel_task *out)
{
    assert(depth);*out=(ws63_kernel_task){0};if(id==invalid_task)return 0;
    *out=(ws63_kernel_task){.entry=0x200000u+id*4u,.state=16,.priority=(uint16_t)(id%32u),.valid=1};return 1;
}
#endif
void (*g_pfnUsrTskSwitchHook)(uint32_t,uint32_t);
void LOS_TaskSwitchHookReg(void (*hook)(uint32_t,uint32_t))
{assert(depth);g_pfnUsrTskSwitchHook=hook;}
static void foreign(uint32_t a,uint32_t b){(void)a;(void)b;}
unsigned osal_irq_lock(void){return depth++;}
void osal_irq_restore(unsigned key){assert(depth==key+1u);depth=key;}
int osal_in_interrupt(void){return (int)irq;}
long osal_get_current_tid(void){return tid;}
uint64_t uapi_tcxo_get_us(void){assert(depth);++reads;return clock_us;}
extern void OsIntConsumeTimeEnter(uint32_t,uint32_t);
extern void OsIntConsumeTimeExit(uint32_t,uint32_t);
static void enter(uint32_t id,uint64_t t)
{clock_us=t;irq=1;OsIntConsumeTimeEnter(id,id+1000u);irq=0;}
static void leave(uint32_t id,uint64_t t)
{clock_us=t;irq=1;OsIntConsumeTimeExit(id,id+1000u);irq=0;}
static ws63_irq_cost end(void)
{
    ws63_irq_cost out;uint64_t finished=0;
    assert(ws63_irq_cost_end(7,19,3,&out,&finished)==AUDIO_OK && finished==clock_us && !depth);
    return out;
}
#ifdef WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS
static uint32_t rtc_reads;
uint32_t ws63_audio_nmi_rtc_now(void)
{ assert(depth);return ++rtc_reads; }
static void runtime_totals(void)
{
    unsigned initial_reads=reads;
    irq=1;ws63_irq_runtime_enable();irq=0;
    enter(47,8000);leave(47,8020);
    assert(reads==initial_reads && !irq_runtime_progress.enabled);
    ws63_irq_runtime_enable();
    enter(47,8030);enter(27,8032);leave(27,8050);leave(47,8060);
    enter(27,8070);leave(27,8080);
    enter(7,8090);leave(7,8100);
    assert(reads==initial_reads+6 && irq_runtime_progress.sequence==2 &&
           irq_runtime_progress.completed==1 && irq_runtime_progress.total_us==30 && rtc_reads==1);
    assert(irq_runtime.completed==3 && !irq_runtime.errors && irq_runtime.total_us==50 &&
           irq_runtime.gle_us==30 && irq_runtime.timer1_us==10 && irq_runtime.other_us==10);
    ws63_irq_runtime_enable();
    clock_us=8200;assert(ws63_irq_cost_begin(7,19,3)==AUDIO_OK);
    initial_reads=reads;
    enter(47,8300);enter(27,8310);leave(27,8320);leave(47,8330);
    assert(reads==initial_reads+4); /* totals reuse the per-ticket timestamps */
    clock_us=8350;ws63_irq_cost measured=end();
    assert(measured.valid && measured.total_us==30 && irq_runtime.total_us==80 &&
           irq_runtime.completed==4 && !irq_runtime.errors);
    leave(47,8400);
    enter(47,8410);leave(7,8420);
    enter(47,8430);leave(47,8420);
    assert(irq_runtime.total_us==80 && irq_runtime.completed==4 &&
           irq_runtime.errors==3 && irq_runtime_progress.sequence==2 && !irq_runtime.depth);
    irq_runtime.total_us=UINT32_MAX-5u;
    irq_runtime.other_us=irq_runtime.total_us-irq_runtime.gle_us-irq_runtime.timer1_us;
    enter(7,108050);leave(7,108060);
    assert(irq_runtime_progress.total_us==4 && irq_runtime_progress.completed==5 &&
           irq_runtime_progress.errors==3 && irq_runtime_progress.sequence==4 &&
           irq_runtime_progress.rtc==2 && rtc_reads==2);
}
#endif
int main(void)
{
    enter(1,100);leave(1,101);assert(!reads); /* inactive hooks do not read clocks */
    assert(ws63_irq_cost_begin(0,19,3)==AUDIO_E_ARGUMENT);
    clock_us=100;assert(ws63_irq_cost_begin(7,19,3)==AUDIO_OK);
    assert(ws63_irq_cost_begin(7,20,4)==AUDIO_E_BUSY);
    enter(3,200);enter(4,220);leave(4,260);leave(3,320);
    clock_us=340;g_pfnUsrTskSwitchHook(15,20);clock_us=360;g_pfnUsrTskSwitchHook(20,21);
    clock_us=390;g_pfnUsrTskSwitchHook(21,15);
    enter(5,400);leave(5,430);clock_us=500;
    ws63_irq_cost out=end();
#ifdef WS63_AUDIO_PCM_TX_REJECT_COST
    assert(out.task_valid==1 && out.task_entry==0x200054u && out.task_priority==21 && out.task_state==16);
#endif
    assert(out.valid && out.total_us==150 && out.calls==3 && out.completed==3 && out.nested==1 &&
        out.switches==3 && out.away_us==50 && out.maximum_task==21 && out.task_begin_us==360 && out.task_end_us==390 &&
        !g_pfnUsrTskSwitchHook && out.maximum_depth==2 && out.maximum_irq==3 && out.maximum_handler==1003 &&
        out.maximum_begin_us==200 && out.maximum_end_us==320 && out.begin_us==100 && out.end_us==500);
    unsigned inactive=reads;enter(6,600);leave(6,700);assert(reads==inactive);
    assert(ws63_irq_cost_end(7,19,3,NULL,NULL)==AUDIO_E_STATE);
    clock_us=1000;assert(ws63_irq_cost_begin(7,19,3)==AUDIO_OK);
    ws63_irq_cost canary;memset(&canary,0xa5,sizeof(canary));out=canary;
    uint64_t finished=123;
    assert(ws63_irq_cost_end(7,20,3,&out,&finished)==AUDIO_E_STALE &&
        !memcmp(&out,&canary,sizeof(out)) && finished==123);
    tid=16;assert(ws63_irq_cost_end(7,19,3,NULL,NULL)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(ws63_irq_cost_end(7,19,3,NULL,NULL)==AUDIO_E_CONTEXT &&
        ws63_irq_cost_begin(7,19,3)==AUDIO_E_CONTEXT);irq=0;
    enter(8,1100);leave(9,1200);clock_us=1300;out=end();assert(!out.valid && out.errors);
    clock_us=2000;assert(ws63_irq_cost_begin(7,19,3)==AUDIO_OK);
    for(unsigned i=0;i<6;i++)enter(i,2100u+i*10u);
    for(unsigned i=6;i>0;i--)leave(i-1u,2200u+(6u-i)*10u);
    clock_us=2400;out=end();assert(!out.valid && out.overflow && out.maximum_depth==6 && out.calls==out.completed);
    clock_us=3000;assert(ws63_irq_cost_begin(7,19,3)==AUDIO_OK);
    enter(1,3200);leave(1,3100);clock_us=3400;out=end();assert(!out.valid && out.errors);
    clock_us=4000;assert(ws63_irq_cost_begin(7,19,3)==AUDIO_OK);enter(1,4100);
    clock_us=4200;out=end();assert(!out.valid && out.errors);leave(1,4300);
    clock_us=5000;assert(ws63_irq_cost_begin(7,19,3)==AUDIO_OK);clock_us=5100;
    assert(ws63_irq_cost_end(7,19,3,NULL,NULL)==AUDIO_OK); /* rejection discards diagnostic only */
    g_pfnUsrTskSwitchHook=foreign;assert(ws63_irq_cost_begin(7,19,3)==AUDIO_E_BUSY && g_pfnUsrTskSwitchHook==foreign);
    g_pfnUsrTskSwitchHook=NULL;clock_us=6000;assert(ws63_irq_cost_begin(7,19,3)==AUDIO_OK);
    g_pfnUsrTskSwitchHook=foreign;clock_us=6100;out=end();assert(!out.valid && out.errors && g_pfnUsrTskSwitchHook==foreign);
    g_pfnUsrTskSwitchHook=NULL;
#ifdef WS63_AUDIO_PCM_TX_REJECT_COST
    clock_us=7000;invalid_task=22;assert(ws63_irq_cost_begin(7,19,3)==AUDIO_OK);
    clock_us=7010;g_pfnUsrTskSwitchHook(15,22);clock_us=7020;g_pfnUsrTskSwitchHook(22,15);
    clock_us=7030;out=end();assert(out.valid && out.maximum_task==22 && !out.task_valid && !out.task_entry && !out.task_priority && !out.task_state);
#endif
#ifdef WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS
    runtime_totals();
#endif
    assert(!depth);puts("bounded IRQ hook/identity/nesting/overflow model; no CPU or hardware-duration proof");return 0;
}
