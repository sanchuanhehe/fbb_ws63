#define WS63_TEST_PARAMETER_LLCP 1
#include "service_channel_stubs.h"
int osal_printk(const char *format,...) { (void)format;return 0; }
static uint16_t parameter_opcode;
static audio_iob_wire parameter_packet;
static int parameter_pending;
audio_result ws63_native_llcp_send(uint16_t a,uint16_t op,const audio_iob_wire *w)
{
    assert(!a && !irq && tid==15);
    if(send_result)return send_result;
    ++sends;if(op==AUDIO_IOB_ESTABLISH)sent=*w;
    if(op!=AUDIO_IOB_ESTABLISH) {assert(!parameter_pending && (op==0x23 || op==0x24));parameter_pending=1;parameter_packet=*w;parameter_opcode=op;}
    return AUDIO_OK;
}
audio_result ws63_native_llcp_reject(uint16_t a,uint16_t op,uint8_t reason)
{ assert(!a && op==0x23 && reason==14 && !parameter_pending);++rejects;parameter_pending=1;parameter_opcode=3;return AUDIO_OK; }
audio_result ws63_native_llcp_tx_quiescent(uint16_t a,uint32_t g)
{ assert(!a && g && !irq && tid==15);return parameter_pending?AUDIO_E_BUSY:AUDIO_OK; }
static audio_iob_wire convert(uint16_t from,uint16_t to,const audio_iob_wire *in)
{
    uint8_t bytes[52];size_t n=0;audio_iob_wire out;
    assert(audio_iob_wire_encode(from,in,bytes,sizeof(bytes),&n)==AUDIO_OK);
    assert(audio_iob_parameters_decode(from,bytes,n,&out)==AUDIO_OK);
    out.receiver_order^=1u;
    assert(audio_iob_parameters_encode(to,&out,bytes,sizeof(bytes),&n)==AUDIO_OK);
    assert(audio_iob_wire_decode(to,bytes,n,&out)==AUDIO_OK);return out;
}
static void start_open(ws63_service_channel *s,audio_as_owner *o,uint8_t role,uint32_t gen)
{
    parameter_pending=0;observed=retired=0;setup(s,o,role,gen);radio_status.active=1;
    method(o,2,0);
    if(role)assert(ws63_service_channel_event(s,gen,WS63_LLCP_RX,34,&sent,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(s)==AUDIO_E_BUSY);
    if(!role)assert(ws63_service_channel_event(s,gen,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;assert(ws63_service_channel_poll(s)==AUDIO_E_BUSY && !s->ready && !s->tx_open);
}
static void success(void)
{
    static ws63_service_channel s;audio_as_owner o;
    start_open(&s,&o,0,80);
    assert(parameter_opcode==0x23 && parameter_pending && s.parameters.active);
    audio_iob_wire rsp=convert(0x23,0x24,&parameter_packet);
    assert(ws63_service_channel_event(&s,80,WS63_LLCP_RX,0x24,&rsp,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && !s.ready);
    parameter_pending=0;
    assert(ws63_service_channel_event(&s,80,WS63_LLCP_TX_ACK,0x23,NULL,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.ready && s.tx_open && s.parameters.labels[0].valid);
    method(&o,5,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    start_open(&s,&o,1,81);
    audio_iob_wire req=s.native.wire;req.tag=3;uint8_t bytes[52];size_t n=0;
    assert(audio_iob_parameters_encode(0x23,&req,bytes,sizeof(bytes),&n)==AUDIO_OK);
    assert(audio_iob_wire_decode(0x23,bytes,n,&req)==AUDIO_OK);
    assert(ws63_service_channel_event(&s,81,WS63_LLCP_RX,0x23,&req,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && parameter_opcode==0x24 && !s.ready);
    parameter_pending=0;
    assert(ws63_service_channel_event(&s,81,WS63_LLCP_TX_ACK,0x24,NULL,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.ready && s.parameters.labels[3].valid);
    method(&o,5,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && ws63_service_channel_unbind(&s)==AUDIO_OK);
}
static void interrupted(void)
{
    static ws63_service_channel s;audio_as_owner o;start_open(&s,&o,0,82);
    assert(parameter_pending && s.parameters.active);
    assert(ws63_service_channel_abort(&s,AUDIO_E_CANCELLED)==AUDIO_E_CANCELLED);
    (void)ws63_service_channel_poll(&s);
    assert(s.parameters.active && s.needs_parent_close && ws63_service_channel_unbind(&s)==AUDIO_E_BUSY);
    parent_alive=0;retired=1;(void)ws63_service_channel_poll(&s);
    assert(s.parameters.active); /* configuration clearing is not TX retirement */
    parameter_pending=0;(void)ws63_service_channel_poll(&s);
    assert(!s.parameters.active && !s.parameters.labels[0].valid);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
}
static void deadline_during_validation(void)
{
    static ws63_service_channel s;audio_as_owner o;parameter_pending=0;
    setup(&s,&o,0,83);radio_status.active=1;method(&o,2,0);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    assert(ws63_service_channel_event(&s,83,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;unsigned before=sends;uint64_t deadline=s.deadline_us;
    parent_capture_delay=deadline-now-1u;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    assert(now>deadline && s.deadline_us==deadline && sends==before && !parameter_pending &&
        s.parameters.active && !s.parameters.sent && s.parameters.negative);
    parent_capture_delay=0;parent_alive=0;retired=1;(void)ws63_service_channel_poll(&s);
    assert(!s.parameters.active && ws63_service_channel_unbind(&s)==AUDIO_OK);
}
int main(void)
{ success();interrupted();deadline_during_validation();puts("Service OPEN waits for actual parameter exchange/retirement: PASS (host only)");return 0; }
