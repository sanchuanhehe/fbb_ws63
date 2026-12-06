#ifndef WS63_NATIVE_DEADLINE_H
#define WS63_NATIVE_DEADLINE_H
#include "ws63_audio.h"
#if defined(WS63_AUDIO_PCM_SOURCE_WAKE_ONCE) && !defined(WS63_AUDIO_PCM_SOURCE_TIMER)
#error A source wake latch requires the independent source timer
#endif
#ifdef WS63_AUDIO_PCM_KERNEL_CONTEXT
#include "ws63_kernel_context.h"
#ifndef WS63_AUDIO_PCM_RELAY_BUDGET
#error "Kernel context requires the relay/failure ownership audit"
#endif
#endif
/* System-lifetime leases from the already initialized timer1 fixed pool.
 * Never initializes/adapts/deinitializes shared hardware. Task-only init;
 * begin/at/cancel belong to one Host owner. IRQ only signals native_work.
 * Each arm has a non-reused token. Stop invalidates admission before stopping
 * the native timer; failed stop retains its storage and reports a fault.
 * Replacement validates the target before stopping, then refreshes the relative
 * wait after a successful stop. It does not certify native install/IRQ latency. */
typedef struct {
    uint32_t arms,fired,cancelled,stale,errors,early;
    uint32_t allocated,active,armed,generation;
    uint64_t late_max_us;
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
    uint32_t repeat_skipped,cadence_arms,shared_source_fired;
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    uint32_t rx_entry_arms,rx_entry_splits,rx_entry_host_only,rx_full_calls,rx_full_arms,rx_full_due;
    uint32_t rx_earlier,rx_retry_arms;
#endif
} ws63_native_deadline_stats;
audio_result ws63_native_deadline_init(void);
audio_result ws63_native_deadline_begin(uint32_t generation);
/* Same task/exact active generation is an idempotent read, preserving its arm.
 * Otherwise begin only an idle healthy lease. Never cancels/rebinds another
 * generation or hides a sticky failure. Used by the pending START candidate. */
audio_result ws63_native_deadline_ensure(uint32_t generation);
audio_result ws63_native_deadline_at(uint32_t generation,uint64_t absolute_us);
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
/* Keep the source's absolute wake armed even if delivery or playout has an
 * earlier obligation. A zero host target disarms that lane. Host-only at()
 * stops the source lane, and cancel() invalidates and stops both. The source
 * period lets the wake advance even while the producer's next index is held. */
audio_result ws63_native_deadline_stream_at(uint32_t generation,uint64_t source_us,uint64_t host_us,
    uint32_t period_us);
/* Cover the current held RX target on the active Host lane. An equal arm
 * already covers it. An earlier arm stays live and returns BUSY so the owner
 * can check again at its next guarded checkpoint. If the arm being replaced
 * carries the source too, keep the source target on the independent lane
 * before moving Host. An idle source lane
 * does not prevent advancing a Host-only future arm. BUSY leaves the old
 * arms live when the handoff cannot be made or that Host arm is imminent. */
typedef enum { WS63_RX_WAKE_ENTRY,WS63_RX_WAKE_FULL_POLL,WS63_RX_WAKE_RETRY } ws63_rx_wake_origin;
audio_result ws63_native_deadline_cover_rx(uint32_t generation,uint64_t due_us,ws63_rx_wake_origin);
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
/* Before the source flush, arm only a future source target. The Host lane
 * stays live. BUSY means use the ordinary paired selector immediately. */
audio_result ws63_native_deadline_prearm_source(uint32_t generation,uint64_t source_us,uint64_t host_us);
#endif
void ws63_native_deadline_get_source_stats(ws63_native_deadline_stats *);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
/* Same absolute timer and retirement, with a bounded task wake for a newly
 * overdue source target. Only the actual source selector may call this. */
audio_result ws63_native_deadline_at_source(uint32_t generation,uint64_t absolute_us);
#endif
audio_result ws63_native_deadline_cancel(void);
typedef enum {
    WS63_ARM_UNKNOWN,WS63_ARM_DIRECT,WS63_ARM_STREAM,WS63_ARM_RX_ENTRY,WS63_ARM_RX_FULL,WS63_ARM_SOURCE,
    WS63_ARM_RX_RETRY
} ws63_deadline_arm_origin;
/* Healthy retained timer, no live arm/admission; sticky timer faults reject. */
audio_result ws63_native_deadline_quiescent(void);
void ws63_native_deadline_get_stats(ws63_native_deadline_stats *out);
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
/* Read-only relay validation of an exact Host-offered lease. Never grants
 * timer ownership, touches hardware or changes its deadline. IRQ-excluded by
 * the caller; task-only, exact owner/generation/token/due, healthy and future.
 * Only <=one10ms PCM period can suppress a fallback poll. */
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
typedef struct {
    uint64_t source_due,host_due;
    uint32_t generation,source_token,host_token;
} ws63_deadline_idle_pair;
audio_result ws63_native_deadline_idle_pair(uint32_t generation,uint64_t source_due,
    uint64_t host_due,ws63_deadline_idle_pair *out);
audio_result ws63_native_deadline_future(long owner,const ws63_deadline_idle_pair *lease,uint64_t now);
#else
audio_result ws63_native_deadline_future(long owner,uint32_t generation,uint32_t token,
    uint64_t due,uint64_t now);
#endif
#endif
#if defined(WS63_AUDIO_PCM_R1_FAILURES) || defined(WS63_AUDIO_PCM_START_HOLD)
/* Small task-owned timer-history projection. Avoids copying kernel/relay trace
 * structures onto control paths. A history match is not a latency guarantee. */
typedef struct {
    uint64_t fire_due_us,fire_us;
    uint32_t generation,fire_generation,fire_token;
} ws63_deadline_fire;
audio_result ws63_native_deadline_fire_read(ws63_deadline_fire *);
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
typedef struct {
    uint64_t due_us,armed_us,fire_due_us,fire_us;
    uint32_t generation,token,active,armed,fault,fire_generation,fire_token;
    uint32_t arm_origin,fire_origin;
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    uint64_t notify_begin_us,notify_return_us;
    uint32_t fire_tid,fire_priority,fire_irq;
#ifdef WS63_AUDIO_PCM_KERNEL_CONTEXT
    ws63_kernel_context kernel;
#endif
#endif
} ws63_deadline_snapshot;
/* Task-owner atomic metadata only. Last ACCEPTED firing may be unrelated to
 * a particular RX due; never label it that RX's timer without exact matching.
 * No new clock read, timer change, allocation or callback. Failure leaves out. */
audio_result ws63_native_deadline_snapshot(ws63_deadline_snapshot *out);
#endif
#endif
