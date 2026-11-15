/* Actual custody C; native math/allocator are deliberately modeled. No keys. */
#include "ws63_native_host_mp.h"
#include <assert.h>
#include <setjmp.h>
#include <string.h>
#include <stddef.h>
extern void __wrap_mp_var_init(void),__wrap_mp_var_free(void);
uint8_t *volatile s_pubkey_mpint_par,*volatile s_pubkey_proj_par,*volatile s_pubkey_affine_par;
volatile uint8_t g_ecdh_ecc_calc_state;
volatile uint32_t g_bth_global_heap_statistic_enable;
static _Alignas(4) uint8_t storage[2376],pool_storage;
uint8_t *m_aucSysMem0=&pool_storage;
static unsigned locks,irq,native_init,native_free,kernel,panic_count;
static long tid=10;
static const char *mode;
static jmp_buf failed;
static int is(const char *s) {return !strcmp(mode,s);}
unsigned osal_irq_lock(void) {return locks++;}
void osal_irq_restore(unsigned k) {assert(locks==k+1);locks=k;}
int osal_in_interrupt(void) {return (int)irq;}
long osal_get_current_tid(void) {return tid;}
void osal_panic(const char *f,const char *fn,int line,const char *reason)
{assert(f && fn && line && reason && !locks);++panic_count;longjmp(failed,1);}
static ws63_native_host_mp_stats snapshot(void)
{ws63_native_host_mp_stats s;ws63_native_host_mp_get_stats(&s);return s;}
void __real_mp_var_init(void)
{
    assert(!locks);++native_init;
    assert(ws63_native_host_mp_quiescent()==AUDIO_E_BUSY);
    if(is("reentrant-init")){tid=11;__wrap_mp_var_init();assert(0);}
    unsigned prefix=g_bth_global_heap_statistic_enable==1?4u:0u;
    s_pubkey_mpint_par=storage+prefix;s_pubkey_proj_par=s_pubkey_mpint_par+1472;
    s_pubkey_affine_par=s_pubkey_mpint_par+2240;
    if(is("bad-view"))++s_pubkey_proj_par;
    if(is("null-allocation"))s_pubkey_mpint_par=NULL;
    if(is("prefix-change-init"))g_bth_global_heap_statistic_enable=1;
}
uint32_t __real_LOS_MemFree(void *pool,void *p)
{
    assert(!locks && pool==m_aucSysMem0 && p==storage);++kernel;
    assert(ws63_native_host_mp_quiescent()==AUDIO_E_BUSY);
    assert(snapshot().pending==1 && snapshot().kernel_calls==kernel);
    if(is("kernel-reentry")) {
        int handled=0;assert(ws63_native_host_mp_kernel_free(pool,p,&handled)==UINT32_MAX && handled);
    }
    return is("kernel-failure")?0x1234u:0;
}
void __real_mp_var_free(void)
{
    assert(!locks);++native_free;assert(ws63_native_host_mp_quiescent()==AUDIO_E_BUSY);
    if(is("prefix-change-free"))g_bth_global_heap_statistic_enable=1;
    void *p=s_pubkey_mpint_par;
    if(g_bth_global_heap_statistic_enable==1)p=(void *)((uintptr_t)p-4u);
    if(is("wrong-kernel-pointer"))p=storage+8;
    void *pool=is("wrong-pool")?NULL:m_aucSysMem0;
    if(is("isr-kernel"))irq=1;
    if(is("bypass-kernel")){++kernel;} /* native void return is not a receipt */
    else {
        int handled=0;uint32_t result=ws63_native_host_mp_kernel_free(pool,p,&handled);assert(handled);
        if(is("kernel-failure"))assert(result==0x1234u);
        else if(is("wrong-pool") || is("prefix-change-free") || is("wrong-kernel-pointer") || is("isr-kernel"))assert(result==UINT32_MAX);
        else assert(result==0);
    }
    irq=0;s_pubkey_mpint_par=NULL; /* original ROM clears even on failure */
}
int main(int argc,char **argv)
{
    assert(argc==2);mode=argv[1];
    if(is("prefix-four"))g_bth_global_heap_statistic_enable=1;
    if(is("flag-two-no-prefix"))g_bth_global_heap_statistic_enable=2;
    if(is("cache-wait")) {
        g_ecdh_ecc_calc_state=1;assert(ws63_native_host_mp_quiescent()==AUDIO_E_BUSY);
    } else assert(ws63_native_host_mp_quiescent()==AUDIO_OK);
    if(is("unwrapped-metadata")) {
        s_pubkey_mpint_par=storage;assert(ws63_native_host_mp_quiescent()==AUDIO_E_BUSY);
        s_pubkey_mpint_par=NULL;assert(ws63_native_host_mp_quiescent()==AUDIO_OK);
        assert(!snapshot().allocated && !snapshot().kernel_freed);return 0; /* NOT_EXERCISED */
    }
    if(is("invalid-cache")) {
        g_ecdh_ecc_calc_state=3;assert(ws63_native_host_mp_quiescent()==AUDIO_E_RESOURCE);
        g_ecdh_ecc_calc_state=2;assert(ws63_native_host_mp_quiescent()==AUDIO_E_RESOURCE);return 0;
    }
    if(is("isr-query")){irq=1;assert(ws63_native_host_mp_quiescent()==AUDIO_E_CONTEXT);return 0;}
    if(setjmp(failed)) {
        assert(panic_count==1 && snapshot().faults && !snapshot().retired && !kernel);
        irq=0;assert(ws63_native_host_mp_quiescent()==AUDIO_E_RESOURCE);return 0;
    }
    if(is("isr-init"))irq=1;
    __wrap_mp_var_init();
    assert(native_init==1 && snapshot().init_returns==1 && snapshot().pending==1 && snapshot().allocated==1);
    if(is("wrong-owner"))tid=11;
    if(is("isr-free"))irq=1;
    if(is("prefix-change-before-free"))g_bth_global_heap_statistic_enable=1;
    if(is("unrelated-free")) {
        int handled=1;assert(!ws63_native_host_mp_kernel_free(m_aucSysMem0,storage+8,&handled) && !handled);
        handled=1;assert(!ws63_native_host_mp_kernel_free(m_aucSysMem0,NULL,&handled) && !handled);
    }
    __wrap_mp_var_free();
    ws63_native_host_mp_stats s=snapshot();assert(s.free_returns==1 && !s_pubkey_mpint_par);
    if(is("kernel-failure") || is("bypass-kernel") || is("wrong-pool") || is("prefix-change-free") ||
       is("wrong-kernel-pointer") || is("kernel-reentry") || is("isr-kernel")) {
        assert(s.faults && s.pending==1 && !s.retired && ws63_native_host_mp_quiescent()==AUDIO_E_RESOURCE);
        if(is("kernel-failure")) {
            int handled=0;assert(s.kernel_failed==1 && s.last_kernel==0x1234 && !s.kernel_freed);
            assert(ws63_native_host_mp_kernel_free(m_aucSysMem0,storage,&handled)==UINT32_MAX && handled && kernel==1);
        } else if(!is("kernel-reentry") && !is("bypass-kernel"))assert(!kernel);
        return 0;
    }
    assert(s.retired==1 && s.kernel_calls==1 && s.kernel_freed==1 && !s.pending && !s.faults);
    if(is("cache-wait")){assert(ws63_native_host_mp_quiescent()==AUDIO_E_BUSY);g_ecdh_ecc_calc_state=2;}
    assert(s_pubkey_proj_par && s_pubkey_affine_par && ws63_native_host_mp_quiescent()==AUDIO_OK);
    if(is("repeat-and-task-handoff")) {
        for(unsigned i=0;i<999;i++){tid=(i&1u)?10:11;__wrap_mp_var_init();__wrap_mp_var_free();}
        s=snapshot();assert(s.retired==1000 && s.allocated==1000 && s.kernel_freed==1000 && !s.pending);
    }
    assert(!locks && !panic_count);return 0;
}
