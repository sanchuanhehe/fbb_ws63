/* Actual service/collection/projection C; clocks and publisher are fixtures. */
#define WS63_TEST_SELECTION_CLOCK 1
#define main unused_service_timing_models
#include "test_service_timing.c"
#undef main
static unsigned publisher_calls;
static ws63_native_tx_pair_window publisher_window;
audio_result ws63_native_tx_attempt_read(uint16_t handle,uint32_t parent_generation,uint32_t generation,uint32_t ticket,
    ws63_native_tx_attempt *out)
{
    assert(handle==3 && parent_generation==7 && generation==19 && ticket==91 && out);
    return AUDIO_E_BUSY; /* the publisher fixture does not execute native TX */
}
static audio_result publish_checked(void *user,const ws63_native_tx_pair_window *window)
{
    assert(user==&publisher_calls);++publisher_calls;publisher_window=*window;
    return AUDIO_E_NO_CREDIT; /* refusal is not retried or converted to success */
}
int main(void)
{
    const audio_iob_wire wire={.instant=1000,.group_interval=80,.first_period_us=10000,.second_period_us=10000,
        .first_sdu=320,.second_sdu=320,.first_pdu=320,.second_pdu=320,.first_new_packets=1,
        .second_new_packets=1,.first_flush=1,.second_flush=1,.anchor_delay_us=8000,.reference_delay_us=6000};
    const audio_radio_task_limits limits={1000000u,0,0,1};static uint8_t pcm[320];
    for(uint8_t role=0;role<2;role++)for(unsigned kind=0;kind<6;kind++) {
        now=1000000;selection_clock_count=selection_clock_at=0;rx_task_delay=0;tx_paused=0;
        group_result=AUDIO_OK;capture(7,role,1368);
        audio_iob_collect_window expected;
        assert(audio_iob_collect_at_origin(&wire,role?0u:1u,0,&rx_task_sample,7,now,&limits,5,1000,&expected)==AUDIO_OK);
        const audio_iob_sdu_receipt receipt={now,now};ws63_service_timing t={0};
        t.borrowed_receipt=&receipt;t.borrowed_publish=publish_checked;t.borrowed_publish_user=&publisher_calls;
        uint64_t selected=kind==0?expected.through_us-1u:kind==1?expected.through_us:
            kind==2?expected.through_us+1u:kind==3?expected.through_us+5000u:kind==4?now-1u:0;
        selection_clock_values[0]=now;selection_clock_values[1]=selected;
        selection_clock_values[2]=kind>=4?now+1u:selected+1u;selection_clock_count=3;
        publisher_calls=0;memset(&publisher_window,0xa5,sizeof(publisher_window));
        ws63_native_tx_pair_window saved=publisher_window;
        audio_result result=ws63_service_timing_submit(&t,0,3,7,&wire,role?0u:1u,0,19,91,pcm,320,999900,1100000);
        assert(!t.busy && t.tx_attempts==1 && t.receipt_assigned==1 && t.tx_rejected==1 && !t.tx_accepted &&
            t.selection_checked==1 && !t.selection_saturated && t.rejection_used==1);
        assert(t.rejection[0].selected_us==selected && t.rejection[0].receipt_assigned && t.choice.counter==5 &&
            t.choice.after_us==expected.after_us && t.choice.through_us==expected.through_us);
        if(kind<2) {
            assert(result==AUDIO_E_NO_CREDIT && publisher_calls==1 && !t.selection_late && !t.selection_invalid &&
                t.rejection[0].stage==WS63_REJECT_PUBLISH && t.rejection[0].flags==7 &&
                publisher_window.target.counter==5 && publisher_window.target.through_us==expected.through_us);
        } else {
            assert(result==(kind<4?AUDIO_E_TIMEOUT:AUDIO_E_DATA) && !publisher_calls &&
                t.selection_late==(kind<4) && t.selection_invalid==(kind>=4) &&
                t.rejection[0].stage==WS63_REJECT_SELECT && t.rejection[0].flags==3 &&
                !memcmp(&saved,&publisher_window,sizeof(saved)));
        }
        assert(!t.receipt_entry_late && !t.receipt_clock_late && selection_clock_at==3);
    }
    /* The existing sample slots, not source sequence or attempt count,
     * decide when tracing can stop. Any incomplete class keeps sampling. */
    for(unsigned full=0;full<4;full++) {
        now=1000000;selection_clock_count=selection_clock_at=0;capture(7,0,1368);
        const audio_iob_sdu_receipt receipt={now,now};
        ws63_service_timing t={.borrowed_receipt=&receipt,.borrowed_publish=publish_checked,
            .borrowed_publish_user=&publisher_calls,.tx_used=(uint8_t)((full&1u)?4u:3u),
            .rejection_used=(uint8_t)((full&2u)?4u:3u),.tx_attempts=100};
        selection_clock_values[0]=selection_clock_values[1]=selection_clock_values[2]=now;
        selection_clock_count=(full&2u)?2u:3u;
        publisher_calls=0;
        assert(ws63_service_timing_submit(&t,0,3,7,&wire,1,0,19,91,pcm,320,999900,1100000)==AUDIO_E_NO_CREDIT);
        assert(publisher_calls==1 && publisher_window.omit_attempt_trace==(full==3) &&
            t.rejection_used==4 && t.tx_attempts==101 && t.tx_rejected==1 && selection_clock_at==selection_clock_count);
    }
    puts("fresh selection: actual adapter/collection C; no late publisher; exact cutoff inclusive; clocks/native modeled");
    return 0;
}
