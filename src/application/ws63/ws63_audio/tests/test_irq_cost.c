#include "ws63_schedule_trace.h"
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#ifdef WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS
#include "../platform/ws63_schedule_trace.c"
#endif
#ifdef WS63_AUDIO_PCM_HOST_WALL
#include "ws63_host_wall.h"
static void wall_account(void)
{
    ws63_wall_report r={0};ws63_wall_cursor c={0};
    uint64_t base=UINT32_MAX-5u;
    uint32_t irq_start=UINT32_MAX-1u;
    for(uint32_t n=1;n<=HOST_WALL_POSTS;n++) {
        uint32_t id=n+100u;
        wall_enter(&r,&c,7,9,id,22,base,irq_start,n*4u);
        wall_boundary(&r,&c,1,base+1,irq_start);
        wall_boundary(&r,&c,1,base+7,irq_start+3u);
        wall_boundary(&r,&c,22,base+10,irq_start+3u);
        wall_boundary(&r,&c,0,base+19,irq_start+5u);
        wall_finish(&r,&c,7,9,id,(int)(n%2u),n%2u?64u:84u,n*4u+n%3u);
        assert(!r.errors && r.sealed==(n==HOST_WALL_POSTS));
        base+=24u;irq_start+=6u;
    }
    assert(r.first_hi==0 && r.last_hi==1 && r.first_post==101 && r.last_post==292);
    assert(r.wall_us==192*19 && r.irq_us==192*5 && r.stage[0].intervals==192);
    assert(r.signals==192 && r.with_timer==128 && r.multiple==64 && r.peak_signals==2 &&
           r.marked_wall==96*19 && r.marked_irq==96*5);
    assert(r.stage[1].intervals==384 && r.stage[1].wall_us==192*9 &&
           r.stage[1].peak_us==6 && r.stage[22].irq_us==192*2);
    assert(r.marked==96 && r.dirty==192 && r.host_only==96 && r.host_pending==192 &&
           r.source_pending==96 && r.rx_pending==96);
    ws63_wall_report frozen=r;
    wall_enter(&r,&c,7,10,293,22,base,0,0);
    assert(!memcmp(&r,&frozen,sizeof(r)) && !c.active);
    for(unsigned i=0;i<10;i++) {
        r=(ws63_wall_report){0};
        wall_enter(&r,&c,7,9,1,22,100,100,1);
        if(i==0)wall_boundary(&r,&c,23,120,105);
        if(i==1)wall_boundary(&r,&c,1,99,100);
        if(i==2)wall_boundary(&r,&c,0,101,102);
        if(i==3)wall_enter(&r,&c,7,9,2,22,110,100,1);
        if(i==4)wall_boundary(&r,&c,1,(uint64_t)UINT32_MAX+101,100);
        if(i==5)wall_finish(&r,&c,7,10,1,0,0,1);
        if(i==6 || i==7) {
            wall_finish(&r,&c,7,9,1,0,0,1);
            wall_enter(&r,&c,7,i==6?10u:9u,i==6?2u:3u,22,110,100,1);
        }
        if(i==8)wall_finish(&r,&c,7,9,1,0,0,0);
        if(i==9)wall_finish(&r,&c,7,9,1,0,0,UINT32_MAX);
        assert(r.sealed && r.errors && !c.active);
    }
}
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
#ifdef WS63_AUDIO_PCM_HOST_WALL
    wall_account();
    uint32_t total=0;
    ws63_irq_parts parts={1,2,3,4};
    assert(!ws63_irq_runtime_read_locked(&total,&parts));
    assert(!parts.completed && !parts.gle_us && !parts.timer1_us && !parts.other_us);
#endif
    enter(47,8000);leave(47,8020);
    assert(reads==initial_reads && !irq_runtime_progress.enabled);
    ws63_irq_runtime_enable();
    enter(47,8030);enter(27,8032);leave(27,8050);
#ifdef WS63_AUDIO_PCM_HOST_WALL
    assert(!ws63_irq_runtime_read_locked(&total,&parts) && !parts.completed);
#endif
    leave(47,8060);
    enter(27,8070);leave(27,8080);
    enter(7,8090);leave(7,8100);
    assert(reads==initial_reads+6 && irq_runtime_progress.sequence==2 &&
           irq_runtime_progress.completed==1 && irq_runtime_progress.total_us==30 && rtc_reads==1);
    assert(irq_runtime.completed==3 && !irq_runtime.errors && irq_runtime.total_us==50 &&
           irq_runtime.gle_us==30 && irq_runtime.timer1_us==10 && irq_runtime.other_us==10);
#ifdef WS63_AUDIO_PCM_HOST_WALL
    assert(ws63_irq_runtime_read_locked(&total,NULL) && total==50);
    assert(ws63_irq_runtime_read_locked(&total,&parts) && total==50);
    assert(parts.completed==3 && parts.gle_us==30 && parts.timer1_us==10 && parts.other_us==10);
#endif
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
#ifdef WS63_AUDIO_PCM_HOST_WALL
    assert(!ws63_irq_runtime_read_locked(&total,&parts) && total==50);
    assert(!parts.completed && !parts.gle_us && !parts.timer1_us && !parts.other_us);
#endif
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
