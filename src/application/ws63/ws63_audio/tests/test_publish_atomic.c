/* Actual service/native C; allocator, clock, MIC query and native ISR/retirement
 * are fixtures. Pending action runs only at a REAL outer restore in fixture. */
#define WS63_SDU_TEST_MAIN unused_service_sdu_main
#include "test_service_sdu.c"
#undef WS63_SDU_TEST_MAIN
static void cancelled(uint32_t native_ticket)
{
    ws63_native_tx_result value;ws63_service_tx_completion done;
    assert(ws63_native_tx_take(1,11,&value)==AUDIO_OK && value.ticket==native_ticket && value.result==AUDIO_E_CANCELLED);
    assert(ws63_service_tx_collected(&sdus,&value,&done)==AUDIO_OK && done.ready && done.result==AUDIO_E_CANCELLED);
}
int main(int argc,char **argv)
{
    assert(argc==2);unsigned mode=(unsigned)strtoul(argv[1],NULL,10);assert(mode<14);
    single_start();handoff_unlocks=0;pair_depth_count=pair_reads=0;
    if(mode==0) {
        assert(submit_sdu()==AUDIO_OK && sdus.publication.calls==1 && !sdus.publication.invalid);
        assert(pair_depth_count==5);for(unsigned i=0;i<5;i++)assert(pair_depths[i]>=1);
        single_body();single_programmed();
    } else if(mode==1 || mode==2) {
        handoff_unlocks=1;handoff_mutation=mode==1?3u:0u;
        assert(submit_sdu()==AUDIO_OK && !handoff_unlocks && stats().queued==1);
        if(mode==1)assert(clock_us==2001);else assert(pair_security==AUDIO_E_SECURITY);
        /* The pending action observes AFTER native/metadata acceptance. No
         * retroactive zero-accept rollback; only normal safe cancellation. */
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK);cancelled(101);
        pair_security=AUDIO_OK;
    } else if(mode==3) {
        request.geometry=(audio_iob_periodic_geometry){320,319};
        assert(submit_sdu()==AUDIO_E_UNSUPPORTED && !sdus.publication.calls);no_accept();
    } else if(mode==4 || mode==5 || mode==6) {
        memcpy(em_before,ws63_test_em,sizeof(em_before));
        if(mode==4)pair_security=AUDIO_E_SECURITY;
        if(mode==5)env[353]=2;
        if(mode==6)clock_us=2001;
        assert(submit_sdu()==(mode==4?AUDIO_E_SECURITY:mode==5?AUDIO_E_STALE:AUDIO_E_TIMEOUT));
        no_accept();assert(!memcmp(em_before,ws63_test_em,sizeof(em_before)));
        pair_security=AUDIO_OK;env[353]=1;
    } else if(mode==7) {
        pair_clock_count=5;for(unsigned i=0;i<5;i++)pair_clocks[i]=1000;pair_clocks[4]=1600;
        assert(submit_sdu()==AUDIO_OK && sdus.publication.maximum_us==600 && sdus.publication.over_gate==1);
        pair_clock_count=0;clock_us=1000;single_programmed();
    } else if(mode==8 || mode==9) {
        pair_clock_count=5;for(unsigned i=0;i<5;i++)pair_clocks[i]=1000;
        pair_clocks[mode==8?2:3]=2001;
        for(unsigned i=mode==8?3u:4u;i<5;i++)pair_clocks[i]=2001;
        assert(submit_sdu()==AUDIO_E_TIMEOUT);no_accept();pair_clock_count=0;
    } else if(mode==10) {
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
        unsigned calls=copy_calls;copy_fail_call=calls+2u;
        assert(submit_sdu()==AUDIO_E_DATA && copy_calls==calls+2u);no_accept();copy_fail_call=0;
#else
        request.data=ws63_test_em+600;
        assert(submit_sdu()==AUDIO_E_ARGUMENT);no_accept();
#endif
    } else if(mode==11) {
        irq=1;assert(submit_sdu()==AUDIO_E_CONTEXT && !sdus.publication.calls);irq=0;no_accept();
        tid=99;assert(submit_sdu()==AUDIO_E_CONTEXT && !sdus.publication.calls);tid=15;no_accept();
    } else if(mode==12) {
        request.window=NULL;
        assert(ws63_service_tx_submit_periodic_fifo(&sdus,&request)==AUDIO_E_UNSUPPORTED && !sdus.publication.calls);no_accept();
    } else {
        assert(submit_sdu()==AUDIO_OK);assert(ws63_native_tx_pause(1,11)==AUDIO_OK);cancelled(101);
        assert(ws63_native_tx_resume(1,11)==AUDIO_OK);request.ticket++;request.part_ticket[0]=102;
        assert(submit_sdu()==AUDIO_OK && sdus.publication.calls==2);
        produce_current_group();finish(0);
        ws63_native_tx_result value;ws63_service_tx_completion done;
        assert(ws63_native_tx_take(1,11,&value)==AUDIO_OK && value.ticket==102 && value.result==AUDIO_E_TX_UNCONFIRMED);
        assert(ws63_service_tx_collected(&sdus,&value,&done)==AUDIO_OK && done.ready && done.result==AUDIO_E_TX_UNCONFIRMED);
    }
    assert(!depth && !irq);retired_close();
    puts("Actual C publication transaction: IRQ restore, standard BODY, guards, zero debt rollback and safe retirement; clocks/Controller execution remain fixtures.");
}
