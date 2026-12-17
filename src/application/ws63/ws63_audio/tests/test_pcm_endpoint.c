/* Real public core and endpoint; backend is a Host model, never RF evidence. */
#include "audio_internal.h"
#include <assert.h>
#include <stdio.h>
#include <stdarg.h>
#include <string.h>
int osal_printk(const char *,...);
static audio_result delayed_generate(const audio_pcm_format *,audio_pcm_pattern,uint32_t,uint64_t,uint8_t *,size_t);
#define audio_pcm_generate_frame delayed_generate
#define WS63_AUDIO_SERVICE_CHANNEL 1
#include "../app/audio_pcm_endpoint.c"
#undef audio_pcm_generate_frame
#undef osal_printk
#ifndef TEST_PCM_INTERVAL_US
#define TEST_PCM_INTERVAL_US 10000u
#endif
#ifndef TEST_PCM_INITIAL_CLOCK_US
#define TEST_PCM_INITIAL_CLOCK_US UINT64_C(1000000)
#endif
static audio_context core;
static uint64_t clock_us;

static uint64_t generation_delay;
static audio_result delayed_generate(const audio_pcm_format *f,audio_pcm_pattern pattern,uint32_t seed,
    uint64_t first,uint8_t *out,size_t capacity)
{
    audio_result r=audio_pcm_generate_frame(f,pattern,seed,first,out,capacity);
    if(r==AUDIO_OK)clock_us+=generation_delay;
#ifdef TEST_PCM_GENERATION_HOOK
    TEST_PCM_GENERATION_HOOK();
#endif
    return r;
}
static uint32_t deadline_gen;
static uint64_t deadline_due;
static unsigned deadline_active,deadline_stuck;
static unsigned deadline_at_calls;
static audio_result cancel_result,timer_quiet,transport_quiet,deadline_at_result;
static long task_id=15;
static uint32_t attached_parent=1;
static unsigned rearm_calls,reenter,report_count,retired_lines,reported_reject_rows;
static unsigned event_lines;
static unsigned restart_declarations;
static audio_result report_flush_result=AUDIO_OK;
static unsigned report_flush_calls;
static unsigned fault_source_lines;
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
static unsigned fault_callback_scopes,fault_callback_samples;
#endif
static audio_result fault_source_parent_ready;
#ifndef WS63_AUDIO_PCM_BASELINE_JOURNAL
audio_result audio_service_session_reports_ready(uint32_t parent)
{ assert(parent==endpoint.parent_generation);return fault_source_parent_ready; }
#endif
audio_result audio_service_session_fault_reports_ready(uint32_t parent)
{ assert(parent==endpoint.parent_generation);return fault_source_parent_ready; }
audio_result audio_service_session_fault_reports_flush(uint32_t parent)
{ assert(parent==endpoint.parent_generation);return fault_source_parent_ready; }
#ifdef WS63_AUDIO_PCM_DEFAULT_ZERO_TRACE
static unsigned default_zero_lines;
#endif
audio_result audio_service_session_reports_flush(uint32_t parent)
{
    assert(parent==endpoint.parent_generation && task_id==15 && !osal_in_interrupt() &&
        endpoint.phase==DONE && audio_get_state(endpoint.context)==AUDIO_DISCONNECTED);
    ++report_flush_calls;return report_flush_result;
}
static audio_result source_origin_result;
static unsigned source_origin_invalid;
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
/* Test-only clock/Controller seam; the application still calls its real Host API. */
static audio_result (*periodic_origin_hook)(uint32_t,uint64_t *,uint64_t *);
#endif
static int64_t source_query_advance;
static uint64_t source_query_tail;
static unsigned source_query_calls,source_future_producer,source_zero_producer,source_past_origin;
static unsigned long long reported_trace_origin;
#if WS63_AUDIO_PCM_RECONFIGURE
static unsigned reported_windows,reported_periods[PCM_CYCLE_LIMIT],reported_bytes[PCM_CYCLE_LIMIT],reported_generations[PCM_CYCLE_LIMIT];
#endif
long osal_get_current_tid(void) { return task_id; }
audio_result audio_ws63_host_rearm(uint32_t parent)
{
    ++rearm_calls;
    if(parent!=attached_parent)return AUDIO_E_STALE;
    if(transport_quiet!=AUDIO_OK)return transport_quiet;
    return audio_backend_rearm(&core);
}
audio_result audio_ws63_host_ready(uint32_t parent)
{
    if(parent!=attached_parent)return AUDIO_E_STALE;
    return audio_get_state(&core)==AUDIO_DISCONNECTED?AUDIO_OK:AUDIO_E_STATE;
}
audio_result audio_ws63_host_source_origin(uint32_t generation,uint64_t *origin,uint64_t *producer)
{
    assert(generation==core.generation && !osal_in_interrupt() && task_id==15);
    ++source_query_calls;
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    if(periodic_origin_hook)return periodic_origin_hook(generation,origin,producer);
#endif
    if(source_query_advance<0)clock_us-=(uint64_t)-source_query_advance;
    else clock_us+=(uint64_t)source_query_advance;
    if(source_origin_result) {clock_us+=source_query_tail;return source_origin_result;}
    *producer=clock_us;*origin=clock_us+(source_origin_invalid?2u*core.format.interval_us:
        core.format.interval_us-ws63_pcm_source_lead_us(core.format.interval_us));
    if(source_future_producer)++*producer;
    if(source_zero_producer)*producer=0;
    if(source_past_origin)*origin=clock_us;
    clock_us+=source_query_tail;return AUDIO_OK;
}
static void align_source(void)
{
    unsigned before=endpoint.submitted;
    assert(audio_pcm_endpoint_poll()==0 && !endpoint.source_alignment_pending);
    assert(endpoint.source_origin_wait && endpoint.submitted==before && deadline_due==endpoint.origin);
    assert(endpoint.origin>clock_us);clock_us=endpoint.origin;
}
audio_result ws63_native_deadline_begin(uint32_t g) { assert(g);deadline_gen=g;deadline_active=1;return AUDIO_OK; }
audio_result ws63_native_deadline_ensure(uint32_t g)
{ return deadline_active?(g==deadline_gen?AUDIO_OK:AUDIO_E_STALE):ws63_native_deadline_begin(g); }
audio_result ws63_native_deadline_at(uint32_t g,uint64_t due)
{ assert(deadline_active && g==deadline_gen);++deadline_at_calls;if(deadline_at_result)return deadline_at_result;deadline_due=due;return AUDIO_OK; }
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
static unsigned source_hint_fixture,source_deadline_calls;
audio_result ws63_native_deadline_at_source(uint32_t g,uint64_t due)
{
    ++source_deadline_calls;
    audio_result r=ws63_native_deadline_at(g,due);
    if(source_hint_fixture && r==AUDIO_OK && clock_us>=due)ws63_native_work_request_source_due();
    return r;
}
#endif
audio_result ws63_native_deadline_cancel(void) { if(cancel_result)return cancel_result;deadline_active=0;return AUDIO_OK; }
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
static unsigned prearm_calls,paired_calls;
static uint64_t prearm_host_due;
static audio_result prearm_result;
audio_result ws63_native_deadline_stream_at(uint32_t g,uint64_t source,uint64_t host,uint32_t period)
{
    assert(period==endpoint.format.interval_us);
    ++paired_calls;
    return ws63_native_deadline_at(g,host && host<source?host:source);
}
audio_result ws63_native_deadline_prearm_source(uint32_t g,uint64_t source,uint64_t host)
{
    assert(deadline_active && g==deadline_gen && source>clock_us);
    ++prearm_calls;prearm_host_due=host;
    return prearm_result;
}
void ws63_native_deadline_get_source_stats(ws63_native_deadline_stats *s) { *s=(ws63_native_deadline_stats){0}; }
#endif
audio_result ws63_native_deadline_quiescent(void)
{ return timer_quiet?timer_quiet:(deadline_active || deadline_stuck?AUDIO_E_BUSY:AUDIO_OK); }
void ws63_native_deadline_get_stats(ws63_native_deadline_stats *s) { memset(s,0,sizeof(*s));s->active=deadline_active;s->armed=deadline_stuck; }
static unsigned irq,transmissions,held,locked,stream_prints,hold_control;
#ifdef WS63_AUDIO_PCM_STOP_SLOW_NODE
unsigned long osal_msleep(unsigned int ms)
{
    assert(!irq && endpoint.callback_depth==1 && core.sink_borrowed &&
        core.state==AUDIO_STOPPING && core.stop_status.policy==AUDIO_STOP_DRAIN);
    audio_stop_trace trace;
    assert(audio_backend_stop_trace(&core,core.stop_status.generation,core.stop_status.token,0,NULL,&trace)==AUDIO_E_BUSY);
    clock_us+=(uint64_t)ms*1000u;return 0;
}
#endif
static unsigned checkpoints[10][2];
audio_result ws63_host_stack_checkpoint(unsigned phase,unsigned point)
{
    assert(phase<10 && point<2 && !irq);++checkpoints[phase][point];
#ifdef WS63_AUDIO_PCM_COLD_CONTROL
    const ws63_control_stack s={phase,point,15,8192,3448,640,0};
    (void)ws63_control_journal_stack(&s);
#endif
    return AUDIO_OK;
}
static uint8_t last_copy[AUDIO_MAX_SDU];
int osal_in_interrupt(void) { return (int)irq; }
int osal_printk(const char *f,...) {
    char line[1024];va_list args;va_start(args,f);
    int n=vsnprintf(line,sizeof(line),f,args);va_end(args);
    assert(n>=0 && (unsigned)n<sizeof(line));
    for(const char *p=line;(p=strstr(p,"restart=1"))!=NULL;p+=9)++restart_declarations;
    if(strstr(line,"[AUDIOPCM] REPORT_CAPTURE ") || strstr(line,"[AUDIOPCM] REPORT_EMIT_BEGIN ") ||
       strstr(line,"[AUDIOPCM] REPORT_EMIT_END ")) {
        const char *version=strstr(line," version=");unsigned value=0;
        assert(version && sscanf(version," version=%u",&value)==1);
        assert(value==AUDIO_WS63_RETIRED_REPORT_VERSION);
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
        assert(value==4);
#elif defined(WS63_AUDIO_PCM_BASELINE_JOURNAL)
        assert(value==3);
#else
        assert(value==2);
#endif
    }
#ifdef WS63_AUDIO_PCM_DEFAULT_ZERO_TRACE
    if(strstr(line,"[AUDIOPCM] ZERO_DEFAULT_SCOPE ")) {
        unsigned parent,session,generation;
        assert(sscanf(line,"[AUDIOPCM] ZERO_DEFAULT_SCOPE version=1 parent=%u session=%u generation=%u",&parent,&session,&generation)==3);
        assert(parent==endpoint.parent_generation && session==endpoint.session && generation==endpoint.rx.generation);
        assert(strstr(line,"protocol_target=NONE tx_window=UNOBSERVED retired=1 irq=0"));
        assert(endpoint.phase==DONE && audio_get_state(endpoint.context)==AUDIO_DISCONNECTED && !endpoint.callback_depth && !irq);
        ++default_zero_lines;
    }
#endif
#ifdef TEST_PCM_LOG_OBSERVATIONS
    fputs(line,stdout); /* host fixture only; retained versioned counterexample input */
#endif
    if(strstr(line,"[AUDIOPCM] TRACE ")) {
        unsigned generation;
        assert(sscanf(line,"[AUDIOPCM] TRACE generation=%u origin_us=%llu",&generation,&reported_trace_origin)==2);
    }
    #if WS63_AUDIO_PCM_RECONFIGURE
    if(strstr(line,"[AUDIOPCM] CYCLE_WINDOW ")) {
        unsigned i,g,p,b;unsigned long long first,last;
        assert(sscanf(line,"[AUDIOPCM] CYCLE_WINDOW index=%u generation=%u start_us=%llu end_us=%llu period_us=%u bytes=%u",&i,&g,&first,&last,&p,&b)==6);
        assert(i<PCM_CYCLE_LIMIT && first<last);++reported_windows;
        reported_periods[i]=p;reported_bytes[i]=b;reported_generations[i]=g;
    }
#endif
    if(strstr(line,"[AUDIOPCM] END "))++report_count;
    if(strstr(line,"[AUDIOPCM] EVENT "))++event_lines;
    if(strstr(line,"[AUDIOPCM] SOURCE_REJECT slot="))++reported_reject_rows;
    if(strstr(line,"[AUDIOPCM_RETIRED]"))++retired_lines;
#if AUDIO_WS63_FAULT_SOURCE_VERSION
    if(strstr(line,"[AUDIOPCM] FAULT_SOURCE_RUN ")) {
        ++fault_source_lines;
        assert(endpoint.phase==PARKED && !irq && !endpoint.callback_depth && !deadline_active &&
            core.state==AUDIO_DISCONNECTED && fault_source_parent_ready==AUDIO_OK);
        assert(retired_reports.slots[0].endpoint.source_run.generated>0 &&
            retired_reports.slots[0].endpoint.source_run.stop_kind==4);
    }
#endif
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    if(strstr(line,"[AUDIOPCM] FAULT_CALLBACK_SCOPE ")) {
        assert(endpoint.phase==PARKED && core.state==AUDIO_DISCONNECTED && !irq && !endpoint.callback_depth &&
            !deadline_active && fault_source_parent_ready==AUDIO_OK && retired_reports.slots[0].source_emitted);
        unsigned samples;
        assert(sscanf(strstr(line,"samples="),"samples=%u",&samples)==1 &&
            samples==retired_reports.slots[0].endpoint.sample_count);++fault_callback_scopes;
    }
    if(strstr(line,"[AUDIOPCM] FAULT_CALLBACK_SAMPLE ")) {
        unsigned parent,session,slot,generation,seq,frame,bytes,crc;unsigned long long captured;
        assert(sscanf(line,"[AUDIOPCM] FAULT_CALLBACK_SAMPLE version=1 parent=%u session=%u slot=%u generation=%u seq=%u frame=%u bytes=%u crc=%x capture_us=%llu",
            &parent,&session,&slot,&generation,&seq,&frame,&bytes,&crc,&captured)==9);
        assert(slot<retired_reports.slots[0].endpoint.sample_count);
        const pcm_callback_sample *sample=&retired_reports.slots[0].endpoint.samples[slot];
        assert(parent==1 && session==1 && generation==sample->generation && seq==sample->sequence &&
            frame==sample->frame && bytes==sample->length && crc==sample->crc && captured==sample->captured && fault_callback_scopes==1);
        ++fault_callback_samples;
    }
#endif
#ifdef TEST_PCM_PRINT_HOOK
    TEST_PCM_PRINT_HOOK(line);
#endif
    if(reenter) { unsigned before=rearm_calls;assert(audio_pcm_endpoint_rearm(1)==AUDIO_E_CONTEXT);assert(rearm_calls==before); }
    if(endpoint.phase==STREAM && !endpoint.trace_end)++stream_prints;
    return 0;
}
audio_result audio_service_session_media_quiescent(uint32_t parent)
{ assert(parent==attached_parent);return transport_quiet; }
uint64_t uapi_tcxo_get_us(void)
{
    uint64_t sampled=clock_us;
#ifdef TEST_PCM_CLOCK_HOOK
    TEST_PCM_CLOCK_HOOK();
#endif
    return sampled;
}
static uint64_t clock_now(void *u) { (void)u;return clock_us; }
static int isr(void *u) { (void)u;return (int)irq; }
static uintptr_t lock(void *u) { (void)u;assert(!locked);locked=1;return 0; }
static void unlock(void *u,uintptr_t k) { (void)u;(void)k;assert(locked);locked=0; }
static audio_result request(void *u,audio_operation op,uint32_t gen,uint32_t token,const audio_pcm_format *f)
{
    (void)u;assert(!irq);
    if(op==AUDIO_CONFIGURE) {
#ifdef WS63_AUDIO_PCM_PERIOD_SWITCH
        assert(audio_ws63_pcm_format_supported(f)==AUDIO_OK);
#else
        assert(f->sdu_bytes==TEST_PCM_INTERVAL_US*32u/1000u && f->interval_us==TEST_PCM_INTERVAL_US);
#endif
    }
    if(hold_control)return AUDIO_OK;
    return audio_backend_complete(&core,gen,token,AUDIO_OK);
}
static audio_result transmit(void *u,uint32_t gen,uint32_t ticket,const uint8_t *p,uint16_t n,uint64_t deadline)
{
    (void)u;assert(n==core.format.sdu_bytes && deadline>clock_us && !irq);
    memcpy(last_copy,p,n);++transmissions;
    if(!held)assert(audio_backend_tx_done(&core,gen,ticket,AUDIO_OK)==AUDIO_OK);
    return AUDIO_OK;
}
static unsigned collect_requests,collect_stops;
static audio_result collect_error;
audio_result audio_ws63_host_collect_retired(uint32_t generation,audio_source_credit_observation *out)
{
    assert(generation==core.generation && !osal_in_interrupt() && task_id==15 && out);
    *out=(audio_source_credit_observation){.before=core.stats.credits,.after=core.stats.credits,
        .checked=core.stats.credits==0};
    ++collect_requests;
    if(collect_stops){--collect_stops;assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);}
#ifdef TEST_PCM_COLLECT_HOOK
    TEST_PCM_COLLECT_HOOK();
#endif
    out->after=core.stats.credits;
    return collect_error;
}
static void init_for_parent(unsigned node,uint32_t parent)
{
    memset(&endpoint,0,sizeof(endpoint));clock_us=TEST_PCM_INITIAL_CLOCK_US;transmissions=held=irq=stream_prints=hold_control=event_lines=0;
    restart_declarations=0;
    collect_requests=collect_stops=0;collect_error=AUDIO_OK;
    reported_trace_origin=0;
#if WS63_AUDIO_PCM_RECONFIGURE
    reported_windows=0;memset(reported_periods,0,sizeof(reported_periods));
    memset(reported_bytes,0,sizeof(reported_bytes));memset(reported_generations,0,sizeof(reported_generations));
#endif
    deadline_active=deadline_stuck=deadline_at_calls=rearm_calls=reenter=report_count=retired_lines=reported_reject_rows=0;
    report_flush_result=AUDIO_OK;report_flush_calls=0;
    fault_source_lines=0;fault_source_parent_ready=AUDIO_E_BUSY;
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    fault_callback_scopes=fault_callback_samples=0;
#endif
#if !WS63_AUDIO_PCM_MULTI_CYCLES || !defined(WS63_AUDIO_PCM_COLD_CONTROL)
    memset(&retired_reports,0,sizeof(retired_reports));
#endif
    cancel_result=timer_quiet=transport_quiet=source_origin_result=deadline_at_result=AUDIO_OK;source_origin_invalid=0;task_id=15;attached_parent=parent;
    source_query_advance=0;source_query_tail=0;source_query_calls=0;
    source_future_producer=source_zero_producer=source_past_origin=0;
#if WS63_AUDIO_PCM_MULTI_CYCLES
    memset(cycles,0,sizeof(cycles));completed_cycles=0;
#endif
    audio_backend b={.capabilities=(AUDIO_BACKEND_REQUIRED^AUDIO_BACKEND_SECURITY)|AUDIO_BACKEND_PLAINTEXT_EXPERIMENT,
        .tx_credits=2,.lock=lock,.unlock=unlock,.now_us=clock_now,.in_isr=isr,.request=request,.transmit=transmit};
    assert(audio_core_init(&core,&b,audio_pcm_endpoint_callbacks())==AUDIO_OK);
#if TEST_PCM_INTERVAL_US == 10000
    assert(audio_pcm_endpoint_init(&core,node)==AUDIO_OK);
#else
    audio_pcm_format format=audio_pcm_16k(TEST_PCM_INTERVAL_US);
    assert(audio_pcm_endpoint_init_format(&core,node,&format)==AUDIO_OK);
    format.sdu_bytes=0; /* Endpoint owns its validated copy. */
    assert(endpoint.format.sdu_bytes==640);
#endif
    assert(audio_pcm_endpoint_init(&core,node)==AUDIO_E_STATE);
    assert(audio_pcm_endpoint_poll()==AUDIO_E_STATE && !endpoint.parent_generation);
    assert(audio_pcm_endpoint_attach(0)==AUDIO_E_ARGUMENT);
    assert(audio_pcm_endpoint_attach(parent+1)==AUDIO_E_STALE && !endpoint.parent_generation);
    irq=1;assert(audio_pcm_endpoint_attach(parent)==AUDIO_E_CONTEXT);irq=0;
    assert(audio_pcm_endpoint_attach(parent)==AUDIO_OK && endpoint.parent_generation==parent);
    assert(audio_pcm_endpoint_attach(parent)==AUDIO_OK);
    assert(audio_pcm_endpoint_attach(parent+1)==AUDIO_E_STALE && endpoint.parent_generation==parent);
    for(unsigned i=0;i<4;i++) {
        assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);
    }
    assert(endpoint.phase==STREAM && !endpoint.fault);
    align_source();
}
static void init(unsigned node) { init_for_parent(node,1); }
static void inject(unsigned frame,unsigned seq,int corrupt)
{
    uint8_t pcm[AUDIO_MAX_SDU];uint16_t bytes=core.format.sdu_bytes;
    assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(3-endpoint.node)+(uint64_t)frame*(bytes/2u),pcm,bytes)==AUDIO_OK);
    if(corrupt)pcm[bytes-1u]^=1;
    audio_rx_info info={.sequence=(uint16_t)seq,.length=bytes,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    assert(audio_backend_receive(&core,endpoint.rx,pcm,&info)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK);
}
static audio_result poll_stop_tail(void);
static void full_lifecycle(unsigned node)
{
    init(node);
    for(unsigned i=0;i<300;i++) {
        clock_us=endpoint.origin+(uint64_t)i*10000;
        /* Actual Host order: public worker before producer/timer selection,
         * followed by the existing post-submit flush below. */
        assert(audio_poll(&core)==AUDIO_OK);
        assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);inject(i,i,0);
    }
    assert(endpoint.submitted==300 && transmissions==300 && endpoint.sent==300);
    assert(endpoint.received==300 && !endpoint.bad && !endpoint.duplicates && !endpoint.skipped);
    assert(endpoint.source_polls==300 && endpoint.source_attempts==300 && !endpoint.skip_events);
    assert(deadline_due==endpoint.origin+3000000 && deadline_active);
    assert(endpoint.poll_gap_max==10000 && !endpoint.phase_sum && !endpoint.phase_max);
    assert(endpoint.consumed==294 && !endpoint.zero && core.stats.latency_verified==0);
    assert(!stream_prints && endpoint.sample_count==4 && endpoint.trace_generation==1);
    assert(endpoint.source_sample_count==4);
    for(unsigned i=0;i<4;i++)assert(endpoint.source_samples[i].index==i &&
        endpoint.source_samples[i].ticket==i+1 && endpoint.source_samples[i].generated==endpoint.origin+i*10000u &&
        endpoint.source_samples[i].before==endpoint.source_samples[i].generated &&
        endpoint.source_samples[i].accepted==endpoint.source_samples[i].generated);
    for(unsigned i=0;i<4;i++)assert(endpoint.samples[i].generation==1 && endpoint.samples[i].frame==i &&
        endpoint.samples[i].captured==endpoint.origin+i*10000u);
    clock_us=endpoint.origin+3000000;
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK); /* real peer would trigger coordinator */
    assert(poll_stop_tail()==AUDIO_OK);
    assert(endpoint.phase==(node==1?RELEASE:WAIT_RELEASE));
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK);assert(audio_pcm_endpoint_poll()==1);
    assert(!core.stats.tx_used && !core.stats.rx_used && !endpoint.bad && !endpoint.irq);
    assert(!deadline_active);
    assert(endpoint.trace_end==endpoint.origin+3050000 && !stream_prints && core.stats.consumed==300 && !core.stats.rx_cancel_after);
}
static audio_result poll_stop_tail(void)
{
    audio_result r=audio_poll(&core);
    for(unsigned i=0;r==AUDIO_OK && core.state==AUDIO_STOPPING && core.stats.rx_used && i<AUDIO_RX_SLOTS+2u;i++) {
        uint64_t due=0;assert(audio_backend_next_playout(&core,core.generation,&due)==AUDIO_OK);
        if(due>clock_us)clock_us=due;
        r=audio_poll(&core);
    }
    return r;
}
static void rx_before_local_source(unsigned node)
{
    init(node);
    uint64_t source=endpoint.origin;
    /* init's last real clock read was START/alignment at1000000. Advancing to
     * this instant is monotonic; the peer may send before our future TX phase. */
    clock_us=source-683;
    inject(0,0,0);
    assert(endpoint.received==1 && !endpoint.submitted && !endpoint.bad);
    assert(endpoint.samples[0].captured==clock_us && clock_us<source);
    assert(audio_pcm_endpoint_poll()==0 && !endpoint.submitted && deadline_due==source);
    clock_us=source;
    assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
    assert(endpoint.submitted==1 && endpoint.source_samples[0].generated==source);
    clock_us=source+TEST_PCM_INTERVAL_US*3u;
    assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && poll_stop_tail()==AUDIO_OK);
    assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(audio_pcm_endpoint_poll()==1 && !stream_prints && !endpoint.fault);
#ifndef WS63_AUDIO_PCM_COLD_CONTROL
    assert(!endpoint.report_emitted && !reported_trace_origin);
    assert(audio_pcm_endpoint_reports_flush()==AUDIO_OK && endpoint.report_emitted);
#endif
    assert(reported_trace_origin<=endpoint.samples[0].captured);
    assert(reported_trace_origin==1000000 && endpoint.origin==source);
    assert(!core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2);
}
static void backpressure_and_starvation(void)
{
    init(1);held=1;
    assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);
    clock_us+=10000;assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);
    clock_us+=10000;assert(audio_pcm_endpoint_poll()==0);
    assert(endpoint.submitted==2 && endpoint.rejected==1 && core.stats.tx_used==2);
    assert(endpoint.source_sample_count==2); /* rejected submission is not admission evidence */
    assert(endpoint.source_reject_count==1 && !stream_prints);
    const source_reject_sample *sample=&endpoint.source_rejects[0];
    assert(sample->result==AUDIO_E_NO_CREDIT && sample->reference_result==AUDIO_OK);
    assert(sample->index==2 && sample->generation==endpoint.tx.generation && sample->period==10000);
    assert(sample->generated==clock_us && sample->attempted==clock_us && sample->observed==clock_us);
    assert(sample->used==2 && !sample->credits && sample->producer==clock_us && sample->due==clock_us+5000);
    source_origin_result=AUDIO_E_BUSY; /* telemetry failure is not a stream fault */
    clock_us+=50000;assert(audio_pcm_endpoint_poll()==0);
    assert(endpoint.skipped==4 && endpoint.rejected==2 && transmissions==2);
    assert(audio_pcm_endpoint_poll()==0 && endpoint.rejected==2); /* no relative catch-up burst */
    assert(endpoint.source_polls==5 && endpoint.source_attempts==4 && endpoint.skip_events==1);
    assert(endpoint.source_reject_count==2 && endpoint.source_rejects[1].reference_result==AUDIO_E_BUSY);
    assert(!endpoint.source_rejects[1].producer && !endpoint.source_rejects[1].due && !endpoint.fault);
    assert(endpoint.skip_records==1 && endpoint.skip[0].missed==4 && endpoint.skip[0].index==7);
    assert(endpoint.skip[0].elapsed==70000 && endpoint.skip[0].gap==50000 && endpoint.poll_gap_max==50000);
    irq=1;assert(audio_pcm_endpoint_poll()==AUDIO_E_CONTEXT);irq=0;
    assert(endpoint.source_reject_count==2);
    source_reject_sample first=endpoint.source_rejects[0];
    for(unsigned i=0;i<20;i++) {
        clock_us+=10000;assert(audio_pcm_endpoint_poll()==0);
    }
    assert(endpoint.source_reject_count==8 && endpoint.rejected==22 && !endpoint.fault);
    assert(!memcmp(&first,&endpoint.source_rejects[0],sizeof(first)) && !stream_prints);
    assert(endpoint.source_rejects[7].index==13 && core.stats.tx_used==2 && !core.stats.credits);
    assert(!reported_reject_rows);
    for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)if(core.tx[i].state==2)
        assert(audio_backend_tx_done(&core,core.tx[i].generation,core.tx[i].ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && core.stats.credits==2);
    assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && poll_stop_tail()==AUDIO_OK);
    assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(audio_pcm_endpoint_poll()==1);
#ifndef WS63_AUDIO_PCM_COLD_CONTROL
    assert(!endpoint.report_emitted && audio_pcm_endpoint_reports_flush()==AUDIO_OK);
#endif
    assert(report_count==1 && reported_reject_rows==8 && !stream_prints);
    assert(!core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2);
}
static void bounded_source_observations(void)
{
    init(1);
    for(unsigned i=0;i<20;i++) {
        clock_us=endpoint.origin+(uint64_t)(i+1)*30000+321;
        assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);
    }
    assert(endpoint.source_attempts==20 && endpoint.source_polls==20 && endpoint.skip_events==20);
    assert(endpoint.skip_records==8 && endpoint.skipped==41 && endpoint.phase_sum==6420 && endpoint.phase_max==321);
    assert(endpoint.skip[7].index==24 && endpoint.skip[7].missed==2);
    clock_us--;assert(audio_pcm_endpoint_poll()==AUDIO_E_STALE);
    assert(endpoint.source_polls==20 && endpoint.source_attempts==20); /* no unsigned underflow */
}
static void validation_and_zero_fill(void)
{
    init(2);inject(10,100,0);assert(endpoint.received==1);
    clock_us+=10000;inject(10,101,0);assert(endpoint.duplicates==1);
    clock_us+=10000;inject(11,102,1);assert(endpoint.bad==1 && endpoint.received==2);
    clock_us=endpoint.origin+90000;assert(audio_poll(&core)==AUDIO_OK);
    assert(endpoint.zero==1 && endpoint.received==2); /* absence never counts as valid PCM */
    for(unsigned i=0;i<2048;i++) {
        uint8_t pcm[320];uint32_t frame=0;
        assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(1)+(uint64_t)i*160,pcm,sizeof(pcm))==AUDIO_OK);
        assert(validate(pcm,sizeof(pcm),&frame) && frame==i);
        assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(2)+(uint64_t)i*160,pcm,sizeof(pcm))==AUDIO_OK);
        assert(!validate(pcm,sizeof(pcm),&frame)); /* no local-source echo accepted */
    }
    static const uint8_t check[]="123456789";
    assert(crc32(check,9)==0xcbf43926u);
}
static void bounded_sync_capture(void)
{
    init(1);audio_event e={.type=AUDIO_EVENT_SYNC,.operation=AUDIO_START,.result=AUDIO_OK,
        .state=AUDIO_STREAMING,.sync=AUDIO_SYNC_LOCKED,.generation=1};
    for(unsigned i=0;i<20;i++) { clock_us=endpoint.origin+i*10000u;event(NULL,&e); }
    e.generation=99;
    assert(!stream_prints && endpoint.sync_count==20 && endpoint.sync[0].ordinal==0 &&
        endpoint.sync[6].ordinal==6 && endpoint.sync[7].ordinal==19 && endpoint.sync[7].event.generation==1 &&
        endpoint.sync[7].captured==endpoint.origin+190000u);
    event(NULL,&e); /* Old/wrong-generation events must not hide in the dump. */
    assert(endpoint.fault==AUDIO_E_STALE && endpoint.bad==1 && !deadline_active && endpoint.sync_count==20);
}

static void peer_stop_closes_source(unsigned node)
{
    init(node);assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);
    assert(endpoint.submitted==1 && deadline_active);
    clock_us+=10000;assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_pcm_endpoint_poll()==0 && endpoint.phase==WAIT_STOP && !deadline_active);
    assert(endpoint.source_stop_gates==1 && endpoint.source_attempts==1 && !endpoint.rejected);
    clock_us+=30000;assert(audio_pcm_endpoint_poll()==0 && endpoint.source_attempts==1 && !endpoint.skipped);
    assert(audio_poll(&core)==AUDIO_OK && !core.stats.tx_used);
    assert(endpoint.phase==(node==1?RELEASE:WAIT_RELEASE) && !endpoint.fault);
}
static void fault_rearm_endpoint(unsigned node)
{
    init(node);held=1;
    assert(audio_pcm_endpoint_rearm(1)==AUDIO_E_STATE);
    assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);inject(0,0,0);
    uint32_t old_generation=core.generation;
    uint32_t ticket=core.tx[0].ticket;
    uint64_t lifetime_rx=core.stats.rx_accepted;
    reenter=1;assert(audio_backend_fault(&core,AUDIO_E_DATA)==AUDIO_OK);assert(audio_poll(&core)==AUDIO_OK);reenter=0;
    assert(endpoint.fault==AUDIO_E_DATA && core.state==AUDIO_FAULTED && core.stats.tx_used==1);
#ifdef WS63_AUDIO_QUERY_MEDIA
    /* The failed Host turn bypasses endpoint_poll. Simulate a long interval
     * before rearm while the original TX still has a real owner. */
    const uint64_t fault_close=clock_us;
    assert(endpoint.first_failure.observed_us==fault_close && endpoint.source_run.stop_kind==4 &&
           endpoint.source_run.stop_observed_us==fault_close && !report_count && !endpoint.report_captured);
    clock_us+=3218361;
    assert(!deadline_active && endpoint.source_run.generated==1 && core.stats.credits==1);
#endif
    irq=1;assert(audio_pcm_endpoint_rearm(1)==AUDIO_E_CONTEXT);irq=0;
    task_id=42;assert(audio_pcm_endpoint_rearm(1)==AUDIO_E_CONTEXT);task_id=15;
    assert(audio_pcm_endpoint_rearm(0)==AUDIO_E_ARGUMENT);
    assert(!rearm_calls && !report_count);
    cancel_result=AUDIO_E_RESOURCE;assert(audio_pcm_endpoint_rearm(1)==AUDIO_E_RESOURCE);cancel_result=AUDIO_OK;
    deadline_stuck=1;assert(audio_pcm_endpoint_rearm(1)==AUDIO_E_BUSY);deadline_stuck=0;
    assert(!rearm_calls && !report_count);
    timer_quiet=AUDIO_E_RESOURCE;assert(audio_pcm_endpoint_rearm(1)==AUDIO_E_RESOURCE);timer_quiet=AUDIO_OK;
    assert(!rearm_calls && !report_count); /* inactive timer can still be faulted */
    uint32_t saved_session=endpoint.session;endpoint.session=UINT32_MAX;
    assert(audio_pcm_endpoint_rearm(1)==AUDIO_E_RESOURCE);endpoint.session=saved_session;
    transport_quiet=AUDIO_E_BUSY;assert(audio_pcm_endpoint_rearm(1)==AUDIO_E_BUSY);
    assert(report_count==1 && endpoint.fault==AUDIO_E_DATA && endpoint.submitted==1);
    transport_quiet=AUDIO_OK;assert(audio_pcm_endpoint_rearm(1)==AUDIO_E_BUSY);
    assert(audio_backend_tx_done(&core,old_generation,ticket,AUDIO_E_CANCELLED)==AUDIO_OK);
    assert(audio_pcm_endpoint_rearm(1)==AUDIO_E_BUSY); /* queued callback still owns TX */
    assert(audio_poll(&core)==AUDIO_OK && core.stats.credits==2);
    assert(audio_pcm_endpoint_rearm(2)==AUDIO_E_STALE && endpoint.fault==AUDIO_E_DATA);
    assert(audio_pcm_endpoint_rearm(1)==AUDIO_OK);
    assert(report_count==1 && endpoint.phase==PARKED && !endpoint.fault && !endpoint.pending);
    assert(endpoint.session==2 && endpoint.node==node && endpoint.context==&core && !endpoint.submitted && !endpoint.received);
    assert(!endpoint.sample_count && !endpoint.sync_count && !endpoint.seen && !endpoint.pattern_base_generation);
    assert(!endpoint.trace_start && !endpoint.trace_end);
    assert(core.generation==old_generation+1 && core.stats.rx_accepted==lifetime_rx && !deadline_active);
    assert(endpoint.accepted_base==lifetime_rx);
#if WS63_AUDIO_PCM_MULTI_CYCLES
    assert(!completed_cycles && !cycles[0].generation && !cycles[0].received);
#endif
    unsigned old_transmissions=transmissions;
    for(unsigned i=0;i<10;i++) { clock_us+=10000;assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK); }
    assert(transmissions==old_transmissions && !deadline_active && core.state==AUDIO_DISCONNECTED);
    assert(audio_pcm_endpoint_rearm(1)==AUDIO_E_STATE);
#if AUDIO_WS63_FAULT_SOURCE_VERSION
    pcm_source_run frozen=retired_reports.slots[0].endpoint.source_run;
    assert(frozen.generated==1 && frozen.stop_kind==4 && !frozen.clock_errors &&
        frozen.stop_observed_us>=frozen.last_us && !retired_reports.slots[0].source_emitted);
#ifdef WS63_AUDIO_QUERY_MEDIA
    assert(frozen.stop_observed_us==fault_close && retired_reports.slots[0].captured>=fault_close+3218361);
#endif
    assert(audio_pcm_endpoint_fault_source_flush(0)==AUDIO_E_ARGUMENT);
    assert(audio_pcm_endpoint_fault_source_flush(2)==AUDIO_E_STALE);
    irq=1;assert(audio_pcm_endpoint_fault_source_flush(1)==AUDIO_E_CONTEXT);irq=0;
    task_id=42;assert(audio_pcm_endpoint_fault_source_flush(1)==AUDIO_E_CONTEXT);task_id=15;
    endpoint.callback_depth=1;assert(audio_pcm_endpoint_fault_source_flush(1)==AUDIO_E_CONTEXT);endpoint.callback_depth=0;
    timer_quiet=AUDIO_E_BUSY;assert(audio_pcm_endpoint_fault_source_flush(1)==AUDIO_E_BUSY);timer_quiet=AUDIO_OK;
    assert(audio_pcm_endpoint_fault_source_flush(1)==AUDIO_E_BUSY && !fault_source_lines);
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    assert(!fault_callback_scopes && !fault_callback_samples);
#endif
    fault_source_parent_ready=AUDIO_OK;
    assert(audio_pcm_endpoint_fault_source_flush(1)==AUDIO_OK && fault_source_lines==1);
    assert(audio_pcm_endpoint_fault_source_flush(1)==AUDIO_OK && fault_source_lines==1);
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    assert(fault_callback_scopes==1 && fault_callback_samples==1);
#endif
    assert(retired_reports.used==1 && !memcmp(&frozen,&retired_reports.slots[0].endpoint.source_run,sizeof(frozen)));
    assert(audio_pcm_endpoint_reports_flush()==AUDIO_E_STATE); /* no full report or new session */
#endif
    assert(audio_pcm_endpoint_resume(1)==AUDIO_E_STALE);
    assert(audio_pcm_endpoint_resume(2)==AUDIO_E_STALE); /* no fresh attachment */
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    return; /* BODY secure reattachment is not admitted by this fault model. */
#endif
    attached_parent=2;task_id=42;assert(audio_pcm_endpoint_resume(2)==AUDIO_E_CONTEXT);task_id=15;
    assert(audio_pcm_endpoint_resume(2)==AUDIO_OK && endpoint.phase==DISCOVER);
    held=0;
    for(unsigned i=0;i<4;i++) { assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK); }
    assert(endpoint.phase==STREAM && endpoint.tx.generation==old_generation+1);
    assert(endpoint.pattern_base_generation==old_generation+1);
    align_source();
    /* A rebooted peer's first stream has a fresh local core generation of1.
     * Pattern ordinal is per PCM session, independent of either local handle. */
    assert(offset(1)==0x1001 && offset(2)==0x8002);
    uint8_t pcm[320]={0};audio_rx_info info={.sequence=1,.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    assert(audio_backend_receive(&core,(audio_stream_handle){old_generation,2},pcm,&info)==AUDIO_E_STALE);
    assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);inject(0,0,0);
    assert(endpoint.submitted==1 && endpoint.received==1 && !endpoint.bad && !endpoint.duplicates);
    assert(core.stats.rx_accepted==lifetime_rx+1); /* lifetime not reset */
#if !WS63_AUDIO_PCM_MULTI_CYCLES
    assert(retired_reports.used==1 && !retired_lines);
    assert(retired_reports.slots[0].endpoint.context==NULL);
    assert(retired_reports.slots[0].endpoint.session==1 && retired_reports.slots[0].endpoint.fault==AUDIO_E_DATA);
    assert(retired_reports.slots[0].endpoint.received==1);
    assert(retired_reports.slots[0].endpoint.trace_start<endpoint.trace_start);
    assert(retired_reports.slots[0].endpoint.trace_start<=retired_reports.slots[0].endpoint.samples[0].captured);
    ++endpoint.received; /* changing the new session cannot alter the snapshot */
    assert(retired_reports.slots[0].endpoint.received==1);
    --endpoint.received;
    assert(audio_pcm_endpoint_reports_flush()==AUDIO_E_STATE && !retired_lines);
    assert(audio_pcm_endpoint_request_stop(clock_us)==AUDIO_OK);
    assert(audio_pcm_endpoint_poll()==0 && poll_stop_tail()==AUDIO_OK);
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==1);
    transport_quiet=AUDIO_E_BUSY;assert(audio_pcm_endpoint_reports_flush()==AUDIO_E_BUSY && !retired_lines);
    transport_quiet=AUDIO_OK;timer_quiet=AUDIO_E_BUSY;assert(audio_pcm_endpoint_reports_flush()==AUDIO_E_BUSY);
    timer_quiet=AUDIO_OK;irq=1;assert(audio_pcm_endpoint_reports_flush()==AUDIO_E_CONTEXT);irq=0;
    task_id=42;assert(audio_pcm_endpoint_reports_flush()==AUDIO_E_CONTEXT);task_id=15;
    endpoint.callback_depth=1;assert(audio_pcm_endpoint_reports_flush()==AUDIO_E_CONTEXT);endpoint.callback_depth=0;
    reenter=1;assert(audio_pcm_endpoint_reports_flush()==AUDIO_OK);reenter=0;
    assert(retired_lines && retired_reports.used==0 && !retired_reports.slots[0].captured);
    unsigned printed=retired_lines;assert(audio_pcm_endpoint_reports_flush()==AUDIO_OK && retired_lines==printed);
#endif

#if WS63_AUDIO_PCM_MULTI_CYCLES
    clock_us=endpoint.origin+1000000;
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && completed_cycles==1);
    assert(cycles[0].accepted==1 && cycles[0].delivered==1 && cycles[0].received==1);
#endif
}
static void application_stop(unsigned node)
{
    init(node);
#if WS63_AUDIO_PCM_MULTI_CYCLES
    assert(audio_pcm_endpoint_request_stop(clock_us)==AUDIO_E_UNSUPPORTED);
#else
    assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);
    irq=1;assert(audio_pcm_endpoint_request_stop(clock_us)==AUDIO_E_CONTEXT);irq=0;
    task_id=42;assert(audio_pcm_endpoint_request_stop(clock_us)==AUDIO_E_CONTEXT);task_id=15;
    endpoint.callback_depth=1; /* request is safe from the owning callback */
    assert(audio_pcm_endpoint_request_stop(clock_us)==AUDIO_OK);endpoint.callback_depth=0;
    uint64_t due=endpoint.stop_due;clock_us+=10000;
    assert(audio_pcm_endpoint_request_stop(clock_us)==AUDIO_OK && endpoint.stop_due==due);
    assert(audio_pcm_endpoint_poll()==0 && endpoint.submitted==1 && !deadline_active);
    assert(audio_get_state(&core)==AUDIO_STOPPING);
    assert(audio_poll(&core)==AUDIO_OK && !endpoint.fault);
    assert(endpoint.phase==(node==1?RELEASE:WAIT_RELEASE));
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK);
#ifndef WS63_AUDIO_PCM_COLD_CONTROL
    uint64_t completed=endpoint.stop_finished;unsigned printed=report_count;
    report_flush_result=AUDIO_E_BUSY;
    assert(audio_pcm_endpoint_poll()==1 && endpoint.report_captured && !endpoint.report_emitted && report_count==printed &&
        !endpoint.fault && completed<due && endpoint.stop_due==due);
    assert(retired_reports.used==1 && !retired_reports.slots[0].endpoint.context &&
        retired_reports.slots[0].endpoint.stop_finished==completed &&
        retired_reports.slots[0].endpoint.stop_due==due && !report_flush_calls);
    /* A completed operation stays completed while control TX drains. Printing
     * is not allowed to extend the deadline or manufacture a late completion. */
    clock_us=due+10000;
    assert(audio_pcm_endpoint_poll()==1 && !endpoint.fault && endpoint.stop_finished==completed &&
        endpoint.stop_due==due && endpoint.report_captured && !endpoint.report_emitted && report_count==printed);
    assert(audio_pcm_endpoint_reports_flush()==AUDIO_E_BUSY && report_count==printed);
    assert(retired_reports.slots[0].endpoint.stop_finished==completed &&
        retired_reports.slots[0].endpoint.trace_end==endpoint.trace_end);
    report_flush_result=AUDIO_OK;
    assert(audio_pcm_endpoint_reports_flush()==AUDIO_OK && endpoint.report_emitted && report_count==printed+1);
#endif
    assert(audio_pcm_endpoint_poll()==1);
    assert(audio_pcm_endpoint_request_stop(clock_us)==AUDIO_OK);
    assert(!core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2);
    assert(endpoint.submitted==1 && !endpoint.fault);

    init(node);held=hold_control=1;
    assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);
    assert(core.stats.tx_used==1 && core.stats.credits==1);
    assert(audio_pcm_endpoint_request_stop(clock_us)==AUDIO_OK);
    assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);
    clock_us=endpoint.stop_due;
    assert(audio_pcm_endpoint_poll()==AUDIO_E_TIMEOUT);
    assert(audio_poll(&core)==AUDIO_OK && audio_get_state(&core)==AUDIO_FAULTED);
    assert(core.stats.tx_used==1 && core.stats.credits==1 && !deadline_active);
    assert(audio_pcm_endpoint_request_stop(clock_us)==AUDIO_E_STATE);
    /* Only a real backend retirement permits this borrowed TX to return. */
    assert(audio_backend_tx_done(&core,endpoint.tx.generation,1,AUDIO_E_CANCELLED)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && core.stats.tx_used==0 && core.stats.credits==2);

    /* Completed RELEASE can arrive between endpoint polls. A late aggregate
     * completion must fault even when its individual operation was on time. */
    init(node);
    assert(audio_pcm_endpoint_request_stop(clock_us)==AUDIO_OK);
    assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);
    clock_us=endpoint.stop_due-100;
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
    clock_us=endpoint.stop_due;
    assert(audio_poll(&core)==AUDIO_OK && endpoint.phase==DONE && endpoint.fault==AUDIO_E_TIMEOUT);
    assert(endpoint.stop_finished==clock_us && audio_pcm_endpoint_poll()==AUDIO_E_TIMEOUT);
    assert(audio_poll(&core)==AUDIO_OK && audio_get_state(&core)==AUDIO_FAULTED);
    assert(!core.stats.tx_used && core.stats.credits==2);

    init(node);
    assert(audio_pcm_endpoint_request_stop(clock_us+1)==AUDIO_E_STALE);
    /* Host scheduling time is charged to the original application request. */
    assert(audio_pcm_endpoint_request_stop(clock_us-100)==AUDIO_OK);
    assert(endpoint.stop_due==clock_us-100+2000000u);
#endif
}
static void initial_source_alignment(void)
{
    init(1); /* The initializer has selected the future epoch, no PCM emitted. */
    assert(!endpoint.submitted && endpoint.source_origin_wait);
    clock_us=endpoint.origin-1;
    assert(audio_pcm_endpoint_poll()==0 && !endpoint.submitted && deadline_due==endpoint.origin);
    clock_us++;
    assert(audio_pcm_endpoint_poll()==0 && endpoint.submitted==1 && !endpoint.source_origin_wait);
    assert(endpoint.source_samples[0].generated==endpoint.origin);
    for(unsigned failure=0;failure<3;failure++) {
        init(1);endpoint.source_alignment_pending=1;endpoint.source_alignment_deadline=clock_us+100000;
        source_origin_result=failure==0?AUDIO_E_BUSY:failure==1?AUDIO_E_STALE:AUDIO_OK;
        source_origin_invalid=failure==2;
        if(!failure) {
            assert(audio_pcm_endpoint_poll()==0 && !endpoint.submitted && deadline_due==clock_us+1000);
            clock_us+=100000;assert(audio_pcm_endpoint_poll()==AUDIO_E_TIMEOUT && !endpoint.submitted);
        } else assert(audio_pcm_endpoint_poll()==(failure==1?AUDIO_E_STALE:AUDIO_E_DATA) && !endpoint.submitted);
    }
    init(1);clock_us=endpoint.origin-1000;
    assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_pcm_endpoint_poll()==0 && !endpoint.submitted && !deadline_active);
}
static void reopen_source_alignment(void)
{
    assert(!endpoint.submitted && !endpoint.source_attempts);
    endpoint.source_alignment_pending=endpoint.source_origin_wait=1;
    endpoint.source_alignment_deadline=clock_us+100000u;
    endpoint.alignment=(pcm_source_alignment){.generation=endpoint.tx.generation,.period_us=endpoint.format.interval_us};
}
static void source_alignment_query_bracket(void)
{
    /* Execute the actual endpoint C. Only the query/clock/driver are models. */
    for(unsigned node=1;node<=2;node++) {
        init(node);reopen_source_alignment();
        uint64_t before=clock_us,deadline=endpoint.source_alignment_deadline;
        source_query_advance=1;align_source();
        assert(endpoint.alignment.before_us==before && endpoint.alignment.after_us==before+1 &&
            endpoint.alignment.producer_us==before+1 && !endpoint.alignment.decision &&
            !endpoint.first_failure.result && endpoint.source_alignment_deadline==deadline);
        source_query_advance=0;
        assert(audio_pcm_endpoint_poll()==0 && endpoint.submitted==1 && endpoint.source_samples[0].generated==endpoint.origin);
        assert(audio_poll(&core)==AUDIO_OK);
    }
    for(unsigned invalid=0;invalid<6;invalid++) {
        init(1);reopen_source_alignment();
        if(invalid==0)source_future_producer=1;
        if(invalid==1)source_zero_producer=1;
        if(invalid==2)source_past_origin=1;
        if(invalid==3)source_query_advance=-1;
        if(invalid==4)source_query_tail=100000u;
        if(invalid==5)source_query_tail=100000u,source_origin_result=AUDIO_E_BUSY;
        audio_result expected=invalid>=4?AUDIO_E_TIMEOUT:AUDIO_E_DATA;
        assert(audio_pcm_endpoint_poll()==expected && !endpoint.submitted && !endpoint.source_attempts &&
            endpoint.source_alignment_pending && endpoint.first_failure.result==expected &&
            endpoint.first_failure.generation==endpoint.tx.generation && endpoint.first_failure.phase==STREAM &&
            endpoint.alignment.attempts==1 && endpoint.alignment.decision==expected);
        pcm_first_failure saved=endpoint.first_failure;
        cancel_result=AUDIO_E_RESOURCE;
        assert(audio_pcm_endpoint_poll()==AUDIO_E_RESOURCE &&
            memcmp(&saved,&endpoint.first_failure,sizeof(saved))==0); /* cleanup never rewrites root */
    }
    init(1);reopen_source_alignment();
    uint64_t deadline=endpoint.source_alignment_deadline,old_origin=endpoint.origin,before=clock_us;
    /* Valid future result becomes stale DURING a long preemptable query. */
    source_query_tail=endpoint.format.interval_us;
    assert(audio_pcm_endpoint_poll()==0 && endpoint.source_alignment_pending && !endpoint.submitted &&
        endpoint.alignment.query_result==AUDIO_OK && endpoint.alignment.decision==AUDIO_E_BUSY &&
        endpoint.alignment.missed_origin==1 && endpoint.alignment.busy==1 &&
        endpoint.origin==old_origin && clock_us==before+source_query_tail && deadline_due==clock_us+1000u &&
        endpoint.source_alignment_deadline==deadline && !endpoint.first_failure.result);
    source_query_tail=0;clock_us=deadline_due;align_source();
    assert(endpoint.alignment.attempts==2 && endpoint.alignment.missed_origin==1 &&
        endpoint.alignment.first_before_us==before && !endpoint.alignment.decision);

    /* BUSY wake uses RETURN time, and never exceeds the original timeout. */
    init(1);reopen_source_alignment();deadline=endpoint.source_alignment_deadline;
    source_origin_result=AUDIO_E_BUSY;source_query_tail=99900u;
    assert(audio_pcm_endpoint_poll()==0 && endpoint.source_alignment_pending && deadline_due==deadline &&
        endpoint.alignment.wake_us==deadline && endpoint.alignment.after_us==deadline-100u);
    unsigned queries=source_query_calls;source_query_tail=0;clock_us=deadline;
    assert(audio_pcm_endpoint_poll()==AUDIO_E_TIMEOUT && source_query_calls==queries &&
        !endpoint.alignment.queried && !endpoint.submitted);
    for(unsigned i=0;i<2;i++) {
        init(1);reopen_source_alignment();source_origin_result=AUDIO_E_BUSY;
        deadline_at_result=i?AUDIO_E_BUSY:AUDIO_E_RESOURCE;
        assert(audio_pcm_endpoint_poll()==deadline_at_result && endpoint.fault==deadline_at_result &&
            endpoint.alignment.arm_result==deadline_at_result && endpoint.first_failure.result==deadline_at_result);
    }
    init(1);reopen_source_alignment();
    clock_us=UINT64_MAX-1000u;endpoint.source_alignment_deadline=UINT64_MAX;
    source_origin_result=AUDIO_E_BUSY;source_query_tail=900u;
    assert(audio_pcm_endpoint_poll()==0 && deadline_due==UINT64_MAX && !endpoint.submitted);
    clock_us=UINT64_MAX;
    assert(audio_pcm_endpoint_poll()==AUDIO_E_TIMEOUT && endpoint.alignment.attempts==2);
    /* Credit failures are captured at a different source line, before query. */
    init(1);reopen_source_alignment();queries=source_query_calls;collect_error=AUDIO_E_DATA;
    assert(audio_pcm_endpoint_poll()==AUDIO_E_DATA && source_query_calls==queries &&
        !endpoint.alignment.attempts && endpoint.first_failure.result==AUDIO_E_DATA && endpoint.credit_errors==1);
}
static void report_capacity(void)
{
#if !WS63_AUDIO_PCM_MULTI_CYCLES
    /* Isolated metadata capacity model; not simulated RF acceptance. */
    init(1);endpoint.fault=AUDIO_E_DATA;
    for(unsigned i=0;i<3;i++) {
        endpoint.session=i+1;endpoint.report_captured=0;endpoint.received=i;clock_us+=10000;report();
    }
    assert(retired_reports.used==2 && retired_reports.dropped==1 && !retired_lines);
    assert(retired_reports.slots[0].endpoint.session==1 && retired_reports.slots[0].endpoint.received==0);
    assert(retired_reports.slots[1].endpoint.session==2 && retired_reports.slots[1].endpoint.received==1);
    assert(!retired_reports.slots[0].endpoint.context && !retired_reports.slots[1].endpoint.context);
    report();assert(retired_reports.dropped==1); /* same report never recaptured */
#endif
}
static void bounded_bad_pcm(void)
{
    init(1);uint8_t bytes[320];for(unsigned i=0;i<sizeof(bytes);i++)bytes[i]=(uint8_t)i;
    audio_rx_info info={.sequence=17,.length=sizeof(bytes),.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    received(NULL,endpoint.rx,bytes,&info);
    assert(endpoint.bad_rx==1 && endpoint.bad==1 && !endpoint.received && !stream_prints);
    const bad_pcm_sample *s=&endpoint.bad_samples[0];
    assert(s->reason==BAD_PATTERN && s->length==320 && s->copied==320 && s->edge==16 && s->sequence==17);
    assert(s->crc==0x8286af16u); /* independent zlib CRC32 of bytes(i%256),320B */
    for(unsigned i=0;i<16;i++)assert(s->first[i]==i && s->last[i]==i+48);
    bad_pcm_sample saved=*s;
    consumed(NULL,bytes,sizeof(bytes),17,clock_us,0);
    assert(endpoint.bad_consume==1 && endpoint.bad_samples[1].reason==BAD_CONSUME && !stream_prints);
    memset(bytes,0,sizeof(bytes));
    for(unsigned i=0;i<100;i++) { info.sequence++;received(NULL,endpoint.rx,bytes,&info); }
    assert(endpoint.bad_rx==101 && !memcmp(s,&saved,sizeof(saved)) && !stream_prints);
    /* Invalid metadata must not authorize reading a claimed oversized buffer. */
    init(1);uint8_t tiny=9;info.length=AUDIO_MAX_SDU+1;
    received(NULL,endpoint.rx,&tiny,&info);
    assert(endpoint.bad_samples[0].reason==BAD_LENGTH && !endpoint.bad_samples[0].copied);
    init(1);info.length=1;received(NULL,endpoint.rx,&tiny,&info);
    assert(endpoint.bad_samples[0].copied==1 && endpoint.bad_samples[0].edge==1 && endpoint.bad_samples[0].first[0]==9);
    init(1);info.length=320;info.status=AUDIO_RX_VALID;
    received(NULL,endpoint.rx,NULL,&info);
    assert(endpoint.bad_samples[0].reason==BAD_LENGTH && !endpoint.bad_samples[0].copied);
    init(1);info.length=320;audio_stream_handle stale=endpoint.rx;++stale.generation;
    received(NULL,stale,bytes,&info);assert(endpoint.bad_samples[0].reason==BAD_IDENTITY);
    init(1);info.status=AUDIO_RX_LOST;
    received(NULL,endpoint.rx,NULL,&info);assert(endpoint.bad_samples[0].reason==BAD_STATUS);
    init(1);irq=1;received(NULL,endpoint.rx,bytes,&info);irq=0;
    assert(!endpoint.bad_samples[0].reason && endpoint.irq==1);
    init(1);consumed(NULL,&tiny,1,18,clock_us,1);
    assert(endpoint.bad_samples[1].reason==BAD_ZERO && endpoint.zero==1 && !stream_prints);
}
static void compact_endpoint_patterns(void)
{
    /* Internal verifier/producer fixtures only; public CONFIGURE does NOT
     * accept these formats and no transport/callback is injected here. */
    static uint8_t pcm[2880],legacy[AUDIO_MAX_SDU];
    const audio_pcm_format formats[]={{48000,10000,1440,24,1,1,1},
        {48000,5000,1440,24,2,1,1},{48000,2500,720,24,2,1,1}};
    init(1);
    assert(source_pcm_frame(123)==AUDIO_OK);
    assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(1)+UINT64_C(123)*(endpoint.format.sdu_bytes/2u),
        legacy,endpoint.format.sdu_bytes)==AUDIO_OK);
    assert(!memcmp(legacy,endpoint_pcm,endpoint.format.sdu_bytes));
    for(size_t n=0;n<sizeof(formats)/sizeof(*formats);n++) {
        init(1);endpoint.format=formats[n];audio_pcm_layout layout;
        assert(audio_pcm_measure_layout(&endpoint.format,&layout)==AUDIO_OK);
        uint32_t mask;assert(audio_pcm_ramp_frame_mask(&endpoint.format,&mask)==AUDIO_OK);
        const uint32_t frames[]={0,1,65535,65536,70000};
        for(size_t i=0;i<sizeof(frames)/sizeof(*frames);i++) {
            uint64_t first=offset(2)+(uint64_t)frames[i]*layout.samples_per_channel;
            assert(audio_pcm_generate_frame(&endpoint.format,AUDIO_PCM_RAMP,0,first,pcm,sizeof(pcm))==AUDIO_OK);
            uint32_t frame=99;assert(validate(pcm,endpoint.format.sdu_bytes,&frame) && frame==frames[i]);
            assert(ramp_observe(frame)==0 && endpoint.ramp_high==frame);
            assert(ramp_observe(frame)==1);
            pcm[endpoint.format.sdu_bytes-1]^=1;
            assert(!validate(pcm,endpoint.format.sdu_bytes,&frame));pcm[endpoint.format.sdu_bytes-1]^=1;
        }
        endpoint.ramp_valid=0;assert(ramp_observe(mask-1u)==0 && ramp_observe(mask)==0 && ramp_observe(0)==0);
        assert(ramp_observe(mask)==1 && ramp_observe(1)==0);
        memset(endpoint_pcm,0xa5,sizeof(endpoint_pcm));
        audio_result r=source_pcm_frame(70000);
        if(endpoint.format.sdu_bytes>AUDIO_MAX_SDU) {
            assert(r==AUDIO_E_QUEUE_FULL);
            for(size_t i=0;i<sizeof(endpoint_pcm);i++)assert(endpoint_pcm[i]==0xa5);
        } else {
            assert(r==AUDIO_OK);uint32_t frame=0;
            assert(audio_pcm_ramp_identify(&endpoint.format,offset(1),endpoint_pcm,endpoint.format.sdu_bytes,&frame)==AUDIO_OK && frame==70000);
        }
    }
}
static void actual_generation_observation(void)
{
    init(1);uint64_t planned=endpoint.origin;
    clock_us=planned+1000;generation_delay=250;
    assert(audio_pcm_endpoint_poll()==0 && endpoint.submitted==1);
    generation_delay=0;
    assert(endpoint.source_samples[0].scheduled==planned &&
        endpoint.source_samples[0].generated==planned+1250 &&
        endpoint.source_samples[0].before==planned+1250);
    assert(core.tx[0].generated_us==planned+1250 && core.tx[0].deadline_us==planned+100000);
    assert(audio_poll(&core)==AUDIO_OK);
}
static void expired_generation_is_not_an_api_argument_error(void)
{
    init(1);uint64_t planned=endpoint.origin;clock_us=planned;
    generation_delay=100000;
    assert(audio_pcm_endpoint_poll()==AUDIO_E_TIMEOUT);
    generation_delay=0;
    assert(endpoint.source_run.generated==1 && endpoint.source_run.last_us==planned+100000 &&
        endpoint.reject_expired==1 && endpoint.rejected==1 && !endpoint.submitted &&
        !core.stats.tx_used && core.stats.credits==2 && !transmissions && !deadline_active);
}
static void collect_before_generation_gate(void)
{
    init(1);unsigned before=transmissions;uint32_t next=endpoint.next;
    collect_stops=1;
    assert(audio_pcm_endpoint_poll()==0 && endpoint.phase==WAIT_STOP && endpoint.next==next &&
        !endpoint.submitted && !endpoint.source_attempts && transmissions==before && !deadline_active);
    assert(endpoint.source_stop_gates==1 && audio_get_state(&core)==AUDIO_STOPPING);
    init(1);next=endpoint.next;collect_error=AUDIO_E_STALE;
    assert(audio_pcm_endpoint_poll()==AUDIO_E_STALE && endpoint.credit_errors==1 && endpoint.next==next &&
        !endpoint.submitted && !endpoint.source_attempts);
}
static void actual_source_run_observations(void)
{
    init(1);uint64_t origin=endpoint.origin;generation_delay=300;
    assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
    assert(endpoint.source_run.generated==1 && endpoint.source_run.first_us==origin+300);
    clock_us=origin+20000;
    assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
    generation_delay=0;
    assert(endpoint.source_run.generated==2 && endpoint.source_run.last_index==2 &&
        endpoint.source_run.last_us==origin+20300 && endpoint.skipped==1 && !endpoint.source_run.clock_errors);
    assert(audio_pcm_endpoint_request_stop(clock_us)==AUDIO_OK && endpoint.source_run.stop_kind==3 &&
        endpoint.source_run.stop_observed_us==clock_us);
    assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
    assert(endpoint.source_run.generated==2 && !core.stats.tx_used && core.stats.credits==2);
    /* Repeated close cannot extend the observed source-active interval. */
    uint64_t closed=endpoint.source_run.stop_observed_us;clock_us+=1000;source_run_closed(4);
    assert(endpoint.source_run.stop_observed_us==closed && endpoint.source_run.stop_kind==3);
}
int main(void)
{
    compact_endpoint_patterns();
    bounded_bad_pcm();
    rx_before_local_source(1);rx_before_local_source(2);
    report_capacity();
    initial_source_alignment();
    source_alignment_query_bracket();
    actual_generation_observation();
    expired_generation_is_not_an_api_argument_error();
    collect_before_generation_gate();actual_source_run_observations();
    init_for_parent(1,7); /* failed attempts before first public Host attachment */
    inject(0,0,0);assert(audio_pcm_endpoint_received_frames(7)==1);
    assert(audio_pcm_endpoint_received_frames(1)==0 && endpoint.session==1);
    assert(audio_pcm_endpoint_attach(7)==AUDIO_E_STATE); /* no running reassignment */
    application_stop(1);application_stop(2);
    fault_rearm_endpoint(1);fault_rearm_endpoint(2);
    peer_stop_closes_source(1);peer_stop_closes_source(2);
    full_lifecycle(1);full_lifecycle(2);backpressure_and_starvation();validation_and_zero_fill();bounded_source_observations();bounded_sync_capture();
    for(unsigned op=0;op<6;op++)assert(checkpoints[op][1]);
    assert(checkpoints[6][1]);
    puts("public PCM endpoint Host models PASS; RF not tested");return 0;
}
