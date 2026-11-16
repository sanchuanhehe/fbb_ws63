#define main unused_rebind_models
#include "test_secure_media_rebind.c"
#undef main
static ws63_native_tx_checkpoint model_checkpoint;
static unsigned checkpoint_calls,checkpoint_mutation;
static audio_result checkpoint_result;
audio_result ws63_native_tx_checkpoint_get(uint16_t h,uint32_t g,ws63_native_tx_checkpoint *out)
{
    assert(h==3 && g==7 && !irq && tid==15);++checkpoint_calls;
    if(checkpoint_mutation==1)secure_result=AUDIO_E_SECURITY;
    if(checkpoint_mutation==2)--now;
    if(checkpoint_result==AUDIO_OK)*out=model_checkpoint;
    return checkpoint_result;
}
static void checkpoint_case(unsigned mode,uint8_t role)
{
    static ws63_service_channel s,before;audio_as_owner owner,prior;
    setup(&s,&owner,role,7);s.stream_generation=11;s.media_enabled=s.ready=s.tx_open=1;
    s.native=(ws63_native_channel){.generation=7,.epoch=4,.handle=3,.crypto_epoch=8,.owned=1,.state=WS63_CHANNEL_LINK_READY};
    int stopped=mode!=0;s.rx_epoch=3;owner.associated=3;
    if(!stopped){s.receiving=s.transmitting=s.rx.initialized=s.rx_epoch_active=1;owner.streaming=3;}
    checkpoint_calls=checkpoint_mutation=0;checkpoint_result=AUDIO_OK;
    model_checkpoint=(ws63_native_tx_checkpoint){.generation=7,.handle=3,.submitted=100,.programmed=100,
        .collected=100,.descriptor_base=200,.wire_base=199,.have_counter=1,.counter_used=1,
        .index={0,1},.offset={516,844},.free=2,.paused=(uint8_t)stopped};
    audio_result expected=AUDIO_OK;uint32_t gen=11;
    if(mode==2){gen=10;expected=AUDIO_E_STALE;}
    if(mode==3){s.busy=1;expected=AUDIO_E_CONTEXT;}
    if(mode==4){s.native.native_retired=1;expected=AUDIO_E_STATE;}
    if(mode==5){owner.streaming=1;expected=AUDIO_E_BUSY;}
    if(mode==6){model_checkpoint.free=1;model_checkpoint.queued=1;expected=AUDIO_E_BUSY;}
    if(mode==7){model_checkpoint.free=1;model_checkpoint.done=1;expected=AUDIO_E_BUSY;}
    if(mode==8){--model_checkpoint.collected;expected=AUDIO_E_BUSY;}
    if(mode==9){secure_result=AUDIO_E_SECURITY;expected=AUDIO_E_SECURITY;}
    if(mode==10){checkpoint_result=AUDIO_E_DATA;expected=AUDIO_E_DATA;}
    if(mode==11){checkpoint_mutation=1;expected=AUDIO_E_SECURITY;}
    if(mode==12){now=0;expected=AUDIO_E_DATA;}
    if(mode==13){checkpoint_mutation=2;expected=AUDIO_E_DATA;}
    if(mode==14 || mode==15)expected=AUDIO_E_ARGUMENT;
    if(mode==16){irq=1;expected=AUDIO_E_CONTEXT;}
    if(mode==17){tid=99;expected=AUDIO_E_CONTEXT;}
    if(mode==18){s.native.crypto_epoch=0;expected=AUDIO_E_STATE;}
    if(mode==19){model_checkpoint.paused=0;expected=AUDIO_E_BUSY;}
    ws63_retained_stream_observation value,canary;memset(&canary,0xa5,sizeof(canary));value=canary;
    ws63_retained_stream_observation *out=mode==14?(void *)&s:mode==15?(void *)&owner:&value;
    before=s;prior=owner;
    assert(ws63_service_channel_retained(&s,gen,stopped,out)==expected);
    assert(!memcmp(&s,&before,sizeof(s)) && !memcmp(&owner,&prior,sizeof(owner)) && !closes && !tx_closes);
    if(expected==AUDIO_OK) {
        assert(value.parent==7 && value.generation==11 && value.native_epoch==4 && value.crypto_epoch==8 &&
            value.rx_epoch==3 && value.role==role && value.associated==3 && value.stopped==stopped &&
            value.before_us==value.after_us && !memcmp(&value.tx,&model_checkpoint,sizeof(model_checkpoint)) &&
            checkpoint_calls==1 && model_child_secure_checks==2);
    } else assert(!memcmp(&value,&canary,sizeof(value)));
    irq=0;tid=15;
}
int main(int argc,char **argv)
{
    assert(argc==2);unsigned mode=(unsigned)strtoul(argv[1],NULL,10);assert(mode<20);
    for(uint8_t role=0;role<2;role++)checkpoint_case(mode,role);
    return 0;
}
