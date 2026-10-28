#!/usr/bin/env python3
"""Host ownership/queue checks compiling the actual IMB adapter against fake ABI."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]
OSAL = r'''
#include <stdint.h>
typedef struct { int count; } osal_semaphore;
typedef struct { int placeholder; } osal_task;
unsigned int osal_irq_lock(void);
void osal_irq_restore(unsigned int key);
int osal_in_interrupt(void);
int osal_sem_down(osal_semaphore *sem);
int osal_sem_up(osal_semaphore *sem);
int osal_sem_init(osal_semaphore *sem, int count);
void osal_sem_destroy(osal_semaphore *sem);
osal_task *osal_kthread_create(int (*worker)(void *), void *context, const char *name, unsigned int stack);
void osal_msleep(unsigned int ms);
'''
TEST = r'''
#define _GNU_SOURCE
#include <assert.h>
#include <setjmp.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include "ws63_imb_rx.h"
#include "soc_osal.h"
static int (*worker_fn)(void *);
static jmp_buf worker_end;
static uint8_t environment[300];
static int env_present=1, em_frees, msg_frees, callbacks, fallback, expected_length=16;
static uint8_t *expected_msg;
static uint8_t expected[1532];
static osal_task task;
uint32_t g_em_size=32768;
uint16_t g_em_gle_rx_desc_offset=0x2f3c,g_em_comm_rx_buff_size=1532;
uint8_t g_em_gle_rx_desc_count=6,g_em_comm_rx_buff_count=6;
static uint16_t native_length;
unsigned int osal_irq_lock(void) { return 0; }
void osal_irq_restore(unsigned int key) { (void)key; }
int osal_in_interrupt(void) { return 0; }
int osal_sem_down(osal_semaphore *sem) { if (!sem->count) longjmp(worker_end,1); sem->count--; return 0; }
int osal_sem_up(osal_semaphore *sem) { sem->count++; return 0; }
int osal_sem_init(osal_semaphore *sem,int count) { sem->count=count; return 0; }
void osal_sem_destroy(osal_semaphore *sem) { (void)sem; }
osal_task *osal_kthread_create(int (*fn)(void *),void *ctx,const char *name,unsigned int stack)
{ (void)ctx;(void)name;(void)stack;worker_fn=fn;return &task; }
void osal_msleep(unsigned int ms) { (void)ms; }
void *evt_task_comm_env_get(uint16_t head) { return head==0 && env_present ? environment : NULL; }
uint16_t em_get_rx_buff_offset(uint8_t index) { assert(index<6);return 0x4000; }
uint16_t evt_task_gle_get_rx_length(uint16_t head,uint8_t index) { assert(head==0 && index<6);return native_length; }
void em_free_gle_rx_desc(uint8_t index)
{
    uint16_t *status=(uint16_t *)(uintptr_t)(0x49012f3c+72u*index+2);
    assert(*(uint8_t *)(uintptr_t)(0x49012f3c+72u*index+34)<g_em_comm_rx_buff_count);
    assert(*status&0x8000);*status&=0x7fff;em_frees++;
    memset((void *)0x49014000,0xef,1532); /* prove copy precedes ownership release */
}
void fsm_msg_buf_free(void *payload)
{ assert(payload==expected_msg+20);msg_frees++;memset(expected_msg,0xdd,32); }
int __real_hci_gle_rx_icb_data(void *msg,uint16_t len) { (void)msg;(void)len;fallback++;return 17; }
extern int __wrap_hci_gle_rx_icb_data(void *,uint16_t);
static void callback(const ws63_imb_rx_message *msg,void *ctx)
{
    (void)ctx;assert(msg->length==expected_length);assert(!memcmp(msg->payload,expected,msg->length));
    assert(em_frees==msg_frees && msg_frees>callbacks);callbacks++;
}
static void feed(uint16_t length,uint8_t index,uint8_t buffer)
{
    uint8_t msg[32]={0};expected_msg=msg;
    *(uint16_t *)(msg+22)=length;msg[24]=index;native_length=length+2;
    if (index<6) {
        uint8_t *desc=(uint8_t *)(uintptr_t)(0x49012f3c+72u*index);
        *(uint16_t *)(desc+2)=0x8080;desc[34]=buffer;
    }
    memcpy((void *)0x49014002,expected,1530);
    assert(__wrap_hci_gle_rx_icb_data(msg,length+4)==0);
}
static void drain(void) { if (!setjmp(worker_end)) worker_fn(NULL); }
static ws63_imb_rx_stats stats(void) { ws63_imb_rx_stats s;ws63_imb_rx_get_stats(&s);return s; }
int main(void)
{
    void *mem=mmap((void *)0x49010000,32768,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS|MAP_FIXED,-1,0);
    assert(mem==(void *)0x49010000);environment[6]=0x91;
    for(unsigned i=0;i<1532;i++) expected[i]=(uint8_t)(i*37+11);
    assert(ws63_imb_rx_init(callback,NULL)==0);assert(ws63_imb_rx_attach(0)==0);
    feed(16,0,0);assert(stats().used==1 && callbacks==0 && em_frees==1 && msg_frees==1);
    assert(ws63_imb_rx_detach(0,0)==-1);env_present=0;assert(ws63_imb_rx_detach(0,0)==-2);
    drain();assert(callbacks==1 && stats().used==0);assert(ws63_imb_rx_detach(0,0)==0);
    uint8_t other[32]={0};assert(__wrap_hci_gle_rx_icb_data(other,4)==17 && fallback==1);
    env_present=1;assert(ws63_imb_rx_attach(0)==0);
    for(unsigned i=0;i<5;i++) feed(16,i,0);
    assert(stats().used==4 && stats().overflow==1 && stats().released==5 && stats().freed_messages==5);
    drain();assert(callbacks==5 && stats().guard_errors==0);
    expected_length=1530;feed(1530,0,0);drain();assert(callbacks==6);
    feed(1531,0,0);feed(16,1,6);feed(16,6,0);
    assert(stats().malformed==3 && stats().used==0 && callbacks==6);
    assert(stats().messages==9 && stats().released==7 && stats().freed_messages==9);
    assert(stats().queued==stats().delivered && stats().callback_in_irq==0 && stats().guard_errors==0);
    env_present=0;assert(ws63_imb_rx_detach(0,0)==0);
    puts("PASS: copied ownership, delayed callback, exact releases, full queue, max boundary, malformed length/index/buffer, detach ordering, fallback");
    return 0;
}
'''


def main():
    p = argparse.ArgumentParser(); p.add_argument('--name', required=True); args = p.parse_args()
    if Path(args.name).name != args.name: p.error('one directory component required')
    out = ROOT / 'artifacts/ws63-iso' / args.name; out.mkdir(exist_ok=False)
    source = ROOT / 'src/application/ws63/ws63_liteos_application'
    for name in ('ws63_imb_rx.c', 'ws63_imb_rx.h'): shutil.copy2(source / name, out / name)
    (out / 'driver.py').write_bytes(Path(__file__).read_bytes())
    (out / 'soc_osal.h').write_text(OSAL); (out / 'test.c').write_text(TEST)
    command = ['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-I', str(out), str(out/'test.c'), str(out/'ws63_imb_rx.c'), '-o', str(out/'test')]
    compiled = subprocess.run(command, capture_output=True, text=True)
    (out/'build.log').write_text(compiled.stdout + compiled.stderr)
    if compiled.returncode: print(compiled.stderr); return compiled.returncode
    tested = subprocess.run([str(out/'test')], capture_output=True, text=True, timeout=10)
    result = dict(exit=tested.returncode, stdout=tested.stdout, stderr=tested.stderr, compile=command,
                  actual_adapter_sha256=hashlib.sha256((source/'ws63_imb_rx.c').read_bytes()).hexdigest(),
                  scope='Actual adapter C with fake OS/native ABI and simulated EM; does not replace hardware scheduler/ABI verification.')
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n'); print(json.dumps(result,indent=2))
    return tested.returncode


if __name__=='__main__': raise SystemExit(main())
