#ifndef HI3372_PCM_SERVICE_DB_H
#define HI3372_PCM_SERVICE_DB_H

#include "capability.h"
#include "audio_service_owner.h"

enum { HI3372_STREAM_MANAGEMENT = 0x605, HI3372_AUDIO_PROPERTIES = 0x606 };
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

#endif
