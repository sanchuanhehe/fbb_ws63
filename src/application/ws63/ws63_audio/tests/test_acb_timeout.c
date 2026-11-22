/* Actual bounded capture C; register entry/native cleanup are NOT executed here. */
#include <assert.h>
#include <stdint.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
static unsigned irq,locks,prints;
static uint32_t memory[32];
uintptr_t ws63_acb_timeout_test_env(uintptr_t env)
{ assert(env==0xa10000);return (uintptr_t)memory; }
unsigned osal_irq_lock(void) { unsigned prior=irq;irq=1;++locks;return prior; }
void osal_irq_restore(unsigned key) { assert(locks && irq);irq=key;--locks; }
int osal_in_interrupt(void) { return 0; }
int osal_printk(const char *fmt,...)
{ assert(!irq && !locks);++prints;va_list a;va_start(a,fmt);int n=vprintf(fmt,a);va_end(a);return n; }
#include "../platform/ws63_native_acb_timeout.c"
int main(void)
{
    unsigned char *env=(unsigned char *)memory;
    *(uint16_t *)(env+44)=17;*(uint16_t *)(env+70)=500;
    *(uint32_t *)(env+84)=80;*(uint32_t *)(env+120)=12345;
    uint32_t frame[20];for(unsigned i=0;i<20;++i)frame[i]=100u+i;
    frame[1]=0xa10000;frame[2]=28;
    unsigned char before[124];memcpy(before,env,sizeof(before));
    ws63_acb_timeout_capture(frame);assert(acb_timeout.invalid==1 && !acb_timeout.used);
    ws63_acb_timeout_arm(7);assert(acb_timeout.armed && acb_timeout.generation==7);
    frame[2]=16;ws63_acb_timeout_capture(frame);assert(!acb_timeout.used);frame[2]=28;
    for(unsigned i=0;i<6;++i){frame[0]=i;ws63_acb_timeout_capture(frame);}
    assert(acb_timeout.used==4 && acb_timeout.omitted==2 && !prints);
    assert(!memcmp(frame+1,acb_timeout.row[0].frame+1,19*sizeof(uint32_t)));
    assert(acb_timeout.row[0].field[0]==17 && acb_timeout.row[0].field[1]==500 &&
        acb_timeout.row[0].field[2]==80 && !acb_timeout.row[0].field[3] && acb_timeout.row[0].field[4]==12345);
    assert(!memcmp(env,before,sizeof(before)) && !irq && !locks);
    frame[1]=0xa10002;ws63_acb_timeout_capture(frame);assert(acb_timeout.invalid==2);
    frame[1]=0x9ffffc;ws63_acb_timeout_capture(frame);assert(acb_timeout.invalid==3);
    frame[1]=0xa85f00-120;ws63_acb_timeout_capture(frame);assert(acb_timeout.invalid==4);
    frame[1]=0xa10000;acb_timeout.omitted=UINT32_MAX;irq=1;
    ws63_acb_timeout_capture(frame);assert(irq==1 && !locks && acb_timeout.omitted==UINT32_MAX);irq=0;
    ws63_acb_timeout_report();assert(prints==9 && acb_timeout.sealed);
    ws63_acb_timeout_report();ws63_acb_timeout_capture(frame);assert(prints==9 && acb_timeout.used==4);
    ws63_acb_timeout_arm(8);assert(acb_timeout.generation==7 && acb_timeout.invalid==5);
    assert(!memcmp(env,before,sizeof(before)) && !irq && !locks);
    puts("bounded native pre-cleanup C copy/seal PASS; RV32 memory is a host fixture,no native/MCU/RF cause proof");return 0;
}
