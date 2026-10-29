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
void audio_service_properties_connection(uint16_t,int);
void audio_service_properties_service(const ssapc_find_service_result_t *,errcode_t);
void audio_service_properties_found(uint8_t,uint16_t,ssapc_find_property_result_t *,errcode_t);
void audio_service_properties_discovered(uint8_t,uint16_t,ssapc_find_structure_result_t *,errcode_t);
void audio_service_properties_read(uint8_t,uint16_t,ssapc_handle_value_t *,errcode_t);
void audio_service_properties_request(uint8_t,uint16_t,ssaps_req_read_cb_t *,errcode_t);
audio_result audio_service_properties_poll(void);
audio_result audio_service_properties_peer(uint8_t,uint16_t);
#endif
