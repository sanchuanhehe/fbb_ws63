/* Native function boundary model, not radio/SSAP acceptance. */
#include "ws63_native_channel.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static uint64_t now;
static long tid=15;
static int irq,live,tx_attached,parent_alive=1,valid_frame,retain,close_in_poll,crypto_consumed;
static unsigned starts,stops,unbinds;
static audio_result parent_result,start_result,translate_result,stop_result;
static uint8_t terminal_flags=3;
static audio_result terminal_result;
audio_result ws63_native_iob_terminal(uint16_t h,uint32_t g,uint8_t *flags)
{ assert(h==3 && g==11);*flags=terminal_flags;return terminal_result; }
static ws63_iob_parent parent;
static ws63_native_channel *current;
int osal_in_interrupt(void) { return irq; }
long osal_get_current_tid(void) { return tid; }
uint64_t uapi_tcxo_get_us(void) { return now; }
void *evt_task_comm_env_get(uint16_t h) { assert(h==3);return live?&live:NULL; }
void *lm_comm_get_desc_env(uint16_t h) { return evt_task_comm_env_get(h); }
int ws63_native_llcp_parent_alive(uint16_t acb,uint32_t gen)
{ assert(acb==1 && gen==11);return parent_alive; }
audio_result ws63_native_llcp_parent(uint16_t acb,uint32_t gen,ws63_iob_parent *out)
{ assert(acb==1 && gen==11);if(parent_result)return parent_result;*out=parent;return AUDIO_OK; }
audio_result ws63_native_iob_translate(const audio_iob_wire *w,const ws63_iob_parent *p,uint64_t t,ws63_native_iob_start_plan *out)
{
    assert(w->first_sdu==320 && p->acb==1 && t==now);
    if(translate_result)return translate_result;
    memset(out,0,sizeof(*out));out->config.generation=11;return AUDIO_OK;
}
audio_result ws63_native_iob_start_negotiated(const audio_iob_wire *w,const ws63_iob_parent *p,ws63_native_iob_build *out)
{
    assert(w->first_sdu==320 && p->acb==1);++starts;
    *out=(ws63_native_iob_build){.handle=3,.generation=11,.admission=start_result,.retained=(uint8_t)retain,.crypto_consumed=(uint8_t)crypto_consumed};
    live=start_result==AUDIO_OK || retain;return start_result;
}
audio_result ws63_native_iob_poll(void)
{
    if(close_in_poll) {
        close_in_poll=0;
        assert(ws63_native_channel_poll(current)==AUDIO_E_CONTEXT);
        assert(ws63_native_channel_close(current,current->epoch,0x16,1)==AUDIO_OK);
    }
    return AUDIO_OK;
}
audio_result ws63_native_iob_stop(uint16_t h,uint32_t gen,uint8_t reason,int signal)
{ assert(h==3 && gen==11 && reason==0x16 && signal==parent_alive);++stops;return stop_result; }
audio_result ws63_native_iob_observed(uint16_t h,uint32_t gen,ws63_native_iob_observation *out)
{ assert(h==3 && gen==11);if(!valid_frame)return AUDIO_E_BUSY;*out=(ws63_native_iob_observation){.generation=11};return AUDIO_OK; }
audio_result ws63_native_iob_unbind(uint16_t h)
{ assert(h==3 && !live);++unbinds;return tx_attached?AUDIO_E_BUSY:AUDIO_OK; }
static audio_iob_wire wire={.first_sdu=320};
static void reset(ws63_native_channel *c)
{
    memset(c,0,sizeof(*c));current=c;now=100;tid=15;irq=live=tx_attached=valid_frame=retain=close_in_poll=0;
    starts=stops=unbinds=0;crypto_consumed=0;parent_alive=1;parent_result=start_result=translate_result=stop_result=AUDIO_OK;
    terminal_flags=3;terminal_result=AUDIO_OK;
    parent=(ws63_iob_parent){.acb=1,.reference={.generation=11},.peer={1,2,3,4,5,6}};
}
static void open_ready(ws63_native_channel *c)
{
    assert(ws63_native_channel_open(c,1,&wire,&parent)==AUDIO_OK && !starts && !c->owned);
    assert(ws63_native_channel_poll(c)==AUDIO_E_BUSY && starts==1 && c->owned && c->state==WS63_CHANNEL_ACQUIRING);
    valid_frame=1;assert(ws63_native_channel_poll(c)==AUDIO_OK && c->state==WS63_CHANNEL_LINK_READY);
}
int main(void)
{
    ws63_native_channel c;reset(&c);
    const audio_result transient[]={AUDIO_E_BUSY,AUDIO_E_STALE};
    for(unsigned i=0;i<2;i++)for(int consumed=0;consumed<2;consumed++) {
        reset(&c);assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
        start_result=transient[i];crypto_consumed=consumed;
        audio_result expected=consumed?(start_result==AUDIO_E_BUSY?AUDIO_E_STATE:start_result):AUDIO_E_BUSY;
        assert(ws63_native_channel_poll(&c)==expected && starts==1 && !c.owned);
        assert(c.build.admission==start_result && c.build.crypto_consumed==consumed);
        assert(ws63_native_channel_poll(&c)==expected);
        assert(starts==(consumed?1u:2u));
        if(consumed)assert(c.state==WS63_CHANNEL_FAULTED && c.needs_parent_close);
        else assert(c.state==WS63_CHANNEL_OPENING && !c.needs_parent_close);
    }
    reset(&c);
    c.state=WS63_CHANNEL_CLOSED;c.epoch=4;c.task=15;c.generation=11;
    c.wire=wire;c.parent=parent;
    ws63_native_channel before=c;
    translate_result=AUDIO_E_RESOURCE;
    assert(ws63_native_channel_open(&c,5,&c.wire,&c.parent)==AUDIO_E_RESOURCE);
    assert(!memcmp(&c,&before,sizeof(c))); /* no half-published owner */
    translate_result=AUDIO_OK;
    assert(ws63_native_channel_open(&c,5,&c.wire,&c.parent)==AUDIO_OK);
    assert(c.epoch==5 && c.plan.config.generation==11 && !c.owned && !starts);
    assert(!memcmp(&c.wire,&before.wire,sizeof(c.wire)) && !memcmp(&c.parent,&before.parent,sizeof(c.parent)));
    reset(&c);open_ready(&c);
    now+=10000000;assert(ws63_native_channel_poll(&c)==AUDIO_OK && !stops); /* no automatic stop */
    assert(ws63_native_channel_close(&c,0,0x16,1)==AUDIO_E_STALE);
    assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK && !stops);
    uint64_t deadline=c.deadline_us;++now;
    assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_E_BUSY && c.deadline_us==deadline);
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && stops==1 && c.owned);
    live=0;tx_attached=1;assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && c.native_retired && c.owned);
    tx_attached=0;assert(ws63_native_channel_poll(&c)==AUDIO_OK && !c.owned && c.state==WS63_CHANNEL_CLOSED);
    assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_E_STALE);
    assert(ws63_native_channel_open(&c,2,&wire,&parent)==AUDIO_OK); /* same parent, new operation epoch */
    assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_E_STALE);
    assert(ws63_native_channel_close(&c,2,0x16,1)==AUDIO_E_CANCELLED && c.needs_parent_close);
    assert(ws63_native_channel_poll(&c)==AUDIO_E_CANCELLED && starts==1 && c.state==WS63_CHANNEL_FAULTED);

    reset(&c);open_ready(&c);assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK);
    stop_result=AUDIO_E_RESOURCE;assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && !c.stop_submitted);
    stop_result=AUDIO_OK;assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && stops==2);
    now=c.deadline_us;assert(ws63_native_channel_poll(&c)==AUDIO_E_TIMEOUT && c.owned);
    live=0;assert(ws63_native_channel_poll(&c)==AUDIO_E_TIMEOUT && !c.owned && c.state==WS63_CHANNEL_FAULTED);
    assert(ws63_native_channel_open(&c,2,&wire,&parent)==AUDIO_E_BUSY); /* no success after late cleanup */

    reset(&c);open_ready(&c);assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK);
    live=0;now=c.deadline_us;assert(ws63_native_channel_poll(&c)==AUDIO_E_TIMEOUT && c.state==WS63_CHANNEL_FAULTED);
    reset(&c);open_ready(&c);live=0; /* remote stop, no local stop signal */
    assert(ws63_native_channel_poll(&c)==AUDIO_OK && c.state==WS63_CHANNEL_CLOSED && !stops);
    reset(&c);open_ready(&c);live=0;terminal_flags=0;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_CANCELLED && c.state==WS63_CHANNEL_FAULTED && !c.owned);
    reset(&c);open_ready(&c);terminal_result=AUDIO_E_DATA;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_DATA && c.owned);
    reset(&c);open_ready(&c);assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK);
    live=0;terminal_flags=0;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_CANCELLED && c.state==WS63_CHANNEL_FAULTED && !c.owned);
    reset(&c);open_ready(&c);parent_alive=0;
    assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK);assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && stops==1);
    live=0;assert(ws63_native_channel_poll(&c)==AUDIO_OK && c.state==WS63_CHANNEL_CLOSED);

    reset(&c);assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
    start_result=AUDIO_E_STATE;retain=1;assert(ws63_native_channel_poll(&c)==AUDIO_E_STATE && c.owned);
    assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK);
    assert(ws63_native_channel_poll(&c)==AUDIO_E_STATE && stops==1);live=0;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_STATE && !c.owned);
    reset(&c);assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
    parent.peer[0]^=1;assert(ws63_native_channel_poll(&c)==AUDIO_E_STALE && !starts && c.needs_parent_close);
    reset(&c);assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
    parent_result=AUDIO_E_STALE;assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && !starts);
    now=c.deadline_us;assert(ws63_native_channel_poll(&c)==AUDIO_E_TIMEOUT && !starts);
    reset(&c);assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY);now=c.deadline_us;valid_frame=1;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_TIMEOUT && c.state==WS63_CHANNEL_FAULTED && c.owned);
    reset(&c);assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY);live=0;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_CANCELLED && c.state==WS63_CHANNEL_FAULTED);
    reset(&c);open_ready(&c);close_in_poll=1;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && stops==1); /* async close in RX callback */
    irq=1;assert(ws63_native_channel_poll(&c)==AUDIO_E_CONTEXT);irq=0;tid=16;
    assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_E_CONTEXT);
    puts("Native channel request/completion/retention models passed; no RF or service OPEN claim");return 0;
}
