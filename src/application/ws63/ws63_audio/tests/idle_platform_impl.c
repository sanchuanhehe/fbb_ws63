/* Compile the actual platform with its private work guard dependencies while
 * the public coordinator fixture retains its ordinary PCM capability set. */
#define WS63_AUDIO_PCM_IDLE_TIMEOUT 1
#define WS63_AUDIO_PCM_RELAY_SOURCE 1
#define WS63_AUDIO_PCM_BODY_TASK_SERVICE 1
#define WS63_AUDIO_PCM_SOURCE_PRIORITY 1
#define WS63_AUDIO_PCM_SOURCE_JOBS 1
#define WS63_AUDIO_PCM_POST_PHASES 1
#define WS63_AUDIO_PCM_SOURCE_BUDGET 1
#define WS63_AUDIO_PCM_SERVICE_TIMING 1
#define WS63_AUDIO_PCM_R1_FAILURES 1
#include "../platform/ws63_platform.c"
