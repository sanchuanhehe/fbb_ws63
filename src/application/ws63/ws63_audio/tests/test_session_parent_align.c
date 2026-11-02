/* Actual service owner and parent-update manager; native/SDK boundary is modeled. */
#define main retained_parent_models
#include "test_session_channel.c"
#undef main
static audio_pcm_format configured_period(uint32_t period)
{
    audio_pcm_format f=audio_pcm_16k(period);
    for(unsigned i=0;i<2;i++)owner.ap[i]=(audio_as_configuration){.present=AUDIO_AS_CONFIGURED,.format=f,
        .qos={.maximum_sdu=f.sdu_bytes,.interval_us=period,.transport_ms=20,.buffer_ms=60,.set_id=1,.group_id=1}};
    assert(audio_ws63_pcm_pair(owner.ap)==AUDIO_OK);return f;
}
int main(void)
{
    ssap_quiet=llcp_quiet=AUDIO_OK;
    for(unsigned role=0;role<2;role++) {
        uint32_t gen=100+role;parent_queue=AUDIO_OK;parent_bind_fixture(gen,(uint8_t)role);
        assert(audio_service_session_parent_prepare(7,10000)==AUDIO_OK);
        audio_pcm_format f=configured_period(10000);unsigned before=parent_submissions;
        assert(audio_service_session_parent_align(gen,1,NULL)==AUDIO_E_ARGUMENT);
        audio_pcm_format unsupported=f;unsupported.interval_us=5000;unsupported.sdu_bytes=160;
        assert(audio_service_session_parent_align(gen,1,&unsupported)==AUDIO_E_UNSUPPORTED);
        assert(audio_service_session_parent_align(gen,1,&f)==AUDIO_OK && parent_submissions==before);
        assert(audio_service_session_parent_align(gen-1,1,&f)==AUDIO_E_STALE);
        assert(audio_service_session_parent_align(gen,0,&f)==AUDIO_E_ARGUMENT);
        f=audio_pcm_16k(20000);
        assert(audio_service_session_parent_align(gen,2,&f)==AUDIO_E_STATE); /* not accepted APs */
        f=configured_period(20000);channel.ready=1;
        assert(audio_service_session_parent_align(gen,2,&f)==AUDIO_E_BUSY && parent_session.request_epoch==0);
        channel.ready=0;parent_expected_interval=160;
        assert(audio_service_session_parent_align(gen,2,&f)==AUDIO_E_BUSY);
        uint64_t due=parent_session.deadline_us;
        assert(parent_submissions==before+(role?0u:1u));
        owner.ap[1].qos.maximum_sdu=639;
        assert(audio_service_session_parent_align(gen,2,&f)==AUDIO_E_STATE);
        assert(parent_session.deadline_us==due && parent_session.request_epoch==2);
        owner.ap[1].qos.maximum_sdu=640;
        assert(audio_service_session_parent_align(gen,1,&f)==AUDIO_E_STALE);
        now+=100;assert(audio_service_session_parent_align(gen,2,&f)==AUDIO_E_BUSY && parent_session.deadline_us==due);
        parent_native_applied(160);assert(audio_service_session_parent_align(gen,2,&f)==AUDIO_OK);
        f=configured_period(10000);parent_expected_interval=80;
        assert(audio_service_session_parent_align(gen,3,&f)==AUDIO_E_BUSY);
        parent_native_applied(80);assert(audio_service_session_parent_align(gen,3,&f)==AUDIO_OK);
        assert(parent_session.interval==80 && !channel.parent_update_pending);
        assert(parent_submissions==before+(role?0u:2u));
        memset(owner.ap,0,sizeof(owner.ap));audio_service_session_close();
        assert(audio_service_session_parent_retire(gen)==AUDIO_OK);
    }
    for(unsigned role=0;role<2;role++) {
        uint32_t gen=104+role;parent_bind_fixture(gen,(uint8_t)role);
        assert(audio_service_session_parent_prepare(7,10000)==AUDIO_OK);
        audio_pcm_format f=configured_period(20000);parent_expected_interval=160;
        assert(audio_service_session_parent_align(gen,1,&f)==AUDIO_E_BUSY);
        audio_service_session_parent_cancel();parent_native_applied(160);
        assert(audio_service_session_parent_align(gen,1,&f)==AUDIO_E_CANCELLED);
        assert(!parent_session.ready && channel.parent_update_pending);
        memset(owner.ap,0,sizeof(owner.ap));audio_service_session_close();
        parent_queue=AUDIO_E_BUSY;
        assert(audio_service_session_parent_retire(gen)==AUDIO_E_BUSY);
        assert(!parent_session.retired); /* cannot free native references on cancellation */
        parent_queue=AUDIO_OK;assert(audio_service_session_parent_retire(gen)==AUDIO_OK);
    }
    puts("Accepted AP pair -> real parent-manager10/20/10 activation, G/T and fences: HOST MODEL ONLY");return 0;
}
