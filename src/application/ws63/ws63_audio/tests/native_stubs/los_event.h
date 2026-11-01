#ifndef TEST_LOS_EVENT_H
#define TEST_LOS_EVENT_H
/* Behavioral fake only; not a claimed device ABI layout. */
typedef struct { unsigned bits; } EVENT_CB_S;
#define LOS_OK 0u
#define LOS_WAITMODE_OR 2u
#define LOS_WAITMODE_CLR 1u
#define LOS_ERRNO_EVENT_READ_TIMEOUT 0x02001c03u
unsigned LOS_EventInit(EVENT_CB_S *);
unsigned LOS_EventWrite(EVENT_CB_S *,unsigned);
unsigned LOS_EventRead(EVENT_CB_S *,unsigned,unsigned,unsigned);
#endif
