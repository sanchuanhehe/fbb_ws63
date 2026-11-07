#include "audio_internal.h"
#include "audio_zero_trace.h"
#include <limits.h>
#include <string.h>
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
static void count(audio_zero_trace *z,uint32_t *v)
{ if(*v==UINT32_MAX)z->saturated=1;else ++*v; }
static int near(uint64_t a,uint64_t b)
{ return a && b && (a>b?a-b:b-a)<=1000000u; }
static uint64_t stamp(const audio_zero_evidence *e)
{ return e->host_us?e->host_us:e->formal_us?e->formal_us:e->late_us; }
static void merge(audio_zero_evidence *a,const audio_zero_evidence *b)
{
    a->generation=b->generation;a->sequence=b->sequence;
    if(b->push_seen) {
        a->counter=b->counter;a->enqueue_before_us=b->enqueue_before_us;
        a->enqueue_after_us=b->enqueue_after_us;a->dequeued_us=b->dequeued_us;
        a->target_us=b->target_us;a->host_us=b->host_us;a->native_epoch=b->native_epoch;
        a->rx_epoch=b->rx_epoch;a->push_result=b->push_result;
        a->native_valid=b->native_valid;a->push_seen=1;
    }
    if(b->formal_seen && !a->formal_seen){a->formal_seen=1;a->formal_us=b->formal_us;}
    if(b->late_seen && !a->late_seen){a->late_seen=1;a->late_us=b->late_us;}
}
static void stage_locked(audio_context *c,const audio_zero_evidence *e)
{
    audio_zero_trace *z=&c->zero_trace;
    if(z->reported)return;
    if(!e->generation || !stamp(e)){count(z,&z->invalid);return;}
    audio_zero_evidence *h=NULL;
    for(unsigned i=0;i<AUDIO_ZERO_HISTORY_CAPACITY;i++)
        if(z->history[i].generation==e->generation && z->history[i].sequence==e->sequence &&
           near(stamp(&z->history[i]),stamp(e))){h=&z->history[i];break;}
    if(!h) {
        h=&z->history[z->history_next];if(h->generation)count(z,&z->history_overwrites);
        memset(h,0,sizeof(*h));h->generation=e->generation;h->sequence=e->sequence;
        z->history_next=(z->history_next+1u)%AUDIO_ZERO_HISTORY_CAPACITY;
    }
    merge(h,e);
    for(unsigned i=0;i<z->used;i++) {
        audio_zero_record *r=&z->records[i];
        if(r->generation==e->generation && r->sequence==e->sequence && near(r->planned_us,stamp(e)))
            merge(&r->evidence,e);
    }
}
void audio_zero_native(audio_context *c,const audio_zero_evidence *e)
{
    if(!c || !e || c->backend.in_isr(c->backend.user))return;
    uintptr_t k=c->backend.lock(c->backend.user);stage_locked(c,e);c->backend.unlock(c->backend.user,k);
}
void audio_zero_formal(audio_context *c,uint32_t gen,uint16_t seq,uint64_t at)
{
    audio_zero_evidence e={.generation=gen,.sequence=seq,.formal_us=at,.formal_seen=1};
    audio_zero_native(c,&e);
}
void audio_zero_tx_source(audio_context *c,uint32_t gen,uint32_t ticket,uint32_t index,
    uint64_t scheduled,uint64_t generated,uint64_t deadline)
{
    if(!c || c->backend.in_isr(c->backend.user))return;
    uintptr_t k=c->backend.lock(c->backend.user);audio_zero_trace *z=&c->zero_trace;audio_zero_tx *slot=NULL;
    for(unsigned i=0;i<AUDIO_TX_SLOTS;i++) {
        if(z->tx_pending[i].active && z->tx_pending[i].generation==gen && z->tx_pending[i].ticket==ticket) {
            count(z,&z->invalid);c->backend.unlock(c->backend.user,k);return;
        }
        if(!z->tx_pending[i].active)slot=&z->tx_pending[i];
    }
    if(!slot || !gen || !ticket || !generated || generated<scheduled || deadline<=scheduled)count(z,&z->invalid);
    else *slot=(audio_zero_tx){.generation=gen,.ticket=ticket,.source_index=index,
        .scheduled_us=scheduled,.generated_us=generated,.deadline_us=deadline,.active=1};
    c->backend.unlock(c->backend.user,k);
}
void audio_zero_tx_sent(audio_context *c,uint32_t gen,uint32_t ticket,audio_result result)
{
    if(!c || c->backend.in_isr(c->backend.user))return;
    uintptr_t k=c->backend.lock(c->backend.user);audio_zero_trace *z=&c->zero_trace;audio_zero_tx *slot=NULL;
    for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)if(z->tx_pending[i].active &&
        z->tx_pending[i].generation==gen && z->tx_pending[i].ticket==ticket){slot=&z->tx_pending[i];break;}
    if(!slot)count(z,&z->invalid);
    else {
        if(result!=AUDIO_OK && result!=AUDIO_E_TX_UNCONFIRMED) {
            count(z,&z->tx_seen);
            if(z->tx_used==AUDIO_ZERO_TRACE_CAPACITY)count(z,&z->tx_overflow);
            else {audio_zero_tx *r=&z->tx_failures[z->tx_used++];*r=*slot;r->result=result;
                r->completed_us=c->backend.now_us(c->backend.user);
                if(!r->completed_us || r->completed_us<r->generated_us)count(z,&z->invalid);}
        }
        memset(slot,0,sizeof(*slot));
    }
    c->backend.unlock(c->backend.user,k);
}
void audio_zero_tx_window(audio_context *c,uint32_t gen,uint32_t ticket,uint64_t counter,
    unsigned flags,unsigned stage,audio_result result)
{
    if(!c || c->backend.in_isr(c->backend.user))return;
    uintptr_t k=c->backend.lock(c->backend.user);audio_zero_tx *slot=NULL;
    for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)if(c->zero_trace.tx_pending[i].active &&
        c->zero_trace.tx_pending[i].generation==gen && c->zero_trace.tx_pending[i].ticket==ticket)
        {slot=&c->zero_trace.tx_pending[i];break;}
    if(!slot)count(&c->zero_trace,&c->zero_trace.invalid);
    else {
        slot->window_valid=(uint8_t)((flags&4u)!=0);slot->window_counter=slot->window_valid?counter:0;
        slot->native_called=(uint8_t)(stage==3 && slot->window_valid);slot->native_accepted=(uint8_t)(result==AUDIO_OK);
        slot->stage=(uint8_t)stage;
    }
    c->backend.unlock(c->backend.user,k);
}
audio_result audio_zero_tx_read(audio_context *c,unsigned i,audio_zero_tx *out)
{
    if(!c || !out)return AUDIO_E_ARGUMENT;
    if(c->backend.in_isr(c->backend.user))return AUDIO_E_CONTEXT;
    uintptr_t k=c->backend.lock(c->backend.user);audio_result r=AUDIO_OK;
    if(c->polling)r=AUDIO_E_CONTEXT;
    else if(c->state==AUDIO_STREAMING || c->pending || c->stats.tx_used || c->stats.rx_used)r=AUDIO_E_BUSY;
    else if(i>=c->zero_trace.tx_used)r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK)*out=c->zero_trace.tx_failures[i];
    c->backend.unlock(c->backend.user,k);return r;
}
void audio_zero_late_locked(audio_context *c,uint32_t gen,uint16_t seq,uint64_t at)
{
    audio_zero_evidence e={.generation=gen,.sequence=seq,.late_us=at,.late_seen=1};stage_locked(c,&e);
}
unsigned audio_zero_decision_locked(audio_context *c,uint64_t before,uint64_t skipped,unsigned match,unsigned used)
{
    audio_zero_trace *z=&c->zero_trace;count(z,&z->seen);
    if(z->reported || z->used==AUDIO_ZERO_TRACE_CAPACITY){count(z,&z->overflow);return UINT_MAX;}
    unsigned i=z->used++;audio_zero_record *r=&z->records[i];
    memset(r,0,sizeof(*r));r->generation=c->generation;r->sequence=(uint16_t)(c->next_sequence-1u);
    r->planned_us=c->next_playout-c->format.interval_us;r->decision_before_us=before;
    r->decision_after_us=c->backend.now_us(c->backend.user);r->skipped=skipped;
    r->matching_state=(uint8_t)match;r->used_before=(uint8_t)used;r->used_after=(uint8_t)c->stats.rx_used;
    r->radio_lost=c->radio_lost;r->rebuffering=c->rebuffering;
    r->clock_valid=(uint8_t)(before && r->decision_after_us>=before && before>=r->planned_us);
    if(!r->clock_valid)count(z,&z->invalid);
    for(unsigned j=0;j<AUDIO_ZERO_HISTORY_CAPACITY;j++) {
        audio_zero_evidence *e=&z->history[j];
        if(e->generation==r->generation && e->sequence==r->sequence && near(r->planned_us,stamp(e)))r->evidence=*e;
    }
    return i;
}
void audio_zero_return_locked(audio_context *c,unsigned i,uint64_t enter,uint64_t returned,int invoked)
{
    if(i>=c->zero_trace.used)return;
    audio_zero_record *r=&c->zero_trace.records[i];r->consume_enter_us=enter;r->consume_return_us=returned;
    r->callback=(uint8_t)(invoked!=0);
    if(!enter || enter<r->decision_after_us || returned<enter) {
        if(r->clock_valid)count(&c->zero_trace,&c->zero_trace.invalid);
        r->clock_valid=0;
    }
}
audio_result audio_zero_read(audio_context *c,unsigned i,audio_zero_record *out,audio_zero_scope *scope)
{
    if(!c || (!out && !scope))return AUDIO_E_ARGUMENT;
    if(c->backend.in_isr(c->backend.user))return AUDIO_E_CONTEXT;
    uintptr_t k=c->backend.lock(c->backend.user);audio_result r=AUDIO_OK;
    if(c->polling)r=AUDIO_E_CONTEXT;
    else if(c->state==AUDIO_STREAMING || c->pending || c->stats.tx_used || c->stats.rx_used ||
            c->stats.credits!=c->backend.tx_credits)r=AUDIO_E_BUSY;
    else if(out && i>=c->zero_trace.used)r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK) {
        if(out)*out=c->zero_trace.records[i];
        /* Only the small counters prefix is required by the retired reporter.
         * Do not copy the complete journal onto the shared Host stack. */
        if(scope){scope->seen=c->zero_trace.seen;scope->used=c->zero_trace.used;scope->overflow=c->zero_trace.overflow;
            scope->history_overwrites=c->zero_trace.history_overwrites;scope->invalid=c->zero_trace.invalid;
            scope->saturated=c->zero_trace.saturated;scope->tx_seen=c->zero_trace.tx_seen;
            scope->tx_used=c->zero_trace.tx_used;scope->tx_overflow=c->zero_trace.tx_overflow;}
    }
    c->backend.unlock(c->backend.user,k);return r;
}
#endif
