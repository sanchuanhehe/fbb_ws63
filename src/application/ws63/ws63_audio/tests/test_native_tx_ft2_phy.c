/* Host-only constructor and allocator fixture. One independent process per case. */
#define main unused_base_models
#define evt_task_gle_iob_prog_tx_node fixture_prog_tx_node
#include "test_native_tx.c"
#undef main
#undef evt_task_gle_iob_prog_tx_node
uint16_t g_em_comm_sed_offset=3420;
static uint8_t *const sed_test=ws63_test_em+3420+196;
static unsigned filled,change_sed,post_change,skip_alias;
/* Match the existing test_secure_tx fixture. Host booleans only. */
audio_result ws63_native_iob_secure(uint16_t h,uint32_t gen)
{ assert(depth && h==1 && gen==11);return mic ? AUDIO_OK : AUDIO_E_SECURITY; }
static uint8_t raw=0xc2;
extern void evt_task_gle_iob_fill_txpd(void *,void *);
void native_evt_task_gle_iob_fill_txpd(void *e,void *node)
{
    assert(e==env && depth);++filled;
    uint16_t i=u16((uint8_t *)node+4);
    ws63_test_em[64+28*i+18]=raw;
    if(change_sed)p16(sed_test+92,0x6101);
}
void evt_task_gle_iob_prog_tx_node(void *e,void *node)
{
    if(skip_alias)native_evt_task_gle_iob_fill_txpd(e,node);
    else evt_task_gle_iob_fill_txpd(e,node);
    /* Returning from the hook is no guarantee that the original queue stopped. */
    fixture_prog_tx_node(e,node);
    if(post_change)ws63_test_em[64+28*u16((uint8_t *)node+4)+18]=0xcb;
}
int main(int argc,char **argv)
{
    assert(argc==2);
    uint8_t data[320];memset(data,0x63,sizeof(data));native_profile(1);
    p16(env+40,1);env[42]=1;env[60]=env[61]=2;env[62]=env[63]=1;
    const uint16_t coding=WS63_AUDIO_VENDOR_FT2_PILOT==0 ? 0x2a : 0x3b;
    p16(sed_test+92,0x4101);p16(sed_test+126,coding);
    p16(sed_test+154,0x4100);p16(sed_test+168,0x0800);
    assert(ws63_native_tx_open(1,11,320)==AUDIO_E_SECURITY);
    mic=1;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    assert(ws63_native_tx_submit(1,11,1,data,320,10000)==AUDIO_OK);
    int pre=1,late=0;
    if(!strcmp(argv[1],"role"))env[42]=0;
    else if(!strcmp(argv[1],"bw"))env[63]=4;
    else if(!strcmp(argv[1],"format"))env[60]=0;
    else if(!strcmp(argv[1],"rate"))p16(sed_test+92,0x6101);
    else if(!strcmp(argv[1],"pilot"))p16(sed_test+126,(uint16_t)(coding^0x11u));
    else if(!strcmp(argv[1],"polar"))p16(sed_test+126,(uint16_t)(coding^4u));
    else if(!strcmp(argv[1],"rx"))p16(sed_test+154,0x0100);
    else if(!strcmp(argv[1],"tx"))p16(sed_test+168,0);
    else if(!strcmp(argv[1],"range"))g_em_comm_sed_offset=3900;
    else {
        pre=0;
        if(!strcmp(argv[1],"native")) { raw=0xcb;late=1; }
        else if(!strcmp(argv[1],"drift")) { change_sed=1;late=1; }
        else if(!strcmp(argv[1],"post")) { post_change=1;late=1; }
        else if(!strcmp(argv[1],"alias")) { skip_alias=1;late=1; }
        else if(!strcmp(argv[1],"clean"))raw=2;
        else assert(!strcmp(argv[1],"upper"));
    }
    produce_current_group();
    ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
    assert(s.phy_faults==(unsigned)(pre||late) && !!errors==(pre||late));
    if(pre) {
        assert(!filled && !programs && !s.programmed && !s.phy_applied && !s.counter_used);
    } else {
        assert(filled==1 && programs==1 && s.programmed==1 && s.counter_used==1 && s.phy_checked==1);
        assert(s.phy_before==(skip_alias?0:raw) && s.phy_applied==(unsigned)(!late || post_change));
        uint8_t expected=post_change ? 0xcb : late ? raw : (uint8_t)((raw&0xf0u)|10u);
        assert(s.phy_after==expected && ws63_test_em[64+28*u16((uint8_t *)last_node+4)+18]==expected);
        assert(s.inflight==1 && s.returned==0);
        returned(0,0x80);ws63_native_tx_result r;
        assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.result==(late?AUDIO_E_CANCELLED:AUDIO_E_TX_UNCONFIRMED));
    }
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);retired_close();
    change_sed=0;raw=0xc2;
    unsigned k=osal_irq_lock();evt_task_gle_iob_fill_txpd(env,nodes[0]);osal_irq_restore(k);
    assert(ws63_test_em[64+18]==raw);
    return 0;
}
