#define main retained_public_models
#include "test_audio.c"
#undef main
int main(void)
{
    fixture f;init(&f,2);start(&f,10000);audio_tx_pressure q;
    audio_stream_handle tx,rx;assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
    assert(audio_backend_tx_pressure(&f.core,tx.generation,&q)==AUDIO_OK && q.credits==2 && !q.used);
    uint8_t data[320]={0};uint32_t a,b;unsigned callbacks=f.sent;
    assert(audio_submit(&f.core,tx,data,320,f.time,&a)==AUDIO_OK);
    assert(audio_submit(&f.core,tx,data,320,f.time,&b)==AUDIO_OK);
    assert(audio_backend_tx_pressure(&f.core,tx.generation,&q)==AUDIO_OK && q.used==2 && q.queued==2 && !q.credits);
    assert(q.slot[0].ticket==a && q.slot[1].ticket==b && f.sent==callbacks && !f.transmit_calls);
    audio_tx_pressure before;memset(&q,0xa5,sizeof(q));before=q;
    assert(audio_backend_tx_pressure(&f.core,tx.generation+1,&q)==AUDIO_E_STALE && !memcmp(&q,&before,sizeof(q)));
    f.irq=1;assert(audio_backend_tx_pressure(&f.core,tx.generation,&q)==AUDIO_E_CONTEXT);f.irq=0;
    f.core.polling=1;assert(audio_backend_tx_pressure(&f.core,tx.generation,&q)==AUDIO_E_CONTEXT);f.core.polling=0;
    assert(audio_backend_tx_pressure(&f.core,tx.generation,(audio_tx_pressure *)&f.core)==AUDIO_E_ARGUMENT);
    assert(audio_backend_tx_pressure(&f.core,tx.generation,(audio_tx_pressure *)(UINTPTR_MAX-1u))==AUDIO_E_ARGUMENT);
    assert(audio_poll(&f.core)==AUDIO_OK);
    assert(audio_backend_tx_pressure(&f.core,tx.generation,&q)==AUDIO_OK && q.inflight==2 && !q.credits);
    assert(audio_backend_tx_done(&f.core,tx.generation,a,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_backend_tx_pressure(&f.core,tx.generation,&q)==AUDIO_OK && q.inflight==1 && q.completed==1 && !q.credits);
    assert(f.sent==callbacks);assert(audio_poll(&f.core)==AUDIO_OK && f.sent==callbacks+1);
    assert(audio_backend_tx_pressure(&f.core,tx.generation,&q)==AUDIO_OK && q.used==1 && q.credits==1);
    assert(audio_backend_tx_done(&f.core,tx.generation,b,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);assert(audio_poll(&f.core)==AUDIO_OK);
    assert(audio_backend_tx_pressure(&f.core,tx.generation,&q)==AUDIO_OK && !q.used && q.credits==2);
    before=q;f.core.stats.credits=1;
    assert(audio_backend_tx_pressure(&f.core,tx.generation,&q)==AUDIO_E_DATA && !memcmp(&q,&before,sizeof(q)));
    f.core.stats.credits=3;
    assert(audio_backend_tx_pressure(&f.core,tx.generation,&q)==AUDIO_E_DATA && !memcmp(&q,&before,sizeof(q)));
    f.core.stats.credits=2;
    f.core.backend.tx_credits=3;assert(audio_backend_tx_pressure(&f.core,tx.generation,&q)==AUDIO_E_UNSUPPORTED);
    puts("public pressure MODEL: queued/backend/pending-completion distinct; observation never dispatches");return 0;
}
