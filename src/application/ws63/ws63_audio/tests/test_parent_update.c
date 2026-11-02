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
    assert(!locks && p->conn_id==7 && p->interval_min==160 && p->interval_max==160 &&
        !p->max_latency && p->supervision_timeout==200);
    assert(update.issuing && channel.parent_update_owner==&update);++submissions;
    if(inline_notify) {
        tid=20;ws63_parent_update_notify(&update,7,0,&event);tid=10;
        assert(ws63_parent_update_poll(&update,1001)==AUDIO_E_BUSY);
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
    puts("parent update ownership model PASS; no real protocol/RF acceptance");return 0;
}
