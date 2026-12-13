/* Synthetic EM and authentication only. Keep the normal owner and lifetime code. */
#define main legacy_crypto_main
#include "test_parent_crypto.c"
#undef main

static void trial(unsigned omitted,unsigned changed)
{
    ws63_parent_crypto p={0};uint32_t id=0;
    omitted_word=omitted;hw_writes=0;reg(3)[2]=0xf00u;
    assert(ws63_parent_crypto_bind(&p,3,9)==AUDIO_OK);
    inputs(&p,0);
    assert(ws63_parent_crypto_seal(&p)==AUDIO_OK);
    assert(ws63_parent_crypto_reserve_iob(3,9,1,0,&id)==AUDIO_OK);
    construct(id,1);
    assert(ws63_parent_crypto_install_iob(3,9,1,id,1,1)==(omitted?AUDIO_E_SECURITY:AUDIO_OK));
    assert(hw_writes==3 && ws63_parent_crypto_iob_owned(3,9,1,1));
    ws63_parent_crypto_observation *o=&p.observation;
    assert(o->setup_checked==1 && o->setup_matched==(unsigned)!omitted);
    assert(o->installed==(unsigned)!omitted && !o->task_sampled);
    if(!omitted) {
        assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_OK);
        assert(o->task_sampled==1 && o->first_sample_us==o->last_sample_us);
        if(changed)reg(1)[27+(changed-1)/2]^=(uint16_t)(changed%2?1:0x8000);
        reg(1)[32]=37; /* keep the active payload counter untouched */
        irq=1;assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_OK);irq=0;
        assert(o->task_sampled==1 && !o->task_mismatch);
        assert(ws63_parent_crypto_iob_live(3,8,1,id,1)==AUDIO_E_STALE);
        assert(ws63_parent_crypto_iob_live(3,9,2,id,1)==AUDIO_E_SECURITY);
        assert(ws63_parent_crypto_iob_live(3,9,1,id,2)==AUDIO_E_SECURITY);
        assert(o->task_sampled==1 && !o->task_mismatch);
        assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==(changed?AUDIO_E_SECURITY:AUDIO_OK));
        assert(o->task_sampled==2 && o->task_mismatch==(unsigned)!!changed);
        assert(o->last_sample_us>o->first_sample_us && reg(1)[32]==37);
    }
    if(omitted || changed) {
        assert(o->first_invalidation_reason==WS63_CRYPTO_CHILD_READBACK && !p.sealed);
        assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_E_SECURITY);
        assert(ws63_parent_crypto_install_iob(3,9,1,id,1,1)==AUDIO_E_SECURITY);
        assert(o->setup_checked==1 && o->task_sampled==(omitted?0u:2u) && hw_writes==3);
        for(unsigned i=0;i<sizeof(p.iv_basis);i++)assert(!p.iv_basis[i]);
        for(unsigned i=0;i<sizeof(p.session_key);i++)assert(!p.session_key[i]);
    }
    assert(ws63_parent_crypto_retire_iob(3,9,1,1)==AUDIO_E_BUSY);
    child_live=0;assert(ws63_parent_crypto_retire_iob(3,9,1,1)==AUDIO_E_BUSY);
    child_lm_live=0;assert(ws63_parent_crypto_retire_iob(3,9,1,1)==AUDIO_OK);
    assert(o->retired==1 && hw_writes==3);
    retired(&p);assert(!locks);
}

int main(void)
{
    trial(0,0);
    for(unsigned i=1;i<=4;i++)trial(i,0);
    for(unsigned i=1;i<=8;i++)trial(0,i);
    return 0;
}
