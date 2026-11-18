#ifndef AUDIO_DISCOVERY_H
#define AUDIO_DISCOVERY_H
#include "audio_device_info.h"
/* Task-owned radio campaign. One campaign per callback-owner lifetime: the
 * pinned SDK scan callbacks have no request token. A timeout never licenses
 * reinitialization/reuse while an unlabelled completion could remain. */
enum { AUDIO_DISCOVERY_CAPACITY=4, AUDIO_DISCOVERY_TTL_US=2000000,
       AUDIO_DISCOVERY_RESPONSE_US=2000000 };
typedef enum { AUDIO_DISCOVERY_SEEK, AUDIO_DISCOVERY_ANNOUNCE } audio_discovery_mode;
typedef enum { AUDIO_DISCOVERY_IDLE, AUDIO_DISCOVERY_STARTING, AUDIO_DISCOVERY_ACTIVE,
    AUDIO_DISCOVERY_STOPPING, AUDIO_DISCOVERY_REMOVING, AUDIO_DISCOVERY_QUIET } audio_discovery_phase;
typedef enum { AUDIO_DISCOVERY_START=1,AUDIO_DISCOVERY_STOP,AUDIO_DISCOVERY_REMOVE,
    AUDIO_DISCOVERY_TERMINAL } audio_discovery_action;
typedef struct {
    uint32_t generation,revision;
    uint8_t address[6],address_type,used,announce_event;
    int16_t rssi;
    uint16_t announce_length,response_length;
    uint64_t announce_us,response_us;
    uint8_t payload[AUDIO_DI_INPUT_MAX]; /* combined local capacity, NOT a standard maximum */
    audio_device_info info;
} audio_discovery_candidate;
typedef struct {
    uint32_t generation,revision;
    audio_discovery_mode mode;audio_discovery_phase phase;
    uint8_t handle,pending,taken,accepted,cancelled,saturated;
    audio_result fault;
    uint64_t last_us,began_us,active_us,stop_us,stopped_us,removed_us,done_us;
    uint64_t deadline_us,run_us;
    uint32_t starts,stops,removes,enabled,disabled,terminated,removed,native_status;
    uint32_t reports,partial,invalid,capacity,foreign,stale,updates;
    audio_device_stream_types local;
    audio_discovery_candidate candidates[AUDIO_DISCOVERY_CAPACITY];
    uint8_t work[AUDIO_DI_INPUT_MAX];audio_device_info decoded;
} audio_discovery;
audio_result audio_discovery_begin(audio_discovery *,uint32_t generation,audio_discovery_mode,
    uint8_t handle,uint64_t now_us,uint32_t run_us,const audio_device_stream_types *);
/* take only in the owner task; native API acceptance is then recorded before
 * copied callbacks are processed. Success here is never radio enable/disable. */
audio_result audio_discovery_take(audio_discovery *,audio_discovery_action *);
audio_result audio_discovery_accepted(audio_discovery *,audio_discovery_action,uint32_t native_status);
audio_result audio_discovery_event(audio_discovery *,uint32_t generation,audio_discovery_action,
    uint8_t handle,uint32_t native_status,uint64_t now_us);
audio_result audio_discovery_cancel(audio_discovery *,uint64_t now_us);
audio_result audio_discovery_poll(audio_discovery *,uint64_t now_us);
/* now_us is the owner task processing clock; platform ingress timestamps are
 * separate observations. TTL is local cache policy, not a physical age bound.
 * SDK event_type bit3 identifies response on the pinned WS63 path. Keep the
 * already-separated SDK data_status; do not reinterpret the DLI status bits. */
audio_result audio_discovery_report(audio_discovery *,uint32_t generation,const uint8_t address[6],
    uint8_t address_type,int16_t rssi,uint8_t event_type,uint8_t data_status,
    const uint8_t *payload,size_t length,uint64_t now_us);
/* SAME parser/cache owner, but callback-ingress age for candidate connection.
 * captured_us is a local copied-callback observation, NOT RF arrival. Processing
 * now_us still governs lifecycle/monotonic checks. Queuing must not refresh TTL;
 * expired/older reports never replace a fresher same-part candidate. The legacy
 * synchronous entry above keeps its processing-clock cache policy. */
audio_result audio_discovery_report_captured(audio_discovery *,uint32_t generation,const uint8_t address[6],
    uint8_t address_type,int16_t rssi,uint8_t event_type,uint8_t data_status,
    const uint8_t *payload,size_t length,uint64_t captured_us,uint64_t now_us);
audio_result audio_discovery_get(audio_discovery *,unsigned index,uint64_t now_us,
    audio_discovery_candidate *);
/* Owned hint only. Selection does NOT connect, authenticate, pair, confirm PCM
 * capabilities or authorize Controller resources. D2 must confirm over SSAP. */
audio_result audio_discovery_select(audio_discovery *,unsigned index,uint32_t generation,
    uint32_t revision,uint64_t now_us,audio_discovery_candidate *);
#endif
