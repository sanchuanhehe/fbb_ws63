/* Synthetic EM and authentication only. Keep the normal owner and lifetime code. */
#define main legacy_crypto_main
#include "test_parent_crypto.c"
#undef main

static void check_order(void)
{
    assert(hw_writes==3);
#ifdef WS63_AUDIO_VENDOR_IV_LAST
    assert(!memcmp(hw_order,"EKI",3));
#else
    assert(!memcmp(hw_order,"KIE",3));
#endif
}

static void trial(unsigned omitted,unsigned changed)
{
    ws63_parent_crypto p={0};uint32_t id=0;
    omitted_word=omitted;hw_writes=0;memset((void *)reg(3),0,196);reg(3)[2]=0xf00u;
    assert(ws63_parent_crypto_bind(&p,3,9)==AUDIO_OK);
    inputs(&p,0);
    assert(ws63_parent_crypto_seal(&p)==AUDIO_OK);
    assert(ws63_parent_crypto_reserve_iob(3,9,1,0,&id)==AUDIO_OK);
    construct(id,1);
    assert(ws63_parent_crypto_install_iob(3,9,1,id,1,1)==(omitted?AUDIO_E_SECURITY:AUDIO_OK));
    check_order();
    assert(ws63_parent_crypto_iob_owned(3,9,1,1));
    ws63_parent_crypto_observation *o=&p.observation;
    assert(o->setup_checked==1 && o->setup_matched==(unsigned)!omitted);
    assert(o->link_checks==1 && o->link_unreadable==1 && !o->parent_sync);
    assert(o->installed==(unsigned)!omitted && !o->task_sampled);
    if(!omitted) {
        assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_OK);
        assert(o->task_sampled==1 && o->first_sample_us==o->last_sample_us);
        if(changed)reg(1)[27+(changed-1)/2]^=(uint16_t)(changed%2?1:0x8000);
        reg(1)[32]=37; /* keep the active payload counter untouched */
        irq=1;assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_OK);irq=0;
        assert(o->task_sampled==1 && !o->task_mismatch && o->link_checks==2);
        assert(ws63_parent_crypto_iob_live(3,8,1,id,1)==AUDIO_E_STALE);
        assert(ws63_parent_crypto_iob_live(3,9,2,id,1)==AUDIO_E_SECURITY);
        assert(ws63_parent_crypto_iob_live(3,9,1,id,2)==AUDIO_E_SECURITY);
        assert(o->task_sampled==1 && !o->task_mismatch && o->link_checks==2);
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

static void selectors(unsigned a,unsigned b)
{
    ws63_parent_crypto p={0};uint32_t id=0;
    volatile uint16_t *parent=reg(3);
    memset((void *)parent,0,196);
    parent[2]=0x2f41;parent[84]=(uint16_t)(a<<10);parent[77]=(uint16_t)(b<<13);
    unsigned selected=(a==2 || b==2)?91u:3u;
    parent[3]=0x1234;parent[91]=0x4321;
    parent[selected]=0x63; /* Matches the fixture's parent mutation only. */
    omitted_word=0;hw_writes=0;
    assert(ws63_parent_crypto_bind(&p,3,9)==AUDIO_OK);
    inputs(&p,0);
    for(unsigned i=0;i<4;i++)
        parent[27+i]=(uint16_t)(p.iv_basis[2*i]|((unsigned)p.iv_basis[2*i+1]<<8));
    parent[27]^=0x63;
    assert(ws63_parent_crypto_seal(&p)==AUDIO_OK);
    assert(ws63_parent_crypto_reserve_iob(3,9,1,0,&id)==AUDIO_OK);
    construct(id,1);
    uint32_t sync=reg(1)[3]|((uint32_t)reg(1)[4]<<16);
    assert(ws63_parent_crypto_install_iob(3,9,1,id,1,1)==AUDIO_OK);
    ws63_parent_crypto_observation *o=&p.observation;
    assert(o->link_checks==1 && !o->link_unreadable && !o->link_changed);
    assert(o->selector_match==1 && o->parent_match==1 && o->child_match==1);
    assert(o->parent_sync==0x63 && o->child_sync==sync && o->parent_sel168==a && o->parent_sel154==b);
    assert(o->parent_control==0x2f41 && o->child_control==0xf00);
    /* A later parent change is visible without changing the original
     * child's protocol result, ownership, counters, or first observation. */
    parent[selected]^=1u;
    assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_OK);
    assert(o->selector_match==1 && o->parent_match==1 && o->child_match==2 && o->link_changed==1);
    parent[selected]^=1u;
    parent[30]^=1u;
    assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_OK);
    assert(o->selector_match==2 && o->parent_match==1 && o->child_match==3 && o->link_changed==1);
    assert(o->link_checks==3 && o->parent_sync==0x63 && !o->link_unreadable && hw_writes==3);
    child_live=child_lm_live=0;
    assert(ws63_parent_crypto_retire_iob(3,9,1,1)==AUDIO_OK);
    retired(&p);assert(!locks);
}

/* Synthetic material only. Both call orders must yield the same per-link
 * derivation and keep the old claim burned until genuine retirement. */
static void generations(void)
{
    ws63_parent_crypto p={0};
    uint32_t previous=0;
    uint8_t old[8]={0};
    omitted_word=0;reg(3)[2]=0xf00;
    assert(ws63_parent_crypto_bind(&p,3,9)==AUDIO_OK);
    inputs(&p,0);assert(ws63_parent_crypto_seal(&p)==AUDIO_OK);
    for(uint32_t epoch=1;epoch<=3;epoch++) {
        uint32_t id=0;
        hw_writes=0;
        if(previous)assert(ws63_parent_crypto_reserve_iob(3,9,epoch,previous,&id)==AUDIO_E_SECURITY);
        assert(ws63_parent_crypto_reserve_iob(3,9,epoch,0,&id)==AUDIO_OK && id>previous);
        construct(id,1);
        uint32_t sync=reg(1)[3]|((uint32_t)reg(1)[4]<<16);
        assert(sync!=p.parent_mask);
#ifdef WS63_AUDIO_VENDOR_IV_LAST
        uint32_t saved=p.parent_mask;p.parent_mask=sync;
        assert(ws63_parent_crypto_install_iob(3,9,epoch,id,1,1)==AUDIO_E_SECURITY);
        p.parent_mask=saved;
        construct(id,0);
        assert(ws63_parent_crypto_install_iob(3,9,epoch,id,1,0)==AUDIO_E_SECURITY);
        construct(id,1);
#endif
        for(unsigned word=32;word<=37;word++) {
            reg(1)[word]=1;
            assert(ws63_parent_crypto_install_iob(3,9,epoch,id,1,1)==AUDIO_E_SECURITY);
            assert(!hw_writes && !p.iso_active && reg(1)[word]==1);
            reg(1)[word]=0;
        }
        hw_failure=(epoch==3);
        assert(ws63_parent_crypto_install_iob(3,9,epoch,id,1,1)==(hw_failure?AUDIO_E_SECURITY:AUDIO_OK));
        check_order();
        assert(ws63_parent_crypto_iob_owned(3,9,epoch,1));
        if(!hw_failure) {
            for(unsigned i=0;i<8;i++)
                assert(hw_iv[i]==(uint8_t)(p.iv_basis[i]^(i<4?sync>>(8*i):0)));
            assert(!memcmp(hw_key,p.session_key,16) && (!previous || memcmp(hw_iv,old,8)));
            memcpy(old,hw_iv,sizeof(old));
        }
        assert(ws63_parent_crypto_install_iob(3,9,epoch,id,1,1)!=AUDIO_OK && hw_writes==3);
        assert(ws63_parent_crypto_retire_iob(3,9,epoch,1)==AUDIO_E_BUSY);
        child_live=child_lm_live=0;
        assert(ws63_parent_crypto_retire_iob(3,9,epoch,1)==AUDIO_OK);
        previous=id;
    }
    hw_failure=0;retired(&p);
}

int main(void)
{
    trial(0,0);
    for(unsigned i=1;i<=4;i++)trial(i,0);
    for(unsigned i=1;i<=8;i++)trial(0,i);
    for(unsigned a=0;a<4;a++)for(unsigned b=0;b<4;b++)selectors(a,b);
    generations();
    return 0;
}
