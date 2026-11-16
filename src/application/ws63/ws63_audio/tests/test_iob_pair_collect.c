#include "audio_iob_collect.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>
static audio_iob_wire wire;
static audio_radio_task_sample sample;
static audio_radio_task_limits limits={1000000,0,0,1};
static audio_iob_pair_collect_request request;
static audio_iob_pair_collect_window value,canary;
static void setup(unsigned first)
{
    wire=(audio_iob_wire){.instant=1000,.group_interval=80,.first_period_us=10000,.second_period_us=10000,
        .first_sdu=320,.second_sdu=320,.first_pdu=160,.second_pdu=160,.first_new_packets=2,.second_new_packets=2,
        .first_flush=1,.second_flush=1,.anchor_delay_us=8000,.reference_delay_us=6000};
    sample=(audio_radio_task_sample){.reference={.generation=7,.sequence=4,.remote_tick=1288,.local_tick=1288,
        .observed_us=989000,.interval_ticks=80},.remote={1288,0},.local_tick=1288,.before_us=989995,.after_us=989999};
    request=(audio_iob_pair_collect_request){.wire=&wire,.sample=&sample,.limits=&limits,.geometry={320,160},.group_origin=0,
        .first_pdu_origin=88,.group_counter=5,.received_before_us=999000,.received_after_us=999001,
        .now_us=1000000,.generation=7,.setup_us=1000,.first=(uint8_t)first};
    memset(&canary,0xa5,sizeof(canary));value=canary;
}
static void rejected(audio_result expected)
{
    value=canary;assert(audio_iob_collect_pair_at(&request,&value)==expected && !memcmp(&value,&canary,sizeof(value)));
}
int main(int argc,char **argv)
{
    assert(argc==2);unsigned mode=(unsigned)strtoul(argv[1],NULL,10);assert(mode<8);
    for(unsigned first=0;first<2;first++) {
        setup(first);
        if(mode==0) {
            assert(audio_iob_collect_pair_at(&request,&value)==AUDIO_OK && value.group.counter==5 &&
                value.first_pdu_counter==98 && value.group.group_start.coarse==1400 && value.group.after_us==998000 &&
                value.group.through_us==1002869 && value.received_before_us==999000 && value.received_after_us==999001);
            /* Same receipt, later Host work: target and collection opening do NOT move. */
            audio_iob_pair_collect_window before=value;request.now_us=1002000;
            assert(audio_iob_collect_pair_at(&request,&value)==AUDIO_OK && !memcmp(&before,&value,sizeof(value)));
        } else if(mode==1) {
            request.received_before_us=998000;rejected(AUDIO_E_BUSY);
            request.received_before_us=997999;rejected(AUDIO_E_BUSY);
            request.received_before_us=request.received_after_us=998001;
            assert(audio_iob_collect_pair_at(&request,&value)==AUDIO_OK);
            request.received_before_us=request.received_after_us=1002869;request.now_us=1002869;
            assert(audio_iob_collect_pair_at(&request,&value)==AUDIO_OK);
            request.received_after_us=request.now_us=1002870;rejected(AUDIO_E_TIMEOUT);
        } else if(mode==2) {
            request.now_us=1002870;rejected(AUDIO_E_TIMEOUT);
            request.now_us=1008001;rejected(AUDIO_E_TIMEOUT);
            request.group_counter=6;rejected(AUDIO_E_BUSY); /* old SDU is NOT a new group's receipt */
        } else if(mode==3) {
            const uint64_t origins[]={0,33,65535,UINT64_C(0x100000001),(UINT64_C(1)<<39)-6u};
            for(unsigned n=0;n<sizeof(origins)/sizeof(origins[0]);n++) {
                wire.instant=AUDIO_RADIO_MASK-159u;request.group_origin=origins[n];request.group_counter=origins[n]+2;
                sample.reference.local_tick=sample.reference.remote_tick=sample.local_tick=sample.remote.coarse=(0u-112u)&AUDIO_RADIO_MASK;
                assert(audio_iob_collect_pair_at(&request,&value)==AUDIO_OK && value.group.group_start.coarse==0 &&
                    value.group.counter==origins[n]+2 && value.first_pdu_counter==92);
            }
        } else if(mode==4) {
            request.group_counter=2;request.first_pdu_origin=(UINT64_C(1)<<39)-8u;
            /* Keep identical physical target after changing the explicit group anchor. */
            wire.instant=1240;
            assert(audio_iob_collect_pair_at(&request,&value)==AUDIO_OK && value.first_pdu_counter==(UINT64_C(1)<<39)-4u);
            ++request.group_counter;rejected(AUDIO_E_DATA);
            request.group_counter=2;request.first_pdu_origin=(UINT64_C(1)<<39)-2u;rejected(AUDIO_E_ARGUMENT);
            request.first_pdu_origin=89;rejected(AUDIO_E_ARGUMENT);
            request.first_pdu_origin=88;request.group_origin=3;rejected(AUDIO_E_STALE);
        } else if(mode==5) {
            /* A wire/native/PHY byte count never changes the explicit codec
             * data geometry. This timing model is not radio admission. */
            wire.first_pdu=wire.second_pdu=327;
            assert(audio_iob_collect_pair_at(&request,&value)==AUDIO_OK && value.first_pdu_counter==98);
            request.geometry.max_fragment_data_bytes=320;rejected(AUDIO_E_UNSUPPORTED);
            request.geometry.max_fragment_data_bytes=160;request.geometry.max_sdu_bytes=319;rejected(AUDIO_E_DATA);
            request.geometry.max_sdu_bytes=320;request.geometry.max_fragment_data_bytes=0;rejected(AUDIO_E_ARGUMENT);
            request.geometry.max_fragment_data_bytes=160;wire.first_flush=wire.second_flush=2;rejected(AUDIO_E_UNSUPPORTED);
            wire.first_flush=wire.second_flush=1;wire.first_period_us=wire.second_period_us=5000;rejected(AUDIO_E_UNSUPPORTED);
        } else if(mode==6) {
            request.generation=8;rejected(AUDIO_E_STALE);request.generation=7;
            request.now_us=1200000;rejected(AUDIO_E_STALE);request.now_us=1000000;
            request.received_after_us=1000001;rejected(AUDIO_E_ARGUMENT);request.received_after_us=999001;
            ++sample.remote.coarse;rejected(AUDIO_E_DATA);
        } else {
            assert(audio_iob_collect_pair_at(&request,(void *)&request)==AUDIO_E_ARGUMENT);
            assert(audio_iob_collect_pair_at(&request,(void *)&wire)==AUDIO_E_ARGUMENT);
            assert(audio_iob_collect_pair_at(&request,(void *)&sample)==AUDIO_E_ARGUMENT);
            assert(audio_iob_collect_pair_at(&request,(void *)&limits)==AUDIO_E_ARGUMENT);
            assert(audio_iob_collect_pair_at(&request,(void *)(UINTPTR_MAX-1u))==AUDIO_E_ARGUMENT);
        }
    }
    return 0;
}
