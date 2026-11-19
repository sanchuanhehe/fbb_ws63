/* Actual production shared metadata gate; native event/FSM/free are models.
 * Twelve-byte RV32 envelope is encoded explicitly, no host-pointer ABI guess. */
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#define WS63_AUDIO_NATIVE_TEST 1
#define WS63_AUDIO_HCI_EVENT_TEST 1
#include "../platform/ws63_native_security_queue.c"
#include "ws63_native_free.h"
static unsigned locks,irq,mode,queued_count,ran,disposed,envelopes,data_freed,forwards;
static long tid=10;
static int sm_instance,hci_instance;
static uint8_t records[2][92],parents[2][24];
static void *live_record,*live_parent;
static unsigned lookups;
void *g_gle_fsminst=&sm_instance,*hci_fsminst=&hci_instance;
void *gle_dm_secu_link_find_by_handle(uint16_t handle)
{assert(handle<32);++lookups;return live_record;}
void *gle_dm_secu_link_find_by_rmt_addr(const uint8_t *address)
{ assert(address);return NULL; }
void *ws63_security_pair_test_parent(const void *record)
{assert(record==records[0] || record==records[1]);return live_parent;}
typedef struct {void *i,*a;ws63_security_event run,drop;void *native_node;} queued;
static queued queue[64];
static struct {uint8_t *envelope,*data;} allocations[64];
const uint8_t *ws63_security_hci_test_bytes(uint32_t address)
{
    for(unsigned n=0;n<64;n++)if(address==0x1000u+n*32u) {assert(allocations[n].data);return allocations[n].data;}
    assert(0);return NULL;
}
static unsigned sm_payload[32];
static void *native_allocations[64];
static unsigned allocation_fail,hold_node_free,native_frees,inspect_free,wrong_binding,force_recycle;
static void *recycled_raw;
void *btos_new(uint32_t n)
{
    assert(!locks && !irq && n==24);
    if(allocation_fail)return NULL;
    void *p=recycled_raw?recycled_raw:malloc(n);recycled_raw=NULL;assert(p);
    for(unsigned j=0;j<64;j++)if(!native_allocations[j]) {native_allocations[j]=p;return p;}
    assert(0);return NULL;
}
void *__real__list_s_node_new(uint32_t n)
{void *p=btos_new(n+4);if(p)memset(p,0,n+4);return p?(uint8_t *)p+4:NULL;}
void __real_btos_free(void *p)
{
    assert(!locks && !irq);
    for(unsigned j=0;j<64;j++)if(native_allocations[j]==p) {
        if(inspect_free)assert(nodes.pending>0 && event_stats.pending>0 && ws63_native_security_queue_quiescent()!=AUDIO_OK);
        if(force_recycle) {assert(!recycled_raw);recycled_raw=p;}else free(p);
        native_allocations[j]=NULL;++native_frees;return;
    }
    assert(0);
}
unsigned osal_irq_lock(void) {return locks++;}
void osal_irq_restore(unsigned k) {assert(locks==k+1);locks=k;}
int osal_in_interrupt(void) {return (int)irq;}
long osal_get_current_tid(void) {return tid;}
static void put32(uint8_t *p,uint32_t v)
{for(unsigned n=0;n<4;n++)p[n]=(uint8_t)(v>>(n*8));}
static void *new_event(unsigned slot)
{
    assert(slot<64 && !allocations[slot].envelope && !allocations[slot].data);
    uint8_t *p=malloc(12),*d=malloc(17);assert(p && d);
    allocations[slot].envelope=p;allocations[slot].data=d;
    memset(d,0,17);d[0]=0x42;d[2]=13; /* audited non-selected event, opaque payload */
    put32(p,0x63000000u+slot);put32(p+4,0x1000u+slot*32u);put32(p+8,0x1000u+slot*32u+17u);
    return p;
}
static unsigned owner(void *arg)
{
    for(unsigned n=0;n<64;n++)if(allocations[n].envelope==arg)return n;
    assert(0);return 0;
}
void fsm_free(void *i,uint32_t e,void *a)
{
    (void)e;assert(!i && !irq && !locks);
    unsigned n=owner(a);free(a);allocations[n].envelope=NULL;++envelopes;
}
void gle_fsm_free_arg(void *i,uint32_t e,void *a)
{(void)e;assert(!i && !locks && !irq);if(a) {assert(!*(unsigned *)a);++*(unsigned *)a;}}
static void sm_consume(void *i,uint32_t e,void *a)
{assert(i==g_gle_fsminst && !irq && !locks);(void)e;if(a) {assert(!*(unsigned *)a);++*(unsigned *)a;}}
#define HANDLER(name) void name(void *i,uint32_t e,void *a) {sm_consume(i,e,a);}
HANDLER(gle_sm_pairing_start_core) HANDLER(gle_sm_pairing_remove_core)
HANDLER(gle_sm_pairing_remove_all_core) HANDLER(gle_sm_set_all_unpaired_core)
HANDLER(gle_sm_recover_key_core) HANDLER(gle_sm_cmd_enable_encryption)
HANDLER(gle_sm_cmd_encrypt_param_req_reply) HANDLER(gle_sm_cmd_encrypt_param_req_negative_reply)
HANDLER(gle_sm_cmd_read_support_crypto_algo) HANDLER(gle_sm_timer_rtx)
#undef HANDLER
void hci_tl_gle_recv_event_proc(void *i,uint32_t e,void *arg)
{
    assert(!locks && !irq && (i==hci_fsminst || !i));
    assert(ws63_native_security_queue_quiescent()!=AUDIO_OK);
    unsigned n=owner(arg);assert(allocations[n].data);
    if(i)++ran;else {++disposed;assert(e==1 || e==204 || e==221);}
    if(i && mode==3) {
        mode=0;assert(ws63_native_security_queue_post(g_gle_fsminst,gle_sm_pairing_start_core,gle_fsm_free_arg,&sm_payload[31],1));
    }
    free(allocations[n].data);allocations[n].data=NULL;++data_freed;
    free(arg);allocations[n].envelope=NULL;++envelopes;
}
void __real_fsm_event_func_external(void *i,ws63_security_event fn,ws63_security_event drop,void *arg,uint32_t flag)
{assert(!locks && flag==1 && queued_count<64);queue[queued_count++]=(queued){i,arg,fn,drop,NULL};}
static void post(unsigned);
void __real_fsm_event_func_internal(void *i,ws63_security_event fn,ws63_security_event drop,void *arg,uint32_t flag)
{
    assert(!locks);
    if(fn!=hci_event_execute) {++forwards;assert(arg==(void *)(uintptr_t)0xdead);return;}
    assert(flag==1 && queued_count<64);
    if(mode==6) {mode=0;long saved=tid;tid=20;post(1);tid=saved;}
    void *native_node=wrong_binding?__real__list_s_node_new(20):__wrap__list_s_node_new(20);assert(native_node);
    put32(native_node,(uint32_t)(uintptr_t)i);put32((uint8_t *)native_node+4,(uint32_t)(uintptr_t)arg);
    put32((uint8_t *)native_node+8,(uint32_t)(uintptr_t)fn);put32((uint8_t *)native_node+12,(uint32_t)(uintptr_t)drop);
    ((uint8_t *)native_node)[16]=(uint8_t)flag;
    queue[queued_count++]=(queued){i,arg,fn,drop,native_node};
    if(mode==1 || mode==2) {
        if(mode==1)fn(i,1,arg);else drop(NULL,221,arg);
        assert(event_stats.pending==1 && ws63_native_security_queue_quiescent()!=AUDIO_OK);
        __wrap_btos_free((uint8_t *)native_node-4);queue[queued_count-1].native_node=NULL;
    }
}
static void post(unsigned n)
{__wrap_fsm_event_func_internal(hci_fsminst,hci_tl_gle_recv_event_proc,fsm_free,new_event(n),1);}
static void dispatch(unsigned n,int cancel,uint32_t event)
{queued q=queue[n];if(cancel)q.drop(NULL,event,q.a);else q.run(q.i,event,q.a);
 if(q.native_node) {
    /* Native scheduler still owns this allocation AFTER original callback. */
    assert(event_stats.pending>0 && ws63_native_security_queue_quiescent()!=AUDIO_OK);
    if(!hold_node_free) {__wrap_btos_free((uint8_t *)q.native_node-4);queue[n].native_node=NULL;}
 }}
static void reset_model(void)
{
    /* Test-only cleanup of quarantined fixtures, not an operational reset API. */
    assert(!locks);
    for(unsigned n=0;n<64;n++) {free(allocations[n].envelope);free(allocations[n].data);}
    for(unsigned n=0;n<64;n++) {free(native_allocations[n]);native_allocations[n]=NULL;}
    free(recycled_raw);recycled_raw=NULL;force_recycle=0;
    memset(&nodes,0,sizeof(nodes));allocation_fail=hold_node_free=native_frees=wrong_binding=0;inspect_free=1;
    memset(allocations,0,sizeof(allocations));memset(tickets,0,sizeof(tickets));
    memset(&stats,0,sizeof(stats));memset(&event_stats,0,sizeof(event_stats));
    memset(sm_payload,0,sizeof(sm_payload));memset(queue,0,sizeof(queue));
    memset(records,0,sizeof(records));memset(parents,0,sizeof(parents));
    memset(pair_epochs,0,sizeof(pair_epochs));memset(pair_releasing,0,sizeof(pair_releasing));
    parents[0][18]=parents[1][18]=3;live_record=records[0];live_parent=parents[0];lookups=0;
    serial=irq=mode=queued_count=ran=disposed=envelopes=data_freed=forwards=0;tid=10;
    g_gle_fsminst=&sm_instance;hci_fsminst=&hci_instance;
}
static void *encryption_argument(unsigned slot)
{
    uint8_t *p=new_event(slot),*d=allocations[slot].data;
    d=realloc(d,8);assert(d);allocations[slot].data=d;
    d[0]=0x11;d[1]=0;d[2]=4;d[3]=0;d[4]=3;d[5]=0;d[6]=0;d[7]=1;
    put32(p+8,0x1000u+slot*32u+8u);
    return p;
}
static void encryption_event(unsigned slot)
{__wrap_fsm_event_func_internal(hci_fsminst,hci_tl_gle_recv_event_proc,fsm_free,encryption_argument(slot),1);}
static int encryption_context(const char *scenario)
{
    reset_model();
    if(!strcmp(scenario,"bad-length") || !strcmp(scenario,"short") || !strcmp(scenario,"bad-handle")) {
        void *arg=encryption_argument(0);
        if(!strcmp(scenario,"bad-length"))allocations[0].data[2]=3;
        if(!strcmp(scenario,"bad-handle"))allocations[0].data[4]=32;
        if(!strcmp(scenario,"short")) {
            allocations[0].data=realloc(allocations[0].data,2);assert(allocations[0].data);
            put32((uint8_t *)arg+8,0x1002);
        }
        __wrap_fsm_event_func_internal(hci_fsminst,hci_tl_gle_recv_event_proc,fsm_free,arg,1);
        assert(!queued_count && !ran && disposed==1 && !event_stats.pending && !nodes.pending);
        assert(!lookups && event_stats.rejected==1 && event_stats.failures==1 && data_freed==envelopes);
        reset_model();return 0;
    }
    if(!strcmp(scenario,"absent"))live_record=live_parent=NULL;
    if(!strcmp(scenario,"capture-overflow"))event_stats.handle_captured=UINT32_MAX;
    if(!strcmp(scenario,"during-release")) {
        ws63_security_pair_release lease;
        assert(ws63_native_security_link_release_begin(parents[0],&lease)==AUDIO_OK);
        encryption_event(0);
        assert(ws63_native_security_link_release_end(&lease)==AUDIO_OK);
    }else encryption_event(0);
    int stable=!strcmp(scenario,"stable") || !strcmp(scenario,"other-release");
    if(!strcmp(scenario,"record"))live_record=records[1];
    if(!strcmp(scenario,"parent"))live_parent=parents[1];
    if(!strcmp(scenario,"handle"))allocations[0].data[4]=4;
    if(!strcmp(scenario,"header"))allocations[0].data[0]=0x12;
    if(!strcmp(scenario,"parent-handle"))parents[0][18]=4;
    if(!strcmp(scenario,"check-overflow"))event_stats.handle_checked=UINT32_MAX;
    if(!strcmp(scenario,"aba") || !strcmp(scenario,"other-release") || !strcmp(scenario,"epoch-overflow")) {
        ws63_security_pair_release lease;uint8_t *parent=parents[0];
        if(!strcmp(scenario,"other-release")){parent=parents[1];parent[18]=4;}
        if(!strcmp(scenario,"epoch-overflow"))pair_epochs[3]=UINT32_MAX-1u;
        audio_result r=ws63_native_security_link_release_begin(parent,&lease);
        if(!strcmp(scenario,"epoch-overflow"))assert(r==AUDIO_E_RESOURCE);
        else {assert(r==AUDIO_OK);assert(ws63_native_security_link_release_end(&lease)==AUDIO_OK);}
    }
    if(queued_count)dispatch(0,!strcmp(scenario,"cancel"),1);
    assert(ran==(unsigned)stable && disposed==(unsigned)!stable);
    assert(!event_stats.pending && !nodes.pending && envelopes==1 && data_freed==1);
    if(!strcmp(scenario,"capture-overflow"))assert(!queued_count && event_stats.rejected==1 && event_stats.failures);
    else {
        assert(event_stats.handle_captured==1 && lookups>=1);
        if(strcmp(scenario,"check-overflow"))assert(event_stats.handle_checked==(unsigned)(strcmp(scenario,"cancel")!=0));
        assert(event_stats.handle_cancelled==(unsigned)(!stable && strcmp(scenario,"cancel")!=0));
    }
    printf("HCI encryption context %s: run=%u disposed=%u captured=%u checked=%u stale-context=%u; native FSM/record/free are fixtures\n",
        scenario,ran,disposed,event_stats.handle_captured,event_stats.handle_checked,event_stats.handle_cancelled);
    reset_model();return 0;
}
int main(int argc,char **argv)
{
    if(argc==2)return encryption_context(argv[1]);
    reset_model();post(0);
    assert(stats.pending==0 && event_stats.pending==1 && ws63_native_security_queue_quiescent()==AUDIO_E_BUSY);
    dispatch(0,0,1);assert(ran==1 && envelopes==data_freed && !event_stats.pending);
    assert(ws63_native_security_queue_quiescent()==AUDIO_OK);
    for(unsigned m=1;m<=2;m++) {reset_model();mode=m;post(0);assert(!event_stats.pending && envelopes==1 && data_freed==1);}
    reset_model();mode=1;
    for(unsigned n=0;n<1000;n++) {queued_count=0;post(0);}
    assert(event_stats.executed==1000 && !event_stats.pending && envelopes==data_freed && !event_stats.failures);
    for(unsigned event=0;event<3;event++) {
        reset_model();post(0);dispatch(0,1,event==0?204u:event==1?221u:1u);
        assert(!ran && disposed==1 && event_stats.cancelled==1 && !event_stats.pending && envelopes==data_freed);
    }
    reset_model();post(0);mode=3;dispatch(0,0,1);assert(stats.pending==1 && !event_stats.pending);
    dispatch(1,0,1);assert(sm_payload[31]==1 && ws63_native_security_queue_quiescent()==AUDIO_OK);
    reset_model();post(0);queued old=queue[0];dispatch(0,0,1);post(0);
    old.run(old.i,1,old.a);assert(ran==1 && event_stats.pending==1 && event_stats.stale==1);
    dispatch(1,1,221);assert(disposed==1 && envelopes==data_freed && !event_stats.pending);
    assert(ws63_native_security_queue_quiescent()==AUDIO_E_RESOURCE);
    reset_model();
    for(unsigned n=0;n<10;n++) {
        assert(ws63_native_security_queue_post(g_gle_fsminst,gle_sm_pairing_start_core,gle_fsm_free_arg,&sm_payload[n],1));post(n);
    }
    assert(stats.pending==10 && event_stats.pending==10);post(20);
    assert(queued_count==20 && disposed==1 && event_stats.rejected==1);
    for(unsigned n=0;n<20;n++)dispatch(n,1,204);
    assert(!stats.pending && !event_stats.pending && envelopes==11 && data_freed==11);
    reset_model();serial=TOKEN_MAX;post(0);assert(event_stats.rejected==1 && disposed==1 && !queued_count && !event_stats.pending);
    for(unsigned bad=0;bad<8;bad++) {
        reset_model();void *a=bad==3?NULL:new_event(0);irq=bad==0;
        if(bad==4)put32((uint8_t *)a+4,0);
        if(bad==5)put32((uint8_t *)a+8,1);
        if(bad==6)put32((uint8_t *)a+8,0x11000u);
        __wrap_fsm_event_func_internal(bad==1?NULL:hci_fsminst,hci_tl_gle_recv_event_proc,bad==2?gle_fsm_free_arg:fsm_free,a,bad==7?0u:1u);
        irq=0;assert(event_stats.failures==1 && event_stats.pending==1 && !queued_count && !envelopes);
        assert(ws63_native_security_queue_quiescent()==AUDIO_E_RESOURCE);
    }
    reset_model();post(0);dispatch(0,0,1);post(1);tid=20;dispatch(1,0,1);
    assert(ran==1 && event_stats.pending==1 && event_stats.failures==2 && nodes.faults==1);tid=10;
    assert(ws63_native_security_queue_quiescent()==AUDIO_E_RESOURCE);
    reset_model();post(0);irq=1;dispatch(0,0,1);irq=0;
    assert(!ran && event_stats.pending==1 && event_stats.failures==2 && nodes.faults==1);
    reset_model();post(0);queue[0].run(NULL,1,queue[0].a);assert(!ran && event_stats.pending==1 && event_stats.failures==1);
    reset_model();post(0);hci_fsminst=&sm_instance;dispatch(0,0,1);
    assert(!ran && event_stats.pending==1 && event_stats.failures==2 && nodes.faults==1);
    reset_model();post(0);tid=20;assert(ws63_native_security_queue_post(g_gle_fsminst,gle_sm_pairing_start_core,gle_fsm_free_arg,&sm_payload[0],1));
    tid=30;dispatch(0,0,1);dispatch(1,0,1);
    assert(event_stats.producer_tid==10 && event_stats.consumer_tid==stats.consumer_tid && stats.consumer_tid==30);
    reset_model();__wrap_fsm_event_func_internal(hci_fsminst,gle_sm_pairing_start_core,NULL,(void *)(uintptr_t)0xdead,0);
    assert(forwards==1 && !event_stats.pending && !event_stats.submitted);
    reset_model();
    /* Baseline fsm_free alone demonstrably leaves the nested modeled payload. */
    void *a=new_event(0);fsm_free(NULL,204,a);assert(envelopes==1 && !data_freed && allocations[0].data);
    reset_model();hold_node_free=1;post(0);dispatch(0,0,1);
    assert(event_stats.pending==1 && nodes.pending==1 && !nodes.freed && ws63_native_security_queue_quiescent()==AUDIO_E_BUSY);
    __wrap_btos_free((uint8_t *)queue[0].native_node-4);
    assert(!event_stats.pending && !nodes.pending && nodes.allocated==nodes.issued && nodes.issued==nodes.freed && native_frees==1);
    reset_model();allocation_fail=1;post(0);
    assert(!queued_count && !event_stats.submitted && event_stats.rejected==1 && event_stats.failures==1 && disposed==1);
    assert(nodes.allocation_failed==1 && !nodes.pending && !event_stats.pending && !native_frees);
    reset_model();post(0);void *raw=(uint8_t *)queue[0].native_node-4;
    __wrap_btos_free(raw);assert(!native_frees && nodes.faults==1 && nodes.pending==1);
    dispatch(0,0,1);assert(native_frees==1 && !nodes.pending && ws63_native_security_queue_quiescent()==AUDIO_E_RESOURCE);
    reset_model();hold_node_free=1;post(0);dispatch(0,1,204);raw=(uint8_t *)queue[0].native_node-4;
    uint32_t token=0;assert(ws63_native_security_node_free_begin(raw,&token)==1);
    __real_btos_free(raw);assert(event_stats.pending==1 && nodes.pending==1);
    ws63_native_security_node_free_end(token);assert(!event_stats.pending && !nodes.pending);
    post(0);ws63_native_security_node_free_end(token);assert(nodes.faults==1 && event_stats.pending==1);
    reset_model();post(0);hold_node_free=1;dispatch(0,0,1);((uint8_t *)queue[0].native_node)[16]=0;
    __wrap_btos_free((uint8_t *)queue[0].native_node-4);assert(!native_frees && nodes.faults==1 && nodes.pending==1);
    reset_model();wrong_binding=1;post(0);assert(nodes.faults==1 && event_stats.pending==1 && nodes.pending==1);
    dispatch(0,0,1);assert(event_stats.pending==1 && nodes.pending==1); /* unknown native binding never becomes a success */
    reset_model();mode=6;post(0);assert(queued_count==2 && nodes.allocated==2 && nodes.issued==2 && nodes.high==2);
    tid=30;dispatch(0,0,1);dispatch(1,0,1);assert(nodes.freed==2 && !nodes.pending && event_stats.producer_tid==-1 && ws63_native_security_queue_quiescent()==AUDIO_OK);
    reset_model();inspect_free=0;void *other=__wrap__list_s_node_new(20);assert(other && !nodes.allocated);
    __wrap_btos_free((uint8_t *)other-4);assert(native_frees==1 && !nodes.faults);
    reset_model();hold_node_free=1;post(0);dispatch(0,0,1);
    raw=(uint8_t *)queue[0].native_node-4;uint32_t old_token=0,new_token=0;
    assert(ws63_native_security_node_free_begin(raw,&old_token)==1);
    force_recycle=1;__real_btos_free(raw);force_recycle=0; /* native free returned, old metadata not resumed */
    tid=20;post(0);assert(queue[1].native_node==queue[0].native_node && nodes.pending==2);
    dispatch(1,1,204);assert(ws63_native_security_node_free_begin(raw,&new_token)==1 && new_token!=old_token);
    __real_btos_free(raw);ws63_native_security_node_free_end(new_token);
    assert(nodes.pending==1 && event_stats.pending==1);
    ws63_native_security_node_free_end(old_token);tid=10;
    assert(!nodes.pending && !event_stats.pending && nodes.freed==2 && !nodes.faults && !event_stats.failures);
    assert(ws63_native_security_queue_quiescent()==AUDIO_OK);
    reset_model();hold_node_free=1;post(0);dispatch(0,0,1);
    raw=(uint8_t *)queue[0].native_node-4;old_token=0;
    assert(ws63_native_security_node_free_begin(raw,&old_token)==1);
    force_recycle=1;__real_btos_free(raw);force_recycle=0;
    tid=20;other=btos_new(24);assert(other==raw);__wrap_btos_free(other);
    assert(nodes.pending==1 && event_stats.pending==1 && !nodes.faults && !event_stats.failures);
    ws63_native_security_node_free_end(old_token);tid=10;
    assert(!nodes.pending && !event_stats.pending && nodes.freed==1 && native_frees==2 && ws63_native_security_queue_quiescent()==AUDIO_OK);
    reset_model();ws63_native_security_queue_stats out;ws63_native_hci_event_get_stats(&out);
    assert(!memcmp(&out,&event_stats,sizeof(out)) && !locks);
    puts("actual shared20 HCI event gate: run/cancel nested ownership, reentry, late tokens, bounds MODEL; no Controller fence");return 0;
}
