#include "ws63_native_iob_fsm.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static unsigned called[6],cancelled,require_cancel;
int lm_gle_llcp_iob_terminate_act(void *m) { assert(m);++called[0];return 0; }
int lm_gle_iob_disc_with_terminate_act(void *m) { assert(m);++called[1];return 0; }
int lm_gle_iob_disc_without_terminate_act(void *m)
{ assert(m);if(require_cancel) assert(cancelled==1);++called[2];return 0; }
int lm_gle_iob_terminate_to_act(void *m) { assert(m);++called[3];return 0; }
int lm_gle_iob_terminate_ack_act(void *m) { assert(m);++called[4];return 0; }
int lm_gle_iob_event_sched_stop_act(void *m) { assert(m);++called[5];return 0; }
void btc_timer_cancel(uint32_t event,uint32_t destination)
{ assert(event==0xb0044 && destination==0x200123 && !called[2]);++cancelled; }
static int dispatch(uint16_t state,uint32_t event,void *m)
{
    uint16_t count=0;const ws63_iob_fsm_state *s=lm_gle_iob_get_sta_tbl(&count);
    for(unsigned n=0;n<count;n++) if(s[n].state==state)
        for(unsigned j=0;j<s[n].count;j++) if(s[n].actions[j].event==event) return s[n].actions[j].action(m);
    return -1;
}
int main(void)
{
    uint8_t message[21]={0};message[12]=0x23;message[13]=1;message[20]=0x16;
    /* Full normal terminate sequence still uses the original actions. */
    assert(dispatch(74,0xb0049,message)==0 && called[1]==1 && !cancelled);
    assert(dispatch(77,0xb0048,message)==0 && called[4]==1);
    assert(dispatch(78,0xb004b,message)==0 && called[5]==1);
    memset(called,0,sizeof(called));
    require_cancel=1;
    assert(dispatch(77,0xb004a,message)==0 && called[2]==1 && cancelled==1);
    assert(!called[0] && !called[3] && !called[4] && !called[5]);
    /* Repeated local stop while awaiting native stop completion is a no-op;
     * it must not submit a second scheduler stop or free the environment. */
    assert(dispatch(78,0xb004a,message)==0 && called[2]==1 && !called[5]);
    assert(dispatch(78,0xb004b,message)==0 && called[5]==1);
    require_cancel=0;memset(called,0,sizeof(called));
    assert(dispatch(74,0xb004a,message)==0 && called[2]==1);
    assert(dispatch(74,0x6004c,message)==0 && called[0]==1);
    assert(dispatch(77,0x6004c,message)==0 && called[0]==2);
    assert(dispatch(77,0xb0044,message)==0 && called[3]==1);
    assert(dispatch(74,0xb0048,message)==-1);
    assert(dispatch(78,0xb0049,message)==-1);
    puts("PASS native FSM model: local parent-loss stop in WAIT_ACK cancels timer; no peer ACK; completion stays native");
    return 0;
}
