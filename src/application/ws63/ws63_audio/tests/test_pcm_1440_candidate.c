/* Actual candidate codec/service/core/translation, modeled transport only.
 * No injected format/context state and no RF or authenticated-pairing claim. */
#include "audio_internal.h"
#include "audio_ws63_profile.h"
#include "audio_service_owner.h"
#include "audio_iob_airtime.h"
#include "ws63_native_iob_start.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
_Static_assert(AUDIO_MAX_SDU==1440 && AUDIO_WS63_PCM_CAPACITY==1440,"isolated candidate ABI");
#if WS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS
enum { expected_first=13+WS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS,expected_second=13 };
#elif defined(WS63_AUDIO_PCM_1440_WIDE_EVENT)
enum { expected_first=17,expected_second=17 };
#elif WS63_AUDIO_PCM_1440_EVENT_MARGIN==1
enum { expected_first=17,expected_second=13 };
#elif WS63_AUDIO_PCM_1440_EVENT_MARGIN==2
enum { expected_first=13,expected_second=17 };
#else
enum { expected_first=13,expected_second=13 };
#endif
enum { expected_event=expected_first+expected_second };
static audio_context core;
static uint64_t clock_us=1000000;
static uint32_t held_ticket;
static const uint8_t *borrowed;
static uint8_t pcm[1440],expected[1440];
static unsigned received,sent,consumed,depth;
static uintptr_t lock(void *u) { (void)u;return depth++; }
static void unlock(void *u,uintptr_t d) { (void)u;assert(depth==d+1);depth=(unsigned)d; }
static int irq(void *u) { (void)u;return 0; }
static uint64_t now(void *u) { (void)u;return clock_us; }
static audio_result request(void *u,audio_operation op,uint32_t generation,uint32_t token,const audio_pcm_format *f)
{
    (void)u;(void)op;assert(!depth && generation==core.generation && f->sdu_bytes==1440);
    assert(audio_backend_complete(&core,generation,token,AUDIO_OK)==AUDIO_OK);return AUDIO_OK;
}
static audio_result transmit(void *u,uint32_t generation,uint32_t ticket,const uint8_t *p,uint16_t length,uint64_t deadline)
{
    (void)u;assert(!depth && generation==1 && length==1440 && deadline>clock_us && !held_ticket);
    assert(!memcmp(p,expected,1440));borrowed=p;held_ticket=ticket;return AUDIO_OK;
}
static void receive(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    (void)u;assert(!depth && h.generation==1 && h.id==2 && info->status==AUDIO_RX_VALID && info->length==1440);
    assert(!memcmp(p,expected,1440));++received;
}
static void complete(void *u,audio_stream_handle h,uint32_t ticket,audio_result r)
{
    (void)u;assert(!depth && h.generation==1 && h.id==1 && ticket && r==AUDIO_E_TX_UNCONFIRMED);++sent;
}
static void consume(void *u,const uint8_t *p,uint16_t n,uint16_t seq,uint64_t due,int missing)
{
    (void)u;(void)seq;assert(!depth && !missing && n==1440 && due==clock_us && !memcmp(p,expected,1440));++consumed;
}
static void operation(audio_operation op,const audio_pcm_format *f)
{ assert(audio_request(&core,op,f)==AUDIO_OK && audio_poll(&core)==AUDIO_OK); }
static void service_and_translation(void)
{
    audio_pcm_format f=audio_pcm_default_format();
    assert(f.sample_rate_hz==48000 && f.interval_us==10000 && f.sdu_bytes==1440 && f.bits==24 && f.channels==1);
    assert(audio_pcm_validate(&f)==AUDIO_OK && audio_ws63_pcm_format_supported(&f)==AUDIO_OK);
    uint8_t cap[32];size_t length=0;
    static const uint8_t codec_cap[]={1,2,0x80,0,2,1,4,3,1,1,4,1,2,5,1,1,6,2,0xa0,5};
    assert(audio_pcm_encode_capability(cap,sizeof(cap),&length)==AUDIO_OK && length==20 && !memcmp(cap,codec_cap,20));
    assert(audio_pcm_check_peer(cap,length,&f)==AUDIO_OK);
    assert(audio_as_encode_capability(1440,1,cap,sizeof(cap),&length)==AUDIO_OK && length==32);
    assert(audio_as_encode_capability(640,1,cap,sizeof(cap),&length)==AUDIO_E_UNSUPPORTED);
    audio_pcm_format old=audio_pcm_16k(10000);assert(audio_pcm_validate(&old)==AUDIO_E_UNSUPPORTED);
    audio_pcm_format bad=f;bad.channels=2;bad.interval_us=5000;
    assert(audio_pcm_validate(&bad)==AUDIO_E_UNSUPPORTED);
    audio_as_owner owner={0};assert(audio_as_owner_open(&owner,1,17,1440,7,9)==AUDIO_OK);
    audio_as_sle_qos q={.interval_us=10000,.maximum_sdu=1440,.transport_ms=20,.buffer_ms=60,.set_id=1,.group_id=1};
    uint8_t payload[67];length=0;
    assert(audio_as_encode_pcm_configuration(&f,&q,1,payload,sizeof(payload),&length)==AUDIO_OK && length==67);
    static const uint8_t codec[]={1,0,0,0,0,0,30,1,1,7,2,1,2,3,9,1,0,0,0,0,0,0,0,0,4,1,1,5,1,1,6,2,0xa0,5,7,1,0};
    assert(!memcmp(payload,codec,sizeof(codec)));
    uint8_t method[142]={1,2,1,67,0},response[16];
    memcpy(method+5,payload,67);method[72]=2;method[73]=67;method[74]=0;memcpy(method+75,payload,67);
    uint16_t n=sizeof(response);assert(!audio_as_owner_method(&owner,1,17,0,method,sizeof(method),response,&n));
    assert(n==10 && response[3]==0x89 && response[7]==0x89 && response[4]==1 && response[5]==3 &&
        response[8]==1 && response[9]==3 && !owner.ap[0].present && !owner.ap[1].present);
    /* Media-instance identities come from registration/discovery, not the
     * generic encoder vector or the request being authorized. */
    method[71]=7;method[141]=9;n=sizeof(response);
    assert(!audio_as_owner_method(&owner,1,17,0,method,sizeof(method),response,&n));
    assert(n==6 && response[3]==0 && response[5]==0 && owner.ap[0].present==7 && owner.ap[1].present==7);
    assert(audio_ws63_pcm_pair(owner.ap)==AUDIO_OK);
    for(uint8_t role=0;role<2;role++) {
        audio_iob_wire wire;assert(audio_ws63_pcm_proposal(owner.ap,role,0x123456,2620,&wire)==AUDIO_OK);
        assert(wire.group_interval==80 && wire.event_interval==expected_event && wire.events==1 &&
            wire.first_max_time==expected_first && wire.second_max_time==expected_second);
        assert(wire.first_sdu==1440 && wire.second_sdu==1440 && wire.first_pdu==1447 && wire.second_pdu==1447);
        assert(wire.first_new_packets==1 && wire.first_flush==1 && wire.first_frame==1 && wire.first_bw==2 && wire.first_pilot==2);
        assert(wire.anchor_delay_us==AUDIO_WS63_SERVICE_ANCHOR_US && wire.reference_delay_us==AUDIO_WS63_SERVICE_REFERENCE_US);
        assert(audio_ws63_pcm_peer_supported(owner.ap,role,&wire));
        ws63_iob_parent parent={.acb=1,.protection=0xf00,.timeout_native=16,.duration_88_ticks=8,.duration_92_ticks=8,
            .reference={.generation=1,.sequence=1,.role=role,.interval_ticks=80,.remote_tick=1000,.local_tick=1000,.observed_us=clock_us},
            .sed_map={1,0,0,0,0,0,0,0,0,15}};
        ws63_native_iob_start_plan plan;
        assert(ws63_native_iob_translate_owned(&wire,&parent,clock_us,1,&plan)==AUDIO_OK);
        /* Keep the accepted parent, timing and storage. Even 2x27 ticks
         * with identical SDU bytes cannot replace this one-SDU profile. */
        audio_iob_wire stereo=wire;
        stereo.first_period_us=stereo.second_period_us=5000;
        stereo.first_new_packets=stereo.second_new_packets=stereo.events=2;
        ws63_native_iob_start_plan preserved;memcpy(&preserved,&plan,sizeof(plan));
        assert(!audio_ws63_pcm_peer_supported(owner.ap,role,&stereo));
        assert(ws63_native_iob_translate_owned(&stereo,&parent,clock_us,1,&plan)==AUDIO_E_UNSUPPORTED);
        assert(!memcmp(&plan,&preserved,sizeof(plan)));
        assert(plan.plan.anchor.coarse==wire.instant && plan.plan.anchor.fine_us==0); /* A is not RF phase */
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
        audio_iob_wire untimed=wire;untimed.anchor_delay_us=untimed.reference_delay_us=0;
        assert(!audio_ws63_pcm_peer_supported(owner.ap,role,&untimed));
        ws63_native_iob_start_plan rejected=plan;
        assert(ws63_native_iob_translate_owned(&untimed,&parent,clock_us,1,&rejected)==AUDIO_E_UNSUPPORTED);
        assert(!memcmp(&rejected,&plan,sizeof(plan)));
#endif
        assert(plan.plan.tx.sdu_max==1440 && plan.plan.tx.pdu_max==1447 && plan.plan.tx.storage_bytes==1451);
        audio_iob_psk2_mode mode={1,10};uint32_t airtime=0;
        assert(audio_iob_psk2_airtime(&mode,&plan.plan.tx,&airtime)==AUDIO_OK && airtime==1404);
        assert((airtime+125u+124u)/125u==13); /* standard airtime unchanged */
        assert(plan.plan.tx.max_frame_us==((role?expected_second:expected_first)-1u)*125u &&
            plan.plan.rx.max_frame_us==((role?expected_first:expected_second)-1u)*125u &&
            plan.plan.occupied_us==expected_event*125u && plan.config.event_ticks==expected_event);
        assert(plan.config.first_offset_ticks==expected_first &&
            plan.config.reservation_ticks==expected_event+(role?4u:0u));
        /* Other diagnostic/baseline row is standard-shaped but is not the
         * accepted local row. Do not erase transaction/profile checks. */
        static const uint8_t offsets[][2]={{13,13},{17,17},{17,13},{13,17},{14,13},{15,13},{16,13}};
        for(unsigned m=0;m<sizeof(offsets)/sizeof(offsets[0]);m++) {
            audio_iob_wire other=wire;
            other.first_max_time=offsets[m][0];
            other.second_max_time=offsets[m][1];
            other.event_interval=other.first_max_time+other.second_max_time;
            assert(audio_ws63_pcm_peer_supported(owner.ap,role,&other)==
                (other.first_max_time==expected_first && other.second_max_time==expected_second));
        }
        /* The complete event ends exactly before the500us back guard. A
         * single additional tick must reject without publishing any plan. */
        uint32_t instant=wire.instant;
        wire.instant+=(80u-(uint32_t)expected_event-4u)-20u;
        assert(ws63_native_iob_translate_owned(&wire,&parent,clock_us,1,&plan)==AUDIO_OK);
        assert(plan.phase_us+plan.plan.occupied_us+500u==10000u);
        ws63_native_iob_start_plan prior=plan;
        ++wire.instant;
        assert(ws63_native_iob_translate_owned(&wire,&parent,clock_us,1,&plan)==AUDIO_E_RESOURCE);
        assert(!memcmp(&plan,&prior,sizeof(plan)));wire.instant=instant;
        wire.first_max_time=12;assert(!audio_ws63_pcm_peer_supported(owner.ap,role,&wire));
        assert(ws63_native_iob_translate_owned(&wire,&parent,clock_us,1,&plan)==AUDIO_E_UNSUPPORTED);
        wire.first_max_time=expected_first;parent.duration_88_ticks=9;
        if(role)assert(ws63_native_iob_translate_owned(&wire,&parent,clock_us,1,&plan)==AUDIO_E_RESOURCE);
        parent.protection=0;assert(ws63_native_iob_translate_owned(&wire,&parent,clock_us,1,&plan)==AUDIO_E_SECURITY);
    }
}
static void public_copy_lifetime(void)
{
    audio_backend b={.capabilities=AUDIO_BACKEND_REQUIRED,.tx_credits=2,.lock=lock,.unlock=unlock,.in_isr=irq,
        .now_us=now,.request=request,.transmit=transmit};
    audio_callbacks callbacks={.receive=receive,.sent=complete,.consume=consume};
    assert(audio_core_init(&core,&b,&callbacks)==AUDIO_OK);
    audio_pcm_format f=audio_pcm_default_format();
    operation(AUDIO_DISCOVER,NULL);
    audio_pcm_format stereo=f;stereo.channels=2;stereo.interval_us=5000;
    uint32_t token=core.token;
    assert(audio_request(&core,AUDIO_CONFIGURE,&stereo)==AUDIO_E_UNSUPPORTED);
    assert(!core.pending && core.token==token && audio_get_state(&core)==AUDIO_DISCOVERED);
    operation(AUDIO_CONFIGURE,&f);operation(AUDIO_ENABLE,NULL);operation(AUDIO_START,NULL);
    assert(audio_get_state(&core)==AUDIO_STREAMING && core.format.sdu_bytes==1440);
    assert(audio_pcm_generate_frame(&f,AUDIO_PCM_RAMP,0,0x8002,expected,sizeof(expected))==AUDIO_OK);memcpy(pcm,expected,sizeof(pcm));
    audio_stream_handle tx,rx;assert(audio_get_streams(&core,&tx,&rx)==AUDIO_OK);uint32_t ticket=0;
    assert(audio_submit(&core,tx,pcm,sizeof(pcm),clock_us,&ticket)==AUDIO_OK);memset(pcm,0x55,sizeof(pcm));
    assert(audio_poll(&core)==AUDIO_OK && borrowed && !memcmp(borrowed,expected,sizeof(pcm)));
    assert(audio_backend_tx_done(&core,1,held_ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);held_ticket=0;borrowed=NULL;
    assert(audio_poll(&core)==AUDIO_OK && sent==1 && core.stats.tx_unconfirmed==1 && core.stats.credits==2);
    audio_rx_info info={.length=1440,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    memcpy(pcm,expected,sizeof(pcm));assert(audio_backend_receive(&core,rx,pcm,&info)==AUDIO_OK);memset(pcm,0x55,sizeof(pcm));
    assert(audio_poll(&core)==AUDIO_OK && received==1 && !consumed);
    clock_us+=60000;assert(audio_poll(&core)==AUDIO_OK && consumed==1);
    operation(AUDIO_STOP,NULL);operation(AUDIO_RELEASE,NULL);
    assert(!core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2);
}
int main(void)
{
    service_and_translation();public_copy_lifetime();
    puts("isolated1440B capability/CONFIGURE/translation/public lifetime models PASS; RF/security/latency unverified");return 0;
}
