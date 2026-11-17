#ifndef WS63_PCM_SOURCE_H
#define WS63_PCM_SOURCE_H
#include <stdint.h>
#ifdef WS63_AUDIO_PCM_SOURCE_BUDGET
/* Declared experimental due->Host-return policy, never a verified bound. */
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
#include "audio_ws63_profile.h"
enum { WS63_PCM_SOURCE_JOB_US=AUDIO_WS63_PERIODIC_SOURCE_WORK_US };
#else
enum { WS63_PCM_SOURCE_JOB_US=3000 };
#endif
#endif
/* Local digital-source preparation policy, never an advertised radio mode.
 * lead is time BEFORE the predicted next producer invocation. The initial
 * source phase is producer + period - lead. No ongoing clock discipline. */
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
#define WS63_PCM_SOURCE_POLICY "pcm_source_policy=radio-collection-conditional"
#elif defined(WS63_AUDIO_PCM_SOURCE_5MS_LEAD)
#ifndef WS63_AUDIO_PCM_20MS_EXPERIMENT
#error "5ms source lead requires explicit20ms PCM experiment"
#endif
#define WS63_PCM_SOURCE_POLICY "pcm_source_policy=lead5ms20"
#else
#define WS63_PCM_SOURCE_POLICY "pcm_source_policy=half"
#endif
static inline uint32_t ws63_pcm_source_lead_us(uint32_t period)
{
    if(period!=10000u && period!=20000u)return 0;
#ifdef WS63_AUDIO_PCM_SOURCE_5MS_LEAD
    if(period==20000u)return 5000u;
#endif
    return period/2u;
}
#endif
