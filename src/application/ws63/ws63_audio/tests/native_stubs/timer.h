#ifndef WS63_TEST_TIMER_H
#define WS63_TEST_TIMER_H
#include <stdint.h>
typedef void *timer_handle_t;
typedef void (*timer_callback_t)(uintptr_t);
typedef unsigned timer_index_t;
#define TIMER_INDEX_1 1u
#define ERRCODE_SUCC 0u
unsigned uapi_timer_create(timer_index_t,timer_handle_t *);
unsigned uapi_timer_start(timer_handle_t,uint32_t,timer_callback_t,uintptr_t);
unsigned uapi_timer_stop(timer_handle_t);
uint32_t uapi_timer_get_max_us(void);
#endif
