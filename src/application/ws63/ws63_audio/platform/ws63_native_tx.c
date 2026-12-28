#ifdef WS63_AUDIO_PCM_LAYOUT_CAPTURE
#include "ws63_pcm_layout.h"
#endif
/* Hash-pinned Controller017a773c...f6ddc7f: private native TX ownership.
 * Original programming still updates existing descriptors and SED links.
 * Owned preallocated nodes are intercepted only at their real native release. */
#include "ws63_native_tx.h"
#include "ws63_vendor_turn.h"
#ifdef WS63_AUDIO_VENDOR_RECEIPT
#include "ws63_rf_proof.h"
#include "ws63_rf_receipt.h"
#endif
#ifdef WS63_AUDIO_VENDOR_CCM_SELECTOR
#include "ws63_ccm_selector.h"
#endif
#include "audio_ws63_profile.h"
#ifdef WS63_AUDIO_PCM_SECURE
#include "ws63_native_iob_config.h"
#endif
#include "ws63_native_iob.h"
#include "ws63_native_work.h"
#include "audio_radio_time.h"
#include "ws63_pcm_source.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <string.h>
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
#if !defined(WS63_AUDIO_NATIVE_TEST) && (!defined(WS63_AUDIO_PCM_SECURE) || \
    !((defined(WS63_AUDIO_PCM_TX_ALIGN4) && defined(WS63_AUDIO_PCM_1440_SESSION)) || \
      (defined(WS63_AUDIO_PCM_BODY_PERIODIC) && defined(WS63_AUDIO_PCM_BODY_RESTART))))
#error Checked TX copy requires the secure1440B or retained periodic BODY comparison
#endif
extern int memcpy_s(void *,size_t,const void *,size_t);
#endif
#ifdef WS63_AUDIO_NATIVE_TEST
extern uint8_t ws63_test_em[];
#define EM_BASE ((uintptr_t)ws63_test_em)
#else
#define EM_BASE ((uintptr_t)0x49010000u)
_Static_assert(sizeof(void *)==4,"Pinned TX ABI requires RV32");
#endif
extern uint32_t g_em_size;
extern uint16_t g_em_comm_txpd_desc_offset,g_em_gle_tx_buff_data_size;
#if defined(WS63_AUDIO_PCM_TX_ENVELOPE) || defined(WS63_AUDIO_PCM_TX_BLOCK_START) || defined(WS63_AUDIO_PCM_TX_MCS_FROM_SED) || defined(WS63_AUDIO_VENDOR_TX_PD)
extern uint16_t g_em_comm_sed_offset;
#endif
#ifdef WS63_AUDIO_PCM_TX_MCS_FROM_SED
#ifndef WS63_AUDIO_NATIVE_TEST
#if defined(WS63_AUDIO_VENDOR_FT2)
#if WS63_AUDIO_VENDOR_TURN!=1 || WS63_AUDIO_VENDOR_AC2!=1 || WS63_AUDIO_VENDOR_B2_MAP!=1 || \
    WS63_AUDIO_VENDOR_TX_PD!=1 || WS63_AUDIO_VENDOR_FT2_PILOT!=0 || WS63_AUDIO_VENDOR_FT2_GAP_US!=223
#error Per-PDU FT2 MCS requires the pinned protected P0 follower
#endif
#elif !defined(WS63_AUDIO_PCM_BODY_PSK4M) || !defined(WS63_AUDIO_PCM_SECURE)
#error Per-PDU MCS requires the explicit secure PSK4M BODY candidate
#endif
#endif
extern void native_evt_task_gle_iob_fill_txpd(void *,void *);
#endif
#ifdef WS63_AUDIO_PCM_TX_ENVELOPE
#if !defined(WS63_AUDIO_PCM_SECURE) || !defined(WS63_AUDIO_PCM_LAYOUT_CAPTURE)
#error TX envelope capture requires the secure native PCM layout entry
#endif
#endif
#if WS63_TX_STORAGE_ALIGNMENT==4u || defined(WS63_AUDIO_PCM_TX_ENVELOPE)
extern uint16_t g_em_gle_tx_buff_data_offset;
#endif
extern void *evt_task_comm_env_get(uint16_t),*lm_comm_get_desc_env(uint16_t);
extern void *em_alloc_txpd(uint32_t),*em_alloc_gle_pri_tx_buff(void);
extern void em_free_txpd(void *),em_free_gle_pri_tx_buff(void *);
extern int encrypt_is_tx_mic_en(uint16_t);
extern void native_evt_task_gle_iob_prog_hci_data(void *);
extern int native_evt_task_gle_iob_tx_node_free(void *);
extern void evt_task_gle_iob_init_txpd(uint16_t);
extern void evt_task_gle_iob_config_tx_flush_time(void *,void *,unsigned);
extern void evt_task_gle_iob_prog_tx_node(void *,void *);
extern uint64_t evt_task_gle_iob_cal_basecnt(uint8_t,uint8_t,void *);
extern uint64_t evt_task_gle_iob_get_base(uint16_t,unsigned);
extern uint32_t list_size(const void *);
extern void *list_head(const void *);
#ifdef WS63_AUDIO_NATIVE_TEST
extern void *ws63_native_tx_test_list_next(const void *);
#endif
enum { FREE,QUEUED,INFLIGHT,DONE };
typedef struct {
    uint8_t *node,*aux,*buffer;
    uint16_t offset,index,capacity;
#if WS63_TX_STORAGE_ALIGNMENT==4u
    uint16_t original_offset;
    uint8_t offset_changed;
#endif
    uint8_t state;
    uint64_t deadline,order;
    ws63_native_tx_result result;
#ifdef WS63_AUDIO_VENDOR_RECEIPT
    uint8_t rf_ramp;
#endif
} slot;
static struct {
    uint8_t active,preparing,paused,scheduling; /*0 none,1 FIFO,2 group,3 pair,4 bound pair,5 dual SDU */
    uint8_t *env,*lm;
    uint16_t handle,maximum;
    uint32_t generation;
    uint32_t drain_sequence;
    uint8_t drain_held,drain_kind,drain_stop;
    uint64_t order,not_before,producer_us;
    uint32_t producer_group_ticks;
    uint16_t producer_events; /* env346/NSE: not an event-group count */
    uint8_t have_producer;
    uint64_t descriptor_base,wire_base;
    uint8_t have_counter,counter_used,new_packets;
#ifdef WS63_AUDIO_PCM_TX_MCS_FROM_SED
    uint8_t phy_ready,phy_control;
#endif
    long owner;
    slot slots[WS63_TX_CREDITS];
    ws63_native_tx_stats stats;
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
    uint32_t attempt_serial;
    ws63_native_tx_attempt attempt;
#endif
#ifdef WS63_AUDIO_PCM_TX_CUTOFF_TRACE
    ws63_tx_cutoff_points cutoff;
#endif
} path;
static uint32_t drain_serial;
#ifdef WS63_AUDIO_PCM_TX_PREFIX_MARKER
static ws63_native_prefix_trace prefix_trace;
#endif
#ifdef WS63_AUDIO_NATIVE_TEST
/* Counter-wrap model injection; absent from every device build. */
void ws63_native_tx_test_submitted_count(uint32_t value) { path.stats.submitted=value; }
void ws63_native_tx_test_drain_sequence(uint32_t value) { drain_serial=value; }
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
void ws63_native_tx_test_attempt_serial(uint32_t value) { path.attempt_serial=value; }
#endif
#endif
static uint16_t u16(const volatile uint8_t *p) { return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
static uint32_t u32(const uint8_t *p) { return u16(p)|((uint32_t)u16(p+2)<<16); }
static void put16(uint8_t *p,uint16_t v) { p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8); }
static void put32(uint8_t *p,uint32_t v) { put16(p,(uint16_t)v);put16(p+2,(uint16_t)(v>>16)); }
#ifdef WS63_AUDIO_PCM_TX_PREFIX_MARKER
static int prefix_geometry(unsigned n,uint32_t *block_out)
{
    const slot *s=&path.slots[n];
    uint32_t stride=g_em_gle_tx_buff_data_size;
    if(!s->node || !s->buffer || !s->offset_changed || u16(s->node+4)!=s->index ||
       (s->buffer[7]&7u)!=1)return 0;
    uint32_t block=(uint32_t)g_em_gle_tx_buff_data_offset+(uint32_t)s->buffer[6]*stride;
    if(!stride || (stride&3u) || block>UINT16_MAX || block>g_em_size ||
       stride>g_em_size-block || block+2u!=s->original_offset || block+4u!=s->offset ||
       (s->offset&3u) || u16(s->buffer+4)!=s->offset ||
       s->capacity!=stride-4u || (uint32_t)path.maximum+AUDIO_WS63_MIC_BYTES>s->capacity)return 0;
    for(unsigned i=0;i<WS63_TX_CREDITS;i++) {
        uint32_t pd=(uint32_t)g_em_comm_txpd_desc_offset+28u*path.slots[i].index;
        if(block<pd+28u && pd<block+stride)return 0;
    }
    *block_out=block;return 1;
}
static audio_result prefix_seed(void)
{
    if(prefix_trace.used)return AUDIO_OK; /* never rearm, even after reopen */
    uint32_t block[WS63_TX_CREDITS];
    /* Validate BOTH allocations and live queues before the first EM write.
     * This probe admits only the pinned four-byte owned headroom layout. */
    for(unsigned n=0;n<WS63_TX_CREDITS;n++)if(!prefix_geometry(n,&block[n]))return AUDIO_E_DATA;
    if(path.slots[0].buffer==path.slots[1].buffer || path.slots[0].node==path.slots[1].node ||
       (block[0]<block[1]+g_em_gle_tx_buff_data_size && block[1]<block[0]+g_em_gle_tx_buff_data_size) ||
       list_size(path.env+240) || list_size(path.env+252))return AUDIO_E_DATA;
    prefix_trace.generation=path.generation;prefix_trace.handle=path.handle;
    prefix_trace.em_size=g_em_size;prefix_trace.stride=g_em_gle_tx_buff_data_size;
    for(unsigned n=0;n<WS63_TX_CREDITS;n++) {
        volatile uint8_t *p=(volatile uint8_t *)(EM_BASE+block[n]);
        prefix_trace.block[n]=(uint16_t)block[n];prefix_trace.offset[n]=path.slots[n].offset;
        for(unsigned i=0;i<4;i++) {
            static const uint8_t marker[4]={0xd3,0x6c,0xa5,0x5a};
            prefix_trace.before[n][i]=p[i];
            prefix_trace.marker[n][i]=(uint8_t)(marker[i]^(n?0xffu:0u));
            p[i]=prefix_trace.marker[n][i];
        }
        prefix_trace.seeded|=(uint8_t)(1u<<n);
    }
    prefix_trace.used=1;return AUDIO_OK;
}
static audio_result prefix_restore(void)
{
    if(!prefix_trace.used || prefix_trace.restored==3u)return AUDIO_OK;
    uint32_t block[WS63_TX_CREDITS];
    int valid=prefix_trace.seeded==3u && prefix_trace.generation==path.generation &&
        prefix_trace.handle==path.handle && prefix_trace.em_size==g_em_size &&
        prefix_trace.stride==g_em_gle_tx_buff_data_size;
    for(unsigned n=0;n<WS63_TX_CREDITS;n++)
        if(!prefix_geometry(n,&block[n]) || block[n]!=prefix_trace.block[n] ||
           path.slots[n].offset!=prefix_trace.offset[n])valid=0;
    if(!valid) { if(prefix_trace.faults!=UINT32_MAX)++prefix_trace.faults;return AUDIO_E_DATA; }
    /* Caller already proved absent env/LM and all slots FREE. A changed marker
     * is evidence of a writer, not grounds to skip safe original restoration. */
    for(unsigned n=0;n<WS63_TX_CREDITS;n++) {
        volatile uint8_t *p=(volatile uint8_t *)(EM_BASE+block[n]);
        for(unsigned i=0;i<4;i++) {
            prefix_trace.retired[n][i]=p[i];p[i]=prefix_trace.before[n][i];
            prefix_trace.after[n][i]=p[i];
        }
        int same=1;
        for(unsigned i=0;i<4;i++)if(prefix_trace.after[n][i]!=prefix_trace.before[n][i])same=0;
        if(same)prefix_trace.restored|=(uint8_t)(1u<<n);
    }
    if(prefix_trace.restored!=3u) {
        if(prefix_trace.faults!=UINT32_MAX)++prefix_trace.faults;
        return AUDIO_E_DATA;
    }
    return AUDIO_OK;
}
const ws63_native_prefix_trace *ws63_native_tx_prefix_retired(void)
{
    if(osal_in_interrupt())return NULL;
    unsigned k=osal_irq_lock();
    const ws63_native_prefix_trace *out=prefix_trace.used && prefix_trace.restored==3u &&
        !path.active && !path.preparing?&prefix_trace:NULL;
    osal_irq_restore(k);return out;
}
#endif
static void *pointer(const uint8_t *p)
{
#ifdef WS63_AUDIO_NATIVE_TEST
    void *out;memcpy(&out,p,sizeof(out));return out;
#else
    return (void *)(uintptr_t)u32(p);
#endif
}
static void putpointer(uint8_t *p,void *v)
{
#ifdef WS63_AUDIO_NATIVE_TEST
    memcpy(p,&v,sizeof(v));
#else
    put32(p,(uint32_t)(uintptr_t)v);
#endif
}
static int live(void)
{
    return path.active && evt_task_comm_env_get(path.handle)==path.env &&
        lm_comm_get_desc_env(path.handle)==path.lm && ws63_native_iob_tx_live(path.handle,path.generation);
}
#ifdef WS63_AUDIO_VENDOR_TX_PD
#if !defined(WS63_AUDIO_NATIVE_TEST) && (!defined(WS63_AUDIO_VENDOR_RX_BASE) || !defined(WS63_AUDIO_PCM_SECURE))
#error Only the authenticated vendor RX-base follower may sample TX descriptors
#endif
#ifdef WS63_AUDIO_VENDOR_TX_RETIRE
#if defined(WS63_AUDIO_VENDOR_FLUSH_FIRST) || defined(WS63_AUDIO_VENDOR_TURN)
/* First matching flush clock while this ticket was armed. This precedes
 * the native queue walk, so even a valid sample proves no head visit. */
static inline void first_flush_sample(ws63_tx_pd_snapshot *d,uint32_t old_shift,uint32_t old_deadline)
{
    if(d->first_flush) {
#ifdef WS63_AUDIO_VENDOR_TURN
        /* START can correct shift between two walks. The first observation
         * carries its own adjusted delta. A changed deadline or intra-event
         * shift still invalidates the observation. */
        if(d->deadline!=old_deadline || (d->clock_event==d->event && d->shift!=old_shift))
            d->first_flush=1;
#else
        if(d->shift!=old_shift || d->deadline!=old_deadline)d->first_flush=1;
#endif
        return;
    }
    uint16_t age=(uint16_t)(d->clock_event-d->event);
    uint32_t biased=(d->coarse+d->shift-d->deadline+8192u)&0x3fffffffu;
    if(d->observed!=1)d->first_flush=1;
    else if(age>1u)d->first_flush=2;
    else if(biased>=16384u)d->first_flush=3;
    else d->first_flush=(uint16_t)(0x8000u|((uint32_t)age<<14)|biased);
}
#endif
/* The vendor compares a single coarse sample against every owned node it
 * pops in this call. No extra native clock read. Observe at most two slots
 * and retain neither the auxiliary pointer nor any link security material.
 * Same-event evidence remains conditional on the stable offset and caller. */
void ws63_native_tx_flush_clock(uint32_t coarse)
{
    unsigned k=osal_irq_lock();
#ifdef WS63_AUDIO_VENDOR_TURN
    if(!ws63_turn_owns_walk_locked(path.env)) { osal_irq_restore(k);return; }
#endif
    if(path.active && path.env) {
        uint16_t event=u16(path.env+148);
        uint32_t shift=u32(path.env+84);
        for(unsigned i=0;i<WS63_TX_CREDITS;i++) {
            slot *s=&path.slots[i];
            ws63_tx_pd_snapshot *d=&s->result.pd;
            if(s->state!=INFLIGHT || !d->armed)continue;
            d->clock_sampled=0;
            if(!s->node || !s->aux || pointer(s->node+12)!=s->aux ||
               s->index!=d->index || u16(s->node+4)!=s->index) {
#if defined(WS63_AUDIO_VENDOR_FLUSH_FIRST) || defined(WS63_AUDIO_VENDOR_TURN)
                d->first_flush=1; /* Never backfill a missed identity check. */
#endif
                continue;
            }
#if defined(WS63_AUDIO_VENDOR_FLUSH_FIRST) || defined(WS63_AUDIO_VENDOR_TURN)
            uint32_t old_shift=d->shift,old_deadline=d->deadline;
#endif
            d->clock_event=event;d->coarse=coarse;d->shift=shift;
            d->deadline=u32(s->aux+8);d->clock_sampled=1;
#ifdef WS63_AUDIO_VENDOR_TURN
            uint16_t prior=d->first_flush;
#endif
#if defined(WS63_AUDIO_VENDOR_FLUSH_FIRST) || defined(WS63_AUDIO_VENDOR_TURN)
            first_flush_sample(d,old_shift,old_deadline);
#endif
#ifdef WS63_AUDIO_VENDOR_TURN
            if(!prior)ws63_turn_first_locked(path.env,path.generation,s->result.native_event,
                s->result.ticket,s->node,d->first_flush);
#endif
        }
    }
    osal_irq_restore(k);
}
#endif
/* Called under the same IRQ exclusion as original START return. Do not
 * interpret a head match or a retirement bit as a radio transmission. */
void ws63_native_tx_observe_installed(void *env,uint32_t generation,uint16_t callback_event,int result)
{
    if(!path.active || path.env!=env || path.generation!=generation)return;
    for(unsigned i=0;i<WS63_TX_CREDITS;i++) {
        slot *s=&path.slots[i];
        ws63_tx_pd_snapshot *d=&s->result.pd;
        if(s->state!=INFLIGHT || !d->armed || d->observed)continue;
        d->observed=2; /* never backfill a missed or invalid first observation */
        d->callback=callback_event;d->native_result=result;d->event=u16(path.env+148);
        uint32_t pd=(uint32_t)g_em_comm_txpd_desc_offset+28u*s->index;
        uint32_t sed=(uint32_t)g_em_comm_sed_offset+196u*path.handle;
        if(d->event!=s->result.native_event || !live() || d->handle!=path.handle ||
           d->index!=s->index || d->pd!=pd || !s->buffer || u16(s->buffer+4)!=d->offset ||
           pd+28u>g_em_size || sed+196u>g_em_size || (pd<sed+196u && sed<pd+28u))continue;
        const volatile uint8_t *a=(const volatile uint8_t *)(EM_BASE+sed);
        const volatile uint8_t *b=(const volatile uint8_t *)(EM_BASE+pd);
        d->head=u16(a+22);
        d->sed26=u16(a+26);d->sed100=u16(a+100);d->sed156=u16(a+156);
        d->pd4=u16(b+4);d->pd8=u16(b+8);d->pd10=u16(b+10);
        d->pd18=u16(b+18);d->pd22=u16(b+22);d->pd24=u16(b+24);
        d->head_end=u16(a+22);d->observed=1;
    }
}
#endif
#ifdef WS63_AUDIO_PCM_TX_ENVELOPE
static uint16_t original_offset(const slot *s)
{
#if WS63_TX_STORAGE_ALIGNMENT==4u
    return s->original_offset;
#else
    return s->offset;
#endif
}
static void envelope_begin(slot *s,uint32_t pd)
{
    if(!ws63_pcm_envelope_wanted())return;
    uint32_t block=(uint32_t)g_em_gle_tx_buff_data_offset+(uint32_t)s->buffer[6]*g_em_gle_tx_buff_data_size;
    uint32_t sed=(uint32_t)g_em_comm_sed_offset+196u*path.handle;
    ws63_pcm_envelope_meta m={.generation=path.generation,.source_generation=s->result.source_generation,
        .ticket=s->result.ticket,.counter=s->result.wire_counter,.length=s->result.length,
        .handle=path.handle,.index=s->index,.em_size=g_em_size,.block=(uint16_t)block,
        .stride=g_em_gle_tx_buff_data_size,.original=original_offset(s),.offset=s->offset,
        .capacity=s->capacity,.pd=(uint16_t)pd,.sed=(uint16_t)sed,.role=path.env[42],
        .env264=path.env[264],.env265=path.env[265],.new_packets=path.new_packets,
        .generated_us=s->result.generated_us,.accepted_us=s->result.accepted_us,
        .programmed_us=s->result.programmed_us};
    /* Narrowing failures become missing diagnostic evidence, never EM reads. */
    if(block>UINT16_MAX || sed>UINT16_MAX || pd>UINT16_MAX)m.stride=0;
    ws63_pcm_envelope_begin(&m,(const volatile uint8_t *)EM_BASE,s->buffer,uapi_tcxo_get_us());
}
void ws63_native_tx_observe_installed(void *env,uint32_t generation,uint16_t callback_event,int result)
{
    unsigned k=osal_irq_lock();uint32_t ticket=0;
    if(!path.active || path.env!=env || path.generation!=generation || !live() ||
       !ws63_pcm_envelope_pending(path.handle,generation,&ticket)) { osal_irq_restore(k);return; }
    slot *s=NULL;
    for(unsigned i=0;i<WS63_TX_CREDITS;i++)if(path.slots[i].result.ticket==ticket)s=&path.slots[i];
    unsigned reason=0;
    if(!s || s->state!=INFLIGHT)reason=1;
    else if(!s->buffer)reason=2;
    else {
        uint32_t block=(uint32_t)g_em_gle_tx_buff_data_offset+(uint32_t)s->buffer[6]*g_em_gle_tx_buff_data_size;
        uint32_t pd=(uint32_t)g_em_comm_txpd_desc_offset+28u*s->index;
        uint32_t sed=(uint32_t)g_em_comm_sed_offset+196u*path.handle;
        if(u16(s->buffer+4)!=s->offset || (s->buffer[7]&7u)!=1u ||
           block+2u!=original_offset(s) || block>g_em_size || g_em_size-block<g_em_gle_tx_buff_data_size ||
           pd>g_em_size || g_em_size-pd<28u || sed>g_em_size || g_em_size-sed<196u ||
           !ws63_pcm_envelope_bounds(g_em_size,block,g_em_gle_tx_buff_data_size,original_offset(s),
               s->offset,s->capacity,pd,sed))reason=2;
    }
    ws63_pcm_envelope_installed(reason,(const volatile uint8_t *)EM_BASE,callback_event,
        u16(path.env+148),result,uapi_tcxo_get_us());
    osal_irq_restore(k);
}
#endif
static audio_result access(uint16_t h,uint32_t gen)
{
    if(osal_in_interrupt() || (path.active && path.owner!=osal_get_current_tid())) return AUDIO_E_CONTEXT;
    if(!gen) return AUDIO_E_ARGUMENT;
    if(!path.active || h!=path.handle) return AUDIO_E_STATE;
    return gen==path.generation?AUDIO_OK:AUDIO_E_STALE;
}
static int security_ok(const uint8_t *env,uint16_t handle,uint32_t generation)
{
    if(!env || env[264] || env[265])return 0;
#ifdef WS63_AUDIO_PCM_SECURE
    return encrypt_is_tx_mic_en(handle)==1 && ws63_native_iob_secure(handle,generation)==AUDIO_OK;
#else
    (void)generation;return !encrypt_is_tx_mic_en(handle);
#endif
}
#ifdef WS63_AUDIO_VENDOR_FT2
#if WS63_AUDIO_VENDOR_FT2 != 1 || !defined(WS63_AUDIO_VENDOR_FT2_PILOT) || \
    !defined(WS63_AUDIO_PCM_TX_MCS_FROM_SED) || WS63_AUDIO_PCM_TX_MCS_FROM_SED != 1 || \
    WS63_AUDIO_PCM_SECURE!=1 || WS63_AUDIO_PARENT_AUTH!=1 || WS63_AUDIO_VENDOR_INSTALL!=1 || \
    defined(WS63_AUDIO_VENDOR_GFSK2M) || defined(WS63_AUDIO_PCM_GFSK2M_DIAG) || \
    defined(WS63_AUDIO_PCM_PSK4M) || defined(WS63_AUDIO_PCM_BODY_PSK4M)
#error "FT2 requires the isolated T MCS6 constructor"
#endif
_Static_assert(WS63_AUDIO_VENDOR_FT2_PILOT==0 || WS63_AUDIO_VENDOR_FT2_PILOT==2,
               "only symmetric pilot 4:1 or 16:1");
#elif defined(WS63_AUDIO_VENDOR_FT2_PILOT)
#error "missing FT2 profile"
#endif
#ifdef WS63_AUDIO_PCM_TX_MCS_FROM_SED
/* Controller017a ACB/IMB copy SED92[14:13] and SED126[3:2] to TXPD18[3:0].
 * IOB fill_txpd instead forces low6=2 for frame2. Only one profile per image. */
#ifdef WS63_AUDIO_VENDOR_FT2
static audio_result ft2_tx_control(uint8_t *control)
{
    uint32_t offset=(uint32_t)g_em_comm_sed_offset+196u*path.handle;
    if(!path.env || u16(path.env+40)!=path.handle || offset>g_em_size || g_em_size-offset<196u)
        return AUDIO_E_DATA;
    const volatile uint8_t *s=(const volatile uint8_t *)(EM_BASE+offset);
    const uint16_t format=u16(s+92),coding=u16(s+126),mode=u16(s+154),frame=u16(s+168);
    if(path.env[42]!=1 || path.env[60]!=2 || path.env[61]!=2 || path.env[62]!=1 || path.env[63]!=1 ||
       (format&0x6707u)!=0x4101u || (mode&0xe000u)!=0x4000u || (frame&0x0c00u)!=0x0800u ||
       (coding&0x003fu)!=(WS63_AUDIO_VENDOR_FT2_PILOT==0 ? 0x002au : 0x003bu))
        return AUDIO_E_UNSUPPORTED;
    *control=(uint8_t)(((format>>13)&3u)|(coding&12u));
    return *control==10u ? AUDIO_OK : AUDIO_E_DATA;
}
#endif
static audio_result prepare_tx_phy(void)
{
    path.phy_ready=0;
#ifdef WS63_AUDIO_VENDOR_FT2
    audio_result r=ft2_tx_control(&path.phy_control);
    if(r!=AUDIO_OK)return r;
#else
    uint32_t offset=(uint32_t)g_em_comm_sed_offset+196u*path.handle;
    if(!path.env || u16(path.env+40)!=path.handle || offset>g_em_size || g_em_size-offset<196u)
        return AUDIO_E_DATA;
    const volatile uint8_t *s=(const volatile uint8_t *)(EM_BASE+offset);
    if(path.env[60]!=2 || path.env[61]!=2 || path.env[62]!=4 || path.env[63]!=4 ||
       (u16(s+92)&0x6707u)!=0x6404u || (u16(s+168)&0x0c00u)!=0x0800u ||
       (u16(s+126)&0x003fu)!=0x003bu)return AUDIO_E_UNSUPPORTED;
    path.phy_control=(uint8_t)(((u16(s+92)>>13)&3u)|(u16(s+126)&12u));
    if(path.phy_control!=11u)return AUDIO_E_DATA;
#endif
    path.phy_ready=1;++path.stats.phy_checked;return AUDIO_OK;
}
void evt_task_gle_iob_fill_txpd(void *env,void *node)
{
    /* This original constructor still owns address/length/MIC/dataid. The
     * strong/weak alias is pinned by the overlay; no alternate producer.
     * Original prog_tx_node calls us BEFORE linking the node into its queue. */
    native_evt_task_gle_iob_fill_txpd(env,node);
    if(!path.active || path.env!=env)return;
    for(unsigned n=0;n<WS63_TX_CREDITS;n++) {
        slot *s=&path.slots[n];if(s->node!=node)continue;
        if(!path.phy_ready || s->state!=INFLIGHT) {
            ++path.stats.phy_faults;ws63_native_iob_fail(path.handle,path.generation,AUDIO_E_STATE);return;
        }
#ifdef WS63_AUDIO_VENDOR_FT2
        /* A void native constructor may still publish this ticket on fault.
         * Never patch an unexpected owner, native mode or changed SED. */
        const uint32_t off=(uint32_t)g_em_comm_txpd_desc_offset+28u*s->index;
        const uint32_t sed_off=(uint32_t)g_em_comm_sed_offset+196u*path.handle;
        if(u16((const volatile uint8_t *)node+4)!=s->index || off>g_em_size || g_em_size-off<28u ||
           (off<sed_off+196u && sed_off<off+28u)) {
            ++path.stats.phy_faults;ws63_native_iob_fail(path.handle,path.generation,AUDIO_E_DATA);return;
        }
        volatile uint8_t *pd=(volatile uint8_t *)(EM_BASE+off);
        const uint8_t before=pd[18];uint8_t control;
        path.stats.phy_before=before;
        if((before&0x3fu)!=2u || ft2_tx_control(&control)!=AUDIO_OK || control!=path.phy_control) {
            path.stats.phy_after=before;
            ++path.stats.phy_faults;ws63_native_iob_fail(path.handle,path.generation,AUDIO_E_DATA);return;
        }
        const uint8_t expected=(uint8_t)((before&0xf0u)|control);
        pd[18]=expected;
        path.stats.phy_after=pd[18];++path.stats.phy_applied;
        if(path.stats.phy_after!=expected) {
#else
        volatile uint8_t *pd=(volatile uint8_t *)(EM_BASE+g_em_comm_txpd_desc_offset+28u*s->index);
        path.stats.phy_before=pd[18];
        pd[18]=(uint8_t)((pd[18]&0xf0u)|path.phy_control);
        path.stats.phy_after=pd[18];++path.stats.phy_applied;
        if((pd[18]&15u)!=path.phy_control) {
#endif
            /* Construction has begun: retain resources and fault the owner.
             * This is not an admission rollback or a successful cancellation. */
            ++path.stats.phy_faults;ws63_native_iob_fail(path.handle,path.generation,AUDIO_E_DATA);
        }
        return;
    }
    /* A foreign node follows the unmodified original constructor. */
}
#endif
static void cancel_queued(void)
{
    for(unsigned n=0;n<WS63_TX_CREDITS;n++) if(path.slots[n].state==QUEUED) {
        slot *s=&path.slots[n];s->state=DONE;s->result.result=AUDIO_E_CANCELLED;
        s->result.returned_us=uapi_tcxo_get_us();++path.stats.cancelled;
    }
}
static void cancel_pending(void) { if(!live())cancel_queued(); }
static int empty(void)
{
    for(unsigned n=0;n<WS63_TX_CREDITS;n++)if(path.slots[n].state!=FREE)return 0;
    return 1;
}
audio_result ws63_native_tx_pause(uint16_t h,uint32_t gen)
{
    unsigned k=osal_irq_lock();audio_result r=access(h,gen);
    if(r==AUDIO_OK) {
        if(path.drain_held && path.drain_kind==WS63_TX_DRAIN_UPDATE)path.drain_stop=1;
        path.paused=1;cancel_queued();
    }
    osal_irq_restore(k);return r;
}
audio_result ws63_native_tx_quiescent(uint16_t h,uint32_t gen)
{
    unsigned k=osal_irq_lock();audio_result r=access(h,gen);
    if(r==AUDIO_OK)r=!path.paused?AUDIO_E_STATE:path.drain_held?AUDIO_E_BUSY:empty()?AUDIO_OK:AUDIO_E_BUSY;
    osal_irq_restore(k);return r;
}
audio_result ws63_native_tx_resume(uint16_t h,uint32_t gen)
{
    unsigned k=osal_irq_lock();audio_result r=access(h,gen);
    if(r==AUDIO_OK && path.drain_held)r=AUDIO_E_BUSY;
    if(r==AUDIO_OK && (!path.paused || !live()))r=AUDIO_E_STATE;
    if(r==AUDIO_OK && !empty())r=AUDIO_E_BUSY;
    if(r==AUDIO_OK && !security_ok(path.env,h,gen))r=AUDIO_E_SECURITY;
    if(r==AUDIO_OK)path.paused=0;
    osal_irq_restore(k);return r;
}
static int overlaps(const void *a,size_t an,const void *b,size_t bn)
{ uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;return x<=y?y-x<an:x-y<bn; }
static int drain_output(const void *p,size_t n)
{
    if(overlaps(p,n,&path,sizeof(path)) || (path.env && overlaps(p,n,path.env,368)) ||
       (path.lm && overlaps(p,n,path.lm,128)))return 0;
    for(unsigned i=0;i<WS63_TX_CREDITS;i++) {
        const slot *s=&path.slots[i];
        if((s->node && overlaps(p,n,s->node,32)) || (s->aux && overlaps(p,n,s->aux,32)) ||
           (s->buffer && overlaps(p,n,s->buffer,8)) ||
           (s->capacity && overlaps(p,n,(const void *)(EM_BASE+s->offset),s->capacity)))return 0;
    }
    return 1;
}
static audio_result drain_access(const ws63_native_tx_drain *t)
{
    if(osal_in_interrupt() || (path.active && path.owner!=osal_get_current_tid()))return AUDIO_E_CONTEXT;
    if(!t || !t->generation || !t->sequence || t->kind>WS63_TX_DRAIN_UPDATE)return AUDIO_E_ARGUMENT;
    if(!path.active || !path.drain_held || t->generation!=path.generation || t->handle!=path.handle ||
       t->sequence!=path.drain_sequence || t->kind!=path.drain_kind)return AUDIO_E_STALE;
    return AUDIO_OK;
}
static audio_result drain_quiet(void)
{
    if(!path.paused)return AUDIO_E_STATE;
    if(!empty())return AUDIO_E_BUSY;
    void *e=evt_task_comm_env_get(path.handle),*lm=lm_comm_get_desc_env(path.handle);
    if((e && e!=path.env) || (lm && lm!=path.lm))return AUDIO_E_STALE;
    if(!e && !lm)return AUDIO_OK;
    if(!e || !lm)return AUDIO_E_BUSY;
    return list_size(path.env+240) || list_size(path.env+252)?AUDIO_E_BUSY:AUDIO_OK;
}
audio_result ws63_native_tx_drain_begin(uint16_t h,uint32_t gen,unsigned kind,ws63_native_tx_drain *out)
{
    if(!out || kind>WS63_TX_DRAIN_UPDATE)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=access(h,gen);
    if(r==AUDIO_OK && !drain_output(out,sizeof(*out)))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK && path.drain_held) {
        if(path.stats.drain_collisions!=UINT32_MAX)++path.stats.drain_collisions;
        r=AUDIO_E_BUSY;
    }
    if(r==AUDIO_OK && (drain_serial==UINT32_MAX || path.stats.drains_started==UINT32_MAX))r=AUDIO_E_RESOURCE;
    if(r==AUDIO_OK && kind==WS63_TX_DRAIN_UPDATE) {
        if(path.paused || !live())r=AUDIO_E_STATE;
        else if(!security_ok(path.env,h,gen))r=AUDIO_E_SECURITY;
    }
    if(r==AUDIO_OK) {
        path.drain_sequence=++drain_serial;path.drain_held=1;path.drain_kind=(uint8_t)kind;path.drain_stop=0;
        path.paused=1;cancel_queued();++path.stats.drains_started;
        *out=(ws63_native_tx_drain){.generation=gen,.sequence=path.drain_sequence,.handle=h,.kind=(uint8_t)kind};
    }
    osal_irq_restore(k);return r;
}
audio_result ws63_native_tx_drain_quiescent(const ws63_native_tx_drain *token)
{
    unsigned k=osal_irq_lock();audio_result r=drain_access(token);
    if(r==AUDIO_OK)r=drain_quiet();
    osal_irq_restore(k);return r;
}
audio_result ws63_native_tx_drain_end(const ws63_native_tx_drain *token,int resume)
{
    if(resume!=0 && resume!=1)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=drain_access(token);
    if(r==AUDIO_OK && !empty())r=AUDIO_E_BUSY;
    if(r==AUDIO_OK && resume) {
        if(path.drain_kind!=WS63_TX_DRAIN_UPDATE || path.drain_stop || !live())r=AUDIO_E_STATE;
        else if(!security_ok(path.env,path.handle,path.generation))r=AUDIO_E_SECURITY;
        else r=drain_quiet();
    }
    if(r==AUDIO_OK) {
        path.paused=(uint8_t)!resume;path.drain_held=0;++path.stats.drains_ended;
    }
    osal_irq_restore(k);return r;
}
static void release_resources(void)
{
    /* Open failure or quiescent close only. Never called from native IRQ. */
    for(unsigned n=0;n<WS63_TX_CREDITS;n++) {
        slot *s=&path.slots[n];
        if(s->buffer) {
#if defined(WS63_AUDIO_PCM_TX_BLOCK_START) && defined(WS63_AUDIO_PCM_TX_ENVELOPE)
            uint16_t before=u16(s->buffer+4);
#endif
#if WS63_TX_STORAGE_ALIGNMENT==4u
            /* Only open rollback or fully retired close can reach here. The
             * allocator receives its original node layout, never a new block. */
            if(s->offset_changed)put16(s->buffer+4,s->original_offset);
#endif
#if defined(WS63_AUDIO_PCM_TX_BLOCK_START) && defined(WS63_AUDIO_PCM_TX_ENVELOPE)
            uint16_t restored=u16(s->buffer+4);
#endif
            em_free_gle_pri_tx_buff(s->buffer);
#if defined(WS63_AUDIO_PCM_TX_BLOCK_START) && defined(WS63_AUDIO_PCM_TX_ENVELOPE)
            ws63_pcm_envelope_buffer_freed(path.handle,path.generation,s->index,s->offset,s->original_offset,before,restored);
#endif
        }
        if(s->node) em_free_txpd(s->node);
    }
}
#ifdef WS63_AUDIO_PCM_TX_BLOCK_START
static int block_start_disjoint(void)
{
    uint32_t stride=g_em_gle_tx_buff_data_size,sed=(uint32_t)g_em_comm_sed_offset+196u*path.handle;
    if(g_em_size>65536u || sed>g_em_size || g_em_size-sed<196u)return 0;
    for(unsigned i=0;i<WS63_TX_CREDITS;i++) {
        const slot *s=&path.slots[i];uint32_t block=s->offset;
        if((block&3u) || (stride&3u) || block+WS63_TX_ALLOCATOR_HEADROOM!=s->original_offset ||
           s->capacity!=stride || block>g_em_size || g_em_size-block<stride ||
           (block<sed+196u && sed<block+stride))return 0;
        for(unsigned j=0;j<WS63_TX_CREDITS;j++) {
            uint32_t pd=(uint32_t)g_em_comm_txpd_desc_offset+28u*path.slots[j].index;
            if((block<pd+28u && pd<block+stride) || (pd<sed+196u && sed<pd+28u))return 0;
            if(i!=j && block<(uint32_t)path.slots[j].offset+stride && path.slots[j].offset<block+stride)return 0;
        }
    }
    return 1;
}
#endif
audio_result ws63_native_tx_open(uint16_t h,uint32_t gen,uint16_t maximum)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(!gen || !maximum || maximum>WS63_TX_DESCRIPTOR_LENGTH_MAX) return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();
    if(path.active || path.preparing) { osal_irq_restore(k);return AUDIO_E_BUSY; }
    if(!ws63_native_iob_tx_live(h,gen)) { osal_irq_restore(k);return AUDIO_E_STATE; }
    uint8_t *e=evt_task_comm_env_get(h),*lm=lm_comm_get_desc_env(h);
    if(!e || !lm || !security_ok(e,h,gen)) { osal_irq_restore(k);return AUDIO_E_SECURITY; }
    /* The formal binding still admits one new packet/group. This private
     * owner can reserve at most its two actual credits for a future batch;
     * no caller may expand it by changing NSE or a queue size alone. */
    if(e[351]!=1 || !e[353] || e[353]>WS63_TX_CREDITS ||
       u16(e+346)<e[353] || e[49]!=1) { osal_irq_restore(k);return AUDIO_E_UNSUPPORTED; }
    if(list_size(e+240) || list_size(e+252)) { osal_irq_restore(k);return AUDIO_E_BUSY; }
    /* Pinned ROM em_tx_buff_init(0x1381f8): node+4 is block+2;
     * data_size is the block stride, not payload capacity from that address.
     * Preserve this headroom; no cipher-address/alignment assumption here. */
    uint32_t required=(uint32_t)maximum+AUDIO_WS63_MIC_BYTES;
    uint16_t stride=g_em_gle_tx_buff_data_size;
    if(stride<WS63_TX_ALLOCATOR_HEADROOM || required>WS63_TX_DESCRIPTOR_LENGTH_MAX ||
#ifdef WS63_AUDIO_PCM_TX_BLOCK_START
       required>stride
#else
       required+WS63_TX_ALLOCATOR_HEADROOM>stride
#endif
       ) { osal_irq_restore(k);return AUDIO_E_UNSUPPORTED; }
    memset(&path,0,sizeof(path));path.preparing=1;path.env=e;path.lm=lm;
    path.handle=h;path.generation=gen;path.maximum=maximum;path.owner=osal_get_current_tid();
    path.new_packets=e[353];
    osal_irq_restore(k);audio_result r=AUDIO_OK;
    for(unsigned n=0;n<WS63_TX_CREDITS;n++) {
        slot *s=&path.slots[n];s->node=em_alloc_txpd(32);
        if(!s->node) { r=AUDIO_E_NO_CREDIT;break; }
        s->aux=pointer(s->node+12);s->index=u16(s->node+4);
        uint32_t pd=(uint32_t)g_em_comm_txpd_desc_offset+28u*s->index;
        if(!s->aux || pd>g_em_size || g_em_size-pd<28) { r=AUDIO_E_DATA;break; }
        s->buffer=em_alloc_gle_pri_tx_buff();
        if(!s->buffer) { r=AUDIO_E_NO_CREDIT;break; }
        s->offset=u16(s->buffer+4);
        s->capacity=(uint16_t)(stride-WS63_TX_ALLOCATOR_HEADROOM);
#ifndef WS63_AUDIO_PCM_TX_BLOCK_START
        if(s->offset>g_em_size || g_em_size-s->offset<required) { r=AUDIO_E_DATA;break; }
#endif
#if WS63_TX_STORAGE_ALIGNMENT==4u
        /* Validate the pinned allocator layout before changing owned node+4.
         * Default aligns forward; the explicit block-start experiment owns
         * the entire same block and supplies the SAME already encoded input. */
        uint32_t block=(uint32_t)g_em_gle_tx_buff_data_offset+(uint32_t)s->buffer[6]*stride;
        if((s->buffer[7]&7u)!=1 || block+WS63_TX_ALLOCATOR_HEADROOM!=s->offset ||
           block>g_em_size || g_em_size-block<stride) { r=AUDIO_E_DATA;break; }
#ifdef WS63_AUDIO_PCM_TX_BLOCK_START
        if((block&3u) || (stride&3u) || block>UINT16_MAX) { r=AUDIO_E_DATA;break; }
        s->original_offset=s->offset;s->offset=(uint16_t)block;
        s->capacity=stride;s->offset_changed=1;
#else
        uint16_t delta=(uint16_t)((4u-(s->offset&3u))&3u);
        if(required+delta>s->capacity || (uint32_t)s->offset+delta>UINT16_MAX) {
            r=AUDIO_E_UNSUPPORTED;break;
        }
        s->original_offset=s->offset;s->offset=(uint16_t)(s->offset+delta);
        s->capacity=(uint16_t)(s->capacity-delta);s->offset_changed=1;
#endif
        put16(s->buffer+4,s->offset);
#endif
    }
    k=osal_irq_lock();
#ifdef WS63_AUDIO_PCM_TX_BLOCK_START
    if(r==AUDIO_OK && !block_start_disjoint())r=AUDIO_E_DATA;
#endif
    if(r==AUDIO_OK && (!ws63_native_iob_tx_live(h,gen) || evt_task_comm_env_get(h)!=e || lm_comm_get_desc_env(h)!=lm)) r=AUDIO_E_STALE;
    if(r==AUDIO_OK && !security_ok(e,h,gen))r=AUDIO_E_SECURITY;
    if(r==AUDIO_OK && (e[351]!=1 || e[353]!=path.new_packets ||
       e[49]!=1 || u16(e+346)<path.new_packets))r=AUDIO_E_STALE;
    /* Both allocations ran outside the IRQ lock. The old producer may have
     * queued work since admission. Recheck both lists before publication
     * while the same live binding is still locked; leave foreign work alone. */
    if(r==AUDIO_OK && (list_size(e+240) || list_size(e+252)))r=AUDIO_E_BUSY;
#ifdef WS63_AUDIO_PCM_TX_PREFIX_MARKER
    if(r==AUDIO_OK)r=prefix_seed();
#endif
    if(r==AUDIO_OK) { path.active=1;path.preparing=0; }
    osal_irq_restore(k);
    if(r!=AUDIO_OK) { release_resources();k=osal_irq_lock();memset(&path,0,sizeof(path));osal_irq_restore(k); }
    return r;
}
audio_result ws63_native_tx_start_at(uint16_t h,uint32_t gen,uint64_t local_us)
{
    unsigned k=osal_irq_lock();audio_result r=access(h,gen);
    if(r==AUDIO_OK && !live())r=AUDIO_E_STATE;
    if(r==AUDIO_OK && (path.order || path.not_before))r=AUDIO_E_STATE;
    uint64_t now=uapi_tcxo_get_us();
    if(r==AUDIO_OK && (local_us<=now || local_us-now>100000u))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK)path.not_before=local_us;
    osal_irq_restore(k);return r;
}
audio_result ws63_native_tx_source_origin(uint16_t h,uint32_t gen,uint32_t period,uint64_t *origin,uint64_t *producer)
{
    if(!origin || !producer)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=access(h,gen);
    uint64_t now=uapi_tcxo_get_us(),due=0;
    if(r==AUDIO_OK && (!live() || path.paused))r=AUDIO_E_STATE;
    if(r==AUDIO_OK && (period!=10000 && period!=20000))r=AUDIO_E_UNSUPPORTED;
    if(r==AUDIO_OK && (u32(path.env+100)!=period/AUDIO_RADIO_TICK_US || u16(path.env+346)!=1))r=AUDIO_E_UNSUPPORTED;
    uint64_t phase=(uint64_t)period-ws63_pcm_source_lead_us(period);
    uint64_t maximum_age=(uint64_t)period+period/2u;
    if(r==AUDIO_OK && !path.have_producer)r=AUDIO_E_BUSY;
    if(r==AUDIO_OK && (path.producer_group_ticks!=u32(path.env+100) || path.producer_events!=1))r=AUDIO_E_STALE;
    if(r==AUDIO_OK && (!now || !path.producer_us || now<path.producer_us || path.producer_us>UINT64_MAX-period-phase))r=AUDIO_E_STALE;
    if(r==AUDIO_OK && now-path.producer_us>maximum_age)r=AUDIO_E_BUSY;
    if(r==AUDIO_OK) {
        due=path.producer_us+phase;
        if(due<=now || due-now<1000u)due+=period;
        if(due<=now || due-now<1000u)r=AUDIO_E_BUSY;
    }
    if(r==AUDIO_OK) { *origin=due;*producer=path.producer_us; }
    osal_irq_restore(k);return r;
}
static void reject_count(uint32_t *value)
{ if(*value!=UINT32_MAX)++*value;else path.stats.reject_saturated=1; }
/* Original ACB prog_copy_data writes EM_BASE+buffer_node[4] with memcpy_s
 * (capacity=count), then frees its source and publishes the node. Retain this
 * synchronous copy and our IRQ/slot ownership; no early unlock or DMA lease.
 * Independent owned-capacity/current-EM checks precede either copy backend. */
static inline audio_result ws63_tx_copy_bytes(uintptr_t destination,const uint8_t *data,uint16_t len)
{
    if(!len)return AUDIO_OK;
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
    return memcpy_s((void *)destination,len,data,len)==0?AUDIO_OK:AUDIO_E_DATA;
#else
    volatile uint8_t *dst=(volatile uint8_t *)destination;
    for(unsigned n=0;n<len;n++)dst[n]=data[n];
    return AUDIO_OK;
#endif
}
static __attribute__((noinline)) audio_result ws63_tx_copy_payload(slot *s,const uint8_t *data,uint16_t len)
{
    /* Input is caller-owned storage, never a borrow of Controller EM. Even
     * an owned destination/source overlap corrupts a forward copy, and another
     * EM block can still be referenced by the Controller. Reject before any
     * copy/publication; do not "fix" this by moving or adopting EM buffers. */
    if(overlaps(data,len,(const void *)EM_BASE,g_em_size))return AUDIO_E_ARGUMENT;
    if(len>s->capacity || s->offset>g_em_size || g_em_size-s->offset<len)return AUDIO_E_DATA;
    return ws63_tx_copy_bytes(EM_BASE+s->offset,data,len);
}
static __attribute__((noinline)) audio_result ws63_tx_copy_input(slot *s,const ws63_native_tx_input *p)
{
    if(p->prefix_length>sizeof(p->prefix) || p->prefix_length>p->length)return AUDIO_E_ARGUMENT;
    if(!p->prefix_length)return ws63_tx_copy_payload(s,p->data,p->length);
    uint16_t payload=(uint16_t)(p->length-p->prefix_length);
    if((payload && overlaps(p->data,payload,(const void *)EM_BASE,g_em_size)) ||
       p->length>s->capacity || s->offset>g_em_size || g_em_size-s->offset<p->length)return AUDIO_E_DATA;
    audio_result r=ws63_tx_copy_bytes(EM_BASE+s->offset,p->prefix,p->prefix_length);
    if(r==AUDIO_OK)r=ws63_tx_copy_bytes(EM_BASE+s->offset+p->prefix_length,p->data,payload);
    return r;
}
/* Explicit audit boundary, callable only from the owned submit with IRQ held. */
static __attribute__((noinline)) void ws63_tx_publish_queued(slot *s)
{
    __asm__ volatile ("" ::: "memory");
    s->state=QUEUED;
    __asm__ volatile ("" ::: "memory");
}
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
/* Three additional clocks in the isolated diagnostic only. Keep them explicit
 * for linked-call auditing; the three original acceptance clocks are reused.
 * Only start/finish mutate the scalar trace, with IRQ excluded and owner checked.
 * Native ISR never reads/writes it and no references escape to Controller. */
static __attribute__((noinline)) uint64_t ws63_tx_attempt_clock(void)
{ return uapi_tcxo_get_us(); }
static __attribute__((noinline)) uint32_t ws63_tx_attempt_start(uint16_t h,uint32_t g,uint32_t source,uint32_t ticket,uint64_t enter,uint64_t locked)
{
    if(path.attempt_serial==UINT32_MAX){path.attempt.valid=0;return 0;} /* no wrap/protocol effect */
    uint32_t serial=++path.attempt_serial;
    path.attempt=(ws63_native_tx_attempt){.generation=g,.source_generation=source,.ticket=ticket,
        .serial=serial,.enter_us=enter,.locked_us=locked,.handle=h};return serial;
}
static __attribute__((noinline)) void ws63_tx_attempt_finish(uint32_t serial,audio_result result)
{
    if(!serial || path.attempt.serial!=serial)return;
    path.attempt.unlock_us=uapi_tcxo_get_us();path.attempt.result=result;
    if(result==AUDIO_OK)path.attempt.flags|=8u;
    path.attempt.valid=1;
}
audio_result ws63_native_tx_attempt_read(uint16_t h,uint32_t g,uint32_t source,uint32_t ticket,ws63_native_tx_attempt *out)
{
    if(!out || !source || !ticket)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=access(h,g);
    if(r==AUDIO_OK && (!drain_output(out,sizeof(*out)) ||
       overlaps(out,sizeof(*out),(const void *)EM_BASE,g_em_size)))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK && !path.attempt.valid)r=AUDIO_E_BUSY;
    if(r==AUDIO_OK && (path.attempt.handle!=h || path.attempt.generation!=g ||
       path.attempt.source_generation!=source || path.attempt.ticket!=ticket))r=AUDIO_E_STALE;
    if(r==AUDIO_OK)*out=path.attempt;
    osal_irq_restore(k);return r;
}
#endif
typedef struct {
    ws63_native_tx_input input;
    uint64_t received_after_us;
    ws63_native_tx_window target;
#ifdef WS63_AUDIO_PCM_INPUT_SINGLE_LOCK
    /* Stack-only request, consumed under the SAME final native owner lock.
     * Neither borrowed metadata pointer enters a slot or survives return. */
    const ws63_native_tx_input *borrowed_input;
    const ws63_native_tx_pair_window *borrowed_window;
#endif
#if defined(WS63_AUDIO_PCM_TX_NATIVE_FRONTIER) && defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    uint64_t input_enter_us,input_exit_us;
#endif
} ws63_tx_composition;
#ifdef WS63_AUDIO_PCM_TX_CUTOFF_TRACE
/* Called only on the already rejected path. All clocks precede this call.
 * The owning attempt is still in progress, so valid is deliberately false. */
static __attribute__((noinline)) void tx_cutoff_before_copy(uint32_t serial,uint32_t source,uint32_t ticket,
    const ws63_tx_composition *c)
{
    const ws63_native_tx_attempt *a=&path.attempt;
    ws63_tx_cutoff_points *p=&path.cutoff;
    if(!serial || !source || !c || !c->target.bounded || serial!=a->serial || a->valid || a->flags!=1 ||
       path.generation!=a->generation || path.handle!=a->handle || a->source_generation!=source || a->ticket!=ticket ||
       !c->received_after_us || c->received_after_us>a->input_enter_us || a->input_enter_us>a->input_exit_us ||
       a->input_exit_us>a->enter_us || a->enter_us>a->locked_us || a->locked_us>a->eligible_us ||
       c->target.through_us>=a->eligible_us) {
        reject_count(&p->unknown);return;
    }
    uint64_t end=c->target.through_us;
    if(a->input_enter_us>end)reject_count(&p->input_enter);
    else if(a->input_exit_us>end)reject_count(&p->input_exit);
    else if(a->enter_us>end)reject_count(&p->native_enter);
    else if(a->locked_us>end)reject_count(&p->locked);
    else reject_count(&p->eligible);
}
audio_result ws63_native_tx_cutoff_get(uint16_t h,uint32_t g,ws63_tx_cutoff_snapshot *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=access(h,g);
    if(r==AUDIO_OK && (!drain_output(out,sizeof(*out)) ||
       overlaps(out,sizeof(*out),(const void *)EM_BASE,g_em_size)))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK && (!path.paused || !empty()))r=AUDIO_E_BUSY;
    if(r==AUDIO_OK) {
        out->points=path.cutoff;
        out->receipt=path.stats.reject_window_receipt;
        out->before_copy=path.stats.reject_window_before_copy;
        out->after_copy=path.stats.reject_window_after_copy;
        out->publication=path.stats.reject_window_publication;
        out->saturated=path.stats.reject_saturated;
    }
    osal_irq_restore(k);return r;
}
#endif
/* One validation implementation for the original two-lock path and the
 * selected same-owner transaction. Caller holds the native metadata lock. */
static __attribute__((noinline)) audio_result ws63_tx_input_freeze(ws63_tx_composition *c,
    const ws63_native_tx_input *input,const ws63_native_tx_pair_window *window,uint64_t generated,uint64_t deadline)
{
    if(!drain_output(input,sizeof(*input)) || overlaps(input,sizeof(*input),(const void *)EM_BASE,g_em_size) ||
       (window && (!drain_output(window,sizeof(*window)) || overlaps(window,sizeof(*window),(const void *)EM_BASE,g_em_size))))
        return AUDIO_E_ARGUMENT;
    c->input=*input;c->received_after_us=0;
    const ws63_native_tx_input *f=&c->input;
    uint16_t payload=f->prefix_length<=f->length?(uint16_t)(f->length-f->prefix_length):0;
    if(f->prefix_length>sizeof(f->prefix) || f->prefix_length>f->length ||
       (payload && (!f->data || payload>UINTPTR_MAX-(uintptr_t)f->data ||
        !drain_output(f->data,payload) || overlaps(f->data,payload,(const void *)EM_BASE,g_em_size))))return AUDIO_E_ARGUMENT;
    if(!window)return AUDIO_OK;
    /* All borrowed metadata stays under this lock. The start of the receipt
     * is needed only here; the publisher needs its end and the exact target. */
    const uint64_t received_before=window->received_before_us,received_after=window->received_after_us;
    const ws63_native_tx_window *w=&window->target;
    if(w->bounded!=1 || !received_before || w->counter>=(UINT64_C(1)<<39)-1u ||
       w->after_us>=w->through_us || w->through_us>deadline ||
       received_after<received_before || generated>received_before)return AUDIO_E_ARGUMENT;
    if(received_before<=w->after_us)return AUDIO_E_BUSY;
    if(received_after>w->through_us) {
        reject_count(&path.stats.reject_window_receipt);return AUDIO_E_TIMEOUT;
    }
    c->target.counter=w->counter;c->target.after_us=w->after_us;
    c->target.through_us=w->through_us;c->target.bounded=1;
    c->received_after_us=received_after;
    return AUDIO_OK;
}
static __attribute__((noinline)) audio_result ws63_tx_submit_owned(uint16_t h,uint32_t gen,uint32_t ticket,const uint8_t *data,uint16_t len,
    uint32_t source_generation,uint64_t generated,uint64_t deadline,const ws63_native_tx_window *window,
    ws63_tx_composition *composition)
{
    int targeted=window!=NULL;uint64_t target=window?window->counter:0;
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
    uint64_t entered=ws63_tx_attempt_clock();uint32_t attempt=0;
#endif
    unsigned k=osal_irq_lock();
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
    uint64_t locked=ws63_tx_attempt_clock();
#endif
    audio_result r=access(h,gen);slot *s=NULL;
#ifdef WS63_AUDIO_PCM_INPUT_SINGLE_LOCK
    if(composition) {
        if(r==AUDIO_OK)r=ws63_tx_input_freeze(composition,composition->borrowed_input,composition->borrowed_window,generated,deadline);
        /* Same pre-native rejection as the historical metadata wrapper: no
         * attempt/order/slot/credit was published. Do not read an unfrozen row. */
        if(r!=AUDIO_OK){osal_irq_restore(k);return r;}
        ticket=composition->input.ticket;data=composition->input.data;len=composition->input.length;
        window=composition->borrowed_window?&composition->target:NULL;
        targeted=window!=NULL;target=window?window->counter:0;
#if defined(WS63_AUDIO_PCM_TX_NATIVE_FRONTIER) && defined(WS63_AUDIO_PCM_BODY_PERIODIC)
        composition->input_exit_us=ws63_tx_attempt_clock();
#endif
    }
#endif
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
    if(r==AUDIO_OK) {
        attempt=ws63_tx_attempt_start(h,gen,source_generation,ticket,entered,locked);
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
        if(attempt && composition) {
            path.attempt.input_enter_us=composition->input_enter_us;
            path.attempt.input_exit_us=composition->input_exit_us;
        }
#endif
    }
#endif
    if(r==AUDIO_OK && (!ticket || (!data && (!composition || composition->input.prefix_length!=len)) ||
       !len || len>path.maximum))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK && !live()) r=AUDIO_E_STATE;
    if(r==AUDIO_OK && path.paused)r=AUDIO_E_STATE;
    if(r==AUDIO_OK && !security_ok(path.env,h,gen)) r=AUDIO_E_SECURITY;
    if(r==AUDIO_OK && source_generation && generated>=deadline)r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK && path.scheduling && path.scheduling!=(targeted?2:1))r=AUDIO_E_STATE;
    if(r==AUDIO_OK && targeted && (path.new_packets!=1 || !source_generation))r=AUDIO_E_UNSUPPORTED;
    if(r==AUDIO_OK && composition && (path.env[351]!=1 || path.env[353]!=1 ||
       path.env[49]!=1 || u16(path.env+346)<1))r=AUDIO_E_STALE;
    /* Descriptor base=wire+1 must also stay below39bits. Do not authorize the
     * last counter simply because the requested wire value itself still fits. */
    if(r==AUDIO_OK && targeted && target>=(UINT64_C(1)<<39)-1u)r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK && window && (window->bounded>1 || (window->bounded &&
       (window->after_us>=window->through_us || window->through_us>deadline))))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK && targeted && path.have_counter && target<path.wire_base+path.counter_used)r=AUDIO_E_STALE;
    uint64_t copy_begin=0;
    if(r==AUDIO_OK) {
        copy_begin=uapi_tcxo_get_us();
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
        if(attempt){path.attempt.eligible_us=copy_begin;path.attempt.flags|=1u;}
#endif
        if(source_generation && !copy_begin){reject_count(&path.stats.reject_clock);r=AUDIO_E_DATA;}
        else if(source_generation && generated>copy_begin)r=AUDIO_E_ARGUMENT;
        else if(composition && composition->received_after_us>copy_begin)r=AUDIO_E_ARGUMENT;
        else if(deadline<=copy_begin || deadline<=path.not_before) {
            reject_count(&path.stats.reject_expired_before_copy);r=AUDIO_E_TIMEOUT;
        }
        /* No reason to touch a private EM block when this exact collection
         * window is already ineligible. Keep the later checks: copying and
         * publication can still cross either bound. Never retarget here. */
        if(r==AUDIO_OK && window && window->bounded) {
            if(copy_begin<=window->after_us)r=AUDIO_E_BUSY;
            else if(copy_begin>window->through_us) {
                reject_count(&path.stats.reject_window_before_copy);r=AUDIO_E_TIMEOUT;
#ifdef WS63_AUDIO_PCM_TX_CUTOFF_TRACE
                tx_cutoff_before_copy(attempt,source_generation,ticket,composition);
#endif
            }
        }
    }
    if(r==AUDIO_OK && path.order==UINT64_MAX) r=AUDIO_E_RESOURCE;
    if(r==AUDIO_OK) {
        for(unsigned n=0;n<WS63_TX_CREDITS;n++) {
            if(path.slots[n].state && path.slots[n].result.ticket==ticket) r=AUDIO_E_BUSY;
            if(targeted && path.slots[n].state && path.slots[n].result.targeted &&
               path.slots[n].result.target_wire_counter==target)r=AUDIO_E_BUSY;
            if(!path.slots[n].state && !s) s=&path.slots[n];
        }
        if(r==AUDIO_OK && !s) r=AUDIO_E_NO_CREDIT;
    }
    if(r==AUDIO_OK) {
        r=composition?ws63_tx_copy_input(s,&composition->input):ws63_tx_copy_payload(s,data,len);
        if(r!=AUDIO_OK) {
            reject_count(&path.stats.reject_copy);
            if(targeted)reject_count(&path.stats.target_rejected);
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
            ws63_tx_attempt_finish(attempt,r);
#endif
            osal_irq_restore(k);return r; /* FREE; partial bytes never published */
        }
        uint64_t before=uapi_tcxo_get_us();
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
        if(attempt){path.attempt.copied_us=before;path.attempt.flags|=2u;}
#endif
        if(before<copy_begin || (source_generation && !before)) {
            reject_count(&path.stats.reject_clock);r=AUDIO_E_DATA;
        } else if(before>=deadline) {
            reject_count(&path.stats.reject_expired_after_copy);r=AUDIO_E_TIMEOUT;
        }
        if(r==AUDIO_OK && window && window->bounded) {
            if(before<=window->after_us)r=AUDIO_E_BUSY;
            else if(before>window->through_us) {
                reject_count(&path.stats.reject_window_after_copy);r=AUDIO_E_TIMEOUT;
            }
        }
        if(r==AUDIO_OK && composition) {
            if(!live())r=AUDIO_E_STALE;
            else if(!security_ok(path.env,h,gen))r=AUDIO_E_SECURITY;
            else if(path.env[351]!=1 || path.env[353]!=1 || path.env[49]!=1 || u16(path.env+346)<1)r=AUDIO_E_STALE;
        }
        if(r!=AUDIO_OK){
            if(targeted)reject_count(&path.stats.target_rejected);
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
            ws63_tx_attempt_finish(attempt,r);
#endif
            osal_irq_restore(k);return r; /* slot is still FREE */
        }
        s->result=(ws63_native_tx_result){.generation=gen,.ticket=ticket,.length=len};
        s->result.source_generation=source_generation;s->result.generated_us=generated;
        s->result.deadline_us=deadline;
        s->result.targeted=(uint8_t)targeted;s->result.target_wire_counter=target;
        if(window && window->bounded) {
            s->result.collection_valid=1;s->result.collect_after_us=window->after_us;
            s->result.collect_through_us=window->through_us;
        }
        s->result.generated_valid=(uint8_t)(source_generation!=0);
        s->result.copy_begin_us=copy_begin;s->result.submitted_us=before;
        s->deadline=deadline;s->order=path.order+1u;
        ws63_tx_publish_queued(s);
        uint64_t after=uapi_tcxo_get_us();
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
        if(attempt){path.attempt.published_us=after;path.attempt.flags|=4u;}
#endif
        if(after<before || (source_generation && !after)) {
            reject_count(&path.stats.reject_clock);r=AUDIO_E_DATA;
        } else if(after>=deadline) {
            reject_count(&path.stats.reject_expired_after_copy);r=AUDIO_E_TIMEOUT;
        }
        if(r==AUDIO_OK && window && window->bounded && after>window->through_us) {
            reject_count(&path.stats.reject_window_publication);r=AUDIO_E_TIMEOUT;
        }
        if(r!=AUDIO_OK) {
            /* IRQ remains excluded on this single-core owner. No native
             * producer has observed this tentative QUEUED node or references
             * its EM/descriptor. Abort before unlock without minting order,
             * accepted count, completion or credit debt. Never an INFLIGHT
             * rollback, buffer release or forced Controller cleanup. */
            s->state=FREE;s->result.accepted_valid=0;
        } else {
            s->result.accepted_us=after;
            s->result.accepted_valid=(uint8_t)(copy_begin && before && after);
            path.scheduling=(uint8_t)(targeted?2:1);
#ifdef WS63_AUDIO_VENDOR_RECEIPT
            s->rf_ramp=(uint8_t)(h==1 && gen==1 && source_generation==1 && len==320 &&
                !(s->offset&3u) && s->capacity>=324 &&
                ws63_rf_ramp((const volatile uint8_t *)(EM_BASE+s->offset),ticket));
#endif
            ++path.order;++path.stats.submitted;
        }
    }
    if(r!=AUDIO_OK && targeted)reject_count(&path.stats.target_rejected);
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
    ws63_tx_attempt_finish(attempt,r);
#endif
    osal_irq_restore(k);return r;
}
audio_result ws63_native_tx_submit(uint16_t h,uint32_t gen,uint32_t ticket,const uint8_t *p,uint16_t n,uint64_t deadline)
{ return ws63_tx_submit_owned(h,gen,ticket,p,n,0,0,deadline,NULL,NULL); }
audio_result ws63_native_tx_submit_origin(uint16_t h,uint32_t gen,uint32_t ticket,const uint8_t *p,uint16_t n,
    uint32_t source_generation,uint64_t generated,uint64_t deadline)
{
    if(!source_generation)return AUDIO_E_ARGUMENT;
    return ws63_tx_submit_owned(h,gen,ticket,p,n,source_generation,generated,deadline,NULL,NULL);
}
/* Owner lock held. Validate the second SDU and its relation to the first
 * before borrowing either window. The existing pair checks below still
 * validate the first, including the common 39-bit counter span. */
static audio_result dual_timing(const ws63_native_tx_sdu_timing *t,const ws63_native_tx_input *input)
{
    _Static_assert(WS63_TX_CREDITS==2,"dual SDU uses exactly the existing pair");
    const size_t size=sizeof(*t)*WS63_TX_CREDITS;
    if(size>UINTPTR_MAX-(uintptr_t)t || !drain_output(t,size) ||
       overlaps(t,size,(const void *)EM_BASE,g_em_size) ||
       overlaps(t,size,input,sizeof(*input)*WS63_TX_CREDITS))return AUDIO_E_ARGUMENT;
    const ws63_native_tx_pair_window *a=&t[0].window,*b=&t[1].window;
    if(!t[0].generated_us || t[0].generated_us>=t[1].generated_us ||
       t[0].generated_us>=t[0].deadline_us || t[1].generated_us>=t[1].deadline_us ||
       b->target.bounded!=1 || b->target.counter!=a->target.counter+1u ||
       b->target.through_us!=a->target.through_us || b->target.after_us<a->target.after_us ||
       b->target.after_us>=b->target.through_us || b->target.through_us>t[1].deadline_us ||
       b->received_before_us<t[1].generated_us || b->received_before_us<a->received_after_us ||
       b->received_after_us<b->received_before_us)return AUDIO_E_ARGUMENT;
    if(b->received_before_us<=b->target.after_us)return AUDIO_E_BUSY;
    return b->received_after_us>b->target.through_us?AUDIO_E_TIMEOUT:AUDIO_OK;
}
static __attribute__((noinline)) audio_result ws63_tx_submit_pair_owned(uint16_t h,uint32_t gen,
    const ws63_native_tx_input input[WS63_TX_CREDITS],uint32_t source,uint64_t generated,uint64_t deadline,
    const ws63_native_tx_pair_window *window,const ws63_native_tx_sdu_timing *dual)
{
    if(!input || !source || (!dual && generated>=deadline) ||
       sizeof(*input)*WS63_TX_CREDITS>UINTPTR_MAX-(uintptr_t)input)return AUDIO_E_ARGUMENT;
    const uint8_t scheduling=(uint8_t)(dual?5:(window?4:3));
    unsigned k=osal_irq_lock();audio_result r=access(h,gen);
    if(r==AUDIO_OK && (!live() || path.paused))r=AUDIO_E_STATE;
    if(r==AUDIO_OK && path.new_packets!=WS63_TX_CREDITS)r=AUDIO_E_UNSUPPORTED;
    if(r==AUDIO_OK && path.scheduling && path.scheduling!=scheduling)r=AUDIO_E_STATE;
    if(r==AUDIO_OK && !security_ok(path.env,h,gen))r=AUDIO_E_SECURITY;
    if(r==AUDIO_OK && (path.env[351]!=1 || path.env[353]!=WS63_TX_CREDITS ||
       path.env[49]!=1 || u16(path.env+346)<WS63_TX_CREDITS))r=AUDIO_E_STALE;
    if(r==AUDIO_OK && (!drain_output(input,sizeof(*input)*WS63_TX_CREDITS) ||
       overlaps(input,sizeof(*input)*WS63_TX_CREDITS,(const void *)EM_BASE,g_em_size)))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK && dual) {
        r=dual_timing(dual,input);
        if(r==AUDIO_OK) {
            /* The common copy/publication must meet BOTH deadlines. Keep
             * the separate originals below for producer expiry and take. */
            generated=dual[0].generated_us;
            deadline=dual[0].deadline_us<dual[1].deadline_us?dual[0].deadline_us:dual[1].deadline_us;
            window=&dual[0].window;
        }
    }
    if(r==AUDIO_OK && window && (sizeof(*window)>UINTPTR_MAX-(uintptr_t)window ||
       !drain_output(window,sizeof(*window)) || overlaps(window,sizeof(*window),(const void *)EM_BASE,g_em_size)))
        r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK && window) {
        const ws63_native_tx_window *w=&window->target;
        if(w->bounded!=1 || (w->counter&1u) || w->counter>(UINT64_C(1)<<39)-4u ||
           w->after_us>=w->through_us || w->through_us>deadline ||
           !window->received_before_us || window->received_after_us<window->received_before_us ||
           generated>window->received_before_us)r=AUDIO_E_ARGUMENT;
        else if(path.have_counter && w->counter<path.wire_base+path.counter_used)r=AUDIO_E_STALE;
        else if(window->received_before_us<=w->after_us)r=AUDIO_E_BUSY;
        else if(window->received_after_us>w->through_us)r=AUDIO_E_TIMEOUT;
    }
    if(r==AUDIO_OK && (path.order>UINT64_MAX-WS63_TX_CREDITS ||
       path.stats.submitted>UINT32_MAX-WS63_TX_CREDITS))r=AUDIO_E_RESOURCE;
    for(unsigned n=0;r==AUDIO_OK && n<WS63_TX_CREDITS;n++) {
        const ws63_native_tx_input *p=&input[n];const slot *s=&path.slots[n];
        uint16_t payload=p->prefix_length<=p->length?(uint16_t)(p->length-p->prefix_length):0;
        if(!p->ticket || !p->length || p->length>path.maximum || p->prefix_length>sizeof(p->prefix) ||
           p->prefix_length>p->length || (payload && (!p->data || payload>UINTPTR_MAX-(uintptr_t)p->data ||
           !drain_output(p->data,payload) || overlaps(p->data,payload,(const void *)EM_BASE,g_em_size))))
            r=AUDIO_E_ARGUMENT;
        else if(s->state!=FREE)r=AUDIO_E_NO_CREDIT;
        else if(p->length>s->capacity || s->offset>g_em_size || p->length>g_em_size-s->offset)r=AUDIO_E_DATA;
    }
    if(r==AUDIO_OK && input[0].ticket==input[1].ticket)r=AUDIO_E_ARGUMENT;
    uint64_t began=0,copied[WS63_TX_CREDITS]={0},accepted=0;
    if(r==AUDIO_OK) {
        began=uapi_tcxo_get_us();
        if(!began){reject_count(&path.stats.reject_clock);r=AUDIO_E_DATA;}
        else if(generated>began)r=AUDIO_E_ARGUMENT;
        else if(deadline<=began || deadline<=path.not_before) {
            reject_count(&path.stats.reject_expired_before_copy);r=AUDIO_E_TIMEOUT;
        }
        if(r==AUDIO_OK && window && (dual?dual[1].window.received_after_us:window->received_after_us)>began)
            r=AUDIO_E_ARGUMENT;
        if(r==AUDIO_OK && window && began>window->target.through_us)r=AUDIO_E_TIMEOUT;
    }
    for(unsigned n=0;r==AUDIO_OK && n<WS63_TX_CREDITS;n++) {
        r=ws63_tx_copy_input(&path.slots[n],&input[n]);
        if(r!=AUDIO_OK){reject_count(&path.stats.reject_copy);break;}
        copied[n]=uapi_tcxo_get_us();
        if(!copied[n] || copied[n]<(n?copied[n-1u]:began)) {
            reject_count(&path.stats.reject_clock);r=AUDIO_E_DATA;
        } else if(copied[n]>=deadline) {
            reject_count(&path.stats.reject_expired_after_copy);r=AUDIO_E_TIMEOUT;
        }
        if(r==AUDIO_OK && window && copied[n]>window->target.through_us)r=AUDIO_E_TIMEOUT;
    }
    if(r==AUDIO_OK && !live())r=AUDIO_E_STALE;
    if(r==AUDIO_OK && !security_ok(path.env,h,gen))r=AUDIO_E_SECURITY;
    if(r==AUDIO_OK && (path.env[351]!=1 || path.env[353]!=WS63_TX_CREDITS ||
       path.env[49]!=1 || u16(path.env+346)<WS63_TX_CREDITS))r=AUDIO_E_STALE;
    if(r==AUDIO_OK) {
        for(unsigned n=0;n<WS63_TX_CREDITS;n++) {
            slot *s=&path.slots[n];
            s->result=(ws63_native_tx_result){.generation=gen,.ticket=input[n].ticket,.length=input[n].length,
                .source_generation=source,.generated_us=dual?dual[n].generated_us:generated,.generated_valid=1,
                .deadline_us=dual?dual[n].deadline_us:deadline,
                .copy_begin_us=n?copied[n-1u]:began,.submitted_us=copied[n]};
            if(window) {
                s->result.targeted=s->result.collection_valid=1;
                s->result.target_wire_counter=window->target.counter+n;
                s->result.collect_after_us=dual?dual[n].window.target.after_us:window->target.after_us;
                s->result.collect_through_us=window->target.through_us;
            }
            s->deadline=s->result.deadline_us;s->order=path.order+n+1u;ws63_tx_publish_queued(s);
        }
        accepted=uapi_tcxo_get_us();
        if(!accepted || accepted<copied[WS63_TX_CREDITS-1u]) {
            reject_count(&path.stats.reject_clock);r=AUDIO_E_DATA;
        } else if(accepted>=deadline) {
            reject_count(&path.stats.reject_expired_after_copy);r=AUDIO_E_TIMEOUT;
        }
        if(r==AUDIO_OK && window && accepted>window->target.through_us)r=AUDIO_E_TIMEOUT;
        if(r!=AUDIO_OK) {
            /* Both tentative publications are still invisible to the native
             * producer under this single IRQ exclusion. No INFLIGHT rollback. */
            for(unsigned n=0;n<WS63_TX_CREDITS;n++)path.slots[n].state=FREE;
        } else {
            for(unsigned n=0;n<WS63_TX_CREDITS;n++) {
                path.slots[n].result.accepted_us=accepted;path.slots[n].result.accepted_valid=1;
            }
            path.order+=WS63_TX_CREDITS;path.stats.submitted+=WS63_TX_CREDITS;path.scheduling=scheduling;
        }
    }
    osal_irq_restore(k);return r;
}
audio_result ws63_native_tx_submit_pair(uint16_t h,uint32_t gen,
    const ws63_native_tx_input input[WS63_TX_CREDITS],uint32_t source,uint64_t generated,uint64_t deadline)
{ return ws63_tx_submit_pair_owned(h,gen,input,source,generated,deadline,NULL,NULL); }
audio_result ws63_native_tx_submit_pair_window(uint16_t h,uint32_t gen,
    const ws63_native_tx_input input[WS63_TX_CREDITS],uint32_t source,uint64_t generated,uint64_t deadline,
    const ws63_native_tx_pair_window *window)
{
    if(!window)return AUDIO_E_ARGUMENT;
    return ws63_tx_submit_pair_owned(h,gen,input,source,generated,deadline,window,NULL);
}
audio_result ws63_native_tx_submit_dual_window(uint16_t h,uint32_t gen,
    const ws63_native_tx_input input[WS63_TX_CREDITS],uint32_t source,
    const ws63_native_tx_sdu_timing timing[WS63_TX_CREDITS])
{
#if defined(WS63_AUDIO_PCM_SECURE) && defined(WS63_AUDIO_PCM_PSK4M) && defined(WS63_AUDIO_PCM_1440_POOL)
    if(!timing)return AUDIO_E_ARGUMENT;
    return ws63_tx_submit_pair_owned(h,gen,input,source,0,0,NULL,timing);
#else
    (void)h;(void)gen;(void)input;(void)source;(void)timing;
    return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result ws63_native_tx_submit_group(uint16_t h,uint32_t gen,uint32_t ticket,const uint8_t *p,uint16_t n,
    uint32_t source_generation,uint64_t generated,uint64_t deadline,uint64_t target)
{
    const ws63_native_tx_window window={.counter=target};
    return ws63_tx_submit_owned(h,gen,ticket,p,n,source_generation,generated,deadline,&window,NULL);
}
audio_result ws63_native_tx_submit_window(uint16_t h,uint32_t gen,uint32_t ticket,const uint8_t *p,uint16_t n,
    uint32_t source_generation,uint64_t generated,uint64_t deadline,const ws63_native_tx_window *window)
{
    if(!window || window->bounded!=1)return AUDIO_E_ARGUMENT;
    return ws63_tx_submit_owned(h,gen,ticket,p,n,source_generation,generated,deadline,window,NULL);
}
static audio_result submit_input(uint16_t h,uint32_t gen,const ws63_native_tx_input *input,
    uint32_t source,uint64_t generated,uint64_t deadline,const ws63_native_tx_pair_window *window)
{
    if(!input || !source || sizeof(*input)>UINTPTR_MAX-(uintptr_t)input ||
       (window && sizeof(*window)>UINTPTR_MAX-(uintptr_t)window))return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_PCM_INPUT_SINGLE_LOCK
    ws63_tx_composition composition={.borrowed_input=input,.borrowed_window=window};
#if defined(WS63_AUDIO_PCM_TX_NATIVE_FRONTIER) && defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    composition.input_enter_us=ws63_tx_attempt_clock();
#endif
    return ws63_tx_submit_owned(h,gen,0,NULL,0,source,generated,deadline,NULL,&composition);
#else
    ws63_tx_composition composition;
#if defined(WS63_AUDIO_PCM_TX_NATIVE_FRONTIER) && defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    uint64_t input_enter=ws63_tx_attempt_clock();
#endif
    unsigned key=osal_irq_lock();audio_result r=access(h,gen);
    if(r==AUDIO_OK)r=ws63_tx_input_freeze(&composition,input,window,generated,deadline);
    osal_irq_restore(key);
#if defined(WS63_AUDIO_PCM_TX_NATIVE_FRONTIER) && defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    composition.input_enter_us=input_enter;composition.input_exit_us=ws63_tx_attempt_clock();
#endif
    /* No native/EM reference has been published. Release the metadata lock
     * before entering the SAME submit primitive, whose fresh access/live/
     * security/profile/counter/resource/time checks close this handoff.
     * Existing frontier entry stays outside its IRQ exclusion. The caller's
     * data remains borrowed immutable until this synchronous copy returns. */
    if(r!=AUDIO_OK)return r;
    return ws63_tx_submit_owned(h,gen,composition.input.ticket,composition.input.data,composition.input.length,
        source,generated,deadline,window?&composition.target:NULL,&composition);
#endif
}
audio_result ws63_native_tx_submit_input_window(uint16_t h,uint32_t gen,const ws63_native_tx_input *input,
    uint32_t source,uint64_t generated,uint64_t deadline,const ws63_native_tx_pair_window *window)
{
    if(!window)return AUDIO_E_ARGUMENT;
    return submit_input(h,gen,input,source,generated,deadline,window);
}
audio_result ws63_native_tx_submit_input_origin(uint16_t h,uint32_t gen,const ws63_native_tx_input *input,
    uint32_t source,uint64_t generated,uint64_t deadline)
{ return submit_input(h,gen,input,source,generated,deadline,NULL); }
/* The legacy caller admits only BN1; the explicit producer view admits BN2
 * without silently relabelling its WIRE PDU base as a GROUP ordinal. */
static audio_result producer_read(uint16_t h,uint32_t gen,unsigned maximum,
    ws63_native_tx_producer_reference *out)
{
    audio_result r=access(h,gen);
    if(r==AUDIO_OK && (!live() || path.paused))r=AUDIO_E_STATE;
    if(r==AUDIO_OK && (!path.have_producer || path.producer_events!=path.new_packets ||
       !path.new_packets || path.new_packets>maximum))r=AUDIO_E_BUSY;
    if(r==AUDIO_OK && (!path.producer_group_ticks || path.producer_group_ticks>65535u))r=AUDIO_E_DATA;
    uint64_t now=uapi_tcxo_get_us();
    if(r==AUDIO_OK && (!now || now<path.producer_us ||
       now-path.producer_us>(uint64_t)path.producer_group_ticks*125u*3u/2u))r=AUDIO_E_STALE;
    if(r==AUDIO_OK && (u32(path.env+100)!=path.producer_group_ticks || path.env[353]!=path.new_packets ||
       u16(path.env+346)!=path.new_packets || path.env[351]!=1 || path.env[49]!=1))r=AUDIO_E_STALE;
    if(r==AUDIO_OK) {
        uint64_t counter=evt_task_gle_iob_get_base(h,0);
        if(counter>=(UINT64_C(1)<<39)-1u || (path.new_packets==2 && (counter&1u)))r=AUDIO_E_DATA;
        else *out=(ws63_native_tx_producer_reference){.first_wire_pdu=counter,.producer_us=path.producer_us,
            .observed_us=now,.generation=gen,.group_ticks=path.producer_group_ticks,.handle=h,.new_pdus=path.new_packets};
    }
    return r;
}
audio_result ws63_native_tx_current_group(uint16_t h,uint32_t gen,ws63_native_tx_group_reference *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();ws63_native_tx_producer_reference value;
    audio_result r=producer_read(h,gen,1,&value);
    if(r==AUDIO_OK)*out=(ws63_native_tx_group_reference){value.first_wire_pdu,value.producer_us,value.group_ticks};
    osal_irq_restore(k);return r;
}
audio_result ws63_native_tx_producer(uint16_t h,uint32_t gen,ws63_native_tx_producer_reference *out)
{
    if(!out || sizeof(*out)>UINTPTR_MAX-(uintptr_t)out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=access(h,gen);
    if(r==AUDIO_OK && (!drain_output(out,sizeof(*out)) ||
       overlaps(out,sizeof(*out),(const void *)EM_BASE,g_em_size)))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK)r=producer_read(h,gen,WS63_TX_CREDITS,out);
    osal_irq_restore(k);return r;
}
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) || (defined(WS63_AUDIO_NATIVE_TEST) && !defined(WS63_TX_PREFIX_STUB_TEST))
/* Inspect at most the two owned entries. Before following any next pointer,
 * match it to an actual INFLIGHT allocation; unknown memory is never read. */
static audio_result prefix_native_list(uint8_t inflight)
{
    if(list_size(path.env+240))return AUDIO_E_STATE;
    uint32_t count=list_size(path.env+252);
    if(count>WS63_TX_CREDITS || count!=inflight)return AUDIO_E_DATA;
    void *node=list_head(path.env+252);uint8_t seen=0;
    for(unsigned n=0;n<count;n++) {
        unsigned i=0;
        for(;i<WS63_TX_CREDITS;i++)if(path.slots[i].node==node && path.slots[i].state==INFLIGHT)break;
        if(i==WS63_TX_CREDITS || (seen&(1u<<i)))return AUDIO_E_DATA;
        seen=(uint8_t)(seen|(1u<<i));
#ifdef WS63_AUDIO_NATIVE_TEST
        /* RV32 node.next occupies4B; host pointers are8B and would alias its
         * index at+4. The test supplies only this link access, not ownership. */
        node=ws63_native_tx_test_list_next(node);
#else
        node=pointer((const uint8_t *)node);
#endif
    }
    return node?AUDIO_E_DATA:AUDIO_OK;
}
audio_result ws63_native_tx_prefix_read(uint16_t h,uint32_t gen,uint32_t source,
    uint64_t through,ws63_native_tx_prefix *out)
{
    if(!out || !source || through>=(UINT64_C(1)<<39)-1u)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=access(h,gen);
    if(r==AUDIO_OK && !drain_output(out,sizeof(*out)))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK && (!live() || path.paused))r=AUDIO_E_STATE;
    if(r==AUDIO_OK && path.drain_held)r=AUDIO_E_BUSY;
    if(r==AUDIO_OK && !security_ok(path.env,h,gen))r=AUDIO_E_SECURITY;
    if(r==AUDIO_OK && path.scheduling!=2)r=AUDIO_E_UNSUPPORTED;
    ws63_native_tx_group_reference current;
    if(r==AUDIO_OK)r=ws63_native_tx_current_group(h,gen,&current);
    ws63_native_tx_prefix v={.generation=gen,.source_generation=source,.handle=h,.through_wire_counter=through};
    uint8_t inflight=0;
    if(r==AUDIO_OK && path.have_counter && current.counter<path.wire_base)r=AUDIO_E_STALE;
    for(unsigned i=0;r==AUDIO_OK && i<WS63_TX_CREDITS;i++) {
        const slot *s=&path.slots[i];const ws63_native_tx_result *p=&s->result;
        if(s->state==FREE){++v.free;continue;}
        if(s->state>DONE || p->generation!=gen || p->source_generation!=source){r=AUDIO_E_STALE;break;}
        if(!p->targeted || !p->collection_valid || !p->accepted_valid || !p->generated_valid ||
           p->target_wire_counter>=(UINT64_C(1)<<39)-1u ||
           p->collect_after_us>=p->collect_through_us || p->collect_through_us>p->deadline_us){r=AUDIO_E_UNSUPPORTED;break;}
        if(s->state==INFLIGHT) {
            if(p->wire_counter!=p->target_wire_counter || p->packet_counter!=p->wire_counter+1u ||
               p->wire_counter>current.counter){r=AUDIO_E_DATA;break;}
            ++inflight;
        }
        int old=p->target_wire_counter<=through;
        if(s->state==QUEUED){if(old)++v.old_queued;else ++v.later_queued;}
        else if(s->state==INFLIGHT){if(old)++v.old_inflight;else ++v.later_inflight;}
        else {if(old)++v.old_done;else ++v.later_done;}
    }
    if(r==AUDIO_OK)r=prefix_native_list(inflight);
    if(r==AUDIO_OK) {
        v.current_wire_counter=current.counter;v.captured_us=uapi_tcxo_get_us();
        if(!v.captured_us || v.captured_us<current.producer_us)r=AUDIO_E_DATA;
        else {
            v.old_collected=(uint8_t)(current.counter>through && !v.old_queued && !v.old_inflight && !v.old_done);
            *out=v;
        }
    }
    osal_irq_restore(k);return r;
}
#else
/* No unfinished non-empty update backend is registered in default builds. */
audio_result ws63_native_tx_prefix_read(uint16_t h,uint32_t gen,uint32_t source,
    uint64_t through,ws63_native_tx_prefix *out)
{ (void)h;(void)gen;(void)source;(void)through;(void)out;return AUDIO_E_UNSUPPORTED; }
#endif
/* IRQ-serialized private FT1/step1 window. Native START installs the SED base
 * before incrementing env164; update_dataid subsequently uses the post-increment
 * software base. Preserve that distinction instead of treating cal_basecnt as
 * an incrementing allocator. No state is reset on DONE/FREE or pause/resume. */
static audio_result counter_window(uint64_t descriptor,uint64_t wire)
{
    const uint64_t limit=UINT64_C(1)<<39;unsigned count=path.new_packets;
    if(path.env[351]!=1 || path.env[353]!=count || path.env[49]!=1 ||
       !count || count>WS63_TX_CREDITS || u16(path.env+346)<count)
        return AUDIO_E_UNSUPPORTED;
    /* Reserve the WHOLE group in both domains before any descriptor write.
     * The descriptor base is not the nonce, but must not wrap either. */
    if(wire>=limit || descriptor>=limit || wire>limit-count ||
       descriptor>limit-count || (count==2 && (wire&1u)) || descriptor!=wire+count)
        return AUDIO_E_DATA;
    if(path.have_counter) {
        if(wire<path.wire_base)return AUDIO_E_STALE;
        if(wire==path.wire_base) {
            if(descriptor!=path.descriptor_base)return AUDIO_E_DATA;
            return path.counter_used<count?AUDIO_OK:AUDIO_E_BUSY;
        }
    }
    path.wire_base=wire;path.descriptor_base=descriptor;
    path.counter_used=0;path.have_counter=1;++path.stats.program_groups;
    return AUDIO_OK;
}
void evt_task_gle_iob_prog_hci_data(void *env)
{
    unsigned k=osal_irq_lock();
    if(!path.active || path.env!=env) {
        osal_irq_restore(k);native_evt_task_gle_iob_prog_hci_data(env);return;
    }
    if(list_size(path.env+240)) {
        ws63_native_iob_fail(path.handle,path.generation,AUDIO_E_STATE);cancel_pending();
        ws63_native_work_notify();
        osal_irq_restore(k);return; /* competing legacy producer: fail closed */
    }
    /* Keep the producer check and original traversal atomic: otherwise a
     * legacy enqueue in between could allocate a per-frame auxiliary. */
#ifdef WS63_AUDIO_PCM_TX_MCS_FROM_SED
    audio_result phy=prepare_tx_phy();
    if(phy!=AUDIO_OK) {
        ++path.stats.phy_faults;ws63_native_iob_fail(path.handle,path.generation,phy);
        cancel_pending();ws63_native_work_notify();osal_irq_restore(k);return;
    }
#endif
    native_evt_task_gle_iob_prog_hci_data(env); /* existing descriptor reconfiguration */
    if(!live()) { cancel_pending();osal_irq_restore(k);return; }
    /* One bounded local clock observation, including empty/paused events so a
     * fresh START can prepare before its first data opportunity. No wake/log. */
    path.producer_us=uapi_tcxo_get_us();path.producer_group_ticks=u32(path.env+100);
    path.producer_events=u16(path.env+346);path.have_producer=1;
    if(path.paused) { osal_irq_restore(k);return; }
    if(uapi_tcxo_get_us()<path.not_before) { osal_irq_restore(k);return; }
    unsigned programmed=0;
    unsigned attempts=path.scheduling==2?WS63_TX_CREDITS:path.new_packets;
    for(unsigned attempt=0;attempt<attempts;attempt++) {
        slot *s=NULL;
        for(unsigned n=0;n<WS63_TX_CREDITS;n++)if(path.slots[n].state==QUEUED) {
            slot *candidate=&path.slots[n];
            if(!s || (path.scheduling==2?candidate->result.target_wire_counter<s->result.target_wire_counter:
                       candidate->order<s->order))s=candidate;
        }
        if(!s)break;
        if(s->deadline<=uapi_tcxo_get_us()) {
            s->state=DONE;s->result.result=AUDIO_E_TIMEOUT;
            s->result.returned_us=uapi_tcxo_get_us();++path.stats.expired;
            ws63_native_work_notify();
        }
        else if(!security_ok(path.env,path.handle,path.generation)) {
            s->state=DONE;s->result.result=AUDIO_E_SECURITY;
            s->result.returned_us=uapi_tcxo_get_us();++path.stats.security;
            ws63_native_work_notify();
            ws63_native_iob_fail(path.handle,path.generation,AUDIO_E_SECURITY);
            cancel_pending();break;
        } else {
            uint64_t descriptor=evt_task_gle_iob_cal_basecnt(path.env[351],path.env[353],env);
            uint64_t wire=evt_task_gle_iob_get_base(path.handle,0);
            audio_result admitted=counter_window(descriptor,wire);
            if(admitted==AUDIO_E_BUSY) { ++path.stats.group_quota_waits;break; }
            if(admitted!=AUDIO_OK) {
                ++path.stats.counter_faults;
                ws63_native_iob_fail(path.handle,path.generation,admitted);cancel_pending();
                ws63_native_work_notify();break;
            }
            /* A fresh pair cannot use the tail of a partly used group after
             * STOP/cancel. Keep both queued for the next full quota instead
             * of splitting their intended single-group load across groups.
             * This is not atomic RF transmission or SDU service admission. */
            if(path.scheduling==3 && path.counter_used &&
               path.slots[0].state==QUEUED && path.slots[1].state==QUEUED) {
                ++path.stats.group_quota_waits;break;
            }
            if(s->result.targeted) {
                /* counter_window validates the real group/nonce domain first.
                 * First/next member uses the current group's exact ordinal.
                 * BN1 remains ordinal0; bound pairs carry target/target+1.
                 * No descriptor/EM writes or counter burn on future/missed. */
                if(s->result.target_wire_counter>wire+path.counter_used) {
                    reject_count(&path.stats.target_waits);break;
                }
                if(s->result.target_wire_counter<wire+path.counter_used) {
                    s->state=DONE;s->result.result=AUDIO_E_TIMEOUT;
                    s->result.returned_us=uapi_tcxo_get_us();++path.stats.expired;
                    reject_count(&path.stats.target_missed);ws63_native_work_notify();continue;
                }
            }
            uint8_t ordinal=path.counter_used;
            uint64_t counter=descriptor+ordinal,expected_wire=wire+ordinal;
            memset(s->aux,0,32);put16(s->aux+4,s->result.length);putpointer(s->aux+24,s->buffer);
            evt_task_gle_iob_init_txpd(s->index);
            /* Preserve the original per-input argument0. It is not proven
             * to be a group SDU ordinal; deadlines/multi-SDU mapping need
             * their separate executable admission before opening that mode. */
            evt_task_gle_iob_config_tx_flush_time(s->aux,env,0);
            put32(s->aux+16,(uint32_t)counter);put32(s->aux+20,(uint32_t)(counter>>32));
            /* Burn before native publication. A void native programmer gives
             * no safe rollback signal, even if later readback is inconsistent. */
            ++path.counter_used;
            s->result.packet_counter=counter;s->state=INFLIGHT;++path.stats.programmed;
            evt_task_gle_iob_prog_tx_node(env,s->node);
            const volatile uint8_t *pd=(const volatile uint8_t *)(EM_BASE+g_em_comm_txpd_desc_offset+28u*s->index);
#ifdef WS63_AUDIO_VENDOR_FT2
            /* Back from the original list insertion. A missing alias or
             * changed control byte is a fault with this ticket still owned. */
            if(!path.stats.phy_faults) {
                const uint8_t queued=pd[18];
                if(path.stats.phy_applied!=path.stats.programmed || queued!=path.stats.phy_after ||
                   (queued&0x3fu)!=path.phy_control) {
                    path.stats.phy_after=queued;
                    ++path.stats.phy_faults;ws63_native_iob_fail(path.handle,path.generation,AUDIO_E_DATA);
                }
            }
#endif
            s->result.wire_sequence=(uint8_t)(u16(pd+2)&31u);
            s->result.programmed_status8=u16(pd+8);
            s->result.wire_counter=evt_task_gle_iob_get_base(path.handle,0)+s->result.wire_sequence;
            s->result.native_event=u16(path.env+148);
            s->result.programmed_us=uapi_tcxo_get_us();
#ifdef WS63_AUDIO_VENDOR_TX_PD
            if(path.stats.programmed<=WS63_TX_PD_LIMIT) {
                uint32_t off=(uint32_t)g_em_comm_txpd_desc_offset+28u*s->index;
                if(off<=UINT16_MAX && off+28u<=g_em_size) {
                    ws63_tx_pd_snapshot *d=&s->result.pd;
                    d->handle=path.handle;d->index=s->index;d->pd=(uint16_t)off;
                    d->original=s->original_offset;d->offset=s->offset;
                    d->program4=u16(pd+4);d->program24=u16(pd+24);d->armed=1;
                }
            }
#endif
#ifdef WS63_AUDIO_PCM_TX_ENVELOPE
            envelope_begin(s,(uint32_t)g_em_comm_txpd_desc_offset+28u*s->index);
#endif
            ++programmed;
            if(s->result.wire_sequence!=ordinal || s->result.wire_counter!=expected_wire) {
                ++path.stats.counter_faults;
                ws63_native_iob_fail(path.handle,path.generation,AUDIO_E_DATA);
                cancel_pending();ws63_native_work_notify();break; /* keep this INFLIGHT resource reserved */
            }
#ifdef WS63_AUDIO_VENDOR_CCM_SELECTOR
            ws63_ccm_selector_pd_locked(path.generation,path.handle,env,WS63_CCM_TX,
                s->result.native_event,s->index,
                (s->state==INFLIGHT && s->node && s->buffer && u16(s->node+4)==s->index &&
                 u16(s->buffer+4)==s->offset)?pd:NULL,s->offset);
#endif
#ifdef WS63_AUDIO_PCM_LAYOUT_CAPTURE
            ws63_pcm_layout_meta m={.generation=path.generation,.ticket=s->result.ticket,
                .handle=path.handle,.index=s->index,.buffer_offset=s->offset,.pd_buffer_offset=u16(pd+4),
                .raw_length=(uint16_t)(u16(pd+24)&0x7ffu),.length=s->result.length,
                .status=u16(pd+8),.control=u16(pd+2),.event=s->result.native_event,
                .counter=s->result.wire_counter};
            size_t available=g_em_size-s->offset;
            if(available>s->capacity)available=s->capacity;
            ws63_pcm_layout_capture(WS63_LAYOUT_TX,&m,
                (const volatile uint8_t *)(EM_BASE+s->offset),available);
#endif
        }
    }
    if(programmed>path.stats.batch_high)path.stats.batch_high=(uint8_t)programmed;
    osal_irq_restore(k);
}
int evt_task_gle_iob_tx_node_free(void *node)
{
    unsigned k=osal_irq_lock();
    for(unsigned n=0;path.active && n<WS63_TX_CREDITS;n++) {
        slot *s=&path.slots[n];if(node!=s->node) continue;
        if(s->state!=INFLIGHT) {
            ++path.stats.invalid;ws63_native_iob_fail(path.handle,path.generation,AUDIO_E_DATA);
            ws63_native_work_notify();
        }
        else {
            const volatile uint8_t *pd=(const volatile uint8_t *)(EM_BASE+g_em_comm_txpd_desc_offset+28u*s->index);
            s->result.returned_us=uapi_tcxo_get_us();
            s->result.status8=u16(pd+8);s->result.status10=u16(pd+10);
#ifdef WS63_AUDIO_VENDOR_TX_PD
            if(s->result.pd.armed)s->result.pd.retire_event=u16(path.env+148);
#ifdef WS63_AUDIO_VENDOR_TX_RETIRE
            ws63_tx_pd_snapshot *d=&s->result.pd;
            if(d->clock_sampled && (d->clock_event!=d->retire_event ||
               d->shift!=u32(path.env+84) || !s->aux || pointer(s->node+12)!=s->aux ||
               d->deadline!=u32(s->aux+8)))d->clock_sampled=0;
#ifdef WS63_AUDIO_VENDOR_TURN
            ws63_turn_free_locked(path.env,path.generation,s->result.native_event,
                s->result.ticket,s->node,d->first_flush);
#endif
#endif
#endif
            s->result.retire_pc=(uint32_t)(uintptr_t)__builtin_return_address(0);
            int still_live=live();
            s->result.retire_context=(uint8_t)((path.paused?1u:0u)|(still_live?0u:2u));
            s->result.raw_valid=1;
            /* The pinned native status() ORs these bits for retirement;
             * teardown also writes PD+10 bit7. Neither establishes an ACK or
             * per-SDU timeout. Preserve raw words, certify only safe retirement.
             * Actual pre-program deadline expiry is classified separately. */
            s->result.result=!still_live?AUDIO_E_CANCELLED:AUDIO_E_TX_UNCONFIRMED;
            s->state=DONE;++path.stats.returned;
            ws63_native_work_notify(); /* event only; Host owns collection */
        }
        /* Reserved resources stay owned. No legacy Host packet credits were
         * consumed: returning0 suppresses a second, unrelated HCI completion. */
        osal_irq_restore(k);return 0;
    }
    osal_irq_restore(k);return native_evt_task_gle_iob_tx_node_free(node);
}
static void delay_record(ws63_native_tx_delay *d,uint64_t start,uint64_t end)
{
    /* Host task only. Reject discontinuity/overflow rather than invent a delay.
     * Zero is a valid timestamp; validity comes from the slot transition. */
    if(end<start || d->samples==UINT32_MAX || end-start>UINT64_MAX-d->sum_us) {
        if(d->invalid!=UINT32_MAX)++d->invalid;
        return;
    }
    uint64_t elapsed=end-start;d->sum_us+=elapsed;++d->samples;
    if(elapsed>d->max_us)d->max_us=elapsed;
}
static void raw_record(const ws63_native_tx_result *r)
{
    /* Owner task only. Fixed table, no allocations, logging or policy changes.
     * Unknown additional callers are counted, never silently folded together. */
    for(unsigned i=0;i<WS63_TX_RAW_SOURCES;i++) {
        ws63_native_tx_raw_source *s=&path.stats.sources[i];
        if(s->samples && (s->pc!=r->retire_pc || s->context!=r->retire_context))continue;
        s->pc=r->retire_pc;s->context=r->retire_context;++s->samples;
        ++s->bit13[((r->programmed_status8>>12)&2u)|((r->status8>>13)&1u)];
        s->status8_or|=r->status8;s->status10_or|=r->status10;
        return;
    }
    ++path.stats.raw_source_overflow;
}
static void residency_record(const ws63_native_tx_result *r)
{
    /* Owner task under the existing collection lock. No new clock read or
     * allocation. Invalid timing must not prevent safe retirement/credit. */
    if(r->submitted_us>r->programmed_us || r->programmed_us>r->returned_us ||
       r->returned_us>r->collected_us || path.stats.residency_samples==UINT32_MAX) {
        if(path.stats.residency_invalid!=UINT32_MAX)++path.stats.residency_invalid;
        return;
    }
    ws63_native_tx_result *best=&path.stats.longest_residency;
    if(!path.stats.residency_samples || r->collected_us-r->submitted_us>
        best->collected_us-best->submitted_us)*best=*r;
    ++path.stats.residency_samples;
}
audio_result ws63_native_tx_take(uint16_t h,uint32_t gen,ws63_native_tx_result *out)
{
    if(!out) return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_VENDOR_RECEIPT
    int check=0,unchanged=0;
#endif
    unsigned k=osal_irq_lock();audio_result r=access(h,gen);
    if(r==AUDIO_OK) {
        cancel_pending();slot *s=NULL;
        for(unsigned n=0;n<WS63_TX_CREDITS;n++) if(path.slots[n].state==DONE && (!s || path.slots[n].order<s->order)) s=&path.slots[n];
        if(s) {
            s->result.collected_us=uapi_tcxo_get_us();
            delay_record(&path.stats.return_collect,s->result.returned_us,s->result.collected_us);
            if(s->result.raw_valid) {
                residency_record(&s->result);
                raw_record(&s->result);
                path.stats.last_status8=s->result.status8;path.stats.last_status10=s->result.status10;
                ++path.stats.raw[((s->result.status8>>7)&1u)|((s->result.status10>>6)&2u)];
                delay_record(&path.stats.submit_program,s->result.submitted_us,s->result.programmed_us);
                delay_record(&path.stats.program_return,s->result.programmed_us,s->result.returned_us);
            }
#ifdef WS63_AUDIO_VENDOR_RECEIPT
            /* DONE belongs to us until this take. No EM reference survives
             * returning the credit. Never do the reference computation here. */
            if(s->rf_ramp && s->result.raw_valid && s->result.length==320 &&
               s->offset==s->result.pd.offset && s->offset<=g_em_size &&
               g_em_size-s->offset>=324 && s->capacity>=324 && s->buffer &&
               u16(s->buffer+4)==s->offset) {
                check=1;
                unchanged=ws63_rf_ramp((const volatile uint8_t *)(EM_BASE+s->offset),s->result.ticket);
            }
            s->rf_ramp=0;
#endif
            ++path.stats.collected;*out=s->result;s->state=FREE;
        } else r=AUDIO_E_BUSY;
    }
    osal_irq_restore(k);
#ifdef WS63_AUDIO_VENDOR_RECEIPT
    if(check && r==AUDIO_OK)ws63_rf_proof_take(out,unchanged);
#endif
    return r;
}
audio_result ws63_native_tx_close(uint16_t h,uint32_t gen)
{
    unsigned k=osal_irq_lock();audio_result r=access(h,gen);
    if(r==AUDIO_OK && path.drain_held)r=AUDIO_E_BUSY;
    if(r==AUDIO_OK) {
        cancel_pending();
        if(evt_task_comm_env_get(h) || lm_comm_get_desc_env(h)) r=AUDIO_E_BUSY;
        for(unsigned n=0;n<WS63_TX_CREDITS;n++) if(path.slots[n].state) r=AUDIO_E_BUSY;
#ifdef WS63_AUDIO_PCM_TX_PREFIX_MARKER
        if(r==AUDIO_OK)r=prefix_restore();
#endif
        if(r==AUDIO_OK) { path.active=0;path.preparing=1; }
    }
    osal_irq_restore(k);
    if(r==AUDIO_OK) { release_resources();k=osal_irq_lock();memset(&path,0,sizeof(path));osal_irq_restore(k); }
    return r;
}
void ws63_native_tx_stats_get(ws63_native_tx_stats *out)
{
    if(!out) return;
    unsigned k=osal_irq_lock();*out=path.stats;
    out->paused=path.paused;
    out->drain_held=path.drain_held;
    out->descriptor_base=path.descriptor_base;out->wire_base=path.wire_base;
    out->counter_used=path.counter_used;out->new_packets=path.new_packets;
    for(unsigned n=0;n<WS63_TX_CREDITS;n++) {
        if(path.slots[n].node)++out->reserved_txpd;
        if(path.slots[n].buffer)++out->reserved_buffers;
    }
    for(unsigned n=0;path.active && n<WS63_TX_CREDITS;n++) {
        switch(path.slots[n].state) {
        case FREE:++out->free;break;case QUEUED:++out->queued;break;
        case INFLIGHT:++out->inflight;break;case DONE:++out->completed;break;
        }
    }
    osal_irq_restore(k);
}
int ws63_native_tx_attached(uint16_t h,uint32_t gen)
{
    unsigned k=osal_irq_lock();int attached=(path.active || path.preparing) && path.handle==h && path.generation==gen;
    osal_irq_restore(k);return attached;
}
audio_result ws63_native_tx_capacity_get(uint16_t h,uint32_t gen,ws63_native_tx_capacity *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=access(h,gen);
    ws63_native_tx_capacity value={.generation=path.generation,.maximum_sdu=path.maximum,
        .buffer_bytes=UINT16_MAX,.paused=path.paused};
    for(unsigned i=0;r==AUDIO_OK && i<WS63_TX_CREDITS;i++) {
        const slot *s=&path.slots[i];
        if(!s->node || !s->buffer || !s->capacity || s->state>DONE){r=AUDIO_E_DATA;break;}
        if(s->capacity<value.buffer_bytes)value.buffer_bytes=s->capacity;
        switch(s->state) {
        case FREE:++value.free;break;case QUEUED:++value.queued;break;
        case INFLIGHT:++value.inflight;break;case DONE:++value.done;break;
        }
    }
    if(r==AUDIO_OK)*out=value;
    osal_irq_restore(k);return r;
}
audio_result ws63_native_tx_pressure_get(uint16_t h,uint32_t gen,uint32_t source,ws63_native_tx_pressure *out)
{
    if(!out || !source || sizeof(*out)>UINTPTR_MAX-(uintptr_t)out)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();audio_result r=access(h,gen);
    if(r==AUDIO_OK && (!drain_output(out,sizeof(*out)) ||
       overlaps(out,sizeof(*out),(const void *)EM_BASE,g_em_size)))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK && !live())r=AUDIO_E_STATE;
    if(r==AUDIO_OK && (!g_em_size || g_em_size>65536u))r=AUDIO_E_DATA;
    /* Validate BOTH complete owned rows before touching caller storage. Never
     * follow an address supplied by a descriptor, nor publish a partial view. */
    for(unsigned i=0;r==AUDIO_OK && i<WS63_TX_CREDITS;i++) {
        const slot *s=&path.slots[i];
        uint32_t pd=(uint32_t)g_em_comm_txpd_desc_offset+28u*s->index;
        if(!s->node || !s->buffer || s->state>DONE || u16(s->node+4)!=s->index ||
           u16(s->buffer+4)!=s->offset || pd>g_em_size || g_em_size-pd<28u)r=AUDIO_E_DATA;
        else if(s->state!=FREE && (s->result.generation!=gen || s->result.source_generation!=source))r=AUDIO_E_STALE;
    }
    if(r==AUDIO_OK) {
        memset(out,0,sizeof(*out));out->generation=gen;out->source_generation=source;
        out->handle=h;out->paused=path.paused;out->submitted=path.stats.submitted;
        out->programmed=path.stats.programmed;out->returned=path.stats.returned;out->collected=path.stats.collected;
        for(unsigned i=0;i<WS63_TX_CREDITS;i++) {
            const slot *s=&path.slots[i];ws63_native_tx_pressure_slot *v=&out->slot[i];
            switch(s->state) {
            case FREE:++out->free;continue;
            case QUEUED:++out->queued;break;
            case INFLIGHT:++out->inflight;break;
            case DONE:++out->done;break;
            }
            v->state=s->state;v->ticket=s->result.ticket;v->source_generation=s->result.source_generation;
            v->length=s->result.length;v->index=s->index;v->submitted_us=s->result.submitted_us;
            v->programmed_us=s->result.programmed_us;v->returned_us=s->result.returned_us;
            v->deadline_us=s->result.deadline_us;v->wire_counter=s->result.wire_counter;
            v->retirement_valid=(uint8_t)(s->state==DONE);
            if(v->retirement_valid)v->retirement_result=s->result.result;
            if(s->result.raw_valid) {
                v->retired_status_valid=1;v->retired_status8=s->result.status8;v->retired_status10=s->result.status10;
            }
            if(s->result.programmed_us) {
                v->descriptor=(uint16_t)((uint32_t)g_em_comm_txpd_desc_offset+28u*s->index);
                const volatile uint8_t *pd=(const volatile uint8_t *)(EM_BASE+v->descriptor);
                v->status8=u16(pd+8);v->status10=u16(pd+10);v->descriptor_valid=1;
            }
        }
    }
    osal_irq_restore(key);return r;
}
#if defined(WS63_AUDIO_PCM_RETAINED_RESTART) || defined(WS63_AUDIO_NATIVE_TEST)
audio_result ws63_native_tx_checkpoint_get(uint16_t h,uint32_t gen,ws63_native_tx_checkpoint *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=access(h,gen);
    if(r==AUDIO_OK && (!drain_output(out,sizeof(*out)) ||
       overlaps(out,sizeof(*out),(const void *)EM_BASE,g_em_size)))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK && !live())r=AUDIO_E_STATE;
    ws63_native_tx_checkpoint value={.generation=path.generation,.handle=path.handle,
        .descriptor_base=path.descriptor_base,.wire_base=path.wire_base,
        .submitted=path.stats.submitted,.programmed=path.stats.programmed,.collected=path.stats.collected,
        .paused=path.paused,.have_counter=path.have_counter,.counter_used=path.counter_used};
    for(unsigned n=0;r==AUDIO_OK && n<WS63_TX_CREDITS;n++) {
        const slot *s=&path.slots[n];
        if(!s->node || !s->buffer || !s->capacity || s->state>DONE ||
           u16(s->node+4)!=s->index || u16(s->buffer+4)!=s->offset ||
           s->offset>g_em_size || s->capacity>g_em_size-s->offset) {r=AUDIO_E_DATA;break;}
#if WS63_TX_STORAGE_ALIGNMENT==4u
        uint32_t block=(uint32_t)g_em_gle_tx_buff_data_offset+
            (uint32_t)s->buffer[6]*g_em_gle_tx_buff_data_size;
        if((s->buffer[7]&7u)!=1 || block>g_em_size ||
           g_em_gle_tx_buff_data_size>g_em_size-block || s->original_offset!=block+2u ||
           s->offset<block || s->offset>block+g_em_gle_tx_buff_data_size ||
           s->capacity!=block+g_em_gle_tx_buff_data_size-s->offset) {r=AUDIO_E_DATA;break;}
#endif
        value.index[n]=s->index;value.offset[n]=s->offset;
        switch(s->state) {
        case FREE:++value.free;break;case QUEUED:++value.queued;break;
        case INFLIGHT:++value.inflight;break;case DONE:++value.done;break;
        }
    }
    if(r==AUDIO_OK && (value.index[0]==value.index[1] || value.offset[0]==value.offset[1]))r=AUDIO_E_DATA;
    if(r==AUDIO_OK)*out=value;
    osal_irq_restore(k);return r;
}
#endif
