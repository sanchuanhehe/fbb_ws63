#include "audio_ws63_profile.h"
#include "audio_iob_airtime.h"
#include "audio_radio_time.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static audio_as_configuration configuration(uint32_t period)
{
    return (audio_as_configuration){.present=7,.format=audio_pcm_16k(period),
        .qos={.interval_us=period,.maximum_sdu=(uint16_t)(period*32u/1000u),.transport_ms=20,.buffer_ms=60,
              .set_id=1,.group_id=1}};
}
static void radio_catalog(void)
{
    /* Known standard vectors, independent of the selected service row. A
     * PSK-enabled image must still evaluate the conservative low-rate row. */
    audio_iob_direction d={.frame=0,.bandwidth=0,.pilot=3,.crc_type=0,
        .feedback=26,.pdu_max=327,.storage_bytes=327+AUDIO_WS63_MIC_BYTES};
    audio_ws63_radio_kind kind=AUDIO_WS63_RADIO_PSK4M_MCS10;uint32_t us=0;
    assert(audio_ws63_radio_resolve(&d,&kind)==AUDIO_OK && kind==AUDIO_WS63_RADIO_GFSK1M);
    assert(audio_ws63_radio_airtime(NULL,&d,&us)==AUDIO_OK && us==2722u+8u*AUDIO_WS63_MIC_BYTES);
    d.frame=1;d.bandwidth=2;d.pilot=2;
#ifdef WS63_AUDIO_PCM_PSK4M
    assert(audio_ws63_radio_resolve(&d,&kind)==AUDIO_OK && kind==AUDIO_WS63_RADIO_PSK4M_MCS10);
    assert(audio_ws63_radio_airtime(NULL,&d,&us)==AUDIO_OK && us==(AUDIO_WS63_MIC_BYTES?350u:344u));
#else
    assert(audio_ws63_radio_resolve(&d,&kind)==AUDIO_E_UNSUPPORTED && kind==AUDIO_WS63_RADIO_GFSK1M);
#endif
    for(unsigned frame=0;frame<4;frame++)for(unsigned bw=0;bw<4;bw++)
        for(unsigned pilot=0;pilot<4;pilot++)for(unsigned crc=0;crc<3;crc++) {
            d.frame=(uint8_t)frame;d.bandwidth=(uint8_t)bw;d.pilot=(uint8_t)pilot;d.crc_type=(uint8_t)crc;
            int known=frame==0 && bw==0 && pilot==3 && !crc;
#ifdef WS63_AUDIO_PCM_PSK4M
            known|=frame==1 && bw==2 && pilot==2 && !crc;
#endif
            kind=AUDIO_WS63_RADIO_GFSK1M;us=123456;
            audio_result r=audio_ws63_radio_airtime(NULL,&d,&us);
            assert(r==(known?AUDIO_OK:AUDIO_E_UNSUPPORTED));
            if(!known)assert(us==123456);
        }
    assert(audio_ws63_radio_airtime(&d,&d,&us)==AUDIO_E_ARGUMENT);
    assert(audio_ws63_radio_resolve(NULL,&kind)==AUDIO_E_ARGUMENT);
}
static void reject(const audio_as_configuration ap[2])
{
    audio_iob_wire out,before;memset(&out,0xa5,sizeof(out));before=out;
    assert(audio_ws63_pcm_proposal(ap,0,0x123456,3220,&out)!=AUDIO_OK);
    assert(!memcmp(&out,&before,sizeof(out)));
}
static void row(uint32_t period)
{
    audio_as_configuration ap[2]={configuration(period),configuration(period)};
    const unsigned bytes=period==20000?640u:320u;
#ifdef WS63_AUDIO_PCM_PSK4M
    const unsigned mic=AUDIO_WS63_MIC_BYTES,slots=4;
#elif defined(WS63_AUDIO_PCM_SECURE)
    const unsigned mic=4,slots=24;
#else
    const unsigned mic=0,slots=period==20000?44u:23u;
#endif
    audio_iob_wire w,t;
    assert(audio_ws63_pcm_proposal(ap,0,0x123456,3220,&w)==AUDIO_OK);
    assert(audio_ws63_pcm_proposal(ap,1,0x123456,3220,&t)==AUDIO_OK);
    uint8_t a[56],b[56];size_t na=0,nb=0;
    assert(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&w,a,sizeof(a),&na)==AUDIO_OK);
    assert(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&t,b,sizeof(b),&nb)==AUDIO_OK);
    assert(na==nb && !memcmp(a,b,na));
    assert(w.group_interval==period/125u && w.event_interval==2u*slots && w.events==1 && w.slot==4);
    assert(w.first_max_time==slots && w.second_max_time==slots &&
        w.first_pdu==bytes+7u && w.second_pdu==bytes+7u);
    assert(audio_ws63_pcm_peer_supported(ap,0,&w));
    const uint16_t ticks=(uint16_t)(period/125u);
    const audio_radio_reference parent={.remote_tick=AUDIO_RADIO_MASK-16u,.interval_ticks=ticks};
    audio_iob_wire planned;
    assert(audio_ws63_pcm_initial_proposal(ap,0x123456,&parent,8,4,&planned)==AUDIO_OK);
    assert(planned.instant==((parent.remote_tick+4u*ticks+20u)&AUDIO_RADIO_MASK));
    assert(audio_ws63_pcm_initial_proposal(ap,0x123456,&parent,11,4,&planned)==AUDIO_OK);
    assert(planned.instant==((parent.remote_tick+4u*ticks+23u)&AUDIO_RADIO_MASK));
    assert(planned.event_interval==w.event_interval && planned.first_max_time==w.first_max_time &&
           planned.second_max_time==w.second_max_time && audio_ws63_pcm_peer_supported(ap,1,&planned));
    const audio_iob_wire original=planned;
    const uint16_t maximum_busy=(uint16_t)(ticks-2u*slots-16u);
    assert(audio_ws63_pcm_initial_proposal(ap,0x123456,&parent,(uint16_t)(maximum_busy+1u),4,&planned)==AUDIO_E_RESOURCE);
    assert(!memcmp(&planned,&original,sizeof(planned)));
    assert(audio_ws63_pcm_initial_proposal(ap,0x123456,&parent,8,UINT16_MAX,&planned)==AUDIO_E_ARGUMENT);
    assert(!memcmp(&planned,&original,sizeof(planned)));
    /* Independent full PHY calculation and rounding, not payload/rate scaling. */
    audio_iob_direction d={.frame=0,.bandwidth=0,.pilot=3,.crc_type=0,
        .feedback=26,.pdu_max=(uint16_t)(bytes+7u),.storage_bytes=(uint16_t)(bytes+7u+mic)};uint32_t us=0;
    audio_iob_airtime calculate=audio_iob_gfsk_airtime;void *context=NULL;
#ifdef WS63_AUDIO_PCM_PSK4M
    audio_iob_psk2_mode mode={1,10};calculate=audio_iob_psk2_airtime;context=&mode;
    d.frame=1;d.bandwidth=2;d.pilot=2;
    assert(calculate(context,&d,&us)==AUDIO_OK && us==(mic?350u:344u));
#else
    assert(calculate(context,&d,&us)==AUDIO_OK && us==10u+32u+40u+(bytes+7u+mic)*8u+24u);
#endif
    assert((us+125u+124u)/125u==w.first_max_time);
    assert(w.first_max_time+w.second_max_time==w.event_interval);
    /* Full-frame byte boundary for each selected row. PHY overhead is106us;
     * subtract the following125us gap, and reserve MIC inside the frame.
     * Boundary PDUs are model inputs, never new advertised SDU capacities. */
    const unsigned budget=slots*125u-125u;
    unsigned max_storage=0;
    for(unsigned s=mic+1;s<=2047;s++) {
        d.pdu_max=(uint16_t)(s-mic);d.storage_bytes=(uint16_t)s;
        assert(calculate(context,&d,&us)==AUDIO_OK);
        if(us>budget)break;
        max_storage=s;
    }
    d.pdu_max=(uint16_t)(max_storage-mic);d.storage_bytes=(uint16_t)max_storage;
    assert(calculate(context,&d,&us)==AUDIO_OK && us<=budget);
    ++d.pdu_max;++d.storage_bytes;
    assert(calculate(context,&d,&us)==AUDIO_OK && us>budget);
    /* Preserve exact supported subset, including valid but unsupported peers. */
#define REJECT_FIELD(field,value) do { t=w;t.field=value;assert(!audio_ws63_pcm_peer_supported(ap,1,&t)); } while(0)
    REJECT_FIELD(second_id,0x654321);REJECT_FIELD(second_pdu,w.second_pdu-1u);
    REJECT_FIELD(second_sdu,w.second_sdu-1u);REJECT_FIELD(first_bw,1);REJECT_FIELD(first_frame,w.first_frame?0u:1u);
    REJECT_FIELD(first_crc_type,1);REJECT_FIELD(first_pilot,w.first_pilot==2?3u:2u);REJECT_FIELD(intra_us,150);
    REJECT_FIELD(inter_us,150);REJECT_FIELD(slot,3);REJECT_FIELD(events,2);
    REJECT_FIELD(first_max_time,w.first_max_time-1u);REJECT_FIELD(second_max_time,w.second_max_time+1u);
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
        ap[i].qos.group_id=2;reject(ap);ap[i]=configuration(period);
        ap[i].qos.set_id=2;reject(ap);ap[i]=configuration(period);
        ap[i]=configuration(period==20000?10000u:20000u);
        reject(ap);ap[i]=configuration(period);
        ap[i].format.interval_us=5000;ap[i].format.sdu_bytes=160;
        ap[i].qos.interval_us=5000;ap[i].qos.maximum_sdu=160;reject(ap);
        ap[i].format.interval_us=2500;ap[i].format.sdu_bytes=80;
        ap[i].qos.interval_us=2500;ap[i].qos.maximum_sdu=80;reject(ap);ap[i]=configuration(period);
        ap[i].qos.retransmissions=1;reject(ap);ap[i]=configuration(period);
        ap[i].qos.buffer_ms=61;reject(ap);ap[i]=configuration(period);
    }
    /* The exact serialized subset is checked in both local roles. */
    assert(audio_ws63_pcm_peer_supported(ap,1,&w));

    /* The AS codec and native proposal must preserve legal endpoint IDs,
     * including the native allocator's first member index when mapped to 0. */
    static const uint8_t group_ids[][2]={{0,0},{8,0},{0xef,0xef}};
    for(unsigned i=0;i<sizeof(group_ids)/sizeof(group_ids[0]);i++) {
        ap[0].qos.set_id=group_ids[i][0];ap[0].qos.group_id=group_ids[i][1];ap[1]=ap[0];
        assert(audio_ws63_pcm_proposal(ap,0,0x123456,3220,&t)==AUDIO_OK);
        assert(t.set_id==group_ids[i][0] && t.group_id==group_ids[i][1]);
        assert(audio_ws63_pcm_peer_supported(ap,1,&t));
        t.group_id=1;
        assert(!audio_ws63_pcm_peer_supported(ap,1,&t));
    }
    ap[0].qos.group_id=ap[1].qos.group_id=0xf0;reject(ap);
    ap[0].qos.group_id=ap[1].qos.group_id=0;
    ap[0].qos.set_id=ap[1].qos.set_id=0xf0;reject(ap);
}
int main(void)
{
    radio_catalog();
    static const uint32_t periods[]={2500,5000,10000,20000};
    for(unsigned i=0;i<sizeof(periods)/sizeof(periods[0]);i++) {
        uint32_t period=periods[i];
        audio_as_configuration ap[2]={configuration(period),configuration(period)};
        /* Even when the generic PCM helper refuses a short period, provide a
         * consistent caller-built format to probe adapter admission itself. */
        ap[0].format.sdu_bytes=ap[0].qos.maximum_sdu;ap[1]=ap[0];
#ifdef WS63_AUDIO_PCM_PERIOD_SWITCH
        int supported=period==10000 || period==20000;
#elif defined(WS63_AUDIO_PCM_20MS_EXPERIMENT)
        int supported=period==20000;
#else
        int supported=period==10000;
#endif
        audio_result expected=supported?AUDIO_OK:AUDIO_E_UNSUPPORTED;
        assert(audio_ws63_pcm_format_supported(&ap[0].format)==expected);
        assert(audio_ws63_pcm_configuration(&ap[0])==expected);
        assert(audio_ws63_pcm_pair(ap)==expected);
        if(supported)row(period);
        else reject(ap); /* symmetric short packets must not bypass policy */
    }
    puts("WS63 profile admission, complete airtime, peer subset and rollback: PASS (host only)");
    return 0;
}
