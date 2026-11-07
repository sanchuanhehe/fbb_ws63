#define main retained_session_models
#include "test_session_backend.c"
#undef main
#include "ws63_native_deadline.h"
static ws63_deadline_fire firing;
static unsigned fire_reads;
audio_result ws63_native_deadline_fire_read(ws63_deadline_fire *out)
{assert(!irq && !depth && tid==15);++fire_reads;*out=firing;return AUDIO_OK;}
int main(int argc,char **argv)
{
    assert(argc==3);unsigned role=(unsigned)(argv[1][0]-'0');assert(role<=1);const char *mode=argv[2];
    audio_callbacks cb={.event=event,.receive=rx,.sent=tx,.consume=sink};
    assert(audio_ws63_init_policy(&cb,AUDIO_SECURITY_PLAINTEXT_EXPERIMENT,&context)==AUDIO_OK);
    observation.role=(uint8_t)role;assert(audio_ws63_host_attach((uint8_t)role,1)==AUDIO_OK);establish((int)role);
    request(AUDIO_START);poll();observation.streaming=2;
    uint64_t original_deadline=context->operation_deadline;
    audio_start_snapshot x,untouched;memset(&x,0xa5,sizeof(x));untouched=x;
    assert(audio_backend_start_snapshot(context,context->generation+1,context->token,&x)==AUDIO_E_STALE);
    assert(!memcmp(&x,&untouched,sizeof(x)));
    irq=1;assert(audio_backend_start_snapshot(context,context->generation,context->token,&x)==AUDIO_E_CONTEXT);irq=0;
    assert(!memcmp(&x,&untouched,sizeof(x)));
    assert(audio_backend_start_snapshot(context,context->generation,context->token+1,&x)==AUDIO_E_STALE);
    reply_ready=1;reply_result=AUDIO_OK;now+=7000;
    assert(audio_ws63_host_poll()==AUDIO_E_BUSY && audio_get_state(context)==AUDIO_READY && !received && !start_complete_events);
    ws63_start_observation a;
    assert(audio_ws63_host_start_observe(context->generation,&a)==AUDIO_OK && !a.complete && a.hold.ready_us==now &&
        a.hold.until_us==now+25000 && a.hold.deadline_us==original_deadline && a.hold.effective_us==25000 && a.hold.polls==1);
    uint64_t until=a.hold.until_us;
    uint8_t pcm[TEST_PCM_BYTES];memset(pcm,0x63,sizeof(pcm));
    for(unsigned i=0;i<3;i++) {
        audio_rx_info info={.sequence=(uint16_t)(65535u+i),.length=TEST_PCM_BYTES,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
        media.receive(media.user,(audio_stream_handle){context->generation,2},pcm,&info);
    }
    assert(context->stats.rx_accepted==3 && !received && !context->stats.rx_delivered && context->stats.rx_used==3);
    if(!strcmp(mode,"parent")){++observation.generation;assert(audio_ws63_host_poll()==AUDIO_E_STALE && !received);return 0;}
    if(!strcmp(mode,"timeout")) {
        now=original_deadline;assert(audio_ws63_host_poll()==AUDIO_E_TIMEOUT && audio_get_state(context)==AUDIO_FAULTED && !received && !start_complete_events && !fire_reads);return 0;
    }
    if(!strcmp(mode,"cancel")) {
        assert(audio_backend_fault(context,AUDIO_E_CANCELLED)==AUDIO_OK);
        assert(audio_ws63_host_poll()<0 && audio_get_state(context)==AUDIO_FAULTED && !received && !fire_reads);return 0;
    }
    if(!strcmp(mode,"clock")){bad_tcxo_once=1;assert(audio_ws63_host_poll()==AUDIO_E_DATA && !received && !fire_reads);return 0;}
    if(!strcmp(mode,"not-ready")) {
        observation.ready=0;now=until-1000;assert(audio_ws63_host_poll()==AUDIO_E_BUSY && !received);
        assert(audio_ws63_host_start_observe(context->generation,&a)==AUDIO_OK && a.hold.until_us==until);observation.ready=1;
    }
    now=until-1;assert(audio_ws63_host_poll()==AUDIO_E_BUSY && context->operation_deadline==original_deadline && !received && !fire_reads);
    firing=(ws63_deadline_fire){.generation=context->generation,.fire_generation=context->generation,.fire_token=77,
        .fire_due_us=until-10000,.fire_us=until-9900};
    now=until;assert(audio_ws63_host_poll()==AUDIO_OK && audio_get_state(context)==AUDIO_STREAMING && received==3 && fire_reads==1 && start_complete_events==1);
    assert(audio_ws63_host_start_observe(context->generation,&a)==AUDIO_OK && a.complete && a.completed_us==until && a.hold.until_us==until);
    assert(a.hold.accepted_before==0 && a.hold.accepted_after==3 && a.hold.delivered_before==0 && a.hold.delivered_after==0 &&
        a.hold.have_pending && a.hold.first_pending_sequence==65535 && a.hold.timer_result==AUDIO_OK && a.hold.fire_token==77);
    untouched=x;assert(audio_backend_start_snapshot(context,context->generation,context->token,&x)==AUDIO_E_STATE && !memcmp(&x,&untouched,sizeof(x)));
    if(!strcmp(mode,"repeat")) {
        uint32_t old=context->generation;
        request(AUDIO_STOP);finish_stop();assert(context->generation==old+1 && !context->stats.rx_used);
        request(AUDIO_START);poll();observation.streaming=2;reply_ready=1;reply_result=AUDIO_OK;now+=7000;
        assert(audio_ws63_host_poll()==AUDIO_E_BUSY && received==3);
        assert(audio_ws63_host_start_observe(context->generation,&a)==AUDIO_OK && a.hold.accepted_before==3 && a.hold.delivered_before==3);
        until=a.hold.until_us;
        audio_rx_info info={.sequence=17,.length=TEST_PCM_BYTES,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
        media.receive(media.user,(audio_stream_handle){context->generation,2},pcm,&info);
        assert(received==3);firing=(ws63_deadline_fire){.generation=context->generation,.fire_generation=context->generation,
            .fire_token=78,.fire_due_us=until-10000,.fire_us=until-9900};
        now=until;assert(audio_ws63_host_poll()==AUDIO_OK && received==4 && fire_reads==2);
        assert(audio_ws63_host_start_observe(context->generation,&a)==AUDIO_OK && a.hold.accepted_before==3 &&
            a.hold.accepted_after==4 && a.hold.delivered_before==3 && a.hold.delivered_after==3 && a.hold.first_pending_sequence==17);
    }
    puts("Real pending-START hold/core ownership model; timer and service boundaries modeled");return 0;
}
