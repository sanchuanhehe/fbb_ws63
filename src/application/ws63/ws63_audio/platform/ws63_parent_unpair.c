#include "ws63_parent_unpair.h"
#include "ws63_native_connection.h"
#include "ws63_native_security_queue.h"
#include "ws63_native_sm_timer.h"
#include "ws63_native_hci_owner.h"
#include "soc_osal.h"
#include <string.h>
extern void *gle_device_link_get_by_rmt_addr(const uint8_t *);
extern void *gle_dm_secu_link_find_by_rmt_addr(const uint8_t *);
static audio_result unpair_queues(void)
{
    audio_result r=ws63_native_connection_quiescent();
    if(r==AUDIO_OK)r=ws63_native_security_queue_quiescent();
    if(r==AUDIO_OK)r=ws63_native_sm_timer_quiescent();
    if(r==AUDIO_OK)r=ws63_native_hci_owner_quiescent();
    return r;
}
audio_result ws63_parent_unpair_begin(ws63_parent_unpair *u,const sle_addr_t *peer,uint64_t now)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!u || !peer || peer->type || now>UINT64_MAX-5000000u)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(u->state)r=AUDIO_E_STATE;
    else if(gle_device_link_get_by_rmt_addr(peer->addr))r=AUDIO_E_BUSY;
    else r=unpair_queues();
    if(r==AUDIO_OK) {
        u->peer=*peer;u->task=osal_get_current_tid();u->last_us=now;u->deadline_us=now+5000000u;
        u->initial_record=gle_dm_secu_link_find_by_rmt_addr(peer->addr)!=NULL;
        u->state=1;u->issuing=1;
    }
    osal_irq_restore(k);if(r!=AUDIO_OK)return r;
    errcode_t api=sle_remove_paired_remote_device(&u->peer);
    k=osal_irq_lock();u->api_status=api;u->issuing=0;
    if(api && !u->fault)u->fault=AUDIO_E_SECURITY;
    r=u->fault;osal_irq_restore(k);return r;
}
void ws63_parent_unpair_notify(ws63_parent_unpair *u,const sle_addr_t *peer,errcode_t status)
{
    if(!u)return;
    unsigned k=osal_irq_lock();
    if(!u->state) { osal_irq_restore(k);return; }
    if(osal_in_interrupt() || !peer)u->fault=AUDIO_E_CONTEXT;
    else if(peer->type!=u->peer.type || memcmp(peer->addr,u->peer.addr,6)) {
        if(u->foreign!=UINT32_MAX)++u->foreign;
    } else if(u->seen || u->state!=1)u->fault=AUDIO_E_DATA;
    else { u->seen=1;u->callback_status=status;if(status)u->fault=AUDIO_E_SECURITY; }
    osal_irq_restore(k);
}
audio_result ws63_parent_unpair_poll(ws63_parent_unpair *u,uint64_t now)
{
    if(!u || osal_in_interrupt() || u->task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_BUSY;
    if(u->fault)r=u->fault;
    else if(!u->state)r=AUDIO_E_STATE;
    else if(now<u->last_us)r=u->fault=AUDIO_E_STALE;
    else if(u->state==2)r=AUDIO_OK;
    else if(now>=u->deadline_us)r=u->fault=AUDIO_E_TIMEOUT;
    else if(!u->issuing && u->seen) {
        r=unpair_queues();
        if(r==AUDIO_OK && (gle_device_link_get_by_rmt_addr(u->peer.addr) ||
            gle_dm_secu_link_find_by_rmt_addr(u->peer.addr)))r=AUDIO_E_BUSY;
        if(r==AUDIO_OK)u->state=2;
        else if(r!=AUDIO_E_BUSY)u->fault=r;
    }
    if(now>=u->last_us)u->last_us=now;
    osal_irq_restore(k);return r;
}
