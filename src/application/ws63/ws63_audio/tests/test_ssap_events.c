/* Standard table77 wire vectors; host protocol models, not RF acceptance. */
#include "audio_ssap.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    audio_ssap s;
    unsigned calls,sends,faults,methods;
    int task,busy,close_on_event;
    uint8_t wire[AUDIO_SSAP_MTU],value[AUDIO_SSAP_MESSAGE];
    uint16_t wire_length,length;
    audio_result error;
} endpoint;
static int task(void *u) { return ((endpoint *)u)->task; }
static audio_result send(void *u,const uint8_t *p,uint16_t n)
{
    endpoint *e=u;assert(e->task && e->s.polling);
    if(e->busy)return AUDIO_E_NO_CREDIT;
    memcpy(e->wire,p,n);e->wire_length=n;++e->sends;return AUDIO_OK;
}
static uint8_t access(void *u,uint16_t h) { (void)u;return h==16?0:4; }
static uint8_t method(void *u,uint16_t h,int cmd,const uint8_t *p,uint16_t n,uint8_t *out,uint16_t *length)
{
    endpoint *e=u;(void)p;(void)out;assert(h==16 && !cmd && !n);
    ++e->methods;*length=0;return 0;
}
static void complete(void *u,uint32_t g,uint16_t h,audio_result r,uint8_t error,const uint8_t *p,uint16_t n)
{ (void)u;(void)g;(void)h;(void)r;(void)error;(void)p;(void)n; }
static void fault(void *u,audio_result r) { endpoint *e=u;++e->faults;e->error=r; }
static void found(void *u,uint32_t g,uint8_t t,audio_result r,uint8_t error,const audio_ssap_member *m,uint8_t n)
{ (void)u;(void)g;(void)t;(void)r;(void)error;(void)m;(void)n; }
static void event(void *u,uint32_t generation,uint16_t h,const uint8_t *p,uint16_t n)
{
    endpoint *e=u;assert(e->task && e->s.polling && generation==e->s.generation && h==17);
    assert(n<=sizeof(e->value));memcpy(e->value,p,n);e->length=n;++e->calls;
    assert(audio_ssap_notify(&e->s,17,p,n)==AUDIO_E_CONTEXT);
    if(e->close_on_event)assert(audio_ssap_close(&e->s)==AUDIO_OK);
}
static void init(endpoint *e,unsigned mtu,int fragment)
{
    memset(e,0,sizeof(*e));e->task=1;
    audio_ssap_ops ops={e,task,send,access,method,complete,fault};
    const audio_ssap_member members[]={{16,0x1017,3},{17,0x1018,4}};
    const uint16_t handle=17;
    assert(audio_ssap_init(&e->s,&ops)==AUDIO_OK);
    assert(audio_ssap_open(&e->s,1,(uint16_t)mtu,fragment,0)==AUDIO_OK);
    assert(audio_ssap_catalog(&e->s,members,2,found,e)==AUDIO_OK);
    assert(audio_ssap_events(&e->s,&handle,1,event,e)==AUDIO_OK);
}
static void receive(endpoint *e,const uint8_t *p,unsigned n)
{ assert(audio_ssap_receive(&e->s,1,p,(uint16_t)n)==AUDIO_OK); }
static void vectors(void)
{
    endpoint e;init(&e,251,1);
    /* Audio release-change event for AP1/AP2; no channel-state assertion. */
    const uint8_t value[]={3,2,1,2},wire[]={15,7,17,0,4,0,3,2,1,2};
    assert(audio_ssap_notify(&e.s,16,value,4)==AUDIO_E_ARGUMENT);
    assert(audio_ssap_notify(&e.s,18,value,4)==AUDIO_E_ARGUMENT);
    assert(audio_ssap_notify(&e.s,17,value,4)==AUDIO_OK);
    e.busy=1;assert(audio_ssap_poll(&e.s,0)==AUDIO_OK && !e.sends && e.s.tx_count==1);
    e.busy=0;assert(audio_ssap_poll(&e.s,1)==AUDIO_OK && e.sends==1 && !e.s.tx_count);
    assert(e.wire_length==sizeof(wire) && !memcmp(e.wire,wire,sizeof(wire)));
    uint8_t incoming[sizeof(wire)];memcpy(incoming,wire,sizeof(wire));
    receive(&e,incoming,sizeof(incoming));memset(incoming,0xcc,sizeof(incoming));
    assert(!e.calls);assert(audio_ssap_poll(&e.s,2)==AUDIO_OK && e.calls==1 && e.sends==1);
    assert(e.length==4 && !memcmp(e.value,value,4)); /* input copy, no response */
    const uint8_t property[]={15,3,17,0,0,0},ind[]={16,7,17,0,0,0},ack[]={17,7,1};
    assert(!audio_ssap_owns(&e.s,property,sizeof(property)));
    assert(!audio_ssap_owns(&e.s,ind,sizeof(ind)) && !audio_ssap_owns(&e.s,ack,sizeof(ack)));
    assert(audio_ssap_receive(&e.s,0,wire,sizeof(wire))==AUDIO_E_STALE);
    e.task=0;assert(audio_ssap_notify(&e.s,17,value,4)==AUDIO_E_CONTEXT);e.task=1;
}
static void fragments(void)
{
    endpoint a,b;init(&a,20,1);init(&b,20,1);
    uint8_t data[AUDIO_SSAP_MESSAGE];for(unsigned i=0;i<sizeof(data);i++)data[i]=(uint8_t)(i*37u);
    assert(audio_ssap_notify(&a.s,17,data,sizeof(data))==AUDIO_OK);
    for(unsigned time=0;a.s.tx_count;time++) {
        assert(audio_ssap_poll(&a.s,time)==AUDIO_OK);
        assert(a.wire[0]==15 && (a.wire[1]&4u));receive(&b,a.wire,a.wire_length);
        assert(audio_ssap_poll(&b.s,time)==AUDIO_OK);
        if(a.s.tx_count)assert(!b.calls);
    }
    assert(b.calls==1 && b.length==sizeof(data) && !memcmp(b.value,data,sizeof(data)) && !b.sends);
    init(&a,20,0);assert(audio_ssap_notify(&a.s,17,data,15)==AUDIO_E_UNSUPPORTED);
    assert(audio_ssap_notify(&a.s,17,data,14)==AUDIO_OK);
    assert(audio_ssap_notify(&a.s,17,data,AUDIO_SSAP_MESSAGE+1u)==AUDIO_E_ARGUMENT);
}
static void lists_and_close(void)
{
    endpoint e;init(&e,251,1);
    const uint8_t list[]={15,7,99,0,1,0,42,17,0,1,0,1,17,0,1,0,2};
    receive(&e,list,sizeof(list));assert(audio_ssap_poll(&e.s,0)==AUDIO_OK);
    assert(e.calls==2 && e.length==1 && e.value[0]==2 && !e.sends);
    init(&e,251,1);uint8_t bad[sizeof(list)];memcpy(bad,list,sizeof(bad));bad[15]=2;
    receive(&e,bad,sizeof(bad));assert(audio_ssap_poll(&e.s,0)==AUDIO_E_STATE);
    assert(!e.calls && !e.sends && e.error==AUDIO_E_DATA); /* bad trailing length */
    init(&e,251,1);e.close_on_event=1;receive(&e,list,sizeof(list));
    assert(audio_ssap_poll(&e.s,0)==AUDIO_OK && e.calls==1 && e.s.closing);
    assert(audio_ssap_poll(&e.s,1)==AUDIO_OK && !e.s.active && !e.s.rx_count && !e.s.tx_count);
    assert(audio_ssap_open(&e.s,2,251,1,2)==AUDIO_OK);
    assert(!audio_ssap_owns(&e.s,list,sizeof(list))); /* rediscover/register each generation */
}
static void failures_and_interleave(void)
{
    endpoint e;const uint8_t start[]={15,4,17,0},end[]={15,6,0,0},req[]={19,3,16,0};
    init(&e,251,1);receive(&e,start,sizeof(start));assert(audio_ssap_poll(&e.s,0)==AUDIO_OK);
    receive(&e,req,sizeof(req));assert(audio_ssap_poll(&e.s,1)==AUDIO_OK && e.methods==1 && !e.calls);
    receive(&e,end,sizeof(end));assert(audio_ssap_poll(&e.s,2)==AUDIO_OK && e.calls==1 && e.length==0);
    init(&e,251,1);receive(&e,end,sizeof(end));assert(audio_ssap_poll(&e.s,0)==AUDIO_E_STATE && !e.calls);
    init(&e,251,1);receive(&e,start,sizeof(start));assert(audio_ssap_poll(&e.s,0)==AUDIO_OK);
    assert(audio_ssap_poll(&e.s,1000)==AUDIO_E_STATE && e.error==AUDIO_E_TIMEOUT);
    init(&e,251,1);receive(&e,start,sizeof(start));receive(&e,start,sizeof(start));
    assert(audio_ssap_poll(&e.s,0)==AUDIO_E_STATE && !e.calls);
    init(&e,251,1);for(unsigned i=0;i<AUDIO_SSAP_QUEUE;i++)assert(audio_ssap_notify(&e.s,17,NULL,0)==AUDIO_OK);
    assert(audio_ssap_notify(&e.s,17,NULL,0)==AUDIO_E_QUEUE_FULL);
    assert(audio_ssap_close(&e.s)==AUDIO_OK);assert(audio_ssap_poll(&e.s,1)==AUDIO_OK && !e.sends);
    init(&e,251,1);for(unsigned i=0;i<AUDIO_SSAP_QUEUE;i++)receive(&e,start,sizeof(start));
    assert(audio_ssap_receive(&e.s,1,start,sizeof(start))==AUDIO_E_QUEUE_FULL);
    assert(audio_ssap_close(&e.s)==AUDIO_OK);assert(audio_ssap_poll(&e.s,1)==AUDIO_OK && !e.calls);
}
static void bounds_and_registration(void)
{
    endpoint e;init(&e,251,1);
    uint8_t block[251];memset(block,0xa5,sizeof(block));block[0]=15;block[1]=4;
    for(unsigned i=0;i<4;i++) {
        receive(&e,block,sizeof(block));assert(audio_ssap_poll(&e.s,i)==AUDIO_OK);block[1]=5;
    }
    receive(&e,block,sizeof(block));assert(audio_ssap_poll(&e.s,4)==AUDIO_E_STATE);
    assert(!e.calls && !e.sends && e.error==AUDIO_E_DATA); /* bounded aggregate */
    init(&e,251,0);block[1]=4;receive(&e,block,sizeof(block));
    assert(audio_ssap_poll(&e.s,0)==AUDIO_E_STATE && e.error==AUDIO_E_UNSUPPORTED);
    init(&e,251,1);const uint8_t extended[]={0x8f,7,17,0,0,0};
    receive(&e,extended,sizeof(extended));assert(audio_ssap_poll(&e.s,0)==AUDIO_E_STATE && !e.calls);
    init(&e,251,1);assert(audio_ssap_events(&e.s,NULL,0,event,&e)==AUDIO_E_STATE);
    assert(audio_ssap_close(&e.s)==AUDIO_OK);assert(audio_ssap_poll(&e.s,0)==AUDIO_OK);
    assert(audio_ssap_open(&e.s,2,251,1,0)==AUDIO_OK);
    const uint16_t bad[]={17,17},valid[]={17};
    assert(audio_ssap_events(&e.s,bad,2,event,&e)==AUDIO_E_ARGUMENT);
    assert(audio_ssap_events(&e.s,valid,1,NULL,&e)==AUDIO_E_ARGUMENT);
    assert(audio_ssap_events(&e.s,valid,1,event,&e)==AUDIO_OK);
}
int main(void)
{
    vectors();fragments();lists_and_close();failures_and_interleave();bounds_and_registration();
    puts("SSAP event notification models passed; IND and hardware are not covered");return 0;
}
