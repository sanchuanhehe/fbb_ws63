#ifndef WS63_PLATFORM_H
#define WS63_PLATFORM_H
#include "ws63_audio_backend.h"
/* Private bootstrap boundary. Invoke attach only after normal service/property
 * discovery and the single actual session binding. All polls on that Host task.
 * Application callbacks are emitted by audio_poll, never inside native RX. */
audio_result audio_ws63_host_attach(uint8_t role,int initiator);
audio_result audio_ws63_host_poll(void);
/* Host owner only; no reconnect/forced release. Old parent transports, media
 * and public callback ownership must all be quiescent. Then a new parent and
 * normal discovery/configuration are still required. */
audio_result audio_ws63_host_rearm(uint32_t retired_parent_generation);
/* Read-only admission: a fresh backend attachment, idle disconnected core and
 * exact parent must exist before a parked endpoint may issue DISCOVER. */
audio_result audio_ws63_host_ready(uint32_t parent_generation);
#endif
