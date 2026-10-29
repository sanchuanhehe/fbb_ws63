#include "ws63_audio_periodic.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static audio_periodic_rx rx;
static unsigned callbacks;
static uint16_t wanted_sequence,wanted_length;
static audio_rx_status wanted_status;
static uint8_t expected[640];
static void receive(void *user,audio_stream_handle stream,const uint8_t *pcm,const audio_rx_info *info)
{
    assert(user==&rx && stream.id==2 && stream.generation==7);
    assert(info->sequence==wanted_sequence && info->length==wanted_length && info->status==wanted_status);
    assert(info->time_quality==AUDIO_TIME_LOCAL && !info->reference_us && !info->time_error_us);
    assert(!info->length || !memcmp(pcm,expected,info->length));
    assert(audio_periodic_stop(&rx)==AUDIO_E_CONTEXT);
    assert(audio_periodic_poll(&rx,0)==AUDIO_E_CONTEXT);
    assert(audio_periodic_push(&rx,7,0,NULL,0,0,1)==AUDIO_E_CONTEXT);
    ++callbacks;
}
static void want(uint16_t sequence,audio_rx_status status,uint16_t length)
{ wanted_sequence=sequence;wanted_status=status;wanted_length=length; }
static void open_rx(uint16_t sdu,uint16_t pdu)
{
    audio_callbacks cb={.receive=receive,.user=&rx};
    assert(audio_periodic_init(&rx,(audio_stream_handle){7,2},sdu,pdu,&cb)==AUDIO_OK);
    assert(audio_periodic_init(&rx,(audio_stream_handle){7,2},sdu,pdu,&cb)==AUDIO_E_BUSY);
}
int main(void)
{
    for(unsigned n=0;n<640;n++)expected[n]=(uint8_t)(n*17+3);
    open_rx(640,327);
    assert(audio_periodic_push(&rx,8,200,expected,327,10,100)==AUDIO_E_STALE);
    /* Last fragment first; standard counter200/201 -> SDU100. */
    assert(audio_periodic_push(&rx,7,201,expected+327,313,10,100)==AUDIO_OK && !callbacks);
    assert(audio_periodic_push(&rx,7,201,expected+327,313,11,900)==AUDIO_E_STALE);
    want(100,AUDIO_RX_VALID,640);
    assert(audio_periodic_push(&rx,7,200,expected,327,12,100)==AUDIO_OK && callbacks==1);
    assert(!rx.stats.used && rx.stats.delivered==1 && rx.stats.duplicates==1);
    assert(audio_periodic_push(&rx,7,201,expected+327,313,13,100)==AUDIO_E_STALE);
    /* Truncated first part cannot be silently concatenated with later bytes. */
    assert(audio_periodic_push(&rx,7,202,expected,300,14,100)==AUDIO_OK);
    want(101,AUDIO_RX_INVALID,0);
    assert(audio_periodic_push(&rx,7,203,expected+327,313,15,100)==AUDIO_E_DATA && callbacks==2);
    /* Short SDU uses empty padding, preserving its actual length. */
    assert(audio_periodic_push(&rx,7,204,expected,300,16,100)==AUDIO_OK);
    want(102,AUDIO_RX_VALID,300);
    assert(audio_periodic_push(&rx,7,205,NULL,0,17,100)==AUDIO_OK && callbacks==3);
    assert(audio_periodic_push(&rx,7,206,expected,327,18,50)==AUDIO_OK);
    assert(audio_periodic_push(&rx,7,206,expected,327,19,500)==AUDIO_E_STALE);
    want(103,AUDIO_RX_LOST,0);
    assert(audio_periodic_poll(&rx,50)==AUDIO_OK && callbacks==4 && !rx.stats.used);
    assert(audio_periodic_push(&rx,7,207,expected+327,313,51,500)==AUDIO_E_STALE);
    /* Conflicting retransmission retires the whole partial copy. */
    assert(audio_periodic_push(&rx,7,208,expected,327,52,100)==AUDIO_OK);
    uint8_t bad[327];memcpy(bad,expected,327);bad[25]^=1;want(104,AUDIO_RX_INVALID,0);
    assert(audio_periodic_push(&rx,7,208,bad,327,53,100)==AUDIO_E_DATA && callbacks==5);
    assert(audio_periodic_stop(&rx)==AUDIO_OK && !rx.stats.used);
    open_rx(640,327);
    for(unsigned n=0;n<AUDIO_RX_SLOTS;n++)assert(audio_periodic_push(&rx,7,2*n,expected,327,0,100)==AUDIO_OK);
    assert(audio_periodic_push(&rx,7,24,expected,327,0,100)==AUDIO_E_QUEUE_FULL);
    assert(rx.stats.used==12 && rx.stats.high_water==12 && rx.stats.overflow==1);
    assert(audio_periodic_stop(&rx)==AUDIO_OK && rx.stats.cancelled==12 && !rx.stats.used);
    open_rx(320,327);
    want(65535,AUDIO_RX_VALID,320);
    assert(audio_periodic_push(&rx,7,65535,expected,320,0,100)==AUDIO_OK);
    want(0,AUDIO_RX_VALID,320);
    assert(audio_periodic_push(&rx,7,65536,expected,320,1,100)==AUDIO_OK);
    assert(audio_periodic_push(&rx,7,65400,expected,320,2,100)==AUDIO_E_STALE);
    want(1,AUDIO_RX_VALID,0);
    assert(audio_periodic_push(&rx,7,65537,NULL,0,3,100)==AUDIO_OK);
    assert(audio_periodic_push(&rx,7,65538,expected,321,4,100)==AUDIO_E_DATA);
    assert(audio_periodic_push(&rx,7,65538,expected,320,100,100)==AUDIO_E_TIMEOUT);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
    puts("Periodic air SDU model PASS: sequence,320/640,order,loss,duplicates,bounds,ownership; no RF claim");
    return 0;
}
