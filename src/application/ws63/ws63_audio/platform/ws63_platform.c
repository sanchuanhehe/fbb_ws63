#include "audio_internal.h"
#include "soc_osal.h"
#include "tcxo.h"
#include "ws63_platform.h"
static audio_context instance;
#ifdef WS63_AUDIO_SERVICE_CHANNEL
#include "audio_session_backend.h"
#include "audio_service_session.h"
#include "ws63_native_work.h"
static audio_session_backend session;
static long host_task;
static uint8_t attached,service_enabled;
static void platform_notify_submit(void *unused)
{ (void)unused;ws63_native_work_notify_submission(); }
/* Caller holds the IRQ lock. Only a queued copy needs a handoff; occupied
 * slots can also be in flight or awaiting completion. */
static inline int submission_queued_locked(void)
{
    for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)if(instance.tx[i].state==1)return 1;
    return 0;
}
static audio_result platform_request(void *u,audio_operation op,uint32_t gen,uint32_t token,const audio_pcm_format *f)
{
    (void)u;
    if(!attached || host_task!=osal_get_current_tid() || osal_in_interrupt())return AUDIO_E_CONTEXT;
    return audio_session_backend_request(&session,op,gen,token,f);
}
static audio_result platform_transmit(void *u,uint32_t gen,uint32_t ticket,const uint8_t *p,uint16_t n,uint64_t deadline)
{
    (void)u;
    if(!attached || host_task!=osal_get_current_tid() || osal_in_interrupt()) {
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
        ws63_native_work_source_preclaim(gen,ticket,WS63_PRECLAIM_ABORT);
#endif
        return AUDIO_E_CONTEXT;
    }
    uint64_t generated=0;
    audio_result r=audio_backend_tx_origin(&instance,gen,ticket,&generated);
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
    ws63_native_work_source_preclaim(gen,ticket,r==AUDIO_OK?WS63_PRECLAIM_ORIGIN:WS63_PRECLAIM_ABORT);
#else
    if(r==AUDIO_OK)ws63_native_work_source_preclaim(gen,ticket,WS63_PRECLAIM_ORIGIN);
#endif
#endif
    return r!=AUDIO_OK?r:audio_session_backend_transmit_origin(&session,gen,ticket,p,n,generated,deadline);
}
#endif

static uint8_t initialized;
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
audio_result ws63_audio_source_dispatch(const audio_context *context,uint32_t generation,uint32_t ticket,uint64_t at)
{
    if(context!=&instance)return AUDIO_E_CONTEXT;
    return ws63_native_work_source_dispatch(generation,ticket,at);
}
#endif
static uintptr_t platform_lock(void *user) { (void)user; return osal_irq_lock(); }
static void platform_unlock(void *user, uintptr_t key) { (void)user; osal_irq_restore((unsigned int)key); }
static int platform_isr(void *user) { (void)user; return osal_in_interrupt(); }
static uint64_t platform_now(void *user) { (void)user; return uapi_tcxo_get_us(); }

const char *audio_ws63_backend_status(void)
{
#ifdef WS63_AUDIO_SERVICE_CHANNEL
    if(service_enabled) {
#ifdef WS63_AUDIO_PCM_SECURE
        return "EXPERIMENTAL security-required PCM backend; encrypted payload/MIC/RF acceptance unfinished";
#else
        return "EXPERIMENTAL plaintext PCM service backend; security/latency/full acceptance unfinished";
#endif
    }
#endif
    return "INCOMPLETE: PCM service / standard ISO SDU adapter / encrypted ISO not integrated; private control/PDU exercises only";
}

audio_result audio_ws63_init_policy(const audio_callbacks *cb,audio_security_policy policy,audio_context **ctx)
{
    /* SECURITY denotes enforced admission, not successful RF qualification.
     * The secure candidate has no plaintext fallback. The default required
     * policy remains unavailable in builds without that integration. */
    audio_backend b = {0};
    if (!cb || !ctx || (policy!=AUDIO_SECURITY_REQUIRED && policy!=AUDIO_SECURITY_PLAINTEXT_EXPERIMENT)) { return AUDIO_E_ARGUMENT; }
    if (osal_in_interrupt()) { return AUDIO_E_CONTEXT; }
#ifdef WS63_AUDIO_PCM_SECURE
    if(policy!=AUDIO_SECURITY_REQUIRED)return AUDIO_E_SECURITY;
#endif
#ifndef WS63_AUDIO_SERVICE_CHANNEL
    if(policy==AUDIO_SECURITY_PLAINTEXT_EXPERIMENT)return AUDIO_E_UNSUPPORTED;
#endif
    uintptr_t key=platform_lock(NULL);
    if (initialized) { platform_unlock(NULL,key); return AUDIO_E_STATE; }
    b.lock=platform_lock; b.unlock=platform_unlock; b.in_isr=platform_isr; b.now_us=platform_now;
#ifdef WS63_AUDIO_SERVICE_CHANNEL
#ifdef WS63_AUDIO_PCM_SECURE
    if(policy==AUDIO_SECURITY_REQUIRED) {
        b.capabilities=AUDIO_BACKEND_REQUIRED;
#else
    if(policy==AUDIO_SECURITY_PLAINTEXT_EXPERIMENT) {
        b.capabilities=(AUDIO_BACKEND_REQUIRED ^ AUDIO_BACKEND_SECURITY)|AUDIO_BACKEND_PLAINTEXT_EXPERIMENT;
#endif
#ifdef WS63_AUDIO_PCM_PLAYOUT_TRACKING
        b.capabilities|=AUDIO_BACKEND_PLAYOUT_TRACKING_EXPERIMENT;
#endif
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
        b.capabilities|=AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT;
#endif
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
        b.capabilities|=AUDIO_BACKEND_LATE_COMPLETE_EXPERIMENT;
#endif
#ifdef WS63_AUDIO_PCM_PERIOD_SWITCH
        b.capabilities|=AUDIO_BACKEND_PERIOD_SWITCH_EXPERIMENT;
#endif
        b.tx_credits=2;b.request=platform_request;b.transmit=platform_transmit;service_enabled=1;
        b.notify_submit=platform_notify_submit;
    }
#endif
    audio_result r=audio_core_init(&instance,&b,cb);
    if (r==AUDIO_OK) { initialized=1; *ctx=&instance; }
    platform_unlock(NULL,key); return r;
}
audio_result audio_ws63_init(const audio_callbacks *cb,audio_context **ctx)
{ return audio_ws63_init_policy(cb,AUDIO_SECURITY_REQUIRED,ctx); }
audio_result audio_ws63_host_attach(uint8_t role,int initiator)
{
#ifdef WS63_AUDIO_SERVICE_CHANNEL
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!initialized || !service_enabled)return AUDIO_E_STATE;
    if(attached && host_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    audio_result r=audio_session_backend_attach(&session,&instance,role,initiator);
    if(r==AUDIO_OK) { host_task=osal_get_current_tid();attached=1; }return r;
#else
    (void)role;(void)initiator;return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result audio_ws63_host_poll(void)
{
#ifdef WS63_AUDIO_SERVICE_CHANNEL
    if(osal_in_interrupt() || !attached || host_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    audio_result r=audio_session_backend_poll(&session);
    audio_result worked=audio_poll(&instance);
    return worked!=AUDIO_OK?worked:r;
#else
    return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result audio_ws63_host_follow(int enable)
{
#ifdef WS63_AUDIO_SERVICE_CHANNEL
    if(osal_in_interrupt() || !attached || host_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    return audio_session_backend_follow(&session,enable);
#else
    (void)enable;return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result audio_ws63_host_start_observe(uint32_t generation,ws63_start_observation *out)
{
#ifdef WS63_AUDIO_SERVICE_CHANNEL
    if(osal_in_interrupt() || !attached || host_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    return audio_session_backend_start_observe(&session,generation,out);
#else
    (void)generation;(void)out;return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result audio_ws63_host_peer_format(audio_pcm_format *out)
{
#ifdef WS63_AUDIO_SERVICE_CHANNEL
    if(osal_in_interrupt() || !attached || host_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    return audio_session_backend_peer_format(&session,out);
#else
    (void)out;return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result audio_ws63_host_flush_submissions(void)
{
#ifdef WS63_AUDIO_SERVICE_CHANNEL
    if(osal_in_interrupt() || !attached || host_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();
    if(instance.polling) { osal_irq_restore(key);return AUDIO_E_CONTEXT; }
    int queued=submission_queued_locked();
    osal_irq_restore(key);
    /* Reuse the session fault/peer-STOP checks and the core's ownership,
     * deadline and callback guards. No recursive drain loop: a callback may
     * enqueue another packet, which keeps the ordinary notification path. */
    audio_result result=AUDIO_OK;
    if(queued) {
#ifdef WS63_AUDIO_PCM_TX_ONLY_FLUSH
        /* Preserve the same normal peer-STOP/security/session refresh before
         * TX. Only the duplicate core RX/sink traversal is omitted. */
        result=audio_session_backend_poll(&session);
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
        (void)ws63_native_work_flush_step(0);
#endif
#ifdef WS63_AUDIO_PCM_PRE_TX_INGRESS
        if(result==AUDIO_OK) {
            /* Pure bounded ingress, BEFORE the core owns its TX poll. No app
             * RX/sink dispatch. The subsequent TX poll repeats normal control,
             * deadline/resource checks; native submit repeats live security. */
            audio_result ingress=audio_service_session_pre_tx_ingress(instance.generation);
            if(ingress!=AUDIO_OK)return ingress; /* retain queued copies for normal abort/retry */
        }
#endif
        uint32_t tx_generation=instance.generation;
        audio_result worked=audio_backend_poll_tx(&instance,tx_generation);
#ifdef WS63_AUDIO_SOURCE_CORE_ENTRY
        /* polling excludes nested polls; core has exactly one poll_time write
         * here. Capture before BODY/full poll. Error must not reuse old time. */
        (void)ws63_native_work_source_core_entry(tx_generation,worked==AUDIO_OK?instance.poll_time:0,worked);
#endif
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
        (void)ws63_native_work_flush_step(1);
#endif
        if(worked!=AUDIO_OK)result=worked;
        if(worked==AUDIO_OK) {
#ifdef WS63_AUDIO_PCM_BODY_TASK_SERVICE
            /* Native TX is no longer borrowing the public input here. Give
             * current RX its guarded task pass before optional full fallback;
             * never clear the executing work slot or run an ISR callback. */
            audio_result serviced=audio_service_session_body_task_service(1);
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
            (void)ws63_native_work_flush_step(2);
#endif
            if(serviced!=AUDIO_OK)return serviced;
#endif
            /* A source/completion callback may cross a playout target, admit
             * RX or request STOP. Skip only an empty duplicate traversal. */
            key=osal_irq_lock();
            unsigned full=instance.pending || instance.backend_fault || instance.sync_notice_loss || instance.sync_notice_restore;
            uint64_t floor=instance.poll_time,due=instance.have_playout?instance.next_playout:0;
            if(instance.rebuffering && instance.rebuffer_ready && (!due || instance.rebuffer_due<due))due=instance.rebuffer_due;
            for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)full|=instance.rx[i].state==1;
            osal_irq_restore(key);
            uint64_t now=uapi_tcxo_get_us();
            if(!now || now<floor)result=AUDIO_E_DATA;
            else {
                key=osal_irq_lock();
                full|=instance.state==AUDIO_STREAMING && audio_rx_sync_at(&instance,now)!=instance.sync;
                osal_irq_restore(key);
                if(full || (due && now>=due)) {
                    worked=audio_poll(&instance);if(worked!=AUDIO_OK)result=worked;
                }
            }
        }
#else
        result=audio_ws63_host_poll();
#endif
    }
#ifdef WS63_AUDIO_PCM_SUBMIT_DRAIN
    if(result==AUDIO_OK) {
        /* Keep the queued-state observation and wake acknowledgement atomic.
         * A sent/RX callback may have queued another copy, so recheck AFTER
         * the full normal Host poll as well as on the already-empty path. */
        key=osal_irq_lock();
        if(!submission_queued_locked())result=ws63_native_work_submission_drained();
        osal_irq_restore(key);
    }
#endif
    return result;
#else
    return AUDIO_E_UNSUPPORTED;
#endif
}
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
int audio_ws63_relay_idle_ready(long host_owner,uint32_t generation)
{
    if(osal_in_interrupt())return 0;
    unsigned key=osal_irq_lock();
    int ready=attached && service_enabled && host_task==host_owner && generation &&
        instance.generation==generation && instance.state==AUDIO_STREAMING && !instance.polling &&
        !instance.pending && !instance.completed && !instance.backend_fault &&
        !instance.sync_notice_loss && !instance.sync_notice_restore;
    for(unsigned i=0;ready && i<AUDIO_TX_SLOTS;i++)
        if(instance.tx[i].state==1 || instance.tx[i].state==3)ready=0;
    for(unsigned i=0;ready && i<AUDIO_RX_SLOTS;i++)if(instance.rx[i].state==1)ready=0;
    osal_irq_restore(key);return ready;
}
#endif
audio_result audio_ws63_host_source_origin(uint32_t generation,uint64_t *origin,uint64_t *producer)
{
#ifdef WS63_AUDIO_SERVICE_CHANNEL
    if(osal_in_interrupt() || !attached || host_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(generation!=instance.generation)return AUDIO_E_STALE;
    if(audio_get_state(&instance)!=AUDIO_STREAMING)return AUDIO_E_STATE;
    return audio_service_session_pcm_source_origin(generation,origin,producer);
#else
    (void)generation;(void)origin;(void)producer;return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result audio_ws63_host_next_receive(uint32_t generation,uint64_t *due)
{
#if defined(WS63_AUDIO_SERVICE_CHANNEL) && defined(WS63_AUDIO_PCM_SERVICE_TIMING)
    if(osal_in_interrupt() || !attached || host_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(generation!=instance.generation)return AUDIO_E_STALE;
    if(audio_get_state(&instance)!=AUDIO_STREAMING)return AUDIO_E_BUSY;
    return audio_service_session_pcm_next_delivery(generation,due);
#else
    (void)generation;(void)due;return AUDIO_E_UNSUPPORTED;
#endif
}
#ifdef WS63_AUDIO_PCM_PENDING_START_RX
audio_result audio_ws63_host_pending_start_receive(uint32_t *generation,uint64_t *due)
{
    if(!generation || !due)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt() || !attached || host_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();
    if(instance.polling){osal_irq_restore(key);return AUDIO_E_CONTEXT;}
    int eligible=instance.state==AUDIO_READY && instance.pending &&
        instance.operation==AUDIO_START && !instance.backend_fault && !instance.radio_lost &&
        !instance.sync_notice_loss && !instance.sync_notice_restore && session.attached &&
        !session.released && !session.fault && session.active && session.operation==AUDIO_START;
    uint32_t current=instance.generation;
    int same=session.generation==current;
    osal_irq_restore(key);
    if(!eligible)return AUDIO_E_BUSY;
    if(!same)return AUDIO_E_STALE;
    audio_session_observation observed;audio_result r=audio_service_session_observe(&observed);
    if(r!=AUDIO_OK)return r;
    if(observed.generation!=session.parent_generation)return AUDIO_E_STALE;
    if(observed.fault)return observed.fault;
    /* START request acceptance precedes the next normal bind_media poll.
     * A stopped, not-yet-installed sink can still carry the old generation:
     * this is BUSY, never permission to arm that old stream. Once installed,
     * exact current generation remains mandatory (including future rejects). */
    if(!observed.ready || observed.retired || observed.associated!=3 || !(observed.streaming&2u) ||
       (observed.pending_opcode && observed.pending_opcode!=AUDIO_AS_START))return AUDIO_E_BUSY;
    if(observed.stream_generation!=current)return AUDIO_E_STALE;
    uint64_t target=0;r=audio_service_session_pcm_next_delivery(current,&target);
    if(r==AUDIO_OK){*generation=current;*due=target;}
    return r;
}
#endif
audio_result audio_ws63_host_collect_retired(uint32_t generation,audio_source_credit_observation *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    *out=(audio_source_credit_observation){0};
#ifdef WS63_AUDIO_SERVICE_CHANNEL
    if(osal_in_interrupt() || !attached || host_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(instance.polling)r=AUDIO_E_CONTEXT;
    else if(generation!=instance.generation)r=AUDIO_E_STALE;
    else if(instance.state!=AUDIO_STREAMING || instance.pending || instance.backend_fault)r=AUDIO_E_STATE;
    else out->before=out->after=instance.stats.credits;
    osal_irq_restore(k);
    if(r!=AUDIO_OK || out->before)return r;
    out->checked=1;
    r=audio_service_session_pcm_collect_tx(generation,&out->native_collected);
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    if(r==AUDIO_OK) {
        r=audio_session_backend_poll(&session);
        audio_result retired=audio_backend_poll_tx_completions(&instance,generation);
        if(retired!=AUDIO_OK)r=retired;
    }
#else
    if(r==AUDIO_OK)r=audio_ws63_host_poll();
#endif
    k=osal_irq_lock();out->after=instance.stats.credits;osal_irq_restore(k);
    return r;
#else
    (void)generation;return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result audio_ws63_host_rearm(uint32_t retired_parent_generation)
{
#ifdef WS63_AUDIO_SERVICE_CHANNEL
    if(osal_in_interrupt() || !attached || host_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    return audio_session_backend_rearm(&session,retired_parent_generation);
#else
    (void)retired_parent_generation;return AUDIO_E_UNSUPPORTED;
#endif
}

audio_result audio_ws63_host_ready(uint32_t parent_generation)
{
#ifdef WS63_AUDIO_SERVICE_CHANNEL
    if(osal_in_interrupt() || !attached || host_task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(!parent_generation || session.parent_generation!=parent_generation)return AUDIO_E_STALE;
    if(session.released || session.fault || session.active || audio_get_state(&instance)!=AUDIO_DISCONNECTED)
        return AUDIO_E_STATE;
    return AUDIO_OK;
#else
    (void)parent_generation;return AUDIO_E_UNSUPPORTED;
#endif
}
