/* Actual endpoint/core + actual source-origin planner; Controller/timer,
 * backend transport/retirement and observation sampler remain fixtures. */
#define main retained_endpoint_models
#include "test_pcm_endpoint.c"
#undef main
#include "ws63_service_timing.h"
#include "ws63_native_llcp.h"
static ws63_service_timing source_timing;
static audio_iob_wire source_wire;
static unsigned source_scopes,source_marks,source_overruns;
static uint64_t receive_due;
#ifdef WS63_AUDIO_PCM_RETIRED_PACING
#include "los_task.h"
static unsigned pace_waits, pacing_probe, delay_failed;

uint32_t LOS_TaskDelay(uint32_t ticks)
{
    assert(ticks==2 && !irq && task_id==15);
    if(!pacing_probe) {
        assert(endpoint.phase==DONE && audio_get_state(&core)==AUDIO_DISCONNECTED &&
            endpoint.report_captured && !deadline_active && fault_source_parent_ready==AUDIO_OK);
    }
    ++pace_waits;
    if(delay_failed)return 1;
    clock_us+=20000;
    return LOS_OK;
}

static void test_pacing(void)
{
    pacing_probe=1;clock_us=1000000;
    assert(!ws63_retired_output_begin(0));
    irq=1;assert(!ws63_retired_output_begin(1));irq=0;
    assert(ws63_retired_output_begin(1) && !ws63_retired_output_begin(2));
    task_id=5;ws63_retired_output_after("foreign\n");ws63_retired_output_end();task_id=15;
    irq=1;ws63_retired_output_after("interrupt\n");irq=0;
    ws63_retired_output_after("unfinished section");
    for(unsigned i=0;i<3;i++)ws63_retired_output_after("line\n");
    assert(!pace_waits);
    ws63_retired_output_after("line\n");assert(pace_waits==1);
    clock_us+=40000;ws63_retired_output_after("slow line\n");assert(pace_waits==2);
    delay_failed=1;
    for(unsigned i=0;i<4;i++)ws63_retired_output_after("line\n");
    assert(pace_waits==3);
    ws63_retired_output_end();
    clock_us+=50000;ws63_retired_output_after("no owner\n");assert(pace_waits==3);
    delay_failed=pacing_probe=0;
}
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
static unsigned held_passes,held_stop;
void ws63_native_deadline_get_source_stats(ws63_native_deadline_stats *s)
{ memset(s,0,sizeof(*s)); }
audio_result audio_service_session_body_held_rx(uint32_t generation)
{
    assert(generation==core.generation && !irq && endpoint.busy && clock_us>=receive_due && receive_due);
    ++held_passes;receive_due=0;
    if(held_stop)assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
    return AUDIO_OK;
}
#endif
audio_result audio_ws63_host_next_receive(uint32_t generation,uint64_t *out)
{assert(generation==core.generation && out && !irq);if(!receive_due)return AUDIO_E_BUSY;*out=receive_due;return AUDIO_OK;}
audio_result ws63_native_work_source_scope(uint32_t parent,uint32_t generation,uint32_t budget)
{assert(parent==attached_parent && generation==core.generation && budget==3000 && !irq);++source_scopes;source_timing.source_generation=generation;return AUDIO_OK;}
audio_result ws63_native_work_source_mark(uint32_t parent,uint32_t generation,uint32_t index,uint32_t ticket,
    uint64_t due,uint64_t generated,audio_result result)
{
    assert(parent==attached_parent && generation==core.generation && generated>=due && !irq);
    assert(result==AUDIO_OK && ticket && index+1u==endpoint.next);++source_marks;
    if(generated-due>3000)++source_overruns;
    return AUDIO_OK;
}
audio_result ws63_native_tx_current_group(uint16_t handle,uint32_t parent,ws63_native_tx_group_reference *out)
{
    assert(handle==3 && parent==attached_parent && out && clock_us>=1000000);
    *out=(ws63_native_tx_group_reference){(clock_us-1000000u)/10000u+1u,clock_us-1u,80};return AUDIO_OK;
}
audio_result ws63_native_llcp_task_clock(uint16_t acb,uint32_t parent,audio_radio_task_sample *out)
{
    assert(!acb && parent==attached_parent && out && !irq);
    uint32_t tick=(uint32_t)(clock_us/125u);
    *out=(audio_radio_task_sample){.reference={.generation=parent,.sequence=1,.remote_tick=tick,.local_tick=tick,
        .observed_us=clock_us,.interval_ticks=80},.local_tick=tick,.remote={tick,(uint16_t)(clock_us%125u)},
        .before_us=clock_us,.after_us=clock_us};return AUDIO_OK;
}
audio_result ws63_native_tx_submit_window(uint16_t h,uint32_t p,uint32_t t,const uint8_t *d,uint16_t n,
    uint32_t g,uint64_t generated,uint64_t deadline,const ws63_native_tx_window *w)
{(void)h;(void)p;(void)t;(void)d;(void)n;(void)g;(void)generated;(void)deadline;(void)w;assert(0);return AUDIO_E_STATE;}
static audio_result actual_origin(uint32_t generation,uint64_t *origin,uint64_t *producer)
{
    assert(generation==core.generation);
    return ws63_service_timing_origin(&source_timing,0,3,attached_parent,&source_wire,endpoint.node==1,0,origin,producer);
}
int main(void)
{
#ifdef WS63_AUDIO_PCM_RETIRED_PACING
    test_pacing();
#endif
    for(unsigned node=1;node<=2;node++) {
        memset(&source_timing,0,sizeof(source_timing));receive_due=0;source_scopes=source_marks=source_overruns=0;
        audio_as_configuration ap[2];ap[0]=(audio_as_configuration){.present=7,.format=audio_pcm_16k(10000),
            .qos={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=60,.set_id=1,.group_id=1}};
        ap[1]=ap[0];assert(audio_ws63_pcm_proposal(ap,(uint8_t)(node-1u),0x123456,8000,&source_wire)==AUDIO_OK);
        periodic_origin_hook=actual_origin;init_for_parent(node,42u+node);uint64_t origin=endpoint.origin;
        assert(source_scopes==1 && source_timing.origin_valid && source_timing.source_budget.phase_us>=250 &&
            source_timing.source_budget.source_end_us<=source_timing.choice.through_us &&
            source_timing.source_budget.rx_ready_us<=source_timing.source_rx.earliest_us);
        generation_delay=500;
        for(unsigned frame=0;frame<6;frame++) {
            clock_us=origin+frame*10000u;assert(audio_poll(&core)==AUDIO_OK);
            assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK && transmissions==frame+1u);
            assert(endpoint.origin==origin && endpoint.source_run.last_us==origin+frame*10000u+500u);
        }
        assert(source_marks==6 && !source_overruns && !endpoint.skipped && !stream_prints);
        /* The source has armed its next absolute period. Only afterwards can
         * the owner's flush admit a peer SDU with an EARLIER delivery target.
         * This is the same real endpoint/minimum selector, not arrival+period.
         * RX availability/Controller and the timer remain explicit fixtures. */
        assert(deadline_due==origin+60000u);
        receive_due=clock_us+1000u;
#ifdef WS63_AUDIO_PCM_POST_FLUSH_REARM
        assert(audio_pcm_endpoint_rearm_after_flush(attached_parent)==AUDIO_OK);
#endif
        assert(deadline_due==receive_due && transmissions==6 && endpoint.origin==origin && endpoint.next==6);
#ifdef WS63_AUDIO_PCM_CHANNEL_TAIL_RX
        /* The channel traversal saw a future target. By the boundary before
         * public core it is due. No source or timer changes in this pass. */
        unsigned attempted=99,held_initial=held_passes,arms_initial=deadline_at_calls;
        clock_us=receive_due-13u;
        assert(audio_pcm_endpoint_service_channel_tail(attached_parent,&attempted)==AUDIO_OK && !attempted);
        clock_us=receive_due+258u;
        assert(audio_pcm_endpoint_service_channel_tail(attached_parent+1u,&attempted)==AUDIO_E_STALE && !attempted);
        irq=1;
        assert(audio_pcm_endpoint_service_channel_tail(attached_parent,&attempted)==AUDIO_E_CONTEXT && !attempted);
        irq=0;
        endpoint.stop_requested=1;
        assert(audio_pcm_endpoint_service_channel_tail(attached_parent,&attempted)==AUDIO_OK && !attempted);
        endpoint.stop_requested=0;
        assert(audio_pcm_endpoint_service_channel_tail(attached_parent,&attempted)==AUDIO_OK && attempted==1);
        assert(audio_pcm_endpoint_service_channel_tail(attached_parent,&attempted)==AUDIO_OK && !attempted);
        assert(!receive_due && held_passes==held_initial+1 && deadline_at_calls==arms_initial &&
            transmissions==6 && endpoint.origin==origin && endpoint.next==6);
        receive_due=clock_us+1000u;
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        unsigned held_before=held_passes;
        clock_us=receive_due; /* After flush, before the existing wake is selected. */
        assert(audio_pcm_endpoint_rearm_after_flush(attached_parent)==AUDIO_OK);
        assert(held_passes==held_before+1 && !receive_due &&
            deadline_due==origin+60000u && transmissions==6 && endpoint.next==6);
        receive_due=clock_us+1000u;
        assert(audio_pcm_endpoint_rearm_after_flush(attached_parent)==AUDIO_OK && deadline_due==receive_due);
#endif
        unsigned arms=deadline_at_calls;
        irq=1;assert(audio_pcm_endpoint_rearm_after_flush(attached_parent)==AUDIO_E_CONTEXT);irq=0;
        task_id=42;assert(audio_pcm_endpoint_rearm_after_flush(attached_parent)==AUDIO_E_CONTEXT);task_id=15;
        endpoint.callback_depth=1;assert(audio_pcm_endpoint_rearm_after_flush(attached_parent)==AUDIO_E_CONTEXT);endpoint.callback_depth=0;
        endpoint.busy=1;assert(audio_pcm_endpoint_rearm_after_flush(attached_parent)==AUDIO_E_CONTEXT);endpoint.busy=0;
        assert(audio_pcm_endpoint_rearm_after_flush(attached_parent+1u)==AUDIO_E_STALE && deadline_at_calls==arms);
        deadline_at_result=AUDIO_E_RESOURCE;
        assert(audio_pcm_endpoint_rearm_after_flush(attached_parent)==AUDIO_E_RESOURCE && deadline_due==receive_due);
        deadline_at_result=AUDIO_OK;
        uint64_t saved_origin=endpoint.origin;endpoint.origin=UINT64_MAX;
        assert(audio_pcm_endpoint_rearm_after_flush(attached_parent)==AUDIO_E_DATA && deadline_at_calls==arms+1u);
        endpoint.origin=saved_origin;
        receive_due=0;
        for(unsigned i=0;i<4;i++)assert(endpoint.source_samples[i].scheduled==origin+i*10000u &&
            endpoint.source_samples[i].generated==origin+i*10000u+500u && endpoint.source_samples[i].deadline==origin+i*10000u+100000u);
        receive_due=clock_us+1000;assert(audio_pcm_endpoint_poll()==0 && deadline_due==receive_due && transmissions==6);receive_due=0;
        clock_us=origin+85000;assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK &&
            endpoint.skipped==2 && endpoint.source_run.last_index==8 && endpoint.origin==origin && source_overruns==1);
        assert(deadline_due==origin+90000); /* never actual-arrival+period */
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
        held_stop=1;receive_due=clock_us;
        assert(audio_pcm_endpoint_rearm_after_flush(attached_parent)==AUDIO_OK && core.state==AUDIO_STOPPING);
        assert(!deadline_active && held_passes==held_before+2 && !receive_due);
        held_stop=0;
#endif
        assert(audio_pcm_endpoint_request_stop(clock_us)==AUDIO_OK && audio_pcm_endpoint_poll()==0 && poll_stop_tail()==AUDIO_OK);
        assert(endpoint.phase==(node==1?RELEASE:WAIT_RELEASE));
        arms=deadline_at_calls;
        assert(audio_pcm_endpoint_rearm_after_flush(attached_parent)==AUDIO_OK && deadline_at_calls==arms);
        if(node==1)assert(audio_pcm_endpoint_poll()==0);else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
        assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==1 && !deadline_active && !core.stats.tx_used && core.stats.credits==2);
        assert(endpoint.source_run.stop_kind==3 && source_marks==7);
#ifdef WS63_AUDIO_PCM_RETIRED_PACING
        unsigned waits_before=pace_waits;
#endif
        assert(audio_pcm_endpoint_reports_flush()==AUDIO_E_BUSY); /* parent not yet retired */
#ifdef WS63_AUDIO_PCM_RETIRED_PACING
        assert(pace_waits==waits_before);
#endif
        fault_source_parent_ready=AUDIO_OK;
        audio_result flushed=AUDIO_E_BUSY;
        for(unsigned i=0;flushed==AUDIO_E_BUSY && i<WS63_CONTROL_JOURNAL_CAPACITY+2u;i++)flushed=audio_pcm_endpoint_reports_flush();
        assert(flushed==AUDIO_OK);
#ifdef WS63_AUDIO_PCM_RETIRED_PACING
        assert(pace_waits>waits_before && !retired_reports.used);
        waits_before=pace_waits;
        assert(audio_pcm_endpoint_reports_flush()==AUDIO_OK && pace_waits==waits_before);
#endif
        generation_delay=0;
        printf("ACTUAL_PERIODIC_ENDPOINT node=%u source=7 skipped=2 observed_late_job=1 absolute_axis=1 retired_report=1; origin planner actual C, timer/transport/sampler fixtures, no RF proof\n",node);
        memset(&source_timing,0,sizeof(source_timing));receive_due=0;
        source_scopes=source_marks=source_overruns=0;
        /* This case isolates the actual core/endpoint fault export gates.
         * Origin/Controller retirement use the existing endpoint fixtures. */
        periodic_origin_hook=NULL;
        fault_rearm_endpoint(node);
        periodic_origin_hook=actual_origin;
        printf("ACTUAL_BODY_FAULT_ENDPOINT node=%u callback=1 frozen=1 gated=1 once=1 no_RF=1\n",node);
    }
    return 0;
}
