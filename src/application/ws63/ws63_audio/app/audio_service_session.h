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
/* Server-initiated pre-channel release. Reserve a standard event NTF before
 * clearing configuration. Does not terminate a native channel: this owner
 * cannot own ISO yet. QUEUE_FULL leaves configuration untouched; retry later.
 * OK is local notification ownership, not peer confirmation (NTF has no ACK). */
audio_result audio_service_session_release_local(const uint8_t *aps,uint8_t count);
#ifdef WS63_AUDIO_SERVICE_CHANNEL
#include "ws63_native_llcp.h"
/* One actual native owner for this service. Driver polls even after failure
 * and disconnect; close refuses to erase live backend resources. */
audio_result audio_service_session_channel_bind(uint16_t acb,uint8_t role);
audio_result audio_service_session_channel_event(uint32_t,ws63_llcp_event,uint16_t,const audio_iob_wire *,audio_result);
audio_result audio_service_session_channel_poll(void);
int audio_service_session_needs_parent_close(void);
int audio_service_session_channel_ready(void);
int audio_service_session_channel_retired(void);
int audio_service_session_channel_released(void);
audio_result audio_service_session_local(uint8_t opcode);
audio_result audio_service_session_remote(uint8_t opcode);
/* Formal CONFIGURE uses the caller's copied format, not commissioning
 * vectors. Local/remote AP media identities follow their actual service role.
 * The owner's admitted maximum still gates requests; encoding is not OPEN. */
audio_result audio_service_session_configure(int local,const audio_pcm_format *);
audio_result audio_service_session_remote_result(void);
/* Private formal-backend bridge: installs actual task PCM/completion ingress,
 * not diagnostic sampling. Public audio engine lifecycle/security admission
 * still has to call it; default configured-channel comparison does not. */
audio_result audio_service_session_pcm_bind(uint32_t stream_generation,const audio_callbacks *);
audio_result audio_service_session_pcm_source_origin(uint32_t stream_generation,
    uint64_t *origin_us,uint64_t *producer_us);
audio_result audio_service_session_pcm_submit(uint32_t stream_generation,uint32_t ticket,
    const uint8_t *,uint16_t,uint64_t deadline_us);
typedef struct {
    uint32_t generation,completed_epoch,stream_generation;
    audio_result fault,completed_result;
    uint8_t role,configured,associated,streaming,pending_opcode,ready,retired;
    audio_pcm_format format[2];
} audio_session_observation;
/* Private Host snapshot of actual owner/consumer state, not synthetic events. */
audio_result audio_service_session_observe(audio_session_observation *);
/* Owner task, exact retired parent generation. Read-only proof of service,
 * media, native IOB and both control transports gone; a fault result alone is
 * not proof. Caller must continue actual cleanup and close LLCP separately. */
audio_result audio_service_session_quiescent(uint32_t parent_generation);
/* Same exact media ownership checks, before the manager closes LLCP/SSAP.
 * OK certifies neither control teardown nor the public PCM pools. */
audio_result audio_service_session_media_quiescent(uint32_t parent_generation);
/* For an acquired service owner before public Host attachment. Wait for real
 * SSAP drain, then close owner/channel; cannot discard accepted media work. */
audio_result audio_service_session_retire_prehost(uint16_t lcid,uint32_t generation);
void audio_service_session_abort(audio_result);
#endif
#endif
