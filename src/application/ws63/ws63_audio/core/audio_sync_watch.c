#include "audio_sync_watch.h"

static audio_result time_check(audio_sync_watch *s,uint64_t now)
{
    if(now<s->last_us)return AUDIO_E_STALE;
    if(s->expired)return AUDIO_E_TIMEOUT;
    if(s->lost && now-s->lost_us>=1000000u) {
        s->expired=1;return AUDIO_E_TIMEOUT;
    }
    return AUDIO_OK;
}
audio_result audio_sync_watch_event(audio_sync_watch *s,uint16_t event,uint8_t step,uint64_t now)
{
    if(!s || !step)return AUDIO_E_ARGUMENT;
    if(!s->active) {
        *s=(audio_sync_watch){.event=event,.step=step,.active=1,.last_us=now};
        return AUDIO_OK;
    }
    if(step!=s->step)return AUDIO_E_STALE;
    uint16_t delta=(uint16_t)(event-s->event);
    if(!delta || delta>=0x8000u || delta%step)return AUDIO_E_STALE;
    audio_result r=time_check(s,now);if(r!=AUDIO_OK)return r;
    uint32_t groups=delta/step;
    if(s->closed>UINT32_MAX-groups || (!s->observed && s->missing>UINT32_MAX-groups))return AUDIO_E_RESOURCE;
    uint32_t missing=s->observed?groups-1u:s->missing+groups;
    if(!s->lost && missing>=32u && s->losses==UINT32_MAX)return AUDIO_E_RESOURCE;
    s->closed+=groups;s->missing=missing;s->event=event;s->observed=0;s->last_us=now;
    if(!s->lost && missing>=32u) { s->lost=1;s->lost_us=now;++s->losses; }
    return AUDIO_OK;
}
audio_result audio_sync_watch_observe(audio_sync_watch *s,uint16_t event,uint64_t now)
{
    if(!s)return AUDIO_E_ARGUMENT;
    if(!s->active || event!=s->event)return AUDIO_E_STALE;
    audio_result r=time_check(s,now);if(r!=AUDIO_OK)return r;
    if(s->lost && s->recovered==UINT32_MAX)return AUDIO_E_RESOURCE;
    if(s->lost) { ++s->recovered;s->lost=0; }
    s->observed=1;s->missing=0;s->last_us=now;return AUDIO_OK;
}
