#include "ws63_native_acb_timeout.h"
#include "soc_osal.h"
#include <limits.h>

/* Pinned 017a Controller entry ABI; not a replacement timeout implementation.
 * The original reason28 comparison has already executed. Capture before its
 * cleanup destroys the operands, then ALWAYS tail to the unchanged original.
 * No clock, allocation, application logic, data-path writes or ISR output. */
enum { FRAME_WORDS=20, CAPACITY=4 };
static struct {
    struct { uint32_t frame[FRAME_WORDS],field[5]; } row[CAPACITY];
    uint32_t generation,armed,used,omitted,invalid,sealed;
} acb_timeout;
static void increment(uint32_t *n) { if(*n!=UINT32_MAX)++*n; }

void ws63_acb_timeout_arm(uint32_t generation)
{
    unsigned key=osal_irq_lock();
    if(osal_in_interrupt() || !generation || acb_timeout.armed || acb_timeout.sealed)
        increment(&acb_timeout.invalid);
    else { acb_timeout.generation=generation;acb_timeout.armed=1; }
    osal_irq_restore(key);
}

/* Called by the RV32 entry trampoline; external linkage prevents its removal
 * by compiler analysis of the basic asm call. All captured words are raw. */
__attribute__((noinline,used)) void ws63_acb_timeout_capture(const uint32_t *frame)
{
    if(frame[2]!=28u)return; /* a1, not the public disconnect enum */
    unsigned key=osal_irq_lock();
    if(!acb_timeout.sealed) {
        uintptr_t env=(uintptr_t)frame[1];
        if(!acb_timeout.armed || env%4u || env<UINT32_C(0xa00000) || env>UINT32_C(0xa85f00)-124u)
            increment(&acb_timeout.invalid);
        else if(acb_timeout.used==CAPACITY)increment(&acb_timeout.omitted);
        else {
            unsigned i=acb_timeout.used++;
            for(unsigned j=0;j<FRAME_WORDS;++j)acb_timeout.row[i].frame[j]=frame[j];
#ifdef WS63_AUDIO_NATIVE_TEST
            /* Host fixture maps an already-validated RV32 address to its RAM. */
            extern uintptr_t ws63_acb_timeout_test_env(uintptr_t);
            env=ws63_acb_timeout_test_env(env);
#endif
            /* Original live env, bounded non-secret fields only, before cleanup.
             * Native handle44 is NOT assumed to be the public connection ID. */
            acb_timeout.row[i].field[0]=*(volatile const uint16_t *)(env+44u);
            acb_timeout.row[i].field[1]=*(volatile const uint16_t *)(env+70u);
            acb_timeout.row[i].field[2]=*(volatile const uint32_t *)(env+84u);
            acb_timeout.row[i].field[3]=*(volatile const uint8_t *)(env+96u);
            acb_timeout.row[i].field[4]=*(volatile const uint32_t *)(env+120u);
        }
    }
    osal_irq_restore(key);
}

#if defined(__riscv)
/* 80B preserves the RV32 16B stack alignment. Save every integer argument and
 * caller temporary BEFORE the C observer; callee-saved registers are preserved
 * by its ABI. Restored ra/sp/a0..a7 reach the original
 * function. The tail pseudoinstruction may use caller-scratch t1 for its jump.
 * No write to mstatus; the balanced observer lock restores incoming IRQ state. */
__attribute__((naked,used)) void evt_task_gle_acb_disc_without_terminate(void)
{
    __asm__ volatile (
        "addi sp,sp,-80\n"
        "sw ra,0(sp)\n"
        "sw a0,4(sp)\n" "sw a1,8(sp)\n" "sw a2,12(sp)\n" "sw a3,16(sp)\n"
        "sw a4,20(sp)\n" "sw a5,24(sp)\n" "sw a6,28(sp)\n" "sw a7,32(sp)\n"
        "sw t0,36(sp)\n" "sw t1,40(sp)\n" "sw t2,44(sp)\n" "sw t3,48(sp)\n"
        "sw t4,52(sp)\n" "sw t5,56(sp)\n" "sw t6,60(sp)\n"
        "csrr t0,mstatus\n" "sw t0,64(sp)\n"
        "addi t0,sp,80\n" "sw t0,68(sp)\n"
        "sw zero,72(sp)\n" "sw zero,76(sp)\n"
        "mv a0,sp\n" "call ws63_acb_timeout_capture\n"
        "lw ra,0(sp)\n"
        "lw a0,4(sp)\n" "lw a1,8(sp)\n" "lw a2,12(sp)\n" "lw a3,16(sp)\n"
        "lw a4,20(sp)\n" "lw a5,24(sp)\n" "lw a6,28(sp)\n" "lw a7,32(sp)\n"
        "lw t0,36(sp)\n" "lw t1,40(sp)\n" "lw t2,44(sp)\n" "lw t3,48(sp)\n"
        "lw t4,52(sp)\n" "lw t5,56(sp)\n" "lw t6,60(sp)\n"
        "addi sp,sp,80\n" "tail native_evt_task_gle_acb_disc_without_terminate\n");
}
#endif

void ws63_acb_timeout_report(void)
{
    if(osal_in_interrupt())return;
    unsigned key=osal_irq_lock();
    if(acb_timeout.sealed){osal_irq_restore(key);return;}
    acb_timeout.sealed=1;osal_irq_restore(key);
    osal_printk("[AUDIOCTRL] ACB_TIMEOUT_SCOPE version=1 generation=%u armed=%u capacity=4 used=%u omitted=%u invalid=%u scope=first-retired-native-reason28 irq=0\r\n",
        acb_timeout.generation,acb_timeout.armed,acb_timeout.used,acb_timeout.omitted,acb_timeout.invalid);
    for(unsigned i=0;i<acb_timeout.used;++i) {
        const uint32_t *r=acb_timeout.row[i].frame,*f=acb_timeout.row[i].field;
        osal_printk("[AUDIOCTRL] ACB_TIMEOUT_REG version=1 index=%u generation=%u ra=%u a0=%u a1=%u a2=%u a3=%u a4=%u a5=%u a6=%u a7=%u mstatus=%u sp=%u irq=0\r\n",
            i,acb_timeout.generation,r[0],r[1],r[2],r[3],r[4],r[5],r[6],r[7],r[8],r[16],r[17]);
        osal_printk("[AUDIOCTRL] ACB_TIMEOUT_ENV version=1 index=%u generation=%u handle44=%u timeout70=%u interval84=%u flag96=%u last120=%u irq=0\r\n",
            i,acb_timeout.generation,f[0],f[1],f[2],f[3],f[4]);
    }
}
