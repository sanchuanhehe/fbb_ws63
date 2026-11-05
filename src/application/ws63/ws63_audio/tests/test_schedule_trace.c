#include "ws63_schedule_trace.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef void (*switch_hook)(uint32_t,uint32_t);
switch_hook g_pfnUsrTskSwitchHook;
static unsigned depth,irq,registers,reenter;
static uint64_t now=1000000;
unsigned osal_irq_lock(void){return depth++;}
void osal_irq_restore(unsigned key){assert(depth==key+1);depth=key;}
int osal_in_interrupt(void){return (int)irq;}
void LOS_TaskSwitchHookReg(switch_hook hook){assert(depth);++registers;g_pfnUsrTskSwitchHook=hook;}
int ws63_kernel_task_read(uint32_t id,ws63_kernel_task *out)
{
    assert(depth);*out=(ws63_kernel_task){0};if(id>=4)return 0;
    *out=(ws63_kernel_task){.entry=0x240000u+id*100u,.state=16,.priority=(uint16_t)(id*4u),.valid=1};return 1;
}
uint64_t uapi_tcxo_get_us(void)
{
    assert(depth);now+=10;
    if(reenter){reenter=0;g_pfnUsrTskSwitchHook(0,1);}return now;
}
static void foreign(uint32_t old,uint32_t next){(void)old;(void)next;assert(0);}
int main(void)
{
    g_pfnUsrTskSwitchHook=foreign;
    assert(ws63_schedule_trace_begin()==AUDIO_E_BUSY && g_pfnUsrTskSwitchHook==foreign && !registers);
    g_pfnUsrTskSwitchHook=NULL;assert(ws63_schedule_trace_begin()==AUDIO_OK && registers==1);
    switch_hook owned=g_pfnUsrTskSwitchHook;assert(owned && owned!=foreign);
    assert(ws63_schedule_trace_begin()==AUDIO_OK && registers==1);
    for(unsigned i=0;i<40;i++)owned(i%2u,1u-i%2u);
    uint32_t handle=999;
    assert(ws63_schedule_trace_freeze(7,19,1,0,now-1000,now-100,&handle)==AUDIO_OK && handle==1);
    const ws63_schedule_frozen *first=ws63_schedule_trace_frozen(handle);assert(first && first->count==16 && first->seen==40);
    assert(first->events[0].sequence==25 && first->events[15].sequence==40 && first->parent==7 && first->generation==19);
    static ws63_schedule_frozen saved; saved=*first;
    for(unsigned i=0;i<5;i++)owned(i%2u,1u-i%2u);
    for(unsigned i=2;i<=4;i++) {
        assert(ws63_schedule_trace_freeze(7,19,1,i-1,now-1000,now-100,&handle)==AUDIO_OK && handle==i);
        assert(ws63_schedule_trace_frozen(handle)->ordinal==i-1);
    }
    assert(!memcmp(first,&saved,sizeof(saved)));
    handle=999;assert(ws63_schedule_trace_freeze(8,20,2,0,now-1000,now-100,&handle)==AUDIO_E_RESOURCE && handle==999);
    assert(ws63_schedule_trace_freeze(0,20,2,0,now-1000,now-100,&handle)==AUDIO_E_ARGUMENT);
    assert(ws63_schedule_trace_freeze(7,20,2,0,now+1,now,&handle)==AUDIO_E_ARGUMENT);
    irq=1;assert(ws63_schedule_trace_begin()==AUDIO_E_CONTEXT && ws63_schedule_trace_end()==AUDIO_E_CONTEXT);
    assert(ws63_schedule_trace_freeze(7,19,1,0,now-1000,now-100,&handle)==AUDIO_E_CONTEXT);
    assert(!ws63_schedule_trace_frozen(1));irq=0;
    ws63_schedule_stats stats;assert(ws63_schedule_trace_stats(&stats)==AUDIO_OK);
    assert(stats.active && stats.installed && stats.seen==45 && stats.calls==45 && stats.snapshots==4 && stats.omitted==1 &&
        !stats.clock_errors && !stats.invalid && stats.maximum_hook_us==10);
    assert(ws63_schedule_trace_end()==AUDIO_OK && !g_pfnUsrTskSwitchHook && registers==2);
    owned(0,1);assert(ws63_schedule_trace_stats(&stats)==AUDIO_OK && stats.seen==45 && !stats.active);
    assert(ws63_schedule_trace_begin()==AUDIO_OK);g_pfnUsrTskSwitchHook=foreign;
    assert(ws63_schedule_trace_end()==AUDIO_E_STALE && g_pfnUsrTskSwitchHook==foreign);
    assert(ws63_schedule_trace_stats(&stats)==AUDIO_OK && stats.lost==1);
    g_pfnUsrTskSwitchHook=NULL;assert(ws63_schedule_trace_begin()==AUDIO_OK);
    reenter=1;g_pfnUsrTskSwitchHook(0,1);
    assert(ws63_schedule_trace_stats(&stats)==AUDIO_OK && stats.reentered==1 && stats.calls==stats.seen+1);
    now=1;g_pfnUsrTskSwitchHook(1,0);
    assert(ws63_schedule_trace_stats(&stats)==AUDIO_OK && stats.clock_errors==1);
    assert(ws63_schedule_trace_end()==AUDIO_OK && !g_pfnUsrTskSwitchHook);
    assert(!memcmp(first,&saved,sizeof(saved)));
    assert(!depth);puts("empty-slot ownership/rolling ring/frozen generations model; no scheduler duration/RF proof");return 0;
}
