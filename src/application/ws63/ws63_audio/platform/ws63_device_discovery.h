#ifndef WS63_DEVICE_DISCOVERY_H
#define WS63_DEVICE_DISCOVERY_H
#include "audio_discovery.h"
#include "sle_device_discovery.h"
/* Extends the existing single registration; never registers a second owner. */
void ws63_device_discovery_callbacks(sle_announce_seek_callbacks_t *);
audio_result ws63_device_discovery_begin(uint32_t generation,unsigned node,uint16_t parent_interval,uint16_t parent_timeout);
audio_result ws63_device_discovery_poll(void);
/* Owner-task request acceptance only; poll still waits real disable/remove. */
audio_result ws63_device_discovery_cancel(void);
int ws63_device_discovery_started(void);
/* Callback copies only a fault flag; a foreign parent is never silently
 * treated as successful radio-only teardown. No connect/pair request here. */
void ws63_device_discovery_connection_seen(void);
void ws63_device_discovery_report(void);
#endif
