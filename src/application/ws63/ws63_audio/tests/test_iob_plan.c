#include "audio_iob_plan.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef struct { unsigned calls;uint32_t required[2];audio_result result;audio_iob_direction seen[2]; } oracle;
static audio_result airtime(void *user,const audio_iob_direction *d,uint32_t *us)
{
    oracle *o=user;unsigned n=o->calls++;assert(n<2);o->seen[n]=*d;
    *us=o->required[n];return o->result;
}
static audio_iob_wire wire(void)
{
    audio_iob_wire w={0};w.set_id=7;w.group_id=9;w.slot=4;w.receiver_order=1;
    w.instant=800;w.group_interval=80;w.event_interval=40;w.events=2;
    w.intra_us=150;w.inter_us=200;w.anchor_delay_us=37;w.reference_delay_us=125;
    w.first_id=0x123456;w.second_id=0x654321;
    w.first_frame=1;w.second_frame=2;w.first_bw=0;w.second_bw=1;
    w.first_pilot=0;w.second_pilot=3;w.first_crc_type=0;w.second_crc_type=1;
    w.first_crc=0xff987654;w.second_crc=0xdeadbeef;
    w.first_sdu=w.second_sdu=320;w.first_pdu=w.second_pdu=164;
    w.first_period_us=w.second_period_us=10000;
    w.first_max_time=16;w.second_max_time=18;w.first_new_packets=2;w.second_new_packets=3;
    w.first_flush=1;w.second_flush=2;w.first_feedback=26;w.second_feedback=7;
    return w;
}
static audio_radio_reference reference(void)
{
    audio_radio_reference r={0};r.generation=2;r.sequence=5;r.interval_ticks=80;
    r.remote_tick=0;r.local_tick=1000;r.local_fine_us=100;r.role=1;r.observed_us=10000;return r;
}
static audio_iob_limits limits(oracle *o)
{
    audio_iob_limits lim={0};lim.user=o;lim.airtime=airtime;lim.max_sdu=640;
    lim.max_pdu=512;lim.buffer_bytes=516;lim.frame_mask=0xffff;lim.bandwidth_mask=7;
    lim.pilot_mask=15;lim.crc_mask=3;lim.parent_reserved_us=400;lim.guard_us=200;return lim;
}
static void reset(oracle *o) { memset(o,0,sizeof(*o));o->required[0]=1500;o->required[1]=1700; }
static audio_result build(audio_iob_wire *w,audio_radio_reference *r,audio_iob_limits *lim,audio_iob_plan *p)
{ return audio_iob_plan_build(w,r->role,r,2,10000,lim,p); }
static void rejected(audio_iob_wire *w,audio_radio_reference *r,audio_iob_limits *lim,audio_result expected)
{
    audio_iob_plan p,canary;memset(&canary,0x5a,sizeof(canary));p=canary;
    reset(lim->user);assert(build(w,r,lim,&p)==expected);assert(!memcmp(&p,&canary,sizeof(p)));
}
int main(void)
{
    oracle o;reset(&o);audio_iob_limits lim=limits(&o);audio_iob_wire w=wire();
    audio_radio_reference r=reference();audio_iob_plan p;
    assert(build(&w,&r,&lim,&p)==AUDIO_OK && o.calls==2);
    assert(p.group_us==10000 && p.event_us==5000 && p.occupied_us==9250 && p.reserved_us==9850);
    assert(p.anchor.coarse==1801 && p.anchor.fine_us==12 && p.reference_sequence==5);
    assert(p.tx.logical_id==0x654321 && p.rx.logical_id==0x123456 && !p.local_first);
    assert(p.tx.new_packets==3 && p.rx.new_packets==2 && p.tx.flush_us==20000 && p.rx.flush_us==10000);
    assert(p.rx.crc_initial==0x987654 && p.tx.crc_initial==0xdeadbeef);
    assert(p.negotiated.first_crc==0xff987654 && p.reference_delay_us==125);
    assert(o.seen[0].logical_id==0x123456 && o.seen[1].logical_id==0x654321);
    assert(p.rx.max_offset_us==2000 && p.rx.following_gap_us==150 && p.rx.max_frame_us==1850);
    assert(p.tx.max_offset_us==2250 && p.tx.following_gap_us==200 && p.tx.max_frame_us==2050);
    /* PHY frame + gap exactly fits the encoded offset; one extra us must
     * fail, even though the uncorrected offset-only airtime test accepted it. */
    reset(&o);o.required[0]=1850;o.required[1]=2050;
    assert(build(&w,&r,&lim,&p)==AUDIO_OK);
    reset(&o);o.required[0]=1851;
    assert(build(&w,&r,&lim,&p)==AUDIO_E_UNSUPPORTED);
    reset(&o);o.required[1]=2051;
    assert(build(&w,&r,&lim,&p)==AUDIO_E_UNSUPPORTED);
    /* Tight5000us event:20+20 slots fits, without adding two gaps again. */
    w.first_max_time=w.second_max_time=20;w.events=1;reset(&o);
    assert(build(&w,&r,&lim,&p)==AUDIO_OK && p.occupied_us==5000);
    w=wire();reset(&o);
    /* All G/T x first/second mappings; application roles are absent. */
    for(unsigned role=0;role<2;role++) for(unsigned order=0;order<2;order++) {
        reset(&o);r=reference();r.role=(uint8_t)role;
        if(!role) { r.local_tick=r.remote_tick;r.local_fine_us=0; }
        w=wire();w.receiver_order=order;
        assert(build(&w,&r,&lim,&p)==AUDIO_OK);
        unsigned first=role?!order:order;assert(p.local_first==first);
        assert(p.tx.logical_id==(first?w.first_id:w.second_id));
        assert(p.rx.logical_id==(first?w.second_id:w.first_id));
    }
    r=reference();w=wire();w.tag=7;w.reason=4;reset(&o);
    assert(build(&w,&r,&lim,&p)==AUDIO_OK && !p.negotiated.tag && !p.negotiated.reason);
    w=wire();lim.mic_bytes=4;reset(&o);
    assert(build(&w,&r,&lim,&p)==AUDIO_OK && p.tx.storage_bytes==168 && o.seen[0].storage_bytes==168);
    lim.buffer_bytes=167;rejected(&w,&r,&lim,AUDIO_E_UNSUPPORTED);
    lim=limits(&o);lim.mic_bytes=3;rejected(&w,&r,&lim,AUDIO_E_ARGUMENT);lim=limits(&o);
    /*640B/20ms is normalized without truncating to the old diagnostic payload. */
    w.group_interval=160;w.first_period_us=w.second_period_us=20000;
    w.first_sdu=w.second_sdu=640;w.events=4;reset(&o);
    assert(build(&w,&r,&lim,&p)==AUDIO_OK && p.tx.sdu_max==640 && p.group_us==20000 && p.occupied_us==19250);
    w.first_sdu=641;rejected(&w,&r,&lim,AUDIO_E_UNSUPPORTED);
    w=wire();w.first_pdu=513;rejected(&w,&r,&lim,AUDIO_E_UNSUPPORTED);
    w=wire();lim.max_pdu=2047;lim.buffer_bytes=2051;lim.mic_bytes=4;w.first_pdu=2044;
    rejected(&w,&r,&lim,AUDIO_E_UNSUPPORTED); /*11-bit native length incl MIC*/
    lim=limits(&o);w=wire();w.slot=3;rejected(&w,&r,&lim,AUDIO_E_UNSUPPORTED);
    w=wire();w.first_adaptation=1;rejected(&w,&r,&lim,AUDIO_E_UNSUPPORTED);
    w=wire();w.first_id=w.second_id;reset(&o);assert(build(&w,&r,&lim,&p)==AUDIO_OK);
    w=wire();w.first_feedback=1;rejected(&w,&r,&lim,AUDIO_E_UNSUPPORTED);
    w=wire();w.second_feedback=0;rejected(&w,&r,&lim,AUDIO_E_UNSUPPORTED);
    w=wire();w.first_period_us=20000;rejected(&w,&r,&lim,AUDIO_E_UNSUPPORTED);
    w=wire();w.events=0;rejected(&w,&r,&lim,AUDIO_E_DATA);
    w=wire();w.events=3;rejected(&w,&r,&lim,AUDIO_E_DATA);
    w=wire();w.inter_us=2250;rejected(&w,&r,&lim,AUDIO_E_DATA);
    w=wire();w.first_max_time=40;rejected(&w,&r,&lim,AUDIO_E_DATA);
    w=wire();w.first_new_packets=0;rejected(&w,&r,&lim,AUDIO_E_DATA);
    w=wire();w.first_frame=UINT32_MAX;rejected(&w,&r,&lim,AUDIO_E_DATA);
    w=wire();lim.frame_mask=1;rejected(&w,&r,&lim,AUDIO_E_UNSUPPORTED);
    lim=limits(&o);lim.guard_us=351;rejected(&w,&r,&lim,AUDIO_E_RESOURCE);
    lim.guard_us=UINT32_MAX;lim.parent_reserved_us=UINT32_MAX;rejected(&w,&r,&lim,AUDIO_E_RESOURCE);
    lim=limits(&o);lim.airtime=NULL;rejected(&w,&r,&lim,AUDIO_E_UNSUPPORTED);lim=limits(&o);
    reset(&o);o.result=AUDIO_E_UNSUPPORTED;assert(build(&w,&r,&lim,&p)==AUDIO_E_UNSUPPORTED && o.calls==1);
    reset(&o);o.required[1]=2251;assert(build(&w,&r,&lim,&p)==AUDIO_E_UNSUPPORTED && o.calls==2);
    reset(&o);o.required[0]=0;assert(build(&w,&r,&lim,&p)==AUDIO_E_DATA && o.calls==1);
    r.generation=1;rejected(&w,&r,&lim,AUDIO_E_STALE);r=reference();r.observed_us=11000;
    rejected(&w,&r,&lim,AUDIO_E_STALE);r=reference();w.instant=0;rejected(&w,&r,&lim,AUDIO_E_ARGUMENT);
    /* A complete peer-controlled bit flip sweep cannot publish invalid plans
     * or overflow. This calls the real decoder and compiler with model limits. */
    w=wire();uint8_t bytes[56];size_t size;assert(audio_iob_wire_encode(0x22,&w,bytes,sizeof(bytes),&size)==AUDIO_OK);
    for(unsigned bit=0;bit<448;bit++) {
        uint8_t changed[56];memcpy(changed,bytes,56);changed[bit/8]^=(uint8_t)(1u<<(bit%8));
        audio_iob_wire v;reset(&o);r=reference();audio_iob_plan canary;memset(&canary,0xa5,sizeof(canary));p=canary;
        if(audio_iob_wire_decode(0x22,changed,56,&v)!=AUDIO_OK) continue;
        audio_result result=build(&v,&r,&lim,&p);
        if(result!=AUDIO_OK) assert(!memcmp(&p,&canary,sizeof(p)));
        else assert(p.reserved_us<=p.group_us && p.tx.sdu_max<=640 && p.rx.sdu_max<=640);
    }
    puts("IOB plan normalization/geometry PASS; radio airtime is a model, no native start");return 0;
}
