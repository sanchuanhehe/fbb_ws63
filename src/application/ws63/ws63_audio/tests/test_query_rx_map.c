/* Pure host metadata trial. The fixture supplies clock, scheduling and backend
 * stubs only. All input frames are generated locally. No board or real payload. */
static void inspect_line(const char *);
#define TEST_PCM_PRINT_HOOK(line) inspect_line(line)
#define TEST_PCM_LOG_OBSERVATIONS 1
#define main unused_test_main
#include "test_pcm_endpoint.c"
#undef main
#include "audio_iob_plan.h"
#include "ws63_audio_periodic.h"
static audio_periodic_rx assembler;
static unsigned printed;
static const char *scenario;
static int is_case(const char *name) { return !strcmp(scenario,name); }

/* Expected values derive from the generated source indices below, not from
 * the endpoint's private bitmap. Parse the public, retired record as sent. */
static void inspect_line(const char *s)
{
    if(!strstr(s," QUERY_RX_MAP "))return;
    assert(!irq && !endpoint.callback_depth && !deadline_active);
    assert(core.state==AUDIO_DISCONNECTED && (endpoint.phase==PARKED || endpoint.phase==DONE));
    assert(!printed);
    ++printed;
    int fault=0, end=0;
    unsigned rx,outside,duplicate,reorder,base,changes,at,seq,frame;
    char map[76];
    int n=sscanf(s,"[AUDIOPCM] QUERY_RX_MAP version=1 parent=1 session=1 generation=1 "
        "fault=%d rx=%u outside=%u dup=%u reorder=%u base=%u changes=%u at=%u seq=%u frame=%u "
        "map=%75[0-9a-f] irq=0%n",&fault,&rx,&outside,&duplicate,&reorder,&base,&changes,&at,
        &seq,&frame,map,&end);
    assert(n==11 && end>0 && strlen(map)==75 && !strcmp(s+end,"\r\n"));
    assert(fault==(is_case("fault-partial")||is_case("fault-empty") ? AUDIO_E_TIMEOUT:0));
    assert(base==(is_case("wrap")?65534u:is_case("fault-empty")?0u:52u));
    assert(outside==(unsigned)is_case("outside") && duplicate==(unsigned)is_case("duplicate"));
    assert(reorder==(unsigned)(is_case("reordered") || is_case("swapped")));
    if(is_case("outside"))assert(changes==1 && at==300 && seq==351 && frame==300);
    else if(is_case("swapped"))assert(changes==2 && at==212 && seq==263 && frame==212);
    else if(is_case("counter-gap"))assert(changes==200 && at==101 && seq==153 && frame==100);
    else if(is_case("duplicate"))assert(changes==1 && at==101 && seq==152 && frame==99);
    else assert(!changes && !at && !seq && !frame);
    unsigned present=0;
    for(unsigned i=0;i<300;i++) {
        int absent=is_case("fault-empty") || (is_case("fault-partial") && i>=16) ||
            (is_case("leading") && i<9) || (i==299 && (is_case("outside") || is_case("missing-last"))) ||
            (i==100 && (is_case("duplicate") || is_case("missing") || is_case("bad") || is_case("history")));
        char c=map[74-i/4];
        unsigned digit=(unsigned)(c<='9'?c-'0':c-'a'+10);
        assert(((digit>>(i%4))&1u)==(unsigned)!absent);
        present+=(unsigned)!absent;
    }
    assert(rx==present+duplicate+outside);
}
static void forward(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    assert(u==&core && h.id==2 && i->length==320 && i->status==AUDIO_RX_VALID);
    assert(audio_backend_receive(&core,h,p,i)==AUDIO_OK);
}
int main(int argc,char **argv)
{
    assert(argc==2);
    const char *mode=argv[1];
    scenario=mode;
    clock_us=1000000;
    audio_backend b={.capabilities=AUDIO_BACKEND_REQUIRED,.tx_credits=2,.lock=lock,.unlock=unlock,
        .now_us=clock_now,.in_isr=isr,.request=request,.transmit=transmit};
    assert(audio_core_init(&core,&b,audio_pcm_endpoint_callbacks())==AUDIO_OK);
    assert(audio_pcm_endpoint_init(&core,2)==AUDIO_OK);
    assert(audio_pcm_endpoint_attach(1)==AUDIO_OK);
    for(unsigned k=0;k<4;k++)assert(!audio_pcm_endpoint_poll() && audio_poll(&core)==AUDIO_OK);
    assert(endpoint.phase==STREAM && !endpoint.fault);
    align_source();
    const audio_callbacks callbacks={.receive=forward,.user=&core};
    assert(audio_periodic_init(&assembler,endpoint.rx,320,327,&callbacks)==AUDIO_OK);
    audio_iob_wire wire={.first_period_us=10000,.first_flush=1,.first_sdu=320,.first_pdu=327,
        .first_new_packets=1,.instant=50120,.group_interval=80};
    uint8_t pcm[320];
    unsigned fault=0;
    for(unsigned k=0;k<340;k++) {
        clock_us=endpoint.origin+k*10000u;
        assert(audio_poll(&core)==AUDIO_OK);
        assert(!audio_pcm_endpoint_poll() && audio_poll(&core)==AUDIO_OK);
        if(k<40)continue;
        unsigned i=k-40,f=i,seq=52+i;
        if((!strcmp(mode,"fault-empty") && i==0) || (!strcmp(mode,"fault-partial") && i==16)) {
            fault=1;
            assert(audio_periodic_stop(&assembler)==AUDIO_OK);
            assert(audio_backend_fault(&core,AUDIO_E_TIMEOUT)==AUDIO_OK);
            assert(audio_poll(&core)==AUDIO_OK);
            assert(endpoint.fault==AUDIO_E_TIMEOUT && endpoint.received==i);
            assert(audio_pcm_endpoint_rearm(1)==AUDIO_OK);
            assert(!printed);
            fault_source_parent_ready=AUDIO_E_BUSY;
            assert(audio_pcm_endpoint_fault_source_flush(1)==AUDIO_E_BUSY && !printed);
            fault_source_parent_ready=AUDIO_OK;
            assert(audio_pcm_endpoint_fault_source_flush(1)==AUDIO_OK);
            assert(audio_pcm_endpoint_fault_source_flush(1)==AUDIO_OK);
            break;
        }
        if(!strcmp(mode,"missing") && i==100)continue;
        if(!strcmp(mode,"missing-last") && i==299)continue;
        if(!strcmp(mode,"leading") && i<9)continue;
        if(!strcmp(mode,"counter-gap") && i>=100)seq++;
        if(!strcmp(mode,"wrap"))seq=65534+i;
        if(!strcmp(mode,"reordered") && (i==211 || i==212)) { f=423-i;seq=52+f; }
        if(!strcmp(mode,"outside") && i==299)f=300;
        if(!strcmp(mode,"swapped") && (i==211 || i==212))f=423-i;
        if(!strcmp(mode,"duplicate") && i==100)f=99;
        if(!strcmp(mode,"history") && i==100)f=0;
        assert(audio_pcm_generate_frame(&core.format,AUDIO_PCM_RAMP,0,0x1001u+160u*f,pcm,sizeof(pcm))==AUDIO_OK);
        if(!strcmp(mode,"bad") && i==100)pcm[319]^=1;
        audio_iob_periodic_identity id;
        assert(audio_iob_periodic_identify_at(&wire,1,0,0,seq,0,&id)==AUDIO_OK);
        assert(id.counter==seq && id.pdus_per_sdu==1);
        assert(audio_periodic_push(&assembler,endpoint.rx.generation,id.counter,pcm,sizeof(pcm),
                                   clock_us,clock_us+20000)==AUDIO_OK);
        assert(audio_poll(&core)==AUDIO_OK);
        assert(!printed);
    }
    if(!fault) {
        assert(audio_periodic_stop(&assembler)==AUDIO_OK);
        clock_us=endpoint.origin+3400000u;
        assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && poll_stop_tail()==AUDIO_OK);
        assert(endpoint.phase==WAIT_RELEASE);
        assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
        assert(audio_pcm_endpoint_poll()==1 && !printed);
        transport_quiet=AUDIO_E_BUSY;
        assert(audio_pcm_endpoint_reports_flush()==AUDIO_E_BUSY && !printed);
        transport_quiet=AUDIO_OK;
        assert(audio_pcm_endpoint_reports_flush()==AUDIO_OK);
        assert(audio_pcm_endpoint_reports_flush()==AUDIO_OK);
        assert(!core.stats.rx_used && !core.stats.tx_used && core.stats.credits==2);
        assert(!endpoint.skipped && endpoint.submitted==300 && !endpoint.fault);
    }
    assert(printed==1);
    return 0;
}
