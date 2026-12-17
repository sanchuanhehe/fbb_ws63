#include "iob_collect_compare.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static void updated_anchor(void)
{
    const uint64_t anchors[]={0,33,68,65535,65536,UINT64_C(0x100000001),(UINT64_C(1)<<39)-6u};
    const audio_radio_task_limits limits={1000000,0,0,1};
    for(unsigned first=0;first<2;first++)for(unsigned a=0;a<sizeof(anchors)/sizeof(anchors[0]);a++) {
        uint64_t anchor=anchors[a],global=anchor+2u;
        audio_iob_wire w={.instant=AUDIO_RADIO_MASK-159u,.group_interval=80,
            .first_period_us=10000,.second_period_us=10000,.first_sdu=320,.second_sdu=320,
            .first_pdu=320,.second_pdu=320,.first_new_packets=1,.second_new_packets=1,
            .first_flush=1,.second_flush=1,.anchor_delay_us=8000,.reference_delay_us=6000};
        uint32_t group=0,clock=(group-112u)&AUDIO_RADIO_MASK;
        audio_radio_task_sample sample={.reference={.generation=7,.sequence=4,.remote_tick=clock,.local_tick=clock,
            .observed_us=989000,.interval_ticks=80},.remote={clock,0},.local_tick=clock,
            .before_us=989995,.after_us=989999};
        audio_iob_collect_window v,saved;audio_radio_task_window rx;
        assert(audio_iob_collect_at_origin(&w,first,anchor,&sample,7,1000000,&limits,global,1000,&v)==AUDIO_OK &&
            v.counter==global && v.group_start.coarse==group && v.after_us==998000 && v.through_us==1002869);
        memcpy(&saved,&v,sizeof(v));
        assert(audio_iob_collect_select_origin(&w,first,anchor,&sample,7,998000,&limits,global,1000,&v)==AUDIO_E_BUSY &&
            !memcmp(&saved,&v,sizeof(v)));
        assert(audio_iob_collect_select_origin(&w,first,anchor,&sample,7,1000000,&limits,global,1000,&v)==AUDIO_OK);
        same_window(&saved,&v);
        memcpy(&saved,&v,sizeof(v));
        assert(audio_iob_collect_next_receive_origin(&w,first,anchor,&sample,7,1000000,&limits,&v,&rx)==AUDIO_OK &&
            rx.earliest_us==1001869 && rx.latest_us==1002000);
        assert(audio_iob_collect_select_origin(&w,first,anchor,&sample,7,1002870,&limits,global,1000,&v)==AUDIO_E_TIMEOUT &&
            !memcmp(&saved,&v,sizeof(v)));
        if(anchor) {
            assert(audio_iob_collect_at_origin(&w,first,anchor,&sample,7,1000000,&limits,anchor-1u,1000,&v)==AUDIO_E_STALE &&
                !memcmp(&saved,&v,sizeof(v)));
            assert(audio_iob_collect_select_origin(&w,first,anchor,&sample,7,1000000,&limits,anchor-1u,1000,&v)==AUDIO_E_STALE);
            audio_radio_task_window old;memcpy(&old,&rx,sizeof(rx));v.counter=anchor-1u;
            assert(audio_iob_collect_next_receive_origin(&w,first,anchor,&sample,7,1000000,&limits,&v,&rx)==AUDIO_E_STALE &&
                !memcmp(&old,&rx,sizeof(rx)));
        }
        memcpy(&v,&saved,sizeof(v));
        assert(audio_iob_collect_at_origin(&w,first,UINT64_C(1)<<39,&sample,7,1000000,&limits,global,1000,&v)==AUDIO_E_ARGUMENT &&
            !memcmp(&saved,&v,sizeof(v)));
        ++v.group_start.coarse;
        assert(audio_iob_collect_next_receive_origin(&w,first,anchor,&sample,7,1000000,&limits,&v,&rx)==AUDIO_E_DATA);
    }
}
int main(void)
{
    updated_anchor();
    audio_iob_wire w={.instant=1000,.group_interval=80,.first_period_us=10000,.second_period_us=10000,
        .first_sdu=1440,.second_sdu=1440,.first_pdu=1447,.second_pdu=1447,
        .first_new_packets=1,.second_new_packets=1,.first_flush=1,.second_flush=1,
        .anchor_delay_us=8000,.reference_delay_us=6000};
    audio_radio_task_sample sample={.reference={.generation=7,.sequence=4,.remote_tick=1288,.local_tick=1288,
        .observed_us=989000,.interval_ticks=80},.remote={1288,0},.local_tick=1288,.before_us=989995,.after_us=989999};
    audio_radio_task_limits limits={1000000,0,0,1};audio_iob_collect_window v;
    assert(audio_iob_collect_select(&w,1,&sample,7,1000000,&limits,5,1000,&v)==AUDIO_OK);
    assert(v.counter==5 && v.group_start.coarse==1400 && v.after_us==998000 && v.through_us==1002869);
    audio_radio_task_window receive;
    assert(audio_iob_collect_next_receive(&w,1,&sample,7,1000000,&limits,&v,&receive)==AUDIO_OK &&
        receive.earliest_us==1001869 && receive.latest_us==1002000);
    audio_radio_task_window saved;memcpy(&saved,&receive,sizeof(saved));
    assert(audio_iob_collect_next_receive(&w,1,&sample,8,1000000,&limits,&v,&receive)==AUDIO_E_STALE &&
        !memcmp(&saved,&receive,sizeof(saved)));
    ++v.group_start.coarse;
    assert(audio_iob_collect_next_receive(&w,1,&sample,7,1000000,&limits,&v,&receive)==AUDIO_E_DATA);
    --v.group_start.coarse;
    w.second_period_us=5000;
    assert(audio_iob_collect_next_receive(&w,1,&sample,7,1000000,&limits,&v,&receive)==AUDIO_E_UNSUPPORTED);
    w.second_period_us=10000;
    assert(audio_iob_collect_select(&w,1,&sample,7,998000,&limits,5,1000,&v)==AUDIO_E_BUSY);
    assert(audio_iob_collect_select(&w,1,&sample,7,998001,&limits,5,1000,&v)==AUDIO_OK);
    assert(audio_iob_collect_select(&w,1,&sample,7,1002869,&limits,5,1000,&v)==AUDIO_OK);
    assert(audio_iob_collect_select(&w,1,&sample,7,1002870,&limits,5,1000,&v)==AUDIO_E_TIMEOUT);
    assert(audio_iob_collect_select(&w,1,&sample,7,1007900,&limits,5,1000,&v)==AUDIO_E_BUSY);
    assert(audio_iob_collect_select(&w,1,&sample,7,1008001,&limits,5,1000,&v)==AUDIO_OK && v.counter==6);
    audio_iob_collect_window old;memset(&v,0xa5,sizeof(v));memcpy(&old,&v,sizeof(v));
    w.first_period_us=5000;
    assert(audio_iob_collect_select(&w,1,&sample,7,1000000,&limits,5,1000,&v)==AUDIO_E_UNSUPPORTED && !memcmp(&old,&v,sizeof(v)));
    w.first_period_us=10000;w.first_pdu=1000;
    assert(audio_iob_collect_at(&w,1,&sample,7,1000000,&limits,5,1000,&v)==AUDIO_E_UNSUPPORTED);
    w.first_pdu=1447;
    assert(audio_iob_collect_at(&w,1,&sample,8,1000000,&limits,5,1000,&v)==AUDIO_E_STALE);
    assert(audio_iob_collect_at(&w,1,&sample,7,1100000,&limits,5,1000,&v)==AUDIO_E_STALE);
    /* Equivalent wrap, including non-slot reference delay, stays normalized. */
    w.instant=AUDIO_RADIO_MASK-399u;w.reference_delay_us=6001;
    uint32_t group=(w.instant+5u*80u)&AUDIO_RADIO_MASK;
    sample.local_tick=sample.remote.coarse=(group-112u)&AUDIO_RADIO_MASK;
    sample.reference.local_tick=sample.reference.remote_tick=sample.local_tick;
    assert(audio_iob_collect_at(&w,0,&sample,7,1000000,&limits,5,1000,&v)==AUDIO_OK &&
        v.group_start.coarse==group && v.after_us==997999 && v.opening.delta_us==7999);
    assert(audio_iob_collect_next_receive(&w,0,&sample,7,1000000,&limits,&v,&receive)==AUDIO_OK &&
        receive.earliest_us==1001869 && receive.latest_us==1002000);
    puts("Immutable complete-SDU collection window arithmetic MODEL PASS; no clock calibration or RF admission");return 0;
}
