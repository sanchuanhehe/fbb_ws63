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
    if (!route || !route->owner || !path || route->direction != ap)
        return AUDIO_E_ARGUMENT;
    const audio_as_owner *owner = route->owner;
    if (!generation || generation != owner->generation || generation != route->generation ||
        generation != path->generation)
        return AUDIO_E_STALE;
    if (!owner->active || owner->dispatching || !owner->media_enabled || owner->channel_fault ||
        !(owner->associated & ap) || !owner->method)
        return AUDIO_E_STATE;
#ifdef HI3372_NATIVE_MEDIA
    if (route->method != owner->method || route->conn != path->link.id.connection ||
        route->member != path->member_handle || path->link.type ||
        owner->ap[ap-1].qos.set_id != path->link.group ||
        owner->ap[ap-1].qos.group_id != path->link.id.member)
        return AUDIO_E_STALE;
#else
    if (!route->handles)
        return AUDIO_E_ARGUMENT;
    if (route->handles->method != owner->method)
        return AUDIO_E_STATE;
    if (route->device == UINT16_MAX ||
        sle_get_device_id_by_conn_id(path->link.id.connection) != route->device)
        return AUDIO_E_STALE;

#endif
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

#ifdef HI3372_MEDIA_RESTART
/* Serialized AS task. Identity only, never dereference a retained pointer. */
static uintptr_t first_sink_owner;
static uint32_t first_sink_epoch;
#endif

static inline audio_result sink_operation(const audio_as_owner *owner,
                                          uint32_t generation, uint32_t operation_epoch)
{
    if (!owner->inflight || owner->queued || owner->request.opcode != AUDIO_AS_START ||
        owner->request.mask != AS_SINK || (owner->streaming & AS_SINK))
        return AUDIO_E_STATE;
    if (!operation_epoch || owner->operation_epoch != operation_epoch ||
        owner->request.epoch != operation_epoch || owner->request.generation != generation)
        return AUDIO_E_STALE;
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
    check = sink_operation(owner, generation, operation_epoch);
    if (check != AUDIO_OK)
        return check;
    const struct hi3372_pcm_sdu_binding binding = {generation, path->member_handle, offer};
    /* bind rechecks direction, raw completion and both live SDK handles.
     * The owner still has to finish the operation and send its real response. */
    if (!hi3372_pcm_sdu_bind(&binding, &owner->ap[1].format, path))
        return AUDIO_E_STATE;
#ifdef HI3372_MEDIA_RESTART
    first_sink_epoch = operation_epoch;
    first_sink_owner = (uintptr_t)owner;
#endif
    return AUDIO_OK;
}

#ifdef HI3372_MEDIA_RESTART
audio_result hi3372_pcm_media_sink_restart(const hi3372_pcm_config_route *route,
    uint32_t generation, uint32_t operation_epoch, uint32_t stop_epoch, bool authorized,
    const struct hi3372_pcm_path *path, hi3372_pcm_offer offer)
{
    if (!offer)
        return AUDIO_E_ARGUMENT;
    audio_result check = media_route(route, generation, authorized, path, AS_SINK);
    if (check != AUDIO_OK)
        return check;
    const audio_as_owner *owner = route->owner;
    check = sink_operation(owner, generation, operation_epoch);
    if (check != AUDIO_OK)
        return check;
    /* Neither local source_started call consumes an AS operation epoch. */
    if ((uintptr_t)owner != first_sink_owner || !first_sink_epoch || !stop_epoch ||
        stop_epoch != first_sink_epoch + 1u || owner->completed_epoch != stop_epoch ||
        operation_epoch != stop_epoch + 1u)
        return AUDIO_E_STALE;
    if (owner->completed_result != AUDIO_OK || owner->associated != (AS_SOURCE | AS_SINK) ||
        owner->streaming != AS_SOURCE)
        return AUDIO_E_STATE;
    const struct hi3372_pcm_sdu_binding binding = {generation, path->member_handle, offer};
    return hi3372_pcm_sdu_restart(&binding, path) ? AUDIO_OK : AUDIO_E_STATE;
}
#endif

#ifndef HI3372_NATIVE_MEDIA
audio_result hi3372_pcm_media_start_respond(const hi3372_pcm_config_route *route,
    uint32_t generation, uint16_t device, uint8_t server, bool authorized,
    const bs_sle_ssaps_req_call_method_cb_t *request, const struct hi3372_pcm_path *path,
    hi3372_pcm_offer offer, hi3372_pcm_config_receipt *receipt)
{
    if (osal_in_interrupt())
        return AUDIO_E_CONTEXT;
    if (!authorized)
        return AUDIO_E_SECURITY;
    if (!route || !route->owner || !route->handles || !request || !request->value ||
        !receipt || !path || !offer || route->direction != AS_SINK)
        return AUDIO_E_ARGUMENT;
    const hi3372_pcm_handles *h = route->handles;
    audio_as_owner *owner = route->owner;
    if (!generation || generation != owner->generation || generation != route->generation ||
        generation != path->generation || device == UINT16_MAX || device != route->device ||
        server != h->server || request->inst_id != h->control || request->item_id != 2 ||
        !h->ap[1] || !h->method || h->method != owner->method ||
        sle_get_device_id_by_conn_id(path->link.id.connection) != device)
        return AUDIO_E_STALE;
    if (!request->need_rsp || request->length != 3 || request->value[0] != AUDIO_AS_START ||
        request->value[1] != 1 || request->value[2] != AS_SINK)
        return AUDIO_E_UNSUPPORTED;
    if (!owner->active || owner->dispatching || owner->queued || owner->inflight)
        return AUDIO_E_BUSY;

    uint8_t body[4];
    uint16_t length = sizeof(body);
    if (audio_as_owner_method(owner, generation, h->method, 0, request->value,
                              request->length, body, &length) || length != sizeof(body))
        return AUDIO_E_DATA;

    /* Only this single AP is allowed. A rejection from the owner has not
     * reserved an operation and must never consume another request. */
    bool admitted = body[3] == 0;
    uint32_t epoch = owner->operation_epoch;
    bool bound = false;
    if (admitted) {
        audio_as_channel_request work;
        if (audio_as_owner_channel_take(owner, generation, &work) != AUDIO_OK ||
            work.opcode != AUDIO_AS_START || work.mask != AS_SINK || work.epoch != epoch ||
            work.generation != generation)
            return AUDIO_E_STATE;
        audio_result result = hi3372_pcm_media_sink_start(route, generation, epoch, authorized, path, offer);
        bound = result == AUDIO_OK;
        if (!bound) {
            (void)audio_as_owner_channel_finish(owner, generation, epoch, result);
            body[3] = 12; /* Same per-AP refusal as the owner for unavailable media. */
        }
    }

    /* RX and this handler share the serialized BTS task. No application code
     * runs in this call. The SDK copies the response before it returns. */
    bs_sle_ssaps_send_rsp_t response = {
        .request_id=request->request_id, .value_len=length, .value=body
    };
    owner->dispatching = 1;
    errcode_t sent = bs_sle_ssaps_send_method_response(device, server, &response);
    owner->dispatching = 0;
    *receipt = (hi3372_pcm_config_receipt){.sdk_enqueue=sent, .request_id=request->request_id,
                                         .ap_result=body[3]};
    audio_result result = sent == ERRCODE_SUCC ? AUDIO_OK : AUDIO_E_RESOURCE;
    if (bound) {
        if (result != AUDIO_OK)
            (void)audio_as_owner_channel_fault(owner, generation, epoch, result);
        result = audio_as_owner_channel_finish(owner, generation, epoch, result);
        if (result != AUDIO_OK)
            (void)hi3372_pcm_sdu_stop(generation); /* retain until verified quiescence */
    }
    return result;
}

#endif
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
