#ifndef AUDIO_SERVICE_PEER_CLIENT_H
#define AUDIO_SERVICE_PEER_CLIENT_H
#include "audio_service_peer.h"
#include "sle_ssap_client.h"

/* Private adapter for the SAME registered SSAP callbacks/Host owner. No
 * callback registration, native protocol instance or media backend is created.
 * Must begin on the bound Host task BEFORE the existing primary-service query.
 * One tokenless SDK operation at a time. Its connection/generation is LOCAL
 * ownership, not a native callback token. Reuse requires actual disconnected
 * state plus native SDK producer/consumer AND SSAP quiescence. */
int audio_service_peer_client_active(void);
audio_result audio_service_peer_client_begin(uint8_t client,uint16_t conn,uint16_t lcid,
    uint32_t generation,const audio_pcm_format *,uint8_t directions,uint64_t now_us);
void audio_service_peer_client_service(const ssapc_find_service_result_t *,errcode_t);
void audio_service_peer_client_found(uint8_t,uint16_t,const ssapc_find_property_result_t *,errcode_t);
void audio_service_peer_client_discovered(uint8_t,uint16_t,const ssapc_find_structure_result_t *,errcode_t);
void audio_service_peer_client_read(uint8_t,uint16_t,const ssapc_handle_value_t *,errcode_t);
void audio_service_peer_client_disconnected(uint16_t,uint32_t);
audio_result audio_service_peer_client_poll(uint64_t now_us);
audio_result audio_service_peer_client_cancel(void);
audio_result audio_service_peer_client_snapshot(uint32_t generation,audio_as_peer_selection *,uint32_t *revision);
/* Never clears buffers on timeout/cancel: after real disconnected/native quiet,
 * report bounded metadata/values in task context once, then retire the cache. */
audio_result audio_service_peer_client_retire(uint16_t conn,uint16_t lcid,uint32_t generation);
#endif
