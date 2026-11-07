#ifndef AUDIO_ZERO_TRACE_H
#define AUDIO_ZERO_TRACE_H
#include "ws63_audio.h"
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
#define AUDIO_ZERO_TRACE_CAPACITY 32u
#define AUDIO_ZERO_HISTORY_CAPACITY 16u
/* Diagnostic metadata only. No PCM storage, scheduling or acceptance authority.
 * Match within one generation/sequence and a1s local window; retain unknown
 * when history is unavailable. Never infer RF cause from absent metadata. */
typedef struct {
    uint32_t seen,used,overflow,history_overwrites,invalid,saturated,tx_seen,tx_used,tx_overflow;
} audio_zero_scope;
typedef struct {
    uint64_t scheduled_us,generated_us,deadline_us,completed_us;
    uint32_t generation,ticket,source_index;
    uint64_t window_counter;
    int32_t result;
    uint8_t active,window_valid,native_called,native_accepted,stage;
} audio_zero_tx;
typedef struct {
    uint64_t counter,enqueue_before_us,enqueue_after_us,dequeued_us;
    uint64_t target_us,host_us,formal_us,late_us;
    uint32_t generation,native_epoch,rx_epoch;
    int32_t push_result;
    uint16_t sequence;
    uint8_t native_valid,push_seen,formal_seen,late_seen;
} audio_zero_evidence;
typedef struct {
    audio_zero_evidence evidence;
    uint64_t planned_us,decision_before_us,decision_after_us,consume_enter_us,consume_return_us,skipped;
    uint32_t generation;
    uint16_t sequence;
    uint8_t matching_state,used_before,used_after,radio_lost,rebuffering,callback,clock_valid;
} audio_zero_record;
typedef struct {
    audio_zero_record records[AUDIO_ZERO_TRACE_CAPACITY];
    audio_zero_evidence history[AUDIO_ZERO_HISTORY_CAPACITY];
    audio_zero_tx tx_pending[AUDIO_TX_SLOTS],tx_failures[AUDIO_ZERO_TRACE_CAPACITY];
    uint32_t seen,used,overflow,history_next,history_overwrites,invalid,saturated;
    uint32_t tx_seen,tx_used,tx_overflow;
    uint8_t reported;
} audio_zero_trace;
/* _locked entry points are called only by the core under its existing lock. */
unsigned audio_zero_decision_locked(audio_context *,uint64_t,uint64_t,unsigned,unsigned);
void audio_zero_return_locked(audio_context *,unsigned,uint64_t,uint64_t,int);
void audio_zero_late_locked(audio_context *,uint32_t,uint16_t,uint64_t);
/* Owning task hooks, copied metadata only; never application logic in ISR. */
void audio_zero_native(audio_context *,const audio_zero_evidence *);
void audio_zero_formal(audio_context *,uint32_t,uint16_t,uint64_t);
void audio_zero_tx_source(audio_context *,uint32_t,uint32_t,uint32_t,uint64_t,uint64_t,uint64_t);
void audio_zero_tx_sent(audio_context *,uint32_t,uint32_t,audio_result);
void audio_zero_tx_window(audio_context *,uint32_t,uint32_t,uint64_t,unsigned,unsigned,audio_result);
audio_result audio_zero_tx_read(audio_context *,unsigned,audio_zero_tx *);
audio_result audio_zero_read(audio_context *,unsigned,audio_zero_record *,audio_zero_scope *);
#endif
#endif
