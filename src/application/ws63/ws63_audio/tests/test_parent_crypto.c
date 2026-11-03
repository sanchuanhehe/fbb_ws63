#include "ws63_parent_crypto.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static unsigned locks,irq,key_calls,iv_calls;
static int alive=1;
static uint16_t last_handle;
static unsigned last_algorithm;
static const uint8_t *last_pointer;
unsigned osal_irq_lock(void) { return locks++; }
void osal_irq_restore(unsigned k) { assert(locks==k+1);locks=k; }
int osal_in_interrupt(void) { return (int)irq; }
int ws63_native_llcp_parent_alive(uint16_t h,uint32_t g)
{ assert(locks && h==3 && g==9);return alive; }
void native_lm_gle_acb_set_iv(unsigned alg,uint16_t h,uint8_t *p)
{
    assert(!locks);++iv_calls;last_handle=h;last_algorithm=alg;last_pointer=p;
    if(p)p[0]^=0x63; /* original mutation, not a replacement crypto algorithm */
}
void __real_encrypt_set_ccmctr_session_key(unsigned alg,uint16_t h,const uint8_t *p)
{ assert(!locks);++key_calls;last_handle=h;last_algorithm=alg;last_pointer=p; }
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
    puts("parent native material: copied pre-adjustment IV/final SK, isolation, duplicate/rekey refusal and erasure PASS (models only)");
    return 0;
}
