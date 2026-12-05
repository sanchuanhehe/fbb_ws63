#ifndef HI3372_PCM_MEDIA_H
#define HI3372_PCM_MEDIA_H

#include "service_db.h"
#include "pcm_sdu.h"

/* Both entries run on the serialized AS owner task. The owner checks the
 * security event state of this actual peer and supplies the current decision.
 * The backend owns the lifetime of route, owner and path throughout the call. */
audio_result hi3372_pcm_media_sink_start(const hi3372_pcm_config_route *route,
    uint32_t generation, uint32_t operation_epoch, bool authorized,
    const struct hi3372_pcm_path *path, hi3372_pcm_offer offer);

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
