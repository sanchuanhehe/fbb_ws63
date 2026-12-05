#include "pcm_media.h"
#include "pcm_media_native.h"
#include "soc_osal.h"

enum { AS_SOURCE = 1, AS_SINK = 2, BASE_BYTES = 320 };

static audio_result media_route(const hi3372_pcm_config_route *route, uint32_t generation,
    bool authorized, const struct hi3372_pcm_path *path, uint8_t ap)
{
    if (osal_in_interrupt())
        return AUDIO_E_CONTEXT;
    if (!authorized)
        return AUDIO_E_SECURITY;
    if (!route || !route->owner || !route->handles || !path || route->direction != ap)
        return AUDIO_E_ARGUMENT;
    const audio_as_owner *owner = route->owner;
    if (!generation || generation != owner->generation || generation != route->generation ||
        generation != path->generation)
        return AUDIO_E_STALE;
    if (!owner->active || owner->dispatching || !owner->media_enabled || owner->channel_fault ||
        !(owner->associated & ap) || !owner->method || route->handles->method != owner->method)
        return AUDIO_E_STATE;
    if (route->device == UINT16_MAX ||
        sle_get_device_id_by_conn_id(path->link.id.connection) != route->device)
        return AUDIO_E_STALE;

    const audio_as_configuration *cfg = &owner->ap[ap - 1];
    const audio_pcm_format *f = &cfg->format;
    if (cfg->present != AUDIO_AS_CONFIGURED || f->sdu_bytes != BASE_BYTES ||
        f->sample_rate_hz != 16000 || f->interval_us != 10000 || f->bits != 16 ||
        f->channels != 1 || f->signed_samples != 1 || f->little_endian != 1 ||
        cfg->qos.adaptation != 0 || cfg->qos.interval_us != f->interval_us ||
        cfg->qos.maximum_sdu < f->sdu_bytes)
        return AUDIO_E_UNSUPPORTED;
    return AUDIO_OK;
}

audio_result hi3372_pcm_media_sink_start(const hi3372_pcm_config_route *route,
    uint32_t generation, uint32_t operation_epoch, bool authorized,
    const struct hi3372_pcm_path *path, hi3372_pcm_offer offer)
{
    if (!offer)
        return AUDIO_E_ARGUMENT;
    audio_result check = media_route(route, generation, authorized, path, AS_SINK);
    if (check != AUDIO_OK)
        return check;
    const audio_as_owner *owner = route->owner;
    if (!owner->inflight || owner->queued || owner->request.opcode != AUDIO_AS_START ||
        owner->request.mask != AS_SINK || (owner->streaming & AS_SINK))
        return AUDIO_E_STATE;
    if (!operation_epoch || owner->operation_epoch != operation_epoch ||
        owner->request.epoch != operation_epoch || owner->request.generation != generation)
        return AUDIO_E_STALE;
    const struct hi3372_pcm_sdu_binding binding = {generation, path->member_handle, offer};
    /* bind rechecks direction, raw completion and both live SDK handles.
     * The owner still has to finish the operation and send its real response. */
    return hi3372_pcm_sdu_bind(&binding, &owner->ap[1].format, path) ? AUDIO_OK : AUDIO_E_STATE;
}

struct hi3372_pcm_tx_receipt hi3372_pcm_media_submit(const hi3372_pcm_config_route *route,
    uint32_t generation, bool authorized, const struct hi3372_pcm_path *path,
    uint16_t sequence, const uint8_t *pcm, uint16_t length)
{
    struct hi3372_pcm_tx_receipt result = {.admission = AUDIO_E_ARGUMENT};
    if (!pcm || length != BASE_BYTES)
        return result;
    result.admission = media_route(route, generation, authorized, path, AS_SOURCE);
    if (result.admission != AUDIO_OK)
        return result;
    const audio_as_owner *owner = route->owner;
    if (!(owner->streaming & AS_SOURCE) ||
        ((owner->queued || owner->inflight) && (owner->request.mask & AS_SOURCE))) {
        result.admission = AUDIO_E_STATE;
        return result;
    }
    /* In this image type 0 always takes the member lookup in the send FSM.
     * The alternative group-handle branch is outside this unicast experiment. */
    if (path->link.type != 0 || gle_tx_icb_data_len_get() < length) {
        result.admission = AUDIO_E_UNSUPPORTED;
        return result;
    }
    if (!hi3372_pcm_path_current(path, generation, HI3372_PCM_TX)) {
        result.admission = AUDIO_E_STATE;
        return result;
    }
    if (!gle_tx_icb_data_num_get()) {
        result.admission = AUDIO_E_NO_CREDIT;
        return result;
    }
    const struct native_pcm_sdu sdu = {sequence, length, pcm};
    result.sdk_status = sle_iso_send_data(path->link.type, path->link.group, &path->link.id, &sdu);
    result.accepted = result.sdk_status == 0;
    return result;
}
