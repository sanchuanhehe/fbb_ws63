/* Function-level QEMU composition, NEVER linked into board firmware.
 * Actual ws63_native_tx.c + original Controller017a TXPD constructors.
 * Allocator/clock/MIC query/list/retirement remain explicit fixtures. */
#define WS63_TX_PREFIX_TEST 1
#define main unused_host_models
#define evt_task_gle_iob_prog_tx_node unused_model_program_node
#define evt_task_gle_iob_init_txpd unused_model_init_txpd
#define em_alloc_gle_pri_tx_buff fixture_buffer_alloc
#define em_free_gle_pri_tx_buff fixture_buffer_free
#define program fixture_program
#include "test_native_tx.c"
#undef main
#undef evt_task_gle_iob_prog_tx_node
#undef evt_task_gle_iob_init_txpd
#undef em_alloc_gle_pri_tx_buff
#undef em_free_gle_pri_tx_buff
#undef program
#include "ws63_pcm_layout.h"

uint16_t g_em_comm_sed_offset=3420; /* SED3616..3812, outside BOTH1532B TX blocks */
volatile uint32_t ws63_contract_status,ws63_contract_line,ws63_contract_case;
volatile uint32_t ws63_contract_offset,ws63_contract_raw,ws63_contract_length;
volatile uint32_t ws63_contract_captures,ws63_contract_restores;
volatile uint32_t ws63_contract_submit_result,ws63_contract_unchanged;
uint8_t ws63_contract_overlap_before[322],ws63_contract_overlap_after[322];
uint8_t ws63_contract_payload[1440],ws63_contract_pd[28],ws63_contract_before[28];
static uint16_t originals[2];

__attribute__((noinline,noreturn)) void ws63_contract_done(void)
{ for(;;)__asm__ volatile ("nop"); }
__attribute__((noreturn)) void __assert_fail(const char *a,const char *b,int line,const char *c)
{ (void)a;(void)b;(void)c;ws63_contract_line=(uint32_t)line;ws63_contract_status=2;ws63_contract_done(); }
void *memcpy(void *d,const void *s,size_t n)
{ uint8_t *a=d;const uint8_t *b=s;for(size_t i=0;i<n;i++)a[i]=b[i];return d; }
void *memset(void *d,int value,size_t n)
{ uint8_t *a=d;for(size_t i=0;i<n;i++)a[i]=(uint8_t)value;return d; }
int memcmp(const void *a,const void *b,size_t n)
{ const uint8_t *x=a,*y=b;for(size_t i=0;i<n;i++)if(x[i]!=y[i])return x[i]<y[i]?-1:1;return 0; }
audio_result ws63_native_iob_secure(uint16_t h,uint32_t gen)
{ assert(depth && h==1 && gen==11);return AUDIO_OK; }
void *em_alloc_gle_pri_tx_buff(void)
{
    uint8_t *p=fixture_buffer_alloc();if(p)originals[p==buffers[0]?0:1]=u16(p+4);return p;
}
void em_free_gle_pri_tx_buff(void *p)
{
    unsigned n=p==buffers[0]?0u:1u;
    assert(u16((uint8_t *)p+4)==originals[n]);++ws63_contract_restores;fixture_buffer_free(p);
}
void *list_tail(const void *q)
{ assert(q==env+252);return model_count?model_prog[model_count-1]:NULL; }
void list_insert_back(void *q,void *node)
{
    assert(q==env+252 && model_count<2 && depth && irq);
    if(model_count)memcpy(model_prog[model_count-1],&node,sizeof(node));
    memset(node,0,sizeof(node));model_prog[model_count++]=node;last_node=node;++programs;
}
void ws63_pcm_layout_capture(unsigned kind,const ws63_pcm_layout_meta *m,
    const volatile uint8_t *data,size_t available)
{
    assert(kind==WS63_LAYOUT_TX && m && m->length<=1440 && available>=m->length);
    ++ws63_contract_captures;ws63_contract_offset=m->buffer_offset;
    ws63_contract_raw=m->raw_length;ws63_contract_length=m->length;
    for(unsigned i=0;i<m->length;i++)ws63_contract_payload[i]=data[i];
    memcpy(ws63_contract_pd,ws63_test_em+64+28u*m->index,28);
}
static void program(void)
{
    unsigned before=programs;fixture_program();
#ifndef WS63_AUDIO_PCM_LAYOUT_CAPTURE
    /* Formal owner is compiled WITHOUT diagnostic hooks. Observe only after
     * its producer has returned, from the still-owned node published by the
     * real original constructor. No descriptor/PCM write or second sender. */
    if(programs!=before) {
        assert(programs==before+1 && last_node);
        uint16_t index=u16((const uint8_t *)last_node+4),offset=u16(buffers[index]+4);
        const uint8_t *pd=ws63_test_em+64+28u*index;
        ws63_pcm_layout_meta m={.index=index,.length=u16(aux[index]+4),.buffer_offset=offset,
            .raw_length=(uint16_t)(u16(pd+24)&0x7ffu)};
        ws63_pcm_layout_capture(WS63_LAYOUT_TX,&m,ws63_test_em+offset,g_em_size-offset);
    }
#else
    (void)before;
#endif
}
static void clean(void)
{
    ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
    assert(!s.reserved_txpd && !s.reserved_buffers);
    for(unsigned i=0;i<2;i++)assert(!allocated[i] && !buffer_used[i]);
}
static void complete(void)
{
    while(model_count){last_node=model_prog[0];returned(0,0);}
    ws63_native_tx_result r;
    while(ws63_native_tx_take(1,11,&r)==AUDIO_OK)
        assert(r.result==AUDIO_E_TX_UNCONFIRMED || r.result==AUDIO_E_CANCELLED || r.result==AUDIO_E_TIMEOUT);
}
static void pattern(uint8_t *p,unsigned size)
{
    uint32_t seed=0x63fbb831u;
    for(unsigned i=0;i<size;i++){seed=1664525u*seed+1013904223u;p[i]=(uint8_t)(seed>>24);}
}
static void no_credit_debt(unsigned accepted,unsigned programmed)
{
    ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
    assert(s.submitted==accepted && s.programmed==programmed && !s.invalid && !s.counter_faults);
}
/* One case per fresh VM: immutable capture and static owner are never rearmed
 * by a debugger. arg carries allocation failure step or phase0..3. */
void ws63_contract_run(unsigned kind,unsigned arg)
{
    ws63_contract_case=kind;native_profile(1);p16(env+40,1);
#ifdef WS63_AUDIO_PCM_SECURE
    mic=1;
#endif
    g_em_gle_tx_buff_data_size=(uint16_t)(kind>=20?1532:330);
    memset(ws63_test_em,0xa5,sizeof(ws63_test_em));
    p16(ws63_test_em+g_em_comm_sed_offset+196+168,0x800);
    uint8_t data[1440];pattern(data,sizeof(data));
    if(kind==9){failed_at=arg;assert(arg>=1 && arg<=4);assert(ws63_native_tx_open(1,11,320)==AUDIO_E_NO_CREDIT);clean();goto done;}
    if(kind==10){
        g_em_gle_tx_buff_data_size=321;assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);clean();goto done;
    }
    if(kind==16){
        g_em_gle_tx_buff_data_size=326;
#if WS63_TX_STORAGE_ALIGNMENT==4u && defined(WS63_AUDIO_PCM_SECURE)
        assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);clean();goto done;
#endif
    }
    if(kind==17){g_em_size=832;assert(ws63_native_tx_open(1,11,320)==AUDIO_E_DATA);clean();goto done;}
    if(kind==14){env[351]=2;assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);clean();goto done;}
    assert(ws63_native_tx_open(1,11,(uint16_t)(kind>=20?1440:320))==AUDIO_OK);
    unsigned offset=u16(buffers[0]+4);ws63_contract_offset=offset;
    memcpy(ws63_contract_before,ws63_test_em+64,28);
    if(kind==11 || kind==18 || kind==19){
        /* Public/native submit cannot borrow its own Controller EM storage.
         * Reject before copying: destination overlaps the preceding source. */
        pattern(ws63_test_em+offset-1,321);
        memcpy(ws63_contract_overlap_before,ws63_test_em+offset-1,322);
        const uint8_t *input=ws63_test_em+(kind==11?offset-1:kind==18?u16(buffers[1]+4):64);
        audio_result r=ws63_native_tx_submit(1,11,1,input,320,10000);
        ws63_contract_submit_result=(uint32_t)r;
        memcpy(ws63_contract_overlap_after,ws63_test_em+offset-1,322);
        ws63_contract_unchanged=(uint32_t)!memcmp(ws63_contract_overlap_before,ws63_contract_overlap_after,322);
        assert(r==AUDIO_E_ARGUMENT && ws63_contract_unchanged);no_credit_debt(0,0);goto close;
    }
    if(kind==3 || kind==4 || kind==12){
        if(kind==12)irq=1;
        audio_result r=ws63_native_tx_submit(1,11,1,data,kind==3?321:320,kind==4?1000:10000);
        irq=0;assert(r==(kind==3?AUDIO_E_ARGUMENT:kind==4?AUDIO_E_TIMEOUT:AUDIO_E_CONTEXT));
        for(unsigned i=0;i<320;i++)assert(ws63_test_em[offset+i]==0xa5);
        no_credit_debt(0,0);goto close;
    }
    unsigned length=kind>=20?1440u:kind==0?1u:kind==1?319u:320u;
    assert(ws63_native_tx_submit(1,11,1,data,(uint16_t)length,10000)==AUDIO_OK);
    assert(!memcmp(data,ws63_test_em+offset,length));
    for(unsigned i=512;i<offset;i++)assert(ws63_test_em[i]==0xa5);
    for(unsigned i=offset+length;i<512u+g_em_gle_tx_buff_data_size;i++)assert(ws63_test_em[i]==0xa5);
    if(kind==6 || kind==21){
        assert(ws63_native_tx_submit(1,11,2,data,(uint16_t)length,10000)==AUDIO_OK);
        assert(ws63_native_tx_submit(1,11,3,data,(uint16_t)length,10000)==AUDIO_E_NO_CREDIT);
        no_credit_debt(2,0);
    }
    if(kind==5){assert(ws63_native_tx_pause(1,11)==AUDIO_OK);complete();goto close;}
    if(kind==8){clock_us=10001;produce_current_group();assert(!programs);complete();goto close;}
    if(kind==15){
        mic=1u-mic;produce_current_group();assert(!programs && errors==1);
        ws63_native_tx_result r;assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.result==AUDIO_E_SECURITY);
        goto close;
    }
    programmed_length=(uint16_t)length;program();
    assert(programs==1 && ws63_contract_captures==1 && !errors);
    assert(ws63_contract_offset==offset && ws63_contract_raw==length+mic*4u);
    assert(u16(ws63_test_em+64+4)==offset && u16(ws63_test_em+64+24)%2048u==length+mic*4u);
    assert(!memcmp(data,ws63_contract_payload,length));
    for(unsigned i=512;i<offset;i++)assert(ws63_test_em[i]==0xa5);
    for(unsigned i=offset+length;i<512u+g_em_gle_tx_buff_data_size;i++)assert(ws63_test_em[i]==0xa5);
    if(kind==7){
        unsigned frees=buf_free_calls;assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
        live=present=0;assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
        assert(frees==buf_free_calls && u16(buffers[0]+4)==offset);
    }
    if(kind==6 || kind==21){
        program();assert(model_count==2 && u16(ws63_test_em+64)==92);
        if(kind==21) {
            unsigned a=u16(buffers[0]+4),b=u16(buffers[1]+4);
            assert(!memcmp(data,ws63_test_em+a,1440) && !memcmp(data,ws63_test_em+b,1440));
            for(unsigned i=512;i<512+3064;i++)
                if((i<a || i>=a+1440u) && (i<b || i>=b+1440u))assert(ws63_test_em[i]==0xa5);
        }
        complete();no_credit_debt(2,2);goto close;
    }
    complete();no_credit_debt(1,1);
    if(kind==13){
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
        assert(ws63_native_tx_quiescent(1,11)==AUDIO_OK);
        assert(ws63_native_tx_resume(1,11)==AUDIO_OK);
        assert(ws63_native_tx_submit(1,11,2,data,320,10000)==AUDIO_OK);
        program();complete();no_credit_debt(2,2);
    }
close:
    retired_close();clean();assert(!depth && !irq);
done:
    assert(!allocated[0] && !allocated[1] && !buffer_used[0] && !buffer_used[1]);
    ws63_contract_status=1;ws63_contract_done();
}
