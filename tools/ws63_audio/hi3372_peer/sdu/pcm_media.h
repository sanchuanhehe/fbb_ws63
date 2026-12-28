#ifndef HI3372_PCM_MEDIA_H
#define HI3372_PCM_MEDIA_H

#ifdef HI3372_NATIVE_MEDIA
#include "audio_service_owner.h"
/* Direct SSAP uses the physical parent connection and real method, not an
 * SSF device index. The AS task retains this route only during a live call. */
typedef struct {
    audio_as_owner *owner;
    uint32_t generation;
    uint16_t conn,method,member;
    uint8_t direction;
} hi3372_pcm_config_route;
#else
#include "service_db.h"
#endif
#include "pcm_sdu.h"

/* Both entries run on the serialized AS owner task. The owner checks the
 * security event state of this actual peer and supplies the current decision.
 * The backend owns the lifetime of route, owner and path throughout the call. */
audio_result hi3372_pcm_media_sink_start(const hi3372_pcm_config_route *route,
    uint32_t generation, uint32_t operation_epoch, bool authorized,
    const struct hi3372_pcm_path *path, hi3372_pcm_offer offer);

#ifdef HI3372_MEDIA_RESTART
/* Same owner after its successful paired STOP, with the new reverse START
 * already taken. Keep the original finish/commit and final retirement. */
audio_result hi3372_pcm_media_sink_restart(const hi3372_pcm_config_route *route,
    uint32_t generation, uint32_t operation_epoch, uint32_t stop_epoch, bool authorized,
    const struct hi3372_pcm_path *path, hi3372_pcm_offer offer);
#endif

#ifndef HI3372_NATIVE_MEDIA
/* Serialized SSF method owner only. No deferred packet pointers. A response
 * enqueue failure after binding closes admission but does not retire the path.
 * Inspect receipt->ap_result even on AUDIO_OK (a rejection can be enqueued). */
audio_result hi3372_pcm_media_start_respond(const hi3372_pcm_config_route *route,
    uint32_t generation, uint16_t device, uint8_t server, bool authorized,
    const bs_sle_ssaps_req_call_method_cb_t *request, const struct hi3372_pcm_path *path,
    hi3372_pcm_offer offer, hi3372_pcm_config_receipt *receipt);

#endif
struct hi3372_pcm_tx_receipt {
    audio_result admission;
    uint32_t sdk_status; /* meaningful only after admission == AUDIO_OK */
    bool accepted;       /* SDK copied and accepted the complete SDU */
};

/* The source supplies its own periodic, generation-scoped 16-bit DLI sequence.
 * Call once per actual SDU; there is no new software queue or credit owner. */
struct hi3372_pcm_tx_receipt hi3372_pcm_media_submit(const hi3372_pcm_config_route *route,
    uint32_t generation, bool authorized, const struct hi3372_pcm_path *path,
    uint16_t sequence, const uint8_t *pcm, uint16_t length);
#endif
