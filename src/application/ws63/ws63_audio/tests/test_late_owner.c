/* Real service owner/normal poll/periodic/core/formal callbacks; only native
 * device and scheduler boundaries use the shared model. Not RF evidence. */
#define main legacy_service_timing_main
#include "test_service_timing.c"
#undef main
#include "audio_internal.h"
static audio_context core;
static unsigned core_locked,formal_rx,digital_rx;
static uint32_t pending_generation,pending_token;
static audio_rx_delivery last_delivery;
static uint8_t expected[1440];
static uintptr_t owner_lock(void *u){(void)u;assert(!core_locked);core_locked=1;return 0;}
static void owner_unlock(void *u,uintptr_t key){(void)u;(void)key;assert(core_locked);core_locked=0;}
static int owner_irq(void *u){(void)u;return irq;}
static uint64_t owner_clock(void *u){(void)u;return now;}
static audio_result core_request(void *u,audio_operation op,uint32_t gen,uint32_t token,const audio_pcm_format *f)
{
    (void)u;(void)f;assert(!core_locked && !irq);
    if(op==AUDIO_STOP){pending_generation=gen;pending_token=token;}
    else assert(audio_backend_complete(&core,gen,token,AUDIO_OK)==AUDIO_OK);
    return AUDIO_OK;
}
static audio_result core_transmit(void *u,uint32_t gen,uint32_t ticket,const uint8_t *bytes,uint16_t n,uint64_t due)
{ (void)u;(void)gen;(void)ticket;(void)bytes;(void)n;(void)due;return AUDIO_E_UNSUPPORTED; }
static void formal(void *u,audio_stream_handle h,const uint8_t *bytes,const audio_rx_info *info)
{
    (void)u;assert(!irq && !core_locked && h.id==2 && h.generation==1 && info->status==AUDIO_RX_VALID &&
        info->length==1440 && !memcmp(bytes,expected,1440));++formal_rx;last_delivery=info->delivery;
}
static void digital(void *u,const uint8_t *bytes,uint16_t n,uint16_t seq,uint64_t due,int missing)
{ (void)u;(void)seq;assert(!irq && !core_locked && n==1440 && due<=now);
  if(!missing){assert(!memcmp(bytes,expected,1440));++digital_rx;} }
static void media_rx(void *u,audio_stream_handle h,const uint8_t *bytes,const audio_rx_info *info)
{
    (void)u;audio_result r=audio_backend_receive(&core,h,bytes,info);
    if(r==AUDIO_OK)assert(audio_backend_poll_rx(&core,h.generation)==AUDIO_OK);
    else assert(r==AUDIO_E_DATA || r==AUDIO_E_TIMEOUT || r==AUDIO_E_STATE);
}
static void media_sent(void *u,audio_stream_handle h,uint32_t ticket,audio_result result)
{ (void)u;(void)h;(void)ticket;(void)result;assert(0); }
static void core_start(void)
{
    audio_backend backend={.capabilities=AUDIO_BACKEND_REQUIRED|AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT|
        AUDIO_BACKEND_LATE_COMPLETE_EXPERIMENT,.tx_credits=2,.lock=owner_lock,.unlock=owner_unlock,
        .in_isr=owner_irq,.now_us=owner_clock,.request=core_request,.transmit=core_transmit};
    audio_callbacks cb={.receive=formal,.consume=digital};memset(&core,0,sizeof(core));
    core_locked=formal_rx=digital_rx=0;pending_generation=pending_token=0;
    assert(audio_core_init(&core,&backend,&cb)==AUDIO_OK);
    audio_pcm_format format=audio_pcm_default_format();
    const audio_operation ops[]={AUDIO_DISCOVER,AUDIO_CONFIGURE,AUDIO_ENABLE,AUDIO_START};
    for(unsigned i=0;i<4;i++) {
        assert(audio_request(&core,ops[i],ops[i]==AUDIO_CONFIGURE?&format:NULL)==AUDIO_OK);
        assert(audio_poll(&core)==AUDIO_OK);
    }
}
#ifndef WS63_LATE_OWNER_TEST_MAIN
#define WS63_LATE_OWNER_TEST_MAIN main
#endif
int WS63_LATE_OWNER_TEST_MAIN(void)
{
    for(unsigned n=0;n<sizeof(expected);n++)expected[n]=(uint8_t)(n*17u+3u);
    for(uint8_t role=0;role<2;role++)for(unsigned mode=0;mode<3;mode++) {
        static ws63_service_channel s;audio_as_owner owner;now=1000000;test_sdu=1440;test_period=10000;
        setup(&s,&owner,role,40u+role);
        for(unsigned i=0;i<2;i++){owner.ap[i].format=audio_pcm_default_format();owner.ap[i].qos.maximum_sdu=1440;}
        method(&owner,2,0);
        if(role) {
            assert(audio_ws63_pcm_proposal(owner.ap,role,3,1000+40*80+20,&sent)==AUDIO_OK);
            assert(ws63_service_channel_event(&s,owner.generation,WS63_LLCP_RX,34,&sent,AUDIO_OK)==AUDIO_OK);
        }
        assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
        if(!role)assert(ws63_service_channel_event(&s,owner.generation,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
        observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
        core_start();audio_callbacks cb={.receive=media_rx,.sent=media_sent};
        assert(ws63_service_channel_media(&s,1,&cb)==AUDIO_E_UNSUPPORTED);
        assert(ws63_service_channel_media_context(&s,1,&cb,&core)==AUDIO_OK);
        uint8_t req[]={3,1,2},response[6];uint16_t length=sizeof(response);
        assert(!audio_as_owner_method(&owner,owner.generation,17,0,req,sizeof(req),response,&length));
        assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.receiving && s.rx.late_check);
        uint32_t group=(s.native.wire.instant+5u*80u)&AUDIO_RADIO_MASK;
        now+=10000;uint64_t complete=now;capture(owner.generation,role,(group+32u)&AUDIO_RADIO_MASK);
        ws63_native_rx input={.generation=owner.generation,.handle=3,.stream_epoch=rx_epoch,
            .metadata_valid=1,.status=0x8000,.length=1440,.native_base=5,.native_event=5};
        memcpy(input.payload,expected,1440);native_rx(&input,native_user);
        uint64_t due=0;assert(ws63_service_channel_next_delivery(&s,1,&due)==AUDIO_OK);
        now=due;assert(ws63_service_channel_poll(&s)==AUDIO_OK && formal_rx==1 &&
            last_delivery.version==AUDIO_RX_RECEIVE_BUDGET_VERSION && core.next_playout==complete+60000);
        now=complete+10000;capture(owner.generation,role,(group+112u)&AUDIO_RADIO_MASK);
        input.native_base=6;input.native_event=6;native_rx(&input,native_user);
        assert(ws63_service_channel_next_delivery(&s,1,&due)==AUDIO_OK);
        now=mode==1?complete+70000-1100:due+2000;
        if(mode==2)core.poll_time=now+1; /* UNKNOWN query floor mismatch */
        audio_result result=ws63_service_channel_poll(&s);
        if(mode==2) {
            assert(result!=AUDIO_OK && s.r1_failures.count[3]==1 && s.r1_failures.seen==1 &&
                s.r1_failures.sample[0].failure.kind==AUDIO_PERIODIC_LATE_QUERY_ERROR && formal_rx==1);
            core.poll_time=now;
        } else {
            assert(result==AUDIO_OK && s.r1_failures.count[1]==1 && s.r1_failures.seen==1);
            assert(s.rx.timing.late_checked==1 && s.rx.timing.late_kept==(mode==0?1u:0u) &&
                s.rx.timing.late_budget==(mode==1?1u:0u) && formal_rx==(mode==0?2u:1u));
            if(!mode) {
                assert(last_delivery.version==AUDIO_RX_LATE_COMPLETE_VERSION &&
                    last_delivery.reason==AUDIO_DELIVERY_HOST_LATE && last_delivery.playout.play_us==complete+70000);
                now=complete+60000;assert(audio_poll(&core)==AUDIO_OK && digital_rx==1);
                now+=10000;assert(audio_poll(&core)==AUDIO_OK && digital_rx==2);
            }
        }
        assert(audio_request_stop(&core,AUDIO_STOP_CANCEL)==AUDIO_OK);
        assert(audio_poll(&core)==AUDIO_OK && pending_token); /* request dispatched, no quiescence yet */
        (void)ws63_service_channel_poll(&s);retired=1;tx_inflight=0;s.closing=1;
        (void)ws63_service_channel_poll(&s);
        assert(s.native.native_retired && !s.rx.initialized && !s.rx.stats.used &&
            s.rx_totals.late.checked==1 && s.rx_totals.late.kept==(mode==0?1u:0u) &&
            s.rx_totals.late.errors==(mode==2?1u:0u));
        assert(pending_generation==1 && pending_token);
        assert(audio_backend_complete(&core,pending_generation,pending_token,AUDIO_OK)==AUDIO_OK &&
            audio_poll(&core)==AUDIO_OK && core.stats.rx_used==0 && core.stats.credits==2);
    }
    puts("Real WS63 late owner/query/formal callback MODEL PASS; no RF or physical clock claim");return 0;
}
