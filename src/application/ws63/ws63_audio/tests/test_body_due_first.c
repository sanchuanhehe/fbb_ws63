/* Real FIFO/channel/assembler/core. The ingress pause is an explicit injected
 * task wait, not measured WS63 scheduling, PHY, clock or crypto performance. */
#define main retained_periodic_model
#include "test_body_periodic_channel.c"
#undef main
static uint64_t ingress_wait;
static unsigned callback_stop;
static unsigned lost;
audio_result __real_ws63_native_iob_poll_budget(unsigned maximum);
audio_result __wrap_ws63_native_iob_poll_budget(unsigned maximum)
{
    if(maximum) {
        now+=ingress_wait;
        ingress_wait=0;
    }
    return __real_ws63_native_iob_poll_budget(maximum);
}
static void receive_owned(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    app_rx(u,h,p,i);
    assert(ws63_service_channel_body_task_service(&channel,0)==AUDIO_E_CONTEXT);
    if(callback_stop)assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
}
static void transfer_owned(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    (void)u;audio_result r=audio_backend_receive(&core,h,p,i);
    if(i->status==AUDIO_RX_VALID)assert(r==AUDIO_OK);
    else {assert(i->status==AUDIO_RX_LOST && i->delivery.reason==AUDIO_DELIVERY_HOST_LATE && r==AUDIO_E_DATA);++lost;}
}
int main(int argc,char **argv)
{
    assert(argc==3);unsigned role=(unsigned)strtoul(argv[1],NULL,10),created=0;
    callback_stop=(unsigned)strtoul(argv[2],NULL,10);assert(callback_stop<=1);
    audio_iob_service_timing timing=open_model_channel(role,&created);capture();
    const audio_backend backend={.capabilities=AUDIO_BACKEND_REQUIRED|AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT,
        .tx_credits=2,.lock=lock,.unlock=unlock,.in_isr=interrupt,.now_us=clock_now,.request=request,.transmit=transmit};
    const audio_callbacks callbacks={.receive=receive_owned,.consume=app_sink,.sent=app_sent};
    assert(audio_core_init(&core,&backend,&callbacks)==AUDIO_OK);
    for(audio_operation op=AUDIO_DISCOVER;op<=AUDIO_ENABLE;op=(audio_operation)(op+1))operation(op);
    generation=1;sequence=5;current_group=5;now=group5_begin-timing.reference_us-1000u;
    operation(AUDIO_START);const audio_callbacks bridge={.receive=transfer_owned,.sent=media_sent};
    assert(ws63_service_channel_media_context(&channel,generation,&bridge,&core)==AUDIO_OK);
    uint8_t start[]={AUDIO_AS_START,1,2},answer[6];uint16_t n=sizeof(answer);
    assert(!audio_as_owner_method(&owner,owner.generation,17,0,start,sizeof(start),answer,&n) && !answer[3]);
    assert(ws63_service_channel_poll(&channel)==AUDIO_OK && ws63_service_channel_source_start(&channel,generation)==AUDIO_OK);
    uint32_t airtime=0;const audio_iob_direction phy={.frame=0,.bandwidth=0,.pilot=3,.pdu_max=327,.storage_bytes=327+AUDIO_WS63_MIC_BYTES};
    assert(audio_ws63_radio_airtime(NULL,&phy,&airtime)==AUDIO_OK);
    complete_us=group5_begin+(role_now?0u:channel.native.wire.first_max_time*125u)+airtime+500u;now=complete_us;
    memset(owned_body,0,3);owned_body[1]=10;for(unsigned i=0;i<320;i++)owned_body[i+3u]=value(i);
    model_rx_feed(owned_body,current_group,sequence,0);
    assert(ws63_service_channel_body_task_service(&channel,0)==AUDIO_OK && !received);
    uint64_t due=0;assert(ws63_service_channel_next_delivery(&channel,generation,&due)==AUDIO_OK);
    now=due+1750u;
    model_rx_feed(owned_body,current_group,sequence,0); /* Real FIFO duplicate competes with held delivery. */
    ingress_wait=500u; /*250us of the unchanged2ms cutoff remains. */
    assert(ws63_service_channel_body_task_service(&channel,0)==AUDIO_OK);
#ifdef WS63_AUDIO_PCM_BODY_DUE_FIRST
    assert(received==1 && !lost && channel.rx.timing.late==0 && channel.body_task_service.held_due==1 &&
        channel.body_task_service.held_completed==1);
    if(callback_stop)assert(core.state==AUDIO_STOPPING && channel.local_receive_closed && ingress_wait==500u);
    else assert(!ingress_wait);
#else
    assert(!received && lost==1 && channel.rx.timing.late==1 && !ingress_wait);
#endif
    ingress_wait=0;
    if(core.state!=AUDIO_STOPPING)operation(AUDIO_STOP);
    else assert(audio_poll(&core)==AUDIO_OK);
    for(unsigned i=0;i<4;i++) {audio_result r=ws63_service_channel_poll(&channel);assert(r==AUDIO_OK || r==AUDIO_E_BUSY);if(r==AUDIO_OK)break;}
    play_us=complete_us+60000u;now=play_us;assert(audio_poll(&core)==AUDIO_OK);
    assert(audio_backend_complete(&core,stop_gen,stop_token,AUDIO_OK)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(core.state==AUDIO_READY && consumed==received && core.stats.credits==2);
    method(&owner,AUDIO_AS_RELEASE,0);assert(ws63_service_channel_poll(&channel)==AUDIO_E_BUSY);
    retired=1;assert(ws63_service_channel_poll(&channel)==AUDIO_OK);operation(AUDIO_RELEASE);
    ws63_native_rx_custody q;assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK);
    assert(!q.used && !q.borrowed && !q.active_bindings && q.offered==q.freed && q.copied==q.copy_retired);
    assert(!core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2 && !channel.body_task_service.running);
    printf("BODY_DUE_FIRST competition role=%u formal=%u consumed=%u ingress_wait=fixture clock/Controller/TX/security/retire=fixtures IRQ_app=0\n",role,received,consumed);
    return 0;
}
