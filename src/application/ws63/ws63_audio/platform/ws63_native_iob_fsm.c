/* Formal-only extension of the pinned native IOB state table.
 * Keep native actions and completion ownership. Local stop must also work
 * while waiting for peer ACK after its required parent has disappeared. */
#include "ws63_native_iob_fsm.h"
#include <stddef.h>
extern int lm_gle_llcp_iob_terminate_act(void *);
extern int lm_gle_iob_disc_with_terminate_act(void *);
extern int lm_gle_iob_disc_without_terminate_act(void *);
extern int lm_gle_iob_terminate_to_act(void *);
extern int lm_gle_iob_terminate_ack_act(void *);
extern int lm_gle_iob_event_sched_stop_act(void *);
extern void btc_timer_cancel(uint32_t event,uint32_t destination);
#ifndef WS63_AUDIO_NATIVE_TEST
_Static_assert(sizeof(ws63_iob_fsm_action)==8 && sizeof(ws63_iob_fsm_state)==8,"pinned RV32 FSM ABI");
_Static_assert(offsetof(ws63_iob_fsm_state,actions)==4,"pinned table offset");
#endif
int ws63_iob_local_stop_wait_ack(void *message)
{
    if(!message) return 0;
    const uint8_t *m=message;uint16_t handle=(uint16_t)(m[12]|((uint16_t)m[13]<<8));
    btc_timer_cancel(0xb0044,0x200000u|handle);
    /* Native state78/service cleanup and asynchronous event stop.
     * Neither a synthetic peer termination nor an ACK notification. */
    return lm_gle_iob_disc_without_terminate_act(message);
}
static int already_stopping(void *message) { (void)message;return 0; }
static const ws63_iob_fsm_action connected[]={
    {0x6004c,lm_gle_llcp_iob_terminate_act},
    {0xb0049,lm_gle_iob_disc_with_terminate_act},
    {0xb004a,lm_gle_iob_disc_without_terminate_act},
};
static const ws63_iob_fsm_action wait_ack[]={
    {0xb0044,lm_gle_iob_terminate_to_act},
    {0xb0048,lm_gle_iob_terminate_ack_act},
    {0x6004c,lm_gle_llcp_iob_terminate_act},
    {0xb004a,ws63_iob_local_stop_wait_ack},
};
static const ws63_iob_fsm_action wait_stop[]={
    {0xb004b,lm_gle_iob_event_sched_stop_act},
    {0xb004a,already_stopping},
};
static const ws63_iob_fsm_state states[]={
    {74,3,connected},{77,4,wait_ack},{78,2,wait_stop},
};
const ws63_iob_fsm_state *lm_gle_iob_get_sta_tbl(uint16_t *count)
{ *count=3;return states; }
