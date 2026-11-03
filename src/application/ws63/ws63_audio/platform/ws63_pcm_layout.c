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
