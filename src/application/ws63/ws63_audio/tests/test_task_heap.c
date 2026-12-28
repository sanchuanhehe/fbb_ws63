/* Actual shared receipt/router C; fake owner tickets/native allocator. Not
 * kernel/RISC-V execution, and not evidence of real kernel error injection. */
#include "ws63_native_task_heap.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>
uint32_t g_macro_cfg_flags;
static uint32_t pool;
uint8_t *m_aucSysMem0=(uint8_t *)&pool;
typedef struct {ws63_task_heap_receipt heap;uint32_t serial;int permit;void *raw,*allocation;} owner;
static owner ram,aes;
static unsigned locks,irq,calls,frees,fail,lose_end,reuse,pass;
unsigned osal_irq_lock(void) {return locks++;}
void osal_irq_restore(unsigned k) {assert(locks==k+1);locks=k;}
int osal_in_interrupt(void) {return (int)irq;}
static ws63_native_task_heap_stats snapshot(void)
{ws63_native_task_heap_stats s;ws63_native_task_heap_get_stats(&s);return s;}
static void attach(owner *o)
{
    unsigned prefix=(g_macro_cfg_flags&0x1000u)?12u:0u;
    o->allocation=malloc(80+prefix);assert(o->allocation);o->raw=(uint8_t *)o->allocation+prefix;
    o->serial=1;o->permit=1;assert(ws63_task_heap_attach(&o->heap,o->raw));
}
static int claim(owner *o,void *p,void *v,ws63_crypto_task_token *id)
{
    assert(locks);int r=ws63_task_heap_claim(&o->heap,p,v,o->permit);
    if(r==1)*id=(ws63_crypto_task_token){0,o->serial};
    return r;
}
int ws63_crypto_task_heap_claim(void *p,void *v,ws63_crypto_task_token *id) {return claim(&ram,p,v,id);}
int ws63_aes_task_heap_claim(void *p,void *v,ws63_crypto_task_token *id) {return claim(&aes,p,v,id);}
static int finish(owner *o,ws63_crypto_task_token id,void *p,uint32_t result)
{assert(locks && id.slot==0 && id.serial==o->serial);return lose_end?0:ws63_task_heap_finish(&o->heap,p,result);}
int ws63_crypto_task_heap_finish(ws63_crypto_task_token id,void *p,uint32_t result) {return finish(&ram,id,p,result);}
int ws63_aes_task_heap_finish(ws63_crypto_task_token id,void *p,uint32_t result) {return finish(&aes,id,p,result);}
uint32_t __real_LOS_MemFree(void *p,void *v)
{
    assert(!locks);++calls;
    if(pass){assert(v==(void *)((uintptr_t)ram.allocation-12u) || !v);return 0x12345678u;}
    assert(p==m_aucSysMem0);owner *o=v==ram.allocation && ram.heap.state==WS63_HEAP_KERNEL?&ram:&aes;assert(v==o->allocation);
    assert(o->heap.state==WS63_HEAP_KERNEL && !o->heap.base && snapshot().pending==1);
    assert(!ws63_task_heap_match(&o->heap,v) && ws63_native_task_heap_quiescent()==(irq?AUDIO_E_CONTEXT:AUDIO_E_BUSY));
    if(fail)return 0x3344;
    ++frees;
    if(reuse) {
        assert(o==&ram && !aes.allocation);reuse=0;aes.allocation=v;aes.raw=v;aes.serial=2;aes.permit=1;
        assert(ws63_task_heap_attach(&aes.heap,v));assert(ws63_task_heap_prepare(&aes.heap));
    } else free(v);
    assert(snapshot().pending==1 && !o->heap.base);return 0;
}
int main(int argc,char **argv)
{
    assert(argc==2);const char *name=argv[1];ws63_native_task_heap_stats s;
    if(!strcmp(name,"unrelated-result")) {
        pass=1;assert(ws63_native_task_heap_free(m_aucSysMem0,NULL)==0x12345678u && calls==1 && !snapshot().faults);return 0;
    }
    if(!strcmp(name,"debug-prefix"))g_macro_cfg_flags=0x1000u;
    attach(&ram);
    if(!strcmp(name,"adjacent-is-not-owned")) {
        pass=1;assert(ws63_native_task_heap_free(m_aucSysMem0,(void *)((uintptr_t)ram.allocation-12u))==0x12345678u);
        assert(calls==1 && !snapshot().ram.calls && !snapshot().faults && ram.heap.base==ram.allocation);free(ram.allocation);return 0;
    }
    if(!strcmp(name,"mode-change-before-native")) {
        g_macro_cfg_flags^=0x1000u;assert(!ws63_task_heap_prepare(&ram.heap) && ram.heap.state==WS63_HEAP_FAILED && !calls);return 0;
    }
    if(strcmp(name,"unexpected-native-free"))assert(ws63_task_heap_prepare(&ram.heap));
    if(!strcmp(name,"wrong-pool") || !strcmp(name,"unexpected-native-free") || !strcmp(name,"borrow-still-active")) {
        if(!strcmp(name,"borrow-still-active"))ram.permit=0;
        assert(ws63_native_task_heap_free(!strcmp(name,"wrong-pool")?NULL:m_aucSysMem0,ram.allocation)==UINT32_MAX && !calls);
        assert(snapshot().ram.blocked==1 && snapshot().faults && ram.heap.state==WS63_HEAP_FAILED);goto fault;
    }
    if(!strcmp(name,"kernel-failure"))fail=1;
    if(!strcmp(name,"missing-owner-end"))lose_end=1;
    if(!strcmp(name,"address-handoff"))reuse=1;
    uint32_t result=ws63_native_task_heap_free(m_aucSysMem0,ram.allocation);s=snapshot();
    if(fail) {
        assert(result==0x3344 && s.ram.calls==s.ram.failed && !s.ram.freed && ram.heap.base==ram.allocation);
        assert(ws63_native_task_heap_free(m_aucSysMem0,ram.allocation)==UINT32_MAX && calls==1);goto fault;
    }
    assert(!result && !s.pending);
    if(lose_end){assert(!s.ram.freed && s.faults && ram.heap.state==WS63_HEAP_KERNEL);goto fault;}
    assert(ws63_task_heap_ok(&ram.heap) && s.ram.freed==1 && !s.faults);
    if(!strcmp(name,"address-handoff")) {
        assert(aes.heap.base==ram.allocation && aes.serial==2);irq=1;
        assert(ws63_native_task_heap_free(m_aucSysMem0,aes.allocation)==0);irq=0;s=snapshot();
        assert(s.ram.freed==s.aes.freed && s.aes.irq==1 && frees==2 && ws63_task_heap_ok(&aes.heap));
    }
    assert(!locks && ws63_native_task_heap_quiescent()==AUDIO_OK);return 0;
fault:
    assert(!locks && ws63_native_task_heap_quiescent()==AUDIO_E_RESOURCE);return 0;
}
