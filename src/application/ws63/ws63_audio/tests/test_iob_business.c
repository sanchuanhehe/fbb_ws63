#include "audio_iob_business.h"
#include "audio_iob_airtime.h"
#include "audio_iob_resource.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static audio_business_contract contract(void)
{
    audio_business_contract c={.schema_version=1,.revision=17,.required_bandwidth_mhz=4,
        .security_required=1,.quality_locked=1};
    c.direction[0]=(audio_business_direction){.enabled=1,.sample_rate_hz=48000,.valid_bits=24,
        .channels=2,.signed_samples=1,.little_endian=1,.period_count=2,
        .period_us={5000,10000},.preferred_period_us=5000,.deadline_us=30000,
        .playout_target_us=1000,.burst_sdu_limit=1};
    c.direction[1]=c.direction[0];return c;
}
static audio_iob_wire profile(void)
{
    return (audio_iob_wire){.slot=4,.receiver_order=1,.group_interval=80,.events=1,
        .intra_us=125,.inter_us=125,.anchor_delay_us=8000,.reference_delay_us=2500,
        .first_id=0x123456,.second_id=0x123456,.first_frame=1,.second_frame=1,
        .first_bw=2,.second_bw=2,.first_pilot=2,.second_pilot=2,
        .first_pdu=1447,.second_pdu=1447,.first_new_packets=2,.second_new_packets=2,
        .first_flush=1,.second_flush=1,.first_feedback=26,.second_feedback=7};
}
static audio_iob_business_request request(const audio_radio_query *q,const audio_iob_wire *p,
    audio_iob_psk2_mode *mode)
{
    audio_iob_business_request r={.query=q,.profile=p,.max_events=4,.extra_ticks={1,0},
        .available_new_pdus={2,2},.available_sdu_slots={2,2},
        .limits={.airtime=audio_iob_psk2_airtime,.user=mode,.mic_bytes=4,
            .max_sdu=4095,.max_pdu=2047,.buffer_bytes=2047,.frame_mask=2,
            .bandwidth_mask=4,.pilot_mask=4,.crc_mask=1},
        .parent={.group_ticks=80,.parent_ticks=80,.parent_busy_ticks=8,.advance_ticks=4,
            .phase_us=2500,.before_us=1000,.after_us=500}};
    for(unsigned d=0;d<2;d++)r.source[d]=(audio_iob_business_source){
        .ready_phase_us=1000,.jitter_us=100,.submit_us=500,.host_us=1000,
        .clock_error_us=100,.producer_cutoff_us=-500};
    return r;
}
static void rejected(const audio_iob_business_request *r,audio_result expected,audio_iob_business_stage stage)
{
    audio_iob_business_workspace workspace;
    audio_iob_business_budget out,before;memset(&out,0xa5,sizeof(out));before=out;
    audio_iob_business_error e;
    assert(audio_iob_business_measure(r,&workspace,&out,&e)==expected && e.stage==stage);
    assert(!memcmp(&out,&before,sizeof(out)));
}
static void derivation(void)
{
    audio_business_contract c=contract();audio_business_plan b;
    assert(audio_business_prepare(&c,&b,NULL)==AUDIO_OK);
    audio_radio_candidate candidate={71,3,4,0};audio_radio_snapshot snapshot={1,2,3,100,200};
    audio_radio_query q={.business=&b,.candidate=&candidate,.snapshot=&snapshot};
    audio_iob_wire p=profile();audio_iob_psk2_mode mode={1,10};
    audio_iob_business_request r=request(&q,&p,&mode);
    audio_iob_business_workspace w;audio_iob_business_budget out;audio_iob_business_error e;
    assert(audio_iob_business_measure(&r,&w,&out,&e)==AUDIO_OK && e.stage==AUDIO_BUSINESS_BUDGET_OK);
    assert(out.business_revision==17 && out.candidate_id==71 && out.candidate_version==3);
    assert(out.snapshot.resource_epoch==2 && out.wire.first_sdu==1440 && out.wire.second_sdu==1440);
    assert(out.wire.first_period_us==5000 && out.wire.events==2 && out.wire.first_new_packets==2);
    assert(out.frame_us[0]==1404 && out.frame_us[1]==1404 && out.wire.first_max_time==14 &&
        out.wire.second_max_time==13 && out.wire.event_interval==27 && out.geometry.occupied_us==6750);
    assert(out.parent.reservation_ticks==58 && out.parent.after_slack_us==250);
    assert(out.service.direction[0].sdus==2 && out.service.direction[0].batch_payload_bytes==2880 &&
        out.service.direction[0].max_ready_to_consume_us==15700 && out.service.direction[1].new_pdus==2);
    assert(w.service.direction[0].new_event[0]==0 && w.service.direction[0].new_event[1]==1);
    /* Tight native storage is1440+MIC, not the1451B PHY model extent.
     * All airtime, events, service and parent budgets stay unchanged. */
    r.limits.buffer_layout=AUDIO_IOB_BUFFER_SINGLE_SDU;r.limits.buffer_bytes=1444;
    assert(audio_iob_business_measure(&r,&w,&out,&e)==AUDIO_OK && out.frame_us[0]==1404 &&
        out.wire.first_max_time==14 && out.wire.second_max_time==13);
    r.limits.buffer_bytes=1443;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_CAPACITY);
    r.limits.buffer_bytes=1444;r.limits.buffer_layout=2;
    rejected(&r,AUDIO_E_ARGUMENT,AUDIO_BUSINESS_BUDGET_PROFILE);
    r=request(&q,&p,&mode);
    /* Business demand changes the result without a named PCM preset. Cached
     * derived demand and stale template SDU/slot values are not authoritative. */
    b.direction[0].period[0].sdu_bytes=7;p.first_sdu=77;p.first_period_us=1;
    p.first_max_time=p.second_max_time=511;p.event_interval=65535;
    assert(audio_iob_business_measure(&r,&w,&out,NULL)==AUDIO_OK && out.wire.first_sdu==1440 &&
        out.wire.first_max_time==14 && out.wire.event_interval==27);
    /* Asymmetric logical source. Conservative maximum PDU airtime is retained;
     * no linear shrink based on actual smaller SDU or bare rate. */
    b.normalized.direction[1]=(audio_business_direction){.enabled=1,.sample_rate_hz=16000,.valid_bits=16,
        .channels=1,.signed_samples=1,.little_endian=1,.period_count=1,.period_us={10000},
        .preferred_period_us=10000,.deadline_us=30000,.playout_target_us=1000,.burst_sdu_limit=1};
    assert(audio_iob_business_measure(&r,&w,&out,NULL)==AUDIO_OK && out.wire.second_sdu==320 &&
        out.wire.second_period_us==10000 && out.wire.second_new_packets==1 && out.wire.events==2 &&
        out.frame_us[1]==1404 && out.service.direction[1].sdus==1);
    r.first_direction=1;
    assert(audio_iob_business_measure(&r,&w,&out,NULL)==AUDIO_OK && out.wire.first_sdu==320 &&
        out.wire.first_new_packets==1 && out.wire.second_sdu==1440 && out.wire.second_new_packets==2);
    /* Real standard fragmentation demand: one10ms/2880B SDU needs2 PDUs.
     * This is explicitly model-only; native does not admit this configuration. */
    b.normalized=c;q.period_index[0]=q.period_index[1]=1;r.first_direction=0;
    assert(audio_iob_business_measure(&r,&w,&out,NULL)==AUDIO_OK && out.wire.first_sdu==2880 &&
        out.service.direction[0].sdus==1 && out.service.direction[0].fragments==2 && out.wire.events==2);
    r.limits.buffer_layout=AUDIO_IOB_BUFFER_SINGLE_SDU;
    rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_STORAGE);
}
static void completion_origin(void)
{
    audio_business_contract c=contract();c.schema_version=AUDIO_BUSINESS_RECEIVE_VERSION;
    for(unsigned d=0;d<2;d++){c.direction[d].playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;c.direction[d].playout_target_us=10000;}
    audio_business_plan b;assert(audio_business_prepare(&c,&b,NULL)==AUDIO_OK);
    audio_radio_candidate candidate={71,3,4,0};audio_radio_snapshot snapshot={1,2,3,100,200};
    audio_radio_query q={.business=&b,.candidate=&candidate,.snapshot=&snapshot};
    audio_iob_wire p=profile();audio_iob_psk2_mode mode={1,10};audio_iob_business_request r=request(&q,&p,&mode);
    rejected(&r,AUDIO_E_BUSY,AUDIO_BUSINESS_BUDGET_SERVICE);
    for(unsigned d=0;d<2;d++){r.source[d].timing_specified=AUDIO_SERVICE_RX_ALL;r.source[d].delivery_response_us=100;r.source[d].consume_response_us=250;}
    audio_iob_business_workspace work;audio_iob_business_budget out;
    assert(audio_iob_business_measure(&r,&work,&out,NULL)==AUDIO_OK);
    assert(work.service.direction[0].sink_delay_us==0 && work.service.direction[0].receive_buffer_us==10000 &&
        out.service.direction[0].max_ready_to_consume_us==19354 && out.service.direction[1].max_ready_to_consume_us==21104);
    /* Changing radio/logical direction mapping changes the policy owner, not
     * the shared clock origin or duplicated receive cache. */
    r.source[0].consume_response_us=500;r.first_direction=1;
    assert(audio_iob_business_measure(&r,&work,&out,NULL)==AUDIO_OK && work.service.direction[1].consume_response_us==500 &&
        work.service.direction[0].consume_response_us==250 && out.service.direction[1].max_ready_to_consume_us==21354);
}
static void failures(void)
{
    audio_business_contract c=contract();audio_business_plan b;
    assert(audio_business_prepare(&c,&b,NULL)==AUDIO_OK);
    audio_radio_candidate candidate={71,3,4,0};audio_radio_snapshot snapshot={1,2,3,100,200};
    audio_radio_query q={.business=&b,.candidate=&candidate,.snapshot=&snapshot};
    audio_iob_wire p=profile();audio_iob_psk2_mode mode={1,10};audio_iob_business_request r=request(&q,&p,&mode);
    p.first_new_packets=1;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_CAPACITY);p=profile();
    r.max_events=1;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_CAPACITY);r=request(&q,&p,&mode);
    r.limits.buffer_bytes=1450;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_CAPACITY);r=request(&q,&p,&mode);
    r.limits.mic_bytes=0;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_PROFILE);r=request(&q,&p,&mode);
    r.available_new_pdus[1]=1;rejected(&r,AUDIO_E_RESOURCE,AUDIO_BUSINESS_BUDGET_RESOURCES);r=request(&q,&p,&mode);
    r.available_sdu_slots[0]=0;rejected(&r,AUDIO_E_RESOURCE,AUDIO_BUSINESS_BUDGET_RESOURCES);r=request(&q,&p,&mode);
    mode.standard_mcs=16;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_AIRTIME);mode.standard_mcs=10;
    r.extra_ticks[0]=600;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_SLOTS);r=request(&q,&p,&mode);
    r.extra_ticks[0]=4;rejected(&r,AUDIO_E_RESOURCE,AUDIO_BUSINESS_BUDGET_PARENT);r=request(&q,&p,&mode);
    r.parent.group_ticks=40;rejected(&r,AUDIO_E_DATA,AUDIO_BUSINESS_BUDGET_PARENT);r=request(&q,&p,&mode);
    p.group_interval=r.parent.group_ticks=40;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_PARENT);p=profile();r=request(&q,&p,&mode);
    p.anchor_delay_us=0;rejected(&r,AUDIO_E_TIMEOUT,AUDIO_BUSINESS_BUDGET_SERVICE);p=profile();
    p.reference_delay_us=0;rejected(&r,AUDIO_E_TIMEOUT,AUDIO_BUSINESS_BUDGET_SERVICE);p=profile();
    b.normalized.direction[1].deadline_us=15699;rejected(&r,AUDIO_E_TIMEOUT,AUDIO_BUSINESS_BUDGET_SERVICE);b.normalized=c;
    b.normalized.direction[1].burst_sdu_limit=2;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_SERVICE);b.normalized=c;
    q.period_index[0]=4;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_QUERY);q.period_index[0]=0;
    candidate.bandwidth_mhz=2;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_PROFILE);candidate.bandwidth_mhz=4;
    p.first_frame=1000;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_PROFILE);p=profile();
    r.query=NULL;rejected(&r,AUDIO_E_ARGUMENT,AUDIO_BUSINESS_BUDGET_QUERY);
}
static void dump(void)
{
    const unsigned periods[]={2500,5000,10000},groups[]={40,80,160},phases[]={2250,2500,3000};
    for(unsigned pi=0;pi<3;pi++)for(unsigned gi=0;gi<3;gi++)for(unsigned ch=1;ch<=2;ch++)
      for(unsigned extra=0;extra<=4;extra++)for(unsigned phase=0;phase<3;phase++)
       for(unsigned reference=0;reference<=2500;reference+=2500)for(unsigned anchor=0;anchor<=8000;anchor+=8000) {
        audio_business_contract c=contract();
        for(unsigned d=0;d<2;d++) {
            c.direction[d].channels=(uint8_t)ch;c.direction[d].period_count=1;
            c.direction[d].period_us[0]=c.direction[d].preferred_period_us=periods[pi];
        }
        audio_business_plan b;assert(audio_business_prepare(&c,&b,NULL)==AUDIO_OK);
        audio_radio_candidate candidate={71,3,4,0};audio_radio_snapshot snapshot={1,2,3,100,200};
        audio_radio_query q={.business=&b,.candidate=&candidate,.snapshot=&snapshot};
        audio_iob_wire p=profile();p.group_interval=groups[gi];p.reference_delay_us=reference;p.anchor_delay_us=anchor;
        audio_iob_psk2_mode mode={1,10};audio_iob_business_request r=request(&q,&p,&mode);
        r.parent.group_ticks=(uint16_t)groups[gi];r.parent.phase_us=phases[phase];r.extra_ticks[0]=(uint16_t)extra;
        audio_iob_business_workspace w;audio_iob_business_budget out;audio_iob_business_error e;
        audio_result result=audio_iob_business_measure(&r,&w,&out,&e);
        printf("%u,%u,%u,%u,%u,%u,%u,%d,%u,%u,%u,%u",periods[pi],groups[gi],ch,extra,
            phases[phase],reference,anchor,(int)result,(unsigned)e.stage,e.direction,(unsigned)e.service.reason,e.service.sdu);
        if(result==AUDIO_OK) {
            printf(",%u,%u,%u,%u,%u,%u,%u,%u,%u,%u",out.wire.first_sdu,out.wire.first_period_us,
                out.wire.first_max_time,out.wire.second_max_time,out.wire.event_interval,out.wire.events,
                out.wire.first_new_packets,out.geometry.occupied_us,out.parent.reservation_ticks,out.parent.after_slack_us);
            for(unsigned d=0;d<2;d++)printf(",%llu,%u,%u,%u",(unsigned long long)out.service.direction[d].max_ready_to_consume_us,
                out.service.direction[d].sdus,out.service.direction[d].fragments,out.service.direction[d].batch_payload_bytes);
        }
        putchar('\n');
    }
}
static void framed_layout(void)
{
    audio_business_contract c=contract();audio_business_plan b;
    assert(audio_business_prepare(&c,&b,NULL)==AUDIO_OK);
    audio_radio_candidate candidate={71,3,4,0};audio_radio_snapshot snapshot={1,2,3,100,200};
    audio_radio_query q={.business=&b,.candidate=&candidate,.snapshot=&snapshot};
    audio_iob_wire p=profile();audio_iob_psk2_mode mode={1,10};
    audio_iob_business_request r=request(&q,&p,&mode);
    const audio_iob_periodic_layout layout={1,1,1,4};r.layout[0]=r.layout[1]=&layout;
    audio_iob_business_workspace w;audio_iob_business_budget out;
    assert(audio_iob_business_measure(&r,&w,&out,NULL)==AUDIO_OK && out.frame_us[0]==1404 &&
        out.frame_us[1]==1404 && w.data_geometry[0].max_fragment_data_bytes==1440 &&
        out.service.direction[0].fragments==1 && out.service.direction[0].new_pdus==2 &&
        w.service.geometry[0]==&w.data_geometry[0] && w.service.geometry[1]==&w.data_geometry[1]);
    /* One byte below the full MAC limit crosses the DATA fragmentation
     * boundary although ceil(SDU/wire_PDU) remains1. Reject BEFORE slots. */
    p.first_pdu=1446;
    rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_CAPACITY);p.first_pdu=1447;
    r.limits.buffer_layout=AUDIO_IOB_BUFFER_SINGLE_SDU;
    rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_STORAGE);
    r.limits.buffer_layout=AUDIO_IOB_BUFFER_COMPLETE_PDU;
    audio_iob_periodic_layout bad=layout;bad.mic_bytes=0;r.layout[0]=r.layout[1]=&bad;
    rejected(&r,AUDIO_E_SECURITY,AUDIO_BUSINESS_BUDGET_STORAGE);
    bad=layout;bad.version=2;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_STORAGE);
    r.layout[0]=&layout;r.layout[1]=NULL;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_PROFILE);
    r.layout[1]=&bad;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_PROFILE);
    r.layout[0]=r.layout[1]=&layout;
    for(unsigned d=0;d<2;d++)c.direction[d]=(audio_business_direction){.enabled=1,
        .sample_rate_hz=16000,.valid_bits=16,.channels=1,.signed_samples=1,.little_endian=1,
        .period_count=1,.period_us={10000},.preferred_period_us=10000,.deadline_us=30000,
        .playout_target_us=1000,.burst_sdu_limit=1};
    assert(audio_business_prepare(&c,&b,NULL)==AUDIO_OK);p.first_pdu=167;p.second_pdu=180;
    assert(audio_iob_business_measure(&r,&w,&out,NULL)==AUDIO_OK && out.wire.first_sdu==320 &&
        w.data_geometry[0].max_fragment_data_bytes==160 && w.data_geometry[1].max_fragment_data_bytes==173 &&
        out.service.direction[0].fragments==2 && out.service.direction[1].fragments==2);
    p.first_pdu=p.second_pdu=326;
    assert(audio_iob_business_measure(&r,&w,&out,NULL)==AUDIO_OK && out.service.direction[0].fragments==2);
    audio_iob_resource_request scratch;audio_iob_tx_lease_budget tx;audio_iob_rx_lease_budget rx;
    const audio_iob_tx_lease_policy tp={.retire_us=100,.take_us=100,.callback_us=100,
        .native_capacity=8,.public_capacity=8,.known=AUDIO_TX_LEASE_ALL};
    const audio_iob_rx_lease_policy rp={.records_per_event=1,.native_hold_us=100,
        .periodic_release_us=100,.public_hold_us=5000,.native_capacity=8,.periodic_capacity=12,
        .public_capacity=12,.known=AUDIO_RX_LEASE_ALL};
    assert(audio_iob_tx_lease_measure(&w.service,&out.service,0,&tp,&scratch,&tx)==AUDIO_OK && tx.native.peak_units>=2);
    assert(audio_iob_rx_lease_measure(&w.service,&out.service,1,&rp,&scratch,&rx)==AUDIO_OK);
    /* Removing the explicit DATA geometry is a mismatched service identity,
     * not permission to silently reinterpret PDU326 as a DATA quota. */
    w.service.geometry[0]=NULL;
    assert(audio_iob_tx_lease_measure(&w.service,&out.service,0,&tp,&scratch,&tx)==AUDIO_E_DATA);
    w.service.geometry[0]=&w.data_geometry[0];w.service.geometry[1]=NULL;
    assert(audio_iob_rx_lease_measure(&w.service,&out.service,1,&rp,&scratch,&rx)==AUDIO_E_DATA);
    /* Reusing an owner workspace in legacy mode must not retain pointers to
     * previous framed geometry. Existing baseline policy stays unchanged. */
    r.layout[0]=r.layout[1]=NULL;
    assert(audio_iob_business_measure(&r,&w,&out,NULL)==AUDIO_OK && !w.service.geometry[0] && !w.service.geometry[1]);
    puts("Declared complete-PDU layout -> DATA geometry -> airtime/slots/service: MODEL only, no native capability");
}
static void stereo_tx_bounds(const audio_iob_business_workspace *w,const audio_iob_business_budget *out)
{
    /* WS63 also charges a public submit credit on each owned PCM copy.
     * test_source_credit checks the actual platform limit before dispatch. */
    const uint16_t submit_credits=2;
    audio_iob_tx_lease_policy tx={.native_capacity=2,.public_capacity=AUDIO_TX_SLOTS,
        .submit={.generation=1,.capacity=submit_credits}};
    audio_iob_resource_request scratch;audio_iob_tx_lease_budget peak;
    assert(audio_iob_tx_lease_measure(&w->service,&out->service,1,&tx,&scratch,&peak)==AUDIO_E_BUSY);
    tx.known=AUDIO_TX_LEASE_ALL; /* Hypothetical zero retirement delays. */
    for(unsigned d=0;d<2;d++) {
        assert(audio_iob_tx_lease_measure(&w->service,&out->service,d,&tx,&scratch,&peak)==AUDIO_OK);
        assert(peak.native.peak_units==4 && !peak.native.fits);
        assert(peak.public_tx.capacity==8 && peak.public_tx.peak_units==4 && peak.public_tx.fits);
        assert(peak.submit_result==AUDIO_E_RESOURCE);
        /* The last pass holds one public slot per SDU. Check a separate
         * submit-credit pool, even granting each SDU its latest ready time. */
        assert(scratch.capacity==AUDIO_TX_SLOTS && scratch.count==2);
        audio_iob_resource_request submit=scratch;
        submit.capacity=submit_credits;
        for(unsigned i=0;i<submit.count;i++) {
            assert(submit.lease[i].units==1);
            submit.lease[i].acquire_us=out->service.direction[d].sdu[i].ready_latest_us-
                w->service.direction[d].clock_error_us;
        }
        audio_iob_resource_budget late;
        assert(audio_iob_resource_measure(&submit,&late)==AUDIO_OK && late.peak_units==3 && !late.fits);
    }
    /* Delay both T native reservations only. The same retirement and take
     * apply to the original public submissions. Equal endpoints overlap. */
    const unsigned preparation_us=1000;
    const audio_iob_service_policy *t=&w->service.direction[1];
    const audio_iob_sdu_service *last=&out->service.direction[1].sdu[1];
    assert(out->wire.second_flush==1 && last->last_event==1 && last->radio_end_us==6529);
    audio_iob_resource_request pair={.group_us=(uint32_t)w->slots.group_ticks*125u,.capacity=tx.native_capacity,.count=1,
        .lease={{.acquire_us=(int64_t)t->producer_cutoff_us-preparation_us-t->clock_error_us,.units=2}}};
    for(unsigned total=1970;total<=1971;total++) {
        tx.take_us=total-preparation_us;
        assert(audio_iob_tx_lease_measure(&w->service,&out->service,1,&tx,&scratch,&peak)==AUDIO_OK);
        assert(peak.public_tx.fits && scratch.count==2 && scratch.lease[0].release_us==scratch.lease[1].release_us);
        pair.lease[0].release_us=scratch.lease[0].release_us;
        audio_iob_resource_budget bound;
        assert(audio_iob_resource_measure(&pair,&bound)==AUDIO_OK);
        assert(bound.peak_units==(total==1970?2u:4u) && bound.fits==(total==1970));
        /* Native success at 1970 us leaves the public pressure unchanged. */
        scratch.capacity=submit_credits;
        assert(audio_iob_resource_measure(&scratch,&bound)==AUDIO_OK && bound.peak_units==4 && !bound.fits);
    }
}
/* Encrypted stereo at 5ms with T advance and a 30ms ready-to-consume
 * deadline. The 10ms cache starts at completion. Ready spans 250..5000us.
 * These are model inputs only. */
static void stereo_periodic_bounds(void)
{
    audio_business_contract c=contract();audio_business_plan b;
    c.schema_version=AUDIO_BUSINESS_RECEIVE_VERSION;
    for(unsigned d=0;d<2;d++) {
        c.direction[d].playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;
        c.direction[d].playout_target_us=10000;
    }
    assert(audio_business_prepare(&c,&b,NULL)==AUDIO_OK && b.duplex_payload_bits_per_second==4608000);
    audio_radio_candidate candidate={71,3,4,0};audio_radio_snapshot snapshot={1,2,3,100,200};
    audio_radio_query q={.business=&b,.candidate=&candidate,.snapshot=&snapshot};
    audio_iob_wire p=profile();audio_iob_psk2_mode mode={1,10};
    audio_iob_business_request r=request(&q,&p,&mode);
    const audio_iob_periodic_layout layout={1,1,1,4};
    const audio_iob_timing_limits timing={.version=1,.quantum_us=125,.anchor_max_us=20000,.reference_max_us=20000};
    r.timing_limits=&timing;r.first_direction=1;
    r.limits.parent_reserved_us=1000;r.limits.guard_us=1500;
    r.limits.max_sdu=1440;r.limits.max_pdu=1447;r.limits.buffer_layout=AUDIO_IOB_BUFFER_COMPLETE_PDU;
    for(unsigned d=0;d<2;d++) {
        r.layout[d]=&layout;
        r.source[d]=(audio_iob_business_source){.ready_phase_us=2625,.jitter_us=2375,.submit_us=500,
            .producer_cutoff_us=-1000,.host_us=2000,.clock_error_us=250,.delivery_response_us=2000,
            .consume_response_us=1000,.timing_specified=AUDIO_SERVICE_RX_ALL};
    }
    /* 1440 DATA + 3 BODY header + 4 linked/index + 4 MIC. A one-byte
     * shortage and an extra complete exchange fail at different stages. */
    r.limits.buffer_bytes=1444;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_CAPACITY);
    r.limits.buffer_bytes=1450;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_CAPACITY);
    r.limits.buffer_bytes=1451;
    /* Standard MCS9 is an offline comparator only. Two slower exchanges
     * fit the group alone but leave too little room for parent and guards. */
    mode.standard_mcs=9;rejected(&r,AUDIO_E_RESOURCE,AUDIO_BUSINESS_BUDGET_SLOTS);
    mode.standard_mcs=10;p.events=3;rejected(&r,AUDIO_E_DATA,AUDIO_BUSINESS_BUDGET_SLOTS);
    p.events=1; /* Minimum only. Both exchanges must carry new data. */
    audio_iob_business_workspace w;audio_iob_business_budget out;audio_iob_business_error e;
    assert(audio_iob_business_measure(&r,&w,&out,&e)==AUDIO_OK);
    assert(out.wire.anchor_delay_us==5500 && out.wire.reference_delay_us==6500 &&
        out.wire.first_max_time==14 && out.wire.second_max_time==13 && out.wire.events==2 &&
        out.wire.first_new_packets==2 && out.wire.second_new_packets==2 &&
        out.frame_us[0]==1404 && out.frame_us[1]==1404 && out.geometry.reserved_us==9250 &&
        out.parent.before_slack_us==0 && out.parent.after_slack_us==250);
    assert(out.service.direction[0].max_ready_to_consume_us==25904 &&
        out.service.direction[1].max_ready_to_consume_us==27654);
    stereo_tx_bounds(&w,&out);
    /* With FT2 the extra delivery delay alone consumes the playout window. */
    p.first_flush=p.second_flush=2;
    assert(audio_iob_business_measure(&r,&w,&out,&e)==AUDIO_E_TIMEOUT &&
        e.stage==AUDIO_BUSINESS_BUDGET_SERVICE && e.service.reason==AUDIO_SERVICE_PLAYOUT);
    p.first_flush=p.second_flush=1;
    /* Recheck fixed fields without allowing the initial solver to repair
     * them. The late edge is strict for playout and inclusive for consume. */
    r.timing_limits=NULL;
    static const struct {
        unsigned anchor,reference;audio_iob_service_reason reason;unsigned direction,sdu;
    } edge[]={
        {5375,6500,AUDIO_SERVICE_DELIVERY,1,0},
        {5500,6375,AUDIO_SERVICE_SOURCE_SETUP,0,1},
        {6125,6500,AUDIO_SERVICE_PLAYOUT,0,0},
        {5500,8847,AUDIO_SERVICE_DEADLINE,1,0}
    };
    for(unsigned i=0;i<sizeof(edge)/sizeof(edge[0]);i++) {
        p.anchor_delay_us=edge[i].anchor;p.reference_delay_us=edge[i].reference;
        assert(audio_iob_business_measure(&r,&w,&out,&e)==AUDIO_E_TIMEOUT);
        assert(e.stage==AUDIO_BUSINESS_BUDGET_SERVICE && e.service.reason==edge[i].reason &&
            e.service.direction==edge[i].direction && e.service.sdu==edge[i].sdu);
    }
    /* Fixed encoded delays can use 1us steps outside the initial 125us grid. */
    p.anchor_delay_us=6124;p.reference_delay_us=8846;
    assert(audio_iob_business_measure(&r,&w,&out,NULL)==AUDIO_OK &&
        out.service.direction[1].max_ready_to_consume_us==30000);
}
static void derived_timing(void)
{
    audio_business_contract c=contract();audio_business_plan b;
    assert(audio_business_prepare(&c,&b,NULL)==AUDIO_OK);
    audio_radio_candidate candidate={71,3,4,0};audio_radio_snapshot snapshot={1,2,3,100,200};
    audio_radio_query q={.business=&b,.candidate=&candidate,.snapshot=&snapshot};
    audio_iob_wire p=profile(),before=p;audio_iob_psk2_mode mode={1,10};
    audio_iob_business_request r=request(&q,&p,&mode);audio_iob_business_workspace w;
    audio_iob_business_budget out;audio_iob_business_error e;
    audio_iob_timing_limits timing={.version=1,.quantum_us=125,.anchor_max_us=20000,.reference_max_us=20000};
    r.timing_limits=&timing;
    assert(audio_iob_business_measure(&r,&w,&out,&e)==AUDIO_OK && e.stage==AUDIO_BUSINESS_BUDGET_OK);
    assert(out.wire.anchor_delay_us==4375 && out.wire.reference_delay_us==2125 &&
        w.service.wire==&w.wire && out.service.direction[0].delivery_offset_us==4375 &&
        out.frame_us[0]==1404 && out.geometry.occupied_us==6750 && !memcmp(&p,&before,sizeof(p)));
    /* Local RX is logical direction 1. In radio order the second frame
     * ends at 1750+1404. Host and clock add 1100 to the completion bound. */
    r.timing_limits=NULL;p.anchor_delay_us=4254;r.source[1].complete_before_delivery=1;
    rejected(&r,AUDIO_E_TIMEOUT,AUDIO_BUSINESS_BUDGET_SERVICE);
    assert(audio_iob_business_measure(&r,&w,&out,&e)==AUDIO_E_TIMEOUT &&
        e.service.reason==AUDIO_SERVICE_DELIVERY && e.service.direction==1 && e.service.sdu==0);
    r.first_direction=1;
    assert(audio_iob_business_measure(&r,&w,&out,&e)==AUDIO_OK &&
        w.service.direction[0].complete_before_delivery && !w.service.direction[1].complete_before_delivery);
    r.source[0].complete_before_delivery=1;
    rejected(&r,AUDIO_E_TIMEOUT,AUDIO_BUSINESS_BUDGET_SERVICE);
    p=before;r=request(&q,&p,&mode);r.timing_limits=&timing;
    /* Explicit standard layout must use the same SDU/complete-PDU geometry,
     * full PHY and derived timing. No magic head-length increment is added. */
    const audio_iob_periodic_layout layout={1,1,1,4};r.layout[0]=r.layout[1]=&layout;
    assert(audio_iob_business_measure(&r,&w,&out,NULL)==AUDIO_OK && out.wire.anchor_delay_us==4375 &&
        out.wire.reference_delay_us==2125 && w.service.geometry[0]==&w.data_geometry[0]);
    /* A zero template is now a candidate input, never a stale fallback on a
     * failed range/deadline/unknown-time decision. */
    p.anchor_delay_us=p.reference_delay_us=0;
    assert(audio_iob_business_measure(&r,&w,&out,NULL)==AUDIO_OK && out.wire.anchor_delay_us==4375);
    timing.anchor_max_us=4374;rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_SERVICE);
    timing.anchor_max_us=20000;timing.reference_max_us=2124;
    rejected(&r,AUDIO_E_UNSUPPORTED,AUDIO_BUSINESS_BUDGET_SERVICE);timing.reference_max_us=20000;
    c.schema_version=AUDIO_BUSINESS_RECEIVE_VERSION;
    for(unsigned d=0;d<2;d++){c.direction[d].playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;c.direction[d].playout_target_us=10000;}
    assert(audio_business_prepare(&c,&b,NULL)==AUDIO_OK);
    rejected(&r,AUDIO_E_BUSY,AUDIO_BUSINESS_BUDGET_SERVICE);
    for(unsigned d=0;d<2;d++){r.source[d].timing_specified=AUDIO_SERVICE_RX_ALL;
        r.source[d].delivery_response_us=100;r.source[d].consume_response_us=250;}
    assert(audio_iob_business_measure(&r,&w,&out,NULL)==AUDIO_OK &&
        out.service.direction[0].max_ready_to_consume_us==18979 && out.service.direction[1].max_ready_to_consume_us==20729);
    r.first_direction=1;r.source[0].ready_phase_us=1500;
    assert(audio_iob_business_measure(&r,&w,&out,NULL)==AUDIO_OK && out.wire.reference_delay_us==2625 &&
        w.service.direction[1].first_ready_phase_us==1500 && w.service.direction[0].first_ready_phase_us==1000);
    /* Default contract is deliberately unchanged: callers reviewing an already
     * installed wire cannot silently retime it through this opt-in API. */
    r.timing_limits=NULL;p=profile();r=request(&q,&p,&mode);
    for(unsigned d=0;d<2;d++)r.source[d].timing_specified=AUDIO_SERVICE_RX_ALL;
    assert(audio_iob_business_measure(&r,&w,&out,NULL)==AUDIO_OK && out.wire.anchor_delay_us==8000 && out.wire.reference_delay_us==2500);
    puts("Business candidate derives A/R through existing full service budget; no negotiation/native execution proof");
}
int main(int argc,char **argv)
{
    if(argc==2 && !strcmp(argv[1],"--dump")){dump();return 0;}
    if(argc==2 && !strcmp(argv[1],"--framed")){framed_layout();return 0;}
    if(argc==2 && !strcmp(argv[1],"--timing")){stereo_periodic_bounds();derived_timing();return 0;}
    derivation();completion_origin();failures();puts("Business-driven complete-frame/slot/parent/per-SDU MODEL budget PASS; no native/AUTO execution proof");return 0;
}
