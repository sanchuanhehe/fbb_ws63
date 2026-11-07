#define main original_core_tests
#include "test_audio.c"
#undef main

int main(void)
{
    assert(original_core_tests()==0);
    static fixture f;static audio_zero_scope scope;static audio_zero_record row;
    uint8_t pcm[320]={1};init(&f,2);start(&f,10000);
    audio_stream_handle h=rx_handle(&f);
    assert(receive_frame(&f,65535,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK);
    f.time+=60000;assert(audio_poll(&f.core)==AUDIO_OK && f.consumed==1);
    audio_zero_evidence e={.generation=h.generation,.sequence=0,.counter=65536,
        .native_epoch=7,.rx_epoch=12,.enqueue_before_us=f.time,.enqueue_after_us=f.time+1,
        .dequeued_us=f.time+2,.host_us=f.time+3,.target_us=f.time+1,
        .push_seen=1,.native_valid=1,.push_result=AUDIO_E_TIMEOUT};
    audio_zero_native(&f.core,&e);
    f.time+=10000;uint64_t due=f.time;
    assert(audio_poll(&f.core)==AUDIO_OK && f.zeros==1);
    assert(f.core.zero_trace.seen==1 && f.core.zero_trace.records[0].sequence==0);
    assert(f.core.zero_trace.records[0].planned_us==due && f.core.zero_trace.records[0].decision_after_us==due);
    assert(f.core.zero_trace.records[0].evidence.counter==65536 && f.core.zero_trace.records[0].clock_valid);
    assert(f.core.zero_trace.records[0].callback && !f.core.zero_trace.records[0].matching_state);
    f.time+=10;assert(receive_frame(&f,0,pcm,AUDIO_TIME_LOCAL)==AUDIO_E_TIMEOUT);
    assert(f.core.zero_trace.records[0].evidence.late_seen && f.core.zero_trace.records[0].evidence.late_us==f.time);
    e.generation++;e.formal_seen=1;e.formal_us=f.time;audio_zero_native(&f.core,&e);
    assert(!f.core.zero_trace.records[0].evidence.formal_seen);e.generation--;
    assert(audio_zero_read(&f.core,0,&row,&scope)==AUDIO_E_BUSY);
    for(unsigned i=0;i<40;i++){f.time+=10000;assert(audio_poll(&f.core)==AUDIO_OK);}
    assert(f.core.zero_trace.seen==41 && f.core.zero_trace.used==32 && f.core.zero_trace.overflow==9);
    op(&f,AUDIO_STOP,NULL);
    assert(audio_zero_read(&f.core,0,&row,&scope)==AUDIO_OK && scope.seen==f.core.stats.zero_filled);
    assert(scope.overflow==9 && row.generation==h.generation && row.sequence==0);
    e.host_us=due+655360000u;e.formal_us=e.host_us;audio_zero_native(&f.core,&e);
    assert(!f.core.zero_trace.records[0].evidence.formal_seen); /* same16bit seq after wrap is not same event */
    f.irq=1;assert(audio_zero_read(&f.core,0,&row,&scope)==AUDIO_E_CONTEXT);f.irq=0;
    assert(audio_zero_read(&f.core,32,&row,NULL)==AUDIO_E_ARGUMENT);
    /* Observation clock failure cannot change a media outcome. */
    init(&f,2);start(&f,10000);f.core.next_playout=f.time+10000;f.core.next_sequence=2;
    unsigned index=audio_zero_decision_locked(&f.core,f.time+1,0,1,1);
    assert(index==0 && !f.core.zero_trace.records[0].clock_valid && f.core.zero_trace.invalid==1);
    audio_zero_return_locked(&f.core,index,f.time,f.time,0);
    assert(f.core.zero_trace.invalid==1 && !f.core.zero_trace.records[0].callback);
    init(&f,2);
    audio_zero_tx_source(&f.core,1,12,7,f.time,f.time+1,f.time+100000);
    audio_zero_tx_window(&f.core,1,12,99,7,3,AUDIO_E_TIMEOUT);
    f.time+=100001;audio_zero_tx_sent(&f.core,1,12,AUDIO_E_TIMEOUT);
    assert(f.core.zero_trace.tx_seen==1 && f.core.zero_trace.tx_used==1 && !f.core.zero_trace.tx_overflow);
    assert(f.core.zero_trace.tx_failures[0].source_index==7 && f.core.zero_trace.tx_failures[0].window_counter==99);
    assert(f.core.zero_trace.tx_failures[0].native_called && !f.core.zero_trace.tx_failures[0].native_accepted);
    audio_zero_tx_source(&f.core,1,13,8,f.time,f.time+1,f.time+100000);
    audio_zero_tx_sent(&f.core,1,13,AUDIO_E_TX_UNCONFIRMED);
    assert(f.core.zero_trace.tx_seen==1 && !f.core.zero_trace.invalid);
    for(unsigned i=0;i<33;i++) {
        audio_zero_tx_source(&f.core,1,100+i,i,f.time,f.time+1,f.time+100000);f.time+=100001;
        audio_zero_tx_sent(&f.core,1,100+i,AUDIO_E_CANCELLED);
    }
    assert(f.core.zero_trace.tx_seen==34 && f.core.zero_trace.tx_used==32 && f.core.zero_trace.tx_overflow==2);
    puts("Zero-fill identities/history/late disposition/overflow: MODEL ONLY");return 0;
}
