#include "audio_ws63_profile.h"
/* M0 two-node control exercise. Normal SLE/SSAP APIs, no synthetic ISO state.
 * Optional service-db builds advertise a partial typed-member fixture only.
 * The absent-handle method test expects a real standard
 * invalid-handle response for an actually absent item, never fabricated success. */
#include "audio_control.h"
#include "ws63_native_work.h"
#ifdef WS63_AUDIO_PCM_SESSION
#include "audio_pcm_endpoint.h"
#include "ws63_platform.h"
#include "ws63_host_stack.h"
#include "ws63_native_iob.h"
#include "ws63_native_tx.h"
#include "ws63_rf_proof.h"
#include "ws63_native_deadline.h"
#include "ws63_native_hci_rx.h"
#include "ws63_native_hci_owner.h"
#include "ws63_native_hci_timer.h"
#include "ws63_native_connection.h"
#ifdef WS63_AUDIO_PARENT_AUTH
#include "ws63_parent_auth.h"
#ifdef WS63_AUDIO_VENDOR_CCM_SELECTOR
#include "ws63_ccm_selector.h"
#endif
#include "ws63_native_crypto_worker.h"
#include "ws63_native_crypto_tasks.h"
#include "ws63_native_aes_quiet.h"
#include "ws63_native_aes_tasks.h"
#include "ws63_native_crypto_messages.h"
#include "ws63_native_crypto_epoch.h"
#include "ws63_native_task_heap.h"
#include "ws63_native_ecc_boundary.h"
#include "ws63_native_host_mp.h"
#include "ws63_native_security_queue.h"
#include "ws63_native_sm_timer.h"
static ws63_parent_auth parent_auth;
static unsigned parent_auth_reported;
#endif
#ifdef WS63_AUDIO_PARENT_FRESH_PAIR
#include "ws63_parent_unpair.h"
static ws63_parent_unpair parent_unpair;
static unsigned unpair_reported;
#endif
#ifdef WS63_AUDIO_PCM_RECOVERY
#include "audio_reconnect.h"
static audio_reconnect reconnect;
static unsigned endpoint_parked,stop_requested;
static unsigned control_initialized;
static uint64_t stop_requested_us;
static audio_parent_close parent_close;
/* Lifetime transition serial survives mailbox reuse; callback writes under IRQ
 * lock, only the owning Host task issues close requests. Saturation quarantines. */
static uint32_t connection_serial;
static unsigned connection_serial_fault;
#endif
static unsigned pcm_attached;
/* Successful acquisitions, retained until the attempt is proven retired.
 * Do not infer these from a later stage or publish all-or-nothing bound early. */
enum { ACQUIRED_SSAP=1,ACQUIRED_CATALOG=2,ACQUIRED_PROPERTIES=4,
       ACQUIRED_LLCP=8,ACQUIRED_SESSION=16,ACQUIRED_CHANNEL=32 };
static unsigned attempt_acquired;
static unsigned fault_control_retired;
static unsigned pcm_watch;
#if defined(WS63_AUDIO_PCM_BODY_PSK4M) && defined(WS63_AUDIO_PCM_RELAY_READY_PRIORITY) && \
    defined(WS63_AUDIO_PCM_SECURE) && defined(WS63_AUDIO_PARENT_FRESH_PAIR) && \
    defined(WS63_AUDIO_PARENT_AUTH) && defined(WS63_AUDIO_SERVICE_CHANNEL) && defined(WS63_AUDIO_SERVICE_PROPERTIES) && \
    !defined(WS63_AUDIO_PCM_RECOVERY) && !defined(WS63_AUDIO_DEVICE_DISCOVERY) && \
    !defined(WS63_AUDIO_DEVICE_SERVER_ADDRESS_BYTES) && !defined(WS63_AUDIO_QUERY_RESPONDER) && \
    !defined(WS63_AUDIO_VENDOR_INSTALL) && !defined(WS63_AUDIO_PEER_DISCOVERY)
/* Single-boot, fixed-address encrypted relay fixture only. The discovery
 * callbacks carry no attempt token, so never rearm this owner. */
#define WS63_FIXED_DISCOVERY_TIMEOUT
#include "audio_discovery.h"
#endif
#ifndef WS63_AUDIO_DEVICE_SERVER_ADDRESS_BYTES
#define WS63_AUDIO_DEVICE_SERVER_ADDRESS_BYTES 2,0x63,0,0,0,WS63_AUDIO_CONTROL_NODE
#endif
_Static_assert(sizeof((uint8_t[]){WS63_AUDIO_DEVICE_SERVER_ADDRESS_BYTES})==6,"SLE local address is six bytes");
#ifdef WS63_AUDIO_DEVICE_CONNECT
static uint8_t pcm_peer[6]; /* published once from a fresh stopped-scan candidate */
#elif defined(WS63_AUDIO_DEVICE_SERVER_PEER_BYTES)
#ifndef WS63_AUDIO_DEVICE_SERVER
#error Explicit incoming peer address requires the known-peer server
#endif
static const uint8_t pcm_peer[]={WS63_AUDIO_DEVICE_SERVER_PEER_BYTES};
_Static_assert(sizeof(pcm_peer)==6, "SLE public peer address is six bytes");
#else
static const uint8_t pcm_peer[6]={2,0x63,0,0,0,3-WS63_AUDIO_CONTROL_NODE};
#endif
#endif
#ifdef WS63_AUDIO_SERVICE_CONFIG
#include "audio_service_session.h"
#endif
#ifdef WS63_AUDIO_SERVICE_PROPERTIES
#include "audio_service_properties.h"
/* Host-owned observation latch. Retirement is still revalidated on every
 * stage10 visit; a BUSY report batch must not print the same success again. */
static uint32_t cache_reported_generation;
#ifdef WS63_AUDIO_PEER_DISCOVERY
static uint32_t peer_ready_generation;
#endif
#endif
#ifdef WS63_AUDIO_DEVICE_DISCOVERY
#include "ws63_device_discovery.h"
#endif
#ifdef WS63_AUDIO_DEVICE_CONNECT
#if !defined(WS63_AUDIO_DEVICE_DISCOVERY) || !defined(WS63_AUDIO_PEER_DISCOVERY) || defined(WS63_AUDIO_PEER_SESSION) || WS63_AUDIO_CONTROL_NODE != 1
#error Candidate connection requires the single-attempt control-node1 client and real peer discovery, without PCM configuration
#endif
static struct {
    ws63_discovered_peer peer;
    uint64_t request_us,callback_us;
    uint32_t parameter_status,connect_status,callbacks;
    audio_result error;
    uint16_t parent;
    uint8_t phase,parent_seen,parent_reported,parent_down,requesting;
} device_connect;
#endif
#ifdef WS63_AUDIO_QUERY_MEDIA
#if !defined(WS63_AUDIO_VENDOR_INSTALL) || !defined(WS63_AUDIO_QUERY_NATIVE_OPEN) || \
    !defined(WS63_AUDIO_QUERY_NATIVE_AUTH) || !defined(WS63_AUDIO_QUERY_RESPONDER) || \
    !defined(WS63_AUDIO_PCM_SECURE) || WS63_AUDIO_CONTROL_NODE != 2 || WS63_AUDIO_PCM_CLIENT_RADIO_ROLE
#error Query media requires the protected 309 T vendor install profile
#endif
#endif
#ifdef WS63_AUDIO_DEVICE_SERVER
#if !defined(WS63_AUDIO_DEVICE_DISCOVERY) || !defined(WS63_AUDIO_PEER_DISCOVERY) || defined(WS63_AUDIO_DEVICE_CONNECT) || defined(WS63_AUDIO_PEER_SESSION) || WS63_AUDIO_CONTROL_NODE != 2
#error Standard known-peer query server requires node2 discovery/peer query, without PCM configuration
#endif
static struct {
    uint64_t callback_us,handoff_us;
    audio_result error;
    uint16_t parent;
    uint8_t phase,seen,down,reported;
} device_server;
/* Single-boot query server. The callback address is borrowed only for the
 * duration of the callback. Save the first rejected CONNECTED independently
 * of the admitted parent and its native SSAP watch. */
static struct {
    uint32_t generation,link_reason;
    uint16_t id;
    uint8_t address[6],type,present,matches,phase,watch,radio_checked,radio_admitted;
    uint8_t seen,reported;
    audio_result error;
} device_server_reject;
#endif
#ifdef WS63_AUDIO_SERVICE_DB
#include "audio_service_catalog.h"
static unsigned catalog_submitted;
#endif
#include "ws63_native_ssap.h"
#include "ws63_native_llcp.h"
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
#include "trng.h"
static struct {
    ws63_llcp_tx_token token;
    uint64_t deadline;
    uint32_t pid,crc_seed;
    uint8_t group,label,acked,released;
} vendor_b0_probe;
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
static struct {
    ws63_vendor_b2_tx tx;
    audio_result result;
    uint8_t acked,released,map_released;
} vendor_b2_probe;
#endif
#endif
#include "ws63_native_map.h"
#ifdef WS63_AUDIO_NATIVE_ACB_TIMEOUT
#include "ws63_native_acb_timeout.h"
#endif
#ifdef WS63_AUDIO_MAP_UPDATE
#include "ws63_native_hci.h"
static unsigned classification_done;
static const uint8_t classification_map[10]={0x00,0xff,0xbf,0xff,0xff,0xff,0xff,0xff,0xff,0x3f};
#endif
#include "audio_iob_syncword.h"
#ifdef WS63_AUDIO_IOB_ESTABLISH
#include "audio_iob_lifecycle.h"
#include "ws63_native_iob.h"
#endif
#include "sle_device_discovery.h"
#include "sle_connection_manager.h"
static const sle_addr_t control_local_address={.type=SLE_ADDRESS_TYPE_PUBLIC,
    .addr={WS63_AUDIO_DEVICE_SERVER_ADDRESS_BYTES}};
#include "audio_control_radio_role.h"
#include "sle_ssap_client.h"
#include "sle_ssap_server.h"
#include "sle_errcode.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <string.h>
#define STR_(v) #v
/* Initial public connection configuration; never overrides live Controller state. */
#ifndef WS63_AUDIO_PARENT_TIMEOUT_MS
#define WS63_AUDIO_PARENT_TIMEOUT_MS 5000
#endif
#if WS63_AUDIO_PARENT_TIMEOUT_MS != 5000 && WS63_AUDIO_PARENT_TIMEOUT_MS != 2000
#error Unsupported initial parent timeout experiment
#endif
#define PARENT_TIMEOUT_NATIVE (WS63_AUDIO_PARENT_TIMEOUT_MS / 10)
#ifndef WS63_AUDIO_INITIAL_PARENT_US
#define WS63_AUDIO_INITIAL_PARENT_US 10000
#endif
#if WS63_AUDIO_INITIAL_PARENT_US != 10000 && WS63_AUDIO_INITIAL_PARENT_US != 20000
#error Unsupported initial parent interval experiment
#endif
#if WS63_AUDIO_INITIAL_PARENT_US != 10000 && !defined(WS63_AUDIO_PCM_SESSION)
#error Initial parent update experiment requires the PCM session owner
#endif
#define PARENT_INITIAL_NATIVE (WS63_AUDIO_INITIAL_PARENT_US / AUDIO_WS63_SLOT_US)

#define STR(v) STR_(v)
const char ws63_audio_control_id[]="ws63-audio-control-node-" STR(WS63_AUDIO_CONTROL_NODE);
static struct {
    unsigned enable,found,seek_stopped,connected,info,server_info,discovery,services,down;
    errcode_t enable_status,info_status,discovery_status;
    uint16_t conn_id,mtu; sle_addr_t peer;
#ifdef WS63_FIXED_DISCOVERY_TIMEOUT
    uint8_t discovery_phase;
#endif
} mailbox;
#ifdef WS63_FIXED_DISCOVERY_TIMEOUT
_Static_assert(sizeof(mailbox)==60,"Discovery state must fit the existing mailbox");
#endif
static unsigned stage,method_done,method_ok,bound;
#ifdef WS63_AUDIO_PCM_SESSION
static unsigned reported_down;
#endif
#if !defined(WS63_AUDIO_IOB_ESTABLISH) && !defined(WS63_AUDIO_SERVICE_CHANNEL)
static unsigned iob_sent,iob_received,iob_acked,iob_rejected;
#endif
/* This pinned SDK exposes one SSAP client (ID1); the advertised register_client
 * declaration has no library implementation. Do not fake a registration API. */
static uint8_t client_id=1,server_id;
static uint16_t lcid;
static uint16_t native_acb=UINT16_MAX;
static uint8_t native_role;
static uint64_t deadline,not_before;
static uint32_t generation=1;
#ifdef WS63_AUDIO_SERVICE_PROPERTIES
static audio_result property_connection_error;
#endif
static uint32_t clock_sequence;
static unsigned clock_samples;
static ws63_iob_parent first_parent;
#ifdef WS63_AUDIO_PCM_SESSION
static uint64_t clock_observe_at,clock_observe_deadline;
static unsigned clock_observe_failed;
static unsigned clock_reported;
static audio_result clock_observe_error;
/* Fixed two-record, single Host-owner storage; never holds Controller pointers. */
typedef struct {
    ws63_iob_parent parent;
    audio_radio_instant target;
    uint32_t age_us;
    audio_result prior;
    ws63_radio_task_sample task_clock;
    audio_result task_clock_result;
} control_clock_record;
static control_clock_record clock_records[2];
static void pcm_clock_report(void);
#endif
static const uint8_t name[]={0x0b,9,'W','S','6','3','A','U','D','I','O'};
static uint64_t now(void) { return uapi_tcxo_get_us()/1000u; }
/* Diagnostic capture only: one initialization task before Host publication,
 * then the single Host owner. Two immutable generation records cover one fault
 * and recovery. Saturation never changes session state or overwrites evidence. */
#ifdef WS63_AUDIO_PCM_SESSION
/* First parent-entry prefix only. Clock reads happen in task context BEFORE
 * IRQ exclusion; ordinal serializes copies,not air time or exact event order.
 * No Controller pointers,allocation or printing on capture. */
enum { PE_REQUEST=1,PE_RETURN,PE_CONNECTION,PE_INFO,PE_FAILURE };
static struct {
    struct { uint64_t at;uint32_t generation,a,b,tid;uint16_t conn;uint8_t kind,stage,connected; } rows[8];
    uint32_t used,omitted,invalid,zero_clock,reported;
} parent_entry;
static void parent_entry_count(uint32_t *n) { if(*n!=UINT32_MAX)++*n; }
static void parent_entry_mark(unsigned kind,uint16_t conn,uint32_t a,uint32_t b)
{
    if(osal_in_interrupt()) {
        unsigned k=osal_irq_lock();parent_entry_count(&parent_entry.invalid);osal_irq_restore(k);return;
    }
    uint64_t at=uapi_tcxo_get_us();long tid=osal_get_current_tid();
    unsigned k=osal_irq_lock();
    if(!parent_entry.reported) {
        if(!at)parent_entry_count(&parent_entry.zero_clock);
        if(parent_entry.used<8) {
            unsigned i=parent_entry.used++;
            parent_entry.rows[i].at=at;parent_entry.rows[i].generation=generation;
            parent_entry.rows[i].a=a;parent_entry.rows[i].b=b;parent_entry.rows[i].tid=(uint32_t)tid;
            parent_entry.rows[i].conn=conn;parent_entry.rows[i].kind=(uint8_t)kind;
            parent_entry.rows[i].stage=(uint8_t)stage;parent_entry.rows[i].connected=(uint8_t)mailbox.connected;
        } else parent_entry_count(&parent_entry.omitted);
    }
    osal_irq_restore(k);
}
static __attribute__((noinline,cold)) void parent_entry_report(void)
{
    if(osal_in_interrupt())return;
    unsigned k=osal_irq_lock();
    if(parent_entry.reported){osal_irq_restore(k);return;}
    parent_entry.reported=1;osal_irq_restore(k); /* immutable prefix after actual control retirement */
#ifdef WS63_AUDIO_NATIVE_ACB_TIMEOUT
    ws63_acb_timeout_report();
#endif
    osal_printk("[AUDIOCTRL] PARENT_ENTRY_SCOPE version=1 generation=%u capacity=8 used=%u omitted=%u invalid=%u zero_clock=%u scope=first-retired-prefix irq=0\r\n",
        generation,parent_entry.used,parent_entry.omitted,parent_entry.invalid,parent_entry.zero_clock);
    for(unsigned i=0;i<parent_entry.used;i++)
        osal_printk("[AUDIOCTRL] PARENT_ENTRY version=1 index=%u generation=%u kind=%u stage=%u conn=%u connected=%u a=%u b=%u capture_us=%llu tid=%u irq=0\r\n",
            i,parent_entry.rows[i].generation,parent_entry.rows[i].kind,parent_entry.rows[i].stage,
            parent_entry.rows[i].conn,parent_entry.rows[i].connected,parent_entry.rows[i].a,parent_entry.rows[i].b,
            (unsigned long long)parent_entry.rows[i].at,parent_entry.rows[i].tid);
}
enum { CT_INIT_ENTER,CT_INIT_RETURN,CT_FIRST_POLL,CT_READY,CT_PARENT,
       CT_BOUND,CT_COMMISSION,CT_RX,CT_FAULT,CT_MEDIA_QUIET,CT_CONTROL_QUIET,
       CT_REARMED,CT_RETRY,CT_NORMAL_QUIET,CT_COUNT };
static struct {
    struct { uint64_t at[CT_COUNT];uint32_t generation,seen; } records[2];
    uint32_t used,dropped_generation,dropped,invalid,reported;
} control_timing;
static void control_timing_mark(unsigned point)
{
    if(osal_in_interrupt() || point>=CT_COUNT) {
        if(control_timing.invalid!=UINT32_MAX)++control_timing.invalid;
        return;
    }
    if(control_timing.reported)return;
    unsigned slot=0;
    for(;slot<control_timing.used;slot++)
        if(control_timing.records[slot].generation==generation)break;
    if(slot==control_timing.used) {
        if(slot==2) {
            if(control_timing.dropped_generation!=generation) {
                control_timing.dropped_generation=generation;
                if(control_timing.dropped!=UINT32_MAX)++control_timing.dropped;
            }
            return;
        }
        control_timing.records[slot].generation=generation;++control_timing.used;
    }
    if(control_timing.records[slot].seen&(1u<<point))return;
    control_timing.records[slot].at[point]=uapi_tcxo_get_us();
    control_timing.records[slot].seen|=1u<<point;
}
static void control_timing_report(void)
{
    if(control_timing.reported || osal_in_interrupt() ||
       audio_service_session_media_quiescent(generation)!=AUDIO_OK)return;
    control_timing.reported=1;
    parent_entry_report();
    osal_printk("[AUDIOCTRL] TIMING_SCOPE records=%u dropped=%u invalid=%u scope=local-observation-not-peer-ready irq=0\r\n",
        control_timing.used,control_timing.dropped,control_timing.invalid);
    for(unsigned i=0;i<control_timing.used;i++)
        for(unsigned j=0;j<CT_COUNT;j++)if(control_timing.records[i].seen&(1u<<j))
            osal_printk("[AUDIOCTRL] TIMING generation=%u point=%u capture_us=%llu irq=0\r\n",
                control_timing.records[i].generation,j,(unsigned long long)control_timing.records[i].at[j]);
}
#define CONTROL_TIME(point) control_timing_mark(CT_##point)
#else
#define CONTROL_TIME(point) ((void)0)
#endif
#ifdef WS63_AUDIO_PCM_SESSION
static void fault_pool_observation(unsigned final);
#ifdef WS63_FIXED_DISCOVERY_TIMEOUT
enum { FIXED_NEW,FIXED_STARTING,FIXED_ACTIVE,FIXED_DISARMED,
       FIXED_STOP,FIXED_WAIT_STOP,FIXED_REMOVE,FIXED_WAIT_REMOVE,FIXED_DRAIN,
       FIXED_RETIRING,FIXED_CONFLICT,FIXED_FAILED,FIXED_DONE,FIXED_BLOCKED };
/* Called with interrupts locked. A late or foreign connection disarms this
 * path even if it would be filtered out of the application's mailbox. */
static void fixed_discovery_disarm(void)
{
    uint8_t phase=mailbox.discovery_phase;
    if(phase==FIXED_RETIRING || phase==FIXED_CONFLICT)mailbox.discovery_phase=FIXED_CONFLICT;
    else if(phase>=FIXED_STOP && phase<=FIXED_DRAIN)mailbox.discovery_phase=FIXED_FAILED;
    else if(phase<FIXED_STOP)mailbox.discovery_phase=FIXED_DISARMED;
}
static int fixed_unused(void)
{
    return generation==1 && pcm_watch && !pcm_attached && !bound && !attempt_acquired &&
        !mailbox.connected && !mailbox.down && native_acb==UINT16_MAX && !fault_control_retired &&
        parent_auth.state==WS63_AUTH_IDLE && parent_unpair.state==2 && !parent_unpair.fault &&
        !parent_unpair.foreign && property_connection_error==AUDIO_OK;
}
/* Recheck after property retirement. The SSAP watch release checks ownership,
 * pending loans and transport absence and only clears the local watch. */
static audio_result fixed_watch_retire(void)
{
    unsigned key=osal_irq_lock();
    if(mailbox.discovery_phase!=FIXED_RETIRING && mailbox.discovery_phase!=FIXED_CONFLICT) {
        osal_irq_restore(key);
        return ws63_native_ssap_watch_retire(pcm_peer,generation);
    }
    audio_result r=mailbox.discovery_phase==FIXED_RETIRING && fixed_unused()?
        ws63_native_connection_quiescent():AUDIO_E_STATE;
    if(r==AUDIO_OK)r=ws63_native_ssap_watch_retire(pcm_peer,generation);
    osal_irq_restore(key);
    return r;
}
#endif
#ifdef WS63_AUDIO_DEVICE_SERVER
static audio_result device_server_unused_watch_ready(void);
#endif
/* Linked audits require this exact owner and its direct native calls. */
#if defined(__GNUC__) && !defined(__clang__)
__attribute__((noinline,noclone))
#else
__attribute__((noinline))
#endif
static audio_result retire_pcm_watch(unsigned unused_server)
{
    if(!pcm_watch)return AUDIO_OK;
    audio_result r=ws63_native_connection_quiescent();
    if(r!=AUDIO_OK)return r;
    r=ws63_native_hci_owner_quiescent();
    if(r!=AUDIO_OK)return r;
    r=(attempt_acquired&ACQUIRED_LLCP)?ws63_native_hci_rx_quiescent(native_acb):ws63_native_hci_rx_all_quiescent();
    if(r!=AUDIO_OK)return r;
#ifdef WS63_AUDIO_DEVICE_SERVER
    /* Property retirement can race a real connection. Recheck before
     * dropping the prebind, in the same critical section as the release. */
    unsigned key=0;
    if(unused_server) {
        key=osal_irq_lock();
        r=device_server_unused_watch_ready();
        if(r==AUDIO_OK)r=ws63_native_ssap_watch_status(pcm_peer,generation);
        if(r==AUDIO_OK)r=ws63_native_connection_quiescent();
        if(r==AUDIO_OK)r=ws63_native_hci_owner_quiescent();
        if(r==AUDIO_OK)r=ws63_native_llcp_peer_quiescent(pcm_peer,generation);
    }
#else
    (void)unused_server;
#endif
#ifdef WS63_FIXED_DISCOVERY_TIMEOUT
    if(stage==99)r=fixed_watch_retire();
    else
#endif
        if(r==AUDIO_OK)r=ws63_native_ssap_watch_retire(pcm_peer,generation);
    if(r==AUDIO_OK)pcm_watch=0;
#ifdef WS63_AUDIO_DEVICE_SERVER
    if(unused_server)osal_irq_restore(key);
#endif
    if(r==AUDIO_OK) {
        /* One owning Host report, no large shared-stack snapshot. Lifetime
         * native pre-bind counts; not per-packet delivery or recovery success. */
        static ws63_native_ssap_stats s;ws63_native_ssap_get_stats(&s);
        osal_printk("[AUDIOCTRL] PREBIND_RETIRED generation=%u queued=%u delivered=%u discarded=%u scope=lifetime irq=0\r\n",
            generation,s.prebind_queued,s.prebind_delivered,s.prebind_discarded);
        osal_printk("[AUDIOCTRL] TM_RETIRED generation=%u queued=%u delivered=%u discarded=%u cancelled=%u rejected=%u scope=lifetime irq=0\r\n",
            generation,s.tm_queued,s.tm_delivered,s.tm_discarded,s.tm_cancelled,s.tm_rejected);
        osal_printk("[AUDIOCTRL] TM_HANDOFF_RETIRED version=2 generation=%u performed=%u rejected=%u high_per_binding=%u indication_full=%u tm_full=%u core_full=%u scope=same-slot-two-stage-not-media irq=0\r\n",
            generation,s.tm_handoffs,s.tm_handoff_rejected,s.native_pending_high,s.indication_slot_full,s.tm_slot_full,s.core_rx_full);
        static ws63_native_connection_stats c;ws63_native_connection_get_stats(&c);
        osal_printk("[AUDIOCTRL] CONNECTION_RETIRED submitted=%u completed=%u rejected=%u pending=%u high=%u faults=%u producer=%ld consumer=%ld scope=connection-state-only irq=0\r\n",
            c.submitted,c.completed,c.rejected,c.pending,c.high,c.faults,c.producer_tid,c.consumer_tid);
        ws63_native_service_notifications_get_stats(&c);
        osal_printk("[AUDIOCTRL] SERVICE_NOTIFICATIONS_RETIRED submitted=%u completed=%u rejected=%u pending=%u high=%u faults=%u producer=%ld consumer=%ld scope=ssap-callbacks irq=0\r\n",
            c.submitted,c.completed,c.rejected,c.pending,c.high,c.faults,c.producer_tid,c.consumer_tid);
        ws63_native_security_notifications_get_stats(&c);
        osal_printk("[AUDIOCTRL] SECURITY_NOTIFICATIONS_RETIRED submitted=%u completed=%u rejected=%u pending=%u high=%u faults=%u producer=%ld consumer=%ld scope=auth-encryption-callbacks irq=0\r\n",
            c.submitted,c.completed,c.rejected,c.pending,c.high,c.faults,c.producer_tid,c.consumer_tid);
        ws63_native_parameter_notifications_get_stats(&c);
        osal_printk("[AUDIOCTRL] PARAMETER_NOTIFICATIONS_RETIRED submitted=%u completed=%u rejected=%u pending=%u high=%u faults=%u producer=%ld consumer=%ld scope=parameter-callbacks irq=0\r\n",
            c.submitted,c.completed,c.rejected,c.pending,c.high,c.faults,c.producer_tid,c.consumer_tid);
        static ws63_native_hci_rx_stats h;ws63_native_hci_rx_get_stats(&h);
        osal_printk("[AUDIOCTRL] HCI_QUEUE_RETIRED generation=%u acb=%u queued=%u executed=%u discarded=%u cancelled=%u rejected=%u pending=%u invalid=%u context_errors=%u producer=%ld consumer=%ld scope=global-queues irq=0\r\n",
            generation,native_acb,h.queued,h.executed,h.discarded,h.cancelled,h.rejected,h.pending,h.invalid,h.context_errors,h.producer_tid,h.consumer_tid);
        osal_printk("[AUDIOCTRL] HCI_FRAGMENT_RETIRED removes=%u nonempty=%u cleared=%u faults=%u tid=%ld scope=single-link-removal irq=0\r\n",
            h.link_removes,h.fragment_links,h.fragment_cleared,h.fragment_faults,h.remove_tid);
        ws63_native_parameter_queue_get_stats(&h);
        osal_printk("[AUDIOCTRL] PARAMETER_QUEUE_RETIRED queued=%u executed=%u discarded=%u cancelled=%u rejected=%u pending=%u high=%u invalid=%u context_errors=%u scope=host-request-only irq=0\r\n",
            h.queued,h.executed,h.discarded,h.cancelled,h.rejected,h.pending,h.high,h.invalid,h.context_errors);
        static ws63_native_hci_owner_stats commands;ws63_native_hci_owner_get_stats(&commands);
#ifdef WS63_AUDIO_PARENT_AUTH
        osal_printk("[AUDIOCTRL] HCI_COMMANDS_RETIRED submitted=%u retired=%u removed=%u cleared=%u pending=%u high=%u faults=%u owner=%ld scope=selected-command-nodes-v3 irq=0\r\n",
#else
        osal_printk("[AUDIOCTRL] HCI_COMMANDS_RETIRED submitted=%u retired=%u removed=%u cleared=%u pending=%u high=%u faults=%u owner=%ld scope=parameter-classification-nodes irq=0\r\n",
#endif
            commands.submitted,commands.retired,commands.removed,commands.cleared,commands.pending,commands.high,commands.faults,commands.owner_tid);
        static ws63_native_hci_timer_stats timers;ws63_native_hci_timer_get_stats(&timers);
        osal_printk("[AUDIOCTRL] HCI_TIMERS_RETIRED created=%u create_failed=%u queued=%u executed=%u cancelled=%u deleted=%u stale=%u failures=%u pending=%u high=%u owner=%ld scope=selected-command-timers irq=0\r\n",
            timers.created,timers.create_failed,timers.queued,timers.executed,timers.cancelled,timers.deleted,
            timers.stale,timers.failures,timers.pending,timers.high,timers.owner_tid);
#ifdef WS63_AUDIO_PARENT_AUTH
        osal_printk("[AUDIOCTRL] SECURITY_HCI_RETIRED version=2 generation=%u classes=%u command_pending=%u timer_pending=%u command_faults=%u timer_faults=%u scope=boot-security-classes-not-controller-fence irq=0\r\n",
            generation,WS63_HCI_SECURITY_COUNT,
            commands.pending,timers.pending,commands.faults,timers.failures);
        for(unsigned i=0;i<WS63_HCI_SECURITY_COUNT;++i)
            osal_printk("[AUDIOCTRL] SECURITY_HCI_CLASS version=2 generation=%u class=%u raw=%u opcode=%u submitted=%u retired=%u started=%u create_failed=%u finished=%u timeout=%u irq=0\r\n",
                generation,i,ws63_hci_security_raw(i),(unsigned)ws63_hci_security_opcode(i),
                commands.security[i].submitted,commands.security[i].retired,timers.security[i].started,
                timers.security[i].create_failed,timers.security[i].finished,timers.security[i].timeout);
#endif
#ifdef WS63_AUDIO_HCI_FRAGMENT_PROBE
        r=ws63_native_hci_fragment_probe_report();
#endif
    }
    return r;
}
#endif
#if defined(WS63_AUDIO_PCM_SESSION) && defined(WS63_AUDIO_SERVICE_CHANNEL)
#ifdef WS63_AUDIO_QUERY_NATIVE_OPEN
static void log_hex(char *out,const uint8_t *bytes,unsigned length);
#ifdef WS63_AUDIO_QUERY_VENDOR_CONTEXT
static __attribute__((noinline)) void query_vendor_map_report(const ws63_vendor_context_report *c)
{
    ws63_vendor_map_rx m;
    if(!c->retired || ws63_native_llcp_vendor_map_rx(c->acb,c->generation,&m)!=AUDIO_OK)return;
    osal_printk("[AUDIOCTRL] QUERY_VENDOR_MAP_SCOPE version=1 generation=%u acb=%u group=%u label=%u entries=%u stale=%u short=%u outside=%u unprotected=%u protected=%u delegated=%u armed=%u after_b2=%u overflow=%u irq=0\r\n",
        m.generation,m.acb,c->group,c->label,m.entries,m.stale,m.short_rx,m.outside,m.unprotected,
        m.protected_rx,m.delegated,m.armed,m.after_b2,m.overflow);
    osal_printk("[AUDIOCTRL] QUERY_VENDOR_MAP_RX version=1 generation=%u acb=%u op13=%u ref13=%u bad13=%u op209=%u ref209=%u len209=%u not35=%u decl209=%u not32=%u r03_13=%u r0c_13=%u r03_209=%u r0c_209=%u r03_203=%u r0c_203=%u bad_reply=%u irq=0\r\n",
        m.generation,m.acb,m.op13,m.ref13,m.bad13,m.op209,m.ref209,m.len209,m.not35,m.decl209,m.not32,
        m.r03_13,m.r0c_13,m.r03_209,m.r0c_209,m.r03_203,m.r0c_203,m.bad_reply);
#ifdef WS63_AUDIO_VENDOR_B2_MAP
    osal_printk("[AUDIOCTRL] VENDOR_B2_FENCE version=1 generation=%u acb=%u child=%u group=%u label=%u checks=%u updates=%u overflow=%u irq=0\r\n",
        m.generation,m.acb,c->epoch,c->group,c->label,m.group_checks,m.group_updates,m.overflow);
#endif
}
#endif

static void query_open_ingress_report(void)
{
    static ws63_open_rx_trace trace;
    static ws63_feature_rx_trace features;
    static ws63_vendor_open_rx_trace vendor;
    if(ws63_native_llcp_open_rx_trace(&trace)!=AUDIO_OK)return;
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
    osal_printk("[AUDIOCTRL] QUERY_VENDOR_B0_TX version=1 generation=%u acb=%u serial=%u group=%u label=%u pid=%06x crc_seed=%08x native_ack=%u lease_released=%u irq=0\r\n",
        vendor_b0_probe.token.generation,native_acb,vendor_b0_probe.token.serial,vendor_b0_probe.group,
        vendor_b0_probe.label,vendor_b0_probe.pid,vendor_b0_probe.crc_seed,vendor_b0_probe.acked,vendor_b0_probe.released);
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
    const ws63_vendor_b2_tx *b2=&vendor_b2_probe.tx;
    char bytes[2*WS63_VENDOR_B2_BYTES+1];
    log_hex(bytes,b2->packet,sizeof(b2->packet));
    osal_printk("[AUDIOCTRL] QUERY_VENDOR_B2_TX version=1 generation=%u acb=%u precursor=%u serial=%u reference=%u map_revision=%u end_tick=%u native_ack=%u lease_released=%u map_released=%u result=%d pdu=%s irq=0\r\n",
        generation,native_acb,vendor_b0_probe.token.serial,b2->token.serial,b2->reference,
        b2->map_revision,b2->end_tick,vendor_b2_probe.acked,vendor_b2_probe.released,
        vendor_b2_probe.map_released,vendor_b2_probe.result,bytes);
#endif
#endif
    osal_printk("[AUDIOCTRL] QUERY_OPEN_RX_SCOPE version=1 generation=%u acb=%u count=%u overflow=%u scope=controller-llcp-entry irq=0\r\n",
        generation,native_acb,trace.count,trace.overflow);
    for(unsigned i=0;i<trace.count;++i) {
        const ws63_open_rx_header *h=&trace.entry[i];
        osal_printk("[AUDIOCTRL] QUERY_OPEN_RX_HEADER version=1 generation=%u acb=%u opcode=%04x length=%u declared=%u expected=%u decision=%u irq=0\r\n",
            h->generation,h->acb,h->opcode,h->length,h->declared,h->expected,h->decision);
    }
    if(ws63_native_llcp_vendor_open_rx_trace(&vendor)==AUDIO_OK) {
        osal_printk("[AUDIOCTRL] QUERY_VENDOR_OPEN_RX_SCOPE version=2 generation=%u acb=%u count=%u ignored=%u overflow=%u scope=protected-parent-controller-entry irq=0\r\n",
            generation,native_acb,vendor.count,vendor.ignored,vendor.overflow);
        for(unsigned i=0;i<vendor.count;++i) {
            const ws63_vendor_open_rx_record *packet=&vendor.entry[i];
            char peer[13],bytes[2*WS63_VENDOR_OPEN_RX_MAX+1];
            log_hex(peer,packet->peer,sizeof(packet->peer));log_hex(bytes,packet->packet,packet->length);
            osal_printk("[AUDIOCTRL] QUERY_VENDOR_OPEN_RX version=2 index=%u generation=%u acb=%u role=%u peer_type=%u peer=%s reference=%u protection=%u opcode=%04x related=%04x length=%u pdu=%s irq=0\r\n",
                i,packet->generation,packet->acb,packet->role,packet->peer_type,peer,packet->reference,
                packet->protection,packet->opcode,packet->related,packet->length,bytes);
        }
    }
#ifdef WS63_AUDIO_QUERY_VENDOR_CONTEXT
    ws63_vendor_context_report context;
    if(ws63_native_llcp_vendor_context(native_acb,generation,&context)==AUDIO_OK) {
        osal_printk("[AUDIOCTRL] QUERY_VENDOR_CONTEXT version=1 generation=%u acb=%u group=%u label=%u precursor=%u proposal=%u member=%u instant=%u ticks=%u sdu_g=%u sdu_t=%u rejected=%u duplicates=%u error=%d retired=%u irq=0\r\n",
            context.generation,context.acb,context.group,context.label,context.precursor,context.proposal,context.member,
            context.instant,context.group_ticks,context.sdu_g,context.sdu_t,context.rejected,context.duplicates,
            context.last_error,context.retired);
        query_vendor_map_report(&context);
        if(context.proposal && context.retired) {
            const ws63_vendor_radio_report *r=&context.radio;
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
            osal_printk("[AUDIOCTRL] QUERY_VENDOR_INGRESS version=1 generation=%u acb=%u group=%u label=%u slot=%u instant=%u queued_us=%llu taken_us=%llu queued_ref=%u taken_ref=%u valid=%u irq=0\r\n",
                context.generation,context.acb,context.group,context.label,context.member,context.instant,
                (unsigned long long)context.b2_queued_us,(unsigned long long)context.b2_taken_us,
                context.b2_queued_ref,context.b2_taken_ref,
                (unsigned)(context.b2_queued_us && context.b2_taken_us>=context.b2_queued_us));
#endif
#ifdef WS63_AUDIO_VENDOR_INSTALL
            osal_printk("[AUDIOCTRL] QUERY_VENDOR_PLAN version=1 generation=%u acb=%u epoch=%u pid=%06x instant=%u parent_crc=%06x first_checks=%u last_check=%d irq=0\r\n",
                context.generation,context.acb,context.epoch,r->shared_pid,context.instant,
                context.live_crc,context.first_checks,context.last_check);
            audio_service_session_vendor_retired_report(context.generation,context.epoch);
#endif
            char peer_map[21],parent_sed[21];
            log_hex(peer_map,r->peer_map,sizeof(r->peer_map));
            log_hex(parent_sed,r->parent_sed_map,sizeof(r->parent_sed_map));
            osal_printk("[AUDIOCTRL] QUERY_VENDOR_RADIO version=3 generation=%u acb=%u pid=%06x period_g=%u period_t=%u pdu_g=%u pdu_t=%u slot_g=%u slot_t=%u frame=%u bw=%u pilot=%u stage=%u result=%d irq=0\r\n",
                context.generation,context.acb,r->shared_pid,r->period_us[0],r->period_us[1],
                r->pdu_bytes[0],r->pdu_bytes[1],r->slot_ticks[0],r->slot_ticks[1],
                r->frame,r->bandwidth,r->pilot,r->stage,r->result);
            osal_printk("[AUDIOCTRL] QUERY_VENDOR_RADIO_CRC version=1 generation=%u acb=%u type=%u raw_g=%08x raw_t=%08x initial=%06x irq=0\r\n",
                context.generation,context.acb,r->crc_type,r->crc_raw[0],r->crc_raw[1],r->crc_initial);
            osal_printk("[AUDIOCTRL] QUERY_VENDOR_RADIO_MAP version=1 generation=%u acb=%u local_begin=%u phase_us=%u ref=%u reservation=%u revision=%u effective=%u peer=%s parent_sed=%s irq=0\r\n",
                context.generation,context.acb,r->local_begin,r->phase_us,r->reference_sequence,
                r->reservation_ticks,r->map_revision,r->map_instant,peer_map,parent_sed);
        }
    }
#endif
    if(ws63_native_llcp_feature_rx_trace(&features)!=AUDIO_OK)return;
    osal_printk("[AUDIOCTRL] QUERY_FEATURE_RX_SCOPE version=1 generation=%u acb=%u count=%u overflow=%u irq=0\r\n",
        generation,native_acb,features.count,features.overflow);
    for(unsigned i=0;i<features.count;++i) {
        const ws63_feature_rx_record *f=&features.entry[i];
        char address[13],payload[21];
        log_hex(address,f->peer,sizeof(f->peer));
        log_hex(payload,f->features,sizeof(f->features));
        osal_printk("[AUDIOCTRL] QUERY_FEATURE_RX version=1 generation=%u acb=%u role=%u opcode=%04x peer_type=%u peer=%s features=%s irq=0\r\n",
            f->generation,f->acb,f->role,f->opcode,f->peer_type,address,payload);
    }
}
#endif
static void retire_prehost_control_mode(uint16_t conn,unsigned unused_server)
{
    if(fault_control_retired || pcm_attached || !pcm_watch)return;
    /* A prior parent requires actual DISCONNECTED. For a never-connected
     * watch the caller must first confirm radio retirement. Drain pending
     * native notifications before touching either owner's resources. */
    audio_result r=ws63_native_connection_quiescent();if(r!=AUDIO_OK)return;
    if(attempt_acquired&ACQUIRED_SESSION) {
        r=audio_service_session_retire_prehost(lcid,generation);if(r!=AUDIO_OK)return;
    }
    if(attempt_acquired&ACQUIRED_SSAP) {
        r=ws63_native_ssap_quiescent(lcid,generation);if(r!=AUDIO_OK)return;
    }
    if(attempt_acquired&ACQUIRED_LLCP) {
        r=ws63_native_llcp_quiescent(native_acb,generation);
        if(r==AUDIO_E_BUSY) {
            r=ws63_native_llcp_close(native_acb);
            if(r!=AUDIO_OK && r!=AUDIO_E_STATE)return;
            r=ws63_native_llcp_quiescent(native_acb,generation);
        }
        if(r!=AUDIO_OK)return;
    }
    /* No handle lookup with an unassigned ACB: actual native peer absence plus
     * the conservative global HCI fence covers early pre-LLCP failures. */
    r=ws63_native_llcp_peer_quiescent(pcm_peer,generation);if(r!=AUDIO_OK)return;
    if(attempt_acquired&ACQUIRED_SESSION) {
        r=audio_service_session_parent_retire(generation);if(r!=AUDIO_OK)return;
    }
    if(attempt_acquired&ACQUIRED_CATALOG) {
        r=audio_service_catalog_retire(lcid,generation);if(r!=AUDIO_OK)return;
    }
    r=(attempt_acquired&ACQUIRED_PROPERTIES)?audio_service_properties_retire(conn,lcid,generation):
        audio_service_properties_retire_unbound(conn,generation,pcm_peer);
    if(r!=AUDIO_OK)return;
    r=retire_pcm_watch(unused_server);if(r!=AUDIO_OK)return;
    fault_control_retired=1;
#ifdef WS63_AUDIO_QUERY_NATIVE_OPEN
    query_open_ingress_report();
#endif
    parent_entry_report();
    osal_printk("[AUDIOCTRL] PARTIAL_CONTROL_RETIRED generation=%u conn=%u acquired=%u pcm_attached=0 irq=0\r\n",
        generation,conn,attempt_acquired);
#ifdef WS63_AUDIO_PCM_RECOVERY
    if(reconnect.phase==AUDIO_RECONNECT_DRAIN) {
        r=audio_reconnect_retired(&reconnect,now());
        osal_printk("[AUDIOCTRL] RECOVERY_RETIRED generation=%u result=%d attempt=%u due_ms=%llu irq=0\r\n",
            generation,r,reconnect.attempts,(unsigned long long)reconnect.deadline_ms);
    }
#endif
}
static void retire_prehost_control(uint16_t conn)
{
    retire_prehost_control_mode(conn,0);
}
#ifndef WS63_AUDIO_PCM_RECOVERY
static __attribute__((noinline)) void fault_endpoint_parked_report(void)
{
    osal_printk("[AUDIOCTRL] FAULT_ENDPOINT_PARKED generation=%u reconnect=not_started irq=0\r\n",generation);
#ifdef WS63_AUDIO_QUERY_MEDIA
    /* Attached faults bypass both the pre-host and normal LLCP reports.
     * Drain the retained trace once, after the guarded rearm, never on BUSY. */
    query_open_ingress_report();
#endif
}
#endif
static void retire_failed_control(uint16_t conn)
{
    if(!pcm_attached) { retire_prehost_control(conn);return; }
    if(!bound)return;
    if(!fault_control_retired) {
        /* Host polling above continues media completions/close. Do not drop LLCP
         * ownership while an IOB constructor, descriptor or callback still needs it. */
        audio_result r=audio_service_session_media_quiescent(generation);
        if(r!=AUDIO_OK)return;
        CONTROL_TIME(MEDIA_QUIET);
        r=ws63_native_ssap_quiescent(lcid,generation);if(r!=AUDIO_OK)return;
        r=ws63_native_llcp_quiescent(native_acb,generation);
        if(r==AUDIO_E_BUSY) {
            r=ws63_native_llcp_close(native_acb);
            if(r!=AUDIO_OK && r!=AUDIO_E_STATE)return;
            r=ws63_native_llcp_quiescent(native_acb,generation);
        }
        if(r!=AUDIO_OK)return;
        r=audio_service_session_quiescent(generation);if(r!=AUDIO_OK)return;
        r=audio_service_catalog_retire(lcid,generation);if(r!=AUDIO_OK)return;
        r=audio_service_properties_retire(conn,lcid,generation);if(r!=AUDIO_OK)return;
        r=retire_pcm_watch(0);if(r!=AUDIO_OK)return;
        CONTROL_TIME(CONTROL_QUIET);
        pcm_clock_report(); /* media and protocol owners above are actually quiet */
        fault_control_retired=1;
        osal_printk("[AUDIOCTRL] FAULT_CONTROL_RETIRED generation=%u conn=%u lcid=%u local_db=retained state=faulted irq=0\r\n",generation,conn,lcid);
    }
    /* Retry BUSY while completions drain. The endpoint preserves failure
     * evidence, cancels its timer and calls the guarded real core/backend rearm.
     * It stays parked; a future connection manager must attach a new parent. */
    fault_pool_observation(1); /* bounded snapshot before clearing fault identity */
    audio_result rearmed=audio_pcm_endpoint_rearm(generation);
    if(rearmed==AUDIO_OK) {
        CONTROL_TIME(REARMED);
        pcm_attached=0;
#ifdef WS63_AUDIO_PCM_RECOVERY
        endpoint_parked=1;
        audio_result scheduled=audio_reconnect_retired(&reconnect,now());
        osal_printk("[AUDIOCTRL] RECOVERY_RETIRED generation=%u result=%d attempt=%u due_ms=%llu irq=0\r\n",
            generation,scheduled,reconnect.attempts,(unsigned long long)reconnect.deadline_ms);
#else
        fault_endpoint_parked_report();
#endif
    }
}
#endif
#ifdef WS63_AUDIO_PCM_SESSION
static void fault_pool_observation(unsigned final)
{
    /* One Host task; no callbacks in these snapshot APIs. Bounded static
     * storage avoids putting statistics on the shared task stack again. */
    static audio_stats public_stats;
    static ws63_native_stats native_stats;
    static ws63_native_tx_stats tx_stats;
    static ws63_native_deadline_stats timer_stats;
    static ws63_native_work_stats work_stats;
    static uint64_t origin;
    static unsigned sample;
    static uint32_t final_generation;
    if(audio_pcm_endpoint_fault_snapshot(&public_stats)!=AUDIO_OK) { sample=0;origin=0;return; }
    uint64_t t=now();
    if(final) {
        if(final_generation==generation)return;
    } else if(sample>=3 || (sample && t-origin<(sample==1?2000u:5000u)))return;
    if(!sample)origin=t;
    ws63_native_iob_stats(&native_stats);ws63_native_tx_stats_get(&tx_stats);
    ws63_native_deadline_get_stats(&timer_stats);ws63_native_work_get_stats(&work_stats);
    if(final) {
        /* Fast safe retirement can finish before the2s periodic snapshot.
         * Observe it separately; do not rewrite the earlier nonzero samples or
         * let this logging gate authorize rearm. Existing fences still decide.
         * Retry silently while busy; at most one quiet record per parent. */
        if(public_stats.tx_used || public_stats.rx_used || public_stats.credits!=2 ||
           native_stats.used || tx_stats.reserved_txpd || tx_stats.reserved_buffers ||
           tx_stats.queued || tx_stats.inflight || tx_stats.completed)return;
        final_generation=generation;
        osal_printk("[AUDIOPCM] REARM_POOLS parent=%u tx_used=%u rx_used=%u credits=%u native_rx=%u txpd=%u buffers=%u queued=%u inflight=%u completed=%u irq=0\r\n",
            generation,public_stats.tx_used,public_stats.rx_used,public_stats.credits,native_stats.used,
            tx_stats.reserved_txpd,tx_stats.reserved_buffers,tx_stats.queued,tx_stats.inflight,tx_stats.completed);
        return;
    }
    osal_printk("[AUDIOPCM] FAULT_POOLS sample=%u elapsed_ms=%u tx_used=%u rx_used=%u credits=%u rx_cancelled=%u native_rx=%u txpd=%u buffers=%u queued=%u inflight=%u completed=%u irq=0\r\n",
        sample,(unsigned)(t-origin),public_stats.tx_used,public_stats.rx_used,public_stats.credits,
        (unsigned)public_stats.rx_cancelled,native_stats.used,tx_stats.reserved_txpd,tx_stats.reserved_buffers,
        tx_stats.queued,tx_stats.inflight,tx_stats.completed);
    /* The failed control stage bypasses endpoint report(). Observe timer
     * retirement here as well; these three records never drive cleanup. */
    osal_printk("[AUDIOPCM] FAULT_DEADLINE sample=%u elapsed_ms=%u arms=%u fired=%u cancelled=%u stale=%u errors=%u early=%u allocated=%u active=%u armed=%u generation=%u late_max_us=%llu deadline_signals=%u irq=0\r\n",
        sample,(unsigned)(t-origin),timer_stats.arms,timer_stats.fired,timer_stats.cancelled,
        timer_stats.stale,timer_stats.errors,timer_stats.early,timer_stats.allocated,
        timer_stats.active,timer_stats.armed,timer_stats.generation,
        (unsigned long long)timer_stats.late_max_us,work_stats.deadline_signals);
    ++sample;
}
#endif
static void fail(const char *where,unsigned code)
{
#ifdef WS63_AUDIO_PARENT_AUTH
    if(parent_auth.state!=WS63_AUTH_IDLE)(void)ws63_parent_auth_cancel(&parent_auth);
#endif
#ifdef WS63_AUDIO_PCM_RECOVERY
    audio_reconnect_failure(&reconnect,now());
#endif
#ifdef WS63_AUDIO_PCM_SESSION
    if(stage!=99)(void)ws63_host_stack_checkpoint(7,0);
#endif
    CONTROL_TIME(FAULT);
#ifdef WS63_AUDIO_PCM_SESSION
    audio_service_session_parent_cancel();
#endif
    osal_printk("[AUDIOCTRL] FAIL where=%s code=0x%x stage=%u\r\n",where,code,stage); stage=99;
#ifdef WS63_AUDIO_IOB_ESTABLISH
    audio_iob_lifecycle_abort();
#endif
#ifndef WS63_AUDIO_PCM_RECOVERY
    unsigned k=osal_irq_lock(); unsigned connected=mailbox.connected; sle_addr_t peer=mailbox.peer; osal_irq_restore(k);
    if(connected) osal_printk("[AUDIOCTRL] FAIL_CLEANUP request=0x%x\r\n",sle_disconnect_remote_device(&peer));
#endif
}
#if defined(WS63_AUDIO_PCM_SESSION) && defined(WS63_AUDIO_SERVICE_CHANNEL)
static int requested_radio_role(void)
{
#if WS63_AUDIO_PCM_CLIENT_RADIO_ROLE
    unsigned expected=audio_control_expected_role(WS63_AUDIO_CONTROL_NODE);
    unsigned valid=native_role==expected;
    /* Cold Host task boundary, before authentication/IOB installation. This
     * observes the actual bind; it never overwrites the Controller role. */
    osal_printk("[AUDIOCTRL] APPLICATION_RADIO_ROLE version=1 node=%u client=%u expected=%u actual=%u acb=%u generation=%u result=%u irq=0\r\n",
        WS63_AUDIO_CONTROL_NODE,WS63_AUDIO_PCM_CLIENT_RADIO_ROLE-1,expected,
        native_role,native_acb,generation,valid);
    if(!valid) { fail("requested_radio_role",(unsigned)AUDIO_E_STATE);return 0; }
#endif
    return 1;
}
static void fail_prehost_parent_down(unsigned down,unsigned connected)
{
    /* A valid parent has already existed, but no public backend can report its
     * loss yet. Do not wait for MTU/discovery deadlines after actual disconnect. */
    if(down && !connected && !pcm_attached && stage>0 && stage<9) {
        parent_entry_mark(PE_FAILURE,mailbox.conn_id,(uint32_t)AUDIO_E_STATE,0);
        fail("prehost_parent_down",(unsigned)AUDIO_E_STATE);
    }
}
#endif
#if defined(WS63_AUDIO_PCM_FAIL_NODE) && WS63_AUDIO_PCM_FAIL_NODE==WS63_AUDIO_CONTROL_NODE
/* Default-off acquisition-failure fixture. Native calls completed normally;
 * only the local control attempt fails. Never invents a native completion. */
#if defined(__GNUC__) && !defined(__clang__)
__attribute__((noinline,noclone))
#else
__attribute__((noinline))
#endif
static int fail_acquired(unsigned step)
{
    static unsigned fired;
    if(fired || step!=WS63_AUDIO_PCM_FAIL_AFTER)return 0;
    fired=1;
    osal_printk("[AUDIOCTRL] PARTIAL_FAIL_PROBE node=%u step=%u generation=%u acquired=%u tid=%ld irq=%d\r\n",
        WS63_AUDIO_CONTROL_NODE,step,generation,attempt_acquired,osal_get_current_tid(),osal_in_interrupt());
    fail("partial_acquisition_probe",step);return 1;
}
#define ACQUISITION_PROBE(step) do { if(fail_acquired(step))return; } while(0)
#else
#define ACQUISITION_PROBE(step) do { } while(0)
#endif
#ifdef WS63_AUDIO_PCM_RECOVERY
static uint32_t parent_close_request(void *peer)
{ return sle_disconnect_remote_device((const sle_addr_t *)peer); }
static void fault_parent_close_poll(void)
{
    unsigned key=osal_irq_lock();unsigned connected=mailbox.connected;
    uint32_t serial=connection_serial;unsigned serial_fault=connection_serial_fault;
    sle_addr_t peer=mailbox.peer;osal_irq_restore(key);
    if(!connected)return;
    static uint32_t reported_serial;
    static audio_result reported_fault;
    unsigned attempts=parent_close.attempts;
    uint32_t previous=parent_close.serial;
    audio_result r=serial_fault?AUDIO_E_RESOURCE:
        audio_parent_close_poll(&parent_close,serial,now(),parent_close_request,&peer);
    if(!serial_fault && (previous!=parent_close.serial || attempts!=parent_close.attempts))
        osal_printk("[AUDIOCTRL] FAULT_PARENT_CLOSE generation=%u serial=%u attempt=%u native=0x%x accepted=%u irq=0\r\n",
            generation,serial,parent_close.attempts,parent_close.last_native,parent_close.accepted);
    if(r!=AUDIO_E_BUSY && (reported_serial!=serial || reported_fault!=r)) {
        reported_serial=serial;reported_fault=r;
        osal_printk("[AUDIOCTRL] FAULT_PARENT_CLOSE_WAIT generation=%u serial=%u result=%d ownership=retained irq=0\r\n",generation,serial,r);
    }
}
/* The request may originate in an application callback. Host owns all actual
 * teardown and never waits synchronously for that callback to exit. */
audio_result ws63_audio_control_request_stop(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();
    if(!control_initialized) { osal_irq_restore(key);return AUDIO_E_STATE; }
    if(!stop_requested) { stop_requested_us=uapi_tcxo_get_us();stop_requested=1; }
    osal_irq_restore(key);
    ws63_native_work_notify_control();return AUDIO_OK;
}
static void recovery_poll(void)
{
    unsigned key=osal_irq_lock();unsigned stop=stop_requested,connected=mailbox.connected;osal_irq_restore(key);
    if(stop) { audio_reconnect_cancel(&reconnect);return; }
    if(stage!=99 || pcm_attached || (!endpoint_parked && !fault_control_retired) || reconnect.phase!=AUDIO_RECONNECT_WAIT)return;
    if(connection_serial_fault)return;
    if(connected)return; /* never reset a mailbox around a live native parent */
    audio_result quiet=ws63_native_connection_quiescent();
    if(quiet==AUDIO_OK)quiet=(attempt_acquired&ACQUIRED_LLCP)?ws63_native_llcp_quiescent(native_acb,generation):
        ws63_native_llcp_peer_quiescent(pcm_peer,generation);
    if(quiet!=AUDIO_OK)return;
    if(generation==UINT32_MAX) { audio_reconnect_cancel(&reconnect);return; }
    uint64_t t=now();
    key=osal_irq_lock();
    /* A task callback can request cancellation while the read-only native
     * retirement checks run. Linearize retry admission and mailbox publication
     * with stop acceptance; never use the earlier stop/connected snapshot here. */
    if(stop_requested || mailbox.connected || connection_serial_fault) {
        unsigned cancelled=stop_requested;osal_irq_restore(key);
        if(cancelled)audio_reconnect_cancel(&reconnect);
        return;
    }
    if(audio_reconnect_begin(&reconnect,t,quiet)!=AUDIO_OK) { osal_irq_restore(key);return; }
    CONTROL_TIME(RETRY);
    unsigned enabled=mailbox.enable;errcode_t status=mailbox.enable_status;
    memset(&mailbox,0,sizeof(mailbox));mailbox.enable=enabled;mailbox.enable_status=status;
    ++generation;osal_irq_restore(key);
    method_done=method_ok=bound=reported_down=fault_control_retired=attempt_acquired=0;
    property_connection_error=AUDIO_OK;clock_sequence=clock_samples=0;
    clock_observe_at=clock_observe_deadline=0;clock_observe_failed=0;
    clock_reported=0;clock_observe_error=AUDIO_OK;memset(clock_records,0,sizeof(clock_records));
    memset(&first_parent,0,sizeof(first_parent));lcid=0;native_acb=UINT16_MAX;
    stage=1;deadline=t+15000;not_before=0;
    osal_printk("[AUDIOCTRL] RECOVERY_BEGIN generation=%u attempt=%u elapsed_ms=%llu irq=0\r\n",
        generation,reconnect.attempts,(unsigned long long)(t-reconnect.loss_ms));
}
#else
audio_result ws63_audio_control_request_stop(void) { return AUDIO_E_UNSUPPORTED; }
#endif
static uint32_t protocol_error(errcode_t value)
{
    /* Native callback carries the raw protocol byte; public synchronous API
     * errors may carry ERRCODE_SLE_SSAP_BASE. Preserve every other error domain. */
    return value>=ERRCODE_SLE_SSAP_BASE && value<=ERRCODE_SLE_SSAP_BASE+255u ? value-ERRCODE_SLE_SSAP_BASE:value;
}
static int check(errcode_t result,const char *where)
{ if(result) { fail(where,result); return 0; } return 1; }
#ifdef WS63_AUDIO_DEVICE_CONNECT
/* Same normal SDK connection path, one explicit request. Discovery is only a
 * hint; normal SSAP lookup/real peer reads still follow, before any configure.
 * A BUSY prebind/recheck retains the same target and original control deadline.
 * Never select another peer, retry a rejected connect or reset callback epoch. */
static __attribute__((noinline)) audio_result device_connect_request(void)
{
    audio_result r;
    unsigned entry_key=osal_irq_lock();
    audio_result entry_error=device_connect.error;
    unsigned unavailable=device_connect.phase>=4 || device_connect.requesting;
    osal_irq_restore(entry_key);
    if(entry_error!=AUDIO_OK)return entry_error;
    if(unavailable)return AUDIO_E_STATE;
    if(!device_connect.phase) {
        r=ws63_device_discovery_select(&device_connect.peer);if(r!=AUDIO_OK)return r;
        if(device_connect.peer.generation!=generation)return AUDIO_E_STALE;
        unsigned key=osal_irq_lock();memcpy(pcm_peer,device_connect.peer.address.addr,6);
        device_connect.phase=1;osal_irq_restore(key);
    } else {r=ws63_device_discovery_validate(&device_connect.peer);if(r!=AUDIO_OK)return r;}
    if(device_connect.phase==1) {
        sle_default_connect_param_t p={0};p.gt_negotiate=SLE_ANNOUNCE_ROLE_G_CAN_NEGO;p.initiate_phys=1;
        p.min_interval=p.max_interval=PARENT_INITIAL_NATIVE;p.scan_interval=p.scan_window=400;p.timeout=PARENT_TIMEOUT_NATIVE;
        device_connect.parameter_status=sle_default_connection_param_set(&p);
        if(device_connect.parameter_status){device_connect.phase=5;return AUDIO_E_DATA;}
        device_connect.phase=2;
    }
    if(device_connect.phase==2) {
        r=ws63_native_ssap_watch_peer(pcm_peer,generation);if(r!=AUDIO_OK)return r;
        unsigned key=osal_irq_lock();pcm_watch=1;device_connect.phase=3;osal_irq_restore(key);
        osal_printk("[AUDIOCTRL] PREBIND_WATCH generation=%u irq=0\r\n",generation);
    }
    r=ws63_device_discovery_validate(&device_connect.peer);if(r!=AUDIO_OK)return r;
    device_connect.request_us=uapi_tcxo_get_us();
    /* A preemptable validation may return after its source-age budget passed.
     * Recheck the immutable capture times at this request observation; do not
     * refresh them or clear the already-owned peer watch on rejection. */
    const ws63_discovered_peer *p=&device_connect.peer;
    uint64_t requested=device_connect.request_us;
    if(requested<p->selected_us || !p->announce_us || requested<p->announce_us ||
       requested-p->announce_us>=AUDIO_DISCOVERY_TTL_US ||
       (p->response_us && (requested<p->response_us || requested-p->response_us>=AUDIO_DISCOVERY_TTL_US)))
        return AUDIO_E_STALE;
    /* A prebound watch is not a published connect request. A callback can
     * also run inside the SDK call, before its synchronous result is known.
     * Mark precisely that call window, without holding IRQs across the SDK.
     * An unexpected matching parent observed during validation quarantines
     * this attempt; do not send another connect after that observation. */
    unsigned key=osal_irq_lock();
    if(device_connect.error!=AUDIO_OK || device_connect.phase!=3 || device_connect.requesting) {
        audio_result error=device_connect.error?device_connect.error:AUDIO_E_STATE;
        osal_irq_restore(key);return error;
    }
    device_connect.requesting=1;osal_irq_restore(key);
    device_connect.connect_status=sle_connect_remote_device(&device_connect.peer.address);
    key=osal_irq_lock();device_connect.requesting=0;
    device_connect.phase=(uint8_t)(device_connect.connect_status?5:4);osal_irq_restore(key);
    osal_printk("[AUDIOCTRL] DEVICE_CONNECT_REQUEST version=" STR(WS63_DEVICE_CONNECT_VERSION) " generation=%u revision=%u index=%u type=%u address=%02x%02x%02x%02x%02x%02x selected_us=%llu announce_us=%llu response_us=%llu requested_us=%llu parameters=%u status=%u accepted=%u scope=candidate-not-authentication-or-PCM irq=0\r\n",
        generation,device_connect.peer.revision,device_connect.peer.index,device_connect.peer.address.type,
        pcm_peer[0],pcm_peer[1],pcm_peer[2],pcm_peer[3],pcm_peer[4],pcm_peer[5],
        (unsigned long long)device_connect.peer.selected_us,(unsigned long long)device_connect.peer.announce_us,
        (unsigned long long)device_connect.peer.response_us,(unsigned long long)device_connect.request_us,
        device_connect.parameter_status,device_connect.connect_status,device_connect.connect_status==0);
    return device_connect.connect_status?AUDIO_E_DATA:AUDIO_OK;
}
static __attribute__((noinline)) audio_result device_connect_parent(uint16_t id,const sle_addr_t *peer)
{
    unsigned key=osal_irq_lock();audio_result r=device_connect.error;
    int current=device_connect.phase==4 && !device_connect.requesting && !device_connect.connect_status &&
        device_connect.parent_seen && !device_connect.parent_down &&
        device_connect.parent==id && peer && peer->type==device_connect.peer.address.type &&
        !memcmp(peer->addr,device_connect.peer.address.addr,6);
    uint64_t callback_us=device_connect.callback_us;osal_irq_restore(key);
    if(r!=AUDIO_OK)return r;
    if(!current)return AUDIO_E_STALE;
    if(!device_connect.parent_reported) {
        device_connect.parent_reported=1;
        osal_printk("[AUDIOCTRL] DEVICE_CONNECT_PARENT version=1 generation=%u revision=%u id=%u type=%u address=%02x%02x%02x%02x%02x%02x callback_us=%llu observed_us=%llu scope=actual-connection-callback-not-pairing irq=0\r\n",
            generation,device_connect.peer.revision,id,peer->type,peer->addr[0],peer->addr[1],peer->addr[2],
            peer->addr[3],peer->addr[4],peer->addr[5],(unsigned long long)callback_us,(unsigned long long)uapi_tcxo_get_us());
    }
    return AUDIO_OK;
}
#endif
#ifdef WS63_AUDIO_QUERY_RESPONDER
#ifdef WS63_AUDIO_QUERY_NATIVE_AUTH
static void authenticated(uint16_t,const sle_addr_t *,errcode_t,const sle_auth_info_evt_t *);
static void paired(uint16_t,const sle_addr_t *,errcode_t);
#endif
/* One selected public peer and one boot, matching the parent/watch lease.
 * Never retain the SDK auth pointer or key material. Native pairing and
 * native characteristic permissions continue to own security enforcement. */
static struct {
    uint32_t paired,authenticated,auth_status,pair_status,foreign,queries,invalid;
    uint16_t first,last,lcid;
    uint8_t auth_info,disconnect_reason,reported,first_control;
} responder;
#ifdef WS63_AUDIO_QUERY_RESPONDER_PASSIVE_MTU
static struct {
    uint32_t generation,mtu,status,events,foreign;
    uint16_t conn,version;
    uint8_t present,conflict;
} responder_mtu;
static __attribute__((noinline)) audio_result query_responder_mtu_result(uint16_t conn,uint32_t gen)
{
    unsigned k=osal_irq_lock();
    audio_result r=AUDIO_E_BUSY;
    if(responder_mtu.events) {
        if(responder_mtu.conn!=conn || responder_mtu.generation!=gen)r=AUDIO_E_STALE;
        else if(responder_mtu.conflict || responder_mtu.status || !responder_mtu.present ||
                responder_mtu.mtu!=251)r=AUDIO_E_DATA;
        else r=AUDIO_OK;
    }
    osal_irq_restore(k);
    return r;
}
#endif
static void query_security_event(uint16_t conn,const sle_addr_t *p,errcode_t status,int auth,int present)
{
    unsigned k=osal_irq_lock();
    if(!p || p->type || memcmp(p->addr,pcm_peer,6) || !device_server.seen || device_server.down ||
       conn!=device_server.parent || !pcm_watch) {
        if(responder.foreign!=UINT32_MAX)++responder.foreign;
    } else if(auth) {
        if(responder.authenticated!=UINT32_MAX)++responder.authenticated;
        responder.auth_status=status;responder.auth_info=(uint8_t)present;
    } else {
        if(responder.paired!=UINT32_MAX)++responder.paired;
        responder.pair_status=status;
    }
    osal_irq_restore(k);
}
static void query_paired(uint16_t conn,const sle_addr_t *p,errcode_t status)
{
    query_security_event(conn,p,status,0,0);
#ifdef WS63_AUDIO_QUERY_NATIVE_AUTH
    paired(conn,p,status);
#endif
}
static void query_authenticated(uint16_t conn,const sle_addr_t *p,errcode_t status,const sle_auth_info_evt_t *info)
{
    query_security_event(conn,p,status,1,info!=NULL);
#ifdef WS63_AUDIO_QUERY_NATIVE_AUTH
    authenticated(conn,p,status,info);
#endif
}
void __attribute__((noinline)) ws63_query_responder_ingress(uint32_t gen,uint16_t id,const uint8_t *p,uint16_t n)
{
    /* Native adapter holds the watch lock. Count only ordinary range primary
     * service requests; the original native dispatcher receives them intact. */
    if(!p || n<2 || p[0]!=4 || (p[1]&7u)!=SSAP_FIND_TYPE_PRIMARY_SERVICE || !gen ||
        gen!=generation || !pcm_watch)return;
    uint16_t first=0,last=0;
    if(n==6) {
        first=(uint16_t)(p[2]|((unsigned)p[3]<<8));
        last=(uint16_t)(p[4]|((unsigned)p[5]<<8));
    }
    /* T/XS 20001 table 54. Bits 4:3 select the entry scope; 3 is
     * reserved. Bit 5 selects the response mode, bits 7:6 are reserved. */
    if((p[1]&0xc0u) || (p[1]&0x18u)==0x18u || !first || last<first ||
       (responder.queries && responder.lcid!=id)) {
        if(responder.invalid!=UINT32_MAX)++responder.invalid;
        return;
    }
    if(!responder.queries){responder.first=first;responder.last=last;responder.lcid=id;responder.first_control=p[1];}
    if(responder.queries!=UINT32_MAX)++responder.queries;
}
static __attribute__((noinline)) audio_result query_responder_wait(unsigned down,unsigned connected,uint64_t t)
{
    if(down && !connected)return AUDIO_OK; /* cleanup only; remote verdict is separate */
    return t>=deadline ? AUDIO_E_TIMEOUT:AUDIO_E_BUSY;
}
static void query_responder_report(void)
{
    if(osal_in_interrupt() || (stage!=98 && stage!=99))return;
    unsigned k=osal_irq_lock();
    if(responder.reported || (!device_server.down && device_server.seen)) {osal_irq_restore(k);return;}
    responder.reported=1;
    osal_irq_restore(k);
#ifdef WS63_AUDIO_QUERY_RESPONDER_PASSIVE_MTU
    osal_printk("[AUDIOCTRL] QUERY_MTU_END version=1 generation=%u conn=%u events=%u status=%u present=%u mtu=%u callback_version=%u foreign=%u conflict=%u initiator=peer irq=0\r\n",
        responder_mtu.generation,responder_mtu.conn,responder_mtu.events,responder_mtu.status,
        responder_mtu.present,responder_mtu.mtu,responder_mtu.version,responder_mtu.foreign,responder_mtu.conflict);
#endif
    osal_printk("[AUDIOCTRL] QUERY_RESPONDER_END version=2 generation=%u conn=%u state=%u down=%u reason=%u pair_events=%u pair_status=%u auth_events=%u auth_status=%u auth_info=%u foreign=%u primary_requests=%u invalid=%u request_lcid=%u first=%u last=%u first_control=%u scope=server-local-not-client-completion irq=0\r\n",
        generation,device_server.parent,stage,device_server.down,responder.disconnect_reason,
        responder.paired,responder.pair_status,responder.authenticated,responder.auth_status,responder.auth_info,
        responder.foreign,responder.queries,responder.invalid,responder.lcid,responder.first,responder.last,responder.first_control);
}
#endif
#ifdef WS63_AUDIO_DEVICE_SERVER
/* One known-peer bench server, not a wildcard pairing policy. The watch must
 * precede announcing so native SSAP ingress retains its original owner. */
static __attribute__((noinline)) audio_result device_server_begin(void)
{
    if(device_server.phase)return AUDIO_E_STATE;
    if(!pcm_watch) {
        audio_result r=ws63_native_ssap_watch_peer(pcm_peer,generation);
        if(r!=AUDIO_OK)return r;
        pcm_watch=1;
        osal_printk("[AUDIOCTRL] PREBIND_WATCH generation=%u irq=0\r\n",generation);
    }
    audio_result r=ws63_device_discovery_begin_server(generation,PARENT_INITIAL_NATIVE,
        PARENT_TIMEOUT_NATIVE,(sle_announce_gt_role_t)audio_control_announce_role(),&control_local_address);
    if(r==AUDIO_OK)device_server.phase=1;
    return r;
}
static __attribute__((noinline)) int device_server_connection(uint16_t id,const sle_addr_t *peer,sle_acb_state_t state,
    sle_disc_reason_t reason)
{
    if(state!=SLE_ACB_STATE_CONNECTED && state!=SLE_ACB_STATE_DISCONNECTED)return 0;
    unsigned key=osal_irq_lock();
    int address_matches=peer && !memcmp(peer->addr,pcm_peer,6);
    int match=address_matches && !peer->type;
    int radio_checked=match && pcm_watch && device_server.phase;
    int radio_admitted=radio_checked && ws63_device_discovery_parent_admit(generation);
    int valid=radio_admitted;
    if(state==SLE_ACB_STATE_CONNECTED) {
        if(!valid)device_server.error=AUDIO_E_STATE;
        else if(device_server.down || (device_server.seen && device_server.parent!=id))
            device_server.error=AUDIO_E_STALE;
        else if(!device_server.seen) {
            device_server.parent=id;device_server.callback_us=uapi_tcxo_get_us();device_server.seen=1;
        }
    } else {
        /* A real disconnect must still reach cleanup after radio failure. */
        valid=match && device_server.seen && device_server.parent==id;
        if(valid) {
            device_server.down=1;
#ifdef WS63_AUDIO_QUERY_RESPONDER
            responder.disconnect_reason=(uint8_t)reason;
#endif
        }
        else if(match)device_server.error=AUDIO_E_STALE;
    }
    /* Preserve a matching real disconnect for existing cleanup even after a
     * fault; the fault still prevents any new connection or handoff. */
    if(state==SLE_ACB_STATE_CONNECTED) {
        valid=valid && device_server.error==AUDIO_OK;
        if(!valid && !device_server_reject.seen) {
            device_server_reject.generation=generation;
            device_server_reject.link_reason=(uint32_t)reason;
            device_server_reject.id=id;
            device_server_reject.present=peer!=NULL;
            if(peer) {
                device_server_reject.type=peer->type;
                memcpy(device_server_reject.address,peer->addr,sizeof(device_server_reject.address));
            }
            device_server_reject.matches=(uint8_t)address_matches;
            device_server_reject.phase=device_server.phase;
            device_server_reject.watch=pcm_watch!=0;
            device_server_reject.radio_checked=(uint8_t)radio_checked;
            device_server_reject.radio_admitted=(uint8_t)radio_admitted;
            device_server_reject.error=device_server.error;
            device_server_reject.seen=1;
        }
    }
    osal_irq_restore(key);
    if(!valid && state==SLE_ACB_STATE_CONNECTED)ws63_device_discovery_connection_seen();
    return valid;
}
static void device_server_rejection_report(void)
{
    if(stage!=99 || osal_in_interrupt())return;
    unsigned key=osal_irq_lock();
    int emit=device_server_reject.seen && !device_server_reject.reported;
    if(emit)device_server_reject.reported=1;
    osal_irq_restore(key);
    if(!emit)return;
    const uint8_t *a=device_server_reject.address;
    osal_printk("[AUDIOCTRL] DEVICE_SERVER_REJECT version=1 generation=%u id=%u addr_present=%u type=%u address=%02x%02x%02x%02x%02x%02x address_matches=%u watch=%u phase=%u radio_checked=%u radio_admitted=%u admission_error=%d link_reason=%u irq=0\r\n",
        device_server_reject.generation,device_server_reject.id,device_server_reject.present,device_server_reject.type,
        a[0],a[1],a[2],a[3],a[4],a[5],device_server_reject.matches,device_server_reject.watch,
        device_server_reject.phase,device_server_reject.radio_checked,device_server_reject.radio_admitted,
        device_server_reject.error,device_server_reject.link_reason);
}
static __attribute__((noinline)) audio_result device_server_handoff(void)
{
    /* Shared radio queue and parent mailbox must remain one snapshot. This
     * bounded outer exclusion does not call an SDK function or application. */
    unsigned key=osal_irq_lock();
    audio_result r=ws63_device_discovery_server_quiet(generation);
    if(r!=AUDIO_OK){osal_irq_restore(key);return r;}
    r=device_server.error;
    int live=device_server.seen && !device_server.down && mailbox.connected && !mailbox.down &&
        mailbox.conn_id==device_server.parent && !mailbox.peer.type && !memcmp(mailbox.peer.addr,pcm_peer,6);
    unsigned down=device_server.down;
    if(r==AUDIO_OK && live && device_server.phase==1) {
        device_server.handoff_us=uapi_tcxo_get_us();device_server.phase=2;
    }
    osal_irq_restore(key);
    if(r!=AUDIO_OK)return r;
    if(!live)return down?AUDIO_E_STALE:AUDIO_E_BUSY;
    return AUDIO_OK;
}
static __attribute__((noinline)) void device_server_report(void)
{
    /* Same owned discovery/attempt values, only after the existing real parent
     * fences. This journal is NOT an online connection/source activity signal. */
    if(osal_in_interrupt() || pcm_watch ||
#ifndef WS63_AUDIO_QUERY_MEDIA
       pcm_attached ||
#endif
        (stage!=98 && !(stage==99 && fault_control_retired)))return;
    unsigned parent_key=osal_irq_lock();unsigned connected=mailbox.connected;osal_irq_restore(parent_key);
    if(connected)return;
    ws63_device_discovery_report();
    unsigned key=osal_irq_lock();
    unsigned emit=device_server.phase==2 && !device_server.reported;
    if(emit)device_server.reported=1;
    osal_irq_restore(key);
    if(emit) {
        uint64_t report_us=uapi_tcxo_get_us();
        osal_printk("[AUDIOCTRL] DEVICE_SERVER_HANDOFF version=2 generation=%u parent=%u type=0 address=%02x%02x%02x%02x%02x%02x callback_us=%llu handoff_us=%llu report_us=%llu deferred=1 known_peer_only=1 radio_removed=1 scope=owned-parent-snapshot-not-live irq=0\r\n",
            generation,device_server.parent,pcm_peer[0],pcm_peer[1],pcm_peer[2],pcm_peer[3],pcm_peer[4],pcm_peer[5],
            (unsigned long long)device_server.callback_us,(unsigned long long)device_server.handoff_us,
            (unsigned long long)report_us);
    }
}
static __attribute__((noinline)) audio_result device_server_unused_watch_ready(void)
{
    unsigned key=osal_irq_lock();
    int unused=stage==99 && pcm_watch && !pcm_attached && !bound && !attempt_acquired &&
        !mailbox.connected && !mailbox.down && !device_server.seen && !device_server.down &&
        device_server.phase==1 && !device_server.error && !device_server_reject.seen &&
        native_acb==UINT16_MAX && !fault_control_retired;
#ifdef WS63_AUDIO_SERVICE_PROPERTIES
    unused=unused && !property_connection_error;
#endif
#ifdef WS63_AUDIO_PARENT_AUTH
    unused=unused && parent_auth.state==WS63_AUTH_IDLE;
#endif
#ifdef WS63_AUDIO_PARENT_FRESH_PAIR
    unused=unused && parent_unpair.state==2 && !parent_unpair.fault && !parent_unpair.foreign;
#endif
#ifdef WS63_AUDIO_QUERY_RESPONDER
    unused=unused && !responder.paired && !responder.authenticated && !responder.foreign &&
        !responder.queries && !responder.invalid;
#ifdef WS63_AUDIO_QUERY_RESPONDER_PASSIVE_MTU
    unused=unused && !responder_mtu.events && !responder_mtu.foreign && !responder_mtu.conflict;
#endif
#endif
    osal_irq_restore(key);
    if(!unused)return AUDIO_E_STATE;
    audio_result r=ws63_device_discovery_server_radio_retired(generation);
    return r==AUDIO_OK?ws63_device_discovery_server_stopped(generation):r;
}
static inline __attribute__((always_inline)) void device_server_poll_unused_watch(void)
{
    /* The never-connected mailbox has BSS ID 0, a valid connection ID.
     * Only this path carries the unassigned sentinel to the property owner. */
    if(device_server_unused_watch_ready()==AUDIO_OK)retire_prehost_control_mode(UINT16_MAX,1);
}
#endif
static void control_event_ready(void)
{
#ifdef WS63_AUDIO_PCM_SESSION
    /* State has been copied under its lock. No protocol work runs inline;
     * early events before signal_enable rely on the existing periodic kick. */
    ws63_native_work_notify_control();
#endif
}
static void enabled(errcode_t status)
{ unsigned k=osal_irq_lock(); mailbox.enable_status=status; mailbox.enable=1; osal_irq_restore(k); control_event_ready(); }
#ifdef WS63_FIXED_DISCOVERY_TIMEOUT
static void fixed_discovery_starting(void)
{
    unsigned key=osal_irq_lock();
    if(mailbox.discovery_phase==FIXED_NEW)mailbox.discovery_phase=FIXED_STARTING;
    else fixed_discovery_disarm();
    osal_irq_restore(key);
}
/* No radio calls from discovery callbacks. Only an exact successful completion
 * advances the pending action. An unexpected event cannot start cleanup. */
static int fixed_discovery_event(uint8_t expected,uint8_t next,uint32_t handle,errcode_t status)
{
    int task=!osal_in_interrupt();
    unsigned key=osal_irq_lock();
    int pending=mailbox.discovery_phase==expected;
    if(task && handle==1 && !status && pending)mailbox.discovery_phase=next;
    else fixed_discovery_disarm();
    osal_irq_restore(key);
#if WS63_AUDIO_CONTROL_NODE == 2
    /* Ordinary connected T already has its own stop/remove sequence. */
    if(task && pending && expected!=FIXED_STARTING)control_event_ready();
#endif
    return task || !pending; /* Keep the original out-of-transaction seek callback. */
}
#if WS63_AUDIO_CONTROL_NODE == 1
static void fixed_seek_enabled(errcode_t status)
{fixed_discovery_event(FIXED_STARTING,FIXED_ACTIVE,1,status);}
#else
static void fixed_announce_enabled(uint32_t h,errcode_t status)
{fixed_discovery_event(FIXED_STARTING,FIXED_ACTIVE,h,status);}
static void fixed_announce_stopped(uint32_t h,errcode_t status)
{fixed_discovery_event(FIXED_WAIT_STOP,FIXED_REMOVE,h,status);}
static void fixed_announce_removed(uint32_t h,errcode_t status)
{fixed_discovery_event(FIXED_WAIT_REMOVE,FIXED_DRAIN,h,status);}
static void fixed_announce_terminal(uint32_t h)
{
    (void)h; /* Terminal can indicate a new connection. It is never our STOP. */
    unsigned key=osal_irq_lock();fixed_discovery_disarm();osal_irq_restore(key);
}
#endif
static void fixed_discovery_expired(uint64_t t)
{
    if(stage!=(WS63_AUDIO_CONTROL_NODE==1?2u:4u))return;
    unsigned key=osal_irq_lock();
    if(mailbox.discovery_phase==FIXED_ACTIVE && fixed_unused()) {
        mailbox.discovery_phase=FIXED_STOP;
        /* The discovery attempt has failed. Reuse its expired clock solely
         * for the existing discovery response bound, never extend the run. */
        deadline=t+AUDIO_DISCOVERY_RESPONSE_US/1000u;
    }
    osal_irq_restore(key);
}
/* Bound cold-path strings. STOP/REMOVE report only the API result. DONE
 * requires the matching callback(s) and successful prebind retirement. */
static __attribute__((noinline,cold)) void fixed_discovery_report(unsigned phase,unsigned status)
{
    osal_printk("[AUDIOCTRL] DISCOVERY_CLEANUP node=%u generation=%u phase=%u status=0x%x watch=%u irq=0\r\n",
        WS63_AUDIO_CONTROL_NODE,generation,phase,status,pcm_watch);
}
static __attribute__((noinline,cold)) void fixed_discovery_poll(void)
{
    if(stage!=99 || osal_in_interrupt() || osal_get_current_tid()!=parent_unpair.task)return;
    unsigned key=osal_irq_lock();
    uint8_t phase=mailbox.discovery_phase;
    int owned=phase>=FIXED_STOP && phase<=FIXED_DRAIN && fixed_unused();
    osal_irq_restore(key);
    if((phase<FIXED_STOP || phase>FIXED_DRAIN) && phase!=FIXED_FAILED)return;
    audio_result r=owned?ws63_native_connection_quiescent():AUDIO_E_STATE;
    if(r==AUDIO_OK)r=ws63_native_llcp_peer_quiescent(pcm_peer,generation);
    if(r==AUDIO_OK)r=ws63_native_ssap_watch_quiescent(pcm_peer,generation);
    uint64_t t=now();
    key=osal_irq_lock();
    if(phase!=mailbox.discovery_phase) {osal_irq_restore(key);return;}
    if(t>=deadline || !fixed_unused() || phase==FIXED_FAILED ||
       (r!=AUDIO_OK && r!=AUDIO_E_BUSY)) {
        mailbox.discovery_phase=FIXED_BLOCKED;
        osal_irq_restore(key);
        fixed_discovery_report(FIXED_FAILED,(unsigned)(t>=deadline?AUDIO_E_TIMEOUT:
            r==AUDIO_OK?AUDIO_E_STATE:r));
        return;
    }
    if(r!=AUDIO_OK || phase==FIXED_WAIT_STOP || phase==FIXED_WAIT_REMOVE) {
        osal_irq_restore(key);return;
    }
    if(phase==FIXED_DRAIN) {
        mailbox.discovery_phase=FIXED_RETIRING;
        osal_irq_restore(key);
        /* No connection notification, so conn_id has only its BSS value.
         * Pass the unassigned sentinel without inventing DISCONNECTED. */
        retire_prehost_control(UINT16_MAX);
        key=osal_irq_lock();
        int ok=mailbox.discovery_phase==FIXED_RETIRING && fault_control_retired && !pcm_watch;
        mailbox.discovery_phase=ok?FIXED_DONE:
            mailbox.discovery_phase==FIXED_RETIRING?FIXED_DRAIN:FIXED_FAILED;
        osal_irq_restore(key);
        if(ok)fixed_discovery_report(FIXED_DONE,0);
        return;
    }
    /* Publish the pending action before entering the SDK. A synchronous
     * callback is provisional until the API also reports acceptance. */
    if(phase!=FIXED_STOP && phase!=FIXED_REMOVE) {osal_irq_restore(key);return;}
    mailbox.discovery_phase=phase==FIXED_STOP?FIXED_WAIT_STOP:FIXED_WAIT_REMOVE;
    deadline=t+AUDIO_DISCOVERY_RESPONSE_US/1000u;
    osal_irq_restore(key);
#if WS63_AUDIO_CONTROL_NODE == 1
    errcode_t status=sle_stop_seek();
#else
    errcode_t status=phase==FIXED_STOP?sle_stop_announce(1):sle_remove_announce(1);
#endif
    if(status) {
        key=osal_irq_lock();mailbox.discovery_phase=FIXED_FAILED;osal_irq_restore(key);
    }
    fixed_discovery_report(phase,status);
}
#endif
static void seek_stopped(errcode_t status)
{
#if defined(WS63_FIXED_DISCOVERY_TIMEOUT) && WS63_AUDIO_CONTROL_NODE == 1
    if(!fixed_discovery_event(FIXED_WAIT_STOP,FIXED_DRAIN,1,status))return;
#endif
    unsigned k=osal_irq_lock(); mailbox.seek_stopped=status?2u:1u; osal_irq_restore(k); control_event_ready();
}
static void found(sle_seek_result_info_t *r)
{
    if(!r || !r->data || r->data_status || r->data_length!=sizeof(name) || memcmp(r->data,name,sizeof(name))) return;
#ifdef WS63_AUDIO_PCM_SESSION
    if(r->addr.type || memcmp(r->addr.addr,pcm_peer,6))return;
#else
    if(r->addr.addr[5]!=2) return;
#endif
    unsigned k=osal_irq_lock(); unsigned first=!mailbox.found;
    mailbox.peer=r->addr; mailbox.found=1; osal_irq_restore(k);
    if(first)control_event_ready();
}
#ifdef WS63_AUDIO_PCM_SESSION
static void parameter_updated(uint16_t connection,errcode_t status,const sle_connection_param_update_evt_t *value)
{
    audio_service_session_parent_notify(connection,status,value);
    control_event_ready();
}
#endif
#ifdef WS63_AUDIO_PARENT_AUTH
static void authenticated(uint16_t conn,const sle_addr_t *peer,errcode_t status,const sle_auth_info_evt_t *value)
{
    ws63_parent_auth_notify(&parent_auth,conn,peer,status,value);
    control_event_ready();
}
static void paired(uint16_t conn,const sle_addr_t *peer,errcode_t status)
{
    ws63_parent_auth_pair_notify(&parent_auth,conn,peer,status);
    control_event_ready();
}
#ifdef WS63_AUDIO_PARENT_FRESH_PAIR
static void pair_removed(const sle_addr_t *peer,errcode_t status)
{
    ws63_parent_unpair_notify(&parent_unpair,peer,status);
    control_event_ready();
}
#endif
#ifdef WS63_AUDIO_VENDOR_CCM_SELECTOR
static __attribute__((noinline)) void ccm_track_report(const ws63_ccm_track *t,unsigned tx)
{
    if(osal_in_interrupt())return;
    osal_printk("[AUDIOCTRL] CCM_PD version=1 tx=%u count=%u overflow=%u words=%u irq=0\r\n",
        tx,t->count,t->omitted,WS63_CCM_WORDS);
    for(unsigned i=0;i<t->count && i<WS63_CCM_LIMIT;i+=WS63_CCM_BATCH) {
        char line[4*WS63_CCM_BATCH*WS63_CCM_WORDS+1];
        unsigned at=0;
        for(unsigned n=i;n<t->count && n<WS63_CCM_LIMIT && n-i<WS63_CCM_BATCH;++n)
            for(unsigned j=0;j<WS63_CCM_WORDS;++j)
                for(unsigned k=4;k;--k)
                    line[at++]="0123456789abcdef"[(t->data[n][j]>>(4u*(k-1u)))&15u];
        line[at]=0;
        osal_printk("[AUDIOCTRL] CCM_BLOCK tx=%u offset=%u data=%s\r\n",tx,i,line);
    }
}
#endif
static __attribute__((noinline)) void child_crypto_report(void)
{
    static ws63_parent_crypto_observation co;
    audio_result cr=ws63_parent_crypto_observe(&parent_auth.material,&co);
#ifdef WS63_AUDIO_PCM_GFSK2M_AC1
    if(cr==AUDIO_OK)
        osal_printk("[AUDIOCTRL] PCM_GFSK2M_SELECTORS version=1 generation=%u epoch=%u acb=%u iob=%u role=%u parent=%u child=%u checks=%u diffs=%u irq=0\r\n",
            co.generation,co.epoch,co.acb,co.iob,co.role,co.parent_selector,co.child_selector,
            co.selector_checks,co.selector_diffs);
#endif
    osal_printk("[AUDIOCTRL] CHILD_CRYPTO_RETIRED result=%d generation=%u epoch=%u id=%u acb=%u iob=%u role=%u attempted=%u installed=%u retired=%u parent_protection=%u child_protection=%u counters_zero=%u install_result=%d task_checks=%u isr_checks=%u live_failures=%u first_live_failure=%d saturated=%u scope=installation-and-live-checks-not-air-proof irq=0\r\n",
        cr,co.generation,co.epoch,co.id,co.acb,co.iob,co.role,co.attempted,co.installed,co.retired,
        co.parent_protection,co.child_protection,co.counters_zero,co.install_result,co.task_checks,co.isr_checks,
        co.live_failures,co.first_live_failure,co.saturated);
    osal_printk("[AUDIOCTRL] CHILD_CRYPTO_FAILURE version=1 result=%d generation=%u epoch=%u failures=%u first=%d reason=%u origin_at_first=%u final_origin=%u first_us=%llu first_irq=%u scope=first-local-rejection-not-MIC-or-air irq=0\r\n",
        cr,co.generation,co.epoch,co.live_failures,co.first_live_failure,co.first_live_reason,
        co.first_live_origin,co.first_invalidation_reason,(unsigned long long)co.first_live_us,co.first_live_irq);
#ifdef WS63_AUDIO_VENDOR_INSTALL_CHECK
    if(cr==AUDIO_OK) {
        osal_printk("[AUDIOCTRL] CHILD_SETUP_RETIRED version=1 generation=%u epoch=%u iob=%u checked=%u matched=%u samples=%u mismatch=%u first_us=%llu last_us=%llu saturated=%u scope=local-task-only irq=0\r\n",
            co.generation,co.epoch,co.iob,co.setup_checked,co.setup_matched,co.task_sampled,co.task_mismatch,
            (unsigned long long)co.first_sample_us,(unsigned long long)co.last_sample_us,co.saturated);
#ifdef WS63_AUDIO_VENDOR_LINK_CHECK
        osal_printk("[AUDIOCTRL] LINK_SETUP_RETIRED version=1 generation=%u epoch=%u acb=%u iob=%u checks=%u unreadable=%u changed=%u selected=%u parent=%u child=%u parent_sync=%u child_sync=%u parent_ctrl=%u child_ctrl=%u p168=%u p154=%u c168=%u c154=%u scope=local-task-only irq=0\r\n",
            co.generation,co.epoch,co.acb,co.iob,co.link_checks,co.link_unreadable,co.link_changed,
            co.selector_match,co.parent_match,co.child_match,co.parent_sync,co.child_sync,
            co.parent_control,co.child_control,co.parent_sel168,co.parent_sel154,
            co.child_sel168,co.child_sel154);
#ifdef WS63_AUDIO_VENDOR_CCM_SELECTOR
        const ws63_ccm_log *sel=ws63_ccm_selector_retired(&co);
        if(sel) {
            osal_printk("[AUDIOCTRL] CCM_SELECTOR_RETIRED version=2 generation=%u epoch=%u acb=%u iob=%u "
                "mask=%u invalid=%u tx=%u rx=%u raw=",sel->generation,sel->epoch,sel->acb,sel->iob,
                sel->mask,sel->invalid,sel->tx,sel->rx);
            /* Fixed LE <6H4B20H x5. Export only the whitelisted row array. */
            const uint8_t *data=(const uint8_t *)sel->rows;
            for(unsigned j=0;j<sizeof(sel->rows);j+=4)
                osal_printk("%02x%02x%02x%02x",data[j],data[j+1],data[j+2],data[j+3]);
            osal_printk(" irq=0\r\n");
            ccm_track_report(&sel->tx_pd,1);
            ccm_track_report(&sel->rx_pd,0);
        }
#endif
#ifdef WS63_AUDIO_VENDOR_BMIC_INPUT
        osal_printk("[AUDIOCTRL] BMIC_INPUT_RETIRED version=1 generation=%u epoch=%u acb=%u iob=%u "
            "installed=%u checked=%u matched=%u retired=%u irq=0\r\n",
            co.generation,co.epoch,co.acb,co.iob,co.installed,co.setup_checked,co.setup_matched,co.retired);
#endif
#ifdef WS63_AUDIO_VENDOR_PARENT_IV
        osal_printk("[AUDIOCTRL] PARENT_IV_RETIRED version=1 generation=%u epoch=%u acb=%u iob=%u "
            "installed=%u retired=%u source=parent-sed scope=synthetic-single-member irq=0\r\n",
            co.generation,co.epoch,co.acb,co.iob,co.installed,co.retired);
#endif
#endif
    }
#endif
#ifdef WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE
    osal_printk("[AUDIOCTRL] CRYPTO_IDENTITY_CACHE version=1 result=%d generation=%u epoch=%u installed=%u hits=%u misses=%u rejected=%u clears=%u scope=owner-lifetime-identity-not-security-or-air-result irq=0\r\n",
        cr,co.generation,co.epoch,co.cache_installs,co.cache_hits,co.cache_misses,co.cache_rejected,co.cache_clears);
#endif
}
#ifdef WS63_AUDIO_PCM_AUTH_BUDGET
static __attribute__((noinline)) audio_result auth_budget_poll(void)
{
    WS63_HOST_STAGE(WS63_STAGE_AUTH);
    (void)ws63_parent_auth_budget_phase(&parent_auth,stage);
    return ws63_parent_auth_poll(&parent_auth,uapi_tcxo_get_us());
}
static __attribute__((noinline)) void auth_budget_report(void)
{
    /* Cold owner workspace, never a full statistics object on the Host stack. */
    static ws63_auth_budget snapshot;
    audio_result r=ws63_parent_auth_budget_read(&parent_auth,&snapshot);
    if(r!=AUDIO_OK) {
        osal_printk("[AUDIOCTRL] AUTH_BUDGET_UNAVAILABLE version=1 parent=%u result=%d irq=0\r\n",parent_auth.generation,r);
        return;
    }
    const ws63_auth_budget *b=&snapshot;
    osal_printk("[AUDIOCTRL] AUTH_BUDGET version=1 parent=%u attempts=%u valid=%u invalid=%u reentered=%u confirmed=%u waiting=%u other=%u media_valid=%u saturated=%u inner_max_us=%llu outer_max_us=%llu outer_call=%u b0=%u b1=%u b2=%u b3=%u b4=%u b5=%u b6=%u b7=%u full_call_clock_reads=8 scope=parent-lifetime-phase8-confirmed-observed-IRQ-intervals irq=0\r\n",
        parent_auth.generation,b->attempts,b->valid,b->invalid,b->reentered,b->confirmed,b->waiting,b->other,
        b->media_valid,b->saturated,(unsigned long long)b->inner_max_us,(unsigned long long)b->outer_max_us,b->outer_serial,
        b->bins[0],b->bins[1],b->bins[2],b->bins[3],b->bins[4],b->bins[5],b->bins[6],b->bins[7]);
    for(unsigned kind=0;kind<2;kind++) {
        const ws63_auth_budget_record *v=kind?&b->maximum:&b->last;
        osal_printk("[AUDIOCTRL] AUTH_BUDGET_SAMPLE version=1 parent=%u kind=%u call=%u phase=%u before=%u after=%u result=%d mask=%u invalid=%u t0=%llu t1=%llu t2=%llu t3=%llu t4=%llu t5=%llu t6=%llu t7=%llu scope=selected-local-call-sites-not-pure-CPU irq=0\r\n",
            parent_auth.generation,kind,v->call,v->phase,v->before,v->after,v->result,v->mask,v->invalid,
            (unsigned long long)v->t[0],(unsigned long long)v->t[1],(unsigned long long)v->t[2],(unsigned long long)v->t[3],
            (unsigned long long)v->t[4],(unsigned long long)v->t[5],(unsigned long long)v->t[6],(unsigned long long)v->t[7]);
    }
}
#endif
#if defined(__GNUC__) && !defined(__clang__)
__attribute__((noinline,noclone))
#else
__attribute__((noinline))
#endif
static audio_result parent_auth_retired(void)
{
    if(parent_auth.state==WS63_AUTH_IDLE)return AUDIO_OK;
    audio_result r=ws63_parent_auth_retire(&parent_auth);
    if(r==AUDIO_OK && !parent_auth_reported) {
        parent_auth_reported=1;
#ifdef WS63_AUDIO_PCM_AUTH_BUDGET
        auth_budget_report();
#endif
        child_crypto_report();
        static ws63_native_sm_timer_stats st;ws63_native_sm_timer_get_stats(&st);
        osal_printk("[AUDIOCTRL] SECURITY_TIMER_RETIRED generation=%u created=%u create_failed=%u queued=%u executed=%u cancelled=%u deleted=%u stale=%u failures=%u pending=%u high=%u freed=%u owner=%ld scope=owned-SM-timers-not-full-generation irq=0\r\n",
            parent_auth.generation,st.created,st.create_failed,st.queued,st.executed,st.cancelled,st.deleted,st.stale,st.failures,st.pending,st.high,st.freed,st.owner_tid);
        static union {ws63_native_security_queue_stats queue;ws63_native_security_node_stats node;} report;
        ws63_native_security_queue_stats *sq=&report.queue;ws63_native_security_queue_get_stats(sq);
        osal_printk("[AUDIOCTRL] SECURITY_COMMAND_QUEUE_RETIRED generation=%u submitted=%u executed=%u cancelled=%u rejected=%u pending=%u high=%u failures=%u stale=%u producer=%ld consumer=%ld scope=selected-external-SM-not-timers irq=0\r\n",
            parent_auth.generation,sq->submitted,sq->executed,sq->cancelled,sq->rejected,sq->pending,sq->high,sq->failures,sq->stale,sq->producer_tid,sq->consumer_tid);
        osal_printk("[AUDIOCTRL] SECURITY_PAIR_CONTEXT_RETIRED version=2 generation=%u captured=%u checked=%u cancelled=%u release_entries=%u release_returns=%u release_pending=%u handle_captured=%u handle_checked=%u handle_cancelled=%u secret_cleared=%u scope=SM-native-context-subset-not-all-SMP irq=0\r\n",
            parent_auth.generation,sq->pair_captured,sq->pair_checked,sq->pair_cancelled,
            sq->pair_release_entries,sq->pair_release_returns,sq->pair_release_pending,
            sq->handle_captured,sq->handle_checked,sq->handle_cancelled,sq->secret_cleared);
        ws63_native_hci_event_get_stats(sq);
        osal_printk("[AUDIOCTRL] SECURITY_HCI_EVENT_RETIRED version=1 generation=%u submitted=%u executed=%u cancelled=%u rejected=%u pending=%u high=%u failures=%u stale=%u producer=%ld consumer=%ld capacity=20 scope=boot-internal-event-custody-not-producer-fence irq=0\r\n",
            parent_auth.generation,sq->submitted,sq->executed,sq->cancelled,sq->rejected,sq->pending,sq->high,sq->failures,sq->stale,sq->producer_tid,sq->consumer_tid);
        osal_printk("[AUDIOCTRL] SECURITY_HCI_CONTEXT_RETIRED version=1 generation=%u captured=%u checked=%u cancelled=%u scope=boot-encrypt-change-enqueue-to-dispatch-not-future-fence irq=0\r\n",
            parent_auth.generation,sq->handle_captured,sq->handle_checked,sq->handle_cancelled);
        ws63_native_security_node_get_stats(&report.node);
        osal_printk("[AUDIOCTRL] SECURITY_HCI_NODE_RETIRED version=1 generation=%u allocated=%u issued=%u freed=%u allocation_failed=%u pending=%u high=%u faults=%u capacity=20 scope=selected-native-node-free-return-not-future-fence irq=0\r\n",
            parent_auth.generation,report.node.allocated,report.node.issued,report.node.freed,report.node.allocation_failed,
            report.node.pending,report.node.high,report.node.faults);
        static ws63_native_crypto_worker_stats worker;ws63_native_crypto_worker_get_stats(&worker);
        osal_printk("[AUDIOCTRL] SECURITY_CRYPTO_WORKER_RETIRED version=1 generation=%u requested=%u allocated=%u create_failed=%u deleted=%u already_gone=%u freed=%u pending=%u faults=%u rejected=%u last_delete=%u last_free=%u serial=%u owner=%ld scope=boot-worker-handle-not-engine-or-future-fence irq=0\r\n",
            parent_auth.generation,worker.requested,worker.allocated,worker.create_failed,worker.deleted,
            worker.already_gone,worker.freed,worker.pending,worker.faults,worker.rejected,
            worker.last_delete,worker.last_free,worker.serial,worker.owner_tid);
        static ws63_native_crypto_tasks_stats tasks;ws63_native_crypto_tasks_get_stats(&tasks);
        osal_printk("[AUDIOCTRL] SECURITY_CRYPTO_TASKS_RETIRED version=1 generation=%u requested=%u allocated=%u published=%u completed=%u cancelled=%u abandoned=%u freed=%u allocation_failed=%u pending=%u high=%u producing=%u callbacks=%u notifications=%u cancel_requests=%u deferred=%u rejected=%u faults=%u serial=%u producer=%ld consumer=%ld queue=%u state=%u triggered=%u capacity=8 scope=boot-RAM80-task-not-AES-or-message-fence irq=0\r\n",
            parent_auth.generation,tasks.requested,tasks.allocated,tasks.published,tasks.completed,tasks.cancelled,
            tasks.abandoned,tasks.freed,tasks.allocation_failed,tasks.pending,tasks.high,tasks.producing,tasks.callbacks,
            tasks.notifications,tasks.cancel_requests,tasks.deferred,tasks.rejected,tasks.faults,tasks.serial,
            tasks.producer_tid,tasks.consumer_tid,tasks.queue_count,tasks.state,tasks.triggered);
        static ws63_native_aes_tasks_stats at;ws63_native_aes_tasks_get_stats(&at);
        osal_printk("[AUDIOCTRL] SECURITY_AES_TASKS_RETIRED version=1 generation=%u requested=%u allocated=%u allocation_failed=%u published=%u completed=%u cancelled=%u abandoned=%u freed=%u pending=%u producing=%u high=%u callbacks=%u irq_calls=%u empty_irqs=%u cancel_requests=%u deferred=%u init_calls=%u binds=%u resets=%u deinits=%u rejected=%u faults=%u serial=%u bound=%u owner=%ld scope=boot-AES64-task-not-message-or-future-fence irq=0\r\n",
            parent_auth.generation,at.requested,at.allocated,at.allocation_failed,at.published,at.completed,at.cancelled,
            at.abandoned,at.freed,at.pending,at.producing,at.high,at.callbacks,at.irq_calls,at.empty_irqs,
            at.cancel_requests,at.deferred,at.init_calls,at.binds,at.resets,at.deinits,at.rejected,at.faults,at.serial,at.bound,at.owner_tid);
        static ws63_native_task_heap_stats th;ws63_native_task_heap_get_stats(&th);
        osal_printk("[AUDIOCTRL] SECURITY_CRYPTO_TASK_HEAP_RETIRED version=1 generation=%u ram_calls=%u ram_freed=%u ram_failed=%u ram_blocked=%u ram_irq=%u ram_last=%u aes_calls=%u aes_freed=%u aes_failed=%u aes_blocked=%u aes_irq=%u aes_last=%u pending=%u faults=%u scope=boot-task-kernel-return-and-native-loans-not-future-fence irq=0\r\n",
            parent_auth.generation,th.ram.calls,th.ram.freed,th.ram.failed,th.ram.blocked,th.ram.irq,th.ram.last_result,
            th.aes.calls,th.aes.freed,th.aes.failed,th.aes.blocked,th.aes.irq,th.aes.last_result,th.pending,th.faults);
        static ws63_native_host_mp_stats mp;ws63_native_host_mp_get_stats(&mp);
        osal_printk("[AUDIOCTRL] SECURITY_HOST_MP_RETIRED version=1 generation=%u init_calls=%u init_returns=%u free_calls=%u free_returns=%u allocated=%u retired=%u kernel_calls=%u kernel_freed=%u kernel_failed=%u last_kernel=%u pending=%u checks=%u busy=%u faults=%u serial=%u phase=%u prefix=%u cache_state=%u owner=%ld scope=boot-Host-MP-kernel-return-not-ROM-or-future-fence irq=0\r\n",
            generation,mp.init_calls,mp.init_returns,mp.free_calls,mp.free_returns,mp.allocated,mp.retired,
            mp.kernel_calls,mp.kernel_freed,mp.kernel_failed,mp.last_kernel,mp.pending,mp.checks,mp.busy,
            mp.faults,mp.serial,mp.phase,mp.prefix,mp.cache_state,mp.owner_tid);
        static ws63_native_ecc_boundary_stats eb;ws63_native_ecc_boundary_get_stats(&eb);
        osal_printk("[AUDIOCTRL] SECURITY_ECC_BOUNDARY_RETIRED version=1 generation=%u init_calls=%u binds=%u submissions=%u submit_returns=%u done_calls=%u done_returns=%u producing=%u completing=%u checks=%u quiet=%u busy=%u context_errors=%u faults=%u max_queued=%u queue=%u state=%u scratch=%u bound=%u table_bound=%u owner=%ld scope=native-ECC-loans-and-snapshot-not-kernel-or-future-fence irq=0\r\n",
            generation,eb.init_calls,eb.binds,eb.submissions,eb.submit_returns,eb.done_calls,eb.done_returns,
            eb.producing,eb.completing,eb.checks,eb.quiet,eb.busy,eb.context_errors,eb.faults,eb.max_queued,
            eb.queue_count,eb.state,eb.scratch,eb.bound,eb.table_bound,eb.owner_tid);
        static ws63_native_crypto_epoch_stats ce;ws63_native_crypto_epoch_get_stats(&ce);
        osal_printk("[AUDIOCTRL] SECURITY_CRYPTO_EPOCH_RETIRED version=1 generation=%u acb=%u phase=%u binds=%u closed=%u retired=%u admitted=%u unscoped=%u foreign=%u denied=%u callbacks=%u callback_blocked=%u faults=%u owner=%ld scope=parent-KDF-admission-not-full-native-generation-fence irq=0\r\n",
            ce.generation,ce.acb,ce.phase,ce.binds,ce.closed,ce.retired,ce.admitted,ce.unscoped,ce.foreign,ce.denied,
            ce.callbacks,ce.callback_blocked,ce.faults,ce.owner_tid);
        static ws63_native_crypto_messages_stats cm;ws63_native_crypto_messages_get_stats(&cm);
        osal_printk("[AUDIOCTRL] SECURITY_CRYPTO_MESSAGES_RETIRED version=1 generation=%u enrolled=%u redispatched=%u handlers=%u exceptions=%u framework_free=%u freed=%u retained=%u free_failed=%u rejected=%u faults=%u pending=%u high=%u serial=%u dispatch_calls=%u dispatching=%u freeing=%u queue=%u selected=%u scans=%u scan_incomplete=%u last_free=%u owner=%ld capacity=20 scope=boot-native-dispatch-and-kernel-free-not-future-fence irq=0\r\n",
            parent_auth.generation,cm.enrolled,cm.redispatched,cm.handlers,cm.exceptions,cm.framework_free,cm.freed,
            cm.retained,cm.free_failed,cm.rejected,cm.faults,cm.pending,cm.high,cm.serial,cm.dispatch_calls,
            cm.dispatching,cm.freeing,cm.queue_count,cm.queue_selected,cm.scans,cm.scan_incomplete,cm.last_free,cm.owner_tid);
        static ws63_native_aes_quiet_stats aes;ws63_native_aes_quiet_get_stats(&aes);
        osal_printk("[AUDIOCTRL] SECURITY_AES_NATIVE_SNAPSHOT version=2 generation=%u checks=%u quiet=%u busy=%u invalid=%u uninitialized=%u context_errors=%u faults=%u max_queued=%u queue=%u state=%u callback_bound=%u table_bound=%u scope=queue-state-and-tasks-not-engine-or-message-fence irq=0\r\n",
            parent_auth.generation,aes.checks,aes.quiet,aes.busy,aes.invalid,aes.uninitialized,aes.context_errors,
            aes.faults,aes.max_queued,aes.queue_count,aes.state,aes.callback_bound,aes.table_bound);
        osal_printk("[AUDIOCTRL] PARENT_MATERIAL_RETIRED generation=%u fault=%d cleared=%u scope=private-copy-only irq=0\r\n",
            parent_auth.generation,parent_auth.material.fault,(unsigned)ws63_parent_crypto_cleared(&parent_auth.material));
        osal_printk("[AUDIOCTRL] PARENT_AUTH_RETIRED generation=%u fault=%d notification_error=%u scope=adapter-not-full-SM irq=0\r\n",
            parent_auth.generation,parent_auth.fault,parent_auth.notification_error);
#ifdef WS63_AUDIO_VENDOR_RECEIPT
        if(parent_auth.generation==1 && ws63_parent_crypto_cleared(&parent_auth.material))
            ws63_rf_proof_retire();
#endif
    }
#ifdef WS63_AUDIO_PCM_1440_SESSION
    /* Heavy diagnostics only after real security queues/timers are retired.
     * They neither gate retirement nor erase its fault or restart the stream. */
    if(r==AUDIO_OK)(void)audio_service_session_rx_events_report(generation);
#endif
    return r;
}
#endif
static void connection(uint16_t id,const sle_addr_t *address,sle_acb_state_t state,sle_pair_state_t pair,sle_disc_reason_t reason)
{
    (void)pair;
#ifdef WS63_FIXED_DISCOVERY_TIMEOUT
    unsigned discovery_key=osal_irq_lock();fixed_discovery_disarm();osal_irq_restore(discovery_key);
#endif
#ifdef WS63_AUDIO_DEVICE_SERVER
    if(!device_server_connection(id,address,state,reason)) {control_event_ready();return;}
#elif defined(WS63_AUDIO_DEVICE_DISCOVERY) && !defined(WS63_AUDIO_DEVICE_CONNECT)
    if(state==SLE_ACB_STATE_CONNECTED) {
        ws63_device_discovery_connection_seen();control_event_ready();return;
    }
#endif
#ifdef WS63_AUDIO_DEVICE_CONNECT
    unsigned candidate_key=osal_irq_lock();
    int matching=address && !address->type && !memcmp(address->addr,pcm_peer,6);
    int intended=matching && (device_connect.phase==4 ||
        (device_connect.phase==3 && device_connect.requesting));
    /* Same address alone cannot make a pre-request or rejected-request event
     * belong to this attempt. Preserve the watch/discovery fault evidence;
     * never publish that parent into normal SSAP/PCM connection metadata. */
    if(matching && !intended && state==SLE_ACB_STATE_CONNECTED)device_connect.error=AUDIO_E_STATE;
    if(intended && state==SLE_ACB_STATE_CONNECTED) {
        if(device_connect.parent_down || (device_connect.parent_seen && device_connect.parent!=id))device_connect.error=AUDIO_E_STALE;
        else {
            if(!device_connect.parent_seen)device_connect.callback_us=uapi_tcxo_get_us();
            device_connect.parent_seen=1;device_connect.parent=id;
        }
        if(device_connect.callbacks!=UINT32_MAX)++device_connect.callbacks;else device_connect.error=AUDIO_E_RESOURCE;
    }
    if(intended && state==SLE_ACB_STATE_DISCONNECTED) {
        if(device_connect.parent_seen && device_connect.parent!=id)device_connect.error=AUDIO_E_STALE;
        else device_connect.parent_down=1;
    }
    int invalid_parent=device_connect.error!=AUDIO_OK;
    osal_irq_restore(candidate_key);
    if(invalid_parent || !intended) {
        if(state==SLE_ACB_STATE_CONNECTED){ws63_device_discovery_connection_seen();control_event_ready();}
        else if(invalid_parent)control_event_ready();
        return;
    }
#endif
#ifdef WS63_AUDIO_PCM_SESSION
    if(!address || address->type || memcmp(address->addr,pcm_peer,6))return;
    parent_entry_mark(PE_CONNECTION,id,state,reason);
#endif
#ifdef WS63_AUDIO_SERVICE_PROPERTIES
    if(state==SLE_ACB_STATE_CONNECTED || state==SLE_ACB_STATE_DISCONNECTED) {
        audio_result r=audio_service_properties_post_connection(id,state==SLE_ACB_STATE_CONNECTED,generation);
        if(r!=AUDIO_OK)property_connection_error=r;
    }
#endif
    unsigned k=osal_irq_lock(); mailbox.conn_id=id;
    if(address) mailbox.peer=*address;
    if(state==SLE_ACB_STATE_CONNECTED) {
#ifdef WS63_AUDIO_PCM_RECOVERY
        if(!mailbox.connected) {
            if(connection_serial==UINT32_MAX)connection_serial_fault=1;
            else ++connection_serial;
        }
#endif
        mailbox.connected=1;
    }
    if(state==SLE_ACB_STATE_DISCONNECTED) { mailbox.connected=0; mailbox.down=1; }
    osal_irq_restore(k);
    if(state==SLE_ACB_STATE_CONNECTED || state==SLE_ACB_STATE_DISCONNECTED)control_event_ready();
#ifdef WS63_AUDIO_DEVICE_SERVER
    if(osal_in_interrupt())return; /* copied facts only; deferred handoff logs */
#endif
    osal_printk("[AUDIOCTRL] CONNECTION id=%u state=%u reason=%u irq=%d\r\n",id,state,reason,osal_in_interrupt());
#ifdef WS63_AUDIO_SERVICE_PROPERTIES
    osal_printk("[AUDIOCTRL] CONNECTION_CONTEXT producer_tid=%ld generation=%u queued_error=%d irq=%d\r\n",osal_get_current_tid(),generation,property_connection_error,osal_in_interrupt());
#endif
}
static void info(uint8_t id,uint16_t conn,ssap_exchange_info_t *p,errcode_t status)
{
    unsigned k=osal_irq_lock();
    /* Pinned SDK channel-level exchange callbacks use ID0, not app ID1. */
    int current=id==0 && mailbox.connected && conn==mailbox.conn_id;
    if(current) { mailbox.info=1; mailbox.info_status=status; mailbox.mtu=p?(uint16_t)p->mtu_size:0; }
    osal_irq_restore(k);
#ifdef WS63_AUDIO_PCM_SESSION
    if(current)parent_entry_mark(PE_INFO,conn,status,p?(uint32_t)p->mtu_size:0);
#endif
    if(current)control_event_ready();
    osal_printk("[AUDIOCTRL] INFO client=%u conn=%u status=0x%x mtu=%u\r\n",id,conn,status,p?p->mtu_size:0);
}
static void server_info(uint8_t id,uint16_t conn,ssap_exchange_info_t *p,errcode_t status)
{
#ifdef WS63_AUDIO_QUERY_RESPONDER_PASSIVE_MTU
    /* The SDK owns p until return. Accept an early event, even before Host
     * stage4/5, only after the strict parent callback established its owner. */
    unsigned k=osal_irq_lock();
    int current=id==0 && device_server.seen && !device_server.down && pcm_watch &&
        conn==device_server.parent;
    if(!current) {
        if(responder_mtu.foreign!=UINT32_MAX)++responder_mtu.foreign;
    } else {
        uint32_t mtu=p?p->mtu_size:0;
        uint16_t version=p?p->version:0;
        if(!responder_mtu.events) {
            responder_mtu.generation=generation;responder_mtu.conn=conn;responder_mtu.status=status;
            responder_mtu.present=p!=NULL;responder_mtu.mtu=mtu;responder_mtu.version=version;
        } else if(responder_mtu.status!=status || responder_mtu.present!=(p!=NULL) ||
                  responder_mtu.mtu!=mtu || responder_mtu.version!=version)responder_mtu.conflict=1;
        if(responder_mtu.events!=UINT32_MAX)++responder_mtu.events;
    }
    osal_irq_restore(k);
#else
    (void)p;
    osal_printk("[AUDIOCTRL] SERVER_INFO server=%u conn=%u status=0x%x\r\n",id,conn,status);
    unsigned k=osal_irq_lock();int current=id==0 && mailbox.connected && conn==mailbox.conn_id && !status;
    if(current)mailbox.server_info=1;
    osal_irq_restore(k);
#endif
    if(current)control_event_ready();
}
static void service(uint8_t id,uint16_t conn,ssapc_find_service_result_t *p,errcode_t status)
{
    unsigned k=osal_irq_lock();int current=id==0 && mailbox.connected && conn==mailbox.conn_id;osal_irq_restore(k);
    if(!current)return; /* reject before either peer cache sees the callback */
#ifdef WS63_AUDIO_SERVICE_PROPERTIES
    audio_service_properties_service(p,status);
#endif
#ifdef WS63_AUDIO_SERVICE_DB
    audio_service_catalog_service(p,status);
#else
    (void)p;
#endif
    k=osal_irq_lock(); if(!status) ++mailbox.services; osal_irq_restore(k); }
static void discovery(uint8_t id,uint16_t conn,ssapc_find_structure_result_t *p,errcode_t status)
{
#ifdef WS63_AUDIO_SERVICE_PROPERTIES
    audio_service_properties_discovered(id,conn,p,status);
#endif
    (void)p;
    unsigned k=osal_irq_lock();
    int current=id==0 && mailbox.connected && conn==mailbox.conn_id && p && p->type==SSAP_FIND_TYPE_PRIMARY_SERVICE;
    if(current)
        { mailbox.discovery=1; mailbox.discovery_status=status; }
    osal_irq_restore(k);
    if(current)control_event_ready();
    osal_printk("[AUDIOCTRL] DISCOVERY client=%u conn=%u status=0x%x\r\n",id,conn,status);
}
#ifdef WS63_AUDIO_QUERY_SOURCE_CONFIG
extern unsigned gle_sm_link_is_authenticated(uint16_t);
extern unsigned gle_sm_link_is_encrypted(uint16_t);
static int query_source_authorized(void)
{
    if(osal_in_interrupt())return 0;
    unsigned key=osal_irq_lock();
    int serving=stage==16;
#ifdef WS63_AUDIO_QUERY_MEDIA
    /* After attaching, the same authenticated binding owns START through
     * RELEASE. Terminal, failed and disconnected attempts never reopen it. */
    serving|=stage==8 && pcm_attached && (attempt_acquired&ACQUIRED_CHANNEL);
#endif
    int authorized=serving && device_server.seen && !device_server.down &&
        mailbox.connected && !mailbox.down && device_server.parent==mailbox.conn_id &&
        ws63_native_llcp_parent_alive(native_acb,generation) &&
        gle_sm_link_is_authenticated(native_acb)==1 && gle_sm_link_is_encrypted(native_acb)==1;
#ifdef WS63_AUDIO_QUERY_NATIVE_AUTH
    authorized=authorized && parent_auth.generation==generation && parent_auth.state==WS63_AUTH_CONFIRMED;
#endif
    osal_irq_restore(key);
    return authorized;
}
#ifdef WS63_AUDIO_QUERY_NATIVE_AUTH
static void llcp_event(void *,uint32_t,ws63_llcp_event,uint16_t,const audio_iob_wire *,audio_result);
static bool query_native_auth_is_initiator(void)
{
#ifdef WS63_AUDIO_QUERY_NATIVE_OPEN
    return WS63_AUDIO_PCM_CLIENT_RADIO_ROLE && audio_control_expected_role(WS63_AUDIO_CONTROL_NODE)==0;
#else
    return false;
#endif
}
static __attribute__((noinline)) audio_result query_native_auth_start(uint16_t conn)
{
    audio_result r=ws63_parent_auth_begin(&parent_auth,query_native_auth_is_initiator(),uapi_tcxo_get_us());
    if(r==AUDIO_OK)
        osal_printk("[AUDIOCTRL] QUERY_NATIVE_AUTH_ARMED generation=%u conn=%u acb=%u auth=%u enc=%u protection=%u initiator=%u irq=0\r\n",
            generation,conn,native_acb,parent_auth.initial_authenticated,parent_auth.encrypted,parent_auth.protection,
            parent_auth.initiator);
    return r;
}
static __attribute__((noinline)) audio_result query_native_auth_arm(uint16_t conn,const sle_addr_t *address)
{
    if(!(attempt_acquired&ACQUIRED_LLCP)) {
        audio_result r=ws63_native_llcp_bind_peer(address->addr,generation,llcp_event,NULL,&native_acb,&native_role);
        if(r!=AUDIO_OK)return r;
        attempt_acquired|=ACQUIRED_LLCP;
        osal_printk("[AUDIOCTRL] LLCP_BOUND acb=%u role=%u generation=%u host_tid=%ld\r\n",
            native_acb,native_role,generation,osal_get_current_tid());
        if(!requested_radio_role())return AUDIO_E_STATE;
    }
    if(parent_auth.state==WS63_AUTH_IDLE) {
        audio_result r=ws63_parent_auth_arm_before_media(&parent_auth,conn,native_acb,generation,address);
        if(r!=AUDIO_OK)return r;
#ifdef WS63_AUDIO_PARENT_FRESH_PAIR
        if(parent_auth.initial_authenticated)return AUDIO_E_SECURITY;
#endif
    }
    /* With reversed radio roles the G starts after MTU and before the audio
     * service owner is bound, while the pre-media security gate is empty. */
    return query_native_auth_is_initiator()?AUDIO_OK:query_native_auth_start(conn);
}
#ifdef WS63_AUDIO_PARENT_PROTECTION_PROBE
/* One cold peer, no media admission. Stage 17 never enters service-owner
 * stages 16/8 or marks an authentication object CONFIRMED. The SDK remains
 * the sole pairing owner. Record the actual controls independently of the
 * mode reported by its callbacks, including negative observations. */
static struct {
    uint32_t n,changes,busy,span;
    uint64_t first_ms;
    uint16_t first,selector,last,latest;
    unsigned authenticated,encrypted;
} mode_probe;

static __attribute__((noinline)) void probe_parent_mode(uint16_t conn,unsigned down,unsigned connected,uint64_t t)
{
    ws63_parent_auth *a=&parent_auth;
    if(t>=deadline) { fail("parent_probe_timeout",(unsigned)AUDIO_E_TIMEOUT);return; }
    if(a->generation!=generation || a->acb!=native_acb || a->connection!=conn ||
       a->initiator || native_role!=1 || a->peer.type || memcmp(a->peer.addr,pcm_peer,6) ||
       pcm_attached || attempt_acquired!=ACQUIRED_LLCP) {
        fail("parent_probe_owner",(unsigned)AUDIO_E_STATE);return;
    }
    if(!down && connected) {
        unsigned k=osal_irq_lock();
        if(mailbox.connected && !mailbox.down && a->state==WS63_AUTH_WAITING &&
           a->auth_seen && !a->auth_status && a->pair_seen && !a->pair_status &&
           !a->notification_error && !a->foreign_callbacks) {
            uint16_t p=0,s=0;
            audio_result r=ws63_native_parent_control(native_acb,generation,&p,&s);
            if(r==AUDIO_OK) {
                if(!mode_probe.n) {
                    mode_probe.first_ms=t;mode_probe.first=p;mode_probe.selector=s;
                } else if(p!=mode_probe.last || s!=mode_probe.latest)++mode_probe.changes;
                ++mode_probe.n;mode_probe.last=p;mode_probe.latest=s;
                mode_probe.span=(uint32_t)(t-mode_probe.first_ms);
                mode_probe.authenticated=gle_sm_link_is_authenticated(native_acb);
                mode_probe.encrypted=gle_sm_link_is_encrypted(native_acb);
            } else ++mode_probe.busy;
        }
        osal_irq_restore(k);return;
    }
    if(!down || connected)return;
    /* Cancel the never-authorized media gate only after the real link is
     * down. Release through the existing LLCP, SSAP and security fences. */
    if(a->state==WS63_AUTH_WAITING)(void)ws63_parent_auth_cancel(a);
    retire_prehost_control(conn);
    if(!fault_control_retired || parent_auth_retired()!=AUDIO_OK)return;
    stage=98;
    osal_printk("[AUDIOCTRL] PARENT_MODE version=1 gen=%u conn=%u acb=%u n=%u span_ms=%u first=%u last=%u selector=%u end=%u changes=%u busy=%u auth=%u enc=%u irq=0\r\n",
        generation,conn,native_acb,mode_probe.n,mode_probe.span,mode_probe.first,mode_probe.last,
        mode_probe.selector,mode_probe.latest,mode_probe.changes,mode_probe.busy,
        mode_probe.authenticated,mode_probe.encrypted);
    osal_printk("[AUDIOCTRL] PARENT_MODE_END gen=%u pair=%u auth=%u cipher=%u kdf=%u indicated=%u invalid=%u foreign=%u retired=%u cleared=%u gate=%d attached=%u irq=0\r\n",
        generation,a->pair_seen,a->auth_seen,a->crypto_algo,a->key_deriv_algo,a->integr_chk_ind,
        a->notification_error,a->foreign_callbacks,a->state==WS63_AUTH_RETIRED,
        (unsigned)ws63_parent_crypto_cleared(&a->material),a->fault,pcm_attached);
}
#endif
#endif
#ifdef WS63_AUDIO_QUERY_NATIVE_PARENT
static __attribute__((noinline)) void query_native_parent(uint16_t conn)
{
    static uint32_t observed_generation;
    if(observed_generation==generation || !query_source_authorized())return;
    audio_pcm_format format;
    audio_result r=audio_service_session_configured_pair(lcid,generation,&format,NULL);
    if(r!=AUDIO_OK)return;
    ws63_iob_parent parent;
    r=ws63_native_llcp_parent(native_acb,generation,&parent);
    if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE || !query_source_authorized())return;
    observed_generation=generation;
    if(r!=AUDIO_OK) {
        osal_printk("[AUDIOCTRL] QUERY_NATIVE_PARENT_UNAVAILABLE generation=%u conn=%u acb=%u result=%d irq=0\r\n",
            generation,conn,native_acb,r);
        return;
    }
    osal_printk("[AUDIOCTRL] QUERY_NATIVE_PARENT version=1 generation=%u conn=%u acb=%u role=%u interval=%u sequence=%u"
        " duration88=%u duration92=%u timeout=%u protection=%u map_pending=%u pcm_us=%u pcm_bytes=%u irq=0\r\n",
        generation,conn,parent.acb,parent.reference.role,parent.reference.interval_ticks,parent.reference.sequence,
        parent.duration_88_ticks,parent.duration_92_ticks,parent.timeout_native,parent.protection,parent.map_pending,
        format.interval_us,format.sdu_bytes);
}
#endif
#ifdef WS63_AUDIO_QUERY_NATIVE_OPEN
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
static __attribute__((noinline)) audio_result query_vendor_b0(uint8_t group,uint8_t label)
{
    uint64_t t=uapi_tcxo_get_us();
    if(vendor_b0_probe.token.serial) {
        if(vendor_b0_probe.released)return AUDIO_OK;
        if(vendor_b0_probe.acked) {
            audio_result r=ws63_native_llcp_release_owned(native_acb,&vendor_b0_probe.token);
            if(r==AUDIO_OK)vendor_b0_probe.released=1;
            return r;
        }
        return t>=vendor_b0_probe.deadline?AUDIO_E_TIMEOUT:AUDIO_E_BUSY;
    }
    if(!vendor_b0_probe.deadline) {
        if(!t || t>UINT64_MAX-2000000u)return AUDIO_E_DATA;
        vendor_b0_probe.deadline=t+2000000u;
        vendor_b0_probe.group=group;vendor_b0_probe.label=label;
        uint32_t random_word=0;
        for(unsigned attempt=0;attempt<16;++attempt) {
            if(uapi_drv_cipher_trng_get_random(&random_word))return AUDIO_E_RESOURCE;
            uint32_t pid=random_word&0xffffffu;
            if(pid && audio_iob_syncword_validate(pid,0)==AUDIO_OK) {
                vendor_b0_probe.pid=pid;
                break;
            }
        }
        if(!vendor_b0_probe.pid || uapi_drv_cipher_trng_get_random(&vendor_b0_probe.crc_seed))
            return AUDIO_E_RESOURCE;
    }
    if(group!=vendor_b0_probe.group || label!=vendor_b0_probe.label)return AUDIO_E_STALE;
    audio_result r=ws63_native_llcp_vendor_b0_send(native_acb,generation,group,label,vendor_b0_probe.pid,
        vendor_b0_probe.crc_seed,vendor_b0_probe.deadline,&vendor_b0_probe.token);
    return r==AUDIO_E_NO_CREDIT?AUDIO_E_BUSY:r;
}
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
static __attribute__((noinline)) audio_result query_vendor_b2(void)
{
    if(vendor_b2_probe.map_released)return AUDIO_OK;
    const uint64_t now_us=uapi_tcxo_get_us();
    if(!now_us)return AUDIO_E_DATA;
    if(now_us>=vendor_b0_probe.deadline)return AUDIO_E_TIMEOUT;
    ws63_vendor_b2_tx *tx=&vendor_b2_probe.tx;
    if(!tx->token.serial) {
        audio_result r=ws63_native_llcp_initial_map_request(native_acb,generation);
        if(r==AUDIO_OK)r=ws63_native_llcp_vendor_b2_send(native_acb,&vendor_b0_probe.token,
            WS63_AUDIO_IOB_OPEN_LEAD_EVENTS,vendor_b0_probe.deadline,tx);
        return r==AUDIO_E_NO_CREDIT?AUDIO_E_BUSY:r;
    }
    if(!vendor_b2_probe.acked)return AUDIO_E_BUSY;
    if(!vendor_b2_probe.released) {
        audio_result r=ws63_native_llcp_release_owned(native_acb,&tx->token);
        if(r!=AUDIO_OK)return r;
        vendor_b2_probe.released=1;
    }
    audio_result r=ws63_native_llcp_open_map_release(native_acb,&tx->token);
    if(r==AUDIO_OK)vendor_b2_probe.map_released=1;
    return r;
}
#endif
#endif
static __attribute__((noinline)) audio_result query_native_open_arm(void)
{
    if(attempt_acquired&ACQUIRED_CHANNEL)return AUDIO_OK;
    if(!query_source_authorized() || parent_auth.state!=WS63_AUTH_CONFIRMED)return AUDIO_E_BUSY;
    const uint8_t expected=WS63_AUDIO_PCM_CLIENT_RADIO_ROLE ?
        audio_control_expected_role(WS63_AUDIO_CONTROL_NODE) : 1;
    if(native_role!=expected)return AUDIO_E_STATE;
    audio_pcm_format format;
#if defined(WS63_AUDIO_QUERY_VENDOR_CONTEXT) || defined(WS63_AUDIO_VENDOR_B0_PROBE)
    audio_as_sle_qos qos;
    audio_result r=audio_service_session_configured_pair(lcid,generation,&format,&qos);
#else
    audio_result r=audio_service_session_configured_pair(lcid,generation,&format,NULL);
#endif
    if(r!=AUDIO_OK)return r;
#ifdef WS63_AUDIO_QUERY_MEDIA
    if(format.interval_us!=10000 || format.sdu_bytes!=320)return AUDIO_E_UNSUPPORTED;
#endif
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
    if(format.interval_us!=10000 || format.sdu_bytes!=320)return AUDIO_E_UNSUPPORTED;
    /* A separate radio control probe. The SSAP owner is still responsible
     * for configuration, but no standard OPEN producer or media is armed. */
    r=query_vendor_b0(qos.set_id,qos.group_id);
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
    if(r==AUDIO_OK)vendor_b2_probe.result=r=query_vendor_b2();
#endif
    return r;
#else
    r=audio_service_session_channel_bind(native_acb,native_role);
    if(r==AUDIO_OK) {
        attempt_acquired|=ACQUIRED_CHANNEL;
#ifdef WS63_AUDIO_QUERY_VENDOR_CONTEXT
        r=ws63_native_llcp_vendor_arm(native_acb,generation,qos.set_id,qos.group_id,format.interval_us,format.sdu_bytes);
#ifdef WS63_AUDIO_QUERY_MEDIA
        /* The channel bit records ownership for rollback even on failure.
         * Never treat a partial arm as a successful retry on the next poll. */
        if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE)return AUDIO_E_STATE;
#endif
        if(r!=AUDIO_OK)return r;
#endif
        osal_printk("[AUDIOCTRL] QUERY_NATIVE_OPEN_ARMED generation=%u acb=%u role=%u pcm_us=%u pcm_bytes=%u irq=0\r\n",
            generation,native_acb,native_role,format.interval_us,format.sdu_bytes);
    }
    return r;
#endif
}
#endif
#endif
static uint8_t access_method(void *u,uint16_t handle)
{ (void)u;
#ifdef WS63_AUDIO_QUERY_SOURCE_CONFIG
    if(!query_source_authorized())return 0x0c;
#endif
#ifdef WS63_AUDIO_SERVICE_CONFIG
    return audio_service_session_access(handle);
#else
    return ws63_native_ssap_handle_exists(handle)?0x0c:0x04;
#endif
}
static uint8_t unsupported_method(void *u,uint16_t h,int cmd,const uint8_t *p,uint16_t n,uint8_t *reply,uint16_t *length)
{ (void)u;
#ifdef WS63_AUDIO_QUERY_SOURCE_CONFIG
    if(!query_source_authorized())return 0x0c;
#endif
#ifdef WS63_AUDIO_SERVICE_CONFIG
    return audio_service_session_method(h,cmd,p,n,reply,length);
#else
    (void)h;(void)cmd;(void)p;(void)n;(void)reply;(void)length; return 0x0c;
#endif
}
static void method_complete(void *u,uint32_t gen,uint16_t handle,audio_result result,uint8_t error,const uint8_t *p,uint16_t n)
{
    (void)u;(void)p;
#ifdef WS63_AUDIO_SERVICE_CONFIG
    if(handle!=0xffff) { audio_service_session_complete(gen,handle,result,error,p,n);return; }
#endif
    method_done=1; method_ok=gen==generation && handle==0xffff && result==AUDIO_E_DATA && error==4 && n==0 && !osal_in_interrupt();
    osal_printk("[AUDIOCTRL] METHOD_COMPLETE generation=%u handle=%u result=%d peer_error=%u len=%u expected_rejection=%u irq=%d\r\n",gen,handle,result,error,n,method_ok,osal_in_interrupt());
}
static void method_fault(void *u,audio_result result) { (void)u; fail("method_fault",(unsigned)result); }
static const audio_ssap_ops method_ops={NULL,NULL,NULL,access_method,unsupported_method,method_complete,method_fault};
static void log_hex(char *out,const uint8_t *bytes,unsigned length)
{
    static const char hex[]="0123456789abcdef";
    for(unsigned i=0;i<length;i++) {
        out[2*i]=hex[bytes[i]>>4];out[2*i+1]=hex[bytes[i]&15u];
    }
    out[2*length]=0;
}
static void log_parent(unsigned sample,const ws63_iob_parent *parent,audio_result prior)
{
    /* Task-local55 bytes; no shared scratch, IRQ lock or per-byte log calls.
     * A single native print removes application-created inter-record gaps;
     * it does not guarantee atomicity of every underlying console backend. */
    char peer[13],wire[21],sed[21];
    log_hex(peer,parent->peer,sizeof(parent->peer));
    log_hex(wire,parent->llcp_map,sizeof(parent->llcp_map));
    log_hex(sed,parent->sed_map,sizeof(parent->sed_map));
    const audio_radio_reference *r=&parent->reference;
    osal_printk("[AUDIOCTRL] PARENT sample=%u acb=%u generation=%u role=%u seq=%u interval=%u duration88=%u duration92=%u timeout_native=%u addr_type=%u peer=%s wire_map=%s sed_map=%s protection=%u map_pending=%u revalidated=1 prior_result=%d irq=%d\r\n",
        sample,parent->acb,r->generation,r->role,r->sequence,r->interval_ticks,
        parent->duration_88_ticks,parent->duration_92_ticks,parent->timeout_native,
        parent->address_type,peer,wire,sed,parent->protection,parent->map_pending,prior,osal_in_interrupt());
}
static void print_clock_reference(unsigned sample,const ws63_iob_parent *parent,
    const audio_radio_instant *target,uint32_t age_us,audio_result prior)
{
    const audio_radio_reference r=parent->reference;
    uint32_t instant=(r.remote_tick+800u)&AUDIO_RADIO_MASK;
    osal_printk("[AUDIOCTRL] CLOCK_REFERENCE sample=%u generation=%u role=%u seq=%u event=%u remote=%u local=%u fine=%u interval=%u age_us=%u instant=%u delay_us=37 projected=%u projected_fine=%u quality=uncalibrated irq=%d\r\n",
        sample,r.generation,r.role,r.sequence,r.event_count,r.remote_tick,r.local_tick,r.local_fine_us,
        r.interval_ticks,age_us,instant,target->coarse,target->fine_us,osal_in_interrupt());
    log_parent(sample,parent,prior);
}
/* Keep diagnostic scratch out of the control/OPEN caller's fixed stack frame. */
static __attribute__((noinline)) audio_result sample_clock_reference(unsigned sample)
{
    if(sample<1 || sample>2) return AUDIO_E_ARGUMENT;
    if(clock_samples>=sample) return AUDIO_OK;
    ws63_iob_parent parent;
    audio_result status=ws63_native_llcp_parent(native_acb,generation,&parent);
    if(status!=AUDIO_OK) return status;
    audio_radio_reference r=parent.reference,current;
    status=ws63_native_llcp_parent_validate(&parent,&current);
    if(status!=AUDIO_OK) return status;
    audio_result prior=sample==1?AUDIO_OK:ws63_native_llcp_parent_validate(&first_parent,&current);
    if(prior!=AUDIO_OK && prior!=AUDIO_E_STALE) return prior;
    uint32_t instant=(r.remote_tick+800u)&AUDIO_RADIO_MASK;
    uint64_t t=uapi_tcxo_get_us();audio_radio_instant target;
    status=audio_radio_project(&r,generation,t,instant,37,&target);
    if(status!=AUDIO_OK) return status;
    if(r.sequence<=clock_sequence) return AUDIO_E_BUSY;
    if(sample==1) first_parent=parent;
    clock_sequence=r.sequence;
    clock_samples=sample;
#ifdef WS63_AUDIO_PCM_SESSION
    control_clock_record *record=&clock_records[sample-1];
    record->parent=parent;record->target=target;record->age_us=(uint32_t)(t-r.observed_us);record->prior=prior;
    /* Separate actual coarse/TCXO capture; never substitute r.observed_us for
     * event time or alter normal media admission based on a diagnostic sample.
     * The private capture API itself enforces live task ownership/freshness. */
    record->task_clock_result=ws63_native_llcp_task_clock(native_acb,generation,&record->task_clock);
#else
    print_clock_reference(sample,&parent,&target,(uint32_t)(t-r.observed_us),prior);
    ws63_audio_control_log_map("MAP",sample);
#endif

    return AUDIO_OK;
}
#ifndef WS63_AUDIO_PCM_SESSION
static int clock_observation(unsigned sample)
{
    audio_result r=sample_clock_reference(sample);
    if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE) return 0;
    if(r!=AUDIO_OK) { fail("clock_observation",(unsigned)r);return 0; }
    return 1;
}
#else
/* Protocol commissioning starts from real service/Host binding. Neither an
 * observational reference comparison nor an invalid-handle transaction admits
 * media. Native OPEN/START still revalidate time, parent and resource ownership. */
static audio_result pcm_commission_begin(uint64_t t)
{
#ifdef WS63_AUDIO_QUERY_MEDIA
    if(stage!=16 || !query_source_authorized())return AUDIO_E_SECURITY;
#else
    if(stage!=6)return AUDIO_E_STATE;
#endif
    if(!bound || !pcm_attached || native_acb==UINT16_MAX)return AUDIO_E_STATE;
    clock_observe_at=t;clock_observe_deadline=t+2000;clock_observe_failed=0;
    clock_reported=0;clock_observe_error=AUDIO_OK;memset(clock_records,0,sizeof(clock_records));
    CONTROL_TIME(COMMISSION);
    stage=8;
#ifndef WS63_AUDIO_QUERY_MEDIA
    deadline=t+35000+audio_pcm_endpoint_duration_ms();
#endif
    osal_printk("[AUDIOCTRL] PCM_COMMISSION generation=%u scope=protocol-pending-not-started irq=0\r\n",generation);
    return AUDIO_OK;
}
#ifdef WS63_AUDIO_QUERY_MEDIA
/* Both APs already have their peer-supplied configuration. Bind the normal
 * follower once, before OPEN. Keep the original absolute responder deadline. */
static __attribute__((noinline)) audio_result query_media_attach(uint16_t conn,uint64_t t)
{
    const unsigned required=ACQUIRED_SSAP|ACQUIRED_CATALOG|ACQUIRED_PROPERTIES|
        ACQUIRED_LLCP|ACQUIRED_SESSION|ACQUIRED_CHANNEL;
    if(stage!=16 || !bound || pcm_attached || native_acb==UINT16_MAX || native_role!=1 ||
       (attempt_acquired&required)!=required)return AUDIO_E_STATE;
    if(!t || t>=deadline)return AUDIO_E_TIMEOUT;
    if(!query_source_authorized())return AUDIO_E_SECURITY;
    audio_result r=audio_service_session_parent_prepare(conn,AUDIO_WS63_PCM_DEFAULT_PERIOD_US);
    if(r!=AUDIO_OK)return r;
    if(!query_source_authorized())return AUDIO_E_SECURITY;
    r=audio_ws63_host_attach(native_role,0);
    if(r!=AUDIO_OK)return r==AUDIO_E_BUSY?AUDIO_E_STATE:r;
    pcm_attached=1; /* subsequent failures go through the real Host retirement */
    r=audio_pcm_endpoint_attach(generation);
    if(r!=AUDIO_OK)return r==AUDIO_E_BUSY?AUDIO_E_STATE:r;
    return pcm_commission_begin(t);
}
#endif
/* Bounded, task-only observer. Missing evidence is reported, never substituted
 * for a successful sample and never allowed to stop/retry a business session. */
static void pcm_clock_observe(uint64_t t)
{
    if(stage!=8 || !pcm_attached || clock_samples>=2 || clock_observe_failed ||
       t<clock_observe_at || osal_in_interrupt()) return;
    audio_result r=t>=clock_observe_deadline?AUDIO_E_TIMEOUT:sample_clock_reference(clock_samples+1);
    if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE) { clock_observe_at=t+10;return; }
    if(r!=AUDIO_OK) {
        clock_observe_failed=1;
        clock_observe_error=r;
        return;
    }
    clock_observe_at=t+1000;clock_observe_deadline=clock_observe_at+2000;
}
static void pcm_clock_report(void)
{
    if(clock_reported || osal_in_interrupt() ||
       audio_service_session_media_quiescent(generation)!=AUDIO_OK) return;
    clock_reported=1;
    osal_printk("[AUDIOCTRL] CLOCK_REPORT generation=%u samples=%u error=%d scope=deferred-after-media-quiet irq=0\r\n",generation,clock_samples,clock_observe_error);
    for(unsigned i=0;i<clock_samples && i<2;i++) {
        const control_clock_record *r=&clock_records[i];
        print_clock_reference(i+1,&r->parent,&r->target,r->age_us,r->prior);
        const ws63_radio_task_sample *c=&r->task_clock;
        osal_printk("[AUDIOCTRL] CLOCK_TASK sample=%u generation=%u role=%u result=%d local_tick=%u before_us=%llu after_us=%llu resolution_us=125 quality=uncalibrated irq=0\r\n",
            i+1,r->parent.reference.generation,r->parent.reference.role,r->task_clock_result,c->local_tick,
            (unsigned long long)c->before_us,(unsigned long long)c->after_us);
        osal_printk("[AUDIOCTRL] CLOCK_TASK_REFERENCE sample=%u generation=%u seq=%u event=%u remote=%u local=%u fine=%u interval=%u observed_us=%llu mapped=%u mapped_fine=%u irq=0\r\n",
            i+1,c->reference.generation,c->reference.sequence,c->reference.event_count,c->reference.remote_tick,
            c->reference.local_tick,c->reference.local_fine_us,c->reference.interval_ticks,
            (unsigned long long)c->reference.observed_us,c->remote.coarse,c->remote.fine_us);
    }
    if(clock_observe_failed)
        osal_printk("[AUDIOCTRL] CLOCK_OBSERVATION sample=%u result=%d generation=%u scope=diagnostic-only irq=0\r\n",clock_samples+1,clock_observe_error,generation);
}
#endif
static void log_map(const char *tag,unsigned sample,uint32_t revision,int selected)
{
    ws63_native_map_snapshot map={0};
    audio_result mr=selected?ws63_native_llcp_map_revision(native_acb,generation,revision,&map):
        ws63_native_llcp_map_snapshot(native_acb,generation,&map);
    osal_printk("[AUDIOCTRL] %s sample=%u result=%d generation=%u revision=%u instant=%u queued=%u refreshed=%u pre=%u effective=%u acked=%u late=%u failed=%u approved=%u seen_pre=%u seen_effective=%u old=",
        tag,sample,mr,map.generation,map.revision,map.instant,map.queued,map.refreshed,map.pre,map.effective,
        map.acked,map.late,map.failed,map.approved,map.seen_pre,map.seen_effective);
    for(unsigned i=0;i<10;i++) osal_printk("%02x",map.old_map[i]);
    osal_printk(" new=");
    for(unsigned i=0;i<10;i++) osal_printk("%02x",map.new_map[i]);
    osal_printk(" scope=native-transaction-not-child-map irq=%d\r\n",osal_in_interrupt());

}
void ws63_audio_control_log_map(const char *tag,unsigned sample) { log_map(tag,sample,0,0); }
void ws63_audio_control_log_map_selected(const char *tag,unsigned sample,unsigned revision)
{ log_map(tag,sample,revision,1); }
/* Read-only native helper ABI cross-check before discovery/connect; no SED
 * programming, radio admission or simulated peer success. Kept in the explicit
 * control-test build, never the normal PCM entry. */
extern void evt_task_gle_generate_access_addr(uint32_t pid,uint8_t standard_frame,uint32_t *out);
static int syncword_audit(void)
{
    uint32_t state=0x38636301u,hash=2166136261u;unsigned mismatch=0,rejected=0;
    for(unsigned n=0;n<256;n++) {
        state^=state<<13;state^=state>>17;state^=state<<5;
        uint32_t pid=n==0?0:n==1?0xffffffu:n<26?1u<<(n-2):state&0xffffffu;
        for(uint8_t frame=0;frame<2;frame++) {
            uint32_t native[2]={0,0},expected[2];
            evt_task_gle_generate_access_addr(pid,frame,native);
            if(audio_iob_syncword_encode(pid,frame,expected)!=AUDIO_OK || memcmp(native,expected,sizeof(native))) ++mismatch;
            for(unsigned word=0;word<2;word++) for(unsigned byte=0;byte<4;byte++)
                hash=(hash^((native[word]>>(byte*8))&255u))*16777619u;
            if(!frame && audio_iob_syncword_validate(pid,frame)!=AUDIO_OK) ++rejected;
        }
    }
    osal_printk("[AUDIOCTRL] SYNCWORD vectors=512 hash=%08x rejected_fsk=%u mismatch=%u irq=%d scope=local-ABI\r\n",hash,rejected,mismatch,osal_in_interrupt());
    if(mismatch || osal_in_interrupt()) { fail("syncword_abi",mismatch);return 0; }
    return 1;
}
#if !defined(WS63_AUDIO_IOB_ESTABLISH) && !defined(WS63_AUDIO_SERVICE_CHANNEL)
static audio_iob_wire iob_candidate(uint32_t instant)
{
    audio_iob_wire w={0};w.set_id=1;w.group_id=1;w.instant=instant;
    w.group_interval=80;w.event_interval=80;w.intra_us=125;w.inter_us=125;w.events=1;
    w.slot=4;w.receiver_order=1;w.first_id=w.second_id=0x123456;
    w.first_pilot=w.second_pilot=3;w.first_sdu=w.second_sdu=320;
    w.first_period_us=w.second_period_us=10000;w.first_pdu=w.second_pdu=320;
    w.first_max_time=w.second_max_time=24;w.first_new_packets=w.second_new_packets=1;
    w.first_flush=w.second_flush=1;w.first_crc=w.second_crc=0x555555;
    w.first_feedback=26;w.second_feedback=7;return w;
}
static int iob_wire_record(const char *direction,const audio_iob_wire *w)
{
    uint8_t bytes[56];size_t length=0;
    if(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,w,bytes,sizeof(bytes),&length)!=AUDIO_OK) return 0;
    /* Bounded control payload capture, never per-frame PCM logging. */
    osal_printk("[AUDIOCTRL] IOB_WIRE direction=%s opcode=34 payload=",direction);
    for(unsigned i=0;i<length;i++) osal_printk("%02x",bytes[i]);
    osal_printk("\r\n");return 1;
}
#endif
static void llcp_event(void *user,uint32_t gen,ws63_llcp_event event,uint16_t opcode,
                       const audio_iob_wire *value,audio_result result)
{
    (void)user;
    osal_printk("[AUDIOCTRL] LLCP_EVENT generation=%u event=%u opcode=%u result=%d irq=%d\r\n",gen,event,opcode,result,osal_in_interrupt());
    if(gen!=generation || osal_in_interrupt()) { fail("llcp_context",event);return; }
    if(event==WS63_LLCP_FAULT && result==AUDIO_E_STATE && stage>=9) return;
    if(event==WS63_LLCP_TX_ACK) {
        ws63_llcp_delivery delivery;
        audio_result identity=ws63_native_llcp_delivery(native_acb,gen,&delivery);
        if(identity!=AUDIO_OK || delivery.opcode!=opcode || delivery.token.generation!=gen ||
           !delivery.token.serial || delivery.association!=WS63_LLCP_ASSOC_NATIVE_ACK) {
            fail("llcp_ack_identity",(unsigned)(identity==AUDIO_OK?AUDIO_E_DATA:identity));return;
        }
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
        const ws63_llcp_tx_token *token=NULL;
        uint8_t *acked=NULL;
        if(opcode==0xb0){token=&vendor_b0_probe.token;acked=&vendor_b0_probe.acked;}
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
        if(opcode==0xb2){token=&vendor_b2_probe.tx.token;acked=&vendor_b2_probe.acked;}
#endif
        if(token) {
            if(!delivery.owned || delivery.token.generation!=token->generation ||
               delivery.token.scope!=token->scope || delivery.token.procedure!=token->procedure ||
               delivery.token.serial!=token->serial || *acked) {
                fail("vendor_ack_identity",delivery.token.serial);return;
            }
            *acked=1;return;
        }
#endif
    }
#ifdef WS63_AUDIO_SERVICE_CHANNEL
    audio_result r=audio_service_session_channel_event(gen,event,opcode,value,result);
    if(r!=AUDIO_OK)fail("service_channel_event",(unsigned)r);
#else
#ifdef WS63_AUDIO_IOB_ESTABLISH
    if(event==WS63_LLCP_FAULT && result==AUDIO_E_STATE && stage==8 && audio_iob_lifecycle_expects_parent_loss()) return;
#endif
    if(result!=AUDIO_OK) { fail("llcp_result",(unsigned)result);return; }
#ifdef WS63_AUDIO_IOB_ESTABLISH
    audio_result r=audio_iob_lifecycle_event(gen,event,opcode,value);
    if(r!=AUDIO_OK) fail("iob_signal",(unsigned)r);
#else
    if(event==WS63_LLCP_TX_ACK && iob_sent && !iob_acked &&
       opcode==(native_role?3:AUDIO_IOB_ESTABLISH)) { iob_acked=1;return; }
    if(event==WS63_LLCP_RX && native_role==1 && opcode==AUDIO_IOB_ESTABLISH && value && !iob_received) {
        if(!iob_wire_record("rx",value)) { fail("iob_wire",0);return; }
        iob_received=1;return;
    }
    if(event==WS63_LLCP_PEER_REJECT && native_role==0 && opcode==AUDIO_IOB_ESTABLISH &&
       iob_sent && !iob_rejected && value && value->reason==14) {
        iob_rejected=1;
        osal_printk("[AUDIOCTRL] IOB_REJECT_RECEIVED request=34 reason=%u irq=%d\r\n",value->reason,osal_in_interrupt());
        return;
    }
    fail("unexpected_llcp_event",event);
#endif
#endif
}
#if !defined(WS63_AUDIO_IOB_ESTABLISH) && !defined(WS63_AUDIO_SERVICE_CHANNEL)
static int iob_reject_exchange(void)
{
    if(!iob_sent) {
        audio_result r;
        if(native_role==0) {
            audio_radio_reference reference;r=ws63_native_llcp_reference(native_acb,generation,&reference);
            if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE) return 0;
            if(r!=AUDIO_OK) { fail("iob_reference",(unsigned)r);return 0; }
            audio_iob_wire w=iob_candidate((reference.remote_tick+4000u)&AUDIO_RADIO_MASK);
            r=ws63_native_llcp_send(native_acb,AUDIO_IOB_ESTABLISH,&w);
            if(r==AUDIO_OK) (void)iob_wire_record("tx",&w);
        } else {
            if(!iob_received) return 0;
            /* Explicit negative M0 transaction. The native installer/airtime
             * boundary remains unavailable, so standard reason14 accurately
             * rejects unsupported peer features. Do not construct a radio task
             * or interpret LL ACK as acceptance/establishment. */
            r=ws63_native_llcp_reject(native_acb,AUDIO_IOB_ESTABLISH,14);
            if(r==AUDIO_OK) osal_printk("[AUDIOCTRL] IOB_REJECT_SUBMIT request=34 reason=14 native_start=0\r\n");
        }
        if(r==AUDIO_E_BUSY || r==AUDIO_E_NO_CREDIT) return 0;
        if(r!=AUDIO_OK) { fail("iob_submit",(unsigned)r);return 0; }
        iob_sent=1;
    }
    if(!iob_acked || (native_role==0 && !iob_rejected)) return 0;
    osal_printk("[AUDIOCTRL] IOB_REJECT_END role=%u tx_acked=1 peer_rejected=%u native_start=0 irq=%d\r\n",native_role,iob_rejected,osal_in_interrupt());
    return 1;
}
#endif
#if defined(WS63_AUDIO_SERVICE_CHANNEL) && !defined(WS63_AUDIO_PCM_SESSION)
/* Bounded verification driver; all control/resource work runs through the
 * real service APIs. Node1 alone starts operations, independent of G/T role.
 * No PCM/START acceptance is inferred from the channel-only result. */
static int configured_channel_exercise(void)
{
    static unsigned step;static uint64_t release_at;
    audio_result r;
    if(WS63_AUDIO_CONTROL_NODE==2) {
        if(!audio_service_session_channel_released())return 0;
        osal_printk("[AUDIOCTRL] SERVICE_EXERCISE_DONE initiator=0 irq=%d scope=channel-only-no-PCM\r\n",osal_in_interrupt());return 1;
    }
    switch(step) {
    case 0:
        r=audio_service_session_local(AUDIO_AS_CONFIGURE);if(r!=AUDIO_OK)return r;
        step=1;return 0;
    case 1:
        r=audio_service_session_remote(AUDIO_AS_CONFIGURE);if(r==AUDIO_E_BUSY || r==AUDIO_E_NO_CREDIT)return 0;
        if(r!=AUDIO_OK)return r;
        step=2;return 0;
    case 2:
        r=audio_service_session_remote_result();if(r==AUDIO_E_BUSY)return 0;
        if(r!=AUDIO_OK)return r;
        if(native_role) { r=audio_service_session_local(AUDIO_AS_OPEN);if(r!=AUDIO_OK)return r; }
        step=3;return 0;
    case 3:
        r=audio_service_session_remote(AUDIO_AS_OPEN);if(r==AUDIO_E_BUSY || r==AUDIO_E_NO_CREDIT)return 0;
        if(r!=AUDIO_OK)return r;
        step=4;return 0;
    case 4:
        r=audio_service_session_remote_result();if(r==AUDIO_E_BUSY)return 0;
        if(r!=AUDIO_OK)return r;
        if(!native_role) { r=audio_service_session_local(AUDIO_AS_OPEN);if(r!=AUDIO_OK)return r; }
        step=5;return 0;
    case 5:
        if(!audio_service_session_channel_ready())return 0;
        release_at=now()+1000;step=6;return 0;
    case 6:
        if(now()<release_at)return 0;
        r=audio_service_session_remote(AUDIO_AS_RELEASE);if(r==AUDIO_E_BUSY || r==AUDIO_E_NO_CREDIT)return 0;
        if(r!=AUDIO_OK)return r;
        step=7;return 0;
    case 7:
        r=audio_service_session_remote_result();if(r==AUDIO_E_BUSY)return 0;
        if(r!=AUDIO_OK)return r;
        step=8;return 0;
    case 8:
        if(!audio_service_session_channel_retired())return 0;
        r=audio_service_session_local(AUDIO_AS_RELEASE);if(r!=AUDIO_OK)return r;
        if(!audio_service_session_channel_released())return AUDIO_E_STATE;
        osal_printk("[AUDIOCTRL] SERVICE_EXERCISE_DONE initiator=1 irq=%d scope=channel-only-no-PCM\r\n",osal_in_interrupt());
        step=9;return 1;
    default:return 1;
    }
}
#endif
void ws63_audio_control_init(void)
{
#ifdef WS63_AUDIO_NATIVE_ACB_TIMEOUT
    ws63_acb_timeout_arm(generation);
#endif
#ifdef WS63_AUDIO_QUERY_RESPONDER
    osal_printk("[AUDIOCTRL] QUERY_RESPONDER version=1 reverse_find=0 primary_requests=native authenticated_reads=1 irq=0\r\n");
#elif defined(WS63_AUDIO_PEER_DISCOVERY) && !defined(WS63_AUDIO_PEER_SESSION)
    osal_printk("[AUDIOCTRL] PEER_DISCOVERY_BUILD version=1 only=1 scope=real-read-not-configuration irq=0\r\n");
#endif
#ifdef WS63_AUDIO_PEER_SESSION
    osal_printk("[AUDIOCTRL] PEER_SESSION_BUILD version=1 scope=selected-peer-formal-PCM irq=0\r\n");
#endif
    CONTROL_TIME(INIT_ENTER);
    static sle_announce_seek_callbacks_t discovery_callbacks={.sle_enable_cb=enabled,.seek_disable_cb=seek_stopped,.seek_result_cb=found
#ifdef WS63_FIXED_DISCOVERY_TIMEOUT
#if WS63_AUDIO_CONTROL_NODE == 1
        ,.seek_enable_cb=fixed_seek_enabled
#else
        ,.announce_enable_cb=fixed_announce_enabled,.announce_disable_cb=fixed_announce_stopped,
        .announce_remove_cb=fixed_announce_removed,.announce_terminal_cb=fixed_announce_terminal
#endif
#endif
    };
#ifdef WS63_AUDIO_DEVICE_DISCOVERY
    ws63_device_discovery_callbacks(&discovery_callbacks);
#endif
    static sle_connection_callbacks_t connection_callbacks={.connect_state_changed_cb=connection
#ifdef WS63_AUDIO_PCM_SESSION
        ,.connect_param_update_cb=parameter_updated
#endif
#ifdef WS63_AUDIO_QUERY_RESPONDER
        ,.auth_complete_cb=query_authenticated,.pair_complete_cb=query_paired
#elif defined(WS63_AUDIO_PARENT_AUTH)
        ,.auth_complete_cb=authenticated,.pair_complete_cb=paired
#endif
#ifdef WS63_AUDIO_PARENT_FRESH_PAIR
        ,.pair_remove_cb=pair_removed
#endif
    };
    static ssapc_callbacks_t client_callbacks={.exchange_info_cb=info,.find_structure_cb=service,.find_structure_cmp_cb=discovery};
    static ssaps_callbacks_t server_callbacks={.mtu_changed_cb=server_info};
#ifdef WS63_AUDIO_SERVICE_PROPERTIES
    client_callbacks.ssapc_find_property_cbk=audio_service_properties_found;
    client_callbacks.read_cfm_cb=audio_service_properties_read;
    server_callbacks.read_request_cb=audio_service_properties_request;
#endif
#ifdef WS63_AUDIO_SERVICE_DB
    server_callbacks.start_service_cb=audio_service_catalog_started;
#endif
    osal_printk("[AUDIOCTRL] BOOT %s scope=control-candidate-not-full-PCM-service\r\n",ws63_audio_control_id);
#ifdef WS63_AUDIO_DEVICE_SERVER
    osal_printk("[AUDIOCTRL] DEVICE_SERVER_BUILD version=2 one_campaign=1 known_peer_only=1 output=after-parent-retired scope=standard-advertisement-parent-query-not-PCM irq=0\r\n");
#endif
#ifdef WS63_AUDIO_DEVICE_CONNECT
    osal_printk("[AUDIOCTRL] DEVICE_CONNECT_BUILD version=" STR(WS63_DEVICE_CONNECT_VERSION) " one_campaign=1 client_only=1 time_source=callback-ingress scope=discovery-parent-capabilities-not-PCM-or-safe-reopen irq=0\r\n");
#endif
#ifdef WS63_AUDIO_PCM_RESPONSE_PRIORITY
    osal_printk("[AUDIOCTRL] RESPONSE_PRIORITY version=1 host=2 relay=3 scope=creation-candidate irq=0\r\n");
#endif
#ifdef WS63_AUDIO_PARENT_AUTH
#ifdef WS63_AUDIO_PCM_SECURE
    osal_printk("[AUDIOCTRL] SECURITY_POLICY pcm_secure=1 scope=encrypted-PCM-candidate irq=0\r\n");
#else
    osal_printk("[AUDIOCTRL] SECURITY_POLICY parent_auth_after_pcm=1 scope=parent-only-not-encrypted-PCM irq=0\r\n");
    osal_printk("[AUDIOCTRL] SECURITY_TRAFFIC parent_auth_ssap_recheck=1 scope=standard-capability-read irq=0\r\n");
#endif
    osal_printk("[AUDIOCTRL] SECURITY_ENTRY existing_authenticated_parent=1 scope=native-state-not-new-auth irq=0\r\n");
#ifdef WS63_AUDIO_PARENT_FRESH_PAIR
    osal_printk("[AUDIOCTRL] SECURITY_FRESH_PAIR enabled=1 scope=remove-only-test-peer-before-connect irq=0\r\n");
#endif
#endif

#ifdef WS63_AUDIO_PCM_SESSION
    osal_printk("[AUDIOCTRL] COMMISSION_POLICY %s irq=0\r\n","pcm_commission=protocol-only");
#endif
    osal_printk("[AUDIOCTRL] PARENT_TIMEOUT %s native=%u scope=requested-not-active irq=0\r\n",
        "parent_timeout_ms=" STR(WS63_AUDIO_PARENT_TIMEOUT_MS),PARENT_TIMEOUT_NATIVE);
    osal_printk("[AUDIOCTRL] PARENT_INTERVAL %s native=%u target_us=%u scope=requested-not-active irq=0\r\n",
        "initial_parent_interval_us=" STR(WS63_AUDIO_INITIAL_PARENT_US),PARENT_INITIAL_NATIVE,AUDIO_WS63_PCM_DEFAULT_PERIOD_US);
#ifdef WS63_AUDIO_IOB_ESTABLISH
    audio_result iob_init=audio_iob_lifecycle_init(WS63_AUDIO_IOB_PARENT_LOSS,WS63_AUDIO_LIVE_MAP_UPDATE,WS63_AUDIO_PCM_PDU);
    if(iob_init!=AUDIO_OK) { fail("iob_init",(unsigned)iob_init);return; }
#endif
    if(!check(sle_announce_seek_register_callbacks(&discovery_callbacks),"discovery_callbacks") ||
       !check(sle_connection_register_callbacks(&connection_callbacks),"connection_callbacks") ||
       !check(ssapc_register_callbacks(&client_callbacks),"client_callbacks") ||
       !check(ssaps_register_callbacks(&server_callbacks),"server_callbacks") || !check(enable_sle(),"enable")) return;
    CONTROL_TIME(INIT_RETURN);
    uint64_t initial_deadline=now()+15000;
#ifdef WS63_AUDIO_PCM_RECOVERY
    unsigned key=osal_irq_lock();
    stage=1;deadline=initial_deadline;control_initialized=1;
    osal_irq_restore(key);
#else
    stage=1;deadline=initial_deadline;
#endif
}
#ifdef WS63_AUDIO_PCM_SOURCE_PRIORITY
static __attribute__((noinline)) int pcm_priority_pass(unsigned *ran,const uint64_t *host_due)
{
    WS63_HOST_STAGE(WS63_STAGE_SOURCE);
    int result=audio_pcm_endpoint_poll_priority(generation,ran,host_due);
    if(result<0 || !*ran)return result;
    /* Reuse the exact existing flush. Session/peer STOP/security refresh,
     * bounded pre-RX, fresh TX collection and post-TX formal delivery remain.
     * No Controller work or application callback is moved into an ISR. */
    (void)ws63_native_work_flush_begin();
    WS63_HOST_STAGE(WS63_STAGE_FLUSH);
    audio_result dispatched=audio_ws63_host_flush_submissions();
    (void)ws63_native_work_flush_end(dispatched);
    if(dispatched!=AUDIO_OK && dispatched!=AUDIO_E_BUSY &&
       dispatched!=AUDIO_E_NO_CREDIT && dispatched!=AUDIO_E_QUEUE_FULL)return dispatched;
#ifdef WS63_AUDIO_PCM_POST_FLUSH_REARM
    audio_result rearmed=audio_pcm_endpoint_rearm_after_flush(generation);
    if(rearmed!=AUDIO_OK)return rearmed;
#endif
    return result;
}
#endif
#ifdef WS63_AUDIO_PCM_PREPARED_TX_FIRST
#ifdef WS63_AUDIO_PCM_CLAIM_BEFORE_ROOT_RX
static uint32_t source_before_root_runs;
#endif
/* One entry service in either order, same priority flush and its pre/post RX.
 * The preference cannot bypass any live session/STOP/security/resource checks. */
#if defined(__GNUC__) && !defined(__clang__)
__attribute__((noinline,noclone))
#else
__attribute__((noinline))
#endif
static int pcm_prepared_source_entry(unsigned parent_live,unsigned *ran)
{
    unsigned preferred=0;*ran=0;
    uint64_t host_due=0;
    audio_result r=parent_live?audio_pcm_endpoint_prepared_tx_first(generation,&preferred,&host_due):AUDIO_OK;
    if(r!=AUDIO_OK)return r;
#ifdef WS63_AUDIO_PCM_CLAIM_BEFORE_ROOT_RX
    unsigned claimed_before_root=0;
    if(parent_live && !preferred) {
        /* Reuse the claim's urgent-work/FIFO, RX, sink and live-lease guards.
         * When they refuse, keep the root RX and its original retry below. */
        int claimed=audio_pcm_endpoint_claim_prepared(generation,&host_due);
        if(claimed<0)return claimed;
        preferred=claimed_before_root=(unsigned)(claimed>0);
    }
#endif
    if(!preferred) {
        WS63_HOST_STAGE(WS63_STAGE_ROOT_RX);
        r=audio_service_session_body_task_service(0);if(r!=AUDIO_OK)return r;
    }
    if(parent_live) {
        const uint64_t *flush_due=preferred?&host_due:NULL;
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_EARLY
        if(!preferred) {
            /* Root RX ran above. Claim through the same live lease, urgent
             * work, RX and sink checks as the control tail. A deferral leaves
             * the tail to handle any preparation completed later this turn. */
            int claimed=audio_pcm_endpoint_claim_prepared(generation,&host_due);
            if(claimed<0)return claimed;
            if(claimed)flush_due=&host_due;
        }
#endif
        int result=pcm_priority_pass(ran,flush_due);if(result<0)return result;
#ifdef WS63_AUDIO_PCM_CLAIM_BEFORE_ROOT_RX
        if(claimed_before_root) {
            if(!*ran)return AUDIO_E_STATE;
            if(source_before_root_runs!=UINT32_MAX)++source_before_root_runs;
        }
#endif
    }
    if(preferred)WS63_HOST_STAGE(WS63_STAGE_ROOT_RX);
    return preferred?audio_service_session_body_task_service(0):AUDIO_OK;
}
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_LLCP
static struct { uint32_t parent,checks,runs,saturated; } source_after_llcp;
static __attribute__((noinline)) int pcm_source_after_llcp(unsigned *ran)
{
    if(*ran || !pcm_attached || stage!=8)return 0;
    unsigned key=osal_irq_lock();
    unsigned live=mailbox.connected && !mailbox.down;
#ifdef WS63_AUDIO_PCM_RECOVERY
    live=live && !stop_requested;
#endif
    osal_irq_restore(key);
    if(!live)return 0;
    if(source_after_llcp.parent!=generation) {
        memset(&source_after_llcp,0,sizeof(source_after_llcp));source_after_llcp.parent=generation;
    }
    if(source_after_llcp.checks==UINT32_MAX)source_after_llcp.saturated=1;
    else ++source_after_llcp.checks;
    /* A relay can publish preparation while the current Host slot is busy.
     * The RX checkpoint has retired its borrow. The original claim still
     * defers for any remaining urgent work, RX/sink fence or closed lease. */
    uint64_t host_due;
    int claimed=audio_pcm_endpoint_claim_prepared(generation,&host_due);
    if(claimed<=0)return claimed;
    int result=pcm_priority_pass(ran,&host_due);
    if(result<0)return result;
    if(!*ran)return AUDIO_E_STATE;
    if(source_after_llcp.runs==UINT32_MAX)source_after_llcp.saturated=1;
    else ++source_after_llcp.runs;
    return result;
}
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
static int pcm_play_live(uint32_t parent,uint16_t conn)
{
    if(!parent || parent!=generation || !pcm_attached || stage!=8 || property_connection_error!=AUDIO_OK ||
       parent_auth.state!=WS63_AUTH_CONFIRMED || parent_auth.generation!=parent ||
       parent_auth.connection!=conn || parent_auth.fault)return 0;
    unsigned key=osal_irq_lock();
    unsigned live=mailbox.connected && !mailbox.down && mailbox.conn_id==conn;
#ifdef WS63_AUDIO_PCM_RECOVERY
    live=live && !stop_requested;
#endif
    osal_irq_restore(key);
    return live!=0;
}
/* A callback can update the mailbox before a worker notification is
 * visible. Do not reuse this turn's pre-AUTH snapshot for a late claim. */
static int pcm_tail_eligible(const audio_pcm_play_pass *pass)
{
    return !pass->tried || pcm_play_live(pass->parent,pass->connection);
}
#endif
/* One opportunity only after a successful parent poll and the existing
 * receive checkpoints. A miss leaves the ordinary channel/tail order intact. */
/* Keep the authenticated handoff as one identifiable ELF function just
 * like the two radio-turn sites below. GCC otherwise clones the live pass. */
#if defined(__GNUC__) && !defined(__clang__)
__attribute__((noinline,noclone))
#else
__attribute__((noinline))
#endif
static int pcm_source_after_auth(unsigned *ran,unsigned confirmed,uint16_t conn,
    audio_pcm_play_pass *pass)
{
    if(!confirmed || *ran || !pcm_attached || stage!=8 || property_connection_error!=AUDIO_OK)return 0;
    unsigned key=osal_irq_lock();
    unsigned live=mailbox.connected && !mailbox.down && mailbox.conn_id==conn;
#ifdef WS63_AUDIO_PCM_RECOVERY
    live=live && !stop_requested;
#endif
    osal_irq_restore(key);
    if(!live)return 0;
    uint64_t host_due;
    int claimed=audio_pcm_endpoint_claim_after_auth(generation,&host_due,pass);
    if(claimed<=0)return claimed;
    int result=pcm_priority_pass(ran,&host_due);
    if(result<0)return result;
    return *ran?result:AUDIO_E_STATE;
}
#endif
#ifdef WS63_AUDIO_PCM_TX_RESERVE
/* Channel and public work can span a relay preparation. Both returns
 * share the original one-pass budget. Recheck the live parent after
 * callbacks, never clear an IRQ wake here, and leave normal control intact. */
#if defined(__GNUC__) && !defined(__clang__)
__attribute__((noinline,noclone))
#else
__attribute__((noinline))
#endif
static int pcm_source_radio_turn(unsigned *ran,unsigned confirmed,uint16_t conn,unsigned edge,
    audio_pcm_play_pass *pass)
{
    ws63_turn_edge *trace=audio_service_session_turn_trace(generation,edge);
    if(*ran)return ws63_turn_note(trace,TURN_PRIORITY);
    if(!confirmed || !pcm_attached || stage!=8 || property_connection_error!=AUDIO_OK ||
       parent_auth.state!=WS63_AUTH_CONFIRMED || parent_auth.generation!=generation ||
       parent_auth.connection!=conn || parent_auth.fault)return ws63_turn_note(trace,TURN_CONTROL);
    unsigned key=osal_irq_lock();
    unsigned live=mailbox.connected && !mailbox.down && mailbox.conn_id==conn;
#ifdef WS63_AUDIO_PCM_RECOVERY
    live=live && !stop_requested;
#endif
    osal_irq_restore(key);
    if(!live)return ws63_turn_note(trace,TURN_CONTROL);
    uint64_t host_due;
    int claimed=audio_pcm_endpoint_claim_turn(generation,&host_due,edge,trace,pass);
    if(claimed<=0)return claimed;
    int result=pcm_priority_pass(ran,&host_due);
    return result<0 || *ran?result:AUDIO_E_STATE;
}
#endif
#if defined(WS63_AUDIO_PCM_CHANNEL_TAIL_RX) || \
    (defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP))
#ifdef WS63_AUDIO_PCM_CHANNEL_TAIL_RX
static struct { uint32_t parent,checks,attempts,saturated; } channel_tail_rx;
#endif
#ifdef WS63_AUDIO_PCM_TX_RESERVE
static __attribute__((noinline)) audio_result pcm_ingress_edge(audio_result channel_result,
    unsigned confirmed,uint16_t conn,unsigned edge)
{
    if(!confirmed || property_connection_error!=AUDIO_OK || parent_auth.state!=WS63_AUTH_CONFIRMED ||
       parent_auth.connection!=conn || parent_auth.generation!=generation || parent_auth.fault)return AUDIO_OK;
#else
static __attribute__((noinline)) audio_result pcm_channel_tail_rx(audio_result channel_result)
{
#endif
    if(channel_result!=AUDIO_OK || !pcm_attached || stage!=8)return AUDIO_OK;
    /* Channel work may have run callbacks. Take a fresh STOP/disconnect
     * snapshot and have the receive worker revalidate the actual owner. */
    unsigned key=osal_irq_lock();
    unsigned live=mailbox.connected && !mailbox.down;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    live=live && mailbox.conn_id==parent_auth.connection;
#endif
#ifdef WS63_AUDIO_PCM_RECOVERY
    live=live && !stop_requested;
#endif
    osal_irq_restore(key);
    if(!live)return AUDIO_OK;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    /* RX_AFTER_LLCP + TX_RESERVE can only coexist with the ingress mode,
     * never the old held-only experiment. Both share the same live fence. */
    return audio_service_session_rx_checkpoint(generation,edge);
#else
    if(channel_tail_rx.parent!=generation) {
        memset(&channel_tail_rx,0,sizeof(channel_tail_rx));channel_tail_rx.parent=generation;
    }
    if(channel_tail_rx.checks==UINT32_MAX)channel_tail_rx.saturated=1;
    else ++channel_tail_rx.checks;
    unsigned attempted;
    audio_result r=audio_pcm_endpoint_service_channel_tail(generation,&attempted);
    if(attempted) {
        if(channel_tail_rx.attempts==UINT32_MAX)channel_tail_rx.saturated=1;
        else ++channel_tail_rx.attempts;
    }
    return r;
#endif
}
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_HANDOFF
#if !defined(WS63_AUDIO_PCM_SOURCE_PRIORITY) || !defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
#error "Source handoff requires the existing source/flush/task-service owner"
#endif
/* Same Host owner, one outstanding continuation, no media storage. A resumed
 * invocation MUST reach normal controls even if another source became due. */
static struct { uint32_t parent,pending,yields,resumes,stale,control_entered,errors; } source_handoff;
static unsigned pcm_handoff_enter(void)
{
    unsigned resume=source_handoff.pending;
    if(resume) {
        source_handoff.pending=0;
        if(source_handoff.parent==generation)++source_handoff.resumes;
        else ++source_handoff.stale;
    }
    return resume;
}
static __attribute__((noinline)) int pcm_handoff_try(unsigned ran,unsigned resume,unsigned eligible)
{
    if(!ran || resume || !pcm_attached || stage!=8 || !eligible)return 0;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    if(native_role)return 0;
#endif
    unsigned key=osal_irq_lock();unsigned live=mailbox.connected && !mailbox.down;
#ifdef WS63_AUDIO_PCM_RECOVERY
    live=live && !stop_requested;
#endif
    osal_irq_restore(key);
    if(!live)return 0;
    if(source_handoff.yields==UINT32_MAX)return AUDIO_E_RESOURCE;
    audio_result r=ws63_native_work_defer_control();
    if(r!=AUDIO_OK){++source_handoff.errors;return r;}
    source_handoff.parent=generation;source_handoff.pending=1;++source_handoff.yields;
    return 1;
}
#endif
void ws63_audio_control_poll(void *unused)
{
#ifdef WS63_AUDIO_DEVICE_SERVER
    /* Retry the prebind fence without rerunning stage1 service registration. */
    if(stage==15) {
        audio_result r=device_server_begin();
        if(r==AUDIO_E_BUSY) {
            if(now()>deadline)fail("device_server_watch_timeout",(unsigned)AUDIO_E_TIMEOUT);
            return;
        }
        if(r!=AUDIO_OK)fail("device_server_begin",(unsigned)r);
        else {stage=14;deadline=now()+18000;}
        return;
    }
#endif
#ifdef WS63_AUDIO_DEVICE_DISCOVERY
    /* Single callback owner, real SDK radio operations. Keep draining copied
     * events even after a fault. Only the explicit DEVICE_CONNECT mode may
     * hand a retired scan candidate to the normal connection path; no PCM. */
    if(ws63_device_discovery_started()) {
        audio_result r=ws63_device_discovery_poll();
#ifdef WS63_AUDIO_DEVICE_SERVER
        if(r==AUDIO_E_BUSY && stage!=99)return;
        device_server_report();
        if(r!=AUDIO_OK && r!=AUDIO_E_BUSY) {if(stage!=99)fail("device_server_radio",(unsigned)r);}
        device_server_rejection_report();
#ifdef WS63_AUDIO_QUERY_RESPONDER
        query_responder_report();
#endif
        if(stage!=99 && r==AUDIO_OK && stage==14) {
            r=device_server_handoff();
            if(r==AUDIO_E_BUSY) {
                if(now()>deadline)fail("device_server_parent_timeout",(unsigned)AUDIO_E_TIMEOUT);
                else return;
            } else if(r!=AUDIO_OK)fail("device_server_handoff",(unsigned)r);
            else {stage=4;deadline=now()+60000;}
        }
#elif defined(WS63_AUDIO_DEVICE_CONNECT)
        if(r==AUDIO_E_BUSY && stage!=99)return;
        ws63_device_discovery_report();
        if(r!=AUDIO_OK && r!=AUDIO_E_BUSY) {if(stage!=99)fail("device_discovery",(unsigned)r);}
        if(stage!=99 && r==AUDIO_OK && device_connect.phase<4) {
            r=device_connect_request();
            if(r==AUDIO_E_BUSY)return;
            if(r!=AUDIO_OK){fail("device_connect_request",(unsigned)r);return;}
            stage=4;deadline=now()+60000;return;
        }
        unsigned candidate_key=osal_irq_lock();audio_result candidate_error=device_connect.error;osal_irq_restore(candidate_key);
        if(candidate_error!=AUDIO_OK && stage!=99)fail("device_connect_parent",(unsigned)candidate_error);
        /* Continue ordinary SSAP/peer capability and retirement work. Keep
         * polling this SAME discovery owner to detect late unlabelled events. */
#else
        if(r!=AUDIO_E_BUSY) {
            ws63_device_discovery_report();
            if(r!=AUDIO_OK && stage!=99)fail("device_discovery",(unsigned)r);
            else if(r==AUDIO_OK)stage=98;
        }
        return;
#endif
    }
#endif
    CONTROL_TIME(FIRST_POLL);
    WS63_HOST_STAGE(WS63_STAGE_ENTRY);
#ifdef WS63_AUDIO_PCM_SOURCE_HANDOFF
    unsigned control_resume=pcm_handoff_enter();
#endif
#if defined(WS63_AUDIO_PCM_DUE_SERVICE) && WS63_AUDIO_PCM_DUE_ENTRY
    /* Only held timed RX is eligible. The normal channel/public backend still
     * checks parent, radio, security and STOP; do not call raw RX from ISR or
     * delay its due service behind unrelated SSAP/control queue work. */
    if(pcm_attached && stage==8) {
        audio_result due_service=audio_pcm_endpoint_service_due();
        if(due_service!=AUDIO_OK){fail("pcm_due_entry",(unsigned)due_service);return;}
    }
#endif
    (void)unused;
#ifdef WS63_AUDIO_PCM_PREPARED_TX_FIRST
    unsigned priority_ran=0;
    if(pcm_attached && stage==8) {
        unsigned priority_key=osal_irq_lock();
        unsigned parent_live=mailbox.connected && !mailbox.down;
#if defined(WS63_AUDIO_PCM_CLAIM_BEFORE_ROOT_RX) && defined(WS63_AUDIO_PCM_RECOVERY)
        parent_live=parent_live && !stop_requested;
#endif
        osal_irq_restore(priority_key);
        int entry=pcm_prepared_source_entry(parent_live,&priority_ran);
        if(entry<0){fail("pcm_prepared_source_entry",(unsigned)entry);return;}
    }
#else
#ifdef WS63_AUDIO_PCM_BODY_TASK_SERVICE
    if(pcm_attached && stage==8) {
        WS63_HOST_STAGE(WS63_STAGE_ROOT_RX);
        audio_result serviced=audio_service_session_body_task_service(0);
        if(serviced!=AUDIO_OK){fail("pcm_body_task_entry",(unsigned)serviced);return;}
    }
#elif defined(WS63_AUDIO_PCM_RX_ENTRY)
    if(pcm_attached && stage==8) {
        /* Existing stage5 identity is native queue RX, now before bulk SSAP.
         * This is an opt-in ordering change, not a new r1 or tolerance. */
        WS63_HOST_STAGE(WS63_STAGE_ROOT_RX);
        audio_result received=audio_service_session_channel_poll_rx_entry();
        if(received!=AUDIO_OK){fail("pcm_rx_entry",(unsigned)received);return;}
    }
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_PRIORITY
    unsigned priority_ran=0;
    if(pcm_attached && stage==8) {
        unsigned priority_key=osal_irq_lock();
        unsigned parent_live=mailbox.connected && !mailbox.down;
        osal_irq_restore(priority_key);
        if(parent_live) {
            int priority_result=pcm_priority_pass(&priority_ran,NULL);
            if(priority_result<0){fail("pcm_source_priority",(unsigned)priority_result);return;}
        }
    }
#endif
#endif
    WS63_HOST_STAGE(WS63_STAGE_SSAP);(void)ws63_native_ssap_poll();
    WS63_HOST_STAGE(WS63_STAGE_LLCP);(void)ws63_native_llcp_poll();
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
    if(pcm_attached && stage==8) {
        audio_result ingress=audio_service_session_rx_after_llcp();
        if(ingress!=AUDIO_OK){fail("pcm_rx_after_llcp",(unsigned)ingress);return;}
    }
#endif
#ifdef WS63_AUDIO_PCM_BODY_CONTROL_SERVICE
    if(pcm_attached && stage==8) {
        audio_result held=audio_service_session_body_task_service(2);
        if(held!=AUDIO_OK){fail("pcm_body_after_llcp",(unsigned)held);return;}
    }
#endif
#ifdef WS63_AUDIO_PCM_CONTROL_DUE
    if(pcm_attached && stage==8) {
        audio_result due=audio_pcm_endpoint_service_control(0);
        if(due!=AUDIO_OK){fail("pcm_due_after_llcp",(unsigned)due);return;}
    }
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_LLCP
    int post_llcp_source=pcm_source_after_llcp(&priority_ran);
    if(post_llcp_source<0){fail("pcm_source_after_llcp",(unsigned)post_llcp_source);return;}
#endif
#ifdef WS63_AUDIO_SERVICE_PROPERTIES
    WS63_HOST_STAGE(WS63_STAGE_PROPERTIES);
    audio_result connection_poll=audio_service_properties_connections_poll();
    if(connection_poll!=AUDIO_OK)property_connection_error=connection_poll;
#endif
#ifdef WS63_AUDIO_IOB_ESTABLISH
    WS63_HOST_STAGE(WS63_STAGE_ROOT_RX);(void)ws63_native_iob_poll();
    WS63_HOST_STAGE(WS63_STAGE_CLEANUP);audio_iob_lifecycle_cleanup();
#endif
    unsigned k=osal_irq_lock();
    unsigned enabled_done=mailbox.enable;
#ifndef WS63_AUDIO_DEVICE_CONNECT
    unsigned peer_found=mailbox.found,seek_done=mailbox.seek_stopped;
#endif
    unsigned connected=mailbox.connected,discovery_done=mailbox.discovery,down=mailbox.down;
    errcode_t enable_status=mailbox.enable_status,discovery_status=mailbox.discovery_status;
    uint16_t conn=mailbox.conn_id; sle_addr_t peer=mailbox.peer;
#ifndef WS63_AUDIO_QUERY_RESPONDER_PASSIVE_MTU
    unsigned info_done=mailbox.info,server_done=mailbox.server_info;
    errcode_t info_status=mailbox.info_status;uint16_t mtu=mailbox.mtu;
#endif
    osal_irq_restore(k);
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
    unsigned auth_confirmed=0;
#endif
#ifdef WS63_AUDIO_PCM_SECURE
    if(parent_auth.state==WS63_AUTH_CONFIRMED && stage>0 && stage<9 && connected) {
#ifdef WS63_AUDIO_PCM_AUTH_BUDGET
        audio_result auth=auth_budget_poll();
#else
        WS63_HOST_STAGE(WS63_STAGE_AUTH);
        audio_result auth=ws63_parent_auth_poll(&parent_auth,uapi_tcxo_get_us());
#endif
        if(auth!=AUDIO_OK && auth!=AUDIO_E_BUSY)fail("pcm_parent_security",(unsigned)auth);
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
        auth_confirmed=auth==AUDIO_OK && !down && parent_auth.state==WS63_AUTH_CONFIRMED &&
            parent_auth.generation==generation && parent_auth.connection==conn && !parent_auth.fault;
#endif
    }
#endif
#ifdef WS63_AUDIO_PCM_CONTROL_DUE
    if(pcm_attached && stage==8) {
        audio_result due=audio_pcm_endpoint_service_control(1);
        if(due!=AUDIO_OK){fail("pcm_due_after_auth",(unsigned)due);return;}
    }
#endif
#ifdef WS63_AUDIO_PCM_BODY_CONTROL_SERVICE
    if(pcm_attached && stage==8) {
        audio_result held=audio_service_session_body_task_service(3);
        if(held!=AUDIO_OK){fail("pcm_body_after_auth",(unsigned)held);return;}
    }
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
    audio_pcm_play_pass play_pass={.live=pcm_play_live,.parent=generation,.connection=conn};
    audio_pcm_play_pass *pass=&play_pass;
#else
    audio_pcm_play_pass *pass=NULL;
#endif
    int post_auth_source=pcm_source_after_auth(&priority_ran,auth_confirmed,conn,pass);
    if(post_auth_source<0){fail("pcm_source_after_auth",(unsigned)post_auth_source);return;}
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_HANDOFF
    if(priority_ran) {
        int eligible=audio_pcm_endpoint_handoff_ready(generation);
        if(eligible<0){fail("pcm_handoff_state",(unsigned)eligible);return;}
        int handed=pcm_handoff_try(priority_ran,control_resume,(unsigned)eligible);
        if(handed<0){fail("pcm_source_handoff",(unsigned)handed);return;}
        if(handed)return; /* execute still owns pending; producer re-arms after release */
    }
    if(control_resume)++source_handoff.control_entered;
#endif
#ifdef WS63_AUDIO_SERVICE_CONFIG
#ifdef WS63_AUDIO_SERVICE_CHANNEL
    WS63_HOST_STAGE(WS63_STAGE_CHANNEL);
    audio_result channel_poll=audio_service_session_channel_poll();
    if(stage>0 && stage<9 && channel_poll!=AUDIO_OK && channel_poll!=AUDIO_E_BUSY)
        fail("service_channel_poll",(unsigned)channel_poll);
    if(audio_service_session_needs_parent_close() && connected && stage!=99)
        fail("service_channel_parent_close",0);
#endif
    if(down) {
#ifdef WS63_AUDIO_PCM_SESSION
        if(!reported_down) { reported_down=1;(void)ws63_host_stack_checkpoint(8,0); }
#endif
        audio_service_session_close();
#if defined(WS63_AUDIO_SERVICE_CHANNEL) && !defined(WS63_AUDIO_PCM_SESSION)
        /* Empty-ISO uses the same real media retirement evidence as PCM.
         * Read-only and retryable while BUSY; no detach/rearm, reset, new
         * generation or successful verdict follows from this observation. */
        if(stage==99 && !connected)(void)audio_service_session_media_quiescent(generation);
#endif
    }
#endif
#ifdef WS63_AUDIO_PCM_SESSION
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    int turn_source=0;
#endif
    if(pcm_attached) {
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
        audio_result before=pcm_ingress_edge(channel_poll,auth_confirmed,conn,0);
        if(before!=AUDIO_OK){fail("pcm_rx_before_public",(unsigned)before);return;}
#elif defined(WS63_AUDIO_PCM_CHANNEL_TAIL_RX)
        audio_result tail_rx=pcm_channel_tail_rx(channel_poll);
        if(tail_rx!=AUDIO_OK)fail("pcm_channel_tail_rx",(unsigned)tail_rx);
#endif
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        if(channel_poll==AUDIO_OK && connected && !down) {
            turn_source=pcm_source_radio_turn(&priority_ran,auth_confirmed,conn,1,pass);
            if(turn_source<0){fail("pcm_pre_public_source",(unsigned)turn_source);return;}
        }
#endif
        WS63_HOST_STAGE(WS63_STAGE_PUBLIC);
        audio_result pcm_poll=audio_ws63_host_poll();
        fault_pool_observation(0);
        if(stage>0 && stage<9 && pcm_poll!=AUDIO_OK && pcm_poll!=AUDIO_E_BUSY &&
           pcm_poll!=AUDIO_E_NO_CREDIT && pcm_poll!=AUDIO_E_QUEUE_FULL)
            fail("pcm_host_poll",(unsigned)pcm_poll);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        if(channel_poll==AUDIO_OK && pcm_poll==AUDIO_OK && connected && !down) {
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
            audio_result after_public=pcm_ingress_edge(channel_poll,auth_confirmed,conn,1);
            if(after_public!=AUDIO_OK){fail("pcm_rx_after_public",(unsigned)after_public);return;}
#endif
            int second=pcm_source_radio_turn(&priority_ran,auth_confirmed,conn,2,pass);
            if(second<0){fail("pcm_post_public_source",(unsigned)second);return;}
            /* A counted priority skip must not erase the first edge result. */
            if(second)turn_source=second;
        }
#endif
    }
#endif
#if defined(WS63_AUDIO_PCM_SESSION) && defined(WS63_AUDIO_SERVICE_CHANNEL)
    WS63_HOST_STAGE(WS63_STAGE_CONTROL);
    fail_prehost_parent_down(down,connected);
#ifdef WS63_FIXED_DISCOVERY_TIMEOUT
    if(stage==99 && !down && !connected)fixed_discovery_poll();
#endif
#ifdef WS63_AUDIO_DEVICE_SERVER
    /* No DISCONNECTED can arrive for a parent that never existed. This gate
     * proves radio removal/no accepted parent; the original retirement helper
     * still checks native connection/HCI/peer/property/watch quiescence. */
    device_server_poll_unused_watch();
#endif
    if(stage==99 && down && !connected) {
        retire_failed_control(conn);
        if(fault_control_retired) {
#ifdef WS63_AUDIO_PARENT_AUTH
            if(parent_auth_retired()==AUDIO_OK)
#endif
                (void)audio_pcm_endpoint_fault_source_flush(generation);
        }
    }
#ifdef WS63_AUDIO_PCM_RECOVERY
    if(stop_requested && reconnect.phase!=AUDIO_RECONNECT_CANCELLED) {
        audio_reconnect_cancel(&reconnect);
        if(stage==8 && pcm_attached) {
            audio_result r=audio_pcm_endpoint_request_stop(stop_requested_us);
            osal_printk("[AUDIOCTRL] APPLICATION_STOP generation=%u result=%d path=protocol irq=0\r\n",generation,r);
            if(r!=AUDIO_OK)fail("application_stop_unavailable",(unsigned)r);
        } else if(stage>0 && stage<9)fail("application_stop_before_stream",0);
        if(WS63_AUDIO_CONTROL_NODE==1)(void)sle_stop_seek();
        else (void)sle_stop_announce(1);
        osal_printk("[AUDIOCTRL] RECOVERY_CANCEL generation=%u irq=0\r\n",generation);
    }
    if(stage==99) { fault_parent_close_poll();recovery_poll();return; }
#endif
#endif
    if(stage==0 || stage==98 || stage==99) return;
#ifdef WS63_AUDIO_PARENT_FRESH_PAIR
    if(parent_unpair.state==2 && ws63_parent_unpair_poll(&parent_unpair,uapi_tcxo_get_us())!=AUDIO_OK) {
        fail("late_pair_removal",(unsigned)parent_unpair.fault);return;
    }
#endif
#ifdef WS63_AUDIO_SERVICE_PROPERTIES
    if(property_connection_error!=AUDIO_OK) { fail("property_connection",(unsigned)property_connection_error);return; }
    audio_result property_poll=audio_service_properties_poll();
    if(property_poll!=AUDIO_OK) { fail("property_response",(unsigned)property_poll);return; }
#endif
#ifdef WS63_AUDIO_PCM_SESSION
    if(pcm_watch && stage<9) {
        audio_result watch=ws63_native_ssap_watch_status(pcm_peer,generation);
        if(watch!=AUDIO_OK) { fail("prebind_ingress",(unsigned)watch);return; }
    }
#endif
    uint64_t t=now();
#ifdef WS63_AUDIO_QUERY_RESPONDER
#ifdef WS63_AUDIO_PARENT_PROTECTION_PROBE
    if(stage==17) {probe_parent_mode(conn,down,connected,t);return;}
#endif
    if(stage==16) {
#ifdef WS63_AUDIO_QUERY_NATIVE_AUTH
        if(!down && connected && parent_auth.state==WS63_AUTH_WAITING) {
            audio_result auth=ws63_parent_auth_poll(&parent_auth,uapi_tcxo_get_us());
#if defined(WS63_AUDIO_VENDOR_AC1) || defined(WS63_AUDIO_VENDOR_AC2)
            if(auth==AUDIO_OK)
                osal_printk("[AUDIOCTRL] QUERY_SUITE_SELECTED version=1 generation=%u conn=%u acb=%u cipher=%u kdf=%u integrity=%u protection=%u irq=0\r\n",
                    generation,conn,native_acb,parent_auth.crypto_algo,parent_auth.key_deriv_algo,
                    parent_auth.integr_chk_ind,parent_auth.protection);
#endif
            if(auth==AUDIO_OK)
                osal_printk("[AUDIOCTRL] QUERY_NATIVE_AUTH_READY generation=%u conn=%u acb=%u auth_seen=%u"
                    " pair_seen=%u protection=%u sealed=%u irq=0\r\n",generation,conn,native_acb,
                    parent_auth.auth_seen,parent_auth.pair_seen,parent_auth.protection,parent_auth.material.sealed);
            else if(auth!=AUDIO_E_BUSY) { fail("query_native_auth",(unsigned)auth);return; }
        }
        if(down && (parent_auth.state==WS63_AUTH_ARMED || parent_auth.state==WS63_AUTH_WAITING)) {
            fail("query_native_auth_disconnected",(unsigned)AUDIO_E_CANCELLED);return;
        }
#endif
#ifdef WS63_AUDIO_QUERY_PEER_SOURCE
        static uint32_t media_reported_generation;
        if(media_reported_generation!=generation && query_source_authorized() &&
           audio_service_session_local_source_configured(generation)) {
            uint8_t source=0;
            audio_result r=audio_service_properties_query_peer_source(client_id,conn,generation,t,&source);
            if(r==AUDIO_OK) {
                r=audio_service_session_bind_remote_source(lcid,generation,source);
                if(r!=AUDIO_OK) { fail("bind_peer_source",(unsigned)r);return; }
                media_reported_generation=generation;
                osal_printk("[AUDIOCTRL] PEER_SOURCE_VERIFIED generation=%u conn=%u instance=%u irq=0\r\n",
                    generation,conn,source);
            } else if(r!=AUDIO_E_BUSY) {
                fail("peer_source_identity",(unsigned)r);return;
            }
        }
#endif
#ifdef WS63_AUDIO_QUERY_NATIVE_PARENT
        query_native_parent(conn);
#endif
#ifdef WS63_AUDIO_QUERY_NATIVE_OPEN
        if(connected && !down) {
            audio_result open=query_native_open_arm();
            if(open!=AUDIO_OK && open!=AUDIO_E_BUSY && open!=AUDIO_E_STALE) {
                fail("query_native_open_arm",(unsigned)open);return;
            }
#ifdef WS63_AUDIO_QUERY_MEDIA
            if(open==AUDIO_OK) {
                audio_result media=query_media_attach(conn,t);
                if(media==AUDIO_OK)return;
                if(media!=AUDIO_E_BUSY) { fail("query_media_attach",(unsigned)media);return; }
            }
#endif
        }
#endif
        audio_result waiting=query_responder_wait(down,connected,t);
        if(waiting==AUDIO_E_BUSY)return;
        if(waiting!=AUDIO_OK){fail("query_responder_timeout",(unsigned)waiting);return;}
#ifdef WS63_AUDIO_QUERY_MEDIA
        fail("query_media_parent_down",(unsigned)AUDIO_E_CANCELLED);return;
#else
        stage=10;deadline=t+10000;
#endif
    }
#endif
    if(t>deadline) {
#ifdef WS63_FIXED_DISCOVERY_TIMEOUT
        fixed_discovery_expired(t);
#endif
        fail("deadline",stage); return;
    }
    if(stage==1 && enabled_done) {
#ifdef WS63_AUDIO_SERVICE_DB
        if(!catalog_submitted) {
#endif
        if(!check(enable_status,"enable_callback") || !syncword_audit()) return;
        sle_addr_t address=control_local_address;
        /* Application identity is local registration, not an advertised service. */
        sle_uuid_t app={.len=16,.uuid={0xb2,0x63,0x4a,0x17,0x62,0xc0,0x4f,0x9e,0x82,0x44,0x71,0xab,0x38,0x63,0,1}};
        ssap_exchange_info_t parameters={.mtu_size=251,.version=0x0101};
        if(!check(sle_set_local_addr(&address),"local_address") ||
           !check(ssaps_register_server(&app,&server_id),"server_register") || !check(ssaps_set_info(server_id,&parameters),"local_info")) return;
#ifdef WS63_AUDIO_SERVICE_DB
        audio_result cr=audio_service_catalog_start(server_id);
        if(cr!=AUDIO_OK) { fail("service_register",(unsigned)cr);return; }
        catalog_submitted=1;
        }
        audio_result cr=audio_service_catalog_ready();
        if(cr==AUDIO_E_BUSY)return;
        if(cr!=AUDIO_OK) { fail("service_ready",(unsigned)cr);return; }
#endif
#ifdef WS63_AUDIO_PARENT_FRESH_PAIR
        if(!parent_unpair.state) {
            sle_addr_t target={.type=0};memcpy(target.addr,pcm_peer,6);
            audio_result r=ws63_parent_unpair_begin(&parent_unpair,&target,uapi_tcxo_get_us());
            if(r==AUDIO_E_BUSY)return;
            if(r!=AUDIO_OK) { fail("pair_remove_begin",(unsigned)r);return; }
            osal_printk("[AUDIOCTRL] PAIR_REMOVE_REQUEST initial_record=%u accepted=1 scope=only-test-peer irq=0\r\n",parent_unpair.initial_record);
            return;
        }
        audio_result removal=ws63_parent_unpair_poll(&parent_unpair,uapi_tcxo_get_us());
        if(removal==AUDIO_E_BUSY)return;
        if(removal!=AUDIO_OK) { fail("pair_remove_poll",(unsigned)removal);return; }
        if(!unpair_reported) {
            unpair_reported=1;
            osal_printk("[AUDIOCTRL] PAIR_REMOVE_CONFIRMED api=%u callback=%u seen=%u native_absent=1 queues_quiet=1 foreign=%u irq=0\r\n",
                parent_unpair.api_status,parent_unpair.callback_status,parent_unpair.seen,parent_unpair.foreign);
        }
#endif
#if defined(WS63_AUDIO_COLD_AC1_RESPONDER) || defined(WS63_AUDIO_VENDOR_AC2)
        /* One cold responder before publication. There is no policy switch
         * on a live connection, and a failed setter is never retried. */
        if(connected || down || parent_auth.state!=WS63_AUTH_IDLE) {
            fail("suite_prebind",stage);return;
        }
        audio_result suite=ws63_native_connection_quiescent();
        if(suite==AUDIO_OK)suite=ws63_native_security_queue_quiescent();
        if(suite==AUDIO_OK)suite=ws63_native_sm_timer_quiescent();
#ifdef WS63_AUDIO_VENDOR_AC2
        if(suite==AUDIO_OK)suite=ws63_native_hci_observe_ac2(generation);
#else
        if(suite==AUDIO_OK)suite=ws63_native_hci_select_ac1(generation);
#endif
        if(suite==AUDIO_E_BUSY)return;
        if(suite!=AUDIO_OK) { fail("suite_policy",(unsigned)suite);return; }
#ifdef WS63_AUDIO_PCM_GFSK2M_AC1
        osal_printk("[AUDIOCTRL] PCM_GFSK2M_POLICY version=1 generation=%u query=1c07 status=0 masks=01010302 readback=1 irq=0\r\n",generation);
#elif defined(WS63_AUDIO_VENDOR_AC2)
        osal_printk("[AUDIOCTRL] QUERY_SUITE_READY version=1 generation=%u query=1c07 status=0 masks=03030302 readback=1 irq=0\r\n",generation);
#else
        osal_printk("[AUDIOCTRL] QUERY_SUITE_READY version=1 generation=%u query=1c07 status=0 masks=01010302 readback=1 irq=0\r\n",generation);
#endif
#endif
        CONTROL_TIME(READY);
        osal_printk("[AUDIOCTRL] READY node=%u client=%u server=%u host_tid=%ld\r\n",WS63_AUDIO_CONTROL_NODE,client_id,server_id,osal_get_current_tid());
#ifdef WS63_AUDIO_DEVICE_DISCOVERY
#ifdef WS63_AUDIO_DEVICE_SERVER
        stage=15;deadline=t+15000;return;
#else
        audio_result discover=ws63_device_discovery_begin(generation,WS63_AUDIO_CONTROL_NODE,
            PARENT_INITIAL_NATIVE,PARENT_TIMEOUT_NATIVE);
        if(discover!=AUDIO_OK)fail("device_discovery_begin",(unsigned)discover);
        else {stage=14;deadline=t+15000;}
        return;
#endif
#endif
#ifndef WS63_AUDIO_DEVICE_CONNECT
#ifdef WS63_AUDIO_PCM_SESSION
        if(!pcm_watch) {
            audio_result watch=ws63_native_ssap_watch_peer(pcm_peer,generation);
            if(watch!=AUDIO_OK) { fail("prebind_watch",(unsigned)watch);return; }
            pcm_watch=1;
            osal_printk("[AUDIOCTRL] PREBIND_WATCH generation=%u irq=0\r\n",generation);
        }
#endif
        if(WS63_AUDIO_CONTROL_NODE==1) {
            sle_seek_param_t seek={0}; seek.seek_phys=1; seek.seek_interval[0]=800; seek.seek_window[0]=800;
            if(!check(sle_set_seek_param(&seek),"seek_parameters"))return;
#ifdef WS63_FIXED_DISCOVERY_TIMEOUT
            fixed_discovery_starting();
#endif
            if(!check(sle_start_seek(),"seek_start"))return;
            stage=2;
        } else {
            sle_announce_param_t announce={0}; announce.own_addr=control_local_address; announce.announce_handle=1;
            announce.announce_mode=SLE_ANNOUNCE_MODE_CONNECTABLE_SCANABLE; announce.announce_gt_role=audio_control_announce_role();
            announce.announce_level=SLE_ANNOUNCE_LEVEL_NORMAL; announce.announce_channel_map=7;
            announce.announce_interval_min=800; announce.announce_interval_max=800; announce.conn_interval_min=PARENT_INITIAL_NATIVE; announce.conn_interval_max=PARENT_INITIAL_NATIVE; announce.conn_supervision_timeout=PARENT_TIMEOUT_NATIVE;
            sle_announce_data_t data={.announce_data=(uint8_t *)name,.announce_data_len=sizeof(name),.seek_rsp_data=(uint8_t *)name,.seek_rsp_data_len=sizeof(name)};
            if(!check(sle_set_announce_param(1,&announce),"announce_parameters") || !check(sle_set_announce_data(1,&data),"announce_data"))return;
#ifdef WS63_FIXED_DISCOVERY_TIMEOUT
            fixed_discovery_starting();
#endif
            if(!check(sle_start_announce(1),"announce_start"))return;
            stage=4;
        }
        deadline=t+60000;
    } else if(stage==2 && peer_found) {
        if(!check(sle_stop_seek(),"seek_stop")) return;
        stage=3;
    } else if(stage==3 && seek_done) {
        if(seek_done!=1) { fail("seek_stop_callback",seek_done); return; }
        sle_default_connect_param_t p={0}; p.gt_negotiate=SLE_ANNOUNCE_ROLE_G_CAN_NEGO; p.initiate_phys=1;
        p.min_interval=PARENT_INITIAL_NATIVE;p.max_interval=PARENT_INITIAL_NATIVE;p.scan_interval=400;p.scan_window=400;p.timeout=PARENT_TIMEOUT_NATIVE;
        if(!check(sle_default_connection_param_set(&p),"connect_parameters"))return;
#ifdef WS63_AUDIO_PCM_SESSION
        parent_entry_mark(PE_REQUEST,UINT16_MAX,0,0);
#endif
        errcode_t accepted=sle_connect_remote_device(&peer);
#ifdef WS63_AUDIO_PCM_SESSION
        parent_entry_mark(PE_RETURN,UINT16_MAX,accepted,0);
#endif
        if(!check(accepted,"connect"))return;
        stage=4;
#endif
    } else if(stage==4 && connected) {
#ifdef WS63_AUDIO_DEVICE_CONNECT
        audio_result parent=device_connect_parent(conn,&peer);
        if(parent!=AUDIO_OK){fail("device_connect_parent",(unsigned)parent);return;}
#endif
#ifdef WS63_AUDIO_QUERY_NATIVE_AUTH
        audio_result auth=query_native_auth_arm(conn,&peer);
        if(auth==AUDIO_E_BUSY || auth==AUDIO_E_STALE)return;
        if(auth!=AUDIO_OK) {
            if(stage!=99)fail("query_native_auth_arm",(unsigned)auth);
            return;
        }
#ifdef WS63_AUDIO_PARENT_PROTECTION_PROBE
        stage=17;deadline=t+12000;return;
#endif
#endif
        CONTROL_TIME(PARENT);
        ACQUISITION_PROBE(0);
#ifndef WS63_AUDIO_QUERY_RESPONDER_PASSIVE_MTU
        ssap_exchange_info_t parameters={.mtu_size=251,.version=0x0101};
        if(!check(ssapc_exchange_info_req(client_id,conn,&parameters),"exchange_info")) return;
#endif
        stage=5; deadline=t+35000;
#ifdef WS63_AUDIO_QUERY_RESPONDER_PASSIVE_MTU
    } else if(stage==5 && connected) {
        audio_result mtu_result=query_responder_mtu_result(conn,generation);
        if(mtu_result==AUDIO_E_BUSY)return;
        if(mtu_result!=AUDIO_OK){fail("server_mtu_exchange",(unsigned)mtu_result);return;}
#else
    } else if(stage==5 && info_done && server_done) {
        if(!check(info_status,"exchange_info_callback") || mtu!=251) { if(stage!=99) fail("negotiated_mtu",mtu); return; }
#endif
#ifdef WS63_AUDIO_QUERY_NATIVE_AUTH
        if(query_native_auth_is_initiator() && parent_auth.state==WS63_AUTH_ARMED) {
            audio_result auth=query_native_auth_start(conn);
            if(auth==AUDIO_E_BUSY)return;
            if(auth!=AUDIO_OK) { fail("query_native_auth_start",(unsigned)auth);return; }
        }
#endif
#ifdef WS63_AUDIO_PCM_SECURE
        /* Arm before publishing SSAP service ownership: the other board may
         * finish discovery first and initiate normal pairing immediately. */
        if(!(attempt_acquired&ACQUIRED_LLCP)) {
            audio_result parent=ws63_native_llcp_bind_peer(peer.addr,generation,llcp_event,NULL,&native_acb,&native_role);
            if(parent!=AUDIO_OK) { fail("llcp_bind",(unsigned)parent);return; }
            attempt_acquired|=ACQUIRED_LLCP;
            osal_printk("[AUDIOCTRL] LLCP_BOUND acb=%u role=%u generation=%u host_tid=%ld\r\n",native_acb,native_role,generation,osal_get_current_tid());
            if(!requested_radio_role())return;
        }
        if(parent_auth.state==WS63_AUTH_IDLE) {
            audio_result auth=ws63_parent_auth_arm_before_media(&parent_auth,conn,native_acb,generation,&peer);
            if(auth==AUDIO_E_BUSY || auth==AUDIO_E_STALE)return;
            if(auth!=AUDIO_OK) { fail("parent_auth_arm",(unsigned)auth);return; }
            osal_printk("[AUDIOCTRL] PARENT_AUTH_INITIAL generation=%u conn=%u acb=%u auth=%u encrypted=%u protection=%u irq=0\r\n",
                generation,conn,native_acb,parent_auth.initial_authenticated,parent_auth.encrypted,parent_auth.protection);
#ifdef WS63_AUDIO_PARENT_FRESH_PAIR
            if(parent_auth.initial_authenticated) { fail("fresh_pair_still_authenticated",0);return; }
#endif
        }
#endif
        audio_result r=ws63_native_ssap_bind_peer(peer.addr,generation,&method_ops,&lcid);
        if(r==AUDIO_E_BUSY) return;
        if(r!=AUDIO_OK) { fail("bind",(unsigned)r); return; }
#ifdef WS63_AUDIO_PCM_SESSION
        attempt_acquired|=ACQUIRED_SSAP;
        ACQUISITION_PROBE(1);
#endif
#ifdef WS63_AUDIO_SERVICE_DB
        r=audio_service_catalog_bind(lcid,generation);
        if(r!=AUDIO_OK) { fail("catalog_bind",(unsigned)r);return; }
#ifdef WS63_AUDIO_PCM_SESSION
        attempt_acquired|=ACQUIRED_CATALOG;
        ACQUISITION_PROBE(2);
#endif
#endif
#ifdef WS63_AUDIO_SERVICE_PROPERTIES
        r=audio_service_properties_bind(conn,lcid,generation);
        if(r!=AUDIO_OK) { fail("property_bind",(unsigned)r);return; }
#ifdef WS63_AUDIO_PCM_SESSION
        attempt_acquired|=ACQUIRED_PROPERTIES;
        ACQUISITION_PROBE(3);
#endif
#if defined(WS63_AUDIO_PEER_DISCOVERY) && !defined(WS63_AUDIO_QUERY_RESPONDER)
        audio_pcm_format peer_format=audio_pcm_default_format();
        r=audio_service_properties_discovery_begin(client_id,conn,generation,&peer_format,3,uapi_tcxo_get_us());
        if(r!=AUDIO_OK) { fail("peer_discovery_begin",(unsigned)r);return; }
#endif
#endif
        bound=1; osal_printk("[AUDIOCTRL] BOUND lcid=%u generation=%u host_tid=%ld\r\n",lcid,generation,osal_get_current_tid());
#ifndef WS63_AUDIO_PCM_SECURE
        r=ws63_native_llcp_bind_peer(peer.addr,generation,llcp_event,NULL,&native_acb,&native_role);
        if(r!=AUDIO_OK) { fail("llcp_bind",(unsigned)r);return; }
#ifdef WS63_AUDIO_PCM_SESSION
        attempt_acquired|=ACQUIRED_LLCP;
        ACQUISITION_PROBE(4);
#endif
        osal_printk("[AUDIOCTRL] LLCP_BOUND acb=%u role=%u generation=%u host_tid=%ld\r\n",native_acb,native_role,generation,osal_get_current_tid());
#if defined(WS63_AUDIO_PCM_SESSION) && defined(WS63_AUDIO_SERVICE_CHANNEL)
        if(!requested_radio_role())return;
#endif
#endif
#ifdef WS63_AUDIO_IOB_ESTABLISH
        audio_iob_lifecycle_bind(native_acb,native_role,generation);
#endif
#ifdef WS63_AUDIO_QUERY_RESPONDER
#ifdef WS63_AUDIO_QUERY_SOURCE_CONFIG
        r=audio_service_session_bind_local_source(lcid,generation);
        if(r!=AUDIO_OK) { fail("query_source_bind",(unsigned)r);return; }
#ifdef WS63_AUDIO_QUERY_NATIVE_OPEN
        attempt_acquired|=ACQUIRED_SESSION;
#endif
        osal_printk("[AUDIOCTRL] QUERY_SOURCE_BOUND generation=%u lcid=%u ap=1 irq=0\r\n",generation,lcid);
#endif
        stage=16;deadline=t+15000;
#else
        ssapc_find_structure_param_t find={.type=SSAP_FIND_TYPE_PRIMARY_SERVICE,.start_hdl=1,.end_hdl=0xffff};
        if(!check(ssapc_find_structure(client_id,conn,&find),"find_services")) return;
        CONTROL_TIME(BOUND);
        stage=6;
#endif
    } else if(stage==6 && discovery_done) {
        if(discovery_status && protocol_error(discovery_status)!=0x0b) { fail("discovery_callback",discovery_status); return; }
#ifdef WS63_AUDIO_SERVICE_DB
        audio_result cr=audio_service_catalog_peer(lcid);
        if(cr==AUDIO_E_BUSY)return;
        if(cr!=AUDIO_OK) { fail("service_discovery",(unsigned)cr);return; }
#endif
#ifdef WS63_AUDIO_PEER_DISCOVERY
        /* The live SDK callbacks feed the dynamic cache. This isolated entry
         * stops BEFORE configuration/Host attachment; it cannot pretend that
         * finding compatible remote identities creates a data path. */
        audio_result discovered=audio_service_properties_discovery_poll(uapi_tcxo_get_us());
        if(discovered==AUDIO_E_BUSY)return;
        if(discovered!=AUDIO_OK) { fail("peer_discovery",(unsigned)discovered);return; }
        audio_as_peer_selection selection;uint32_t revision=0;
        discovered=audio_service_properties_discovery_snapshot(generation,&selection,&revision);
        if(discovered!=AUDIO_OK) { fail("peer_discovery_snapshot",(unsigned)discovered);return; }
        if(peer_ready_generation!=generation) {
            osal_printk("[AUDIOCTRL] PEER_DISCOVERY_READY generation=%u revision=%u directions=%u tx_ap=%u rx_ap=%u scope=compatibility-not-configuration irq=0\r\n",
                generation,revision,selection.directions,selection.transmit.ap,selection.receive.ap);
            peer_ready_generation=generation;
        }
#ifdef WS63_AUDIO_PEER_SESSION
        uint8_t discovered_media=0;audio_pcm_format selected_format=audio_pcm_default_format();
        discovered=audio_service_properties_discovery_media(generation,&discovered_media);
        if(discovered!=AUDIO_OK) { fail("peer_media_identity",(unsigned)discovered);return; }
#else
        /* Existing bench close grace, not peer completion or protocol ACK.
         * Each endpoint's independently captured result is still required. */
        not_before=t+1500;stage=9;return;
#endif
#endif
#if defined(WS63_AUDIO_SERVICE_PROPERTIES) && !defined(WS63_AUDIO_PEER_SESSION)
        audio_result property_peer=audio_service_properties_peer(client_id,conn);
        if(property_peer==AUDIO_E_BUSY)return;
        if(property_peer!=AUDIO_OK) { fail("property_peer",(unsigned)property_peer);return; }
#endif
#ifdef WS63_AUDIO_PCM_SECURE
        if(parent_auth.state==WS63_AUTH_ARMED) {
            audio_result auth=ws63_parent_auth_begin(&parent_auth,WS63_AUDIO_CONTROL_NODE==1,uapi_tcxo_get_us());
            if(auth==AUDIO_E_BUSY)return;
            if(auth!=AUDIO_OK) { fail("parent_auth_begin",(unsigned)auth);return; }
            osal_printk("[AUDIOCTRL] PARENT_AUTH_REQUEST generation=%u conn=%u acb=%u initiator=%u accepted=1 irq=0\r\n",
                generation,conn,native_acb,parent_auth.initiator);
            stage=11;deadline=t+12000;return;
        }
        if(parent_auth.state!=WS63_AUTH_CONFIRMED) { fail("parent_auth_before_media",(unsigned)parent_auth.state);return; }
#endif
#ifdef WS63_AUDIO_SERVICE_CONFIG
#ifdef WS63_AUDIO_PEER_SESSION
        audio_result session=audio_service_session_bind_peer(lcid,generation,discovered_media,&selection,revision,&selected_format);
#else
        audio_result session=audio_service_session_bind(lcid,generation,audio_service_properties_peer_media());
#endif
        if(session!=AUDIO_OK) { fail("service_config_bind",(unsigned)session);return; }
#ifdef WS63_AUDIO_PCM_SESSION
        attempt_acquired|=ACQUIRED_SESSION;
        ACQUISITION_PROBE(5);
#endif
#ifdef WS63_AUDIO_SERVICE_CHANNEL
        session=audio_service_session_channel_bind(native_acb,native_role);
        if(session!=AUDIO_OK) { fail("service_channel_bind",(unsigned)session);return; }
#ifdef WS63_AUDIO_PCM_SESSION
        attempt_acquired|=ACQUIRED_CHANNEL;
        ACQUISITION_PROBE(6);
#endif
#ifdef WS63_AUDIO_PCM_SESSION
        session=audio_service_session_parent_prepare(conn,AUDIO_WS63_PCM_DEFAULT_PERIOD_US);
        if(session==AUDIO_E_BUSY)return;
        if(session!=AUDIO_OK) { fail("parent_prepare",(unsigned)session);return; }
#if defined(WS63_AUDIO_PARENT_AUTH) && !defined(WS63_AUDIO_PCM_SECURE)
        session=ws63_parent_auth_arm(&parent_auth,conn,native_acb,generation,&peer);
        if(session==AUDIO_E_BUSY || session==AUDIO_E_STALE)return;
        if(session!=AUDIO_OK) { fail("parent_auth_arm",(unsigned)session);return; }
        osal_printk("[AUDIOCTRL] PARENT_AUTH_INITIAL generation=%u conn=%u acb=%u auth=%u encrypted=%u protection=%u irq=0\r\n",
            generation,conn,native_acb,parent_auth.initial_authenticated,parent_auth.encrypted,parent_auth.protection);
#endif
        session=audio_ws63_host_attach(native_role,WS63_AUDIO_CONTROL_NODE==1);
        if(session!=AUDIO_OK) { fail("pcm_host_attach",(unsigned)session);return; }
        pcm_attached=1;
#ifdef WS63_AUDIO_PCM_RECOVERY
        if(endpoint_parked) {
            session=audio_pcm_endpoint_resume(generation);
            if(session!=AUDIO_OK) { fail("pcm_resume",(unsigned)session);return; }
            endpoint_parked=0;
        } else
#endif
        {
            session=audio_pcm_endpoint_attach(generation);
            if(session!=AUDIO_OK) { fail("pcm_initial_attach",(unsigned)session);return; }
        }
#endif
#endif
#endif
#ifdef WS63_AUDIO_PCM_SESSION
        session=pcm_commission_begin(t);
        if(session!=AUDIO_OK) { fail("pcm_commission",(unsigned)session);return; }
#else
        if(!clock_observation(1)) return;
#ifdef WS63_AUDIO_MAP_UPDATE
        if(!native_role) {
            audio_result r=ws63_native_hci_classify(native_acb,generation,classification_map);
            osal_printk("[AUDIOCTRL] MAP_SUBMIT result=%d generation=%u map=00ffbfffffffffffff3f irq=%d\r\n",r,generation,osal_in_interrupt());
            if(r!=AUDIO_OK) { fail("classification_submit",(unsigned)r);return; }
        }
#endif
        not_before=t+1000; stage=7;
    } else if(stage==7 && t>=not_before) {
#ifdef WS63_AUDIO_MAP_UPDATE
        if(!native_role && !classification_done) {
            ws63_native_hci_result result;
            audio_result r=ws63_native_hci_take_result(native_acb,generation,&result);
            if(r==AUDIO_E_BUSY) return;
            if(r!=AUDIO_OK) { fail("classification_result",(unsigned)r);return; }
            osal_printk("[AUDIOCTRL] MAP_COMPLETE generation=%u result=%d native=%u controller=%u length=%u irq=%d\r\n",
                result.generation,result.result,result.native_status,result.controller_status,result.response_length,osal_in_interrupt());
            classification_done=1;
            if(result.result!=AUDIO_OK) { fail("classification_complete",(unsigned)result.result);return; }
        }
#endif
        /* Preserve the one-second reference comparison independently of the
         * variable-duration service commissioning campaign. The observation
         * helper records each sample only once across subsequent BUSY polls. */
        if(!clock_observation(2)) return;
#if defined(WS63_AUDIO_SERVICE_CONFIG) && !defined(WS63_AUDIO_SERVICE_CHANNEL)
        audio_result session=audio_service_session_peer(client_id,conn);
        if(session==AUDIO_E_BUSY)return;
        if(session!=AUDIO_OK) { fail("service_config_peer",(unsigned)session);return; }
#endif
        if(ws63_native_ssap_handle_exists(0xffff)) { fail("test_handle_exists",0xffff); return; }
        audio_result r=ws63_native_ssap_call(lcid,0xffff,0,NULL,0);
        if(r==AUDIO_E_BUSY) return;
        if(r!=AUDIO_OK) { fail("method_submit",(unsigned)r); return; }
        osal_printk("[AUDIOCTRL] METHOD_SUBMIT lcid=%u handle=65535 accepted=1\r\n",lcid);
        stage=8; deadline=t+35000;
#endif /* diagnostic commissioning */
    } else if(stage==8
#ifndef WS63_AUDIO_PCM_SESSION
              && method_done
#endif
    ) {
#ifndef WS63_AUDIO_PCM_SESSION
        if(!method_ok) { fail("method_result",0); return; }
#endif
#ifdef WS63_AUDIO_PCM_SESSION
#ifdef WS63_AUDIO_PCM_DUE_BEFORE_SOURCE
        /* Host/core work may have crossed a held RX target. Service it before
         * producer credit queries, source generation or arming an overdue wake. */
        WS63_HOST_STAGE(WS63_STAGE_BEFORE_SOURCE);
        audio_result before_source=audio_pcm_endpoint_service_before_source();
        if(before_source!=AUDIO_OK){fail("pcm_due_before_source",(unsigned)before_source);return;}
#endif
        WS63_HOST_STAGE(WS63_STAGE_SOURCE);
        pcm_clock_observe(t);
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_LLCP
        int pcm_result=post_llcp_source;
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
        if(post_auth_source)pcm_result=post_auth_source;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        if(turn_source)pcm_result=turn_source;
#endif
#endif
#else
        int pcm_result=0;
#endif
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
        if(!priority_ran && connected && !down
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
           && pcm_tail_eligible(pass)
#endif
        ) {
            uint64_t host_due;
            int claimed=audio_pcm_endpoint_claim_prepared(generation,&host_due);
            if(claimed<0){fail("pcm_host_source_claim",(unsigned)claimed);return;}
            if(claimed) {
                pcm_result=pcm_priority_pass(&priority_ran,&host_due);
                if(pcm_result<0 || !priority_ran){fail("pcm_host_source_note",pcm_result<0?(unsigned)pcm_result:0);return;}
            }
        }
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_PRIORITY
        if(!priority_ran) {
#endif
        pcm_result=audio_pcm_endpoint_poll();
        if(pcm_result<0) { fail("pcm_endpoint",(unsigned)pcm_result);return; }
        /* The source runs after the regular Host poll. Do not leave its newly
         * accepted copy waiting for a second bridge/FSM scheduling round. */
#ifdef WS63_AUDIO_PCM_POST_PHASES
        (void)ws63_native_work_flush_begin();
#endif
        WS63_HOST_STAGE(WS63_STAGE_FLUSH);
        audio_result dispatch=audio_ws63_host_flush_submissions();
#ifdef WS63_AUDIO_PCM_POST_PHASES
        (void)ws63_native_work_flush_end(dispatch);
#endif
        if(dispatch!=AUDIO_OK && dispatch!=AUDIO_E_BUSY && dispatch!=AUDIO_E_NO_CREDIT && dispatch!=AUDIO_E_QUEUE_FULL) {
            fail("pcm_source_dispatch",(unsigned)dispatch);return;
        }
#ifdef WS63_AUDIO_PCM_POST_FLUSH_REARM
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
        /* Ordinary (non-priority) pass only. Last opportunity to discharge
         * a due valid sink before choosing the next timer. The Host has
         * no more TX work this turn. Keep the one real tail FIFO check below. */
        if(!pcm_result && dispatch==AUDIO_OK && channel_poll==AUDIO_OK && auth_confirmed &&
           !pass->tried && pcm_play_live(generation,conn)) {
            audio_result played=audio_service_session_play_before_rearm(generation);
            if(played!=AUDIO_OK && played!=AUDIO_E_BUSY) {
                fail("pcm_before_rearm",(unsigned)played);return;
            }
        }
#endif
        audio_result rearmed=audio_pcm_endpoint_rearm_after_flush(generation);
        if(rearmed!=AUDIO_OK){fail("pcm_post_flush_rearm",(unsigned)rearmed);return;}
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_PRIORITY
        } /* exactly one source poll/flush pair in a Host callback */
#endif
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
        /* Cover an IRQ arriving in control or the single TX pass. No
         * second source claim, callback or wait for a predicted RX. */
        audio_result tail=pcm_ingress_edge(channel_poll,auth_confirmed,conn,2);
        if(tail!=AUDIO_OK){fail("pcm_rx_after_source",(unsigned)tail);return;}
#endif
#if defined(WS63_AUDIO_PCM_DUE_SERVICE) && !WS63_AUDIO_PCM_DUE_ENTRY
        WS63_HOST_STAGE(WS63_STAGE_DUE_TAIL);
        audio_result due_service=audio_pcm_endpoint_service_due();
        if(due_service!=AUDIO_OK){fail("pcm_due_service",(unsigned)due_service);return;}
#endif
#ifdef WS63_AUDIO_PCM_DUE_AFTER_SOURCE
        WS63_HOST_STAGE(WS63_STAGE_AFTER_SOURCE);
        audio_result after=audio_pcm_endpoint_service_after_source();
        if(after!=AUDIO_OK){fail("pcm_due_after_source",(unsigned)after);return;}
#endif
#ifdef WS63_AUDIO_PCM_RECOVERY
        if(audio_pcm_endpoint_received_frames(generation))CONTROL_TIME(RX);
        if(reconnect.phase==AUDIO_RECONNECT_CONNECTING && audio_pcm_endpoint_received_frames(generation)) {
            uint64_t elapsed=now()-reconnect.loss_ms;
            if(audio_reconnect_received(&reconnect)==AUDIO_OK)
                osal_printk("[AUDIOCTRL] RECOVERY_PCM generation=%u elapsed_ms=%llu scope=formal-local-rx irq=0\r\n",generation,(unsigned long long)elapsed);
        }
#endif
        if(!pcm_result)return;
#if defined(WS63_AUDIO_PARENT_AUTH) && !defined(WS63_AUDIO_PCM_SECURE)
        /* A successful protocol RELEASE alone is insufficient. Close the local
         * service only after actual native/media retirement, prohibiting new
         * configurations while the parent changes its security state. */
        if(parent_auth.state==WS63_AUTH_ARMED) {
            audio_result quiet=audio_service_session_reuse(generation);
            if(quiet==AUDIO_E_BUSY)return;
            if(quiet!=AUDIO_OK) { fail("parent_auth_media_idle",(unsigned)quiet);return; }
            audio_service_session_close();
            quiet=audio_service_session_media_quiescent(generation);
            if(quiet!=AUDIO_OK) { fail("parent_auth_media_close",(unsigned)quiet);return; }
            audio_result auth=ws63_parent_auth_begin(&parent_auth,WS63_AUDIO_CONTROL_NODE==1,uapi_tcxo_get_us());
            if(auth!=AUDIO_OK) { fail("parent_auth_begin",(unsigned)auth);return; }
            osal_printk("[AUDIOCTRL] PARENT_AUTH_REQUEST generation=%u conn=%u acb=%u initiator=%u accepted=1 irq=0\r\n",
                generation,conn,native_acb,parent_auth.initiator);
            stage=11;deadline=t+12000;return;
        }
#endif
        audio_result stack_result=ws63_host_stack_report();
        if(stack_result!=AUDIO_OK) { fail("pcm_host_stack",(unsigned)stack_result);return; }
#elif defined(WS63_AUDIO_SERVICE_CHANNEL)
        int channel_result=configured_channel_exercise();
        if(channel_result<0) { fail("configured_channel",(unsigned)channel_result);return; }
        if(!channel_result)return;
#elif defined(WS63_AUDIO_IOB_ESTABLISH)
        int iob_result=audio_iob_lifecycle_poll();
        if(iob_result==2) {
            errcode_t r=sle_disconnect_remote_device(&peer);
            osal_printk("[AUDIOCTRL] IOB_PARENT_DROP result=%u irq=%d\r\n",r,osal_in_interrupt());
            if(!check(r,"iob_parent_drop")) return;
            return;
        }
        if(iob_result<0) { fail("iob_lifecycle",(unsigned)iob_result);return; }
        if(!iob_result) return;
#else
        if(!iob_reject_exchange()) return;
#endif
#ifdef WS63_AUDIO_HCI_FRAGMENT_PROBE
        if(connected) {
            audio_result probe_result=ws63_native_hci_fragment_probe(native_acb);
            if(probe_result==AUDIO_E_BUSY)return;
            if(probe_result!=AUDIO_OK) { fail("hci_fragment_probe",(unsigned)probe_result);return; }
        }
#endif
        not_before=t+1500;
#ifdef WS63_AUDIO_PCM_RECOVERY
        if(stop_requested)not_before=t; /* real endpoint RELEASE already complete */
#endif
        stage=9;
#ifdef WS63_AUDIO_PARENT_AUTH
    } else if(stage==11) {
#ifdef WS63_AUDIO_PCM_AUTH_BUDGET
        audio_result auth=auth_budget_poll();
#else
        WS63_HOST_STAGE(WS63_STAGE_AUTH);
        audio_result auth=ws63_parent_auth_poll(&parent_auth,uapi_tcxo_get_us());
#endif
        if(auth==AUDIO_E_BUSY)return;
        if(auth!=AUDIO_OK) { fail("parent_auth_complete",(unsigned)auth);return; }
#ifdef WS63_AUDIO_PCM_GFSK2M_AC1
        osal_printk("[AUDIOCTRL] PCM_GFSK2M_SUITE version=1 generation=%u node=%u conn=%u acb=%u cipher=%u kdf=%u integrity=%u protection=%u irq=0\r\n",
            generation,WS63_AUDIO_CONTROL_NODE,conn,native_acb,parent_auth.crypto_algo,
            parent_auth.key_deriv_algo,parent_auth.integr_chk_ind,parent_auth.protection);
#endif
        osal_printk("[AUDIOCTRL] PARENT_MATERIAL_READY generation=%u acb=%u algorithm=%u key_seen=%u iv_seen=%u sealed=%u scope=native-input-not-ISO irq=0\r\n",
            generation,native_acb,parent_auth.material.algorithm,parent_auth.material.key_seen,
            parent_auth.material.iv_seen,parent_auth.material.sealed);
        osal_printk("[AUDIOCTRL] PARENT_AUTH_CONFIRMED generation=%u conn=%u acb=%u auth=%u encrypted=%u protection=%u auth_seen=%u pair_seen=%u api=%u auth_status=%u pair_status=%u elapsed_us=%llu scope=parent-only irq=0\r\n",
            generation,conn,native_acb,parent_auth.authenticated,parent_auth.encrypted,parent_auth.protection,
            parent_auth.auth_seen,parent_auth.pair_seen,parent_auth.api_status,parent_auth.auth_status,parent_auth.pair_status,
            (unsigned long long)(parent_auth.completed_us-parent_auth.requested_us));
#ifdef WS63_AUDIO_PCM_SECURE
        stage=6;deadline=t+35000;return; /* configure only after real security */
#else
        stage=12;deadline=t+3000;
#endif
    } else if(stage==12 || stage==13) {
        /* Do not count a borrowed read callback as verified protected traffic:
         * recheck exact live parent security before issuing AND accepting it. */
#ifdef WS63_AUDIO_PCM_AUTH_BUDGET
        audio_result auth=auth_budget_poll();
#else
        WS63_HOST_STAGE(WS63_STAGE_AUTH);
        audio_result auth=ws63_parent_auth_poll(&parent_auth,uapi_tcxo_get_us());
#endif
        if(auth==AUDIO_E_BUSY)return;
        if(auth!=AUDIO_OK) { fail("parent_auth_traffic_state",(unsigned)auth);return; }
        audio_result read=stage==12?audio_service_properties_recheck_begin(client_id,conn,generation,0x101a,uapi_tcxo_get_us()):
            audio_service_properties_recheck_poll(conn,generation,uapi_tcxo_get_us());
        if(read==AUDIO_E_BUSY)return;
        if(read!=AUDIO_OK) { fail("parent_auth_traffic_read",(unsigned)read);return; }
        if(stage==12) { stage=13;return; }
        osal_printk("[AUDIOCTRL] PARENT_AUTH_TRAFFIC generation=%u conn=%u acb=%u auth=%u encrypted=%u protection=%u requests=1 completed=1 scope=standard-SSAP-not-ISO irq=0\r\n",
            generation,conn,native_acb,parent_auth.authenticated,parent_auth.encrypted,parent_auth.protection);
        audio_result stack_result=ws63_host_stack_report();
        if(stack_result!=AUDIO_OK) { fail("parent_auth_traffic_stack",(unsigned)stack_result);return; }
        stage=9;not_before=t+1500;
#endif
    } else if(stage==9 && (down || t>=not_before)) {
        if(connected && !check(sle_disconnect_remote_device(&peer),"disconnect")) return;
        stage=10; deadline=t+10000;
    } else if(stage==10 && down) {
#ifdef WS63_AUDIO_SERVICE_DB
        audio_result cache_retired=audio_service_catalog_retire(lcid,generation);
        if(cache_retired==AUDIO_E_BUSY)return;
        if(cache_retired!=AUDIO_OK) { fail("catalog_retire",(unsigned)cache_retired);return; }
#endif
#ifdef WS63_AUDIO_SERVICE_PROPERTIES
        audio_result properties_retired=audio_service_properties_retire(conn,lcid,generation);
        if(properties_retired==AUDIO_E_BUSY)return;
        if(properties_retired!=AUDIO_OK) { fail("property_retire",(unsigned)properties_retired);return; }
        if(cache_reported_generation!=generation) {
            osal_printk("[AUDIOCTRL] PEER_CACHE_RETIRED generation=%u conn=%u lcid=%u local_db=retained irq=0\r\n",generation,conn,lcid);
            cache_reported_generation=generation;
        }
#endif
#ifdef WS63_AUDIO_PCM_SESSION
        audio_result watch_retired=retire_pcm_watch(0);
        if(watch_retired==AUDIO_E_BUSY)return;
        if(watch_retired!=AUDIO_OK) { fail("prebind_retire",(unsigned)watch_retired);return; }
#endif
#ifdef WS63_AUDIO_PCM_SESSION
        /* Diagnostic snapshots must not extend failure-to-retry latency. Their
         * storage owns values only; flush after this real normal media teardown. */
#if defined(WS63_AUDIO_PEER_DISCOVERY) && !defined(WS63_AUDIO_PEER_SESSION) && !defined(WS63_AUDIO_QUERY_MEDIA)
        if(0) /* this entry never attached an endpoint; keep no fake PCM report */
#endif
        {
        audio_result reports=audio_pcm_endpoint_reports_flush();
        if(reports==AUDIO_E_BUSY)return;
        if(reports!=AUDIO_OK)
            osal_printk("[AUDIOCTRL] RETIRED_REPORT_UNAVAILABLE generation=%u result=%d irq=0\r\n",generation,reports);
        CONTROL_TIME(NORMAL_QUIET);
        control_timing_report();
        pcm_clock_report();
        }
#endif
        audio_radio_reference retired;
        audio_result reference_result=ws63_native_llcp_reference(native_acb,generation,&retired);
        if(reference_result!=AUDIO_E_STATE) { fail("clock_retired",(unsigned)reference_result);return; }
        if(clock_samples) {
            audio_result parent_result=ws63_native_llcp_parent_validate(&first_parent,&retired);
            if(parent_result!=AUDIO_E_STATE) { fail("parent_retired",(unsigned)parent_result);return; }
            osal_printk("[AUDIOCTRL] PARENT_RETIRED result=%d\r\n",parent_result);
        } else {
            osal_printk("[AUDIOCTRL] PARENT_RETIRED observed=0 scope=no-reference-sample\r\n");
        }
        audio_result close_result=ws63_native_llcp_quiescent(native_acb,generation);
        if(close_result==AUDIO_E_BUSY)close_result=ws63_native_llcp_close(native_acb);
        if(close_result==AUDIO_E_BUSY) return;
        if(close_result!=AUDIO_OK) { fail("llcp_close",(unsigned)close_result);return; }
#ifdef WS63_AUDIO_PCM_SESSION
#ifdef WS63_AUDIO_PEER_DISCOVERY
        /* This entry owns ACB/SSAP but never constructed a media parent
         * session. Retire that owner only if it was actually acquired; never
         * create a fake owner or ignore a failed retirement to finish. */
        if(attempt_acquired&ACQUIRED_SESSION)
#endif
        {
        audio_result update_retired=audio_service_session_parent_retire(generation);
        if(update_retired==AUDIO_E_BUSY)return;
        if(update_retired!=AUDIO_OK) { fail("parent_update_retire",(unsigned)update_retired);return; }
        }
#endif
#ifdef WS63_AUDIO_PARENT_AUTH
        audio_result auth_retired=parent_auth_retired();
        if(auth_retired==AUDIO_E_BUSY)return;
        if(auth_retired!=AUDIO_OK || parent_auth.fault) {
            fail("parent_auth_retire",(unsigned)(auth_retired?auth_retired:parent_auth.fault));return;
        }
#endif
        osal_printk("[AUDIOCTRL] CLOCK_RETIRED result=%d\r\n",reference_result);
#ifdef WS63_AUDIO_PCM_SOURCE_HANDOFF
        osal_printk("[AUDIOCTRL] SOURCE_HANDOFF version=1 parent=%u yields=%u resumes=%u stale=%u controls=%u pending=%u errors=%u owner=existing-host-slot irq=0\r\n",
            source_handoff.parent,source_handoff.yields,source_handoff.resumes,source_handoff.stale,
            source_handoff.control_entered,source_handoff.pending,source_handoff.errors);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_LLCP
        osal_printk("[AUDIOCTRL] SOURCE_AFTER_LLCP version=1 parent=%u checks=%u runs=%u saturated=%u scope=guarded-host-poll irq=0\r\n",
            generation,source_after_llcp.checks,source_after_llcp.runs,source_after_llcp.saturated);
#endif
#ifdef WS63_AUDIO_PCM_CLAIM_BEFORE_ROOT_RX
        osal_printk("[AUDIOCTRL] SOURCE_BEFORE_ROOT_RX version=1 runs=%u scope=boot-level-guarded-host-polls irq=0\r\n",
            source_before_root_runs);
#endif
#ifdef WS63_AUDIO_PCM_CHANNEL_TAIL_RX
        osal_printk("[AUDIOCTRL] CHANNEL_TAIL_RX version=1 parent=%u checks=%u attempts=%u saturated=%u scope=held-receive irq=0\r\n",
            channel_tail_rx.parent,channel_tail_rx.checks,channel_tail_rx.attempts,channel_tail_rx.saturated);
#endif
        ws63_llcp_stats llcp;ws63_native_llcp_get_stats(&llcp);
        osal_printk("[AUDIOCTRL] LLCP_END close=%d destroyed=%u queued=%u submitted=%u received=%u\r\n",close_result,llcp.destroyed,llcp.queued,llcp.submitted,llcp.received);
#ifdef WS63_AUDIO_QUERY_NATIVE_OPEN
        query_open_ingress_report();
#endif
        ws63_native_ssap_stats stats; ws63_native_ssap_get_stats(&stats);
#ifdef WS63_AUDIO_PCM_SESSION
#if defined(WS63_AUDIO_PEER_DISCOVERY) && !defined(WS63_AUDIO_PEER_SESSION) && !defined(WS63_AUDIO_QUERY_MEDIA)
        osal_printk("[AUDIOCTRL] END bound=%u native_disconnect=%u detach_failed=%u rx=%u tx=%u scope=peer-discovery-not-PCM\r\n",bound,stats.native_disconnect,stats.detach_failed,stats.received,stats.send_accepted);
#else
        osal_printk("[AUDIOCTRL] END bound=%u native_disconnect=%u detach_failed=%u rx=%u tx=%u scope=pcm-control\r\n",bound,stats.native_disconnect,stats.detach_failed,stats.received,stats.send_accepted);
#endif
#else
        osal_printk("[AUDIOCTRL] END expected_rejection=%u bound=%u native_disconnect=%u detach_failed=%u rx=%u tx=%u scope=control-only\r\n",method_ok,bound,stats.native_disconnect,stats.detach_failed,stats.received,stats.send_accepted);
#endif
#ifndef WS63_AUDIO_DEVICE_SERVER
        if(WS63_AUDIO_CONTROL_NODE==2) { (void)sle_stop_announce(1); (void)sle_remove_announce(1); }
#endif
#ifdef WS63_AUDIO_IOB_ESTABLISH
        audio_result verdict=audio_iob_lifecycle_verdict();
        if(verdict!=AUDIO_OK) { fail("pcm_verdict_after_cleanup",(unsigned)verdict);return; }
#endif
        stage=98;
    }
}
