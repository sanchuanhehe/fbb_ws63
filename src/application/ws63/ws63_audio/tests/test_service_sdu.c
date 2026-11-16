/* Actual service SDU/view/native owner/retirement C. Native allocation,
 * clock/constructor/return are fixtures; no board framing mode is selected. */
#define WS63_PAIR_TEST_MAIN original_pair_models
#define WS63_PAIR_DYNAMIC_PAYLOAD 1
#include "test_native_tx_pair.c"
#include "ws63_service_tx.h"
static ws63_service_tx sdus;
static ws63_service_tx_sdu request;
static ws63_native_tx_pair_window window;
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
int main(int argc,char **argv)
{
    assert(argc==2);unsigned mode=(unsigned)strtoul(argv[1],NULL,10);assert(mode<13);start();
    if(mode==0) {
        assert(submit_sdu()==AUDIO_OK);memset(first,0xc3,sizeof(first));check_body(320,0);programmed();retired_close();
    } else if(mode==1) {
        const unsigned lengths[]={0,1,159,160,161,319,320};
        for(unsigned o=0;o<2;o++)for(unsigned n=0;n<sizeof(lengths)/sizeof(lengths[0]);n++) {
            if(o || n)start();request.length=(uint16_t)lengths[n];request.sdu_in_group=(uint8_t)(o?31:0);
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
            if(cut!=1000)start();window.target.through_us=cut;pair_reads=0;pair_clock_count=4;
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
            if(n==1)request.length=321;if(n==2)request.sdu_in_group=32;if(n==3)request.window=NULL;
            if(n==4)request.part_ticket[1]=101;if(n==5){request.geometry=(audio_iob_periodic_geometry){4094,2047};request.length=1;}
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
