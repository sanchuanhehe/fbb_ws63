#define _GNU_SOURCE
#include "ws63_kernel_context.h"
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
uint8_t *g_osTaskCBArray,*g_newTask,*g_osSwtmrCBArray;
uint32_t g_taskMaxNum;
_Alignas(4) uint8_t g_percpu[48];
static uint8_t *memory;
static unsigned irq=1;
void OsSwtmrTask(void) { assert(0); } /* observing must NEVER execute it */
static void other_task(void) { assert(0); }
int osal_in_interrupt(void) { return (int)irq; }
static void u32(uint8_t *p,uint32_t n){memcpy(p,&n,4);}
static void u16(uint8_t *p,uint16_t n){memcpy(p,&n,2);}
static void setup(void)
{
    memset(memory,0,16384);memset(g_percpu,0,sizeof(g_percpu));irq=1;
    g_osTaskCBArray=memory;g_taskMaxNum=28;g_newTask=memory+108;
    u16(g_newTask+4,0x14);u16(g_newTask+6,0);u32(g_newTask+20,1);
    u32(g_newTask+24,(uint32_t)(uintptr_t)OsSwtmrTask); /* model the RV32 address word */
    g_osSwtmrCBArray=memory+4096;uint8_t *buffer=memory+8192,*cb=g_osSwtmrCBArray+3*36;
    u16(g_percpu+16,7);u16(g_percpu+18,8);u32(g_percpu+20,15);u32(g_percpu+24,(uint32_t)(uintptr_t)buffer);
    u32(buffer+7*4,(uint32_t)(uintptr_t)cb);cb[15]=1;u16(cb+16,35);
    u32(cb+20,8);u32(cb+24,100);u32(cb+32,0x240000);
}
int main(void)
{
    memory=mmap((void *)(uintptr_t)0xa00000,16384,PROT_READ|PROT_WRITE,
        MAP_PRIVATE|MAP_ANONYMOUS|MAP_FIXED_NOREPLACE,-1,0);
    assert(memory!=(void *)-1 && (uintptr_t)memory==0xa00000);
    setup();ws63_kernel_context result;
    ws63_kernel_task task;
    assert(ws63_kernel_task_read(1,&task) && task.valid && !task.priority && task.entry==(uint32_t)(uintptr_t)OsSwtmrTask);
    assert(!ws63_kernel_task_read(28,&task) && !task.valid && !task.entry);
    u16(g_newTask+4,1);assert(!ws63_kernel_task_read(1,&task) && !task.valid);setup();
    g_newTask=memory;assert(ws63_kernel_task_read(1,&task)); /* scheduler ID need not be current */
    setup();
    ws63_kernel_context_read(1,0,&result);
    assert(result.flags==31 && result.tid==1 && result.priority==0 && result.entry==(uint32_t)(uintptr_t)OsSwtmrTask &&
        result.cb==(uint32_t)(uintptr_t)(g_osSwtmrCBArray+3*36) && result.handler==0x240000 &&
        result.head==7 && result.tail==8 && result.free_nodes==15 && result.timer_id==35 && result.in_process==1);
    ws63_kernel_context_read(1,0,NULL);
    irq=0;ws63_kernel_context_read(1,0,&result);assert(!result.flags);irq=1;
    ws63_kernel_context_read(28,0,&result);assert(!result.flags);
    ws63_kernel_context_read(1,1,&result);assert(!result.flags);
    g_newTask=memory;ws63_kernel_context_read(1,0,&result);assert(!result.flags);
    setup();g_osTaskCBArray=(uint8_t *)(uintptr_t)0xb00000;ws63_kernel_context_read(1,0,&result);assert(!result.flags);
    setup();g_taskMaxNum=129;ws63_kernel_context_read(1,0,&result);assert(!result.flags);
    setup();u32(g_newTask+24,(uint32_t)(uintptr_t)other_task);ws63_kernel_context_read(1,0,&result);assert(result.flags==1 && !result.handler);
    for(unsigned invalid=0;invalid<6;invalid++) {
        setup();
        if(invalid==0)u16(g_percpu+16,16);
        if(invalid==1)u16(g_percpu+18,16);
        if(invalid==2)u32(g_percpu+20,16); /* empty */
        if(invalid==3)u32(g_percpu+24,0xb00000);
        if(invalid==4)u32(memory+8192+7*4,(uint32_t)(uintptr_t)g_osSwtmrCBArray+1);
        if(invalid==5)g_osSwtmrCBArray[3*36+15]=0;
        ws63_kernel_context_read(1,0,&result);assert(!(result.flags&WS63_KERNEL_CB) && !result.handler);
    }
    setup();u32(g_percpu+20,0);u16(g_percpu+18,7); /* FULL ring, not empty */
    ws63_kernel_context_read(1,0,&result);assert(result.flags==31 && result.free_nodes==0 && result.head==result.tail);
    setup();u16(g_osSwtmrCBArray+3*36+16,34);ws63_kernel_context_read(1,0,&result);assert(!(result.flags&WS63_KERNEL_CB));
    setup();u32(g_osSwtmrCBArray+3*36+32,0x240001);ws63_kernel_context_read(1,0,&result);assert(result.flags==15);
    assert(munmap(memory,16384)==0);
    puts("pinned kernel metadata model only; no callback, IRQ timing or hardware proof");return 0;
}
