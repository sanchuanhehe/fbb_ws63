/* Actual control helper and prior stop/init models; endpoint/flush are fixtures. */
#define WS63_AUDIO_PCM_SOURCE_PRIORITY 1
#define main legacy_control_models
#include "test_control_stop.c"
#undef main
static unsigned order,chosen;
static audio_result source_result,flush_result,rearm_result;
static uint64_t expected_host_due;
int audio_pcm_endpoint_poll_priority(uint32_t parent,unsigned *ran,const uint64_t *host_due)
{
    assert(!irq && !depth && parent==generation && !order);
    assert(expected_host_due?host_due && *host_due==expected_host_due:!host_due);
    order=1;*ran=chosen;return source_result;
}
audio_result ws63_native_work_flush_begin(void)
{ assert(order==1);order=2;return AUDIO_E_BUSY; /* observational failure cannot change delivery */ }
audio_result audio_ws63_host_flush_submissions(void)
{ assert(order==2);order=3;return flush_result; }
audio_result ws63_native_work_flush_end(audio_result result)
{ assert(order==3 && result==flush_result);order=4;return AUDIO_E_BUSY; }
audio_result audio_pcm_endpoint_rearm_after_flush(uint32_t parent)
{ assert(!irq && !depth && parent==generation && order==4);order=5;return rearm_result; }
#ifdef WS63_AUDIO_PCM_SOURCE_HANDOFF
static unsigned handoff_calls;
static audio_result handoff_result;
audio_result ws63_native_work_defer_control(void)
{ assert(!irq && !depth);++handoff_calls;return handoff_result; }
static void handoff_models(void)
{
    generation=5;stage=8;pcm_attached=1;mailbox.connected=1;mailbox.down=0;stop_requested=0;
    handoff_result=AUDIO_OK;
    assert(!pcm_handoff_enter());
    assert(!pcm_handoff_try(0,0,1));
    assert(!pcm_handoff_try(1,1,1));
    assert(!pcm_handoff_try(1,0,0));
    stop_requested=1;assert(!pcm_handoff_try(1,0,1));stop_requested=0;
    mailbox.down=1;assert(!pcm_handoff_try(1,0,1));mailbox.down=0;
    mailbox.connected=0;assert(!pcm_handoff_try(1,0,1));mailbox.connected=1;
    stage=99;assert(!pcm_handoff_try(1,0,1));stage=8;
    pcm_attached=0;assert(!pcm_handoff_try(1,0,1));pcm_attached=1;
    assert(!handoff_calls && !source_handoff.pending);
    handoff_result=AUDIO_E_RESOURCE;
    assert(pcm_handoff_try(1,0,1)==AUDIO_E_RESOURCE && !source_handoff.pending);
    handoff_result=AUDIO_OK;
    assert(pcm_handoff_try(1,0,1)==1 && source_handoff.pending);
    unsigned resumed=pcm_handoff_enter();assert(resumed && !source_handoff.pending && source_handoff.resumes==1);
    assert(!pcm_handoff_try(1,resumed,1)); /* next source cannot starve controls */
    assert(pcm_handoff_try(1,0,1)==1);
    ++generation;assert(pcm_handoff_enter() && source_handoff.stale==1 && !source_handoff.pending);
    assert(source_handoff.yields==source_handoff.resumes+source_handoff.stale);
    source_handoff.yields=UINT32_MAX;
    assert(pcm_handoff_try(1,0,1)==AUDIO_E_RESOURCE && !source_handoff.pending);
}
#endif
#ifdef WS63_AUDIO_PCM_PREPARED_TX_FIRST
static unsigned prefer_entry,entry_before,entry_after,preference_queries;
audio_result audio_pcm_endpoint_prepared_tx_first(uint32_t parent,unsigned *out,uint64_t *host_due)
{
    assert(parent==generation && out && host_due && !order);
    ++preference_queries;*out=prefer_entry;*host_due=10000;return AUDIO_OK;
}
audio_result audio_service_session_body_task_service(unsigned boundary)
{ assert(boundary==0);if(!order)++entry_before;else {assert(order==5);++entry_after;}return AUDIO_OK; }
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_EARLY
static unsigned claim_calls;
static int claim_result;
#ifdef WS63_AUDIO_PCM_CLAIM_BEFORE_ROOT_RX
static unsigned claim_defer,claim_root_count;
#endif
int audio_pcm_endpoint_claim_prepared(uint32_t parent,uint64_t *host_due)
{
    assert(parent==generation && host_due && !order && !irq && !depth);
    ++claim_calls;
#ifdef WS63_AUDIO_PCM_CLAIM_BEFORE_ROOT_RX
    claim_root_count=entry_before;
    if(claim_defer){--claim_defer;return 0;}
#else
    assert(entry_before);
#endif
    if(claim_result>0)*host_due=20000;
    return claim_result;
}
#ifdef WS63_AUDIO_PCM_CLAIM_BEFORE_ROOT_RX
static void before_root_claim_models(void)
{
    const unsigned before=entry_before,after=entry_after,calls=claim_calls;
    unsigned ran;
    order=0;prefer_entry=0;chosen=1;claim_result=1;expected_host_due=20000;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_OK && ran && order==5);
    assert(claim_calls==calls+1 && claim_root_count==before && entry_before==before &&
        entry_after==after+1 && source_before_root_runs==1);

    /* The same guard refused the first try. Root RX precedes the existing
     * retry, even when the ready note becomes eligible during that service. */
    order=0;claim_defer=1;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_OK && ran && order==5);
    assert(claim_calls==calls+3 && claim_root_count==before+1 && entry_before==before+1 &&
        entry_after==after+1 && source_before_root_runs==1);

    order=0;claim_result=0;chosen=0;expected_host_due=0;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_OK && !ran && order==1);
    assert(claim_calls==calls+5 && entry_before==before+2 && source_before_root_runs==1);
    order=0;
    assert(pcm_prepared_source_entry(0,&ran)==AUDIO_OK && !ran && !order);
    assert(claim_calls==calls+5 && entry_before==before+3);

    claim_result=AUDIO_E_STALE;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_E_STALE && !ran && !order);
    assert(claim_calls==calls+6 && entry_before==before+3);
    claim_result=1;expected_host_due=20000;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_E_STATE && !ran && order==1);
    assert(entry_before==before+3 && entry_after==after+1 && source_before_root_runs==1);
    claim_result=0;expected_host_due=0;
}
#else
static void early_claim_models(void)
{
    unsigned initial_before=entry_before,initial_after=entry_after,initial_claims=claim_calls,ran=99;
    order=0;prefer_entry=0;chosen=1;claim_result=1;expected_host_due=20000;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_OK && ran==1 && order==5);
    assert(entry_before==initial_before+1 && entry_after==initial_after && claim_calls==initial_claims+1);

    order=0;claim_result=0;chosen=0;expected_host_due=0;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_OK && !ran && order==1);
    assert(entry_before==initial_before+2 && entry_after==initial_after && claim_calls==initial_claims+2);

    order=0;claim_result=AUDIO_E_STALE;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_E_STALE && !ran && !order);
    assert(entry_before==initial_before+3 && claim_calls==initial_claims+3);

    order=0;prefer_entry=1;chosen=1;expected_host_due=10000;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_OK && ran==1 && order==5);
    assert(entry_after==initial_after+1 && claim_calls==initial_claims+3);
    order=0;assert(pcm_prepared_source_entry(0,&ran)==AUDIO_OK && !ran && !order);
    assert(entry_before==initial_before+4 && claim_calls==initial_claims+3);
    claim_result=0;expected_host_due=0;
}
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_LLCP
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
static unsigned auth_calls;
int audio_pcm_endpoint_claim_after_auth(uint32_t parent,uint64_t *due,audio_pcm_play_pass *pass)
{
    (void)pass;
    ++auth_calls;
    return audio_pcm_endpoint_claim_prepared(parent,due);
}
static void post_auth_source_models(void)
{
    unsigned ran=0;
    generation=7;stage=8;pcm_attached=1;mailbox.connected=1;mailbox.down=0;mailbox.conn_id=12;
    order=0;claim_result=0;chosen=1;source_result=0;flush_result=AUDIO_OK;
    assert(!pcm_source_after_auth(&ran,0,12,NULL));
    assert(!pcm_source_after_auth(&ran,1,13,NULL));
    stop_requested=1;assert(!pcm_source_after_auth(&ran,1,12,NULL));stop_requested=0;
    mailbox.down=1;assert(!pcm_source_after_auth(&ran,1,12,NULL));mailbox.down=0;
    mailbox.connected=0;assert(!pcm_source_after_auth(&ran,1,12,NULL));mailbox.connected=1;
    stage=99;assert(!pcm_source_after_auth(&ran,1,12,NULL));stage=8;
    pcm_attached=0;assert(!pcm_source_after_auth(&ran,1,12,NULL));pcm_attached=1;
    property_connection_error=AUDIO_E_BUSY;assert(!pcm_source_after_auth(&ran,1,12,NULL));
    property_connection_error=AUDIO_OK;
    assert(!auth_calls && !ran && !order);
    assert(!pcm_source_after_llcp(&ran) && !ran);
    assert(!pcm_source_after_auth(&ran,1,12,NULL) && !ran && auth_calls==1 && !order);
    claim_result=1;expected_host_due=20000;
    assert(!pcm_source_after_auth(&ran,1,12,NULL) && ran && auth_calls==2 && order==5);
    assert(!pcm_source_after_auth(&ran,1,12,NULL) && auth_calls==2 && order==5);
    order=ran=0;
    assert(!pcm_source_after_llcp(&ran) && ran && order==5);
    assert(!pcm_source_after_auth(&ran,1,12,NULL) && auth_calls==2 && order==5);
    order=ran=0;claim_result=AUDIO_E_STALE;
    assert(pcm_source_after_auth(&ran,1,12,NULL)==AUDIO_E_STALE && !ran && !order);
    claim_result=1;chosen=0;
    assert(pcm_source_after_auth(&ran,1,12,NULL)==AUDIO_E_STATE && !ran && order==1);
    claim_result=0;order=0;expected_host_due=0;
}
#endif
static void post_llcp_source_models(void)
{
    generation=5;stage=8;pcm_attached=1;mailbox.connected=1;mailbox.down=0;stop_requested=0;
    order=0;prefer_entry=0;claim_result=0;chosen=0;expected_host_due=0;
    unsigned ran=99, before=claim_calls;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_OK && !ran && claim_calls==before+1);
    /* Simulate the existing LLCP/RX checkpoint making the prepared frame
     * eligible for this same Host turn. The fixture leaves order zero to
     * distinguish the start of the original poll+flush from the RX work. */
    order=0;claim_result=1;chosen=1;expected_host_due=20000;
    assert(pcm_source_after_llcp(&ran)==AUDIO_OK && ran==1 && order==5);
    assert(source_after_llcp.runs==1 && source_after_llcp.checks==1 && claim_calls==before+2);
    assert(pcm_source_after_llcp(&ran)==AUDIO_OK && claim_calls==before+2); /* no second flush */

    ran=0;order=0;
    stop_requested=1;assert(pcm_source_after_llcp(&ran)==AUDIO_OK);stop_requested=0;
    mailbox.down=1;assert(pcm_source_after_llcp(&ran)==AUDIO_OK);mailbox.down=0;
    mailbox.connected=0;assert(pcm_source_after_llcp(&ran)==AUDIO_OK);mailbox.connected=1;
    stage=99;assert(pcm_source_after_llcp(&ran)==AUDIO_OK);stage=8;
    pcm_attached=0;assert(pcm_source_after_llcp(&ran)==AUDIO_OK);pcm_attached=1;
    assert(claim_calls==before+2 && !ran && !order);

    ++generation;claim_result=0;
    assert(pcm_source_after_llcp(&ran)==AUDIO_OK && !ran && !order);
    assert(source_after_llcp.parent==generation && source_after_llcp.checks==1 && !source_after_llcp.runs);
    claim_result=AUDIO_E_STALE;
    assert(pcm_source_after_llcp(&ran)==AUDIO_E_STALE && !ran && !order);
    claim_result=1;chosen=0;
    assert(pcm_source_after_llcp(&ran)==AUDIO_E_STATE && !ran && order==1);
    claim_result=0;expected_host_due=0;
}
#endif
#endif
static void prepared_entry_models(void)
{
    generation=5;chosen=1;source_result=0;flush_result=AUDIO_OK;rearm_result=AUDIO_OK;
    unsigned ran=99;order=0;prefer_entry=0;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_OK && ran==1 && order==5 && entry_before==1 && !entry_after);
    order=0;prefer_entry=1;expected_host_due=10000;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_OK && ran==1 && order==5 && entry_before==1 && entry_after==1);
    order=0;
    assert(pcm_prepared_source_entry(0,&ran)==AUDIO_OK && !ran && !order && entry_before==2 && entry_after==1 && preference_queries==2);
    order=0;source_result=AUDIO_E_STALE;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_E_STALE && order==1 && entry_after==1);
    order=0;source_result=0;expected_host_due=0;
}
#endif
#ifdef WS63_AUDIO_PCM_CHANNEL_TAIL_RX
static unsigned tail_worker_calls,tail_attempt;
static audio_result tail_worker_result;
audio_result audio_pcm_endpoint_service_channel_tail(uint32_t parent,unsigned *attempted)
{
    assert(parent==generation && !irq && !depth);
    ++tail_worker_calls;*attempted=tail_attempt;return tail_worker_result;
}
static void channel_tail_models(void)
{
    generation=31;stage=8;pcm_attached=1;mailbox.connected=1;mailbox.down=0;stop_requested=0;
    assert(pcm_channel_tail_rx(AUDIO_E_BUSY)==AUDIO_OK);
    assert(pcm_channel_tail_rx(AUDIO_E_SECURITY)==AUDIO_OK);
    stop_requested=1;assert(pcm_channel_tail_rx(AUDIO_OK)==AUDIO_OK);stop_requested=0;
    mailbox.down=1;assert(pcm_channel_tail_rx(AUDIO_OK)==AUDIO_OK);mailbox.down=0;
    mailbox.connected=0;assert(pcm_channel_tail_rx(AUDIO_OK)==AUDIO_OK);mailbox.connected=1;
    stage=99;assert(pcm_channel_tail_rx(AUDIO_OK)==AUDIO_OK);stage=8;
    pcm_attached=0;assert(pcm_channel_tail_rx(AUDIO_OK)==AUDIO_OK);pcm_attached=1;
    assert(!tail_worker_calls);
    assert(pcm_channel_tail_rx(AUDIO_OK)==AUDIO_OK && tail_worker_calls==1);
    tail_attempt=1;tail_worker_result=AUDIO_E_DATA;
    assert(pcm_channel_tail_rx(AUDIO_OK)==AUDIO_E_DATA && tail_worker_calls==2);
    assert(channel_tail_rx.parent==generation && channel_tail_rx.checks==2 && channel_tail_rx.attempts==1);
    ++generation;tail_attempt=0;tail_worker_result=AUDIO_OK;
    assert(pcm_channel_tail_rx(AUDIO_OK)==AUDIO_OK && channel_tail_rx.checks==1 && !channel_tail_rx.attempts);
}
#endif
#ifdef WS63_AUDIO_PCM_TX_RESERVE
/* Startup callback registrations are referenced by the included control
 * model. This test never runs pairing or claims an auth result. */
void ws63_parent_auth_notify(ws63_parent_auth *a,uint16_t conn,const sle_addr_t *addr,
    errcode_t status,const sle_auth_info_evt_t *info)
{ (void)a;(void)conn;(void)addr;(void)status;(void)info;assert(0); }
void ws63_parent_auth_pair_notify(ws63_parent_auth *a,uint16_t conn,const sle_addr_t *addr,errcode_t status)
{ (void)a;(void)conn;(void)addr;(void)status;assert(0); }
audio_result ws63_parent_auth_cancel(ws63_parent_auth *a)
{ (void)a;assert(0);return AUDIO_E_STATE; }
#endif
int main(void)
{
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    /* Actual mailbox guard. No native startup, pairing or transport. */
    generation=9;stage=8;pcm_attached=1;
    mailbox.connected=1;mailbox.conn_id=12;
    parent_auth.generation=9;parent_auth.connection=12;parent_auth.state=WS63_AUTH_CONFIRMED;
    assert(pcm_play_live(9,12) && !pcm_play_live(8,12) && !pcm_play_live(9,13));
    audio_pcm_play_pass pass={.live=pcm_play_live,.parent=9,.connection=12};
    mailbox.down=1;assert(pcm_tail_eligible(&pass)); /* no attempted callback */
    pass.tried=1;assert(!pcm_tail_eligible(&pass));mailbox.down=0;
    assert(pcm_tail_eligible(&pass));
    generation=10;parent_auth.generation=10;assert(!pcm_tail_eligible(&pass));
    generation=9;parent_auth.generation=9;
    stop_requested=1;assert(!pcm_play_live(9,12) && !pcm_tail_eligible(&pass));stop_requested=0;
    mailbox.down=1;assert(!pcm_play_live(9,12));mailbox.down=0;
    mailbox.conn_id=13;assert(!pcm_play_live(9,12));mailbox.conn_id=12;
    parent_auth.state=WS63_AUTH_WAITING;assert(!pcm_play_live(9,12));parent_auth.state=WS63_AUTH_CONFIRMED;
    parent_auth.generation=10;assert(!pcm_play_live(9,12));parent_auth.generation=9;
    property_connection_error=AUDIO_E_BUSY;assert(!pcm_play_live(9,12));property_connection_error=AUDIO_OK;
    assert(pcm_play_live(9,12) && !irq && !depth);
#ifdef WS63_AUDIO_PCM_SOURCE_HANDOFF
    handoff_result=AUDIO_OK;handoff_calls=0;
    for(uint8_t role_case=0;role_case<2u;++role_case) {
        native_role=role_case;
        assert(!pcm_handoff_try(1,0,0) && !source_handoff.pending);
        assert(pcm_handoff_try(1,0,1)==1 && handoff_calls==(unsigned)role_case+1u && source_handoff.pending);
        assert(pcm_handoff_enter()==1 && !source_handoff.pending);
    }
#endif
    return 0;
#endif
#ifdef WS63_AUDIO_PCM_PREPARED_TX_FIRST
    prepared_entry_models();
#endif
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_EARLY
#ifdef WS63_AUDIO_PCM_CLAIM_BEFORE_ROOT_RX
    before_root_claim_models();
#else
    early_claim_models();
#endif
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_LLCP
    post_llcp_source_models();
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
    post_auth_source_models();
#endif
#endif
#ifdef WS63_AUDIO_PCM_CHANNEL_TAIL_RX
    channel_tail_models();
#endif
    assert(legacy_control_models()==0);
    unsigned ran=99;order=chosen=0;source_result=flush_result=AUDIO_OK;
    assert(pcm_priority_pass(&ran,NULL)==0 && !ran && order==1);
    const audio_result allowed[]={AUDIO_OK,AUDIO_E_BUSY,AUDIO_E_NO_CREDIT,AUDIO_E_QUEUE_FULL};
    for(unsigned i=0;i<sizeof(allowed)/sizeof(allowed[0]);i++) {
        order=0;chosen=1;flush_result=allowed[i];
        assert(pcm_priority_pass(&ran,NULL)==0 && ran && order==5);
    }
    order=0;source_result=AUDIO_E_STALE;
    assert(pcm_priority_pass(&ran,NULL)==AUDIO_E_STALE && order==1); /* no flush on producer failure */
    order=0;source_result=AUDIO_OK;flush_result=AUDIO_E_SECURITY;
    assert(pcm_priority_pass(&ran,NULL)==AUDIO_E_SECURITY && order==4);
    order=0;flush_result=AUDIO_OK;rearm_result=AUDIO_E_RESOURCE;
    assert(pcm_priority_pass(&ran,NULL)==AUDIO_E_RESOURCE && order==5);
#ifdef WS63_AUDIO_PCM_SOURCE_HANDOFF
    handoff_models();
#endif
    puts("Actual control priority helper: one original source/flush/brackets then earliest-deadline recheck; endpoint/native transport modeled, no RF");
    return 0;
}
