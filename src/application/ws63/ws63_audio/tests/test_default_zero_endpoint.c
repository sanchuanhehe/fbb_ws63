/* Real public core, endpoint and generic zero storage; native quiet/clock are
 * modeled. One explicit parent/stream per process, matching this diagnostic. */
#define main endpoint_without_zero_main
#include "test_pcm_endpoint.c"
#undef main
int main(int argc,char **argv)
{
    assert(argc==2 && (!strcmp(argv[1],"1") || !strcmp(argv[1],"2")));
    unsigned node=!strcmp(argv[1],"2")?2u:1u;
    init(node);
    assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
    inject(0,40,0);
    clock_us=endpoint.origin+60000u;
    assert(audio_poll(&core)==AUDIO_OK && endpoint.consumed==1);
    clock_us+=10000u;
    assert(audio_poll(&core)==AUDIO_OK && endpoint.zero==1);
    assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(audio_pcm_endpoint_poll()==1 && endpoint.report_captured && !endpoint.report_emitted);
    transport_quiet=AUDIO_E_BUSY;
    assert(audio_pcm_endpoint_reports_flush()==AUDIO_E_BUSY && !default_zero_lines);
    transport_quiet=AUDIO_OK;irq=1;
    assert(audio_pcm_endpoint_reports_flush()==AUDIO_E_CONTEXT && !default_zero_lines);irq=0;
    assert(audio_pcm_endpoint_reports_flush()==AUDIO_OK && default_zero_lines==1 && endpoint.report_emitted);
    assert(audio_pcm_endpoint_reports_flush()==AUDIO_OK && default_zero_lines==1);
    audio_zero_record row;audio_zero_scope scope;
    assert(audio_zero_read(&core,0,&row,&scope)==AUDIO_OK && scope.seen==1 && scope.used==1 && !scope.invalid);
    assert(row.generation==endpoint.rx.generation && row.sequence==41 && row.callback && row.clock_valid);
    assert(row.planned_us==endpoint.origin+70000u && !row.evidence.push_seen && !row.evidence.native_valid);
    puts("Default zero endpoint callback/export identity: MODEL ONLY");return 0;
}
