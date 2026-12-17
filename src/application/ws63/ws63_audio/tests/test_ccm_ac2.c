/* Isolated host fixtures only. Keep real installation, lifetime and owner gates. */
#define main legacy_crypto_main
#include "test_parent_crypto.c"
#undef main
#include "ws63_ccm_selector.h"

uint16_t g_em_comm_txpd_desc_offset=1700,g_em_gle_rx_desc_offset=1800;
uint8_t g_em_gle_rx_desc_count=3;

int main(int argc,char **argv)
{
    assert(argc==2);
    int setup=!strcmp(argv[1],"setup"),parent=!strcmp(argv[1],"parent"),child=!strcmp(argv[1],"child");
    assert(setup || parent || child || !strcmp(argv[1],"valid"));
    ws63_parent_crypto p={0};uint32_t id=0;
    reg(3)[2]=0x2f41;reg(3)[7]=0x83ff;
    assert(ws63_parent_crypto_bind(&p,3,9)==AUDIO_OK);
    inputs(&p,0);assert(ws63_parent_crypto_seal(&p)==AUDIO_OK);
    assert(ws63_parent_crypto_reserve_iob(3,9,1,0,&id)==AUDIO_OK);
    construct(id,1);reg(1)[7]=setup?0x1400:0x03ff;
    assert(ws63_parent_crypto_install_iob(3,9,1,id,1,1)==(setup?AUDIO_E_SECURITY:AUDIO_OK));
    assert(ws63_parent_crypto_iob_owned(3,9,1,1) && hw_writes==3);
    if(setup) {
        assert(!p.sealed && p.fault && !p.observation.installed);
        assert(ws63_parent_crypto_install_iob(3,9,1,id,1,1)==AUDIO_E_SECURITY && hw_writes==3);
    } else {
        assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==AUDIO_OK);
        uint8_t *tx=ws63_test_em+1700,*rx=ws63_test_em+1872;
        uint16_t *t=(uint16_t *)tx,*r=(uint16_t *)rx;
        t[2]=0x71c0;t[4]=0x89;t[12]=324;
        r[1]=0x8090;r[13]=324u<<5;
        unsigned k=osal_irq_lock();irq=1;
        ws63_ccm_selector_pd_locked(8,1,&child_env,WS63_CCM_TX,4,0,NULL,0);
        ws63_ccm_selector_pd_locked(9,1,NULL,WS63_CCM_RX,6,1,rx,324);
        ws63_ccm_selector_pd_locked(9,1,&child_lm,WS63_CCM_RX,7,1,rx,324);
        ws63_ccm_selector_pd_locked(9,1,&child_env,WS63_CCM_TX,13,0,tx,0x71c0);
        ws63_ccm_selector_pd_locked(9,1,&child_env,WS63_CCM_RX,52,1,rx,324);
        if(child)reg(1)[7]|=0x1400;
        if(parent)reg(3)[7]|=0x1400;
        assert(ws63_parent_crypto_iob_live(3,9,1,id,1)==((child || parent)?AUDIO_E_SECURITY:AUDIO_OK));
        irq=0;osal_irq_restore(k);
    }
    assert(!ws63_ccm_selector_retired(&p.observation));
    assert(ws63_parent_crypto_retire_iob(3,9,1,1)==AUDIO_E_BUSY);
    child_live=child_lm_live=0;
    assert(ws63_parent_crypto_retire_iob(3,9,1,1)==AUDIO_OK);
    const ws63_ccm_log *log=ws63_ccm_selector_retired(&p.observation);
    if(setup)assert(!log);
    else {
        assert(log && log->mask==7 && !log->invalid && log->tx==1 && log->rx==1);
        assert(log->rows[1].event==13 && log->rows[2].event==52 && log->rows[2].status==0x8090);
        for(unsigned i=0;i<3;i++)for(unsigned j=0;j<2;j++) {
            const ws63_ccm_fields *s=&log->rows[i].sample[j];
            assert(!s->parent && !s->child && s->parent_ctrl==0xf00 && s->child_ctrl==0xf00);
        }
    }
    retired(&p);assert(!locks && hw_writes==3);
    return 0;
}
