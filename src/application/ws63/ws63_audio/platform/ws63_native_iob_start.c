#include "ws63_native_iob_start.h"
#include "ws63_native_iob.h"
#include "ws63_native_clock.h"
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
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    audio_iob_service_timing timing;
    audio_result timing_result=audio_ws63_pcm_periodic_timing(w,&timing);
    if(timing_result!=AUDIO_OK)return timing_result;
    if(w->anchor_delay_us!=timing.anchor_us || w->reference_delay_us!=timing.reference_us)return AUDIO_E_UNSUPPORTED;
#elif defined(WS63_AUDIO_PCM_SERVICE_TIMING)
    /* Exact isolated software collection/r1 policy; not an RF start offset
     * or a verified clock bound. Keep the default rejection unchanged. */
    if(w->anchor_delay_us!=AUDIO_WS63_SERVICE_ANCHOR_US ||
       w->reference_delay_us!=AUDIO_WS63_SERVICE_REFERENCE_US)return AUDIO_E_UNSUPPORTED;
#else
    if(w->anchor_delay_us || w->reference_delay_us)return AUDIO_E_UNSUPPORTED;
#endif
    uint32_t parent_ticks=parent->duration_88_ticks>parent->duration_92_ticks?
        parent->duration_88_ticks:parent->duration_92_ticks;
    /* Generic/diagnostic native capacity stays distinct from the service profile.
     * Formal service proposals are selected and matched by audio_ws63_profile. */
    audio_iob_limits limits={.airtime=audio_ws63_radio_airtime,.max_sdu=AUDIO_MAX_SDU,
        .max_pdu=AUDIO_MAX_SDU+7u,
        .buffer_bytes=AUDIO_WS63_NATIVE_BUFFER_BEFORE_MIC+AUDIO_WS63_MIC_BYTES,.mic_bytes=AUDIO_WS63_MIC_BYTES,
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
        /* Conservative complete-PDU capacity includes the BODY and outer
         * model extent; native owned copy still checks actual BODY+MIC. */
        .buffer_layout=AUDIO_IOB_BUFFER_COMPLETE_PDU,
#else
        .buffer_layout=AUDIO_IOB_BUFFER_SINGLE_SDU,
#endif
        .frame_mask=AUDIO_WS63_RADIO_FRAME_MASK,.bandwidth_mask=AUDIO_WS63_RADIO_BW_MASK,
        .pilot_mask=AUDIO_WS63_RADIO_PILOT_MASK,.crc_mask=1,.parent_reserved_us=parent_ticks*125u,
        .guard_us=AUDIO_WS63_GUARD_BEFORE_US+AUDIO_WS63_GUARD_AFTER_US};
    ws63_native_iob_start_plan p={0};
    audio_result result=audio_iob_plan_build(w,r->role,r,r->generation,now,&limits,&p.plan);
    if(result!=AUDIO_OK) return result;
    const audio_iob_wire *v=&p.plan.negotiated;
    audio_ws63_radio_kind tx_radio,rx_radio;
    result=audio_ws63_radio_resolve(&p.plan.tx,&tx_radio);if(result!=AUDIO_OK)return result;
    result=audio_ws63_radio_resolve(&p.plan.rx,&rx_radio);if(result!=AUDIO_OK)return result;
    /* The present installer has ONE symmetric PHY association. Different
     * individually legal directions must not silently share a compile-time
     * PHY. Reject before exact parent-phase admission or installation. */
    if(tx_radio!=rx_radio)return AUDIO_E_UNSUPPORTED;
#ifdef WS63_AUDIO_VENDOR_FT2
    /* Only the armed FangGe receiver. The catalog also has a base GFSK row.
     * Resolve both directions above, then refuse fallback, a swapped role or
     * another geometry. plan_build checked each PID with its STANDARD frame
     * (1 for FT2). Keep the logical PID for the native owner, never a derived
     * frame-0 sequence or a truncated physical PSK synchronization word. */
#if WS63_AUDIO_VENDOR_FT2_PILOT!=0 || !defined(WS63_AUDIO_VENDOR_FT2_GAP_US)
    return AUDIO_E_UNSUPPORTED;
#endif
    if(tx_radio!=AUDIO_WS63_RADIO_FT2_2M_MCS6 || r->role!=1 || p.plan.local_first ||
       !v->first_id || ((v->first_crc|v->second_crc)&0xff000000u) ||
       v->first_sdu!=AUDIO_WS63_PCM_BYTES || v->second_sdu!=AUDIO_WS63_PCM_BYTES ||
       v->first_max_time!=AUDIO_WS63_FT2_SLOT_TICKS || v->second_max_time!=AUDIO_WS63_FT2_SLOT_TICKS ||
       v->event_interval!=2u*AUDIO_WS63_FT2_SLOT_TICKS || v->events!=1 || v->group_interval!=80)
        return AUDIO_E_UNSUPPORTED;
#else
    /* The private GFSK2M installer is CRC24-only. The standard plan exposes
     * CRC24 masked to 24 bits, so compare the negotiated inputs here before
     * a wider vendor seed could be mistaken for an equivalent CRC24 seed. */
    if(tx_radio==AUDIO_WS63_RADIO_GFSK2M && ((v->first_crc|v->second_crc)&0xff000000u))
        return AUDIO_E_UNSUPPORTED;
#endif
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
    uint32_t advance=r->role?AUDIO_WS63_T_ADVANCE_TICKS:0u;
    /* T's actual reservation begins500us before the negotiated instant.
     * Keep the front guard before that start, not inside the acquisition
     * window. Its longer reservation ends at the same nominal event end. */
    audio_iob_parent_window window={.group_ticks=p.plan.group_ticks,.parent_ticks=(uint16_t)r->interval_ticks,
        .parent_busy_ticks=(uint16_t)parent_ticks,.advance_ticks=(uint16_t)advance,
        .phase_us=p.phase_us,.occupied_us=p.plan.occupied_us,
        .before_us=AUDIO_WS63_GUARD_BEFORE_US,.after_us=AUDIO_WS63_GUARD_AFTER_US};
    audio_iob_parent_budget budget;result=audio_iob_parent_measure(&window,&budget);
    if(result!=AUDIO_OK)return result;
#ifdef WS63_AUDIO_VENDOR_FT2
    const uint8_t phy=WS63_IOB_PHY_FT2_2M_MCS6;
#else
    uint8_t phy=WS63_IOB_PHY_GFSK1M;
    if(tx_radio==AUDIO_WS63_RADIO_PSK4M_MCS10)phy=WS63_IOB_PHY_PSK4M_MCS10;
    else if(tx_radio==AUDIO_WS63_RADIO_GFSK2M)phy=WS63_IOB_PHY_GFSK2M;
#endif
    p.config=(ws63_native_iob_config){.generation=r->generation,.crypto_epoch=crypto_epoch,.shared_pid=v->first_id,
        .shared_crc24=p.plan.tx.crc_initial,.group_ticks=p.plan.group_ticks,
        .event_ticks=p.plan.event_ticks,.first_offset_ticks=(uint16_t)v->first_max_time,
        .reservation_ticks=budget.reservation_ticks,.event_count=p.plan.events,.role=r->role,.map_valid=1,
        .follow_parent=1,.parent_acb=parent->acb,.phy_profile=phy};
    result=ws63_iob_child_map(&p.config,parent->sed_map,p.config.sed_map);
    if(result!=AUDIO_OK)return result;
    uint8_t *legacy=(uint8_t *)p.legacy;
    /* This legacy field is a radio start. Nonzero standard synchronization
     * delays require a real SDU timing implementation, never shifting radio
     * start to impersonate delivery. +4 remains zero; T fine mapping is kept. */
    put32(legacy,v->instant);
    put16(legacy+9,p.config.group_ticks);put32(legacy+38,p.config.shared_crc24);
    put16(legacy+48,parent->timeout_native);memcpy(legacy+50,p.config.sed_map,10);
    legacy[60]=r->role;legacy[61]=parent->address_type;memcpy(legacy+62,parent->peer,6);
    put32(legacy+68,(p.plan.anchor.coarse-advance)&AUDIO_RADIO_MASK);
    put16(legacy+72,p.plan.anchor.fine_us);
    *out=p;return AUDIO_OK;
}

audio_result ws63_native_iob_translate(const audio_iob_wire *w,const ws63_iob_parent *p,
    uint64_t now,ws63_native_iob_start_plan *out)
{ return ws63_native_iob_translate_owned(w,p,now,0,out); }

typedef struct { const ws63_iob_parent *parent;ws63_native_iob_start_plan *plan;
    ws63_native_iob_build *out;uint8_t bound; } startup;
static __attribute__((noinline)) audio_result first_map_capture(const startup *s,ws63_first_map *out)
{
    const ws63_native_iob_start_plan *p=s->plan;
    audio_radio_instant begin={(p->legacy[17]-1u)&AUDIO_RADIO_MASK,p->plan.anchor.fine_us};
    audio_result result=ws63_native_llcp_first_map(s->parent->acb,p->config.generation,begin,
        (uint32_t)p->config.reservation_ticks*125u+250u,out);
#ifdef WS63_AUDIO_VENDOR_INSTALL
#ifdef WS63_AUDIO_VENDOR_FT2
    /* No generic first-map path in the stock FT2 image. Check the same
     * B0/B2 owner before construction and on both sides of publication. */
    if(result==AUDIO_OK)
#else
    if(result==AUDIO_OK && p->config.phy_profile==WS63_IOB_PHY_GFSK2M)
#endif
        result=ws63_vendor_first_guard(s->parent->acb,p->config.generation,p->config.crypto_epoch,
            &p->plan.negotiated,out);
#endif
    return result;
}
static __attribute__((noinline)) audio_result first_map_validate(const startup *s)
{
    ws63_first_map now;audio_result r=first_map_capture(s,&now);
    const ws63_first_map *accepted=&s->plan->config.first_map;
    if(r!=AUDIO_OK)return r;
    if(!accepted->valid || now.generation!=accepted->generation || now.acb!=accepted->acb ||
       now.head_revision!=accepted->head_revision || now.revision!=accepted->revision ||
       now.instant!=accepted->instant || now.span_us!=accepted->span_us ||
       now.local_begin.coarse!=accepted->local_begin.coarse || now.local_begin.fine_us!=accepted->local_begin.fine_us ||
       memcmp(now.sed_map,accepted->sed_map,10))return AUDIO_E_STALE;
    return AUDIO_OK;
}
static audio_result reference_check(const startup *s,ws63_iob_reference_precheck *o)
{
    *o=(ws63_iob_reference_precheck){.expected_reference=s->parent->reference.sequence,
        .expected_coarse=s->plan->plan.anchor.coarse,.expected_fine=s->plan->plan.anchor.fine_us,
        .reason=WS63_REFERENCE_PARENT};
    audio_radio_reference current;
    audio_result r=ws63_native_llcp_parent_validate(s->parent,&current);
    if(r==AUDIO_OK) {
        o->current_reference=current.sequence;o->reason=WS63_REFERENCE_ROLLBACK;
        if(current.sequence<s->parent->reference.sequence)r=AUDIO_E_STALE;
        else {
            o->reason=WS63_REFERENCE_PROJECT;audio_radio_instant projected;
            r=audio_radio_project(&current,s->parent->reference.generation,uapi_tcxo_get_us(),
                s->plan->plan.negotiated.instant,0,&projected);
            if(r==AUDIO_E_ARGUMENT)r=AUDIO_E_STALE;
            if(r==AUDIO_OK) {
                o->projected_coarse=projected.coarse;o->projected_fine=projected.fine_us;
                o->reason=WS63_REFERENCE_MAPPING;
                if(projected.coarse!=o->expected_coarse || projected.fine_us!=o->expected_fine)r=AUDIO_E_STALE;
            }
        }
    }
    if(r==AUDIO_OK)o->reason=WS63_REFERENCE_OK;
    o->result=r;return r;
}
static audio_result native_start_admit(void *user,uint16_t handle,int published)
{
    startup *s=user;
    ws63_iob_publication_observation *o=&s->out->publication;
    ++o->checks;o->published=(uint8_t)published;o->stage=WS63_PUBLISH_PARENT;
    o->expected_reference=s->parent->reference.sequence;
    o->current_reference=o->clock=o->lead=0;o->anchor=s->plan->legacy[17];
    o->expected_coarse=s->plan->plan.anchor.coarse;o->expected_fine=s->plan->plan.anchor.fine_us;
    o->projected_coarse=0;o->projected_fine=0;
    /* A normal parent observation advances its cache version. Revalidate the
     * exact accepted instant against that fresh association; equality of a
     * cache sequence is not the timing/resource invariant. Never change the
     * negotiated wire instant or installed local anchor to make it pass.
     * Ownership/geometry/maps were checked above; age/generation/role/clock
     * association and both future endpoints are checked by project(). */
    ws63_iob_reference_precheck checked;
    audio_result result=reference_check(s,&checked);
    o->reason=checked.reason;o->current_reference=checked.current_reference;
    o->projected_coarse=checked.projected_coarse;o->projected_fine=checked.projected_fine;
    if(checked.reason!=WS63_REFERENCE_PARENT)o->stage=WS63_PUBLISH_REFERENCE;
    if(result!=AUDIO_OK)return result;
    o->stage=WS63_PUBLISH_MAP;
    result=first_map_validate(s);
    if(result!=AUDIO_OK){o->reason=WS63_REFERENCE_FIRST_MAP;return result;}
    o->stage=WS63_PUBLISH_CLOCK;
    uint32_t tick;result=ws63_native_clock_latch(&tick);if(result!=AUDIO_OK) return result;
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
audio_result ws63_native_iob_start_into(const audio_iob_wire *wire,
    const ws63_iob_parent *parent,uint32_t crypto_epoch,ws63_native_iob_start_plan *plan,ws63_native_iob_build *out)
{
    if(!out) return AUDIO_E_ARGUMENT;
    *out=(ws63_native_iob_build){.handle=UINT16_MAX,.native_status=-1};
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(!plan)return AUDIO_E_ARGUMENT;
    audio_result r=ws63_native_iob_translate_owned(wire,parent,uapi_tcxo_get_us(),crypto_epoch,plan);
    if(r!=AUDIO_OK) return r;
    out->generation=plan->config.generation;
    startup s={.parent=parent,.plan=plan,.out=out};
    ws63_iob_reference_precheck checked;
    ws63_first_map first;
    unsigned key=osal_irq_lock();
    r=reference_check(&s,&checked);
    if(r==AUDIO_OK) {
        r=first_map_capture(&s,&first);
        if(r==AUDIO_OK)r=ws63_iob_child_map(&plan->config,first.sed_map,plan->config.sed_map);
        if(r!=AUDIO_OK){checked.reason=WS63_REFERENCE_FIRST_MAP;checked.result=r;}
    }
    osal_irq_restore(key);
    if(r!=AUDIO_OK) {
        out->generation=plan->config.generation;out->admission=r;
        out->precheck=checked;return r;
    }
    plan->config.first_map=first;
    memcpy((uint8_t *)plan->legacy+50,plan->config.sed_map,10);
    /* A fresh parent snapshot was already available here before construction.
     * Reproject it BEFORE consuming any child key/IV identity. If the mapping
     * moved, let the existing owner retry with a fresh full plan, SAME wire
     * instant and original deadline. Never retry a consumed crypto identity. */
    plan->config.guard=native_start_admit;plan->config.guard_user=&s;
    r=ws63_native_iob_start_configured(plan->legacy,&plan->config,out);
    /* The construction hook borrowed this stack frame only for this call. */
    plan->config.guard=NULL;plan->config.guard_user=NULL;
    out->precheck=checked;
    if(r!=AUDIO_OK && s.bound && !out->retained) {
        audio_result detached=ws63_native_iob_unbind(out->handle);
        if(detached!=AUDIO_OK) { out->retained=1;return AUDIO_E_STATE; }
    }
    return r;
}
audio_result ws63_native_iob_start_owned(const audio_iob_wire *wire,
    const ws63_iob_parent *parent,uint32_t crypto_epoch,ws63_native_iob_build *out)
{
    ws63_native_iob_start_plan plan;
    return ws63_native_iob_start_into(wire,parent,crypto_epoch,&plan,out);
}

audio_result ws63_native_iob_start_negotiated(const audio_iob_wire *w,
    const ws63_iob_parent *p,ws63_native_iob_build *out)
{ return ws63_native_iob_start_owned(w,p,0,out); }
