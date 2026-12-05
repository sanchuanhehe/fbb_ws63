#include "service_db.h"
#include <stddef.h>
#include <string.h>

_Static_assert(offsetof(hi3372_pcm_template, items) ==
               offsetof(bs_sle_ssaps_service_template_t, item_array), "SDK template array offset");

/* Pinned demo_bmic_rx GLE and SSF object interfaces. The optional build
 * exports the SSF object's own getter under its original symbol. See README. */
extern void uuid_setu2(bs_sle_uuid_t *, uint16_t);
extern uint16_t bs_ssaps_get_handle_with_item_id(uint8_t instance, uint8_t item);
extern const uint8_t *bs_ssaps_get_service_inst_with_handle(uint16_t handle);
extern uint8_t bs_ssaps_get_item_id_with_handle(const uint8_t *instance, uint16_t handle);

static const uint16_t control_items[] = {0x1015, 0x1016, 0x1017, 0x1018};
static const uint16_t property_items[] = {0x1019, 0x101a, 0x1077, 0x101f, 0x1020, 0x1078};
static const uint16_t media_source_items[] = {0x1063, 0x106f};

errcode_t hi3372_pcm_install_service(uint8_t server, uint16_t uuid,
    const bs_sle_ssaps_callbacks_t *handlers, hi3372_pcm_template *storage, uint8_t *instance)
{
    if (!handlers || !storage || !instance || !handlers->start_service_cb ||
        !handlers->delete_service_cb || !handlers->read_request_cb) {
        return ERRCODE_INVALID_PARAM;
    }
    const bool management = uuid == HI3372_STREAM_MANAGEMENT;
    if ((management && !handlers->call_method_cb) ||
        (!management && uuid != HI3372_AUDIO_PROPERTIES && uuid != HI3372_MEDIA_SOURCE_IDENTITY)) {
        return ERRCODE_INVALID_PARAM;
    }
    const uint16_t *items = management ? control_items : property_items;
    size_t count = management ? sizeof(control_items)/sizeof(*items) : sizeof(property_items)/sizeof(*items);
    if (uuid == HI3372_MEDIA_SOURCE_IDENTITY) {
        items = media_source_items;
        count = sizeof(media_source_items)/sizeof(*items);
    }
    memset(storage, 0, sizeof(*storage));
    uuid_setu2(&storage->service.uuid, uuid);
    storage->service.is_primary = 1;
    storage->service.cbks = *handlers;
    storage->service.item_count = (uint8_t)count;
    for (size_t i = 0; i < count; ++i) {
        bs_sle_ssaps_item_info_t *item = &storage->items[i];
        if (items[i] == 0x1017 || items[i] == 0x1018) {
            item->type = items[i] == 0x1017 ? BS_SSAP_ITEM_TYPE_METHOD : BS_SSAP_ITEM_TYPE_EVENT;
            uuid_setu2(&item->method_and_event.uuid, items[i]);
            if (item->type == BS_SSAP_ITEM_TYPE_METHOD) {
                item->method_and_event.permissions = BS_SSAP_PERMISSION_AUTHORIZATION_NEED;
            }
        } else {
            item->type = BS_SSAP_ITEM_TYPE_PROPERTY;
            uuid_setu2(&item->property.uuid, items[i]);
            item->property.permissions = BS_SSAP_PERMISSION_READ | BS_SSAP_PERMISSION_AUTHORIZATION_NEED;
            item->property.operate_indication = BS_SSAP_OPERATE_INDICATION_BITMAP_READ;
        }
    }
    return bs_sle_ssaps_service_instance_init(server, &storage->service, instance);
}

audio_result hi3372_pcm_read_source_identity(const hi3372_pcm_config_route *route,
    uint32_t live_generation,uint16_t device,uint8_t server,uint8_t instance,bool authorized,
    const bs_sle_ssaps_req_read_cb_t *request,uint8_t *out,size_t capacity,size_t *length)
{
    static const uint8_t name[] = "Hi3372 PCM source";
    if (!route || !route->owner || !route->handles || !request || !out || !length ||
        !request->need_rsp || request->type != BS_SSAP_PROPERTY_TYPE_VALUE || request->item_id > 1)
        return AUDIO_E_ARGUMENT;
    const audio_as_owner *owner = route->owner;
    if (!owner->active || !owner->local_media || route->direction != 1)
        return AUDIO_E_STATE;
    if (!live_generation || live_generation != route->generation || live_generation != owner->generation ||
        device == UINT16_MAX || device != route->device || server != route->handles->server ||
        instance == UINT8_MAX || instance != request->inst_id ||
        instance == route->handles->control || instance == route->handles->properties)
        return AUDIO_E_STALE;
    if (!authorized)
        return AUDIO_E_SECURITY;
    size_t size = request->item_id ? 1 : sizeof(name)-1;
    if (capacity < size)
        return AUDIO_E_QUEUE_FULL;
    if (request->item_id) out[0] = owner->local_media;
    else memcpy(out,name,size);
    *length=size;
    return AUDIO_OK;
}

audio_result hi3372_pcm_resolve_handles(uint8_t server, uint8_t control, uint8_t properties,
    hi3372_pcm_handles *out)
{
    if (!out || control == properties || control == UINT8_MAX || properties == UINT8_MAX) {
        return AUDIO_E_ARGUMENT;
    }
    hi3372_pcm_handles next = {.server=server, .control=control, .properties=properties};
    uint16_t *const fields[] = {&next.ap[0], &next.ap[1], &next.method, &next.event,
        &next.group[0], &next.capability[0], &next.types[0],
        &next.group[1], &next.capability[1], &next.types[1]};
    for (unsigned i = 0; i < sizeof(fields)/sizeof(*fields); ++i) {
        uint8_t instance = i < 4 ? control : properties;
        uint8_t item = i < 4 ? (uint8_t)i : (uint8_t)(i - 4);
        uint16_t handle = bs_ssaps_get_handle_with_item_id(instance, item);
        if (handle == 0 || handle == UINT16_MAX) {
            return AUDIO_E_DATA;
        }
        const uint8_t *owner = bs_ssaps_get_service_inst_with_handle(handle);
        if (!owner || owner[0] != server || owner[1] != instance ||
            bs_ssaps_get_item_id_with_handle(owner, handle) != item) {
            return AUDIO_E_DATA;
        }
        for (unsigned j = 0; j < i; ++j) {
            if (*fields[j] == handle) {
                return AUDIO_E_DATA;
            }
        }
        *fields[i] = handle;
    }
    *out = next;
    return AUDIO_OK;
}

audio_result hi3372_pcm_encode_group(const hi3372_pcm_handles *handles, uint8_t direction,
    uint8_t *body, size_t capacity, size_t *length)
{
    if (!handles || direction < 1 || direction > 2) {
        return AUDIO_E_ARGUMENT;
    }
    return audio_as_encode_group(direction, handles->capability[direction - 1],
                                handles->types[direction - 1], body, capacity, length);
}

audio_result hi3372_pcm_read_ap(const hi3372_pcm_handles *handles, const audio_as_owner *owner,
    uint32_t generation, uint8_t server, const bs_sle_ssaps_req_read_cb_t *request,
    uint8_t *body, size_t capacity, size_t *length)
{
    if (!handles || !owner || !request || handles->server != server ||
        handles->control != request->inst_id || request->item_id > 1 ||
        !request->need_rsp || request->type != BS_SSAP_PROPERTY_TYPE_VALUE) {
        return AUDIO_E_ARGUMENT;
    }
    if (!owner->active) {
        return AUDIO_E_STATE;
    }
    if (owner->method != handles->method || !handles->ap[request->item_id]) {
        return AUDIO_E_STALE;
    }
    return audio_as_owner_read(owner, generation, (uint8_t)(request->item_id + 1),
                               body, capacity, length);
}

audio_result hi3372_pcm_configure_respond(const hi3372_pcm_config_route *route,
    uint32_t live_generation, uint16_t device, uint8_t server, bool authorized,
    const bs_sle_ssaps_req_call_method_cb_t *request, hi3372_pcm_config_receipt *receipt)
{
    if (!route || !route->owner || !route->handles || !request || !receipt ||
        !request->value || !request->length || route->direction < 1 || route->direction > 2) {
        return AUDIO_E_ARGUMENT;
    }
    audio_as_owner *owner = route->owner;
    const hi3372_pcm_handles *handles = route->handles;
    if (!owner->active || owner->dispatching) return AUDIO_E_STATE;
    if (device == UINT16_MAX || device != route->device || server != handles->server || !live_generation ||
        live_generation != route->generation || live_generation != owner->generation ||
        handles->control != request->inst_id || request->item_id != 2 ||
        !handles->ap[route->direction - 1u] || !handles->method || handles->method != owner->method) {
        return AUDIO_E_STALE;
    }
    if (!authorized) return AUDIO_E_SECURITY;
    if (!request->need_rsp || request->value[0] != AUDIO_AS_CONFIGURE) return AUDIO_E_UNSUPPORTED;

    audio_as_request parsed;
    audio_result result = audio_as_decode_request(request->value, request->length, &parsed);
    if (result != AUDIO_OK) return result;
    if (parsed.count != 1) return AUDIO_E_UNSUPPORTED;

    const uint8_t ap = parsed.entries[0];
    const bool allow = ap == route->direction && owner->maximum == 320 && owner->media_enabled &&
                       owner->admit && owner->configure && owner->channel_fault == AUDIO_OK;
    uint8_t body[42]; /* Table 17 single-AP result, including largest recommendation. */
    uint16_t length = sizeof(body);
    audio_as_configuration previous;
    if (allow) {
        /* The shared owner mutates configuration only after preparing a full
         * reply. No radio operation or additional AP can enter this branch. */
        previous = owner->ap[ap - 1u];
        if (audio_as_owner_method(owner, live_generation, handles->method, 0,
                                  request->value, request->length, body, &length)) return AUDIO_E_DATA;
    } else {
        audio_as_result decline = {.code = ap == 1 || ap == 2 ? 12 : 4};
        size_t written;
        result = audio_as_encode_response(&parsed, &decline, 1, body, sizeof(body), &written);
        if (result != AUDIO_OK) return result;
        length = (uint16_t)written;
    }
    bs_sle_ssaps_send_rsp_t reply = {
        .request_id = request->request_id, .value_len = length, .value = body
    };
    owner->dispatching = 1;
    errcode_t queued = bs_sle_ssaps_send_method_response(device, server, &reply);
    if (queued != ERRCODE_SUCC && allow) owner->ap[ap - 1u] = previous;
    owner->dispatching = 0;
    *receipt = (hi3372_pcm_config_receipt){.sdk_enqueue=queued, .request_id=request->request_id,
                                         .ap_result=body[3]};
    return queued == ERRCODE_SUCC ? AUDIO_OK : AUDIO_E_RESOURCE;
}
