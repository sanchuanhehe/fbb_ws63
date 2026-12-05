#ifndef HI3372_PCM_SERVICE_DB_H
#define HI3372_PCM_SERVICE_DB_H

#include "capability.h"
#include "audio_service_owner.h"

enum { HI3372_STREAM_MANAGEMENT = 0x605, HI3372_AUDIO_PROPERTIES = 0x606,
       HI3372_MEDIA_SOURCE_IDENTITY = 0x614 };
enum { HI3372_DB_MAX_ITEMS = 6 };

/* Immutable after install until SSF deletion and all callbacks have retired.
 * Caller is the serialized, exclusive SSF audio owner. It provides the actual
 * authorization and read/method/event handlers and the admitted media backend. */
typedef struct {
    bs_sle_ssaps_service_template_t service;
    bs_sle_ssaps_item_info_t items[HI3372_DB_MAX_ITEMS];
} hi3372_pcm_template;

typedef struct {
    uint8_t server, control, properties;
    uint16_t method, event, ap[2];
    uint16_t group[2], capability[2], types[2];
} hi3372_pcm_handles;

/* Called by the owner only after its server is registered. SDK acceptance and
 * start-service callbacks are separate. SSP failure after a partial install
 * obligates the owner to unregister/retire before reusing the storage. */
errcode_t hi3372_pcm_install_service(uint8_t server, uint16_t service_uuid,
    const bs_sle_ssaps_callbacks_t *handlers, hi3372_pcm_template *storage, uint8_t *instance);

/* Both native start callbacks must have succeeded for these actual instance
 * IDs. No deletion may race the readback. Invalid or duplicate records leave
 * out unchanged. The actual native SSF table also supplies notify item IDs. */
audio_result hi3372_pcm_resolve_handles(uint8_t server, uint8_t control_instance,
    uint8_t properties_instance, hi3372_pcm_handles *out);
audio_result hi3372_pcm_encode_group(const hi3372_pcm_handles *handles, uint8_t direction,
    uint8_t *body, size_t capacity, size_t *length);

/* Owner has verified this device's current link authorization before reading. */
audio_result hi3372_pcm_read_ap(const hi3372_pcm_handles *, const audio_as_owner *,
    uint32_t generation, uint8_t server, const bs_sle_ssaps_req_read_cb_t *,
    uint8_t *body, size_t capacity, size_t *length);

/* One active SDK SSF owner on its serialized BTS task. Device, generation,
 * direction (1 local source, 2 local sink) and real DB handles are supplied
 * by the authenticated connection owner at install. The method callback
 * supplies its own device/server and live generation, after checking current
 * security. Do not derive these from method arguments in the incoming PDU. */
typedef struct {
    audio_as_owner *owner;
    const hi3372_pcm_handles *handles;
    uint32_t generation;
    uint16_t device;
    uint8_t direction;
} hi3372_pcm_config_route;

typedef struct {
    errcode_t sdk_enqueue;
    uint16_t request_id;
    uint8_t ap_result; /* Table 17 status, including additional-information bit. */
} hi3372_pcm_config_receipt;

/* Identity properties for the PCM source within the media control service.
 * The caller resolves the actual started SSF instance and verifies the current
 * authenticated link/device. The source instance is the existing owner value
 * used by its audio configuration, independent of SSF and AP identifiers. */
audio_result hi3372_pcm_read_source_identity(const hi3372_pcm_config_route *,
    uint32_t live_generation,uint16_t device,uint8_t server,uint8_t instance,bool authorized,
    const bs_sle_ssaps_req_read_cb_t *,uint8_t *out,size_t capacity,size_t *length);

/* Handles exactly one known operation with one AP. On OK the real SDK has
 * copied/enqueued the returned Table 17 body; it can contain a rejection.
 * A local send rejection rolls back the only addressed AP. It does not
 * confirm peer receipt, OPEN, or native data-path installation.
 * Unsupported, malformed or unauthorized callbacks remain the responsibility
 * of the enclosing SSF owner (appropriate error path/teardown).
 * The receipt is written only when a native send was attempted. */
audio_result hi3372_pcm_configure_respond(const hi3372_pcm_config_route *route,
    uint32_t live_generation, uint16_t device, uint8_t server, bool authorized,
    const bs_sle_ssaps_req_call_method_cb_t *request, hi3372_pcm_config_receipt *receipt);

#endif
