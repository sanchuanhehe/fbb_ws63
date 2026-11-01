#include "audio_ssap.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct fixture fixture;
struct fixture {
    audio_ssap s; fixture *peer;
    unsigned task, calls, commands, completions, faults, sends, busy, close_in_method;
    unsigned discoveries;uint8_t found_type,found_count;audio_ssap_member found[AUDIO_SSAP_MEMBERS];
    uint16_t last_length, received_length, completed_handle;
    uint8_t last[AUDIO_SSAP_MTU], received[AUDIO_SSAP_MESSAGE], denied, peer_error;
    audio_result result;
    unsigned defer_method;
    audio_ssap_response_token token;
};
static int in_task(void *u) { return ((fixture *)u)->task!=0; }
static audio_result send_packet(void *u,const uint8_t *p,uint16_t n)
{
    fixture *f=u; assert(f->task && n<=sizeof(f->last));
    if (f->busy) return AUDIO_E_NO_CREDIT;
    memcpy(f->last,p,n); f->last_length=n; ++f->sends;
    return f->peer?audio_ssap_receive(&f->peer->s,f->peer->s.generation,p,n):AUDIO_OK;
}
static uint8_t access_method(void *u,uint16_t handle)
{
    fixture *f=u; assert(f->task);
    return f->denied?f->denied:(handle==0x1234?0:4);
}
static uint8_t method(void *u,uint16_t handle,int command,const uint8_t *p,uint16_t n,uint8_t *reply,uint16_t *length)
{
    fixture *f=u; assert(f->task && handle==0x1234 && *length>=n);
    assert(audio_ssap_poll(&f->s,f->s.now_ms)==AUDIO_E_CONTEXT);
    ++f->calls; f->commands+=(unsigned)command;
    if (f->close_in_method) assert(audio_ssap_close(&f->s)==AUDIO_OK);
    if(f->defer_method) {
        if(command)assert(audio_ssap_defer(&f->s,&f->token)==AUDIO_E_STATE);
        else {
            if(f->defer_method==3) {
                assert(audio_ssap_defer(&f->s,&f->token)==AUDIO_E_RESOURCE);return 12;
            }
            assert(audio_ssap_defer(&f->s,&f->token)==AUDIO_OK);
            assert(audio_ssap_defer(&f->s,&f->token)==AUDIO_E_BUSY);
            assert(audio_ssap_respond(&f->s,f->token,0,NULL,0)==AUDIO_E_CONTEXT);
            *length=UINT16_MAX; /* deferred response never uses callback scratch */
            return f->defer_method==2?12:0;
        }
    }
    for (unsigned i=0;i<n;++i) reply[i]=(uint8_t)(p[i]^0x5a);
    *length=n; return 0;
}
static void completed(void *u,uint32_t gen,uint16_t handle,audio_result r,uint8_t error,const uint8_t *p,uint16_t n)
{
    fixture *f=u; assert(f->task && gen==f->s.generation);
    ++f->completions; f->completed_handle=handle; f->result=r; f->peer_error=error; f->received_length=n;
    if (n) memcpy(f->received,p,n);
}
static void faulted(void *u,audio_result r) { fixture *f=u; assert(f->task && r!=AUDIO_OK); ++f->faults; }
static void init(fixture *f,uint16_t mtu,int fragment)
{
    memset(f,0,sizeof(*f)); f->task=1;
    audio_ssap_ops o={f,in_task,send_packet,access_method,method,completed,faulted};
    assert(audio_ssap_init(&f->s,&o)==AUDIO_OK);
    assert(audio_ssap_open(&f->s,1,mtu,fragment,0)==AUDIO_OK);
}
static void rx(fixture *f,const uint8_t *p,uint16_t n) { assert(audio_ssap_receive(&f->s,1,p,n)==AUDIO_OK); }
static void poll(fixture *f,uint64_t now) { assert(audio_ssap_poll(&f->s,now)==AUDIO_OK); }
static void test_wire_and_deferred_callbacks(void)
{
    fixture a,b; init(&a,32,1); init(&b,32,1); a.peer=&b; b.peer=&a;
    uint8_t data[]={0x10,0x20};
    assert(audio_ssap_call(&a.s,0x1234,0,data,2,0)==AUDIO_OK); data[0]=0xff;
    assert(audio_ssap_call(&a.s,0x1234,0,NULL,0,0)==AUDIO_E_BUSY);
    poll(&a,0);
    const uint8_t req[]={0x13,3,0x34,0x12,0x10,0x20};
    assert(a.last_length==sizeof(req) && !memcmp(a.last,req,sizeof(req)) && !b.calls);
    poll(&b,0);
    const uint8_t rsp[]={0x14,3,0x4a,0x7a};
    assert(b.last_length==sizeof(rsp) && !memcmp(b.last,rsp,sizeof(rsp)) && b.calls==1 && !a.completions);
    poll(&a,0); assert(a.completions==1 && a.result==AUDIO_OK && a.completed_handle==0x1234);
    rx(&a,rsp,sizeof(rsp)); poll(&a,1); assert(a.completions==1); /* unsolicited duplicate */
}
static void test_bidirectional_fragmentation(void)
{
    fixture a,b; init(&a,17,1); init(&b,17,1); a.peer=&b; b.peer=&a;
    uint8_t data[AUDIO_SSAP_MESSAGE];
    for (unsigned i=0;i<sizeof(data);++i) data[i]=(uint8_t)(i*73u+17u);
    assert(audio_ssap_call(&a.s,0x1234,0,data,sizeof(data),0)==AUDIO_OK);
    assert(audio_ssap_call(&b.s,0x1234,0,data,sizeof(data),0)==AUDIO_OK);
    for (unsigned i=0;i<200;++i) { poll(&a,i); poll(&b,i); }
    assert(a.calls==1 && b.calls==1 && a.completions==1 && b.completions==1);
    assert(a.received_length==sizeof(data) && b.received_length==sizeof(data));
    for (unsigned i=0;i<sizeof(data);++i) assert(a.received[i]==(uint8_t)(data[i]^0x5a) && b.received[i]==a.received[i]);
    assert(!a.s.tx_count && !a.s.rx_count && !b.s.tx_count && !b.s.rx_count);
}
static void test_errors_commands_and_backpressure(void)
{
    fixture f; init(&f,16,0);
    const uint8_t invalid[]={0x13,3,0,0}; rx(&f,invalid,4); poll(&f,0);
    const uint8_t expected[]={1,0,0x13,0,0,4};
    assert(f.last_length==6 && !memcmp(f.last,expected,6) && !f.calls);
    const uint8_t req[]={0x13,3,0x34,0x12,1};
    for (unsigned code=8;code<=10;++code) {
        f.denied=(uint8_t)code; rx(&f,req,sizeof(req)); poll(&f,code);
        assert(f.last[5]==code && !f.calls);
    }
    const uint8_t cmd[]={0x12,3,0x34,0x12,1}; unsigned sends=f.sends;
    rx(&f,cmd,sizeof(cmd)); poll(&f,11); assert(f.sends==sends && !f.calls);
    f.denied=0; rx(&f,cmd,sizeof(cmd)); poll(&f,12); assert(f.sends==sends && f.commands==1);
    f.busy=1;
    for (unsigned i=0;i<AUDIO_SSAP_QUEUE;++i) assert(audio_ssap_call(&f.s,0x1234,1,NULL,0,12)==AUDIO_OK);
    assert(audio_ssap_call(&f.s,0x1234,0,NULL,0,12)==AUDIO_E_QUEUE_FULL && !f.s.pending);
    poll(&f,13); assert(f.s.tx_count==AUDIO_SSAP_QUEUE && f.sends==sends);
    f.busy=0; for (unsigned i=14;i<18;++i) poll(&f,i);
    assert(!f.s.tx_count);
    uint8_t large[13]={0}; assert(audio_ssap_call(&f.s,0x1234,0,large,sizeof(large),18)==AUDIO_E_UNSUPPORTED);
}
static void test_timeout_generation_and_context(void)
{
    fixture f; init(&f,32,1);
    assert(audio_ssap_call(&f.s,0x1234,0,NULL,0,0)==AUDIO_OK); poll(&f,0);
    assert(audio_ssap_poll(&f.s,30000)==AUDIO_E_STATE);
    assert(f.faults==1 && f.completions==1 && f.result==AUDIO_E_TIMEOUT);
    assert(audio_ssap_call(&f.s,0x1234,0,NULL,0,30000)==AUDIO_E_STATE);
    const uint8_t late[]={0x14,3,0x42}; assert(audio_ssap_receive(&f.s,1,late,3)==AUDIO_E_STATE);
    assert(audio_ssap_close(&f.s)==AUDIO_OK); poll(&f,30000);
    assert(audio_ssap_open(&f.s,1,32,1,30000)==AUDIO_E_ARGUMENT);
    assert(audio_ssap_open(&f.s,2,32,1,30000)==AUDIO_OK);
    assert(audio_ssap_receive(&f.s,1,late,3)==AUDIO_E_STALE);
    assert(audio_ssap_call(&f.s,0x1234,0,NULL,0,30000)==AUDIO_OK);
    f.task=0;
    assert(audio_ssap_poll(&f.s,30001)==AUDIO_E_CONTEXT);
    assert(audio_ssap_receive(&f.s,2,late,3)==AUDIO_E_CONTEXT);
    assert(audio_ssap_close(&f.s)==AUDIO_E_CONTEXT); f.task=1;
    assert(audio_ssap_close(&f.s)==AUDIO_OK); poll(&f,30001);
    assert(f.completions==2 && f.result==AUDIO_E_CANCELLED && !f.s.tx_count && !f.s.rx_count);
}
static void test_malformed_fragment_and_overflow(void)
{
    fixture f; init(&f,256,1);
    const uint8_t short_req[]={0x13}; rx(&f,short_req,1); poll(&f,0); assert(f.last[5]==1 && !f.calls);
    const uint8_t extended[]={0x93,3,0,0,0,0}; rx(&f,extended,sizeof(extended)); poll(&f,0);
    assert(f.last[2]==0x93 && f.last[5]==2);
    const uint8_t first[]={0x13,0,0x34,0x12,0xaa}; rx(&f,first,5); poll(&f,0);
    rx(&f,short_req,1); poll(&f,0);
    assert(!f.s.assembly[1].active); /* One error terminates the incomplete request. */
    rx(&f,first,5); poll(&f,0);
    poll(&f,1000); assert(f.last[5]==0x13 && !f.calls && !f.s.assembly[1].active);
    const uint8_t orphan[]={0x13,2,0x34,0x12,0xbb}; rx(&f,orphan,5); poll(&f,1001); assert(f.last[5]==1);
    uint8_t fragment[256]={0x13,0,0x34,0x12};
    rx(&f,fragment,256); poll(&f,1002); fragment[1]=1;
    for (unsigned i=0;i<4;++i) { rx(&f,fragment,256); poll(&f,1003+i); }
    assert(f.last[5]==5 && !f.calls && !f.s.assembly[1].active);
    const uint8_t command[]={0x12,3,0x34,0x12};
    for (unsigned i=0;i<AUDIO_SSAP_QUEUE;++i) rx(&f,command,4);
    assert(audio_ssap_receive(&f.s,1,command,4)==AUDIO_E_QUEUE_FULL);
    poll(&f,1008); assert(f.calls==AUDIO_SSAP_QUEUE);
    const uint8_t other[]={0x08,0}; assert(audio_ssap_receive(&f.s,1,other,2)==AUDIO_E_UNSUPPORTED);
}
static void test_peer_flow_and_close_from_callback(void)
{
    fixture f; init(&f,32,1); f.busy=1;
    const uint8_t req[]={0x13,3,0x34,0x12}; rx(&f,req,4); poll(&f,0);
    assert(f.calls==1 && f.s.peer_pending);
    rx(&f,req,4); assert(audio_ssap_poll(&f.s,1)==AUDIO_E_STATE && f.faults==1 && f.calls==1);
    init(&f,32,1); f.close_in_method=1; rx(&f,req,4); poll(&f,0);
    assert(f.calls==1 && !f.sends); poll(&f,1); assert(!f.s.active && !f.s.tx_count);
    init(&f,32,1); f.busy=1;
    for (unsigned i=0;i<AUDIO_SSAP_QUEUE;++i) assert(audio_ssap_call(&f.s,0x1234,1,NULL,0,0)==AUDIO_OK);
    rx(&f,req,4); assert(audio_ssap_poll(&f.s,0)==AUDIO_E_STATE);
    assert(!f.calls && f.faults==1); /* No method side effect without reply space. */
}
static void test_command_interleaving_and_peer_error(void)
{
    fixture f; init(&f,32,1);
    const uint8_t start[]={0x13,0,0x34,0x12,1};
    const uint8_t cmd[]={0x12,3,0x34,0x12,2};
    const uint8_t end[]={0x13,2,3};
    rx(&f,start,5); rx(&f,cmd,5); rx(&f,end,3); poll(&f,1);
    assert(f.calls==2 && f.commands==1 && f.sends==1);
    assert(f.last_length==4 && f.last[2]==0x5b && f.last[3]==0x59);
    assert(audio_ssap_call(&f.s,0x1234,0,NULL,0,1)==AUDIO_OK); poll(&f,1);
    uint8_t error[]={1,0,0x13,0x35,0x12,8}; rx(&f,error,6); poll(&f,2);
    assert(!f.completions); /* An unrelated error must not finish this request. */
    error[3]=0x34; error[1]=0xf0; rx(&f,error,6); poll(&f,3);
    assert(f.completions==1 && f.peer_error==8 && f.result==AUDIO_E_DATA);
}
static void test_independent_fragment_vectors(void)
{
    /* OpenSparkLink SSAP_BuildFragBuff repeats only the two-byte base header.
     * A pair of mutually compatible local encoders is not sufficient evidence. */
    fixture f; init(&f,6,1);
    const uint8_t data[]={0xaa,0xbb,0xcc,0xdd};
    const uint8_t first[]={0x13,0,0x34,0x12,0xaa,0xbb};
    const uint8_t end[]={0x13,2,0xcc,0xdd};
    assert(audio_ssap_call(&f.s,0x1234,0,data,4,0)==AUDIO_OK); poll(&f,0);
    assert(f.last_length==sizeof(first) && !memcmp(f.last,first,sizeof(first)));
    poll(&f,1); assert(f.last_length==sizeof(end) && !memcmp(f.last,end,sizeof(end)));
    fixture receiver; init(&receiver,6,1); rx(&receiver,first,sizeof(first)); rx(&receiver,end,sizeof(end)); poll(&receiver,0);
    const uint8_t reply[]={0x14,3,0xf0,0xe1,0x96,0x87};
    assert(receiver.calls==1 && receiver.last_length==sizeof(reply) && !memcmp(receiver.last,reply,sizeof(reply)));
}
static void found_members(void *user,uint32_t generation,uint8_t type,audio_result result,uint8_t error,const audio_ssap_member *members,uint8_t count)
{
    fixture *f=user;assert(generation==1 && f->task && f->s.polling);
    assert(audio_ssap_poll(&f->s,f->s.now_ms)==AUDIO_E_CONTEXT);
    ++f->discoveries;f->found_type=type;f->found_count=count;f->result=result;f->peer_error=error;
    if(count)memcpy(f->found,members,count*sizeof(*members));
}
static void catalog(fixture *f)
{
    const audio_ssap_member members[]={{17,0x1017,3},{18,0x1018,4}};
    assert(audio_ssap_catalog(&f->s,members,2,found_members,f)==AUDIO_OK);
}
static void test_typed_discovery(void)
{
    fixture a,b;init(&a,64,1);init(&b,64,1);catalog(&a);catalog(&b);a.peer=&b;b.peer=&a;
    assert(audio_ssap_discover(&a.s,4,16,18,0)==AUDIO_OK);
    assert(audio_ssap_call(&a.s,0x1234,0,NULL,0,0)==AUDIO_E_BUSY);
    assert(audio_ssap_discover(&a.s,5,16,18,0)==AUDIO_E_BUSY);
    poll(&a,0);const uint8_t request[]={4,4,16,0,18,0};
    assert(a.last_length==6 && !memcmp(a.last,request,6));
    poll(&b,0);const uint8_t response[]={5,3,17,0,0x17,0x10,0,0,0,0,0};
    assert(b.last_length==11 && !memcmp(b.last,response,11));
    assert(!a.discoveries);poll(&a,1);assert(a.discoveries==1 && a.found_count==1 && a.found[0].handle==17 && a.found[0].category==3);
    assert(!audio_ssap_owns(&a.s,response,11)); /* old response returns to native owner */
    assert(audio_ssap_discover(&a.s,5,16,18,2)==AUDIO_OK);
    assert(audio_ssap_discover(&b.s,4,16,18,2)==AUDIO_OK);
    for(unsigned t=2;t<6;t++) { poll(&a,t);poll(&b,t); }
    assert(a.discoveries==2 && a.found[0].handle==18 && a.found[0].category==4 && b.discoveries==1);
    assert(audio_ssap_discover(&a.s,4,19,20,6)==AUDIO_OK);poll(&a,6);poll(&b,6);poll(&a,7);
    assert(a.result==AUDIO_E_DATA && a.peer_error==11 && !a.found_count && !a.faults);
    assert(audio_ssap_call(&a.s,0x1234,0,NULL,0,8)==AUDIO_OK);
    poll(&a,8);poll(&b,8);poll(&a,9);assert(a.completions==1 && a.result==AUDIO_OK);
    const uint8_t primary[]={4,1,1,0,255,255};assert(!audio_ssap_owns(&a.s,primary,6));
    /* Unrelated method response cannot finish a discovery request. */
    a.peer=NULL;assert(audio_ssap_discover(&a.s,4,16,18,10)==AUDIO_OK);poll(&a,10);
    const uint8_t method_reply[]={0x14,3};rx(&a,method_reply,2);poll(&a,11);assert(a.s.pending);
    assert(audio_ssap_poll(&a.s,30010)==AUDIO_E_STATE && a.result==AUDIO_E_TIMEOUT && a.faults==1);
    assert(audio_ssap_close(&a.s)==AUDIO_OK);poll(&a,30011);assert(!a.s.active && !a.s.tx_count);
    for(unsigned n=0;n<9;n++) {
        fixture f;init(&f,64,1);catalog(&f);
        assert(audio_ssap_discover(&f.s,4,16,18,0)==AUDIO_OK);poll(&f,0);
        uint8_t malformed[11];memcpy(malformed,response,11);
        if(n<7)malformed[4+n]=1;else if(n==7)malformed[1]=0;else malformed[2]=19;
        /* UUID changes are valid, so separately test only invalid structural fields. */
        if(n<2)malformed[4]=malformed[5]=0;
        rx(&f,malformed,11);assert(audio_ssap_poll(&f.s,1)==AUDIO_E_STATE && f.faults==1);
    }
    for(uint16_t n=1;n<11;n++) {
        fixture f;init(&f,64,1);catalog(&f);
        assert(audio_ssap_discover(&f.s,4,16,18,0)==AUDIO_OK);poll(&f,0);rx(&f,response,n);
        assert(audio_ssap_poll(&f.s,1)==AUDIO_E_STATE && f.faults==1);
    }
    fixture f;init(&f,64,1);catalog(&f);f.busy=1;
    assert(audio_ssap_discover(&f.s,4,16,18,0)==AUDIO_OK);poll(&f,0);assert(f.s.pending && !f.s.request_sent && !f.sends);
    assert(audio_ssap_close(&f.s)==AUDIO_OK);poll(&f,1);assert(f.result==AUDIO_E_CANCELLED && !f.s.tx_count);
}
static void test_owned_async_response(void)
{
    const uint8_t req[]={0x13,3,0x34,0x12,3,1,2};
    const uint8_t cmd[]={0x12,3,0x34,0x12};
    fixture f;init(&f,8,1);f.defer_method=1;
    audio_ssap_response_token token={0};
    assert(audio_ssap_defer(&f.s,&token)==AUDIO_E_CONTEXT);
    rx(&f,req,sizeof(req));poll(&f,100);
    assert(f.calls==1 && !f.sends && f.s.tx_count==1 && f.s.peer_pending);
    token=f.token;assert(token.generation==1 && token.serial==1);
    rx(&f,cmd,sizeof(cmd));poll(&f,101);assert(f.commands==1 && !f.sends);
    for(unsigned i=0;i<3;i++)assert(audio_ssap_call(&f.s,0x1234,1,NULL,0,101)==AUDIO_OK);
    assert(audio_ssap_call(&f.s,0x1234,1,NULL,0,101)==AUDIO_E_QUEUE_FULL);
    uint8_t data[10]={3,1,2,0,4,5,6,7,8,9};
    audio_ssap_response_token bad=token;bad.generation++;
    assert(audio_ssap_respond(&f.s,bad,0,data,10)==AUDIO_E_STALE);
    bad=token;bad.serial++;assert(audio_ssap_respond(&f.s,bad,0,data,10)==AUDIO_E_STALE);
    f.task=0;assert(audio_ssap_respond(&f.s,token,0,data,10)==AUDIO_E_CONTEXT);f.task=1;
    assert(audio_ssap_respond(&f.s,token,0,NULL,10)==AUDIO_E_ARGUMENT);
    assert(audio_ssap_respond(&f.s,token,12,data,10)==AUDIO_E_ARGUMENT);
    assert(audio_ssap_respond(&f.s,token,0,data,10)==AUDIO_OK);memset(data,0,10);
    assert(audio_ssap_respond(&f.s,token,0,NULL,0)==AUDIO_E_STALE);
    f.busy=1;poll(&f,102);assert(!f.sends && f.s.peer_pending && f.s.tx_count==4);
    f.busy=0;poll(&f,103);
    const uint8_t first[]={0x14,0,3,1,2,0,4,5},last[]={0x14,2,6,7,8,9};
    assert(f.last_length==sizeof(first) && !memcmp(f.last,first,sizeof(first)) && f.s.peer_pending);
    poll(&f,104);assert(f.last_length==sizeof(last) && !memcmp(f.last,last,sizeof(last)) && !f.s.peer_pending);
    for(unsigned i=105;i<108;i++)poll(&f,i);
    assert(!f.s.tx_count);
    rx(&f,req,sizeof(req));poll(&f,108);assert(f.token.serial==2);
    assert(audio_ssap_respond(&f.s,token,0,NULL,0)==AUDIO_E_STALE);
    assert(audio_ssap_respond(&f.s,f.token,12,NULL,0)==AUDIO_OK);poll(&f,109);
    const uint8_t error[]={1,0,0x13,0x34,0x12,12};
    assert(f.last_length==sizeof(error) && !memcmp(f.last,error,sizeof(error)));
    /* Unnegotiated fragmentation retains the slot on an oversized answer. */
    init(&f,8,0);f.defer_method=1;rx(&f,req,sizeof(req));poll(&f,0);
    assert(audio_ssap_respond(&f.s,f.token,0,data,10)==AUDIO_E_UNSUPPORTED);
    assert(f.s.deferred_serial && !f.sends);
    assert(audio_ssap_respond(&f.s,f.token,5,NULL,0)==AUDIO_OK);poll(&f,1);
    /* Deferral does not reset the request deadline, including TX backpressure. */
    for(unsigned answer=0;answer<2;answer++) {
        init(&f,8,1);f.defer_method=1;rx(&f,req,sizeof(req));poll(&f,100);
        poll(&f,30099);assert(!f.sends && f.s.peer_deadline_ms==30100);
        if(answer) { f.busy=1;assert(audio_ssap_respond(&f.s,f.token,0,NULL,0)==AUDIO_OK); }
        assert(audio_ssap_poll(&f.s,30100)==AUDIO_E_STATE && f.faults==1 && !f.sends);
        assert(audio_ssap_respond(&f.s,f.token,0,NULL,0)==AUDIO_E_STATE);
        token=f.token;assert(audio_ssap_close(&f.s)==AUDIO_OK);poll(&f,30100);
        assert(!f.s.tx_count && !f.s.deferred_serial);
        assert(audio_ssap_open(&f.s,2,8,1,30100)==AUDIO_OK);
        assert(audio_ssap_respond(&f.s,token,0,NULL,0)==AUDIO_E_STALE);
    }
    init(&f,8,1);f.defer_method=1;rx(&f,req,sizeof(req));poll(&f,0);
    rx(&f,req,sizeof(req));assert(audio_ssap_poll(&f.s,1)==AUDIO_E_STATE && f.calls==1);
    init(&f,8,1);f.defer_method=2;rx(&f,req,sizeof(req));
    assert(audio_ssap_poll(&f.s,0)==AUDIO_E_STATE && f.faults==1 && !f.sends);
    init(&f,8,1);f.defer_method=3;f.s.response_serial=UINT32_MAX;
    rx(&f,req,sizeof(req));poll(&f,0);
    assert(f.last_length==sizeof(error) && !memcmp(f.last,error,sizeof(error)) && !f.s.deferred_serial);
    /* Opposite-direction response remains processable while our response is
     * retained. Closing cancels transport ownership, never emits stale data. */
    init(&f,8,1);f.defer_method=1;
    assert(audio_ssap_call(&f.s,0x1234,0,NULL,0,0)==AUDIO_OK);poll(&f,0);
    unsigned sent=f.sends;rx(&f,req,sizeof(req));poll(&f,1);
    const uint8_t response[]={0x14,3,0xaa};rx(&f,response,sizeof(response));poll(&f,2);
    assert(f.completions==1 && f.received[0]==0xaa && f.sends==sent && f.s.peer_pending);
    token=f.token;assert(audio_ssap_close(&f.s)==AUDIO_OK);
    assert(audio_ssap_respond(&f.s,token,0,NULL,0)==AUDIO_E_STATE);poll(&f,3);
    assert(!f.s.tx_count && !f.s.deferred_serial && f.sends==sent);
}
int main(void)
{
    test_owned_async_response();
    test_typed_discovery();
    test_wire_and_deferred_callbacks(); test_bidirectional_fragmentation();
    test_errors_commands_and_backpressure(); test_timeout_generation_and_context();
    test_malformed_fragment_and_overflow(); test_peer_flow_and_close_from_callback();
    test_command_interleaving_and_peer_error();
    test_independent_fragment_vectors();
    puts("SSAP method wire/ownership/fragment/timeout models PASS; no hardware acceptance");
    return 0;
}
