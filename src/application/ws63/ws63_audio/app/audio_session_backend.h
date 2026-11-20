#ifndef AUDIO_SESSION_BACKEND_H
#define AUDIO_SESSION_BACKEND_H
#include "ws63_audio_backend.h"
#include "ws63_start_observation.h"
/* One serialized Host worker; the platform enforces its task identity. This
 * coordinator uses the actual service owner, never Controller addresses or
 * synthetic completion. The connection bootstrap supplies verified discovery. */
typedef struct {
#ifdef WS63_AUDIO_PCM_RX_TASK_DISPATCH
    long rx_task_owner; /* actual attach task; no ISR/foreign-task callbacks */
#endif
    audio_context *context;
    uint32_t parent_generation,generation,token,epoch,start_rejections;
    audio_operation operation;
    audio_pcm_format requested_format;
    uint64_t phase_deadline;
    uint8_t attached,initiator,role,active,step,released,reconfiguring,follow;
    audio_result fault;
    uint32_t fault_site; /* first fault() source line; diagnostic, no clock */
    uint32_t stale_ingress;
    ws63_start_observation start_observation;
} audio_session_backend;
audio_result audio_session_backend_attach(audio_session_backend *,audio_context *,uint8_t role,int initiator);
audio_result audio_session_backend_request(void *,audio_operation,uint32_t,uint32_t,const audio_pcm_format *);
audio_result audio_session_backend_transmit(void *,uint32_t,uint32_t,const uint8_t *,uint16_t,uint64_t);
audio_result audio_session_backend_transmit_origin(void *,uint32_t,uint32_t,const uint8_t *,uint16_t,uint64_t,uint64_t);
audio_result audio_session_backend_poll(audio_session_backend *);
audio_result audio_session_backend_follow(audio_session_backend *,int enable);
audio_result audio_session_backend_peer_format(audio_session_backend *,audio_pcm_format *);
/* Does not initiate cleanup/reconnection. Exact old parent must be fully
 * detached and core drained; failures retain every field and resource. */
audio_result audio_session_backend_rearm(audio_session_backend *,uint32_t parent_generation);
/* Value-only, exact stream; no wait, callbacks or ownership mutation. Platform
 * wrapper enforces the actual Host task. Errors leave output unchanged. */
audio_result audio_session_backend_start_observe(const audio_session_backend *,uint32_t,ws63_start_observation *);
#endif
