#ifndef AUDIO_SERVICE_SESSION_H
#define AUDIO_SERVICE_SESSION_H
#include "audio_service_owner.h"
/* Explicit partial configuration campaign. Identity attributes describe the
 * real deterministic PCM source below; full MCP controls are still pending. */
uint8_t audio_service_session_media(void);
const char *audio_service_session_name(void);
audio_result audio_service_session_render(uint64_t sample,uint8_t *,size_t);
audio_result audio_service_session_bind(uint16_t lcid,uint32_t generation,uint8_t peer_media);
void audio_service_session_close(void);
uint8_t audio_service_session_access(uint16_t handle);
uint8_t audio_service_session_method(uint16_t handle,int command,const uint8_t *,uint16_t,uint8_t *,uint16_t *);
void audio_service_session_complete(uint32_t,uint16_t,audio_result,uint8_t,const uint8_t *,uint16_t);
audio_result audio_service_session_ap(uint8_t ap,uint8_t *,size_t,size_t *);
audio_result audio_service_session_peer(uint8_t client,uint16_t connection);
#endif
