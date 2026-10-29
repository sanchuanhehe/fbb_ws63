#ifndef WS63_NATIVE_SERVICE_H
#define WS63_NATIVE_SERVICE_H
#include "ws63_audio.h"
/* Pinned native DB registration adapter, single Host task. Prepare before
 * starting a service with the normal SDK builder. Only explicitly claimed
 * standard members are typed; all other native registrations pass through.
 * This does not grant method access, advertise PCM readiness or send events.
 * Caller must check resolve after the actual service-start callback and must
 * delete the native service before forget. No Controller/DB pointer escapes. */
enum { WS63_SERVICE_METHOD=3, WS63_SERVICE_EVENT=4, WS63_SERVICE_MEMBERS=4 };
audio_result ws63_native_service_prepare(uint16_t service_uuid,uint16_t member_uuid,uint8_t category);
audio_result ws63_native_service_resolve(uint16_t service_uuid,uint16_t member_uuid,uint16_t *handle);
audio_result ws63_native_service_forget(void);
/* Exact same-object native call interception; original remains an alias. */
uint16_t cs_reg_character(void *service,void *member);
/* Pinned same-object encoder interception; native payload ownership unchanged. */
uint16_t ws63_native_service_encode(void *,uint8_t *,uint16_t,uint8_t,uint8_t)
    __asm__("ssapc_encode_discovery_service.isra.12");
#endif
