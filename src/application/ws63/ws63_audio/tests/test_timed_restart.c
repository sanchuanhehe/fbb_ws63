/* Real core/service/periodic STOP/START integration. Native boundaries only
 * are modeled; no RF, coordinator/SSAP peer, timer or security acceptance. */
#define WS63_LATE_OWNER_TEST_MAIN legacy_late_owner_main
#include "test_late_owner.c"
#undef WS63_LATE_OWNER_TEST_MAIN
static ws63_service_channel restart_channel;
static audio_as_owner restart_owner;
static uint32_t expected_generation;
static unsigned formal_count,sink_count,sent_count;
static audio_rx_info previous_info;
/* Actual STOP snapshot, with counter consistency/alias models only. Native
 * quiescence/capacity remains the integration fixture, not hardware proof. */
static void stopped_rejections(uint32_t generation)
{
    static ws63_service_timing original,trial;
    static ws63_service_channel prior;
    static audio_as_owner prior_owner;
    ws63_stopped_stream_observation value;
    original=restart_channel.timing;
    restart_channel.timing.tx_attempts=7;restart_channel.timing.tx_accepted=2;restart_channel.timing.tx_rejected=5;
    memset(restart_channel.timing.reject_stage,0,sizeof(restart_channel.timing.reject_stage));
    memset(restart_channel.timing.reject_code,0,sizeof(restart_channel.timing.reject_code));
    restart_channel.timing.reject_stage[WS63_REJECT_SELECT]=3;restart_channel.timing.reject_stage[WS63_REJECT_PUBLISH]=2;
    restart_channel.timing.reject_code[WS63_REJECT_EXPIRED]=4;restart_channel.timing.reject_code[WS63_REJECT_SECURITY]=1;
    restart_channel.timing.receipt_assigned=6;restart_channel.timing.receipt_entry_late=1;restart_channel.timing.receipt_clock_late=2;
    trial=restart_channel.timing;
    for(unsigned bad=0;bad<8;bad++) {
        restart_channel.timing=trial;
        if(bad==1)++restart_channel.timing.reject_stage[WS63_REJECT_GROUP];
        if(bad==2)--restart_channel.timing.reject_code[WS63_REJECT_EXPIRED];
        if(bad==3)restart_channel.timing.tx_attempts=UINT32_MAX;
        if(bad==4)restart_channel.timing.receipt_assigned=1;
        if(bad==5)restart_channel.timing.receipt_entry_late=UINT32_MAX;
        if(bad==6)restart_channel.timing.receipt_assigned=8;
        if(bad==7){restart_channel.timing.reject_code[WS63_REJECT_EXPIRED]=2;restart_channel.timing.reject_code[WS63_REJECT_SECURITY]=3;}
        prior=restart_channel;prior_owner=restart_owner;
        assert(ws63_service_channel_stopped(&restart_channel,generation,&value)==AUDIO_OK);
        assert(!memcmp(&prior,&restart_channel,sizeof(prior)) && !memcmp(&prior_owner,&restart_owner,sizeof(prior_owner)));
        assert(value.tx_rejections.valid==(bad==0));
        assert(!memcmp(value.tx_rejections.stage,restart_channel.timing.reject_stage,sizeof(value.tx_rejections.stage)) &&
            !memcmp(value.tx_rejections.code,restart_channel.timing.reject_code,sizeof(value.tx_rejections.code)));
        assert(value.tx_rejections.assigned==restart_channel.timing.receipt_assigned &&
            value.tx_rejections.entry_late==restart_channel.timing.receipt_entry_late && value.tx_rejections.clock_late==2);
    }
    assert(ws63_service_channel_stopped(&restart_channel,generation,(void *)&restart_channel)==AUDIO_E_ARGUMENT &&
        !memcmp(&prior,&restart_channel,sizeof(prior)));
    assert(ws63_service_channel_stopped(&restart_channel,generation,(void *)&restart_owner)==AUDIO_E_ARGUMENT &&
        !memcmp(&prior_owner,&restart_owner,sizeof(prior_owner)));
    restart_channel.timing=original;
}
static audio_result restart_transmit(void *u,uint32_t gen,uint32_t ticket,const uint8_t *bytes,uint16_t n,uint64_t deadline)
{
    (void)u;uint64_t generated=0;
    assert(audio_backend_tx_origin(&core,gen,ticket,&generated)==AUDIO_OK);
    return ws63_service_channel_submit_origin(&restart_channel,gen,ticket,bytes,n,generated,deadline);
}
static void restart_sent(void *u,audio_stream_handle h,uint32_t ticket,audio_result result)
{
    (void)u;assert(!core_locked && !irq && h.generation==expected_generation && result==AUDIO_E_TX_UNCONFIRMED);
    assert(audio_backend_tx_done(&core,h.generation,ticket,result)==AUDIO_OK);
}
static void restart_tx_complete(void *u,audio_stream_handle h,uint32_t ticket,audio_result result)
{ (void)u;assert(!core_locked && !irq && h.generation==expected_generation && ticket && result==AUDIO_E_TX_UNCONFIRMED);++sent_count; }
static void restart_received(void *u,audio_stream_handle h,const uint8_t *bytes,const audio_rx_info *info)
{
    (void)u;assert(!core_locked && !irq && h.generation==expected_generation && h.id==2 &&
        info->status==AUDIO_RX_VALID && info->length==1440 && !memcmp(bytes,expected,1440));
    ++formal_count;previous_info=*info;
}
static void restart_consumed(void *u,const uint8_t *bytes,uint16_t n,uint16_t seq,uint64_t due,int missing)
{ (void)u;(void)seq;assert(!core_locked && !irq && n==1440 && due<=now && !missing && !memcmp(bytes,expected,1440));++sink_count; }
static audio_result restart_request(void *u,audio_operation op,uint32_t gen,uint32_t token,const audio_pcm_format *format)
{
    (void)u;(void)format;assert(!core_locked && !irq);
    if(op==AUDIO_START) {
        audio_callbacks media={.receive=media_rx,.sent=restart_sent};
        assert(ws63_service_channel_media_context(&restart_channel,gen,&media,&core)==AUDIO_OK);
        uint8_t req[]={3,1,2},reply[6];uint16_t length=sizeof(reply);
        assert(!audio_as_owner_method(&restart_owner,restart_owner.generation,17,0,req,sizeof(req),reply,&length));
        assert(ws63_service_channel_poll(&restart_channel)==AUDIO_OK);
        assert(ws63_service_channel_source_start(&restart_channel,gen)==AUDIO_OK);
    } else if(op==AUDIO_STOP) {
        method(&restart_owner,AUDIO_AS_STOP,0);pending_generation=gen;pending_token=token;return AUDIO_OK;
    }
    assert(audio_backend_complete(&core,gen,token,AUDIO_OK)==AUDIO_OK);return AUDIO_OK;
}
static void restart_core(void)
{
    audio_backend backend={.capabilities=AUDIO_BACKEND_REQUIRED|AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT|
        AUDIO_BACKEND_LATE_COMPLETE_EXPERIMENT,.tx_credits=2,.lock=owner_lock,.unlock=owner_unlock,
        .in_isr=owner_irq,.now_us=owner_clock,.request=restart_request,.transmit=restart_transmit};
    audio_callbacks cb={.receive=restart_received,.sent=restart_tx_complete,.consume=restart_consumed};
    memset(&core,0,sizeof(core));core_locked=0;pending_generation=pending_token=0;
    assert(audio_core_init(&core,&backend,&cb)==AUDIO_OK);
    audio_pcm_format format=audio_pcm_default_format();
    for(audio_operation op=AUDIO_DISCOVER;op<=AUDIO_ENABLE;op=(audio_operation)(op+1)) {
        assert(audio_request(&core,op,op==AUDIO_CONFIGURE?&format:NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    }
}
static void deliver_native(uint64_t group,uint32_t epoch)
{
    ws63_native_rx input={.generation=restart_owner.generation,.handle=3,.stream_epoch=epoch,
        .metadata_valid=1,.status=0x8000,.length=1440,.native_base=group,.native_event=(uint16_t)group};
    memcpy(input.payload,expected,1440);native_rx(&input,native_user);
}
static void inject(uint8_t role,uint64_t group,uint32_t epoch)
{
    uint32_t tick=(restart_channel.native.wire.instant+(uint32_t)group*80u)&AUDIO_RADIO_MASK;
    capture(restart_owner.generation,role,(tick+32u)&AUDIO_RADIO_MASK);
    deliver_native(group,epoch);
}
int main(void)
{
    for(uint8_t role=0;role<2;role++) {
        now=1000000;test_sdu=1440;test_period=10000;timing_model_group=5;group_result=publish_result=AUDIO_OK;
        formal_count=sink_count=sent_count=0;expected_generation=1;
        setup(&restart_channel,&restart_owner,role,60u+role);
        for(unsigned i=0;i<2;i++){restart_owner.ap[i].format=audio_pcm_default_format();restart_owner.ap[i].qos.maximum_sdu=1440;}
        method(&restart_owner,AUDIO_AS_OPEN,0);
        if(role) {
            assert(audio_ws63_pcm_proposal(restart_owner.ap,role,3,1000+40*80+20,&sent)==AUDIO_OK);
            assert(ws63_service_channel_event(&restart_channel,restart_owner.generation,WS63_LLCP_RX,34,&sent,AUDIO_OK)==AUDIO_OK);
        }
        assert(ws63_service_channel_poll(&restart_channel)==AUDIO_E_BUSY);
        if(!role)assert(ws63_service_channel_event(&restart_channel,restart_owner.generation,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
        observed=1;assert(ws63_service_channel_poll(&restart_channel)==AUDIO_OK);
        restart_core();uint32_t prior_epoch=0,prior_ticket=0;audio_stream_handle prior_tx={0},prior_rx={0};
        for(unsigned cycle=0;cycle<2;cycle++) {
            assert(audio_request(&core,AUDIO_START,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
            audio_stream_handle tx,receive_handle;assert(audio_get_streams(&core,&tx,&receive_handle)==AUDIO_OK);
            assert(tx.generation==expected_generation && receive_handle.generation==expected_generation &&
                rx_epoch>prior_epoch && !core.receive_clock.valid);
            for(unsigned n=0;n<1440;n++)expected[n]=(uint8_t)(n*17u+cycle*23u+3u);
            uint64_t group=cycle?65535:5;
            timing_model_group=group;
            uint32_t tick=(restart_channel.native.wire.instant+(uint32_t)group*80u)&AUDIO_RADIO_MASK;
            capture(restart_owner.generation,role,(tick-32u)&AUDIO_RADIO_MASK);
            uint64_t origin=0,producer=0;
            assert(ws63_service_timing_origin(&restart_channel.timing,0,3,restart_owner.generation,
                &restart_channel.native.wire,role?0u:1u,restart_channel.native.origin_group,&origin,&producer)==AUDIO_OK);
            assert(restart_channel.timing.source_generation==expected_generation &&
                restart_channel.timing.origin.stream_generation==expected_generation && restart_channel.timing.origin.choice.counter==group+1u);
            if(cycle) {
                unsigned previous=formal_count;
                assert(ws63_service_channel_submit_origin(&restart_channel,prior_tx.generation,99,expected,1440,now,now+100000)==AUDIO_E_STALE);
                assert(audio_backend_receive(&core,prior_rx,expected,&previous_info)==AUDIO_E_STALE);
                deliver_native(group,prior_epoch);assert(formal_count==previous && restart_channel.stale_media_rx);
                assert(audio_backend_tx_done(&core,prior_tx.generation,prior_ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_E_STALE && core.stats.credits==2);
                /* Even retagging an old air counter with the new queue epoch
                 * cannot deliver it through the still-absolute r1 target. */
                uint32_t invalid=restart_channel.invalid_media_rx;
                deliver_native(5,rx_epoch); /* beyond the1s conditional projection range */
                assert(formal_count==previous && !restart_channel.rx.stats.used && restart_channel.invalid_media_rx==invalid+1u);
                deliver_native(group-3u,rx_epoch); /* fits projection, but original r1 is past */
                assert(formal_count==previous && !restart_channel.rx.stats.used && restart_channel.rx.timing.rejected_late==1);
                assert(audio_backend_receive(&core,receive_handle,expected,&previous_info)!=AUDIO_OK); /* old late grant cannot bootstrap */
            }
            uint64_t sample_at=now;
            now+=8000;uint64_t complete=now;
            inject(role,group,rx_epoch);uint64_t due=0;
            assert(ws63_service_channel_next_delivery(&restart_channel,expected_generation,&due)==AUDIO_OK);
            /* First current-group collection is already closed. The planned
             * next-group origin lies between complete SDU and r1. */
            assert(complete<origin && origin<due);now=origin;
            timing_model_group=restart_channel.timing.origin.choice.counter;
            capture(restart_owner.generation,role,(tick-32u+(uint32_t)((now-sample_at)/125u))&AUDIO_RADIO_MASK);
            uint32_t ticket=0;
            assert(audio_submit_before(&core,tx,expected,1440,now,now+100000,&ticket)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
            assert(tx_inflight && core.stats.tx_used==1 && core.stats.credits==1);
            ws63_stopped_stream_observation observation,saved;
            memset(&observation,0x5a,sizeof(observation));saved=observation;
            assert(ws63_service_channel_stopped(&restart_channel,expected_generation,&observation)==AUDIO_E_BUSY &&
                !memcmp(&observation,&saved,sizeof(saved)));
            now=due;assert(ws63_service_channel_poll(&restart_channel)==AUDIO_OK && formal_count==cycle*2u+1u);
            assert(core.next_playout==complete+60000 && core.receive_clock.valid);
            assert(previous_info.sequence==(uint16_t)group);
            now=complete+10000;inject(role,group+1,rx_epoch);
            assert(ws63_service_channel_next_delivery(&restart_channel,expected_generation,&due)==AUDIO_OK);
            now=due+2000;assert(ws63_service_channel_poll(&restart_channel)==AUDIO_OK && formal_count==cycle*2u+2u &&
                previous_info.delivery.version==AUDIO_RX_LATE_COMPLETE_VERSION);
            assert(previous_info.sequence==(uint16_t)(group+1u));
            now=complete+60000;assert(audio_poll(&core)==AUDIO_OK);
            now=complete+70000;assert(audio_poll(&core)==AUDIO_OK && sink_count==cycle*2u+2u);
            /* Delayed modeled native retirement retains the same credit;
             * STOP cannot force-release it even after PCM consumption. */
            assert(tx_inflight && core.stats.tx_used==1 && core.stats.credits==1);
            inject(role,group+7,rx_epoch);assert(restart_channel.rx.stats.used==1);
            assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK && pending_token);
            assert(ws63_service_channel_poll(&restart_channel)==AUDIO_E_BUSY && core.stats.tx_used==1 &&
                core.stats.credits==1 && !restart_channel.rx.stats.used && !restart_channel.receiving);
            test_returns[0]=(ws63_native_tx_result){.generation=restart_owner.generation,.source_generation=expected_generation,
                .ticket=ticket,.length=test_sdu,.result=AUDIO_E_TX_UNCONFIRMED,.generated_valid=1};
            test_return_count=1;test_return_cursor=0;tx_inflight=0;
            assert(ws63_service_channel_poll(&restart_channel)==AUDIO_OK && !restart_channel.working && tx_paused);
            assert(audio_backend_complete(&core,pending_generation,pending_token,AUDIO_OK)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
            assert(audio_get_state(&core)==AUDIO_READY && core.stats.tx_used==0 && core.stats.rx_used==0 && core.stats.credits==2 && sent_count==cycle+1u);
            assert(!core.receive_clock.valid && restart_channel.rx_totals.epochs==cycle+1u);
            assert(ws63_service_channel_stopped(&restart_channel,expected_generation,&observation)==AUDIO_OK);
            assert(observation.parent==restart_owner.generation && observation.generation==expected_generation &&
                observation.rx_epoch==rx_epoch && observation.source_valid && observation.source_counter==group+1u &&
                observation.tx_attempts==1 && observation.tx_accepted==1 && !observation.tx_rejected &&
                observation.capacity.free==2 && observation.capacity.paused && observation.causes.dispatches==(cycle+1u)*2u &&
                observation.causes.dispatch_late==cycle+1u && observation.rx_epochs==cycle+1u && tx_live);
            assert(observation.tx_rejections.valid && observation.tx_rejections.assigned==1);
            stopped_rejections(expected_generation);
            saved=observation;
            assert(ws63_service_channel_stopped(&restart_channel,expected_generation+1u,&observation)==AUDIO_E_STALE &&
                !memcmp(&saved,&observation,sizeof(saved)));
            irq=1;assert(ws63_service_channel_stopped(&restart_channel,expected_generation,&observation)==AUDIO_E_CONTEXT);
            irq=0;assert(!memcmp(&saved,&observation,sizeof(saved)));
            prior_tx=tx;prior_rx=receive_handle;prior_epoch=rx_epoch;prior_ticket=ticket;expected_generation++;
            /* Virtual long pause preserves ideal sample/radio elapsed time;
             * the next stream begins at65535 and crosses the SDU sequence wrap. */
            if(!cycle)now+=655222000u;
        }
        assert(restart_channel.rx_totals.causes.dispatches==4 && restart_channel.rx_totals.causes.dispatch_valid==2 &&
            restart_channel.rx_totals.causes.dispatch_late==2 && restart_channel.rx_totals.late.kept==2);
        retired=1;restart_channel.closing=1;assert(ws63_service_channel_poll(&restart_channel)==AUDIO_OK);
        assert(restart_channel.native.native_retired && !restart_channel.rx.initialized && !tx_live);
    }
    puts("Timed STOP/START core/service/epoch/credit MODEL PASS; native/peer/timer/clock modeled, no hardware acceptance");return 0;
}
