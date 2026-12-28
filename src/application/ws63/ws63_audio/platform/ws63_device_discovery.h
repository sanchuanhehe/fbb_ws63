#ifndef WS63_DEVICE_DISCOVERY_H
#define WS63_DEVICE_DISCOVERY_H
#include "audio_discovery.h"
#include "sle_device_discovery.h"
/* Extends the existing single registration; never registers a second owner. */
void ws63_device_discovery_callbacks(sle_announce_seek_callbacks_t *);
audio_result ws63_device_discovery_begin(uint32_t generation,unsigned node,uint16_t parent_interval,uint16_t parent_timeout);
#ifdef WS63_AUDIO_DEVICE_SERVER
#define WS63_DEVICE_SERVER_VERSION 2
/* Standard advertisement with the existing known-peer query server. Same
 * callback/queue owner, one boot attempt, no generic incoming/auth/PCM claim. */
audio_result ws63_device_discovery_begin_server(uint32_t generation,uint16_t parent_interval,
    uint16_t parent_timeout,sle_announce_gt_role_t role,const sle_addr_t *local_addr);
/* Callback-safe request-publication fact only; not a parent or radio fence. */
int ws63_device_discovery_parent_admit(uint32_t generation);
/* Owning task: actual enable and remove callbacks, no queued/ambiguous event.
 * The control owner separately checks the real expected parent is still live. */
audio_result ws63_device_discovery_server_quiet(uint32_t generation);
/* Radio resources retired even on a failed/cancelled attempt. Does not clear
 * its fault, prove a parent, or authorize another announce/connection. */
audio_result ws63_device_discovery_server_radio_retired(uint32_t generation);
/* A normal STOP is required for the never-connected watch. A TERMINAL
 * can precede its connection notification, even after REMOVE succeeds. */
audio_result ws63_device_discovery_server_stopped(uint32_t generation);
#endif
audio_result ws63_device_discovery_poll(void);
/* Owner-task request acceptance only; poll still waits real disable/remove. */
audio_result ws63_device_discovery_cancel(void);
int ws63_device_discovery_started(void);
/* Callback copies only a fault flag; a foreign parent is never silently
 * treated as successful radio-only teardown. No connect/pair request here. */
void ws63_device_discovery_connection_seen(void);
void ws63_device_discovery_report(void);
#ifdef WS63_AUDIO_DEVICE_CONNECT
#define WS63_DEVICE_CONNECT_VERSION 2
/* One boot/campaign only. A local candidate hint, never pairing, PCM capability
 * or permission to reuse unlabelled native callbacks. Selection requires the
 * REAL seek-disable completion, an empty copied-event queue and fresh TLVs.
 * Public-address candidates only for the pinned current native binding API.
 * V2 announce/response_us preserve copied CALLBACK ingress, not task processing
 * or RF arrival. Selection/validation cannot extend that source-age TTL. */
typedef struct {
    uint64_t selected_us,announce_us,response_us;
    uint32_t generation,revision;
    sle_addr_t address;
    int16_t rssi;
    uint8_t index;
} ws63_discovered_peer;
audio_result ws63_device_discovery_select(ws63_discovered_peer *);
audio_result ws63_device_discovery_validate(const ws63_discovered_peer *);
#endif
#endif
