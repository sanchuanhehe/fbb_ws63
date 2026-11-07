#define WS63_AUDIO_PCM_RESTART 1
#define main retained_endpoint_models
#include "test_pcm_endpoint.c"
#undef main
static uint64_t held_due;
static int held_rx,blocked;
static unsigned channel_calls,core_calls;
static audio_result query_result=AUDIO_OK;
static audio_result channel_result=AUDIO_OK;
audio_result ws63_native_deadline_ensure(uint32_t gen)
{if(deadline_active)return gen==deadline_gen?AUDIO_OK:AUDIO_E_STALE;return ws63_native_deadline_begin(gen);}
audio_result audio_ws63_host_pending_start_receive(uint32_t *gen,uint64_t *due)
{
    if(query_result!=AUDIO_OK)return query_result;
    if(core.state!=AUDIO_READY || !core.pending || core.operation!=AUDIO_START || !held_rx)return AUDIO_E_BUSY;
    *gen=core.generation;*due=held_due;return AUDIO_OK;
}
audio_result audio_ws63_host_next_receive(uint32_t gen,uint64_t *due)
{(void)due;assert(gen==core.generation);return AUDIO_E_BUSY;}
audio_result audio_service_session_channel_poll_due(uint32_t gen)
{
    assert(endpoint.busy && !irq && gen==core.generation);++channel_calls;
    if(channel_result!=AUDIO_OK)return channel_result;
    if(blocked){clock_us+=125;return AUDIO_E_BUSY;}
    uint8_t pcm[AUDIO_MAX_SDU];uint16_t n=core.format.sdu_bytes;
    assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(3-endpoint.node)+(core.generation-endpoint.tx.generation)*4u,pcm,n)==AUDIO_OK);
    audio_rx_info info={.sequence=65535,.length=n,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    assert(audio_backend_receive(&core,(audio_stream_handle){gen,2},pcm,&info)==AUDIO_OK);
    held_rx=0;return AUDIO_OK;
}
audio_result audio_ws63_host_poll(void)
{
    assert(endpoint.busy && !irq);++core_calls;
    audio_result r=audio_poll(&core);
    /* Actual platform returns backend BUSY even when the core poll was OK. */
    return r==AUDIO_OK && core.pending?AUDIO_E_BUSY:r;
}
int main(int argc,char **argv)
{
    assert(argc==3);unsigned node=(unsigned)(argv[1][0]-'0');assert(node==1 || node==2);init(node);
    uint32_t old=endpoint.tx.generation;
    assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(completed_cycles==1 && core.state==AUDIO_READY && core.generation==old+1 && !deadline_active);
    hold_control=1;assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
    assert(endpoint.phase==START && endpoint.pending && core.pending && endpoint.tx.generation==old);
    held_rx=1;held_due=clock_us+1000;
    if(!strcmp(argv[2],"stale")) {
        cycles[1].pending_rx.generation=old;
        assert(audio_pcm_endpoint_poll()==AUDIO_E_STALE && !deadline_active && !endpoint.received);return 0;
    }
    assert(audio_pcm_endpoint_poll()==0 && deadline_active && deadline_gen==core.generation && deadline_due==held_due);
    assert(cycles[1].pending_rx.arm_requests==1 && !endpoint.received);
    if(!strcmp(argv[2],"tail-empty")) {
        held_rx=0;
        assert(audio_pcm_endpoint_service_after_source()==AUDIO_OK && !deadline_active && !endpoint.received &&
            !core_calls && !channel_calls && !endpoint.submitted);return 0;
    }
    if(!strcmp(argv[2],"tail-stale")) {
        query_result=AUDIO_E_STALE;
        assert(audio_pcm_endpoint_service_after_source()==AUDIO_E_STALE && endpoint.fault==AUDIO_E_STALE &&
            deadline_active && !endpoint.received && !core_calls && !endpoint.submitted);return 0;
    }
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_OK && deadline_active &&
        deadline_gen==core.generation && deadline_due==held_due && cycles[1].pending_rx.arm_requests==2 &&
        !endpoint.received && !core_calls && !channel_calls && !endpoint.submitted);
    clock_us=held_due;
    if(!strcmp(argv[2],"error")) {
        channel_result=AUDIO_E_SECURITY;
        assert(audio_pcm_endpoint_service_due()==AUDIO_E_SECURITY && channel_calls==1 && !core_calls &&
            !endpoint.received && !core.stats.rx_used && endpoint.due.errors==1 && endpoint.fault==AUDIO_E_SECURITY);
        return 0;
    }
    if(!strcmp(argv[2],"guard")) {
        blocked=1;assert(audio_pcm_endpoint_service_due()==AUDIO_OK && channel_calls==1 && !core_calls && !endpoint.received);
        assert(cycles[1].pending_rx.guard_busy==1 && endpoint.due.maximum_us==125);blocked=0;
    }
    assert(audio_pcm_endpoint_service_due()==AUDIO_OK && !core_calls && !endpoint.received && core.stats.rx_used==1 && core.pending && !endpoint.due.errors);
    assert(audio_pcm_endpoint_service_after_source()==AUDIO_OK && !deadline_active && !endpoint.received && !core_calls);
    assert(audio_pcm_endpoint_poll()==0 && !deadline_active); /* no held native RX, no old repeated due */
    assert(audio_backend_complete(&core,core.generation,core.token,AUDIO_OK)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && core.state==AUDIO_STREAMING && endpoint.received==1 && !endpoint.fault);
    assert(endpoint.tx.generation==old+1 && deadline_active && deadline_gen==old+1);
    assert(!endpoint.submitted && !stream_prints); /* RX wake never generated PCM */
    puts("Actual endpoint/core pending RX wake model: new generation, no early app callback");return 0;
}
