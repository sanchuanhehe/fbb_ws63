/* Public engine + real WS63 platform/coordinator. Only the already separately
 * tested service boundary is modeled here; no RF or security acceptance. */
#include "audio_internal.h"
#include "audio_service_session.h"
#include "ws63_platform.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#ifndef TEST_PCM_PERIOD
#define TEST_PCM_PERIOD 10000
#endif
#define TEST_PCM_BYTES (TEST_PCM_PERIOD*32u/1000u)
static uint64_t now=1000000;
static unsigned depth,irq,aborts,local_calls[6],remote_calls[6],events,received,consumed,sent,stop_in_rx;
static long tid=15;
static uint8_t remote_op,reply_ready;
/* Fresh service state may change while consuming a successful result. Used by
 * the separate START-commit model; ordinary coordinator tests keep this zero. */
static unsigned start_reply_mutation,bad_tcxo_once;
static unsigned start_complete_events,sync_events;
static audio_result reply_result,observe_result;
static unsigned configuration_requests,native_submitted;
static audio_result quiescent_result=AUDIO_E_BUSY;
static audio_result reuse_result=AUDIO_OK;
static unsigned reuse_calls;
static audio_session_observation observation={.generation=1};
static audio_callbacks media;
static audio_context *context;
static uint8_t native_copy[TEST_PCM_BYTES];static uint32_t native_ticket,native_generation;
static unsigned collect_calls,collect_ready;
static uint32_t collect_ticket;
static audio_result collect_result=AUDIO_OK;
#ifdef WS63_AUDIO_PCM_SUBMIT_DRAIN
static unsigned submit_notice,submission_drains;
static audio_result drain_failure;
#endif
void ws63_native_work_notify_submission(void) {
    assert(!irq && !depth);
#ifdef WS63_AUDIO_PCM_SUBMIT_DRAIN
    submit_notice=1;
#endif
}
#ifdef WS63_AUDIO_PCM_SUBMIT_DRAIN
audio_result ws63_native_work_submission_drained(void)
{
    assert(depth && !irq && tid==15 && !context->polling);
    for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)assert(context->tx[i].state!=1);
    ++submission_drains;
    if(drain_failure)return drain_failure;
    submit_notice=0;return AUDIO_OK;
}
#endif
unsigned osal_irq_lock(void) { return depth++; }
void osal_irq_restore(unsigned k) { assert(depth==k+1);depth=k; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
uint64_t uapi_tcxo_get_us(void) { if(bad_tcxo_once){bad_tcxo_once=0;return 0;}return now; }
audio_result audio_service_session_observe(audio_session_observation *s)
{ if(observe_result)return observe_result;*s=observation;return AUDIO_OK; }
void audio_service_session_abort(audio_result r) { assert(r<0);++aborts; }
void audio_service_session_abort_at(uint32_t parent,uint32_t stream,audio_result r,uint32_t site)
{ (void)parent;(void)stream;assert(site);audio_service_session_abort(r); }
audio_result audio_service_session_quiescent(uint32_t g)
{ assert(!irq && tid==15 && g==observation.generation);return quiescent_result; }
audio_result audio_service_session_reuse(uint32_t g)
{
    assert(!irq && tid==15);++reuse_calls;
    if(g!=observation.generation)return AUDIO_E_STALE;
    assert(!observation.associated && !observation.streaming && !observation.configured);
    return reuse_result;
}
audio_result audio_service_session_pcm_bind(uint32_t gen,const audio_callbacks *cb)
{
    assert(gen>observation.stream_generation && cb->receive && cb->sent && !observation.streaming);
    media=*cb;observation.stream_generation=gen;return AUDIO_OK;
}
audio_result audio_service_session_pcm_bind_context(uint32_t gen,const audio_callbacks *cb,audio_context *owner)
{
    assert(owner==context && gen==audio_backend_generation(context));
    if(gen==observation.stream_generation) {
        assert(cb->user==media.user && cb->receive==media.receive && cb->sent==media.sent && cb->event==media.event);return AUDIO_OK;
    }
    return audio_service_session_pcm_bind(gen,cb);
}
audio_result audio_service_session_local(uint8_t op)
{
    assert(op>0 && op<=5);++local_calls[op];
    if(op==AUDIO_AS_CONFIGURE) {
        observation.configured=3;observation.format[0]=observation.format[1]=audio_pcm_16k(TEST_PCM_PERIOD);
    } else if(op==AUDIO_AS_OPEN)observation.retired=0;
    else if(op==AUDIO_AS_STOP) { assert(observation.streaming==3);observation.pending_opcode=op; }
    else if(op==AUDIO_AS_RELEASE) { assert(!observation.associated);observation.configured=0; }
    return AUDIO_OK;
}
audio_result audio_service_session_remote(uint8_t op)
{ assert(!remote_op && op>0 && op<=5);remote_op=op;++remote_calls[op];return AUDIO_OK; }
audio_result audio_service_session_configure(int local,const audio_pcm_format *f)
{
    assert(f && audio_pcm_validate(f)==AUDIO_OK);
#ifndef WS63_AUDIO_PCM_PERIOD_SWITCH
    assert(f->interval_us==TEST_PCM_PERIOD && f->sdu_bytes==TEST_PCM_BYTES);
#endif
    ++configuration_requests;
    audio_result r=local?audio_service_session_local(AUDIO_AS_CONFIGURE):audio_service_session_remote(AUDIO_AS_CONFIGURE);
#ifdef WS63_AUDIO_PCM_PERIOD_SWITCH
    if(local && r==AUDIO_OK)observation.format[0]=observation.format[1]=*f;
#endif
    return r;
}
audio_result audio_service_session_remote_result(void)
{
    assert(remote_op);
    if(!reply_ready)return AUDIO_E_BUSY;
    reply_ready=0;
    if(remote_op==AUDIO_AS_START && !reply_result) {
        observation.streaming|=1;
        switch(start_reply_mutation) {
        case 1:++observation.generation;break;
        case 2:++observation.stream_generation;break;
        case 3:observation.fault=AUDIO_E_DATA;break;
        case 4:observation.pending_opcode=AUDIO_AS_STOP;break;
        case 5:observation.ready=0;break;
        default:break;
        }
    }
    remote_op=0;return reply_result;
}
audio_result audio_service_session_pcm_submit(uint32_t gen,uint32_t ticket,const uint8_t *p,uint16_t n,uint64_t deadline)
{
    assert(!irq && !depth && gen==observation.stream_generation && observation.streaming==3 && n==TEST_PCM_BYTES && deadline>now);
    memcpy(native_copy,p,n);native_ticket=ticket;native_generation=gen;++native_submitted;return AUDIO_OK;
}
audio_result audio_service_session_pcm_submit_origin(uint32_t gen,uint32_t ticket,const uint8_t *p,uint16_t n,
    uint64_t generated,uint64_t deadline)
{
    assert(generated<=now && generated<deadline);
    return audio_service_session_pcm_submit(gen,ticket,p,n,deadline);
}
audio_result audio_service_session_pcm_source_origin(uint32_t gen,uint64_t *origin,uint64_t *producer)
{ assert(gen==context->generation);*origin=now+TEST_PCM_PERIOD/2u;*producer=now;return AUDIO_OK; }
audio_result audio_service_session_pcm_collect_tx(uint32_t gen,uint16_t *count)
{
    assert(!irq && !depth && tid==15 && gen==observation.stream_generation && count);
    ++collect_calls;*count=0;
    if(collect_result!=AUDIO_OK)return collect_result;
    if(collect_ready){collect_ready=0;*count=1;media.sent(media.user,(audio_stream_handle){gen,1},collect_ticket,AUDIO_E_TX_UNCONFIRMED);}
    return AUDIO_OK;
}
static void event(void *u,const audio_event *e) {
    (void)u;assert(!irq && !depth && e);++events;
    if(e->type==AUDIO_EVENT_COMPLETE && e->operation==AUDIO_START)++start_complete_events;
    if(e->type==AUDIO_EVENT_SYNC)++sync_events;
}
static void rx(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    (void)u;assert(!irq && !depth && h.id==2 && h.generation==observation.stream_generation);
    assert(i->length==TEST_PCM_BYTES && i->time_quality==AUDIO_TIME_LOCAL);
    for(unsigned n=0;n<TEST_PCM_BYTES;n++)assert(p[n]==0x63);
    assert(audio_poll(context)==AUDIO_E_CONTEXT);++received;
    assert(audio_ws63_host_flush_submissions()==AUDIO_E_CONTEXT);
    if(stop_in_rx) { stop_in_rx=0;assert(audio_request(context,AUDIO_STOP,NULL)==AUDIO_OK); }
}
static void tx(void *u,audio_stream_handle h,uint32_t ticket,audio_result r)
{ (void)u;assert(!irq && !depth && h.id==1 && ticket && r!=AUDIO_OK);++sent; }
static void sink(void *u,const uint8_t *p,uint16_t n,uint16_t seq,uint64_t due,int missing)
{ (void)u;(void)p;(void)seq;assert(!irq && !depth && n==TEST_PCM_BYTES && due<=now);if(!missing)++consumed; }
static void poll(void)
{
    now+=1000;audio_result r=audio_ws63_host_poll();assert(r==AUDIO_OK || r==AUDIO_E_BUSY);
}
static unsigned follow_enabled,follow_acknowledged;
audio_result audio_service_session_follow(uint32_t generation,int enable)
{
    assert(!irq && tid==15 && generation==observation.generation);
    follow_enabled=(unsigned)enable;
    if(!enable && observation.follow_epoch)observation.fault=AUDIO_E_CANCELLED;
    return AUDIO_OK;
}
audio_result audio_service_session_follow_ready(uint32_t generation,uint32_t epoch)
{
    assert(!irq && tid==15 && follow_enabled && generation==observation.generation);
    assert(epoch && epoch==observation.follow_epoch && audio_get_state(context)==AUDIO_DISCOVERED);
    assert(observation.stream_generation==context->generation);
    assert(!context->stats.tx_used && !context->stats.rx_used && context->stats.credits==2);
    ++follow_acknowledged;observation.follow_epoch=0;return AUDIO_OK;
}
static void request(audio_operation op)
{
    audio_pcm_format f=audio_pcm_16k(TEST_PCM_PERIOD);
    assert(audio_request(context,op,op==AUDIO_CONFIGURE?&f:NULL)==AUDIO_OK);poll();
}
static void respond(void) { reply_ready=1;reply_result=AUDIO_OK;poll(); }
static void establish(int role)
{
    request(AUDIO_DISCOVER);assert(audio_get_state(context)==AUDIO_DISCONNECTED);poll();
    assert(audio_get_state(context)==AUDIO_DISCOVERED);
    audio_pcm_format other=audio_pcm_16k(TEST_PCM_PERIOD==20000?10000:20000);
    unsigned requests_before=configuration_requests,aborts_before=aborts;
    assert(audio_request(context,AUDIO_CONFIGURE,&other)==AUDIO_OK);poll();
    assert(audio_get_state(context)==AUDIO_DISCOVERED && aborts==aborts_before &&
        configuration_requests==requests_before);
    request(AUDIO_CONFIGURE);poll();assert(remote_op==AUDIO_AS_CONFIGURE);
    assert(audio_get_state(context)==AUDIO_DISCOVERED);respond();assert(audio_get_state(context)==AUDIO_CONFIGURED);
    unsigned before=local_calls[AUDIO_AS_OPEN];
    request(AUDIO_ENABLE);poll();assert(remote_op==AUDIO_AS_OPEN);
    assert(local_calls[AUDIO_AS_OPEN]==before+(unsigned)role);
    respond();assert(local_calls[AUDIO_AS_OPEN]==before+1 && audio_get_state(context)==AUDIO_CONFIGURED);
    observation.ready=1;observation.associated=3;poll();assert(audio_get_state(context)==AUDIO_READY);
}
static void start(int reject)
{
    request(AUDIO_START);poll();assert(remote_op==AUDIO_AS_START);
    if(reject) {
        reply_ready=1;reply_result=AUDIO_E_STATE;poll();assert(audio_get_state(context)==AUDIO_READY && !aborts);
        poll();assert(remote_op==AUDIO_AS_START); /* fresh real request; no fabricated success */
    }
    observation.streaming|=2;respond();assert(audio_get_state(context)==AUDIO_STREAMING);
}
static void quiet(void)
{
    observation.streaming=0;observation.pending_opcode=0;
    ++observation.completed_epoch;observation.completed_result=AUDIO_OK;
}
static void finish_stop(void)
{
    poll();assert(observation.pending_opcode==AUDIO_AS_STOP);
    now+=500000;poll();assert(audio_get_state(context)==AUDIO_STOPPING);
    quiet();poll();assert(remote_op==AUDIO_AS_STOP && audio_get_state(context)==AUDIO_STOPPING);
    respond();assert(audio_get_state(context)==AUDIO_READY && observation.associated==3);
}
static void reconfigure_ready(int role)
{
    uint32_t gen=context->generation;unsigned configs=configuration_requests,old_aborts=aborts;
    unsigned rx_before=received;audio_callbacks prior=media;
    request(AUDIO_CONFIGURE);poll();assert(remote_op==AUDIO_AS_RELEASE);
    uint64_t outer=context->operation_deadline;
    respond(); /* accepted RELEASE is not resource retirement */
    now+=1100000;poll();assert(audio_get_state(context)==AUDIO_READY && context->pending);
    assert(context->generation==gen && configuration_requests==configs && observation.associated==3);
    assert(context->operation_deadline==outer);
    observation.ready=0;observation.associated=0;observation.retired=1;
    reuse_result=AUDIO_E_BUSY;poll();assert(!observation.configured && configuration_requests==configs);
    poll();assert(context->operation_deadline==outer && context->generation==gen);
    reuse_result=AUDIO_OK;poll();poll();assert(remote_op==AUDIO_AS_CONFIGURE);
    respond();assert(audio_get_state(context)==AUDIO_CONFIGURED && context->generation==gen+1);
    uint8_t pcm[TEST_PCM_BYTES];memset(pcm,0x63,sizeof(pcm));
    audio_rx_info info={.sequence=1,.length=TEST_PCM_BYTES,.status=AUDIO_RX_VALID};
    prior.receive(prior.user,(audio_stream_handle){gen,2},pcm,&info);
    poll();assert(received==rx_before && aborts==old_aborts);
    unsigned opens=local_calls[AUDIO_AS_OPEN];
    request(AUDIO_ENABLE);poll();assert(remote_op==AUDIO_AS_OPEN);
    assert(local_calls[AUDIO_AS_OPEN]==opens+(unsigned)role);
    respond();assert(local_calls[AUDIO_AS_OPEN]==opens+1);
    observation.ready=1;observation.associated=3;poll();assert(audio_get_state(context)==AUDIO_READY);
}
int main(void)
{
    audio_callbacks cb={.event=event,.receive=rx,.sent=tx,.consume=sink};
    irq=1;assert(audio_ws63_init_policy(&cb,AUDIO_SECURITY_PLAINTEXT_EXPERIMENT,&context)==AUDIO_E_CONTEXT);irq=0;
    assert(audio_ws63_init_policy(&cb,AUDIO_SECURITY_PLAINTEXT_EXPERIMENT,&context)==AUDIO_OK);
    assert(strstr(audio_ws63_backend_status(),"plaintext"));
    assert(!(context->backend.capabilities&AUDIO_BACKEND_SECURITY));
    assert(audio_ws63_host_attach(0,1)==AUDIO_OK);
    tid=16;assert(audio_ws63_host_poll()==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(audio_ws63_host_poll()==AUDIO_E_CONTEXT);irq=0;
    establish(0);assert(configuration_requests==2);
    audio_pcm_format unsupported=audio_pcm_16k(TEST_PCM_PERIOD==20000?10000:20000);
    assert(audio_request(context,AUDIO_CONFIGURE,&unsupported)==AUDIO_OK);poll();
    assert(audio_get_state(context)==AUDIO_READY && !aborts); /* no active reconfiguration claim */
    reconfigure_ready(0);
    /* Early duplex RX is copied while START is pending, delivered only after
     * both directions become ready. Never directly invoke the application. */
    request(AUDIO_START);poll();observation.streaming=2;
    uint8_t pcm[TEST_PCM_BYTES];memset(pcm,0x63,sizeof(pcm));
    audio_rx_info info={.sequence=100,.length=TEST_PCM_BYTES,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    media.receive(media.user,(audio_stream_handle){observation.stream_generation,2},pcm,&info);
    memset(pcm,0,TEST_PCM_BYTES);assert(!received);respond();
    assert(received==1 && audio_get_state(context)==AUDIO_STREAMING); /* same real result turn */
    audio_stream_handle txh,rxh;assert(audio_get_streams(context,&txh,&rxh)==AUDIO_OK);
    uint64_t origin=0,producer=0;
    tid=16;assert(audio_ws63_host_source_origin(txh.generation,&origin,&producer)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(audio_ws63_host_source_origin(txh.generation,&origin,&producer)==AUDIO_E_CONTEXT);irq=0;
    assert(audio_ws63_host_source_origin(txh.generation+1,&origin,&producer)==AUDIO_E_STALE);
    assert(audio_ws63_host_source_origin(txh.generation,&origin,&producer)==AUDIO_OK);
    assert(origin==now+TEST_PCM_PERIOD/2u && producer==now);

    memset(pcm,0x63,TEST_PCM_BYTES);uint32_t ticket;
    assert(audio_submit(context,txh,pcm,TEST_PCM_BYTES,now,&ticket)==AUDIO_OK);memset(pcm,0,TEST_PCM_BYTES);
    /* A source running after the regular poll must dispatch without advancing
     * the clock or needing a modeled bridge wake. Admission alone never does. */
    assert(!native_ticket);
    tid=16;assert(audio_ws63_host_flush_submissions()==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(audio_ws63_host_flush_submissions()==AUDIO_E_CONTEXT);irq=0;
    assert(!native_ticket);
    uint64_t admitted_at=now;
    assert(audio_ws63_host_flush_submissions()==AUDIO_OK && now==admitted_at);
    assert(context->stats.tx_used==1 && context->stats.credits==1 && !sent);
    assert(audio_ws63_host_flush_submissions()==AUDIO_OK && native_submitted==1); /* no duplicate send */
    for(unsigned i=0;i<TEST_PCM_BYTES;i++)assert(native_copy[i]==0x63);
    assert(native_ticket==ticket && !sent);
    media.sent(media.user,(audio_stream_handle){native_generation,1},ticket,AUDIO_E_TIMEOUT);assert(!sent);poll();assert(sent==1);
    now+=60000;poll();assert(consumed==1);
    audio_stats stats;audio_get_stats(context,&stats);assert(stats.latency_unverified==1 && !stats.latency_verified);
    request(AUDIO_STOP);finish_stop();assert(context->generation==txh.generation+1);
    media.sent(media.user,(audio_stream_handle){txh.generation,1},native_ticket,AUDIO_OK);
    media.receive(media.user,(audio_stream_handle){txh.generation,2},pcm,&info);
    poll();assert(!aborts && sent==1 && received==1 && audio_get_state(context)==AUDIO_READY);
    start(1);assert(observation.stream_generation==txh.generation+1);
    stop_in_rx=1;memset(pcm,0x63,TEST_PCM_BYTES);info.sequence=200;
    media.receive(media.user,(audio_stream_handle){context->generation,2},pcm,&info);poll();
    assert(received==2 && audio_get_state(context)==AUDIO_STOPPING);poll();finish_stop();
    request(AUDIO_RELEASE);poll();assert(remote_op==AUDIO_AS_RELEASE);
    observation.ready=0;observation.associated=0;observation.retired=1;
    poll();assert(audio_get_state(context)==AUDIO_READY); /* retirement cannot skip pending response */
    respond();assert(audio_get_state(context)==AUDIO_DISCONNECTED && !observation.configured);
    observe_result=AUDIO_E_STATE;poll();assert(audio_get_state(context)==AUDIO_DISCONNECTED);observe_result=AUDIO_OK;
    /* Explicit DISCOVER after a successful RELEASE reuses the still-live
     * binding only after the real service's read-only fence. A busy fence is
     * a rejected request, not a resource reset or fabricated discovery. */
    {
    uint32_t reused_generation=context->generation,prior_stream=observation.stream_generation;
    unsigned prior_aborts=aborts,prior_received=received,prior_sent=sent,prior_reuses=reuse_calls;
    audio_callbacks prior_media=media;
    reuse_result=AUDIO_E_BUSY;request(AUDIO_DISCOVER);
    assert(audio_get_state(context)==AUDIO_DISCONNECTED && reuse_calls==prior_reuses+1 && aborts==prior_aborts);
    assert(context->generation==reused_generation && !context->stats.tx_used && context->stats.credits==2);
    reuse_result=AUDIO_OK;establish(0);start(0);
    assert(reuse_calls==prior_reuses+2 && observation.generation==1 && observation.stream_generation==reused_generation);
    prior_media.sent(prior_media.user,(audio_stream_handle){prior_stream,1},native_ticket,AUDIO_OK);
    prior_media.receive(prior_media.user,(audio_stream_handle){prior_stream,2},pcm,&info);
    poll();assert(aborts==prior_aborts && sent==prior_sent && received==prior_received);
    info.sequence=300;media.receive(media.user,(audio_stream_handle){reused_generation,2},pcm,&info);
    poll();assert(received==prior_received+1);
    request(AUDIO_STOP);finish_stop();request(AUDIO_RELEASE);poll();
    assert(remote_op==AUDIO_AS_RELEASE);
    observation.ready=0;observation.associated=0;observation.retired=1;
    respond();assert(audio_get_state(context)==AUDIO_DISCONNECTED && !observation.configured);
    assert(context->generation>reused_generation && !context->stats.tx_used && !context->stats.rx_used && context->stats.credits==2);
    }
    /* Application responder waits for actual peer configuration/open and maps
     * peer STOP/RELEASE into public events without echoing duplicate requests. */
    observation=(audio_session_observation){.generation=2,.role=0};
    assert(audio_ws63_host_attach(0,0)==AUDIO_OK);
    irq=1;assert(audio_ws63_host_follow(1)==AUDIO_E_CONTEXT);irq=0;
    tid=16;assert(audio_ws63_host_follow(1)==AUDIO_E_CONTEXT);tid=15;
    assert(audio_ws63_host_follow(2)==AUDIO_E_ARGUMENT);
    assert(audio_ws63_host_follow(1)==AUDIO_OK && follow_enabled);
    request(AUDIO_DISCOVER);poll();request(AUDIO_CONFIGURE);poll();
    assert(audio_get_state(context)==AUDIO_DISCOVERED && !remote_op);
    observation.configured=3;observation.format[0]=observation.format[1]=audio_pcm_16k(TEST_PCM_PERIOD);poll();
    assert(audio_get_state(context)==AUDIO_CONFIGURED);
    request(AUDIO_ENABLE);poll();assert(audio_get_state(context)==AUDIO_CONFIGURED);
    observation.ready=1;observation.associated=3;poll();assert(audio_get_state(context)==AUDIO_READY);start(0);
    unsigned local_stops=local_calls[AUDIO_AS_STOP],remote_stops=remote_calls[AUDIO_AS_STOP];
    unsigned consumed_before=consumed;
    info.sequence=201;memset(pcm,0x63,TEST_PCM_BYTES);
    media.receive(media.user,(audio_stream_handle){context->generation,2},pcm,&info);poll();
    uint64_t tail_due=context->next_playout;
    observation.pending_opcode=AUDIO_AS_STOP;poll();assert(audio_get_state(context)==AUDIO_STOPPING);
    poll();quiet();poll();assert(audio_get_state(context)==AUDIO_STOPPING && observation.associated==3);
    now=tail_due;poll();assert(audio_get_state(context)==AUDIO_READY && consumed==consumed_before+1);
    assert(local_calls[AUDIO_AS_STOP]==local_stops && remote_calls[AUDIO_AS_STOP]==remote_stops);
    unsigned opens=local_calls[AUDIO_AS_OPEN];start(0);
    assert(local_calls[AUDIO_AS_OPEN]==opens && observation.associated==3);
    request(AUDIO_STOP);finish_stop(); /* repeated START reuses the associated path */
    unsigned releases=remote_calls[AUDIO_AS_RELEASE];
    observation.ready=0;observation.retired=1;observation.associated=observation.configured=0;
    observation.follow_epoch=7;
    poll();poll();assert(audio_get_state(context)==AUDIO_DISCONNECTED && remote_calls[AUDIO_AS_RELEASE]==releases);
    assert(!follow_acknowledged);uint32_t next_stream=context->generation;
    poll();assert(audio_get_state(context)==AUDIO_DISCONNECTED && !follow_acknowledged);
    poll();assert(audio_get_state(context)==AUDIO_DISCOVERED && !follow_acknowledged);
    poll();assert(follow_acknowledged==1 && !observation.follow_epoch && context->generation==next_stream);
    audio_pcm_format selected,saved;memset(&selected,0xa5,sizeof(selected));saved=selected;
    assert(audio_ws63_host_peer_format(&selected)==AUDIO_E_BUSY && !memcmp(&selected,&saved,sizeof(selected)));
    observation.configured=3;observation.format[0]=observation.format[1]=audio_pcm_16k(TEST_PCM_PERIOD);
    observation.format[1].interval_us=5000;
    assert(audio_ws63_host_peer_format(&selected)==AUDIO_E_UNSUPPORTED && !memcmp(&selected,&saved,sizeof(selected)));
    observation.format[1]=observation.format[0];
    irq=1;assert(audio_ws63_host_peer_format(&selected)==AUDIO_E_CONTEXT);irq=0;
    assert(audio_ws63_host_peer_format(&selected)==AUDIO_OK && selected.interval_us==TEST_PCM_PERIOD);
    observation.configured=0;
    /* Only now may a peer CONFIGURE be followed. No competing outbound
     * RELEASE/CONFIGURE was sent; media remains off until fresh OPEN/START. */
    request(AUDIO_CONFIGURE);poll();assert(audio_get_state(context)==AUDIO_DISCOVERED);
    observation.configured=3;observation.format[0]=observation.format[1]=audio_pcm_16k(TEST_PCM_PERIOD);
    poll();assert(audio_get_state(context)==AUDIO_CONFIGURED && !remote_op);
    assert(audio_ws63_host_follow(0)==AUDIO_OK && !follow_enabled);
    request(AUDIO_RELEASE);poll();assert(audio_get_state(context)==AUDIO_DISCONNECTED);
    /* Same application initiator on radio T must prepare local OPEN first. */
    observation=(audio_session_observation){.generation=3,.role=1};
    assert(audio_ws63_host_attach(1,1)==AUDIO_OK);
    assert(audio_ws63_host_follow(1)==AUDIO_E_STATE);
    establish(1);reconfigure_ready(1);start(0);
    assert(audio_get_streams(context,&txh,&rxh)==AUDIO_OK);
    assert(audio_submit(context,txh,pcm,TEST_PCM_BYTES,now,&ticket)==AUDIO_OK);poll();
    observation.fault=AUDIO_E_DATA;now+=1000;assert(audio_ws63_host_poll()==AUDIO_E_DATA);
    assert(audio_get_state(context)==AUDIO_FAULTED && aborts);
    audio_get_stats(context,&stats);assert(stats.tx_used==1); /* borrowed native ref retained */
    assert(audio_submit(context,txh,pcm,TEST_PCM_BYTES,now,&ticket)==AUDIO_E_STATE);
    uint32_t old_generation=context->generation,old_token=context->token;
    audio_callbacks old_media=media;
    assert(audio_ws63_host_rearm(2)==AUDIO_E_STALE);
    irq=1;assert(audio_ws63_host_rearm(3)==AUDIO_E_CONTEXT);irq=0;
    tid=16;assert(audio_ws63_host_rearm(3)==AUDIO_E_CONTEXT);tid=15;
    assert(audio_ws63_host_rearm(3)==AUDIO_E_BUSY);
    quiescent_result=AUDIO_OK; /* modeled lower layer detached; core still holds TX */
    assert(audio_ws63_host_rearm(3)==AUDIO_E_BUSY && context->generation==old_generation);
    media.sent(media.user,(audio_stream_handle){native_generation,1},native_ticket,AUDIO_E_CANCELLED);
    assert(audio_ws63_host_rearm(3)==AUDIO_E_BUSY);
    now+=1000;assert(audio_ws63_host_poll()==AUDIO_E_DATA);audio_get_stats(context,&stats);assert(!stats.tx_used);
    quiescent_result=AUDIO_E_BUSY;assert(audio_ws63_host_rearm(3)==AUDIO_E_BUSY);
    quiescent_result=AUDIO_OK;assert(audio_ws63_host_rearm(3)==AUDIO_OK);
    assert(context->generation==old_generation+1 && context->token==old_token && context->stats.credits==2);
    assert(audio_get_state(context)==AUDIO_DISCONNECTED);
    assert(audio_ws63_host_rearm(3)==AUDIO_E_STATE);
    assert(audio_ws63_host_ready(3)==AUDIO_E_STATE);
    assert(audio_ws63_host_attach(1,1)==AUDIO_E_STALE); /* cannot reuse old parent */
    unsigned reuse_before_fault= reuse_calls;
    request(AUDIO_DISCOVER);
    assert(audio_get_state(context)==AUDIO_DISCONNECTED && reuse_calls==reuse_before_fault);
    unsigned old_aborts=aborts,old_sent=sent,old_received=received;
    old_media.sent(old_media.user,(audio_stream_handle){old_generation,1},native_ticket,AUDIO_OK);
    old_media.receive(old_media.user,(audio_stream_handle){old_generation,2},pcm,&info);
    assert(aborts==old_aborts && !context->backend_fault);
    observation=(audio_session_observation){.generation=4,.role=0};
    assert(audio_ws63_host_attach(0,1)==AUDIO_OK);
    assert(audio_ws63_host_ready(3)==AUDIO_E_STALE);
    irq=1;assert(audio_ws63_host_ready(4)==AUDIO_E_CONTEXT);irq=0;
    tid=16;assert(audio_ws63_host_ready(4)==AUDIO_E_CONTEXT);tid=15;
    assert(audio_ws63_host_ready(4)==AUDIO_OK);establish(0);start(0);
    assert(audio_ws63_host_ready(4)==AUDIO_E_STATE);
    old_media.sent(old_media.user,(audio_stream_handle){old_generation,1},native_ticket,AUDIO_OK);
    old_media.receive(old_media.user,(audio_stream_handle){old_generation,2},pcm,&info);
    poll();assert(aborts==old_aborts && sent==old_sent && received==old_received && audio_get_state(context)==AUDIO_STREAMING);
    info.sequence=1;media.receive(media.user,(audio_stream_handle){context->generation,2},pcm,&info);
    poll();assert(received==old_received+1); /* fresh formal task callback */
    request(AUDIO_STOP);finish_stop();
    request(AUDIO_RELEASE);poll();
    observation.ready=0;observation.associated=0;observation.retired=1;respond();
    assert(audio_get_state(context)==AUDIO_DISCONNECTED);
    observation=(audio_session_observation){.generation=5,.role=0};
    assert(audio_ws63_host_attach(0,1)==AUDIO_OK);
    request(AUDIO_DISCOVER);poll();request(AUDIO_CONFIGURE);poll();
    assert(remote_op==AUDIO_AS_CONFIGURE && audio_get_state(context)==AUDIO_DISCOVERED);
    /* An accepted remote method cannot conceal the wrong committed format on
     * either local AP. No CONFIGURED completion or OPEN may follow. */
    observation.format[1]=audio_pcm_16k(TEST_PCM_PERIOD==20000?10000:20000);reply_ready=1;reply_result=AUDIO_OK;
    now+=1000;assert(audio_ws63_host_poll()==AUDIO_E_DATA);
    assert(audio_get_state(context)==AUDIO_FAULTED && !remote_op);
    /* Native session can stay streaming/healthy while public media stops.
     * The public watchdog must reach service abort without freeing borrowed TX. */
    quiescent_result=AUDIO_OK;assert(audio_ws63_host_rearm(5)==AUDIO_OK);
    observation=(audio_session_observation){.generation=6,.role=0};
    assert(audio_ws63_host_attach(0,1)==AUDIO_OK);establish(0);start(0);
    assert(audio_get_streams(context,&txh,&rxh)==AUDIO_OK);
    memset(pcm,0x63,TEST_PCM_BYTES);assert(audio_submit(context,txh,pcm,TEST_PCM_BYTES,now,&ticket)==AUDIO_OK);poll();
    unsigned before_abort=aborts;now+=1000000;
    assert(audio_ws63_host_poll()==AUDIO_OK && audio_get_state(context)==AUDIO_FAULTED);
    assert(audio_backend_failure(context)==AUDIO_E_TIMEOUT && observation.streaming==3 && !observation.fault);
    assert(audio_ws63_host_poll()==AUDIO_E_TIMEOUT && aborts>before_abort);
    audio_get_stats(context,&stats);assert(stats.tx_used==1 && stats.credits==1);
    assert(audio_ws63_host_rearm(6)==AUDIO_E_BUSY);
    media.sent(media.user,(audio_stream_handle){native_generation,1},native_ticket,AUDIO_E_CANCELLED);
    assert(audio_ws63_host_poll()==AUDIO_E_TIMEOUT);
    assert(audio_ws63_host_rearm(6)==AUDIO_OK && audio_backend_failure(context)==AUDIO_OK);
    observation=(audio_session_observation){.generation=7,.role=0};
    assert(audio_ws63_host_attach(0,1)==AUDIO_OK);establish(0);start(0);
    unsigned prior_received=received;info.sequence=0;
    media.receive(media.user,(audio_stream_handle){context->generation,2},pcm,&info);poll();
    assert(received==prior_received+1 && audio_get_state(context)==AUDIO_STREAMING);
    audio_event radio={AUDIO_EVENT_SYNC,AUDIO_START,AUDIO_OK,AUDIO_STREAMING,AUDIO_SYNC_LOST,context->generation};
    unsigned before_radio=events,rx_before=received;
    assert(media.event);media.event(media.user,&radio);assert(events==before_radio && !context->stats.rx_used);
    media.receive(media.user,(audio_stream_handle){context->generation,2},pcm,&info);
    poll();assert(context->sync==AUDIO_SYNC_LOST && received==rx_before);
    radio.sync=AUDIO_SYNC_NONE;media.event(media.user,&radio);info.sequence=100;
    uint64_t recovery_arrival=now,playout_grid=context->next_playout;
    media.receive(media.user,(audio_stream_handle){context->generation,2},pcm,&info);
    poll();assert(context->sync==AUDIO_SYNC_NONE && received==rx_before+1 && context->rebuffering);
    uint64_t resume=context->rebuffer_due;
    /*60ms target plus less than one selected period for the existing absolute
     * consumption grid;20ms does not inherit a10ms rounding bound. */
    assert(resume>now && resume>=recovery_arrival+60000 &&
        resume<recovery_arrival+60000+TEST_PCM_PERIOD &&
        (resume-playout_grid)%TEST_PCM_PERIOD==0);
    now=resume-1001;poll();assert(context->rebuffering);
    poll();assert(context->sync==AUDIO_SYNC_LOCKED && !context->rebuffering);
    /* Same-turn dispatch retains deadline and peer-stop semantics. */
    assert(audio_get_streams(context,&txh,&rxh)==AUDIO_OK);
    unsigned native_before=native_submitted,sent_before=sent;
    assert(audio_submit(context,txh,pcm,TEST_PCM_BYTES,now,&ticket)==AUDIO_OK);
    now+=100000;
    assert(audio_ws63_host_flush_submissions()==AUDIO_OK);
    assert(native_submitted==native_before && sent==sent_before+1);
    assert(context->stats.tx_used==0 && context->stats.credits==2);
    assert(audio_submit(context,txh,pcm,TEST_PCM_BYTES,now,&ticket)==AUDIO_OK);
    observation.pending_opcode=AUDIO_AS_STOP;
    assert(audio_ws63_host_flush_submissions()==AUDIO_OK);
    assert(audio_get_state(context)==AUDIO_STOPPING && native_submitted==native_before);
    assert(context->stats.tx_used==0 && context->stats.credits==2 && sent==sent_before+2);
    poll();quiet();poll();assert(audio_get_state(context)==AUDIO_READY);
    request(AUDIO_RELEASE);poll();observation.ready=0;observation.associated=0;observation.retired=1;respond();
    assert(audio_get_state(context)==AUDIO_DISCONNECTED);
    for(unsigned failure=0;failure<4;failure++) {
        uint32_t parent_gen=8+failure;
        observation=(audio_session_observation){.generation=parent_gen,.role=0};
        assert(audio_ws63_host_attach(0,1)==AUDIO_OK);establish(0);
        uint32_t media_gen=context->generation;unsigned configs=configuration_requests;
        request(AUDIO_CONFIGURE);poll();assert(remote_op==AUDIO_AS_RELEASE);
        audio_result expected=failure==0 || failure==3?AUDIO_E_DATA:AUDIO_E_TIMEOUT;
        if(failure==0) { reply_ready=1;reply_result=AUDIO_E_DATA; }
        else if(failure==3)observation.fault=AUDIO_E_DATA;
        else {
            respond();
            if(failure==1)now+=2000000; /* peer reply, native still references old channel */
            else {
                observation.ready=0;observation.associated=0;observation.retired=1;
                poll();poll();assert(remote_op==AUDIO_AS_CONFIGURE);
                now+=1000000; /* configuration response withheld */
            }
        }
        now+=1000;assert(audio_ws63_host_poll()==expected);
        assert(audio_get_state(context)==AUDIO_FAULTED && context->generation==media_gen);
        assert(context->format.interval_us==TEST_PCM_PERIOD);
        assert(audio_backend_complete(context,media_gen,context->token,AUDIO_OK)==AUDIO_E_STALE);
        assert(audio_get_state(context)==AUDIO_FAULTED); /* late success cannot revive replacement */
        if(failure!=2)assert(configuration_requests==configs && observation.associated==3);
        /* Model actual lower-layer teardown before permitting fault rearm. */
        quiescent_result=AUDIO_E_BUSY;assert(audio_ws63_host_rearm(parent_gen)==AUDIO_E_BUSY);
        remote_op=reply_ready=0;quiescent_result=AUDIO_OK;
        assert(audio_ws63_host_rearm(parent_gen)==AUDIO_OK);
    }
    observation=(audio_session_observation){.generation=12,.role=1};
    assert(audio_ws63_host_attach(1,0)==AUDIO_OK);
    assert(audio_ws63_host_follow(1)==AUDIO_OK);
    /* Cancellation of a held control result must fault the public engine too,
     * even when the core has already retired its media and is disconnected. */
    observation.follow_epoch=19;
    assert(audio_ws63_host_follow(0)==AUDIO_E_CANCELLED);
    assert(audio_ws63_host_poll()==AUDIO_E_CANCELLED && audio_get_state(context)==AUDIO_FAULTED);
    assert(!follow_enabled && !context->stats.tx_used && !context->stats.rx_used);
    assert(events && !depth);puts("Public engine/platform/session coordinator models PASS; no RF/security acceptance");return 0;
}
