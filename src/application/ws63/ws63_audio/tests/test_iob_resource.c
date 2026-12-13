/* Exact, bounded periodic-reservation model, not RF or measured WCET. */
#include "audio_iob_resource.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

/* Independent explicit instance enumeration; finite ranges here cover every
 * possible live instance in these small randomized tests. No quotient/arc
 * implementation from the function under test is reused. */
static uint64_t enumerated(const audio_iob_resource_request *r)
{
    uint64_t peak=0;
    for(int64_t t=0;t<(int64_t)r->group_us;t++) {
        uint64_t used=r->unavailable;
        for(unsigned j=0;j<r->count;j++)for(int64_t k=-32;k<=32;k++) {
            const audio_iob_lease *l=&r->lease[j];
            if(l->acquire_us+k*r->group_us<=t && t<=l->release_us+k*r->group_us)used+=l->units;
        }
        if(used>peak)peak=used;
    }
    return peak;
}
static uint32_t seed=0x38633322u;
static uint32_t random_word(void){seed=seed*1664525u+1013904223u;return seed;}
static void arcs(void)
{
    for(unsigned trial=0;trial<6000;trial++) {
        audio_iob_resource_request r={.group_us=1u+random_word()%23u,.capacity=100,.unavailable=3,
            .count=(uint8_t)(1u+random_word()%5u)};
        for(unsigned i=0;i<r.count;i++) {
            int64_t a=(int64_t)(random_word()%(4u*r.group_us))-(int64_t)(2u*r.group_us);
            r.lease[i]=(audio_iob_lease){a,a+1+(int64_t)(random_word()%(6u*r.group_us)),
                (uint16_t)(1u+random_word()%3u)};
        }
        audio_iob_resource_budget b;
        assert(audio_iob_resource_measure(&r,&b)==AUDIO_OK);
        assert(b.peak_units==enumerated(&r) && b.witness_phase_us<r.group_us);
        assert(b.fits==(b.peak_units<=100));
    }
    audio_iob_resource_request r={.group_us=10000,.capacity=2,.count=1,
        .lease={{-5750,4000,1}}};
    audio_iob_resource_budget b;
    assert(audio_iob_resource_measure(&r,&b)==AUDIO_OK && b.peak_units==1 && b.fits);
    r.lease[0].release_us=4250; /* exact boundary: no assumed release-before-submit */
    assert(audio_iob_resource_measure(&r,&b)==AUDIO_OK && b.peak_units==2);
    r.lease[0].release_us=14251;
    assert(audio_iob_resource_measure(&r,&b)==AUDIO_OK && b.peak_units==3 && !b.fits);
    r.lease[0].release_us=4000;r.count=2;r.lease[1]=(audio_iob_lease){-750,9000,1};
    assert(audio_iob_resource_measure(&r,&b)==AUDIO_OK && b.peak_units==2);
    r.lease[1].units=2;
    assert(audio_iob_resource_measure(&r,&b)==AUDIO_OK && b.peak_units==3 && !b.fits);
    r=(audio_iob_resource_request){.group_us=1,.capacity=1,.count=AUDIO_IOB_LEASES};
    for(unsigned i=0;i<r.count;i++)r.lease[i]=(audio_iob_lease){-(int64_t)UINT32_MAX,UINT32_MAX,UINT16_MAX};
    assert(audio_iob_resource_measure(&r,&b)==AUDIO_OK && !b.fits &&
        b.peak_units==(UINT64_C(2)*UINT32_MAX+1u)*UINT16_MAX*AUDIO_IOB_LEASES);
}
static void invalid(void)
{
    audio_iob_resource_request r={.group_us=10,.capacity=2,.count=1,.lease={{-2,1,1}}};
    audio_iob_resource_budget out,saved;memset(&saved,0xa5,sizeof(saved));
    for(unsigned i=0;i<9;i++) {
        audio_iob_resource_request bad=r;out=saved;
        switch(i) {
        case 0:bad.group_us=0;break;case 1:bad.count=0;break;
        case 2:bad.count=AUDIO_IOB_LEASES+1;break;case 3:bad.capacity=0;break;
        case 4:bad.unavailable=3;break;case 5:bad.lease[0].units=0;break;
        case 6:bad.lease[0].release_us=-3;break;
        case 7:bad.lease[0].acquire_us=INT64_MIN;break;
        case 8:bad.lease[0].release_us=INT64_MAX;break;
        }
        assert(audio_iob_resource_measure(&bad,&out)==AUDIO_E_ARGUMENT && !memcmp(&out,&saved,sizeof(out)));
    }
}
static void tx(void)
{
    /* Synthetic two-fragment SDU/10ms, two RF opportunities. Relative source
     * -4750, final first-direction RF end4779; second direction ends6529. */
    audio_iob_wire w={.slot=4,.group_interval=80,.event_interval=27,.events=2,
        .first_sdu=1440,.second_sdu=1440,.first_pdu=800,.second_pdu=800,
        .first_period_us=10000,.second_period_us=10000,.first_flush=1,.second_flush=1,
        .first_max_time=14,.reference_delay_us=5000};
    audio_iob_service_request r={.wire=&w,.frame_us={1404,1404}};
    audio_iob_service_budget service={0};
    for(unsigned d=0;d<2;d++) {
        service.direction[d].sdus=1;service.direction[d].fragments=2;service.direction[d].new_pdus=2;
        service.direction[d].sdu[0].ready_earliest_us=-4750;
    }
    audio_iob_tx_lease_policy p={.native_capacity=2,.public_capacity=8,.known=AUDIO_TX_LEASE_ALL};
    audio_iob_resource_request scratch;audio_iob_tx_lease_budget out,saved;
    assert(audio_iob_tx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_OK &&
        out.native.peak_units==2 && out.native.fits && out.public_tx.peak_units==1 &&
        out.submit_result==AUDIO_E_BUSY);
    /* One public copy for two fragments. One other slot has a different
     * owner. Neither that slot nor this stream's live copy costs a new credit. */
    p.submit=(audio_submit_credit){11,1,1};p.public_unavailable=1;
    assert(audio_iob_tx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_OK &&
        out.public_tx.peak_units==2 && out.submit_result==AUDIO_OK);
    saved=out;p.submit.owned=2;
    assert(audio_iob_tx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_E_DATA &&
        !memcmp(&out,&saved,sizeof(out)));
    p.submit.owned=1;p.public_unavailable=0;
    assert(audio_iob_tx_lease_measure(&r,&service,1,&p,&scratch,&out)==AUDIO_OK &&
        out.native.peak_units==4 && !out.native.fits && out.public_tx.peak_units==2 &&
        out.submit_result==AUDIO_E_RESOURCE);
    /* A delayed Host take alone can exhaust native credit; delayed public
     * completion alone exhausts a different pool without withholding credit. */
    p.take_us=5000;
    assert(audio_iob_tx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_OK && out.native.peak_units==4);
    p.take_us=0;p.callback_us=80000;
    assert(audio_iob_tx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_OK &&
        out.native.peak_units==2 && out.public_tx.peak_units==9 && !out.public_tx.fits);
    p.callback_us=0;w.first_flush=3;
    assert(audio_iob_tx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_OK && out.native.peak_units==6);
    w.first_flush=1;r.direction[0].clock_error_us=1000;
    assert(audio_iob_tx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_OK && out.native.peak_units==4);
    memset(&saved,0xa5,sizeof(saved));
    for(unsigned known=0;known<7;known++) {
        out=saved;p.known=(uint8_t)known;
        assert(audio_iob_tx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_E_BUSY &&
            !memcmp(&out,&saved,sizeof(out)));
    }
    p.known=7;p.retire_us=UINT32_MAX;out=saved;
    assert(audio_iob_tx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_E_UNSUPPORTED &&
        !memcmp(&out,&saved,sizeof(out)));
    p.retire_us=0;service.direction[0].sdus=2;
    assert(audio_iob_tx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_E_DATA);
    /* Two distinct SDUs/group, rather than two fragments of one SDU. This
     * conservative early-reservation policy peaks at FOUR even with declared
     * zero retirement/take delays; it is not a hardware minimum proof. */
    for(unsigned d=0;d<2;d++) {
        service.direction[d].sdus=2;service.direction[d].fragments=1;
        service.direction[d].sdu[0].ready_earliest_us=-10750;
        service.direction[d].sdu[1].ready_earliest_us=-5750;
        r.direction[d].clock_error_us=0;
    }
    w.first_pdu=w.second_pdu=1447;w.first_period_us=w.second_period_us=5000;
    w.reference_delay_us=6000;
    p.retire_us=p.take_us=p.callback_us=0;
    for(unsigned d=0;d<2;d++) {
        assert(audio_iob_tx_lease_measure(&r,&service,d,&p,&scratch,&out)==AUDIO_OK &&
            out.native.peak_units==4 && out.public_tx.peak_units==4 && !out.native.fits && out.public_tx.fits);
    }
}
static void rx(void)
{
    audio_iob_wire w={.slot=4,.group_interval=80,.event_interval=27,.events=2,
        .first_sdu=1440,.second_sdu=1440,.first_pdu=1447,.second_pdu=1447,
        .first_period_us=5000,.second_period_us=5000,.first_flush=1,.second_flush=1,
        .first_max_time=14,.second_max_time=13,.first_new_packets=2,.second_new_packets=2,
        .anchor_delay_us=8000,.reference_delay_us=2500,.intra_us=125,.inter_us=125};
    audio_iob_service_request r={.wire=&w,.frame_us={1404,1404}};
    for(unsigned d=0;d<2;d++)r.direction[d]=(audio_iob_service_policy){
        .first_ready_phase_us=1000,.source_jitter_us=100,.submit_bound_us=500,
        .producer_cutoff_us=-500,.host_bound_us=1000,.clock_error_us=100,
        .deadline_us=30000,.burst_sdu_limit=1,.event_count=2,.new_event={0,1}};
    audio_iob_service_budget service;
    assert(audio_iob_service_measure(&r,&service,NULL)==AUDIO_OK);
    audio_iob_rx_lease_policy p={.records_per_event=1,.native_hold_us=500,.periodic_release_us=2000,
        .public_hold_us=60000,.native_capacity=12,.periodic_capacity=12,.public_capacity=12,
        .known=AUDIO_RX_LEASE_ALL};
    audio_iob_resource_request scratch;audio_iob_rx_lease_budget out,saved;
    for(unsigned d=0;d<2;d++) {
        assert(audio_iob_rx_lease_measure(&r,&service,d,&p,&scratch,&out)==AUDIO_OK);
        assert(out.native.peak_units==1 && out.periodic.peak_units==(d?3u:4u) && out.public_rx.peak_units==13 &&
            out.native.fits && out.periodic.fits && !out.public_rx.fits);
        /* Explicit instance enumeration of independently constructed envelopes.
         * Every event may produce duplicate/retry records, irrespective of BN.
         * Periodic starts at the first opportunity for EACH batch member. */
        audio_iob_resource_request oracle={.group_us=10000,.capacity=12,.count=2};
        int64_t offset=d?1750:0;
        for(unsigned i=0;i<2;i++)oracle.lease[i]=(audio_iob_lease){
            offset+(int64_t)i*3375-100,offset+(int64_t)i*3375+1404+100+500,1};
        assert(out.native.peak_units==enumerated(&oracle));
        for(unsigned i=0;i<2;i++)oracle.lease[i]=(audio_iob_lease){offset-100,8000+(int64_t)i*5000+100+2000,1};
        assert(out.periodic.peak_units==enumerated(&oracle));
        for(unsigned i=0;i<2;i++)oracle.lease[i]=(audio_iob_lease){8000+(int64_t)i*5000-100,
            8000+(int64_t)i*5000+100+2000+60000,1};
        assert(out.public_rx.peak_units==enumerated(&oracle));
    }
    /* A slow native borrower cannot be hidden by the much larger public pool. */
    p.native_hold_us=30000;p.native_capacity=4;p.public_capacity=100;
    assert(audio_iob_rx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_OK &&
        !out.native.fits && out.periodic.fits && out.public_rx.fits);
    p.native_hold_us=500;p.native_capacity=12;p.periodic_capacity=2;
    assert(audio_iob_rx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_OK &&
        out.native.fits && !out.periodic.fits && out.public_rx.fits);
    /* Unavailable capacity is local to each layer and is counted exactly once. */
    p.periodic_capacity=12;p.native_unavailable=12;
    assert(audio_iob_rx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_OK &&
        out.native.peak_units==13 && !out.native.fits && out.periodic.peak_units==4);
    p.native_unavailable=0;p.records_per_event=3;
    assert(audio_iob_rx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_OK &&
        out.native.peak_units==3 && out.periodic.peak_units==4);
    /* FT affects standard delivery/assembly retention, not an invented native
     * RX credit hold. No payload is counted as valid by these calculations. */
    p.records_per_event=1;w.first_flush=3;
    assert(audio_iob_service_measure(&r,&service,NULL)==AUDIO_E_TIMEOUT);
    r.direction[0].deadline_us=60000;
    assert(audio_iob_service_measure(&r,&service,NULL)==AUDIO_OK);
    assert(audio_iob_rx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_OK &&
        out.native.peak_units==1 && out.periodic.peak_units==8);
    memset(&saved,0xa5,sizeof(saved));
    out=saved;r.direction[0].sink_delay_us=60000;p.public_hold_us=59999;
    assert(audio_iob_rx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_E_DATA &&
        !memcmp(&out,&saved,sizeof(out)));
    r.direction[0].sink_delay_us=0;p.public_hold_us=60000;
    for(unsigned known=0;known<AUDIO_RX_LEASE_ALL;known++) {
        p.known=(uint8_t)known;out=saved;
        assert(audio_iob_rx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_E_BUSY &&
            !memcmp(&out,&saved,sizeof(out)));
    }
    p.known=AUDIO_RX_LEASE_ALL;p.public_hold_us=UINT32_MAX;out=saved;
    assert(audio_iob_rx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_E_UNSUPPORTED &&
        !memcmp(&out,&saved,sizeof(out)));
    p.public_hold_us=60000;p.records_per_event=0;
    assert(audio_iob_rx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_E_DATA &&
        !memcmp(&out,&saved,sizeof(out)));
    p.records_per_event=1;service.direction[0].sdu[0].delivery_us=INT64_MAX;
    assert(audio_iob_rx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_E_DATA &&
        !memcmp(&out,&saved,sizeof(out)));
    p.known=32;
    assert(audio_iob_rx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_E_ARGUMENT);
    /* A third retry-capable opportunity is NOT a third new SDU. Native queue
     * demand still includes it, while periodic/public counts remain two. */
    w.first_flush=1;w.events=3;w.event_interval=26;w.first_max_time=13;
    p.known=AUDIO_RX_LEASE_ALL;p.native_hold_us=10000;
    assert(audio_iob_service_measure(&r,&service,NULL)==AUDIO_OK && service.direction[0].new_pdus==2);
    assert(audio_iob_rx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_OK && out.native.peak_units==4);
    audio_iob_resource_request point={.group_us=1,.capacity=1,.count=1,.lease={{0,0,1}}};
    audio_iob_resource_budget point_out;
    assert(audio_iob_resource_measure(&point,&point_out)==AUDIO_OK && point_out.peak_units==1 && point_out.fits);
}
static void completion_hold(void)
{
    audio_iob_wire w={.slot=4,.group_interval=80,.event_interval=26,.events=1,
        .first_sdu=1440,.second_sdu=1440,.first_pdu=1447,.second_pdu=1447,
        .first_period_us=10000,.second_period_us=10000,.first_flush=1,.second_flush=1,
        .first_max_time=13,.second_max_time=13,.first_new_packets=1,.second_new_packets=1,
        .anchor_delay_us=8000,.reference_delay_us=2500,.intra_us=125,.inter_us=125};
    audio_iob_service_request r={.wire=&w,.frame_us={1404,1404}};
    for(unsigned d=0;d<2;d++)r.direction[d]=(audio_iob_service_policy){
        .first_ready_phase_us=1000,.submit_bound_us=500,.producer_cutoff_us=-500,
        .host_bound_us=1000,.deadline_us=30000,.burst_sdu_limit=1,.event_count=1,
        .playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION,.receive_buffer_us=10000,
        .delivery_response_us=100,.consume_response_us=250,.timing_specified=AUDIO_SERVICE_RX_ALL};
    audio_iob_service_budget service;assert(audio_iob_service_measure(&r,&service,NULL)==AUDIO_OK);
    audio_iob_rx_lease_policy p={.records_per_event=1,.native_hold_us=500,.periodic_release_us=2000,
        .public_hold_us=4653,.native_capacity=12,.periodic_capacity=12,.public_capacity=12,.known=AUDIO_RX_LEASE_ALL};
    audio_iob_resource_request scratch;audio_iob_rx_lease_budget out,saved;
    memset(&out,0xa5,sizeof(out));saved=out;
    assert(audio_iob_rx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_E_DATA && !memcmp(&out,&saved,sizeof(out)));
    p.public_hold_us=4654;
    assert(audio_iob_rx_lease_measure(&r,&service,0,&p,&scratch,&out)==AUDIO_OK && p.public_hold_us<r.direction[0].receive_buffer_us);
    /* Actual public hold after r1 is reused from the SAME absolute-axis
     * service result. The receive buffer is not counted another time. */
    assert(service.direction[0].sdu[0].consume_us-service.direction[0].sdu[0].delivery_us==4654);
}
int main(void)
{
    arcs();invalid();tx();rx();completion_hold();
    puts("Cross-group TX and three-layer RX lease MODEL PASS; no arrival/retirement WCET, RF, AUTO or hardware acceptance");
    return 0;
}
