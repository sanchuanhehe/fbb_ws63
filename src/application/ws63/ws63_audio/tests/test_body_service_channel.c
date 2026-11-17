/* Actual service channel, owner, SDU codec and reassembly. Native device,
 * clocks/transport/retirement are fixtures, never RF/negotiation evidence. */
#include "service_channel_stubs.h"
static unsigned received_frames;
static uint8_t pcm[320];
int osal_printk(const char *format,...)
{assert(!irq && tid==15 && strstr(format,"BODY_TRANSPORT"));return 0;}
static void body_receive(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    (void)u;assert(!irq && tid==15 && h.id==2 && i->status==AUDIO_RX_VALID && i->length==320 &&
        i->sequence==1000 && !i->reference_us && !i->delivery.version && !memcmp(p,pcm,320));++received_frames;
}
int main(void)
{
    for(uint8_t role=0;role<2;role++) {
        static ws63_service_channel s;audio_as_owner owner;setup(&s,&owner,role,20u+role);
        unsigned before_opens=tx_opens;received_frames=0;
        method(&owner,2,0);
        if(role)assert(ws63_service_channel_event(&s,owner.generation,WS63_LLCP_RX,34,&sent,AUDIO_OK)==AUDIO_OK);
        assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
        if(!role)assert(ws63_service_channel_event(&s,owner.generation,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
        observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && tx_opens==before_opens+1u && s.rx.max_pdu==320);
        const audio_callbacks cb={.receive=body_receive,.sent=sent_pcm};
        assert(ws63_service_channel_media(&s,1,&cb)==AUDIO_OK);
        uint8_t begin[3]={3,1,2},answer[6];uint16_t answer_length=sizeof(answer);
        assert(!audio_as_owner_method(&owner,owner.generation,17,0,begin,sizeof(begin),answer,&answer_length) && answer_length==4 && !answer[3]);
        radio_status.active=1;
        assert(ws63_service_channel_poll(&s)==AUDIO_OK);
        assert(ws63_service_channel_source_start(&s,1)==AUDIO_OK);
        for(unsigned i=0;i<320;i++)pcm[i]=(uint8_t)(i*37u+role*91u);
        assert(ws63_service_channel_submit_origin(&s,1,1,pcm,320,now,now+10000)==AUDIO_OK && tx_inflight);
        assert(ws63_service_channel_submit_origin(&s,1,2,pcm,320,now,now+10000)==AUDIO_E_NO_CREDIT);
        assert(tx_origin_stream==1 && tx_origin_parent==owner.generation && tx_origin_us==now);
        tx_done=1;uint16_t collected=0;
        assert(ws63_service_channel_collect_tx(&s,1,&collected)==AUDIO_OK && collected==1 && ws63_service_tx_quiet(&s.tx_sdus)==AUDIO_OK);
        ws63_native_rx input={.generation=owner.generation,.handle=3,.stream_epoch=rx_epoch,
            .metadata_valid=1,.status=0x8000,.length=323,.native_base=1000};
        const audio_iob_periodic_geometry geometry={320,320};size_t written=0;
        assert(audio_iob_periodic_sdu_encode(&geometry,0,0,pcm,320,input.payload,sizeof(input.payload),&written)==AUDIO_OK && written==323);
        input.payload[2]=1;native_rx(&input,native_user);assert(!received_frames && s.rx_push_failed==1);
        input.payload[2]=0;input.length=322;native_rx(&input,native_user);assert(!received_frames && s.rx_push_failed==2);
        input.length=323;native_rx(&input,native_user);assert(received_frames==1 && s.rx_pushed==1);
        memset(input.payload,0xd7,sizeof(input.payload));
        method(&owner,4,0);assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.ready && tx_live && tx_paused);
        native_rx(&input,native_user);assert(received_frames==1);
        assert(ws63_service_channel_media(&s,2,&cb)==AUDIO_OK);answer_length=sizeof(answer);
        assert(!audio_as_owner_method(&owner,owner.generation,17,0,begin,sizeof(begin),answer,&answer_length) && !answer[3]);
        assert(ws63_service_channel_poll(&s)==AUDIO_OK && tx_opens==before_opens+1u);
        assert(ws63_service_channel_source_start(&s,2)==AUDIO_OK);
        method(&owner,4,0);assert(ws63_service_channel_poll(&s)==AUDIO_OK);
        method(&owner,5,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
        retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && !tx_live && !s.ready);
        assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    }
    puts("BODY transport MODEL: actual channel/codec/identity/SDU retirement and retained STOP/START; native device fixtures, NOT RF header-owner proof");return 0;
}
