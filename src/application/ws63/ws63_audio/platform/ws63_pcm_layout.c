#include "ws63_pcm_layout.h"
#include "soc_osal.h"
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
#ifdef WS63_AUDIO_PCM_TX_ENVELOPE
#include "tcxo.h"
static struct {
    ws63_pcm_envelope_meta meta;
    uint64_t begin_us,end_us,installed_begin_us,installed_end_us;
    int native_result;
    uint16_t callback_event,env_event,head_before,head_after;
    uint8_t used,valid,installed,reason,prefix_size;
    uint8_t node[8],prefix[2][8],edge[2][16],pd[2][28],sed[196];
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
       m->offset<m->original || (uint32_t)m->offset-m->original>3u ||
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
    for(unsigned i=0;i<n;i+=32u) {
        unsigned end=i+32u;if(end>n)end=n;
        osal_printk("[AUDIOPCM] TX_ENVELOPE_DATA kind=%u offset=%u hex=",kind,i);
        for(unsigned j=i;j<end;j++)osal_printk("%02x",p[j]);
        osal_printk(" irq=0\r\n");
    }
}
static void envelope_report(void)
{
    const ws63_pcm_envelope_meta *m=&envelope.meta;
    osal_printk("[AUDIOPCM] TX_ENVELOPE_SCOPE version=1 capacity=1 first_tx=1 used=%u valid=%u installed=%u reason=%u overflow=0 sed_redact_begin=38 sed_redact_end=62 irq=0\r\n",
        envelope.used,envelope.valid,envelope.installed,envelope.reason);
    if(!envelope.valid)return;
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
void ws63_pcm_layout_report(void)
{
    if(osal_in_interrupt())return;
    unsigned k=osal_irq_lock();
    if(sealed) { osal_irq_restore(k);return; }
    sealed=1;osal_irq_restore(k);
#ifdef WS63_AUDIO_PCM_TX_ENVELOPE
    envelope_report();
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
        for(unsigned i=0;i<s->extent;i+=32u) {
            unsigned end=i+32u;if(end>s->extent)end=s->extent;
            osal_printk("[AUDIOPCM] PCM_LAYOUT_DATA kind=%u offset=%u hex=",kind,i);
            for(unsigned j=i;j<end;j++)osal_printk("%02x",s->data[j]);
            osal_printk(" irq=0\r\n");
        }
    }
}
