/* Actual one-peer SDK removal coordinator; native storage/queues are models. */
#include "../platform/ws63_parent_unpair.c"
#include <assert.h>
#include <stdio.h>
static unsigned locks,irq,live,record,requests,inline_callback;
static long tid=15;
static audio_result notification_queue,command_queue,timer_queue,hci_queue;
static errcode_t api;
static ws63_parent_unpair u;
static sle_addr_t peer={.type=0,.addr={2,0x63,0,0,0,2}};
unsigned osal_irq_lock(void) { return locks++; }
void osal_irq_restore(unsigned k) { assert(locks==k+1);locks=k; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
void *gle_device_link_get_by_rmt_addr(const uint8_t *p)
{ assert(locks && !memcmp(p,peer.addr,6));return live?&live:NULL; }
void *gle_dm_secu_link_find_by_rmt_addr(const uint8_t *p)
{ assert(locks && !memcmp(p,peer.addr,6));return record?&record:NULL; }
audio_result ws63_native_connection_quiescent(void) { assert(locks);return notification_queue; }
audio_result ws63_native_security_queue_quiescent(void) { assert(locks);return command_queue; }
audio_result ws63_native_sm_timer_quiescent(void) { assert(locks);return timer_queue; }
audio_result ws63_native_hci_owner_quiescent(void) { assert(locks);return hci_queue; }
errcode_t sle_remove_paired_remote_device(const sle_addr_t *p)
{
    assert(!locks && !live && !memcmp(p,&peer,sizeof(peer)));++requests;
    if(inline_callback) {
        tid=9;ws63_parent_unpair_notify(&u,p,0);tid=15;
        record=0;assert(ws63_parent_unpair_poll(&u,100)==AUDIO_E_BUSY);
    }
    return api;
}
static void reset(void)
{
    assert(!locks);memset(&u,0,sizeof(u));irq=live=requests=inline_callback=0;record=1;tid=15;api=0;
    notification_queue=command_queue=timer_queue=hci_queue=AUDIO_OK;
}
static void begin(void) { assert(ws63_parent_unpair_begin(&u,&peer,100)==AUDIO_OK && requests==1); }
int main(void)
{
    reset();live=1;assert(ws63_parent_unpair_begin(&u,&peer,100)==AUDIO_E_BUSY && !requests);live=0;
    notification_queue=AUDIO_E_BUSY;assert(ws63_parent_unpair_begin(&u,&peer,100)==AUDIO_E_BUSY && !u.state);
    notification_queue=AUDIO_OK;begin();assert(u.initial_record && ws63_parent_unpair_poll(&u,101)==AUDIO_E_BUSY);
    tid=9;ws63_parent_unpair_notify(&u,&peer,0);tid=15;
    assert(ws63_parent_unpair_poll(&u,102)==AUDIO_E_BUSY);record=0;
    notification_queue=AUDIO_E_BUSY;assert(ws63_parent_unpair_poll(&u,103)==AUDIO_E_BUSY);
    notification_queue=AUDIO_OK;command_queue=AUDIO_E_BUSY;assert(ws63_parent_unpair_poll(&u,104)==AUDIO_E_BUSY);
    command_queue=AUDIO_OK;timer_queue=AUDIO_E_BUSY;assert(ws63_parent_unpair_poll(&u,105)==AUDIO_E_BUSY);
    timer_queue=AUDIO_OK;hci_queue=AUDIO_E_BUSY;assert(ws63_parent_unpair_poll(&u,106)==AUDIO_E_BUSY);
    hci_queue=AUDIO_OK;assert(ws63_parent_unpair_poll(&u,107)==AUDIO_OK && u.state==2);
    assert(ws63_parent_unpair_begin(&u,&peer,108)==AUDIO_E_STATE && requests==1);
    live=record=1;assert(ws63_parent_unpair_poll(&u,109)==AUDIO_OK); /* later normal connection */
    ws63_parent_unpair_notify(&u,&peer,0);assert(ws63_parent_unpair_poll(&u,110)==AUDIO_E_DATA);
    reset();inline_callback=1;begin();assert(ws63_parent_unpair_poll(&u,101)==AUDIO_OK);
    reset();api=7;assert(ws63_parent_unpair_begin(&u,&peer,100)==AUDIO_E_SECURITY && u.api_status==7);
    reset();begin();ws63_parent_unpair_notify(&u,&peer,5);assert(ws63_parent_unpair_poll(&u,101)==AUDIO_E_SECURITY);
    reset();begin();assert(ws63_parent_unpair_poll(&u,5000100)==AUDIO_E_TIMEOUT);ws63_parent_unpair_notify(&u,&peer,0);
    assert(ws63_parent_unpair_poll(&u,5000101)==AUDIO_E_TIMEOUT);
    reset();begin();sle_addr_t other_peer=peer;other_peer.addr[5]=9;ws63_parent_unpair_notify(&u,&other_peer,0);
    assert(u.foreign==1 && !u.seen);assert(ws63_parent_unpair_poll(&u,99)==AUDIO_E_STALE);
    reset();begin();tid=9;assert(ws63_parent_unpair_poll(&u,101)==AUDIO_E_CONTEXT);tid=15;
    irq=1;ws63_parent_unpair_notify(&u,&peer,0);irq=0;assert(ws63_parent_unpair_poll(&u,101)==AUDIO_E_CONTEXT);
    reset();begin();record=0;ws63_parent_unpair_notify(&u,&peer,0);command_queue=AUDIO_E_RESOURCE;
    assert(ws63_parent_unpair_poll(&u,101)==AUDIO_E_RESOURCE && u.state!=2);
    reset();record=0;begin();assert(!u.initial_record);ws63_parent_unpair_notify(&u,&peer,0);
    assert(ws63_parent_unpair_poll(&u,101)==AUDIO_OK);
    puts("one-peer unpair request/callback/drain coordinator PASS (models only)");return 0;
}
