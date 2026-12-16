/* Real PCM generator, core, native work slot and deadline code. Kernel,
 * bridge→Host dispatch, completion and time are deterministic fixtures. */
#define main retained_idle_guard
#include "test_native_idle_timeout.c"
#undef main
#define main retained_core
#include "test_audio.c"
#undef main
#include "audio_pcm_source.h"

enum { QUIET, PRODUCE, CANCEL, LOST_INSTANCE, FOREIGN, IRQ_SUBMIT, RX, SOURCE, PREPARE, RETIRE, CONTROL, STOP };
static fixture stream;
static uint8_t memory[AUDIO_MAX_SDU];
static audio_pcm_source source;
static uint32_t lease;
static unsigned mode,submits,unnecessary;
static int next_fsm;
static void from_core(void *context)
{
    notify_submit(context);
    assert(ws63_native_work_producer_owned());
    ws63_native_work_notify_submission();
}
static void produce_submission(void *unused)
{
    (void)unused;
    assert(ws63_native_work_producer_owned());
    if(!mode)return;
    if(mode==IRQ_SUBMIT) {
        unsigned errors=work.stats.context_errors,signals=work.stats.signals;
        uint32_t dirty=work.dirty;
        in_irq=1;ws63_native_work_notify_submission();in_irq=0;
        assert(work.stats.context_errors==errors+1 && work.stats.signals==signals);
        assert(work.dirty==dirty && !wake.bits);
        return;
    } else if(mode==FOREIGN) {
        task_id=9;ws63_native_work_notify_submission();task_id=1;
    } else {
        audio_pcm_source_record out={0};
        assert(audio_pcm_source_poll_observed(&source,lease,stream.time,&out)==AUDIO_OK);
        assert(out.index==submits && out.ticket && out.submit_called && out.generated);
        ++submits;
    }
    uint32_t reasons=0;
    assert(ws63_native_work_producer_reasons(&reasons)==AUDIO_OK && (reasons&2u));
    if(mode==RX){in_irq=1;ws63_native_work_notify_receive();in_irq=0;}
    if(mode==SOURCE){in_irq=1;ws63_native_work_notify_deadline();in_irq=0;}
    if(mode==RETIRE){in_irq=1;ws63_native_work_notify();in_irq=0;}
    if(mode==CONTROL)ws63_native_work_notify_control();
    if(mode==LOST_INSTANCE)g_gle_fsminst=&next_fsm;
    if(mode==STOP)assert(ws63_native_work_stop()==AUDIO_E_BUSY);
}
static void collect_submission(void *unused)
{
    (void)unused;assert(task_id==7 && !in_irq && !lock_depth);
    assert(ws63_native_work_receive_drained()==AUDIO_OK);
    if(!stream.core.stats.tx_used)return;
    assert(stream.core.stats.credits==1 && stream.core.stats.tx_used==1);
    assert(audio_backend_poll_tx(&stream.core,stream.core.generation)==AUDIO_OK);
    size_t mismatch=0;
    assert(audio_pcm_verify_frame(&stream.core.format,AUDIO_PCM_RAMP,0,0x2000u+160u*(submits-1u),
        stream.copied,320,&mismatch)==AUDIO_OK);
    assert(audio_backend_tx_done(&stream.core,stream.core.generation,stream.last_ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    /* Model an active radio through the real ingress and callback. Preserve
     * the 1s no-RX watchdog even during the later cancellation tests. */
    assert(receive_frame(&stream,(uint16_t)(submits-1u),stream.copied,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(audio_poll(&stream.core)==AUDIO_OK && stream.received==submits && !stream.zeros);
    assert(stream.core.stats.credits==2 && !stream.core.stats.tx_used && stream.sent==submits);
    assert(stream.last_sent_result==AUDIO_E_TX_UNCONFIRMED);
}
static unsigned preparations;
static audio_result fresh_preparation(uint32_t generation,uint64_t due)
{
    assert(!in_irq && !lock_depth && task_id==1 && due==test_now && generation==test_stream);
    ++preparations;return AUDIO_OK;
}
static void install(void)
{
    assert(ws63_native_work_configure(collect_submission,NULL)==AUDIO_OK);
    assert(ws63_native_work_set_producer(produce_submission,NULL)==AUDIO_OK);
    assert(ws63_native_work_set_source_prepare(fresh_preparation)==AUDIO_OK);
    assert(ws63_native_work_signal_enable()==AUDIO_OK);
    mode=QUIET;assert(ws63_native_work_kick()==AUDIO_OK);finish();
}
static void one(unsigned kind)
{
    mode=kind;assert(ws63_native_work_kick()==AUDIO_OK && queued_run);
    if(kind==PREPARE) {
        /* A new timer IRQ after enqueue still wakes the available preparer. */
        in_irq=1;
        ws63_native_work_observe_deadline(test_stream,7,test_now,test_now,1);
        ws63_native_work_notify_deadline();
        in_irq=0;
        assert(work.prepare_due==test_now);
    }
    if(kind==IRQ_SUBMIT) {
        assert(!wake.bits);
    } else if(kind==PRODUCE || kind==CANCEL) {
#ifdef WS63_AUDIO_PCM_RELAY_SUBMIT_DEFER
        /* The relay will sleep here unless another legitimate event occurs. */
        assert(!wake.bits);
#else
        assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick_notified()==AUDIO_E_BUSY);
        ++unnecessary;
#endif
    } else {
        assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick_notified()==AUDIO_E_BUSY);
    }
    if(kind==CANCEL) {
        test_fn cancelled=queued_cancel,old=queued_run;void *token=queued_argument;
        task_id=7;queued_run=NULL;cancelled(&native_fsm,0,token);task_id=1;
        mode=QUIET;
        assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick_notified()==AUDIO_OK);
        task_id=7;old(&native_fsm,0,token);cancelled(&native_fsm,0,token);task_id=1;
        assert(work.pending && queued_run && stream.core.stats.tx_used==1);
    }
    finish();
    if(kind==PREPARE)assert(preparations==1 && !work.prepare_due);
    if(kind==SOURCE || kind==PREPARE) {
        assert(work.dirty==4u);
        mode=QUIET;assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick_notified()==AUDIO_OK);finish();
    }
    assert(!work.pending && !work.dirty && !wake.bits);
    if(kind!=FOREIGN && kind!=IRQ_SUBMIT)stream.time+=10000;
}
int main(void)
{
    init(&stream,2);start(&stream,10000);stream.core.backend.notify_submit=from_core;
    audio_stream_handle tx,rx;assert(audio_get_streams(&stream.core,&tx,&rx)==AUDIO_OK);
    assert(audio_pcm_source_init(&source,&stream.core,memory,sizeof(memory))==AUDIO_OK);
    audio_pcm_source_config p={.stream=tx,.format=audio_pcm_16k(10000),
        .origin_us=stream.time,.end_us=stream.time+3000000u,.first_sample=0x2000,.pattern=AUDIO_PCM_RAMP};
    assert(audio_pcm_source_start(&source,&p,&lease)==AUDIO_OK);install();
    for(unsigned i=0;i<100;i++)one(PRODUCE);
    assert(stream.submit_wakes==100 && stream.sent==100 && work.stats.submit_signals==100);
    assert(post_count==101 && work.stats.wakes==unnecessary && work.stats.coalesced==unnecessary);
    assert(stream.received==100 && stream.consumed==94 && !stream.zeros);
    assert(!work.stats.context_errors && !work.stats.signal_errors);
    printf("100x320B simulated: submitted=%u completed_unconfirmed=%u posts=%u wakes=%u coalesced=%u unnecessary=%u\n",
        stream.submit_wakes,stream.sent,post_count,work.stats.wakes,work.stats.coalesced,unnecessary);
    one(CANCEL);one(FOREIGN);one(IRQ_SUBMIT);one(RX);one(SOURCE);one(PREPARE);one(RETIRE);one(CONTROL);
    /* A producer or queued callback losing the FSM cannot strand SUBMIT. */
    for(unsigned after=0;after<2;++after) {
        mode=after?PRODUCE:LOST_INSTANCE;
        if(after) {
            assert(ws63_native_work_kick()==AUDIO_OK);
            g_gle_fsminst=&next_fsm;finish();
        } else assert(ws63_native_work_kick()==AUDIO_E_STATE);
        assert(!work.pending && !queued_run && (work.dirty&2u));
        g_gle_fsminst=&native_fsm;mode=QUIET;
        assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick_notified()==AUDIO_OK);
        finish();stream.time+=10000;
    }
    assert(!work.pending && !work.dirty && !wake.bits);
#ifdef WS63_AUDIO_PCM_RELAY_SUBMIT_DEFER
    assert(work.stats.relay_submit_deferred==submits && work.stats.relay_submit_restored==2 && !unnecessary);
#else
    assert(unnecessary==101);
#endif
    mode=STOP;assert(ws63_native_work_kick()==AUDIO_E_STATE && !work.pending && !work.dirty);
    assert(ws63_native_work_stop()==AUDIO_OK && !queued_run);
    assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK);
    op(&stream,AUDIO_STOP,NULL);op(&stream,AUDIO_RELEASE,NULL);
    assert(!stream.core.stats.tx_used && stream.sent==submits);
    puts("cancel/late, foreign task, RX/deadline/TX/control, FSM loss, STOP and credit tests passed");
    return 0;
}
