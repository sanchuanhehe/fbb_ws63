#ifndef WS63_HOST_WALL_H
#define WS63_HOST_WALL_H
#include <stdint.h>

/* One immutable, post-run AP1 record per boot. All writers run on the
 * registered Host inside an existing IRQ exclusion. The last marker owns
 * the interval to the next marker or leave, including preemption. */
enum { HOST_WALL_POSTS=192, HOST_WALL_STAGES=25, HOST_WALL_VERSION=1 };
typedef struct {
    uint32_t intervals,wall_us,irq_us,peak_us;
} ws63_wall_bucket;
typedef struct {
    uint32_t version,last_stage,parent,generation,first_post,last_post,posts,marked;
    uint32_t wall_us,irq_us,dirty,source_pending,rx_pending,host_pending,host_only,errors;
    uint32_t first_lo,first_hi,last_lo,last_hi;
    uint32_t signals,with_timer,multiple,peak_signals,marked_wall,marked_irq;
    ws63_wall_bucket stage[HOST_WALL_STAGES];
    uint32_t sealed;
} ws63_wall_report;
_Static_assert(sizeof(ws63_wall_report)==508,"AP1 wall report v1");
typedef struct {
    uint64_t last_us;
    uint32_t irq,stage,post,active;
    uint32_t wall_start,irq_start,signal_start;
} ws63_wall_cursor;

static inline void wall_invalid(ws63_wall_report *r,ws63_wall_cursor *c)
{
    if(!r->sealed){ c->active=0;r->errors=1;r->sealed=1; }
}

static inline void wall_enter(ws63_wall_report *r,ws63_wall_cursor *c,
    uint32_t parent,uint32_t generation,uint32_t post,uint32_t last_stage,
    uint64_t now,uint32_t irq,uint32_t signals)
{
    if(r->sealed)return;
    if(!parent || !generation || !post || !now || c->active ||
        !last_stage || last_stage>=HOST_WALL_STAGES) {
        wall_invalid(r,c);return;
    }
    if(!r->posts) {
        r->version=HOST_WALL_VERSION;r->parent=parent;r->generation=generation;
        r->first_post=post;r->first_lo=(uint32_t)now;r->first_hi=(uint32_t)(now>>32);
        r->last_stage=last_stage;
    } else if(parent!=r->parent || generation!=r->generation || post!=r->last_post+1u ||
              last_stage!=r->last_stage || now<c->last_us) {
        wall_invalid(r,c);return;
    }
    *c=(ws63_wall_cursor){now,irq,0,post,1,r->wall_us,r->irq_us,signals};
}

static inline void wall_boundary(ws63_wall_report *r,ws63_wall_cursor *c,
    uint32_t next,uint64_t now,uint32_t irq)
{
    if(!c->active)return;
    uint64_t elapsed=now-c->last_us;
    uint32_t handlers=irq-c->irq; /* modulo 2^32 within this bounded interval */
    if(next>r->last_stage || now<c->last_us || elapsed>UINT32_MAX-r->wall_us ||
       handlers>elapsed || r->stage[c->stage].intervals==UINT32_MAX) {
        wall_invalid(r,c);return;
    }
    uint32_t dt=(uint32_t)elapsed;
    ws63_wall_bucket *b=&r->stage[c->stage];
    ++b->intervals;b->wall_us+=dt;b->irq_us+=handlers;
    if(dt>b->peak_us)b->peak_us=dt;
    r->wall_us+=dt;r->irq_us+=handlers;
    c->last_us=now;c->irq=irq;c->stage=next;
}

static inline void wall_finish(ws63_wall_report *r,ws63_wall_cursor *c,
    uint32_t parent,uint32_t generation,uint32_t post,int marked,unsigned dirty,uint32_t signals)
{
    if(!c->active)return;
    if(post!=c->post || generation!=r->generation || parent!=r->parent ||
        c->stage!=0 || signals==UINT32_MAX || signals<c->signal_start ||
        signals-c->signal_start>UINT32_MAX-r->signals){wall_invalid(r,c);return;}
    uint32_t delta=signals-c->signal_start;
    r->signals+=delta;
    if(delta)++r->with_timer;
    if(delta>1u)++r->multiple;
    if(delta>r->peak_signals)r->peak_signals=delta;
    r->last_lo=(uint32_t)c->last_us;r->last_hi=(uint32_t)(c->last_us>>32);
    r->last_post=post;
    if(marked) {
        ++r->marked;r->marked_wall+=r->wall_us-c->wall_start;r->marked_irq+=r->irq_us-c->irq_start;
    }
    if(dirty)++r->dirty;
    if(dirty&4u)++r->source_pending;
    if(dirty&16u)++r->rx_pending;
    if(dirty&64u)++r->host_pending;
    if(dirty==64u)++r->host_only;
    c->active=0;
    if(++r->posts==HOST_WALL_POSTS)r->sealed=1;
}
#endif
