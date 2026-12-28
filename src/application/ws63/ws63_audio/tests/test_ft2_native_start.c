/* Translation and first-map publication with a stub LM and clock.
 * The real SED readback belongs to test_native_config_ft2.c. */
#include "ws63_native_iob_start.h"
#include "ws63_native_iob.h"
#include "ws63_native_clock.h"
#include "audio_ws63_profile.h"
#include "audio_iob_syncword.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

enum { pid=14, instant=3240, generation=11, epoch=7 };
static const uint8_t centres[10]={0xaa,0xaa,0x4a,0x55,0x55,0x55,0x55,0x55,0x55,0x05};
static unsigned irq,guards,reject,changed,constructs,binds;
static ws63_iob_parent parent;

unsigned int osal_irq_lock(void) { return irq++; }
void osal_irq_restore(unsigned int key) { assert(key+1==irq);irq=key; }
int osal_in_interrupt(void) { return 0; }
uint64_t uapi_tcxo_get_us(void) { return 10000; }
audio_result ws63_native_clock_latch(uint32_t *tick)
{ assert(irq);*tick=100;return AUDIO_OK; }
audio_result ws63_native_llcp_parent_validate(const ws63_iob_parent *p,audio_radio_reference *ref)
{ assert(irq && p==&parent);*ref=p->reference;return AUDIO_OK; }
audio_result ws63_native_llcp_first_map(uint16_t acb,uint32_t gen,audio_radio_instant begin,
    uint32_t span,ws63_first_map *out)
{
    assert(irq && acb==1 && gen==generation && begin.coarse==4235 && begin.fine_us==124 && span==3500);
    *out=(ws63_first_map){.generation=gen,.acb=acb,.valid=1,.head_revision=1,.revision=1,
        .instant=80,.span_us=span,.local_begin=begin,.reference_sequence=2};
    memcpy(out->sed_map,parent.sed_map,10);
    if(guards+1==changed)out->sed_map[0]^=1u; /* The child projection remains identical. */
    return AUDIO_OK;
}
audio_result ws63_vendor_first_guard(uint16_t acb,uint32_t gen,uint32_t ep,
    const audio_iob_wire *w,const ws63_first_map *m)
{
    assert(irq && acb==1 && gen==generation && ep==epoch && m->valid && m->acb==acb);
    assert(w->instant==instant && w->first_id==pid && w->second_id==pid && w->receiver_order==1);
    assert(w->first_frame==1 && w->second_frame==1 && w->first_crc==0x123456 && w->second_crc==0x123456);
    return ++guards==reject?AUDIO_E_STALE:AUDIO_OK;
}
audio_result ws63_native_iob_bind(uint16_t handle,uint16_t acb,uint32_t logical,uint32_t gen)
{
    assert(irq && handle==3 && acb==1 && gen==generation && logical==pid && guards==2);
    ++binds;return AUDIO_OK;
}
audio_result ws63_native_iob_unbind(uint16_t handle)
{ (void)handle;assert(0);return AUDIO_E_STATE; }
audio_result ws63_native_iob_start_configured(const void *legacy,const ws63_native_iob_config *cfg,
    ws63_native_iob_build *out)
{
    const uint8_t *b=legacy;
    assert(!irq && guards==1 && cfg->guard && cfg->role==1 && cfg->crypto_epoch==epoch);
    assert(cfg->phy_profile==WS63_IOB_PHY_FT2_2M_MCS6 && cfg->shared_pid==pid && cfg->first_map.valid);
    assert(!memcmp(cfg->first_map.sed_map,parent.sed_map,10) && !memcmp(cfg->sed_map,centres,10));
    assert(!memcmp(b+50,centres,10) && b[60]==1 && b[72]==124 && b[73]==0);
    ++constructs;
    *out=(ws63_native_iob_build){.handle=3,.generation=generation};
    unsigned int key=osal_irq_lock();
    audio_result r=cfg->guard(cfg->guard_user,3,0);
    if(r==AUDIO_OK) {
        out->installed=out->scheduler_called=1;
        r=cfg->guard(cfg->guard_user,3,1);
        if(r!=AUDIO_OK)out->retained=1;
    }
    osal_irq_restore(key);out->admission=r;
    return out->retained?AUDIO_E_STATE:r;
}
static void rejected(audio_iob_wire w)
{
    ws63_native_iob_start_plan plan;
    unsigned char saved[sizeof(plan)];
    memset(&plan,0xa5,sizeof(plan));memcpy(saved,&plan,sizeof(plan));
    assert(ws63_native_iob_translate_owned(&w,&parent,10000,epoch,&plan)!=AUDIO_OK);
    assert(!memcmp(saved,&plan,sizeof(plan)) && !guards && !constructs);
}
int main(void)
{
    parent=(ws63_iob_parent){.acb=1,.protection=0xf00,.timeout_native=500,
        .duration_88_ticks=8,.duration_92_ticks=8,
        .reference={.generation=generation,.sequence=2,.interval_ticks=80,.observed_us=10000,
            .role=1,.local_tick=1000,.local_fine_us=124}};
    memset(parent.sed_map,0xff,10);parent.sed_map[9]=15;
    audio_as_configuration ap[2];
    ap[0]=(audio_as_configuration){.present=AUDIO_AS_CONFIGURED,.format=audio_pcm_16k(10000),
        .qos={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=AUDIO_WS63_BUFFER_MS,
            .set_id=1,.group_id=1}};
    ap[1]=ap[0];
    audio_iob_wire w;
    assert(audio_iob_syncword_validate(pid,0)==AUDIO_E_DATA && audio_iob_syncword_validate(pid,1)==AUDIO_OK);
    assert(audio_ws63_pcm_proposal(ap,1,pid,instant,&w)==AUDIO_OK);
    w.first_crc=w.second_crc=0x123456;
    ws63_native_iob_start_plan plan;ws63_native_iob_build out;
    assert(ws63_native_iob_translate(&w,&parent,10000,&plan)==AUDIO_E_SECURITY);
#if WS63_AUDIO_VENDOR_FT2_PILOT!=0 || !defined(WS63_AUDIO_VENDOR_FT2_GAP_US)
    rejected(w);
    assert(ws63_native_iob_start_into(&w,&parent,epoch,&plan,&out)==AUDIO_E_UNSUPPORTED);
    assert(!irq && !constructs && !guards && !binds);
    puts("FT2 P2 or unbound model blocked before construction");
#else
    assert(ws63_native_iob_translate_owned(&w,&parent,10000,epoch,&plan)==AUDIO_OK);
    assert(!plan.plan.local_first && plan.plan.tx.feedback==7 && plan.plan.rx.feedback==26);
    assert(plan.config.role==1 && plan.config.phy_profile==WS63_IOB_PHY_FT2_2M_MCS6);
    assert(plan.config.first_offset_ticks==11 && plan.config.event_ticks==22 &&
        plan.config.reservation_ticks==26 && plan.config.group_ticks==80 && plan.plan.occupied_us==2750);
    assert(plan.phase_us==5000 && plan.legacy[0]==instant && plan.legacy[17]==4236);
    assert(!memcmp(plan.config.sed_map,centres,10));
    audio_radio_reference old=parent.reference;
    parent.reference.role=0;parent.reference.local_tick=0;parent.reference.local_fine_us=0;
    rejected(w);parent.reference=old;
    audio_iob_wire bad=w;bad.receiver_order=0;rejected(bad);
    bad=w;bad.second_crc|=1u<<24;rejected(bad);
    bad=w;bad.first_crc=bad.second_crc=0x1000000;rejected(bad);
    bad=w;bad.first_id=bad.second_id=0xffffff;rejected(bad);
    bad=w;bad.first_max_time=bad.second_max_time=12;bad.event_interval=24;rejected(bad);
    /* A valid base GFSK1M proposal must not fall through to the stock T installer. */
    bad=w;bad.first_id=bad.second_id=0x123456;bad.first_frame=bad.second_frame=0;
    bad.first_bw=bad.second_bw=0;bad.first_pilot=bad.second_pilot=3;
    bad.first_max_time=bad.second_max_time=24;bad.event_interval=48;bad.instant=3220;rejected(bad);
    for(unsigned phase=0;phase<80;++phase) {
        bad=w;bad.instant=3200+phase;
        audio_result r=ws63_native_iob_translate_owned(&bad,&parent,10000,epoch,&plan);
        assert(r==(phase>=20 && phase<=54?AUDIO_OK:AUDIO_E_RESOURCE));
    }
    for(unsigned fail=0;fail<5;++fail) {
        guards=constructs=binds=0;reject=fail==4?0:fail;changed=fail==4?2u:0u;
        audio_result r=ws63_native_iob_start_into(&w,&parent,epoch,&plan,&out);
        assert(!irq && !plan.config.guard && !plan.config.guard_user);
        if(!fail)assert(r==AUDIO_OK && constructs==1 && guards==3 && binds==1 && out.installed);
        if(fail==1)assert(r==AUDIO_E_STALE && !constructs && !binds && guards==1);
        if(fail==2 || fail==4)assert(r==AUDIO_E_STALE && constructs==1 && guards==2 && !binds &&
            !out.scheduler_called && !out.retained && out.publication.reason==WS63_REFERENCE_FIRST_MAP);
        if(fail==3)assert(r==AUDIO_E_STATE && constructs==1 && guards==3 && binds==1 &&
            out.retained && out.scheduler_called && out.admission==AUDIO_E_STALE);
    }
    puts("FT2 T translation, owner and map model only");
#endif
    return 0;
}
