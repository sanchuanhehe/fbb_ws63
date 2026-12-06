#ifndef AUDIO_TEST_LOS_TASK_H
#define AUDIO_TEST_LOS_TASK_H
#include <stdint.h>
/* Host model fields only. Firmware compiles against the real LiteOS header. */
typedef struct { char acName[32];uint32_t uwStackSize,uwPeakUsed,uwCurrUsed,bOvf; } TSK_INFO_S;
uint32_t LOS_TaskInfoGet(uint32_t tid,TSK_INFO_S *info);
uint16_t LOS_TaskPriGet(uint32_t tid);
uint32_t LOS_CurTaskIDGet(void);
#ifdef WS63_AUDIO_PCM_RETIRED_PACING
#define LOS_OK 0
uint32_t LOS_TaskDelay(uint32_t ticks);
#endif
#endif
