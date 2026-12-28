/* Host ABI model: deliberately not RF interoperability evidence. */
#include "ws63_native_ssap.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>

static unsigned irq_depth, in_irq, alloc_fail, allocations, frees, sends, delegates, resumes;
static unsigned methods, completions, faults, close_in_fault;
static long tid=7;
static uint64_t clock_us;
static int native_status, connected=1;
static uint8_t link_bytes[40], borrowed[300], envelope[10], sent[256], completed[256];
static uint16_t sent_length, completed_length;
static audio_result completed_result, fault_result;
static uint32_t generation;
static unsigned defer_response;
static unsigned fail_allocation_call,allocation_calls;
static void *encoded[16];
typedef void (*native_event_fn)(void *,uint32_t,void *);
static struct { native_event_fn run,cancel;void *instance,*arg; } native_queue[8];
static unsigned native_count,native_hold,native_calls,native_sync_cancel;
static unsigned native_close_in_callback,prebind_reentrant;
static unsigned tm_calls,tm_fallback,tm_core_active,tm_scenario;
static uint8_t tm_node_bytes[2];
static void *tm_node=tm_node_bytes;
static audio_ssap_ops app;
static uint8_t watched[6]={2,0x63,0,0,0,2};
void *g_gle_fsminst=(void *)(uintptr_t)0x1200;
static audio_ssap_response_token response_token;
void *g_ssap_item_list[2];
void *cs_find_tl_by_addr(uint8_t protocol,const uint8_t *address)
{ assert(protocol==1 && address); return connected?link_bytes:NULL; }
void *cs_find_item_by_handle(void *head,uint16_t handle)
{ assert(!head); (void)handle; return NULL; }
static unsigned deletions, expect_cancel_before_delete;
static uint8_t info_task[32], normalized_info[6];
static unsigned info_requests, info_responses, info_failures, error_replies;
static void put16(uint8_t *p,unsigned v) { p[0]=(uint8_t)v; p[1]=(uint8_t)(v>>8); }
static unsigned get16(const uint8_t *p) { return p[0]+256u*p[1]; }
unsigned int osal_irq_lock(void) { return irq_depth++; }
void osal_irq_restore(unsigned int key) { assert(irq_depth==key+1); irq_depth=key; }
int osal_in_interrupt(void) { return (int)in_irq; }
long osal_get_current_tid(void) { return tid; }
uint64_t uapi_tcxo_get_us(void) { return clock_us; }
void native_ssapc_exchange_info_task_send(void *a,void *b) { (void)a; (void)b; }
void *ws63_ssap_test_pointer(uint32_t p)
{
    if(p==321) return info_task;
    if(p==222) return (void *)(uintptr_t)native_ssapc_exchange_info_task_send;
    if(p==0) return NULL;
    if(p>=1000 && p<1016) { assert(encoded[p-1000]);return encoded[p-1000]; }
    assert(p==123); return borrowed;
}
uint32_t ws63_ssap_test_address(void *p)
{
    for(unsigned i=0;i<16;++i)if(!encoded[i]) { encoded[i]=p;return 1000+i; }
    assert(0);return 0;
}
void btos_free(void *p)
{
    assert(p && !irq_depth && !in_irq);
    for(unsigned i=0;i<16;++i)if(encoded[i]==p)encoded[i]=NULL;
    ++frees;free(p);
}
void ssap_recv_data_ind_cbk(void *instance,uint32_t event,void *msg)
{
    assert(instance==g_gle_fsminst && event==1 && !irq_depth && !in_irq && tid==7);
    assert(!tm_core_active); /* derived consumer only after TM core returned */
    uint8_t *m=msg;
    uint32_t address=(uint32_t)m[6]|((uint32_t)m[7]<<8)|((uint32_t)m[8]<<16)|((uint32_t)m[9]<<24);
    uint8_t *buffer=ws63_ssap_test_pointer(address);
    assert(get16(m)==7 && get16(buffer+2)==16 && buffer[20]!=0xcc);
    if(prebind_reentrant) {
        assert(ws63_native_ssap_bind(7,generation,251,1,&app)==AUDIO_E_BUSY);
        assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_E_BUSY);
    }
    if(native_close_in_callback) {
        assert(ws63_native_ssap_close(7)==AUDIO_OK);
        assert(ws63_native_ssap_poll()==AUDIO_OK);connected=0;
        assert(ws63_native_ssap_detach(7)==AUDIO_E_BUSY);
    }
    ++native_calls;btos_free(buffer);btos_free(msg);
}
void *gle_dm_trans_find_lcid_node_by_lcid(uint16_t lcid)
{ assert(!in_irq && tid==7);return connected && lcid==7?tm_node:NULL; }
static uint8_t *tm_buffer(void *msg)
{
    const uint8_t *m=msg;
    return ws63_ssap_test_pointer((uint32_t)m[6]|((uint32_t)m[7]<<8)|((uint32_t)m[8]<<16)|((uint32_t)m[9]<<24));
}
void gle_tm_data_recv_core(void *instance,uint32_t event,void *msg)
{
    assert(instance==g_gle_fsminst && event==1 && !irq_depth && !in_irq && tid==7);
    uint8_t *m=msg,*buffer=tm_buffer(msg);
    assert(get16(m)==7 && get16(buffer+2)==12 && get16(buffer+16)==10);
    assert(ws63_native_ssap_bind(7,generation,251,1,&app)==AUDIO_E_BUSY);
    ++tm_calls;++tm_core_active;put16(buffer+2,16);put16(m+2,10);
    unsigned prior=native_calls;
    __wrap_ssap_recv_tm_data_cbk(7,msg); /* borrowed; the original TM frees both */
    assert(native_calls==prior); /* even a synchronous FSM cannot consume yet */
    assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_E_BUSY);
    if(tm_scenario==1)__wrap_ssap_recv_tm_data_cbk(7,msg); /* forbidden duplicate */
    if(tm_scenario==2)__wrap_gle_ssap_delete_tl_link_by_addr(watched,6,17);
    if(tm_scenario==3)native_sync_cancel=1; /* next post cancels synchronously */
    btos_free(buffer);btos_free(msg);--tm_core_active;
}
void native_gle_tm_data_recv(void *msg)
{ ++tm_fallback;btos_free(tm_buffer(msg));btos_free(msg); }
void fsm_event_func_external(void *instance,native_event_fn run,native_event_fn cancel,void *arg,uint32_t flag)
{
    assert(!irq_depth && !in_irq && flag==1);++delegates;
    if(native_sync_cancel) { cancel(NULL,221,arg);return; }
    if(!native_hold) { run(instance,flag,arg);return; }
    assert(native_count<8);
    native_queue[native_count].run=run;native_queue[native_count].cancel=cancel;
    native_queue[native_count].instance=instance;native_queue[native_count++].arg=arg;
}
static void drain_one(int cancel)
{
    assert(native_count);
    native_event_fn run=cancel?native_queue[0].cancel:native_queue[0].run;
    void *instance=native_queue[0].instance,*arg=native_queue[0].arg;
    --native_count;memmove(native_queue,native_queue+1,native_count*sizeof(native_queue[0]));
    run(cancel?NULL:instance,cancel?221u:1u,arg);
}
static void drain_native(int cancel) { while(native_count)drain_one(cancel); }
static void original_info(void *link,const uint8_t *p,uint32_t n)
{
    assert(link==link_bytes && !irq_depth && !in_irq);
    assert(p && n==6 && p[1]==3); memcpy(normalized_info,p,6);
    unsigned mtu=get16(p+2),current=get16(link_bytes+28);
    put16(link_bytes+28,mtu<current?mtu:current);
}
void __real_ssapc_exchange_info_rsp_handle(void *link,const uint8_t *p,uint32_t n)
{
    if(!p) { assert(n==0); ++info_failures; return; }
    ++info_responses; original_info(link,p,n);
}
void __real_ssaps_exchange_info_req_handle(void *link,const uint8_t *p,uint32_t n)
{ ++info_requests; original_info(link,p,n); }
void cs_pdu_error_rsp(void *link,uint8_t op,uint16_t handle,uint8_t error)
{ assert(link==link_bytes && op==2 && handle==0 && error==1); ++error_replies; }
void *cs_tl_find_by_lcid(uint8_t protocol,uint16_t lcid)
{ assert(protocol==1); return connected && lcid==7?link_bytes:NULL; }
void native_cs_task_send(void *link) { assert(!irq_depth && !in_irq); assert(link); ++resumes; }
void __real_gle_ssap_delete_tl_link_by_addr(const uint8_t *address,uint32_t length,uint32_t reason)
{
    assert(address && length==6 && reason==17 && !irq_depth && !in_irq);
    if (expect_cancel_before_delete) {
        assert(completions==expect_cancel_before_delete && completed_result==AUDIO_E_CANCELLED);
        unsigned before=resumes;
        cs_task_send(link_bytes); /* native cs_tl_done drains queued requests */
        assert(resumes==before); /* no new request while native object is freed */
    }
    ++deletions; connected=0;
}
void __real_ssap_recv_tm_data_cbk(uint32_t type,void *msg)
{ assert(!irq_depth); assert(type==7 && msg==envelope); ++delegates; }
void *btos_new(uint32_t n)
{ assert(!irq_depth && !in_irq); ++allocation_calls;
  if (alloc_fail || allocation_calls==fail_allocation_call) return NULL;
  ++allocations; return malloc(n); }
static int native_send(void *buffer,void *link)
{
    uint8_t *p=buffer; assert(link==link_bytes && !irq_depth && !in_irq);
    assert(get16(p+2)==16 && p[8]==1 && get16(p)>=16);
    sent_length=(uint16_t)(get16(p)-16); assert(sent_length<=sizeof(sent));
    memcpy(sent,p+20,sent_length); ++sends; ++frees; free(buffer); return native_status;
}
typedef int (*send_fn)(void *,void *);
send_fn cs_protocol_send_pdu_cbk_get(uint8_t protocol) { assert(protocol==1); return native_send; }
static void callback_context(void) { assert(!irq_depth && !in_irq && tid==7); }
static uint8_t access_method(void *u,uint16_t handle)
{ (void)u; callback_context(); return handle==0x1234?0:1; }
static uint8_t method(void *u,uint16_t handle,int cmd,const uint8_t *p,uint16_t n,uint8_t *out,uint16_t *len)
{
    (void)u; callback_context(); assert(handle==0x1234 && cmd==0 && n==1 && p[0]==0x5a);
    assert(*len>=1); out[0]=0xa5; *len=1; ++methods;
    if(defer_response) {
        assert(ws63_native_ssap_defer(7,&response_token)==AUDIO_OK);
        assert(ws63_native_ssap_respond(7,response_token,0,out,1)==AUDIO_E_CONTEXT);
    }
    return 0;
}
static void complete(void *u,uint32_t gen,uint16_t handle,audio_result r,uint8_t error,const uint8_t *p,uint16_t n)
{
    (void)u; callback_context(); assert(gen==generation && handle==0x1234 && error==0);
    completed_result=r; completed_length=n; if(n) memcpy(completed,p,n); ++completions;
    assert(ws63_native_ssap_poll()==AUDIO_E_CONTEXT);
}
static void fault(void *u,audio_result r)
{
    (void)u; callback_context(); fault_result=r; ++faults;
    assert(ws63_native_ssap_poll()==AUDIO_E_CONTEXT);
    if(close_in_fault) assert(ws63_native_ssap_close(7)==AUDIO_OK);
}
static audio_ssap_ops app={NULL,NULL,NULL,access_method,method,complete,fault};
static void bind_next(void)
{
    connected=1; memset(link_bytes,0,sizeof(link_bytes)); put16(link_bytes+22,7);
    link_bytes[26]=1; link_bytes[30]=2; put16(link_bytes+28,251); ++generation;
    assert(ws63_native_ssap_bind(7,generation,251,1,&app)==AUDIO_OK);
}
static void teardown(void)
{
    assert(ws63_native_ssap_quiescent(7,generation)==AUDIO_E_BUSY);
    assert(ws63_native_ssap_quiescent(7,generation+1)==AUDIO_E_STALE);
    assert(ws63_native_ssap_close(7)==AUDIO_OK);
    assert(ws63_native_ssap_poll()==AUDIO_OK);
    assert(ws63_native_ssap_detach(7)==AUDIO_E_BUSY); /* native TL still alive */
    connected=0; assert(ws63_native_ssap_detach(7)==AUDIO_OK);
    assert(ws63_native_ssap_quiescent(7,generation)==AUDIO_OK);
    connected=1;assert(ws63_native_ssap_quiescent(7,generation)==AUDIO_E_BUSY);connected=0;
    in_irq=1;assert(ws63_native_ssap_quiescent(7,generation)==AUDIO_E_CONTEXT);in_irq=0;
}
static void ingress(const uint8_t *p,unsigned n)
{
    memset(envelope,0,sizeof(envelope)); put16(envelope,7); envelope[6]=123;
    put16(borrowed,n+16); put16(borrowed+2,16); memcpy(borrowed+20,p,n);
    __wrap_ssap_recv_tm_data_cbk(7,envelope);
    /* Borrowed memory can disappear immediately. The component has no refs. */
    memset(borrowed,0xcc,sizeof(borrowed));
}
static unsigned typed_callbacks;
static unsigned event_callbacks;
static void received_event(void *user,uint32_t gen,uint16_t handle,const uint8_t *p,uint16_t n)
{
    (void)user;callback_context();assert(gen==generation && handle==18 && n==4);
    const uint8_t expected[]={3,2,1,2};assert(!memcmp(p,expected,4));++event_callbacks;
    assert(ws63_native_ssap_notify(7,18,p,n)==AUDIO_E_CONTEXT);
}
static void typed_found(void *user,uint32_t gen,uint8_t type,audio_result result,uint8_t error,const audio_ssap_member *members,uint8_t count)
{
    (void)user;callback_context();assert(gen==generation && type==4 && result==AUDIO_OK && !error && count==1);
    assert(members[0].handle==17 && members[0].uuid==0x1017 && members[0].category==3);++typed_callbacks;
}
static void watch_start(void)
{
    connected=0;++generation;
    assert(ws63_native_ssap_watch_peer(watched,generation)==AUDIO_OK);
    assert(ws63_native_ssap_watch_peer(watched,generation)==AUDIO_OK);
    memset(link_bytes,0,sizeof(link_bytes));memcpy(link_bytes+16,watched,6);
    put16(link_bytes+22,7);link_bytes[26]=1;link_bytes[30]=2;put16(link_bytes+28,251);connected=1;
}
static void prebind_lifetime(void)
{
    const uint8_t info[]={2,3};
    native_hold=1;generation=1000;unsigned prior=native_calls;
    connected=1;assert(ws63_native_ssap_watch_peer(watched,generation)==AUDIO_E_BUSY);
    connected=0;in_irq=1;assert(ws63_native_ssap_watch_peer(watched,generation)==AUDIO_E_CONTEXT);in_irq=0;
    watch_start();ingress(info,sizeof(info));assert(native_count==1 && native_calls==prior);
    assert(ws63_native_ssap_bind(7,generation,251,1,&app)==AUDIO_E_BUSY);
    assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_E_BUSY);
    assert(ws63_native_ssap_watch_quiescent(watched,generation)==AUDIO_E_BUSY);
    assert(ws63_native_ssap_watch_quiescent(watched,generation+1)==AUDIO_E_STALE);
    assert(ws63_native_ssap_watch_status(watched,generation+1)==AUDIO_E_STALE);
    tid=8;assert(ws63_native_ssap_watch_status(watched,generation)==AUDIO_E_CONTEXT);tid=7;
    prebind_reentrant=1;drain_native(0);prebind_reentrant=0;
    assert(native_calls==prior+1 && allocations==frees);
    assert(ws63_native_ssap_bind(7,generation,251,1,&app)==AUDIO_OK);
    ingress(info,sizeof(info));prior=native_calls;
    __wrap_gle_ssap_delete_tl_link_by_addr(watched,6,17);
    assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_E_BUSY);
    drain_native(0);assert(native_calls==prior);
    assert(ws63_native_ssap_poll()==AUDIO_OK);
    assert(ws63_native_ssap_watch_quiescent(watched,generation)==AUDIO_OK);
    assert(ws63_native_ssap_watch_quiescent(watched,generation)==AUDIO_OK); /* read-only */
    tid=8;assert(ws63_native_ssap_watch_quiescent(watched,generation)==AUDIO_E_CONTEXT);tid=7;
    assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_OK);
    assert(ws63_native_ssap_watch_quiescent(watched,generation)==AUDIO_E_STALE);
    assert(ws63_native_ssap_watch_peer(watched,generation)==AUDIO_E_STALE);

    /* Never attach an early queued PDU to a new TL at the exact same address. */
    watch_start();ingress(info,sizeof(info));prior=native_calls;
    __wrap_gle_ssap_delete_tl_link_by_addr(watched,6,17);
    assert(ws63_native_ssap_quiescent(7,generation)==AUDIO_E_BUSY);
    assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_E_BUSY);
    connected=1;assert(ws63_native_ssap_bind(7,generation+1,251,1,&app)==AUDIO_E_STALE);
    drain_native(0);assert(native_calls==prior && allocations==frees);
    connected=0;assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_OK);
    watch_start();ingress(info,sizeof(info));drain_native(0);assert(native_calls==prior+1);
    __wrap_gle_ssap_delete_tl_link_by_addr(watched,6,17);
    assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_OK);

    /* A retired early queue and a failed connection with no TL are distinct
     * from allocation/overflow/cancel; all preserve bounded ownership. */
    for(unsigned scenario=0;scenario<5;scenario++) {
        watch_start();prior=native_calls;
        if(scenario==0)fail_allocation_call=allocation_calls+1;
        if(scenario==1)fail_allocation_call=allocation_calls+2;
        if(scenario==2)native_sync_cancel=1;
        unsigned count=scenario==3?AUDIO_SSAP_QUEUE+1:1;
        if(scenario==4)tid=8;
        for(unsigned i=0;i<count;i++)ingress(info,sizeof(info));
        tid=7;native_sync_cancel=0;fail_allocation_call=0;
        audio_result expected=scenario<2?AUDIO_E_NO_CREDIT:scenario==2?AUDIO_E_CANCELLED:
            scenario==3?AUDIO_E_QUEUE_FULL:AUDIO_E_CONTEXT;
        assert(ws63_native_ssap_watch_status(watched,generation)==expected);
        drain_native(0);assert(native_calls==prior && allocations==frees);
        __wrap_gle_ssap_delete_tl_link_by_addr(watched,6,17);
        assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_OK);
    }
    watch_start();in_irq=1;ingress(info,sizeof(info));in_irq=0;
    assert(ws63_native_ssap_watch_status(watched,generation)==AUDIO_E_CONTEXT && allocations==frees);
    __wrap_gle_ssap_delete_tl_link_by_addr(watched,6,17);
    assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_OK);
    ++generation;assert(ws63_native_ssap_watch_peer(watched,generation)==AUDIO_OK);
    /* A failed discovery with no TL can be quiet while the reservation
     * is still live. A read-only check cannot transfer or retire ownership. */
    assert(ws63_native_ssap_watch_quiescent(watched,generation)==AUDIO_OK);
    assert(ws63_native_ssap_watch_status(watched,generation)==AUDIO_OK);
    assert(ws63_native_ssap_watch_peer(watched,generation+1)==AUDIO_E_STALE);
    assert(ws63_native_ssap_watch_peer(watched,generation)==AUDIO_OK); /* same owner only */
    assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_OK); /* no native connection */
    assert(ws63_native_ssap_watch_status(watched,generation)==AUDIO_E_STALE);
    assert(ws63_native_ssap_watch_peer(watched,generation)==AUDIO_E_STALE); /* watermark */
    uint8_t second[6]={2,0x63,0,0,0,3},third[6]={2,0x63,0,0,0,4};++generation;
    assert(ws63_native_ssap_watch_peer(watched,generation)==AUDIO_OK);
    tid=8;assert(ws63_native_ssap_watch_peer(second,generation)==AUDIO_E_CONTEXT);tid=7;
    assert(ws63_native_ssap_watch_peer(second,generation)==AUDIO_OK);
    assert(ws63_native_ssap_watch_peer(third,generation)==AUDIO_E_RESOURCE);
    assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_OK);
    assert(ws63_native_ssap_watch_retire(second,generation)==AUDIO_OK);
    unsigned before=delegates;ingress(info,sizeof(info));assert(delegates==before+1); /* unowned remains native */
    ws63_native_ssap_stats totals;ws63_native_ssap_get_stats(&totals);
    assert(totals.prebind_queued==totals.prebind_delivered+totals.prebind_discarded);
    assert(totals.prebind_delivered==2 && totals.prebind_discarded==6 && !native_count && allocations==frees);
}
static void *owned_tm(void)
{
    uint8_t *m=btos_new(10),*buffer=btos_new(22);assert(m && buffer);
    memset(m,0,10);memset(buffer,0,22);put16(m,7);
    put16(buffer,18);put16(buffer+2,12);put16(buffer+16,10);put16(buffer+18,2);
    buffer[20]=2;buffer[21]=3;
    uint32_t address=ws63_ssap_test_address(buffer);
    for(unsigned i=0;i<4;++i)m[6+i]=(uint8_t)(address>>(8u*i));
    return m;
}
static void tm_lifetime(void)
{
    native_hold=1;
    watch_start();unsigned before=native_calls;
    void *message=owned_tm();unsigned allocated=allocations;
    gle_tm_data_recv(message);
    assert(allocations==allocated && native_count==1); /* no payload duplication */
    assert(ws63_native_ssap_bind(7,generation,251,1,&app)==AUDIO_E_BUSY);
    drain_one(0);assert(tm_calls==1 && native_count==1 && native_calls==before);
    assert(ws63_native_ssap_bind(7,generation,251,1,&app)==AUDIO_E_BUSY);
    drain_native(0);assert(native_calls==before+1 && allocations==frees);
    __wrap_gle_ssap_delete_tl_link_by_addr(watched,6,17);
    assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_OK);

    /* Held upstream TM queue, same-address TL/node reuse, and node-only reuse. */
    for(unsigned scenario=0;scenario<2;++scenario) {
        watch_start();gle_tm_data_recv(owned_tm());before=tm_calls;
        if(!scenario) {
            __wrap_gle_ssap_delete_tl_link_by_addr(watched,6,17);
            assert(ws63_native_ssap_quiescent(7,generation)==AUDIO_E_BUSY);
            assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_E_BUSY);
            connected=1;
        } else tm_node=tm_node_bytes+1;
        drain_native(0);assert(tm_calls==before && allocations==frees);
        if(scenario)assert(ws63_native_ssap_watch_status(watched,generation)==AUDIO_E_STALE);
        tm_node=tm_node_bytes;
        if(scenario)__wrap_gle_ssap_delete_tl_link_by_addr(watched,6,17);
        connected=0;assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_OK);
    }
    for(unsigned scenario=0;scenario<4;++scenario) {
        watch_start();before=tm_calls;
        if(scenario==0)native_sync_cancel=1;
        unsigned count=scenario==2?AUDIO_SSAP_QUEUE+1:1;
        if(scenario==3)tid=8;
        for(unsigned i=0;i<count;++i)gle_tm_data_recv(owned_tm());
        tid=7;native_sync_cancel=0;
        if(scenario==1)drain_native(1);else drain_native(0);
        assert(tm_calls==before && allocations==frees);
        assert(ws63_native_ssap_watch_status(watched,generation)==(scenario<2?AUDIO_E_CANCELLED:
            scenario==2?AUDIO_E_QUEUE_FULL:AUDIO_E_CONTEXT));
        __wrap_gle_ssap_delete_tl_link_by_addr(watched,6,17);
        assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_OK);
    }
    /* Successful new generation after cancellations; direct unowned fallback. */
    watch_start();gle_tm_data_recv(owned_tm());drain_native(0);assert(tm_calls==2);
    __wrap_gle_ssap_delete_tl_link_by_addr(watched,6,17);
    assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_OK);
    for(unsigned late=0;late<2;++late) {
        watch_start();assert(ws63_native_ssap_bind(7,generation,251,1,&app)==AUDIO_OK);
        before=tm_calls;gle_tm_data_recv(owned_tm());
        if(late)__wrap_gle_ssap_delete_tl_link_by_addr(watched,6,17);
        drain_native(0);assert(tm_calls==before+(late?0u:1u));
        if(!late)__wrap_gle_ssap_delete_tl_link_by_addr(watched,6,17);
        assert(ws63_native_ssap_poll()==AUDIO_OK);
        assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_OK && allocations==frees);
    }
    gle_tm_data_recv(owned_tm());assert(tm_fallback==1 && allocations==frees);
    ws63_native_ssap_stats totals;ws63_native_ssap_get_stats(&totals);
    assert(totals.tm_queued==totals.tm_delivered+totals.tm_discarded);
    assert(totals.tm_delivered==3 && totals.tm_cancelled==2 && totals.tm_rejected==2 && totals.tm_slot_full==1);
    /* Impossible native context is latched; no Host lookup/free/app in ISR. */
    message=owned_tm();in_irq=1;gle_tm_data_recv(message);in_irq=0;
    assert(!native_count && ws63_native_ssap_quiescent(7,generation)==AUDIO_E_CONTEXT);
    assert(ws63_native_ssap_poll()==AUDIO_E_CONTEXT && allocations==frees);
}
static int four_slot_tm_handoff(void)
{
    native_hold=1;watch_start();
    for(unsigned i=0;i<AUDIO_SSAP_QUEUE;++i)gle_tm_data_recv(owned_tm());
    assert(native_count==AUDIO_SSAP_QUEUE && allocations-frees==2*AUDIO_SSAP_QUEUE);
    drain_one(0);ws63_native_ssap_stats s;ws63_native_ssap_get_stats(&s);
    assert(ws63_native_ssap_watch_status(watched,generation)==AUDIO_OK);
    assert(!s.queue_overflow && !s.tm_rejected && s.tm_delivered==1 && s.native_queued==1 && s.tm_handoffs==1);
    assert(s.native_pending_high==AUDIO_SSAP_QUEUE+1 && native_count==AUDIO_SSAP_QUEUE);
    assert(!s.indication_slot_full && !s.tm_slot_full && !s.core_rx_full);
    drain_native(0);assert(native_calls==AUDIO_SSAP_QUEUE && allocations==frees);
    ws63_native_ssap_get_stats(&s);
    assert(s.tm_queued==s.tm_delivered && s.native_queued==s.native_delivered && s.tm_handoffs==AUDIO_SSAP_QUEUE);
    __wrap_gle_ssap_delete_tl_link_by_addr(watched,6,17);
    assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_OK);
    puts("actual adapter four-slot TM handoff PASS; original native consumer/allocator/FSM modeled, no hardware claim");return 0;
}
static int tm_handoff_edges(void)
{
    for(unsigned scenario=0;scenario<6;++scenario) {
        watch_start();native_hold=scenario?1u:0u;tm_scenario=scenario<=3?scenario:0;
        unsigned before=native_calls,prior_handoffs,prior_invalid;
        ws63_native_ssap_stats s;ws63_native_ssap_get_stats(&s);prior_handoffs=s.tm_handoffs;prior_invalid=s.tm_handoff_rejected;
        gle_tm_data_recv(owned_tm());
        if(scenario>=4)fail_allocation_call=allocation_calls+(scenario-3u);
        if(scenario)drain_one(0);
        fail_allocation_call=0;native_sync_cancel=0;
        if(scenario)drain_native(0);
        assert(native_calls==before+(scenario?0u:1u) && allocations==frees && !native_count && !tm_core_active);
        ws63_native_ssap_get_stats(&s);
        assert(s.tm_handoffs==prior_handoffs+(scenario<4?1u:0u));
        assert(s.tm_handoff_rejected==prior_invalid+(scenario==1?1u:0u));
        if(scenario==1)assert(ws63_native_ssap_watch_status(watched,generation)==AUDIO_E_DATA);
        if(scenario>=4)assert(ws63_native_ssap_watch_status(watched,generation)==AUDIO_E_NO_CREDIT);
        if(scenario!=2)__wrap_gle_ssap_delete_tl_link_by_addr(watched,6,17);
        assert(ws63_native_ssap_watch_retire(watched,generation)==AUDIO_OK);
    }
    puts("actual adapter handoff allocation/duplicate/delete/synchronous completion-cancel edges PASS; no hardware claim");return 0;
}
int main(int argc,char **argv)
{
    if(argc==2 && !strcmp(argv[1],"four-slot-tm-handoff"))return four_slot_tm_handoff();
    if(argc==2 && !strcmp(argv[1],"tm-handoff-edges"))return tm_handoff_edges();
    assert(argc==1);
    const uint8_t request[]={0x13,3,0x34,0x12,0x5a}, response[]={0x14,3,0xa5}, other[]={2,3};
    bind_next(); assert(ws63_native_ssap_bind(7,2,251,1,&app)==AUDIO_E_BUSY);
    /* Existing native request/queued task blocks a new local method request. */
    link_bytes[4]=1; assert(ws63_native_ssap_call(7,0x1234,0,NULL,0)==AUDIO_E_BUSY); link_bytes[4]=0;
    link_bytes[8]=1; assert(ws63_native_ssap_call(7,0x1234,0,NULL,0)==AUDIO_E_BUSY); link_bytes[8]=0;
    link_bytes[31]=1; assert(ws63_native_ssap_call(7,0x1234,0,NULL,0)==AUDIO_E_BUSY); link_bytes[31]=0;
    assert(ws63_native_ssap_call(7,0x1234,0,request+4,1)==AUDIO_OK);
    cs_task_send(link_bytes); assert(resumes==0);
    alloc_fail=1; assert(ws63_native_ssap_poll()==AUDIO_OK); assert(!sends && !faults);
    alloc_fail=0; assert(ws63_native_ssap_poll()==AUDIO_OK);
    assert(sends==1 && sent_length==sizeof(request) && !memcmp(sent,request,sizeof(request)));
    ingress(response,sizeof(response)); assert(!completions);
    assert(ws63_native_ssap_poll()==AUDIO_OK);
    assert(completions==1 && completed_result==AUDIO_OK && completed_length==1 && completed[0]==0xa5 && resumes==1);
    ingress(other,sizeof(other)); assert(delegates==1);
    ingress(request,sizeof(request)); assert(!methods);
    assert(ws63_native_ssap_poll()==AUDIO_OK); assert(methods==1);
    assert(sent_length==sizeof(response) && !memcmp(sent,response,sizeof(response)));
    assert(ws63_native_ssap_local_idle(7,generation)==AUDIO_OK);
    tid=8; assert(ws63_native_ssap_call(7,0x1234,0,NULL,0)==AUDIO_E_CONTEXT);
    assert(ws63_native_ssap_poll()==AUDIO_E_CONTEXT); tid=7;
    /* Pending copied RX is dropped during close, without late application calls. */
    ingress(request,sizeof(request)); teardown(); assert(methods==1);
    assert(ws63_native_ssap_bind(7,generation,251,1,&app)==AUDIO_E_STATE);
    connected=1; assert(ws63_native_ssap_bind(7,generation,251,1,&app)==AUDIO_E_ARGUMENT);
    bind_next(); assert(ws63_native_ssap_call(7,0x1234,0,NULL,0)==AUDIO_OK);
    for(unsigned i=0;i<AUDIO_SSAP_QUEUE+1;++i) ingress(request,sizeof(request));
    assert(!faults); assert(ws63_native_ssap_poll()==AUDIO_E_STATE);
    assert(faults==1 && fault_result==AUDIO_E_QUEUE_FULL && completions==2 && completed_result==AUDIO_E_QUEUE_FULL && methods==1);
    cs_task_send(link_bytes); assert(resumes==1); teardown();
    bind_next(); close_in_fault=1;
    in_irq=1; ingress(request,sizeof(request)); assert(faults==1); in_irq=0;
    assert(ws63_native_ssap_poll()==AUDIO_E_STATE); assert(faults==2 && fault_result==AUDIO_E_CONTEXT);
    teardown(); close_in_fault=0;
    bind_next(); native_status=5;
    assert(ws63_native_ssap_call(7,0x1234,0,NULL,0)==AUDIO_OK);
    assert(ws63_native_ssap_poll()==AUDIO_E_STATE);
    unsigned old_sends=sends; assert(ws63_native_ssap_poll()==AUDIO_E_STATE && sends==old_sends);
    assert(completed_result==AUDIO_E_DATA && faults==3 && allocations==frees); teardown(); native_status=0;
    bind_next(); assert(ws63_native_ssap_call(7,0x1234,0,NULL,0)==AUDIO_OK);
    connected=0; assert(ws63_native_ssap_poll()==AUDIO_OK);
    assert(completed_result==AUDIO_E_CANCELLED); assert(ws63_native_ssap_detach(7)==AUDIO_OK);
    bind_next(); put16(envelope,7); envelope[6]=123; put16(borrowed,16); put16(borrowed+2,16);
    __wrap_ssap_recv_tm_data_cbk(7,envelope); assert(faults==3);
    assert(ws63_native_ssap_poll()==AUDIO_E_STATE && faults==4 && fault_result==AUDIO_E_DATA); teardown();
    put16(envelope,99); __wrap_ssap_recv_tm_data_cbk(7,envelope); assert(delegates==2);
    bind_next();
    assert(ws63_native_ssap_call(7,0x1234,0,NULL,0)==AUDIO_OK);
    ingress(request,sizeof(request));
    uint8_t peer[6]={0}; unsigned before_methods=methods;
    expect_cancel_before_delete=completions+1;
    __wrap_gle_ssap_delete_tl_link_by_addr(peer,6,17);
    assert(deletions==1 && !connected && methods==before_methods);
    assert(ws63_native_ssap_detach(7)==AUDIO_E_STATE); /* hook already detached */
    /* Same native address and LCID, fresh generation: no inherited RX/callback. */
    bind_next(); assert(ws63_native_ssap_poll()==AUDIO_OK && methods==before_methods);
    teardown(); expect_cancel_before_delete=0;
    __wrap_gle_ssap_delete_tl_link_by_addr(peer,6,17); assert(deletions==2);
    ws63_native_ssap_stats stats; ws63_native_ssap_get_stats(&stats);
    assert(stats.core_rx_full==1 && stats.queue_overflow==1 && stats.native_resumed==1 && stats.send_failed==1 && stats.stale==2);
    assert(stats.native_disconnect==1 && stats.detach_failed==0);
    connected=1; put16(link_bytes+28,1000);
    const uint8_t bad_mtu[]={2,3,250,0,1,1};
    __wrap_ssaps_exchange_info_req_handle(link_bytes,bad_mtu,sizeof(bad_mtu));
    assert(error_replies==1 && get16(link_bytes+28)==1000 && info_requests==0);
    const uint8_t mtu_only[]={2,1,0,2}; /*512, no version field*/
    __wrap_ssaps_exchange_info_req_handle(link_bytes,mtu_only,sizeof(mtu_only));
    const uint8_t normalized_mtu[]={2,3,0,2,0,0};
    assert(info_requests==1 && !memcmp(normalized_info,normalized_mtu,6) && get16(link_bytes+28)==512);
    const uint8_t version_only[]={2,2,1,2};
    __wrap_ssaps_exchange_info_req_handle(link_bytes,version_only,sizeof(version_only));
    assert(info_requests==2 && get16(normalized_info+2)==512 && get16(normalized_info+4)==0x0201);
    const uint8_t ext_only[]={2,4,0x0c,7,0,0};
    __wrap_ssaps_exchange_info_req_handle(link_bytes,ext_only,sizeof(ext_only));
    assert(info_requests==3 && normalized_info[1]==3 && get16(normalized_info+4)==0);
    __wrap_ssaps_exchange_info_req_handle(link_bytes,ext_only,sizeof(ext_only)-1);
    assert(error_replies==2 && info_requests==3);
    const uint8_t response_info[]={3,3,0,2,1,1};
    __wrap_ssapc_exchange_info_rsp_handle(link_bytes,response_info,sizeof(response_info));
    assert(!info_responses); /* no pending native task */
    put16(link_bytes+8,321); put16(info_task+24,222);
    __wrap_ssapc_exchange_info_rsp_handle(link_bytes,response_info,sizeof(response_info));
    assert(!info_responses); /* queued but not sent */
    link_bytes[31]=1; put16(info_task+24,0);
    __wrap_ssapc_exchange_info_rsp_handle(link_bytes,response_info,sizeof(response_info));
    assert(!info_responses); /* different request */
    put16(info_task+24,222);
    const uint8_t bad_rsp[]={3,3,250,0,1,1};
    __wrap_ssapc_exchange_info_rsp_handle(link_bytes,bad_rsp,sizeof(bad_rsp));
    assert(info_failures==1 && get16(link_bytes+28)==512);
    __wrap_ssapc_exchange_info_rsp_handle(link_bytes,response_info,sizeof(response_info));
    assert(info_responses==1 && !memcmp(normalized_info,response_info,6));
    put16(link_bytes+28,1000);
    const uint8_t large_peer[]={3,1,0xff,0xff};
    __wrap_ssapc_exchange_info_rsp_handle(link_bytes,large_peer,sizeof(large_peer));
    assert(info_responses==2 && get16(link_bytes+28)==1000 && get16(normalized_info+2)==1500);
    ws63_native_ssap_get_stats(&stats);
    assert(stats.info_unsolicited==3 && stats.info_rejected==3 && stats.info_validated==5);
    connected=0; bind_next();
    tid=8; __wrap_gle_ssap_delete_tl_link_by_addr(peer,6,17); tid=7;
    assert(connected && deletions==2); /* retain referenced native object */
    assert(ws63_native_ssap_poll()==AUDIO_E_STATE && fault_result==AUDIO_E_CONTEXT);
    __wrap_gle_ssap_delete_tl_link_by_addr(peer,6,17);
    assert(!connected && deletions==3);
    ws63_native_ssap_get_stats(&stats); assert(stats.detach_failed==1);
    connected=0;bind_next();
    const audio_ssap_member typed[]={{17,0x1017,3},{18,0x1018,4}};
    assert(ws63_native_ssap_catalog(7,typed,2,typed_found,NULL)==AUDIO_OK);
    link_bytes[4]=1;assert(ws63_native_ssap_discover(7,4,16,18)==AUDIO_E_BUSY);link_bytes[4]=0;
    tid=8;assert(ws63_native_ssap_discover(7,4,16,18)==AUDIO_E_CONTEXT);tid=7;
    assert(ws63_native_ssap_discover(7,4,16,18)==AUDIO_OK);
    unsigned prior=resumes;cs_task_send(link_bytes);assert(resumes==prior);
    assert(ws63_native_ssap_poll()==AUDIO_OK);
    const uint8_t typed_req[]={4,4,16,0,18,0},typed_rsp[]={5,3,17,0,0x17,0x10,0,0,0,0,0};
    assert(sent_length==6 && !memcmp(sent,typed_req,6));
    ingress(typed_rsp,sizeof(typed_rsp));assert(!typed_callbacks);
    assert(ws63_native_ssap_poll()==AUDIO_OK && typed_callbacks==1 && resumes==prior+1);
    prior=delegates;ingress(typed_rsp,sizeof(typed_rsp));assert(delegates==prior+1);
    ingress(typed_req,sizeof(typed_req));assert(ws63_native_ssap_poll()==AUDIO_OK);
    assert(sent_length==sizeof(typed_rsp) && !memcmp(sent,typed_rsp,sizeof(typed_rsp)));
    /* Real wrapper path: one consumer, copied borrowed buffer, task callback;
     * ordinary property notifications and indication/ACK still delegate. */
    const uint16_t event_handle=18;
    assert(ws63_native_ssap_events(7,&event_handle,1,received_event,NULL)==AUDIO_OK);
    const uint8_t event_pdu[]={15,7,18,0,4,0,3,2,1,2};
    prior=delegates;ingress(event_pdu,sizeof(event_pdu));
    assert(delegates==prior && !event_callbacks);
    assert(ws63_native_ssap_poll()==AUDIO_OK && event_callbacks==1);
    const uint8_t property_ntf[]={15,3,18,0,0,0},event_ind[]={16,7,18,0,0,0},event_ack[]={17,7,1};
    ingress(property_ntf,sizeof(property_ntf));ingress(event_ind,sizeof(event_ind));ingress(event_ack,sizeof(event_ack));
    assert(delegates==prior+3);
    link_bytes[4]=1; /* notifications are independent of request/response */
    assert(ws63_native_ssap_notify(7,18,event_pdu+6,4)==AUDIO_OK);
    assert(ws63_native_ssap_poll()==AUDIO_OK && sent_length==sizeof(event_pdu) && !memcmp(sent,event_pdu,sizeof(event_pdu)));
    link_bytes[4]=0;
    tid=8;assert(ws63_native_ssap_notify(7,18,event_pdu+6,4)==AUDIO_E_CONTEXT);tid=7;
    ingress(event_pdu,sizeof(event_pdu));teardown();assert(event_callbacks==1);
    bind_next();prior=delegates;ingress(event_pdu,sizeof(event_pdu));assert(delegates==prior+1);
    teardown();
    bind_next();defer_response=1;prior=sends;
    assert(ws63_native_ssap_local_idle(7,generation)==AUDIO_OK);
    assert(ws63_native_ssap_quiescent(7,generation)==AUDIO_E_BUSY); /* different contract */
    assert(ws63_native_ssap_local_idle(7,generation+1)==AUDIO_E_STALE);
    tid=8;assert(ws63_native_ssap_local_idle(7,generation)==AUDIO_E_CONTEXT);tid=7;
    in_irq=1;assert(ws63_native_ssap_local_idle(7,generation)==AUDIO_E_CONTEXT);in_irq=0;
    link_bytes[4]=1;assert(ws63_native_ssap_local_idle(7,generation)==AUDIO_E_BUSY);link_bytes[4]=0;
    link_bytes[8]=1;assert(ws63_native_ssap_local_idle(7,generation)==AUDIO_E_BUSY);link_bytes[8]=0;
    link_bytes[31]=1;assert(ws63_native_ssap_local_idle(7,generation)==AUDIO_E_BUSY);link_bytes[31]=0;
    assert(ws63_native_ssap_defer(7,&response_token)==AUDIO_E_CONTEXT);
    ingress(request,sizeof(request));assert(ws63_native_ssap_poll()==AUDIO_OK && sends==prior);
    assert(response_token.generation==generation);
    assert(ws63_native_ssap_local_idle(7,generation)==AUDIO_E_BUSY);
    uint8_t payload=0xa5;
    tid=8;assert(ws63_native_ssap_respond(7,response_token,0,&payload,1)==AUDIO_E_CONTEXT);tid=7;
    in_irq=1;assert(ws63_native_ssap_respond(7,response_token,0,&payload,1)==AUDIO_E_CONTEXT);in_irq=0;
    audio_ssap_response_token old=response_token;old.generation--;
    assert(ws63_native_ssap_respond(7,old,0,&payload,1)==AUDIO_E_STALE);
    assert(ws63_native_ssap_respond(7,response_token,0,&payload,1)==AUDIO_OK);payload=0;
    assert(ws63_native_ssap_local_idle(7,generation)==AUDIO_E_BUSY); /* respond only enqueued */
    alloc_fail=1;assert(ws63_native_ssap_poll()==AUDIO_OK && sends==prior);
    assert(ws63_native_ssap_local_idle(7,generation)==AUDIO_E_BUSY);alloc_fail=0;
    assert(ws63_native_ssap_poll()==AUDIO_OK && sends==prior+1);
    assert(sent_length==sizeof(response) && !memcmp(sent,response,sizeof(response)));
    assert(ws63_native_ssap_local_idle(7,generation)==AUDIO_OK);
    assert(ws63_native_ssap_respond(7,response_token,0,NULL,0)==AUDIO_E_STALE);
    ingress(request,sizeof(request));assert(ws63_native_ssap_poll()==AUDIO_OK);
    old=response_token;connected=0;
    assert(ws63_native_ssap_respond(7,old,0,NULL,0)==AUDIO_E_STALE);
    assert(ws63_native_ssap_poll()==AUDIO_OK && ws63_native_ssap_detach(7)==AUDIO_OK);
    bind_next();assert(ws63_native_ssap_respond(7,old,0,NULL,0)==AUDIO_E_STALE);
    defer_response=0;teardown();
    /* A legacy response remains in the native FSM after link deletion. Even
     * allocator/LCID reuse must not turn it into a callback on a new session. */
    bind_next();native_hold=1;prior=native_calls;
    ingress(other,sizeof(other));assert(native_count==1 && native_calls==prior);
    assert(ws63_native_ssap_close(7)==AUDIO_OK && ws63_native_ssap_poll()==AUDIO_OK);
    connected=0;assert(ws63_native_ssap_detach(7)==AUDIO_E_BUSY);
    assert(ws63_native_ssap_quiescent(7,generation)==AUDIO_E_BUSY);
    connected=1; /* deliberately reuse the exact same TL address */
    assert(ws63_native_ssap_bind(7,generation+1,251,1,&app)==AUDIO_E_BUSY);
    drain_native(0);assert(native_calls==prior && allocations==frees);
    connected=0;assert(ws63_native_ssap_detach(7)==AUDIO_OK);
    assert(ws63_native_ssap_quiescent(7,generation)==AUDIO_OK);
    bind_next();ingress(other,sizeof(other));drain_native(0);assert(native_calls==prior+1);teardown();
    bind_next();ingress(other,sizeof(other));prior=native_calls;
    __wrap_gle_ssap_delete_tl_link_by_addr(peer,6,17);
    assert(ws63_native_ssap_quiescent(7,generation)==AUDIO_E_BUSY);
    assert(ws63_native_ssap_poll()==AUDIO_OK);
    assert(ws63_native_ssap_quiescent(7,generation)==AUDIO_E_BUSY);
    drain_native(0);assert(native_calls==prior);
    assert(ws63_native_ssap_poll()==AUDIO_OK); /* deferred detach, after real drain */
    assert(ws63_native_ssap_quiescent(7,generation)==AUDIO_OK);
    bind_next();ingress(other,sizeof(other));native_close_in_callback=1;drain_native(0);
    native_close_in_callback=0;assert(ws63_native_ssap_detach(7)==AUDIO_OK);
    /* Cancellation owns both native allocations, including immediate cancel
     * before enqueue returns. It never runs the protocol/application handler. */
    bind_next();ingress(other,sizeof(other));drain_native(1);
    assert(ws63_native_ssap_poll()==AUDIO_E_STATE && fault_result==AUDIO_E_CANCELLED);teardown();
    bind_next();native_sync_cancel=1;ingress(other,sizeof(other));native_sync_cancel=0;
    assert(ws63_native_ssap_poll()==AUDIO_E_STATE && fault_result==AUDIO_E_CANCELLED);teardown();
    bind_next();prior=native_calls;
    for(unsigned i=0;i<AUDIO_SSAP_QUEUE+1;++i)ingress(other,sizeof(other));
    assert(native_count==AUDIO_SSAP_QUEUE && native_calls==prior);
    assert(ws63_native_ssap_poll()==AUDIO_E_STATE && fault_result==AUDIO_E_QUEUE_FULL);
    drain_native(0);assert(native_calls==prior);teardown();
    for(unsigned nth=1;nth<=2;++nth) {
        bind_next();fail_allocation_call=allocation_calls+nth;ingress(other,sizeof(other));
        fail_allocation_call=0;
        assert(ws63_native_ssap_poll()==AUDIO_E_STATE && fault_result==AUDIO_E_NO_CREDIT);
        assert(native_count==0 && allocations==frees);teardown();
    }
    ws63_native_ssap_get_stats(&stats);
    assert(stats.native_queued==stats.native_delivered+stats.native_discarded);
    assert(stats.native_cancelled==2 && stats.native_alloc_failed==2);
    prebind_lifetime();
    tm_lifetime();
    assert(allocations==frees && irq_depth==0); puts("native SSAP ABI/ownership model passed; no hardware claim");
    return 0;
}
