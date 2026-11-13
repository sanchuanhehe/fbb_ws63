#ifndef AUDIO_SERVICE_PEER_H
#define AUDIO_SERVICE_PEER_H
#include "audio_service_wire.h"

/* T/XS30003 V1.1 tables2/26/27/28 and appendixB. These are immutable views
 * of actual discovered/read attributes, not a second SSAP owner or a cache.
 * The Host owns bytes until selection returns, serializes updates and supplies
 * a complete database from permitted reads for ONE connection/generation.
 * Compatibility selection is not authentication: the owner must enforce the
 * selected role's authorization/security before configuration and use. No heap,
 * callbacks, radio/resource admission, state change or capability publication.
 * Destination objects must not overlap the input database/values. */
enum { AUDIO_AS_PEER_PROPERTIES=32, AUDIO_AS_PEER_VALUE_MAX=128,
       AUDIO_AS_LOCAL_TX=1, AUDIO_AS_LOCAL_RX=2 };
typedef struct { uint8_t id,types;uint16_t handles[6]; } audio_as_peer_group;
typedef struct { uint8_t group,id;uint16_t content_length; } audio_as_peer_ap;
typedef struct {
    uint16_t service,uuid,handle;
    const uint8_t *value;
    size_t length;
} audio_as_peer_property;
typedef struct {
    uint32_t generation;
    uint16_t control_first,control_last,capability_first,capability_last;
    const audio_as_peer_property *properties;
    size_t count;
} audio_as_peer_database;
typedef struct {
    uint16_t ap_handle,group_handle,capability_handle,stream_type_handle;
    uint8_t ap,group;
} audio_as_peer_endpoint;
typedef struct {
    uint32_t generation,stream_type;
    uint8_t directions;
    /* local TX -> remote sink; local RX <- remote source. */
    audio_as_peer_endpoint transmit,receive;
} audio_as_peer_selection;

/* Structural parsing only. A table26 group may have ID0, but a table2 AP
 * cannot reference it. Optional group fields are preserved by their bit index.
 * AP contents are bounded/structurally checked; selecting a configured AP is
 * BUSY (this helper has no authority to replace another stream). RFU types are
 * unsupported, not silently treated as valid configuration. */
audio_result audio_as_peer_decode_group(const uint8_t *,size_t,audio_as_peer_group *);
audio_result audio_as_peer_decode_ap(const uint8_t *,size_t,audio_as_peer_ap *);

/* Select one unconfigured AP per requested direction for the supplied LOCAL
 * format and one stream-purpose bit. No rate/codec downgrade or synthesized
 * format: the owner must first admit this format locally. Lowest AP ID is the
 * deterministic tie-break, independent of discovery order. Missing required
 * peer roles/formats -> UNSUPPORTED; configured matching APs -> BUSY; broken
 * references/duplicate identities -> DATA; local size ceilings -> QUEUE_FULL.
 * All recognized AP/group references are checked, including unused directions;
 * optional unknown attributes need no value but must have unique valid handles.
 * Output is an owned identity snapshot, unchanged on failure. Its generation
 * must be rechecked by the owner before CONFIGURE/OPEN and on invalidation. */
audio_result audio_as_peer_select_pcm(const audio_as_peer_database *,uint32_t generation,
    const audio_pcm_format *,uint32_t stream_type,uint8_t directions,audio_as_peer_selection *);
/* Readback of the selected table2 AP, not comparison with a local fixture.
 * Match its actual AP/group identity and the accepted request's semantics;
 * permit item/TLV order changes. No state/lease/authentication is established.
 * configured0 requires no configuration contents; configured1 requires the
 * current PCM/unicast-SLE profile, exact format/QoS and one source-media ID.
 * Extra port/unsupported items remain an explicit adapter boundary. */
audio_result audio_as_peer_check_ap(const uint8_t *,size_t,const audio_as_peer_endpoint *,
    const audio_pcm_format *,const audio_as_sle_qos *,uint8_t media,int configured);

/* Mutable task-owned discovery cache. Non-copyable: database/value pointers
 * refer inside this object. One connection at a time, monotonically increasing
 * generation/revision, no heap. Optional properties keep discovered metadata
 * only; read APs/groups/capabilities/current-purpose bitmaps into a shared1KiB
 * arena. These are local ceilings, NOT standard limits or media queues.
 * Begin/services/enumeration/read/selection are separate from native request
 * acceptance/completion. The caller serializes the tokenless SDK transaction,
 * copies callback bytes and proves native producer/consumer quiescence before
 * retirement/reuse. No cache API proves native teardown or authentication. */
enum { AUDIO_AS_PEER_ARENA=1024, AUDIO_AS_PEER_CACHE_EMPTY=0,
       AUDIO_AS_PEER_CACHE_SERVICES, AUDIO_AS_PEER_CACHE_ENUMERATE,
       AUDIO_AS_PEER_CACHE_READ, AUDIO_AS_PEER_CACHE_READY,AUDIO_AS_PEER_CACHE_FAULT };
typedef struct {
    audio_as_peer_database database;
    audio_as_peer_property properties[AUDIO_AS_PEER_PROPERTIES];
    uint32_t operations[AUDIO_AS_PEER_PROPERTIES];
    uint8_t bytes[AUDIO_AS_PEER_ARENA];
    audio_as_peer_selection selection;
    uint32_t revision;
    uint16_t used;
    uint8_t state,enumerated,cursor,read_count;
    audio_result fault;
} audio_as_peer_cache;
audio_result audio_as_peer_cache_begin(audio_as_peer_cache *,uint32_t generation);
audio_result audio_as_peer_cache_service(audio_as_peer_cache *,uint16_t uuid,uint16_t first,uint16_t last);
audio_result audio_as_peer_cache_services_done(audio_as_peer_cache *);
audio_result audio_as_peer_cache_property(audio_as_peer_cache *,uint16_t service,uint16_t uuid,uint16_t handle,uint32_t operations);
audio_result audio_as_peer_cache_enumerated(audio_as_peer_cache *,uint16_t service);
/* OK/handle0 means every required value was copied, not configuration success.
 * Repeated calls return the same pending handle until store succeeds. */
audio_result audio_as_peer_cache_next_read(audio_as_peer_cache *,uint16_t *handle);
audio_result audio_as_peer_cache_store(audio_as_peer_cache *,uint16_t handle,const uint8_t *,size_t);
audio_result audio_as_peer_cache_select(audio_as_peer_cache *,uint32_t generation,
    const audio_pcm_format *,uint32_t stream_type,uint8_t directions);
audio_result audio_as_peer_cache_snapshot(const audio_as_peer_cache *,uint32_t generation,
    uint32_t revision,audio_as_peer_selection *);
audio_result audio_as_peer_cache_retire(audio_as_peer_cache *,uint32_t generation);
#endif
