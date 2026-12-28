/* Isolated FangGe G / WS63 T observer. Indices are native events, not PSNs.
 * No output on an active link. Aliases must be checked in the final ELF. */
#include "ws63_vendor_turn.h"
#ifdef WS63_AUDIO_VENDOR_TURN
#include "soc_osal.h"
#include <stddef.h>

extern int native_evt_task_gle_iob_isr_cbk(uint8_t,void *,const void *);
extern unsigned native_evt_task_gle_iob_status(void *);

enum {
    FROM_RX=1u<<11, RX10=1u<<12, END8=1u<<13, END9=1u<<14, RX_PD=1u<<15,
    STAT=1u<<14, MODE=1u<<10, WALK=1u<<11, REJECT=1u<<12, READY=1u<<13,
    OTHER_HEAD=1u<<14, OTHER_FREE=1u<<15, TICKET=1023
};
_Static_assert(WS63_TURN_LIMIT<1024 && sizeof(ws63_turn_log)<=9240,"bounded T event trace");
static ws63_turn_log evidence;
static const volatile uint8_t *owner;
static uint16_t *dispatch, *walk;
static void *selected; /* only while the original native walk runs */
static unsigned kind,mode,in_dispatch,in_walk;
static int owned_walk;
static uint32_t walk_shift;
static uint16_t walk_event;

static uint32_t shift_now(void)
{
    return *(const volatile uint32_t *)(owner+84);
}
static uint16_t event_now(void)
{
    return (uint16_t)(owner[148]|((uint16_t)owner[149]<<8));
}

static void bad(void)
{
    if(evidence.errors!=UINT32_MAX)++evidence.errors;
}
static uint16_t *entry(uint16_t e)
{
    if(e>=WS63_TURN_LIMIT) {
        if(evidence.overflow!=UINT32_MAX)++evidence.overflow;
        return NULL;
    }
    if(e>=evidence.count)evidence.count=(uint32_t)e+1u;
    return evidence.rows[e];
}

void ws63_turn_arm_locked(void *env,uint16_t handle,uint32_t generation,uint32_t installation)
{
    if(!env || ((uintptr_t)env&3u) || !generation || !installation || evidence.installation) { bad();return; }
    owner=env;evidence.handle=handle;evidence.generation=generation;evidence.installation=installation;
}

void ws63_turn_retire_locked(void *env,uint32_t generation,uint32_t installation)
{
    if(!owner || env!=owner)return;
    if(in_dispatch || in_walk || generation!=evidence.generation ||
       installation!=evidence.installation)bad();
    owner=NULL;evidence.closed=1;
}

const ws63_turn_log *ws63_turn_closed(uint32_t generation,uint16_t handle)
{
    if(osal_in_interrupt() || !evidence.closed || generation!=evidence.generation ||
       handle!=evidence.handle || owner || in_walk || in_dispatch)return NULL;
    return &evidence;
}

/* The original task pointer and info remain owned by the caller. Capture type
 * before dispatch collapses 8/9. An overlapping callback invalidates the proof. */
int evt_task_gle_iob_isr_cbk(uint8_t event,void *task,const void *info)
{
    if(event<8 || event>10)return native_evt_task_gle_iob_isr_cbk(event,task,info);
    unsigned k=osal_irq_lock();
    int track=owner && owner==task;
    ++in_dispatch;
    if(in_dispatch!=1 && (track || dispatch))bad();
    if(track) {
        if(!info)bad();
        else if(in_dispatch==1) {
            const uint8_t *p=info;
            kind=event;dispatch=entry((uint16_t)(p[8]|((uint16_t)p[9]<<8)));
            if(dispatch) {
                unsigned bit=event==10?RX10:event==8?END8:END9;
                if(dispatch[1]&(event==10?RX10|END8|END9:END8|END9))bad();
                dispatch[1]|=(uint16_t)bit;
            }
        }
    }
    osal_irq_restore(k);
    int rc=native_evt_task_gle_iob_isr_cbk(event,task,info);
    k=osal_irq_lock();
    if(track && rc)bad();
    if(!--in_dispatch)dispatch=NULL;
    osal_irq_restore(k);
    return rc;
}

void ws63_turn_rx_locked(void *env,uint32_t generation,uint16_t event,uint16_t status,uint16_t word)
{
    if(!owner || owner!=env)return;
    if(generation!=evidence.generation || in_dispatch!=1 || !dispatch ||
       dispatch!=entry(event) || (dispatch[1]&RX_PD)) { bad();return; }
    dispatch[0]=status;
    dispatch[1]|=(uint16_t)(RX_PD | (kind==10?FROM_RX:0u) | (word>>5));
}

/* The original statistics clock read is after RX and before FSM publication.
 * Save the full shifted 30-bit tick, not a packet arrival or an RF timestamp. */
void ws63_turn_stats_clock(uint32_t raw)
{
    unsigned k=osal_irq_lock();
    if(owner && in_dispatch==1 && dispatch && kind!=10) {
        uint16_t e=event_now();
        if(dispatch!=entry(e) || (dispatch[2]&STAT))bad();
        else {
            uint32_t now=(raw+shift_now())&0x3fffffffu;
            dispatch[2]=(uint16_t)(STAT|(now>>16));dispatch[3]=(uint16_t)now;
        }
    }
    osal_irq_restore(k);
}

unsigned evt_task_gle_iob_flush_and_free_txnode(void *env,unsigned source)
{
    unsigned k=osal_irq_lock();
    int track=owner && owner==env;
    if(++in_walk!=1) { if(track || owned_walk)bad(); }
    else {
        owned_walk=track;
        if(track) {
            if(source>1)bad();
            walk_event=event_now();walk_shift=shift_now();
        }
        mode=source;selected=NULL;walk=NULL;
    }
    osal_irq_restore(k);
    unsigned rc=native_evt_task_gle_iob_flush_and_free_txnode(env,source);
    k=osal_irq_lock();
    if(in_walk==1 && track && !ws63_turn_owns_walk_locked(env))bad();
    if(!--in_walk) {
        if(walk && (((walk[4]&READY) && selected) || ((walk[4]&REJECT) && !selected)))bad();
        walk=NULL;selected=NULL;owned_walk=0;
    }
    osal_irq_restore(k);
    return rc;
}

int ws63_turn_owns_walk_locked(void *env)
{
    return owner && owner==env && in_walk==1 && owned_walk &&
        walk_event==event_now() && walk_shift==shift_now();
}

/* One new PDU per group. The first flush clock covers up to two INFLIGHT
 * nodes. Record the visit separately: seeing the clock is NOT seeing a head. */
void ws63_turn_first_locked(void *env,uint32_t gen,uint16_t e,uint32_t ticket,void *node,uint16_t first)
{
    if(!owner || owner!=env)return;
    uint16_t *r=entry(e);
    if(!r)return;
    if(gen!=evidence.generation || !ws63_turn_owns_walk_locked(env) || walk || !ticket || ticket>TICKET ||
       !node || r[4] || !(first&0x8000u)) { bad();return; }
    walk=r;selected=node;
    r[4]=(uint16_t)(WALK|(mode?MODE:0u)|ticket);
    r[5]=first;
}

/* The vendor predicate is reached only before the deadline, with mode=1.
 * Return the actual predicate unchanged. Never read the PD or pop a node. */
unsigned evt_task_gle_iob_status(void *node)
{
    unsigned rc=native_evt_task_gle_iob_status(node);
    unsigned k=osal_irq_lock();
    if(in_walk==1 && walk) {
        if(!mode || rc>1)bad();
        else if(!selected)bad();
        else if(node!=selected)walk[4]|=OTHER_HEAD;
        else if(walk[4]&(REJECT|READY))bad();
        else walk[4]|=(uint16_t)(rc?READY:REJECT);
    }
    osal_irq_restore(k);
    return rc;
}

void ws63_turn_free_locked(void *env,uint32_t gen,uint16_t e,uint32_t ticket,void *node,uint16_t first)
{
    if(!owner || owner!=env)return;
    uint16_t *r=entry(e);
    if(!r)return;
    if(gen!=evidence.generation || ticket!=(r[4]&TICKET) || first!=r[5] || !(r[4]&WALK))bad();
    if(in_walk==1 && walk) {
        if(node==selected)selected=NULL;
        else if(selected && ticket+1u==(walk[4]&TICKET) && e+1u<WS63_TURN_LIMIT &&
                evidence.rows[e+1u]==walk &&
                !(walk[4]&(READY|REJECT|OTHER_FREE)))walk[4]|=OTHER_FREE;
        else bad();
    }
}
#endif
