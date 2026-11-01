/* Real service owner + consumer + PCM assembler; only native device boundaries
 * are stubbed. No simulated callback is claimed as a hardware completion. */
#include "ws63_service_channel.h"
#include "ws63_native_tx.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static uint64_t now=1000;
static long tid=15;
static int irq,parent_alive=1,observed,retired,tx_live,construct_blocked;
static unsigned sends,opens,closes,tx_opens,tx_closes,delivered,rejects;
static audio_result send_result,tx_result,reject_result;
static ws63_iob_parent parent;
static audio_iob_wire sent;
static ws63_native_rx_callback native_rx;
static void *native_user;
uint64_t uapi_tcxo_get_us(void) { return now; }
int osal_in_interrupt(void) { return irq; }
long osal_get_current_tid(void) { return tid; }
int ws63_native_llcp_parent_alive(uint16_t a,uint32_t g) { assert(a==0 && g);return parent_alive; }
audio_result ws63_native_iob_init(ws63_native_rx_callback cb,void *u) { native_rx=cb;native_user=u;return AUDIO_OK; }
audio_result ws63_native_llcp_parent(uint16_t a,uint32_t g,ws63_iob_parent *p)
{ assert(a==0 && g);*p=parent;p->reference.generation=g;return AUDIO_OK; }
audio_result ws63_native_llcp_send(uint16_t a,uint16_t op,const audio_iob_wire *w)
{ assert(!a && op==AUDIO_IOB_ESTABLISH);if(send_result)return send_result;++sends;sent=*w;return AUDIO_OK; }
audio_result ws63_native_llcp_reject(uint16_t a,uint16_t op,uint8_t reason)
{ assert(!a && op==AUDIO_IOB_ESTABLISH && reason==14);if(reject_result)return reject_result;++rejects;return AUDIO_OK; }
audio_result ws63_native_iob_translate(const audio_iob_wire *w,const ws63_iob_parent *p,uint64_t t,ws63_native_iob_start_plan *out)
{ assert(w->first_sdu==320 && w->second_sdu==320 && p->reference.generation && t==now);memset(out,0,sizeof(*out));return AUDIO_OK; }
audio_result ws63_native_channel_open(ws63_native_channel *c,uint32_t epoch,const audio_iob_wire *w,const ws63_iob_parent *p)
{
    assert(!c->owned && epoch>c->epoch && w->first_sdu==320 && p->reference.generation);
    ++opens;*c=(ws63_native_channel){.state=WS63_CHANNEL_OPENING,.epoch=epoch,
        .generation=p->reference.generation,.handle=3};return AUDIO_OK;
}
audio_result ws63_native_channel_poll(ws63_native_channel *c)
{
    if(c->state==WS63_CHANNEL_OPENING && !construct_blocked) { c->owned=1;c->state=WS63_CHANNEL_ACQUIRING; }
    if(c->owned && retired) {
        c->native_retired=1;
        if(!tx_live) { c->owned=0;c->state=WS63_CHANNEL_CLOSED;return AUDIO_OK; }
        return AUDIO_E_BUSY;
    }
    if(c->stop_requested)return AUDIO_E_BUSY;
    if(observed && c->owned)c->state=WS63_CHANNEL_LINK_READY;
    return c->state==WS63_CHANNEL_LINK_READY || c->state==WS63_CHANNEL_CLOSED?AUDIO_OK:AUDIO_E_BUSY;
}
audio_result ws63_native_channel_close(ws63_native_channel *c,uint32_t e,uint8_t reason,int signal)
{
    assert(e==c->epoch && reason==0x16 && signal>=0 && signal<=1);++closes;c->stop_requested=1;
    if(!c->owned) { c->state=WS63_CHANNEL_FAULTED;c->needs_parent_close=1; }
    else c->state=WS63_CHANNEL_STOPPING;
    return AUDIO_OK;
}
audio_result ws63_native_tx_open(uint16_t h,uint32_t g,uint16_t n)
{ assert(h==3 && g && n==320);++tx_opens;if(tx_result)return tx_result;tx_live=1;return AUDIO_OK; }
audio_result ws63_native_tx_take(uint16_t h,uint32_t g,ws63_native_tx_result *out)
{ assert(h==3 && g && out);return AUDIO_E_BUSY; }
audio_result ws63_native_tx_close(uint16_t h,uint32_t g)
{ assert(h==3 && g && retired);++tx_closes;tx_live=0;return AUDIO_OK; }
static void receive(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{ (void)u;(void)h;(void)p;(void)i;++delivered; }
static void setup(ws63_service_channel *s,audio_as_owner *o,uint8_t role,uint32_t gen)
{
    memset(s,0,sizeof(*s));memset(o,0,sizeof(*o));observed=retired=tx_live=0;parent_alive=1;
    tx_result=send_result=reject_result=AUDIO_OK;construct_blocked=0;
    parent=(ws63_iob_parent){.reference={.generation=gen,.role=role,.interval_ticks=80,.remote_tick=1000}};
    assert(audio_as_owner_open(o,gen,17,320,7,9)==AUDIO_OK);
    for(unsigned i=0;i<2;i++)o->ap[i]=(audio_as_configuration){.present=7,.format=audio_pcm_16k(10000),
        .qos={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=60,.set_id=2,.group_id=3}};
    audio_callbacks cb={.receive=receive};assert(ws63_service_channel_bind(s,o,0,role,0x123456,&cb)==AUDIO_OK);
}
static void method(audio_as_owner *o,uint8_t op,uint8_t expected)
{
    uint8_t p[6]={op,2,1,2,0,0},out[8];uint16_t n=sizeof(out),len=4;
    if(op==5) { p[3]=1;p[4]=2;p[5]=1;len=6; }
    assert(!audio_as_owner_method(o,o->generation,17,0,p,len,out,&n));assert(n==6 && out[3]==expected && out[5]==expected);
}
int main(void)
{
    static ws63_service_channel s;audio_as_owner o;
    setup(&s,&o,0,1);method(&o,2,0);assert(o.queued && !s.ready && !sends);
    send_result=AUDIO_E_NO_CREDIT;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && !sends);
    send_result=AUDIO_OK;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && sends==1 && !opens);
    assert(sent.set_id==2 && sent.group_id==3 && sent.group_interval==80 && sent.first_period_us==10000);
    assert(ws63_service_channel_event(&s,99,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_E_STALE && !s.acked);
    assert(ws63_service_channel_event(&s,1,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && opens==1 && !o.associated && !tx_opens);
    observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && o.associated==3 && s.tx_open && s.rx.initialized && tx_opens==1);
    ws63_native_rx input={.generation=1,.handle=3};native_rx(&input,native_user);assert(s.prestart_rx==1 && !delivered);
    method(&o,5,0);assert(o.ap[0].present==7);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && closes==1 && s.native.owned && !tx_closes);
    assert(ws63_service_channel_unbind(&s)==AUDIO_E_BUSY);
    retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && !s.native.owned && !s.tx_open && !s.rx.initialized && !o.ap[0].present && !o.associated);
    /* The same parent can start a fresh channel after clean release. The
     * native owner must receive a new epoch, not stale received/ACK flags. */
    for(unsigned i=0;i<2;i++)o.ap[i]=s.work.ap[i];
    uint32_t epoch=s.native.epoch;observed=retired=0;method(&o,2,0);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && !s.acked && !s.received);
    assert(ws63_service_channel_event(&s,1,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.native.epoch>epoch && !s.native.native_retired);
    observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && o.associated==3);
    method(&o,5,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    now+=2000000;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.fault==AUDIO_E_TIMEOUT);
    assert(o.inflight && o.associated==3 && s.tx_open && s.rx.initialized && o.ap[0].present==7);
    retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && o.inflight && s.needs_parent_close);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT && !o.inflight && !o.associated);
    assert(o.ap[0].present==7 && o.channel_fault==AUDIO_E_TIMEOUT);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* T copies an actual indication arriving after acceptance but before take. */
    setup(&s,&o,1,2);method(&o,2,0);audio_iob_wire w=sent;
    assert(ws63_service_channel_event(&s,2,WS63_LLCP_RX,34,&w,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && !o.associated);
    observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && o.associated==3);
    retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && !o.associated && o.channel_fault==AUDIO_E_CANCELLED && o.ap[0].present==7);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* Queue time belongs to the accepted operation, not its first poll. */
    setup(&s,&o,0,3);method(&o,2,0);unsigned before=sends;now+=2000000;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.fault==AUDIO_E_TIMEOUT && s.needs_parent_close && sends==before && o.inflight);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT && !o.inflight && !o.associated);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* TX allocation failure retains native ownership until actual destruction. */
    setup(&s,&o,0,4);method(&o,2,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    assert(ws63_service_channel_event(&s,4,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;tx_result=AUDIO_E_RESOURCE;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_RESOURCE && s.native.owned && !o.associated && o.inflight);
    parent_alive=0;retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_E_RESOURCE && !s.native.owned && !o.inflight);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* Wrong profile cannot construct even after a valid-looking indication. */
    setup(&s,&o,1,5);method(&o,2,0);w=sent;w.first_period_us=20000;before=opens;
    assert(ws63_service_channel_event(&s,5,WS63_LLCP_RX,34,&w,AUDIO_OK)==AUDIO_OK);
    reject_result=AUDIO_E_NO_CREDIT;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && opens==before && !o.associated && !rejects && !s.needs_parent_close);
    reject_result=AUDIO_OK;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && rejects==1 && s.reject_sent && o.inflight);
    assert(ws63_service_channel_event(&s,5,WS63_LLCP_TX_ACK,3,NULL,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.needs_parent_close && o.inflight);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_UNSUPPORTED && !o.inflight);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* Cancellation while native admission is BUSY must not construct later. */
    setup(&s,&o,0,7);method(&o,2,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    assert(ws63_service_channel_event(&s,7,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    construct_blocked=1;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.native.state==WS63_CHANNEL_OPENING && !s.native.owned);
    now+=2000000;construct_blocked=0;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.native.stop_requested && !s.native.owned && o.inflight);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT && !o.inflight && !s.native.owned);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* Rejection backpressure expires against the accepted OPEN deadline. */
    setup(&s,&o,1,8);method(&o,2,0);w=sent;w.first_period_us=20000;
    assert(ws63_service_channel_event(&s,8,WS63_LLCP_RX,34,&w,AUDIO_OK)==AUDIO_OK);
    reject_result=AUDIO_E_NO_CREDIT;before=rejects;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && !s.needs_parent_close);
    now+=2000000;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.needs_parent_close && rejects==before);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_UNSUPPORTED && !o.inflight);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    setup(&s,&o,0,6);o.ap[0].format=audio_pcm_16k(20000);method(&o,2,12);assert(!o.queued);
    irq=1;assert(ws63_service_channel_poll(&s)==AUDIO_E_CONTEXT);irq=0;tid=16;assert(ws63_service_channel_poll(&s)==AUDIO_E_CONTEXT);tid=15;
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    puts("Service consumer boundary models: real owner state, mocked native radio; no hardware claim");return 0;
}
