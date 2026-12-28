/* Real endpoint, core, periodic assembler and retired UART formatter. The
 * public backend and clock are fixtures. No radio or remote DLI is modeled. */
#include <stdlib.h>
static void observe_line(const char *line);
#define TEST_PCM_PRINT_HOOK(line) observe_line(line)
#define TEST_PCM_LOG_OBSERVATIONS 1
#define main unused_endpoint_tests
#include "test_pcm_endpoint.c"
#undef main
#include "audio_iob_plan.h"
#include "ws63_audio_periodic.h"

static audio_periodic_rx assembler;
static const char *scenario;
static unsigned tx_frames[2],scope_rows,tx_rows,rx_rows,map_rows,final_rows;
static int mode(const char *name) { return !strcmp(name,scenario); }
static unsigned base(unsigned index) { return index?65920u:65470u; }
static int partial(unsigned index)
{ return (!index && mode("fault-first")) || (index && mode("second-fault")); }
static unsigned value(const char *line,const char *key)
{
    const char *p=strstr(line,key);assert(p);return (unsigned)strtoul(p+strlen(key),NULL,10);
}
static void observe_line(const char *line)
{
    if(strstr(line," QUERY_TX_FINAL ")) {
        assert(!final_rows++ && core.state==AUDIO_DISCONNECTED && endpoint.phase==PARKED);
        assert(value(line," index=")==(unsigned)mode("second-fault") && value(line," valid=")==1);
        assert(value(line," initial_used=")==1 && value(line," submitted=")==57 &&
               value(line," dispatch=")==57 && value(line," completed=")==56 && value(line," cancelled=")==1);
        assert(!value(line," tx_used=") && !value(line," rx_used=") && value(line," credits=")==2);
        return;
    }
    if(!strstr(line," QUERY_WINDOW") && !strstr(line," QUERY_RX_MAP "))return;
    assert(!irq && !endpoint.callback_depth && !deadline_active && core.state==AUDIO_DISCONNECTED);
    assert(endpoint.phase==PARKED || endpoint.phase==DONE);
    unsigned i=value(line," generation=")-1u;
    assert(i<2 && value(line," parent=")==1 && value(line," session=")==1);
    unsigned count=partial(i)?16u:300u;
    unsigned missing=(unsigned)(i && (mode("gaps") || mode("cancel") || mode("old-ramp")));
    if(strstr(line," QUERY_WINDOW ")) {
        assert(i==scope_rows++ && value(line," index=")==i);
        assert(value(line," complete=")==(unsigned)!partial(i));
        assert(value(line," generated=")==(partial(i)?57u:300u));
        assert(value(line," last_us=")-value(line," first_us=")==(partial(i)?560000u:2990000u));
        assert(value(line," start_us=")>=value(line," request_us="));
        if(partial(i))assert(value(line," end_us=")==value(line," last_us="));
        else assert(value(line," end_us=")>value(line," last_us="));
        assert(value(line," clock_errors=")==0);
    } else if(strstr(line," QUERY_WINDOW_TX ")) {
        assert(i==tx_rows++ && value(line," submitted=")==tx_frames[i]);
        assert(value(line," errors=")==0 && !value(line," rejected=") && !value(line," skipped="));
        if(!partial(i))assert(value(line," sent=")==300 && value(line," completed=")==300 &&
            !value(line," tx_used=") && value(line," credits=")==2);
    } else if(strstr(line," QUERY_WINDOW_RX ")) {
        assert(i==rx_rows++ && value(line," received=")==count-missing);
        assert(value(line," cancel_before=")==(unsigned)(i && mode("cancel")));
        assert(value(line," bad_rx=")==(unsigned)(i && mode("old-ramp")));
        if(!partial(i)) {
            assert(value(line," valid_consumed=")==count-missing);
            assert(!value(line," cancel_after=") && !value(line," rx_used="));
            assert(value(line," valid=")==1 && value(line," frozen=")==1);
        }
    } else {
        assert(i==map_rows++ && value(line," rx=")==count-missing);
        assert(value(line," base=")==(uint16_t)base(i));
        assert(!value(line," dup=") && !value(line," outside="));
        if(i && mode("gaps")) {
            assert(value(line," changes=")==2 && value(line," at=")==211 &&
                   value(line," seq=")==(uint16_t)(base(1)+211) && value(line," frame=")==212);
        } else assert(!value(line," changes=") && !value(line," at="));
        char map[76];assert(sscanf(strstr(line," map=")," map=%75[0-9a-f]",map)==1 && strlen(map)==75);
        for(unsigned f=0;f<300;f++) {
            int absent=f>=count || (i && ((mode("gaps") && f==67) || (mode("old-ramp") && !f) ||
                (mode("cancel") && f==299)));
            char c=map[74-f/4];
            unsigned digit=(unsigned)(c<='9'?c-'0':c-'a'+10);
            assert(((digit>>(f%4))&1u)==(unsigned)!absent);
        }
    }
}
static audio_result tx_checked(void *u,uint32_t gen,uint32_t ticket,const uint8_t *p,uint16_t n,uint64_t due)
{
    assert((gen==1 || gen==2) && n==320);
    unsigned i=gen-1u,index=tx_frames[i]++;
    assert(index<300);
    for(unsigned k=0;k<160;k++) {
        uint16_t sample=(uint16_t)(0x8002u+4u*i+index*160u+k);
        assert(p[2*k]==(uint8_t)sample && p[2*k+1]==(uint8_t)(sample>>8));
    }
    return transmit(u,gen,ticket,p,n,due);
}
static void forward(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    assert(u==&core && h.id==2 && info->status==AUDIO_RX_VALID);
    assert(audio_backend_receive(&core,h,p,info)==AUDIO_OK);
}
static void incoming(unsigned i,unsigned index)
{
    const audio_iob_wire wire={.first_period_us=10000,.first_flush=1,.first_sdu=320,.first_pdu=327,
        .first_new_packets=1,.instant=50120,.group_interval=80};
    unsigned frame=(i && mode("gaps") && (index==211 || index==212))?423u-index:index;
    uint8_t pcm[320];
    uint32_t origin=i && !(mode("old-ramp") && !index)?0x1005u:0x1001u;
    assert(audio_pcm_generate_frame(&core.format,AUDIO_PCM_RAMP,0,origin+frame*160u,pcm,sizeof(pcm))==AUDIO_OK);
    audio_iob_periodic_identity id;
    assert(audio_iob_periodic_identify_at(&wire,1,0,0,base(i)+index,0,&id)==AUDIO_OK);
    assert(id.counter==base(i)+index && id.pdus_per_sdu==1);
    assert(audio_periodic_push(&assembler,i+1u,id.counter,pcm,320,clock_us,clock_us+20000)==AUDIO_OK);
}
int main(int argc,char **argv)
{
    assert(argc==2);scenario=argv[1];clock_us=1000000;
    audio_backend b={.capabilities=AUDIO_BACKEND_REQUIRED,.tx_credits=2,.lock=lock,.unlock=unlock,
        .now_us=clock_now,.in_isr=isr,.request=request,.transmit=tx_checked};
    assert(audio_core_init(&core,&b,audio_pcm_endpoint_callbacks())==AUDIO_OK);
    assert(audio_pcm_endpoint_init(&core,1)==AUDIO_E_UNSUPPORTED);
    assert(audio_pcm_endpoint_init(&core,2)==AUDIO_OK && audio_pcm_endpoint_duration_ms()==6000);
    assert(audio_pcm_endpoint_attach(1)==AUDIO_OK);
    for(unsigned k=0;k<3;k++)assert(!audio_pcm_endpoint_poll() && audio_poll(&core)==AUDIO_OK);
    const audio_callbacks callbacks={.receive=forward,.user=&core};
    for(unsigned i=0;i<2;i++) {
        assert(endpoint.phase==START && !deadline_active && core.state==AUDIO_READY && !core.have_playout);
        assert(core.generation==i+1 && !core.pending && !scope_rows && !map_rows);
        hold_control=(unsigned)(i && (mode("early") || mode("release")));
        assert(!audio_pcm_endpoint_poll() && audio_poll(&core)==AUDIO_OK);
        if(i && mode("release")) {
            assert(core.pending && endpoint.pending && !tx_frames[1]);
            assert(audio_backend_complete(&core,core.generation,core.token,AUDIO_E_CANCELLED)==AUDIO_OK);
            hold_control=0;assert(audio_poll(&core)==AUDIO_OK && endpoint.phase==WAIT_RELEASE);
            break;
        }
        audio_stream_handle rx={.generation=i+1,.id=2};
        assert(audio_periodic_init(&assembler,rx,320,327,&callbacks)==AUDIO_OK);
        unsigned lead=40;
        if(i && mode("early")) {
            lead=0;incoming(i,0);assert(core.stats.rx_used==1 && endpoint.received==300);
            assert(audio_backend_complete(&core,core.generation,core.token,AUDIO_OK)==AUDIO_OK);
            hold_control=0;assert(audio_poll(&core)==AUDIO_OK && endpoint.received==301);
        }
        assert(endpoint.phase==STREAM && deadline_gen==i+1 && deadline_active && !endpoint.fault);
        assert(endpoint.tx.generation==i+1 && endpoint.parent_generation==1 && endpoint.session==1);
        align_source();
        for(unsigned k=0;k<lead+300;k++) {
            clock_us=endpoint.origin+k*10000u;
            if(partial(i) && k==lead+16u)held=1; /* one real public copy reaches fault retirement */
            assert(audio_poll(&core)==AUDIO_OK && !audio_pcm_endpoint_poll() && audio_poll(&core)==AUDIO_OK);
            if(k<lead || (!lead && !k))continue;
            unsigned index=k-lead;
            if(partial(i) && index==16) {
                assert(audio_periodic_stop(&assembler)==AUDIO_OK);
                assert(audio_backend_fault(&core,AUDIO_E_TIMEOUT)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
                assert(endpoint.fault==AUDIO_E_TIMEOUT && audio_pcm_endpoint_rearm(1)==AUDIO_E_BUSY);
                assert(core.stats.tx_used==1 && core.stats.credits==1 && endpoint.report_captured);
                unsigned retired=0;
                for(unsigned ktx=0;ktx<AUDIO_TX_SLOTS;++ktx)if(core.tx[ktx].state==2) {
                    assert(core.tx[ktx].generation==i+1);
                    assert(audio_backend_tx_done(&core,i+1,core.tx[ktx].ticket,AUDIO_E_CANCELLED)==AUDIO_OK);
                    ++retired;
                }
                assert(retired==1 && audio_pcm_endpoint_rearm(1)==AUDIO_E_BUSY);
                assert(audio_poll(&core)==AUDIO_OK && core.stats.credits==2);
                assert(audio_pcm_endpoint_rearm(1)==AUDIO_OK && audio_pcm_endpoint_resume(2)==AUDIO_E_BUSY);
                fault_source_parent_ready=AUDIO_E_BUSY;
                assert(audio_pcm_endpoint_fault_source_flush(1)==AUDIO_E_BUSY && !map_rows);
                fault_source_parent_ready=AUDIO_OK;
                assert(audio_pcm_endpoint_fault_source_flush(1)==AUDIO_OK);
                assert(audio_pcm_endpoint_fault_source_flush(1)==AUDIO_OK);
                assert(final_rows==1 && map_rows==i+1 && tx_rows==map_rows && rx_rows==map_rows && scope_rows==map_rows);
                return 0;
            }
            if(i && mode("gaps") && index==67)continue;
            incoming(i,index);
            if(i && mode("cancel") && index==299)continue;
            assert(audio_poll(&core)==AUDIO_OK && !scope_rows && !map_rows);
            if(!index) {
                uint64_t due=0;
                assert(audio_backend_next_playout(&core,rx.generation,&due)==AUDIO_OK && due==clock_us+60000);
            }
        }
        assert(audio_periodic_stop(&assembler)==AUDIO_OK);
        clock_us=endpoint.origin+(lead+300)*10000u;
        assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
        if(mode("expired")) {
            clock_us=core.stop_status.drain_deadline_us;
            assert(audio_poll(&core)==AUDIO_OK && endpoint.fault==AUDIO_E_TIMEOUT);
            assert(!completed_cycles && !tx_frames[1] && !map_rows);return 0;
        }
        assert(poll_stop_tail()==AUDIO_OK && !endpoint.fault && completed_cycles==i+1);
        assert(!deadline_active && !core.stats.rx_used && !core.stats.tx_used && core.stats.credits==2);
        assert(cycles[i].core.rx_accepted==(i && mode("gaps")?299u:300u));
        assert(cycles[i].core.rx_delivered==(i && (mode("gaps") || mode("cancel"))?299u:300u));
        assert(!map_rows && !scope_rows && tx_frames[i]==300);
        if(!i) {
            uint8_t stale[320]={0};audio_rx_info info={.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
            assert(audio_backend_receive(&core,rx,stale,&info)==AUDIO_E_STALE);
            clock_us+=1000;
        }
    }
    assert(endpoint.phase==WAIT_RELEASE && !endpoint.fault && !core.pending);
    assert(!audio_pcm_endpoint_poll() && !core.pending);
    assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(audio_pcm_endpoint_poll()==1 && !map_rows);
    transport_quiet=AUDIO_E_BUSY;
    assert(audio_pcm_endpoint_reports_flush()==AUDIO_E_BUSY && !map_rows);
    transport_quiet=AUDIO_OK;
    assert(audio_pcm_endpoint_reports_flush()==AUDIO_OK && audio_pcm_endpoint_reports_flush()==AUDIO_OK);
    assert(map_rows==(mode("release")?1u:2u) && tx_rows==map_rows && rx_rows==map_rows && scope_rows==map_rows);
    assert(!core.stats.rx_used && !core.stats.tx_used && core.stats.credits==2);
    return 0;
}
