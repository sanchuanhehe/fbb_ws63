/* Real secure profile/plan; constructor and parent checks are modeled here. */
#define main retained_plain_start_models
#include "test_native_start.c"
#undef main
static void secure_reject(audio_iob_wire *w,uint32_t epoch,audio_result result)
{
    ws63_native_iob_start_plan p,saved;memset(&saved,0xa5,sizeof(saved));p=saved;
    assert(ws63_native_iob_translate_owned(w,&live,10000,epoch,&p)==result);
    assert(!memcmp(&p,&saved,sizeof(p)));
}
static void secure_parent_window(void)
{
    /* Independent physical-window oracle for the MIC candidate, not a
     * plaintext23/46 assumption. Parent occupancy is a runtime resource;
     * the accepted format and wire profile must remain unchanged. */
    static const unsigned parent_ticks[]={8,12,17,21};
    static const unsigned fine[]={0,1,124};
    unsigned cases=0;
    for(unsigned k=0;k<sizeof(parent_ticks)/sizeof(parent_ticks[0]);k++)
        for(unsigned role=0;role<2;role++) for(unsigned phase=0;phase<80;phase++)
            for(unsigned i=0;i<sizeof(fine)/sizeof(fine[0]);i++) {
                reset();live.protection=0xf00;live.reference.role=(uint8_t)role;
                live.reference.local_tick=role?1000:0;
                live.duration_88_ticks=(uint16_t)parent_ticks[k];
                live.duration_92_ticks=8; /* admission must use the larger */
                audio_as_configuration ap[2];
                ap[0]=(audio_as_configuration){.present=7,.format=audio_pcm_16k(10000),
                    .qos={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,
                          .buffer_ms=60,.set_id=1,.group_id=1}};
                ap[1]=ap[0];audio_iob_wire w;
                assert(audio_ws63_pcm_pair(ap)==AUDIO_OK);
                assert(audio_ws63_pcm_proposal(ap,(uint8_t)role,0x123456,3200+phase,&w)==AUDIO_OK);
                assert(audio_ws63_pcm_peer_supported(ap,(uint8_t)role,&w));
                /* Fine delay probes the private translate boundary; nonzero
                 * delay is deliberately not a newly admitted service mode. */
                w.anchor_delay_us=fine[i];
                int64_t start=(int64_t)phase*125+fine[i]-(role?500:0);
                int64_t end=start+6000+(role?500:0);
                if(start<(int64_t)parent_ticks[k]*125+1000 || end>9500)
                    secure_reject(&w,7,AUDIO_E_RESOURCE);
                else {
                    ws63_native_iob_start_plan p;
                    assert(ws63_native_iob_translate_owned(&w,&live,10000,7,&p)==AUDIO_OK);
                    assert(p.config.event_ticks==48 && p.config.first_offset_ticks==24);
                    assert(p.config.reservation_ticks==(role?52:48));
                    int64_t installed=(int64_t)p.legacy[17]*125+
                        rd16((uint8_t *)p.legacy+72)-(role?1000:0)*125-3200*125;
                    assert(installed==start && installed+p.config.reservation_ticks*125==end);
                }
                assert(!constructed && !binds && !clock_reads);++cases;
            }
    assert(cases==1920);reset();
}
int main(void)
{
    secure_parent_window();
    for(unsigned role=0;role<2;role++) {
        reset();live.protection=0xf00;live.reference.role=(uint8_t)role;
        live.reference.local_tick=role?1000:0;
        audio_as_configuration ap[2];
        ap[0]=(audio_as_configuration){.present=7,.format=audio_pcm_16k(10000),
            .qos={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=60,.set_id=1,.group_id=1}};
        ap[1]=ap[0];audio_iob_wire w,peer;
        assert(audio_ws63_pcm_proposal(ap,(uint8_t)role,0x123456,3220,&w)==AUDIO_OK);
        assert(w.group_interval==80 && w.event_interval==48 && w.first_max_time==24 && w.second_max_time==24);
        uint8_t bytes[AUDIO_IOB_WIRE_MAX];size_t n=0;
        assert(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&w,bytes,sizeof(bytes),&n)==AUDIO_OK);
        assert(audio_iob_wire_decode(AUDIO_IOB_ESTABLISH,bytes,n,&peer)==AUDIO_OK);
        assert(audio_ws63_pcm_peer_supported(ap,(uint8_t)role,&peer));
        ws63_native_iob_start_plan p;
        assert(ws63_native_iob_translate_owned(&peer,&live,10000,7,&p)==AUDIO_OK);
        assert(p.config.crypto_epoch==7 && p.config.group_ticks==80 && p.config.event_ticks==48);
        assert(p.config.first_offset_ticks==24 && p.config.reservation_ticks==(role?52:48));
        assert(p.plan.tx.storage_bytes==331 && p.plan.rx.storage_bytes==331);
        assert(p.plan.tx.max_frame_us==2875 && p.plan.occupied_us==6000);
        assert(ws63_native_iob_translate(&peer,&live,10000,&p)==AUDIO_E_SECURITY);
        secure_reject(&peer,0,AUDIO_E_SECURITY);
        peer.first_max_time=peer.second_max_time=23;peer.event_interval=46;
        assert(!audio_ws63_pcm_peer_supported(ap,(uint8_t)role,&peer));
        secure_reject(&peer,7,AUDIO_E_UNSUPPORTED);peer=w;
        live.map_pending=1;secure_reject(&peer,7,AUDIO_E_BUSY);live.map_pending=0;
        live.protection=0x300;secure_reject(&peer,7,AUDIO_E_SECURITY);live.protection=0xf00;
        peer.instant=role?3219:3215;secure_reject(&peer,7,AUDIO_E_RESOURCE);peer=w;
        ws63_native_iob_build build;
        assert(ws63_native_iob_start_owned(&peer,&live,7,&build)==AUDIO_OK && build.installed);
        for(unsigned i=0;i<2;i++) {
            ap[i].format=audio_pcm_16k(20000);ap[i].qos.interval_us=20000;ap[i].qos.maximum_sdu=640;
        }
        assert(audio_ws63_pcm_pair(ap)==AUDIO_E_UNSUPPORTED);
    }
    puts("Secure profile/wire/epoch/MIC/parent-budget model only; no key agreement or RF acceptance");return 0;
}
