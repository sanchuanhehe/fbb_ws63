#ifndef WS63_RESPONSE_POLICY_H
#define WS63_RESPONSE_POLICY_H
/* Creation-time experiment only, never a radio/Host response-time guarantee.
 * Keep the existing default and leave SWT/BT/FRW and all other tasks alone. */
#ifdef WS63_AUDIO_PCM_RESPONSE_PRIORITY
enum { WS63_AUDIO_HOST_PRIORITY=2,WS63_AUDIO_RELAY_PRIORITY=3 };
#else
enum { WS63_AUDIO_HOST_PRIORITY=11,WS63_AUDIO_RELAY_PRIORITY=25 };
#endif
#endif
