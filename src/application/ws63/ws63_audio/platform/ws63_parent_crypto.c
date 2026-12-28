#include "ws63_parent_crypto.h"
#ifdef WS63_AUDIO_VENDOR_CCM_SELECTOR
#include "ws63_ccm_selector.h"
#endif
#include "ws63_native_llcp.h"
#include "audio_iob_syncword.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <string.h>

#ifdef WS63_AUDIO_VENDOR_BMIC_INPUT
#if !defined(WS63_AUDIO_VENDOR_IV_LAST) || !defined(WS63_AUDIO_VENDOR_AC2) || \
    defined(WS63_AUDIO_VENDOR_PARENT_IV) || defined(WS63_AUDIO_VENDOR_RECEIPT) || \
    defined(WS63_AUDIO_VENDOR_AC1) || defined(WS63_AUDIO_PARENT_PROTECTION_PROBE) || \
    defined(WS63_AUDIO_PCM_WRONG_KEY_ROLE) || (!defined(WS63_AUDIO_NATIVE_TEST) && \
    (!defined(WS63_AUDIO_VENDOR_CCM_SELECTOR) || !defined(WS63_AUDIO_VENDOR_INSTALL) || \
     !defined(WS63_AUDIO_VENDOR_TX_RETIRE) || !defined(WS63_AUDIO_VENDOR_B2_MAP) || \
     !defined(WS63_AUDIO_PCM_SECURE)))
#error "bmic input requires the isolated protected AC2 follower"
#endif
/* Fixed, single-use lab peer only. Never reset the lease on failure, STOP,
 * disconnect, unbind or creation of another parent object. */
static uint8_t bmic_installed_once;
#endif

#ifdef WS63_AUDIO_VENDOR_PARENT_IV
#if !defined(WS63_AUDIO_VENDOR_IV_LAST) || (!defined(WS63_AUDIO_NATIVE_TEST) && \
    (!defined(WS63_AUDIO_VENDOR_INSTALL) || !defined(WS63_AUDIO_VENDOR_TX_RETIRE) || \
     !defined(WS63_AUDIO_VENDOR_B2_MAP) || !defined(WS63_AUDIO_PCM_SECURE)))
#error "The installed-parent experiment is confined to the protected FangGe synthetic follower"
#endif
/* This lease is intentionally not recycled by unbind, disconnect or STOP.
 * Only one pre-publication comparison in the isolated lab image. Shared IV
 * does not provide nonce separation between the two links. */
static uint8_t parent_trial_used;
#endif

#ifdef WS63_AUDIO_VENDOR_IV_LAST
#if !defined(WS63_AUDIO_VENDOR_LINK_CHECK) || !defined(WS63_AUDIO_VENDOR_INSTALL_CHECK) || defined(WS63_AUDIO_PCM_WRONG_KEY_ROLE)
#error "IV order comparison requires both link readbacks and the normal protected owner"
#endif
#endif

/* Original Controller IV function mutates its 8B input before calling ROM.
 * Preserve that behavior exactly. The key wrapper observes the final 16B
 * selection made by retrieve_sk, not its algorithm-dependent hash output.
 * ABI pinned by prepare_overlay/build audit; no private SM/key offsets. */
extern void native_lm_gle_acb_set_iv(unsigned,uint16_t,uint8_t *);
extern void __real_encrypt_set_ccmctr_session_key(unsigned,uint16_t,const uint8_t *);
extern void encrypt_set_ccmctr_initial_vector(unsigned,uint16_t,const uint8_t *);
extern void encrypt_enable_ccmctr_enc(unsigned,unsigned,uint16_t,unsigned,unsigned);
extern void *evt_task_comm_env_get(uint16_t),*lm_comm_get_desc_env(uint16_t);
extern uint8_t em_get_sed_type(uint16_t),g_max_nb_active_link;
extern uint32_t g_em_size;
extern uint16_t g_em_comm_sed_offset;
extern unsigned gle_sm_link_is_authenticated(uint16_t),gle_sm_link_is_encrypted(uint16_t);
#ifdef WS63_AUDIO_NATIVE_TEST
extern uint8_t ws63_test_em[];
#define EM_BASE ((uintptr_t)ws63_test_em)
#else
#define EM_BASE ((uintptr_t)0x49010000u)
_Static_assert(sizeof(void *)==4,"Pinned WS63 SED ABI requires RV32");
#endif
static ws63_parent_crypto *owner;
#if defined(WS63_AUDIO_VENDOR_RECEIPT) || defined(WS63_AUDIO_VENDOR_BMIC_INPUT)
#include "ws63_native_crypto_tasks.h"
static uint8_t rf_dts_delivery;
#endif
#ifdef WS63_AUDIO_VENDOR_RECEIPT
/* Only store the public, verified per-child sync word, never the IV. */
static uint32_t rf_sync;
#endif
#ifdef WS63_AUDIO_PCM_WRONG_KEY_ROLE
#if !defined(WS63_AUDIO_PCM_SECURE) || !defined(WS63_AUDIO_PCM_TX_ALIGN4) || !defined(WS63_AUDIO_PCM_LAYOUT_CAPTURE)
#error Wrong-key experiment requires secure aligned layout capture
#endif
#if WS63_AUDIO_PCM_WRONG_KEY_ROLE != 0 && WS63_AUDIO_PCM_WRONG_KEY_ROLE != 1
#error Wrong-key experiment role must be G0 or T1
#endif
static uint32_t wrong_key_installs;
uint32_t ws63_parent_crypto_wrong_key_installs(void)
{
    unsigned k=osal_irq_lock();uint32_t n=wrong_key_installs;osal_irq_restore(k);return n;
}
#endif
static volatile uint16_t *sed(uint16_t h)
{
    uint32_t off=(uint32_t)g_em_comm_sed_offset+196u*h;
    if(h>=g_max_nb_active_link || (off&1u) || off>g_em_size || g_em_size-off<196u)return NULL;
    return (volatile uint16_t *)(EM_BASE+off);
}

#ifdef WS63_AUDIO_VENDOR_AC2
#if !defined(WS63_AUDIO_NATIVE_TEST) && !defined(WS63_AUDIO_VENDOR_CCM_SELECTOR)
#error "Stock AC2 requires the protected CCM observation profile"
#endif
/* The pinned 309 ROM dispatches row 1 to the AES setter. Zero selector bits
 * alone are ambiguous. Require an owned, live and fully protected SED, after
 * the two native inputs have agreed on one dispatch row. No payload access. */
static int ac2_enabled(const ws63_parent_crypto *p,const volatile uint16_t *s)
{
    return p->bound && !p->retired && p->algorithm==1 && s &&
        (s[2]&0xf00u)==0xf00u && !(s[7]&0x3c00u) &&
        (s[2]&0xf00u)==0xf00u && !(s[7]&0x3c00u);
}
#endif

#ifdef WS63_AUDIO_VENDOR_CCM_SELECTOR
/* One immutable first observation per phase, across the entire boot. Any
 * missing row or reason bit is inconclusive. Never sample key/vector words. */
extern uint16_t g_em_comm_txpd_desc_offset,g_em_gle_rx_desc_offset;
extern uint8_t g_em_gle_rx_desc_count;
static ws63_ccm_log selector;
static uint8_t selector_closed;
static void selector_read(ws63_ccm_fields *d,const volatile uint16_t *a,const volatile uint16_t *c)
{
    d->parent=a[7]&0x3c00u;d->child=c[7]&0x3c00u;
    d->parent_ctrl=a[2]&0xf00u;d->child_ctrl=c[2]&0xf00u;
    /* 017a773c evt_task_gle_iob_get_base(false/true): +64/+70, 39 bits. */
    d->tx[0]=c[32];d->tx[1]=c[33];d->tx[2]=c[34]&127u;
    d->rx[0]=c[35];d->rx[1]=c[36];d->rx[2]=c[37]&127u;
}
static void selector_take(unsigned slot)
{
    ws63_ccm_point *d=&selector.rows[slot];
    const volatile uint16_t *a=sed(selector.acb),*c=sed(selector.iob);
    if(!a || !c || a==c || !owner->bound || owner->retired || owner->fault || !owner->sealed ||
       em_get_sed_type(selector.acb)!=7 || evt_task_comm_env_get(selector.iob)!=owner->iso_env ||
       em_get_sed_type(selector.iob)!=9 || (c[0]&31u)!=5u)d->reason|=WS63_CCM_OWNER;
    else {
        selector_read(&d->sample[0],a,c);
        selector_read(&d->sample[1],a,c);
        if(memcmp(&d->sample[0],&d->sample[1],sizeof(ws63_ccm_fields)))d->reason|=WS63_CCM_CHANGED;
        for(unsigned n=0;n<2;n++)
            if(d->sample[n].parent_ctrl!=0xf00u || d->sample[n].child_ctrl!=0xf00u)
                d->reason|=WS63_CCM_PROTECTION;
    }
    if(d->reason)selector.invalid|=(uint8_t)(1u<<slot);
    selector.mask|=(uint8_t)(1u<<slot);
}
static void selector_install(const ws63_parent_crypto_observation *o)
{
    if(selector.mask || o->role!=1 || o->installed!=1 || o->setup_matched!=1)return;
    selector.generation=o->generation;selector.epoch=o->epoch;
    selector.acb=o->acb;selector.iob=o->iob;
    ws63_ccm_point *d=&selector.rows[WS63_CCM_INSTALL];
    d->event=d->index=d->offset=UINT16_MAX;
    selector_take(WS63_CCM_INSTALL);
}
/* A controller error must not turn into a payload read. On RX even the
 * raw +26 low bits have no proven mapping to PHY sequence. Record the
 * sampled, bracketed local base, not an inferred CCM engine input. */
static __attribute__((noinline)) void selector_packet(ws63_ccm_track *track,unsigned tx,
    uint16_t event,uint32_t offset,const volatile uint16_t *w,uint16_t expected)
{
    if(track->count>=WS63_CCM_LIMIT) {
        if(track->omitted!=UINT16_MAX)++track->omitted;
        return;
    }
    uint16_t *row=track->data[track->count++];
    const volatile uint16_t *c=sed(selector.iob);
    row[0]=event;
    if(!w || !c || !owner->bound || owner->retired || owner->fault || !owner->sealed ||
       (c[0]&31u)!=5u) {
        row[10]=!w?WS63_CCM_PD:WS63_CCM_OWNER;
        return;
    }
    unsigned base=tx?32u:35u;
    row[1]=(uint16_t)offset;row[2]=c[38];
    row[3]=c[base];row[4]=c[base+1];row[5]=c[base+2]&127u;
    row[5]|=(uint16_t)(c[7]&0x3c00u);
    row[6]=tx?w[4]:w[1];
    row[7]=w[2];row[8]=tx?w[12]:w[13];
    row[9]=tx?(uint16_t)(w[1]&31u):(uint16_t)(w[12]&64u);
    if(row[2]!=c[38] || row[3]!=c[base] || row[4]!=c[base+1] ||
       (row[5]&127u)!=(c[base+2]&127u) || (row[5]&0x3c00u)!=(c[7]&0x3c00u))
        row[10]|=WS63_CCM_CHANGED;
    if((c[2]&0xf00u)!=0xf00u)row[10]|=WS63_CCM_PROTECTION;
    if(tx?row[7]!=expected:(!(row[6]&0x8000u) || (row[8]>>5)!=expected))row[10]|=WS63_CCM_PD;
}
void ws63_ccm_selector_pd_locked(uint32_t generation,uint16_t handle,const void *env,
    uint8_t kind,uint16_t event,uint16_t index,const volatile uint8_t *pd,uint16_t expected)
{
    unsigned tx=kind==WS63_CCM_TX;
    uint8_t *n=tx?&selector.tx:&selector.rx;
    const ws63_parent_crypto *p=owner;
    if((!tx && kind!=WS63_CCM_RX) || !selector.mask || selector_closed ||
       selector.generation!=generation || selector.iob!=handle || !p || !p->iso_active ||
       p->iso_env!=env || !env || p->acb!=selector.acb || p->generation!=generation ||
       p->iso_handle!=handle || p->claim_epoch!=selector.epoch || !p->claim_installed)return;
    uint32_t stride=tx?28u:72u;
    uint32_t off=(tx?g_em_comm_txpd_desc_offset:g_em_gle_rx_desc_offset)+stride*index;
    uint32_t sed_end=(uint32_t)g_em_comm_sed_offset+196u*g_max_nb_active_link;
    const volatile uint16_t *w=NULL;
    if(pd && !(off&1u) && off<=UINT16_MAX && off<=g_em_size && g_em_size-off>=stride &&
       (off>=sed_end || off+stride<=g_em_comm_sed_offset) &&
       (tx || index<g_em_gle_rx_desc_count) && (uintptr_t)pd==EM_BASE+off)
        w=(const volatile uint16_t *)pd;
    ws63_ccm_track *track=tx?&selector.tx_pd:&selector.rx_pd;
    if(pd)selector_packet(track,tx,event,off,w,expected);
    else if(track->count<WS63_CCM_LIMIT) {
        track->data[track->count][0]=event;
        track->data[track->count++][10]=WS63_CCM_OWNER;
    } else if(track->omitted!=UINT16_MAX)++track->omitted;
    if(*n>=32)return;
    ++*n;
    if(*n!=1 && *n!=32)return;
    /* The 32nd TX may precede even the first nonempty RX. Retain both
     * directions independently, including rejected RX descriptors. */
    unsigned slot=*n==1?kind:(tx?WS63_CCM_TX32:WS63_CCM_RX32);
    if(selector.mask&(1u<<slot))return;
    ws63_ccm_point *d=&selector.rows[slot];
    d->kind=kind;d->ordinal=*n;d->index=index;d->event=event;
    if(!pd) {
        d->reason=WS63_CCM_OWNER;
        selector.mask|=(uint8_t)(1u<<slot);selector.invalid|=(uint8_t)(1u<<slot);
        return;
    }
    selector_take(slot);
    if(d->reason&WS63_CCM_OWNER)return;
    if(!w)d->reason|=WS63_CCM_PD;
    else {
        uint16_t tail=w[12];
        d->offset=(uint16_t)off;d->control=w[2];d->status=tx?w[4]:w[1];
        d->length=(uint16_t)(tx?(tail&0x7ffu):(unsigned)(w[13]>>5));
        d->bit6=(uint8_t)((tail>>6)&1u);
        if(!d->length || (tx?(d->control!=expected):(!(d->status&0x8000u) || d->length!=expected)))
            d->reason|=WS63_CCM_PD;
    }
    if(d->reason)selector.invalid|=(uint8_t)(1u<<slot);
}
const ws63_ccm_log *ws63_ccm_selector_retired(const ws63_parent_crypto_observation *o)
{
    if(osal_in_interrupt() || !o || o->installed!=1 || o->retired!=1 || !selector_closed ||
       o->generation!=selector.generation || o->epoch!=selector.epoch ||
       o->acb!=selector.acb || o->iob!=selector.iob)return NULL;
    return &selector;
}
#endif

#ifdef WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE
static void count(ws63_parent_crypto_observation *,uint32_t *);
static void identity_clear(ws63_parent_crypto *p)
{
    if(p->identity_cache.valid)count(&p->observation,&p->observation.cache_clears);
    p->identity_cache=(ws63_crypto_identity_cache){0};
}
static __attribute__((noinline)) audio_result installed_identity(const ws63_parent_crypto *p,
    uint16_t acb,uint32_t generation,uint32_t epoch,uint32_t id,uint32_t *mask)
{
    const ws63_crypto_identity_cache *c=&p->identity_cache;
    if(c->valid!=1 || c->generation!=generation || c->acb!=acb || c->epoch!=epoch || c->id!=id)
        return AUDIO_E_SECURITY;
    *mask=c->mask;return AUDIO_OK;
}
__attribute__((noinline)) audio_result ws63_parent_crypto_identity_progress_read(uint16_t acb,uint32_t parent,
    uint32_t epoch,uint16_t handle,ws63_crypto_identity_progress *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out || !parent || !epoch || sizeof(*out)>UINTPTR_MAX-(uintptr_t)out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();const ws63_parent_crypto *p=owner;audio_result r=AUDIO_OK;
    uintptr_t a=(uintptr_t)out,b=(uintptr_t)p;
    if(!p || !p->bound || p->retired || !p->iso_active || p->acb!=acb || p->generation!=parent ||
       p->claim_epoch!=epoch || p->iso_handle!=handle)r=AUDIO_E_STALE;
    else if(a<=b?b-a<sizeof(*out):a-b<sizeof(*p))r=AUDIO_E_ARGUMENT;
    else {
        const ws63_crypto_identity_cache *c=&p->identity_cache;
        const ws63_parent_crypto_observation *o=&p->observation;
        uint64_t before=uapi_tcxo_get_us();
        ws63_crypto_identity_progress v={.before_us=before,.epoch=p->claim_epoch,
            .acb=p->acb,.handle=p->iso_handle,.valid=c->valid,
            .tuple_valid=(uint32_t)(c->valid==1 && c->generation==p->generation && c->epoch==p->claim_epoch &&
                c->acb==p->acb && c->id==p->claim_id),
            .installs=o->cache_installs,.hits=o->cache_hits,.misses=o->cache_misses,
            .rejected=o->cache_rejected,.clears=o->cache_clears,.task=o->task_checks,.isr=o->isr_checks,
            .saturated=o->saturated};
        v.after_us=uapi_tcxo_get_us();
        if(!v.before_us || v.after_us<v.before_us)r=AUDIO_E_DATA;
        else *out=v;
    }
    osal_irq_restore(k);return r;
}
#endif
static void erase(ws63_parent_crypto *p)
{
    volatile uint8_t *k=p->session_key,*v=p->iv_basis;
    for(unsigned i=0;i<sizeof(p->session_key);i++)k[i]=0;
    for(unsigned i=0;i<sizeof(p->iv_basis);i++)v[i]=0;
    p->sealed=0;
#ifdef WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE
    identity_clear(p);
#endif
}
static void count(ws63_parent_crypto_observation *o,uint32_t *value)
{ if(*value==UINT32_MAX)o->saturated=1;else ++*value; }
audio_result ws63_parent_crypto_observe(const ws63_parent_crypto *p,ws63_parent_crypto_observation *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!p || !out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();*out=p->observation;osal_irq_restore(k);return AUDIO_OK;
}
static audio_result invalidate_reason(ws63_parent_crypto *p,audio_result r,uint32_t reason)
{
    if(!p->fault) { p->fault=r;p->observation.first_invalidation_reason=reason; }
    erase(p);return p->fault;
}
static audio_result invalidate(ws63_parent_crypto *p,audio_result r)
{ return invalidate_reason(p,r,WS63_CRYPTO_ORIGIN_OTHER); }
audio_result ws63_parent_crypto_bind(ws63_parent_crypto *p,uint16_t acb,uint32_t generation)
{
    if(!p || !generation)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(p->bound || p->retired || p->fault)r=AUDIO_E_STATE;
    else if(owner)r=AUDIO_E_BUSY;
    else if(!ws63_native_llcp_parent_alive(acb,generation))r=AUDIO_E_STALE;
    else { p->acb=acb;p->generation=generation;p->bound=1;owner=p;
#ifdef WS63_AUDIO_VENDOR_BMIC_INPUT
        rf_dts_delivery=0;
#endif
        p->observation.generation=generation;p->observation.acb=acb; }
    osal_irq_restore(k);return r;
}
/* IRQ-bounded copies only: no allocations, application callbacks or Host
 * lookup. Controller identity/generation is checked by the ISR-safe binding.
 * Duplicate inputs/rekey invalidate; never silently replace a sealed epoch. */
static void capture(unsigned algorithm,uint16_t acb,const uint8_t *bytes,int key)
{
    unsigned k=osal_irq_lock();ws63_parent_crypto *p=owner;
    if(p && p->acb==acb) {
        if(p->fault) { /* Retain tombstone through native retirement. */ }
        else if(!ws63_native_llcp_parent_alive(acb,p->generation))invalidate(p,AUDIO_E_STALE);
        else if(!bytes || algorithm>1 || p->sealed || (key?p->key_seen:p->iv_seen) ||
                ((p->key_seen || p->iv_seen) && p->algorithm!=algorithm))invalidate(p,AUDIO_E_SECURITY);
        else {
            p->algorithm=(uint8_t)algorithm;
            if(key) {
#if defined(WS63_AUDIO_VENDOR_RECEIPT) || defined(WS63_AUDIO_VENDOR_BMIC_INPUT)
                rf_dts_delivery=(uint8_t)(algorithm==1u &&
                    ws63_crypto_task_ac2_delivery_locked(acb,p->generation));
#endif
                memcpy(p->session_key,bytes,sizeof(p->session_key));p->key_seen=1;
            }
            else { memcpy(p->iv_basis,bytes,sizeof(p->iv_basis));p->iv_seen=1; }
        }
    }
    osal_irq_restore(k);
}
void lm_gle_acb_set_iv(unsigned algorithm,uint16_t acb,uint8_t *iv)
{
    capture(algorithm,acb,iv,0);
    native_lm_gle_acb_set_iv(algorithm,acb,iv);
    /* Original setter only mutates the first four bytes, synchronously.
     * Recover its actual link mask without guessing SED frame/ID offsets.
     * Keep this non-secret namespace exclusion separate from the IV basis. */
    unsigned k=osal_irq_lock();ws63_parent_crypto *p=owner;
    if(p && p->acb==acb && !p->fault && p->iv_seen) {
        if(!iv || !ws63_native_llcp_parent_alive(acb,p->generation) ||
           memcmp(p->iv_basis+4,iv+4,4))invalidate(p,AUDIO_E_SECURITY);
        else {
            p->parent_mask=0;
            for(unsigned i=0;i<4;i++)p->parent_mask|=(uint32_t)(p->iv_basis[i]^iv[i])<<(8u*i);
            p->iv_complete=1;
        }
    }
    osal_irq_restore(k);
}
void __wrap_encrypt_set_ccmctr_session_key(unsigned algorithm,uint16_t acb,const uint8_t *key)
{
    capture(algorithm,acb,key,1);
    __real_encrypt_set_ccmctr_session_key(algorithm,acb,key);
}
audio_result ws63_parent_crypto_seal(ws63_parent_crypto *p)
{
    if(!p)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(owner!=p || !p->bound || p->retired)r=AUDIO_E_STATE;
    else if(p->fault)r=p->fault;
    else if(!ws63_native_llcp_parent_alive(p->acb,p->generation))r=invalidate(p,AUDIO_E_STALE);
    else if(!p->key_seen || !p->iv_seen || !p->iv_complete)r=invalidate(p,AUDIO_E_SECURITY);
#ifdef WS63_AUDIO_VENDOR_AC2
    else if(!ac2_enabled(p,sed(p->acb)) || em_get_sed_type(p->acb)!=7)
        r=invalidate(p,AUDIO_E_SECURITY);
#endif
    else p->sealed=1;
    osal_irq_restore(k);return r;
}
void ws63_parent_crypto_invalidate(ws63_parent_crypto *p,audio_result reason)
{
    if(!p)return;
    unsigned k=osal_irq_lock();
    if(p->bound && !p->retired)invalidate(p,reason==AUDIO_OK?AUDIO_E_SECURITY:reason);
    osal_irq_restore(k);
}
audio_result ws63_parent_crypto_retire(ws63_parent_crypto *p)
{
    if(!p)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(p->retired)r=AUDIO_OK;
    else if(p->bound && owner!=p)r=AUDIO_E_STATE;
    else if(p->iso_active)r=AUDIO_E_BUSY;
    else {
        erase(p);if(owner==p)owner=NULL;
        p->bound=0;p->retired=1;
    }
    osal_irq_restore(k);return r;
}
int ws63_parent_crypto_cleared(const ws63_parent_crypto *p)
{
    if(!p)return 0;
    unsigned k=osal_irq_lock(),bits=0;
    for(unsigned i=0;i<sizeof(p->session_key);i++)bits|=p->session_key[i];
    for(unsigned i=0;i<sizeof(p->iv_basis);i++)bits|=p->iv_basis[i];
#ifdef WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE
    bits|=p->identity_cache.valid|p->identity_cache.generation|p->identity_cache.epoch|
        p->identity_cache.id|p->identity_cache.mask|p->identity_cache.acb;
#endif
    int cleared=p->retired && !p->bound && !p->sealed && !p->iso_active && !bits;
    osal_irq_restore(k);return cleared;
}

/* All internal helpers called under IRQ exclusion. Host security lookup is
 * task-only: its linked-list traversal is not an ISR work bound. ISR uses
 * sealed task admission, exact Controller identity and live SED protection. */
static audio_result live_parent(uint16_t acb,uint32_t generation)
{
    ws63_parent_crypto *p=owner;
    if(!p || p->acb!=acb || p->generation!=generation)return AUDIO_E_STALE;
    if(p->fault)return p->fault;
    if(!p->sealed || !p->iv_complete)return AUDIO_E_SECURITY;
    volatile uint16_t *s=sed(acb);
    /* Preserve the original short-circuit/query order. Record the first real
     * predicate, not a later resampling of an already erased parent. */
    uint32_t reason=0;
    if(!ws63_native_llcp_parent_alive(acb,generation))reason=WS63_CRYPTO_PARENT_GONE;
    else if(!s)reason=WS63_CRYPTO_PARENT_SED;
    else if((s[2]&0xf00u)!=0xf00u)reason=WS63_CRYPTO_PARENT_PROTECTION;
#ifdef WS63_AUDIO_VENDOR_AC2
    else if(p->algorithm!=1 || (s[7]&0x3c00u))reason=WS63_CRYPTO_PARENT_PROTECTION;
#endif
    else if(!osal_in_interrupt()) {
        if(gle_sm_link_is_authenticated(acb)!=1)reason=WS63_CRYPTO_PARENT_AUTH;
        else if(gle_sm_link_is_encrypted(acb)!=1)reason=WS63_CRYPTO_PARENT_ENCRYPTION;
    }
    if(reason)return invalidate_reason(p,AUDIO_E_SECURITY,reason);
    return AUDIO_OK;
}
audio_result ws63_parent_crypto_ready(uint16_t acb,uint32_t generation)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r=live_parent(acb,generation);
    osal_irq_restore(k);return r;
}
/* The parent remains FT1. Only the dedicated FT2 follower uses the 64-bit
 * sequence selected by both child PHY fields. Keep the validated public
 * identity separate from the vendor setter representation. */
static audio_result selected_identity(uint32_t id,uint32_t *mask,uint32_t *upper)
{
#ifdef WS63_AUDIO_VENDOR_FT2
#if !defined(WS63_AUDIO_VENDOR_BMIC_INPUT) || defined(WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE)
#error "FT2 requires the pinned stock follower and a full live identity check"
#endif
    enum { frame=1 };
#else
    enum { frame=0 };
#endif
    uint32_t words[2];audio_result r=audio_iob_syncword_encode_validated(id,frame,words);
    if(!id || r!=AUDIO_OK)return AUDIO_E_UNSUPPORTED;
    if(upper)*upper=words[1];
    *mask=words[0];return AUDIO_OK;
}
static audio_result identity(uint32_t id,uint32_t *mask)
{
    return selected_identity(id,mask,NULL);
}
static int child_sync_matches(const volatile uint16_t *s,uint32_t id,uint32_t mask,uint32_t upper)
{
#ifdef WS63_AUDIO_VENDOR_FT2
    /* +6/+8 remain the legacy layout witness. Do not apply FT1 PID
     * admissibility to an FT2 sequence. +182/+184 and +178/+180 are
     * the low and high halves selected for FT2. */
    uint32_t legacy[2];
    return (s[84]&0xc00u)==0x800u && (s[77]&0xe000u)==0x4000u &&
        s[91]==(uint16_t)mask && s[92]==(uint16_t)(mask>>16) &&
        s[89]==(uint16_t)upper && s[90]==(uint16_t)(upper>>16) &&
        audio_iob_syncword_encode(id,0,legacy)==AUDIO_OK &&
        s[3]==(uint16_t)legacy[0] && s[4]==(uint16_t)(legacy[0]>>16);
#else
    (void)id;(void)upper;
    return s[3]==(uint16_t)mask && s[4]==(uint16_t)(mask>>16);
#endif
}
audio_result ws63_parent_crypto_reserve_iob(uint16_t acb,uint32_t gen,uint32_t epoch,
    uint32_t proposed,uint32_t *id)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!id || !epoch || proposed>0xffffffu)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=live_parent(acb,gen);ws63_parent_crypto *p=owner;
    if(r==AUDIO_OK && p->iso_active)r=AUDIO_E_BUSY;
    if(r==AUDIO_OK && epoch<p->claim_epoch)r=AUDIO_E_STALE;
    if(r==AUDIO_OK && epoch==p->claim_epoch) {
        if(p->claim_installed)r=AUDIO_E_STATE;
        else if(!p->claim_id || (proposed && proposed!=p->claim_id))r=AUDIO_E_STALE;
        else *id=p->claim_id;
    } else if(r==AUDIO_OK) {
        uint32_t candidate=proposed,mask=0;
        if(proposed && proposed<=p->last_id)r=AUDIO_E_SECURITY;
        if(!proposed) {
            /* Fixed work bound, with monotone burn even across BUSY retries. */
            r=AUDIO_E_BUSY;
            for(unsigned i=0;i<64 && p->last_id<0xffffffu;i++) {
                candidate=++p->last_id;
                if(identity(candidate,&mask)==AUDIO_OK && mask!=p->parent_mask) { r=AUDIO_OK;break; }
            }
            if(r!=AUDIO_OK && p->last_id==0xffffffu)r=AUDIO_E_RESOURCE;
        } else if(r==AUDIO_OK) {
            r=identity(candidate,&mask);
            if(r==AUDIO_OK && mask==p->parent_mask)r=AUDIO_E_SECURITY;
        }
        if(r==AUDIO_OK) {
            p->last_id=candidate;p->claim_id=candidate;p->claim_epoch=epoch;p->claim_installed=0;*id=candidate;
        }
    }
    osal_irq_restore(k);return r;
}
#ifdef WS63_AUDIO_VENDOR_INSTALL_CHECK
#if !defined(WS63_AUDIO_NATIVE_TEST) && (!defined(WS63_AUDIO_VENDOR_B2_MAP) || !defined(WS63_AUDIO_PCM_SECURE))
#error "Install readback is limited to the protected B2_MAP follower"
#endif
/* The paired 309 ROM setter at 0x138f1e stores four little-endian halfwords
 * starting at SED+54. Only the validated owner may check them, under the
 * existing lock. Fixed access count, no key reads, register copies or writes.
 * The result says nothing about inputs used inside the radio engine. */
static __attribute__((noinline)) int ws63_child_install_matches(const ws63_parent_crypto *p,
    const volatile uint16_t *s,uint32_t mask)
{
    uint32_t different=0;
    for(unsigned i=0;i<4;i++) {
        uint32_t basis=(uint32_t)p->iv_basis[2*i] | ((uint32_t)p->iv_basis[2*i+1]<<8);
        different|=(uint32_t)s[27+i]^basis^(mask&0xffffu);
        mask>>=16;
    }
    return different==0;
}
#if defined(WS63_AUDIO_VENDOR_PARENT_IV) || defined(WS63_AUDIO_VENDOR_BMIC_INPUT)
/* Fixed GFSK fixture only. The parent's public selector and the actual
 * four installed halfwords must match this authenticated epoch. Do not
 * derive from the child ID, change either sync word, or copy any counters. */
static int parent_input_current(const ws63_parent_crypto *p,const volatile uint16_t *s)
{
    return s && !(s[84]&0xc00u) && !(s[77]&0x6000u) &&
        (s[2]&0xf00u)==0xf00u && p->parent_mask && p->parent_mask!=UINT32_MAX &&
        s[3]==(uint16_t)p->parent_mask && s[4]==(uint16_t)(p->parent_mask>>16) &&
        ws63_child_install_matches(p,s,p->parent_mask);
}
#endif
#ifdef WS63_AUDIO_VENDOR_BMIC_INPUT
/* bmic 79ff4ed4, 0x54ac4. Its setter takes the parent table representation.
 * WS63 retains the authenticated callback representation, so adapt it once
 * at this boundary only. Never read key slots or mutate the parent input.
 * Both setters are injective for the pinned 16-byte dispatch. Require a
 * distinct installation on the two links before touching the child.
 * This ABI is not a KDF or a policy for standard WS63 connections. */
static __attribute__((noinline)) int ws63_bmic_distinct_input(const ws63_parent_crypto *p)
{
    uint32_t different=0;
    _Static_assert(sizeof(p->session_key)==16, "bmic AC2 setter size");
    for(unsigned i=0;i<16;++i)
        different|=(uint32_t)(p->session_key[i]^p->session_key[15u-i]);
    return different!=0;
}
static __attribute__((noinline)) void ws63_bmic_setter_args(const ws63_parent_crypto *p,
    uint8_t arg[16],uint8_t iv[8])
{
    for(unsigned i=0;i<16;++i)arg[i]=p->session_key[15u-i];
    for(unsigned i=0;i<8;++i)iv[i]=p->iv_basis[i];
    for(unsigned i=0;i<4;++i)iv[i]^=(uint8_t)(p->parent_mask>>(8u*i));
}
#endif
#ifdef WS63_AUDIO_VENDOR_PARENT_IV
static __attribute__((noinline)) void ws63_copy_parent_input(const volatile uint16_t *parent,uint8_t iv[8])
{
    for(unsigned i=0;i<4;i++) {
        uint16_t word=parent[27+i];
        iv[i*2]=(uint8_t)word;iv[i*2+1]=(uint8_t)(word>>8);
    }
}
#endif
#ifdef WS63_AUDIO_VENDOR_LINK_CHECK
/* Task only, under the existing live ownership check. The paired 309
 * native_lm_gle_acb_set_iv selects +182 when either two-bit selector is 2,
 * otherwise +6. Reconstruct the current selector, then check it against
 * the original setter's mutation. Never export the mutation or read a key.
 * This is evidence only. Retain the existing child fail-closed checks. */
static __attribute__((noinline)) void ws63_link_setup_sample(ws63_parent_crypto *p,
    const volatile uint16_t *child,int matched)
{
    ws63_parent_crypto_observation *o=&p->observation;
    const volatile uint16_t *parent=sed(p->acb);
    count(o,&o->link_checks);
    if(!parent || parent==child) {
        count(o,&o->link_unreadable);return;
    }
    uint16_t pc=parent[2],cc=child[2];
    uint8_t pt=(uint8_t)((parent[84]>>10)&3u),pr=(uint8_t)((parent[77]>>13)&3u);
    uint8_t ct=(uint8_t)((child[84]>>10)&3u),cr=(uint8_t)((child[77]>>13)&3u);
    const unsigned offset=(pt==2u || pr==2u)?91u:3u;
    uint32_t word=parent[offset];
    word|=(uint32_t)parent[offset+1]<<16;
#ifdef WS63_AUDIO_VENDOR_FT2
    const unsigned child_offset=91u;
#else
    const unsigned child_offset=3u;
#endif
    uint32_t sync=child[child_offset];
    sync|=(uint32_t)child[child_offset+1]<<16;
    if(!word || word==UINT32_MAX || !sync || sync==UINT32_MAX || (pc&cc&0xf00u)!=0xf00u) {
        count(o,&o->link_unreadable);return;
    }
    if(o->link_checks-o->link_unreadable==1) {
        o->parent_sync=word;o->child_sync=sync;
        o->parent_control=pc;o->child_control=cc;
        o->parent_sel168=pt;o->parent_sel154=pr;
        o->child_sel168=ct;o->child_sel154=cr;
    } else if(o->parent_sync!=word || o->child_sync!=sync ||
              o->parent_control!=pc || o->child_control!=cc ||
              o->parent_sel168!=pt || o->parent_sel154!=pr ||
              o->child_sel168!=ct || o->child_sel154!=cr)count(o,&o->link_changed);
    if(p->parent_mask==word)count(o,&o->selector_match);
    if(ws63_child_install_matches(p,parent,word))count(o,&o->parent_match);
    if(matched)count(o,&o->child_match);
}
#endif
#endif
#ifdef WS63_AUDIO_PCM_GFSK2M_AC1
/* Called under the owner's lock only after a successful parent and child
 * check. Record the installation and task observations independently of the
 * existing first-TX/RX SED envelopes. No extra ISR reads or register writes. */
static void observe_selectors(ws63_parent_crypto_observation *o,const volatile uint16_t *child)
{
    const volatile uint16_t *parent=sed(o->acb);
    uint16_t a=parent?parent[7]&0x3c00u:UINT16_MAX, b=child[7]&0x3c00u;
    if(!o->selector_checks) {o->parent_selector=a;o->child_selector=b;}
    count(o,&o->selector_checks);
    if(!parent || a!=0x1400u || b!=0x1400u ||
       (parent[7]&0x3c00u)!=a || (child[7]&0x3c00u)!=b)count(o,&o->selector_diffs);
}
#endif
audio_result ws63_parent_crypto_install_iob(uint16_t acb,uint32_t gen,uint32_t epoch,
    uint32_t id,uint16_t iob,uint8_t role)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(role>1 || iob==acb || !epoch)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=live_parent(acb,gen);ws63_parent_crypto *p=owner;
    volatile uint16_t *s=sed(iob);void *env=s?evt_task_comm_env_get(iob):NULL;uint32_t mask=0;
    ws63_parent_crypto_observation *o=p && p->acb==acb && p->generation==gen?&p->observation:NULL;
    if(o)count(o,&o->attempted);
    if(r==AUDIO_OK && (p->claim_epoch!=epoch || p->claim_id!=id))r=AUDIO_E_STALE;
    if(r==AUDIO_OK && p->iso_active)r=AUDIO_E_BUSY;
    if(r==AUDIO_OK && p->claim_installed)r=AUDIO_E_STATE;
    uint32_t upper=0;
    if(r==AUDIO_OK)r=selected_identity(id,&mask,&upper);
#ifdef WS63_AUDIO_VENDOR_IV_LAST
    /* Only the authenticated T constructor. Repeat the reservation exclusion
     * at use, before any write, even if the grant was already checked. */
    if(r==AUDIO_OK && (role!=1 || mask==p->parent_mask))r=AUDIO_E_SECURITY;
#endif
    if(r==AUDIO_OK && (!s || !env || em_get_sed_type(iob)!=9 ||
       (s[0]&31u)!=(role?5u:4u) || (s[2]&0xf00u) ||
       !child_sync_matches(s,id,mask,upper) ||
       s[32] || s[33] || (s[34]&127u) || s[35] || s[36] || (s[37]&127u)))r=AUDIO_E_SECURITY;
#ifdef WS63_AUDIO_VENDOR_PARENT_IV
    const volatile uint16_t *parent=sed(acb);
    if(r==AUDIO_OK && (parent_trial_used || epoch!=1 || parent==s ||
       !parent_input_current(p,parent) || (s[84]&0xc00u) || (s[77]&0x6000u)))r=AUDIO_E_SECURITY;
#endif
#ifdef WS63_AUDIO_VENDOR_BMIC_INPUT
    const volatile uint16_t *parent=sed(acb);
    if(r==AUDIO_OK && (bmic_installed_once || !rf_dts_delivery || acb!=0 || gen!=1 || epoch!=1 ||
       iob!=1 || role!=1 || parent==s || em_get_sed_type(acb)!=7 || !ac2_enabled(p,parent) ||
       !parent_input_current(p,parent) ||
#ifndef WS63_AUDIO_VENDOR_FT2
       (s[84]&0xc00u) || (s[77]&0x6000u) ||
#endif
       !ws63_bmic_distinct_input(p)))r=AUDIO_E_SECURITY;
#endif
    if(r==AUDIO_OK) {
        /* Ownership precedes writes. Never reset a live counter on retries. */
        p->iso_active=1;p->claim_installed=1;p->iso_handle=iob;p->iso_env=env;
#ifdef WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE
        /* selected_identity() above independently validates/encodes THIS installation.
         * Publish only with the same protected ownership commit, before writes;
         * a partial failure retains ownership but invalidate() erases cache. */
        p->identity_cache=(ws63_crypto_identity_cache){.generation=gen,.epoch=epoch,.id=id,
            .mask=mask,.acb=acb,.valid=1};
        count(o,&o->cache_installs);
#endif
        o->epoch=epoch;o->id=id;o->iob=iob;o->role=role;o->counters_zero=1;
        o->parent_protection=0xf00u; /* live_parent just verified these exact bits */
        uint8_t iv[8];
#ifdef WS63_AUDIO_VENDOR_PARENT_IV
        parent_trial_used=1;
        ws63_copy_parent_input(parent,iv);
#elif defined(WS63_AUDIO_VENDOR_BMIC_INPUT)
        _Alignas(4) uint8_t arg[16];
        bmic_installed_once=1;
        ws63_bmic_setter_args(p,arg,iv);
#else
        for(unsigned i=0;i<8;i++)iv[i]=p->iv_basis[i];
        for(unsigned i=0;i<4;i++)iv[i]^=(uint8_t)(mask>>(8u*i));
#endif
#ifdef WS63_AUDIO_VENDOR_IV_LAST
        /* Mirror the bmic enable/key/vector call order only. This child has
         * never been scheduled. Keep the same per-link vector, one enable,
         * both protections and the post-write checks before publication.
         * Do not call the vendor default initializer or reset counters. */
        encrypt_enable_ccmctr_enc(p->algorithm,0,iob,1,1);
#endif
#ifdef WS63_AUDIO_PCM_WRONG_KEY_ROLE
        if(role==WS63_AUDIO_PCM_WRONG_KEY_ROLE) {
            /* Explicit negative test only: corrupt the child's installation
             * copy. Never alter the captured parent or its installed key. */
            uint8_t bad_key[16];memcpy(bad_key,p->session_key,sizeof(bad_key));bad_key[0]^=1u;
            __real_encrypt_set_ccmctr_session_key(p->algorithm,iob,bad_key);
            volatile uint8_t *wipe=bad_key;for(unsigned i=0;i<sizeof(bad_key);i++)wipe[i]=0;
            if(wrong_key_installs!=UINT32_MAX)++wrong_key_installs;
        } else
#endif
#ifdef WS63_AUDIO_VENDOR_BMIC_INPUT
        __real_encrypt_set_ccmctr_session_key(p->algorithm,iob,arg);
        volatile uint8_t *erase_arg=arg;
        for(unsigned i=0;i<sizeof(arg);++i)erase_arg[i]=0;
#else
        __real_encrypt_set_ccmctr_session_key(p->algorithm,iob,p->session_key);
#endif
        encrypt_set_ccmctr_initial_vector(p->algorithm,iob,iv);
#ifndef WS63_AUDIO_VENDOR_IV_LAST
        encrypt_enable_ccmctr_enc(p->algorithm,0,iob,1,1);
#endif
        volatile uint8_t *v=iv;for(unsigned i=0;i<8;i++)v[i]=0;
        o->child_protection=s[2]&0xf00u;
        if(o->child_protection!=0xf00u)r=invalidate(p,AUDIO_E_SECURITY);
#ifdef WS63_AUDIO_VENDOR_INSTALL_CHECK
        else {
            count(o,&o->setup_checked);
#if defined(WS63_AUDIO_VENDOR_PARENT_IV) || defined(WS63_AUDIO_VENDOR_BMIC_INPUT)
            int matched=ws63_child_install_matches(p,s,p->parent_mask) && parent_input_current(p,parent);
#else
            int matched=ws63_child_install_matches(p,s,mask);
#endif
#ifdef WS63_AUDIO_VENDOR_LINK_CHECK
            ws63_link_setup_sample(p,s,matched);
#endif
            if(matched)count(o,&o->setup_matched);
            else r=invalidate_reason(p,AUDIO_E_SECURITY,WS63_CRYPTO_CHILD_READBACK);
        }
#endif
#ifdef WS63_AUDIO_VENDOR_AC2
        if(r==AUDIO_OK && (!ac2_enabled(p,sed(acb)) || !ac2_enabled(p,s) ||
#ifdef WS63_AUDIO_VENDOR_FT2
           !child_sync_matches(s,id,mask,upper) ||
#endif
           em_get_sed_type(acb)!=7 || em_get_sed_type(iob)!=9 || (s[0]&31u)!=5u ||
           evt_task_comm_env_get(iob)!=env))
            r=invalidate_reason(p,AUDIO_E_SECURITY,WS63_CRYPTO_CHILD_READBACK);
#endif
        if(r==AUDIO_OK)count(o,&o->installed);
#ifdef WS63_AUDIO_VENDOR_RECEIPT
        if(r==AUDIO_OK && gen==1 && epoch==1 && role==1 && iob==1 &&
           mask!=p->parent_mask && o->installed==1)rf_sync=mask;
#endif
#ifdef WS63_AUDIO_PCM_GFSK2M_AC1
        if(r==AUDIO_OK)observe_selectors(o,s);
#endif
    }
    if(o)o->install_result=r;
#ifdef WS63_AUDIO_VENDOR_CCM_SELECTOR
    if(r==AUDIO_OK)selector_install(o);
#endif
    osal_irq_restore(k);return r;
}
audio_result ws63_parent_crypto_iob_live(uint16_t acb,uint32_t gen,uint32_t epoch,
    uint32_t id,uint16_t iob)
{
    unsigned k=osal_irq_lock();audio_result r=live_parent(acb,gen);ws63_parent_crypto *p=owner;
    volatile uint16_t *s=sed(iob);uint32_t mask=0,upper=0;
    uint32_t reason=r==AUDIO_OK?0u:WS63_CRYPTO_LIVE_PARENT;
#ifdef WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE
    unsigned cache_class=3;
    if(r==AUDIO_OK) {
        if(id && id==p->claim_id) {
            r=installed_identity(p,acb,gen,epoch,id,&mask);
            if(r!=AUDIO_OK)reason=WS63_CRYPTO_LIVE_CACHE;
            if(r==AUDIO_OK)cache_class=1;
        } else {
            /* Preserve the legacy unsupported/invalid-ID error path. A foreign
             * ID never receives the cached mask, even if otherwise well formed. */
            r=identity(id,&mask);cache_class=2;
            if(r!=AUDIO_OK)reason=WS63_CRYPTO_LIVE_IDENTITY;
        }
    }
#else
    if(r==AUDIO_OK) { r=selected_identity(id,&mask,&upper);if(r!=AUDIO_OK)reason=WS63_CRYPTO_LIVE_IDENTITY; }
#endif
    if(r==AUDIO_OK) {
        if(!p->iso_active)reason=WS63_CRYPTO_CHILD_INACTIVE;
        else if(p->iso_handle!=iob)reason=WS63_CRYPTO_CHILD_HANDLE;
        else if(p->claim_epoch!=epoch)reason=WS63_CRYPTO_CHILD_EPOCH;
        else if(p->claim_id!=id)reason=WS63_CRYPTO_CHILD_ID;
        else if(!s)reason=WS63_CRYPTO_CHILD_SED;
        else if(!p->iso_env)reason=WS63_CRYPTO_CHILD_ENV;
        else if(evt_task_comm_env_get(iob)!=p->iso_env)reason=WS63_CRYPTO_CHILD_ENV_CHANGED;
        else if(em_get_sed_type(iob)!=9)reason=WS63_CRYPTO_CHILD_TYPE;
        else if((s[2]&0xf00u)!=0xf00u)reason=WS63_CRYPTO_CHILD_PROTECTION;
#ifdef WS63_AUDIO_VENDOR_AC2
        else if((s[7]&0x3c00u) || (s[0]&31u)!=5u)reason=WS63_CRYPTO_CHILD_PROTECTION;
#endif
        else if(!child_sync_matches(s,id,mask,upper))reason=WS63_CRYPTO_CHILD_SYNCWORD;
#ifdef WS63_AUDIO_VENDOR_INSTALL_CHECK
        else if(!osal_in_interrupt()) {
            ws63_parent_crypto_observation *o=&p->observation;
#if defined(WS63_AUDIO_VENDOR_PARENT_IV) || defined(WS63_AUDIO_VENDOR_BMIC_INPUT)
            int matched=ws63_child_install_matches(p,s,p->parent_mask) && parent_input_current(p,sed(acb));
#else
            int matched=ws63_child_install_matches(p,s,mask);
#endif
#ifdef WS63_AUDIO_VENDOR_LINK_CHECK
            ws63_link_setup_sample(p,s,matched);
#endif
            o->last_sample_us=uapi_tcxo_get_us();
            if(!o->task_sampled)o->first_sample_us=o->last_sample_us;
            count(o,&o->task_sampled);
            if(!matched) {
                count(o,&o->task_mismatch);
                reason=WS63_CRYPTO_CHILD_READBACK;
                (void)invalidate_reason(p,AUDIO_E_SECURITY,reason);
            }
        }
#endif
        if(reason)r=AUDIO_E_SECURITY;
    }
    if(p && p->acb==acb && p->generation==gen) {
        ws63_parent_crypto_observation *o=&p->observation;
        count(o,osal_in_interrupt()?&o->isr_checks:&o->task_checks);
#ifdef WS63_AUDIO_PCM_GFSK2M_AC1
        if(r==AUDIO_OK && !osal_in_interrupt())observe_selectors(o,s);
#endif
#ifdef WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE
        count(o,cache_class==1?&o->cache_hits:cache_class==2?&o->cache_misses:&o->cache_rejected);
#endif
        if(r!=AUDIO_OK) {
            count(o,&o->live_failures);
            if(!o->first_live_failure) {
                o->first_live_failure=r;o->first_live_reason=reason;
                o->first_live_origin=o->first_invalidation_reason;
                o->first_live_irq=(uint8_t)(osal_in_interrupt()!=0);
                o->first_live_us=uapi_tcxo_get_us(); /* one bounded failure-only sample */
            }
        }
    }
    osal_irq_restore(k);return r;
}
audio_result ws63_parent_crypto_retire_iob(uint16_t acb,uint32_t gen,uint32_t epoch,uint16_t iob)
{
    unsigned k=osal_irq_lock();ws63_parent_crypto *p=owner;audio_result r=AUDIO_OK;
    if(!p || p->acb!=acb || p->generation!=gen || p->claim_epoch!=epoch ||
       !p->iso_active || p->iso_handle!=iob)r=AUDIO_E_STALE;
    else if(evt_task_comm_env_get(iob) || lm_comm_get_desc_env(iob))r=AUDIO_E_BUSY;
    else {
        p->iso_active=0;p->iso_env=NULL;count(&p->observation,&p->observation.retired);
#ifdef WS63_AUDIO_VENDOR_CCM_SELECTOR
        if(selector.mask && selector.generation==gen && selector.epoch==epoch &&
           selector.acb==acb && selector.iob==iob)selector_closed=1;
#endif
#ifdef WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE
        identity_clear(p);
#endif
    }
    osal_irq_restore(k);return r;
}

int ws63_parent_crypto_iob_owned(uint16_t acb,uint32_t gen,uint32_t epoch,uint16_t iob)
{
    unsigned k=osal_irq_lock();const ws63_parent_crypto *p=owner;
    int held=p && p->acb==acb && p->generation==gen && p->claim_epoch==epoch &&
        p->iso_active && p->iso_handle==iob;
    osal_irq_restore(k);return held;
}

#ifdef WS63_AUDIO_VENDOR_RECEIPT
/* Keep transient diagnostic material inside this translation unit. */
#include "ws63_rf_owner_private.h"
#endif
