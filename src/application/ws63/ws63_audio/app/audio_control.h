#ifndef WS63_AUDIO_CONTROL_H
#define WS63_AUDIO_CONTROL_H
#include "ws63_audio.h"
void ws63_audio_control_init(void);
void ws63_audio_control_poll(void *unused);
void ws63_audio_control_log_map(const char *tag,unsigned sample);
void ws63_audio_control_log_map_selected(const char *tag,unsigned sample,unsigned revision);
/* Recovery-enabled PCM candidate: asynchronous stop/cancel request, task or
 * application callback only. Active single-cycle PCM uses STOP/RELEASE; partial
 * setup and the automatic-restart diagnostic fixture still fault/retire.
 * Before successful control initialization returns AUDIO_E_STATE without
 * latching intent or waking work. Acceptance is not a completion event. */
audio_result ws63_audio_control_request_stop(void);
#endif
