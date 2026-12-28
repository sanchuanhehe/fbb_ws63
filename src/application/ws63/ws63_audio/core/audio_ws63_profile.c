#include "audio_ws63_profile.h"
#include "audio_iob_syncword.h"
#include "audio_radio_time.h"
#include "audio_iob_airtime.h"
#include "audio_iob_budget.h"
#include <string.h>

static const audio_ws63_radio_entry radio_catalog[]={
    {AUDIO_WS63_RADIO_GFSK1M,0,0,3,0},
#ifdef WS63_AUDIO_VENDOR_FT2
    {AUDIO_WS63_RADIO_FT2_2M_MCS6,AUDIO_WS63_FRAME,AUDIO_WS63_BANDWIDTH,AUDIO_WS63_PILOT,0},
#endif
#ifdef WS63_AUDIO_PCM_PSK4M
    {AUDIO_WS63_RADIO_PSK4M_MCS10,1,2,2,0},
#endif
#ifdef WS63_AUDIO_VENDOR_GFSK2M
    {AUDIO_WS63_RADIO_GFSK2M,0,1,3,0},
#endif
};
const audio_ws63_radio_entry *audio_ws63_radio_catalog(size_t *count)
{
    if(!count)return NULL;
    *count=sizeof(radio_catalog)/sizeof(radio_catalog[0]);
    return radio_catalog;
}
audio_result audio_ws63_radio_resolve(const audio_iob_direction *d,audio_ws63_radio_kind *out)
{
    if(!d || !out)return AUDIO_E_ARGUMENT;
    for(size_t i=0;i<sizeof(radio_catalog)/sizeof(radio_catalog[0]);++i) {
        const audio_ws63_radio_entry *m=&radio_catalog[i];
        if(d->frame==m->frame && d->bandwidth==m->bandwidth && d->pilot==m->pilot && d->crc_type==m->crc_type) {
            *out=(audio_ws63_radio_kind)m->kind;
            return AUDIO_OK;
        }
    }
    return AUDIO_E_UNSUPPORTED;
}
audio_result audio_ws63_radio_airtime(void *user,const audio_iob_direction *d,uint32_t *out)
{
    if(user || !out)return AUDIO_E_ARGUMENT;
    audio_ws63_radio_kind kind;audio_result r=audio_ws63_radio_resolve(d,&kind);
    if(r!=AUDIO_OK)return r;
#ifdef WS63_AUDIO_VENDOR_FT2
    if(kind==AUDIO_WS63_RADIO_FT2_2M_MCS6) {
        /* One protected 327 B ceiling in both directions. Do not turn a
         * shorter media descriptor into an admission budget. */
        if(d->pdu_max!=AUDIO_WS63_PCM_PDU_BYTES ||
           d->storage_bytes!=AUDIO_WS63_PCM_PDU_BYTES+AUDIO_WS63_MIC_BYTES ||
           (d->feedback!=26 && d->feedback!=7))return AUDIO_E_UNSUPPORTED;
        const audio_iob_psk2_mode mode={1,6};
        return audio_iob_psk2_airtime((void *)&mode,d,out);
    }
#endif
    if(kind!=AUDIO_WS63_RADIO_PSK4M_MCS10)return audio_iob_gfsk_airtime(NULL,d,out);
#ifdef WS63_AUDIO_PCM_PSK4M
    const audio_iob_psk2_mode mode={1,10};
    return audio_iob_psk2_airtime((void *)&mode,d,out);
#else
    return AUDIO_E_UNSUPPORTED;
#endif
}

/* GFSK type1/A3, 1MHz, no FEC/pilot, CRC24, no MIC; 327B PHY data
 * includes the periodic SDU layout. 10+32+40+327*8+24=2722us.
 * ceil((2722+125)/125)=23 slots/direction; 46 slots/event.
 * Feedback is in A3, not an additional frame. One SDU/group, no extra
 * retransmission opportunity/aggregation. This row does not claim encryption,
 * 640B fragmentation, 5ms/2.5ms, or universal PHY support. */
/* Secure experiment adds4B MIC:2754us+125us gap ->24 slots each.
 * It requires actual parent security and private ownership, not just this row. */
/* Explicit PSK4M v5 row: standard frame2/MCS10,16:1 pilot,CRC24,
 *331B including MIC ->349.25us, rounded350us;125us gap ->4 slots.
 * Isolated1440B v6:1451B including MIC ->1403.25us, rounded1404us;
 *125us gap ->13 slots/direction. V7/8/9 add4 slots in selected directions;
 * the standard airtime result stays1404us. No RF capacity or AUTO claim. */
static const audio_iob_wire baseline={
    .anchor_delay_us=AUDIO_WS63_SERVICE_ANCHOR_US,.reference_delay_us=AUDIO_WS63_SERVICE_REFERENCE_US,
    .group_interval=AUDIO_WS63_PCM_PERIOD_US/AUDIO_WS63_SLOT_US,
    .events=1,.slot=4,.receiver_order=1,
    .intra_us=AUDIO_WS63_GAP_US,.inter_us=AUDIO_WS63_GAP_US,
    .first_frame=AUDIO_WS63_FRAME,.second_frame=AUDIO_WS63_FRAME,
    .first_bw=AUDIO_WS63_BANDWIDTH,.second_bw=AUDIO_WS63_BANDWIDTH,
    .first_pilot=AUDIO_WS63_PILOT,.second_pilot=AUDIO_WS63_PILOT,
    .first_sdu=AUDIO_WS63_PCM_BYTES,.second_sdu=AUDIO_WS63_PCM_BYTES,
    .first_period_us=AUDIO_WS63_PCM_PERIOD_US,.second_period_us=AUDIO_WS63_PCM_PERIOD_US,
    .first_pdu=AUDIO_WS63_PCM_PDU_BYTES,.second_pdu=AUDIO_WS63_PCM_PDU_BYTES,
    .first_new_packets=1,.second_new_packets=1,.first_flush=1,.second_flush=1,
    .first_crc=0x555555,.second_crc=0x555555,.first_feedback=26,.second_feedback=7
};
/* Experimental row: complete647B PHY =5282us; +125us gap rounded to
 * 44 slots each,88 total. Requires actual20ms parent-window admission.
 * No MIC, extra retransmission, SDU aggregation or fragmentation claim. */
#if defined(WS63_AUDIO_PCM_20MS_EXPERIMENT) || defined(WS63_AUDIO_PCM_PERIOD_SWITCH)
static const audio_iob_wire pcm20={
    .group_interval=160,.events=1,.slot=4,.receiver_order=1,
    .intra_us=AUDIO_WS63_GAP_US,.inter_us=AUDIO_WS63_GAP_US,
    .first_pilot=3,.second_pilot=3,.first_sdu=640,.second_sdu=640,
    .first_period_us=20000,.second_period_us=20000,.first_pdu=647,.second_pdu=647,
    .first_new_packets=1,.second_new_packets=1,.first_flush=1,.second_flush=1,
    .first_crc=0x555555,.second_crc=0x555555,.first_feedback=26,.second_feedback=7
};
#endif
/* The immutable row selects supported PHY/traffic, not guessed airtime slots.
 * Both directions run the complete local standard oracle and the shared slot
 * engine. Explicit diagnostic processing margins are independent of PHY time.
 * No reference-chip raw MCS or hidden extra bytes are introduced here. */
static audio_result profile_budget(const audio_iob_wire *w,audio_iob_slot_budget *out)
{
    audio_iob_slot_request request={.group_ticks=(uint16_t)w->group_interval,.events=(uint8_t)w->events};
    for(unsigned i=0;i<2;i++) {
        uint32_t pdu=i?w->second_pdu:w->first_pdu;
        audio_iob_direction direction={.frame=(uint8_t)(i?w->second_frame:w->first_frame),
            .bandwidth=(uint8_t)(i?w->second_bw:w->first_bw),.pilot=(uint8_t)(i?w->second_pilot:w->first_pilot),
            .crc_type=(uint8_t)(i?w->second_crc_type:w->first_crc_type),
            .feedback=(uint8_t)(i?w->second_feedback:w->first_feedback),
            .pdu_max=(uint16_t)pdu,.storage_bytes=(uint16_t)(pdu+AUDIO_WS63_MIC_BYTES)};
        audio_iob_slot_direction *d=&request.direction[i];
        audio_result r=audio_ws63_radio_airtime(NULL,&direction,&d->frame_us);if(r!=AUDIO_OK)return r;
        d->gap_us=i?w->inter_us:w->intra_us;
        audio_iob_periodic_budget demand;
        r=audio_iob_periodic_measure(w,i?0u:1u,&demand);if(r!=AUDIO_OK)return r;
        /* Actual producer/counter support still limits this row to one SDU
         * per group. Demand is measured, not inferred from NSE or PHY speed. */
        if(demand.sdus_per_group!=1)return AUDIO_E_UNSUPPORTED;
        d->required_new=demand.required_new_pdus;
        d->new_cap=(uint8_t)(i?w->second_new_packets:w->first_new_packets);
#if WS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS
        if(!i)d->extra_ticks=WS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS;
#elif defined(WS63_AUDIO_PCM_1440_WIDE_EVENT)
        d->extra_ticks=4;
#elif WS63_AUDIO_PCM_1440_EVENT_MARGIN==1
        if(!i)d->extra_ticks=4;
#elif WS63_AUDIO_PCM_1440_EVENT_MARGIN==2
        if(i)d->extra_ticks=4;
#endif
    }
    audio_result result=audio_iob_slots_measure(&request,out);
#ifdef WS63_AUDIO_VENDOR_FT2
    if(result==AUDIO_OK && (out->offset_ticks[0]!=AUDIO_WS63_FT2_SLOT_TICKS ||
       out->offset_ticks[1]!=AUDIO_WS63_FT2_SLOT_TICKS))return AUDIO_E_UNSUPPORTED;
#endif
    return result;
}

static const audio_iob_wire *profile(const audio_pcm_format *f)
{
    if(audio_pcm_validate(f)!=AUDIO_OK)return NULL;
    /* Deployed fixed-period sessions prepare one parent before CONFIGURE.
     * Reject the other row here, not later at native group/parent admission.
     * Only the explicit period-switch experiment waits for actual parent
     * activation during CONFIGURE; it is not a validated hardware capability.
     * Temporary parent/resource availability is checked independently. */
#ifndef WS63_AUDIO_PCM_PERIOD_SWITCH
    if(f->interval_us!=AUDIO_WS63_PCM_DEFAULT_PERIOD_US)return NULL;
#endif
    if(f->interval_us==10000 && f->sdu_bytes==AUDIO_WS63_PCM_BYTES)return &baseline;
#if defined(WS63_AUDIO_PCM_20MS_EXPERIMENT) || defined(WS63_AUDIO_PCM_PERIOD_SWITCH)
    if(f->interval_us==20000 && f->sdu_bytes==640)return &pcm20;
#endif
    return NULL;
}
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
static __attribute__((noinline)) audio_result source_window(uint32_t anchor,uint32_t reference)
{
    /* Same next-r1 phase as collect_next_receive_origin(), with conservative
     * opening-latest/receive-earliest and cutoff endpoints. One modeled clock
     * domain; no device samples or physical uncertainty proof are generated. */
    const uint64_t opening=1000000;
    uint32_t next=(anchor+reference)%10000u;if(!next)next=10000;
    audio_iob_source_phase_request request={.opening_latest_us=opening+AUDIO_WS63_PERIODIC_CLOCK_US,
        .cutoff_us=opening+reference-AUDIO_WS63_PERIODIC_SETUP_US-AUDIO_WS63_PERIODIC_CLOCK_US,
        .rx_earliest_us=opening+next-AUDIO_WS63_PERIODIC_CLOCK_US,.period_us=10000,
        .minimum_phase_us=AUDIO_WS63_PERIODIC_SOURCE_MIN_PHASE_US,.preferred_phase_us=AUDIO_WS63_PERIODIC_SOURCE_PHASE_US,
        .quantum_us=AUDIO_WS63_PERIODIC_QUANTUM_US,.source_work_us=AUDIO_WS63_PERIODIC_SOURCE_WORK_US,
        .handoff_us=AUDIO_WS63_PERIODIC_HANDOFF_US,.objective=AUDIO_WS63_SOURCE_PHASE_OBJECTIVE};
#ifdef WS63_AUDIO_PCM_SOURCE_SLACK
    /* Same preceding local protocol-dispatch window as the live projection.
     * This is an engineering exclusion, not a certified callback/WCET bound. */
    request.blocked_begin_us=opening+next-AUDIO_WS63_PERIODIC_CLOCK_US-10000u;
    request.blocked_end_us=opening+next+AUDIO_WS63_PERIODIC_CLOCK_US-10000u+AUDIO_WS63_PERIODIC_RESPONSE_US;
#endif
    audio_iob_source_phase_budget budget;return audio_iob_source_phase_measure(&request,&budget);
}
#endif
audio_result audio_ws63_pcm_periodic_timing(const audio_iob_wire *w,audio_iob_service_timing *out)
{
    if(!w || !out)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    if(w->slot!=4 || w->group_interval!=80 || w->events!=1 || w->first_sdu!=320 || w->second_sdu!=320 ||
       w->first_period_us!=10000 || w->second_period_us!=10000 || w->first_pdu!=327 || w->second_pdu!=327 ||
       w->first_new_packets!=1 || w->second_new_packets!=1 || w->first_flush!=1 || w->second_flush!=1)
        return AUDIO_E_UNSUPPORTED;
    audio_iob_service_request request={.wire=w};audio_iob_periodic_geometry data[2];
    const audio_iob_periodic_layout layout={1,1,1,AUDIO_WS63_MIC_BYTES};
    for(unsigned d=0;d<2;d++) {
        audio_iob_periodic_extent extent;
        audio_result r=audio_iob_periodic_extent_get(320,327,&layout,&extent);if(r!=AUDIO_OK)return r;
        data[d]=extent.data;request.geometry[d]=&data[d];
        const audio_iob_direction phy={.sdu_max=320,.pdu_max=extent.pdu_bytes,.storage_bytes=extent.phy_data_bytes,
            .frame=(uint8_t)(d?w->second_frame:w->first_frame),.bandwidth=(uint8_t)(d?w->second_bw:w->first_bw),
            .pilot=(uint8_t)(d?w->second_pilot:w->first_pilot),.crc_type=(uint8_t)(d?w->second_crc_type:w->first_crc_type),
            .feedback=(uint8_t)(d?w->second_feedback:w->first_feedback)};
        r=audio_ws63_radio_airtime(NULL,&phy,&request.frame_us[d]);if(r!=AUDIO_OK)return r;
        request.direction[d]=(audio_iob_service_policy){
            .first_ready_phase_us=AUDIO_WS63_PERIODIC_READY_PHASE_US,
            .source_jitter_us=AUDIO_WS63_PERIODIC_READY_JITTER_US,.submit_bound_us=AUDIO_WS63_PERIODIC_HANDOFF_US,
            .producer_cutoff_us=-AUDIO_WS63_PERIODIC_SETUP_US,.host_bound_us=AUDIO_WS63_PERIODIC_HOST_US,
            .clock_error_us=AUDIO_WS63_PERIODIC_CLOCK_US,.deadline_us=AUDIO_WS63_PERIODIC_DEADLINE_US,
            .burst_sdu_limit=1,.event_count=1,.playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION,
            .complete_before_delivery=AUDIO_WS63_STRICT_PERIODIC,
            .receive_buffer_us=AUDIO_WS63_BUFFER_MS*1000u,.delivery_response_us=AUDIO_WS63_PERIODIC_RESPONSE_US,
            .consume_response_us=AUDIO_WS63_PERIODIC_CONSUME_US,.timing_specified=AUDIO_SERVICE_RX_ALL};
    }
    audio_iob_timing_limits limits={.version=1,.quantum_us=AUDIO_WS63_PERIODIC_QUANTUM_US,
        .anchor_max_us=AUDIO_WS63_TRANSPORT_MS*1000u,.reference_max_us=AUDIO_WS63_TRANSPORT_MS*1000u};
    audio_iob_service_timing first;
    audio_result result=audio_iob_service_derive(&request,&limits,&first,NULL);if(result!=AUDIO_OK)return result;
    /* A stays at the fixed-event minimum. R is the first aligned candidate
     * which ALSO admits the nonpreemptible source before the next RX task.
     * At most80 pure phase checks, no replacement airtime engine or waiting.
     * This conservative one-SDU adapter keeps R below its SDU period. */
    for(uint32_t ref=first.reference_us;ref<10000u;ref+=AUDIO_WS63_PERIODIC_QUANTUM_US) {
        result=source_window(first.anchor_us,ref);
        if(result==AUDIO_E_TIMEOUT)continue;
        if(result!=AUDIO_OK)return result;
        limits.reference_min_us=ref;
        return audio_iob_service_derive(&request,&limits,out,NULL);
    }
    return AUDIO_E_UNSUPPORTED;
#else
    return AUDIO_E_UNSUPPORTED;
#endif
}
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
/* Keep the temporary wire off the existing proposal/configuration frame.
 * Complete validation precedes publication; no shared/global scratch. */
static __attribute__((noinline)) audio_result profile_timing(const audio_iob_wire *row,
    const audio_iob_slot_budget *slots,audio_iob_service_timing *out)
{
    audio_iob_wire candidate=*row;candidate.event_interval=slots->event_ticks;
    candidate.first_max_time=slots->offset_ticks[0];candidate.second_max_time=slots->offset_ticks[1];
    return audio_ws63_pcm_periodic_timing(&candidate,out);
}
#endif
audio_result audio_ws63_pcm_format_supported(const audio_pcm_format *f)
{ return !f?AUDIO_E_ARGUMENT:profile(f)?AUDIO_OK:AUDIO_E_UNSUPPORTED; }
audio_result audio_ws63_pcm_configuration(const audio_as_configuration *a)
{
    if(!a)return AUDIO_E_ARGUMENT;
    const audio_as_sle_qos *q=&a->qos;
    if(a->present!=AUDIO_AS_CONFIGURED || !audio_as_sle_qos_valid(q) || !profile(&a->format) ||
       q->maximum_sdu!=a->format.sdu_bytes || q->interval_us!=a->format.interval_us ||
       q->adaptation || q->retransmissions || q->transport_ms!=AUDIO_WS63_TRANSPORT_MS ||
       q->buffer_ms!=AUDIO_WS63_BUFFER_MS)return AUDIO_E_UNSUPPORTED;
    audio_iob_slot_budget budget;
    audio_result r=profile_budget(profile(&a->format),&budget);
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    audio_iob_service_timing timing;
    if(r==AUDIO_OK)r=profile_timing(profile(&a->format),&budget,&timing);
#endif
    return r;
}
audio_result audio_ws63_pcm_compatible_configuration(const audio_as_configuration *a,const audio_as_configuration *other)
{
    if(!a || !other)return AUDIO_E_ARGUMENT;
    if(audio_ws63_pcm_configuration(a)!=AUDIO_OK)return AUDIO_E_UNSUPPORTED;
    if(other->present==AUDIO_AS_CONFIGURED && (a->format.interval_us!=other->format.interval_us ||
       a->qos.set_id!=other->qos.set_id || a->qos.group_id!=other->qos.group_id))return AUDIO_E_UNSUPPORTED;
    return AUDIO_OK;
}
audio_result audio_ws63_pcm_pair(const audio_as_configuration ap[2])
{
    if(!ap)return AUDIO_E_ARGUMENT;
    if(audio_ws63_pcm_compatible_configuration(&ap[0],&ap[1])!=AUDIO_OK ||
       audio_ws63_pcm_configuration(&ap[1])!=AUDIO_OK)
        return AUDIO_E_UNSUPPORTED;
    return AUDIO_OK;
}
static audio_result initial_instant(uint16_t group_ticks,uint32_t occupied_us,
    const audio_radio_reference *parent,uint16_t busy_ticks,uint16_t lead_events,uint32_t *instant)
{
    if(!lead_events)return AUDIO_E_ARGUMENT;
    if(parent->role!=0 || parent->remote_tick>AUDIO_RADIO_MASK || parent->interval_ticks>UINT16_MAX)
        return AUDIO_E_DATA;
    const audio_iob_parent_window window={.group_ticks=group_ticks,
        .parent_ticks=(uint16_t)parent->interval_ticks,.parent_busy_ticks=busy_ticks,
        .advance_ticks=AUDIO_WS63_T_ADVANCE_TICKS,.occupied_us=occupied_us,
        .before_us=AUDIO_WS63_GUARD_BEFORE_US,.after_us=AUDIO_WS63_GUARD_AFTER_US};
    audio_iob_parent_phase_range range;
    audio_result r=audio_iob_parent_phase_bounds(&window,&range);
    if(r!=AUDIO_OK)return r;
    uint32_t phase=AUDIO_WS63_INSTANT_PHASE_TICKS;
    if(phase<range.first_tick)phase=range.first_tick;
    if(phase>range.last_tick)phase=range.last_tick;
    const uint32_t lead=(uint32_t)lead_events*parent->interval_ticks+phase;
    if(lead>AUDIO_RADIO_PROJECTION_MAX_TICKS)return AUDIO_E_ARGUMENT;
    *instant=(parent->remote_tick+lead)&AUDIO_RADIO_MASK;
    return AUDIO_OK;
}

static audio_result pcm_proposal(const audio_as_configuration ap[2],uint32_t id,uint32_t instant,
    const audio_radio_reference *parent,uint16_t busy_ticks,uint16_t lead_events,audio_iob_wire *out)
{
    if(!ap || !out)return AUDIO_E_ARGUMENT;
    audio_result r=audio_ws63_pcm_pair(ap);if(r!=AUDIO_OK)return r;
    if(!id || instant>AUDIO_RADIO_MASK || audio_iob_syncword_validate(id,AUDIO_WS63_FRAME)!=AUDIO_OK)return AUDIO_E_DATA;
    const audio_iob_wire *selected=profile(&ap[0].format);
    audio_iob_slot_budget budget;r=profile_budget(selected,&budget);if(r!=AUDIO_OK)return r;
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    audio_iob_service_timing timing;r=profile_timing(selected,&budget,&timing);if(r!=AUDIO_OK)return r;
#endif
    if(parent) {
        r=initial_instant((uint16_t)selected->group_interval,budget.occupied_us,parent,busy_ticks,lead_events,&instant);
        if(r!=AUDIO_OK)return r;
    }
    /* Publish only the complete, valid derived proposal. No stack-sized wire
     * copy and no modification of the versioned PHY/traffic template. */
    *out=*selected;out->event_interval=budget.event_ticks;
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    out->anchor_delay_us=timing.anchor_us;out->reference_delay_us=timing.reference_us;
#endif
    out->first_max_time=budget.offset_ticks[0];out->second_max_time=budget.offset_ticks[1];
    out->set_id=ap[0].qos.set_id;out->group_id=ap[0].qos.group_id;
    out->instant=instant;out->first_id=out->second_id=id;return AUDIO_OK;
}
audio_result audio_ws63_pcm_proposal(const audio_as_configuration ap[2],
    uint8_t role,uint32_t id,uint32_t instant,audio_iob_wire *out)
{
    if(role>1)return AUDIO_E_ARGUMENT;
    return pcm_proposal(ap,id,instant,NULL,0,0,out);
}
audio_result audio_ws63_pcm_initial_proposal(const audio_as_configuration ap[2],uint32_t id,
    const audio_radio_reference *parent,uint16_t busy_ticks,uint16_t lead_events,audio_iob_wire *out)
{
    if(!parent)return AUDIO_E_ARGUMENT;
    return pcm_proposal(ap,id,0,parent,busy_ticks,lead_events,out);
}
int audio_ws63_pcm_peer_supported(const audio_as_configuration ap[2],uint8_t role,const audio_iob_wire *w)
{
    if(!w)return 0;
    audio_iob_wire expected;
    if(audio_ws63_pcm_proposal(ap,role,w->first_id,w->instant,&expected)!=AUDIO_OK)return 0;
    uint8_t a[AUDIO_IOB_WIRE_MAX],b[AUDIO_IOB_WIRE_MAX];size_t na=0,nb=0;
    /* Compare only encoded IND fields; never C padding or REQ/UPDATE fields.
     * This deliberately rejects other standard-legal but unimplemented modes. */
    return audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,w,a,sizeof(a),&na)==AUDIO_OK &&
        audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&expected,b,sizeof(b),&nb)==AUDIO_OK &&
        na==nb && !memcmp(a,b,na);
}
