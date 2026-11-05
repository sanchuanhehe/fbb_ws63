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
        case 6:bad.lease[0].release_us=-2;break;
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
        out.native.peak_units==2 && out.native.fits && out.public_tx.peak_units==1);
    assert(audio_iob_tx_lease_measure(&r,&service,1,&p,&scratch,&out)==AUDIO_OK &&
        out.native.peak_units==4 && !out.native.fits && out.public_tx.peak_units==2);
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
int main(void)
{
    arcs();invalid();tx();
    puts("Cross-group periodic pool and TX lease MODEL PASS; no retirement WCET, RF, AUTO or hardware acceptance");
    return 0;
}
