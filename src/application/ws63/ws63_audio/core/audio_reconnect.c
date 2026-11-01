#include "audio_reconnect.h"
void audio_reconnect_failure(audio_reconnect *r,uint64_t now_ms)
{
    if(!r || r->phase==AUDIO_RECONNECT_CANCELLED || r->phase==AUDIO_RECONNECT_DRAIN || r->phase==AUDIO_RECONNECT_WAIT)return;
    if(r->phase!=AUDIO_RECONNECT_CONNECTING)r->loss_ms=now_ms;
    r->phase=AUDIO_RECONNECT_DRAIN;r->deadline_ms=0;
}
audio_result audio_reconnect_retired(audio_reconnect *r,uint64_t now_ms)
{
    if(!r)return AUDIO_E_ARGUMENT;
    if(r->phase!=AUDIO_RECONNECT_DRAIN)return AUDIO_E_STATE;
    uint64_t delay=r->attempts==0?250u:r->attempts==1?1000u:4000u;
    if(now_ms>UINT64_MAX-delay)return AUDIO_E_RESOURCE;
    r->deadline_ms=now_ms+delay;r->phase=AUDIO_RECONNECT_WAIT;return AUDIO_OK;
}
audio_result audio_reconnect_begin(audio_reconnect *r,uint64_t now_ms,audio_result resources)
{
    if(!r)return AUDIO_E_ARGUMENT;
    if(r->phase!=AUDIO_RECONNECT_WAIT)return AUDIO_E_STATE;
    if(resources!=AUDIO_OK)return resources;
    if(now_ms<r->deadline_ms)return AUDIO_E_BUSY;
    if(r->attempts==UINT32_MAX)return AUDIO_E_RESOURCE;
    ++r->attempts;r->phase=AUDIO_RECONNECT_CONNECTING;return AUDIO_OK;
}
audio_result audio_reconnect_received(audio_reconnect *r)
{
    if(!r)return AUDIO_E_ARGUMENT;
    if(r->phase!=AUDIO_RECONNECT_CONNECTING)return AUDIO_E_STATE;
    r->attempts=0;r->phase=AUDIO_RECONNECT_ACTIVE;return AUDIO_OK;
}
void audio_reconnect_cancel(audio_reconnect *r)
{ if(r) { r->phase=AUDIO_RECONNECT_CANCELLED;r->deadline_ms=0; } }

audio_result audio_parent_close_poll(audio_parent_close *c,uint32_t serial,
    uint64_t now_ms,audio_parent_close_request request,void *user)
{
    if(!c || !request || !serial)return AUDIO_E_ARGUMENT;
    if(serial<c->serial)return AUDIO_E_STALE;
    if(serial!=c->serial) {
        *c=(audio_parent_close){.serial=serial,.first_ms=now_ms};
    }
    if(now_ms<c->first_ms)return AUDIO_E_STALE;
    /* Engineering watchdog, not a native protocol timer. Expiry retains all
     * ownership; a later real disconnect can still finish normal retirement. */
    if(now_ms-c->first_ms>=2000u)return AUDIO_E_TIMEOUT;
    if(c->accepted)return AUDIO_E_BUSY;
    if(c->attempts>=3)return AUDIO_E_RESOURCE;
    if(now_ms<c->next_ms)return AUDIO_E_BUSY;
    if(now_ms>UINT64_MAX-250u)return AUDIO_E_RESOURCE;
    ++c->attempts;c->next_ms=now_ms+250u;
    c->last_native=request(user);
    c->accepted=c->last_native==0;
    return AUDIO_E_BUSY;
}
