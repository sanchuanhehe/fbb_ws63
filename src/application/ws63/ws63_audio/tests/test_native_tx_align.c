/* Explicit address experiment: actual owner, allocator and RF modeled. */
#define main retained_tx_models
#define em_alloc_gle_pri_tx_buff fixture_buffer_alloc
#define em_free_gle_pri_tx_buff fixture_buffer_free
#define evt_task_gle_iob_prog_tx_node fixture_program_node
#define list_size fixture_list_size
#include "test_native_tx.c"
#undef list_size
#undef main
#undef em_alloc_gle_pri_tx_buff
#undef em_free_gle_pri_tx_buff
#undef evt_task_gle_iob_prog_tx_node
#include "ws63_pcm_layout.h"
#include <stdarg.h>
#include <stdlib.h>
static uint16_t original[2];
static unsigned corruption;
static unsigned arriving_list,occupied_list;
uint32_t list_size(const void *q)
{
    if(occupied_list && q==env+occupied_list) {assert(depth);return 1;}
    return fixture_list_size(q);
}
static char output[4096];
static size_t used;
audio_result ws63_native_iob_secure(uint16_t h,uint32_t gen)
{ assert(depth && h==1 && gen==11);return AUDIO_OK; }
void *em_alloc_gle_pri_tx_buff(void)
{
    uint8_t *p=fixture_buffer_alloc();if(!p)return NULL;
    unsigned n=p==buffers[0]?0u:1u;
    original[n]=(uint16_t)(g_em_gle_tx_buff_data_offset+n*g_em_gle_tx_buff_data_size+2u);
    if(arriving_list && n==1)occupied_list=arriving_list;
    if(corruption==1)p[7]=0;
    if(corruption==2)++original[n];
    if(corruption==3)++p[6];
    p16(p+4,original[n]);allocated_original[n]=original[n];return p;
}
void em_free_gle_pri_tx_buff(void *p)
{
    unsigned n=p==buffers[0]?0u:1u;
    assert(u16((uint8_t *)p+4)==original[n]);fixture_buffer_free(p);
}
void evt_task_gle_iob_prog_tx_node(void *e,void *p)
{
    unsigned n=u16((uint8_t *)p+4);uint16_t off=u16(buffers[n]+4);
    assert(!(off&3u) && off>=original[n] && off-original[n]<=3);
    fixture_program_node(e,p);p16(ws63_test_em+64+28*n+4,off);
#if defined(WS63_TX_ENVELOPE_TEST) || defined(WS63_AUDIO_VENDOR_TX_PD)
    /* This host fixture models length explicitly; only native_tx_contract.py
     * executes the original constructor. Never relabel this as native code. */
    p16(ws63_test_em+64+28*n+24,(uint16_t)(u16(aux[n]+4)+(mic?4u:0u)));
#endif
}
int osal_printk(const char *fmt,...)
{
    assert(!irq && !depth);va_list ap;va_start(ap,fmt);
    int n=vsnprintf(output+used,sizeof(output)-used,fmt,ap);va_end(ap);
    assert(n>=0 && (size_t)n<sizeof(output)-used);used+=(size_t)n;return n;
}
static void clean(void)
{
    for(unsigned n=0;n<2;n++)assert(!allocated[n] && !buffer_used[n]);
    ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
    assert(!s.reserved_txpd && !s.reserved_buffers);
}
#ifdef WS63_AUDIO_VENDOR_TX_PD
uint16_t g_em_comm_sed_offset=1852;
#ifdef WS63_AUDIO_VENDOR_TX_RETIRE
#include "ws63_tx_retire_trace.h"
static uintptr_t clock_pc;
static unsigned clock_reads;
uintptr_t ws63_test_clock_caller(void) { return clock_pc; }
void evt_task_gle_iob_flush_and_free_txnode(void) { assert(0); }
uint32_t __real_dts_gle_read_cur_clock(void) { ++clock_reads;return 0x3ffffffcu; }
extern uint32_t __wrap_dts_gle_read_cur_clock(void);
static void capture_clock(uint16_t idx,unsigned i)
{
    /* Exercise same slot across rollover. Invalid call site, changed base,
     * changed deadline and a stale event must not certify a flush observation. */
    uint32_t deadline=7;
    memcpy(aux[idx]+8,&deadline,sizeof(deadline));
    p16(env+84,8);clock_pc=(uintptr_t)evt_task_gle_iob_flush_and_free_txnode+WS63_TX_FLUSH_CLOCK_RETURN;
#ifdef WS63_AUDIO_VENDOR_FLUSH_FIRST
    if(i>=5 && i<=10) {
        uint16_t event=(uint16_t)(65534u+i);
        p16(env+148,(uint16_t)(event+(i==8?2u:0u)));
        if(i==6)p16(env+84,9);
        if(i==7)p16(aux[idx]+8,8);
        if(i==9)p16(nodes[idx]+4,99);
        if(i==10)p16(env+84,9000);
        unsigned n=clock_reads;
        irq=1;assert(__wrap_dts_gle_read_cur_clock()==0x3ffffffcu);irq=0;
        assert(clock_reads==n+1u);
        p16(env+148,(uint16_t)(event+1u));p16(env+84,8);p16(aux[idx]+8,7);p16(nodes[idx]+4,idx);
    }
#endif
    if(i==1)++clock_pc;
    unsigned before=clock_reads;
    irq=1;assert(__wrap_dts_gle_read_cur_clock()==0x3ffffffcu);irq=0;
    assert(clock_reads==before+1u);
    if(i==2)p16(env+84,7);
    if(i==3)p16(aux[idx]+8,8);
    if(i==4)p16(env+148,9);
}

static void retire_table(void)
{
    static ws63_tx_retire_trace t;
    ws63_native_tx_result r={.generation=3,.source_generation=7,.ticket=1,.generated_valid=1,.accepted_valid=1,
        .result=AUDIO_E_TX_UNCONFIRMED,.raw_valid=1,.native_event=13,.packet_counter=14,.wire_counter=13,
        .status8=133,.status10=136,.length=320,
        .pd={.handle=1,.armed=1,.observed=1,.event=13,.callback=13,.head=7984,.head_end=7984,.pd=7984,
             .coarse=0x3ffffffcu,.shift=8,.deadline=7,.clock_event=14,.retire_event=14,.clock_sampled=1,
             .program4=512,.offset=512,.pd4=512,.program24=324,.pd24=324}};
    char line[WS63_RETIRE_TEXT];
    /* Mask the saved return, never status8, the earlier program word, or
     * the composite flags. An unprogrammed row contributes to no bin. */
    ws63_native_tx_result sample=r;
#ifdef WS63_AUDIO_QUERY_RESTART
    ws63_tx_retire_start(&t,7);
#endif
    for(unsigned i=0;i<4;i++) {
        sample.status10=(uint16_t)(0xfe7fu|(i<<7));
        sample.status8=sample.pd.pd10=(uint16_t)~sample.status10;
        if(i==3) { sample.retire_context=2;sample.result=AUDIO_E_CANCELLED; }
        ws63_tx_retire_record(&t,&sample,3,7,1);
        assert(t.rows[i][6]==sample.status10 && t.pd10[i]==1);
    }
    sample.raw_valid=0;
    sample.status10=0;
    ws63_tx_retire_record(&t,&sample,3,7,1);
    assert(t.used==5 && !t.omitted);
    for(unsigned i=0;i<4;i++)assert(t.pd10[i]==1);
    memset(&t,0,sizeof(t));
#ifdef WS63_AUDIO_QUERY_RESTART
    assert(WS63_TX_PD_LIMIT==600u);
    ws63_tx_retire_start(&t,7);
    ws63_tx_retire_start(&t,8);
    assert(t.first_source==7 && t.second_source==8 && !t.first_count && !t.identity_errors);
    ws63_tx_retire_record(&t,&r,3,8,1);
    assert(t.identity_errors==1 && !t.first_count && t.used==1 && !(t.rows[0][7]&1));
    ws63_tx_retire_start(&t,9);
    assert(t.identity_errors==2 && t.second_source==8);
    memset(&t,0,sizeof(t));
    ws63_tx_retire_start(&t,7);
    for(unsigned i=0;i<291;i++)ws63_tx_retire_record(&t,&r,3,7,1);
    ws63_tx_retire_start(&t,8);
    r.source_generation=8;
    for(unsigned i=0;i<300;i++)ws63_tx_retire_record(&t,&r,3,8,1);
    assert(!t.identity_errors && t.first_count==291 && t.used==591);
    assert(t.pd10[1]==591);
    ws63_tx_retire_record(&t,&r,3,8,1);
    assert(t.identity_errors==1 && t.first_count==291 && t.used==592);
    r.source_generation=7;
    memset(&t,0,sizeof(t));
    ws63_tx_retire_start(&t,7);
#endif
#ifdef WS63_AUDIO_VENDOR_FLUSH_FIRST
    r.pd.first_flush=0x9ffdu;
#endif
    ws63_tx_retire_record(&t,&r,3,7,1);
    ws63_tx_retire_encode(&t,0,line);
    assert(!strcmp(line,"0001000d000e1f301f300085008800ff0000000400000007"));
    r.ticket=65537u;r.pd.head_end=0;r.pd.clock_sampled=0;r.result=AUDIO_E_CANCELLED;
    ws63_tx_retire_record(&t,&r,3,7,1);
    assert(t.rows[1][7]==0xf0u);
#ifdef WS63_AUDIO_VENDOR_FLUSH_FIRST
    ws63_tx_first_encode(&t,0,line);assert(!strcmp(line,"9ffd0004"));
#endif
    for(unsigned i=2;i<WS63_TX_PD_LIMIT;i++) {
#ifdef WS63_AUDIO_QUERY_RESTART
        if(i==300) {
            ws63_tx_retire_start(&t,8);
            r.source_generation=8;
        }
#endif
        ws63_tx_retire_record(&t,&r,3,r.source_generation,1);
    }
#ifdef WS63_AUDIO_QUERY_RESTART
    assert(!t.identity_errors && t.first_count==300 && t.used==600);
#endif
    ws63_tx_retire_encode(&t,0,line);
    assert(strlen(line)==sizeof(line)-1u);
    ws63_tx_retire_encode(&t,t.used-1u,line);assert(strlen(line)==48u);
    ws63_tx_retire_encode(&t,t.used,line);assert(!line[0]);
    ws63_tx_retire_record(&t,&r,3,7,1);
    assert(t.omitted==1 && t.used==WS63_TX_PD_LIMIT && t.rows[0][7]==255u);
    assert(!t.pd10[0] && t.pd10[1]==WS63_TX_PD_LIMIT && !t.pd10[2] && !t.pd10[3]);
#ifdef WS63_AUDIO_VENDOR_FLUSH_FIRST
    ws63_tx_first_encode(&t,0,line);assert(strlen(line)==4u*WS63_FIRST_PER_LINE);
    ws63_tx_first_encode(&t,t.used-1u,line);assert(!strcmp(line,"0004"));
    ws63_tx_first_encode(&t,t.used,line);assert(!line[0]);
    t.used=0;r.ticket=1;r.pd.head_end=r.pd.head;r.pd.clock_sampled=1;r.result=AUDIO_E_TX_UNCONFIRMED;
    r.pd.first_flush=0xdffdu;r.pd.clock_event=r.pd.retire_event=13;
    ws63_tx_retire_record(&t,&r,3,7,1);
    assert(t.rows[0][7]==255 && t.first_flush[0]==1);
#endif
#ifndef WS63_AUDIO_QUERY_RESTART
    ws63_tx_retire_reset(&t);
    assert(!t.used && !t.omitted);
    for(unsigned i=0;i<4;i++)assert(!t.pd10[i]);
#endif
}
#endif
static void tx_pd_window(void)
{
    uint8_t data[320];memset(data,0x63,sizeof(data));
    g_em_gle_tx_buff_data_offset=512;native_profile(1);mic=1;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    for(unsigned i=0;i<WS63_TX_PD_LIMIT+1u;i++) {
        uint16_t event=(uint16_t)(65534u+i);p16(env+148,event);
        assert(ws63_native_tx_submit(1,11,10+i,data,320,10000)==AUDIO_OK);
        program();
        uint16_t idx=u16((uint8_t *)last_node+4),pd=(uint16_t)(64u+28u*idx);
        uint8_t *sed=ws63_test_em+2048;
        p16(sed+22,i==1?0xffff:pd);p16(sed+156,13);p16(sed+100,26);
        irq=1;
        ws63_native_tx_observe_installed(env,12,17,0);
        ws63_native_tx_observe_installed(env+1,11,18,0);
        if(i==2)g_em_comm_sed_offset=65535;
        if(i==3)p16(env+148,40);
        ws63_native_tx_observe_installed(env,11,19,0);
        g_em_comm_sed_offset=1852;p16(env+148,event);p16(sed+22,0);
        ws63_native_tx_observe_installed(env,11,20,0);
        irq=0;
        p16(env+148,(uint16_t)(event+1u));
#ifdef WS63_AUDIO_VENDOR_TX_RETIRE
        capture_clock(idx,i);
#endif
        returned(0,128);
        ws63_native_tx_result r;assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK);
        assert(r.raw_valid && r.status10==128 && r.result==AUDIO_E_TX_UNCONFIRMED);
        if(i==WS63_TX_PD_LIMIT) { assert(!r.pd.armed && !r.pd.observed);continue; }
        assert(r.pd.armed && r.pd.index==idx && r.pd.pd==pd && r.pd.callback==19);
#ifdef WS63_AUDIO_VENDOR_TX_RETIRE
        assert(r.pd.clock_sampled==(i==0 || i>=5));
#ifdef WS63_AUDIO_VENDOR_FLUSH_FIRST
        if(i==1)assert(!r.pd.first_flush);
        else if(i==2 || i==3 || i==6 || i==7 || i==9)assert(r.pd.first_flush==1);
        else if(i==8)assert(r.pd.first_flush==2);
        else if(i==10)assert(r.pd.first_flush==1); /* Later base change invalidates the whole sample. */
        else if(i==5)assert(r.pd.first_flush==0x9ffdu);
        else assert(r.pd.first_flush==0xdffdu);
#endif
        if(i==4)continue;
        if(r.pd.clock_sampled)assert(r.pd.deadline==7 && r.pd.shift==8 && r.pd.coarse==0x3ffffffcu);
#endif
        assert(r.pd.retire_event==(uint16_t)(event+1u) && r.pd.program24==324);
        if(i==2 || i==3) { assert(r.pd.observed==2 && r.pd.pd24==0);continue; }
        assert(r.pd.observed==1 && r.pd.head==r.pd.head_end && r.pd.head==(i==1?0xffff:pd));
        assert(r.pd.sed156==13 && r.pd.sed100==26 && r.pd.event==event);
        assert(r.pd.pd24==324 && r.pd.pd4==r.pd.offset && r.pd.program4==r.pd.offset);
    }
    retired_close();clean();live=present=1;
}
#endif
#ifndef WS63_TX_ENVELOPE_TEST
int main(void)
{
    native_profile(1);mic=1;g_em_gle_tx_buff_data_size=330;
#ifdef WS63_AUDIO_VENDOR_TX_PD
    tx_pd_window();
#ifdef WS63_AUDIO_VENDOR_TX_RETIRE
    retire_table();
#endif
#endif
    reject_em_sources();
    for(corruption=1;corruption<=3;corruption++) {
        assert(ws63_native_tx_open(1,11,320)==AUDIO_E_DATA);clean();
    }
    corruption=0;
    for(unsigned fail=1;fail<=4;fail++) {
        failed_at=fail;alloc_calls=0;
        assert(ws63_native_tx_open(1,11,320)==AUDIO_E_NO_CREDIT);clean();
    }
    failed_at=0;retire_at=4;alloc_calls=0;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_E_STALE);clean();live=1;retire_at=0;
    security_loss_at=4;alloc_calls=0;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_E_SECURITY);clean();mic=1;security_loss_at=0;
    /* Inject third-party work after the last allocation. Do not publish, touch
     * the foreign list, or retain our nodes. Reopening still needs empty lists. */
    for(unsigned q=240;q<=252;q+=12) {
        unsigned f=free_calls,b=buf_free_calls;
        arriving_list=q;alloc_calls=0;
        assert(ws63_native_tx_open(1,11,320)==AUDIO_E_BUSY);
        assert(occupied_list==q && alloc_calls==4 && free_calls==f+2 && buf_free_calls==b+2);
        assert(!ws63_native_tx_attached(1,11));clean();
        arriving_list=0;
        assert(ws63_native_tx_open(1,11,320)==AUDIO_E_BUSY && alloc_calls==4);
        occupied_list=0;
    }
    g_em_gle_tx_buff_data_size=326;
    /* First node cannot fit the forward shift. */
    assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);clean();
    /* First node fits already aligned, second doesn't: restore first too. */
    g_em_gle_tx_buff_data_offset=514;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);clean();
    g_em_gle_tx_buff_data_offset=512;g_em_gle_tx_buff_data_size=328;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);retired_close();clean();live=present=1;
    g_em_size=512+328-1;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_E_DATA);clean();g_em_size=sizeof(ws63_test_em);
    g_em_gle_tx_buff_data_size=330;
    for(unsigned base=512;base<516;base++) {
        g_em_gle_tx_buff_data_offset=(uint16_t)base;live=present=1;
        memset(ws63_test_em+base,0xa5,660);
        assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
        ws63_native_tx_capacity capacity;unsigned minimum=UINT16_MAX;
        for(unsigned n=0;n<2;n++) {
            unsigned origin=base+330u*n+2u,delta=(4u-(origin&3u))&3u;
            if(328u-delta<minimum)minimum=328u-delta;
        }
        assert(ws63_native_tx_capacity_get(1,11,&capacity)==AUDIO_OK &&
            capacity.buffer_bytes==minimum && capacity.maximum_sdu==320 && capacity.free==2);
        unsigned frees=buf_free_calls;
        uint8_t data[320];memset(data,0x63,sizeof(data));
        assert(ws63_native_tx_submit(1,11,1,data,320,10000)==AUDIO_OK);
        uint16_t off=u16(buffers[0]+4);assert(!memcmp(ws63_test_em+off,data,320));
        for(unsigned i=base;i<off;i++)assert(ws63_test_em[i]==0xa5);
        for(unsigned i=base+330;i<base+660;i++)assert(ws63_test_em[i]==0xa5);
        program();assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
        live=present=0;assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
        assert(buf_free_calls==frees && u16(buffers[0]+4)==off);
        returned(0,0);ws63_native_tx_result r;
        assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.result==AUDIO_E_CANCELLED);
        assert(ws63_native_tx_close(1,11)==AUDIO_OK);clean();
    }
#if AUDIO_MAX_SDU>=1440
    /* Live-read1532B block geometry with the actual aligned owner code.
     * Still a host allocator/retirement model, not RF or cipher correctness. */
    g_em_gle_tx_buff_data_offset=512;g_em_gle_tx_buff_data_size=1532;live=present=1;
    memset(ws63_test_em+512,0xa5,3064);
    assert(ws63_native_tx_open(1,11,1440)==AUDIO_OK);
    static uint8_t large[1440];for(unsigned i=0;i<sizeof(large);i++)large[i]=(uint8_t)(i+0x63u);
    assert(ws63_native_tx_submit(1,11,33,large,sizeof(large),10000)==AUDIO_OK);
    uint16_t off=u16(buffers[0]+4);assert(off==516 && !memcmp(ws63_test_em+off,large,sizeof(large)));
    for(unsigned i=512+1532;i<512+3064;i++)assert(ws63_test_em[i]==0xa5);
    programmed_length=1440;program();returned(0,0);ws63_native_tx_result large_result;
    assert(ws63_native_tx_take(1,11,&large_result)==AUDIO_OK && large_result.ticket==33 &&
        large_result.result==AUDIO_E_TX_UNCONFIRMED);
    retired_close();clean();programmed_length=320;
#endif
    /* Secure path must retain the token on a changed MIC/security state. */
    live=present=1;mic=1;g_em_gle_tx_buff_data_offset=512;g_em_gle_tx_buff_data_size=330;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    ws63_native_tx_drain drain;
    mic=0;assert(ws63_native_tx_drain_begin(1,11,WS63_TX_DRAIN_UPDATE,&drain)==AUDIO_E_SECURITY);
    mic=1;assert(ws63_native_tx_drain_begin(1,11,WS63_TX_DRAIN_UPDATE,&drain)==AUDIO_OK);
    mic=0;assert(ws63_native_tx_drain_end(&drain,1)==AUDIO_E_SECURITY);
    assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
    assert(ws63_native_tx_drain_end(&drain,0)==AUDIO_OK);retired_close();clean();mic=1;
    ws63_pcm_layout_report();assert(strstr(output,"PCM_TX_ALIGN_SCOPE alignment=4"));
    assert(strstr(output,"offset=516 pd_offset=516"));
    puts("TX align4 ownership/rollback/capacity: models only, not RF or cipher proof");return 0;
}
#else
uint16_t g_em_comm_sed_offset=1852; /* handle1 -> owned fixture SED2048 */
int main(int argc,char **argv)
{
    assert(argc==2);unsigned mode=(unsigned)strtoul(argv[1],NULL,10);
    native_profile(1);mic=1;g_em_gle_tx_buff_data_size=330;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    uint8_t data[320];memset(data,0x63,sizeof(data));
    assert(ws63_native_tx_submit(1,11,1,data,320,10000)==AUDIO_OK);program();
    p16(ws63_test_em+2048+22,mode==3?92:64);
    ws63_native_tx_observe_installed(env,12,88,0); /* old generation cannot seal */
    if(mode==1)returned(0,0);
    if(mode==2)++buffers[0][4];
    irq=1;ws63_native_tx_observe_installed(env,11,17,0);irq=0;
    if(mode==2)--buffers[0][4];
    if(mode!=1)returned(0,0);
    ws63_native_tx_result r;assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK);
    retired_close();clean();ws63_pcm_layout_report();
    assert(strstr(output,mode==1?"installed=1 reason=1":mode==2?"installed=1 reason=2":"installed=1 reason=0"));
    assert(strstr(output,"PCM_TX_ALIGN_SCOPE alignment=4"));
    puts(output);return 0;
}
#endif
