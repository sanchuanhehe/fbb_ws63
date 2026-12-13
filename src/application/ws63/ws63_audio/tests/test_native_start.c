/* Independent consumer/clock publication model; no RF acceptance. */
#include "ws63_native_iob_start.h"
#include "audio_ws63_profile.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static unsigned irq,in_irq,constructed,binds,unbinds,validations,fail_validation;
static unsigned clock_reads,clock_writes,clock_stuck,clock_busy,post_clock_stuck,advance_seq,native_fail;
static unsigned shifted_mapping,rollback_reference,future_reference;
static unsigned initial_fine_change;
static uint32_t tick,post_tick;static uint8_t bound;static audio_result bind_result;
static ws63_iob_parent live;
static unsigned first_queries,first_change_at,first_reject_at,first_alternate;
static audio_result first_rejection;
audio_result ws63_native_llcp_first_map(uint16_t acb,uint32_t gen,audio_radio_instant begin,
    uint32_t span,ws63_first_map *out)
{
    assert(irq && !in_irq && acb==live.acb && gen==11);++first_queries;
    if(first_queries==first_reject_at)return first_rejection;
    *out=(ws63_first_map){.generation=gen,.acb=acb,.valid=1,.head_revision=first_queries>=first_change_at && first_change_at?2u:1u,
        .revision=1,.instant=80,.span_us=span,.local_begin=begin,.remote_begin=begin,.reference_sequence=2};
    memcpy(out->sed_map,live.sed_map,10);if(first_alternate==1)out->sed_map[0]^=0x80;
#ifdef WS63_AUDIO_PCM_GFSK2M_DIAG
    /* Same child projection, different full parent on revalidation. */
    if(first_alternate==2 && first_queries>1)out->sed_map[0]^=1u;
#endif
    return AUDIO_OK;
}
static uint16_t rd16(const uint8_t *p) { return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
static uint32_t rd32(const uint8_t *p) { return rd16(p)|((uint32_t)rd16(p+2)<<16); }
unsigned osal_irq_lock(void) { return irq++; }
void osal_irq_restore(unsigned key) { assert(irq==key+1);irq=key; }
int osal_in_interrupt(void) { return (int)in_irq; }
uint64_t uapi_tcxo_get_us(void) { return 10000; }
uint32_t ws63_test_radio_clock_read(void)
{ assert(irq);++clock_reads;return (clock_busy || clock_stuck==1)?0x80000000u:tick; }
void ws63_test_radio_clock_write(uint32_t v)
{ assert(irq && (v&0x80000000u));++clock_writes;if(clock_stuck==2) clock_stuck=1; }
audio_result ws63_native_llcp_parent_validate(const ws63_iob_parent *p,audio_radio_reference *r)
{
    assert(p->acb==live.acb);++validations;
    if(fail_validation && validations==fail_validation) return AUDIO_E_STALE;
    *r=live.reference;
    if(validations==1 && initial_fine_change) { ++r->sequence;--r->local_fine_us; }
    if(validations>1) {
        if(advance_seq) { ++r->sequence;r->remote_tick+=80;r->local_tick+=80; }
        if(shifted_mapping)++r->local_tick;
        if(rollback_reference)--r->sequence;
        if(future_reference)r->observed_us=10001;
    }
    return AUDIO_OK;
}
audio_result ws63_native_iob_bind(uint16_t h,uint16_t acb,uint32_t pid,uint32_t gen)
{ assert(irq && h==3 && acb==1 && pid==0x123456 && gen==11 && !bound);++binds;if(!bind_result) bound=1;return bind_result; }
audio_result ws63_native_iob_unbind(uint16_t h)
{ assert(!irq && h==3 && bound);bound=0;++unbinds;return AUDIO_OK; }
audio_result ws63_native_iob_start_configured(const void *legacy,const ws63_native_iob_config *c,ws63_native_iob_build *o)
{
    assert(!irq && c->guard && c->guard_user && c->map_valid);++constructed;
    const uint8_t *p=legacy;
#ifdef WS63_AUDIO_PCM_GFSK2M_DIAG
    assert(!rd32(p+4) && c->first_map.valid && !memcmp(p+50,c->sed_map,10));
    assert(c->phy_profile==WS63_IOB_PHY_GFSK2M && c->crypto_epoch==7 && c->role==live.reference.role);
#else
    assert(!rd32(p+4) && c->first_map.valid && !memcmp(p+50,c->first_map.sed_map,10) && !memcmp(c->sed_map,c->first_map.sed_map,10));
#endif
    assert(rd16(p+48)==500 && p[60]==live.reference.role && rd16(p+72)<125);
    *o=(ws63_native_iob_build){.handle=3,.generation=11};
    unsigned k=osal_irq_lock();audio_result r=c->guard(c->guard_user,3,0);o->admission=r;
    if(r!=AUDIO_OK) { osal_irq_restore(k);return r; }
    assert(bound);o->scheduler_called=1;
    if(native_fail) { osal_irq_restore(k);return AUDIO_E_RESOURCE; }
    tick=post_tick;clock_stuck=post_clock_stuck;
    r=c->guard(c->guard_user,3,1);o->admission=r;
    o->retained=(uint8_t)(r!=AUDIO_OK);o->installed=1;
    osal_irq_restore(k);return r==AUDIO_OK?AUDIO_OK:AUDIO_E_STATE;
}
static audio_iob_wire wire(void)
{
    audio_iob_wire w={0};w.slot=4;w.receiver_order=1;w.set_id=w.group_id=1;
    w.instant=3220;w.group_interval=80;w.event_interval=46;w.events=1;
    w.first_id=w.second_id=0x123456;w.first_crc=w.second_crc=0x555555;
    w.first_pilot=w.second_pilot=3;w.first_sdu=w.second_sdu=320;w.first_pdu=w.second_pdu=327;
    w.first_period_us=w.second_period_us=10000;w.first_max_time=w.second_max_time=23;
    w.first_new_packets=w.second_new_packets=w.first_flush=w.second_flush=1;
    w.intra_us=w.inter_us=125;w.first_feedback=26;w.second_feedback=7;return w;
}
static void reset(void)
{
    assert(!irq);constructed=binds=unbinds=validations=fail_validation=0;
    clock_reads=clock_writes=clock_stuck=clock_busy=post_clock_stuck=advance_seq=native_fail=0;
    shifted_mapping=rollback_reference=future_reference=initial_fine_change=0;
    bound=0;bind_result=AUDIO_OK;tick=100;post_tick=101;
    first_queries=first_change_at=first_reject_at=first_alternate=0;first_rejection=AUDIO_E_BUSY;
    live=(ws63_iob_parent){.acb=1,.timeout_native=500,.duration_88_ticks=8,.duration_92_ticks=8,
        .reference={.generation=11,.sequence=2,.interval_ticks=80,.observed_us=10000},.peer={2,0x63,0,0,0,2}};
    memset(live.sed_map,0xff,10);live.sed_map[9]=15;
}
static void rejected(audio_iob_wire *w,audio_result expected)
{
    ws63_native_iob_start_plan p,sentinel;memset(&sentinel,0xa5,sizeof(sentinel));p=sentinel;
    assert(ws63_native_iob_translate(w,&live,10000,&p)==expected);
    assert(!memcmp(&p,&sentinel,sizeof(p)));
}
static void physical_parent_window(void)
{
    /* Independent local reservation oracle: T starts500us before the wire
     * instant and holds500us longer. The full1000us front guard is measured
     * from that actual start, not from the nominal instant. These are adapter
     * margins, not a standard/chip limit or a calibrated clock error bound. */
    static const unsigned fine[]={0,1,124};
    for(unsigned role=0;role<2;role++) for(unsigned phase=0;phase<80;phase++)
        for(unsigned i=0;i<sizeof(fine)/sizeof(fine[0]);i++) {
            reset();live.reference.role=(uint8_t)role;
            live.reference.local_tick=role?1000:0;
            audio_iob_wire w=wire();ws63_native_iob_start_plan p;
            w.instant=3200+phase;w.anchor_delay_us=fine[i];
            if(fine[i]) { rejected(&w,AUDIO_E_UNSUPPORTED);continue; }
            int64_t start=(int64_t)phase*125+fine[i]-(role?500:0);
            int64_t end=start+5750+(role?500:0);
            if(start<2000 || end>9500)rejected(&w,AUDIO_E_RESOURCE);
            else {
                assert(ws63_native_iob_translate(&w,&live,10000,&p)==AUDIO_OK);
                assert(p.config.reservation_ticks==(role?50:46));
                int64_t installed=(int64_t)p.legacy[17]*125+
                    rd16((uint8_t *)p.legacy+72)-(role?1000:0)*125-3200*125;
                assert(installed==start && installed+p.config.reservation_ticks*125==end);
                assert(installed-1000>=1000 && 10000-end>=500);
            }
            assert(!constructed && !binds && !clock_reads);
        }
    reset();
}
static void first_map_lifecycle(void)
{
    ws63_native_iob_build out;ws63_native_iob_start_plan actual;audio_iob_wire w=wire();
    for(unsigned error=0;error<3;error++) {
        reset();first_reject_at=1;first_rejection=error==0?AUDIO_E_BUSY:error==1?AUDIO_E_STALE:AUDIO_E_STATE;
        assert(ws63_native_iob_start_into(&w,&live,0,&actual,&out)==first_rejection && !constructed && !binds && !out.retained);
        assert(out.precheck.reason==WS63_REFERENCE_FIRST_MAP && out.precheck.result==first_rejection);
    }
    reset();first_change_at=2;
    assert(ws63_native_iob_start_into(&w,&live,0,&actual,&out)==AUDIO_E_STALE && constructed==1 && !binds && !out.retained);
    assert(out.publication.stage==WS63_PUBLISH_MAP && out.publication.reason==WS63_REFERENCE_FIRST_MAP);
    reset();first_change_at=3;
    assert(ws63_native_iob_start_into(&w,&live,0,&actual,&out)==AUDIO_E_STATE && out.retained && bound && !unbinds && out.admission==AUDIO_E_STALE);
    reset();first_alternate=1;
    assert(ws63_native_iob_start_into(&w,&live,0,&actual,&out)==AUDIO_OK && first_queries==3 && bound);
    assert(actual.config.first_map.valid && actual.config.first_map.span_us==6000 && actual.config.first_map.local_begin.coarse==3219 &&
        actual.config.sed_map[0]!=(uint8_t)live.sed_map[0] && !memcmp((uint8_t *)actual.legacy+50,actual.config.sed_map,10) &&
        !actual.config.guard && !actual.config.guard_user && w.instant==3220 && actual.plan.negotiated.instant==3220);
    reset();
}
static void candidate_640_geometry(void)
{
    /* Private native model, NOT a new service capability or a fragmentation
     * test. A 640B SDU in one 647B PDU needs the whole bidirectional window
     * between actual parent events. No 23/46 scaling or guard removal. */
    reset();audio_iob_wire w=wire();ws63_native_iob_start_plan p;
    w.group_interval=160;w.first_period_us=w.second_period_us=20000;
    w.first_sdu=w.second_sdu=640;w.first_pdu=w.second_pdu=647;
    w.first_max_time=w.second_max_time=44;w.event_interval=88;
#ifdef WS63_AUDIO_PCM_20MS_EXPERIMENT
    audio_as_configuration ap[2];
    for(unsigned i=0;i<2;i++)ap[i]=(audio_as_configuration){.present=7,.format=audio_pcm_16k(20000),
        .qos={.interval_us=20000,.maximum_sdu=640,.transport_ms=20,.buffer_ms=60,.set_id=1,.group_id=1}};
    audio_iob_wire candidate;
    assert(audio_ws63_pcm_proposal(ap,0,0x123456,3220,&candidate)==AUDIO_OK);
    uint8_t a[AUDIO_IOB_WIRE_MAX],b[AUDIO_IOB_WIRE_MAX];size_t na=0,nb=0;
    assert(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&candidate,a,sizeof(a),&na)==AUDIO_OK);
    assert(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&w,b,sizeof(b),&nb)==AUDIO_OK);
    assert(na==nb && !memcmp(a,b,na));w=candidate;
#endif
    rejected(&w,AUDIO_E_RESOURCE); /* Actual parent still 10ms. */
    live.reference.interval_ticks=160;
    for(unsigned role=0;role<2;role++) {
        live.reference.role=(uint8_t)role;
        live.reference.local_tick=role?1000:0;
        assert(ws63_native_iob_translate(&w,&live,10000,&p)==AUDIO_OK);
        assert(p.plan.tx.sdu_max==640 && p.plan.rx.sdu_max==640);
        assert(p.plan.tx.pdu_max==647 && p.plan.rx.storage_bytes==647);
        /* 10+32+40+647*8+24=5282us; 44*125-125=5375us. */
        assert(p.plan.tx.max_frame_us==5375 && p.plan.rx.max_frame_us==5375);
        assert(p.plan.occupied_us==11000 && p.plan.reserved_us==13500);
        assert(p.config.group_ticks==160 && p.config.event_ticks==88);
        assert(p.config.first_offset_ticks==44 && p.config.event_count==1);
        assert(p.config.reservation_ticks==(role?92:88));
        assert(rd16((uint8_t *)p.legacy+9)==160);
        assert(p.phase_us==2500 && p.legacy[17]==(role?4216:3220));
        /* Exact parent guard boundaries, retaining 1ms before/0.5ms after. */
        for(unsigned phase=15;phase<=69;phase++) {
            w.instant=3200+phase;
            if(phase<16+4*role || phase>68)rejected(&w,AUDIO_E_RESOURCE);
            else assert(ws63_native_iob_translate(&w,&live,10000,&p)==AUDIO_OK);
        }
        w.instant=3220;
    }
    w.first_max_time=43;rejected(&w,AUDIO_E_UNSUPPORTED);w.first_max_time=44;
    w.event_interval=87;rejected(&w,AUDIO_E_DATA);w.event_interval=88;
    w.events=2;rejected(&w,AUDIO_E_DATA);w.events=1;
    live.reference.interval_ticks=81;rejected(&w,AUDIO_E_UNSUPPORTED);
    live.reference.interval_ticks=160;live.duration_88_ticks=64;
    rejected(&w,AUDIO_E_RESOURCE);live.duration_88_ticks=8;
    live.protection=0x100;rejected(&w,AUDIO_E_SECURITY);live.protection=0;
    live.map_pending=1;rejected(&w,AUDIO_E_BUSY);
    assert(!constructed && !binds && !clock_reads); /* Pure translation only. */
    reset();
}
int main(void)
{
    physical_parent_window();
    candidate_640_geometry();
    reset();audio_iob_wire w=wire();ws63_native_iob_start_plan p;ws63_native_iob_build out;
    /* Standard arithmetic alone must not silently open the current native
     * single-SDU producer, even when two clustered events fit geometrically. */
    w.first_sdu=w.second_sdu=160;w.first_pdu=w.second_pdu=167;
    w.first_period_us=w.second_period_us=5000;w.first_new_packets=w.second_new_packets=2;
    w.first_max_time=w.second_max_time=13;w.event_interval=26;w.events=2;
    audio_iob_periodic_budget periodic;
    assert(audio_iob_periodic_measure(&w,1,&periodic)==AUDIO_OK && periodic.required_new_pdus==2);
    rejected(&w,AUDIO_E_UNSUPPORTED);
    assert(!constructed && !binds && !clock_reads);w=wire();
    /* The actual service profile must reach the native plan unchanged. Compare
     * with the independent historical fixture before translating/installing. */
    audio_as_configuration ap[2];
    ap[0]=(audio_as_configuration){.present=7,.format=audio_pcm_16k(10000),
        .qos={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=60,.set_id=1,.group_id=1}};
    ap[1]=ap[0];audio_iob_wire shared;
#ifdef WS63_AUDIO_PCM_20MS_EXPERIMENT
    /* Lower native geometry still models10ms, but the deployed experiment
     * prepares a20ms parent. Static admission must not advertise that model. */
    memset(&shared,0xa5,sizeof(shared));audio_iob_wire saved=shared;
    assert(audio_ws63_pcm_proposal(ap,0,0x123456,3220,&shared)==AUDIO_E_UNSUPPORTED);
    assert(!memcmp(&shared,&saved,sizeof(shared)));
#else
    assert(audio_ws63_pcm_proposal(ap,0,0x123456,3220,&shared)==AUDIO_OK);
    uint8_t actual[56],historical[56];size_t na=0,nb=0;
    assert(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&shared,actual,sizeof(actual),&na)==AUDIO_OK);
    assert(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&w,historical,sizeof(historical),&nb)==AUDIO_OK);
    assert(na==nb && !memcmp(actual,historical,na));w=shared;
#endif
    assert(ws63_native_iob_translate(&w,&live,10000,&p)==AUDIO_OK);
    assert(p.phase_us==2500 && p.config.first_offset_ticks==23 && p.config.reservation_ticks==46);
    assert(p.legacy[17]==3220 && rd32((uint8_t *)p.legacy)==3220 && p.plan.occupied_us==5750);
    assert(!memcmp((uint8_t *)p.legacy+62,live.peer,6));
    live.reference.role=1;live.reference.local_tick=1000;live.reference.local_fine_us=124;
    assert(ws63_native_iob_translate(&w,&live,10000,&p)==AUDIO_OK);
    assert(p.legacy[17]==4216 && rd16((uint8_t *)p.legacy+72)==124 && p.config.reservation_ticks==50);
    /* Independent absolute-time oracle: T's local fine association and
     *30bit wrap stay physical; SDU synchronization delay is not an RF shift. */
    for(unsigned role=0;role<2;role++) for(unsigned fine=0;fine<125;fine++) {
        live.reference.role=(uint8_t)role;live.reference.remote_tick=AUDIO_RADIO_MASK-100u;
        live.reference.local_tick=role?AUDIO_RADIO_MASK-50u:live.reference.remote_tick;
        live.reference.local_fine_us=(uint16_t)(role?fine:0);
        w.instant=(live.reference.remote_tick+3220u)&AUDIO_RADIO_MASK;w.anchor_delay_us=0;
        assert(ws63_native_iob_translate(&w,&live,10000,&p)==AUDIO_OK);
        uint64_t expected=(uint64_t)live.reference.local_tick*125u+3220u*125u+live.reference.local_fine_us-(role?500u:0u);
        uint64_t period=((uint64_t)AUDIO_RADIO_MASK+1)*125u;
        assert(((uint64_t)p.legacy[17]*125u+rd16((uint8_t *)p.legacy+72))==expected%period);
        assert(p.legacy[0]==w.instant);
    }
    reset();w=wire();live.map_pending=1;rejected(&w,AUDIO_E_BUSY);live.map_pending=0;
    live.protection=0x100;rejected(&w,AUDIO_E_SECURITY);live.protection=0;
    w.second_id=0x654321;rejected(&w,AUDIO_E_UNSUPPORTED);w=wire();
    w.receiver_order=0;rejected(&w,AUDIO_E_UNSUPPORTED);w=wire();
    w.reference_delay_us=1;rejected(&w,AUDIO_E_UNSUPPORTED);w=wire();
    w.anchor_delay_us=37;rejected(&w,AUDIO_E_UNSUPPORTED);w=wire();
    w.instant=3210;rejected(&w,AUDIO_E_RESOURCE);w=wire();
    w.instant=3235;rejected(&w,AUDIO_E_RESOURCE);w=wire();
    /*20ms does NOT admit one11ms reservation across its10ms parent event. */
    w.group_interval=160;w.first_period_us=w.second_period_us=20000;
    w.first_sdu=w.second_sdu=640;w.first_pdu=w.second_pdu=647;
    w.first_max_time=w.second_max_time=44;w.event_interval=88;rejected(&w,AUDIO_E_RESOURCE);
    reset();w=wire();assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_OK && binds==1 && bound && clock_writes==2);
    assert(out.publication.checks==2 && out.publication.stage==WS63_PUBLISH_COMPLETE && out.publication.published==1);
    reset();fail_validation=2;assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_E_STALE && !binds && !clock_reads);
    reset();advance_seq=1;assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_OK && bound && clock_reads);
    assert(out.publication.stage==WS63_PUBLISH_COMPLETE && out.publication.expected_reference==2 && out.publication.current_reference==3);
    assert(out.publication.expected_coarse==out.publication.projected_coarse && out.publication.expected_fine==out.publication.projected_fine);
    /* Real failure shape: already-known fresh reference has the SAME coarse
     * instant and1us smaller fine. Reject before construction/key consumption,
     * not after initializing a child. Same wire instant is retried normally. */
    reset();live.reference.role=1;live.reference.local_tick=1000;live.reference.local_fine_us=102;
    initial_fine_change=1;
    assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_E_STALE && !constructed && !binds && !clock_reads);
    assert(!out.crypto_consumed && !out.retained && !out.publication.checks &&
        out.admission==AUDIO_E_STALE && out.generation==11 &&
        out.precheck.reason==WS63_REFERENCE_MAPPING && out.precheck.expected_fine==102 && out.precheck.projected_fine==101 &&
        out.precheck.expected_coarse==out.precheck.projected_coarse);
    initial_fine_change=0;live.reference.local_fine_us=101;
    assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_OK && constructed==1 && bound &&
        out.precheck.result==AUDIO_OK && out.precheck.expected_fine==101 && w.instant==3220);
    reset();rollback_reference=1;assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_E_STALE && !clock_reads);
    reset();future_reference=1;assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_E_STALE && !clock_reads);
    reset();live.reference.role=1;live.reference.local_tick=1000;advance_seq=shifted_mapping=1;
    assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_E_STALE && !clock_reads && !binds);
    assert(out.publication.stage==WS63_PUBLISH_REFERENCE && out.publication.projected_coarse==out.publication.expected_coarse+1u);
    reset();clock_busy=1;assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_E_BUSY && clock_reads==1 && !clock_writes);
    assert(out.publication.stage==WS63_PUBLISH_CLOCK && !out.publication.clock);
    reset();clock_stuck=2;assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_E_TIMEOUT && clock_reads==257 && clock_writes==1 && !binds);
    reset();tick=3140;assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_E_STALE && !binds);
    assert(out.publication.stage==WS63_PUBLISH_LEAD && out.publication.clock==3140 && out.publication.lead==80);
    reset();tick=3219;assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_E_STALE && !binds);
    reset();tick=3221;assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_E_STALE && !binds);
    reset();post_tick=3212;assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_E_STATE && out.retained && bound && !unbinds);
    assert(out.publication.stage==WS63_PUBLISH_LEAD && out.publication.published && out.publication.lead==8);
    reset();post_clock_stuck=2;assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_E_STATE && out.retained && !unbinds && out.admission==AUDIO_E_TIMEOUT && clock_reads==259);
    reset();bind_result=AUDIO_E_RESOURCE;assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_E_RESOURCE && !bound);
    reset();native_fail=1;assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_E_RESOURCE && unbinds==1 && !bound);
    reset();in_irq=1;assert(ws63_native_iob_start_negotiated(&w,&live,&out)==AUDIO_E_CONTEXT && !constructed);in_irq=0;
    first_map_lifecycle();
    puts("native startup conversion/publication model PASS; not RF/PCM acceptance");return 0;
}
