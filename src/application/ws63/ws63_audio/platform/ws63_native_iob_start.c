#include "ws63_native_iob_start.h"
#include "ws63_native_iob.h"
#include "audio_iob_airtime.h"
#include "audio_iob_budget.h"
#include "audio_ws63_profile.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <string.h>

static void put16(uint8_t *p,uint16_t v) { p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8); }
static void put32(uint8_t *p,uint32_t v) { put16(p,(uint16_t)v);put16(p+2,(uint16_t)(v>>16)); }

audio_result ws63_native_iob_translate_owned(const audio_iob_wire *w,const ws63_iob_parent *parent,
    uint64_t now,uint32_t crypto_epoch,ws63_native_iob_start_plan *out)
{
    if(!w || !parent || !out) return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_PCM_SECURE
    if(!crypto_epoch || parent->protection!=0xf00u)return AUDIO_E_SECURITY;
#else
    if(crypto_epoch || parent->protection)return AUDIO_E_SECURITY;
#endif
    if(parent->map_pending) return AUDIO_E_BUSY;
    const audio_radio_reference *r=&parent->reference;
    if(!r->interval_ticks || r->interval_ticks>65535u || !parent->timeout_native || parent->address_type>1 || !parent->duration_88_ticks ||
       !parent->duration_92_ticks || parent->duration_88_ticks>r->interval_ticks ||
       parent->duration_92_ticks>r->interval_ticks || (parent->sed_map[9]&0xf0u)) return AUDIO_E_DATA;
    unsigned any=0;for(unsigned n=0;n<10;n++) any|=parent->sed_map[n];
    if(!any) return AUDIO_E_DATA;
    /* Static implementation gap, independent of the current parent window.
     * Reject before resource admission, with encoded widths still checked. */
    if(w->anchor_delay_us>0xffffffu || w->reference_delay_us>0xffffffu)return AUDIO_E_DATA;
    if(w->anchor_delay_us || w->reference_delay_us)return AUDIO_E_UNSUPPORTED;
    uint32_t parent_ticks=parent->duration_88_ticks>parent->duration_92_ticks?
        parent->duration_88_ticks:parent->duration_92_ticks;
    /* Generic/diagnostic native capacity stays distinct from the service profile.
     * Formal service proposals are selected and matched by audio_ws63_profile. */
    audio_iob_limits limits={.airtime=audio_iob_gfsk_airtime,.max_sdu=AUDIO_MAX_SDU,
        .max_pdu=AUDIO_MAX_SDU+7u,.buffer_bytes=AUDIO_MAX_SDU+7u+AUDIO_WS63_MIC_BYTES,.mic_bytes=AUDIO_WS63_MIC_BYTES,.frame_mask=1,
        .bandwidth_mask=1,.pilot_mask=8,.crc_mask=1,.parent_reserved_us=parent_ticks*125u,.guard_us=AUDIO_WS63_GUARD_BEFORE_US+AUDIO_WS63_GUARD_AFTER_US};
#ifdef WS63_AUDIO_PCM_PSK4M
    audio_iob_psk2_mode mode={1,10};
    limits.airtime=audio_iob_psk2_airtime;limits.user=&mode;
    limits.frame_mask=2;limits.bandwidth_mask=4;limits.pilot_mask=4;
#endif
    ws63_native_iob_start_plan p={0};
    audio_result result=audio_iob_plan_build(w,r->role,r,r->generation,now,&limits,&p.plan);
    if(result!=AUDIO_OK) return result;
    const audio_iob_wire *v=&p.plan.negotiated;
    /* Native consumers have only one syncword/CRC, fixed G-first order and
     *125us gaps. Reject rather than silently erase negotiated differences. */
    if(v->receiver_order!=1 || v->first_id!=v->second_id ||
       p.plan.tx.crc_initial!=p.plan.rx.crc_initial || v->intra_us!=AUDIO_WS63_GAP_US || v->inter_us!=AUDIO_WS63_GAP_US ||
       v->first_new_packets!=1 || v->second_new_packets!=1 || v->first_flush!=1 || v->second_flush!=1 ||
       v->first_feedback!=26 || v->second_feedback!=7) return AUDIO_E_UNSUPPORTED;
    /* Phase against the live parent anchor, including modular30bit wrap.
     * Require the WHOLE reservation to fit between successive parent events,
     * not merely sum durations over a20ms group containing two10ms parents. */
    uint32_t delta=(v->instant-r->remote_tick)&AUDIO_RADIO_MASK;
    p.phase_us=(uint32_t)(((uint64_t)delta*125u)%((uint64_t)r->interval_ticks*125u));
    uint32_t advance=r->role?4u:0u;
    /* T's actual reservation begins500us before the negotiated instant.
     * Keep the front guard before that start, not inside the acquisition
     * window. Its longer reservation ends at the same nominal event end. */
    audio_iob_parent_window window={.group_ticks=p.plan.group_ticks,.parent_ticks=(uint16_t)r->interval_ticks,
        .parent_busy_ticks=(uint16_t)parent_ticks,.advance_ticks=(uint16_t)advance,
        .phase_us=p.phase_us,.occupied_us=p.plan.occupied_us,
        .before_us=AUDIO_WS63_GUARD_BEFORE_US,.after_us=AUDIO_WS63_GUARD_AFTER_US};
    audio_iob_parent_budget budget;result=audio_iob_parent_measure(&window,&budget);
    if(result!=AUDIO_OK)return result;
    p.config=(ws63_native_iob_config){.generation=r->generation,.crypto_epoch=crypto_epoch,.shared_pid=v->first_id,
        .shared_crc24=p.plan.tx.crc_initial,.group_ticks=p.plan.group_ticks,
        .event_ticks=p.plan.event_ticks,.first_offset_ticks=(uint16_t)v->first_max_time,
        .reservation_ticks=budget.reservation_ticks,.event_count=p.plan.events,.role=r->role,.map_valid=1,
        .follow_parent=1,.parent_acb=parent->acb,.phy_profile=AUDIO_WS63_NATIVE_PHY};
    memcpy(p.config.sed_map,parent->sed_map,10);
    uint8_t *legacy=(uint8_t *)p.legacy;
    /* This legacy field is a radio start. Nonzero standard synchronization
     * delays require a real SDU timing implementation, never shifting radio
     * start to impersonate delivery. +4 remains zero; T fine mapping is kept. */
    put32(legacy,v->instant);
    put16(legacy+9,p.config.group_ticks);put32(legacy+38,p.config.shared_crc24);
    put16(legacy+48,parent->timeout_native);memcpy(legacy+50,parent->sed_map,10);
    legacy[60]=r->role;legacy[61]=parent->address_type;memcpy(legacy+62,parent->peer,6);
    put32(legacy+68,(p.plan.anchor.coarse-advance)&AUDIO_RADIO_MASK);
    put16(legacy+72,p.plan.anchor.fine_us);
    *out=p;return AUDIO_OK;
}

audio_result ws63_native_iob_translate(const audio_iob_wire *w,const ws63_iob_parent *p,
    uint64_t now,ws63_native_iob_start_plan *out)
{ return ws63_native_iob_translate_owned(w,p,now,0,out); }

#ifdef WS63_AUDIO_NATIVE_TEST
extern uint32_t ws63_test_radio_clock_read(void);
extern void ws63_test_radio_clock_write(uint32_t);
#define CLOCK_READ() ws63_test_radio_clock_read()
#define CLOCK_WRITE(v) ws63_test_radio_clock_write(v)
#else
#define CLOCK_READ() (*(volatile uint32_t *)(uintptr_t)0x49001500u)
#define CLOCK_WRITE(v) (*(volatile uint32_t *)(uintptr_t)0x49001500u=(v))
#endif
/* Pinned ROM0x136576 coarse latch transaction, with a bounded busy poll.
 * Never used idle: the publication guard has validated a live parent first.
 * No fine latch, TCXO-to-radio calibration or application latency claim. */
static audio_result radio_now(uint32_t *out)
{
    uint32_t v=CLOCK_READ();if(v&0x80000000u) return AUDIO_E_BUSY;
    CLOCK_WRITE((v&0x7fffffffu)|0x80000000u);
    for(unsigned n=0;n<256;n++) { v=CLOCK_READ();if(!(v&0x80000000u)) { *out=v&AUDIO_RADIO_MASK;return AUDIO_OK; } }
    return AUDIO_E_TIMEOUT;
}
typedef struct { const ws63_iob_parent *parent;ws63_native_iob_start_plan *plan;
    ws63_native_iob_build *out;uint8_t bound; } startup;
static audio_result native_start_admit(void *user,uint16_t handle,int published)
{
    startup *s=user;audio_radio_reference current;
    ws63_iob_publication_observation *o=&s->out->publication;
    ++o->checks;o->published=(uint8_t)published;o->stage=WS63_PUBLISH_PARENT;
    o->expected_reference=s->parent->reference.sequence;
    o->current_reference=o->clock=o->lead=0;o->anchor=s->plan->legacy[17];
    o->expected_coarse=s->plan->plan.anchor.coarse;o->expected_fine=s->plan->plan.anchor.fine_us;
    o->projected_coarse=0;o->projected_fine=0;
    audio_result result=ws63_native_llcp_parent_validate(s->parent,&current);
    if(result!=AUDIO_OK) return result;
    o->stage=WS63_PUBLISH_REFERENCE;o->current_reference=current.sequence;
    if(current.sequence<s->parent->reference.sequence)return AUDIO_E_STALE;
    /* A normal parent observation advances its cache version. Revalidate the
     * exact accepted instant against that fresh association; equality of a
     * cache sequence is not the timing/resource invariant. Never change the
     * negotiated wire instant or installed local anchor to make it pass.
     * Ownership/geometry/maps were checked above; age/generation/role/clock
     * association and both future endpoints are checked by project(). */
    audio_radio_instant projected;
    result=audio_radio_project(&current,s->parent->reference.generation,uapi_tcxo_get_us(),
        s->plan->plan.negotiated.instant,0,&projected);
    if(result!=AUDIO_OK)return result==AUDIO_E_ARGUMENT?AUDIO_E_STALE:result;
    o->projected_coarse=projected.coarse;o->projected_fine=projected.fine_us;
    if(projected.coarse!=s->plan->plan.anchor.coarse || projected.fine_us!=s->plan->plan.anchor.fine_us)
        return AUDIO_E_STALE;
    o->stage=WS63_PUBLISH_CLOCK;
    uint32_t tick;result=radio_now(&tick);if(result!=AUDIO_OK) return result;
    uint32_t anchor=s->plan->legacy[17];
    uint32_t lead=(anchor-tick)&AUDIO_RADIO_MASK;
    o->stage=WS63_PUBLISH_LEAD;o->clock=tick;o->lead=lead;
    if(lead<(published?9u:81u) || lead>AUDIO_RADIO_PROJECTION_MAX_TICKS) return AUDIO_E_STALE;
    if(!published) {
        o->stage=WS63_PUBLISH_BIND;
        result=ws63_native_iob_bind(handle,s->parent->acb,s->plan->config.shared_pid,s->plan->config.generation);
        if(result!=AUDIO_OK) return result;
        s->bound=1;
    }
    o->stage=WS63_PUBLISH_COMPLETE;
    return AUDIO_OK;
}
audio_result ws63_native_iob_start_owned(const audio_iob_wire *wire,
    const ws63_iob_parent *parent,uint32_t crypto_epoch,ws63_native_iob_build *out)
{
    if(!out) return AUDIO_E_ARGUMENT;
    *out=(ws63_native_iob_build){.handle=UINT16_MAX,.native_status=-1};
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    ws63_native_iob_start_plan plan;
    audio_result r=ws63_native_iob_translate_owned(wire,parent,uapi_tcxo_get_us(),crypto_epoch,&plan);
    if(r!=AUDIO_OK) return r;
    audio_radio_reference current;r=ws63_native_llcp_parent_validate(parent,&current);
    if(r!=AUDIO_OK) return r;
    startup s={.parent=parent,.plan=&plan,.out=out};plan.config.guard=native_start_admit;plan.config.guard_user=&s;
    r=ws63_native_iob_start_configured(plan.legacy,&plan.config,out);
    if(r!=AUDIO_OK && s.bound && !out->retained) {
        audio_result detached=ws63_native_iob_unbind(out->handle);
        if(detached!=AUDIO_OK) { out->retained=1;return AUDIO_E_STATE; }
    }
    return r;
}

audio_result ws63_native_iob_start_negotiated(const audio_iob_wire *w,
    const ws63_iob_parent *p,ws63_native_iob_build *out)
{ return ws63_native_iob_start_owned(w,p,0,out); }
