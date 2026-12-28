#include "ws63_native_channel.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <string.h>

extern void *evt_task_comm_env_get(uint16_t);
extern void *lm_comm_get_desc_env(uint16_t);
static int context(const ws63_native_channel *c)
{ return c && !osal_in_interrupt() && (!c->generation || c->task==osal_get_current_tid()); }
static audio_result failed(ws63_native_channel *c,audio_result r)
{
    if(c->fault==AUDIO_OK)c->fault=r;
    c->state=WS63_CHANNEL_FAULTED;
    /* Before construction, a negotiated peer may already own its radio event.
     * A local empty struct is not proof that the peer procedure was cancelled. */
    if(!c->owned)c->needs_parent_close=1;
    return c->fault;
}
/* All inputs have passed translation. Keep the aggregate construction frame
 * out of the validation chain; the Host caller/poll guard still owns c. */
static __attribute__((noinline)) void commit_open(ws63_native_channel *c,uint32_t epoch,
    const audio_iob_wire *w,const ws63_iob_parent *p,uint64_t now,const ws63_native_iob_start_plan *plan)
{
    *c=(ws63_native_channel){.crypto_epoch=plan->config.crypto_epoch,.state=WS63_CHANNEL_OPENING,.task=osal_get_current_tid(),
        .generation=p->reference.generation,.epoch=epoch,.acb=p->acb,.handle=UINT16_MAX,
        .deadline_us=now+1500000u,.origin_group=0,.wire=*w,.parent=*p,.plan=*plan};
}
static audio_result open_owned(ws63_native_channel *c,uint32_t epoch,const audio_iob_wire *w,const ws63_iob_parent *p,uint32_t crypto_epoch)
{
    if(!context(c) || c->polling)return AUDIO_E_CONTEXT;
    if(!w || !p || !p->reference.generation || !epoch)return AUDIO_E_ARGUMENT;
    if(c->state!=WS63_CHANNEL_EMPTY && c->state!=WS63_CHANNEL_CLOSED)return AUDIO_E_BUSY;
    if(epoch<=c->epoch)return AUDIO_E_STALE;
    uint64_t now=uapi_tcxo_get_us();
    if(now>UINT64_MAX-2000000u)return AUDIO_E_ARGUMENT;
    ws63_native_iob_start_plan plan;
    audio_result r;
#ifdef WS63_AUDIO_PCM_SECURE
    r=ws63_native_iob_translate_owned(w,p,now,crypto_epoch,&plan);
#else
    if(crypto_epoch)return AUDIO_E_UNSUPPORTED;
    r=ws63_native_iob_translate(w,p,now,&plan);
#endif
    if(r!=AUDIO_OK)return r;
    commit_open(c,epoch,w,p,now,&plan);
    return AUDIO_OK;
}
audio_result ws63_native_channel_open(ws63_native_channel *c,uint32_t epoch,const audio_iob_wire *w,const ws63_iob_parent *p)
{ return open_owned(c,epoch,w,p,0); }
audio_result ws63_native_channel_open_secure(ws63_native_channel *c,uint32_t epoch,const audio_iob_wire *w,const ws63_iob_parent *p)
{ return open_owned(c,epoch,w,p,epoch); }
audio_result ws63_native_channel_close(ws63_native_channel *c,uint32_t epoch,uint8_t reason,int signal_peer)
{
    if(!context(c))return AUDIO_E_CONTEXT;
    if(!epoch || epoch!=c->epoch)return AUDIO_E_STALE;
    if(signal_peer!=0 && signal_peer!=1)return AUDIO_E_ARGUMENT;
    if(c->state==WS63_CHANNEL_EMPTY || c->state==WS63_CHANNEL_CLOSED)return AUDIO_E_STATE;
    if(c->stop_requested)return AUDIO_E_BUSY;
    uint64_t now=uapi_tcxo_get_us();if(now>UINT64_MAX-2000000u)return AUDIO_E_ARGUMENT;
    c->stop_requested=1;c->reason=reason;c->signal_peer=(uint8_t)signal_peer;
    c->deadline_us=now+2000000u;
    if(!c->owned)return failed(c,AUDIO_E_CANCELLED);
    if(c->fault==AUDIO_OK)c->state=WS63_CHANNEL_STOPPING;
    return AUDIO_OK;
}
static audio_result ws63_native_channel_work(ws63_native_channel *c,uint64_t now,int control_only)
{
    if(c->state==WS63_CHANNEL_EMPTY)return AUDIO_E_STATE;
    if(c->state==WS63_CHANNEL_CLOSED)return AUDIO_OK;
    if(c->owned && (c->stop_requested || c->state==WS63_CHANNEL_ACQUIRING) && now>=c->deadline_us)
        (void)failed(c,AUDIO_E_TIMEOUT); /* latch before accepting late cleanup */
    if(c->state==WS63_CHANNEL_OPENING) {
        if(now>=c->deadline_us)return failed(c,AUDIO_E_TIMEOUT);
        ws63_iob_parent current;
        audio_result r=ws63_native_llcp_parent(c->acb,c->generation,&current);
        if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE)return AUDIO_E_BUSY;
        if(r!=AUDIO_OK)return failed(c,r);
        /* Capture can refresh observed_us after work's entry clock. Use a
         * subsequent local sample for validation, without extending OPEN's
         * original absolute deadline or accepting genuinely future time. */
        c->preflight.entered_us=now;
        now=uapi_tcxo_get_us();
        c->preflight.observed_us=current.reference.observed_us;
        c->preflight.sampled_us=now;
        c->preflight.reference=current.reference.sequence;
        if(c->preflight.checks!=UINT32_MAX)++c->preflight.checks;
        if(now>=c->deadline_us) {
            c->preflight.result=AUDIO_E_TIMEOUT;
            return failed(c,AUDIO_E_TIMEOUT);
        }
        /* The same parent identity must survive request/execution. A new map
         * is selected against the complete first reservation, never merely
         * copied from this snapshot. One workspace reaches publication. */
        if(current.reference.role!=c->parent.reference.role || current.address_type!=c->parent.address_type ||
            memcmp(current.peer,c->parent.peer,6)) {
            c->preflight.result=AUDIO_E_STALE;
            return failed(c,AUDIO_E_STALE);
        }
#ifdef WS63_AUDIO_VENDOR_INSTALL
        /* A new capture may return BUSY. Never rebuild from a reference
         * older than the one which invalidated the first projection. */
        if(c->refresh.entered_us && current.reference.sequence<c->first_failed_start.current_reference)
            return failed(c,AUDIO_E_STALE);
#endif
        c->parent=current;
        r=ws63_native_iob_start_into(&c->wire,&current,c->crypto_epoch,&c->plan,&c->build);
        c->preflight.result=r;
        const ws63_native_iob_build *b=&c->build;
#ifdef WS63_AUDIO_VENDOR_INSTALL
        /* A publication guard can reject and unwind before any child key is
         * consumed. Preserve the original result even if a later translation
         * sees an already-past instant. Parent acquisition BUSY is not a start. */
        if(r!=AUDIO_OK && !c->first_failed_start.attempt) {
            const ws63_iob_publication_observation *o=&b->publication;
            c->first_failed_start=(ws63_open_first_attempt){
                .sampled_us=now,.attempt=c->preflight.checks,.reference=current.reference.sequence,
                .remote_tick=current.reference.remote_tick,.current_reference=o->current_reference,
                .checks=o->checks,.anchor=o->anchor,.clock=o->clock,.lead=o->lead,
                .native_status=b->native_status,.result=r,.admission=b->admission,.handle=b->handle,
                .prechecked=(uint8_t)(b->precheck.expected_reference!=0),.precheck_reason=b->precheck.reason,
                .stage=(uint8_t)o->stage,.reason=o->reason,.published=o->published,
                .installed=b->installed,.scheduled=b->scheduler_called,
                .retained=b->retained,.crypto_consumed=b->crypto_consumed};
        }
#endif
        /* The pinned constructor has unwound its native env/LM before it
         * reports retained0. A256-read CLOCK exhaustion before scheduling is
         * retryable ONLY after that retirement, without a consumed key/IV.
         * Never continue/reissue an MMIO request here or move the agreed wire
         * instant. The next task poll rebuilds and rechecks the whole plan. */
        if(r==AUDIO_E_TIMEOUT && !c->crypto_epoch && b->generation==c->generation && b->native_status!=0 &&
           b->admission==AUDIO_E_TIMEOUT && b->installed && !b->scheduler_called &&
           !b->retained && !b->crypto_consumed && b->handle!=UINT16_MAX && b->handle!=c->acb &&
           b->precheck.result==AUDIO_OK && b->publication.checks==1 &&
           b->publication.stage==WS63_PUBLISH_CLOCK && b->publication.reason==WS63_REFERENCE_OK &&
           !b->publication.published) {
            if(c->stop_requested)return failed(c,AUDIO_E_CANCELLED);
            uint64_t ended=uapi_tcxo_get_us();
            if(!ended || ended<c->preflight.sampled_us)return failed(c,AUDIO_E_DATA);
            if(ended>=c->deadline_us)return failed(c,AUDIO_E_TIMEOUT);
            ws63_channel_clock_retry *q=&c->clock_retry;
            if(q->count==UINT32_MAX)return failed(c,AUDIO_E_RESOURCE);
            if(!q->count)*q=(ws63_channel_clock_retry){.first_us=ended,.deadline_us=c->deadline_us,
                .reference=b->publication.current_reference,.handle=b->handle,
                .stage=(uint8_t)b->publication.stage,.published=b->publication.published,.result=r,.native_status=b->native_status};
            ++q->count;q->last_us=ended;
            return AUDIO_E_BUSY;
        }
        /* Pure plan validation precedes an accepted parent/map transaction.
         * Do not turn an invalid/future reference into a map-wait retry. */
        if(r==AUDIO_E_STALE && !c->build.generation && !c->build.retained)return failed(c,r);
        if((r==AUDIO_E_BUSY || r==AUDIO_E_STALE) && !c->build.retained) {
            if(!c->build.crypto_consumed) {
                if(c->build.precheck.result==AUDIO_E_STALE && c->build.precheck.reason &&
                   c->build.precheck.reason!=WS63_REFERENCE_FIRST_MAP) {
                    if(c->reference_retries==UINT32_MAX)return failed(c,AUDIO_E_RESOURCE);
                    if(!c->reference_retries)c->first_reference_retry=c->build.precheck;
                    ++c->reference_retries;
                }
                return AUDIO_E_BUSY;
            }
            /* Resources may be gone while this negotiated key/IV identity is
             * irrevocably burned. BUSY cannot signal another local retry;
             * retain the original cause in build.admission, close the parent
             * and require a new protocol transaction rather than reinstall. */
            return failed(c,r==AUDIO_E_BUSY?AUDIO_E_STATE:r);
        }
        if(c->build.retained || r==AUDIO_OK) {
            c->owned=1;c->handle=c->build.handle;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
            /* start_into has completed the real translated/map-bound plan.
             * No freeze on a pre-publication retry; no live-map substitution. */
            c->initial_plan.wire=c->wire;
            c->initial_plan.installation=c->build.map_installation;
            c->initial_plan.reservation_ticks=c->plan.config.reservation_ticks;
            memcpy(c->initial_plan.sed_map,c->plan.config.sed_map,10);
            c->initial_plan.captured=1;
#endif
        }
        if(r!=AUDIO_OK)return failed(c,r);
        c->state=WS63_CHANNEL_ACQUIRING;
    }
    if(!c->owned)return c->fault==AUDIO_OK?AUDIO_E_BUSY:c->fault;
#if defined(WS63_AUDIO_PCM_DUE_PRIORITY) || defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
    if(control_only)(void)ws63_native_iob_poll_budget(0);
    else
#else
    (void)control_only;
#endif
    (void)ws63_native_iob_poll();
    uint8_t terminal=0;
    /* Terminal receipt and env absence describe one native lifetime. A peer
     * terminate/ACK may otherwise retire the env after the getter unlocks,
     * making an old terminal=0 falsely look like unacknowledged teardown.
     * The getter nests IRQ exclusion; only bounded reads belong here. */
    unsigned key=osal_irq_lock();
    audio_result terminal_result=ws63_native_iob_terminal(c->handle,c->generation,&terminal);
    int native_gone=!evt_task_comm_env_get(c->handle) && !lm_comm_get_desc_env(c->handle);
    osal_irq_restore(key);
    if(terminal_result!=AUDIO_OK)(void)failed(c,terminal_result);
    if(native_gone) {
        if((!c->stop_requested && !(terminal&1u)) ||
           (c->stop_requested && c->signal_peer && ws63_native_llcp_parent_alive(c->acb,c->generation) && !(terminal&2u)))
            (void)failed(c,AUDIO_E_CANCELLED);
        if(c->state==WS63_CHANNEL_ACQUIRING && !c->stop_requested)(void)failed(c,AUDIO_E_CANCELLED);
        if(!c->stop_requested) {
            /* Start a cleanup deadline BEFORE waiting for held scheduler/key
             * resources, including peer stop on a plaintext connection. */
            if(now>UINT64_MAX-2000000u)return failed(c,AUDIO_E_DATA);
            c->stop_requested=1;c->deadline_us=now+2000000u;
        }
        audio_result reaped=ws63_native_iob_reap_configured(c->handle,c->generation);
        if(reaped==AUDIO_E_BUSY)return c->fault==AUDIO_OK?AUDIO_E_BUSY:c->fault;
        if(reaped!=AUDIO_OK)return failed(c,reaped);
        c->native_retired=1;
        if(c->fault==AUDIO_OK)c->state=WS63_CHANNEL_STOPPING;
        audio_result r=ws63_native_iob_unbind(c->handle);
        if(r==AUDIO_OK) {
            c->owned=0;
            if(c->fault!=AUDIO_OK)return c->fault;
            c->state=WS63_CHANNEL_CLOSED;return AUDIO_OK;
        }
        if(r!=AUDIO_E_BUSY) { c->needs_parent_close=1;return failed(c,r); }
    } else if(c->stop_requested && !c->stop_submitted) {
        int signal=c->signal_peer && ws63_native_llcp_parent_alive(c->acb,c->generation);
        audio_result r=ws63_native_iob_stop(c->handle,c->generation,c->reason,signal);
        if(r==AUDIO_OK || r==AUDIO_E_BUSY)c->stop_submitted=1;
        else if(r!=AUDIO_E_RESOURCE && r!=AUDIO_E_NO_CREDIT) {
            c->needs_parent_close=1;return failed(c,r);
        }
    } else if(c->state==WS63_CHANNEL_ACQUIRING) {
        audio_result r=ws63_native_iob_observed(c->handle,c->generation,&c->observation);
        if(r==AUDIO_OK)c->state=WS63_CHANNEL_LINK_READY;
        else if(r!=AUDIO_E_BUSY)return failed(c,r);
    }
    if(c->fault!=AUDIO_OK)return c->fault;
    return c->state==WS63_CHANNEL_LINK_READY?AUDIO_OK:AUDIO_E_BUSY;
}
#ifdef WS63_AUDIO_VENDOR_INSTALL
/* Only the first FangGe T construction can use this fast path. The original
 * constructor has unwound before any scheduler publication or child identity
 * consumption. A change of sequence alone is insufficient. */
static int refreshable_projection(const ws63_native_channel *c)
{
    const ws63_native_iob_build *b=&c->build;
    const ws63_iob_publication_observation *o=&b->publication;
    const ws63_native_iob_config *cfg=&c->plan.config;
    return c->state==WS63_CHANNEL_OPENING && c->fault==AUDIO_OK && !c->owned &&
        !c->stop_requested && !c->needs_parent_close && c->preflight.checks==1 &&
        c->preflight.result==AUDIO_E_STALE && c->parent.reference.role==1 &&
#ifdef WS63_AUDIO_VENDOR_FT2
        cfg->phy_profile==WS63_IOB_PHY_FT2_2M_MCS6 && cfg->role==1 &&
#else
        cfg->phy_profile==WS63_IOB_PHY_GFSK2M && cfg->role==1 &&
#endif
        c->crypto_epoch && c->crypto_epoch==c->epoch && cfg->crypto_epoch==c->epoch &&
        b->generation==c->generation && b->native_status!=0 && b->admission==AUDIO_E_STALE &&
        b->installed && !b->scheduler_called && !b->retained && !b->crypto_consumed &&
        b->handle!=UINT16_MAX && b->handle!=c->acb && b->precheck.result==AUDIO_OK &&
        o->checks==1 && !o->published && o->stage==WS63_PUBLISH_REFERENCE &&
        o->reason==WS63_REFERENCE_MAPPING && o->expected_reference==c->preflight.reference &&
        o->current_reference>o->expected_reference &&
        (o->expected_coarse!=o->projected_coarse || o->expected_fine!=o->projected_fine);
}
#endif
audio_result ws63_native_channel_poll(ws63_native_channel *c)
{
    if(!context(c) || c->polling)return AUDIO_E_CONTEXT;
#ifdef WS63_AUDIO_VENDOR_INSTALL
    const int first=c->state==WS63_CHANNEL_OPENING && !c->preflight.checks;
#endif
    c->polling=1;
    audio_result r=ws63_native_channel_work(c,uapi_tcxo_get_us(),0);
#ifdef WS63_AUDIO_VENDOR_INSTALL
    if(first && r==AUDIO_E_BUSY && refreshable_projection(c)) {
        /* Do not wait a Host tick to reacquire the complete parent. The same
         * owner, wire instant, deadlines and all publication checks apply.
         * Never recurse, spin on BUSY, or nest two constructor frames. */
        uint64_t now=uapi_tcxo_get_us();
        if(!now || now<c->preflight.sampled_us)r=failed(c,AUDIO_E_DATA);
        else if(now>=c->deadline_us)r=failed(c,AUDIO_E_TIMEOUT);
        else {
            const ws63_iob_publication_observation *o=&c->build.publication;
            c->refresh.entered_us=now;
            c->refresh.expected_coarse=o->expected_coarse;
            c->refresh.projected_coarse=o->projected_coarse;
            c->refresh.expected_fine=o->expected_fine;
            c->refresh.projected_fine=o->projected_fine;
            r=ws63_native_channel_work(c,now,0);
            c->refresh.result=r;
            if(c->preflight.checks==2)c->refresh.reference=c->preflight.reference;
        }
    }
#endif
    c->polling=0;return r;
}
#if defined(WS63_AUDIO_PCM_DUE_PRIORITY) || defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
audio_result ws63_native_channel_poll_control(ws63_native_channel *c)
{
    if(!context(c) || c->polling)return AUDIO_E_CONTEXT;
    if(c->state!=WS63_CHANNEL_LINK_READY || !c->owned || c->stop_requested)return AUDIO_E_BUSY;
    c->polling=1;audio_result r=ws63_native_channel_work(c,uapi_tcxo_get_us(),1);c->polling=0;return r;
}
#endif
