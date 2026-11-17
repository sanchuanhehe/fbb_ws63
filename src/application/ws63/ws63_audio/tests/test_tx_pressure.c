/* Actual ownership functions, modeled allocator/ISR/clock, no hardware claim. */
#define main retained_native_models
#include "test_native_tx.c"
#undef main
static uint8_t pressure_pcm[320],pressure_em[4096];
static ws63_native_tx_pressure pressure;
static void snapshot(unsigned free_count,unsigned queued,unsigned inflight,unsigned done)
{
    memcpy(pressure_em,ws63_test_em,sizeof(pressure_em));unsigned signals=completion_signals;
    assert(ws63_native_tx_pressure_get(1,11,21,&pressure)==AUDIO_OK);
    assert(pressure.generation==11 && pressure.source_generation==21 && pressure.handle==1 &&
        pressure.free==free_count && pressure.queued==queued && pressure.inflight==inflight && pressure.done==done);
    assert(!memcmp(pressure_em,ws63_test_em,sizeof(pressure_em)) && completion_signals==signals && !depth && !irq);
}
static void rejected(uint32_t gen,uint32_t source,audio_result expected)
{
    memset(&pressure,0xa5,sizeof(pressure));ws63_native_tx_pressure before=pressure;
    assert(ws63_native_tx_pressure_get(1,gen,source,&pressure)==expected && !memcmp(&pressure,&before,sizeof(before)));
}
int main(void)
{
    native_profile(1);memset(pressure_pcm,0x63,sizeof(pressure_pcm));
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);snapshot(2,0,0,0);
    assert(!pressure.slot[0].ticket && !pressure.slot[1].ticket);
    assert(ws63_native_tx_submit_origin(1,11,11,pressure_pcm,320,21,900,50000)==AUDIO_OK);
    clock_us=1100;assert(ws63_native_tx_submit_origin(1,11,12,pressure_pcm,320,21,950,50000)==AUDIO_OK);
    snapshot(0,2,0,0);assert(pressure.slot[0].state==1 && pressure.slot[0].ticket==11 && !pressure.slot[0].descriptor_valid);
    assert(!pressure.slot[0].retirement_valid && !pressure.slot[0].retired_status_valid);
    rejected(10,21,AUDIO_E_STALE);rejected(11,22,AUDIO_E_STALE);rejected(11,0,AUDIO_E_ARGUMENT);
    irq=1;rejected(11,21,AUDIO_E_CONTEXT);irq=0;tid=16;rejected(11,21,AUDIO_E_CONTEXT);tid=15;
    assert(ws63_native_tx_pressure_get(1,11,21,(ws63_native_tx_pressure *)env)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_pressure_get(1,11,21,(ws63_native_tx_pressure *)ws63_test_em)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_pressure_get(1,11,21,(ws63_native_tx_pressure *)(UINTPTR_MAX-1u))==AUDIO_E_ARGUMENT);
    uint16_t old=g_em_comm_txpd_desc_offset;g_em_comm_txpd_desc_offset=4090;
    rejected(11,21,AUDIO_E_DATA);g_em_comm_txpd_desc_offset=old;
    p16(nodes[1]+4,99);rejected(11,21,AUDIO_E_DATA);p16(nodes[1]+4,1); /* second row invalid: no partial output */
    clock_us=2000;program();snapshot(0,1,1,0);
    assert(pressure.slot[0].state==2 && pressure.slot[0].programmed_us==2000 && pressure.slot[0].descriptor_valid);
    clock_us=2100;program();snapshot(0,0,2,0);
    p16(ws63_test_em+64+8,0x80);p16(ws63_test_em+64+28+10,0x2000);
    snapshot(0,0,2,0);assert(pressure.slot[0].status8==0x80 && pressure.slot[1].status10==0x2000);
    assert(!pressure.slot[0].retirement_valid && !pressure.slot[1].retirement_valid); /* raw bits do not retire */
    clock_us=3000;last_node=nodes[0];returned(0x80,0x80);snapshot(0,0,1,1);
    assert(pressure.slot[0].retirement_valid && pressure.slot[0].retired_status_valid &&
        pressure.slot[0].retirement_result==AUDIO_E_TX_UNCONFIRMED && pressure.slot[0].returned_us==3000);
    ws63_native_tx_result r;assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==11);
    snapshot(1,0,1,0);assert(!pressure.slot[0].ticket && !pressure.slot[0].retirement_valid);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);snapshot(1,0,1,0);assert(pressure.paused);
    clock_us=4000;last_node=nodes[1];returned(0,0);snapshot(1,0,0,1);
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK);snapshot(2,0,0,0);
    retired_close();rejected(11,21,AUDIO_E_STATE);
    puts("pressure MODEL: SW states/raw PD separate, no progress or premature credit; allocator/ISR fixtures");return 0;
}
