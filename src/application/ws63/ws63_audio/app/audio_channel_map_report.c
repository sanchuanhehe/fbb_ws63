#include "audio_channel_map_report.h"
#include "soc_osal.h"
#include "ws63_retired_output.h"

#ifdef WS63_AUDIO_NATIVE_CANCEL_SOURCE
static __attribute__((noinline)) void cancel_source_report(const ws63_native_channel *c,uint32_t installation)
{
    ws63_iob_cancel_source_trace t={0};
    audio_result result=ws63_native_iob_cancel_source_read(c->handle,c->generation,installation,&t);
    osal_printk("[AUDIOCTRL] NATIVE_CANCEL_SOURCE_SCOPE version=1 parent=%u child=%u role=%u handle=%u installation=%u result=%d seen=%u used=%u capacity=4 omitted=%u saturated=%u ram_only=1 cpu_time_valid=0 irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,installation,result,t.seen,t.used,t.omitted,t.saturated);
    if(result!=AUDIO_OK)return;
    for(unsigned i=0;i<t.used && i<WS63_IOB_CANCEL_SOURCE_CAPACITY;i++) {
        const ws63_iob_cancel_source_record *p=&t.records[i];
        osal_printk("[AUDIOCTRL] NATIVE_CANCEL_SOURCE version=1 slot=%u parent=%u child=%u role=%u handle=%u installation=%u caller=%u word12=%u word16=%u event=%u fine=%u byte28=%u byte29=%u byte30=%u byte31=%u irq=0\r\n",
            i,c->generation,c->epoch,c->parent.reference.role,c->handle,installation,p->caller_pc,
            p->word12,p->word16,p->event,p->fine,p->byte28,p->byte29,p->byte30,p->byte31);
    }
}
#endif
static __attribute__((noinline)) void cancel_report(const ws63_native_channel *c,uint32_t installation)
{
    ws63_iob_cancel_trace t={0};
    audio_result result=ws63_native_iob_cancel_read(c->handle,c->generation,installation,&t);
    osal_printk("[AUDIOCTRL] NATIVE_CANCEL_SCOPE version=1 parent=%u child=%u role=%u handle=%u installation=%u result=%d seen=%u used=%u capacity=2 omitted=%u saturated=%u cpu_time_valid=0 irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,installation,result,t.seen,t.used,t.omitted,t.saturated);
    if(result!=AUDIO_OK)return;
    for(unsigned i=0;i<t.used && i<WS63_IOB_CANCEL_CAPACITY;i++) {
        const ws63_iob_cancel_record *p=&t.records[i];const ws63_iob_event_anomaly *a=&p->event;
        osal_printk("[AUDIOCTRL] NATIVE_CANCEL version=1 slot=%u parent=%u installation=%u role=%u handle=%u ordinal=%u kind=%u valid=%u completed=%u event=%u group=%llu group_valid=%u next=%llu settled=%llu pending=%u completed_before=%u active_before=%u active_after=%u original_result=%d adapter_result=%d info_word0=%u env80=%u irq=0\r\n",
            i,a->generation,a->installation,a->role,a->handle,a->seen,a->kind,a->valid,a->completed,a->event,
            (unsigned long long)a->group,a->group_valid,(unsigned long long)a->next_group,(unsigned long long)a->settled_before,
            a->pending_before,a->completed_before,a->active_before,a->active_after,a->native_result,p->adapter_result,p->info_word0,p->env80);
        osal_printk("[AUDIOCTRL] NATIVE_CANCEL_CONTEXT version=1 slot=%u parent=%u installation=%u program_event=%u local=%u fine=%u remote=%u matched=%u map_valid=%u revision=%u effective=%u reference=%u age_us=%llu lease_sequence=%u lease_held=%u lease_intent=%u map=%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x irq=0\r\n",
            i,a->generation,a->installation,a->program_event,a->local_tick,a->program_fine,a->remote_tick,a->matched,
            a->map_valid,a->map_revision,a->map_instant,a->reference_sequence,(unsigned long long)a->reference_age_us,
            a->lease_sequence,a->lease_held,a->lease_intent,a->sed_map[0],a->sed_map[1],a->sed_map[2],a->sed_map[3],a->sed_map[4],a->sed_map[5],a->sed_map[6],a->sed_map[7],a->sed_map[8],a->sed_map[9]);
    }
}

#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
static __attribute__((noinline)) void event_source_report(const ws63_native_channel *c,uint32_t installation)
{
    ws63_iob_event_source s={0};
    audio_result r=ws63_native_iob_event_source_read(c->handle,c->generation,installation,&s);
    osal_printk("[AUDIOCTRL] NATIVE_EVENT_SOURCE version=1 parent=%u installation=%u result=%d valid=%u joined=%u captured_parent=%u captured_installation=%u handle=%u role=%u event=%u fine=%u info0=%u info4=%u caller=%u queue_result=%d index=%u capacity=%u word0=%u word1=%u clock_result=%d sequence=%u coarse=%u before_us=%llu after_us=%llu captured_us=%llu saturated=%u label=%u scope=first-LATE-live-IRQ-queue-and-last-native-entry-clock irq=0\r\n",
        c->generation,installation,r,s.valid,s.joined,s.generation,s.installation,s.handle,s.role,s.event,s.fine,s.info0,s.info4,s.caller_pc,
        s.queue_result,s.index,s.capacity,s.word0,s.word1,s.clock_result,s.clock.sequence,s.clock.coarse,
        (unsigned long long)s.clock.before_us,(unsigned long long)s.clock.after_us,(unsigned long long)s.captured_us,s.clock.saturated,s.label);
}
#endif
static __attribute__((noinline)) void event_anomaly_report(const ws63_native_channel *c,uint32_t installation)
{
    ws63_iob_event_anomaly a={0};
    audio_result r=ws63_native_iob_event_anomaly_read(c->handle,c->generation,installation,&a);
    osal_printk("[AUDIOCTRL] NATIVE_EVENT_ANOMALY version=1 parent=%u role=%u handle=%u installation=%u result=%d seen=%u capacity=1 omitted=%u saturated=%u valid=%u completed=%u kind=%u event=%u group=%llu group_valid=%u next=%llu settled=%llu pending=%u completed_before=%u active_before=%u native_result=%d active_after=%u cpu_time_valid=0 irq=0\r\n",
        c->generation,c->parent.reference.role,c->handle,installation,r,a.seen,a.seen?a.seen-1u:0u,a.saturated,a.valid,a.completed,a.kind,a.event,
        (unsigned long long)a.group,a.group_valid,(unsigned long long)a.next_group,(unsigned long long)a.settled_before,
        a.pending_before,a.completed_before,a.active_before,a.native_result,a.active_after);
    osal_printk("[AUDIOCTRL] NATIVE_EVENT_ANOMALY_CONTEXT version=1 parent=%u installation=%u captured_parent=%u captured_installation=%u captured_role=%u captured_handle=%u program_event=%u local=%u fine=%u remote=%u matched=%u map_valid=%u revision=%u effective=%u reference=%u age_us=%llu lease_sequence=%u lease_held=%u lease_intent=%u map=%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x scope=last-program-snapshot-not-callback-time irq=0\r\n",
        c->generation,installation,a.generation,a.installation,a.role,a.handle,a.program_event,a.local_tick,a.program_fine,
        a.remote_tick,a.matched,a.map_valid,a.map_revision,a.map_instant,a.reference_sequence,(unsigned long long)a.reference_age_us,
        a.lease_sequence,a.lease_held,a.lease_intent,a.sed_map[0],a.sed_map[1],a.sed_map[2],a.sed_map[3],a.sed_map[4],a.sed_map[5],a.sed_map[6],a.sed_map[7],a.sed_map[8],a.sed_map[9]);
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
    event_source_report(c,installation);
#endif
}
#include "ws63_native_map.h"
#include "audio_map_timeline.h"
#include "tcxo.h"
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
static __attribute__((noinline)) audio_result first_parent_report(const ws63_native_channel *c,uint32_t installation)
{
    /* Same serialized task-only report workspace as status above. Never
     * enlarge the shared Host stack with another full native-map copy. */
    static ws63_iob_first_parent proof;
    ws63_iob_map_trace header={0};memset(&proof,0,sizeof(proof));
    audio_result r=ws63_native_iob_first_parent_read(c->handle,c->generation,&header,&proof);
    if(r==AUDIO_OK && (header.generation!=c->generation || header.installation!=installation))r=AUDIO_E_STALE;
    if(r==AUDIO_OK)r=proof.result;
    const ws63_native_map_snapshot *m=&proof.snapshot;
    char old[21],next[21];hex(m->old_map,10,old);hex(m->new_map,10,next);
    if(r==AUDIO_OK && (!proof.captured || m->generation!=c->generation ||
        m->revision!=proof.transition.revision || m->instant!=proof.transition.instant ||
        memcmp(m->old_map,proof.transition.old_map,10) || memcmp(m->new_map,proof.transition.new_map,10)))r=AUDIO_E_DATA;
    osal_printk("[AUDIOCTRL] FIRST_PARENT_MAP version=1 parent=%u child=%u role=%u handle=%u installation=%u result=%d revision=%u effective=%u queued=%u refreshed=%u pre=%u applied=%u acked=%u late=%u failed=%u approved=%u settled=%u old=%s new=%s irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,installation,r,m->revision,m->instant,
        m->queued,m->refreshed,m->pre,m->effective,m->acked,m->late,m->failed,m->approved,
        proof.transition.settled,old,next);
    return r;
}
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
static __attribute__((noinline)) audio_result selected_parent_report(const ws63_native_channel *c,
    uint32_t installation,unsigned index)
{
    /* Same serialized retired task owner as the first-event workspace.
     * A missing/error witness is printed as such, never re-read from live LM. */
    static ws63_iob_first_parent proof;
    ws63_iob_map_trace header={0};memset(&proof,0,sizeof(proof));
    audio_result r=ws63_native_iob_selected_parent_read(c->handle,c->generation,installation,index,&header,&proof);
    if(r==AUDIO_OK && (header.generation!=c->generation || header.installation!=installation))r=AUDIO_E_STALE;
    if(r==AUDIO_OK)r=proof.result;
    const ws63_native_map_snapshot *m=&proof.snapshot;
    char old[21],next[21];hex(m->old_map,10,old);hex(m->new_map,10,next);
    if(r==AUDIO_OK && (!proof.captured || m->generation!=c->generation ||
        m->revision!=proof.transition.revision || m->instant!=proof.transition.instant ||
        memcmp(m->old_map,proof.transition.old_map,10) || memcmp(m->new_map,proof.transition.new_map,10)))r=AUDIO_E_DATA;
    osal_printk("[AUDIOCTRL] SELECTED_PARENT_MAP version=1 parent=%u child=%u role=%u handle=%u installation=%u index=%u result=%d revision=%u effective=%u queued=%u refreshed=%u pre=%u applied=%u acked=%u late=%u failed=%u approved=%u settled=%u old=%s new=%s irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,installation,index,r,m->revision,m->instant,
        m->queued,m->refreshed,m->pre,m->effective,m->acked,m->late,m->failed,m->approved,
        proof.transition.settled,old,next);
    return r;
}
#endif
audio_result audio_channel_map_capture(const ws63_native_channel *c,audio_channel_parent_snapshot *out)
{
    if(!c || !out)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt() || c->task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(c->state!=WS63_CHANNEL_CLOSED || c->owned || !c->native_retired)return AUDIO_E_BUSY;
    if(out->captured)return out->task==c->task && out->generation==c->generation &&
        out->epoch==c->epoch && out->installation==c->build.map_installation?out->result:AUDIO_E_STALE;
    /* Capture directly into the caller-owned object, not a full stack copy.
     * One exclusion prevents a MAP update between the four bounded reads. */
    unsigned key=osal_irq_lock();memset(out,0,sizeof(*out));
    out->captured=1;out->captured_us=uapi_tcxo_get_us();out->generation=c->generation;
    out->epoch=c->epoch;out->installation=c->build.map_installation;out->task=c->task;
    out->result=out->captured_us?AUDIO_OK:AUDIO_E_DATA;
    if(out->result==AUDIO_OK)out->result=ws63_native_llcp_map_retained(c->acb,c->generation,0,&out->maps[0],NULL);
    if(out->result==AUDIO_OK) {
        out->latest=out->maps[0].revision;out->truncated=(uint8_t)(out->latest>AUDIO_MAP_HISTORY);
        out->count=(uint8_t)(out->truncated?AUDIO_MAP_HISTORY:out->latest);
        for(unsigned i=0;i<out->count && out->result==AUDIO_OK;i++) {
            uint32_t revision=out->latest-out->count+1u+i;
            out->result=ws63_native_llcp_map_retained(c->acb,c->generation,revision,&out->maps[i],&out->transitions[i]);
            if(out->result==AUDIO_OK && (out->maps[i].generation!=c->generation || out->maps[i].revision!=revision ||
                out->maps[i].fault || out->transitions[i].revision!=revision))out->result=AUDIO_E_DATA;
        }
    }
    osal_irq_restore(key);return out->result;
}
static __attribute__((noinline)) audio_result parent_maps(const ws63_native_channel *c,uint32_t installation,int historical,
    const audio_channel_parent_snapshot *saved)
{
    ws63_native_map_snapshot m={0};
    audio_result r=AUDIO_OK;
    if(saved) {
        if(!saved->captured || saved->task!=c->task || saved->generation!=c->generation ||
           saved->epoch!=c->epoch || saved->installation!=installation)r=AUDIO_E_STALE;
        else r=saved->result;
    } else r=historical?ws63_native_llcp_map_retained(c->acb,c->generation,0,&m,NULL):
        ws63_native_llcp_map_snapshot(c->acb,c->generation,&m);
    uint32_t latest=saved?saved->latest:r==AUDIO_OK?m.revision:0;
    unsigned count=saved?saved->count:latest>AUDIO_MAP_HISTORY?AUDIO_MAP_HISTORY:(unsigned)latest;
    if(count>AUDIO_MAP_HISTORY)r=AUDIO_E_DATA;
    osal_printk("[AUDIOCTRL] CHANNEL_PARENT_MAP_SCOPE version=1 parent=%u child=%u role=%u handle=%u installation=%u result=%d latest=%u count=%u truncated=%u irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,installation,r,latest,count,(unsigned)(latest>AUDIO_MAP_HISTORY));
    if(r!=AUDIO_OK)return r;
    for(unsigned i=0;i<count;i++) {
        uint32_t revision=latest-count+1u+i;
        audio_map_transition entry;
        if(saved){m=saved->maps[i];entry=saved->transitions[i];}
        else r=historical?ws63_native_llcp_map_retained(c->acb,c->generation,revision,&m,&entry):
            ws63_native_llcp_map_revision(c->acb,c->generation,revision,&m);
        if(r==AUDIO_OK && (m.generation!=c->generation || m.revision!=revision))r=AUDIO_E_STALE;
        if(r==AUDIO_OK && !historical && !saved)r=ws63_native_llcp_map_transition(c->acb,c->generation,revision,&entry);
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
static audio_result map_report(const ws63_native_channel *c,int historical,const audio_channel_parent_snapshot *saved)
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
    ws63_native_event_fence events={0};
    osal_printk("[AUDIOCTRL] ACQUISITION_NORMALIZED version=2 parent=%u child=%u role=%u handle=%u installation=%u result=0 observed=%u event=%u coarse=%u fine=%u accepted=%u fault=%d irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,h.installation,
        status.normalization_seen,status.normalized_event,status.normalized_tick,status.normalized_fine,
        status.acquisition_adjustments,status.fault);
    audio_result er=ws63_native_iob_events_read(c->handle,c->generation,h.installation,&events);
    osal_printk("[AUDIOCTRL] NATIVE_EVENT_FENCE version=1 parent=%u child=%u role=%u handle=%u installation=%u result=%d next=%llu settled=%llu normal=%u late=%u skipped=%u cancelled=%u active=%u fault=%d pending=%u completed=%u irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,h.installation,er,
        (unsigned long long)events.next_group,(unsigned long long)events.settled_before,
        events.normal,events.late,events.skipped,events.cancelled,events.active,
        er==AUDIO_OK?events.fault:er,events.pending,events.completed);
    event_anomaly_report(c,h.installation);
    cancel_report(c,h.installation);
#ifdef WS63_AUDIO_NATIVE_CANCEL_SOURCE
    cancel_source_report(c,h.installation);
#endif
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
#ifdef WS63_AUDIO_VENDOR_CHILD_MAP
    if(ws63_iob_uses_child_centres(&c->plan.config)) {
#ifdef WS63_AUDIO_VENDOR_B2_MAP
        osal_printk("[AUDIOCTRL] VENDOR_CHILD_MAP version=1 parent=%u child=%u role=%u handle=%u installation=%u policy=2 irq=0\r\n",
#else
        osal_printk("[AUDIOCTRL] VENDOR_CHILD_MAP version=1 parent=%u child=%u role=%u handle=%u installation=%u policy=1 irq=0\r\n",
#endif
            c->generation,c->epoch,c->parent.reference.role,c->handle,h.installation);
    }
#endif
    uint8_t wire[56];size_t n=0;char plan[21],encoded[113];
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(!c->initial_plan.captured || c->initial_plan.installation!=h.installation)return AUDIO_E_STALE;
    const audio_iob_wire *initial=&c->initial_plan.wire;
    r=audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,initial,wire,sizeof(wire),&n);
    if(r!=AUDIO_OK || n!=56)return AUDIO_E_DATA;
    hex(c->initial_plan.sed_map,10,plan);hex(wire,56,encoded);
    osal_printk("[AUDIOCTRL] PLAN_MAP version=1 parent=%u child=%u role=%u handle=%u installation=%u anchor=%u group=%u reservation=%u map=%s wire=%s irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,h.installation,initial->instant,
        initial->group_interval,(unsigned)c->initial_plan.reservation_ticks*125u,plan,encoded);
#endif
    r=audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&c->wire,wire,sizeof(wire),&n);
    if(r!=AUDIO_OK || n!=56)return AUDIO_E_DATA;
    hex(c->plan.config.sed_map,10,plan);hex(wire,56,encoded);
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    osal_printk("[AUDIOCTRL] CURRENT_PLAN_MAP version=1 parent=%u child=%u role=%u handle=%u installation=%u anchor=%u group=%u reservation=%u map=%s wire=%s irq=0\r\n",
#else
    osal_printk("[AUDIOCTRL] PLAN_MAP version=1 parent=%u child=%u role=%u handle=%u installation=%u anchor=%u group=%u reservation=%u map=%s wire=%s irq=0\r\n",
#endif
        c->generation,c->epoch,c->parent.reference.role,c->handle,h.installation,c->wire.instant,
        c->wire.group_interval,(unsigned)c->plan.config.reservation_ticks*125u,plan,encoded);
    const ws63_first_map *f=&c->plan.config.first_map;char bound_map[21];hex(f->sed_map,10,bound_map);
    osal_printk("[AUDIOCTRL] FIRST_MAP_BIND version=1 parent=%u child=%u role=%u handle=%u installation=%u valid=%u bound_parent=%u acb=%u head=%u revision=%u effective=%u begin=%u begin_fine=%u remote=%u remote_fine=%u span=%u ref=%u age=%llu map=%s irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,h.installation,f->valid,f->generation,f->acb,
        f->head_revision,f->revision,f->instant,f->local_begin.coarse,f->local_begin.fine_us,
        f->remote_begin.coarse,f->remote_begin.fine_us,f->span_us,f->reference_sequence,
        (unsigned long long)f->reference_age_us,bound_map);
    audio_result parent=parent_maps(c,h.installation,historical,saved);
    if(status.events) {
        audio_result first_parent=first_parent_report(c,h.installation);
        if(parent==AUDIO_OK)parent=first_parent;
    }
    for(unsigned i=0;i<status.startup_count && i<8 && r==AUDIO_OK;i++)
        r=channel_map_row(c,i?"STARTUP_EVENT_MAP":"FIRST_EVENT_MAP",WS63_IOB_MAP_STARTUP,i);
    if(r==AUDIO_OK && status.events)r=channel_map_row(c,"CURRENT_MAP",WS63_IOB_MAP_CURRENT,0);
    for(unsigned i=0;i<h.used && i<WS63_IOB_MAP_CHANGE_CAPACITY && r==AUDIO_OK;i++) {
        r=channel_map_row(c,"BEFORE_TRANSITION_MAP",WS63_IOB_MAP_BEFORE_CHANGE,i);
        if(r==AUDIO_OK)r=channel_map_row(c,"TRANSITION_MAP",WS63_IOB_MAP_CHANGE,i);
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
        /* Keep emitting actual event rows after a witness failure. The first
         * failed proof remains the report result, not a truncated success. */
        audio_result witness=selected_parent_report(c,h.installation,i);
        if(parent==AUDIO_OK)parent=witness;
#endif
    }
    return r==AUDIO_OK?parent:r;
}
audio_result audio_channel_map_report(const ws63_native_channel *c)
{ return map_report(c,0,NULL); }
audio_result audio_channel_map_report_saved(const ws63_native_channel *c,const audio_channel_parent_snapshot *saved)
{ return saved?map_report(c,0,saved):AUDIO_E_ARGUMENT; }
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
    const ws63_iob_acquire_fault *a=&p->acquire_fault;
    if(a->reason && (a->generation!=c->generation || a->installation!=c->build.map_installation))return AUDIO_E_STALE;
    osal_printk("[AUDIOCTRL] ACQUISITION_FAULT version=2 parent=%u child=%u role=%u handle=%u installation=%u observed=%u reason=%u result=%d coarse=%u fine=%u instant=%u scheduled_event=%u completed_event=%u window=%u step=%u have_schedule=%u pending=%u sed_valid=%u irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,c->build.map_installation,
        (unsigned)(a->reason!=0),a->reason,a->result,a->coarse,a->fine,a->instant,a->scheduled_event,
        a->completed_event,a->window,a->step,a->have_schedule,a->pending,a->sed_valid);
    const ws63_event_map *m=&f->first_map_observed;char selected[21];hex(m->sed_map,10,selected);
    osal_printk("[AUDIOCTRL] CHANNEL_MAP_FAULT version=1 parent=%u child=%u role=%u handle=%u installation=%u fault=%d state=%u retired=1 owned=0 phase_result=%d phase_parent=%u starts=%u cancels=%u counter_fault=%d stage=%u error=%d valid=%u scheduled=%u event=%u local=%u fine=%u expected=%u irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,c->build.map_installation,c->fault,
        c->state,phase_result,p->generation,p->counter_starts,p->counter_cancels,p->counter_fault,
        f->stage,f->error,f->info_valid,f->have_schedule,f->event,f->local,f->fine,f->expected);
    const ws63_event_map_reject *reject=&f->map_reject;
    if(phase_result==AUDIO_OK && f->stage==WS63_START_EVENT_MAP && reject->stage) {
        osal_printk("[AUDIOCTRL] CHANNEL_MAP_REJECT version=1 parent=%u child=%u role=%u handle=%u installation=%u event=%u step=%u error=%d checked_us=%llu reference_us=%llu sequence=%u reference_invalid=%u t_valid=%u ref_interval=%u live_interval=%u remote_valid=%u remote=%u remote_fine=%u history=%u truncated=%u oldest=%u latest=%u latest_us=%llu timeline_fault=%d irq=0\r\n",
            c->generation,c->epoch,c->parent.reference.role,c->handle,c->build.map_installation,
            f->event,reject->stage,f->error,(unsigned long long)reject->checked_us,
            (unsigned long long)reject->reference_us,reject->reference_sequence,
            reject->reference_invalid,reject->t_reference_valid,reject->reference_interval,reject->live_interval,
            reject->remote_valid,reject->remote_begin.coarse,reject->remote_begin.fine_us,
            reject->count,reject->truncated,reject->oldest_instant,reject->latest_revision,
            (unsigned long long)reject->timeline_latest_us,reject->timeline_fault);
        if(reject->ack_revision && reject->stage==WS63_MAP_REJECT_TIMELINE) {
            const ws63_map_ack_path *ack=&reject->ack_path;
            osal_printk("[AUDIOCTRL] CHANNEL_MAP_ACK_PATH version=2 parent=%u child=%u role=%u handle=%u installation=%u event=%u revision=%u instant=%u tx_seen=%u tx_ref=%u unmatched=%u action=%u action_ref=%u approved=%u refresh_paths=%u irq=0\r\n",
                c->generation,c->epoch,c->parent.reference.role,c->handle,c->build.map_installation,
                f->event,reject->ack_revision,reject->ack_instant,ack->tx_seen,ack->tx_reference,
                ack->unmatched_tx,ack->action,ack->action_reference,reject->ack_approved,ack->refresh_paths);
            const ws63_map_txpd_snapshot *txpd=&reject->txpd;
            if(txpd->state) {
                osal_printk("[AUDIOCTRL] CHANNEL_MAP_TXPD version=1 parent=%u child=%u role=%u handle=%u installation=%u event=%u revision=%u instant=%u state=%u walked=%u matches=%u head=%u head_status10=%u position=%u index=%u payload=%u status8=%u status10=%u irq=0\r\n",
                    c->generation,c->epoch,c->parent.reference.role,c->handle,c->build.map_installation,
                    f->event,reject->ack_revision,reject->ack_instant,txpd->state,txpd->walked,txpd->matches,
                    txpd->head_index,txpd->head_status10,txpd->position,txpd->index,txpd->payload,txpd->status8,txpd->status10);
                const ws63_map_tx_cursor *now=&reject->tx_now,*refresh=&reject->tx_refresh;
                osal_printk("[AUDIOCTRL] CHANNEL_MAP_TX_CURSOR version=1 parent=%u child=%u role=%u handle=%u installation=%u event=%u revision=%u instant=%u descriptor=%u now_valid=%u now_ptr=%u now_event=%u now_ref=%u now_return=%u now_selected=%u now_payload=%u now_status10=%u refresh_valid=%u refresh_ptr=%u refresh_event=%u refresh_ref=%u refresh_return=%u refresh_selected=%u refresh_cursor_payload=%u refresh_status10=%u refresh_payload=%u irq=0\r\n",
                    c->generation,c->epoch,c->parent.reference.role,c->handle,c->build.map_installation,
                    f->event,reject->ack_revision,reject->ack_instant,txpd->descriptor,now->valid,now->pointer,
                    now->event,now->reference,now->returned,now->selected_valid,now->selected_payload,
                    now->selected_status10,refresh->valid,refresh->pointer,refresh->event,refresh->reference,
                    refresh->returned,refresh->selected_valid,refresh->selected_payload,refresh->selected_status10,refresh->payload);
            }
        }
    }
    osal_printk("[AUDIOCTRL] FIRST_MAP_REJECT version=1 parent=%u child=%u role=%u handle=%u installation=%u observed=%u revision=%u effective=%u remote=%u remote_fine=%u ref=%u age=%llu selection_only=1 selected=%s irq=0\r\n",
        c->generation,c->epoch,c->parent.reference.role,c->handle,c->build.map_installation,
        f->first_map_observed_valid,m->revision,m->instant,m->remote_begin.coarse,m->remote_begin.fine_us,
        m->reference_sequence,(unsigned long long)m->reference_age_us,selected);
    audio_result r=map_report(c,1,NULL);
    return phase_result==AUDIO_OK?r:phase_result;
}
static void open_sample_report(const ws63_service_channel *s,unsigned slot,const ws63_open_admission_sample *p)
{
    const ws63_open_map_probe *m=&p->map;char lm[21],sed[21];
    static const char digits[]="0123456789abcdef";
    for(unsigned i=0;i<10;i++) {
        lm[2*i]=digits[m->lm_map[i]>>4];lm[2*i+1u]=digits[m->lm_map[i]&15];
        sed[2*i]=digits[m->sed_map[i]>>4];sed[2*i+1u]=digits[m->sed_map[i]&15];
    }
    lm[20]=sed[20]=0;
    osal_printk("[AUDIOCTRL] OPEN_ADMISSION_SAMPLE version=1 parent=%u epoch=%u slot=%u stage=%u result=%d observed_us=%llu probe=%d sent=%u received=%u acked=%u held=%u native=%u token_parent=%u scope=%u procedure=%u serial=%u irq=0\r\n",
        s->generation,s->open_admission.epoch,slot,p->stage,p->result,(unsigned long long)p->observed_us,p->probe_result,
        p->sent,p->received,p->acked,p->held,p->native_state,p->control.generation,p->control.scope,p->control.procedure,p->control.serial);
    osal_printk("[AUDIOCTRL] OPEN_ADMISSION_MAP version=1 parent=%u epoch=%u slot=%u captured_us=%llu generation=%u acb=%u role=%u live=%u dead=%u closing=%u binding_fault=%d map_fault=%d timeline_fault=%d ready=%d revision=%u effective=%u count=%u truncated=%u approved=%u settled=%u pending=%u sed_valid=%u queued=%u acked=%u late=%u failed=%u lm=%s sed=%s irq=0\r\n",
        s->generation,s->open_admission.epoch,slot,(unsigned long long)m->captured_us,m->generation,m->acb,m->role,m->live,m->dead,m->closing,
        m->binding_fault,m->map_fault,m->timeline_fault,m->ready,m->revision,m->instant,m->count,m->truncated,m->approved,m->settled,m->map_pending,m->sed_valid,
        m->map_queued,m->map_acked,m->map_late,m->map_failed,lm,sed);
    osal_printk("[AUDIOCTRL] OPEN_ADMISSION_REFERENCE version=1 parent=%u epoch=%u slot=%u reference=%u reference_us=%llu invalid=%u check_valid=%u check_us=%llu phase=%u reference_result=%d record_result=%d tx_pending=%u tx_acked=%u lease=%u ingress=%u open_held=%u irq=0\r\n",
        s->generation,s->open_admission.epoch,slot,m->reference_sequence,(unsigned long long)m->reference_us,m->reference_invalid,
        m->map_check_valid,(unsigned long long)m->map_check_us,m->map_phase,m->map_reference_result,m->map_record_result,
        m->tx_pending,m->tx_acked,m->lease,m->ingress,m->open_held);
}
audio_result audio_channel_open_admission_report(ws63_service_channel *s)
{
    if(!s || osal_in_interrupt() || s->task!=osal_get_current_tid() || s->busy)return AUDIO_E_CONTEXT;
    if(!s->generation || !s->open_admission.epoch)return AUDIO_E_STATE;
    if(s->working || s->native.owned || s->tx_open || s->rx.initialized || s->owner->associated ||
       s->owner->queued || s->owner->inflight || s->owner->dispatching)return AUDIO_E_BUSY;
    ws63_open_admission_trace *t=&s->open_admission;if(t->reported)return AUDIO_OK;
    t->reported=1;
    osal_printk("[AUDIOCTRL] OPEN_ADMISSION_SCOPE version=1 parent=%u epoch=%u role=%u acb=%u deadline_us=%llu checks=%u waits=%u first=%u terminal=%u last_stage=%u last_result=%d last_us=%llu overflow=%u saturated=%u irq=0\r\n",
        s->generation,t->epoch,s->role,s->acb,(unsigned long long)t->deadline_us,t->checks,t->waits,
        t->have_first,t->have_terminal,t->last_stage,t->last_result,(unsigned long long)t->last_us,t->overflow,t->saturated);
    for(unsigned i=0;i<WS63_OPEN_STAGES;i++)osal_printk("[AUDIOCTRL] OPEN_ADMISSION_STAGE version=1 parent=%u epoch=%u stage=%u count=%u irq=0\r\n",
        s->generation,t->epoch,i,t->stages[i]);
    if(t->have_first)open_sample_report(s,0,&t->first);
    if(t->have_terminal)open_sample_report(s,1,&t->terminal);
    return AUDIO_OK;
}
