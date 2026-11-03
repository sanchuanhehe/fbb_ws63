/* Exercise actual large fixed copies/callbacks with an injected internal
 * format. Normal CONFIGURE still rejects it; this is NOT negotiated PCM. */
#include "audio_internal.h"
#include "ws63_audio_periodic.h"
#include "ws63_audio_media.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
_Static_assert(AUDIO_MAX_SDU==1440,"large-pool fixture only");
static struct {
    audio_context core;audio_pcm_format format;
    uint64_t now;unsigned depth,rx,consume,sent,lost;
    const uint8_t *borrowed;uint32_t ticket;
    uint8_t input[1440],expected[1440];
} f;
static uintptr_t take(void *u) { (void)u;return f.depth++; }
static void give(void *u,uintptr_t k) { (void)u;assert(f.depth==k+1);f.depth=(unsigned)k; }
static int irq(void *u) { (void)u;return 0; }
static uint64_t clock_now(void *u) { (void)u;return f.now; }
static audio_result request(void *u,audio_operation op,uint32_t generation,uint32_t token,const audio_pcm_format *format)
{ (void)u;(void)format;assert(!f.depth && op==AUDIO_STOP);return audio_backend_complete(&f.core,generation,token,AUDIO_OK); }
static audio_result transmit(void *u,uint32_t generation,uint32_t ticket,const uint8_t *pcm,uint16_t length,uint64_t deadline)
{
    (void)u;assert(!f.depth && generation==1 && length==1440 && deadline>f.now);
    assert(!memcmp(pcm,f.expected,1440));f.borrowed=pcm;f.ticket=ticket;return AUDIO_OK;
}
static void receive(void *u,audio_stream_handle stream,const uint8_t *pcm,const audio_rx_info *info)
{
    (void)u;assert(!f.depth && stream.id==2);
    if(info->status==AUDIO_RX_LOST) { assert(!pcm && !info->length);++f.lost;return; }
    assert(info->status==AUDIO_RX_VALID && info->length==1440 && !memcmp(pcm,f.expected,1440));++f.rx;
}
static void sent(void *u,audio_stream_handle stream,uint32_t ticket,audio_result result)
{ (void)u;assert(!f.depth && stream.id==1 && ticket==f.ticket && result==AUDIO_E_TX_UNCONFIRMED);++f.sent; }
static void consume(void *u,const uint8_t *pcm,uint16_t length,uint16_t sequence,uint64_t due,int missing)
{ (void)u;assert(!f.depth && !missing && !sequence && due==f.now && length==1440 && !memcmp(pcm,f.expected,1440));++f.consume; }
int main(void)
{
    f.now=1000000;f.format=(audio_pcm_format){48000,5000,1440,24,2,1,1};
    audio_backend b={.capabilities=AUDIO_BACKEND_REQUIRED,.tx_credits=8,.lock=take,.unlock=give,.in_isr=irq,
        .now_us=clock_now,.request=request,.transmit=transmit};
    audio_callbacks cb={.receive=receive,.sent=sent,.consume=consume};
    assert(audio_core_init(&f.core,&b,&cb)==AUDIO_OK && audio_pool_capacity()==1440);
    assert(audio_request(&f.core,AUDIO_CONFIGURE,&f.format)==AUDIO_E_UNSUPPORTED);
    /* Pool mechanic fixture ONLY: bypass no protocol claim or production gate. */
    f.core.format=f.format;f.core.state=AUDIO_STREAMING;
    f.core.streaming_since=f.core.last_rx_us=f.now; /* Same initial watchdog epoch as START. */
    assert(audio_pcm_generate_frame(&f.format,AUDIO_PCM_RANDOM,0x763,123,f.expected,1440)==AUDIO_OK);
    memcpy(f.input,f.expected,1440);uint32_t ticket=0;
    audio_stream_handle tx={1,1},rx={1,2};
    assert(audio_submit(&f.core,tx,f.input,1440,f.now,&ticket)==AUDIO_OK);
    memset(f.input,0x55,1440);assert(audio_poll(&f.core)==AUDIO_OK && f.borrowed);
    assert(!memcmp(f.borrowed,f.expected,1440));
    assert(audio_backend_tx_done(&f.core,1,ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.sent==1);
    audio_rx_info info={.sequence=0,.length=1440,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    memcpy(f.input,f.expected,1440);assert(audio_backend_receive(&f.core,rx,f.input,&info)==AUDIO_OK);
    memset(f.input,0x77,1440);assert(audio_poll(&f.core)==AUDIO_OK && f.rx==1 && !f.consume);
    f.now+=60000;assert(audio_poll(&f.core)==AUDIO_OK && f.consume==1);
    /* Guard fixed copies even against an inconsistent internal format. */
    f.core.format.sdu_bytes=1441;info.length=1441;
    assert(audio_submit(&f.core,tx,f.input,1441,f.now,&ticket)==AUDIO_E_ARGUMENT);
    assert(audio_backend_receive(&f.core,rx,f.input,&info)==AUDIO_E_DATA);
    f.core.format=f.format;info.length=1440;
    memcpy(f.input,f.expected,1440);
    for(unsigned n=0;n<12;n++) { info.sequence=(uint16_t)(n+1);assert(audio_backend_receive(&f.core,rx,f.input,&info)==AUDIO_OK); }
    info.sequence=13;assert(audio_backend_receive(&f.core,rx,f.input,&info)==AUDIO_E_QUEUE_FULL);
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    audio_stats stats;audio_get_stats(&f.core,&stats);
    assert(!stats.tx_used && !stats.rx_used && stats.credits==8 && stats.rx_cancel_before==12 && f.rx==1);
    static audio_periodic_rx periodic;audio_stream_handle stream={9,2};
    assert(audio_periodic_init(&periodic,stream,1440,720,&cb)==AUDIO_OK);
    assert(audio_periodic_push(&periodic,9,0,f.input,720,f.now,f.now+20000)==AUDIO_OK && f.rx==1);
    memset(f.input,0,720);
    assert(audio_periodic_push(&periodic,9,1,f.expected+720,720,f.now,f.now+20000)==AUDIO_OK && f.rx==2);
    assert(audio_periodic_push(&periodic,9,2,f.expected,720,f.now,f.now+1000)==AUDIO_OK);
    assert(audio_periodic_poll(&periodic,f.now+1000)==AUDIO_OK && f.lost==1 && !periodic.stats.used);
    assert(audio_periodic_stop(&periodic)==AUDIO_OK);
    static audio_reassembly dli;const uint8_t *sdu=NULL;uint16_t bytes=0;
    audio_reassembly_reset(&dli,9);
    assert(audio_reassembly_push(&dli,9,AUDIO_FRAGMENT_FIRST,7,1440,f.expected,720,f.now,f.now+1000,&sdu,&bytes)==AUDIO_OK);
    assert(audio_reassembly_push(&dli,9,AUDIO_FRAGMENT_LAST,7,1440,f.expected+720,720,f.now,f.now+1000,&sdu,&bytes)==AUDIO_OK);
    assert(bytes==1440 && !memcmp(sdu,f.expected,1440));
    puts("1440B public pools, callbacks, cancel and assembly PASS; injected format/model backend, no protocol or radio acceptance");
    return 0;
}
