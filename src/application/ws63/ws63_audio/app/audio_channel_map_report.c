#include "audio_channel_map_report.h"
#include "soc_osal.h"
#include "ws63_native_map.h"
#include "audio_map_timeline.h"
#include <string.h>
/* Called once from the existing serialized session retirement outlet. No
 * active-media output or large shared Host stack copy. Never borrow this
 * workspace to an ISR/callback; the native owner retains its own fixed rows. */
static ws63_iob_map_status status;
static void hex(const uint8_t *p,unsigned n,char *out)
{
    static const char digits[]="0123456789abcdef";
    for(unsigned i=0;i<n;i++){out[2*i]=digits[p[i]>>4];out[2*i+1]=digits[p[i]&15];}
    out[2*n]=0;
}
static __attribute__((noinline)) audio_result parent_maps(const ws63_native_channel *c,uint32_t installation,int historical)
{
    ws63_native_map_snapshot m={0};
    audio_result r=historical?ws63_native_llcp_map_retained(c->acb,c->generation,0,&m,NULL):
        ws63_native_llcp_map_snapshot(c->acb,c->generation,&m);
    uint32_t latest=r==AUDIO_OK?m.revision:0;
    unsigned count=latest>AUDIO_MAP_HISTORY?AUDIO_MAP_HISTORY:(unsigned)latest;
    osal_printk("[AUDIOCTRL] CHANNEL_PARENT_MAP_SCOPE version=1 parent=%u child=%u role=%u handle=%u installation=%u result=%d latest=%u count=%u truncated=%u irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,installation,r,latest,count,(unsigned)(latest>AUDIO_MAP_HISTORY));
    for(unsigned i=0;i<count;i++) {
        uint32_t revision=latest-count+1u+i;
        audio_map_transition entry;
        r=historical?ws63_native_llcp_map_retained(c->acb,c->generation,revision,&m,&entry):
            ws63_native_llcp_map_revision(c->acb,c->generation,revision,&m);
        if(r==AUDIO_OK && (m.generation!=c->generation || m.revision!=revision))r=AUDIO_E_STALE;
        if(r==AUDIO_OK && !historical)r=ws63_native_llcp_map_transition(c->acb,c->generation,revision,&entry);
        if(r==AUDIO_OK && (entry.instant!=m.instant || memcmp(entry.old_map,m.old_map,10) ||
           memcmp(entry.new_map,m.new_map,10)))r=AUDIO_E_DATA;
        if(r!=AUDIO_OK)return r;
        char old[21],next[21];hex(m.old_map,10,old);hex(m.new_map,10,next);
        osal_printk("[AUDIOCTRL] PARENT_MAP_TRANSITION version=1 parent=%u child=%u role=%u handle=%u installation=%u result=%d revision=%u effective=%u queued=%u refreshed=%u pre=%u applied=%u acked=%u late=%u failed=%u approved=%u settled=%u old=%s new=%s irq=0\r\n",
            c->generation,c->epoch,c->parent.reference.role,c->handle,installation,r,m.revision,m.instant,
            m.queued,m.refreshed,m.pre,m.effective,m.acked,m.late,m.failed,m.approved,
            (unsigned)entry.settled,old,next);
    }
    return r;
}
static __attribute__((noinline)) audio_result channel_map_row(const ws63_native_channel *c,const char *tag,
    unsigned kind,unsigned index)
{
    ws63_iob_map_trace h;ws63_iob_event_observation o;
    audio_result r=ws63_native_iob_map_trace_read(c->handle,c->generation,kind,index,&h,&o);
    if(r!=AUDIO_OK)return r;
    char selected[21],live[21];hex(o.sed_map,10,selected);hex(o.live_map,10,live);
    osal_printk("[AUDIOCTRL] %s version=1 parent=%u child=%u role=%u handle=%u installation=%u sample=%u ordinal=%u local=%u local_fine=%u begin=%u begin_fine=%u remote=%u remote_fine=%u counter=%u revision=%u effective=%u ref=%u age=%llu span=%u before=%u after=%u lm_after=%u native=%d selected=%s live=%s irq=0\r\n",
        tag,c->generation,c->epoch,c->parent.reference.role,c->handle,h.installation,index,o.ordinal,
        o.local_tick,o.fine,(o.local_tick-1u)&AUDIO_RADIO_MASK,o.fine%125u,o.remote_tick,o.remote_fine,
        o.event,o.revision,o.instant,o.reference_sequence,(unsigned long long)o.reference_age_us,
        o.span_us,o.map_before_native,o.map_after_native,o.lm_after_native,o.native_result,selected,live);
    return AUDIO_OK;
}
static audio_result map_report(const ws63_native_channel *c,int historical)
{
    if(!c)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt() || c->task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(c->state!=(historical?WS63_CHANNEL_FAULTED:WS63_CHANNEL_CLOSED) ||
       c->owned || !c->native_retired)return AUDIO_E_BUSY;
    ws63_iob_map_trace h={0};
    audio_result r=ws63_native_iob_map_status(c->handle,c->generation,&status);
    audio_result trace=ws63_native_iob_map_trace_read(c->handle,c->generation,WS63_IOB_MAP_CURRENT,0,&h,NULL);
    if(r==AUDIO_OK)r=trace;
    if(r==AUDIO_OK && (!c->build.map_installation || h.installation!=c->build.map_installation))r=AUDIO_E_STALE;
    osal_printk("[AUDIOCTRL] CHANNEL_MAP_SCOPE version=1 parent=%u child=%u role=%u handle=%u installation=%u result=%d events=%u switches=%u fault=%d startup=%u capacity=8 changes=%u kept=%u change_capacity=8 overflow=%u invalid=%u saturated=%u irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,h.installation,r,
        r==AUDIO_OK?status.events:0,r==AUDIO_OK?status.switches:0,r==AUDIO_OK?status.fault:r,
        r==AUDIO_OK?status.startup_count:0,h.changes,h.used,h.overflow,h.invalid,h.saturated);
    if(r!=AUDIO_OK)return r;
    ws63_open_map_status arb={0};
    audio_result ar=ws63_native_llcp_open_map_read(c->acb,c->generation,&arb);
    osal_printk("[AUDIOCTRL] OPEN_MAP_ARBITER version=1 parent=%u child=%u role=%u handle=%u installation=%u result=%d generation=%u scope=%u procedure=%u serial=%u held=%u ended=%u deferred=%u restores=%u fault=%d started_us=%llu deadline_us=%llu released_us=%llu irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,h.installation,ar,arb.generation,
        arb.scope,arb.procedure,arb.serial,arb.held,arb.ended,arb.deferred,arb.restores,arb.fault,
        (unsigned long long)arb.started_us,(unsigned long long)arb.deadline_us,(unsigned long long)arb.released_us);
    if(ar!=AUDIO_OK)return ar;
    osal_printk("[AUDIOCTRL] OPEN_MAP_ENTRY version=2 parent=%u child=%u role=%u handle=%u installation=%u generation=%u scope=%u serial=%u calls=%u held_calls=%u irq_calls=%u other_owner=%u existing=%u unavailable=%u map_queued_held=%u event=%u destination=%u parent_table=%u parent_state=%u owner_tid=%d caller_tid=%d first_held_tid=%d reason=%u first_reason=%u saturated=%u irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,h.installation,arb.generation,arb.scope,arb.serial,
        arb.entry_calls,arb.held_calls,arb.irq_calls,arb.other_owner,arb.existing,arb.unavailable,
        arb.map_queued_held,arb.request_event,arb.request_destination,arb.parent_table,arb.parent_state,arb.owner_tid,arb.caller_tid,
        arb.first_held_tid,arb.last_reason,arb.first_held_reason,arb.saturated);
    uint8_t wire[56];size_t n=0;char plan[21],encoded[113];
    r=audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&c->wire,wire,sizeof(wire),&n);
    if(r!=AUDIO_OK || n!=56)return AUDIO_E_DATA;
    hex(c->plan.config.sed_map,10,plan);hex(wire,56,encoded);
    osal_printk("[AUDIOCTRL] PLAN_MAP version=1 parent=%u child=%u role=%u handle=%u installation=%u anchor=%u group=%u reservation=%u map=%s wire=%s irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,h.installation,c->wire.instant,
        c->wire.group_interval,(unsigned)c->plan.config.reservation_ticks*125u,plan,encoded);
    const ws63_first_map *f=&c->plan.config.first_map;char bound_map[21];hex(f->sed_map,10,bound_map);
    osal_printk("[AUDIOCTRL] FIRST_MAP_BIND version=1 parent=%u child=%u role=%u handle=%u installation=%u valid=%u bound_parent=%u acb=%u head=%u revision=%u effective=%u begin=%u begin_fine=%u remote=%u remote_fine=%u span=%u ref=%u age=%llu map=%s irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,h.installation,f->valid,f->generation,f->acb,
        f->head_revision,f->revision,f->instant,f->local_begin.coarse,f->local_begin.fine_us,
        f->remote_begin.coarse,f->remote_begin.fine_us,f->span_us,f->reference_sequence,
        (unsigned long long)f->reference_age_us,bound_map);
    audio_result parent=parent_maps(c,h.installation,historical);
    for(unsigned i=0;i<status.startup_count && i<8 && r==AUDIO_OK;i++)
        r=channel_map_row(c,i?"STARTUP_EVENT_MAP":"FIRST_EVENT_MAP",WS63_IOB_MAP_STARTUP,i);
    if(r==AUDIO_OK && status.events)r=channel_map_row(c,"CURRENT_MAP",WS63_IOB_MAP_CURRENT,0);
    for(unsigned i=0;i<h.used && i<WS63_IOB_MAP_CHANGE_CAPACITY && r==AUDIO_OK;i++) {
        r=channel_map_row(c,"BEFORE_TRANSITION_MAP",WS63_IOB_MAP_BEFORE_CHANGE,i);
        if(r==AUDIO_OK)r=channel_map_row(c,"TRANSITION_MAP",WS63_IOB_MAP_CHANGE,i);
    }
    return r==AUDIO_OK?parent:r;
}
audio_result audio_channel_map_report(const ws63_native_channel *c)
{ return map_report(c,0); }
audio_result audio_channel_clock_retry_report(const ws63_native_channel *c)
{
    if(!c || !c->generation || !c->epoch)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt() || c->task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(c->owned || (c->state!=WS63_CHANNEL_CLOSED && c->state!=WS63_CHANNEL_FAULTED))return AUDIO_E_BUSY;
    const ws63_channel_clock_retry *q=&c->clock_retry;
    osal_printk("[AUDIOCTRL] OPEN_CLOCK_RETRY version=1 parent=%u child=%u count=%u first_us=%llu last_us=%llu deadline_us=%llu handle=%u reference=%u stage=%u published=%u native_status=%d result=%d irq=0\r\n",
        c->generation,c->epoch,q->count,(unsigned long long)q->first_us,(unsigned long long)q->last_us,
        (unsigned long long)q->deadline_us,q->handle,q->reference,q->stage,q->published,q->native_status,q->result);
    return AUDIO_OK;
}
audio_result audio_channel_map_fault_report(const ws63_native_channel *c,audio_result phase_result,
    const ws63_iob_rx_phase_stats *p)
{
    if(!c || !p)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt() || c->task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(c->state!=WS63_CHANNEL_FAULTED || !c->fault || c->owned || !c->native_retired ||
       !c->build.map_installation)return AUDIO_E_BUSY;
    if(phase_result==AUDIO_OK && p->generation!=c->generation)return AUDIO_E_STALE;
    const ws63_iob_start_fault *f=&p->start_fault;
    const ws63_event_map *m=&f->first_map_observed;char selected[21];hex(m->sed_map,10,selected);
    osal_printk("[AUDIOCTRL] CHANNEL_MAP_FAULT version=1 parent=%u child=%u role=%u handle=%u installation=%u fault=%d state=%u retired=1 owned=0 phase_result=%d phase_parent=%u starts=%u cancels=%u counter_fault=%d stage=%u error=%d valid=%u scheduled=%u event=%u local=%u fine=%u expected=%u irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,c->build.map_installation,c->fault,
        c->state,phase_result,p->generation,p->counter_starts,p->counter_cancels,p->counter_fault,
        f->stage,f->error,f->info_valid,f->have_schedule,f->event,f->local,f->fine,f->expected);
    osal_printk("[AUDIOCTRL] FIRST_MAP_REJECT version=1 parent=%u child=%u role=%u handle=%u installation=%u observed=%u revision=%u effective=%u remote=%u remote_fine=%u ref=%u age=%llu selection_only=1 selected=%s irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,c->build.map_installation,
        f->first_map_observed_valid,m->revision,m->instant,m->remote_begin.coarse,m->remote_begin.fine_us,
        m->reference_sequence,(unsigned long long)m->reference_age_us,selected);
    audio_result r=map_report(c,1);
    return phase_result==AUDIO_OK?r:phase_result;
}
