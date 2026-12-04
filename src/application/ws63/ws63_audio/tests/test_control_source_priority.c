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
static unsigned prefer_entry,entry_before,entry_after,preference_queries,root_seen;
audio_result audio_pcm_endpoint_prepared_tx_first(uint32_t parent,unsigned *out,uint64_t *host_due)
{
    assert(parent==generation && out && host_due && !order);
    ++preference_queries;*out=prefer_entry;*host_due=10000;return AUDIO_OK;
}
audio_result audio_service_session_body_task_service(unsigned boundary)
{
    assert(boundary==0 && !root_seen);
    root_seen=1;
    if(!order)++entry_before;
    else {assert(order==5);++entry_after;}
    return AUDIO_OK;
}
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_EARLY
static unsigned claims_before,claims_after;
static int claim_before_result,claim_after_result;
int audio_pcm_endpoint_claim_prepared(uint32_t parent,uint64_t *host_due)
{
    assert(parent==generation && host_due && !order);
    if(root_seen)++claims_after;
    else ++claims_before;
    int result=root_seen?claim_after_result:claim_before_result;
    if(result>0)*host_due=20000;
    return result;
}
static void early_claim_models(void)
{
    unsigned ran=99;
    entry_before=entry_after=claims_before=claims_after=0;
    order=root_seen=0;prefer_entry=0;chosen=1;
    claim_before_result=1;expected_host_due=20000;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_OK && ran==1 && order==5);
    assert(!entry_before && entry_after==1 && claims_before==1 && !claims_after);

    /* Urgent RX or an unfinished source can defer the first claim. */
    order=root_seen=0;claim_before_result=0;claim_after_result=1;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_OK && ran==1 && order==5);
    assert(entry_before==1 && entry_after==1 && claims_before==2 && claims_after==1);

    order=root_seen=0;claim_after_result=0;chosen=0;expected_host_due=0;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_OK && !ran && order==1);
    assert(entry_before==2 && entry_after==1 && claims_before==3 && claims_after==2);

    order=root_seen=0;claim_before_result=AUDIO_E_STALE;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_E_STALE && !ran && !order);
    assert(!root_seen && claims_before==4 && claims_after==2);

    order=root_seen=0;claim_before_result=0;claim_after_result=AUDIO_E_STALE;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_E_STALE && !ran && !order);
    assert(root_seen && entry_before==3 && claims_before==5 && claims_after==3);

    order=root_seen=0;prefer_entry=1;chosen=1;expected_host_due=10000;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_OK && ran==1 && order==5);
    assert(entry_after==2 && claims_before==5 && claims_after==3);
    order=root_seen=0;assert(pcm_prepared_source_entry(0,&ran)==AUDIO_OK && !ran && !order);
    assert(entry_before==4 && claims_before==5 && claims_after==3);
    claim_after_result=0;expected_host_due=0;
}
#endif
static void prepared_entry_models(void)
{
    generation=5;chosen=1;source_result=0;flush_result=AUDIO_OK;rearm_result=AUDIO_OK;
    unsigned ran=99;order=root_seen=0;prefer_entry=0;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_OK && ran==1 && order==5 && entry_before==1 && !entry_after);
    order=root_seen=0;prefer_entry=1;expected_host_due=10000;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_OK && ran==1 && order==5 && entry_before==1 && entry_after==1);
    order=root_seen=0;
    assert(pcm_prepared_source_entry(0,&ran)==AUDIO_OK && !ran && !order && entry_before==2 && entry_after==1 && preference_queries==2);
    order=root_seen=0;source_result=AUDIO_E_STALE;
    assert(pcm_prepared_source_entry(1,&ran)==AUDIO_E_STALE && order==1 && entry_after==1);
    order=0;source_result=0;expected_host_due=0;
}
#endif
int main(void)
{
#ifdef WS63_AUDIO_PCM_PREPARED_TX_FIRST
    prepared_entry_models();
#endif
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_EARLY
    early_claim_models();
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
