#include "audio_iob_airtime.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    uint16_t bytes;uint8_t crc,mcs,pilot,bw;
    uint16_t blocks[5];uint32_t coded,symbols,pilots,quarter,ceil_us;
} vector;
/* Hand-traced from V2.2 sections6.3.3/6.9.1.2, tables20/22/24.
 * PHY storage bytes already contain protocol headers and optional MIC. */
static const vector vectors[]={
    {1,0,9,3,2,{0,0,0,0,1},64,22,0,127,32},
    {1451,0,9,2,2,{17,1,2,1,2},18688,6230,389,6725,1682},
    {1451,0,10,2,2,{14,1,2,1,1},15552,5184,323,5613,1404},
    {1451,1,11,0,2,{12,1,1,1,3},13376,4459,1114,5679,1420},
    {731,0,10,2,2,{6,2,2,1,1},7872,2624,163,2893,724},
    {151,0,9,3,2,{1,1,1,1,2},2048,683,0,788,197},
    {647,0,5,1,0,{7,1,1,2,3},8384,4192,523,19164,4791}};
int main(int argc,char **argv)
{
    int dump=argc==2 && !strcmp(argv[1],"--dump");
    audio_iob_direction d={.frame=1,.feedback=26};audio_iob_psk2_mode mode={1,9};
    audio_iob_psk2_measurement v;
    for(unsigned i=0;i<sizeof(vectors)/sizeof(vectors[0]);i++) {
        const vector *a=&vectors[i];d.pdu_max=d.storage_bytes=a->bytes;
        d.crc_type=a->crc;d.pilot=a->pilot;d.bandwidth=a->bw;mode.standard_mcs=a->mcs;
        assert(audio_iob_psk2_measure(&mode,&d,&v)==AUDIO_OK);
        assert(!memcmp(v.blocks,a->blocks,sizeof(v.blocks)) && v.coded_bits==a->coded);
        assert(v.data_symbols==a->symbols && v.data_pilots==a->pilots && v.quarter_us==a->quarter && v.rounded_us==a->ceil_us);
    }
    /* Every legal byte length across all supported modes, CRC, pilot and BW.
     * No table20 index hole occurs for byte data +24/32bit CRC. */
    const uint8_t mcs[]={5,6,7,9,10,11};unsigned count=0;
    for(unsigned m=0;m<6;m++)for(unsigned crc=0;crc<2;crc++)
    for(unsigned pilot=0;pilot<4;pilot++)for(unsigned bw=0;bw<3;bw++) {
        uint32_t previous=0;mode.standard_mcs=mcs[m];
        d.crc_type=(uint8_t)crc;d.pilot=(uint8_t)pilot;d.bandwidth=(uint8_t)bw;
        for(unsigned bytes=1;bytes<=2047;bytes++) {
            d.pdu_max=d.storage_bytes=(uint16_t)bytes;
            assert(audio_iob_psk2_measure(&mode,&d,&v)==AUDIO_OK);
            assert(v.coded_bits>=v.input_bits && v.quarter_us>=previous);
            assert(v.rounded_us*4u>=v.quarter_us && v.rounded_us*4u-v.quarter_us<4u);
            assert(v.data_symbols*v.bits_per_symbol>=v.coded_bits);
            uint32_t us=0;assert(audio_iob_psk2_airtime(&mode,&d,&us)==AUDIO_OK && us==v.rounded_us);
            previous=v.quarter_us;count++;
            if(dump)printf("%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n",
                bytes,crc,mcs[m],pilot,bw,v.blocks[0],v.blocks[1],v.blocks[2],v.blocks[3],v.blocks[4],
                v.coded_bits,v.data_symbols,v.control_pilots,v.data_pilots,v.total_symbols,v.quarter_us,v.rounded_us);
        }
    }
    assert(count==294768);
    /* MIC is part of storage exactly once: same stored length, same airtime. */
    mode=(audio_iob_psk2_mode){1,10};
    d=(audio_iob_direction){.frame=1,.bandwidth=2,.pilot=2,.feedback=26,.pdu_max=1447,.storage_bytes=1451};
    assert(audio_iob_psk2_measure(&mode,&d,&v)==AUDIO_OK && v.rounded_us==1404);
    d.pdu_max=1451;audio_iob_psk2_measurement same;
    assert(audio_iob_psk2_measure(&mode,&d,&same)==AUDIO_OK && same.quarter_us==v.quarter_us &&
        same.coded_bits==v.coded_bits && !memcmp(v.blocks,same.blocks,sizeof(v.blocks)));
    audio_iob_psk2_measurement before;memset(&v,0xa5,sizeof(v));before=v;
    for(unsigned i=0;i<10;i++) {
        audio_iob_direction bad=d;audio_iob_psk2_mode mode_bad=mode;
        if(i==0)mode_bad.standard_mcs=12; /* no guessed rate1 special case */
        if(i==1)mode_bad.standard_mcs=4; /* missing table24 rate row */
        if(i==2)mode_bad.version=2;
        if(i==3)bad.frame=2;
        if(i==4)bad.bandwidth=3;
        if(i==5)bad.pilot=4;
        if(i==6)bad.crc_type=2;
        if(i==7)bad.feedback=1;
        if(i==8)bad.storage_bytes=1450;
        if(i==9)bad.pdu_max=bad.storage_bytes=0;
        uint32_t us=0xdeadbeef;
        assert(audio_iob_psk2_measure(&mode_bad,&bad,&v)!=AUDIO_OK && !memcmp(&v,&before,sizeof(v)));
        assert(audio_iob_psk2_airtime(&mode_bad,&bad,&us)!=AUDIO_OK && us==0xdeadbeef);
    }
    assert(audio_iob_psk2_measure(NULL,&d,&v)==AUDIO_E_ARGUMENT);
    assert(audio_iob_psk2_measure(&mode,NULL,&v)==AUDIO_E_ARGUMENT);
    assert(audio_iob_psk2_measure(&mode,&d,NULL)==AUDIO_E_ARGUMENT);
    assert(audio_iob_psk2_airtime(&mode,&d,NULL)==AUDIO_E_ARGUMENT);
    if(!dump)puts("294768 standard PSK frame2 airtime cases PASS; native ABI/admission/hardware remain separate");
    return 0;
}
