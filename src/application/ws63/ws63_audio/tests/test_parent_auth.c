/* SDK, native security state and media fences are models; no RF claims. */
#include "ws63_parent_auth.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static ws63_parent_auth a;
static unsigned fixture_algorithm=1;
static unsigned locks,irq,submits,inline_events,auth,encrypted,record_present=1;
#ifndef WS63_AUDIO_PCM_AUTH_BUDGET
uint64_t uapi_tcxo_get_us(void) { return 1000; } /* unused unless an IOB live rejection */
#endif
static long tid=10;
static int alive=1;
static audio_result empty_media;
static unsigned empty_checks;
static audio_result media,rx,commands,notifications,snapshot,parent_gone,peer_gone,security_commands,security_timers,crypto_workers,crypto_tasks,aes_queue,aes_tasks,crypto_messages,ecc_boundary,host_mp;
static errcode_t api;
static ws63_iob_parent parent;
static sle_addr_t peer={.type=0,.addr={2,0x63,0,0,0,2}};
static sle_auth_info_evt_t info;
uint8_t ws63_test_em[2048],g_max_nb_active_link=8;
uint32_t g_em_size=sizeof(ws63_test_em);
uint16_t g_em_comm_sed_offset=128;
void *evt_task_comm_env_get(uint16_t h) { (void)h;return NULL; }
void *lm_comm_get_desc_env(uint16_t h) { (void)h;return NULL; }
#ifdef WS63_AUDIO_VENDOR_AC2
uint8_t em_get_sed_type(uint16_t h) { return h==3?7:0; }
#else
uint8_t em_get_sed_type(uint16_t h) { (void)h;return 0; }
#endif
void encrypt_set_ccmctr_initial_vector(unsigned a0,uint16_t a1,const uint8_t *a2)
{ (void)a0;(void)a1;(void)a2;assert(0); }
void encrypt_enable_ccmctr_enc(unsigned a0,unsigned a1,uint16_t a2,unsigned a3,unsigned a4)
{ (void)a0;(void)a1;(void)a2;(void)a3;(void)a4;assert(0); }
void lm_gle_acb_set_iv(unsigned,uint16_t,uint8_t *);
void __wrap_encrypt_set_ccmctr_session_key(unsigned,uint16_t,const uint8_t *);
void native_lm_gle_acb_set_iv(unsigned alg,uint16_t h,uint8_t *iv)
{ assert(alg==fixture_algorithm && h==3);iv[0]^=0x63; }
void __real_encrypt_set_ccmctr_session_key(unsigned alg,uint16_t h,const uint8_t *key)
{ assert(alg==fixture_algorithm && h==3 && key[0]==0x12); }
unsigned osal_irq_lock(void) { return locks++; }
void osal_irq_restore(unsigned k) { assert(locks==k+1);locks=k; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
audio_result audio_service_session_media_quiescent(uint32_t gen) { assert(gen==9);return media; }
audio_result audio_service_session_security_quiescent(uint32_t gen) { assert(gen==9);++empty_checks;return empty_media; }
audio_result ws63_native_hci_rx_quiescent(uint16_t h) { assert(h==3);return rx; }
audio_result ws63_native_sm_timer_quiescent(void) { return security_timers; }
audio_result ws63_native_security_queue_quiescent(void) { return security_commands; }
audio_result ws63_native_hci_owner_quiescent(void) { return commands; }
audio_result ws63_native_connection_quiescent(void) { return notifications; }
audio_result ws63_native_crypto_worker_quiescent(void) { return crypto_workers; }
audio_result ws63_native_crypto_tasks_quiescent(void) { return crypto_tasks; }
audio_result ws63_native_aes_quiescent(void) { return aes_queue; }
audio_result ws63_native_aes_tasks_quiescent(void) { return aes_tasks; }
audio_result ws63_native_crypto_messages_quiescent(void) { return crypto_messages; }
audio_result ws63_native_task_heap_quiescent(void) {return AUDIO_OK;}
audio_result ws63_native_ecc_quiescent(void) {return ecc_boundary;}
audio_result ws63_native_host_mp_quiescent(void) {return host_mp;}
audio_result ws63_crypto_epoch_bind(uint16_t h,uint32_t g) {assert(h==3 && g==9);return AUDIO_OK;}
audio_result ws63_crypto_epoch_close(uint16_t h,uint32_t g) {assert(h==3 && g==9 && parent_gone==AUDIO_OK && peer_gone==AUDIO_OK);return AUDIO_OK;}
audio_result ws63_crypto_epoch_retire(uint16_t h,uint32_t g) {assert(h==3 && g==9 && !record_present);return AUDIO_OK;}

int ws63_native_llcp_parent_alive(uint16_t h,uint32_t gen) { assert(h==3 && gen==9);return alive; }
audio_result ws63_native_llcp_quiescent(uint16_t h,uint32_t gen) { assert(h==3 && gen==9);return parent_gone; }
audio_result ws63_native_llcp_peer_quiescent(const uint8_t p[6],uint32_t gen)
{ assert(!memcmp(p,peer.addr,6) && gen==9);return peer_gone; }
audio_result ws63_native_llcp_parent(uint16_t h,uint32_t gen,ws63_iob_parent *out)
{ assert(locks && h==3 && gen==9);if(!snapshot)*out=parent;return snapshot; }
unsigned gle_sm_link_is_authenticated(uint16_t h) { assert(locks && h==3);return auth; }
unsigned gle_sm_link_is_encrypted(uint16_t h) { assert(locks && h==3);return encrypted; }
void *gle_dm_secu_link_find_by_handle(uint16_t h) { assert(locks && h==3);return record_present?&parent:NULL; }
static void notify(void)
{
    long saved=tid;tid=20;
    ws63_parent_auth_notify(&a,7,&peer,0,&info);
    ws63_parent_auth_pair_notify(&a,7,&peer,0);
    tid=saved;
}
errcode_t sle_pair_remote_device(const sle_addr_t *p)
{
    assert(!locks && tid==10 && !memcmp(p,&peer,sizeof(peer)));
    assert(a.issuing && a.state==WS63_AUTH_WAITING);++submits;
    if(inline_events) {
        notify();auth=encrypted=1;parent.protection=0x300;
        assert(ws63_parent_auth_poll(&a,101)==AUDIO_E_BUSY); /* API has not returned */
    }
    return api;
}
static void reset(void)
{
    if(a.material.bound) {
        tid=10;irq=0;
        if(a.state!=WS63_AUTH_FAILED) (void)ws63_parent_auth_cancel(&a);
        media=empty_media=rx=commands=notifications=security_commands=security_timers=crypto_workers=crypto_tasks=aes_queue=aes_tasks=crypto_messages=ecc_boundary=host_mp=parent_gone=peer_gone=AUDIO_OK;record_present=0;
        assert(ws63_parent_auth_retire(&a)==AUDIO_OK);
    }
    assert(!locks);memset(&a,0,sizeof(a));memset(&parent,0,sizeof(parent));
    parent.acb=3;parent.reference.generation=9;memcpy(parent.peer,peer.addr,6);
    memset(&info,0,sizeof(info));memset(info.link_key,0xa7,sizeof(info.link_key));
    info.crypto_algo=1;info.key_deriv_algo=2;info.integr_chk_ind=1;info.is_bond=0;
    locks=irq=submits=inline_events=auth=encrypted=0;tid=10;alive=1;record_present=1;
    media=empty_media=rx=commands=notifications=security_commands=security_timers=crypto_workers=crypto_tasks=aes_queue=aes_tasks=crypto_messages=ecc_boundary=host_mp=snapshot=AUDIO_OK;api=0;empty_checks=0;
    parent_gone=peer_gone=AUDIO_E_BUSY;
}
static void arm(void)
{
    assert(ws63_parent_auth_arm(&a,7,3,9,&peer)==AUDIO_OK);
    uint8_t key[16]={0x12},iv[8]={0x34};
    __wrap_encrypt_set_ccmctr_session_key(fixture_algorithm,3,key);lm_gle_acb_set_iv(fixture_algorithm,3,iv);
    assert(a.material.key_seen && a.material.iv_seen && a.material.iv_basis[0]==0x34);
}
static void begin(void) { arm();assert(ws63_parent_auth_begin(&a,1,100)==AUDIO_OK); }
static void complete(void)
{
    notify();auth=encrypted=1;parent.protection=0x300;
    assert(ws63_parent_auth_poll(&a,200)==AUDIO_OK && a.state==WS63_AUTH_CONFIRMED);
    /* No retained copy of the SDK's 16-byte key, even after success. */
    const unsigned char *bytes=(const unsigned char *)&a;
    for(size_t i=0;i+sizeof(info.link_key)<=sizeof(a);i++)
        assert(memcmp(bytes+i,info.link_key,sizeof(info.link_key)));
}
static void retire(void)
{
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY);
    parent_gone=AUDIO_OK;assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY);
    peer_gone=AUDIO_OK;assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY); /* SM record */
    record_present=0;notifications=AUDIO_E_BUSY;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY);
    notifications=AUDIO_OK;ws63_parent_crypto held=a.material;security_commands=AUDIO_E_BUSY;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY && !memcmp(&held,&a.material,sizeof(held)));
    security_commands=AUDIO_E_RESOURCE;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_RESOURCE && !memcmp(&held,&a.material,sizeof(held)));
    security_commands=AUDIO_OK;security_timers=AUDIO_E_BUSY;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY && !memcmp(&held,&a.material,sizeof(held)));
    security_timers=AUDIO_E_RESOURCE;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_RESOURCE && !memcmp(&held,&a.material,sizeof(held)));
    security_timers=AUDIO_OK;commands=AUDIO_E_BUSY;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY);
    commands=AUDIO_OK;rx=AUDIO_E_BUSY;assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY);
    rx=AUDIO_OK;crypto_workers=AUDIO_E_BUSY;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY && !memcmp(&held,&a.material,sizeof(held)));
    crypto_workers=AUDIO_E_RESOURCE;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_RESOURCE && !memcmp(&held,&a.material,sizeof(held)));
    crypto_workers=AUDIO_OK;crypto_tasks=AUDIO_E_BUSY;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY && !memcmp(&held,&a.material,sizeof(held)));
    crypto_tasks=AUDIO_E_RESOURCE;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_RESOURCE && !memcmp(&held,&a.material,sizeof(held)));
    crypto_tasks=AUDIO_OK;aes_queue=AUDIO_E_BUSY;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY && !memcmp(&held,&a.material,sizeof(held)));
    aes_queue=AUDIO_E_RESOURCE;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_RESOURCE && !memcmp(&held,&a.material,sizeof(held)));
    aes_queue=AUDIO_OK;aes_tasks=AUDIO_E_BUSY;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY && !memcmp(&held,&a.material,sizeof(held)));
    aes_tasks=AUDIO_E_RESOURCE;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_RESOURCE && !memcmp(&held,&a.material,sizeof(held)));
    aes_tasks=AUDIO_OK;crypto_messages=AUDIO_E_BUSY;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY && !ws63_parent_crypto_cleared(&a.material));
    crypto_messages=AUDIO_E_RESOURCE;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_RESOURCE && !ws63_parent_crypto_cleared(&a.material));
    crypto_messages=AUDIO_OK;ecc_boundary=AUDIO_E_BUSY;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY && !memcmp(&held,&a.material,sizeof(held)));
    ecc_boundary=AUDIO_E_RESOURCE;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_RESOURCE && !memcmp(&held,&a.material,sizeof(held)));
    ecc_boundary=AUDIO_OK;host_mp=AUDIO_E_BUSY;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY && !ws63_parent_crypto_cleared(&a.material));
    host_mp=AUDIO_E_RESOURCE;
    assert(ws63_parent_auth_retire(&a)==AUDIO_E_RESOURCE && !ws63_parent_crypto_cleared(&a.material));
    host_mp=AUDIO_OK;media=AUDIO_E_BUSY;assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY);
    media=AUDIO_OK;assert(ws63_parent_auth_retire(&a)==AUDIO_OK && a.state==WS63_AUTH_RETIRED);
    for(unsigned i=0;i<sizeof(a.material.session_key);i++)assert(!a.material.session_key[i]);
    for(unsigned i=0;i<sizeof(a.material.iv_basis);i++)assert(!a.material.iv_basis[i]);
    assert(a.material.retired && !a.material.bound && !a.material.sealed);
    ws63_parent_auth saved=a;notify();assert(!memcmp(&saved,&a,sizeof(a)));
    assert(ws63_parent_auth_arm(&a,7,3,10,&peer)==AUDIO_E_STATE); /* no old callback retagging */
}
static void before_media(void)
{
    for(unsigned initiator=0;initiator<2;initiator++) {
        reset();media=AUDIO_E_STALE;empty_media=AUDIO_E_BUSY;
        assert(ws63_parent_auth_arm_before_media(&a,7,3,9,&peer)==AUDIO_E_BUSY);
        assert(a.state==WS63_AUTH_IDLE && !a.material.bound && !submits);
        empty_media=AUDIO_OK;
        assert(ws63_parent_auth_arm_before_media(&a,7,3,9,&peer)==AUDIO_OK && a.before_media);
        uint8_t key[16]={0x12},iv[8]={0x34};
        __wrap_encrypt_set_ccmctr_session_key(1,3,key);lm_gle_acb_set_iv(1,3,iv);
        empty_media=AUDIO_E_BUSY;
        assert(ws63_parent_auth_begin(&a,(int)initiator,100)==AUDIO_E_BUSY && !submits);
        empty_media=AUDIO_OK;
        assert(ws63_parent_auth_begin(&a,(int)initiator,100)==AUDIO_OK && submits==initiator);
        if(initiator)complete();else { assert(ws63_parent_auth_cancel(&a)==AUDIO_E_CANCELLED); }
        parent_gone=peer_gone=AUDIO_OK;record_present=0;empty_media=AUDIO_E_BUSY;
        assert(ws63_parent_auth_retire(&a)==AUDIO_E_BUSY && a.material.bound);
        empty_media=AUDIO_OK;
        assert(ws63_parent_auth_retire(&a)==AUDIO_OK && !a.material.bound && empty_checks>=5);
        assert(ws63_parent_auth_arm_before_media(&a,7,3,9,&peer)==AUDIO_E_STATE);
    }
    reset();encrypted=auth=1;
    assert(ws63_parent_auth_arm_before_media(&a,7,3,9,&peer)==AUDIO_E_SECURITY);
    assert(a.before_media && a.state==WS63_AUTH_FAILED);
    media=AUDIO_E_STALE;parent_gone=peer_gone=AUDIO_OK;record_present=0;
    assert(ws63_parent_auth_retire(&a)==AUDIO_OK); /* failed before any media bind */
    reset();
}
int main(void)
{
    before_media();
    reset();inline_events=1;begin();assert(submits==1);
    notifications=AUDIO_E_BUSY;assert(ws63_parent_auth_poll(&a,200)==AUDIO_E_BUSY);
    notifications=AUDIO_OK;assert(ws63_parent_auth_poll(&a,201)==AUDIO_OK);
    assert(a.completed_us==201);retire();
    reset();arm();notify();auth=encrypted=1;parent.protection=0x300;
    assert(ws63_parent_auth_begin(&a,0,100)==AUDIO_OK && submits==0);
    assert(ws63_parent_auth_poll(&a,200)==AUDIO_OK);retire(); /* T receives before local begin */
    reset();arm();media=AUDIO_E_BUSY;
    assert(ws63_parent_auth_begin(&a,1,100)==AUDIO_E_BUSY && submits==0 && a.state==WS63_AUTH_ARMED);
    media=AUDIO_OK;assert(ws63_parent_auth_begin(&a,1,100)==AUDIO_OK);
    assert(ws63_parent_auth_begin(&a,1,101)==AUDIO_E_STATE && submits==1);
    complete();notifications=AUDIO_E_BUSY;
    assert(ws63_parent_auth_poll(&a,201)==AUDIO_E_BUSY && !a.fault);
    notifications=AUDIO_OK;auth=encrypted=0;parent.protection=0;
    assert(ws63_parent_auth_poll(&a,201)==AUDIO_E_SECURITY);retire();
    reset();begin();notify();auth=encrypted=1; /* callback/state alone is insufficient */
    assert(ws63_parent_auth_poll(&a,200)==AUDIO_E_BUSY);
    parent.protection=0x100;assert(ws63_parent_auth_poll(&a,201)==AUDIO_E_BUSY);
    parent.protection=0x300;assert(ws63_parent_auth_poll(&a,202)==AUDIO_OK);retire();
    reset();begin();notify();auth=encrypted=1;parent.protection=0x300;
    assert(ws63_parent_auth_poll(&a,10000100)==AUDIO_E_TIMEOUT); /* success at deadline loses */
    assert(ws63_parent_auth_cancel(&a)==AUDIO_E_TIMEOUT);retire();assert(a.fault==AUDIO_E_TIMEOUT);
    reset();inline_events=1;api=17;arm();
    assert(ws63_parent_auth_begin(&a,1,100)==AUDIO_E_SECURITY && a.api_status==17);
    assert(ws63_parent_auth_poll(&a,200)==AUDIO_E_SECURITY);retire();
    reset();begin();assert(ws63_parent_auth_cancel(&a)==AUDIO_E_CANCELLED);
    notify();assert(!a.auth_seen && !a.pair_seen);retire();assert(a.fault==AUDIO_E_CANCELLED);
    reset();begin();alive=0;assert(ws63_parent_auth_poll(&a,200)==AUDIO_E_STATE);retire();
    reset();begin();assert(ws63_parent_auth_poll(&a,99)==AUDIO_E_STALE);retire();
    reset();begin();tid=20;assert(ws63_parent_auth_poll(&a,200)==AUDIO_E_CONTEXT);
    tid=10;irq=1;assert(ws63_parent_auth_cancel(&a)==AUDIO_E_CONTEXT);irq=0;
    ws63_parent_auth_notify(&a,8,&peer,0,&info);assert(a.foreign_callbacks==1 && !a.auth_seen);
    complete();retire();
    for(unsigned fault=0;fault<9;fault++) {
        reset();begin();sle_addr_t wrong=peer;wrong.addr[5]^=1;
        if(fault==0)ws63_parent_auth_notify(&a,7,NULL,0,&info);
        if(fault==1)ws63_parent_auth_notify(&a,7,&wrong,0,&info);
        if(fault==2)ws63_parent_auth_notify(&a,7,&peer,0,NULL);
        if(fault==3) { irq=1;notify();irq=0; }
        if(fault==4) { notify();ws63_parent_auth_pair_notify(&a,7,&peer,0); }
        if(fault==5) { notify();ws63_parent_auth_notify(&a,7,&peer,0,&info); }
        if(fault==6)ws63_parent_auth_notify(&a,7,&peer,9,NULL);
        if(fault==7)ws63_parent_auth_pair_notify(&a,7,&peer,10);
        if(fault==8) { wrong=peer;wrong.type=1;ws63_parent_auth_pair_notify(&a,7,&wrong,0); }
        assert(ws63_parent_auth_poll(&a,200)==AUDIO_E_SECURITY);retire();
    }
    /* Existing native auth is not a fabricated new authentication callback.
     * Both initiator and passive peer still need actual encryption completion,
     * live identity/security and all retirement fences. */
    for(unsigned initiator=0;initiator<2;initiator++) {
        reset();auth=1;arm();assert(a.initial_authenticated && !a.auth_seen);
        assert(ws63_parent_auth_begin(&a,(int)initiator,100)==AUDIO_OK && submits==initiator);
        encrypted=1;parent.protection=0x300;
        assert(ws63_parent_auth_poll(&a,200)==AUDIO_E_BUSY); /* state alone insufficient */
        ws63_parent_auth_pair_notify(&a,7,&peer,0);
        assert(ws63_parent_auth_poll(&a,201)==AUDIO_OK && !a.auth_seen);
        retire();
    }
    reset();auth=encrypted=1;assert(ws63_parent_auth_arm(&a,7,3,9,&peer)==AUDIO_E_SECURITY);retire();
    reset();parent.protection=0x300;assert(ws63_parent_auth_arm(&a,7,3,9,&peer)==AUDIO_E_SECURITY);retire();
    reset();auth=1;begin();ws63_parent_auth_pair_notify(&a,7,&peer,9);
    assert(ws63_parent_auth_poll(&a,200)==AUDIO_E_SECURITY);retire();
    reset();auth=1;begin();ws63_parent_auth_pair_notify(&a,7,&peer,0);auth=0;
    assert(ws63_parent_auth_poll(&a,200)==AUDIO_E_BUSY);
    assert(ws63_parent_auth_poll(&a,10000100)==AUDIO_E_TIMEOUT);retire();
    reset();begin();ws63_parent_auth_pair_notify(&a,7,&peer,0);auth=encrypted=1;parent.protection=0x300;
    assert(ws63_parent_auth_poll(&a,200)==AUDIO_E_BUSY); /* fresh path still requires auth callback */
    assert(ws63_parent_auth_cancel(&a)==AUDIO_E_CANCELLED);retire();
    reset();snapshot=AUDIO_E_BUSY;assert(ws63_parent_auth_arm(&a,7,3,9,&peer)==AUDIO_E_BUSY);
    assert(a.state==WS63_AUTH_IDLE);snapshot=AUDIO_OK;arm();
    assert(ws63_parent_auth_begin(&a,1,UINT64_MAX)==AUDIO_E_ARGUMENT && !submits);
    reset();parent.reference.generation=10;
    assert(ws63_parent_auth_arm(&a,7,3,9,&peer)==AUDIO_E_STALE && !submits);
    reset();begin();notify();auth=2;
    assert(ws63_parent_auth_poll(&a,200)==AUDIO_E_DATA);retire();
    reset();begin();complete();ws63_parent_auth_pair_notify(&a,7,&peer,9);
    retire();assert(a.fault==AUDIO_E_SECURITY); /* late duplicate cannot become clean retirement */
    puts("parent auth identity, callback preemption, bounded metadata, native state and no-reuse retirement: PASS (host models)");
    return 0;
}
