/* Synthetic EM only. Reuse the real installation/retirement owner and its fixture. */
#define main legacy_crypto_main
#include "test_parent_crypto.c"
#undef main
#include "ws63_ccm_selector.h"

uint16_t g_em_comm_txpd_desc_offset=1700,g_em_gle_rx_desc_offset=1800;
uint8_t g_em_gle_rx_desc_count=3;

int main(int argc,char **argv)
{
    assert(argc==2);
    int rx_first=!strcmp(argv[1],"rx"),invalid=!strcmp(argv[1],"invalid");
    int short_rx=!strcmp(argv[1],"short_rx"),bad_rx=!strcmp(argv[1],"bad_rx32");
    int lead=short_rx || bad_rx || !strcmp(argv[1],"tx_lead");
    assert(rx_first || invalid || lead || !strcmp(argv[1],"tx"));
    ws63_parent_crypto p={0};
    uint32_t id=0;
    reg(3)[2]=0x2f41;reg(3)[7]=0x97ff;
    assert(ws63_parent_crypto_bind(&p,3,9)==AUDIO_OK);
    inputs(&p,0);assert(ws63_parent_crypto_seal(&p)==AUDIO_OK);
    assert(ws63_parent_crypto_reserve_iob(3,9,1,0,&id)==AUDIO_OK);
    construct(id,1);reg(1)[7]=lead?0x17ff:0x23ff;
    assert(ws63_parent_crypto_install_iob(3,9,1,id,1,1)==AUDIO_OK);
    assert(!ws63_ccm_selector_retired(&p.observation));
    uint8_t *tx=ws63_test_em+1700,*rx=ws63_test_em+1872;
    uint16_t *t=(uint16_t *)tx,*r=(uint16_t *)rx;
    t[2]=0x71c0;t[4]=0x89;t[12]=324;
    r[1]=0x8090;r[2]=0x58;r[12]=0x40;r[13]=(324u<<5)|7u;
    unsigned k=osal_irq_lock();irq=1;
    /* Old binding/generation cannot consume a first slot. */
    ws63_ccm_selector_pd_locked(8,1,&child_env,WS63_CCM_TX,4,0,NULL,0);
    ws63_ccm_selector_pd_locked(9,1,&child_lm,WS63_CCM_TX,6,0,NULL,0);
    reg(1)[32]=3;reg(1)[33]=4;reg(1)[34]=0xffa5;
    reg(1)[35]=5;reg(1)[36]=6;reg(1)[37]=0xfffb;
    if(lead) {
        /* Simulate the archived ordering. TX 32 at 46 predates RX 1 at 52.
         * Only the parent selector changes between the two 32nd observations. */
        for(unsigned n=0;n<32;n++)
            ws63_ccm_selector_pd_locked(9,1,&child_env,WS63_CCM_TX,(uint16_t)(15+n),0,tx,0x71c0);
        reg(3)[7]=0;
        for(unsigned n=1;n<=32;n++) {
            if(n==32 && short_rx)break;
            ws63_ccm_selector_pd_locked(9,1,&child_env,WS63_CCM_RX,
                (uint16_t)(n==32?87:51+n),1,(n==32 && bad_rx)?NULL:rx,324);
        }
        /* Late and stale callbacks cannot supply a missing current row. */
        ws63_ccm_selector_pd_locked(8,1,&child_env,WS63_CCM_RX,88,1,rx,324);
    } else {
        ws63_ccm_selector_pd_locked(9,1,&child_env,WS63_CCM_RX,10,1,
            invalid?ws63_test_em+sizeof(ws63_test_em):rx,324);
        if(invalid)reg(1)[2]=0x700;
        ws63_ccm_selector_pd_locked(9,1,&child_env,WS63_CCM_TX,13,0,tx,0x71c0);
        reg(1)[2]=0xf00;reg(1)[7]=0x1800;r[1]=0x8000;
        for(unsigned i=2;i<=36;i++) {
            if(i==32 && invalid)p.sealed=0;
            if(rx_first)ws63_ccm_selector_pd_locked(9,1,&child_env,WS63_CCM_RX,40,1,rx,324);
            ws63_ccm_selector_pd_locked(9,1,&child_env,WS63_CCM_TX,43,0,tx,0x71c0);
            if(!rx_first)ws63_ccm_selector_pd_locked(9,1,&child_env,WS63_CCM_RX,40,1,rx,324);
            p.sealed=1;
        }
        uint16_t saved=g_em_gle_rx_desc_offset;
        g_em_gle_rx_desc_offset=g_em_comm_sed_offset;
        ws63_ccm_selector_pd_locked(9,1,&child_env,WS63_CCM_RX,50,0,ws63_test_em+g_em_comm_sed_offset,324);
        g_em_gle_rx_desc_offset=saved;
        for(unsigned i=36;i<WS63_CCM_LIMIT+2;i++)
            ws63_ccm_selector_pd_locked(9,1,&child_env,WS63_CCM_TX,(uint16_t)i,0,tx,0x71c0);
    }
    irq=0;osal_irq_restore(k);
    assert(hw_writes==3 && !locks && !p.fault);
    assert(ws63_parent_crypto_retire_iob(3,9,1,1)==AUDIO_E_BUSY);
    assert(!ws63_ccm_selector_retired(&p.observation));
    child_live=child_lm_live=0;
    assert(ws63_parent_crypto_retire_iob(3,9,1,1)==AUDIO_OK);
    retired(&p);
    ws63_parent_crypto_observation o;
    assert(ws63_parent_crypto_observe(&p,&o)==AUDIO_OK);
    irq=1;assert(!ws63_ccm_selector_retired(&o));irq=0;
    ++o.epoch;assert(!ws63_ccm_selector_retired(&o));--o.epoch;
    const ws63_ccm_log *q=ws63_ccm_selector_retired(&o);
    assert(q && q->mask==(short_rx?15:31) && q->tx==32 && q->rx==(short_rx?31:32));
    const ws63_ccm_point *d=q->rows;
    if(lead) {
        assert(q->tx_pd.count==32 && q->rx_pd.count==q->rx && q->invalid==(bad_rx?16:0));
        assert(d[3].event==46 && d[3].kind==WS63_CCM_TX && d[3].ordinal==32);
        assert(d[3].sample[1].parent==0x1400 && d[3].sample[1].child==0x1400 &&
               d[2].event==52 && !d[2].sample[1].parent);
        if(short_rx) {
            ws63_ccm_point blank={0};
            assert(!memcmp(&d[4],&blank,sizeof(blank)));
        } else {
            assert(d[4].event==87 && d[4].kind==WS63_CCM_RX && d[4].ordinal==32);
            if(bad_rx)assert(d[4].reason==WS63_CCM_OWNER && !d[4].sample[1].child);
            else assert(d[4].status==0x8090 && !d[4].sample[1].parent &&
                        d[4].sample[0].child==d[3].sample[0].child);
        }
        return 0;
    }
    assert(q->tx_pd.count==300 && q->tx_pd.omitted==2 && q->tx_pd.data[299][0]==299);
    assert(q->rx_pd.count==37 && !q->rx_pd.omitted && q->rx_pd.data[36][10]==WS63_CCM_PD);
    assert(q->rx_pd.data[36][1]==0 && q->rx_pd.data[36][3]==0 && q->rx_pd.data[36][6]==0);
    if(!invalid) {
        const uint16_t *data=q->rx_pd.data[0];
        assert(data[0]==10 && data[1]==1872 && data[3]==5 && data[4]==6 && data[5]==0x207b);
        assert(data[6]==0x8090 && data[7]==0x58 && data[8]==10375 && data[9]==64 && !data[10]);
    }
    assert(!d[0].kind && d[0].event==UINT16_MAX && !d[0].reason && !d[0].sample[0].tx[0]);
    assert(d[1].event==13 && d[1].kind==WS63_CCM_TX && d[1].ordinal==1);
    assert(d[1].offset==1700 && d[1].control==0x71c0 && d[1].length==324 && d[1].bit6);
    assert(d[2].event==10 && d[2].kind==WS63_CCM_RX && d[2].ordinal==1);
    assert(d[3].kind==WS63_CCM_TX && d[3].ordinal==32 && d[3].event==43);
    assert(d[4].kind==WS63_CCM_RX && d[4].ordinal==32 && d[4].event==40);
    if(invalid) {
        assert(q->invalid==30 && d[1].reason==WS63_CCM_PROTECTION &&
            d[2].reason==WS63_CCM_PD && d[3].reason==WS63_CCM_OWNER && d[4].reason==WS63_CCM_OWNER);
        assert(!d[2].length && !d[3].sample[0].child);
    } else {
        assert(!q->invalid && d[2].status==0x8090 && d[2].bit6 && d[2].length==324);
        assert(d[2].offset==1872 && d[2].control==0x58 && d[3].sample[1].child==0x1800);
        ws63_ccm_fields expected={0x1400,0x2000,0xf00,0xf00,{3,4,0x25},{5,6,0x7b}};
        for(unsigned i=0;i<2;i++)assert(!memcmp(&d[2].sample[i],&expected,sizeof(expected)));
    }
    return 0;
}
