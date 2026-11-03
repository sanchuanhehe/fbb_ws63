#include "ws63_pcm_gpio.h"
#include "soc_osal.h"
#include <string.h>
extern uint64_t uapi_tcxo_get_us(void);
#ifndef WS63_PCM_GPIO_TEST
#define GPIO_READ(a) (*(volatile uint32_t *)(uintptr_t)(a))
#define GPIO_WRITE(a,v) (*(volatile uint32_t *)(uintptr_t)(a)=(v))
#define GPIO_FENCE() __asm__ volatile ("fence iorw, iorw" ::: "memory")
#endif
#define MUX 0x4400d020u
#define DATA 0x44029000u
#define DIR (DATA+4u)
#define CTL (DATA+8u)
#define IRQ (DATA+12u)
#define SET (DATA+0x30u)
#define CLR (DATA+0x34u)
#define COUNT 8u
#define EDGES 20u
/* One task/one boot. All arrays fixed; no pointer into a PCM/native buffer. */
typedef struct {
    uint64_t enter,done,before,after,counter;
    uint32_t ticket;
    int32_t result;
    uint16_t edge;
    uint8_t generated,submitted,mapped,raw;
} tx_record;
typedef struct {
    uint64_t received,enter,done;
    uint16_t sequence,edge;
    uint8_t seen,consumed;
} rx_record;
typedef struct { uint64_t before,after;uint32_t kind,frame,level; } edge_record;
static struct {
    tx_record tx[COUNT];rx_record rx[COUNT];edge_record edge[EDGES];
    uint32_t parent,epoch,id,instant,session,stream,node,used;
    long owner;audio_result fault;
    uint8_t bound,active,sealed,level,restored;
} trace;
static int task(void)
{
    if(osal_in_interrupt() || (trace.bound && trace.owner!=osal_get_current_tid()))return 0;
    return 1;
}
static void fail(audio_result r) { if(!trace.fault)trace.fault=r; }
static int slot(uint32_t stream,uint32_t frame)
{
    if(!task() || !trace.active || trace.sealed)return -1;
    if(stream!=trace.stream) { fail(AUDIO_E_STALE);return -1; }
    if(frame<32u || frame>COUNT*32u || frame%32u)return -1;
    return (int)(frame/32u-1u);
}
static int owns_pin(void)
{ return GPIO_READ(MUX)==0 && !(GPIO_READ(DIR)&1u) && !(GPIO_READ(CTL)&1u) && !(GPIO_READ(IRQ)&1u); }
/* Task context only. The IRQ exclusion bounds register ownership check/write,
 * not PCM work. Timestamp brackets INCLUDE preemption outside this tiny region.
 * The fence/readback is not a physical pad propagation measurement. */
static uint16_t edge(unsigned kind,uint32_t frame)
{
    if(!task() || trace.used>=EDGES) { fail(AUDIO_E_RESOURCE);return 0; }
    edge_record *e=&trace.edge[trace.used];e->before=uapi_tcxo_get_us();
    unsigned k=osal_irq_lock();
    if(!owns_pin()) { osal_irq_restore(k);fail(AUDIO_E_STATE);return 0; }
    trace.level^=1u;GPIO_WRITE(trace.level?SET:CLR,1u);GPIO_FENCE();
    uint32_t observed=GPIO_READ(DATA)&1u;
    osal_irq_restore(k);e->after=uapi_tcxo_get_us();
    e->kind=kind;e->frame=frame;e->level=trace.level;
    ++trace.used;
    if(!e->before || e->after<e->before || observed!=trace.level)fail(AUDIO_E_DATA);
    if(trace.used>1 && e->before<=trace.edge[trace.used-2u].after+4u)fail(AUDIO_E_TIMEOUT);
    return (uint16_t)trace.used;
}
void ws63_pcm_gpio_bind(uint32_t parent,uint32_t epoch,uint32_t id,uint32_t instant)
{
    if(!task())return;
    if(trace.bound || !parent || !epoch || !id) { fail(AUDIO_E_STATE);return; }
    trace.parent=parent;trace.epoch=epoch;trace.id=id;trace.instant=instant;
    trace.owner=osal_get_current_tid();trace.bound=1;
}
audio_result ws63_pcm_gpio_start(unsigned node,uint32_t session,uint32_t parent,uint32_t stream)
{
    if(!task())return AUDIO_E_CONTEXT;
    if(!trace.bound || trace.active || trace.sealed || trace.fault || parent!=trace.parent ||
       !stream || session!=1 || (node!=1 && node!=2))return AUDIO_E_STATE;
    unsigned k=osal_irq_lock();
    /* GPIO08 input, mux0, IRQ off, software-controlled and initially low.
     * Refuse conflict; never steal UART/ADC/another GPIO owner. */
    uint32_t direction=GPIO_READ(DIR);
    if(GPIO_READ(MUX) || !(direction&1u) || (GPIO_READ(DATA)&1u) ||
       (GPIO_READ(CTL)&1u) || (GPIO_READ(IRQ)&1u)) {
        osal_irq_restore(k);fail(AUDIO_E_BUSY);return trace.fault;
    }
    GPIO_WRITE(CLR,1u);GPIO_WRITE(DIR,direction&~1u);GPIO_FENCE();
    trace.stream=stream;trace.node=node;trace.session=session;trace.active=1;
    osal_irq_restore(k);
    (void)edge(0,0);return trace.fault;
}
void ws63_pcm_gpio_generated(uint32_t stream,uint32_t frame,uint64_t enter,uint64_t done)
{
    int n=slot(stream,frame);if(n<0)return;
    tx_record *r=&trace.tx[n];
    if(r->generated || !enter || done<enter) { fail(AUDIO_E_DATA);return; }
    r->enter=enter;r->done=done;r->generated=1;r->edge=edge(1,frame);
    if(r->edge && trace.edge[r->edge-1u].before<done)fail(AUDIO_E_DATA);
}
void ws63_pcm_gpio_submitted(uint32_t stream,uint32_t frame,uint32_t ticket,audio_result result,
    uint64_t before,uint64_t after)
{
    int n=slot(stream,frame);if(n<0)return;
    tx_record *r=&trace.tx[n];
    if(!r->generated || r->submitted || before<r->done || after<before ||
       (r->edge && before<trace.edge[r->edge-1u].after) || (result==AUDIO_OK && !ticket)) {
        fail(AUDIO_E_DATA);return;
    }
    r->ticket=result==AUDIO_OK?ticket:0;r->result=result;r->before=before;r->after=after;r->submitted=1;
}
void ws63_pcm_gpio_native(uint32_t stream,const ws63_native_tx_result *result)
{
    if(!task() || !trace.active || trace.sealed || !result)return;
    if(stream!=trace.stream || result->generation!=trace.parent) { fail(AUDIO_E_STALE);return; }
    for(unsigned n=0;n<COUNT;n++) {
        tx_record *r=&trace.tx[n];
        if(!r->submitted || r->result!=AUDIO_OK || r->ticket!=result->ticket)continue;
        if(r->mapped) { fail(AUDIO_E_DATA);return; }
        r->mapped=1;r->raw=result->raw_valid;r->counter=result->wire_counter;return;
    }
}
void ws63_pcm_gpio_received(uint32_t stream,uint32_t frame,uint16_t sequence,uint64_t at)
{
    int n=slot(stream,frame);if(n<0)return;
    rx_record *r=&trace.rx[n];
    if(r->seen || !at) { fail(AUDIO_E_DATA);return; }
    r->seen=1;r->sequence=sequence;r->received=at;
}
void ws63_pcm_gpio_consumed(uint32_t stream,uint32_t frame,uint16_t sequence,uint64_t enter,uint64_t done)
{
    int n=slot(stream,frame);if(n<0)return;
    rx_record *r=&trace.rx[n];
    if(!r->seen || r->consumed || r->sequence!=sequence || enter<r->received || done<enter) {
        fail(AUDIO_E_DATA);return;
    }
    r->consumed=1;r->enter=enter;r->done=done;r->edge=edge(2,frame);
    if(r->edge && trace.edge[r->edge-1u].before<done)fail(AUDIO_E_DATA);
}
void ws63_pcm_gpio_end(audio_result endpoint_fault)
{
    if(!task() || trace.sealed || !trace.bound)return;
    if(endpoint_fault)fail(endpoint_fault);
    /* No ISR/future producer can toggle this pin: all markers use this owner
     * task and active gate. Seal before reporting. On conflict do NOT restore
     * somebody else's newly configured pin; preserve fault/evidence instead. */
    if(trace.active) {
        if(trace.level)(void)edge(3,0);
        unsigned k=osal_irq_lock();
        if(owns_pin()) {
            /* If the edge ledger is exhausted, still release this owned GPIO.
             * The unrecorded transition invalidates the already-faulted trial;
             * it must never become a successful timing record. */
            if(trace.level) { GPIO_WRITE(CLR,1u);trace.level=0;fail(AUDIO_E_RESOURCE); }
            GPIO_WRITE(CLR,1u);GPIO_WRITE(DIR,GPIO_READ(DIR)|1u);GPIO_FENCE();
            trace.restored=(uint8_t)((GPIO_READ(DIR)&1u)!=0);
        } else fail(AUDIO_E_STATE);
        trace.active=0;osal_irq_restore(k);
    }
    trace.sealed=1;
    osal_printk("[AUDIOPCM] GPIO_TRACE version=1 node=%u session=%u parent=%u stream=%u epoch=%u id=%u instant=%u count=%u edges=%u fault=%d restored=%u irq=0\r\n",
        trace.node,trace.session,trace.parent,trace.stream,trace.epoch,trace.id,trace.instant,COUNT,trace.used,trace.fault,trace.restored);
    for(unsigned n=0;n<trace.used;n++) {
        const edge_record *e=&trace.edge[n];
        osal_printk("[AUDIOPCM] GPIO_EDGE ordinal=%u kind=%u frame=%u level=%u before=%llu after=%llu irq=0\r\n",
            n+1u,e->kind,e->frame,e->level,(unsigned long long)e->before,(unsigned long long)e->after);
    }
    for(unsigned n=0;n<COUNT;n++) {
        const tx_record *t=&trace.tx[n];const rx_record *r=&trace.rx[n];
        osal_printk("[AUDIOPCM] GPIO_TX frame=%u generated=%u submitted=%u ticket=%u result=%d mapped=%u raw=%u counter=%llu enter=%llu done=%llu before=%llu after=%llu edge=%u irq=0\r\n",
            (n+1u)*32u,t->generated,t->submitted,t->ticket,t->result,t->mapped,t->raw,(unsigned long long)t->counter,
            (unsigned long long)t->enter,(unsigned long long)t->done,(unsigned long long)t->before,(unsigned long long)t->after,t->edge);
        osal_printk("[AUDIOPCM] GPIO_RX frame=%u seen=%u consumed=%u sequence=%u received=%llu enter=%llu done=%llu edge=%u irq=0\r\n",
            (n+1u)*32u,r->seen,r->consumed,r->sequence,(unsigned long long)r->received,(unsigned long long)r->enter,(unsigned long long)r->done,r->edge);
    }
}
