#ifndef MODEL_CMSIS_OS2_H
#define MODEL_CMSIS_OS2_H
#include <stdint.h>
typedef void *osTimerId_t;
typedef void (*osTimerFunc_t)(void *);
typedef enum { osTimerOnce=0,osTimerPeriodic=1 } osTimerType_t;
typedef enum { osOK=0,osError=-1,osErrorResource=-3 } osStatus_t;
typedef struct { const char *name;uint32_t attr_bits;void *cb_mem;uint32_t cb_size; } osTimerAttr_t;
osTimerId_t osTimerNew(osTimerFunc_t,osTimerType_t,void *,const osTimerAttr_t *);
osStatus_t osTimerStart(osTimerId_t,uint32_t);
osStatus_t osTimerDelete(osTimerId_t);
#endif
