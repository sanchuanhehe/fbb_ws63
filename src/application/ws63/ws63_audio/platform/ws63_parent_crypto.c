#include "ws63_parent_crypto.h"
#include "ws63_native_llcp.h"
#include "soc_osal.h"
#include <string.h>

/* Original Controller IV function mutates its 8B input before calling ROM.
 * Preserve that behavior exactly. The key wrapper observes the final 16B
 * selection made by retrieve_sk, not its algorithm-dependent hash output.
 * ABI pinned by prepare_overlay/build audit; no private SM/key offsets. */
extern void native_lm_gle_acb_set_iv(unsigned,uint16_t,uint8_t *);
extern void __real_encrypt_set_ccmctr_session_key(unsigned,uint16_t,const uint8_t *);
static ws63_parent_crypto *owner;

static void erase(ws63_parent_crypto *p)
{
    volatile uint8_t *k=p->session_key,*v=p->iv_basis;
    for(unsigned i=0;i<sizeof(p->session_key);i++)k[i]=0;
    for(unsigned i=0;i<sizeof(p->iv_basis);i++)v[i]=0;
    p->sealed=0;
}
static audio_result invalidate(ws63_parent_crypto *p,audio_result r)
{
    if(!p->fault)p->fault=r;
    erase(p);return p->fault;
}
audio_result ws63_parent_crypto_bind(ws63_parent_crypto *p,uint16_t acb,uint32_t generation)
{
    if(!p || !generation)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(p->bound || p->retired || p->fault)r=AUDIO_E_STATE;
    else if(owner)r=AUDIO_E_BUSY;
    else if(!ws63_native_llcp_parent_alive(acb,generation))r=AUDIO_E_STALE;
    else { p->acb=acb;p->generation=generation;p->bound=1;owner=p; }
    osal_irq_restore(k);return r;
}
/* IRQ-bounded copies only: no allocations, application callbacks or Host
 * lookup. Controller identity/generation is checked by the ISR-safe binding.
 * Duplicate inputs/rekey invalidate; never silently replace a sealed epoch. */
static void capture(unsigned algorithm,uint16_t acb,const uint8_t *bytes,int key)
{
    unsigned k=osal_irq_lock();ws63_parent_crypto *p=owner;
    if(p && p->acb==acb) {
        if(p->fault) { /* Retain tombstone through native retirement. */ }
        else if(!ws63_native_llcp_parent_alive(acb,p->generation))invalidate(p,AUDIO_E_STALE);
        else if(!bytes || algorithm>1 || p->sealed || (key?p->key_seen:p->iv_seen) ||
                ((p->key_seen || p->iv_seen) && p->algorithm!=algorithm))invalidate(p,AUDIO_E_SECURITY);
        else {
            p->algorithm=(uint8_t)algorithm;
            if(key) { memcpy(p->session_key,bytes,sizeof(p->session_key));p->key_seen=1; }
            else { memcpy(p->iv_basis,bytes,sizeof(p->iv_basis));p->iv_seen=1; }
        }
    }
    osal_irq_restore(k);
}
void lm_gle_acb_set_iv(unsigned algorithm,uint16_t acb,uint8_t *iv)
{
    capture(algorithm,acb,iv,0);
    native_lm_gle_acb_set_iv(algorithm,acb,iv);
}
void __wrap_encrypt_set_ccmctr_session_key(unsigned algorithm,uint16_t acb,const uint8_t *key)
{
    capture(algorithm,acb,key,1);
    __real_encrypt_set_ccmctr_session_key(algorithm,acb,key);
}
audio_result ws63_parent_crypto_seal(ws63_parent_crypto *p)
{
    if(!p)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(owner!=p || !p->bound || p->retired)r=AUDIO_E_STATE;
    else if(p->fault)r=p->fault;
    else if(!ws63_native_llcp_parent_alive(p->acb,p->generation))r=invalidate(p,AUDIO_E_STALE);
    else if(!p->key_seen || !p->iv_seen)r=invalidate(p,AUDIO_E_SECURITY);
    else p->sealed=1;
    osal_irq_restore(k);return r;
}
void ws63_parent_crypto_invalidate(ws63_parent_crypto *p,audio_result reason)
{
    if(!p)return;
    unsigned k=osal_irq_lock();
    if(p->bound && !p->retired)invalidate(p,reason==AUDIO_OK?AUDIO_E_SECURITY:reason);
    osal_irq_restore(k);
}
audio_result ws63_parent_crypto_retire(ws63_parent_crypto *p)
{
    if(!p)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(p->retired)r=AUDIO_OK;
    else if(p->bound && owner!=p)r=AUDIO_E_STATE;
    else {
        erase(p);if(owner==p)owner=NULL;
        p->bound=0;p->retired=1;
    }
    osal_irq_restore(k);return r;
}
int ws63_parent_crypto_cleared(const ws63_parent_crypto *p)
{
    if(!p)return 0;
    unsigned k=osal_irq_lock(),bits=0;
    for(unsigned i=0;i<sizeof(p->session_key);i++)bits|=p->session_key[i];
    for(unsigned i=0;i<sizeof(p->iv_basis);i++)bits|=p->iv_basis[i];
    int cleared=p->retired && !p->bound && !p->sealed && !bits;
    osal_irq_restore(k);return cleared;
}
