#!/usr/bin/env python3
"""Compile actual IOB adapter with fake OS/native callback and bounded EM memory."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from test_imb_rx import OSAL
ROOT=Path(__file__).resolve().parents[2]
TEST=r'''
#define _GNU_SOURCE
#include <assert.h>
#include <setjmp.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include "ws63_iob_rx.h"
#include "soc_osal.h"
typedef int (*event_fn)(uint32_t,void*,const uint16_t*);
static int (*worker_fn)(void*);
static jmp_buf done;
static osal_task task;
static uint8_t env[256],expected[1532];
static int env_present=1,in_irq,native_calls,callbacks,expected_length=16;
static uint8_t head;
static uint16_t native_length,buffer_offset=0x4000;
uint32_t g_em_size=32768;
uint16_t g_em_comm_sed_offset=0x12f0,g_em_gle_rx_desc_offset=0x2f3c,g_em_comm_rx_buff_size=1532;
uint8_t g_em_gle_rx_desc_count=6,g_em_comm_rx_buff_count=6,g_max_nb_active_link=16;
unsigned int osal_irq_lock(void){return 0;}
void osal_irq_restore(unsigned int key){(void)key;}
int osal_in_interrupt(void){return in_irq;}
int osal_sem_down(osal_semaphore *s){if(!s->count)longjmp(done,1);s->count--;return 0;}
int osal_sem_up(osal_semaphore *s){s->count++;return 0;}
int osal_sem_init(osal_semaphore *s,int count){s->count=count;return 0;}
void osal_sem_destroy(osal_semaphore *s){(void)s;}
osal_task *osal_kthread_create(int(*fn)(void*),void *ctx,const char*name,unsigned int stack)
{(void)ctx;(void)name;(void)stack;worker_fn=fn;return &task;}
void osal_msleep(unsigned int ms){(void)ms;}
void *evt_task_comm_env_get(uint16_t h){return h==0&&env_present?env:NULL;}
uint8_t em_get_sed_type(uint16_t h){return h==0&&env_present?9:0;}
uint8_t em_get_gle_rx_desc(void){return head;}
uint8_t em_get_gle_next_rx_desc(uint8_t i){return (i+1)%6;}
uint16_t em_get_rx_buff_offset(uint8_t i){assert(i<6);return buffer_offset;}
uint16_t evt_task_gle_get_rx_length(uint16_t h,uint8_t i){assert(h==0&&i<6);return native_length;}
int evt_sched_update_acl_param_with_instant(const uint32_t*p){(void)p;return 0;}
static int native(uint32_t event,void *e,const uint16_t *info)
{
    (void)info;assert(event==10&&e==env&&in_irq);native_calls++;
    /* This is a fake original callback, not ROM validation for corrupt PDs. */
    if(head<6)*(uint16_t*)(uintptr_t)(0x49012f3c+72u*head+2)&=0x7fff;
    memset((void*)0x49014000,0xef,1532);return 17;
}
static void callback(const ws63_iob_rx_message *m,void *ctx)
{
    (void)ctx;assert(!in_irq&&m->length==expected_length&&m->event_counter==123);
    assert(!memcmp(m->payload,expected,m->length));assert(native_calls>callbacks);callbacks++;
}
static void feed(uint16_t length,uint8_t index,uint8_t buffer,uint16_t status,uint8_t count)
{
    uint16_t info[6]={0};info[4]=123;head=index;native_length=length;
    *(uint16_t*)(uintptr_t)(0x490112f0+4)=(uint16_t)count<<12;
    if(index<6){uint8_t *pd=(uint8_t*)(uintptr_t)(0x49012f3c+72u*index);memset(pd,0,72);
        *(uint16_t*)(pd+2)=status;pd[34]=buffer;*(uint16_t*)(pd+16)=100;}
    memcpy((void*)0x49014000,expected,1532);
    in_irq=1;int before=native_calls;assert((*(event_fn*)(env+8))(10,env,info)==17);
    assert(native_calls==before+1);in_irq=0;
}
static void drain(void){if(!setjmp(done))worker_fn(NULL);}
static ws63_iob_rx_stats stats(void){ws63_iob_rx_stats s;ws63_iob_rx_get_stats(&s);return s;}
int main(void)
{
    assert(mmap((void*)0x49010000,32768,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS|MAP_FIXED,-1,0)==(void*)0x49010000);
    for(unsigned i=0;i<1532;i++)expected[i]=(uint8_t)(i*37+11);
    env[6]=0x83;*(event_fn*)(env+8)=native;
    assert(ws63_iob_rx_init(callback,NULL)==0&&ws63_iob_rx_attach(0)==0);
    feed(16,0,0,0x8080,1);assert(stats().used==1&&callbacks==0&&native_calls==1);
    assert(ws63_iob_rx_detach(0,0)==-1);env_present=0;
    assert(ws63_iob_rx_detach(0,0)==-2&&stats().attached==1);
    drain();assert(callbacks==1&&stats().used==0&&ws63_iob_rx_detach(0,0)==0);
    env_present=1;*(event_fn*)(env+8)=native;assert(ws63_iob_rx_attach(0)==0);
    for(unsigned i=0;i<17;i++)feed(16,0,0,0x8080,1);
    assert(stats().used==16&&stats().overflow==1&&callbacks==1&&native_calls==18);
    drain();assert(callbacks==17&&stats().used==0);
    expected_length=1532;feed(1532,0,0,0x8080,1);drain();assert(callbacks==18);
    feed(1533,0,0,0x8080,1);feed(16,0,6,0x8080,1);feed(16,6,0,0x8080,1);
    feed(16,0,0,0x0080,1);feed(16,0,0,0x8080,7);
    buffer_offset=32700;feed(100,0,0,0x8080,1);buffer_offset=0x4000;
    feed(0,0,0,0x8080,1);feed(16,0,0,0x8081,1);
    assert(stats().malformed==6&&stats().empty==1&&stats().errors==1&&stats().used==0);
    assert(stats().queued==stats().delivered&&stats().delivered==18);
    assert(stats().callback_in_irq==0&&stats().guard_errors==0&&native_calls==27);
    env_present=0;assert(ws63_iob_rx_detach(0,0)==0&&stats().attached==0);
    puts("PASS: actual IOB copy-before-native-release, native called once, task callback,16-slot overflow,1532max, bad length/index/buffer/ownership/count/EM bounds, stop timeout retains ownership, drain/reclaim");
    return 0;
}
'''
def main():
    p=argparse.ArgumentParser();p.add_argument('--name',required=True);args=p.parse_args()
    if Path(args.name).name!=args.name:p.error('one directory component required')
    out=ROOT/'artifacts/ws63-iso'/args.name;out.mkdir(exist_ok=False)
    source=ROOT/'src/application/ws63/ws63_liteos_application'
    for name in ['ws63_iob_rx.c','ws63_iob_rx.h']:shutil.copy2(source/name,out/name)
    (out/'driver.py').write_bytes(Path(__file__).read_bytes());(out/'soc_osal.h').write_text(OSAL);(out/'test.c').write_text(TEST)
    command=['cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-I',str(out),str(out/'test.c'),str(out/'ws63_iob_rx.c'),'-o',str(out/'test')]
    result=subprocess.run(command,capture_output=True,text=True);(out/'build.log').write_text(result.stdout+result.stderr)
    if result.returncode:print(result.stderr);return result.returncode
    run=subprocess.run([str(out/'test')],capture_output=True,text=True,timeout=10)
    data={'exit':run.returncode,'stdout':run.stdout,'stderr':run.stderr,'compile':command,'adapter_sha256':hashlib.sha256((source/'ws63_iob_rx.c').read_bytes()).hexdigest(),'scope':'Actual adapter with fake OS/native callback/EM. Does not validate ROM freeing corrupt descriptors, native radio timing or concurrent silicon.'}
    (out/'result.json').write_text(json.dumps(data,indent=2)+'\n');print(json.dumps(data));return run.returncode
if __name__=='__main__':raise SystemExit(main())
