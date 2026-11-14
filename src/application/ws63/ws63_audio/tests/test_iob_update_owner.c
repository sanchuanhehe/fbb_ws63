#include "audio_iob_update_owner.h"
#include "audio_radio_time.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

/* Explicit backend MODEL, not native ABI/readback or hardware success. Real
 * label codec/ownership and update preparation run on both modeled peers. */
typedef struct {
    audio_iob_update_owner *owner;
    audio_iob_wire packet;
    audio_iob_update_preparation plan;
    audio_iob_update_readback override;
    audio_result choose_result,resolve_result,validation,send_result,control,arm_result,read_result,cancel_result,retired;
    uint64_t ordinal,now,validation_delay,tx_base,rx_base;
    uint32_t crypto_epoch,old_revision,new_revision;
    uint16_t opcode;
    unsigned sends,arms,cancels,reads,validations;
    uint8_t retained,ready,override_readback,bad_tag;
} device;
typedef struct { audio_iob_labels gl,tl;audio_iob_update_owner g,t;device dg,dt;audio_iob_wire old; } fixture;
static void guarded(device *d)
{ assert(audio_iob_update_cancel(d->owner,AUDIO_E_CANCELLED)==AUDIO_E_CONTEXT); }
static audio_result label_validate(void *u,const audio_iob_wire *w)
{ (void)u;return w->receiver_order==1?AUDIO_OK:AUDIO_E_DATA; }
static audio_result label_send(void *u,uint16_t op,const audio_iob_wire *w)
{ device *d=u;d->packet=*w;d->opcode=op;return AUDIO_OK; }
static audio_result label_quiet(void *u) { (void)u;return AUDIO_OK; }
static audio_result clock_read(void *u,uint64_t *now)
{ device *d=u;guarded(d);*now=d->now;return AUDIO_OK; }
static audio_result choose(void *u,const audio_iob_wire *old,uint32_t revision,uint8_t tag,audio_iob_wire *w,uint64_t *ordinal)
{
    device *d=u;guarded(d);assert(revision==d->owner->revision);
    if(d->choose_result!=AUDIO_OK)return d->choose_result;
    if(d->ordinal<d->owner->origin_group)return AUDIO_E_STALE;
    *ordinal=d->ordinal;*w=(audio_iob_wire){.set_id=old->set_id,.group_id=old->group_id,
        .tag=tag+d->bad_tag,.instant=(uint32_t)((old->instant+(d->ordinal-d->owner->origin_group)*old->group_interval)&AUDIO_RADIO_MASK),.update_offset=old->group_interval};
    return AUDIO_OK;
}
static audio_result resolve(void *u,const audio_iob_wire *old,uint32_t revision,const audio_iob_wire *w,uint64_t *ordinal)
{
    device *d=u;guarded(d);assert(revision==d->owner->revision);
    if(d->resolve_result!=AUDIO_OK)return d->resolve_result;
    if(d->ordinal<d->owner->origin_group)return AUDIO_E_STALE;
    *ordinal=d->ordinal;
    return w->instant==(uint32_t)((old->instant+(d->ordinal-d->owner->origin_group)*old->group_interval)&AUDIO_RADIO_MASK)?AUDIO_OK:AUDIO_E_STALE;
}
static audio_result validate(void *u,const audio_iob_update_preparation *p,uint32_t revision,uint64_t deadline)
{
    device *d=u;guarded(d);++d->validations;assert(deadline==9000);d->now+=d->validation_delay;
    assert(p->establish.first_max_time==16 && revision==d->owner->revision);return d->validation;
}
static audio_result send(void *u,uint16_t op,const audio_iob_wire *w,uint32_t procedure,uint64_t deadline)
{
    device *d=u;guarded(d);assert(procedure==d->owner->sequence && deadline==9000 && d->now<deadline);
    if(d->send_result!=AUDIO_OK)return d->send_result;
    uint8_t bytes[9];size_t n=0;assert(audio_iob_wire_encode(op,w,bytes,sizeof(bytes),&n)==AUDIO_OK);
    assert(n==(op==AUDIO_IOB_UPDATE_REQ?3u:9u));
    ++d->sends;d->packet=*w;d->opcode=op;d->control=AUDIO_E_BUSY;return AUDIO_OK;
}
static audio_result control(void *u) { device *d=u;guarded(d);return d->control; }
static audio_result arm(void *u,const audio_iob_update_preparation *p,uint32_t old_revision,uint32_t new_revision,uint64_t deadline,uint8_t *retained)
{
    device *d=u;guarded(d);assert(deadline==9000 && d->now<deadline);++d->arms;*retained=d->retained;
    d->plan=*p;d->old_revision=old_revision;d->new_revision=new_revision;return d->arm_result;
}
static void fill_readback(device *d,audio_iob_update_readback *out)
{
    *out=(audio_iob_update_readback){.generation=1,.iso_epoch=7,.old_revision=d->old_revision,.new_revision=d->new_revision,
        .effective_tick=d->plan.effective_tick,.crypto_epoch=d->crypto_epoch,.last_old_group=d->plan.last_old_group,
        .tx_identity_before=d->tx_base,.tx_identity_after=d->tx_base+1u,.rx_identity_before=d->rx_base,.rx_identity_after=d->rx_base+1u};
    size_t n=0;assert(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&d->plan.establish,out->establish,sizeof(out->establish),&n)==AUDIO_OK);
}
static audio_result readback(void *u,audio_iob_update_readback *out)
{
    device *d=u;guarded(d);++d->reads;
    if(d->read_result!=AUDIO_OK)return d->read_result;
    if(!d->ready)return AUDIO_E_BUSY;
    if(d->override_readback){*out=d->override;return AUDIO_OK;}
    fill_readback(d,out);return AUDIO_OK;
}

static audio_result cancel(void *u,uint32_t revision)
{ device *d=u;guarded(d);assert(revision==d->owner->revision+1u);++d->cancels;return d->cancel_result; }
static audio_result retired(void *u,uint32_t revision)
{ device *d=u;guarded(d);assert(revision==d->owner->revision+1u);return d->retired; }
static audio_iob_wire current(void)
{
    return (audio_iob_wire){.set_id=2,.group_id=3,.instant=100,.slot=4,.group_interval=80,.event_interval=27,
        .events=1,.anchor_delay_us=8000,.reference_delay_us=6000,.receiver_order=1,.first_id=7,.second_id=7,
        .first_sdu=320,.second_sdu=320,.first_period_us=10000,.second_period_us=10000,.first_pdu=320,.second_pdu=320,
        .first_max_time=14,.second_max_time=13,.first_new_packets=1,.second_new_packets=1,.first_flush=1,.second_flush=1};
}
static void define_tag(fixture *f,uint8_t tag,uint64_t base)
{
    audio_iob_wire p=f->old;p.tag=tag;p.first_max_time=16;
    assert(audio_iob_labels_request(&f->gl,1,&p,base+0u,base+800u)==AUDIO_OK);
    assert(audio_iob_labels_poll(&f->gl,base+1u,1)==AUDIO_E_BUSY);
    assert(audio_iob_labels_event(&f->tl,1,AUDIO_LABEL_RX,0x23,&f->dg.packet,base+2u,base+800u)==AUDIO_OK);
    assert(audio_iob_labels_poll(&f->tl,base+3u,1)==AUDIO_E_BUSY);
    assert(audio_iob_labels_event(&f->gl,1,AUDIO_LABEL_RX,0x24,&f->dt.packet,base+4u,base+800u)==AUDIO_OK);
    assert(audio_iob_labels_event(&f->gl,1,AUDIO_LABEL_TX_ACK,0x23,NULL,base+5u,base+800u)==AUDIO_OK);
    assert(audio_iob_labels_event(&f->tl,1,AUDIO_LABEL_TX_ACK,0x24,NULL,base+5u,base+800u)==AUDIO_OK);
    assert(audio_iob_labels_poll(&f->gl,base+6u,1)==AUDIO_OK && audio_iob_labels_poll(&f->tl,base+6u,1)==AUDIO_OK);
    uint32_t seq;audio_result result;
    assert(audio_iob_labels_take(&f->gl,1,&seq,&result)==AUDIO_OK && result==AUDIO_OK);
    assert(audio_iob_labels_take(&f->tl,1,&seq,&result)==AUDIO_OK && result==AUDIO_OK);
}
static void setup(fixture *f)
{
    memset(f,0,sizeof(*f));f->old=current();
    f->dg=(device){.owner=&f->g,.ordinal=2,.crypto_epoch=77,.retained=1,.retired=AUDIO_E_BUSY,.tx_base=1000,.rx_base=2000};
    f->dt=(device){.owner=&f->t,.ordinal=2,.crypto_epoch=77,.retained=1,.retired=AUDIO_E_BUSY,.tx_base=1000,.rx_base=2000};
    audio_iob_label_ops g={&f->dg,label_validate,label_send,label_quiet},t={&f->dt,label_validate,label_send,label_quiet};
    assert(audio_iob_labels_bind(&f->gl,1,0,&g)==AUDIO_OK && audio_iob_labels_bind(&f->tl,1,1,&t)==AUDIO_OK);
    assert(audio_iob_labels_scope(&f->gl,7)==AUDIO_OK && audio_iob_labels_scope(&f->tl,7)==AUDIO_OK);
    define_tag(f,4,100);
    audio_iob_update_ops go={&f->dg,clock_read,choose,resolve,validate,send,control,arm,readback,cancel,retired};
    audio_iob_update_ops to=go;to.user=&f->dt;
    assert(audio_iob_update_bind(&f->g,&f->gl,&f->old,3,77,&go)==AUDIO_OK);
    assert(audio_iob_update_bind(&f->t,&f->tl,&f->old,3,77,&to)==AUDIO_OK);
}
static audio_result poll_at(audio_iob_update_owner *m,uint64_t now,int ready)
{ ((device *)m->ops.user)->now=now;return audio_iob_update_poll(m,now,ready); }
static void tick(audio_iob_update_owner *m,uint64_t now)
{ assert(poll_at(m,now,1)==AUDIO_E_BUSY); }
static void ack(audio_iob_update_owner *m,device *d,uint64_t now)
{
    assert(audio_iob_update_on_event(m,1,7,m->sequence,AUDIO_UPDATE_TX_ACK,d->opcode,NULL,now,9000)==AUDIO_OK);
    d->control=AUDIO_OK;
}
static void publish(fixture *f)
{
    assert(audio_iob_update_request(&f->g,1,7,4,1000,9000)==AUDIO_OK);
    tick(&f->g,1001);tick(&f->g,1002);
    assert(f->dg.opcode==0x26 && f->g.revision==3 && !f->dg.arms);
}
static void arm_g(fixture *f)
{ publish(f);ack(&f->g,&f->dg,1003);tick(&f->g,1004);assert(f->dg.arms==1); }
static void complete(audio_iob_update_owner *m,device *d,uint64_t now)
{
    audio_iob_update_result out={0};assert(audio_iob_update_take(m,1,7,&out)==AUDIO_E_BUSY);
    d->ready=1;tick(m,now);assert(m->applied && m->revision==3 && m->origin_group==0);
    tick(m,now+1);assert(m->revision==3 && m->origin_group==0); /* readback is not retirement */
    d->retired=AUDIO_OK;assert(poll_at(m,now+2,1)==AUDIO_OK);
    assert(m->revision==4 && m->origin_group==3 && m->current.instant==340 && m->current.first_max_time==16);
    assert(audio_iob_update_take(m,1,7,&out)==AUDIO_OK && out.result==AUDIO_OK && out.applied &&
        out.old_revision==3 && out.new_revision==4 && out.committed_revision==4 && !out.needs_parent_close);
    assert(audio_iob_update_take(m,1,7,&out)==AUDIO_E_BUSY);
}
static void g_initiated(void)
{
    static fixture f;setup(&f);publish(&f);tick(&f.g,1003);assert(!f.dg.arms); /* no ACK */
    assert(audio_iob_update_on_event(&f.t,1,7,0,AUDIO_UPDATE_RX,0x26,&f.dg.packet,1000,9000)==AUDIO_OK);
    tick(&f.t,1001);tick(&f.t,1002);assert(f.dt.arms==1 && !f.dt.sends);
    ack(&f.g,&f.dg,1004);tick(&f.g,1005);assert(f.dg.arms==1);
    complete(&f.g,&f.dg,1006);complete(&f.t,&f.dt,1003);
}
static void t_requested(void)
{
    static fixture f;setup(&f);
    assert(audio_iob_update_request(&f.t,1,7,4,1000,9000)==AUDIO_OK);tick(&f.t,1001);
    assert(f.dt.opcode==0x25 && !f.dt.arms);
    assert(audio_iob_update_on_event(&f.g,1,7,0,AUDIO_UPDATE_RX,0x25,&f.dt.packet,1002,9000)==AUDIO_OK);
    assert(audio_iob_update_on_event(&f.g,1,7,0,AUDIO_UPDATE_RX,0x25,&f.dt.packet,1003,9999)==AUDIO_OK && f.g.deadline_us==9000);
    tick(&f.g,1004);tick(&f.g,1005);
    assert(audio_iob_update_on_event(&f.t,1,7,0,AUDIO_UPDATE_RX,0x26,&f.dg.packet,1006,9999)==AUDIO_OK);
    assert(f.t.deadline_us==9000);tick(&f.t,1007);tick(&f.t,1008);assert(!f.dt.arms);
    ack(&f.t,&f.dt,1009);tick(&f.t,1010);ack(&f.g,&f.dg,1006);tick(&f.g,1007);
    complete(&f.t,&f.dt,1011);complete(&f.g,&f.dg,1008);
}
static void cancellation(void)
{
    static fixture f;setup(&f);audio_iob_update_result out;
    assert(audio_iob_update_request(&f.g,1,7,4,1000,9000)==AUDIO_OK);
    assert(audio_iob_update_cancel(&f.g,AUDIO_E_CANCELLED)==AUDIO_OK);
    assert(poll_at(&f.g,1001,0)==AUDIO_OK && !f.dg.sends && !f.dg.cancels);
    assert(audio_iob_update_take(&f.g,1,7,&out)==AUDIO_OK && out.result==AUDIO_E_CANCELLED && !out.needs_parent_close && !out.applied);
    setup(&f);publish(&f);assert(audio_iob_update_cancel(&f.g,AUDIO_E_CANCELLED)==AUDIO_OK);
    tick(&f.g,1003);assert(!f.g.finished && !f.dg.arms && f.g.needs_parent_close);
    f.dg.control=AUDIO_OK;assert(poll_at(&f.g,1004,0)==AUDIO_OK);
    assert(audio_iob_update_take(&f.g,1,7,&out)==AUDIO_OK && out.result==AUDIO_E_CANCELLED && out.needs_parent_close);
    assert(audio_iob_update_request(&f.g,1,7,4,1005,9000)==AUDIO_E_STATE);
    setup(&f);arm_g(&f);assert(audio_iob_update_cancel(&f.g,AUDIO_E_STATE)==AUDIO_OK);
    tick(&f.g,1005);tick(&f.g,1006);assert(f.dg.cancels==1 && !f.g.finished);
    f.dg.retired=AUDIO_OK;assert(poll_at(&f.g,1007,0)==AUDIO_OK && f.g.revision==3);
}
static void arm_failures(void)
{
    static fixture f;
    const audio_result statuses[]={AUDIO_E_SECURITY,AUDIO_E_BUSY,AUDIO_OK};
    for(unsigned i=0;i<3;i++) {
        setup(&f);publish(&f);ack(&f.g,&f.dg,1003);f.dg.arm_result=statuses[i];f.dg.retained=(uint8_t)(i!=2);
        tick(&f.g,1004);assert(f.g.negative && f.g.armed && f.g.needs_parent_close);
        tick(&f.g,1005);assert(f.dg.cancels==1);tick(&f.g,1006);assert(f.dg.arms==1 && !f.g.finished);
        f.dg.retired=AUDIO_OK;assert(poll_at(&f.g,1007,0)==AUDIO_OK);
    }
    setup(&f);publish(&f);ack(&f.g,&f.dg,1003);f.dg.arm_result=AUDIO_E_BUSY;f.dg.retained=0;
    tick(&f.g,1004);assert(!f.g.armed && !f.g.negative);
    f.dg.arm_result=AUDIO_OK;f.dg.retained=1;tick(&f.g,1005);assert(f.dg.arms==2 && f.g.deadline_us==9000);
}
static void invalid_readback(void)
{
    static fixture f;
    for(unsigned i=0;i<10;i++) {
        setup(&f);arm_g(&f);f.dg.ready=1;fill_readback(&f.dg,&f.dg.override);
        f.dg.override_readback=1;
        switch(i) {
        case 0:++f.dg.override.generation;break;
        case 1:++f.dg.override.iso_epoch;break;
        case 2:++f.dg.override.old_revision;break;
        case 3:++f.dg.override.new_revision;break;
        case 4:++f.dg.override.effective_tick;break;
        case 5:++f.dg.override.last_old_group;break;
        case 6:++f.dg.override.crypto_epoch;break;
        case 7:f.dg.override.tx_identity_after=999;break;
        case 8:f.dg.override.rx_identity_after=1999;break;
        default:f.dg.override.establish[0]^=1;break;
        }
        tick(&f.g,1005);assert(f.g.negative && f.g.result==AUDIO_E_DATA && f.g.revision==3 && !f.g.applied);
    }
}
static void timeout_and_reject(void)
{
    static fixture f;setup(&f);audio_iob_update_result out;
    assert(audio_iob_update_request(&f.t,1,7,4,1000,9000)==AUDIO_OK);tick(&f.t,1001);
    assert(audio_iob_update_on_event(&f.t,1,7,f.t.sequence,AUDIO_UPDATE_REJECT,0x25,NULL,1002,9000)==AUDIO_OK);
    tick(&f.t,1003);assert(!f.t.needs_parent_close);
    f.dt.control=AUDIO_OK;assert(poll_at(&f.t,1004,0)==AUDIO_OK);
    assert(audio_iob_update_take(&f.t,1,7,&out)==AUDIO_OK && out.result==AUDIO_E_UNSUPPORTED && !out.applied);
    setup(&f);publish(&f);tick(&f.g,9000);assert(f.g.result==AUDIO_E_TIMEOUT && f.g.needs_parent_close && !f.g.finished);
    f.dg.control=AUDIO_OK;assert(poll_at(&f.g,9001,0)==AUDIO_OK);
    setup(&f);arm_g(&f);f.dg.ready=1;tick(&f.g,1005);assert(f.g.applied && f.g.revision==3);
    tick(&f.g,9000);assert(f.dg.cancels==1);f.dg.retired=AUDIO_OK;
    assert(poll_at(&f.g,9001,0)==AUDIO_OK);
    assert(audio_iob_update_take(&f.g,1,7,&out)==AUDIO_OK && out.result==AUDIO_E_TIMEOUT && out.applied && out.committed_revision==3 && out.new_revision==4);
}
static void bad_events(void)
{
    static fixture f;setup(&f);audio_iob_wire ind={.tag=4,.set_id=2,.group_id=3,.instant=260,.update_offset=80};
    assert(audio_iob_update_on_event(&f.t,2,7,0,AUDIO_UPDATE_RX,0x26,&ind,1000,9000)==AUDIO_E_STALE);
    assert(audio_iob_update_on_event(&f.t,1,8,0,AUDIO_UPDATE_RX,0x26,&ind,1000,9000)==AUDIO_E_STALE);
    assert(audio_iob_update_on_event(&f.g,1,7,0,AUDIO_UPDATE_RX,0x26,&ind,1000,9000)==AUDIO_E_STATE);
    ind.group_id=4;assert(audio_iob_update_on_event(&f.t,1,7,0,AUDIO_UPDATE_RX,0x26,&ind,1000,9000)==AUDIO_E_STALE && !f.t.poisoned);
    ind.group_id=3;ind.tag=15;
    assert(audio_iob_update_on_event(&f.t,1,7,0,AUDIO_UPDATE_RX,0x26,&ind,1001,9000)==AUDIO_E_STATE && f.t.needs_parent_close);
    setup(&f);ind.tag=4;assert(audio_iob_update_on_event(&f.t,1,7,0,AUDIO_UPDATE_RX,0x26,&ind,1000,9000)==AUDIO_OK);
    assert(audio_iob_update_on_event(&f.t,1,7,0,AUDIO_UPDATE_RX,0x26,&ind,1001,9999)==AUDIO_OK && f.t.deadline_us==9000);
    ind.instant++;
    assert(audio_iob_update_on_event(&f.t,1,7,0,AUDIO_UPDATE_RX,0x26,&ind,1002,9000)==AUDIO_E_DATA && f.t.poisoned);
    setup(&f);ind.instant=260;
    assert(audio_iob_update_on_event(&f.t,1,7,0,AUDIO_UPDATE_RX,0x26,&ind,1000,9000)==AUDIO_OK);
    ind.tag=5;assert(audio_iob_update_on_event(&f.t,1,7,0,AUDIO_UPDATE_RX,0x26,&ind,1002,9000)==AUDIO_E_DATA && f.t.poisoned);
    setup(&f);publish(&f);assert(audio_iob_update_on_event(&f.g,1,7,f.g.sequence,AUDIO_UPDATE_TX_ACK,0x25,NULL,1003,9000)==AUDIO_E_STALE);
    assert(audio_iob_update_on_event(&f.g,1,7,f.g.sequence,AUDIO_UPDATE_TX_ACK,0x26,NULL,999,9000)==AUDIO_E_DATA && f.g.negative);
}
static void wrap_and_admission(void)
{
    static fixture f;setup(&f);f.dg.ordinal=UINT64_C(13421773);
    publish(&f);assert(f.dg.packet.instant==116);ack(&f.g,&f.dg,1003);tick(&f.g,1004);
    f.dg.ready=1;tick(&f.g,1005);f.dg.retired=AUDIO_OK;
    assert(poll_at(&f.g,1006,1)==AUDIO_OK && f.g.current.instant==196);
    setup(&f);audio_iob_update_result untouched={.sequence=123};
    assert(audio_iob_update_request(&f.g,2,7,4,1000,9000)==AUDIO_E_STALE);
    assert(audio_iob_update_request(&f.g,1,8,4,1000,9000)==AUDIO_E_STALE);
    assert(audio_iob_update_request(&f.g,1,7,15,1000,9000)==AUDIO_E_STATE && !f.g.active);
    assert(audio_iob_update_request(&f.g,1,7,4,1000,1000)==AUDIO_E_ARGUMENT);
    assert(audio_iob_update_request(&f.g,1,7,4,1000,2001001)==AUDIO_E_ARGUMENT);
    f.gl.active=1;assert(audio_iob_update_request(&f.g,1,7,4,1000,9000)==AUDIO_E_BUSY);f.gl.active=0;
    f.gl.labels[4].epoch=6;assert(audio_iob_update_request(&f.g,1,7,4,1000,9000)==AUDIO_E_STATE);
    assert(audio_iob_update_take(&f.g,1,7,&untouched)==AUDIO_E_BUSY && untouched.sequence==123);
    setup(&f);f.dg.choose_result=AUDIO_E_BUSY;
    assert(audio_iob_update_request(&f.g,1,7,4,1000,9000)==AUDIO_OK);
    tick(&f.g,1001);tick(&f.g,1002);assert(!f.dg.sends && f.g.deadline_us==9000);
    assert(poll_at(&f.g,9000,1)==AUDIO_OK && !f.g.needs_parent_close);
    setup(&f);f.g.revision=UINT32_MAX;
    assert(audio_iob_update_request(&f.g,1,7,4,1000,9000)==AUDIO_E_ARGUMENT);
    setup(&f);f.dg.bad_tag=1;
    assert(audio_iob_update_request(&f.g,1,7,4,1000,9000)==AUDIO_OK);
    tick(&f.g,1001);assert(f.g.negative && !f.dg.sends);
}
static void preflight_wall_crosses_deadline(void)
{
    static fixture f;setup(&f);
    assert(audio_iob_update_request(&f.g,1,7,4,1000,9000)==AUDIO_OK);tick(&f.g,1001);
    f.dg.validation_delay=8000;tick(&f.g,1002);
    assert(f.g.result==AUDIO_E_TIMEOUT && !f.dg.sends && !f.g.needs_parent_close);
    setup(&f);publish(&f);ack(&f.g,&f.dg,1003);
    f.dg.validation_delay=8000;tick(&f.g,1004);
    assert(f.g.result==AUDIO_E_TIMEOUT && !f.dg.arms && f.g.needs_parent_close);
}
static void consecutive_identity_floor(void)
{
    static fixture f;
    for(unsigned bad=0;bad<2;bad++) {
        setup(&f);arm_g(&f);complete(&f.g,&f.dg,1005);
        /* Both label owners are still valid for the same ISO; the peer need
         * not be installed to exercise this local serialized-owner model. */
        define_tag(&f,5,2000);
        f.dg.ready=0;f.dg.retired=AUDIO_E_BUSY;f.dg.ordinal=5;
        assert(f.g.origin_group==3);
        if(!bad){f.dg.tx_base=f.g.tx_identity_floor;f.dg.rx_base=f.g.rx_identity_floor;}
        assert(audio_iob_update_request(&f.g,1,7,5,3000,9000)==AUDIO_OK);
        tick(&f.g,3001);tick(&f.g,3002);
        assert(audio_iob_update_on_event(&f.g,1,7,1,AUDIO_UPDATE_TX_ACK,0x26,NULL,3003,9000)==AUDIO_E_STALE);
        assert(audio_iob_update_on_event(&f.g,1,7,1,AUDIO_UPDATE_REJECT,0x26,NULL,3003,9000)==AUDIO_E_STALE && !f.g.negative);
        ack(&f.g,&f.dg,3003);tick(&f.g,3004);
        f.dg.ready=1;tick(&f.g,3005);
        if(bad)assert(f.g.negative && f.g.needs_parent_close && f.g.revision==4);
        else {
            assert(f.g.applied && f.g.revision==4);f.dg.retired=AUDIO_OK;
            assert(poll_at(&f.g,3006,1)==AUDIO_OK && f.g.revision==5 && f.g.current.instant==580);
        }
    }
}
static void consecutive_origins(void)
{
    static fixture f;
    for(unsigned initiator=0;initiator<2;initiator++) {
        setup(&f);publish(&f);
        assert(audio_iob_update_on_event(&f.t,1,7,0,AUDIO_UPDATE_RX,0x26,&f.dg.packet,1000,9000)==AUDIO_OK);
        tick(&f.t,1001);tick(&f.t,1002);ack(&f.g,&f.dg,1003);tick(&f.g,1004);
        complete(&f.g,&f.dg,1005);complete(&f.t,&f.dt,1003);
        const uint64_t ordinals[]={5,9,13},origins[]={6,10,14};
        const uint32_t effective[]={580,1220,1540},periods[]={160,80,160};
        for(unsigned k=0;k<3;k++) {
            uint64_t base=2000u+k*1000u;uint8_t tag=(uint8_t)(5u+k);
            f.old.group_interval=periods[k];f.old.first_period_us=f.old.second_period_us=periods[k]*125u;
            define_tag(&f,tag,base-100u);
            device *ds[]={&f.dg,&f.dt};audio_iob_update_owner *owners[]={&f.g,&f.t};
            for(unsigned j=0;j<2;j++) {
                ds[j]->ordinal=ordinals[k];ds[j]->ready=0;ds[j]->retired=AUDIO_E_BUSY;
                ds[j]->tx_base=owners[j]->tx_identity_floor;ds[j]->rx_base=owners[j]->rx_identity_floor;
            }
            if(initiator) {
                assert(audio_iob_update_request(&f.t,1,7,tag,base,9000)==AUDIO_OK);tick(&f.t,base+1u);
                assert(audio_iob_update_on_event(&f.g,1,7,0,AUDIO_UPDATE_RX,0x25,&f.dt.packet,base+2u,9000)==AUDIO_OK);
            } else assert(audio_iob_update_request(&f.g,1,7,tag,base,9000)==AUDIO_OK);
            tick(&f.g,base+3u);tick(&f.g,base+4u);
            assert(f.dg.packet.instant==effective[k]-f.g.current.group_interval);
            assert(audio_iob_update_on_event(&f.t,1,7,0,AUDIO_UPDATE_RX,0x26,&f.dg.packet,base+5u,9000)==AUDIO_OK);
            tick(&f.t,base+6u);
            if(initiator)ack(&f.t,&f.dt,base+7u);
            tick(&f.t,base+8u);ack(&f.g,&f.dg,base+5u);tick(&f.g,base+6u);
            for(unsigned j=0;j<2;j++) {
                uint64_t old_origin=owners[j]->origin_group;
                assert(ds[j]->plan.last_old_group==ordinals[k] && ds[j]->plan.effective_tick==effective[k]);
                ds[j]->ready=1;tick(owners[j],base+10u);assert(owners[j]->origin_group==old_origin);
                tick(owners[j],base+11u);assert(owners[j]->origin_group==old_origin);
                ds[j]->retired=AUDIO_OK;assert(poll_at(owners[j],base+12u,1)==AUDIO_OK);
                assert(owners[j]->origin_group==origins[k] && owners[j]->current.instant==effective[k] &&
                    owners[j]->current.group_interval==periods[k] && owners[j]->revision==5u+k);
                audio_iob_update_result result;
                assert(audio_iob_update_take(owners[j],1,7,&result)==AUDIO_OK && result.result==AUDIO_OK && result.applied);
            }
        }
        /* A delayed indication from before this origin is not a new valid
         * schedule; neither retirement nor a stale label restarts ordinals. */
        f.dt.ordinal=2;audio_iob_wire late={.set_id=2,.group_id=3,.tag=4,.instant=260,.update_offset=80};
        assert(audio_iob_update_on_event(&f.t,1,7,0,AUDIO_UPDATE_RX,0x26,&late,6000,9000)==AUDIO_OK);
        tick(&f.t,6001);assert(f.t.negative && f.t.needs_parent_close && f.t.origin_group==14);
    }
}
int main(int argc,char **argv)
{
    if(argc==2 && !strcmp(argv[1],"origin")) {consecutive_origins();return 0;}assert(argc==1);
    g_initiated();t_requested();cancellation();arm_failures();invalid_readback();timeout_and_reject();bad_events();wrap_and_admission();preflight_wall_crosses_deadline();consecutive_identity_floor();
    puts("IOB0x25/26 asynchronous update owner: PASS (modeled backend; no native install)");return 0;
}
