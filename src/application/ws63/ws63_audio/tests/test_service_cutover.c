#define WS63_COLLECT_CUTOVER_TEST 1
#define main retained_controller_provider_models
#include "test_controller_clock_provider.c"
#undef main
int main(void)
{
    assert(retained_controller_provider_models()==0);
    audio_iob_wire old={.instant=1000,.group_interval=80,.first_period_us=10000,.second_period_us=10000,
        .first_sdu=1440,.second_sdu=1440,.first_pdu=1447,.second_pdu=1447,.first_new_packets=1,
        .second_new_packets=1,.first_flush=1,.second_flush=1,.anchor_delay_us=8000,.reference_delay_us=6000};
    audio_iob_wire newer=old;newer.instant=1416;
    audio_iob_collect_cutover timeline={&old,&newer,0,6,0};
    static ws63_service_timing s;static uint8_t pcm[1440];
#ifndef WS63_AUDIO_IOB_MEDIA_UPDATE
    assert(ws63_service_timing_submit_cutover(&s,2,3,7,&timeline,1,19,90,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_UNSUPPORTED);
#else
    for(unsigned first=0;first<2;first++) {
        memset(&s,0,sizeof(s));now=999000;cutover_native_group=5;timeline.new_tx_ready=0;
        unsigned count=publications;
        assert(ws63_service_timing_submit_cutover(&s,2,3,7,&timeline,first,19,90,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_OK &&
            publications==count+1u && installed.counter==5 && installed.through_us==999869 && !s.cutover);
        now=1000001;cutover_native_group=6;count=publications;
        assert(ws63_service_timing_submit_cutover(&s,2,3,7,&timeline,first,19,91,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_BUSY &&
            publications==count && !s.cutover && s.rejection[0].stage==WS63_REJECT_SELECT);
        timeline.new_tx_ready=1;
        assert(ws63_service_timing_submit_cutover(&s,2,3,7,&timeline,first,19,92,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_OK &&
            publications==count+1u && installed.counter==6 && installed.after_us==1000000 && !s.cutover);
        publish_result=AUDIO_E_NO_CREDIT;
        assert(ws63_service_timing_submit_cutover(&s,2,3,7,&timeline,first,19,93,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_NO_CREDIT && !s.cutover);
        publish_result=AUDIO_OK;s.busy=1;unsigned calls=queries;
        assert(ws63_service_timing_submit_cutover(&s,2,3,7,&timeline,first,19,94,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_CONTEXT &&
            !s.cutover && queries==calls);s.busy=0;
        group_result=AUDIO_E_STALE;
        assert(ws63_service_timing_submit_cutover(&s,2,3,7,&timeline,first,19,95,pcm,sizeof(pcm),now-100,now+100000)==AUDIO_E_STALE && !s.cutover);
        group_result=AUDIO_OK;
    }
#endif
    puts("Actual timing submit cutover MODEL PASS; accepted borrowed axes, no load before arm, unchanged publication errors, no native update capability claim");return 0;
}
