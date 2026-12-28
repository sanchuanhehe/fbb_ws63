#include "audio_iob_service.h"
#include "audio_iob_budget.h"
#include "audio_receive_clock.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <inttypes.h>

static audio_iob_wire wire(void)
{
    return (audio_iob_wire){.slot=4,.receiver_order=1,.group_interval=80,.event_interval=26,.events=2,
        .intra_us=125,.inter_us=125,.anchor_delay_us=8000,.reference_delay_us=2500,
        .first_id=0x123456,.second_id=0x123456,.first_frame=1,.second_frame=1,
        .first_bw=2,.second_bw=2,.first_pilot=2,.second_pilot=2,
        .first_sdu=1440,.second_sdu=1440,.first_pdu=1447,.second_pdu=1447,
        .first_period_us=5000,.second_period_us=5000,.first_max_time=13,.second_max_time=13,
        .first_new_packets=2,.second_new_packets=2,.first_flush=1,.second_flush=1,
        .first_feedback=26,.second_feedback=7};
}
static audio_iob_service_request request(const audio_iob_wire *w)
{
    audio_iob_service_request r={.wire=w,.frame_us={1404,1404}};
    for(unsigned d=0;d<2;d++)r.direction[d]=(audio_iob_service_policy){
        .first_ready_phase_us=1000,.source_jitter_us=100,.submit_bound_us=500,
        .producer_cutoff_us=-500,.host_bound_us=1000,.clock_error_us=100,
        .deadline_us=30000,.burst_sdu_limit=1,.event_count=2,.new_event={0,1}};
    return r;
}
static void reject(const audio_iob_service_request *r,audio_result result,
    audio_iob_service_reason reason,unsigned direction)
{
    audio_iob_service_budget out,before;memset(&before,0x5a,sizeof(before));out=before;
    audio_iob_service_error error={0};
    assert(audio_iob_service_measure(r,&out,&error)==result);
    assert(error.reason==reason && error.direction==direction && !memcmp(&out,&before,sizeof(out)));
}
static void timeline(void)
{
    audio_iob_wire w=wire();audio_iob_service_request r=request(&w);
    audio_iob_service_budget out;audio_iob_service_error error;
    assert(audio_iob_service_measure(&r,&out,&error)==AUDIO_OK && error.reason==AUDIO_SERVICE_OK);
    for(unsigned d=0;d<2;d++) {
        const audio_iob_service_direction *v=&out.direction[d];
        assert(v->sdus==2 && v->fragments==1 && v->new_pdus==2 && v->batch_payload_bytes==2880);
        assert(v->delivery_offset_us==8000 && v->max_ready_to_consume_us==14700);
        assert(v->sdu[0].ready_earliest_us==-6600 && v->sdu[0].ready_latest_us==-6400);
        assert(v->sdu[1].ready_earliest_us==-1600 && v->sdu[1].ready_latest_us==-1400);
        assert(v->sdu[0].radio_end_us==(d?3029:1404) && v->sdu[1].radio_end_us==(d?6279:4654));
        assert(v->sdu[0].delivery_us==8000 && v->sdu[1].delivery_us==13000 &&
            v->sdu[0].consume_us==8000 && v->sdu[1].consume_us==13000);
        assert(v->sdu[0].first_event==0 && v->sdu[1].last_event==1);
    }
    /* The counterexample that byte-rate/slot totals miss: two5ms sources in a
     *10ms group with reference delay0 cannot meet this batch-load cutoff. */
    w.reference_delay_us=0;reject(&r,AUDIO_E_TIMEOUT,AUDIO_SERVICE_SOURCE_SETUP,0);w=wire();
    /* Old0 anchor/FT1 cannot certify delivery at group start after a nonzero
     * PHY frame. Actual callback content does not change that timing failure. */
    w.anchor_delay_us=0;reject(&r,AUDIO_E_TIMEOUT,AUDIO_SERVICE_DELIVERY,0);w=wire();
    r.direction[0].sink_delay_us=20000;reject(&r,AUDIO_E_TIMEOUT,AUDIO_SERVICE_DEADLINE,0);
    r=request(&w);r.direction[0].deadline_us=r.direction[1].deadline_us=14700;
    assert(audio_iob_service_measure(&r,&out,NULL)==AUDIO_OK);
    --r.direction[1].deadline_us;reject(&r,AUDIO_E_TIMEOUT,AUDIO_SERVICE_DEADLINE,1);
    r=request(&w);r.direction[1].host_bound_us=4871;
    assert(audio_iob_service_measure(&r,&out,NULL)==AUDIO_OK);
    ++r.direction[1].host_bound_us;reject(&r,AUDIO_E_TIMEOUT,AUDIO_SERVICE_DELIVERY,1);
    r=request(&w);r.direction[1].submit_bound_us=900;
    assert(audio_iob_service_measure(&r,&out,NULL)==AUDIO_OK);
    ++r.direction[1].submit_bound_us;reject(&r,AUDIO_E_TIMEOUT,AUDIO_SERVICE_SOURCE_SETUP,1);
    r=request(&w);r.direction[1].clock_error_us=101;
    assert(audio_iob_service_measure(&r,&out,NULL)==AUDIO_OK && out.direction[1].max_ready_to_consume_us==14701);
    /* SDU periods differ without merging directions. One10ms reverse SDU
     * has a distinct collection/ready origin; radio opportunities stay shared. */
    w.second_period_us=10000;r=request(&w);r.direction[1].event_count=1;
    assert(audio_iob_service_measure(&r,&out,NULL)==AUDIO_OK && out.direction[1].sdus==1 &&
        out.direction[1].batch_payload_bytes==1440 && out.direction[1].sdu[0].ready_earliest_us==-1600);
}
static void completion_axis(void)
{
    audio_iob_wire w=wire();audio_iob_service_request r=request(&w);audio_iob_service_budget out;
    for(unsigned d=0;d<2;d++) {
        r.direction[d].playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;r.direction[d].receive_buffer_us=10000;
        r.direction[d].delivery_response_us=100;r.direction[d].consume_response_us=250;
    }
    reject(&r,AUDIO_E_BUSY,AUDIO_SERVICE_TIMING_UNKNOWN,0);
    r.direction[0].timing_specified=AUDIO_SERVICE_RX_ALL;
    reject(&r,AUDIO_E_BUSY,AUDIO_SERVICE_TIMING_UNKNOWN,1);
    r.direction[1].timing_specified=AUDIO_SERVICE_RX_ALL;
    assert(audio_iob_service_measure(&r,&out,NULL)==AUDIO_OK);
    assert(out.direction[0].completion_phase_min_us==-9750 && out.direction[0].completion_phase_max_us==-5596 &&
        out.direction[1].completion_phase_min_us==-8125 && out.direction[1].completion_phase_max_us==-3971);
    assert(out.direction[0].sdu[0].consume_us==12654 && out.direction[0].max_ready_to_consume_us==19354 &&
        out.direction[1].sdu[0].consume_us==14279 && out.direction[1].max_ready_to_consume_us==20979);
    for(unsigned d=0;d<2;d++)assert(out.direction[d].sdu[1].consume_us-out.direction[d].sdu[0].consume_us==5000);
    /* Exact formal-callback availability at earliest playback is too late for
     * startup admission. A future frame cannot slide the whole absolute axis. */
    r.direction[0].receive_buffer_us=9950;reject(&r,AUDIO_E_TIMEOUT,AUDIO_SERVICE_PLAYOUT,0);
    r.direction[0].receive_buffer_us=9951;assert(audio_iob_service_measure(&r,&out,NULL)==AUDIO_OK);
    /* The business/service envelope and actual cursor query share strict
     * reserve semantics. Negative/zero relative intervals must not wrap and
     * equality cannot be made feasible by rebasing the frame's play target. */
    for(uint32_t buffer=9700;buffer<=10000;buffer++) {
        r.direction[0].receive_buffer_us=buffer;audio_iob_service_error error;
        audio_receive_window window;
        audio_result result=audio_iob_service_measure(&r,&out,&error);
        uint64_t play=UINT64_C(1008000)+buffer-9750u;
        audio_result observed=audio_receive_clock_window(65535,play,65535,5000,1008000,100,100,&window);
        assert(result==observed);
        if(buffer<=9950)assert(result==AUDIO_E_TIMEOUT && error.reason==AUDIO_SERVICE_PLAYOUT && !error.direction);
        else assert(result==AUDIO_OK && window.slack_us==buffer-9950u);
    }
    r.direction[0].receive_buffer_us=9951;
    r.direction[0].sink_delay_us=1;reject(&r,AUDIO_E_DATA,AUDIO_SERVICE_FIELDS,0);
    r.direction[0].sink_delay_us=0;r.direction[0].timing_specified=16;reject(&r,AUDIO_E_DATA,AUDIO_SERVICE_FIELDS,0);
    r=request(&w);r.direction[0].receive_buffer_us=1;reject(&r,AUDIO_E_DATA,AUDIO_SERVICE_FIELDS,0);
}
static void fragments_and_parent(void)
{
    audio_iob_wire w=wire();w.group_interval=160;w.events=4;w.event_interval=10;
    w.first_period_us=w.second_period_us=20000;w.first_sdu=w.second_sdu=640;
    w.first_pdu=w.second_pdu=160;w.first_max_time=w.second_max_time=5;
    w.first_new_packets=w.second_new_packets=4;
    audio_iob_service_request r=request(&w);r.frame_us[0]=r.frame_us[1]=400;
    for(unsigned d=0;d<2;d++) {
        r.direction[d].event_count=4;
        for(unsigned i=0;i<4;i++)r.direction[d].new_event[i]=(uint8_t)i;
    }
    audio_iob_service_budget out;
    assert(audio_iob_service_measure(&r,&out,NULL)==AUDIO_OK && out.direction[0].fragments==4 &&
        out.direction[0].sdus==1 && out.direction[0].sdu[0].last_event==3 &&
        out.direction[0].sdu[0].radio_end_us==4150 && out.direction[1].sdu[0].radio_end_us==4775);
    w.first_new_packets=3;reject(&r,AUDIO_E_UNSUPPORTED,AUDIO_SERVICE_GEOMETRY,0);
    w.first_new_packets=4;w.events=5;r.direction[0].new_event[3]=r.direction[1].new_event[3]=4;
    assert(audio_iob_service_measure(&r,&out,NULL)==AUDIO_OK && out.direction[0].new_pdus==4);
    /* Even a valid per-SDU pattern needs independent current parent admission.
     * Two17/13 events are7500us; phase2500+tail500 does not fit a10ms parent. */
    w=wire();w.first_max_time=17;w.event_interval=30;r=request(&w);
    assert(audio_iob_service_measure(&r,&out,NULL)==AUDIO_OK);
    audio_iob_parent_window window={.group_ticks=80,.parent_ticks=80,.parent_busy_ticks=8,
        .advance_ticks=4,.phase_us=2500,.occupied_us=7500,.before_us=1000,.after_us=500};
    audio_iob_parent_budget parent;assert(audio_iob_parent_measure(&window,&parent)==AUDIO_E_RESOURCE);
}
static void invalid(void)
{
    audio_iob_wire w=wire();audio_iob_service_request r=request(&w);
    audio_iob_service_budget out;
    assert(audio_iob_service_measure(NULL,&out,NULL)==AUDIO_E_ARGUMENT);
    assert(audio_iob_service_measure(&r,NULL,NULL)==AUDIO_E_ARGUMENT);
    r.wire=NULL;reject(&r,AUDIO_E_ARGUMENT,AUDIO_SERVICE_FIELDS,0);r=request(&w);
    w.first_max_time=512;reject(&r,AUDIO_E_DATA,AUDIO_SERVICE_FIELDS,0);w=wire();
    w.slot=3;reject(&r,AUDIO_E_UNSUPPORTED,AUDIO_SERVICE_FIELDS,0);w=wire();
    w.second_sdu=0;reject(&r,AUDIO_E_UNSUPPORTED,AUDIO_SERVICE_FIELDS,0);w=wire();
    w.first_period_us=3000;reject(&r,AUDIO_E_UNSUPPORTED,AUDIO_SERVICE_CAPACITY,0);w=wire();
    r.direction[1].event_count=1;reject(&r,AUDIO_E_UNSUPPORTED,AUDIO_SERVICE_EVENT_MAP,1);r=request(&w);
    r.direction[1].new_event[1]=0;reject(&r,AUDIO_E_DATA,AUDIO_SERVICE_EVENT_MAP,1);r=request(&w);
    r.direction[1].new_event[1]=2;reject(&r,AUDIO_E_DATA,AUDIO_SERVICE_EVENT_MAP,1);r=request(&w);
    r.direction[1].burst_sdu_limit=2;reject(&r,AUDIO_E_UNSUPPORTED,AUDIO_SERVICE_BURST,1);r=request(&w);
    r.direction[1].source_jitter_us=1000;reject(&r,AUDIO_E_UNSUPPORTED,AUDIO_SERVICE_SOURCE_WINDOW,1);r=request(&w);
    r.direction[1].first_ready_phase_us=5001;reject(&r,AUDIO_E_DATA,AUDIO_SERVICE_FIELDS,1);r=request(&w);
    r.direction[1].first_ready_phase_us=5000;r.direction[1].source_jitter_us=1;
    reject(&r,AUDIO_E_UNSUPPORTED,AUDIO_SERVICE_SOURCE_WINDOW,1);r=request(&w);
    r.direction[1].producer_cutoff_us=2000;reject(&r,AUDIO_E_DATA,AUDIO_SERVICE_EVENT_MAP,1);r=request(&w);
    r.frame_us[1]=UINT32_MAX;reject(&r,AUDIO_E_UNSUPPORTED,AUDIO_SERVICE_GEOMETRY,0);
    /* Signed relative coordinates and >32bit consume time must not wrap into
     * a plausible deadline.15 SDUs remains bounded by the selected IND. */
    w=wire();w.group_interval=65535;w.first_period_us=w.second_period_us=546125;
    w.first_sdu=w.second_sdu=w.first_pdu=w.second_pdu=1;w.events=15;w.event_interval=2;
    w.first_max_time=w.second_max_time=1;w.intra_us=w.inter_us=0;
    w.first_new_packets=w.second_new_packets=15;w.first_flush=w.second_flush=255;
    w.anchor_delay_us=w.reference_delay_us=0xffffff;r=request(&w);r.frame_us[0]=r.frame_us[1]=1;
    for(unsigned d=0;d<2;d++) {
        r.direction[d].event_count=15;r.direction[d].sink_delay_us=UINT32_MAX;
        r.direction[d].deadline_us=UINT32_MAX;
        for(unsigned i=0;i<15;i++)r.direction[d].new_event[i]=(uint8_t)i;
    }
    reject(&r,AUDIO_E_TIMEOUT,AUDIO_SERVICE_DEADLINE,0);
}
static audio_iob_timing_limits limits(void)
{
    return (audio_iob_timing_limits){.version=1,.quantum_us=1,
        .anchor_max_us=0xffffff,.reference_max_us=0xffffff};
}
static void derive_rejected(const audio_iob_service_request *r,const audio_iob_timing_limits *l,
    audio_result expected,audio_iob_service_reason reason,unsigned direction,unsigned sdu)
{
    audio_iob_service_timing out={0xa5a5a5a5,0x5a5a5a5a},before=out;
    audio_iob_wire before_wire=*r->wire;audio_iob_service_request before_request=*r;
    audio_iob_service_error e;
    assert(audio_iob_service_derive(r,l,&out,&e)==expected && e.reason==reason &&
        e.direction==direction && e.sdu==sdu && !memcmp(&out,&before,sizeof(out)));
    assert(!memcmp(r->wire,&before_wire,sizeof(before_wire)) && !memcmp(r,&before_request,sizeof(*r)));
}
static void timing_derivation(void)
{
    audio_iob_wire w=wire(),before=w;audio_iob_service_request r=request(&w);
    audio_iob_timing_limits l=limits();audio_iob_service_timing t;audio_iob_service_error e;
    /* Two SDUs per group: last source and first reverse-direction delivery
     * constrain DIFFERENT scalar fields. Neither comes from template8ms/2.5ms. */
    assert(audio_iob_service_derive(&r,&l,&t,&e)==AUDIO_OK && e.reason==AUDIO_SERVICE_OK);
    assert(t.anchor_us==4129 && t.reference_us==2100 && !memcmp(&w,&before,sizeof(w)));
    w.anchor_delay_us=t.anchor_us;w.reference_delay_us=t.reference_us;
    audio_iob_service_budget out;
    assert(audio_iob_service_measure(&r,&out,NULL)==AUDIO_OK);
    /* Exact equality remains legal only for a model without the strict gate.
     * The second direction is limiting. Never retime an accepted wire. */
    r.direction[0].complete_before_delivery=1;
    assert(audio_iob_service_measure(&r,&out,NULL)==AUDIO_OK);
    r.direction[1].complete_before_delivery=2;
    reject(&r,AUDIO_E_DATA,AUDIO_SERVICE_FIELDS,1);
    r.direction[1].complete_before_delivery=1;
    reject(&r,AUDIO_E_TIMEOUT,AUDIO_SERVICE_DELIVERY,1);
    assert(audio_iob_service_derive(&r,&l,&t,&e)==AUDIO_OK && t.anchor_us==4130 &&
        t.reference_us==2100 && w.anchor_delay_us==4129);
    l.anchor_max_us=4129;
    derive_rejected(&r,&l,AUDIO_E_UNSUPPORTED,AUDIO_SERVICE_DELIVERY,1,0);
    l=limits();l.quantum_us=125;
    r.direction[1].host_bound_us=1121;
    assert(audio_iob_service_derive(&r,&l,&t,&e)==AUDIO_OK && t.anchor_us==4375);
    w.anchor_delay_us=4250;
    reject(&r,AUDIO_E_TIMEOUT,AUDIO_SERVICE_DELIVERY,1);
    ++w.anchor_delay_us;
    assert(audio_iob_service_measure(&r,&out,NULL)==AUDIO_OK);
    l=limits();w.anchor_delay_us=4129;r=request(&w);
    --w.anchor_delay_us;reject(&r,AUDIO_E_TIMEOUT,AUDIO_SERVICE_DELIVERY,1);++w.anchor_delay_us;
    --w.reference_delay_us;reject(&r,AUDIO_E_TIMEOUT,AUDIO_SERVICE_SOURCE_SETUP,0);
    w=wire();l.quantum_us=125;
    assert(audio_iob_service_derive(&r,&l,&t,NULL)==AUDIO_OK && t.anchor_us==4250 && t.reference_us==2125);
    l.anchor_min_us=4300;l.reference_min_us=2200;
    assert(audio_iob_service_derive(&r,&l,&t,NULL)==AUDIO_OK && t.anchor_us==4375 && t.reference_us==2250);
    l=limits();l.anchor_max_us=4128;derive_rejected(&r,&l,AUDIO_E_UNSUPPORTED,AUDIO_SERVICE_DELIVERY,1,0);
    l=limits();l.reference_max_us=2099;derive_rejected(&r,&l,AUDIO_E_UNSUPPORTED,AUDIO_SERVICE_SOURCE_SETUP,0,1);
    l=limits();w.first_flush=w.second_flush=2;
    assert(audio_iob_service_derive(&r,&l,&t,NULL)==AUDIO_OK && !t.anchor_us && t.reference_us==2100);
    /* Fragmented source: last PDU, not first-fragment airtime, bounds r1. */
    w=wire();w.group_interval=160;w.events=4;w.event_interval=10;
    w.first_period_us=w.second_period_us=20000;w.first_sdu=w.second_sdu=640;
    w.first_pdu=w.second_pdu=160;w.first_max_time=w.second_max_time=5;
    w.first_new_packets=w.second_new_packets=4;r=request(&w);r.frame_us[0]=r.frame_us[1]=400;
    for(unsigned d=0;d<2;d++){r.direction[d].event_count=4;for(unsigned i=0;i<4;i++)r.direction[d].new_event[i]=(uint8_t)i;}
    assert(audio_iob_service_derive(&r,&l,&t,NULL)==AUDIO_OK && t.anchor_us==5875 && t.reference_us==2100);
    /* Asymmetric periods/ready bounds: direction1/SDU0 now owns R. */
    w=wire();w.second_period_us=10000;r=request(&w);r.direction[1].event_count=1;
    r.direction[1].first_ready_phase_us=5000;
    assert(audio_iob_service_derive(&r,&l,&t,NULL)==AUDIO_OK && t.anchor_us==4129 && t.reference_us==6100);
    l.reference_max_us=6099;derive_rejected(&r,&l,AUDIO_E_UNSUPPORTED,AUDIO_SERVICE_SOURCE_SETUP,1,0);
}
static void timing_failures(void)
{
    audio_iob_wire w=wire();audio_iob_service_request r=request(&w);audio_iob_timing_limits l=limits();
    audio_iob_service_timing t={3,7};audio_iob_service_error e;
    assert(audio_iob_service_derive(NULL,&l,&t,&e)==AUDIO_E_ARGUMENT);
    assert(audio_iob_service_derive(&r,NULL,&t,&e)==AUDIO_E_ARGUMENT);
    assert(audio_iob_service_derive(&r,&l,NULL,&e)==AUDIO_E_ARGUMENT && t.anchor_us==3 && t.reference_us==7);
    l.version=0;derive_rejected(&r,&l,AUDIO_E_UNSUPPORTED,AUDIO_SERVICE_FIELDS,0,0);
    l=limits();l.quantum_us=0;derive_rejected(&r,&l,AUDIO_E_ARGUMENT,AUDIO_SERVICE_FIELDS,0,0);
    l=limits();l.quantum_us=0x1000000;derive_rejected(&r,&l,AUDIO_E_ARGUMENT,AUDIO_SERVICE_FIELDS,0,0);
    l=limits();l.anchor_min_us=2;l.anchor_max_us=1;derive_rejected(&r,&l,AUDIO_E_ARGUMENT,AUDIO_SERVICE_FIELDS,0,0);
    l=limits();l.reference_max_us=0x1000000;derive_rejected(&r,&l,AUDIO_E_ARGUMENT,AUDIO_SERVICE_FIELDS,0,0);
    l=limits();w.anchor_delay_us=0x1000000;derive_rejected(&r,&l,AUDIO_E_DATA,AUDIO_SERVICE_FIELDS,0,0);
    w=wire();w.reference_delay_us=0x1000000;derive_rejected(&r,&l,AUDIO_E_DATA,AUDIO_SERVICE_FIELDS,0,0);w=wire();
    r.direction[0].producer_cutoff_us=1;derive_rejected(&r,&l,AUDIO_E_DATA,AUDIO_SERVICE_EVENT_MAP,0,0);r=request(&w);
    r.direction[0].producer_cutoff_us=INT32_MIN;derive_rejected(&r,&l,AUDIO_E_UNSUPPORTED,AUDIO_SERVICE_SOURCE_SETUP,0,1);r=request(&w);
    r.direction[1].host_bound_us=UINT32_MAX;derive_rejected(&r,&l,AUDIO_E_UNSUPPORTED,AUDIO_SERVICE_DELIVERY,1,0);r=request(&w);
    r.direction[0].deadline_us=1000;derive_rejected(&r,&l,AUDIO_E_TIMEOUT,AUDIO_SERVICE_DEADLINE,0,0);r=request(&w);
    for(unsigned d=0;d<2;d++) {
        r.direction[d].playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;
        r.direction[d].receive_buffer_us=10000;r.direction[d].delivery_response_us=100;
        r.direction[d].consume_response_us=250;
    }
    derive_rejected(&r,&l,AUDIO_E_BUSY,AUDIO_SERVICE_TIMING_UNKNOWN,0,0);
    r.direction[0].timing_specified=r.direction[1].timing_specified=AUDIO_SERVICE_RX_ALL;
    assert(audio_iob_service_derive(&r,&l,&t,NULL)==AUDIO_OK);
    r.direction[0].receive_buffer_us=1;derive_rejected(&r,&l,AUDIO_E_TIMEOUT,AUDIO_SERVICE_PLAYOUT,0,0);
    r=request(&w);l.quantum_us=0xffffff;
    r.direction[0].deadline_us=r.direction[1].deadline_us=UINT32_MAX;
    assert(audio_iob_service_derive(&r,&l,&t,NULL)==AUDIO_OK && t.anchor_us==0xffffff && t.reference_us==0xffffff);
    /* Overlapping outputs/errors must not corrupt a previously accepted wire,
     * policy or the caller's result, even when other input fields are invalid. */
    r=request(&w);l=limits();audio_iob_wire before=w;
    assert(audio_iob_service_derive(&r,&l,(void *)&w,&e)==AUDIO_E_ARGUMENT && !memcmp(&w,&before,sizeof(w)));
    assert(audio_iob_service_derive(&r,&l,&t,(void *)&w)==AUDIO_E_ARGUMENT && !memcmp(&w,&before,sizeof(w)));
    audio_iob_service_request before_r=r;
    assert(audio_iob_service_derive(&r,&l,(void *)&r,NULL)==AUDIO_E_ARGUMENT && !memcmp(&r,&before_r,sizeof(r)));
    audio_iob_timing_limits before_l=l;
    assert(audio_iob_service_derive(&r,&l,(void *)&l,NULL)==AUDIO_E_ARGUMENT && !memcmp(&l,&before_l,sizeof(l)));
    audio_iob_service_timing before_t=t;
    assert(audio_iob_service_derive(&r,&l,&t,(void *)&t)==AUDIO_E_ARGUMENT && !memcmp(&t,&before_t,sizeof(t)));
    audio_iob_periodic_geometry g={0};r.geometry[0]=&g;
    assert(audio_iob_service_derive(&r,&l,(void *)&g,NULL)==AUDIO_E_ARGUMENT);
}
static void timing_grid(void)
{
    /* Exhaust the EXISTING full checker, not another airtime/scheduler model:
     * every feasible125us grid point must be >= the derived component-wise
     * minimum. Includes asymmetric collection periods, FT and receive origins. */
    const unsigned periods[]={2500,5000,10000};unsigned cases=0,points=0;
    for(unsigned i=0;i<3;i++)for(unsigned ft=1;ft<=2;ft++)for(unsigned late=0;late<2;late++)
      for(unsigned completion=0;completion<2;completion++)for(unsigned strict=0;strict<4;strict++) {
        audio_iob_wire w=wire();w.first_period_us=periods[i];w.second_period_us=10000;
        w.events=4;w.event_interval=8;w.first_max_time=w.second_max_time=4;
        w.first_sdu=w.second_sdu=w.first_pdu=w.second_pdu=32;
        w.first_new_packets=10000u/periods[i];w.second_new_packets=1;
        w.first_flush=w.second_flush=ft;audio_iob_service_request r=request(&w);
        r.direction[0].complete_before_delivery=(uint8_t)(strict&1u);
        r.direction[1].complete_before_delivery=(uint8_t)(strict>>1);
        r.frame_us[0]=r.frame_us[1]=350;
        for(unsigned d=0;d<2;d++) {
            unsigned count=d?1u:10000u/periods[i],p=d?10000u:periods[i];
            r.direction[d].first_ready_phase_us=p/2u;r.direction[d].event_count=(uint8_t)count;
            r.direction[d].deadline_us=60000;
            for(unsigned j=0;j<count;j++)r.direction[d].new_event[j]=(uint8_t)(late?4u-count+j:j);
            if(completion){r.direction[d].playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;
                r.direction[d].receive_buffer_us=20000;r.direction[d].delivery_response_us=100;
                r.direction[d].consume_response_us=250;r.direction[d].timing_specified=AUDIO_SERVICE_RX_ALL;}
        }
        audio_iob_timing_limits l=limits();l.quantum_us=125;
        audio_iob_service_timing t;assert(audio_iob_service_derive(&r,&l,&t,NULL)==AUDIO_OK);
        unsigned min_a=UINT32_MAX,min_r=UINT32_MAX;audio_iob_service_budget out;
        for(unsigned a=0;a<=8000;a+=125)for(unsigned ref=0;ref<=7000;ref+=125) {
            w.anchor_delay_us=a;w.reference_delay_us=ref;points++;
            if(audio_iob_service_measure(&r,&out,NULL)!=AUDIO_OK)continue;
            assert(a>=t.anchor_us && ref>=t.reference_us);
            if(a<min_a)min_a=a;
            if(ref<min_r)min_r=ref;
        }
        assert(min_a==t.anchor_us && min_r==t.reference_us);cases++;
    }
    printf("Derived timing checked against %u fixed-map cases / %u grid points; MODEL only\n",cases,points);
}
static void dump(void)
{
    const unsigned periods[]={2500,5000,10000},references[]={0,1000,2500,5000};
    const unsigned anchors[]={0,2000,5000,8000,20000};
    for(unsigned i=0;i<3;i++)for(unsigned j=0;j<4;j++)for(unsigned k=0;k<5;k++)
      for(unsigned ft=1;ft<=2;ft++)for(unsigned phase_kind=0;phase_kind<3;phase_kind++)
       for(unsigned jitter=0;jitter<=100;jitter+=100)for(unsigned sink=0;sink<=10000;sink+=10000)
        for(unsigned style=0;style<2;style++) {
            audio_iob_wire w=wire();w.first_period_us=w.second_period_us=periods[i];
            w.events=4;w.event_interval=8;w.first_max_time=w.second_max_time=4;
            w.first_sdu=w.second_sdu=w.first_pdu=w.second_pdu=32;
            unsigned count=10000u/periods[i];w.first_new_packets=w.second_new_packets=count;
            w.reference_delay_us=references[j];w.anchor_delay_us=anchors[k];w.first_flush=w.second_flush=ft;
            audio_iob_service_request r=request(&w);r.frame_us[0]=r.frame_us[1]=350;
            unsigned phase=phase_kind==0?1u:phase_kind==1?periods[i]/2u:periods[i];
            for(unsigned d=0;d<2;d++) {
                r.direction[d].first_ready_phase_us=phase;r.direction[d].source_jitter_us=jitter;
                r.direction[d].sink_delay_us=sink;r.direction[d].event_count=(uint8_t)count;
                for(unsigned n=0;n<count;n++)r.direction[d].new_event[n]=(uint8_t)(style?4u-count+n:n);
            }
            audio_iob_service_budget out;audio_iob_service_error error;
            audio_result result=audio_iob_service_measure(&r,&out,&error);
            printf("%u,%u,%u,%u,%u,%u,%u,%u,%d,%u,%u,%u",periods[i],references[j],anchors[k],ft,
                phase,jitter,sink,style,(int)result,(unsigned)error.reason,error.direction,error.sdu);
            if(result==AUDIO_OK)for(unsigned d=0;d<2;d++) {
                const audio_iob_service_direction *v=&out.direction[d];
                printf(",%" PRIu64 ",%u,%u,%u",v->max_ready_to_consume_us,v->sdus,v->fragments,v->new_pdus);
                for(unsigned n=0;n<v->sdus;n++) {
                    const audio_iob_sdu_service *f=&v->sdu[n];
                    printf(",%" PRId64 ",%" PRId64 ",%" PRId64 ",%" PRId64 ",%" PRId64 ",%" PRIu64 ",%u,%u",
                        f->ready_earliest_us,f->ready_latest_us,f->radio_end_us,f->delivery_us,
                        f->consume_us,f->ready_to_consume_bound_us,f->first_event,f->last_event);
                }
            }
            putchar('\n');
        }
}
int main(int argc,char **argv)
{
    if(argc==2 && !strcmp(argv[1],"--dump")){dump();return 0;}
    if(argc==2 && !strcmp(argv[1],"--derive")){timing_derivation();timing_failures();timing_grid();return 0;}
    timeline();completion_axis();fragments_and_parent();invalid();
    puts("Periodic service necessary conditions PASS; declared/model bounds, no native/RF/AUTO proof");return 0;
}
