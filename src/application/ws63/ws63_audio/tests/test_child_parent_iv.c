/* Use synthetic material only. One test process models one boot. */
#define main legacy_crypto_main
#include "test_parent_crypto.c"
#undef main

static void prepare(ws63_parent_crypto *p,uint32_t *id)
{
    volatile uint16_t *parent=reg(3);
    memset((void *)parent,0,196);
    parent[2]=0x2f41;parent[3]=0x63;
    assert(ws63_parent_crypto_bind(p,3,9)==AUDIO_OK);
    inputs(p,0);
    for(unsigned i=0;i<4;i++)parent[27+i]=(uint16_t)(p->iv_basis[2*i]|((unsigned)p->iv_basis[2*i+1]<<8));
    parent[27]^=parent[3];
    parent[32]=19;parent[35]=25;
    assert(ws63_parent_crypto_seal(p)==AUDIO_OK);
    assert(ws63_parent_crypto_reserve_iob(3,9,1,0,id)==AUDIO_OK);
    construct(*id,1);
}

int main(int argc,char **argv)
{
    assert(argc==2);
    ws63_parent_crypto p={0},next={0};
    uint32_t id=0;
    prepare(&p,&id);
    volatile uint16_t *parent=reg(3),*child=reg(1);
    assert(ws63_parent_crypto_install_iob(3,9,1,id,1,0)==AUDIO_E_SECURITY);
    assert(ws63_parent_crypto_install_iob(3,8,1,id,1,1)==AUDIO_E_STALE);
    const unsigned fields[]={3,4,27,28,29,30,77,84};
    for(unsigned i=0;i<sizeof(fields)/sizeof(fields[0]);i++) {
        const unsigned off=fields[i];
        uint16_t bit=(uint16_t)(off==77?0x2000:off==84?0x400:1);
        parent[off]^=bit;
        assert(ws63_parent_crypto_install_iob(3,9,1,id,1,1)==AUDIO_E_SECURITY);
        parent[off]^=bit;
    }
    for(unsigned i=32;i<=37;i++) {
        child[i]=1;
        assert(ws63_parent_crypto_install_iob(3,9,1,id,1,1)==AUDIO_E_SECURITY);
        assert(child[i]==1);child[i]=0;
    }
    assert(!hw_writes && !p.iso_active);
    omitted_word=!strcmp(argv[1],"omitted")?3u:0u;
    hw_failure=(unsigned)!strcmp(argv[1],"enable");
    int fail=omitted_word || hw_failure;
    assert(ws63_parent_crypto_install_iob(3,9,1,id,1,1)==(fail?AUDIO_E_SECURITY:AUDIO_OK));
    assert(hw_writes==3 && !memcmp(hw_order,"EKI",3));
    assert(parent[32]==19 && parent[35]==25 && !child[32] && !child[35]);
    assert(parent[3]!=child[3] || parent[4]!=child[4]);
    for(unsigned i=0;i<4;i++)
        assert((hw_iv[i*2]|((unsigned)hw_iv[i*2+1]<<8))==parent[27+i]);
    if(!fail) {
        assert(!memcmp(hw_key,p.session_key,16));
        assert(p.observation.setup_matched==1 && p.observation.parent_match==1);
        child[32]=13;
        irq=1;assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_OK);irq=0;
        assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_OK);
        assert(p.observation.child_match==2 && p.observation.task_sampled==1);
        if(!strcmp(argv[1],"child-change"))child[30]^=1;
        else if(!strcmp(argv[1],"parent-change"))parent[28]^=1;
        else assert(!strcmp(argv[1],"valid"));
        int changed=strcmp(argv[1],"valid")!=0;
        assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==(changed?AUDIO_E_SECURITY:AUDIO_OK));
        assert(p.observation.task_mismatch==(unsigned)changed && child[32]==13);
    }
    assert(ws63_parent_crypto_retire_iob(3,9,1,1)==AUDIO_E_BUSY);
    child_live=0;assert(ws63_parent_crypto_retire_iob(3,9,1,1)==AUDIO_E_BUSY);
    child_lm_live=0;assert(ws63_parent_crypto_retire_iob(3,9,1,1)==AUDIO_OK);
    retired(&p);
    prepare(&next,&id);
    assert(ws63_parent_crypto_install_iob(3,9,1,id,1,1)==AUDIO_E_SECURITY);
    assert(!next.iso_active && hw_writes==3);
    retired(&next);assert(!locks);
    return 0;
}
