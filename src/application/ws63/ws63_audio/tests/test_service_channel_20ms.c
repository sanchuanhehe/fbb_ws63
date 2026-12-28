/* Actual service owner/channel/assembler + candidate profile; native boundaries
 * modeled. Neither these callbacks nor row admission are RF acceptance. */
#include "service_channel_stubs.h"
#include "audio_ws63_profile.h"
#include "audio_iob_airtime.h"
static unsigned frames;
static uint16_t expected_bytes;
static uint8_t pattern[AUDIO_MAX_SDU];
static void reject_unprepared_period(uint8_t role)
{
    static ws63_service_channel s;audio_as_owner o;
    test_sdu=640;test_period=20000;setup(&s,&o,role,30u+role);
    memset(o.ap,0,sizeof(o.ap));
    audio_pcm_format f=audio_pcm_16k(10000);
    audio_as_sle_qos q={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,
        .buffer_ms=60,.set_id=2,.group_id=3};
    uint8_t request[96]={1,1,1,0,0},reply[8];size_t n=0;
    assert(audio_as_encode_pcm_configuration(&f,&q,7,request+5,sizeof(request)-5,&n)==AUDIO_OK);
    request[3]=(uint8_t)n;request[4]=(uint8_t)(n>>8);
    uint16_t length=sizeof(reply);unsigned before=opens;
    assert(audio_as_owner_method(&o,o.generation,17,0,request,(uint16_t)(n+5),reply,&length)==0);
    /* Actual CONFIGURE method must reject before publishing either AP or
     * touching the native owner. An idle/missing parent does not alter policy. */
    assert(length==5 && reply[0]==1 && reply[1]==1 && reply[2]==1 && reply[3]==0x87 && reply[4]==3);
    assert(!o.ap[0].present && !o.ap[1].present && !o.queued && !o.inflight && opens==before);
    assert(audio_ws63_pcm_format_supported(&f)==AUDIO_E_UNSUPPORTED);
    audio_as_configuration ap[2]={0};
    ap[0]=(audio_as_configuration){.present=7,.format=f,.qos=q};ap[1]=ap[0];
    audio_iob_wire out,saved;memset(&out,0xa5,sizeof(out));saved=out;
    assert(audio_ws63_pcm_pair(ap)==AUDIO_E_UNSUPPORTED);
    assert(audio_ws63_pcm_proposal(ap,role,0x123456,3220,&out)==AUDIO_E_UNSUPPORTED);
    assert(!memcmp(&out,&saved,sizeof(out)));
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
}
static void checked_rx(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    (void)u;assert(!irq && tid==15 && h.id==2 && h.generation==1);
    assert(info->status==AUDIO_RX_VALID && info->length==expected_bytes);
    assert(!memcmp(p,pattern,expected_bytes));++frames;
}
static void cycle(uint8_t role,uint16_t bytes,uint32_t period,uint32_t gen)
{
    static ws63_service_channel s;audio_as_owner o;
    test_sdu=expected_bytes=bytes;test_period=period;setup(&s,&o,role,gen);
    /* Pair must not mix periods, even with otherwise valid PCM/QoS. */
    audio_as_configuration other=o.ap[1];other.format=audio_pcm_16k(period==20000?10000:20000);
    other.qos.interval_us=other.format.interval_us;other.qos.maximum_sdu=other.format.sdu_bytes;
    audio_as_outcome outcome={0};o.configure(o.channel_user,1,&o.ap[0],&other,&outcome);
    assert(outcome.code==7 && outcome.length==1 && outcome.information[0]==3 && !o.queued);
    audio_iob_wire w;
    assert(audio_ws63_pcm_proposal(o.ap,role,0x123456,3220,&w)==AUDIO_OK);
    assert(w.first_sdu==bytes && w.first_pdu==bytes+7u && w.group_interval==period/125);
    assert(w.first_max_time==(bytes==640?44:23) && w.event_interval==(bytes==640?88:46));
    audio_iob_direction d={.frame=0,.bandwidth=0,.pilot=3,.crc_type=0,
        .feedback=26,.pdu_max=(uint16_t)w.first_pdu,.storage_bytes=(uint16_t)w.first_pdu};uint32_t airtime=0;
    assert(audio_iob_gfsk_airtime(NULL,&d,&airtime)==AUDIO_OK);
    assert(airtime==(bytes==640?5282u:2722u) && (airtime+249u)/125u==w.first_max_time);
    audio_iob_wire invalid=w;invalid.second_max_time--;
    assert(!audio_ws63_pcm_peer_supported(o.ap,role,&invalid));
    method(&o,2,0);
    if(role)assert(ws63_service_channel_event(&s,gen,WS63_LLCP_RX,34,&w,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    if(!role)assert(ws63_service_channel_event(&s,gen,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
    assert(s.rx.max_sdu==bytes && s.rx.max_pdu==bytes+7 && s.rx.fragments==1);
    audio_callbacks cb={.receive=checked_rx,.sent=sent_pcm};
    assert(ws63_service_channel_media(&s,1,&cb)==AUDIO_OK);
    uint8_t start[3]={3,1,2},answer[6];uint16_t length=sizeof(answer);
    assert(!audio_as_owner_method(&o,gen,17,0,start,sizeof(start),answer,&length));
    radio_status.active=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
    assert(ws63_service_channel_source_start(&s,1)==AUDIO_OK);
    assert(ws63_service_channel_submit(&s,1,1,pattern,(uint16_t)(bytes-1),now+20000)==AUDIO_E_ARGUMENT);
    assert(!tx_inflight);
    assert(ws63_service_channel_submit(&s,1,1,pattern,bytes,now+20000)==AUDIO_OK);
    assert(ws63_service_channel_submit(&s,1,2,pattern,bytes,now+20000)==AUDIO_E_NO_CREDIT);
    tx_done=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && !tx_inflight);
    ws63_native_rx input={.generation=gen,.handle=3,.stream_epoch=rx_epoch,
        .metadata_valid=1,.status=0x8000,.length=bytes,.native_base=1000};
    memcpy(input.payload,pattern,bytes);unsigned before=frames;
    native_rx(&input,native_user);assert(frames==before+1);
    native_rx(&input,native_user);assert(frames==before+1 && s.rx.stats.duplicates==1);
    input.native_base++;input.length=(uint16_t)(bytes+1);
    native_rx(&input,native_user);assert(frames==before+1 && s.rx_push_failed==2);
    radio_status.losses=radio_status.lost=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
    radio_status.lost=0;radio_status.recovered=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
    assert(s.rx.max_sdu==bytes && s.rx.max_pdu==bytes+7);
    input.length=bytes;input.stream_epoch=rx_epoch;native_rx(&input,native_user);assert(frames==before+2);
    method(&o,4,0);assert(ws63_service_channel_poll(&s)==AUDIO_OK && !o.streaming && !s.rx.initialized);
    method(&o,5,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && !o.associated && !tx_live && !s.rx.stats.used);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
}
int main(void)
{
    assert(AUDIO_WS63_PCM_CAPACITY==640 && AUDIO_WS63_PCM_DEFAULT_PERIOD_US==20000);
    for(unsigned i=0;i<sizeof(pattern);i++)pattern[i]=(uint8_t)(i*37u+11u);
    for(uint8_t role=0;role<2;role++) {
        reject_unprepared_period(role);
        cycle(role,640,20000,10u+role);
    }
    puts("Candidate20ms data path and early10ms rejection: host only, native mocked");
    return 0;
}
