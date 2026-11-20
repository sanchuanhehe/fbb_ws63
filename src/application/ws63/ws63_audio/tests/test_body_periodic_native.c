/* Actual profile + native translator/start boundary, old constructor fixture. */
#define main retained_native_models
#include "test_native_start.c"
#undef main
int main(void)
{
    unsigned accepted=0,rejected_count=0;
    for(unsigned role=0;role<2;role++)for(unsigned phase=0;phase<80;phase++) {
        reset();live.reference.role=(uint8_t)role;live.reference.local_tick=role?1000:0;
        uint32_t crypto=0;
#ifdef WS63_AUDIO_PCM_SECURE
        live.protection=0xf00;crypto=7;
#endif
        audio_as_configuration ap[2];
        ap[0]=(audio_as_configuration){.present=7,.format=audio_pcm_16k(10000),
            .qos={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=60,.set_id=1,.group_id=1}};
        ap[1]=ap[0];audio_iob_wire w;
        assert(audio_ws63_pcm_proposal(ap,(uint8_t)role,0x123456,3200+phase,&w)==AUDIO_OK);
        assert(w.reference_delay_us==(AUDIO_WS63_PERIODIC_HOST_US==2000?6500u:AUDIO_WS63_MIC_BYTES?7125u:7375u) && w.anchor_delay_us!=8000 && audio_ws63_pcm_peer_supported(ap,(uint8_t)role,&w));
        ws63_native_iob_start_plan p,before;memset(&before,0xa5,sizeof(before));p=before;
        audio_result r=ws63_native_iob_translate_owned(&w,&live,10000,crypto,&p);
        unsigned duration=w.event_interval*125u;
        int64_t start=(int64_t)phase*125-(role?500:0),end=start+duration+(role?500:0);
        if(start<2000 || end>9500) {assert(r==AUDIO_E_RESOURCE && !memcmp(&p,&before,sizeof(p)));rejected_count++;continue;}
        assert(r==AUDIO_OK && rd32((uint8_t *)p.legacy+4)==0 && p.plan.reference_delay_us==w.reference_delay_us &&
            p.config.group_ticks==80 && p.config.event_ticks==w.event_interval && p.plan.tx.buffer_bytes==327+AUDIO_WS63_MIC_BYTES);
#ifdef WS63_AUDIO_PCM_BODY_PSK4M
        assert(p.config.phy_profile==WS63_IOB_PHY_PSK4M_MCS10 && p.config.first_offset_ticks==4 &&
            p.config.event_ticks==8 && p.plan.tx.frame==1 && p.plan.rx.frame==1 &&
            w.anchor_delay_us==3125 && w.reference_delay_us==6500);
#else
        assert(p.config.phy_profile==WS63_IOB_PHY_GFSK1M);
#endif
        ++accepted;
        audio_iob_wire bad=w;++bad.anchor_delay_us;p=before;
        assert(ws63_native_iob_translate_owned(&bad,&live,10000,crypto,&p)==AUDIO_E_UNSUPPORTED && !memcmp(&p,&before,sizeof(p)));
        live.map_pending=1;assert(ws63_native_iob_translate_owned(&w,&live,10000,crypto,&p)==AUDIO_E_BUSY);live.map_pending=0;
    }
    assert(accepted && rejected_count && !constructed && !binds);
    for(unsigned role=0;role<2;role++) {
        reset();live.reference.role=(uint8_t)role;live.reference.local_tick=role?1000:0;
        uint32_t crypto=0;
#ifdef WS63_AUDIO_PCM_SECURE
        live.protection=0xf00;crypto=7;
#endif
        audio_as_configuration ap[2];ap[0]=(audio_as_configuration){.present=7,.format=audio_pcm_16k(10000),
            .qos={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=60,.set_id=1,.group_id=1}};
        ap[1]=ap[0];audio_iob_wire w;assert(audio_ws63_pcm_proposal(ap,(uint8_t)role,0x123456,3220,&w)==AUDIO_OK);
        ws63_native_iob_start_plan plan;ws63_native_iob_build out;
        assert(ws63_native_iob_start_into(&w,&live,crypto,&plan,&out)==AUDIO_OK && out.installed && out.scheduler_called &&
            constructed==1 && binds==1 && !irq && rd32((uint8_t *)plan.legacy+4)==0 &&
            plan.plan.negotiated.anchor_delay_us==w.anchor_delay_us && plan.plan.reference_delay_us==w.reference_delay_us);
    }
    printf("ACTUAL_PERIODIC_NATIVE_TRANSLATOR mic_query=%u phases=%u admitted=%u resource_rejected=%u guarded_constructor=2; constructor/map/clock fixtures, no hardware installation/readback proof\n",
        AUDIO_WS63_MIC_BYTES,accepted+rejected_count,accepted,rejected_count);return 0;
}
