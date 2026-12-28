#ifndef WS63_VENDOR_TURN_H
#define WS63_VENDOR_TURN_H
#ifdef WS63_AUDIO_VENDOR_TURN
#include <stdint.h>
#if WS63_AUDIO_VENDOR_TURN != 1 || WS63_AUDIO_QUERY_RESTART != 1 || defined(WS63_AUDIO_PCM_1440_SESSION)
#error Single protected T restart diagnostic only
#endif

/* A single installation. The native owner calls *_locked with IRQs excluded.
 * The diagnostic never follows a descriptor, calls the radio or controls a result. */
#define WS63_TURN_STAT_RETURN 8u
enum { WS63_TURN_LIMIT=768, WS63_TURN_WORDS=6, WS63_TURN_PER_LINE=6 };
typedef struct {
    uint32_t generation, installation, count, errors, overflow;
    uint16_t handle, closed;
    uint16_t rows[WS63_TURN_LIMIT][WS63_TURN_WORDS];
} ws63_turn_log;
void ws63_turn_arm_locked(void *,uint16_t,uint32_t,uint32_t);
void ws63_turn_retire_locked(void *,uint32_t,uint32_t);
void ws63_turn_rx_locked(void *,uint32_t,uint16_t,uint16_t,uint16_t);
void ws63_turn_stats_clock(uint32_t);
int ws63_turn_owns_walk_locked(void *);
void ws63_turn_first_locked(void *,uint32_t,uint16_t,uint32_t,void *,uint16_t);
void ws63_turn_free_locked(void *,uint32_t,uint16_t,uint32_t,void *,uint16_t);
const ws63_turn_log *ws63_turn_closed(uint32_t,uint16_t);
int evt_task_gle_iob_isr_cbk(uint8_t,void *,const void *);
unsigned evt_task_gle_iob_flush_and_free_txnode(void *,unsigned);
unsigned evt_task_gle_iob_status(void *);
unsigned native_evt_task_gle_iob_flush_and_free_txnode(void *,unsigned);
void evt_task_gle_iob_statistics(void *);
#endif
#endif
