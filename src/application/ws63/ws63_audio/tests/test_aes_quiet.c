/* Actual production gate; native memory/table/state transitions are models.
 * No AES calculation, IRQ dispatch, allocator or RF is executed here. */
#include "ws63_native_aes_quiet.h"
#include "ws63_native_crypto_tasks.h"
#include <assert.h>
#include <string.h>
volatile ws63_crypto_queue g_aes_queue;
volatile uint8_t g_aes_state;
volatile uint32_t g_ble_isr_process_tbl[25],g_encrypt_key_deriv_tab[12];
static unsigned locks,irq;
static long tid=15;
void encrypt_set_aes_task(void) {assert(0);}
void encrypt_start_aes(void) {assert(0);}
void encrypt_done_aes(void) {assert(0);}
unsigned osal_irq_lock(void) {return locks++;}
void osal_irq_restore(unsigned k) {assert(locks==k+1);locks=k;}
int osal_in_interrupt(void) {return (int)irq;}
long osal_get_current_tid(void) {return tid;}
static void bind(void)
{
    g_ble_isr_process_tbl[13]=(uint32_t)(uintptr_t)encrypt_done_aes;
    g_encrypt_key_deriv_tab[6]=(uint32_t)(uintptr_t)&g_aes_state;
    g_encrypt_key_deriv_tab[7]=(uint32_t)(uintptr_t)&g_aes_queue;
    g_encrypt_key_deriv_tab[8]=(uint32_t)(uintptr_t)encrypt_set_aes_task;
    g_encrypt_key_deriv_tab[9]=(uint32_t)(uintptr_t)encrypt_start_aes;
}
static void queued(uint32_t n)
{
    g_aes_queue.first=n?(void *)(uintptr_t)0x200000:NULL;
    g_aes_queue.last=n>1?(void *)(uintptr_t)0x200100:g_aes_queue.first;
    g_aes_queue.count=n;
}
int main(int argc,char **argv)
{
    assert(argc==2);const char *mode=argv[1];ws63_native_aes_quiet_stats s;
    bind();
    if(!strcmp(mode,"normal")) {
        assert(ws63_native_aes_quiescent()==AUDIO_OK);
        ws63_native_aes_quiet_get_stats(&s);assert(s.checks==1 && s.quiet==1 && !s.faults);
    } else if(!strcmp(mode,"queue-engine-transitions")) {
        /* Previously all other Host/RAM/worker gates could be empty here.
         * Native pending AES was not part of that gate; this must stay BUSY. */
        queued(1);assert(ws63_native_aes_quiescent()==AUDIO_E_BUSY);
        g_aes_state=1;assert(ws63_native_aes_quiescent()==AUDIO_E_BUSY);
        queued(0);assert(ws63_native_aes_quiescent()==AUDIO_E_BUSY);
        /* Only the modeled later native FSM kick writes idle state. */
        g_aes_state=0;assert(ws63_native_aes_quiescent()==AUDIO_OK);
        ws63_native_aes_quiet_get_stats(&s);assert(s.busy==3 && s.quiet==1 && s.max_queued==1);
    } else if(!strcmp(mode,"multiple-no-arbitrary-cap")) {
        queued(UINT32_MAX);assert(ws63_native_aes_quiescent()==AUDIO_E_BUSY);
        queued(0);assert(ws63_native_aes_quiescent()==AUDIO_OK);
    } else if(!strcmp(mode,"uninitialized")) {
        g_ble_isr_process_tbl[13]=0;
        assert(ws63_native_aes_quiescent()==AUDIO_E_BUSY);
        bind();assert(ws63_native_aes_quiescent()==AUDIO_OK);
        ws63_native_aes_quiet_get_stats(&s);assert(s.uninitialized==1 && !s.faults);
    } else if(!strcmp(mode,"isr") || !strcmp(mode,"no-task")) {
        if(!strcmp(mode,"isr"))irq=1;else tid=-1;
        assert(ws63_native_aes_quiescent()==AUDIO_E_CONTEXT);irq=0;tid=15;
        assert(ws63_native_aes_quiescent()==AUDIO_OK);
        ws63_native_aes_quiet_get_stats(&s);assert(s.context_errors==1 && s.checks==1);
    } else if(!strcmp(mode,"private-gap-is-not-a-fence")) {
        /* Explicit counterexample to a full producer/engine fence: a private
         * native allocation before publication is not represented by the
         * queue/state gate. This limitation must stay documented and guarded. */
        unsigned private_producer=1;
        assert(private_producer && ws63_native_aes_quiescent()==AUDIO_OK);
    } else {
        if(!strcmp(mode,"wrong-callback"))g_ble_isr_process_tbl[13]^=4;
        else if(!strcmp(mode,"wrong-state-pointer"))g_encrypt_key_deriv_tab[6]^=4;
        else if(!strcmp(mode,"wrong-queue-pointer"))g_encrypt_key_deriv_tab[7]^=4;
        else if(!strcmp(mode,"wrong-submit"))g_encrypt_key_deriv_tab[8]^=4;
        else if(!strcmp(mode,"wrong-start"))g_encrypt_key_deriv_tab[9]^=4;
        else if(!strcmp(mode,"nonzero-execute"))g_encrypt_key_deriv_tab[10]=1;
        else if(!strcmp(mode,"nonzero-done"))g_encrypt_key_deriv_tab[11]=1;
        else if(!strcmp(mode,"state-invalid"))g_aes_state=2;
        else if(!strcmp(mode,"empty-dangling-head"))g_aes_queue.first=(void *)(uintptr_t)0x200000;
        else if(!strcmp(mode,"nonempty-no-tail")) {queued(1);g_aes_queue.last=NULL;}
        else if(!strcmp(mode,"single-different-tail")) {queued(1);g_aes_queue.last=(void *)(uintptr_t)0x200100;}
        else if(!strcmp(mode,"multiple-same-tail")) {queued(2);g_aes_queue.last=g_aes_queue.first;}
        else if(!strcmp(mode,"unaligned-head")) {queued(1);g_aes_queue.first=(void *)(uintptr_t)0x200002;}
        else assert(0);
        assert(ws63_native_aes_quiescent()==AUDIO_E_RESOURCE);
        bind();queued(0);g_aes_state=0;assert(ws63_native_aes_quiescent()==AUDIO_E_RESOURCE);
        ws63_native_aes_quiet_get_stats(&s);assert(s.invalid==2 && s.faults && !s.quiet);
    }
    assert(!locks);ws63_native_aes_quiet_get_stats(NULL);return 0;
}
