#include "ws63_native_iob_update_internal.h"
#include "soc_osal.h"
#include <string.h>

static int overlaps(const void *a,size_t an,const void *b,size_t bn)
{
    uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    return x<=y?y-x<an:x-y<bn;
}
static int output_ok(const ws63_native_iob_update *m,const void *p,size_t n)
{ return !overlaps(p,n,m,sizeof(*m)) && !overlaps(p,n,m->channel,sizeof(*m->channel)); }
static audio_result wire(const audio_iob_wire *w,uint8_t bytes[56])
{
    size_t n=0;audio_result r=audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,w,bytes,56,&n);
    if(r!=AUDIO_OK)return AUDIO_E_DATA;
    return n==56?AUDIO_OK:AUDIO_E_DATA;
}
audio_result ws63_iob_update_position(ws63_native_iob_update *m,ws63_iob_schedule_position *position)
{
    if(m->needs_parent_close)return AUDIO_E_STATE;
    ws63_native_channel *c=m->channel;
    if(c->task!=m->task || c->generation!=m->generation || c->epoch!=m->epoch ||
       c->build.map_installation!=m->installation || c->crypto_epoch!=m->crypto_epoch)return AUDIO_E_STALE;
    if(c->plan.config.generation!=m->generation || c->plan.config.crypto_epoch!=m->crypto_epoch ||
       c->plan.config.parent_acb!=c->acb || c->plan.config.group_ticks!=c->wire.group_interval)return AUDIO_E_STALE;
    if(c->state!=WS63_CHANNEL_LINK_READY || !c->owned || c->native_retired || c->stop_requested ||
       c->fault || c->needs_parent_close || c->polling)return AUDIO_E_STATE;
    audio_result r=ws63_native_iob_schedule_position(c->handle,m->generation,m->installation,position);
    if(r!=AUDIO_OK)return r;
    if(position->generation!=m->generation || position->installation!=m->installation ||
       position->crypto_epoch!=m->crypto_epoch || position->handle!=c->handle ||
       position->parent_acb!=c->acb || position->role!=c->plan.config.role ||
       position->next_event!=(uint16_t)position->next_group)return AUDIO_E_DATA;
    return AUDIO_OK;
}
audio_result ws63_iob_update_live(ws63_native_iob_update *m,const audio_iob_wire *current,
    uint32_t revision,ws63_iob_schedule_position *position)
{
    if(revision!=m->revision || m->channel->origin_group!=m->origin_group)return AUDIO_E_STALE;
    audio_result r=ws63_iob_update_position(m,position);if(r!=AUDIO_OK)return r;
    uint8_t bytes[56];r=wire(current,bytes);
    if(r==AUDIO_OK && memcmp(bytes,m->accepted,56))r=AUDIO_E_STALE;
    if(r==AUDIO_OK)r=wire(&m->channel->wire,bytes);
    if(r==AUDIO_OK && memcmp(bytes,m->accepted,56))r=AUDIO_E_STALE;
    return r;
}
audio_result ws63_native_iob_update_select_bind(ws63_native_iob_update *m,
    ws63_native_channel *c,const ws63_iob_update_window *window)
{
    if(!m || !c || !window)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt() || c->task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(m->bound)return AUDIO_E_BUSY;
    if(overlaps(m,sizeof(*m),c,sizeof(*c)) || overlaps(m,sizeof(*m),window,sizeof(*window)))return AUDIO_E_ARGUMENT;
    if(!window->minimum || window->minimum>window->lead || window->lead>window->last || window->last>64)
        return AUDIO_E_ARGUMENT;
    /* Binding creates revision1 from the initial OPEN. Rebinding to an
     * already updated wire would lose its accepted revision/history. */
    if(c->origin_group)return AUDIO_E_STALE;
    if(c->wire.slot!=4)return AUDIO_E_UNSUPPORTED;
    if(!c->wire.group_interval || c->wire.group_interval!=c->plan.config.group_ticks ||
       (uint32_t)(window->last+1u)*c->wire.group_interval>AUDIO_RADIO_PROJECTION_MAX_TICKS)
        return AUDIO_E_UNSUPPORTED;
    if(!c->generation || !c->epoch || !c->build.map_installation || c->plan.config.generation!=c->generation ||
       c->plan.config.parent_acb!=c->acb || c->plan.config.crypto_epoch!=c->crypto_epoch)return AUDIO_E_STATE;
    ws63_native_iob_update staged={.channel=c,.window=*window,.generation=c->generation,
        .epoch=c->epoch,.installation=c->build.map_installation,.crypto_epoch=c->crypto_epoch,
        .task=osal_get_current_tid(),.revision=1,.bound=1};
    audio_result r=wire(&c->wire,staged.accepted);if(r!=AUDIO_OK)return r;
    ws63_iob_schedule_position position;
    r=ws63_iob_update_live(&staged,&c->wire,1,&position);
    if(r==AUDIO_OK)*m=staged;
    return r;
}
audio_result ws63_iob_update_enter(ws63_native_iob_update *m)
{
    if(!m || !m->bound || !m->channel)return AUDIO_E_STATE;
    if(osal_in_interrupt() || m->task!=osal_get_current_tid() || m->busy)return AUDIO_E_CONTEXT;
    m->busy=1;return AUDIO_OK;
}
static audio_result tick(const audio_iob_wire *current,uint64_t origin,uint64_t ordinal,uint32_t *out)
{
    if(ordinal<origin)return AUDIO_E_STALE;
    uint64_t relative=ordinal-origin;
    if(relative>(UINT64_MAX-current->instant)/current->group_interval)return AUDIO_E_DATA;
    *out=(uint32_t)((current->instant+relative*current->group_interval)&AUDIO_RADIO_MASK);return AUDIO_OK;
}
static audio_result range(const ws63_native_iob_update *m,const audio_iob_wire *current,
    const ws63_iob_schedule_position *p,uint64_t *first,uint64_t *last)
{
    if(p->next_group<m->origin_group || p->next_group>UINT64_MAX-m->window.last)return AUDIO_E_DATA;
    *first=p->next_group+m->window.minimum;*last=p->next_group+m->window.last;
    uint32_t checked;return tick(current,m->origin_group,*last,&checked);
}
static audio_result final_position(ws63_native_iob_update *m,const audio_iob_wire *current,
    uint32_t revision,const ws63_iob_schedule_position *before,uint64_t selected)
{
    ws63_iob_schedule_position after;audio_result r=ws63_iob_update_live(m,current,revision,&after);
    if(r!=AUDIO_OK)return r;
    if(after.next_group<before->next_group || after.tx_counter<before->tx_counter)return AUDIO_E_DATA;
    if(after.next_group>UINT64_MAX-m->window.minimum || selected<after.next_group+m->window.minimum)
        return AUDIO_E_BUSY;
    return AUDIO_OK;
}
audio_result ws63_native_iob_update_choose(void *user,const audio_iob_wire *current,uint32_t revision,
    uint8_t tag,audio_iob_wire *out,uint64_t *ordinal)
{
    ws63_native_iob_update *m=user;if(!current || !out || !ordinal || tag>15)return AUDIO_E_ARGUMENT;
    audio_result r=ws63_iob_update_enter(m);if(r!=AUDIO_OK)return r;
    if(!output_ok(m,out,sizeof(*out)) || !output_ok(m,ordinal,sizeof(*ordinal)) ||
       overlaps(out,sizeof(*out),current,sizeof(*current)) || overlaps(ordinal,sizeof(*ordinal),current,sizeof(*current)) ||
       overlaps(out,sizeof(*out),ordinal,sizeof(*ordinal)))r=AUDIO_E_ARGUMENT;
    ws63_iob_schedule_position p;uint64_t first,last,selected=0;uint32_t instant=0;
    if(r==AUDIO_OK)r=ws63_iob_update_live(m,current,revision,&p);
    if(r==AUDIO_OK && p.role!=0)r=AUDIO_E_STATE;
    if(r==AUDIO_OK)r=range(m,current,&p,&first,&last);
    if(r==AUDIO_OK) { selected=p.next_group+m->window.lead;r=tick(current,m->origin_group,selected,&instant); }
    if(r==AUDIO_OK)r=final_position(m,current,revision,&p,selected);
    int32_t offset=(int32_t)current->group_interval+m->phase_ticks;
    if(r==AUDIO_OK && (offset<=0 || offset>65535 ||
       (uint32_t)m->window.last*current->group_interval+(uint32_t)offset>AUDIO_RADIO_PROJECTION_MAX_TICKS))r=AUDIO_E_UNSUPPORTED;
    if(r==AUDIO_OK) {
        *out=(audio_iob_wire){.set_id=current->set_id,.group_id=current->group_id,.tag=tag,
            .instant=instant,.update_offset=(uint32_t)offset};
        *ordinal=selected;
    }
    m->busy=0;return r;
}
audio_result ws63_native_iob_update_resolve(void *user,const audio_iob_wire *current,uint32_t revision,
    const audio_iob_wire *indication,uint64_t *ordinal)
{
    ws63_native_iob_update *m=user;if(!current || !indication || !ordinal)return AUDIO_E_ARGUMENT;
    audio_result r=ws63_iob_update_enter(m);if(r!=AUDIO_OK)return r;
    if(!output_ok(m,ordinal,sizeof(*ordinal)) || overlaps(ordinal,sizeof(*ordinal),current,sizeof(*current)) ||
       overlaps(ordinal,sizeof(*ordinal),indication,sizeof(*indication)))r=AUDIO_E_ARGUMENT;
    uint8_t bytes[9];size_t n=0;
    if(r==AUDIO_OK && audio_iob_wire_encode(AUDIO_IOB_UPDATE_IND,indication,bytes,sizeof(bytes),&n)!=AUDIO_OK)r=AUDIO_E_DATA;
    if(r==AUDIO_OK && (indication->set_id!=current->set_id || indication->group_id!=current->group_id))r=AUDIO_E_STALE;
    if(r==AUDIO_OK && (uint32_t)m->window.last*current->group_interval+indication->update_offset>
            AUDIO_RADIO_PROJECTION_MAX_TICKS)r=AUDIO_E_UNSUPPORTED;
    ws63_iob_schedule_position p;uint64_t first=0,last=0,selected=0;int found=0;
    if(r==AUDIO_OK)r=ws63_iob_update_live(m,current,revision,&p);
    if(r==AUDIO_OK && p.role!=1)r=AUDIO_E_STATE;
    if(r==AUDIO_OK)r=range(m,current,&p,&first,&last);
    if(r==AUDIO_OK) {
        for(uint64_t i=first;;i++) {
            uint32_t instant;r=tick(current,m->origin_group,i,&instant);if(r!=AUDIO_OK)break;
            if(instant==indication->instant) { selected=i;found=1;break; }
            if(i==last)break;
        }
        if(r==AUDIO_OK && !found)r=AUDIO_E_STALE;
    }
    if(r==AUDIO_OK)r=final_position(m,current,revision,&p,selected);
    if(r==AUDIO_OK)*ordinal=selected;
    m->busy=0;return r;
}

audio_result ws63_native_iob_update_commit(ws63_native_iob_update *m,const audio_iob_update_owner *o)
{
    if(!o)return AUDIO_E_ARGUMENT;
    audio_result r=ws63_iob_update_enter(m);if(r!=AUDIO_OK)return r;
    if(!output_ok(m,o,sizeof(*o)))r=AUDIO_E_ARGUMENT;
    else if(!o->bound || o->ops.user!=m || o->generation!=m->generation || o->iso_epoch!=m->epoch ||
        o->crypto_epoch!=m->crypto_epoch || o->role!=m->channel->plan.config.role)r=AUDIO_E_STALE;
    else if(o->active || m->control_owned || m->map_owned || !o->finished)r=AUDIO_E_BUSY;
    else if(o->result!=AUDIO_OK || o->negative || o->poisoned || o->needs_parent_close ||
        !o->applied || !o->armed || !o->sequence || !o->prepared_valid || !o->identity_floor_valid ||
        (!o->role && (!o->sent || !o->acked)) ||
        (o->role && (!o->received || (o->sent && !o->acked))))r=AUDIO_E_STATE;
    else if(o->sent && (m->control_sequence!=o->sequence || !m->control_acked ||
        m->control_opcode!=(o->role?AUDIO_IOB_UPDATE_REQ:AUDIO_IOB_UPDATE_IND) ||
        o->tx_opcode!=m->control_opcode))r=AUDIO_E_STALE;
    else if(m->revision==UINT32_MAX || o->procedure_revision!=m->revision || o->revision!=m->revision+1u ||
        o->prepared.last_old_group==UINT64_MAX || o->prepared.last_old_group<m->origin_group ||
        o->origin_group!=o->prepared.last_old_group+1u)r=AUDIO_E_STALE;
    if(r==AUDIO_OK && ((uint32_t)(m->window.last+1u)*o->current.group_interval>AUDIO_RADIO_PROJECTION_MAX_TICKS ||
        o->current.slot!=4 || !o->current.group_interval))r=AUDIO_E_UNSUPPORTED;
    audio_iob_wire old;uint8_t accepted[56],checked[56];uint32_t last=0;
    if(r==AUDIO_OK)r=audio_iob_wire_decode(AUDIO_IOB_ESTABLISH,m->accepted,56,&old);
    if(r==AUDIO_OK)r=tick(&old,m->origin_group,o->prepared.last_old_group,&last);
    const audio_iob_update_readback *b=&o->observed;
    if(r==AUDIO_OK && (last!=o->prepared.last_old_tick || b->generation!=m->generation ||
        o->indication.instant!=last || o->indication.tag!=o->tag || o->indication.set_id!=old.set_id ||
        o->indication.group_id!=old.group_id || !o->indication.update_offset ||
        ((last+o->indication.update_offset)&AUDIO_RADIO_MASK)!=o->current.instant ||
        b->iso_epoch!=m->epoch || b->crypto_epoch!=m->crypto_epoch ||
        b->old_revision!=m->revision || b->new_revision!=o->revision ||
        b->effective_tick!=o->current.instant || o->prepared.effective_tick!=o->current.instant ||
        b->last_old_group!=o->prepared.last_old_group || b->tx_identity_after<b->tx_identity_before ||
        b->rx_identity_after<b->rx_identity_before || o->tx_identity_floor!=b->tx_identity_after ||
        o->rx_identity_floor!=b->rx_identity_after))r=AUDIO_E_DATA;
    size_t n=0;
    if(r==AUDIO_OK && audio_iob_wire_encode(AUDIO_IOB_UPDATE_IND,&o->indication,checked,56,&n)!=AUDIO_OK)r=AUDIO_E_DATA;
    if(r==AUDIO_OK)r=wire(&o->current,accepted);
    if(r==AUDIO_OK && memcmp(accepted,b->establish,56))r=AUDIO_E_DATA;
    if(r==AUDIO_OK)r=wire(&o->prepared.establish,checked);
    if(r==AUDIO_OK && memcmp(accepted,checked,56))r=AUDIO_E_DATA;
    if(r==AUDIO_OK && m->channel->origin_group!=o->origin_group)r=AUDIO_E_STALE;
    if(r==AUDIO_OK)r=wire(&m->channel->wire,checked);
    if(r==AUDIO_OK && memcmp(accepted,checked,56))r=AUDIO_E_STALE;
    if(r==AUDIO_OK)r=wire(&m->channel->plan.plan.negotiated,checked);
    if(r==AUDIO_OK && (memcmp(accepted,checked,56) ||
        m->channel->plan.plan.generation!=m->generation ||
        m->channel->plan.plan.group_ticks!=o->current.group_interval))r=AUDIO_E_STALE;
    ws63_iob_schedule_position before,after;
    if(r==AUDIO_OK)r=ws63_iob_update_position(m,&before);
    if(r==AUDIO_OK && (before.next_group<=o->origin_group || before.tx_counter<b->tx_identity_after))r=AUDIO_E_BUSY;
    if(r==AUDIO_OK)r=ws63_iob_update_position(m,&after);
    if(r==AUDIO_OK && (after.next_group<before.next_group || after.tx_counter<before.tx_counter))r=AUDIO_E_DATA;
    if(r==AUDIO_OK) {
        memcpy(m->accepted,accepted,56);m->revision=o->revision;m->origin_group=o->origin_group;
    }
    m->busy=0;return r;
}
