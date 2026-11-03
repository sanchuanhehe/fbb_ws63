#include "ws63_parent_auth.h"
#include "ws63_native_hci_owner.h"
#include "ws63_native_hci_rx.h"
#include "ws63_native_security_queue.h"
#include "ws63_native_sm_timer.h"
#include "ws63_native_connection.h"
#include "audio_service_session.h"
#include "soc_osal.h"
#include <string.h>

/* Pinned libbth_gle: find_by_handle follows security-record+88 -> Host+18,
 * the SAME native ACB verified by the LLCP binding, not the SDK conn_id.
 * Predicates return 0/1 from record state. See security-abi.txt; no private
 * record/key dereference here, and no inference about IOB cipher/MIC. */
extern unsigned gle_sm_link_is_authenticated(uint16_t);
extern unsigned gle_sm_link_is_encrypted(uint16_t);
extern void *gle_dm_secu_link_find_by_handle(uint16_t);

static int context(const ws63_parent_auth *a)
{ return a && !osal_in_interrupt() && a->task==osal_get_current_tid(); }
static audio_result fail(ws63_parent_auth *a,audio_result r)
{
    if(!a->fault)a->fault=r;
    ws63_parent_crypto_invalidate(&a->material,a->fault);
    a->state=WS63_AUTH_FAILED;return a->fault;
}
static __attribute__((noinline)) audio_result parent_auth_queues(uint16_t acb)
{
    audio_result r=ws63_native_connection_quiescent();
    if(r==AUDIO_OK)r=ws63_native_security_queue_quiescent();
    if(r==AUDIO_OK)r=ws63_native_sm_timer_quiescent();
    if(r==AUDIO_OK)r=ws63_native_hci_owner_quiescent();
    if(r==AUDIO_OK)r=ws63_native_hci_rx_quiescent(acb);
    return r;
}
/* Caller holds IRQ exclusion across identity snapshot and native predicates. */
static __attribute__((noinline)) audio_result parent_auth_observe(ws63_parent_auth *a)
{
    audio_result r=ws63_native_llcp_parent(a->acb,a->generation,&a->observed);
    if(r!=AUDIO_OK)return r;
    if(a->observed.acb!=a->acb || a->observed.reference.generation!=a->generation ||
       a->observed.address_type!=a->peer.type || memcmp(a->observed.peer,a->peer.addr,6))return AUDIO_E_STALE;
    unsigned auth=gle_sm_link_is_authenticated(a->acb),enc=gle_sm_link_is_encrypted(a->acb);
    if(auth>1 || enc>1 || (enc && !auth))return AUDIO_E_DATA;
    a->authenticated=(uint8_t)auth;a->encrypted=(uint8_t)enc;
    a->protection=a->observed.protection;return AUDIO_OK;
}
audio_result ws63_parent_auth_arm(ws63_parent_auth *a,uint16_t conn,uint16_t acb,
    uint32_t gen,const sle_addr_t *peer)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!a || !gen || !peer || peer->type>1)return AUDIO_E_ARGUMENT;
    if(a->state!=WS63_AUTH_IDLE)return AUDIO_E_STATE; /* intentionally no reuse */
    unsigned k=osal_irq_lock();
    a->task=osal_get_current_tid();a->connection=conn;a->acb=acb;a->generation=gen;a->peer=*peer;
    audio_result r=parent_auth_observe(a);
    /* A pinned native state5 may predate this connection's application flow.
     * pairing_start_core(state5) requests encryption without a new auth event.
     * Keep that evidence separate; never manufacture auth_seen. Actual active
     * encryption/protection still cannot enter the plaintext PCM experiment. */
    if(r==AUDIO_OK && (a->encrypted || a->protection))r=AUDIO_E_SECURITY;
    if(r==AUDIO_OK)r=ws63_parent_crypto_bind(&a->material,acb,gen);
    if(r==AUDIO_OK) {
        a->initial_authenticated=a->authenticated;a->state=WS63_AUTH_ARMED;
    }
    else if(r!=AUDIO_E_BUSY && r!=AUDIO_E_STALE)fail(a,r);
    osal_irq_restore(k);return r;
}
audio_result ws63_parent_auth_arm_before_media(ws63_parent_auth *a,uint16_t conn,uint16_t acb,
    uint32_t gen,const sle_addr_t *peer)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!a || !gen || !peer || peer->type>1)return AUDIO_E_ARGUMENT;
    if(a->state!=WS63_AUTH_IDLE)return AUDIO_E_STATE;
    audio_result r=audio_service_session_security_quiescent(gen);
    if(r!=AUDIO_OK)return r;
    a->before_media=1;
    return ws63_parent_auth_arm(a,conn,acb,gen,peer);
}
audio_result ws63_parent_auth_begin(ws63_parent_auth *a,int initiate,uint64_t now)
{
    if(!context(a))return AUDIO_E_CONTEXT;
    if((initiate!=0 && initiate!=1) || now>UINT64_MAX-10000000u)return AUDIO_E_ARGUMENT;
    if(a->state!=WS63_AUTH_ARMED)return AUDIO_E_STATE;
    audio_result r=a->before_media?audio_service_session_security_quiescent(a->generation):
        audio_service_session_media_quiescent(a->generation);if(r!=AUDIO_OK)return r;
    unsigned k=osal_irq_lock();
    if(a->notification_error || (a->auth_seen && a->auth_status) || (a->pair_seen && a->pair_status))r=fail(a,AUDIO_E_SECURITY);
    else if(!ws63_native_llcp_parent_alive(a->acb,a->generation))r=fail(a,AUDIO_E_STATE);
    else {
        a->requested_us=a->last_us=now;a->deadline_us=now+10000000u;
        a->initiator=(uint8_t)initiate;a->issuing=(uint8_t)initiate;a->state=WS63_AUTH_WAITING;
    }
    osal_irq_restore(k);
    if(r!=AUDIO_OK || !initiate)return r;
    /* No IRQ lock held over the SDK. SLE task may preempt here and notify. */
    errcode_t result=sle_pair_remote_device(&a->peer);
    k=osal_irq_lock();a->api_status=result;a->issuing=0;
    r=a->fault?a->fault:result?fail(a,AUDIO_E_SECURITY):AUDIO_OK;
    osal_irq_restore(k);return r;
}
static int notification(ws63_parent_auth *a,uint16_t conn,const sle_addr_t *peer)
{
    if(a->state!=WS63_AUTH_ARMED && a->state!=WS63_AUTH_WAITING && a->state!=WS63_AUTH_CONFIRMED)return 0;
    if(conn!=a->connection) { if(a->foreign_callbacks!=UINT32_MAX)++a->foreign_callbacks;return 0; }
    if(osal_in_interrupt() || !peer || peer->type!=a->peer.type || memcmp(peer->addr,a->peer.addr,6)) {
        a->notification_error=1;return 0;
    }
    return 1;
}
void ws63_parent_auth_notify(ws63_parent_auth *a,uint16_t conn,const sle_addr_t *peer,
    errcode_t status,const sle_auth_info_evt_t *value)
{
    if(!a)return;
    unsigned k=osal_irq_lock();
    if(notification(a,conn,peer)) {
        if(a->auth_seen || (!status && !value))a->notification_error=1;
        else {
            a->auth_seen=1;a->auth_status=status;
            if(!status) {
                /* Deliberately never copy, retain or print value->link_key. */
                a->crypto_algo=value->crypto_algo;a->key_deriv_algo=value->key_deriv_algo;
                a->integr_chk_ind=value->integr_chk_ind;a->is_bond=value->is_bond;
            }
        }
    }
    osal_irq_restore(k);
}
void ws63_parent_auth_pair_notify(ws63_parent_auth *a,uint16_t conn,const sle_addr_t *peer,errcode_t status)
{
    if(!a)return;
    unsigned k=osal_irq_lock();
    if(notification(a,conn,peer)) {
        if(a->pair_seen)a->notification_error=1;
        else { a->pair_seen=1;a->pair_status=status; }
    }
    osal_irq_restore(k);
}
audio_result ws63_parent_auth_poll(ws63_parent_auth *a,uint64_t now)
{
    if(!context(a))return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_BUSY;
    if(a->state==WS63_AUTH_FAILED)r=a->fault;
    else if(a->state!=WS63_AUTH_WAITING && a->state!=WS63_AUTH_CONFIRMED)r=AUDIO_E_STATE;
    else if(a->issuing)r=AUDIO_E_BUSY;
    else if(a->material.fault)r=fail(a,a->material.fault);
    else if(now<a->last_us)r=fail(a,AUDIO_E_STALE);
    else if(a->notification_error || (a->auth_seen && a->auth_status) || (a->pair_seen && a->pair_status))r=fail(a,AUDIO_E_SECURITY);
    else if(!ws63_native_llcp_parent_alive(a->acb,a->generation))r=fail(a,AUDIO_E_STATE);
    else if(a->state==WS63_AUTH_WAITING && now>=a->deadline_us)r=fail(a,AUDIO_E_TIMEOUT);
    else if((a->auth_seen || a->initial_authenticated) && a->pair_seen) {
        r=parent_auth_queues(a->acb);
        if(r==AUDIO_OK)r=parent_auth_observe(a);
        if(r==AUDIO_OK && (!a->authenticated || !a->encrypted || (a->protection&0x0300u)!=0x0300u)) {
            if(a->state==WS63_AUTH_CONFIRMED)r=fail(a,AUDIO_E_SECURITY);
            else r=AUDIO_E_BUSY;
        }
        if(r==AUDIO_OK)r=ws63_parent_crypto_seal(&a->material);
        if(r==AUDIO_OK) {
            if(!a->completed_us)a->completed_us=now;
            a->state=WS63_AUTH_CONFIRMED;
        } else if(r!=AUDIO_E_BUSY && r!=AUDIO_E_STALE)r=fail(a,r);
        else r=AUDIO_E_BUSY;
        /* Unrelated queued work is BUSY, not evidence of security loss. */
    }
    if(now>=a->last_us)a->last_us=now;
    osal_irq_restore(k);return r;
}
audio_result ws63_parent_auth_cancel(ws63_parent_auth *a)
{
    if(!context(a))return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_STATE;
    if(a->state==WS63_AUTH_ARMED || a->state==WS63_AUTH_WAITING || a->state==WS63_AUTH_CONFIRMED)
        r=fail(a,AUDIO_E_CANCELLED);
    else if(a->state==WS63_AUTH_FAILED)r=a->fault;
    osal_irq_restore(k);return r;
}
audio_result ws63_parent_auth_retire(ws63_parent_auth *a)
{
    if(!context(a))return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(a->issuing)r=AUDIO_E_BUSY;
    else if(a->state==WS63_AUTH_RETIRED)r=AUDIO_OK;
    else if(a->state!=WS63_AUTH_FAILED && a->state!=WS63_AUTH_CONFIRMED)r=AUDIO_E_STATE;
    else {
        r=a->before_media?audio_service_session_security_quiescent(a->generation):
            audio_service_session_media_quiescent(a->generation);
        if(r==AUDIO_OK)r=ws63_native_llcp_quiescent(a->acb,a->generation);
        if(r==AUDIO_OK)r=ws63_native_llcp_peer_quiescent(a->peer.addr,a->generation);
        if(r==AUDIO_OK)r=parent_auth_queues(a->acb);
        if(r==AUDIO_OK && gle_dm_secu_link_find_by_handle(a->acb))r=AUDIO_E_BUSY;
        if(r==AUDIO_OK) {
            if(a->material.fault && !a->fault)a->fault=a->material.fault;
            r=ws63_parent_crypto_retire(&a->material);
        }
        if(r==AUDIO_OK) {
            if(a->notification_error && !a->fault)a->fault=AUDIO_E_SECURITY;
            a->state=WS63_AUTH_RETIRED;
        }
    }
    osal_irq_restore(k);return r;
}
