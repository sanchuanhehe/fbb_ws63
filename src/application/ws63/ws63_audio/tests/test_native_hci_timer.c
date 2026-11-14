/* Actual adapter; fake kernel can deliver a captured token AFTER deletion and
 * reuse the same kernel address. No RF/Controller or native heap claim. */
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include "../platform/ws63_native_hci_timer.c"
static unsigned depth,irq,new_fail,start_fail,delete_fail,queue_inline,queue_reject;
static unsigned allocations,frees,removes,error_fail,pass_add,pass_del,pass_restart,pass_del_free;
static long tid=15;
static int hci_instance,gle_instance;
void *hci_fsminst=&hci_instance,*g_gle_fsminst=&gle_instance;
static uint8_t node_bytes[2][40];
static unsigned live[2]={1,1};static uint32_t serials[2]={1,2};static unsigned claim_node;
static struct { unsigned used;osTimerFunc_t fn;void *arg; } kernel_slots[8];
static struct { void *instance,*arg;ws63_hci_timer_event run,cleanup; } queue[32];
static unsigned queue_count;
#ifdef WS63_HCI_ENCRYPTION_TEST
#ifndef WS63_HCI_SECURITY_TEST_CLASS
#define WS63_HCI_SECURITY_TEST_CLASS WS63_HCI_SECURITY_START
#endif
#define MODEL_OPCODE ws63_hci_security_opcode(WS63_HCI_SECURITY_TEST_CLASS)
int ws63_native_sm_timer_add(void *i,uint32_t m,uint32_t e,ws63_hci_timer_event f,void *a,uint32_t v,void **out)
{(void)i;(void)m;(void)e;(void)f;(void)a;(void)v;(void)out;return 0;}
int ws63_native_sm_timer_restart(void *old,void *i,uint32_t m,uint32_t e,ws63_hci_timer_event f,void *a,uint32_t v,void **out)
{(void)old;return ws63_native_sm_timer_add(i,m,e,f,a,v,out);}
int ws63_native_sm_timer_delete(void *p,int *d) {(void)p;(void)d;return 0;}
int ws63_native_sm_timer_dispose(void **p) {(void)p;return 0;}
#else
#define MODEL_OPCODE 0x1807u
#endif
unsigned osal_irq_lock(void) { return depth++; }
void osal_irq_restore(unsigned k) { assert(depth==k+1);depth=k; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
uint32_t LOS_MS2Tick(uint32_t ms) { return ms/10; }
audio_result ws63_native_hci_owner_timer_claim(uint16_t op,void **node,uint32_t *s)
{
    assert(op==MODEL_OPCODE || op==0x1808 || op==0x409);
    if(!live[claim_node])return AUDIO_E_STATE;
    *node=node_bytes[claim_node];*s=serials[claim_node];return AUDIO_OK;
}
int ws63_native_hci_owner_timer_current(void *node,uint32_t s,uint16_t op)
{
    (void)op;
    for(unsigned i=0;i<2;++i)if(node==node_bytes[i])return live[i] && s==serials[i];
    return 0;
}
static void *payload(void)
{
    uint8_t *p=calloc(1,4);assert(p);p[2]=(uint8_t)MODEL_OPCODE;p[3]=(uint8_t)(MODEL_OPCODE>>8);++allocations;return p;
}
void btos_free(void *p) { assert(!depth && p);++frees;free(p); }
void gle_fsm_free_arg(void *i,uint32_t e,void *p) { (void)i;assert(e==221);btos_free(p); }
void gle_hci_command_rtx(void *i,uint32_t e,void *p) { (void)i;(void)e;(void)p;assert(0); }
void *gle_hci_command_error_new(void *node,uint32_t reason)
{ assert(!depth && reason==13 && (node==node_bytes[0] || node==node_bytes[1]));return error_fail?NULL:node; }
void gle_hci_command_remove(void *node,void *response,uint32_t n,uint32_t reason)
{
    assert(!depth && response==node && n==6 && reason==258);
    unsigned i=node==node_bytes[0]?0:1;assert(live[i] && node_bytes[i][8]==0xee);
    ++removes;live[i]=0;
    /* Real native removal calls timer_del before its command free. */
    for(unsigned j=0;j<TIMER_SLOTS;++j)if(timers[j].used && timers[j].node==node && timers[j].kernel) {
        void *p=__wrap_timer_del_lite(timers[j].kernel);assert(!p);break;
    }
}
osTimerId_t osTimerNew(osTimerFunc_t f,osTimerType_t mode,void *arg,const osTimerAttr_t *attr)
{
    assert(!depth && mode==osTimerOnce && !attr);
    if(new_fail)return NULL;
    for(unsigned i=0;i<8;++i)if(!kernel_slots[i].used) {
        kernel_slots[i].used=1;kernel_slots[i].fn=f;kernel_slots[i].arg=arg;return &kernel_slots[i];
    }
    return NULL;
}
osStatus_t osTimerStart(osTimerId_t id,uint32_t ticks)
{ assert(!depth && id && ticks==200);return start_fail?osErrorResource:osOK; }
osStatus_t osTimerDelete(osTimerId_t id)
{
    assert(!depth && id);
    if(delete_fail)return osErrorResource;
    for(unsigned i=0;i<8;++i)if(id==&kernel_slots[i]) { assert(kernel_slots[i].used);kernel_slots[i].used=0;return osOK; }
    assert(0);return osError;
}
static void dispatch(unsigned at,int cancel_it)
{
    assert(at<queue_count);ws63_hci_timer_event f=cancel_it?queue[at].cleanup:queue[at].run;
    void *i=queue[at].instance,*a=queue[at].arg;queue[at].run=NULL;
    assert(f);f(cancel_it?NULL:i,cancel_it?221:1,a);
}
void __real_fsm_event_func_external(void *i,ws63_hci_timer_event run,ws63_hci_timer_event cleanup,void *arg,uint32_t flag)
{
    assert(!depth && flag==1 && queue_count<32);unsigned at=queue_count++;
    queue[at].instance=i;queue[at].arg=arg;queue[at].run=run;queue[at].cleanup=cleanup;
    if(queue_inline)dispatch(at,queue_reject!=0);
}
void *__real_timer_add_lite(void *i,uint32_t ms,uint32_t e,ws63_hci_timer_event f,void *a,const char *n,uint32_t v)
{ (void)i;(void)ms;(void)e;(void)f;(void)a;(void)n;(void)v;++pass_add;return (void *)1; }
void *__real_timer_del_lite(void *p) { (void)p;++pass_del;return NULL; }
void __real_timer_del_free_lite(void **p) { assert(!depth && p);++pass_del_free;*p=NULL; }
void *__real_timer_restart_lite(void *p,void *i,uint32_t ms,uint32_t e,ws63_hci_timer_event f,void *a,const char *n,uint32_t v)
{ (void)p;(void)i;(void)ms;(void)e;(void)f;(void)a;(void)n;(void)v;++pass_restart;return (void *)1; }
static void *arm(void *p)
{ return __wrap_timer_add_lite(hci_fsminst,2000,1,gle_hci_command_rtx,p,"test",1); }
static void fire(unsigned at)
{ long old=tid;tid=2;kernel_slots[at].fn(kernel_slots[at].arg);tid=old; }
static void reset(void)
{
    assert(!depth);memset(timers,0,sizeof(timers));memset(&timer_stats,0,sizeof(timer_stats));token_serial=0;
    memset(kernel_slots,0,sizeof(kernel_slots));memset(queue,0,sizeof(queue));queue_count=0;
    allocations=frees=removes=new_fail=start_fail=delete_fail=queue_inline=queue_reject=error_fail=0;
    live[0]=live[1]=1;serials[0]=1;serials[1]=2;claim_node=irq=0;tid=15;
}
int main(void)
{
    reset();void *owned=arm(payload());assert(owned);
    void *captured=kernel_slots[0].arg;osTimerFunc_t captured_fn=kernel_slots[0].fn;
    __wrap_timer_del_free_lite(&owned);
    assert(!owned && allocations==frees && !timer_stats.pending && !pass_del_free);
#ifdef WS63_HCI_ENCRYPTION_TEST
    assert(timer_stats.security[WS63_HCI_SECURITY_TEST_CLASS].started==timer_stats.security[WS63_HCI_SECURITY_TEST_CLASS].finished && timer_stats.security[WS63_HCI_SECURITY_TEST_CLASS].started==1);
#endif
    owned=arm(payload());captured_fn(captured);
    assert(!queue_count && timer_stats.stale==1 && timer_stats.pending==1);
    __wrap_timer_del_free_lite(&owned);assert(!owned && allocations==frees);
    reset();owned=arm(payload());fire(0);
    __wrap_timer_del_free_lite(&owned);
    assert(!owned && allocations==frees && timer_stats.pending==1 && !removes);
    dispatch(0,0);assert(!timer_stats.pending && !removes);
    reset();owned=arm(payload());void *saved_handle=owned;delete_fail=1;
    __wrap_timer_del_free_lite(&owned);
    assert(owned==saved_handle && !frees && timer_stats.pending==1);
    delete_fail=0;__wrap_timer_del_free_lite(&owned);
    assert(!owned && allocations==frees && !timer_stats.pending);
    assert(ws63_native_hci_timer_quiescent()==AUDIO_E_RESOURCE);
    reset();owned=arm(payload());saved_handle=owned;tid=7;
    __wrap_timer_del_free_lite(&owned);tid=15;
    assert(owned==saved_handle && !frees && timer_stats.pending==1);
    __wrap_timer_del_free_lite(&owned);assert(!owned && allocations==frees);
    reset();owned=(void *)1;__wrap_timer_del_free_lite(&owned);
    assert(!owned && pass_del_free==1);
    reset();void *p=payload(),*h=arm(p);assert(h && ws63_native_hci_timer_quiescent()==AUDIO_E_BUSY);
    void *old_token=kernel_slots[0].arg;osTimerFunc_t old_fn=kernel_slots[0].fn;
    btos_free(__wrap_timer_del_lite(h));assert(ws63_native_hci_timer_quiescent()==AUDIO_OK);
    h=arm(payload());assert(h==&kernel_slots[0]);old_fn(old_token);assert(!queue_count && timer_stats.stale==1);
    fire(0);assert(queue_count==1 && !removes);dispatch(0,0);
    assert(removes==1 && allocations==frees && ws63_native_hci_timer_quiescent()==AUDIO_OK);
    reset();h=arm(payload());fire(0);btos_free(__wrap_timer_del_lite(h));
    assert(ws63_native_hci_timer_quiescent()==AUDIO_E_BUSY);++serials[0];
    void *fresh=arm(payload());dispatch(0,0);assert(!removes);
    btos_free(__wrap_timer_del_lite(fresh));assert(allocations==frees && ws63_native_hci_timer_quiescent()==AUDIO_OK);
    reset();h=arm(payload());fire(0);
    void *next=payload();void *newh=__wrap_timer_restart_lite(h,hci_fsminst,2000,1,gle_hci_command_rtx,next,"test",1);
    assert(newh && allocations==2 && frees==1);dispatch(0,0);assert(!removes);
    fire(0);dispatch(1,0);assert(removes==1 && allocations==frees && ws63_native_hci_timer_quiescent()==AUDIO_OK);
    reset();claim_node=0;void *first=arm(payload());claim_node=1;void *second=arm(payload());
    assert(first && second && first!=second);fire(1);dispatch(0,0);
    assert(live[0] && !live[1] && removes==1);fire(0);dispatch(1,0);
    assert(!live[0] && removes==2 && allocations==frees && !timer_stats.pending);
    for(unsigned failure=0;failure<2;++failure) {
        reset();new_fail=!failure;start_fail=failure;p=payload();assert(!arm(p));
        assert(ws63_native_hci_timer_fallback(g_gle_fsminst,gle_hci_command_rtx,gle_fsm_free_arg,p,1));
        assert(queue_count==1 && !removes);dispatch(0,0);
        assert(removes==1 && allocations==frees && ws63_native_hci_timer_quiescent()==AUDIO_OK);
    }
    reset();new_fail=1;p=payload();assert(!arm(p));
    assert(ws63_native_hci_timer_fallback(g_gle_fsminst,gle_hci_command_rtx,gle_fsm_free_arg,p,1));
    live[0]=0;++serials[0];dispatch(0,0);assert(!removes && allocations==frees);
    reset();queue_inline=queue_reject=1;h=arm(payload());fire(0);
    assert(!removes && allocations==frees && !timer_stats.pending && ws63_native_hci_timer_quiescent()==AUDIO_E_RESOURCE);
    reset();h=arm(payload());delete_fail=1;assert(!__wrap_timer_del_lite(h));
    assert(!frees && timer_stats.pending && ws63_native_hci_timer_quiescent()==AUDIO_E_RESOURCE);
    delete_fail=0;btos_free(__wrap_timer_del_lite(h));assert(!timer_stats.pending && allocations==frees);
    reset();error_fail=1;h=arm(payload());fire(0);dispatch(0,0);
    assert(!removes && live[0] && allocations==frees && ws63_native_hci_timer_quiescent()==AUDIO_E_RESOURCE);
    reset();h=arm(payload());fire(0);tid=7;dispatch(0,0);tid=15;
    assert(!removes && !frees && timer_stats.pending);btos_free(__wrap_timer_del_lite(h));
    /* simulated reset for quarantined queue metadata; never release by force in production */
    reset();h=arm(payload());p=payload();assert(!arm(p));
    assert(ws63_native_hci_timer_fallback(g_gle_fsminst,gle_hci_command_rtx,gle_fsm_free_arg,p,1));
    assert(timer_stats.pending==1 && !queue_count && !removes);
    btos_free(__wrap_timer_del_lite(h));assert(allocations==frees);
    reset();
    for(unsigned i=0;i<TIMER_SLOTS;++i) {
        ++serials[0];h=arm(payload());assert(h);fire(0);btos_free(__wrap_timer_del_lite(h));
    }
    ++serials[0];p=payload();assert(!arm(p));
    assert(ws63_native_hci_timer_fallback(g_gle_fsminst,gle_hci_command_rtx,gle_fsm_free_arg,p,1));
    for(unsigned i=0;i<TIMER_SLOTS;++i)dispatch(i,0);
    assert(!timer_stats.pending && !removes && allocations==frees && timer_stats.high==TIMER_SLOTS);
    assert(ws63_native_hci_timer_quiescent()==AUDIO_E_RESOURCE);
    reset();token_serial=TOKEN_MAX;p=payload();assert(!arm(p));
    assert(ws63_native_hci_timer_fallback(g_gle_fsminst,gle_hci_command_rtx,gle_fsm_free_arg,p,1));
    assert(allocations==frees && !queue_count && ws63_native_hci_timer_quiescent()==AUDIO_E_RESOURCE);
    reset();new_fail=queue_inline=1;p=payload();assert(!arm(p));
    assert(ws63_native_hci_timer_fallback(g_gle_fsminst,gle_hci_command_rtx,gle_fsm_free_arg,p,1));
    assert(removes==1 && allocations==frees && !timer_stats.pending);
#ifdef WS63_HCI_ENCRYPTION_TEST
    assert(timer_stats.security[WS63_HCI_SECURITY_TEST_CLASS].create_failed==1 && timer_stats.security[WS63_HCI_SECURITY_TEST_CLASS].finished==1 && timer_stats.security[WS63_HCI_SECURITY_TEST_CLASS].timeout==1);
#endif
    reset();char tiny=0;assert(__wrap_timer_add_lite(NULL,1,2,NULL,&tiny,"other",0)==(void *)1);
    assert(!ws63_native_hci_timer_fallback(NULL,NULL,NULL,&tiny,0));assert(pass_add);
    puts("owned HCI timer generation/cancel/fallback models PASS; not hardware");return 0;
}
