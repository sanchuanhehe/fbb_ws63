#ifndef AUDIO_IOB_LABELS_H
#define AUDIO_IOB_LABELS_H
#include "audio_iob_wire.h"
#define AUDIO_IOB_LABEL_COUNT 16u
#define AUDIO_IOB_PARAMETER_BYTES 52u
/* Serialized control owner. Callbacks are backend operations, never application
 * logic: validate canonical ESTABLISH-relative values, copy/send a RAW packet,
 * and prove transport TX quiescence. No default successful backend exists. */
typedef struct {
    void *user;
    audio_result (*validate)(void *,const audio_iob_wire *);
    audio_result (*send)(void *,uint16_t,const audio_iob_wire *);
    audio_result (*quiet)(void *);
} audio_iob_label_ops;
typedef enum { AUDIO_LABEL_RX,AUDIO_LABEL_TX_ACK,AUDIO_LABEL_REJECT } audio_iob_label_event;
typedef struct {
    uint8_t bytes[AUDIO_IOB_PARAMETER_BYTES]; /* canonical REQ encoding */
    uint32_t epoch;
    uint8_t valid;
} audio_iob_label;
typedef struct {
    uint32_t requests,responses,rejections,acks,duplicates,completed,cancelled,timeouts,stale;
} audio_iob_label_stats;
typedef struct {
    audio_iob_label labels[AUDIO_IOB_LABEL_COUNT];
    audio_iob_wire scratch; /* owned, no deep control-stack wire copy */
    audio_iob_label_ops ops;
    uint8_t request[AUDIO_IOB_PARAMETER_BYTES],response[AUDIO_IOB_PARAMETER_BYTES];
    uint32_t generation,epoch,sequence;
    uint64_t deadline_us,last_us;
    audio_result result;
    audio_iob_label_stats stats;
    uint16_t used_tags,tx_opcode;
    uint8_t role,bound,busy,active,sent,acked,received,negative,finished,poisoned,needs_parent_close,tag,aborting;
} audio_iob_labels;
/* Once per parent binding. Reset/rebind only AFTER transport/parent retirement.
 * No allocator, native pointer, secret key or implicit update/installation. */
audio_result audio_iob_labels_bind(audio_iob_labels *,uint32_t generation,uint8_t role,const audio_iob_label_ops *);
/* Set real current ISO epoch, only between procedures. Labels stay parent-owned.
 * Immutable tag contents: replacing a tag requires a future explicit protocol,
 * not overwriting an accepted parameter set while old events may still use it. */
audio_result audio_iob_labels_scope(audio_iob_labels *,uint32_t epoch);
/* G sends REQ; OK accepts this asynchronous operation, not its peer result.
 * Caller provides canonical G->T/ESTABLISH receiver order and actual counts.
 * Deadline is absolute, <=2s ahead; BUSY/retries never extend it. */
audio_result audio_iob_labels_request(audio_iob_labels *,uint32_t generation,
    const audio_iob_wire *,uint64_t now_us,uint64_t deadline_us);
/* Raw LLCP fields, same parent generation. Only task owner may route an event,
 * exactly once. ACK retires control ownership; it is not label acceptance. */
audio_result audio_iob_labels_event(audio_iob_labels *,uint32_t generation,
    audio_iob_label_event,uint16_t opcode,const audio_iob_wire *,uint64_t now_us,uint64_t deadline_us);
/* At most one backend submission per poll. Ready gates real native ISO/context.
 * Timeout/cancel after publication quarantines this owner until parent cleanup;
 * no retry with a reused tag/old response. quiet proves resources, not success. */
audio_result audio_iob_labels_poll(audio_iob_labels *,uint64_t now_us,int ready);
audio_result audio_iob_labels_cancel(audio_iob_labels *,audio_result);
/* One terminal result, only after control TX is safe. Success confirms a
 * matching parameter response/ACK, NOT radio update or PCM delivery. */
audio_result audio_iob_labels_take(audio_iob_labels *,uint32_t generation,uint32_t *sequence,audio_result *result);
#endif
