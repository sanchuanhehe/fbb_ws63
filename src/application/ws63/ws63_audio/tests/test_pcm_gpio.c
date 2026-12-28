#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
static uint32_t mux,dir=0xff,ctl,irq_enable,data;
static unsigned irq,locked,writes,logs;
static long task_id=15;
static uint64_t clock_us=1000;
static uint32_t read_reg(uint32_t a)
{
    switch(a) {
    case 0x4400d020:return mux;case 0x44029000:return data;
    case 0x44029004:return dir;case 0x44029008:return ctl;case 0x4402900c:return irq_enable;
    default:assert(0);return 0;
    }
}
static void write_reg(uint32_t a,uint32_t v)
{
    assert(locked && !irq);++writes;
    if(a==0x44029004)dir=v;
    else if(a==0x44029030) { assert(v==1);data|=v; }
    else if(a==0x44029034) { assert(v==1);data&=~v; }
    else assert(0);
}
#define WS63_PCM_GPIO_TEST 1
#define GPIO_READ(a) read_reg(a)
#define GPIO_WRITE(a,v) write_reg(a,v)
#define GPIO_FENCE() ((void)0)
#include "../platform/ws63_pcm_gpio.c"
unsigned osal_irq_lock(void) { unsigned old=locked;locked=1;return old; }
void osal_irq_restore(unsigned old) { locked=old; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return task_id; }
uint64_t uapi_tcxo_get_us(void) { clock_us+=3;return clock_us; }
int osal_printk(const char *format,...)
{
    assert(!irq && !locked);char line[512];va_list a;va_start(a,format);
    int n=vsnprintf(line,sizeof(line),format,a);va_end(a);assert(n>0 && (unsigned)n<sizeof(line));
    ++logs;return n;
}
static void reset(void)
{ memset(&trace,0,sizeof(trace));mux=ctl=irq_enable=data=0;dir=0xff;irq=locked=writes=logs=0;task_id=15;clock_us=1000; }
static void begin(void)
{ ws63_pcm_gpio_bind(5,7,9,100);assert(ws63_pcm_gpio_start(1,1,5,3)==AUDIO_OK); }
int main(void)
{
    reset();begin();assert(trace.used==1 && trace.level && dir==0xfe && !logs);
    /* Real TX ticket mapping; sample index deliberately differs from counter. */
    clock_us=10000;ws63_pcm_gpio_generated(3,32,9980,9990);
    ws63_pcm_gpio_submitted(3,32,123,AUDIO_OK,10020,10030);
    ws63_native_tx_result native={.generation=5,.ticket=123,.wire_counter=65535,.raw_valid=1};
    ws63_pcm_gpio_native(3,&native);assert(trace.tx[0].mapped && trace.tx[0].counter==65535);
    ws63_pcm_gpio_received(3,32,2,11000);clock_us=71000;
    ws63_pcm_gpio_consumed(3,32,2,70900,70990);
    assert(trace.rx[0].consumed && trace.rx[0].edge==3 && !trace.fault && !logs);
    /* Nonselected work/zero fill have no marker API call or persistent allocation. */
    unsigned before=trace.used;ws63_pcm_gpio_generated(3,33,0,0);assert(trace.used==before);
    clock_us+=10000;ws63_pcm_gpio_end(AUDIO_OK);
    assert(trace.sealed && trace.restored && dir==0xff && !data && !trace.active && !trace.fault);
    before=writes;ws63_pcm_gpio_consumed(3,32,2,80000,80001);ws63_pcm_gpio_end(AUDIO_OK);assert(writes==before);
    assert(ws63_pcm_gpio_start(1,2,5,4)==AUDIO_E_STATE);
    for(unsigned condition=0;condition<5;condition++) {
        reset();ws63_pcm_gpio_bind(5,7,9,100);
        if(condition==0)mux=2;
        if(condition==1)dir=0xfe;
        if(condition==2)data=1;
        if(condition==3)ctl=1;
        if(condition==4)irq_enable=1;
        assert(ws63_pcm_gpio_start(1,1,5,3)==AUDIO_E_BUSY && !writes);
    }
    reset();begin();before=writes;task_id=9;ws63_pcm_gpio_generated(3,32,10,20);
    ws63_pcm_gpio_end(AUDIO_OK);assert(writes==before && !trace.sealed);task_id=15;
    irq=1;ws63_pcm_gpio_consumed(3,32,2,10,20);assert(writes==before);irq=0;
    ws63_pcm_gpio_generated(2,32,100,110);assert(trace.fault==AUDIO_E_STALE);
    reset();begin();clock_us+=10000;
    ws63_pcm_gpio_consumed(3,32,99,100,110);assert(trace.fault==AUDIO_E_DATA && trace.used==1);
    reset();begin();ws63_pcm_gpio_received(3,32,99,1100);
    ws63_pcm_gpio_consumed(3,32,100,1200,1300);assert(trace.fault==AUDIO_E_DATA && trace.used==1);
    reset();begin();clock_us+=10000;ws63_pcm_gpio_generated(3,32,9000,9100);
    ws63_pcm_gpio_submitted(3,32,0,AUDIO_E_NO_CREDIT,11020,11030);
    ws63_pcm_gpio_native(3,&native);assert(!trace.tx[0].mapped && !trace.fault);
    reset();begin();clock_us+=10000;ws63_pcm_gpio_generated(3,32,9000,9100);
    ws63_pcm_gpio_submitted(3,32,123,AUDIO_OK,11020,11030);
    ws63_pcm_gpio_native(3,&native);ws63_pcm_gpio_native(3,&native);assert(trace.fault==AUDIO_E_DATA);
    reset();begin();mux=2;before=writes;ws63_pcm_gpio_end(AUDIO_OK);
    assert(trace.sealed && trace.fault && !trace.restored && writes==before); /* don't steal */
    reset();begin();trace.used=EDGES;before=writes;ws63_pcm_gpio_end(AUDIO_E_TIMEOUT);
    assert(trace.fault==AUDIO_E_TIMEOUT && trace.sealed && trace.restored && writes>before && dir==0xff && !data);
    puts("GPIO trace ownership/identity/bounds model PASS; no hardware timing claim");
}
