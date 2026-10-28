#include "audio_iob_wire.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

/* Independent byte-block vector, not generated using the codec's field table.
 * SDU pair=0x280140; period pair=0x04e2002710;
 * PDU/time block=0xe41ecff8fb (11+11+9+9 bits). */
static const uint8_t establish[]={
    0x12,0x34,0x78,0x56,0x34,0x12,0x50,0,0x28,0,0x96,0,0xfa,0,2,
    0x56,0x34,0x12,0xef,0xcd,0xab,0xa4,0x56,0x34,0x12,0xef,0xcd,0xab,
    0x21,0x49,0x40,1,0x28,0x10,0x27,0,0xe2,4,0xfb,0xf8,0xcf,0x1e,
    0xe4,0x32,0x12,0x34,0x56,0x78,0xef,0xcd,0xab,0x89,4,5,0x6a,7};

static void assert_bad(uint16_t op,const uint8_t *p,size_t len)
{
    audio_iob_wire out, before; memset(&out,0xa5,sizeof(out));before=out;
    assert(audio_iob_wire_decode(op,p,len,&out)!=AUDIO_OK);
    assert(!memcmp(&out,&before,sizeof(out)));
}

static void vectors(void)
{
    audio_iob_wire v; uint8_t out[58]; size_t n=99;
    assert(sizeof(establish)==56);
    assert(audio_iob_wire_decode(0x22,establish,56,&v)==AUDIO_OK);
    assert(v.set_id==0x12 && v.group_id==0x34 && v.instant==0x12345678);
    assert(v.group_interval==80 && v.event_interval==40 && v.events==2);
    assert(v.intra_us==150 && v.inter_us==250 && v.anchor_delay_us==0x123456);
    assert(v.reference_delay_us==0xabcdef && v.slot==4 && v.receiver_order==1);
    assert(v.first_adaptation==0 && v.second_adaptation==1);
    assert(v.first_id==0x123456 && v.second_id==0xabcdef);
    assert(v.first_frame==1 && v.second_frame==2);
    assert(v.first_bw==1 && v.second_bw==2 && v.first_pilot==0 && v.second_pilot==1);
    assert(v.first_sdu==320 && v.second_sdu==640);
    assert(v.first_period_us==10000 && v.second_period_us==20000);
    assert(v.first_pdu==251 && v.second_pdu==511);
    assert(v.first_max_time==123 && v.second_max_time==456);
    assert(v.first_new_packets==2 && v.second_new_packets==3);
    assert(v.first_crc==0x78563412 && v.second_crc==0x89abcdef);
    assert(v.first_flush==4 && v.second_flush==5);
    assert(v.first_crc_type==0 && v.second_crc_type==1);
    assert(v.first_feedback==26 && v.second_feedback==7);
    memset(out,0xa5,sizeof(out));
    assert(audio_iob_wire_encode(0x22,&v,out+1,56,&n)==AUDIO_OK && n==56);
    assert(!memcmp(out+1,establish,56) && out[0]==0xa5 && out[57]==0xa5);
    /* REQ/RSP omit the instant; byte17 is tag/RFU rather than slot/RFU. */
    uint8_t params[52]={0x12,0x34};
    memcpy(params+2,establish+6,50); params[17]=0xa9; v.tag=9;
    for(uint16_t op=0x23;op<=0x24;op++) {
        assert(audio_iob_wire_encode(op,&v,out,56,&n)==AUDIO_OK && n==52);
        assert(!memcmp(out,params,52));
        assert(audio_iob_wire_decode(op,params,52,&v)==AUDIO_OK);
        assert(v.tag==9 && v.instant==0 && v.slot==0 && v.first_sdu==320);
    }
    const uint8_t update[]={9,0x12,0x34,0x78,0x56,0x34,0x12,0xbc,0x9a};
    assert(audio_iob_wire_decode(0x26,update,sizeof(update),&v)==AUDIO_OK);
    assert(v.tag==9 && v.instant==0x12345678 && v.update_offset==0x9abc);
    assert(audio_iob_wire_encode(0x26,&v,out,sizeof(out),&n)==AUDIO_OK && n==9);
    assert(!memcmp(out,update,9));
    assert(audio_iob_wire_encode(0x25,&v,out,sizeof(out),&n)==AUDIO_OK && n==3);
    assert(!memcmp(out,update,3));
    const uint8_t end[]={0x56,0x34,0x12,0x13};
    assert(audio_iob_wire_decode(0x1e,end,4,&v)==AUDIO_OK);
    assert(v.logical_id==0x123456 && v.reason==0x13);
    assert(audio_iob_wire_encode(0x1e,&v,out,sizeof(out),&n)==AUDIO_OK && n==4);
    assert(!memcmp(out,end,4));
}

static void rejection_and_boundaries(void)
{
    uint8_t bad[57],out[56],before[56]; audio_iob_wire v; size_t n=123;
    const uint16_t ops[]={0x1e,0x22,0x23,0x24,0x25,0x26};
    for(size_t k=0;k<sizeof(ops)/sizeof(ops[0]);k++) {
        size_t size=audio_iob_wire_size(ops[k]);
        for(size_t len=0;len<size;len++) assert_bad(ops[k],establish,len);
        assert_bad(ops[k],bad,size+1);
    }
    assert_bad(0x27,establish,56);
    assert_bad(0x22,NULL,56);
    /* Reserved and enumerated fields, including the full 32-bit instant. */
    const unsigned positions[]={5,21,21,29,54,55,28,28,28,28};
    const uint8_t values[]={0x40,0xac,0xa5,0x4b,0xfe,0x0f,0x2e,0x2f,0xe1,0xf1};
    for(size_t k=0;k<sizeof(values);k++) {
        memcpy(bad,establish,56);bad[positions[k]]=values[k];assert_bad(0x22,bad,56);
    }
    memcpy(bad,establish,56);bad[43]&=0xf0;assert_bad(0x22,bad,56);
    memcpy(bad,establish,56);bad[52]=0;assert_bad(0x22,bad,56);
    uint8_t update[9]={0x10};assert_bad(0x25,update,3);assert_bad(0x26,update,9);
    assert(audio_iob_wire_decode(0x22,establish,56,&v)==AUDIO_OK);
    memset(out,0xa5,sizeof(out));memcpy(before,out,sizeof(out));
    v.first_sdu=4096;
    assert(audio_iob_wire_encode(0x22,&v,out,56,&n)==AUDIO_E_ARGUMENT);
    assert(n==123 && !memcmp(out,before,56));
    v.first_sdu=4095;v.second_sdu=4095;v.first_pdu=2047;v.second_pdu=2047;
    v.first_period_us=0xfffff;v.second_period_us=0xfffff;
    v.first_crc=UINT32_MAX;v.second_crc=UINT32_MAX;
    v.first_id=0xffffff;v.second_id=0xffffff;v.instant=0x3fffffff;
    assert(audio_iob_wire_encode(0x22,&v,out,55,&n)==AUDIO_E_ARGUMENT && n==123);
    assert(!memcmp(out,before,56));
    assert(audio_iob_wire_encode(0x22,&v,out,56,&n)==AUDIO_OK);
    assert(audio_iob_wire_decode(0x22,out,56,&v)==AUDIO_OK && v.first_sdu==4095);
    /* Raw RSP count/time zero means +1; REQ forbids zero in these fields. */
    v.first_new_packets=0;v.first_max_time=0;v.first_flush=0;
    assert(audio_iob_wire_encode(0x24,&v,out,56,&n)==AUDIO_OK);
    assert(audio_iob_wire_decode(0x24,out,52,&v)==AUDIO_OK);
    assert_bad(0x23,out,52);
    /* Exhaustively flip each bit of the independent message: rejected input
     * leaves no partial object; accepted input re-encodes losslessly. */
    for(unsigned bit=0;bit<448;bit++) {
        memcpy(bad,establish,56);bad[bit/8]^=(uint8_t)(1u<<(bit%8));
        audio_result r=audio_iob_wire_decode(0x22,bad,56,&v);
        if(r==AUDIO_OK) {
            assert(audio_iob_wire_encode(0x22,&v,out,56,&n)==AUDIO_OK);
            assert(!memcmp(out,bad,56));
        } else assert_bad(0x22,bad,56);
    }
}

int main(void)
{ vectors();rejection_and_boundaries();puts("IOB V2.2.0 wire codec: PASS (host only)");return 0; }
