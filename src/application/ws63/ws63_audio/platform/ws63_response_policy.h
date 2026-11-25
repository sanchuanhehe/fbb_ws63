#ifndef WS63_RESPONSE_POLICY_H
#define WS63_RESPONSE_POLICY_H
/* Creation-time experiment only, never a radio/Host response-time guarantee.
 * Keep the existing default and leave SWT/BT/FRW and all other tasks alone. */
#if defined(WS63_AUDIO_PCM_RESPONSE_PRIORITY) && defined(WS63_AUDIO_PCM_RELAY_READY_PRIORITY)
#error Select one creation-time priority experiment
#endif
#ifdef WS63_AUDIO_PCM_RELAY_READY_PRIORITY
/* Isolate producer readiness relative to the SAME Host11. Controller/BT1,
 * timers and other tasks are untouched. The pending lease still fences public
 * publication. The optional scratch-only preparation has its own borrow. */
enum { WS63_AUDIO_HOST_PRIORITY=11,WS63_AUDIO_RELAY_PRIORITY=10 };
#elif defined(WS63_AUDIO_PCM_RESPONSE_PRIORITY)
enum { WS63_AUDIO_HOST_PRIORITY=2,WS63_AUDIO_RELAY_PRIORITY=3 };
#else
enum { WS63_AUDIO_HOST_PRIORITY=11,WS63_AUDIO_RELAY_PRIORITY=25 };
#endif
#endif
