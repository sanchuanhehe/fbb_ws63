/* Real bridge/controller-scope code and fake native boundaries; no RF claims. */
#define main retained_native_model
#include "test_native_llcp.c"
#undef main

int main(void)
{
    setup();bind(0,1);bind(1,2);
    uint8_t request[20]={0},candidate[10];
    put32(request+4,0xb007f);put32(request+12,0x1f0001);
    memcpy(candidate,wire_map,10);candidate[2]&=0xbfu;memcpy(lm[0]+95,candidate,10);
    ws63_initial_map_status status,canary;memset(&canary,0xa5,sizeof(canary));status=canary;
    uint32_t scope=ws63_native_llcp_initial_map_enter(1,lm[0],request);
    assert(ws63_native_llcp_initial_map_compare(lm[0]+95,candidate,10,0)==0); /* not armed */
    ws63_native_llcp_initial_map_leave(scope,0);
    irq=1;assert(ws63_native_llcp_initial_map_request(1,1)==AUDIO_E_CONTEXT);irq=0;
    tid=6;assert(ws63_native_llcp_initial_map_request(1,1)==AUDIO_E_CONTEXT);tid=15;
    assert(ws63_native_llcp_initial_map_request(1,9)==AUDIO_E_STALE);
    assert(ws63_native_llcp_initial_map_request(1,0)==AUDIO_E_ARGUMENT && !basic_calls);
    basic_result=-1;assert(ws63_native_llcp_initial_map_request(1,1)==AUDIO_E_RESOURCE);
    assert(ws63_native_llcp_initial_map_read(1,1,&status)==AUDIO_OK && !status.enabled && !status.requested && status.send_result==-1);
    basic_result=0;assert(ws63_native_llcp_initial_map_request(1,1)==AUDIO_OK && basic_calls==2);
    assert(ws63_native_llcp_initial_map_request(1,1)==AUDIO_OK && basic_calls==2); /* no duplicate queue */
    assert(ws63_native_llcp_initial_map_request(2,2)==AUDIO_OK && basic_calls==2);
    assert(ws63_native_llcp_initial_map_read(2,2,&status)==AUDIO_OK && status.role==1 && !status.enabled && !status.requests);
    assert(ws63_native_llcp_initial_map_read(1,2,&status)==AUDIO_E_STALE);
    irq=1;assert(ws63_native_llcp_initial_map_read(1,1,&status)==AUDIO_E_CONTEXT);irq=0;
    tid=6;assert(ws63_native_llcp_initial_map_read(1,1,&status)==AUDIO_E_CONTEXT);
    /* Controller task differs from owning Host; no Host lookup or callback. */
    scope=ws63_native_llcp_initial_map_enter(1,lm[0],request);
    assert(ws63_native_llcp_initial_map_compare(lm[0]+95,candidate,10,7)==7); /* changed native result untouched */
    ws63_native_llcp_initial_map_leave(scope,0);
    scope=ws63_native_llcp_initial_map_enter(1,lm[0],request);
    uint32_t nested=ws63_native_llcp_initial_map_enter(1,lm[0],request);
    assert(ws63_native_llcp_initial_map_compare(lm[0]+95,candidate,10,0)==0);
    ws63_native_llcp_initial_map_leave(nested,0);
    assert(ws63_native_llcp_initial_map_compare(lm[0]+95,candidate,9,0)==0);
    assert(ws63_native_llcp_initial_map_compare(candidate,candidate,10,0)==0); /* wrong current address */
    irq=1;assert(ws63_native_llcp_initial_map_compare(lm[0]+95,candidate,10,0)==0);irq=0;
    tid=7;assert(ws63_native_llcp_initial_map_compare(lm[0]+95,candidate,10,0)==0);tid=6;
    map_pending=1;assert(ws63_native_llcp_initial_map_compare(lm[0]+95,candidate,10,0)==0);map_pending=0;
    assert(ws63_native_llcp_initial_map_compare(lm[0]+95,candidate,10,0)==1);
    assert(ws63_native_llcp_initial_map_compare(lm[0]+95,candidate,10,0)==0); /* one comparison */
    ws63_native_llcp_initial_map_leave(scope,2);tid=15;
    assert(ws63_native_llcp_initial_map_read(1,1,&status)==AUDIO_OK && status.requests==1 && status.actions==2 &&
        status.comparisons==2 && status.forced==1 && status.forwarded==1 && status.forced_forwarded==1 && status.native_result==2);
    ws63_native_map_snapshot snapshot;
    assert(ws63_native_llcp_map_snapshot(1,1,&snapshot)==AUDIO_E_BUSY); /* no fabricated transition */
    /* Actual request/constructor outcomes still don't authorize first_event. */
    ws63_first_map first;
    assert(ws63_native_llcp_first_map(1,1,(audio_radio_instant){2000,0},6000,&first)!=AUDIO_OK);
    uint8_t event[12]={0};put32(event,1000);put16(event+8,1);
    irq=1;evt_task_gle_acb_save_time_info(env[0],event);irq=0;
    ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_QUEUED,1800,candidate,candidate,0);
    assert(ws63_native_llcp_first_map(1,1,(audio_radio_instant){2000,0},6000,&first)==AUDIO_E_BUSY);
    ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_ACK,0,candidate,candidate,1);
    assert(ws63_native_llcp_first_map(1,1,(audio_radio_instant){2000,0},6000,&first)==AUDIO_E_BUSY);
    ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_EFFECTIVE,1800,candidate,candidate,1);
    map_pending=1;assert(ws63_native_llcp_first_map(1,1,(audio_radio_instant){2000,0},6000,&first)==AUDIO_E_BUSY);map_pending=0;
    assert(ws63_native_llcp_first_map(1,1,(audio_radio_instant){1800,0},6000,&first)==AUDIO_OK && first.revision==1 && first.instant==1800);
    assert(ws63_native_llcp_first_map(1,1,(audio_radio_instant){1799,124},2,&first)==AUDIO_E_BUSY);
    assert(ws63_native_llcp_initial_map_request(1,1)==AUDIO_OK && basic_calls==2);
    tid=6;scope=ws63_native_llcp_initial_map_enter(1,lm[0],request);
    assert(ws63_native_llcp_initial_map_compare(lm[0]+95,candidate,10,0)==0);ws63_native_llcp_initial_map_leave(scope,0);tid=15;
    assert(evt_task_gle_acb_destory(1)==17);
    assert(ws63_native_llcp_initial_map_read(1,1,&status)==AUDIO_OK && !status.enabled && status.forced_forwarded==1);
    scope=ws63_native_llcp_initial_map_enter(1,lm[0],request);
    assert(ws63_native_llcp_initial_map_compare(lm[0]+95,candidate,10,0)==0);ws63_native_llcp_initial_map_leave(scope,0);
    assert(ws63_native_llcp_close(1)==AUDIO_OK);
    assert(ws63_native_llcp_initial_map_read(1,1,&status)==AUDIO_E_STATE);
    present[0]=1;bind(0,3);scope=ws63_native_llcp_initial_map_enter(1,lm[0],request);
    assert(ws63_native_llcp_initial_map_compare(lm[0]+95,candidate,10,0)==0);ws63_native_llcp_initial_map_leave(scope,0);
    assert(ws63_native_llcp_initial_map_request(1,1)==AUDIO_E_STALE && basic_calls==2);
    assert(ws63_native_llcp_initial_map_request(1,3)==AUDIO_OK && basic_calls==3);
    /* Active scope can be cancelled but never turned into force/old completion. */
    scope=ws63_native_llcp_initial_map_enter(1,lm[0],request);
    assert(ws63_native_llcp_close(1)==AUDIO_E_BUSY);
    assert(ws63_native_llcp_initial_map_compare(lm[0]+95,candidate,10,0)==0);ws63_native_llcp_initial_map_leave(scope,0);
    assert(ws63_native_llcp_close(1)==AUDIO_OK && !locks && !callbacks);
    puts("Initial-map normal request/scope and real timeline fences: HOST MODEL ONLY");return 0;
}
