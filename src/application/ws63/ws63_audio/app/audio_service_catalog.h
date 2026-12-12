#ifndef AUDIO_SERVICE_CATALOG_H
#define AUDIO_SERVICE_CATALOG_H
#include "sle_ssap_client.h"
#include "ws63_audio.h"
/* Explicit two-board typed-discovery fixture. No PCM service admission. */
audio_result audio_service_catalog_start(uint8_t server);
void audio_service_catalog_started(uint8_t server,uint16_t handle,errcode_t status);
audio_result audio_service_catalog_ready(void);
void audio_service_catalog_service(const ssapc_find_service_result_t *,errcode_t);
audio_result audio_service_catalog_bind(uint16_t lcid,uint32_t generation);
/* Owning Host task; native SSAP must already be quiescent. Clears only peer
 * discovery, keeps local DB/faults and strictly increasing generation history. */
audio_result audio_service_catalog_retire(uint16_t lcid,uint32_t generation);
audio_result audio_service_catalog_peer(uint16_t lcid);
/* Reverse control shares the source query's primary enumeration and deadline.
 * Only the current owner's non-overlapping 0605 range may supply handles. */
audio_result audio_service_catalog_peer_control(uint16_t lcid,uint32_t generation,
    uint16_t media_first,uint16_t media_last);
/* A typed control range is available only after both member discoveries.
 * No second primary query, no inference from the order of peer handles. */
typedef struct { uint16_t first,last,method,event; } audio_service_control_handles;
audio_result audio_service_catalog_peer_handles(uint16_t lcid,uint32_t generation,
    audio_service_control_handles *out);
audio_result audio_service_catalog_methods(uint16_t *local,uint16_t *peer);
audio_result audio_service_catalog_local_method(uint16_t lcid,uint32_t generation,uint16_t *method);
audio_result audio_service_catalog_events(uint16_t *local,uint16_t *peer);
#endif
