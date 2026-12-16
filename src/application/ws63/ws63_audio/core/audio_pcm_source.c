#include "audio_internal.h"
#include "audio_pcm_source.h"
#include <string.h>

static int same_format(const audio_pcm_format *a,const audio_pcm_format *b)
{
    return a->sample_rate_hz==b->sample_rate_hz && a->interval_us==b->interval_us &&
        a->sdu_bytes==b->sdu_bytes && a->bits==b->bits && a->channels==b->channels &&
        a->signed_samples==b->signed_samples && a->little_endian==b->little_endian;
}
static int overlaps(const void *a,size_t an,const void *b,size_t bn)
{
    uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    return an>UINTPTR_MAX-x || bn>UINTPTR_MAX-y || (x<y+bn && y<x+an);
}
static int output_ok(const audio_pcm_source *s,const void *p,size_t n)
{
    return p && !overlaps(s,sizeof(*s),p,n) && !overlaps(s->context,sizeof(*s->context),p,n) &&
        !overlaps(s->scratch,s->capacity,p,n);
}
audio_result audio_pcm_source_init(audio_pcm_source *s,audio_context *c,uint8_t *scratch,size_t capacity)
{
    if(!s || !c || !scratch || !capacity || !c->backend.lock || !c->backend.unlock ||
       !c->backend.in_isr || !c->backend.now_us || overlaps(s,sizeof(*s),c,sizeof(*c)) ||
       overlaps(s,sizeof(*s),scratch,capacity) || overlaps(c,sizeof(*c),scratch,capacity))return AUDIO_E_ARGUMENT;
    if(c->backend.in_isr(c->backend.user))return AUDIO_E_CONTEXT;
    uintptr_t key=c->backend.lock(c->backend.user);audio_result r=AUDIO_OK;
    if(s->context)r=AUDIO_E_STATE;
    else if(c->source_serial==UINT32_MAX)r=AUDIO_E_RESOURCE;
    else *s=(audio_pcm_source){.context=c,.id=++c->source_serial,.scratch=scratch,.capacity=capacity};
    c->backend.unlock(c->backend.user,key);return r;
}
audio_result audio_pcm_source_start(audio_pcm_source *s,const audio_pcm_source_config *p,uint32_t *lease)
{
    if(!s || !s->context || !p || !output_ok(s,lease,sizeof(*lease)))return AUDIO_E_ARGUMENT;
    audio_context *c=s->context;
    if(c->backend.in_isr(c->backend.user))return AUDIO_E_CONTEXT;
    audio_pcm_layout layout;
    audio_result r=audio_pcm_measure_layout(&p->format,&layout);if(r!=AUDIO_OK)return r;
    if(!p->origin_us || p->end_us<=p->origin_us || p->end_us>UINT64_MAX-100000u ||
       p->pattern<AUDIO_PCM_ZERO || p->pattern>AUDIO_PCM_SINE || p->stream.id!=1 ||
       !p->stream.generation)return AUDIO_E_ARGUMENT;
    if(layout.frame_bytes>s->capacity || layout.frame_bytes>AUDIO_MAX_SDU)return AUDIO_E_QUEUE_FULL;
    uint64_t last=(p->end_us-p->origin_us-1u)/p->format.interval_us;
    if(last>=UINT32_MAX || last>UINT64_MAX/layout.samples_per_channel ||
       p->first_sample>UINT64_MAX-last*layout.samples_per_channel ||
       p->first_sample+last*layout.samples_per_channel>UINT64_MAX-(layout.samples_per_channel-1u))return AUDIO_E_RESOURCE;
    /* This helper generates interleaved scalar samples; include channel-count
     * arithmetic before committing, just as generate_frame does. */
    uint64_t last_sample=p->first_sample+last*layout.samples_per_channel+layout.samples_per_channel-1u;
    if(last_sample>(UINT64_MAX-(layout.channels-1u))/layout.channels)return AUDIO_E_RESOURCE;
    uintptr_t key=c->backend.lock(c->backend.user);r=AUDIO_OK;
    if(s->status.active || s->status.busy)r=AUDIO_E_BUSY;
    else if(s->status.lease==UINT32_MAX)r=AUDIO_E_RESOURCE;
    else if(c->generation!=p->stream.generation)r=AUDIO_E_STALE;
    else if(c->state!=AUDIO_STREAMING || c->pending || c->backend_fault)r=AUDIO_E_STATE;
    else if(!same_format(&c->format,&p->format))r=AUDIO_E_UNSUPPORTED;
    else {
        uint32_t next_lease=s->status.lease+1u;s->config=*p;
        s->prepared_done=0;
        s->status=(audio_pcm_source_status){.lease=next_lease,.active=1};*lease=next_lease;
    }
    c->backend.unlock(c->backend.user,key);return r;
}
audio_result audio_pcm_source_stop(audio_pcm_source *s,uint32_t lease)
{
    if(!s || !s->context || !lease)return AUDIO_E_ARGUMENT;
    audio_context *c=s->context;
    if(c->backend.in_isr(c->backend.user))return AUDIO_E_CONTEXT;
    uintptr_t key=c->backend.lock(c->backend.user);audio_result r=AUDIO_OK;
    if(lease!=s->status.lease)r=AUDIO_E_STALE;
    else {s->status.active=0;s->prepared_done=0;if(s->status.busy)r=AUDIO_E_BUSY;}
    c->backend.unlock(c->backend.user,key);return r;
}
audio_result audio_pcm_source_read(audio_pcm_source *s,audio_pcm_source_status *out)
{
    if(!s || !s->context || !output_ok(s,out,sizeof(*out)))return AUDIO_E_ARGUMENT;
    audio_context *c=s->context;
    if(c->backend.in_isr(c->backend.user))return AUDIO_E_CONTEXT;
    uintptr_t key=c->backend.lock(c->backend.user);*out=s->status;
    c->backend.unlock(c->backend.user,key);return AUDIO_OK;
}
/* Both source observations and claims use current public state under the
 * core lock. Native completion and endpoint retirement are separate. */
static audio_result source_available(const audio_pcm_source *s,const audio_context *c)
{
    if(s->status.busy)return AUDIO_E_BUSY;
    if(c->generation!=s->config.stream.generation)return AUDIO_E_STALE;
    if(!s->status.active || c->state!=AUDIO_STREAMING || c->pending || c->backend_fault)return AUDIO_E_STATE;
    return AUDIO_OK;
}
audio_result audio_pcm_source_read_window(audio_pcm_source *s,audio_pcm_source_window *out)
{
    if(!s || !s->context || !output_ok(s,out,sizeof(*out)))return AUDIO_E_ARGUMENT;
    audio_context *c=s->context;
    if(c->backend.in_isr(c->backend.user))return AUDIO_E_CONTEXT;
    uintptr_t key=c->backend.lock(c->backend.user);
    audio_result r=source_available(s,c);
    if(r==AUDIO_OK)*out=(audio_pcm_source_window){.origin_us=s->config.origin_us,
        .duration_us=s->config.end_us-s->config.origin_us,.generation=s->config.stream.generation,
        .lease=s->status.lease,.period_us=s->config.format.interval_us,.next=s->status.next,
        .generated=s->status.generated,.credits=c->stats.credits};
    c->backend.unlock(c->backend.user,key);return r;
}
audio_result audio_pcm_source_poll(audio_pcm_source *s,uint32_t lease,audio_pcm_source_record *out)
{
    if(!s || !s->context || !lease || !output_ok(s,out,sizeof(*out)))return AUDIO_E_ARGUMENT;
    audio_context *c=s->context;
    if(c->backend.in_isr(c->backend.user))return AUDIO_E_CONTEXT;
    uint64_t now=c->backend.now_us(c->backend.user);
    return audio_pcm_source_poll_observed(s,lease,now,out);
}
static audio_result source_observed(const audio_pcm_source *s,uint32_t lease,uint64_t now)
{
    const audio_context *c=s->context;
    audio_result r=lease==s->status.lease?source_available(s,c):AUDIO_E_STALE;
    if(r!=AUDIO_OK)return r;
    if(!now)return AUDIO_E_DATA;
    if(now<s->config.origin_us)return AUDIO_E_BUSY;
    if(now>=s->config.end_us)return AUDIO_E_STATE;
    if(c->source_borrows==UINT32_MAX)return AUDIO_E_RESOURCE;
    return AUDIO_OK;
}
static audio_result source_index(const audio_pcm_source *s,uint32_t lease,uint64_t now,uint32_t *index)
{
    audio_result r=source_observed(s,lease,now);
    if(r!=AUDIO_OK)return r;
    /* The next ordinal is only a hint. Recheck the absolute interval on
     * each side of generation. A skipped or older slot still needs the
     * quotient, but the common on-time path avoids it under the lock. */
    if(audio_pcm_source_slot_remaining(s->config.origin_us,s->config.format.interval_us,s->status.next,now)) {
        *index=s->status.next;
        return AUDIO_OK;
    }
    *index=(uint32_t)((now-s->config.origin_us)/s->config.format.interval_us);
    return *index<s->status.next?AUDIO_E_BUSY:AUDIO_OK;
}
static audio_result source_generate(audio_pcm_source *s,uint32_t index)
{
    audio_pcm_layout layout;
    audio_result r=audio_pcm_measure_layout(&s->config.format,&layout);
    if(r!=AUDIO_OK)return r;
    return audio_pcm_generate_frame(&s->config.format,s->config.pattern,s->config.seed,
        s->config.first_sample+(uint64_t)index*layout.samples_per_channel,s->scratch,s->capacity);
}
static void (*source_unborrow(audio_pcm_source *s))(void)
{
    audio_context *c=s->context;
    --c->source_borrows;s->status.busy=0;
    if(!c->source_borrows && c->pending && c->completed && c->completion==AUDIO_OK &&
       (c->operation==AUDIO_STOP || c->operation==AUDIO_RELEASE ||
        (c->operation==AUDIO_CONFIGURE && c->state==AUDIO_READY)))return s->config.notify_retired;
    return NULL;
}
audio_result audio_pcm_source_prepare(audio_pcm_source *s,uint32_t lease,uint64_t now)
{
    if(!s || !s->context || !lease)return AUDIO_E_ARGUMENT;
    audio_context *c=s->context;
    if(c->backend.in_isr(c->backend.user))return AUDIO_E_CONTEXT;
    uintptr_t key=c->backend.lock(c->backend.user);
    uint32_t index;
    audio_result r=source_index(s,lease,now,&index);
    if(r==AUDIO_OK && s->prepared_done && s->prepared_index==index)r=AUDIO_E_BUSY;
    if(r!=AUDIO_OK){c->backend.unlock(c->backend.user,key);return r;}
    s->prepared_done=0;s->status.busy=1;++c->source_borrows;
    c->backend.unlock(c->backend.user,key);

    r=source_generate(s,index);
    uint64_t done=c->backend.now_us(c->backend.user);
    key=c->backend.lock(c->backend.user);
    void (*notify)(void)=source_unborrow(s);
    if(r==AUDIO_OK) {
        uint32_t current;
        if(done<now)r=AUDIO_E_DATA;
        else if(!s->status.active)r=AUDIO_E_CANCELLED;
        else r=source_index(s,lease,done,&current);
        if(r==AUDIO_OK && current!=index)r=AUDIO_E_TIMEOUT;
        if(r==AUDIO_OK){s->prepared_index=index;s->prepared_at=now;s->prepared_done=done;}
    }
    c->backend.unlock(c->backend.user,key);
    if(notify)notify();
    return r;
}
static void source_advance(audio_pcm_source *s,const audio_pcm_source_record *record)
{
    s->prepared_done=0;
    s->status.skipped+=record->skipped;
    s->status.next=record->index+1u;
    ++s->status.attempts;
}
#if defined(WS63_AUDIO_PCM_HOST_SOURCE_CLAIM) && defined(__GNUC__) && !defined(__clang__)
__attribute__((noinline,noclone))
#endif
static audio_result source_poll_owned(audio_pcm_source *s,uint32_t lease,uint64_t now,audio_pcm_source_record *out,
    uint32_t expected_index)
{
    if(!s || !s->context || !lease || !output_ok(s,out,sizeof(*out)))return AUDIO_E_ARGUMENT;
    audio_context *c=s->context;
    if(c->backend.in_isr(c->backend.user))return AUDIO_E_CONTEXT;
    uintptr_t key=c->backend.lock(c->backend.user);
    const unsigned prepared_only=expected_index!=UINT32_MAX;
    uint32_t index=expected_index;
    audio_result r;
    unsigned prepared=0;
    if(prepared_only) {
        r=source_observed(s,lease,now);
        if(r==AUDIO_OK && (index<s->status.next || s->prepared_index!=index ||
            !s->prepared_done || s->prepared_done>now ||
            !audio_pcm_source_slot_remaining(s->config.origin_us,s->config.format.interval_us,index,now)))
            r=AUDIO_E_BUSY;
        prepared=1;
    } else {
        r=source_index(s,lease,now,&index);
        if(r==AUDIO_OK)prepared=s->prepared_done && s->prepared_index==index && s->prepared_done<=now;
    }
    if(r!=AUDIO_OK){c->backend.unlock(c->backend.user,key);return r;}
    s->status.busy=1;++c->source_borrows;
    audio_pcm_source_record record={.lease=lease,.index=index,.skipped=index-s->status.next,
        .scheduled_us=s->config.origin_us+(uint64_t)index*s->config.format.interval_us,.entered_us=now};
    if(prepared) {
        record.entered_us=s->prepared_at;record.generated_us=s->prepared_done;
        record.prepared=1;record.generated=1;
    }
    if(!prepared_only)source_advance(s,&record);
    /* Config/scratch cannot be replaced until busy retires. Stop only changes
     * active. No lock over generation, public copy, notify_submit or callbacks. */
    c->backend.unlock(c->backend.user,key);
    if(!record.prepared) {
        r=source_generate(s,index);
        record.generated_us=c->backend.now_us(c->backend.user);record.generated=(uint8_t)(r==AUDIO_OK);
        if(r==AUDIO_OK && (!record.generated_us || record.generated_us<now))r=AUDIO_E_DATA;
    }
    if(r==AUDIO_OK && record.generated_us>=record.scheduled_us+100000u)r=AUDIO_E_TIMEOUT;
    key=c->backend.lock(c->backend.user);
    if(r==AUDIO_OK && !s->status.active)r=AUDIO_E_CANCELLED;
    c->backend.unlock(c->backend.user,key);
    if(r==AUDIO_OK) {
        record.submit_us=c->backend.now_us(c->backend.user);
        key=c->backend.lock(c->backend.user);
        if(!s->status.active)r=AUDIO_E_CANCELLED;
        c->backend.unlock(c->backend.user,key);
        if(r==AUDIO_OK && s->config.admit)r=s->config.admit(s->config.admit_user);
    }
    if(prepared_only) {
        key=c->backend.lock(c->backend.user);
        /* A Host guard can change while this borrow is held. Leave the
         * current PCM and ordinal available for the regular relay if the
         * guard becomes busy. STOP may already have invalidated the scratch. */
        if(r==AUDIO_E_BUSY && s->status.active) {
            void (*notify)(void)=source_unborrow(s);
            c->backend.unlock(c->backend.user,key);
            if(notify)notify();
            return AUDIO_E_BUSY;
        }
        if(!s->status.active)r=AUDIO_E_CANCELLED;
        source_advance(s,&record);
        c->backend.unlock(c->backend.user,key);
    }
    if(r==AUDIO_OK) {
        record.submit_called=1;
        const audio_tx_source_stamp stamp={.version=AUDIO_TX_SOURCE_VERSION,.owner=s->id,
            .lease=lease,.index=index,.scheduled_us=record.scheduled_us,
            .entered_us=record.entered_us,.submit_us=record.submit_us};
        r=audio_submit_source_before(c,s->config.stream,s->scratch,s->config.format.sdu_bytes,
            record.generated_us,record.scheduled_us+100000u,s,&stamp,&record.ticket);
    }
    record.returned_us=c->backend.now_us(c->backend.user);record.result=r;
    key=c->backend.lock(c->backend.user);
    s->status.generated+=record.generated;
    if(r==AUDIO_OK)++s->status.accepted;else ++s->status.rejected;
    void (*notify)(void)=source_unborrow(s);
    *out=record;c->backend.unlock(c->backend.user,key);
    /* No s/c/config/scratch access after unlocking: a successful source stop
     * may now allow their caller-owned storage to be reused. */
    if(notify)notify();
    return r;
}
audio_result audio_pcm_source_poll_observed(audio_pcm_source *s,uint32_t lease,uint64_t now,audio_pcm_source_record *out)
{ return source_poll_owned(s,lease,now,out,UINT32_MAX); }
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
audio_result audio_pcm_source_claim_prepared(audio_pcm_source *s,uint32_t lease,uint32_t index,
    uint64_t now,audio_pcm_source_record *out)
{
    if(index==UINT32_MAX)return AUDIO_E_ARGUMENT;
    return source_poll_owned(s,lease,now,out,index);
}
#endif
