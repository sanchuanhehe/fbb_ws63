#ifndef WS63_NATIVE_IOB_FSM_H
#define WS63_NATIVE_IOB_FSM_H
#include <stdint.h>
typedef struct { uint32_t event; int (*action)(void *); } ws63_iob_fsm_action;
typedef struct { uint16_t state,count; const ws63_iob_fsm_action *actions; } ws63_iob_fsm_state;
/* Pinned native FSM ABI; Controller implementation detail. */
const ws63_iob_fsm_state *lm_gle_iob_get_sta_tbl(uint16_t *count);
#endif
