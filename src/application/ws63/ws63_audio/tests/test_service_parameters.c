#define WS63_TEST_PARAMETER_LLCP 1
#include "service_channel_stubs.h"
#include "audio_ws63_profile.h"
#include "../app/audio_parameter_exercise.h"
#include <stdarg.h>
#ifdef WS63_AUDIO_IOB_PARAMETER_TIMING
static uint64_t packet_print_delay,scope_print_delay;
#endif
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
static unsigned packet_prints,scope_prints;
#endif
int osal_printk(const char *format,...)
{
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
    if(strstr(format,"IOB_PARAMETER_PACKET generation=")) {
        char text[256];va_list args;va_start(args,format);int n=vsnprintf(text,sizeof(text),format,args);va_end(args);
        assert(n>1 && (size_t)n<sizeof(text) && text[n-2]=='\r' && text[n-1]=='\n');
        ++packet_prints;
    }
    if(strstr(format,"IOB_PARAMETERS_SCOPE version="))++scope_prints;
#endif
#ifdef WS63_AUDIO_IOB_PARAMETER_TIMING
    if(strstr(format,"IOB_PARAMETER_PACKET generation="))now+=packet_print_delay;
    if(strstr(format,"IOB_PARAMETERS_SCOPE version="))now+=scope_print_delay;
#else
    (void)format;
#endif
    return 0;
}
static uint16_t parameter_opcode;
static audio_iob_wire parameter_packet;
static int parameter_pending;
static ws63_service_channel *reentry_owner;
audio_result ws63_native_llcp_send(uint16_t a,uint16_t op,const audio_iob_wire *w)
{
    assert(!a && !irq && tid==15);
    if(reentry_owner) {
        uint32_t seq=0;ws63_parameter_result receipt;
        assert(ws63_service_channel_parameters_request(reentry_owner,reentry_owner->generation,
            reentry_owner->native.epoch,w,&seq)==AUDIO_E_CONTEXT && !seq);
        assert(ws63_service_channel_parameters_take(reentry_owner,reentry_owner->generation,1,&receipt)==AUDIO_E_CONTEXT);
        assert(ws63_service_channel_event(reentry_owner,reentry_owner->generation,WS63_LLCP_TX_ACK,op,NULL,AUDIO_OK)==AUDIO_E_CONTEXT);
    }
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
    if(role) {
        /* Independent T fixture; do not borrow a previous G test's packet. */
        uint32_t instant=parent.reference.remote_tick+WS63_AUDIO_IOB_OPEN_LEAD_EVENTS*
            parent.reference.interval_ticks+AUDIO_WS63_INSTANT_PHASE_TICKS;
        assert(audio_ws63_pcm_proposal(o->ap,0,0x123456,instant,&sent)==AUDIO_OK);
        assert(ws63_service_channel_event(s,gen,WS63_LLCP_RX,34,&sent,AUDIO_OK)==AUDIO_OK);
    }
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
static audio_iob_wire request_raw(const audio_iob_wire *wire,uint8_t tag)
{
    audio_iob_wire req=*wire;uint8_t bytes[52];size_t n=0;req.tag=tag;
    assert(audio_iob_parameters_encode(0x23,&req,bytes,sizeof(bytes),&n)==AUDIO_OK);
    assert(audio_iob_wire_decode(0x23,bytes,n,&req)==AUDIO_OK);return req;
}
static void ack_parameter(ws63_service_channel *s)
{
    parameter_pending=0;
    assert(ws63_service_channel_event(s,s->generation,WS63_LLCP_TX_ACK,parameter_opcode,NULL,AUDIO_OK)==AUDIO_OK);
}
static void ready_channel(ws63_service_channel *s,audio_as_owner *o,uint8_t role,uint32_t gen)
{
    now=1000;start_open(s,o,role,gen);
    if(role) {
        audio_iob_wire req=request_raw(&s->native.wire,3);
        assert(ws63_service_channel_event(s,gen,WS63_LLCP_RX,0x23,&req,AUDIO_OK)==AUDIO_OK);
        assert(ws63_service_channel_poll(s)==AUDIO_E_BUSY && parameter_opcode==0x24);
    } else {
        audio_iob_wire rsp=convert(0x23,0x24,&parameter_packet);
        assert(ws63_service_channel_event(s,gen,WS63_LLCP_RX,0x24,&rsp,AUDIO_OK)==AUDIO_OK);
    }
    ack_parameter(s);
    assert(ws63_service_channel_poll(s)==AUDIO_OK && s->ready && !s->parameters.active && !s->parameters.finished);
}
static void release_channel(ws63_service_channel *s,audio_as_owner *o)
{
    method(o,5,0);assert(ws63_service_channel_poll(s)==AUDIO_E_BUSY);
    retired=1;assert(ws63_service_channel_poll(s)==AUDIO_OK);
    assert(ws63_service_channel_unbind(s)==AUDIO_OK);
}
static void runtime_peer(void)
{
    static ws63_service_channel s;audio_as_owner o;ready_channel(&s,&o,1,91);
    audio_iob_wire req=request_raw(&s.native.wire,3);
    /* Exact RED reproducer, then a second procedure AFTER the OPEN deadline. */
    for(unsigned i=0;i<2;i++) {
        if(i)now=s.deadline_us+1u;
        uint64_t began=now;unsigned before=sends;
        assert(ws63_service_channel_event(&s,91,WS63_LLCP_RX,0x23,&req,AUDIO_OK)==AUDIO_OK && s.parameters.active);
        uint64_t deadline=s.parameters.deadline_us;
        assert(deadline==began+2000000u);
        ++now;
        assert(ws63_service_channel_event(&s,91,WS63_LLCP_RX,0x23,&req,AUDIO_OK)==AUDIO_OK && s.parameters.deadline_us==deadline);
        assert(ws63_service_channel_poll(&s)==AUDIO_OK && parameter_pending && sends==before+1u);
        assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.parameters.active && sends==before+1u);
        ack_parameter(&s);
        assert(ws63_service_channel_poll(&s)==AUDIO_OK && !s.parameters.active && !s.parameters.finished && s.ready);
        assert(!s.parameter_result_pending); /* Passive result cannot block next REQ. */
    }
    assert(s.parameters.stats.completed==3 && s.parameters.stats.duplicates==2);
    release_channel(&s,&o);
}
static void runtime_requester(void)
{
    static ws63_service_channel s;audio_as_owner o;ready_channel(&s,&o,0,92);
    now=s.deadline_us+100u;audio_iob_wire proposal=s.native.wire;proposal.tag=4;
    uint32_t seq=0;uint32_t epoch=s.native.epoch;uint64_t began=now;
    assert(ws63_service_channel_parameters_request(&s,91,epoch,&proposal,&seq)==AUDIO_E_STALE && !seq);
    assert(ws63_service_channel_parameters_request(&s,92,epoch+1u,&proposal,&seq)==AUDIO_E_STALE && !seq);
    irq=1;assert(ws63_service_channel_parameters_request(&s,92,epoch,&proposal,&seq)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_service_channel_parameters_request(&s,92,epoch,&proposal,&seq)==AUDIO_OK && seq==2);
    assert(!parameter_pending && s.parameters.deadline_us==began+2000000u && s.deadline_us<began);
    ws63_parameter_result receipt={.sequence=999};
    assert(ws63_service_channel_parameters_take(&s,92,seq,&receipt)==AUDIO_E_BUSY && receipt.sequence==999);
    reentry_owner=&s;assert(ws63_service_channel_poll(&s)==AUDIO_OK);reentry_owner=NULL;
    assert(parameter_pending && parameter_opcode==0x23);
    audio_iob_wire rsp=convert(0x23,0x24,&parameter_packet);
    /* ACK alone and response alone do not replace quiet. */
    assert(ws63_service_channel_event(&s,92,WS63_LLCP_TX_ACK,0x23,NULL,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.parameters.active);
    assert(ws63_service_channel_event(&s,92,WS63_LLCP_RX,0x24,&rsp,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.parameters.active && !s.parameters.labels[4].valid);
    parameter_pending=0;
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.parameter_result_pending && !s.parameters.active);
    assert(s.native.epoch==epoch && s.native.wire.tag==0); /* No ISO installation. */
    uint32_t untouched=777;
    proposal.tag=5;
    assert(ws63_service_channel_parameters_request(&s,92,epoch,&proposal,&untouched)==AUDIO_E_BUSY && untouched==777);
    assert(ws63_service_channel_parameters_take(&s,92,seq+1u,&receipt)==AUDIO_E_STALE && receipt.sequence==999);
    assert(ws63_service_channel_parameters_take(&s,92,seq,&receipt)==AUDIO_OK && receipt.sequence==seq &&
        receipt.generation==92 && receipt.epoch==epoch && receipt.tag==4 && receipt.accepted && receipt.result==AUDIO_OK);
    assert(ws63_service_channel_parameters_take(&s,92,seq,&receipt)==AUDIO_E_BUSY);
    /* Late old response is ignored, and does not create another receipt. */
    assert(ws63_service_channel_event(&s,92,WS63_LLCP_RX,0x24,&rsp,AUDIO_OK)==AUDIO_OK);
    assert(!s.parameters.active && !s.parameter_result_pending && !s.fault);
    release_channel(&s,&o);
}
static void runtime_timeout(void)
{
    static ws63_service_channel s;audio_as_owner o;ready_channel(&s,&o,0,93);
    now=s.deadline_us+1u;audio_iob_wire proposal=s.native.wire;proposal.tag=4;uint32_t seq;
    assert(ws63_service_channel_parameters_request(&s,93,s.native.epoch,&proposal,&seq)==AUDIO_OK);
    uint64_t deadline=s.parameters.deadline_us;send_result=AUDIO_E_NO_CREDIT;
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && !s.parameters.sent && s.parameters.deadline_us==deadline);
    now=deadline-1u;assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.parameters.active);
    now=deadline;assert(ws63_service_channel_poll(&s)==AUDIO_OK && !s.parameters.active && s.ready);
    ws63_parameter_result receipt;
    assert(ws63_service_channel_parameters_take(&s,93,seq,&receipt)==AUDIO_OK && receipt.result==AUDIO_E_TIMEOUT && !receipt.accepted);
    assert(!s.needs_parent_close && !s.parameters.poisoned);send_result=AUDIO_OK;
    proposal.tag=5;
    assert(ws63_service_channel_parameters_request(&s,93,s.native.epoch,&proposal,&seq)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.parameters.sent);
    now=s.parameters.deadline_us;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT && s.closing && s.needs_parent_close && s.parameters.active);
    assert(ws63_service_channel_parameters_take(&s,93,seq,&receipt)==AUDIO_E_BUSY);
    parent_alive=0;retired=1;(void)ws63_service_channel_poll(&s);
    assert(s.parameters.active && ws63_service_channel_unbind(&s)==AUDIO_E_BUSY);
    parameter_pending=0;(void)ws63_service_channel_poll(&s);
    assert(ws63_service_channel_parameters_take(&s,93,seq,&receipt)==AUDIO_OK && receipt.result==AUDIO_E_TIMEOUT && !receipt.accepted);
    assert(!s.parameters.active && ws63_service_channel_unbind(&s)==AUDIO_OK);
}
static void runtime_stop(void)
{
    for(unsigned publish=0;publish<2;publish++) {
        static ws63_service_channel s;audio_as_owner o;ready_channel(&s,&o,0,94);
        assert(ws63_service_channel_media(&s,1,&(audio_callbacks){.receive=receive,.sent=sent_pcm})==AUDIO_OK);
        uint8_t start[3]={3,1,2},answer[6];uint16_t length=sizeof(answer);
        assert(!audio_as_owner_method(&o,94,17,0,start,3,answer,&length));
        assert(ws63_service_channel_poll(&s)==AUDIO_OK && o.streaming==2);
        assert(ws63_service_channel_source_start(&s,1)==AUDIO_OK && o.streaming==3);
        audio_iob_wire proposal=s.native.wire;proposal.tag=4;uint32_t seq;
        assert(ws63_service_channel_parameters_request(&s,94,s.native.epoch,&proposal,&seq)==AUDIO_OK);
        if(publish)assert(ws63_service_channel_poll(&s)==AUDIO_OK && parameter_pending);
        method(&o,4,0);
        (void)ws63_service_channel_poll(&s);
        ws63_parameter_result receipt;
        if(publish) {
            assert(s.parameters.active && s.needs_parent_close && o.inflight && !s.ready);
            assert(ws63_service_channel_parameters_take(&s,94,seq,&receipt)==AUDIO_E_BUSY);
            parent_alive=0;retired=1;(void)ws63_service_channel_poll(&s);
            assert(s.parameters.active && o.inflight);
            parameter_pending=0;(void)ws63_service_channel_poll(&s);
            assert(!s.parameters.active && !o.inflight && o.completed_result==AUDIO_E_CANCELLED);
            assert(ws63_service_channel_parameters_take(&s,94,seq,&receipt)==AUDIO_OK && receipt.result==AUDIO_E_CANCELLED);
            assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
        } else {
            assert(!s.parameters.active && !s.needs_parent_close && !o.inflight && o.completed_result==AUDIO_OK);
            assert(ws63_service_channel_parameters_take(&s,94,seq,&receipt)==AUDIO_OK && receipt.result==AUDIO_E_CANCELLED && !receipt.accepted);
            release_channel(&s,&o);
        }
    }
}
static void runtime_reject(void)
{
    static ws63_service_channel s;audio_as_owner o;ready_channel(&s,&o,1,95);
    now=s.deadline_us+1u;audio_iob_wire proposal=s.native.wire;proposal.tag=4;++proposal.first_sdu;
    audio_iob_wire req=request_raw(&proposal,4);
    assert(ws63_service_channel_event(&s,95,WS63_LLCP_RX,0x23,&req,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && parameter_opcode==3 && parameter_pending && !s.parameters.labels[4].valid);
    ack_parameter(&s);
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && !s.parameters.active && !s.fault && !s.needs_parent_close);
    release_channel(&s,&o);
    ready_channel(&s,&o,0,96);proposal=s.native.wire;proposal.tag=4;uint32_t seq;
    assert(ws63_service_channel_parameters_request(&s,96,s.native.epoch,&proposal,&seq)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && parameter_pending);
    assert(ws63_service_channel_event(&s,96,WS63_LLCP_PEER_REJECT,0x23,NULL,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.parameters.active);
    parameter_pending=0;
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.parameter_result_pending && !s.parameters.labels[4].valid);
    ws63_parameter_result receipt;
    assert(ws63_service_channel_parameters_take(&s,96,seq,&receipt)==AUDIO_OK && receipt.result==AUDIO_E_UNSUPPORTED && !receipt.accepted);
    release_channel(&s,&o);
}
static void warm_stream(ws63_service_channel *s,audio_as_owner *o,uint32_t stream)
{
    audio_callbacks cb={.receive=receive,.sent=sent_pcm};
    assert(ws63_service_channel_media(s,stream,&cb)==AUDIO_OK);
    uint8_t start[3]={3,1,2},answer[6];uint16_t n=sizeof(answer);
    assert(!audio_as_owner_method(o,o->generation,17,0,start,3,answer,&n));
    assert(ws63_service_channel_poll(s)==AUDIO_OK);
    assert(ws63_service_channel_source_start(s,stream)==AUDIO_OK);
    uint8_t pcm[320]={0};
    for(unsigned i=1;i<=4;i++) {
        now+=10000;
        assert(ws63_service_channel_submit(s,stream,i,pcm,320,now+10000)==AUDIO_OK);
        tx_done=1;assert(ws63_service_channel_poll(s)==AUDIO_OK);
        assert(audio_periodic_push(&s->rx,stream,i,pcm,320,now,now+10000)==AUDIO_OK);
    }
    assert(s->tx_startup_count==4 && s->rx.stats.delivered==4);
}
static void exercise(void)
{
    static ws63_service_channel s;audio_as_owner o;ready_channel(&s,&o,0,97);
    audio_parameter_exercise x={0};audio_iob_wire old=s.native.wire;
    assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_OK && !x.used);
    for(uint32_t stream=1;stream<=3;stream++) {
        warm_stream(&s,&o,stream);
        uint64_t armed=now;
        assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_OK);
        if(stream<=2) {
            assert(x.used==stream && x.armed && !x.pending);
            audio_parameter_exercise_record *r=&x.records[stream-1u];
            assert(r->eligible_us==armed+AUDIO_PARAMETER_EXERCISE_DELAY_US);
#ifdef WS63_AUDIO_IOB_PARAMETER_PHASE_MS
            assert(r->armed_us==armed);
#endif
            now=r->eligible_us-1u;assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_OK && !s.parameters.active);
            ++now;assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_OK && x.pending && !parameter_pending);
            assert(r->sequence==stream+1u && r->tag==stream && r->startup_returns==4 && r->periodic_delivered==4);
            assert(ws63_service_channel_poll(&s)==AUDIO_OK && parameter_pending);
            /* PCM continues while the real control owner waits for response. */
            uint8_t pcm[320]={0};
            for(unsigned i=5;i<=8;i++) {
                now+=10000;
                assert(ws63_service_channel_submit(&s,stream,i,pcm,320,now+10000)==AUDIO_OK);
                tx_done=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
                assert(audio_periodic_push(&s.rx,stream,i,pcm,320,now,now+10000)==AUDIO_OK);
                assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_OK && x.pending);
            }
            audio_iob_wire rsp=convert(0x23,0x24,&parameter_packet);
            assert(ws63_service_channel_event(&s,97,WS63_LLCP_RX,0x24,&rsp,AUDIO_OK)==AUDIO_OK);
            ack_parameter(&s);assert(ws63_service_channel_poll(&s)==AUDIO_OK);
            assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_OK && !x.pending && !s.parameter_result_pending);
            assert(r->finished && r->accepted && r->result==AUDIO_OK && r->finished_us<r->deadline_us);
            assert(!memcmp(&old,&s.native.wire,sizeof(old)) && s.native.epoch==r->epoch);
        } else assert(x.used==2 && !x.pending && !x.armed && !s.parameters.active);
        method(&o,4,0);assert(ws63_service_channel_poll(&s)==AUDIO_OK);
    }
    assert(audio_parameter_exercise_report(&x,&s)==AUDIO_E_BUSY && !x.reported);
    method(&o,5,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
    assert(audio_parameter_exercise_report(&x,&s)==AUDIO_OK && x.reported);
    assert(audio_parameter_exercise_report(&x,&s)==AUDIO_OK && x.used==2);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
}
static void exercise_stop(void)
{
    static ws63_service_channel s;audio_as_owner o;ready_channel(&s,&o,0,98);warm_stream(&s,&o,1);
    audio_parameter_exercise x={0};assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_OK && x.armed);
    now=x.records[0].eligible_us;assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_OK && x.pending);
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && parameter_pending);
    method(&o,4,0);(void)ws63_service_channel_poll(&s);
    assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_OK && x.pending);
    assert(audio_parameter_exercise_report(&x,&s)==AUDIO_E_BUSY);
    parent_alive=0;retired=1;(void)ws63_service_channel_poll(&s);
    assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_OK && x.pending);
    parameter_pending=0;(void)ws63_service_channel_poll(&s);
    assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_OK && !x.pending);
    assert(x.records[0].result==AUDIO_E_CANCELLED && !x.records[0].accepted);
    assert(audio_parameter_exercise_report(&x,&s)==AUDIO_OK && ws63_service_channel_unbind(&s)==AUDIO_OK);
}
static void exercise_retry(void)
{
    static ws63_service_channel s;audio_as_owner o;ready_channel(&s,&o,0,99);warm_stream(&s,&o,1);
    audio_parameter_exercise x={0};irq=1;assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_E_CONTEXT && !x.used);irq=0;
    assert(audio_parameter_exercise_poll(&x,&s,0)==AUDIO_E_DATA && !x.used);
    assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_OK && x.armed);
    assert(audio_parameter_exercise_poll(&x,&s,now-1u)==AUDIO_E_DATA && x.armed);
    now=x.records[0].eligible_us;s.parent_update_pending=1;
    assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_OK && x.armed && !s.parameters.active);
    uint64_t eligibility=x.records[0].eligible_us;
    now=eligibility+1000000u;
    assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_E_TIMEOUT && !x.pending && !x.armed && !s.parameters.active);
    assert(x.records[0].eligible_us==eligibility && !x.records[0].sequence && !x.records[0].accepted);
    s.parent_update_pending=0;method(&o,4,0);assert(ws63_service_channel_poll(&s)==AUDIO_OK);
    release_channel(&s,&o);
}
static void exercise_phase_overflow(void)
{
    static ws63_service_channel s;audio_as_owner o;ready_channel(&s,&o,0,101);warm_stream(&s,&o,1);
    audio_parameter_exercise x={0};uint64_t saved=now;
    now=UINT64_MAX-AUDIO_PARAMETER_EXERCISE_DELAY_US-1000000u+1u;
    assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_E_DATA && !x.used && !x.armed && !s.parameters.active);
    /* Only the local rejected exercise clock changed; no channel request or
     * shared native timer was called. Discard it before restoring the fixture. */
    now=saved;method(&o,4,0);assert(ws63_service_channel_poll(&s)==AUDIO_OK);release_channel(&s,&o);
}
static void exercise_phase_cancel(void)
{
    static ws63_service_channel s;audio_as_owner o;ready_channel(&s,&o,0,102);warm_stream(&s,&o,1);
    audio_parameter_exercise x={0};assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_OK && x.armed);
    uint64_t eligible=x.records[0].eligible_us;
    method(&o,4,0);assert(ws63_service_channel_poll(&s)==AUDIO_OK);
    assert(audio_parameter_exercise_poll(&x,&s,now)==AUDIO_OK && !x.armed && !x.pending);
    assert(x.records[0].finished && x.records[0].result==AUDIO_E_CANCELLED &&
        x.records[0].eligible_us==eligible && !x.records[0].sequence && !s.parameters.active);
    release_channel(&s,&o);
}
#ifdef WS63_AUDIO_IOB_PARAMETER_TIMING
static void timing(void)
{
    static ws63_service_channel s;audio_as_owner o;packet_print_delay=7000;scope_print_delay=8000;
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
    const uint64_t packet_cost=0,scope_cost=0;
#else
    const uint64_t packet_cost=7000,scope_cost=8000;
#endif
    ready_channel(&s,&o,0,100);
    ws63_parameter_timing *t=&s.parameter_timing;
    assert(t->bucket[0][0].calls==2 && t->bucket[0][0].valid==2 && t->bucket[0][0].minimum_us==packet_cost &&
        t->bucket[0][0].total_us==2*packet_cost && t->bucket[0][0].maximum.after_us-t->bucket[0][0].maximum.before_us==packet_cost);
    assert(t->bucket[1][0].calls==1 && t->bucket[1][0].total_us==scope_cost && t->bucket[2][0].calls==2);
    warm_stream(&s,&o,1);uint32_t seq;audio_iob_wire proposal=s.native.wire;proposal.tag=4;
    uint64_t requested=now;
    assert(ws63_service_channel_parameters_request(&s,100,s.native.epoch,&proposal,&seq)==AUDIO_OK);
    parent_capture_delay=300;
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && parameter_pending);
    audio_iob_wire rsp=convert(0x23,0x24,&parameter_packet);
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
    uint8_t expected[52];size_t length=0;
    assert(audio_iob_wire_encode(0x24,&rsp,expected,sizeof(expected),&length)==AUDIO_OK && length==52);
#endif
    assert(ws63_service_channel_event(&s,100,WS63_LLCP_RX,0x24,&rsp,AUDIO_OK)==AUDIO_OK);
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
    memset(&rsp,0,sizeof(rsp)); /* Report must not borrow the event argument. */
    assert(s.parameter_trace.used==5 && !memcmp(s.parameter_trace.record[4].value.bytes,expected,52));
#endif
    ack_parameter(&s);assert(ws63_service_channel_poll(&s)==AUDIO_OK);
    ws63_parameter_result receipt;
    assert(ws63_service_channel_parameters_take(&s,100,seq,&receipt)==AUDIO_OK && receipt.accepted && receipt.result==AUDIO_OK);
    assert(s.parameters.deadline_us==requested+2000000u); /* Observer cannot extend it. */
    assert(t->bucket[0][1].calls==2 && t->bucket[0][1].total_us==2*packet_cost && t->bucket[1][1].total_us==scope_cost);
    assert(t->bucket[2][1].calls==2 && t->bucket[2][1].valid==2 && t->bucket[2][1].total_us==600 &&
        t->bucket[2][1].maximum.after_us-t->bucket[2][1].maximum.before_us==300);
    assert(t->bucket[0][1].maximum.stream==1 && t->bucket[0][1].maximum.sequence==seq &&
        t->bucket[0][1].maximum.tag==4 && t->bucket[0][1].maximum.media==3);
    assert(ws63_service_channel_parameter_timing_report(&s)==AUDIO_E_BUSY && !t->reported);
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
    assert(!packet_prints && !scope_prints && s.parameter_trace.used==6);
    assert(ws63_service_channel_parameter_trace_report(&s)==AUDIO_E_BUSY && !s.parameter_trace.reported);
#endif
    parent_capture_delay=0;method(&o,4,0);assert(ws63_service_channel_poll(&s)==AUDIO_OK);release_channel(&s,&o);
    irq=1;assert(ws63_service_channel_parameter_timing_report(&s)==AUDIO_E_CONTEXT && !t->reported);irq=0;
    assert(ws63_service_channel_parameter_timing_report(&s)==AUDIO_OK && t->reported);
    assert(ws63_service_channel_parameter_timing_report(&s)==AUDIO_OK);
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
    irq=1;assert(ws63_service_channel_parameter_trace_report(&s)==AUDIO_E_CONTEXT);irq=0;
    tid=16;assert(ws63_service_channel_parameter_trace_report(&s)==AUDIO_E_CONTEXT);tid=15;
    assert(ws63_service_channel_parameter_trace_report(&s)==AUDIO_OK);
    assert(packet_prints==4 && scope_prints==2 && s.parameter_trace.reported);
    assert(ws63_service_channel_parameter_trace_report(&s)==AUDIO_OK && packet_prints==4 && scope_prints==2);
#endif
    /* Bad measurements/saturation affect only evidence, not protocol state. */
    ws63_parameter_timing isolated={0};ws63_parameter_time_sample sample={.before_us=100,.media=3};
    ws63_parameter_timing_record(&isolated,0,&sample,90,AUDIO_E_TIMEOUT);
    assert(isolated.bucket[0][1].invalid==1 && !isolated.bucket[0][1].valid);
    sample.before_us=0;ws63_parameter_timing_record(&isolated,0,&sample,100,AUDIO_OK);
    assert(isolated.bucket[0][1].invalid==2 && !isolated.bucket[0][1].valid);
    ws63_parameter_timing_record(&isolated,6,&sample,100,AUDIO_OK);assert(isolated.invalid_stage==1);
    sample.before_us=100;isolated.bucket[0][1].calls=UINT32_MAX;
    ws63_parameter_timing_record(&isolated,0,&sample,110,AUDIO_OK);
    assert(isolated.bucket[0][1].calls==UINT32_MAX && isolated.bucket[0][1].saturated);
    isolated.bucket[1][1].total_us=UINT64_MAX;
    ws63_parameter_timing_record(&isolated,1,&sample,110,AUDIO_OK);
    assert(isolated.bucket[1][1].saturated && isolated.bucket[1][1].invalid==1 && !isolated.bucket[1][1].valid);
    assert(!s.fault && receipt.accepted); /* Observations never synthesize errors. */
}
#endif
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
static void trace_overflow(void)
{
    static ws63_service_channel s;audio_as_owner o;ready_channel(&s,&o,0,101);warm_stream(&s,&o,1);
    /* Exhaust observation storage, independently of all native/media pools. */
    s.parameter_trace.used=16;
    uint32_t seq;audio_iob_wire proposal=s.native.wire;proposal.tag=4;
    uint64_t requested=now;
    assert(ws63_service_channel_parameters_request(&s,101,s.native.epoch,&proposal,&seq)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && parameter_pending);
    audio_iob_wire rsp=convert(0x23,0x24,&parameter_packet);
    assert(ws63_service_channel_event(&s,101,WS63_LLCP_RX,0x24,&rsp,AUDIO_OK)==AUDIO_OK);
    ack_parameter(&s);assert(ws63_service_channel_poll(&s)==AUDIO_OK);
    ws63_parameter_result receipt;
    assert(ws63_service_channel_parameters_take(&s,101,seq,&receipt)==AUDIO_OK && receipt.accepted);
    assert(s.parameter_trace.overflow==3 && s.parameter_trace.used==16 && !s.fault);
    assert(s.parameters.deadline_us==requested+2000000u && !packet_prints && !scope_prints);
    method(&o,4,0);assert(ws63_service_channel_poll(&s)==AUDIO_OK);release_channel(&s,&o);
}
#endif
static void runtime_execution_scope(void)
{
    static ws63_service_channel s;audio_as_owner o;
    for(unsigned side=0;side<2;side++)for(unsigned change=0;change<3;change++) {
        uint32_t gen=110u+side*3u+change;
        ready_channel(&s,&o,(uint8_t)side,gen);
        audio_iob_wire proposal=s.native.wire;proposal.tag=4;
        /* Standard encodable, identical traffic, but outside the actual
         * phase-only installer. The translation stub intentionally accepts
         * these shapes so the real service validator must enforce its scope. */
        if(change==0){++proposal.first_max_time;++proposal.event_interval;}
        if(change==1){++proposal.second_max_time;++proposal.event_interval;}
        if(change==2){proposal.first_frame=proposal.second_frame=1;}
        unsigned before=sends;audio_iob_wire installed=s.native.wire;
        if(!side) {
            uint32_t sequence=0;ws63_parameter_result result;
            assert(ws63_service_channel_parameters_request(&s,gen,s.native.epoch,&proposal,&sequence)==AUDIO_OK);
            assert(ws63_service_channel_poll(&s)==AUDIO_OK);
            if(parameter_pending || sends!=before)fprintf(stderr,"scope RED change=%u published=%d sends=%u previous=%u\n",change,parameter_pending,sends,before);
            assert(!parameter_pending && sends==before && !s.parameters.labels[4].valid);
            /* Rejection is asynchronous too: the next normal Host pass
             * retires the unsent negative transaction before take(). */
            assert(ws63_service_channel_poll(&s)==AUDIO_OK);
            assert(ws63_service_channel_parameters_take(&s,gen,sequence,&result)==AUDIO_OK &&
                result.result==AUDIO_E_UNSUPPORTED && !result.accepted);
        } else {
            audio_iob_wire request=request_raw(&proposal,4);
            assert(ws63_service_channel_event(&s,gen,WS63_LLCP_RX,0x23,&request,AUDIO_OK)==AUDIO_OK);
            assert(ws63_service_channel_poll(&s)==AUDIO_OK && parameter_pending &&
                parameter_opcode==3 && !s.parameters.labels[4].valid);
            ack_parameter(&s);assert(ws63_service_channel_poll(&s)==AUDIO_OK);
        }
        assert(!s.fault && !s.needs_parent_close && s.ready &&
            !memcmp(&s.native.wire,&installed,sizeof(installed)));
        release_channel(&s,&o);
    }
}
int main(int argc,char **argv)
{
    if(argc==1){success();interrupted();deadline_during_validation();}
    else if(!strcmp(argv[1],"peer"))runtime_peer();
    else if(!strcmp(argv[1],"requester"))runtime_requester();
    else if(!strcmp(argv[1],"timeout"))runtime_timeout();
    else if(!strcmp(argv[1],"stop"))runtime_stop();
    else if(!strcmp(argv[1],"reject"))runtime_reject();
    else if(!strcmp(argv[1],"scope"))runtime_execution_scope();
    else if(!strcmp(argv[1],"exercise"))exercise();
    else if(!strcmp(argv[1],"exercise-stop"))exercise_stop();
    else if(!strcmp(argv[1],"exercise-retry"))exercise_retry();
    else if(!strcmp(argv[1],"exercise-phase-overflow"))exercise_phase_overflow();
    else if(!strcmp(argv[1],"exercise-phase-cancel"))exercise_phase_cancel();
#ifdef WS63_AUDIO_IOB_PARAMETER_TIMING
    else if(!strcmp(argv[1],"timing"))timing();
#endif
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
    else if(!strcmp(argv[1],"trace-overflow"))trace_overflow();
#endif
    else assert(0 && "unknown test");
    puts("Service parameter ownership: PASS (host model only)");return 0;
}
