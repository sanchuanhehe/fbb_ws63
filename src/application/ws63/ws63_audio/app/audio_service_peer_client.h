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
#ifdef WS63_AUDIO_PEER_SESSION
/* Minimal standard source identity read (0614/106f), not full MCP support or
 * authentication. Getter publishes only a complete original discovery. */
audio_result audio_service_peer_client_media(uint32_t generation,uint8_t *media);
/* Request-scoped pre-CONFIGURE revalidation, not database rediscovery/TTL or
 * authentication. Reread106f and all originally required AP/group/capability/
 * purpose values into a bounded private staging cache. Publish no replacement
 * identity: require the same selected endpoints and compatible requested PCM.
 * Exact public operation, local1s budget; original cache remains immutable.
 * On failure keep SDK ownership until disconnected/native quiet. */
audio_result audio_service_peer_client_prepare(uint32_t parent,uint32_t revision,
    uint32_t generation,uint32_t token,const audio_pcm_format *,uint8_t local_media,uint64_t now_us);
/* Exact parent/cache revision plus public operation generation/token. Same
 * serialized SDK callback owner, one borrowed response copied per request.
 * Read actual source/sink AP handles after CONFIGURE and compare the accepted
 * format/QoS/source identities semantically. Repeated polls of an operation
 * cannot resubmit reads or extend its local1s budget. No media/ISR callbacks.
 * Fault/cancel retains ownership until actual disconnected/native quiet. */
audio_result audio_service_peer_client_verify(uint32_t parent,uint32_t revision,
    uint32_t generation,uint32_t token,const audio_pcm_format *,uint8_t local_media,uint64_t now_us);
#endif
/* Never clears buffers on timeout/cancel: after real disconnected/native quiet,
 * report bounded metadata/values in task context once, then retire the cache. */
audio_result audio_service_peer_client_retire(uint16_t conn,uint16_t lcid,uint32_t generation);
#endif
