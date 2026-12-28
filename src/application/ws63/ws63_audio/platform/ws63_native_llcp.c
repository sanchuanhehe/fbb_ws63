#include "ws63_native_llcp.h"
#ifdef WS63_AUDIO_VENDOR_FT2
#if !defined(WS63_AUDIO_QUERY_VENDOR_CONTEXT) || !defined(WS63_AUDIO_QUERY_NATIVE_OPEN)
#error "stock FT2 requires the complete stock T ingress"
#endif
#endif
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
#include "ws63_native_work.h"
#endif
#include "ws63_audio_placement.h"
#include "ws63_native_map.h"
#include "ws63_native_clock.h"
#include "ws63_controller_clock.h"
#include "audio_map_timeline.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <string.h>
#ifdef WS63_AUDIO_PCM_SESSION
#include "ws63_native_hci_rx.h"
#endif

#ifdef WS63_AUDIO_NATIVE_TEST
extern uint8_t ws63_test_em[];
#define EM_BASE ((uintptr_t)ws63_test_em)
#else
#define EM_BASE ((uintptr_t)0x49010000u)
_Static_assert(sizeof(void *)==4, "WS63 native ABI requires 32-bit pointers");
#endif

/* Pinned libbgtp / libbth_gle only. Descriptor offsets audited with relocation
 * records, not foreign SDK structs. This file is excluded from repair probes. */
extern const void *__real_evt_task_gle_acb_get_llcp_desc_tbl(uint16_t *count);
extern void native_evt_task_gle_acb_recv_llcp(void *,const uint8_t *,uint16_t);
extern void native_evt_task_gle_acb_recv_data_isr(void *,uint8_t);
extern int native_evt_task_gle_acb_destory(uint16_t);
extern void native_evt_task_gle_acb_env_deinit(void);
extern void native_evt_task_gle_acb_save_time_info(void *,const void *);
extern void *gle_device_link_get_by_rmt_addr(const uint8_t *);
extern void *evt_task_comm_env_get(uint16_t);
extern void *lm_comm_get_desc_env(uint16_t);
extern void lm_gle_acb_llcp_map_to_sed_map(const uint8_t *,uint8_t *);
extern uint32_t g_em_size;
extern uint16_t g_em_comm_sed_offset;
extern uint8_t em_get_sed_type(uint16_t);
extern uint8_t g_max_nb_active_link;
extern int evt_task_gle_acb_llcp_allowed_rx(void *,const void *);
extern void evt_task_gle_acb_send_mic_failure_terminate(uint16_t);
extern void evt_task_gle_acb_send_unknown_rsp(uint32_t,uint32_t,uint16_t);
extern void *fsm_msg_alloc(uint16_t);
extern void fsm_msg_buf_free(void *);
extern void fsm_send_msg(uint32_t,uint32_t,uint32_t,void *);
extern int fsm_send_basic_msg(uint32_t,uint32_t,uint32_t);
extern void ws63_native_iob_parent_retire(uint16_t acb,int complete);
extern void *lm_gle_acb_fsm_find_srv(void *lm,uint32_t id);
extern unsigned list_size(const void *);
extern int fsm_msg_save_to_tail_ext(void *,void *,uint32_t);
extern int fsm_msg_restore_to_head_ext(void *,uint32_t,uint32_t);

#ifdef WS63_AUDIO_VENDOR_B0_TX_LENGTH
extern void em_wr(const uint8_t *source,unsigned length,unsigned offset,unsigned capacity);

/* Only the pinned LLCP programmer calls this, with an owned queue message
 * and a newly reserved EM buffer. The original copy is synchronous. */
void ws63_vendor_b0_copy_to_em(uint8_t *source,unsigned length,unsigned offset,unsigned capacity)
{
    if(source && length==60 && capacity>=length && offset<=g_em_size && g_em_size-offset>=length &&
       source[0]==0xb0 && !source[1] && source[2]==57 && !source[3] && source[33]==1) {
        source[2]=56;
        em_wr(source,length,offset,capacity);
        source[2]=57;
    } else {
        em_wr(source,length,offset,capacity);
    }
}
#endif

#define LINKS 2u
#define SLOTS 4u
#define TOTAL (AUDIO_IOB_WIRE_MAX+3u)
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
#include "audio_iob_syncword.h"
#define TX_CAPACITY WS63_VENDOR_B0_BYTES
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
#include "audio_iob_airtime.h"
#include "audio_iob_budget.h"
#include "audio_ws63_profile.h"
#define DESCRIPTOR_COUNT 52u
#else
#define DESCRIPTOR_COUNT 51u
#endif
#else
#define TX_CAPACITY TOTAL
#define DESCRIPTOR_COUNT 50u
#endif
typedef struct {
    uint16_t op,length; uint8_t bytes[AUDIO_IOB_WIRE_MAX];
    ws63_llcp_delivery delivery;
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
    uint64_t b2_queued_us;
    uint32_t b2_queued_ref;
#endif
} ingress;
#ifdef WS63_AUDIO_QUERY_VENDOR_CONTEXT
#include "audio_iob_airtime.h"
#include "audio_iob_budget.h"
#include "audio_iob_syncword.h"
#include "audio_ws63_profile.h"
enum { VENDOR_PRECURSOR=0xb0, VENDOR_PROPOSAL=0xb2, VENDOR_PRECURSOR_BODY=56, VENDOR_PROPOSAL_BODY=33 };
_Static_assert((unsigned)AUDIO_IOB_WIRE_MAX>=VENDOR_PRECURSOR_BODY,"single-member vendor ingress fits the owned queue");
typedef struct {
    ws63_vendor_context_report report;
    uint64_t deadline_us;
#ifdef WS63_AUDIO_VENDOR_INSTALL
    uint64_t first_rx_us;
#endif
    uint16_t expected_ticks,expected_sdu;
    uint8_t precursor[VENDOR_PRECURSOR_BODY],proposal[VENDOR_PROPOSAL_BODY];
} vendor_context;
#endif
typedef struct {
    void *env,*host,*lm; uint32_t generation,last_generation;
    uint16_t acb; uint8_t role,active,closing,polling,dead,tx_pending,tx_acked;
    uint8_t peer[6],tx[TX_CAPACITY]; uint16_t tx_length;
    ws63_llcp_tx_token tx_token;
    ws63_llcp_delivery delivery;
    uint32_t serial,last_scope,last_procedure;
    uint8_t lease,delivery_valid;
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
    uint8_t vendor_b0_acked;
    uint32_t vendor_b2_reference,vendor_b2_end_tick;
#endif
    audio_result fault; unsigned head,used;
    ingress rx[SLOTS]; ws63_llcp_callback callback; void *user; long owner;
#ifdef WS63_AUDIO_QUERY_VENDOR_CONTEXT
    vendor_context vendor;
#endif
    audio_radio_reference reference;
    uint8_t reference_invalid;
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE
    audio_radio_task_sample controller_clock;
    uint32_t clock_sequence,clock_seen,clock_stored,clock_invalid;
    uint8_t clock_valid,clock_reason;
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
    uint8_t clock_retained;
#endif
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
    ws63_controller_pair_reject clock_rejected;
#endif
#endif
    uintptr_t map_token;
    ws63_native_map_snapshot map;
    ws63_map_ack_path map_ack_path;
    ws63_map_tx_cursor map_tx_refresh;
    audio_map_timeline timeline;
    ws63_native_map_snapshot recent[AUDIO_MAP_HISTORY];
    uint8_t recent_count;
    uint8_t initial_map[10];
    /* Pure conversion only. Never reuse an event selection, time, or revision. */
    struct { uint8_t wire[10],sed[10],valid; } event_map_conversion;
    ws63_open_map_status open_map;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    ws63_open_map_status update_map; /* never overwrites initial OPEN evidence */
#endif
    ws63_initial_map_status initial_refresh;
    uint64_t map_check_us;
    audio_result map_reference_result,map_record_result;
    uint8_t map_check_valid,map_phase;
    ws63_parent_live_failure first_controller_failure;
} binding;
static binding links[LINKS];
#ifdef WS63_AUDIO_QUERY_VENDOR_CONTEXT
static ws63_vendor_context_report vendor_retired[LINKS];
#endif
/* Independent AP1 reader. The single IRQ-excluded writer uses a monotonic
 * publication sequence. Entries survive close until overwritten or reboot. */
static ws63_map_rx_history parent_map_rx_journal[LINKS];
static ws63_acb_rx_batches parent_acb_rx_batches[LINKS];
_Static_assert(sizeof(ws63_map_rx_record)==32 && sizeof(ws63_map_rx_history)==260,"AP1 map RX evidence layout");
_Static_assert(sizeof(ws63_acb_rx_batches)==60,"AP1 ACB RX batch evidence layout");
#ifdef WS63_AUDIO_NATIVE_TEST
const ws63_map_rx_history *ws63_test_map_rx_history(unsigned slot)
{ return slot<LINKS?&parent_map_rx_journal[slot]:NULL; }
const ws63_acb_rx_batches *ws63_test_acb_rx_batches(unsigned slot)
{ return slot<LINKS?&parent_acb_rx_batches[slot]:NULL; }
#endif
/* Controller action scope owns scalars only; never an on-stack pointer. */
static struct { uint32_t depth,generation;uint16_t acb;long task;uint8_t compared,forced; } initial_scope;
static ws63_llcp_stats stats;
static uint8_t descriptors[DESCRIPTOR_COUNT][6];
static unsigned tables_ready,polling;
static uint32_t highest_generation;
static uint16_t u16(const uint8_t *p) { return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
static uint32_t u32(const uint8_t *p)
{ return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
static int iso(uint16_t op) { return op>=0x22 && op<=0x26; }
#ifdef WS63_AUDIO_QUERY_NATIVE_OPEN
static ws63_open_rx_trace open_rx;
static ws63_feature_rx_trace feature_rx;
static ws63_vendor_open_rx_trace vendor_open_rx;

static void feature_rx_note(const binding *b,const void *env,uint16_t acb,
    uint16_t opcode,const uint8_t *packet,uint16_t length)
{
    if(length!=WS63_FEATURE_BYTES+3 || packet[2]!=WS63_FEATURE_BYTES ||
       acb>=g_max_nb_active_link || evt_task_comm_env_get(acb)!=env)return;
    const uint8_t *lm=lm_comm_get_desc_env(acb);
    const uint8_t role=((const uint8_t *)env)[46];
    if(!lm || role>1 || lm[52]!=role || (b && (b->env!=env || b->lm!=lm || b->dead || b->closing)))return;
    if(feature_rx.count==WS63_FEATURE_RX_RECORDS) {
        if(feature_rx.overflow!=UINT32_MAX)++feature_rx.overflow;
        return;
    }
    ws63_feature_rx_record *record=&feature_rx.entry[feature_rx.count++];
    record->generation=b?b->generation:0;
    record->acb=acb;record->opcode=opcode;record->role=role;record->peer_type=lm[68];
    memcpy(record->peer,lm+69,sizeof(record->peer));
    memcpy(record->features,packet+3,sizeof(record->features));
}

audio_result ws63_native_llcp_feature_rx_trace(ws63_feature_rx_trace *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();*out=feature_rx;osal_irq_restore(k);
    return AUDIO_OK;
}

static void vendor_open_rx_note(const binding *b,const void *env,uint16_t acb,
    uint16_t opcode,const uint8_t *packet,uint16_t length)
{
    uint16_t related=opcode;
    if((opcode==3 && length==6) || (opcode==0x0c && length==5))related=u16(packet+3);
    if(related!=0xb0 && related!=0xb1 && related!=0xb2 && related!=0xb4)return;
    int wide_envelope=opcode==0xb0 || opcode==0xb1;
    int declared=wide_envelope ? length>=4 && u16(packet+2)==length-4 : packet[2]==length-3;
    const uint32_t offset=(uint32_t)g_em_comm_sed_offset+196u*acb;
    const uint8_t *lm=b?b->lm:NULL;
    /* Same bound parent and SED as the protocol owner. This observer leaves
     * MIC, length policy, and the PDU's disposition to the original path. */
    if(length>WS63_VENDOR_OPEN_RX_MAX || !declared ||
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
       (opcode==0xb1 && length>64 && ((uintptr_t)packet<EM_BASE || (uintptr_t)packet-EM_BASE>g_em_size ||
        g_em_size-((uintptr_t)packet-EM_BASE)<length)) ||
#endif
       !lm || b->env!=env || b->dead || b->closing || b->fault ||
       acb>=g_max_nb_active_link || evt_task_comm_env_get(acb)!=env ||
       lm_comm_get_desc_env(acb)!=lm || em_get_sed_type(acb)!=7 ||
       lm[52]!=b->role || ((const uint8_t *)env)[46]!=b->role || memcmp(lm+69,b->peer,6) ||
       (offset&1u) || offset>g_em_size || g_em_size-offset<196u ||
       (((const volatile uint16_t *)(EM_BASE+offset))[2]&0x0f00u)!=0x0f00u) {
        if(vendor_open_rx.ignored!=UINT32_MAX)++vendor_open_rx.ignored;
        return;
    }
    if(vendor_open_rx.count==WS63_VENDOR_OPEN_RX_RECORDS) {
        if(vendor_open_rx.overflow!=UINT32_MAX)++vendor_open_rx.overflow;
        return;
    }
    ws63_vendor_open_rx_record *row=&vendor_open_rx.entry[vendor_open_rx.count++];
    row->generation=b->generation;row->reference=b->reference.sequence;row->acb=acb;
    row->opcode=opcode;row->related=related;row->length=length;row->protection=0x0f00u;
    row->role=b->role;row->peer_type=lm[68];memcpy(row->peer,b->peer,sizeof(row->peer));
    memcpy(row->packet,packet,length);
}

audio_result ws63_native_llcp_vendor_open_rx_trace(ws63_vendor_open_rx_trace *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();*out=vendor_open_rx;osal_irq_restore(k);
    return AUDIO_OK;
}

static void open_rx_note(const binding *b,uint16_t acb,uint16_t opcode,uint16_t length,
    uint8_t declared,uint8_t expected,uint8_t decision)
{
    if(!iso(opcode) && opcode!=0xb2 && opcode!=0xb4)return;
    if(open_rx.count==WS63_OPEN_RX_HEADERS) {
        if(open_rx.overflow!=UINT32_MAX)++open_rx.overflow;
        return;
    }
    open_rx.entry[open_rx.count++]=(ws63_open_rx_header){
        b?b->generation:0,acb,opcode,length,declared,expected,decision};
}

audio_result ws63_native_llcp_open_rx_trace(ws63_open_rx_trace *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();*out=open_rx;osal_irq_restore(k);
    return AUDIO_OK;
}
#define NOTE_OPEN_RX(expected,decision) open_rx_note(b,acb,op,length,p[2],(expected),(decision))
#else
#define NOTE_OPEN_RX(expected,decision) ((void)0)
#endif
static binding *find(uint16_t acb)
{ for(unsigned n=0;n<LINKS;n++) if(links[n].active && links[n].acb==acb) return &links[n]; return NULL; }
static void open_count(ws63_open_map_status *s,uint32_t *value)
{ if(*value!=UINT32_MAX)++*value;else s->saturated=1; }
static int sender_role(uint16_t op,uint8_t role)
{ return op==3 || op==0x0c || ((op==0x24 || op==0x25)?role==1:role==0); }
static int live(binding *b)
{
    /* Host identity is checked only from its owning task. Destructor hook
     * invalidates env BEFORE native free, including global reset/deinit. */
    if(b->dead || evt_task_comm_env_get(b->acb)!=b->env ||
       lm_comm_get_desc_env(b->acb)!=b->lm || em_get_sed_type(b->acb)!=7) return 0;
    const uint8_t *host=gle_device_link_get_by_rmt_addr(b->peer);
    return host==b->host && host[1]==0 && u16(host+18)==b->acb && ((uint8_t *)b->env)[46]==b->role;
}
static void clear_ingress(binding *b)
{ stats.queued=(uint16_t)(stats.queued-b->used);b->used=0;b->head=0; }

#if defined(WS63_AUDIO_QUERY_VENDOR_CONTEXT) || defined(WS63_AUDIO_VENDOR_B0_PROBE)
extern int encrypt_is_rx_mic_en(uint8_t acb);
static int vendor_protected(const binding *b)
{
    const uint32_t offset=(uint32_t)g_em_comm_sed_offset+196u*b->acb;
    return !(offset&1u) && offset<=g_em_size && g_em_size-offset>=196u &&
        (((const volatile uint16_t *)(EM_BASE+offset))[2]&0x0f00u)==0x0f00u &&
        encrypt_is_rx_mic_en((uint8_t)b->acb)==1;
}
#endif

#ifdef WS63_AUDIO_QUERY_VENDOR_CONTEXT
static int vendor_rx_parent(const binding *b,const void *env,uint16_t acb)
{
    return !b->closing && !b->dead && !b->fault && b->env==env &&
        evt_task_comm_env_get(acb)==env && lm_comm_get_desc_env(acb)==b->lm &&
        em_get_sed_type(acb)==7 && ((const uint8_t *)env)[46]==1 &&
        ((const uint8_t *)b->lm)[52]==1 && !memcmp((const uint8_t *)b->lm+69,b->peer,6);
}

#ifdef WS63_AUDIO_QUERY_NATIVE_OPEN
/* One scalar ledger per binding slot. All writes occur under the existing
 * IRQ exclusion. Freeze on retirement and invalidate on slot reuse. */
static ws63_vendor_map_rx vendor_maps[LINKS];

static ws63_vendor_map_rx *vendor_map_entry(const binding *b,const void *env,
    const uint8_t *p,uint16_t length,uint16_t op)
{
    if(!b || b->role!=1)return NULL;
    ws63_vendor_map_rx *m=&vendor_maps[b-links];
    if(m->retired)return NULL;
    /* Each subcounter advances at most once per entry. Stop the whole
     * ledger together on overflow so the recorded prefix still balances. */
    if(m->entries==UINT16_MAX){m->overflow=1;return NULL;}
    ++m->entries;
    if(!p || length<3){++m->short_rx;return NULL;}
    if(m->generation!=b->generation || m->acb!=b->acb || b->acb>=g_max_nb_active_link ||
       !vendor_rx_parent(b,env,b->acb)) {++m->stale;return NULL;}
    uintptr_t a=(uintptr_t)p;
    if(a<EM_BASE || a-EM_BASE>g_em_size || g_em_size-(a-EM_BASE)<length) {
        ++m->outside;return NULL;
    }
    if(!vendor_protected(b)){++m->unprotected;return NULL;}
#ifdef WS63_AUDIO_VENDOR_B2_MAP
    /* Close the one-OPEN experiment at ingress, even before the Host has
     * drained a replacement. Never acknowledge or consume an update here. */
    if(op==0x0209)m->group_updates|=1u;
    if(op==0xb4)m->group_updates|=2u;
    if(b->vendor.report.proposal && op==VENDOR_PRECURSOR)m->group_updates|=4u;
    if(b->vendor.report.proposal && op==VENDOR_PROPOSAL)m->group_updates|=8u;
#endif
    ++m->protected_rx;
    if(b->vendor.report.generation==m->generation)++m->armed;
    if(b->vendor.report.proposal)++m->after_b2;
    if(op==WS63_MAP_IND) {
        if(!m->op13++)m->ref13=b->reference.sequence;
        if(length!=WS63_MAP_IND_BYTES || p[2]!=WS63_MAP_IND_BYTES-3)++m->bad13;
    } else if(op==0x0209) {
        if(!m->op209++){m->ref209=b->reference.sequence;m->len209=length;m->decl209=p[2];}
        /* Pinned bmic 0x81b8/0x54280 and 0x34b98. Compare both independently,
         * without deciding acceptance or interpreting member or payload fields. */
        if(length!=35)++m->not35;
        if(p[2]!=32)++m->not32;
    } else if(op==3 || op==0x0c) {
        if(length!=(op==3?6:5) || p[2]!=length-3)++m->bad_reply;
        else {
            uint16_t related=u16(p+3);
            if(related==WS63_MAP_IND) {
                if(op==3)++m->r03_13;else ++m->r0c_13;
            } else if(related==0x0209) {
                if(op==3)++m->r03_209;else ++m->r0c_209;
            } else if(related==0x0203) {
                if(op==3)++m->r03_203;else ++m->r0c_203;
            }
        }
    }
    return m;
}

audio_result ws63_native_llcp_vendor_map_rx(uint16_t acb,uint32_t generation,ws63_vendor_map_rx *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out || !generation)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_STALE;
    for(unsigned i=0;i<LINKS;i++) {
        const ws63_vendor_map_rx *m=&vendor_maps[i];
        if(m->acb==acb && m->generation==generation) {
            if(!m->retired)r=AUDIO_E_BUSY;
            else {*out=*m;r=AUDIO_OK;}
            break;
        }
    }
    osal_irq_restore(k);return r;
}
#endif

audio_result ws63_native_llcp_vendor_arm(uint16_t acb,uint32_t generation,uint8_t group,uint8_t label,
    uint32_t interval_us,uint16_t sdu_bytes)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    if(group>=32 || label>=240 || interval_us!=10000 || sdu_bytes!=320)return AUDIO_E_UNSUPPORTED;
    unsigned key=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_OK;
    if(!b || b->closing || b->fault || b->role!=1)r=AUDIO_E_STATE;
    else if(b->owner!=osal_get_current_tid() || b->polling)r=AUDIO_E_CONTEXT;
    else if(b->generation!=generation)r=AUDIO_E_STALE;
    else if(b->vendor.report.generation)r=AUDIO_E_BUSY;
    else if(!live(b) || !vendor_protected(b))r=AUDIO_E_SECURITY;
    else {
        uint64_t now=uapi_tcxo_get_us();
        if(!now || now>UINT64_MAX-2000000u)r=AUDIO_E_DATA;
        else {
            b->vendor.report=(ws63_vendor_context_report){.generation=generation,.acb=acb,.group=group,.label=label};
            b->vendor.deadline_us=now+2000000u;
            b->vendor.expected_ticks=(uint16_t)(interval_us/AUDIO_RADIO_TICK_US);
            b->vendor.expected_sdu=sdu_bytes;
        }
    }
    osal_irq_restore(key);return r;
}

static void vendor_retire(binding *b)
{
#ifdef WS63_AUDIO_QUERY_NATIVE_OPEN
    vendor_maps[b-links].retired=1;
#endif
    if(!b->vendor.report.generation)return;
    b->vendor.report.retired=1;
    vendor_retired[b-links]=b->vendor.report;
    memset(&b->vendor,0,sizeof(b->vendor));
}

audio_result ws63_native_llcp_vendor_context(uint16_t acb,uint32_t generation,ws63_vendor_context_report *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out || !generation)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_E_STALE;
    if(b && b->generation==generation && b->vendor.report.generation==generation) {
        if(b->owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
        else {*out=b->vendor.report;r=AUDIO_OK;}
    } else for(unsigned n=0;n<LINKS;++n) {
        if(vendor_retired[n].acb==acb && vendor_retired[n].generation==generation) {
            *out=vendor_retired[n];r=AUDIO_OK;break;
        }
    }
    osal_irq_restore(key);return r;
}

static void vendor_reject(vendor_context *context,audio_result result)
{
    if(context->report.rejected!=UINT16_MAX)++context->report.rejected;
    context->report.last_error=result;
}

/* The only linked caller of this LLCP entry is the original frame path
 * after its RXPD error test. The copied packet must still be wholly in EM. */
/* The return value requests a task wake, never an acknowledgement. */
static __attribute__((noinline)) int vendor_enqueue(binding *b,uint16_t op,const uint8_t *p,uint16_t length)
{
    const unsigned header=op==VENDOR_PRECURSOR?4u:3u;
    const unsigned body=op==VENDOR_PRECURSOR?VENDOR_PRECURSOR_BODY:VENDOR_PROPOSAL_BODY;
    const uintptr_t address=(uintptr_t)p;
    if(!vendor_protected(b) || address<EM_BASE || address-EM_BASE>g_em_size ||
       g_em_size-(address-EM_BASE)<length) {vendor_reject(&b->vendor,AUDIO_E_SECURITY);return 0;}
    if(length!=header+body || (header==4?u16(p+2):p[2])!=body) {
        vendor_reject(&b->vendor,AUDIO_E_DATA);return 0;
    }
    if(b->used==SLOTS){vendor_reject(&b->vendor,AUDIO_E_QUEUE_FULL);return 0;}
#ifdef WS63_AUDIO_VENDOR_INSTALL
    if(op==VENDOR_PRECURSOR && !b->vendor.first_rx_us) {
        b->vendor.first_rx_us=uapi_tcxo_get_us();
        if(!b->vendor.first_rx_us){vendor_reject(&b->vendor,AUDIO_E_DATA);return 0;}
    }
#endif
    ingress *q=&b->rx[(b->head+b->used)%SLOTS];
    q->op=op;q->length=(uint16_t)body;
    q->delivery=(ws63_llcp_delivery){.token={.generation=b->generation},.opcode=op};
    memcpy(q->bytes,p+header,body);
    ++b->used;++stats.queued;
    if(stats.queued>stats.high_water)stats.high_water=stats.queued;
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
    /* B0 can still be in this FIFO. Ordering, live security and full
     * admission remain with the Host. A missing timestamp costs no PDU. */
    const ws63_vendor_context_report *r=&b->vendor.report;
    if(op==VENDOR_PROPOSAL && !r->proposal &&
       q->bytes[0]==r->group && q->bytes[1]==r->label && q->bytes[2]==0) {
        q->b2_queued_us=uapi_tcxo_get_us();
        q->b2_queued_ref=b->reference.sequence;
        return 1;
    }
#endif
    return 0;
}

#ifdef WS63_AUDIO_VENDOR_FT2
/* Only the fixed symmetric stock T experiment. Neither B0 nor B2 selects MCS.
 * The local catalog and independently checked G configuration must pin MCS6. */
_Static_assert(AUDIO_WS63_FRAME==1 && AUDIO_WS63_BANDWIDTH==1 && AUDIO_WS63_PILOT==WS63_AUDIO_VENDOR_FT2_PILOT &&
    AUDIO_WS63_MIC_BYTES==4 && AUDIO_WS63_PCM_BYTES==320 && AUDIO_WS63_PCM_PDU_BYTES==327 &&
    AUDIO_WS63_PCM_PERIOD_US==10000 && AUDIO_WS63_GAP_US==125 && AUDIO_WS63_T_ADVANCE_TICKS==4,
    "stock FT2 requires the protected 2 MHz 320 B/10 ms service profile");
enum { VENDOR_SLOT_TICKS=AUDIO_WS63_FT2_SLOT_TICKS,
       VENDOR_B0_PHY=AUDIO_WS63_PILOT==0?0x05:0xa5 };
#else
enum { VENDOR_SLOT_TICKS=13 };
#endif

/* p starts four bytes after the B0 opcode. Both directions share packed
 * bytes, so masks must precede validation. Offsets are for the pinned bmic
 * image's single-member layout. */
static audio_result vendor_precursor_radio(const uint8_t *p,uint16_t ticks,ws63_vendor_radio_report *out)
{
    const uint32_t pid=u32(p+5)&0xffffffu;
    const uint32_t reverse_pid=u32(p+8)&0xffffffu;
    const uint32_t periods[2]={u32(p+11)&0xfffffu,(u32(p+13)>>4)&0xfffffu};
    /* Stock bmic copies these two seed words plus independent CRC selectors
     * into its group. Only CRC24 with a common stock seed is verified here.
     * Preserve the full seed; the pinned CRC24 initializer uses its low 24. */
    const uint32_t crc_g=u32(p+19),crc_t=u32(p+23);
    const uint8_t crc_selectors=p[27]&3u; /* complete B0 byte 31 bits 1:0 */
    const uint8_t frames=p[44],phy=p[45]; /* full B0 bytes 48 and 49 */
    const uint8_t bandwidth=phy&3u;
    const uint16_t pdus[2]={(u16(p+49)>>2)&0x1fffu,(u32(p+50)>>7)&0x1fffu};
    const uint16_t slots[2]={(u16(p+52)>>4)&0x1ffu,u16(p+54)&0x1ffu};
    const uint32_t group_us=(uint32_t)ticks*AUDIO_RADIO_TICK_US;
#ifdef WS63_AUDIO_VENDOR_FT2
    /* Check both directions before unpacking. Native pilot aliases are not
     * interchangeable. Keep actual slot widths for budget/refusal evidence. */
    if(frames!=0x11 || phy!=VENDOR_B0_PHY)return AUDIO_E_UNSUPPORTED;
#else
    /* Only symmetric GFSK with the stock pilot selector. Keep the historical
     * 1 MHz control exact. For the 2 MHz control the peer supplies both exact
     * offsets and the existing airtime model checks their minimums. */
    if(frames || bandwidth>1 || ((phy>>2)&3u)!=bandwidth || (phy>>4)!=15u)
        return AUDIO_E_UNSUPPORTED;
#endif
    if(!pid || pid!=reverse_pid || periods[0]!=group_us || periods[1]!=group_us ||
       pdus[0]!=327 || pdus[1]!=327 || !slots[0] || !slots[1] ||
       (!bandwidth && (slots[0]!=24 || slots[1]!=24)))return AUDIO_E_UNSUPPORTED;
    if(crc_selectors || crc_g!=crc_t)return AUDIO_E_UNSUPPORTED;
    *out=(ws63_vendor_radio_report){.shared_pid=pid,.period_us={periods[0],periods[1]},
        .crc_raw={crc_g,crc_t},.crc_initial=crc_g&0xffffffu,.crc_type=0,
        .pdu_bytes={pdus[0],pdus[1]},.slot_ticks={slots[0],slots[1]},
        .frame=(uint8_t)(frames&15u),.bandwidth=bandwidth,.pilot=(uint8_t)(phy>>4&3u)};
    return AUDIO_OK;
}

/* Host task owns admission. Preserve the unconsumed bytes. Return true once
 * when the first complete pair can be compared to the live WS63 parent. */
static int vendor_apply(binding *b,const ingress *q)
{
    vendor_context *c=&b->vendor;ws63_vendor_context_report *r=&c->report;
    const uint8_t *p=q->bytes;
    uint64_t now=uapi_tcxo_get_us();
    if(!r->generation || q->delivery.token.generation!=r->generation)return 0;
    if(!vendor_protected(b)){vendor_reject(c,AUDIO_E_SECURITY);return 0;}
    if(!now || now>=c->deadline_us){vendor_reject(c,AUDIO_E_TIMEOUT);return 0;}
    if(p[0]!=r->group || p[1]!=r->label){vendor_reject(c,AUDIO_E_STALE);return 0;}
    if(q->op==VENDOR_PRECURSOR) {
        /* bmic B0 (0x55482..0x554b0): two 13-bit SDUs, then the
         * first PDU at bit 2 of p[49]. Preserve the T SDU high bits. */
        uint32_t sdus=u32(p+46);
        uint16_t ticks=u16(p+2),g=(uint16_t)(sdus&0x1fffu);
        uint16_t t=(uint16_t)((sdus>>13)&0x1fffu);
        if(p[29]!=1 || ticks!=c->expected_ticks || g!=c->expected_sdu || t!=c->expected_sdu) {
            vendor_reject(c,AUDIO_E_UNSUPPORTED);return 0;
        }
        if(r->precursor) {
            if(memcmp(c->precursor,p,sizeof(c->precursor)))vendor_reject(c,AUDIO_E_BUSY);
            else if(r->duplicates!=UINT16_MAX)++r->duplicates;
            return 0;
        }
        audio_result checked=vendor_precursor_radio(p,ticks,&r->radio);
        if(checked!=AUDIO_OK){vendor_reject(c,checked);return 0;}
        memcpy(c->precursor,p,sizeof(c->precursor));
        r->group_ticks=ticks;r->sdu_g=g;r->sdu_t=t;r->precursor=1;
    } else {
        uint32_t instant=u32(p+3);
        if(!r->precursor){vendor_reject(c,AUDIO_E_STATE);return 0;}
        if(p[2] || instant>AUDIO_RADIO_MASK || (p[7]&7u)) {vendor_reject(c,AUDIO_E_UNSUPPORTED);return 0;}
        if(r->proposal) {
            if(memcmp(c->proposal,p,sizeof(c->proposal)))vendor_reject(c,AUDIO_E_BUSY);
            else if(r->duplicates!=UINT16_MAX)++r->duplicates;
            return 0;
        }
        const uint8_t *map=p+8;
        if((map[0]&1u) || (map[2]&0x40u) || (map[9]&0xc0u) ||
           !(u32(map)|u32(map+4)|u16(map+8))) {vendor_reject(c,AUDIO_E_DATA);return 0;}
        memcpy(c->proposal,p,sizeof(c->proposal));
        memcpy(r->radio.peer_map,map,sizeof(r->radio.peer_map));
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
        r->b2_queued_us=q->b2_queued_us;r->b2_queued_ref=q->b2_queued_ref;
        r->b2_taken_us=now;r->b2_taken_ref=b->reference.sequence;
#endif
        r->instant=instant;r->member=p[2];r->proposal=1;
        return 1;
    }
    return 0;
}

/* Conditional comparison against the selected secure PCM profile. B0's
 * live PHY/CRC programming and B2's final clock adjustment still need board
 * evidence. No projection here can authorize installation or a reply. */
static audio_result vendor_radio_measure(const ws63_vendor_context_report *r,ws63_vendor_radio_report *radio)
{
    radio->stage=WS63_VENDOR_RADIO_PROFILE;
    audio_result checked=audio_iob_syncword_validate(radio->shared_pid,radio->frame);
    if(checked!=AUDIO_OK)return checked;
    audio_iob_slot_request slots={.group_ticks=r->group_ticks,.events=1};
    for(unsigned i=0;i<2;i++) {
        const audio_iob_direction direction={.frame=radio->frame,.bandwidth=radio->bandwidth,
            .pilot=radio->pilot,.crc_type=radio->crc_type,.crc_initial=radio->crc_initial,.feedback=i?7:26,
            .pdu_max=radio->pdu_bytes[i],.storage_bytes=(uint16_t)(radio->pdu_bytes[i]+4u)};
        audio_iob_slot_direction *slot=&slots.direction[i];
#ifdef WS63_AUDIO_VENDOR_FT2
        checked=audio_ws63_radio_airtime(NULL,&direction,&slot->frame_us);
#else
        checked=audio_iob_gfsk_airtime(NULL,&direction,&slot->frame_us);
#endif
        if(checked!=AUDIO_OK)return checked;
        slot->gap_us=AUDIO_WS63_GAP_US;
        slot->offset_ticks=radio->slot_ticks[i];
        slot->new_cap=slot->required_new=1;
    }
    audio_iob_slot_budget geometry;
    checked=audio_iob_slots_measure(&slots,&geometry);
    if(checked!=AUDIO_OK)return checked;

    radio->stage=WS63_VENDOR_RADIO_PARENT;
    ws63_iob_parent parent;
    checked=ws63_native_llcp_parent(r->acb,r->generation,&parent);
    if(checked!=AUDIO_OK)return checked;
    if(parent.protection!=0xf00u || parent.reference.role!=1)return AUDIO_E_SECURITY;
    if(parent.map_pending)return AUDIO_E_BUSY;
    if(parent.reference.interval_ticks>UINT16_MAX)return AUDIO_E_DATA;

    radio->stage=WS63_VENDOR_RADIO_PROJECT;
    radio->reference_sequence=parent.reference.sequence;
    audio_radio_instant projected;
    checked=audio_radio_project(&parent.reference,r->generation,uapi_tcxo_get_us(),r->instant,0,&projected);
    if(checked!=AUDIO_OK)return checked;
    const uint16_t advance=AUDIO_WS63_T_ADVANCE_TICKS;
    radio->local_begin=(projected.coarse-advance)&AUDIO_RADIO_MASK;
    uint32_t delta=(r->instant-parent.reference.remote_tick)&AUDIO_RADIO_MASK;
    radio->phase_us=(delta%parent.reference.interval_ticks)*AUDIO_RADIO_TICK_US;

    radio->stage=WS63_VENDOR_RADIO_WINDOW;
    const uint32_t busy=parent.duration_88_ticks>parent.duration_92_ticks?
        parent.duration_88_ticks:parent.duration_92_ticks;
    const audio_iob_parent_window window={.group_ticks=r->group_ticks,
        .parent_ticks=(uint16_t)parent.reference.interval_ticks,.parent_busy_ticks=(uint16_t)busy,
        .advance_ticks=advance,.phase_us=radio->phase_us,.occupied_us=geometry.occupied_us,
        .before_us=AUDIO_WS63_GUARD_BEFORE_US,.after_us=AUDIO_WS63_GUARD_AFTER_US};
    audio_iob_parent_budget budget;
    checked=audio_iob_parent_measure(&window,&budget);
    if(checked!=AUDIO_OK)return checked;
    radio->reservation_ticks=budget.reservation_ticks;

    radio->stage=WS63_VENDOR_RADIO_MAP;
    ws63_first_map first;
    const audio_radio_instant begin={(radio->local_begin-1u)&AUDIO_RADIO_MASK,projected.fine_us};
    checked=ws63_native_llcp_first_map(r->acb,r->generation,begin,
        ((uint32_t)budget.reservation_ticks+2u)*AUDIO_RADIO_TICK_US,&first);
    if(checked!=AUDIO_OK)return checked;
    if(first.reference_sequence!=parent.reference.sequence)return AUDIO_E_STALE;
    radio->map_revision=first.revision;
    radio->map_instant=first.instant;
    memcpy(radio->parent_sed_map,first.sed_map,sizeof(radio->parent_sed_map));
    uint8_t peer_sed[10]={0};
    unsigned key=osal_irq_lock();
    lm_gle_acb_llcp_map_to_sed_map(radio->peer_map,peer_sed);
    osal_irq_restore(key);
    if(memcmp(peer_sed,first.sed_map,sizeof(peer_sed)))return AUDIO_E_DATA;
    radio->stage=WS63_VENDOR_RADIO_MATCH;
    return AUDIO_OK;
}

#ifdef WS63_AUDIO_VENDOR_FT2
static int vendor_layout(const vendor_context *c);
#endif
static __attribute__((noinline)) void vendor_radio_compare(uint16_t acb,uint32_t generation)
{
    ws63_vendor_context_report snapshot;
    if(ws63_native_llcp_vendor_context(acb,generation,&snapshot)!=AUDIO_OK ||
       snapshot.retired || !snapshot.proposal)return;
    snapshot.radio.result=vendor_radio_measure(&snapshot,&snapshot.radio);
    unsigned k=osal_irq_lock();
    binding *b=find(acb);
    if(b && b->generation==generation && !b->closing && b->vendor.report.proposal &&
       b->vendor.report.instant==snapshot.instant && live(b) && vendor_protected(b)) {
#ifdef WS63_AUDIO_VENDOR_FT2
        /* Preserve an earlier parent, geometry or map error. Report structural
         * and unbound candidates separately through the retired radio record. */
        if(snapshot.radio.result==AUDIO_OK) {
            if(!vendor_layout(&b->vendor)) {
                snapshot.radio.stage=WS63_VENDOR_RADIO_FT2_LAYOUT;
                snapshot.radio.result=AUDIO_E_UNSUPPORTED;
            }
#ifndef WS63_AUDIO_VENDOR_FT2_GAP_US
            else {
                snapshot.radio.stage=WS63_VENDOR_RADIO_FT2_UNBOUND;
                snapshot.radio.result=AUDIO_E_UNSUPPORTED;
            }
#endif
        }
#endif
        b->vendor.report.radio=snapshot.radio;
    }
    osal_irq_restore(k);
}
#ifdef WS63_AUDIO_VENDOR_INSTALL
/* Only the pinned single-member 2 MHz bmic layout for this build. Check
 * unmodelled bytes too. Two variable PIDs and two seeds have already been
 * decoded and checked for equality by vendor_precursor_radio(). */
static int vendor_layout(const vendor_context *c)
{
    const uint8_t *p=c->precursor;
    static const uint8_t head[]={8,0,80,0,0x24};
    static const uint8_t timing[]={0x10,0x27,0,0x71,2,0x11,1,1};
#ifdef WS63_AUDIO_VENDOR_FT2
    /* bmic 52602/52918..52988 and 59182..591fe. Full B0 +35 is u16,
     * +37/+39 are independent u16 residuals. For one symmetric member,
     * ticks=ceil((A+125)/125) implies 125 <= ticks*125-A <= 249.
     * The opaque stock integer A cannot be derived from the local model. */
    const uint16_t gap=u16(p+33);
    const uint32_t total=2u*VENDOR_SLOT_TICKS*AUDIO_RADIO_TICK_US;
    if(u32(p+27)!=0x10000u || u16(p+31)!=total || gap<125 || gap>=250 ||
       u16(p+35)!=gap || p[37]!=1 || (u32(p+38)&0xffffffu)!=total ||
       (u32(p+41)&0xffffffu)!=total)return 0;
#ifdef WS63_AUDIO_VENDOR_FT2_GAP_US
    if(gap!=WS63_AUDIO_VENDOR_FT2_GAP_US)return 0;
#endif
    /* Including padding and both 9-bit slots. The public trace retains
     * the complete B0 even when the geometric budget alone would fit. */
    enum { tail_at=44 };
    static const uint8_t tail[]={0x11,VENDOR_B0_PHY,0x40,1,0x28,0x1c,0x85,0xa3,
        VENDOR_SLOT_TICKS<<4,0,VENDOR_SLOT_TICKS,0};
#else
    enum { tail_at=27 };
    static const uint8_t tail[]={0,0,1,0,0xb2,0x0c,0xf8,0,0xf8,0,1,0xb2,0x0c,0,0xb2,0x0c,0,
        0,0xf5,0x40,1,0x28,0x1c,0x85,0xa3,0xd0,0,0x0d,0};
#endif
    static const uint8_t padding[15]={0};
    _Static_assert(tail_at+sizeof(tail)==VENDOR_PRECURSOR_BODY,"pinned bmic tail");
    return !memcmp(p,head,sizeof(head)) && !memcmp(p+11,timing,sizeof(timing)) &&
        !memcmp(p+tail_at,tail,sizeof(tail)) && !c->proposal[7] &&
        !memcmp(c->proposal+18,padding,sizeof(padding));
}

#ifdef WS63_AUDIO_VENDOR_B2_MAP
static audio_result vendor_group_unchanged(const binding *b)
{
    const ws63_vendor_map_rx *m=&vendor_maps[b-links];
    if(m->generation!=b->generation || m->acb!=b->acb || m->retired)return AUDIO_E_STALE;
    if(m->overflow || m->short_rx || m->outside || m->stale || m->bad13)return AUDIO_E_DATA;
    return (m->op209 || m->group_updates)?AUDIO_E_UNSUPPORTED:AUDIO_OK;
}

/* Called with the event owner's IRQ exclusion, after crypto_live and the
 * full live parent reservation check. No Host-only OPEN clock or task calls. */
audio_result WS63_NATIVE_PREP_TEXT ws63_vendor_b2_map_check(uint16_t acb,uint32_t generation,
    uint32_t epoch,const ws63_first_map *first)
{
    binding *b=find(acb);
    if(!b || !generation || !epoch || b->generation!=generation || b->role!=1 ||
       !first || !first->valid || first->acb!=acb || first->generation!=generation)return AUDIO_E_STALE;
    const ws63_vendor_context_report *r=&b->vendor.report;
    const ws63_vendor_radio_report *v=&r->radio;
    if(!vendor_rx_parent(b,b->env,acb) || r->generation!=generation || r->acb!=acb ||
       r->retired || r->epoch!=epoch || !r->first_checks || r->last_check!=AUDIO_OK ||
       !r->proposal || r->rejected || r->duplicates || v->result!=AUDIO_OK ||
       v->stage!=WS63_VENDOR_RADIO_MATCH || !first->revision || first->revision!=v->map_revision ||
       first->instant!=v->map_instant || first->span_us!=(v->reservation_ticks+2u)*AUDIO_RADIO_TICK_US ||
       memcmp(first->sed_map,v->parent_sed_map,10))return AUDIO_E_STALE;
    if(!vendor_protected(b))return AUDIO_E_SECURITY;
    audio_result unchanged=vendor_group_unchanged(b);
    if(unchanged!=AUDIO_OK)return unchanged;
    ws63_vendor_map_rx *m=&vendor_maps[b-links];
    if(m->group_checks==UINT32_MAX){m->overflow=1;return AUDIO_E_RESOURCE;}
    ++m->group_checks;
    return AUDIO_OK;
}
#endif

/* Called under the binding lock. The stock first-event snapshot followed
 * the live parent seed after group initialization. This experimental policy
 * keeps the original B0 seeds intact and does not apply to standard OPEN. */
static audio_result vendor_active(binding *b,uint32_t generation,uint32_t epoch,uint32_t *crc)
{
    if(!b || b->generation!=generation || b->vendor.report.generation!=generation ||
       (b->vendor.report.epoch && b->vendor.report.epoch!=epoch))return AUDIO_E_STALE;
    if(b->owner!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(b->closing || b->dead || b->fault || b->role!=1 || !live(b))return AUDIO_E_STATE;
    if(!vendor_protected(b))return AUDIO_E_SECURITY;
#ifdef WS63_AUDIO_VENDOR_B2_MAP
    audio_result unchanged=vendor_group_unchanged(b);
    if(unchanged!=AUDIO_OK)return unchanged;
#endif
    const vendor_context *c=&b->vendor;
    uint64_t now=uapi_tcxo_get_us();
    if(!now || now>=c->deadline_us)return AUDIO_E_TIMEOUT;
    if(c->report.rejected || c->report.duplicates)return AUDIO_E_DATA;
    if(!c->report.proposal || b->used)return AUDIO_E_BUSY;
    const ws63_vendor_radio_report *r=&c->report.radio;
    if(r->result!=AUDIO_OK)return r->result;
    if(r->stage!=WS63_VENDOR_RADIO_MATCH || r->phase_us!=5000 ||
       r->reservation_ticks!=2u*VENDOR_SLOT_TICKS+AUDIO_WS63_T_ADVANCE_TICKS ||
       !vendor_layout(c))return AUDIO_E_UNSUPPORTED;
    const volatile uint16_t *sed=(const volatile uint16_t *)(EM_BASE+g_em_comm_sed_offset+196u*b->acb);
    if(sed[77]&0x8000u)return AUDIO_E_UNSUPPORTED;
    *crc=sed[5]|((uint32_t)(sed[6]&255u)<<16);
    return AUDIO_OK;
}

#ifdef WS63_AUDIO_VENDOR_FT2
/* Validate the selected local template before publication and again under
 * the first-map guard. Never repair a mismatched template from B0. */
static int vendor_ft2_wire(const audio_iob_wire *w)
{
    return w->first_frame==1 && w->second_frame==1 && w->first_bw==1 && w->second_bw==1 &&
        w->first_pilot==AUDIO_WS63_PILOT && w->second_pilot==AUDIO_WS63_PILOT &&
        !w->first_crc_type && !w->second_crc_type &&
        w->first_max_time==VENDOR_SLOT_TICKS && w->second_max_time==VENDOR_SLOT_TICKS &&
        w->event_interval==2u*VENDOR_SLOT_TICKS && w->events==1 && w->receiver_order==1 &&
        w->first_period_us==10000 && w->second_period_us==10000 && w->intra_us==125 && w->inter_us==125 &&
        w->first_feedback==26 && w->second_feedback==7 && !w->first_adaptation && !w->second_adaptation &&
        w->first_flush==1 && w->second_flush==1 && w->first_new_packets==1 && w->second_new_packets==1;
}
#endif

audio_result ws63_vendor_open_plan(uint16_t acb,uint32_t generation,uint32_t epoch,uint64_t queued,
    const audio_as_configuration ap[2],audio_iob_wire *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!ap || !out || !queued || !generation || !epoch)return AUDIO_E_ARGUMENT;
    uint32_t crc=0;
    unsigned key=osal_irq_lock();binding *b=find(acb);
    audio_result rc=vendor_active(b,generation,epoch,&crc);
    if(rc==AUDIO_OK && (b->vendor.report.epoch || b->vendor.first_rx_us<queued))rc=AUDIO_E_STALE;
    if(rc!=AUDIO_OK){osal_irq_restore(key);return rc;}
    const ws63_vendor_context_report report=b->vendor.report;
    osal_irq_restore(key);
    const ws63_vendor_radio_report *r=&report.radio;
    audio_iob_wire w;
    rc=audio_ws63_pcm_proposal(ap,1,r->shared_pid,report.instant,&w);
    if(rc!=AUDIO_OK)return rc;
    if(w.set_id!=report.group || w.group_id!=report.label ||
       w.first_frame!=r->frame || w.second_frame!=r->frame ||
       w.first_sdu!=report.sdu_g || w.second_sdu!=report.sdu_t || w.group_interval!=report.group_ticks ||
       w.first_pdu!=r->pdu_bytes[0] || w.second_pdu!=r->pdu_bytes[1] ||
       w.first_pilot!=r->pilot || w.second_pilot!=r->pilot)return AUDIO_E_UNSUPPORTED;
#ifdef WS63_AUDIO_VENDOR_FT2
    if(!vendor_ft2_wire(&w) || w.first_bw!=r->bandwidth || w.first_max_time!=r->slot_ticks[0] ||
       w.second_max_time!=r->slot_ticks[1])return AUDIO_E_UNSUPPORTED;
#else
    w.first_bw=w.second_bw=r->bandwidth;
    w.first_max_time=r->slot_ticks[0];w.second_max_time=r->slot_ticks[1];
    w.event_interval=w.first_max_time+w.second_max_time;
#endif
    w.first_crc=w.second_crc=crc;
    uint32_t fresh=0;
    key=osal_irq_lock();b=find(acb);
    rc=vendor_active(b,generation,epoch,&fresh);
    if(rc==AUDIO_OK && (b->vendor.report.epoch || crc!=fresh))rc=AUDIO_E_STALE;
    if(rc==AUDIO_OK) { b->vendor.report.epoch=epoch;b->vendor.report.live_crc=crc;*out=w; }
    osal_irq_restore(key);return rc;
}

audio_result ws63_vendor_first_guard(uint16_t acb,uint32_t generation,uint32_t epoch,
    const audio_iob_wire *wire,const ws63_first_map *first)
{
    if(!wire || !first || !epoch)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();binding *b=find(acb);uint32_t crc=0;
    audio_result rc=vendor_active(b,generation,epoch,&crc);
    if(rc==AUDIO_OK) {
        const ws63_vendor_context_report *r=&b->vendor.report;
        const ws63_vendor_radio_report *v=&r->radio;
        if(r->epoch!=epoch || r->live_crc!=crc || wire->instant!=r->instant ||
           wire->first_id!=v->shared_pid || wire->second_id!=v->shared_pid || wire->set_id!=r->group ||
           wire->group_id!=r->label || wire->first_crc!=crc || wire->second_crc!=crc ||
#ifdef WS63_AUDIO_VENDOR_FT2
           !vendor_ft2_wire(wire) ||
#else
           wire->first_bw!=1 || wire->second_bw!=1 || wire->first_max_time!=13 || wire->second_max_time!=13 ||
           wire->event_interval!=26 ||
#endif
           wire->group_interval!=r->group_ticks || wire->events!=1 ||
           wire->first_sdu!=r->sdu_g || wire->second_sdu!=r->sdu_t ||
           wire->first_pdu!=v->pdu_bytes[0] || wire->second_pdu!=v->pdu_bytes[1] ||
           !first->valid || first->generation!=generation || first->acb!=acb ||
           first->span_us!=(v->reservation_ticks+2u)*AUDIO_RADIO_TICK_US ||
           first->revision!=v->map_revision || first->instant!=v->map_instant ||
           memcmp(first->sed_map,v->parent_sed_map,10))rc=AUDIO_E_STALE;
    }
    if(b && b->generation==generation && b->vendor.report.epoch==epoch && b->owner==osal_get_current_tid()) {
        if(b->vendor.report.first_checks!=UINT32_MAX)++b->vendor.report.first_checks;
        b->vendor.report.last_check=rc;
    }
    osal_irq_restore(key);return rc;
}
#endif
#endif

const void *__wrap_evt_task_gle_acb_get_llcp_desc_tbl(uint16_t *count)
{
    unsigned k=osal_irq_lock();
    if(!tables_ready) {
        uint16_t original_count=0;
        const uint8_t *original=__real_evt_task_gle_acb_get_llcp_desc_tbl(&original_count);
        if(original_count!=46 || !original) { *count=0;osal_irq_restore(k);return NULL; }
        memcpy(descriptors,original,46u*6u);
        unsigned replaced=0;
        for(unsigned n=0;n<46;n++) if(u16(descriptors[n])==0x22) {
            descriptors[n][2]=59; ++replaced;
        }
        if(replaced!=1) { *count=0;osal_irq_restore(k);return NULL; }
        for(unsigned n=46;n<50;n++) {
            uint16_t op=(uint16_t)(0x23+n-46);
            descriptors[n][0]=(uint8_t)op;descriptors[n][1]=0;
            descriptors[n][2]=(uint8_t)(audio_iob_wire_size(op)+3);
            descriptors[n][3]=0x1f;descriptors[n][4]=0;descriptors[n][5]=0;
        }
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
        const uint8_t precursor_desc[6]={0xb0,0,WS63_VENDOR_B0_BYTES,0x1f,0,0};
        memcpy(descriptors[50],precursor_desc,sizeof(precursor_desc));
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
        const uint8_t proposal_desc[6]={0xb2,0,WS63_VENDOR_B2_BYTES,0x1f,0,0};
        memcpy(descriptors[51],proposal_desc,sizeof(proposal_desc));
#endif
#endif
        tables_ready=1;
    }
    *count=DESCRIPTOR_COUNT;osal_irq_restore(k);return descriptors;
}

audio_result ws63_native_llcp_bind_peer(const uint8_t peer[6],uint32_t generation,
    ws63_llcp_callback cb,void *user,uint16_t *acb,uint8_t *role)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(!peer || !generation || !cb || !acb || !role) return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();
    if(generation<=highest_generation) { osal_irq_restore(k);return AUDIO_E_STALE; }
    for(unsigned n=0;n<LINKS;n++) if(links[n].active && links[n].owner!=osal_get_current_tid()) {
        osal_irq_restore(k);return AUDIO_E_CONTEXT;
    }
    const uint8_t *host=gle_device_link_get_by_rmt_addr(peer);
    /* gle_connect_create_cfm activates TM/SSAP only for byte1==0. This is
     * native status, NOT the public SLE_ACB_STATE_CONNECTED enumeration. */
    if(!host || host[1]!=0) { osal_irq_restore(k);return AUDIO_E_STATE; }
    uint16_t handle=u16(host+18);
    if(handle>=g_max_nb_active_link) { osal_irq_restore(k);return AUDIO_E_STATE; }
    const uint8_t *env=evt_task_comm_env_get(handle);
    void *lm=lm_comm_get_desc_env(handle);
    if(!env || !lm || em_get_sed_type(handle)!=7 || u16(env+44)!=handle || env[46]>1) {
        osal_irq_restore(k);return AUDIO_E_STATE;
    }
    if(find(handle)) { osal_irq_restore(k);return AUDIO_E_BUSY; }
    binding *b=NULL;
    for(unsigned n=0;n<LINKS;n++) if(!links[n].active && generation>links[n].last_generation) { b=&links[n];break; }
    if(!b) { osal_irq_restore(k);return AUDIO_E_RESOURCE; }
    memset(b,0,sizeof(*b));b->active=1;b->generation=generation;b->last_generation=generation;highest_generation=generation;
    b->env=(void *)env;b->host=(void *)host;b->lm=lm;b->acb=handle;b->role=env[46];b->callback=cb;b->user=user;
    b->owner=osal_get_current_tid();memcpy(b->peer,peer,6);*acb=handle;*role=b->role;
#if defined(WS63_AUDIO_QUERY_VENDOR_CONTEXT) && defined(WS63_AUDIO_QUERY_NATIVE_OPEN)
    vendor_maps[b-links]=(ws63_vendor_map_rx){.generation=b->role==1?generation:0,.acb=handle};
#endif
    memcpy(b->initial_map,(uint8_t *)lm+95,10);
    osal_irq_restore(k);return AUDIO_OK;
}

static audio_result first_map_ready(binding *b); /* Caller holds IRQ exclusion. */
static int occupies_initial_map(uint16_t opcode)
{
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
    if(opcode==0xb2)return 1;
#endif
    return opcode==AUDIO_IOB_ESTABLISH;
}
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
static ws63_open_map_status *map_arbiter(binding *b)
{
    if(b->update_map.held || (!b->open_map.held && b->update_map.serial))return &b->update_map;
    return &b->open_map;
}
#endif
static audio_result submit(uint16_t acb,const uint8_t *packet,uint16_t length,
    uint32_t generation,uint32_t scope,uint32_t procedure,uint64_t deadline,ws63_llcp_tx_token *out,
    ws63_llcp_publication_guard guard,void *guard_user)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(length<3 || length>TX_CAPACITY)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=find(acb);audio_result result=AUDIO_OK;
    if(!b) result=AUDIO_E_STATE;
    else if(b->owner!=osal_get_current_tid()) result=AUDIO_E_CONTEXT;
    else if(generation && b->generation!=generation) result=AUDIO_E_STALE;
    else if(b->closing || b->fault || !live(b)) result=AUDIO_E_STATE;
    else if(b->tx_pending || b->tx_acked || b->lease || b->open_map.held || (generation && b->used)) result=AUDIO_E_BUSY;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    else if(b->update_map.held && u16(packet)!=3 && u16(packet)!=0x0c)result=AUDIO_E_BUSY;
#endif
    else if(!sender_role(u16(packet),b->role)) result=AUDIO_E_STATE;
    else if(b->serial==UINT32_MAX) result=AUDIO_E_RESOURCE;
    else if(generation && (scope<b->last_scope || (scope==b->last_scope && procedure<=b->last_procedure)))result=AUDIO_E_STALE;
    if(result==AUDIO_OK && guard)result=guard(guard_user);
    if(result!=AUDIO_OK) { osal_irq_restore(k);return result; }
    uint64_t before=0;
    if(generation) {
        before=uapi_tcxo_get_us();
        if(!before)result=AUDIO_E_DATA;
        else if(deadline<=before)result=AUDIO_E_TIMEOUT;
        else if(deadline-before>2000000u)result=AUDIO_E_ARGUMENT;
        if(result!=AUDIO_OK){osal_irq_restore(k);return result;}
    }
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(generation && guard && !b->role && u16(packet)==AUDIO_IOB_UPDATE_IND &&
       lm_gle_acb_fsm_find_srv(b->lm,0x490000u|b->acb)) {osal_irq_restore(k);return AUDIO_E_BUSY;}
#endif
    /* Do not hold the native producer of the very first trusted timeline.
     * BUSY has no publication/token/message side effects: the service retries
     * from a fresh proposal inside its ORIGINAL deadline while MAP can run.
     * This does not choose the first reservation's map; start_into still
     * selects and revalidates that complete window before native allocation. */
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(generation && !b->role && (occupies_initial_map(u16(packet)) ||
       (guard && u16(packet)==AUDIO_IOB_UPDATE_IND))) {
#else
    if(generation && occupies_initial_map(u16(packet)) && !b->role) {
#endif
        result=first_map_ready(b);
        if(result!=AUDIO_OK){osal_irq_restore(k);return result;}
    }
    /* Keep lifecycle exclusion through publication into the native FSM queue.
     * Native allocation transfers only on send; IRQ lock is the same ordering
     * used by Controller teardown. This is control, not steady PCM allocation. */
    uint8_t *p=fsm_msg_alloc(length);
    if(!p) { osal_irq_restore(k);return AUDIO_E_NO_CREDIT; }
    memcpy(p,packet,length);
    if(generation) {
        if(guard)result=guard(guard_user);
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
        if(result==AUDIO_OK && guard && !b->role && u16(packet)==AUDIO_IOB_UPDATE_IND) {
            if(lm_gle_acb_fsm_find_srv(b->lm,0x490000u|b->acb))result=AUDIO_E_BUSY;
            else result=first_map_ready(b);
        }
#endif
        uint64_t now=uapi_tcxo_get_us();
        if(result==AUDIO_OK) {
            if(!now || now<before)result=AUDIO_E_DATA;
            else if(now>=deadline)result=AUDIO_E_TIMEOUT;
            else if(b->dead || b->closing || b->fault || !live(b))result=AUDIO_E_STATE;
        }
        if(result!=AUDIO_OK){fsm_msg_buf_free(p);osal_irq_restore(k);return result;}
    }
    memcpy(b->tx,packet,length);b->tx_length=length;b->tx_pending=1;
    b->tx_token=(ws63_llcp_tx_token){b->generation,scope,procedure,++b->serial};
    if(generation){
        b->lease=1;b->last_scope=scope;b->last_procedure=procedure;
        if(occupies_initial_map(u16(packet)) && !b->role)
            b->open_map=(ws63_open_map_status){.generation=generation,.scope=scope,.procedure=procedure,
                .serial=b->tx_token.serial,.started_us=before,.deadline_us=deadline,.held=1};
    }
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(generation && !b->role && guard && u16(packet)==AUDIO_IOB_UPDATE_IND) {
        /* Still under the original final publication exclusion. Native MAP
         * producer sees held before the IND enters its normal FSM queue. */
        memset(&b->update_map,0,sizeof(b->update_map));
        b->update_map.generation=generation;b->update_map.scope=scope;b->update_map.procedure=procedure;
        b->update_map.serial=b->tx_token.serial;b->update_map.started_us=before;
        b->update_map.deadline_us=deadline;b->update_map.held=1;
    }
#endif
    fsm_send_msg(0x1f0000u|acb,0x2d0000u|acb,0xb0006,p);
    if(out)*out=b->tx_token;
    ++stats.submitted;osal_irq_restore(k);return AUDIO_OK;
}
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
extern unsigned gle_sm_link_is_authenticated(uint16_t);
extern unsigned gle_sm_link_is_encrypted(uint16_t);

static audio_result vendor_b0_guard(void *arg)
{
    const binding *b=arg;
    return vendor_protected(b) && gle_sm_link_is_authenticated(b->acb)==1 &&
        gle_sm_link_is_encrypted(b->acb)==1?AUDIO_OK:AUDIO_E_SECURITY;
}

audio_result ws63_native_llcp_vendor_b0_send(uint16_t acb,uint32_t gen,uint8_t group,
    uint8_t label,uint32_t pid,uint32_t crc_seed,uint64_t deadline,ws63_llcp_tx_token *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!gen || !deadline || !out)return AUDIO_E_ARGUMENT;
    if(group>=32 || label>=240 || !pid || audio_iob_syncword_validate(pid,0)!=AUDIO_OK)
        return AUDIO_E_UNSUPPORTED;
    /* One member, stock FangGe 2 MHz GFSK, 320 B / 10 ms, 13 ticks per
     * direction. Only previously observed immutable profile bytes appear
     * here. Group, label and both copies of PID/seed are this transaction's. */
    uint8_t packet[WS63_VENDOR_B0_BYTES]={
        0xb0,0,56,0, 0,0,0x50,0,0x24, 0,0,0,0,0,0, 0x10,0x27,0,0x71,0x02,
        0x11,1,1, 0,0,0,0,0,0,0,0, 0,0,1,0,0xb2,0x0c,0xf8,0,0xf8,
        0,1,0xb2,0x0c,0,0xb2,0x0c,0,0,0xf5,0x40,1,0x28,0x1c,0x85,0xa3,0xd0,0,0x0d,0
    };
    packet[4]=group;packet[5]=label;
    for(unsigned byte=0;byte<3;++byte)packet[9+byte]=packet[12+byte]=(uint8_t)(pid>>(8u*byte));
    for(unsigned byte=0;byte<4;++byte)packet[23+byte]=packet[27+byte]=(uint8_t)(crc_seed>>(8u*byte));
    const uint8_t fangge_peer[6]={0xee,0xef,0x33,0x9b,0x8d,0x5c};
    unsigned key=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_E_STATE;
    if(b && b->owner==osal_get_current_tid() && !polling && !b->polling && b->role==0 &&
       !memcmp(b->peer,fangge_peer,sizeof(fangge_peer)))
        r=submit(acb,packet,sizeof(packet),gen,1,1,deadline,out,vendor_b0_guard,b);
    osal_irq_restore(key);return r;
}
#endif
audio_result ws63_native_llcp_send(uint16_t acb,uint16_t op,const audio_iob_wire *v)
{
    if(!iso(op)) return AUDIO_E_UNSUPPORTED;
    uint8_t p[TOTAL]={0};size_t length=0;
    audio_result r=audio_iob_wire_encode(op,v,p+3,AUDIO_IOB_WIRE_MAX,&length);
    if(r!=AUDIO_OK) return r;
    p[0]=(uint8_t)op;p[1]=(uint8_t)(op>>8);p[2]=(uint8_t)length;
    return submit(acb,p,(uint16_t)(length+3),0,0,0,0,NULL,NULL,NULL);
}
audio_result ws63_native_llcp_reject(uint16_t acb,uint16_t request,uint8_t reason)
{
    if(!iso(request)) return AUDIO_E_ARGUMENT;
    const uint8_t p[]={3,0,3,(uint8_t)request,(uint8_t)(request>>8),reason};
    return submit(acb,p,sizeof(p),0,0,0,0,NULL,NULL,NULL);
}
audio_result ws63_native_llcp_send_owned(uint16_t acb,uint32_t gen,uint32_t scope,uint32_t procedure,
    uint16_t op,const audio_iob_wire *v,uint64_t deadline,ws63_llcp_tx_token *out)
{
    if(!gen || !scope || !procedure || !deadline || !out)return AUDIO_E_ARGUMENT;
    if(!iso(op))return AUDIO_E_UNSUPPORTED;
    uint8_t p[TOTAL]={0};size_t length=0;
    audio_result r=audio_iob_wire_encode(op,v,p+3,AUDIO_IOB_WIRE_MAX,&length);
    if(r!=AUDIO_OK)return r;
    p[0]=(uint8_t)op;p[1]=(uint8_t)(op>>8);p[2]=(uint8_t)length;
    return submit(acb,p,(uint16_t)(length+3),gen,scope,procedure,deadline,out,NULL,NULL);
}
audio_result ws63_native_llcp_reject_owned(uint16_t acb,uint32_t gen,uint32_t scope,uint32_t procedure,
    uint16_t op,uint8_t reason,uint64_t deadline,ws63_llcp_tx_token *out)
{
    if(!gen || !scope || !procedure || !deadline || !out || !iso(op))return AUDIO_E_ARGUMENT;
    const uint8_t p[]={3,0,3,(uint8_t)op,(uint8_t)(op>>8),reason};
    return submit(acb,p,sizeof(p),gen,scope,procedure,deadline,out,NULL,NULL);
}
audio_result ws63_native_llcp_send_update_owned(uint16_t acb,uint32_t gen,uint32_t scope,
    uint16_t op,const audio_iob_wire *w,uint64_t deadline,ws63_llcp_publication_guard guard,
    void *user,ws63_llcp_tx_token *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!gen || !scope || !deadline || !guard || !out)return AUDIO_E_ARGUMENT;
    if(op!=AUDIO_IOB_UPDATE_REQ && op!=AUDIO_IOB_UPDATE_IND)return AUDIO_E_UNSUPPORTED;
    uint8_t packet[12]={0};size_t length=0;
    audio_result r=audio_iob_wire_encode(op,w,packet+3,9,&length);
    if(r!=AUDIO_OK)return r;
    packet[0]=(uint8_t)op;packet[1]=(uint8_t)(op>>8);packet[2]=(uint8_t)length;
    unsigned k=osal_irq_lock();binding *b=find(acb);uint32_t procedure=1;
    if(!b)r=AUDIO_E_STATE;
    else if(b->owner!=osal_get_current_tid() || polling || b->polling)r=AUDIO_E_CONTEXT;
    else if(b->generation!=gen || scope<b->last_scope)r=AUDIO_E_STALE;
    else if(scope==b->last_scope && b->last_procedure==UINT32_MAX)r=AUDIO_E_RESOURCE;
    else {
        if(scope==b->last_scope)procedure=b->last_procedure+1u;
        r=submit(acb,packet,(uint16_t)(length+3),gen,scope,procedure,deadline,out,guard,user);
    }
    osal_irq_restore(k);return r;
}

void evt_task_gle_acb_save_time_info(void *env,const void *event_info)
{
    /* Pinned native function is called at ACB event completion BEFORE receive
     * processing. It updates T+104/108/112/114 only on a valid sync observation;
     * init/predict also writes these fields and even sets ready+103=1. A poll
     * of ready alone therefore cannot distinguish acquisition from prediction.
     * Compare across this exact call; unchanged/duplicate events never refresh
     * age. Do not copy predicted fields at bind or read the radio latch here. */
    uint8_t before[12];
    memcpy(before,(const uint8_t *)env+104,sizeof(before));
    native_evt_task_gle_acb_save_time_info(env,event_info);
    unsigned k=osal_irq_lock();
    const uint8_t *e=env,*info=event_info;
    binding *b=find(u16(e+44));
    if(!b || b->env!=env || b->dead || b->closing || b->fault || e[46]!=b->role ||
       !e[59] || (uint16_t)(u16(e+128)-u16(info+8))%e[59]) {
        osal_irq_restore(k);return;
    }
    uint16_t event=u16(info+8);
    audio_radio_reference r={0};
    r.generation=b->generation;r.role=b->role;r.event_count=event;
    r.interval_ticks=u32(e+84);
    if(!r.role) {
        /* G's protocol reference is its coarse clock, not the time the ISR
         * executes. The event's coarse target is used by native instant logic.
         * Fine phase/TCXO calibration is intentionally not inferred from it. */
        r.remote_tick=r.local_tick=u32(info);
    } else {
        if(!e[103] || u16(e+114)!=event || !memcmp(before,e+104,sizeof(before))) {
            osal_irq_restore(k);return;
        }
        r.remote_tick=u32(e+104);r.local_tick=u32(e+108);r.local_fine_us=u16(e+112);
    }
    if(!r.interval_ticks || r.interval_ticks>65535 || r.remote_tick>AUDIO_RADIO_MASK ||
       r.local_tick>AUDIO_RADIO_MASK || r.local_fine_us>=125) {
        b->reference_invalid=1;osal_irq_restore(k);return;
    }
    if(b->reference.sequence && b->reference.event_count==event) {
        osal_irq_restore(k);return;
    }
    if(b->reference.sequence==UINT32_MAX) {
        b->fault=AUDIO_E_RESOURCE;osal_irq_restore(k);return;
    }
    r.sequence=b->reference.sequence+1;r.observed_us=uapi_tcxo_get_us();
    /* TCXO HAL returns0 on latch failure; it is never a valid age stamp. */
    if(!r.observed_us) { b->reference_invalid=1;osal_irq_restore(k);return; }
    b->reference=r;b->reference_invalid=0;
    osal_irq_restore(k);
}

/* Caller holds IRQ exclusion and has checked its required identity/generation. */
static audio_result WS63_NATIVE_PREP_TEXT reference_locked_at(binding *b,uint64_t t,audio_radio_reference *out)
{
    if(b->reference_invalid) return AUDIO_E_STALE;
    if(!b->reference.sequence) return AUDIO_E_BUSY;
    const uint8_t *e=b->env;
    if((b->role && !e[103]) || u32(e+84)!=b->reference.interval_ticks ||
       t<b->reference.observed_us || t-b->reference.observed_us>AUDIO_RADIO_REFERENCE_MAX_AGE_US)
        return AUDIO_E_STALE;
    *out=b->reference;return AUDIO_OK;
}

static audio_result WS63_NATIVE_PREP_TEXT reference_locked(binding *b,audio_radio_reference *out)
{ return reference_locked_at(b,uapi_tcxo_get_us(),out); }

static audio_result parent_binding(uint16_t acb,uint32_t generation,binding **out)
{
    binding *b=find(acb);
    if(!b) return AUDIO_E_STATE;
    if(b->owner!=osal_get_current_tid()) return AUDIO_E_CONTEXT;
    if(b->generation!=generation) return AUDIO_E_STALE;
    if(b->closing || b->fault || !live(b)) return AUDIO_E_STATE;
    *out=b;return AUDIO_OK;
}

audio_result ws63_native_llcp_reference(uint16_t acb,uint32_t generation,audio_radio_reference *out)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(!out || !generation) return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=NULL;
    audio_result result=parent_binding(acb,generation,&b);
    if(result==AUDIO_OK) result=reference_locked(b,out);
    osal_irq_restore(k);return result;
}
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
static ws63_gle_irq_clock irq_clock;
audio_result ws63_native_llcp_irq_clock_read(ws63_gle_irq_clock *out)
{
    if(!osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out)return AUDIO_E_ARGUMENT;
    if(!irq_clock.sequence)return AUDIO_E_BUSY;
    *out=irq_clock;return AUDIO_OK;
}
#endif
static void clock_count(uint32_t *value) { if(*value!=UINT32_MAX)++*value; }
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
/* Task-only, bounded integer interval check. Never project with the wide new
 * pair: use its coarse value only to reject an incompatible old capture.
 * A125us quantization on each coarse observation gives a necessary overlap,
 * not a physical clock-rate/error certificate. The normal reference/age and
 * projection gates below remain mandatory even when this succeeds. */
static __attribute__((noinline)) int retained_pair_consistent(const audio_radio_task_sample *old,
    const ws63_controller_pair_reject *bad,uint64_t now)
{
    if(bad->condition!=WS63_PAIR_SPAN || !old->before_us || old->after_us<old->before_us ||
       old->after_us-old->before_us>WS63_CONTROLLER_CLOCK_MAX_SPAN_US ||
       bad->before_us<old->after_us || bad->after_us<bad->before_us || bad->after_us>now ||
       now<old->after_us ||
       old->local_tick>AUDIO_RADIO_MASK || bad->coarse>AUDIO_RADIO_MASK)return 0;
    uint32_t delta=(bad->coarse-old->local_tick)&AUDIO_RADIO_MASK;
    if(delta>(WS63_CONTROLLER_CLOCK_MAX_AGE_US+WS63_CONTROLLER_CLOCK_MAX_SPAN_US)/125u+1u)return 0;
    uint64_t coarse_us=(uint64_t)delta*125u;
    uint64_t earliest=coarse_us>125u?coarse_us-125u:0;
    uint64_t latest=coarse_us+(old->after_us-old->before_us)+125u;
    return earliest<=bad->after_us-old->before_us && latest>=bad->before_us-old->before_us;
}
#endif
void ws63_native_llcp_clock_observed(uint32_t coarse,uint64_t before,uint64_t after)
{
    if(!osal_in_interrupt())return;
    unsigned key=osal_irq_lock();
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
    /* Values already read by the exact native gle_isr wrapper. Keep wide or
     * invalid brackets too: they are evidence, never admission substitutes. */
    if(irq_clock.sequence==UINT32_MAX)irq_clock.saturated=1;
    else {
        irq_clock.coarse=coarse;irq_clock.before_us=before;irq_clock.after_us=after;
        ++irq_clock.sequence;
    }
#endif
    for(unsigned n=0;n<LINKS;n++) {
        binding *b=&links[n];
        if(!b->active || b->closing || b->dead || b->fault ||
           evt_task_comm_env_get(b->acb)!=b->env || lm_comm_get_desc_env(b->acb)!=b->lm ||
           em_get_sed_type(b->acb)!=7 || ((uint8_t *)b->env)[46]!=b->role)continue;
        clock_count(&b->clock_seen);
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
        /* Preserve only an already valid object after SPAN alone. No new ISR
         * clock/reference work. Host checks coarse continuity and the original
         * same-reference/age contract before it can return this old object. */
        b->clock_retained=(uint8_t)(b->clock_valid && before && after>=before &&
            after-before>WS63_CONTROLLER_CLOCK_MAX_SPAN_US && coarse<=AUDIO_RADIO_MASK &&
            b->clock_sequence!=UINT32_MAX);
        if(!b->clock_retained)b->clock_valid=0;
#else
        b->clock_valid=0;
#endif
        b->clock_reason=WS63_CC_PAIR;
        if(!before || after<before || after-before>WS63_CONTROLLER_CLOCK_MAX_SPAN_US ||
           coarse>AUDIO_RADIO_MASK || b->clock_sequence==UINT32_MAX) {
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
            b->clock_rejected=(ws63_controller_pair_reject){.before_us=before,.after_us=after,
                .coarse=coarse,.seen=b->clock_seen,.sequence=b->clock_sequence,
                .condition=!before?WS63_PAIR_ZERO_BEFORE:after<before?WS63_PAIR_REVERSED:
                    after-before>WS63_CONTROLLER_CLOCK_MAX_SPAN_US?WS63_PAIR_SPAN:
                    coarse>AUDIO_RADIO_MASK?WS63_PAIR_COARSE:WS63_PAIR_SEQUENCE};
#endif
            clock_count(&b->clock_invalid);continue;
        }
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
        b->clock_rejected.condition=0;
#endif
        b->clock_reason=WS63_CC_REFERENCE;
        /* Read directly into this binding's private workspace, while invalid.
         * Do not allocate another complete plan/reference on the ISR stack. */
        if(reference_locked_at(b,before,&b->controller_clock.reference)!=AUDIO_OK ||
           after-b->controller_clock.reference.observed_us>AUDIO_RADIO_REFERENCE_MAX_AGE_US) {
            clock_count(&b->clock_invalid);continue;
        }
        b->controller_clock.before_us=before;b->controller_clock.after_us=after;
        b->controller_clock.local_tick=coarse;b->controller_clock.remote=(audio_radio_instant){0};
        ++b->clock_sequence;clock_count(&b->clock_stored);
        b->clock_reason=WS63_CC_OK;b->clock_valid=1;
    }
    osal_irq_restore(key);
}
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
#if defined(__GNUC__) && !defined(__clang__)
__attribute__((noclone))
#endif
static __attribute__((noinline)) audio_result controller_clock_read(uint16_t acb,uint32_t generation,
    audio_radio_task_sample *out,ws63_controller_clock_trace *trace,unsigned allow_retained)
#else
audio_result ws63_native_llcp_controller_clock(uint16_t acb,uint32_t generation,
    audio_radio_task_sample *out,ws63_controller_clock_trace *trace)
#endif
{
    if(!out || !trace || !generation)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();binding *b=NULL;
    audio_result r=parent_binding(acb,generation,&b);
    if(r==AUDIO_OK) {
        uint64_t now=uapi_tcxo_get_us();
        *trace=(ws63_controller_clock_trace){.now_us=now,.sequence=b->clock_sequence,
            .current_reference=b->reference.sequence,.seen=b->clock_seen,.stored=b->clock_stored,
            .invalid=b->clock_invalid,.reason=WS63_CC_EMPTY};
        if(b->clock_seen)trace->reason=b->clock_reason;
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
        if(trace->reason==WS63_CC_PAIR)trace->rejected=b->clock_rejected;
#endif
        r=AUDIO_E_BUSY;
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
        trace->retained_after_span=(uint8_t)(allow_retained && b->clock_retained);
        if(trace->retained_after_span)trace->retained_consistent=(uint8_t)retained_pair_consistent(
            &b->controller_clock,&b->clock_rejected,now);
        if(b->clock_valid && (!b->clock_retained || trace->retained_consistent)) {
#else
        if(b->clock_valid) {
#endif
            const audio_radio_task_sample *s=&b->controller_clock;
            trace->before_us=s->before_us;trace->after_us=s->after_us;trace->local_tick=s->local_tick;
            trace->reference_sequence=s->reference.sequence;
            trace->reason=WS63_CC_REFERENCE;r=AUDIO_E_STALE;
            const uint8_t *e=b->env;
            if(!b->reference_invalid && b->reference.sequence==s->reference.sequence &&
               b->reference.generation==generation && u32(e+84)==s->reference.interval_ticks &&
               (!b->role || e[103]) && now>=s->reference.observed_us &&
               now-s->reference.observed_us<=AUDIO_RADIO_REFERENCE_MAX_AGE_US) {
                trace->reason=WS63_CC_AGE;
                if(now>=s->after_us && now-s->after_us<=WS63_CONTROLLER_CLOCK_MAX_AGE_US) {
                    audio_radio_instant remote;
                    trace->reason=WS63_CC_PROJECT;
                    r=audio_radio_unproject(&s->reference,generation,now,
                        (audio_radio_instant){s->local_tick,0},&remote);
                    if(r==AUDIO_OK) {
                        *out=*s;out->remote=remote;trace->reason=WS63_CC_OK;trace->valid=1;
                    }
                }
            }
        }
    }
    osal_irq_restore(key);return r;
}
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
audio_result ws63_native_llcp_controller_clock(uint16_t acb,uint32_t generation,
    audio_radio_task_sample *out,ws63_controller_clock_trace *trace)
{ return controller_clock_read(acb,generation,out,trace,0); }

audio_result ws63_native_llcp_rx_controller_clock(uint16_t acb,uint32_t generation,
    audio_radio_task_sample *out,ws63_controller_clock_trace *trace)
{ return controller_clock_read(acb,generation,out,trace,1); }
#endif
#endif
#if defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
static WS63_CLOCK_CAPTURE_ENTRY audio_result task_clock_owned(uint16_t acb,uint32_t generation,
    ws63_radio_task_sample *out,ws63_task_clock_capture *capture,unsigned may_continue)
#elif defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
WS63_CLOCK_CAPTURE_ENTRY audio_result ws63_native_llcp_task_clock_observed(uint16_t acb,uint32_t generation,
    ws63_radio_task_sample *out,ws63_task_clock_capture *capture)
#else
audio_result ws63_native_llcp_task_clock(uint16_t acb,uint32_t generation,ws63_radio_task_sample *out)
#endif
{
    if(!out || !generation)return AUDIO_E_ARGUMENT;
#if defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
    if(may_continue && !capture)return AUDIO_E_ARGUMENT;
#endif
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();binding *b=NULL;
    audio_result r=parent_binding(acb,generation,&b);
    ws63_radio_task_sample sample={0};
#if defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
    unsigned phase=WS63_CLOCK_REFERENCE,after_read=0;
#endif
    if(r==AUDIO_OK) {
        sample.before_us=uapi_tcxo_get_us();
#if defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
        if(capture)*capture=(ws63_task_clock_capture){.before_us=sample.before_us,.valid=1};
#endif
        r=reference_locked_at(b,sample.before_us,&sample.reference);
        if(r==AUDIO_OK) {
#if defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
            phase=WS63_CLOCK_LATCH;
            if(capture)capture->reference_sequence=sample.reference.sequence;
            r=ws63_native_clock_latch_observed(&sample.local_tick,capture?&capture->latch:NULL);
#if defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
            if(may_continue && r==AUDIO_E_TIMEOUT)
                r=ws63_native_clock_continue(&sample.local_tick,&capture->latch,
                    sample.before_us,&capture->continuation);
#endif
#else
            r=ws63_native_clock_latch(&sample.local_tick);
#endif
        }
        if(r==AUDIO_OK) {
            sample.after_us=uapi_tcxo_get_us();
#if defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
            after_read=1;phase=WS63_CLOCK_SPAN;
#endif
            if(!sample.before_us || !sample.after_us || sample.after_us<sample.before_us)r=AUDIO_E_STALE;
            else if(sample.after_us-sample.before_us>1000u)r=AUDIO_E_TIMEOUT;
            else {
#if defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
                phase=WS63_CLOCK_PROJECT;
#endif
                r=audio_radio_unproject(&sample.reference,generation,sample.after_us,
                    (audio_radio_instant){sample.local_tick,0},&sample.remote);
            }
        }
#if defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
        if(capture) {
            capture->after_us=after_read?sample.after_us:uapi_tcxo_get_us();
            capture->phase=(uint8_t)(r==AUDIO_OK?WS63_CLOCK_COMPLETE:phase);capture->result=r;
            capture->time_valid=(uint8_t)(capture->before_us && capture->after_us && capture->after_us>=capture->before_us);
            capture->span_over=(uint8_t)(capture->time_valid && capture->after_us-capture->before_us>1000u);
        }
#endif
    }
    if(r==AUDIO_OK)*out=sample;
    osal_irq_restore(k);return r;
}
#if defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
audio_result ws63_native_llcp_task_clock_observed(uint16_t acb,uint32_t generation,
    ws63_radio_task_sample *out,ws63_task_clock_capture *capture)
{ return task_clock_owned(acb,generation,out,capture,0); }
#ifdef WS63_AUDIO_PCM_CLOCK_DEADLINE
audio_result ws63_native_llcp_task_clock_budgeted(uint16_t acb,uint32_t generation,
    ws63_radio_task_sample *out,ws63_task_clock_capture *capture)
{ return task_clock_owned(acb,generation,out,capture,1); }
#else
audio_result ws63_native_llcp_task_clock_rx_budgeted(uint16_t acb,uint32_t generation,
    ws63_radio_task_sample *out,ws63_task_clock_capture *capture)
{ return task_clock_owned(acb,generation,out,capture,1); }
#endif
#endif
#if defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
audio_result ws63_native_llcp_task_clock(uint16_t acb,uint32_t generation,ws63_radio_task_sample *out)
{ return ws63_native_llcp_task_clock_observed(acb,generation,out,NULL); }
#endif

static audio_result snapshot_locked(binding *b,ws63_iob_parent *out)
{
    ws63_iob_parent p={0};
    audio_result r=reference_locked(b,&p.reference);
    if(r!=AUDIO_OK) return r;
    const uint8_t *e=b->env,*lm=b->lm;
    /* init_desc: LM52 role,68 address type,69..74 peer,95..104 LLCP map.
     * init/create_es_task: event70 timeout,84 interval,88/92 durations. */
    if(lm[52]!=b->role || memcmp(lm+69,b->peer,6) ||
       memcmp((const uint8_t *)b->host+12,b->peer,6)) { return AUDIO_E_STATE; }
    /* Pinned Controller conn_upd_get_fsm_id uses 0x490000|ACB. Matching
     * interval/SED values can still be the OLD configuration while this
     * procedure is active. end_process reports completion BEFORE deleting
     * the service: a notification alone is not a safe constructor boundary.
     * Caller holds IRQ exclusion and parent_binding already verified the
     * live identity. Absence here is NOT a Host queue/timer retirement fence. */
    if(lm_gle_acb_fsm_find_srv(b->lm,0x490000u|b->acb)) return AUDIO_E_BUSY;
    if(e[53] || e[54] || e[59]!=1) { return AUDIO_E_UNSUPPORTED; }
    p.acb=b->acb;p.address_type=lm[68];memcpy(p.peer,b->peer,6);
    p.timeout_native=u16(e+70);p.duration_88_ticks=u32(e+88);p.duration_92_ticks=u32(e+92);
    if(!p.timeout_native || !p.duration_88_ticks || !p.duration_92_ticks || p.duration_88_ticks>p.reference.interval_ticks ||
       p.duration_92_ticks>p.reference.interval_ticks || u16(lm+56)!=p.reference.interval_ticks) {
        return AUDIO_E_BUSY;
    }
    uint32_t offset=(uint32_t)g_em_comm_sed_offset+196u*b->acb;
    if((offset&1u) || offset>g_em_size || g_em_size-offset<196u) { return AUDIO_E_STATE; }
    const volatile uint16_t *s=(const volatile uint16_t *)(EM_BASE+offset);
    p.protection=(uint16_t)(s[2]&0x0f00u);
    /* Same service lookup used by native lm_gle_acb_set_map. A temporary
     * union/unchanged SED alone cannot exclude a pending effective instant. */
    p.map_pending=(uint8_t)(lm_gle_acb_fsm_find_srv(b->lm,0x4b0000u|b->acb)!=NULL);
    /* Halfword MMIO only. The high bit of SED140 is a control bit, not map. */
    const unsigned words[5]={14,15,16,69,70};unsigned nonzero=0;
    for(unsigned n=0;n<5;n++) {
        uint16_t value=s[words[n]];
        if(n==4) value&=0x7fffu;
        p.sed_map[2*n]=(uint8_t)value;p.sed_map[2*n+1]=(uint8_t)(value>>8);nonzero|=value;
    }
    memcpy(p.llcp_map,lm+95,10);uint8_t expected[10]={0};
    lm_gle_acb_llcp_map_to_sed_map(p.llcp_map,expected);
    if(!nonzero || memcmp(expected,p.sed_map,10)) { return AUDIO_E_BUSY; }
    *out=p;return AUDIO_OK;
}

#ifdef WS63_AUDIO_PARENT_PROTECTION_PROBE
/* Task-only diagnostic. Read just the two public control masks, never the
 * surrounding descriptor. Neither an authentication nor an admission API. */
audio_result ws63_native_parent_control(uint16_t acb,uint32_t generation,
    uint16_t *protection,uint16_t *selector)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!protection || !selector || !generation || protection==selector)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=NULL;
    audio_result r=parent_binding(acb,generation,&b);
    if(r==AUDIO_OK) {
        uint32_t off=(uint32_t)g_em_comm_sed_offset+196u*b->acb;
        if((off&1u) || off>g_em_size || g_em_size-off<196u)r=AUDIO_E_STATE;
        else {
            const volatile uint16_t *s=(const volatile uint16_t *)(EM_BASE+off);
            uint16_t p=s[2]&0xf00u,a=s[7]&0x3c00u;
            if(p!=(s[2]&0xf00u) || a!=(s[7]&0x3c00u))r=AUDIO_E_BUSY;
            else {*protection=p;*selector=a;}
        }
    }
    osal_irq_restore(k);return r;
}
#endif
audio_result ws63_native_llcp_parent(uint16_t acb,uint32_t generation,ws63_iob_parent *out)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(!out || !generation) return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=NULL;
    audio_result r=parent_binding(acb,generation,&b);
    if(r==AUDIO_OK) r=snapshot_locked(b,out);
    osal_irq_restore(k);return r;
}

audio_result ws63_native_llcp_parent_validate(const ws63_iob_parent *p,audio_radio_reference *current)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(!p || !current) return AUDIO_E_ARGUMENT;
    ws63_iob_parent fresh;
    audio_result r=ws63_native_llcp_parent(p->acb,p->reference.generation,&fresh);
    if(r!=AUDIO_OK) return r;
    if(p->reference.role!=fresh.reference.role || p->reference.interval_ticks!=fresh.reference.interval_ticks ||
       p->timeout_native!=fresh.timeout_native || p->duration_88_ticks!=fresh.duration_88_ticks ||
       p->duration_92_ticks!=fresh.duration_92_ticks || p->address_type!=fresh.address_type ||
       p->protection!=fresh.protection || p->map_pending!=fresh.map_pending ||
       memcmp(p->peer,fresh.peer,6) || memcmp(p->llcp_map,fresh.llcp_map,10) ||
       memcmp(p->sed_map,fresh.sed_map,10)) return AUDIO_E_STALE;
    *current=fresh.reference;return AUDIO_OK;
}

/* Caller holds IRQ exclusion. Unlike live(), this never touches Host state. */
static int controller_live(binding *b)
{
    if(!b)return 0;
    unsigned reason=0;uint8_t observed=255;
    if(b->dead)reason=WS63_PARENT_LIVE_DEAD;
    else if(b->closing)reason=WS63_PARENT_LIVE_CLOSING;
    else if(b->fault)reason=WS63_PARENT_LIVE_FAULT;
    else if(evt_task_comm_env_get(b->acb)!=b->env)reason=WS63_PARENT_LIVE_EVENT;
    else if(lm_comm_get_desc_env(b->acb)!=b->lm)reason=WS63_PARENT_LIVE_LM;
    else if((observed=em_get_sed_type(b->acb))!=7)reason=WS63_PARENT_LIVE_SED;
    else if((observed=((const uint8_t *)b->env)[46])!=b->role)reason=WS63_PARENT_LIVE_ROLE;
    if(!reason)return 1;
    if(!b->first_controller_failure.seen) {
        b->first_controller_failure=(ws63_parent_live_failure){.generation=b->generation,
            .binding_fault=b->fault,.acb=b->acb,.seen=1,.reason=(uint8_t)reason,
            .dead=b->dead,.closing=b->closing,.role=b->role,.observed=observed,
            .in_irq=(uint8_t)(osal_in_interrupt()!=0)};
    }
    return 0;
}
audio_result ws63_native_llcp_parent_failure(uint16_t acb,uint32_t generation,ws63_parent_live_failure *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_OK;
    if(!b)r=AUDIO_E_STATE;
    else if(b->generation!=generation)r=AUDIO_E_STALE;
    else if(b->owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(!b->first_controller_failure.seen)r=AUDIO_E_BUSY;
    if(r==AUDIO_OK)*out=b->first_controller_failure;
    osal_irq_restore(k);return r;
}
audio_result ws63_native_llcp_initial_map_request(uint16_t acb,uint32_t generation)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_OK;
    if(!b)r=AUDIO_E_STATE;
    else if(b->owner!=osal_get_current_tid() || polling || b->polling)r=AUDIO_E_CONTEXT;
    else if(b->generation!=generation)r=AUDIO_E_STALE;
    else if(b->closing || b->fault || !live(b))r=AUDIO_E_STATE;
    else if(b->map.fault || b->timeline.fault)r=b->map.fault?b->map.fault:b->timeline.fault;
    else if(!b->role) {
        ws63_initial_map_status *s=&b->initial_refresh;
        s->generation=generation;s->role=b->role;
        if(!b->timeline.count && !b->map.revision && !s->requested) {
            s->enabled=1;s->requested_us=uapi_tcxo_get_us();
            /* Native zero-payload message: allocation/send result is explicit.
             * Ownership transfers to the existing parent FSM, not a new queue.
             * This payload has no old map, key, application or child identity. */
            int sent=fsm_send_basic_msg(0x1f0000u|acb,0x1f0000u|acb,0xb007fu);
            s->send_result=sent;
            if(sent) {s->enabled=0;r=AUDIO_E_RESOURCE;}
            else {s->requested=1;s->requests=1;}
        }
    }
    osal_irq_restore(key);return r;
}
audio_result ws63_native_llcp_initial_map_read(uint16_t acb,uint32_t generation,ws63_initial_map_status *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !out)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_OK;
    if(!b)r=AUDIO_E_STATE;
    else if(b->owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(b->generation!=generation)r=AUDIO_E_STALE;
    else {*out=b->initial_refresh;out->generation=generation;out->role=b->role;}
    osal_irq_restore(key);return r;
}
static void initial_count(ws63_initial_map_status *s,uint32_t *count)
{ if(*count!=UINT32_MAX)++*count;else s->saturated=1; }
uint32_t ws63_native_llcp_initial_map_enter(uint16_t acb,void *lm,const void *message)
{
    unsigned key=osal_irq_lock();
    if(initial_scope.depth==UINT32_MAX){osal_irq_restore(key);return 0;}
    uint32_t depth=++initial_scope.depth;
    if(depth==1) {
        initial_scope.generation=0;initial_scope.compared=initial_scope.forced=0;
        binding *b=find(acb);const uint8_t *m=message;
        if(!osal_in_interrupt() && controller_live(b) && !b->role && b->lm==lm &&
           b->initial_refresh.enabled && !b->timeline.count && !b->map.revision && !b->open_map.held &&
           !b->timeline.fault && !b->map.fault && m && u32(m+4)==0xb007fu &&
           u32(m+12)==(0x1f0000u|acb) && ((const uint8_t *)lm)[52]==0 &&
           !memcmp((const uint8_t *)lm+69,b->peer,6)) {
            initial_scope.generation=b->generation;initial_scope.acb=acb;initial_scope.task=osal_get_current_tid();
            initial_count(&b->initial_refresh,&b->initial_refresh.actions);
        }
    }
    osal_irq_restore(key);return depth;
}
int ws63_native_llcp_initial_map_compare(const void *current,const void *candidate,size_t length,int result)
{
    unsigned key=osal_irq_lock();binding *b=find(initial_scope.acb);
    if(initial_scope.depth==1 && initial_scope.generation && !initial_scope.compared && !osal_in_interrupt() &&
       initial_scope.task==osal_get_current_tid() && controller_live(b) &&
       b->generation==initial_scope.generation && b->initial_refresh.enabled && !b->role &&
       !b->timeline.count && !b->map.revision && !b->map.fault && !b->timeline.fault &&
       !b->open_map.held && length==10 && current==(const uint8_t *)b->lm+95 && candidate &&
       !lm_gle_acb_fsm_find_srv(b->lm,0x4b0000u|b->acb)) {
        initial_scope.compared=1;
        initial_count(&b->initial_refresh,&b->initial_refresh.comparisons);
        if(result==0) {
            const uint8_t *p=candidate;unsigned count=0;
            for(unsigned n=0;n<10;n++)for(unsigned bit=0;bit<8;bit++)count+=(p[n]>>bit)&1u;
            if(!(p[0]&1u) && !(p[2]&0x40u) && !(p[9]&0xc0u) && count>=2) {
                initial_count(&b->initial_refresh,&b->initial_refresh.forced);initial_scope.forced=1;result=1;
            }
        }
    }
    osal_irq_restore(key);return result;
}
void ws63_native_llcp_initial_map_leave(uint32_t scope,int result)
{
    unsigned key=osal_irq_lock();
    if(scope && scope==initial_scope.depth) {
        if(scope==1) {
            binding *b=find(initial_scope.acb);
            if(b && initial_scope.generation && b->generation==initial_scope.generation) {
                b->initial_refresh.native_result=result;b->initial_refresh.handled_us=uapi_tcxo_get_us();
                if(result==2) {
                    initial_count(&b->initial_refresh,&b->initial_refresh.forwarded);
                    if(initial_scope.forced)initial_count(&b->initial_refresh,&b->initial_refresh.forced_forwarded);
                }
            }
            initial_scope.generation=0;
        }
        --initial_scope.depth;
    }
    osal_irq_restore(key);
}
int ws63_native_llcp_parent_alive(uint16_t acb,uint32_t generation)
{
    unsigned k=osal_irq_lock();binding *b=find(acb);
    int alive=b && b->generation==generation && controller_live(b);
    osal_irq_restore(k);return alive;
}
static void map_tx_cursor(const binding *b,ws63_map_tx_cursor *out)
{
    *out=(ws63_map_tx_cursor){0};
    ws63_native_map_tx_cursor(b->env,out);
    if(out->valid && !b->reference_invalid) {
        out->reference=b->reference.sequence;
        out->returned=b->reference.event_count;
    }
}

void ws63_native_llcp_map_tx_refreshed(uint16_t acb,void *env,uintptr_t token,uint32_t instant,uint16_t payload)
{
    binding *b=find(acb); /* same IRQ exclusion and validation as map publication */
    if(!b || b->role || b->env!=env || !controller_live(b) || b->map_token!=token || b->map.instant!=instant ||
       b->map.fault || b->map_record_result!=AUDIO_OK || !(b->map_ack_path.refresh_paths&WS63_MAP_REFRESHED_EM))return;
    map_tx_cursor(b,&b->map_tx_refresh);
    if(b->map_tx_refresh.valid)b->map_tx_refresh.payload=payload;
}

/* Use only observations and the owned binding at the rejecting boundary.
 * Callers with a missing, stale or retired parent pass no binding. */
static __attribute__((noinline,cold)) void event_map_rejected(ws63_event_map_reject *fault,
    const binding *b,uint8_t stage,uint64_t checked,const ws63_radio_event_time *time)
{
    if(!fault)return;
    memset(fault,0,sizeof(*fault));
    fault->stage=stage;fault->checked_us=checked;
    if(!b)return;
    const uint8_t *env=b->env;
    fault->reference_us=b->reference.observed_us;
    fault->reference_sequence=b->reference.sequence;
    fault->reference_interval=b->reference.interval_ticks;
    fault->live_interval=u32(env+84);
    fault->reference_invalid=b->reference_invalid;
    fault->t_reference_valid=(uint8_t)(b->role && env[103]);
    if(!b->role && b->map.revision) {
        fault->ack_revision=b->map.revision;fault->ack_instant=b->map.instant;
        fault->ack_path=b->map_ack_path;fault->ack_approved=b->map.approved;
        if(stage==WS63_MAP_REJECT_TIMELINE && !b->map.approved) {
            ws63_native_map_txpd_snapshot(env,b->map.instant,b->map.new_map,&fault->txpd);
            map_tx_cursor(b,&fault->tx_now);
            if(b->map_tx_refresh.valid)fault->tx_refresh=b->map_tx_refresh;
        }
    }
    if(time) {fault->remote_begin=time->remote;fault->remote_valid=1;}
    const audio_map_timeline *t=&b->timeline;
    fault->timeline_fault=t->fault;fault->count=t->count;fault->truncated=t->truncated;
    if(t->count) {
        fault->oldest_instant=t->entries[0].instant;
        fault->latest_revision=t->entries[t->count-1u].revision;
        fault->timeline_latest_us=t->entries[t->count-1u].observed_us;
    }
}
/* Both public readers check inputs and hold IRQ exclusion before borrowing b. */
static __attribute__((noinline)) audio_result WS63_NATIVE_PREP_TEXT event_time_locked(binding *b,uint32_t generation,
    audio_radio_instant local,ws63_radio_event_time *out,ws63_event_map_reject *reject)
{
    if(!b || b->generation!=generation || !controller_live(b)) {
        event_map_rejected(reject,NULL,WS63_MAP_REJECT_PARENT,0,NULL);
        return b && b->generation!=generation?AUDIO_E_STALE:AUDIO_E_STATE;
    }
    uint64_t now=uapi_tcxo_get_us();
    audio_radio_reference reference;
    audio_result result=reference_locked_at(b,now,&reference);
    if(result!=AUDIO_OK) {
        event_map_rejected(reject,b,WS63_MAP_REJECT_REFERENCE,now,NULL);
        return result;
    }
    ws63_radio_event_time value={0};
    result=audio_radio_unproject(&reference,generation,now,local,&value.remote);
    if(result!=AUDIO_OK) {
        event_map_rejected(reject,b,WS63_MAP_REJECT_PROJECTION,now,NULL);
        return result;
    }
    value.reference_sequence=reference.sequence;
    value.reference_age_us=now-reference.observed_us;
    *out=value;return AUDIO_OK;
}
static int event_time_arguments(uint32_t generation,audio_radio_instant local,const void *out)
{
    return out && generation && local.coarse<=AUDIO_RADIO_MASK && local.fine_us<AUDIO_RADIO_TICK_US;
}
audio_result WS63_NATIVE_PREP_TEXT ws63_native_llcp_event_time(uint16_t acb,uint32_t generation,
    audio_radio_instant local,ws63_radio_event_time *out)
{
    if(!event_time_arguments(generation,local,out))return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();
    audio_result result=event_time_locked(find(acb),generation,local,out,NULL);
    osal_irq_restore(k);return result;
}

static binding *acb_rx_parent(void *env,uint16_t acb)
{
    binding *b=find(acb);
    return b && b->env==env && b->role==1 && !b->dead && !b->closing && !b->fault &&
           evt_task_comm_env_get(acb)==env?b:NULL;
}

/* Both native batch callers supply the number of RX descriptors to consume.
 * Read only the existing statistics around the real batch. A discrepancy
 * (including multiple writers) is reported without reclassifying packets. */
void evt_task_gle_acb_recv_data_isr(void *env,uint8_t count)
{
    const uint8_t *e=env;
    if(!e || !count || e[46]!=1) {
        native_evt_task_gle_acb_recv_data_isr(env,count);return;
    }
    unsigned k=osal_irq_lock();
    const uint16_t acb=u16(e+44);
    const binding *b=acb_rx_parent(env,acb);
    if(!b) {
        osal_irq_restore(k);native_evt_task_gle_acb_recv_data_isr(env,count);return;
    }
    const uint32_t generation=b->generation;
    const uint16_t event=u16(e+116);
    const uint16_t clean=u16(e+136),early=u16(e+138),error=u16(e+142);
    osal_irq_restore(k);
    native_evt_task_gle_acb_recv_data_isr(env,count);
    k=osal_irq_lock();
    b=acb_rx_parent(env,acb);
    if(b && b->generation==generation && u16(e+116)==event) {
        ws63_acb_rx_batches *s=&parent_acb_rx_batches[b-links];
        uint32_t seq=s->sequence;
        if(seq!=UINT32_MAX-1u) {
            uint32_t good=(uint16_t)(u16(e+136)-clean);
            uint32_t ignored=(uint16_t)(u16(e+138)-early),bad=(uint16_t)(u16(e+142)-error);
            s->sequence=seq+1u;
            __atomic_thread_fence(__ATOMIC_RELEASE);
            if(s->generation!=generation) {
                s->generation=generation;s->batches=s->descriptors=s->clean=s->early=s->error=s->unclassified=0;
            }
            if(s->descriptors>UINT32_MAX-count) {
                __atomic_thread_fence(__ATOMIC_RELEASE);
                s->sequence=UINT32_MAX-1u;
                osal_irq_restore(k);return;
            }
            s->acb=acb;s->event=event;s->reference=b->reference.sequence;
            ++s->batches;s->descriptors+=count;s->last_descriptors=count;
            s->last_clean=good;s->last_early=ignored;s->last_error=bad;
            if(good+ignored+bad==count) {
                s->clean+=good;s->early+=ignored;s->error+=bad;
            } else s->unclassified+=count;
            __atomic_thread_fence(__ATOMIC_RELEASE);
            s->sequence=seq+2u;
        }
    }
    osal_irq_restore(k);
}

static void map_rx_note(const binding *b,const uint8_t *map,uint32_t instant,uint8_t stage,uint8_t phase)
{
    if(instant>AUDIO_RADIO_MASK)return;
    ws63_map_rx_history *history=&parent_map_rx_journal[b-links];
    uint32_t sequence=history->sequence;
    if(sequence==UINT32_MAX-1u)return;
    ws63_map_rx_record *record=&history->records[(sequence/2u)%WS63_MAP_RX_RECORDS];
    history->sequence=sequence+1u;
    __atomic_thread_fence(__ATOMIC_RELEASE);
    record->ordinal=sequence/2u+1u;record->generation=b->generation;record->instant=instant;
    record->reference=b->reference.sequence;record->acb=b->acb;record->event=b->reference.event_count;
    memcpy(record->map,map,sizeof(record->map));record->stage=stage;record->phase=phase;
    __atomic_thread_fence(__ATOMIC_RELEASE);
    history->sequence=sequence+2u;
}

void ws63_native_llcp_map_rx_action(uint16_t acb,const void *env,const void *lm,const uint8_t *packet)
{
    const binding *b=find(acb);
    if(b && b->role==1 && !b->dead && !b->closing && !b->fault && b->env==env && b->lm==lm &&
       evt_task_comm_env_get(acb)==env && ((const uint8_t *)env)[46]==1 &&
       u16(packet)==WS63_MAP_IND && packet[2]==WS63_MAP_IND_BYTES-3)
        map_rx_note(b,packet+3,u32(packet+13),WS63_MAP_RX_ACTION,0);
}

void ws63_native_llcp_map_tx_ack(void *env,uint16_t acb,const volatile uint8_t *p,size_t available)
{
    unsigned k=osal_irq_lock();binding *b=find(acb);
    if(b && !b->role && !b->dead && !b->closing && !b->fault && b->env==env && b->map.revision &&
       evt_task_comm_env_get(acb)==env && lm_comm_get_desc_env(acb)==b->lm) {
        /* Native CONFIRM routing uses the TXPD's PDU. Correlate against the
         * actual refreshed instant, not the service's initial instant. */
        int match=p && available>=WS63_MAP_IND_BYTES && p[0]==WS63_MAP_IND && !p[1];
        if(match) {
            uint32_t instant=p[13]|((uint32_t)p[14]<<8)|((uint32_t)p[15]<<16)|((uint32_t)p[16]<<24);
            match=instant==b->map.instant;
            for(unsigned i=0;match && i<sizeof(b->map.new_map);i++)match=p[i+3]==b->map.new_map[i];
        }
        if(match) {
            if(!b->map_ack_path.tx_seen) {
                b->map_ack_path.tx_reference=b->reference.sequence;
                b->map_ack_path.tx_seen=1;
            }
        } else if(b->map_ack_path.unmatched_tx!=UINT16_MAX)++b->map_ack_path.unmatched_tx;
    }
    osal_irq_restore(k);
}

void ws63_native_llcp_map_ack_action(uint16_t acb,void *env,void *lm,uintptr_t token,uint8_t action)
{
    unsigned k=osal_irq_lock();binding *b=find(acb);
    if(b && !b->role && !b->dead && !b->closing && !b->fault && b->env==env && b->lm==lm &&
       token && token==b->map_token && !b->map_ack_path.action &&
       (action==WS63_MAP_ACK_BEFORE_INSTANT || action==WS63_MAP_ACK_AFTER_INSTANT)) {
        b->map_ack_path.action_reference=b->reference.sequence;
        b->map_ack_path.action=action;
    }
    osal_irq_restore(k);
}

void ws63_native_llcp_map_record(uint16_t acb,void *env,void *lm,uintptr_t token,
    ws63_map_phase phase,uint32_t instant,const uint8_t *old_map,const uint8_t *new_map,int approved)
{
    unsigned refresh_path=0;
    if(phase==WS63_MAP_REFRESH_EM) {
        refresh_path=WS63_MAP_REFRESHED_EM;
        phase=WS63_MAP_REFRESH;
    } else if(phase==WS63_MAP_REFRESH)refresh_path=WS63_MAP_REFRESHED_QUEUE;
    unsigned k=osal_irq_lock();binding *b=find(acb);
    if(!controller_live(b) || b->env!=env || b->lm!=lm) { osal_irq_restore(k);return; }
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(b->update_map.held && phase==WS63_MAP_QUEUED) {
        open_count(&b->update_map,&b->update_map.map_queued_held);
        b->update_map.fault=b->fault=AUDIO_E_STATE; /* unexpected producer bypass */
    }
#endif
    if(b->open_map.held && phase==WS63_MAP_QUEUED) {
        open_count(&b->open_map,&b->open_map.map_queued_held);
        b->open_map.parent_table=u32((const uint8_t *)lm+12);
        b->open_map.parent_state=u16((const uint8_t *)lm+18);
    }
    ws63_native_map_snapshot *m=&b->map;
    if(phase==WS63_MAP_FAILED) { ++m->failed;m->fault=b->timeline.fault=AUDIO_E_DATA;osal_irq_restore(k);return; }
    int starts=phase==WS63_MAP_QUEUED || phase==WS63_MAP_LATE ||
        (!m->revision && phase!=WS63_MAP_ACK);
    if(!old_map || !new_map || !token || phase>WS63_MAP_FAILED ||
       (phase!=WS63_MAP_ACK && instant>AUDIO_RADIO_MASK) ||
       (!starts && (b->map_token!=token || memcmp(m->new_map,new_map,10)))) {
        ++m->failed;m->fault=b->timeline.fault=AUDIO_E_DATA;osal_irq_restore(k);return;
    }
    if(starts) {
        if(m->revision==UINT32_MAX) { ++m->failed;m->fault=AUDIO_E_RESOURCE;osal_irq_restore(k);return; }
        m->generation=b->generation;++m->revision;b->map_token=token;
        m->seen_pre=m->seen_effective=0;m->fault=AUDIO_OK;
        memcpy(m->old_map,old_map,10);memcpy(m->new_map,new_map,10);
    }
    if(starts || (phase!=WS63_MAP_ACK && m->instant!=instant)) {
        memset(&b->map_ack_path,0,sizeof(b->map_ack_path));
        b->map_tx_refresh.valid=0;
    }
    if(phase!=WS63_MAP_ACK) m->instant=instant;
    m->approved=(uint8_t)(approved!=0);
    switch(phase) {
    case WS63_MAP_QUEUED:++m->queued;break;
    case WS63_MAP_REFRESH:++m->refreshed;break;
    case WS63_MAP_PRE:++m->pre;m->seen_pre=1;break;
    case WS63_MAP_EFFECTIVE:++m->effective;m->seen_effective=1;break;
    case WS63_MAP_ACK:++m->acked;break;
    case WS63_MAP_LATE:++m->late;break;
    default:break;
    }
    uint64_t now=uapi_tcxo_get_us();audio_radio_reference ref;
    audio_result checked=reference_locked_at(b,now,&ref);
    b->map_check_us=now;b->map_reference_result=checked;
    b->map_check_valid=1;b->map_phase=(uint8_t)phase;
    uint32_t forward=checked==AUDIO_OK?(m->instant-ref.remote_tick)&AUDIO_RADIO_MASK:0;
    if(checked!=AUDIO_OK || (forward>8000u && forward<(1u<<30)-8000u)) {
        b->timeline.fault=checked!=AUDIO_OK?checked:AUDIO_E_STALE;
        b->map_record_result=b->timeline.fault;
    } else {
        audio_map_transition entry={.observed_us=now,.revision=m->revision,.instant=m->instant,
            .approved=m->approved,.settled=(uint8_t)(m->seen_effective || phase==WS63_MAP_LATE)};
        memcpy(entry.old_map,m->old_map,10);memcpy(entry.new_map,m->new_map,10);
        b->map_record_result=audio_map_record(&b->timeline,&entry);
        if(b->map_record_result==AUDIO_OK) {
            if(b->role==1 && m->approved && (phase==WS63_MAP_EFFECTIVE || phase==WS63_MAP_LATE))
                map_rx_note(b,m->new_map,m->instant,WS63_MAP_RX_SETTLED,(uint8_t)phase);
            b->map_ack_path.refresh_paths|=(uint8_t)refresh_path;
            if(!b->recent_count || b->recent[b->recent_count-1u].revision!=m->revision) {
                if(b->recent_count==AUDIO_MAP_HISTORY) {
                    memmove(b->recent,b->recent+1,(AUDIO_MAP_HISTORY-1u)*sizeof(b->recent[0]));--b->recent_count;
                }
                ++b->recent_count;
            }
            b->recent[b->recent_count-1u]=*m;
        }
    }
    osal_irq_restore(k);
}
audio_result WS63_NATIVE_PREP_TEXT ws63_native_llcp_event_map(uint16_t acb,uint32_t generation,
    audio_radio_instant local,uint32_t span,ws63_event_map *out,ws63_event_map_reject *reject)
{
    if(!event_time_arguments(generation,local,out) || !span || span>1000000u) {
        event_map_rejected(reject,NULL,WS63_MAP_REJECT_INPUT,0,NULL);
        return AUDIO_E_ARGUMENT;
    }
    unsigned k=osal_irq_lock();binding *b=find(acb);ws63_radio_event_time time;
    audio_result r=event_time_locked(b,generation,local,&time,reject);
    if(r!=AUDIO_OK) {osal_irq_restore(k);return r;}
    if(b->map.fault) {
        event_map_rejected(reject,b,WS63_MAP_REJECT_PARENT_MAP,0,&time);
        r=b->map.fault;osal_irq_restore(k);return r;
    }
    audio_map_selection selection={0};
    uint64_t map_checked_us=0;
    if(b->timeline.count) {
        map_checked_us=uapi_tcxo_get_us();
        r=audio_map_select(&b->timeline,time.remote,span,map_checked_us,&selection);
    } else if(b->timeline.fault) r=b->timeline.fault;
    else if(memcmp(b->initial_map,(uint8_t *)b->lm+95,10)) r=AUDIO_E_DATA;
    else memcpy(selection.map,b->initial_map,10);
    if(r!=AUDIO_OK)event_map_rejected(reject,b,WS63_MAP_REJECT_TIMELINE,map_checked_us,&time);
    if(r==AUDIO_OK) {
        ws63_event_map result={.remote_begin=time.remote,.revision=selection.revision,
            .instant=selection.instant,.reference_sequence=time.reference_sequence,.reference_age_us=time.reference_age_us};
        const uint8_t *wire=b->event_map_conversion.wire;
        /* Byte-aligned fields: use fixed-size safe loads, avoiding the
         * generic libc byte loop in the unchanged-map IRQ path. */
        if(b->event_map_conversion.valid && u32(wire)==u32(selection.map) &&
           u32(wire+4)==u32(selection.map+4) && u16(wire+8)==u16(selection.map+8)) {
            memcpy(result.sed_map,b->event_map_conversion.sed,10);
        } else {
            lm_gle_acb_llcp_map_to_sed_map(selection.map,result.sed_map);
            unsigned any=0;for(unsigned n=0;n<10;n++) any|=result.sed_map[n];
            if(!any || (result.sed_map[9]&0xf0u)) {
                r=AUDIO_E_DATA;event_map_rejected(reject,b,WS63_MAP_REJECT_CONVERSION,0,&time);
            }
            else {
                memcpy(b->event_map_conversion.wire,selection.map,10);
                memcpy(b->event_map_conversion.sed,result.sed_map,10);
                b->event_map_conversion.valid=1;
            }
        }
        if(r==AUDIO_OK)*out=result;
    }
    osal_irq_restore(k);return r;
}
audio_result ws63_native_llcp_map_snapshot(uint16_t acb,uint32_t generation,ws63_native_map_snapshot *out)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(!out || !generation) return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=NULL;
    audio_result r=parent_binding(acb,generation,&b);
    if(r==AUDIO_OK) {
        if(b->map.fault) r=b->map.fault;
        else if(!b->map.revision) r=AUDIO_E_BUSY;
        else *out=b->map;
    }
    osal_irq_restore(k);return r;
}
audio_result ws63_native_llcp_map_witness(uint16_t acb,uint32_t generation,const ws63_event_map *selected,
    ws63_native_map_snapshot *snapshot,audio_map_transition *transition)
{
    if(!generation || !selected || !snapshot || !transition || !selected->revision)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_OK;
    if(!controller_live(b))r=AUDIO_E_STATE;
    else if(b->generation!=generation)r=AUDIO_E_STALE;
    const ws63_native_map_snapshot *m=NULL;const audio_map_transition *t=NULL;
    if(r==AUDIO_OK) {
        for(unsigned i=0;i<b->recent_count;i++)if(b->recent[i].revision==selected->revision)m=&b->recent[i];
        for(unsigned i=0;i<b->timeline.count;i++)if(b->timeline.entries[i].revision==selected->revision)t=&b->timeline.entries[i];
        if(!m || !t)r=AUDIO_E_STALE;
        else if(m->generation!=generation || m->fault || b->timeline.fault ||
            m->instant!=selected->instant || m->instant!=t->instant || !m->approved || !t->approved || !t->settled ||
            memcmp(m->old_map,t->old_map,10) || memcmp(m->new_map,t->new_map,10))r=AUDIO_E_DATA;
        else {
            uint8_t converted[10];lm_gle_acb_llcp_map_to_sed_map(t->new_map,converted);
            if(memcmp(converted,selected->sed_map,10))r=AUDIO_E_DATA;
        }
    }
    if(r==AUDIO_OK){*snapshot=*m;*transition=*t;}
    osal_irq_restore(k);return r;
}
static audio_result first_map_ready(binding *b)
{
    if(b->map.fault)return b->map.fault;
    if(b->timeline.fault)return b->timeline.fault;
    if(!b->timeline.count || !b->map.revision)return AUDIO_E_BUSY;
    if(b->timeline.truncated)return AUDIO_E_STALE;
    if(lm_gle_acb_fsm_find_srv(b->lm,0x4b0000u|b->acb))return AUDIO_E_BUSY;
    const audio_map_transition *last=&b->timeline.entries[b->timeline.count-1u];
    if(last->revision!=b->map.revision || last->instant!=b->map.instant)return AUDIO_E_STALE;
    if(!last->approved || !last->settled || !b->map.approved)return AUDIO_E_BUSY;
    if(memcmp(last->new_map,(const uint8_t *)b->lm+95,10))return AUDIO_E_BUSY;
    /* A late-path record can precede native set_map's SED write. Its accepted
     * instant is not by itself an installation fence. Confirm actual parent
     * SED halfwords under the same exclusion before trusting this head. */
    uint32_t offset=(uint32_t)g_em_comm_sed_offset+196u*b->acb;
    if((offset&1u) || offset>g_em_size || g_em_size-offset<196u)return AUDIO_E_STATE;
    const volatile uint16_t *sed=(const volatile uint16_t *)(EM_BASE+offset);
    uint8_t expected[10]={0};lm_gle_acb_llcp_map_to_sed_map(last->new_map,expected);
    const unsigned words[5]={14,15,16,69,70};
    for(unsigned n=0;n<5;n++)if((sed[words[n]]&(n==4?0x7fffu:0xffffu))!=u16(expected+2*n))return AUDIO_E_BUSY;
    return AUDIO_OK;
}
audio_result ws63_native_llcp_open_probe(uint16_t acb,uint32_t generation,ws63_open_map_probe *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_OK;
    if(!b)r=AUDIO_E_STATE;
    else if(b->owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(b->generation!=generation)r=AUDIO_E_STALE;
    if(r==AUDIO_OK) {
        /* No parent_binding(): it intentionally refuses some faults that this
         * evidence must preserve. live() checks identities BEFORE dereference. */
        memset(out,0,sizeof(*out));out->captured_us=uapi_tcxo_get_us();
        out->generation=generation;out->acb=acb;out->role=b->role;
        out->dead=b->dead;out->closing=b->closing;out->live=(uint8_t)live(b);
        out->binding_fault=b->fault;out->map_fault=b->map.fault;
        out->timeline_fault=b->timeline.fault;out->revision=b->map.revision;out->instant=b->map.instant;
        out->count=b->timeline.count;out->truncated=b->timeline.truncated;out->approved=b->map.approved;
        if(b->timeline.count)out->settled=b->timeline.entries[b->timeline.count-1u].settled;
        out->reference_us=b->reference.observed_us;out->reference_sequence=b->reference.sequence;
        out->reference_invalid=b->reference_invalid;out->tx_pending=b->tx_pending;
        out->tx_acked=b->tx_acked;out->lease=b->lease;out->ingress=(uint8_t)b->used;
        out->open_held=b->open_map.held;out->map_check_us=b->map_check_us;
        out->map_reference_result=b->map_reference_result;out->map_record_result=b->map_record_result;
        out->map_check_valid=b->map_check_valid;out->map_phase=b->map_phase;
        out->map_queued=b->map.queued;out->map_acked=b->map.acked;out->map_late=b->map.late;out->map_failed=b->map.failed;
        out->ready=AUDIO_E_STATE;
        if(out->live) {
            out->map_pending=lm_gle_acb_fsm_find_srv(b->lm,0x4b0000u|acb)!=NULL;
            memcpy(out->lm_map,(const uint8_t *)b->lm+95,10);
            uint32_t offset=(uint32_t)g_em_comm_sed_offset+196u*acb;
            if(!(offset&1u) && offset<=g_em_size && g_em_size-offset>=196u) {
                const volatile uint16_t *sed=(const volatile uint16_t *)(EM_BASE+offset);
                const unsigned words[5]={14,15,16,69,70};
                for(unsigned i=0;i<5;i++) {
                    uint16_t v=sed[words[i]]&(i==4?0x7fffu:0xffffu);
                    out->sed_map[2*i]=(uint8_t)v;out->sed_map[2*i+1u]=(uint8_t)(v>>8);
                }
                out->sed_valid=1;
            }
            out->ready=first_map_ready(b);
        }
    }
    osal_irq_restore(k);return r;
}
audio_result ws63_native_llcp_first_map(uint16_t acb,uint32_t generation,
    audio_radio_instant local,uint32_t span,ws63_first_map *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !out || !span)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=NULL;audio_result r=parent_binding(acb,generation,&b);
    if(r==AUDIO_OK)r=first_map_ready(b);
    ws63_event_map map;
    if(r==AUDIO_OK)r=ws63_native_llcp_event_map(acb,generation,local,span,&map,NULL);
    if(r==AUDIO_OK) {
        const audio_map_transition *selected=NULL;
        for(unsigned i=0;i<b->timeline.count;i++)if(b->timeline.entries[i].revision==map.revision)selected=&b->timeline.entries[i];
        if(!selected || selected->instant!=map.instant)r=AUDIO_E_STALE;
        else if(!selected->approved || !selected->settled)r=AUDIO_E_BUSY;
        else {
            ws63_first_map value={.generation=generation,.acb=acb,.head_revision=b->map.revision,
                .revision=map.revision,.instant=map.instant,.span_us=span,.local_begin=local,
                .remote_begin=map.remote_begin,.reference_sequence=map.reference_sequence,
                .reference_age_us=map.reference_age_us,.valid=1};
            memcpy(value.sed_map,map.sed_map,10);*out=value;
        }
    }
    osal_irq_restore(k);return r;
}
audio_result ws63_native_llcp_first_map_check(uint16_t acb,uint32_t generation,
    const ws63_first_map *first,const ws63_event_map *map)
{
    if(!first || !map || first->valid!=1 || !generation)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_OK;
    if(!controller_live(b))r=AUDIO_E_STATE;
    else if(b->generation!=generation || first->generation!=generation || first->acb!=acb)r=AUDIO_E_STALE;
    else r=first_map_ready(b);
    if(r==AUDIO_OK && (b->map.revision!=first->head_revision || map->revision!=first->revision ||
       map->instant!=first->instant || memcmp(map->sed_map,first->sed_map,10)))r=AUDIO_E_STALE;
    osal_irq_restore(k);return r;
}
static void parent_guard_step(ws63_parent_guard_trace *d,unsigned step)
{ if(d)d->step=(uint8_t)step; }
static audio_result WS63_NATIVE_PREP_TEXT parent_guard(const ws63_iob_parent *p,const ws63_first_map *first,
    audio_radio_reference *out,ws63_parent_guard_trace *d)
{
    if(d){memset(d,0,sizeof(*d));d->observed=1;d->connection_fsm=d->map_fsm=2;
        d->step=WS63_PARENT_GUARD_ARGUMENT;d->result=AUDIO_E_ARGUMENT;}
    if(!p || !first || !out || !p->reference.generation || !first->valid || !first->span_us)
        return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=find(p->acb);audio_result r=AUDIO_OK;
    if(d) {
        d->sampled_us=uapi_tcxo_get_us();d->acb=p->acb;
        d->first_head=first->head_revision;d->first_revision=first->revision;d->first_instant=first->instant;
        d->local_tick=first->local_begin.coarse;d->local_fine=first->local_begin.fine_us;d->span_us=first->span_us;
        memcpy(d->expected_map,first->sed_map,10);
    }
    parent_guard_step(d,WS63_PARENT_GUARD_LIVE);
    if(!controller_live(b))r=AUDIO_E_STATE;
    else {
        if(d) {
            d->generation=b->generation;d->head_revision=b->map.revision;d->head_instant=b->map.instant;
            d->approved=b->map.approved;d->truncated=b->timeline.truncated;
            if(b->timeline.count) {
                const audio_map_transition *tail=&b->timeline.entries[b->timeline.count-1u];
                d->tail_revision=tail->revision;d->tail_instant=tail->instant;d->settled=tail->settled;
            }
        }
        parent_guard_step(d,WS63_PARENT_GUARD_IDENTITY);
        if(b->generation!=p->reference.generation || b->role!=p->reference.role ||
           first->generation!=b->generation || first->acb!=p->acb)r=AUDIO_E_STALE;
        else {
            const uint8_t *v=b->env,*lm=b->lm;
            parent_guard_step(d,WS63_PARENT_GUARD_FIELDS);
            if(lm[52]!=b->role || lm[68]!=p->address_type || memcmp(b->peer,p->peer,6) ||
               memcmp(lm+69,p->peer,6) || u32(v+84)!=p->reference.interval_ticks ||
               u16(lm+56)!=p->reference.interval_ticks || u16(v+70)!=p->timeout_native ||
               u32(v+88)!=p->duration_88_ticks || u32(v+92)!=p->duration_92_ticks)r=AUDIO_E_STALE;
            if(r==AUDIO_OK) {
                parent_guard_step(d,WS63_PARENT_GUARD_CAPABILITY);
                if(v[53] || v[54] || v[59]!=1)r=AUDIO_E_UNSUPPORTED;
            }
            if(r==AUDIO_OK) {
                parent_guard_step(d,WS63_PARENT_GUARD_CONNECTION);
                int busy=lm_gle_acb_fsm_find_srv(b->lm,0x490000u|b->acb)!=NULL;
                if(d)d->connection_fsm=(uint8_t)busy;
                if(busy)r=AUDIO_E_BUSY;
            }
            if(r==AUDIO_OK) {
                parent_guard_step(d,WS63_PARENT_GUARD_MAP_FSM);
                int busy=lm_gle_acb_fsm_find_srv(b->lm,0x4b0000u|b->acb)!=NULL;
                if(d)d->map_fsm=(uint8_t)busy;
                if(busy)r=AUDIO_E_BUSY;
            }
            uint32_t offset=(uint32_t)g_em_comm_sed_offset+196u*b->acb;
            if(r==AUDIO_OK) {
                parent_guard_step(d,WS63_PARENT_GUARD_EM);
                if((offset&1u) || offset>g_em_size || g_em_size-offset<196u)r=AUDIO_E_STATE;
            }
            if(r==AUDIO_OK) {
                parent_guard_step(d,WS63_PARENT_GUARD_SECURITY);
                const volatile uint16_t *sed=(const volatile uint16_t *)(EM_BASE+offset);
                if((sed[2]&0x0f00u)!=p->protection)r=AUDIO_E_SECURITY;
            }
        }
    }
    audio_radio_reference reference;ws63_event_map map;
    if(r==AUDIO_OK){parent_guard_step(d,WS63_PARENT_GUARD_REFERENCE);r=reference_locked(b,&reference);}
    if(r==AUDIO_OK) {
        parent_guard_step(d,WS63_PARENT_GUARD_EVENT_MAP);
        r=ws63_native_llcp_event_map(p->acb,b->generation,first->local_begin,first->span_us,&map,NULL);
        if(r==AUDIO_OK && d) {
            d->selected_revision=map.revision;d->selected_instant=map.instant;
            d->remote_tick=map.remote_begin.coarse;d->remote_fine=map.remote_begin.fine_us;d->reference=map.reference_sequence;
            memcpy(d->selected_map,map.sed_map,10);
        }
    }
    if(r==AUDIO_OK){parent_guard_step(d,WS63_PARENT_GUARD_FIRST_MAP);r=ws63_native_llcp_first_map_check(p->acb,b->generation,first,&map);}
    if(r==AUDIO_OK){*out=reference;parent_guard_step(d,WS63_PARENT_GUARD_PASSED);}
    if(d)d->result=r;
    osal_irq_restore(k);return r;
}
audio_result ws63_native_llcp_update_guard(const ws63_iob_parent *p,
    const ws63_first_map *first,audio_radio_reference *out)
{ return parent_guard(p,first,out,NULL); }
audio_result ws63_native_llcp_update_guard_observe(const ws63_iob_parent *p,
    const ws63_first_map *first,audio_radio_reference *out,ws63_parent_guard_trace *d)
{
    if(!d)return AUDIO_E_ARGUMENT;
    return parent_guard(p,first,out,d);
}

audio_result ws63_native_llcp_map_revision(uint16_t acb,uint32_t generation,uint32_t revision,ws63_native_map_snapshot *out)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(!out || !generation) return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=NULL;audio_result r=parent_binding(acb,generation,&b);
    if(r==AUDIO_OK) {
        r=revision?AUDIO_E_STALE:AUDIO_E_BUSY;
        for(unsigned n=0;n<b->recent_count;n++) if(b->recent[n].revision==revision) {
            *out=b->recent[n];r=AUDIO_OK;break;
        }
    }
    osal_irq_restore(k);return r;
}

audio_result ws63_native_llcp_map_transition(uint16_t acb,uint32_t generation,uint32_t revision,audio_map_transition *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out || !generation || !revision)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=NULL;audio_result r=parent_binding(acb,generation,&b);
    if(r==AUDIO_OK) {
        r=AUDIO_E_STALE;
        for(unsigned n=0;n<b->timeline.count;n++)if(b->timeline.entries[n].revision==revision) {
            *out=b->timeline.entries[n];r=AUDIO_OK;break;
        }
    }
    osal_irq_restore(k);return r;
}

audio_result ws63_native_llcp_map_retained(uint16_t acb,uint32_t generation,uint32_t revision,
    ws63_native_map_snapshot *out,audio_map_transition *transition)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !out || (revision && !transition))return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_OK;
    if(!b)r=AUDIO_E_STATE;
    else if(b->owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(b->generation!=generation)r=AUDIO_E_STALE;
    else if(!b->map.revision)r=AUDIO_E_BUSY;
    else if(!revision)*out=b->map;
    else {
        const ws63_native_map_snapshot *m=NULL;const audio_map_transition *t=NULL;
        for(unsigned i=0;i<b->recent_count;i++)if(b->recent[i].revision==revision)m=&b->recent[i];
        for(unsigned i=0;i<b->timeline.count;i++)if(b->timeline.entries[i].revision==revision)t=&b->timeline.entries[i];
        if(!m || !t)r=AUDIO_E_STALE;
        else if(m->instant!=t->instant || memcmp(m->old_map,t->old_map,10) || memcmp(m->new_map,t->new_map,10))r=AUDIO_E_DATA;
        else {*out=*m;*transition=*t;}
    }
    osal_irq_restore(k);return r;
}

void evt_task_gle_acb_recv_llcp(void *env,const uint8_t *p,uint16_t length)
{
    /* Borrowed EM buffer: original RX owner frees its descriptor. Never free
     * or retain this pointer; no allocation or application call in this path. */
    unsigned k=osal_irq_lock();
    if(!env || !p || length<3) {
#if defined(WS63_AUDIO_QUERY_VENDOR_CONTEXT) && defined(WS63_AUDIO_QUERY_NATIVE_OPEN)
        if(env)for(unsigned n=0;n<LINKS;n++)if(links[n].active && links[n].env==env)
            (void)vendor_map_entry(&links[n],env,p,length,0);
#endif
        ++stats.invalid;osal_irq_restore(k);return;
    }
    uint16_t op=u16(p);
    uint16_t acb=u16((uint8_t *)env+44);binding *b=find(acb);
#if defined(WS63_AUDIO_QUERY_VENDOR_CONTEXT) && defined(WS63_AUDIO_QUERY_NATIVE_OPEN)
    ws63_vendor_map_rx *map_entry=vendor_map_entry(b,env,p,length,op);
#endif
    int rejection=((op==3 && length==6) || (op==0x0c && length==5)) && iso(u16(p+3)) && b;
    if(!iso(op) && !rejection) {
        if(op==WS63_MAP_IND && length==WS63_MAP_IND_BYTES && p[2]==WS63_MAP_IND_BYTES-3 &&
           b && b->role==1 && !b->dead && !b->closing && !b->fault &&
           b->env==env && ((const uint8_t *)env)[46]==1)
            map_rx_note(b,p+3,u32(p+13),WS63_MAP_RX_INGRESS,0);
#ifdef WS63_AUDIO_QUERY_NATIVE_OPEN
        if(op==0x0a || op==0x0b)feature_rx_note(b,env,acb,op,p,length);
        else if(op==0xb0 || op==0xb1 || op==0xb2 || op==0xb4 || op==3 || op==0x0c)
            vendor_open_rx_note(b,env,acb,op,p,length);
#endif
#ifdef WS63_AUDIO_QUERY_VENDOR_CONTEXT
        if((op==VENDOR_PRECURSOR || op==VENDOR_PROPOSAL) && b &&
           b->vendor.report.generation==b->generation && vendor_rx_parent(b,env,acb)) {
            int wake=vendor_enqueue(b,op,p,length);
            osal_irq_restore(k);
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
            if(wake)ws63_native_work_notify_proposal();
#else
            (void)wake;
#endif
            return;
        }
#endif
#if defined(WS63_AUDIO_QUERY_VENDOR_CONTEXT) && defined(WS63_AUDIO_QUERY_NATIVE_OPEN)
        if(map_entry)++map_entry->delegated; /* dispatch direction only */
#endif
        NOTE_OPEN_RX(0,WS63_OPEN_RX_DELEGATED);
        osal_irq_restore(k);native_evt_task_gle_acb_recv_llcp(env,p,length);return;
    }
    uint16_t count=0;const uint8_t *table=__wrap_evt_task_gle_acb_get_llcp_desc_tbl(&count),*desc=NULL;
    for(unsigned n=0;n<count;n++) if(u16(table+6*n)==op) { desc=table+6*n;break; }
    if(!evt_task_gle_acb_llcp_allowed_rx(env,desc)) {
        NOTE_OPEN_RX(desc?desc[2]:0,WS63_OPEN_RX_SECURITY);
        ++stats.security_rejected;osal_irq_restore(k);evt_task_gle_acb_send_mic_failure_terminate(acb);return;
    }
    if(!desc || length!=desc[2] || p[2]!=length-3 || !b || b->env!=env || b->dead ||
       b->closing || b->fault || !sender_role(op,(uint8_t)(1u-b->role))) {
        NOTE_OPEN_RX(desc?desc[2]:0,(!desc || length!=desc[2] || p[2]!=length-3)?
            WS63_OPEN_RX_ENVELOPE:WS63_OPEN_RX_IDENTITY);
        ++stats.unsupported;uint32_t source=u32((uint8_t *)env+16);
        osal_irq_restore(k);evt_task_gle_acb_send_unknown_rsp(source,source,op);return;
    }
    if(b->used==SLOTS) {
        NOTE_OPEN_RX(desc[2],WS63_OPEN_RX_FULL);
        ++stats.overflow;b->fault=AUDIO_E_QUEUE_FULL;osal_irq_restore(k);return;
    }
    ingress *q=&b->rx[(b->head+b->used)%SLOTS];q->op=op;q->length=(uint16_t)(length-3);
    q->delivery=(ws63_llcp_delivery){.token={.generation=b->generation},.opcode=op};
    if(rejection && (b->lease || b->tx_pending || b->tx_acked) && u16(b->tx)==u16(p+3)) {
        q->delivery=(ws63_llcp_delivery){.token=b->tx_token,.opcode=u16(p+3),
            .association=WS63_LLCP_ASSOC_REJECT_CANDIDATE,.owned=b->lease};
    }
    memcpy(q->bytes,p+3,q->length);++b->used;++stats.queued;++stats.received;
    NOTE_OPEN_RX(desc[2],WS63_OPEN_RX_QUEUED);
    if(stats.queued>stats.high_water) stats.high_water=stats.queued;
    osal_irq_restore(k);
}

int ws63_native_llcp_ack(void *env,uint16_t acb,const volatile uint8_t *p,size_t available)
{
    unsigned k=osal_irq_lock();binding *b=find(acb);
    if(!p || !b || b->dead || b->env!=env || !b->tx_pending || available<b->tx_length) {
        osal_irq_restore(k);return 0;
    }
    for(unsigned n=0;n<b->tx_length;n++) if(p[n]!=b->tx[n]) { osal_irq_restore(k);return 0; }
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
    if(u16(b->tx)==0xb0 && b->tx_length==WS63_VENDOR_B0_BYTES)b->vendor_b0_acked=1;
#endif
    b->tx_pending=0;b->tx_acked=1;++stats.acked;osal_irq_restore(k);return 1;
}

static void parent_dead(binding *b)
{
    if(!b || b->dead) return;
    b->initial_refresh.enabled=0;
    if(b->open_map.held) {b->open_map.held=0;b->open_map.ended=2;}
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(b->update_map.held){b->update_map.held=0;b->update_map.ended=2;}
#endif
    b->dead=1;b->fault=AUDIO_E_STATE;b->tx_pending=0;b->tx_acked=0;
#ifdef WS63_AUDIO_QUERY_VENDOR_CONTEXT
    vendor_retire(b);
#endif
    clear_ingress(b);++stats.destroyed;
}
int evt_task_gle_acb_destory(uint16_t acb)
{
#ifdef WS63_AUDIO_PCM_SESSION
    ws63_native_hci_rx_retire(acb);
#endif
    unsigned k=osal_irq_lock();parent_dead(find(acb));
    ws63_native_iob_parent_retire(acb,0);osal_irq_restore(k);
    int result=native_evt_task_gle_acb_destory(acb);
#ifdef WS63_AUDIO_PCM_SESSION
    ws63_native_hci_rx_retired(acb);
#endif
    /* Only AFTER native free may outstanding child terminate TX be retired. */
    ws63_native_iob_parent_retire(acb,1);return result;
}
void evt_task_gle_acb_env_deinit(void)
{
#ifdef WS63_AUDIO_PCM_SESSION
    ws63_native_hci_rx_retire_all();
#endif
    unsigned k=osal_irq_lock();
    for(unsigned n=0;n<LINKS;n++) if(links[n].active) parent_dead(&links[n]);
    for(uint16_t n=0;n<g_max_nb_active_link;n++) ws63_native_iob_parent_retire(n,0);
    osal_irq_restore(k);native_evt_task_gle_acb_env_deinit();
#ifdef WS63_AUDIO_PCM_SESSION
    ws63_native_hci_rx_retired_all();
#endif
    for(uint16_t n=0;n<g_max_nb_active_link;n++) ws63_native_iob_parent_retire(n,1);
}
audio_result ws63_native_llcp_close(uint16_t acb)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();binding *b=find(acb);
    if(!b) { osal_irq_restore(k);return AUDIO_E_STATE; }
    if(b->owner!=osal_get_current_tid()) { osal_irq_restore(k);return AUDIO_E_CONTEXT; }
    b->closing=1;clear_ingress(b);
#ifdef WS63_AUDIO_QUERY_VENDOR_CONTEXT
    vendor_retire(b);
#endif
    if(b->tx_pending || b->polling || b->open_map.held ||
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
       b->update_map.held ||
#endif
       (initial_scope.depth && initial_scope.generation==b->generation && initial_scope.acb==acb) || (b->lease && b->dead &&
       (evt_task_comm_env_get(acb) || lm_comm_get_desc_env(acb)))) { osal_irq_restore(k);return AUDIO_E_BUSY; }
    uint32_t gen=b->last_generation;memset(b,0,sizeof(*b));b->last_generation=gen;
    osal_irq_restore(k);return AUDIO_OK;
}
audio_result ws63_native_llcp_tx_quiescent(uint16_t acb,uint32_t generation)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_OK;
    if(!b)r=AUDIO_E_STATE;
    else if(b->owner!=osal_get_current_tid() || polling || b->polling)r=AUDIO_E_CONTEXT;
    else if(b->generation!=generation)r=AUDIO_E_STALE;
    else if(b->tx_pending || b->tx_acked)r=AUDIO_E_BUSY;
    else if(b->dead) {
        if(evt_task_comm_env_get(acb) || lm_comm_get_desc_env(acb))r=AUDIO_E_BUSY;
    } else if(!live(b))r=AUDIO_E_BUSY;
    osal_irq_restore(key);return r;
}
audio_result ws63_native_llcp_control_idle(uint16_t acb,uint32_t generation)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r=ws63_native_llcp_tx_quiescent(acb,generation);
    binding *b=find(acb);
    if(r==AUDIO_OK && b && (b->lease || b->open_map.held || b->used
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
       || b->update_map.held
#endif
       ))r=AUDIO_E_BUSY;
    osal_irq_restore(k);return r;
}
audio_result ws63_native_llcp_parent_retired(uint16_t acb,uint32_t generation)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_OK;
    if(!b)r=AUDIO_E_STATE;
    else if(b->owner!=osal_get_current_tid() || polling || b->polling)r=AUDIO_E_CONTEXT;
    else if(b->generation!=generation)r=AUDIO_E_STALE;
    else if(!b->dead || b->tx_pending || b->tx_acked || b->used || b->open_map.held ||
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
        b->update_map.held ||
#endif
        (initial_scope.depth && initial_scope.generation==generation && initial_scope.acb==acb) ||
        evt_task_comm_env_get(acb) || lm_comm_get_desc_env(acb))r=AUDIO_E_BUSY;
    osal_irq_restore(key);
#ifdef WS63_AUDIO_PCM_SESSION
    if(r==AUDIO_OK)r=ws63_native_hci_rx_quiescent(acb);
#endif
    return r;
}
static int same_token(const ws63_llcp_tx_token *a,const ws63_llcp_tx_token *b)
{
    return a->generation==b->generation && a->scope==b->scope &&
        a->procedure==b->procedure && a->serial==b->serial;
}
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
typedef struct {
    binding *link;
    uint32_t reference, map_revision, instant, busy_88, busy_92;
} vendor_b2_guard;

static audio_result b2_guard(void *arg)
{
    const vendor_b2_guard *guard=arg;
    binding *b=guard->link;
    audio_result r=vendor_b0_guard(b);
    if(r==AUDIO_OK)r=first_map_ready(b);
    if(r!=AUDIO_OK)return r;
    const uint8_t *env=b->env,*lm=b->lm;
    if(b->reference_invalid || b->reference.sequence!=guard->reference || b->map.revision!=guard->map_revision ||
       u32(env+84)!=80 || u16(lm+56)!=80 || u32(env+88)!=guard->busy_88 || u32(env+92)!=guard->busy_92 ||
       lm_gle_acb_fsm_find_srv(b->lm,0x490000u|b->acb))return AUDIO_E_STALE;
    uint64_t now=uapi_tcxo_get_us();
    if(!now || now<b->reference.observed_us)return AUDIO_E_DATA;
    uint64_t age=now-b->reference.observed_us;
    uint32_t lead=(guard->instant-b->reference.remote_tick)&AUDIO_RADIO_MASK;
    if(age>AUDIO_RADIO_REFERENCE_MAX_AGE_US)return AUDIO_E_STALE;
    return (uint64_t)lead*AUDIO_RADIO_TICK_US>age+20000u?AUDIO_OK:AUDIO_E_TIMEOUT;
}

static audio_result b2_occupied_us(uint32_t *out)
{
    /* The B0 publisher and B2 sender use the same 80-tick, 2 MHz, 13+13
     * profile. Recompute the PHY budget rather than assuming it fits. */
    audio_iob_slot_request slots={.group_ticks=80,.events=1};
    for(unsigned i=0;i<2;++i) {
        const audio_iob_direction d={.frame=0,.bandwidth=1,.pilot=3,.feedback=i?7:26,
            .pdu_max=327,.storage_bytes=331};
        audio_iob_slot_direction *slot=&slots.direction[i];
        audio_result r=audio_iob_gfsk_airtime(NULL,&d,&slot->frame_us);
        if(r!=AUDIO_OK)return r;
        slot->gap_us=AUDIO_WS63_GAP_US;slot->offset_ticks=13;slot->new_cap=slot->required_new=1;
    }
    audio_iob_slot_budget budget;
    audio_result r=audio_iob_slots_measure(&slots,&budget);
    if(r==AUDIO_OK)*out=budget.occupied_us;
    return r;
}

static audio_result b2_plan(binding *b,uint16_t events,uint32_t occupied,ws63_vendor_b2_tx *p)
{
    ws63_iob_parent parent;
    audio_result r=snapshot_locked(b,&parent);
    if(r!=AUDIO_OK)return r;
    if(parent.reference.interval_ticks!=80)return AUDIO_E_UNSUPPORTED;
    const uint32_t busy=parent.duration_88_ticks>parent.duration_92_ticks?
        parent.duration_88_ticks:parent.duration_92_ticks;
    audio_iob_parent_window window={.group_ticks=80,.parent_ticks=80,.parent_busy_ticks=(uint16_t)busy,
        .advance_ticks=AUDIO_WS63_T_ADVANCE_TICKS,.occupied_us=occupied,
        .before_us=AUDIO_WS63_GUARD_BEFORE_US,.after_us=AUDIO_WS63_GUARD_AFTER_US};
    audio_iob_parent_phase_range range;
    r=audio_iob_parent_phase_bounds(&window,&range);
    if(r!=AUDIO_OK)return r;
    /* Match the observed stock G phase when it fits the actual parent.
     * Otherwise stay inside the measured admission range. */
    uint32_t phase=40;
    if(phase<range.first_tick)phase=range.first_tick;
    if(phase>range.last_tick)phase=range.last_tick;
    window.phase_us=phase*AUDIO_RADIO_TICK_US;
    audio_iob_parent_budget budget;
    r=audio_iob_parent_measure(&window,&budget);
    if(r!=AUDIO_OK)return r;
    const uint32_t instant=(parent.reference.remote_tick+(uint32_t)events*80u+phase)&AUDIO_RADIO_MASK;
    audio_radio_instant projected;
    const uint64_t now=uapi_tcxo_get_us();
    r=audio_radio_project(&parent.reference,b->generation,now,instant,0,&projected);
    if(r!=AUDIO_OK)return r;
    /* G's association is identity. Include T's early RX and the same extra
     * tick at both ends used when the stock proposal is admitted in T. */
    const audio_radio_instant begin={(projected.coarse-AUDIO_WS63_T_ADVANCE_TICKS-1u)&AUDIO_RADIO_MASK,
        projected.fine_us};
    const uint32_t span_ticks=(uint32_t)budget.reservation_ticks+2u;
    ws63_first_map first;
    r=ws63_native_llcp_first_map(b->acb,b->generation,begin,span_ticks*AUDIO_RADIO_TICK_US,&first);
    if(r!=AUDIO_OK)return r;
    const audio_map_transition *head=&b->timeline.entries[b->timeline.count-1u];
    if(first.reference_sequence!=parent.reference.sequence || first.revision!=head->revision ||
       memcmp(head->new_map,parent.llcp_map,sizeof(parent.llcp_map)))return AUDIO_E_STALE;
    *p=(ws63_vendor_b2_tx){.reference=first.reference_sequence,.map_revision=first.revision,
        .end_tick=(instant+occupied/AUDIO_RADIO_TICK_US+2u)&AUDIO_RADIO_MASK,
        .packet={0xb2,0,WS63_VENDOR_B2_BYTES-3,b->tx[4],b->tx[5],0}};
    for(unsigned n=0;n<4;++n)p->packet[6+n]=(uint8_t)(instant>>(8u*n));
    memcpy(p->packet+11,head->new_map,sizeof(head->new_map));
    return AUDIO_OK;
}

audio_result ws63_native_llcp_vendor_b2_send(uint16_t acb,const ws63_llcp_tx_token *b0,
    uint16_t events,uint64_t deadline,ws63_vendor_b2_tx *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!b0 || !out || !deadline || !b0->generation || (events!=20 && events!=40))
        return AUDIO_E_ARGUMENT;
    uint32_t occupied=0;
    audio_result r=b2_occupied_us(&occupied);
    if(r!=AUDIO_OK)return r;
    unsigned key=osal_irq_lock();binding *b=NULL;
    r=parent_binding(acb,b0->generation,&b);
    if(r==AUDIO_OK && (polling || b->polling))r=AUDIO_E_CONTEXT;
    if(r==AUDIO_OK && (b->role || !same_token(b0,&b->tx_token) || b->tx_length!=WS63_VENDOR_B0_BYTES ||
       u16(b->tx)!=0xb0 || !b->vendor_b0_acked))r=AUDIO_E_STALE;
    if(r==AUDIO_OK && (b->lease || b->tx_pending || b->tx_acked))r=AUDIO_E_BUSY;
    if(r==AUDIO_OK)r=vendor_b0_guard(b);
    if(r==AUDIO_OK)r=first_map_ready(b);
    ws63_vendor_b2_tx proposal;
    if(r==AUDIO_OK)r=b2_plan(b,events,occupied,&proposal);
    if(r==AUDIO_OK) {
        const uint8_t *env=b->env;
        vendor_b2_guard guard={b,proposal.reference,proposal.map_revision,u32(proposal.packet+6),
            u32(env+88),u32(env+92)};
        r=submit(acb,proposal.packet,sizeof(proposal.packet),b->generation,b0->scope,b0->procedure+1u,
            deadline,&proposal.token,b2_guard,&guard);
        if(r==AUDIO_OK) {
            b->vendor_b2_reference=proposal.reference;
            b->vendor_b2_end_tick=proposal.end_tick;
            *out=proposal;
        }
    }
    osal_irq_restore(key);return r;
}
#endif
audio_result ws63_native_llcp_release_owned(uint16_t acb,const ws63_llcp_tx_token *token)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!token || !token->generation || !token->scope || !token->procedure || !token->serial)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_OK;
    if(!b)r=AUDIO_E_STATE;
    else if(b->owner!=osal_get_current_tid() || polling || b->polling)r=AUDIO_E_CONTEXT;
    else if(!b->lease || !same_token(token,&b->tx_token))r=AUDIO_E_STALE;
    else if(b->tx_pending || b->tx_acked || b->used)r=AUDIO_E_BUSY;
    else if(b->dead && (evt_task_comm_env_get(acb) || lm_comm_get_desc_env(acb)))r=AUDIO_E_BUSY;
    else if(!b->dead && !live(b))r=AUDIO_E_BUSY;
    else b->lease=0;
    osal_irq_restore(key);return r;
}
int ws63_native_llcp_open_map_defer(uint16_t acb,void *lm,void *message)
{
    if(!message)return 0;
    unsigned k=osal_irq_lock();binding *b=find(acb);int saved=0;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    ws63_open_map_status *o=b?map_arbiter(b):NULL;
#endif
    int irq=osal_in_interrupt();long tid=irq?-1:osal_get_current_tid();
    unsigned reason=WS63_MAP_OPEN_NOT_HELD;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(o && o->held) {
#else
    if(b && b->open_map.held) {
#endif
        if(irq)reason=WS63_MAP_OPEN_IRQ;
        /* This is the pinned Controller FSM action, not a Host API. Actual
         * callback task6 and Host owner15 differ on the captured board. Never
         * pin those numbers: validate the native frame and live parent under
         * IRQ exclusion. Host submit/release/read keep their owner checks. */
        else if(b->role || b->lm!=lm || !controller_live(b) ||
            u32((const uint8_t *)message+4)!=0xb007fu ||
            u32((const uint8_t *)message+12)!=(0x1f0000u|acb) ||
            ((const uint8_t *)lm)[52]!=b->role || memcmp((const uint8_t *)lm+69,b->peer,6))reason=WS63_MAP_OPEN_IDENTITY;
        else if(lm_gle_acb_fsm_find_srv(lm,0x4b0000u|acb))reason=WS63_MAP_OPEN_EXISTING;
        else reason=WS63_MAP_OPEN_ELIGIBLE;
    }
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(o && o->serial) {
#else
    if(b && b->open_map.serial) {
        ws63_open_map_status *o=&b->open_map;
#endif
        open_count(o,&o->entry_calls);
        o->caller_tid=(int32_t)tid;o->last_reason=(uint8_t)reason;
        if(irq)open_count(o,&o->irq_calls);
        else if(b->owner!=tid)open_count(o,&o->other_owner);
        if(reason==WS63_MAP_OPEN_EXISTING)open_count(o,&o->existing);
        if(reason==WS63_MAP_OPEN_IDENTITY)open_count(o,&o->unavailable);
        if(o->held) {
            if(!o->held_calls) {
                o->first_held_tid=(int32_t)tid;o->first_held_reason=(uint8_t)reason;
                o->request_event=u32((const uint8_t *)message+4);
                o->request_destination=u32((const uint8_t *)message+12);
            }
            open_count(o,&o->held_calls);
        }
    }
    if(reason==WS63_MAP_OPEN_ELIGIBLE) {
#ifndef WS63_AUDIO_IOB_UPDATE_ENABLED
        ws63_open_map_status *o=&b->open_map;
#endif
        uint64_t now=uapi_tcxo_get_us();
        if(!now || now<o->started_us)o->fault=AUDIO_E_DATA;
        else if(now>=o->deadline_us)o->fault=AUDIO_E_TIMEOUT;
        /* Native save evicts an old message at count20. Never cause that
         * eviction for this hold: fault OPEN and preserve native handling. */
        else if(list_size((uint8_t *)lm+24)>=20u || o->deferred==UINT32_MAX)o->fault=AUDIO_E_RESOURCE;
        else {
            int r=fsm_msg_save_to_tail_ext((uint8_t *)lm+24,message,329);
            if(!r) {++o->deferred;saved=1;}else o->fault=AUDIO_E_STATE;
        }
        if(o->fault)b->fault=o->fault;
    }
    osal_irq_restore(k);return saved;
}
audio_result ws63_native_llcp_open_map_release(uint16_t acb,const ws63_llcp_tx_token *token)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!token || !token->generation || !token->scope || !token->procedure || !token->serial)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=NULL;audio_result r=parent_binding(acb,token->generation,&b);
    if(r==AUDIO_OK && (polling || b->polling))r=AUDIO_E_CONTEXT;
    if(r==AUDIO_OK) {
        ws63_open_map_status *o=&b->open_map;uint64_t now=uapi_tcxo_get_us();
        if(b->role || o->scope!=token->scope || o->procedure!=token->procedure || o->serial!=token->serial)r=AUDIO_E_STALE;
        else if(!o->held)r=o->ended==1?AUDIO_OK:AUDIO_E_STATE;
        else if(b->lease || b->tx_pending || b->tx_acked || b->used)r=AUDIO_E_BUSY;
        else if(!now || now<o->started_us)r=AUDIO_E_DATA;
        else if(now>=o->deadline_us)r=AUDIO_E_TIMEOUT;
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
        else if(u16(b->tx)==0xb2) {
            audio_radio_reference ref;
            r=reference_locked_at(b,now,&ref);
            if(r==AUDIO_OK && (ref.sequence<=b->vendor_b2_reference ||
                ((ref.remote_tick-b->vendor_b2_end_tick)&AUDIO_RADIO_MASK)>=(1u<<29)))r=AUDIO_E_BUSY;
        }
#endif
        if(r==AUDIO_OK && o->held) {
            o->held=0;o->ended=1;o->released_us=now;
            if(o->deferred) {
                /* Native completion restores this queue with trace-state134;
                 * that argument is logging, not a fabricated FSM transition. */
                if(fsm_msg_restore_to_head_ext((uint8_t *)b->lm+24,134,487))r=AUDIO_E_STATE;
                else ++o->restores;
            }
        }
        if(r==AUDIO_E_DATA || r==AUDIO_E_TIMEOUT || r==AUDIO_E_STATE) {o->fault=r;b->fault=r;}
    }
    osal_irq_restore(k);return r;
}
audio_result ws63_native_llcp_open_map_read(uint16_t acb,uint32_t generation,ws63_open_map_status *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_OK;
    if(!b)r=AUDIO_E_STATE;
    else if(b->owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(b->generation!=generation)r=AUDIO_E_STALE;
    else {*out=b->open_map;out->generation=generation;out->owner_tid=(int32_t)b->owner;}
    osal_irq_restore(k);return r;
}
audio_result ws63_native_llcp_update_map_idle(uint16_t acb,uint32_t generation,const ws63_llcp_tx_token *token)
{
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r=ws63_native_llcp_tx_quiescent(acb,generation);
    binding *b=find(acb);
    if(r==AUDIO_OK && (b->lease || b->open_map.held || b->used))r=AUDIO_E_BUSY;
    if(r==AUDIO_OK && b->update_map.held) {
        const ws63_open_map_status *o=&b->update_map;
        if(!token)r=AUDIO_E_BUSY;
        else if(token->generation!=generation || o->generation!=generation || o->scope!=token->scope ||
            o->procedure!=token->procedure || o->serial!=token->serial)r=AUDIO_E_STALE;
    }
    osal_irq_restore(k);return r;
#else
    (void)token;return ws63_native_llcp_control_idle(acb,generation);
#endif
}
audio_result ws63_native_llcp_update_map_release(uint16_t acb,const ws63_llcp_tx_token *token)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!token || !token->generation || !token->scope || !token->procedure || !token->serial)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    unsigned k=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_OK;
    if(!b)r=AUDIO_E_STATE;
    else if(b->owner!=osal_get_current_tid() || polling || b->polling)r=AUDIO_E_CONTEXT;
    else {
        ws63_open_map_status *o=&b->update_map;uint64_t now=uapi_tcxo_get_us();
        if(b->generation!=token->generation || o->generation!=token->generation || b->role || o->scope!=token->scope ||
           o->procedure!=token->procedure || o->serial!=token->serial)r=AUDIO_E_STALE;
        else if(!o->held) {
            if(o->ended==1)r=AUDIO_OK;
            else if(o->ended!=2 || !b->dead)r=AUDIO_E_STATE;
            else if(evt_task_comm_env_get(acb) || lm_comm_get_desc_env(acb))r=AUDIO_E_BUSY;
        } else if(b->lease || b->tx_pending || b->tx_acked || b->used)r=AUDIO_E_BUSY;
        else if(!live(b))r=AUDIO_E_BUSY;
        else if(!now || now<o->started_us)r=AUDIO_E_DATA;
        else if(now>=o->deadline_us)r=AUDIO_E_TIMEOUT;
        else {
            o->held=0;o->ended=1;o->released_us=now;
            if(o->deferred) {
                if(fsm_msg_restore_to_head_ext((uint8_t *)b->lm+24,134,487))r=AUDIO_E_STATE;
                else ++o->restores;
            }
        }
        if(r==AUDIO_E_DATA || r==AUDIO_E_TIMEOUT || r==AUDIO_E_STATE){o->fault=r;b->fault=r;}
    }
    osal_irq_restore(k);return r;
#else
    (void)acb;return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result ws63_native_llcp_update_map_read(uint16_t acb,uint32_t generation,ws63_open_map_status *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !out)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    unsigned k=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_OK;
    if(!b)r=AUDIO_E_STATE;
    else if(b->owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(b->generation!=generation)r=AUDIO_E_STALE;
    else {*out=b->update_map;out->generation=generation;out->owner_tid=(int32_t)b->owner;}
    osal_irq_restore(k);return r;
#else
    (void)acb;return AUDIO_E_UNSUPPORTED;
#endif
}

audio_result ws63_native_llcp_delivery(uint16_t acb,uint32_t gen,ws63_llcp_delivery *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!gen || !out)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_OK;
    if(!b)r=AUDIO_E_STATE;
    else if(b->owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
    else if(b->generation!=gen)r=AUDIO_E_STALE;
    else if(!b->polling || !b->delivery_valid)r=b->dead?AUDIO_E_STATE:AUDIO_E_CONTEXT;
    else *out=b->delivery;
    osal_irq_restore(key);return r;
}
audio_result ws63_native_llcp_quiescent(uint16_t acb,uint32_t generation)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=find(acb);audio_result r=AUDIO_OK;
    if(polling || (b && b->owner!=osal_get_current_tid()))r=AUDIO_E_CONTEXT;
    else if(b)r=b->generation==generation?AUDIO_E_BUSY:AUDIO_E_STALE;
    else if(evt_task_comm_env_get(acb) || lm_comm_get_desc_env(acb))r=AUDIO_E_BUSY;
    osal_irq_restore(k);
#ifdef WS63_AUDIO_PCM_SESSION
    if(r==AUDIO_OK)r=ws63_native_hci_rx_quiescent(acb);
#endif
    return r;
}
audio_result ws63_native_llcp_peer_quiescent(const uint8_t peer[6],uint32_t generation)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!peer || !generation)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=polling?AUDIO_E_CONTEXT:AUDIO_OK;
    for(unsigned i=0;r==AUDIO_OK && i<LINKS;++i)if(links[i].active && !memcmp(links[i].peer,peer,6)) {
        if(links[i].owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
        else r=links[i].generation==generation?AUDIO_E_BUSY:AUDIO_E_STALE;
    }
    if(r==AUDIO_OK && gle_device_link_get_by_rmt_addr(peer))r=AUDIO_E_BUSY;
    osal_irq_restore(key);
#ifdef WS63_AUDIO_PCM_SESSION
    if(r==AUDIO_OK)r=ws63_native_hci_rx_all_quiescent();
#endif
    return r;
}
audio_result ws63_native_llcp_poll(void)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();
    if(polling) { osal_irq_restore(k);return AUDIO_E_BUSY; }
    for(unsigned n=0;n<LINKS;n++) if(links[n].active && links[n].owner!=osal_get_current_tid()) {
        osal_irq_restore(k);return AUDIO_E_CONTEXT;
    }
    polling=1;osal_irq_restore(k);
    for(unsigned n=0;n<LINKS;n++) {
        binding *b=&links[n];
        for(unsigned budget=0;budget<SLOTS+2;budget++) {
            k=osal_irq_lock();
            if(!b->active || b->closing) { osal_irq_restore(k);break; }
            if(b->open_map.held) {
                uint64_t now=uapi_tcxo_get_us();
                if(!now || now<b->open_map.started_us)b->open_map.fault=AUDIO_E_DATA;
                else if(now>=b->open_map.deadline_us)b->open_map.fault=AUDIO_E_TIMEOUT;
                if(b->open_map.fault)b->fault=b->open_map.fault;
            }
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
            if(b->update_map.held) {
                uint64_t now=uapi_tcxo_get_us();
                if(!now || now<b->update_map.started_us)b->update_map.fault=AUDIO_E_DATA;
                else if(now>=b->update_map.deadline_us)b->update_map.fault=AUDIO_E_TIMEOUT;
                if(b->update_map.fault)b->fault=b->update_map.fault;
            }
#endif
            /* Host state changes are not proof that Controller TX is gone.
             * Only the destruction hook or actual ACK retires its ownership. */
            if(!live(b)) b->fault=AUDIO_E_STATE;
            /* An empty poll still checks link and lease liveness. It does not
             * own an ingress copy or a callback delivery record. */
            if(!b->fault && !b->tx_acked && !b->used) {
                osal_irq_restore(k);break;
            }
            ws63_llcp_event event;audio_result result=AUDIO_OK;uint16_t op=0;
            ingress q;int decode=0;
            if(b->fault) {
                b->delivery=(ws63_llcp_delivery){.token={.generation=b->generation}};
                event=WS63_LLCP_FAULT;result=b->fault;b->closing=1;clear_ingress(b);
#ifdef WS63_AUDIO_QUERY_VENDOR_CONTEXT
                vendor_retire(b);
#endif
            }
            else if(b->tx_acked) {
                event=WS63_LLCP_TX_ACK;op=u16(b->tx);b->tx_acked=0;
                b->delivery=(ws63_llcp_delivery){.token=b->tx_token,.opcode=op,
                    .association=WS63_LLCP_ASSOC_NATIVE_ACK,.owned=b->lease};
            }
            else {
                q=b->rx[b->head];b->head=(b->head+1)%SLOTS;--b->used;--stats.queued;
#ifdef WS63_AUDIO_QUERY_VENDOR_CONTEXT
                if(q.op==VENDOR_PRECURSOR || q.op==VENDOR_PROPOSAL) {
                    uint16_t acb=b->acb;
                    int compare=vendor_apply(b,&q);
                    osal_irq_restore(k);
                    if(compare)vendor_radio_compare(acb,q.delivery.token.generation);
                    continue;
                }
#endif
                event=q.op==3?WS63_LLCP_PEER_REJECT:q.op==0x0c?WS63_LLCP_PEER_UNKNOWN:WS63_LLCP_RX;op=q.op;decode=1;
                b->delivery=q.delivery;
            }
            b->polling=1;b->delivery_valid=1;osal_irq_restore(k);
            audio_iob_wire value;
            const audio_iob_wire *payload=NULL;
            if(decode) {
                value=(audio_iob_wire){0};
                payload=&value;
                if(q.op==3) { op=u16(q.bytes);value.reason=q.bytes[2]; }
                else if(q.op==0x0c) { op=u16(q.bytes);result=AUDIO_E_UNSUPPORTED; }
                else result=audio_iob_wire_decode(op,q.bytes,q.length,&value);
            }
            /* ACK and fault already published their final opcode. */
            if(decode || result==AUDIO_E_DATA) {
                k=osal_irq_lock();
                if(result==AUDIO_E_DATA)++stats.invalid;
                if(decode)b->delivery.opcode=op;
                osal_irq_restore(k);
            }
            b->callback(b->user,b->generation,event,op,payload,result);
            k=osal_irq_lock();b->polling=0;b->delivery_valid=0;++stats.delivered;osal_irq_restore(k);
        }
    }
    k=osal_irq_lock();polling=0;osal_irq_restore(k);return AUDIO_OK;
}
void ws63_native_llcp_get_stats(ws63_llcp_stats *out)
{ if(out) { unsigned k=osal_irq_lock();*out=stats;osal_irq_restore(k); } }
