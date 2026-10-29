#include "audio_map_timeline.h"
#include <string.h>
static int valid(const uint8_t *m)
{
    if((m[0]&1u)||(m[2]&0x40u)||(m[9]&0xc0u)) return 0;
    unsigned bits=0;
    for(unsigned n=0;n<10;n++) for(unsigned bit=0;bit<8;bit++) bits+=(m[n]>>bit)&1u;
    return bits>=2;
}
static int64_t delta(uint32_t a,uint32_t b)
{
    uint32_t d=(a-b)&AUDIO_RADIO_MASK;
    return d<(1u<<29)?(int64_t)d:(int64_t)d-(1ll<<30);
}
audio_result audio_map_record(audio_map_timeline *t,const audio_map_transition *v)
{
    if(!t || !v) return AUDIO_E_ARGUMENT;
    if(t->fault) return t->fault;
    if(!v->revision || v->instant>AUDIO_RADIO_MASK || v->approved>1 || v->settled>1 ||
       !valid(v->old_map) || !valid(v->new_map)) return t->fault=AUDIO_E_DATA;
    if(t->count) {
        audio_map_transition *last=&t->entries[t->count-1u];
        if(v->observed_us<last->observed_us) return t->fault=AUDIO_E_STALE;
        if(v->revision==last->revision) {
            if(memcmp(last->old_map,v->old_map,10) || memcmp(last->new_map,v->new_map,10) ||
               (last->approved && !v->approved) || (last->settled && (!v->settled || last->instant!=v->instant)))
                return t->fault=AUDIO_E_DATA;
            *last=*v;return AUDIO_OK;
        }
        if(last->revision==UINT32_MAX || v->revision!=last->revision+1u ||
           !last->approved || !last->settled || memcmp(last->new_map,v->old_map,10) ||
           (v->observed_us-last->observed_us<4000000u && delta(v->instant,last->instant)<=0))
            return t->fault=AUDIO_E_DATA;
    }
    if(t->count==AUDIO_MAP_HISTORY) {
        memmove(t->entries,t->entries+1,(AUDIO_MAP_HISTORY-1u)*sizeof(t->entries[0]));
        --t->count;t->truncated=1;
    }
    t->entries[t->count++]=*v;return AUDIO_OK;
}
audio_result audio_map_select(const audio_map_timeline *t,audio_radio_instant begin,
    uint32_t span,uint64_t now,audio_map_selection *out)
{
    if(!t || !out || begin.coarse>AUDIO_RADIO_MASK || begin.fine_us>=125 || !span || span>1000000u)
        return AUDIO_E_ARGUMENT;
    if(t->fault) return t->fault;
    if(!t->count) return AUDIO_E_BUSY;
    audio_map_selection selected={0};memcpy(selected.map,t->entries[0].old_map,10);
    for(unsigned n=0;n<t->count;n++) {
        const audio_map_transition *e=&t->entries[n];
        if(now<e->observed_us) return AUDIO_E_STALE;
        /* With the +/-1s publication/projection contracts, a settled update
         * older than4s precedes every admissible event, even after coarse wrap
         * or a day with no map change. Do not compare an ancient modular tick. */
        int aged=now-e->observed_us>=4000000u;
        int64_t d=delta(begin.coarse,e->instant)*125+begin.fine_us;
        if(!aged && d<0) {
            if(d+(int64_t)span>0) return AUDIO_E_BUSY;
            if(n==0 && t->truncated) return AUDIO_E_STALE;
            break;
        }
        if(!e->approved || (aged && !e->settled)) return AUDIO_E_STATE;
        selected.revision=e->revision;selected.instant=e->instant;
        memcpy(selected.map,e->new_map,10);
    }
    *out=selected;return AUDIO_OK;
}
