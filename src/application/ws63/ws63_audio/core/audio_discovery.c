#include "audio_discovery.h"
#include <string.h>
static void count(audio_discovery *d,uint32_t *n)
{ if(*n==UINT32_MAX)d->saturated=1;else ++*n; }
static audio_result clock_at(audio_discovery *d,uint64_t now)
{
    if(!d || !d->generation)return AUDIO_E_STATE;
    if(!now || now<d->last_us || now>UINT64_MAX-AUDIO_DISCOVERY_RESPONSE_US) {
        if(!d->fault)d->fault=AUDIO_E_STALE;
        d->cancelled=1;return AUDIO_E_STALE;
    }
    d->last_us=now;return AUDIO_OK;
}
static void schedule(audio_discovery *d,audio_discovery_action a,uint64_t now)
{
    d->phase=a==AUDIO_DISCOVERY_STOP?AUDIO_DISCOVERY_STOPPING:AUDIO_DISCOVERY_REMOVING;
    d->pending=(uint8_t)a;d->taken=d->accepted=0;d->deadline_us=now+AUDIO_DISCOVERY_RESPONSE_US;
    if(a==AUDIO_DISCOVERY_STOP)d->stop_us=now;
}
static void quiet(audio_discovery *d,uint64_t now)
{ d->phase=AUDIO_DISCOVERY_QUIET;d->pending=d->taken=d->accepted=0;d->done_us=now; }
static void radio_stopped(audio_discovery *d,uint64_t now)
{
    d->stopped_us=now;
    if(d->mode==AUDIO_DISCOVERY_ANNOUNCE)schedule(d,AUDIO_DISCOVERY_REMOVE,now);
    else quiet(d,now);
}
audio_result audio_discovery_begin(audio_discovery *d,uint32_t g,audio_discovery_mode mode,
    uint8_t handle,uint64_t now,uint32_t run,const audio_device_stream_types *local)
{
    if(!d || !g || (mode!=AUDIO_DISCOVERY_SEEK && mode!=AUDIO_DISCOVERY_ANNOUNCE) ||
       !handle || !now || !run || run>60000000u || now>UINT64_MAX-run-AUDIO_DISCOVERY_RESPONSE_US ||
       !local || !local->supported || (local->supported&~0xfffu) ||
       ((local->transmit|local->receive)&~local->supported))return AUDIO_E_ARGUMENT;
    if(d->generation)return AUDIO_E_STATE; /* no ambiguous SDK-token reuse */
    d->generation=g;d->mode=mode;d->handle=handle;d->local=*local;
    d->phase=AUDIO_DISCOVERY_STARTING;d->pending=AUDIO_DISCOVERY_START;
    d->last_us=d->began_us=now;d->run_us=run;d->deadline_us=now+AUDIO_DISCOVERY_RESPONSE_US;
    return AUDIO_OK;
}
audio_result audio_discovery_take(audio_discovery *d,audio_discovery_action *a)
{
    if(!d || !a || !d->generation)return AUDIO_E_ARGUMENT;
    if(!d->pending || d->taken)return AUDIO_E_BUSY;
    *a=(audio_discovery_action)d->pending;d->pending=0;d->taken=1;
    if(*a==AUDIO_DISCOVERY_START)count(d,&d->starts);
    else if(*a==AUDIO_DISCOVERY_STOP)count(d,&d->stops);
    else count(d,&d->removes);
    return AUDIO_OK;
}
audio_result audio_discovery_accepted(audio_discovery *d,audio_discovery_action a,uint32_t status)
{
    if(!d || !d->taken || d->accepted ||
       (a==AUDIO_DISCOVERY_START?d->phase!=AUDIO_DISCOVERY_STARTING:
        a==AUDIO_DISCOVERY_STOP?d->phase!=AUDIO_DISCOVERY_STOPPING:
        a==AUDIO_DISCOVERY_REMOVE?d->phase!=AUDIO_DISCOVERY_REMOVING:1))return AUDIO_E_STATE;
    d->accepted=1;
    if(!status)return AUDIO_OK;
    if(!d->fault)d->fault=AUDIO_E_DATA;
    if(!d->native_status)d->native_status=status;
    /* A rejected START still owns configured announce state. A rejected stop
     * or remove cannot certify native quiet and is retained for diagnosis. */
    if(a==AUDIO_DISCOVERY_START)radio_stopped(d,d->last_us);
    return AUDIO_E_DATA;
}
audio_result audio_discovery_event(audio_discovery *d,uint32_t g,audio_discovery_action a,
    uint8_t handle,uint32_t status,uint64_t now)
{
    if(!d || !d->generation)return AUDIO_E_STATE;
    if(g!=d->generation){count(d,&d->stale);return AUDIO_E_STALE;}
    if(handle!=d->handle){count(d,&d->foreign);return AUDIO_E_STALE;}
    audio_result r=clock_at(d,now);if(r!=AUDIO_OK)return r;
    if(a==AUDIO_DISCOVERY_TERMINAL && !status && d->mode==AUDIO_DISCOVERY_ANNOUNCE &&
       (d->phase==AUDIO_DISCOVERY_ACTIVE || d->phase==AUDIO_DISCOVERY_STOPPING)) {
        if(d->phase==AUDIO_DISCOVERY_STOPPING && now>=d->deadline_us && !d->fault)d->fault=AUDIO_E_TIMEOUT;
        count(d,&d->terminated);radio_stopped(d,now);return AUDIO_OK;
    }
    audio_discovery_phase expected=a==AUDIO_DISCOVERY_START?AUDIO_DISCOVERY_STARTING:
        a==AUDIO_DISCOVERY_STOP?AUDIO_DISCOVERY_STOPPING:
        a==AUDIO_DISCOVERY_REMOVE?AUDIO_DISCOVERY_REMOVING:AUDIO_DISCOVERY_IDLE;
    if(d->phase!=expected || !d->taken || !d->accepted) {
        count(d,&d->stale);if(!d->fault)d->fault=AUDIO_E_DATA;d->cancelled=1;return AUDIO_E_STALE;
    }
    if(status) {
        if(!d->fault)d->fault=AUDIO_E_DATA;
        if(!d->native_status)d->native_status=status;
        if(a==AUDIO_DISCOVERY_START)radio_stopped(d,now);
        return AUDIO_E_DATA;
    }
    /* Deadline is owner-task processing time. A late copied completion can
     * retire resources, but cannot erase the missed local response budget. */
    if(now>=d->deadline_us && !d->fault) {d->fault=AUDIO_E_TIMEOUT;d->cancelled=1;}
    if(a==AUDIO_DISCOVERY_START) {
        count(d,&d->enabled);d->phase=AUDIO_DISCOVERY_ACTIVE;d->active_us=now;
        d->taken=d->accepted=0;
        if(now>UINT64_MAX-d->run_us) { d->fault=AUDIO_E_STALE;d->cancelled=1;d->deadline_us=now; }
        else d->deadline_us=now+d->run_us;
    } else if(a==AUDIO_DISCOVERY_STOP) {count(d,&d->disabled);radio_stopped(d,now);}
    else {count(d,&d->removed);d->removed_us=now;quiet(d,now);}
    return AUDIO_OK;
}
audio_result audio_discovery_cancel(audio_discovery *d,uint64_t now)
{
    audio_result r=clock_at(d,now);if(r!=AUDIO_OK)return r;
    if(d->phase==AUDIO_DISCOVERY_QUIET)return AUDIO_E_STATE;
    d->cancelled=1;
    /* Even a not-yet-issued START owns the announce configuration. */
    if(d->phase==AUDIO_DISCOVERY_STARTING && !d->taken) {
        d->pending=0;radio_stopped(d,now);
    }
    return AUDIO_OK;
}
audio_result audio_discovery_poll(audio_discovery *d,uint64_t now)
{
    audio_result r=clock_at(d,now);if(r!=AUDIO_OK)return r;
    if(d->phase==AUDIO_DISCOVERY_QUIET)return d->fault;
    if(d->phase==AUDIO_DISCOVERY_ACTIVE && (d->cancelled || now>=d->deadline_us))
        schedule(d,AUDIO_DISCOVERY_STOP,now);
    else if(d->phase!=AUDIO_DISCOVERY_ACTIVE && now>=d->deadline_us) {
        if(!d->fault)d->fault=AUDIO_E_TIMEOUT;
        d->cancelled=1;
    }
    return d->fault?d->fault:AUDIO_E_BUSY;
}
static int expired(uint64_t now,uint64_t then)
{ return !then || now-then>=AUDIO_DISCOVERY_TTL_US; }
static audio_result revision(audio_discovery *d)
{
    if(d->revision==UINT32_MAX) {d->saturated=1;if(!d->fault)d->fault=AUDIO_E_RESOURCE;d->cancelled=1;return AUDIO_E_RESOURCE;}
    ++d->revision;return AUDIO_OK;
}
static audio_result decode_parts(audio_discovery *d,audio_discovery_candidate *c,uint64_t now)
{
    if(c->announce_length && expired(now,c->announce_us)) {c->used=0;return AUDIO_E_STALE;}
    if(c->response_length && expired(now,c->response_us)) {
        if(!c->announce_length){c->used=0;return AUDIO_E_STALE;}
        c->response_length=0;
        audio_result r=revision(d);if(r!=AUDIO_OK)return r;c->revision=d->revision;
        r=audio_device_info_decode(c->payload,c->announce_length,&c->info);
        if(r!=AUDIO_OK){c->used=0;return r;}
    }
    return AUDIO_OK;
}
static audio_result process_report(audio_discovery *d,uint32_t g,const uint8_t address[6],
    uint8_t type,int16_t rssi,uint8_t event,uint8_t status,const uint8_t *p,size_t n,uint64_t captured,uint64_t now)
{
    if(!d || !address || (!p && n) || n>AUDIO_DI_INPUT_MAX)return AUDIO_E_ARGUMENT;
    if(g!=d->generation){count(d,&d->stale);return AUDIO_E_STALE;}
    audio_result r=clock_at(d,now);if(r!=AUDIO_OK)return r;
    if(d->mode!=AUDIO_DISCOVERY_SEEK || d->phase!=AUDIO_DISCOVERY_ACTIVE){count(d,&d->stale);return AUDIO_E_STATE;}
    count(d,&d->reports);
    if(captured<d->began_us || now-captured>=AUDIO_DISCOVERY_TTL_US) {
        count(d,&d->stale);return AUDIO_E_STALE;
    }
    audio_discovery_candidate *c=NULL,*free_slot=NULL;
    for(unsigned i=0;i<AUDIO_DISCOVERY_CAPACITY;i++) {
        audio_discovery_candidate *v=&d->candidates[i];
        if(v->used)(void)decode_parts(d,v,now);
        if(v->used && v->address_type==type && !memcmp(v->address,address,6))c=v;
        if(!v->used && !free_slot)free_slot=v;
    }
    unsigned response=(event&8u)!=0;
    if(c && captured<(response?c->response_us:c->announce_us)) {
        count(d,&d->stale);return AUDIO_E_STALE;
    }
    if(status || (event&~31u)) {
        if(c)c->used=0;
        if(status)count(d,&d->partial);else count(d,&d->invalid);
        return AUDIO_E_DATA;
    }
    if(!n || audio_device_info_decode(p,n,&d->decoded)!=AUDIO_OK) {
        if(c)c->used=0;
        count(d,&d->invalid);return AUDIO_E_DATA;
    }
    if(!c) {
        c=free_slot;if(!c){count(d,&d->capacity);return AUDIO_E_QUEUE_FULL;}
        memset(c,0,sizeof(*c));
    }
    size_t al=c->announce_length,rl=c->response_length;
    int changed=!c->used || (!response && c->announce_event!=event);
    if(response) {
        changed |= rl!=n || (rl==n && memcmp(c->payload+al,p,n)!=0);
        rl=n;if(al+rl<=sizeof(d->work)) {memcpy(d->work,c->payload,al);memcpy(d->work+al,p,rl);}
    } else {
        int same=al==n && !memcmp(c->payload,p,n);
        changed |= !same;
        if(al && !same)rl=0; /* a changed announcement cannot inherit an old reply */
        al=n;if(al+rl<=sizeof(d->work)) {memcpy(d->work,p,al);if(rl)memcpy(d->work+al,c->payload+c->announce_length,rl);}
    }
    if(al+rl>sizeof(d->work)) {c->used=0;count(d,&d->capacity);return AUDIO_E_QUEUE_FULL;}
    r=audio_device_info_decode(d->work,al+rl,&d->decoded);
    if(r!=AUDIO_OK){c->used=0;count(d,&d->invalid);return r;}
    if(changed){r=revision(d);if(r!=AUDIO_OK)return r;c->revision=d->revision;count(d,&d->updates);}
    memcpy(c->payload,d->work,al+rl);c->info=d->decoded;
    c->announce_length=(uint16_t)al;c->response_length=(uint16_t)rl;
    if(response)c->response_us=captured;else {c->announce_us=captured;c->announce_event=event;}
    c->generation=g;c->address_type=type;memcpy(c->address,address,6);c->rssi=rssi;c->used=1;
    return AUDIO_OK;
}
audio_result audio_discovery_report(audio_discovery *d,uint32_t g,const uint8_t address[6],
    uint8_t type,int16_t rssi,uint8_t event,uint8_t status,const uint8_t *p,size_t n,uint64_t now)
{return process_report(d,g,address,type,rssi,event,status,p,n,now,now);}
audio_result audio_discovery_report_captured(audio_discovery *d,uint32_t g,const uint8_t address[6],
    uint8_t type,int16_t rssi,uint8_t event,uint8_t status,const uint8_t *p,size_t n,uint64_t captured,uint64_t now)
{
    if(!captured || captured>now)return AUDIO_E_ARGUMENT;
    return process_report(d,g,address,type,rssi,event,status,p,n,captured,now);
}
audio_result audio_discovery_get(audio_discovery *d,unsigned index,uint64_t now,audio_discovery_candidate *out)
{
    if(!out || index>=AUDIO_DISCOVERY_CAPACITY)return AUDIO_E_ARGUMENT;
    audio_result r=clock_at(d,now);if(r!=AUDIO_OK)return r;
    audio_discovery_candidate *c=&d->candidates[index];
    if(!c->used)return AUDIO_E_STATE;
    r=decode_parts(d,c,now);if(r!=AUDIO_OK)return r;
    *out=*c;return AUDIO_OK;
}
audio_result audio_discovery_select(audio_discovery *d,unsigned index,uint32_t g,uint32_t rev,
    uint64_t now,audio_discovery_candidate *out)
{
    if(!out || index>=AUDIO_DISCOVERY_CAPACITY)return AUDIO_E_ARGUMENT;
    audio_result r=clock_at(d,now);if(r!=AUDIO_OK)return r;
    if(g!=d->generation)return AUDIO_E_STALE;
    if(d->fault)return d->fault;
    if(d->mode!=AUDIO_DISCOVERY_SEEK || (d->phase!=AUDIO_DISCOVERY_ACTIVE && d->phase!=AUDIO_DISCOVERY_QUIET))return AUDIO_E_STATE;
    audio_discovery_candidate *c=&d->candidates[index];
    if(!c->used || decode_parts(d,c,now)!=AUDIO_OK || c->revision!=rev)return AUDIO_E_STALE;
    if(!c->announce_length || !(c->announce_event&1u) ||
       !audio_device_info_candidate(&c->info,&d->local))return AUDIO_E_UNSUPPORTED;
    *out=*c;return AUDIO_OK;
}
