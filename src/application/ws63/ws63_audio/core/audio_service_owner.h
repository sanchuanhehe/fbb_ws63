#ifndef AUDIO_SERVICE_OWNER_H
#define AUDIO_SERVICE_OWNER_H
#include "audio_service_config.h"
/* One serialized Host owner per actual SSAP connection. No ISO is owned here
 * yet: OPEN/START/STOP reject until the lifecycle backend is installed.
 * AP1 is the local source; AP2 is a sink for the discovered peer source.
 * Identities must come from actual registered/discovered media instances,
 * never from parsing the request that is being authorized. */
typedef struct {
    uint32_t generation;
    uint16_t method,maximum;
    uint8_t local_media,peer_media,active;
    audio_as_configuration ap[2];
} audio_as_owner;
audio_result audio_as_owner_open(audio_as_owner *,uint32_t generation,uint16_t method,
    uint16_t maximum_sdu,uint8_t local_media,uint8_t peer_media);
void audio_as_owner_close(audio_as_owner *);
/* Return a standard SSAP error, or0 with a complete table17 response. Caller
 * must have reserved a method response slot, run on the Host task and checked
 * actual link/handle permissions. Output length is input capacity. No state
 * changes on malformed/command/stale/short-response requests. On success the
 * buffer and per-AP configuration are owned by caller/session respectively.
 * A transport failure after commit requires normal channel teardown. */
uint8_t audio_as_owner_method(audio_as_owner *,uint32_t generation,uint16_t handle,int command,
    const uint8_t *,uint16_t,uint8_t *,uint16_t *);
audio_result audio_as_owner_read(const audio_as_owner *,uint32_t generation,uint8_t ap,
    uint8_t *,size_t,size_t *);
#endif
