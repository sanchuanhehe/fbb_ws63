/* Public position tags and the actual 309 parent owner. One process per boot. */
#define main legacy_crypto_main
#include "test_parent_crypto.c"
#undef main
#include "ws63_native_crypto_tasks.h"
static int delivered=1;
int ws63_crypto_task_ac2_delivery_locked(uint16_t acb,uint32_t generation)
{
    assert(locks && !irq && acb==fixture_parent && generation==fixture_generation);
    return delivered;
}

static uint32_t prepare_bmic(ws63_parent_crypto *p,int collision)
{
    uint8_t labels[16],vector[8];
    uint32_t id=0;
    volatile uint16_t *parent=reg(fixture_parent);
    memset((void *)parent,0,196);parent[2]=0x2f41;parent[3]=0x63;
    for(unsigned i=0;i<16;++i)labels[i]=(uint8_t)(collision && i>=8 ? 15u-i : i);
    for(unsigned i=0;i<8;++i)vector[i]=(uint8_t)(0x80u+i);
    assert(ws63_parent_crypto_bind(p,fixture_parent,fixture_generation)==AUDIO_OK);
    __wrap_encrypt_set_ccmctr_session_key(1,fixture_parent,labels);
    lm_gle_acb_set_iv(1,fixture_parent,vector);
    for(unsigned i=0;i<4;++i)parent[27+i]=(uint16_t)(vector[i*2]|((unsigned)vector[i*2+1]<<8));
    parent[32]=23;parent[35]=25;
    assert(ws63_parent_crypto_seal(p)==AUDIO_OK);
    assert(ws63_parent_crypto_reserve_iob(fixture_parent,fixture_generation,1,0,&id)==AUDIO_OK);
    construct(id,1);
#ifdef WS63_AUDIO_VENDOR_FT2
    uint32_t words[2];
    assert(audio_iob_syncword_encode_validated(id,1,words)==AUDIO_OK);
    volatile uint16_t *s=reg(1);
    s[91]=(uint16_t)words[0];s[92]=(uint16_t)(words[0]>>16);
    s[89]=(uint16_t)words[1];s[90]=(uint16_t)(words[1]>>16);
    s[77]=0x4100;s[84]=0x800;
#endif
    return id;
}

int main(int argc,char **argv)
{
    assert(argc==2);
#define CASE(name) (!strcmp(argv[1],name))
    fixture_parent=(uint16_t)(CASE("wrong-handle")?3:0);
    fixture_generation=CASE("wrong-gen")?2u:1u;
    delivered=!CASE("missing-delivery");
    ws63_parent_crypto p={0},again={0};
    const uint32_t id=prepare_bmic(&p,CASE("collision"));
    volatile uint16_t *parent=reg(fixture_parent),*child=reg(1);
    if(CASE("stale"))parent[29]^=1;
    if(CASE("busy"))child[32]=1;
    if(CASE("selector"))parent[7]|=0x1400;
    if(CASE("auth"))authenticated=0;
    if(CASE("encrypted"))encrypted=0;
    omitted_word=CASE("omitted")?2u:0u;
    hw_failure=(unsigned)CASE("enable");
    int partial=omitted_word || hw_failure;
    int allowed=CASE("valid") || CASE("parent-change") || CASE("child-change");
#ifdef WS63_AUDIO_VENDOR_FT2
    if(CASE("wrong-tx"))child[84]^=0x800;
    if(CASE("wrong-rx"))child[77]^=0x4000;
    if(CASE("wrong-low"))child[91]^=1;
    if(CASE("wrong-high"))child[90]^=1;
    if(CASE("legacy"))child[4]^=1;
    if(CASE("lost-selector") || CASE("lost-high") || CASE("lost-low"))allowed=1;
#endif
    audio_result r=ws63_parent_crypto_install_iob(fixture_parent,fixture_generation,1,id,1,
                                                   (uint8_t)!CASE("wrong-role"));
    assert(r==(allowed?AUDIO_OK:AUDIO_E_SECURITY));
    assert(parent[32]==23 && parent[35]==25 && child[32]==(unsigned)CASE("busy") && !child[35]);
    if(!allowed && !partial) {
        assert(!hw_writes && !p.iso_active && !p.claim_installed && !child[2]);
        assert(ws63_parent_crypto_retire(&p)==AUDIO_OK && ws63_parent_crypto_cleared(&p));
        return 0;
    }
    assert(hw_writes==3 && !memcmp(hw_order,"EKI",3) && p.iso_active);
    for(unsigned i=0;i<16;i++)assert(hw_key[i]==15u-i);
    for(unsigned i=0;i<4;++i)assert(parent[27+i]==(hw_iv[i*2]|((unsigned)hw_iv[i*2+1]<<8)));
    if(allowed) {
        for(unsigned i=0;i<16;i++)assert(p.session_key[i]==i);
        assert(p.observation.installed==1 && p.observation.setup_matched==1);
        child[32]=10;
        irq=1;assert(ws63_parent_crypto_iob_live(0,1,1,id,1)==AUDIO_OK);irq=0;
        assert(ws63_parent_crypto_iob_live(0,1,1,id,1)==AUDIO_OK);
        if(CASE("parent-change"))parent[27]^=1;
        if(CASE("child-change"))child[30]^=1;
#ifdef WS63_AUDIO_VENDOR_FT2
        assert(p.observation.child_sel168==2 && p.observation.child_sel154==2);
        assert(p.observation.child_sync==(child[91]|((uint32_t)child[92]<<16)));
        if(CASE("lost-selector"))child[77]^=0x2000;
        if(CASE("lost-high"))child[89]^=1;
        if(CASE("lost-low"))child[92]^=1;
#endif
        assert(ws63_parent_crypto_iob_live(0,1,1,id,1)==(CASE("valid")?AUDIO_OK:AUDIO_E_SECURITY));
        assert(child[32]==10);
    }
    assert(ws63_parent_crypto_retire_iob(0,1,1,1)==AUDIO_E_BUSY);
    child_live=0;assert(ws63_parent_crypto_retire_iob(0,1,1,1)==AUDIO_E_BUSY);
    child_lm_live=0;assert(ws63_parent_crypto_retire_iob(0,1,1,1)==AUDIO_OK);
    assert(ws63_parent_crypto_retire(&p)==AUDIO_OK && ws63_parent_crypto_cleared(&p));
    const uint32_t id2=prepare_bmic(&again,0);
    assert(ws63_parent_crypto_install_iob(0,1,1,id2,1,1)==AUDIO_E_SECURITY);
    assert(hw_writes==3 && !again.iso_active);
    assert(ws63_parent_crypto_retire(&again)==AUDIO_OK && ws63_parent_crypto_cleared(&again));
    return 0;
}
