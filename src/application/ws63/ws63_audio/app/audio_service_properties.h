#ifndef AUDIO_SERVICE_PROPERTIES_H
#define AUDIO_SERVICE_PROPERTIES_H
#include "ws63_audio.h"
#include "sle_ssap_server.h"
#include "sle_ssap_client.h"
/* Explicit partial service integration campaign; capability reads do not
 * enable the public PCM backend or accept a stream configuration. */
audio_result audio_service_properties_access(uint8_t,uint16_t);
audio_result audio_service_properties_ready(uint8_t);
int audio_service_properties_started(uint8_t,uint16_t,errcode_t);
audio_result audio_service_properties_connection(uint16_t conn,int connected,uint32_t generation);
/* Native callback producer: bounded copied transitions, including in ISR.
 * Host drains even during fault cleanup. Only the drain adopts Host ownership. */
audio_result audio_service_properties_post_connection(uint16_t conn,int connected,uint32_t generation);
audio_result audio_service_properties_connections_poll(void);
/* Call after actual native SSAP binding; records the LCID used at retirement. */
audio_result audio_service_properties_bind(uint16_t conn,uint16_t lcid,uint32_t generation);
/* Exact old peer, disconnected, owning Host task and native SSAP quiescent.
 * Cancel copied read IDs without sending them; retain local service state. */
audio_result audio_service_properties_retire(uint16_t conn,uint16_t lcid,uint32_t generation);
/* Failed connection before LCID bind. Exact conn/generation and peer watch
 * must be disconnected/quiescent; caller first drains native notification/HCI
 *queues and verifies native parent absence. Also accepts never-CONNECTED
 *connFFFF only with an inactive older cache and exact quiet pre-watch/Host
 *owner; burns a generation tombstone, never fabricates a connection. Queued
 *transitions prevent publication. Never substitutes for bound retire. */
audio_result audio_service_properties_retire_unbound(uint16_t conn,uint32_t generation,const uint8_t peer[6]);
void audio_service_properties_service(const ssapc_find_service_result_t *,errcode_t);
void audio_service_properties_found(uint8_t,uint16_t,ssapc_find_property_result_t *,errcode_t);
void audio_service_properties_discovered(uint8_t,uint16_t,ssapc_find_structure_result_t *,errcode_t);
void audio_service_properties_read(uint8_t,uint16_t,ssapc_handle_value_t *,errcode_t);
void audio_service_properties_request(uint8_t,uint16_t,ssaps_req_read_cb_t *,errcode_t);
audio_result audio_service_properties_poll(void);
audio_result audio_service_properties_peer(uint8_t,uint16_t);
#ifdef WS63_AUDIO_PEER_DISCOVERY
#include "audio_service_peer.h"
/* Explicit alternative to the fixed-property fixture, same callback owner.
 * Begin before primary discovery; result is a peer identity/compatibility
 * snapshot, never configuration or Controller admission. */
audio_result audio_service_properties_discovery_begin(uint8_t client,uint16_t conn,uint32_t generation,
    const audio_pcm_format *,uint8_t directions,uint64_t now_us);
audio_result audio_service_properties_discovery_poll(uint64_t now_us);
audio_result audio_service_properties_discovery_snapshot(uint32_t generation,audio_as_peer_selection *,uint32_t *revision);
#ifdef WS63_AUDIO_PEER_SESSION
audio_result audio_service_properties_discovery_media(uint32_t generation,uint8_t *);
audio_result audio_service_properties_discovery_prepare(uint32_t parent,uint32_t revision,
    uint32_t generation,uint32_t token,const audio_pcm_format *,uint8_t local_media,uint64_t now_us);
audio_result audio_service_properties_discovery_verify(uint32_t parent,uint32_t revision,
    uint32_t generation,uint32_t token,const audio_pcm_format *,uint8_t local_media,uint64_t now_us);
#endif
#endif
#ifdef WS63_AUDIO_PARENT_AUTH
/* One actual post-discovery capability read per parent generation. These are
 * semantic compatibility checks, not a security certificate: caller checks live parent
 * security before request and before accepting completion. Only UUID101a/1020;
 * native callback has no transaction token, so previous notifications must drain.
 * A failed/timed-out request stays owned until the normal disconnected retire.
 * begin OK means SDK accepted; poll OK means task-validated copied response. */
audio_result audio_service_properties_recheck_begin(uint8_t client,uint16_t conn,
    uint32_t generation,uint16_t uuid,uint64_t now_us);
audio_result audio_service_properties_recheck_poll(uint16_t conn,uint32_t generation,uint64_t now_us);
#endif
#ifdef WS63_AUDIO_SERVICE_CONFIG
uint8_t audio_service_properties_peer_media(void);
#ifdef WS63_AUDIO_QUERY_PEER_SOURCE
audio_result audio_service_properties_query_peer_source(uint8_t client,uint16_t conn,
    uint32_t generation,uint64_t now_ms,uint8_t *media);
#endif
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
/* Only the verified sink identity. Does not imply full 0606 capabilities,
 * successful configuration or a media path. Media is a distinct 106f value. */
typedef struct { uint16_t handle;uint8_t group,ap; } audio_service_sink_identity;
audio_result audio_service_properties_peer_sink(uint16_t lcid,uint32_t generation,uint8_t media,
    audio_service_sink_identity *out);
#endif
audio_result audio_service_properties_check_ap(uint8_t client,uint16_t conn,uint8_t ap,
    const uint8_t *expected,size_t length,unsigned step);
#endif
#endif
