/* Shared device-boundary model for consumer/session tests, not RF evidence. */
#ifndef SERVICE_CHANNEL_STUBS_H
#define SERVICE_CHANNEL_STUBS_H
/* Real service owner + consumer + PCM assembler; only native device boundaries
 * are stubbed. No simulated callback is claimed as a hardware completion. */
#include "ws63_service_channel.h"
#include "ws63_native_tx.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static uint16_t test_sdu=320;
static uint32_t test_period=10000;
static uint64_t now=1000;
#ifdef WS63_TEST_SELECTION_CLOCK
static uint64_t selection_clock_values[3];
static unsigned selection_clock_count,selection_clock_at;
#endif
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
static uint64_t guard_delay[4];
static unsigned guard_clock_reads,guard_clock_fault,guard_fault_after_control;
#endif
static uint64_t parent_capture_delay,parent_reference_future,translated_us;
static int project_parent_time,refresh_parent_time;
static unsigned open_probe_calls;
static audio_result open_probe_result;
static long tid=15;
static int irq,parent_alive=1,observed,retired,tx_live,construct_blocked;
static unsigned sends,opens,closes,tx_opens,tx_closes,delivered,rejects;
static audio_result send_result,tx_result,reject_result;
static ws63_iob_parent parent;
static audio_iob_wire sent;
static ws63_llcp_tx_token model_control_token;
static uint32_t model_control_serial;
static uint16_t model_control_opcode;
static unsigned model_control_held,model_control_acked,model_delivery_mismatch;
static audio_result model_release_result;
static ws63_native_rx_callback native_rx;
static void *native_user;
static uint32_t rx_epoch,tx_ticket;
static ws63_iob_sync_status radio_status;
static audio_result rx_clock_result=AUDIO_E_BUSY;
static ws63_radio_event_time rx_remote;
static audio_radio_instant rx_local;
static unsigned rx_clock_calls;
static unsigned rx_task_calls;
static audio_result rx_task_result=AUDIO_E_BUSY;
static ws63_radio_task_sample rx_task_sample;
static uint64_t rx_task_delay; /* wall-clock wait inside the device-clock fixture */
#ifdef WS63_AUDIO_PCM_RX_ADMISSION_TRACE
static uint64_t rx_project_delay;
#endif
audio_result ws63_native_llcp_task_clock(uint16_t acb,uint32_t generation,ws63_radio_task_sample *out)
{
    assert(!irq && tid==15 && !acb && generation && out);++rx_task_calls;
    if(rx_task_result==AUDIO_OK)*out=rx_task_sample;
    now+=rx_task_delay;
#ifdef WS63_AUDIO_PCM_RX_ADMISSION_TRACE
    now+=rx_project_delay;
#endif
    return rx_task_result;
}
#if defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
static ws63_task_clock_capture rx_task_capture;
audio_result ws63_native_llcp_task_clock_observed(uint16_t acb,uint32_t generation,
    ws63_radio_task_sample *out,ws63_task_clock_capture *capture)
{
    audio_result r=ws63_native_llcp_task_clock(acb,generation,out);
    if(capture)*capture=rx_task_capture;
    return r;
}
#ifdef WS63_AUDIO_PCM_RX_CLOCK_BUDGET
audio_result ws63_native_llcp_task_clock_rx_budgeted(uint16_t acb,uint32_t generation,
    ws63_radio_task_sample *out,ws63_task_clock_capture *capture)
{ return ws63_native_llcp_task_clock_observed(acb,generation,out,capture); }
#endif
#ifdef WS63_AUDIO_PCM_CLOCK_DEADLINE
audio_result ws63_native_llcp_task_clock_budgeted(uint16_t acb,uint32_t generation,
    ws63_radio_task_sample *out,ws63_task_clock_capture *capture)
{ return ws63_native_llcp_task_clock_observed(acb,generation,out,capture); }
#endif
#endif
audio_result ws63_native_llcp_event_time(uint16_t acb,uint32_t generation,audio_radio_instant local,ws63_radio_event_time *out)
{
    assert(!irq && tid==15 && !acb && generation && local.fine_us<125);++rx_clock_calls;rx_local=local;
    if(rx_clock_result==AUDIO_OK)*out=rx_remote;
    return rx_clock_result;
}
audio_result ws63_native_iob_sync_status(uint16_t h,uint32_t g,ws63_iob_sync_status *out)
{
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
    now+=guard_delay[3];
#endif
    assert(!irq && h==3 && out);*out=radio_status;out->generation=g;return AUDIO_OK;
}
static int tx_paused,tx_inflight,tx_done;
static ws63_native_tx_drain drain_token;
static unsigned drain_held,drain_serial,drain_started,drain_ended,drain_collisions,drain_callback_blocks;
static uint64_t sent_delay;
static ws63_native_tx_result test_returns[WS63_TX_CREDITS+1];
static unsigned test_return_count,test_return_cursor;
static unsigned tx_delivered;
uint64_t uapi_tcxo_get_us(void) {
#ifdef WS63_TEST_SELECTION_CLOCK
    if(selection_clock_at<selection_clock_count)now=selection_clock_values[selection_clock_at++];
#endif
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
    ++guard_clock_reads;
    if(guard_clock_fault){unsigned f=guard_clock_fault;guard_clock_fault=0;return f==1?0:now-1;}
#endif
    return now;
}
int osal_in_interrupt(void) { return irq; }
long osal_get_current_tid(void) { return tid; }
int ws63_native_llcp_parent_alive(uint16_t a,uint32_t g) { assert(a==0 && g);return parent_alive; }
#ifdef WS63_TEST_REAL_NATIVE_RX
#include "service_native_rx_fixture.h"
#else
audio_result ws63_native_iob_init(ws63_native_rx_callback cb,void *u) { native_rx=cb;native_user=u;return AUDIO_OK; }
static uint32_t rx_drain_serial,rx_drain_pause_epoch;
static unsigned rx_drain_held,rx_drain_paused,rx_drain_pending;
static ws63_native_rx_drain rx_drain_token;
audio_result ws63_native_iob_rx_pause(uint16_t h,uint32_t g)
{ assert(h==3 && g && !irq);if(!rx_drain_paused)rx_drain_pause_epoch=rx_epoch;rx_drain_paused=1;return AUDIO_OK; }
audio_result ws63_native_iob_rx_drain_begin(uint16_t h,uint32_t g,unsigned kind,ws63_native_rx_drain *out)
{
    assert(h==3 && g && !irq && tid==15 && out && kind==WS63_RX_DRAIN_STOP);
    if(rx_drain_held)return AUDIO_E_BUSY;
    rx_drain_held=rx_drain_paused=1;
    *out=rx_drain_token=(ws63_native_rx_drain){.generation=g,.cookie=1,.sequence=++rx_drain_serial,
        .epoch=rx_epoch,.handle=h,.kind=(uint8_t)kind};return AUDIO_OK;
}
audio_result ws63_native_iob_rx_drain_quiescent(const ws63_native_rx_drain *t)
{
    assert(t && !irq && tid==15 && rx_drain_held && rx_drain_paused);
    assert(t->cookie==rx_drain_token.cookie && t->sequence==rx_drain_token.sequence && t->generation==rx_drain_token.generation);
    return rx_drain_pending?AUDIO_E_BUSY:AUDIO_OK;
}
audio_result ws63_native_iob_rx_drain_end(const ws63_native_rx_drain *t,int resume)
{
    assert(!resume);audio_result r=ws63_native_iob_rx_drain_quiescent(t);
    if(r==AUDIO_OK)rx_drain_held=0;
    return r;
}
audio_result ws63_native_iob_rx_resume(uint16_t h,uint32_t g)
{
    assert(h==3 && g && !irq && tid==15);
    if(rx_drain_held)return AUDIO_E_BUSY;
    if(rx_drain_paused && rx_epoch<=rx_drain_pause_epoch)return AUDIO_E_STALE;
    rx_drain_paused=0;return AUDIO_OK;
}
audio_result ws63_native_iob_rx_epoch(uint16_t h,uint32_t g,uint32_t epoch)
{ assert(h==3 && g && epoch>rx_epoch);rx_epoch=epoch;return AUDIO_OK; }
#endif
audio_result ws63_native_llcp_parent(uint16_t a,uint32_t g,ws63_iob_parent *p)
{
    assert(a==0 && g);now+=parent_capture_delay;
    if(refresh_parent_time)parent.reference.observed_us=now+parent_reference_future;
    *p=parent;p->reference.generation=g;return AUDIO_OK;
}
audio_result ws63_native_llcp_parent_validate(const ws63_iob_parent *p,audio_radio_reference *r)
{ assert(!irq && tid==15 && p);*r=p->reference;return parent_alive?AUDIO_OK:AUDIO_E_STATE; }
static ws63_parent_live_failure parent_failure;
static audio_result parent_failure_read=AUDIO_E_BUSY;
audio_result ws63_native_llcp_parent_failure(uint16_t a,uint32_t g,ws63_parent_live_failure *out)
{
    assert(!irq && !a && g && out);
    if(parent_failure_read==AUDIO_OK)*out=parent_failure;
    return parent_failure_read;
}
audio_result ws63_native_llcp_open_probe(uint16_t a,uint32_t g,ws63_open_map_probe *out)
{
    assert(!irq && tid==15 && !a && g && out);++open_probe_calls;
    if(open_probe_result!=AUDIO_OK)return open_probe_result;
    *out=(ws63_open_map_probe){.captured_us=now,.generation=g,.role=parent.reference.role,
        .live=(uint8_t)parent_alive,.ready=AUDIO_E_BUSY,.timeline_fault=AUDIO_E_BUSY,
        .map_check_valid=1,.map_reference_result=AUDIO_E_BUSY,.map_record_result=AUDIO_E_BUSY};
    return AUDIO_OK;
}
#if !defined(WS63_TEST_CUSTOM_IOB_STATS) && !defined(WS63_TEST_REAL_NATIVE_RX)
void ws63_native_iob_stats(ws63_native_stats *out) { memset(out,0,sizeof(*out)); }
#endif
#ifdef WS63_AUDIO_PCM_SECURE
static audio_result secure_result;
static unsigned model_child_secure_checks;
audio_result ws63_native_iob_secure(uint16_t h,uint32_t generation)
{
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
    now+=guard_delay[2];
#endif
    assert(h==3 && generation && !irq && tid==15);++model_child_secure_checks;return secure_result;
}
#endif
#ifndef WS63_TEST_PARAMETER_LLCP
audio_result ws63_native_llcp_send(uint16_t a,uint16_t op,const audio_iob_wire *w)
{ assert(!a && op==AUDIO_IOB_ESTABLISH);if(send_result)return send_result;++sends;sent=*w;return AUDIO_OK; }
audio_result ws63_native_llcp_reject(uint16_t a,uint16_t op,uint8_t reason)
{ assert(!a && op==AUDIO_IOB_ESTABLISH && reason==14);if(reject_result)return reject_result;++rejects;return AUDIO_OK; }
#endif
audio_result ws63_native_llcp_send_owned(uint16_t acb,uint32_t gen,uint32_t scope,uint32_t procedure,
    uint16_t opcode,const audio_iob_wire *w,uint64_t deadline,ws63_llcp_tx_token *out)
{
    assert(!model_control_held && gen && scope && procedure && deadline>now);
    audio_result r=ws63_native_llcp_send(acb,opcode,w);if(r!=AUDIO_OK)return r;
    *out=model_control_token=(ws63_llcp_tx_token){gen,scope,procedure,++model_control_serial};
    model_control_opcode=opcode;model_control_held=1;model_control_acked=0;return AUDIO_OK;
}
audio_result ws63_native_llcp_reject_owned(uint16_t acb,uint32_t gen,uint32_t scope,uint32_t procedure,
    uint16_t opcode,uint8_t reason,uint64_t deadline,ws63_llcp_tx_token *out)
{
    assert(!model_control_held && gen && scope && procedure && deadline>now);
    audio_result r=ws63_native_llcp_reject(acb,opcode,reason);if(r!=AUDIO_OK)return r;
    *out=model_control_token=(ws63_llcp_tx_token){gen,scope,procedure,++model_control_serial};
    model_control_opcode=3;model_control_held=1;model_control_acked=0;return AUDIO_OK;
}
audio_result ws63_native_llcp_release_owned(uint16_t acb,const ws63_llcp_tx_token *token)
{
    assert(!acb && !irq && tid==15 && token);
    if(model_release_result)return model_release_result;
    if(!model_control_held || memcmp(token,&model_control_token,sizeof(*token)))return AUDIO_E_STALE;
    if(parent_alive && !model_control_acked)return AUDIO_E_BUSY;
    model_control_held=0;return AUDIO_OK;
}
audio_result ws63_native_llcp_open_map_release(uint16_t acb,const ws63_llcp_tx_token *token)
{ assert(!acb && !irq && tid==15 && observed && !model_control_held && token->serial &&
    token->generation==model_control_token.generation && token->scope==model_control_token.scope);
  return AUDIO_OK; }
audio_result ws63_native_llcp_delivery(uint16_t acb,uint32_t gen,ws63_llcp_delivery *out)
{
    assert(!acb && !irq && tid==15 && model_control_held && gen==model_control_token.generation);
    *out=(ws63_llcp_delivery){.token=model_control_token,.opcode=model_control_opcode,
        .association=WS63_LLCP_ASSOC_NATIVE_ACK,.owned=1};
    out->token.serial+=model_delivery_mismatch;model_control_acked=1;return AUDIO_OK;
}
#ifndef WS63_TEST_CUSTOM_LLCP_QUIESCENT
audio_result ws63_native_llcp_quiescent(uint16_t acb,uint32_t gen)
{ assert(!acb && gen && !irq && tid==15);return parent_alive?AUDIO_E_BUSY:AUDIO_OK; }
#endif
audio_result ws63_native_iob_translate(const audio_iob_wire *w,const ws63_iob_parent *p,uint64_t t,ws63_native_iob_start_plan *out)
{
    assert(w->first_sdu==test_sdu && w->second_sdu==test_sdu && p->reference.generation && (project_parent_time || t==now));
    translated_us=t;
    if(project_parent_time) {
        audio_radio_instant projected;
        audio_result r=audio_radio_project(&p->reference,p->reference.generation,t,w->instant,0,&projected);
        if(r!=AUDIO_OK)return r;
    }
    memset(out,0,sizeof(*out));return AUDIO_OK;
}
audio_result ws63_native_channel_open(ws63_native_channel *c,uint32_t epoch,const audio_iob_wire *w,const ws63_iob_parent *p)
{
    assert(!c->owned && epoch>c->epoch && w->first_sdu==test_sdu && p->reference.generation);
    ++opens;*c=(ws63_native_channel){.state=WS63_CHANNEL_OPENING,.epoch=epoch,
        .generation=p->reference.generation,.handle=3,.wire=*w,.plan={.phase_us=2500}};return AUDIO_OK;
}
static audio_result model_native_poll(ws63_native_channel *c,int control_only)
{
    if(c->state==WS63_CHANNEL_OPENING && !construct_blocked) {
#ifdef WS63_TEST_REAL_NATIVE_RX
        model_rx_bind(c);
#endif
        c->owned=1;c->state=WS63_CHANNEL_ACQUIRING;
    }
#ifdef WS63_TEST_REAL_NATIVE_RX
    assert((control_only?ws63_native_iob_poll_budget(0):ws63_native_iob_poll())==AUDIO_OK);
    if(!control_only && model_rx_after_poll){void (*hook)(void)=model_rx_after_poll;model_rx_after_poll=NULL;hook();}
#else
    (void)control_only;
#endif
    if(c->owned && retired) {
        c->native_retired=1;
        if(!tx_live) {
#ifdef WS63_TEST_REAL_NATIVE_RX
            model_rx_release(c);
#endif
            c->owned=0;c->state=WS63_CHANNEL_CLOSED;return AUDIO_OK;
        }
        return AUDIO_E_BUSY;
    }
    if(c->stop_requested)return AUDIO_E_BUSY;
    if(observed && c->owned)c->state=WS63_CHANNEL_LINK_READY;
    return c->state==WS63_CHANNEL_LINK_READY || c->state==WS63_CHANNEL_CLOSED?AUDIO_OK:AUDIO_E_BUSY;
}
#if defined(WS63_AUDIO_PCM_DUE_PRIORITY) || defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
static uint64_t ordinary_delay;
static unsigned ordinary_polls,control_polls;
static uint8_t test_terminal;
static audio_result test_terminal_result;
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
static uint64_t completion_delay;
static void (*ordinary_hook)(ws63_native_channel *);
#endif
#ifndef WS63_TEST_REAL_NATIVE_RX
audio_result ws63_native_iob_terminal(uint16_t handle,uint32_t generation,uint8_t *out)
{ assert(handle==3 && generation);
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
    now+=guard_delay[1];
#endif
    *out=test_terminal;return test_terminal_result; }
#endif
audio_result ws63_native_channel_poll_control(ws63_native_channel *c)
{ ++control_polls;
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
    now+=guard_delay[0];guard_clock_fault=guard_fault_after_control;guard_fault_after_control=0;
#endif
    return model_native_poll(c,1); }
#endif
audio_result ws63_native_channel_poll(ws63_native_channel *c)
{
#if defined(WS63_AUDIO_PCM_DUE_PRIORITY) || defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
    ++ordinary_polls;now+=ordinary_delay;
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
    if(ordinary_hook)ordinary_hook(c);
#endif
#endif
    return model_native_poll(c,0);
}
audio_result ws63_native_channel_close(ws63_native_channel *c,uint32_t e,uint8_t reason,int signal)
{
    assert(e==c->epoch && reason==0x16 && signal>=0 && signal<=1);++closes;c->stop_requested=1;
    if(!c->owned) { c->state=WS63_CHANNEL_FAULTED;c->needs_parent_close=1; }
    else c->state=WS63_CHANNEL_STOPPING;
    return AUDIO_OK;
}
static uint16_t native_input_length(void)
{
#ifdef WS63_AUDIO_PCM_BODY_TRANSPORT
    return (uint16_t)(test_sdu+3u);
#else
    return test_sdu;
#endif
}
audio_result ws63_native_tx_open(uint16_t h,uint32_t g,uint16_t n)
{ assert(h==3 && g && n==native_input_length());++tx_opens;if(tx_result)return tx_result;tx_live=1;tx_paused=0;return AUDIO_OK; }
audio_result ws63_native_tx_capacity_get(uint16_t h,uint32_t g,ws63_native_tx_capacity *out)
{
    assert(!irq && tid==15 && h==3 && g && out);
    if(!tx_live)return AUDIO_E_STATE;
    *out=(ws63_native_tx_capacity){.generation=g,.maximum_sdu=native_input_length(),.buffer_bytes=(uint16_t)(test_sdu+11u),
        .free=(uint8_t)(2u-(unsigned)tx_inflight-(unsigned)tx_done),.inflight=(uint8_t)tx_inflight,
        .done=(uint8_t)tx_done,.paused=(uint8_t)tx_paused};return AUDIO_OK;
}
audio_result ws63_native_tx_take(uint16_t h,uint32_t g,ws63_native_tx_result *out)
{
    assert(h==3 && g && out);
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
    now+=completion_delay;
#endif
    if(test_return_count){*out=test_returns[test_return_cursor++];--test_return_count;return AUDIO_OK;}
    if(!tx_done)return AUDIO_E_BUSY;
    *out=(ws63_native_tx_result){.generation=g,.ticket=tx_ticket,.length=native_input_length(),.result=AUDIO_E_TIMEOUT};
    tx_done=tx_inflight=0;return AUDIO_OK;
}
audio_result ws63_native_tx_pause(uint16_t h,uint32_t g)
{ assert(h==3 && g && tx_live);tx_paused=1;return AUDIO_OK; }
audio_result ws63_native_tx_quiescent(uint16_t h,uint32_t g)
{ assert(h==3 && g && tx_paused);return drain_held || tx_inflight || tx_done?AUDIO_E_BUSY:AUDIO_OK; }
audio_result ws63_native_tx_resume(uint16_t h,uint32_t g)
{ assert(h==3 && g);if(drain_held)return AUDIO_E_BUSY;
  assert(tx_paused && !tx_inflight && !tx_done);tx_paused=0;return AUDIO_OK; }
audio_result ws63_native_tx_drain_begin(uint16_t h,uint32_t g,unsigned kind,ws63_native_tx_drain *out)
{
    assert(!irq && tid==15 && h==3 && g && out && tx_live && kind<=WS63_TX_DRAIN_UPDATE);
    if(drain_held){++drain_collisions;return AUDIO_E_BUSY;}
    if(kind==WS63_TX_DRAIN_UPDATE && tx_paused)return AUDIO_E_STATE;
    tx_paused=1;drain_held=1;++drain_started;
    *out=drain_token=(ws63_native_tx_drain){.handle=h,.generation=g,.sequence=++drain_serial,.kind=(uint8_t)kind};
    return AUDIO_OK;
}
static int drain_matches(const ws63_native_tx_drain *t)
{ return t && drain_held && t->handle==drain_token.handle && t->generation==drain_token.generation &&
    t->sequence==drain_token.sequence && t->kind==drain_token.kind; }
audio_result ws63_native_tx_drain_quiescent(const ws63_native_tx_drain *t)
{
    assert(!irq && tid==15 && tx_live && tx_paused);
    if(!drain_matches(t))return AUDIO_E_STALE;
    return tx_inflight || tx_done?AUDIO_E_BUSY:AUDIO_OK;
}
audio_result ws63_native_tx_drain_end(const ws63_native_tx_drain *t,int resume)
{
    assert(!irq && tid==15 && tx_live && tx_paused);
    if(!drain_matches(t))return AUDIO_E_STALE;
    if(tx_inflight || tx_done)return AUDIO_E_BUSY;
    if(resume && t->kind!=WS63_TX_DRAIN_UPDATE)return AUDIO_E_STATE;
    drain_held=0;++drain_ended;tx_paused=!resume;return AUDIO_OK;
}
audio_result ws63_native_tx_submit(uint16_t h,uint32_t g,uint32_t ticket,const uint8_t *p,uint16_t n,uint64_t deadline)
{
    assert(h==3 && g && ticket && p && n==test_sdu && deadline>now && !tx_paused);
#ifdef WS63_TEST_TWO_NATIVE_CREDITS
    if(tx_inflight>=2)return AUDIO_E_NO_CREDIT;
    ++tx_inflight;
#else
    if(tx_inflight)return AUDIO_E_NO_CREDIT;
    tx_inflight=1;
#endif
    tx_ticket=ticket;return AUDIO_OK;
}
static uint32_t tx_origin_parent,tx_origin_stream;
static uint64_t tx_origin_us;
audio_result ws63_native_tx_submit_origin(uint16_t h,uint32_t g,uint32_t ticket,const uint8_t *p,uint16_t n,
    uint32_t source,uint64_t generated,uint64_t deadline)
{
    assert(source && generated<=now && generated<deadline);
    audio_result r=ws63_native_tx_submit(h,g,ticket,p,n,deadline);
    if(r==AUDIO_OK) { tx_origin_parent=g;tx_origin_stream=source;tx_origin_us=generated; }
    return r;
}
#ifdef WS63_AUDIO_PCM_BODY_TRANSPORT
audio_result ws63_native_tx_submit_input_origin(uint16_t h,uint32_t g,const ws63_native_tx_input *p,
    uint32_t source,uint64_t generated,uint64_t deadline)
{
    assert(p && p->prefix_length==3 && p->length==323 && p->prefix[0]==0 && p->prefix[1]==10 && p->prefix[2]==0);
    return ws63_native_tx_submit_origin(h,g,p->ticket,p->data,320,source,generated,deadline);
}
#ifndef WS63_TEST_CUSTOM_BODY_WINDOW
audio_result ws63_native_tx_submit_input_window(uint16_t h,uint32_t g,const ws63_native_tx_input *p,
    uint32_t source,uint64_t generated,uint64_t deadline,const ws63_native_tx_pair_window *w)
{(void)h;(void)g;(void)p;(void)source;(void)generated;(void)deadline;(void)w;assert(0);return AUDIO_E_STATE;}
#endif
audio_result ws63_native_tx_submit_pair(uint16_t h,uint32_t g,const ws63_native_tx_input p[2],
    uint32_t source,uint64_t generated,uint64_t deadline)
{(void)h;(void)g;(void)p;(void)source;(void)generated;(void)deadline;assert(0);return AUDIO_E_STATE;}
audio_result ws63_native_tx_submit_pair_window(uint16_t h,uint32_t g,const ws63_native_tx_input p[2],
    uint32_t source,uint64_t generated,uint64_t deadline,const ws63_native_tx_pair_window *w)
{(void)h;(void)g;(void)p;(void)source;(void)generated;(void)deadline;(void)w;assert(0);return AUDIO_E_STATE;}
#endif
audio_result ws63_native_tx_close(uint16_t h,uint32_t g)
{ assert(h==3 && g && retired && !drain_held);++tx_closes;tx_live=0;return AUDIO_OK; }
static ws63_native_tx_stats retained_tx_stats;
void ws63_native_tx_stats_get(ws63_native_tx_stats *out)
{ *out=retained_tx_stats;out->submitted=out->collected=7;out->free=tx_live?2:0;
  out->drains_started=drain_started;out->drains_ended=drain_ended;
  out->drain_collisions=drain_collisions;out->drain_held=(uint8_t)drain_held; }
static void receive(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{ (void)u;(void)h;(void)p;(void)i;++delivered; }
static void sent_pcm(void *u,audio_stream_handle h,uint32_t ticket,audio_result result)
{ (void)u;assert(h.id==1 && h.generation && ticket && result==AUDIO_E_TIMEOUT);++tx_delivered;
  if(drain_held){assert(ws63_native_tx_resume(3,drain_token.generation)==AUDIO_E_BUSY);++drain_callback_blocks;}
  now+=sent_delay; }
static void setup(ws63_service_channel *s,audio_as_owner *o,uint8_t role,uint32_t gen)
{
    memset(s,0,sizeof(*s));memset(o,0,sizeof(*o));observed=retired=tx_live=0;parent_alive=1;
    model_control_token=(ws63_llcp_tx_token){0};model_control_serial=model_control_held=model_control_acked=model_delivery_mismatch=0;
    model_release_result=AUDIO_OK;
    open_probe_calls=0;open_probe_result=AUDIO_OK;
    parent_failure=(ws63_parent_live_failure){0};parent_failure_read=AUDIO_E_BUSY;
    tx_result=send_result=reject_result=AUDIO_OK;construct_blocked=0;
    parent_capture_delay=parent_reference_future=translated_us=0;project_parent_time=refresh_parent_time=0;
    rx_epoch=0;
#ifndef WS63_TEST_REAL_NATIVE_RX
    rx_drain_serial=rx_drain_pause_epoch=rx_drain_held=rx_drain_paused=rx_drain_pending=0;
#endif
    tx_paused=tx_inflight=tx_done=0;(void)sent_pcm;
    drain_held=drain_started=drain_ended=drain_collisions=drain_callback_blocks=0;sent_delay=0;
    rx_clock_result=AUDIO_E_BUSY;rx_clock_calls=0;memset(&rx_remote,0,sizeof(rx_remote));
    rx_task_result=AUDIO_E_BUSY;rx_task_calls=0;memset(&rx_task_sample,0,sizeof(rx_task_sample));
    test_return_count=test_return_cursor=0;
#ifdef WS63_AUDIO_PCM_SECURE
    secure_result=AUDIO_OK;model_child_secure_checks=0;
#endif
#if defined(WS63_AUDIO_PCM_DUE_PRIORITY) || defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
    ordinary_delay=0;ordinary_polls=control_polls=0;test_terminal=0;test_terminal_result=AUDIO_OK;
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
    completion_delay=0;ordinary_hook=NULL;
#endif
#endif
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
    memset(guard_delay,0,sizeof(guard_delay));guard_clock_reads=guard_clock_fault=guard_fault_after_control=0;
#endif
    radio_status=(ws63_iob_sync_status){0};
    parent=(ws63_iob_parent){.reference={.generation=gen,.role=role,.interval_ticks=(uint16_t)(test_period/125u),.remote_tick=1000},
        .duration_88_ticks=8,.duration_92_ticks=8};
    assert(audio_as_owner_open(o,gen,17,test_sdu,7,9)==AUDIO_OK);
    for(unsigned i=0;i<2;i++)o->ap[i]=(audio_as_configuration){.present=7,.format=audio_pcm_16k(test_period),
        .qos={.interval_us=test_period,.maximum_sdu=test_sdu,.transport_ms=20,.buffer_ms=60,.set_id=2,.group_id=3}};
    audio_callbacks cb={.receive=receive};assert(ws63_service_channel_bind(s,o,0,role,0x123456,&cb)==AUDIO_OK);
}
static void method(audio_as_owner *o,uint8_t op,uint8_t expected)
{
    uint8_t p[6]={op,2,1,2,0,0},out[8];uint16_t n=sizeof(out),len=4;
    if(op==5) { p[3]=1;p[4]=2;p[5]=1;len=6; }
    assert(!audio_as_owner_method(o,o->generation,17,0,p,len,out,&n));assert(n==6 && out[3]==expected && out[5]==expected);
}

#endif
