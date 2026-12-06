/* Geometry only. No service/latency/security/Controller support attestation. */
#include "audio_iob_airtime.h"
#include "audio_iob_budget.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static audio_iob_slot_request request(void)
{
    return (audio_iob_slot_request){.group_ticks=80,.events=1,
        .direction={{.frame_us=1404,.gap_us=125,.required_new=1,.new_cap=1},
                    {.frame_us=1404,.gap_us=125,.required_new=1,.new_cap=1}}};
}
static void reject(audio_iob_slot_request *r,audio_result expected)
{
    audio_iob_slot_budget b,canary;memset(&canary,0x5a,sizeof(canary));b=canary;
    assert(audio_iob_slots_measure(r,&b)==expected && !memcmp(&b,&canary,sizeof(b)));
}
static void offsets_and_opportunities(void)
{
    struct vector {unsigned a,b,ga,gb,ta,tb;} v[]={
        {2722,2722,125,125,23,23},{2754,2754,125,125,24,24},
        {5282,5282,125,125,44,44},{350,350,125,125,4,4},
        {1404,1404,125,125,13,13},{1000,1700,150,200,10,16},
        {125,126,0,124,1,2},{124,125,1,1,1,2}};
    for(unsigned i=0;i<sizeof(v)/sizeof(v[0]);i++) {
        audio_iob_slot_request r=request();r.group_ticks=160;
        r.direction[0].frame_us=v[i].a;r.direction[1].frame_us=v[i].b;
        r.direction[0].gap_us=v[i].ga;r.direction[1].gap_us=v[i].gb;
        audio_iob_slot_budget b;assert(audio_iob_slots_measure(&r,&b)==AUDIO_OK);
        assert(b.phy_ticks[0]==v[i].ta && b.phy_ticks[1]==v[i].tb);
        assert(b.offset_ticks[0]==v[i].ta && b.offset_ticks[1]==v[i].tb);
        assert(b.event_ticks==v[i].ta+v[i].tb && b.occupied_us==(v[i].ta+v[i].tb)*125u);
        r.direction[0].extra_ticks=4;
        assert(audio_iob_slots_measure(&r,&b)==AUDIO_OK && b.phy_ticks[0]==v[i].ta &&
            b.offset_ticks[0]==v[i].ta+4u && b.event_ticks==v[i].ta+v[i].tb+4u);
    }
    audio_iob_slot_request r=request();audio_iob_slot_budget b;
    /* Same span, distinct direction offsets. Neither gets SERVICE proof. */
    r.direction[0].extra_ticks=4;
    assert(audio_iob_slots_measure(&r,&b)==AUDIO_OK && b.offset_ticks[0]==17 && b.offset_ticks[1]==13);
    r.direction[0].extra_ticks=0;r.direction[1].extra_ticks=4;
    assert(audio_iob_slots_measure(&r,&b)==AUDIO_OK && b.offset_ticks[0]==13 && b.offset_ticks[1]==17 &&
        b.occupied_us==3750);
    r=request();r.events=2;r.direction[0].required_new=r.direction[1].required_new=2;
    reject(&r,AUDIO_E_UNSUPPORTED); /* NSE does not manufacture new-PDU credit. */
    r.direction[0].new_cap=r.direction[1].new_cap=2;
    assert(audio_iob_slots_measure(&r,&b)==AUDIO_OK && b.occupied_us==6500);
    r.event_ticks=40;
    assert(audio_iob_slots_measure(&r,&b)==AUDIO_OK && b.occupied_us==8250);
    r.event_ticks=25;reject(&r,AUDIO_E_DATA);
    r=request();r.direction[0].offset_ticks=17;r.direction[1].offset_ticks=13;r.event_ticks=30;
    assert(audio_iob_slots_measure(&r,&b)==AUDIO_OK && b.occupied_us==3750 && b.phy_ticks[0]==13);
    r.direction[0].offset_ticks=12;reject(&r,AUDIO_E_UNSUPPORTED);
    r=request();r.direction[0].required_new=0; /* Feedback-only modeled direction still takes time. */
    assert(audio_iob_slots_measure(&r,&b)==AUDIO_OK && b.exchange_ticks==26);
    r.direction[0].frame_us=0;reject(&r,AUDIO_E_DATA);
    r=request();r.direction[0].frame_us=UINT32_MAX;reject(&r,AUDIO_E_UNSUPPORTED);
    r=request();r.direction[0].extra_ticks=UINT16_MAX;reject(&r,AUDIO_E_UNSUPPORTED);
    r=request();r.parent_reserved_us=UINT32_MAX;r.guard_us=UINT32_MAX;reject(&r,AUDIO_E_RESOURCE);
    r=request();r.parent_reserved_us=6250;r.guard_us=500;
    assert(audio_iob_slots_measure(&r,&b)==AUDIO_OK && b.reserved_us==10000);
    ++r.guard_us;reject(&r,AUDIO_E_RESOURCE);
    r=request();r.events=4;reject(&r,AUDIO_E_DATA);
    r=request();r.direction[1].new_cap=16;reject(&r,AUDIO_E_DATA);
    r=request();r.group_ticks=65535;r.direction[0].frame_us=63750;
    assert(audio_iob_slots_measure(&r,&b)==AUDIO_OK && b.offset_ticks[0]==511);
    ++r.direction[0].frame_us;reject(&r,AUDIO_E_UNSUPPORTED);
    r=request();r.direction[0].gap_us=65536;reject(&r,AUDIO_E_DATA);
    r=request();r.group_ticks=0;reject(&r,AUDIO_E_DATA);
    r=request();r.events=0;reject(&r,AUDIO_E_DATA);
    assert(audio_iob_slots_measure(NULL,&b)==AUDIO_E_ARGUMENT);
    assert(audio_iob_slots_measure(&r,NULL)==AUDIO_E_ARGUMENT);
}
static void rounding_boundaries(void)
{
    /* Independent inequalities prove minimality, exact gap inclusion and slot
     * alignment over every sub-slot residue, not just hand-picked rows. */
    for(unsigned frame=1;frame<60000;frame+=17)for(unsigned gap=0;gap<=250;gap+=25) {
        audio_iob_slot_request r=request();r.group_ticks=65535;
        r.direction[0].frame_us=frame;r.direction[0].gap_us=gap;
        audio_iob_slot_budget b;assert(audio_iob_slots_measure(&r,&b)==AUDIO_OK);
        unsigned offset=(unsigned)b.offset_ticks[0]*125u;
        assert(offset>=frame+gap && offset-125u<frame+gap && b.phy_ticks[0]==b.offset_ticks[0]);
        r.direction[0].offset_ticks=(uint16_t)(b.offset_ticks[0]-1u);
        if(r.direction[0].offset_ticks)reject(&r,AUDIO_E_UNSUPPORTED);
    }
}
static void parent_windows(void)
{
    audio_iob_parent_window w={.group_ticks=80,.parent_ticks=80,.parent_busy_ticks=8,
        .phase_us=2500,.occupied_us=6500,.before_us=1000,.after_us=500};
    audio_iob_parent_budget b,canary;memset(&canary,0x5a,sizeof(canary));
    assert(audio_iob_parent_measure(&w,&b)==AUDIO_OK && b.start_us==2500 && b.end_us==9000 &&
        b.before_slack_us==500 && b.after_slack_us==500 && b.reservation_ticks==52);
    w.advance_ticks=4;
    assert(audio_iob_parent_measure(&w,&b)==AUDIO_OK && b.start_us==2000 && b.end_us==9000 &&
        !b.before_slack_us && b.after_slack_us==500 && b.reservation_ticks==56);
    w.occupied_us=7500;b=canary;assert(audio_iob_parent_measure(&w,&b)==AUDIO_E_RESOURCE &&
        !memcmp(&b,&canary,sizeof(b))); /* two V8-sized events do not fit current phase */
    for(unsigned role=0;role<2;role++)for(unsigned phase=0;phase<10000;phase+=31) {
        w.occupied_us=5750;w.advance_ticks=(uint16_t)(role*4u);w.phase_us=phase;
        /* Independent physical interval inequalities; exact front/end edges
         * are also checked by the existing native installation model. */
        int64_t start=(int64_t)phase-(role?500:0),end=(int64_t)phase+5750;
        audio_result expected=start>=2000 && end<=9500?AUDIO_OK:AUDIO_E_RESOURCE;
        b=canary;assert(audio_iob_parent_measure(&w,&b)==expected);
        if(expected==AUDIO_OK)assert(b.start_us==(uint64_t)start && b.end_us==(uint64_t)end);
        else assert(!memcmp(&b,&canary,sizeof(b)));
    }
    w.phase_us=2500;w.group_ticks=160;w.parent_ticks=81;b=canary;
    assert(audio_iob_parent_measure(&w,&b)==AUDIO_E_UNSUPPORTED && !memcmp(&b,&canary,sizeof(b)));
    w.parent_ticks=80;w.before_us=UINT32_MAX;
    assert(audio_iob_parent_measure(&w,&b)==AUDIO_E_RESOURCE);
    w.before_us=1000;w.after_us=UINT32_MAX;
    assert(audio_iob_parent_measure(&w,&b)==AUDIO_E_RESOURCE);
    w.after_us=500;w.occupied_us=5751;
    assert(audio_iob_parent_measure(&w,&b)==AUDIO_E_DATA);
    assert(audio_iob_parent_measure(NULL,&b)==AUDIO_E_ARGUMENT);
    assert(audio_iob_parent_measure(&w,NULL)==AUDIO_E_ARGUMENT);
}
static void wire_phase_bounds(void)
{
    audio_iob_parent_window w={.group_ticks=80,.parent_ticks=80,.parent_busy_ticks=8,
        .advance_ticks=4,.occupied_us=6000,.before_us=1000,.after_us=500};
    audio_iob_parent_phase_range range={0};
    assert(audio_iob_parent_phase_bounds(&w,&range)==AUDIO_OK && range.first_tick==20 && range.last_tick==28);
    for(uint32_t tick=0;tick<80;tick++) {
        audio_iob_parent_budget budget;
        w.phase_us=tick*125u;
        assert(audio_iob_parent_measure(&w,&budget)==
            (tick>=range.first_tick && tick<=range.last_tick?AUDIO_OK:AUDIO_E_RESOURCE));
    }
    /* Fine timing could fit at2501us. An integer wire instant cannot. */
    w.before_us=1001;w.occupied_us=7000;w.after_us=499;w.phase_us=2501;
    audio_iob_parent_budget budget;
    assert(audio_iob_parent_measure(&w,&budget)==AUDIO_OK);
    assert(audio_iob_parent_phase_bounds(&w,&range)==AUDIO_E_RESOURCE && range.first_tick==20 && range.last_tick==28);
}
static void registered_peer_window(void)
{
    const uint32_t frame_us[]={2754,1382,696};
    const uint16_t minimum_ticks[]={24,13,7};
    const uint32_t tail_slack_us[]={0,1250,2750};
    audio_iob_parent_window window={.group_ticks=80,.parent_ticks=80,.parent_busy_ticks=8,
        .advance_ticks=4,.phase_us=5000,.before_us=1000,.after_us=500};
    for(uint8_t bandwidth=0;bandwidth<3;bandwidth++) {
        audio_iob_slot_request slots=request();
        for(unsigned i=0;i<2;i++) {
            const audio_iob_direction direction={.bandwidth=bandwidth,.pilot=3,
                .feedback=i?7:26,.pdu_max=327,.storage_bytes=331};
            assert(audio_iob_gfsk_airtime(NULL,&direction,&slots.direction[i].frame_us)==AUDIO_OK);
            assert(slots.direction[i].frame_us==frame_us[bandwidth]);
            slots.direction[i].offset_ticks=24;
        }
        audio_iob_slot_budget geometry;
        audio_iob_parent_budget parent;
        assert(audio_iob_slots_measure(&slots,&geometry)==AUDIO_OK && geometry.occupied_us==6000);
        window.occupied_us=geometry.occupied_us;
        assert(audio_iob_parent_measure(&window,&parent)==AUDIO_E_RESOURCE);

        /* Re-deriving the slots is a hypothetical proposal, never a means of
         * admitting an exact 24/24 peer reservation or declaring PHY support. */
        slots.direction[0].offset_ticks=slots.direction[1].offset_ticks=0;
        assert(audio_iob_slots_measure(&slots,&geometry)==AUDIO_OK);
        assert(geometry.offset_ticks[0]==minimum_ticks[bandwidth] &&
               geometry.offset_ticks[1]==minimum_ticks[bandwidth]);
        window.occupied_us=geometry.occupied_us;
        assert(audio_iob_parent_measure(&window,&parent)==(bandwidth?AUDIO_OK:AUDIO_E_RESOURCE));
        if(bandwidth)assert(parent.start_us==4500 && parent.end_us==5000+geometry.occupied_us &&
                            parent.after_slack_us==tail_slack_us[bandwidth]);
    }
}
static void source_phase(void)
{
    audio_iob_source_phase_request r={.opening_latest_us=1000000,.cutoff_us=1004860,.rx_earliest_us=1003860,
        .period_us=10000,.minimum_phase_us=250,.preferred_phase_us=2000,.quantum_us=125,.source_work_us=3000,.handoff_us=500};
    audio_iob_source_phase_budget b,old;memset(&old,0xa5,sizeof(old));
    assert(audio_iob_source_phase_measure(&r,&b)==AUDIO_OK && b.phase_us==250 &&
        b.source_due_us==1000250 && b.source_end_us==1003250 && b.rx_ready_us==1003750 &&
        b.collection_slack_us==1610 && b.receive_slack_us==110);
    r.source_work_us=2000;
    assert(audio_iob_source_phase_measure(&r,&b)==AUDIO_OK && b.phase_us==1250);
    r.source_work_us=3000;r.cutoff_us=1003250;
    assert(audio_iob_source_phase_measure(&r,&b)==AUDIO_OK && b.phase_us==250 && !b.collection_slack_us);
    --r.cutoff_us;b=old;
    assert(audio_iob_source_phase_measure(&r,&b)==AUDIO_E_TIMEOUT && !memcmp(&b,&old,sizeof(b)));
    r.cutoff_us=1004860;r.opening_latest_us=UINT64_MAX-4000;r.cutoff_us=UINT64_MAX;
    r.rx_earliest_us=UINT64_MAX;
    assert(audio_iob_source_phase_measure(&r,&b)==AUDIO_OK && b.phase_us==500 && b.rx_ready_us==UINT64_MAX);
    r.rx_earliest_us=r.opening_latest_us;b=old;
    assert(audio_iob_source_phase_measure(&r,&b)==AUDIO_E_TIMEOUT && !memcmp(&b,&old,sizeof(b)));
    r.quantum_us=0;
    assert(audio_iob_source_phase_measure(&r,&b)==AUDIO_E_ARGUMENT && !memcmp(&b,&old,sizeof(b)));
    r.quantum_us=125;r.opening_latest_us=1000000;r.cutoff_us=UINT64_MAX;r.rx_earliest_us=1010001;
    assert(audio_iob_source_phase_measure(&r,&b)==AUDIO_E_ARGUMENT && !memcmp(&b,&old,sizeof(b)));
    r=(audio_iob_source_phase_request){.opening_latest_us=1000000,.cutoff_us=1007000,.rx_earliest_us=1006500,
        .period_us=10000,.minimum_phase_us=251,.preferred_phase_us=2000,.quantum_us=125,.source_work_us=3000,.handoff_us=500};
    assert(audio_iob_source_phase_measure(&r,&old)==AUDIO_OK && old.phase_us==2000);
    r.objective=AUDIO_SOURCE_PHASE_MAX_SLACK;
    assert(audio_iob_source_phase_measure(&r,&b)==AUDIO_OK && b.phase_us==375 &&
        b.collection_slack_us==old.collection_slack_us+1625 && b.receive_slack_us==old.receive_slack_us+1625);
    old=b;r.objective=(audio_source_phase_objective)2;
    assert(audio_iob_source_phase_measure(&r,&b)==AUDIO_E_ARGUMENT && !memcmp(&b,&old,sizeof(b)));
    r.objective=AUDIO_SOURCE_PHASE_MAX_SLACK;r.blocked_begin_us=999900;r.blocked_end_us=1001626;
    assert(audio_iob_source_phase_measure(&r,&b)==AUDIO_OK && b.phase_us==1750);
    r.blocked_end_us=1002000;
    assert(audio_iob_source_phase_measure(&r,&b)==AUDIO_OK && b.phase_us==2000);
    old=b;++r.blocked_end_us;
    assert(audio_iob_source_phase_measure(&r,&b)==AUDIO_E_TIMEOUT && !memcmp(&b,&old,sizeof(b)));
    r.blocked_begin_us=1004500;r.blocked_end_us=1005500;r.objective=AUDIO_SOURCE_PHASE_LATEST;
    assert(audio_iob_source_phase_measure(&r,&b)==AUDIO_OK && b.phase_us==1000);
    r.blocked_begin_us=0;old=b;
    assert(audio_iob_source_phase_measure(&r,&b)==AUDIO_E_ARGUMENT && !memcmp(&b,&old,sizeof(b)));
    /* Independent enumeration, never the clamp/divide implementation. */
    uint32_t seed=0x63;
    for(unsigned i=0;i<1000;i++) {
        seed=seed*1664525u+1013904223u;
        r=(audio_iob_source_phase_request){.opening_latest_us=1000000,.cutoff_us=1000000+seed%7000u,
            .rx_earliest_us=1000000+(seed>>8)%8000u,.period_us=10000,.minimum_phase_us=1u+seed%300u,
            .preferred_phase_us=2000,.quantum_us=1u+((seed>>10)%250u),.source_work_us=1u+((seed>>4)%5000u),.handoff_us=500,
            .blocked_begin_us=(seed&1u)?999500+(seed>>8)%6000u:0,
            .blocked_end_us=(seed&1u)?1005500+(seed>>8)%6000u:0};
        uint32_t chosen=0;
        for(uint32_t phase=r.minimum_phase_us;phase<=r.preferred_phase_us;phase++)
            if(!(phase%r.quantum_us) && r.opening_latest_us+phase+r.source_work_us<=r.cutoff_us &&
               r.opening_latest_us+phase+r.source_work_us+r.handoff_us<=r.rx_earliest_us &&
               (!r.blocked_end_us || r.opening_latest_us+phase+r.source_work_us+r.handoff_us<=r.blocked_begin_us ||
                r.opening_latest_us+phase>=r.blocked_end_us))chosen=phase;
        b=old;audio_result result=audio_iob_source_phase_measure(&r,&b);
        if(chosen)assert(result==AUDIO_OK && b.phase_us==chosen);
        else assert(result==AUDIO_E_TIMEOUT && !memcmp(&b,&old,sizeof(b)));
        /* Enumerate the feasible set independently and stop at its first
         * element. Compare residual margins without relying on C clamping. */
        uint32_t earliest=0;
        for(uint32_t phase=r.minimum_phase_us;phase<=r.preferred_phase_us;phase++)
            if(!(phase%r.quantum_us) && r.opening_latest_us+phase+r.source_work_us<=r.cutoff_us &&
               r.opening_latest_us+phase+r.source_work_us+r.handoff_us<=r.rx_earliest_us &&
               (!r.blocked_end_us || r.opening_latest_us+phase+r.source_work_us+r.handoff_us<=r.blocked_begin_us ||
                r.opening_latest_us+phase>=r.blocked_end_us)){earliest=phase;break;}
        r.objective=AUDIO_SOURCE_PHASE_MAX_SLACK;b=old;
        result=audio_iob_source_phase_measure(&r,&b);
        if(earliest)assert(result==AUDIO_OK && b.phase_us==earliest);
        else assert(result==AUDIO_E_TIMEOUT && !memcmp(&b,&old,sizeof(b)));
    }
}
int main(void)
{
    offsets_and_opportunities();rounding_boundaries();parent_windows();wire_phase_bounds();registered_peer_window();source_phase();
    puts("Shared directional/event/parent budget PASS; no service or RF admission");return 0;
}
