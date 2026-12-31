#include "ws63_audio_placement.h"
#include "ws63_service_timing.h"
#include "ws63_native_llcp.h"
#include "tcxo.h"
#include "ws63_pcm_source.h"
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
#include "ws63_native_work.h"
#endif
/* Explicit offset-only diagnostic model. Bounds are conditional and MUST NOT
 * set physical_bound_verified, calibrated time quality or AUTO proof bits. */
static const audio_radio_task_limits limits={1000000u,0,0,1};
#if defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE) && !defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
/* v1 observes only. Explicit v2 copies a successfully admitted snapshot into
 * the execution workspace; failure never publishes old data or falls back to
 * a Host radio request. Initial source origin retains its old boundary. */
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE
static __attribute__((noinline)) audio_result controller_observe(ws63_service_timing *s,
#else
static __attribute__((noinline)) void controller_observe(ws63_service_timing *s,
#endif
    uint16_t acb,uint32_t parent,unsigned kind,uint32_t generation,uint32_t ticket)
{
    ws63_service_controller_clock *p=&s->controller;
    *p=(ws63_service_controller_clock){.parent=parent,.generation=generation,.ticket=ticket,
        .trace={.reason=WS63_CC_ADMISSION}};
    p->result=ws63_native_llcp_controller_clock(acb,parent,&p->clock,&p->trace);
    ++s->controller_calls[kind];++s->controller_reason[kind][p->trace.reason];
    if(p->trace.valid) {
        uint64_t age=p->trace.now_us-p->trace.after_us,span=p->trace.after_us-p->trace.before_us;
        if(age>s->controller_max_age[kind])s->controller_max_age[kind]=age;
        if(span>s->controller_max_span[kind])s->controller_max_span[kind]=span;
    }
    if(s->controller_used[kind]<4)s->controller_sample[kind][s->controller_used[kind]++]=*p;
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE
    if(p->result==AUDIO_OK)s->clock=p->clock;
    return p->result;
#endif
}
#endif
#ifdef WS63_AUDIO_PCM_TX_CONTROLLER_FIRST
static __attribute__((noinline)) audio_result tx_clock_copy(ws63_service_timing *s,uint16_t acb,uint32_t parent)
{
    ws63_tx_clock_route *p=&s->tx_clock;
    *p=(ws63_tx_clock_route){.trace={.reason=WS63_CC_ADMISSION},.host_result=AUDIO_E_UNSUPPORTED};
    audio_result r=ws63_native_llcp_controller_clock(acb,parent,&s->clock,&p->trace);
    p->copy_result=r;++s->tx_clock_calls;
    if(p->trace.reason<WS63_CC_REASONS)++s->tx_clock_reason[p->trace.reason];
    /* Ordinary unavailable copies may use the ORIGINAL bounded Host request.
     * Admission/context/project errors must not be hidden by fallback. Never
     * retain a previous copy, refresh its reference, or retry an SDU. */
    int miss=(r==AUDIO_E_BUSY && (p->trace.reason==WS63_CC_EMPTY || p->trace.reason==WS63_CC_PAIR)) ||
        (r==AUDIO_E_STALE && (p->trace.reason==WS63_CC_REFERENCE || p->trace.reason==WS63_CC_AGE));
    p->route=(uint8_t)(r==AUDIO_OK?WS63_TX_CLOCK_COPY:miss?WS63_TX_CLOCK_HOST:WS63_TX_CLOCK_BLOCKED);
    ++s->tx_clock_routes[p->route];return r;
}
#endif
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
static __attribute__((noinline)) audio_result tx_timeout_clock(ws63_service_timing *s,
    uint16_t acb,uint32_t parent,uint64_t deadline,uint64_t *observed)
{
    ws63_tx_clock_fallback *f=&s->tx_clock_fallback;
    if(f->attempted==UINT32_MAX)f->saturated=1;else ++f->attempted;
    /* The original latch has already failed. This is a read of the original
     * Controller producer, with its own live reference, span and age gates.
     * A miss leaves the original task timeout and does not issue any latch. */
    if(ws63_native_llcp_controller_clock(acb,parent,&s->clock,&f->query)!=AUDIO_OK)
        return AUDIO_E_TIMEOUT;
    uint64_t now=uapi_tcxo_get_us();
    if(now<*observed || now<f->query.now_us)return AUDIO_E_DATA;
    *observed=now;
    if(now>=deadline)return AUDIO_E_TIMEOUT;
    if(f->usable!=UINT32_MAX)++f->usable;
    return AUDIO_OK;
}
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG
static __attribute__((noinline)) void source_clock_observe(ws63_service_timing *s,uint32_t parent,uint32_t stream,
    uint32_t ticket,uint64_t generated,const audio_iob_sdu_receipt *receipt,uint64_t observed,uint32_t group_ticks)
{
    ws63_source_clock_trace *t=&s->source_clock;
    if(t->attempts==UINT32_MAX){t->saturated=1;return;}++t->attempts;
    /* The timing owner is serialized. Compare commits only on success, so
     * a failed observation preserves the last complete record in place. */
    ws63_source_clock_point *p=&t->record[2];
    audio_iob_collect_point current={s->choice.counter,s->choice.group.earliest_us,s->choice.group.latest_us,s->choice.group_start};
    audio_result r=(!t->active || t->parent!=parent || t->stream!=stream || t->group_ticks!=group_ticks)?AUDIO_E_STALE:
        audio_iob_collect_compare(&t->origin,&current,t->group_ticks,&p->deviation);
    if(r!=AUDIO_OK){++t->failed;t->bad_ticket=ticket;t->bad_result=r;return;}
    p->point=current;p->clock=s->clock;p->generated_us=generated;
    p->receipt_before_us=receipt->before_us;p->receipt_after_us=receipt->after_us;
    p->observed_us=observed;p->ticket=ticket;
    if(!t->compared || p->deviation.lower_us<t->record[0].deviation.lower_us)t->record[0]=*p;
    if(!t->compared || p->deviation.upper_us>t->record[1].deviation.upper_us)t->record[1]=*p;
    ++t->compared;
}
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_BUDGET
/* Declared experiment inputs, NOT measured worst-case guarantees. Evaluate
 * against actual accepted collection/RX windows instead of prescribing a new
 * fixed phase. No AIRTIME/SERVICE/clock proof or advertised mode is added. */
static __attribute__((noinline)) audio_result plan_source_phase(ws63_service_timing *s,const audio_iob_wire *w,unsigned first,uint64_t group_origin,
    uint32_t generation,uint64_t now)
{
    ++s->source_phase_checks;
    audio_result r=audio_iob_collect_next_receive_origin(w,first,group_origin,&s->clock,generation,now,&limits,&s->choice,&s->source_rx);
    if(r==AUDIO_OK) {
        audio_iob_source_phase_request request={.opening_latest_us=s->choice.after_us,
            .cutoff_us=s->choice.through_us,.rx_earliest_us=s->source_rx.earliest_us,
            .period_us=first?w->first_period_us:w->second_period_us,.minimum_phase_us=250,
            .preferred_phase_us=2000,.quantum_us=125,.source_work_us=WS63_PCM_SOURCE_JOB_US,.handoff_us=500};
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
        request.minimum_phase_us=AUDIO_WS63_PERIODIC_SOURCE_MIN_PHASE_US;
        request.preferred_phase_us=AUDIO_WS63_PERIODIC_SOURCE_PHASE_US;
        request.quantum_us=AUDIO_WS63_PERIODIC_QUANTUM_US;
        request.handoff_us=AUDIO_WS63_PERIODIC_HANDOFF_US;
        request.objective=AUDIO_WS63_SOURCE_PHASE_OBJECTIVE;
#ifdef WS63_AUDIO_PCM_SOURCE_SLACK
        /* The preceding protocol delivery may dispatch until its original
         * local deadline. Earliest-source selection must not occupy it. */
        if(s->source_rx.earliest_us<=request.period_us ||
           s->source_rx.latest_us>UINT64_MAX-AUDIO_WS63_PERIODIC_RESPONSE_US) {++s->source_phase_failures;return AUDIO_E_STALE;}
        request.blocked_begin_us=s->source_rx.earliest_us-request.period_us;
        request.blocked_end_us=s->source_rx.latest_us-request.period_us+AUDIO_WS63_PERIODIC_RESPONSE_US;
#endif
#endif
        r=audio_iob_source_phase_measure(&request,&s->source_trial);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        /* The original complete Host/RX exclusion must fit first. Reserve
         * only the scratch preparation earlier. A live Host claim gates
         * submission until urgent RX, sink and control work have cleared. */
        if(r==AUDIO_OK) {
            request.blocked_end_us-=AUDIO_WS63_PERIODIC_RESPONSE_US;
            request.blocked_end_us+=request.handoff_us;
            r=audio_iob_source_phase_measure(&request,&s->source_trial);
        }
#endif
    }
    if(r!=AUDIO_OK)++s->source_phase_failures;
    return r;
}
#endif
static unsigned rejection_code(audio_result result)
{
    switch(result) {
    case AUDIO_E_BUSY:return WS63_REJECT_BUSY;case AUDIO_E_NO_CREDIT:return WS63_REJECT_CREDIT;
    case AUDIO_E_QUEUE_FULL:return WS63_REJECT_QUEUE;case AUDIO_E_STATE:return WS63_REJECT_STATE;
    case AUDIO_E_TIMEOUT:return WS63_REJECT_EXPIRED;case AUDIO_E_STALE:return WS63_REJECT_STALE;
    case AUDIO_E_SECURITY:return WS63_REJECT_SECURITY;case AUDIO_E_CONTEXT:return WS63_REJECT_CONTEXT;
    case AUDIO_E_ARGUMENT:return WS63_REJECT_ARGUMENT;case AUDIO_E_UNSUPPORTED:return WS63_REJECT_UNSUPPORTED;
    case AUDIO_E_DATA:return WS63_REJECT_DATA;case AUDIO_E_RESOURCE:return WS63_REJECT_RESOURCE;
    case AUDIO_E_CLOCK_SAMPLE:return WS63_REJECT_CLOCK_SAMPLE;
    default:return WS63_REJECT_OTHER;
    }
}
static void selection_count(ws63_service_timing *s,uint32_t *value)
{
    if(*value==UINT32_MAX)s->selection_saturated=1;else ++*value;
}
#ifdef WS63_AUDIO_PCM_RX_CLOCK_TRACE
static void rx_clock_count(ws63_rx_clock_trace *t,uint32_t *n)
{ if(*n==UINT32_MAX)t->saturated=1;else ++*n; }
static WS63_CLOCK_CAPTURE_ENTRY audio_result project_rx_owned(ws63_service_timing *s,uint16_t acb,uint32_t generation,
    audio_radio_instant target,const ws63_rx_clock_identity *identity)
#else
audio_result ws63_service_timing_project(ws63_service_timing *s,uint16_t acb,uint32_t generation,audio_radio_instant target)
#endif
{
    if(!s)return AUDIO_E_ARGUMENT;
    if(s->busy)return AUDIO_E_CONTEXT;
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
    if(!identity)return AUDIO_E_ARGUMENT;
#endif
    s->busy=1;
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE
    audio_result r=controller_observe(s,acb,generation,1,s->source_generation,0);
    if(r==AUDIO_OK)r=audio_radio_task_project(&s->clock,generation,s->controller.trace.now_us,target,&limits,&s->projected);
#else
#if defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE) && !defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
    controller_observe(s,acb,generation,1,s->source_generation,0);
#endif
#ifdef WS63_AUDIO_PCM_RX_CLOCK_TRACE
    ws63_rx_clock_trace *t=&s->rx_clock;
    if(identity) {
        t->current=(ws63_rx_clock_failure){.identity=*identity,.target=target,.parent=generation,
            .stage=WS63_RX_CLOCK_TASK};
        rx_clock_count(t,&t->attempts);
    }
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
    t->current.provider=(ws63_controller_clock_trace){.reason=WS63_CC_ADMISSION};
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
    audio_result r=ws63_native_llcp_rx_controller_clock(acb,generation,&s->clock,&t->current.provider);
#else
    audio_result r=ws63_native_llcp_controller_clock(acb,generation,&s->clock,&t->current.provider);
#endif
    if(t->current.provider.reason<WS63_CC_REASONS)rx_clock_count(t,&t->provider_reason[t->current.provider.reason]);
    if(t->current.provider.valid) {
        uint64_t age=t->current.provider.now_us-t->current.provider.after_us;
        uint64_t span=t->current.provider.after_us-t->current.provider.before_us;
        if(age>t->provider_max_age)t->provider_max_age=age;
        if(span>t->provider_max_span)t->provider_max_span=span;
    }
#elif defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
    audio_result r=identity?ws63_native_llcp_task_clock_rx_budgeted(acb,generation,&s->clock,&t->current.capture):
#else
    audio_result r=identity?ws63_native_llcp_task_clock_observed(acb,generation,&s->clock,&t->current.capture):
#endif
#ifndef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
        ws63_native_llcp_task_clock(acb,generation,&s->clock);
#endif
    if(identity) {
        t->current.task_result=r;
        if(r==AUDIO_OK) {
            t->current.sample=s->clock;t->current.sample_valid=1;
            t->current.stage=WS63_RX_CLOCK_PROJECT;
        }
    }
#else
    audio_result r=ws63_native_llcp_task_clock(acb,generation,&s->clock);
#endif
    if(r==AUDIO_OK)r=audio_radio_task_project(&s->clock,generation,
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
        t->current.provider.now_us,
#else
        s->clock.after_us,
#endif
        target,&limits,&s->projected);
#endif
#ifdef WS63_AUDIO_PCM_RX_CLOCK_TRACE
    if(identity) {
        t->current.result=r;
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
        const ws63_controller_clock_trace *copy=&t->current.provider;
        if(copy->retained_after_span) {
            ws63_rx_retention_trace *v=&s->rx_retention;
#define RETAIN_COUNT(n) do {if((n)==UINT32_MAX)v->saturated=1;else ++(n);}while(0)
            RETAIN_COUNT(v->considered);
            if(copy->reason<WS63_CC_REASONS)RETAIN_COUNT(v->reasons[copy->reason]);
            else v->saturated=1;
            if(t->current.task_result==AUDIO_OK) {
                RETAIN_COUNT(v->usable);
                if(r!=AUDIO_OK)RETAIN_COUNT(v->projection_failed);
                if(v->used<2u) {
                    ws63_rx_retained_point *point=&v->points[v->used++];
                    *point=(ws63_rx_retained_point){.clock=*copy,.counter=identity->counter,
                        .reference_observed_us=t->current.sample.reference.observed_us,
                        .stream=identity->stream,.reference_generation=t->current.sample.reference.generation,
                        .projection_result=r};
                }
            }
#undef RETAIN_COUNT
        }
#endif
#ifdef WS63_AUDIO_PCM_RX_CLOCK_BUDGET
        const ws63_clock_continuation *c=&t->current.capture.continuation;
        if(c->valid) {
            rx_clock_count(t,&t->continued);
            if(c->stop<6u)rx_clock_count(t,&t->stops[c->stop]);
            if(c->stop==WS63_CLOCK_CONTINUE_COMPLETE || c->stop==WS63_CLOCK_CONTINUE_READOUT_BUSY)
                rx_clock_count(t,&t->completed);
            if(t->current.task_result==AUDIO_OK) {
                rx_clock_count(t,&t->usable);
                if(t->rescue_used<2u)t->rescued[t->rescue_used++]=t->current;
            }
        }
#endif
        if(r==AUDIO_OK)rx_clock_count(t,&t->succeeded);
        else {
            unsigned stage=(unsigned)t->current.stage-1u;
            rx_clock_count(t,&t->failed[stage]);rx_clock_count(t,&t->cause[stage][rejection_code(r)]);
#ifndef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
            unsigned phase=t->current.capture.phase;
            if(phase<6u)rx_clock_count(t,&t->phase[phase]);
#endif
            if(t->used<WS63_RX_CLOCK_SAMPLES)t->records[t->used++]=t->current;
            else rx_clock_count(t,&t->overflow);
        }
    }
#endif
    if(r==AUDIO_OK)++s->rx_mapped;else ++s->clock_errors;
    s->busy=0;return r;
}
#ifdef WS63_AUDIO_PCM_RX_CLOCK_TRACE
audio_result ws63_service_timing_project(ws63_service_timing *s,uint16_t acb,uint32_t generation,audio_radio_instant target)
{
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
    /* Retained ordinary entry: explicit callers still get the Host clock.
     * The RX-only owner above has no Host call/fallback edge at all. */
    if(!s)return AUDIO_E_ARGUMENT;
    if(s->busy)return AUDIO_E_CONTEXT;
    s->busy=1;audio_result r=ws63_native_llcp_task_clock(acb,generation,&s->clock);
    if(r==AUDIO_OK)r=audio_radio_task_project(&s->clock,generation,s->clock.after_us,target,&limits,&s->projected);
    if(r==AUDIO_OK)++s->rx_mapped;else ++s->clock_errors;
    s->busy=0;return r;
#else
    return project_rx_owned(s,acb,generation,target,NULL);
#endif
}
audio_result ws63_service_timing_project_rx(ws63_service_timing *s,uint16_t acb,uint32_t generation,
    audio_radio_instant target,const ws63_rx_clock_identity *identity)
{
    if(!identity)return AUDIO_E_ARGUMENT;
    return project_rx_owned(s,acb,generation,target,identity);
}
#endif
/* Keep the bounded body window off the legacy submit's shared Host frame.
 * The bridge publisher copies into the SAME native-owned transport, not an
 * application callback. receipt is frozen before any clock transaction. */
static __attribute__((noinline)) WS63_SUBMIT_TEXT audio_result publish_periodic(ws63_service_timing *s,const audio_iob_sdu_receipt *receipt)
{
    const ws63_native_tx_pair_window window={.target={s->choice.counter,s->choice.after_us,s->choice.through_us,1},
        .received_before_us=receipt->before_us,.received_after_us=receipt->after_us};
    return s->borrowed_publish(s->borrowed_publish_user,&window);
}
#ifdef WS63_AUDIO_PCM_TX_RESERVE
static void turn_finish(ws63_service_timing *s,audio_result result)
{
    if(s->turn.used && s->turn.edge && s->turn.edge<=2 && !s->turn.overflow) {
        ws63_turn_stream *w=&s->turn.rows[s->turn.used-1u];
        ws63_turn_edge *e=&w->edge[s->turn.edge-1u];
        if(w->stream!=s->turn.stream)s->turn.overflow=1;
        else {
            ws63_turn_count(e,result==AUDIO_OK?&e->published:
                result==AUDIO_E_TIMEOUT?&e->expired:&e->other);
#ifdef WS63_TURN_OLD_AXIS
            if(s->turn.old)ws63_turn_count(e,result==AUDIO_OK?&w->published:
                result==AUDIO_E_TIMEOUT?&w->expired:&w->other);
#ifdef WS63_TURN_RX_GAP
            else if(s->turn.edge==2 && w->gap_ticket && s->turn.ticket==w->gap_ticket) {
                ws63_turn_count(e,result==AUDIO_OK?&w->gap_published:
                    result==AUDIO_E_TIMEOUT?&w->gap_expired:&w->gap_other);
                if(w->rejoin_candidate)ws63_turn_count(e,result==AUDIO_OK?&w->rejoin_published:
                    result==AUDIO_E_TIMEOUT?&w->rejoin_expired:&w->rejoin_other);
                w->gap_ticket=0;w->rejoin_candidate=0;
            }
#endif
#endif
        }
    } else s->turn.overflow=1;
    s->turn.edge=0;s->turn.old=0;
}
#endif
WS63_SUBMIT_SPEED WS63_SUBMIT_TEXT audio_result ws63_service_timing_submit(ws63_service_timing *s,uint16_t acb,uint16_t handle,
    uint32_t generation,const audio_iob_wire *w,unsigned first,uint64_t group_origin,uint32_t stream,uint32_t ticket,
    const uint8_t *data,uint16_t n,uint64_t generated,uint64_t deadline)
{
    if(!s || !w)return AUDIO_E_ARGUMENT;
    if(s->busy)return AUDIO_E_CONTEXT;
    if((s->borrowed_publish!=NULL)!=(s->borrowed_publish_user!=NULL) ||
       (s->borrowed_publish!=NULL)!=(s->borrowed_receipt!=NULL))return AUDIO_E_CONTEXT;
    /* The complete, borrowed SDU is claimed at this adapter boundary BEFORE
     * clock acquisition. Public-pool acceptance and source generation are
     * different boundaries. No retry currently occurs after backend refusal. */
    audio_iob_sdu_receipt receipt;
    if(s->borrowed_receipt)receipt=*s->borrowed_receipt;
    else {receipt.before_us=uapi_tcxo_get_us();receipt.after_us=uapi_tcxo_get_us();}
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
    int measure=ws63_service_tx_cost_wanted(s);
#endif
    s->busy=1;++s->tx_attempts;
#ifdef WS63_AUDIO_PCM_TX_CONTROLLER_FIRST
    s->tx_clock=(ws63_tx_clock_route){0}; /* group failure cannot borrow an old route */
#endif
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
    audio_result irq_started=AUDIO_E_UNSUPPORTED;
    ws63_service_body_probe *probe=s->borrowed_probe;
    if(probe && probe->owns_cost) {
        irq_started=AUDIO_OK;
        probe->owns_cost=0; /* this call now closes the existing cost session */
    } else {
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
        if(s->borrowed_receipt)
            irq_started=ws63_native_work_source_tx_timing(generation,stream,ticket,measure);
#endif
        if(measure && irq_started!=AUDIO_OK)irq_started=ws63_irq_cost_begin(generation,stream,ticket);
    }
#endif
    unsigned stage=WS63_REJECT_GROUP,flags=0;
    unsigned assigned=0;
    ws63_native_tx_group_reference current={0};
    audio_result r=(!receipt.before_us || receipt.after_us<receipt.before_us)?AUDIO_E_ARGUMENT:
        ws63_native_tx_current_group(handle,generation,&current);
    if(r==AUDIO_OK)flags|=1u;
    if(r==AUDIO_OK && current.group_ticks!=w->group_interval)r=AUDIO_E_STALE;
    if(r==AUDIO_OK) {
        stage=WS63_REJECT_CLOCK;
#ifdef WS63_AUDIO_PCM_TX_CONTROLLER_FIRST
        r=tx_clock_copy(s,acb,generation);
        if(s->tx_clock.route==WS63_TX_CLOCK_HOST) {
            r=ws63_native_llcp_task_clock(acb,generation,&s->clock);
            s->tx_clock.host_result=r;if(r!=AUDIO_OK)++s->tx_clock_host_failed;
        }
#else
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE
#ifdef WS63_AUDIO_PCM_CLOCK_CAPTURE
        s->clock_capture=(ws63_task_clock_capture){0}; /* no Host transaction */
#endif
        r=controller_observe(s,acb,generation,0,stream,ticket);
#else
#if defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE) && !defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
        controller_observe(s,acb,generation,0,stream,ticket);
#endif
#ifdef WS63_AUDIO_PCM_CLOCK_CAPTURE
        s->clock_capture=(ws63_task_clock_capture){0};
#ifdef WS63_AUDIO_PCM_CLOCK_DEADLINE
        ++s->clock_calls;
        r=ws63_native_llcp_task_clock_budgeted(acb,generation,&s->clock,&s->clock_capture);
        const ws63_clock_continuation *c=&s->clock_capture.continuation;
        if(c->valid) {
            ++s->clock_continued;
            if(c->stop==WS63_CLOCK_CONTINUE_COMPLETE)++s->clock_completed;
            else if(c->stop==WS63_CLOCK_CONTINUE_READOUT_BUSY) {++s->clock_completed;++s->clock_readout_busy;}
            else if(c->stop==WS63_CLOCK_CONTINUE_TIME)++s->clock_time;
            else if(c->stop==WS63_CLOCK_CONTINUE_INVALID)++s->clock_invalid;
            else if(c->stop==WS63_CLOCK_CONTINUE_LIMIT)++s->clock_limit;
            if(r==AUDIO_OK) {
                ++s->clock_usable;
                if(s->clock_rescue_used<4) {
                    ws63_service_clock_rescue *p=&s->clock_rescue[s->clock_rescue_used++];
                    p->capture=s->clock_capture;p->ticket=ticket;p->stream_generation=stream;
                }
            }
        }
#else
        r=ws63_native_llcp_task_clock_observed(acb,generation,&s->clock,&s->clock_capture);
#endif
#else
        r=ws63_native_llcp_task_clock(acb,generation,&s->clock);
#endif
#endif
#endif
#ifndef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
        if(r!=AUDIO_OK)++s->clock_errors;else flags|=2u;
#endif
    }
    uint64_t observed=uapi_tcxo_get_us(),selected=0;
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
    int clock_recovered=0;
    if(stage==WS63_REJECT_CLOCK && r==AUDIO_E_TIMEOUT && first==0 && s->borrowed_publish &&
       generated && observed>=generated && observed>=receipt.after_us && observed<deadline) {
        r=tx_timeout_clock(s,acb,generation,deadline,&observed);
        clock_recovered=r==AUDIO_OK;
    }
    if(stage==WS63_REJECT_CLOCK) {
        if(r!=AUDIO_OK)++s->clock_errors;else flags|=2u;
    }
#endif
    if(r==AUDIO_OK) {
        stage=WS63_REJECT_SELECT;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
        if(s->cutover)r=audio_iob_collect_assign_received_cutover(s->cutover,first,&s->clock,generation,observed,&limits,current.counter,1000u,&receipt,&s->choice);
        else
#endif
        r=audio_iob_collect_assign_received_origin(w,first,group_origin,&s->clock,generation,observed,&limits,current.counter,1000u,&receipt,&s->choice);
        if(r==AUDIO_OK) {
            assigned=1;++s->receipt_assigned;
#ifdef WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG
#if !defined(WS63_AUDIO_PCM_SOURCE_TRACE_DEFER) && !defined(WS63_AUDIO_PCM_TX_RESERVE)
            source_clock_observe(s,generation,stream,ticket,generated,&receipt,observed,w->group_interval);
#endif
#endif
            if(receipt.after_us>s->choice.through_us){++s->receipt_entry_late;r=AUDIO_E_TIMEOUT;}
            else if(observed>s->choice.through_us){++s->receipt_clock_late;r=AUDIO_E_TIMEOUT;}
        }
        /* Keep the immutable target and original result. This single task
         * clock read distinguishes selection/Host waiting from the interval
         * inside native submission; it does not retry or move a window. */
        selected=uapi_tcxo_get_us();
        if(r==AUDIO_OK) {
            /* Selection/observation may be preempted. Do not authorize the
             * publisher with its PRE-selection clock when this already-read
             * boundary proves the immutable window has closed. Native still
             * revalidates resources/time and owns any later-copy rollback. */
            selection_count(s,&s->selection_checked);
            if(!selected || selected<observed) {
                selection_count(s,&s->selection_invalid);r=AUDIO_E_DATA;
            } else if(selected>s->choice.through_us) {
                selection_count(s,&s->selection_late);r=AUDIO_E_TIMEOUT;
            }
        }
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        /* The early Host pass can bind a specific ticket. Use the actual
         * bracket just measured, never the scheduling projection for TX. */
        if(ticket && ticket==s->turn.ticket && (generation!=s->turn.parent ||
           stream!=s->turn.stream || (assigned && s->choice.counter!=s->turn.expected))) {
            ++s->turn.different;
            if(r==AUDIO_OK)r=AUDIO_E_STALE;
        }
#endif
        if(r==AUDIO_OK)flags|=4u;
    }
    if(r==AUDIO_OK) {
        stage=WS63_REJECT_PUBLISH;
        if(s->borrowed_publish) {
            r=publish_periodic(s,&receipt);
        } else {
            ws63_native_tx_window window={s->choice.counter,s->choice.after_us,s->choice.through_us,1};
            r=ws63_native_tx_submit_window(handle,generation,ticket,data,n,stream,generated,deadline,&window);
        }
    }
    audio_result raw_result=r;
    /* Only this stage has exhausted a LOCAL acquisition budget. The SDU has
     * not reached native submit_window, so calling it SDU expiry is false.
     * Preserve the original result; do not retry, shift a window or alter any
     * resource/credit ownership. Other TIMEOUT sources remain unchanged. */
    if(stage==WS63_REJECT_CLOCK && r==AUDIO_E_TIMEOUT && generated && observed>=generated && observed<deadline)
        r=AUDIO_E_CLOCK_SAMPLE;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
#ifdef WS63_RECENT_PUBLISH_HISTORY
    /* Read-only evidence after native submission. Keep the reservation,
     * the actually selected counter and the adapter exit distinct. */
    if(ticket) {
        ws63_recent_publish *t=&s->recent[s->tx_attempts&1u];
        t->parent=generation;t->stream=stream;t->ticket=ticket;
        t->edge=ticket==s->turn.ticket?s->turn.edge:0;
        t->intended=t->edge?s->turn.expected:0;
        t->assigned=(assigned!=0);t->target=assigned?s->choice.counter:0;
        t->through_us=assigned?s->choice.through_us:0;
        t->selected_us=selected;t->stage=(uint8_t)stage;t->result=r;
    }
#endif
#ifndef WS63_TURN_OLD_AXIS
    int matched_turn=0;
#endif
    if(ticket && ticket==s->turn.ticket) {
#ifndef WS63_TURN_OLD_AXIS
        matched_turn=1;
#endif
        turn_finish(s,r);
        if(r==AUDIO_OK)++s->turn.matched;
        else if(r==AUDIO_E_TIMEOUT)++s->turn.expired;
        else ++s->turn.stale;
        s->turn.ticket=0;
    }
#endif
    if(r==AUDIO_OK) {
        ++s->tx_accepted;
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && !defined(WS63_TURN_OLD_AXIS)
        if(matched_turn && assigned && s->choice.counter==s->turn.expected &&
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
           (!s->cutover || (s->cutover->new_origin>s->cutover->old_origin &&
            s->choice.counter+1u<s->cutover->new_origin)) &&
#endif
           s->turn.used && s->turn.parent==generation &&
           s->turn.stream==stream && stream==s->source_generation &&
           s->turn.anchor_group==group_origin && s->turn.anchor_tick==w->instant &&
           s->choice.counter>=s->turn.first_pdu && s->choice.counter>=s->turn.anchor_pdu &&
           s->choice.after_us && s->choice.through_us>s->choice.after_us) {
            s->turn.anchor_pdu=s->choice.counter;
            s->turn.after_us=s->choice.after_us;
            s->turn.through_us=s->choice.through_us;
            s->turn.first_rx_us=s->choice.group.latest_us>UINT64_MAX-w->anchor_delay_us?
                0:s->choice.group.latest_us+w->anchor_delay_us;
        }
#endif
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
        if(clock_recovered) {
            ws63_tx_clock_fallback *f=&s->tx_clock_fallback;
            if(!f->published) {
                f->first_stream=stream;f->first_ticket=ticket;f->first_counter=s->choice.counter;
            }
            if(f->published!=UINT32_MAX)++f->published;
        }
#endif
        if(s->tx_used<4) {
            ws63_service_timing_sample *p=&s->tx[s->tx_used++];
            p->clock=s->clock;p->choice=s->choice;p->receipt=receipt;p->observed_us=observed;p->ticket=ticket;p->stream_generation=stream;
            p->current_counter=current.counter;
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
            p->fallback_query_us=clock_recovered?s->tx_clock_fallback.query.now_us:0;
#endif
#ifdef WS63_AUDIO_PCM_TX_CONTROLLER_FIRST
            p->tx_clock=s->tx_clock;
#endif
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
            p->selected_us=selected;p->finished_us=uapi_tcxo_get_us();
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
            p->irq_cost=(ws63_irq_cost){0};p->irq_result=irq_started;
            p->body_prepared_us=probe?probe->prepared_us:0;
            if(irq_started==AUDIO_OK) {
                p->irq_result=ws63_irq_cost_end(generation,stream,ticket,&p->irq_cost,&p->finished_us);
                irq_started=AUDIO_E_STATE;
            }
#endif
            p->native=(ws63_native_tx_attempt){0};
            p->native_read=ws63_native_tx_attempt_read(handle,generation,stream,ticket,&p->native);
#endif
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE
            p->controller=s->controller.trace;p->controller_result=s->controller.result;
#endif
        }
    } else {
        ++s->tx_rejected;++s->reject_stage[stage];++s->reject_code[rejection_code(r)];
        if(s->rejection_used<4) {
            ws63_service_timing_rejection *p=&s->rejection[s->rejection_used++];
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
            p->fallback_query_us=clock_recovered?s->tx_clock_fallback.query.now_us:0;
#endif
#ifdef WS63_AUDIO_PCM_TX_CONTROLLER_FIRST
            p->tx_clock=s->tx_clock;
#endif
            p->source_generation=stream;p->ticket=ticket;p->generated_us=generated;p->deadline_us=deadline;
            p->receipt=receipt;p->receipt_assigned=(uint8_t)assigned;
            p->observed_us=observed;p->selected_us=selected;p->finished_us=uapi_tcxo_get_us();p->result=r;p->raw_result=raw_result;
            p->stage=(uint8_t)stage;p->flags=(uint8_t)flags;
#ifdef WS63_AUDIO_PCM_TX_REJECT_COST
            p->irq_cost=(ws63_irq_cost){0};p->irq_result=irq_started;
            p->body_prepared_us=probe?probe->prepared_us:0;
            if(irq_started==AUDIO_OK) {
                p->irq_result=ws63_irq_cost_end(generation,stream,ticket,&p->irq_cost,&p->finished_us);
                irq_started=AUDIO_E_STATE;
            }
#endif
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
            /* Query the synchronous owning-task attempt BEFORE another submit.
             * The finished boundary above excludes this diagnostic query. No
             * native loan, pool/credit change or business-result replacement. */
            p->native=(ws63_native_tx_attempt){0};p->native_read=AUDIO_E_STATE;
            if(stage==WS63_REJECT_PUBLISH)p->native_read=ws63_native_tx_attempt_read(handle,generation,stream,ticket,&p->native);
#endif
#if defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE) && !defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
            p->controller=stage>=WS63_REJECT_CLOCK?s->controller:(ws63_service_controller_clock){0};
#endif
#ifdef WS63_AUDIO_PCM_CLOCK_CAPTURE
            p->clock_capture=stage==WS63_REJECT_CLOCK?s->clock_capture:(ws63_task_clock_capture){0};
#endif
            if(flags&1u){p->current=current.counter;p->group_ticks=current.group_ticks;}
            if(flags&2u)p->clock=s->clock;
            if(assigned){p->target=s->choice.counter;p->after_us=s->choice.after_us;p->through_us=s->choice.through_us;}
        }
    }
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
    s->zero_last.generation=stream;s->zero_last.ticket=ticket;
    s->zero_last.flags=flags;s->zero_last.stage=stage;s->zero_last.counter=(flags&4u)?s->choice.counter:0;
#endif
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
    if(irq_started==AUDIO_OK)(void)ws63_irq_cost_end(generation,stream,ticket,NULL,NULL);
#endif
#if defined(WS63_AUDIO_PCM_SOURCE_TRACE_DEFER) || \
    (defined(WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG) && defined(WS63_AUDIO_PCM_TX_RESERVE))
    /* Same frozen receipt/clock/choice, same once-per-assigned observation.
     * The single owning task still holds busy; the internal publisher neither
     * edits this timing state nor calls application code. Keep this diagnostic
     * arithmetic after native acceptance/refusal and its timestamp records.
     * No deadline, target, credit, guard or publication result is changed. */
    if(assigned)source_clock_observe(s,generation,stream,ticket,generated,&receipt,observed,w->group_interval);
#endif
    s->busy=0;return r;
}
audio_result ws63_service_timing_submit_cutover(ws63_service_timing *s,uint16_t acb,uint16_t handle,
    uint32_t generation,const audio_iob_collect_cutover *t,unsigned first,uint32_t stream,uint32_t ticket,
    const uint8_t *data,uint16_t n,uint64_t generated,uint64_t deadline)
{
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    if(!s || !t || !t->before || !t->after)return AUDIO_E_ARGUMENT;
    if(s->busy || s->cutover)return AUDIO_E_CONTEXT;
    s->cutover=t;
    audio_result r=ws63_service_timing_submit(s,acb,handle,generation,t->before,first,t->old_origin,
        stream,ticket,data,n,generated,deadline);
    s->cutover=NULL;return r;
#else
    (void)s;(void)acb;(void)handle;(void)generation;(void)t;(void)first;(void)stream;(void)ticket;
    (void)data;(void)n;(void)generated;(void)deadline;return AUDIO_E_UNSUPPORTED;
#endif
}
#ifdef WS63_AUDIO_PCM_TX_RESERVE
/* Relative to the last START, never the ticket or the parent's event clock.
 * The single-wire admission below proves exactly one new PDU per source
 * ordinal. early work is optional: only consider a new claim when another
 * Host handoff would consume the declared work + clock guard. */
int ws63_service_timing_turn(ws63_service_timing *s,uint32_t parent,uint32_t stream,
    uint64_t origin,uint32_t ordinal,uint64_t now)
{
    if(s)s->turn.decision=TURN_OWNER;
    if(!s || s->busy || !parent || parent!=s->turn.parent || !stream || stream!=s->turn.stream ||
       stream!=s->source_generation || !origin || origin!=s->turn.prepare_us || s->turn.ticket ||
       !s->turn.period_us || now<origin || s->turn.first_pdu>=(UINT64_C(1)<<39)-ordinal)return 0;
    uint64_t offset=(uint64_t)ordinal*s->turn.period_us;
    if(offset>now)return 0;
    uint64_t at=now-offset;
    if(at<origin || at-origin>=s->turn.period_us || at<=s->turn.after_us) {
        s->turn.decision=at<origin || at<=s->turn.after_us?TURN_EARLY:TURN_EXPIRED;
        return 0;
    }
    ++s->turn.considered;
    /* Same 3750 us guard, evaluated on the original collection axis.
     * The real collection, copy and publication gates are independent. */
    _Static_assert((unsigned)WS63_PCM_SOURCE_JOB_US==(unsigned)AUDIO_WS63_PERIODIC_SOURCE_WORK_US,
        "TX latest-start budget changed");
    uint64_t start=audio_ws63_tx_start(s->turn.through_us);
    if(at>s->turn.through_us || (start>at && start-at>AUDIO_WS63_PERIODIC_HANDOFF_US)) {
        s->turn.decision=at>s->turn.through_us?TURN_EXPIRED:TURN_EARLY;
        return 0;
    }
    s->turn.ordinal=ordinal;
    s->turn.expected=s->turn.first_pdu+ordinal;
    return 1;
}
/* Pre-load an already prepared scratch SDU as soon as its collection window
 * (open_after, close_through] is open on the current committed radio anchor.
 * Caller still enforces all RX FIFO, held-RX, playout and credit fences, and
 * native submit still re-measures the live Controller clock and window. */
int ws63_service_timing_turn_preload(ws63_service_timing *s,uint32_t parent,uint32_t stream,
    uint64_t origin,uint32_t ordinal,uint64_t now)
{
    if(s)s->turn.decision=TURN_OWNER;
    if(!s || s->busy || !parent || parent!=s->turn.parent || !stream || stream!=s->turn.stream ||
       stream!=s->source_generation || !origin || origin!=s->turn.prepare_us || s->turn.ticket ||
       !s->turn.period_us || now<origin || s->turn.first_pdu>=(UINT64_C(1)<<39)-ordinal)return 0;
    uint64_t offset=(uint64_t)ordinal*s->turn.period_us;
    if(offset>now)return 0;
    uint64_t slot_at=now-offset;
    if(slot_at<origin || slot_at-origin>=s->turn.period_us) {
        s->turn.decision=slot_at<origin?TURN_EARLY:TURN_EXPIRED;
        return 0;
    }
    uint64_t target=s->turn.first_pdu+ordinal;
    uint64_t base_pdu=s->turn.anchor_pdu>=s->turn.first_pdu?s->turn.anchor_pdu:s->turn.first_pdu;
    if(target<base_pdu)return 0;
    uint64_t delta=target-base_pdu;
    if(delta>UINT32_MAX)return 0;
    uint64_t shift_us=delta*s->turn.period_us;
    if(!s->turn.after_us || s->turn.through_us<=s->turn.after_us ||
       s->turn.after_us>UINT64_MAX-shift_us || s->turn.through_us>UINT64_MAX-shift_us)return 0;
    uint64_t open_after=s->turn.after_us+shift_us,close_through=s->turn.through_us+shift_us;
    if(now<=open_after) {
        s->turn.decision=TURN_EARLY;
        return 0;
    }
    ++s->turn.considered;
    if(now>close_through) {
        s->turn.decision=TURN_EXPIRED;
        return 0;
    }
    s->turn.ordinal=ordinal;
    s->turn.expected=target;
    return 1;
}
static int turn_window_for_ordinal(const ws63_service_timing *s,uint32_t parent,uint32_t stream,
    uint64_t origin,uint32_t ordinal,uint64_t *open_after,uint64_t *close_through)
{
    if(!s || s->busy || !s->turn.used || !parent || parent!=s->turn.parent ||
       !stream || stream!=s->turn.stream || stream!=s->source_generation ||
       !origin || origin!=s->turn.prepare_us || !s->turn.period_us ||
       !s->turn.after_us || s->turn.through_us<=s->turn.after_us ||
       s->turn.first_pdu>=(UINT64_C(1)<<39)-ordinal)return 0;
    uint64_t target=s->turn.first_pdu+ordinal;
    if(target<s->turn.anchor_group)return 0;
    uint64_t base_pdu=s->turn.anchor_pdu>=s->turn.first_pdu?s->turn.anchor_pdu:s->turn.first_pdu;
    if(target>=base_pdu) {
        uint64_t delta=target-base_pdu;
        if(delta>UINT32_MAX)return 0;
        uint64_t shift_us=delta*s->turn.period_us;
        if(s->turn.after_us>UINT64_MAX-shift_us || s->turn.through_us>UINT64_MAX-shift_us)return 0;
        *open_after=s->turn.after_us+shift_us;
        *close_through=s->turn.through_us+shift_us;
        return 1;
    }
    uint64_t back=base_pdu-target;
    if(back>UINT32_MAX)return 0;
    uint64_t shift_us=back*s->turn.period_us;
    if(s->turn.after_us<=shift_us || s->turn.through_us<=shift_us)return 0;
    *open_after=s->turn.after_us-shift_us;
    *close_through=s->turn.through_us-shift_us;
    return 1;
}
static int shift_bound_us(uint64_t base,int32_t shift_us,uint64_t *out)
{
    if(shift_us<0) {
        uint64_t back=(uint64_t)(-(int64_t)shift_us);
        if(base<=back)return 0;
        *out=base-back;
        return 1;
    }
    uint64_t fwd=(uint64_t)shift_us;
    if(base>UINT64_MAX-fwd)return 0;
    *out=base+fwd;
    return 1;
}
int ws63_service_timing_window_open_shifted(const ws63_service_timing *s,uint32_t parent,
    uint32_t stream,uint64_t origin,uint32_t ordinal,int32_t open_shift_us,
    int32_t close_shift_us,uint64_t now)
{
    uint64_t open_after=0,close_through=0;
    if(!now || !turn_window_for_ordinal(s,parent,stream,origin,ordinal,&open_after,&close_through))
        return 0;
    if(!shift_bound_us(open_after,open_shift_us,&open_after) ||
       !shift_bound_us(close_through,close_shift_us,&close_through) ||
       open_after>=close_through)return -1;
    const uint32_t guard_us=AUDIO_WS63_PERIODIC_QUANTUM_US/2u;
    if(now<=open_after || now-open_after<=guard_us)return -1;
    return now<=close_through?1:0;
}
int ws63_service_timing_window_open(const ws63_service_timing *s,uint32_t parent,uint32_t stream,
    uint64_t origin,uint32_t ordinal,uint64_t now)
{
    return ws63_service_timing_window_open_shifted(s,parent,stream,origin,ordinal,0,0,now);
}
uint64_t ws63_service_timing_claim_due_shifted(const ws63_service_timing *s,uint32_t parent,
    uint32_t stream,uint64_t origin,uint32_t ordinal,int32_t open_shift_us,
    int32_t close_shift_us,uint64_t now)
{
    uint64_t open_after=0,close_through=0;
    if(!now || !turn_window_for_ordinal(s,parent,stream,origin,ordinal,&open_after,&close_through))
        return 0;
    if(!shift_bound_us(open_after,open_shift_us,&open_after) ||
       !shift_bound_us(close_through,close_shift_us,&close_through) ||
       open_after>=close_through)return 0;
    const uint32_t ready_us=AUDIO_WS63_PERIODIC_QUANTUM_US/2u+1u;
    if(open_after>UINT64_MAX-ready_us)return 0;
    uint64_t ready=open_after+ready_us;
    return ready<=close_through && now<ready?ready:0;
}
uint64_t ws63_service_timing_claim_due(const ws63_service_timing *s,uint32_t parent,
    uint32_t stream,uint64_t origin,uint32_t ordinal,uint64_t now)
{
    return ws63_service_timing_claim_due_shifted(s,parent,stream,origin,ordinal,0,0,now);
}
int ws63_service_timing_tx_urgent(const ws63_service_timing *s,uint32_t parent,uint32_t stream,
    uint64_t now,uint32_t margin_us)
{
    if(!s || s->busy || !s->turn.used || !parent || parent!=s->turn.parent ||
       !stream || stream!=s->turn.stream || stream!=s->source_generation ||
       !s->turn.period_us || !s->turn.prepare_us || now<s->turn.prepare_us)return 0;
    uint64_t slot=(now-s->turn.prepare_us)/s->turn.period_us;
    if(slot>UINT32_MAX)return 0;
    uint64_t open_after=0,close_through=0;
    if(!turn_window_for_ordinal(s,parent,stream,s->turn.prepare_us,(uint32_t)slot,&open_after,&close_through))
        return 0;
    return now>open_after && (now>=close_through || close_through-now<=margin_us);
}
uint64_t ws63_service_timing_wake_due(const ws63_service_timing *s,uint32_t parent,uint32_t stream,
    uint64_t origin,uint32_t ordinal,uint32_t period_us)
{
    if(!origin || !period_us || (uint64_t)ordinal>(UINT64_MAX-origin)/period_us)return 0;
    uint64_t nominal=origin+(uint64_t)ordinal*period_us;
    if(ordinal<4u)return nominal;
    uint64_t open_after=0,close_through=0;
    if(!turn_window_for_ordinal(s,parent,stream,origin,ordinal,&open_after,&close_through) ||
       open_after>UINT64_MAX-AUDIO_WS63_PERIODIC_SOURCE_MIN_PHASE_US)return nominal;
    uint64_t quiet_due=open_after+AUDIO_WS63_PERIODIC_SOURCE_MIN_PHASE_US;
    if(quiet_due<=nominal)return nominal;
    const uint32_t max_shift=AUDIO_WS63_PERIODIC_SOURCE_PHASE_US;
    uint64_t cap=nominal>UINT64_MAX-max_shift?UINT64_MAX:nominal+max_shift;
    uint64_t latest=audio_ws63_tx_start(close_through);
    if(latest<cap)cap=latest;
    return quiet_due<=cap?quiet_due:nominal;
}
audio_result ws63_service_timing_reanchor_turn(ws63_service_timing *s,uint16_t acb,
    uint32_t generation,const audio_iob_wire *w,unsigned first,uint64_t group_origin)
{
    if(!s || !w)return AUDIO_E_ARGUMENT;
    if(s->busy)return AUDIO_E_CONTEXT;
    if(!s->turn.used || !s->turn.period_us || !generation || s->turn.parent!=generation ||
       !s->turn.stream || s->turn.stream!=s->source_generation ||
       group_origin<s->turn.first_pdu || group_origin<s->turn.anchor_pdu)return AUDIO_E_BUSY;
    uint32_t period=first?w->first_period_us:w->second_period_us;
    if(!period || period!=s->turn.period_us)return AUDIO_E_UNSUPPORTED;
    s->busy=1;
    audio_radio_task_sample clock={0};
    audio_result r=ws63_native_llcp_task_clock(acb,generation,&clock);
    uint64_t now=uapi_tcxo_get_us();
    audio_iob_collect_window window={0};
    if(r==AUDIO_OK)
        r=audio_iob_collect_at_origin(w,first,group_origin,&clock,generation,now,&limits,
            group_origin,1000u,&window);
    s->busy=0;
    if(r!=AUDIO_OK)return r;
    if(window.counter!=group_origin)return AUDIO_E_DATA;
    if(s->turn.ticket && s->turn.expected>=group_origin) {
        ++s->turn.stale;
        turn_finish(s,AUDIO_E_STALE);
        s->turn.ticket=0;
    }
    s->turn.anchor_pdu=window.counter;
    s->turn.anchor_group=group_origin;
    s->turn.anchor_tick=w->instant;
    s->turn.after_us=window.after_us;
    s->turn.through_us=window.through_us;
    s->turn.first_rx_us=window.group.latest_us>UINT64_MAX-w->anchor_delay_us?
        0:window.group.latest_us+w->anchor_delay_us;
    return AUDIO_OK;
}
#endif
audio_result ws63_service_timing_origin(ws63_service_timing *s,uint16_t acb,uint16_t handle,
    uint32_t generation,const audio_iob_wire *w,unsigned first,uint64_t group_origin,uint64_t *origin,uint64_t *producer)
{
    if(!s || !w || !origin || !producer)return AUDIO_E_ARGUMENT;
    if(s->busy)return AUDIO_E_CONTEXT;
    s->busy=1;++s->origin_checks;
    ws63_native_tx_group_reference current;
    audio_result r=ws63_native_tx_current_group(handle,generation,&current);
    if(r==AUDIO_OK && current.group_ticks!=w->group_interval)r=AUDIO_E_STALE;
    if(r==AUDIO_OK) {
        r=ws63_native_llcp_task_clock(acb,generation,&s->clock);
        if(r!=AUDIO_OK)++s->clock_errors;
    }
    uint64_t now=uapi_tcxo_get_us();int found=0;
    /* Native head may already name the upcoming radio group. Select by the
     * projected absolute due time, not by assuming head+1 is always future. */
    if(r==AUDIO_OK)for(unsigned i=0;i<=2;i++) {
        r=audio_iob_collect_at_origin(w,first,group_origin,&s->clock,generation,now,&limits,current.counter+i,1000u,&s->choice);
        if(r!=AUDIO_OK)break;
#ifdef WS63_AUDIO_PCM_SOURCE_BUDGET
        r=plan_source_phase(s,w,first,group_origin,generation,now);if(r!=AUDIO_OK)break;
        uint64_t due=s->source_trial.source_due_us;
#ifdef WS63_T_PREPARE_LEAD_US
        /* Keep both positive-phase Host feasibility checks. Move only the
         * T source's absolute scratch grid. No earlier collection, and no
         * pretending that a 3500 us Host job fits before the previous r1.
         * Use subtraction on absolute times only after checking the range. */
        if(!first && w->second_period_us==10000u) {
            const uint32_t period=w->second_period_us;
            if(s->choice.after_us<=WS63_T_PREPARE_LEAD_US ||
               s->source_rx.earliest_us<=period || s->choice.through_us<=period)continue;
            due=s->choice.after_us-WS63_T_PREPARE_LEAD_US;
            uint64_t previous_rx=s->source_rx.earliest_us-period;
            if(due<=s->choice.through_us-period || due>=previous_rx ||
               previous_rx-due<WS63_T_SCRATCH_BUDGET_US)continue;
        }
#endif
#else
        if(s->choice.after_us>UINT64_MAX-2000u){r=AUDIO_E_DATA;break;}
        uint64_t due=s->choice.after_us+2000u;
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_BUDGET
        uint64_t checked_now=uapi_tcxo_get_us();
        if(checked_now<now){r=AUDIO_E_STALE;break;}
        if(due<=checked_now || due-checked_now<1000u)continue;
#else
        if(due<=now || due-now<1000u)continue;
#endif
        uint32_t period=first?w->first_period_us:w->second_period_us;
        if(due>s->choice.through_us || due-now>(uint64_t)period*3u/2u)continue;
        *origin=due;*producer=current.producer_us;found=1;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        /* audio_iob_collect_at_origin requires one SDU per group, BN=1,
         * flush=1. Bind the actual successful return, including a second
         * start query if the task lost the first edge to preemption. */
        if(s->turn.ticket){++s->turn.stale;turn_finish(s,AUDIO_E_STALE);}
        if(s->turn.used>=2)s->turn.overflow=1;
        else s->turn.rows[s->turn.used++].stream=s->source_generation;
        s->turn.ticket=0;s->turn.old=0;s->turn.parent=generation;s->turn.stream=s->source_generation;
        s->turn.first_pdu=s->choice.counter;s->turn.anchor_pdu=s->choice.counter;s->turn.period_us=period;
        s->turn.after_us=s->choice.after_us;s->turn.through_us=s->choice.through_us;
        s->turn.prepare_us=due;
        /* Single-SDU BN1 / flush 1 only. Use the same group's delivery,
         * not next-receive phase modulo the period. Never authorize RX. */
        s->turn.anchor_group=group_origin;s->turn.anchor_tick=w->instant;
        s->turn.first_rx_us=s->choice.group.latest_us>UINT64_MAX-w->anchor_delay_us?
            0:s->choice.group.latest_us+w->anchor_delay_us;
#endif
        if(!s->origin_valid) {
            s->origin.clock=s->clock;s->origin.choice=s->choice;s->origin.observed_us=now;
            s->origin.current_counter=current.counter;s->origin.ticket=0;
            s->origin.stream_generation=s->source_generation;s->origin_valid=1;
#ifdef WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG
            ws63_source_clock_trace *t=&s->source_clock;
            t->origin=(audio_iob_collect_point){s->choice.counter,s->choice.group.earliest_us,s->choice.group.latest_us,s->choice.group_start};
            t->parent=generation;t->stream=s->source_generation;t->group_ticks=w->group_interval;t->active=1;
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_BUDGET
            s->source_budget=s->source_trial;
#endif
        }
        break;
    }
    if(r==AUDIO_OK && !found)r=AUDIO_E_BUSY;
    s->busy=0;return r;
}
