/* Production dispatcher/free custody; native queue/handler/kernel are models,
 * not execution of the pinned ROM, cryptography, security recovery or RF. */
#include "ws63_native_crypto_messages.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>
typedef int (*handler_fn)(void *,void *);
typedef void (*exception_fn)(void *);
int __wrap_fsm_common_msg_process(void);
uint32_t __wrap_LOS_MemFree(void *,void *);
_Alignas(8) uint8_t g_fsm_main[40];
uint32_t g_macro_cfg_flags;
uint8_t *m_aucSysMem0=(uint8_t *)&g_macro_cfg_flags;
typedef struct {void *raw,*base,*next;unsigned live,prefix;} allocation;
static allocation allocations[1200];static unsigned allocated;
static void *head,*tail,*last_retained;
static uint32_t count;
static unsigned locks,irq,kernel_calls,kernel_frees,handler_calls,exception_calls;
static unsigned mode,no_table,no_handler,free_failure,free_reuse,free_after_zero;
static long tid=6;
static void *unrelated_address;
static ws63_native_crypto_messages_stats snapshot(void)
{ws63_native_crypto_messages_stats s;ws63_native_crypto_messages_get_stats(&s);return s;}
unsigned osal_irq_lock(void) {return locks++;}
void osal_irq_restore(unsigned k) {assert(locks==k+1);locks=k;}
int osal_in_interrupt(void) {return (int)irq;}
long osal_get_current_tid(void) {return tid;}
void dts_disable_int(void) {(void)osal_irq_lock();}
void dts_enable_int(void) {assert(locks);--locks;}
static void word(void *p,unsigned off,uint32_t n) {memcpy((uint8_t *)p+off,&n,4);}
static allocation *lookup(void *p)
{for(unsigned n=allocated;n;n--)if(allocations[n-1].live && allocations[n-1].raw==p)return &allocations[n-1];assert(0);return NULL;}
void *list_head(void *p) {assert(p==g_fsm_main+12);return head;}
void *list_tail(void *p) {assert(p==g_fsm_main+12);return tail;}
uint32_t list_size(void *p) {assert(p==g_fsm_main+12);return count;}
void *ws63_test_message_next(void *p) {assert(locks);return lookup(p)->next;}
static void enqueue(void *p)
{
    allocation *b=lookup(p);assert(!b->next);
    if(tail)lookup(tail)->next=p;else head=p;tail=p;++count;
}
void *list_pop(void *q)
{
    assert(locks && q==g_fsm_main+12);void *p=head;if(!p)return NULL;
    head=lookup(p)->next;lookup(p)->next=NULL;assert(count);if(!--count)tail=NULL;return p;
}
static void *new_message(int selected)
{
    unsigned prefix=(g_macro_cfg_flags&0x1000u)?12u:0u;assert(allocated<1200);
    void *base=calloc(1,20+prefix);assert(base);void *p=(uint8_t *)base+prefix;
    allocations[allocated++]=(allocation){.raw=p,.base=base,.live=1,.prefix=prefix};
    word(p,4,0xb004fu);word(p,8,selected?0x39ffffu:5u);word(p,12,7u);enqueue(p);return p;
}
uint32_t ws63_native_host_mp_kernel_free(void *pool,void *p,int *handled)
{(void)pool;(void)p;*handled=0;return 0;}
uint32_t __real_LOS_MemFree(void *pool,void *p)
{
    assert(pool==m_aucSysMem0);++kernel_calls;
    if(free_after_zero) {assert(p==NULL);return 0x12345678u;}
    if(unrelated_address && p==unrelated_address)return 0x76543210u; /* unselected passthrough */
    allocation *b=NULL;
    for(unsigned n=allocated;n;n--)if(allocations[n-1].live && allocations[n-1].base==p){b=&allocations[n-1];break;}
    assert(b && !b->next && head!=b->raw);
    assert(locks==(b->prefix?1u:0u)); /* native debug free holds outer exclusion */
    ws63_native_crypto_messages_stats s=snapshot();
    if(mode!=20) {assert(s.pending && s.freeing==1);assert(ws63_native_crypto_messages_quiescent()==AUDIO_E_BUSY);}
    if(free_failure)return 0x1234;
    ++kernel_frees;b->live=0;
    if(free_reuse) {
        free_reuse=0;assert(allocated<1200);void *raw=b->raw;
        memset(raw,0,20);word(raw,8,0x39ffffu);word(raw,12,7u);
        allocations[allocated++]=(allocation){.raw=raw,.base=p,.live=1,.prefix=b->prefix};enqueue(raw);
    } else free(p);
    /* Debt cannot disappear before this actual kernel return, including reuse. */
    if(mode!=20)assert(snapshot().pending && snapshot().freeing==1);
    return 0;
}
uint32_t ws63_native_task_heap_free(void *pool,void *p) {return __real_LOS_MemFree(pool,p);}
void dts_free(void *p)
{
    assert(!locks && p);unsigned prefix=(g_macro_cfg_flags&0x1000u)?12u:0u;
    unsigned k=prefix?osal_irq_lock():0;
    (void)__wrap_LOS_MemFree(m_aucSysMem0,(uint8_t *)p-prefix);
    if(prefix)osal_irq_restore(k);
}
static int handler(void *context,void *p)
{
    assert(!locks && !irq && tid==6 && context==g_fsm_main);++handler_calls;
    assert(snapshot().dispatching && ws63_native_crypto_messages_quiescent()==AUDIO_E_BUSY);
    if(mode==1 || mode==2 || mode==11) {last_retained=p;return mode==2?2:1;}
    if(mode==3 || mode==4 || mode==5 || mode==8 || mode==9 || mode==15) {
        dts_free(p);assert(snapshot().pending && !snapshot().freeing);
        if(mode==9)mode=0; /* next allocation at the same address */
        return mode==5?0:mode==4?2:mode==8?-1:mode==15?3:1;
    }
    if(mode==6)return -1;
    if(mode==7)return 3;
    if(mode==10) {word(p,8,5);word(p,12,7);enqueue(p);mode=0;return 1;}
    if(mode==12) {__wrap_fsm_common_msg_process();return 1;}
    if(mode==13) {g_macro_cfg_flags^=0x1000u;return 0;}
    if(mode==14) {assert(__wrap_LOS_MemFree(NULL,lookup(p)->base)==UINT32_MAX);return 1;}
    return 0;
}
void *fsm_find_tbl_by_id(uint32_t id) {assert(id==7u);return no_table?NULL:g_fsm_main;}
handler_fn ws63_test_message_handler(void *p) {assert(p==g_fsm_main);return no_handler?NULL:handler;}
void *ws63_test_message_context(void *p) {assert(p==g_fsm_main);return g_fsm_main;}
static void exception(void *p)
{assert(!locks);++exception_calls;if(mode==11)last_retained=p;else dts_free(p);}
exception_fn ws63_test_message_exception(void) {return exception;}
static void quiet(unsigned expected)
{
    ws63_native_crypto_messages_stats s=snapshot();assert(!locks && !count && !s.pending && !s.freeing && !s.faults && !s.dispatching);
    assert(kernel_frees==expected && s.freed==(mode==20?0:expected));
    assert(ws63_native_crypto_messages_quiescent()==AUDIO_OK);
}
int main(int argc,char **argv)
{
    assert(argc==2);const char *name=argv[1];ws63_native_crypto_messages_stats s;
    assert(ws63_native_crypto_messages_quiescent()==AUDIO_E_BUSY);
    if(!strcmp(name,"unrelated-kernel-result")) {
        free_after_zero=1;assert(__wrap_LOS_MemFree(m_aucSysMem0,NULL)==0x12345678u);
        assert(!snapshot().pending && !snapshot().faults && kernel_calls==1);return 0;
    }
    if(!strcmp(name,"debug-prefix"))g_macro_cfg_flags=0x1000u;
    __wrap_fsm_common_msg_process();quiet(0);
    if(!strcmp(name,"normal")) {
        for(unsigned i=0;i<1000;i++) {new_message(1);__wrap_fsm_common_msg_process();quiet(i+1u);}
        s=snapshot();assert(s.enrolled==1000 && s.handlers==1000 && s.framework_free==1000 && s.high==1);
    } else if(!strcmp(name,"unselected")) {
        mode=20;for(unsigned i=0;i<25;i++)new_message(0);
        assert(ws63_native_crypto_messages_quiescent()==AUDIO_E_BUSY && snapshot().scan_incomplete==1);
        __wrap_fsm_common_msg_process();quiet(25);assert(!snapshot().enrolled);
    } else if(!strcmp(name,"queued-before-dispatch")) {
        new_message(1);assert(ws63_native_crypto_messages_quiescent()==AUDIO_E_BUSY && snapshot().queue_selected==1);
        __wrap_fsm_common_msg_process();quiet(1);
    } else if(!strcmp(name,"noncrypto-queue-is-not-future-fence")) {
        mode=20;new_message(0);assert(ws63_native_crypto_messages_quiescent()==AUDIO_OK);
        __wrap_fsm_common_msg_process();quiet(1);
    } else if(!strcmp(name,"adjacent-unrelated-free")) {
        mode=1;void *p=new_message(1);__wrap_fsm_common_msg_process();
        unrelated_address=(void *)((uintptr_t)p-12u);
        assert(__wrap_LOS_MemFree(m_aucSysMem0,unrelated_address)==0x76543210u && !snapshot().faults && snapshot().pending==1);
        unrelated_address=NULL;dts_free(p);quiet(1);
    } else if(!strcmp(name,"null-handler")) {
        no_handler=1;new_message(1);__wrap_fsm_common_msg_process();quiet(1);assert(!handler_calls);
    } else if(!strcmp(name,"result-one") || !strcmp(name,"result-two") || !strcmp(name,"exception-retain")) {
        mode=!strcmp(name,"result-one")?1u:!strcmp(name,"result-two")?2u:11u;
        no_table=mode==11;new_message(1);__wrap_fsm_common_msg_process();s=snapshot();
        assert(s.pending==1 && !s.freed && !s.dispatching && !kernel_calls);
        assert(ws63_native_crypto_messages_quiescent()==AUDIO_E_BUSY);
        dts_free(last_retained);quiet(1);
    } else if(!strcmp(name,"free-in-handler-one") || !strcmp(name,"free-in-handler-two") ||
            !strcmp(name,"double-free-result-zero") || !strcmp(name,"freed-negative-result") || !strcmp(name,"freed-exception-result")) {
        mode=!strcmp(name,"free-in-handler-one")?3u:!strcmp(name,"free-in-handler-two")?4u:
            !strcmp(name,"freed-negative-result")?8u:!strcmp(name,"freed-exception-result")?15u:5u;
        new_message(1);__wrap_fsm_common_msg_process();
        if(mode==5 || mode==8 || mode==15) {
            assert(snapshot().faults && kernel_calls==1 && kernel_frees==1 && !snapshot().pending && !exception_calls);goto failed;
        }
        quiet(1);assert(!snapshot().retained);
    } else if(!strcmp(name,"negative-exception") || !strcmp(name,"unknown-result-exception") || !strcmp(name,"missing-table-exception")) {
        mode=!strcmp(name,"negative-exception")?6u:7u;no_table=!strcmp(name,"missing-table-exception");
        new_message(1);__wrap_fsm_common_msg_process();quiet(1);assert(exception_calls==1 && snapshot().exceptions==1);
    } else if(!strcmp(name,"retained-forward")) {
        mode=10;new_message(1);__wrap_fsm_common_msg_process();quiet(1);
        assert(snapshot().enrolled==1 && snapshot().redispatched==1 && handler_calls==2);
    } else if(!strcmp(name,"address-handoff")) {
        mode=9;free_reuse=1;new_message(1);__wrap_fsm_common_msg_process();quiet(2);
        assert(snapshot().enrolled==2 && handler_calls==2);
    } else if(!strcmp(name,"kernel-free-failure")) {
        free_failure=1;void *p=new_message(1),*base=lookup(p)->base;__wrap_fsm_common_msg_process();s=snapshot();
        assert(s.pending==1 && s.free_failed==1 && !s.freed && s.last_free==0x1234 && kernel_calls==1);
        assert(__wrap_LOS_MemFree(m_aucSysMem0,base)==UINT32_MAX && kernel_calls==1);goto failed;
    } else if(!strcmp(name,"capacity")) {
        mode=1;for(unsigned i=0;i<21;i++)new_message(1);
        assert(ws63_native_crypto_messages_quiescent()==AUDIO_E_BUSY && !snapshot().faults);
        __wrap_fsm_common_msg_process();s=snapshot();assert(s.pending==20 && s.high==20 && s.enrolled==20 && count==1 && head && !kernel_calls);goto failed;
    } else if(!strcmp(name,"wrong-owner") || !strcmp(name,"isr-dispatch")) {
        new_message(1);if(!strcmp(name,"wrong-owner"))tid=7;else irq=1;
        __wrap_fsm_common_msg_process();assert(count==1 && !snapshot().enrolled && !kernel_calls);tid=6;irq=0;goto failed;
    } else if(!strcmp(name,"reentrant-dispatch")) {
        mode=12;new_message(1);__wrap_fsm_common_msg_process();assert(snapshot().pending==1 && !kernel_calls);goto failed;
    } else if(!strcmp(name,"isr-query")) {
        irq=1;assert(ws63_native_crypto_messages_quiescent()==AUDIO_E_CONTEXT);irq=0;quiet(0);
    } else if(!strcmp(name,"allocator-mode-changed")) {
        mode=13;new_message(1);__wrap_fsm_common_msg_process();assert(snapshot().pending==1 && !kernel_calls);goto failed;
    } else if(!strcmp(name,"wrong-free-pool")) {
        mode=14;new_message(1);__wrap_fsm_common_msg_process();assert(snapshot().pending==1 && !kernel_calls);goto failed;
    } else if(!strcmp(name,"allocator-query-sticky")) {
        g_macro_cfg_flags=0x1000u;assert(ws63_native_crypto_messages_quiescent()==AUDIO_E_RESOURCE);
        g_macro_cfg_flags=0;goto failed;
    } else if(!strcmp(name,"debug-prefix")) {
        new_message(1);__wrap_fsm_common_msg_process();quiet(1);assert(kernel_calls==1);
    } else if(!strcmp(name,"queue-count-mismatch") || !strcmp(name,"queue-tail-mismatch") || !strcmp(name,"queue-cycle")) {
        void *p=new_message(0);
        if(!strcmp(name,"queue-count-mismatch"))++count;
        else if(!strcmp(name,"queue-tail-mismatch"))tail=NULL;
        else lookup(p)->next=p;
        assert(ws63_native_crypto_messages_quiescent()==AUDIO_E_RESOURCE);goto failed;
    } else assert(0);
    assert(!locks);return 0;
failed:
    assert(!locks && snapshot().faults && ws63_native_crypto_messages_quiescent()==AUDIO_E_RESOURCE);
    assert(snapshot().faults);return 0;
}
