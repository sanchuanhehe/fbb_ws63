/* Actual install/selector/core state machines; Controller, PHY translation and
 * control transport boundaries are explicit MODELS, not RF/protocol success. */
#include "ws63_native_iob_update_install.h"
#include "audio_iob_wire.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

#ifdef WS63_TEST_UPDATE_FRONTEND
#include "ws63_service_channel.h"
#include <stdarg.h>
static ws63_service_channel service;
static audio_as_owner service_owner;
#define m service.update.install
#define channel service.native
#define label_owner service.parameters
#else
static ws63_iob_update_install m;
static ws63_native_channel channel;
static audio_iob_labels label_owner;
#endif
static ws63_iob_parent parent;
static ws63_iob_schedule_position cursor;
static ws63_native_schedule_view view;
static ws63_native_schedule_request request;
static ws63_iob_period_status programmed;
static ws63_open_map_status map_model;
static ws63_iob_period_guard program_guard;
static void *program_user;
#ifdef WS63_TEST_MEDIA_INSTALL
static unsigned media_test,old_tx_pending,old_rx_pending,later_copies;
#endif
static uint64_t now=1000000,rx_base;
static uint64_t release_delay;
static uint32_t epoch,rx_sequence,schedule_sequence;
static unsigned role,irq,rx_held,tx_held,schedule_held,published,queue_pending,native_destroyed,end_seen,close_calls,program_calls,guard_calls[2];
static unsigned resource_bad,map_bad,translate_bad,guard_mutation,prefix_boundary;
static int blocked_step=-1;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
static unsigned cursor_races,cursor_damage,cursor_kind;
#endif
static long task=15;
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return task; }
unsigned osal_irq_lock(void) { return 0; }
void osal_irq_restore(unsigned k) { (void)k; }
uint64_t uapi_tcxo_get_us(void) { return now; }
static audio_result resources(void *p,unsigned phase)
{
    assert(p==&channel && phase<2);guard_calls[phase]++;
    if(guard_mutation && irq && phase)m.core.sequence++;
    return resource_bad?AUDIO_E_STATE:AUDIO_OK;
}
audio_result ws63_native_tx_capacity_get(uint16_t h,uint32_t g,ws63_native_tx_capacity *c)
{ assert(h==4 && g==9 && !irq);*c=(ws63_native_tx_capacity){.generation=9,.maximum_sdu=320,.buffer_bytes=640,.free=2,.paused=1};return AUDIO_OK; }
audio_result ws63_native_tx_drain_begin(uint16_t h,uint32_t g,unsigned kind,ws63_native_tx_drain *t)
{ assert(h==4 && g==9 && kind==WS63_TX_DRAIN_STOP && !tx_held);*t=(ws63_native_tx_drain){.generation=9,.handle=4,.sequence=1};tx_held=1;return AUDIO_OK; }
audio_result ws63_native_tx_drain_quiescent(const ws63_native_tx_drain *t)
{ assert(tx_held && t->handle==4);return blocked_step==WS63_UPDATE_TX_QUIET?AUDIO_E_BUSY:AUDIO_OK; }
audio_result ws63_native_tx_drain_end(const ws63_native_tx_drain *t,int resume)
{ assert(tx_held && t->handle==4 && !resume);tx_held=0;return AUDIO_OK; }
audio_result ws63_native_iob_schedule_position(uint16_t h,uint32_t g,uint32_t installation,ws63_iob_schedule_position *p)
{
    assert(h==4 && g==9 && installation==3);
    if(channel.stop_requested || native_destroyed)return AUDIO_E_STATE;
    *p=cursor;return AUDIO_OK;
}
audio_result ws63_native_llcp_parent(uint16_t acb,uint32_t g,ws63_iob_parent *p)
{ assert(acb==1 && g==9 && !irq);*p=parent;return AUDIO_OK; }
audio_result ws63_native_iob_translate_owned(const audio_iob_wire *w,const ws63_iob_parent *p,
    uint64_t t,uint32_t crypto,ws63_native_iob_start_plan *out)
{
    assert(!irq && t==now && !crypto);
    if(translate_bad)return AUDIO_E_UNSUPPORTED;
    if(w->group_interval!=80 || w->first_sdu!=320 || w->first_period_us!=10000)return AUDIO_E_UNSUPPORTED;
    memset(out,0,sizeof(*out));out->config=(ws63_native_iob_config){.generation=9,.group_ticks=80,
        .reservation_ticks=(uint16_t)(role?50:46),.event_ticks=46,.first_offset_ticks=23,.role=(uint8_t)role,.parent_acb=1};
    out->plan.negotiated=*w;out->plan.generation=9;out->plan.group_ticks=80;
    return audio_radio_project(&p->reference,9,now,w->instant,0,&out->plan.anchor);
}
audio_result ws63_native_llcp_first_map(uint16_t acb,uint32_t g,audio_radio_instant local,uint32_t span,ws63_first_map *out)
{
    assert(acb==1 && g==9 && !irq);
    ws63_first_map f={.generation=9,.acb=1,.head_revision=1,.revision=1,.valid=1,.local_begin=local,.span_us=span};
    audio_result r=audio_radio_unproject(&parent.reference,9,now,local,&f.remote_begin);
    if(r==AUDIO_OK && prefix_boundary) {
        audio_radio_instant boundary;
        assert(audio_radio_unproject(&parent.reference,9,now,(audio_radio_instant){m.request.tick,m.request.fine},&boundary)==AUDIO_OK);
        audio_map_timeline t={0};audio_map_selection selected;
        audio_map_transition e={.observed_us=now,.revision=1,.instant=(boundary.coarse-800u)&AUDIO_RADIO_MASK,.approved=1,.settled=1};
        e.old_map[0]=0x7e;e.new_map[0]=0x1e;assert(audio_map_record(&t,&e)==AUDIO_OK);
        e.revision=2;e.instant=boundary.coarse;e.old_map[0]=0x1e;e.new_map[0]=0x3e;
        assert(audio_map_record(&t,&e)==AUDIO_OK);
        r=audio_map_select(&t,f.remote_begin,span,now,&selected);
    }
    if(r==AUDIO_OK)*out=f;
    return r;
}
audio_result ws63_native_llcp_update_guard(const ws63_iob_parent *p,const ws63_first_map *f,audio_radio_reference *r)
{
    assert(p->acb==1 && f->revision==1 && f->span_us==(role?6500u:6000u));
    if(map_bad)return AUDIO_E_STALE;
    *r=parent.reference;return AUDIO_OK;
}
audio_result ws63_native_llcp_update_guard_observe(const ws63_iob_parent *p,const ws63_first_map *f,
    audio_radio_reference *r,ws63_parent_guard_trace *d)
{
    audio_result result=ws63_native_llcp_update_guard(p,f,r);
    *d=(ws63_parent_guard_trace){.observed=1,.step=(uint8_t)(result?WS63_PARENT_GUARD_FIRST_MAP:WS63_PARENT_GUARD_PASSED),
        .sampled_us=now,.generation=9,.head_revision=1,.head_instant=0,.tail_revision=1,
        .first_head=1,.first_revision=1,.selected_revision=1,.span_us=f->span_us,.result=result};
    return result;
}
audio_result ws63_native_iob_rx_drain_begin(uint16_t h,uint32_t g,unsigned kind,ws63_native_rx_drain *t)
{
    assert(h==4 && g==9 && kind==WS63_RX_DRAIN_UPDATE && !rx_held);
    *t=(ws63_native_rx_drain){.generation=9,.handle=4,.cookie=2,.sequence=++rx_sequence,.epoch=epoch,.kind=1};rx_held=1;return AUDIO_OK;
}
audio_result ws63_native_iob_rx_drain_quiescent(const ws63_native_rx_drain *t)
{ assert(rx_held && t->sequence==rx_sequence);return queue_pending || blocked_step==WS63_UPDATE_RX_QUIET?AUDIO_E_BUSY:AUDIO_OK; }
audio_result ws63_native_iob_rx_epoch(uint16_t h,uint32_t g,uint32_t e)
{ assert(h==4 && g==9 && rx_held && !queue_pending && e==epoch+1u);epoch=e;return AUDIO_OK; }
audio_result ws63_native_iob_rx_drain_end(const ws63_native_rx_drain *t,int resume)
{
    assert(rx_held && t->sequence==rx_sequence && !queue_pending);
    if(resume)assert(!channel.stop_requested && epoch==t->epoch+1u);
    rx_held=0;return AUDIO_OK;
}
audio_result ws63_native_iob_update_identity_read(uint16_t h,uint32_t g,uint32_t installation,ws63_iob_update_identity *out)
{
    assert(h==4 && g==9 && installation==3 && rx_held && !queue_pending);
    if(blocked_step==WS63_UPDATE_IDENTITY)return AUDIO_E_BUSY;
    *out=(ws63_iob_update_identity){.position=cursor,.rx_base=rx_base,.group_ticks=80};return AUDIO_OK;
}
audio_result ws63_native_iob_schedule_reserve(uint16_t h,uint32_t g,uint32_t installation,uint64_t deadline,
    ws63_iob_schedule_lease *t,ws63_native_schedule_view *v)
{
    assert(h==4 && g==9 && installation==3 && deadline>now && !schedule_held);
    if(blocked_step==WS63_UPDATE_RESERVE)return AUDIO_E_BUSY;
    *t=(ws63_iob_schedule_lease){.generation=9,.installation=3,.sequence=++schedule_sequence,.handle=4};*v=view;schedule_held=1;return AUDIO_OK;
}
audio_result ws63_native_iob_schedule_claim(uint16_t h,uint32_t g,uint32_t installation,uint64_t deadline,
    ws63_iob_schedule_lease *t,ws63_native_schedule_view *v)
{ return ws63_native_iob_schedule_reserve(h,g,installation,deadline,t,v); }
audio_result ws63_native_iob_update_checkpoint(const ws63_iob_schedule_lease *t,uint64_t minimum,
    ws63_iob_update_identity *out,ws63_iob_identity_receipt *proof)
{
    assert(schedule_held && t->sequence==schedule_sequence);
    if(blocked_step==WS63_UPDATE_IDENTITY || cursor.next_group<minimum)return AUDIO_E_BUSY;
    *out=(ws63_iob_update_identity){.position=cursor,.rx_base=rx_base,.group_ticks=80};
    *proof=(ws63_iob_identity_receipt){.generation=9,.installation=3,.sequence=t->sequence,
        .next_group=cursor.next_group,.captured_us=now,.event=(uint16_t)(cursor.next_group-1u),.normal=1};
    return AUDIO_OK;
}
audio_result ws63_native_iob_schedule_refresh(const ws63_iob_schedule_lease *t,ws63_native_schedule_view *v)
{ assert(schedule_held && t->sequence==schedule_sequence);*v=view;return blocked_step==WS63_UPDATE_REFRESH?AUDIO_E_BUSY:AUDIO_OK; }
audio_result ws63_native_iob_period_arm(const ws63_iob_schedule_lease *t,const ws63_native_schedule_view *v,
    const ws63_native_schedule_request *r,uint64_t last,ws63_iob_period_guard guard,void *user,uint8_t *retained)
{
    assert(schedule_held && t->sequence==schedule_sequence && v->event==view.event && !published && (rx_held
#ifdef WS63_TEST_MEDIA_INSTALL
 || media_test
#endif
 ));
    irq=1;audio_result result=guard(user,0);irq=0;if(result!=AUDIO_OK)return result;
    request=*r;program_guard=guard;program_user=user;published=1;*retained=1;
    programmed=(ws63_iob_period_status){.generation=9,.installation=3,.sequence=t->sequence,.handle=4,.published=1,
        .last_old_group=last,.old_period=80,.new_period=80,.local_tick=r->tick,.event=r->event,.fine=r->fine};return AUDIO_OK;
}
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
audio_result ws63_native_iob_period_arm_observe(const ws63_iob_schedule_lease *t,const ws63_native_schedule_view *v,
    const ws63_native_schedule_request *r,uint64_t last,ws63_iob_period_guard guard,void *user,uint8_t *retained,
    ws63_period_attempt *trace)
{
    memset(trace,0,sizeof(*trace));trace->observed=1;trace->last_old_group=last;trace->request=*r;
    trace->completed_groups=cursor.next_group;
    if(cursor_races) {
        --cursor_races;trace->stage=9;trace->result=AUDIO_E_STALE;
        ws63_schedule_attempt *a=&trace->scheduler;a->publication_stage=7;a->stage=3;a->seen=1;a->mismatch=cursor_kind;
        a->result=AUDIO_E_STALE;
        a->expected=(ws63_schedule_cursor){.period=v->period,.tick=v->tick,.event=v->event,.fine=v->fine,
            .duration8_us=v->duration8_us,.duration12_us=v->duration12_us,.processed_event=v->processed_event};
        if(cursor_kind&0x120u){view.tick=(view.tick+2u*view.period)&AUDIO_RADIO_MASK;view.event=(uint16_t)(view.event+2u);}
        if(cursor_kind&0x400u) {
            ++view.processed_event;++cursor.next_group;cursor.next_event=(uint16_t)cursor.next_group;
            ++cursor.tx_counter;++rx_base;trace->completed_groups=cursor.next_group;
        }
        a->current=a->expected;a->current.tick=view.tick;a->current.event=view.event;
        a->current.processed_event=view.processed_event;
        if(cursor_damage==1)a->mismatch|=2u; /* node identity changed */
        if(cursor_damage==2){++a->current.fine;a->mismatch|=1u<<9;}
        if(cursor_damage==3)a->stage=10; /* after guard is not the proven race */
        if(cursor_damage==4)++a->current.tick; /* inconsistent primary advance */
        if(cursor_damage==5){trace->retained=1;*retained=1;published=1;}
        if(cursor_damage==6){a->current.event=(uint16_t)(a->expected.event-1u);a->current.tick=(a->expected.tick-a->expected.period)&AUDIO_RADIO_MASK;}
        if(cursor_damage==7)a->current.processed_event=(uint16_t)(a->expected.processed_event-1u);
        if(cursor_damage==8)++a->current.processed_event; /* ahead of our program cursor */
        if(cursor_damage==9)trace->completed_groups=0;
        if(cursor_damage==10){a->expected.processed_event=65535;a->current.processed_event=0;trace->completed_groups=1;}
        return AUDIO_E_STALE;
    }
    audio_result result=ws63_native_iob_period_arm(t,v,r,last,guard,user,retained);
    trace->result=result;trace->retained=*retained;trace->stage=(uint8_t)(result==AUDIO_OK?10:9);return result;
}
#endif
audio_result ws63_native_iob_period_read(const ws63_iob_schedule_lease *t,ws63_iob_period_status *p)
{ assert(t->sequence==schedule_sequence && published);*p=programmed;return AUDIO_OK; }
audio_result ws63_native_iob_schedule_release(const ws63_iob_schedule_lease *t)
{
    assert(schedule_held && t->sequence==schedule_sequence);
    if(published && (!programmed.verified || programmed.fault) && !(native_destroyed && end_seen))return AUDIO_E_BUSY;
    schedule_held=0;now+=release_delay;return AUDIO_OK;
}
audio_result ws63_native_channel_close(ws63_native_channel *c,uint32_t e,uint8_t reason,int signal)
{ assert(c==&channel && e==7 && reason==0x13 && signal==1);close_calls++;c->stop_requested=1;return AUDIO_OK; }
audio_result ws63_native_iob_update_send(void *p,uint16_t op,const audio_iob_wire *w,uint32_t sequence,uint64_t deadline)
{
    ws63_native_iob_update *s=p;assert(s==&m.select && !s->control_owned && op==(!role?0x26:0x25) && deadline>now && w->tag==m.core.tag);
    s->control_sequence=sequence;s->control_opcode=op;s->control_owned=1;s->control_acked=0;
    s->control_token=(ws63_llcp_tx_token){9,7,sequence,sequence};
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(!role){s->map_owned=1;map_model=(ws63_open_map_status){.generation=9,.scope=7,.procedure=sequence,
        .serial=sequence,.started_us=now,.deadline_us=deadline,.held=1};}
#endif
    return AUDIO_OK;
}
audio_result ws63_native_iob_update_control_quiet(void *p)
{
    ws63_native_iob_update *s=p;
    if(s->control_owned && !s->control_acked)return AUDIO_E_BUSY;
    s->control_owned=0;return AUDIO_OK;
}
audio_result ws63_native_iob_update_map_retire(ws63_native_iob_update *sel)
{
    assert(sel==&m.select && !sel->control_owned);
    if(sel->map_owned){sel->map_owned=0;map_model.held=0;map_model.ended=1;map_model.released_us=now;}
    return AUDIO_OK;
}
audio_result ws63_native_llcp_update_map_read(uint16_t acb,uint32_t generation,ws63_open_map_status *out)
{ assert(acb==1 && generation==9);*out=map_model;return AUDIO_OK; }
static audio_iob_wire original(void)
{
    return (audio_iob_wire){.set_id=2,.group_id=3,.instant=20,.slot=4,.group_interval=80,.event_interval=46,.events=1,
        .intra_us=125,.inter_us=125,.receiver_order=1,.first_id=7,.second_id=7,.first_sdu=320,.second_sdu=320,
        .first_pdu=320,.second_pdu=320,.first_period_us=10000,.second_period_us=10000,.first_max_time=23,.second_max_time=23,
        .first_new_packets=1,.second_new_packets=1,.first_flush=1,.second_flush=1,.first_feedback=26,.second_feedback=7};
}
static void label(unsigned tag)
{
    audio_iob_wire w=channel.wire;w.tag=tag;size_t n=0;
    assert(audio_iob_parameters_encode(0x23,&w,label_owner.labels[tag].bytes,52,&n)==AUDIO_OK && n==52);
    label_owner.labels[tag].valid=1;label_owner.labels[tag].epoch=7;
}
static void setup(unsigned side,uint64_t next)
{
#ifdef WS63_TEST_UPDATE_FRONTEND
    memset(&service,0,sizeof(service));
#endif
    memset(&m,0,sizeof(m));memset(&map_model,0,sizeof(map_model));memset(&programmed,0,sizeof(programmed));memset(&label_owner,0,sizeof(label_owner));role=side;irq=0;task=15;now=1000000;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    cursor_races=cursor_damage=0;cursor_kind=0x120;
#endif
    epoch=rx_sequence=schedule_sequence=0;rx_held=tx_held=schedule_held=published=queue_pending=native_destroyed=end_seen=close_calls=program_calls=0;
    resource_bad=map_bad=translate_bad=guard_mutation=prefix_boundary=0;release_delay=0;blocked_step=-1;memset(guard_calls,0,sizeof(guard_calls));
    channel=(ws63_native_channel){.state=WS63_CHANNEL_LINK_READY,.task=15,.generation=9,.epoch=7,.acb=1,.handle=4,.owned=1,.wire=original()};
    channel.build.map_installation=3;channel.plan.config=(ws63_native_iob_config){.generation=9,.group_ticks=80,.reservation_ticks=(uint16_t)(side?50:46),
        .first_offset_ticks=23,.event_ticks=46,.role=(uint8_t)side,.parent_acb=1};
    channel.plan.plan.negotiated=channel.wire;channel.plan.plan.generation=9;channel.plan.plan.group_ticks=80;
    parent=(ws63_iob_parent){.acb=1,.timeout_native=500,.duration_88_ticks=4,.duration_92_ticks=8,
        .reference={.generation=9,.sequence=1,.interval_ticks=80,.role=(uint8_t)side,.remote_tick=(uint32_t)(next*80u)&AUDIO_RADIO_MASK,
            .local_tick=(uint32_t)(next*80u+(side?500u:0u))&AUDIO_RADIO_MASK,.observed_us=now}};
    cursor=(ws63_iob_schedule_position){.next_group=next,.tx_counter=next,.generation=9,.installation=3,.handle=4,.parent_acb=1,.role=(uint8_t)side,.next_event=(uint16_t)next};
    rx_base=next;view=(ws63_native_schedule_view){.node=0x2000,.configuration=0x3000,.period=80,.event=(uint16_t)next,.fine=(uint16_t)(side?85:0),
        .tick=(uint32_t)(20u+next*80u+(side?499u:0u))&AUDIO_RADIO_MASK,.duration8_us=side?6250:5750,.duration12_us=side?6250:5750,.processed_event=(uint16_t)(next-1u)};
    label_owner.bound=1;label_owner.generation=9;label_owner.epoch=7;label_owner.role=(uint8_t)side;label(4);label(5);
    const ws63_iob_update_window window={1,8,32};
#ifdef WS63_TEST_MEDIA_INSTALL
    if(media_test) {
        epoch=1;
        assert(ws63_native_iob_update_install_bind_media(&m,&channel,&label_owner,&window,resources,&channel,&epoch,21)==AUDIO_OK);
    } else
#endif
    assert(ws63_native_iob_update_install_bind(&m,&channel,&label_owner,&window,resources,&channel,&epoch)==AUDIO_OK);
}
static void poll_busy(void)
{
    audio_result result=audio_iob_update_poll(&m.core,++now,1);
    if(result!=AUDIO_E_BUSY)fprintf(stderr,"poll=%d role=%u active=%u negative=%u cancel=%u cancelling=%u published=%u held=%u/%u/%u\n",
        result,role,m.core.active,m.core.negative,m.core.cancel_requested,m.cancelling,published,rx_held,tx_held,schedule_held);
    assert(result==AUDIO_E_BUSY);
}
static void start(unsigned tag,int phase)
{
    m.select.phase_ticks=(int16_t)phase;
    if(!role) {
        if(tag==5) {
            audio_iob_wire req={.set_id=2,.group_id=3,.tag=tag};
            ++now;assert(audio_iob_update_on_event(&m.core,9,7,0,AUDIO_UPDATE_RX,0x25,&req,now,now+1000000u)==AUDIO_OK);
        } else {
            ++now;assert(audio_iob_update_request(&m.core,9,7,(uint8_t)tag,now,now+1000000u)==AUDIO_OK);
        }
        poll_busy();poll_busy();assert(m.select.control_owned);
        assert(audio_iob_update_on_event(&m.core,9,7,m.core.sequence,AUDIO_UPDATE_TX_ACK,0x26,NULL,++now,m.core.deadline_us)==AUDIO_OK);m.select.control_acked=1;
    } else {
        if(tag==5) {
            ++now;assert(audio_iob_update_request(&m.core,9,7,(uint8_t)tag,now,now+1000000u)==AUDIO_OK);
            poll_busy();assert(m.select.control_owned);
            assert(audio_iob_update_on_event(&m.core,9,7,m.core.sequence,AUDIO_UPDATE_TX_ACK,0x25,NULL,++now,m.core.deadline_us)==AUDIO_OK);m.select.control_acked=1;
        }
        uint64_t last=cursor.next_group+8u;
        audio_iob_wire ind={.set_id=2,.group_id=3,.tag=tag,.instant=(uint32_t)(channel.wire.instant+(last-m.select.origin_group)*80u)&AUDIO_RADIO_MASK,
            .update_offset=(uint32_t)(80+phase)};
        ++now;assert(audio_iob_update_on_event(&m.core,9,7,0,AUDIO_UPDATE_RX,0x26,&ind,now,now+1000000u)==AUDIO_OK);poll_busy();
    }
    poll_busy();assert(m.core.armed && !published && (rx_held
#ifdef WS63_TEST_MEDIA_INSTALL
        || media_test
#endif
    ));
}
static void native_finish(void)
{
    parent.reference.observed_us=now;
    irq=1;audio_result r=program_guard(program_user,1);irq=0;
    if(r!=AUDIO_OK){programmed.fault=r;return;}
    programmed.verified=programmed.configured=programmed.map_verified=1;programmed.map_revision=1;program_calls++;
    cursor.next_group=m.prepared.last_old_group+2u;cursor.next_event=(uint16_t)cursor.next_group;cursor.tx_counter=cursor.next_group;rx_base=cursor.next_group;
    view.tick=(request.tick+80u)&AUDIO_RADIO_MASK;view.event=cursor.next_event;view.fine=request.fine;
}
static void normal(unsigned side,uint64_t next)
{
    setup(side,next);
    for(unsigned round=0;round<2;round++) {
        if(round){published=0;memset(&programmed,0,sizeof(programmed));}
        uint64_t old_origin=channel.origin_group;
        start(4u+round,round?-1:1);poll_busy();assert(published && !m.core.applied && channel.origin_group==old_origin);
        assert(m.first.local_begin.coarse==((request.tick-1u)&AUDIO_RADIO_MASK) && m.first.local_begin.fine_us==request.fine);
        uint32_t nominal=(uint32_t)(20u+(m.prepared.last_old_group+1u)*80u)&AUDIO_RADIO_MASK;
        assert(request.event==(uint16_t)(m.prepared.last_old_group+1u));
        if(!side)assert(request.tick==((nominal+(round?0u:1u))&AUDIO_RADIO_MASK));
        else assert(request.tick==((nominal+(round?499u:500u))&AUDIO_RADIO_MASK) && request.fine==85);
        /* A consumer clearing its pending slot before START is insufficient. */
        poll_busy();assert(!m.core.applied && schedule_held && rx_held);
        native_finish();poll_busy();assert(m.core.applied && rx_held && channel.origin_group==old_origin);
        assert(audio_iob_update_poll(&m.core,++now,1)==AUDIO_OK && !rx_held && !tx_held && !schedule_held && epoch==round+1u);
        assert(channel.origin_group==m.prepared.last_old_group+1u && channel.origin_group==m.core.origin_group);
        audio_result adopted=ws63_native_iob_update_commit(&m.select,&m.core);
        if(adopted)fprintf(stderr,"adopt=%d role=%u round=%u parent=%u counter=%llu\n",adopted,side,round,channel.plan.config.parent_acb,(unsigned long long)cursor.tx_counter);
        assert(adopted==AUDIO_OK);
        audio_iob_update_result result;assert(audio_iob_update_take(&m.core,9,7,&result)==AUDIO_OK && result.applied && !result.result);
        assert(result.committed_revision==round+2u && program_calls==round+1u);
        assert(m.progress.armed_us && !m.progress.saturated && m.progress.wait[WS63_UPDATE_PUBLISH].calls==1);
        assert(m.progress.guard_checkpoint[0]==6 && m.progress.guard_checkpoint[1]==6);
        assert(!m.progress.guard_result[0] && !m.progress.guard_result[1]);
    }
}
static void cancellations(void)
{
    /* Actual IND ownership can precede media arm. Cancellation must end the
     * separate map lease too, even when core never calls retired(). */
    setup(0,10);m.select.phase_ticks=1;
    ++now;assert(audio_iob_update_request(&m.core,9,7,4,now,now+1000000u)==AUDIO_OK);
    poll_busy();poll_busy();assert(m.select.control_owned && !m.core.armed);
    assert(audio_iob_update_on_event(&m.core,9,7,m.core.sequence,AUDIO_UPDATE_TX_ACK,0x26,NULL,++now,m.core.deadline_us)==AUDIO_OK);
    m.select.control_acked=1;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    assert(m.select.map_owned);
#endif
    assert(audio_iob_update_cancel(&m.core,AUDIO_E_CANCELLED)==AUDIO_OK);
    for(unsigned step=0;step<10 && m.core.active;step++) {
        audio_result r=audio_iob_update_poll(&m.core,++now,1);assert(r==AUDIO_OK || r==AUDIO_E_BUSY);
    }
    assert(!m.core.active && m.core.finished && !m.select.map_owned && !m.select.control_owned &&
        !rx_held && !tx_held && !schedule_held && !published && !channel.origin_group);

    setup(0,10);start(4,1);queue_pending=1;poll_busy();assert(!published);
    assert(audio_iob_update_cancel(&m.core,AUDIO_E_CANCELLED)==AUDIO_OK);poll_busy();poll_busy();assert(rx_held && !m.core.finished && !close_calls);
    queue_pending=0;assert(audio_iob_update_poll(&m.core,++now,1)==AUDIO_OK && !rx_held && !schedule_held && m.core.needs_parent_close);
    setup(0,10);start(4,1);poll_busy();assert(published);
    assert(audio_iob_update_cancel(&m.core,AUDIO_E_CANCELLED)==AUDIO_OK);poll_busy();poll_busy();assert(close_calls==1 && rx_held && schedule_held);
    native_destroyed=1;poll_busy();assert(rx_held && schedule_held);end_seen=1;
    assert(audio_iob_update_poll(&m.core,++now,1)==AUDIO_OK && !rx_held && !schedule_held && m.core.origin_group==0 && !channel.origin_group);
}
static void waits(void)
{
    for(int step=WS63_UPDATE_TX_QUIET;step<=WS63_UPDATE_REFRESH;step++) {
        setup(1,10);start(4,1);blocked_step=step;poll_busy();now+=700;poll_busy();
        const ws63_update_wait_record *v=&m.progress.wait[step];
        assert(v->calls==2 && v->busy==2 && v->result==AUDIO_E_BUSY && v->last_us-v->first_us>=700);
        assert(!published && !m.core.applied);
        if(step==WS63_UPDATE_IDENTITY)assert(schedule_held);
        blocked_step=-1;
        assert(audio_iob_update_cancel(&m.core,AUDIO_E_CANCELLED)==AUDIO_OK);poll_busy();
        assert(audio_iob_update_poll(&m.core,++now,1)==AUDIO_OK && !rx_held && !tx_held && !schedule_held);
        assert(v->calls==2 && v->busy==2); /* quiet cleanup does not overwrite wait cause */
    }
}
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
static void cursor_snapshot_retry(void)
{
    const uint64_t starts[]={10,65530,UINT64_C(13421768)};
    for(unsigned side=0;side<2;side++)for(unsigned n=0;n<3;n++) {
        setup(side,starts[n]);start(4,1);cursor_races=1;uint64_t deadline=m.core.deadline_us;
        poll_busy();assert(!published && m.core.active && !m.core.negative && m.progress.cursor_retries==1 &&
            rx_held && tx_held && schedule_held && m.core.deadline_us==deadline);
        ws63_native_schedule_request frozen=m.progress.first_cursor_retry.request;
        assert(m.progress.first_cursor_retry.scheduler.mismatch==0x120u);
        poll_busy();assert(published && request.tick==frozen.tick && request.event==frozen.event &&
            request.fine==frozen.fine && request.period==frozen.period && request.deadline_us==deadline);
        native_finish();poll_busy();assert(m.core.applied);
        assert(audio_iob_update_poll(&m.core,++now,1)==AUDIO_OK && !rx_held && !tx_held && !schedule_held);
    }
    for(unsigned damage=1;damage<=6;damage++) {
        setup(1,10);start(4,1);cursor_races=1;cursor_damage=damage;poll_busy();
        assert(m.core.negative && !m.progress.cursor_retries && m.core.result==AUDIO_E_STALE);
        poll_busy();
        if(damage==5) {
            assert(close_calls==1 && rx_held && tx_held && schedule_held);
            native_destroyed=1;poll_busy();assert(rx_held && schedule_held);end_seen=1;
        }
        assert(audio_iob_update_poll(&m.core,++now,1)==AUDIO_OK && !rx_held && !tx_held && !schedule_held);
    }
    setup(1,10);start(4,1);cursor_races=2;poll_busy();poll_busy();
    assert(!published && m.progress.cursor_retries==2 && m.core.active && !m.core.negative);
    poll_busy();assert(published && request.tick==m.progress.first_cursor_retry.request.tick &&
        request.event==m.progress.first_cursor_retry.request.event);
    native_finish();poll_busy();assert(audio_iob_update_poll(&m.core,++now,1)==AUDIO_OK);
    /* Pinned raw54 bookkeeping, alone and combined with primary advance.
     * Anchor to extended native PROGRAM progress, never an RF/END outcome. */
    const uint64_t raw_starts[]={10,65530,65536,UINT64_C(13421768)};
    for(unsigned side=0;side<2;side++)for(unsigned kind=0;kind<2;kind++)for(unsigned n=0;n<4;n++) {
        setup(side,raw_starts[n]);view.event=(uint16_t)(view.event+2u);view.tick=(view.tick+160u)&AUDIO_RADIO_MASK;
        start(4,1);cursor_kind=kind?0x520:0x400;cursor_races=1;uint64_t deadline=m.core.deadline_us;
        poll_busy();assert(!published && m.progress.cursor_retries==1 && !m.core.negative);
        ws63_native_schedule_request frozen=m.progress.first_cursor_retry.request;
        assert(m.progress.first_cursor_retry.scheduler.mismatch==cursor_kind);
        poll_busy();assert(published && request.tick==frozen.tick && request.event==frozen.event && request.deadline_us==deadline);
        native_finish();poll_busy();assert(audio_iob_update_poll(&m.core,++now,1)==AUDIO_OK && !rx_held && !tx_held && !schedule_held);
    }
    for(unsigned damage=7;damage<=10;damage++) {
        setup(1,10);start(4,1);cursor_kind=0x400;cursor_races=1;cursor_damage=damage;poll_busy();
        assert(m.core.negative && !m.progress.cursor_retries && !published);
        poll_busy();assert(audio_iob_update_poll(&m.core,++now,1)==AUDIO_OK && !rx_held && !tx_held && !schedule_held);
    }
    /* A later refresh must never slide the original target. */
    setup(1,10);start(4,1);cursor_races=1;poll_busy();++view.fine;poll_busy();
    assert(m.core.negative && !published && m.core.result==AUDIO_E_STALE && m.progress.cursor_retries==1);
    setup(1,10);start(4,1);cursor_races=1;poll_busy();++view.node;poll_busy();
    assert(m.core.negative && !published && m.core.result==AUDIO_E_STALE && m.progress.cursor_retries==1);
    /* STOP/cancel while waiting still releases the actual unpublished leases. */
    setup(0,10);start(4,1);cursor_races=1;poll_busy();
    assert(audio_iob_update_cancel(&m.core,AUDIO_E_CANCELLED)==AUDIO_OK);poll_busy();
    assert(audio_iob_update_poll(&m.core,++now,1)==AUDIO_OK && !rx_held && !tx_held && !schedule_held && !m.select.map_owned);
    setup(1,10);start(4,1);cursor_races=1;poll_busy();now=m.core.deadline_us;
    poll_busy();
    assert(audio_iob_update_poll(&m.core,++now,1)==AUDIO_OK && m.core.result==AUDIO_E_TIMEOUT && !rx_held && !tx_held && !schedule_held);
}
#endif
static void map_prefix(void)
{
    for(unsigned side=0;side<2;side++) {
        setup(side,10);start(4,1);prefix_boundary=1;poll_busy();
        assert(!published && schedule_held && rx_held && tx_held && !program_calls && !m.core.applied);
        assert(audio_iob_update_cancel(&m.core,AUDIO_E_CANCELLED)==AUDIO_OK);
        poll_busy();assert(audio_iob_update_poll(&m.core,++now,1)==AUDIO_OK);
        assert(!schedule_held && !rx_held && !tx_held && m.core.needs_parent_close);
    }
}
#ifndef WS63_TEST_UPDATE_FRONTEND
int main(void)
{
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    cursor_snapshot_retry();
#endif
    const uint64_t starts[]={10,65530,UINT64_C(13421768)};
    for(unsigned side=0;side<2;side++)for(unsigned i=0;i<3;i++)normal(side,starts[i]);
    cancellations();waits();map_prefix();
    setup(0,10);start(4,1);poll_busy();guard_mutation=1;native_finish();assert(programmed.fault==AUDIO_E_STALE && !program_calls);
    /* Restore only the injected owner corruption, then prove fail-closed
     * cancellation holds leases until the modeled real END and destruction. */
    guard_mutation=0;--m.core.sequence;
    poll_busy();poll_busy();poll_busy();assert(close_calls==1 && rx_held && tx_held && schedule_held);
    native_destroyed=end_seen=1;
    assert(audio_iob_update_poll(&m.core,++now,1)==AUDIO_OK && !rx_held && !tx_held && !schedule_held);
    assert(m.core.finished && !m.core.applied && m.core.needs_parent_close && m.core.result==AUDIO_E_STALE);
    puts("native phase installer + update owner: MODEL ONLY, no Controller/RF acceptance");return 0;
}
#else
static uint32_t radio_valid;
static uint64_t radio_read_delay;
static unsigned radio_read_pulse;
static ws63_llcp_delivery delivery;
static unsigned delivery_reads,prints;
int osal_printk(const char *format,...){(void)format;++prints;return 0;}
audio_result ws63_native_llcp_delivery(uint16_t acb,uint32_t generation,ws63_llcp_delivery *out)
{ assert(acb==1 && generation==9 && !irq);++delivery_reads;*out=delivery;return AUDIO_OK; }
audio_result ws63_native_iob_rx_phase_read(uint16_t h,uint32_t g,ws63_iob_rx_phase_stats *out,unsigned index,ws63_iob_rx_phase *row)
{
    assert(h==4 && g==9 && !index && !row && !irq);
    /* Wall time can advance inside real progress/readback work, not only
     * between polls. A function-entry timestamp is not a later receipt. */
    now+=radio_read_delay;
    if(radio_read_pulse && service.update.radio_wait)++radio_valid;
    *out=(ws63_iob_rx_phase_stats){.generation=9,.descriptors=radio_valid};return AUDIO_OK;
}
/* Transport/public parameter boundaries are MODELS. The real label and native
 * ACK producer-token modules have separate tests; these do not claim RF. */
audio_result ws63_service_channel_parameters_request(ws63_service_channel *s,uint32_t g,uint32_t e,const audio_iob_wire *w,uint32_t *seq)
{
    assert(s==&service && g==9 && e==7 && !m.core.active && !s->parameter_result_pending);
    label(w->tag);++s->parameter_requested_epoch;s->parameter_result_pending=1;
    s->parameter_result=(ws63_parameter_result){.generation=g,.epoch=e,.sequence=s->parameter_requested_epoch,.tag=(uint8_t)w->tag,.accepted=1};
    *seq=s->parameter_requested_epoch;return AUDIO_OK;
}
audio_result ws63_service_channel_parameters_take(ws63_service_channel *s,uint32_t g,uint32_t seq,ws63_parameter_result *out)
{
    assert(s==&service && g==9);if(!s->parameter_result_pending)return AUDIO_E_BUSY;
    assert(seq==s->parameter_result.sequence);*out=s->parameter_result;s->parameter_result_pending=0;return AUDIO_OK;
}
audio_result ws63_service_channel_event(ws63_service_channel *s,uint32_t g,ws63_llcp_event e,uint16_t op,const audio_iob_wire *w,audio_result r)
{ assert(s==&service && g==9 && e==WS63_LLCP_RX && op==0x23 && r==AUDIO_OK);label(w->tag);return AUDIO_OK; }
audio_result ws63_native_iob_update_control_event(ws63_native_iob_update *sel,audio_iob_update_owner *o,
    uint32_t g,ws63_llcp_event e,uint16_t op,const audio_iob_wire *w,audio_result r,uint64_t time,uint64_t deadline)
{
    assert(sel==&m.select && o==&m.core && g==9 && e==WS63_LLCP_RX && r==AUDIO_OK);
    return audio_iob_update_on_event(o,g,7,0,AUDIO_UPDATE_RX,op,w,time,deadline);
}
#ifdef WS63_TEST_MEDIA_FRONTEND
static void media_frontend_setup(void);
static void media_frontend_frame(void);
static void media_frontend_group(uint64_t group);
#endif
static void frontend_setup(unsigned side)
{
    setup(side,10);memset(&m,0,sizeof(m));
    service_owner=(audio_as_owner){.generation=9,.active=1,.associated=3};
    service.owner=&service_owner;service.generation=9;service.acb=1;service.role=(uint8_t)side;
    service.bound=service.ready=service.tx_open=service.rx.initialized=1;service.task=15;service.wire=original();
    label_owner.labels[5].valid=0;radio_valid=10;radio_read_delay=1058;release_delay=1058;
    radio_read_pulse=1;delivery_reads=prints=0;
    delivery=(ws63_llcp_delivery){.token.generation=9};
#ifdef WS63_TEST_MEDIA_FRONTEND
    media_frontend_setup();
#endif
}
static void incoming(uint16_t op,unsigned tag,int phase)
{
    uint64_t last=cursor.next_group+20u;
    audio_iob_wire w={.set_id=2,.group_id=3,.tag=tag};
    if(op==0x26){w.instant=(uint32_t)(channel.wire.instant+(last-m.select.origin_group)*80u)&AUDIO_RADIO_MASK;w.update_offset=(uint32_t)(80+phase);}
    delivery.opcode=op;
    assert(ws63_service_update_event(&service,9,WS63_LLCP_RX,op,&w,AUDIO_OK)==AUDIO_OK);
}
static void frontend_normal(unsigned side)
{
    frontend_setup(side);
#ifdef WS63_TEST_MEDIA_FRONTEND
    unsigned witnesses=0;
#endif
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && m.bound);
    for(unsigned steps=0;steps<150 && !service.update.done;steps++) {
        ++now;
        if(side && !service.update.used && !m.core.active){label(0);incoming(0x26,0,1);}
        if(side && service.update.used==1 && !service.update.radio_wait && !m.core.active)label(1);
        if(!side && service.update.used==1 && service.update.request_pending && !service.update.label_pending && !m.core.active)incoming(0x25,1,-1);
        assert(ws63_service_update_poll(&service,0)==AUDIO_OK);
        if(m.core.sent && !m.core.acked) {
            assert(audio_iob_update_on_event(&m.core,9,7,m.core.sequence,AUDIO_UPDATE_TX_ACK,m.core.tx_opcode,NULL,++now,m.core.deadline_us)==AUDIO_OK);
            m.select.control_acked=1;
        }
        if(side && m.core.sent && m.core.tx_opcode==0x25 && !m.core.received)incoming(0x26,m.core.tag,-1);
        if(published && !programmed.verified && !programmed.fault) {
#ifdef WS63_TEST_MEDIA_FRONTEND
            /* A genuine new-group consumer may return BEFORE old-prefix and
             * control retirement. It cannot witness later continuation. */
            media_frontend_group(programmed.last_old_group+1u);
#endif
            native_finish();
        }
        if(service.update.radio_wait) {
#ifdef WS63_TEST_MEDIA_FRONTEND
            if(witnesses<service.update.used) {
                uint64_t deadline=service.update.deadline_us;
                ++radio_valid;
                assert(ws63_service_update_poll(&service,0)==AUDIO_OK);
                assert(service.update.radio_wait && !service.update.done && !service.update.formal_valid);
                assert(service.update.deadline_us==deadline); /* no timeout sliding */
                ++witnesses;
            }
            media_frontend_frame();
#endif
            ++radio_valid;
        }
        if(service.update.used==1 && !m.core.active && m.retired)published=0;
    }
    assert(service.update.done && service.update.used==2 && !service.update.fault && !service.update.overflow);
    assert(ws63_service_update_quiet(&service) && !rx_held && !tx_held && !schedule_held && m.core.revision==3);
    assert(service.tx_open && service.rx.initialized && service_owner.associated==3 && !prints);
    for(unsigned i=0;i<2;i++) {
        const ws63_service_update_record *v=&service.update.record[i];audio_iob_wire a,b,ind;
        assert(v->result.applied && !v->result.result && v->valid_after>v->valid_before && v->radio_us>=v->completed_us);
#ifdef WS63_TEST_MEDIA_FRONTEND
        assert(v->completed_us<=v->barrier_us && v->barrier_us<=v->formal_us && v->formal_us<=v->radio_us);
#endif
        assert(audio_iob_wire_decode(0x22,v->old_wire,56,&a)==AUDIO_OK && audio_iob_wire_decode(0x22,v->new_wire,56,&b)==AUDIO_OK);
        assert(audio_iob_wire_decode(0x26,v->indication,9,&ind)==AUDIO_OK && ind.update_offset==(i?79u:81u));
        assert(a.group_interval==80 && b.group_interval==80 && a.first_sdu==b.first_sdu && a.instant!=b.instant);
        if(i)assert(!memcmp(v->old_wire,service.update.record[0].new_wire,56));
    }

#if defined(WS63_TEST_MEDIA_FRONTEND) && defined(WS63_AUDIO_PCM_TX_RESERVE)
    active_phase_return(side);
#endif
    assert(ws63_service_update_report(&service)==AUDIO_E_BUSY && !prints);
    channel.owned=service.tx_open=service.rx.initialized=0;
    assert(ws63_service_update_report(&service)==AUDIO_OK && prints);unsigned old_prints=prints;
    assert(ws63_service_update_report(&service)==AUDIO_OK && prints==old_prints);
    audio_iob_wire third={.set_id=2,.group_id=3,.tag=2};
    assert(ws63_service_update_event(&service,9,WS63_LLCP_RX,side?0x26:0x25,&third,AUDIO_OK)==AUDIO_E_STATE);
    assert(!m.core.active && service.needs_parent_close && ws63_service_update_quiet(&service));
}
static void deferred_ingress(void)
{
    frontend_setup(1);assert(ws63_service_update_poll(&service,0)==AUDIO_OK);label(0);
    label_owner.finished=1;incoming(0x26,0,1);assert(service.update.deferred.valid && delivery_reads==1);
    uint64_t deadline=service.update.deferred.deadline_us;now+=10;incoming(0x26,0,1);
    assert(service.update.deferred.deadline_us==deadline && delivery_reads==2);
    label_owner.finished=0;
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && !service.update.deferred.valid && m.core.deadline_us==deadline);
    assert(delivery_reads==2); /* Never query original callback provenance later. */
    audio_result cancelled=ws63_service_update_poll(&service,1);
    assert(cancelled==AUDIO_OK || cancelled==AUDIO_E_CANCELLED);
    while(m.core.active)assert(ws63_service_update_poll(&service,1)==AUDIO_OK || service.update.fault);
    assert(ws63_service_update_quiet(&service));
    frontend_setup(1);label_owner.finished=1;delivery.opcode=0x26;delivery.token.serial=99;
    audio_iob_wire w={.set_id=2,.group_id=3,.tag=0};
    assert(ws63_service_update_event(&service,9,WS63_LLCP_RX,0x26,&w,AUDIO_OK)==AUDIO_E_STALE);
    assert(!service.update.deferred.valid && service.needs_parent_close);
}
int main(void)
{
    /* Keep the full installer cancellation model reachable in this variant. */
    normal(0,10);cancellations();waits();map_prefix();cursor_snapshot_retry();frontend_normal(0);frontend_normal(1);deferred_ingress();
    frontend_setup(0);service.media_enabled=1;
    assert(ws63_service_update_poll(&service,0)==AUDIO_E_STATE && !m.bound && !rx_held && !tx_held);
    puts("empty-ISO integration owner: MODEL ONLY; transport/PHY/RX boundaries modeled");return 0;
}
#endif
