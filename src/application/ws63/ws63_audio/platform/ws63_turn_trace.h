#ifndef WS63_TURN_TRACE_H
#define WS63_TURN_TRACE_H
#include <stdint.h>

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
    /* Subset of post-PUBLIC checks on a published passive update. */
    uint16_t waiting,eligible,due,bound,published,expired,other;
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
