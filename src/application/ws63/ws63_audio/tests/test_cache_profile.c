#define main legacy_audio_main
#include "test_audio.c"
#undef main
#include "audio_receive_cache_profile.h"
#include "audio_ws63_profile.h"
#include "ws63_audio_periodic.h"
#include "receive_budget_fixture.h"

static void configured(fixture *f)
{
    init(f,2);f->core.backend.capabilities|=AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT|AUDIO_BACKEND_LATE_COMPLETE_EXPERIMENT;
    audio_pcm_format format=audio_pcm_default_format();assert(format.sdu_bytes==1440);
    op(f,AUDIO_DISCOVER,NULL);op(f,AUDIO_CONFIGURE,&format);op(f,AUDIO_ENABLE,NULL);op(f,AUDIO_START,NULL);
}
static audio_rx_info cache_frame(uint16_t seq,uint64_t complete,uint64_t target)
{
    audio_rx_info info=frame_info(seq,complete,target);info.length=1440;
    info.reference_us=700000; /* Remains source reference, never arrival/r1. */
    info.delivery.receive_buffer_us=AUDIO_RECEIVE_CACHE_US;return info;
}
static void configuration(void)
{
    audio_pcm_format format=audio_pcm_default_format();
    audio_as_sle_qos qos={.maximum_sdu=1440,.interval_us=10000,.transport_ms=20,
        .buffer_ms=AUDIO_RECEIVE_CACHE_MS,.set_id=1,.group_id=1};
    uint8_t wire[67];size_t n=0;
    assert(audio_as_encode_pcm_configuration(&format,&qos,1,wire,sizeof(wire),&n)==AUDIO_OK && n==67);
    /* Standard QoS field offset, independent of the profile getter. */
    assert(wire[51]==AUDIO_RECEIVE_CACHE_MS && !wire[52]);
    audio_as_configuration empty={0},next;audio_as_outcome outcome;
    assert(audio_as_plan_configure(&empty,1440,wire,n,&next,&outcome)==AUDIO_OK && !outcome.code);
    assert(next.present==AUDIO_AS_CONFIGURED && next.qos.buffer_ms==AUDIO_RECEIVE_CACHE_MS &&
        audio_ws63_pcm_configuration(&next)==AUDIO_OK);
    audio_as_configuration ap[2]={next,next};audio_iob_wire radio;
    assert(audio_ws63_pcm_proposal(ap,0,0x123456,10000,&radio)==AUDIO_OK);
    assert(radio.group_interval==80 && radio.event_interval==27 && radio.events==1 &&
        radio.first_max_time==14 && radio.second_max_time==13 && radio.anchor_delay_us==8000 &&
        radio.reference_delay_us==6000); /* Cache does not move the radio target. */
    uint8_t bad[67];memcpy(bad,wire,67);bad[51]=AUDIO_RECEIVE_CACHE_MS==60?40:60;
    assert(audio_as_plan_configure(&empty,1440,bad,67,&next,&outcome)==AUDIO_OK && outcome.code==7 && !next.present);
    audio_as_configuration metadata,codec;
    assert(audio_as_plan_configure(&empty,1440,wire+53,14,&metadata,&outcome)==AUDIO_OK && outcome.code==1);
    assert(audio_as_plan_configure(&metadata,1440,wire,37,&codec,&outcome)==AUDIO_OK && outcome.code==1);
    assert(codec.present==5 && outcome.length>=2 && outcome.information[outcome.length-2]==AUDIO_RECEIVE_CACHE_MS &&
        !outcome.information[outcome.length-1]);
    assert(audio_as_plan_configure(&codec,1440,bad+37,16,&next,&outcome)==AUDIO_OK && outcome.code==7 &&
        !memcmp(&next,&codec,sizeof(next))); /* Step failure preserves accepted metadata/codec. */
    qos.buffer_ms=bad[51];memset(bad,0xa5,sizeof(bad));n=7;
    assert(audio_as_encode_pcm_configuration(&format,&qos,1,bad,sizeof(bad),&n)==AUDIO_E_UNSUPPORTED && n==7 && bad[0]==0xa5);
}
static void absolute_axis(void)
{
    fixture f;configured(&f);uint8_t pcm[1440]={0};audio_stream_handle h=rx_handle(&f);
    audio_rx_info first=cache_frame(65535,1000000,1008000);f.time=1008500;
    assert(audio_backend_receive(&f.core,h,pcm,&first)==AUDIO_OK && f.core.next_playout==1000000+AUDIO_RECEIVE_CACHE_US);
    assert(audio_poll(&f.core)==AUDIO_OK && f.received==1 && !f.consumed);
    uint64_t initial=f.core.next_playout;
    audio_rx_info second=cache_frame(0,1010000,1018000);f.time=1018500;
    assert(audio_backend_receive(&f.core,h,pcm,&second)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    assert(f.received==2 && f.core.next_playout==initial && !f.consumed);
    f.time=initial-1;assert(audio_poll(&f.core)==AUDIO_OK && !f.consumed);
    f.time=initial;assert(audio_poll(&f.core)==AUDIO_OK && f.consumed==1 && f.core.next_playout==initial+10000);
    /* Slow callback cannot shift later frames to actual callback+cache. */
    audio_rx_info third=cache_frame(1,1020000,1028000);f.time=initial+1000;third.delivery.observed_us=1028500;
    if(f.time<third.delivery.observed_us)f.time=third.delivery.observed_us;
    f.rx_delay_us=3000;
    assert(audio_backend_receive(&f.core,h,pcm,&third)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    assert(f.core.next_playout>=initial && (f.core.next_playout-initial)%10000==0 &&
        f.core.next_playout==initial+(uint16_t)(f.core.next_sequence-65535u)*UINT64_C(10000));
    assert(audio_backend_radio(&f.core,h.generation,1)==AUDIO_OK && !f.core.receive_clock.valid);
    assert(audio_backend_radio(&f.core,h.generation,0)==AUDIO_OK);
    uint64_t complete=f.time+1000;audio_rx_info fresh=cache_frame(200,complete,complete+8000);f.time=complete+8500;
    assert(audio_backend_receive(&f.core,h,pcm,&fresh)==AUDIO_OK && f.core.rebuffer_due==complete+AUDIO_RECEIVE_CACHE_US);
    assert(audio_poll(&f.core)==AUDIO_OK);
    f.time=complete+AUDIO_RECEIVE_CACHE_US;assert(audio_poll(&f.core)==AUDIO_OK && f.core.next_sequence==201);
    op(&f,AUDIO_STOP,NULL);assert(!f.core.receive_clock.valid && !f.core.stats.rx_used && f.core.stats.credits==2);
    op(&f,AUDIO_START,NULL);audio_stream_handle newer=rx_handle(&f);complete=f.time+1000;fresh=cache_frame(5,complete,complete+8000);f.time=complete+8500;
    assert(audio_backend_receive(&f.core,h,pcm,&fresh)==AUDIO_E_STALE);
    fresh.delivery.receive_buffer_us+=1000;
    assert(audio_backend_receive(&f.core,newer,pcm,&fresh)==AUDIO_E_DATA && !f.core.have_playout);
    fresh.delivery.receive_buffer_us=AUDIO_RECEIVE_CACHE_US;
    assert(audio_backend_receive(&f.core,newer,pcm,&fresh)==AUDIO_OK && f.core.next_playout==complete+AUDIO_RECEIVE_CACHE_US);
    op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);assert(!f.core.stats.rx_used && f.core.stats.credits==2);
}
static void retained_late(void)
{
    fixture f;configured(&f);uint8_t pcm[1440]={0};audio_stream_handle h=rx_handle(&f);
    audio_rx_info info=cache_frame(1,1000000,1008000);f.time=1008500;
    assert(audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    uint64_t initial=f.core.next_playout;
    if(AUDIO_RECEIVE_CACHE_MS==20) {f.time=initial;assert(audio_poll(&f.core)==AUDIO_OK && f.consumed==1);}
    info=cache_frame(2,1010000,1018000);f.time=1020500;
    info.delivery.version=AUDIO_RX_LATE_COMPLETE_VERSION;info.delivery.reason=AUDIO_DELIVERY_HOST_LATE;
    info.delivery.observed_us=f.time;info.delivery.playout.play_us=initial+10000;
    info.delivery.playout.response_us=3000;
    assert(audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK &&
        f.core.stats.late_complete_dispatched==1);
    uint64_t before=f.core.next_playout;info.sequence=3;info.delivery.playout.play_us=initial+20000;
    f.time=info.delivery.playout.play_us;info.delivery.observed_us=f.time;
    assert(audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_E_TIMEOUT && f.core.next_playout==before);
    op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);assert(!f.core.stats.rx_used && f.core.stats.credits==2);
}
static uint64_t observed_now;
static unsigned arrivals;static audio_rx_info last;
static audio_result local_clock(void *user,uint64_t *out) { (void)user;*out=observed_now;return AUDIO_OK; }
static void periodic_receive(void *user,audio_stream_handle h,const uint8_t *pcm,const audio_rx_info *i)
{ (void)user;(void)pcm;assert(h.generation==7);last=*i;++arrivals; }
static void admission_boundaries(void)
{
    static audio_periodic_rx rx;uint8_t pcm[1440]={0};audio_callbacks cb={.receive=periodic_receive};
    for(unsigned which=0;which<4;which++) {
        arrivals=0;observed_now=1000999+which;
        assert(audio_periodic_init_budgeted(&rx,(audio_stream_handle){7,2},1440,1447,&cb,local_clock,NULL,AUDIO_RECEIVE_CACHE_US)==AUDIO_OK);
        audio_result got=audio_periodic_push_timed(&rx,7,1,pcm,1440,1001000,1003000);
        if(!which) {
            assert(got==AUDIO_OK);observed_now=1001000;
            assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && arrivals==1 && last.status==AUDIO_RX_VALID &&
                last.delivery.receive_buffer_us==AUDIO_RECEIVE_CACHE_US && last.delivery.complete_before_us==1000999);
        } else assert(got==AUDIO_E_TIMEOUT && !rx.stats.used && !arrivals);
        assert(audio_periodic_stop(&rx)==AUDIO_OK);
    }
    observed_now=1000999;arrivals=0;
    assert(audio_periodic_init_budgeted(&rx,(audio_stream_handle){7,2},1440,1447,&cb,local_clock,NULL,AUDIO_RECEIVE_CACHE_US)==AUDIO_OK);
    assert(audio_periodic_push_timed(&rx,7,1,pcm,1440,1001000,1003000)==AUDIO_OK);
    observed_now=1003000;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && arrivals==1 && last.status==AUDIO_RX_LOST &&
        last.delivery.reason==AUDIO_DELIVERY_HOST_LATE);assert(audio_periodic_stop(&rx)==AUDIO_OK);
    audio_receive_clock clock={0};uint64_t due=77;
    uint64_t complete=UINT64_MAX-AUDIO_RECEIVE_CACHE_US+1;
    audio_rx_info edge=cache_frame(5,complete,complete+100);edge.delivery.observed_us=complete+500;
    assert(audio_receive_clock_begin(&clock,&edge,10000,complete+500,&due)==AUDIO_E_RESOURCE && !clock.valid && due==77);
}
int main(void)
{
    configuration();absolute_axis();retained_late();admission_boundaries();
    printf("Receive cache %u ms model, not RF/physical latency acceptance\n",(unsigned)AUDIO_RECEIVE_CACHE_MS);return 0;
}
