/* Execute the diagnostic fixture's real close and periodic RX implementation.
 * Native TX/resource stubs below are ownership models, never RF evidence. */
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
int osal_printk(const char *format,...);
#include "../app/audio_pdu_exercise.c"

static int irq,owned,close_busy,collect_error;
static unsigned close_calls,submissions,pending,verdict_logs;
static uint64_t clock_us;
static uint32_t free_pd=10,free_buffers=6;
int osal_in_interrupt(void) { return irq; }
uint64_t uapi_tcxo_get_us(void) { return clock_us; }
int osal_printk(const char *format,...)
{
    if(strstr(format,"PCM_PDU_VERDICT"))++verdict_logs;
    return 0;
}
void *hw_em_tx_desc_get_txpd_free_list(void) { return &free_pd; }
void *hw_em_get_gle_tx_buff_free_list(void) { return &free_buffers; }
uint32_t list_size(const void *p) { return *(const uint32_t *)p; }
audio_result ws63_native_tx_open(uint16_t h,uint32_t gen,uint16_t max)
{
    assert(h==3 && gen==7 && max==320 && !owned);
    owned=1;free_pd-=2;free_buffers-=2;return AUDIO_OK;
}
audio_result ws63_native_tx_start_at(uint16_t h,uint32_t gen,uint64_t when)
{ assert(h==3 && gen==7 && owned && when>clock_us);return AUDIO_OK; }
audio_result ws63_native_tx_submit(uint16_t h,uint32_t gen,uint32_t ticket,
    const uint8_t *data,uint16_t length,uint64_t deadline)
{
    assert(h==3 && gen==7 && owned && !pending && data && length==320);
    assert(ticket==submissions+1 && deadline>clock_us);
    ++submissions;pending=ticket;return AUDIO_OK;
}
audio_result ws63_native_tx_take(uint16_t h,uint32_t gen,ws63_native_tx_result *r)
{
    assert(h==3 && gen==7 && owned);
    if(collect_error)return AUDIO_E_RESOURCE;
    if(!pending)return AUDIO_E_BUSY;
    memset(r,0,sizeof(*r));r->ticket=pending;r->result=AUDIO_OK;pending=0;
    return AUDIO_OK;
}
audio_result ws63_native_tx_close(uint16_t h,uint32_t gen)
{
    assert(h==3 && gen==7 && owned && !pending);++close_calls;
    if(close_busy)return AUDIO_E_BUSY;
    owned=0;free_pd+=2;free_buffers+=2;return AUDIO_OK;
}
void ws63_native_tx_stats_get(ws63_native_tx_stats *s) { memset(s,0,sizeof(*s)); }

static void begin(void)
{
    assert(!owned && !periodic.initialized);
    close_calls=submissions=pending=verdict_logs=0;
    irq=close_busy=collect_error=0;clock_us=1000000;
    assert(audio_pdu_exercise_begin(3,7,0)==AUDIO_OK);
}
static void receive(unsigned sequence)
{
    ws63_native_rx rx={.handle=3,.generation=7,.length=320,
        .metadata_valid=1,.native_base=sequence};
    for(unsigned n=0;n<160;n++) {
        uint16_t sample=(uint16_t)(32768u+sequence*160u+n);
        rx.payload[2*n]=(uint8_t)sample;rx.payload[2*n+1]=(uint8_t)(sample>>8);
    }
    audio_pdu_exercise_receive(&rx);
}
static void run(unsigned frames)
{
    for(unsigned n=1;n<=80;n++) {
        clock_us=1000000+(uint64_t)(n-1)*10000;
        assert(audio_pdu_exercise_poll(clock_us/1000)==AUDIO_OK);
        if(n<=frames)receive(n);
    }
    assert(submissions==80 && test.received==frames);
}
int main(void)
{
    audio_result verdict=AUDIO_E_UNSUPPORTED;
    begin();run(79);close_busy=1;
    assert(audio_pdu_exercise_close(&verdict)==AUDIO_E_BUSY);
    assert(verdict==AUDIO_E_UNSUPPORTED && owned && periodic.initialized && test.active);
    assert(!verdict_logs && test.done==80);
    /* A retry must not resume generation or reuse resources still native-owned. */
    unsigned before=submissions;clock_us+=100000;
    assert(audio_pdu_exercise_poll(clock_us/1000)==AUDIO_OK && submissions==before);
    close_busy=0;
    assert(audio_pdu_exercise_close(&verdict)==AUDIO_OK && verdict==AUDIO_E_DATA);
    assert(!owned && !periodic.initialized && !test.active && verdict_logs==1);
    assert(free_pd==10 && free_buffers==6 && close_calls==2);
    assert(audio_pdu_exercise_close(&verdict)==AUDIO_E_STATE && close_calls==2);

    begin();run(80);verdict=AUDIO_E_UNSUPPORTED;
    assert(audio_pdu_exercise_close(NULL)==AUDIO_E_ARGUMENT && !close_calls);
    irq=1;assert(audio_pdu_exercise_close(&verdict)==AUDIO_E_CONTEXT);
    assert(owned && periodic.initialized && !test.closing && !close_calls);
    irq=0;collect_error=1;
    assert(audio_pdu_exercise_close(&verdict)==AUDIO_E_RESOURCE);
    assert(owned && periodic.initialized && !close_calls && verdict==AUDIO_E_UNSUPPORTED);
    collect_error=0;
    /* Real periodic_stop refuses a borrowed callback buffer. TX has retired,
     * but the fixture must retain RX and must not close TX twice on retry. */
    periodic.busy=1;
    assert(audio_pdu_exercise_close(&verdict)==AUDIO_E_CONTEXT);
    assert(!owned && periodic.initialized && test.active && close_calls==1);
    assert(!verdict_logs && verdict==AUDIO_E_UNSUPPORTED);
    periodic.busy=0;
    assert(audio_pdu_exercise_close(&verdict)==AUDIO_OK && verdict==AUDIO_OK);
    assert(!periodic.initialized && close_calls==1 && verdict_logs==1);
    assert(free_pd==10 && free_buffers==6);
    puts("fixture close: ownership retirement independent from PCM verdict; host model only");
    return 0;
}
