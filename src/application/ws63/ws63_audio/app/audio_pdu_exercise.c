#ifdef WS63_AUDIO_SERVICE_CONFIG
#include "audio_service_session.h"
#endif
#include "audio_pdu_exercise.h"
#include "ws63_native_tx.h"
#include "ws63_audio_periodic.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <string.h>
#ifndef WS63_AUDIO_PCM_PREFILL
#define WS63_AUDIO_PCM_PREFILL 0
#endif
#ifndef WS63_AUDIO_PCM_SOURCE_STALL
#define WS63_AUDIO_PCM_SOURCE_STALL 0
#endif
enum { FRAMES=80,SAMPLES=160,BYTES=320 };
typedef struct { uint32_t counter,program_counter;uint16_t event,group,control,sequence; } metadata_sample;
typedef struct { uint32_t txpd,buffers;ws63_native_tx_stats owned; } pool_sample;
static audio_periodic_rx periodic;
static void pcm_receive(void *,audio_stream_handle,const uint8_t *,const audio_rx_info *);
static struct {
    uint16_t handle,next,last;
    uint16_t first_sdu,last_sdu;
    uint32_t generation,received,invalid,duplicate,reordered,done,expired,cancelled,rx_irq;
    uint32_t rx_hash;
    uint32_t tx_meta_hash,rx_meta_hash,tx_first,tx_last,rx_first,rx_last,meta_invalid;
    uint8_t tx_samples,rx_samples;
    metadata_sample tx_meta[8],rx_meta[8];
    uint64_t submit_time[8],program_time[8],return_time[8];
    uint8_t role,seen[FRAMES+1],active,closing,tx_closed;
    uint64_t first_at,last_at,source_origin;
    unsigned source_started,source_stalled;
    uint32_t txpd_before,buffers_before;
    pool_sample pools[4];
} test;
static uint32_t metadata_hash(uint32_t h,uint16_t sequence,uint64_t counter)
{
    h=(h^(uint8_t)sequence)*16777619u;h=(h^(uint8_t)(sequence>>8))*16777619u;
    for(unsigned n=0;n<8;n++) { h=(h^(uint8_t)counter)*16777619u;counter>>=8; }
    return h;
}
static audio_result collect(void)
{
    for(unsigned n=0;n<WS63_TX_CREDITS;n++) {
        ws63_native_tx_result r;audio_result code=ws63_native_tx_take(test.handle,test.generation,&r);
        if(code==AUDIO_E_BUSY)break;
        if(code!=AUDIO_OK)return code;
        if(r.result==AUDIO_OK)++test.done;
        else if(r.result==AUDIO_E_TIMEOUT)++test.expired;
        else if(r.result==AUDIO_E_CANCELLED)++test.cancelled;
        else return r.result;
        test.tx_meta_hash=metadata_hash(test.tx_meta_hash,(uint16_t)r.ticket,r.wire_counter);
        if(test.done+test.expired+test.cancelled==1)test.tx_first=(uint32_t)r.wire_counter;
        test.tx_last=(uint32_t)r.wire_counter;
        if(test.tx_samples<8) {
            unsigned n=test.tx_samples++;
            test.tx_meta[n]=(metadata_sample){(uint32_t)r.wire_counter,(uint32_t)r.packet_counter,r.native_event,0,r.wire_sequence,(uint16_t)r.ticket};
            test.submit_time[n]=r.submitted_us;test.program_time[n]=r.programmed_us;test.return_time[n]=r.returned_us;
        }
    }
    return AUDIO_OK;
}
extern void *hw_em_tx_desc_get_txpd_free_list(void),*hw_em_get_gle_tx_buff_free_list(void);
extern uint32_t list_size(const void *);
static void sample_pools(unsigned stage)
{
    /* RAM list/state observations only; never latch the idle radio clock.
     * One critical section keeps global/local observations coherent. */
    unsigned key=osal_irq_lock();pool_sample *s=&test.pools[stage];
    s->txpd=list_size(hw_em_tx_desc_get_txpd_free_list());
    s->buffers=list_size(hw_em_get_gle_tx_buff_free_list());
    ws63_native_tx_stats_get(&s->owned);osal_irq_restore(key);
}
static void report_observations(void)
{
    uint32_t seen[3]={0};unsigned missing=0;
    for(unsigned n=0;n<FRAMES;n++) {
        if(test.seen[n+1u])seen[n/32u]|=UINT32_C(1)<<(n%32u);else ++missing;
    }
    osal_printk("[AUDIOCTRL] PCM_CALLBACK_SET frames=80 seen=%04x%08x%08x missing=%u irq=%d scope=validated-task-callback-pattern\r\n",
        seen[2],seen[1],seen[0],missing,osal_in_interrupt());
    for(unsigned n=0;n<4;n++) {
        const pool_sample *s=&test.pools[n];const ws63_native_tx_stats *o=&s->owned;
        osal_printk("[AUDIOCTRL] PCM_TX_POOL stage=%u txpd=%u buffers=%u owned_txpd=%u owned_buffers=%u free=%u queued=%u inflight=%u completed=%u irq=%d scope=global-and-local-not-ACB-attribution\r\n",
            n,s->txpd,s->buffers,o->reserved_txpd,o->reserved_buffers,o->free,o->queued,o->inflight,o->completed,osal_in_interrupt());
    }
}
audio_result audio_pdu_exercise_begin(uint16_t h,uint32_t gen,uint8_t role)
{
    memset(&test,0,sizeof(test));test.handle=h;test.generation=gen;test.role=role;test.next=1;
    test.rx_hash=0x811c9dc5u;
    test.tx_meta_hash=test.rx_meta_hash=0x811c9dc5u;
    sample_pools(0);test.txpd_before=test.pools[0].txpd;test.buffers_before=test.pools[0].buffers;
    audio_result r=ws63_native_tx_open(h,gen,BYTES);test.active=(uint8_t)(r==AUDIO_OK);
    sample_pools(1);
    if(r==AUDIO_OK) {
        audio_callbacks callbacks={.receive=pcm_receive};
        r=audio_periodic_init(&periodic,(audio_stream_handle){gen,2},BYTES,327,&callbacks);
    }
    osal_printk("[AUDIOCTRL] PCM_PDU_OPEN result=%d bytes=320 frames=80 interval_us=10000 credits=2 irq=%d scope=periodic-PDU-not-service-acceptance\r\n",r,osal_in_interrupt());
    return r;
}
static void pcm_receive(void *user,audio_stream_handle stream,const uint8_t *pcm,const audio_rx_info *info)
{
    (void)user;
    if(osal_in_interrupt()) { ++test.rx_irq;return; }
    if(!test.active || stream.generation!=test.generation || stream.id!=2 || info->length!=BYTES ||
       info->status!=AUDIO_RX_VALID || info->time_quality!=AUDIO_TIME_LOCAL) { ++test.invalid;return; }
    /* Sideband digest over actual callback bytes, never part of the air PCM. */
    for(unsigned n=0;n<BYTES;n++)test.rx_hash=(test.rx_hash^pcm[n])*16777619u;
    uint16_t first=(uint16_t)(pcm[0]|((uint16_t)pcm[1]<<8));
    unsigned sequence=(first&0x7fffu)/SAMPLES;
    if((first>>15)!=(1u-test.role) || !sequence || sequence>FRAMES || (first&0x7fffu)%SAMPLES) { ++test.invalid;return; }
    for(unsigned n=0;n<SAMPLES;n++) {
        uint16_t sample=(uint16_t)(pcm[2*n]|((uint16_t)pcm[2*n+1]<<8));
        if(sample!=(uint16_t)(first+n)) { ++test.invalid;return; }
    }
    if(test.seen[sequence]) { ++test.duplicate;return; }
    test.seen[sequence]=1;++test.received;
    if(test.received==1)test.first_sdu=info->sequence;
    test.last_sdu=info->sequence;
    if(sequence<test.last)++test.reordered;
    test.last=(uint16_t)sequence;
}
void audio_pdu_exercise_receive(const ws63_native_rx *rx)
{
    if(osal_in_interrupt()) { ++test.rx_irq;return; }
    if(!test.active || rx->generation!=test.generation || rx->handle!=test.handle || rx->length!=BYTES ||
       !rx->metadata_valid) { ++test.meta_invalid;return; }
    /* Pattern sequence is a sideband test oracle ONLY. SDU assembly below
     * receives the actual native base + air SN, independently of PCM bytes. */
    unsigned sequence=(unsigned)(rx->payload[0]|((uint16_t)rx->payload[1]<<8));
    sequence=(sequence&0x7fffu)/SAMPLES;
    uint64_t counter=rx->native_base+((rx->air_control>>3)&31u);
    test.rx_meta_hash=metadata_hash(test.rx_meta_hash,(uint16_t)sequence,counter);
    if(!test.rx_samples)test.rx_first=(uint32_t)counter;
    test.rx_last=(uint32_t)counter;
    if(test.rx_samples<8)test.rx_meta[test.rx_samples++]=(metadata_sample){
        (uint32_t)counter,0,rx->native_event,rx->group_counter,rx->air_control,(uint16_t)sequence};
    uint64_t now=uapi_tcxo_get_us();
    audio_result r=audio_periodic_push(&periodic,test.generation,counter,rx->payload,rx->length,now,now+10000u);
    if(r!=AUDIO_OK)++test.meta_invalid;
}
audio_result audio_pdu_exercise_poll(uint64_t t)
{
    if(!test.active)return AUDIO_E_STATE;
    if(test.closing)return AUDIO_OK;
    audio_result collected=collect();if(collected!=AUDIO_OK)return collected;
    collected=audio_periodic_poll(&periodic,t*1000u);if(collected!=AUDIO_OK)return collected;
    uint64_t current=uapi_tcxo_get_us();
    if(!test.source_started) {
        test.source_started=1;
        test.source_origin=WS63_AUDIO_PCM_PREFILL?current:(t+30u)*1000u;
        if(WS63_AUDIO_PCM_PREFILL) {
            audio_result r=ws63_native_tx_start_at(test.handle,test.generation,current+20000u);
            if(r!=AUDIO_OK)return r;
            osal_printk("[AUDIOCTRL] PCM_PREFILL origin=%llu eligible=%llu buffer_us=20000 period_us=10000 credits=2 irq=%d scope=local-tx-not-e2e\r\n",
                (unsigned long long)current,(unsigned long long)(current+20000u),osal_in_interrupt());
        }
    }
    /* A generated frame retains its sample time across credit pressure. Bound
     * catch-up to the real native pool; never synthesize future samples or
     * shift the source clock to hide a missed deadline. */
    for(unsigned budget=0;budget<(WS63_AUDIO_PCM_PREFILL?WS63_TX_CREDITS:1u) && test.next<=FRAMES;budget++) {
        uint64_t generated=test.source_origin+(uint64_t)(test.next-1u)*10000u;
        if(current<generated)break;
        if(WS63_AUDIO_PCM_SOURCE_STALL && test.next>=3 && current>=test.source_origin+20000u && current<test.source_origin+30000u) {
            if(!test.source_stalled) {
                test.source_stalled=1;
                osal_printk("[AUDIOCTRL] PCM_SOURCE_STALL from=%llu until=%llu irq=%d scope=test-source-only\r\n",
                    (unsigned long long)(test.source_origin+20000u),(unsigned long long)(test.source_origin+30000u),osal_in_interrupt());
            }
            break;
        }
        uint8_t pcm[BYTES];
#ifdef WS63_AUDIO_SERVICE_CONFIG
        audio_result rendered=audio_service_session_render((uint64_t)test.next*SAMPLES+(test.role?32768u:0),pcm,BYTES);
        if(rendered!=AUDIO_OK)return rendered;
#else
        for(unsigned n=0;n<SAMPLES;n++) {
            uint16_t sample=(uint16_t)(test.next*SAMPLES+n+(test.role?32768u:0));
            pcm[2*n]=(uint8_t)sample;pcm[2*n+1]=(uint8_t)(sample>>8);
        }
#endif
        uint64_t deadline=WS63_AUDIO_PCM_PREFILL?generated+40000u:(t+30u)*1000u;
        audio_result r=ws63_native_tx_submit(test.handle,test.generation,test.next,pcm,BYTES,deadline);
        if(WS63_AUDIO_PCM_PREFILL && r==AUDIO_E_NO_CREDIT)break;
        if(r!=AUDIO_OK)return r;
        if(test.next==1)test.first_at=t;
        test.last_at=t;++test.next;
    }
    return AUDIO_OK;
}
audio_result audio_pdu_exercise_close(audio_result *verdict)
{
    if(!verdict)return AUDIO_E_ARGUMENT;
    if(!test.active)return AUDIO_E_STATE;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    test.closing=1;
    /* Keep completion collection available after native destruction. */
    if(!test.tx_closed) {
        audio_result collected=collect();if(collected!=AUDIO_OK)return collected;
        sample_pools(2);
        audio_result r=ws63_native_tx_close(test.handle,test.generation);
        if(r!=AUDIO_OK)return r;
        sample_pools(3);
        test.tx_closed=1;
    }
    audio_result r=audio_periodic_stop(&periodic);if(r!=AUDIO_OK)return r;
    uint32_t txpd=list_size(hw_em_tx_desc_get_txpd_free_list()),buffers=list_size(hw_em_get_gle_tx_buff_free_list());
    osal_printk("[AUDIOCTRL] PCM_PDU_RESULT sent=%u native_done=%u expired=%u cancelled=%u rx=%u bytes=%u invalid=%u duplicate=%u reordered=%u rx_irq=%u span_ms=%u txpd_before=%u txpd_after=%u buffers_before=%u buffers_after=%u irq=%d\r\n",
        test.next-1u,test.done,test.expired,test.cancelled,test.received,test.received*BYTES,test.invalid,test.duplicate,test.reordered,test.rx_irq,
        (unsigned)(test.last_at-test.first_at),test.txpd_before,txpd,test.buffers_before,buffers,osal_in_interrupt());
    osal_printk("[AUDIOCTRL] PCM_PDU_DIGEST peer_role=%u fnv1a=%08x bytes=%u irq=%d scope=task-callback-bytes\r\n",
        1u-test.role,test.rx_hash,test.received*BYTES,osal_in_interrupt());
    osal_printk("[AUDIOCTRL] PCM_META_SUMMARY tx_first=%u tx_last=%u rx_first=%u rx_last=%u tx_hash=%08x rx_hash=%08x invalid=%u irq=%d scope=native-counter-ABI\r\n",
        test.tx_first,test.tx_last,test.rx_first,test.rx_last,test.tx_meta_hash,test.rx_meta_hash,test.meta_invalid,osal_in_interrupt());
    const audio_periodic_stats *s=&periodic.stats;
    osal_printk("[AUDIOCTRL] PCM_SDU_RESULT accepted=%u delivered=%u duplicate=%u stale=%u invalid=%u expired=%u overflow=%u used=%u cancelled=%u first=%u last=%u irq=%d scope=periodic-air-SDU-not-service\r\n",
        s->accepted,s->delivered,s->duplicates,s->stale,s->invalid,s->expired,s->overflow,s->used,s->cancelled,test.first_sdu,test.last_sdu,osal_in_interrupt());
    report_observations();
    for(unsigned direction=0;direction<2;direction++)for(unsigned n=0;n<(direction?test.rx_samples:test.tx_samples);n++) {
        const metadata_sample *sample=direction?&test.rx_meta[n]:&test.tx_meta[n];
        osal_printk("[AUDIOCTRL] PCM_META sample=%u rx=%u sequence=%u counter=%u program=%u event=%u group=%u control=%u irq=%d\r\n",
            n,direction,sample->sequence,sample->counter,sample->program_counter,sample->event,sample->group,sample->control,osal_in_interrupt());
    }
    for(unsigned n=0;n<test.tx_samples;n++)osal_printk("[AUDIOCTRL] PCM_TX_TIME sample=%u sequence=%u counter=%u submit=%llu program=%llu returned=%llu irq=%d scope=local-tcxo-not-e2e\r\n",
        n,test.tx_meta[n].sequence,test.tx_meta[n].counter,(unsigned long long)test.submit_time[n],
        (unsigned long long)test.program_time[n],(unsigned long long)test.return_time[n],osal_in_interrupt());
    test.active=0;
    *verdict=test.next==FRAMES+1 && test.done+test.expired+test.cancelled==FRAMES && test.received==FRAMES &&
        !test.invalid && !test.duplicate && !test.reordered && !test.rx_irq && !test.meta_invalid &&
        s->delivered==FRAMES && !s->used && !s->cancelled && txpd==test.txpd_before && buffers==test.buffers_before?AUDIO_OK:AUDIO_E_DATA;
    osal_printk("[AUDIOCTRL] PCM_PDU_VERDICT result=%d retired=1 irq=%d\r\n",*verdict,osal_in_interrupt());
    return AUDIO_OK;
}
void audio_pdu_exercise_report(void)
{
    ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
    osal_printk("[AUDIOCTRL] PCM_PDU_FAULT sent=%u native_done=%u expired=%u cancelled=%u rx=%u invalid=%u duplicate=%u reordered=%u span_ms=%u programmed=%u returned=%u free=%u queued=%u inflight=%u completed=%u native_invalid=%u irq=%d\r\n",
        test.next-1u,test.done,test.expired,test.cancelled,test.received,test.invalid,test.duplicate,test.reordered,
        (unsigned)(test.last_at-test.first_at),s.programmed,s.returned,s.free,s.queued,s.inflight,s.completed,s.invalid,osal_in_interrupt());
}
