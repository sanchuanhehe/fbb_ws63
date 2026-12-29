#include "ws63_audio_periodic.h"
#include "audio_receive_clock.h"
#include "audio_iob_frame.h"
#include "audio_iob_plan.h"
#include <string.h>
_Static_assert(AUDIO_PERIODIC_FRAGMENTS==AUDIO_IOB_PERIODIC_FRAGMENT_LIMIT,
    "standard body and existing assembler fragment ceilings differ");
static void timing_failure(audio_periodic_rx *r,uint8_t kind,uint64_t group,
    uint64_t delivery,uint64_t deadline,uint64_t observed,uint16_t length,uint8_t status,
    const audio_delivery_projection *projection,const audio_periodic_slot *held)
{
    audio_periodic_timing_stats *t=&r->timing;
    if(t->failures==UINT32_MAX)t->failure_saturated=1;else ++t->failures;
    if(t->failure_samples<4) {
        audio_periodic_failure *f=&t->failure[t->failure_samples++];
        *f=(audio_periodic_failure){.group=group,.delivery=delivery,
            .deadline=deadline,.observed=observed,.length=length,.kind=kind,.status=status};
        if(projection)f->projection=*projection;
        if(held && held->completion_valid && held->status==AUDIO_RX_VALID && held->complete_after_us &&
           held->complete_after_us<=held->held_us && held->held_us<=observed) {
            f->complete_us=held->complete_after_us;f->held_us=held->held_us;
        }
    } else if(t->failure_overflow==UINT32_MAX)t->failure_saturated=1;else ++t->failure_overflow;
}
static void remember(audio_periodic_rx *r,uint64_t group)
{
    if(!r->have_highest) { r->highest=group;r->completed=1;r->have_highest=1; }
    else if(group>r->highest) {
        uint64_t gap=group-r->highest;
        r->completed=gap>=64?1:(r->completed<<gap)|1;r->highest=group;
    } else if(r->highest-group<64)r->completed|=UINT64_C(1)<<(r->highest-group);
}
static void deliver(audio_periodic_rx *r,audio_periodic_slot *s,audio_rx_status status,uint16_t length,
    audio_delivery_reason reason,uint64_t observed,const audio_periodic_late_grant *grant)
{
    audio_rx_info info={.sequence=(uint16_t)s->group,.length=length,.status=status,
        .time_quality=AUDIO_TIME_LOCAL};
    if(r->timed)info.delivery=(audio_rx_delivery){.target_us=s->delivery,.deadline_us=s->deadline,
        .projection=s->projection,
        .observed_us=observed,.version=AUDIO_RX_DELIVERY_VERSION,.reason=(uint8_t)reason,
        .assembly_status=s->ready?s->status:AUDIO_RX_LOST};
    if(r->receive_buffer_us) {
        info.delivery.version=AUDIO_RX_RECEIVE_BUDGET_VERSION;
        info.delivery.receive_buffer_us=r->receive_buffer_us;
        info.delivery.completion_valid=s->completion_valid;
        info.delivery.complete_before_us=s->complete_before_us;
        info.delivery.complete_after_us=s->complete_after_us;
    }
    if(grant) {
        info.delivery.version=AUDIO_RX_LATE_COMPLETE_VERSION;
        info.delivery.playout.play_us=grant->play_us;
        info.delivery.playout.response_us=grant->response_us;
        info.delivery.playout.clock_error_us=grant->clock_error_us;
    }
    remember(r,s->group);s->active=0;--r->stats.used;
    if(status==AUDIO_RX_VALID)++r->stats.delivered;
    /* busy stays set, including while storage is borrowed by the callback. */
    r->callbacks.receive(r->callbacks.user,r->stream,length?s->bytes:NULL,&info);
}
static void expire(audio_periodic_rx *r,uint64_t now)
{
    for(unsigned n=0;n<AUDIO_RX_SLOTS;n++)if(r->slots[n].active && now>=r->slots[n].deadline) {
        ++r->stats.expired;deliver(r,&r->slots[n],AUDIO_RX_LOST,0,AUDIO_DELIVERY_UNKNOWN,now,NULL);
    }
}
/* Shared assembly/duplicate/padding semantics. This helper never releases
 * storage or calls the application; immediate/timed dispatch stays separate. */
static audio_result append(audio_periodic_rx *r,audio_periodic_slot *s,unsigned fragment,
    const uint8_t *pdu,uint16_t length)
{
    unsigned offset=fragment*r->max_pdu;uint16_t bit=(uint16_t)(1u<<fragment);
    if(s->mask&bit) {
        ++r->stats.duplicates;
        if(s->lengths[fragment]!=length || (length && memcmp(s->bytes+offset,pdu,length))) {
            ++r->stats.invalid;s->ready=1;s->status=AUDIO_RX_INVALID;s->total=0;return AUDIO_E_DATA;
        }
        return AUDIO_E_STALE;
    }
    if(s->ready)return AUDIO_E_DATA; /* a poisoned partial SDU cannot revive */
    if(length)memcpy(s->bytes+offset,pdu,length);
    s->lengths[fragment]=length;s->mask|=bit;++r->stats.accepted;
    if(s->mask==(uint16_t)((1u<<r->fragments)-1u)) {
        unsigned total=0;int padding=0,invalid=0;
        for(unsigned n=0;n<r->fragments;n++) {
            if(padding && s->lengths[n])invalid=1;
            total+=s->lengths[n];if(s->lengths[n]<r->max_pdu)padding=1;
        }
        s->ready=1;s->total=(uint16_t)total;s->status=AUDIO_RX_VALID;
        if(invalid){++r->stats.invalid;s->status=AUDIO_RX_INVALID;s->total=0;return AUDIO_E_DATA;}
    }
    return AUDIO_OK;
}
audio_result audio_periodic_init(audio_periodic_rx *r,audio_stream_handle stream,
    uint16_t maximum,uint16_t pdu,const audio_callbacks *callbacks)
{
    if(!r || !stream.generation || !stream.id || !maximum || maximum>AUDIO_MAX_SDU ||
       !pdu || pdu>2047 || !callbacks || !callbacks->receive)return AUDIO_E_ARGUMENT;
    if(r->busy)return AUDIO_E_CONTEXT;
    if(r->initialized)return AUDIO_E_BUSY;
    unsigned fragments=((unsigned)maximum+pdu-1u)/pdu;
    if(fragments>AUDIO_PERIODIC_FRAGMENTS)return AUDIO_E_UNSUPPORTED;
    memset(r,0,sizeof(*r));r->stream=stream;r->callbacks=*callbacks;
    r->max_sdu=maximum;r->max_pdu=pdu;r->fragments=(uint8_t)fragments;r->initialized=1;
    return AUDIO_OK;
}
audio_result audio_periodic_push(audio_periodic_rx *r,uint32_t generation,
    uint64_t counter,const uint8_t *pdu,uint16_t length,uint64_t now,uint64_t deadline)
{
    if(!r || (!pdu && length))return AUDIO_E_ARGUMENT;
    if(r->busy)return AUDIO_E_CONTEXT;
    if(!r->initialized)return AUDIO_E_STATE;
    if(r->timed)return AUDIO_E_STATE;
    if(generation!=r->stream.generation)return AUDIO_E_STALE;
    unsigned fragment=(unsigned)(counter%r->fragments),offset=fragment*r->max_pdu;
    if(length>r->max_pdu || length>r->max_sdu-offset) { ++r->stats.invalid;return AUDIO_E_DATA; }
    r->busy=1;expire(r,now);
    uint64_t group=counter/r->fragments;audio_result result=AUDIO_OK;
    if(deadline<=now)result=AUDIO_E_TIMEOUT;
    else if(r->have_highest && group<=r->highest && r->highest-group>=64) { ++r->stats.stale;result=AUDIO_E_STALE; }
    else if(r->have_highest && group<=r->highest && (r->completed&(UINT64_C(1)<<(r->highest-group)))) {
        ++r->stats.duplicates;result=AUDIO_E_STALE;
    }
    audio_periodic_slot *slot=NULL,*free_slot=NULL;
    if(result==AUDIO_OK)for(unsigned n=0;n<AUDIO_RX_SLOTS;n++) {
        if(r->slots[n].active && r->slots[n].group==group)slot=&r->slots[n];
        else if(!r->slots[n].active && !free_slot)free_slot=&r->slots[n];
    }
    if(result==AUDIO_OK && !slot) {
        if(!free_slot) { ++r->stats.overflow;result=AUDIO_E_QUEUE_FULL; }
        else {
            slot=free_slot;memset(slot,0,sizeof(*slot));slot->group=group;
            slot->active=1;slot->deadline=deadline;++r->stats.used;
            if(r->stats.used>r->stats.high_water)r->stats.high_water=r->stats.used;
        }
    }
    if(result==AUDIO_OK) {
        if(!(slot->mask&(1u<<fragment)) && deadline<slot->deadline)slot->deadline=deadline;
        result=append(r,slot,fragment,pdu,length);
        if(slot->ready)deliver(r,slot,(audio_rx_status)slot->status,slot->total,AUDIO_DELIVERY_UNKNOWN,now,NULL);
    }
    r->busy=0;return result;
}
audio_result audio_periodic_poll(audio_periodic_rx *r,uint64_t now)
{
    if(!r)return AUDIO_E_ARGUMENT;
    if(r->busy)return AUDIO_E_CONTEXT;
    if(!r->initialized)return AUDIO_E_STATE;
    if(r->timed)return AUDIO_E_STATE;
    r->busy=1;expire(r,now);r->busy=0;return AUDIO_OK;
}
audio_result audio_periodic_stop(audio_periodic_rx *r)
{
    if(!r)return AUDIO_E_ARGUMENT;
    if(r->busy)return AUDIO_E_CONTEXT;
    if(!r->initialized)return AUDIO_E_STATE;
    for(unsigned n=0;n<AUDIO_RX_SLOTS;n++)if(r->slots[n].active) { ++r->stats.cancelled;r->slots[n].active=0; }
    r->stats.used=0;r->initialized=0;return AUDIO_OK;
}

audio_result audio_periodic_init_timed(audio_periodic_rx *r,audio_stream_handle stream,
    uint16_t maximum,uint16_t pdu,const audio_callbacks *cb,audio_periodic_clock clock,void *user)
{
    if(!clock)return AUDIO_E_ARGUMENT;
    audio_result result=audio_periodic_init(r,stream,maximum,pdu,cb);
    if(result==AUDIO_OK){r->clock=clock;r->clock_user=user;r->timed=1;}
    return result;
}
audio_result audio_periodic_init_budgeted(audio_periodic_rx *r,audio_stream_handle stream,
    uint16_t maximum,uint16_t pdu,const audio_callbacks *cb,audio_periodic_clock clock,void *user,uint32_t buffer)
{
    if(!buffer || buffer>100000u)return AUDIO_E_ARGUMENT;
    audio_result result=audio_periodic_init_timed(r,stream,maximum,pdu,cb,clock,user);
    if(result==AUDIO_OK)r->receive_buffer_us=buffer;
    return result;
}
audio_result audio_periodic_init_late_budgeted(audio_periodic_rx *r,audio_stream_handle stream,
    uint16_t maximum,uint16_t pdu,const audio_callbacks *cb,audio_periodic_clock clock,void *user,uint32_t buffer,
    audio_periodic_late_check check,void *late_user)
{
    if(!check)return AUDIO_E_ARGUMENT;
    audio_result result=audio_periodic_init_budgeted(r,stream,maximum,pdu,cb,clock,user,buffer);
    if(result==AUDIO_OK){r->late_check=check;r->late_user=late_user;}
    return result;
}
/* busy is held by every caller, including across the reader and user callback. */
static audio_result observe(audio_periodic_rx *r,uint64_t *now)
{
    uint64_t value=0;audio_result result=r->clock(r->clock_user,&value);
    if(result!=AUDIO_OK){++r->timing.clock_errors;return result;}
    if(r->have_observation && value<r->last_observation) {
        ++r->timing.clock_backwards;return AUDIO_E_DATA;
    }
    r->last_observation=value;r->have_observation=1;*now=value;return AUDIO_OK;
}
static __attribute__((noinline)) audio_result late_window(audio_periodic_rx *r,const audio_periodic_slot *slot,uint64_t decision,
    audio_periodic_late_grant *grant,int *keep)
{
    ++r->timing.late_checked;*keep=0;
    if(!slot->completion_valid || !r->receive_buffer_us ||
       slot->projection.kind!=AUDIO_DELIVERY_CONDITIONAL_PROJECTION) {
        ++r->timing.late_unavailable;return AUDIO_OK;
    }
    /* Caller-owned scratch, never published unless keep becomes1. There is
     * no need for a second transactional copy on the shared Host stack. */
    memset(grant,0,sizeof(*grant));
    audio_result result=r->late_check(r->late_user,r->stream,(uint16_t)slot->group,&slot->projection,grant);
    if(result==AUDIO_E_TIMEOUT){++r->timing.late_budget;return AUDIO_OK;}
    if(result==AUDIO_E_BUSY || result==AUDIO_E_STATE || result==AUDIO_E_STALE ||
       result==AUDIO_E_UNSUPPORTED || result==AUDIO_E_CONTEXT) {
        ++r->timing.late_unavailable;return AUDIO_OK;
    }
    if(result!=AUDIO_OK){++r->timing.late_errors;return result;}
    uint64_t checked=0;result=observe(r,&checked);
    if(result!=AUDIO_OK){++r->timing.late_errors;return result;}
    if(grant->observed_us<decision || checked<grant->observed_us) {
        ++r->timing.late_errors;return AUDIO_E_DATA;
    }
    uint64_t slack=0;
    if(grant->play_us<=checked || audio_receive_response_slack(grant->play_us-checked,
       grant->response_us,grant->clock_error_us,&slack)!=AUDIO_OK) {
        ++r->timing.late_budget;return AUDIO_OK;
    }
    /* Preserve the first cutoff miss in failure[], but publish the final
     * decision observation so query/preemption cost cannot disappear. */
    grant->observed_us=checked;
    *keep=1;++r->timing.late_kept;return AUDIO_OK;
}
static int same_projection(const audio_delivery_projection *a,const audio_delivery_projection *b)
{
    if(!b)return a->kind==AUDIO_DELIVERY_NO_PROJECTION;
    return a->kind==b->kind && a->earliest_us==b->earliest_us && a->latest_us==b->latest_us &&
        a->protocol_tick==b->protocol_tick && a->protocol_fine_us==b->protocol_fine_us &&
        a->mapping_sequence==b->mapping_sequence && a->schedule_epoch==b->schedule_epoch;
}
static void push_outcome(audio_periodic_rx *r,audio_result result,int clock_failed,int old_stale)
{
    if(clock_failed)++r->causes.push_clock;
    else switch(result) {
    case AUDIO_OK:++r->causes.push_accepted;break;
    case AUDIO_E_TIMEOUT:++r->causes.push_late;break;
    case AUDIO_E_QUEUE_FULL:++r->causes.push_full;break;
    case AUDIO_E_DATA:++r->causes.push_invalid;break;
    case AUDIO_E_STALE:
        if(old_stale)++r->causes.push_stale;else ++r->causes.push_duplicate;
        break;
    default:++r->causes.push_other;break;
    }
}
static audio_result push_ready(audio_periodic_rx *r,uint64_t group,
    const audio_iob_periodic_identity *id,const uint8_t *pdu,uint16_t length,
    audio_periodic_resolve resolve,void *user)
{
    if(r->fragments!=1u || !r->receive_buffer_us)return AUDIO_E_UNSUPPORTED;
    if(length>r->max_pdu || length>r->max_sdu)return AUDIO_E_DATA;
    ++r->causes.push_attempts;r->busy=1;
    audio_result result=AUDIO_OK;int old_stale=0,clock_failed=0,copied=0,projection_failed=0;
    if(r->have_highest && group<=r->highest) {
        uint64_t age=r->highest-group;
        if(age>=64u){++r->stats.stale;result=AUDIO_E_STALE;old_stale=1;}
        else if(r->completed&(UINT64_C(1)<<age)){++r->stats.duplicates;result=AUDIO_E_STALE;}
    }
    audio_periodic_slot *slot=NULL;
    /* The serialized assembler owns both active and used. An empty
     * assembler has no duplicate in flight. Keep the replay check above
     * and the real post-copy admission and clock checks below. */
    if(result==AUDIO_OK && !r->stats.used)slot=&r->slots[0];
    else if(result==AUDIO_OK)for(unsigned n=0;n<AUDIO_RX_SLOTS;n++) {
        if(r->slots[n].active && r->slots[n].group==group) {
            audio_periodic_slot *held=&r->slots[n];uint64_t observed=0;
            if(held->projection.kind!=AUDIO_DELIVERY_CONDITIONAL_PROJECTION ||
               held->projection.protocol_tick!=id->delivery.coarse ||
               held->projection.protocol_fine_us!=id->delivery.fine_us) {
                ++r->stats.invalid;result=AUDIO_E_DATA;break;
            }
            /* The original target is immutable and already known. A late
             * duplicate cannot poison a valid SDU waiting for Host dispatch,
             * including one whose initial projection crossed its target. */
            result=observe(r,&observed);clock_failed=result!=AUDIO_OK;
            if(result==AUDIO_OK && observed>=held->delivery) {
                ++r->timing.rejected_late;result=AUDIO_E_TIMEOUT;
                timing_failure(r,AUDIO_PERIODIC_LATE_PUSH,group,held->delivery,
                    held->deadline,observed,length,AUDIO_RX_LOST,&held->projection,NULL);
            }
            /* Before target, retain the original duplicate/conflict rule:
             * no second copy, conflicting bytes poison the held SDU. */
            if(result==AUDIO_OK)result=append(r,held,0,pdu,length);
            break;
        }
        if(!r->slots[n].active && !slot)slot=&r->slots[n];
    }
    if(result==AUDIO_OK && !slot){++r->stats.overflow;result=AUDIO_E_QUEUE_FULL;}
    uint64_t before=0,after=0,decision=0,deadline=0;audio_delivery_projection projection={0};
    if(result==AUDIO_OK) {
        result=observe(r,&before);clock_failed=result!=AUDIO_OK;
        if(result==AUDIO_OK) {
            memset(slot,0,sizeof(*slot));slot->group=group;
            result=append(r,slot,0,pdu,length);copied=1;
            if(result==AUDIO_OK) {result=observe(r,&after);clock_failed=result!=AUDIO_OK;}
        }
    }
    if(result==AUDIO_OK) {
        ++r->timing.ready_projections;
        result=resolve(user,id,&projection,&deadline);
        projection_failed=result!=AUDIO_OK;
        if(result==AUDIO_OK) {
            result=observe(r,&decision);clock_failed=result!=AUDIO_OK;
        }
        if(result==AUDIO_OK && (projection.kind!=AUDIO_DELIVERY_CONDITIONAL_PROJECTION ||
           projection.earliest_us>projection.latest_us || deadline<=projection.latest_us ||
           projection.protocol_tick!=id->delivery.coarse || projection.protocol_fine_us!=id->delivery.fine_us ||
           !projection.mapping_sequence || !projection.schedule_epoch))result=AUDIO_E_DATA;
        if(result==AUDIO_OK && after>=projection.latest_us) {
            ++r->timing.rejected_late;++r->timing.ready_rejected;result=AUDIO_E_TIMEOUT;
            timing_failure(r,AUDIO_PERIODIC_LATE_PUSH,group,projection.latest_us,deadline,
                decision,length,AUDIO_RX_LOST,&projection,NULL);
        }
    }
    if(result==AUDIO_OK) {
        slot->projection=projection;slot->delivery=projection.latest_us;slot->deadline=deadline;
        slot->complete_before_us=before;slot->complete_after_us=after;slot->completion_valid=1;
        slot->held_us=decision;
        slot->active=1;++r->stats.used;++r->timing.held;
        if(r->stats.used>r->stats.high_water)r->stats.high_water=r->stats.used;
        if(decision>=slot->delivery)++r->timing.ready_late_bind;
    } else if(copied) {
        ++r->timing.ready_rollbacks;memset(slot,0,sizeof(*slot));
    }
    /* A mapping/parent timeout or stale projection is neither proven SDU
     * lateness nor a duplicate. Preserve its returned error, classify OTHER. */
    if(projection_failed)++r->causes.push_other;
    else push_outcome(r,result,clock_failed,old_stale);
    r->busy=0;return result;
}
static audio_result push_timed(audio_periodic_rx *r,uint32_t generation,
    uint64_t counter,const uint8_t *pdu,uint16_t length,uint64_t delivery,uint64_t deadline,
    const audio_delivery_projection *projection)
{
    if(!r || (!pdu && length) || deadline<=delivery)return AUDIO_E_ARGUMENT;
    if(projection && (projection->kind!=AUDIO_DELIVERY_CONDITIONAL_PROJECTION ||
       projection->earliest_us>projection->latest_us || projection->latest_us!=delivery ||
       projection->protocol_tick>UINT32_C(0x3fffffff) || projection->protocol_fine_us>=125u ||
       !projection->mapping_sequence || !projection->schedule_epoch))return AUDIO_E_ARGUMENT;
    if(r->busy)return AUDIO_E_CONTEXT;
    if(!r->initialized || !r->timed)return AUDIO_E_STATE;
    if(generation!=r->stream.generation)return AUDIO_E_STALE;
    ++r->causes.push_attempts;
    /* The native single-PDU SDU keeps its full64-bit identity without the
     * software division/remainder calls. General fragment geometry remains
     * unchanged; observe() below still decides admission at the same boundary. */
    unsigned fragment=r->fragments==1u?0u:(unsigned)(counter%r->fragments),offset=fragment*r->max_pdu;
    if(length>r->max_pdu || length>r->max_sdu-offset){
        ++r->stats.invalid;++r->causes.push_invalid;return AUDIO_E_DATA;
    }
    r->busy=1;uint64_t now=0;audio_result result=observe(r,&now);
    int clock_failed=result!=AUDIO_OK,old_stale=0;
    uint64_t group=r->fragments==1u?counter:counter/r->fragments;
    if(result==AUDIO_OK && now>=delivery){
        ++r->timing.rejected_late;result=AUDIO_E_TIMEOUT;
        timing_failure(r,AUDIO_PERIODIC_LATE_PUSH,group,delivery,deadline,now,length,AUDIO_RX_LOST,projection,NULL);
    }
    if(result==AUDIO_OK && r->have_highest && group<=r->highest) {
        uint64_t age=r->highest-group;
        if(age>=64){++r->stats.stale;result=AUDIO_E_STALE;old_stale=1;}
        else if(r->completed&(UINT64_C(1)<<age)){++r->stats.duplicates;result=AUDIO_E_STALE;}
    }
    audio_periodic_slot *slot=NULL,*free_slot=NULL;
    if(result==AUDIO_OK)for(unsigned n=0;n<AUDIO_RX_SLOTS;n++) {
        if(r->slots[n].active && r->slots[n].group==group)slot=&r->slots[n];
        else if(!r->slots[n].active && !free_slot)free_slot=&r->slots[n];
    }
    if(result==AUDIO_OK && slot && (slot->delivery!=delivery || slot->deadline!=deadline ||
       !same_projection(&slot->projection,projection))) {
        /* Reject a mismatched time identity without extending, shrinking or
         * retiring the existing borrower. No application callback from push. */
        ++r->stats.invalid;result=AUDIO_E_DATA;
    }
    if(result==AUDIO_OK && !slot) {
        if(!free_slot){++r->stats.overflow;result=AUDIO_E_QUEUE_FULL;}
        else {
            slot=free_slot;memset(slot,0,sizeof(*slot));slot->group=group;
            if(projection)slot->projection=*projection;
            slot->active=1;slot->delivery=delivery;slot->deadline=deadline;++r->stats.used;
            if(r->stats.used>r->stats.high_water)r->stats.high_water=r->stats.used;
        }
    }
    if(result==AUDIO_OK) {
        int ready=slot->ready;result=append(r,slot,fragment,pdu,length);
        if(!ready && slot->ready)++r->timing.held;
        if(r->receive_buffer_us && !ready && slot->ready && slot->status==AUDIO_RX_VALID) {
            slot->complete_before_us=now;
            audio_result capture=observe(r,&slot->complete_after_us);
            if(capture==AUDIO_OK) {
                slot->held_us=slot->complete_after_us;slot->completion_valid=1;
            }
            else { result=capture;clock_failed=1; }
        }
    }
    push_outcome(r,result,clock_failed,old_stale);
    r->busy=0;return result;
}
audio_result audio_periodic_push_timed(audio_periodic_rx *r,uint32_t generation,
    uint64_t counter,const uint8_t *pdu,uint16_t length,uint64_t delivery,uint64_t deadline)
{ return push_timed(r,generation,counter,pdu,length,delivery,deadline,NULL); }
audio_result audio_periodic_push_projected(audio_periodic_rx *r,uint32_t generation,
    uint64_t counter,const uint8_t *pdu,uint16_t length,uint64_t delivery,uint64_t deadline,
    const audio_delivery_projection *projection)
{
    if(!projection)return AUDIO_E_ARGUMENT;
    return push_timed(r,generation,counter,pdu,length,delivery,deadline,projection);
}
static audio_result push_framed(audio_periodic_rx *r,uint32_t generation,
    uint64_t counter,uint8_t sdu_in_group,const uint8_t *body,size_t size,
    uint64_t delivery,uint64_t deadline,const audio_delivery_projection *projection,int timed,
    const audio_iob_periodic_identity *id,audio_periodic_resolve resolve,void *user)
{
    if(!r || !body || sdu_in_group>31)return AUDIO_E_ARGUMENT;
    if(r->busy)return AUDIO_E_CONTEXT;
    if(!r->initialized || (r->timed!=0)!=timed)return AUDIO_E_STATE;
    if(generation!=r->stream.generation)return AUDIO_E_STALE;
    uintptr_t p=(uintptr_t)body,owner=(uintptr_t)r;
    if(size>UINTPTR_MAX-p || sizeof(*r)>UINTPTR_MAX-owner ||
       (p<owner+sizeof(*r) && owner<p+size))return AUDIO_E_ARGUMENT;
    if(projection) {
        uintptr_t q=(uintptr_t)projection;
        if(sizeof(*projection)>UINTPTR_MAX-q ||
           (q<owner+sizeof(*r) && owner<q+sizeof(*projection)))return AUDIO_E_ARGUMENT;
    }
    audio_iob_periodic_frame frame;
    audio_result result=audio_iob_periodic_frame_decode(body,size,&frame);
    if(result!=AUDIO_OK)return result;
    if(!r->fragments || r->fragments>AUDIO_PERIODIC_FRAGMENTS)return AUDIO_E_STATE;
    unsigned fragment=r->fragments==1u?0u:(unsigned)(counter%r->fragments);
    const audio_iob_periodic_geometry geometry={r->max_sdu,r->max_pdu};
    audio_iob_periodic_shape shape;
    result=audio_iob_periodic_shape_get(&geometry,fragment,&shape);
    if(result!=AUDIO_OK || shape.fragments!=r->fragments)return AUDIO_E_STATE;
    if(frame.sdu_in_group!=sdu_in_group || frame.segment!=shape.segment)return AUDIO_E_DATA;
    if(resolve)return push_ready(r,counter,id,frame.data,frame.length,resolve,user);
    /* No callback or copy until every wire identity check above passes.
     * Existing fixed-period assembly owns the only payload copy/duplicate
     * history/deadline. Never create a second reassembly pool here. */
    return timed?push_timed(r,generation,counter,frame.data,frame.length,delivery,deadline,projection):
        audio_periodic_push(r,generation,counter,frame.data,frame.length,delivery,deadline);
}
audio_result audio_periodic_push_framed(audio_periodic_rx *r,uint32_t generation,
    uint64_t counter,uint8_t sdu_in_group,const uint8_t *body,size_t size,
    uint64_t delivery,uint64_t deadline,const audio_delivery_projection *projection)
{ return push_framed(r,generation,counter,sdu_in_group,body,size,delivery,deadline,projection,1,NULL,NULL,NULL); }
static audio_result push_identified(audio_periodic_rx *r,uint32_t generation,
    const audio_iob_periodic_identity *id,const uint8_t *body,size_t size,
    uint64_t delivery,uint64_t deadline,const audio_delivery_projection *projection,int timed,
    audio_periodic_resolve resolve,void *user)
{
    if(!r || !id)return AUDIO_E_ARGUMENT;
    if(r->busy)return AUDIO_E_CONTEXT;
    if(!r->initialized || (r->timed!=0)!=timed)return AUDIO_E_STATE;
    if(generation!=r->stream.generation)return AUDIO_E_STALE;
    uintptr_t p=(uintptr_t)id,owner=(uintptr_t)r;
    if(sizeof(*id)>UINTPTR_MAX-p || sizeof(*r)>UINTPTR_MAX-owner ||
       (p<owner+sizeof(*r) && owner<p+sizeof(*id)))return AUDIO_E_ARGUMENT;
    if(!r->fragments || r->fragments>AUDIO_PERIODIC_FRAGMENTS ||
       id->pdus_per_sdu!=r->fragments || !id->sdus_per_group ||
       (unsigned)id->sdus_per_group*r->fragments>15u ||
       id->fragment>=r->fragments || id->counter>=(UINT64_C(1)<<39) ||
       id->sdu>=(UINT64_C(1)<<39) || id->group>=(UINT64_C(1)<<39) ||
       id->sdu_in_group>=id->sdus_per_group || id->ordinal!=(unsigned)id->sdu_in_group*r->fragments+id->fragment ||
       id->counter<id->ordinal || id->sdu<id->sdu_in_group ||
       id->delivery.coarse>AUDIO_RADIO_MASK || id->delivery.fine_us>=125u)return AUDIO_E_DATA;
    /* Validate the identity's own batch arithmetic before trusting its SDU
     * axis. The accepted wire/parent/epoch and PDU origin are still supplied
     * by the serialized backend, never learned from bytes or side logs. */
    if(id->sdu!=id->group*id->sdus_per_group+id->sdu_in_group ||
       id->counter-id->ordinal<id->group*id->sdus_per_group*r->fragments)
        return AUDIO_E_DATA;
    const uint64_t maximum=(UINT64_C(1)<<39)-1u;
    /* Earlier checks already prove SDU<=maximum and fragment0 for a
     * one-fragment SDU. Retain the full-width overflow test for every other
     * geometry, rather than truncating the logical SDU/counter to32bits. */
    if(r->fragments!=1u && id->sdu>(maximum-id->fragment)/r->fragments)return AUDIO_E_DATA;
    if(projection && (projection->protocol_tick!=id->delivery.coarse ||
       projection->protocol_fine_us!=id->delivery.fine_us))return AUDIO_E_DATA;
    /* Native PDU counters include their independent origin. Assembly instead
     * indexes the logical SDU and fragment. Dividing native counter directly
     * would silently shift the public sequence, or split one SDU into slots. */
    uint64_t assembled=id->sdu*r->fragments+id->fragment;
    return push_framed(r,generation,assembled,id->sdu_in_group,
        body,size,delivery,deadline,projection,timed,id,resolve,user);
}
audio_result audio_periodic_push_identified(audio_periodic_rx *r,uint32_t generation,
    const audio_iob_periodic_identity *id,const uint8_t *body,size_t size,
    uint64_t delivery,uint64_t deadline,const audio_delivery_projection *projection)
{ return push_identified(r,generation,id,body,size,delivery,deadline,projection,1,NULL,NULL); }
audio_result audio_periodic_push_identified_resolved(audio_periodic_rx *r,uint32_t generation,
    const audio_iob_periodic_identity *id,const uint8_t *body,size_t size,audio_periodic_resolve resolve,void *user)
{
    if(!resolve)return AUDIO_E_ARGUMENT;
    return push_identified(r,generation,id,body,size,0,0,NULL,1,resolve,user);
}
audio_result audio_periodic_push_identified_local(audio_periodic_rx *r,uint32_t generation,
    const audio_iob_periodic_identity *id,const uint8_t *body,size_t size,uint64_t now,uint64_t deadline)
{ return push_identified(r,generation,id,body,size,now,deadline,NULL,0,NULL,NULL); }
audio_result audio_periodic_next_delivery(const audio_periodic_rx *r,uint64_t *out)
{
    if(!r || !out)return AUDIO_E_ARGUMENT;
    if(r->busy)return AUDIO_E_CONTEXT;
    if(!r->initialized || !r->timed)return AUDIO_E_STATE;
    if(!r->stats.used)return AUDIO_E_BUSY;
    if(r->stats.used==1 && r->slots[0].active) {
        *out=r->slots[0].delivery;
        return AUDIO_OK;
    }
    uint64_t first=UINT64_MAX;int found=0;
    for(unsigned n=0;n<AUDIO_RX_SLOTS;n++)if(r->slots[n].active && (!found || r->slots[n].delivery<first)) {
        first=r->slots[n].delivery;found=1;
    }
    if(!found)return AUDIO_E_BUSY;
    *out=first;return AUDIO_OK;
}
audio_result audio_periodic_poll_timed(audio_periodic_rx *r)
{
    if(!r)return AUDIO_E_ARGUMENT;
    if(r->busy)return AUDIO_E_CONTEXT;
    if(!r->initialized || !r->timed)return AUDIO_E_STATE;
    r->busy=1;audio_result result=AUDIO_OK;
    for(unsigned dispatch=0;dispatch<AUDIO_RX_SLOTS;dispatch++) {
        uint64_t now=0;result=observe(r,&now);if(result!=AUDIO_OK)break;
        /* Even an empty poll must observe monotonicity. */
        if(!r->stats.used)break;
        audio_periodic_slot *slot=NULL;
        for(unsigned n=0;n<AUDIO_RX_SLOTS;n++)if(r->slots[n].active && r->slots[n].delivery<=now &&
            (!slot || r->slots[n].delivery<slot->delivery ||
             (r->slots[n].delivery==slot->delivery && r->slots[n].group<slot->group)))slot=&r->slots[n];
        if(!slot)break;
        audio_rx_status status=(audio_rx_status)slot->status;uint16_t length=slot->total;
        audio_periodic_late_grant grant;int keep=0;
        audio_delivery_reason reason=status==AUDIO_RX_VALID?AUDIO_DELIVERY_VALID:AUDIO_DELIVERY_CONTENT_INVALID;
        if(!slot->ready){
            reason=AUDIO_DELIVERY_INCOMPLETE;++r->causes.dispatch_incomplete;
            ++r->timing.incomplete;++r->stats.expired;status=AUDIO_RX_LOST;length=0;
            timing_failure(r,AUDIO_PERIODIC_INCOMPLETE,slot->group,slot->delivery,slot->deadline,
                now,0,AUDIO_RX_LOST,&slot->projection,NULL);
        } else if(now>=slot->deadline){
            if(status==AUDIO_RX_VALID && r->late_check) {
                result=late_window(r,slot,now,&grant,&keep);
                if(result!=AUDIO_OK) {
                    /* No dispatch happened, but the known cutoff miss must
                     * survive an UNKNOWN policy/clock error. Keep storage. */
                    timing_failure(r,AUDIO_PERIODIC_LATE_QUERY_ERROR,slot->group,slot->delivery,
                        slot->deadline,now,length,(uint8_t)status,&slot->projection,slot);
                    break;
                }
            }
            reason=AUDIO_DELIVERY_HOST_LATE;++r->causes.dispatch_late;
            ++r->timing.late;
            if(!keep){++r->stats.expired;status=AUDIO_RX_LOST;length=0;}
            timing_failure(r,AUDIO_PERIODIC_LATE_DISPATCH,slot->group,slot->delivery,slot->deadline,
                now,length,(uint8_t)status,&slot->projection,slot);
        } else if(status==AUDIO_RX_VALID)++r->causes.dispatch_valid;
        else ++r->causes.dispatch_invalid;
        uint64_t dispatched=keep?grant.observed_us:now;
        if(r->timing.samples<4) {
            unsigned i=r->timing.samples++;
            r->timing.sample[i].group=slot->group;r->timing.sample[i].delivery=slot->delivery;
            r->timing.sample[i].deadline=slot->deadline;r->timing.sample[i].observed=dispatched;
            r->timing.sample[i].length=length;r->timing.sample[i].status=(uint8_t)status;
        }
        audio_delivery_distribution_observe(&r->timing.dispatch_deviation,r->stream.generation,
            (uint16_t)slot->group,slot->delivery,slot->deadline,dispatched,1);
        ++r->timing.dispatches;++r->causes.dispatches;deliver(r,slot,status,length,reason,dispatched,keep?&grant:NULL);
    }
    r->busy=0;return result;
}
