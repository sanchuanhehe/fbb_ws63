#ifndef AUDIO_SERVICE_OWNER_H
#define AUDIO_SERVICE_OWNER_H
#include "audio_service_config.h"
/* One serialized Host owner per actual SSAP connection. OPEN remains rejected
 * unless a real lifecycle consumer has installed admission. START/STOP require
 * explicit media admission; their queued response MUST be deferred by the SSAP
 * owner until channel_finish confirms readiness/quiescence. OPEN is not READY.
 * AP1 is the local source; AP2 is a sink for the discovered peer source.
 * Identities must come from actual registered/discovered media instances,
 * never from parsing the request that is being authorized. */
typedef struct {
    uint32_t generation,epoch;
    uint64_t queued_us;
    uint8_t opcode,mask,clear_mask;
    audio_as_configuration ap[2];
} audio_as_channel_request;
/* Pure admission only: no allocation, side effects, callbacks or reentry.
 * The owner reserves its single copied work slot before returning success.
 * Installing this hook obliges the Host backend to drain that slot, execute
 * real negotiation/path installation, and finish or retain failed resources. */
typedef audio_result (*audio_as_channel_admit)(void *,const audio_as_channel_request *);
/* Static platform compatibility only, evaluated before configuration commits.
 * other is this request's preceding accepted proposal or the existing peer AP.
 * A rejection affects this AP according to full/staged planner rules. */
typedef void (*audio_as_configuration_admit)(void *,uint8_t ap,
    const audio_as_configuration *candidate,const audio_as_configuration *other,audio_as_outcome *);
typedef struct {
    uint32_t generation;
    uint16_t method,maximum;
    uint8_t local_media,peer_media,active;
    audio_as_configuration ap[2];
    uint8_t associated,queued,inflight,dispatching,streaming,media_enabled;
    uint32_t operation_epoch,completed_epoch;
    audio_result channel_fault,completed_result;
    audio_as_channel_admit admit;
    audio_as_configuration_admit configure;
    void *channel_user;
    uint64_t (*clock_us)(void *); /* backend's monotonic clock; pure read */
    audio_as_channel_request request;
} audio_as_owner;
audio_result audio_as_owner_open(audio_as_owner *,uint32_t generation,uint16_t method,
    uint16_t maximum_sdu,uint8_t local_media,uint8_t peer_media);
/* Pre-channel AP1 CONFIGURE/RELEASE. No remote media identity is required. */
audio_result audio_as_owner_open_local(audio_as_owner *,uint32_t generation,uint16_t method,
    uint16_t maximum_sdu,uint8_t local_media);
/* Complete a local-source-only binding using a verified read on the same
 * authenticated bearer. This does not install a channel backend. */
audio_result audio_as_owner_bind_peer_source(audio_as_owner *,uint32_t generation,uint8_t peer_media,
    audio_as_configuration_admit);
/* BUSY retains the whole owner while queued/inflight/associated work exists. */
audio_result audio_as_owner_close(audio_as_owner *);
audio_result audio_as_owner_channel_backend(audio_as_owner *,uint32_t,audio_as_channel_admit,void *);
/* Backend-only, while no media/work is active. Caller must own actual callbacks
 * and defer successful method replies until finish, never expose queue admission
 * as completed START/STOP. AP1 TX becomes streaming only after peer readiness. */
audio_result audio_as_owner_media_backend(audio_as_owner *,uint32_t,int enabled);
audio_result audio_as_owner_source_started(audio_as_owner *,uint32_t);
audio_result audio_as_owner_channel_take(audio_as_owner *,uint32_t,audio_as_channel_request *);
/* Fault latches while native resources may remain. It does not retire work.
 * finish is backend-only: OPEN success requires actual native observation AND
 * data-path installation; START success requires actual sink readiness; STOP
 * success requires stopped media and drained completion ownership while keeping
 * association. OPEN failure/RELEASE completion require all affected
 * native/data references retired. Never call finish on a mere request/ACK.
 * A fault cannot turn into success when cleanup finishes late. */
audio_result audio_as_owner_channel_fault(audio_as_owner *,uint32_t,uint32_t,audio_result);
audio_result audio_as_owner_channel_finish(audio_as_owner *,uint32_t,uint32_t,audio_result);
/* Native/data retirement without a pending local operation (peer/parent
 * loss). Clear only affected association, retain configuration and fault.
 * OK means verified graceful native peer termination; it does not fault the
 * session. It is NOT valid for parent loss or unobserved resource disappearance. */
audio_result audio_as_owner_channel_lost(audio_as_owner *,uint32_t,uint8_t,audio_result);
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
