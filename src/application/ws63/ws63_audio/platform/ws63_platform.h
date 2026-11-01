#ifndef WS63_PLATFORM_H
#define WS63_PLATFORM_H
#include "ws63_audio_backend.h"
/* Private bootstrap boundary. Invoke attach only after normal service/property
 * discovery and the single actual session binding. All polls on that Host task.
 * Application callbacks are emitted by audio_poll, never inside native RX. */
audio_result audio_ws63_host_attach(uint8_t role,int initiator);
audio_result audio_ws63_host_poll(void);
#endif
