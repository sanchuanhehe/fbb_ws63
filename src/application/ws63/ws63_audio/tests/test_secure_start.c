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
int main(void)
{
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
