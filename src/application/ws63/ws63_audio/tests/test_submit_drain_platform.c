/* Real core/platform/session; native service boundary and wake bridge are
 * independently modeled. Atomic queued-state condition is asserted in stub. */
#define main retained_backend_models
#include "test_session_backend.c"
#undef main
#ifdef WS63_AUDIO_PCM_SECURE
audio_result audio_service_session_security_ready(uint32_t g)
{ assert(!irq && tid==15 && g==observation.generation);return AUDIO_OK; }
#endif
static unsigned enqueue_in_sent;
static uint8_t pending_pcm[TEST_PCM_BYTES];
static void enqueue_sent(void *u,audio_stream_handle h,uint32_t ticket,audio_result r)
{
    tx(u,h,ticket,r);
    if(enqueue_in_sent) {
        enqueue_in_sent=0;uint32_t next;
        assert(audio_submit(context,h,pending_pcm,TEST_PCM_BYTES,now,&next)==AUDIO_OK);
        /* Model a sparse FIFO despite this fixture's two credits. Move only
         * the new queued tail, before either copy is handed to the backend. */
        unsigned key=osal_irq_lock();
        assert(context->tx_head && context->tx_tail && context->tx_tail<AUDIO_TX_SLOTS);
        audio_tx_slot *head=&context->tx[context->tx_head-1u],*tail=&context->tx[context->tx_tail-1u];
        audio_tx_slot *last=&context->tx[AUDIO_TX_SLOTS-1u];
        assert(head->state==1 && head->next_queued==context->tx_tail && !last->state);
        assert(tail->state==1 && tail->ticket==next && !tail->next_queued);
        *last=*tail;*tail=(audio_tx_slot){0};
        head->next_queued=context->tx_tail=AUDIO_TX_SLOTS;
        osal_irq_restore(key);
    }
}
int main(void)
{
    memset(pending_pcm,0x63,sizeof(pending_pcm));
    audio_callbacks cb={.event=event,.receive=rx,.sent=enqueue_sent,.consume=sink};
#ifdef WS63_AUDIO_PCM_SECURE
    assert(audio_ws63_init(&cb,&context)==AUDIO_OK);
#else
    assert(audio_ws63_init_policy(&cb,AUDIO_SECURITY_PLAINTEXT_EXPERIMENT,&context)==AUDIO_OK);
#endif
    assert(audio_ws63_host_attach(0,1)==AUDIO_OK);establish(0);start(0);
    audio_stream_handle h,rh;assert(audio_get_streams(context,&h,&rh)==AUDIO_OK);
    assert(audio_ws63_host_flush_submissions()==AUDIO_OK && submission_drains==1 && !submit_notice);
    uint32_t a,b;
    assert(audio_submit(context,h,pending_pcm,TEST_PCM_BYTES,now,&a)==AUDIO_OK && submit_notice);
    assert(audio_ws63_host_flush_submissions()==AUDIO_OK && !submit_notice && native_submitted==1 &&
        context->stats.tx_used==1 && context->stats.credits==1 && !sent);
    /* A delayed old notification with no queued copy is consumed. Failure to
     * establish the acknowledgement context must preserve both wake and TX. */
    ws63_native_work_notify_submission();drain_failure=AUDIO_E_CONTEXT;
    assert(audio_ws63_host_flush_submissions()==AUDIO_E_CONTEXT && submit_notice &&
        context->stats.tx_used==1 && context->stats.credits==1);
    drain_failure=AUDIO_OK;
    assert(audio_ws63_host_flush_submissions()==AUDIO_OK && !submit_notice && native_submitted==1);
    media.sent(media.user,h,a,AUDIO_E_TX_UNCONFIRMED);
    assert(audio_submit(context,h,pending_pcm,TEST_PCM_BYTES,now,&b)==AUDIO_OK);
    unsigned before=submission_drains;enqueue_in_sent=1;
    assert(audio_ws63_host_flush_submissions()==AUDIO_OK && submit_notice && submission_drains==before);
    unsigned queued=0;for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)queued+=(context->tx[i].state==1);
    assert(queued==1 && context->stats.credits==0 && context->stats.tx_used==2 && sent==1);
    assert(native_ticket==b && context->tx_head==AUDIO_TX_SLOTS && context->tx_tail==AUDIO_TX_SLOTS);
    /* The wake survived the post-callback recheck. Next flush must look
     * past a hole and the in-flight copy, all the way to the last slot. */
    assert(!context->tx[0].state && context->tx[1].state==2 && context->tx[AUDIO_TX_SLOTS-1u].state==1);
    assert(audio_ws63_host_flush_submissions()==AUDIO_OK && !submit_notice && native_submitted==3);
    assert(native_ticket==context->tx[AUDIO_TX_SLOTS-1u].ticket && submission_drains==before+1u);
    /* An ACK of the wake itself did NOT return a credit. Only true completion
     * callbacks let the core release the two still-borrowed payload copies. */
    assert(context->stats.credits==0 && context->stats.tx_used==2);
    for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)if(context->tx[i].state==2)
        media.sent(media.user,h,context->tx[i].ticket,AUDIO_E_TX_UNCONFIRMED);
    poll();assert(context->stats.credits==2 && !context->stats.tx_used && context->stats.tx_unconfirmed==3);
    /* Producer publishes again after the prior drain; it is still dispatched. */
    assert(audio_submit(context,h,pending_pcm,TEST_PCM_BYTES,now,&a)==AUDIO_OK && submit_notice);
    assert(audio_ws63_host_flush_submissions()==AUDIO_OK && native_submitted==4 && !submit_notice);
    media.sent(media.user,h,a,AUDIO_E_TX_UNCONFIRMED);poll();
    request(AUDIO_STOP);finish_stop();
    assert(!context->stats.tx_used && context->stats.credits==2 && !context->stats.tx_completed);
    assert(audio_ws63_host_flush_submissions()==AUDIO_OK && !submit_notice);
    puts("Submission drain public-pool model PASS: atomic empty check, in-flight credit, callback enqueue, failure, next submit and STOP; no RF proof");return 0;
}
