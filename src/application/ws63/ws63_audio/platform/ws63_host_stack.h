#ifndef WS63_HOST_STACK_H
#define WS63_HOST_STACK_H
#include "ws63_audio.h"
audio_result ws63_host_stack_report(void);
/* Diagnostic phase IDs0..5 match audio_operation; 6=steady,7=fault,
 *8=disconnect,9=recovery. Point0=request/before,1=complete/after.
 * Task-only, bounded snapshot; caller rate-limits steady samples. */
audio_result ws63_host_stack_checkpoint(unsigned phase,unsigned point);
#endif
