#ifndef WS63_RF_RECEIPT_H
#define WS63_RF_RECEIPT_H
/* Local synthetic 309 test only. Index by captured ticket, never by peer
 * input. The only comparison is after the owner has erased its material. */
#include <stdint.h>
#include <string.h>

#define WS63_RF_TICKETS 32u
#define WS63_RF_DIGEST 32u
typedef struct {
    uint8_t body[WS63_RF_DIGEST], frame[WS63_RF_DIGEST];
} ws63_rf_digest_pair;
typedef struct {
    ws63_rf_digest_pair digests;
    uint16_t event, pd, offset;
    uint8_t valid, unchanged, selected;
} ws63_rf_ticket;
typedef struct {
    ws63_rf_ticket rows[WS63_RF_TICKETS];
    uint64_t until;
    uint32_t used, eligible, error;
    uint8_t closed, taken;
} ws63_rf_receipts;
typedef struct {
    uint16_t ticket, event, pd, offset;
    uint8_t body_matches, frame_matches, consistent, unchanged, selected;
} ws63_rf_match;

static inline void ws63_rf_erase(void *where,size_t size)
{
    volatile uint8_t *p=where;
    while(size--) *p++=0;
}

static inline int ws63_rf_same(const uint8_t *x,const uint8_t *y)
{
    unsigned diff=0;
    for(unsigned i=0;i<WS63_RF_DIGEST;i++)diff|=x[i]^y[i];
    return diff==0;
}

/* An empty set, missing body or conflicting match cannot decide the MIC.
 * All digests are consumed together. No lookup by caller-specified packet
 * number and no hashes or expected bytes in the result. */
static inline ws63_rf_match ws63_rf_compare(ws63_rf_receipts *r,const ws63_rf_digest_pair *air,uint64_t now)
{
    ws63_rf_match m={0};
    if(!r->closed || r->taken)return m;
    r->taken=1;
    if(air && now && now<r->until && !r->error && r->used && r->eligible<=WS63_RF_TICKETS) {
        unsigned hit=0,valid=0,invalid=0;
        for(unsigned i=0;i<WS63_RF_TICKETS;i++) {
            ws63_rf_ticket *t=&r->rows[i];
            uint8_t used=(uint8_t)!!(r->used&(UINT32_C(1)<<i));
            invalid|=(unsigned)(t->valid!=used);
            int present=t->valid==1 && used;
            unsigned body=(unsigned)(ws63_rf_same(t->digests.body,air->body)&present);
            unsigned frame=(unsigned)(ws63_rf_same(t->digests.frame,air->frame)&present);
            m.body_matches+=(uint8_t)body;
            m.frame_matches+=(uint8_t)frame;
            hit+=body*frame;
            valid+=(unsigned)present;
            if(body) {
                m.ticket=(uint16_t)(i+1u);m.event=t->event;m.pd=t->pd;m.offset=t->offset;
                m.unchanged=t->unchanged;m.selected=t->selected;
            }
        }
        if(!invalid && valid==r->eligible && m.body_matches==1u && m.frame_matches<=1u && hit==m.frame_matches)
            m.consistent=1;
        else m=(ws63_rf_match){0};
    }
    ws63_rf_erase(r->rows,sizeof(r->rows));
    return m;
}

/* The 309 fixture transmits only the normal second node 16 kHz ramp.
 * Cross-check EM rather than assuming a ticket is an audio sequence.
 * A skipped source index simply fails this restricted observation. */
static inline uint16_t ws63_rf_sample(uint32_t ticket,unsigned i)
{ return (uint16_t)(0x8002u+(ticket-1u)*160u+i); }
static inline int ws63_rf_ramp(const volatile uint8_t *p,uint32_t ticket)
{
    if(!p || !ticket || ticket>WS63_RF_TICKETS)return 0;
    unsigned diff=0;
    for(unsigned i=0;i<160u;i++) {
        uint16_t expected=ws63_rf_sample(ticket,i);
        diff|=(unsigned)p[2*i]^(expected&255u);
        diff|=(unsigned)p[2*i+1]^(expected>>8);
    }
    return !diff;
}

static inline int ws63_rf_decode(const uint8_t *s,ws63_rf_digest_pair *out)
{
    if(!s || !out)return 0;
    for(unsigned n=0;n<128u;n++) {
        unsigned c=s[n];
        if(c>='0' && c<='9')c-='0';
        else if(c>='a' && c<='f')c=c-'a'+10;
        else return 0;
        unsigned i=(n>>1)%32;
        uint8_t *p=n<64u?out->body:out->frame;
        p[i]=(uint8_t)((n&1u)?((unsigned)p[i]|c):(c<<4));
    }
    return !s[128];
}
#endif
