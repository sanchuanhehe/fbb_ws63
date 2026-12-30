#ifndef WS63_TURN_TRACE_H
#define WS63_TURN_TRACE_H
#include <stdint.h>
/* Task-owned proof only. A pending or invalid public callback cannot stand
 * in for an actual nonduplicate PCM delivery. No data pointers retained. */
typedef struct ws63_turn_callback ws63_turn_callback;
#if defined(WS63_AUDIO_TURN_RX_GAP) && !defined(WS63_AUDIO_TURN_OLD_AXIS)
#define WS63_AUDIO_TURN_OLD_AXIS 1
#endif
#ifdef WS63_AUDIO_TURN_OLD_AXIS
#define WS63_TURN_OLD_AXIS 1
#endif
#if defined(WS63_AUDIO_TURN_RX_GAP) && defined(WS63_AUDIO_PCM_TX_RESERVE) && \
    defined(WS63_AUDIO_PCM_BODY_PSK4M) && defined(WS63_AUDIO_PCM_SOURCE_SLACK) && \
    defined(WS63_AUDIO_PCM_RX_AFTER_LLCP) && defined(WS63_AUDIO_PCM_RX_ENTRY) && \
    defined(WS63_AUDIO_PCM_RECEIVE_BUDGET)
#define WS63_TURN_RX_GAP 1
#include "ws63_audio.h"
enum ws63_gap_refusal {
    GAP_LINEAGE, GAP_NEIGHBOR, GAP_DELIVERY, GAP_HELD, GAP_CLOCKS, GAP_PENDING,
    GAP_AGE, GAP_SLACK, GAP_REFUSALS
};
struct ws63_turn_callback {
    uint64_t earliest,target,callback;
    uint32_t parent,stream,epoch;
    uint16_t sequence;
};
/* Called only after the PCM owner's identity and content checks. */
static inline void ws63_turn_received(ws63_turn_callback *out,uint32_t parent,
    audio_stream_handle h,const audio_rx_info *info,uint64_t at)
{
    const audio_rx_delivery *d=&info->delivery;
    out->callback=0;
    if(info->status!=AUDIO_RX_VALID || info->length!=320 || !d->completion_valid ||
       d->version!=AUDIO_RX_RECEIVE_BUDGET_VERSION || d->reason!=AUDIO_DELIVERY_VALID ||
       d->projection.kind!=AUDIO_DELIVERY_CONDITIONAL_PROJECTION ||
       d->projection.latest_us!=d->target_us || d->observed_us<d->target_us ||
       at<d->observed_us || at>=d->deadline_us)return;
    *out=(ws63_turn_callback){d->projection.earliest_us,d->target_us,at,
        parent,h.generation,d->projection.schedule_epoch,info->sequence};
}
#endif


/* A decision counts a checkpoint, not a frame. Only the Host task writes
 * it. The first failed predicate wins; do not issue diagnostic queries. */
typedef enum {
    TURN_OWNER, TURN_CONTROL, TURN_PRIORITY, TURN_DIRTY_CONTROL, TURN_DIRTY_RX,
    TURN_EMPTY, TURN_HELD, TURN_PLAY, TURN_FIFO, TURN_EARLY, TURN_EXPIRED,
    TURN_CREDIT, TURN_RACE, TURN_BOUND, TURN_REASONS
} ws63_turn_reason;

typedef struct {
    uint16_t seen,reason[TURN_REASONS],published,expired,other;
    uint16_t sink_due,held_due;
    uint8_t saturated;
} ws63_turn_edge;

typedef struct {
    uint32_t stream;
    ws63_turn_edge edge[2];
#ifdef WS63_TURN_OLD_AXIS
    /* Subset of post-PUBLIC checks on a published passive update. */
    uint16_t waiting,eligible,due,bound,published,expired,other;
#endif
#ifdef WS63_TURN_RX_GAP
    /* Disjoint from the passive update subset. */
    uint16_t gap_fit,gap_bound,gap_published,gap_expired,gap_other;
    uint32_t gap_ticket;
    /* Subset whose original phase was restored by confirmed media updates.
     * Each successful GAP decision replaces the flag before ticket binding. */
    uint16_t rejoin_fit,rejoin_bound,rejoin_published,rejoin_expired,rejoin_other;
    uint8_t rejoin_candidate;
    uint16_t gap_blocked[GAP_REFUSALS];
#endif
} ws63_turn_stream;

static inline void ws63_turn_count(ws63_turn_edge *edge,uint16_t *value)
{
    if(*value==UINT16_MAX)edge->saturated=1;
    else ++*value;
}
static inline int ws63_turn_note(ws63_turn_edge *edge,ws63_turn_reason reason)
{
    if(edge)ws63_turn_count(edge,&edge->reason[reason]);
    return 0;
}
#endif
