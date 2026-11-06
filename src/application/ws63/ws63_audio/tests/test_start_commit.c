/* Real core/platform/coordinator; service observations/results are modeled.
 * No RF, timing guarantee or complete protocol/hardware acceptance. */
#define main retained_session_model
#include "test_session_backend.c"
#undef main
int main(int argc,char **argv)
{
    assert(argc==3);int role=argv[1][0]-'0';const char *mode=argv[2];assert(role==0 || role==1);
    audio_callbacks cb={.event=event,.receive=rx,.sent=tx,.consume=sink};
    assert(audio_ws63_init_policy(&cb,AUDIO_SECURITY_PLAINTEXT_EXPERIMENT,&context)==AUDIO_OK);
    observation.role=(uint8_t)role;assert(audio_ws63_host_attach((uint8_t)role,1)==AUDIO_OK);
    establish(role);request(AUDIO_START);poll();assert(remote_op==AUDIO_AS_START);
    ws63_start_observation a,unchanged;memset(&a,0xa5,sizeof(a));unchanged=a;
    tid=16;assert(audio_ws63_host_start_observe(context->generation,&a)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(audio_ws63_host_start_observe(context->generation,&a)==AUDIO_E_CONTEXT);irq=0;
    assert(!memcmp(&a,&unchanged,sizeof(a)));
    assert(audio_ws63_host_start_observe(context->generation+1,&a)==AUDIO_E_STALE);
    assert(!memcmp(&a,&unchanged,sizeof(a)));
    assert(audio_ws63_host_start_observe(context->generation,&a)==AUDIO_OK);
    assert(a.parent==observation.generation && a.generation==context->generation && a.token==context->token &&
        a.valid && !a.complete && a.attempts==1 && !a.rejections);
    uint64_t request_stamp=a.request_us;unsigned before=events,before_start=start_complete_events,before_sync=sync_events;
    if(!strcmp(mode,"clock")) {
        bad_tcxo_once=1;assert(audio_ws63_host_poll()==AUDIO_E_BUSY);
    } else if(!strcmp(mode,"reject")) {
        reply_ready=1;reply_result=AUDIO_E_STATE;poll();assert(!aborts && audio_get_state(context)==AUDIO_READY);
        poll();assert(remote_op==AUDIO_AS_START);
    }
    if(!strcmp(mode,"parent"))start_reply_mutation=1;
    else if(!strcmp(mode,"stream"))start_reply_mutation=2;
    else if(!strcmp(mode,"fault"))start_reply_mutation=3;
    else if(!strcmp(mode,"stop"))start_reply_mutation=4;
    else if(!strcmp(mode,"not-ready"))start_reply_mutation=5;
    uint8_t pcm[TEST_PCM_BYTES];memset(pcm,0x63,sizeof(pcm));
    audio_rx_info info={.sequence=17,.length=TEST_PCM_BYTES,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    media.receive(media.user,(audio_stream_handle){context->generation,2},pcm,&info);
    assert(!received && events==before);
    observation.streaming=strcmp(mode,"sink-wait")?2:0;
    reply_ready=1;reply_result=AUDIO_OK;now+=7000;
    audio_result r=audio_ws63_host_poll();
    if(start_reply_mutation<=3 && start_reply_mutation) {
        assert(r==(start_reply_mutation==3?AUDIO_E_DATA:AUDIO_E_STALE));
        assert(audio_get_state(context)==AUDIO_FAULTED && !received && aborts);return 0;
    }
    if(start_reply_mutation || !strcmp(mode,"sink-wait")) {
        assert(r==AUDIO_E_BUSY && audio_get_state(context)==AUDIO_READY && !received && events==before);
        assert(audio_ws63_host_start_observe(context->generation,&a)==AUDIO_OK && !a.complete);
        if(start_reply_mutation)return 0; /* never fake pending STOP completion */
        now+=23000;observation.streaming=3;r=audio_ws63_host_poll();
    }
    assert(r==AUDIO_OK && audio_get_state(context)==AUDIO_STREAMING && received==1 && !aborts);
    assert(start_complete_events==before_start+1 && sync_events==before_sync+1 && events==before+2);
    assert(audio_ws63_host_start_observe(context->generation,&a)==AUDIO_OK);
    assert(a.request_us==request_stamp && a.complete && !a.saturated && a.completed_us==now &&
        a.source_us && a.sink_us && a.response_us && a.polls[0] && a.polls[1]);
    if(!strcmp(mode,"clock"))assert(!a.valid && a.clock_errors==1);
    else assert(a.valid && !a.clock_errors && a.gap_us[1]>=7000);
    if(!strcmp(mode,"reject"))assert(a.attempts==2 && a.rejections==1 && a.reject_last_us);
    if(!strcmp(mode,"sink-wait"))assert(a.polls[2]==1 && a.gap_us[2]==23000);
    else assert(!a.polls[2] && a.response_us==a.completed_us); /* no extra Host turn */
    puts("Same-turn verified START completion model; not RF/timing acceptance");return 0;
}
