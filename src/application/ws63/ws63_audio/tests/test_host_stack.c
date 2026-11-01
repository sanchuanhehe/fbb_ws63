#include <assert.h>
#include <stdio.h>
#include <string.h>
int osal_printk(const char *,...);
#include "../platform/ws63_host_stack.c"
static unsigned fallback,created,irq,reports;
static uint32_t result;
static TSK_INFO_S snapshot={.acName="schedule_loop",.uwStackSize=8192,.uwPeakUsed=5000,.uwCurrUsed=640};
void schedule_loop(void *u) { (void)u; }
static void other(void *u) { (void)u; }
uint32_t __real_create_thread(host_entry e) { assert(e==other);++fallback;return 27; }
uint32_t sys_bt_thread_new(const char *n,host_entry e,void *u,uint32_t stack,uint32_t priority)
{ assert(!strcmp(n,"schedule_loop") && e==schedule_loop && !u && stack==8192 && priority==11);++created;return 15; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return 15; }
uint32_t LOS_TaskInfoGet(uint32_t tid,TSK_INFO_S *i) { assert(tid==15);*i=snapshot;return result; }
int osal_printk(const char *f,...) { (void)f;++reports;return 0; }
int main(void)
{
    assert(__wrap_create_thread(other)==27 && fallback==1 && !created);
    assert(__wrap_create_thread(schedule_loop)==15 && fallback==1 && created==1);
    assert(ws63_host_stack_report()==AUDIO_OK && reports==1);
    snapshot.uwPeakUsed=7168;assert(ws63_host_stack_report()==AUDIO_OK);
    snapshot.uwPeakUsed=7169;assert(ws63_host_stack_report()==AUDIO_E_RESOURCE);
    snapshot.uwPeakUsed=4000;snapshot.bOvf=1;assert(ws63_host_stack_report()==AUDIO_E_RESOURCE);
    snapshot.bOvf=0;snapshot.uwStackSize=4096;assert(ws63_host_stack_report()==AUDIO_E_RESOURCE);
    result=1;assert(ws63_host_stack_report()==AUDIO_E_CONTEXT);
    result=0;snapshot.acName[0]='x';assert(ws63_host_stack_report()==AUDIO_E_CONTEXT);
    irq=1;assert(ws63_host_stack_report()==AUDIO_E_CONTEXT);
    puts("Host stack routing/watermark model PASS; no native stack proof");return 0;
}
