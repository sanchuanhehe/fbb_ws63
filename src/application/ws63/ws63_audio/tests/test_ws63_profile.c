#include "audio_ws63_profile.h"
#include "audio_iob_airtime.h"
#include "audio_radio_time.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static audio_as_configuration configuration(void)
{
    return (audio_as_configuration){.present=7,.format=audio_pcm_16k(10000),
        .qos={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=60,
              .set_id=1,.group_id=1}};
}
static void reject(const audio_as_configuration ap[2])
{
    audio_iob_wire out,before;memset(&out,0xa5,sizeof(out));before=out;
    assert(audio_ws63_pcm_proposal(ap,0,0x123456,3220,&out)!=AUDIO_OK);
    assert(!memcmp(&out,&before,sizeof(out)));
}
int main(void)
{
    audio_as_configuration ap[2]={configuration(),configuration()};
    audio_iob_wire w,t;
    assert(audio_ws63_pcm_proposal(ap,0,0x123456,3220,&w)==AUDIO_OK);
    assert(audio_ws63_pcm_proposal(ap,1,0x123456,3220,&t)==AUDIO_OK);
    uint8_t a[56],b[56];size_t na=0,nb=0;
    assert(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&w,a,sizeof(a),&na)==AUDIO_OK);
    assert(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&t,b,sizeof(b),&nb)==AUDIO_OK);
    assert(na==nb && !memcmp(a,b,na));
    assert(w.group_interval==80 && w.event_interval==46 && w.events==1 && w.slot==4);
    assert(w.first_max_time==23 && w.second_max_time==23 && w.first_pdu==327 && w.second_pdu==327);
    assert(audio_ws63_pcm_peer_supported(ap,0,&w));
    /* Independent full PHY calculation and rounding, not payload/rate scaling. */
    audio_iob_direction d={.frame=0,.bandwidth=0,.pilot=3,.crc_type=0,
        .feedback=26,.pdu_max=327,.storage_bytes=327};uint32_t us=0;
    assert(audio_iob_gfsk_airtime(NULL,&d,&us)==AUDIO_OK && us==2722);
    assert((us+125u+124u)/125u==w.first_max_time);
    assert(w.first_max_time+w.second_max_time==w.event_interval);
    /* Byte capacity boundary of this airtime budget, not a new supported SDU. */
    d.pdu_max=d.storage_bytes=330;
    assert(audio_iob_gfsk_airtime(NULL,&d,&us)==AUDIO_OK && us==2746 && us<=2750);
    d.pdu_max=d.storage_bytes=331;
    assert(audio_iob_gfsk_airtime(NULL,&d,&us)==AUDIO_OK && us==2754 && us>2750);
    d.pdu_max=327;d.storage_bytes=331; /* MIC consumes the same budget */
    assert(audio_iob_gfsk_airtime(NULL,&d,&us)==AUDIO_OK && us>2750);
    /* Preserve exact supported subset, including valid but unsupported peers. */
#define REJECT_FIELD(field,value) do { t=w;t.field=value;assert(!audio_ws63_pcm_peer_supported(ap,1,&t)); } while(0)
    REJECT_FIELD(second_id,0x654321);REJECT_FIELD(second_pdu,326);
    REJECT_FIELD(second_sdu,319);REJECT_FIELD(first_bw,1);REJECT_FIELD(first_frame,1);
    REJECT_FIELD(first_crc_type,1);REJECT_FIELD(first_pilot,2);REJECT_FIELD(intra_us,150);
    REJECT_FIELD(inter_us,150);REJECT_FIELD(slot,3);REJECT_FIELD(events,2);
    REJECT_FIELD(first_max_time,22);REJECT_FIELD(second_max_time,24);
    REJECT_FIELD(first_flush,2);REJECT_FIELD(first_new_packets,2);
    REJECT_FIELD(first_adaptation,1);REJECT_FIELD(second_feedback,6);
    REJECT_FIELD(group_interval,40);REJECT_FIELD(anchor_delay_us,125);
    REJECT_FIELD(group_id,2);REJECT_FIELD(set_id,2);REJECT_FIELD(first_id,0);
#undef REJECT_FIELD
    /* Instant and shared ID belong to the accepted peer transaction; temporal
     * freshness is deliberately not judged by this static subset check. */
    t=w;t.instant=AUDIO_RADIO_MASK;
    assert(audio_ws63_pcm_peer_supported(ap,1,&t));
    t=w;t.logical_id=123;t.reason=9; /* not encoded in ESTABLISH */
    assert(audio_ws63_pcm_peer_supported(ap,1,&t));
    for(unsigned i=0;i<2;i++) {
        ap[i].qos.group_id=2;reject(ap);ap[i]=configuration();
        ap[i].qos.set_id=2;reject(ap);ap[i]=configuration();
        ap[i].format=audio_pcm_16k(20000);ap[i].qos.interval_us=20000;ap[i].qos.maximum_sdu=640;
        reject(ap);ap[i]=configuration();
        ap[i].format.interval_us=5000;ap[i].format.sdu_bytes=160;
        ap[i].qos.interval_us=5000;ap[i].qos.maximum_sdu=160;reject(ap);
        ap[i].format.interval_us=2500;ap[i].format.sdu_bytes=80;
        ap[i].qos.interval_us=2500;ap[i].qos.maximum_sdu=80;reject(ap);ap[i]=configuration();
        ap[i].qos.retransmissions=1;reject(ap);ap[i]=configuration();
        ap[i].qos.buffer_ms=61;reject(ap);ap[i]=configuration();
    }
#ifdef WS63_AUDIO_PCM_PERIOD_SWITCH
    for(unsigned i=0;i<2;i++) {
        ap[i]=configuration();ap[i].format=audio_pcm_16k(20000);
        ap[i].qos.interval_us=20000;ap[i].qos.maximum_sdu=640;
    }
    assert(audio_ws63_pcm_proposal(ap,0,0x123456,3220,&w)==AUDIO_OK);
    assert(w.group_interval==160 && w.event_interval==88 && w.first_max_time==44 &&
        w.second_max_time==44 && w.first_pdu==647 && w.second_pdu==647);
    assert(audio_ws63_pcm_peer_supported(ap,1,&w));
    t=w;t.first_max_time=23;t.second_max_time=23;t.event_interval=46;
    assert(!audio_ws63_pcm_peer_supported(ap,1,&t));
    for(unsigned i=0;i<2;i++) {
        ap[i].format.interval_us=5000;ap[i].format.sdu_bytes=160;
        ap[i].qos.interval_us=5000;ap[i].qos.maximum_sdu=160;
    }
    reject(ap); /* smaller two-sided payload is not a supported period */
#endif
    puts("WS63 fixed profile, complete airtime, subset and rollback: PASS (host only)");
    return 0;
}
