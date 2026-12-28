/* libbgtp 017a773c...f6ddc7f only. See docs/ws63_audio/native-config-install.txt.
 * The aliases are supplied by prepare_overlay.py, not GNU --wrap: native
 * same-object calls must resolve to these strong definitions before scheduling.
 */
#include "ws63_audio_placement.h"
#include "ws63_native_iob_config.h"
#include "ws63_vendor_turn.h"
#include "audio_iob_syncword.h"
#ifdef WS63_AUDIO_VENDOR_FT2
#include "audio_ws63_profile.h"
#if !defined(WS63_AUDIO_LLCP) || WS63_AUDIO_PCM_TX_MCS_FROM_SED != 1
#error "FT2 requires the original LLCP owner and the checked TX descriptor"
#endif
#endif
#include "audio_sync_watch.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <string.h>
#if defined(WS63_AUDIO_PCM_TX_ENVELOPE) || defined(WS63_AUDIO_VENDOR_TX_PD)
#include "ws63_native_tx.h"
#endif
#ifdef WS63_AUDIO_PARENT_AUTH
#include "ws63_parent_crypto.h"
#endif
#ifdef WS63_AUDIO_LLCP
#include "ws63_native_map.h"
#include "ws63_native_iob.h"
#endif
#ifdef WS63_AUDIO_PCM_IRQ_IOB_SPAN
#include "ws63_schedule_trace.h"
#endif

#ifdef WS63_AUDIO_NATIVE_TEST
extern uint8_t ws63_test_em[];
#define EM_BASE ((uintptr_t)ws63_test_em)
#else
#define EM_BASE ((uintptr_t)0x49010000u)
_Static_assert(sizeof(void *)==4, "WS63 ABI requires 32-bit pointers");
#endif
extern uint32_t g_em_size;
extern uint16_t g_em_comm_sed_offset;
extern uint8_t g_max_nb_active_link;
extern void *evt_task_comm_env_get(uint16_t id);
extern void *lm_comm_get_desc_env(uint16_t id);
extern uint8_t em_get_sed_type(uint16_t id);
extern int lm_gle_iob_start_master(uint16_t *id, void *parameters);
extern int lm_gle_iob_start_slave(uint16_t *id, void *parameters);
extern void native_evt_task_gle_iob_init_sed(void *env);
extern void native_evt_task_gle_iob_init_link_param(void *env);
extern void native_evt_task_gle_iob_update_sed(void *env);
extern int native_evt_task_gle_iob_create_es_task(void *env, const void *parameters);
#ifdef WS63_AUDIO_LLCP
extern int native_evt_task_comm_task_start(void *,const void *);
#endif
extern int native_evt_task_gle_iob_destory(uint16_t id);
extern void native_evt_task_gle_iob_env_deinit(void);
extern int native_evt_task_gle_iob_start_cbk(void *,const void *);
extern int native_evt_task_gle_iob_cancel_cbk(void *,const void *);
extern void native_evt_task_gle_iob_end_process(void *);
extern int native_evt_task_gle_iob_evt_cbk(void *,const void *);
extern int native_evt_task_gle_iob_late_cbk(void *,const void *);
extern int native_evt_task_gle_iob_sket_cbk(void *,const void *);
extern void native_evt_task_gle_iob_judge_flush(void *);
extern int evt_sched_update_acl_param_with_instant(const uint32_t *);
extern void ws63_native_iob_retire(uint16_t);
extern void ws63_native_iob_retire_all(void);

typedef struct {
    ws63_native_iob_config config;
    uint8_t *env;
    uint8_t *lm;
    ws63_iob_map_status map_status;
    uint32_t last_local;
    uint16_t last_event,apply_event,acquisition_window;
    uint16_t last_fine,last_remote_fine;
    uint32_t track_tick;
    uint16_t track_event,track_fine;
    uint8_t have_schedule,pending_window;
    uint32_t syncword;
    uint32_t psk_syncword[2];
    uint16_t handle;
    uint8_t used, installed, scheduler_called, failed, crypto_owned;
    audio_result admission;
    /* Control backend state, never inferred from radio timestamps, SDU or
     * descriptor counters. Installation starts at actual scheduler counter0. */
    uint64_t groups_completed;
    long group_owner;
    audio_result group_fault;
    uint8_t group_pending;
    ws63_native_schedule_template scheduler_template;
    uint8_t scheduler_template_seen;
} binding;
static binding slots[2];
static ws63_native_event_fence event_fences[2];
static ws63_iob_event_anomaly event_anomalies[2];
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
static ws63_iob_event_source event_sources[2];
extern uint8_t *g_gle_isr_queue_head;
extern uint8_t g_gle_isr_queue_idx,g_gle_isr_queue_max_deep;
extern uint16_t g_em_gle_int_queue_offset;
extern uint8_t g_em_gle_int_queue_cnt;
#ifdef WS63_AUDIO_NATIVE_TEST
extern uintptr_t ws63_test_event_caller(void);
#define EVENT_SOURCE_CALLER ws63_test_event_caller()
#else
#define EVENT_SOURCE_CALLER ((uintptr_t)__builtin_extract_return_addr(__builtin_return_address(0)))
#endif
#endif
static ws63_iob_cancel_trace cancel_traces[2];
#ifdef WS63_AUDIO_NATIVE_CANCEL_SOURCE
#ifndef WS63_AUDIO_LLCP
#error "CANCEL source observation requires the native LLCP owner"
#endif
static ws63_iob_cancel_source_trace cancel_sources[2];
#endif
/* Per-installation owner, under the same IRQ/lifecycle fences as slots.
 * Keep this outside binding's construction assignment/large stack frames. */
static struct {
    uint64_t created_us,deadline_us;
    uint32_t sequence;
    uint8_t held,published,quiet,publishing,end_seen,intent;
} schedule_leases[2];
#if defined(WS63_AUDIO_IOB_UPDATE_ENABLED) || defined(WS63_AUDIO_END_RECEIPT_TEST)
#define WS63_END_RECEIPT_ENABLED 1
static struct {
    ws63_iob_update_identity identity;
    ws63_iob_identity_receipt receipt;
    audio_result fault;
    uint8_t valid;
} end_receipts[2];
static void end_receipt_capture(binding *,const ws63_iob_event_token *);
#endif
/* Separate from construction's large binding assignment. Borrowed internal
 * guard is retained only while the exact scheduler lease prevents slot reuse. */
static struct {
    ws63_iob_period_status status;
    ws63_native_schedule_request request;
    ws63_iob_period_guard guard;
    void *user;
    uintptr_t node,configuration;
} period_program[2];
static struct {
    ws63_iob_map_trace header;
    ws63_iob_event_observation current,changes[WS63_IOB_MAP_CHANGE_CAPACITY],previous[WS63_IOB_MAP_CHANGE_CAPACITY];
    ws63_iob_first_parent first_parent;
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    ws63_iob_first_parent selected_parent[WS63_IOB_MAP_CHANGE_CAPACITY];
#endif
} map_trace[2];
static uint32_t map_installation;
static ws63_iob_phy_observation phy_observed[2];
static audio_sync_watch sync_watch[2];
/* Separate from binding/map_status so construction assignment and existing
 * status callers do not acquire a larger transient stack frame. */
static struct {
    ws63_iob_rx_phase_stats stats;
    ws63_iob_rx_phase rows[16],error_rows[WS63_IOB_RX_ERROR_SAMPLES];
#ifdef WS63_AUDIO_QUERY_MEDIA
    ws63_rx_stamp_stats stamp;
    ws63_iob_rx_phase evidence[WS63_RX_STAMP_CAPACITY];
#ifdef WS63_AUDIO_VENDOR_RX_BASE
    ws63_rx_base_pair bases[WS63_RX_STAMP_CAPACITY];
#endif
#endif
} rx_phase[2];
#ifdef WS63_AUDIO_PCM_SESSION
static ws63_rx_status rx_status[2];
#endif
static struct { uint32_t high;uint16_t low;uint8_t step,kind; } counter_step[2];
static binding *pending;
static uint16_t *pending_handle;
static long pending_owner;

static uint16_t get16(const uint8_t *p)
{ return (uint16_t)(p[0] | ((uint16_t)p[1]<<8)); }
static uint32_t get32(const uint8_t *p)
{ return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
static void put16(uint8_t *p,uint16_t v)
{ p[0]=(uint8_t)v; p[1]=(uint8_t)(v>>8); }
static void put32(uint8_t *p,uint32_t v)
{ put16(p,(uint16_t)v); put16(p+2,(uint16_t)(v>>16)); }
/* EM access uses native aligned halfword transactions, not unaligned uint32. */
static volatile uint16_t *sed(uint16_t id)
{
    uint32_t offset=(uint32_t)g_em_comm_sed_offset+196u*id;
    if (id>=g_max_nb_active_link || (offset&1u) || offset>g_em_size ||
        g_em_size-offset<196u) { return NULL; }
    return (volatile uint16_t *)(EM_BASE+offset);
}
static binding *owned(void *env)
{
    for (unsigned i=0;i<2;i++) {
        binding *b=&slots[i];
        if (b->used && b->env==env && env &&
            evt_task_comm_env_get(b->handle)==env && em_get_sed_type(b->handle)==9) { return b; }
    }
    return NULL;
}
#ifdef WS63_AUDIO_NATIVE_CANCEL_SOURCE
/* The pinned RAM members pass a live32-byte scheduler node. Only compare its
 * task word with our existing owner; never follow an arbitrary native pointer.
 * Keep this outside binding so construction does not grow the OPEN stack. */
static __attribute__((noinline,cold)) void cancel_source_capture(const uint8_t *node,uintptr_t caller)
{
    if(!node || ((uintptr_t)node&3u))return;
    unsigned key=osal_irq_lock();
    for(unsigned i=0;i<2;i++) {
        binding *b=&slots[i];
        if(!b->env || get32(node+4)!=(uint32_t)(uintptr_t)b->env ||
           owned(b->env)!=b || !b->config.follow_parent)continue;
        ws63_iob_cancel_source_trace *t=&cancel_sources[i];
        if(t->seen==UINT32_MAX){t->saturated=1;break;}
        ++t->seen;
        if(t->used==WS63_IOB_CANCEL_SOURCE_CAPACITY){++t->omitted;break;}
        ws63_iob_cancel_source_record *p=&t->records[t->used++];
        p->caller_pc=(uint32_t)caller;p->word12=get32(node+12);p->word16=get32(node+16);
        p->event=get16(node+24);p->fine=get16(node+26);
        p->byte28=node[28];p->byte29=node[29];p->byte30=node[30];p->byte31=node[31];
        break;
    }
    osal_irq_restore(key);
}
extern void es_move_to_cancel_list(void *);
/* Only the three audited RAM objects are rebound to this entry. Restore the
 * incoming IRQ state before delegating exactly once; final ELF must prove a
 * tail transfer retaining the original caller RA and node argument. */
void ws63_native_cancel_enqueue(void *node)
{
    uintptr_t caller=(uintptr_t)__builtin_return_address(0);
    cancel_source_capture(node,caller);
    es_move_to_cancel_list(node);
}
#endif
#ifdef WS63_AUDIO_VENDOR_FT2
/* This image is one fixed T profile. The original B0/B2 owner must bind
 * the observed residual and the first map before LM construction. */
static int ft2_configured(const ws63_native_iob_config *c)
{
#if WS63_AUDIO_VENDOR_FT2_PILOT==0 && defined(WS63_AUDIO_VENDOR_FT2_GAP_US)
    const ws63_first_map *m=&c->first_map;uint8_t map[10];
    return c->phy_profile==WS63_IOB_PHY_FT2_2M_MCS6 && c->role==1 && c->follow_parent==1 &&
        c->map_valid==1 && c->guard && c->crypto_epoch && c->event_count==1 && c->group_ticks==80 &&
        c->first_offset_ticks==11 && c->event_ticks==22 && c->reservation_ticks==26 &&
        m->valid==1 && m->acb==c->parent_acb && m->generation==c->generation && m->span_us==3500 &&
        ws63_iob_child_map(c,m->sed_map,map)==AUDIO_OK && !memcmp(map,c->sed_map,sizeof(map));
#else
    (void)c;return 0; /* P2 and unbound profiles never reach LM. */
#endif
}
static int ft2_env(const uint8_t *e)
{ return e[42]==1 && e[60]==2 && e[61]==2 && e[62]==1 && e[63]==1; }
#endif
/* Controller017a native fields: IMB init_phy_sed/config_mcs and factory enums. */
static void install_phy(binding *b,volatile uint16_t *s)
{
#ifdef WS63_AUDIO_VENDOR_FT2
    /* The stock IOB update clears TX rate and writes its fixed sync words.
     * It leaves the pilot/coding bits untouched after zero-initialization.
     * Accept only that pinned intermediate shape, never repair a new mode. */
    if(b->failed || b->config.phy_profile!=WS63_IOB_PHY_FT2_2M_MCS6 || !ft2_env(b->env) ||
       (s[46]&0x6707u)!=0x0101u || (s[77]&0xe000u)!=0x4000u || (s[84]&0x0c00u)!=0x0800u ||
       (s[63]&0x003fu)!=(b->installed?0x002au:0u) ||
       s[91]!=0x0014u || s[92]!=0x7800u || s[89]!=0xc4bdu || s[90]!=0x6a28u) {
        b->failed=1;return;
    }
    s[46]=(uint16_t)(s[46]|0x4000u);
    s[63]=(uint16_t)((s[63]&0xffc0u)|0x002au);
#else
    if(b->config.phy_profile!=WS63_IOB_PHY_PSK4M_MCS10)return;
    b->env[60]=b->env[61]=2;b->env[62]=b->env[63]=4;
    s[46]=(uint16_t)((s[46]&0x98f8u)|0x6404u); /* BW4/4,TX8PSK */
    s[84]=(uint16_t)((s[84]&0xf3ffu)|0x0800u);
    s[77]=(uint16_t)((s[77]&0x9fffu)|0x4000u);
    s[63]=(uint16_t)((s[63]&0xffc0u)|0x003bu); /* TX/RXpilot16,TXpolar3/4 */
#endif
    s[91]=(uint16_t)b->psk_syncword[0];s[92]=(uint16_t)(b->psk_syncword[0]>>16);
    s[89]=(uint16_t)b->psk_syncword[1];s[90]=(uint16_t)(b->psk_syncword[1]>>16);
}
static int phy_matches(const binding *b,const volatile uint16_t *s,ws63_iob_phy_observation *o)
{
    const uint8_t *e=b->env;
    if(!s && !o)return 0;
    const uint8_t tx=e[60],rx=e[61],tx_bw=e[62],rx_bw=e[63];
    if(o) {
        o->format_tx=tx;o->format_rx=rx;
        o->bandwidth_tx=tx_bw;o->bandwidth_rx=rx_bw;
    }
    if(!s)return 0;
    if(!b->config.phy_profile)return !tx && !rx && !tx_bw && !rx_bw &&
        !(s[46]&0x0707u) && !(s[84]&0x0c00u) && !(s[77]&0xe000u);
    /* The active-profile verdict and optional evidence use the same raw
     * halfwords. Each invocation still samples live EM; START checks on both
     * sides of the original native call, which may change these registers. */
    const uint16_t format=s[46],bandwidth=s[84],mode=s[77],coding=s[63];
#ifdef WS63_AUDIO_VENDOR_GFSK2M
    if(b->config.phy_profile==WS63_IOB_PHY_GFSK2M) {
        const uint16_t low=s[3],high=s[4];
        if(o) {
            o->sed92=format;o->sed126=coding;o->sed154=mode;o->sed168=bandwidth;
            o->sync[0]=low;o->sync[1]=high;o->sync[2]=o->sync[3]=0;
        }
        return !tx && !rx && tx_bw==1 && rx_bw==1 &&
            (format&0x6707u)==0x0101u && !(bandwidth&0x0c00u) && !(mode&0xe000u) &&
            low==(uint16_t)b->syncword && high==(uint16_t)(b->syncword>>16);
    }
#endif
    const uint16_t tx_low=s[91],tx_high=s[92],rx_low=s[89],rx_high=s[90];
    if(o) {
        o->sed92=format;o->sed126=coding;o->sed154=mode;o->sed168=bandwidth;
        o->sync[0]=tx_low;o->sync[1]=tx_high;o->sync[2]=rx_low;o->sync[3]=rx_high;
    }
#ifdef WS63_AUDIO_VENDOR_FT2
    return b->config.phy_profile==WS63_IOB_PHY_FT2_2M_MCS6 && b->config.role==1 && e[42]==1 &&
        tx==2 && rx==2 && tx_bw==1 && rx_bw==1 &&
        (format&0x6707u)==0x4101u && (bandwidth&0x0c00u)==0x0800u &&
        (mode&0xe000u)==0x4000u && (coding&0x003fu)==0x002au &&
#else
    return b->config.phy_profile==WS63_IOB_PHY_PSK4M_MCS10 &&
        tx==2 && rx==2 && tx_bw==4 && rx_bw==4 &&
        (format&0x6707u)==0x6404u && (bandwidth&0x0c00u)==0x0800u &&
        (mode&0xe000u)==0x4000u && (coding&0x003fu)==0x003bu &&
#endif
        tx_low==(uint16_t)b->psk_syncword[0] && tx_high==(uint16_t)(b->psk_syncword[0]>>16) &&
        rx_low==(uint16_t)b->psk_syncword[1] && rx_high==(uint16_t)(b->psk_syncword[1]>>16);
}
#if defined(WS63_AUDIO_VENDOR_INSTALL) || defined(WS63_AUDIO_VENDOR_CRC_TEST) || defined(WS63_AUDIO_PCM_GFSK2M_DIAG)
static inline void vendor_crc_sample(binding *b,volatile uint16_t *s,const void *event_info,unsigned side)
{
#ifdef WS63_AUDIO_VENDOR_FT2
    if(!s || b->config.phy_profile!=WS63_IOB_PHY_FT2_2M_MCS6)return;
#else
    if(!s || b->config.phy_profile!=WS63_IOB_PHY_GFSK2M)return;
#endif
    ws63_iob_phy_observation *o=&phy_observed[b-slots];
    const uint32_t crc=s[5]|((uint32_t)(s[6]&255u)<<16);
    o->vendor_crc=crc;
    if(o->crc_checks==UINT32_MAX)o->crc_saturated=1;
    else {
        ++o->crc_checks;
        if(crc!=b->config.shared_crc24)++o->crc_diff;
    }
    if(!event_info || !side || (o->crc_valid&side))return;
    uint16_t event=get16((const uint8_t *)event_info+8);
    if(side==1) { o->crc_pre=crc;o->crc_pre_event=event; }
    else if((o->crc_valid&1u) && o->crc_pre_event==event) {
        o->crc_post=crc;o->crc_post_event=event;
    } else return;
    o->crc_valid|=(uint8_t)side;
}
#endif
static int observe_phy(binding *b)
{
    volatile uint16_t *s=sed(b->handle);ws63_iob_phy_observation *o=&phy_observed[b-slots];
    int valid=phy_matches(b,s,o);o->handle=b->handle;
    if(o->checks==UINT32_MAX || o->mismatches==UINT32_MAX)valid=0;
    else { ++o->checks;if(!valid)++o->mismatches; }
#if defined(WS63_AUDIO_VENDOR_INSTALL) || defined(WS63_AUDIO_VENDOR_CRC_TEST) || defined(WS63_AUDIO_PCM_GFSK2M_DIAG)
    vendor_crc_sample(b,s,NULL,0);
#endif
#if defined(WS63_AUDIO_PCM_1440_SESSION) || defined(WS63_AUDIO_VENDOR_INSTALL) || defined(WS63_AUDIO_PCM_GFSK2M_DIAG) || defined(WS63_AUDIO_VENDOR_SLOT_TRACE)
    o->role=b->env[42];o->env_group=get32(b->env+100);
    o->env104=get32(b->env+104);o->env108=get32(b->env+108);
    o->env_first=get16(b->env+74);o->env_event=get16(b->env+76);o->env_events=get16(b->env+346);
    o->timing_valid=(uint8_t)(s!=NULL);
    if(s) { o->sed100=s[50];o->sed156=s[78];o->sed98=s[49];o->sed62=s[31];o->sed91=(uint8_t)(s[45]>>8); }
#endif
    return valid;
}
audio_result ws63_native_iob_phy_read(uint16_t handle,uint32_t generation,ws63_iob_phy_observation *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out || !generation)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_STATE;
    for(unsigned i=0;i<2;i++)if(phy_observed[i].handle==handle && phy_observed[i].generation==generation) {
        *out=phy_observed[i];r=AUDIO_OK;break;
    }
    osal_irq_restore(k);return r;
}
/* The pinned native START and CANCEL increment env164 with SH only. Repair
 * its carry at judge_flush (before prog_tx), or immediately after CANCEL.
 * SED164 is a different register; never infer a carry from that NESN field.
 * Only version-controlled, owned follow-parent sessions enter this boundary.
 * No RX sequence fabrication, application callback or allocation in IRQ. */
#ifdef WS63_AUDIO_LLCP
#ifdef WS63_AUDIO_VENDOR_SLOT_TRACE
/* Read only the in-RAM sample produced by observe_phy. The GFSK follower
 * changes live SED+91 after construction, so retain endpoints but do not
 * apply the construction-time event-count test to that byte. No scheduling
 * or cryptographic decisions depend on this receipt. */
static void slot_sample(binding *b,uint32_t installation,unsigned side,int result)
{
    const ws63_native_iob_config *c=&b->config;
#ifdef WS63_AUDIO_VENDOR_FT2
    if(c->role!=1 || c->phy_profile!=WS63_IOB_PHY_FT2_2M_MCS6)return;
#else
    if(c->role!=1 || c->phy_profile!=WS63_IOB_PHY_GFSK2M)return;
#endif
    ws63_iob_phy_observation *o=&phy_observed[b-slots];
    ws63_iob_slot_trace *s=&o->slot;
    if(!s->before && side==1) {
        s->first=(uint32_t)b->groups_completed;s->installation=installation;s->first91=o->sed91;
    }
    if(!installation || installation!=s->installation || o->generation!=c->generation ||
       o->handle!=b->handle || !o->timing_valid || o->mismatches || !o->checks ||
       o->checks==UINT32_MAX || o->checks<=s->last_check)s->invalid|=1u;
    if(b->group_fault || !b->group_pending || result || b->groups_completed!=s->after ||
       s->before-s->after!=side-1u || (side==2 && o->checks!=s->last_check+1u))s->invalid|=2u;
    if(b->groups_completed>=UINT32_MAX || s->before==UINT32_MAX || s->after==UINT32_MAX ||
       s->differences==UINT32_MAX) { s->invalid|=4u;return; }
    s->last_check=o->checks;
    if(side==1)++s->before;
    else { ++s->after;s->last=(uint32_t)b->groups_completed;s->last91=o->sed91; }
    /* At most one difference per sample, preserving the first field in
     * this fixed order. Store the complete observed register on mismatch. */
    unsigned field;
    uint32_t value;
    if(o->role!=c->role) { field=1;value=o->role; }
    else if(o->env_group!=c->group_ticks) { field=2;value=o->env_group; }
    else if(o->env_event!=c->event_ticks) { field=3;value=o->env_event; }
    else if(o->env_first!=c->first_offset_ticks) { field=4;value=o->env_first; }
    else if(o->env104!=c->reservation_ticks) { field=5;value=o->env104; }
    else if(o->env108!=c->reservation_ticks) { field=6;value=o->env108; }
    else if(o->env_events!=c->event_count) { field=7;value=o->env_events; }
    else if(o->sed100!=c->event_ticks) { field=8;value=o->sed100; }
    else if((o->sed156&511u)!=c->first_offset_ticks) { field=9;value=o->sed156; }
    else if(o->sed98!=(0x1100u|c->event_count)) { field=10;value=o->sed98; }
    else if((o->sed62&8191u)!=c->event_count) { field=11;value=o->sed62; }
    else return;
    if(!s->differences) {
        s->bad_side=(uint8_t)side;s->bad_group=(uint32_t)b->groups_completed;
        s->bad_field=(uint8_t)field;s->bad_value=value;
    }
    ++s->differences;
}
#endif
static void group_begin(binding *b,const uint8_t *info)
{
    if(b->group_fault)return;
    if(!info || b->group_pending || b->env[49]!=1 ||
       get16(info+8)!=(uint16_t)b->groups_completed) {
        b->group_fault=AUDIO_E_STALE;return;
    }
    if(b->groups_completed==UINT64_MAX) { b->group_fault=AUDIO_E_RESOURCE;return; }
    b->group_pending=1;
}
static void group_finish(binding *b,int result,unsigned kind,const void *task)
{
    if(b->group_fault)return;
    if(!b->group_pending || result || rx_phase[b-slots].stats.counter_fault) {
        b->group_fault=AUDIO_E_DATA;b->group_pending=0;return;
    }
    if(task!=b->env)ws63_native_event_invalid(&event_fences[b-slots],AUDIO_E_DATA);
    else ws63_native_event_program(&event_fences[b-slots],b->groups_completed,kind==2,b->env[7]);
    ++b->groups_completed;b->group_pending=0;
}
static audio_result counter_fault(binding *b,audio_result error)
{
    rx_phase[b-slots].stats.counter_fault=error;b->map_status.fault=error;
    ws63_native_iob_fail(b->handle,b->config.generation,error);return error;
}
static audio_result counter_begin(binding *b,unsigned kind)
{
    unsigned i=(unsigned)(b-slots);ws63_iob_rx_phase_stats *h=&rx_phase[i].stats;
    uint32_t high=get32(b->env+232);uint16_t low=get16(b->env+164);
    if(h->counter_fault)return h->counter_fault;
    if(h->counter_starts==UINT32_MAX || h->counter_cancels==UINT32_MAX ||
       counter_step[i].kind || !b->env[49] || get32(b->env+236) || high>=0x800000u ||
       ((h->counter_starts || h->counter_cancels) &&
        (low!=h->counter_low || high!=h->counter_high)))return counter_fault(b,AUDIO_E_DATA);
    /* One-new-packet/flush=1 is the admitted native profile. Reserve enough
     * 39-bit counter space for the following event before programming this one. */
    if(b->env[351]!=1 || b->env[352]!=1 || b->env[353]!=1 || b->env[354]!=1 ||
       (high==0x7fffffu && (uint32_t)low+b->env[49]>=0x10000u))
        return counter_fault(b,AUDIO_E_UNSUPPORTED);
    counter_step[i].high=high;counter_step[i].low=low;
    counter_step[i].step=b->env[49];counter_step[i].kind=(uint8_t)kind;
    return AUDIO_OK;
}
static audio_result counter_finish(binding *b,unsigned kind)
{
    unsigned i=(unsigned)(b-slots);ws63_iob_rx_phase_stats *h=&rx_phase[i].stats;
    uint32_t next=(uint32_t)counter_step[i].low+counter_step[i].step;
    if(counter_step[i].kind!=kind || get16(b->env+164)!=(uint16_t)next ||
       get32(b->env+232)!=counter_step[i].high || get32(b->env+236) ||
       b->env[49]!=counter_step[i].step) return counter_fault(b,AUDIO_E_DATA);
    uint32_t high=counter_step[i].high+(next>>16);
    if(next>>16) { put32(b->env+232,high);++h->counter_wraps; }
    h->counter_high=high;h->counter_low=(uint16_t)next;
    if(kind==1)++h->counter_starts;else ++h->counter_cancels;
    counter_step[i].kind=0;return AUDIO_OK;
}
#if defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_ENABLED)
static audio_result sync_advance(binding *b,const uint8_t *info)
{
    /* Stop/fault/parent ownership lives in the formal native binding. Keep
     * cancellation housekeeping active after stop, but freeze supervision. */
    if(b->map_status.fault || (get32(b->env+80)&1u) ||
       !ws63_native_iob_tx_live(b->handle,b->config.generation))return AUDIO_OK;
    return audio_sync_watch_event(&sync_watch[b-slots],get16(info+8),b->env[49],uapi_tcxo_get_us());
}
#endif
static void event_snapshot_context(binding *,ws63_iob_event_anomaly *);
/* First two actual CANCEL program receipts, under the existing owner lock.
 * No new clock/MMIO/log/queue/application operation. Metadata only: recording
 * cannot alter the native call, counter carry, supervision or EEQ accounting. */
static __attribute__((noinline,cold)) uint8_t cancel_observation_enter(binding *b,const uint8_t *info)
{
    unsigned i=(unsigned)(b-slots);ws63_iob_cancel_trace *t=&cancel_traces[i];
    if(t->seen==UINT32_MAX){t->saturated=1;return 0;}
    ++t->seen;
    if(t->used==WS63_IOB_CANCEL_CAPACITY){++t->omitted;return 0;}
    ws63_iob_cancel_record *p=&t->records[t->used++];ws63_iob_event_anomaly *r=&p->event;
    const ws63_native_event_fence *f=&event_fences[i];
    r->seen=t->seen;r->kind=3;r->event=get16(info+8);r->group=b->groups_completed;
    r->next_group=f->next_group;r->settled_before=f->settled_before;
    r->pending_before=f->pending;r->completed_before=f->completed;r->active_before=b->env[7];
    r->group_valid=(uint8_t)(b->group_pending && !b->group_fault &&
        r->group==f->next_group && (uint16_t)r->group==r->event);
    p->info_word0=get32(info);p->env80=get32(b->env+80);
    event_snapshot_context(b,r);r->valid=1;return t->used;
}
static __attribute__((noinline,cold)) void cancel_observation_leave(binding *b,uint8_t slot,int original,int result)
{
    ws63_iob_cancel_record *p=&cancel_traces[b-slots].records[slot-1u];
    p->event.native_result=original;p->event.active_after=b->env[7];
    p->adapter_result=result;p->event.completed=1;
}
#endif
void evt_task_gle_iob_judge_flush(void *env)
{
#ifdef WS63_AUDIO_LLCP
    unsigned k=osal_irq_lock();binding *b=owned(env);
    if(b && b->config.follow_parent) (void)counter_finish(b,1);
    osal_irq_restore(k);
#endif
    /* Always preserve actual retirement/flush ownership, including on fault.
     * The formal TX producer checks the latched native fault before loading. */
    native_evt_task_gle_iob_judge_flush(env);
}
int evt_task_gle_iob_cancel_cbk(void *task,const void *info)
{
#ifdef WS63_AUDIO_LLCP
    unsigned k=osal_irq_lock();
    uint8_t *env=task?evt_task_comm_env_get(get16(task)):NULL;binding *b=owned(env);
    uint32_t generation=b?b->config.generation:0;
    uint32_t installation=b?map_trace[b-slots].header.installation:0;
    int tracked=b && b->config.follow_parent;
    uint8_t cancel_slot=0;
    if(tracked && (!info || counter_begin(b,2)!=AUDIO_OK)) { osal_irq_restore(k);return -1; }
    if(tracked)group_begin(b,info);
    if(tracked)cancel_slot=cancel_observation_enter(b,info);
    if(tracked && info) {
        unsigned i=(unsigned)(b-slots);ws63_iob_period_status *p=&period_program[i].status;
        if(p->published && !p->verified && !p->fault && b->groups_completed>p->last_old_group) {
            /* Preserve original CANCEL/counter/EEQ housekeeping below. A
             * skipped target is not a successful native configuration. */
            p->fault=AUDIO_E_CANCELLED;b->map_status.fault=p->fault;
            ws63_native_iob_fail(b->handle,b->config.generation,p->fault);
        }
    }
#if defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_ENABLED)
    audio_result sync_result=tracked?sync_advance(b,info):AUDIO_OK;
#endif
    osal_irq_restore(k);
#endif
    int result=native_evt_task_gle_iob_cancel_cbk(task,info);
#ifdef WS63_AUDIO_LLCP
    int original_result=result;
    k=osal_irq_lock();
    if(tracked && owned(env)==b && b->config.generation==generation &&
       map_trace[b-slots].header.installation==installation) {
        if(counter_finish(b,2)!=AUDIO_OK)result=-1;
        group_finish(b,result,2,task);
#if defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_ENABLED)
        /* CANCEL copies info+8 and advances env164 even when supervision
         * expires. Preserve that native work and its counter carry first. */
        if(sync_result!=AUDIO_OK && !b->map_status.fault) {
            b->map_status.fault=sync_result;
            ws63_native_iob_fail(b->handle,generation,sync_result);result=-1;
        }
#endif
        if(cancel_slot)cancel_observation_leave(b,cancel_slot,original_result,result);
    }
    osal_irq_restore(k);
#endif
    return result;
}
static int constructing(void)
{ return pending && !osal_in_interrupt() && osal_get_current_tid()==pending_owner; }
#ifdef WS63_AUDIO_LLCP
static audio_result crypto_live(const binding *);
static int WS63_NATIVE_PREP_TEXT period_identity(const binding *b)
{
    const uint8_t *e=b->env;const ws63_native_iob_config *c=&b->config;
    const volatile uint16_t *s=sed(b->handle);
    /* Fixed owned profile/identity fields only. SED event-progress bytes are
     * intentionally excluded: initial equality is not a runtime invariant. */
    return e && s && e[6]==0x83 && e[42]==c->role && e[49]==1 &&
        get32(e+104)==c->reservation_ticks && get32(e+108)==c->reservation_ticks &&
        get16(e+74)==c->first_offset_ticks && get16(e+76)==c->event_ticks &&
        get16(e+346)==c->event_count && !e[119] && get32(e+120)==c->shared_crc24 &&
        e[351]==1 && e[352]==1 && e[353]==1 && e[354]==1 && phy_matches(b,s,NULL) &&
        s[3]==(uint16_t)b->syncword && s[4]==(uint16_t)(b->syncword>>16) &&
        s[5]==(uint16_t)c->shared_crc24 && (s[6]&255u)==(c->shared_crc24>>16) &&
        (s[2]&0x0f00u)==(c->crypto_epoch?0x0f00u:0u);
}
/* Called only from the owned START path while IRQs are excluded. A future
 * tuple may be consumed in advance; only the ORIGINAL expanded event identity
 * permits the CPU-side period write. No timing/PHY initializer is called. */
static audio_result WS63_NATIVE_PREP_TEXT period_view_fields(binding *b,uint32_t period,const ws63_native_schedule_view *v)
{
    unsigned i=(unsigned)(b-slots);
    return v->node==period_program[i].node && v->configuration==period_program[i].configuration &&
        !v->pending && v->period==period && get32(b->env+100)==period &&
        v->duration8_us==(uint32_t)b->config.reservation_ticks*125u &&
        v->duration12_us==v->duration8_us && period_identity(b)?AUDIO_OK:AUDIO_E_DATA;
}
static __attribute__((noinline)) audio_result WS63_NATIVE_PREP_TEXT period_fields(binding *b,uint32_t period)
{
    ws63_native_schedule_view v;audio_result r=ws63_native_schedule_read(b->env,&v);
    return r==AUDIO_OK?period_view_fields(b,period,&v):r;
}
#if defined(WS63_AUDIO_IOB_UPDATE_ENABLED) || defined(WS63_AUDIO_PERIOD_INSTALL_TEST)
#define PERIOD_CHECKPOINT(p, step) ((p)->checkpoint=(uint8_t)(step))
#else
#define PERIOD_CHECKPOINT(p, step) ((void)0)
#endif
#ifdef WS63_AUDIO_NATIVE_PERIOD_COST
/* Caller holds the original owner IRQ exclusion. Only this first effective
 * callback is sampled, no clock on ordinary events and no new radio latch.
 * Never replace a protocol result with an observation failure. */
#if defined(__GNUC__) && !defined(__clang__)
__attribute__((noclone))
#endif
static __attribute__((noinline,cold)) void period_cost_mark(binding *b,unsigned edge,int result)
{
    if(edge>=5 || owned(b->env)!=b)return;
    ws63_iob_period_status *p=&period_program[b-slots].status;
    if(!p->published || p->generation!=b->config.generation ||
       p->installation!=map_trace[b-slots].header.installation)return;
    ws63_iob_period_cost *c=&p->cost;
    if(c->mask!=(1u<<edge)-1u){c->invalid=1;return;}
    uint64_t t=uapi_tcxo_get_us();
    if(!t || (edge && t<c->stamp[edge-1u]))c->invalid=1;
    c->stamp[edge]=t;c->mask|=(uint8_t)(1u<<edge);
#ifdef WS63_AUDIO_NATIVE_PERIOD_IRQ_CLOCK
    if(!edge) {
        c->irq_result[0]=ws63_native_llcp_irq_clock_read(&c->irq_clock[0]);
        c->irq_seen|=1u;
    }
#endif
    if(!edge)c->in_interrupt=(uint8_t)(osal_in_interrupt()!=0);
    if(edge==3)c->native_result=result;
    if(edge==4)c->wrapper_result=result;
}
extern uint8_t g_es_env[];
extern void evt_prog_push_eeq(void *,void *,unsigned);
#ifdef WS63_AUDIO_NATIVE_TEST
extern void *ws63_test_scheduler_pointer(uint32_t);
extern uint32_t ws63_test_eeq_control(void);
#endif
/* Exact two RAM relocations only; no ROM hook. Forward ALL inputs once,
 * including non-owned tasks. Original IRQ state during ROM is preserved. */
void ws63_native_eeq_push(void *node,void *queue,unsigned urgent)
{
    const uint8_t *n=node;unsigned key=osal_irq_lock();binding *b=NULL;
    uint32_t generation=0,installation=0,sequence=0;unsigned slot=2;
    if(n) {
#ifdef WS63_AUDIO_NATIVE_TEST
        void *env=ws63_test_scheduler_pointer(get32(n+4));
#else
        void *env=(void *)(uintptr_t)get32(n+4);
#endif
        b=owned(env);
    }
    if(b) {
        ws63_iob_period_status *p=&period_program[b-slots].status;
        ws63_iob_period_cost *c=&p->cost;
        if(p->published && p->verified && !p->fault && p->generation==b->config.generation &&
           p->installation==map_trace[b-slots].header.installation &&
           b->groups_completed==p->last_old_group+2u && c->mask==31 && !c->invalid &&
           get16(n+24)==p->event && get32(n+12)==p->local_tick && get16(n+26)==p->fine) {
            if(c->push_seen) {c->push_invalid=1;if(c->push_overflow<UINT8_MAX)++c->push_overflow;}
            else {
                c->push_seen=1;c->push_irq=(uint8_t)(osal_in_interrupt()!=0);
                c->node=(uint32_t)(uintptr_t)node;c->configuration=get32(n+8);
                c->word12=get32(n+12);c->word16=get32(n+16);c->word20=get32(n+20);
                c->push_event=get16(n+24);c->push_fine=get16(n+26);c->word28=get16(n+28);
                c->sed_index=get16(b->env+4);c->sed_offset=g_em_comm_sed_offset;c->urgent=(uint8_t)urgent;
                if(urgent>1 || queue!=g_es_env+80u+20u*urgent)c->push_invalid=1;
                else {
                    const uint8_t *q=queue;c->capacity=q[12];c->index_before=q[13];
                    uint32_t base=get32(q+16);
                    if(!c->capacity || c->index_before>=c->capacity || (base&1u) || base>g_em_size ||
                       (uint32_t)c->index_before*6u+6u>g_em_size-base)c->push_invalid=1;
                    else c->offset=base+(uint32_t)c->index_before*6u;
                }
                generation=p->generation;installation=p->installation;sequence=p->sequence;slot=(unsigned)(b-slots);
            }
        }
    }
    osal_irq_restore(key);
    evt_prog_push_eeq(node,queue,urgent);
    if(slot==2)return;
    key=osal_irq_lock();b=&slots[slot];ws63_iob_period_status *p=&period_program[slot].status;
    if(owned(b->env)==b && p->generation==generation && p->installation==installation &&
       p->sequence==sequence && p->verified && !p->fault) {
        ws63_iob_period_cost *c=&p->cost;
        c->push_return_us=uapi_tcxo_get_us();c->push_done=1;
#ifdef WS63_AUDIO_NATIVE_PERIOD_IRQ_CLOCK
        c->irq_result[1]=ws63_native_llcp_irq_clock_read(&c->irq_clock[1]);
        c->irq_seen|=2u;
#endif
        if(!c->push_return_us || c->push_return_us<c->stamp[4])c->push_invalid=1;
        if(!c->push_invalid) {
            c->index_after=((const uint8_t *)queue)[13];
            for(unsigned i=0;i<3;i++)c->entry[i]=*(const volatile uint16_t *)(EM_BASE+c->offset+2u*i);
#ifdef WS63_AUDIO_NATIVE_TEST
            c->control=ws63_test_eeq_control();
#else
            c->control=*(const volatile uint32_t *)(uintptr_t)0x49000444u;
#endif
            if(c->index_after!=(c->index_before+1u)%c->capacity)c->push_invalid=1;
        }
    }
    osal_irq_restore(key);
}
#endif
static __attribute__((noinline)) audio_result WS63_NATIVE_PREP_TEXT period_install(binding *b,const uint8_t *info,int *installed)
{
    unsigned i=(unsigned)(b-slots);ws63_iob_period_status *p=&period_program[i].status;
    *installed=0;
    if(!p->published || p->verified)return AUDIO_OK;
    if(p->fault)return p->fault;
    if(!info || b->groups_completed>p->last_old_group+1u)return p->fault=AUDIO_E_STALE;
    if(b->groups_completed<=p->last_old_group)return AUDIO_OK;
#ifdef WS63_AUDIO_NATIVE_PERIOD_COST
    period_cost_mark(b,0,0);
#endif
    PERIOD_CHECKPOINT(p,WS63_PERIOD_IDENTITY);
    const ws63_native_schedule_request *r=&period_program[i].request;
    if(p->writing || p->configured || !schedule_leases[i].held ||
       schedule_leases[i].sequence!=p->sequence || !schedule_leases[i].published ||
       get16(info+8)!=r->event || get32(info)!=r->tick || get16(info+10)%125u!=r->fine ||
       b->config.group_ticks!=p->old_period || get32(b->env+100)!=p->old_period ||
       b->group_pending || counter_step[i].kind)return p->fault=AUDIO_E_STALE;
    if(b->failed || b->map_status.fault || (get32(b->env+80)&1u) ||
       !ws63_native_iob_tx_live(b->handle,b->config.generation))return p->fault=AUDIO_E_STATE;
    if(!period_identity(b))return p->fault=AUDIO_E_DATA;
    PERIOD_CHECKPOINT(p,WS63_PERIOD_OLD_EEQ);
    audio_result result=ws63_native_event_check(&event_fences[i],p->last_old_group,b->env[7]);
    if(result!=AUDIO_OK)return p->fault=result==AUDIO_E_BUSY?AUDIO_E_STATE:result;
    PERIOD_CHECKPOINT(p,WS63_PERIOD_CLOCK);
    uint64_t now=uapi_tcxo_get_us();
    if(!now || now<schedule_leases[i].created_us)return p->fault=AUDIO_E_DATA;
    if(now>=r->deadline_us)return p->fault=AUDIO_E_TIMEOUT;
    uint64_t packet=((uint64_t)get32(b->env+232)<<16)|get16(b->env+164);
    if(get32(b->env+236) || get32(b->env+232)>=0x800000u)return p->fault=AUDIO_E_DATA;
    PERIOD_CHECKPOINT(p,WS63_PERIOD_GUARD);
    p->writing=1;result=period_program[i].guard(period_program[i].user,1);p->writing=0;
    if(result!=AUDIO_OK)return p->fault=result;
    /* Guard may reenter native lifetime work; never borrow a destroyed/reused
     * environment or let it silently mutate the cursor/old-reference fence. */
    PERIOD_CHECKPOINT(p,WS63_PERIOD_POST_GUARD);
    if(owned(b->env)!=b || !schedule_leases[i].held || schedule_leases[i].sequence!=p->sequence ||
       b->groups_completed!=p->last_old_group+1u || get32(b->env+100)!=p->old_period ||
       b->config.group_ticks!=p->old_period)return p->fault=AUDIO_E_STALE;
    if(b->failed || b->map_status.fault || (get32(b->env+80)&1u) ||
       !ws63_native_iob_tx_live(b->handle,b->config.generation))return p->fault=AUDIO_E_STATE;
    if(!period_identity(b))return p->fault=AUDIO_E_DATA;
    if(get32(b->env+236) || (((uint64_t)get32(b->env+232)<<16)|get16(b->env+164))!=packet)
        return p->fault=AUDIO_E_STALE;
    PERIOD_CHECKPOINT(p,WS63_PERIOD_CRYPTO);
    result=crypto_live(b);if(result!=AUDIO_OK)return p->fault=result;
    PERIOD_CHECKPOINT(p,WS63_PERIOD_POST_EEQ);
    result=ws63_native_event_check(&event_fences[i],p->last_old_group,b->env[7]);
    if(result!=AUDIO_OK)return p->fault=AUDIO_E_STATE;
    now=uapi_tcxo_get_us();
    if(!now || now<schedule_leases[i].created_us)return p->fault=AUDIO_E_DATA;
    if(now>=r->deadline_us)return p->fault=AUDIO_E_TIMEOUT;
    /* Read actual primary metadata AFTER the caller's final guard. Only the
     * native pending producer may have installed its new period; CPU env still
     * has the old value until this exact event boundary. */
    PERIOD_CHECKPOINT(p,WS63_PERIOD_SCHEDULE_READ);
    ws63_native_schedule_view v;result=ws63_native_schedule_read(b->env,&v);
    if(result!=AUDIO_OK)return p->fault=result;
    PERIOD_CHECKPOINT(p,WS63_PERIOD_LAYOUT);
    if(v.node!=period_program[i].node || v.configuration!=period_program[i].configuration ||
       v.pending || v.period!=r->period ||
       v.duration8_us!=(uint32_t)b->config.reservation_ticks*125u ||
       v.duration12_us!=v.duration8_us || !phy_matches(b,sed(b->handle),NULL))return p->fault=AUDIO_E_DATA;
    uint64_t ready=uapi_tcxo_get_us();
    if(!ready || ready<now)return p->fault=AUDIO_E_DATA;
    if(ready>=r->deadline_us)return p->fault=AUDIO_E_TIMEOUT;
    now=ready;
    p->packet_before=((uint64_t)get32(b->env+232)<<16)|get16(b->env+164);
    if(get32(b->env+236) || get32(b->env+232)>=0x800000u)return p->fault=AUDIO_E_DATA;
    PERIOD_CHECKPOINT(p,WS63_PERIOD_WRITE);
    put32(b->env+100,r->period);b->config.group_ticks=(uint16_t)r->period;
    rx_phase[i].stats.group_ticks=r->period;
    p->packet_after=((uint64_t)get32(b->env+232)<<16)|get16(b->env+164);
    p->local_tick=get32(info);p->event=get16(info+8);p->fine=(uint16_t)(get16(info+10)%125u);
    p->programmed_us=now;p->configured=1;*installed=1;
    PERIOD_CHECKPOINT(p,WS63_PERIOD_FIELDS);
    /* Reuse this call's post-guard primary SOFTWARE scheduler view. The outer
     * IRQ exclusion has not ended and no native/user writer ran since the
     * read: only TCXO/PHY reads and our CPU period stores. Recheck the full
     * original field predicate and live SED identity, without traversing the
     * same CPU-owned list again. Never retain this view across callbacks:
     * period_programmed() below deliberately obtains a fresh post-native one. */
    if(p->packet_after!=p->packet_before || period_view_fields(b,r->period,&v)!=AUDIO_OK)return p->fault=AUDIO_E_DATA;
    return AUDIO_OK;
}
static __attribute__((noinline)) audio_result WS63_NATIVE_PREP_TEXT period_programmed(binding *b,const uint8_t *info,int result)
{
    unsigned i=(unsigned)(b-slots);ws63_iob_period_status *p=&period_program[i].status;
    if(!p->published || !p->configured || p->verified || p->fault)return p->fault;
    PERIOD_CHECKPOINT(p,WS63_PERIOD_NATIVE_RETURN);
    if(!info || get16(info+8)!=p->event || b->groups_completed!=p->last_old_group+2u || result ||
       b->map_status.fault || rx_phase[i].stats.counter_fault)return p->fault=AUDIO_E_DATA;
    PERIOD_CHECKPOINT(p,WS63_PERIOD_NATIVE_FIELDS);
    audio_result r=period_fields(b,p->new_period);if(r!=AUDIO_OK)return p->fault=r;
    uint64_t next=((uint64_t)get32(b->env+232)<<16)|get16(b->env+164);
    if(get32(b->env+236) || next!=p->packet_after+1u)return p->fault=AUDIO_E_DATA;
    PERIOD_CHECKPOINT(p,WS63_PERIOD_MAP);
    const ws63_iob_event_observation *map=&map_trace[i].current;
    if(map->event!=p->event || map->local_tick!=p->local_tick || map->fine%125u!=p->fine ||
       !map->map_before_native || !map->map_after_native || !map->lm_after_native || map->native_result ||
       memcmp(map->sed_map,map->live_map,10))return p->fault=AUDIO_E_DATA;
    p->map_revision=map->revision;p->map_effective=map->instant;
    memcpy(p->sed_map,map->live_map,10);p->map_verified=1;
    p->verified=1;PERIOD_CHECKPOINT(p,WS63_PERIOD_VERIFIED);return AUDIO_OK;
}
#endif
audio_result ws63_native_iob_sync_status(uint16_t handle,uint32_t generation,ws63_iob_sync_status *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out || !generation)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_STATE;
    for(unsigned i=0;i<2;i++)if(slots[i].used && slots[i].handle==handle &&
        slots[i].config.generation==generation && owned(slots[i].env)==&slots[i]) {
        const audio_sync_watch *s=&sync_watch[i];
        *out=(ws63_iob_sync_status){generation,s->losses,s->recovered,s->active,s->lost,s->expired};
        r=AUDIO_OK;break;
    }
    osal_irq_restore(k);return r;
}
/* Scalar stores into owner storage: no frame-sized ISR temporary. */
static void phase_snapshot(ws63_iob_rx_phase *r,const binding *b,uint32_t ordinal,
    uint16_t event,uint16_t status,uint16_t window,uint32_t coarse,uint16_t fine)
{
    r->ordinal=ordinal;r->local_tick=b->last_local;r->remote_tick=b->map_status.remote_begin;
    r->reference_sequence=b->map_status.reference_sequence;
    r->reference_age_us=b->map_status.reference_age_us>UINT32_MAX?UINT32_MAX:(uint32_t)b->map_status.reference_age_us;
    r->rx_coarse=coarse;r->event=event;r->scheduled_event=b->last_event;r->status=status;
    r->fine=b->last_fine;r->remote_fine=b->last_remote_fine;r->window=window;r->rx_fine_raw=fine;
}
#ifdef WS63_AUDIO_QUERY_MEDIA
/* Retain transitions even if every initial error has bit 0 set.
 * Called once per descriptor under the existing phase owner lock. */
static int stamp_selected(ws63_rx_stamp_stats *h,uint16_t status)
{
    ++h->descriptors;
    if(!(status&WS63_RX_STATUS_DONE)) { ++h->missing;return 0; }
    if(status&1u)return ++h->sync<=2u;
    if(!(status&WS63_RX_STATUS_MASK))return ++h->clean<=4u;
    ++h->other;
    return h->other<=4u || !(h->other%8u);
}
audio_result ws63_native_iob_rx_stamp_read(uint16_t handle,uint32_t generation,
    ws63_rx_stamp_stats *out,unsigned index,ws63_iob_rx_phase *row)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out || !generation)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result result=AUDIO_E_STATE;
    for(unsigned i=0;i<2;i++)if(slots[i].handle==handle && slots[i].config.generation==generation &&
                              rx_phase[i].stats.generation==generation) {
        *out=rx_phase[i].stamp;
        if(row && index>=out->sampled)result=AUDIO_E_ARGUMENT;
        else {
            if(row) {
                *row=rx_phase[i].evidence[index];
#ifdef WS63_AUDIO_VENDOR_RX_BASE
                out->base=rx_phase[i].bases[index];
#endif
            }
            result=AUDIO_OK;
        }
        break;
    }
    osal_irq_restore(k);return result;
}
#endif
void ws63_native_iob_rx_phase_record(void *env,uint16_t event,uint16_t status,
    uint32_t rx_coarse,uint16_t rx_fine_raw)
{
    unsigned k=osal_irq_lock();binding *b=owned(env);
    if(b && b->config.follow_parent && b->have_schedule) {
        unsigned i=(unsigned)(b-slots);ws63_iob_rx_phase_stats *h=&rx_phase[i].stats;
#ifdef WS63_AUDIO_PCM_SESSION
        ws63_rx_status_record(&rx_status[i],status);
#endif
        if(h->descriptors!=UINT32_MAX) {
            uint32_t ordinal=++h->descriptors;
            h->event_step=((const uint8_t *)env)[49];
            int error=!(status&0x8000u) || (status&0x3b3fu);
            if(status&1u)++h->bit0;
            if(!(status&0x8000u))++h->missing_done;
            if(error) {
                if(!h->errors) { h->first_error_ordinal=ordinal;h->first_error_event=event; }
                ++h->errors;h->last_error_ordinal=ordinal;h->last_error_event=event;
            }
            volatile uint16_t *s=sed(b->handle);
            if(s && h->samples<16 && (ordinal<=4 || !(ordinal%32u))) {
                ws63_iob_rx_phase *r=&rx_phase[i].rows[h->samples++];
                phase_snapshot(r,b,ordinal,event,status,s[10],rx_coarse,rx_fine_raw);
            }
            if(s && error && h->error_samples<WS63_IOB_RX_ERROR_SAMPLES)
                phase_snapshot(&rx_phase[i].error_rows[h->error_samples++],b,ordinal,
                    event,status,s[10],rx_coarse,rx_fine_raw);
#ifdef WS63_AUDIO_QUERY_MEDIA
            ws63_rx_stamp_stats *t=&rx_phase[i].stamp;
            if(stamp_selected(t,status)) {
                if(!s || t->sampled>=WS63_RX_STAMP_CAPACITY)++t->overflow;
                else {
                    unsigned slot=t->sampled++;
                    phase_snapshot(&rx_phase[i].evidence[slot],b,ordinal,
                                   event,status,s[10],rx_coarse,rx_fine_raw);
#ifdef WS63_AUDIO_VENDOR_RX_BASE
                    /* Hardware may advance during either read. Keep both, never
                     * retry, write the SED, or use them for RX acceptance. */
                    for(unsigned pass=0;pass<2;++pass) {
                        uint16_t *words=rx_phase[i].bases[slot].words[pass];
                        words[0]=s[35];
                        words[1]=s[36];
                        words[2]=s[37]&127u;
                    }
#endif
                }
            }
#endif
        } else h->saturated=1;
    }
    osal_irq_restore(k);
}
audio_result ws63_native_iob_rx_phase_read(uint16_t handle,uint32_t generation,
    ws63_iob_rx_phase_stats *out,unsigned index,ws63_iob_rx_phase *row)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out || !generation)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result result=AUDIO_E_STATE;
    for(unsigned i=0;i<2;i++)if(slots[i].handle==handle && slots[i].config.generation==generation &&
                              rx_phase[i].stats.generation==generation) {
        *out=rx_phase[i].stats;
        out->sync_closed=sync_watch[i].closed;out->sync_missing=sync_watch[i].missing;
        out->sync_losses=sync_watch[i].losses;out->sync_recovered=sync_watch[i].recovered;
        out->sync_lost=sync_watch[i].lost;out->sync_expired=sync_watch[i].expired;
        if(row && index>=out->samples)result=AUDIO_E_ARGUMENT;
        else { if(row)*row=rx_phase[i].rows[index];result=AUDIO_OK; }
        break;
    }
    osal_irq_restore(k);return result;
}
audio_result ws63_native_iob_rx_error_read(uint16_t handle,uint32_t generation,
    ws63_iob_rx_phase_stats *out,unsigned index,ws63_iob_rx_phase *row)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out || !generation)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result result=AUDIO_E_STATE;
    for(unsigned i=0;i<2;i++)if(slots[i].handle==handle && slots[i].config.generation==generation &&
                              rx_phase[i].stats.generation==generation) {
        *out=rx_phase[i].stats;
        if(row && index>=out->error_samples)result=AUDIO_E_ARGUMENT;
        else { if(row)*row=rx_phase[i].error_rows[index];result=AUDIO_OK; }
        break;
    }
    osal_irq_restore(k);return result;
}
audio_result ws63_native_iob_rx_status_read(uint16_t handle,uint32_t generation,
    ws63_rx_status_summary *out,unsigned index,ws63_rx_status_bin *bin)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out || !generation)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_PCM_SESSION
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_STATE;
    for(unsigned i=0;i<2;i++)if(slots[i].handle==handle && slots[i].config.generation==generation &&
                              rx_status[i].summary.generation==generation) {
        if(bin && index>=rx_status[i].summary.used)r=AUDIO_E_ARGUMENT;
        else {*out=rx_status[i].summary;if(bin)*bin=rx_status[i].bins[index];r=AUDIO_OK;}
        break;
    }
    osal_irq_restore(k);return r;
#else
    (void)handle;(void)index;(void)bin;return AUDIO_E_UNSUPPORTED;
#endif
}
static const unsigned map_offsets[5]={14,15,16,69,70};
static void write_map(volatile uint16_t *s,const uint8_t map[10])
{
    for(unsigned n=0;n<5;n++) s[map_offsets[n]]=get16(map+2*n);
    s[70]|=0x8000u;s[8]=(uint16_t)((s[8]|0x8000u)&0xff7fu);s[93]&=0xff7fu;
}
static int map_matches(volatile uint16_t *s,const uint8_t map[10])
{
    if(!s) return 0;
    for(unsigned n=0;n<5;n++) if((s[map_offsets[n]]&(n==4?0x7fffu:0xffffu))!=get16(map+2*n)) return 0;
    return (s[8]&0x8080u)==0x8000u && (s[70]&0x8000u) && !(s[93]&0x80u);
}
static __attribute__((noinline)) WS63_NATIVE_PREP_TEXT int post_map_readback(const volatile uint16_t *s,
    const uint8_t expected[10],uint8_t observed[10])
{
    if(!s)return 0;
    /* Use the same actual EM values for the verdict and the retained map.
     * The high bit of the last halfword is a control bit, not a map bit. */
    for(unsigned n=0;n<4;n++)put16(observed+2*n,s[map_offsets[n]]);
    const uint16_t tail=s[map_offsets[4]];
    put16(observed+8,(uint16_t)(tail&0x7fffu));
    return !memcmp(observed,expected,10) &&
        (s[8]&0x8080u)==0x8000u && (tail&0x8000u) && !(s[93]&0x80u);
}

void evt_task_gle_iob_init_sed(void *opaque)
{
    uint8_t *env=opaque;
    unsigned key=osal_irq_lock();
    binding *b=owned(env);
    if (!b && constructing() && !pending->env && pending_handle &&
        *pending_handle==get16(env+56) && get16(env+40)==*pending_handle &&
        evt_task_comm_env_get(*pending_handle)==env && em_get_sed_type(*pending_handle)==9) {
        b=pending; b->env=env; b->handle=*pending_handle;
    }
    if(b && b->crypto_owned) {
        b->failed=1;b->admission=b->map_status.fault=AUDIO_E_SECURITY;
#ifdef WS63_AUDIO_LLCP
        if(b->scheduler_called)ws63_native_iob_fail(b->handle,b->config.generation,AUDIO_E_SECURITY);
#endif
        osal_irq_restore(key);return; /* never reset a live nonce counter */
    }
    if (b) {
        const ws63_native_iob_config *c=&b->config;
        if (!sed(b->handle) || env[42]!=c->role) {
            b->failed=1; osal_irq_restore(key); return;
        }
        put32(env+100,c->group_ticks);
        put32(env+104,c->reservation_ticks); put32(env+108,c->reservation_ticks);
        put16(env+74,c->first_offset_ticks); put16(env+76,c->event_ticks);
#ifdef WS63_AUDIO_VENDOR_FT2
        /* Require LM to have consumed legacy +23 and +32 correctly. */
        if(!ft2_env(env)) { b->failed=1;osal_irq_restore(key);return; }
#else
        if(c->phy_profile!=WS63_IOB_PHY_GFSK2M) {
            const int psk=c->phy_profile==WS63_IOB_PHY_PSK4M_MCS10;
            env[60]=env[61]=(uint8_t)(psk?2:0);
            env[62]=env[63]=(uint8_t)(psk?4:0);
        }
        /* GFSK2M arrives through the stock legacy bandwidth fields.
         * Let stock SED construction consume them and check the result. */
#endif
        env[119]=0; put32(env+120,c->shared_crc24);
        env[351]=env[352]=env[353]=env[354]=1;
    }
    osal_irq_restore(key);
    native_evt_task_gle_iob_init_sed(env);
    /* All original initializers have now run. The create_es_task gate below
     * checks readback before the very first scheduler call. */
    key=osal_irq_lock();
    if (b && owned(env)==b) {
#ifndef WS63_AUDIO_VENDOR_FT2
        volatile uint16_t *s=sed(b->handle);
        if(s)install_phy(b,s);else b->failed=1;
#endif
        /* For FT2 the wrapped update is the only writer. The end of native
         * initialization is an independent check for later overwrites. */
        /* Geometry is initialized here, but a child key/IV is not consumed
         * until the pure publication guard succeeds below. A parent reference
         * can advance between these original constructor callbacks. */
        b->installed=(uint8_t)!b->failed;
        if(b->config.phy_profile && !observe_phy(b))b->failed=1;
    }
    osal_irq_restore(key);
}

void evt_task_gle_iob_update_sed(void *env)
{
#ifdef WS63_AUDIO_VENDOR_FT2
    unsigned before=osal_irq_lock();binding *prior=owned(env);
    if(prior && prior->installed && !phy_matches(prior,sed(prior->handle),NULL)) {
        (void)observe_phy(prior);prior->failed=1;
        prior->map_status.fault=AUDIO_E_DATA;
        if(prior->scheduler_called)ws63_native_iob_fail(prior->handle,prior->config.generation,AUDIO_E_DATA);
        osal_irq_restore(before);return;
    }
    osal_irq_restore(before);
#endif
    native_evt_task_gle_iob_update_sed(env);
    unsigned key=osal_irq_lock(); binding *b=owned(env);
    if (b) {
        volatile uint16_t *s=sed(b->handle);
        if (!s) { b->failed=1; }
        else {
            s[3]=(uint16_t)b->syncword; s[4]=(uint16_t)(b->syncword>>16);
            install_phy(b,s);
#ifdef WS63_AUDIO_VENDOR_FT2
            if(b->failed || !phy_matches(b,s,NULL)) {
                b->failed=1;b->map_status.fault=AUDIO_E_DATA;
                if(b->installed) (void)observe_phy(b);
                if(b->scheduler_called)ws63_native_iob_fail(b->handle,b->config.generation,AUDIO_E_DATA);
                osal_irq_restore(key);return;
            }
#endif
            if(b->config.map_valid) {
                write_map(s,b->config.sed_map);
            }
        }
    }
    osal_irq_restore(key);
}

void evt_task_gle_iob_init_link_param(void *opaque)
{
    unsigned key=osal_irq_lock();binding *b=owned(opaque);
    if(b && b->crypto_owned) {
        b->failed=1;b->admission=b->map_status.fault=AUDIO_E_SECURITY;
#ifdef WS63_AUDIO_LLCP
        if(b->scheduler_called)ws63_native_iob_fail(b->handle,b->config.generation,AUDIO_E_SECURITY);
#endif
        osal_irq_restore(key);return;
    }
    osal_irq_restore(key);
    native_evt_task_gle_iob_init_link_param(opaque);
    key=osal_irq_lock();b=owned(opaque);
    if (b) {
        volatile uint16_t *s=sed(b->handle);
        if (!s) { b->failed=1; }
        else {
            uint16_t n=b->config.event_count;
            s[49]=(uint16_t)((s[49]&0xff00u)|n);
            s[31]=(uint16_t)((s[31]&0xe000u)|n);
            s[45]=(uint16_t)((s[45]&0x00ffu)|((uint32_t)n<<8));
            put16((uint8_t *)opaque+346,n); /* event-start reuses this copy */
        }
    }
    osal_irq_restore(key);
}

static audio_result crypto_live(const binding *b)
{
    if(!b->config.crypto_epoch)return AUDIO_OK;
#ifdef WS63_AUDIO_PARENT_AUTH
    return ws63_parent_crypto_iob_live(b->config.parent_acb,b->config.generation,
        b->config.crypto_epoch,b->config.shared_pid,b->handle);
#else
    return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result ws63_native_iob_secure(uint16_t handle,uint32_t generation)
{
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_SECURITY;
    for(unsigned i=0;i<2;i++)if(slots[i].used && slots[i].handle==handle &&
        slots[i].config.generation==generation && slots[i].config.crypto_epoch &&
        slots[i].crypto_owned && slots[i].installed && !slots[i].failed &&
        slots[i].env && evt_task_comm_env_get(handle)==slots[i].env) {
        r=crypto_live(&slots[i]);break;
    }
    osal_irq_restore(k);return r;
}
static int matches_layout(binding *b,unsigned protection)
{
    const uint8_t *e=b->env; const ws63_native_iob_config *c=&b->config;
    volatile uint16_t *s=sed(b->handle);
    if(s && c->map_valid) {
        if(!map_matches(s,c->sed_map)) return 0;
    }
    return s && b->installed && !b->failed && e[6]==0x83 && e[42]==c->role &&
        get32(e+100)==c->group_ticks && get32(e+104)==c->reservation_ticks &&
        get32(e+108)==c->reservation_ticks && get16(e+74)==c->first_offset_ticks &&
        get16(e+76)==c->event_ticks && get16(e+346)==c->event_count &&
        phy_matches(b,s,NULL) && !e[119] &&
        get32(e+120)==c->shared_crc24 && e[351]==1 && e[352]==1 && e[353]==1 && e[354]==1 &&
        s[3]==(uint16_t)b->syncword && s[4]==(uint16_t)(b->syncword>>16) &&
        s[5]==(uint16_t)c->shared_crc24 && (s[6]&0xffu)==(c->shared_crc24>>16) &&
        (s[2]&0x0f00u)==protection &&
        (s[78]&0x1ffu)==c->first_offset_ticks && s[50]==c->event_ticks &&
        s[49]==(uint16_t)(0x1100u|c->event_count) &&
        (s[31]&0x1fffu)==c->event_count && (s[45]>>8)==c->event_count;
}
static int matches(binding *b)
{ return matches_layout(b,b->config.crypto_epoch?0x0f00u:0u) && crypto_live(b)==AUDIO_OK; }

#ifdef WS63_AUDIO_LLCP
/* Capture exactly the original constructor's argument while its stack borrow
 * is live. No reconstruction, scheduler writes, result changes or new owner.
 * All unowned tasks retain the original entry unchanged. Duplicate/malformed
 * captures only disable the later full-update API, never change native start. */
int evt_task_comm_task_start(void *env,const void *parameters)
{
    unsigned key=osal_irq_lock();binding *b=owned(env);
    if(b && b->scheduler_called) {
        if(!b->scheduler_template_seen && parameters && !((uintptr_t)parameters&3u)) {
            memcpy(b->scheduler_template.bytes,parameters,sizeof(b->scheduler_template.bytes));
            b->scheduler_template_seen=1;
            if(get32(b->scheduler_template.bytes)!=get32(b->env) ||
               b->scheduler_template.bytes[28]!=0x83 || b->scheduler_template.bytes[30]!=2 ||
               b->scheduler_template.bytes[31]!=5)b->scheduler_template_seen=2;
        } else b->scheduler_template_seen=2;
    }
    osal_irq_restore(key);
    return native_evt_task_comm_task_start(env,parameters);
}
#endif
int evt_task_gle_iob_create_es_task(void *env, const void *parameters)
{
    unsigned key=osal_irq_lock(); binding *b=owned(env);
    /* Only this exact, still-unpublished constructor may see plaintext SED
     * geometry for a requested secure child. Runtime/unowned callers keep the
     * full security predicate and cannot acquire another installation path. */
    unsigned deferred=(unsigned)(b && constructing() && b==pending &&
        b->config.crypto_epoch && !b->crypto_owned && b->config.follow_parent && b->config.guard);
    if(b && b->config.phy_profile && !observe_phy(b))b->failed=1;
    if(b && b->config.follow_parent) {
        b->lm=lm_comm_get_desc_env(b->handle);
        if(!b->lm || b->handle==b->config.parent_acb) b->failed=1;
    }
    if ((constructing() && b!=pending) ||
        (b && (!(deferred?matches_layout(b,0):matches(b)) || b->scheduler_called))) {
        if (pending && constructing()) { pending->failed=1; }
        if (b) { b->failed=1; }
        osal_irq_restore(key); return -1; /* native create/fsm_create unwind */
    }
    if(b && b->config.guard) {
        b->admission=b->config.guard(b->config.guard_user,b->handle,0);
#ifdef WS63_AUDIO_PARENT_AUTH
        if(b->admission==AUDIO_OK && deferred) {
            b->admission=ws63_parent_crypto_install_iob(b->config.parent_acb,
                b->config.generation,b->config.crypto_epoch,b->config.shared_pid,b->handle,b->config.role);
            /* Track partial writes before testing the result. A failed enable
             * still burns its identity and retains real ownership until reap. */
            b->crypto_owned=(uint8_t)ws63_parent_crypto_iob_owned(b->config.parent_acb,
                b->config.generation,b->config.crypto_epoch,b->handle);
        }
#endif
        if(b->admission==AUDIO_OK)b->admission=crypto_live(b);
        if(b->admission==AUDIO_OK && !matches(b))b->admission=AUDIO_E_DATA;
        if(b->admission!=AUDIO_OK) { b->failed=1;osal_irq_restore(key);return -1; }
        b->scheduler_called=1;
        int status=native_evt_task_gle_iob_create_es_task(env,parameters);
        if(!status) {
            b->admission=b->config.guard(b->config.guard_user,b->handle,1);
            if(b->admission==AUDIO_OK)b->admission=crypto_live(b);
            if(b->admission!=AUDIO_OK) b->failed=1;
        }
        /* Never return a synthetic native error after successful publication:
         * native create would free its event while the scheduler still owns it. */
        osal_irq_restore(key);return status;
    }
    if (b) { b->scheduler_called=1; }
    osal_irq_restore(key);
    return native_evt_task_gle_iob_create_es_task(env,parameters);
}

audio_result ws63_native_iob_sync_acquired(void *env)
{
#ifdef WS63_AUDIO_LLCP
    unsigned k=osal_irq_lock();binding *b=owned(env);audio_result r=AUDIO_OK;
    if(b && b->config.follow_parent && b->config.role==1) {
        if(schedule_leases[b-slots].held) { osal_irq_restore(k);return AUDIO_E_BUSY; }
        volatile uint16_t *s=sed(b->handle);uint8_t *e=env;
        uint16_t fine=get16(e+142),instant=get16(e+140);
        uint32_t reason=(!s?WS63_ACQUIRE_NO_SED:0u) |
            (!b->have_schedule?WS63_ACQUIRE_NO_SCHEDULE:0u) |
            (fine>125?WS63_ACQUIRE_FINE:0u) |
            (b->pending_window?WS63_ACQUIRE_PENDING:0u) |
            ((uint16_t)(instant-b->last_event)!=2u*e[49]?WS63_ACQUIRE_INSTANT:0u);
        if(reason)r=AUDIO_E_DATA;
        else {
            uint32_t tick=get32(e+144);
            /* The pinned producer writes125-(RX fine&0x3ff), including125
             * for a valid raw0. Canonicalize that endpoint before the existing
             *40us advance, as the RX reservation projection already does.
             * This preserves the same instant; it does not extend a window. */
            uint8_t normalized=(uint8_t)(fine==125);
            if(normalized) {tick=(tick+1u)&AUDIO_RADIO_MASK;fine=0;}
            if(fine<40) { tick=(tick-1u)&AUDIO_RADIO_MASK;fine+=125; }
            fine-=40;
            uint32_t update[4]={get32(e),get32(e+100),tick,(uint32_t)fine|((uint32_t)instant<<16)};
            if(evt_sched_update_acl_param_with_instant(update)) {r=AUDIO_E_RESOURCE;reason=WS63_ACQUIRE_NATIVE_UPDATE;}
            else {
                put32(e+144,tick);put16(e+142,fine);
                b->apply_event=instant;b->pending_window=1;
                s[10]=b->acquisition_window;
                ++b->map_status.acquisition_adjustments;
                if(normalized && !b->map_status.normalization_seen) {
                    b->map_status.normalized_event=instant;b->map_status.normalized_fine=fine;
                    b->map_status.normalized_tick=tick;b->map_status.normalization_seen=1;
                }
            }
        }
        if(r!=AUDIO_OK) {
            ws63_iob_acquire_fault *f=&rx_phase[b-slots].stats.acquire_fault;
            if(!f->reason)*f=(ws63_iob_acquire_fault){.generation=b->config.generation,
                .installation=map_trace[b-slots].header.installation,.reason=reason,.coarse=get32(e+144),.result=r,
                .fine=get16(e+142),.instant=get16(e+140),.scheduled_event=b->last_event,
                .completed_event=get16(e+148),.window=s?s[10]:0,.step=e[49],
                .have_schedule=b->have_schedule,.pending=b->pending_window,.sed_valid=(uint8_t)(s!=NULL)};
            b->map_status.fault=r;
        }
    }
    osal_irq_restore(k);return r;
#else
    (void)env;return AUDIO_OK;
#endif
}

/* Formal PCM caller has checked descriptor status/security, parent liveness and
 * stop state. This owns the native scheduler boundary, not the application.
 * Same future-instant ABI as first-lock acquisition, with unchanged80us window.
 * No new source origin, buffer, credit or application callback here. */
#if defined(WS63_AUDIO_LLCP) && (defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_ENABLED))
static int sync_in_reservation(const binding *b,uint32_t coarse,uint16_t raw)
{
    if(raw>125 || coarse>AUDIO_RADIO_MASK)return 0;
    unsigned fine=125u-raw;
    if(fine==125) { fine=0;coarse=(coarse+1u)&AUDIO_RADIO_MASK; }
    uint32_t delta=(coarse-b->last_local)&AUDIO_RADIO_MASK;
    if(delta>(uint32_t)b->config.reservation_ticks+1u)return 0;
    int32_t offset=(int32_t)(delta*125u+fine)-(int32_t)b->last_fine;
    /* One native tick guard, not a measured cross-device calibration bound. */
    return offset>=0 && (uint32_t)offset<=(uint32_t)b->config.reservation_ticks*125u+125u;
}
#endif
audio_result ws63_native_iob_sync_track(void *env,uint16_t event,uint32_t coarse,uint16_t raw)
{
#ifdef WS63_AUDIO_LLCP
    unsigned k=osal_irq_lock();binding *b=owned(env);audio_result r=AUDIO_OK;
#if defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_ENABLED)
    if(b && !b->map_status.fault && b->config.follow_parent && b->have_schedule &&
       !(get32((const uint8_t *)env+80)&1u) && ws63_native_iob_tx_live(b->handle,b->config.generation)) {
        /* Caller has checked native CRC/MIC/done, parent ownership and stop.
         * Only a current event with an in-reservation timestamp refreshes
         * radio supervision. Pending centering must not hide good RX. */
        if(event==b->last_event && event==sync_watch[b-slots].event && sync_in_reservation(b,coarse,raw)) {
            r=audio_sync_watch_observe(&sync_watch[b-slots],event,uapi_tcxo_get_us());
            if(r!=AUDIO_OK) {
                b->map_status.fault=r;osal_irq_restore(k);return r;
            }
        } else {
            if(rx_phase[b-slots].stats.sync_invalid<UINT32_MAX)++rx_phase[b-slots].stats.sync_invalid;
            else rx_phase[b-slots].stats.saturated=1;
            /* CANCEL may have advanced supervision beyond last START. An
             * old descriptor must not steer the next receive reservation. */
            if(sync_watch[b-slots].event!=b->last_event) { osal_irq_restore(k);return AUDIO_OK; }
        }
    }
#endif
    if(b && b->config.follow_parent && b->config.role==1) {
        uint8_t *e=env;ws63_iob_rx_phase_stats *h=&rx_phase[b-slots].stats;
        if(b->map_status.fault) r=b->map_status.fault;
        else if(schedule_leases[b-slots].held) ++h->track_busy;
        else if(!b->have_schedule || !e[118] || b->pending_window || (get32(e+80)&1u)) ++h->track_busy;
        else if(!e[49] || event!=b->last_event || raw>125 || coarse>AUDIO_RADIO_MASK) {
            ++h->track_invalid; /* Never update from stale/malformed evidence. */
        } else if(h->track_pending) ++h->track_busy;
        else {
            ++h->track_seen;
            uint32_t tick=coarse;unsigned fine=125u-raw;
            if(fine==125u) { fine=0;tick=(tick+1u)&AUDIO_RADIO_MASK; }
            uint32_t delta=(tick-b->last_local)&AUDIO_RADIO_MASK;
            int32_t dt=delta>=(1u<<29)?-(int32_t)(((b->last_local-tick)&AUDIO_RADIO_MASK)):(int32_t)delta;
            /* Check coarse range before multiplying; valid samples should be
             * near the40us center, never an arbitrary modulo-clock distance. */
            if(dt < -1 || dt > 1) { ++h->track_invalid; }
            else {
                int32_t error=dt*125+(int32_t)fine-b->last_fine-40;
                int32_t magnitude=error<0?-error:error;
                h->track_last_error_us=error;
                if(magnitude>h->track_max_error_us)h->track_max_error_us=magnitude;
                if(magnitude>32) ++h->track_invalid;
                else if(magnitude>=4) {
                    /* Stage two future groups, matching audited first-lock
                     * lead. Fine normalization may cross either clock wrap. */
                    tick=(tick+2u*b->config.group_ticks)&AUDIO_RADIO_MASK;
                    if(fine<40) { tick=(tick-1u)&AUDIO_RADIO_MASK;fine+=125; }
                    fine-=40;
                    uint16_t instant=(uint16_t)(event+2u*e[49]);
                    uint32_t update[4]={get32(e),b->config.group_ticks,tick,
                        fine|((uint32_t)instant<<16)};
                    if(evt_sched_update_acl_param_with_instant(update))r=AUDIO_E_RESOURCE;
                    else {
                        b->track_tick=tick;b->track_fine=(uint16_t)fine;b->track_event=instant;
                        put32(e+144,tick);put16(e+142,(uint16_t)fine);put16(e+140,instant);
                        ++h->track_requested;h->track_pending=1;
                    }
                }
            }
        }
        if(r!=AUDIO_OK) { h->track_fault=r;b->map_status.fault=r; }
    }
    osal_irq_restore(k);return r;
#else
    (void)env;(void)event;(void)coarse;(void)raw;return AUDIO_OK;
#endif
}


#ifdef WS63_AUDIO_LLCP
/* Called under the existing IRQ lock, only on a rejected owned START. Scalar
 * writes into per-owner storage; no allocation, clock reads, print or callback.
 * Retained/reset by the same generation lifecycle as the RX phase evidence. */
static __attribute__((noinline)) void start_fault_record(binding *b,const uint8_t *info,
    uint32_t stage,audio_result error,uint32_t expected)
{
    ws63_iob_start_fault *f=&rx_phase[b-slots].stats.start_fault;
    if(f->stage)return;
    f->error=error;f->expected=expected;f->role=b->config.role;
    /* An internal publication/install guard may have safely destroyed the
     * native environment. Its failed boundary still needs a diagnostic, but
     * a missing env must never be dereferenced or reported as a valid step. */
    f->have_schedule=b->have_schedule;f->step=b->env?b->env[49]:0;f->info_valid=(uint8_t)(info!=NULL);
    if(info) { f->local=get32(info);f->fine=get16(info+10);f->event=get16(info+8); }
    f->previous_local=b->last_local;f->previous_event=b->last_event;f->previous_fine=b->last_fine;
    f->track_tick=b->track_tick;f->track_event=b->track_event;f->track_fine=b->track_fine;
    f->stage=stage;
}
#endif
int WS63_NATIVE_PREP_TEXT evt_task_gle_iob_start_cbk(void *task,const void *event_info)
{
#ifdef WS63_AUDIO_LLCP
    int period_applied=0;
    binding *sample_owner=NULL,*counter_owner=NULL;
    unsigned sample_index=8,change_index=WS63_IOB_MAP_CHANGE_CAPACITY;
    uint32_t sample_generation=0,counter_generation=0,sample_installation=0,counter_installation=0;
    unsigned k=osal_irq_lock();
    uint8_t *env=task?evt_task_comm_env_get(get16(task)):NULL;
    binding *b=owned(env);
#ifdef WS63_AUDIO_PCM_IRQ_IOB_SPAN
    const int observe=b && b->config.follow_parent && event_info &&
        ws63_irq_iob_begin(b->config.generation,b->handle,get16((const uint8_t *)event_info+8));
#endif
    if(b && b->config.phy_profile && (b->failed || !observe_phy(b))) {
        b->failed=1;b->map_status.fault=AUDIO_E_DATA;
        ws63_native_iob_fail(b->handle,b->config.generation,AUDIO_E_DATA);
        osal_irq_restore(k);return -1;
    }
    if(b && b->config.follow_parent) {
        if(b->map_status.fault) { osal_irq_restore(k);return -1; }
        audio_result secure=crypto_live(b);
        if(secure!=AUDIO_OK) {
            start_fault_record(b,event_info,WS63_START_SECURITY,secure,0);
            b->map_status.fault=secure;
            ws63_native_iob_fail(b->handle,b->config.generation,secure);
            osal_irq_restore(k);return -1;
        }
        /* Match the original skip/stop gates before touching the map. */
        if(event_info && env[49] && !(get32(env+80)&1u) &&
           (uint16_t)(get16((const uint8_t *)event_info+8)-get16(env+150))%env[49]==0) {
            const uint8_t *info=event_info;ws63_event_map map;
            audio_radio_instant start={(get32(info)-1u)&AUDIO_RADIO_MASK,
                (uint16_t)(get16(info+10)%125u)};
            /* Whole REAL local reservation, including initial RX advance.
             * +/-125us is a conservative map-boundary guard, not a proven
             * clock calibration/latency error bound. Do not add fixed500us:
             * native T scheduling changes after valid reception. */
            /* Default path has no armed period job: do not enter the larger
             * snapshot/guard frame or traverse the native scheduler list. */
            audio_result r=AUDIO_OK;
            if(period_program[b-slots].status.published && !period_program[b-slots].status.verified)
                r=period_install(b,info,&period_applied);
#ifdef WS63_AUDIO_NATIVE_PERIOD_COST
            if(period_applied)period_cost_mark(b,1,r);
#endif
            if(r!=AUDIO_OK)start_fault_record(b,info,WS63_START_PERIOD,r,0);
            if(r==AUDIO_OK) {
                ws63_iob_start_fault *f=&rx_phase[b-slots].stats.start_fault;
                r=ws63_native_llcp_event_map(b->config.parent_acb,b->config.generation,
                    start,(uint32_t)b->config.reservation_ticks*125u+250u,&map,f->stage?NULL:&f->map_reject);
            }
            if(r!=AUDIO_OK)start_fault_record(b,info,WS63_START_EVENT_MAP,r,0);
            if(r==AUDIO_OK && !b->map_status.events && b->config.first_map.valid) {
                const ws63_first_map *first=&b->config.first_map;
                if(start.coarse!=first->local_begin.coarse || start.fine_us!=first->local_begin.fine_us ||
                   first->span_us!=(uint32_t)b->config.reservation_ticks*125u+250u)r=AUDIO_E_STALE;
                else r=ws63_native_llcp_first_map_check(b->config.parent_acb,b->config.generation,first,&map);
                if(r!=AUDIO_OK) {
                    ws63_iob_start_fault *f=&rx_phase[b-slots].stats.start_fault;
                    if(!f->stage) {f->first_map_observed=map;f->first_map_observed_valid=1;}
                    start_fault_record(b,info,WS63_START_FIRST_MAP,r,first->local_begin.coarse);
                }
            }
            /* Project only after checking the unmodified parent timeline.
             * map stays intact for both first and transition witnesses. */
            const uint8_t *child_map=map.sed_map;
#if defined(WS63_AUDIO_VENDOR_CHILD_MAP) || defined(WS63_AUDIO_PCM_GFSK2M_DIAG)
            uint8_t centres[10];
            if(r==AUDIO_OK && ws63_iob_uses_child_centres(&b->config)) {
                r=ws63_iob_child_map(&b->config,map.sed_map,centres);
#ifdef WS63_AUDIO_VENDOR_B2_MAP
                /* Check even the new parent's projection for usability. The
                 * child's centres come from the separately authenticated B2
                 * map, matched to first_map at OPEN. A group update fences
                 * this candidate instead of silently keeping an old map. */
                const ws63_first_map *bound=&b->config.first_map;
                if(r==AUDIO_OK)r=ws63_vendor_b2_map_check(b->config.parent_acb,
                    b->config.generation,b->config.crypto_epoch,bound);
                if(r==AUDIO_OK)r=ws63_iob_child_map(&b->config,bound->sed_map,centres);
#endif
                if(r!=AUDIO_OK)start_fault_record(b,info,WS63_START_MAP_INSTALL,r,0);
                else child_map=centres;
            }
#endif
            volatile uint16_t *s=sed(b->handle);
            if(r==AUDIO_OK && (!s || !b->lm || lm_comm_get_desc_env(b->handle)!=b->lm)) {
                r=AUDIO_E_STATE;start_fault_record(b,info,WS63_START_OWNER,r,0);
            }
            uint16_t counter=get16(info+8);
#if defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_ENABLED)
            if(r==AUDIO_OK) {
                r=sync_advance(b,info);
                if(r!=AUDIO_OK)start_fault_record(b,info,WS63_START_SYNC,r,0);
            }
#endif
            ws63_iob_rx_phase_stats *tracking=&rx_phase[b-slots].stats;
            if(r==AUDIO_OK && tracking->track_pending &&
               (uint16_t)(counter-b->track_event)<0x8000u) {
                uint16_t gap=(uint16_t)(counter-b->track_event);
                uint32_t expected=(b->track_tick+(uint32_t)(gap/env[49])*b->config.group_ticks)&AUDIO_RADIO_MASK;
                if(gap%env[49] || get32(info)!=expected || get16(info+10)%125u!=b->track_fine) {
                    r=AUDIO_E_STALE;tracking->track_fault=r;
                    start_fault_record(b,info,WS63_START_TRACK_APPLY,r,expected);
                } else { tracking->track_pending=0;++tracking->track_applied; }
            }
            if(r==AUDIO_OK && b->config.role==1) {
                if(b->have_schedule && !period_applied) {
                    uint16_t gap=(uint16_t)(counter-b->last_event);
                    if(!gap || gap>=0x8000u || gap%env[49]) {
                        r=AUDIO_E_STALE;start_fault_record(b,info,WS63_START_EVENT_STEP,r,0);
                    }
                    else {
                        uint32_t expected=(b->last_local+(uint32_t)(gap/env[49])*b->config.group_ticks)&AUDIO_RADIO_MASK;
                        uint32_t delta=(get32(info)-expected)&AUDIO_RADIO_MASK;
                        /* The first native acquisition moves by half its1ms
                         * window. Larger jumps require recovery, not guessing. */
                        if(delta>8u && delta<AUDIO_RADIO_MASK-7u) {
                            r=AUDIO_E_STALE;start_fault_record(b,info,WS63_START_COARSE_PHASE,r,expected);
                        }
                        else if(delta) {
                            uint32_t offset=(get32(env+84)-delta)&AUDIO_RADIO_MASK;
                            put32(env+84,offset);s[80]=(uint16_t)offset;
                            s[81]=(uint16_t)((s[81]&0xc000u)|(offset>>16));
                            ++b->map_status.clock_adjustments;
                        }
                    }
                } else b->acquisition_window=s[10];
                if(r==AUDIO_OK) {
                    put16(env+72,(uint16_t)(get16(info+10)%125u));
                    if(b->pending_window && (uint16_t)(counter-b->apply_event)<0x8000u) {
                        s[10]=(uint16_t)((s[10]&0x4000u)|80u);b->pending_window=0;
                    }
                }
            }
            if(r==AUDIO_OK) {
                b->last_local=get32(info);b->last_event=counter;b->have_schedule=1;
                b->last_fine=(uint16_t)(get16(info+10)%125u);b->last_remote_fine=map.remote_begin.fine_us;
                /* Only the two owned RAM snapshots can be reused. The LM
                 * input, live SED and both readbacks remain per event. */
                if(memcmp(child_map,b->config.sed_map,10)) {
                    ++b->map_status.switches;
                    memcpy(b->config.sed_map,child_map,10);
                }
                memcpy(b->lm+76,child_map,10); /* native lm_gle_iob_sed_init input */
                write_map(s,child_map);
                if(!map_matches(s,child_map) || memcmp(b->lm+76,child_map,10)) {
                    r=AUDIO_E_DATA;start_fault_record(b,info,WS63_START_MAP_INSTALL,r,0);
                }
            }
            if(r==AUDIO_OK) {
                r=counter_begin(b,1);
                if(r!=AUDIO_OK)start_fault_record(b,info,WS63_START_COUNTER,r,0);
                if(r==AUDIO_OK) {
                    group_begin(b,info);counter_owner=b;counter_generation=b->config.generation;
                    counter_installation=map_trace[b-slots].header.installation;
#ifdef WS63_AUDIO_VENDOR_SLOT_TRACE
                    slot_sample(b,counter_installation,1,0);
#endif
                }
            }
            if(r==AUDIO_OK) {
                unsigned slot=(unsigned)(b-slots);
                ws63_iob_map_trace *trace=&map_trace[slot].header;
                if(!b->map_status.events) {
#ifdef WS63_AUDIO_VENDOR_TURN
                    ws63_turn_arm_locked(b->env,b->handle,b->config.generation,trace->installation);
#endif
                    ws63_iob_first_parent *first=&map_trace[slot].first_parent;
                    first->captured=1;
                    first->result=ws63_native_llcp_map_witness(b->config.parent_acb,b->config.generation,
                        &map,&first->snapshot,&first->transition);
                    /* This is bounded observation, not an admission fallback.
                     * Missing proof remains a diagnostic failure; the actual
                     * selection/install/fence path above is unchanged. */
                }
                int changed=b->map_status.events && (b->map_status.revision!=map.revision ||
                    b->map_status.instant!=map.instant || memcmp(b->map_status.sed_map,child_map,10));
                if(changed) {
                    if(trace->changes==UINT32_MAX)trace->saturated=1;else ++trace->changes;
                    if(trace->used<WS63_IOB_MAP_CHANGE_CAPACITY) {
                        change_index=trace->used++;map_trace[slot].previous[change_index]=map_trace[slot].current;
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
                        ws63_iob_first_parent *proof=&map_trace[slot].selected_parent[change_index];
                        proof->captured=1;
                        proof->result=ws63_native_llcp_map_witness(b->config.parent_acb,b->config.generation,
                            &map,&proof->snapshot,&proof->transition);
                        /* Observation failure does not change map admission.
                         * Its explicit result makes this evidence incomplete. */
#endif
                    }
                    else if(trace->overflow==UINT32_MAX)trace->saturated=1;else ++trace->overflow;
                }
                if(!b->map_status.events || changed)memcpy(b->map_status.sed_map,child_map,10);
                ++b->map_status.events;b->map_status.revision=map.revision;b->map_status.instant=map.instant;
                b->map_status.reference_sequence=map.reference_sequence;b->map_status.reference_age_us=map.reference_age_us;
                b->map_status.remote_begin=map.remote_begin.coarse;
                /* Fixed startup observations, copied to task context later.
                 * Native start copies env164 to SED76 then increments it. */
                sample_owner=b;sample_generation=b->config.generation;sample_installation=trace->installation;
                ws63_iob_event_observation *o=&map_trace[slot].current;
                *o=(ws63_iob_event_observation){.ordinal=b->map_status.events,
                    .local_tick=get32(info),.clock_offset=get32(env+84),
                    .fine=get16(info+10),.event=counter,.data_id=get16(env+164),.rx_window=s[10],
                    .remote_tick=map.remote_begin.coarse,.remote_fine=map.remote_begin.fine_us,
                    .revision=map.revision,.instant=map.instant,.reference_sequence=map.reference_sequence,
                    .reference_age_us=map.reference_age_us,.span_us=(uint32_t)b->config.reservation_ticks*125u+250u,
                    .map_before_native=1,.native_result=-1};
                memcpy(o->sed_map,child_map,10);
                if(b->map_status.startup_count<8) {
                    sample_index=b->map_status.startup_count++;
                    b->map_status.startup[sample_index]=*o;
                }
            } else {
                b->map_status.fault=r;ws63_native_iob_fail(b->handle,b->config.generation,r);
                osal_irq_restore(k);return -1; /* never program TX with an ambiguous map */
            }
        } else if(!event_info || !env[49]) {
            start_fault_record(b,event_info,WS63_START_INPUT,AUDIO_E_DATA,0);
            b->map_status.fault=AUDIO_E_DATA;ws63_native_iob_fail(b->handle,b->config.generation,AUDIO_E_DATA);
            osal_irq_restore(k);return -1;
        }
    }
#if defined(WS63_AUDIO_VENDOR_INSTALL) || defined(WS63_AUDIO_VENDOR_CRC_TEST) || defined(WS63_AUDIO_PCM_GFSK2M_DIAG)
    /* After map selection, immediately before delegating this event. */
    if(b && !phy_observed[b-slots].crc_valid)
        vendor_crc_sample(b,sed(b->handle),event_info,1);
#endif
    osal_irq_restore(k);
#endif
#ifdef WS63_AUDIO_NATIVE_PERIOD_COST
    if(period_applied) {
        k=osal_irq_lock();period_cost_mark(b,2,0);osal_irq_restore(k);
    }
#endif
#ifdef WS63_AUDIO_PCM_IRQ_IOB_SPAN
    if(observe)ws63_irq_iob_delegate();
#endif
    int result=native_evt_task_gle_iob_start_cbk(task,event_info);
#ifdef WS63_AUDIO_NATIVE_PERIOD_COST
    if(period_applied) {
        k=osal_irq_lock();period_cost_mark(b,3,result);osal_irq_restore(k);
    }
#endif
#ifdef WS63_AUDIO_LLCP
#if defined(WS63_AUDIO_PCM_TX_ENVELOPE) || defined(WS63_AUDIO_VENDOR_TX_PD)
    k=osal_irq_lock();
    if(b && owned(env)==b && event_info)
        ws63_native_tx_observe_installed(env,b->config.generation,get16((const uint8_t *)event_info+8),result);
    osal_irq_restore(k);
#endif
    k=osal_irq_lock();
#if defined(WS63_AUDIO_VENDOR_INSTALL) || defined(WS63_AUDIO_VENDOR_CRC_TEST) || defined(WS63_AUDIO_PCM_GFSK2M_DIAG)
    if(b && owned(env)==b && phy_observed[b-slots].crc_valid==1)
        vendor_crc_sample(b,sed(b->handle),event_info,2);
#endif
    if(b && owned(env)==b && b->config.phy_profile && !observe_phy(b)) {
        b->failed=1;b->map_status.fault=AUDIO_E_DATA;
        ws63_native_iob_fail(b->handle,b->config.generation,AUDIO_E_DATA);result=-1;
    }
    if(counter_owner && owned(env)==counter_owner && counter_owner->config.generation==counter_generation &&
       map_trace[counter_owner-slots].header.installation==counter_installation) {
        unsigned index=(unsigned)(counter_owner-slots);
        if(counter_step[index].kind) { (void)counter_fault(counter_owner,AUDIO_E_DATA);result=-1; }
        else if(rx_phase[index].stats.counter_fault)result=-1;
#ifdef WS63_AUDIO_VENDOR_SLOT_TRACE
        slot_sample(counter_owner,counter_installation,2,result);
#endif
        group_finish(counter_owner,result,1,task);
    }
    osal_irq_restore(k);
    /* Observe original programming without changing its result or scheduling.
     * Fixed first8 records only; no formatting/allocation/application callbacks.
     * A retired/replaced owner cannot certify the old record's readback. */
    if(sample_owner) {
        k=osal_irq_lock();
        unsigned slot=(unsigned)(sample_owner-slots);
        if(owned(env)==sample_owner && sample_owner->config.generation==sample_generation &&
           map_trace[slot].header.installation==sample_installation) {
            ws63_iob_event_observation *o=&map_trace[slot].current;
            o->native_result=result;
            o->map_after_native=(uint8_t)post_map_readback(sed(sample_owner->handle),o->sed_map,o->live_map);
            o->lm_after_native=(uint8_t)(sample_owner->lm && lm_comm_get_desc_env(sample_owner->handle)==sample_owner->lm &&
                !memcmp(sample_owner->lm+76,o->sed_map,10));
            if(result || !o->map_after_native || !o->lm_after_native) {
                if(map_trace[slot].header.invalid==UINT32_MAX)map_trace[slot].header.saturated=1;
                else ++map_trace[slot].header.invalid;
            }
            /* The native programmer already ran. A bad post-readback cannot
             * retroactively certify this event; fence subsequent events and
             * request normal owner cleanup, without changing an original
             * native error into a successful callback. */
            if(!o->map_after_native || !o->lm_after_native) {
                start_fault_record(sample_owner,event_info,WS63_START_POST_MAP,AUDIO_E_DATA,0);
                sample_owner->map_status.fault=AUDIO_E_DATA;
                ws63_native_iob_fail(sample_owner->handle,sample_generation,AUDIO_E_DATA);
                if(!result)result=-1;
            }
            if(sample_index<8)sample_owner->map_status.startup[sample_index]=*o;
            if(change_index<WS63_IOB_MAP_CHANGE_CAPACITY)map_trace[slot].changes[change_index]=*o;
        }
        osal_irq_restore(k);
    }
    if(period_applied) {
        k=osal_irq_lock();
        if(b && owned(env)==b) {
            audio_result installed=period_programmed(b,event_info,result);
            if(installed!=AUDIO_OK) {
                b->map_status.fault=installed;ws63_native_iob_fail(b->handle,b->config.generation,installed);
                if(!result)result=-1;
            }
#ifdef WS63_AUDIO_NATIVE_PERIOD_COST
            period_cost_mark(b,4,result);
#endif
        }
        osal_irq_restore(k);
    }
#endif
#ifdef WS63_AUDIO_PCM_IRQ_IOB_SPAN
    if(observe)ws63_irq_iob_end(result);
#endif
    return result;
}

#ifdef WS63_AUDIO_LLCP
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
/* Pinned ROM139302..139330 calls the selected task's isr callback. IOB's
 * dispatch tail-jumps here, leaving139330 as RA. Native gle_isr advances its
 * queue only AFTER this returns. Read only that live8B EM queue entry, at
 * the original32-bit width. No control-register access, dequeue, arbitrary
 * pointer traversal, formatting, allocation or new radio latch. */
static __attribute__((noinline,cold)) void event_source_capture(void *task,const void *info,uintptr_t caller)
{
    if(!osal_in_interrupt())return;
    unsigned key=osal_irq_lock();binding *b=owned(task);
    if(b && b->config.follow_parent && info && !event_sources[b-slots].valid && !event_anomalies[b-slots].valid) {
        ws63_iob_event_source *s=&event_sources[b-slots];
        s->generation=b->config.generation;s->installation=map_trace[b-slots].header.installation;
        s->handle=b->handle;s->role=b->config.role;s->caller_pc=(uint32_t)caller;
        s->label=get16(b->env+4); /* Original matcher compares the low byte. */
        s->event=get16((const uint8_t *)info+8);s->fine=get16((const uint8_t *)info+10);
        s->info0=get32(info);s->info4=get32((const uint8_t *)info+4);
        s->captured_us=uapi_tcxo_get_us(); /* One rare TCXO observation, not a radio latch. */
        s->clock_result=ws63_native_llcp_irq_clock_read(&s->clock);
        s->queue_result=AUDIO_E_CONTEXT;
        if(caller==0x139330u) {
            uintptr_t p=(uintptr_t)g_gle_isr_queue_head;
            s->index=g_gle_isr_queue_idx;s->capacity=g_gle_isr_queue_max_deep;
            uintptr_t bytes=(uintptr_t)s->capacity*8u;
            uint32_t offset=g_em_gle_int_queue_offset;
            /* ROM13fba0 initializes head=EM+offset, depth=configured count. */
            int ram=offset<=g_em_size && bytes<=g_em_size-offset &&
                p==EM_BASE+offset && s->capacity==g_em_gle_int_queue_cnt;
            s->queue_result=AUDIO_E_DATA;
            if(ram && !(p&3u) && s->capacity && s->index<s->capacity) {
                const volatile uint32_t *q=(const volatile uint32_t *)(p+(uintptr_t)s->index*8u);
                s->word0=q[0];s->word1=q[1];
                if((s->word0&0x80000000u) && ((s->word0>>25)&63u)==7u &&
                   ((s->word0>>16)&255u)==(s->label&255u))s->queue_result=AUDIO_OK;
            }
        }
        s->valid=1;
    }
    osal_irq_restore(key);
}
#endif
/* Shared immutable last-program context. This is NOT this callback's CPU
 * time or scheduled map unless the explicit event match succeeds. */
static __attribute__((noinline,cold)) void event_snapshot_context(binding *b,ws63_iob_event_anomaly *r)
{
    unsigned i=(unsigned)(b-slots);
    r->generation=b->config.generation;r->installation=map_trace[i].header.installation;
    r->handle=b->handle;r->role=b->config.role;
    r->program_event=b->last_event;r->local_tick=b->last_local;r->program_fine=b->last_fine;
    r->matched=(uint8_t)(b->have_schedule && b->last_event==r->event);
    r->remote_tick=b->map_status.remote_begin;r->map_revision=b->map_status.revision;
    r->map_instant=b->map_status.instant;r->reference_sequence=b->map_status.reference_sequence;
    r->reference_age_us=b->map_status.reference_age_us;r->map_valid=(uint8_t)(b->map_status.events!=0);
    memcpy(r->sed_map,b->map_status.sed_map,10);
    r->lease_sequence=schedule_leases[i].sequence;r->lease_held=schedule_leases[i].held;
    r->lease_intent=schedule_leases[i].intent;
}
/* Called only for LATE/SKET, under the original owner IRQ exclusion. No
 * extra clock, MMIO query, allocation, print, enqueue or application callback. */
static __attribute__((noinline,cold)) uint8_t event_anomaly_enter(binding *b,uint16_t event,unsigned kind)
{
    unsigned i=(unsigned)(b-slots);ws63_iob_event_anomaly *r=&event_anomalies[i];
    if(r->seen==UINT32_MAX){r->saturated=1;return 0;}
    ++r->seen;if(r->valid)return 0;
    const ws63_native_event_fence *f=&event_fences[i];
    unsigned offset=(uint16_t)(event-(uint16_t)f->settled_before);
    r->next_group=f->next_group;r->settled_before=f->settled_before;
    r->pending_before=f->pending;r->completed_before=f->completed;
    r->event=event;r->kind=(uint8_t)kind;
    r->active_before=b->env[7];
    if(offset<32u && f->settled_before<=UINT64_MAX-offset &&
       f->settled_before+offset<f->next_group && (f->pending&(UINT32_C(1)<<offset))) {
        r->group=f->settled_before+offset;r->group_valid=1;
    }
    event_snapshot_context(b,r);r->valid=1;
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
    ws63_iob_event_source *s=&event_sources[i];
    if(kind==WS63_EVENT_LATE && s->valid && s->generation==r->generation &&
       s->installation==r->installation && s->event==r->event)s->joined=1;
#endif
    return 1;
}

#endif
ws63_iob_event_token ws63_native_iob_event_enter(void *task,const void *info,unsigned kind)
{
    ws63_iob_event_token token={0};
#ifdef WS63_AUDIO_LLCP
    unsigned key=osal_irq_lock();
    binding *b=task?owned(evt_task_comm_env_get(get16(task))):NULL;
    if(b && b->config.follow_parent) {
        ws63_native_event_fence *f=&event_fences[b-slots];
        if(task!=b->env || !info || kind>WS63_EVENT_SKIPPED ||
           ws63_native_event_check(f,UINT64_MAX,b->env[7])!=AUDIO_E_BUSY)
            ws63_native_event_invalid(f,AUDIO_E_DATA);
        else token=(ws63_iob_event_token){.environment=b->env,.generation=b->config.generation,
            .installation=map_trace[b-slots].header.installation,.event=get16((const uint8_t *)info+8),
            .kind=(uint8_t)kind};
        if(token.environment && kind!=WS63_EVENT_NORMAL)
            token.anomaly_first=event_anomaly_enter(b,token.event,kind);
    }
    osal_irq_restore(key);
#else
    (void)task;(void)info;(void)kind;
#endif
    return token;
}
void ws63_native_iob_event_leave(const ws63_iob_event_token *token,int result)
{
#ifdef WS63_AUDIO_LLCP
    if(!token || !token->environment)return;
    unsigned key=osal_irq_lock();binding *b=owned(token->environment);
    if(b && b->config.generation==token->generation &&
       map_trace[b-slots].header.installation==token->installation) {
        ws63_native_event_fence *f=&event_fences[b-slots];
        ws63_iob_event_anomaly *a=&event_anomalies[b-slots];
        if(token->anomaly_first && a->valid && !a->completed &&
           a->generation==token->generation && a->installation==token->installation &&
           a->event==token->event && a->kind==token->kind) {
            a->native_result=result;a->active_after=b->env[7];a->completed=1;
        }
        if(result || get16(b->env+148)!=token->event)ws63_native_event_invalid(f,AUDIO_E_DATA);
        else {
            ws63_native_event_complete(f,token->event,token->kind,b->env[7]);
#ifdef WS63_END_RECEIPT_ENABLED
            end_receipt_capture(b,token);
#endif
        }
    }
    osal_irq_restore(key);
#else
    (void)token;(void)result;
#endif
}
#ifndef WS63_AUDIO_PCM_1440_SESSION
int evt_task_gle_iob_evt_cbk(void *task,const void *info)
{
    ws63_iob_event_token token=ws63_native_iob_event_enter(task,info,WS63_EVENT_NORMAL);
    int result=native_evt_task_gle_iob_evt_cbk(task,info);
    ws63_native_iob_event_leave(&token,result);return result;
}
#endif
int evt_task_gle_iob_late_cbk(void *task,const void *info)
{
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
    event_source_capture(task,info,EVENT_SOURCE_CALLER);
#endif
    ws63_iob_event_token token=ws63_native_iob_event_enter(task,info,WS63_EVENT_LATE);
    int result=native_evt_task_gle_iob_late_cbk(task,info);
    ws63_native_iob_event_leave(&token,result);return result;
}
int evt_task_gle_iob_sket_cbk(void *task,const void *info)
{
    ws63_iob_event_token token=ws63_native_iob_event_enter(task,info,WS63_EVENT_SKIPPED);
    int result=native_evt_task_gle_iob_sket_cbk(task,info);
    ws63_native_iob_event_leave(&token,result);return result;
}
audio_result ws63_native_iob_events_read(uint16_t handle,uint32_t generation,uint32_t installation,
    ws63_native_event_fence *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !installation || !out)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_LLCP
    unsigned key=osal_irq_lock();audio_result r=AUDIO_E_STALE;
    for(unsigned i=0;i<2;i++)if(slots[i].handle==handle && slots[i].config.generation==generation &&
       map_trace[i].header.installation==installation) {
        if(slots[i].group_owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
        else { *out=event_fences[i];r=AUDIO_OK; }
        break;
    }
    osal_irq_restore(key);return r;
#else
    (void)handle;return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result ws63_native_iob_event_anomaly_read(uint16_t handle,uint32_t generation,uint32_t installation,
    ws63_iob_event_anomaly *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !installation || !out)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_LLCP
    unsigned key=osal_irq_lock();audio_result r=AUDIO_E_STALE;
    for(unsigned i=0;i<2;i++)if(slots[i].handle==handle && slots[i].config.generation==generation &&
       map_trace[i].header.installation==installation) {
        if(slots[i].group_owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
        else {*out=event_anomalies[i];r=AUDIO_OK;}break;
    }
    osal_irq_restore(key);return r;
#else
    (void)handle;return AUDIO_E_UNSUPPORTED;
#endif
}
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
audio_result ws63_native_iob_event_source_read(uint16_t handle,uint32_t generation,uint32_t installation,
    ws63_iob_event_source *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !installation || !out)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_E_STALE;
    for(unsigned i=0;i<2;i++)if(slots[i].handle==handle && slots[i].config.generation==generation &&
       map_trace[i].header.installation==installation) {
        if(slots[i].group_owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
        else {*out=event_sources[i];r=AUDIO_OK;}break;
    }
    osal_irq_restore(key);return r;
}
#endif
audio_result ws63_native_iob_cancel_read(uint16_t handle,uint32_t generation,uint32_t installation,
    ws63_iob_cancel_trace *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !installation || !out)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_LLCP
    unsigned key=osal_irq_lock();audio_result r=AUDIO_E_STALE;
    for(unsigned i=0;i<2;i++)if(slots[i].handle==handle && slots[i].config.generation==generation &&
       map_trace[i].header.installation==installation) {
        if(slots[i].group_owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
        else {*out=cancel_traces[i];r=AUDIO_OK;}break;
    }
    osal_irq_restore(key);return r;
#else
    (void)handle;return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result ws63_native_iob_cancel_source_read(uint16_t handle,uint32_t generation,uint32_t installation,
    ws63_iob_cancel_source_trace *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !installation || !out)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_NATIVE_CANCEL_SOURCE
    unsigned key=osal_irq_lock();audio_result r=AUDIO_E_STALE;
    for(unsigned i=0;i<2;i++)if(slots[i].handle==handle && slots[i].config.generation==generation &&
       map_trace[i].header.installation==installation) {
        if(slots[i].group_owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
        else {*out=cancel_sources[i];r=AUDIO_OK;}break;
    }
    osal_irq_restore(key);return r;
#else
    (void)handle;return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result ws63_native_iob_events_retired(uint16_t handle,uint32_t generation,uint32_t installation,uint64_t through)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !installation || through==UINT64_MAX)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_LLCP
    unsigned key=osal_irq_lock();audio_result r=AUDIO_E_STALE;
    for(unsigned i=0;i<2;i++) {
        binding *b=&slots[i];
        if(b->handle!=handle || b->config.generation!=generation || map_trace[i].header.installation!=installation)continue;
        if(b->group_owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
        else if(!b->used || owned(b->env)!=b || !b->config.follow_parent || !b->installed || !b->scheduler_called || b->failed || b->map_status.fault ||
            !ws63_native_iob_tx_live(handle,generation) || (get32(b->env+80)&1u))r=AUDIO_E_STATE;
        else if(b->group_fault)r=b->group_fault;
        else if(b->group_pending || counter_step[i].kind)r=AUDIO_E_BUSY;
        else if((r=crypto_live(b))==AUDIO_OK)r=ws63_native_event_check(&event_fences[i],through,b->env[7]);
        break;
    }
    osal_irq_restore(key);return r;
#else
    (void)handle;return AUDIO_E_UNSUPPORTED;
#endif
}
#ifdef WS63_AUDIO_LLCP
/* Caller already holds IRQ/lifetime exclusion; no Host lookup or owner API.
 * Used by both the original strict Host cursor and the actual native END. */
static audio_result position_locked(binding *b,ws63_iob_schedule_position *out)
{
    unsigned i=(unsigned)(b-slots);audio_result r=AUDIO_OK;
    if(!b->config.follow_parent || !b->installed || !b->scheduler_called || b->failed ||
                b->map_status.fault || !ws63_native_iob_tx_live(b->handle,b->config.generation) || (get32(b->env+80)&1u))r=AUDIO_E_STATE;
    else if(b->group_fault)r=b->group_fault;
    else if(b->group_pending || counter_step[i].kind || !b->groups_completed)r=AUDIO_E_BUSY;
    else if((r=crypto_live(b))==AUDIO_OK) {
        if(b->env[49]!=1 || get32(b->env+100)!=b->config.group_ticks ||
               get32(b->env+236) || get32(b->env+232)>=0x800000u)r=AUDIO_E_DATA;
        else *out=(ws63_iob_schedule_position){.next_group=b->groups_completed,
                .tx_counter=((uint64_t)get32(b->env+232)<<16)|get16(b->env+164),
                .generation=b->config.generation,.installation=map_trace[b-slots].header.installation,.crypto_epoch=b->config.crypto_epoch,
                .handle=b->handle,.parent_acb=b->config.parent_acb,.next_event=(uint16_t)b->groups_completed,
                .role=b->config.role};
    }
    return r;
}
#endif
audio_result ws63_native_iob_schedule_position(uint16_t handle,uint32_t generation,
    uint32_t installation,ws63_iob_schedule_position *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out || !generation || !installation)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_LLCP
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_STATE;
    for(unsigned i=0;i<2;i++) {
        binding *b=&slots[i];
        if(b->handle!=handle || !b->used || owned(b->env)!=b)continue;
        if(b->config.generation!=generation || map_trace[i].header.installation!=installation)r=AUDIO_E_STALE;
        else if(b->group_owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
        else r=position_locked(b,out);
        break;
    }
    osal_irq_restore(k);return r;
#else
    (void)handle;return AUDIO_E_UNSUPPORTED;
#endif
}

#ifdef WS63_AUDIO_LLCP
static int lease_overlap(const void *a,size_t an,const void *b,size_t bn)
{ uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;return x<=y?y-x<an:x-y<bn; }
static int lease_output(binding *b,const void *p,size_t n)
{
    unsigned i=(unsigned)(b-slots);
#ifdef WS63_END_RECEIPT_ENABLED
    if(lease_overlap(p,n,&end_receipts[i],sizeof(end_receipts[i])))return 0;
#endif
    return !lease_overlap(p,n,b,sizeof(*b)) && !lease_overlap(p,n,&schedule_leases[i],sizeof(schedule_leases[i])) &&
        !lease_overlap(p,n,&period_program[i],sizeof(period_program[i])) &&
        !lease_overlap(p,n,&map_trace[i],sizeof(map_trace[i])) &&
        (!b->env || !lease_overlap(p,n,b->env,368)) && (!b->lm || !lease_overlap(p,n,b->lm,100));
}
static binding *lease_find(const ws63_iob_schedule_lease *t,audio_result *result)
{
    for(unsigned i=0;i<2;i++) {
        binding *b=&slots[i];
        if(b->handle!=t->handle || b->config.generation!=t->generation ||
           map_trace[i].header.installation!=t->installation)continue;
        if(b->group_owner!=osal_get_current_tid())*result=AUDIO_E_CONTEXT;
        else if(!schedule_leases[i].held || schedule_leases[i].sequence!=t->sequence)*result=AUDIO_E_STALE;
        else { *result=AUDIO_OK;return b; }
        return NULL;
    }
    *result=AUDIO_E_STALE;return NULL;
}
static audio_result lease_live(binding *b)
{
    unsigned i=(unsigned)(b-slots);ws63_iob_schedule_position position;
    audio_result r=ws63_native_iob_schedule_position(b->handle,b->config.generation,
        map_trace[i].header.installation,&position);
    if(r!=AUDIO_OK)return r;
    if(map_trace[i].header.saturated)return AUDIO_E_RESOURCE;
    if(!b->have_schedule || b->pending_window || rx_phase[i].stats.track_pending ||
       (b->config.role==1 && !b->env[118]))return AUDIO_E_BUSY;
    /* Publishing ahead may coexist with actual old EEQ references, but an
     * unknown/overflowed reference history cannot support the later fence. */
    r=ws63_native_event_check(&event_fences[i],UINT64_MAX,b->env[7]);
    if(r!=AUDIO_E_BUSY)return r;
    return AUDIO_OK;
}
typedef struct { binding *b;const ws63_iob_schedule_lease *token;ws63_native_schedule_guard guard;void *user; } lease_guard_context;
static audio_result schedule_guard(void *user)
{
    lease_guard_context *s=user;audio_result r;binding *b=lease_find(s->token,&r);
    if(r==AUDIO_OK && b!=s->b)r=AUDIO_E_STALE;
    if(r==AUDIO_OK)r=lease_live(b);
    if(r==AUDIO_OK && uapi_tcxo_get_us()<schedule_leases[b-slots].created_us)r=AUDIO_E_DATA;
    if(r==AUDIO_OK)r=s->guard(s->user);
    if(r==AUDIO_OK) {
        binding *again=lease_find(s->token,&r);
        if(r==AUDIO_OK)r=again==b?lease_live(b):AUDIO_E_STALE;
    }
    return r;
}
#endif
audio_result ws63_native_iob_update_identity_read(uint16_t handle,uint32_t generation,
    uint32_t installation,ws63_iob_update_identity *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !installation || !out)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_LLCP
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_STALE;
    for(unsigned i=0;i<2;i++) {
        binding *b=&slots[i];if(b->handle!=handle || b->config.generation!=generation ||
           map_trace[i].header.installation!=installation)continue;
        if(!lease_output(b,out,sizeof(*out))){r=AUDIO_E_ARGUMENT;break;}
        ws63_iob_update_identity value={0};
        r=ws63_native_iob_schedule_position(handle,generation,installation,&value.position);
        if(r==AUDIO_OK)r=ws63_native_event_check(&event_fences[i],value.position.next_group-1u,b->env[7]);
        const volatile uint16_t *s=r==AUDIO_OK?sed(handle):NULL;
        if(r==AUDIO_OK && !s)r=AUDIO_E_STATE;
        if(r==AUDIO_OK) {
            /* Same native39-bit packing as get_base(receive=1), stable only
             * after all original EEQ receipts. A second bounded read rejects
             * unexpected changes without guessing an extended RX identity. */
            uint64_t first=((uint64_t)(s[37]&127u)<<32)|((uint64_t)s[36]<<16)|s[35];
            uint64_t second=((uint64_t)(s[37]&127u)<<32)|((uint64_t)s[36]<<16)|s[35];
            if(first!=second)r=AUDIO_E_BUSY;
            else {value.rx_base=first;value.group_ticks=b->config.group_ticks;*out=value;}
        }
        break;
    }
    osal_irq_restore(k);return r;
#else
    (void)handle;return AUDIO_E_UNSUPPORTED;
#endif
}
#ifdef WS63_END_RECEIPT_ENABLED
static __attribute__((noinline)) void end_receipt_capture(binding *b,const ws63_iob_event_token *token)
{
    unsigned i=(unsigned)(b-slots);
    if(!schedule_leases[i].held || !schedule_leases[i].intent || token->kind!=WS63_EVENT_NORMAL ||
       !b->groups_completed || token->event!=(uint16_t)(b->groups_completed-1u) ||
       b->env[7] || ws63_native_event_check(&event_fences[i],b->groups_completed-1u,b->env[7])!=AUDIO_OK ||
       end_receipts[i].fault)return;
    audio_result r=position_locked(b,&end_receipts[i].identity.position);
    const volatile uint16_t *s=r==AUDIO_OK?sed(b->handle):NULL;
    if(r==AUDIO_OK && !s)r=AUDIO_E_STATE;
    if(r==AUDIO_OK) {
        uint64_t first=((uint64_t)(s[37]&127u)<<32)|((uint64_t)s[36]<<16)|s[35];
        uint64_t second=((uint64_t)(s[37]&127u)<<32)|((uint64_t)s[36]<<16)|s[35];
        if(first!=second)r=AUDIO_E_DATA;
        else {end_receipts[i].identity.rx_base=first;end_receipts[i].identity.group_ticks=b->config.group_ticks;}
    }
    uint64_t now=uapi_tcxo_get_us();
    if(r==AUDIO_OK && (!now || now<schedule_leases[i].created_us))r=AUDIO_E_DATA;
    if(r==AUDIO_OK) {
        end_receipts[i].receipt=(ws63_iob_identity_receipt){.next_group=b->groups_completed,.captured_us=now,
            .generation=b->config.generation,.installation=token->installation,.sequence=schedule_leases[i].sequence,
            .event=token->event,.normal=1};
        end_receipts[i].valid=1;
    } else if(r!=AUDIO_E_BUSY) {end_receipts[i].valid=0;end_receipts[i].fault=r;}
}
#endif
audio_result ws63_native_iob_update_checkpoint(const ws63_iob_schedule_lease *token,uint64_t minimum,
    ws63_iob_update_identity *out,ws63_iob_identity_receipt *receipt)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!token || !token->generation || !token->installation || !token->sequence || !out || !receipt)return AUDIO_E_ARGUMENT;
#ifdef WS63_END_RECEIPT_ENABLED
    unsigned k=osal_irq_lock();audio_result r;binding *b=lease_find(token,&r);
    if(r==AUDIO_OK && (!lease_output(b,out,sizeof(*out)) || !lease_output(b,receipt,sizeof(*receipt)) ||
       lease_overlap(out,sizeof(*out),receipt,sizeof(*receipt)) || lease_overlap(out,sizeof(*out),token,sizeof(*token)) ||
       lease_overlap(receipt,sizeof(*receipt),token,sizeof(*token))))r=AUDIO_E_ARGUMENT;
    unsigned i=b?(unsigned)(b-slots):0;
    if(r==AUDIO_OK && (!schedule_leases[i].intent || !b->env || owned(b->env)!=b ||
       b->failed || b->map_status.fault || !ws63_native_iob_tx_live(b->handle,b->config.generation) ||
       (get32(b->env+80)&1u)))r=AUDIO_E_STATE;
    if(r==AUDIO_OK) {
        uint64_t now=uapi_tcxo_get_us();
        if(!now || now<schedule_leases[i].created_us)r=AUDIO_E_DATA;
        else if(now>=schedule_leases[i].deadline_us)r=AUDIO_E_TIMEOUT;
    }
    if(r==AUDIO_OK) {
        r=crypto_live(b);
        if(r==AUDIO_OK) {
            r=ws63_native_event_check(&event_fences[i],UINT64_MAX,b->env[7]);
            if(r==AUDIO_E_BUSY)r=AUDIO_OK; /* valid ledger, newer refs may remain */
        }
    }
    if(r==AUDIO_OK) {
        ws63_iob_schedule_position live;
        r=position_locked(b,&live); /* newer ACTIVE refs are allowed, partial/corrupt cursors are not */
        if(r==AUDIO_OK && end_receipts[i].valid &&
           (end_receipts[i].identity.position.crypto_epoch!=live.crypto_epoch ||
            end_receipts[i].identity.position.tx_counter>live.tx_counter))r=AUDIO_E_DATA;
    }
    if(r==AUDIO_OK && end_receipts[i].fault)r=end_receipts[i].fault;
    if(r==AUDIO_OK && (!end_receipts[i].valid || end_receipts[i].receipt.next_group<minimum))r=AUDIO_E_BUSY;
    if(r==AUDIO_OK) {
        const ws63_iob_identity_receipt *v=&end_receipts[i].receipt;
        uint64_t now=uapi_tcxo_get_us();
        if(v->generation!=token->generation || v->installation!=token->installation || v->sequence!=token->sequence ||
           !v->normal || v->next_group>b->groups_completed || !now || now<v->captured_us)r=AUDIO_E_STALE;
        else if(now>=schedule_leases[i].deadline_us)r=AUDIO_E_TIMEOUT;
        else {*out=end_receipts[i].identity;*receipt=*v;}
    }
    osal_irq_restore(k);return r;
#else
    (void)minimum;return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result ws63_native_iob_schedule_acquire_gate(void *env)
{
#ifdef WS63_AUDIO_LLCP
    unsigned k=osal_irq_lock();binding *b=owned(env);audio_result r=AUDIO_OK;
    if(b && b->config.follow_parent && b->config.role==1 && schedule_leases[b-slots].held)r=AUDIO_E_BUSY;
    osal_irq_restore(k);return r;
#else
    (void)env;return AUDIO_OK;
#endif
}
static audio_result schedule_reserve_owned(uint16_t handle,uint32_t generation,uint32_t installation,
    uint64_t deadline,ws63_iob_schedule_lease *out,ws63_native_schedule_view *view,int intent)
{
    (void)intent;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !installation || !deadline || !out || !view)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_LLCP
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_STATE;
    for(unsigned i=0;i<2;i++) {
        binding *b=&slots[i];if(!b->used || b->handle!=handle)continue;
        if(b->config.generation!=generation || map_trace[i].header.installation!=installation)r=AUDIO_E_STALE;
        else if(b->group_owner!=osal_get_current_tid())r=AUDIO_E_CONTEXT;
        else if(schedule_leases[i].held)r=AUDIO_E_BUSY;
        else if(schedule_leases[i].sequence==UINT32_MAX)r=AUDIO_E_RESOURCE;
        else if(!lease_output(b,out,sizeof(*out)) || !lease_output(b,view,sizeof(*view)) ||
                lease_overlap(out,sizeof(*out),view,sizeof(*view)))r=AUDIO_E_ARGUMENT;
        else {
            r=lease_live(b);
#ifdef WS63_END_RECEIPT_ENABLED
            if(intent && r==AUDIO_E_BUSY && b->config.role==1 && b->have_schedule &&
               !b->pending_window && b->env[118] && rx_phase[i].stats.track_pending) {
                ws63_iob_schedule_position position;
                r=position_locked(b,&position);
                if(r==AUDIO_OK) {
                    r=ws63_native_event_check(&event_fences[i],UINT64_MAX,b->env[7]);
                    if(r==AUDIO_E_BUSY)r=AUDIO_OK;
                }
            }
#endif
        }
        uint64_t before=0;
        if(r==AUDIO_OK) {
            before=uapi_tcxo_get_us();
            if(!before)r=AUDIO_E_DATA;
            else if(before>=deadline)r=AUDIO_E_TIMEOUT;
            else if(deadline-before>2000000u)r=AUDIO_E_ARGUMENT;
        }
        ws63_native_schedule_view staged;
        if(r==AUDIO_OK)r=ws63_native_schedule_read(b->env,&staged);
        if(r==AUDIO_OK && staged.pending) {
#ifdef WS63_END_RECEIPT_ENABLED
            if(!intent || b->config.role!=1 || !rx_phase[i].stats.track_pending ||
               staged.pending_period!=b->config.group_ticks || staged.pending_event!=b->track_event ||
               staged.pending_tick!=b->track_tick || staged.pending_fine!=b->track_fine)r=AUDIO_E_BUSY;
#else
            r=AUDIO_E_BUSY;
#endif
        }
        if(r==AUDIO_OK && (staged.period!=b->config.group_ticks ||
           staged.duration8_us!=(uint32_t)b->config.reservation_ticks*125u ||
           staged.duration12_us!=(uint32_t)b->config.reservation_ticks*125u))r=AUDIO_E_DATA;
        if(r==AUDIO_OK && (lease_overlap(out,sizeof(*out),(const void *)staged.node,32) ||
           lease_overlap(out,sizeof(*out),(const void *)staged.configuration,72) ||
           lease_overlap(view,sizeof(*view),(const void *)staged.node,32) ||
           lease_overlap(view,sizeof(*view),(const void *)staged.configuration,72)))r=AUDIO_E_ARGUMENT;
        if(r==AUDIO_OK) {
            uint64_t now=uapi_tcxo_get_us();
            if(!now || now<before)r=AUDIO_E_DATA;
            else if(now>=deadline)r=AUDIO_E_TIMEOUT;
            else {
                ++schedule_leases[i].sequence;schedule_leases[i].held=1;
#ifdef WS63_END_RECEIPT_ENABLED
                schedule_leases[i].intent=(uint8_t)intent;
                memset(&end_receipts[i],0,sizeof(end_receipts[i]));
#endif
                schedule_leases[i].published=schedule_leases[i].quiet=schedule_leases[i].publishing=schedule_leases[i].end_seen=0;
                schedule_leases[i].created_us=now;schedule_leases[i].deadline_us=deadline;
                *out=(ws63_iob_schedule_lease){.generation=generation,.installation=installation,
                    .sequence=schedule_leases[i].sequence,.handle=handle};*view=staged;
            }
        }
        break;
    }
    osal_irq_restore(k);return r;
#else
    (void)handle;return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result ws63_native_iob_schedule_reserve(uint16_t h,uint32_t g,uint32_t installation,
    uint64_t deadline,ws63_iob_schedule_lease *token,ws63_native_schedule_view *view)
{ return schedule_reserve_owned(h,g,installation,deadline,token,view,0); }
audio_result ws63_native_iob_schedule_claim(uint16_t h,uint32_t g,uint32_t installation,
    uint64_t deadline,ws63_iob_schedule_lease *token,ws63_native_schedule_view *view)
{
#ifdef WS63_END_RECEIPT_ENABLED
    return schedule_reserve_owned(h,g,installation,deadline,token,view,1);
#else
    (void)h;(void)g;(void)installation;(void)deadline;(void)token;(void)view;return AUDIO_E_UNSUPPORTED;
#endif
}

audio_result ws63_native_iob_schedule_refresh(const ws63_iob_schedule_lease *token,ws63_native_schedule_view *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!token || !token->generation || !token->installation || !token->sequence || !out)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_LLCP
    unsigned k=osal_irq_lock();audio_result r;binding *b=lease_find(token,&r);
    if(r==AUDIO_OK && (!lease_output(b,out,sizeof(*out)) || lease_overlap(out,sizeof(*out),token,sizeof(*token))))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK)r=lease_live(b);
    if(r==AUDIO_OK)r=ws63_native_schedule_read(b->env,out);
    osal_irq_restore(k);return r;
#else
    return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result ws63_native_iob_schedule_template_read(const ws63_iob_schedule_lease *token,
    ws63_native_schedule_template *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!token || !out || !token->generation || !token->installation || !token->sequence)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_LLCP
    unsigned key=osal_irq_lock();audio_result result;binding *b=lease_find(token,&result);
    if(result==AUDIO_OK && (!lease_output(b,out,sizeof(*out)) ||
       lease_overlap(out,sizeof(*out),token,sizeof(*token))))result=AUDIO_E_ARGUMENT;
    if(result==AUDIO_OK)result=lease_live(b);
    if(result==AUDIO_OK && b->scheduler_template_seen!=1)result=AUDIO_E_DATA;
    if(result==AUDIO_OK && get32(b->scheduler_template.bytes)!=get32(b->env))result=AUDIO_E_STALE;
    if(result==AUDIO_OK)*out=b->scheduler_template;
    osal_irq_restore(key);return result;
#else
    return AUDIO_E_UNSUPPORTED;
#endif
}
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
#define PUB_STAGE(n) do {if(trace)trace->publication_stage=(n);} while(0)
static audio_result schedule_publish_owned(const ws63_iob_schedule_lease *token,
    const ws63_native_schedule_view *expected,const ws63_native_schedule_request *request,
    ws63_native_schedule_guard guard,void *user,uint8_t *retained,ws63_schedule_attempt *trace)
#else
#define PUB_STAGE(n) ((void)0)
audio_result ws63_native_iob_schedule_publish(const ws63_iob_schedule_lease *token,
    const ws63_native_schedule_view *expected,const ws63_native_schedule_request *request,
    ws63_native_schedule_guard guard,void *user,uint8_t *retained)
#endif
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!token || !token->generation || !token->installation || !token->sequence ||
       !expected || !request || !guard || !retained)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_LLCP
    PUB_STAGE(1);
    unsigned k=osal_irq_lock();audio_result r;binding *b=lease_find(token,&r);
    if(r==AUDIO_OK)PUB_STAGE(2);
    if(r==AUDIO_OK && (!lease_output(b,retained,1) || lease_overlap(retained,1,token,sizeof(*token)) ||
       lease_overlap(retained,1,expected,sizeof(*expected)) || lease_overlap(retained,1,request,sizeof(*request)) ||
       lease_overlap(retained,1,(const void *)expected->node,32) ||
       lease_overlap(retained,1,(const void *)expected->configuration,72)))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK)PUB_STAGE(3);
    if(r==AUDIO_OK && schedule_leases[b-slots].publishing)r=AUDIO_E_CONTEXT;
    if(r==AUDIO_OK)PUB_STAGE(4);
    if(r==AUDIO_OK && schedule_leases[b-slots].published) { *retained=1;r=AUDIO_E_STATE; }
    if(r==AUDIO_OK) {PUB_STAGE(5);r=lease_live(b);}
    if(r==AUDIO_OK)PUB_STAGE(6);
    if(r==AUDIO_OK && request->deadline_us!=schedule_leases[b-slots].deadline_us)r=AUDIO_E_STALE;
    if(r==AUDIO_OK) {
        uint8_t published=0;lease_guard_context context={b,token,guard,user};
        schedule_leases[b-slots].publishing=1;
        PUB_STAGE(7);
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
        if(trace)r=ws63_native_schedule_future_observe(b->env,expected,request,schedule_guard,&context,&published,trace);
        else
#endif
        r=ws63_native_schedule_future(b->env,expected,request,schedule_guard,&context,&published);
        schedule_leases[b-slots].publishing=0;
        if(published) { schedule_leases[b-slots].published=1;*retained=1; }
    }
    osal_irq_restore(k);return r;
#else
    (void)user;return AUDIO_E_UNSUPPORTED;
#endif
}
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
audio_result ws63_native_iob_schedule_publish(const ws63_iob_schedule_lease *token,
    const ws63_native_schedule_view *view,const ws63_native_schedule_request *request,
    ws63_native_schedule_guard guard,void *user,uint8_t *retained)
{ return schedule_publish_owned(token,view,request,guard,user,retained,NULL); }
#endif
#undef PUB_STAGE
#ifdef WS63_AUDIO_LLCP
static audio_result period_publish_guard(void *user)
{
    binding *b=user;unsigned i=(unsigned)(b-slots);
    if(!period_identity(b))return AUDIO_E_DATA;
    period_program[i].status.writing=1;
    audio_result r=period_program[i].guard(period_program[i].user,0);
    period_program[i].status.writing=0;
    if(r==AUDIO_OK && (owned(b->env)!=b || !period_identity(b)))r=AUDIO_E_DATA;
    return r;
}
#endif
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
#define ARM_STAGE(n) do {if(trace)trace->stage=(n);} while(0)
static audio_result period_arm_owned(const ws63_iob_schedule_lease *token,
    const ws63_native_schedule_view *view,const ws63_native_schedule_request *request,uint64_t last,
    ws63_iob_period_guard guard,void *user,uint8_t *retained,ws63_period_attempt *trace)
#else
#define ARM_STAGE(n) ((void)0)
audio_result ws63_native_iob_period_arm(const ws63_iob_schedule_lease *token,
    const ws63_native_schedule_view *view,const ws63_native_schedule_request *request,uint64_t last,
    ws63_iob_period_guard guard,void *user,uint8_t *retained)
#endif
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!token || !view || !request || !guard || !retained || last>=UINT64_MAX-1u)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_LLCP
    unsigned key=osal_irq_lock();audio_result r;binding *b=lease_find(token,&r);
    if(r!=AUDIO_OK){osal_irq_restore(key);return r;}
    unsigned i=(unsigned)(b-slots);ws63_iob_period_status *p=&period_program[i].status;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(trace) {
        if(!lease_output(b,trace,sizeof(*trace)) || lease_overlap(trace,sizeof(*trace),token,sizeof(*token)) ||
           lease_overlap(trace,sizeof(*trace),view,sizeof(*view)) || lease_overlap(trace,sizeof(*trace),request,sizeof(*request)) ||
           lease_overlap(trace,sizeof(*trace),retained,1) || lease_overlap(trace,sizeof(*trace),(const void *)view->node,32) ||
           lease_overlap(trace,sizeof(*trace),(const void *)view->configuration,72)) {osal_irq_restore(key);return AUDIO_E_ARGUMENT;}
        memset(trace,0,sizeof(*trace));trace->observed=1;trace->completed_groups=b->groups_completed;
        trace->last_old_group=last;trace->request=*request;
    }
#endif
    ARM_STAGE(1);
    if(!lease_output(b,retained,1) || lease_overlap(retained,1,token,sizeof(*token)) ||
       lease_overlap(retained,1,view,sizeof(*view)) || lease_overlap(retained,1,request,sizeof(*request)) ||
       lease_overlap(request,sizeof(*request),&period_program[i],sizeof(period_program[i])) ||
       lease_overlap(view,sizeof(*view),&period_program[i],sizeof(period_program[i])))r=AUDIO_E_ARGUMENT;
    else if(p->writing || schedule_leases[i].publishing) {ARM_STAGE(2);r=AUDIO_E_CONTEXT;}
    else if(schedule_leases[i].published) {ARM_STAGE(3);*retained=1;r=AUDIO_E_STATE;}
    else {ARM_STAGE(4);r=lease_live(b);}
    if(r==AUDIO_OK) {ARM_STAGE(5);if(!period_identity(b))r=AUDIO_E_DATA;}
    if(r==AUDIO_OK)ARM_STAGE(6);
    if(r==AUDIO_OK && (request->event!=(uint16_t)(last+1u) || last<b->groups_completed ||
       last+1u-b->groups_completed>=0x8000u))r=AUDIO_E_STALE;
    if(r==AUDIO_OK)ARM_STAGE(7);
    if(r==AUDIO_OK && (!request->period || request->period>UINT16_MAX ||
       request->period<b->config.reservation_ticks ||
       get32(b->env+100)!=b->config.group_ticks || view->period!=b->config.group_ticks))r=AUDIO_E_UNSUPPORTED;
    if(r==AUDIO_OK)ARM_STAGE(8);
    if(r==AUDIO_OK && request->period==b->config.group_ticks &&
       request->tick==((view->tick+(uint32_t)(uint16_t)(request->event-view->event)*view->period)&AUDIO_RADIO_MASK) &&
       request->fine==view->fine)r=AUDIO_E_UNSUPPORTED; /* no phase or period change */
    if(r==AUDIO_OK) {
        memset(&period_program[i],0,sizeof(period_program[i]));
        period_program[i].status=(ws63_iob_period_status){.generation=token->generation,.installation=token->installation,
            .sequence=token->sequence,.handle=token->handle,.last_old_group=last,
            .old_period=b->config.group_ticks,.new_period=request->period};
        period_program[i].request=*request;period_program[i].guard=guard;period_program[i].user=user;
        period_program[i].node=view->node;period_program[i].configuration=view->configuration;
        uint8_t published=0;
        ARM_STAGE(9);
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
        if(trace)r=schedule_publish_owned(token,view,request,period_publish_guard,b,&published,&trace->scheduler);
        else
#endif
        r=ws63_native_iob_schedule_publish(token,view,request,period_publish_guard,b,&published);
        if(published) {
            period_program[i].status.published=1;*retained=1;
            if(r!=AUDIO_OK) {
                period_program[i].status.fault=r;b->map_status.fault=r;
                ws63_native_iob_fail(b->handle,b->config.generation,r);
            }
        } else memset(&period_program[i],0,sizeof(period_program[i]));
    }
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(trace){trace->result=r;trace->retained=(uint8_t)(schedule_leases[i].published!=0);if(r==AUDIO_OK)trace->stage=10;}
#endif
    osal_irq_restore(key);return r;
#else
    (void)user;return AUDIO_E_UNSUPPORTED;
#endif
}
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
audio_result ws63_native_iob_period_arm(const ws63_iob_schedule_lease *token,
    const ws63_native_schedule_view *view,const ws63_native_schedule_request *request,uint64_t last,
    ws63_iob_period_guard guard,void *user,uint8_t *retained)
{ return period_arm_owned(token,view,request,last,guard,user,retained,NULL); }
audio_result ws63_native_iob_period_arm_observe(const ws63_iob_schedule_lease *token,
    const ws63_native_schedule_view *view,const ws63_native_schedule_request *request,uint64_t last,
    ws63_iob_period_guard guard,void *user,uint8_t *retained,ws63_period_attempt *trace)
{
    if(!trace)return AUDIO_E_ARGUMENT;
    return period_arm_owned(token,view,request,last,guard,user,retained,trace);
}
#endif
#undef ARM_STAGE
audio_result ws63_native_iob_period_read(const ws63_iob_schedule_lease *token,ws63_iob_period_status *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!token || !token->generation || !token->installation || !token->sequence || !out)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_LLCP
    unsigned key=osal_irq_lock();audio_result r=AUDIO_E_STALE;
    for(unsigned i=0;i<2;i++) {
        binding *b=&slots[i];const ws63_iob_period_status *p=&period_program[i].status;
        if(p->generation!=token->generation || p->installation!=token->installation ||
           p->sequence!=token->sequence || p->handle!=token->handle)continue;
        if(b->group_owner!=osal_get_current_tid() || p->writing)r=AUDIO_E_CONTEXT;
        else if(!lease_output(b,out,sizeof(*out)) || lease_overlap(out,sizeof(*out),token,sizeof(*token)))r=AUDIO_E_ARGUMENT;
        else { *out=*p;if(!out->fault)out->fault=b->map_status.fault;r=AUDIO_OK; }
        break;
    }
    osal_irq_restore(key);return r;
#else
    return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result ws63_native_iob_schedule_release(const ws63_iob_schedule_lease *token)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!token || !token->generation || !token->installation || !token->sequence)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_LLCP
    unsigned k=osal_irq_lock();audio_result r;binding *b=lease_find(token,&r);
    if(r==AUDIO_OK) {
        unsigned i=(unsigned)(b-slots);
        if(schedule_leases[i].publishing || period_program[i].status.writing)r=AUDIO_E_CONTEXT;
        else if(schedule_leases[i].published && (!schedule_leases[i].end_seen || !schedule_leases[i].quiet || b->env ||
           evt_task_comm_env_get(b->handle) || lm_comm_get_desc_env(b->handle))) {
            const ws63_iob_period_status *p=&period_program[i].status;
            if(!p->published || !p->verified || p->fault || p->sequence!=token->sequence ||
               !b->env || owned(b->env)!=b)r=AUDIO_E_BUSY;
            else {
                r=period_fields(b,p->new_period);
                if(r==AUDIO_OK)r=crypto_live(b);
                if(r==AUDIO_OK)r=ws63_native_event_check(&event_fences[i],p->last_old_group,b->env[7]);
            }
        }
        if(r==AUDIO_OK) {
            schedule_leases[i].held=schedule_leases[i].published=schedule_leases[i].quiet=0;
#ifdef WS63_END_RECEIPT_ENABLED
            schedule_leases[i].intent=0;
#endif
            period_program[i].guard=NULL;period_program[i].user=NULL;
        }
    }
    osal_irq_restore(k);return r;
#else
    return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result ws63_native_iob_schedule_status(const ws63_iob_schedule_lease *token,ws63_iob_schedule_status *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!token || !token->generation || !token->installation || !token->sequence || !out)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_LLCP
    unsigned k=osal_irq_lock();audio_result r;binding *b=lease_find(token,&r);
    if(r==AUDIO_OK && (!lease_output(b,out,sizeof(*out)) || lease_overlap(out,sizeof(*out),token,sizeof(*token))))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK) {
        unsigned i=(unsigned)(b-slots);
        *out=(ws63_iob_schedule_status){.deadline_us=schedule_leases[i].deadline_us,.generation=token->generation,
            .installation=token->installation,.sequence=token->sequence,.handle=token->handle,
            .held=schedule_leases[i].held,.published=schedule_leases[i].published,.publishing=schedule_leases[i].publishing,
            .native_end_seen=schedule_leases[i].end_seen,.native_destroyed=schedule_leases[i].quiet,
            .event_present=(uint8_t)(evt_task_comm_env_get(token->handle)!=NULL),
            .lm_present=(uint8_t)(lm_comm_get_desc_env(token->handle)!=NULL)};
    }
    osal_irq_restore(k);return r;
#else
    return AUDIO_E_UNSUPPORTED;
#endif
}
void evt_task_gle_iob_end_process(void *env)
{
#ifdef WS63_AUDIO_LLCP
    unsigned k=osal_irq_lock();binding *b=owned(env);
    uint32_t generation=b?b->config.generation:0;
    uint32_t installation=b?map_trace[b-slots].header.installation:0;
    uint32_t sequence=b && schedule_leases[b-slots].held?schedule_leases[b-slots].sequence:0;
    osal_irq_restore(k);
#endif
    /* Original end deletes the scheduler task and reports B004B only after
     * its active byte7 is clear. Destruction alone never proves this edge. */
    native_evt_task_gle_iob_end_process(env);
#ifdef WS63_AUDIO_LLCP
    k=osal_irq_lock();
    if(sequence && b && owned(env)==b && b->config.generation==generation &&
       map_trace[b-slots].header.installation==installation && schedule_leases[b-slots].held &&
       schedule_leases[b-slots].sequence==sequence && !b->env[7] && (get32(b->env+80)&1u))
        schedule_leases[b-slots].end_seen=1;
    osal_irq_restore(k);
#endif
}
audio_result ws63_native_iob_map_status(uint16_t handle,uint32_t generation,ws63_iob_map_status *out)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(!generation || !out) return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_STATE;
    for(unsigned n=0;n<2;n++) if(slots[n].handle==handle && slots[n].config.generation==generation) {
        *out=slots[n].map_status;r=AUDIO_OK;break;
    }
    osal_irq_restore(k);return r;
}
audio_result ws63_native_iob_map_trace_read(uint16_t handle,uint32_t generation,
    unsigned kind,unsigned index,ws63_iob_map_trace *header,ws63_iob_event_observation *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !header || kind>WS63_IOB_MAP_BEFORE_CHANGE)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_STATE;
    for(unsigned n=0;n<2;n++)if(slots[n].handle==handle && slots[n].config.generation==generation) {
        if((kind==WS63_IOB_MAP_CURRENT && index) ||
           (out && kind==WS63_IOB_MAP_CURRENT && !slots[n].map_status.events) ||
           (out && kind==WS63_IOB_MAP_STARTUP && index>=slots[n].map_status.startup_count) ||
           (out && kind>=WS63_IOB_MAP_CHANGE && index>=map_trace[n].header.used))r=AUDIO_E_ARGUMENT;
        else {
            *header=map_trace[n].header;
            if(out)*out=kind==WS63_IOB_MAP_CURRENT?map_trace[n].current:
                kind==WS63_IOB_MAP_STARTUP?slots[n].map_status.startup[index]:
                kind==WS63_IOB_MAP_CHANGE?map_trace[n].changes[index]:map_trace[n].previous[index];
            r=AUDIO_OK;
        }
        break;
    }
    osal_irq_restore(k);return r;
}
audio_result ws63_native_iob_first_parent_read(uint16_t handle,uint32_t generation,
    ws63_iob_map_trace *header,ws63_iob_first_parent *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !header || !out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_STATE;
    for(unsigned n=0;n<2;n++)if(slots[n].handle==handle && slots[n].config.generation==generation) {
        if(!map_trace[n].first_parent.captured)r=AUDIO_E_BUSY;
        else {*header=map_trace[n].header;*out=map_trace[n].first_parent;r=AUDIO_OK;}
        break;
    }
    osal_irq_restore(k);return r;
}
audio_result ws63_native_iob_selected_parent_read(uint16_t handle,uint32_t generation,
    uint32_t installation,unsigned index,ws63_iob_map_trace *header,ws63_iob_first_parent *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!generation || !installation || !header || !out || index>=WS63_IOB_MAP_CHANGE_CAPACITY)return AUDIO_E_ARGUMENT;
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_STATE;
    for(unsigned n=0;n<2;n++)if(slots[n].handle==handle && slots[n].config.generation==generation) {
        if(map_trace[n].header.installation!=installation)r=AUDIO_E_STALE;
        else if(index>=map_trace[n].header.used || !map_trace[n].selected_parent[index].captured)r=AUDIO_E_BUSY;
        else {*header=map_trace[n].header;*out=map_trace[n].selected_parent[index];r=AUDIO_OK;}
        break;
    }
    osal_irq_restore(k);return r;
#else
    (void)handle;return AUDIO_E_UNSUPPORTED;
#endif
}

int evt_task_gle_iob_destory(uint16_t id)
{
    unsigned key=osal_irq_lock();
    uint32_t retired_generation=0,retired_installation=0;
    ws63_native_iob_retire(id);
    for (unsigned i=0;i<2;i++) {
        if (slots[i].used && slots[i].handle==id) {
            retired_generation=slots[i].config.generation;
            retired_installation=map_trace[i].header.installation;
#ifdef WS63_AUDIO_VENDOR_TURN
            ws63_turn_retire_locked(slots[i].env,retired_generation,retired_installation);
#endif
            slots[i].env=NULL; slots[i].used=slots[i].crypto_owned;
        }
    }
    osal_irq_restore(key);
    int r=native_evt_task_gle_iob_destory(id);
    if(!r && retired_generation) {
        key=osal_irq_lock();
        for(unsigned i=0;i<2;i++)if(!slots[i].env && slots[i].handle==id &&
            rx_phase[i].stats.generation==retired_generation && map_trace[i].header.installation==retired_installation) {
            if(rx_phase[i].stats.track_pending) {
                rx_phase[i].stats.track_pending=0;++rx_phase[i].stats.track_cancelled;
            }
            if(schedule_leases[i].held)schedule_leases[i].quiet=1;
        }
        osal_irq_restore(key);
    }
    return r;
}
void evt_task_gle_iob_env_deinit(void)
{
    unsigned key=osal_irq_lock();
    uint32_t generations[2]={slots[0].config.generation,slots[1].config.generation};
    uint32_t installations[2]={map_trace[0].header.installation,map_trace[1].header.installation};
    ws63_native_iob_retire_all();
    for (unsigned i=0;i<2;i++) {
#ifdef WS63_AUDIO_VENDOR_TURN
        ws63_turn_retire_locked(slots[i].env,generations[i],installations[i]);
#endif
        slots[i].env=NULL; slots[i].used=slots[i].crypto_owned;
    }
    osal_irq_restore(key);
    native_evt_task_gle_iob_env_deinit();
    key=osal_irq_lock();
    for(unsigned i=0;i<2;i++)if(!slots[i].env && generations[i] &&
        rx_phase[i].stats.generation==generations[i] && map_trace[i].header.installation==installations[i]) {
        if(rx_phase[i].stats.track_pending) {
            rx_phase[i].stats.track_pending=0;++rx_phase[i].stats.track_cancelled;
        }
        if(schedule_leases[i].held)schedule_leases[i].quiet=1;
    }
    osal_irq_restore(key);
}

/* Called with IRQs excluded. Never free a native object or reset counters. */
static audio_result reap_crypto(binding *b)
{
    if(!b->crypto_owned)return AUDIO_OK;
#ifdef WS63_AUDIO_PARENT_AUTH
    audio_result r=ws63_parent_crypto_retire_iob(b->config.parent_acb,
        b->config.generation,b->config.crypto_epoch,b->handle);
    if(r==AUDIO_OK) { b->crypto_owned=0;b->used=0;b->env=NULL; }
    return r;
#else
    return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result ws63_native_iob_reap_configured(uint16_t handle,uint32_t generation)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(handle>=g_max_nb_active_link || !generation)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(evt_task_comm_env_get(handle) || lm_comm_get_desc_env(handle))r=AUDIO_E_BUSY;
    else {
        for(unsigned i=0;i<2;i++)if(schedule_leases[i].held && slots[i].handle==handle) {
            r=slots[i].config.generation==generation?AUDIO_E_BUSY:AUDIO_E_STALE;break;
        }
        if(r==AUDIO_OK)for(unsigned i=0;i<2;i++)if(slots[i].crypto_owned && slots[i].handle==handle) {
            r=slots[i].config.generation==generation?reap_crypto(&slots[i]):AUDIO_E_STALE;break;
        }
    }
    osal_irq_restore(k);return r;
}

audio_result ws63_native_iob_start_configured(const void *legacy,
    const ws63_native_iob_config *c, ws63_native_iob_build *out)
{
    if (!out) { return AUDIO_E_ARGUMENT; }
    *out=(ws63_native_iob_build){.handle=UINT16_MAX,.native_status=-1};
    if (osal_in_interrupt()) { return AUDIO_E_CONTEXT; }
    if (!legacy || !c || !c->generation || c->role>1 || !c->group_ticks ||
        !c->event_ticks || !c->first_offset_ticks || c->first_offset_ticks>511 ||
        !c->reservation_ticks || c->reservation_ticks>c->group_ticks || !c->event_count ||
        c->shared_crc24>0xffffffu) { return AUDIO_E_ARGUMENT; }
#ifdef WS63_AUDIO_VENDOR_FT2
    if(!ft2_configured(c))return AUDIO_E_UNSUPPORTED;
    const uint8_t packed_bandwidth=0x05,psk=1;
#else
    uint8_t packed_bandwidth;
    switch(c->phy_profile) {
    case WS63_IOB_PHY_GFSK1M: packed_bandwidth=0;break;
#ifdef WS63_AUDIO_PCM_PSK4M
    case WS63_IOB_PHY_PSK4M_MCS10: packed_bandwidth=0x0a;break;
#endif
#ifdef WS63_AUDIO_VENDOR_GFSK2M
    case WS63_IOB_PHY_GFSK2M: packed_bandwidth=0x05;break;
#endif
    default:return AUDIO_E_UNSUPPORTED;
    }
    const uint8_t psk=(uint8_t)(c->phy_profile==WS63_IOB_PHY_PSK4M_MCS10);
#endif
#ifndef WS63_AUDIO_PARENT_AUTH
    if(c->crypto_epoch)return AUDIO_E_UNSUPPORTED;
#endif
    if(c->crypto_epoch && (!c->follow_parent || !c->guard))return AUDIO_E_ARGUMENT;
    if(c->map_valid>1 || c->follow_parent>1 || (c->follow_parent && (!c->map_valid || c->parent_acb>=g_max_nb_active_link)) ||
       (c->map_valid && (c->sed_map[9]&0xf0u))) return AUDIO_E_ARGUMENT;
    if(c->map_valid) {
        unsigned any=0;for(unsigned n=0;n<10;n++) any|=c->sed_map[n];
        if(!any) return AUDIO_E_ARGUMENT;
    }
    /* Necessary native field bounds only, NOT an airtime/admission proof. */
    uint32_t last=(uint32_t)(c->event_count-1u)*c->event_ticks+c->first_offset_ticks;
    if (last>=c->group_ticks || last>=c->reservation_ticks) { return AUDIO_E_UNSUPPORTED; }
    uint32_t words[2];
    audio_result r=audio_iob_syncword_validate(c->shared_pid,psk);
    if (r!=AUDIO_OK) { return r; }
    r=audio_iob_syncword_encode(c->shared_pid,0,words);
    if (r!=AUDIO_OK) { return r; }
    uint32_t params[20]; memcpy(params,legacy,sizeof(params));
    /* Make the copied fields seen by LM agree with the event configuration. */
    uint8_t *p=(uint8_t *)params;
    put16(p+9,c->group_ticks); p[23]=(uint8_t)(psk?0x22:0);
    p[24]&=0xfeu;p[32]=(uint8_t)((p[32]&0xf0u)|packed_bandwidth);
    p[38]=(uint8_t)c->shared_crc24; p[39]=(uint8_t)(c->shared_crc24>>8);
    p[40]=(uint8_t)(c->shared_crc24>>16); p[41]=0;
    if(c->map_valid) memcpy(p+50,c->sed_map,10);
    osal_kthread_lock(); unsigned key=osal_irq_lock();
    binding *b=NULL;
    int crypto_tombstone=0;
    for(unsigned i=0;i<2;i++)if(slots[i].crypto_owned &&
        (!slots[i].env || evt_task_comm_env_get(slots[i].handle)!=slots[i].env))crypto_tombstone=1;
    if (!pending && !crypto_tombstone) {
        for (unsigned i=0;i<2;i++) { if (!slots[i].used && !schedule_leases[i].held) { b=&slots[i]; break; } }
    }
    if (!b) { osal_irq_restore(key); osal_kthread_unlock(); return AUDIO_E_BUSY; }
    *b=(binding){.config=*c,.syncword=words[0],.handle=UINT16_MAX,.used=1,
        .group_owner=osal_get_current_tid()};
    memset(&schedule_leases[b-slots],0,sizeof(schedule_leases[0]));
    memset(&period_program[b-slots],0,sizeof(period_program[0]));
    memset(&event_fences[b-slots],0,sizeof(event_fences[0]));
    memset(&event_anomalies[b-slots],0,sizeof(event_anomalies[0]));
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
    memset(&event_sources[b-slots],0,sizeof(event_sources[0]));
#endif
    memset(&cancel_traces[b-slots],0,sizeof(cancel_traces[0]));
#ifdef WS63_AUDIO_NATIVE_CANCEL_SOURCE
    memset(&cancel_sources[b-slots],0,sizeof(cancel_sources[0]));
#endif
    memset(&map_trace[b-slots],0,sizeof(map_trace[0]));
    map_trace[b-slots].header.generation=c->generation;
    if(map_installation==UINT32_MAX)map_trace[b-slots].header.saturated=1;
    else map_trace[b-slots].header.installation=++map_installation;
    if(psk)(void)audio_iob_syncword_encode(c->shared_pid,1,b->psk_syncword);
    phy_observed[b-slots]=(ws63_iob_phy_observation){.generation=c->generation,.profile=c->phy_profile};
    memset(&counter_step[b-slots],0,sizeof(counter_step[0]));
    memset(&sync_watch[b-slots],0,sizeof(sync_watch[0]));
    memset(&rx_phase[b-slots],0,sizeof(rx_phase[0]));rx_phase[b-slots].stats.generation=c->generation;
#ifdef WS63_AUDIO_PCM_SESSION
    memset(&rx_status[b-slots],0,sizeof(rx_status[0]));rx_status[b-slots].summary.generation=c->generation;
#endif
    rx_phase[b-slots].stats.group_ticks=c->group_ticks;
    b->map_status.generation=c->generation;
    uint16_t handle=UINT16_MAX;
    pending=b; pending_handle=&handle; pending_owner=osal_get_current_tid();
    osal_irq_restore(key);
    int status=c->role ? lm_gle_iob_start_slave(&handle,params) : lm_gle_iob_start_master(&handle,params);
    key=osal_irq_lock();
    out->generation=c->generation; out->syncword=words[0]; out->native_status=status;
    out->map_installation=map_trace[b-slots].header.installation;
    out->admission=b->admission;
    out->handle=handle; out->installed=b->installed; out->scheduler_called=b->scheduler_called;
    int live=handle<g_max_nb_active_link &&
        (evt_task_comm_env_get(handle) || lm_comm_get_desc_env(handle));
    int valid=!status && b->used && owned(b->env)==b && matches(b) && b->scheduler_called;
    /* Save before reap clears ownership. Resource retirement does not undo
     * key/IV namespace consumption, including a partially installed child. */
    out->crypto_consumed=b->crypto_owned;
    if(!valid && !live && b->crypto_owned)(void)reap_crypto(b);
    out->retained=(uint8_t)(!valid && (live || b->crypto_owned));
    if (!valid && !out->retained) { memset(b,0,sizeof(*b)); }
    else if (!valid) { b->used=1; b->handle=handle; b->failed=1; }
    /* The guard context may live on the caller's stack; never retain it. */
    b->config.guard=NULL;b->config.guard_user=NULL;
    pending=NULL; pending_handle=NULL;
    osal_irq_restore(key); osal_kthread_unlock();
    return valid ? AUDIO_OK : (out->retained ? AUDIO_E_STATE :
        (out->admission!=AUDIO_OK?out->admission:AUDIO_E_RESOURCE));
}
