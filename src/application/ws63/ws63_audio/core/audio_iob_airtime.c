#include "audio_iob_airtime.h"

audio_result audio_iob_gfsk_airtime(void *user,const audio_iob_direction *d,uint32_t *us)
{
    if(user || !d || !us) return AUDIO_E_ARGUMENT;
    if(d->frame!=0 || d->bandwidth>2 || d->pilot!=3 || d->crc_type>1 ||
       (d->feedback!=0 && d->feedback!=26 && d->feedback!=6 && d->feedback!=7))
        return AUDIO_E_UNSUPPORTED;
    if(d->pdu_max>2047 || d->storage_bytes>2047 || d->storage_bytes<d->pdu_max ||
       (d->storage_bytes!=d->pdu_max && d->storage_bytes!=d->pdu_max+4u)) return AUDIO_E_DATA;
    /* Sections6.2.1.1,6.3.2,6.4.1.4:10us preamble at every bandwidth,
     *32bit sync,40bit uncoded A3, uncoded PHY data/MIC,24/32bit CRC.
     * No pilots, FEC tail or PSK switching symbols in this GFSK profile. */
    uint32_t bits=32u+40u+(uint32_t)d->storage_bytes*8u+(d->crc_type?32u:24u);
    uint32_t rate=1u<<d->bandwidth;
    *us=10u+(bits+rate-1u)/rate;
    return AUDIO_OK;
}

audio_result audio_iob_psk2_measure(const audio_iob_psk2_mode *mode,
    const audio_iob_direction *d,audio_iob_psk2_measurement *out)
{
    if(!mode || !d || !out)return AUDIO_E_ARGUMENT;
    if(mode->version!=1 || d->frame!=1 || d->bandwidth>2 || d->pilot>3 || d->crc_type>1 ||
       (d->feedback!=0 && d->feedback!=26 && d->feedback!=6 && d->feedback!=7))return AUDIO_E_UNSUPPORTED;
    unsigned m=mode->standard_mcs;
    unsigned r,bits;
    if(m>=5 && m<=7){r=m;bits=2;}
    else if(m>=9 && m<=11){r=m-4u;bits=3;}
    else return AUDIO_E_UNSUPPORTED;
    if(!d->pdu_max || d->pdu_max>2047 || d->storage_bytes>2047 ||
       (d->storage_bytes!=d->pdu_max && d->storage_bytes!=d->pdu_max+4u))return AUDIO_E_DATA;
    /* Kcb table24; all rates have denominator8. The published frame2
     * algorithm refers to this table, not frame3/4's table23. */
    static const uint16_t kcb[3][5]={
        {640,316,156,74,36},{768,382,189,90,45},{896,446,221,106,53}};
    static const uint8_t segment[15][3]={
        {0,0,0},{0,0,1},{0,0,2},{0,1,1},{0,1,2},
        {0,2,1},{0,2,2},{1,1,1},{1,1,2},{1,2,1},
        {1,2,2},{2,1,1},{2,1,2},{2,2,1},{2,2,2}};
    const uint16_t *k=kcb[r-5u];
    audio_iob_psk2_measurement v={0};
    v.bits_per_symbol=(uint8_t)bits;
    v.input_bits=(uint32_t)d->storage_bytes*8u+(d->crc_type?32u:24u);
    unsigned n1024=0;
    if(v.input_bits*8u>1920u*r)n1024=(v.input_bits*8u-904u*r)/(1024u*r);
    unsigned remaining=v.input_bits-n1024*k[0];
    unsigned index=(remaining-1u)/(16u*r);
    if(index>=15)return AUDIO_E_UNSUPPORTED;
    v.blocks[0]=(uint16_t)n1024;
    for(unsigned i=0;i<3;i++)v.blocks[i+1]=segment[index][i];
    unsigned covered=(unsigned)v.blocks[1]*k[1]+(unsigned)v.blocks[2]*k[2]+(unsigned)v.blocks[3]*k[3];
    if(covered>=remaining)return AUDIO_E_UNSUPPORTED;
    v.blocks[4]=(uint16_t)((remaining-covered+k[4]-1u)/k[4]);
    for(unsigned i=0;i<5;i++)v.coded_bits+=(uint32_t)v.blocks[i]*(1024u>>i);
    /* Table22: pad the complete concatenated codeword only to modulation
     * symbol width. Pilot omission applies to the last waveform symbol. */
    v.data_symbols=(v.coded_bits+bits-1u)/bits;
    v.control_pilots=(uint8_t)(d->pilot==3?1:2);
    if(d->pilot!=3)v.data_pilots=(v.data_symbols-1u)/(4u<<d->pilot);
    v.total_symbols=32u+32u+v.control_pilots+v.data_symbols+v.data_pilots;
    v.quarter_us=40u+v.total_symbols*(4u>>d->bandwidth);
    v.rounded_us=(v.quarter_us+3u)/4u;
    *out=v;return AUDIO_OK;
}
audio_result audio_iob_psk2_airtime(void *user,const audio_iob_direction *d,uint32_t *us)
{
    if(!us)return AUDIO_E_ARGUMENT;
    audio_iob_psk2_measurement v;
    audio_result r=audio_iob_psk2_measure(user,d,&v);
    if(r==AUDIO_OK)*us=v.rounded_us;
    return r;
}
