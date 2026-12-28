#include "ws63_parent_crypto.h"
#include "audio_iob_syncword.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdalign.h>
static unsigned locks,irq,key_calls,iv_calls;
static uint64_t failure_clock=1000;
uint64_t uapi_tcxo_get_us(void) { assert(locks);return ++failure_clock; }
static int alive=1;
static uint16_t last_handle;
static unsigned last_algorithm;
static const uint8_t *last_pointer;
alignas(4) uint8_t ws63_test_em[2048];
uint8_t g_max_nb_active_link=8;
uint32_t g_em_size=sizeof(ws63_test_em);
uint16_t g_em_comm_sed_offset=128;
static uint8_t child_env,child_lm,child_live,child_lm_live,hw_key[16],hw_iv[8];
static unsigned hw_writes,hw_failure,authenticated=1,encrypted=1;
static char hw_order[3];
static void record_write(char operation)
{
    hw_order[hw_writes%3]=operation;++hw_writes;
}
static unsigned auth_queries,encryption_queries;
static uint16_t fixture_parent=3;
static uint32_t fixture_generation=9;
static volatile uint16_t *reg(uint16_t h)
{ return (volatile uint16_t *)(ws63_test_em+g_em_comm_sed_offset+196u*h); }
void *evt_task_comm_env_get(uint16_t h) { assert(h<8);return h==1 && child_live?&child_env:NULL; }
void *lm_comm_get_desc_env(uint16_t h) { assert(h<8);return h==1 && child_lm_live?&child_lm:NULL; }
uint8_t em_get_sed_type(uint16_t h) { return h==1?9:7; }
unsigned gle_sm_link_is_authenticated(uint16_t h) { assert(locks && !irq && h==fixture_parent);++auth_queries;return authenticated; }
unsigned gle_sm_link_is_encrypted(uint16_t h) { assert(locks && !irq && h==fixture_parent);++encryption_queries;return encrypted; }
#ifdef WS63_AUDIO_VENDOR_INSTALL_CHECK
static unsigned omitted_word;
#endif
void encrypt_set_ccmctr_initial_vector(unsigned alg,uint16_t h,const uint8_t *iv)
{
    assert(locks && alg==1 && h==1);memcpy(hw_iv,iv,8);record_write('I');
#ifdef WS63_AUDIO_VENDOR_INSTALL_CHECK
    /* Fixture for the four stores in the pinned 309 ROM. */
    for(unsigned i=0;i<4;i++)if(i+1!=omitted_word)
        reg(h)[27+i]=(uint16_t)(iv[2*i]|((uint16_t)iv[2*i+1]<<8));
#endif
}
void encrypt_enable_ccmctr_enc(unsigned alg,unsigned protection,uint16_t h,unsigned tx,unsigned rx)
{ assert(locks && alg==1 && !protection && h==1 && tx==1 && rx==1);if(!hw_failure)reg(h)[2]|=0xf00u;record_write('E'); }
unsigned osal_irq_lock(void) { return locks++; }
void osal_irq_restore(unsigned k) { assert(locks==k+1);locks=k; }
int osal_in_interrupt(void) { return (int)irq; }
int ws63_native_llcp_parent_alive(uint16_t h,uint32_t g)
{ assert(locks && h==fixture_parent && g==fixture_generation);return alive; }
void native_lm_gle_acb_set_iv(unsigned alg,uint16_t h,uint8_t *p)
{
    assert(!locks);++iv_calls;last_handle=h;last_algorithm=alg;last_pointer=p;
    if(p)p[0]^=0x63; /* original mutation, not a replacement crypto algorithm */
}
void __real_encrypt_set_ccmctr_session_key(unsigned alg,uint16_t h,const uint8_t *p)
{
    if(h==1) { assert(locks && alg==1);memcpy(hw_key,p,16);record_write('K'); }
    else assert(!locks);
    ++key_calls;last_handle=h;last_algorithm=alg;last_pointer=p;
}
void lm_gle_acb_set_iv(unsigned,uint16_t,uint8_t *);
void __wrap_encrypt_set_ccmctr_session_key(unsigned,uint16_t,const uint8_t *);
static void inputs(ws63_parent_crypto *p,int reverse)
{
    uint8_t key[16],iv[8];
    for(unsigned i=0;i<sizeof(key);i++)key[i]=(uint8_t)(0x71u+i);
    for(unsigned i=0;i<sizeof(iv);i++)iv[i]=(uint8_t)(0x92u+i);
    if(reverse)lm_gle_acb_set_iv(1,3,iv);
    __wrap_encrypt_set_ccmctr_session_key(1,3,key);
    if(!reverse)lm_gle_acb_set_iv(1,3,iv);
    assert(!memcmp(p->session_key,key,16) && p->iv_basis[0]==0x92 && iv[0]==(0x92^0x63));
    memset(key,0,16);memset(iv,0,8); /* no borrowed pointers */
    assert(p->session_key[0]==0x71 && p->iv_basis[7]==0x99);
}
static void retired(ws63_parent_crypto *p)
{
    assert(ws63_parent_crypto_retire(p)==AUDIO_OK);
    assert(ws63_parent_crypto_cleared(p));
    assert(ws63_parent_crypto_retire(p)==AUDIO_OK);
    assert(ws63_parent_crypto_bind(p,3,9)==AUDIO_E_STATE);
}
static void construct(uint32_t id,uint8_t role)
{
    uint32_t words[2];assert(audio_iob_syncword_encode(id,0,words)==AUDIO_OK);
    memset((void *)reg(1),0,196);child_live=child_lm_live=1;
    reg(1)[0]=(uint16_t)(role?5:4);reg(1)[3]=(uint16_t)words[0];reg(1)[4]=(uint16_t)(words[0]>>16);
}
static void secure(void)
{
    for(uint8_t role=0;role<2;role++) {
        ws63_parent_crypto p={0};reg(3)[2]=0xf00;hw_writes=0;
        assert(ws63_parent_crypto_bind(&p,3,9)==AUDIO_OK);inputs(&p,0);
        assert(p.parent_mask==0x63 && p.iv_complete);
        assert(ws63_parent_crypto_seal(&p)==AUDIO_OK);
        uint32_t id=0;
        assert(ws63_parent_crypto_reserve_iob(3,9,1,0,&id)==AUDIO_OK && id);
        uint32_t again=0;assert(ws63_parent_crypto_reserve_iob(3,9,1,id,&again)==AUDIO_OK && again==id);
        construct(id,role);reg(1)[32]=1; /* never reset a counter to force acceptance */
        assert(ws63_parent_crypto_install_iob(3,9,1,id,1,role)==AUDIO_E_SECURITY && hw_writes==0);
        reg(1)[32]=0;
#ifdef WS63_AUDIO_PCM_GFSK2M_AC1
        /* Model only SED control reads. The fake native writers never encrypt. */
        reg(3)[7]=0x9400;reg(1)[7]=0x1401;
#endif
        assert(ws63_parent_crypto_install_iob(3,9,1,id,1,role)==AUDIO_OK && hw_writes==3);
        ws63_parent_crypto_observation observed;
#ifdef WS63_AUDIO_PCM_GFSK2M_AC1
        assert(sizeof(observed)<=96);
#elif defined(WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE)
        assert(sizeof(observed)<=104); /* v1 fixed failure record:24/28B, cold static report */
#else
        assert(sizeof(observed)<=80); /* one bounded first-failure record, no queue */
#endif
        assert(ws63_parent_crypto_observe(&p,&observed)==AUDIO_OK);
        assert(observed.generation==9 && observed.acb==3 && observed.iob==1 && observed.epoch==1 && observed.id==id);
        assert(observed.attempted==2 && observed.installed==1 && observed.retired==0 && observed.role==role);
        assert(observed.counters_zero && observed.parent_protection==0xf00 && observed.child_protection==0xf00 && !observed.install_result);
        ws63_parent_crypto_observation unchanged=observed;
        irq=1;assert(ws63_parent_crypto_observe(&p,&observed)==AUDIO_E_CONTEXT);irq=0;
        assert(!memcmp(&observed,&unchanged,sizeof(observed)));
#ifdef WS63_AUDIO_PCM_WRONG_KEY_ROLE
        for(unsigned i=0;i<16;i++)assert(hw_key[i]==(uint8_t)(p.session_key[i]^((i==0 && role==WS63_AUDIO_PCM_WRONG_KEY_ROLE)?1u:0u)));
        assert(p.session_key[0]==0x71); /* captured parent material unchanged */
        assert(ws63_parent_crypto_wrong_key_installs()==(WS63_AUDIO_PCM_WRONG_KEY_ROLE==0?(role?2u:1u):(role?1u:0u)));
#else
        assert(!memcmp(hw_key,p.session_key,16));
#endif
        uint32_t words[2];assert(audio_iob_syncword_encode(id,0,words)==AUDIO_OK);
        for(unsigned i=0;i<8;i++)assert(hw_iv[i]==(uint8_t)(p.iv_basis[i]^(i<4?(words[0]>>(8u*i))&255u:0u)));
        irq=1;assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_OK);irq=0;
        assert(ws63_parent_crypto_observe(&p,&observed)==AUDIO_OK && observed.isr_checks==1 && observed.task_checks==0 && !observed.live_failures);
#ifdef WS63_AUDIO_PCM_GFSK2M_AC1
        assert(observed.parent_selector==0x1400 && observed.child_selector==0x1400);
        assert(observed.selector_checks==1 && observed.selector_diffs==0);
        assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_OK);
        reg(role?1:3)[7]^=0x0400;
        assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_OK);
        assert(ws63_parent_crypto_observe(&p,&observed)==AUDIO_OK);
        assert(observed.selector_checks==3 && observed.selector_diffs==1 && observed.task_checks==2);
#endif
        assert(ws63_parent_crypto_install_iob(3,9,1,id,1,role)==AUDIO_E_BUSY && hw_writes==3);
        assert(ws63_parent_crypto_retire(&p)==AUDIO_E_BUSY);
        assert(ws63_parent_crypto_retire_iob(3,9,1,1)==AUDIO_E_BUSY);
        child_live=0;assert(ws63_parent_crypto_retire_iob(3,9,1,1)==AUDIO_E_BUSY);
        child_lm_live=0;assert(ws63_parent_crypto_retire_iob(3,9,1,1)==AUDIO_OK);
        assert(ws63_parent_crypto_observe(&p,&observed)==AUDIO_OK && observed.retired==1);
        assert(ws63_parent_crypto_reserve_iob(3,9,1,id,&again)==AUDIO_E_STATE); /* even after destruction */
        assert(ws63_parent_crypto_reserve_iob(3,9,2,id,&again)==AUDIO_E_SECURITY); /* never reuse ID */
        assert(ws63_parent_crypto_reserve_iob(3,9,2,0,&again)==AUDIO_OK && again>id);
        construct(again,role);assert(ws63_parent_crypto_install_iob(3,9,2,again,1,role)==AUDIO_OK);
        reg(3)[2]=0;assert(ws63_parent_crypto_iob_live(3,9,2,again,1)==AUDIO_E_SECURITY);
        assert(ws63_parent_crypto_observe(&p,&observed)==AUDIO_OK && observed.live_failures==1 && observed.first_live_failure==AUDIO_E_SECURITY);
        p.observation.live_failures=UINT32_MAX;
        assert(ws63_parent_crypto_iob_live(3,9,2,again,1)==AUDIO_E_SECURITY);
        assert(ws63_parent_crypto_observe(&p,&observed)==AUDIO_OK && observed.live_failures==UINT32_MAX && observed.saturated==1);
        assert(!p.sealed && p.fault==AUDIO_E_SECURITY); /* parent cipher loss */
        for(unsigned i=0;i<16;i++)assert(!p.session_key[i]);
        child_live=child_lm_live=0;assert(ws63_parent_crypto_retire_iob(3,9,2,1)==AUDIO_OK);retired(&p);
        assert(ws63_parent_crypto_observe(&p,&observed)==AUDIO_OK && observed.retired==2 && observed.installed==2 && observed.generation==9);
    }
    ws63_parent_crypto p={0};reg(3)[2]=0xf00;
    assert(ws63_parent_crypto_bind(&p,3,9)==AUDIO_OK);inputs(&p,0);assert(ws63_parent_crypto_seal(&p)==AUDIO_OK);
    uint32_t words[2],id=99;assert(audio_iob_syncword_encode(0x123456,0,words)==AUDIO_OK);
    p.parent_mask=words[0]; /* fixture: parent uses that actual mask */
    assert(ws63_parent_crypto_reserve_iob(3,9,1,0x123456,&id)==AUDIO_E_SECURITY && id==99);
    p.last_id=0xffffffu;
    assert(ws63_parent_crypto_reserve_iob(3,9,1,0,&id)==AUDIO_E_RESOURCE && id==99);
    retired(&p);
    p=(ws63_parent_crypto){0};reg(3)[2]=0xf00;
    assert(ws63_parent_crypto_bind(&p,3,9)==AUDIO_OK);inputs(&p,0);assert(ws63_parent_crypto_seal(&p)==AUDIO_OK);
    assert(ws63_parent_crypto_reserve_iob(3,9,1,0,&id)==AUDIO_OK);construct(id,0);hw_failure=1;
    assert(ws63_parent_crypto_install_iob(3,9,1,id,1,0)==AUDIO_E_SECURITY && p.iso_active);
    ws63_parent_crypto_observation observed;
    assert(ws63_parent_crypto_observe(&p,&observed)==AUDIO_OK && observed.attempted==1 && !observed.installed && observed.child_protection==0 && observed.install_result==AUDIO_E_SECURITY);
    assert(ws63_parent_crypto_retire(&p)==AUDIO_E_BUSY);child_live=child_lm_live=0;
    assert(ws63_parent_crypto_retire_iob(3,9,1,1)==AUDIO_OK);retired(&p);hw_failure=0;
}
static void live_failure_boundaries(void)
{
    for(unsigned fault=0;fault<12;fault++) {
        ws63_parent_crypto p={0};alive=1;authenticated=encrypted=1;reg(3)[2]=0xf00;
        assert(ws63_parent_crypto_bind(&p,3,9)==AUDIO_OK);inputs(&p,0);
        assert(ws63_parent_crypto_seal(&p)==AUDIO_OK);
        uint32_t id=0;assert(ws63_parent_crypto_reserve_iob(3,9,1,0,&id)==AUDIO_OK);
        construct(id,0);assert(ws63_parent_crypto_install_iob(3,9,1,id,1,0)==AUDIO_OK);
        uint64_t before=failure_clock;
        assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_OK && failure_clock==before);
        uint32_t reason=WS63_CRYPTO_LIVE_PARENT,origin=0;
        audio_result expected=AUDIO_E_SECURITY;
        if(fault==0){alive=0;origin=WS63_CRYPTO_PARENT_GONE;}
        if(fault==1){reg(3)[2]=0;origin=WS63_CRYPTO_PARENT_PROTECTION;}
        if(fault==2){authenticated=0;origin=WS63_CRYPTO_PARENT_AUTH;}
        if(fault==3){encrypted=0;origin=WS63_CRYPTO_PARENT_ENCRYPTION;}
        if(fault==4){reg(1)[2]=0;reason=WS63_CRYPTO_CHILD_PROTECTION;}
        if(fault==5){reg(1)[3]^=1;reason=WS63_CRYPTO_CHILD_SYNCWORD;}
        if(fault==6){child_live=0;reason=WS63_CRYPTO_CHILD_ENV_CHANGED;}
        if(fault==7){p.iso_active=0;reason=WS63_CRYPTO_CHILD_INACTIVE;}
        if(fault==8){p.iso_handle=2;reason=WS63_CRYPTO_CHILD_HANDLE;}
        if(fault==9){p.claim_epoch=2;reason=WS63_CRYPTO_CHILD_EPOCH;}
        if(fault==10){ws63_parent_crypto_invalidate(&p,AUDIO_E_CANCELLED);expected=AUDIO_E_CANCELLED;origin=WS63_CRYPTO_ORIGIN_OTHER;}
        if(fault==11){alive=0;assert(ws63_parent_crypto_ready(3,9)==AUDIO_E_SECURITY);alive=1;origin=WS63_CRYPTO_PARENT_GONE;}
        irq=(fault==4 || fault==5)?1u:0u;
        assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==expected);irq=0;
        ws63_parent_crypto_observation o;assert(ws63_parent_crypto_observe(&p,&o)==AUDIO_OK);
        assert(o.first_live_reason==reason && o.first_live_origin==origin && o.first_live_us==before+1 &&
            o.first_live_irq==(fault==4 || fault==5) && o.first_live_failure==expected);
        ws63_parent_crypto_invalidate(&p,AUDIO_E_CANCELLED);
        assert(ws63_parent_crypto_iob_live(3,9,1,id,1)!=AUDIO_OK && failure_clock==before+1);
        assert(p.observation.first_live_reason==reason && p.observation.first_live_origin==origin);
        /* Restore corrupt fixture identity only to exercise actual retire; no
         * production repair/reset or resource-free shortcut is introduced. */
        p.iso_active=1;p.iso_handle=1;p.claim_epoch=1;child_live=child_lm_live=0;
        assert(ws63_parent_crypto_retire_iob(3,9,1,1)==AUDIO_OK);retired(&p);
    }
    alive=1;authenticated=encrypted=1;
}
int main(void)
{
    for(int reverse=0;reverse<2;reverse++) {
        ws63_parent_crypto p={0},other={0};
        assert(ws63_parent_crypto_bind(&p,3,9)==AUDIO_OK);
        assert(ws63_parent_crypto_bind(&other,3,9)==AUDIO_E_BUSY);
        irq=1;inputs(&p,reverse);irq=0; /* bounded native/ISR capture */
        assert(ws63_parent_crypto_seal(&p)==AUDIO_OK && p.sealed);
        assert(ws63_parent_crypto_seal(&p)==AUDIO_OK);
        retired(&p);
        uint8_t key[16]={8};ws63_parent_crypto saved=p;
        __wrap_encrypt_set_ccmctr_session_key(1,3,key);
        assert(!memcmp(&p,&saved,sizeof(p))); /* unowned original still runs */
    }
    for(unsigned fault=0;fault<9;fault++) {
        ws63_parent_crypto p={0};assert(ws63_parent_crypto_bind(&p,3,9)==AUDIO_OK);
        uint8_t key[16]={9},iv[8]={7};
        if(fault==0)assert(ws63_parent_crypto_seal(&p)==AUDIO_E_SECURITY); /* missing both */
        if(fault==1) { __wrap_encrypt_set_ccmctr_session_key(1,3,key);assert(ws63_parent_crypto_seal(&p)==AUDIO_E_SECURITY); }
        if(fault==2) { lm_gle_acb_set_iv(1,3,iv);assert(ws63_parent_crypto_seal(&p)==AUDIO_E_SECURITY); }
        if(fault==3) { __wrap_encrypt_set_ccmctr_session_key(1,3,key);__wrap_encrypt_set_ccmctr_session_key(1,3,key); }
        if(fault==4) { lm_gle_acb_set_iv(1,3,iv);lm_gle_acb_set_iv(1,3,iv); }
        if(fault==5) { __wrap_encrypt_set_ccmctr_session_key(0,3,key);lm_gle_acb_set_iv(1,3,iv); }
        if(fault==6) { __wrap_encrypt_set_ccmctr_session_key(2,3,key); }
        if(fault==7) { inputs(&p,0);assert(ws63_parent_crypto_seal(&p)==AUDIO_OK);lm_gle_acb_set_iv(1,3,iv); }
        if(fault==8) { alive=0;__wrap_encrypt_set_ccmctr_session_key(1,3,key);alive=1; }
        assert(p.fault && !p.sealed);
        for(unsigned i=0;i<16;i++)assert(!p.session_key[i]);
        for(unsigned i=0;i<8;i++)assert(!p.iv_basis[i]);
        audio_result saved=p.fault;
        __wrap_encrypt_set_ccmctr_session_key(1,3,key);lm_gle_acb_set_iv(1,3,iv);
        assert(p.fault==saved && ws63_parent_crypto_seal(&p)==saved);retired(&p);
    }
    ws63_parent_crypto p={0};uint8_t key[16]={5};
    assert(ws63_parent_crypto_bind(&p,3,9)==AUDIO_OK);
    __wrap_encrypt_set_ccmctr_session_key(4,7,key);
    assert(last_handle==7 && last_algorithm==4 && last_pointer==key && !p.key_seen && !p.fault);
    inputs(&p,0);ws63_parent_crypto_invalidate(&p,AUDIO_E_CANCELLED);
    assert(p.fault==AUDIO_E_CANCELLED && !p.sealed);retired(&p);
    assert(key_calls && iv_calls && !locks);
    secure();assert(!locks);
    live_failure_boundaries();assert(!locks);
    puts("parent native material: copied pre-adjustment IV/final SK, isolation, duplicate/rekey refusal and erasure PASS (models only)");
    return 0;
}
