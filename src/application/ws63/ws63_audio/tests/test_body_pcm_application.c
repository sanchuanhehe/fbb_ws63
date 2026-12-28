/* Actual endpoint/generator/public core/channel/timing/BODY/reassembly/sink.
 * REAL_NATIVE_RX adds the production raw RX FIFO and STOP fence. Controller,
 * peer, TX, clock, timer, retirement and security remain boundary fixtures. */
#define WS63_TEST_APPLICATION_OUTPUT 1
#define WS63_TEST_TWO_NATIVE_CREDITS 1
#define main retained_body_channel_main
#include "test_body_periodic_channel.c"
#undef main
#include "audio_pcm_endpoint.h"
#include "ws63_platform.h"
#include "ws63_native_deadline.h"
#include "ws63_native_work.h"
#include "ws63_control_journal.h"
static uint64_t timer_due;
static uint32_t timer_generation;
static unsigned timer_active;
static uint64_t application_origin,application_group;
static unsigned stopped_ack,source_scopes,source_marks,source_stream_marks;
#ifndef WS63_TEST_REAL_NATIVE_RX
static ws63_native_rx last_native_rx;
#endif
audio_result ws63_native_work_source_scope(uint32_t p,uint32_t g,uint32_t budget)
{assert(p==owner.generation && g==core.generation && budget==3000 && !irq);++source_scopes;source_stream_marks=0;return AUDIO_OK;}
audio_result ws63_native_work_source_mark(uint32_t p,uint32_t g,uint32_t index,uint32_t ticket,
    uint64_t due,uint64_t generated,audio_result result)
{assert(p==owner.generation && g==core.generation && index==source_stream_marks && ticket && due<=generated && result==AUDIO_OK && !irq);++source_marks;++source_stream_marks;return AUDIO_OK;}
static void refresh_clock(void)
{
    uint64_t wrap=(uint64_t)(AUDIO_RADIO_MASK+1u)*125u;
    uint64_t remote=((uint64_t)(channel.native.wire.instant+400u)*125u+now+wrap-group5_begin)%wrap;
    uint32_t start=(channel.native.wire.instant+400u)&AUDIO_RADIO_MASK;
    /* Model a new parent event every10ms. Re-stamping the initial tick with
     * a recent observed_us exceeded the real1s unprojection bound on restart.
     * This is synthetic reference renewal, not a measured clock guarantee. */
    int64_t elapsed=(int64_t)now-(int64_t)group5_begin;
    int64_t parent_event=elapsed/10000;if(elapsed%10000<0)--parent_event;
    uint32_t reference=(uint32_t)((int64_t)start+parent_event*80)&AUDIO_RADIO_MASK;
    uint64_t reference_us=(uint64_t)((int64_t)group5_begin+parent_event*10000);
    rx_task_result=AUDIO_OK;rx_task_sample=(audio_radio_task_sample){
        .reference={.generation=owner.generation,.sequence=(uint32_t)(100+parent_event),.remote_tick=reference,.local_tick=reference,
            .interval_ticks=80,.observed_us=reference_us,.role=(uint8_t)role_now},
        .local_tick=(uint32_t)(remote/125u),.remote={(uint32_t)(remote/125u),0},
        .before_us=now,.after_us=now};
}
static audio_result endpoint_request(void *u,audio_operation op,uint32_t gen,uint32_t token,const audio_pcm_format *format)
{
    (void)u;(void)format;
    if(op==AUDIO_START) {
        const audio_callbacks cb={.receive=media_rx,.sent=media_sent};
        assert(ws63_service_channel_media_context(&channel,gen,&cb,&core)==AUDIO_OK);
        uint8_t start[]={AUDIO_AS_START,1,2},answer[6];uint16_t n=sizeof(answer);
        assert(!audio_as_owner_method(&owner,owner.generation,17,0,start,sizeof(start),answer,&n) && !answer[3]);
        assert(ws63_service_channel_poll(&channel)==AUDIO_OK && ws63_service_channel_source_start(&channel,gen)==AUDIO_OK);
    }
    if(op==AUDIO_RELEASE) {
        method(&owner,AUDIO_AS_RELEASE,0);assert(ws63_service_channel_poll(&channel)==AUDIO_E_BUSY);
        retired=1;assert(ws63_service_channel_poll(&channel)==AUDIO_OK && !channel.ready && !tx_live);
    }
    return request(u,op,gen,token,format);
}
audio_result audio_ws63_host_ready(uint32_t parent_generation)
{return parent_generation==owner.generation && core.state==AUDIO_DISCONNECTED?AUDIO_OK:AUDIO_E_STALE;}
audio_result audio_ws63_host_rearm(uint32_t parent_generation)
{(void)parent_generation;return AUDIO_E_UNSUPPORTED;}
audio_result audio_ws63_host_source_origin(uint32_t gen,uint64_t *origin,uint64_t *producer)
{
    if(gen!=core.generation)return AUDIO_E_STALE;
    audio_result r=ws63_service_timing_origin(&channel.timing,0,3,owner.generation,&channel.native.wire,!role_now,
        channel.native.origin_group,origin,producer);if(r==AUDIO_OK){application_origin=*origin;application_group=channel.timing.choice.counter;}return r;
}
audio_result audio_ws63_host_next_receive(uint32_t gen,uint64_t *due)
{return ws63_service_channel_next_delivery(&channel,gen,due);}
audio_result audio_ws63_host_collect_retired(uint32_t gen,audio_source_credit_observation *out)
{
    assert(gen==core.generation && out && !irq);
    *out=(audio_source_credit_observation){.before=core.stats.credits,.after=core.stats.credits};
    if(out->before)return AUDIO_OK;
    out->checked=1;audio_result r=ws63_service_channel_collect_tx(&channel,gen,&out->native_collected);
    if(r==AUDIO_OK)r=audio_poll(&core);
    out->after=core.stats.credits;return r;
}
audio_result ws63_native_deadline_begin(uint32_t gen)
{assert(gen && !irq);timer_generation=gen;timer_active=1;return AUDIO_OK;}
audio_result ws63_native_deadline_at(uint32_t gen,uint64_t due)
{assert(timer_active && gen==timer_generation);timer_due=due;return AUDIO_OK;}
audio_result ws63_native_deadline_ensure(uint32_t gen)
{return timer_active?(gen==timer_generation?AUDIO_OK:AUDIO_E_STALE):ws63_native_deadline_begin(gen);}
audio_result ws63_native_deadline_cancel(void){timer_active=0;return AUDIO_OK;}
audio_result ws63_native_deadline_quiescent(void){return timer_active?AUDIO_E_BUSY:AUDIO_OK;}
void ws63_native_deadline_get_stats(ws63_native_deadline_stats *s)
{memset(s,0,sizeof(*s));s->active=timer_active;}
audio_result ws63_host_stack_checkpoint(unsigned phase,unsigned point)
{assert(phase<10 && point<2 && !irq);return AUDIO_OK;}
audio_result audio_service_session_media_quiescent(uint32_t parent_generation)
{return parent_generation==owner.generation && !channel.ready && !tx_live && !tx_inflight && !channel.rx.stats.used?AUDIO_OK:AUDIO_E_BUSY;}
audio_result audio_service_session_reports_ready(uint32_t parent_generation)
{return audio_service_session_media_quiescent(parent_generation);}
audio_result audio_service_session_reports_flush(uint32_t parent_generation)
{return audio_service_session_media_quiescent(parent_generation);}
audio_result audio_service_session_fault_reports_ready(uint32_t parent_generation)
{(void)parent_generation;return AUDIO_E_BUSY;}
audio_result audio_service_session_fault_reports_flush(uint32_t parent_generation)
{(void)parent_generation;return AUDIO_E_BUSY;}
#ifdef WS63_AUDIO_PCM_BODY_RESTART
/* Device-boundary checkpoint/counters remain fixtures; the task checkpoint,
 * fresh security checks, real FIFO, service channel and endpoint are actual C. */
audio_result ws63_native_tx_checkpoint_get(uint16_t h,uint32_t g,ws63_native_tx_checkpoint *out)
{
    assert(h==3 && g==owner.generation && !irq && !tx_inflight && !tx_done);
    *out=(ws63_native_tx_checkpoint){.generation=g,.handle=h,
        .submitted=(uint32_t)core.stats.submitted,.programmed=(uint32_t)core.stats.submitted,
        .collected=(uint32_t)core.stats.submitted,.descriptor_base=core.stats.submitted?core.stats.submitted+1u:0,.wire_base=core.stats.submitted,
        .have_counter=(uint8_t)(core.stats.submitted!=0),.counter_used=(uint8_t)(core.stats.submitted!=0),.index={0,1},.offset={516,844},.free=2,.paused=(uint8_t)tx_paused};
    return AUDIO_OK;
}
audio_result audio_service_session_pcm_retained(uint32_t g,int stopped,ws63_retained_stream_observation *out)
{return ws63_service_channel_retained(&channel,g,stopped,out);}
audio_result audio_service_session_pcm_stopped(uint32_t g,ws63_stopped_stream_observation *out)
{return ws63_service_channel_stopped(&channel,g,out);}
#endif
static void drive_stream(unsigned node,unsigned stream_index)
{
    stopped_ack=0;
    uint64_t prior_submitted=core.stats.submitted;
    uint64_t prior_delivered=core.stats.rx_delivered,prior_consumed=core.stats.consumed;
    unsigned prior_stopped=channel.rx_stopped;
#ifdef WS63_TEST_BODY_CANCEL
    uint64_t prior_cancel=core.stats.rx_cancel_after;
#endif
#ifdef WS63_TEST_REAL_NATIVE_RX
    ws63_native_rx_custody native_before;
    assert(ws63_native_iob_rx_custody_read(&native_before)==AUDIO_OK);
#endif
    const uint64_t first_group=application_group;
    const uint64_t origin=application_origin;unsigned generated=0,completed=0;
    uint32_t tickets[100]={0};unsigned turns=0;
    while(!stopped_ack || core.state!=AUDIO_READY) {
        assert(++turns<2048 && !core.backend_fault && generated<=100 && completed<=generated);
        uint64_t next=UINT64_MAX,source_due=origin+(uint64_t)generated*10000u;
        if(core.state==AUDIO_STREAMING && source_due<next)next=source_due;
        uint64_t native_due=group5_begin+(first_group-5u+(uint64_t)completed)*10000u+5750u;
        if(completed<generated && native_due<next)next=native_due;
        uint64_t delivery=0,playout=0;
        if(ws63_service_channel_next_delivery(&channel,core.generation,&delivery)==AUDIO_OK && delivery<next)next=delivery;
        if(audio_backend_next_playout(&core,core.generation,&playout)==AUDIO_OK && playout<next)next=playout;
        if(next==UINT64_MAX)next=now+1u;
        assert(next>=now && next<origin+1200000u);now=next;refresh_clock();
        if(core.state==AUDIO_STREAMING && now==source_due) {
            if(generated<100) {
                current_group=first_group+generated;assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
                if(core.stats.submitted!=prior_submitted+generated+1u || submitted.target.counter!=current_group || owned_body[2])
                    fprintf(stderr,"MODEL submit mismatch generated=%u submitted=%llu group=%llu target=%llu now=%llu origin=%llu timing_attempts=%u rejected=%u fault=%d\n",generated,
                        (unsigned long long)core.stats.submitted,(unsigned long long)current_group,(unsigned long long)submitted.target.counter,
                        (unsigned long long)now,(unsigned long long)origin,channel.timing.tx_attempts,channel.timing.tx_rejected,channel.fault);
                assert(core.stats.submitted==prior_submitted+generated+1u && submitted.target.counter==current_group && owned_body[2]==0);
                uint8_t expected[320];assert(audio_pcm_generate_frame(&core.format,AUDIO_PCM_RAMP,0,
                    (node==1?0x1001u:0x8002u)+(uint64_t)stream_index*4u+(uint64_t)generated*160u,expected,sizeof(expected))==AUDIO_OK);
                assert(!memcmp(owned_body+3,expected,320));tickets[generated]=tx_ticket;++generated;
            } else {
                /* Finite source stop at its actual configured1s deadline.
                 * Node2 models a normal peer-initiated public STOP. */
                if(node==1)assert(audio_pcm_endpoint_poll()==0);else assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
            }
        }
        if(completed<generated && now==native_due) {
            assert(tx_inflight>0);--tx_inflight;
            test_returns[0]=(ws63_native_tx_result){.generation=owner.generation,.source_generation=core.generation,
                .ticket=tickets[completed],.length=323,.result=AUDIO_E_TX_UNCONFIRMED,.wire_counter=first_group+completed,
                .targeted=1,.target_wire_counter=first_group+completed,.generated_valid=1};test_return_count=1;test_return_cursor=0;
            uint8_t peer[320];assert(audio_pcm_generate_frame(&core.format,AUDIO_PCM_RAMP,0,
                (node==1?0x8002u:0x1001u)+(uint64_t)stream_index*4u+(uint64_t)completed*160u,peer,sizeof(peer))==AUDIO_OK);
            ws63_native_rx input={.generation=owner.generation,.handle=3,.stream_epoch=rx_epoch,.metadata_valid=1,.status=0x8000,
                .length=323,.native_base=first_group+completed,.native_event=(uint16_t)(first_group+completed),.group_counter=(uint16_t)(first_group+completed)};
            const audio_iob_periodic_geometry geometry={320,320};size_t encoded=0;
            assert(audio_iob_periodic_sdu_encode(&geometry,0,0,peer,sizeof(peer),input.payload,sizeof(input.payload),&encoded)==AUDIO_OK && encoded==323);
#ifdef WS63_TEST_RX_PROJECTION_REJECT
            if(!stream_index && completed==6u) {
                /* After four diagnostic samples, a fresh formal clock failure
                 * must still reject the actual FIFO record. Restoring the
                 * fixture and injecting the same PDU is not RF retry proof. */
                const uint32_t attempts=channel.rx_identity.projection_attempts;
                const uint32_t errors=channel.rx_identity.projection_failures;
                const uint64_t accepted=core.stats.rx_accepted;
                assert(channel.rx_identity.diagnostic_attempts==4 && rx_clock_calls==4);
                rx_task_result=AUDIO_E_DATA;
                model_rx_feed(input.payload,input.native_base,input.native_event,input.air_control);
                assert(ws63_service_channel_poll(&channel)==AUDIO_OK && core.stats.rx_accepted==accepted &&
                    channel.rx_identity.projection_attempts==attempts+1u &&
                    channel.rx_identity.projection_failures==errors+1u && rx_clock_calls==4);
                rx_task_result=AUDIO_OK;
            }
#endif
#ifdef WS63_TEST_REAL_NATIVE_RX
            /* Generation/epoch in this encoding scratch are not injected.
             * The actual binding captures them from the real FIFO owner. */
            model_rx_feed(input.payload,input.native_base,input.native_event,input.air_control);
#else
            native_rx(&input,native_user);last_native_rx=input;
#endif
            ++completed;
        }
        audio_result polled=ws63_service_channel_poll(&channel);assert(polled==AUDIO_OK || polled==AUDIO_E_BUSY);
        if(core.state==AUDIO_STOPPING && !stopped_ack && channel.ready && tx_paused && !tx_inflight &&
            ws63_service_tx_quiet(&channel.tx_sdus)==AUDIO_OK) {
            assert(audio_backend_complete(&core,stop_gen,stop_token,AUDIO_OK)==AUDIO_OK);stopped_ack=1;
        }
        assert(audio_poll(&core)==AUDIO_OK);
        if(core.state==AUDIO_READY && stopped_ack)break;
        if(core.state!=AUDIO_STREAMING || generated<100)assert(audio_pcm_endpoint_poll()>=0);
        assert(audio_poll(&core)==AUDIO_OK);
    }
    assert(generated==100 && completed==100 && !core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2 && source_stream_marks==100);
    /* The last native frame arrives after accepted STOP, not as RF loss or
     * an already-delivered sink cancellation. DRAIN consumes the other99;
     * local CANCEL separately cancels the formally delivered sink tail. */
    assert(core.stats.rx_delivered-prior_delivered==99);
#ifdef WS63_TEST_BODY_CANCEL
    audio_stop_status tail;assert(audio_get_stop_status(&core,&tail)==AUDIO_OK);
    assert(tail.policy==(node==1?AUDIO_STOP_CANCEL:AUDIO_STOP_DRAIN) && tail.channel_associated && tail.native_quiet);
    if(node==1) {
        assert(tail.eligible && tail.cancel_after==tail.eligible && !tail.consumed && !tail.expired);
        assert(core.stats.rx_cancel_after-prior_cancel==tail.eligible &&
            core.stats.consumed-prior_consumed+tail.eligible==99);
    } else assert(core.stats.consumed-prior_consumed==99 && core.stats.rx_cancel_after==prior_cancel);
#else
    assert(core.stats.consumed-prior_consumed==99);
#endif
#ifdef WS63_AUDIO_PCM_NORMAL_STOP
    audio_stop_status normal;assert(audio_get_stop_status(&core,&normal)==AUDIO_OK);
    assert(normal.policy==AUDIO_STOP_DRAIN && normal.channel_associated && normal.native_quiet &&
        normal.eligible && normal.consumed==normal.eligible && !normal.expired && !normal.cancel_after &&
        !normal.tail_result && !core.stats.rx_cancel_after);
#endif
#ifdef WS63_TEST_REAL_NATIVE_RX
    ws63_native_rx_custody native_after;assert(ws63_native_iob_rx_custody_read(&native_after)==AUDIO_OK);
    const unsigned extra=
#ifdef WS63_TEST_RX_PROJECTION_REJECT
        !stream_index;
#else
        0;
#endif
    assert(native_after.offered-native_before.offered==100+extra && native_after.freed-native_before.freed==100+extra &&
        native_after.copied-native_before.copied==100+extra && native_after.delivered-native_before.delivered==100+extra &&
        native_after.copy_retired-native_before.copy_retired==100+extra && !native_after.used && !native_after.borrowed &&
        native_after.blocked==native_before.blocked && native_after.copy_cancelled==native_before.copy_cancelled &&
        channel.rx_stopped-prior_stopped==1);
#else
    assert(channel.rx_stopped-prior_stopped==1);
#endif
    assert(core.generation==stream_index+2u && channel.ready && tx_live && tx_paused);
}
int main(int argc,char **argv)
{
    setbuf(stdout,NULL);assert(argc==3);unsigned role=(unsigned)strtoul(argv[1],NULL,10),node=(unsigned)strtoul(argv[2],NULL,10),created=0;
    audio_iob_service_timing t=open_model_channel(role,&created);assert(node==1 || node==2);
    const audio_backend backend={.capabilities=AUDIO_BACKEND_REQUIRED|AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT,.tx_credits=2,
        .lock=lock,.unlock=unlock,.in_isr=interrupt,.now_us=clock_now,.request=endpoint_request,.transmit=transmit};
    assert(audio_core_init(&core,&backend,audio_pcm_endpoint_callbacks())==AUDIO_OK);
    assert(audio_pcm_endpoint_init(&core,node)==AUDIO_OK && audio_pcm_endpoint_attach(owner.generation)==AUDIO_OK);
    current_group=5;now=group5_begin-t.reference_us-1500u;refresh_clock();
    unsigned starts=tx_opens,initial_prints=model_stream_output;
    audio_stream_handle previous_tx={0};unsigned stale_rejected=0;
#ifdef WS63_TEST_BODY_RESTART
    const unsigned streams=2;
#else
    const unsigned streams=1;
#endif
    for(unsigned stream_index=0;stream_index<streams;stream_index++) {
        if(stream_index)current_group=5u+(now-group5_begin+9999u)/10000u;
        for(unsigned i=0;core.state!=AUDIO_STREAMING && i<8;i++)assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
        assert(core.state==AUDIO_STREAMING);
        assert(!audio_pcm_endpoint_poll() && application_origin>now);
        if(stream_index) {
            /* Retained child identity is not the new RX admission epoch.
             * The real FIFO fence retires old copies; the direct-record model
             * separately exercises a callback carrying an old epoch. */
#ifdef WS63_TEST_REAL_NATIVE_RX
            ws63_native_rx_custody quiet;assert(ws63_native_iob_rx_custody_read(&quiet)==AUDIO_OK);
            assert(!quiet.used && !quiet.borrowed && model_rx_last_epoch!=rx_epoch);
#else
            unsigned stale=channel.stale_media_rx;uint64_t seen=core.stats.rx_delivered;
            assert(last_native_rx.stream_epoch!=rx_epoch);
            native_rx(&last_native_rx,native_user);
            assert(channel.stale_media_rx==stale+1u && core.stats.rx_delivered==seen);
#endif
            uint32_t ticket=0;
            assert(audio_submit(&core,previous_tx,pcm,320,now,&ticket)==AUDIO_E_STALE && !ticket);
            assert(audio_backend_tx_done(&core,previous_tx.generation,1,AUDIO_E_TX_UNCONFIRMED)==AUDIO_E_STALE);
            assert(!core.stats.tx_used && core.stats.credits==2);
#ifdef WS63_TEST_REAL_NATIVE_RX
            stale_rejected+=2; /* Only the two public calls are rejected here;
                               * old native copies were retired by the fence. */
#else
            stale_rejected+=3;
#endif
        }
        audio_stream_handle rx;
        assert(audio_get_streams(&core,&previous_tx,&rx)==AUDIO_OK);
        drive_stream(node,stream_index);
        assert(tx_opens==starts && starts==created+1u);
    }
    if(node==1)assert(audio_pcm_endpoint_poll()==0);else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==1);
    audio_result flushed=AUDIO_E_BUSY;
    for(unsigned i=0;flushed==AUDIO_E_BUSY && i<WS63_CONTROL_JOURNAL_CAPACITY+2u;i++)flushed=audio_pcm_endpoint_reports_flush();
    assert(flushed==AUDIO_OK);
    assert(!core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2 &&
        !core.stats.zero_filled && core.stats.consumed+core.stats.rx_cancel_after==core.stats.rx_delivered && core.stats.rx_delivered>=98u*streams &&
        core.stats.tx_unconfirmed==100u*streams && source_scopes==streams && source_marks==100u*streams && !timer_active && !tx_live && !channel.fault);
    assert(model_stream_output==initial_prints);
#ifdef WS63_TEST_BODY_CANCEL
    assert((node==1 && core.stats.rx_cancel_after>0) || (node==2 && !core.stats.rx_cancel_after));
#else
    assert(!core.stats.rx_cancel_after);
#endif
    assert(channel.rx_identity.diagnostic_attempts==4 && rx_clock_calls==4 &&
        channel.rx_identity.diagnostic_attempts+channel.rx_identity.diagnostic_omitted==channel.rx_identity.derived &&
        channel.rx_identity.projection_attempts==channel.rx_identity.derived);
#ifdef WS63_TEST_RX_PROJECTION_REJECT
    assert(channel.rx_identity.projection_failures==1);
    const unsigned total_native=201;
#else
    assert(!channel.rx_identity.projection_failures);
    const unsigned total_native=200;
#endif
    (void)total_native;
    printf("RX_DIAGNOSTIC_MODEL attempted=%u omitted=%u derived=%u projections=%u failures=%u task_clock=fixture no_RF=1\n",
        channel.rx_identity.diagnostic_attempts,channel.rx_identity.diagnostic_omitted,channel.rx_identity.derived,
        channel.rx_identity.projection_attempts,channel.rx_identity.projection_failures);
#ifdef WS63_TEST_REAL_NATIVE_RX
    ws63_native_rx_custody q;assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK);
    assert(q.offered==total_native && q.freed==total_native && q.copied==total_native && q.copy_retired==total_native && q.delivered==total_native &&
        !q.blocked && !q.copy_cancelled && !q.invalid && !q.used && !q.borrowed && !q.active_bindings &&
        q.binds==1 && q.unbinds==1 && model_rx_registrations==1 && stale_rejected==2 && channel.rx_stopped==2);
    printf("NATIVE_BODY_PCM_APPLICATION_MODEL role=%u node=%u mic_query=%u generated=200 formal=198 consumed=%llu unconfirmed=200 native_blocked=%u native_copied=%u native_retired=%u native_callbacks=%u service_STOP=%u path_opens=1 streams=2 public_stale_rejected=%u native_old_fenced=1 RX_QUIET=1 IRQ_app=0 clock=fixture; Controller/TX/clock/peer/security fixtures, no RF proof\n",
        role,node,AUDIO_WS63_MIC_BYTES,(unsigned long long)core.stats.consumed,q.blocked,q.copied,q.copy_retired,q.delivered,channel.rx_stopped,stale_rejected);
#else
    printf("BODY_PCM_APPLICATION_MODEL role=%u node=%u mic_query=%u generated=%u formal=%llu consumed=%llu unconfirmed=%u stopped_rx=%u path_opens=1 streams=%u stale_rejected=%u; actual endpoint/core/BODY/channel, host/native/clock/peer/timer/security fixtures; no RF proof\n",
        role,node,AUDIO_WS63_MIC_BYTES,100u*streams,(unsigned long long)core.stats.rx_delivered,(unsigned long long)core.stats.consumed,
        100u*streams,channel.rx_stopped,streams,stale_rejected);
#endif
    return 0;
}
