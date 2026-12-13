/* Actual session, owner and native consumer; mocked discovery/transport/radio.
 * Exercises the configured build path, not the older pre-channel campaign. */
#define WS63_TEST_CUSTOM_IOB_STATS 1
#define WS63_TEST_CUSTOM_LLCP_QUIESCENT 1
#include "service_channel_stubs.h"
static unsigned initial_map_requests;
static audio_result initial_map_result;
audio_result ws63_native_llcp_initial_map_request(uint16_t acb,uint32_t generation)
{ assert(!acb && generation && !irq && tid==15);++initial_map_requests;return initial_map_result; }
audio_result ws63_native_llcp_initial_map_read(uint16_t acb,uint32_t generation,ws63_initial_map_status *out)
{ assert(!acb && generation && out && !irq && tid==15);memset(out,0,sizeof(*out));out->generation=generation;return AUDIO_OK; }
static unsigned clock_reports;
audio_result audio_channel_clock_retry_report(const ws63_native_channel *c)
{ assert(c && !irq && tid==15 && !c->owned);++clock_reports;return AUDIO_OK; }
audio_result audio_channel_open_admission_report(ws63_service_channel *s)
{ assert(s && !irq && tid==15 && !s->native.owned && !s->bound);return AUDIO_OK; }
#include <stdarg.h>
#define AUDIO_SERVICE_CATALOG_H
#define AUDIO_SERVICE_PROPERTIES_H
audio_result audio_service_catalog_methods(uint16_t *,uint16_t *);
audio_result audio_service_catalog_events(uint16_t *,uint16_t *);
audio_result audio_service_properties_check_ap(uint8_t,uint16_t,uint8_t,const uint8_t *,size_t,unsigned);
int osal_printk(const char *,...);
#include "../app/audio_service_session.c"
/* Report serialization/native rows have their own real implementation test. */
audio_result audio_channel_map_report(const ws63_native_channel *c)
{ assert(c==&channel.native && !irq && tid==15);return AUDIO_OK; }
static unsigned saved_map_reports,parent_map_captures;
audio_result audio_channel_map_capture(const ws63_native_channel *c,audio_channel_parent_snapshot *s)
{
    assert(c==&channel.native && !irq && tid==15 && c->state==WS63_CHANNEL_CLOSED && !c->owned);
    ++parent_map_captures;*s=(audio_channel_parent_snapshot){.captured=1,.captured_us=now,
        .generation=c->generation,.epoch=c->epoch,.installation=c->build.map_installation,.task=15};return AUDIO_OK;
}
audio_result audio_channel_map_report_saved(const ws63_native_channel *c,const audio_channel_parent_snapshot *s)
{assert(c==&channel.native && !irq && tid==15 && s->captured && s->generation==c->generation && s->epoch==c->epoch);
 ++saved_map_reports;return AUDIO_OK;}
static unsigned fault_map_reports;
static unsigned transport_calls,source_phase_calls;
static unsigned radio_reports,radio_delivery_reports,phase_reads,ledger_reports,error_reports;
#ifdef WS63_AUDIO_QUERY_MEDIA
static unsigned query_fault_details;
static uint64_t query_fault_stall_us;
#endif
static unsigned parent_request_reports,parent_applied_reports;
static unsigned fault_retirement_reports,native_rx_used;
static audio_result phase_result=AUDIO_E_STATE;
static char last_radio[256];
static audio_result ssap_quiet=AUDIO_E_BUSY,llcp_quiet=AUDIO_E_BUSY;
static audio_result peer_report_quiet=AUDIO_OK;
audio_result ws63_native_llcp_peer_quiescent(const uint8_t address[6],uint32_t generation)
{ assert(address==channel.native.parent.peer && generation==owner.generation && !irq && tid==15);
  return parent_alive?AUDIO_E_BUSY:peer_report_quiet; }
audio_result audio_channel_map_fault_report(const ws63_native_channel *c,audio_result r,const ws63_iob_rx_phase_stats *p)
{ assert(c==&channel.native && !irq && tid==15 && !parent_alive && !owner.active && !channel.bound);
  assert(!native_rx_used && !retained_tx_stats.reserved_txpd && !retained_tx_stats.reserved_buffers);
  assert(r==phase_result && p==&phase);++fault_map_reports;return r; }
audio_result ws63_native_ssap_quiescent(uint16_t lcid,uint32_t g)
{ assert(lcid==4 && g && !irq && tid==15);return ssap_quiet; }
audio_result ws63_native_llcp_quiescent(uint16_t acb,uint32_t g)
{ assert(acb==0 && g && !irq && tid==15);return llcp_quiet; }
static uint8_t transport[160];static uint16_t transport_length;
static unsigned response_reserved,response_sent;
static audio_result reserve_result=AUDIO_OK;
static uint8_t final_response[8];static uint16_t final_length;
static audio_ssap server;
#if defined(WS63_AUDIO_PCM_SESSION) && !defined(WS63_AUDIO_PCM_COLD_CONTROL)
static audio_result local_idle_result=AUDIO_OK;
static audio_result parent_report_quiet=AUDIO_E_BUSY;
audio_result ws63_native_llcp_parent_retired(uint16_t acb,uint32_t g)
{ assert(acb==0 && g==owner.generation && !irq && tid==15);return parent_report_quiet; }
static unsigned idle_reads;
audio_result ws63_native_ssap_local_idle(uint16_t lcid,uint32_t g)
{
    assert(lcid==4 && g==owner.generation && !irq && tid==15);++idle_reads;
    if(local_idle_result!=AUDIO_OK)return local_idle_result;
    return server.tx_count || server.rx_count || server.pending || server.peer_pending || server.deferred_serial?AUDIO_E_BUSY:AUDIO_OK;
}
/* Isolated report-gate vectors. Temporarily model a disconnected owner; this
 * does not claim the surrounding same-generation reuse fixture disconnected. */
static void disconnected_report_gate(void)
{
    unsigned active=owner.active,bound=channel.bound;
    audio_result saved_ssap=ssap_quiet;
    owner.active=channel.bound=0;
    assert(audio_service_session_reports_ready(1)==AUDIO_E_BUSY && !normal_reports_released);
    assert(audio_service_session_reports_flush(1)==AUDIO_E_BUSY);
    ssap_quiet=AUDIO_OK;
    assert(audio_service_session_reports_flush(1)==AUDIO_E_BUSY); /* real parent still referenced */
    parent_report_quiet=AUDIO_OK;
    assert(audio_service_session_reports_ready(1)==AUDIO_OK && !normal_reports_released);
    assert(audio_service_session_reports_flush(1)==AUDIO_OK);
    assert(audio_service_session_reports_flush(1)==AUDIO_OK); /* emitted once */
    parent_report_quiet=AUDIO_E_BUSY;ssap_quiet=saved_ssap;
    owner.active=active;channel.bound=bound;
}
#endif
static unsigned wire_responses;
static uint8_t wire_response[16];static uint16_t wire_length;
static int server_task(void *u) { (void)u;return !irq && tid==15; }
static uint8_t server_access(void *u,uint16_t handle) { (void)u;return audio_service_session_access(handle); }
static uint8_t server_method(void *u,uint16_t handle,int command,const uint8_t *p,uint16_t n,uint8_t *out,uint16_t *length)
{ (void)u;return audio_service_session_method(handle,command,p,n,out,length); }
static audio_result server_send(void *u,const uint8_t *p,uint16_t n)
{ (void)u;assert(n<=sizeof(wire_response));memcpy(wire_response,p,n);wire_length=n;++wire_responses;return AUDIO_OK; }
static void server_complete(void *u,uint32_t g,uint16_t h,audio_result r,uint8_t e,const uint8_t *p,uint16_t n)
{ (void)u;(void)g;(void)h;(void)r;(void)e;(void)p;(void)n;assert(0); }
static void server_fault(void *u,audio_result r) { (void)u;(void)r;assert(0); }
static void server_request(const uint8_t *p,uint16_t n)
{
    uint8_t bytes[16]={0x13,3,17,0};assert(n<=12);memcpy(bytes+4,p,n);
    unsigned before=wire_responses;
    assert(audio_ssap_receive(&server,owner.generation,bytes,(uint16_t)(n+4u))==AUDIO_OK);
    assert(audio_ssap_poll(&server,now/1000u)==AUDIO_OK && wire_responses==before);
}
static void server_flush(void)
{
    unsigned before=wire_responses;
    assert(audio_ssap_poll(&server,now/1000u)==AUDIO_OK && wire_responses==before+1);
    assert(wire_length==final_length+2u && wire_response[0]==0x14 && wire_response[1]==3);
    assert(!memcmp(wire_response+2,final_response,final_length));
}
audio_result ws63_native_ssap_defer(uint16_t l,audio_ssap_response_token *t)
{ assert(l==4);if(reserve_result!=AUDIO_OK)return reserve_result;
  audio_result r=audio_ssap_defer(&server,t);if(r==AUDIO_OK)++response_reserved;return r; }
audio_result ws63_native_ssap_respond(uint16_t l,audio_ssap_response_token t,uint8_t error,const uint8_t *p,uint16_t n)
{ assert(l==4 && t.generation==owner.generation && t.serial==response_reserved && !error && n<=sizeof(final_response));
  audio_result r=audio_ssap_respond(&server,t,error,p,n);
  if(r==AUDIO_OK) { memcpy(final_response,p,n);final_length=n;++response_sent; }return r; }
static void pcm_received(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    (void)u;assert(!irq && h.id==2 && (h.generation==101 || h.generation==102));
    assert(i->length==320 && i->status==AUDIO_RX_VALID && i->time_quality==AUDIO_TIME_LOCAL);
    for(unsigned j=0;j<i->length;j++)assert(p[j]==0x63);
    ++delivered;
}
#ifdef WS63_TEST_CONTROL_OUTPUT
static unsigned model_control_output;
#endif
#ifdef WS63_TEST_SESSION_OUTPUT
int test_session_stream_active(void);
static unsigned model_session_stream_output;
#endif
int osal_printk(const char *f,...)
{
#ifdef WS63_TEST_SESSION_OUTPUT
    assert(!irq && tid==15);
    if(test_session_stream_active())++model_session_stream_output;
    va_list output;va_start(output,f);vprintf(f,output);va_end(output);
#endif
#ifdef WS63_TEST_CONTROL_OUTPUT
    if(strstr(f,"SERVICE_REMOTE_CALL") || strstr(f,"SERVICE_REMOTE_REPLY") || strstr(f,"PCM_CONFIG_LOCAL") ||
       strstr(f,"SERVICE_MEDIA"))++model_control_output;
#endif
#ifdef WS63_AUDIO_PCM_BASELINE_JOURNAL
    char line[512];va_list args;va_start(args,f);int n=vsnprintf(line,sizeof(line),f,args);va_end(args);
    assert(n>=0 && (size_t)n<sizeof(line));
    assert(!strstr(line,"opcode=3 ") && !strstr(line,"opcode=4 "));
    if(strstr(line,"SERVICE_MEDIA") || strstr(line,"PCM_CONFIG_SERVE"))
        assert(!strstr(line,"value=03") && !strstr(line,"value=04") &&
            !strstr(line,"request=03") && !strstr(line,"request=04"));
#endif

    if(strstr(f," SERVICE_CHANNEL_FAULT_RETIRED ")) {
        assert(!irq && tid==15 && !parent_alive && !owner.active && !channel.bound);
        assert(!native_rx_used && !retained_tx_stats.reserved_txpd && !retained_tx_stats.reserved_buffers);
        ++fault_retirement_reports;
    }
    if(strstr(f," PARENT_RECONFIGURE ")) { assert(!irq && tid==15);++parent_request_reports; }
    if(strstr(f," PARENT_RECONFIGURED ")) { assert(!irq && tid==15);++parent_applied_reports; }
    if(strstr(f," RX_RADIO ")) {
        assert(!irq && tid==15);++radio_reports;
        va_list ap;va_start(ap,f);int n=vsnprintf(last_radio,sizeof(last_radio),f,ap);va_end(ap);
        assert(n>0 && (size_t)n<sizeof(last_radio));
    }
    if(strstr(f," TX_LEDGER ")) {
        assert(!irq && tid==15);
#ifdef WS63_AUDIO_QUERY_MEDIA
        if(query_fault_stall_us) {
            assert(query_fault_output_released && !normal_reports_released && !parent_alive &&
                   !channel.bound && !channel.tx_open && !channel.rx.initialized && !channel.native.owned);
            now+=query_fault_stall_us;
        }
#endif
        /* Normal ledger follows the actual close marker; faults remain faulted. */
        if(!channel.fault && !channel.native.fault && !owner.channel_fault)assert(reported_retired);
        ++ledger_reports;
    }
#ifdef WS63_AUDIO_QUERY_MEDIA
    if(strstr(f," QUERY_FAULT_DETAIL ")) {
        assert(!irq && tid==15 && query_fault_output_released && !normal_reports_released);
        ++query_fault_details;
    }
#endif
    if(strstr(f," RX_ERROR ")) { assert(!irq && tid==15);++error_reports; }
    if(strstr(f," RX_RADIO_DELIVERY ")) { assert(!irq && tid==15);++radio_delivery_reports; }
    return 0;
}
int ws63_native_ssap_handle_exists(uint16_t h) { return h==17; }
audio_result audio_service_catalog_methods(uint16_t *l,uint16_t *r) { *l=17;*r=33;return AUDIO_OK; }
audio_result audio_service_catalog_events(uint16_t *l,uint16_t *r) { *l=18;*r=34;return AUDIO_OK; }
audio_result ws63_native_ssap_events(uint16_t l,const uint16_t *h,uint8_t n,audio_ssap_event cb,void *u)
{ assert(l==4 && *h==34 && n==1 && cb && !u);return AUDIO_OK; }
audio_result ws63_native_ssap_notify(uint16_t l,uint16_t h,const uint8_t *p,uint16_t n)
{ (void)l;(void)h;(void)p;(void)n;return AUDIO_E_UNSUPPORTED; }
audio_result audio_service_properties_check_ap(uint8_t c,uint16_t cn,uint8_t a,const uint8_t *v,size_t n,unsigned s)
{ (void)c;(void)cn;(void)a;(void)v;(void)n;(void)s;return AUDIO_E_BUSY; }
static audio_result transport_result=AUDIO_OK;
static void (*transport_hook)(const uint8_t *,uint16_t);
audio_result ws63_native_ssap_call(uint16_t l,uint16_t h,int command,const uint8_t *p,uint16_t n)
{
    assert(l==4 && h==33 && !command && n<=sizeof(transport));
    memcpy(transport,p,n);transport_length=n;++transport_calls;
    if(transport_hook)transport_hook(p,n);
    return transport_result;
}
void ws63_native_iob_stats(ws63_native_stats *out) { memset(out,0,sizeof(*out));out->used=(uint16_t)native_rx_used; }
/* Native custody is an external boundary in these session/request models.
 * Real FIFO/descriptor/callback retirement is tested in test_native.c. */
audio_result ws63_native_iob_rx_custody_read(ws63_native_rx_custody *out)
{ (void)out;return AUDIO_E_UNSUPPORTED; }
audio_result ws63_native_iob_rx_status_read(uint16_t h,uint32_t g,
    ws63_rx_status_summary *out,unsigned index,ws63_rx_status_bin *bin)
{
    assert(!irq && tid==15 && h==3 && g && !index && !bin);
    *out=(ws63_rx_status_summary){.generation=g};return phase_result;
}
audio_result ws63_native_iob_rx_error_read(uint16_t h,uint32_t g,
    ws63_iob_rx_phase_stats *out,unsigned index,ws63_iob_rx_phase *row)
{
    assert(!irq && tid==15 && h==3 && g && !index && !row);
    memset(out,0,sizeof(*out));out->generation=g;return phase_result;
}
audio_result ws63_native_iob_rx_phase_read(uint16_t h,uint32_t g,
    ws63_iob_rx_phase_stats *out,unsigned index,ws63_iob_rx_phase *row)
{
    assert(!irq && tid==15 && h==3 && g);(void)index;(void)row;++phase_reads;
    memset(out,0,sizeof(*out));
    if(phase_result==AUDIO_OK) {
        out->generation=g;out->sync_closed=64;out->sync_missing=32;
        out->sync_losses=1;out->sync_lost=1;
    }
    return phase_result;
}
#include "ws63_native_work.h"
void ws63_native_work_get_stats(ws63_native_work_stats *out) { memset(out,0,sizeof(*out)); }
audio_result ws63_native_tx_source_origin(uint16_t handle,uint32_t generation,uint32_t period,uint64_t *origin,uint64_t *producer)
{ assert(handle==3 && generation==1 && period==10000);++source_phase_calls;*producer=now;*origin=now+5000;return AUDIO_OK; }
static void failed_radio_report(void)
{
    /* Bounded report fixture only: not a simulated successful radio recovery.
     * Preserve FAULTED and borrowed resources while crossing the real report
     * boundary; the earlier normal session exercises actual owner teardown. */
    unsigned reports=radio_reports,reads=phase_reads,ledgers=ledger_reports,errors=error_reports;
    channel=(ws63_service_channel){.bound=1,.task=15,.generation=11,.media_enabled=1,
        .fault=AUDIO_E_TIMEOUT,.native={.handle=3,.state=WS63_CHANNEL_FAULTED},
        .tx_final_valid=1};
    reported_radio=reported_retired=reported_ledger=0;phase_result=AUDIO_OK;
    radio_report_if_quiet();assert(radio_reports==reports && phase_reads==reads);
    channel.native.native_retired=1;channel.tx_open=1;
    radio_report_if_quiet();assert(radio_reports==reports && phase_reads==reads);
    channel.tx_open=0;channel.rx.initialized=1;
    radio_report_if_quiet();assert(radio_reports==reports && phase_reads==reads);
    channel.rx.initialized=0;channel.rx_epoch_active=1;
    radio_report_if_quiet();assert(radio_reports==reports && phase_reads==reads);
    channel.rx_epoch_active=0;channel.rx.stats.used=1;
    radio_report_if_quiet();assert(radio_reports==reports && phase_reads==reads);
    channel.rx.stats.used=0;channel.rx.busy=1;
    radio_report_if_quiet();assert(radio_reports==reports && phase_reads==reads);
    channel.rx.busy=0;
    irq=1;assert(audio_service_session_channel_poll()==AUDIO_E_CONTEXT);irq=0;
    tid=16;assert(audio_service_session_channel_poll()==AUDIO_E_CONTEXT);tid=15;
    channel.busy=1;assert(audio_service_session_channel_poll()==AUDIO_E_CONTEXT);channel.busy=0;
    assert(radio_reports==reports && phase_reads==reads && ledger_reports==ledgers && error_reports==errors);
    radio_report_if_quiet();assert(radio_reports==reports+1 && phase_reads==reads+2 && reported_radio);
    assert(strstr(last_radio,"result=0 generation=11 closed=64 missing=32 losses=1 recovered=0 invalid=0 lost=1 expired=0 irq=0"));
    radio_report_if_quiet();assert(radio_reports==reports+1 && phase_reads==reads+2);
    assert(channel.native.state==WS63_CHANNEL_FAULTED && channel.fault==AUDIO_E_TIMEOUT);
    assert(ledger_reports==ledgers+1 && error_reports==errors+1 && !reported_retired);
    /* A failed read has the requested generation and explicit error, never a
     * synthetic zero-loss success. Rebinding resets this report latch. */
    reported_radio=reported_ledger=0;channel.generation=12;phase_result=AUDIO_E_STATE;
    radio_report_if_quiet();assert(radio_reports==reports+2 && phase_reads==reads+4);
    assert(strstr(last_radio,"result=-3 generation=12 closed=0"));
    radio_report_if_quiet();assert(radio_reports==reports+2);
    assert(radio_delivery_reports==radio_reports);
    assert(ledger_reports==ledgers+2 && error_reports==errors+2);
}

#ifdef WS63_AUDIO_PCM_SESSION
static unsigned parent_locks,parent_submissions;
static audio_result parent_queue;
static uint16_t parent_expected_interval=160;
unsigned osal_irq_lock(void) { return parent_locks++; }
void osal_irq_restore(unsigned k) { assert(parent_locks==k+1);parent_locks=k; }
audio_result ws63_native_hci_rx_quiescent(uint16_t acb) { assert(!acb);return parent_queue; }
audio_result ws63_native_hci_owner_quiescent(void) { return AUDIO_OK; }
audio_result ws63_native_connection_quiescent(void) { return AUDIO_OK; }
errcode_t sle_update_connect_param(sle_connection_param_update_t *p)
{
    assert(!parent_locks && p->conn_id==7 && p->interval_min==parent_expected_interval && p->interval_max==parent_expected_interval &&
        !p->max_latency && p->supervision_timeout==200);
    assert(parent_update.issuing && channel.parent_update_owner==&parent_update);
    ++parent_submissions;
    sle_connection_param_update_evt_t e={parent_expected_interval,0,200};
    tid=20;audio_service_session_parent_notify(7,0,&e);tid=15;
#ifdef WS63_AUDIO_PCM_BASELINE_JOURNAL
    assert(journal_attempts>10);
#endif
    return 0;
}
static void parent_bind_fixture(uint32_t generation,uint8_t role)
{
    parent_alive=1;parent.acb=0;parent.timeout_native=200;parent.reference.interval_ticks=80;
    parent.reference.sequence=1;parent.reference.observed_us=now;
    assert(audio_service_session_bind(4,generation,9)==AUDIO_OK);
    assert(audio_service_session_channel_bind(0,role)==AUDIO_OK);
}
static void parent_native_applied(uint16_t interval)
{
    ++now;++parent.reference.sequence;
    parent.reference.interval_ticks=interval;parent.reference.observed_us=now;
}
static void parent_reconfiguration_test(void)
{
    unsigned submitted=parent_submissions;
    parent.protection=0;parent_queue=AUDIO_OK;llcp_quiet=AUDIO_OK;
    parent_bind_fixture(26,0);
    assert(audio_service_session_parent_prepare(7,10000)==AUDIO_OK);
    assert(audio_service_session_parent_reconfigure(25,1,7,20000)==AUDIO_E_STALE);
    assert(audio_service_session_parent_reconfigure(26,0,7,20000)==AUDIO_E_ARGUMENT);
    assert(audio_service_session_parent_reconfigure(26,1,8,20000)==AUDIO_E_STALE);
    assert(audio_service_session_parent_reconfigure(26,1,7,10000)==AUDIO_E_UNSUPPORTED);
    assert(audio_service_session_parent_reconfigure(26,1,7,5000)==AUDIO_E_UNSUPPORTED);
    uint64_t saved_now=now;now=UINT64_MAX;
    assert(audio_service_session_parent_reconfigure(26,1,7,20000)==AUDIO_E_ARGUMENT);
    now=parent_session.last_us-1;
    assert(audio_service_session_parent_reconfigure(26,1,7,20000)==AUDIO_E_STALE);
    now=saved_now;
#define MEDIA_BUSY(field,value) do { \
    __typeof__(field) saved=field;field=value; \
    assert(audio_service_session_parent_reconfigure(26,1,7,20000)==AUDIO_E_BUSY);field=saved; \
    assert(parent_session.ready && !parent_session.request_epoch && parent_submissions==submitted); \
} while(0)
    MEDIA_BUSY(channel.ready,1);MEDIA_BUSY(channel.native.owned,1);
    MEDIA_BUSY(channel.native.polling,1);MEDIA_BUSY(channel.native.build.retained,1);
    MEDIA_BUSY(channel.tx_open,1);MEDIA_BUSY(channel.rx.initialized,1);
    MEDIA_BUSY(channel.rx.busy,1);MEDIA_BUSY(channel.rx.stats.used,1);
    MEDIA_BUSY(channel.rx_epoch_active,1);MEDIA_BUSY(owner.associated,3);
    MEDIA_BUSY(owner.queued,1);MEDIA_BUSY(owner.inflight,1);MEDIA_BUSY(owner.dispatching,1);
#undef MEDIA_BUSY
    parent_queue=AUDIO_E_BUSY;
    assert(audio_service_session_parent_reconfigure(26,1,7,20000)==AUDIO_E_BUSY);
    uint64_t deadline=parent_session.deadline_us;
    assert(parent_session.request_epoch==1 && !parent_session.ready && channel.parent_update_pending);
    now+=100;
    assert(audio_service_session_parent_reconfigure(26,1,7,20000)==AUDIO_E_BUSY);
    assert(parent_session.deadline_us==deadline && parent_submissions==submitted);
    assert(parent_request_reports==1 && !parent_applied_reports);
    assert(audio_service_session_parent_reconfigure(26,2,7,10000)==AUDIO_E_BUSY);
    assert(audio_service_session_parent_prepare(7,10000)==AUDIO_E_STALE);
    parent_queue=AUDIO_OK;
    assert(audio_service_session_parent_reconfigure(26,1,7,20000)==AUDIO_E_BUSY && parent_submissions==submitted+1);
    assert(audio_service_session_parent_reconfigure(26,1,7,20000)==AUDIO_E_BUSY && parent_submissions==submitted+1);
    parent_native_applied(160);
    assert(audio_service_session_parent_reconfigure(26,1,7,20000)==AUDIO_OK);
    assert(parent_session.ready && !channel.parent_update_pending && parent_update.revision);
    uint32_t revision=parent_update.revision;
    assert(audio_service_session_parent_reconfigure(26,1,7,10000)==AUDIO_E_STALE);
    /* A successful native close can retain diagnostics; no live IOB/pool is
     * reinitialized by parent reconfiguration. Full IOB release has its own tests. */
    channel.native.state=WS63_CHANNEL_CLOSED;
    channel.native.build.retained=channel.native.native_retired=1;
    parent_expected_interval=80;
    assert(audio_service_session_parent_reconfigure(26,2,7,10000)==AUDIO_E_BUSY && parent_submissions==submitted+2);
    assert(parent_update.revision==revision+1 && channel.parent_update_pending);
    assert(audio_service_session_parent_reconfigure(26,1,7,20000)==AUDIO_E_STALE);
    parent_native_applied(80);
    assert(audio_service_session_parent_reconfigure(26,2,7,10000)==AUDIO_OK);
    parent_expected_interval=160;
    assert(audio_service_session_parent_reconfigure(26,3,7,20000)==AUDIO_E_BUSY && parent_submissions==submitted+3);
    parent_native_applied(160);
    assert(audio_service_session_parent_reconfigure(26,3,7,20000)==AUDIO_OK);
    audio_service_session_close();assert(audio_service_session_parent_retire(26)==AUDIO_OK);

    /* T never makes a competing local request. Cancellation fences even a
     * peer-owned wait with no local manager, including late actual activation. */
    submitted=parent_submissions;parent_bind_fixture(27,1);
    assert(audio_service_session_parent_prepare(7,10000)==AUDIO_OK);
    assert(audio_service_session_parent_reconfigure(27,1,7,20000)==AUDIO_E_BUSY);
    assert(parent_submissions==submitted);audio_service_session_parent_cancel();
    parent_native_applied(160);
    assert(audio_service_session_parent_reconfigure(27,1,7,20000)==AUDIO_E_CANCELLED);
    assert(channel.parent_update_pending && !parent_session.ready && audio_service_session_needs_parent_close());
    audio_service_session_close();assert(audio_service_session_parent_retire(27)==AUDIO_OK);
    parent_bind_fixture(28,1);
    assert(audio_service_session_parent_prepare(7,10000)==AUDIO_OK);
    assert(audio_service_session_parent_reconfigure(28,1,7,20000)==AUDIO_E_BUSY);
    parent_native_applied(160);
    assert(audio_service_session_parent_reconfigure(28,1,7,20000)==AUDIO_OK);
    assert(audio_service_session_parent_reconfigure(28,2,7,10000)==AUDIO_E_BUSY);
    parent_native_applied(80);
    assert(audio_service_session_parent_reconfigure(28,2,7,10000)==AUDIO_OK && parent_submissions==submitted);
    audio_service_session_close();assert(audio_service_session_parent_retire(28)==AUDIO_OK);
    parent_bind_fixture(29,0);
    assert(audio_service_session_parent_prepare(7,10000)==AUDIO_OK);
    parent_queue=AUDIO_E_BUSY;
    assert(audio_service_session_parent_reconfigure(29,1,7,20000)==AUDIO_E_BUSY);
    now=parent_session.deadline_us;
    assert(audio_service_session_parent_reconfigure(29,1,7,20000)==AUDIO_E_TIMEOUT);
    assert(parent_submissions==submitted && audio_service_session_needs_parent_close());
    parent_queue=AUDIO_OK;audio_service_session_close();
    assert(audio_service_session_parent_retire(29)==AUDIO_OK);
    assert(parent_request_reports==7 && parent_applied_reports==5);
}
static void parent_session_test(void)
{
    /* Earlier report fixture deliberately creates a fault. This resets only
     * that test fixture; production cannot erase manager/channel ownership. */
    memset(&channel,0,sizeof(channel));memset(&owner,0,sizeof(owner));
    memset(&peer,0,sizeof(peer));memset(&parent,0,sizeof(parent));now=100000;
    parent_bind_fixture(20,0);
    assert(audio_service_session_parent_prepare(7,10000)==AUDIO_OK && !parent_submissions);
    assert(parent_session.ready && !channel.parent_update_pending);
    assert(audio_service_session_parent_prepare(8,10000)==AUDIO_E_STALE);
    assert(audio_service_session_parent_prepare(7,20000)==AUDIO_E_STALE);
    audio_service_session_close();llcp_quiet=AUDIO_E_BUSY;
    assert(audio_service_session_parent_retire(20)==AUDIO_E_BUSY);
    assert(audio_service_session_bind(4,21,9)==AUDIO_E_BUSY);
    llcp_quiet=AUDIO_OK;parent_queue=AUDIO_E_BUSY;
    assert(audio_service_session_parent_retire(20)==AUDIO_E_BUSY);
    parent_queue=AUDIO_OK;assert(audio_service_session_parent_retire(20)==AUDIO_OK);
    parent_bind_fixture(21,0);
    assert(audio_service_session_parent_prepare(7,20000)==AUDIO_E_BUSY && parent_submissions==1);
    assert(channel.parent_update_pending && parent_update.notified && !parent_session.ready);
    assert(audio_service_session_parent_prepare(7,20000)==AUDIO_E_BUSY && parent_submissions==1);
    parent.reference.interval_ticks=160;++parent.reference.sequence;++now;parent.reference.observed_us=now;
    assert(audio_service_session_parent_prepare(7,20000)==AUDIO_OK && parent_update.state==WS63_PARENT_APPLIED);
    assert(!channel.parent_update_pending && channel.parent_update_owner==&parent_update);
    assert(audio_service_session_parent_retire(21)==AUDIO_E_BUSY); /* real service still owns channel */
    audio_service_session_close();
    assert(audio_service_session_quiescent(21)==AUDIO_OK && parent_update.state==WS63_PARENT_RETIRED);
    assert(!channel.parent_update_owner);
    parent_bind_fixture(22,1);
    assert(audio_service_session_parent_prepare(7,20000)==AUDIO_E_BUSY && parent_submissions==1);
    assert(channel.parent_update_pending);
    parent.reference.interval_ticks=160;++now;parent.reference.observed_us=now;
    assert(audio_service_session_parent_prepare(7,20000)==AUDIO_OK && parent_submissions==1);
    audio_service_session_close();assert(audio_service_session_parent_retire(22)==AUDIO_OK);
    parent_bind_fixture(23,0);
    assert(audio_service_session_parent_prepare(7,20000)==AUDIO_E_BUSY && parent_submissions==2);
    audio_service_session_parent_cancel();
    assert(audio_service_session_needs_parent_close());
    assert(audio_service_session_parent_prepare(7,20000)==AUDIO_E_CANCELLED);
    audio_service_session_close();parent_queue=AUDIO_E_BUSY;
    assert(audio_service_session_parent_retire(23)==AUDIO_E_BUSY);
    parent_queue=AUDIO_OK;assert(audio_service_session_parent_retire(23)==AUDIO_OK);
    parent_bind_fixture(24,1);
    assert(audio_service_session_parent_prepare(7,20000)==AUDIO_E_BUSY);
    now+=2000000;
    assert(audio_service_session_parent_prepare(7,20000)==AUDIO_E_TIMEOUT && audio_service_session_needs_parent_close());
    audio_service_session_close();assert(audio_service_session_parent_retire(24)==AUDIO_OK);
    parent_bind_fixture(25,0);parent.protection=1;
    assert(audio_service_session_parent_prepare(7,10000)==AUDIO_E_SECURITY && parent_submissions==2);
    audio_service_session_close();assert(audio_service_session_parent_retire(25)==AUDIO_OK);
    assert(!parent_locks);
    parent_reconfiguration_test();
}
#endif
static size_t configuration_entry(uint8_t *wire,size_t at,uint8_t ap,const uint8_t *value,size_t n)
{
    wire[at++]=ap;wire[at++]=(uint8_t)n;wire[at++]=0;memcpy(wire+at,value,n);return at+n;
}
static void configuration_pair_test(void)
{
    unsigned before=opens;parent_alive=1;
    for(unsigned test=0;test<4;test++) {
        uint32_t gen=4+test;assert(audio_service_session_bind(4,gen,9)==AUDIO_OK);
        assert(audio_service_session_channel_bind(0,0)==AUDIO_OK);
        uint8_t wire[160]={AUDIO_AS_CONFIGURE,2},value[67],reply[84];size_t at=2;
        audio_pcm_format f=audio_pcm_16k(10000);
        for(unsigned i=0;i<2;i++) {
            unsigned ap=(test&1)?2u-i:1u+i;
            audio_as_sle_qos q={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=60,
                .set_id=(uint8_t)(test>=2?ap:1),.group_id=(uint8_t)(test<2?ap:1)};
            size_t n=0;assert(audio_as_encode_pcm_configuration(&f,&q,ap==1?1:9,value,sizeof(value),&n)==AUDIO_OK);
            at=configuration_entry(wire,at,(uint8_t)ap,value,n);
        }
        /* Short response storage cannot publish even the first accepted AP. */
        uint16_t n=4;
        assert(audio_service_session_method(17,0,wire,(uint16_t)at,reply,&n)==5);
        assert(!owner.ap[0].present && !owner.ap[1].present && !owner.dispatching);
        n=sizeof(reply);assert(audio_service_session_method(17,0,wire,(uint16_t)at,reply,&n)==0);
        uint8_t first=(test&1)?2:1,second=(uint8_t)(3-first);
        const uint8_t expected[]={1,2,first,0,second,0x87,3};
        assert(n==sizeof(expected) && !memcmp(reply,expected,n));
        assert(owner.ap[first-1].present==7 && !owner.ap[second-1].present);
        assert(!owner.queued && opens==before);audio_service_session_close();
        assert(!owner.active && !channel.bound);
    }
    assert(audio_service_session_bind(4,8,9)==AUDIO_OK);
    assert(audio_service_session_channel_bind(0,0)==AUDIO_OK);
    uint8_t wire[160]={AUDIO_AS_CONFIGURE,1},value[67],reply[84];size_t used=0,at;
    audio_pcm_format f=audio_pcm_16k(10000);
    audio_as_sle_qos q={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=60,.set_id=1,.group_id=1};
    assert(audio_as_encode_pcm_configuration(&f,&q,1,value,sizeof(value),&used)==AUDIO_OK);
    at=configuration_entry(wire,2,1,value,used);uint16_t n=sizeof(reply);
    assert(audio_service_session_method(17,0,wire,(uint16_t)at,reply,&n)==0 && reply[3]==0);
    q.group_id=2;
    assert(audio_as_encode_pcm_configuration(&f,&q,9,value,sizeof(value),&used)==AUDIO_OK);
    at=configuration_entry(wire,2,2,value+53,14);n=sizeof(reply);
    assert(audio_service_session_method(17,0,wire,(uint16_t)at,reply,&n)==0 && owner.ap[1].present==4);
    /* Full rejected proposal must clear the previous partial metadata. */
    at=configuration_entry(wire,2,2,value,used);n=sizeof(reply);
    assert(audio_service_session_method(17,0,wire,(uint16_t)at,reply,&n)==0 && reply[3]==0x87 && !owner.ap[1].present);
    at=configuration_entry(wire,2,2,value+53,14);n=sizeof(reply);
    assert(audio_service_session_method(17,0,wire,(uint16_t)at,reply,&n)==0 && owner.ap[1].present==4);
    at=configuration_entry(wire,2,2,value,37);n=sizeof(reply);
    assert(audio_service_session_method(17,0,wire,(uint16_t)at,reply,&n)==0 && owner.ap[1].present==5);
    audio_as_configuration partial=owner.ap[1];
    at=configuration_entry(wire,2,2,value+37,16);n=sizeof(reply);
    assert(audio_service_session_method(17,0,wire,(uint16_t)at,reply,&n)==0 && reply[3]==0x87);
    assert(!memcmp(&partial,&owner.ap[1],sizeof(partial)) && !owner.queued);
    /* Retrying just QoS with the supported shared group succeeds. Runtime
     * parent availability is intentionally not a static CONFIGURE decision. */
    value[41]=1;parent_alive=0;
    at=configuration_entry(wire,2,2,value+37,16);n=sizeof(reply);
    assert(audio_service_session_method(17,0,wire,(uint16_t)at,reply,&n)==0 && reply[3]==0 && owner.ap[1].present==7);
    parent_alive=1;assert(owner.ap[0].qos.group_id==1 && owner.ap[1].qos.group_id==1 && opens==before);
    audio_service_session_close();assert(!owner.active && !channel.bound);
}
static void follow_failure_test(void)
{
    for(unsigned scenario=0;scenario<4;scenario++) {
        uint32_t generation=10u+scenario; /* after config fixture gen9, before parent fixture gen20 */
        if(server.active) {
            assert(audio_ssap_close(&server)==AUDIO_OK);
            assert(audio_ssap_poll(&server,now/1000u)==AUDIO_OK);
        }
        assert(audio_ssap_open(&server,generation,251,1,now/1000u)==AUDIO_OK);
        response_reserved=0;parent_alive=1;observed=retired=0;
        parent=(ws63_iob_parent){.timeout_native=200,.duration_88_ticks=8,.duration_92_ticks=8,
            .reference={.generation=generation,.role=0,.interval_ticks=80,.remote_tick=1000,.observed_us=now}};
        assert(audio_service_session_bind(4,generation,9)==AUDIO_OK);
        assert(audio_service_session_channel_bind(0,0)==AUDIO_OK);
#ifdef WS63_AUDIO_PCM_SESSION
        assert(audio_service_session_parent_prepare(7,10000)==AUDIO_OK);
#endif
        audio_pcm_format f=audio_pcm_16k(10000);
        assert(audio_service_session_configure(1,&f)==AUDIO_OK);
        assert(audio_service_session_local(AUDIO_AS_OPEN)==AUDIO_OK);
        assert(audio_service_session_channel_poll()==AUDIO_E_BUSY);
        assert(audio_service_session_channel_event(generation,WS63_LLCP_TX_ACK,AUDIO_IOB_ESTABLISH,NULL,AUDIO_OK)==AUDIO_OK);
        observed=1;assert(audio_service_session_channel_poll()==AUDIO_OK);
        assert(audio_service_session_follow(generation,1)==AUDIO_OK);
        const uint8_t release[]={5,2,1,1,2,1};unsigned replies=response_sent;
        server_request(release,sizeof(release));
        assert(audio_service_session_channel_poll()==AUDIO_E_BUSY);
        retired=1;assert(audio_service_session_channel_poll()==AUDIO_OK);
        assert(follow.waiting && response_sent==replies && audio_service_session_reuse(generation)==AUDIO_OK);
        uint32_t epoch=follow.epoch;
        if(scenario==3)assert(audio_service_session_follow_ready(generation,epoch)==AUDIO_OK);
        if(scenario==1)assert(audio_service_session_follow(generation,0)==AUDIO_OK);
        else now=follow.deadline; /* Native is already quiet; only public fence times out. */
        if(scenario==2)assert(audio_service_session_follow_ready(generation,epoch)==AUDIO_E_TIMEOUT);
        assert(audio_service_session_channel_poll()==(scenario==1?AUDIO_E_CANCELLED:AUDIO_E_TIMEOUT));
        assert(response_sent==replies+1 && final_response[3]==12 && final_response[5]==12);
        assert(!follow.waiting && !deferred.active && !channel.native.owned && !channel.tx_open);
        assert(audio_service_session_follow_ready(generation,epoch)==AUDIO_E_STATE);
        server_flush();audio_service_session_close();assert(!owner.active && !channel.bound);
        assert(audio_ssap_close(&server)==AUDIO_OK);
        assert(audio_ssap_poll(&server,now/1000u)==AUDIO_OK);
        assert(audio_service_session_quiescent(generation)==AUDIO_OK);
    }
}
static void empty_security_barrier(void)
{
    assert(audio_service_session_security_quiescent(0)==AUDIO_E_ARGUMENT);
    assert(audio_service_session_security_quiescent(1)==AUDIO_OK);
    irq=1;assert(audio_service_session_security_quiescent(1)==AUDIO_E_CONTEXT);irq=0;
#define HELD(field) do { field=1;assert(audio_service_session_security_quiescent(1)!=AUDIO_OK);field=0; } while(0)
    HELD(owner.active);HELD(owner.queued);HELD(owner.dispatching);HELD(owner.inflight);
    HELD(channel.bound);HELD(channel.native.owned);HELD(channel.native.polling);
    HELD(channel.native.build.retained);HELD(channel.tx_open);HELD(channel.rx.stats.used);
    HELD(channel.rx.busy);HELD(channel.rx_epoch_active);HELD(deferred.active);HELD(peer.pending);
    HELD(follow.waiting);
#undef HELD
    owner.generation=2;channel.task=tid;
    assert(audio_service_session_security_quiescent(1)==AUDIO_E_STALE);owner.generation=0;channel.task=0;
    owner.generation=1;session_task=tid;owner.active=1;
    assert(audio_service_session_security_quiescent(1)==AUDIO_E_BUSY);
    owner.active=0;deferred.active=1;
    assert(audio_service_session_security_quiescent(1)==AUDIO_E_BUSY);
    deferred.active=0;
    assert(audio_service_session_security_quiescent(1)==AUDIO_OK);
    assert(audio_service_session_security_quiescent(2)==AUDIO_E_STALE);
    owner.generation=0;session_task=0;
    session_task=tid+1;assert(audio_service_session_security_quiescent(1)==AUDIO_E_CONTEXT);session_task=0;
}
#ifdef WS63_AUDIO_PCM_BASELINE_JOURNAL
/* Observation failure must not alter the real session/owner/retirement model,
 * and must never fall back to synchronous media-control output. */
static unsigned journal_attempts;
audio_result ws63_control_journal_wire(ws63_control_kind k,uint32_t p,uint32_t g,uint16_t h,
    uint32_t e,uint8_t o,uint8_t x,const uint8_t *v,uint16_t n,const uint8_t *r,uint16_t m)
{ (void)k;(void)p;(void)g;(void)h;(void)e;(void)o;(void)x;(void)v;(void)n;(void)r;(void)m;
  ++journal_attempts;return AUDIO_E_RESOURCE; }
audio_result ws63_control_journal_immediate(uint32_t p,uint32_t g,uint16_t h,uint8_t o,uint8_t x,
    uint8_t a,uint8_t b,const uint8_t *v,uint16_t n,const uint8_t *r,uint16_t m)
{ (void)a;(void)b;return ws63_control_journal_wire(WS63_CONTROL_IMMEDIATE,p,g,h,0,o,x,v,n,r,m); }
#endif
int main(void)
{
    empty_security_barrier();
    /* Retain the common helpers in this test's compiled boundary fixture. */
    (void)setup;(void)method;
    audio_ssap_ops server_ops={.in_task=server_task,.send=server_send,.access=server_access,
        .method=server_method,.complete=server_complete,.fault=server_fault};
    assert(audio_ssap_init(&server,&server_ops)==AUDIO_OK);
    assert(audio_ssap_open(&server,1,251,1,now/1000u)==AUDIO_OK);
    parent=(ws63_iob_parent){.reference={.generation=1,.role=0,.interval_ticks=80,.remote_tick=1000},
        .duration_88_ticks=8,.duration_92_ticks=8};
    assert(audio_service_session_bind(4,1,9)==AUDIO_OK);
    initial_map_result=AUDIO_E_RESOURCE;
    assert(audio_service_session_channel_bind(0,0)==AUDIO_E_RESOURCE && !channel.bound);
    initial_map_result=AUDIO_OK;
    assert(audio_service_session_channel_bind(0,0)==AUDIO_OK);
    assert(audio_service_session_channel_bind(0,0)==AUDIO_OK);
    assert(audio_service_session_channel_bind(0,1)==AUDIO_E_BUSY);
#ifdef WS63_AUDIO_PCM_SESSION
    parent.timeout_native=200;parent.reference.observed_us=now;
    assert(audio_service_session_parent_prepare(7,10000)==AUDIO_OK);
#endif
    assert(audio_service_session_local(AUDIO_AS_OPEN)==AUDIO_E_DATA && !owner.queued);
    audio_pcm_format requested=audio_pcm_16k(20000);
    assert(audio_service_session_configure(1,&requested)==AUDIO_E_UNSUPPORTED);
    assert(audio_service_session_configure(0,&requested)==AUDIO_E_UNSUPPORTED);
    assert(!owner.ap[0].present && !owner.ap[1].present && !transport_calls && !peer.pending);
    requested=audio_pcm_16k(10000);
    assert(audio_service_session_configure(2,&requested)==AUDIO_E_ARGUMENT);
    assert(audio_service_session_configure(1,NULL)==AUDIO_E_ARGUMENT);
    irq=1;assert(audio_service_session_configure(1,&requested)==AUDIO_E_CONTEXT);irq=0;
    assert(audio_service_session_configure(1,&requested)==AUDIO_OK);
    assert(owner.ap[0].present==7 && owner.ap[1].present==7);
    assert(owner.ap[0].metadata[owner.ap[0].metadata_length-1]==1);
    assert(owner.ap[1].metadata[owner.ap[1].metadata_length-1]==9);
    assert(audio_service_session_configure(0,&requested)==AUDIO_OK && transport_calls==1 && transport_length==142);
    uint8_t previous[160];size_t previous_length=request(3,previous);
    assert(previous_length==transport_length && !memcmp(previous,transport,previous_length));
    assert(transport[71]==9 && transport[141]==1); /* opposite source identities */
    assert(audio_service_session_remote_result()==AUDIO_E_BUSY);
    const uint8_t configured[]={1,2,1,0,2,0};
    audio_service_session_complete(99,33,AUDIO_OK,0,configured,sizeof(configured));
    assert(audio_service_session_remote_result()==AUDIO_E_BUSY);
    audio_service_session_complete(1,33,AUDIO_OK,0,configured,sizeof(configured));
    assert(audio_service_session_remote_result()==AUDIO_OK && !audio_service_session_channel_ready());
    assert(audio_service_session_local(AUDIO_AS_OPEN)==AUDIO_OK && owner.queued);
    audio_service_session_close();assert(owner.active && channel.bound);
    assert(audio_service_session_channel_poll()==AUDIO_E_BUSY && sends==1 && !opens);
    assert(audio_service_session_channel_event(1,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;assert(audio_service_session_channel_poll()==AUDIO_OK && audio_service_session_channel_ready());
    const uint8_t release[]={5,2,1,1,2,1},released[]={5,2,1,0,2,0};
    assert(!channel.media_enabled);
    server_request(release,sizeof(release));
    assert(deferred.active && response_reserved==1 && !response_sent);
    assert(audio_service_session_channel_poll()==AUDIO_E_BUSY && !response_sent && owner.associated==3);
    retired=1;assert(audio_service_session_channel_poll()==AUDIO_OK && audio_service_session_channel_released());
    assert(response_sent==1 && final_length==6 && !memcmp(final_response,released,6));server_flush();
    /* The configured-channel comparison has the same completion contract even
     * before any PCM callback was installed. Reopen normally for media tests. */
    unsigned premedia_closes=closes,media_response_base=response_sent,media_wire_base=wire_responses;
    observed=retired=0;
    assert(audio_service_session_configure(1,&requested)==AUDIO_OK);
    assert(audio_service_session_local(AUDIO_AS_OPEN)==AUDIO_OK);
    assert(audio_service_session_channel_poll()==AUDIO_E_BUSY);
    assert(audio_service_session_channel_event(1,WS63_LLCP_TX_ACK,AUDIO_IOB_ESTABLISH,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;assert(audio_service_session_channel_poll()==AUDIO_OK);
    audio_callbacks cb={.receive=pcm_received,.sent=sent_pcm};
    assert(audio_service_session_pcm_bind(101,&cb)==AUDIO_OK);
    const uint8_t start[]={3,1,2},started[]={3,1,2,0};
    server_request(start,sizeof(start));
    assert(response_reserved==media_response_base+1 && response_sent==media_response_base && !channel.receiving);
    assert(audio_service_session_channel_poll()==AUDIO_OK && channel.receiving && owner.streaming==2);
    assert(response_sent==media_response_base+1 && final_length==4 && !memcmp(final_response,started,4));
    assert(wire_responses==media_wire_base);server_flush();
    uint8_t pcm[320];memset(pcm,0x63,sizeof(pcm));
    assert(audio_service_session_pcm_submit(101,1,pcm,320,now+10000)==AUDIO_E_STATE);
    assert(audio_service_session_remote(AUDIO_AS_START)==AUDIO_OK && transport_length==3 && !memcmp(transport,start,3));
    const uint8_t not_ready[]={3,1,2,12};
    audio_service_session_complete(1,33,AUDIO_OK,0,not_ready,sizeof(not_ready));
    assert(audio_service_session_remote_result()==AUDIO_E_STATE && !peer.failed && !channel.transmitting);
    assert(audio_service_session_remote(AUDIO_AS_START)==AUDIO_OK);
    audio_service_session_complete(1,33,AUDIO_OK,0,started,sizeof(started));
    assert(!channel.transmitting);
    assert(audio_service_session_remote_result()==AUDIO_OK && channel.transmitting && owner.streaming==3);
    assert(audio_service_session_pcm_submit(100,1,pcm,320,now+10000)==AUDIO_E_STALE);
    assert(audio_service_session_pcm_submit_origin(101,1,pcm,320,now-37,now+10000)==AUDIO_OK);
    assert(tx_origin_stream==101 && tx_origin_parent==channel.generation && tx_origin_us==now-37);
    uint64_t origin=0,producer=0;
    assert(audio_service_session_pcm_source_origin(100,&origin,&producer)==AUDIO_E_STALE && !source_phase_calls);
    irq=1;assert(audio_service_session_pcm_source_origin(101,&origin,&producer)==AUDIO_E_CONTEXT);irq=0;
    tid=99;assert(audio_service_session_pcm_source_origin(101,&origin,&producer)==AUDIO_E_CONTEXT);tid=15;
    assert(audio_service_session_pcm_source_origin(101,&origin,&producer)==AUDIO_OK);
    assert(source_phase_calls==1 && origin==now+5000 && producer==now);

    ws63_native_rx frame={.generation=1,.handle=3,.length=320,.metadata_valid=1,.status=0x8000,.native_base=100};
    memcpy(frame.payload,pcm,320);native_rx(&frame,native_user);assert(!delivered && channel.stale_media_rx==1);
    frame.stream_epoch=rx_epoch;native_rx(&frame,native_user);assert(delivered==1);
    const uint8_t stop[]={4,2,1,2},stopped[]={4,2,1,0,2,0};server_request(stop,sizeof(stop));
    frame.native_base++;native_rx(&frame,native_user);assert(delivered==1); /* queued STOP gates RX */
    assert(audio_service_session_channel_poll()==AUDIO_E_BUSY && tx_paused && !channel.receiving && response_sent==media_response_base+1);
    assert(owner.associated==3 && owner.streaming==3 && tx_live);
    now+=1000000;assert(audio_service_session_channel_poll()==AUDIO_E_BUSY && response_sent==media_response_base+1);
    tx_done=1;assert(audio_service_session_channel_poll()==AUDIO_OK && response_sent==media_response_base+2 && tx_delivered==1);
    assert(final_length==6 && !memcmp(final_response,stopped,6));
    assert(wire_responses==media_wire_base+1);server_flush();
    assert(owner.associated==3 && !owner.streaming && tx_live && !channel.rx.initialized && closes==premedia_closes);
    assert(channel.rx_totals.epochs==1 && channel.rx_totals.accepted==1 && channel.rx_totals.delivered==1 && !channel.rx_epoch_active);
    server_request(stop,sizeof(stop));
    assert(audio_service_session_channel_poll()==AUDIO_OK && response_sent==media_response_base+3 && final_response[3]==12 && final_response[5]==12);
    server_flush();
    assert(channel.rx_totals.epochs==1 && channel.rx_totals.delivered==1);
    /* Peer may race ahead of this public engine after STOP. It must not arm
     * the sink under the old stream generation, even though owner.streaming=0. */
    assert(rx_epoch==1);
    assert(ws63_service_channel_source_start(&channel,101)==AUDIO_E_STATE && tx_paused && !owner.streaming);
    assert(channel.rx_started_generation==101 && channel.tx_started_generation==101);
    server_request(start,sizeof(start));
    assert(audio_service_session_channel_poll()==AUDIO_OK && final_response[3]==12);
    server_flush();assert(!owner.streaming && !channel.receiving && rx_epoch==1);
    assert(audio_service_session_pcm_bind(101,&cb)==AUDIO_E_STALE);
    /* A safely retired but not yet collected completion also blocks rebinding.
     * No callback table or generation is published on failure. */
    tx_done=1;assert(audio_service_session_pcm_bind(102,&cb)==AUDIO_E_BUSY);
    assert(channel.stream_generation==101 && channel.rx_started_generation==101);
    tx_done=0;channel.rx.busy=1;assert(audio_service_session_pcm_bind(102,&cb)==AUDIO_E_BUSY);
    channel.rx.busy=0;channel.rx.stats.used=1;assert(audio_service_session_pcm_bind(102,&cb)==AUDIO_E_BUSY);
    channel.rx.stats.used=0;
    assert(audio_service_session_pcm_bind(102,&cb)==AUDIO_OK);
    assert(audio_service_session_local(AUDIO_AS_START)==AUDIO_OK);
    assert(audio_service_session_channel_poll()==AUDIO_OK && rx_epoch==2 && channel.rx_started_generation==102);
    assert(channel.rx_totals.epochs==1 && channel.rx_totals.delivered==1 && channel.rx_epoch_active && !channel.rx.stats.delivered);
    native_rx(&frame,native_user);assert(delivered==1 && channel.stale_media_rx==2);
    frame.stream_epoch=rx_epoch;native_rx(&frame,native_user);assert(delivered==2);
    const uint8_t source_start[]={3,1,1};server_request(source_start,sizeof(source_start));
    assert(audio_service_session_channel_poll()==AUDIO_OK && final_length==4 && final_response[2]==1 && final_response[3]==12);
    server_flush();assert(owner.streaming==2); /* START addresses a sink only */
    assert(audio_service_session_remote(AUDIO_AS_RELEASE)==AUDIO_OK);
    assert(transport_length==sizeof(release) && !memcmp(transport,release,sizeof(release)));
    audio_service_session_complete(1,33,AUDIO_OK,0,released,sizeof(released));
    assert(audio_service_session_remote_result()==AUDIO_OK && !audio_service_session_channel_retired());
    retired=1;assert(audio_service_session_channel_poll()==AUDIO_OK && audio_service_session_channel_retired());
#ifndef WS63_AUDIO_PCM_SESSION
    assert(reported_radio && radio_reports==1 && radio_delivery_reports==1);
    assert(reported_ledger && ledger_reports==1 && error_reports==1);
#else
    assert(!reported_radio && !reported_ledger && !radio_reports && !ledger_reports);
    assert(audio_service_session_reports_flush(1)==AUDIO_E_BUSY); /* APs not yet released */
#endif
    assert(channel.rx_totals.epochs==2 && channel.rx_totals.accepted==2 && channel.rx_totals.delivered==2 && !channel.rx_epoch_active);
    assert(!audio_service_session_channel_released() && !owner.channel_fault);
    assert(audio_service_session_local(AUDIO_AS_RELEASE)==AUDIO_OK && audio_service_session_channel_released());
#ifdef WS63_AUDIO_PCM_SESSION
    unsigned before_reports=saved_map_reports;
    local_idle_result=AUDIO_E_BUSY;assert(audio_service_session_reports_flush(1)==AUDIO_E_BUSY && saved_map_reports==before_reports);
    local_idle_result=AUDIO_OK;assert(audio_service_session_reports_flush(1)==AUDIO_E_BUSY && saved_map_reports==before_reports);
    disconnected_report_gate();assert(saved_map_reports==before_reports+1);
    unsigned clock_once=clock_reports;clock_retry_report_once();assert(clock_reports==clock_once);
    assert(radio_reports==1 && ledger_reports==1 && error_reports==1);
#endif
    assert(audio_service_session_reuse(1)==AUDIO_OK);
    assert(audio_service_session_reuse(2)==AUDIO_E_STALE);
#define REUSE_BUSY(field,value) do { \
    __typeof__(field) old=field;field=value;assert(audio_service_session_reuse(1)==AUDIO_E_BUSY);field=old; \
    assert(channel.bound && owner.active && audio_service_session_reuse(1)==AUDIO_OK); \
} while(0)
    REUSE_BUSY(channel.rx.busy,1);REUSE_BUSY(channel.rx_epoch_active,1);
    REUSE_BUSY(channel.native.owned,1);REUSE_BUSY(channel.native.polling,1);
    REUSE_BUSY(channel.tx_open,1);REUSE_BUSY(channel.parent_update_pending,1);
    REUSE_BUSY(owner.queued,1);REUSE_BUSY(owner.inflight,1);REUSE_BUSY(owner.dispatching,1);
    REUSE_BUSY(owner.ap[0].present,7);REUSE_BUSY(peer.pending,1);REUSE_BUSY(deferred.active,1);
#undef REUSE_BUSY
    irq=1;assert(audio_service_session_reuse(1)==AUDIO_E_CONTEXT);irq=0;
    tid=16;assert(audio_service_session_reuse(1)==AUDIO_E_CONTEXT);tid=15;
    parent_alive=0;assert(audio_service_session_reuse(1)==AUDIO_E_STATE);parent_alive=1;
    assert(audio_service_session_reuse(1)==AUDIO_OK);
    /* Reconfigure and OPEN under the same parent binding. Old retirement must
     * not terminate the new public READY state or suppress its own reports. */
    uint32_t old_epoch=channel.native.epoch;uint64_t old_ready=channel.open_timing.ready;
    observed=retired=0;now+=1000;
    requested=audio_pcm_16k(10000);
    assert(audio_service_session_configure(1,&requested)==AUDIO_OK);
    assert(audio_service_session_local(AUDIO_AS_OPEN)==AUDIO_OK);
    assert(!audio_service_session_channel_retired()); /* queued is not old CLOSED */
    assert(audio_service_session_reuse(1)==AUDIO_E_BUSY);
    channel.radio_losses=channel.radio_recovered=1;
    assert(audio_service_session_channel_poll()==AUDIO_E_BUSY);
    assert(!audio_service_session_channel_retired());
    assert(audio_service_session_channel_event(1,WS63_LLCP_TX_ACK,AUDIO_IOB_ESTABLISH,NULL,AUDIO_OK)==AUDIO_OK);
    assert(audio_service_session_channel_poll()==AUDIO_E_BUSY && channel.native.epoch>old_epoch);
    assert(!reported_retired && !reported_raw && !reported_radio && !reported_ledger);
    assert(!channel.tx_final_valid && !channel.radio_losses && !channel.radio_recovered && !channel.radio_lost);
    observed=1;assert(audio_service_session_channel_poll()==AUDIO_OK);
    assert(was_ready && !audio_service_session_channel_retired());
    assert(channel.open_timing.epoch==channel.native.epoch && channel.open_timing.seen==31 &&
        channel.open_timing.ready>old_ready);
    /* A real SSAP RELEASE must reserve its eventual response before changing
     * ownership, then wait for native retirement. Admission is not completion. */
    unsigned replies_before=response_sent,reservations_before=response_reserved;
    uint32_t operation_before=owner.operation_epoch;
    uint8_t busy_reply[6];uint16_t busy_length=sizeof(busy_reply);
    reserve_result=AUDIO_E_QUEUE_FULL;
    assert(audio_service_session_method(17,0,release,sizeof(release),busy_reply,&busy_length)==12);
    assert(owner.associated==3 && !owner.queued && owner.operation_epoch==operation_before);
    assert(response_reserved==reservations_before);reserve_result=AUDIO_OK;
    irq=1;assert(audio_service_session_follow(1,1)==AUDIO_E_CONTEXT);irq=0;
    assert(audio_service_session_follow(2,1)==AUDIO_E_STALE);
    assert(audio_service_session_follow(1,1)==AUDIO_OK);
    peer.local_reads=3;server_request(release,sizeof(release));
    assert(deferred.active && deferred.epoch==owner.operation_epoch && owner.queued && !peer.local_reads);
    assert(response_sent==replies_before && response_reserved==reservations_before+1);
    busy_length=sizeof(busy_reply);
    assert(audio_service_session_method(17,0,release,sizeof(release),busy_reply,&busy_length)==12);
    assert(response_reserved==reservations_before+1 && owner.operation_epoch==operation_before+1);
    assert(audio_service_session_channel_poll()==AUDIO_E_BUSY && response_sent==replies_before);
    now+=1000;assert(audio_service_session_channel_poll()==AUDIO_E_BUSY && response_sent==replies_before);
    assert(owner.associated==3 && owner.inflight && owner.ap[0].present && channel.native.owned);
    retired=1;assert(audio_service_session_channel_poll()==AUDIO_OK && audio_service_session_channel_retired());
    assert(response_sent==replies_before && deferred.active && follow.waiting);
    uint64_t original_deadline=follow.deadline;uint32_t held_epoch=follow.epoch;
    assert(audio_service_session_follow(1,1)==AUDIO_OK && follow.deadline==original_deadline);
    audio_session_observation follow_observed;
    assert(audio_service_session_observe(&follow_observed)==AUDIO_OK && follow_observed.follow_epoch==held_epoch);
    assert(audio_service_session_reuse(1)==AUDIO_OK);
    channel.rx.busy=1;assert(audio_service_session_follow_ready(1,held_epoch)==AUDIO_E_BUSY);channel.rx.busy=0;
    assert(audio_service_session_follow_ready(1,held_epoch+1)==AUDIO_E_STALE);
    /* Parallel methods cannot republish APs while public cleanup is pending. */
    uint8_t parallel[]={1,0};busy_length=sizeof(busy_reply);
    assert(audio_service_session_method(17,0,parallel,sizeof(parallel),busy_reply,&busy_length)==12);
    assert(!owner.ap[0].present && !owner.ap[1].present && follow.waiting);
    assert(audio_service_session_configure(1,&requested)==AUDIO_E_BUSY);
    assert(audio_service_session_configure(0,&requested)==AUDIO_E_BUSY);
    assert(audio_service_session_follow_ready(1,held_epoch)==AUDIO_OK);
    assert(response_sent==replies_before && deferred.active);
    assert(audio_service_session_channel_poll()==AUDIO_E_BUSY); /* idle native owner; reply still progresses */
    assert(response_sent==replies_before+1 && !deferred.active && final_length==sizeof(released));
    assert(!memcmp(final_response,released,sizeof(released)));server_flush();
#ifdef WS63_AUDIO_PCM_SESSION
    assert(audio_service_session_reports_flush(1)==AUDIO_E_BUSY);
    disconnected_report_gate();
#endif
    assert(audio_service_session_channel_released() && radio_reports==2 && radio_delivery_reports==2 &&
        ledger_reports==2 && error_reports==2);
    assert(audio_service_session_follow(1,0)==AUDIO_OK); /* retain the original non-follow fault regression */
    /* A failed native release may return a negative method result before
     * cleanup, but cannot turn late retirement into a successful response. */
    observed=retired=0;now+=1000;
    assert(audio_service_session_configure(1,&requested)==AUDIO_OK);
    assert(audio_service_session_local(AUDIO_AS_OPEN)==AUDIO_OK);
    assert(audio_service_session_channel_poll()==AUDIO_E_BUSY);
    assert(audio_service_session_channel_event(1,WS63_LLCP_TX_ACK,AUDIO_IOB_ESTABLISH,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;assert(audio_service_session_channel_poll()==AUDIO_OK);
    replies_before=response_sent;server_request(release,sizeof(release));
    assert(audio_service_session_channel_poll()==AUDIO_E_BUSY && response_sent==replies_before);
    now+=2000000;assert(audio_service_session_channel_poll()==AUDIO_E_BUSY);
    assert(channel.fault==AUDIO_E_TIMEOUT && audio_service_session_needs_parent_close());
    assert(response_sent==replies_before+1 && final_length==6 && final_response[3]==12 && final_response[5]==12);
    assert(owner.associated==3 && owner.inflight && channel.native.owned && channel.tx_open);
    server_flush();audio_service_session_close();assert(owner.active && channel.bound);
    parent_alive=0;retired=1;
    assert(audio_service_session_channel_poll()==AUDIO_E_TIMEOUT && response_sent==replies_before+1);
    assert(!owner.associated && !owner.inflight && !channel.native.owned && !channel.tx_open);
    assert(owner.ap[0].present && !audio_service_session_channel_released());
    audio_service_session_close();assert(!owner.active && !channel.bound && delivered==2);
    /* Channel flags alone cannot authorize rearm if native resources remain.
     * A real fault keeps its state/error after resources finally retire. */
    channel.native.state=WS63_CHANNEL_FAULTED;
    channel.native.native_retired=1;channel.native.build.map_installation=99;
    unsigned fault_before=fault_retirement_reports;
    unsigned fault_maps_before=fault_map_reports;
#define RETAINED(field) do { field=1;assert(audio_service_session_media_quiescent(1)==AUDIO_E_BUSY); \
    assert(fault_retirement_reports==fault_before);field=0; } while(0)
    RETAINED(native_rx_used);RETAINED(retained_tx_stats.reserved_txpd);
    RETAINED(retained_tx_stats.reserved_buffers);RETAINED(retained_tx_stats.queued);
    RETAINED(retained_tx_stats.inflight);RETAINED(retained_tx_stats.completed);
#undef RETAINED
    irq=1;assert(audio_service_session_media_quiescent(1)==AUDIO_E_CONTEXT);irq=0;
    assert(fault_retirement_reports==fault_before);
    assert(audio_service_session_media_quiescent(1)==AUDIO_OK);
    assert(fault_retirement_reports==fault_before+1 && channel.native.state==WS63_CHANNEL_FAULTED);
    assert(fault_map_reports==fault_maps_before+1);
    assert(channel.fault==AUDIO_E_TIMEOUT && !audio_service_session_channel_retired());
    assert(audio_service_session_media_quiescent(1)==AUDIO_OK && fault_retirement_reports==fault_before+1);
    assert(fault_map_reports==fault_maps_before+1);
#if defined(WS63_AUDIO_PCM_SESSION) && !defined(WS63_AUDIO_PCM_COLD_CONTROL)
    /* Hardware counterexample: fault close removed the LLCP binding. Normal
     * output must still reject it; only this exact closed/fault outlet applies. */
    parent_session.generation=1;parent_session.retired=1;
    channel.native.generation=1;
    llcp_quiet=ssap_quiet=AUDIO_OK;parent_report_quiet=AUDIO_E_STATE;
    assert(audio_service_session_reports_ready(1)==AUDIO_E_STATE);
    assert(audio_service_session_fault_reports_ready(1)==AUDIO_OK);
    assert(audio_service_session_fault_reports_ready(2)==AUDIO_E_STALE);
    parent_session.retired=0;assert(audio_service_session_fault_reports_ready(1)==AUDIO_E_BUSY);parent_session.retired=1;
    channel.native.native_retired=0;assert(audio_service_session_fault_reports_ready(1)==AUDIO_E_STATE);channel.native.native_retired=1;
    channel.native.state=WS63_CHANNEL_CLOSED;assert(audio_service_session_fault_reports_ready(1)==AUDIO_E_STATE);channel.native.state=WS63_CHANNEL_FAULTED;
    retained_tx_stats.reserved_buffers=1;assert(audio_service_session_fault_reports_ready(1)==AUDIO_E_BUSY);retained_tx_stats.reserved_buffers=0;
    llcp_quiet=AUDIO_E_BUSY;assert(audio_service_session_fault_reports_ready(1)==AUDIO_E_BUSY);llcp_quiet=AUDIO_OK;
    ssap_quiet=AUDIO_E_BUSY;assert(audio_service_session_fault_reports_ready(1)==AUDIO_E_BUSY);ssap_quiet=AUDIO_OK;
    peer_report_quiet=AUDIO_E_BUSY;assert(audio_service_session_fault_reports_ready(1)==AUDIO_E_BUSY);peer_report_quiet=AUDIO_OK;
    irq=1;assert(audio_service_session_fault_reports_ready(1)==AUDIO_E_CONTEXT);irq=0;
    tid=16;assert(audio_service_session_fault_reports_ready(1)==AUDIO_E_CONTEXT);tid=15;
    assert(audio_service_session_fault_reports_ready(1)==AUDIO_OK && channel.fault==AUDIO_E_TIMEOUT);
    llcp_quiet=ssap_quiet=parent_report_quiet=AUDIO_E_BUSY;
#endif
    parent_alive=1;
    assert(audio_service_session_quiescent(2)==AUDIO_E_STALE);
    assert(audio_service_session_security_quiescent(1)==AUDIO_OK);
    assert(audio_service_session_security_quiescent(2)==AUDIO_E_STALE);
    assert(audio_service_session_media_quiescent(1)==AUDIO_OK); /* safe to start control detach, not rearm */
    assert(audio_service_session_quiescent(1)==AUDIO_E_BUSY); /* LLCP not closed */
    llcp_quiet=AUDIO_OK;assert(audio_service_session_quiescent(1)==AUDIO_E_BUSY);
    ssap_quiet=AUDIO_OK;assert(audio_service_session_quiescent(1)==AUDIO_OK);
    channel.rx.busy=1;assert(audio_service_session_quiescent(1)==AUDIO_E_CONTEXT);channel.rx.busy=0;
    channel.rx.stats.used=1;assert(audio_service_session_quiescent(1)==AUDIO_E_BUSY);channel.rx.stats.used=0;
    channel.native.owned=1;assert(audio_service_session_quiescent(1)==AUDIO_E_BUSY);channel.native.owned=0;
    irq=1;assert(audio_service_session_quiescent(1)==AUDIO_E_CONTEXT);irq=0;
    tid=16;assert(audio_service_session_quiescent(1)==AUDIO_E_CONTEXT);tid=15;
    /* Rebind another generation: parent fault before work must still retire
     * accepted work; close cannot erase it while the parent remains alive. */
    parent.reference.generation=2;observed=retired=0;
    assert(audio_service_session_bind(4,2,9)==AUDIO_OK);
    assert(audio_service_session_channel_bind(0,0)==AUDIO_OK);
    assert(!reported_radio);
    assert(!channel.rx_totals.epochs && !channel.rx_totals.accepted);
    assert(audio_service_session_quiescent(1)==AUDIO_E_STALE);
    assert(audio_service_session_quiescent(2)==AUDIO_E_BUSY);
    assert(audio_service_session_local(AUDIO_AS_CONFIGURE)==AUDIO_OK);
    assert(audio_service_session_local(AUDIO_AS_OPEN)==AUDIO_OK);
    now+=2000000;assert(audio_service_session_channel_poll()==AUDIO_E_BUSY && audio_service_session_needs_parent_close());
    audio_service_session_close();assert(owner.active);
    parent_alive=0;assert(audio_service_session_channel_poll()==AUDIO_E_TIMEOUT);
    audio_service_session_close();assert(!owner.active && !channel.bound);
    assert(audio_service_session_quiescent(2)==AUDIO_OK);
    /* Service owner acquired but channel bind never completed. */
    assert(audio_service_session_bind(4,3,9)==AUDIO_OK);
    ssap_quiet=AUDIO_E_BUSY;deferred.active=1;
    assert(audio_service_session_retire_prehost(4,3)==AUDIO_E_BUSY && owner.active && deferred.active);
    ssap_quiet=AUDIO_OK;
    assert(audio_service_session_retire_prehost(4,2)==AUDIO_E_STALE);
    assert(audio_service_session_retire_prehost(5,3)==AUDIO_E_STALE);
    irq=1;assert(audio_service_session_retire_prehost(4,3)==AUDIO_E_CONTEXT);irq=0;
    tid=16;assert(audio_service_session_retire_prehost(4,3)==AUDIO_E_CONTEXT);tid=15;
    owner.dispatching=1;assert(audio_service_session_retire_prehost(4,3)!=AUDIO_OK && owner.active);owner.dispatching=0;
    assert(audio_service_session_retire_prehost(4,3)==AUDIO_OK && !owner.active && !deferred.active);
    assert(audio_service_session_retire_prehost(4,3)==AUDIO_OK);
    configuration_pair_test();
    follow_failure_test();
    failed_radio_report();
#ifdef WS63_AUDIO_PCM_SESSION
    parent_session_test();
#endif
    puts("Configured session + consumer integration: mocked native boundary, not RF acceptance");return 0;
}
