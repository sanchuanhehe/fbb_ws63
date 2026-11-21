/* Actual TX adapter, explicit allocator/clock/original-fill fixtures.
 * The RV32 composition separately executes the pinned original constructors. */
#define main unused_base_models
#define evt_task_gle_iob_prog_tx_node fixture_prog_tx_node
#include "test_native_tx.c"
#undef main
#undef evt_task_gle_iob_prog_tx_node
uint16_t g_em_comm_sed_offset=3420;
static unsigned filled;
extern void evt_task_gle_iob_fill_txpd(void *,void *);
void native_evt_task_gle_iob_fill_txpd(void *e,void *node)
{
    assert(e==env && depth);++filled;
    uint16_t i=u16((uint8_t *)node+4);
    ws63_test_em[64+28*i+18]=0xc2; /* original frame2 low6=2, retain upper bits */
}
void evt_task_gle_iob_prog_tx_node(void *e,void *node)
{
    evt_task_gle_iob_fill_txpd(e,node);
    assert((ws63_test_em[64+28*u16((uint8_t *)node+4)+18]&15u)==11u);
    fixture_prog_tx_node(e,node);
}
static void phy(void)
{
    p16(env+40,1);env[60]=env[61]=2;env[62]=env[63]=4;
    uint8_t *s=ws63_test_em+3420+196;
    p16(s+92,0x6404);p16(s+168,0x800);p16(s+126,0x3b);
}
int main(void)
{
    uint8_t data[320];memset(data,0x63,sizeof(data));native_profile(1);phy();
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    assert(ws63_native_tx_submit(1,11,1,data,320,10000)==AUDIO_OK);
    produce_current_group();assert(programs==1 && filled==1);
    ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
    assert(s.phy_applied==1 && s.phy_before==0xc2 && s.phy_after==0xcb);
    returned(0,0x80);ws63_native_tx_result r;
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.result==AUDIO_E_TX_UNCONFIRMED);
    assert(ws63_native_tx_submit(1,11,2,data,320,10000)==AUDIO_OK);
    unsigned before=filled;
    /* Known unsupported modulation is rejected BEFORE original construction,
     * nonce burn or queue publication. Original payload bytes stay intact. */
    p16(ws63_test_em+3420+196+92,0x4404);
    produce_current_group();assert(filled==before && programs==1);
    ws63_native_tx_stats_get(&s);
    assert(s.phy_faults==1 && s.phy_applied==1 && s.programmed==1 && s.counter_used==1);
    /* The fault makes this fixture's link unavailable too. Never revive the
     * same live session after rejection; collect cancellation then retire. */
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);retired_close();
    assert(!allocated[0] && !allocated[1] && !buffer_used[0] && !buffer_used[1]);
    unsigned k=osal_irq_lock();evt_task_gle_iob_fill_txpd(env,nodes[0]);osal_irq_restore(k);
    assert(ws63_test_em[64+18]==0xc2); /* inactive/foreign path stays native */
    return 0;
}
