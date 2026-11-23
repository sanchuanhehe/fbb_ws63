#include "audio_iob_update.h"
#include "audio_iob_plan.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static audio_iob_wire current(void)
{
    return (audio_iob_wire){.set_id=2,.group_id=3,.instant=100,.slot=4,
        .group_interval=80,.event_interval=28,.events=2,.intra_us=125,.inter_us=125,
        .anchor_delay_us=8000,.reference_delay_us=6000,.receiver_order=1,
        .first_id=0x1234,.second_id=0x5678,.first_pilot=3,.second_pilot=3,
        .first_sdu=320,.second_sdu=320,.first_period_us=10000,.second_period_us=10000,
        .first_pdu=320,.second_pdu=320,.first_max_time=14,.second_max_time=13,
        .first_new_packets=1,.second_new_packets=1,.first_flush=1,.second_flush=1,
        .first_feedback=26,.second_feedback=7};
}
static void parameters(void)
{
    audio_iob_wire v=current(),got;v.tag=7;
    uint8_t req[56],rsp[56],raw[56];size_t nr=99,ns=99,n=99;
    assert(audio_iob_parameters_encode(0x23,&v,req,sizeof(req),&nr)==AUDIO_OK && nr==52);
    assert(audio_iob_parameters_encode(0x24,&v,rsp,sizeof(rsp),&ns)==AUDIO_OK && ns==52);
    assert(audio_iob_wire_decode(0x23,req,nr,&got)==AUDIO_OK && got.first_max_time==14 &&
        got.second_max_time==13 && got.first_new_packets==1 && got.first_flush==0);
    assert(audio_iob_wire_decode(0x24,rsp,ns,&got)==AUDIO_OK && got.first_max_time==13 &&
        got.second_max_time==12 && got.first_new_packets==0 && got.first_flush==0);
    assert(audio_iob_parameters_decode(0x24,rsp,ns,&got)==AUDIO_OK && got.first_max_time==14 &&
        got.second_max_time==13 && got.first_new_packets==1 && got.first_flush==1 && got.tag==7);
    assert(audio_iob_parameters_encode(0x23,&got,raw,sizeof(raw),&n)==AUDIO_OK && !memcmp(req,raw,52));
    assert(audio_iob_parameters_decode(0x23,req,52,&got)==AUDIO_OK && got.first_flush==1);
    /* Maximum actual values survive normalization; they do not fit IND/REQ. */
    v.first_max_time=512;v.second_max_time=1;v.first_new_packets=16;v.second_new_packets=1;
    v.first_flush=256;v.second_flush=1;
    assert(audio_iob_parameters_encode(0x24,&v,rsp,sizeof(rsp),&n)==AUDIO_OK);
    assert(audio_iob_wire_decode(0x24,rsp,52,&got)==AUDIO_OK && got.first_max_time==511 &&
        got.first_new_packets==15 && got.first_flush==255 && got.second_max_time==0);
    assert(audio_iob_parameters_decode(0x24,rsp,52,&got)==AUDIO_OK && got.first_max_time==512 &&
        got.first_new_packets==16 && got.first_flush==256 && got.second_max_time==1);
    memset(raw,0xa5,sizeof(raw));n=123;
    assert(audio_iob_parameters_encode(0x23,&v,raw,sizeof(raw),&n)==AUDIO_E_ARGUMENT && n==123 && raw[0]==0xa5);
    const uint32_t invalid[]={0,513,UINT32_MAX};
    for(unsigned i=0;i<3;i++) {
        v=current();v.first_max_time=invalid[i];
        assert(audio_iob_parameters_encode(0x24,&v,raw,sizeof(raw),&n)==AUDIO_E_ARGUMENT && n==123 && raw[0]==0xa5);
    }
    v=current();v.first_new_packets=17;
    assert(audio_iob_parameters_encode(0x24,&v,raw,sizeof(raw),&n)==AUDIO_E_ARGUMENT);
    v=current();v.first_flush=257;
    assert(audio_iob_parameters_encode(0x24,&v,raw,sizeof(raw),&n)==AUDIO_E_ARGUMENT);
    for(uint16_t op=0x23;op<=0x24;op++) {
        for(size_t len=0;len<52;len++) {
            audio_iob_wire before;memset(&before,0x5a,sizeof(before));got=before;
            assert(audio_iob_parameters_decode(op,req,len,&got)==AUDIO_E_DATA && !memcmp(&got,&before,sizeof(got)));
        }
        v=current();n=123;
        assert(audio_iob_parameters_encode(op,&v,raw,51,&n)==AUDIO_E_ARGUMENT && n==123 && raw[0]==0xa5);
    }
    assert(audio_iob_parameters_decode(0x22,req,52,&got)==AUDIO_E_UNSUPPORTED);
    assert(audio_iob_parameters_encode(0x26,&v,raw,56,&n)==AUDIO_E_UNSUPPORTED);
    assert(audio_iob_parameters_decode(0x24,rsp,52,NULL)==AUDIO_E_ARGUMENT);
    assert(audio_iob_parameters_encode(0x24,NULL,raw,56,&n)==AUDIO_E_ARGUMENT);
    /* Staging retains the raw codec's byte-aliasing guarantees. */
    v=current();v.tag=7;
    assert(audio_iob_parameters_encode(0x24,&v,(uint8_t *)&v,sizeof(v),&n)==AUDIO_OK);
    assert(audio_iob_parameters_decode(0x24,(uint8_t *)&v,n,&v)==AUDIO_OK && v.first_max_time==14 && v.first_flush==1);
}
static void reject(const audio_iob_wire *old,uint64_t ordinal,const audio_iob_wire *p,
    const audio_iob_wire *u,audio_result expected)
{
    audio_iob_update_preparation out,before;memset(&out,0xa5,sizeof(out));before=out;
    assert(audio_iob_update_prepare(old,ordinal,AUDIO_IOB_PARAMETERS_REQ,p,u,&out)==expected && !memcmp(&out,&before,sizeof(out)));
}
static audio_result airtime(void *user,const audio_iob_direction *d,uint32_t *out)
{ (void)user;(void)d;*out=1000;return AUDIO_OK; }
static void updates(void)
{
    audio_iob_wire old=current(),p=old,u={.set_id=2,.group_id=3,.tag=7,.instant=260,.update_offset=80};
    p.tag=7;p.group_interval=160;p.first_period_us=p.second_period_us=20000;
    audio_iob_update_preparation out;
    assert(audio_iob_update_prepare(&old,2,AUDIO_IOB_PARAMETERS_REQ,&p,&u,&out)==AUDIO_OK);
    assert(out.last_old_tick==260 && out.effective_tick==340 && out.old_occupied_ticks==55 &&
        out.idle_ticks==25 && out.establish.instant==340 && out.establish.group_interval==160 &&
        out.establish.first_max_time==14 && out.establish.first_new_packets==1 && !out.establish.tag);
    audio_iob_wire response=p;response.receiver_order^=1;
    audio_iob_update_preparation from_response;
    assert(audio_iob_update_prepare(&old,2,AUDIO_IOB_PARAMETERS_RSP,&response,&u,&from_response)==AUDIO_OK &&
        !memcmp(&out.establish,&from_response.establish,sizeof(out.establish)));
    response.receiver_order=p.receiver_order;
    assert(audio_iob_update_prepare(&old,2,AUDIO_IOB_PARAMETERS_RSP,&response,&u,&from_response)==AUDIO_E_UNSUPPORTED);
    response.receiver_order^=1;response.first_max_time=512;
    assert(audio_iob_update_prepare(&old,2,AUDIO_IOB_PARAMETERS_RSP,&response,&u,&from_response)==AUDIO_E_UNSUPPORTED);
    response.first_max_time=14;response.first_new_packets=16;
    assert(audio_iob_update_prepare(&old,2,AUDIO_IOB_PARAMETERS_RSP,&response,&u,&from_response)==AUDIO_E_UNSUPPORTED);
    assert(audio_iob_update_prepare(&old,2,AUDIO_IOB_ESTABLISH,&p,&u,&from_response)==AUDIO_E_UNSUPPORTED);
    /* The effective IND then goes through the EXISTING full plan, not a new
     * success API or an implicit native mode admission. */
    audio_radio_reference r={.generation=7,.sequence=1,.role=1,.local_tick=1250,.remote_tick=250,
        .interval_ticks=80,.observed_us=10000};
    audio_iob_limits limits={.airtime=airtime,.max_sdu=640,.max_pdu=640,.buffer_bytes=644,
        .frame_mask=1,.bandwidth_mask=1,.pilot_mask=8,.crc_mask=1,.parent_reserved_us=500,.guard_us=1500};
    audio_iob_plan plan;
    assert(audio_iob_plan_build(&out.establish,1,&r,7,10000,&limits,&plan)==AUDIO_OK && plan.anchor.coarse==1340);
    assert(audio_iob_plan_build(&out.establish,1,&r,7,110001,&limits,&plan)==AUDIO_E_STALE);
    u.update_offset=55;assert(audio_iob_update_prepare(&old,2,AUDIO_IOB_PARAMETERS_REQ,&p,&u,&out)==AUDIO_OK && out.idle_ticks==0);
    u.update_offset=54;reject(&old,2,&p,&u,AUDIO_E_DATA);u.update_offset=80;
    u.instant=259;reject(&old,2,&p,&u,AUDIO_E_STALE);u.instant=260;
    u.tag=8;reject(&old,2,&p,&u,AUDIO_E_DATA);u.tag=7;
    u.group_id=4;reject(&old,2,&p,&u,AUDIO_E_DATA);u.group_id=3;
    p.set_id=1;reject(&old,2,&p,&u,AUDIO_E_DATA);p.set_id=2;
    p.first_id++;reject(&old,2,&p,&u,AUDIO_E_UNSUPPORTED);p.first_id--;
    p.receiver_order=0;reject(&old,2,&p,&u,AUDIO_E_UNSUPPORTED);p.receiver_order=1;
    p.first_max_time=512;reject(&old,2,&p,&u,AUDIO_E_DATA);p.first_max_time=14;
    p.first_new_packets=16;reject(&old,2,&p,&u,AUDIO_E_DATA);p.first_new_packets=1;
    p.first_flush=256;reject(&old,2,&p,&u,AUDIO_E_UNSUPPORTED);p.first_flush=1;
    old.slot=3;reject(&old,2,&p,&u,AUDIO_E_UNSUPPORTED);old.slot=4;
    old.event_interval=26;reject(&old,2,&p,&u,AUDIO_E_DATA);old.event_interval=28;
    old.events=3;u.update_offset=80;reject(&old,2,&p,&u,AUDIO_E_DATA);old.events=2;
    old.group_interval=0;reject(&old,2,&p,&u,AUDIO_E_DATA);old.group_interval=80;
    reject(&old,UINT64_MAX,&p,&u,AUDIO_E_ARGUMENT);
    u.instant=AUDIO_RADIO_MASK+1u;reject(&old,2,&p,&u,AUDIO_E_DATA);
    /* Expanded ordinal resolves a full clock wrap not divisible by80. The
     * wrapped distance16 is NOT divisible by80, despite a valid old group. */
    u.instant=116;u.update_offset=80;
    assert(audio_iob_update_prepare(&old,UINT64_C(13421773),AUDIO_IOB_PARAMETERS_REQ,&p,&u,&out)==AUDIO_OK &&
        out.last_old_tick==116 && out.effective_tick==196 && out.last_old_group==13421773);
    old.instant=AUDIO_RADIO_MASK-159u;u.instant=80;
    assert(audio_iob_update_prepare(&old,3,AUDIO_IOB_PARAMETERS_REQ,&p,&u,&out)==AUDIO_OK && out.effective_tick==160);
    old.instant=AUDIO_RADIO_MASK-79u;u.instant=AUDIO_RADIO_MASK-79u;u.update_offset=100;
    assert(audio_iob_update_prepare(&old,0,AUDIO_IOB_PARAMETERS_REQ,&p,&u,&out)==AUDIO_OK && out.effective_tick==20);
    assert(audio_iob_update_prepare(NULL,0,AUDIO_IOB_PARAMETERS_REQ,&p,&u,&out)==AUDIO_E_ARGUMENT);
    assert(audio_iob_update_prepare(&old,0,AUDIO_IOB_PARAMETERS_REQ,NULL,&u,&out)==AUDIO_E_ARGUMENT);
    assert(audio_iob_update_prepare(&old,0,AUDIO_IOB_PARAMETERS_REQ,&p,NULL,&out)==AUDIO_E_ARGUMENT);
    assert(audio_iob_update_prepare(&old,0,AUDIO_IOB_PARAMETERS_REQ,&p,&u,NULL)==AUDIO_E_ARGUMENT);
}
static void origins(void)
{
    const uint64_t starts[]={3,65537,(UINT64_C(1)<<30)+27,UINT64_MAX-32u};
    for(unsigned i=0;i<sizeof(starts)/sizeof(starts[0]);i++) {
        audio_iob_wire old=current(),p=old,u={.set_id=2,.group_id=3,.tag=7,.instant=220,.update_offset=160};
        old.instant=AUDIO_RADIO_MASK-99u;old.group_interval=160;p.tag=7;p.group_interval=80;
        audio_iob_update_preparation out,before;memset(&before,0xa5,sizeof(before));out=before;
        assert(audio_iob_update_prepare_at(&old,starts[i],starts[i]+2u,AUDIO_IOB_PARAMETERS_REQ,&p,&u,&out)==AUDIO_OK);
        /* Literal independent arithmetic: new-origin1073741724 +2*160 wraps
         * to220, then offset160 reaches380, regardless of GLOBAL ordinal. */
        assert(out.last_old_tick==220 && out.effective_tick==380 && out.establish.instant==380 &&
            out.last_old_group==starts[i]+2u && out.establish.group_interval==80);
        out=before;
        assert(audio_iob_update_prepare_at(&old,starts[i],starts[i]-1u,AUDIO_IOB_PARAMETERS_REQ,&p,&u,&out)==AUDIO_E_ARGUMENT && !memcmp(&out,&before,sizeof(out)));
        assert(audio_iob_update_prepare_at(&old,starts[i],UINT64_MAX,AUDIO_IOB_PARAMETERS_REQ,&p,&u,&out)==AUDIO_E_ARGUMENT && !memcmp(&out,&before,sizeof(out)));
        /* The old origin0 interpretation is not silently accepted. */
        audio_result r=audio_iob_update_prepare(&old,starts[i]+2u,AUDIO_IOB_PARAMETERS_REQ,&p,&u,&out);
        assert((r==AUDIO_E_STALE || r==AUDIO_E_ARGUMENT) && !memcmp(&out,&before,sizeof(out)));
    }
    audio_iob_wire old=current(),p=old,u={.set_id=2,.group_id=3,.tag=7,.instant=260,.update_offset=80};p.tag=7;
    audio_iob_update_preparation a,b;
    assert(audio_iob_update_prepare(&old,2,AUDIO_IOB_PARAMETERS_REQ,&p,&u,&a)==AUDIO_OK);
    assert(audio_iob_update_prepare_at(&old,0,2,AUDIO_IOB_PARAMETERS_REQ,&p,&u,&b)==AUDIO_OK);
    assert(a.last_old_group==b.last_old_group && a.effective_tick==b.effective_tick && !memcmp(&a.establish,&b.establish,sizeof(a.establish)));
}
/* Old two-encode/byte-compare oracle, independent of the new field scan. */
static audio_result encoded_phase_match(const audio_iob_wire *a,const audio_iob_wire *b)
{
    uint8_t accepted[56];size_t n=0;
    if(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,a,accepted,sizeof(accepted),&n)!=AUDIO_OK || n!=56)return AUDIO_E_DATA;
    return audio_iob_update_phase_match(accepted,b);
}
static void check_phase_pair(const audio_iob_wire *a,const audio_iob_wire *b)
{
    audio_iob_wire aa=*a,bb=*b;
    assert(audio_iob_wire_establish_phase_match(a,b)==encoded_phase_match(a,b));
    assert(!memcmp(a,&aa,sizeof(aa)) && !memcmp(b,&bb,sizeof(bb)));
}
static void direct_phase_match(void)
{
    audio_iob_wire a=current(),b=a;
    assert(audio_iob_wire_establish_phase_match(NULL,&a)==AUDIO_E_ARGUMENT &&
        audio_iob_wire_establish_phase_match(&a,NULL)==AUDIO_E_ARGUMENT);
    assert(audio_iob_wire_establish_phase_match(&a,&a)==AUDIO_OK);
    b.instant=AUDIO_RADIO_MASK;b.tag=b.update_offset=b.logical_id=b.reason=UINT32_MAX;
    assert(audio_iob_wire_establish_phase_match(&a,&b)==AUDIO_OK);check_phase_pair(&a,&b);
    /* Every bit of every C member, both inputs: out-of-range, unused,
     * instant-only and legal mismatch. Never compare native struct padding. */
    _Static_assert(sizeof(a)%sizeof(uint32_t)==0,"wire uses uint32 members");
    for(unsigned side=0;side<2;side++)for(size_t member=0;member<sizeof(a)/4u;member++)for(unsigned bit=0;bit<32;bit++) {
        a=current();b=a;audio_iob_wire *v=side?&b:&a;uint32_t word;
        memcpy(&word,(uint8_t *)v+member*4u,4);word^=UINT32_C(1)<<bit;
        memcpy((uint8_t *)v+member*4u,&word,4);check_phase_pair(&a,&b);
    }
    /* Invalid later fields must win over an earlier, otherwise legal diff. */
    a=current();b=a;b.set_id^=1;b.second_flush=0;
    assert(audio_iob_wire_establish_phase_match(&a,&b)==AUDIO_E_DATA);
    b=a;b.first_new_packets=0;assert(audio_iob_wire_establish_phase_match(&a,&b)==AUDIO_E_DATA);
    b=a;b.first_max_time=0;assert(audio_iob_wire_establish_phase_match(&a,&b)==AUDIO_E_DATA);
    b=a;b.second_max_time=0;assert(audio_iob_wire_establish_phase_match(&a,&b)==AUDIO_E_DATA);
    uint32_t seed=0x1a2363;
    for(unsigned i=0;i<20000;i++) {
        a=current();b=a;
        /* Fixed seed partial words exercise valid/invalid coupled changes,
         * avoiding a random set_id that would reject every input early. */
        for(unsigned k=0;k<4;k++) {
            seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;
            size_t at=(seed%(sizeof(a)/4u))*4u;uint32_t v=(seed>>9)&((i%2)?31u:UINT32_MAX);
            memcpy((uint8_t *)(k&1?&a:&b)+at,&v,4);
        }
        check_phase_pair(&a,&b);
    }
    puts("Phase-only full schema versus two encodes: all member bits/both inputs,20000 fixed-seed pairs,no mutation;not hardware timing proof");
}
int main(int argc,char **argv)
{
    if(argc==2 && !strcmp(argv[1],"shape")){direct_phase_match();return 0;}
    audio_iob_wire candidate=current(),saved=candidate;uint8_t accepted[56],before[56];size_t length=0;
    assert(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&candidate,accepted,sizeof(accepted),&length)==AUDIO_OK && length==56);
    memcpy(before,accepted,56);candidate.instant^=0x3fffffffu;candidate.tag=13;
    assert(audio_iob_update_phase_match(accepted,&candidate)==AUDIO_OK && !memcmp(accepted,before,56));
    candidate=saved;
    for(unsigned byte=0;byte<56;byte++)for(unsigned bit=0;bit<8;bit++) {
        uint8_t changed[56];memcpy(changed,accepted,56);changed[byte]^=(uint8_t)(1u<<bit);
        assert(audio_iob_update_phase_match(changed,&candidate)==((byte>=2 && byte<6)?AUDIO_OK:AUDIO_E_UNSUPPORTED));
        assert(!memcmp(&candidate,&saved,sizeof(saved)));
    }
    candidate.first_frame=16;
    assert(audio_iob_update_phase_match(accepted,&candidate)==AUDIO_E_DATA);
    assert(audio_iob_update_phase_match(NULL,&saved)==AUDIO_E_ARGUMENT &&
        audio_iob_update_phase_match(accepted,NULL)==AUDIO_E_ARGUMENT);
    if(argc==2 && !strcmp(argv[1],"origin"))origins();else {assert(argc==1);parameters();updates();}
    puts("IOB actual parameter counts and update preparation: PASS (host only)");return 0;
}
