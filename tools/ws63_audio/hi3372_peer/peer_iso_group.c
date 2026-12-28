#include "peer_iso_group.h"
#if defined(HI3372_FT2_PILOT)
#error "FT2 pilot is defined by the selected stock profile"
#elif defined(HI3372_STOCK_PEER_FT2_2M) && defined(HI3372_STOCK_PEER_FT2_2M_P0)
#error "Select exactly one FT2 pilot profile"
#elif defined(HI3372_STOCK_PEER_FT2_2M)
#define HI3372_FT2_PILOT 2
#elif defined(HI3372_STOCK_PEER_FT2_2M_P0)
#define HI3372_FT2_PILOT 0
#endif
#if defined(HI3372_FT2_PILOT) && (defined(HI3372_STOCK_PEER_GFSK_2M) || defined(HI3372_MEMBER_EVENTS) || \
    !defined(HI3372_STOCK_PEER_SCHEDULE) || !defined(HI3372_TRACE_MEMBER_HCI) || !defined(HI3372_NATIVE_LABEL_CONTROL) || \
    !defined(HI3372_NATIVE_FIXED_GROUP) || !defined(HI3372_NATIVE_HOST_SDU) || !defined(HI3372_NATIVE_MEDIA) || \
    !defined(HI3372_RETIRE_HOST_DROP) || !defined(HI3372_MEDIA_RESTART) || !defined(HI3372_RESTART_SLOTS) || \
    defined(HI3372_STANDARD_FIXED_GROUP) || defined(HI3372_NATIVE_STANDARD_CREATE))
#error "FT2 is reserved for the retained outbound 2 MHz member"
#endif
#if defined(HI3372_MEDIA_RESTART) && (!defined(HI3372_NATIVE_MEDIA) || !defined(HI3372_TRACE_TX_DISPATCH))
#error "Same-member restart needs the installed media owner and both Host dispatch receipts"
#endif
#include "soc_osal.h"
#include <stddef.h>
#ifdef HI3372_NATIVE_CONTROLLER_GROUP
#include "sle_connection_manager.h"
#ifdef HI3372_NATIVE_HOST_SDU
#if (!defined(HI3372_STOCK_PEER_GFSK_2M) && !defined(HI3372_FT2_PILOT)) || \
    defined(HI3372_LOCAL_LABEL_UPDATE) || defined(HI3372_NATIVE_INCOMING_CONTROL)
#error "DLI paths require the single-owner 2 MHz outbound member"
#endif
#include "pcm_path_native.h"
#ifdef HI3372_NATIVE_MEDIA
#include "peer_source_identity.h"
#include "peer_configure.h"
#include "peer_local_audio.h"
#include "pcm_media_native.h"
#endif
#endif
#include <string.h>
#endif

/* Pinned demo_bmic_rx libbth_gle.a. These wrappers observe the original Host
 * calls. They never retain or modify a vendor group pointer. */
extern uint32_t sle_iso_init_group(uint8_t, uint8_t, uint8_t *, uint8_t *);
extern uint32_t sle_iso_deinit_group(uint8_t, uint8_t);
extern const uint8_t *gle_dm_iso_get_group_info(uint8_t, uint8_t);
extern uint8_t *__real_gle_dm_iso_create_group_info(uint8_t, uint8_t, uint8_t, uint8_t);
extern void __real_gle_dm_iso_rmv_group_info(uint8_t, uint8_t);

enum { GROUP_NEW, GROUP_RESERVING, GROUP_READY, GROUP_RETIRING, GROUP_RETIRED, GROUP_FAULT,
       GROUP_PROGRAMMING, GROUP_PROGRAMMED, GROUP_REMOVED_AFTER_LOSS };
enum { GROUP_UNICAST = 0, RESERVE_WAIT_MS = 500, POLL_MS = 10 };
static struct {
    uint32_t magic, version, size, generation, conn, phase;
    uint32_t init_rc, deinit_rc, creates, removes, wrong, host_new, host_gone;
    uint32_t set, group, host_set, host_member;
} record __asm__("hi3372_pcm_iso_group_record") __attribute__((used));
_Static_assert(sizeof(record) == 68, "group receipt layout");

#ifdef HI3372_NATIVE_CONTROLLER_GROUP
#ifdef HI3372_NATIVE_FIXED_GROUP
/* Pinned sle_srv_isom v1 takes the 16-byte group and 30-byte QoS records
 * used by the stock SSF path. Its group interval uses 250 us units. */
typedef struct {
    uint32_t tx_interval, rx_interval;
    uint16_t group_interval;
    uint8_t tx_flush, rx_flush, allocation, adaptation;
    /* demo_bmic_rx gle_set_iso_group_param_v1+0x78 reads this byte. Its
     * meaning is private. Match the two stock profiles, never C padding. */
    uint8_t host_byte14;
} native_group_profile;
typedef struct {
    uint16_t profile, events, tx_max_sdu, rx_max_sdu, tx_max_pdu, rx_max_pdu;
    uint16_t tx_frame, rx_frame, tx_bw, rx_bw, tx_mcs, rx_mcs, tx_pilot, rx_pilot;
    uint8_t tx_bn, rx_bn;
} native_member_qos;
_Static_assert(sizeof(native_group_profile)==16 && offsetof(native_group_profile,adaptation)==13 &&
               offsetof(native_group_profile,host_byte14)==14 &&
               sizeof(native_member_qos)==30 && offsetof(native_member_qos,tx_bn)==28, "fixed profile ABI");
#ifdef HI3372_STANDARD_FIXED_GROUP
enum { SET_GROUP_OPCODE=0x2802, ORIGINAL_SET_WIRE=35, FORWARDED_SET_WIRE=35, TRANSPORT_WIRE=44, RECEIPT_VERSION=6 };
#else
enum { SET_GROUP_OPCODE=0x2811, ORIGINAL_SET_WIRE=36, FORWARDED_SET_WIRE=36, TRANSPORT_WIRE=44, RECEIPT_VERSION=5 };
#endif
#else
/* sle_srv_isom v2 copies four 32-bit inputs followed by the two byte modes. */
typedef struct {
    uint32_t tx_interval, rx_interval, tx_latency, rx_latency;
    uint8_t allocation, adaptation;
} native_group_profile;
typedef struct { uint16_t tx_max_sdu, rx_max_sdu; uint8_t tx_rtn, rx_rtn; } native_member_qos;
_Static_assert(offsetof(native_group_profile,adaptation)==17 && sizeof(native_member_qos)==6, "automatic profile ABI");
enum { SET_GROUP_OPCODE=0x2801, ORIGINAL_SET_WIRE=23, FORWARDED_SET_WIRE=22, TRANSPORT_WIRE=28, RECEIPT_VERSION=4 };
#endif
typedef struct { uint8_t member, count; const native_member_qos *qos; } native_member_profile;
typedef struct { uint16_t parent; uint8_t id; } native_group_member;
typedef struct {
    void (*configured)(uint8_t, uint8_t, uint8_t, const native_group_member *, uint16_t);
    void (*removed)(uint8_t, uint8_t, uint8_t);
    void (*state_changed)(uint8_t, uint8_t, const uint8_t *, uint8_t, uint8_t);
    void (*connect_request)(uint8_t,uint8_t,const uint8_t *);
    void (*before_label[2])(void);
    void (*label_report)(uint8_t, uint8_t, const uint8_t *, const void *, uint8_t);
    void (*slot7)(void);
    void (*path_set)(uint8_t, uint8_t, const uint8_t *, uint8_t, uint8_t);
    void (*path_removed)(uint8_t, uint8_t, const uint8_t *, uint8_t, uint8_t);
    void (*slot10)(void);
} native_iso_callbacks;
_Static_assert(sizeof(native_group_member)==4, "native group member fields");
#if UINTPTR_MAX == UINT32_MAX
_Static_assert(sizeof(native_member_profile)==8 && offsetof(native_member_profile,qos)==4 &&
               sizeof(native_iso_callbacks)==44 && offsetof(native_iso_callbacks,connect_request)==12 &&
               offsetof(native_iso_callbacks,label_report)==24 &&
               offsetof(native_iso_callbacks,path_set)==32 && offsetof(native_iso_callbacks,path_removed)==36,
               "RV32 ISO callbacks/profile layout");
#endif
extern uint32_t sle_iso_register_callbacks(const native_iso_callbacks *);
#ifdef HI3372_STANDARD_FIXED_GROUP
extern void *pack_hci_gle_par(uint32_t opcode,uint8_t owner_class);
extern void gle_hci_cmd_send_proc(void *command,const uint8_t *body,uint16_t length,uint32_t owner);
#elif defined(HI3372_NATIVE_FIXED_GROUP)
extern uint32_t sle_iso_set_group_param_v1(uint8_t, uint8_t, const native_group_profile *, uint8_t,
                                           const native_member_profile *);
#else
extern uint32_t sle_iso_set_group_param_v2(uint8_t, uint8_t, const native_group_profile *, uint8_t,
                                           const native_member_profile *);
#endif
extern uint32_t sle_iso_remove_group(uint8_t, uint8_t);
extern void __real_gle_hci_cmd_send_proc(void *, const uint8_t *, uint16_t, uint32_t);
extern void __real_gle_hci_command_remove(void *, uint8_t *, uint16_t, uint32_t);
extern bool __real_gle_dm_iso_update_group_info(uint8_t *, uint16_t, uint8_t, const uint16_t *);
extern uint32_t __real_hci_data_send(const uint8_t *, uint16_t);

/* recv_hci_data_buff_gle_event constructs this view for the original FSM
 * receiver. Its buffer ends at one-past-end and starts with type and length. */
typedef struct { uint32_t source; const uint8_t *begin, *end; } native_event_message;
#if UINTPTR_MAX == UINT32_MAX
_Static_assert(sizeof(native_event_message)==12, "RV32 native event message");
#endif
extern void __real_hci_tl_gle_recv_event_proc(uint32_t, uint32_t, native_event_message *);

typedef struct {
    uint32_t events, reason, length, present;
    uint8_t body[12];
} native_command_result;

typedef struct {
    uint32_t calls, length, returns, first_rc;
    uint8_t wire[TRANSPORT_WIRE];
} native_transport_tx;

static struct {
    uint32_t magic, version, size, generation, conn, role_rc, role, register_rc, set_rc, remove_rc;
    uint32_t set_done, set_status, remove_done, remove_status, count, member, group_handle, member_handle;
    uint32_t set_len, remove_len, conflict;
    uint8_t set_wire[ORIGINAL_SET_WIRE], remove_set;
    uint32_t sent_len;
    uint8_t sent_wire[FORWARDED_SET_WIRE];
    native_command_result set_result, remove_result;
    native_transport_tx set_transport, remove_transport;
    native_command_result set_ingress, remove_ingress;
} controller __asm__("hi3372_pcm_iso_controller_record") __attribute__((used));
#ifdef HI3372_STANDARD_FIXED_GROUP
_Static_assert(sizeof(controller)==392 && offsetof(typeof(controller),sent_len)==120 &&
               offsetof(typeof(controller),set_result)==160, "standard fixed Controller receipt layout");
#elif defined(HI3372_NATIVE_FIXED_GROUP)
_Static_assert(sizeof(controller)==396 && offsetof(typeof(controller),sent_len)==124 &&
               offsetof(typeof(controller),set_result)==164 && sizeof(native_command_result)==28,
               "fixed Controller receipt layout");
#else
_Static_assert(sizeof(controller)==336 && offsetof(typeof(controller),sent_len)==108 &&
               offsetof(typeof(controller),set_result)==136 && sizeof(native_command_result)==28,
               "controller group receipt layout");
#endif

static uint16_t read16(const uint8_t *data) { return (uint16_t)(data[0] | (uint16_t)(data[1] << 8)); }

#ifdef HI3372_NATIVE_INCOMING_CONTROL
/* Pinned libbth_gle .rodata.g_gle_iso_cbk dispatches 0x38 to
 * gle_aa_iso_iob_create_request_cbk and 0x3a to the IMB callback. */
enum { IOB_MEMBER_REQUEST=0x38, IMB_MEMBER_REQUEST=0x3a, INCOMING_WAITING=3 };
static struct {
    uint32_t magic,version,size,generation,conn,set,label,role_rc,role,register_rc;
    /* Keep the existing SWD receipt offsets. The offline fields historically
     * named standard/native correspond to IOB/IMB in this order. */
    uint32_t iob,imb,iob_handle,imb_handle,foreign,requests,early_state;
    uint32_t response_issued,response_rc,linked,cleared;
} incoming __asm__("hi3372_pcm_iso_incoming_record") __attribute__((used));
_Static_assert(sizeof(incoming)==84,"incoming ISO receipt ABI");

#ifdef HI3372_INCOMING_LABEL_OBSERVE
enum { INCOMING_LABEL_REPORT=0x61 };
static struct {
    uint32_t magic,version,size,generation,conn,role_rc,role,register_rc;
    uint32_t ingress,ingress_length,reports;
    uint32_t set,type,info_present,report_conn,label,parameters_present,status;
    uint8_t ingress_prefix[10];
} label_observation __asm__("hi3372_pcm_iso_incoming_label_record") __attribute__((used));
_Static_assert(sizeof(label_observation)==84 && offsetof(typeof(label_observation),ingress_prefix)==72,
               "incoming label observation ABI");

/* Caller holds the Host receive IRQ guard. Capture only the identity/length
 * prefix of the stock event, then allow the unmodified native dispatch. */
static void incoming_label_event(uint16_t type,const uint8_t *body,uint16_t length)
{
    if(!label_observation.generation || type!=INCOMING_LABEL_REPORT)return;
    if(!label_observation.ingress) {
        size_t copy=length<sizeof(label_observation.ingress_prefix)?length:sizeof(label_observation.ingress_prefix);
        label_observation.ingress_length=length;
        memcpy(label_observation.ingress_prefix,body,copy);
    }
    if(label_observation.ingress!=UINT32_MAX)++label_observation.ingress;
}

static void incoming_label_report(uint8_t set,uint8_t type,const uint8_t *info,const void *parameters,uint8_t status)
{
    unsigned irq=osal_irq_lock();
    if(label_observation.generation) {
        if(!label_observation.reports) {
            label_observation.set=set;
            label_observation.type=type;
            label_observation.info_present=info!=NULL;
            label_observation.report_conn=info?read16(info):UINT32_MAX;
            label_observation.label=info?info[2]:UINT32_MAX;
            label_observation.parameters_present=parameters!=NULL;
            label_observation.status=status;
        }
        if(label_observation.reports!=UINT32_MAX)++label_observation.reports;
    }
    osal_irq_restore(irq);
}
#endif

static void incoming_event(uint16_t type,const uint8_t *body,uint16_t length)
{
    if(!incoming.generation || (type!=IOB_MEMBER_REQUEST && type!=IMB_MEMBER_REQUEST))return;
    if(length!=6 || read16(body)!=incoming.conn || body[4]!=incoming.set ||
       body[5]!=incoming.label || read16(body+2)>0xfff) {
        ++incoming.foreign;
    } else if(type==IOB_MEMBER_REQUEST) {
        ++incoming.iob;
        incoming.iob_handle=read16(body+2);
    } else {
        ++incoming.imb;
        incoming.imb_handle=read16(body+2);
    }
}
#endif

#ifdef HI3372_TRACE_MEMBER_HCI
enum {
    MEMBER_TRACE_LIMIT=24, MEMBER_SECURITY_HOST=0x9c28, MEMBER_SECURITY_DLI=0x1c28,
    MEMBER_CREATE_HOST=0xa812, MEMBER_CREATE_DLI=0x2812,
    MEMBER_LABEL_HOST=0xa80f, MEMBER_LABEL_DLI=0x280f,
    MEMBER_UPDATE_HOST=0xa810, MEMBER_UPDATE_DLI=0x2810,
    MEMBER_STANDARD_CREATE=0x2803, MEMBER_STANDARD_HOST=0xa803,
    MEMBER_TRACE_QUEUE=1, MEMBER_TRACE_SEND, MEMBER_TRACE_SENT, MEMBER_TRACE_INGRESS, MEMBER_TRACE_RETIRE,
    MEMBER_TRACE_CALLBACK, MEMBER_TRACE_LABEL_REPORT, MEMBER_TRACE_UPDATE_RETURN
};
typedef struct {
    uint32_t detail;
    uint16_t opcode, length;
    uint8_t stage, captured, prefix[8];
} member_trace_row;
static struct {
    uint32_t magic, version, size, generation, conn, set, handle, used, overflow;
    member_trace_row entries[MEMBER_TRACE_LIMIT];
} member_trace __asm__("hi3372_pcm_member_hci_record") __attribute__((used));
_Static_assert(sizeof(member_trace_row)==20 && sizeof(member_trace)==516,"member HCI trace ABI");
#ifdef HI3372_FT2_PILOT
/* FT21. Keep only the two public DLI bodies in the existing ingress owner.
 * A short, foreign, reversed or duplicate event can never certify this pair. */
typedef struct { uint16_t type,length; uint8_t body[36]; } ft2_row;
static struct {
    uint32_t magic,generation;
    uint16_t conn,handle;
    uint8_t set,seen,invalid,reserved;
    ft2_row rows[2];
} ft2 __asm__("hi3372_ft2_events") __attribute__((used));
_Static_assert(sizeof(ft2_row)==40 && sizeof(ft2)==96,"FT2 public indications v1");

static void ft2_event_locked(uint16_t type,const uint8_t *p,uint16_t n)
{
    if(type!=0x61 && type!=0x62)return;
    unsigned i=type-0x61,bit=1u<<i;
    if(ft2.seen&bit) { ft2.invalid|=bit; return; }
    if(ft2.seen!=i)ft2.invalid|=bit;
    ft2.seen|=bit;
    ft2_row *row=&ft2.rows[i];
    row->type=type;
    row->length=n;
    if(!ft2.generation || ft2.generation!=member_trace.generation || ft2.conn!=member_trace.conn ||
       ft2.set!=member_trace.set || ft2.handle!=member_trace.handle || n!=36-i ||
       read16(p+1+i)!=ft2.conn || read16(p+3+i)!=ft2.handle ||
       (!i && (p[5]!=ft2.set || p[6] || p[19]!=1 || p[20])) || (i && p[1])) {
        ft2.invalid|=bit;
        return;
    }
    if(p[0])ft2.invalid|=bit;
    memcpy(row->body,p,n);
}
#endif
#ifdef HI3372_MEMBER_EVENTS
#if !defined(HI3372_NATIVE_LABEL_CONTROL) || !defined(HI3372_NATIVE_MEDIA) || defined(HI3372_NATIVE_INCOMING_CONTROL)
#error "member events require the existing single-member outbound owner"
#endif
#include "peer_member_events.h"
hi3372_member_events hi3372_pcm_event_record __attribute__((used));
#endif
#ifdef HI3372_NATIVE_STANDARD_CREATE
static bool standard_retire_returned;
#endif

/* Every writer holds the original wrapper's IRQ guard. Only format, status,
 * identity and the non-secret create command body can enter the journal. */
static bool member_trace_opcode(uint16_t opcode)
{
    return member_trace.generation && (opcode==MEMBER_SECURITY_HOST || opcode==MEMBER_SECURITY_DLI ||
           opcode==MEMBER_CREATE_HOST || opcode==MEMBER_CREATE_DLI || opcode==MEMBER_LABEL_HOST ||
           opcode==MEMBER_STANDARD_CREATE || opcode==MEMBER_STANDARD_HOST || opcode==MEMBER_LABEL_DLI ||
           opcode==MEMBER_UPDATE_HOST || opcode==MEMBER_UPDATE_DLI);
}

static void member_trace_locked(uint8_t stage,uint16_t opcode,const uint8_t *bytes,uint16_t length,uint32_t detail)
{
    if (member_trace.used==MEMBER_TRACE_LIMIT) {
        if (member_trace.overflow!=UINT32_MAX) ++member_trace.overflow;
        return;
    }
    member_trace_row *row=&member_trace.entries[member_trace.used++];
    row->opcode=opcode;
    row->stage=stage;
    row->length=length;
    row->detail=detail;
    if (bytes && opcode!=MEMBER_SECURITY_HOST && opcode!=MEMBER_SECURITY_DLI) {
        row->captured=length<sizeof(row->prefix)?length:sizeof(row->prefix);
        memcpy(row->prefix,bytes,row->captured);
    }
}
#endif

static void command_sample(native_command_result *sample, const uint8_t *body, uint16_t length, uint32_t reason)
{
    if (sample->events==UINT32_MAX) return;
    if (!sample->events) {
        sample->reason=reason;
        sample->length=length;
        sample->present=body!=NULL;
        if (body) {
            size_t copy=length<sizeof(sample->body)?length:sizeof(sample->body);
            memcpy(sample->body,body,copy);
        }
    }
    ++sample->events;
}

#ifdef HI3372_STOCK_ACB_OFFSET
enum { ACB_OFFSET_COMMAND=0xfc0b, ACB_OFFSET_RAW=40, ACB_OFFSET_MAGIC=0x314f4241,
       ACB_OFFSET_EVENT_COMPLETE=2 };
extern uint32_t sle_set_acb_offset(uint32_t offset);
static const uint8_t acb_offset_payload[]={5,1,ACB_OFFSET_RAW,0,0,0};
static struct {
    uint32_t magic,version,size,raw,api_rc,queued,sends,returns,send_rc,polls,ready,conflicts;
    native_command_result ingress,retirement;
    uint8_t wire[5+sizeof(acb_offset_payload)];
} acb_offset __asm__("hi3372_pcm_acb_offset_record") __attribute__((used));
_Static_assert(sizeof(acb_offset)==116 && offsetof(typeof(acb_offset),wire)==104,"ACB offset receipt ABI");
static void *acb_offset_pending;

/* The native owner retains the command. Continue observing after a timeout,
 * but never reopen the scan gate once the first attempt has returned. */
bool hi3372_peer_apply_stock_acb_offset(void)
{
    unsigned irq=osal_irq_lock();
    if (acb_offset.magic) {
        osal_irq_restore(irq);
        return false;
    }
    acb_offset.magic=ACB_OFFSET_MAGIC;
    acb_offset.version=1;
    acb_offset.size=sizeof(acb_offset);
    acb_offset.raw=ACB_OFFSET_RAW;
    acb_offset.api_rc=acb_offset.send_rc=UINT32_MAX;
    osal_irq_restore(irq);
    const uint32_t rc=sle_set_acb_offset(ACB_OFFSET_RAW);
    for (unsigned i=0;;++i) {
        irq=osal_irq_lock();
        acb_offset.api_rc=rc;
        acb_offset.polls=i;
        const native_command_result *in=&acb_offset.ingress,*out=&acb_offset.retirement;
        if (rc || acb_offset.conflicts || (out->events && acb_offset.returns==acb_offset.sends) ||
            i==RESERVE_WAIT_MS/POLL_MS) {
            acb_offset.ready=!rc && !acb_offset.conflicts && acb_offset.queued==1 && acb_offset.sends==1 &&
                acb_offset.returns==1 && !acb_offset.send_rc && in->events==1 && out->events==1 &&
                in->reason==ACB_OFFSET_EVENT_COMPLETE && !out->reason && in->present && out->present &&
                in->length>=4 && in->length==out->length && in->length<=sizeof(in->body) &&
                read16(in->body)==ACB_OFFSET_COMMAND && !in->body[3] &&
                !memcmp(in->body,out->body,in->length);
            bool ready=acb_offset.ready;
            osal_irq_restore(irq);
            return ready;
        }
        osal_irq_restore(irq);
        osal_msleep(POLL_MS);
    }
}

#ifdef HI3372_STOCK_ACB_OFFSET_PHASE_CONTROL
/* The phase-only fixture can observe the radio after native timeout retirement.
 * The failed HCI result stays intact. The trace must independently prove the
 * write in this boot before the phase observation can be attributed to it. */
bool hi3372_peer_stock_acb_offset_phase_retired(void)
{
    /* Pinned Host gle_hci_command_check_send arms rtx with 2000 ms. */
    enum { PHASE_RETIRE_WAIT_MS = 2500 };
    static const uint8_t timeout_body[]={13,0,0x0b,0xfc,0,0};
    for (unsigned i=0; i<=PHASE_RETIRE_WAIT_MS/POLL_MS; ++i) {
        unsigned irq=osal_irq_lock();
        const native_command_result *retired=&acb_offset.retirement;
        const bool request_valid=acb_offset.magic==ACB_OFFSET_MAGIC && !acb_offset.ready && !acb_offset.api_rc &&
            !acb_offset.conflicts && !acb_offset.ingress.events && acb_offset.queued==1 &&
            acb_offset.sends==1 && acb_offset.returns==1 && !acb_offset.send_rc;
        if (!request_valid || retired->events) {
            const bool timeout_retired=request_valid && !acb_offset_pending && retired->events==1 && retired->present &&
                retired->reason==0x102 && retired->length==sizeof(timeout_body) &&
                !memcmp(retired->body,timeout_body,sizeof(timeout_body));
            osal_irq_restore(irq);
            return timeout_retired;
        }
        osal_irq_restore(irq);
        if (i<PHASE_RETIRE_WAIT_MS/POLL_MS) osal_msleep(POLL_MS);
    }
    return false;
}
#endif
#endif

#ifdef HI3372_STOCK_PEER_SCHEDULE
/* Fixed demo_bmic_rx LiveMic peer registration ABI. Group 8 is the first
 * unicast set in this isolated boot. Verify the later actual Host allocation. */
enum { PEER_SCHEDULE_SET=0xfc20, PEER_SCHEDULE_CLEAR=0xfc22, PEER_SCHEDULE_GROUP=8,
       PEER_SCHEDULE_TYPE=1, PEER_SCHEDULE_WAIT_MS=2700 };
extern uint32_t sle_set_peer_device_addr_with_type(uint16_t, uint8_t, const sle_addr_t *);
extern uint32_t sle_clear_peer_device_addr_with_type(uint16_t, uint8_t, const sle_addr_t *);

typedef struct {
    uint32_t opcode, started, api_rc, queued, sends, returns, send_rc, retired, success, conflicts;
    native_command_result ingress, retirement;
    uint8_t wire[16];
} peer_schedule_command;

static struct {
    uint32_t magic,version,size,generation,cleanup_blocked;
    uint8_t body[10], reserved[2];
    peer_schedule_command set, clear;
} peer_schedule __asm__("hi3372_pcm_peer_schedule_record") __attribute__((used));
_Static_assert(sizeof(peer_schedule_command)==112 && offsetof(typeof(peer_schedule),set)==32 &&
               sizeof(peer_schedule)==256,"peer schedule receipt ABI");
static void *peer_schedule_pending;

static peer_schedule_command *match_schedule_command(uint16_t opcode)
{
    if (opcode==PEER_SCHEDULE_SET && peer_schedule.set.started) return &peer_schedule.set;
    if (opcode==PEER_SCHEDULE_CLEAR && peer_schedule.clear.started) return &peer_schedule.clear;
    return NULL;
}

static bool schedule_command_completed(const peer_schedule_command *request)
{
    const native_command_result *in=&request->ingress,*out=&request->retirement;
    return !request->api_rc && !request->conflicts && request->queued==1 &&
           request->sends==1 && request->returns==1 && !request->send_rc &&
           request->retired && in->events==1 && out->events==1 && in->reason==2 && !out->reason &&
           in->present && out->present && in->length>=4 && in->length<=sizeof(in->body) &&
           in->length==out->length && read16(in->body)==request->opcode && !in->body[3] &&
           !memcmp(in->body,out->body,in->length);
}

static bool run_schedule_command(peer_schedule_command *request, uint16_t opcode)
{
    const bool setting=opcode==PEER_SCHEDULE_SET;
    sle_addr_t address={.type=SLE_ADDRESS_TYPE_PUBLIC};
    memcpy(address.addr,peer_schedule.body,sizeof(address.addr));
    unsigned irq=osal_irq_lock();
    request->opcode=opcode;
    request->started=1;
    request->api_rc=request->send_rc=UINT32_MAX;
    osal_irq_restore(irq);

    const uint32_t rc=setting ?
        sle_set_peer_device_addr_with_type(PEER_SCHEDULE_GROUP,PEER_SCHEDULE_TYPE,&address) :
        sle_clear_peer_device_addr_with_type(PEER_SCHEDULE_GROUP,PEER_SCHEDULE_TYPE,&address);
    irq=osal_irq_lock();
    request->api_rc=rc;
    for (unsigned elapsed=0; !rc && elapsed<PEER_SCHEDULE_WAIT_MS; elapsed+=POLL_MS) {
        if (request->retired && request->returns==request->sends) break;
        osal_irq_restore(irq);
        osal_msleep(POLL_MS);
        irq=osal_irq_lock();
    }
    const bool complete=schedule_command_completed(request);
    request->success=complete;
    osal_irq_restore(irq);
    return complete;
}

bool hi3372_peer_schedule_register(uint32_t generation, const uint8_t address[6])
{
    unsigned irq=osal_irq_lock();
    if (!generation || !address || peer_schedule.magic || record.phase!=GROUP_NEW) {
        osal_irq_restore(irq);
        return false;
    }
    peer_schedule.magic=0x31534350;
    peer_schedule.version=1;
    peer_schedule.size=sizeof(peer_schedule);
    peer_schedule.generation=generation;
    memcpy(peer_schedule.body,address,6);
    peer_schedule.body[6]=PEER_SCHEDULE_TYPE;
    peer_schedule.body[8]=PEER_SCHEDULE_GROUP;
    osal_irq_restore(irq);
    return run_schedule_command(&peer_schedule.set,PEER_SCHEDULE_SET);
}

void hi3372_peer_schedule_finish(uint32_t generation, bool parent_quiet)
{
    unsigned irq=osal_irq_lock();
    const peer_schedule_command *set=&peer_schedule.set;
    if (!generation || generation!=peer_schedule.generation || peer_schedule.clear.started ||
        (set->api_rc && !set->queued)) {
        osal_irq_restore(irq);
        return;
    }
    const bool can_clear=parent_quiet && (record.phase==GROUP_NEW || record.phase==GROUP_RETIRED) &&
        set->queued==1 && set->sends==1 && set->returns==1 && !set->send_rc &&
        set->retired && !set->conflicts && !peer_schedule_pending;
    if (!can_clear) peer_schedule.cleanup_blocked=1;
    osal_irq_restore(irq);
    /* Even when the set completion is unknown, the exact sent command can
     * have modified the table. Clear it only after ownership is quiescent. */
    if (can_clear) (void)run_schedule_command(&peer_schedule.clear,PEER_SCHEDULE_CLEAR);
}
#endif

#ifdef HI3372_NATIVE_HOST_SDU
/* Serialized requests. Preserve the actual DLI command and raw controller
 * completion independently of the SSF callback. The one pending operation
 * is armed before the SDK call so synchronous dispatch cannot outrun it. */
enum { PATH_SET=0x280d, PATH_REMOVE=0x280e, PATH_WAIT_MS=500 };
typedef struct {
    uint32_t submitted, result, timed_out, callbacks;
    uint16_t command_bytes, completion_bytes;
    uint8_t command[13], completion[8];
    /* Byte 47 used to be padding. Keep the v1 offsets and total size. */
    uint8_t set, type, direction, status, has_id, member, removal_phase;
    uint16_t conn;
    uint8_t matched, rejected;
} path_operation;
static struct {
    uint32_t magic, version, size, generation, conn, set, member, handle, group_handle;
    uint32_t pending, ready, retired, conflicts;
    path_operation operations[4]; /* set TX, set RX, remove TX, remove RX */
} paths __asm__("hi3372_pcm_iso_paths_record") __attribute__((used));
_Static_assert(sizeof(path_operation)==52 && offsetof(path_operation,removal_phase)==47 &&
               sizeof(paths)==260, "path record ABI");
static struct hi3372_pcm_path host_path[2];

static void path_conflict_locked(void)
{
    if(paths.conflicts!=UINT32_MAX)++paths.conflicts;
}

static void path_raw_locked(uint16_t opcode,const uint8_t *body,uint16_t size,bool completion)
{
    if(!paths.generation || (opcode!=PATH_SET && opcode!=PATH_REMOVE))return;
    if(!paths.pending || ((paths.pending>2)!=(opcode==PATH_REMOVE))) {
        path_conflict_locked();
        return;
    }
    path_operation *op=&paths.operations[paths.pending-1];
    uint16_t *length=completion?&op->completion_bytes:&op->command_bytes;
    size_t bound=completion?sizeof(op->completion):sizeof(op->command);
    if(*length) { path_conflict_locked();return; }
    *length=size;
    if(size>bound)path_conflict_locked();
    memcpy(completion?op->completion:op->command,body,size>bound?bound:size);
}
#endif

#ifdef HI3372_NATIVE_MEDIA
/* One sample per boot at the existing transport boundary. No vendor pointer
 * survives the call. A descriptor or over-air transmission needs separate proof. */
static struct {
    uint32_t magic,version,size,generation,conn,set,slot,member;
    uint64_t observed_us;
    uint32_t length,returned,rc,short_id,foreign,unowned,irq;
    uint8_t dli[9+320];
} first_tx __asm__("hi3372_first_tx_icb") __attribute__((used));
_Static_assert(sizeof(first_tx)==400, "native first TX ABI");
static bool first_tx_claim(const uint8_t *wire,uint16_t length);

/* One path installation. PSNs continue across STARTs, but each 300-frame
 * window has its own ten words. Event 9 has no per-PSN identity. */
#ifdef HI3372_MEDIA_RESTART
enum { TX_PROBE_VERSION=2, TX_PROBE_WINDOWS=2 };
static struct { uint16_t accepted,credit; } restart_first;
#else
enum { TX_PROBE_VERSION=1, TX_PROBE_WINDOWS=1 };
#endif
enum { TX_WINDOW_FRAMES=300, TX_WINDOW_WORDS=(TX_WINDOW_FRAMES+31)/32,
       TX_PROBE_FRAMES=TX_PROBE_WINDOWS*TX_WINDOW_FRAMES,
       TX_PROBE_WORDS=TX_PROBE_WINDOWS*TX_WINDOW_WORDS };

#ifdef HI3372_RESTART_SLOTS
#if HI3372_RESTART_SLOTS != 1 || !defined(HI3372_MEDIA_RESTART) || !defined(HI3372_TRACE_TX_DISPATCH)
#error "slot binding requires the retained two-window dispatch ledger"
#endif
/* One writer, the AS task. Once the first ledger closes, no packet belongs
 * to the second window until the source publishes its immutable PSN base.
 * The gap consumes no storage in either 300-bit ledger. */
static uint16_t second_psn;
static inline bool probe_invalid(uint32_t psn)
{
    if(!restart_first.accepted)return psn>=TX_WINDOW_FRAMES;
    return !second_psn || psn-second_psn>=TX_WINDOW_FRAMES;
}

static inline uint32_t probe_position(uint32_t psn)
{
    return psn<TX_WINDOW_FRAMES?psn:TX_WINDOW_WORDS*32u+(psn-second_psn);
}
#elif defined(HI3372_MEDIA_RESTART)
static inline bool probe_invalid(uint32_t psn)
{
    return psn>=TX_PROBE_FRAMES || (psn>=TX_WINDOW_FRAMES)!=(restart_first.accepted!=0);
}

static inline uint32_t probe_position(uint32_t psn)
{
    return psn<TX_WINDOW_FRAMES?psn:psn+(TX_WINDOW_WORDS*32-TX_WINDOW_FRAMES);
}
#else
#define probe_invalid(psn) ((psn)>=TX_PROBE_FRAMES)
#define probe_position(psn) (psn)
#endif

static struct {
    uint32_t magic,version,size,generation,conn,set,slot,member,group_handle;
    uint32_t seen,foreign,malformed,duplicates,irq,overflow,conflict;
    uint32_t entered_count,returned_count,first_error_rc,late_count;
    uint32_t entered[TX_PROBE_WORDS],ok[TX_PROBE_WORDS],error[TX_PROBE_WORDS],late[TX_PROBE_WORDS];
} handoff __asm__("hi3372_tx_handoff") __attribute__((used));
_Static_assert(sizeof(handoff)==80+TX_PROBE_WORDS*16 && offsetof(typeof(handoff),entered)==80,"TX handoff ABI");
static uint16_t handoff_enter(const uint8_t *wire,uint16_t length);
static void handoff_return(uint16_t psn,uint32_t rc);

#ifdef HI3372_TRACE_TX_DISPATCH
/* One-shot unicast path. No pointers, credit changes or authorization
 * decisions. The SDK owns the message through both FSM callbacks. */
static struct {
    uint32_t magic,version,size,generation,conn,set,slot,member,group_handle;
    uint32_t host_calls,hci_calls,malformed,foreign,duplicates,irq,overflow,conflict;
    uint32_t missed,first_psn,first_flags,first_state,first_pending,first_credit,down_at_return;
    uint32_t host[TX_PROBE_WORDS],hci[TX_PROBE_WORDS],returned[TX_PROBE_WORDS];
} dispatch __asm__("hi3372_tx_dispatch") __attribute__((used));
_Static_assert(sizeof(dispatch)==96+TX_PROBE_WORDS*12 && offsetof(typeof(dispatch),host)==96,"TX dispatch ABI");

/* One boot, the dispatch owner and its existing IRQ locks. Only first-time
 * tracked A4 entries, their wrapper returns and the first matching event 9
 * entry participate. Zero means unseen. This order never assigns credit to
 * a PSN and says nothing about actual radio selection or transmission. */
static struct {
    uint32_t magic,version,size,generation,conn,set,slot,member,group_handle;
    struct { uint16_t psn,enter,leave; } a4[2];
    uint16_t event9,entered_at_event9,returned_at_event9,reserved;
    struct { uint32_t psn,flags,state,pending,credit; } hci;
} first_order __asm__("hi3372_tx_first_order") __attribute__((used));
_Static_assert(sizeof(first_order)==76 && offsetof(typeof(first_order),event9)==48 &&
               offsetof(typeof(first_order),hci)==56 &&
               TX_PROBE_FRAMES*2+1<=UINT16_MAX,"first A4 order ABI");

/* Called after the corresponding handoff counter advanced. The single
 * event gets an ordinal too, even if it interrupts the transport call. */
static uint16_t handoff_order_locked(void)
{
    return (uint16_t)(handoff.entered_count+handoff.returned_count+(first_order.event9!=0));
}
#endif

/* Event 9 is shared with ACB. It reports a count for a handle, never a
 * per-SDU ACK. Snapshot only the installed unicast member, not group-wide
 * returns or the independent credit refunds made by Host teardown. */
enum { CREDIT_BEFORE=1, CREDIT_AFTER=2, CREDIT_BALANCED=4, CREDIT_CLAMPED=8, CREDIT_IRQ=16 };
typedef struct {
    uint32_t flags,before_pending,before_credit,after_pending,after_credit,applied;
} credit_sample;
static struct {
    uint32_t magic,version,size,generation,conn,set,slot,member_handle,group_handle;
    uint32_t seen,foreign,group_only,malformed,missing,conflict,saturated;
    uint32_t member_events,raw_total,paired,applied,clamped,delta_error,irq,zero;
    uint8_t first_wire[8];
    credit_sample first,last;
    uint32_t last_count,returns;
} media_completions __asm__("hi3372_media_completions") __attribute__((used));
_Static_assert(sizeof(media_completions)==160 && offsetof(typeof(media_completions),first)==104,
               "media completion ABI");
/* A second publication or premature remove invalidates the one installation
 * per boot, even if the SDK immediately recycles all numeric handles. */
static bool media_credit_invalidated;
/* The event-9 ledger above requires a live, authorized path. Independently
 * observe the last event and first DOWN, including the retained local row
 * after its link fields have been cleared. No pointer survives a sample. */
enum {
    TAIL_OWNER=1, TAIL_AUTH=2, TAIL_LIVE=4, TAIL_DOWN=8, TAIL_CANCELLED=16,
    TAIL_ROW=32, TAIL_LINKED=64, TAIL_CLEARED=128, TAIL_IRQ=256,
    TAIL_MISSING=512, TAIL_CONFLICT=1024
};
typedef struct {
    uint32_t order,flags,member_events,returns,raw_total,row_state,row_conn,pending,credit;
} credit_point;
static struct {
    uint32_t magic,version,size,generation,conn,set,slot,member_handle,group_handle;
    uint32_t ordinal,raw_total,last_count,down_count,down_reason,conflict,saturated;
    credit_point before,after,down;
} credit_tail __asm__("hi3372_media_credit_tail") __attribute__((used));
_Static_assert(sizeof(credit_tail)==172 && offsetof(typeof(credit_tail),before)==64 &&
               offsetof(typeof(credit_tail),down)==136,"media credit tail ABI");
static uint32_t tail_order;
static bool tail_cleared,tail_missing;
/* One owner for the life of this boot. Keep both deployed receipts intact.
 * A failure here is sticky and can only deny fault cleanup. */
static struct {
    uint32_t checked,returned,first_bad; /* event count, packet count, first bad ordinal */
} lost_tail __asm__("hi3372_media_loss_tail") __attribute__((used));
_Static_assert(sizeof(lost_tail)==12,"post-DOWN credit summary");
static void credit_down_locked(uint8_t reason);
static void observe_completed_packets(uint32_t fsm,uint32_t event,native_event_message *message);
#endif

uint32_t __wrap_hci_data_send(const uint8_t *wire, uint16_t length)
{
#ifdef HI3372_NATIVE_MEDIA
    bool icb=wire && length && wire[0]==0xa4;
    uint16_t psn=icb?handoff_enter(wire,length):UINT16_MAX;
    bool sampled=icb && first_tx_claim(wire,length);
    if(sampled) {
        first_tx.irq=osal_in_interrupt()!=0;
        if(!first_tx.irq)first_tx.observed_us=hi3372_media_now_us();
        memcpy(first_tx.dli,wire,length>sizeof(first_tx.dli)?sizeof(first_tx.dli):length);
    }
#endif
    native_transport_tx *sample=NULL;
#ifdef HI3372_STOCK_ACB_OFFSET
    bool offset_send=false;
#endif
#ifdef HI3372_TRACE_MEMBER_HCI
    uint16_t traced_opcode=0;
#endif
#ifdef HI3372_STOCK_PEER_SCHEDULE
    peer_schedule_command *schedule_send=NULL;
#endif
    if (wire && length>=6 && wire[0]==0xa1 && read16(wire+3)==length-5) {
        uint16_t opcode=read16(wire+1);
        unsigned irq=osal_irq_lock();
#ifdef HI3372_NATIVE_HOST_SDU
        path_raw_locked(opcode,wire+5,length-5,false);
#endif
#ifdef HI3372_STOCK_ACB_OFFSET
        if (acb_offset.magic && opcode==ACB_OFFSET_COMMAND) {
            if (!acb_offset_pending || length!=sizeof(acb_offset.wire) ||
                memcmp(wire+5,acb_offset_payload,sizeof(acb_offset_payload))) ++acb_offset.conflicts;
            else {
                offset_send=true;
                if (!acb_offset.sends++) memcpy(acb_offset.wire,wire,length);
            }
        }
#endif
#ifdef HI3372_STOCK_PEER_SCHEDULE
        peer_schedule_command *request=match_schedule_command(opcode);
        if (request) {
            if (!peer_schedule_pending || request->retired || length!=15 ||
                memcmp(wire+5,peer_schedule.body,sizeof(peer_schedule.body))) {
                ++request->conflicts;
            } else {
                schedule_send=request;
                if (!request->sends++) memcpy(request->wire,wire,length);
            }
        }
#endif
#ifdef HI3372_TRACE_MEMBER_HCI
        if (member_trace_opcode(opcode)) {
            traced_opcode=opcode;
            member_trace_locked(MEMBER_TRACE_SEND,opcode,wire+5,length-5,wire[0]);
        }
#endif
        if (wire[5]==record.set) {
            if (opcode==SET_GROUP_OPCODE && controller.set_len) sample=&controller.set_transport;
            if (opcode==0x2804 && controller.remove_len) sample=&controller.remove_transport;
        }
        if (sample && sample->calls!=UINT32_MAX) {
            if (!sample->calls) {
                sample->length=length;
                size_t copy=length<sizeof(sample->wire)?length:sizeof(sample->wire);
                memcpy(sample->wire,wire,copy);
            }
            ++sample->calls;
        }
        osal_irq_restore(irq);
    }
    uint32_t rc=__real_hci_data_send(wire,length);
#ifdef HI3372_NATIVE_MEDIA
    if(psn!=UINT16_MAX)handoff_return(psn,rc);
    if(sampled) {
        first_tx.rc=rc;
        /* A halted read between the stores must not see an unwritten zero
         * as the transport return code. */
        __atomic_thread_fence(__ATOMIC_RELEASE);
        first_tx.returned=1;
    }
#endif
#ifdef HI3372_STOCK_PEER_SCHEDULE
    if (schedule_send) {
        unsigned irq=osal_irq_lock();
        if (!schedule_send->returns++) schedule_send->send_rc=rc;
        osal_irq_restore(irq);
    }
#endif
#ifdef HI3372_STOCK_ACB_OFFSET
    if (offset_send) {
        unsigned irq=osal_irq_lock();
        if (!acb_offset.returns++) acb_offset.send_rc=rc;
        osal_irq_restore(irq);
    }
#endif
#ifdef HI3372_TRACE_MEMBER_HCI
    if (traced_opcode) {
        unsigned irq=osal_irq_lock();
        member_trace_locked(MEMBER_TRACE_SENT,traced_opcode,NULL,length,rc);
        osal_irq_restore(irq);
    }
#endif
    if (sample) {
        unsigned irq=osal_irq_lock();
        if (sample->returns!=UINT32_MAX) {
            if (!sample->returns) sample->first_rc=rc;
            ++sample->returns;
        }
        osal_irq_restore(irq);
    }
    return rc;
}

void __wrap_hci_tl_gle_recv_event_proc(uint32_t fsm, uint32_t event, native_event_message *message)
{
#ifdef HI3372_NATIVE_MEDIA
    if(fsm && message && message->begin && (uintptr_t)message->end>=(uintptr_t)message->begin &&
       (uintptr_t)message->end-(uintptr_t)message->begin>=2 && read16(message->begin)==9) {
        observe_completed_packets(fsm,event,message);
        return;
    }
#endif
    if (fsm && message && message->begin && (uintptr_t)message->end>=(uintptr_t)message->begin &&
        (uintptr_t)message->end-(uintptr_t)message->begin>=6u) {
        const uint8_t *wire=message->begin;
        uint16_t length=read16(wire+2);
        if (length>=2 && length==(uintptr_t)message->end-(uintptr_t)wire-4u) {
            uint16_t opcode=read16(wire+4);
            unsigned irq=osal_irq_lock();
#ifdef HI3372_NATIVE_HOST_SDU
            if(read16(wire)==2)path_raw_locked(opcode,wire+4,length,true);
#endif
#ifdef HI3372_STOCK_PEER_SCHEDULE
            peer_schedule_command *request=match_schedule_command(opcode);
            if (request && peer_schedule_pending && request->sends && !request->retired) {
                const uint16_t type=read16(wire);
                if (type==2) command_sample(&request->ingress,wire+4,length,type);
                else if (type==1 && (length<4 || wire[7])) ++request->conflicts;
            }
#endif
#ifdef HI3372_STOCK_ACB_OFFSET
            if (opcode==ACB_OFFSET_COMMAND && acb_offset_pending && acb_offset.sends &&
                (read16(wire)==1 || read16(wire)==ACB_OFFSET_EVENT_COMPLETE)) {
                if (read16(wire)==ACB_OFFSET_EVENT_COMPLETE)
                    command_sample(&acb_offset.ingress,wire+4,length,read16(wire));
                else if (length<4 || wire[7]) ++acb_offset.conflicts;
            }
#endif
            if (opcode==SET_GROUP_OPCODE && controller.set_transport.calls)
                command_sample(&controller.set_ingress,wire+4,length,read16(wire));
            if (opcode==0x2804 && controller.remove_transport.calls)
                command_sample(&controller.remove_ingress,wire+4,length,read16(wire));
#ifdef HI3372_NATIVE_INCOMING_CONTROL
            incoming_event(read16(wire),wire+4,length);
#ifdef HI3372_INCOMING_LABEL_OBSERVE
            incoming_label_event(read16(wire),wire+4,length);
#endif
#endif
#ifdef HI3372_TRACE_MEMBER_HCI
            uint16_t event_type=read16(wire);
#ifdef HI3372_FT2_PILOT
            ft2_event_locked(event_type,wire+4,length);
#endif
#ifdef HI3372_MEMBER_EVENTS
            hi3372_member_event_locked(member_trace.generation,member_trace.conn,member_trace.set,
                member_trace.handle,event_type,wire+4,length);
#endif
            if (length>=4 && (event_type==1 || event_type==2) && member_trace_opcode(opcode)) {
                uint32_t detail=event_type | ((uint32_t)wire[7]<<16);
                member_trace_locked(MEMBER_TRACE_INGRESS,opcode,wire+4,length,detail);
            }
#endif
            osal_irq_restore(irq);
        }
    }
    __real_hci_tl_gle_recv_event_proc(fsm,event,message);
}

void __wrap_gle_hci_command_remove(void *command, uint8_t *payload, uint16_t length, uint32_t reason)
{
#ifdef HI3372_STOCK_PEER_SCHEDULE
    peer_schedule_command *schedule_retired=NULL;
    native_command_result retired_sample={0};
#endif
#ifdef HI3372_STOCK_ACB_OFFSET
    bool offset_retired=false;
    native_command_result offset_sample={0};
#endif
#ifdef HI3372_NATIVE_STANDARD_CREATE
    bool standard=false;
#endif
    if (command) {
        const uint8_t *header=command;
        uint16_t opcode=read16(header+4);
        unsigned irq=osal_irq_lock();
#ifdef HI3372_STOCK_PEER_SCHEDULE
        if (command==peer_schedule_pending) {
            schedule_retired=match_schedule_command(opcode);
            if (schedule_retired) {
                peer_schedule_pending=NULL;
                command_sample(&retired_sample,payload,length,reason);
            }
        }
#endif
#ifdef HI3372_STOCK_ACB_OFFSET
        if (acb_offset_pending && command==acb_offset_pending) {
            acb_offset_pending=NULL;
            offset_retired=true;
            command_sample(&offset_sample,payload,length,reason);
        }
#endif
        native_command_result *observed=NULL;
        /* +24 is the command owner installed by the original sender. */
        if (header[24]==record.set && !header[25] && !read16(header+26)) {
            /* Keep evidence after the application times out. One group
             * attempt is allowed per boot. This path cannot reopen it. */
            if (controller.sent_len && opcode==SET_GROUP_OPCODE)
                observed=&controller.set_result;
            else if (controller.remove_len && opcode==0x2804)
                observed=&controller.remove_result;
        }
        if (observed) command_sample(observed,payload,length,reason);
#ifdef HI3372_TRACE_MEMBER_HCI
        if (member_trace_opcode(opcode))
            member_trace_locked(MEMBER_TRACE_RETIRE,opcode,payload,length,reason);
#endif
#ifdef HI3372_NATIVE_STANDARD_CREATE
        standard=member_trace.generation && opcode==MEMBER_STANDARD_HOST && read16(header+24)==member_trace.set &&
                 !read16(header+26);
#endif
        osal_irq_restore(irq);
    }
    __real_gle_hci_command_remove(command,payload,length,reason);
#ifdef HI3372_STOCK_PEER_SCHEDULE
    if (schedule_retired) {
        unsigned irq=osal_irq_lock();
        schedule_retired->retirement=retired_sample;
        schedule_retired->retired=1;
        osal_irq_restore(irq);
    }
#endif
#ifdef HI3372_STOCK_ACB_OFFSET
    if (offset_retired) {
        unsigned irq=osal_irq_lock();
        acb_offset.retirement=offset_sample;
        osal_irq_restore(irq);
    }
#endif
#ifdef HI3372_NATIVE_STANDARD_CREATE
    if(standard) {
        unsigned irq=osal_irq_lock();
        standard_retire_returned=true;
        osal_irq_restore(irq);
    }
#endif
}

void __wrap_gle_hci_cmd_send_proc(void *command, const uint8_t *payload, uint16_t length, uint32_t owner)
{
#ifndef HI3372_NATIVE_FIXED_GROUP
    uint8_t standard[sizeof(controller.sent_wire)];
#endif
    if (command && payload && length) {
        const uint8_t *header = command;
        uint16_t opcode = read16(header + 4);
        unsigned irq = osal_irq_lock();
#ifdef HI3372_STOCK_PEER_SCHEDULE
        peer_schedule_command *request=match_schedule_command(opcode);
        if (request) {
            if (request->queued || peer_schedule_pending || owner || length!=sizeof(peer_schedule.body) ||
                memcmp(payload,peer_schedule.body,sizeof(peer_schedule.body))) {
                ++request->conflicts;
            } else {
                peer_schedule_pending=command;
                ++request->queued;
            }
        }
#endif
#ifdef HI3372_STOCK_ACB_OFFSET
        if (acb_offset.magic && opcode==ACB_OFFSET_COMMAND) {
            if (acb_offset.queued || owner || length!=sizeof(acb_offset_payload) ||
                memcmp(payload,acb_offset_payload,sizeof(acb_offset_payload))) ++acb_offset.conflicts;
            else {
                acb_offset_pending=command;
                ++acb_offset.queued;
            }
        }
#endif
#ifdef HI3372_TRACE_MEMBER_HCI
        if (member_trace_opcode(opcode))
            member_trace_locked(MEMBER_TRACE_QUEUE,opcode,payload,length,owner);
#endif
        if (record.phase == GROUP_PROGRAMMING && opcode == SET_GROUP_OPCODE && owner == record.set && payload[0] == record.set) {
            uint16_t host_length = length;
#ifdef HI3372_NATIVE_FIXED_GROUP
            enum { MEMBER_OFFSET=ORIGINAL_SET_WIRE-20 };
            if (controller.set_len || length != sizeof(controller.set_wire) || payload[MEMBER_OFFSET-1] != 1 ||
                payload[MEMBER_OFFSET] != record.group) {
                controller.conflict = 1;
            } else {
                memcpy(controller.set_wire,payload,length);
                memcpy(controller.sent_wire,payload,length);
                controller.sent_len=length;
            }
#else
            /* This pinned Host inserts a profile count at +14. The linked
             * Controller's 0x2801 unpacker expects one member at +14, then a
             * single six-byte QoS for that member. Its standard form is 22 B. */
            if (controller.set_len || length != sizeof(controller.set_wire) || payload[14] != 1 ||
                payload[15] != 1 || payload[16] != record.group) {
                controller.conflict = 1;
            } else {
                memcpy(controller.set_wire,payload,length);
                memcpy(standard,payload,14);
                memcpy(standard+14,payload+15,sizeof(standard)-14);
                memcpy(controller.sent_wire,standard,sizeof(standard));
                controller.sent_len=sizeof(standard);
                /* The original sender copies the body into its own node
                 * before returning and forever owns that node. */
                payload=standard;
                length=sizeof(standard);
            }
#endif
            controller.set_len = host_length;
        } else if (record.phase == GROUP_RETIRING && controller.set_done && opcode == 0x2804 && payload[0] == record.set) {
            if (controller.remove_len || length != 1) controller.conflict = 1;
            controller.remove_len = length;
            controller.remove_set = payload[0];
        }
        osal_irq_restore(irq);
    }
    __real_gle_hci_cmd_send_proc(command,payload,length,owner);
}

bool __wrap_gle_dm_iso_update_group_info(uint8_t *node, uint16_t handle, uint8_t count, const uint16_t *members)
{
    bool applied = __real_gle_dm_iso_update_group_info(node,handle,count,members);
    if (applied && node && node[1] == GROUP_UNICAST && node[2] == 0) {
        unsigned irq = osal_irq_lock();
        if (record.phase == GROUP_PROGRAMMING && node[0] == record.set) {
            controller.group_handle = read16(node+4);
            if (count == 1 && node[3] == 1 && node[16] == record.group)
                controller.member_handle = read16(node+18);
            else controller.conflict = 1;
        }
#ifdef HI3372_NATIVE_MEDIA
        /* A repeated publication can reuse even the same numeric handles. */
        if(media_completions.generation && node[0]==media_completions.set) {
            media_credit_invalidated=true;
            credit_tail.conflict=1;
        }
#endif
        osal_irq_restore(irq);
    }
    return applied;
}

static void controller_configured(uint8_t set,uint8_t type,uint8_t count,const native_group_member *member,uint16_t status)
{
    unsigned irq = osal_irq_lock();
    if (record.phase == GROUP_PROGRAMMING && set == record.set && type == GROUP_UNICAST) {
        if (controller.set_done) controller.conflict = 1;
        else {
            controller.set_done = 1;
            controller.set_status = status;
            controller.count = count;
            if (!status && count == 1 && member && member->parent == UINT16_MAX) controller.member = member->id;
        }
    }
    osal_irq_restore(irq);
}

static void controller_removed(uint8_t set,uint8_t type,uint8_t status)
{
    unsigned irq = osal_irq_lock();
    if (record.phase == GROUP_RETIRING && set == record.set && type == GROUP_UNICAST) {
        if (controller.remove_done) controller.conflict = 1;
        else { controller.remove_done = 1; controller.remove_status = status; }
    }
    osal_irq_restore(irq);
}

#ifdef HI3372_NATIVE_OPEN_CONTROL
extern uint32_t sle_iso_create_member_connection(uint8_t, uint8_t, uint8_t, const native_group_member *, uint8_t);
enum { MEMBER_UP=1, MEMBER_DOWN=2, MEMBER_FAILED=3, MEMBER_HOST_LINKED=6, MEMBER_WAIT_MS=2000 };
static struct {
    uint32_t magic, version, size, generation, conn, set, id, handle;
    uint32_t create_rc, last_state, up, down, failed, last_reason, foreign, host_linked, host_clear;
} member_receipt __asm__("hi3372_pcm_iso_member_record") __attribute__((used));
_Static_assert(sizeof(member_receipt)==68, "ISO member receipt ABI");

#ifdef HI3372_NATIVE_MEDIA
static void handoff_inc(uint32_t *value)
{
    if(*value==UINT32_MAX)handoff.overflow=1;
    else ++*value;
}

/* Only retain scalar values. A DOWN between the two samples must not
 * make a call disappear or credit it to another installation. */
static void handoff_owner_locked(uint16_t psn)
{
    unsigned i=probe_position(psn)/32;
    uint32_t bit=1u<<(probe_position(psn)%32);
    if(media_credit_invalidated || handoff.generation!=paths.generation ||
       handoff.conn!=paths.conn || handoff.set!=paths.set || handoff.slot!=paths.member ||
       handoff.member!=paths.handle || handoff.group_handle!=paths.group_handle)
        handoff_inc(&handoff.conflict);
    if(!(handoff.late[i]&bit) &&
       (!hi3372_peer_media_live_locked(handoff.generation,handoff.conn,handoff.set,
                                        handoff.slot,handoff.member) ||
        !hi3372_control_authorized_locked(handoff.generation,handoff.conn))) {
        handoff.late[i]|=bit;
        ++handoff.late_count;
    }
}

static uint16_t handoff_enter(const uint8_t *wire,uint16_t length)
{
    uint16_t receipt=UINT16_MAX;
    unsigned key=osal_irq_lock();
    if(!handoff.generation)goto out;
    handoff_inc(&handoff.seen);
    if(osal_in_interrupt())handoff_inc(&handoff.irq);
    if(length>=3 && (read16(wire+1)&0xfffu)!=handoff.member)
        handoff_inc(&handoff.foreign);
    else if(length!=329 || read16(wire+1)!=handoff.member || read16(wire+3)!=324 ||
            read16(wire+7)!=320 || probe_invalid(read16(wire+5)))
        handoff_inc(&handoff.malformed);
    else {
        uint16_t psn=read16(wire+5);
        unsigned i=probe_position(psn)/32;
        uint32_t bit=1u<<(probe_position(psn)%32);
        if(handoff.entered[i]&bit)handoff_inc(&handoff.duplicates);
        else {
            handoff.entered[i]|=bit;
            ++handoff.entered_count;
#ifdef HI3372_TRACE_TX_DISPATCH
            if(handoff.entered_count<=2) {
                unsigned n=handoff.entered_count-1;
                first_order.a4[n].psn=psn;
                first_order.a4[n].enter=handoff_order_locked();
            }
#endif
#ifndef HI3372_MEDIA_RESTART
            /* The ramp endpoints guard the PSN mapping, not full PCM validation. */
            uint32_t first=0x1001u+160u*psn;
            if(read16(wire+9)!=first || read16(wire+327)!=first+159u)
                handoff_inc(&handoff.conflict);
#endif
            handoff_owner_locked(psn);
            receipt=psn;
        }
    }
out:
    osal_irq_restore(key);
#ifdef HI3372_MEDIA_RESTART
    /* The buffer is still lent, before the original send. Check the entire
     * ramp outside the IRQ lock. No START can pass an outstanding handoff. */
    if(receipt!=UINT16_MAX) {
#ifdef HI3372_RESTART_SLOTS
        uint32_t first=receipt<TX_WINDOW_FRAMES?0x1001u+160u*receipt:
                       0x1005u+160u*(receipt-second_psn);
#else
        uint32_t first=receipt<TX_WINDOW_FRAMES?0x1001u+160u*receipt:
                       0x1005u+160u*(receipt-TX_WINDOW_FRAMES);
#endif
        for(unsigned i=0;i<160;++i) {
            if(read16(wire+9+2*i)==first+i)continue;
            key=osal_irq_lock();
            handoff_inc(&handoff.conflict);
            osal_irq_restore(key);
            break;
        }
    }
#endif
    return receipt;
}

static void handoff_return(uint16_t psn,uint32_t rc)
{
#ifdef HI3372_RESTART_SLOTS
    unsigned key=osal_irq_lock();
    if(probe_invalid(psn)) {
        handoff_inc(&handoff.conflict);
        osal_irq_restore(key);
        return;
    }
#endif
    unsigned i=probe_position(psn)/32;
    uint32_t bit=1u<<(probe_position(psn)%32);
#ifndef HI3372_RESTART_SLOTS
    unsigned key=osal_irq_lock();
#endif
    handoff_owner_locked(psn);
    if(rc && !handoff.first_error_rc)handoff.first_error_rc=rc;
    (rc?handoff.error:handoff.ok)[i]|=bit;
    ++handoff.returned_count;
#ifdef HI3372_TRACE_TX_DISPATCH
    for(unsigned n=0;n<2;++n) {
        if(first_order.a4[n].enter && first_order.a4[n].psn==psn)
            first_order.a4[n].leave=handoff_order_locked();
    }
#endif
    osal_irq_restore(key);
}

#ifdef HI3372_TRACE_TX_DISPATCH
/* Pinned demo_bmic_rx, buff_malloc(9+320,13). The two events have the
 * same unmodified prefix. The HCI consumer pulls and frees it, so never
 * dereference data after forwarding. Both callbacks are task-serialized. */
extern void __real_gle_iso_send_data_handle(void *,uint8_t,void *);
extern void __real_gle_hci_internal_imb_data_send(void *,uint8_t,void *);
enum { ROUTE_GROUP=1, ROUTE_HANDLE=2, ROUTE_CONN=4, ROUTE_DOWN=8 };
typedef struct { uint32_t flags,state,pending,credit; } route_sample;

static void dispatch_inc(uint32_t *n)
{
    if(*n==UINT32_MAX)dispatch.overflow=1;
    else ++*n;
}

static bool dispatch_current(void)
{
    return dispatch.generation==paths.generation && dispatch.conn==paths.conn &&
        dispatch.set==paths.set && dispatch.slot==paths.member &&
        dispatch.member==paths.handle && dispatch.group_handle==paths.group_handle;
}

static uint16_t dispatch_enter(const uint8_t *data,uint8_t event,route_sample *sample)
{
    uint16_t result=UINT16_MAX;
    unsigned key=osal_irq_lock();
    if(!dispatch.generation)goto out;
    dispatch_inc(sample?&dispatch.hci_calls:&dispatch.host_calls);
    if(osal_in_interrupt()) { dispatch_inc(&dispatch.irq);goto out; }
    if(!dispatch_current()) { dispatch_inc(&dispatch.conflict);goto out; }
    if(!data || event!=1 || read16(data)!=342 || read16(data+2)!=13) {
        dispatch_inc(&dispatch.malformed);goto out;
    }
    const uint8_t *p=data+4+13;
    if(p[0]!=dispatch.set || p[1]!=dispatch.slot || p[2]!=GROUP_UNICAST ||
       read16(p+3)!=dispatch.conn) { dispatch_inc(&dispatch.foreign);goto out; }
    uint16_t psn=read16(p+5);
    if(read16(p+7)!=320 || probe_invalid(psn)) { dispatch_inc(&dispatch.malformed);goto out; }
    unsigned i=probe_position(psn)/32;
    uint32_t bit=1u<<(probe_position(psn)%32);
    uint32_t *bits=sample?dispatch.hci:dispatch.host;
    if(bits[i]&bit) { dispatch_inc(&dispatch.duplicates);goto out; }
    if((sample && !(dispatch.host[i]&bit)) || (handoff.entered[i]&bit))
        dispatch_inc(&dispatch.conflict);
    bits[i]|=bit;
    if(sample) {
        const uint8_t *g=gle_dm_iso_get_group_info(dispatch.set,GROUP_UNICAST);
        sample->flags=member_receipt.down?ROUTE_DOWN:0;
        sample->state=sample->pending=UINT32_MAX;
        sample->credit=gle_tx_icb_data_num_get();
        if(g && g[0]==dispatch.set && g[1]==GROUP_UNICAST && !g[2] && g[3]==1 &&
           read16(g+4)==dispatch.group_handle && g[16]==dispatch.slot) {
            sample->flags|=ROUTE_GROUP;
            if(read16(g+18)==dispatch.member)sample->flags|=ROUTE_HANDLE;
            if(read16(g+20)==dispatch.conn)sample->flags|=ROUTE_CONN;
            sample->state=g[17];
            sample->pending=g[6];
        }
        /* The first HCI dispatch occurs before the native send. Keep its
         * existing sample, independently of later no-A4 failures. */
        if(dispatch.hci_calls==1) {
            first_order.hci.psn=psn;
            first_order.hci.flags=sample->flags;
            first_order.hci.state=sample->state;
            first_order.hci.pending=sample->pending;
            first_order.hci.credit=sample->credit;
        }
    }
    result=psn;
out:
    osal_irq_restore(key);
    return result;
}

void __wrap_gle_iso_send_data_handle(void *instance,uint8_t event,void *data)
{
    (void)dispatch_enter(data,event,NULL);
    __real_gle_iso_send_data_handle(instance,event,data);
}

void __wrap_gle_hci_internal_imb_data_send(void *instance,uint8_t event,void *data)
{
    route_sample before;
    uint16_t psn=dispatch_enter(data,event,&before);
    __real_gle_hci_internal_imb_data_send(instance,event,data);
    if(psn==UINT16_MAX)return;
    unsigned key=osal_irq_lock();
#ifdef HI3372_RESTART_SLOTS
    if(probe_invalid(psn)) {
        dispatch_inc(&dispatch.conflict);
        osal_irq_restore(key);
        return;
    }
#endif
    unsigned i=probe_position(psn)/32;
    uint32_t bit=1u<<(probe_position(psn)%32);
    if(!dispatch_current() || dispatch.returned[i]&bit)dispatch_inc(&dispatch.conflict);
    dispatch.returned[i]|=bit;
    if(!(handoff.entered[i]&bit)) {
        if(!dispatch.missed) {
            dispatch.first_psn=psn;
            dispatch.first_flags=before.flags;
            dispatch.first_state=before.state;
            dispatch.first_pending=before.pending;
            dispatch.first_credit=before.credit;
            dispatch.down_at_return=member_receipt.down;
        }
        dispatch_inc(&dispatch.missed);
    }
    osal_irq_restore(key);
}
#endif

static bool first_tx_claim(const uint8_t *wire,uint16_t length)
{
    unsigned key=osal_irq_lock();
    if(first_tx.length) {
        osal_irq_restore(key);
        return false;
    }
    first_tx.magic=0x54494350;
    first_tx.version=1;
    first_tx.size=sizeof(first_tx);
    uint32_t *skip=NULL;
    if(length<3)skip=&first_tx.short_id;
    else if(!paths.generation || !paths.ready || paths.retired || paths.conflicts || paths.pending ||
            paths.generation!=member_receipt.generation || paths.conn!=member_receipt.conn ||
            paths.set!=member_receipt.set || paths.member!=member_receipt.id ||
            paths.handle!=member_receipt.handle || !member_receipt.host_linked ||
            member_receipt.up!=1 || member_receipt.down || member_receipt.failed || member_receipt.foreign ||
            !hi3372_control_authorized_locked(paths.generation,(uint16_t)paths.conn))skip=&first_tx.unowned;
    else if((read16(wire+1)&0xfffu)!=paths.handle)skip=&first_tx.foreign;
    if(skip) {
        if(*skip!=UINT32_MAX)++*skip;
    } else {
        first_tx.generation=paths.generation;
        first_tx.conn=paths.conn;
        first_tx.set=paths.set;
        first_tx.slot=paths.member;
        first_tx.member=paths.handle;
        first_tx.length=length;
    }
    osal_irq_restore(key);
    return !skip;
}
#endif

#ifndef HI3372_NATIVE_INCOMING_CONTROL
static const uint8_t *member_row(uint8_t set,uint8_t label,uint16_t handle)
{
    const uint8_t *group=gle_dm_iso_get_group_info(set,GROUP_UNICAST);
    if (!group || group[0]!=set || group[1]!=GROUP_UNICAST || group[2] || group[3]!=1 ||
        group[16]!=label || read16(group+18)!=handle) return NULL;
    return group+16;
}
#endif

#ifdef HI3372_NATIVE_STANDARD_CREATE
extern void *pack_hci_gle_par(uint32_t opcode,uint8_t owner_class);
extern void gle_hci_cmd_send_proc(void *command,const uint8_t *body,uint16_t length,uint32_t owner);

static uint32_t member_standard_create(uint8_t set,uint16_t handle,uint16_t parent)
{
    /* V1.1.0 §8.10.3. Keep the original Host node, owner class and ISO
     * establishment event selector. The sender masks bit 15 on DLI. */
    enum { ISO_MEMBER_COMPLETE=0x62, ISO_OWNER_CLASS=0x55 };
    const uint8_t body[]={set,1,(uint8_t)handle,(uint8_t)(handle>>8),(uint8_t)parent,(uint8_t)(parent>>8)};
    void *command=pack_hci_gle_par((ISO_MEMBER_COMPLETE<<16)|MEMBER_STANDARD_HOST,ISO_OWNER_CLASS);
    if(!command)return (uint32_t)AUDIO_E_NO_CREDIT;
    gle_hci_cmd_send_proc(command,body,sizeof(body),set);
    return 0; /* handed to the native queue; transport and Controller status follow */
}

/* Called under the member lock. A Host timeout or an unpaired rejection
 * does not establish that the Controller never acquired the child. */
static bool member_standard_rejected(void)
{
    unsigned sends=0,ingress=0,retired=0;
    uint8_t status=0;
    if(member_trace.overflow || !standard_retire_returned)return false;
    for(unsigned i=0;i<member_trace.used;++i) {
        const member_trace_row *row=&member_trace.entries[i];
        if(row->stage==MEMBER_TRACE_SEND && row->opcode==MEMBER_STANDARD_CREATE) {
            if(++sends!=1 || row->length!=6 || row->captured!=6 || row->prefix[0]!=member_receipt.set ||
               row->prefix[1]!=1 || read16(row->prefix+2)!=member_receipt.handle ||
               read16(row->prefix+4)!=member_receipt.conn)return false;
        } else if(row->stage==MEMBER_TRACE_INGRESS && row->opcode==MEMBER_STANDARD_CREATE) {
            if(sends!=1 || ++ingress!=1 || (uint16_t)row->detail!=1 || row->length!=4 || row->captured!=4)
                return false;
            status=row->prefix[3];
        } else if(row->stage==MEMBER_TRACE_RETIRE && row->opcode==MEMBER_STANDARD_HOST) {
            if(!ingress || !status || row->detail!=status || ++retired!=1)return false;
        }
    }
    return sends==1 && ingress==1 && retired==1;
}
#endif

static void member_state(uint8_t set, uint8_t type, const uint8_t *info, uint8_t state, uint8_t reason)
{
    unsigned irq=osal_irq_lock();
#ifdef HI3372_NATIVE_INCOMING_CONTROL
    if(incoming.generation && !incoming.response_issued && type==GROUP_UNICAST && set==incoming.set)
        ++incoming.early_state;
#endif
    /* The borrowed callback prefix is local ACL connection (LE16), then
     * member label. The ISO handle comes from the Controller group receipt. */
    if (member_receipt.generation && type==GROUP_UNICAST && set==member_receipt.set) {
        if (!info || read16(info)!=member_receipt.conn || info[2]!=member_receipt.id) {
            ++member_receipt.foreign;
        } else {
            member_receipt.last_state=state;
            member_receipt.last_reason=reason;
#ifdef HI3372_TRACE_MEMBER_HCI
            member_trace_locked(MEMBER_TRACE_CALLBACK,0,NULL,0,(uint32_t)state | ((uint32_t)reason<<8));
#endif
            if (state==MEMBER_UP && !reason) ++member_receipt.up;
            else if (state==MEMBER_DOWN) {
                ++member_receipt.down;
#ifdef HI3372_NATIVE_MEDIA
                credit_down_locked(reason);
#endif
            }
            else if (state==MEMBER_FAILED) ++member_receipt.failed;
            else ++member_receipt.foreign;
        }
    }
    osal_irq_restore(irq);
}

#ifdef HI3372_NATIVE_INCOMING_CONTROL
extern const uint8_t *gle_dm_iso_get_group_info_by_conn_id(uint8_t,uint16_t,uint8_t);
extern const uint8_t *gle_dm_iso_get_member_info_from_group_by_member_hdl(const uint8_t *,uint16_t);
extern uint32_t sle_iso_connect_response(uint8_t,uint8_t,const native_group_member *,uint16_t);

static const uint8_t *incoming_group(void)
{
    return gle_dm_iso_get_group_info_by_conn_id((uint8_t)incoming.set,(uint16_t)incoming.conn,GROUP_UNICAST);
}

static const uint8_t *incoming_row(const uint8_t *g,uint16_t handle)
{
    if(!g || g[0]!=incoming.set || g[1]!=GROUP_UNICAST || g[2]!=1)return NULL;
    const uint8_t *row=gle_dm_iso_get_member_info_from_group_by_member_hdl(g,handle);
    return row && row[0]==incoming.label && read16(row+2)==handle ? row : NULL;
}

static void incoming_request(uint8_t set,uint8_t type,const uint8_t *info)
{
    unsigned irq=osal_irq_lock();
    if(incoming.generation && type==GROUP_UNICAST) {
        if(!info || set!=incoming.set || read16(info)!=incoming.conn || info[2]!=incoming.label)
            ++incoming.foreign;
        else
            ++incoming.requests;
    }
    osal_irq_restore(irq);
}

#ifdef HI3372_INCOMING_LABEL_RESPONSE
/* Pinned sapi_gle_iso_update_label uses this message on the original GLE
 * worker. Its allocation is owned by that worker after submission.
 * The public APIs select only locally originated groups. Resolve the
 * admitted inbound member here and keep the original command packer. */
typedef struct {
    uint32_t target;
    uint16_t event, length;
    void *payload;
    void (*handler)(void *,uint32_t,void *);
    uint8_t priority;
} native_label_work;
#if UINTPTR_MAX == UINT32_MAX
_Static_assert(offsetof(native_label_work,payload)==8 &&
               offsetof(native_label_work,handler)==12 &&
               offsetof(native_label_work,priority)==16,"RV32 GLE work message layout");
#endif
extern void *btos_new(size_t);
extern void btos_free(void *);
extern uint32_t gle_send_fsm_msg_proc(const native_label_work *);
extern void gle_aa_iso_update_label(const uint8_t *,const uint16_t *,uint8_t);

typedef struct {
    uint32_t generation;
    uint16_t conn, handle;
} incoming_label_request;
static struct {
    uint32_t magic, version, size;
    uint32_t generation, conn, handle, submitted, worker, resolved, queue_rc;
} label_response __asm__("hi3372_pcm_iso_label_response_record") __attribute__((used));
_Static_assert(sizeof(label_response)==40,"incoming label response receipt ABI");

static bool incoming_label_member_active(const incoming_label_request *request)
{
    const uint8_t *row=incoming_row(incoming_group(),request->handle);
    return incoming.linked && !incoming.foreign && incoming.set==1 && incoming.label==1 &&
           incoming.generation==request->generation && incoming.conn==request->conn &&
           member_receipt.handle==request->handle && member_receipt.up==1 && !member_receipt.down &&
           !member_receipt.failed && !member_receipt.foreign && row &&
           row[1]==MEMBER_HOST_LINKED && read16(row+4)==request->conn;
}

static void incoming_label_worker(void *fsm,uint32_t action,void *payload)
{
    (void)fsm;
    (void)action;
    const incoming_label_request *request=payload;
    unsigned irq=osal_irq_lock();
    ++label_response.worker;
    bool current=label_response.worker==1 && incoming_label_member_active(request);
    label_response.resolved=current;
    osal_irq_restore(irq);
    if(current) {
        /* Stock Host input for one remote group and its proven short slot 0.
         * Member label 1 is used only to resolve the row for the handle. */
        const uint8_t params[]={1,1,GROUP_UNICAST,0};
        gle_aa_iso_update_label(params,&request->handle,GROUP_UNICAST);
    }
    btos_free(payload);
}

static void incoming_label_respond(const incoming_label_request *expected)
{
    unsigned irq=osal_irq_lock();
    bool current=!label_response.generation && incoming_label_member_active(expected);
    if(current) {
        label_response.magic=0x34424f50;
        label_response.version=1;
        label_response.size=sizeof(label_response);
        label_response.generation=expected->generation;
        label_response.conn=expected->conn;
        label_response.handle=expected->handle;
        label_response.queue_rc=UINT32_MAX;
    }
    osal_irq_restore(irq);
    if(!current)return;
    incoming_label_request *payload=btos_new(sizeof(*payload));
    if(!payload)return;
    *payload=*expected;
    const native_label_work request={.target=0x02040000,.event=6,.length=sizeof(*payload),
        .payload=payload,.handler=incoming_label_worker,.priority=3};
    irq=osal_irq_lock();
    label_response.submitted=1;
    osal_irq_restore(irq);
    uint32_t rc=gle_send_fsm_msg_proc(&request);
    irq=osal_irq_lock();
    label_response.queue_rc=rc;
    osal_irq_restore(irq);

    /* Preserve the authenticated parent during the bounded observation.
     * A result or timeout does not turn the Host call into a B4 witness. */
    for(unsigned elapsed=0;!rc && elapsed<1000;elapsed+=POLL_MS) {
        irq=osal_irq_lock();
        current=incoming_label_member_active(expected);
        osal_irq_restore(irq);
        if(!current)break;
        osal_msleep(POLL_MS);
    }
}
#endif
#endif

#ifdef HI3372_NATIVE_LABEL_CONTROL
extern uint32_t sle_iso_start_member_label_delivery(uint8_t,uint8_t,uint8_t,const native_group_member *);
enum { LABEL_WAIT_MS=800 };
static struct {
    bool pending;
    uint8_t status;
    unsigned reports;
} label;

static void member_label_report(uint8_t set,uint8_t type,const uint8_t *info,const void *parameters,uint8_t status)
{
    unsigned irq=osal_irq_lock();
    if (label.pending && type==GROUP_UNICAST && set==member_receipt.set) {
        if (info && (parameters || status) && read16(info)==member_receipt.conn && info[2]==member_receipt.id) {
            ++label.reports;
            label.status=status;
            member_trace_locked(MEMBER_TRACE_LABEL_REPORT,0,NULL,0,(uint32_t)(parameters!=NULL) | ((uint32_t)status<<8));
        } else {
            ++member_receipt.foreign;
        }
    }
    osal_irq_restore(irq);
}

#ifdef HI3372_LOCAL_LABEL_UPDATE
/* The public Host entry resolves the local group, validates the member and
 * copies the request. Its fifth argument indexes the configured slot. */
extern uint32_t sle_iso_update_member_label(uint8_t,uint8_t,uint8_t,const native_group_member *,uint8_t);

static void local_label_update(uint8_t set,const native_group_member *member)
{
    const uint32_t rc=sle_iso_update_member_label(GROUP_UNICAST,set,1,member,0);
    unsigned irq=osal_irq_lock();
    member_trace_locked(MEMBER_TRACE_UPDATE_RETURN,0,NULL,0,rc);
    /* Do not start RELEASE while the stock task is still delivering the
     * update. A missing retirement is evidence loss, never a synthetic ACK. */
    for(unsigned elapsed=0; !rc && elapsed<LABEL_WAIT_MS && !member_receipt.down &&
            !member_receipt.failed && !member_receipt.foreign; elapsed+=POLL_MS) {
        bool retired=false;
        for(unsigned i=0;i<member_trace.used;++i) {
            const member_trace_row *row=&member_trace.entries[i];
            if(row->stage==MEMBER_TRACE_RETIRE && row->opcode==MEMBER_UPDATE_HOST) {
                retired=true;
                break;
            }
        }
        if(retired)break;
        osal_irq_restore(irq);
        osal_msleep(POLL_MS);
        irq=osal_irq_lock();
    }
    osal_irq_restore(irq);
}
#endif

static bool member_deliver_label(uint8_t set,const native_group_member *member)
{
    unsigned irq=osal_irq_lock();
    label.pending=true;
    osal_irq_restore(irq);
    uint32_t rc=sle_iso_start_member_label_delivery(GROUP_UNICAST,set,1,member);
    irq=osal_irq_lock();
    for (unsigned elapsed=0; !rc && !label.reports && !member_receipt.foreign && elapsed<LABEL_WAIT_MS; elapsed+=POLL_MS) {
        osal_irq_restore(irq);
        osal_msleep(POLL_MS);
        irq=osal_irq_lock();
    }
    bool delivered=!rc && label.reports==1 && !label.status && !member_receipt.foreign;
    label.pending=false;
    osal_irq_restore(irq);
    return delivered;
}
#endif
#endif

#ifdef HI3372_NATIVE_HOST_SDU
enum { PATH_REMOVE_LIVE=1, PATH_REMOVE_NOT_LIVE, PATH_REMOVE_SETTLED_AFTER_DOWN };

static bool path_identity_locked(uint32_t generation,uint16_t conn,bool after_down)
{
    if(!generation || record.phase!=GROUP_PROGRAMMED || record.generation!=generation ||
       record.conn!=conn || controller.conflict || member_receipt.generation!=generation ||
       member_receipt.conn!=conn || member_receipt.set!=record.set || member_receipt.id!=record.group ||
       !member_receipt.host_linked || member_receipt.up!=1 || member_receipt.down!=(uint32_t)after_down ||
       member_receipt.failed || member_receipt.foreign || member_receipt.handle!=controller.member_handle)
        return false;
    if(paths.generation && (paths.generation!=generation || paths.conn!=conn ||
       paths.set!=record.set || paths.member!=record.group || paths.group_handle!=controller.group_handle ||
       paths.handle!=member_receipt.handle))return false;
    return true;
}

static bool path_member_locked(uint32_t generation,uint16_t conn,bool after_down)
{
    if(!path_identity_locked(generation,conn,after_down))return false;
    const uint8_t *row=member_row(record.set,record.group,member_receipt.handle);
    if(!row)return false;
    if(after_down)return member_receipt.last_state==MEMBER_DOWN && !row[1] && read16(row+4)==UINT16_MAX;
    return row[1]==MEMBER_HOST_LINKED && read16(row+4)==conn;
}

#ifdef HI3372_NATIVE_MEDIA
static void credit_add(uint32_t *total,uint32_t value)
{
    if(value>UINT32_MAX-*total) {
        media_completions.saturated=1;
        *total=UINT32_MAX;
    } else *total+=value;
}

/* Host lookup + getters in the same short critical section as the scalar
 * identity check. Never keep a row across the original FSM call. */
enum credit_identity { CREDIT_MATCH, CREDIT_MISSING, CREDIT_CONFLICT };
static enum credit_identity credit_read_locked(uint32_t *pending,uint32_t *credit)
{
    const typeof(media_completions) *r=&media_completions;
    if(!hi3372_peer_media_live_locked(r->generation,r->conn,r->set,r->slot,r->member_handle) ||
       !hi3372_control_authorized_locked(r->generation,r->conn) ||
       paths.group_handle!=r->group_handle || controller.generation!=r->generation ||
       controller.conn!=r->conn)return CREDIT_CONFLICT;
    const uint8_t *g=gle_dm_iso_get_group_info(r->set,GROUP_UNICAST);
    if(!g)return CREDIT_MISSING;
    if(g[0]!=r->set || g[1]!=GROUP_UNICAST || g[2] || g[3]!=1 ||
       read16(g+4)!=r->group_handle || g[16]!=r->slot || g[17]!=MEMBER_HOST_LINKED ||
       read16(g+18)!=r->member_handle || read16(g+20)!=r->conn)return CREDIT_CONFLICT;
    *pending=g[6];
    *credit=gle_tx_icb_data_num_get();
    return CREDIT_MATCH;
}

#ifdef HI3372_MEDIA_RESTART
static bool tx_settled_locked(uint32_t accepted,uint32_t initial,bool terminal);
#endif

bool hi3372_peer_media_drained_locked(uint32_t gen,uint16_t conn,uint16_t member,
    uint32_t accepted,uint32_t initial_credit,uint32_t *observed_credit)
{
    if(!observed_credit || osal_in_interrupt())return false;
    const typeof(media_completions) *r=&media_completions;
    uint32_t pending=0;
    if(!gen || r->generation!=gen || r->conn!=conn || r->member_handle!=member ||
       r->member_handle==r->group_handle || media_credit_invalidated ||
       credit_read_locked(&pending,observed_credit)!=CREDIT_MATCH) {
        *observed_credit=gle_tx_icb_data_num_get();
        return false;
    }
    /* Only member event 9 supplies completed quantities. Foreign and group
     * events never pay down this member. No event is required for zero TX. */
    const uint32_t n=r->member_events;
    if(pending || !initial_credit || *observed_credit!=initial_credit ||
       r->malformed || r->missing || r->conflict || r->saturated || r->clamped ||
       r->delta_error || r->irq || r->zero || r->returns!=n || r->paired!=n ||
       r->seen!=(uint64_t)n+r->foreign+r->group_only ||
       r->raw_total!=accepted || r->applied!=accepted)return false;
#ifdef HI3372_MEDIA_RESTART
    if(restart_first.accepted && (credit_tail.conflict || credit_tail.saturated || credit_tail.down_count ||
       !tx_settled_locked(accepted,initial_credit,false)))return false;
#endif
    if(!n)return !accepted;
    return n<=accepted && r->last.flags==(CREDIT_BEFORE|CREDIT_AFTER|CREDIT_BALANCED) &&
        r->last_count && r->last.applied==r->last_count && !r->last.after_pending;
}

#ifdef HI3372_MEDIA_RESTART
bool hi3372_peer_media_restart_locked(uint32_t gen,uint16_t conn,uint16_t member,
    uint32_t accepted_first,uint32_t initial_credit)
{
    uint32_t observed;
    if(restart_first.accepted || !accepted_first || accepted_first>TX_WINDOW_FRAMES ||
       !hi3372_peer_media_drained_locked(gen,conn,member,accepted_first,initial_credit,&observed) ||
       credit_tail.conflict || credit_tail.saturated || credit_tail.down_count ||
       !tx_settled_locked(accepted_first,initial_credit,false))return false;
    /* The serialized caller has frozen the previous source. Keep its masks,
     * completion ledger, member and paths. Never reopen the previous PSNs. */
    restart_first.credit=(uint16_t)observed;
    restart_first.accepted=(uint16_t)accepted_first;
    return true;
}
#ifdef HI3372_RESTART_SLOTS
bool hi3372_peer_media_slots_locked(uint32_t gen,uint16_t conn,uint16_t member,uint16_t base)
{
    uint32_t observed=0;
    if(osal_in_interrupt() || !restart_first.accepted || second_psn ||
       base<TX_WINDOW_FRAMES || base>UINT16_MAX-TX_WINDOW_FRAMES ||
       !hi3372_peer_media_live_locked(gen,conn,paths.set,paths.member,member) ||
       !hi3372_control_authorized_locked(gen,conn) ||
       !hi3372_peer_media_drained_locked(gen,conn,member,restart_first.accepted,
                                        restart_first.credit,&observed))return false;
    second_psn=base;
    return true;
}
#endif
#endif

/* The observed local 0x2811 group keeps its member handle on DOWN. The
 * original Host can still select it by handle for event 9. Never change
 * the live ledger or authorize another borrow from these snapshots. */
static void credit_point_locked(credit_point *p,bool irq,bool live,uint32_t pending,uint32_t credit)
{
    const typeof(credit_tail) *t=&credit_tail;
    const typeof(media_completions) *r=&media_completions;
    if(tail_order==UINT32_MAX || r->saturated)credit_tail.saturated=1;
    else ++tail_order;
    *p=(credit_point){.order=tail_order,.member_events=r->member_events,
        .returns=r->returns,.raw_total=r->raw_total};
    if(member_receipt.down)p->flags|=TAIL_DOWN;
    if(host_path[0].cancelled || host_path[1].cancelled)p->flags|=TAIL_CANCELLED;
    if(irq) { p->flags|=TAIL_IRQ;return; }
    if(live || hi3372_control_authorized_locked(t->generation,t->conn))p->flags|=TAIL_AUTH;
    if(t->conflict || tail_missing || !t->generation || record.wrong || record.removes ||
       !record.host_new || paths.conflicts || !paths.ready ||
       controller.generation!=t->generation || controller.conn!=t->conn ||
       paths.generation!=t->generation || paths.set!=t->set || paths.member!=t->slot ||
       paths.handle!=t->member_handle || paths.group_handle!=t->group_handle ||
       !path_identity_locked(t->generation,t->conn,member_receipt.down!=0))goto conflict;
    p->flags|=TAIL_OWNER;
    if(live) {
        /* Reuse the original guarded lookup on the normal hot path. */
        p->flags|=TAIL_LIVE|TAIL_ROW;
        p->row_state=MEMBER_HOST_LINKED;
        p->row_conn=t->conn;
    } else {
        const uint8_t *g=gle_dm_iso_get_group_info(t->set,GROUP_UNICAST);
        if(!g) {
            p->flags|=TAIL_MISSING;
            tail_missing=true;
            return;
        }
        if(g[0]!=t->set || g[1]!=GROUP_UNICAST || g[2] || g[3]!=1 ||
           read16(g+4)!=t->group_handle || g[16]!=t->slot || read16(g+18)!=t->member_handle)
            goto conflict;
        p->flags|=TAIL_ROW;
        p->row_state=g[17];
        p->row_conn=read16(g+20);
        pending=g[6];
        credit=gle_tx_icb_data_num_get();
    }
    if(!p->row_state && p->row_conn==UINT16_MAX) {
        tail_cleared=true;
        p->flags|=TAIL_CLEARED;
    } else if(!tail_cleared && !member_receipt.down &&
              p->row_state==MEMBER_HOST_LINKED && p->row_conn==t->conn) {
        p->flags|=TAIL_LINKED;
    } else goto conflict;
    p->pending=pending;
    p->credit=credit;
    return;
conflict:
    p->flags|=TAIL_CONFLICT;
    credit_tail.conflict=1;
}

static void credit_down_locked(uint8_t reason)
{
    if(!credit_tail.generation)return;
    credit_tail.down_count=member_receipt.down;
    if(credit_tail.down.order) { credit_tail.conflict=1;return; }
    credit_tail.down_reason=reason;
    credit_point_locked(&credit_tail.down,osal_in_interrupt()!=0,false,0,0);
}

static bool cleared_credit_point(const credit_point *p)
{
    const uint32_t required=TAIL_OWNER|TAIL_DOWN|TAIL_ROW|TAIL_CLEARED;
    const uint32_t optional=TAIL_AUTH|TAIL_CANCELLED;
    return (p->flags&~optional)==required && !p->row_state && p->row_conn==UINT16_MAX;
}

/* Run under the existing IRQ lock, immediately after the original FSM.
 * credit_point_locked has checked the installed identity and retained row
 * on both sides of the call. No lookup, pointer or lock spans that call.
 * DOWN pending minus verified returns is the only possible next pending.
 * Require the matching credit at both observation boundaries. */
static void lost_tail_step_locked(void)
{
    const typeof(media_completions) *r=&media_completions;
    const typeof(credit_tail) *t=&credit_tail;
    const credit_point *d=&t->down,*b=&t->before,*a=&t->after;
    if(!d->order || lost_tail.first_bad)return;
    uint32_t n=r->member_events,k=r->last_count,paid=lost_tail.returned;
    if(!n || n>(UINT32_MAX-1)/2 || !k || t->conflict || t->saturated || t->down_count!=1 ||
       r->saturated || media_credit_invalidated || r->last.flags || r->returns!=n ||
       !cleared_credit_point(d) || !cleared_credit_point(b) || !cleared_credit_point(a) ||
       d->member_events>=n || d->order!=2*d->member_events+1 || d->returns!=d->member_events ||
       r->paired!=d->member_events || r->applied!=d->raw_total ||
       n-d->member_events!=lost_tail.checked+1 || r->conflict!=lost_tail.checked+1 ||
       b->order!=2*n || b->member_events!=n || b->returns!=n-1 ||
       a->order!=2*n+1 || a->member_events!=n || a->returns!=n ||
       b->raw_total!=a->raw_total || a->raw_total!=r->raw_total ||
       (uint64_t)d->raw_total+paid+k!=a->raw_total ||
       paid>d->pending || b->pending!=d->pending-paid || k>b->pending ||
       b->credit!=d->credit+paid || a->pending!=b->pending-k || a->credit!=b->credit+k) {
        lost_tail.first_bad=n?n:UINT32_MAX;
        return;
    }
    ++lost_tail.checked;
    lost_tail.returned+=k;
}

static void observe_completed_packets(uint32_t fsm,uint32_t event,native_event_message *message)
{
    typeof(media_completions) *r=&media_completions;
    const uint8_t *wire=message->begin;
    uintptr_t bytes=(uintptr_t)message->end-(uintptr_t)wire;
    unsigned key=osal_irq_lock();
    if(!r->generation)goto pass;
    if(credit_tail.down.order && r->member_events!=r->returns && !lost_tail.first_bad)
        lost_tail.first_bad=r->member_events; /* reentrant event, even if foreign */
    credit_add(&r->seen,1);
    if(bytes!=7 || read16(wire+2)!=3) {
        credit_add(&r->malformed,1);
        goto pass;
    }
    uint16_t handle=read16(wire+4);
    if(handle==r->group_handle || handle!=r->member_handle) {
        /* A group-handle match alone can also be a parent ACB completion. */
        credit_add(handle==r->group_handle?&r->group_only:&r->foreign,1);
        goto pass;
    }
    const uint8_t count=wire[6];
    credit_sample sample={0};
    credit_add(&r->member_events,1);
    const uint32_t ordinal=r->member_events;
#ifdef HI3372_TRACE_TX_DISPATCH
    if(ordinal==1) {
        first_order.entered_at_event9=(uint16_t)handoff.entered_count;
        first_order.returned_at_event9=(uint16_t)handoff.returned_count;
        first_order.event9=(uint16_t)(handoff.entered_count+handoff.returned_count+1u);
    }
#endif
    credit_add(&r->raw_total,count);
    if(!count)credit_add(&r->zero,1);
    bool irq=osal_in_interrupt()!=0;
    enum credit_identity before=irq?CREDIT_MISSING:
        credit_read_locked(&sample.before_pending,&sample.before_credit);
    if(irq) {
        sample.flags=CREDIT_IRQ;
        credit_add(&r->irq,1);
    } else if(before==CREDIT_MATCH) {
        sample.flags=CREDIT_BEFORE;
        if(count>sample.before_pending) {
            sample.flags|=CREDIT_CLAMPED;
            credit_add(&r->clamped,1);
        }
    }
    if(ordinal==1) {
        memcpy(r->first_wire,wire,7);
        r->first=sample;
    }
    r->last=sample;
    r->last_count=count;
    if(ordinal!=r->returns+1u)credit_tail.conflict=1;
    credit_tail.ordinal=ordinal;
    credit_tail.raw_total=r->raw_total;
    credit_tail.last_count=count;
    credit_tail.after=(credit_point){0};
    credit_point_locked(&credit_tail.before,irq,before==CREDIT_MATCH,
                        sample.before_pending,sample.before_credit);
    osal_irq_restore(key);
    __real_hci_tl_gle_recv_event_proc(fsm,event,message);
    /* The FSM has consumed the message. Only local scalars survive. */
    key=osal_irq_lock();
    credit_add(&r->returns,1);
    enum credit_identity after=irq?CREDIT_MISSING:
        credit_read_locked(&sample.after_pending,&sample.after_credit);
    if(after==CREDIT_MATCH)sample.flags|=CREDIT_AFTER;
    if(before==CREDIT_CONFLICT || after==CREDIT_CONFLICT || ordinal!=r->member_events)
        credit_add(&r->conflict,1);
    else if(before!=CREDIT_MATCH || after!=CREDIT_MATCH)credit_add(&r->missing,1);
    else {
        uint32_t expected=count<sample.before_pending?count:sample.before_pending;
        if(sample.before_pending-expected==sample.after_pending &&
           sample.before_credit+expected==sample.after_credit) {
            sample.flags|=CREDIT_BALANCED;
            sample.applied=expected;
            credit_add(&r->paired,1);
            credit_add(&r->applied,expected);
        } else credit_add(&r->delta_error,1);
    }
    if(ordinal==1)r->first=sample;
    if(ordinal==r->member_events) {
        r->last=sample;
        credit_point_locked(&credit_tail.after,irq,after==CREDIT_MATCH,
                            sample.after_pending,sample.after_credit);
        lost_tail_step_locked();
    } else credit_tail.conflict=1;
    osal_irq_restore(key);
    return;
pass:
    osal_irq_restore(key);
    __real_hci_tl_gle_recv_event_proc(fsm,event,message);
}
#endif

/* Capture the same member's state with the borrowed removal callback.
 * A DOWN may clear the Host row before the AS task next gets the CPU. */
static void path_report(bool removal,uint8_t set,uint8_t type,const uint8_t *info,uint8_t direction,uint8_t status)
{
    unsigned irq=osal_irq_lock();
    if(!paths.pending || direction>1 || paths.pending!=1u+direction+2u*removal) {
        path_conflict_locked();
    } else {
        path_operation *op=&paths.operations[paths.pending-1];
        if(op->callbacks)path_conflict_locked();
        else {
            op->set=set;
            op->type=type;
            op->direction=direction;
            op->status=status;
            if(info) {
                op->has_id=1;
                op->conn=read16(info);
                op->member=info[2];
            }
            if(removal)op->removal_phase=path_member_locked(paths.generation,paths.conn,false) ?
                PATH_REMOVE_LIVE : PATH_REMOVE_NOT_LIVE;
            op->callbacks=1;
        }
    }
    osal_irq_restore(irq);
}

static void path_set(uint8_t set,uint8_t type,const uint8_t *info,uint8_t direction,uint8_t status)
{
    path_report(false,set,type,info,direction,status);
}
static void path_removed(uint8_t set,uint8_t type,const uint8_t *info,uint8_t direction,uint8_t status)
{
    path_report(true,set,type,info,direction,status);
}

static bool path_request(enum hi3372_pcm_direction direction,bool removal)
{
    const unsigned slot=direction+2u*removal;
    path_operation *op=&paths.operations[slot];
    struct hi3372_pcm_path *path=&host_path[direction];
    const struct hi3372_pcm_link link={.id={paths.conn,paths.member},.type=GROUP_UNICAST,.group=paths.set};
    /* 10003 8.10.13 DLI ID 0. The reference ACTM→QOSM→CM route passes
     * the stream format through. No vendor codec tail or delay. Candidate
     * only: actual acceptance requires the raw Controller result. */
    const struct hi3372_pcm_dli_codec codec={.format=0};
    uint16_t group,handle;
    if(sle_iso_get_link_hdl(link.type,link.group,&link.id,&group,&handle) ||
       group!=paths.group_handle || handle!=paths.handle)return false;
    unsigned irq=osal_irq_lock();
    if(paths.pending || paths.conflicts || op->submitted || !path_member_locked(paths.generation,paths.conn,false)) {
        osal_irq_restore(irq);
        return false;
    }
    paths.pending=slot+1;
    osal_irq_restore(irq);
    bool accepted=removal ? hi3372_pcm_path_remove(path,paths.generation) :
        hi3372_pcm_path_setup(path,paths.generation,&link,direction,&codec);
    irq=osal_irq_lock();
    op->submitted=accepted;
    if(!accepted) {
        if(op->callbacks || op->command_bytes || op->completion_bytes)path_conflict_locked();
        else paths.pending=0;
        osal_irq_restore(irq);
        return false;
    }
    for(unsigned ms=0; !op->callbacks && !paths.conflicts && ms<PATH_WAIT_MS; ms+=POLL_MS) {
        osal_irq_restore(irq);
        osal_msleep(POLL_MS);
        irq=osal_irq_lock();
    }
    if(!op->callbacks)op->timed_out=1;
    if(op->callbacks!=1 || paths.conflicts || (removal && op->removal_phase!=PATH_REMOVE_LIVE)) {
        osal_irq_restore(irq);
        return false;
    }
    const uint8_t expected[13]={(uint8_t)handle,(uint8_t)(handle>>8),(uint8_t)direction};
    bool matched=op->command_bytes==(removal?3:13) && !memcmp(op->command,expected,op->command_bytes) &&
        op->completion_bytes==6 && read16(op->completion)==(removal?PATH_REMOVE:PATH_SET) &&
        op->completion[3]==op->status && read16(op->completion+4)==handle &&
        path->group_handle==group && path->member_handle==handle;
    if(!path_member_locked(paths.generation,paths.conn,false)) {
        /* Only settle the exact, already-acknowledged removal when the same
         * member was live at callback time and is now demonstrably cleared.
         * DOWN alone cannot retire any path or authorize another command. */
        bool settled=removal && matched && !op->status && op->has_id && op->conn==paths.conn &&
            op->member==paths.member && op->set==paths.set && op->type==GROUP_UNICAST &&
            op->direction==direction && path->direction==direction && path->cancelled &&
            path->state==HI3372_PATH_REMOVING && path->generation==paths.generation &&
            path->link.id.connection==paths.conn && path->link.id.member==paths.member &&
            path->link.group==paths.set && path->link.type==GROUP_UNICAST &&
            path_member_locked(paths.generation,paths.conn,true);
        if(settled) {
            op->matched=1;
            op->removal_phase=PATH_REMOVE_SETTLED_AFTER_DOWN;
            op->result=HI3372_PATH_CONFIRMED;
            path->state=HI3372_PATH_REMOVED;
            paths.pending=0;
        }
        osal_irq_restore(irq);
        return settled;
    }
    paths.pending=0;
    osal_irq_restore(irq);
    const struct hi3372_pcm_member id={op->conn,op->member};
    op->result=hi3372_pcm_path_result(path,paths.generation,removal,op->set,op->type,
        op->has_id ? &id : NULL,op->direction,op->status);
    op->matched=matched;
    op->rejected=matched && !removal && op->result==HI3372_PATH_FAILED && op->status;
    return matched && op->result==HI3372_PATH_CONFIRMED;
}

bool hi3372_peer_iso_paths_open(uint32_t generation,uint16_t conn)
{
    unsigned irq=osal_irq_lock();
    if(paths.generation || paths.conflicts || !path_member_locked(generation,conn,false)) {
        osal_irq_restore(irq);
        return false;
    }
    paths.magic=0x50444350;
    paths.version=2;
    paths.size=sizeof(paths);
    paths.generation=generation;
    paths.conn=conn;
    paths.set=record.set;
    paths.member=record.group;
    paths.handle=member_receipt.handle;
    paths.group_handle=controller.group_handle;
#ifdef HI3372_NATIVE_MEDIA
    handoff.magic=0x544c4350;
    handoff.version=TX_PROBE_VERSION;
    handoff.size=sizeof(handoff);
    handoff.generation=generation;
    handoff.conn=conn;
    handoff.set=paths.set;
    handoff.slot=paths.member;
    handoff.member=paths.handle;
    handoff.group_handle=paths.group_handle;
#ifdef HI3372_TRACE_TX_DISPATCH
    dispatch.magic=0x44584350;
    dispatch.version=TX_PROBE_VERSION;
    dispatch.size=sizeof(dispatch);
    dispatch.generation=generation;
    dispatch.conn=conn;
    dispatch.set=paths.set;
    dispatch.slot=paths.member;
    dispatch.member=paths.handle;
    dispatch.group_handle=paths.group_handle;
    first_order.magic=0x314f3441; /* A4O1 */
    first_order.version=1;
    first_order.size=sizeof(first_order);
    first_order.generation=generation;
    first_order.conn=conn;
    first_order.set=paths.set;
    first_order.slot=paths.member;
    first_order.member=paths.handle;
    first_order.group_handle=paths.group_handle;
#endif
    media_completions.magic=0x39434350;
    media_completions.version=1;
    media_completions.size=sizeof(media_completions);
    media_completions.generation=generation;
    media_completions.conn=conn;
    media_completions.set=paths.set;
    media_completions.slot=paths.member;
    media_completions.member_handle=paths.handle;
    media_completions.group_handle=paths.group_handle;
    credit_tail.magic=0x54434350;
    credit_tail.version=1;
    credit_tail.size=sizeof(credit_tail);
    credit_tail.generation=generation;
    credit_tail.conn=conn;
    credit_tail.set=paths.set;
    credit_tail.slot=paths.member;
    credit_tail.member_handle=paths.handle;
    credit_tail.group_handle=paths.group_handle;
#endif
    osal_irq_restore(irq);
    bool both=path_request(HI3372_PCM_TX,false) && path_request(HI3372_PCM_RX,false);
    irq=osal_irq_lock();
    paths.ready=both && !paths.conflicts && path_member_locked(generation,conn,false);
    osal_irq_restore(irq);
    return paths.ready;
}

#ifdef HI3372_PEER_CONTROL
bool hi3372_peer_iso_paths_current(uint32_t generation,uint16_t conn,uint8_t set,uint8_t slot,uint16_t *handle)
{
    if(!handle || !generation || generation!=paths.generation || conn!=paths.conn ||
       set!=paths.set || slot!=paths.member || !paths.ready || paths.retired ||
       !hi3372_pcm_path_current(&host_path[0],generation,HI3372_PCM_TX) ||
       !hi3372_pcm_path_current(&host_path[1],generation,HI3372_PCM_RX))return false;
    /* The SDK lookups above must not run inside the IRQ lock. Recheck the
     * current parent, Host row and the member after both lookups. */
    unsigned key=osal_irq_lock();
    bool live=paths.ready && !paths.retired && !paths.conflicts && !paths.pending &&
        set==paths.set && slot==paths.member && paths.handle==host_path[0].member_handle &&
        paths.handle==host_path[1].member_handle && path_member_locked(generation,conn,false);
    if(live)*handle=(uint16_t)paths.handle;
    osal_irq_restore(key);
    return live;
}
#endif

#ifdef HI3372_NATIVE_MEDIA
/* Hot path under the existing IRQ lock. Reject a latched DOWN even when
 * the parent is still authorized. Setup and TX retain their SDK checks. */
bool hi3372_peer_media_live_locked(uint32_t gen,uint16_t conn,uint8_t set,uint8_t slot,uint16_t member)
{
    return paths.generation==gen && paths.conn==conn && paths.set==set && paths.member==slot &&
        paths.handle==member && paths.ready && !paths.retired && !paths.conflicts && !paths.pending &&
        !host_path[HI3372_PCM_TX].cancelled && !host_path[HI3372_PCM_RX].cancelled &&
        path_identity_locked(gen,conn,false);
}

/* The SDK may already have cleared its Host row before reporting DOWN.
 * Check only our retained installation receipts here. Never submit removal
 * against a stale handle or free anything that the SDK could still own. */
bool hi3372_peer_media_cancel_lost_locked(uint32_t gen,uint16_t conn,bool parent_down)
{
    bool down=member_receipt.down==1 && member_receipt.last_state==MEMBER_DOWN;
    if(osal_in_interrupt() || !gen || paths.generation!=gen || paths.conn!=conn ||
       !paths.ready || paths.retired || paths.pending || paths.conflicts || record.wrong ||
       !path_identity_locked(gen,conn,down) ||
       (!down && (!parent_down || hi3372_control_authorized_locked(gen,conn))))return false;
    for(unsigned i=0;i<2;++i) {
        const struct hi3372_pcm_path *path=&host_path[i];
        if(path->state!=HI3372_PATH_READY || path->generation!=gen || path->direction!=i ||
           path->link.type!=GROUP_UNICAST || path->link.group!=paths.set ||
           path->link.id.connection!=conn || path->link.id.member!=paths.member ||
           path->group_handle!=paths.group_handle || path->member_handle!=paths.handle ||
           paths.operations[2+i].submitted)return false;
    }
    /* Validate both before closing either. ready retains its setup meaning. */
    hi3372_pcm_path_cancel(&host_path[HI3372_PCM_TX],gen);
    hi3372_pcm_path_cancel(&host_path[HI3372_PCM_RX],gen);
    return true;
}

/* Only the serialized application task owns setup/remove. Never return a
 * copy that could outlive the actual member and both completed paths. */
const struct hi3372_pcm_path *hi3372_peer_iso_borrow(uint32_t gen,uint16_t conn,
    uint8_t set,uint8_t slot,uint16_t member,enum hi3372_pcm_direction direction)
{
    uint16_t current;
    if ((direction!=HI3372_PCM_TX && direction!=HI3372_PCM_RX) ||
        !hi3372_peer_iso_paths_current(gen,conn,set,slot,&current) || current!=member)return NULL;
    return &host_path[direction];
}
#endif

bool hi3372_peer_iso_paths_close(uint32_t generation,uint16_t conn)
{
    if(!generation || paths.generation!=generation || paths.conn!=conn || paths.retired)return false;
    bool quiet=true;
    for(unsigned i=2;i>0;--i) {
        struct hi3372_pcm_path *path=&host_path[i-1];
        if(path->state==HI3372_PATH_EMPTY || paths.operations[i-1].rejected)continue;
        hi3372_pcm_path_cancel(path,generation);
        if(path->state!=HI3372_PATH_READY || !path_request(i-1,true))quiet=false;
    }
    unsigned irq=osal_irq_lock();
    paths.retired=quiet && !paths.pending && !paths.conflicts;
    osal_irq_restore(irq);
    return paths.retired;
}
#endif

static const native_iso_callbacks iso_callbacks = {
#ifdef HI3372_NATIVE_HOST_SDU
    .path_set=path_set,.path_removed=path_removed,
#endif
    .configured=controller_configured,.removed=controller_removed,
#ifdef HI3372_NATIVE_OPEN_CONTROL
    .state_changed=member_state,
#ifdef HI3372_NATIVE_INCOMING_CONTROL
    .connect_request=incoming_request,
#endif
#ifdef HI3372_NATIVE_LABEL_CONTROL
    .label_report=member_label_report,
#elif defined(HI3372_INCOMING_LABEL_OBSERVE)
    .label_report=incoming_label_report,
#endif
#endif
};
enum { CONTROLLER_INTERLEAVED_EVENTS = 1 };

#ifdef HI3372_NATIVE_FIXED_GROUP
/* Fixed 320 B/10 ms profile. Both PHY choices retain the same group:
 * 327 B PDU before MIC, one event and one new PDU per direction, flush timeout=1.
 * The pinned v1 constructor supplies the sleep-clock field itself. */
enum { FIXED_PCM_PERIOD_US=10000, FIXED_PCM_SDU=320, FIXED_PCM_PDU=327,
       FIXED_GROUP_UNIT_US=250, FIXED_GFSK_PILOT=3 };
#if defined(HI3372_STOCK_PEER_GFSK_2M) && (!defined(HI3372_STOCK_PEER_SCHEDULE) || \
    !defined(HI3372_NATIVE_FIXED_GROUP) || defined(HI3372_STANDARD_FIXED_GROUP))
#error "The 2 MHz diagnostic requires the registered stock fixed group"
#endif
#if defined(HI3372_STOCK_PEER_GFSK_2M) || defined(HI3372_FT2_PILOT)
enum { FIXED_CONTROL_BANDWIDTH=1 };
#else
enum { FIXED_CONTROL_BANDWIDTH=0 };
#endif
#endif

#ifdef HI3372_STANDARD_FIXED_GROUP
static uint32_t standard_fixed_group_request(uint8_t set,uint8_t member)
{
    /* T/XS 10003-2025 §8.10.2, one member, using the values from the
     * 0x2811 control. The standard does not carry its extra prefix byte. */
    const uint8_t body[]={set, 0x10,0x27,0, 0x10,0x27,0, 1,1, 40,0, 0,
        CONTROLLER_INTERLEAVED_EVENTS,0,1, member,1, 0x40,1,0x40,1,
        0x47,1,0x47,1, 0,0,0,0,0,0, FIXED_GFSK_PILOT,FIXED_GFSK_PILOT,1,1};
    _Static_assert(sizeof(body)==ORIGINAL_SET_WIRE,"one standard fixed ISO member");
    void *command=pack_hci_gle_par(SET_GROUP_OPCODE,55);
    if (!command) return (uint32_t)AUDIO_E_NO_CREDIT;
    gle_hci_cmd_send_proc(command,body,sizeof(body),set);
    return 0;
}

static bool standard_fixed_group_applied(uint8_t set)
{
    const native_command_result *raw=&controller.set_ingress, *host=&controller.set_result;
    return raw->events==1 && raw->reason==2 && raw->present && raw->length==8 &&
           host->events==1 && !host->reason && host->present && host->length==raw->length &&
           !memcmp(raw->body,host->body,raw->length) && read16(raw->body)==SET_GROUP_OPCODE &&
           !raw->body[3] && raw->body[4]==set && raw->body[5]==1 &&
           read16(raw->body+6)==controller.member_handle && controller.member_handle<=0xfff;
}
#endif

bool hi3372_peer_iso_group_program(uint32_t generation, uint16_t conn, const audio_as_sle_qos *qos)
{
    uint8_t set, member;
    if (controller.generation || !audio_as_sle_qos_valid(qos) || qos->adaptation ||
        !hi3372_peer_iso_group_ids(generation,conn,&set,&member) || qos->set_id != set || qos->group_id != member)
        return false;
#ifdef HI3372_NATIVE_FIXED_GROUP
    if (qos->interval_us!=FIXED_PCM_PERIOD_US || qos->maximum_sdu!=FIXED_PCM_SDU ||
        qos->transport_ms!=20 || qos->retransmissions) return false;
#endif

    controller.magic=0x44474350;
    controller.version=RECEIPT_VERSION;
    controller.size=sizeof(controller);
    controller.generation=generation;
    controller.conn=conn;
    controller.register_rc=controller.set_rc=controller.remove_rc=UINT32_MAX;
    controller.set_status=controller.remove_status=controller.group_handle=controller.member_handle=UINT32_MAX;
    controller.member=UINT32_MAX;
    uint8_t role=UINT8_MAX;
    controller.role_rc=sle_get_connect_role(conn,&role);
    controller.role=role;
    if (controller.role_rc || role != SLE_LINK_ROLE_G) return false;
    controller.register_rc=sle_iso_register_callbacks(&iso_callbacks);
    if (controller.register_rc) return false;

#if defined(HI3372_NATIVE_FIXED_GROUP) && !defined(HI3372_STANDARD_FIXED_GROUP)
    const native_group_profile profile={.tx_interval=qos->interval_us,.rx_interval=qos->interval_us,
        .group_interval=qos->interval_us/FIXED_GROUP_UNIT_US,.tx_flush=1,.rx_flush=1,
        .allocation=CONTROLLER_INTERLEAVED_EVENTS,.adaptation=qos->adaptation,.host_byte14=0};
    const native_member_qos member_qos={.events=1,.tx_max_sdu=qos->maximum_sdu,.rx_max_sdu=qos->maximum_sdu,
        .tx_max_pdu=FIXED_PCM_PDU,.rx_max_pdu=FIXED_PCM_PDU,
        .tx_bw=FIXED_CONTROL_BANDWIDTH,.rx_bw=FIXED_CONTROL_BANDWIDTH,
#ifdef HI3372_FT2_PILOT
        .tx_frame=1,.rx_frame=1,.tx_mcs=6,.rx_mcs=6,.tx_pilot=HI3372_FT2_PILOT,.rx_pilot=HI3372_FT2_PILOT,
#else
        .tx_pilot=FIXED_GFSK_PILOT,.rx_pilot=FIXED_GFSK_PILOT,
#endif
        .tx_bn=1,.rx_bn=1};
#elif !defined(HI3372_STANDARD_FIXED_GROUP)
    /* The pinned BT image's 0x2801 handler accepts only cross allocation
     * (0x52c66..0x52c68). One configured member has no other event to reorder. */
    const native_group_profile profile={.tx_interval=qos->interval_us,.rx_interval=qos->interval_us,
        .tx_latency=qos->transport_ms,.rx_latency=qos->transport_ms,.allocation=CONTROLLER_INTERLEAVED_EVENTS};
    const native_member_qos member_qos={qos->maximum_sdu,qos->maximum_sdu,qos->retransmissions,qos->retransmissions};
#endif
#ifndef HI3372_STANDARD_FIXED_GROUP
    const native_member_profile members={.member=member,.count=1,.qos=&member_qos};
#endif
    unsigned irq=osal_irq_lock();
    record.phase=GROUP_PROGRAMMING;
    osal_irq_restore(irq);
#ifdef HI3372_STANDARD_FIXED_GROUP
    uint32_t rc=standard_fixed_group_request(set,member);
#elif defined(HI3372_NATIVE_FIXED_GROUP)
    uint32_t rc=sle_iso_set_group_param_v1(GROUP_UNICAST,set,&profile,1,&members);
#else
    uint32_t rc=sle_iso_set_group_param_v2(GROUP_UNICAST,set,&profile,1,&members);
#endif
    irq=osal_irq_lock();
    controller.set_rc=rc;
    for (unsigned elapsed=0; !rc && !controller.set_done && elapsed<RESERVE_WAIT_MS; elapsed+=POLL_MS) {
        osal_irq_restore(irq);
        osal_msleep(POLL_MS);
        irq=osal_irq_lock();
    }
    bool configured=!rc && controller.set_done && !controller.set_status;
#ifdef HI3372_STANDARD_FIXED_GROUP
    configured=configured && standard_fixed_group_applied(set) && !controller.conflict &&
               controller.count==1 && controller.member==member && controller.group_handle<UINT16_MAX;
#endif
    if (configured) record.phase=GROUP_PROGRAMMED;
    else if (rc && !controller.set_done && !controller.set_len) record.phase=GROUP_READY;
    else record.phase=GROUP_FAULT;
    bool valid=record.phase==GROUP_PROGRAMMED && controller.count==1 && controller.member==member &&
               controller.group_handle<UINT16_MAX && controller.member_handle<=0xfff && !controller.conflict &&
               controller.set_len==sizeof(controller.set_wire) && controller.sent_len==sizeof(controller.sent_wire);
    osal_irq_restore(irq);
    return valid;
}

#ifdef HI3372_NATIVE_OPEN_CONTROL
#ifdef HI3372_NATIVE_INCOMING_CONTROL
#ifdef HI3372_INCOMING_LABEL_OBSERVE
bool hi3372_peer_iso_arm_label_observation(uint32_t generation,uint16_t conn)
{
    if(!generation || label_observation.generation)return false;
    uint8_t role=UINT8_MAX;
    uint32_t role_rc=sle_get_connect_role(conn,&role);
    unsigned irq=osal_irq_lock();
    label_observation.magic=0x4c494f50;
    label_observation.version=1;
    label_observation.size=sizeof(label_observation);
    label_observation.generation=generation;
    label_observation.conn=conn;
    label_observation.role_rc=role_rc;
    label_observation.role=role;
    label_observation.register_rc=UINT32_MAX;
    osal_irq_restore(irq);
    if(role_rc || role!=SLE_LINK_ROLE_T)return false;
    uint32_t rc=sle_iso_register_callbacks(&iso_callbacks);
    irq=osal_irq_lock();
    label_observation.register_rc=rc;
    osal_irq_restore(irq);
    return rc==0;
}
#endif

bool hi3372_peer_iso_incoming_arm(uint32_t generation,uint16_t conn,const audio_as_sle_qos *qos)
{
    if(incoming.generation || !generation || !audio_as_sle_qos_valid(qos) || qos->adaptation)
        return false;
    uint8_t role=UINT8_MAX;
    uint32_t role_rc=sle_get_connect_role(conn,&role);
    unsigned irq=osal_irq_lock();
    incoming.magic=0x52584950;
    incoming.version=1;
    incoming.size=sizeof(incoming);
    incoming.generation=generation;
    incoming.conn=conn;
    incoming.set=qos->set_id;
    incoming.label=qos->group_id;
    incoming.role_rc=role_rc;
    incoming.role=role;
    incoming.register_rc=incoming.response_rc=UINT32_MAX;
    osal_irq_restore(irq);
    if(role_rc || role!=SLE_LINK_ROLE_T)return false;
#ifdef HI3372_INCOMING_LABEL_OBSERVE
    if(label_observation.generation!=generation || label_observation.conn!=conn)return false;
    uint32_t rc=label_observation.register_rc;
#else
    uint32_t rc=sle_iso_register_callbacks(&iso_callbacks);
#endif
    irq=osal_irq_lock();
    incoming.register_rc=rc;
    osal_irq_restore(irq);
    return rc==0;
}
#endif

bool hi3372_peer_iso_member_open(uint32_t generation,uint16_t conn)
{
    unsigned irq=osal_irq_lock();
#ifdef HI3372_NATIVE_INCOMING_CONTROL
    if(!generation || incoming.generation!=generation || incoming.conn!=conn ||
       incoming.register_rc || member_receipt.generation) {
        osal_irq_restore(irq);
        return false;
    }
    for(unsigned elapsed=0;!(incoming.requests && incoming.iob) && !incoming.foreign && !incoming.imb &&
        elapsed<MEMBER_WAIT_MS;elapsed+=POLL_MS) {
        osal_irq_restore(irq);
        osal_msleep(POLL_MS);
        irq=osal_irq_lock();
    }
    const uint8_t *pending=incoming_row(incoming_group(),(uint16_t)incoming.iob_handle);
    if(incoming.requests!=1 || incoming.iob!=1 || incoming.imb || incoming.foreign || incoming.early_state ||
       !pending || pending[1]!=INCOMING_WAITING || read16(pending+4)!=conn) {
        osal_irq_restore(irq);
        return false;
    }
    uint8_t set=(uint8_t)incoming.set;
    const native_group_member member={.parent=conn,.id=(uint8_t)incoming.label};
#else
    /* This firmware creates one member per boot, after the same group and
     * the raw Command Complete agree on the Controller's assigned handle. */
    if (record.phase!=GROUP_PROGRAMMED || generation!=record.generation || conn!=record.conn ||
        member_receipt.generation || controller.set_result.events!=1 || controller.set_result.reason ||
        !controller.set_result.present || controller.set_result.length!=8 ||
        controller.set_ingress.events!=1 || controller.set_ingress.reason!=2 ||
        !controller.set_ingress.present || controller.set_ingress.length!=8 ||
        memcmp(controller.set_ingress.body,controller.set_result.body,8) ||
        read16(controller.set_result.body)!=SET_GROUP_OPCODE || controller.set_result.body[3] ||
        controller.set_result.body[4]!=record.set || controller.set_result.body[5]!=1 ||
        read16(controller.set_result.body+6)!=controller.member_handle) {
        osal_irq_restore(irq);
        return false;
    }
    uint8_t set=(uint8_t)record.set;
    const native_group_member member={.parent=conn,.id=(uint8_t)record.group};
#endif
    member_receipt.magic=0x4d4f4350;
    member_receipt.version=1;
    member_receipt.size=sizeof(member_receipt);
    member_receipt.generation=generation;
    member_receipt.conn=conn;
    member_receipt.set=set;
    member_receipt.id=member.id;
#ifdef HI3372_NATIVE_INCOMING_CONTROL
    member_receipt.handle=incoming.iob_handle;
    incoming.response_issued=1;
#else
    member_receipt.handle=controller.member_handle;
#endif
    member_receipt.create_rc=UINT32_MAX;
#ifdef HI3372_TRACE_MEMBER_HCI
    member_trace.magic=0x484d4350;
    member_trace.version=1;
    member_trace.size=sizeof(member_trace);
    member_trace.generation=generation;
    member_trace.conn=conn;
    member_trace.set=set;
    member_trace.handle=member_receipt.handle;
#ifdef HI3372_FT2_PILOT
    ft2.magic=0x31325446;
    ft2.generation=generation;
    ft2.conn=conn;
    ft2.set=set;
    ft2.handle=member_receipt.handle;
#endif
#endif
    osal_irq_restore(irq);

#ifdef HI3372_NATIVE_LABEL_CONTROL
    if (!member_deliver_label(set,&member)) return false;
#endif
#ifdef HI3372_NATIVE_INCOMING_CONTROL
    uint32_t rc=sle_iso_connect_response(GROUP_UNICAST,set,&member,0);
#elif defined(HI3372_NATIVE_STANDARD_CREATE)
    uint32_t rc=member_standard_create(set,(uint16_t)member_receipt.handle,conn);
#else
    uint32_t rc=sle_iso_create_member_connection(GROUP_UNICAST,set,1,&member,0);
#endif
    irq=osal_irq_lock();
    member_receipt.create_rc=rc;
#ifdef HI3372_NATIVE_INCOMING_CONTROL
    incoming.response_rc=rc;
#endif
    for (unsigned elapsed=0; !rc && !member_receipt.up && !member_receipt.down && !member_receipt.failed &&
         !member_receipt.foreign &&
         elapsed<MEMBER_WAIT_MS; elapsed+=POLL_MS) {
        osal_irq_restore(irq);
        osal_msleep(POLL_MS);
        irq=osal_irq_lock();
    }
#ifdef HI3372_NATIVE_INCOMING_CONTROL
    const uint8_t *row=incoming_row(incoming_group(),(uint16_t)member_receipt.handle);
#else
    const uint8_t *row=member_row(set,member.id,(uint16_t)member_receipt.handle);
#endif
    member_receipt.host_linked=row && row[1]==MEMBER_HOST_LINKED && read16(row+4)==conn;
    bool established=!rc && member_receipt.host_linked && member_receipt.up==1 &&
                     !member_receipt.down && !member_receipt.failed &&
                     !member_receipt.foreign;
#ifdef HI3372_NATIVE_INCOMING_CONTROL
    incoming.linked=established;
#endif
    osal_irq_restore(irq);
#ifdef HI3372_INCOMING_LABEL_RESPONSE
    if(established) {
        const incoming_label_request request={generation,conn,(uint16_t)member_receipt.handle};
        incoming_label_respond(&request);
    }
#endif
#ifdef HI3372_LOCAL_LABEL_UPDATE
    if(established)local_label_update(set,&member);
#endif
    return established;
}

bool hi3372_peer_iso_member_retire(uint32_t generation,uint16_t conn)
{
    unsigned irq=osal_irq_lock();
#ifdef HI3372_NATIVE_HOST_SDU
    if(paths.generation && !paths.retired) { osal_irq_restore(irq);return false; }
#endif
    if (!member_receipt.generation) {
        osal_irq_restore(irq);
#ifdef HI3372_NATIVE_INCOMING_CONTROL
        return false;
#else
        return true;
#endif
    }
    if (member_receipt.generation!=generation || member_receipt.conn!=conn) {
        osal_irq_restore(irq);
        return false;
    }
#ifndef HI3372_NATIVE_INCOMING_CONTROL
    uint8_t set=(uint8_t)member_receipt.set;
    uint8_t id=(uint8_t)member_receipt.id;
#endif
    uint16_t handle=(uint16_t)member_receipt.handle;
    osal_irq_restore(irq);
    for (unsigned elapsed=0; elapsed<MEMBER_WAIT_MS; elapsed+=POLL_MS) {
        irq=osal_irq_lock();
#ifdef HI3372_NATIVE_INCOMING_CONTROL
        const uint8_t *group=incoming_group();
        const uint8_t *row=incoming_row(group,handle);
        bool cleared=!group || (row && !row[1] && read16(row+4)==UINT16_MAX);
#else
        const uint8_t *row=member_row(set,id,handle);
        bool cleared=row && !row[1] && read16(row+4)==UINT16_MAX;
#endif
        bool terminal=member_receipt.down==1 || (!member_receipt.up && member_receipt.failed==1);
#ifdef HI3372_NATIVE_STANDARD_CREATE
        if(!member_receipt.up && !member_receipt.down && !member_receipt.failed && member_standard_rejected())
            terminal=true;
#endif
        if (terminal && cleared && !member_receipt.foreign) member_receipt.host_clear=1;
        bool retired=member_receipt.host_clear!=0;
#ifdef HI3372_NATIVE_INCOMING_CONTROL
        incoming.cleared=retired;
#endif
        osal_irq_restore(irq);
        if (retired) return true;
        osal_msleep(POLL_MS);
    }
    return false;
}
#endif
#endif

static bool iso_set(uint8_t set) { return set >= 8 && set <= 10; }

static bool group_matches(const uint8_t *node, uint8_t set, uint8_t member)
{
    /* gle_dm_iso_create_group_info writes the identity at 0..3 and the
     * first native member label at +16. Reserved origin=0 is local Host. */
    return node && node[0] == set && node[1] == GROUP_UNICAST && node[2] == 0 &&
           node[3] == 1 && node[16] == member;
}

uint8_t *__wrap_gle_dm_iso_create_group_info(uint8_t set, uint8_t count, uint8_t type, uint8_t origin)
{
    bool selected = iso_set(set) && count == 1 && type == GROUP_UNICAST && origin == 0;
    bool preexisting = selected && gle_dm_iso_get_group_info(set, type) != NULL;
    uint8_t *node = __real_gle_dm_iso_create_group_info(set, count, type, origin);
    if (selected) {
        bool published = !preexisting && group_matches(node, set, 0) &&
                         gle_dm_iso_get_group_info(set, type) == node;
        unsigned irq = osal_irq_lock();
        if (record.phase == GROUP_RESERVING && !record.creates) {
            record.creates = 1;
            record.host_set = set;
            record.host_member = node ? node[16] : UINT32_MAX;
            record.host_new = published;
        } else if (record.generation && record.wrong != UINT32_MAX) {
            ++record.wrong;
        }
        osal_irq_restore(irq);
    }
    return node;
}

void __wrap_gle_dm_iso_rmv_group_info(uint8_t set, uint8_t type)
{
    unsigned irq = osal_irq_lock();
#ifdef HI3372_NATIVE_MEDIA
    if(media_completions.generation && type==GROUP_UNICAST && set==media_completions.set &&
       record.phase!=GROUP_RETIRING) {
        media_credit_invalidated=true;
        credit_tail.conflict=1;
    }
#endif
    bool selected = (record.phase == GROUP_RETIRING || record.phase == GROUP_PROGRAMMING) &&
                    type == GROUP_UNICAST && set == record.set;
    osal_irq_restore(irq);
    bool existed = selected && group_matches(gle_dm_iso_get_group_info(set, type), set, 0);
    __real_gle_dm_iso_rmv_group_info(set, type);
    if (selected) {
        bool gone = existed && gle_dm_iso_get_group_info(set, type) == NULL;
        irq = osal_irq_lock();
        if ((record.phase == GROUP_RETIRING || record.phase == GROUP_PROGRAMMING) && !record.removes) {
            record.removes = 1;
            record.host_gone = gone;
        } else if (record.wrong != UINT32_MAX) {
            ++record.wrong;
        }
        osal_irq_restore(irq);
    }
}

static void wait_host(bool retiring)
{
    for (unsigned elapsed = 0; elapsed < RESERVE_WAIT_MS; elapsed += POLL_MS) {
        unsigned irq = osal_irq_lock();
        bool observed = (retiring ? record.removes : record.creates) || record.wrong;
        osal_irq_restore(irq);
        if (observed) return;
        osal_msleep(POLL_MS);
    }
}

bool hi3372_peer_iso_group_reserve(uint32_t generation, uint16_t conn)
{
    unsigned irq = osal_irq_lock();
    if (!generation || record.phase != GROUP_NEW) { osal_irq_restore(irq); return false; }
    record.magic = 0x47504350;
    record.version = 1;
    record.size = sizeof(record);
    record.generation = generation;
    record.conn = conn;
    record.phase = GROUP_RESERVING;
    record.init_rc = record.deinit_rc = UINT32_MAX;
    osal_irq_restore(irq);

    uint8_t set = UINT8_MAX, member = UINT8_MAX;
    uint32_t rc = sle_iso_init_group(GROUP_UNICAST, 1, &set, &member);
    if (!rc) wait_host(false);

    irq = osal_irq_lock();
    record.init_rc = rc;
    record.set = set;
    record.group = member;
    bool ok = !rc && iso_set(set) && member == 0 && record.host_new &&
              record.host_set == set && record.host_member == member && !record.wrong;
    record.phase = ok ? GROUP_READY : GROUP_FAULT;
    osal_irq_restore(irq);
    return ok;
}

bool hi3372_peer_iso_group_ids(uint32_t generation, uint16_t conn, uint8_t *set, uint8_t *group)
{
    if (!set || !group) return false;
    unsigned irq = osal_irq_lock();
    bool ready = record.phase == GROUP_READY && record.generation == generation &&
                 record.conn == conn && !record.wrong;
#ifdef HI3372_STOCK_PEER_SCHEDULE
    ready=ready && peer_schedule.set.success && peer_schedule.generation==generation &&
          record.set==PEER_SCHEDULE_GROUP;
#endif
    if (ready) {
        *set = (uint8_t)record.set;
        *group = (uint8_t)record.group;
    }
    osal_irq_restore(irq);
    return ready;
}

#ifdef HI3372_NATIVE_MEDIA
/* Late events remain conflicts in the live ledger. Only an independently
 * verified DOWN -> (enter -> return)* chain can permit fault removal. */
static bool lost_credit_settled_locked(uint32_t accepted,uint32_t initial)
{
    const typeof(media_completions) *r=&media_completions;
    const typeof(credit_tail) *t=&credit_tail;
    const credit_point *d=&t->down,*b=&t->before,*a=&t->after;
    uint32_t n=r->member_events, k=r->last_count;
    if(!accepted || !initial || !n || !k || k>initial || n>accepted || n>(UINT32_MAX-1)/2 ||
       r->generation!=record.generation || r->conn!=record.conn || r->set!=record.set ||
       r->slot!=record.group || r->member_handle!=paths.handle || r->group_handle!=paths.group_handle ||
       r->member_handle==r->group_handle || media_credit_invalidated ||
       t->generation!=r->generation || t->conn!=r->conn || t->set!=r->set || t->slot!=r->slot ||
       t->group_handle!=r->group_handle || t->member_handle!=r->member_handle ||
       t->conflict || t->saturated || t->down_count!=1 || t->down_reason!=member_receipt.last_reason ||
       t->ordinal!=n || t->raw_total!=accepted || t->last_count!=k ||
       r->malformed || r->missing || r->saturated || r->clamped || r->delta_error || r->irq || r->zero ||
       r->seen!=(uint64_t)n+r->foreign+r->group_only || r->returns!=n || r->raw_total!=accepted ||
       gle_tx_icb_data_num_get()!=initial)return false;
    /* Never hold a Host node across the SDK call. A nonzero pending count
     * could be refunded by node removal itself and would mask a missing event. */
    const uint8_t *g=gle_dm_iso_get_group_info(r->set,GROUP_UNICAST);
    if(!group_matches(g,r->set,r->slot) || read16(g+4)!=r->group_handle || g[6] ||
       g[17] || read16(g+18)!=r->member_handle || read16(g+20)!=UINT16_MAX)return false;
    if(!cleared_credit_point(d))return false;
    if(!r->conflict)
        return r->paired==n && r->applied==accepted && !r->last.after_pending &&
               r->last.flags==(CREDIT_BEFORE|CREDIT_AFTER|CREDIT_BALANCED) &&
               d->order==2*n+1 && d->returns==n && !d->pending && d->credit==initial;
    if(lost_tail.first_bad || lost_tail.checked!=r->conflict || r->conflict>n ||
       lost_tail.returned>accepted || lost_tail.returned>initial)return false;
    uint32_t prefix=n-r->conflict,late=lost_tail.returned;
    return r->paired==prefix && !r->last.flags && k<=late &&
           r->applied==accepted-late && d->order==2*prefix+1 && b->order==2*n && a->order==2*n+1 &&
           d->member_events==prefix && d->returns==prefix && d->raw_total==accepted-late &&
           b->member_events==n && b->returns==n-1 && b->raw_total==accepted &&
           a->member_events==n && a->returns==n && a->raw_total==accepted &&
           cleared_credit_point(b) && cleared_credit_point(a) &&
           d->pending==late && b->pending==k && !a->pending &&
           d->credit==initial-late && b->credit==initial-k && a->credit==initial;
}

#if defined(HI3372_RETIRE_HOST_DROP) || defined(HI3372_MEDIA_RESTART)
#ifndef HI3372_TRACE_TX_DISPATCH
#error "Local cancellation requires the two pinned Host dispatch callbacks"
#endif
/* demo_bmic_rx only. The pre-sign check pins the unconditional local free
 * on return from the OEM HCI consumer. Each frozen source PSN requires an
 * observed Host, HCI and completed A4 call. Only the existing fault gate
 * may account for one terminal PSN still outside A4 after DOWN. */
static bool tx_settled_locked(uint32_t accepted,uint32_t initial,bool terminal)
{
    const typeof(dispatch) *d=&dispatch;
    const typeof(handoff) *a=&handoff;
#ifdef HI3372_MEDIA_RESTART
    _Static_assert(sizeof(d->host)==sizeof(hi3372_local_tx_mask),"source/dispatch restart masks");
    if(accepted<restart_first.accepted || accepted-restart_first.accepted>TX_WINDOW_FRAMES ||
       (restart_first.accepted && initial!=restart_first.credit) ||
       (terminal && accepted-restart_first.accepted<2))return false;
#endif
    if(accepted<(terminal?2u:1u) || accepted>TX_PROBE_FRAMES || !initial || !dispatch_current() ||
       d->missed!=(uint32_t)terminal ||
       (terminal && (probe_invalid(d->first_psn) || d->down_at_return!=1 ||
        d->first_flags!=(ROUTE_GROUP|ROUTE_HANDLE|ROUTE_DOWN) ||
        d->first_state || d->first_pending || d->first_credit!=initial)) ||
       d->host_calls!=accepted || d->hci_calls!=accepted || d->irq || d->overflow ||
       d->malformed || d->foreign || d->duplicates || d->conflict ||
       a->generation!=d->generation || a->conn!=d->conn || a->set!=d->set || a->slot!=d->slot ||
       a->member!=d->member || a->group_handle!=d->group_handle ||
       a->seen!=accepted-(uint32_t)terminal || a->entered_count!=a->seen || a->returned_count!=a->seen ||
       a->first_error_rc || a->late_count || a->foreign || a->malformed || a->duplicates ||
       a->irq || a->overflow || a->conflict || !hi3372_local_fault_tx_matches_locked(&d->host))
        return false;
    uint32_t pos=terminal?probe_position(d->first_psn):TX_PROBE_WORDS*32u;
    uint32_t last=pos/32,bit=1u<<(pos%32),count=0;
    for(unsigned i=0;i<TX_PROBE_WORDS;++i) {
        uint32_t host=d->host[i], sent=a->entered[i], missing=i==last?bit:0;
#ifdef HI3372_MEDIA_RESTART
        if(i==TX_WINDOW_WORDS && count!=(restart_first.accepted?restart_first.accepted:accepted))
            return false;
        if((i==TX_WINDOW_WORDS-1 || i==TX_PROBE_WORDS-1) &&
           (host>>(TX_WINDOW_FRAMES%32)))return false;
#endif
        if(host!=d->hci[i] || host!=d->returned[i] || (host^sent)!=missing ||
           (sent&missing) || sent!=a->ok[i] || a->error[i] || a->late[i] ||
           (i>last && host) || (i==last && (host&~(bit|(bit-1u)))))return false;
        for(uint32_t word=host;word;word&=word-1)++count;
    }
    return count==accepted;
}
#ifdef HI3372_RETIRE_HOST_DROP
static bool terminal_host_cancel_locked(uint32_t accepted,uint32_t initial)
{
    return tx_settled_locked(accepted,initial,true);
}
#endif
#endif

/* This attempt belongs only to the original AS task, after both callbacks
 * for the loss. Missing evidence leaves every remaining owner quarantined. */
static bool lost_group_quiet_locked(uint32_t generation,uint16_t conn)
{
    uint32_t accepted,initial;
    if(osal_in_interrupt() || !paths.ready || paths.pending || paths.retired || paths.conflicts ||
       paths.generation!=generation || paths.conn!=conn ||
       !host_path[0].cancelled || !host_path[1].cancelled || paths.operations[2].submitted ||
       paths.operations[3].submitted || !path_identity_locked(generation,conn,true) ||
       member_receipt.last_state!=MEMBER_DOWN || member_receipt.host_clear ||
       controller.generation!=generation || controller.conn!=conn || controller.count!=1 ||
       !controller.set_done || controller.set_status || controller.group_handle!=paths.group_handle ||
       record.wrong || record.creates!=1 || !record.host_new || record.removes ||
       controller.remove_len || controller.remove_done || controller.remove_transport.calls ||
       controller.remove_ingress.events || controller.remove_result.events ||
       hi3372_control_authorized_locked(generation,conn) ||
       !hi3372_configure_fault_closed_locked(generation,conn) ||
       !hi3372_local_fault_quiet_locked(generation,conn,paths.handle,&accepted,&initial))return false;
#ifdef HI3372_RETIRE_HOST_DROP
    if(dispatch.missed) {
        if(!terminal_host_cancel_locked(accepted,initial))return false;
        /* Count actual A4 calls. Never manufacture an event or return credit here. */
        return lost_credit_settled_locked(handoff.entered_count,initial);
    }
#endif
#ifdef HI3372_MEDIA_RESTART
    if(restart_first.accepted && (accepted<=restart_first.accepted ||
       !tx_settled_locked(accepted,initial,false)))return false;
#endif
    return lost_credit_settled_locked(accepted,initial);
}

static bool lost_group_receipts(uint8_t set)
{
    const uint8_t request[]={0xa1,4,0x28,1,0,set}, reply[]={4,0x28,1,0,set};
    const native_transport_tx *tx=&controller.remove_transport;
    const native_command_result *in=&controller.remove_ingress,*out=&controller.remove_result;
    return record.removes==1 && tx->calls==1 && tx->returns==1 && !tx->first_rc &&
           tx->length==sizeof(request) && !memcmp(tx->wire,request,sizeof(request)) &&
           in->events==1 && in->present && in->reason==2 && in->length==sizeof(reply) &&
           out->events==1 && out->present && !out->reason && out->length==sizeof(reply) &&
           !memcmp(in->body,reply,sizeof(reply)) && !memcmp(out->body,reply,sizeof(reply));
}
#endif

bool hi3372_peer_iso_group_retire(uint32_t generation, uint16_t conn)
{
    unsigned irq = osal_irq_lock();
    bool programmed = record.phase == GROUP_PROGRAMMED;
    if ((record.phase != GROUP_READY && !programmed) || record.generation != generation || record.conn != conn) {
        osal_irq_restore(irq);
        return false;
    }
    bool outstanding=false;
#ifdef HI3372_NATIVE_HOST_SDU
    outstanding=paths.generation && !paths.retired;
#endif
#ifdef HI3372_NATIVE_OPEN_CONTROL
    outstanding=outstanding || (member_receipt.generation && !member_receipt.host_clear);
#endif
#ifdef HI3372_NATIVE_MEDIA
    const bool loss=outstanding && programmed && lost_group_quiet_locked(generation,conn);
    const uint32_t events=media_completions.member_events;
#ifdef HI3372_RETIRE_HOST_DROP
    const uint32_t misses=dispatch.missed,host_calls=dispatch.host_calls,first_credit=dispatch.first_credit;
#endif
    if(outstanding && !loss) { osal_irq_restore(irq);return false; }
#else
    if(outstanding) { osal_irq_restore(irq);return false; }
#endif
    uint8_t set = (uint8_t)record.set;
    record.phase = GROUP_RETIRING;
    osal_irq_restore(irq);

#ifdef HI3372_NATIVE_CONTROLLER_GROUP
    if (programmed) {
        uint32_t rc=sle_iso_remove_group(GROUP_UNICAST,set);
        irq=osal_irq_lock();
        controller.remove_rc=rc;
        for (unsigned elapsed=0; !rc && !(controller.remove_done && (controller.remove_status || record.removes)) &&
             elapsed<RESERVE_WAIT_MS; elapsed+=POLL_MS) {
            osal_irq_restore(irq);
            osal_msleep(POLL_MS);
            irq=osal_irq_lock();
        }
        bool retired=!rc && controller.remove_done && !controller.remove_status && record.host_gone && !record.wrong &&
                     !controller.conflict && controller.remove_len==1 && controller.remove_set==set;
#ifdef HI3372_NATIVE_MEDIA
        if(loss) {
            /* A completed 0x2804 does not prove both data paths retired.
             * Keep the old binding stopped. Neither outcome permits reuse. */
            bool unchanged=events==media_completions.member_events && !media_credit_invalidated &&
                           !credit_tail.conflict && !paths.conflicts && !member_receipt.foreign &&
                           member_receipt.up==1 && member_receipt.down==1;
#ifdef HI3372_RETIRE_HOST_DROP
            unchanged=unchanged && misses==dispatch.missed && host_calls==dispatch.host_calls &&
                      (!misses || terminal_host_cancel_locked(host_calls,first_credit));
#endif
            record.phase=retired && unchanged && lost_group_receipts(set)?GROUP_REMOVED_AFTER_LOSS:GROUP_FAULT;
            osal_irq_restore(irq);
            return false;
        }
#endif
        record.phase=retired?GROUP_RETIRED:GROUP_FAULT;
        osal_irq_restore(irq);
        return retired;
    }
#endif
    uint32_t rc = sle_iso_deinit_group(GROUP_UNICAST, set);
    if (!rc) wait_host(true);

    irq = osal_irq_lock();
    record.deinit_rc = rc;
    bool ok = !rc && record.host_gone && !record.wrong;
    record.phase = ok ? GROUP_RETIRED : GROUP_FAULT;
    osal_irq_restore(irq);
    return ok;
}
