#ifndef WS63_TX_RETIRE_TRACE_H
#define WS63_TX_RETIRE_TRACE_H

#include "ws63_native_tx.h"
#if !defined(WS63_AUDIO_VENDOR_TX_RETIRE) || !defined(WS63_AUDIO_VENDOR_TX_PD)
#error Retire trace belongs only to the isolated T diagnostic
#endif

/* Fixed-width scalar fields, never a media buffer. No C structure is cast
 * onto UART bytes. Each field is emitted most significant nibble first. */
enum { WS63_RETIRE_WORDS=12, WS63_RETIRE_PER_LINE=3 };
typedef struct {
    uint16_t rows[WS63_TX_PD_LIMIT][WS63_RETIRE_WORDS];
    uint32_t omitted;
    unsigned used;
#ifdef WS63_AUDIO_QUERY_RESTART
    uint32_t first_source,first_count,second_source,identity_errors;
#endif
#ifdef WS63_AUDIO_VENDOR_FLUSH_FIRST
    uint16_t first_flush[WS63_TX_PD_LIMIT];
#endif
    /* Saved raw returns only, indexed by TXPD+10 bits 8:7. No air interpretation. */
    uint16_t pd10[4];
} ws63_tx_retire_trace;
_Static_assert(WS63_TX_PD_LIMIT<=UINT16_MAX,"PD10 trace counter capacity");

#ifdef WS63_AUDIO_QUERY_RESTART
/* The native owner survives STOP. Split at the accepted source operation,
 * including a window with zero tickets. Never infer the split from row 300. */
static inline void ws63_tx_retire_start(ws63_tx_retire_trace *t,uint32_t generation)
{
    if(generation && !t->first_source && !t->used)t->first_source=generation;
    else if(t->first_source && generation && generation==t->first_source+1u && !t->second_source)
        t->second_source=generation;
    else if(t->identity_errors<UINT32_MAX)++t->identity_errors;
}
#else
static inline void ws63_tx_retire_reset(ws63_tx_retire_trace *t)
{
    t->used=0;t->omitted=0;
    for(unsigned i=0;i<4;i++)t->pd10[i]=0;
}
#endif

static inline void ws63_tx_retire_record(ws63_tx_retire_trace *t,const ws63_native_tx_result *r,
                                        uint32_t parent,uint32_t source,uint16_t handle)
{
    if(t->used>=WS63_TX_PD_LIMIT) {
        if(t->omitted<UINT32_MAX)++t->omitted;
        return;
    }
    const ws63_tx_pd_snapshot *d=&r->pd;
    uint16_t *v=t->rows[t->used++];
    /* A collected cancellation can have no native descriptor. Preserve that
     * distinction before folding context and result into the legacy flags. */
    if(r->raw_valid)++t->pd10[(r->status10&0x0180u)>>7];
#ifdef WS63_AUDIO_QUERY_RESTART
    if(!t->second_source)++t->first_count;
    if((!t->first_source || r->source_generation!=source || !source ||
        source!=(t->second_source?t->second_source:t->first_source) ||
        r->generation!=parent || t->first_count>300u || t->used-t->first_count>300u) &&
       t->identity_errors<UINT32_MAX)++t->identity_errors;
#endif
    uint32_t adjusted=(d->coarse+d->shift)&0x3fffffffu;
    v[0]=(uint16_t)r->ticket;v[1]=r->native_event;v[2]=d->retire_event;
    v[3]=d->pd;v[4]=d->head;v[5]=r->status8;v[6]=r->status10;
    v[7]=(uint16_t)((r->generation==parent && r->source_generation==source && d->handle==handle &&
                     r->ticket && r->ticket<=UINT16_MAX && r->generated_valid && r->accepted_valid?1u:0u) |
        (r->raw_valid && !r->retire_context && r->result==AUDIO_E_TX_UNCONFIRMED?2u:0u) |
        (d->armed && d->observed==1 && !d->native_result && d->callback==r->native_event &&
         d->event==r->native_event && d->head==d->head_end?4u:0u) |
        (d->clock_sampled && d->clock_event==d->retire_event?8u:0u) |
        (d->program4==d->offset && d->pd4==d->offset && d->offset && !(d->offset&3u)?16u:0u) |
        (r->length==320 && (d->program24&0x7ffu)==324 && (d->pd24&0x7ffu)==324?32u:0u) |
        (!r->wire_sequence && r->wire_counter==r->native_event && r->packet_counter==r->wire_counter+1u?64u:0u) |
        (!(r->programmed_status8&128u) && !((d->pd8|d->pd10)&128u)?128u:0u));
    v[8]=(uint16_t)(adjusted>>16);v[9]=(uint16_t)adjusted;
    v[10]=(uint16_t)(d->deadline>>16);v[11]=(uint16_t)d->deadline;
#ifdef WS63_AUDIO_VENDOR_FLUSH_FIRST
    /* Join by immutable row offset. Reject incomplete legacy identity and
     * clocks, and observations later than the release event. */
    uint16_t w=d->first_flush;
    if(v[7]!=255u)w=4;
    else if((w&0x8000u) && (uint16_t)(v[2]-v[1])<((w>>14)&1u))w=1;
    t->first_flush[t->used-1u]=w;
#endif
}

enum { WS63_RETIRE_TEXT=WS63_RETIRE_PER_LINE*WS63_RETIRE_WORDS*4+1 };
static inline void ws63_tx_retire_encode(const ws63_tx_retire_trace *t,unsigned first,
                                        char line[WS63_RETIRE_TEXT])
{
    unsigned p=0;
    if(first<t->used && first<WS63_TX_PD_LIMIT) {
        for(unsigned i=first;i<t->used && i<WS63_TX_PD_LIMIT && i-first<WS63_RETIRE_PER_LINE;i++)
            for(unsigned j=0;j<WS63_RETIRE_WORDS;j++)
                for(unsigned n=4;n;n--)line[p++]="0123456789abcdef"[(t->rows[i][j]>>(4u*(n-1u)))&15u];
    }
    line[p]=0;
}
#ifdef WS63_AUDIO_VENDOR_FLUSH_FIRST
enum { WS63_FIRST_PER_LINE=32 };
_Static_assert(WS63_FIRST_PER_LINE*4u<WS63_RETIRE_TEXT,"first flush line overflow");
static inline void ws63_tx_first_encode(const ws63_tx_retire_trace *t,unsigned first,
                                       char line[WS63_RETIRE_TEXT])
{
    unsigned p=0;
    for(unsigned i=first;i<t->used && i<WS63_TX_PD_LIMIT && i-first<WS63_FIRST_PER_LINE;i++)
        for(unsigned n=4;n;n--)line[p++]="0123456789abcdef"[(t->first_flush[i]>>(4u*(n-1u)))&15u];
    line[p]=0;
}
#endif
#endif
