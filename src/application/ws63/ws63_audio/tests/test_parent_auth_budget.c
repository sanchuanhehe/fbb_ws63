#define main retained_auth_models
#include "test_parent_auth.c"
#undef main
static uint64_t budget_clock=1000;
static unsigned clock_locks[8];
static unsigned clock_reads,bad_clock,back_clock,nest_clock,nested_once,programmed,zero_resolution;
static const uint64_t positions[8]={0,5,100,200,1800,1810,1820,1900};
uint64_t uapi_tcxo_get_us(void)
{
    unsigned n=clock_reads++;assert(n<8 || !programmed);
    if(programmed)clock_locks[n]=locks;
    if(programmed && n==2 && nest_clock && !nested_once) {
        nested_once=1;ws63_auth_budget out,saved;memset(&out,0xa5,sizeof(out));saved=out;
        assert(ws63_parent_auth_budget_read(&a,&out)==AUDIO_E_BUSY && !memcmp(&out,&saved,sizeof(out)));
        assert(ws63_parent_auth_budget_phase(&a,7)==AUDIO_E_BUSY);
        assert(ws63_parent_auth_poll(&a,201)==AUDIO_OK); /* original reentrant behavior, same supplied time */
    }
    if(programmed && bad_clock && n==4)return 0;
    if(programmed && back_clock && n==4)return budget_clock+50;
    if(programmed && zero_resolution)return budget_clock;
    return programmed?budget_clock+positions[n]:++budget_clock;
}
int main(int argc,char **argv)
{
    assert(argc==2);reset();begin();complete();
    ws63_auth_budget before,after,saved;
    assert(ws63_parent_auth_budget_read(&a,&before)==AUDIO_OK && before.attempts==1 && before.valid==1 && !before.media_valid);
    if(!strcmp(argv[1],"context")) {
        after=before;saved=after;tid=11;
        assert(ws63_parent_auth_budget_read(&a,&after)==AUDIO_E_CONTEXT && !memcmp(&after,&saved,sizeof(after)));
        assert(ws63_parent_auth_budget_phase(&a,8)==AUDIO_E_CONTEXT);
        assert(ws63_parent_auth_poll(&a,201)==AUDIO_E_CONTEXT);tid=10;irq=1;
        assert(ws63_parent_auth_budget_read(&a,&after)==AUDIO_E_CONTEXT && !memcmp(&after,&saved,sizeof(after)));
        assert(ws63_parent_auth_poll(&a,201)==AUDIO_E_CONTEXT);irq=0;
        assert(ws63_parent_auth_budget_phase(&a,100)==AUDIO_E_ARGUMENT);
        assert(ws63_parent_auth_budget_read(&a,NULL)==AUDIO_E_ARGUMENT && a.budget.attempts==before.attempts);return 0;
    }
    assert(ws63_parent_auth_budget_phase(&a,8)==AUDIO_OK);
    programmed=1;budget_clock=10000;clock_reads=0;
    audio_result expected=AUDIO_OK;
    if(!strcmp(argv[1],"busy")){commands=AUDIO_E_BUSY;expected=AUDIO_E_BUSY;}
    if(!strcmp(argv[1],"security")){encrypted=0;expected=AUDIO_E_SECURITY;}
    if(!strcmp(argv[1],"clock"))bad_clock=1;
    if(!strcmp(argv[1],"rollback"))back_clock=1;
    if(!strcmp(argv[1],"reentrant"))nest_clock=1;
    if(!strcmp(argv[1],"zero-resolution"))zero_resolution=1;
    if(!strcmp(argv[1],"saturate")) {
        a.budget.attempts=UINT32_MAX;
        assert(ws63_parent_auth_poll(&a,201)==AUDIO_OK && a.state==WS63_AUTH_CONFIRMED && !clock_reads);
        assert(ws63_parent_auth_budget_read(&a,&after)==AUDIO_OK && after.saturated && after.attempts==UINT32_MAX && !after.active);return 0;
    }
    assert(ws63_parent_auth_poll(&a,201)==expected && !locks);
    assert(ws63_parent_auth_budget_read(&a,&after)==AUDIO_OK && !after.active);
    assert(clock_locks[0]==0 && clock_locks[clock_reads-1]==0);
    for(unsigned i=1;i+1<clock_reads;i++)assert(clock_locks[i]>0);
    assert(after.attempts==after.valid+after.invalid+after.reentered && after.last.result==expected && after.last.phase==8);
    assert(after.last.before==WS63_AUTH_CONFIRMED && after.confirmed==1 && after.waiting==1);
    if(bad_clock || back_clock || nest_clock) {
        assert(after.invalid==1 && after.valid==1 && after.last.invalid && !after.media_valid && !after.maximum.call && a.state==WS63_AUTH_CONFIRMED);
        assert(after.reentered==nest_clock);return 0;
    }
    assert(!after.last.invalid && after.media_valid==1 && after.valid==2 && after.maximum.call==2 && after.bins[zero_resolution?0:4]==1 && after.outer_serial==2);
    assert(after.inner_max_us==after.maximum.t[6]-after.maximum.t[1] && after.outer_max_us==after.maximum.t[7]-after.maximum.t[0]);
    if(expected==AUDIO_OK)assert(clock_reads==8 && after.last.mask==255 && after.inner_max_us==(zero_resolution?0u:1815u) && after.outer_max_us==(zero_resolution?0u:1900u));
    if(expected==AUDIO_E_BUSY)assert(clock_reads==6 && after.last.mask==207 && a.state==WS63_AUTH_CONFIRMED);
    if(expected==AUDIO_E_SECURITY)assert(clock_reads==7 && after.last.mask==223 && a.state==WS63_AUTH_FAILED);
    puts("Modeled AUTH IRQ envelopes, observer clock/cost synthetic; no RF or measured WCET");return 0;
}
