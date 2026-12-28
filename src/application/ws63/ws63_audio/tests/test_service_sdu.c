/* Actual service SDU/view/native owner/retirement C. Native allocation,
 * clock/constructor/return are fixtures; no board framing mode is selected. */
#define WS63_PAIR_TEST_MAIN original_pair_models
#define WS63_PAIR_DYNAMIC_PAYLOAD 1
#define WS63_PAIR_CLOCK_DEPTH_TRACE 1
#define osal_irq_restore fixture_irq_restore
#include "test_native_tx_pair.c"
#undef osal_irq_restore
#include "ws63_service_tx.h"
static ws63_service_tx sdus;
static ws63_service_tx_sdu request;
static ws63_native_tx_pair_window window;
static unsigned handoff_unlocks,handoff_mutation;
void osal_irq_restore(unsigned key)
{
    fixture_irq_restore(key);
    if(key || !handoff_unlocks || --handoff_unlocks)return;
    /* Controlled HOST state change at the metadata -> shared submit handoff,
     * not an ISR/application callback or a model of hardware concurrency. */
    if(handoff_mutation==0) {
#ifdef WS63_AUDIO_PCM_SECURE
        pair_security=AUDIO_E_SECURITY;
#else
        mic=1;
#endif
    } else if(handoff_mutation==1)env[353]=2;
    else if(handoff_mutation==2)live=0;
    else if(handoff_mutation==3)clock_us=2001;
    else assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
}
static void start(void)
{
    setup();memset(&sdus,0,sizeof(sdus));memset(ws63_test_em,0xa5,sizeof(ws63_test_em));
    for(unsigned i=0;i<320;i++)first[i]=(uint8_t)(i*37u+11u);
    window=(ws63_native_tx_pair_window){.target={98,500,2000,1},.received_before_us=900,.received_after_us=950};
    request=(ws63_service_tx_sdu){.geometry={320,160},.data=first,.window=&window,
        .generated_us=900,.deadline_us=10000,.parent=11,.generation=21,.ticket=77,
        .part_ticket={101,102},.handle=1,.length=320};
}
static audio_result submit_sdu(void) { return ws63_service_tx_submit_periodic(&sdus,&request); }
static void check_body(unsigned length,unsigned ordinal)
{
    for(unsigned fragment=0;fragment<2;fragment++) {
        unsigned offset=u16(buffers[fragment]+4),begin=fragment*160u;
        unsigned n=length>begin?length-begin:0;if(n>160)n=160;
        assert(!(offset&3u) && ws63_test_em[offset-2u]==0xa5 && ws63_test_em[offset-1u]==0xa5);
        assert(ws63_test_em[offset]==(uint8_t)((n%32u)*8u+(fragment?6u:2u)) &&
            ws63_test_em[offset+1u]==n/32u && ws63_test_em[offset+2u]==ordinal);
        for(unsigned i=0;i<n;i++)assert(ws63_test_em[offset+3u+i]==(uint8_t)((begin+i)*37u+11u));
        assert(ws63_test_em[offset+3u+n]==0xa5); /* MIC not computed by this fixture */
    }
}
static void route(unsigned n,audio_result result,int complete)
{
    ws63_native_tx_result value=take(n?102:101,result);ws63_service_tx_completion done;
    assert(ws63_service_tx_collected(&sdus,&value,&done)==AUDIO_OK && done.ready==complete);
    if(complete)assert(done.generation==request.generation && done.ticket==request.ticket &&
        done.result==result && ws63_service_tx_quiet(&sdus)==AUDIO_OK);
    else assert(ws63_service_tx_quiet(&sdus)==AUDIO_E_BUSY);
}
static void programmed(void)
{
    unsigned before=programs;produce_current_group();assert(programs==before+2);
    finish(1);route(1,AUDIO_E_TX_UNCONFIRMED,0);assert(stats().free==1);
    finish(0);route(0,AUDIO_E_TX_UNCONFIRMED,1);assert(stats().free==2);
}
static void no_accept(void)
{ no_debt();assert(ws63_service_tx_quiet(&sdus)==AUDIO_OK); }
static void single_start(void)
{
    start();retired_close();native_profile(1);live=present=1;clock_us=1000;counter=100;
    assert(ws63_native_tx_open(1,11,323)==AUDIO_OK);
    pair_depth_count=0;
    memset(ws63_test_em,0xa5,sizeof(ws63_test_em));request.geometry=(audio_iob_periodic_geometry){320,320};
    window.target.counter=99; /* BN1 permits odd native PDU identities. */
}
static void single_body(void)
{
    unsigned offset=u16(buffers[0]+4);audio_iob_periodic_frame f;
    assert(!(offset&3u) && ws63_test_em[offset-2u]==0xa5 && ws63_test_em[offset-1u]==0xa5);
    assert(audio_iob_periodic_frame_decode(ws63_test_em+offset,(size_t)request.length+3,&f)==AUDIO_OK &&
        f.segment==AUDIO_IOB_SEG_COMPLETE && !f.sdu_in_group && f.length==request.length);
    for(unsigned i=0;i<f.length;i++)assert(f.data[i]==(uint8_t)(i*37u+11u));
    assert(ws63_test_em[offset+3u+f.length]==0xa5);
}
static void single_programmed(void)
{
    unsigned before=programs;produce_current_group();assert(programs==before+1 && stats().inflight==1);
    finish(0);route(0,AUDIO_E_TX_UNCONFIRMED,1);assert(stats().free==2);
}
static void single(unsigned mode)
{
    single_start();
    if(mode==13) {
        assert(submit_sdu()==AUDIO_OK && stats().submitted==1 && stats().queued==1 && stats().free==1);
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
#ifdef WS63_AUDIO_PCM_INPUT_SINGLE_LOCK
        assert(pair_depth_count==8 && pair_depths[0]==0 && pair_depths[1]==0);
        for(unsigned i=2;i<pair_depth_count;i++)assert(pair_depths[i]==1);
#else
        assert(pair_depth_count==6 && pair_depths[0]==0);
        for(unsigned i=1;i<pair_depth_count;i++)assert(pair_depths[i]==1);
#endif
        ws63_native_tx_attempt attempt;
        assert(ws63_native_tx_attempt_read(1,11,21,101,&attempt)==AUDIO_OK && attempt.valid && attempt.flags==15 &&
            attempt.enter_us<=attempt.locked_us && attempt.eligible_us<=attempt.copied_us &&
            attempt.copied_us<=attempt.published_us && attempt.published_us<=attempt.unlock_us);
#ifdef WS63_AUDIO_PCM_INPUT_SINGLE_LOCK
        assert(attempt.input_enter_us<=attempt.enter_us && attempt.locked_us<=attempt.input_exit_us &&
            attempt.input_exit_us<=attempt.eligible_us);
#endif
#else
        assert(pair_depth_count==3);
        for(unsigned i=0;i<pair_depth_count;i++)assert(pair_depths[i]==1);
#endif
        memset(first,0xc3,sizeof(first));single_body();single_programmed();retired_close();
    } else if(mode==14) {
        const unsigned lengths[]={0,1,31,32,319,320};
        for(unsigned i=0;i<sizeof(lengths)/sizeof(lengths[0]);i++) {
            if(i)single_start();
            request.length=(uint16_t)lengths[i];
            if(!request.length)request.data=NULL;
            assert(submit_sdu()==AUDIO_OK);single_body();single_programmed();retired_close();
        }
    } else if(mode==15) {
        const ws63_native_tx_input input={.data=first,.ticket=101,.length=323,.prefix_length=3,.prefix={0,10,0}};
        const ws63_native_tx_pair_window saved=window;
        for(unsigned i=0;i<7;i++) {
            window=saved;ws63_native_tx_input value=input;
            const ws63_native_tx_input *p=&value;
            if(i==0)p=(void *)nodes[0];
            if(i==1)p=(void *)(UINTPTR_MAX-2u);
            if(i==2)value.data=ws63_test_em+512;
            if(i==3)value.prefix_length=4;
            if(i==4)value.data=(void *)(UINTPTR_MAX-2u);
            if(i==5)window.received_after_us=899;
            if(i==6)window.target.counter=(UINT64_C(1)<<39)-1u;
            memcpy(em_before,ws63_test_em,sizeof(em_before));
            assert(ws63_native_tx_submit_input_window(1,11,p,21,900,10000,&window)==AUDIO_E_ARGUMENT);
            no_accept();assert(!memcmp(em_before,ws63_test_em,sizeof(em_before)));
        }
        retired_close();
    } else if(mode==16) {
        for(unsigned cut=1000;cut<=1002;cut++) {
            if(cut!=1000)single_start();
            window.target.through_us=cut;pair_reads=0;pair_clock_count=3;
            for(unsigned n=0;n<3;n++)pair_clocks[n]=1000+n;
#ifdef WS63_AUDIO_PCM_INPUT_SINGLE_LOCK
            /* Wrapper entry/native entry/lock/freeze then unchanged acceptance
             * clocks: the time budget/rollback boundaries are not widened. */
            pair_clock_count=8;
            for(unsigned n=0;n<5;n++)pair_clocks[n]=1000;
            pair_clocks[5]=1001;pair_clocks[6]=pair_clocks[7]=1002;
#endif
            audio_result expected=cut==1002?AUDIO_OK:AUDIO_E_TIMEOUT;assert(submit_sdu()==expected);
            pair_reads=pair_clock_count=0;
            if(expected==AUDIO_OK){assert(ws63_native_tx_pause(1,11)==AUDIO_OK);route(0,AUDIO_E_CANCELLED,1);}
            else no_accept();
            retired_close();
        }
    } else if(mode==17) {
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
        copy_fail=1;assert(submit_sdu()==AUDIO_E_DATA);copy_fail=0;
#else
        mutate_clock=2;assert(submit_sdu()==AUDIO_E_SECURITY);mutate_clock=0;
#endif
        no_accept();retired_close();
    } else if(mode==18) {
        assert(submit_sdu()==AUDIO_OK);single_programmed();
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK && ws63_native_tx_resume(1,11)==AUDIO_OK);
        request.generation=22;request.ticket=78;request.generated_us=10900;request.deadline_us=20000;
        window=(ws63_native_tx_pair_window){.target={100,10500,12000,1},.received_before_us=10900,.received_after_us=10950};
        clock_us=11000;counter=101;assert(submit_sdu()==AUDIO_OK);single_programmed();retired_close();
    } else if(mode==19) {
        assert(submit_sdu()==AUDIO_OK);produce_current_group();assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
        live=present=0;assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
        finish(0);route(0,AUDIO_E_CANCELLED,1);retired_close();
        for(unsigned i=0;i<2;i++)assert(u16(buffers[i]+4)==allocated_original[i]);
    } else if(mode==20) {
        retired_close();live=present=1;native_profile(1);assert(ws63_native_tx_open(1,11,322)==AUDIO_OK);
        request.length=1;assert(submit_sdu()==AUDIO_E_UNSUPPORTED && !sdus.serial);no_accept();retired_close();
    } else {
#ifdef WS63_AUDIO_PCM_INPUT_SINGLE_LOCK
        for(unsigned boundary=1;boundary<=2;boundary++)for(unsigned i=0;i<5;i++) {
            if(boundary!=1 || i)single_start();
            handoff_mutation=i;handoff_unlocks=boundary;
            memcpy(em_before,ws63_test_em,sizeof(em_before));
            audio_result result=submit_sdu();assert(!handoff_unlocks);
            if(boundary==1) {
                audio_result expected=i==0?AUDIO_E_SECURITY:i==1?AUDIO_E_STALE:i==3?AUDIO_E_TIMEOUT:AUDIO_E_STATE;
                assert(result==expected);no_accept();assert(!memcmp(em_before,ws63_test_em,sizeof(em_before)));
            } else {
                /* First metadata restore is gone: this mutation now happens
                 * AFTER native acceptance. Preserve ownership, cancel QUEUED
                 * through the real owner, take once, then release metadata. */
                assert(result==AUDIO_OK && stats().submitted==1 && !programs);single_body();
                assert(ws63_native_tx_pause(1,11)==AUDIO_OK);route(0,AUDIO_E_CANCELLED,1);
                assert(stats().free==2 && stats().collected==1 && ws63_service_tx_quiet(&sdus)==AUDIO_OK);
            }
            retired_close();
        }
#else
        for(unsigned i=0;i<5;i++) {
            if(i)single_start();
            handoff_mutation=i;handoff_unlocks=2;
            memcpy(em_before,ws63_test_em,sizeof(em_before));
            audio_result expected=i==0?AUDIO_E_SECURITY:i==1?AUDIO_E_STALE:i==3?AUDIO_E_TIMEOUT:AUDIO_E_STATE;
            assert(submit_sdu()==expected && !handoff_unlocks);no_accept();
            assert(!memcmp(em_before,ws63_test_em,sizeof(em_before)));retired_close();
        }
#endif
    }
}
static void fifo_sdu(unsigned mode)
{
    if(mode==27)start();else single_start();
    request.window=NULL;
    if(mode==23) {
        request.window=&window;
        assert(ws63_service_tx_submit_periodic_fifo(&sdus,&request)==AUDIO_E_ARGUMENT);no_accept();
        request.window=NULL;assert(submit_sdu()==AUDIO_E_ARGUMENT);no_accept();
    } else if(mode==24) {
        request.data=ws63_test_em+512;
        assert(ws63_service_tx_submit_periodic_fifo(&sdus,&request)==AUDIO_E_ARGUMENT);no_accept();
        request.data=first;request.deadline_us=clock_us;
        assert(ws63_service_tx_submit_periodic_fifo(&sdus,&request)==AUDIO_E_TIMEOUT);no_accept();
    } else if(mode==26) {
        request.window=&window;assert(submit_sdu()==AUDIO_OK);produce_current_group();finish(0);route(0,AUDIO_E_TX_UNCONFIRMED,1);
        request.window=NULL;request.ticket++;request.part_ticket[0]++;
        assert(ws63_service_tx_submit_periodic_fifo(&sdus,&request)==AUDIO_E_STATE);
        assert(ws63_service_tx_quiet(&sdus)==AUDIO_OK && stats().free==2);
    } else {
        assert(ws63_service_tx_submit_periodic_fifo(&sdus,&request)==AUDIO_OK);
        if(mode==25) {
            assert(ws63_native_tx_pause(1,11)==AUDIO_OK);route(0,AUDIO_E_CANCELLED,1);assert(!programs);
        } else {
            memset(first,0xc3,sizeof(first));if(mode==27)check_body(320,0);else single_body();
            produce_current_group();
            if(mode==27){finish(1);route(1,AUDIO_E_TX_UNCONFIRMED,0);assert(stats().free==1);}
            finish(0);route(0,AUDIO_E_TX_UNCONFIRMED,1);
            assert(stats().free==2);
        }
    }
    retired_close();
}
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
/* Actual composition crosses the BODY3/nonaligned PCM boundary. Failure on
 * the second checked call may alter FREE bytes, never publish or owe credit. */
static void body_second_copy_failure(void)
{
    single_start();unsigned calls=copy_calls;copy_fail_call=calls+2u;
    memcpy(em_before,ws63_test_em,sizeof(em_before));
    assert(submit_sdu()==AUDIO_E_DATA && copy_calls==calls+2u);no_accept();
    unsigned offset=u16(buffers[0]+4);
    for(unsigned i=0;i<sizeof(em_before);i++)if(i<offset || i>=offset+323u)assert(ws63_test_em[i]==em_before[i]);
    copy_fail_call=0;
    assert(submit_sdu()==AUDIO_OK);single_programmed();
    retired_close();
    for(unsigned i=0;i<2;i++)assert(u16(buffers[i]+4)==allocated_original[i]);
}
#endif
#if defined(WS63_AUDIO_PCM_1440_POOL) && defined(WS63_AUDIO_PCM_SECURE)
/* One isolated SDU. No claim about acceptance of a stereo service, event
 * geometry, or Controller framing. Real native owner, fixture allocator. */
static void body_capacity(void)
{
    uint8_t pcm[1440];
    const audio_pcm_format f={48000,5000,1440,24,2,1,1};
    assert(audio_pcm_validate(&f)==AUDIO_E_UNSUPPORTED);
    assert(audio_pcm_generate_frame(&f,AUDIO_PCM_RAMP,0,240,pcm,sizeof(pcm))==AUDIO_OK);
    const audio_iob_periodic_layout layout={1,1,1,4};
    audio_iob_periodic_extent extent;
    assert(audio_iob_periodic_extent_get(1440,1447,&layout,&extent)==AUDIO_OK &&
        extent.body_bytes==1443 && extent.body_with_mic_bytes==1447 && extent.phy_data_bytes==1451);
    single_start();retired_close();
    g_em_gle_tx_buff_data_size=1532;
    request.geometry=extent.data;request.data=pcm;request.length=sizeof(pcm);
    for(uint16_t limit=1442;limit<=1443;limit++) {
        live=present=1;
        assert(ws63_native_tx_open(1,11,limit)==AUDIO_OK);
        ws63_native_tx_capacity cap;
        assert(ws63_native_tx_capacity_get(1,11,&cap)==AUDIO_OK && cap.free==2 &&
            cap.maximum_sdu==limit && cap.buffer_bytes==1528 && cap.buffer_bytes>=extent.phy_data_bytes);
        memcpy(em_before,ws63_test_em,sizeof(em_before));
        if(limit<extent.body_bytes) {
            assert(submit_sdu()==AUDIO_E_UNSUPPORTED && !memcmp(em_before,ws63_test_em,sizeof(em_before)));
            no_accept();
        } else {
            /* An available second credit does not authorize SDU #1 in
             * the same group. Refuse it before touching the native owner. */
            request.sdu_in_group=1;
            assert(submit_sdu()==AUDIO_E_UNSUPPORTED && !memcmp(em_before,ws63_test_em,sizeof(em_before)));
            no_accept();request.sdu_in_group=0;
            assert(submit_sdu()==AUDIO_OK);
            const unsigned at=u16(buffers[0]+4);
            audio_iob_periodic_frame decoded;
            assert(at==516 && audio_iob_periodic_frame_decode(ws63_test_em+at,extent.body_bytes,&decoded)==AUDIO_OK &&
                decoded.segment==AUDIO_IOB_SEG_COMPLETE && !decoded.sdu_in_group && decoded.length==sizeof(pcm) &&
                !memcmp(decoded.data,pcm,sizeof(pcm)));
            assert(!memcmp(em_before,ws63_test_em,at) && !memcmp(em_before+at+extent.body_bytes,
                ws63_test_em+at+extent.body_bytes,sizeof(em_before)-at-extent.body_bytes));
            single_programmed();assert(programmed_length==extent.body_bytes);
        }
        retired_close();
        for(unsigned i=0;i<2;i++)assert(u16(buffers[i]+4)==allocated_original[i]);
    }
}
#endif
#ifndef WS63_SDU_TEST_MAIN
#define WS63_SDU_TEST_MAIN main
#endif
int WS63_SDU_TEST_MAIN(int argc,char **argv)
{
    assert(argc==2);unsigned mode=(unsigned)strtoul(argv[1],NULL,10);
#if defined(WS63_AUDIO_PCM_1440_POOL) && defined(WS63_AUDIO_PCM_SECURE)
    if(mode==29){body_capacity();assert(!irq && !depth);return 0;}
#endif
    assert(mode<29);
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
    if(mode==28){body_second_copy_failure();assert(!irq && !depth);return 0;}
#endif
    if(mode>=22){assert(mode<=27);fifo_sdu(mode);assert(!irq && !depth);return 0;}
    if(mode>=13){single(mode);assert(!irq && !depth);return 0;}start();
    if(mode==0) {
        assert(submit_sdu()==AUDIO_OK);memset(first,0xc3,sizeof(first));check_body(320,0);programmed();retired_close();
    } else if(mode==1) {
        const unsigned lengths[]={0,1,159,160,161,319,320};
        for(unsigned o=0;o<2;o++)for(unsigned n=0;n<sizeof(lengths)/sizeof(lengths[0]);n++) {
            if(o || n)start();
            request.length=(uint16_t)lengths[n];request.sdu_in_group=(uint8_t)(o?31:0);
            if(!request.length)request.data=NULL;
            if(o){assert(submit_sdu()==AUDIO_E_UNSUPPORTED && !sdus.serial);no_accept();}
            else {assert(submit_sdu()==AUDIO_OK);check_body(lengths[n],0);programmed();}
            retired_close();
        }
    } else if(mode==2) {
        const ws63_native_tx_input original=inputs[1];
        for(unsigned n=0;n<5;n++) {
            inputs[1]=original;inputs[0].prefix_length=3;inputs[0].prefix[0]=0x42;
            if(n==0)inputs[1].prefix_length=4;
            if(n==1){inputs[1].prefix_length=3;inputs[1].length=2;}
            if(n==2){inputs[1].prefix_length=3;inputs[1].data=NULL;}
            if(n==3)inputs[1].data=ws63_test_em+900;
            if(n==4)inputs[1].data=(void *)(UINTPTR_MAX-2u);
            memcpy(em_before,ws63_test_em,sizeof(em_before));assert(pair()==AUDIO_E_ARGUMENT);no_accept();
            assert(!memcmp(em_before,ws63_test_em,sizeof(em_before)));
        }
        retired_close();
    } else if(mode==3) {
        for(unsigned cut=1000;cut<1003;cut++) {
            if(cut!=1000)start();
            window.target.through_us=cut;pair_reads=0;pair_clock_count=4;
            for(unsigned n=0;n<4;n++)pair_clocks[n]=1000u+n;
            assert(submit_sdu()==AUDIO_E_TIMEOUT);pair_reads=pair_clock_count=0;no_accept();retired_close();
        }
    } else if(mode==4) {
        const ws63_service_tx_sdu original=request;ws63_service_tx before=sdus;
        request.data=(void *)&sdus;assert(submit_sdu()==AUDIO_E_ARGUMENT);
        request=original;request.window=(void *)&sdus;assert(submit_sdu()==AUDIO_E_ARGUMENT);
        assert(ws63_service_tx_submit_periodic(&sdus,(void *)&sdus)==AUDIO_E_ARGUMENT &&
            !memcmp(&sdus,&before,sizeof(sdus)));no_accept();
        request=original;request.data=ws63_test_em+512;memcpy(em_before,ws63_test_em,sizeof(em_before));
        assert(submit_sdu()==AUDIO_E_ARGUMENT && !memcmp(em_before,ws63_test_em,sizeof(em_before)));no_accept();retired_close();
    } else if(mode==5) {
        irq=1;assert(submit_sdu()==AUDIO_E_CONTEXT);irq=0;tid=99;assert(submit_sdu()==AUDIO_E_CONTEXT);tid=15;
        request.parent=12;assert(submit_sdu()==AUDIO_E_STALE);request.parent=11;
        assert(!sdus.serial);no_accept();
#ifdef WS63_AUDIO_PCM_SECURE
        pair_security=AUDIO_E_SECURITY;
#else
        mic=1;
#endif
        assert(submit_sdu()==AUDIO_E_SECURITY);no_accept();retired_close();
    } else if(mode==6) {
        sdus.serial=UINT32_MAX;assert(submit_sdu()==AUDIO_E_RESOURCE);no_accept();sdus.serial=0;
        assert(submit_sdu()==AUDIO_OK && submit_sdu()==AUDIO_E_NO_CREDIT);
        produce_current_group();finish(0);route(0,AUDIO_E_TX_UNCONFIRMED,0);
        assert(submit_sdu()==AUDIO_E_NO_CREDIT && stats().free==1);
        finish(1);route(1,AUDIO_E_TX_UNCONFIRMED,1);retired_close();
    } else if(mode==7) {
        assert(submit_sdu()==AUDIO_OK && ws63_native_tx_pause(1,11)==AUDIO_OK);
        route(0,AUDIO_E_CANCELLED,0);route(1,AUDIO_E_CANCELLED,1);assert(!programs);retired_close();
    } else if(mode==8) {
        assert(submit_sdu()==AUDIO_OK);produce_current_group();
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK);live=present=0;
        assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);finish(1);route(1,AUDIO_E_CANCELLED,0);
        assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);finish(0);route(0,AUDIO_E_CANCELLED,1);retired_close();
    } else if(mode==9) {
        retired_close();live=present=1;native_profile(2);assert(ws63_native_tx_open(1,11,162)==AUDIO_OK);
        request.length=1;assert(submit_sdu()==AUDIO_E_UNSUPPORTED && !sdus.serial);no_accept();retired_close();
    } else if(mode==10) {
        const ws63_service_tx_sdu original=request;
        for(unsigned n=0;n<6;n++) {
            request=original;if(n==0)request.geometry.max_fragment_data_bytes=320;
            if(n==1)request.length=321;
            if(n==2)request.sdu_in_group=32;
            if(n==3)request.window=NULL;
            if(n==4)request.part_ticket[1]=101;
            if(n==5){request.geometry=(audio_iob_periodic_geometry){4094,2047};request.length=1;}
            audio_result expected=(n==0 || n==5)?AUDIO_E_UNSUPPORTED:AUDIO_E_ARGUMENT;
            assert(submit_sdu()==expected && !sdus.serial);no_accept();
        }
        retired_close();
    } else if(mode==11) {
        assert(submit_sdu()==AUDIO_OK);programmed();
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK && ws63_native_tx_resume(1,11)==AUDIO_OK);
        request.generation=22;request.ticket=78;request.generated_us=10900;request.deadline_us=20000;
        window=(ws63_native_tx_pair_window){.target={100,10500,12000,1},.received_before_us=10900,.received_after_us=10950};
        clock_us=11000;counter=102;assert(submit_sdu()==AUDIO_OK);programmed();retired_close();
    } else {
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
        fail_second_copy=1;assert(submit_sdu()==AUDIO_E_DATA);fail_second_copy=0;
#else
        mutate_clock=2;assert(submit_sdu()==AUDIO_E_SECURITY);mutate_clock=0;
#endif
        no_accept();retired_close();
    }
    assert(!irq && !depth);return 0;
}
