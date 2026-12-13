/* WS63 pair, protected opaque ESTABLISH. Parent, clock and scheduler are
 * modeled. Only public plan fields are checked here. */
#define main retained_start_models
#include "test_native_start.c"
#undef main

static const uint8_t parent[10]={0xff,0xff,0xff,0xef,0xff,0xff,0xff,0xef,0xff,0x0f};
static const uint8_t centres[10]={0xaa,0xaa,0x4a,0x45,0x55,0x55,0x55,0x45,0x55,0x05};

static void prepare(uint8_t role)
{
    reset();live.reference.role=role;live.reference.local_tick=role?1000u:0u;
    live.protection=0xf00;memcpy(live.sed_map,parent,10);
}
static void reject(const audio_iob_wire *wire_in,uint32_t epoch,audio_result error)
{
    ws63_native_iob_start_plan p,saved;memset(&saved,0xa5,sizeof(saved));p=saved;
    assert(ws63_native_iob_translate_owned(wire_in,&live,10000,epoch,&p)==error);
    assert(!memcmp(&p,&saved,sizeof(p)));
}
static void peer(uint8_t role,const audio_as_configuration ap[2],audio_iob_wire w)
{
    prepare(role);
    assert(audio_ws63_pcm_peer_supported(ap,role,&w));
    audio_iob_wire bad=w;
    bad.first_bw=bad.second_bw=0;bad.first_max_time=bad.second_max_time=24;bad.event_interval=48;
    assert(!audio_ws63_pcm_peer_supported(ap,role,&bad));
    bad=w;bad.first_max_time=12;bad.event_interval=25;
    assert(!audio_ws63_pcm_peer_supported(ap,role,&bad));
    reject(&bad,7,AUDIO_E_UNSUPPORTED);
    bad=w;bad.first_crc=bad.second_crc=0x1555555;
    assert(!audio_ws63_pcm_peer_supported(ap,role,&bad));
    reject(&bad,7,AUDIO_E_UNSUPPORTED);
    reject(&w,0,AUDIO_E_SECURITY);
    live.protection=0x300;reject(&w,7,AUDIO_E_SECURITY);live.protection=0xf00;
    live.map_pending=1;reject(&w,7,AUDIO_E_BUSY);live.map_pending=0;
    memset(live.sed_map,0,10);live.sed_map[0]=3;reject(&w,7,AUDIO_E_DATA);
    memcpy(live.sed_map,parent,10);
    ws63_native_iob_start_plan p;
    for(unsigned phase=0;phase<80;phase++) {
        audio_iob_wire trial=w;trial.instant=3200+phase;
        if(phase<(role?20u:16u) || phase>50) {
            reject(&trial,7,AUDIO_E_RESOURCE);continue;
        }
        assert(ws63_native_iob_translate_owned(&trial,&live,10000,7,&p)==AUDIO_OK);
        assert(p.phase_us==phase*125 && p.config.first_offset_ticks==13 && p.config.event_ticks==26);
        assert(p.config.reservation_ticks==(role?30:26) && p.config.group_ticks==80 && p.config.event_count==1);
        assert(p.legacy[17]==trial.instant+(role?996u:0u) && p.plan.occupied_us==3250);
        assert(p.config.shared_crc24==0x555555 && p.plan.tx.storage_bytes==331 && p.plan.rx.storage_bytes==331);
        assert(!memcmp(p.config.sed_map,centres,10) && !memcmp(live.sed_map,parent,10));
    }
    assert(!constructed && !binds && !clock_reads);
    ws63_native_iob_build out;
    assert(ws63_native_iob_start_into(&w,&live,7,&p,&out)==AUDIO_OK);
    assert(out.installed && out.scheduler_called && first_queries==3 && binds==1);
    assert(!memcmp(p.config.first_map.sed_map,parent,10) && !memcmp(p.config.sed_map,centres,10));
    assert(!memcmp((uint8_t *)p.legacy+50,centres,10));
    /* Exercise the projection shared by construction and each event on
     * eight model maps, including distinct parents with identical centres. */
    for(unsigned i=0;i<8;i++) {
        uint8_t source[10],want[10],out_map[10];
        memcpy(source,parent,10);memcpy(want,centres,10);
        source[0]^=(uint8_t)(1u<<i);
        if(i&1u)want[0]^=(uint8_t)(1u<<i);
        assert(ws63_iob_child_map(&p.config,source,out_map)==AUDIO_OK && !memcmp(want,out_map,10));
    }
    /* A first-map change outside the centre mask still invalidates publication. */
    prepare(role);first_alternate=2;
    assert(ws63_native_iob_start_into(&w,&live,7,&p,&out)==AUDIO_E_STALE);
    assert(first_queries==2 && !out.scheduler_called && !binds);
}
int main(void)
{
    assert(!strcmp(AUDIO_WS63_PROFILE_NAME,"ws63-pcm-gfsk2m-v1-secure-diagnostic"));
    audio_as_configuration ap[2];
    ap[0]=(audio_as_configuration){.present=7,.format=audio_pcm_16k(10000),
        .qos={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=60,.set_id=1,.group_id=1}};
    ap[1]=ap[0];audio_iob_wire w,decoded;
    prepare(0);
    assert(audio_ws63_pcm_initial_proposal(ap,0x123456,&live.reference,8,20,&w)==AUDIO_OK);
    assert(w.instant==1620 && w.first_bw==1 && w.second_bw==1 && !w.first_frame && !w.second_frame);
    assert(w.first_pilot==3 && w.second_pilot==3 && w.first_max_time==13 && w.second_max_time==13);
    assert(w.group_interval==80 && w.event_interval==26 && w.first_pdu==327 && w.second_pdu==327);
    assert(w.first_crc==0x555555 && w.second_crc==w.first_crc && !w.first_crc_type && !w.second_crc_type);
    assert(w.first_flush==1 && w.second_flush==1 && w.first_new_packets==1 && w.second_new_packets==1);
    assert(w.first_feedback==26 && w.second_feedback==7 && w.intra_us==125 && w.inter_us==125);
    audio_iob_direction d={.frame=0,.bandwidth=1,.pilot=3,.feedback=26,.pdu_max=327,.storage_bytes=331};
    uint32_t us=0;
    assert(audio_ws63_radio_airtime(NULL,&d,&us)==AUDIO_OK && us==1382);
    uint8_t bytes[AUDIO_IOB_WIRE_MAX];size_t n=0;
    assert(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&w,bytes,sizeof(bytes),&n)==AUDIO_OK && n==56);
    assert(bytes[28]==0 && bytes[29]==0xf5);
    assert(audio_iob_wire_decode(AUDIO_IOB_ESTABLISH,bytes,n,&decoded)==AUDIO_OK);
    peer(0,ap,decoded);peer(1,ap,decoded);
    puts("Protected opaque GFSK2M dual-role model passed");return 0;
}
