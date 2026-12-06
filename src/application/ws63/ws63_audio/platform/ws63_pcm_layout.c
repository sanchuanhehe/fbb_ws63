#include "ws63_pcm_layout.h"
#include "soc_osal.h"
#include "ws63_retired_output.h"
#if defined(WS63_AUDIO_PCM_TX_PREFIX_MARKER) || defined(WS63_AUDIO_PCM_TX_BLOCK_START)
#include "ws63_native_tx.h"
#endif
#ifdef WS63_AUDIO_PCM_WRONG_KEY_ROLE
#include "ws63_parent_crypto.h"
#endif

typedef struct {
    ws63_pcm_layout_meta meta;
    uint16_t extent;
    uint8_t captured,data[WS63_LAYOUT_CAPACITY];
} sample;
static sample samples[2];
static uint8_t sealed;
/* Cold task outlet only. One complete record per synchronous printk avoids
 * interleaving between header/individual hex-byte/trailer calls. It does not
 * establish UART/DMA atomicity or make console output nonblocking. The local
 * text is borrowed only through printk return; no shared scratch or payload
 * ownership changes, and the public reporter seals before any output. */
static __attribute__((noinline)) void pcm_record_data(const char *tag,unsigned kind,
    const uint8_t *p,unsigned n)
{
    static const char digits[]="0123456789abcdef";
    char text[65];
    for(unsigned i=0;i<n;i+=32u) {
        unsigned count=n-i;if(count>32u)count=32u;
        for(unsigned j=0;j<count;j++) {
            unsigned value=p[i+j];text[2u*j]=digits[value>>4];text[2u*j+1u]=digits[value&15u];
        }
        text[2u*count]='\0';
        osal_printk("[AUDIOPCM] %s_DATA kind=%u offset=%u hex=%s irq=0\r\n",tag,kind,i,text);
    }
}
#ifdef WS63_AUDIO_PCM_TX_ENVELOPE
#include "tcxo.h"
static struct {
    ws63_pcm_envelope_meta meta;
    uint64_t begin_us,end_us,installed_begin_us,installed_end_us;
    int native_result;
    uint16_t callback_event,env_event,head_before,head_after;
    uint8_t used,valid,installed,reason,prefix_size;
    uint8_t node[8],prefix[2][8],edge[2][16],pd[2][28],sed[196];
#ifdef WS63_AUDIO_PCM_TX_BLOCK_START
    struct {uint16_t index,frame,original,before,restored;} freed[2];
    uint8_t freed_count,freed_invalid,freed_overflow;
#endif
} envelope;
static uint16_t word(const uint8_t *p) { return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
static void bytes(uint8_t *out,const volatile uint8_t *in,size_t n)
{ for(size_t i=0;i<n;i++)out[i]=in[i]; }
int ws63_pcm_envelope_wanted(void) { return !sealed && !envelope.used; }
static int envelope_geometry(const ws63_pcm_envelope_meta *m,const uint8_t *node)
{
    if(!m || !node || !m->generation || !m->ticket || !m->length || m->length>640 ||
       m->em_size>65536u || m->stride<6 || m->block>m->em_size ||
       m->em_size-m->block<m->stride || m->original!=(uint32_t)m->block+2u ||
#ifdef WS63_AUDIO_PCM_TX_BLOCK_START
       m->offset!=m->block || (m->block&3u) || (m->stride&3u) ||
#else
       m->offset<m->original || (uint32_t)m->offset-m->original>3u ||
#endif
       m->offset>(uint32_t)m->block+m->stride ||
       m->capacity!=(uint32_t)m->block+m->stride-m->offset ||
       (uint32_t)m->length+4u>m->capacity || word(node+4)!=m->offset ||
       (node[7]&7u)!=1u || m->pd>m->em_size || m->em_size-m->pd<28u ||
       m->sed>m->em_size || m->em_size-m->sed<196u)return 0;
    /* Descriptor, SED and this owned block must be disjoint. */
    if((m->pd<(uint32_t)m->block+m->stride && m->block<(uint32_t)m->pd+28u) ||
       (m->sed<(uint32_t)m->block+m->stride && m->block<(uint32_t)m->sed+196u) ||
       (m->pd<(uint32_t)m->sed+196u && m->sed<(uint32_t)m->pd+28u))return 0;
    return 1;
}
void ws63_pcm_envelope_begin(const ws63_pcm_envelope_meta *m,const volatile uint8_t *em,
    const uint8_t *node,uint64_t now)
{
    if(!ws63_pcm_envelope_wanted())return;
    envelope.used=1;envelope.begin_us=now;
    if(!em || !envelope_geometry(m,node)) { envelope.reason=3;return; }
    envelope.meta=*m;envelope.valid=1;
    unsigned prefix=(unsigned)m->offset-m->block;if(prefix>8u)prefix=8u;
    envelope.prefix_size=(uint8_t)prefix;
    bytes(envelope.node,node,8);bytes(envelope.pd[0],em+m->pd,28);
    bytes(envelope.prefix[0],em+m->offset-prefix,prefix);
    size_t edge=m->length<8u?m->length:8u;
    bytes(envelope.edge[0],em+m->offset,edge);
    bytes(envelope.edge[0]+8,em+m->offset+m->length-edge,edge);
    envelope.end_us=uapi_tcxo_get_us();
}
int ws63_pcm_envelope_pending(uint16_t handle,uint32_t generation,uint32_t *ticket)
{
    if(sealed || !envelope.valid || envelope.installed || envelope.meta.handle!=handle ||
       envelope.meta.generation!=generation || !ticket)return 0;
    *ticket=envelope.meta.ticket;return 1;
}
int ws63_pcm_envelope_bounds(uint32_t em_size,uint32_t block,uint16_t stride,
    uint16_t original,uint16_t offset,uint16_t capacity,uint32_t pd,uint32_t sed)
{
    const ws63_pcm_envelope_meta *m=&envelope.meta;
    return envelope.valid && m->em_size==em_size && m->block==block && m->stride==stride &&
        m->original==original && m->offset==offset && m->capacity==capacity && m->pd==pd && m->sed==sed;
}
void ws63_pcm_envelope_installed(unsigned reason,const volatile uint8_t *em,
    uint16_t event,uint16_t env_event,int result,uint64_t begin)
{
    if(sealed || !envelope.valid || envelope.installed)return;
    envelope.installed=1;envelope.reason=(uint8_t)reason;
    envelope.callback_event=event;envelope.env_event=env_event;envelope.native_result=result;
    envelope.installed_begin_us=begin;
    if(!reason && em) {
        const ws63_pcm_envelope_meta *m=&envelope.meta;
        envelope.head_before=(uint16_t)(em[m->sed+22u]|((uint16_t)em[m->sed+23u]<<8));
        bytes(envelope.pd[1],em+m->pd,28);
        /* Pinned ROM key setter@138f5a -> SED38..53; IV@138f1e ->54..61.
         * Do not even read those bytes into the diagnostic record. The saved
         *196B address layout explicitly marks this24B hole, never raw keys. */
        for(unsigned i=0;i<196u;i++)envelope.sed[i]=i>=38u && i<62u?0:em[m->sed+i];
        bytes(envelope.prefix[1],em+m->offset-envelope.prefix_size,envelope.prefix_size);
        size_t edge=m->length<8u?m->length:8u;
        bytes(envelope.edge[1],em+m->offset,edge);
        bytes(envelope.edge[1]+8,em+m->offset+m->length-edge,edge);
        envelope.head_after=(uint16_t)(em[m->sed+22u]|((uint16_t)em[m->sed+23u]<<8));
    } else if(!reason)envelope.reason=2;
    envelope.installed_end_us=uapi_tcxo_get_us();
}
static void envelope_data(unsigned kind,const uint8_t *p,unsigned n)
{
    pcm_record_data("TX_ENVELOPE",kind,p,n);
}
#ifdef WS63_AUDIO_PCM_TX_BLOCK_START
void ws63_pcm_envelope_buffer_freed(uint16_t handle,uint32_t generation,uint16_t index,
    uint16_t frame,uint16_t original,uint16_t before,uint16_t restored)
{
    if(sealed || !envelope.valid)return;
    if(osal_in_interrupt() || handle!=envelope.meta.handle || generation!=envelope.meta.generation) {
        envelope.freed_invalid=1;return;
    }
    if(envelope.freed_count==2) {envelope.freed_overflow=1;return;}
    for(unsigned i=0;i<envelope.freed_count;i++)if(envelope.freed[i].index==index)envelope.freed_invalid=1;
    unsigned n=envelope.freed_count++;
    envelope.freed[n].index=index;envelope.freed[n].frame=frame;envelope.freed[n].original=original;
    envelope.freed[n].before=before;envelope.freed[n].restored=restored;
    if((frame&3u) || (uint32_t)frame+2u!=original || before!=frame || restored!=original)envelope.freed_invalid=1;
}
#endif
static __attribute__((noinline)) void envelope_report(void)
{
    const ws63_pcm_envelope_meta *m=&envelope.meta;
    osal_printk("[AUDIOPCM] TX_ENVELOPE_SCOPE version=1 capacity=1 first_tx=1 used=%u valid=%u installed=%u reason=%u overflow=0 sed_redact_begin=38 sed_redact_end=62 irq=0\r\n",
        envelope.used,envelope.valid,envelope.installed,envelope.reason);
    if(!envelope.valid)return;
#ifdef WS63_AUDIO_PCM_TX_BLOCK_START
    osal_printk("[AUDIOPCM] TX_STORAGE_RESTORED version=1 generation=%u handle=%u count=%u capacity=2 invalid=%u overflow=%u free_returned=1 irq=0\r\n",
        m->generation,m->handle,envelope.freed_count,envelope.freed_invalid,envelope.freed_overflow);
    for(unsigned i=0;i<envelope.freed_count;i++)
        osal_printk("[AUDIOPCM] TX_STORAGE_RESTORE slot=%u index=%u frame=%u original=%u before=%u restored=%u irq=0\r\n",
            i,envelope.freed[i].index,envelope.freed[i].frame,envelope.freed[i].original,envelope.freed[i].before,envelope.freed[i].restored);
#endif
    osal_printk("[AUDIOPCM] TX_ENVELOPE_OWNER generation=%u source_generation=%u ticket=%u handle=%u index=%u counter=%llu length=%u role=%u env264=%u env265=%u new_packets=%u irq=0\r\n",
        m->generation,m->source_generation,m->ticket,m->handle,m->index,(unsigned long long)m->counter,
        m->length,m->role,m->env264,m->env265,m->new_packets);
    osal_printk("[AUDIOPCM] TX_ENVELOPE_MEMORY em_size=%u block=%u stride=%u original=%u offset=%u capacity=%u pd=%u sed=%u prefix=%u irq=0\r\n",
        m->em_size,m->block,m->stride,m->original,m->offset,m->capacity,m->pd,m->sed,envelope.prefix_size);
    osal_printk("[AUDIOPCM] TX_ENVELOPE_TIME generated=%llu accepted=%llu programmed=%llu begin=%llu end=%llu installed_begin=%llu installed_end=%llu callback_event=%u env_event=%u native_result=%d head_before=%u head_after=%u irq=0\r\n",
        (unsigned long long)m->generated_us,(unsigned long long)m->accepted_us,(unsigned long long)m->programmed_us,
        (unsigned long long)envelope.begin_us,(unsigned long long)envelope.end_us,
        (unsigned long long)envelope.installed_begin_us,(unsigned long long)envelope.installed_end_us,
        envelope.callback_event,envelope.env_event,envelope.native_result,envelope.head_before,envelope.head_after);
    envelope_data(0,envelope.node,8);envelope_data(1,envelope.prefix[0],envelope.prefix_size);
    envelope_data(2,envelope.pd[0],28);envelope_data(3,envelope.edge[0],16);
    if(envelope.installed && !envelope.reason) {
        envelope_data(4,envelope.prefix[1],envelope.prefix_size);envelope_data(5,envelope.pd[1],28);
        envelope_data(6,envelope.edge[1],16);envelope_data(7,envelope.sed,196);
    }
}
#endif

#ifdef WS63_AUDIO_PCM_RX_ENVELOPE
static struct {
    ws63_pcm_rx_envelope_meta meta;
    uint64_t begin_us,end_us;
    uint16_t status_before,status_after;
    uint8_t used,valid,reason,pd[72],sed[196];
} rx_envelope;
static uint16_t rx_word(const volatile uint8_t *p)
{ return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
typedef struct {
    uint64_t counter,begin_us,end_us;
    uint32_t generation,epoch;
    uint16_t handle,index,event,sed_group,control,length,raw_length,status,word14;
    uint8_t role,valid;
} rx_identity_record;
static struct {
    rx_identity_record rows[8];
    uint32_t seen,filtered,duplicate,foreign,invalid,overflow;
    uint8_t used,saturated;
} rx_identity;
static void rx_identity_count(uint32_t *p)
{ if(*p!=UINT32_MAX)++*p;else rx_identity.saturated=1; }
__attribute__((noinline)) void ws63_pcm_rx_identity_capture(const ws63_pcm_layout_meta *m,
    uint16_t sed_group,uint8_t role,uint8_t known,const volatile uint8_t *pd,size_t available)
{
    if(sealed)return;
    rx_identity_count(&rx_identity.seen);
    if(!m || !pd || available<72 || (uintptr_t)pd>UINTPTR_MAX-72u || !m->generation || !m->epoch ||
       !m->length || m->length>640 || m->counter>=(UINT64_C(1)<<39) || role>1 || known!=1) {
        rx_identity_count(&rx_identity.invalid);return;
    }
    const rx_identity_record *first=&rx_identity.rows[0];
    if(rx_identity.used && (m->generation!=first->generation || m->epoch!=first->epoch ||
       m->handle!=first->handle || role!=first->role)) { rx_identity_count(&rx_identity.foreign);return; }
    if(rx_identity.used && (m->event<253u || m->event>258u)) {
        rx_identity_count(&rx_identity.filtered);return;
    }
    for(unsigned i=0;i<rx_identity.used;i++) {
        const rx_identity_record *r=&rx_identity.rows[i];
        if(r->event==m->event && r->counter==m->counter && r->control==m->control) {
            rx_identity_count(&rx_identity.duplicate);return;
        }
    }
    if(rx_identity.used==8u){rx_identity_count(&rx_identity.overflow);return;}
    rx_identity_record *r=&rx_identity.rows[rx_identity.used++];
    r->counter=m->counter;r->generation=m->generation;r->epoch=m->epoch;
    r->handle=m->handle;r->index=m->index;r->event=m->event;r->sed_group=sed_group;
    r->control=m->control;r->length=m->length;r->raw_length=m->raw_length;r->status=m->status;r->role=role;
    r->begin_us=uapi_tcxo_get_us();r->word14=rx_word(pd+14u);
    unsigned matches=rx_word(pd+2u)==m->status && rx_word(pd+4u)==m->control &&
        (rx_word(pd+26u)>>5)==m->raw_length && pd[34]==m->pd_buffer_offset;
    r->end_us=uapi_tcxo_get_us();
    r->valid=(uint8_t)(matches && rx_word(pd+2u)==m->status && r->begin_us && r->end_us>=r->begin_us);
    if(!r->valid)rx_identity_count(&rx_identity.invalid);
}
static __attribute__((noinline)) void rx_pd_identity_report(void)
{
    osal_printk("[AUDIOPCM] RXPD_IDENTITY_SCOPE version=1 capacity=8 used=%u seen=%u filtered=%u duplicate=%u foreign=%u invalid=%u overflow=%u saturated=%u first_checked=1 range_begin=253 range_end=258 raw_only=1 irq=0\r\n",
        rx_identity.used,rx_identity.seen,rx_identity.filtered,rx_identity.duplicate,rx_identity.foreign,
        rx_identity.invalid,rx_identity.overflow,rx_identity.saturated);
    for(unsigned i=0;i<rx_identity.used;i++) {
        const rx_identity_record *r=&rx_identity.rows[i];
        osal_printk("[AUDIOPCM] RXPD_IDENTITY_ROW slot=%u generation=%u epoch=%u handle=%u index=%u counter=%llu event=%u sed_group=%u control=%u length=%u raw=%u status=%u word14=%u role=%u valid=%u irq=0\r\n",
            i,r->generation,r->epoch,r->handle,r->index,(unsigned long long)r->counter,r->event,r->sed_group,
            r->control,r->length,r->raw_length,r->status,r->word14,r->role,r->valid);
        osal_printk("[AUDIOPCM] RXPD_IDENTITY_STAMP slot=%u begin=%llu end=%llu irq=0\r\n",
            i,(unsigned long long)r->begin_us,(unsigned long long)r->end_us);
    }
}
static int rx_disjoint(uint32_t a,uint32_t an,uint32_t b,uint32_t bn)
{ return a>=b+bn || b>=a+an; }
int ws63_pcm_rx_envelope_wanted(void) { return !sealed && !rx_envelope.used; }
void ws63_pcm_rx_envelope_capture(const ws63_pcm_rx_envelope_meta *m,const volatile uint8_t *em)
{
    if(!ws63_pcm_rx_envelope_wanted())return;
    rx_envelope.used=1;rx_envelope.begin_us=uapi_tcxo_get_us();
    const sample *s=&samples[WS63_LAYOUT_RX];
    if(!m || !em || !s->captured || !m->em_size || m->em_size>65536u ||
       !m->buffer_size || m->pd>m->em_size || m->em_size-m->pd<72u ||
       m->sed>m->em_size || m->em_size-m->sed<196u ||
       m->layout.buffer_offset>m->em_size || m->em_size-m->layout.buffer_offset<m->buffer_size ||
       !m->layout.length || m->layout.length>640u || m->layout.length>m->buffer_size ||
       m->role>1u || m->metadata_valid>1u ||
       !rx_disjoint(m->pd,72,m->sed,196) ||
       !rx_disjoint(m->pd,72,m->layout.buffer_offset,m->buffer_size) ||
       !rx_disjoint(m->sed,196,m->layout.buffer_offset,m->buffer_size)) {
        rx_envelope.reason=1;return;
    }
    /* Reuse the already owned full payload sample, never a second PCM pool.
     * Compare named fields, not padding, and never replace a missing first
     * record with a later successful packet. */
    const ws63_pcm_layout_meta *a=&s->meta,*b=&m->layout;
    if(a->generation!=b->generation || a->epoch!=b->epoch || a->handle!=b->handle ||
       a->index!=b->index || a->buffer_offset!=b->buffer_offset || a->pd_buffer_offset!=b->pd_buffer_offset ||
       a->raw_length!=b->raw_length || a->length!=b->length || a->status!=b->status ||
       a->control!=b->control || a->event!=b->event || a->counter!=b->counter) {
        rx_envelope.reason=2;return;
    }
    rx_envelope.meta=*m;rx_envelope.status_before=rx_word(em+m->pd+2u);
    if(rx_envelope.status_before!=b->status || em[m->pd+34u]!=b->pd_buffer_offset ||
       rx_word(em+m->pd+4u)!=b->control || (rx_word(em+m->pd+26u)>>5)!=b->raw_length) {
        rx_envelope.reason=3;return;
    }
    bytes(rx_envelope.pd,em+m->pd,72);
    /* Same pinned key/IV hole as TX: do not read SED[38,62). */
    for(unsigned i=0;i<196u;i++)rx_envelope.sed[i]=i>=38u && i<62u?0:em[m->sed+i];
    rx_envelope.status_after=rx_word(em+m->pd+2u);
    rx_envelope.end_us=uapi_tcxo_get_us();
    if(rx_envelope.status_after!=rx_envelope.status_before)rx_envelope.reason=4;
    else if(!rx_envelope.begin_us || rx_envelope.end_us<rx_envelope.begin_us)rx_envelope.reason=5;
    else rx_envelope.valid=1;
}
static void rx_envelope_data(unsigned kind,const uint8_t *p,unsigned n)
{
    pcm_record_data("RX_ENVELOPE",kind,p,n);
}
static __attribute__((noinline)) void rx_envelope_report(void)
{
    osal_printk("[AUDIOPCM] RX_ENVELOPE_SCOPE version=1 capacity=1 first_rx=1 used=%u valid=%u reason=%u overflow=0 prefix=0 sed_redact_begin=38 sed_redact_end=62 irq=0\r\n",
        rx_envelope.used,rx_envelope.valid,rx_envelope.reason);
    if(!rx_envelope.valid)return;
    const ws63_pcm_rx_envelope_meta *m=&rx_envelope.meta;const ws63_pcm_layout_meta *p=&m->layout;
    osal_printk("[AUDIOPCM] RX_ENVELOPE_OWNER generation=%u epoch=%u handle=%u index=%u buffer=%u counter=%llu length=%u raw=%u status=%u control=%u event=%u sed_group=%u role=%u metadata_valid=%u env264=%u env265=%u irq=0\r\n",
        p->generation,p->epoch,p->handle,p->index,p->pd_buffer_offset,(unsigned long long)p->counter,p->length,p->raw_length,
        p->status,p->control,p->event,m->sed_group,m->role,m->metadata_valid,m->env264,m->env265);
    osal_printk("[AUDIOPCM] RX_ENVELOPE_MEMORY em_size=%u pd=%u sed=%u offset=%u buffer_size=%u irq=0\r\n",
        m->em_size,m->pd,m->sed,p->buffer_offset,m->buffer_size);
    osal_printk("[AUDIOPCM] RX_ENVELOPE_TIME begin=%llu end=%llu status_before=%u status_after=%u irq=0\r\n",
        (unsigned long long)rx_envelope.begin_us,(unsigned long long)rx_envelope.end_us,
        rx_envelope.status_before,rx_envelope.status_after);
    rx_envelope_data(0,rx_envelope.pd,72);rx_envelope_data(1,rx_envelope.sed,196);
}
#endif

void ws63_pcm_layout_capture(unsigned kind,const ws63_pcm_layout_meta *m,
    const volatile uint8_t *p,size_t available)
{
    if(kind>1 || !m || !p || !m->generation || !m->length || m->length>640 ||
       available<m->length)return;
    unsigned k=osal_irq_lock();
    sample *s=&samples[kind];
    if(!sealed && !s->captured) {
        size_t n=(size_t)m->length+8u;
        if(n>available)n=available;
        /* Fixed upper bound648; raw_length is metadata, never a copy bound. */
        s->meta=*m;s->extent=(uint16_t)n;
        for(size_t i=0;i<n;i++)s->data[i]=p[i];
        s->captured=1;
    }
    osal_irq_restore(k);
}
#ifdef WS63_AUDIO_PCM_TX_PREFIX_MARKER
static __attribute__((noinline)) void prefix_marker_report(void)
{
    const ws63_native_prefix_trace *p=ws63_native_tx_prefix_retired();
    osal_printk("[AUDIOPCM] TX_PREFIX_SCOPE version=1 slots=2 bytes=4 per_boot=1 used=%u irq=0\r\n",p!=NULL);
    if(!p)return;
    osal_printk("[AUDIOPCM] TX_PREFIX_OWNER generation=%u handle=%u em_size=%u stride=%u seeded=%u restored=%u faults=%u irq=0\r\n",
        p->generation,p->handle,p->em_size,p->stride,p->seeded,p->restored,p->faults);
    for(unsigned n=0;n<WS63_TX_CREDITS;n++) {
        osal_printk("[AUDIOPCM] TX_PREFIX_ROW slot=%u block=%u offset=%u irq=0\r\n",n,p->block[n],p->offset[n]);
        const uint8_t *values[4]={p->before[n],p->marker[n],p->retired[n],p->after[n]};
        for(unsigned k=0;k<4;k++)osal_printk("[AUDIOPCM] TX_PREFIX_BYTES slot=%u phase=%u hex=%02x%02x%02x%02x irq=0\r\n",
            n,k,values[k][0],values[k][1],values[k][2],values[k][3]);
    }
}
#endif
void ws63_pcm_layout_report(void)
{
    if(osal_in_interrupt())return;
    unsigned k=osal_irq_lock();
    if(sealed) { osal_irq_restore(k);return; }
    sealed=1;osal_irq_restore(k);
#ifdef WS63_AUDIO_PCM_TX_ENVELOPE
    envelope_report();
#ifdef WS63_AUDIO_PCM_TX_PREFIX_MARKER
    prefix_marker_report();
#endif
#endif
#ifdef WS63_AUDIO_PCM_RX_ENVELOPE
    rx_envelope_report();
    rx_pd_identity_report();
#endif
#ifdef WS63_AUDIO_PCM_WRONG_KEY_ROLE
    osal_printk("[AUDIOPCM] PCM_KEY_FAULT_SCOPE target_role=%u installs=%u child_only=1 experiment=1 irq=0\r\n",
        WS63_AUDIO_PCM_WRONG_KEY_ROLE,ws63_parent_crypto_wrong_key_installs());
#endif
#ifdef WS63_AUDIO_PCM_TX_ALIGN4
    osal_printk("[AUDIOPCM] PCM_TX_ALIGN_SCOPE alignment=4 forward=1 restore=1 experiment=1 irq=0\r\n");
#endif
    /* Sealed immutable storage: no stack-sized copy, no lock during printing. */
    osal_printk("[AUDIOPCM] PCM_LAYOUT_SCOPE version=1 capacity=2 per_boot=1 tx=%u rx=%u irq=0\r\n",
        samples[0].captured,samples[1].captured);
    for(unsigned kind=0;kind<2;kind++) {
        const sample *s=&samples[kind];if(!s->captured)continue;
        const ws63_pcm_layout_meta *m=&s->meta;
        osal_printk("[AUDIOPCM] PCM_LAYOUT kind=%u generation=%u ticket=%u epoch=%u handle=%u index=%u offset=%u pd_offset=%u raw=%u length=%u extent=%u status=%u control=%u event=%u counter=%llu irq=0\r\n",
            kind,m->generation,m->ticket,m->epoch,m->handle,m->index,m->buffer_offset,
            m->pd_buffer_offset,m->raw_length,m->length,s->extent,m->status,m->control,
            m->event,(unsigned long long)m->counter);
        pcm_record_data("PCM_LAYOUT",kind,s->data,s->extent);
    }
}
