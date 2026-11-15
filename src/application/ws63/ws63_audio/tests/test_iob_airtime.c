#include "audio_iob_airtime.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void)
{
    audio_iob_direction d={.frame=0,.bandwidth=0,.pilot=3,.crc_type=0,.feedback=26};
    uint32_t us;
    /* Explicit complete PHY data lengths; no assumption that raw PCM already
     * contains the standard periodic MAC framing. Header choice is external. */
    const uint16_t lengths[]={0,16,320,327,640,647,2047};
    const uint32_t expected[]={106,234,2666,2722,5226,5282,16482};
    for(unsigned i=0;i<sizeof(lengths)/sizeof(lengths[0]);i++) {
        d.pdu_max=d.storage_bytes=lengths[i];
        assert(audio_iob_gfsk_airtime(NULL,&d,&us)==AUDIO_OK && us==expected[i]);
    }
    d.pdu_max=327;d.storage_bytes=331;d.crc_type=1;
    assert(audio_iob_gfsk_airtime(NULL,&d,&us)==AUDIO_OK && us==2762);
    d.bandwidth=1;assert(audio_iob_gfsk_airtime(NULL,&d,&us)==AUDIO_OK && us==1386);
    d.bandwidth=2;assert(audio_iob_gfsk_airtime(NULL,&d,&us)==AUDIO_OK && us==698);
    for(unsigned field=0;field<5;field++) {
        audio_iob_direction bad=d;
        if(field==0) bad.frame=1;
        if(field==1) bad.bandwidth=3;
        if(field==2) bad.pilot=0;
        if(field==3) bad.crc_type=2;
        if(field==4) bad.feedback=1;
        us=0xdeadbeef;assert(audio_iob_gfsk_airtime(NULL,&bad,&us)==AUDIO_E_UNSUPPORTED && us==0xdeadbeef);
    }
    d.storage_bytes=330;assert(audio_iob_gfsk_airtime(NULL,&d,&us)==AUDIO_E_DATA);
    d.storage_bytes=326;assert(audio_iob_gfsk_airtime(NULL,&d,&us)==AUDIO_E_DATA);
    d.storage_bytes=2051;d.pdu_max=2047;assert(audio_iob_gfsk_airtime(NULL,&d,&us)==AUDIO_E_DATA);
    assert(audio_iob_gfsk_airtime(&d,&d,&us)==AUDIO_E_ARGUMENT);
    /* Real plan using the standard PHY calculator, still NOT WS63 admission.
     * 327 complete PHY data bytes +125us fits23 slots (2875us);22 fails.
     * 647 bytes+125us fits44 slots at20ms;43 fails. */
    audio_iob_limits lim={.max_sdu=640,.max_pdu=647,.buffer_bytes=651,
        .frame_mask=1,.bandwidth_mask=1,.pilot_mask=8,.crc_mask=1,.airtime=audio_iob_gfsk_airtime};
    audio_radio_reference ref={.generation=1,.sequence=1,.role=0,.interval_ticks=80,.observed_us=1000};
    audio_iob_wire w={.set_id=1,.group_id=1,.slot=4,.receiver_order=1,.instant=800,
        .group_interval=80,.event_interval=46,.events=1,.intra_us=125,.inter_us=125,
        .first_id=0x123456,.second_id=0x123456,.first_pilot=3,.second_pilot=3,
        .first_sdu=320,.second_sdu=320,.first_pdu=327,.second_pdu=327,
        .first_period_us=10000,.second_period_us=10000,.first_max_time=23,.second_max_time=23,
        .first_new_packets=1,.second_new_packets=1,.first_flush=1,.second_flush=1,
        .first_feedback=26,.second_feedback=7};
    audio_iob_plan p;
    assert(audio_iob_plan_build(&w,0,&ref,1,1000,&lim,&p)==AUDIO_OK && p.occupied_us==5750);
    /* Native input holds320B, while the SAME PHY model still accounts327B.
     * An exact native buffer must not shrink the airtime or move the wire. */
    audio_iob_wire retained_wire=w;
    lim.buffer_layout=AUDIO_IOB_BUFFER_SINGLE_SDU;lim.buffer_bytes=320;
    assert(audio_iob_plan_build(&w,0,&ref,1,1000,&lim,&p)==AUDIO_OK &&
        p.tx.storage_bytes==327 && p.tx.buffer_bytes==320 && p.occupied_us==5750 &&
        !memcmp(&w,&retained_wire,sizeof(w)));
    lim.mic_bytes=4;lim.buffer_bytes=324;w.first_max_time=w.second_max_time=24;w.event_interval=48;
    assert(audio_iob_plan_build(&w,0,&ref,1,1000,&lim,&p)==AUDIO_OK &&
        p.tx.storage_bytes==331 && p.rx.buffer_bytes==324 && p.occupied_us==6000);
    audio_iob_plan canary;memset(&canary,0xa5,sizeof(canary));p=canary;--lim.buffer_bytes;
    assert(audio_iob_plan_build(&w,0,&ref,1,1000,&lim,&p)==AUDIO_E_UNSUPPORTED &&
        !memcmp(&p,&canary,sizeof(p)));
    lim.buffer_bytes=324;lim.buffer_layout=2;
    assert(audio_iob_plan_build(&w,0,&ref,1,1000,&lim,&p)==AUDIO_E_ARGUMENT &&
        !memcmp(&p,&canary,sizeof(p)));
    /* Keep the original full-PDU storage test/offset vectors unchanged. */
    w=retained_wire;lim.buffer_layout=AUDIO_IOB_BUFFER_COMPLETE_PDU;lim.buffer_bytes=651;lim.mic_bytes=0;
    w.first_max_time=22;assert(audio_iob_plan_build(&w,0,&ref,1,1000,&lim,&p)==AUDIO_E_UNSUPPORTED);
    w.first_max_time=w.second_max_time=44;w.group_interval=160;w.event_interval=88;
    w.first_period_us=w.second_period_us=20000;w.first_sdu=w.second_sdu=640;w.first_pdu=w.second_pdu=647;
    assert(audio_iob_plan_build(&w,0,&ref,1,1000,&lim,&p)==AUDIO_OK && p.occupied_us==11000);
    w.second_max_time=43;assert(audio_iob_plan_build(&w,0,&ref,1,1000,&lim,&p)==AUDIO_E_UNSUPPORTED);
    puts("standard GFSK/A3 airtime and offset boundaries PASS; no verified WS63 airtime claim");
    return 0;
}
