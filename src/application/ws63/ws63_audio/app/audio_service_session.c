#ifdef WS63_AUDIO_PCM_LAYOUT_CAPTURE
#include "ws63_pcm_layout.h"
#endif
#include "audio_ws63_profile.h"
#include "ws63_vendor_turn.h"
#if defined(WS63_AUDIO_PCM_COLD_CONTROL) || defined(WS63_AUDIO_PCM_BASELINE_JOURNAL) || defined(WS63_AUDIO_PCM_BODY_PERIODIC) || \
    defined(WS63_AUDIO_PCM_GFSK2M_STOP_JOURNAL)
#include "ws63_control_journal.h"
#endif
#ifdef WS63_AUDIO_PCM_SECURE
#include "ws63_parent_crypto.h"
#endif
#include "audio_service_session.h"
#ifdef WS63_AUDIO_QUERY_RESTART
#if !defined(WS63_AUDIO_QUERY_MEDIA) || !defined(WS63_AUDIO_PCM_SECURE) || !defined(WS63_AUDIO_PCM_SESSION) || !defined(WS63_AUDIO_SERVICE_CHANNEL)
#error Query restart requires the secure query media follower
#endif
#include "ws63_audio_backend.h"
#endif
#include "audio_distribution_report.h"
#include "audio_service_catalog.h"
#include "audio_service_properties.h"
#include "ws63_native_ssap.h"
#include "soc_osal.h"
#include "ws63_retired_output.h"
#include <string.h>
/* Single Host task / actual SSAP connection. The configured-channel build
 * installs one native consumer; the retained pre-channel comparison does not.
 * Media requires explicit backend callback registration; the public engine
 * adapter and full MCP/security integration remain incomplete. */
static audio_as_owner owner;
#ifdef WS63_AUDIO_SERVICE_CHANNEL
#include "ws63_service_channel.h"
#include "audio_channel_map_report.h"
#include "ws63_native_tx.h"
#include "ws63_native_work.h"
#ifdef WS63_AUDIO_PCM_FAULT_LIVE
#include "ws63_fault_live.h"
#endif
#ifdef WS63_AUDIO_PCM_SCHEDULE_TRACE
#include "ws63_schedule_trace.h"
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_BUDGET
#include "ws63_pcm_source.h"
#endif
#include "tcxo.h"
static ws63_service_channel channel;
#ifdef WS63_AUDIO_IOB_RUNTIME_EXERCISE
#if !defined(WS63_AUDIO_IOB_PARAMETERS) || !defined(WS63_AUDIO_PCM_SESSION)
#error Runtime parameter exercise requires the actual label owner and PCM session
#endif
#include "audio_parameter_exercise.h"
static audio_parameter_exercise parameter_exercise;
#endif
static long session_task;
#ifdef WS63_AUDIO_PCM_SESSION
#include "ws63_parent_update.h"
#include "ws63_native_hci_owner.h"
#include "ws63_native_hci_rx.h"
#include "ws63_native_connection.h"
#include "tcxo.h"
/* Single Host session owner; callback only touches the manager's locked copy.
 * Never reset it on bind: old native requests must actually retire first. */
static ws63_parent_update parent_update;
static struct {
    uint32_t generation,request_epoch;
    uint16_t connection,interval;
    uint64_t deadline_us,last_us;
    audio_result fault;
    uint8_t ready,retired;
} parent_session;
void audio_service_session_parent_cancel(void)
{
    if(osal_in_interrupt() || session_task!=osal_get_current_tid())return;
    if(parent_update.state==WS63_PARENT_WAITING) {
        audio_result r=ws63_parent_update_cancel(&parent_update);
        if(!parent_session.fault)parent_session.fault=r;
    }
    /* T may be waiting for a peer-owned native update without a local SDK
     * request. Cancellation must fence that wait as well. */
    if(parent_session.generation==owner.generation && !parent_session.retired &&
       !parent_session.ready && !parent_session.fault)parent_session.fault=AUDIO_E_CANCELLED;
}
static audio_result parent_queues(void)
{
    audio_result r=ws63_native_hci_rx_quiescent(channel.acb);
    if(r==AUDIO_OK)r=ws63_native_hci_owner_quiescent();
    if(r==AUDIO_OK)r=ws63_native_connection_quiescent();
    return r;
}
static audio_result parent_fail(audio_result r)
{ if(!parent_session.fault)parent_session.fault=r;return parent_session.fault; }
void audio_service_session_parent_notify(uint16_t connection,errcode_t status,
    const sle_connection_param_update_evt_t *value)
{ ws63_parent_update_notify(&parent_update,connection,status,value); }
static audio_result parent_idle(void)
{
    if(osal_in_interrupt() || channel.task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(!channel.bound || !owner.active || channel.generation!=owner.generation)return AUDIO_E_STATE;
    if(channel.busy || channel.working || channel.closing || channel.fault || channel.ready ||
       channel.needs_parent_close || channel.native.owned || channel.native.polling || channel.native.fault ||
       (channel.native.state!=WS63_CHANNEL_EMPTY && channel.native.state!=WS63_CHANNEL_CLOSED) ||
       (channel.native.build.retained && !channel.native.native_retired) ||
       channel.tx_open || channel.rx.initialized || channel.rx.busy || channel.rx.stats.used ||
       channel.rx_epoch_active || channel.receiving || channel.transmitting ||
       owner.dispatching || owner.queued || owner.inflight || owner.associated || owner.streaming)
        return AUDIO_E_BUSY;
    return AUDIO_OK;
}
static void parent_request_report(uint16_t connection,uint16_t interval)
{
    osal_printk("[AUDIOCTRL] PARENT_UPDATE_REQUEST generation=%u conn=%u acb=%u from_interval=%u interval=%u timeout=%u irq=0\r\n",
        owner.generation,connection,channel.acb,parent_update.observed.reference.interval_ticks,interval,parent_update.timeout_native);
}
audio_result audio_service_session_parent_prepare(uint16_t connection,uint32_t period_us)
{
    audio_result r=parent_idle();if(r!=AUDIO_OK)return r;
    if(period_us!=10000 && period_us!=20000)return AUDIO_E_UNSUPPORTED;
    uint64_t now=uapi_tcxo_get_us();uint16_t interval=(uint16_t)(period_us/125u);
    if(parent_session.generation!=owner.generation) {
        if(parent_session.generation && (!parent_session.retired || owner.generation<=parent_session.generation))
            return AUDIO_E_STALE;
        if(now>UINT64_MAX-2000000u)return AUDIO_E_ARGUMENT;
        parent_session.generation=owner.generation;parent_session.connection=connection;
        parent_session.request_epoch=0;
        parent_session.interval=interval;parent_session.deadline_us=now+2000000u;
        parent_session.last_us=now;parent_session.ready=parent_session.retired=0;
        parent_session.fault=AUDIO_OK;channel.parent_update_pending=1;
    }
    if(parent_session.retired || parent_session.connection!=connection || parent_session.interval!=interval)
        return AUDIO_E_STALE;
    if(parent_session.fault)return parent_session.fault;
    if(parent_session.ready)return AUDIO_OK;
    if(now<parent_session.last_us)return parent_fail(AUDIO_E_STALE);
    parent_session.last_us=now;
    if(now>=parent_session.deadline_us)return parent_fail(AUDIO_E_TIMEOUT);
    if(parent_update.generation==owner.generation && parent_update.state!=WS63_PARENT_IDLE) {
        if(parent_update.state==WS63_PARENT_APPLIED && parent_update.target_interval!=interval) {
            if(channel.role || !parent_session.request_epoch)return parent_fail(AUDIO_E_STATE);
            r=ws63_parent_update_next(&parent_update,parent_update.revision,interval,now);
            if(r==AUDIO_OK) { parent_request_report(connection,interval);return AUDIO_E_BUSY; }
        } else
        r=ws63_parent_update_poll(&parent_update,now);
        if(parent_update.state==WS63_PARENT_FAILED)return parent_fail(r);
    } else {
        r=parent_queues();
        if(r==AUDIO_OK)r=ws63_native_llcp_parent(channel.acb,owner.generation,&parent_update.observed);
#ifdef WS63_AUDIO_PCM_SECURE
        if(r==AUDIO_OK && parent_update.observed.protection!=0xf00u)r=AUDIO_E_SECURITY;
        if(r==AUDIO_OK)r=ws63_parent_crypto_ready(channel.acb,owner.generation);
        if(r==AUDIO_OK && parent_update.observed.reference.interval_ticks!=interval)r=AUDIO_E_UNSUPPORTED;
#else
        if(r==AUDIO_OK && parent_update.observed.protection)r=AUDIO_E_SECURITY;
#endif
        if(r==AUDIO_OK && parent_update.observed.map_pending)r=AUDIO_E_BUSY;
        if(r==AUDIO_OK && parent_update.observed.reference.interval_ticks!=interval) {
            /* G initiates the normal ACB procedure; T waits for actual native
             * activation. The peer need not receive a local-request callback. */
            if(channel.role)return AUDIO_E_BUSY;
            r=ws63_parent_update_begin(&parent_update,&channel,connection,interval,now);
            if(r==AUDIO_OK) {
                parent_request_report(connection,interval);
                return AUDIO_E_BUSY;
            }
        }
    }
    if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE)return AUDIO_E_BUSY;
    if(r!=AUDIO_OK)return parent_fail(r);
    if(parent_update.generation==owner.generation && parent_update.state==WS63_PARENT_APPLIED)
        osal_printk("[AUDIOCTRL] PARENT_UPDATE_APPLIED generation=%u conn=%u notified=%u api=%u status=%u interval=%u latency=%u timeout=%u before_seq=%u after_seq=%u requested_us=%llu poll_us=%llu observed_us=%llu confirmed_us=%llu irq=0\r\n",
            owner.generation,connection,parent_update.notified,parent_update.api_status,parent_update.callback_status,
            parent_update.completion.interval,parent_update.completion.latency,parent_update.completion.supervision,
            parent_update.reference_sequence,parent_update.observed.reference.sequence,
            (unsigned long long)parent_update.requested_us,(unsigned long long)parent_update.completed_us,
            (unsigned long long)parent_update.observed.reference.observed_us,(unsigned long long)uapi_tcxo_get_us());
    parent_session.ready=1;channel.parent_update_pending=0;
    if(parent_session.request_epoch)
        osal_printk("[AUDIOCTRL] PARENT_RECONFIGURED generation=%u epoch=%u conn=%u interval=%u revision=%u poll_us=%llu observed_us=%llu irq=0\r\n",
            owner.generation,parent_session.request_epoch,connection,interval,
            parent_update.generation==owner.generation?parent_update.revision:0,
            (unsigned long long)now,(unsigned long long)parent_update.observed.reference.observed_us);
    osal_printk("[AUDIOCTRL] PARENT_PREPARED generation=%u conn=%u acb=%u role=%u interval=%u sequence=%u requested=%u irq=0\r\n",
        owner.generation,connection,channel.acb,channel.role,interval,
        parent_update.observed.reference.sequence,parent_update.generation==owner.generation);
    return AUDIO_OK;
}
audio_result audio_service_session_parent_reconfigure(uint32_t generation,uint32_t epoch,
    uint16_t connection,uint32_t period_us)
{
    audio_result r=parent_idle();if(r!=AUDIO_OK)return r;
    if(!generation || !epoch)return AUDIO_E_ARGUMENT;
    if(period_us!=10000 && period_us!=20000)return AUDIO_E_UNSUPPORTED;
    if(generation!=owner.generation || generation!=parent_session.generation ||
       parent_session.retired || parent_session.connection!=connection || epoch<parent_session.request_epoch)
        return AUDIO_E_STALE;
    if(parent_session.fault)return parent_session.fault;
    uint16_t interval=(uint16_t)(period_us/125u);
    if(epoch==parent_session.request_epoch) {
        if(parent_session.interval!=interval)return AUDIO_E_STALE;
        return audio_service_session_parent_prepare(connection,period_us);
    }
    if(!parent_session.ready)return AUDIO_E_BUSY;
    if(parent_session.interval==interval)return AUDIO_E_UNSUPPORTED;
    uint64_t now=uapi_tcxo_get_us();
    if(now<parent_session.last_us)return AUDIO_E_STALE;
    if(now>UINT64_MAX-2000000u)return AUDIO_E_ARGUMENT;
    /* Claim exactly once; retries poll the same target/deadline. OPEN is
     * excluded even while the underlying queue is temporarily busy. */
    uint16_t previous=parent_session.interval;
    parent_session.request_epoch=epoch;parent_session.interval=interval;
    parent_session.ready=0;parent_session.last_us=now;parent_session.deadline_us=now+2000000u;
    channel.parent_update_pending=1;
    osal_printk("[AUDIOCTRL] PARENT_RECONFIGURE generation=%u epoch=%u conn=%u from_interval=%u interval=%u requested_us=%llu deadline_us=%llu irq=0\r\n",
        generation,epoch,connection,previous,interval,(unsigned long long)now,
        (unsigned long long)parent_session.deadline_us);
    return audio_service_session_parent_prepare(connection,period_us);
}
audio_result audio_service_session_parent_retire(uint32_t generation)
{
    if(osal_in_interrupt() || session_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    if(!parent_session.generation || (parent_session.retired && generation>parent_session.generation))return AUDIO_OK;
    if(generation!=parent_session.generation)return AUDIO_E_STALE;
    if(parent_session.retired)return AUDIO_OK;
    audio_result r=audio_service_session_media_quiescent(generation);
    if(r==AUDIO_OK)r=ws63_native_llcp_quiescent(channel.acb,generation);
    if(r==AUDIO_OK)r=parent_queues();
    if(r!=AUDIO_OK)return r;
    if(parent_update.generation==generation && parent_update.state!=WS63_PARENT_IDLE) {
        audio_service_session_parent_cancel();r=ws63_parent_update_retire(&parent_update);if(r!=AUDIO_OK)return r;
    }
    channel.parent_update_pending=0;parent_session.retired=1;
    osal_printk("[AUDIOCTRL] PARENT_UPDATE_RETIRED generation=%u requested=%u ready=%u fault=%d irq=0\r\n",
        generation,parent_update.generation==generation,parent_session.ready,parent_session.fault);
    return AUDIO_OK;
}
#endif
audio_result audio_service_session_parent_align(uint32_t generation,uint32_t epoch,
    const audio_pcm_format *format)
{
#ifdef WS63_AUDIO_PCM_SESSION
    audio_result r=parent_idle();if(r!=AUDIO_OK)return r;
    if(!format || !generation || !epoch)return AUDIO_E_ARGUMENT;
    if(audio_ws63_pcm_format_supported(format)!=AUDIO_OK)return AUDIO_E_UNSUPPORTED;
    if(generation!=owner.generation || generation!=parent_session.generation ||
       parent_session.retired || epoch<parent_session.request_epoch)return AUDIO_E_STALE;
    if(audio_ws63_pcm_pair(owner.ap)!=AUDIO_OK)return AUDIO_E_STATE;
    for(unsigned i=0;i<2;i++)if(owner.ap[i].format.interval_us!=format->interval_us ||
        owner.ap[i].format.sdu_bytes!=format->sdu_bytes)return AUDIO_E_STATE;
    if(parent_session.fault)return parent_session.fault;
    /* An already prepared same-period parent is a checked no-op, not a
     * fabricated update event. Changed targets retain the original2s deadline. */
    if(parent_session.ready && parent_session.interval==format->interval_us/125u)
        return audio_service_session_parent_prepare(parent_session.connection,format->interval_us);
    return audio_service_session_parent_reconfigure(generation,epoch,
        parent_session.connection,format->interval_us);
#else
    (void)generation;(void)epoch;(void)format;return AUDIO_E_UNSUPPORTED;
#endif
}
static uint8_t remote_opcode,was_ready,reported_retired,reported_raw,reported_radio,reported_ledger,reported_fault_retired;
static uint8_t reported_clock_retry,reported_details;
static uint8_t reported_initial_map;
static void initial_map_report_once(void)
{
    if(reported_initial_map)return;
    static ws63_initial_map_status s;
    audio_result r=ws63_native_llcp_initial_map_read(channel.acb,channel.generation,&s);
    if(r!=AUDIO_OK)return; /* never substitute another/current generation */
    reported_initial_map=1;
    osal_printk("[AUDIOCTRL] INITIAL_MAP_PREPARE version=1 parent=%u role=%u requests=%u actions=%u comparisons=%u forced=%u forwarded=%u forced_forwarded=%u requested_us=%llu handled_us=%llu send_result=%d native_result=%d enabled=%u requested=%u saturated=%u irq=0\r\n",
        s.generation,s.role,s.requests,s.actions,s.comparisons,s.forced,s.forwarded,s.forced_forwarded,
        (unsigned long long)s.requested_us,(unsigned long long)s.handled_us,s.send_result,s.native_result,
        s.enabled,s.requested,s.saturated);
}
#if defined(WS63_AUDIO_PCM_SESSION) && !defined(WS63_AUDIO_PCM_COLD_CONTROL)
static audio_channel_parent_snapshot retired_parent_maps;
static uint8_t normal_reports_released;
#ifdef WS63_AUDIO_QUERY_MEDIA
static uint8_t query_fault_output_released;
#endif
static uint32_t report_dropped;
static audio_result report_map_result;
#endif
static void clock_retry_report_once(void)
{
    if(!reported_clock_retry && audio_channel_clock_retry_report(&channel.native)==AUDIO_OK)reported_clock_retry=1;
}
static int normal_output_held(void)
{
#if defined(WS63_AUDIO_QUERY_MEDIA) && defined(WS63_AUDIO_PCM_SESSION) && !defined(WS63_AUDIO_PCM_COLD_CONTROL)
    /* A fault alone cannot authorize the blocking TX/RX dump. The native
     * slot and final ledger are retained for the current generation. */
    return channel.media_enabled && !normal_reports_released && !query_fault_output_released;
#elif defined(WS63_AUDIO_PCM_SESSION) && !defined(WS63_AUDIO_PCM_COLD_CONTROL)
    return channel.media_enabled && !normal_reports_released && !channel.fault &&
        !channel.native.fault && !owner.channel_fault;
#else
    return 0;
#endif
}
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
/* Single-session diagnostic fixture. Do not block the Host/control response
 * with payload/window dumps between native retirement and public RELEASE. */
static uint8_t timing_reports_released;
#endif
static uint32_t report_channel_epoch;
static uint16_t recovery_lcid;
static struct {
    audio_ssap_response_token token;
    uint32_t epoch;
    uint8_t active,error,opcode,value[6];
    uint16_t length;
} deferred;
#ifdef WS63_AUDIO_QUERY_MEDIA
/* The first START may be rejected before association. Only that first
 * window permits a fresh request. Keep space for the later START too. */
typedef struct {
    uint64_t at;
    uint32_t operation;
    uint8_t associated,ready,queued,result;
} query_start_decision;
static struct {
    uint64_t associated_at;
    uint32_t stream;
#ifdef WS63_AUDIO_QUERY_RESTART
    uint32_t install;
    uint16_t member;
#endif
    unsigned count,overflow;
#ifdef WS63_AUDIO_QUERY_RESTART
    query_start_decision row[3];
#else
    query_start_decision row[2];
#endif
} query_start;

static void query_start_record(const uint8_t *reply,uint16_t length,int queued)
{
    if(length!=4 || !reply || reply[0]!=AUDIO_AS_START || reply[1]!=1 || reply[2]!=2)return;
    if(query_start.count>=sizeof(query_start.row)/sizeof(query_start.row[0])) {
        if(query_start.overflow!=UINT32_MAX)++query_start.overflow;
        return;
    }
    query_start.row[query_start.count++]=(query_start_decision){
        .at=uapi_tcxo_get_us(),.operation=owner.operation_epoch,.associated=owner.associated,
        .ready=channel.ready,.queued=(uint8_t)queued,.result=reply[3]};
}

static __attribute__((noinline)) void query_start_report(void)
{
    osal_printk("[AUDIOPCM] QUERY_START_SCOPE version=1 parent=%u stream=%u open=%u instant=%u associated_us=%llu count=%u overflow=%u irq=0\r\n",
        channel.generation,query_start.stream,channel.open_timing.epoch,channel.open_timing.instant,
        (unsigned long long)query_start.associated_at,query_start.count,query_start.overflow);
    for(unsigned i=0;i<query_start.count;i++) {
        const query_start_decision *r=&query_start.row[i];
        osal_printk("[AUDIOPCM] QUERY_START_DECISION parent=%u index=%u operation=%u prepared_us=%llu associated=%u ready=%u queued=%u result=%u irq=0\r\n",
            channel.generation,i,r->operation,(unsigned long long)r->at,r->associated,r->ready,r->queued,r->result);
    }
}
#endif
/* Explicit passive application policy, scoped to this parent binding. A held
 * RELEASE response is the only pending control object allowed across reuse. */
static struct { uint32_t epoch;uint64_t deadline;audio_result fault;uint8_t enabled,waiting; } follow;
#endif
static struct {
    uint16_t lcid,peer_method,local_event,peer_event;
    uint8_t pending,done,failed,step,read_ap,finished,issuing;
    uint8_t local_reads,remote_configured,event_received,event_sent;
    uint16_t length;
    uint8_t response[84];
    uint32_t selection_revision;
    audio_as_peer_selection selection;
    audio_pcm_format selected_format;
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
    audio_service_sink_identity sink;
#endif
} peer;
#ifdef WS63_AUDIO_QUERY_RESTART
/* One retained OPEN. Operation epochs and stream generations advance;
 * the parent, installed member and native epoch must not change. */
static int query_same_install(void)
{
    return owner.active && channel.bound && channel.role==1 && channel.ready && !channel.closing &&
        !channel.fault && !peer.failed && !owner.channel_fault && channel.generation==owner.generation &&
        owner.associated==3 && channel.media_enabled && channel.tx_open &&
        query_start.stream && query_start.install && channel.native.owned && !channel.native.native_retired &&
        channel.native.generation==owner.generation && channel.native.epoch==query_start.install &&
        channel.native.handle==query_start.member && channel.native.state==WS63_CHANNEL_LINK_READY &&
        !channel.native.stop_requested;
}
#endif

/* Logical index0 is the remote source (our RX), index1 the remote sink (TX).
 * Local registered AP1/AP2 remain independent of these discovered identifiers.
 * A table26 attribute-group ID is NOT an ISO QoS set/group identifier. */
static uint8_t peer_ap(unsigned index)
{
#if defined(WS63_AUDIO_QUERY_MEDIA) && !defined(WS63_AUDIO_QUERY_PEER_CONTROL)
#error Query media requires discovered peer method, event and sink handles
#endif
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
    if(index==1 && !peer.selection_revision)return peer.sink.ap;
#endif
    if(!peer.selection_revision)return (uint8_t)(index+1u);
    return index?peer.selection.transmit.ap:peer.selection.receive.ap;
}
static int same_format(const audio_pcm_format *a,const audio_pcm_format *b)
{
    return a->sample_rate_hz==b->sample_rate_hz && a->interval_us==b->interval_us &&
        a->sdu_bytes==b->sdu_bytes && a->bits==b->bits && a->channels==b->channels &&
        a->signed_samples==b->signed_samples && a->little_endian==b->little_endian;
}
static int same_endpoint(const audio_as_peer_endpoint *a,const audio_as_peer_endpoint *b)
{
    return a->ap==b->ap && a->group==b->group && a->ap_handle==b->ap_handle &&
        a->group_handle==b->group_handle && a->capability_handle==b->capability_handle &&
        a->stream_type_handle==b->stream_type_handle;
}
static audio_result selected_peer(uint32_t generation,const audio_as_peer_selection *s,
    uint32_t revision,const audio_pcm_format *format)
{
    if(!s || !revision || !format || !generation)return AUDIO_E_ARGUMENT;
    if(s->generation!=generation)return AUDIO_E_STALE;
    /* Explicit current adapter boundary, not a standard or chip limitation. */
    if(s->directions!=3 || s->stream_type!=1)return AUDIO_E_UNSUPPORTED;
    audio_result r=audio_ws63_pcm_format_supported(format);if(r!=AUDIO_OK)return r;
    if(!s->transmit.ap || !s->receive.ap || s->transmit.ap==s->receive.ap ||
       !s->transmit.group || !s->receive.group)return AUDIO_E_DATA;
    const uint16_t handles[]={s->transmit.ap_handle,s->transmit.group_handle,
        s->transmit.capability_handle,s->transmit.stream_type_handle,
        s->receive.ap_handle,s->receive.group_handle,s->receive.capability_handle,s->receive.stream_type_handle};
    for(unsigned i=0;i<sizeof(handles)/sizeof(handles[0]);++i) {
        if(!handles[i])return AUDIO_E_DATA;
        for(unsigned j=0;j<i;++j)if(handles[i]==handles[j])return AUDIO_E_DATA;
    }
    return AUDIO_OK;
}
static size_t expected_response(unsigned step,uint8_t *p);
#ifdef WS63_AUDIO_SERVICE_CHANNEL
static int accepted(uint8_t op,int local,const uint8_t *p,size_t n);
#endif
static void event_received(void *user,uint32_t generation,uint16_t handle,const uint8_t *p,uint16_t n)
{
    (void)user;
    if(osal_in_interrupt() || !owner.active || generation!=owner.generation)return;
    if(handle!=peer.peer_event || !p || n<2) { peer.failed=1;return; }
    /* START/STOP require a channel association that this owner cannot make.
     * Do not turn those events into successful stream operations. */
    if(p[0]!=3)return;
    if(!p[1] || (!peer.selection_revision && p[1]>2) || n!=2u+p[1]) { peer.failed=1;return; }
    unsigned mask=0;uint8_t seen[32]={0};
    for(unsigned i=0;i<p[1];i++) {
        unsigned ap=p[2+i],index=ap==peer_ap(0)?0u:ap==peer_ap(1)?1u:2u;
        if(!ap || (seen[ap/8u]&(1u<<(ap%8u))) || (!peer.selection_revision && index==2)) {
            peer.failed=1;return;
        }
        seen[ap/8u]|=(uint8_t)(1u<<(ap%8u));
        /* Another legitimate AP on the same remote service belongs to another
         * stream. Validate the full event, but never alias it to our two bits. */
        if(index<2)mask|=1u<<index;
    }
    unsigned applied=mask&peer.remote_configured;
    peer.remote_configured&=(uint8_t)~mask;
    if(applied)++peer.event_received;
    osal_printk("[AUDIOCTRL] PCM_EVENT_RX generation=%u handle=%u code=3 mask=%u applied=%u remaining=%u irq=%d scope=prechannel-release\r\n",
        generation,handle,mask,applied,peer.remote_configured,osal_in_interrupt());
}
uint8_t audio_service_session_media(void) { return 1; }
const char *audio_service_session_name(void) { return "WS63 PCM source"; }
audio_result audio_service_session_render(uint64_t sample,uint8_t *out,size_t bytes)
{ return audio_pcm_generate(AUDIO_PCM_RAMP,0,sample,out,bytes); }
static audio_result session_bind(uint16_t lcid,uint32_t generation,uint8_t media,
    const audio_as_peer_selection *selection,uint32_t revision,const audio_pcm_format *format)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
#ifdef WS63_AUDIO_SERVICE_CHANNEL
    if(session_task && session_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
#endif
    if(selection) {
        audio_result selected=selected_peer(generation,selection,revision,format);
        if(selected!=AUDIO_OK)return selected;
    }
#ifdef WS63_AUDIO_PCM_SESSION
    if(parent_session.generation && !parent_session.retired && parent_session.generation!=generation)return AUDIO_E_BUSY;
#endif
    if(owner.active) {
        if(owner.generation!=generation || peer.lcid!=lcid || owner.peer_media!=media ||
           peer.selection_revision!=revision)return AUDIO_E_BUSY;
        if(selection && (!same_format(format,&peer.selected_format) ||
           !same_endpoint(&selection->transmit,&peer.selection.transmit) ||
           !same_endpoint(&selection->receive,&peer.selection.receive)))return AUDIO_E_BUSY;
        return AUDIO_OK;
    }
    uint16_t local,remote,local_event,remote_event;audio_result r=audio_service_catalog_methods(&local,&remote);
    if(r!=AUDIO_OK)return r;
    r=audio_service_catalog_events(&local_event,&remote_event);if(r!=AUDIO_OK)return r;
    r=audio_as_owner_open(&owner,generation,local,AUDIO_WS63_PCM_CAPACITY,audio_service_session_media(),media);
    if(r==AUDIO_OK) {
        memset(&peer,0,sizeof(peer));peer.lcid=lcid;peer.peer_method=remote;
        peer.local_event=local_event;peer.peer_event=remote_event;
        if(selection) { peer.selection=*selection;peer.selection_revision=revision;peer.selected_format=*format; }
        r=ws63_native_ssap_events(lcid,&remote_event,1,event_received,NULL);
        if(r!=AUDIO_OK) { audio_as_owner_close(&owner);memset(&peer,0,sizeof(peer));return r; }
#ifdef WS63_AUDIO_SERVICE_CHANNEL
        recovery_lcid=lcid;session_task=osal_get_current_tid();
#endif
        osal_printk("[AUDIOCTRL] PCM_CONFIG_BIND generation=%u method=%u peer_method=%u local_media=%u peer_media=%u irq=%d scope="
#ifdef WS63_AUDIO_SERVICE_CHANNEL
            "configured-native-channel-partial-MCP\r\n",
#else
            "prechannel-config-partial-MCP\r\n",
#endif
            generation,local,remote,owner.local_media,owner.peer_media,osal_in_interrupt());
        osal_printk("[AUDIOCTRL] PCM_EVENT_BIND generation=%u local=%u peer=%u irq=%d\r\n",generation,local_event,remote_event,osal_in_interrupt());
        if(selection)osal_printk("[AUDIOCTRL] PEER_SESSION_BIND generation=%u revision=%u rx_ap=%u rx_group=%u rx_handle=%u tx_ap=%u tx_group=%u tx_handle=%u peer_media=%u rate=%u period=%u sdu=%u irq=0 scope=binding-not-configuration\r\n",
            generation,revision,selection->receive.ap,selection->receive.group,selection->receive.ap_handle,
            selection->transmit.ap,selection->transmit.group,selection->transmit.ap_handle,media,
            format->sample_rate_hz,format->interval_us,format->sdu_bytes);
    }
    return r;
}
audio_result audio_service_session_bind(uint16_t lcid,uint32_t generation,uint8_t media)
{ return session_bind(lcid,generation,media,NULL,0,NULL); }
#ifdef WS63_AUDIO_QUERY_SOURCE_CONFIG
audio_result __attribute__((noinline)) audio_service_session_bind_local_source(uint16_t lcid,uint32_t generation)
{
    if(osal_in_interrupt() || (session_task && session_task!=osal_get_current_tid()))return AUDIO_E_CONTEXT;
    if(owner.active || channel.bound)return AUDIO_E_BUSY;
    uint16_t method;
    audio_result r=audio_service_catalog_local_method(lcid,generation,&method);
    if(r!=AUDIO_OK)return r;
    r=audio_as_owner_open_local(&owner,generation,method,AUDIO_WS63_PCM_CAPACITY,audio_service_session_media());
    if(r!=AUDIO_OK)return r;
    memset(&peer,0,sizeof(peer));
    peer.lcid=lcid;
    recovery_lcid=lcid;
    session_task=osal_get_current_tid();
    return AUDIO_OK;
}
int audio_service_session_local_source_configured(uint32_t generation)
{
    return owner.active && owner.generation==generation && !owner.peer_media &&
        owner.ap[0].present==AUDIO_AS_CONFIGURED && !owner.ap[1].present && !channel.bound;
}
static void configure_remote_pair(void *user,uint8_t ap,const audio_as_configuration *candidate,
    const audio_as_configuration *other,audio_as_outcome *out)
{
    (void)user;(void)ap;
    if(audio_ws63_pcm_compatible_configuration(candidate,other)!=AUDIO_OK)
        *out=(audio_as_outcome){.code=7,.information={3},.length=1};
}
audio_result audio_service_session_bind_remote_source(uint16_t lcid,uint32_t generation,uint8_t media)
{
    if(osal_in_interrupt() || session_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(lcid!=peer.lcid || generation!=owner.generation)return AUDIO_E_STALE;
    if(channel.bound)return AUDIO_E_STATE;
    if(audio_ws63_pcm_configuration(&owner.ap[0])!=AUDIO_OK)return AUDIO_E_UNSUPPORTED;
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
    uint16_t local,remote,local_event,remote_event;
    audio_service_sink_identity sink;
    audio_result r=audio_service_properties_peer_sink(lcid,generation,media,&sink);
    if(r==AUDIO_OK)r=audio_service_catalog_methods(&local,&remote);
    if(r==AUDIO_OK)r=audio_service_catalog_events(&local_event,&remote_event);
    if(r!=AUDIO_OK)return r;
    if(local!=owner.method || !remote || !remote_event || remote==remote_event)return AUDIO_E_DATA;
    /* PREPARE on the existing owner. An event binding failure must not
     * publish a media ID that would allow the following AP2 CONFIGURE. */
    r=audio_as_owner_bind_peer_source(&owner,generation,media,configure_remote_pair);
    if(r!=AUDIO_OK)return r;
    r=ws63_native_ssap_events(lcid,&remote_event,1,event_received,NULL);
    if(r!=AUDIO_OK) {
        owner.peer_media=0;owner.configure=NULL;
        return r;
    }
    peer.sink=sink;peer.peer_method=remote;peer.local_event=local_event;peer.peer_event=remote_event;
    osal_printk("[AUDIOCTRL] PEER_SINK_VERIFIED generation=%u lcid=%u handle=%u group=%u ap=%u irq=0\r\n",
        generation,lcid,sink.handle,sink.group,sink.ap);
    osal_printk("[AUDIOCTRL] PEER_CONTROL_BOUND generation=%u lcid=%u method=%u event=%u irq=0\r\n",
        generation,lcid,remote,remote_event);
    return AUDIO_OK;
#else
    return audio_as_owner_bind_peer_source(&owner,generation,media,configure_remote_pair);
#endif
}
audio_result audio_service_session_configured_pair(uint16_t lcid,uint32_t generation,audio_pcm_format *format,
    audio_as_sle_qos *qos)
{
    if(!format)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt() || session_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(!owner.active || lcid!=peer.lcid || generation!=owner.generation)return AUDIO_E_STALE;
#ifdef WS63_AUDIO_QUERY_MEDIA
    if(peer.failed)return AUDIO_E_DATA;
#endif
    if(!owner.peer_media || owner.ap[0].present!=AUDIO_AS_CONFIGURED || owner.ap[1].present!=AUDIO_AS_CONFIGURED)
        return AUDIO_E_BUSY;
    audio_result r=audio_ws63_pcm_pair(owner.ap);
    if(r==AUDIO_OK) {
        *format=owner.ap[0].format;
        if(qos)*qos=owner.ap[0].qos;
    }
    return r;
}
#endif
audio_result audio_service_session_bind_peer(uint16_t lcid,uint32_t generation,uint8_t media,
    const audio_as_peer_selection *selection,uint32_t revision,const audio_pcm_format *format)
{
    if(!selection)return AUDIO_E_ARGUMENT;
    return session_bind(lcid,generation,media,selection,revision,format);
}
#ifdef WS63_AUDIO_PEER_SESSION
audio_result audio_service_session_peer_prepare(uint32_t parent,uint32_t generation,uint32_t token,
    const audio_pcm_format *format)
{
    if(osal_in_interrupt() || session_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(!format || !generation || !token)return AUDIO_E_ARGUMENT;
    if(!owner.active || !channel.bound || !peer.selection_revision || peer.failed)return AUDIO_E_STATE;
    if(parent!=owner.generation)return AUDIO_E_STALE;
    if(peer.pending || peer.issuing || owner.queued || owner.inflight || owner.associated || owner.streaming)return AUDIO_E_BUSY;
    for(unsigned i=0;i<2;++i)if(owner.ap[i].present)return AUDIO_E_STATE;
    return audio_service_properties_discovery_prepare(parent,peer.selection_revision,generation,token,
        format,owner.local_media,uapi_tcxo_get_us());
}
audio_result audio_service_session_peer_readback(uint32_t parent,uint32_t generation,uint32_t token,
    const audio_pcm_format *format)
{
    if(osal_in_interrupt() || session_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(!format || !generation || !token)return AUDIO_E_ARGUMENT;
    if(!owner.active || !channel.bound || !peer.selection_revision || peer.failed)return AUDIO_E_STATE;
    if(parent!=owner.generation)return AUDIO_E_STALE;
    if(peer.pending || peer.issuing || owner.queued || owner.inflight || owner.associated || owner.streaming)return AUDIO_E_BUSY;
    for(unsigned i=0;i<2;++i)if(owner.ap[i].present!=AUDIO_AS_CONFIGURED ||
        !same_format(&owner.ap[i].format,format))return AUDIO_E_STATE;
    return audio_service_properties_discovery_verify(parent,peer.selection_revision,generation,token,
        format,owner.local_media,uapi_tcxo_get_us());
}
#endif
void audio_service_session_close(void)
{
    if(osal_in_interrupt())return;
    if(!owner.active)return;
#ifdef WS63_AUDIO_SERVICE_CHANNEL
#ifdef WS63_AUDIO_PCM_SESSION
    audio_service_session_parent_cancel();
#endif
    if(channel.bound && ws63_service_channel_unbind(&channel)!=AUDIO_OK)return;
#endif
    if(audio_as_owner_close(&owner)!=AUDIO_OK)return;
    memset(&peer,0,sizeof(peer));
    osal_printk("[AUDIOCTRL] PCM_CONFIG_CLOSE generation=%u active=%u ap1=%u ap2=%u irq=%d\r\n",
        owner.generation,owner.active,owner.ap[0].present,owner.ap[1].present,osal_in_interrupt());
}
uint8_t audio_service_session_access(uint16_t handle)
{
    if(osal_in_interrupt())return 12;
    if(!ws63_native_ssap_handle_exists(handle))return 4;
    return owner.active && handle==owner.method?0:12;
}
static void bytes(const uint8_t *p,size_t n) { for(size_t i=0;i<n;i++)osal_printk("%02x",p[i]); }
#if defined(WS63_AUDIO_PCM_COLD_CONTROL) || defined(WS63_AUDIO_PCM_BASELINE_JOURNAL) || defined(WS63_AUDIO_PCM_BODY_PERIODIC) || \
    defined(WS63_AUDIO_PCM_GFSK2M_STOP_JOURNAL)
static __attribute__((noinline)) int cold_wire(ws63_control_kind kind,uint16_t handle,uint32_t epoch,uint8_t opcode,uint8_t error,
    const uint8_t *p,uint16_t n,const uint8_t *reply,uint16_t m)
{
#ifdef WS63_AUDIO_PCM_GFSK2M_STOP_JOURNAL
    if(opcode!=AUDIO_AS_STOP)return 0;
#else
    if(opcode!=AUDIO_AS_START && opcode!=AUDIO_AS_STOP)return 0;
#endif
    (void)ws63_control_journal_wire(kind,owner.generation,channel.stream_generation,handle,epoch,opcode,error,p,n,reply,m);
    return 1; /* observer failure never falls back to hot printing or changes protocol */
}
#endif
uint8_t audio_service_session_method(uint16_t handle,int command,const uint8_t *p,uint16_t n,uint8_t *reply,uint16_t *length)
{
    if(osal_in_interrupt())return 12;
#ifdef WS63_AUDIO_SERVICE_CHANNEL
#ifdef WS63_AUDIO_QUERY_MEDIA
    /* This follower permits exactly one configured AP pair. An early
     * method cannot bypass callback installation or turn a partial
     * START/STOP into a successful bidirectional operation. */
    if(n && p) {
        if(p[0]==AUDIO_AS_CONFIGURE && channel.bound)return 12;
        if(p[0]==AUDIO_AS_OPEN && (!channel.media_enabled || channel.role!=1))return 12;
        if(p[0]==AUDIO_AS_START) {
            if(command || !channel.media_enabled || !channel.bound || channel.role!=1 ||
               channel.generation!=owner.generation || owner.streaming || peer.pending ||
               peer.failed || deferred.active || follow.epoch || n!=3 || p[1]!=1 || p[2]!=2)return 12;
            /* T/XS 30003 §8.2.5, method 1. The configured sink can be
             * addressed while OPEN is still in flight. The owner encodes
             * AS cannot-execute for an unassociated AP, without queueing
             * START or borrowing a deferred response across OPEN. */
            if(!(owner.associated&2u) && owner.ap[1].present==AUDIO_AS_CONFIGURED) {
                uint8_t error=audio_as_owner_method(&owner,owner.generation,handle,command,p,n,reply,length);
                if(!error)query_start_record(reply,*length,0);
                return error;
            }
            if(!channel.ready || owner.associated!=3)return 12;
#ifdef WS63_AUDIO_QUERY_RESTART
            if(!query_same_install() || (channel.stream_generation!=query_start.stream &&
               channel.stream_generation!=query_start.stream+1u))return 12;
#endif
        }
        if(p[0]==AUDIO_AS_STOP && (owner.streaming!=3 || peer.pending ||
           n!=4 || p[1]!=2 || !((p[2]==1 && p[3]==2) || (p[2]==2 && p[3]==1))))return 12;
        if(p[0]==AUDIO_AS_RELEASE && (owner.streaming || peer.pending))return 12;
    }
#endif
    if(follow.epoch && deferred.active)return 12; /* no parallel method during public retirement */
    /* Reserve transport ownership BEFORE committing asynchronous work.
     * RELEASE must also wait for actual native retirement: an early response
     * lets a normal peer CONFIGURE race still-associated APs. This applies to
     * configured-channel comparison builds even before PCM media is enabled.
     * Rejections use the same reserved response; no duplicate early success. */
    if(channel.bound && n && p && !command &&
       (p[0]==AUDIO_AS_RELEASE || (channel.media_enabled &&
        (p[0]==AUDIO_AS_START || p[0]==AUDIO_AS_STOP)))) {
        if(deferred.active)return 12;
        audio_ssap_response_token token;
        if(ws63_native_ssap_defer(peer.lcid,&token)!=AUDIO_OK)return 12;
        memset(&deferred,0,sizeof(deferred));deferred.token=token;deferred.active=1;deferred.opcode=p[0];
        deferred.length=sizeof(deferred.value);uint32_t epoch=owner.operation_epoch;
        deferred.error=audio_as_owner_method(&owner,owner.generation,handle,command,p,n,
            deferred.value,&deferred.length);
        if(owner.operation_epoch!=epoch)deferred.epoch=owner.operation_epoch;
#ifdef WS63_AUDIO_QUERY_MEDIA
        if(p[0]==AUDIO_AS_START && !deferred.error)
            query_start_record(deferred.value,deferred.length,deferred.epoch!=0);
#endif
        if(follow.enabled && deferred.epoch && p[0]==AUDIO_AS_RELEASE) {
            follow.epoch=deferred.epoch;follow.waiting=1;
            uint64_t now=uapi_tcxo_get_us();
            follow.deadline=now>UINT64_MAX-2000000u?UINT64_MAX:now+2000000u;
        }
        if(deferred.error)deferred.length=0;
        if(!deferred.error && p[0]==AUDIO_AS_RELEASE)peer.local_reads=0;
#if defined(WS63_AUDIO_PCM_COLD_CONTROL) || defined(WS63_AUDIO_PCM_BASELINE_JOURNAL) || defined(WS63_AUDIO_PCM_BODY_PERIODIC) || \
    defined(WS63_AUDIO_PCM_GFSK2M_STOP_JOURNAL)
        if(!cold_wire(WS63_CONTROL_MEDIA_REQUEST,handle,deferred.epoch,p[0],deferred.error,p,n,NULL,0))
#endif
        {
            osal_printk("[AUDIOCTRL] SERVICE_MEDIA_REQUEST handle=%u epoch=%u error=%u value=",handle,deferred.epoch,deferred.error);
            bytes(p,n);osal_printk(" irq=%d\r\n",osal_in_interrupt());
        }
        *length=0;return 0; /* scratch ignored by the reserved SSAP response */
    }
#endif
    uint8_t result=audio_as_owner_method(&owner,owner.generation,handle,command,p,n,reply,length);
    if(!result && n && (p[0]==AUDIO_AS_CONFIGURE || p[0]==AUDIO_AS_RELEASE))peer.local_reads=0;
#ifdef WS63_AUDIO_QUERY_MEDIA
    /* A successful AP2 response lets G issue OPEN immediately. Hold only
     * that actual result on this SSAP owner until the public follower has
     * bound its callbacks. Rejections and staged results remain immediate. */
    if(!result && !command && n && p[0]==AUDIO_AS_CONFIGURE &&
       *length==4 && !memcmp(reply,(const uint8_t[]){AUDIO_AS_CONFIGURE,1,2,0},4) &&
       owner.ap[0].present==AUDIO_AS_CONFIGURED && owner.ap[1].present==AUDIO_AS_CONFIGURED) {
        audio_ssap_response_token token;
        if(deferred.active || ws63_native_ssap_defer(peer.lcid,&token)!=AUDIO_OK) {
            peer.failed=1;return 12;
        }
        memset(&deferred,0,sizeof(deferred));
        deferred.token=token;deferred.active=1;deferred.opcode=AUDIO_AS_CONFIGURE;
        deferred.length=*length;memcpy(deferred.value,reply,*length);
    }
#endif
#if defined(WS63_AUDIO_PCM_COLD_CONTROL) || defined(WS63_AUDIO_PCM_BASELINE_JOURNAL) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    if(p && n && (p[0]==AUDIO_AS_START || p[0]==AUDIO_AS_STOP)) {
        (void)ws63_control_journal_immediate(owner.generation,channel.stream_generation,handle,p[0],result,
            owner.ap[0].present,owner.ap[1].present,p,n,reply,result?0:*length);
    } else
#endif
    {
        osal_printk("[AUDIOCTRL] PCM_CONFIG_SERVE handle=%u error=%u ap1=%u ap2=%u request=",handle,result,owner.ap[0].present,owner.ap[1].present);
        bytes(p,n);osal_printk(" response=");if(!result)bytes(reply,*length);
        osal_printk(" irq=%d\r\n",osal_in_interrupt());
    }
    return result;
}
void audio_service_session_complete(uint32_t generation,uint16_t handle,audio_result result,uint8_t error,const uint8_t *p,uint16_t n)
{
    /* An old session may finish after teardown/rebind. It cannot fault or
     * complete the new owner's outstanding transaction. */
    if(osal_in_interrupt() || !owner.active || generation!=owner.generation)return;
    if(!peer.pending || peer.done ||
       handle!=peer.peer_method || result!=AUDIO_OK || error || n>sizeof(peer.response) || !p) { peer.failed=1;return; }
    memcpy(peer.response,p,n);peer.length=n;peer.done=1;
#ifdef WS63_AUDIO_SERVICE_CHANNEL
    if(channel.bound) {
        /* Establish the accepted remote identity before a following event in
         * this same Host drain. Result polling must not resurrect an AP that
         * the server has meanwhile released. Other results stay uncommitted. */
        if(accepted(remote_opcode,0,p,n)) {
            if(remote_opcode==AUDIO_AS_CONFIGURE)peer.remote_configured=3;
            else if(remote_opcode==AUDIO_AS_RELEASE)peer.remote_configured=0;
        }
        return; /* configured session validates/consumes its own operation */
    }
#endif
    /* Preserve wire order when a response and the next event are drained in
     * one Host poll: establish peer configuration before processing its NTF. */
    uint8_t expected[84];size_t expected_length=expected_response(peer.step,expected);
    if(n==expected_length && !memcmp(p,expected,n)) {
        if(peer.step==3 || peer.step==9)peer.remote_configured=3;
        else if(peer.step==5)peer.remote_configured=0;
    }
}
audio_result audio_service_session_ap(uint8_t ap,uint8_t *out,size_t cap,size_t *length)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    audio_result r=owner.active?audio_as_owner_read(&owner,owner.generation,ap,out,cap,length):
        audio_as_encode_unconfigured_ap(ap,ap,out,cap,length);
    if(r==AUDIO_OK && owner.active && (ap==1 || ap==2) && owner.ap[ap-1u].present==AUDIO_AS_CONFIGURED)
        peer.local_reads|=(uint8_t)(1u<<(ap-1u));
    return r;
}
audio_result audio_service_session_release_local(const uint8_t *aps,uint8_t count)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!owner.active || peer.failed)return AUDIO_E_STATE;
    if(owner.queued || owner.inflight || owner.associated)return AUDIO_E_BUSY;
    if(!aps || !count || count>2)return AUDIO_E_ARGUMENT;
    uint8_t value[4]={3,count,0,0};unsigned mask=0;
    for(unsigned i=0;i<count;i++) {
        unsigned ap=aps[i];
        if(ap<1 || ap>2 || (mask&(1u<<(ap-1u))))return AUDIO_E_ARGUMENT;
        if(!owner.ap[ap-1u].present)return AUDIO_E_STATE;
        mask|=1u<<(ap-1u);value[2+i]=(uint8_t)ap;
    }
    audio_result r=ws63_native_ssap_notify(peer.lcid,peer.local_event,value,(uint16_t)(2u+count));
    if(r!=AUDIO_OK)return r;
    for(unsigned i=0;i<2;i++)if(mask&(1u<<i))memset(&owner.ap[i],0,sizeof(owner.ap[i]));
    peer.local_reads&=(uint8_t)~mask;
    osal_printk("[AUDIOCTRL] PCM_EVENT_TX generation=%u handle=%u code=3 mask=%u ap1=%u ap2=%u irq=%d scope=queued-prechannel-release\r\n",
        owner.generation,peer.local_event,mask,owner.ap[0].present,owner.ap[1].present,osal_in_interrupt());
    return AUDIO_OK;
}
/* Bounded commissioning campaign, separate from normal service semantics.
 * Wire templates are standard PCM, no private SDU header. External analyzer
 * independently checks every request, response and actual AP read value. */
static const uint8_t codec[]={1,0,0,0,0,0,30,1,1,2,2,1,1,3,9,1,0,0,0,0,0,0,0,0,4,1,1,5,1,1,6,2,0x40,1,7,1,0};
static const uint8_t qos[]={2,0,2,1,1,0,0x10,0x27,0,0x40,1,0,20,0,60,0};
static const uint8_t metadata[]={3,1,4,1,0,0,0,2,1,1,3,2,1,1};
static uint8_t remote_media(unsigned ap) { return ap==1?owner.peer_media:owner.local_media; }
static size_t proposal(unsigned step,unsigned ap,uint8_t *p)
{
    if(step==6) { memcpy(p,metadata,sizeof(metadata));p[13]=remote_media(ap);return sizeof(metadata); }
    if(step==7) { memcpy(p,codec,sizeof(codec));return sizeof(codec); }
    if(step==8 || step==9) { memcpy(p,qos,sizeof(qos));if(step==8)++p[6];return sizeof(qos); }
    memcpy(p,codec,sizeof(codec));memcpy(p+sizeof(codec),qos,sizeof(qos));
    memcpy(p+sizeof(codec)+sizeof(qos),metadata,sizeof(metadata));
    p[66]=step==1?0:step==2?(uint8_t)(remote_media(ap)==255?254:remote_media(ap)+1u):remote_media(ap);
    return 67;
}
static size_t request(unsigned step,uint8_t *p)
{
    p[0]=(step==0 || step==4)?AUDIO_AS_OPEN:(step==5 || step==10)?AUDIO_AS_RELEASE:AUDIO_AS_CONFIGURE;
    p[1]=2;size_t n=2;
    for(unsigned ap=1;ap<=2;ap++) {
        p[n++]=(uint8_t)ap;
        if(p[0]==AUDIO_AS_RELEASE)p[n++]=1; /* table16: clear configuration */
        if(p[0]==AUDIO_AS_CONFIGURE) { size_t used=proposal(step,ap,p+n+2);p[n++]=(uint8_t)used;p[n++]=0;n+=used; }
    }
    return n;
}
static size_t expected_response(unsigned step,uint8_t *p)
{
    p[0]=(step==0 || step==4)?AUDIO_AS_OPEN:(step==5 || step==10)?AUDIO_AS_RELEASE:AUDIO_AS_CONFIGURE;
    p[1]=2;size_t n=2;
    for(unsigned ap=1;ap<=2;ap++) {
        p[n++]=(uint8_t)ap;
        if(step==0 || step==4)p[n++]=12;
        else if(step==1 || step==2) { p[n++]=0x89;p[n++]=1;p[n++]=3; }
        else if(step==8) { p[n++]=0x87;p[n++]=3; }
        else if(step==6) { p[n++]=0x81;p[n++]=1;p[n++]=1;memcpy(p+n,codec+1,36);n+=36; }
        else if(step==7) { p[n++]=0x81;p[n++]=2;p[n++]=0;p[n++]=2;memcpy(p+n,qos+5,11);n+=11; }
        else p[n++]=0;
    }
    return n;
}
static size_t expected_ap(unsigned step,unsigned ap,uint8_t *p)
{
    p[0]=p[1]=(uint8_t)ap;p[2]=p[3]=0;
    if(step!=3 && step!=9)return 4;
    p[2]=70;p[4]=1;p[5]=36;memcpy(p+6,codec+1,36);
    p[42]=2;p[43]=15;memcpy(p+44,qos+1,15);
    p[59]=3;p[60]=13;memcpy(p+61,metadata+1,13);p[73]=remote_media(ap);return 74;
}
audio_result audio_service_session_peer(uint8_t client,uint16_t conn)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(peer.failed)return AUDIO_E_DATA;
    if(!owner.active)return AUDIO_E_STATE;
    /* This is the retained fixed-peer negative-test campaign. A selected-peer
     * application must use the formal APIs, not serialize these AP1/2 vectors. */
    if(peer.selection_revision)return AUDIO_E_UNSUPPORTED;
    if(peer.finished)return AUDIO_OK;
    if(peer.read_ap) {
        uint8_t value[80];size_t length=expected_ap(peer.step,peer.read_ap,value);
        audio_result r=audio_service_properties_check_ap(client,conn,peer.read_ap,value,length,peer.step);
        if(r!=AUDIO_OK)return r;
        if(peer.read_ap==1) { peer.read_ap=2;return AUDIO_E_BUSY; }
        peer.read_ap=0;++peer.step;
    }
    if(peer.step==11) {
        peer.finished=1;
        osal_printk("[AUDIOCTRL] PCM_CONFIG_DONE transactions=10 reads=10 irq=%d scope=prechannel-not-ISO\r\n",osal_in_interrupt());
        osal_printk("[AUDIOCTRL] PCM_EVENT_DONE sent=%u received=%u remote=%u ap1=%u ap2=%u irq=%d\r\n",
            peer.event_sent,peer.event_received,peer.remote_configured,owner.ap[0].present,owner.ap[1].present,osal_in_interrupt());
        return AUDIO_OK;
    }
    if(peer.step==10) {
        if(!peer.event_sent) {
            /* Commissioning only: wait until the peer requested both actual
             * configured AP values, so its preceding read assertions are not
             * raced by this deliberate server-initiated release. */
            if(peer.local_reads!=3 || owner.ap[0].present!=7 || owner.ap[1].present!=7)return AUDIO_E_BUSY;
            const uint8_t aps[]={1,2};audio_result r=audio_service_session_release_local(aps,2);
            if(r==AUDIO_E_QUEUE_FULL || r==AUDIO_E_NO_CREDIT || r==AUDIO_E_BUSY)return AUDIO_E_BUSY;
            if(r!=AUDIO_OK)return r;
            peer.event_sent=1;
        }
        if(peer.event_received!=1 || peer.remote_configured)return AUDIO_E_BUSY;
        peer.read_ap=1;return AUDIO_E_BUSY;
    }
    if(peer.pending) {
        if(!peer.done)return AUDIO_E_BUSY;
        uint8_t expected[84];size_t n=expected_response(peer.step,expected);
        osal_printk("[AUDIOCTRL] PCM_CONFIG_REPLY step=%u length=%u value=",peer.step,peer.length);bytes(peer.response,peer.length);
        osal_printk(" irq=%d\r\n",osal_in_interrupt());
        if(n!=peer.length || memcmp(expected,peer.response,n))return AUDIO_E_DATA;
        peer.pending=peer.done=0;
        if(peer.step==2 || peer.step==3 || peer.step==5 || peer.step==9 || peer.step==10)peer.read_ap=1;
        else ++peer.step;
        return AUDIO_E_BUSY;
    }
    uint8_t p[160];size_t n=request(peer.step,p);
    audio_result r=ws63_native_ssap_call(peer.lcid,peer.peer_method,0,p,(uint16_t)n);
    if(r!=AUDIO_OK)return r;
    peer.pending=1;
    osal_printk("[AUDIOCTRL] PCM_CONFIG_CALL step=%u handle=%u length=%u value=",peer.step,peer.peer_method,(unsigned)n);bytes(p,n);
    osal_printk(" irq=%d\r\n",osal_in_interrupt());return AUDIO_E_BUSY;
}

#ifdef WS63_AUDIO_SERVICE_CHANNEL
/* Configured service API. These functions contain no automatic test timer or
 * radio fixture; the separate exercise below the control entry calls them. */
static void premature_pcm(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{ (void)u;(void)h;(void)p;(void)i;peer.failed=1; }
audio_result audio_service_session_channel_bind(uint16_t acb,uint8_t role)
{
    if(channel.bound)return channel.acb==acb && channel.role==role && channel.generation==owner.generation?AUDIO_OK:AUDIO_E_BUSY;
#ifdef WS63_AUDIO_QUERY_MEDIA
    if(!deferred.active || deferred.opcode!=AUDIO_AS_CONFIGURE ||
       deferred.token.generation!=owner.generation)return AUDIO_E_STALE;
#endif
    audio_result prepared=ws63_native_llcp_initial_map_request(acb,owner.generation);
    if(prepared!=AUDIO_OK)return prepared;
    audio_callbacks cb={.receive=premature_pcm};
    audio_result r=ws63_service_channel_bind(&channel,&owner,acb,role,0x123456,&cb);
    if(r==AUDIO_OK) {
#ifdef WS63_AUDIO_IOB_RUNTIME_EXERCISE
        memset(&parameter_exercise,0,sizeof(parameter_exercise));
#endif
        was_ready=reported_retired=reported_raw=reported_radio=reported_ledger=reported_fault_retired=remote_opcode=0;
        reported_clock_retry=reported_details=reported_initial_map=0;
#if defined(WS63_AUDIO_PCM_SESSION) && !defined(WS63_AUDIO_PCM_COLD_CONTROL)
        memset(&retired_parent_maps,0,sizeof(retired_parent_maps));normal_reports_released=0;report_dropped=0;
#ifdef WS63_AUDIO_QUERY_MEDIA
        query_fault_output_released=0;
#endif
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
        timing_reports_released=0;
#endif
        report_channel_epoch=0;
        recovery_lcid=peer.lcid;
        osal_printk("[AUDIOCTRL] RELEASE_RESPONSE_CONTRACT generation=%u deferred=1 irq=0\r\n",owner.generation);
#ifdef WS63_AUDIO_QUERY_MEDIA
        memset(&query_start,0,sizeof(query_start));
#else
        memset(&deferred,0,sizeof(deferred));
#endif
        memset(&follow,0,sizeof(follow));
        osal_printk("[AUDIOCTRL] SERVICE_CHANNEL_BIND generation=%u role=%u irq=%d\r\n",owner.generation,role,osal_in_interrupt());
    }
    return r;
}
audio_result audio_service_session_channel_event(uint32_t g,ws63_llcp_event e,uint16_t op,const audio_iob_wire *w,audio_result r)
{
    if(!channel.bound)return AUDIO_E_STATE;
    return ws63_service_channel_event(&channel,g,e,op,w,r);
}
static __attribute__((noinline)) void tx_raw_report(void)
{
    /* Native TX close has already succeeded; independent of outer audio
     * owner retirement, which may fail on parent loss. Never drives cleanup. */
    const ws63_native_tx_stats *s=&channel.tx_final;
#ifdef WS63_AUDIO_PCM_TX_MCS_FROM_SED
    osal_printk("[AUDIOPCM] TX_PHY version=1 generation=%u checked=%u applied=%u faults=%u before=%u after=%u scope=owned-construction-not-RF irq=0\r\n",
        channel.generation,s->phy_checked,s->phy_applied,s->phy_faults,s->phy_before,s->phy_after);
#endif
    osal_printk("[AUDIOPCM] TX_RAW_SCOPE generation=%u returned=%u overflow=%u irq=%d\r\n",
        channel.generation,s->returned,s->raw_source_overflow,osal_in_interrupt());
    for(unsigned i=0;i<WS63_TX_RAW_SOURCES;i++) {
        const ws63_native_tx_raw_source *r=&s->sources[i];
        if(!r->samples)continue;
        osal_printk("[AUDIOPCM] TX_RAW_SOURCE slot=%u pc=%u context=%u samples=%u b13_00=%u b13_01=%u b13_10=%u b13_11=%u or8=%u or10=%u irq=%d\r\n",
            i,r->pc,r->context,r->samples,r->bit13[0],r->bit13[1],r->bit13[2],r->bit13[3],
            r->status8_or,r->status10_or,osal_in_interrupt());
    }
}
/* Shared report workspace, serialized by channel's Host owner. No live pointer
 * escapes either report and neither report invokes an application callback. */
static ws63_iob_rx_phase_stats phase;
static __attribute__((noinline)) void tx_ledger_report(void);
static __attribute__((noinline)) void raw_report_once(void)
{
    if(normal_output_held())return;
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    if(!timing_reports_released)return;
#endif
    if(channel.media_enabled && channel.tx_final_valid && !reported_raw) {
        reported_raw=1;tx_raw_report();
    }
}
#if defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE) || defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
/* Same private stamp for retained TX choice and RX identity, kept by value.
 * token=TX ticket or RX OPEN epoch, distinguished by kind/tag. Not an SDU clock. */
static __attribute__((noinline)) void controller_stamp(const char *tag,unsigned slot,unsigned kind,
    uint32_t parent,uint32_t generation,uint32_t token,const ws63_controller_clock_trace *t,audio_result result)
{
    osal_printk("[AUDIOPCM] %s version=1 kind=%u slot=%u parent=%u generation=%u token=%u result=%d reason=%u valid=%u now_us=%llu before_us=%llu after_us=%llu sequence=%u reference=%u current_reference=%u local=%u seen=%u stored=%u invalid=%u irq=0\r\n",
        tag,kind,slot,parent,generation,token,result,t->reason,t->valid,
        (unsigned long long)t->now_us,(unsigned long long)t->before_us,(unsigned long long)t->after_us,
        t->sequence,t->reference_sequence,t->current_reference,t->local_tick,t->seen,t->stored,t->invalid);
}
#endif
static __attribute__((noinline)) void rx_identity_report(void)
{
    const ws63_rx_identity_observation *o=&channel.rx_identity;
    osal_printk("[AUDIOPCM] RX_IDENTITY_SCOPE generation=%u seen=%u derived=%u invalid=%u mapped=%u clock_errors=%u event_match=%u sed_match=%u phase_in_group=%u samples=%u capacity=4 saturated=%u origin=0 irq=0\r\n",
        channel.generation,o->seen,o->derived,o->invalid,o->mapped,o->clock_errors,o->event_match,
        o->sed_match,o->phase_in_group,o->used,o->saturated);
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    osal_printk("[AUDIOPCM] RX_IDENTITY_DIAG version=2 parent=%u attempted=%u omitted=%u projections=%u projection_failures=%u capacity=4 scope=parent-lifetime-diagnostic-prefix-formal-projection-per-frame irq=0\r\n",
        channel.generation,o->diagnostic_attempts,o->diagnostic_omitted,o->projection_attempts,o->projection_failures);
#endif
    for(unsigned i=0;i<o->used;i++) {
        const ws63_rx_identity_sample *p=&o->sample[i];const audio_iob_periodic_identity *id=&p->identity;
#if defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE) || defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
        controller_stamp("RX_CONTROLLER_CLOCK",i,1,p->generation,p->source_generation,p->epoch,&p->controller,p->controller_result);
#endif
        osal_printk("[AUDIOPCM] RX_IDENTITY slot=%u generation=%u source_generation=%u epoch=%u base=%llu counter=%llu group=%llu sdu=%llu ordinal=%u position=%u fragment=%u group_start=%u delivery=%u delivery_fine=%u native_event=%u sed_group=%u control=%u bytes=%u irq=0\r\n",
            i,p->generation,p->source_generation,p->epoch,(unsigned long long)p->base,
            (unsigned long long)id->counter,(unsigned long long)id->group,(unsigned long long)id->sdu,
            id->ordinal,id->sdu_in_group,id->fragment,id->group_start.coarse,id->delivery.coarse,id->delivery.fine_us,
            p->native_event,p->sed_group,p->control,p->length);
        osal_printk("[AUDIOPCM] RX_IDENTITY_TIME slot=%u generation=%u epoch=%u result=%d raw=%u raw_fine=%u local=%u local_fine=%u remote=%u remote_fine=%u reference=%u phase_us=%lld irq=0\r\n",
            i,p->generation,p->epoch,p->clock_result,p->raw.coarse,p->raw.fine_us,p->local.coarse,p->local.fine_us,p->remote.coarse,
            p->remote.fine_us,p->reference,(long long)p->group_phase_us);
        osal_printk("[AUDIOPCM] RX_IDENTITY_PROFILE slot=%u generation=%u epoch=%u first=%u instant=%u group_ticks=%u period_us=%u sdu_bytes=%u pdu_bytes=%u new_packets=%u flush=%u anchor_us=%u reference_us=%u irq=0\r\n",
            i,p->generation,p->epoch,p->first,p->instant,p->group_ticks,p->period_us,p->sdu_bytes,p->pdu_bytes,
            p->new_packets,p->flush,p->anchor_us,p->reference_us);
        const ws63_radio_task_sample *c=&p->task_clock;
        const audio_radio_reference *r=&c->reference;
        osal_printk("[AUDIOPCM] RX_TASK_CAPTURE slot=%u generation=%u epoch=%u result=%d before_us=%llu after_us=%llu local_tick=%u remote=%u remote_fine=%u irq=0\r\n",
            i,p->generation,p->epoch,p->task_result,(unsigned long long)c->before_us,
            (unsigned long long)c->after_us,c->local_tick,c->remote.coarse,c->remote.fine_us);
        osal_printk("[AUDIOPCM] RX_TASK_REFERENCE slot=%u generation=%u epoch=%u owner=%u sequence=%u event=%u remote=%u local=%u fine=%u interval=%u observed_us=%llu role=%u irq=0\r\n",
            i,p->generation,p->epoch,r->generation,r->sequence,r->event_count,r->remote_tick,r->local_tick,r->local_fine_us,
            r->interval_ticks,(unsigned long long)r->observed_us,r->role);
        osal_printk("[AUDIOPCM] RX_TASK_WINDOW slot=%u generation=%u epoch=%u result=%d host_us=%llu earliest_us=%llu latest_us=%llu delta_us=%lld margin_us=%u horizon_us=1000000 rate_ppm=0 association_us=0 read_us=1 bound_verified=0 model=offset-only irq=0\r\n",
            i,p->generation,p->epoch,p->window_result,(unsigned long long)p->host_observed_us,
            (unsigned long long)p->task_window.earliest_us,(unsigned long long)p->task_window.latest_us,
            (long long)p->task_window.delta_us,p->task_window.model_margin_us);
    }
}
static void ledger_report_once(void)
{
    if(normal_output_held())return;
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    if(!timing_reports_released)return;
#endif
    if(reported_ledger)return;
    reported_ledger=1;tx_ledger_report();
}
static __attribute__((noinline)) void radio_report_if_quiet(void)
{
    if(normal_output_held())return;
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    if(!timing_reports_released)return;
#endif
    /* Faulted channels deliberately retain FAULTED rather than reporting a
     * successful service close. Capture the native watch after actual media
     * retirement anyway, before a later binding reuses its generation slot.
     * Single serialized Host owner; no ISR print or additional stack copy. */
    if(reported_radio || !channel.media_enabled || !channel.tx_final_valid ||
       !channel.native.native_retired || channel.tx_open || channel.rx.initialized ||
       channel.rx_epoch_active || channel.rx.stats.used || channel.rx.busy)return;
    reported_radio=1; /* Once after real media retirement, even if FAULTED. */
#ifdef WS63_AUDIO_QUERY_MEDIA
    query_start_report();
#endif
#ifdef WS63_AUDIO_PCM_LAYOUT_CAPTURE
    ws63_pcm_layout_report();
#endif
    /* Preserve normal close-before-ledger order. Faults need the same quiet
     * snapshot even though they deliberately never report successful close. */
    if(channel.fault || channel.native.fault || owner.channel_fault)ledger_report_once();
    memset(&phase,0,sizeof(phase));
    audio_result r=ws63_native_iob_rx_phase_read(channel.native.handle,channel.generation,&phase,0,NULL);
    /* Failed reads are explicit evidence, never zero loss. */
    osal_printk("[AUDIOPCM] OPEN_TIMING generation=%u epoch=%u role=%u %s seen=%u queued_us=%llu proposed_us=%llu accepted_us=%llu constructed_us=%llu ready_us=%llu reference=%u instant=%u irq=0\r\n",
        channel.generation,channel.open_timing.epoch,channel.role,ws63_service_channel_open_profile(),channel.open_timing.seen,
        (unsigned long long)channel.open_timing.queued,(unsigned long long)channel.open_timing.proposed,
        (unsigned long long)channel.open_timing.accepted,(unsigned long long)channel.open_timing.constructed,
        (unsigned long long)channel.open_timing.ready,channel.open_timing.reference_tick,channel.open_timing.instant);

    osal_printk("[AUDIOPCM] RX_RADIO result=%d generation=%u closed=%u missing=%u losses=%u recovered=%u invalid=%u lost=%u expired=%u irq=%d\r\n",
        r,channel.generation,phase.sync_closed,phase.sync_missing,phase.sync_losses,phase.sync_recovered,
        phase.sync_invalid,phase.sync_lost,phase.sync_expired,osal_in_interrupt());
    osal_printk("[AUDIOPCM] RX_RADIO_DELIVERY generation=%u dropped=%u resyncs=%u lost=%u irq=%d\r\n",
        channel.generation,channel.rx_sync_dropped,channel.rx_resyncs,channel.radio_lost,osal_in_interrupt());
    rx_identity_report(); /* only this actual media-quiet boundary */
}
#ifdef WS63_AUDIO_VENDOR_INSTALL
static __attribute__((noinline)) void first_start_report(void)
{
    const ws63_native_channel *c=&channel.native;
    const ws63_open_first_attempt *a=&c->first_failed_start;
    if(!a->attempt)return;
    /* Coarse deltas below use parent samples, not the live radio clock.
     * Only a publication LEAD check carries the actual latch and margin. */
    osal_printk("[AUDIOCTRL] QUERY_VENDOR_FIRST_START version=1 generation=%u epoch=%u attempt=%u sampled_us=%llu instant=%u ref=%u remote=%u delta=%u result=%d prechecked=%u pre_reason=%u last_ref=%u last_remote=%u last_delta=%u irq=%d\r\n",
        c->generation,c->epoch,a->attempt,(unsigned long long)a->sampled_us,c->wire.instant,a->reference,
        a->remote_tick,(c->wire.instant-a->remote_tick)&AUDIO_RADIO_MASK,a->result,a->prechecked,
        a->precheck_reason,c->parent.reference.sequence,c->parent.reference.remote_tick,
        (c->wire.instant-c->parent.reference.remote_tick)&AUDIO_RADIO_MASK,osal_in_interrupt());
    osal_printk("[AUDIOCTRL] QUERY_VENDOR_FIRST_GUARD version=1 generation=%u epoch=%u attempt=%u checks=%u stage=%u reason=%u published=%u current_ref=%u anchor=%u clock=%u lead=%u native_status=%d admission=%d handle=%u installed=%u scheduled=%u retained=%u crypto_consumed=%u irq=%d\r\n",
        c->generation,c->epoch,a->attempt,a->checks,a->stage,a->reason,a->published,a->current_reference,
        a->anchor,a->clock,a->lead,a->native_status,a->admission,a->handle,a->installed,a->scheduled,
        a->retained,a->crypto_consumed,osal_in_interrupt());
    if(c->refresh.entered_us)
        osal_printk("[AUDIOCTRL] QUERY_VENDOR_REPROJECT version=1 generation=%u epoch=%u entered_us=%llu expected_coarse=%u expected_fine=%u projected_coarse=%u projected_fine=%u new_ref=%u poll=%d irq=%d\r\n",
            c->generation,c->epoch,(unsigned long long)c->refresh.entered_us,c->refresh.expected_coarse,
            c->refresh.expected_fine,c->refresh.projected_coarse,c->refresh.projected_fine,
            c->refresh.reference,c->refresh.result,osal_in_interrupt());
}
#endif
#if defined(WS63_AUDIO_PCM_PSK4M) || defined(WS63_AUDIO_VENDOR_INSTALL) || defined(WS63_AUDIO_PCM_GFSK2M_DIAG)
static __attribute__((noinline)) void phy_report_once(void)
{
    static uint32_t generation,epoch;
    if(generation==channel.generation && epoch==channel.native.epoch)return;
    generation=channel.generation;epoch=channel.native.epoch;
    const ws63_channel_preflight *f=&channel.native.preflight;
    osal_printk("[AUDIOPCM] OPEN_PREFLIGHT generation=%u epoch=%u checks=%u reference=%u entered_us=%llu observed_us=%llu sampled_us=%llu result=%d irq=%d\r\n",
        generation,epoch,f->checks,f->reference,(unsigned long long)f->entered_us,
        (unsigned long long)f->observed_us,(unsigned long long)f->sampled_us,f->result,osal_in_interrupt());
    const ws63_native_iob_build *b=&channel.native.build;
    ws63_iob_phy_observation phy={0};
    audio_result phr=ws63_native_iob_phy_read(b->handle,channel.generation,&phy);
    osal_printk("[AUDIOPCM] PHY_OBSERVE result=%d generation=%u profile=%u checks=%u mismatches=%u format_tx=%u format_rx=%u bw_tx=%u bw_rx=%u sed92=%u sed126=%u sed154=%u sed168=%u sync0=%u sync1=%u sync2=%u sync3=%u handle=%u irq=%d\r\n",
        phr,phy.generation,phy.profile,phy.checks,phy.mismatches,phy.format_tx,phy.format_rx,
        phy.bandwidth_tx,phy.bandwidth_rx,phy.sed92,phy.sed126,phy.sed154,phy.sed168,
        phy.sync[0],phy.sync[1],phy.sync[2],phy.sync[3],phy.handle,osal_in_interrupt());
#ifdef WS63_AUDIO_VENDOR_INSTALL
    first_start_report();
    osal_printk("[AUDIOCTRL] QUERY_VENDOR_CHILD version=1 generation=%u epoch=%u handle=%u phy_result=%d pid=%06x expected_crc=%06x sed_crc=%06x installed=%u scheduled=%u irq=0\r\n",
        generation,epoch,b->handle,phr,channel.native.plan.config.shared_pid,
        channel.native.plan.config.shared_crc24,phy.vendor_crc,b->installed,b->scheduler_called);
#endif
#if defined(WS63_AUDIO_PCM_GFSK2M_DIAG) || defined(WS63_AUDIO_VENDOR_INSTALL)
#ifdef WS63_AUDIO_PCM_GFSK2M_DIAG
    osal_printk("[AUDIOPCM] PCM_GFSK2M_CRC version=1 generation=%u epoch=%u handle=%u result=%d valid=%u before_event=%u after_event=%u before=%06x after=%06x latest=%06x checks=%u diff=%u saturated=%u irq=%d\r\n",
#else
    osal_printk("[AUDIOCTRL] QUERY_VENDOR_CRC version=1 generation=%u epoch=%u handle=%u result=%d valid=%u before_event=%u after_event=%u before=%06x after=%06x latest=%06x checks=%u diff=%u saturated=%u irq=%d\r\n",
#endif
        generation,epoch,b->handle,phr,phy.crc_valid,phy.crc_pre_event,phy.crc_post_event,phy.crc_pre,phy.crc_post,
        phy.vendor_crc,phy.crc_checks,phy.crc_diff,phy.crc_saturated,osal_in_interrupt());
#endif
#if defined(WS63_AUDIO_PCM_1440_SESSION) || defined(WS63_AUDIO_VENDOR_INSTALL) || defined(WS63_AUDIO_PCM_GFSK2M_DIAG)
    osal_printk("[AUDIOPCM] RADIO_BUDGET result=%d generation=%u handle=%u checks=%u role=%u valid=%u env_group=%u env_event=%u env_first=%u env104=%u env108=%u env_events=%u sed100=%u sed156=%u sed98=%u sed62=%u sed91=%u irq=%d\r\n",
        phr,phy.generation,phy.handle,phy.checks,phy.role,phy.timing_valid,phy.env_group,
        phy.env_event,phy.env_first,phy.env104,phy.env108,phy.env_events,
        phy.sed100,phy.sed156,phy.sed98,phy.sed62,phy.sed91,osal_in_interrupt());
#endif
#ifdef WS63_AUDIO_VENDOR_SLOT_TRACE
    if(!osal_in_interrupt() && channel.native.native_retired && !channel.native.owned) {
        const ws63_iob_slot_trace *s=&phy.slot;
        osal_printk("[AUDIOPCM] SLOT_SPAN version=1 generation=%u epoch=%u handle=%u installation=%u result=%d before=%u after=%u first=%u last=%u check=%u differences=%u invalid=%u side=%u event=%u field=%u value=%u first91=%u last91=%u irq=0\r\n",
            phy.generation,epoch,phy.handle,s->installation,phr,s->before,s->after,s->first,s->last,s->last_check,
            s->differences,s->invalid,s->bad_side,s->bad_group,s->bad_field,s->bad_value,s->first91,s->last91);
    }
#endif
    const ws63_iob_publication_observation *o=&b->publication;
    osal_printk("[AUDIOPCM] PUBLICATION_GUARD generation=%u epoch=%u result=%d checks=%u stage=%u published=%u expected_ref=%u current_ref=%u anchor=%u clock=%u lead=%u expected_coarse=%u expected_fine=%u projected_coarse=%u projected_fine=%u irq=%d\r\n",
        generation,epoch,b->admission,o->checks,o->stage,o->published,o->expected_reference,
        o->current_reference,o->anchor,o->clock,o->lead,o->expected_coarse,o->expected_fine,
        o->projected_coarse,o->projected_fine,osal_in_interrupt());
    const ws63_iob_reference_precheck *pre=&b->precheck;
    osal_printk("[AUDIOPCM] PRECONSTRUCT_REFERENCE version=1 generation=%u epoch=%u result=%d reason=%u expected_ref=%u current_ref=%u expected_coarse=%u expected_fine=%u projected_coarse=%u projected_fine=%u final_reason=%u irq=0\r\n",
        generation,epoch,pre->result,pre->reason,pre->expected_reference,pre->current_reference,
        pre->expected_coarse,pre->expected_fine,pre->projected_coarse,pre->projected_fine,o->reason);
    const ws63_iob_reference_precheck *retry=&channel.native.first_reference_retry;
    osal_printk("[AUDIOPCM] PRECONSTRUCT_RETRY version=1 generation=%u epoch=%u count=%u first_result=%d first_reason=%u expected_ref=%u current_ref=%u expected_coarse=%u expected_fine=%u projected_coarse=%u projected_fine=%u irq=0\r\n",
        generation,epoch,channel.native.reference_retries,retry->result,retry->reason,
        retry->expected_reference,retry->current_reference,retry->expected_coarse,retry->expected_fine,
        retry->projected_coarse,retry->projected_fine);
}
#endif
#ifdef WS63_AUDIO_VENDOR_INSTALL
void audio_service_session_vendor_retired_report(uint32_t generation,uint32_t epoch)
{
    if(!osal_in_interrupt() && generation && epoch && channel.generation==generation &&
       channel.native.epoch==epoch && !channel.native.owned && channel.native.native_retired &&
       channel.native.state==WS63_CHANNEL_CLOSED && !channel.tx_open && !channel.rx.initialized)
        phy_report_once();
}
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
#ifdef WS63_AUDIO_PCM_SOURCE_JOBS
static ws63_source_job_stats source_job_stats;
static ws63_source_job_sample source_job_row;
static __attribute__((noinline)) void source_job_report(void)
{
    audio_result r=ws63_native_work_source_read(0,&source_job_stats,NULL);
    const ws63_source_job_stats *s=&source_job_stats;
    osal_printk("[AUDIOPCM] SOURCE_JOB_SCOPE result=%d version=" WS63_SOURCE_JOB_VERSION_TEXT " parent=%u generation=%u budget_us=%u marks=%u completed=%u overrun=%u rejected=%u clock_errors=%u samples=%u saturated=%u setup_result=%d max_job_us=%llu max_callback_us=%llu capacity=4 irq=0\r\n",
        r,s->parent,s->generation,s->budget_us,s->marks,s->completed,s->overrun,s->rejected,s->clock_errors,
        s->samples,s->saturated,s->setup_result,(unsigned long long)s->max_job_us,(unsigned long long)s->max_callback_us);
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
    static ws63_host_continuation_stats continuation;
    audio_result continuation_read=ws63_native_work_continuation_read(&continuation);
    const ws63_host_continuation_stats *h=&continuation;
    osal_printk("[AUDIOPCM] HOST_CONTINUATION version=1 parent=%u read=%d checks=%u posted=%u executed=%u cancelled=%u deferred=%u stale=%u inline=%u overflow=%u deadline=%u receive=%u control=%u queued=%u epoch=%u limit=1 scope=boot-native-work irq=0\r\n",
        channel.generation,continuation_read,h->checks,h->posted,h->executed,h->cancelled,h->deferred,h->stale,
        h->inline_refused,h->overflow,h->deadline,h->receive,h->control,h->queued,h->epoch);
#endif
    if(r!=AUDIO_OK)return;
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    osal_printk("[AUDIOPCM] RELAY_JOB_SCOPE version=1 parent=%u generation=%u max_producer_us=%llu max_producer_to_host_us=%llu total=due-to-Host-return host=original-callback irq=0\r\n",
        s->parent,s->generation,(unsigned long long)s->max_producer_us,(unsigned long long)s->max_producer_to_host_us);
#endif
#ifdef WS63_AUDIO_PCM_POST_PHASES
    osal_printk("[AUDIOPCM] SOURCE_POST_SCOPE version=1 parent=%u generation=%u attempts=%u submit_returns=%u flush_returns=%u invalid=%u max_generation_us=%llu max_submit_us=%llu max_before_flush_us=%llu max_flush_us=%llu irq=0\r\n",
        s->parent,s->generation,s->phase_attempts,s->phase_submitted,s->phase_flushed,s->phase_invalid,
        (unsigned long long)s->max_generation_us,(unsigned long long)s->max_submit_us,(unsigned long long)s->max_before_flush_us,(unsigned long long)s->max_flush_us);
#endif
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
    osal_printk("[AUDIOPCM] SOURCE_FLUSH_SCOPE version=1 parent=%u generation=%u completed=%u profiled=%u partial=%u invalid=%u samples=%u capacity=4 omitted=%u max_backend_us=%llu max_tx_us=%llu max_rx_us=%llu max_tail_us=%llu extra_clocks=3 pre_tx_ingress=%u scope=same-source-flush-wall-not-CPU irq=0\r\n",
        s->parent,s->generation,s->completed,s->flush_profiled,s->flush_partial,s->flush_invalid,s->samples,
        s->completed-s->samples,(unsigned long long)s->max_flush_part_us[0],(unsigned long long)s->max_flush_part_us[1],
        (unsigned long long)s->max_flush_part_us[2],(unsigned long long)s->max_flush_part_us[3],
#ifdef WS63_AUDIO_PCM_PRE_TX_INGRESS
        1u
#else
        0u
#endif
        );
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    osal_printk("[AUDIOPCM] SOURCE_PARTIAL_SCOPE version=1 parent=%u generation=%u seen=%u samples=%u overflow=%u capacity=4 irq=0\r\n",
        s->parent,s->generation,s->flush_partial,s->partial_samples,s->partial_overflow);
    for(unsigned i=0;i<s->partial_samples && i<WS63_SOURCE_JOB_SAMPLES;i++) {
        static ws63_source_partial partial;
        audio_result read=ws63_native_work_source_partial_read(i,&partial);
        const ws63_source_partial *p=&partial;
        osal_printk("[AUDIOPCM] SOURCE_PARTIAL_SAMPLE version=1 slot=%u read=%d parent=%u generation=%u index=%u ticket=%u post=%u valid=%u steps=%u mask=%u result=%d flush_result=%d due_us=%llu generated_us=%llu host_enter_us=%llu host_exit_us=%llu"
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
            " host_claim_us=%llu"
#endif
            " irq=0\r\n",
            i,read,p->parent,p->generation,p->index,p->ticket,p->post,p->valid,p->steps,p->mask,p->result,p->flush_result,
            (unsigned long long)p->due_us,(unsigned long long)p->generated_us,
            (unsigned long long)p->host_enter_us,(unsigned long long)p->host_exit_us
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
            ,(unsigned long long)p->host_claim_us
#endif
            );
    }
#endif
#endif
    for(unsigned i=0;i<s->samples && i<WS63_SOURCE_JOB_SAMPLES;i++) {
        r=ws63_native_work_source_read(i,&source_job_stats,&source_job_row);if(r!=AUDIO_OK)break;
#ifdef WS63_AUDIO_PCM_POST_TX_COST
        static ws63_post_tx_cost cost_row;
        audio_result cost_read=ws63_native_work_post_tx_cost_read(i,&cost_row);
        const ws63_post_tx_cost *v=&cost_row;const ws63_irq_cost *c=&v->cost;
        osal_printk("[AUDIOPCM] POST_TX_COST_OWNER version=1 slot=%u parent=%u generation=%u index=%u ticket=%u post=%u read=%d started=%u finished=%u begin_result=%d end_result=%d scope=pre-RX-TX-return-to-Host-return irq=0\r\n",
            i,v->parent,v->generation,v->index,v->ticket,v->post,cost_read,v->started,v->finished,v->begin_result,v->end_result);
        osal_printk("[AUDIOPCM] POST_TX_COST version=1 slot=%u parent=%u generation=%u ticket=%u result=%d valid=%u begin_us=%llu end_us=%llu total_us=%llu irq=0\r\n",
            i,v->parent,v->generation,v->ticket,v->end_result,c->valid,(unsigned long long)c->begin_us,(unsigned long long)c->end_us,(unsigned long long)c->total_us);
        osal_printk("[AUDIOPCM] POST_TX_COST_MAX version=1 slot=%u parent=%u generation=%u ticket=%u calls=%u completed=%u nested=%u depth=%u errors=%u overflow=%u number=%u handler=%u begin_us=%llu end_us=%llu irq=0\r\n",
            i,v->parent,v->generation,v->ticket,c->calls,c->completed,c->nested,c->maximum_depth,c->errors,c->overflow,
            c->maximum_irq,c->maximum_handler,(unsigned long long)c->maximum_begin_us,(unsigned long long)c->maximum_end_us);
        osal_printk("[AUDIOPCM] POST_TX_COST_TASK version=1 slot=%u parent=%u generation=%u ticket=%u switches=%u away_us=%llu number=%u begin_us=%llu end_us=%llu irq=0\r\n",
            i,v->parent,v->generation,v->ticket,c->switches,(unsigned long long)c->away_us,c->maximum_task,(unsigned long long)c->task_begin_us,(unsigned long long)c->task_end_us);
#endif
        const ws63_source_job_sample *p=&source_job_row;
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
        const ws63_source_release *release=&p->release;
        osal_printk("[AUDIOPCM] SOURCE_RELEASE version=%u slot=%u parent=%u generation=%u index=%u ticket=%u post=%u timer_generation=%u timer_token=%u timer_serial=%u flags=%u cache_evicted=%u timer_due_us=%llu fired_us=%llu scope=first-retained-IRQ-for-source-target-not-causal irq=0\r\n",
            WS63_SOURCE_RELEASE_VERSION,i,p->parent,p->generation,p->index,p->ticket,p->post,release->generation,release->token,
            release->serial,release->flags,release->cache_evicted,(unsigned long long)release->due_us,(unsigned long long)release->fired_us);
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
        osal_printk("[AUDIOPCM] SOURCE_DISPATCH version=1 slot=%u parent=%u generation=%u index=%u ticket=%u post=%u entry_us=%llu id=%u handler=%u flags=%u scope=active-OsIntHandle-timer1-not-physical-IRQ irq=0\r\n",
            i,p->parent,p->generation,p->index,p->ticket,p->post,(unsigned long long)release->entered_us,
            release->irq_id,release->irq_handler,release->entry_flags);
        osal_printk("[AUDIOPCM] SOURCE_ARM version=1 slot=%u parent=%u generation=%u index=%u ticket=%u post=%u timer_generation=%u timer_token=%u timer_due_us=%llu begin_us=%llu return_us=%llu wait_us=%u flags=%u scope=same-successful-start-not-HW-install irq=0\r\n",
            i,p->parent,p->generation,p->index,p->ticket,p->post,release->generation,release->token,
            (unsigned long long)release->due_us,(unsigned long long)release->arm_begin_us,
            (unsigned long long)release->arm_return_us,release->arm_wait_us,release->arm_flags);
#endif
#endif
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
        osal_printk("[AUDIOPCM] RELAY_JOB_SAMPLE version=1 slot=%u parent=%u generation=%u post=%u index=%u ticket=%u producer_enter_us=%llu producer_exit_us=%llu"
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
            " host_claim_us=%llu"
#endif
            " irq=0\r\n",
            i,p->parent,p->generation,p->post,p->index,p->ticket,
            (unsigned long long)p->producer_enter_us,(unsigned long long)p->producer_exit_us
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
            ,(unsigned long long)p->host_claim_us
#endif
            );
#endif
        osal_printk("[AUDIOPCM] SOURCE_JOB_SAMPLE slot=%u parent=%u generation=%u index=%u ticket=%u post=%u due_us=%llu generated_us=%llu host_enter_us=%llu host_exit_us=%llu valid=%u result=%d irq=0\r\n",
            i,p->parent,p->generation,p->index,p->ticket,p->post,(unsigned long long)p->due_us,
            (unsigned long long)p->generated_us,(unsigned long long)p->host_enter_us,(unsigned long long)p->host_exit_us,p->valid,p->result);
#ifdef WS63_AUDIO_PCM_POST_PHASES
        osal_printk("[AUDIOPCM] SOURCE_POST_SAMPLE version=1 slot=%u parent=%u generation=%u post=%u index=%u ticket=%u mask=%u generation_enter_us=%llu submit_enter_us=%llu submitted_us=%llu flush_enter_us=%llu flush_return_us=%llu flush_result=%d irq=0\r\n",
            i,p->parent,p->generation,p->post,p->index,p->ticket,p->phase_mask,(unsigned long long)p->generation_enter_us,
            (unsigned long long)p->submit_enter_us,(unsigned long long)p->submitted_us,
            (unsigned long long)p->flush_enter_us,(unsigned long long)p->flush_return_us,p->flush_result);
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
        osal_printk("[AUDIOPCM] SOURCE_FLUSH_SAMPLE version=1 slot=%u parent=%u generation=%u post=%u index=%u ticket=%u steps=%u error=%u backend_us=%llu tx_us=%llu rx_us=%llu irq=0\r\n",
            i,p->parent,p->generation,p->post,p->index,p->ticket,p->flush_steps,p->flush_error,
            (unsigned long long)p->flush_step_us[0],(unsigned long long)p->flush_step_us[1],(unsigned long long)p->flush_step_us[2]);
#endif
#endif
    }
}
#endif
static __attribute__((noinline)) void service_wake_report(void)
{
    static ws63_native_work_wake_stats stats;
    static ws63_native_work_wake_sample row;
    audio_result r=ws63_native_work_wake_read(0,&stats,NULL);
    osal_printk("[AUDIOPCM] WAKE_SCOPE result=%d version=1 samples=%u seen=%u overflow=%u invalid=%u clock_errors=%u capacity=16 irq=0\r\n",
        r,stats.samples,stats.seen,stats.overflow,stats.invalid,stats.clock_errors);
    if(r!=AUDIO_OK)return;
    for(unsigned i=0;i<stats.samples && i<WS63_WORK_WAKE_SAMPLES;i++) {
        r=ws63_native_work_wake_read(i,&stats,&row);if(r!=AUDIO_OK)break;
        osal_printk("[AUDIOPCM] WAKE_SAMPLE slot=%u generation=%u token=%u post=%u state=%u joined=%u due_us=%llu fired_us=%llu enqueue_begin_us=%llu enqueue_end_us=%llu host_enter_us=%llu host_exit_us=%llu cancel_us=%llu irq=0\r\n",
            i,row.generation,row.token,row.post,row.state,row.joined_existing,(unsigned long long)row.due_us,
            (unsigned long long)row.fired_us,(unsigned long long)row.enqueue_begin_us,(unsigned long long)row.enqueue_end_us,
            (unsigned long long)row.host_enter_us,(unsigned long long)row.host_exit_us,(unsigned long long)row.cancel_us);
    }
}
#ifdef WS63_AUDIO_PCM_R1_FAILURES
#ifdef WS63_AUDIO_PCM_SCHEDULE_TRACE
static __attribute__((noinline)) void schedule_report(void)
{
    /* Native media is retired. End ownership before slow UART output; frozen
     * records have permanent lifetime and cannot be overwritten by a restart. */
    audio_result end=ws63_schedule_trace_end();ws63_schedule_stats stats={0};
    audio_result result=ws63_schedule_trace_stats(&stats);
    osal_printk("[AUDIOPCM] SCHEDULE_SCOPE version=1 result=%d end=%d installed=%u active=%u calls=%u seen=%u invalid=%u clock_errors=%u reentered=%u saturated=%u installations=%u removals=%u lost=%u snapshots=%u omitted=%u begin_result=%d end_result=%d max_hook_us=%llu max_capture_us=%llu capacity=16 irq=0\r\n",
        result,end,stats.installed,stats.active,stats.calls,stats.seen,stats.invalid,stats.clock_errors,stats.reentered,
        stats.saturated,stats.installations,stats.removals,stats.lost,stats.snapshots,stats.omitted,stats.begin_result,
        stats.end_result,(unsigned long long)stats.maximum_hook_us,(unsigned long long)stats.maximum_capture_us);
    for(unsigned slot=0;slot<channel.r1_failures.used;slot++) {
        const ws63_r1_failure_sample *p=&channel.r1_failures.sample[slot];
        const ws63_schedule_frozen *f=ws63_schedule_trace_frozen(p->schedule_handle);
        osal_printk("[AUDIOPCM] R1_SCHEDULE slot=%u result=%d handle=%u parent=%u generation=%u epoch=%u ordinal=%u irq=0\r\n",
            slot,p->schedule_result,p->schedule_handle,p->parent,p->generation,p->epoch,p->ordinal);
        if(!f)continue;
        osal_printk("[AUDIOPCM] SCHEDULE_FROZEN handle=%u parent=%u generation=%u epoch=%u ordinal=%u installation=%u seen=%u count=%u active=%u due_us=%llu observed_us=%llu begin_us=%llu end_us=%llu irq=0\r\n",
            p->schedule_handle,f->parent,f->generation,f->epoch,f->ordinal,f->installation,f->seen,f->count,f->active,
            (unsigned long long)f->due_us,(unsigned long long)f->observed_us,(unsigned long long)f->capture_begin_us,
            (unsigned long long)f->capture_end_us);
        for(unsigned i=0;i<f->count;i++) {
            const ws63_schedule_event *e=&f->events[i];
            osal_printk("[AUDIOPCM] SCHEDULE_SWITCH handle=%u index=%u sequence=%u observed_us=%llu old=%u new=%u old_priority=%u new_priority=%u old_entry=%u new_entry=%u flags=%u irq=0\r\n",
                p->schedule_handle,i,e->sequence,(unsigned long long)e->observed_us,e->old_tid,e->new_tid,
                e->old_priority,e->new_priority,e->old_entry,e->new_entry,e->flags);
        }
    }
}
#endif
static __attribute__((noinline)) void r1_failure_report(void)
{
    const ws63_r1_failure_trace *t=&channel.r1_failures;
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
    osal_printk("[AUDIOPCM] DUE_GUARD_SCOPE version=1 parent=%u generation=%u started=%u clock_errors=%u saturated=%u phases=6 scope=owned-held-rx-wall-boundaries irq=0\r\n",
        channel.generation,channel.stream_generation,channel.due_guard.started,channel.due_guard.clock_errors,channel.due_guard.saturated);
#endif
#ifdef WS63_AUDIO_PCM_HOST_STAGES
#ifdef WS63_AUDIO_PCM_CONTROL_DUE
    osal_printk("[AUDIOPCM] HOST_STAGE_POLICY version=2 sites=24 scope=current-owned-post-last-boundary irq=0\r\n");
#else
    osal_printk("[AUDIOPCM] HOST_STAGE_POLICY version=1 sites=22 scope=current-owned-post-last-boundary irq=0\r\n");
#endif
#endif
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    static ws63_relay_stats relay;
    audio_result rr=ws63_native_work_relay_read(&relay);
    osal_printk("[AUDIOPCM] RELAY_SCOPE result=%d version=1 relay_tid=%u host_tid=%u relay_initial_priority=%u host_initial_priority=%u relay_priority=%u host_priority=%u waits=%u clock_errors=%u saturated=%u irq=0\r\n",
        rr,relay.relay_tid,relay.host_tid,relay.relay_initial_priority,relay.host_initial_priority,
        relay.relay_priority,relay.host_priority,relay.waits,relay.clock_errors,relay.saturated);
#endif
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
    osal_printk("[AUDIOPCM] R1_FAILURE_SCOPE version=2 parent=%u generation=%u seen=%u admission_late=%u dispatch_late=%u incomplete=%u samples=%u omitted=%u saturated=%u invalid=%u epochs=%u epoch=%u native_epoch=%u epoch_seen=%u query_errors=%u epoch_query_errors=%u capacity=4 irq=0\r\n",
        channel.generation,channel.stream_generation,t->seen,t->count[0],t->count[1],t->count[2],t->used,
        t->omitted,t->saturated,t->invalid,t->epochs,t->epoch,channel.rx_epoch,t->epoch_seen,t->count[3],t->epoch_count[3]);
#else
    osal_printk("[AUDIOPCM] R1_FAILURE_SCOPE version=1 parent=%u generation=%u seen=%u admission_late=%u dispatch_late=%u incomplete=%u samples=%u omitted=%u saturated=%u invalid=%u epochs=%u epoch=%u native_epoch=%u epoch_seen=%u capacity=4 irq=0\r\n",
        channel.generation,channel.stream_generation,t->seen,t->count[0],t->count[1],t->count[2],t->used,
        t->omitted,t->saturated,t->invalid,t->epochs,t->epoch,channel.rx_epoch,t->epoch_seen);
#endif
#ifdef WS63_AUDIO_PCM_RX_ADMISSION_TRACE
    unsigned chain_captured=0,chain_invalid=0;
    for(unsigned i=0;i<t->used && i<4;i++)if(t->sample[i].rx_chain.present) {
        ++chain_captured;if(!t->sample[i].rx_chain.time_valid)++chain_invalid;
    }
    osal_printk("[AUDIOPCM] R1_RX_CHAIN_SCOPE version=1 parent=%u admission_late=%u captured=%u omitted=%u invalid=%u capacity=4 irq=0\r\n",
        channel.generation,t->count[0],chain_captured,t->count[0]>=chain_captured?t->count[0]-chain_captured:0,chain_invalid);
#endif
    for(unsigned i=0;i<t->used && i<4;i++) {
        const ws63_r1_failure_sample *p=&t->sample[i];const audio_periodic_failure *f=&p->failure;
        osal_printk("[AUDIOPCM] R1_FAILURE_SAMPLE slot=%u parent=%u generation=%u epoch=%u ordinal=%u kind=%u group=%llu due_us=%llu deadline_us=%llu observed_us=%llu length=%u status=%u complete_us=%llu held_us=%llu irq=0\r\n",
            i,p->parent,p->generation,p->epoch,p->ordinal,f->kind,(unsigned long long)f->group,
            (unsigned long long)f->delivery,(unsigned long long)f->deadline,(unsigned long long)f->observed,f->length,f->status,
            (unsigned long long)f->complete_us,(unsigned long long)f->held_us);
        osal_printk("[AUDIOPCM] R1_FAILURE_CONTEXT version=1 slot=%u parent=%u generation=%u epoch=%u ordinal=%u projection=%u protocol_tick=%u protocol_fine_us=%u earliest_us=%llu latest_us=%llu mapping=%u schedule_epoch=%u bound_verified=0 irq=0\r\n",
            i,p->parent,p->generation,p->epoch,p->ordinal,f->projection.kind,
            f->projection.protocol_tick,f->projection.protocol_fine_us,
            (unsigned long long)f->projection.earliest_us,(unsigned long long)f->projection.latest_us,
            f->projection.mapping_sequence,f->projection.schedule_epoch);
#ifdef WS63_AUDIO_PCM_RX_ADMISSION_TRACE
        if(p->rx_chain.present) {
            const ws63_rx_admission_sample *c=&p->rx_chain;
            osal_printk("[AUDIOPCM] R1_RX_CHAIN version=1 slot=%u parent=%u generation=%u epoch=%u ordinal=%u native_parent=%u native_rx_epoch=%u handle=%u event=%u sed_group=%u air_control=%u native_base=%llu enqueue_before_us=%llu enqueue_after_us=%llu dequeued_us=%llu preproject_us=%llu projected_us=%llu time_valid=%u irq=0\r\n",
                i,p->parent,p->generation,p->epoch,p->ordinal,c->native_parent,c->native_rx_epoch,c->handle,c->event,c->sed_group,c->air_control,
                (unsigned long long)c->native_base,(unsigned long long)c->enqueue_before_us,(unsigned long long)c->enqueue_after_us,
                (unsigned long long)c->dequeued_us,(unsigned long long)c->preproject_us,(unsigned long long)c->projected_us,c->time_valid);
#ifdef WS63_RX_WAKE_TRACE
            const ws63_rx_wake_trace *w=&c->wake;
            osal_printk("[AUDIOPCM] R1_RX_WAKE version=1 slot=%u parent=%u generation=%u epoch=%u ordinal=%u group=%llu notify_token=%u notify_post=%u dirty=%u state=%u route=%u take_token=%u take_post=%u reserve_us=%llu coalesced=%u prepare_kicks=%u cancelled=%u valid=%u irq=0\r\n",
                i,p->parent,p->generation,p->epoch,p->ordinal,(unsigned long long)f->group,
                w->notify_token,w->notify_post,w->dirty,w->state,w->route,w->take_token,w->take_post,
                (unsigned long long)w->reserve_us,w->coalesced,w->prepare_kicks,w->cancelled,w->valid);
#ifdef WS63_RX_NOTIFY_STAGE
            osal_printk("[AUDIOPCM] R1_RX_NOTICE version=1 slot=%u parent=%u generation=%u epoch=%u ordinal=%u group=%llu notify_token=%u notify_post=%u stage_version=%u notify_stage=%u notify_age_us=%u irq=0\r\n",
                i,p->parent,p->generation,p->epoch,p->ordinal,(unsigned long long)f->group,
                w->notify_token,w->notify_post,WS63_HOST_STAGE_VERSION,c->notify_stage,c->notify_age_us);
#endif
#ifdef WS63_AUDIO_PCM_HOST_WALL
            const ws63_reserve_irq *gap=&p->host.gap;
            /* Cold report only. Keep the extra raw counters in their own bounded line. */
            const ws63_irq_parts *x=&gap->exit_parts,*r=&gap->reserve_parts;
            osal_printk("[AUDIOPCM] R1_RX_GAP version=2 slot=%u parent=%u generation=%u epoch=%u ordinal=%u group=%llu prior_parent=%u prior_gen=%u exit_token=%u reserve_token=%u exit_irq_us=%u reserve_irq_us=%u irq=0\r\n",
                i,p->parent,p->generation,p->epoch,p->ordinal,(unsigned long long)f->group,
                gap->parent,gap->generation,gap->exit_token,gap->reserve_token,gap->exit_irq_us,gap->reserve_irq_us);
            osal_printk("[AUDIOPCM] R1_IRQ_PART version=1 slot=%u parent=%u generation=%u exit=%u reserve=%u x47=%u x27=%u xo=%u xn=%u r47=%u r27=%u ro=%u rn=%u irq=0\r\n",
                i,p->parent,p->generation,gap->exit_token,gap->reserve_token,
                x->gle_us,x->timer1_us,x->other_us,x->completed,r->gle_us,r->timer1_us,r->other_us,r->completed);
            const ws63_entry_irq *e=&c->entry;
            osal_printk("[AUDIOPCM] R1_ENTRY_IRQ version=1 slot=%u parent=%u generation=%u epoch=%u ordinal=%u group=%llu post=%u token=%u at_us=%llu total=%u gle=%u timer=%u other=%u n=%u irq=0\r\n",
                i,p->parent,p->generation,p->epoch,p->ordinal,(unsigned long long)f->group,
                e->post,e->token,(unsigned long long)e->at_us,e->total_us,
                e->parts.gle_us,e->parts.timer1_us,e->parts.other_us,e->parts.completed);
#endif
#endif
        }
#endif
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
        const ws63_due_guard_sample *g=&p->due_guard;
        osal_printk("[AUDIOPCM] R1_DUE_GUARD version=1 slot=%u serial=%u steps=%u active=%u clock_error=%u p1=%llu p2=%llu p3=%llu p4=%llu p5=%llu p6=%llu irq=0\r\n",
            i,g->serial,g->steps,g->active,g->clock_error,(unsigned long long)g->phase_us[0],
            (unsigned long long)g->phase_us[1],(unsigned long long)g->phase_us[2],(unsigned long long)g->phase_us[3],
            (unsigned long long)g->phase_us[4],(unsigned long long)g->phase_us[5]);
#endif
        const ws63_host_snapshot *h=&p->host;
#ifdef WS63_AUDIO_PCM_HOST_HISTORY
        const ws63_host_stage_history *history=&h->history;
        osal_printk("[AUDIOPCM] R1_STAGE_HISTORY version=1 slot=%u parent=%u generation=%u epoch=%u ordinal=%u post=%u history_post=%u enter_us=%llu captured_us=%llu seen=%u used=%u errors=%u irq=0\r\n",
            i,p->parent,p->generation,p->epoch,p->ordinal,h->post,history->post,
            (unsigned long long)h->host_enter_us,(unsigned long long)h->captured_us,
            history->seen,history->used,history->errors);
        for(unsigned j=0;j<history->used && j<WS63_HOST_HISTORY_POINTS;j++) {
            const ws63_host_stage_point *point=&history->points[j];
            osal_printk("[AUDIOPCM] R1_STAGE_POINT version=1 slot=%u i=%u stage=%u at_us=%llu mark=%u irq=0\r\n",
                i,j,point->stage,(unsigned long long)point->at_us,point->mark);
        }
#endif
#ifdef WS63_AUDIO_PCM_HOST_STAGES
        osal_printk("[AUDIOPCM] R1_HOST_STAGE version=1 slot=%u post=%u stage=%u begin_us=%llu marks=%u errors=%u irq=0\r\n",
            i,h->stage_post,h->stage,(unsigned long long)h->stage_begin_us,h->stage_marks,h->stage_errors);
#endif
        osal_printk("[AUDIOPCM] R1_FAILURE_HOST slot=%u result=%d captured_us=%llu post=%u running=%u pending=%u dirty=%u enqueue_begin_us=%llu enqueue_end_us=%llu host_enter_us=%llu previous_post=%u previous_exit_us=%llu irq=0\r\n",
            i,p->host_result,(unsigned long long)h->captured_us,h->post,h->running,h->pending,h->dirty,
            (unsigned long long)h->enqueue_begin_us,(unsigned long long)h->enqueue_end_us,
            (unsigned long long)h->host_enter_us,h->previous_post,(unsigned long long)h->previous_exit_us);
#ifdef WS63_AUDIO_PCM_POST_PHASES
        const ws63_source_job_sample *j=&h->source;
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
        osal_printk("[AUDIOPCM] R1_RELAY_JOB version=1 slot=%u post=%u kind=%u source_post=%u parent=%u generation=%u index=%u ticket=%u producer_enter_us=%llu producer_exit_us=%llu"
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
            " host_claim_us=%llu"
#endif
            " irq=0\r\n",
            i,h->post,h->source_kind,j->post,j->parent,j->generation,j->index,j->ticket,
            (unsigned long long)j->producer_enter_us,(unsigned long long)j->producer_exit_us
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
            ,(unsigned long long)j->host_claim_us
#endif
            );
#endif
        osal_printk("[AUDIOPCM] R1_SOURCE_POST version=1 slot=%u post=%u kind=%u source_post=%u parent=%u generation=%u index=%u ticket=%u mask=%u due_us=%llu generation_enter_us=%llu generated_us=%llu submit_enter_us=%llu submitted_us=%llu flush_enter_us=%llu flush_return_us=%llu host_enter_us=%llu host_exit_us=%llu valid=%u submit_result=%d flush_result=%d irq=0\r\n",
            i,h->post,h->source_kind,j->post,j->parent,j->generation,j->index,j->ticket,j->phase_mask,
            (unsigned long long)j->due_us,(unsigned long long)j->generation_enter_us,(unsigned long long)j->generated_us,
            (unsigned long long)j->submit_enter_us,(unsigned long long)j->submitted_us,
            (unsigned long long)j->flush_enter_us,(unsigned long long)j->flush_return_us,
            (unsigned long long)j->host_enter_us,(unsigned long long)j->host_exit_us,j->valid,j->result,j->flush_result);
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
        osal_printk("[AUDIOPCM] R1_SOURCE_FLUSH version=1 slot=%u post=%u kind=%u source_post=%u parent=%u generation=%u index=%u ticket=%u steps=%u error=%u backend_us=%llu tx_us=%llu rx_us=%llu irq=0\r\n",
            i,h->post,h->source_kind,j->post,j->parent,j->generation,j->index,j->ticket,j->flush_steps,j->flush_error,
            (unsigned long long)j->flush_step_us[0],(unsigned long long)j->flush_step_us[1],(unsigned long long)j->flush_step_us[2]);
#endif
#endif
        const ws63_deadline_snapshot *d=&p->timer;
        osal_printk("[AUDIOPCM] R1_FAILURE_TIMER slot=%u result=%d generation=%u token=%u active=%u armed=%u fault=%u due_us=%llu armed_us=%llu fire_generation=%u fire_token=%u fire_due_us=%llu fire_us=%llu arm_origin=%u fire_origin=%u irq=0\r\n",
            i,p->timer_result,d->generation,d->token,d->active,d->armed,d->fault,(unsigned long long)d->due_us,
            (unsigned long long)d->armed_us,d->fire_generation,d->fire_token,(unsigned long long)d->fire_due_us,
            (unsigned long long)d->fire_us,d->arm_origin,d->fire_origin);
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
        osal_printk("[AUDIOPCM] R1_RELAY_HOST slot=%u post=%u relay_tid=%u relay_priority=%u host_priority=%u wait_sequence=%u wait_begin_us=%llu wait_return_us=%llu wait_result=%d irq=0\r\n",
            i,h->post,h->relay_tid,h->relay_priority,h->host_priority,h->wait_sequence,
            (unsigned long long)h->wait_begin_us,(unsigned long long)h->wait_return_us,h->wait_result);
        osal_printk("[AUDIOPCM] R1_RELAY_TIMER slot=%u generation=%u token=%u fire_token=%u fire_tid=%u fire_priority=%u fire_irq=%u notify_begin_us=%llu notify_return_us=%llu irq=0\r\n",
            i,d->generation,d->token,d->fire_token,d->fire_tid,d->fire_priority,d->fire_irq,
            (unsigned long long)d->notify_begin_us,(unsigned long long)d->notify_return_us);
#ifdef WS63_AUDIO_PCM_KERNEL_CONTEXT
        const ws63_kernel_context *k=&d->kernel;
        osal_printk("[AUDIOPCM] R1_KERNEL_CONTEXT version=1 slot=%u generation=%u fire_token=%u flags=%u tid=%u priority=%u entry=%u state=%u head=%u tail=%u free=%u cb=%u handler=%u interval=%u expiry=%u in_process=%u timer_id=%u begin_us=%llu end_us=%llu irq=0\r\n",
            i,d->fire_generation,d->fire_token,k->flags,k->tid,k->priority,k->entry,k->task_state,
            k->head,k->tail,k->free_nodes,k->cb,k->handler,k->interval,k->expiry,k->in_process,k->timer_id,
            (unsigned long long)k->begin_us,(unsigned long long)k->end_us);
#endif
#endif
    }
#ifdef WS63_AUDIO_PCM_SCHEDULE_TRACE
    schedule_report();
#endif
}
#endif
#ifdef WS63_AUDIO_PCM_CLOCK_DEADLINE
static __attribute__((noinline)) void service_clock_continuation_point(unsigned kind,unsigned slot,
    uint32_t generation,uint32_t ticket,const ws63_clock_continuation *c)
{
    osal_printk("[AUDIOPCM] SERVICE_CLOCK_CONTINUATION version=2 kind=%u slot=%u parent=%u generation=%u ticket=%u valid=%u stop=%u checked_us=%llu busy256=%u checks=%u ready=%u post_reads=%u irq=0\r\n",
        kind,slot,channel.generation,generation,ticket,c->valid,c->stop,(unsigned long long)c->checked_us,
        c->busy_at_256,c->checks,c->ready_word,c->final_reads);
}
static __attribute__((noinline)) void service_clock_rescue_point(unsigned slot,const ws63_service_clock_rescue *p)
{
    const ws63_task_clock_capture *c=&p->capture;
    osal_printk("[AUDIOPCM] SERVICE_CLOCK_RESCUE version=1 slot=%u parent=%u generation=%u ticket=%u phase=%u valid=%u time_valid=%u span_over=%u result=%d before_us=%llu after_us=%llu reference=%u latch_valid=%u initial=%u last=%u polls=%u requested=%u irq=0\r\n",
        slot,channel.generation,p->stream_generation,p->ticket,c->phase,c->valid,c->time_valid,c->span_over,c->result,
        (unsigned long long)c->before_us,(unsigned long long)c->after_us,c->reference_sequence,c->latch.valid,
        c->latch.initial,c->latch.last,c->latch.polls,c->latch.requested);
    service_clock_continuation_point(1,slot,p->stream_generation,p->ticket,&c->continuation);
}
#endif
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
static __attribute__((noinline)) void service_native_prepare_point(unsigned kind,unsigned slot,
    uint32_t stream,uint32_t ticket,audio_result read,const ws63_native_tx_attempt *a)
{
#ifdef WS63_AUDIO_PCM_INPUT_SINGLE_LOCK
    osal_printk("[AUDIOPCM] SERVICE_TX_PREPARE version=2 kind=%u slot=%u parent=%u generation=%u ticket=%u read=%d valid=%u input_enter_us=%llu input_exit_us=%llu clocks=2 scope=input-freeze-inside-native-owner irq=0\r\n",
        kind,slot,channel.generation,stream,ticket,read,a->valid,
        (unsigned long long)a->input_enter_us,(unsigned long long)a->input_exit_us);
#else
    osal_printk("[AUDIOPCM] SERVICE_TX_PREPARE version=1 kind=%u slot=%u parent=%u generation=%u ticket=%u read=%d valid=%u input_enter_us=%llu input_exit_us=%llu clocks=2 scope=task-wall-includes-IRQ-restore irq=0\r\n",
        kind,slot,channel.generation,stream,ticket,read,a->valid,
        (unsigned long long)a->input_enter_us,(unsigned long long)a->input_exit_us);
#endif
}
#endif
static __attribute__((noinline)) void service_native_rejection_point(unsigned slot,const ws63_service_timing_rejection *p)
{
    const ws63_native_tx_attempt *a=&p->native;
    osal_printk("[AUDIOPCM] SERVICE_REJECT_NATIVE version=1 slot=%u generation=%u source_generation=%u ticket=%u read=%d native_generation=%u native_source=%u native_ticket=%u handle=%u serial=%u valid=%u flags=%u result=%d enter_us=%llu locked_us=%llu eligible_us=%llu copied_us=%llu published_us=%llu unlock_us=%llu irq=0\r\n",
        slot,channel.generation,p->source_generation,p->ticket,p->native_read,a->generation,a->source_generation,a->ticket,a->handle,a->serial,a->valid,a->flags,a->result,
        (unsigned long long)a->enter_us,(unsigned long long)a->locked_us,(unsigned long long)a->eligible_us,
        (unsigned long long)a->copied_us,(unsigned long long)a->published_us,(unsigned long long)a->unlock_us);
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    service_native_prepare_point(1,slot,p->source_generation,p->ticket,p->native_read,a);
#endif
}
#endif
#ifdef WS63_AUDIO_PCM_IRQ_QUEUE
static __attribute__((noinline,cold)) void service_irq_queue_report(unsigned kind,unsigned slot,
    uint32_t generation,uint32_t ticket,const ws63_irq_cost *c,audio_result result)
{
    const ws63_irq_queue *q=&c->maximum_queue;
    osal_printk("[AUDIOPCM] SERVICE_IRQ_QUEUE version=1 kind=%u slot=%u parent=%u generation=%u ticket=%u result=%d number=%u handler=%u begin_us=%llu end_us=%llu state=%u head=%u offset=%u em_bytes=%u capacity=%u index_before=%u index_after=%u word0_before=%u word1_before=%u word0_after=%u word1_after=%u callback_before=%u callback_after=%u clocks=0 scope=outer-hook-head-not-dispatch-count irq=0\r\n",
        kind,slot,channel.generation,generation,ticket,result,c->maximum_irq,c->maximum_handler,
        (unsigned long long)c->maximum_begin_us,(unsigned long long)c->maximum_end_us,
        q->state,q->head,q->offset,q->em_bytes,q->capacity,q->before_index,q->after_index,
        q->before0,q->before1,q->after0,q->after1,q->callback_before,q->callback_after);
#ifdef WS63_AUDIO_PCM_IRQ_IOB_SPAN
    const ws63_irq_iob_span *iob=&c->maximum_iob_span;
    osal_printk("[AUDIOPCM] SERVICE_IRQ_IOB_SPAN version=1 kind=%u slot=%u parent=%u generation=%u ticket=%u calls=%u handle=%u event=%u begin_us=%llu delegate_us=%llu end_us=%llu result=%d irq=0\r\n",
        kind,slot,channel.generation,generation,ticket,iob->calls,iob->handle,iob->event,
        (unsigned long long)iob->begin_us,(unsigned long long)iob->delegate_us,
        (unsigned long long)iob->end_us,iob->result);
#endif
#ifdef WS63_AUDIO_NATIVE_PERIOD_IRQ_CLOCK
    const ws63_irq_entry_span *span=&c->maximum_entry_span;
    osal_printk("[AUDIOPCM] SERVICE_IRQ_ENTRY_CLOCK version=1 kind=%u slot=%u parent=%u generation=%u ticket=%u sequence=%u before_us=%llu after_us=%llu irq=0\r\n",
        kind,slot,channel.generation,generation,ticket,span->sequence,
        (unsigned long long)span->before_us,(unsigned long long)span->after_us);
#endif
}
#endif
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
static __attribute__((noinline)) void timeout_copy_point(unsigned kind,unsigned slot,
    uint32_t stream,uint32_t ticket,uint64_t query_us)
{
    if(query_us)osal_printk("[AUDIOPCM] TX_TIMEOUT_COPY_POINT version=1 kind=%u slot=%u parent=%u stream=%u ticket=%u query_us=%llu irq=0\r\n",
        kind,slot,channel.generation,stream,ticket,(unsigned long long)query_us);
}
#endif
static __attribute__((noinline)) void service_rejection_point(unsigned slot,const ws63_service_timing_rejection *p)
{
    osal_printk("[AUDIOPCM] SERVICE_REJECT slot=%u generation=%u source_generation=%u ticket=%u stage=%u flags=%u result=%d raw_result=%d current=%llu group_ticks=%u observed_us=%llu finished_us=%llu generated_us=%llu deadline_us=%llu target=%llu after_us=%llu through_us=%llu irq=0\r\n",
        slot,channel.generation,p->source_generation,p->ticket,p->stage,p->flags,p->result,p->raw_result,
        (unsigned long long)p->current,p->group_ticks,(unsigned long long)p->observed_us,
        (unsigned long long)p->finished_us,(unsigned long long)p->generated_us,(unsigned long long)p->deadline_us,
        (unsigned long long)((p->flags&4u)?p->target:0),(unsigned long long)((p->flags&4u)?p->after_us:0),
        (unsigned long long)((p->flags&4u)?p->through_us:0));
    osal_printk("[AUDIOPCM] SERVICE_SDU_RECEIPT version=1 kind=1 slot=%u parent=%u stream=%u ticket=%u before_us=%llu after_us=%llu observed_us=%llu assigned=%u target=%llu opening_us=%llu cutoff_us=%llu result=%d irq=0\r\n",
        slot,channel.generation,p->source_generation,p->ticket,(unsigned long long)p->receipt.before_us,
        (unsigned long long)p->receipt.after_us,(unsigned long long)p->observed_us,p->receipt_assigned,
        (unsigned long long)p->target,(unsigned long long)p->after_us,(unsigned long long)p->through_us,p->result);
    /* Separate versioned record preserves the historical SERVICE_REJECT ABI.
     * Only this existing fixed four-entry ledger is used, at retirement. */
    osal_printk("[AUDIOPCM] SERVICE_REJECT_FRONTIER version=1 slot=%u generation=%u source_generation=%u ticket=%u selected_us=%llu irq=0\r\n",
        slot,channel.generation,p->source_generation,p->ticket,(unsigned long long)p->selected_us);
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
    timeout_copy_point(1,slot,p->source_generation,p->ticket,p->fallback_query_us);
#endif
#ifdef WS63_AUDIO_PCM_TX_REJECT_COST
    const ws63_irq_cost *cost=&p->irq_cost;
    if(p->body_prepared_us)
        osal_printk("[AUDIOPCM] SERVICE_BODY_PREPARED version=1 kind=1 slot=%u parent=%u generation=%u ticket=%u prepared_us=%llu irq=0\r\n",
            slot,channel.generation,p->source_generation,p->ticket,(unsigned long long)p->body_prepared_us);
    osal_printk("[AUDIOPCM] SERVICE_REJECT_IRQ version=1 slot=%u parent=%u generation=%u ticket=%u result=%d valid=%u begin_us=%llu end_us=%llu total_us=%llu irq=0\r\n",
        slot,channel.generation,p->source_generation,p->ticket,p->irq_result,cost->valid,
        (unsigned long long)cost->begin_us,(unsigned long long)cost->end_us,(unsigned long long)cost->total_us);
    osal_printk("[AUDIOPCM] SERVICE_REJECT_IRQ_MAX version=1 slot=%u parent=%u generation=%u ticket=%u calls=%u completed=%u nested=%u depth=%u errors=%u overflow=%u number=%u handler=%u begin_us=%llu end_us=%llu irq=0\r\n",
        slot,channel.generation,p->source_generation,p->ticket,cost->calls,cost->completed,cost->nested,cost->maximum_depth,
        cost->errors,cost->overflow,cost->maximum_irq,cost->maximum_handler,(unsigned long long)cost->maximum_begin_us,(unsigned long long)cost->maximum_end_us);
#ifdef WS63_AUDIO_PCM_IRQ_QUEUE
    service_irq_queue_report(1,slot,p->source_generation,p->ticket,cost,p->irq_result);
#endif
    osal_printk("[AUDIOPCM] SERVICE_REJECT_TASK version=1 slot=%u parent=%u generation=%u ticket=%u switches=%u away_us=%llu number=%u begin_us=%llu end_us=%llu identity=%u entry=%u priority=%u state=%u irq=0\r\n",
        slot,channel.generation,p->source_generation,p->ticket,cost->switches,(unsigned long long)cost->away_us,cost->maximum_task,
        (unsigned long long)cost->task_begin_us,(unsigned long long)cost->task_end_us,cost->task_valid,cost->task_entry,cost->task_priority,cost->task_state);
#endif
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
    service_native_rejection_point(slot,p);
#endif
#ifdef WS63_AUDIO_PCM_CLOCK_CAPTURE
    if(p->stage==WS63_REJECT_CLOCK) {
        const ws63_task_clock_capture *c=&p->clock_capture;
        osal_printk("[AUDIOPCM] SERVICE_CLOCK_FAILURE version=" WS63_CLOCK_CAPTURE_TEXT " slot=%u parent=%u generation=%u ticket=%u phase=%u valid=%u time_valid=%u span_over=%u result=%d before_us=%llu after_us=%llu reference=%u latch_valid=%u initial=%u last=%u polls=%u requested=%u irq=0\r\n",
            slot,channel.generation,p->source_generation,p->ticket,c->phase,c->valid,c->time_valid,c->span_over,c->result,
            (unsigned long long)c->before_us,(unsigned long long)c->after_us,c->reference_sequence,c->latch.valid,
            c->latch.initial,c->latch.last,c->latch.polls,c->latch.requested);
#ifdef WS63_AUDIO_PCM_CLOCK_DEADLINE
        service_clock_continuation_point(0,slot,p->source_generation,p->ticket,&c->continuation);
#endif
    }
#endif
    if(p->flags&2u) {
        const audio_radio_task_sample *c=&p->clock;const audio_radio_reference *r=&c->reference;
        osal_printk("[AUDIOPCM] SERVICE_REJECT_CAPTURE slot=%u generation=%u before_us=%llu after_us=%llu local=%u remote=%u fine=%u irq=0\r\n",
            slot,channel.generation,(unsigned long long)c->before_us,(unsigned long long)c->after_us,
            c->local_tick,c->remote.coarse,c->remote.fine_us);
        osal_printk("[AUDIOPCM] SERVICE_REJECT_REFERENCE slot=%u generation=%u owner=%u sequence=%u event=%u remote=%u local=%u fine=%u interval=%u observed_us=%llu role=%u irq=0\r\n",
            slot,channel.generation,r->generation,r->sequence,r->event_count,r->remote_tick,r->local_tick,
            r->local_fine_us,r->interval_ticks,(unsigned long long)r->observed_us,r->role);
    }
}
static __attribute__((noinline)) void service_timing_point(unsigned slot,unsigned kind,const ws63_service_timing_sample *p)
{
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
    if(!kind)timeout_copy_point(0,slot,p->stream_generation,p->ticket,p->fallback_query_us);
#endif
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
    if(!kind) {
        const ws63_native_tx_attempt *a=&p->native;
        osal_printk("[AUDIOPCM] SERVICE_ACCEPT_FRONTIER version=1 slot=%u parent=%u generation=%u ticket=%u selected_us=%llu finished_us=%llu read=%d irq=0\r\n",
            slot,channel.generation,p->stream_generation,p->ticket,
            (unsigned long long)p->selected_us,(unsigned long long)p->finished_us,p->native_read);
        osal_printk("[AUDIOPCM] SERVICE_ACCEPT_NATIVE version=1 slot=%u generation=%u source_generation=%u ticket=%u handle=%u serial=%u valid=%u flags=%u result=%d enter_us=%llu locked_us=%llu eligible_us=%llu copied_us=%llu published_us=%llu unlock_us=%llu irq=0\r\n",
            slot,a->generation,a->source_generation,a->ticket,a->handle,a->serial,a->valid,a->flags,a->result,
            (unsigned long long)a->enter_us,(unsigned long long)a->locked_us,(unsigned long long)a->eligible_us,
            (unsigned long long)a->copied_us,(unsigned long long)a->published_us,(unsigned long long)a->unlock_us);
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
        service_native_prepare_point(0,slot,p->stream_generation,p->ticket,p->native_read,a);
#endif
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
        const ws63_irq_cost *c=&p->irq_cost;
        if(p->body_prepared_us)
            osal_printk("[AUDIOPCM] SERVICE_BODY_PREPARED version=1 kind=0 slot=%u parent=%u generation=%u ticket=%u prepared_us=%llu irq=0\r\n",
                slot,channel.generation,p->stream_generation,p->ticket,(unsigned long long)p->body_prepared_us);
        osal_printk("[AUDIOPCM] SERVICE_ACCEPT_IRQ version=1 slot=%u parent=%u generation=%u ticket=%u result=%d valid=%u begin_us=%llu end_us=%llu total_us=%llu irq=0\r\n",
            slot,c->parent,c->generation,c->ticket,p->irq_result,c->valid,
            (unsigned long long)c->begin_us,(unsigned long long)c->end_us,(unsigned long long)c->total_us);
        osal_printk("[AUDIOPCM] SERVICE_ACCEPT_IRQ_MAX version=1 slot=%u parent=%u generation=%u ticket=%u calls=%u completed=%u nested=%u depth=%u errors=%u overflow=%u number=%u handler=%u begin_us=%llu end_us=%llu irq=0\r\n",
            slot,c->parent,c->generation,c->ticket,c->calls,c->completed,c->nested,c->maximum_depth,c->errors,c->overflow,c->maximum_irq,c->maximum_handler,
            (unsigned long long)c->maximum_begin_us,(unsigned long long)c->maximum_end_us);
#ifdef WS63_AUDIO_PCM_IRQ_QUEUE
        service_irq_queue_report(0,slot,p->stream_generation,p->ticket,c,p->irq_result);
#endif
        osal_printk("[AUDIOPCM] SERVICE_ACCEPT_TASK version=1 slot=%u parent=%u generation=%u ticket=%u switches=%u away_us=%llu number=%u begin_us=%llu end_us=%llu irq=0\r\n",
            slot,c->parent,c->generation,c->ticket,c->switches,(unsigned long long)c->away_us,c->maximum_task,
            (unsigned long long)c->task_begin_us,(unsigned long long)c->task_end_us);
#endif
    }
#endif
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE
    if(!kind)controller_stamp("SERVICE_T_CONTROLLER",slot,0,p->clock.reference.generation,
        p->stream_generation,p->ticket,&p->controller,p->controller_result);
#endif
    const audio_radio_task_sample *c=&p->clock;const audio_radio_reference *r=&c->reference;
    const audio_iob_collect_window *w=&p->choice;
    if(!kind)osal_printk("[AUDIOPCM] SERVICE_SDU_RECEIPT version=1 kind=0 slot=%u parent=%u stream=%u ticket=%u before_us=%llu after_us=%llu observed_us=%llu assigned=1 target=%llu opening_us=%llu cutoff_us=%llu result=0 irq=0\r\n",
        slot,channel.generation,p->stream_generation,p->ticket,(unsigned long long)p->receipt.before_us,
        (unsigned long long)p->receipt.after_us,(unsigned long long)p->observed_us,(unsigned long long)w->counter,
        (unsigned long long)w->after_us,(unsigned long long)w->through_us);
    osal_printk("[AUDIOPCM] SERVICE_T_CAPTURE slot=%u kind=%u generation=%u source_generation=%u ticket=%u current=%llu counter=%llu observed_us=%llu before_us=%llu after_us=%llu local=%u remote=%u fine=%u irq=0\r\n",
        slot,kind,channel.generation,p->stream_generation,p->ticket,(unsigned long long)p->current_counter,
        (unsigned long long)w->counter,(unsigned long long)p->observed_us,(unsigned long long)c->before_us,
        (unsigned long long)c->after_us,c->local_tick,c->remote.coarse,c->remote.fine_us);
    osal_printk("[AUDIOPCM] SERVICE_T_REFERENCE slot=%u kind=%u generation=%u owner=%u sequence=%u event=%u remote=%u local=%u fine=%u interval=%u observed_us=%llu role=%u irq=0\r\n",
        slot,kind,channel.generation,r->generation,r->sequence,r->event_count,r->remote_tick,r->local_tick,
        r->local_fine_us,r->interval_ticks,(unsigned long long)r->observed_us,r->role);
    osal_printk("[AUDIOPCM] SERVICE_T_WINDOW slot=%u kind=%u generation=%u counter=%llu group=%u earliest_us=%llu latest_us=%llu after_us=%llu through_us=%llu irq=0\r\n",
        slot,kind,channel.generation,(unsigned long long)w->counter,w->group_start.coarse,
        (unsigned long long)w->group.earliest_us,(unsigned long long)w->group.latest_us,
        (unsigned long long)w->after_us,(unsigned long long)w->through_us);
}
#endif /* WS63_AUDIO_PCM_SERVICE_TIMING */
static __attribute__((noinline)) void periodic_causes_report(const audio_periodic_causes *p,int archived)
{
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
#define PERIODIC_CAUSE_VERSION "2"
#else
#define PERIODIC_CAUSE_VERSION "1"
#endif
    osal_printk("[AUDIOPCM] PERIODIC_PUSH_CAUSES version=" PERIODIC_CAUSE_VERSION " parent=%u stream=%u epoch=%u archived=%d attempts=%llu accepted=%llu late=%llu full=%llu invalid=%llu duplicate=%llu stale=%llu clock=%llu other=%llu irq=0\r\n",
        channel.generation,channel.rx.stream.generation,channel.rx_epoch,archived,
        (unsigned long long)p->push_attempts,(unsigned long long)p->push_accepted,
        (unsigned long long)p->push_late,(unsigned long long)p->push_full,
        (unsigned long long)p->push_invalid,(unsigned long long)p->push_duplicate,
        (unsigned long long)p->push_stale,(unsigned long long)p->push_clock,(unsigned long long)p->push_other);
    osal_printk("[AUDIOPCM] PERIODIC_DISPATCH_CAUSES version=" PERIODIC_CAUSE_VERSION " parent=%u stream=%u epoch=%u archived=%d dispatches=%llu valid=%llu invalid=%llu incomplete=%llu host_late=%llu irq=0\r\n",
        channel.generation,channel.rx.stream.generation,channel.rx_epoch,archived,
        (unsigned long long)p->dispatches,
        (unsigned long long)p->dispatch_valid,(unsigned long long)p->dispatch_invalid,
        (unsigned long long)p->dispatch_incomplete,(unsigned long long)p->dispatch_late);
#undef PERIODIC_CAUSE_VERSION
}
#ifdef WS63_AUDIO_PCM_READY_PROJECT
static __attribute__((noinline)) void ready_projection_report(int archived)
{
    const ws63_service_rx_totals *t=&channel.rx_totals;const audio_periodic_timing_stats *r=&channel.rx.timing;
    osal_printk("[AUDIOPCM] PERIODIC_READY_PROJECTION version=1 parent=%u stream=%u epoch=%u archived=%d projections=%llu late_bind=%llu completion_late=%llu rollbacks=%llu cutoff_us=2000 irq=0\r\n",
        channel.generation,channel.rx.stream.generation,channel.rx_epoch,archived,
        (unsigned long long)(archived?t->ready_projections:r->ready_projections),
        (unsigned long long)(archived?t->ready_late_bind:r->ready_late_bind),
        (unsigned long long)(archived?t->ready_rejected:r->ready_rejected),
        (unsigned long long)(archived?t->ready_rollbacks:r->ready_rollbacks));
}
#endif
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
static __attribute__((noinline)) void late_policy_report(int archived)
{
    const ws63_late_policy_stats *p=&channel.rx_totals.late;
    const audio_periodic_timing_stats *r=&channel.rx.timing;
    osal_printk("[AUDIOPCM] PERIODIC_LATE_POLICY version=1 parent=%u stream=%u epoch=%u archived=%d checked=%llu kept=%llu budget=%llu unavailable=%llu errors=%llu response_us=%u clock_error_us=%u physical_bound_verified=0 irq=0\r\n",
        channel.generation,channel.rx.stream.generation,channel.rx_epoch,archived,
        (unsigned long long)(archived?p->checked:r->late_checked),
        (unsigned long long)(archived?p->kept:r->late_kept),
        (unsigned long long)(archived?p->budget:r->late_budget),
        (unsigned long long)(archived?p->unavailable:r->late_unavailable),
        (unsigned long long)(archived?p->errors:r->late_errors),
        WS63_AUDIO_PCM_LATE_RESPONSE_US,WS63_AUDIO_PCM_LATE_CLOCK_ERROR_US);
}
#endif

static __attribute__((noinline)) void radio_review_wire(unsigned slot,const audio_iob_wire *wire)
{
    uint8_t raw[AUDIO_IOB_WIRE_MAX];char hex[AUDIO_IOB_WIRE_MAX*2u+1u];size_t n=0;
    audio_result result=audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,wire,raw,sizeof(raw),&n);
    static const char digits[]="0123456789abcdef";
    for(size_t i=0;i<n;i++){hex[2u*i]=digits[raw[i]>>4];hex[2u*i+1u]=digits[raw[i]&15u];}
    hex[2u*n]=0;
    osal_printk("[AUDIOCTRL] RADIO_REVIEW_WIRE slot=%u result=%d bytes=%u wire=%s irq=0\r\n",
        slot,result,(unsigned)n,hex);
}
static __attribute__((noinline)) void radio_lease_report(unsigned slot,unsigned candidate,
    const ws63_radio_review_input *in,const ws63_radio_review_row *row)
{
    const audio_iob_tx_lease_policy *policy=&in->tx_lease;
    const audio_iob_tx_lease_budget *lease=&row->lease;
    osal_printk("[AUDIOCTRL] RADIO_TX_LEASE slot=%u candidate=%u result=%d known=%u retire_us=%u take_us=%u callback_us=%u native_capacity=%u native_unavailable=%u public_capacity=%u public_unavailable=%u native_peak=%llu public_peak=%llu native_hold_us=%llu public_hold_us=%llu native_phase_us=%u public_phase_us=%u native_fits=%u public_fits=%u irq=0\r\n",
        slot,candidate,row->lease_result,policy->known,policy->retire_us,policy->take_us,policy->callback_us,
        policy->native_capacity,policy->native_unavailable,policy->public_capacity,policy->public_unavailable,
        (unsigned long long)lease->native.peak_units,(unsigned long long)lease->public_tx.peak_units,
        (unsigned long long)lease->native.longest_hold_us,(unsigned long long)lease->public_tx.longest_hold_us,
        lease->native.witness_phase_us,lease->public_tx.witness_phase_us,lease->native.fits,lease->public_tx.fits);
}
static __attribute__((noinline)) void radio_rx_pool_report(unsigned slot,unsigned candidate,unsigned layer,
    unsigned capacity,unsigned unavailable,const audio_iob_resource_budget *budget)
{
    osal_printk("[AUDIOCTRL] RADIO_RX_POOL slot=%u candidate=%u layer=%u capacity=%u unavailable=%u peak=%llu hold_us=%llu phase_us=%u fits=%u irq=0\r\n",
        slot,candidate,layer,capacity,unavailable,(unsigned long long)budget->peak_units,
        (unsigned long long)budget->longest_hold_us,budget->witness_phase_us,budget->fits);
}
static __attribute__((noinline)) void radio_rx_lease_report(unsigned slot,unsigned candidate,
    const ws63_radio_review_input *in,const ws63_radio_review_row *row)
{
    const audio_iob_rx_lease_policy *p=&in->rx_lease;
    const audio_iob_rx_lease_budget *b=&row->rx_lease;
    osal_printk("[AUDIOCTRL] RADIO_RX_LEASE slot=%u candidate=%u result=%d known=%u records_per_event=%u native_hold_us=%u periodic_release_us=%u public_hold_us=%u irq=0\r\n",
        slot,candidate,row->rx_lease_result,p->known,p->records_per_event,p->native_hold_us,p->periodic_release_us,p->public_hold_us);
    radio_rx_pool_report(slot,candidate,0,p->native_capacity,p->native_unavailable,&b->native);
    radio_rx_pool_report(slot,candidate,1,p->periodic_capacity,p->periodic_unavailable,&b->periodic);
    radio_rx_pool_report(slot,candidate,2,p->public_capacity,p->public_unavailable,&b->public_rx);
}
static __attribute__((noinline)) void radio_buffer_report(unsigned slot,const ws63_radio_review_input *in)
{
    uint16_t first=0,second=0;
    audio_result r=audio_iob_buffer_measure(in->accepted.first_sdu,in->accepted.first_pdu,
        in->limits.mic_bytes,in->limits.buffer_layout,&first);
    if(r==AUDIO_OK)r=audio_iob_buffer_measure(in->accepted.second_sdu,in->accepted.second_pdu,
        in->limits.mic_bytes,in->limits.buffer_layout,&second);
    osal_printk("[AUDIOCTRL] RADIO_BUFFER_CONTRACT version=1 slot=%u layout=%u result=%d mic=%u phy0=%u native0=%u phy1=%u native1=%u capacity=%u header_owner_known=0 scope=lengths-not-framing-or-airtime-proof irq=0\r\n",
        slot,in->limits.buffer_layout,r,in->limits.mic_bytes,
        in->accepted.first_pdu+in->limits.mic_bytes,first,
        in->accepted.second_pdu+in->limits.mic_bytes,second,in->limits.buffer_bytes);
}
static __attribute__((noinline)) void radio_frame_report(unsigned slot,const ws63_radio_review_record *record)
{
    for(unsigned d=0;d<2;d++) {
        const audio_iob_periodic_layout *layout=&record->input.frame_layout[d];
        osal_printk("[AUDIOCTRL] RADIO_FRAME_LAYOUT version=1 slot=%u direction=%u layout_version=%u linked=%u type_index=%u mic=%u owner_verified=0 execute=0 irq=0\r\n",
            slot,d,layout->version,layout->linked,layout->type_index,layout->mic_bytes);
        if(!layout->version)continue;
        for(unsigned i=0;i<record->count && i<WS63_RADIO_ROWS;i++) {
            const ws63_radio_review_row *row=&record->rows[i];
            if(!row->feasible || row->model_result!=AUDIO_OK)continue;
            const audio_iob_periodic_extent *e=&row->frame_extent[d];
            osal_printk("[AUDIOCTRL] RADIO_FRAME_EXTENT version=1 slot=%u candidate=%u direction=%u sdu=%u pdu_limit=%u data=%u body=%u pdu=%u body_mic=%u phy=%u outer=%u fragments=%u irq=0\r\n",
                slot,record->decisions[i].candidate_id,d,e->data.max_sdu_bytes,e->pdu_limit,e->data.max_fragment_data_bytes,
                e->body_bytes,e->pdu_bytes,e->body_with_mic_bytes,e->phy_data_bytes,e->outer_bytes,e->fragments);
        }
    }
}
static __attribute__((noinline)) void radio_review_report(void)
{
    const ws63_radio_planner *p=&channel.radio_planner;
    osal_printk("[AUDIOCTRL] RADIO_REVIEW_SCOPE version=%u parent=%u reviews=%u samples=%u omitted=%u unavailable=%u input_error=%d busy=%u max_us=%llu bounds_verified=0 execute=0 irq=0\r\n",
#if AUDIO_WS63_STRICT_PERIODIC
        5u,
#elif defined(WS63_AUDIO_PCM_RECEIVE_BUDGET)
        4u,
#else
        3u,
#endif
        channel.generation,p->reviews,p->used,p->omitted,p->unavailable,p->input_error,p->busy,(unsigned long long)p->maximum_us);
    for(unsigned slot=0;slot<p->used;slot++) {
        const ws63_radio_review_record *r=&p->records[slot];
        osal_printk("[AUDIOCTRL] RADIO_REVIEW slot=%u parent=%u epoch=%u revision=%u resource=%u result=%d fresh=%u reference=%u start_us=%llu end_us=%llu until_us=%llu candidates=%u selected=%u execute=%u irq=0\r\n",
            slot,r->snapshot.peer_epoch,r->snapshot.configuration_epoch,r->business.revision,r->snapshot.resource_epoch,r->result,r->fresh,
            r->reference_sequence,(unsigned long long)r->snapshot.captured_us,(unsigned long long)r->finished_us,
            (unsigned long long)r->snapshot.valid_until_us,r->count,r->selected,r->execution_authorized);
        radio_review_wire(slot,&r->input.accepted);
        for(unsigned d=0;d<2;d++) {
            const audio_business_direction *b=&r->business.direction[d];
            osal_printk("[AUDIOCTRL] RADIO_BUSINESS slot=%u direction=%u enabled=%u rate=%u bits=%u channels=%u periods=%u p0=%u p1=%u p2=%u p3=%u deadline_us=%u sink_us=%u bandwidth=%u security=%u schema=%u origin=%u irq=0\r\n",
                slot,d,b->enabled,b->sample_rate_hz,b->valid_bits,b->channels,b->period_count,
                b->period_us[0],b->period_us[1],b->period_us[2],b->period_us[3],b->deadline_us,b->playout_target_us,
                r->business.required_bandwidth_mhz,r->business.security_required,r->business.schema_version,b->playout_origin);
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
            const audio_iob_business_source *t=&r->input.source[d];
            osal_printk("[AUDIOCTRL] RADIO_TIMING_INPUT slot=%u direction=%u origin=%u specified=%u complete_bound_us=%u delivery_response_us=%u consume_response_us=%u clock_error_us=%u irq=0\r\n",
                slot,d,b->playout_origin,t->timing_specified,t->host_us,t->delivery_response_us,t->consume_response_us,t->clock_error_us);
#endif
        }
        const ws63_radio_review_input *in=&r->input;
        osal_printk("[AUDIOCTRL] RADIO_REVIEW_INPUT slot=%u first_direction=%u tx_max=%u buffer=%u pdus0=%u pdus1=%u sdus0=%u sdus1=%u group=%u phase_us=%u advance=%u anchor_us=%u reference_us=%u source_bound_us=%u host_bound_us=%u clock_error_us=%u security_ready=%u max_sdu=%u max_pdu=%u mic=%u parent_ticks=%u parent_busy=%u guard_before=%u guard_after=%u ready_phase_us=%u jitter_us=%u cutoff_us=%d irq=0\r\n",
            slot,in->first_direction,in->tx_maximum_sdu,in->limits.buffer_bytes,in->available_pdus[0],in->available_pdus[1],
            in->available_sdus[0],in->available_sdus[1],r->group_ticks,r->phase_us,in->parent.advance_ticks,
            r->anchor_us,r->reference_us,in->source[0].submit_us,in->source[0].host_us,in->source[0].clock_error_us,in->security_ready,
            in->limits.max_sdu,in->limits.max_pdu,in->limits.mic_bytes,in->parent.parent_ticks,in->parent.parent_busy_ticks,in->parent.before_us,
            in->parent.after_us,in->source[0].ready_phase_us,in->source[0].jitter_us,in->source[0].producer_cutoff_us);
        radio_buffer_report(slot,in); /* frozen owner input, after media retirement */
        radio_frame_report(slot,r);
        for(unsigned i=0;i<r->count && i<WS63_RADIO_ROWS;i++) {
            const audio_radio_candidate_report *c=&r->decisions[i];
            if(!c->candidate_id)continue;
            const ws63_radio_review_row *row=&r->rows[i];
            osal_printk("[AUDIOCTRL] RADIO_REVIEW_ROW slot=%u candidate=%u evaluated=%u admitted=%u reasons=%u calls=%u feasible=%u model=%d stage=%u decision=%u period0=%u period1=%u bytes0=%u bytes1=%u frame0_us=%u frame1_us=%u first=%u second=%u event=%u nse=%u bn0=%u bn1=%u reserve_us=%u horizon_us=%u bound0_us=%u bound1_us=%u proofs=%u irq=0\r\n",
                slot,c->candidate_id,c->evaluated,c->admitted,c->reasons,row->calls,row->feasible,row->model_result,
                (unsigned)row->error.stage,(unsigned)row->decision,row->quote.period_us[0],row->quote.period_us[1],
                row->quote.sdu_bytes[0],row->quote.sdu_bytes[1],row->frame_us[0],row->frame_us[1],row->first_ticks,
                row->second_ticks,row->event_ticks,row->events,row->new_pdus[0],row->new_pdus[1],row->quote.reservation_us,
                row->quote.horizon_us,row->quote.ready_to_consume_bound_us[0],row->quote.ready_to_consume_bound_us[1],row->quote.proofs);
            radio_lease_report(slot,c->candidate_id,in,row);
            radio_rx_lease_report(slot,c->candidate_id,in,row);
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
            osal_printk("[AUDIOCTRL] RADIO_TIMING_RESULT slot=%u candidate=%u valid=%u reason=%u direction=%u sdu=%u min0_us=%lld max0_us=%lld min1_us=%lld max1_us=%lld"
#if AUDIO_WS63_STRICT_PERIODIC
                " poll_limit_us=%u poll_result=%d"
#endif
                " irq=0\r\n",
                slot,c->candidate_id,!!row->feasible,(unsigned)row->error.service.reason,row->error.service.direction,row->error.service.sdu,
                (long long)row->completion_phase_min_us[0],(long long)row->completion_phase_max_us[0],
                (long long)row->completion_phase_min_us[1],(long long)row->completion_phase_max_us[1]
#if AUDIO_WS63_STRICT_PERIODIC
                ,(unsigned)AUDIO_WS63_PERIODIC_DISPATCH_WINDOW_US,(int)row->poll_result
#endif
            );
#endif
        }
    }
}
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
#ifdef WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG
static __attribute__((noinline)) void source_clock_point(unsigned slot,const ws63_source_clock_point *p)
{
    const audio_iob_collect_deviation *d=&p->deviation;
    osal_printk("[AUDIOPCM] SOURCE_CLOCK_POINT version=1 slot=%u parent=%u stream=%u ticket=%u counter=%llu tick=%u earliest_us=%llu latest_us=%llu expected_earliest_us=%llu expected_latest_us=%llu lower_us=%lld upper_us=%lld phase_us=%lld generated_us=%llu receipt_before_us=%llu receipt_after_us=%llu observed_us=%llu irq=0\r\n",
        slot,channel.generation,channel.timing.source_generation,p->ticket,(unsigned long long)p->point.counter,p->point.start.coarse,
        (unsigned long long)p->point.earliest_us,(unsigned long long)p->point.latest_us,
        (unsigned long long)d->expected_earliest_us,(unsigned long long)d->expected_latest_us,
        (long long)d->lower_us,(long long)d->upper_us,(long long)d->phase_us,(unsigned long long)p->generated_us,
        (unsigned long long)p->receipt_before_us,(unsigned long long)p->receipt_after_us,(unsigned long long)p->observed_us);
    const audio_radio_task_sample *c=&p->clock;const audio_radio_reference *r=&c->reference;
    osal_printk("[AUDIOPCM] SOURCE_CLOCK_SAMPLE version=1 slot=%u parent=%u stream=%u ticket=%u before_us=%llu after_us=%llu local=%u remote=%u fine=%u reference_parent=%u sequence=%u event=%u ref_local=%u ref_remote=%u ref_fine=%u interval=%u ref_observed_us=%llu role=%u irq=0\r\n",
        slot,channel.generation,channel.timing.source_generation,p->ticket,(unsigned long long)c->before_us,(unsigned long long)c->after_us,
        c->local_tick,c->remote.coarse,c->remote.fine_us,r->generation,r->sequence,r->event_count,r->local_tick,r->remote_tick,r->local_fine_us,
        r->interval_ticks,(unsigned long long)r->observed_us,r->role);
}
static __attribute__((noinline)) void source_clock_report(const ws63_service_timing *s)
{
    const ws63_source_clock_trace *t=&s->source_clock;unsigned distinct=0;
#ifdef WS63_AUDIO_PCM_SOURCE_TRACE_DEFER
    osal_printk("[AUDIOPCM] SOURCE_CLOCK_PLACEMENT version=1 parent=%u stream=%u deferred=1 scope=after-native-result-metadata irq=0\r\n",t->parent,t->stream);
#endif
    for(unsigned i=0;t->compared && i<3;i++) {
        unsigned j=0;for(;j<i;j++)if(t->record[j].ticket==t->record[i].ticket)break;
        if(j==i)++distinct;
    }
    osal_printk("[AUDIOPCM] SOURCE_CLOCK_SCOPE version=1 parent=%u stream=%u active=%u attempts=%u compared=%u failed=%u saturated=%u records=%u capacity=3 distinct=%u omitted=%u bad_ticket=%u bad_result=%d scope=last-source-stream-projected-groups physical_bound=0 irq=0\r\n",
        t->parent,t->stream,t->active,t->attempts,t->compared,t->failed,t->saturated,t->compared?3u:0u,distinct,
        t->compared-distinct,t->bad_ticket,t->bad_result);
    osal_printk("[AUDIOPCM] SOURCE_CLOCK_BASE version=1 parent=%u stream=%u counter=%llu tick=%u earliest_us=%llu latest_us=%llu group_ticks=%u irq=0\r\n",
        t->parent,t->stream,(unsigned long long)t->origin.counter,t->origin.start.coarse,(unsigned long long)t->origin.earliest_us,
        (unsigned long long)t->origin.latest_us,t->group_ticks);
    for(unsigned i=0;t->compared && i<3;i++)source_clock_point(i,&t->record[i]);
}
#endif
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
static __attribute__((noinline,cold)) void idle_timeout_report(void)
{
    ws63_work_idle_stats s={0};audio_result r=ws63_native_work_idle_read(&s);
    osal_printk(
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        "[AUDIOPCM] HOST_IDLE_TIMEOUT version=2 "
#else
        "[AUDIOPCM] HOST_IDLE_TIMEOUT version=1 "
#endif
        "parent=%u read=%d checks=%u skipped=%u state=%u dirty=%u lease=%u clock=%u offers=%u invalid=%u saturated=%u hint=%u timeouts=%u scope=boot-fallback-only irq=0\r\n",
        channel.generation,r,s.checks,s.skipped,s.state,s.dirty,s.lease,s.clock,s.offers,s.invalid,s.saturated,s.hint,s.timeouts);
}
#endif
#ifdef WS63_AUDIO_PCM_TX_CONTROLLER_FIRST
static __attribute__((noinline)) void tx_clock_point(unsigned kind,unsigned slot,uint32_t stream,uint32_t ticket,const ws63_tx_clock_route *p)
{
    osal_printk("[AUDIOPCM] TX_CLOCK_ROUTE version=1 kind=%u slot=%u parent=%u generation=%u ticket=%u route=%u copy_result=%d host_result=%d irq=0\r\n",
        kind,slot,channel.generation,stream,ticket,p->route,p->copy_result,p->host_result);
    if(p->route)controller_stamp("TX_CLOCK_COPY",slot,kind,channel.generation,stream,ticket,&p->trace,p->copy_result);
}
static __attribute__((noinline)) void tx_clock_report(const ws63_service_timing *t)
{
    const uint32_t *r=t->tx_clock_reason;
    osal_printk("[AUDIOPCM] TX_CLOCK_SCOPE version=1 parent=%u generation=%u calls=%u copy=%u host=%u blocked=%u host_failed=%u usable=%u empty=%u reference=%u age=%u pair=%u project=%u admission=%u age_limit_us=15000 span_limit_us=1000 bound_verified=0 lifetime=parent irq=0\r\n",
        channel.generation,t->source_generation,t->tx_clock_calls,t->tx_clock_routes[1],t->tx_clock_routes[2],t->tx_clock_routes[3],t->tx_clock_host_failed,
        r[0],r[1],r[2],r[3],r[4],r[5],r[6]);
    for(unsigned i=0;i<t->tx_used;i++)tx_clock_point(0,i,t->tx[i].stream_generation,t->tx[i].ticket,&t->tx[i].tx_clock);
    for(unsigned i=0;i<t->rejection_used;i++)tx_clock_point(1,i,t->rejection[i].source_generation,t->rejection[i].ticket,&t->rejection[i].tx_clock);
}
#endif
#if defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE) && !defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
static __attribute__((noinline)) void controller_clock_point(unsigned kind,unsigned slot,
    const ws63_service_controller_clock *p)
{
    const ws63_controller_clock_trace *t=&p->trace;
    osal_printk("[AUDIOPCM] CONTROLLER_CLOCK_POINT version=1 kind=%u slot=%u parent=%u generation=%u ticket=%u result=%d reason=%u valid=%u now_us=%llu before_us=%llu after_us=%llu sequence=%u reference=%u current_reference=%u local=%u seen=%u stored=%u invalid=%u irq=0\r\n",
        kind,slot,p->parent,p->generation,p->ticket,p->result,t->reason,t->valid,
        (unsigned long long)t->now_us,(unsigned long long)t->before_us,(unsigned long long)t->after_us,
        t->sequence,t->reference_sequence,t->current_reference,t->local_tick,t->seen,t->stored,t->invalid);
    if(t->valid) {
        const audio_radio_reference *r=&p->clock.reference;
        osal_printk("[AUDIOPCM] CONTROLLER_CLOCK_REFERENCE version=1 kind=%u slot=%u parent=%u generation=%u ticket=%u remote=%u fine=%u reference_generation=%u sequence=%u event=%u local=%u remote_tick=%u local_fine=%u interval=%u observed_us=%llu role=%u irq=0\r\n",
            kind,slot,p->parent,p->generation,p->ticket,p->clock.remote.coarse,p->clock.remote.fine_us,
            r->generation,r->sequence,r->event_count,r->local_tick,r->remote_tick,r->local_fine_us,
            r->interval_ticks,(unsigned long long)r->observed_us,r->role);
    }
}
static __attribute__((noinline)) void controller_clock_report(const ws63_service_timing *t)
{
    for(unsigned kind=0;kind<2;kind++) {
        const uint32_t *r=t->controller_reason[kind];
        osal_printk("[AUDIOPCM] CONTROLLER_CLOCK_SCOPE version=" WS63_CONTROLLER_CLOCK_TEXT " kind=%u parent=%u generation=%u calls=%u usable=%u empty=%u reference=%u age=%u pair=%u project=%u admission=%u samples=%u capacity=4 max_age_us=%llu max_span_us=%llu age_limit_us=15000 span_limit_us=1000 execute=" WS63_CONTROLLER_CLOCK_EXECUTE " bound_verified=0 irq=0\r\n",
            kind,channel.generation,t->source_generation,t->controller_calls[kind],r[0],r[1],r[2],r[3],r[4],r[5],r[6],t->controller_used[kind],
            (unsigned long long)t->controller_max_age[kind],(unsigned long long)t->controller_max_span[kind]);
        for(unsigned slot=0;slot<t->controller_used[kind];slot++)controller_clock_point(kind,slot,&t->controller_sample[kind][slot]);
    }
    for(unsigned slot=0;slot<t->rejection_used;slot++)
        if(t->rejection[slot].controller.parent)controller_clock_point(2,slot,&t->rejection[slot].controller);
}
#endif
#ifdef WS63_AUDIO_PCM_RX_CLOCK_TRACE
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
static __attribute__((noinline)) void rx_retention_report(const ws63_rx_retention_trace *v)
{
    osal_printk("[AUDIOPCM] RX_RETAIN_SCOPE version=1 parent=%u considered=%u usable=%u projection_failed=%u samples=%u omitted=%u saturated=%u capacity=2 age_limit_us=15000 span_limit_us=1000 physical_bound_verified=0 irq=0\r\n",
        channel.generation,v->considered,v->usable,v->projection_failed,v->used,v->usable-v->used,v->saturated);
    for(unsigned n=0;n<WS63_CC_REASONS;n++)if(v->reasons[n])
        osal_printk("[AUDIOPCM] RX_RETAIN_CAUSE version=1 parent=%u reason=%u count=%u irq=0\r\n",channel.generation,n,v->reasons[n]);
    for(unsigned n=0;n<v->used;n++) {
        const ws63_rx_retained_point *p=&v->points[n];const ws63_controller_clock_trace *t=&p->clock;
        const ws63_controller_pair_reject *b=&t->rejected;
        osal_printk("[AUDIOPCM] RX_RETAIN_POINT version=1 slot=%u parent=%u stream=%u counter=%llu projection_result=%d retained=%u consistent=%u valid=%u reason=%u now_us=%llu before_us=%llu after_us=%llu local=%u sequence=%u reference=%u current_reference=%u reference_generation=%u reference_observed_us=%llu condition=%u bad_before_us=%llu bad_after_us=%llu bad_coarse=%u bad_seen=%u bad_sequence=%u irq=0\r\n",
            n,channel.generation,p->stream,(unsigned long long)p->counter,p->projection_result,
            t->retained_after_span,t->retained_consistent,t->valid,t->reason,
            (unsigned long long)t->now_us,(unsigned long long)t->before_us,(unsigned long long)t->after_us,
            t->local_tick,t->sequence,t->reference_sequence,t->current_reference,p->reference_generation,
            (unsigned long long)p->reference_observed_us,b->condition,(unsigned long long)b->before_us,
            (unsigned long long)b->after_us,b->coarse,b->seen,b->sequence);
    }
}
#endif
static WS63_CLOCK_CAPTURE_ENTRY void rx_clock_point(unsigned slot,unsigned kind,const ws63_rx_clock_failure *p)
{
#ifdef WS63_AUDIO_PCM_RX_CLOCK_BUDGET
    const char *format=kind?
        "[AUDIOPCM] RX_CLOCK_RESCUE version=2 slot=%u parent=%u stream=%u rx_epoch=%u native_epoch=%u sdu=%llu counter=%llu group=%llu base=%llu event=%u sed_group=%u host_us=%llu enqueue_before_us=%llu enqueue_after_us=%llu dequeued_us=%llu target=%u fine=%u stage=%u task_result=%d result=%d sample_valid=%u irq=0\r\n":
        "[AUDIOPCM] RX_CLOCK_FAILURE version=2 slot=%u parent=%u stream=%u rx_epoch=%u native_epoch=%u sdu=%llu counter=%llu group=%llu base=%llu event=%u sed_group=%u host_us=%llu enqueue_before_us=%llu enqueue_after_us=%llu dequeued_us=%llu target=%u fine=%u stage=%u task_result=%d result=%d sample_valid=%u irq=0\r\n";
#else
    const char *format="[AUDIOPCM] RX_CLOCK_FAILURE version=" WS63_RX_CLOCK_VERSION " slot=%u parent=%u stream=%u rx_epoch=%u native_epoch=%u sdu=%llu counter=%llu group=%llu base=%llu event=%u sed_group=%u host_us=%llu enqueue_before_us=%llu enqueue_after_us=%llu dequeued_us=%llu target=%u fine=%u stage=%u task_result=%d result=%d sample_valid=%u irq=0\r\n";
#endif
    osal_printk(format,slot,p->parent,p->identity.stream,p->identity.rx_epoch,p->identity.native_epoch,
        (unsigned long long)p->identity.sdu,(unsigned long long)p->identity.counter,(unsigned long long)p->identity.group,
        (unsigned long long)p->identity.native_base,p->identity.event,p->identity.sed_group,
        (unsigned long long)p->identity.host_us,(unsigned long long)p->identity.enqueue_before_us,
        (unsigned long long)p->identity.enqueue_after_us,(unsigned long long)p->identity.dequeued_us,
        p->target.coarse,p->target.fine_us,p->stage,p->task_result,p->result,p->sample_valid);
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
    const ws63_controller_clock_trace *c=&p->provider;
    osal_printk("[AUDIOPCM] RX_CLOCK_PROVIDER version=1 slot=%u parent=%u stream=%u counter=%llu result=%d reason=%u valid=%u now_us=%llu before_us=%llu after_us=%llu sequence=%u reference=%u current_reference=%u local=%u seen=%u stored=%u invalid=%u irq=0\r\n",
        slot,p->parent,p->identity.stream,(unsigned long long)p->identity.counter,p->task_result,c->reason,c->valid,
        (unsigned long long)c->now_us,(unsigned long long)c->before_us,(unsigned long long)c->after_us,
        c->sequence,c->reference_sequence,c->current_reference,c->local_tick,c->seen,c->stored,c->invalid);
    if(c->reason==WS63_CC_PAIR && c->rejected.condition) {
        const ws63_controller_pair_reject *r=&c->rejected;
        osal_printk("[AUDIOPCM] RX_PAIR_REJECT version=1 slot=%u parent=%u stream=%u counter=%llu condition=%u seen=%u sequence=%u coarse=%u before_us=%llu after_us=%llu irq=0\r\n",
            slot,p->parent,p->identity.stream,(unsigned long long)p->identity.counter,r->condition,
            r->seen,r->sequence,r->coarse,(unsigned long long)r->before_us,(unsigned long long)r->after_us);
    }
#else
    const ws63_task_clock_capture *c=&p->capture;
    osal_printk("[AUDIOPCM] RX_CLOCK_NATIVE version=" WS63_RX_CLOCK_VERSION " slot=%u parent=%u kind=%u phase=%u valid=%u time_valid=%u span_over=%u result=%d before_us=%llu after_us=%llu reference=%u latch_valid=%u initial=%u last=%u polls=%u requested=%u irq=0\r\n",
        slot,p->parent,kind,c->phase,c->valid,c->time_valid,c->span_over,c->result,
        (unsigned long long)c->before_us,(unsigned long long)c->after_us,c->reference_sequence,
        c->latch.valid,c->latch.initial,c->latch.last,c->latch.polls,c->latch.requested);
#endif
    if(p->sample_valid) {
        const audio_radio_task_sample *a=&p->sample;
        osal_printk("[AUDIOPCM] RX_CLOCK_SAMPLE version=" WS63_RX_CLOCK_VERSION " slot=%u parent=%u kind=%u before_us=%llu after_us=%llu tick=%u remote=%u fine=%u ref_generation=%u ref_sequence=%u ref_local=%u ref_remote=%u ref_fine=%u ref_event=%u ref_observed_us=%llu ref_interval=%u ref_role=%u irq=0\r\n",
            slot,p->parent,kind,(unsigned long long)a->before_us,(unsigned long long)a->after_us,a->local_tick,
            a->remote.coarse,a->remote.fine_us,a->reference.generation,a->reference.sequence,
            a->reference.local_tick,a->reference.remote_tick,a->reference.local_fine_us,a->reference.event_count,
            (unsigned long long)a->reference.observed_us,a->reference.interval_ticks,a->reference.role);
    }
#ifdef WS63_AUDIO_PCM_RX_CLOCK_BUDGET
    const ws63_clock_continuation *d=&c->continuation;
    osal_printk("[AUDIOPCM] RX_CLOCK_CONTINUATION version=2 kind=%u slot=%u parent=%u stream=%u counter=%llu valid=%u stop=%u checked_us=%llu busy256=%u checks=%u ready=%u post_reads=%u irq=0\r\n",
        kind,slot,p->parent,p->identity.stream,(unsigned long long)p->identity.counter,d->valid,d->stop,
        (unsigned long long)d->checked_us,d->busy_at_256,d->checks,d->ready_word,d->final_reads);
#endif
}
static WS63_CLOCK_CAPTURE_ENTRY void rx_clock_report(const ws63_rx_clock_trace *t)
{
    osal_printk("[AUDIOPCM] RX_CLOCK_SCOPE version=" WS63_RX_CLOCK_VERSION " parent=%u attempts=%u succeeded=%u task_failed=%u project_failed=%u samples=%u capacity=4 overflow=%u saturated=%u initial_polls=" WS63_RX_CLOCK_POLLS " continuation=" WS63_RX_CLOCK_CONTINUATION " lifetime=parent irq=0\r\n",
        channel.generation,t->attempts,t->succeeded,t->failed[0],t->failed[1],t->used,t->overflow,t->saturated);
    for(unsigned stage=0;stage<2;stage++)for(unsigned cause=0;cause<WS63_REJECT_CODES;cause++)
        if(t->cause[stage][cause])osal_printk("[AUDIOPCM] RX_CLOCK_CAUSE version=" WS63_RX_CLOCK_VERSION " parent=%u stage=%u class=%u count=%u irq=0\r\n",
            channel.generation,stage+1u,cause,t->cause[stage][cause]);
#ifndef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
    for(unsigned phase=0;phase<6;phase++)if(t->phase[phase])
        osal_printk("[AUDIOPCM] RX_CLOCK_PHASE version=" WS63_RX_CLOCK_VERSION " parent=%u phase=%u count=%u irq=0\r\n",channel.generation,phase,t->phase[phase]);
#else
    const uint32_t *r=t->provider_reason;
    osal_printk("[AUDIOPCM] RX_PROVIDER_SCOPE version=1 parent=%u calls=%u usable=%u empty=%u reference=%u age=%u pair=%u project=%u admission=%u max_age_us=%llu max_span_us=%llu age_limit_us=15000 span_limit_us=1000 Host_latch=0 fallback=0 bound_verified=0 irq=0\r\n",
        channel.generation,t->attempts,r[0],r[1],r[2],r[3],r[4],r[5],r[6],
        (unsigned long long)t->provider_max_age,(unsigned long long)t->provider_max_span);
#endif
    for(unsigned slot=0;slot<t->used;slot++)rx_clock_point(slot,0,&t->records[slot]);
#ifdef WS63_AUDIO_PCM_RX_CLOCK_BUDGET
    osal_printk("[AUDIOPCM] RX_CLOCK_BUDGET version=1 parent=%u calls=%u continued=%u completed=%u usable=%u samples=%u capacity=2 omitted=%u acquisition_us=1000 initial_polls=256 hard_polls=4096 irq=0\r\n",
        channel.generation,t->attempts,t->continued,t->completed,t->usable,t->rescue_used,t->usable-t->rescue_used);
    for(unsigned stop=0;stop<6;stop++)if(t->stops[stop])
        osal_printk("[AUDIOPCM] RX_CLOCK_STOP version=1 parent=%u stop=%u count=%u irq=0\r\n",channel.generation,stop,t->stops[stop]);
    for(unsigned slot=0;slot<t->rescue_used;slot++)rx_clock_point(slot,1,&t->rescued[slot]);
#endif
}
#endif
static __attribute__((noinline)) void service_timing_report(void)
{
    const ws63_service_timing *t=&channel.timing;
#ifdef WS63_AUDIO_PCM_RX_CLOCK_TRACE
    rx_clock_report(&t->rx_clock);
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
    rx_retention_report(&t->rx_retention);
#endif
#endif
#if defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE) && !defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
    controller_clock_report(t);
#endif
#ifdef WS63_AUDIO_PCM_TX_CONTROLLER_FIRST
    tx_clock_report(t);
#endif
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
    const ws63_tx_clock_fallback *fallback=&t->tx_clock_fallback;
    osal_printk("[AUDIOPCM] TX_CLOCK_TIMEOUT_FALLBACK version=1 parent=%u attempted=%u usable=%u published=%u saturated=%u first_stream=%u first_ticket=%u first_counter=%llu scope=owned-T-body-local-timer-not-air irq=0\r\n",
        channel.generation,fallback->attempted,fallback->usable,fallback->published,fallback->saturated,
        fallback->first_stream,fallback->first_ticket,(unsigned long long)fallback->first_counter);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG
    source_clock_report(t);
#endif
#ifdef WS63_AUDIO_PCM_PUBLISH_ATOMIC
    const ws63_publish_atomic_trace *a=&channel.tx_sdus.publication;
    osal_printk("[AUDIOPCM] PUBLISH_ATOMIC_SCOPE version=1 parent=%u calls=%u over_gate=%u invalid=%u maximum_us=%llu begin_us=%llu end_us=%llu generation=%u ticket=%u result=%d gate_us=400 payload=320 fragments=1 scope=capacity-to-metadata-return-bracket-not-WCET irq=0\r\n",
        a->parent,a->calls,a->over_gate,a->invalid,(unsigned long long)a->maximum_us,
        (unsigned long long)a->begin_us,(unsigned long long)a->end_us,a->generation,a->ticket,a->result);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_BUDGET
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    osal_printk("[AUDIOPCM] SERVICE_TIMING_SCOPE generation=%u source_generation=%u version=3 anchor_us=%u reference_us=%u phase_us=%u setup_us=1000 grace_us=2000 attempts=%u accepted=%u rejected=%u rx_mapped=%u clock_errors=%u origins=%u origin_valid=%u samples=%u bound_verified=0 irq=0\r\n",
        channel.generation,t->source_generation,channel.native.wire.anchor_delay_us,channel.native.wire.reference_delay_us,
        t->source_budget.phase_us,t->tx_attempts,t->tx_accepted,t->tx_rejected,t->rx_mapped,
        t->clock_errors,t->origin_checks,t->origin_valid,t->tx_used);
    osal_printk("[AUDIOPCM] BODY_PERIODIC_POLICY version=%u parent=%u generation=%u native_epoch=%u interval_us=%u sdu=320 body=323 mic=%u quantum_us=%u host_us=%u clock_us=%u ready_phase_us=%u ready_radius_us=%u derived_at_open=1 physical_bound_verified=0 irq=0\r\n",
        AUDIO_WS63_PERIODIC_POLICY_VERSION,channel.generation,t->source_generation,channel.native.epoch,channel.native.wire.first_period_us,AUDIO_WS63_MIC_BYTES,
        AUDIO_WS63_PERIODIC_QUANTUM_US,AUDIO_WS63_PERIODIC_HOST_US,AUDIO_WS63_PERIODIC_CLOCK_US,
        AUDIO_WS63_PERIODIC_READY_PHASE_US,AUDIO_WS63_PERIODIC_READY_JITTER_US);
#ifdef WS63_AUDIO_PCM_BODY_HOST_US
    osal_printk("[AUDIOPCM] BODY_BUDGET_CONTRACT version=1 parent=%u generation=%u native_epoch=%u policy=2 source_ready=pcm-generation-complete submit_end=adapter-complete-SDU-entry host_begin=last-new-PDU-RF-end host_end=owned-complete-SDU dispatch_begin=protocol-target dispatch_end=formal-callback source_job_scope=due-to-Host-return source_job_us=%u source_job_verified=0 host_us=%u host_verified=0 clock_verified=0 irq=0\r\n",
        channel.generation,t->source_generation,channel.native.epoch,WS63_PCM_SOURCE_JOB_US,AUDIO_WS63_PERIODIC_HOST_US);
#endif
#else
    osal_printk("[AUDIOPCM] SERVICE_TIMING_SCOPE generation=%u source_generation=%u version=2 anchor_us=8000 reference_us=6000 phase_us=%u setup_us=1000 grace_us=2000 attempts=%u accepted=%u rejected=%u rx_mapped=%u clock_errors=%u origins=%u origin_valid=%u samples=%u bound_verified=0 irq=0\r\n",
        channel.generation,t->source_generation,t->source_budget.phase_us,t->tx_attempts,t->tx_accepted,t->tx_rejected,t->rx_mapped,
        t->clock_errors,t->origin_checks,t->origin_valid,t->tx_used);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_SLACK
#ifdef WS63_AUDIO_PCM_TX_RESERVE
#define WS63_PHASE_VERSION "3"
#ifdef WS63_T_PREPARE_LEAD_US
    if(channel.role && t->turn.period_us==10000u)
        osal_printk("[AUDIOPCM] SOURCE_PREP_GRID version=1 parent=%u generation=%u role=1 lead_us=%u scratch_us=%u prepare_us=%llu host_budget_us=%llu irq=0\r\n",
            channel.generation,t->source_generation,WS63_T_PREPARE_LEAD_US,WS63_T_SCRATCH_BUDGET_US,
            (unsigned long long)t->turn.prepare_us,(unsigned long long)t->source_budget.source_due_us);
#endif
#else
#define WS63_PHASE_VERSION "2"
#endif
    osal_printk("[AUDIOPCM] SOURCE_PHASE_POLICY version=" WS63_PHASE_VERSION " parent=%u generation=%u objective=max-slack window=unchanged absolute_period=1 bound_verified=0 previous_rx_before_us=%llu previous_rx_after_us=%llu grace_us=%u irq=0\r\n",channel.generation,t->source_generation,
        (unsigned long long)(t->source_rx.earliest_us>channel.native.wire.first_period_us?t->source_rx.earliest_us-channel.native.wire.first_period_us:0),
        (unsigned long long)(t->source_rx.latest_us>channel.native.wire.first_period_us && t->source_rx.latest_us<UINT64_MAX-AUDIO_WS63_PERIODIC_RESPONSE_US?t->source_rx.latest_us-channel.native.wire.first_period_us+AUDIO_WS63_PERIODIC_RESPONSE_US:0),AUDIO_WS63_PERIODIC_RESPONSE_US);
#endif
    osal_printk("[AUDIOPCM] SOURCE_PHASE_BUDGET generation=%u source_generation=%u checks=%u failures=%u valid=%u minimum_us=250 preferred_us=2000 quantum_us=125 source_job_us=%u handoff_us=500 phase_us=%u due_us=%llu source_end_us=%llu rx_ready_us=%llu collection_slack_us=%llu receive_slack_us=%llu irq=0\r\n",
        channel.generation,t->source_generation,t->source_phase_checks,t->source_phase_failures,t->origin_valid,
        WS63_PCM_SOURCE_JOB_US,t->source_budget.phase_us,(unsigned long long)t->source_budget.source_due_us,
        (unsigned long long)t->source_budget.source_end_us,(unsigned long long)t->source_budget.rx_ready_us,
        (unsigned long long)t->source_budget.collection_slack_us,(unsigned long long)t->source_budget.receive_slack_us);
#else
    osal_printk("[AUDIOPCM] SERVICE_TIMING_SCOPE generation=%u source_generation=%u version=1 anchor_us=8000 reference_us=6000 phase_us=2000 setup_us=1000 grace_us=2000 attempts=%u accepted=%u rejected=%u rx_mapped=%u clock_errors=%u origins=%u origin_valid=%u samples=%u bound_verified=0 irq=0\r\n",
        channel.generation,t->source_generation,t->tx_attempts,t->tx_accepted,t->tx_rejected,t->rx_mapped,
        t->clock_errors,t->origin_checks,t->origin_valid,t->tx_used);
#endif
    if(t->origin_valid)service_timing_point(0,1,&t->origin);
    for(unsigned i=0;i<t->tx_used;i++)service_timing_point(i,0,&t->tx[i]);
    const audio_periodic_timing_stats *r=&channel.rx.timing;
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
    audio_distribution_report("AUDIOPCM","PERIODIC_DEVIATION","retained-assembler-epoch-decision-local-target",
        channel.generation,channel.rx.stream.generation,channel.rx_epoch,&r->dispatch_deviation);
#endif
    osal_printk("[AUDIOPCM] RX_R1_SCOPE generation=%u source_generation=%u epoch=%u held=%u dispatches=%u late=%u incomplete=%u rejected_late=%u clock_errors=%u backwards=%u samples=%u irq=0\r\n",
        channel.generation,channel.rx.stream.generation,channel.rx_epoch,r->held,r->dispatches,r->late,r->incomplete,
        r->rejected_late,r->clock_errors,r->clock_backwards,r->samples);
    for(unsigned i=0;i<r->samples;i++)
        osal_printk("[AUDIOPCM] RX_R1_SAMPLE slot=%u generation=%u source_generation=%u epoch=%u group=%llu due_us=%llu deadline_us=%llu observed_us=%llu bytes=%u status=%u irq=0\r\n",
            i,channel.generation,channel.rx.stream.generation,channel.rx_epoch,(unsigned long long)r->sample[i].group,
            (unsigned long long)r->sample[i].delivery,(unsigned long long)r->sample[i].deadline,
            (unsigned long long)r->sample[i].observed,r->sample[i].length,r->sample[i].status);
    osal_printk("[AUDIOPCM] SERVICE_REJECT_SCOPE generation=%u source_generation=%u group=%u clock=%u select=%u publish=%u busy=%u credit=%u queue=%u state=%u expired=%u stale=%u security=%u context=%u argument=%u unsupported=%u data=%u resource=%u other=%u clock_sample=%u version=1 samples=%u capacity=4 irq=0\r\n",
        channel.generation,t->source_generation,t->reject_stage[0],t->reject_stage[1],t->reject_stage[2],t->reject_stage[3],
        t->reject_code[0],t->reject_code[1],t->reject_code[2],t->reject_code[3],t->reject_code[4],t->reject_code[5],
        t->reject_code[6],t->reject_code[7],t->reject_code[8],t->reject_code[9],t->reject_code[10],t->reject_code[11],
        t->reject_code[WS63_REJECT_OTHER],t->reject_code[WS63_REJECT_CLOCK_SAMPLE],t->rejection_used);
    osal_printk("[AUDIOPCM] SERVICE_TX_FRONTIER_SCOPE version=1 generation=%u source_generation=%u rejected=%u samples=%u omitted=%u capacity=4 scope=task-wall-not-copy-or-RF irq=0\r\n",
        channel.generation,t->source_generation,t->tx_rejected,t->rejection_used,
        t->tx_rejected>=t->rejection_used?t->tx_rejected-t->rejection_used:0);
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
    osal_printk("[AUDIOPCM] SERVICE_ACCEPT_FRONTIER_SCOPE version=1 parent=%u generation=%u accepted=%u samples=%u omitted=%u capacity=4 scope=task-wall-not-CPU-or-RF irq=0\r\n",
        channel.generation,t->source_generation,t->tx_accepted,t->tx_used,t->tx_accepted-t->tx_used);
#endif
    osal_printk("[AUDIOPCM] SERVICE_SDU_RECEIPT_SCOPE version=1 parent=%u stream=%u attempts=%u assigned=%u entry_late=%u clock_late=%u accepted=%u rejected=%u accepted_samples=%u rejected_samples=%u omitted=%u capacity=8 boundary=controller-adapter-claim irq=0\r\n",
        channel.generation,t->source_generation,t->tx_attempts,t->receipt_assigned,t->receipt_entry_late,t->receipt_clock_late,
        t->tx_accepted,t->tx_rejected,t->tx_used,t->rejection_used,t->tx_attempts-t->tx_used-t->rejection_used);
    osal_printk("[AUDIOPCM] SERVICE_SELECTION_FRESHNESS version=1 parent=%u stream=%u checked=%u late=%u invalid=%u saturated=%u scope=selected-before-publish irq=0\r\n",
        channel.generation,t->source_generation,t->selection_checked,t->selection_late,t->selection_invalid,t->selection_saturated);
    for(unsigned i=0;i<t->rejection_used;i++)service_rejection_point(i,&t->rejection[i]);
#ifdef WS63_AUDIO_PCM_CLOCK_DEADLINE
    osal_printk("[AUDIOPCM] SERVICE_CLOCK_POLICY version=2 parent=%u generation=%u calls=%u continued=%u completed=%u usable=%u timed=%u invalid=%u limited=%u readout_busy=%u samples=%u capacity=4 acquisition_us=1000 initial_polls=256 hard_polls=4096 irq=0\r\n",
        channel.generation,t->source_generation,t->clock_calls,t->clock_continued,t->clock_completed,t->clock_usable,
        t->clock_time,t->clock_invalid,t->clock_limit,t->clock_readout_busy,t->clock_rescue_used);
    for(unsigned i=0;i<t->clock_rescue_used;i++)service_clock_rescue_point(i,&t->clock_rescue[i]);
#endif
    service_wake_report();
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    r1_failure_report();
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_JOBS
    source_job_report();
#endif
#ifdef WS63_AUDIO_PCM_BODY_TASK_SERVICE
    const ws63_body_task_service_stats *b=&channel.body_task_service;
    osal_printk("[AUDIOPCM] BODY_TASK_SERVICE version=1 parent=%u generation=%u epoch=%u entry=%u post_tx=%u gated=%u deferred=%u dispatch_runs=%u errors=%u reentry=%u running=%u saturated=%u scope=owner-lifetime-calls-not-SDU-counts irq=0\r\n",
        channel.generation,channel.stream_generation,channel.native.epoch,b->calls[0],b->calls[1],b->gated,b->deferred,
        b->dispatch_runs,b->errors,b->reentry,b->running,b->saturated);
#ifdef WS63_AUDIO_PCM_BODY_DUE_FIRST
    osal_printk("[AUDIOPCM] BODY_DUE_FIRST_SCOPE version=1 parent=%u generation=%u epoch=%u queries=%u due=%u completed=%u scope=owned-entry-passes-not-SDU-results irq=0\r\n",
        channel.generation,channel.stream_generation,channel.native.epoch,b->held_queries,b->held_due,b->held_completed);
#endif
#ifdef WS63_AUDIO_PCM_BODY_CONTROL_SERVICE
    osal_printk("[AUDIOPCM] BODY_CONTROL_SERVICE version=2 parent=%u generation=%u epoch=%u after_llcp=%u after_auth=%u ready_gated=%u ready_empty=%u ready_future=%u ready_due=%u ready_fallback=%u ready_errors=%u scope=held-SDU-readiness-no-ingress irq=0\r\n",
        channel.generation,channel.stream_generation,channel.native.epoch,b->calls[2],b->calls[3],
        b->ready_gated,b->ready_empty,b->ready_future,b->ready_due,b->ready_fallback,b->ready_errors);
#endif
#endif
}
#endif
/* Called only by the existing quiet, retired ledger report. Scalar stack
 * workspace; the full fixed dictionary remains owned by the native slot. */
#ifdef WS63_AUDIO_QUERY_MEDIA
static __attribute__((noinline)) void rx_stamp_report(void)
{
    ws63_rx_stamp_stats h={0};
    uint16_t handle=channel.native.handle;
    uint32_t generation=channel.generation;
    audio_result r=ws63_native_iob_rx_stamp_read(handle,generation,&h,0,NULL);
    osal_printk("[AUDIOPCM] RX_STAMP_SCOPE version=1 result=%d generation=%u handle=%u descriptors=%u clean=%u sync=%u other=%u missing=%u sampled=%u overflow=%u irq=%d\r\n",
        r,generation,handle,h.descriptors,h.clean,h.sync,h.other,h.missing,h.sampled,h.overflow,osal_in_interrupt());
    for(unsigned i=0;r==AUDIO_OK && i<h.sampled;i++) {
        ws63_iob_rx_phase row;
        r=ws63_native_iob_rx_stamp_read(handle,generation,&h,i,&row);
        if(r!=AUDIO_OK)break;
        osal_printk("[AUDIOPCM] RX_STAMP_ROW i=%u n=%u event=%u scheduled=%u status=%u local=%u fine=%u remote=%u remote_fine=%u window=%u ref=%u age_us=%u rx=%u rx_fine=%u irq=%d\r\n",
            i,row.ordinal,row.event,row.scheduled_event,row.status,row.local_tick,row.fine,row.remote_tick,
            row.remote_fine,row.window,row.reference_sequence,row.reference_age_us,row.rx_coarse,row.rx_fine_raw,osal_in_interrupt());
#ifdef WS63_AUDIO_VENDOR_RX_BASE
        const uint16_t *a=h.base.words[0],*b=h.base.words[1];
        osal_printk("[AUDIOPCM] RX_STAMP_BASE version=1 generation=%u handle=%u i=%u n=%u event=%u first=%llu second=%llu irq=%d\r\n",
            generation,handle,i,row.ordinal,row.event,
            (unsigned long long)a[2]<<32 | (uint32_t)a[1]<<16 | a[0],
            (unsigned long long)b[2]<<32 | (uint32_t)b[1]<<16 | b[0],osal_in_interrupt());
#endif
    }
}
#endif
static __attribute__((noinline)) void rx_status_report(void)
{
    ws63_rx_status_summary h={0};ws63_rx_status_bin bin={0};
    audio_result r=ws63_native_iob_rx_status_read(channel.native.handle,channel.generation,&h,0,NULL);
    osal_printk("[AUDIOPCM] RX_STATUS version=1 result=%d handle=%u generation=%u descriptors=%u errors=%u missing_done=%u bins=%u overflow=%u saturated=%u mask=%u done=%u irq=%d\r\n",
        r,channel.native.handle,h.generation,h.descriptors,h.errors,h.missing_done,h.used,h.overflow,h.saturated,(unsigned)WS63_RX_STATUS_MASK,(unsigned)WS63_RX_STATUS_DONE,osal_in_interrupt());
    for(unsigned i=0;r==AUDIO_OK && i<h.used;i++) {
        r=ws63_native_iob_rx_status_read(channel.native.handle,channel.generation,&h,i,&bin);
        if(r!=AUDIO_OK)break;
        osal_printk("[AUDIOPCM] RX_STATUS_BIN i=%u signature=%u count=%u irq=%d\r\n",
            i,bin.signature,bin.count,osal_in_interrupt());
    }
}
#ifdef WS63_AUDIO_QUERY_MEDIA
/* Only called on the serialized, post-close task outlet. Keep the live
 * observer numeric and emit at most six blocks regardless of run length. */
static __attribute__((noinline)) void rx_event_report(const ws63_rx_boundary *b)
{
    const ws63_rxpd_track *t=&b->track;
    unsigned kept=b->descriptors<WS63_QUERY_RXPD_EVENTS?b->descriptors:WS63_QUERY_RXPD_EVENTS;
    osal_printk("[AUDIOPCM] RX_EVENT_TRACK version=1 generation=%u handle=%u cookie=%u first=%u descriptors=%u kept=%u capacity=%u discontinuities=%u overflow=%u irq=%d\r\n",
        channel.generation,channel.native.handle,b->cookie,t->first,b->descriptors,kept,
        (unsigned)WS63_QUERY_RXPD_EVENTS,t->discontinuities,b->descriptors-kept,osal_in_interrupt());
    for(unsigned start=0;start<kept;start+=64u) {
        char codes[65];
        unsigned n=kept-start<64u?kept-start:64u;
        for(unsigned i=0;i<n;i++) {
            unsigned pos=start+i;
            codes[i]="0123456789abcdef"[(t->packed[pos/2u]>>((pos&1u)*4u))&15u];
        }
        codes[n]=0;
        osal_printk("[AUDIOPCM] RX_EVENT_BLOCK offset=%u codes=%s\r\n",start,codes);
    }
#ifdef WS63_AUDIO_VENDOR_RXPD_WINDOW
    /* Slots are physical. Order by descriptor n, never by event or index. */
    osal_printk("[AUDIOPCM] RX_EDGE_SCOPE version=1 generation=%u handle=%u cookie=%u descriptors=%u first_n=%u ambiguous=%u irq=%d\r\n",
        channel.generation,channel.native.handle,b->cookie,b->descriptors,b->edge_first,b->ambiguous,osal_in_interrupt());
    for(unsigned i=0;i<WS63_RX_EDGE_ROWS;i++) {
        const ws63_rx_edge *r=&b->edge[i];
        if(r->n)osal_printk("[AUDIOPCM] RX_EDGE_ROW n=%u event=%u index=%u status=%u control=%u word=%u coarse=%u fine_raw=%u\r\n",
            r->n,r->event,r->index,r->status,r->control,r->word,r->coarse,r->fine_raw);
    }
#endif
}
#endif
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
/* Independent of RX_GUARD v1. Emit at retirement, never in the ISR.
 * Preserve the two first rejection classes even beyond the small edge. */
static __attribute__((noinline)) void rx_label_report(const ws63_rx_boundary *b)
{
    osal_printk("[AUDIOPCM] RX_LABEL_SCOPE version=1 generation=%u handle=%u cookie=%u descriptors=%u first_n=%u ambiguous=%u irq=%d first8=%u first16=%u\r\n",
        channel.generation,channel.native.handle,b->cookie,b->descriptors,b->edge_first,b->ambiguous,
        osal_in_interrupt(),b->labels.first[0],b->labels.first[1]);
    for(unsigned i=0;i<WS63_RX_EDGE_ROWS+WS63_RX_LABEL_CODES;i++) {
        const ws63_rx_edge *r=i<WS63_RX_EDGE_ROWS?&b->edge[i]:&b->labels.extra[i-WS63_RX_EDGE_ROWS];
        if(r->n)osal_printk("[AUDIOPCM] RX_LABEL_ROW n=%u event=%u index=%u status=%u word=%u valid=%u w12=%u w14=%u w24=%u before=%u after=%u head0=%u head1=%u clock0=%u clock1=%u\r\n",
            r->n,r->event,r->index,r->status,r->word,r->label,r->raw12,r->raw14,r->raw24,
            r->before.flags,r->after.flags,r->before.head,r->after.head,r->before.clock,r->after.clock);
    }
}
static __attribute__((noinline)) void rx_guard_report(const ws63_rx_boundary *b)
{
    osal_printk("[AUDIOPCM] RX_GUARD_SCOPE version=1 generation=%u handle=%u cookie=%u descriptors=%u first_n=%u ambiguous=%u irq=%d\r\n",
        channel.generation,channel.native.handle,b->cookie,b->descriptors,b->edge_first,b->ambiguous,osal_in_interrupt());
    for(unsigned i=0;i<WS63_RX_EDGE_ROWS;i++) {
        const ws63_rx_edge *r=&b->edge[i];
        if(r->n)osal_printk("[AUDIOPCM] RX_GUARD_ROW n=%u event=%u index=%u before=%u after=%u head0=%u head1=%u clock0=%u clock1=%u\r\n",
            r->n,r->event,r->index,r->before.flags,r->after.flags,r->before.head,r->after.head,
            r->before.clock,r->after.clock);
    }
}
#endif
static __attribute__((noinline)) void rx_custody_report(void)
{
    /* Serialized retirement outlet only. Fixed task workspace, never a media
     * queue or a per-frame print. Counts are component lifetime, not SDUs. */
    static ws63_native_rx_custody q;
    audio_result r=ws63_native_iob_rx_custody_read(&q);
    osal_printk("[AUDIOPCM] RX_CUSTODY version=1 parent=%u result=%d offered=%u freed=%u copied=%u blocked=%u stale=%u invalid=%u full=%u quarantined=%u copy_retired=%u copy_cancelled=%u binds=%u unbinds=%u saturated=%u queued=%u delivered=%u used=%u borrowed=%u active_bindings=%u scope=component-lifetime irq=%d\r\n",
        channel.generation,r,q.offered,q.freed,q.copied,q.blocked,q.stale,q.invalid,q.full,q.quarantined,
        q.copy_retired,q.copy_cancelled,q.binds,q.unbinds,q.saturated,q.queued,q.delivered,q.used,q.borrowed,
        q.active_bindings,osal_in_interrupt());
}
#ifdef WS63_AUDIO_VENDOR_TURN
static __attribute__((noinline)) void turn_report(void)
{
    const ws63_turn_log *s=ws63_turn_closed(channel.generation,channel.native.handle);
    if(!s)return;
    osal_printk("[AUDIOPCM] RX_TURN version=1 parent=%u handle=%u install=%u count=%u capacity=%u errors=%u overflow=%u words=%u irq=0\r\n",
        s->generation,s->handle,s->installation,s->count,WS63_TURN_LIMIT,s->errors,s->overflow,WS63_TURN_WORDS);
    for(unsigned e=0;e<s->count;e+=WS63_TURN_PER_LINE) {
        char line[WS63_TURN_WORDS*WS63_TURN_PER_LINE*4+1];
        unsigned n=0;
        for(unsigned i=e;i<e+WS63_TURN_PER_LINE && i<s->count;i++)
            for(unsigned j=0;j<WS63_TURN_WORDS;j++)
                for(unsigned k=4;k;k--)line[n++]="0123456789abcdef"[(s->rows[i][j]>>(4u*(k-1u)))&15u];
        line[n]=0;
        osal_printk("[AUDIOPCM] RX_TURN_BLOCK offset=%u data=%s\r\n",e,line);
    }
}
#endif
#ifdef WS63_AUDIO_VENDOR_TX_RETIRE
static __attribute__((noinline)) void tx_retire_report(void)
{
    /* Called from the same post-close outlet as TX_LEDGER. Do not read
     * old descriptors or the native clock here. */
    const ws63_tx_retire_trace *t=&channel.tx_retire;
    if(!channel.tx_final_valid || !channel.native.native_retired || osal_in_interrupt())return;
#ifdef WS63_AUDIO_QUERY_RESTART
    osal_printk("[AUDIOPCM] TX_RETIRE_TRACK version=2 parent=%u epoch=%u handle=%u count=%u capacity=%u overflow=%u words=%u first_source=%u first_count=%u second_source=%u identity_errors=%u irq=0\r\n",
        channel.generation,channel.native.epoch,channel.native.handle,t->used,WS63_TX_PD_LIMIT,t->omitted,
        (unsigned)WS63_RETIRE_WORDS,t->first_source,t->first_count,t->second_source,t->identity_errors);
#else
    osal_printk("[AUDIOPCM] TX_RETIRE_TRACK version=1 parent=%u source=%u epoch=%u handle=%u count=%u capacity=%u overflow=%u words=%u irq=0\r\n",
        channel.generation,channel.tx_started_generation,channel.native.epoch,channel.native.handle,
        t->used,WS63_TX_PD_LIMIT,t->omitted,(unsigned)WS63_RETIRE_WORDS);
#endif
    for(unsigned i=0;i<t->used;i+=WS63_RETIRE_PER_LINE) {
        char line[WS63_RETIRE_TEXT];
        ws63_tx_retire_encode(t,i,line);
        osal_printk("[AUDIOPCM] TX_RETIRE_BLOCK offset=%u data=%s\r\n",i,line);
    }
#ifdef WS63_AUDIO_VENDOR_FLUSH_FIRST
    osal_printk("[AUDIOPCM] TX_FLUSH_FIRST_SCOPE version=1 parent=%u source=%u epoch=%u handle=%u count=%u capacity=%u overflow=%u words=1 head_hit=unknown irq=0\r\n",
        channel.generation,channel.tx_started_generation,channel.native.epoch,channel.native.handle,
        t->used,WS63_TX_PD_LIMIT,t->omitted);
    for(unsigned i=0;i<t->used;i+=WS63_FIRST_PER_LINE) {
        char line[WS63_RETIRE_TEXT];
        ws63_tx_first_encode(t,i,line);
        osal_printk("[AUDIOPCM] TX_FLUSH_FIRST_BLOCK offset=%u data=%s\r\n",i,line);
    }
#endif
    osal_printk("[AUDIOPCM] TX_PD10_SCOPE version=1 parent=%u epoch=%u handle=%u rows=%u omitted=%u returned=%u m000=%u m080=%u m100=%u m180=%u irq=0\r\n",
        channel.generation,channel.native.epoch,channel.native.handle,t->used,t->omitted,channel.tx_final.returned,
        (unsigned)t->pd10[0],(unsigned)t->pd10[1],(unsigned)t->pd10[2],(unsigned)t->pd10[3]);
#ifdef WS63_AUDIO_VENDOR_TURN
    turn_report();
#endif
}
#endif
#if defined(WS63_RX_PRIOR_HISTORY) && defined(WS63_RX_FIFO_WAIT)
static __attribute__((noinline)) void cross_report(const ws63_rx_fifo_wait *p,unsigned slot)
{
    const struct ws63_rx_cross_sample *v=&p->peak;
    osal_printk("[AUDIOPCM] RX_CROSS_SELECT version=1 parent=%u slot=%u stream=%u epoch=%u n=%u max_us=%u result=%d irq=%d\r\n",
        channel.generation,slot,p->stream,p->epoch,v->calls,v->delay_us,v->result,osal_in_interrupt());
    if(!v->calls)return;
    osal_printk("[AUDIOPCM] RX_CROSS_TIME version=1 slot=%u group=%llu queued=%llu check=%llu edge=%u reason=%u take=%llu parsed=%llu complete=%llu projected=%llu target=%llu decision=%llu irq=%d\r\n",
        slot,(unsigned long long)v->group,(unsigned long long)v->queued_us,(unsigned long long)v->check_us,
        v->edge,v->reason,(unsigned long long)v->take_us,(unsigned long long)v->parsed_us,
        (unsigned long long)v->complete_us,(unsigned long long)v->projected_us,
        (unsigned long long)v->target_us,(unsigned long long)v->decision_us,osal_in_interrupt());
    osal_printk("[AUDIOPCM] RX_CROSS_ID version=1 slot=%u stage=%u notify_token=%u notify_post=%u take_token=%u take_post=%u irq=%d\r\n",
        slot,v->stage,v->notify_token,v->notify_post,v->take_token,v->take_post,osal_in_interrupt());
    if(v->result!=AUDIO_OK)return;
    const ws63_rx_prior *h=&v->prior;
    osal_printk("[AUDIOPCM] RX_CROSS_PRIOR version=1 slot=%u entered=%llu exit=%llu before=%llu age=%u reserve=%llu next_enter=%llu at=%llu mark=%u total=%u used=%u overflow=%u history_overflow=%u irq=%d\r\n",
        slot,(unsigned long long)h->entered_us,(unsigned long long)h->exit_us,
        (unsigned long long)h->before_us,h->age_us,(unsigned long long)h->reserve_us,
        (unsigned long long)h->next_enter_us,(unsigned long long)h->notify.at_us,
        h->notify.mark,h->total,h->used,h->overflow,h->history_overflow,osal_in_interrupt());
    osal_printk("[AUDIOPCM] RX_PRIOR_TICKET version=1 slot=%u post=%u parent=%u stream=%u index=%u ticket=%u matches=%u irq=%d\r\n",
        slot,h->notify_post,h->tx_parent,h->tx_stream,h->tx_index,h->tx_ticket,v->tx_matches,osal_in_interrupt());
    if(v->tx_matches==1) {
        const ws63_recent_publish *t=&v->tx;
        osal_printk("[AUDIOPCM] RX_PRIOR_SUBMIT version=1 slot=%u ticket=%u edge=%u intended=%llu assigned=%u target=%llu cutoff=%llu selected=%llu stage=%u result=%d irq=%d\r\n",
            slot,t->ticket,t->edge,(unsigned long long)t->intended,t->assigned,
            (unsigned long long)t->target,(unsigned long long)t->through_us,
            (unsigned long long)t->selected_us,t->stage,t->result,osal_in_interrupt());
    }
    for(unsigned j=0;j<h->used && j<WS63_RX_PRIOR_POINTS;++j) {
        const ws63_host_stage_point *a=&h->points[j];
        osal_printk("[AUDIOPCM] RX_CROSS_NEXT version=1 slot=%u i=%u at=%llu mark=%u stage=%u irq=%d\r\n",
            slot,j,(unsigned long long)a->at_us,a->mark,a->stage,osal_in_interrupt());
    }
}
#endif
static __attribute__((noinline)) void tx_ledger_report(void)
{
    /* After native close, once per channel. Read the owner-held snapshot, not
     * an additional large stack copy. Counts measure retirement, not peer RX. */
    const ws63_native_tx_stats *s=&channel.tx_final;
#ifdef WS63_AUDIO_VENDOR_TX_RETIRE
    tx_retire_report();
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    service_timing_report();
    osal_printk("[AUDIOPCM] TX_TARGET_SCOPE generation=%u waits=%u missed=%u rejected=%u irq=0\r\n",
        channel.generation,s->target_waits,s->target_missed,s->target_rejected);
#endif
    osal_printk("[AUDIOPCM] TX_LEDGER generation=%u valid=%u submitted=%u programmed=%u returned=%u cancelled=%u expired=%u security=%u collected=%u free=%u queued=%u inflight=%u done=%u raw00=%u raw80=%u raw08=%u raw88=%u last8=%u last10=%u irq=%d\r\n",
        channel.generation,channel.tx_final_valid,s->submitted,s->programmed,s->returned,s->cancelled,
        s->expired,s->security,s->collected,s->free,s->queued,s->inflight,s->completed,
        s->raw[0],s->raw[1],s->raw[2],s->raw[3],s->last_status8,s->last_status10,osal_in_interrupt());
    osal_printk("[AUDIOPCM] TX_DRAIN_SCOPE version=1 generation=%u started=%u ended=%u collisions=%u held=%u irq=%d\r\n",
        channel.generation,s->drains_started,s->drains_ended,s->drain_collisions,s->drain_held,osal_in_interrupt());
    osal_printk("[AUDIOPCM] TX_COUNTER_SCOPE generation=%u groups=%u quota_waits=%u faults=%u new_packets=%u used=%u batch_high=%u descriptor_base=%llu wire_base=%llu irq=%d\r\n",
        channel.generation,s->program_groups,s->group_quota_waits,s->counter_faults,
        s->new_packets,s->counter_used,s->batch_high,(unsigned long long)s->descriptor_base,
        (unsigned long long)s->wire_base,osal_in_interrupt());
    osal_printk("[AUDIOPCM] TX_ACCEPT_SCOPE generation=%u expired_before_copy=%u expired_after_copy=%u clock_errors=%u saturated=%u irq=%d\r\n",
        channel.generation,s->reject_expired_before_copy,s->reject_expired_after_copy,s->reject_clock,
        s->reject_saturated,osal_in_interrupt());
    osal_printk("[AUDIOPCM] TX_WINDOW_SCOPE version=1 generation=%u receipt=%u before_copy=%u after_copy=%u publication=%u saturated=%u scope=single-PDU-owner-lifetime irq=%d\r\n",
        channel.generation,s->reject_window_receipt,s->reject_window_before_copy,
        s->reject_window_after_copy,s->reject_window_publication,s->reject_saturated,osal_in_interrupt());
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
    osal_printk("[AUDIOPCM] TX_COPY_SCOPE generation=%u checked=1 rejected=%u irq=%d\r\n",
        channel.generation,s->reject_copy,osal_in_interrupt());
#endif
    const ws63_native_tx_result *held=&s->longest_residency;
    osal_printk("[AUDIOPCM] TX_RESIDENCY generation=%u samples=%u invalid=%u ticket=%u bytes=%u event=%u submitted_us=%llu programmed_us=%llu returned_us=%llu collected_us=%llu result=%d irq=%d\r\n",
        channel.generation,s->residency_samples,s->residency_invalid,held->ticket,held->length,held->native_event,
        (unsigned long long)held->submitted_us,(unsigned long long)held->programmed_us,
        (unsigned long long)held->returned_us,(unsigned long long)held->collected_us,held->result,osal_in_interrupt());
    osal_printk("[AUDIOPCM] TX_RESIDENCY_ORIGIN generation=%u source_generation=%u ticket=%u valid=%u irq=%d\r\n",
        channel.generation,held->source_generation,held->ticket,held->generated_valid,osal_in_interrupt());
    const ws63_native_tx_delay *stages[]={&s->submit_program,&s->program_return,&s->return_collect};
    for(unsigned i=0;i<3;i++) {
        const ws63_native_tx_delay *d=stages[i];
        osal_printk("[AUDIOPCM] TX_DELAY generation=%u stage=%u samples=%u invalid=%u sum_us=%llu max_us=%llu scope=local-tcxo irq=%d\r\n",
            channel.generation,i,d->samples,d->invalid,(unsigned long long)d->sum_us,
            (unsigned long long)d->max_us,osal_in_interrupt());
    }
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    const ws63_service_timing *timing=&channel.timing;
    for(unsigned i=0;i<timing->turn.used;i++)for(unsigned j=0;j<2;j++) {
        const ws63_turn_stream *w=&timing->turn.rows[i];
        const ws63_turn_edge *r=&w->edge[j];
        const uint16_t *v=r->reason;
        osal_printk("[AUDIOPCM] TURN_EDGE version=1 parent=%u slot=%u stream=%u edge=%u checks=%u owner=%u control=%u priority=%u dirty_control=%u dirty_rx=%u empty=%u held=%u sink=%u fifo=%u early=%u late=%u credit=%u race=%u bound=%u published=%u expired=%u other=%u overflow=%u irq=%d\r\n",
            channel.generation,i,w->stream,j+1u,r->seen,v[TURN_OWNER],v[TURN_CONTROL],v[TURN_PRIORITY],
            v[TURN_DIRTY_CONTROL],v[TURN_DIRTY_RX],v[TURN_EMPTY],v[TURN_HELD],v[TURN_PLAY],v[TURN_FIFO],
            v[TURN_EARLY],v[TURN_EXPIRED],v[TURN_CREDIT],v[TURN_RACE],v[TURN_BOUND],
            r->published,r->expired,r->other,(unsigned)(r->saturated || timing->turn.overflow),osal_in_interrupt());
    }
    osal_printk("[AUDIOPCM] TX_TURN version=1 parent=%u considered=%u before=%u after=%u matched=%u expired=%u other=%u different=%u pending=%u irq=%d\r\n",
        channel.generation,timing->turn.considered,timing->turn.early[0],timing->turn.early[1],
        timing->turn.matched,timing->turn.expired,timing->turn.stale,timing->turn.different,
        timing->turn.ticket,osal_in_interrupt());
    for(unsigned i=0;i<2;++i) {
#if defined(WS63_AUDIO_PCM_RX_AFTER_LLCP) && defined(WS63_AUDIO_PCM_RX_ENTRY)
        const ws63_turn_stream *w=&timing->turn.rows[i];
        const struct ws63_ingress_pass *a=channel.ingress[i];
#ifdef WS63_TURN_RX_GAP
        const uint16_t *gaps=w->gap_blocked;
#ifdef WS63_AUDIO_TURN_REJOIN
        osal_printk("[AUDIOPCM] TURN_REJOIN version=1 parent=%u slot=%u stream=%u fit=%u bound=%u published=%u expired=%u other=%u irq=%d\r\n",
            channel.generation,i,w->stream,w->rejoin_fit,w->rejoin_bound,w->rejoin_published,
            w->rejoin_expired,w->rejoin_other,osal_in_interrupt());
#endif
        osal_printk("[AUDIOPCM] GAP_BARRIER version=1 parent=%u slot=%u stream=%u blocked=%u,%u,%u,%u,%u,%u,%u,%u irq=%d\r\n",
            channel.generation,i,w->stream,gaps[GAP_LINEAGE],gaps[GAP_NEIGHBOR],gaps[GAP_DELIVERY],
            gaps[GAP_HELD],gaps[GAP_CLOCKS],gaps[GAP_PENDING],gaps[GAP_AGE],gaps[GAP_SLACK],osal_in_interrupt());
        osal_printk("[AUDIOPCM] TURN_GAP version=1 parent=%u slot=%u stream=%u fit=%u bound=%u published=%u expired=%u other=%u pending=%u overflow=%u irq=%d\r\n",
            channel.generation,i,w->stream,w->gap_fit,w->gap_bound,w->gap_published,w->gap_expired,
            w->gap_other,w->gap_ticket,(unsigned)(w->edge[1].saturated || timing->turn.overflow),osal_in_interrupt());
#endif
#ifdef WS63_TURN_OLD_AXIS
        osal_printk("[AUDIOPCM] UPDATE_TURN version=1 parent=%u slot=%u stream=%u waiting=%u eligible=%u due=%u bound=%u published=%u expired=%u other=%u irq=%d\r\n",
            channel.generation,i,w->stream,w->waiting,w->eligible,w->due,w->bound,w->published,
            w->expired,w->other,osal_in_interrupt());
#endif
        osal_printk("[AUDIOPCM] TAIL_PLAY version=1 parent=%u slot=%u stream=%u checked=%u consumed=%u open=%u irq=%d\r\n",
            channel.generation,i,w->stream,channel.tail_play[i].checked,channel.tail_play[i].consumed,
            channel.tail_play[i].open,osal_in_interrupt());
        osal_printk("[AUDIOPCM] AUTH_PLAY version=1 parent=%u slot=%u stream=%u checked=%u consumed=%u open=%u irq=%d\r\n",
            channel.generation,i,w->stream,channel.auth_play[i].checked,channel.auth_play[i].consumed,
            channel.auth_play[i].open,osal_in_interrupt());
        osal_printk("[AUDIOPCM] SINK_SPLIT version=1 parent=%u slot=%u stream=%u turn_due=%u,%u held_due=%u,%u rx_due=%u,%u,%u no_hint=%u,%u,%u early_play=%u dispatch=%u delivered=%u late=%u irq=%d\r\n",
            channel.generation,i,w->stream,w->edge[0].sink_due,w->edge[1].sink_due,
            w->edge[0].held_due,w->edge[1].held_due,a[0].play_due,a[1].play_due,a[2].play_due,
            a[0].no_target,a[1].no_target,a[2].no_target,channel.early_play[i],
            channel.after_public[i].due,channel.after_public[i].delivered,
            channel.after_public[i].late,osal_in_interrupt());
#endif
        const ws63_queue_slack *p=&channel.queue_slack[i];
        osal_printk("[AUDIOPCM] QUEUE_SLACK version=1 parent=%u slot=%u stream=%u valid=%u invalid=%u min_us=%u max_us=%u bins=%u,%u,%u,%u,%u overflow=%u irq=%d\r\n",
            channel.generation,i,p->stream,p->valid,p->invalid,p->min_us,p->max_us,
            p->bins[0],p->bins[1],p->bins[2],p->bins[3],p->bins[4],channel.queue_slack_overflow,osal_in_interrupt());
    }
#endif
#ifdef WS63_RX_FIFO_WAIT
    for(unsigned i=0;i<2;++i) {
        const ws63_rx_fifo_wait *p=&channel.fifo_wait[i];
        osal_printk("[AUDIOPCM] RX_FIFO_WAIT version=1 parent=%u slot=%u stream=%u epoch=%u n=%u err=%u ov=%u max_us=%u bins=%u,%u,%u,%u,%u,%u active=%u,%u unknown=%u peak=%u,%u,%u,%u irq=%d\r\n",
            channel.generation,i,p->stream,p->epoch,p->samples,p->errors,channel.fifo_overflow,p->max_us,
            p->bins[0],p->bins[1],p->bins[2],p->bins[3],p->bins[4],p->bins[5],p->same,p->cross,p->unknown,
            p->event,p->route,p->notify_post,p->take_post,osal_in_interrupt());
#ifdef WS63_RX_NOTIFY_STAGE
#ifdef WS63_TURN_OLD_AXIS
        const uint16_t *seen=p->deferred,*late=p->late_deferred;
        osal_printk("[AUDIOPCM] RX_FIRST_BARRIER version=1 parent=%u slot=%u stream=%u epoch=%u n=%u,%u,%u,%u,%u,%u late=%u,%u,%u,%u,%u,%u edge=%u,%u,%u edge_late=%u,%u,%u early=%u past=%u rest=%u unknown=%u pending=%u span=%u,%u,%u,%u irq=%d\r\n",
            channel.generation,i,p->stream,p->epoch,seen[0],seen[1],seen[2],seen[3],seen[4],seen[5],
            late[0],late[1],late[2],late[3],late[4],late[5],p->by_edge[0],p->by_edge[1],p->by_edge[2],
            p->late_edge[0],p->late_edge[1],p->late_edge[2],p->seen_before,p->late_at_first,
            p->without_check,p->unresolved,p->first.reason!=0,p->retained,p->irq_covers,p->irq_after,
            p->irq_unknown,osal_in_interrupt());
#endif
#ifdef WS63_RX_PRIOR_HISTORY
        cross_report(p,i);
#endif
        for(unsigned j=0;j<2;++j) {
            const uint16_t *a=p->phase[j],*b=p->phase_late[j];
            osal_printk("[AUDIOPCM] RX_FIFO_PHASE version=1 parent=%u slot=%u stream=%u epoch=%u cross=%u n=%u,%u,%u,%u,%u,%u late=%u,%u,%u,%u,%u,%u all=%u,%u,%u adjacent=%u,%u,%u irq=%d\r\n",
                channel.generation,i,p->stream,p->epoch,j,a[0],a[1],a[2],a[3],a[4],a[5],
                b[0],b[1],b[2],b[3],b[4],b[5],p->at_take,p->after_take,p->no_target,
                channel.ingress[i][0].adjacent,channel.ingress[i][1].adjacent,channel.ingress[i][2].adjacent,
                osal_in_interrupt());
        }
#endif
    }
#endif
    osal_printk("[AUDIOPCM] TX_STARTUP_SCOPE parent=%u generation=%u count=%u irq=%d\r\n",
        channel.generation,channel.tx_started_generation,channel.tx_startup_count,osal_in_interrupt());
    for(unsigned i=0;i<channel.tx_startup_count;i++) {
        const ws63_native_tx_result *r=&channel.tx_startup[i];
#ifdef WS63_AUDIO_VENDOR_TX_PD
        const ws63_tx_pd_snapshot *d=&r->pd;
        osal_printk("[AUDIOPCM] TX_PD slot=%u parent=%u source=%u ticket=%u handle=%u index=%u pd=%u p0=%u f=%u armed=%u prog4=%u prog8=%u prog24=%u irq=%d\r\n",
            i,r->generation,r->source_generation,r->ticket,d->handle,d->index,d->pd,d->original,d->offset,
            d->armed,d->program4,r->programmed_status8,d->program24,osal_in_interrupt());
        osal_printk("[AUDIOPCM] TX_HEAD slot=%u ticket=%u observed=%u cb=%u event=%u result=%d head=%u end=%u sed26=%u sed100=%u sed156=%u irq=%d\r\n",
            i,r->ticket,d->observed,d->callback,d->event,d->native_result,d->head,d->head_end,
            d->sed26,d->sed100,d->sed156,osal_in_interrupt());
        osal_printk("[AUDIOPCM] TX_WORDS slot=%u ticket=%u w4=%u w8=%u w10=%u w18=%u w22=%u w24=%u retire_event=%u r8=%u r10=%u pc=%u ctx=%u irq=%d\r\n",
            i,r->ticket,d->pd4,d->pd8,d->pd10,d->pd18,d->pd22,d->pd24,d->retire_event,
            r->status8,r->status10,r->retire_pc,r->retire_context,osal_in_interrupt());
#endif
        osal_printk("[AUDIOPCM] TX_STARTUP slot=%u parent=%u generation=%u ticket=%u bytes=%u raw=%u packet=%llu wire=%llu event=%u submitted_us=%llu programmed_us=%llu returned_us=%llu collected_us=%llu result=%d irq=%d\r\n",
            i,r->generation,channel.tx_started_generation,r->ticket,r->length,r->raw_valid,
            (unsigned long long)r->packet_counter,(unsigned long long)r->wire_counter,r->native_event,
            (unsigned long long)r->submitted_us,(unsigned long long)r->programmed_us,
            (unsigned long long)r->returned_us,(unsigned long long)r->collected_us,r->result,osal_in_interrupt());
        osal_printk("[AUDIOPCM] TX_ORIGIN slot=%u generation=%u source_generation=%u ticket=%u valid=%u generated_us=%llu deadline_us=%llu submitted_us=%llu programmed_us=%llu irq=%d\r\n",
            i,r->generation,r->source_generation,r->ticket,r->generated_valid,
            (unsigned long long)r->generated_us,(unsigned long long)r->deadline_us,(unsigned long long)r->submitted_us,
            (unsigned long long)r->programmed_us,osal_in_interrupt());
        osal_printk("[AUDIOPCM] TX_ACCEPT slot=%u generation=%u source_generation=%u ticket=%u valid=%u copy_begin_us=%llu before_us=%llu after_us=%llu deadline_us=%llu bytes=%u irq=%d\r\n",
            i,r->generation,r->source_generation,r->ticket,r->accepted_valid,
            (unsigned long long)r->copy_begin_us,(unsigned long long)r->submitted_us,
            (unsigned long long)r->accepted_us,(unsigned long long)r->deadline_us,r->length,osal_in_interrupt());
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
        osal_printk("[AUDIOPCM] TX_COLLECT slot=%u generation=%u source_generation=%u ticket=%u targeted=%u valid=%u target=%llu after_us=%llu through_us=%llu wire=%llu irq=0\r\n",
            i,r->generation,r->source_generation,r->ticket,r->targeted,r->collection_valid,(unsigned long long)r->target_wire_counter,
            (unsigned long long)r->collect_after_us,(unsigned long long)r->collect_through_us,(unsigned long long)r->wire_counter);
#endif
    }
#ifdef WS63_AUDIO_PCM_RX_WAKE_DRAIN
    ws63_receive_drain_stats drain={0};audio_result drain_read=ws63_native_work_receive_stats(&drain);
    osal_printk("[AUDIOPCM] WORK_RX_DRAIN "
#ifdef WS63_AUDIO_PCM_RX_QUEUED_WAKE_DEFER
        "version=4 queued_deferred=%u "
#else
        "version=3 "
#endif
        "parent=%u read=%d checks=%u cleared=%u preserved=%u empty_wakes=%u deferred=%u relay_deferred=%u rejected=%u mask=%u saturated=%u scope=boot-native-FIFO-empty-not-SDU-count irq=0\r\n",
#ifdef WS63_AUDIO_PCM_RX_QUEUED_WAKE_DEFER
        drain.queued_deferred,
#endif
        channel.generation,drain_read,drain.checks,drain.cleared,drain.preserved,drain.empty_wakes,
        drain.deferred,drain.relay_deferred,drain.rejected,drain.source_mask,drain.saturated);
#endif
    static ws63_native_work_stats w;ws63_native_work_get_stats(&w);
    osal_printk("[AUDIOPCM] TX_WAKE signals=%u wakes=%u rearms=%u timeouts=%u errors=%u posted=%u executed=%u coalesced=%u context_errors=%u submit_signals=%u deadline_signals=%u control_signals=%u irq=%d\r\n",
        w.signals,w.wakes,w.rearms,w.wait_timeouts,w.signal_errors,w.posted,w.executed,w.coalesced,w.context_errors,w.submit_signals,w.deadline_signals,w.control_signals,osal_in_interrupt());
#ifdef WS63_AUDIO_PCM_RELAY_SUBMIT_DEFER
    osal_printk("[AUDIOPCM] RELAY_SUBMIT_WAKE version=1 deferred=%u restored=%u scope=boot-not-wakes-saved irq=%d\r\n",
        w.relay_submit_deferred,w.relay_submit_restored,osal_in_interrupt());
#endif
    osal_printk("[AUDIOPCM] RX_WAKE signals=%u irq=0\r\n",w.receive_signals);
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
    osal_printk("[AUDIOPCM] HOST_DEADLINE_WAKE version=1 signals=%u queued=%u active=%u irq=0\r\n",
        w.host_timer_signals,w.host_timer_queued,w.host_timer_active);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    osal_printk("[AUDIOPCM] SOURCE_DEADLINE_WAKE version=1 preserved=%u offers=%u scope=boot-level-wake irq=0\r\n",
        w.deadline_preserved,w.deadline_offers);
    osal_printk("[AUDIOPCM] SOURCE_OVERDUE_WAKE version=2 requests=%u scope=boot-level-host-hint irq=0\r\n",
        w.overdue_source_requests);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
    osal_printk("[AUDIOPCM] SOURCE_PREPARE version=1 calls=%u ready=%u used=%u irq=0\r\n",
        w.prepare_calls,w.prepare_ready,w.prepare_used);
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    osal_printk("[AUDIOPCM] SOURCE_HOST_CLAIM version=1 used=%u irq=0\r\n",w.host_prepare_used);
#endif
#endif
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
    idle_timeout_report();
#endif
    /* Final task snapshot after channel close. Global since initialization,
     * not per-session application delivery and not a raw-status decoder. */
    static ws63_native_stats rx;ws63_native_iob_stats(&rx);
#ifdef WS63_AUDIO_QUERY_MEDIA
    static ws63_rx_boundary boundary;
    memset(&boundary,0,sizeof(boundary));
    audio_result boundary_result=ws63_native_iob_rx_boundary_read(channel.native.handle,
                                                                 channel.generation,&boundary);
    osal_printk("[AUDIOPCM] RX_BOUNDARY version=1 result=%d generation=%u handle=%u cookie=%u valid=%u zero=%u lt4=%u four=%u gt4=%u first_gt4=%u event=%u forwarded=%u unowned=%u no_content=%u ambiguous=%u irq=%d\r\n",
        boundary_result,channel.generation,channel.native.handle,boundary.cookie,boundary.valid,
        boundary.zero,boundary.shorter,boundary.four,boundary.larger,boundary.first_length,
        boundary.first_event,boundary.forwarded,boundary.unowned,boundary.no_content,
        boundary.ambiguous,osal_in_interrupt());
    osal_printk("[AUDIOPCM] RX_LENGTH version=1 result=%d generation=%u handle=%u cookie=%u queried=%u returned_zero=%u unchanged=%u minus_four=%u other=%u first_raw=%u first_returned=%u event=%u nonzero=%u nonzero_event=%u irq=%d\r\n",
        boundary_result,channel.generation,channel.native.handle,boundary.cookie,
        boundary.queried,boundary.returned_zero,boundary.unchanged,boundary.minus_four,
        boundary.other,boundary.first_raw,boundary.first_returned,boundary.first_query_event,
        boundary.first_nonzero,boundary.first_nonzero_event,osal_in_interrupt());
    unsigned head=boundary.descriptors<WS63_QUERY_RXPD_HEAD?boundary.descriptors:WS63_QUERY_RXPD_HEAD;
    osal_printk("[AUDIOPCM] RXPD_SCOPE version=1 result=%d generation=%u handle=%u cookie=%u descriptors=%u missing=%u head=%u omitted=%u bins=%u overflow=%u irq=%d\r\n",
        boundary_result,channel.generation,channel.native.handle,boundary.cookie,boundary.descriptors,
        boundary.missing_done,head,boundary.descriptors-head,boundary.used,boundary.overflow,osal_in_interrupt());
    for(unsigned i=0;i<head;i++) {
        const ws63_rxpd_word *r=&boundary.head[i];
        osal_printk("[AUDIOPCM] RXPD_HEAD n=%u event=%u index=%u status=%u word=%u\r\n",
            i+1,r->event,r->index,r->status,r->word);
    }
    for(unsigned i=0;i<boundary.used;i++) {
        const ws63_rxpd_bin *e=&boundary.errors[i];
        osal_printk("[AUDIOPCM] RXPD_ERROR n=%u event=%u index=%u status=%u word=%u count=%u\r\n",
            e->ordinal,e->first.event,e->first.index,e->first.status,e->first.word,e->count);
    }
    if(boundary_result==AUDIO_OK)rx_event_report(&boundary);
#endif
    osal_printk("[AUDIOPCM] RX_NATIVE descriptors=%u errors=%u valid=%u queued=%u delivered=%u released=%u overflow=%u invalid=%u stale=%u used=%u high=%u missing_done=%u masked=%u error_or=%u first_error=%u last_status=%u irq=%d\r\n",
        rx.rx_descriptors,rx.rx_error_frames,rx.valid_frames,rx.queued,rx.delivered,rx.released,
        rx.overflow,rx.invalid,rx.stale_rx,rx.used,rx.high_water,rx.rx_missing_done,rx.rx_masked,
        rx.rx_error_or,rx.rx_first_error,rx.last_rx_status,osal_in_interrupt());
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
    if(boundary_result==AUDIO_OK)rx_guard_report(&boundary);
#endif
    osal_printk("[AUDIOPCM] RX_DRAIN_SCOPE version=1 generation=%u native_epoch=%u owner_epoch=%u handle=%u kind=%u cookie=%u sequence=%u epoch=%u started=%u ended=%u held=%u initialized=%u periodic_used=%u irq=0\r\n",
        channel.generation,channel.native.epoch,channel.rx_drain_epoch,channel.rx_drain.handle,channel.rx_drain.kind,channel.rx_drain.cookie,channel.rx_drain.sequence,channel.rx_drain.epoch,
        channel.rx_drains_started,channel.rx_drains_ended,channel.rx_drain_held,channel.rx.initialized,channel.rx.stats.used);
    osal_printk("[AUDIOPCM] RX_DRAIN_NATIVE version=1 blocked_descriptors=%u discarded_copies=%u scope=component-lifetime-not-air irq=0\r\n",
        rx.rx_paused_descriptors,rx.rx_paused_copies);
    rx_custody_report();
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
    if(boundary_result==AUDIO_OK)rx_label_report(&boundary);
#endif
#ifdef WS63_AUDIO_PCM_1440_SESSION
    static ws63_native_rx_flow flow;audio_result flow_result=ws63_native_iob_rx_flow_read(&flow);
    osal_printk("[AUDIOPCM] RX_FLOW result=%d polls=%u busy=%u descriptors=%u queued=%u dequeued=%u admitted=%u stale=%u saturated=%u generation=%u handle=%u event=%u length=%u first_stale_gate=%u last_gate=%u scope=component-lifetime-not-app irq=0\r\n",
        flow_result,flow.polls,flow.busy,flow.descriptors,flow.queued,flow.dequeued,flow.admitted,
        flow.stale,flow.saturated,flow.first_generation,flow.first_handle,flow.first_event,
        flow.first_length,flow.first_stale_gate,flow.last_gate);
    osal_printk("[AUDIOPCM] RX_FLOW_RADIO descriptor_first_us=%llu descriptor_last_us=%llu queue_first_us=%llu queue_last_us=%llu descriptor_last_event=%u scope=local-processing-not-RF irq=0\r\n",
        (unsigned long long)flow.first_descriptor_us,(unsigned long long)flow.last_descriptor_us,
        (unsigned long long)flow.first_queue_us,(unsigned long long)flow.last_queue_us,flow.last_descriptor_event);
    osal_printk("[AUDIOPCM] RX_FLOW_HOST poll_first_us=%llu poll_last_us=%llu dequeue_first_us=%llu dequeue_last_us=%llu admit_first_us=%llu admit_last_us=%llu stale_first_us=%llu stale_last_us=%llu scope=local-admission-not-app irq=0\r\n",
        (unsigned long long)flow.first_poll_us,(unsigned long long)flow.last_poll_us,
        (unsigned long long)flow.first_dequeue_us,(unsigned long long)flow.last_dequeue_us,
        (unsigned long long)flow.first_admit_us,(unsigned long long)flow.last_admit_us,
        (unsigned long long)flow.first_stale_us,(unsigned long long)flow.last_stale_us);
#endif
    osal_printk("[AUDIOPCM] RX_SERVICE seen=%u foreign=%u prestart=%u stopped=%u faulted=%u stale=%u invalid=%u pushed=%u push_failed=%u irq=%d\r\n",
        channel.rx_seen,channel.rx_foreign,channel.prestart_rx,channel.rx_stopped,channel.rx_faulted,
        channel.stale_media_rx,channel.invalid_media_rx,channel.rx_pushed,channel.rx_push_failed,osal_in_interrupt());
    const audio_periodic_stats *p=&channel.rx.stats;
    osal_printk("[AUDIOPCM] RX_PERIODIC fragments=%u accepted=%u delivered=%u duplicates=%u stale=%u invalid=%u expired=%u overflow=%u cancelled=%u used=%u irq=%d\r\n",
        channel.rx.fragments,p->accepted,p->delivered,p->duplicates,p->stale,p->invalid,p->expired,
        p->overflow,p->cancelled,p->used,osal_in_interrupt());
    const ws63_service_rx_totals *total=&channel.rx_totals;
    periodic_causes_report(&total->causes,1);
    if(channel.rx_epoch_active)periodic_causes_report(&channel.rx.causes,0);
#ifdef WS63_AUDIO_PCM_READY_PROJECT
    ready_projection_report(1);if(channel.rx_epoch_active)ready_projection_report(0);
#endif
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
    late_policy_report(1);if(channel.rx_epoch_active)late_policy_report(0);
#endif
    osal_printk("[AUDIOPCM] RX_PERIODIC_TOTAL epochs=%u active=%u accepted=%llu delivered=%llu duplicates=%llu stale=%llu invalid=%llu expired=%llu overflow=%llu cancelled=%llu high=%u used=%u irq=%d\r\n",
        total->epochs,channel.rx_epoch_active,(unsigned long long)total->accepted,
        (unsigned long long)total->delivered,(unsigned long long)total->duplicates,
        (unsigned long long)total->stale,(unsigned long long)total->invalid,
        (unsigned long long)total->expired,(unsigned long long)total->overflow,
        (unsigned long long)total->cancelled,total->high_water,channel.rx.stats.used,osal_in_interrupt());
    static ws63_iob_rx_phase row;
#if defined(WS63_AUDIO_PCM_PSK4M) || defined(WS63_AUDIO_VENDOR_INSTALL)
    phy_report_once();
#endif
    memset(&phase,0,sizeof(phase));
    audio_result pr=ws63_native_iob_rx_phase_read(channel.native.handle,channel.generation,&phase,0,NULL);
    osal_printk("[AUDIOPCM] RX_PHASE result=%d generation=%u group_ticks=%u event_step=%u descriptors=%u errors=%u bit0=%u missing_done=%u samples=%u saturated=%u first=%u last=%u first_event=%u last_event=%u irq=%d\r\n",
        pr,phase.generation,phase.group_ticks,phase.event_step,phase.descriptors,phase.errors,phase.bit0,phase.missing_done,phase.samples,
        phase.saturated,phase.first_error_ordinal,phase.last_error_ordinal,phase.first_error_event,phase.last_error_event,osal_in_interrupt());
    osal_printk("[AUDIOPCM] RX_TRACK result=%d generation=%u seen=%u requested=%u applied=%u cancelled=%u busy=%u invalid=%u pending=%u fault=%d last_us=%d max_us=%d irq=%d\r\n",
        pr,phase.generation,phase.track_seen,phase.track_requested,phase.track_applied,phase.track_cancelled,phase.track_busy,
        phase.track_invalid,phase.track_pending,phase.track_fault,phase.track_last_error_us,phase.track_max_error_us,osal_in_interrupt());
    const ws63_iob_start_fault *f=&phase.start_fault;
    osal_printk("[AUDIOPCM] START_FAULT result=%d generation=%u stage=%u error=%d role=%u valid=%u scheduled=%u step=%u event=%u local=%u fine=%u previous_event=%u previous_local=%u previous_fine=%u expected=%u track_event=%u track_tick=%u track_fine=%u irq=%d\r\n",
        pr,phase.generation,f->stage,f->error,f->role,f->info_valid,f->have_schedule,f->step,
        f->event,f->local,f->fine,f->previous_event,f->previous_local,f->previous_fine,f->expected,
        f->track_event,f->track_tick,f->track_fine,osal_in_interrupt());
    osal_printk("[AUDIOPCM] NATIVE_COUNTER result=%d generation=%u starts=%u cancels=%u wraps=%u high=%u low=%u fault=%d irq=%d\r\n",
        pr,phase.generation,phase.counter_starts,phase.counter_cancels,phase.counter_wraps,
        phase.counter_high,phase.counter_low,phase.counter_fault,osal_in_interrupt());
    for(unsigned i=0;pr==AUDIO_OK && i<phase.samples;i++) {
        pr=ws63_native_iob_rx_phase_read(channel.native.handle,channel.generation,&phase,i,&row);
        if(pr!=AUDIO_OK)break;
        osal_printk("[AUDIOPCM] RX_PHASE_ROW i=%u n=%u event=%u scheduled=%u status=%u local=%u fine=%u remote=%u remote_fine=%u window=%u ref=%u age_us=%u rx=%u rx_fine=%u irq=%d\r\n",
            i,row.ordinal,row.event,row.scheduled_event,row.status,row.local_tick,row.fine,row.remote_tick,
            row.remote_fine,row.window,row.reference_sequence,row.reference_age_us,row.rx_coarse,row.rx_fine_raw,osal_in_interrupt());
    }
    pr=ws63_native_iob_rx_error_read(channel.native.handle,channel.generation,&phase,0,NULL);
    osal_printk("[AUDIOPCM] RX_ERROR result=%d generation=%u seen=%u samples=%u omitted=%u irq=%d\r\n",
        pr,phase.generation,phase.errors,phase.error_samples,phase.errors-phase.error_samples,osal_in_interrupt());
    for(unsigned i=0;pr==AUDIO_OK && i<phase.error_samples;i++) {
        pr=ws63_native_iob_rx_error_read(channel.native.handle,channel.generation,&phase,i,&row);
        if(pr!=AUDIO_OK)break;
        osal_printk("[AUDIOPCM] RX_ERROR_ROW i=%u n=%u event=%u scheduled=%u status=%u local=%u fine=%u remote=%u remote_fine=%u window=%u ref=%u age_us=%u rx=%u rx_fine=%u irq=%d\r\n",
            i,row.ordinal,row.event,row.scheduled_event,row.status,row.local_tick,row.fine,row.remote_tick,
            row.remote_fine,row.window,row.reference_sequence,row.reference_age_us,row.rx_coarse,row.rx_fine_raw,osal_in_interrupt());
    }
#ifdef WS63_AUDIO_QUERY_MEDIA
    rx_stamp_report();
#endif
    rx_status_report();
}
#ifdef WS63_AUDIO_PCM_DUE_PRIORITY
audio_result audio_service_session_channel_poll_due(uint32_t generation)
{ return ws63_service_channel_poll_due(&channel,generation); }
#endif
static __attribute__((noinline)) void receive_admission_report(void)
{
    osal_printk("[AUDIOPCM] RX_ADMISSION_SCOPE version=2 parent=%u generation=%u guarded=%u closed=%u closures=%u cancelled=%u state=%u before_us=%llu after_us=%llu clock_valid=%u stop_before_us=%llu stop_after_us=%llu stop_token=%u stop_clock_valid=%u before_target=%u in_window=%u after_deadline=%u unknown=%u late_ready=%u samples=%u irq=0\r\n",
        channel.generation,channel.receive_admission.generation,!!channel.media_context,channel.local_receive_closed,
        channel.receive_admission.closures,channel.receive_admission.cancelled,channel.receive_admission.state,
        (unsigned long long)channel.receive_admission.before_us,(unsigned long long)channel.receive_admission.after_us,
        channel.receive_admission.clock_valid,
        (unsigned long long)channel.receive_admission.stop_before_us,(unsigned long long)channel.receive_admission.stop_after_us,
        channel.receive_admission.stop_token,channel.receive_admission.stop_clock_valid,channel.receive_admission.before_target,
        channel.receive_admission.in_window,channel.receive_admission.after_deadline,channel.receive_admission.unknown,
        channel.receive_admission.late_ready,channel.receive_admission.samples);
    for(unsigned i=0;i<channel.receive_admission.samples;i++) {
        const ws63_stop_cancel_sample *p=&channel.receive_admission.sample[i];
        osal_printk("[AUDIOPCM] STOP_CANCEL version=1 slot=%u parent=%u generation=%u token=%u closure=%u group=%llu target_us=%llu deadline_us=%llu stop_before_us=%llu stop_after_us=%llu timed=%u ready=%u status=%u kind=%u irq=0\r\n",
            i,channel.generation,p->generation,p->token,p->closure,(unsigned long long)p->group,
            (unsigned long long)p->target_us,(unsigned long long)p->deadline_us,(unsigned long long)p->stop_before_us,
            (unsigned long long)p->stop_after_us,p->timed,p->ready,p->status,p->kind);
    }
}
/* Never use these reports to complete RELEASE. The normal PCM outlet waits
 * for the public completion and actual local control-idle fence below. */
#ifdef WS63_AUDIO_PCM_COLD_CONTROL
__attribute__((noinline))
#endif
static void retired_detail_report(void)
{
    if(reported_details)return;
    reported_details=1;clock_retry_report_once();initial_map_report_once();
    audio_result maps;
#if defined(WS63_AUDIO_PCM_SESSION) && !defined(WS63_AUDIO_PCM_COLD_CONTROL)
    if(channel.media_enabled)maps=audio_channel_map_report_saved(&channel.native,&retired_parent_maps);
    else maps=audio_channel_map_report(&channel.native);
    report_map_result=maps;
#else
    maps=audio_channel_map_report(&channel.native);
#endif
    if(maps!=AUDIO_OK)osal_printk("[AUDIOCTRL] CHANNEL_MAP_UNAVAILABLE version=1 parent=%u child=%u result=%d irq=0\r\n",
        channel.generation,channel.native.epoch,maps);
#ifdef WS63_AUDIO_PCM_RX_ENTRY
    osal_printk("[AUDIOPCM] RX_ENTRY_SCOPE version=1 parent=%u checks=%u runs=%u gated=%u errors=%u saturated=%u max_records=1 stage=5 irq=0\r\n",
        channel.generation,channel.rx_entry.checks,channel.rx_entry.runs,channel.rx_entry.gated,
        channel.rx_entry.errors,channel.rx_entry.saturated);
#endif
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
    osal_printk("[AUDIOPCM] RX_AFTER_LLCP version=1 parent=%u generation=%u epoch=%u checks=%u ready=%u runs=%u accepted=%u errors=%u saturated=%u budget=1 scope=timed-ingress-not-delivery irq=0\r\n",
        channel.generation,channel.stream_generation,channel.native.epoch,channel.rx_after_llcp.checks,
        channel.rx_after_llcp.ready,channel.rx_after_llcp.runs,channel.rx_after_llcp.accepted,
        channel.rx_after_llcp.errors,channel.rx_entry.saturated);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    osal_printk("[AUDIOPCM] RESERVED_RX version=1 parent=%u due=%u advanced=%u late=%u saturated=%u scope=held-passes-after-llcp irq=0\r\n",
        channel.generation,channel.reserved_rx.due,channel.reserved_rx.advanced,
        channel.reserved_rx.late,channel.rx_entry.saturated);
    for(unsigned i=0;i<2;++i)for(unsigned edge=0;edge<3;++edge) {
        const struct ws63_ingress_pass *p=&channel.ingress[i][edge];
        const ws63_rx_checkpoint *c=&p->count;
        osal_printk("[AUDIOPCM] RX_CHECKPOINT version=1 parent=%u slot=%u edge=%u checks=%u empty=%u held=%u play=%u invalid=%u ready=%u runs=%u accepted=%u late=%u errors=%u saturated=%u budget=1 irq=%d\r\n",
            channel.generation,i,edge,c->checks,p->empty,p->held,p->play,p->invalid,c->ready,c->runs,c->accepted,
            p->late,c->errors,channel.rx_entry.saturated,osal_in_interrupt());
    }
#endif
#endif
#ifdef WS63_AUDIO_PCM_PRE_TX_INGRESS
    osal_printk("[AUDIOPCM] PRE_TX_INGRESS version=1 parent=%u generation=%u epoch=%u checks=%u runs=%u gated=%u errors=%u saturated=%u budget=1 dispatch=deferred scope=owner-calls-not-SDUs irq=0\r\n",
        channel.generation,channel.stream_generation,channel.native.epoch,channel.pre_tx_ingress.checks,
        channel.pre_tx_ingress.runs,channel.pre_tx_ingress.gated,channel.pre_tx_ingress.errors,channel.pre_tx_ingress.saturated);
#endif
    if(channel.media_enabled) {
        ledger_report_once();
        receive_admission_report();
    }
#ifdef WS63_AUDIO_PCM_DUE_PRIORITY
    osal_printk("[AUDIOPCM] DUE_PRIORITY_SCOPE version=1 parent=%u generation=%u checks=%u runs=%u deferred=%u delivered=%u late=%u incomplete=%u errors=%u irq=0\r\n",
        channel.generation,channel.stream_generation,channel.due_priority.checks,channel.due_priority.runs,
        channel.due_priority.deferred,channel.due_priority.delivered,channel.due_priority.late,
        channel.due_priority.incomplete,channel.due_priority.errors);
#endif
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
    for(unsigned stage=0;stage<2;stage++) {
        const ws63_due_priority_stats *c=&channel.channel_due[stage].counts;
        osal_printk("[AUDIOPCM] CHANNEL_DUE_SCOPE version=1 stage=%u parent=%u generation=%u checks=%u runs=%u deferred=%u delivered=%u late=%u incomplete=%u errors=%u max_us=%llu irq=0\r\n",
        stage,channel.generation,channel.stream_generation,c->checks,c->runs,c->deferred,
        c->delivered,c->late,c->incomplete,c->errors,channel.channel_due[stage].max_us);
    }
#endif
    radio_review_report(); /* child/media retired; no per-frame printing */
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    audio_result update=ws63_service_update_report(&channel);
    if(update!=AUDIO_OK)osal_printk("[AUDIOCTRL] IOB_UPDATE_REPORT_UNAVAILABLE version=1 result=%d irq=0\r\n",update);
#endif
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
    audio_result trace=ws63_service_channel_parameter_trace_report(&channel);
    if(trace!=AUDIO_OK)osal_printk("[AUDIOCTRL] IOB_PARAMETER_TRACE_UNAVAILABLE version=1 generation=%u result=%d irq=0\r\n",
        channel.generation,trace);
#endif
#ifdef WS63_AUDIO_IOB_PARAMETER_TIMING
    audio_result timing=ws63_service_channel_parameter_timing_report(&channel);
    if(timing!=AUDIO_OK)osal_printk("[AUDIOCTRL] IOB_PARAMETER_TIMING_UNAVAILABLE version=1 generation=%u result=%d irq=0\r\n",
        channel.generation,timing);
#endif
}
#ifdef WS63_AUDIO_PCM_RX_ENTRY
__attribute__((noinline)) audio_result audio_service_session_channel_poll_rx_entry(void)
{ return channel.bound?ws63_service_channel_poll_rx_entry(&channel):AUDIO_OK; }
#endif
#ifdef WS63_AUDIO_PCM_BODY_TASK_SERVICE
__attribute__((noinline)) audio_result audio_service_session_body_task_service(unsigned boundary)
{ return channel.bound?ws63_service_channel_body_task_service(&channel,boundary):AUDIO_OK; }
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
#ifdef WS63_AUDIO_PCM_TX_RESERVE
static int pcm_turn_owner_live(uint32_t stream);
static int pcm_play_owner_live(uint32_t stream);
static __attribute__((noinline)) int pcm_held_rx_blocks_claim(uint32_t stream)
{
    if(!channel.rx.stats.used)return 0;
    uint64_t held=0,at=uapi_tcxo_get_us();
    const uint32_t lead=AUDIO_WS63_PERIODIC_HOST_US+AUDIO_WS63_PERIODIC_CLOCK_US;
    return !at || at>UINT64_MAX-lead ||
        ws63_service_channel_next_delivery(&channel,stream,&held)!=AUDIO_OK ||
        !held || held<=at+lead;
}
audio_result audio_service_session_play_due(uint32_t parent,uint32_t stream,unsigned after_auth)
{
    if(after_auth?(!pcm_turn_owner_live(stream) || channel.rx.stats.used):!pcm_play_owner_live(stream))
        return AUDIO_E_BUSY;
    audio_result r=ws63_service_channel_play_due(&channel,parent,stream,after_auth);
    if(after_auth && r==AUDIO_OK && (!pcm_turn_owner_live(stream) ||
       channel.rx.stats.used || pcm_held_rx_blocks_claim(stream) || !channel.receiving ||
       ws63_native_iob_rx_head_matches(channel.native.handle,parent,channel.rx_epoch)))return AUDIO_E_BUSY;
    return r;
}
audio_result audio_service_session_play_before_rearm(uint32_t parent)
{
    /* Cheap negative test. A real head is only a reason to look again
     * under the live play guard; it grants no FIFO or timer ownership. */
    uint32_t stream=channel.stream_generation;
    if(!channel.bound || channel.generation!=parent || !channel.rx_epoch_active ||
       channel.rx.stats.used || !ws63_native_iob_rx_head_matches(channel.native.handle,parent,channel.rx_epoch) ||
       !pcm_turn_owner_live(stream) || peer.pending || peer.issuing ||
       owner.dispatching || !ws63_native_work_host_tail_allowed(parent,stream))return AUDIO_E_BUSY;
    return ws63_service_channel_play_before_rearm(&channel,parent,stream);
}
audio_result audio_service_session_rx_checkpoint(uint32_t parent,unsigned edge)
{
    if(!channel.bound)return AUDIO_OK;
    audio_result r=ws63_service_channel_rx_checkpoint(&channel,parent,edge);
    if(r==AUDIO_OK && !edge)
        r=ws63_service_channel_before_public(&channel,parent);
    else if(r==AUDIO_OK && edge==1 && channel.rx.stats.used)
        r=ws63_service_channel_after_public(&channel,parent);
    return r;
}
#endif
audio_result audio_service_session_rx_after_llcp(void)
{ return channel.bound?ws63_service_channel_poll_rx_after_llcp(&channel):AUDIO_OK; }
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
audio_result audio_service_session_body_held_rx(uint32_t generation)
{ return ws63_service_channel_body_held_rx(&channel,generation); }
#endif
#ifdef WS63_AUDIO_PCM_PRE_TX_INGRESS
audio_result audio_service_session_pre_tx_ingress(uint32_t generation)
{ return channel.bound?ws63_service_channel_poll_rx_pre_tx(&channel,generation):AUDIO_E_STATE; }
#endif
#endif
#ifdef WS63_AUDIO_QUERY_RESTART
/* A completed service STOP alone is earlier than public DRAIN completion.
 * Keep the original inbound response and its original deadline. */
static audio_result query_stopped(int rebinding)
{
    uint32_t previous=channel.rx_started_generation;
    if(!query_same_install() || !channel.media_context || !deferred.active || deferred.error ||
       deferred.opcode!=AUDIO_AS_STOP || !deferred.epoch || !deferred.token.serial ||
       deferred.token.generation!=owner.generation || owner.operation_epoch!=deferred.epoch ||
       owner.completed_epoch!=deferred.epoch || owner.completed_result!=AUDIO_OK ||
       channel.work.epoch!=deferred.epoch || channel.work.opcode!=AUDIO_AS_STOP || channel.work.mask!=3 ||
       channel.rx_stop_completed_epoch!=deferred.epoch || channel.rx_drain_held || channel.tx_drain_held ||
       channel.working || channel.receiving || channel.transmitting || channel.rx.initialized ||
       owner.streaming || peer.pending || peer.issuing ||
       previous!=channel.tx_started_generation || !previous ||
       (previous!=query_start.stream && previous!=query_start.stream+1u) ||
       (channel.stream_generation!=previous && !(previous==query_start.stream &&
           channel.stream_generation==previous+1u)))return AUDIO_E_STALE;
    uint64_t t=uapi_tcxo_get_us();
    if(!t || t>=channel.deadline_us)return AUDIO_E_TIMEOUT;
    audio_state state=audio_get_state(channel.media_context);
    if(state==AUDIO_STREAMING || state==AUDIO_STOPPING)return AUDIO_E_BUSY;
    audio_stop_status status;
    if(state!=AUDIO_READY || audio_backend_generation(channel.media_context)!=previous+1u ||
       audio_get_stop_status(channel.media_context,&status)!=AUDIO_OK || status.generation!=previous ||
       !status.clock_valid || !status.completed_us || !status.native_quiet || !status.channel_associated ||
       status.policy!=AUDIO_STOP_DRAIN || status.phase!=AUDIO_STOP_TAIL_DONE ||
       status.tail_result!=AUDIO_OK || status.expired || status.cancel_after ||
       status.consumed!=status.eligible)return AUDIO_E_STATE;
    if(rebinding || channel.stream_generation!=previous) {
        /* No implicit rearm from a quiet channel or an old method result.
         * Only the public START immediately following this STOP is valid. */
        audio_start_snapshot pending;
        if(status.token==UINT32_MAX)return AUDIO_E_RESOURCE;
        audio_result r=audio_backend_start_snapshot(channel.media_context,previous+1u,status.token+1u,&pending);
        if(r!=AUDIO_OK)return r;
        if(t>=pending.deadline_us)return AUDIO_E_TIMEOUT;
    }
    return AUDIO_OK;
}
#endif
audio_result audio_service_session_channel_poll(void)
{
    if(!channel.bound)return AUDIO_OK;
    if(osal_in_interrupt() || channel.task!=osal_get_current_tid() || channel.busy)return AUDIO_E_CONTEXT;
    audio_result r=ws63_service_channel_poll(&channel);
#ifdef WS63_AUDIO_QUERY_MEDIA
    /* First owner turn exposing the committed pair, before READY output.
     * OPEN_TIMING.ready is earlier, at the native observation boundary. */
    if(channel.ready && owner.associated==3 && !query_start.associated_at) {
        query_start.associated_at=uapi_tcxo_get_us();
        query_start.stream=channel.stream_generation;
#ifdef WS63_AUDIO_QUERY_RESTART
        query_start.install=channel.native.epoch;
        query_start.member=channel.native.handle;
#endif
    }
#endif
#ifdef WS63_AUDIO_IOB_RUNTIME_EXERCISE
    audio_result exercise=audio_parameter_exercise_poll(&parameter_exercise,&channel,uapi_tcxo_get_us());
    if(r==AUDIO_OK && exercise!=AUDIO_OK)r=exercise;
    if(channel.native.native_retired) {
        exercise=audio_parameter_exercise_report(&parameter_exercise,&channel);
        if(r==AUDIO_OK && exercise!=AUDIO_OK && exercise!=AUDIO_E_BUSY)r=exercise;
    }
#endif
    /* Parent generation outlives a successfully released/reopened IOB. Follow
     * the actual native channel epoch, not each START/STOP operation epoch. */
    if(channel.native.epoch && channel.native.epoch!=report_channel_epoch) {
        report_channel_epoch=channel.native.epoch;
        was_ready=reported_retired=reported_raw=reported_radio=reported_ledger=reported_fault_retired=0;
        reported_clock_retry=reported_details=0;
#if defined(WS63_AUDIO_PCM_SESSION) && !defined(WS63_AUDIO_PCM_COLD_CONTROL)
        if(retired_parent_maps.captured && !normal_reports_released && report_dropped!=UINT32_MAX)++report_dropped;
        memset(&retired_parent_maps,0,sizeof(retired_parent_maps));normal_reports_released=0;
#ifdef WS63_AUDIO_QUERY_MEDIA
        query_fault_output_released=0;
#endif
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
        timing_reports_released=0;
#endif
        osal_printk("[AUDIOCTRL] SERVICE_CHANNEL_SCOPE generation=%u epoch=%u irq=0\r\n",
            channel.generation,report_channel_epoch);
    }
    raw_report_once();
    radio_report_if_quiet();
    if(channel.ready && !was_ready) {
        was_ready=1;
        uint8_t wire[56];size_t n=0;
        if(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&channel.wire,wire,sizeof(wire),&n)!=AUDIO_OK)return AUDIO_E_DATA;
        osal_printk("[AUDIOCTRL] SERVICE_CHANNEL_READY generation=%u epoch=%u role=%u handle=%u associated=%u tx=%u rx=%u observed_generation=%u status=%u irq=%d wire=",
            owner.generation,channel.native.epoch,channel.role,channel.native.handle,owner.associated,
            channel.tx_open,channel.rx.initialized,channel.native.observation.generation,channel.native.observation.status,osal_in_interrupt());
        bytes(wire,n);osal_printk(" map=");bytes(channel.native.plan.config.sed_map,10);osal_printk("\r\n");
    }
    if(was_ready && !reported_retired && channel.native.state==WS63_CHANNEL_CLOSED &&
       !channel.native.owned && !channel.tx_open && !channel.rx.initialized && !owner.associated && !owner.inflight && !owner.queued) {
        reported_retired=1;ws63_native_stats ns;ws63_native_iob_stats(&ns);
#if defined(WS63_AUDIO_PCM_SESSION) && !defined(WS63_AUDIO_PCM_COLD_CONTROL)
        if(channel.media_enabled)(void)audio_channel_map_capture(&channel.native,&retired_parent_maps);
#endif
        /* Host owner only; snapshot API has no callback. */
        static ws63_native_tx_stats ts;ws63_native_tx_stats_get(&ts);
        osal_printk("[AUDIOCTRL] SERVICE_CHANNEL_RETIRED generation=%u fault=%d owner_fault=%d native=%u tx=%u rx=%u associated=%u queued=%u inflight=%u term_queued=%u term_ack=%u term_rx=%u term_failed=%u rx_used=%u txpd=%u buffers=%u irq=%d\r\n",
            owner.generation,channel.fault,owner.channel_fault,channel.native.owned,channel.tx_open,
            channel.rx.initialized,owner.associated,owner.queued,owner.inflight,ns.terminate_queued,
            ns.terminate_acked,ns.terminate_received,ns.terminate_failed,ns.used,ts.reserved_txpd,ts.reserved_buffers,osal_in_interrupt());
#ifndef WS63_AUDIO_PCM_COLD_CONTROL
        if(!normal_output_held())retired_detail_report();
#endif
    }
    if(follow.epoch && deferred.active && !follow.fault && uapi_tcxo_get_us()>=follow.deadline) {
        follow.fault=AUDIO_E_TIMEOUT;peer.failed=1;
    }
#ifdef WS63_AUDIO_QUERY_MEDIA
#ifdef WS63_AUDIO_QUERY_RESTART
    if(deferred.active && deferred.opcode==AUDIO_AS_STOP && deferred.epoch &&
       owner.completed_epoch==deferred.epoch && !channel.fault && !peer.failed && owner.completed_result==AUDIO_OK) {
        audio_result quiet=query_stopped(0);
        if(quiet==AUDIO_E_BUSY)return r;
        if(quiet!=AUDIO_OK)peer.failed=1;
        /* First STOP hands off to the next public START before G can race
         * its response. Final STOP waits for public READY, then RELEASE. */
        else if(channel.stream_generation==query_start.stream)return r;
    }
#endif
    if(deferred.active && deferred.opcode==AUDIO_AS_CONFIGURE) {
        if(channel.fault || peer.failed || !owner.active) {
            deferred.error=12;deferred.length=0;
        } else if(!channel.media_enabled)return r;
    }
#endif
    if(deferred.active && (!deferred.epoch || owner.completed_epoch==deferred.epoch || channel.fault || peer.failed) &&
       (!follow.waiting || channel.fault || peer.failed || owner.completed_result!=AUDIO_OK)) {
        if(deferred.epoch && (channel.fault || peer.failed || owner.completed_result!=AUDIO_OK))
            for(unsigned i=3;i<deferred.length;i+=2)if(!deferred.value[i])deferred.value[i]=12;
        audio_result sent=ws63_native_ssap_respond(peer.lcid,deferred.token,deferred.error,
            deferred.value,deferred.length);
        if(sent==AUDIO_OK) {
#if defined(WS63_AUDIO_PCM_COLD_CONTROL) || defined(WS63_AUDIO_PCM_BASELINE_JOURNAL) || defined(WS63_AUDIO_PCM_BODY_PERIODIC) || \
    defined(WS63_AUDIO_PCM_GFSK2M_STOP_JOURNAL)
            if(!cold_wire(WS63_CONTROL_MEDIA_REPLY,0,deferred.epoch,deferred.opcode,deferred.error,deferred.value,deferred.length,NULL,0))
#endif
            {
                osal_printk("[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=%u error=%u value=",deferred.epoch,deferred.error);
                bytes(deferred.value,deferred.length);osal_printk(" irq=%d\r\n",osal_in_interrupt());
            }
            deferred.active=0;
            follow.epoch=0;follow.waiting=0;
        } else {
            /* SSAP timeout/disconnect cannot be converted into a successful
             * media operation; real native ownership still needs retirement. */
            peer.failed=1;
        }
    }
    return follow.fault?follow.fault:peer.failed?AUDIO_E_DATA:r;
}
int audio_service_session_needs_parent_close(void)
{
#ifdef WS63_AUDIO_PCM_SESSION
    if(!parent_session.retired && (parent_session.fault || parent_update.needs_parent_close))return 1;
#endif
    return channel.bound && channel.needs_parent_close;
}
int audio_service_session_channel_ready(void) {
#ifdef WS63_AUDIO_IOB_UPDATE_EMPTY
    if(!channel.update.done || channel.update.fault || channel.update.overflow)return 0;
#endif
    return channel.bound && channel.ready && owner.associated==3;
}
int audio_service_session_channel_retired(void)
{
    return channel.bound && was_ready && reported_retired &&
        report_channel_epoch==channel.native.epoch && channel.native.state==WS63_CHANNEL_CLOSED &&
        !channel.fault && !owner.channel_fault && !channel.working && !channel.ready &&
        !channel.native.owned && !channel.tx_open && !channel.rx.initialized &&
        !channel.rx.busy && !channel.rx.stats.used && !owner.associated && !owner.streaming &&
        !owner.queued && !owner.inflight && !owner.dispatching;
}
int audio_service_session_channel_released(void)
{ return audio_service_session_channel_retired() && !owner.ap[0].present && !owner.ap[1].present; }

#if defined(WS63_AUDIO_PCM_COLD_CONTROL) || defined(WS63_AUDIO_PCM_SESSION)
audio_result audio_service_session_report_ready(uint32_t generation)
{
    if(osal_in_interrupt() || channel.task!=osal_get_current_tid() || channel.busy ||
       channel.native.polling || channel.rx.busy)return AUDIO_E_CONTEXT;
    if(!generation || owner.generation!=generation || channel.generation!=generation)return AUDIO_E_STALE;
    if(deferred.active || follow.epoch || follow.waiting || peer.pending || owner.dispatching ||
       owner.queued || owner.inflight)return AUDIO_E_BUSY;
    if(channel.fault || owner.channel_fault || channel.native.fault || follow.fault || peer.failed)
        return AUDIO_E_STATE;
    if(!owner.active && !channel.bound) {
        audio_result r=audio_service_session_media_quiescent(generation);
        return r==AUDIO_OK?ws63_native_ssap_quiescent(recovery_lcid,generation):r;
    }
    if(!audio_service_session_channel_released())return AUDIO_E_BUSY;
    return ws63_native_ssap_local_idle(peer.lcid,generation);
}
#endif
audio_result audio_service_session_reports_ready(uint32_t generation)
{
#if defined(WS63_AUDIO_PCM_SESSION) && !defined(WS63_AUDIO_PCM_COLD_CONTROL)
    if(osal_in_interrupt() || channel.task!=osal_get_current_tid() || channel.busy ||
       channel.native.polling || channel.rx.busy)return AUDIO_E_CONTEXT;
    if(!generation || channel.generation!=generation || owner.generation!=generation ||
       report_channel_epoch!=channel.native.epoch)return AUDIO_E_STALE;
    if(!channel.media_enabled)return AUDIO_E_STATE;
    /* Public RELEASE/local_idle do not retire Controller TX or acknowledge a
     * response at the peer (55b46cad hardware counterexample). Only the normal
     * disconnect/teardown outlet may authorize blocking diagnostics. Keep the
     * LLCP binding's historical values until the caller later closes it. */
    if(owner.active || channel.bound || deferred.active || follow.epoch || follow.waiting || peer.pending)
        return AUDIO_E_BUSY;
    audio_result quiet=audio_service_session_media_quiescent(generation);
    if(quiet==AUDIO_OK)quiet=ws63_native_ssap_quiescent(recovery_lcid,generation);
    if(quiet==AUDIO_OK)quiet=ws63_native_llcp_parent_retired(channel.acb,generation);
    if(quiet!=AUDIO_OK)return quiet;
    return AUDIO_OK;
#else
    (void)generation;return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result audio_service_session_fault_reports_ready(uint32_t generation)
{
#if defined(WS63_AUDIO_PCM_SESSION) && !defined(WS63_AUDIO_PCM_COLD_CONTROL)
    if(osal_in_interrupt() || channel.task!=osal_get_current_tid() || channel.busy ||
       channel.native.polling || channel.rx.busy)return AUDIO_E_CONTEXT;
    if(!generation || owner.generation!=generation || channel.generation!=generation ||
       channel.native.generation!=generation || parent_session.generation!=generation ||
       !channel.native.epoch || report_channel_epoch!=channel.native.epoch)return AUDIO_E_STALE;
    if(!channel.media_enabled || channel.native.state!=WS63_CHANNEL_FAULTED ||
       !channel.native.native_retired)return AUDIO_E_STATE;
    if(!parent_session.retired || deferred.active || follow.epoch || follow.waiting || peer.pending)
        return AUDIO_E_BUSY;
    audio_result r=audio_service_session_media_quiescent(generation);
    if(r==AUDIO_OK)r=ws63_native_ssap_quiescent(recovery_lcid,generation);
    /* The normal reports_ready() intentionally needs retained LLCP history.
     * Fault teardown already closed it. Require the distinct closed-binding
     * and native-peer absence gates, never turn missing history into normal OK. */
    if(r==AUDIO_OK)r=ws63_native_llcp_quiescent(channel.acb,generation);
    if(r==AUDIO_OK)r=ws63_native_llcp_peer_quiescent(channel.native.parent.peer,generation);
    return r;
#else
    (void)generation;return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result audio_service_session_fault_reports_flush(uint32_t generation)
{
#if defined(WS63_AUDIO_QUERY_MEDIA) && defined(WS63_AUDIO_PCM_SESSION) && !defined(WS63_AUDIO_PCM_COLD_CONTROL)
    audio_result r=audio_service_session_fault_reports_ready(generation);
    if(r!=AUDIO_OK)return r;
    if(query_fault_output_released)return AUDIO_OK;
    /* The fault map and PHY have their own earlier quiet outlet before
     * LLCP close. Do not render the normal CLOSE map or a fictitious ledger
     * if TX never opened. Reuse the retained native slot before any rebind. */
    uint64_t begin=uapi_tcxo_get_us();query_fault_output_released=1;
    raw_report_once();radio_report_if_quiet();
    uint64_t end=uapi_tcxo_get_us();
    osal_printk("[AUDIOPCM] QUERY_FAULT_DETAIL version=1 parent=%u child=%u handle=%u begin_us=%llu end_us=%llu tx_final=%u raw=%u ledger=%u radio=%u irq=0\r\n",
        generation,channel.native.epoch,channel.native.handle,(unsigned long long)begin,(unsigned long long)end,
        channel.tx_final_valid,reported_raw,reported_ledger,reported_radio);
    return AUDIO_OK;
#elif defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    audio_result r=audio_service_session_fault_reports_ready(generation);
    if(r!=AUDIO_OK)return r;
#ifdef WS63_AUDIO_PCM_SOURCE_JOBS
    r=ws63_native_work_source_read(0,&source_job_stats,NULL);
    if(r!=AUDIO_OK)return r; /* Do not add cold UART time to an active source job. */
#endif
    if(timing_reports_released)return AUDIO_OK;
    uint64_t begin=uapi_tcxo_get_us();timing_reports_released=1;
    raw_report_once();radio_report_if_quiet();ledger_report_once();retired_detail_report();
    uint64_t end=uapi_tcxo_get_us();
    osal_printk("[AUDIOPCM] FAULT_DETAIL_SCOPE version=1 parent=%u child=%u role=%u handle=%u begin_us=%llu end_us=%llu retired=1 source_idle=1 irq=0\r\n",
        generation,channel.native.epoch,channel.role,channel.native.handle,
        (unsigned long long)begin,(unsigned long long)end);
    return AUDIO_OK;
#else
    (void)generation;return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result audio_service_session_reports_flush(uint32_t generation)
{
#if defined(WS63_AUDIO_PCM_SESSION) && !defined(WS63_AUDIO_PCM_COLD_CONTROL)
    audio_result quiet=audio_service_session_reports_ready(generation);
    if(quiet!=AUDIO_OK)return quiet;
    if(normal_reports_released)return AUDIO_OK;
    normal_reports_released=1;
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    timing_reports_released=1;
#endif
    uint64_t begin=uapi_tcxo_get_us();
    raw_report_once();radio_report_if_quiet();retired_detail_report();
#ifdef WS63_AUDIO_PCM_GFSK2M_DIAG
    /* This outlet has passed normal media, SSAP and parent retirement.
     * Do not log at START, in the fault path, or from the map callback. */
    const ws63_native_channel *n=&channel.native;
    if(n->state==WS63_CHANNEL_CLOSED && n->native_retired && !n->owned &&
       !channel.fault && !owner.channel_fault && !n->fault && ws63_iob_uses_child_centres(&n->plan.config)) {
        phy_report_once();
        if(report_map_result==AUDIO_OK)
            osal_printk("[AUDIOCTRL] PCM_GFSK2M_MAP version=1 parent=%u child=%u role=%u handle=%u installation=%u policy=1 irq=0\r\n",
                n->generation,n->epoch,n->parent.reference.role,n->handle,n->build.map_installation);
    }
#endif
    uint64_t end=uapi_tcxo_get_us();
    osal_printk("[AUDIOCTRL] RETIRED_DETAIL_SCOPE version=%u parent=%u child=%u role=%u handle=%u installation=%u captured_us=%llu begin_us=%llu end_us=%llu parent_result=%d map_result=%d dropped=%u released=1 idle=1 parent_retired=1 irq=0\r\n",
        AUDIO_WS63_RETIRED_REPORT_VERSION,generation,channel.native.epoch,channel.role,channel.native.handle,channel.native.build.map_installation,
        (unsigned long long)retired_parent_maps.captured_us,(unsigned long long)begin,(unsigned long long)end,
        retired_parent_maps.result,report_map_result,report_dropped);
    return AUDIO_OK; /* observation errors do not rewrite operation results */
#else
    (void)generation;return AUDIO_E_UNSUPPORTED;
#endif
}
static audio_result channel_request(uint8_t op,int local,const audio_pcm_format *f,uint8_t p[160],size_t *length)
{
    if(op==AUDIO_AS_START) { p[0]=op;p[1]=1;p[2]=local?2:peer_ap(1);*length=3;return AUDIO_OK; }
    if(op==AUDIO_AS_CONFIGURE && (!f || audio_pcm_validate(f)!=AUDIO_OK || f->sdu_bytes>owner.maximum))
        return AUDIO_E_UNSUPPORTED;
    if(op==AUDIO_AS_CONFIGURE && peer.selection_revision && !same_format(f,&peer.selected_format))
        return AUDIO_E_UNSUPPORTED;
    p[0]=op;p[1]=2;size_t n=2;
    for(unsigned ap=1;ap<=2;ap++) {
        p[n++]=local?(uint8_t)ap:peer_ap(ap-1u);
        if(op==AUDIO_AS_CONFIGURE) {
            audio_as_sle_qos q={.interval_us=f->interval_us,.maximum_sdu=f->sdu_bytes,
                .transport_ms=AUDIO_WS63_TRANSPORT_MS,.buffer_ms=AUDIO_WS63_BUFFER_MS,.set_id=1,.group_id=1};
            uint8_t media=local?(ap==1?owner.local_media:owner.peer_media):remote_media(ap);
            size_t used=0;
            audio_result r=audio_as_encode_pcm_configuration(f,&q,media,p+n+2,160u-n-2u,&used);
            if(r!=AUDIO_OK)return r;
            p[n++]=(uint8_t)used;p[n++]=0;n+=used;
        } else if(op==AUDIO_AS_RELEASE)p[n++]=1;
    }
    *length=n;return AUDIO_OK;
}
static int accepted(uint8_t op,int local,const uint8_t *p,size_t n)
{
    if(op==AUDIO_AS_START) {
        const uint8_t expected[]={3,1,local?2:peer_ap(1),0};
        return n==sizeof(expected) && !memcmp(p,expected,n);
    }
    const uint8_t expected[6]={op,2,local?1:peer_ap(0),0,local?2:peer_ap(1),0};
    return n==sizeof(expected) && !memcmp(p,expected,n);
}
static audio_result channel_local(uint8_t op,const audio_pcm_format *f)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!channel.bound || !owner.active)return AUDIO_E_STATE;
    if(follow.epoch && (op==AUDIO_AS_CONFIGURE || op==AUDIO_AS_OPEN || op==AUDIO_AS_START))return AUDIO_E_BUSY;
    if(op<AUDIO_AS_CONFIGURE || op>AUDIO_AS_RELEASE)return AUDIO_E_UNSUPPORTED;
    uint8_t p[160],response[84];size_t n=0;uint16_t len=sizeof(response);
    audio_result r=channel_request(op,1,f,p,&n);if(r!=AUDIO_OK)return r;
    uint8_t error=audio_as_owner_method(&owner,owner.generation,owner.method,0,p,(uint16_t)n,response,&len);
#if defined(WS63_AUDIO_PCM_COLD_CONTROL) || defined(WS63_AUDIO_PCM_BASELINE_JOURNAL) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    if(!cold_wire(WS63_CONTROL_LOCAL,owner.method,owner.operation_epoch,op,error,p,(uint16_t)n,response,error?0:len))
#endif
    {
        osal_printk("[AUDIOCTRL] SERVICE_LOCAL opcode=%u error=%u request=",op,error);bytes(p,n);
        osal_printk(" response=");if(!error)bytes(response,len);osal_printk(" irq=%d\r\n",osal_in_interrupt());
    }
    return !error && accepted(op,1,response,len)?AUDIO_OK:AUDIO_E_DATA;
}
static audio_result channel_remote(uint8_t op,const audio_pcm_format *f)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!channel.bound || !owner.active || peer.failed)return AUDIO_E_STATE;
    if(peer.pending || peer.issuing || follow.epoch)return AUDIO_E_BUSY;
#ifdef WS63_AUDIO_QUERY_MEDIA
    /* The peer owns CONFIGURE/OPEN/STOP/RELEASE. Only the reciprocal
     * START goes through the discovered remote sink and real method. */
    if(op!=AUDIO_AS_START || !peer.peer_method || !peer.peer_event || !peer.sink.ap ||
       !channel.ready || owner.associated!=3 || owner.streaming!=2)return AUDIO_E_STATE;
    if(deferred.active)return AUDIO_E_BUSY;
#ifdef WS63_AUDIO_QUERY_RESTART
    if(channel.stream_generation!=query_start.stream) {
        /* SSAP has no remote response ID. Drain visible work, including
         * our second inbound START reply, before posting the one new call. */
        if(!query_same_install() || channel.stream_generation!=query_start.stream+1u ||
           channel.rx_started_generation!=channel.stream_generation ||
           channel.tx_started_generation!=query_start.stream)return AUDIO_E_STALE;
        audio_result idle=ws63_native_ssap_local_idle(peer.lcid,owner.generation);
        if(idle!=AUDIO_OK)return idle;
    }
#endif
#endif
    if(op<AUDIO_AS_CONFIGURE || op>AUDIO_AS_RELEASE)return AUDIO_E_UNSUPPORTED;
    if((op==AUDIO_AS_START || op==AUDIO_AS_STOP) && !channel.media_enabled)return AUDIO_E_STATE;
    uint8_t p[160];size_t n=0;
    audio_result r=channel_request(op,0,f,p,&n);if(r!=AUDIO_OK)return r;
    /* Publish ownership before calling a transport that may complete inline.
     * Completion copies the response; issuing prevents premature consumption
     * or reentrant submission until the native acceptance call has returned. */
    remote_opcode=op;peer.pending=peer.issuing=1;
    r=ws63_native_ssap_call(peer.lcid,peer.peer_method,0,p,(uint16_t)n);
    peer.issuing=0;
    if(r!=AUDIO_OK) {
        if(peer.done || peer.failed) {
            /* This is not a retryable refusal: a callback already claimed
             * completion/ownership. Preserve it and force fault teardown. */
            peer.failed=1;return AUDIO_E_DATA;
        }
        peer.pending=0;
        return r;
    }
    if(peer.failed)return AUDIO_E_DATA;
#if defined(WS63_AUDIO_PCM_COLD_CONTROL) || defined(WS63_AUDIO_PCM_BASELINE_JOURNAL) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    if(!cold_wire(WS63_CONTROL_REMOTE_CALL,peer.peer_method,0,op,0,p,(uint16_t)n,NULL,0))
#endif
    {
        osal_printk("[AUDIOCTRL] SERVICE_REMOTE_CALL opcode=%u handle=%u value=",op,peer.peer_method);bytes(p,n);
        osal_printk(" irq=%d\r\n",osal_in_interrupt());
    }
    return AUDIO_OK;
}
audio_result audio_service_session_configure(int local,const audio_pcm_format *f)
{
    if(!f || (local!=0 && local!=1))return AUDIO_E_ARGUMENT;
    return local?channel_local(AUDIO_AS_CONFIGURE,f):channel_remote(AUDIO_AS_CONFIGURE,f);
}
audio_result audio_service_session_local(uint8_t op)
{
    audio_pcm_format f=audio_pcm_default_format();
    return channel_local(op,&f);
}
audio_result audio_service_session_remote(uint8_t op)
{
    audio_pcm_format f=audio_pcm_default_format();
    return channel_remote(op,&f);
}
audio_result audio_service_session_remote_result(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(peer.failed)return AUDIO_E_DATA;
    if(peer.issuing || !peer.pending || !peer.done)return AUDIO_E_BUSY;
#if defined(WS63_AUDIO_PCM_COLD_CONTROL) || defined(WS63_AUDIO_PCM_BASELINE_JOURNAL) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    if(!cold_wire(WS63_CONTROL_REMOTE_REPLY,peer.peer_method,0,remote_opcode,0,peer.response,peer.length,NULL,0))
#endif
    {
        osal_printk("[AUDIOCTRL] SERVICE_REMOTE_REPLY opcode=%u handle=%u value=",remote_opcode,peer.peer_method);bytes(peer.response,peer.length);
        osal_printk(" irq=%d\r\n",osal_in_interrupt());
    }
    if(!accepted(remote_opcode,0,peer.response,peer.length)) {
        /* A structurally valid START cannot-execute response is a real negative
         * result, not transport corruption. A coordinator may issue a fresh
         * request within its original deadline; never report this as success. */
        const uint8_t not_ready[]={3,1,peer_ap(1),12};
        if(remote_opcode==AUDIO_AS_START && peer.length==sizeof(not_ready) &&
           !memcmp(peer.response,not_ready,sizeof(not_ready))) {
            peer.pending=peer.done=0;return AUDIO_E_STATE;
        }
        peer.failed=1;return AUDIO_E_DATA;
    }
    if(remote_opcode==AUDIO_AS_START) {
#ifdef WS63_AUDIO_QUERY_RESTART
        if(!query_same_install() || channel.rx_started_generation!=channel.stream_generation)
            return AUDIO_E_STALE;
#endif
        audio_result r=ws63_service_channel_source_start(&channel,channel.stream_generation);
        if(r!=AUDIO_OK)return r;
    }
    peer.pending=peer.done=0;return AUDIO_OK;
}
audio_result audio_service_session_pcm_bind(uint32_t generation,const audio_callbacks *cb)
{
#ifdef WS63_AUDIO_QUERY_RESTART
    if(channel.media_context)return AUDIO_E_STATE; /* diagnostic route cannot replace the formal owner */
#endif
    return ws63_service_channel_media(&channel,generation,cb);
}
audio_result audio_service_session_pcm_bind_context(uint32_t generation,const audio_callbacks *cb,audio_context *context)
{
#ifdef WS63_AUDIO_QUERY_RESTART
    if(channel.stream_generation && generation!=channel.stream_generation) {
        if(osal_in_interrupt() || channel.task!=osal_get_current_tid() || channel.busy)return AUDIO_E_CONTEXT;
        if(!generation || channel.stream_generation!=query_start.stream || generation!=query_start.stream+1u ||
           channel.media_context!=context || channel.rx_started_generation!=query_start.stream ||
           !cb || cb->user!=channel.callbacks.user || cb->receive!=channel.callbacks.receive ||
           cb->sent!=channel.callbacks.sent || cb->event!=channel.callbacks.event ||
           cb->consume!=channel.callbacks.consume)return AUDIO_E_STALE;
        audio_result quiet=query_stopped(1);
        if(quiet!=AUDIO_OK)return quiet;
    }
#endif
    return ws63_service_channel_media_context(&channel,generation,cb,context);
}
audio_result audio_service_session_pcm_collect_tx(uint32_t generation,uint16_t *collected)
{ return ws63_service_channel_collect_tx(&channel,generation,collected); }
#ifdef WS63_AUDIO_PCM_RETAINED_RESTART
audio_result audio_service_session_pcm_retained(uint32_t generation,int stopped,ws63_retained_stream_observation *out)
{ return ws63_service_channel_retained(&channel,generation,stopped,out); }
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
audio_result audio_service_session_pcm_stopped(uint32_t generation,ws63_stopped_stream_observation *out)
{ return ws63_service_channel_stopped(&channel,generation,out); }
#endif
audio_result audio_service_session_pcm_next_delivery(uint32_t generation,uint64_t *due)
{
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    return ws63_service_channel_next_delivery(&channel,generation,due);
#else
    (void)generation;(void)due;return AUDIO_E_UNSUPPORTED;
#endif
}
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
static __attribute__((noinline)) int pcm_source_owner_live(uint32_t generation)
{
    if(osal_in_interrupt() || channel.task!=osal_get_current_tid() || !generation ||
       channel.stream_generation!=generation || !channel.bound || channel.busy || channel.working ||
       !channel.ready || channel.closing || channel.fault || channel.radio_lost ||
       !channel.media_enabled || !channel.tx_open || channel.parent_update_pending ||
       !channel.owner || !channel.owner->active || channel.owner->queued || channel.owner->inflight ||
       !channel.native.owned || channel.native.state!=WS63_CHANNEL_LINK_READY ||
       channel.native.fault || channel.native.stop_requested || channel.native.needs_parent_close)return 0;
#ifdef WS63_AUDIO_IOB_RUNTIME_EXERCISE
    if(parameter_exercise.pending || parameter_exercise.armed || parameter_exercise.fault)return 0;
#endif
    return 1;
}
static __attribute__((noinline)) int pcm_update_quiet_live(void)
{
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(!ws63_service_update_quiet(&channel) || channel.update.fault)return 0;
#endif
    return 1;
}
static int pcm_update_idle(void)
{
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(!pcm_update_quiet_live() || channel.update.label_pending ||
       channel.update.request_pending || channel.update.radio_wait)return 0;
#endif
    return 1;
}
int audio_service_session_pcm_idle_eligible(uint32_t generation)
{
    return pcm_source_owner_live(generation) && pcm_update_idle();
}
#endif
#ifdef WS63_AUDIO_PCM_TX_RESERVE
static int pcm_turn_owner_live(uint32_t stream)
{
    return pcm_source_owner_live(stream) && channel.transmitting && pcm_update_quiet_live();
}
static int pcm_play_owner_live(uint32_t stream)
{
    if(!pcm_source_owner_live(stream) || !channel.transmitting)return 0;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(channel.update.fault)return 0;
#endif
    return 1;
}
/* Only stages in a live source generation have a denominator. A
 * checkpoint may run repeatedly without a new PCM frame. */
ws63_turn_edge *audio_service_session_turn_trace(uint32_t parent,unsigned edge)
{
    ws63_service_timing *s=&channel.timing;
    if(!s->turn.used || s->turn.overflow || edge<1 || edge>2 || channel.generation!=parent ||
       s->turn.parent!=parent || channel.stream_generation!=s->turn.stream ||
       !channel.transmitting)return NULL;
    ws63_turn_edge *r=&s->turn.rows[s->turn.used-1u].edge[edge-1u];
    ws63_turn_count(r,&r->seen);
    return r;
}
int audio_service_session_pcm_turn(uint32_t parent,uint32_t stream,uint64_t origin,
    uint32_t ordinal,uint64_t now,unsigned edge,ws63_turn_edge *trace,const ws63_turn_callback *prior)
{
    if(channel.generation!=parent || !pcm_source_owner_live(stream) ||
       !channel.transmitting || channel.local_receive_closed)return ws63_turn_note(trace,TURN_OWNER);
#ifdef WS63_TURN_OLD_AXIS
    int waiting=!pcm_update_idle();
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    ws63_turn_stream *row=NULL;
    if(waiting) {
        ws63_service_timing *t=&channel.timing;
        if(edge!=2 || !trace || !t->turn.used || t->turn.overflow || t->turn.used>2)
            return ws63_turn_note(trace,TURN_OWNER);
        row=&t->turn.rows[t->turn.used-1u];
        if(row->stream!=stream || trace!=&row->edge[1])return ws63_turn_note(trace,TURN_OWNER);
        ws63_turn_count(trace,&row->waiting);
        if(!ws63_service_update_old_turn(&channel,ordinal,now))return ws63_turn_note(trace,TURN_OWNER);
        ws63_turn_count(trace,&row->eligible);
    }
#else
    (void)edge;
    if(waiting)return ws63_turn_note(trace,TURN_OWNER);
#endif
    if(ws63_native_iob_rx_head_matches(channel.native.handle,parent,channel.rx_epoch))
        return ws63_turn_note(trace,TURN_FIFO);
    int reserved=ws63_service_timing_turn(&channel.timing,parent,stream,origin,ordinal,now);
#ifdef WS63_TURN_RX_GAP
    /* The passive E_PENDING owner keeps its original, independent
     * old-axis decision. A gap never advances a waiting update. */
    if(!reserved && !waiting && edge==2 && !channel.role && channel.timing.turn.decision==TURN_EARLY)
        reserved=ws63_service_channel_reserve_gap(&channel,ordinal,now,trace,prior);
#else
    (void)prior;
#endif
    if(!reserved)return ws63_turn_note(trace,channel.timing.turn.decision);
    /* Same successful reservation as TURN. A failed public claim has no
     * ticket. The next successful decision always replaces its marker. */
    channel.timing.turn.old=(uint8_t)waiting;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    if(row)ws63_turn_count(trace,&row->due);
#endif
    return 1;
#else
    (void)edge;(void)prior;
    if(channel.timing.turn.anchor_group!=channel.native.origin_group ||
       channel.timing.turn.anchor_tick!=channel.native.wire.instant) {
        if(pcm_update_quiet_live())
            (void)ws63_service_timing_reanchor_turn(&channel.timing,channel.acb,channel.generation,
                &channel.native.wire,channel.role?0u:1u,channel.native.origin_group);
        if(channel.timing.turn.anchor_group!=channel.native.origin_group ||
           channel.timing.turn.anchor_tick!=channel.native.wire.instant)
            return ws63_turn_note(trace,TURN_OWNER);
    }
    if(!pcm_update_quiet_live()) {
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) && defined(WS63_AUDIO_PCM_BODY_PERIODIC) && \
    defined(WS63_T_PREPARE_LEAD_US)
        if(!channel.role || !ws63_service_update_t_turn_live(&channel,stream,ordinal,now))
#endif
            return ws63_turn_note(trace,TURN_OWNER);
    }
    if(ws63_native_iob_rx_head_matches(channel.native.handle,parent,channel.rx_epoch))
        return ws63_turn_note(trace,TURN_FIFO);
    if(!ws63_service_timing_turn_preload(&channel.timing,parent,stream,origin,ordinal,now))
        return ws63_turn_note(trace,channel.timing.turn.decision);
    channel.timing.turn.old=0;
    return 1;
#endif
}
int audio_service_session_pcm_window_open(uint32_t parent,uint32_t stream,
    uint64_t origin,uint32_t ordinal,uint64_t now)
{
#ifndef WS63_T_PREPARE_LEAD_US
    if(channel.role)return 0;
#endif
    /* A T scratch can be ready before the collection window. Non-edge
     * claims must wait too, including while the update anchor is stale.
     * Edge claims use turn_preload and native checks remain authoritative. */
    if(channel.generation!=parent || !pcm_source_owner_live(stream) ||
       !channel.transmitting || channel.local_receive_closed)return channel.role?-1:0;
    if(channel.timing.turn.anchor_group!=channel.native.origin_group ||
       channel.timing.turn.anchor_tick!=channel.native.wire.instant) {
        if(pcm_update_quiet_live())
            (void)ws63_service_timing_reanchor_turn(&channel.timing,channel.acb,channel.generation,
                &channel.native.wire,channel.role?0u:1u,channel.native.origin_group);
        if(channel.timing.turn.anchor_group!=channel.native.origin_group ||
           channel.timing.turn.anchor_tick!=channel.native.wire.instant)return channel.role?-1:0;
    }
    if(!pcm_update_quiet_live()) {
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) && defined(WS63_AUDIO_PCM_BODY_PERIODIC) && \
    defined(WS63_T_PREPARE_LEAD_US)
        if(channel.role)return ws63_service_update_t_window_open(&channel,stream,origin,ordinal,now);
#endif
        return channel.role?-1:0;
    }
    return ws63_service_timing_window_open(&channel.timing,parent,stream,origin,ordinal,now);
}
uint64_t audio_service_session_pcm_wake_due(uint32_t parent,uint32_t stream,
    uint64_t origin,uint32_t ordinal,uint32_t period_us)
{
    if(!origin || !period_us || (uint64_t)ordinal>(UINT64_MAX-origin)/period_us)return 0;
    uint64_t nominal=origin+(uint64_t)ordinal*period_us;
    if(channel.role || channel.generation!=parent || !pcm_turn_owner_live(stream) ||
       channel.local_receive_closed || channel.timing.turn.anchor_group!=channel.native.origin_group ||
       channel.timing.turn.anchor_tick!=channel.native.wire.instant)return nominal;
    return ws63_service_timing_wake_due(&channel.timing,parent,stream,origin,ordinal,period_us);
}
uint64_t audio_service_session_pcm_claim_due(uint32_t parent,uint32_t stream,
    uint64_t origin,uint32_t ordinal,uint64_t now)
{
#ifndef WS63_T_PREPARE_LEAD_US
    (void)parent;(void)stream;(void)origin;(void)ordinal;(void)now;
    return 0;
#else
    if(!channel.role || channel.generation!=parent || !pcm_source_owner_live(stream) ||
       !channel.transmitting || channel.local_receive_closed)return 0;
    if(channel.timing.turn.anchor_group!=channel.native.origin_group ||
       channel.timing.turn.anchor_tick!=channel.native.wire.instant) {
        if(pcm_update_quiet_live())
            (void)ws63_service_timing_reanchor_turn(&channel.timing,channel.acb,channel.generation,
                &channel.native.wire,0u,channel.native.origin_group);
        if(channel.timing.turn.anchor_group!=channel.native.origin_group ||
           channel.timing.turn.anchor_tick!=channel.native.wire.instant)return 0;
    }
    if(!pcm_update_quiet_live()) {
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) && defined(WS63_AUDIO_PCM_BODY_PERIODIC)
        return ws63_service_update_t_claim_due(&channel,stream,origin,ordinal,now);
#else
        return 0;
#endif
    }
    return ws63_service_timing_claim_due(&channel.timing,parent,stream,origin,ordinal,now);
#endif
}
/* Same Host owner, no callback or task boundary between returning from
 * the successful public copy and attaching its ticket to the reservation. */
void audio_service_session_pcm_turn_bind(uint32_t ticket,unsigned edge)
{
    channel.timing.turn.ticket=ticket;channel.timing.turn.edge=(uint8_t)edge;
    ++channel.timing.turn.early[edge-1u];
#ifdef WS63_TURN_OLD_AXIS
    if(channel.timing.turn.old) {
        ws63_turn_stream *row=&channel.timing.turn.rows[channel.timing.turn.used-1u];
        ws63_turn_count(&row->edge[1],&row->bound);
    }
#ifdef WS63_TURN_RX_GAP
    else if(edge==2 && channel.timing.turn.decision==TURN_EARLY) {
        /* Only the gap branch binds an EARLY decision. A fresh ordinary
         * reservation rewrites decision before the synchronous copy. */
        ws63_turn_stream *row=&channel.timing.turn.rows[channel.timing.turn.used-1u];
        row->gap_ticket=ticket;
        if(row->rejoin_candidate)ws63_turn_count(&row->edge[1],&row->rejoin_bound);
        ws63_turn_count(&row->edge[1],&row->gap_bound);
    }
#endif
#endif
}
#endif
audio_result audio_service_session_pcm_source_origin(uint32_t generation,uint64_t *origin,uint64_t *producer)
{
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    if(channel.update.install.core.active)return AUDIO_E_BUSY;
#endif
    if(osal_in_interrupt() || channel.task!=osal_get_current_tid() || channel.busy)return AUDIO_E_CONTEXT;
    if(generation!=channel.stream_generation)return AUDIO_E_STALE;
    if(!channel.bound || !channel.ready || !channel.transmitting || channel.fault || channel.closing ||
       channel.working || channel.owner->queued)return AUDIO_E_STATE;
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    return ws63_service_timing_origin(&channel.timing,channel.acb,channel.native.handle,channel.generation,
        &channel.native.wire,channel.role?0u:1u,channel.native.origin_group,origin,producer);
#else
    uint32_t period=channel.role?channel.native.wire.second_period_us:channel.native.wire.first_period_us;
    return ws63_native_tx_source_origin(channel.native.handle,channel.generation,period,origin,producer);
#endif
}
audio_result audio_service_session_pcm_submit(uint32_t generation,uint32_t ticket,
    const uint8_t *p,uint16_t n,uint64_t deadline)
{ return ws63_service_channel_submit(&channel,generation,ticket,p,n,deadline); }
#ifdef WS63_AUDIO_PCM_TX_PRESSURE
audio_result audio_service_session_pcm_pressure(uint32_t generation,ws63_native_tx_pressure *out)
{
    if(osal_in_interrupt() || channel.task!=osal_get_current_tid() || channel.busy)return AUDIO_E_CONTEXT;
    if(!channel.bound || !channel.ready || !channel.tx_open || !channel.transmitting || channel.closing || channel.fault)return AUDIO_E_STATE;
    if(generation!=channel.stream_generation || generation!=channel.tx_started_generation)return AUDIO_E_STALE;
    return ws63_native_tx_pressure_get(channel.native.handle,channel.generation,generation,out);
}
#endif
audio_result audio_service_session_pcm_submit_origin(uint32_t generation,uint32_t ticket,
    const uint8_t *p,uint16_t n,uint64_t generated,uint64_t deadline)
{ return ws63_service_channel_submit_origin(&channel,generation,ticket,p,n,generated,deadline); }
audio_result audio_service_session_observe(audio_session_observation *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out)return AUDIO_E_ARGUMENT;
    if(!owner.active || !channel.bound)return AUDIO_E_STATE;
    *out=(audio_session_observation){.generation=owner.generation,.completed_epoch=owner.completed_epoch,
        .stream_generation=channel.stream_generation,.fault=channel.fault?channel.fault:owner.channel_fault,
        .completed_result=owner.completed_result,.role=channel.role,.associated=owner.associated,
        .streaming=owner.streaming,.pending_opcode=(owner.queued || owner.inflight)?owner.request.opcode:0,
        .ready=channel.ready,.retired=(uint8_t)audio_service_session_channel_retired(),
        .follow_epoch=follow.waiting?follow.epoch:0};
#ifdef WS63_AUDIO_QUERY_MEDIA
    /* A closed channel alone is not a peer request. The deferred receipt
     * survives respond() until the next method or binding. Require the same
     * owner transaction even if retirement finished before this Host poll. */
    if(deferred.opcode==AUDIO_AS_RELEASE && deferred.token.generation==owner.generation &&
       deferred.epoch && deferred.epoch==owner.operation_epoch && !deferred.error &&
       deferred.length==6 && deferred.value[0]==AUDIO_AS_RELEASE && deferred.value[1]==2 &&
       !deferred.value[3] && !deferred.value[5] && !peer.pending && !peer.issuing) {
        out->peer_release=(deferred.active && out->pending_opcode==AUDIO_AS_RELEASE &&
            owner.request.epoch==deferred.epoch && owner.request.mask==3 && owner.associated==3) ||
            (!deferred.active && out->retired && owner.completed_epoch==deferred.epoch &&
             owner.completed_result==AUDIO_OK);
    }
#endif
    if(!out->fault)out->fault=follow.fault?follow.fault:peer.failed?AUDIO_E_DATA:AUDIO_OK;
    for(unsigned i=0;i<2;i++) {
        if(owner.ap[i].present==AUDIO_AS_CONFIGURED)out->configured|=(uint8_t)(1u<<i);
        out->format[i]=owner.ap[i].format;
    }
    return AUDIO_OK;
}
audio_result audio_service_session_reuse(uint32_t generation)
{
    if(osal_in_interrupt() || channel.task!=osal_get_current_tid() || channel.busy)return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    if(owner.generation!=generation || channel.generation!=generation)return AUDIO_E_STALE;
    if(!channel.bound || !owner.active || channel.fault || owner.channel_fault || peer.failed ||
       channel.needs_parent_close || channel.native.fault ||
       !ws63_native_llcp_parent_alive(channel.acb,generation))return AUDIO_E_STATE;
#ifdef WS63_AUDIO_PCM_SESSION
    if(parent_session.generation!=generation || parent_session.retired || parent_session.fault)
        return AUDIO_E_STATE;
#endif
    if(channel.working || channel.closing || channel.ready || channel.native.owned || channel.native.polling ||
       channel.parent_update_pending || channel.tx_open || channel.rx.initialized || channel.rx.busy ||
       channel.rx.stats.used || channel.rx_epoch_active || channel.receiving || channel.transmitting ||
       owner.dispatching || owner.queued || owner.inflight || owner.associated || owner.streaming ||
       owner.ap[0].present || owner.ap[1].present || peer.pending ||
       (deferred.active && !(follow.enabled && follow.waiting && follow.epoch==deferred.epoch &&
         !deferred.error && deferred.length==6 && deferred.value[0]==AUDIO_AS_RELEASE &&
         !deferred.value[3] && !deferred.value[5] &&
         owner.completed_epoch==follow.epoch && owner.completed_result==AUDIO_OK)))
        return AUDIO_E_BUSY;
    if(channel.native.state==WS63_CHANNEL_EMPTY)
        return channel.native.build.retained?AUDIO_E_BUSY:AUDIO_OK;
    return channel.native.native_retired && audio_service_session_channel_retired()?AUDIO_OK:AUDIO_E_BUSY;
}
audio_result audio_service_session_follow(uint32_t generation,int enable)
{
    if(osal_in_interrupt() || channel.task!=osal_get_current_tid() || channel.busy)return AUDIO_E_CONTEXT;
    if(enable!=0 && enable!=1)return AUDIO_E_ARGUMENT;
    if(!generation || owner.generation!=generation || channel.generation!=generation)return AUDIO_E_STALE;
    if(!channel.bound || !owner.active)return AUDIO_E_STATE;
    if(enable==follow.enabled)return AUDIO_OK; /* never extend a pending deadline */
    if(enable && (deferred.active || channel.fault || peer.failed))return AUDIO_E_BUSY;
    follow.enabled=(uint8_t)enable;
    /* Cancellation cannot turn a held successful result into permission for
     * another configuration. Negative reply/normal fault cleanup follows. */
    if(!enable && follow.epoch && deferred.active) { follow.fault=AUDIO_E_CANCELLED;peer.failed=1; }
    return AUDIO_OK;
}
audio_result audio_service_session_follow_ready(uint32_t generation,uint32_t epoch)
{
    audio_result r=audio_service_session_reuse(generation);if(r!=AUDIO_OK)return r;
    if(!epoch || !follow.enabled || !follow.waiting || follow.epoch!=epoch)return AUDIO_E_STALE;
    /* Ready may arrive before the next service poll. The fixed deadline must
     * still win; clearing waiting first would revive an expired transaction. */
    if(uapi_tcxo_get_us()>=follow.deadline) {
        follow.fault=AUDIO_E_TIMEOUT;peer.failed=1;return AUDIO_E_TIMEOUT;
    }
    follow.waiting=0;return AUDIO_OK;
}
audio_result audio_service_session_media_quiescent(uint32_t generation)
{
    if(osal_in_interrupt() || channel.task!=osal_get_current_tid() || channel.busy ||
       channel.native.polling || channel.rx.busy)return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    if(owner.generation!=generation || channel.generation!=generation)return AUDIO_E_STALE;
    if(owner.active || channel.bound || channel.working || channel.native.owned ||
       channel.tx_open || channel.rx.initialized || channel.rx_epoch_active || channel.rx.stats.used ||
       owner.dispatching || owner.queued || owner.inflight || owner.associated || owner.streaming ||
       (channel.native.build.retained && !channel.native.native_retired))return AUDIO_E_BUSY;
    /* One serialized Host owner. Check actual native pool ownership as well as
     * channel flags before allowing control detach/rearm or key retirement.
     * Faults deliberately retain FAULTED, not the normal CLOSED state. Never
     * clear those faults merely to obtain a successful retirement report. */
    static ws63_native_stats ns;
    static ws63_native_tx_stats ts;
    ws63_native_iob_stats(&ns);ws63_native_tx_stats_get(&ts);
    if(ns.used || ts.reserved_txpd || ts.reserved_buffers || ts.queued || ts.inflight || ts.completed)
        return AUDIO_E_BUSY;
    if(!reported_fault_retired && (channel.fault || channel.native.fault || owner.channel_fault) &&
       !ws63_native_llcp_parent_alive(channel.acb,generation)) {
        reported_fault_retired=1;
        const ws63_channel_first_failure *first=&channel.first_failure;
        osal_printk("[AUDIOCTRL] CHANNEL_FIRST_FAILURE version=1 parent=%u stream=%u child=%u seen=%u site=%u result=%d backend_at_first=%u backend_abort=%u ready=%u closing=%u working=%u receiving=%u transmitting=%u owner_active=%u parent_read=%d scope=first-channel-fail-before-mutation-no-clock irq=0\r\n",
            first->generation,first->stream,first->epoch,first->seen,first->site,first->result,
            first->backend_site,channel.backend_fault_site,first->ready,first->closing,first->working,
            first->receiving,first->transmitting,first->owner_active,first->parent_read);
        const ws63_parent_live_failure *live=&first->parent_live;
        osal_printk("[AUDIOCTRL] CHANNEL_FIRST_PARENT version=1 parent=%u seen=%u reason=%u binding_fault=%d acb=%u dead=%u closing=%u role=%u observed=%u trigger_irq=%u scope=first-controller-false-not-resampled-not-air irq=0\r\n",
            live->generation,live->seen,live->reason,live->binding_fault,live->acb,
            live->dead,live->closing,live->role,live->observed,live->in_irq);
        osal_printk("[AUDIOCTRL] SERVICE_CHANNEL_FAULT_RETIRED generation=%u epoch=%u fault=%d native_fault=%d owner_fault=%d state=%u native_retired=%u native=%u tx=%u rx=%u associated=%u queued=%u inflight=%u rx_used=%u txpd=%u buffers=%u tx_queued=%u tx_inflight=%u tx_done=%u parent_alive=0 irq=0\r\n",
            generation,channel.native.epoch,channel.fault,channel.native.fault,owner.channel_fault,
            channel.native.state,channel.native.native_retired,channel.native.owned,channel.tx_open,
            channel.rx.initialized,owner.associated,owner.queued,owner.inflight,ns.used,
            ts.reserved_txpd,ts.reserved_buffers,ts.queued,ts.inflight,ts.completed);
        const ws63_native_iob_build *b=&channel.native.build;
        (void)audio_channel_open_admission_report(&channel);
        initial_map_report_once();
        clock_retry_report_once();
        osal_printk("[AUDIOCTRL] CHANNEL_BUILD_RETIRED generation=%u epoch=%u native_status=%d admission=%d installed=%u scheduled=%u retained_at_return=%u crypto_consumed=%u irq=0\r\n",
            generation,channel.native.epoch,b->native_status,b->admission,b->installed,b->scheduler_called,b->retained,b->crypto_consumed);
        if(channel.native.native_retired && b->map_installation) {
            /* Same quiet outlet, before LLCP close can discard its retained
             * history. Never relabel FAULTED as a normal channel retirement. */
            memset(&phase,0,sizeof(phase));
            audio_result pr=ws63_native_iob_rx_phase_read(channel.native.handle,generation,&phase,0,NULL);
            audio_result mr=audio_channel_map_fault_report(&channel.native,pr,&phase);
            if(mr!=AUDIO_OK)osal_printk("[AUDIOCTRL] CHANNEL_MAP_FAULT_UNAVAILABLE version=1 parent=%u child=%u result=%d irq=0\r\n",
                generation,channel.native.epoch,mr);
        }
#if defined(WS63_AUDIO_PCM_PSK4M) || defined(WS63_AUDIO_VENDOR_INSTALL)
        phy_report_once();
#endif
    }
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    /* FAULTED is deliberately distinct from normal CLOSED. Retain and emit
     * the update/label failure evidence at this same truly quiet outlet too. */
    if(reported_fault_retired && ws63_service_update_quiet(&channel)) {
        (void)ws63_service_update_report(&channel);
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
        (void)ws63_service_channel_parameter_trace_report(&channel);
#endif
    }
#endif
    return AUDIO_OK;
}
#ifdef WS63_AUDIO_PCM_1440_SESSION
static void rx_event_point_report(unsigned i,unsigned side,const ws63_native_rx_event_point *p)
{
    osal_printk("[AUDIOPCM] RX_EVENT_POINT i=%u side=%u status=%u raw=%u env_event=%u processed=%u total=%u secondary=%u cursor=%u buffer=%u valid=%u irq=0\r\n",
        i,side,p->pd_status,p->pd_length,p->env_event,p->processed,p->total,p->secondary,p->cursor,p->buffer,p->valid);
}
audio_result audio_service_session_rx_events_report(uint32_t generation)
{
    static uint32_t reported;
    static ws63_native_rx_events trace;
    static ws63_native_rx_event row;
    audio_result r=audio_service_session_media_quiescent(generation);
    if(r!=AUDIO_OK)return r;
    if(reported)return reported==generation?AUDIO_OK:AUDIO_E_STALE;
#ifdef WS63_AUDIO_PCM_SOURCE_JOBS
    /* Do not add cold UART time to an active source job. A subsequent Host
     * post may report only after execute has sampled its previous return. */
    r=ws63_native_work_source_read(0,&source_job_stats,NULL);
    if(r!=AUDIO_OK)return r;
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    /* Existing terminal hook: its caller has retired security queues/timers,
     * and media_quiescent above verifies old native resources/owner identity.
     * Logging cannot complete operations, relax timers or clear a fault. */
    if(!timing_reports_released) {
        uint64_t entered=uapi_tcxo_get_us();timing_reports_released=1;
        raw_report_once();radio_report_if_quiet();ledger_report_once();
#ifdef WS63_AUDIO_PCM_COLD_CONTROL
        retired_detail_report();
#endif
        uint64_t completed=uapi_tcxo_get_us();
        osal_printk("[AUDIOPCM] LATE_REPORT_SCOPE generation=%u released=1 entered_us=%llu completed_us=%llu elapsed_us=%llu irq=0\r\n",
            generation,(unsigned long long)entered,(unsigned long long)completed,
            (unsigned long long)(completed>=entered?completed-entered:0));
    }
#endif
    r=ws63_native_iob_rx_events_read(0,&trace,NULL);if(r!=AUDIO_OK)return r;
    reported=generation;
    osal_printk("[AUDIOPCM] RX_EVENTS generation=%u result=0 end_calls=%u data_calls=%u d5=%u d6=%u d7=%u d8=%u d9=%u d10=%u samples=%u skipped=%u overflow=%u invalid_post=%u saturated=%u scope=local-native-callbacks-not-RF irq=0\r\n",
        generation,trace.calls[0],trace.calls[1],trace.dispatch[0],trace.dispatch[1],trace.dispatch[2],
        trace.dispatch[3],trace.dispatch[4],trace.dispatch[5],trace.used,trace.skipped,trace.overflow,trace.invalid_post,trace.saturated);
    for(unsigned i=0;i<trace.used && i<WS63_RX_EVENT_SAMPLES;i++) {
        r=ws63_native_iob_rx_events_read(i,&trace,&row);
        if(r!=AUDIO_OK) {
            osal_printk("[AUDIOPCM] RX_EVENT_READ_FAIL i=%u result=%d irq=0\r\n",i,r);break;
        }
        osal_printk("[AUDIOPCM] RX_EVENT i=%u generation=%u handle=%u event=%u kind=%u ordinal=%u role=%u info=%u post_owner=%u origin_irq=%u entered_us=%llu left_us=%llu irq=0\r\n",
            i,row.generation,row.handle,row.event,row.kind,row.ordinal,row.role,row.info_valid,row.post_owner,row.origin_irq,
            (unsigned long long)row.entered_us,(unsigned long long)row.left_us);
        rx_event_point_report(i,0,&row.before);rx_event_point_report(i,1,&row.after);
    }
    osal_printk("[AUDIOPCM] RX_EVENTS_END generation=%u samples=%u result=%d irq=0\r\n",generation,trace.used,r);
    return r;
}
#endif
audio_result audio_service_session_security_ready(uint32_t generation)
{
    if(osal_in_interrupt() || session_task!=osal_get_current_tid() ||
       channel.task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    if(owner.generation!=generation || channel.generation!=generation)return AUDIO_E_STALE;
    if(!owner.active || !channel.bound)return AUDIO_E_STATE;
    if(channel.fault)return channel.fault;
#ifdef WS63_AUDIO_PCM_SECURE
    return ws63_parent_crypto_ready(channel.acb,generation);
#else
    return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result audio_service_session_security_quiescent(uint32_t generation)
{
    if(osal_in_interrupt() || (session_task && session_task!=osal_get_current_tid()))return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    /* Once a native channel has ever been bound, require its actual media
     * ledger. The pre-channel SSAP responder may own this generation without
     * ever creating a media task or child. Its owner must already be closed. */
    if(channel.generation)return audio_service_session_media_quiescent(generation);
    if(owner.generation && owner.generation!=generation)return AUDIO_E_STALE;
    if(owner.active || owner.dispatching || owner.queued || owner.inflight || owner.associated || owner.streaming ||
       channel.bound || channel.busy || channel.working || channel.native.owned || channel.native.polling ||
       channel.tx_open || channel.rx.initialized || channel.rx.busy || channel.rx.stats.used ||
       channel.rx_epoch_active || channel.receiving || channel.transmitting ||
       (channel.native.build.retained && !channel.native.native_retired) || deferred.active || peer.pending || follow.waiting)
        return AUDIO_E_BUSY;
    return AUDIO_OK;
}
audio_result audio_service_session_retire_prehost(uint16_t lcid,uint32_t generation)
{
    if(osal_in_interrupt() || session_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(!generation || owner.generation!=generation || recovery_lcid!=lcid)return AUDIO_E_STALE;
    audio_result r=ws63_native_ssap_quiescent(lcid,generation);if(r!=AUDIO_OK)return r;
    if(channel.generation!=generation && (channel.bound || channel.native.owned || channel.tx_open || channel.rx.initialized))return AUDIO_E_BUSY;
    audio_service_session_close();
    r=channel.generation==generation?audio_service_session_media_quiescent(generation):
        (owner.active || owner.dispatching || owner.queued || owner.inflight || owner.associated || owner.streaming?AUDIO_E_BUSY:AUDIO_OK);
    /* SSAP already retired the real reservation; only now forget its token. */
    if(r==AUDIO_OK)deferred.active=0;
    return r;
}
audio_result audio_service_session_quiescent(uint32_t generation)
{
    audio_result r=audio_service_session_media_quiescent(generation);
    if(r!=AUDIO_OK)return r;
    r=ws63_native_llcp_quiescent(channel.acb,generation);
    if(r!=AUDIO_OK)return r;
    r=ws63_native_ssap_quiescent(recovery_lcid,generation);
#ifdef WS63_AUDIO_PCM_SESSION
    if(r==AUDIO_OK)r=audio_service_session_parent_retire(generation);
#endif
    return r;
}
void audio_service_session_abort(audio_result reason)
{
    if(osal_in_interrupt() || reason>=AUDIO_OK)return;
#ifdef WS63_AUDIO_PCM_SESSION
    audio_service_session_parent_cancel();
#endif
    if(channel.bound)(void)ws63_service_channel_abort(&channel,reason);
    peer.failed=1;
}
void audio_service_session_abort_at(uint32_t parent,uint32_t stream,audio_result reason,uint32_t site)
{
    if(!osal_in_interrupt() && reason<AUDIO_OK && site && channel.bound &&
       owner.generation==parent && channel.generation==parent && channel.stream_generation==stream &&
       !channel.backend_fault_site)channel.backend_fault_site=site;
    audio_service_session_abort(reason); /* Original cleanup, even if metadata mismatches. */
}
#ifdef WS63_AUDIO_PCM_FAULT_LIVE
audio_result audio_service_session_fault_live(uint32_t parent,uint32_t stream,ws63_fault_live *out)
{
    if(osal_in_interrupt() || session_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(!out || !parent || !stream)return AUDIO_E_ARGUMENT;
    uintptr_t p=(uintptr_t)out,c=(uintptr_t)&channel,o=(uintptr_t)&owner;
    if((p<=c?c-p<sizeof(*out):p-c<sizeof(channel)) ||
       (p<=o?o-p<sizeof(*out):p-o<sizeof(owner)))return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!channel.bound || channel.generation!=parent || channel.stream_generation!=stream || owner.generation!=parent)r=AUDIO_E_STALE;
    else {
        out->native_epoch=channel.native.epoch;out->rx_epoch=channel.rx_epoch;
        out->owner_queued=owner.queued;out->owner_inflight=owner.inflight;
        out->owner_streaming=owner.streaming;out->owner_associated=owner.associated;
        out->ready=channel.ready;out->busy=channel.busy;out->working=channel.working;
        out->receiving=channel.receiving;out->transmitting=channel.transmitting;
        out->receive_closed=channel.local_receive_closed;out->map_pending=channel.parent_update_pending;out->radio_lost=channel.radio_lost;
        out->rx_seen=channel.rx_seen;out->rx_pushed=channel.rx_pushed;out->rx_failed=channel.rx_push_failed;
        out->rx_stopped=channel.rx_stopped;out->rx_stale=channel.stale_media_rx;out->rx_invalid=channel.invalid_media_rx;
        out->rx_result=ws63_native_iob_rx_fault_read(channel.native.handle,parent,&out->rx);
        ws63_native_tx_stats_get(&out->tx);
        out->host_result=ws63_native_work_snapshot(&out->host);
    }
    osal_irq_restore(key);return r;
}
#endif
#endif
