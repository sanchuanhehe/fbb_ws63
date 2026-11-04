#define main retained_audio_models
#include "test_audio.c"
#undef main
static uint64_t wanted_origin;
static unsigned origin_calls,stop_before_read;
static audio_result transmit_origin(void *user,uint32_t gen,uint32_t ticket,const uint8_t *p,uint16_t n,uint64_t due)
{
    fixture *f=user;uint64_t value=UINT64_MAX;
    assert(audio_backend_tx_origin(&f->core,gen+1,ticket,&value)==AUDIO_E_STALE && value==UINT64_MAX);
    assert(audio_backend_tx_origin(&f->core,gen,ticket+1,&value)==AUDIO_E_STATE && value==UINT64_MAX);
    f->irq=1;assert(audio_backend_tx_origin(&f->core,gen,ticket,&value)==AUDIO_E_CONTEXT);f->irq=0;
    if(stop_before_read) {
        assert(audio_request(&f->core,AUDIO_STOP,NULL)==AUDIO_OK);
        assert(audio_backend_tx_origin(&f->core,gen,ticket,&value)==AUDIO_E_STATE && value==UINT64_MAX);
        return AUDIO_E_CANCELLED;
    }
    assert(audio_backend_tx_origin(&f->core,gen,ticket,&value)==AUDIO_OK && value==wanted_origin);
    assert(value<due);++origin_calls;
    return transmit(user,gen,ticket,p,n,due);
}
int main(void)
{
    fixture f;init(&f,2);start(&f,10000);f.core.backend.transmit=transmit_origin;
    audio_stream_handle tx,rx;assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
    uint8_t pcm[320]={0};uint32_t ticket=0;uint64_t out=UINT64_MAX;
    wanted_origin=f.time-1234;
    assert(audio_submit(&f.core,tx,pcm,sizeof(pcm),wanted_origin,&ticket)==AUDIO_OK);
    assert(audio_backend_tx_origin(&f.core,tx.generation,ticket,&out)==AUDIO_E_STATE && out==UINT64_MAX);
    assert(audio_poll(&f.core)==AUDIO_OK && origin_calls==1);
    /* Even an in-flight pool copy is not a general external query API. */
    assert(audio_backend_tx_origin(&f.core,tx.generation,ticket,&out)==AUDIO_E_STATE && out==UINT64_MAX);
    assert(audio_backend_tx_done(&f.core,tx.generation,ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.sent==1);
    stop_before_read=1;
    assert(audio_submit(&f.core,tx,pcm,sizeof(pcm),wanted_origin,&ticket)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.sent==2 && f.last_sent_result==AUDIO_E_CANCELLED);
    assert(!f.core.stats.tx_used && f.core.stats.credits==2);
    /* Explicit time0 must not be confused with missing origin metadata. */
    init(&f,2);f.time=0;start(&f,10000);f.core.backend.transmit=transmit_origin;
    stop_before_read=0;wanted_origin=0;assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
    assert(audio_submit(&f.core,tx,pcm,sizeof(pcm),0,&ticket)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && origin_calls==2);
    /* No deadline wrap, no credit or ticket consumed on overflow. */
    init(&f,2);start(&f,10000);assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
    f.time=UINT64_MAX-1;ticket=77;
    assert(audio_submit(&f.core,tx,pcm,sizeof(pcm),f.time,&ticket)==AUDIO_E_RESOURCE && ticket==77);
    assert(!f.core.stats.tx_used && f.core.stats.credits==2);
    assert(audio_backend_tx_origin(NULL,1,1,&out)==AUDIO_E_ARGUMENT);
    assert(audio_backend_tx_origin(&f.core,0,1,&out)==AUDIO_E_ARGUMENT);
    assert(audio_backend_tx_origin(&f.core,1,0,&out)==AUDIO_E_ARGUMENT);
    assert(audio_backend_tx_origin(&f.core,1,1,NULL)==AUDIO_E_ARGUMENT);
    init(&f,2);start(&f,10000);assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
    uint64_t generated=f.time-1000;
    assert(audio_submit_before(&f.core,tx,pcm,sizeof(pcm),generated,generated+100001,&ticket)==AUDIO_E_ARGUMENT);
    assert(audio_submit_before(&f.core,tx,pcm,sizeof(pcm),generated,generated,&ticket)==AUDIO_E_ARGUMENT);
    assert(audio_submit_before(&f.core,tx,pcm,sizeof(pcm),generated,f.time,&ticket)==AUDIO_E_TIMEOUT);
    assert(audio_submit_before(&f.core,tx,pcm,sizeof(pcm),generated,f.time+90000,&ticket)==AUDIO_OK);
    assert(f.core.tx[0].generated_us==generated && f.core.tx[0].deadline_us==f.time+90000);
    puts("Exact source generation metadata, stop race and overflow: core model, not calibration");return 0;
}
