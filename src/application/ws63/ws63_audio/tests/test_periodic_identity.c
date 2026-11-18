/* Actual codec/accepted-identity/assembler. Clocks and wire admission are
 * fixtures; no Controller BODY-mode, native counter or radio proof. */
#include "ws63_audio_periodic.h"
#include "audio_iob_frame.h"
#include "audio_iob_plan.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>
static audio_periodic_rx rx,saved;
static uint8_t pcm[320],body[323];
static uint64_t now,slow;
static unsigned reads,calls,valid,lost;
static uint16_t sequence[16];
static audio_result clock_read(void *u,uint64_t *out)
{ (void)u;++reads;*out=now;return AUDIO_OK; }
static void receive(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    (void)u;assert(rx.busy && h.generation==7 && calls<16);
    sequence[calls++]=info->sequence;
    if(info->status==AUDIO_RX_VALID) {
        assert(info->length==320 && !memcmp(p,pcm,320));++valid;
    } else { assert(info->status==AUDIO_RX_LOST && !p && !info->length);++lost; }
    assert(audio_periodic_push_identified(&rx,7,NULL,body,163,10000,12000,NULL)==AUDIO_E_ARGUMENT);
    assert(audio_periodic_stop(&rx)==AUDIO_E_CONTEXT);now+=slow;
}
static void open_rx(void)
{
    memset(&rx,0,sizeof(rx));reads=calls=valid=lost=0;slow=0;now=1;
    const audio_callbacks cb={.receive=receive};
    assert(audio_periodic_init_timed(&rx,(audio_stream_handle){7,2},320,160,&cb,clock_read,NULL)==AUDIO_OK);
    for(unsigned n=0;n<320;n++)pcm[n]=(uint8_t)(n*37u+11u);
}
static audio_iob_wire wire(unsigned count)
{
    audio_iob_wire w={.instant=AUDIO_RADIO_MASK-79u,.group_interval=80u*count,
        .first_sdu=320,.second_sdu=320,.first_pdu=160,.second_pdu=160,
        .first_period_us=10000,.second_period_us=10000,.first_flush=1,.second_flush=1,
        .first_new_packets=2u*count,.second_new_packets=2u*count,.anchor_delay_us=8001};return w;
}
static audio_iob_periodic_identity identity(const audio_iob_wire *w,uint64_t origin,
    uint64_t anchor,uint64_t group,unsigned ordinal)
{
    audio_iob_periodic_identity id;
    assert(audio_iob_periodic_identify_at(w,1,origin,anchor,origin+group*w->first_new_packets,
        (uint8_t)ordinal,&id)==AUDIO_OK);return id;
}
static size_t encode(const audio_iob_periodic_identity *id)
{
    const audio_iob_periodic_geometry g={320,160};size_t size=0;
    assert(audio_iob_periodic_sdu_encode(&g,id->sdu_in_group,id->fragment,pcm,320,
        body,sizeof(body),&size)==AUDIO_OK && size==163);return size;
}
static audio_result push(const audio_iob_periodic_identity *id,uint64_t due)
{ size_t size=encode(id);return audio_periodic_push_identified(&rx,7,id,body,size,due,due+2000,NULL); }
static void axes(void)
{
    const uint64_t origins[]={0,17,88,UINT64_C(0x100000007)};
    const uint64_t groups[]={0,5,32767,32768,65535,UINT64_C(0x100000001)};
    for(unsigned n=1;n<=3;n++)for(unsigned o=0;o<4;o++)for(unsigned g=0;g<6;g++) {
        open_rx();audio_iob_wire w=wire(n);
        for(unsigned sdu=0;sdu<n;sdu++) {
            uint64_t due=10000u+sdu*10000u;
            for(unsigned reverse=2;reverse;reverse--) {
                audio_iob_periodic_identity id=identity(&w,origins[o],groups[g],groups[g],sdu*2u+reverse-1u);
                assert(id.sdus_per_group==n && id.pdus_per_sdu==2 && push(&id,due)==AUDIO_OK);
            }
        }
        assert(!calls && rx.stats.used==n);
        for(unsigned sdu=0;sdu<n;sdu++) {
            now=10000u+sdu*10000u;
            assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && valid==sdu+1u &&
                sequence[sdu]==(uint16_t)(groups[g]*n+sdu));
        }
        assert(!lost && !rx.stats.used && audio_periodic_stop(&rx)==AUDIO_OK);
    }
}
static void invalid_identity(void)
{
    open_rx();audio_iob_wire w=wire(2);audio_iob_periodic_identity good=identity(&w,17,0,5,2);
    for(unsigned kind=0;kind<13;kind++) {
        audio_iob_periodic_identity id=good;audio_result expected=AUDIO_E_DATA;
        if(kind==0)id.sdu++;
        if(kind==1)id.ordinal++;
        if(kind==2)id.fragment=2;
        if(kind==3)id.sdu_in_group=2;
        if(kind==4)id.pdus_per_sdu=1;
        if(kind==5)id.sdus_per_group=8;
        if(kind==6)id.counter=1;
        if(kind==7)id.delivery.fine_us=125;
        if(kind==8)id.delivery.coarse=AUDIO_RADIO_MASK+1u;
        if(kind==9)id.counter=UINT64_C(1)<<39;
        if(kind==10)id.group=UINT64_C(1)<<39;
        size_t size=encode(&good);saved=rx;unsigned before=reads;
        audio_delivery_projection projection={.protocol_tick=good.delivery.coarse,
            .protocol_fine_us=good.delivery.fine_us,.earliest_us=10000,.latest_us=10000,
            .mapping_sequence=1,.schedule_epoch=3,.kind=AUDIO_DELIVERY_CONDITIONAL_PROJECTION};
        if(kind==11)projection.protocol_tick^=1u;
        if(kind==12)projection.protocol_fine_us++;
        assert(audio_periodic_push_identified(&rx,7,&id,body,size,10000,12000,
            kind>=11?&projection:NULL)==expected && !memcmp(&saved,&rx,sizeof(rx)) && reads==before);
    }
    saved=rx;unsigned before=reads;encode(&good);
    assert(audio_periodic_push_identified(&rx,6,&good,body,163,10000,12000,NULL)==AUDIO_E_STALE);
    assert(audio_periodic_push_identified(&rx,7,(const audio_iob_periodic_identity *)(const void *)&rx,
        body,163,10000,12000,NULL)==AUDIO_E_ARGUMENT);
    body[2]^=1u;assert(audio_periodic_push_identified(&rx,7,&good,body,163,10000,12000,NULL)==AUDIO_E_DATA);
    encode(&good);body[0]^=2u;assert(audio_periodic_push_identified(&rx,7,&good,body,163,10000,12000,NULL)==AUDIO_E_DATA);
    assert(!memcmp(&saved,&rx,sizeof(rx)) && reads==before && audio_periodic_stop(&rx)==AUDIO_OK);
}
static void duplicates_and_missing(void)
{
    open_rx();audio_iob_wire w=wire(1);
    audio_iob_periodic_identity a=identity(&w,17,0,5,0),b=identity(&w,17,0,5,1);
    assert(push(&b,10000)==AUDIO_OK && push(&b,10000)==AUDIO_E_STALE && push(&a,10000)==AUDIO_OK);
    now=10000;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && valid==1 && sequence[0]==5);
    now++;a=identity(&w,17,0,6,0);assert(push(&a,20000)==AUDIO_OK);
    now=20000;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && lost==1 && sequence[1]==6);
    b=identity(&w,17,0,6,1);now=20001;assert(push(&b,20000)==AUDIO_E_TIMEOUT);
    assert(rx.stats.duplicates==1 && !rx.stats.used && audio_periodic_stop(&rx)==AUDIO_OK);
}
static void reanchor(void)
{
    open_rx();audio_iob_wire old=wire(1),next=old;next.instant=100;
    audio_iob_periodic_identity a=identity(&old,17,0,65535,0),b=identity(&old,17,0,65535,1);
    assert(push(&b,10000)==AUDIO_OK && push(&a,10000)==AUDIO_OK);
    now=10000;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && sequence[0]==65535);
    a=identity(&next,17,65536,65536,0);b=identity(&next,17,65536,65536,1);
    now++;assert(a.group_start.coarse==100 && a.sdu==65536 && push(&a,20000)==AUDIO_OK && push(&b,20000)==AUDIO_OK);
    now=20000;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && sequence[1]==0 && valid==2);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
}
static void deadlines(void)
{
    for(unsigned phase=0;phase<3;phase++) {
        open_rx();audio_iob_wire w=wire(1);
        audio_iob_periodic_identity a=identity(&w,88,0,5,0),b=identity(&w,88,0,5,1);
        now=9999u+phase;
        assert(push(&a,10000)==(phase?AUDIO_E_TIMEOUT:AUDIO_OK));
        assert(push(&b,10000)==(phase?AUDIO_E_TIMEOUT:AUDIO_OK));
        assert(!calls && rx.stats.used==(phase?0u:1u));
        if(!phase) { now=12000;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && lost==1 && !valid); }
        assert(audio_periodic_stop(&rx)==AUDIO_OK);
    }
    open_rx();audio_iob_wire w=wire(1);
    for(unsigned n=0;n<2;n++)for(unsigned f=0;f<2;f++) {
        audio_iob_periodic_identity id=identity(&w,17,0,5u+n,f);assert(push(&id,10000u+n*10000u)==AUDIO_OK);
    }
    slow=15000;now=10000;
    assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && valid==1 && lost==1 && sequence[0]==5 && sequence[1]==6);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
}
static void stop_restart(void)
{
    open_rx();audio_iob_wire w=wire(1);audio_iob_periodic_identity id=identity(&w,17,0,5,0);
    assert(push(&id,10000)==AUDIO_OK && audio_periodic_stop(&rx)==AUDIO_OK && rx.stats.cancelled==1);
    assert(push(&id,10000)==AUDIO_E_STATE);
    const audio_callbacks cb={.receive=receive};
    assert(audio_periodic_init_timed(&rx,(audio_stream_handle){8,2},320,160,&cb,clock_read,NULL)==AUDIO_OK);
    assert(push(&id,10000)==AUDIO_E_STALE && !rx.stats.used && !calls);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
}
/* Exercise the actual complete-SDU framed/timed chain at39-bit and public
 *16-bit wrap boundaries, alongside all unchanged two-fragment cases above. */
static void one_fragment(void)
{
    const uint64_t groups[]={0,1,65535,65536,UINT64_C(0xffffffff),UINT64_C(0x100000000),
        (UINT64_C(1)<<39)-2u,(UINT64_C(1)<<39)-1u};
    for(unsigned n=0;n<sizeof(groups)/sizeof(groups[0]);n++)for(unsigned phase=0;phase<3;phase++) {
        open_rx();assert(audio_periodic_stop(&rx)==AUDIO_OK);
        const audio_callbacks cb={.receive=receive};
        assert(audio_periodic_init_timed(&rx,(audio_stream_handle){7,2},320,320,&cb,clock_read,NULL)==AUDIO_OK);
        audio_iob_wire w=wire(1);w.first_pdu=w.second_pdu=320;w.first_new_packets=w.second_new_packets=1;
        audio_iob_periodic_identity id=identity(&w,0,groups[n],groups[n],0);
        assert(id.group==groups[n] && id.sdu==groups[n] && id.pdus_per_sdu==1 && !id.fragment);
        const audio_iob_periodic_geometry geometry={320,320};size_t bytes=0;
        assert(audio_iob_periodic_sdu_encode(&geometry,0,0,pcm,320,body,sizeof(body),&bytes)==AUDIO_OK && bytes==323);
        assert(body[0]==0 && body[1]==10 && body[2]==0);
        now=9999u+phase;
        assert(audio_periodic_push_identified(&rx,7,&id,body,bytes,10000,12000,NULL)==(phase?AUDIO_E_TIMEOUT:AUDIO_OK));
        if(!phase) {
            assert(audio_periodic_push_identified(&rx,7,&id,body,bytes,10000,12000,NULL)==AUDIO_E_STALE);
            now=10000;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && valid==1 && !lost && sequence[0]==(uint16_t)groups[n]);
        } else assert(!valid && !calls && !rx.stats.used);
        assert(audio_periodic_stop(&rx)==AUDIO_OK);
    }
}
int main(int argc,char **argv)
{
    assert(argc==2);switch(atoi(argv[1])) {
    case 0:axes();break;case 1:invalid_identity();break;case 2:duplicates_and_missing();break;
    case 3:reanchor();break;case 4:deadlines();break;case 5:stop_restart();break;case 6:one_fragment();break;default:assert(0);
    } return 0;
}
