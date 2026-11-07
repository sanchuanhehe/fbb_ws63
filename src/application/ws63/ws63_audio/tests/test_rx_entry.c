/* Real service RX callback/assembler, modeled native queue and clock. */
#define main original_timing_model_main
#include "test_service_timing.c"
#undef main
static ws63_native_rx pending_rx;
static unsigned pending_records,entry_polls;
static audio_result poll_result;
audio_result ws63_native_iob_poll_budget(unsigned maximum)
{
    assert(maximum==1 && !irq && tid==15);++entry_polls;
    if(poll_result!=AUDIO_OK)return poll_result;
    if(pending_records){--pending_records;native_rx(&pending_rx,native_user);}
    return AUDIO_OK;
}
static void prepare(ws63_service_channel *s,audio_as_owner *o,uint8_t role)
{
    now=1000000;test_sdu=1440;entry_polls=pending_records=0;poll_result=AUDIO_OK;
    setup(s,o,role,20+role);
    for(unsigned i=0;i<2;i++)o->ap[i].format=audio_pcm_default_format();
    method(o,2,0);
    if(role){assert(audio_ws63_pcm_proposal(o->ap,role,3,1000+40*80+20,&sent)==AUDIO_OK);
        assert(ws63_service_channel_event(s,o->generation,WS63_LLCP_RX,34,&sent,AUDIO_OK)==AUDIO_OK);}
    assert(ws63_service_channel_poll(s)==AUDIO_E_BUSY);
    if(!role)assert(ws63_service_channel_event(s,o->generation,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;assert(ws63_service_channel_poll(s)==AUDIO_OK);
    audio_callbacks cb={.receive=receive,.sent=sent_pcm};assert(ws63_service_channel_media(s,1,&cb)==AUDIO_OK);
    uint8_t req[]={3,1,2},response[6];uint16_t length=sizeof(response);
    assert(!audio_as_owner_method(o,o->generation,17,0,req,sizeof(req),response,&length));
    assert(ws63_service_channel_poll(s)==AUDIO_OK && s->receiving && s->rx.timed);
    uint32_t group=(s->native.wire.instant+5u*80u)&AUDIO_RADIO_MASK;
    capture(o->generation,role,(group+32u)&AUDIO_RADIO_MASK);
    pending_rx=(ws63_native_rx){.generation=o->generation,.handle=3,.stream_epoch=rx_epoch,
        .metadata_valid=1,.status=0x8000,.length=1440,.native_base=5,.native_event=5};
    pending_records=1;
}
int main(void)
{
    assert(original_timing_model_main()==0);
    static ws63_service_channel s;audio_as_owner o;
    for(uint8_t role=0;role<2;role++) {
        prepare(&s,&o,role);unsigned before=delivered;
        assert(ws63_service_channel_poll_rx_entry(&s)==AUDIO_OK && !pending_records && entry_polls==1 &&
            s.rx.stats.used==1 && delivered==before && !s.busy && s.rx_entry.runs==1);
        now+=4500; /* unrelated control work crosses target, but not old+2ms */
        assert(ws63_service_channel_poll(&s)==AUDIO_OK && delivered==before+1 && !s.rx.timing.rejected_late);
        prepare(&s,&o,role);before=delivered;now+=4500;
        /* Retained ordering: raw callback reaches the SAME strict gate late. */
        assert(ws63_native_iob_poll_budget(1)==AUDIO_OK && !s.rx.stats.used && delivered==before &&
            s.rx.timing.rejected_late==1);
        prepare(&s,&o,role);o.queued=1;
        assert(ws63_service_channel_poll_rx_entry(&s)==AUDIO_OK && pending_records==1 && !entry_polls && s.rx_entry.gated==1);
        o.queued=0;s.parent_update_pending=1;
        assert(ws63_service_channel_poll_rx_entry(&s)==AUDIO_OK && !entry_polls);
        s.parent_update_pending=0;s.local_receive_closed=1;
        assert(ws63_service_channel_poll_rx_entry(&s)==AUDIO_OK && !entry_polls);
        s.local_receive_closed=0;s.busy=1;
        assert(ws63_service_channel_poll_rx_entry(&s)==AUDIO_E_CONTEXT && !entry_polls);s.busy=0;
        irq=1;assert(ws63_service_channel_poll_rx_entry(&s)==AUDIO_E_CONTEXT);irq=0;
        tid=14;assert(ws63_service_channel_poll_rx_entry(&s)==AUDIO_E_CONTEXT);tid=15;
        poll_result=AUDIO_E_RESOURCE;
        assert(ws63_service_channel_poll_rx_entry(&s)==AUDIO_E_RESOURCE && !s.busy && s.rx_entry.errors==1 && pending_records==1);
        poll_result=AUDIO_OK;s.rx_entry.checks=UINT32_MAX;
        assert(ws63_service_channel_poll_rx_entry(&s)==AUDIO_OK && s.rx_entry.saturated && !pending_records);
    }
    puts("Bounded Host-entry raw RX admission: MODEL ONLY, native queue/RF/IRQ costs modeled");return 0;
}
