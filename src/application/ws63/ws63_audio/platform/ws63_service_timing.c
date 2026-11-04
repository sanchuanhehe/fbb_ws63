#include "ws63_service_timing.h"
#include "ws63_native_llcp.h"
#include "tcxo.h"
/* Explicit offset-only diagnostic model. Bounds are conditional and MUST NOT
 * set physical_bound_verified, calibrated time quality or AUTO proof bits. */
static const audio_radio_task_limits limits={1000000u,0,0,1};
audio_result ws63_service_timing_project(ws63_service_timing *s,uint16_t acb,uint32_t generation,audio_radio_instant target)
{
    if(!s)return AUDIO_E_ARGUMENT;
    if(s->busy)return AUDIO_E_CONTEXT;
    s->busy=1;
    audio_result r=ws63_native_llcp_task_clock(acb,generation,&s->clock);
    if(r==AUDIO_OK)r=audio_radio_task_project(&s->clock,generation,s->clock.after_us,target,&limits,&s->projected);
    if(r==AUDIO_OK)++s->rx_mapped;else ++s->clock_errors;
    s->busy=0;return r;
}
audio_result ws63_service_timing_submit(ws63_service_timing *s,uint16_t acb,uint16_t handle,
    uint32_t generation,const audio_iob_wire *w,unsigned first,uint32_t stream,uint32_t ticket,
    const uint8_t *data,uint16_t n,uint64_t generated,uint64_t deadline)
{
    if(!s || !w)return AUDIO_E_ARGUMENT;
    if(s->busy)return AUDIO_E_CONTEXT;
    s->busy=1;++s->tx_attempts;
    ws63_native_tx_group_reference current;
    audio_result r=ws63_native_tx_current_group(handle,generation,&current);
    if(r==AUDIO_OK && current.group_ticks!=w->group_interval)r=AUDIO_E_STALE;
    if(r==AUDIO_OK) {
        r=ws63_native_llcp_task_clock(acb,generation,&s->clock);
        if(r!=AUDIO_OK)++s->clock_errors;
    }
    uint64_t observed=uapi_tcxo_get_us();
    if(r==AUDIO_OK)r=audio_iob_collect_select(w,first,&s->clock,generation,observed,&limits,current.counter,1000u,&s->choice);
    if(r==AUDIO_OK) {
        ws63_native_tx_window window={s->choice.counter,s->choice.after_us,s->choice.through_us,1};
        r=ws63_native_tx_submit_window(handle,generation,ticket,data,n,stream,generated,deadline,&window);
    }
    if(r==AUDIO_OK) {
        ++s->tx_accepted;
        if(s->tx_used<4) {
            ws63_service_timing_sample *p=&s->tx[s->tx_used++];
            p->clock=s->clock;p->choice=s->choice;p->observed_us=observed;p->ticket=ticket;p->stream_generation=stream;
            p->current_counter=current.counter;
        }
    } else ++s->tx_rejected;
    s->busy=0;return r;
}
audio_result ws63_service_timing_origin(ws63_service_timing *s,uint16_t acb,uint16_t handle,
    uint32_t generation,const audio_iob_wire *w,unsigned first,uint64_t *origin,uint64_t *producer)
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
        r=audio_iob_collect_at(w,first,&s->clock,generation,now,&limits,current.counter+i,1000u,&s->choice);
        if(r!=AUDIO_OK)break;
        if(s->choice.after_us>UINT64_MAX-2000u){r=AUDIO_E_DATA;break;}
        uint64_t due=s->choice.after_us+2000u;
        if(due<=now || due-now<1000u)continue;
        uint32_t period=first?w->first_period_us:w->second_period_us;
        if(due>s->choice.through_us || due-now>(uint64_t)period*3u/2u)continue;
        *origin=due;*producer=current.producer_us;found=1;
        if(!s->origin_valid) {
            s->origin.clock=s->clock;s->origin.choice=s->choice;s->origin.observed_us=now;
            s->origin.current_counter=current.counter;s->origin.ticket=0;
            s->origin.stream_generation=s->source_generation;s->origin_valid=1;
        }
        break;
    }
    if(r==AUDIO_OK && !found)r=AUDIO_E_BUSY;
    s->busy=0;return r;
}
