#include "ws63_parent_auth.h"
#include "ws63_native_hci_owner.h"
#include "ws63_native_hci_rx.h"
#include "ws63_native_security_queue.h"
#include "ws63_native_sm_timer.h"
#include "ws63_native_connection.h"
#include "ws63_native_crypto_worker.h"
#include "ws63_native_crypto_tasks.h"
#include "ws63_native_aes_quiet.h"
#include "ws63_native_aes_tasks.h"
#include "ws63_native_crypto_messages.h"
#include "ws63_native_crypto_epoch.h"
#include "ws63_native_task_heap.h"
#include "ws63_native_ecc_boundary.h"
#include "ws63_native_host_mp.h"
#include "audio_service_session.h"
#include "soc_osal.h"
#include <string.h>
#ifdef WS63_AUDIO_PCM_AUTH_BUDGET
#include "tcxo.h"
#endif

/* Pinned libbth_gle: find_by_handle follows security-record+88 -> Host+18,
 * the SAME native ACB verified by the LLCP binding, not the SDK conn_id.
 * Predicates return 0/1 from record state. See security-abi.txt; no private
 * record/key dereference here, and no inference about IOB cipher/MIC. */
extern unsigned gle_sm_link_is_authenticated(uint16_t);
extern unsigned gle_sm_link_is_encrypted(uint16_t);
extern void *gle_dm_secu_link_find_by_handle(uint16_t);

static int context(const ws63_parent_auth *a)
{ return a && !osal_in_interrupt() && a->task==osal_get_current_tid(); }
#ifdef WS63_AUDIO_PCM_AUTH_BUDGET
static __attribute__((noinline)) void auth_budget_stamp(ws63_auth_budget_record *s,unsigned n)
{
    if(!s)return;
    s->t[n]=uapi_tcxo_get_us();s->mask|=(uint8_t)(1u<<n);
}
static __attribute__((noinline)) ws63_auth_budget_record *auth_budget_begin(ws63_parent_auth *a)
{
    ws63_auth_budget *b=&a->budget;
    if(b->attempts==UINT32_MAX){b->saturated=1;return NULL;}
    ++b->attempts;
    if(b->active){++b->reentered;return NULL;}
    b->active=1;memset(&b->last,0,sizeof(b->last));b->last.call=b->attempts;b->last.phase=b->phase;
    auth_budget_stamp(&b->last,0);return &b->last;
}
static __attribute__((noinline)) void auth_budget_end(ws63_parent_auth *a,ws63_auth_budget_record *s)
{
    if(!s)return;
    auth_budget_stamp(s,7);
    ws63_auth_budget *b=&a->budget;uint64_t previous=0;
    if((s->mask&0xc7u)!=0xc7u)s->invalid|=16u;
    for(unsigned i=0;i<8;i++)if(s->mask&(1u<<i)) {
        if(!s->t[i])s->invalid|=1u;
        if(previous>s->t[i])s->invalid|=2u;
        previous=s->t[i];
    }
    if(s->t[0]<b->last_return_us)s->invalid|=4u;
    if(s->call!=b->attempts)s->invalid|=8u;
    if(s->before==WS63_AUTH_CONFIRMED)++b->confirmed;
    else if(s->before==WS63_AUTH_WAITING)++b->waiting;
    else ++b->other;
    if(s->invalid)++b->invalid;
    else {
        ++b->valid;
        if(s->phase==8 && s->before==WS63_AUTH_CONFIRMED) {
            ++b->media_valid;
            uint64_t inner=s->t[6]-s->t[1],outer=s->t[7]-s->t[0];
            unsigned bin=inner<100?0:inner<250?1:inner<500?2:inner<1000?3:
                inner<2000?4:inner<4000?5:inner<8000?6:7;
            ++b->bins[bin];
            if(!b->maximum.call || inner>b->inner_max_us){b->inner_max_us=inner;b->maximum=*s;}
            if(!b->outer_serial || outer>b->outer_max_us){b->outer_max_us=outer;b->outer_serial=s->call;}
        }
    }
    if(s->t[7]>b->last_return_us)b->last_return_us=s->t[7];
    b->active=0;
}
audio_result ws63_parent_auth_budget_phase(ws63_parent_auth *a,unsigned phase)
{
    if(!context(a))return AUDIO_E_CONTEXT;
    if(phase>99)return AUDIO_E_ARGUMENT;
    if(a->budget.active)return AUDIO_E_BUSY;
    a->budget.phase=phase;return AUDIO_OK;
}
audio_result ws63_parent_auth_budget_read(const ws63_parent_auth *a,ws63_auth_budget *out)
{
    if(!a || !out)return AUDIO_E_ARGUMENT;
    if(!context(a))return AUDIO_E_CONTEXT;
    if(a->budget.active)return AUDIO_E_BUSY;
    *out=a->budget;return AUDIO_OK;
}
#endif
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
    if(r==AUDIO_OK)r=ws63_native_crypto_worker_quiescent();
    if(r==AUDIO_OK)r=ws63_native_crypto_tasks_quiescent();
    if(r==AUDIO_OK)r=ws63_native_aes_tasks_quiescent();
    if(r==AUDIO_OK)r=ws63_native_aes_quiescent();
    if(r==AUDIO_OK)r=ws63_native_crypto_messages_quiescent();
    if(r==AUDIO_OK)r=ws63_native_task_heap_quiescent();
    if(r==AUDIO_OK)r=ws63_native_ecc_quiescent();
    if(r==AUDIO_OK)r=ws63_native_host_mp_quiescent();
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
        r=ws63_crypto_epoch_bind(acb,gen);
        if(r==AUDIO_OK)a->crypto_scope_bound=1;
        else (void)fail(a,r); /* private owner already bound: cleanup is mandatory */
    }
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
#ifdef WS63_AUDIO_PCM_AUTH_BUDGET
    ws63_auth_budget_record *sample=auth_budget_begin(a);
#define AUTH_STAMP(n) auth_budget_stamp(sample,n)
#else
#define AUTH_STAMP(n) ((void)0)
#endif
    unsigned k=osal_irq_lock();audio_result r=AUDIO_E_BUSY;
#ifdef WS63_AUDIO_PCM_AUTH_BUDGET
    AUTH_STAMP(1);if(sample)sample->before=(uint8_t)a->state;
#endif
    if(a->state==WS63_AUTH_FAILED)r=a->fault;
    else if(a->state!=WS63_AUTH_WAITING && a->state!=WS63_AUTH_CONFIRMED)r=AUDIO_E_STATE;
    else if(a->issuing)r=AUDIO_E_BUSY;
    else if(a->material.fault)r=fail(a,a->material.fault);
    else if(now<a->last_us)r=fail(a,AUDIO_E_STALE);
    else if(a->notification_error || (a->auth_seen && a->auth_status) || (a->pair_seen && a->pair_status))r=fail(a,AUDIO_E_SECURITY);
    else if(!ws63_native_llcp_parent_alive(a->acb,a->generation))r=fail(a,AUDIO_E_STATE);
    else if(a->state==WS63_AUTH_WAITING && now>=a->deadline_us)r=fail(a,AUDIO_E_TIMEOUT);
    else if((a->auth_seen || a->initial_authenticated) && a->pair_seen) {
        AUTH_STAMP(2);
        r=parent_auth_queues(a->acb);
        AUTH_STAMP(3);
        if(r==AUDIO_OK){r=parent_auth_observe(a);AUTH_STAMP(4);}
        if(r==AUDIO_OK && (!a->authenticated || !a->encrypted || (a->protection&0x0300u)!=0x0300u)) {
            if(a->state==WS63_AUTH_CONFIRMED)r=fail(a,AUDIO_E_SECURITY);
            else r=AUDIO_E_BUSY;
        }
#ifdef WS63_AUDIO_VENDOR_AC2
        /* Stock CM values are one-based. The native setter row is checked
         * by the crypto owner at seal and again on the protected child. */
        if(r==AUDIO_OK && !a->auth_seen)r=AUDIO_E_BUSY;
        if(r==AUDIO_OK && (a->initiator || a->foreign_callbacks || a->integr_chk_ind ||
           a->crypto_algo!=SLE_CRYTO_ALGO_AC2 || a->key_deriv_algo!=SLE_KEY_DERIV_ALGO_HA2 ||
           (a->protection&0x0f00u)!=0x0f00u || !ws63_native_hci_ac2_current(a->generation)))
            r=AUDIO_E_SECURITY;
#elif defined(WS63_AUDIO_VENDOR_AC1) || defined(WS63_AUDIO_PCM_GFSK2M_AC1)
        /* A support bitmap or a cached bond cannot establish that this
         * connection actually negotiated the protected diagnostic suite. */
        if(r==AUDIO_OK && !a->auth_seen)r=AUDIO_E_BUSY;
        if(r==AUDIO_OK && (a->integr_chk_ind ||
           a->crypto_algo!=SLE_CRYTO_ALGO_AC1 || a->key_deriv_algo!=SLE_KEY_DERIV_ALGO_HA1 ||
           (a->protection&0x0f00u)!=0x0f00u))r=AUDIO_E_SECURITY;
#ifdef WS63_AUDIO_COLD_AC1_RESPONDER
        if(r==AUDIO_OK && !ws63_native_hci_ac1_current(a->generation))r=AUDIO_E_SECURITY;
#endif
#ifdef WS63_AUDIO_PCM_GFSK2M_AC1
        /* The G negotiates normally. Both peers must agree with the actual
         * native SM4 setter selection before any media can be configured. */
        if(r==AUDIO_OK && (a->initiator!=(WS63_AUDIO_PCM_GFSK2M_AC1==1) ||
           (a->material.key_seen && a->material.algorithm!=0)))r=AUDIO_E_SECURITY;
#endif
#endif
        if(r==AUDIO_OK){r=ws63_parent_crypto_seal(&a->material);AUTH_STAMP(5);}
        if(r==AUDIO_OK) {
            if(!a->completed_us)a->completed_us=now;
            a->state=WS63_AUTH_CONFIRMED;
        } else if(r!=AUDIO_E_BUSY && r!=AUDIO_E_STALE)r=fail(a,r);
        else r=AUDIO_E_BUSY;
        /* Unrelated queued work is BUSY, not evidence of security loss. */
    }
    if(now>=a->last_us)a->last_us=now;
#ifdef WS63_AUDIO_PCM_AUTH_BUDGET
    if(sample) {
        if(!(sample->mask&4u))AUTH_STAMP(2);
        sample->after=(uint8_t)a->state;sample->result=r;AUTH_STAMP(6);
    }
#endif
    osal_irq_restore(k);
#ifdef WS63_AUDIO_PCM_AUTH_BUDGET
    auth_budget_end(a,sample);
#endif
#undef AUTH_STAMP
    return r;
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
        if(r==AUDIO_OK && a->crypto_scope_bound)r=ws63_crypto_epoch_close(a->acb,a->generation);
        if(r==AUDIO_OK)r=parent_auth_queues(a->acb);
        if(r==AUDIO_OK && gle_dm_secu_link_find_by_handle(a->acb))r=AUDIO_E_BUSY;
        if(r==AUDIO_OK && a->crypto_scope_bound)r=ws63_crypto_epoch_retire(a->acb,a->generation);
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
