/* Optional public metadata from the existing secured single-member G owner.
 * Never retain an auth object, security command, pointer or unrelated event.
 * All writers run inside their caller's existing Host IRQ guard. No call here
 * owns, acknowledges, delays or suppresses a native event. */
#ifndef HI3372_PEER_MEMBER_EVENTS_H
#define HI3372_PEER_MEMBER_EVENTS_H
#include <stdint.h>
#include <string.h>

typedef struct {
    uint16_t type, length;
    uint8_t body[36];
} hi3372_member_event;

typedef struct {
    uint32_t generation;
    uint16_t conn, member;
    uint8_t set, algorithm, kdf, mode;
    uint8_t seen, invalid;
    uint16_t reserved;
    hi3372_member_event rows[2];
} hi3372_member_events;

_Static_assert(sizeof(hi3372_member_events)==96, "public member indications v1");
extern hi3372_member_events hi3372_pcm_event_record;

enum { FG_CM=1, FG_LABEL=2, FG_ESTABLISHED=4 };

static inline void hi3372_event_cm(uint32_t gen,uint16_t conn,uint8_t algo,uint8_t kdf,uint8_t mode)
{
    hi3372_member_events *e=&hi3372_pcm_event_record;
    if(e->seen || !gen || conn!=1 || !algo || kdf<1 || kdf>2) {
        e->invalid|=FG_CM;
        return;
    }
    e->generation=gen;
    e->conn=conn;
    e->algorithm=algo;
    e->kdf=kdf;
    e->mode=mode;
    e->seen=FG_CM;
}

static inline void hi3372_member_event_locked(uint32_t gen,uint16_t conn,uint16_t set,uint16_t handle,
    uint16_t type,const uint8_t *p,uint16_t length)
{
    /* 0x39 uses a different body without the active-label byte. */
    if(type!=0x61 && type!=0x62)return;
    hi3372_member_events *e=&hi3372_pcm_event_record;
    unsigned label=type==0x61;
    unsigned bit=label?FG_LABEL:FG_ESTABLISHED;
    unsigned base=label?1u:2u;
    if(e->invalid || e->seen!=(label?FG_CM:FG_CM|FG_LABEL) || gen!=e->generation ||
       conn!=e->conn || set!=8 || handle!=0xa2 || !p || length!=(label?36:35) ||
       p[0] || p[base]!=conn || p[base+1] || p[base+2]!=handle || p[base+3] ||
       (label?(p[5]!=set || p[19]!=1):(e->set!=set || e->member!=handle))) {
        e->invalid|=bit;
        return;
    }
    hi3372_member_event *row=&e->rows[!label];
    e->set=(uint8_t)set;
    e->member=handle;
    row->type=type;
    row->length=length;
    memcpy(row->body,p,length);
    e->seen|=bit;
}
#endif
