#include "audio_pdu_exercise.h"
#include "ws63_native_tx.h"
#include "soc_osal.h"
#include <string.h>
enum { FRAMES=80,SAMPLES=160,BYTES=320 };
static struct {
    uint16_t handle,next,last;
    uint32_t generation,received,invalid,duplicate,reordered,done,expired,cancelled,rx_irq;
    uint32_t rx_hash;
    uint8_t role,seen[FRAMES+1],active;
    uint64_t next_at,first_at,last_at;
    uint32_t txpd_before,buffers_before;
} test;
extern void *hw_em_tx_desc_get_txpd_free_list(void),*hw_em_get_gle_tx_buff_free_list(void);
extern uint32_t list_size(const void *);
audio_result audio_pdu_exercise_begin(uint16_t h,uint32_t gen,uint8_t role)
{
    memset(&test,0,sizeof(test));test.handle=h;test.generation=gen;test.role=role;test.next=1;
    test.rx_hash=0x811c9dc5u;
    test.txpd_before=list_size(hw_em_tx_desc_get_txpd_free_list());
    test.buffers_before=list_size(hw_em_get_gle_tx_buff_free_list());
    audio_result r=ws63_native_tx_open(h,gen,BYTES);test.active=(uint8_t)(r==AUDIO_OK);
    osal_printk("[AUDIOCTRL] PCM_PDU_OPEN result=%d bytes=320 frames=80 interval_us=10000 credits=2 irq=%d scope=periodic-PDU-not-service-acceptance\r\n",r,osal_in_interrupt());
    return r;
}
void audio_pdu_exercise_receive(const ws63_native_rx *rx)
{
    if(osal_in_interrupt()) { ++test.rx_irq;return; }
    if(!test.active || rx->generation!=test.generation || rx->handle!=test.handle || rx->length!=BYTES) { ++test.invalid;return; }
    /* Sideband digest over actual callback bytes, never part of the air PCM. */
    for(unsigned n=0;n<BYTES;n++)test.rx_hash=(test.rx_hash^rx->payload[n])*16777619u;
    uint16_t first=(uint16_t)(rx->payload[0]|((uint16_t)rx->payload[1]<<8));
    unsigned sequence=(first&0x7fffu)/SAMPLES;
    if((first>>15)!=(1u-test.role) || !sequence || sequence>FRAMES || (first&0x7fffu)%SAMPLES) { ++test.invalid;return; }
    for(unsigned n=0;n<SAMPLES;n++) {
        uint16_t sample=(uint16_t)(rx->payload[2*n]|((uint16_t)rx->payload[2*n+1]<<8));
        if(sample!=(uint16_t)(first+n)) { ++test.invalid;return; }
    }
    if(test.seen[sequence]) { ++test.duplicate;return; }
    test.seen[sequence]=1;++test.received;
    if(sequence<test.last)++test.reordered;
    test.last=(uint16_t)sequence;
}
audio_result audio_pdu_exercise_poll(uint64_t t)
{
    if(!test.active)return AUDIO_E_STATE;
    for(unsigned n=0;n<WS63_TX_CREDITS;n++) {
        ws63_native_tx_result result;audio_result r=ws63_native_tx_take(test.handle,test.generation,&result);
        if(r==AUDIO_E_BUSY)break;
        if(r!=AUDIO_OK)return r;
        if(result.result==AUDIO_OK)++test.done;
        else if(result.result==AUDIO_E_TIMEOUT)++test.expired;
        else if(result.result==AUDIO_E_CANCELLED)++test.cancelled;
        else return result.result;
    }
    if(!test.next_at)test.next_at=t+30;
    if(test.next<=FRAMES && t>=test.next_at) {
        uint8_t pcm[BYTES];
        for(unsigned n=0;n<SAMPLES;n++) {
            uint16_t sample=(uint16_t)(test.next*SAMPLES+n+(test.role?32768u:0));
            pcm[2*n]=(uint8_t)sample;pcm[2*n+1]=(uint8_t)(sample>>8);
        }
        audio_result r=ws63_native_tx_submit(test.handle,test.generation,test.next,pcm,BYTES,(t+30)*1000u);
        if(r!=AUDIO_OK)return r;
        if(test.next==1)test.first_at=t;
        test.last_at=t;++test.next;test.next_at+=10;
    }
    return AUDIO_OK;
}
audio_result audio_pdu_exercise_close(void)
{
    /* Keep completion collection available after native destruction. */
    ws63_native_tx_result result;
    for(unsigned n=0;n<WS63_TX_CREDITS;n++) {
        audio_result r=ws63_native_tx_take(test.handle,test.generation,&result);
        if(r==AUDIO_E_BUSY)break;
        if(r!=AUDIO_OK)return r;
        if(result.result==AUDIO_OK)++test.done;
        else if(result.result==AUDIO_E_TIMEOUT)++test.expired;
        else if(result.result==AUDIO_E_CANCELLED)++test.cancelled;
        else return result.result;
    }
    audio_result r=ws63_native_tx_close(test.handle,test.generation);
    if(r!=AUDIO_OK)return r;
    uint32_t txpd=list_size(hw_em_tx_desc_get_txpd_free_list()),buffers=list_size(hw_em_get_gle_tx_buff_free_list());
    osal_printk("[AUDIOCTRL] PCM_PDU_RESULT sent=%u native_done=%u expired=%u cancelled=%u rx=%u bytes=%u invalid=%u duplicate=%u reordered=%u rx_irq=%u span_ms=%u txpd_before=%u txpd_after=%u buffers_before=%u buffers_after=%u irq=%d\r\n",
        test.next-1u,test.done,test.expired,test.cancelled,test.received,test.received*BYTES,test.invalid,test.duplicate,test.reordered,test.rx_irq,
        (unsigned)(test.last_at-test.first_at),test.txpd_before,txpd,test.buffers_before,buffers,osal_in_interrupt());
    osal_printk("[AUDIOCTRL] PCM_PDU_DIGEST peer_role=%u fnv1a=%08x bytes=%u irq=%d scope=task-callback-bytes\r\n",
        1u-test.role,test.rx_hash,test.received*BYTES,osal_in_interrupt());
    test.active=0;
    return test.next==FRAMES+1 && test.done+test.expired+test.cancelled==FRAMES && test.received==FRAMES &&
        !test.invalid && !test.duplicate && !test.reordered && !test.rx_irq && txpd==test.txpd_before && buffers==test.buffers_before?AUDIO_OK:AUDIO_E_DATA;
}
void audio_pdu_exercise_report(void)
{
    ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
    osal_printk("[AUDIOCTRL] PCM_PDU_FAULT sent=%u native_done=%u expired=%u cancelled=%u rx=%u invalid=%u duplicate=%u reordered=%u span_ms=%u programmed=%u returned=%u free=%u queued=%u inflight=%u completed=%u native_invalid=%u irq=%d\r\n",
        test.next-1u,test.done,test.expired,test.cancelled,test.received,test.invalid,test.duplicate,test.reordered,
        (unsigned)(test.last_at-test.first_at),s.programmed,s.returned,s.free,s.queued,s.inflight,s.completed,s.invalid,osal_in_interrupt());
}
