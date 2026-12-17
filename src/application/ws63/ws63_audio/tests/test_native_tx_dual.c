/* Private native model only. Allocator, clock, MIC, Controller and retirement
 * are fixtures. Do not route a media session through this test. */
#define WS63_PAIR_TEST_MAIN retained_pair_cases
#define WS63_PAIR_DYNAMIC_PAYLOAD 1
#include "test_native_tx_pair.c"
#include "audio_iob_frame.h"

static ws63_native_tx_sdu_timing timing[2]={
    {.window={{98,8750,18750,1},9700,9750},.generated_us=9600,.deadline_us=39600},
    {.window={{99,13750,18750,1},14700,14750},.generated_us=14600,.deadline_us=44600}
};
static audio_result submit(void)
{ return ws63_native_tx_submit_dual_window(1,11,inputs,21,timing); }

#if defined(WS63_AUDIO_PCM_SECURE) && defined(WS63_AUDIO_PCM_PSK4M) && defined(WS63_AUDIO_PCM_1440_POOL)
static uint8_t data[2][1440];

static void prepare(void)
{
    setup();retired_close();
    live=present=1;clock_us=15000;g_em_gle_tx_buff_data_size=1532;
    assert(ws63_native_tx_open(1,11,1443)==AUDIO_OK);
    const audio_iob_periodic_geometry geometry={1440,1440};
    for(unsigned i=0;i<2;i++) {
        for(unsigned j=0;j<1440;j++)data[i][j]=(uint8_t)(j*37u+11u+i);
        audio_iob_periodic_view v;
        assert(audio_iob_periodic_sdu_view_bounded(&geometry,(uint8_t)i,0,data[i],1440,1,&v)==AUDIO_OK);
        inputs[i]=(ws63_native_tx_input){.ticket=101+i,.length=1443,.data=v.data,.prefix_length=3};
        memcpy(inputs[i].prefix,v.head,sizeof(v.head));
    }
}

static void empty_take(void)
{
    ws63_native_tx_result out,before;memset(&out,0xa5,sizeof(out));memcpy(&before,&out,sizeof(out));
    assert(ws63_native_tx_take(1,11,&out)==AUDIO_E_BUSY && !memcmp(&out,&before,sizeof(out)));
}

static ws63_native_tx_result take_sdu(unsigned i,audio_result expected)
{
    ws63_native_tx_result r=take(inputs[i].ticket,expected);
    const ws63_native_tx_sdu_timing *t=&timing[i];
    assert(r.generation==11 && r.source_generation==21 && r.generated_valid && r.accepted_valid &&
        r.generated_us==t->generated_us && r.deadline_us==t->deadline_us && r.targeted &&
        r.target_wire_counter==t->window.target.counter && r.collection_valid &&
        r.collect_after_us==t->window.target.after_us && r.collect_through_us==t->window.target.through_us &&
        r.submitted_us<=r.accepted_us && r.accepted_us<=r.collect_through_us && r.length==1443);
    if(expected==AUDIO_E_TX_UNCONFIRMED)
        assert(r.raw_valid && r.wire_counter==r.target_wire_counter && r.wire_sequence==i);
    else assert(!r.raw_valid && !r.programmed_us);
    return r;
}

static audio_result legacy(void)
{ return ws63_native_tx_submit_pair_window(1,11,inputs,21,9600,39600,&timing[0].window); }

static void success(void)
{
    assert(submit()==AUDIO_OK && stats().queued==2 && stats().free==0);
    ws63_native_tx_stats full=stats();memcpy(em_before,ws63_test_em,sizeof(em_before));
    assert(submit()==AUDIO_E_NO_CREDIT);empty_take();
    ws63_native_tx_stats unchanged=stats();
    assert(!memcmp(&full,&unchanged,sizeof(full)) && !memcmp(em_before,ws63_test_em,sizeof(em_before)));
    assert(legacy()==AUDIO_E_STATE && pair()==AUDIO_E_STATE);
    for(unsigned i=0;i<2;i++) {
        audio_iob_periodic_frame f;
        assert(audio_iob_periodic_frame_decode(ws63_test_em+u16(buffers[i]+4),1443,&f)==AUDIO_OK &&
            f.length==1440 && f.segment==AUDIO_IOB_SEG_COMPLETE && f.sdu_in_group==i &&
            !memcmp(f.data,data[i],1440));
    }
    /* Borrow ends at submit. Neither later input changes nor a reverse
     * retirement order may change the identity recorded in a real take. */
    ws63_native_tx_sdu_timing saved[2];memcpy(saved,timing,sizeof(saved));
    memset(timing,0,sizeof(timing));clock_us=20000;produce_current_group();
    assert(programs==2 && stats().counter_used==2);
    memcpy(timing,saved,sizeof(timing));
    clock_us=21100;finish(1);clock_us=21200;
    ws63_native_tx_result second_result=take_sdu(1,AUDIO_E_TX_UNCONFIRMED);
    assert(second_result.programmed_us==20000 && second_result.returned_us==21100 && second_result.collected_us==21200);
    empty_take();
    assert(stats().free==1 && stats().inflight==1);
    clock_us=22100;finish(0);clock_us=22500;
    ws63_native_tx_result first_result=take_sdu(0,AUDIO_E_TX_UNCONFIRMED);
    assert(first_result.programmed_us==20000 && first_result.returned_us==22100 && first_result.collected_us==22500);
    empty_take();
    assert(stats().submitted==2 && stats().collected==2 && stats().free==2);
    assert(submit()==AUDIO_E_STALE);empty_take();
    /* Reuse the same OPEN and both slots, with new ticket identities,
     * new boundaries and the next two ordinals. Retire in forward order. */
    for(unsigned i=0;i<2;i++) {
        inputs[i].ticket+=2;
        timing[i].window.target.counter+=2;
        timing[i].window.target.after_us+=10000;timing[i].window.target.through_us+=10000;
        timing[i].window.received_before_us+=10000;timing[i].window.received_after_us+=10000;
        timing[i].generated_us+=10000;timing[i].deadline_us+=10000;
    }
    clock_us=25000;assert(submit()==AUDIO_OK);
    clock_us=30000;counter+=2;produce_current_group();assert(programs==4 && stats().counter_used==2);
    finish(0);take_sdu(0,AUDIO_E_TX_UNCONFIRMED);
    finish(1);take_sdu(1,AUDIO_E_TX_UNCONFIRMED);empty_take();
    assert(stats().submitted==4 && stats().collected==4 && stats().free==2);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    assert(ws63_native_tx_resume(1,11)==AUDIO_OK && legacy()==AUDIO_E_STATE);
    retired_close();
}

static void reject_before_copy(void)
{
    ws63_native_tx_sdu_timing good[2];memcpy(good,timing,sizeof(timing));
    ws63_native_tx_input payload[2];memcpy(payload,inputs,sizeof(inputs));
    ws63_native_tx_stats before=stats();memcpy(em_before,ws63_test_em,sizeof(em_before));
    uint8_t environment[sizeof(env)];memcpy(environment,env,sizeof(env));
    for(unsigned n=0;n<26;n++) {
        memcpy(timing,good,sizeof(good));memcpy(inputs,payload,sizeof(payload));
        ws63_native_tx_sdu_timing *a=&timing[0],*b=&timing[1];
        audio_result expected=AUDIO_E_ARGUMENT;
        switch(n) {
        case 0:a->generated_us=0;break;
        case 1:b->generated_us=a->generated_us;break;
        case 2:b->generated_us=b->window.received_before_us+1;break;
        case 3:b->deadline_us=b->generated_us;break;
        case 4:b->deadline_us=18749;break;
        case 5:a->deadline_us=18749;break;
        case 6:b->window.target.counter=100;break;
        case 7:a->window.target.counter++;b->window.target.counter++;break;
        case 8:a->window.target.counter=(UINT64_C(1)<<39)-2u;b->window.target.counter=a->window.target.counter+1u;break;
        case 9:b->window.target.bounded=0;break;
        case 10:b->window.target.through_us--;break;
        case 11:b->window.target.after_us=8749;break;
        case 12:b->window.target.after_us=18750;break;
        case 13:b->window.target.after_us=b->window.received_before_us;expected=AUDIO_E_BUSY;break;
        case 14:b->window.received_after_us=b->window.received_before_us-1;break;
        case 15:b->window.received_after_us=15001;break;
        case 16:b->window.received_after_us=18751;expected=AUDIO_E_TIMEOUT;break;
        case 17:a->window.received_after_us=b->window.received_before_us+1;break;
        case 18:a->window.received_before_us=9599;break;
        case 19:inputs[1].ticket=inputs[0].ticket;break;
        case 20:inputs[1].length++;break;
        case 21:inputs[1].data=ws63_test_em;break;
        case 22:inputs[1].data=env;break;
        case 23:mic=0;expected=AUDIO_E_SECURITY;break;
        case 24:irq=1;expected=AUDIO_E_CONTEXT;break;
        case 25:tid=99;expected=AUDIO_E_CONTEXT;break;
        }
        assert(submit()==expected);
        mic=1;irq=0;tid=15;
        ws63_native_tx_stats after=stats();
        assert(!memcmp(&before,&after,sizeof(before)) && !memcmp(environment,env,sizeof(env)) &&
            !memcmp(em_before,ws63_test_em,sizeof(em_before)) && !programs && !completion_signals && !depth);
        no_debt();
    }
    for(unsigned n=0;n<2;n++) {
        void *p=n?(void *)ws63_test_em:(void *)env;
        assert(ws63_native_tx_submit_dual_window(1,11,inputs,21,p)==AUDIO_E_ARGUMENT);
    }
    assert(ws63_native_tx_submit_dual_window(1,11,inputs,21,NULL)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_submit_dual_window(1,11,inputs,21,(const void *)inputs)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_submit_dual_window(1,12,inputs,21,timing)==AUDIO_E_STALE);
    assert(ws63_native_tx_submit_dual_window(1,11,inputs,0,timing)==AUDIO_E_ARGUMENT);
    ws63_native_tx_stats end=stats();
    assert(!memcmp(&before,&end,sizeof(before)) && !memcmp(environment,env,sizeof(env)) &&
        !memcmp(em_before,ws63_test_em,sizeof(em_before)));no_debt();empty_take();
    /* No sticky scheduling kind on rejection. Preserve legacy single-SDU
     * shared timestamps and prohibit switching even when both credits return. */
    assert(legacy()==AUDIO_OK && submit()==AUDIO_E_STATE);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    for(unsigned i=0;i<2;i++) {
        ws63_native_tx_result r=take(101+i,AUDIO_E_CANCELLED);
        assert(r.generated_us==9600 && r.deadline_us==39600 && r.collect_after_us==8750);
    }
    assert(ws63_native_tx_resume(1,11)==AUDIO_OK && submit()==AUDIO_E_STATE);
    retired_close();
}

static void late_rejection(unsigned mode)
{
    pair_reads=0;pair_clock_count=4;
    for(unsigned n=0;n<4;n++)pair_clocks[n]=15000+n;
    audio_result expected=AUDIO_E_TIMEOUT;
    if(mode<3)pair_clocks[mode+1]=18751;
    else if(mode==3){mutate_clock=3;expected=AUDIO_E_SECURITY;}
    else if(mode==4){timing[1].deadline_us=18750;pair_clocks[3]=18750;}
    else if(mode==5){timing[0].deadline_us=18750;pair_clocks[3]=18750;}
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
    else {assert(mode==6);copy_fail_call=4;expected=AUDIO_E_DATA;}
#endif
    memcpy(em_before,ws63_test_em,sizeof(em_before));
    assert(submit()==expected && !programs && !completion_signals && !depth);no_debt();
    /* No descriptor or address writes. Only unpublished private data bytes
     * may differ after a late rejection or a partial checked copy. */
    for(unsigned i=0;i<2;i++) {
        unsigned off=u16(buffers[i]+4);assert(off==516+i*1532);
        memcpy(em_before+off,ws63_test_em+off,1443);
    }
    assert(!memcmp(em_before,ws63_test_em,sizeof(em_before)));
    pair_reads=pair_clock_count=mutate_clock=0;pair_security=AUDIO_OK;
    empty_take();
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
    copy_fail_call=0;
#endif
    assert(legacy()==AUDIO_OK && ws63_native_tx_pause(1,11)==AUDIO_OK);
    take(101,AUDIO_E_CANCELLED);take(102,AUDIO_E_CANCELLED);retired_close();
}

static void retire(unsigned mode)
{
    if(mode==1)timing[1].deadline_us=20000;
    assert(submit()==AUDIO_OK);
    if(!mode) {
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
        take_sdu(0,AUDIO_E_CANCELLED);take_sdu(1,AUDIO_E_CANCELLED);
    } else if(mode==1) {
        clock_us=20000;produce_current_group();assert(programs==1 && stats().counter_used==1);
        take_sdu(1,AUDIO_E_TIMEOUT);finish(0);take_sdu(0,AUDIO_E_TX_UNCONFIRMED);
    } else {
        /* The second ticket must not take the first ticket's unused ordinal. */
        clock_us=39600;produce_current_group();assert(!programs && stats().queued==1);
        take_sdu(0,AUDIO_E_TIMEOUT);counter=102;produce_current_group();
        assert(!programs && stats().target_missed==1);take_sdu(1,AUDIO_E_TIMEOUT);
    }
    assert(stats().free==2);retired_close();
}
#endif

int main(int argc,char **argv)
{
    assert(argc==2);unsigned mode=(unsigned)strtoul(argv[1],NULL,10);
#if defined(WS63_AUDIO_PCM_SECURE) && defined(WS63_AUDIO_PCM_PSK4M) && defined(WS63_AUDIO_PCM_1440_POOL)
    prepare();
    if(!mode)success();
    else if(mode==1)reject_before_copy();
    else if(mode<=4)retire(mode-2);
    else {
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
        assert(mode<=11);
#else
        assert(mode<=10);
#endif
        late_rejection(mode-5);
    }
#else
    assert(mode==0);setup();clock_us=15000;
    assert(submit()==AUDIO_E_UNSUPPORTED);no_debt();retired_close();
#endif
    assert(!irq && !depth);
    return 0;
}
