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
static void periodic_measurement(void)
{
    struct vector { uint32_t group,period,sdu,pdu,flush,sdus,fragments,pdus,collect,source,delivery,discard; };
    static const struct vector vectors[]={
        {80,10000,320,327,1,1,1,1,0,125,37,10000},
        {80,5000,1440,1447,1,2,1,2,5000,5125,37,10000},
        {80,5000,1440,720,2,2,2,4,5000,5125,10037,20000},
        {80,2500,720,720,3,4,1,4,7500,7625,20037,30000},
        {80,10000,2880,1440,1,1,2,2,0,125,37,10000},
        {120,1000,4095,2047,255,15,3,45,14000,14125,3810037,3825000},
    };
    for(unsigned i=0;i<sizeof(vectors)/sizeof(vectors[0]);i++) {
        const struct vector *v=&vectors[i];audio_iob_wire w=wire();
        w.group_interval=v->group;w.first_period_us=v->period;w.first_sdu=v->sdu;
        w.first_pdu=v->pdu;w.first_flush=v->flush;
        audio_iob_periodic_budget p,canary;memset(&canary,0x5a,sizeof(canary));p=canary;
        audio_result r=audio_iob_periodic_measure(&w,1,&p);
        if(v->pdus>15) { assert(r==AUDIO_E_UNSUPPORTED && !memcmp(&p,&canary,sizeof(p)));continue; }
        assert(r==AUDIO_OK && p.sdus_per_group==v->sdus && p.pdus_per_sdu==v->fragments &&
            p.required_new_pdus==v->pdus && p.collection_span_us==v->collect && p.source_span_us==v->source &&
            p.delivery_offset_us==v->delivery && p.discard_span_us==v->discard);
        /* First/second dimensions can differ; changing first never affects
         * the independent320B/10ms second-direction calculation. */
        w.group_interval=80;
        assert(audio_iob_periodic_measure(&w,0,&p)==AUDIO_OK && p.sdus_per_group==1 &&
            p.pdus_per_sdu==2 && p.required_new_pdus==2 && p.collection_span_us==0);
    }
    audio_iob_wire w=wire();audio_iob_periodic_budget p,canary;memset(&canary,0xa5,sizeof(canary));
    for(unsigned which=0;which<17;which++) {
        w=wire();unsigned first=1;audio_result expected=AUDIO_E_DATA;
        switch(which) {
        case 0:w.group_interval=0;break;
        case 1:w.group_interval=65536;break;
        case 2:w.first_sdu=0;break;
        case 3:w.first_sdu=4096;break;
        case 4:w.first_pdu=0;break;
        case 5:w.first_pdu=2048;break;
        case 6:w.first_period_us=0;break;
        case 7:w.first_period_us=0x100000;break;
        case 8:w.first_flush=0;break;
        case 9:w.first_flush=256;break;
        case 10:w.anchor_delay_us=0x1000000;break;
        case 11:w.reference_delay_us=0x1000000;break;
        case 12:w.first_period_us=3000;expected=AUDIO_E_UNSUPPORTED;break;
        case 13:w.first_adaptation=1;expected=AUDIO_E_UNSUPPORTED;break;
        case 14:w.group_interval=128;w.first_period_us=1000;expected=AUDIO_E_UNSUPPORTED;break;
        case 15:w.first_pdu=1;expected=AUDIO_E_UNSUPPORTED;break;
        default:first=2;expected=AUDIO_E_ARGUMENT;break;
        }
        p=canary;assert(audio_iob_periodic_measure(&w,first,&p)==expected);
        assert(!memcmp(&p,&canary,sizeof(p)));
    }
    w=wire();p=canary;assert(audio_iob_periodic_measure(NULL,1,&p)==AUDIO_E_ARGUMENT);
    assert(!memcmp(&p,&canary,sizeof(p)));
    assert(audio_iob_periodic_measure(&w,1,NULL)==AUDIO_E_ARGUMENT);
    /* Encoded maxima with15 SDUs/group, no32-bit product truncation. */
    w.group_interval=65535;w.first_period_us=546125;w.first_sdu=w.first_pdu=1;
    w.first_flush=255;w.anchor_delay_us=w.reference_delay_us=0xffffff;
    assert(audio_iob_periodic_measure(&w,1,&p)==AUDIO_OK && p.required_new_pdus==15);
    assert((uint64_t)p.discard_span_us==UINT64_C(65535)*125*255 &&
        (uint64_t)p.delivery_offset_us==UINT64_C(65535)*125*254+0xffffff);
}
static void single_view_admission(void)
{
    const audio_iob_periodic_geometry geometry={320,600};
    uint8_t data[320]={0};
    for(unsigned first=0;first<=1;++first) {
        for(unsigned change=0;change<14;++change) {
            audio_iob_wire w=wire();
            uint32_t *sdu=first?&w.first_sdu:&w.second_sdu;
            uint32_t *pdu=first?&w.first_pdu:&w.second_pdu;
            uint32_t *period=first?&w.first_period_us:&w.second_period_us;
            uint32_t *flush=first?&w.first_flush:&w.second_flush;
            uint32_t *bn=first?&w.first_new_packets:&w.second_new_packets;
            *pdu=327;*bn=*flush=1;
            switch(change) {
            case 1:*sdu=319;break;
            case 2:*pdu=319;break; /* independent encoded PDU field, not the view's data capacity */
            case 3:*pdu=0;break;
            case 4:*pdu=2048;break;
            case 5:*period=5000;break;
            case 6:*period=3333;break;
            case 7:*period=0;break;
            case 8:*flush=2;break;
            case 9:*flush=256;break;
            case 10:*bn=2;break;
            case 11:w.group_interval=65536;break;
            case 12:w.anchor_delay_us=0x1000000;break;
            case 13:if(first)w.first_adaptation=1;else w.second_adaptation=1;break;
            }
            audio_iob_periodic_budget old;
            audio_result expected=audio_iob_periodic_measure_geometry(&w,first,&geometry,&old);
            if(expected==AUDIO_OK &&
                (old.sdus_per_group!=1 || old.pdus_per_sdu!=1 || *bn!=1 || *flush!=1))
                expected=AUDIO_E_UNSUPPORTED;
            audio_result wire_result=audio_iob_periodic_measure(&w,first,&old);
            if(wire_result==AUDIO_OK &&
                (old.sdus_per_group!=1 || old.pdus_per_sdu!=1 || *bn!=1 || *flush!=1))
                wire_result=AUDIO_E_UNSUPPORTED;
            assert(audio_iob_periodic_admit_single_wire(&w,first)==wire_result);
            if(wire_result==AUDIO_OK)assert(old.source_span_us==w.reference_delay_us);
            for(size_t length=0;length<=sizeof(data);length+=sizeof(data)) {
                audio_iob_periodic_view view;
                assert(audio_iob_periodic_sdu_view_bounded(&geometry,0,0,data,length,1,&view)==AUDIO_OK);
                assert(view.data_capacity==geometry.max_sdu_bytes);
                assert(audio_iob_periodic_admit_single_view(&w,first,&view)==expected);
            }
        }
    }
    audio_iob_periodic_view fragment={.data_capacity=160,.fragments=2};
    audio_iob_wire w=wire();
    assert(audio_iob_periodic_admit_single_wire(NULL,0)==AUDIO_E_ARGUMENT);
    assert(audio_iob_periodic_admit_single_wire(&w,2)==AUDIO_E_ARGUMENT);
    assert(audio_iob_periodic_admit_single_view(&w,0,&fragment)==AUDIO_E_ARGUMENT);
    assert(audio_iob_periodic_admit_single_view(&w,0,NULL)==AUDIO_E_ARGUMENT);
}
int main(void)
{
    /* Exact lengths, no header write or PHY reduction. This arithmetic also
     * covers1440B without granting the ordinary640B build a larger SDU. */
    const uint32_t lengths[]={1,319,320,640,1440};
    for(unsigned i=0;i<sizeof(lengths)/sizeof(lengths[0]);i++)for(unsigned mic=0;mic<=4;mic+=4) {
        uint16_t n=0;uint32_t size=lengths[i];
        assert(audio_iob_buffer_measure(size,size+7u,(uint8_t)mic,AUDIO_IOB_BUFFER_COMPLETE_PDU,&n)==AUDIO_OK && n==size+7u+mic);
        assert(audio_iob_buffer_measure(size,size+7u,(uint8_t)mic,AUDIO_IOB_BUFFER_SINGLE_SDU,&n)==AUDIO_OK && n==size+mic);
    }
    for(unsigned which=0;which<8;which++) {
        uint16_t n=0xa55a;uint32_t size=320,pdu=327;uint8_t mic=4,layout=1;
        audio_result expected=AUDIO_E_ARGUMENT;
        switch(which) {
        case 0:size=0;break;
        case 1:size=4096;break;
        case 2:pdu=0;break;
        case 3:pdu=UINT32_MAX;break;
        case 4:mic=3;break;
        case 5:layout=2;break;
        case 6:pdu=319;expected=AUDIO_E_UNSUPPORTED;break;
        default:pdu=2047;expected=AUDIO_E_UNSUPPORTED;break;
        }
        assert(audio_iob_buffer_measure(size,pdu,mic,layout,&n)==expected && n==0xa55a);
    }
    assert(audio_iob_buffer_measure(320,327,0,1,NULL)==AUDIO_E_ARGUMENT);
    periodic_measurement();
    single_view_admission();
    oracle o;reset(&o);audio_iob_limits lim=limits(&o);audio_iob_wire w=wire();
    audio_radio_reference r=reference();audio_iob_plan p;
    assert(build(&w,&r,&lim,&p)==AUDIO_OK && o.calls==2);
    assert(p.group_us==10000 && p.event_us==5000 && p.occupied_us==9250 && p.reserved_us==9850);
    assert(p.anchor.coarse==1800 && p.anchor.fine_us==100 && p.reference_sequence==5);
    assert(p.tx.logical_id==0x654321 && p.rx.logical_id==0x123456 && !p.local_first);
    assert(p.tx.new_packets==3 && p.rx.new_packets==2 && p.tx.flush_us==20000 && p.rx.flush_us==10000);
    assert(p.tx.periodic.required_new_pdus==2 && p.rx.periodic.required_new_pdus==2);
    assert(p.tx.periodic.collection_span_us==0 && p.tx.periodic.source_span_us==125 &&
        p.tx.periodic.delivery_offset_us==10037);
    assert(p.rx.crc_initial==0x987654 && p.tx.crc_initial==0xdeadbeef);
    assert(p.negotiated.first_crc==0xff987654 && p.reference_delay_us==125);
    assert(o.seen[0].logical_id==0x123456 && o.seen[1].logical_id==0x654321);
    assert(p.rx.max_offset_us==2000 && p.rx.following_gap_us==150 && p.rx.max_frame_us==1850);
    assert(p.tx.max_offset_us==2250 && p.tx.following_gap_us==200 && p.tx.max_frame_us==2050);
    /* Delivery timing may change without moving the radio or parent phase. */
    audio_iob_plan delayed;audio_iob_wire other=w;other.anchor_delay_us=20000;reset(&o);
    assert(build(&other,&r,&lim,&delayed)==AUDIO_OK && delayed.anchor.coarse==p.anchor.coarse &&
        delayed.anchor.fine_us==p.anchor.fine_us && delayed.tx.periodic.delivery_offset_us==30000 &&
        delayed.rx.periodic.delivery_offset_us==20000);
    /* PHY frame + gap exactly fits the encoded offset; one extra us must
     * fail, even though the uncorrected offset-only airtime test accepted it. */
    reset(&o);o.required[0]=1850;o.required[1]=2050;
    assert(build(&w,&r,&lim,&p)==AUDIO_OK);
    reset(&o);o.required[0]=1851;
    assert(build(&w,&r,&lim,&p)==AUDIO_E_UNSUPPORTED);
    reset(&o);o.required[1]=2051;
    assert(build(&w,&r,&lim,&p)==AUDIO_E_UNSUPPORTED);
    /* Tight5000us event:20+20 slots fits, without adding two gaps again. */
    w.first_max_time=w.second_max_time=20;w.events=1;w.first_pdu=w.second_pdu=320;reset(&o);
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
    w.first_sdu=w.second_sdu=640;w.events=4;
    /* Four fragments need four new PDUs, not merely four event slots. */
    rejected(&w,&r,&lim,AUDIO_E_UNSUPPORTED);
    w.first_new_packets=w.second_new_packets=4;reset(&o);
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
    /* More opportunities cannot repair an undersized new-PDU budget. */
    w=wire();w.first_new_packets=1;rejected(&w,&r,&lim,AUDIO_E_UNSUPPORTED);
    /* Nor can a new-PDU allowance repair insufficient actual events. */
    w=wire();w.events=1;rejected(&w,&r,&lim,AUDIO_E_UNSUPPORTED);
    /* Arithmetic supports this standard relation; executable plan remains
     * single SDU/group until producer/deadline/security mappings are proven. */
    w=wire();w.first_sdu=160;w.first_period_us=5000;
    rejected(&w,&r,&lim,AUDIO_E_UNSUPPORTED);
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
