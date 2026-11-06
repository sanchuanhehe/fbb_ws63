#include <assert.h>
#include <stdio.h>
#include <string.h>
int osal_printk(const char *,...);
#include "../platform/ws63_host_stack.c"
static unsigned fallback,created,irq,reports;
static uint32_t result;
static unsigned locked,reenter;
static uint64_t clock_us=1000;
uint64_t uapi_tcxo_get_us(void) { return clock_us; }
static TSK_INFO_S snapshot={.acName="schedule_loop",.uwStackSize=8192,.uwPeakUsed=5000,.uwCurrUsed=640};
void schedule_loop(void *u) { (void)u; }
static void other(void *u) { (void)u; }
uint32_t __real_create_thread(host_entry e) { assert(e==other);++fallback;return 27; }
uint32_t sys_bt_thread_new(const char *n,host_entry e,void *u,uint32_t stack,uint32_t priority)
{
#ifdef WS63_AUDIO_PCM_RESPONSE_PRIORITY
    assert(priority==2);
#else
    assert(priority==11);
#endif
    assert(!strcmp(n,"schedule_loop") && e==schedule_loop && !u && stack==8192);++created;return 15;
}
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return 15; }
uint32_t LOS_TaskInfoGet(uint32_t tid,TSK_INFO_S *i) { assert(tid==15);*i=snapshot;return result; }
unsigned int osal_irq_lock(void) { assert(!locked);locked=1;return 0; }
void osal_irq_restore(unsigned int key) { (void)key;assert(locked);locked=0; }
int osal_printk(const char *f,...) {
    (void)f;++reports;
    if(reenter)assert(ws63_host_stack_checkpoint(1,0)==AUDIO_E_CONTEXT);
    return 0;
}
int main(void)
{
    assert(__wrap_create_thread(other)==27 && fallback==1 && !created);
    assert(__wrap_create_thread(schedule_loop)==15 && fallback==1 && created==1);
    assert(ws63_host_stack_report()==AUDIO_OK && reports==2);
    reenter=1;assert(ws63_host_stack_checkpoint(2,0)==AUDIO_OK);reenter=0;
    assert(ws63_host_stack_checkpoint(10,0)==AUDIO_E_ARGUMENT);
    assert(ws63_host_stack_checkpoint(2,2)==AUDIO_E_ARGUMENT);
    unsigned before=reports;
    for(unsigned i=0;i<20;i++) {
        clock_us=1000+i*1000000u;
        assert(ws63_host_stack_checkpoint(6,1)==AUDIO_OK);
    }
    assert(reports==before && stream_count==20 && stream[0].ordinal==0 && stream[6].ordinal==6 && stream[7].ordinal==19);
    assert(stream[7].captured==19001000 && stream[0].peak==5000);
    snapshot.uwPeakUsed=7169;
    assert(ws63_host_stack_checkpoint(6,1)==AUDIO_E_RESOURCE && reports==before);
    snapshot.uwPeakUsed=5000;
    assert(ws63_host_stack_report()==AUDIO_OK && reports==before+10);
    assert(ws63_host_stack_checkpoint(3,1)==AUDIO_OK && !stream_count);
    snapshot.uwPeakUsed=7168;assert(ws63_host_stack_report()==AUDIO_OK);
    snapshot.uwPeakUsed=7169;assert(ws63_host_stack_report()==AUDIO_E_RESOURCE);
    snapshot.uwPeakUsed=4000;snapshot.bOvf=1;assert(ws63_host_stack_report()==AUDIO_E_RESOURCE);
    snapshot.bOvf=0;snapshot.uwStackSize=4096;assert(ws63_host_stack_report()==AUDIO_E_RESOURCE);
    result=1;assert(ws63_host_stack_report()==AUDIO_E_CONTEXT);
    result=0;snapshot.acName[0]='x';assert(ws63_host_stack_report()==AUDIO_E_CONTEXT);
    irq=1;assert(ws63_host_stack_report()==AUDIO_E_CONTEXT);
    puts("Host stack routing/watermark model PASS; no native stack proof");return 0;
}
