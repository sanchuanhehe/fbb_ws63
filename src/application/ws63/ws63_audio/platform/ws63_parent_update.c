#include "ws63_parent_update.h"
#include "ws63_native_hci_owner.h"
#include "ws63_native_hci_rx.h"
#include "ws63_native_connection.h"
#include "soc_osal.h"

static int context(const ws63_parent_update *u)
{ return u && !osal_in_interrupt() && u->task==osal_get_current_tid(); }
static audio_result queues(uint16_t acb)
{
    audio_result r=ws63_native_hci_rx_quiescent(acb);
    if(r==AUDIO_OK)r=ws63_native_hci_owner_quiescent();
    if(r==AUDIO_OK)r=ws63_native_connection_quiescent();
    return r;
}
static audio_result fail(ws63_parent_update *u,audio_result r)
{
    if(!u->fault)u->fault=r;
    u->state=WS63_PARENT_FAILED;u->needs_parent_close=1;
    return u->fault;
}
static int channel_idle(const ws63_service_channel *s)
{
    return s && s->bound && s->owner && s->owner->active &&
        s->generation==s->owner->generation && s->task==osal_get_current_tid() &&
        !s->busy && !s->working && !s->closing && !s->fault && !s->ready &&
        !s->native.owned && !s->native.polling &&
        (!s->native.build.retained || (s->native.native_retired && s->native.state==WS63_CHANNEL_CLOSED)) &&
        !s->tx_open && !s->rx.initialized && !s->rx.busy && !s->rx.stats.used && !s->rx_epoch_active &&
        !s->receiving && !s->transmitting && !s->owner->queued && !s->owner->inflight &&
        !s->owner->dispatching && !s->owner->associated && !s->owner->streaming;
}
static int channel_retired(const ws63_service_channel *s)
{
    return s && s->owner && !s->bound && !s->owner->active && !s->busy && !s->working &&
        !s->native.owned && !s->native.polling && !s->tx_open && !s->rx.initialized &&
        !s->rx.busy && !s->rx.stats.used && !s->rx_epoch_active &&
        (!s->native.build.retained || s->native.native_retired) &&
        !s->owner->queued && !s->owner->inflight && !s->owner->dispatching &&
        !s->owner->associated && !s->owner->streaming;
}
static __attribute__((noinline)) audio_result parent_update_issue(ws63_parent_update *u,ws63_service_channel *s,
    uint16_t connection,uint16_t interval,uint64_t now)
{
    uint16_t timeout=u->observed.timeout_native;
    unsigned k=osal_irq_lock();
    /* Publish before calling SDK: service consumer may preempt submission. */
    u->channel=s;u->task=osal_get_current_tid();u->generation=s->generation;
    ++u->revision;
    u->acb=s->acb;u->connection=connection;u->target_interval=interval;u->timeout_native=timeout;
    u->reference_sequence=u->observed.reference.sequence;
    u->requested_us=u->last_us=now;u->deadline_us=now+2000000u;u->completed_us=0;
    u->notified=u->notification_error=u->needs_parent_close=0;
    u->api_status=u->callback_status=0;u->fault=AUDIO_OK;
    u->state=WS63_PARENT_WAITING;u->issuing=1;s->parent_update_owner=u;s->parent_update_pending=1;
    osal_irq_restore(k);
    sle_connection_param_update_t request={.conn_id=connection,.interval_min=interval,
        .interval_max=interval,.max_latency=0,.supervision_timeout=timeout};
    errcode_t result=sle_update_connect_param(&request);
    k=osal_irq_lock();u->api_status=result;u->issuing=0;
    audio_result r=u->fault?u->fault:(result?fail(u,AUDIO_E_STATE):AUDIO_OK);
    osal_irq_restore(k);return r;
}
audio_result ws63_parent_update_begin(ws63_parent_update *u,ws63_service_channel *s,
    uint16_t connection,uint16_t interval,uint64_t now)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!u || !s || !s->generation || now>UINT64_MAX-2000000u)return AUDIO_E_ARGUMENT;
    if(s->task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(interval!=80 && interval!=160)return AUDIO_E_UNSUPPORTED;
    if(u->state!=WS63_PARENT_IDLE && u->state!=WS63_PARENT_RETIRED)return AUDIO_E_BUSY;
    if(u->generation && (s->generation<=u->generation || u->task!=osal_get_current_tid()))return AUDIO_E_STALE;
    if(u->revision==UINT32_MAX)return AUDIO_E_RESOURCE;
    if(!channel_idle(s) || s->parent_update_owner)return AUDIO_E_BUSY;
    audio_result r=queues(s->acb);if(r!=AUDIO_OK)return r;
    r=ws63_native_llcp_parent(s->acb,s->generation,&u->observed);if(r!=AUDIO_OK)return r;
    if(u->observed.map_pending)return AUDIO_E_BUSY;
    if(u->observed.protection)return AUDIO_E_SECURITY;
    if(!u->observed.timeout_native)return AUDIO_E_DATA;
    return parent_update_issue(u,s,connection,interval,now);
}
audio_result ws63_parent_update_next(ws63_parent_update *u,uint32_t revision,uint16_t interval,uint64_t now)
{
    if(!context(u))return AUDIO_E_CONTEXT;
    if(!revision || now>UINT64_MAX-2000000u)return AUDIO_E_ARGUMENT;
    if(revision!=u->revision)return AUDIO_E_STALE;
    if(interval!=80 && interval!=160)return AUDIO_E_UNSUPPORTED;
    if(u->state!=WS63_PARENT_APPLIED || u->fault || u->needs_parent_close)return AUDIO_E_STATE;
    if(u->issuing || u->notification_error || !u->notified)return AUDIO_E_STATE;
    if(u->revision==UINT32_MAX)return AUDIO_E_RESOURCE;
    if(interval==u->target_interval)return AUDIO_E_UNSUPPORTED;
    if(now<u->last_us || now<u->completed_us)return AUDIO_E_STALE;
    ws63_service_channel *s=u->channel;
    if(!s || s->generation!=u->generation || s->acb!=u->acb || s->parent_update_owner!=u)
        return AUDIO_E_STALE;
    if(!channel_idle(s) || s->needs_parent_close || s->native.fault ||
       (s->native.state!=WS63_CHANNEL_EMPTY && s->native.state!=WS63_CHANNEL_CLOSED))return AUDIO_E_BUSY;
    /* The same leased session may already reserve parent_update_pending while
     * waiting for these fences; it is not a competing native owner.
     * A callback is delivered before its native consumer/procedure may finish.
     * Reuse must fence BOTH, not merely inspect APPLIED or clear notified. */
    audio_result r=queues(u->acb);if(r!=AUDIO_OK)return r;
    r=ws63_native_llcp_parent(u->acb,u->generation,&u->observed);if(r!=AUDIO_OK)return r;
    if(u->observed.protection)return AUDIO_E_SECURITY;
    if(u->observed.map_pending)return AUDIO_E_BUSY;
    /* snapshot_locked samples its own TCXO after caller's now. Its observation
     * may legitimately be newer than now; native reference validation owns
     * freshness. Only require it not to precede the completed old operation. */
    if(u->observed.reference.interval_ticks!=u->target_interval ||
       u->observed.timeout_native!=u->timeout_native ||
       u->observed.reference.observed_us<u->completed_us)return AUDIO_E_STALE;
    return parent_update_issue(u,s,u->connection,interval,now);
}
void ws63_parent_update_notify(ws63_parent_update *u,uint16_t connection,errcode_t status,
    const sle_connection_param_update_evt_t *p)
{
    if(!u)return;
    unsigned k=osal_irq_lock();
    if(u->state==WS63_PARENT_WAITING && u->connection==connection) {
        if(osal_in_interrupt() || u->notified || (!status && !p))u->notification_error=1;
        else {
            u->callback_status=status;
            if(p)u->completion=*p;
            u->notified=1;
        }
    }
    osal_irq_restore(k);
}
audio_result ws63_parent_update_poll(ws63_parent_update *u,uint64_t now)
{
    if(!context(u))return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_BUSY;
    if(u->state==WS63_PARENT_APPLIED)r=AUDIO_OK;
    else if(u->state==WS63_PARENT_FAILED)r=u->fault;
    else if(u->state!=WS63_PARENT_WAITING)r=AUDIO_E_STATE;
    else if(u->issuing)r=AUDIO_E_BUSY;
    else if(now<u->last_us)r=fail(u,AUDIO_E_STALE);
    else if(now>=u->deadline_us)r=fail(u,AUDIO_E_TIMEOUT);
    else if(!ws63_native_llcp_parent_alive(u->acb,u->generation))r=fail(u,AUDIO_E_STATE);
    else if(u->notification_error)r=fail(u,AUDIO_E_DATA);
    else if(u->notified && (u->callback_status || u->completion.interval!=u->target_interval ||
            u->completion.latency || u->completion.supervision!=u->timeout_native))r=fail(u,AUDIO_E_DATA);
    else if(u->notified) {
        r=queues(u->acb);
        if(r==AUDIO_OK)r=ws63_native_llcp_parent(u->acb,u->generation,&u->observed);
        if(r==AUDIO_OK && (u->observed.reference.interval_ticks!=u->target_interval ||
            u->observed.timeout_native!=u->timeout_native || u->observed.map_pending ||
            u->observed.reference.sequence==u->reference_sequence ||
            u->observed.reference.observed_us<u->requested_us))r=AUDIO_E_BUSY;
        if(r==AUDIO_OK && u->observed.protection)r=AUDIO_E_SECURITY;
        if(r==AUDIO_OK) {
            if(u->channel->generation!=u->generation || u->channel->parent_update_owner!=u)
                r=fail(u,AUDIO_E_STATE);
            else {
                u->channel->parent_update_pending=0;
                u->state=WS63_PARENT_APPLIED;u->completed_us=now;
            }
        } else if(r!=AUDIO_E_BUSY && r!=AUDIO_E_STALE)r=fail(u,r);
        else r=AUDIO_E_BUSY;
    }
    if(now>=u->last_us)u->last_us=now;
    osal_irq_restore(k);return r;
}
audio_result ws63_parent_update_cancel(ws63_parent_update *u)
{
    if(!context(u))return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r;
    if(u->state==WS63_PARENT_WAITING)r=fail(u,AUDIO_E_CANCELLED);
    else r=u->state==WS63_PARENT_FAILED?u->fault:AUDIO_E_STATE;
    osal_irq_restore(k);return r;
}
audio_result ws63_parent_update_retire(ws63_parent_update *u)
{
    if(!context(u))return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(u->issuing)r=AUDIO_E_BUSY;
    else if(u->state!=WS63_PARENT_APPLIED && u->state!=WS63_PARENT_FAILED)r=AUDIO_E_STATE;
    else if(u->channel->generation!=u->generation)r=AUDIO_E_STALE;
    else if(u->channel->parent_update_owner!=u)r=AUDIO_E_STATE;
    else if(!channel_retired(u->channel))r=AUDIO_E_BUSY;
    else if((r=ws63_native_llcp_quiescent(u->acb,u->generation))==AUDIO_OK &&
            (r=queues(u->acb))==AUDIO_OK) {
        u->channel->parent_update_owner=NULL;u->channel->parent_update_pending=0;
        u->state=WS63_PARENT_RETIRED;u->needs_parent_close=0;
    }
    osal_irq_restore(k);return r;
}
