/* Link-wrap only the identity entrypoints, preserving the real algorithm.
 * Full legacy capture/security/ownership tests execute with cache enabled. */
#define main legacy_crypto_main
#include "test_parent_crypto.c"
#undef main
static unsigned validations,encodings,checked_encodings;
audio_result __real_audio_iob_syncword_validate(uint32_t,uint8_t);
audio_result __real_audio_iob_syncword_encode(uint32_t,uint8_t,uint32_t *);
audio_result __wrap_audio_iob_syncword_validate(uint32_t id,uint8_t frame)
{ ++validations;return __real_audio_iob_syncword_validate(id,frame); }
audio_result __wrap_audio_iob_syncword_encode(uint32_t id,uint8_t frame,uint32_t *words)
{ ++encodings;return __real_audio_iob_syncword_encode(id,frame,words); }
audio_result __real_audio_iob_syncword_encode_validated(uint32_t,uint8_t,uint32_t *);
audio_result __wrap_audio_iob_syncword_encode_validated(uint32_t id,uint8_t frame,uint32_t *words)
{ ++checked_encodings;return __real_audio_iob_syncword_encode_validated(id,frame,words); }
static uint32_t setup(ws63_parent_crypto *p,uint32_t epoch)
{
    reg(3)[2]=0xf00;authenticated=encrypted=1;alive=1;
    if(!p->bound) {
        assert(ws63_parent_crypto_bind(p,3,9)==AUDIO_OK);inputs(p,0);
        assert(ws63_parent_crypto_seal(p)==AUDIO_OK);
    }
    uint32_t id=0;assert(ws63_parent_crypto_reserve_iob(3,9,epoch,0,&id)==AUDIO_OK);
    construct(id,0);
    unsigned before=checked_encodings;
    assert(ws63_parent_crypto_install_iob(3,9,epoch,id,1,0)==AUDIO_OK);
    assert(checked_encodings==before+1); /* independent cold revalidation still runs */
    assert(p->identity_cache.valid==1 && p->identity_cache.generation==9 &&
        p->identity_cache.epoch==epoch && p->identity_cache.id==id && p->identity_cache.acb==3);
    return id;
}
static void release(ws63_parent_crypto *p,uint32_t epoch)
{
    child_live=child_lm_live=0;assert(ws63_parent_crypto_retire_iob(3,9,epoch,1)==AUDIO_OK);
    const ws63_crypto_identity_cache zero={0};assert(!memcmp(&p->identity_cache,&zero,sizeof(zero)));
}
static void exercise(void)
{
    ws63_parent_crypto p={0};uint32_t id=setup(&p,1);
    unsigned v=validations,e=encodings,q=checked_encodings,a=auth_queries,c=encryption_queries;
    for(unsigned i=0;i<16;i++)assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_OK);
    assert(validations==v && encodings==e && checked_encodings==q && auth_queries==a+16 && encryption_queries==c+16);
    irq=1;for(unsigned i=0;i<16;i++)assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_OK);irq=0;
    assert(validations==v && encodings==e && checked_encodings==q && auth_queries==a+16 && encryption_queries==c+16);
    ws63_parent_crypto_observation o;
    assert(ws63_parent_crypto_observe(&p,&o)==AUDIO_OK && o.cache_hits==32 &&
        !o.cache_misses && !o.cache_rejected && o.cache_installs==1 && !o.cache_clears);
    ws63_crypto_identity_progress progress,guard;
    ws63_parent_crypto unchanged=p;
    assert(ws63_parent_crypto_identity_progress_read(3,9,1,1,&progress)==AUDIO_OK);
    assert(progress.before_us && progress.before_us<=progress.after_us && progress.epoch==1 &&
        progress.acb==3 && progress.handle==1 && progress.valid==progress.tuple_valid && progress.valid==1 &&
        progress.installs==1 && progress.hits==32 && progress.task==16 && progress.isr==16 &&
        !progress.misses && !progress.rejected && !progress.clears && !progress.saturated);
    assert(!memcmp(&unchanged,&p,sizeof(p)) && auth_queries==a+16 && encryption_queries==c+16);
    memset(&guard,0xa5,sizeof(guard));progress=guard;
    irq=1;assert(ws63_parent_crypto_identity_progress_read(3,9,1,1,&progress)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_parent_crypto_identity_progress_read(3,10,1,1,&progress)==AUDIO_E_STALE);
    assert(ws63_parent_crypto_identity_progress_read(3,9,2,1,&progress)==AUDIO_E_STALE);
    assert(ws63_parent_crypto_identity_progress_read(3,9,1,2,&progress)==AUDIO_E_STALE);
    assert(ws63_parent_crypto_identity_progress_read(3,9,1,1,(void *)&p)==AUDIO_E_ARGUMENT);
    uint64_t saved_clock=failure_clock;failure_clock=UINT64_MAX;
    assert(ws63_parent_crypto_identity_progress_read(3,9,1,1,&progress)==AUDIO_E_DATA);failure_clock=saved_clock;
    assert(!memcmp(&progress,&guard,sizeof(guard)) && !memcmp(&unchanged,&p,sizeof(p)));
    ++p.identity_cache.epoch;
    assert(ws63_parent_crypto_identity_progress_read(3,9,1,1,&progress)==AUDIO_OK && progress.valid==1 && !progress.tuple_valid);
    p.identity_cache=unchanged.identity_cache; /* observation never repairs or grants use */
    ws63_crypto_identity_cache saved=p.identity_cache;
    for(unsigned damage=0;damage<7;damage++) {
        p.identity_cache=saved;
        switch(damage) {
        case 0:p.identity_cache.valid=0;break;case 1:p.identity_cache.valid=2;break;
        case 2:p.identity_cache.generation++;break;case 3:p.identity_cache.epoch++;break;
        case 4:p.identity_cache.id++;break;case 5:p.identity_cache.acb++;break;
        default:p.identity_cache.mask^=1;break;
        }
        assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_E_SECURITY);
        assert(validations==v && encodings==e && checked_encodings==q); /* cannot hide behind recomputation */
    }
    p.identity_cache=saved;
    uint32_t original_id=p.claim_id;p.claim_id++;
    assert(ws63_parent_crypto_iob_live(3,9,1,p.claim_id,1)==AUDIO_E_SECURITY);
    assert(validations==v && encodings==e && checked_encodings==q);p.claim_id=original_id;
    assert(ws63_parent_crypto_iob_live(3,9,2,id,1)==AUDIO_E_SECURITY);
    assert(ws63_parent_crypto_iob_live(3,10,1,id,1)==AUDIO_E_STALE);
    assert(validations==v && encodings==e && checked_encodings==q);
    reg(1)[3]^=1;assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_E_SECURITY);reg(1)[3]^=1;
    reg(1)[2]^=0x100;irq=1;assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_E_SECURITY);irq=0;reg(1)[2]^=0x100;
    assert(validations==v && encodings==e && checked_encodings==q); /* SED checks never cached */
    uint32_t other=id+1;while(audio_iob_syncword_validate(other,0)!=AUDIO_OK)++other;
    v=validations;e=encodings;q=checked_encodings;
    assert(ws63_parent_crypto_iob_live(3,9,1,other,1)==AUDIO_E_SECURITY);
    assert(validations==v && encodings==e && checked_encodings==q+1); /* legacy foreign-ID path */
    q=checked_encodings;assert(ws63_parent_crypto_iob_live(3,9,1,0,1)==AUDIO_E_UNSUPPORTED);
    assert(checked_encodings==q+1);
    release(&p,1);assert(p.observation.cache_clears==1);
    id=setup(&p,2);assert(p.observation.cache_installs==2 && p.identity_cache.epoch==2);
    assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_E_SECURITY);
    assert(ws63_parent_crypto_iob_live(3,9,2,id,1)==AUDIO_OK);
    release(&p,2);assert(p.observation.cache_clears==2);retired(&p);
}
static void parent_faults(void)
{
    for(unsigned cause=0;cause<4;cause++) {
        ws63_parent_crypto p={0};uint32_t id=setup(&p,1);unsigned v=validations,e=encodings,q=checked_encodings;
        if(cause==0)authenticated=0;
        else if(cause==1)encrypted=0;
        else if(cause==2)reg(3)[2]=0;
        else alive=0;
        assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_E_SECURITY);
        assert(!p.identity_cache.valid && !p.identity_cache.mask && !p.sealed && p.iso_active);
        assert(validations==v && encodings==e && checked_encodings==q && p.observation.cache_rejected==1 && p.observation.cache_clears==1);
        assert(ws63_parent_crypto_retire(&p)==AUDIO_E_BUSY);
        alive=1;authenticated=encrypted=1;release(&p,1);retired(&p);
    }
}
int main(void)
{
    assert(legacy_crypto_main()==0);exercise();parent_faults();assert(!locks);
    puts("identity cache: actual derivation calls absent on matching live checks, fresh auth/cipher/SED checks retained; models only");
    return 0;
}
