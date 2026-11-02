/* Real update adapter with modeled SDK/native boundaries, not RF evidence. */
#include "ws63_parent_update.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static unsigned locks,irq,submissions,inline_notify;
static long tid=10;
static int alive=1;
static audio_result snapshot_result,rx_queue,commands,notifications,parent_gone;
static errcode_t api_result;
static uint16_t requested_interval=160;
static ws63_parent_update update;
static ws63_service_channel channel;
static audio_as_owner owner;
static ws63_iob_parent parent;
static sle_connection_param_update_evt_t event={160,0,200};
unsigned osal_irq_lock(void) { return locks++; }
void osal_irq_restore(unsigned k) { assert(locks==k+1);locks=k; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
audio_result ws63_native_hci_rx_quiescent(uint16_t acb) { assert(acb==3);return rx_queue; }
audio_result ws63_native_hci_owner_quiescent(void) { return commands; }
audio_result ws63_native_connection_quiescent(void) { return notifications; }
int ws63_native_llcp_parent_alive(uint16_t acb,uint32_t gen)
{ assert(acb==3 && gen==channel.generation);return alive; }
audio_result ws63_native_llcp_quiescent(uint16_t acb,uint32_t gen)
{ assert(acb==3 && gen==channel.generation);return parent_gone; }
audio_result ws63_native_llcp_parent(uint16_t acb,uint32_t gen,ws63_iob_parent *out)
{ assert(acb==3 && gen==channel.generation);if(!snapshot_result)*out=parent;return snapshot_result; }
errcode_t sle_update_connect_param(sle_connection_param_update_t *p)
{
    assert(!locks && p->conn_id==7 && p->interval_min==requested_interval && p->interval_max==requested_interval &&
        !p->max_latency && p->supervision_timeout==200);
    assert(update.issuing && channel.parent_update_owner==&update);++submissions;
    if(inline_notify) {
        tid=20;ws63_parent_update_notify(&update,7,0,&event);tid=10;
        assert(ws63_parent_update_poll(&update,update.requested_us+1)==AUDIO_E_BUSY);
    }
    return api_result;
}
static void reset(void)
{
    assert(!locks);memset(&update,0,sizeof(update));memset(&channel,0,sizeof(channel));
    memset(&owner,0,sizeof(owner));memset(&parent,0,sizeof(parent));
    owner.active=1;owner.generation=1;channel.owner=&owner;channel.bound=1;
    channel.task=10;channel.acb=3;channel.generation=1;
    parent.acb=3;parent.timeout_native=200;parent.reference.generation=1;
    parent.reference.sequence=3;parent.reference.interval_ticks=80;parent.reference.observed_us=900;
    tid=10;irq=submissions=inline_notify=0;alive=1;api_result=0;
    snapshot_result=rx_queue=commands=notifications=AUDIO_OK;parent_gone=AUDIO_E_BUSY;
    event=(sle_connection_param_update_evt_t){160,0,200};
    requested_interval=160;
}
static void begin(void)
{ assert(ws63_parent_update_begin(&update,&channel,7,160,1000)==AUDIO_OK && submissions==1); }
static void fresh(void)
{ parent.reference.sequence=4;parent.reference.interval_ticks=160;parent.reference.observed_us=1010; }
static void retire_fault(audio_result expected)
{
    assert(update.state==WS63_PARENT_FAILED && update.needs_parent_close && update.fault==expected);
    assert(channel.parent_update_owner==&update);
    assert(ws63_parent_update_retire(&update)==AUDIO_E_BUSY);
    parent_gone=AUDIO_OK;
    assert(ws63_parent_update_retire(&update)==AUDIO_E_BUSY); /* service still bound */
    channel.bound=0;owner.active=0;channel.native.owned=1;
    assert(ws63_parent_update_retire(&update)==AUDIO_E_BUSY); /* IOB still retained */
    channel.native.owned=0;commands=AUDIO_E_BUSY;
    assert(ws63_parent_update_retire(&update)==AUDIO_E_BUSY);
    commands=AUDIO_OK;notifications=AUDIO_E_BUSY;
    assert(ws63_parent_update_retire(&update)==AUDIO_E_BUSY);
    notifications=AUDIO_OK;
    assert(ws63_parent_update_retire(&update)==AUDIO_OK && update.state==WS63_PARENT_RETIRED);
    assert(update.fault==expected && !channel.parent_update_owner && !channel.parent_update_pending);
    assert(ws63_parent_update_begin(&update,&channel,7,160,2000)==AUDIO_E_STALE);
    channel.generation=owner.generation=parent.reference.generation=2;
    api_result=0;alive=1;channel.bound=owner.active=1;
    assert(ws63_parent_update_begin(&update,&channel,7,160,2000)==AUDIO_OK);
}
static void applied(void)
{
    reset();inline_notify=1;begin();fresh();
    assert(ws63_parent_update_poll(&update,1020)==AUDIO_OK && update.revision==1);
    parent.reference.observed_us=2000;
    requested_interval=80;event.interval=80;
}
static void repeat_on_live_parent(void)
{
    applied();
#define BLOCK(field,value,error) do { \
    __typeof__(field) saved=field;field=value; \
    assert(ws63_parent_update_next(&update,1,80,2000)==error);field=saved; \
    assert(submissions==1 && update.revision==1 && update.state==WS63_PARENT_APPLIED && \
           channel.parent_update_owner==&update && !channel.parent_update_pending); \
} while(0)
    BLOCK(channel.native.owned,1,AUDIO_E_BUSY);
    BLOCK(channel.native.polling,1,AUDIO_E_BUSY);
    BLOCK(channel.native.build.retained,1,AUDIO_E_BUSY);
    BLOCK(channel.native.state,WS63_CHANNEL_FAULTED,AUDIO_E_BUSY);
    BLOCK(channel.ready,1,AUDIO_E_BUSY);BLOCK(channel.tx_open,1,AUDIO_E_BUSY);
    BLOCK(channel.rx.initialized,1,AUDIO_E_BUSY);BLOCK(channel.rx.busy,1,AUDIO_E_BUSY);
    BLOCK(channel.rx.stats.used,1,AUDIO_E_BUSY);BLOCK(channel.rx_epoch_active,1,AUDIO_E_BUSY);
    BLOCK(owner.queued,1,AUDIO_E_BUSY);BLOCK(owner.inflight,1,AUDIO_E_BUSY);
    BLOCK(owner.dispatching,1,AUDIO_E_BUSY);BLOCK(owner.associated,3,AUDIO_E_BUSY);
    BLOCK(owner.streaming,3,AUDIO_E_BUSY);BLOCK(channel.needs_parent_close,1,AUDIO_E_BUSY);
    BLOCK(rx_queue,AUDIO_E_BUSY,AUDIO_E_BUSY);BLOCK(commands,AUDIO_E_BUSY,AUDIO_E_BUSY);
    BLOCK(notifications,AUDIO_E_BUSY,AUDIO_E_BUSY);
    BLOCK(snapshot_result,AUDIO_E_BUSY,AUDIO_E_BUSY); /* actual native procedure still present */
    BLOCK(parent.map_pending,1,AUDIO_E_BUSY);BLOCK(parent.protection,1,AUDIO_E_SECURITY);
    BLOCK(parent.timeout_native,199,AUDIO_E_STALE);
    BLOCK(parent.reference.interval_ticks,80,AUDIO_E_STALE);
    BLOCK(parent.reference.observed_us,1019,AUDIO_E_STALE);
    BLOCK(channel.generation,2,AUDIO_E_STALE);BLOCK(channel.acb,4,AUDIO_E_STALE);
    BLOCK(tid,20,AUDIO_E_CONTEXT);BLOCK(irq,1,AUDIO_E_CONTEXT);
#undef BLOCK
    assert(ws63_parent_update_next(&update,2,80,2000)==AUDIO_E_STALE);
    assert(ws63_parent_update_next(&update,1,160,2000)==AUDIO_E_UNSUPPORTED);
    assert(ws63_parent_update_next(&update,1,40,2000)==AUDIO_E_UNSUPPORTED);
    assert(ws63_parent_update_next(&update,1,80,1019)==AUDIO_E_STALE);
    assert(ws63_parent_update_next(&update,1,80,UINT64_MAX)==AUDIO_E_ARGUMENT);
    update.revision=UINT32_MAX;
    assert(ws63_parent_update_next(&update,UINT32_MAX,80,2000)==AUDIO_E_RESOURCE);
    update.revision=1;
    /* Retained diagnostic build metadata is not an active native allocation
     * ONLY after successful CLOSED, native retirement, and all owner fences. */
    channel.native.build.retained=channel.native.native_retired=1;
    channel.native.state=WS63_CHANNEL_CLOSED;
    parent.reference.observed_us=2001; /* getter reads TCXO AFTER caller now */
    assert(ws63_parent_update_next(&update,1,80,2000)==AUDIO_OK && submissions==2);
    assert(update.revision==2 && update.generation==1 && update.notified && channel.parent_update_pending);
    assert(ws63_parent_update_next(&update,1,160,2001)==AUDIO_E_STALE);
    assert(ws63_parent_update_poll(&update,2010)==AUDIO_E_BUSY); /* old160 snapshot */
    parent.reference.interval_ticks=80;parent.reference.sequence=5;parent.reference.observed_us=2011;
    assert(ws63_parent_update_poll(&update,2012)==AUDIO_OK);
    parent.reference.observed_us=3000;requested_interval=160;event.interval=160;
    assert(ws63_parent_update_next(&update,2,160,3000)==AUDIO_OK && update.revision==3);
    parent.reference.interval_ticks=160;parent.reference.sequence=6;parent.reference.observed_us=3010;
    assert(ws63_parent_update_poll(&update,3011)==AUDIO_OK && submissions==3);
    /* A wrong/duplicate late callback cannot silently certify the new request.
     * There is no SDK token; native fences are the causal boundary, and any
     * contradictory callback still faults and requires parent retirement. */
    applied();inline_notify=0;
    assert(ws63_parent_update_next(&update,1,80,2000)==AUDIO_OK);
    event.interval=160;ws63_parent_update_notify(&update,7,0,&event);
    assert(ws63_parent_update_poll(&update,2010)==AUDIO_E_DATA);
    assert(ws63_parent_update_next(&update,2,160,2020)==AUDIO_E_STATE);
    requested_interval=160;retire_fault(AUDIO_E_DATA);
    applied();inline_notify=0;
    assert(ws63_parent_update_next(&update,1,80,2000)==AUDIO_OK);
    assert(ws63_parent_update_cancel(&update)==AUDIO_E_CANCELLED);
    ws63_parent_update_notify(&update,7,0,&event);assert(!update.notified);
    requested_interval=160;retire_fault(AUDIO_E_CANCELLED);
    applied();inline_notify=0;
    assert(ws63_parent_update_next(&update,1,80,2000)==AUDIO_OK);
    assert(ws63_parent_update_poll(&update,2002000)==AUDIO_E_TIMEOUT);
    requested_interval=160;retire_fault(AUDIO_E_TIMEOUT);
}
int main(void)
{
    reset();channel.native.owned=1;
    assert(ws63_parent_update_begin(&update,&channel,7,160,1000)==AUDIO_E_BUSY && !submissions);
    channel.native.owned=0;owner.queued=1;
    assert(ws63_parent_update_begin(&update,&channel,7,160,1000)==AUDIO_E_BUSY && !submissions);
    owner.queued=0;notifications=AUDIO_E_BUSY;
    assert(ws63_parent_update_begin(&update,&channel,7,160,1000)==AUDIO_E_BUSY && !submissions);
    notifications=AUDIO_OK;tid=20;
    assert(ws63_parent_update_begin(&update,&channel,7,160,1000)==AUDIO_E_CONTEXT);tid=10;
    assert(ws63_parent_update_begin(&update,&channel,7,40,1000)==AUDIO_E_UNSUPPORTED);
    assert(ws63_parent_update_begin(&update,&channel,7,160,UINT64_MAX)==AUDIO_E_ARGUMENT);
    reset();inline_notify=1;begin();fresh();
    assert(update.notified && ws63_parent_update_poll(&update,1020)==AUDIO_OK);
    assert(update.state==WS63_PARENT_APPLIED && update.completed_us==1020 &&
        channel.parent_update_owner==&update && !channel.parent_update_pending);
    ws63_parent_update competing={0};
    assert(ws63_parent_update_begin(&competing,&channel,7,160,1030)==AUDIO_E_BUSY && submissions==1);
    assert(ws63_parent_update_begin(&update,&channel,7,160,1030)==AUDIO_E_BUSY);
    reset();begin();ws63_parent_update_notify(&update,8,0,&event);fresh();
    assert(!update.notified && ws63_parent_update_poll(&update,1020)==AUDIO_E_BUSY);
    ws63_parent_update_notify(&update,7,0,&event);snapshot_result=AUDIO_E_BUSY;
    assert(ws63_parent_update_poll(&update,1021)==AUDIO_E_BUSY);snapshot_result=AUDIO_OK;
    parent.reference.sequence=3;
    assert(ws63_parent_update_poll(&update,1022)==AUDIO_E_BUSY);fresh();
    parent.reference.observed_us=900;
    assert(ws63_parent_update_poll(&update,1023)==AUDIO_E_BUSY);fresh();
    rx_queue=AUDIO_E_BUSY;assert(ws63_parent_update_poll(&update,1024)==AUDIO_E_BUSY);rx_queue=AUDIO_OK;
    commands=AUDIO_E_BUSY;assert(ws63_parent_update_poll(&update,1025)==AUDIO_E_BUSY);commands=AUDIO_OK;
    notifications=AUDIO_E_BUSY;assert(ws63_parent_update_poll(&update,1026)==AUDIO_E_BUSY);notifications=AUDIO_OK;
    assert(ws63_parent_update_poll(&update,1027)==AUDIO_OK);
    reset();begin();assert(ws63_parent_update_cancel(&update)==AUDIO_E_CANCELLED);
    ws63_parent_update_notify(&update,7,0,&event);assert(!update.notified);
    retire_fault(AUDIO_E_CANCELLED);
    reset();begin();assert(ws63_parent_update_poll(&update,2001000)==AUDIO_E_TIMEOUT);retire_fault(AUDIO_E_TIMEOUT);
    reset();api_result=4;
    assert(ws63_parent_update_begin(&update,&channel,7,160,1000)==AUDIO_E_STATE);retire_fault(AUDIO_E_STATE);
    reset();begin();ws63_parent_update_notify(&update,7,0,NULL);
    assert(ws63_parent_update_poll(&update,1010)==AUDIO_E_DATA);retire_fault(AUDIO_E_DATA);
    reset();begin();ws63_parent_update_notify(&update,7,0,&event);ws63_parent_update_notify(&update,7,0,&event);
    assert(ws63_parent_update_poll(&update,1010)==AUDIO_E_DATA);retire_fault(AUDIO_E_DATA);
    reset();begin();event.interval=80;ws63_parent_update_notify(&update,7,0,&event);
    assert(ws63_parent_update_poll(&update,1010)==AUDIO_E_DATA);retire_fault(AUDIO_E_DATA);
    reset();begin();alive=0;assert(ws63_parent_update_poll(&update,1010)==AUDIO_E_STATE);retire_fault(AUDIO_E_STATE);
    reset();begin();assert(ws63_parent_update_poll(&update,999)==AUDIO_E_STALE);retire_fault(AUDIO_E_STALE);
    repeat_on_live_parent();
    puts("parent update ownership model PASS; no real protocol/RF acceptance");return 0;
}
