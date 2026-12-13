#ifndef WS63_PLATFORM_H
#define WS63_PLATFORM_H
#include "ws63_audio_backend.h"
#include "ws63_start_observation.h"
/* Private bootstrap boundary. Invoke attach only after normal service/property
 * discovery and the single actual session binding. All polls on that Host task.
 * The Host may dispatch application callbacks from the full poll, a bounded
 * RX dispatch or a TX completion poll. Native RX never calls the application. */
audio_result audio_ws63_host_attach(uint8_t role,int initiator);
audio_result audio_ws63_host_poll(void);
audio_result audio_ws63_host_start_observe(uint32_t,ws63_start_observation *);
/* Explicit passive application policy; default off. After a peer RELEASE,
 * follow performs public RELEASE/DISCOVER before permitting the successful
 * response. The endpoint must retain its parent and await fresh configuration.
 * This does not enable a new PCM period or itself restart media. */
audio_result audio_ws63_host_follow(int enable);
/* Passive DISCOVERED state only; copy the actual fully configured peer AP
 * pair after platform admission. BUSY/errors leave output unchanged. */
audio_result audio_ws63_host_peer_format(audio_pcm_format *);
/* After a task-local producer returns, dispatch queued public copies in this
 * same Host turn. One bounded existing poll, never a wait or an ISR callback.
 * Other-task submissions still use the existing notification/wake path. */
audio_result audio_ws63_host_flush_submissions(void);
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
/* Atomic read-only private state. Called by the registered relay under the
 * work guard; no callback,poll or media/timer ownership is granted. */
int audio_ws63_relay_idle_ready(long host_owner,uint32_t generation);
#endif
typedef struct {
    uint32_t before,after;
    uint16_t native_collected;
    uint8_t checked;
} audio_source_credit_observation;
/* Source/Host owner only, outside a public poll/callback. A zero-credit
 * snapshot triggers at most one bounded native completion take pass and one
 * ordinary public poll (including normal security/peer-STOP checks). With
 * prepared relay frames, the public pass emits only TX completions and
 * leaves queued TX for normal dispatch. May run task application callbacks:
 * caller MUST recheck state before generating or claiming.
 * No wait/retry/reservation or guarantee of a credit; actual submit still
 * decides. Output initialized and preserves partial observations on errors. */
audio_result audio_ws63_host_collect_retired(uint32_t,audio_source_credit_observation *);
/* Read-only, preemptable initial source-epoch query on the owning Host task.
 * Both outputs use local TCXO microseconds. Producer is a local native prepare
 * observation, not an air timestamp, and may advance after caller entry. Caller
 * must bracket the query, validate with fresh time and retain its original
 * alignment timeout. OK reserves neither an SDU nor a future timer/credit;
 * preemption may make the returned epoch pass before the caller can use it. */
audio_result audio_ws63_host_source_origin(uint32_t stream_generation,uint64_t *origin_us,uint64_t *producer_us);
audio_result audio_ws63_host_next_receive(uint32_t stream_generation,uint64_t *due_us);
#ifdef WS63_AUDIO_PCM_PENDING_START_RX
/* Read-only owner-task query for an accepted public START whose native sink is
 * installed. Returns its ACTUAL new generation, never the old endpoint handle.
 * BUSY/error leaves outputs untouched. Does not complete START or dispatch RX. */
audio_result audio_ws63_host_pending_start_receive(uint32_t *generation,uint64_t *due_us);
#endif
/* Host owner only; no reconnect/forced release. Old parent transports, media
 * and public callback ownership must all be quiescent. Then a new parent and
 * normal discovery/configuration are still required. */
audio_result audio_ws63_host_rearm(uint32_t retired_parent_generation);
/* Read-only admission: a fresh backend attachment, idle disconnected core and
 * exact parent must exist before a parked endpoint may issue DISCOVER. */
audio_result audio_ws63_host_ready(uint32_t parent_generation);
#endif
