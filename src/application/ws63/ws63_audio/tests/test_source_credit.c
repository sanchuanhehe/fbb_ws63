/* Actual public core/platform/coordinator, service retirement injection only.
 * Models a DONE arriving between regular Host poll and the source; no RF claim. */
#define main retained_backend_models
#include "test_session_backend.c"
#undef main
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
extern audio_result ws63_audio_source_dispatch(const audio_context *,uint32_t,uint32_t,uint64_t);
static unsigned dispatch_forwarded;
audio_result ws63_native_work_source_dispatch(uint32_t gen,uint32_t ticket,uint64_t at)
{
    assert(gen==context->generation && ticket==77 && at==now);++dispatch_forwarded;
    return AUDIO_E_BUSY; /* preserve diagnostic result, never a media decision */
}
#endif
#if defined(WS63_AUDIO_PCM_POST_PHASES) && defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
#include "ws63_native_work.h"
#include "receive_budget_fixture.h"
static unsigned flush_markers;
audio_result audio_service_session_pcm_next_delivery(uint32_t generation,uint64_t *due)
{ assert(generation && due);return AUDIO_E_BUSY; }
audio_result ws63_native_work_flush_step(unsigned step)
{
    assert(!irq && !depth && tid==15 && step==flush_markers%3u);++flush_markers;
    return AUDIO_E_BUSY; /* observer rejection MUST NOT change media result */
}
audio_result audio_service_session_body_task_service(unsigned boundary)
{ assert(!irq && !depth && tid==15 && boundary==1 && flush_markers%3u==2);return AUDIO_OK; }
#endif
#ifdef WS63_AUDIO_PCM_PRE_TX_INGRESS
static unsigned pre_calls,pre_mode;
audio_result audio_service_session_pre_tx_ingress(uint32_t generation)
{
    assert(!irq && !depth && tid==15 && generation==context->generation && !context->polling &&
        flush_markers%3u==1);++pre_calls;
    if(pre_mode)assert(!native_submitted && !received && !consumed);
    if(pre_mode==1)assert(audio_request(context,AUDIO_STOP,NULL)==AUDIO_OK);
    if(pre_mode==2)now+=100001;
    return pre_mode==3?AUDIO_E_BUSY:pre_mode==4?AUDIO_E_SECURITY:AUDIO_OK;
}
#endif
static unsigned callback_stop,callback_submit;
static uint8_t callback_pcm[TEST_PCM_BYTES];
static uint32_t callback_ticket;
#ifdef WS63_AUDIO_PCM_SECURE
static audio_result source_security=AUDIO_OK;
audio_result audio_service_session_security_ready(uint32_t g)
{ assert(!irq && !depth && tid==15 && g==observation.generation);return source_security; }
#endif
static void credit_sent(void *u,audio_stream_handle h,uint32_t ticket,audio_result result)
{
    tx(u,h,ticket,result);
    audio_source_credit_observation c;
    assert(audio_ws63_host_collect_retired(h.generation,&c)==AUDIO_E_CONTEXT && !c.checked);
    if(callback_stop){callback_stop=0;assert(audio_request(context,AUDIO_STOP,NULL)==AUDIO_OK);}
    if(callback_submit){callback_submit=0;assert(audio_submit(context,h,callback_pcm,TEST_PCM_BYTES,now,&callback_ticket)==AUDIO_OK);}
}
int main(int argc,char **argv)
{
    assert(argc==2);const char *mode=argv[1];
    audio_callbacks cb={.event=event,.receive=rx,.sent=credit_sent,.consume=sink};
#ifdef WS63_AUDIO_PCM_SECURE
    assert(audio_ws63_init(&cb,&context)==AUDIO_OK);
#else
    assert(audio_ws63_init_policy(&cb,AUDIO_SECURITY_PLAINTEXT_EXPERIMENT,&context)==AUDIO_OK);
#endif
    assert(audio_ws63_host_attach(0,1)==AUDIO_OK);establish(0);start(0);
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
    assert(ws63_audio_source_dispatch(NULL,context->generation,77,now)==AUDIO_E_CONTEXT && !dispatch_forwarded);
    assert(ws63_audio_source_dispatch((const audio_context *)(uintptr_t)1,context->generation,77,now)==AUDIO_E_CONTEXT && !dispatch_forwarded);
    assert(ws63_audio_source_dispatch(context,context->generation,77,now)==AUDIO_E_BUSY && dispatch_forwarded==1);
#endif
    audio_stream_handle h,rh;assert(audio_get_streams(context,&h,&rh)==AUDIO_OK);
    audio_source_credit_observation c;
    assert(audio_ws63_host_collect_retired(h.generation,NULL)==AUDIO_E_ARGUMENT);
    tid=99;assert(audio_ws63_host_collect_retired(h.generation,&c)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(audio_ws63_host_collect_retired(h.generation,&c)==AUDIO_E_CONTEXT);irq=0;
    assert(audio_ws63_host_collect_retired(h.generation+1,&c)==AUDIO_E_STALE);
    context->polling=1;assert(audio_ws63_host_collect_retired(h.generation,&c)==AUDIO_E_CONTEXT);context->polling=0;
    assert(audio_ws63_host_collect_retired(h.generation,&c)==AUDIO_OK && !c.checked &&
        c.before==2 && c.after==2 && !c.native_collected && !collect_calls);
    uint8_t pcm[TEST_PCM_BYTES];memset(pcm,0x63,sizeof(pcm));memcpy(callback_pcm,pcm,sizeof(pcm));
#ifdef WS63_AUDIO_PCM_PRE_TX_INGRESS
    if(!strncmp(mode,"pre-",4)) {
        pre_mode=!strcmp(mode,"pre-stop")?1u:!strcmp(mode,"pre-slow")?2u:!strcmp(mode,"pre-busy")?3u:4u;
        uint32_t ticket;assert(audio_submit(context,h,pcm,sizeof(pcm),now,&ticket)==AUDIO_OK);
        audio_result r=audio_ws63_host_flush_submissions();
        assert(pre_calls==1 && !received && !consumed && !native_submitted);
        if(pre_mode>=3) {
            assert(r==(pre_mode==3?AUDIO_E_BUSY:AUDIO_E_SECURITY) && context->stats.tx_used==1 && context->stats.credits==1 && context->tx[0].state==1);
            /* Existing owner abort/retirement handles the still-queued copy;
             * no native reference was published, no forced resource clear. */
            assert(audio_backend_fault(context,AUDIO_E_SECURITY)==AUDIO_OK);poll();
        } else assert(r==AUDIO_OK);
        assert(!context->stats.tx_used && context->stats.credits==2);
        if(pre_mode==2)assert(context->stats.tx_dispatch_samples==0); /* fresh deadline rejected before backend */
        return 0;
    }
#endif

#ifdef WS63_AUDIO_PCM_TX_ONLY_FLUSH
    if(!strcmp(mode,"sync")) {
        assert(context->sync==AUDIO_SYNC_NONE && !context->have_playout);
        now=context->last_rx_us+100000;uint32_t ticket;
        assert(audio_submit(context,h,pcm,sizeof(pcm),now,&ticket)==AUDIO_OK);
        assert(audio_ws63_host_flush_submissions()==AUDIO_OK && context->sync==AUDIO_SYNC_STARVED);
        media.sent(media.user,h,ticket,AUDIO_E_TX_UNCONFIRMED);poll();
        assert(!context->stats.tx_used && context->stats.credits==2);return 0;
    }
    if(!strcmp(mode,"ready")) {
        audio_rx_info info={.sequence=0,.length=TEST_PCM_BYTES,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
        uint64_t complete=now-1000;
        info=frame_info(0,complete,now-500); /* actual v2 core, modeled receive metadata */
#endif
        media.receive(media.user,rh,pcm,&info);poll();assert(received==1 && !consumed);
        now=context->next_playout;uint32_t a,b;
        assert(audio_submit(context,h,pcm,sizeof(pcm),now,&a)==AUDIO_OK);
        assert(audio_ws63_host_flush_submissions()==AUDIO_OK && consumed==1 && received==1);
        /* Pending formal RX is also eligible for the normal full-core pass,
         * even before the next sink target. Never suppress its callback. */
        ++info.sequence;
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
        info=frame_info(info.sequence,complete+10000,complete+10500);
#endif
        media.receive(media.user,rh,pcm,&info);
        assert(audio_submit(context,h,pcm,sizeof(pcm),now,&b)==AUDIO_OK);
        assert(audio_ws63_host_flush_submissions()==AUDIO_OK && received==2 && consumed==1);
        media.sent(media.user,h,a,AUDIO_E_TX_UNCONFIRMED);media.sent(media.user,h,b,AUDIO_E_TX_UNCONFIRMED);poll();
        assert(!context->stats.tx_used && context->stats.credits==2);return 0;
    }
#endif
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    if(!strcmp(mode,"only-done") || !strcmp(mode,"reclaim-fifo")) {
        uint32_t done,queued;
        assert(audio_submit(context,h,pcm,sizeof(pcm),now,&done)==AUDIO_OK);
        assert(audio_ws63_host_flush_submissions()==AUDIO_OK && native_submitted==1);
        assert(audio_submit(context,h,pcm,sizeof(pcm),now,&queued)==AUDIO_OK);
        audio_rx_info info={.sequence=0,.length=TEST_PCM_BYTES,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
        media.receive(media.user,rh,pcm,&info);
        assert(audio_backend_poll_tx_completions(context,h.generation+1)==AUDIO_E_STALE);
        irq=1;assert(audio_backend_poll_tx_completions(context,h.generation)==AUDIO_E_CONTEXT);irq=0;
        collect_ticket=done;collect_ready=1;
        assert(audio_ws63_host_collect_retired(h.generation,&c)==AUDIO_OK);
        assert(c.checked && !c.before && c.after==1 && c.native_collected==1 && collect_calls==1);
        assert(native_submitted==1 && sent==1 && !received && !consumed && context->stats.tx_used==1);
        assert(context->stats.tx_unconfirmed==1 && context->stats.tx_dispatch_samples==1);
        if(!strcmp(mode,"only-done")) {
            poll();assert(received==1 && !consumed && native_submitted==2);
            media.sent(media.user,h,queued,AUDIO_E_TX_UNCONFIRMED);poll();
            assert(!context->stats.tx_used && context->stats.credits==2 && sent==2);
            return 0;
        }
        /* A completion-only poll made slot zero available. Its replacement
         * must not pass the already queued ticket in slot one. */
        uint32_t replacement;
        assert(audio_submit(context,h,pcm,sizeof(pcm),now,&replacement)==AUDIO_OK);
        assert(native_submitted==1 && !context->stats.credits);
        poll();assert(received==1 && !consumed && native_submitted==3 && native_ticket==replacement);
        media.sent(media.user,h,replacement,AUDIO_E_TX_UNCONFIRMED);
        media.sent(media.user,h,queued,AUDIO_E_TX_UNCONFIRMED);poll();
        assert(!context->stats.tx_used && context->stats.credits==2 && sent==3 && context->stats.tx_unconfirmed==3);
        return 0;
    }
#endif
    uint32_t first=0,second=0,third=99;
    assert(audio_submit(context,h,pcm,sizeof(pcm),now,&first)==AUDIO_OK);
    assert(audio_submit(context,h,pcm,sizeof(pcm),now,&second)==AUDIO_OK);
    /* Deferring the Host flush has consumed no native slot, but both
     * public credits are already charged against the eight PCM buffers. */
    assert(AUDIO_TX_SLOTS==8 && context->backend.tx_credits==2 && !native_submitted);
    assert(context->stats.tx_used==2 && !context->stats.credits);
    assert(audio_submit(context,h,pcm,sizeof(pcm),now,&third)==AUDIO_E_NO_CREDIT && third==99);
    assert(audio_ws63_host_flush_submissions()==AUDIO_OK && native_submitted==2 && !sent);
    poll(); /* the regular Host turn has already run; no completion yet */
    assert(audio_submit(context,h,pcm,sizeof(pcm),now,&third)==AUDIO_E_NO_CREDIT && third==99);
    assert(context->stats.tx_used==2 && !context->stats.credits);
    collect_ticket=first;collect_ready=strcmp(mode,"no-done")!=0;
    if(!strcmp(mode,"stop"))callback_stop=1;
    if(!strcmp(mode,"callback-submit"))callback_submit=1;
    if(!strcmp(mode,"error"))collect_result=AUDIO_E_STALE;
#ifdef WS63_AUDIO_PCM_SECURE
    if(!strcmp(mode,"security"))source_security=AUDIO_E_SECURITY;
#endif
    audio_result r=audio_ws63_host_collect_retired(h.generation,&c);
    assert(c.checked && c.before==0 && collect_calls==1 && native_submitted==2);
    if(!strcmp(mode,"error")) {
        assert(r==AUDIO_E_STALE && !c.native_collected && !c.after && !sent && context->stats.tx_used==2);
        return 0;
    }
#ifdef WS63_AUDIO_PCM_SECURE
    if(!strcmp(mode,"security")) {
        assert(r==AUDIO_E_SECURITY && c.native_collected==1 && c.after==1 && context->stats.tx_used==1);
        assert(audio_backend_failure(context)==AUDIO_E_SECURITY);
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
        assert(audio_get_state(context)==AUDIO_STREAMING); /* full worker publishes fault state */
#else
        assert(audio_get_state(context)==AUDIO_FAULTED);
#endif
        assert(audio_submit(context,h,pcm,sizeof(pcm),now,&third)==AUDIO_E_STATE);
        media.sent(media.user,h,second,AUDIO_E_TX_UNCONFIRMED);(void)audio_ws63_host_poll();
        assert(audio_get_state(context)==AUDIO_FAULTED && !context->stats.tx_used && context->stats.credits==2);return 0;
    }
#endif
    assert(r==AUDIO_OK);
    if(!strcmp(mode,"no-done")) {
        assert(!c.native_collected && !c.after && !sent && context->stats.tx_used==2);
        assert(audio_submit(context,h,pcm,sizeof(pcm),now,&third)==AUDIO_E_NO_CREDIT);
        media.sent(media.user,h,first,AUDIO_E_TX_UNCONFIRMED);
        assert(!sent && context->stats.tx_used==2 && !context->stats.credits); /* still awaiting Host poll */
    } else {
        assert(c.native_collected==1 && sent==1 && context->stats.tx_unconfirmed==1 && !context->stats.tx_completed);
        if(!strcmp(mode,"stop")) {
            assert(audio_get_state(context)==AUDIO_STOPPING && c.after==1);
            assert(audio_submit(context,h,pcm,sizeof(pcm),now,&third)==AUDIO_E_STATE);
        } else if(!strcmp(mode,"callback-submit")) {
            assert(!c.after && callback_ticket && context->stats.tx_used==2);
            assert(audio_submit(context,h,pcm,sizeof(pcm),now,&third)==AUDIO_E_NO_CREDIT);
            assert(audio_ws63_host_flush_submissions()==AUDIO_OK && native_submitted==3);
            media.sent(media.user,h,callback_ticket,AUDIO_E_TX_UNCONFIRMED);
        } else {
            assert(c.after==1 && context->stats.tx_used==1);
            assert(audio_submit(context,h,pcm,sizeof(pcm),now,&third)==AUDIO_OK && third!=99);
            assert(audio_ws63_host_flush_submissions()==AUDIO_OK && native_submitted==3);
            media.sent(media.user,h,third,AUDIO_E_TX_UNCONFIRMED);
        }
    }
    media.sent(media.user,h,second,AUDIO_E_TX_UNCONFIRMED);poll();
    assert(!context->stats.tx_used && context->stats.credits==2);
    puts("Bounded source credit collection PASS: real core/Host, modeled native return, no early credit/RF result");return 0;
}
