#include "audio_ssap.h"
#include <string.h>

static uint16_t le16(const uint8_t *p) { return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1]<<8)); }
static void put16(uint8_t *p, uint16_t n) { p[0]=(uint8_t)n; p[1]=(uint8_t)(n>>8); }
static int context(audio_ssap *s) { return s && s->ops.in_task && s->ops.in_task(s->ops.user); }
static int ready(audio_ssap *s) { return s->active && !s->closing && !s->faulted && s->transport_error==AUDIO_OK; }
static void complete(audio_ssap *s,audio_result r,uint8_t error,const uint8_t *p,uint16_t n)
{
    uint16_t handle=s->pending_handle; s->pending=0; s->request_sent=0;
    if(s->pending_opcode==4) s->found(s->found_user,s->generation,s->discovery_type,r,error,NULL,0);
    else s->ops.complete(s->ops.user,s->generation,handle,r,error,p,n);
}
static void fault(audio_ssap *s,audio_result r)
{
    if (s->faulted) return;
    s->faulted=1;
    if (s->pending) complete(s,r,0,NULL,0);
    s->ops.fault(s->ops.user,r);
}
static audio_result enqueue(audio_ssap *s,uint8_t opcode,uint16_t handle,const uint8_t *p,uint16_t n)
{
    if (s->tx_count==AUDIO_SSAP_QUEUE) return AUDIO_E_QUEUE_FULL;
    if (n>AUDIO_SSAP_MESSAGE || (n && !p)) return AUDIO_E_ARGUMENT;
    audio_ssap_tx *t=&s->tx[(s->tx_head+s->tx_count)%AUDIO_SSAP_QUEUE];
    memset(t,0,sizeof(*t)); t->active=1; t->opcode=opcode; t->handle=handle; t->length=n;
    if (n) memcpy(t->data,p,n);
    ++s->tx_count; return AUDIO_OK;
}
static void error_reply(audio_ssap *s,uint8_t opcode,uint16_t handle,uint8_t error)
{
    if ((opcode&0x7fu)!=AUDIO_SSAP_REQ && opcode!=4) return; /* Commands never get a response. */
    if(opcode!=4)s->assembly[AUDIO_SSAP_REQ-AUDIO_SSAP_CMD].active=0;
    if (enqueue(s,1,handle,NULL,0)!=AUDIO_OK) { fault(s,AUDIO_E_RESOURCE); return; }
    s->peer_pending=1; s->peer_deadline_ms=s->now_ms+AUDIO_SSAP_REQUEST_MS;
    audio_ssap_tx *t=&s->tx[(s->tx_head+s->tx_count-1u)%AUDIO_SSAP_QUEUE];
    t->error=error; t->request_opcode=opcode;
}
audio_result audio_ssap_init(audio_ssap *s,const audio_ssap_ops *o)
{
    if (!s || !o || !o->in_task || !o->send || !o->access || !o->method || !o->complete || !o->fault)
        return AUDIO_E_ARGUMENT;
    if (!o->in_task(o->user)) return AUDIO_E_CONTEXT;
    memset(s,0,sizeof(*s)); s->ops=*o; return AUDIO_OK;
}
audio_result audio_ssap_open(audio_ssap *s,uint32_t generation,uint16_t mtu,int fragmentation,uint64_t now)
{
    if (!context(s) || s->polling) return AUDIO_E_CONTEXT;
    if (s->active) return AUDIO_E_STATE;
    if (!generation || generation<=s->generation || mtu<6 || mtu>AUDIO_SSAP_MTU ||
        (fragmentation!=0 && fragmentation!=1) || now>UINT64_MAX-AUDIO_SSAP_REQUEST_MS) return AUDIO_E_ARGUMENT;
    audio_ssap_ops ops=s->ops; memset(s,0,sizeof(*s)); s->ops=ops;
    s->generation=generation; s->mtu=mtu; s->fragment_supported=(uint8_t)fragmentation;
    s->active=1; s->now_ms=now; return AUDIO_OK;
}
audio_result audio_ssap_close(audio_ssap *s)
{
    if (!context(s)) return AUDIO_E_CONTEXT;
    if (s->active) s->closing=1;
    return AUDIO_OK;
}
audio_result audio_ssap_call(audio_ssap *s,uint16_t handle,int command,const uint8_t *p,uint16_t n,uint64_t now)
{
    if (!context(s) || s->polling) return AUDIO_E_CONTEXT;
    if (!ready(s)) return AUDIO_E_STATE;
    if (!handle || (command!=0 && command!=1) || now<s->now_ms ||
        now>UINT64_MAX-AUDIO_SSAP_REQUEST_MS || n>AUDIO_SSAP_MESSAGE || (n && !p)) return AUDIO_E_ARGUMENT;
    if (!command && s->pending) return AUDIO_E_BUSY;
    if ((uint32_t)n+4u>s->mtu && !s->fragment_supported) return AUDIO_E_UNSUPPORTED;
    audio_result r=enqueue(s,command?AUDIO_SSAP_CMD:AUDIO_SSAP_REQ,handle,p,n);
    if (r==AUDIO_OK && !command) {
        s->pending=1; s->pending_opcode=AUDIO_SSAP_REQ; s->pending_handle=handle; s->request_sent=0;
        s->request_deadline_ms=now+AUDIO_SSAP_REQUEST_MS;
    }
    s->now_ms=now; return r;
}
audio_result audio_ssap_receive(audio_ssap *s,uint32_t generation,const uint8_t *p,uint16_t n)
{
    if (!context(s)) return AUDIO_E_CONTEXT;
    if (!ready(s)) return AUDIO_E_STATE;
    if (generation!=s->generation) return AUDIO_E_STALE;
    if (!p || !n || n>s->mtu) return AUDIO_E_ARGUMENT;
    if(!audio_ssap_owns(s,p,n))return AUDIO_E_UNSUPPORTED;
    if (s->rx_count==AUDIO_SSAP_QUEUE) return AUDIO_E_QUEUE_FULL;
    audio_ssap_packet *r=&s->rx[(s->rx_head+s->rx_count)%AUDIO_SSAP_QUEUE];
    memcpy(r->data,p,n); r->length=n; ++s->rx_count; return AUDIO_OK;
}
audio_result audio_ssap_defer(audio_ssap *s,audio_ssap_response_token *token)
{
    if(!context(s) || !s->polling || !s->invoking)return AUDIO_E_CONTEXT;
    if(!ready(s) || s->invoking_command)return AUDIO_E_STATE;
    if(!token)return AUDIO_E_ARGUMENT;
    if(s->deferred_serial)return AUDIO_E_BUSY;
    if(s->response_serial==UINT32_MAX)return AUDIO_E_RESOURCE;
    audio_result r=enqueue(s,AUDIO_SSAP_RSP,s->invoking_handle,NULL,0);
    if(r!=AUDIO_OK)return r;
    s->deferred_slot=(uint8_t)((s->tx_head+s->tx_count-1u)%AUDIO_SSAP_QUEUE);
    s->tx[s->deferred_slot].deferred=1;
    s->deferred_serial=++s->response_serial;
    *token=(audio_ssap_response_token){s->generation,s->deferred_serial};return AUDIO_OK;
}
audio_result audio_ssap_respond(audio_ssap *s,audio_ssap_response_token token,uint8_t error,
    const uint8_t *p,uint16_t n)
{
    if(!context(s) || s->polling)return AUDIO_E_CONTEXT;
    if(!ready(s))return AUDIO_E_STATE;
    if(token.generation!=s->generation || !token.serial || token.serial!=s->deferred_serial)return AUDIO_E_STALE;
    if(n>AUDIO_SSAP_MESSAGE || (n && !p) || (error && n))return AUDIO_E_ARGUMENT;
    if(!error && !s->fragment_supported && (uint32_t)n+2u>s->mtu)return AUDIO_E_UNSUPPORTED;
    audio_ssap_tx *t=&s->tx[s->deferred_slot];
    if(!s->peer_pending || !t->active || !t->deferred)return AUDIO_E_STATE;
    t->opcode=error?1:AUDIO_SSAP_RSP;t->error=error;t->request_opcode=AUDIO_SSAP_REQ;
    t->length=n;if(n)memcpy(t->data,p,n);
    t->deferred=0;s->deferred_serial=0;return AUDIO_OK;
}
int audio_ssap_owns(const audio_ssap *s,const uint8_t *p,uint16_t n)
{
    if(!s || !p || !n)return 0;
    uint8_t op=p[0]&0x7fu;
    return (op>=AUDIO_SSAP_CMD && op<=AUDIO_SSAP_RSP) ||
        (s->event && op==AUDIO_SSAP_NTF && n>=2 && (p[1]&4u)) ||
        (p[0]==1 && n>=3 && ((p[2]&0x7fu)==AUDIO_SSAP_REQ ||
            (p[2]==4 && s->pending && s->pending_opcode==4))) ||
        (s->found && p[0]==4 && n>=2 && ((p[1]&7u)==4 || (p[1]&7u)==5)) ||
        (p[0]==5 && s->pending && s->pending_opcode==4);
}
audio_result audio_ssap_events(audio_ssap *s,const uint16_t *handles,uint8_t count,audio_ssap_event event,void *user)
{
    if(!context(s) || s->polling)return AUDIO_E_CONTEXT;
    if(!ready(s) || s->event)return AUDIO_E_STATE;
    if(!event || count>AUDIO_SSAP_MEMBERS || (count && !handles))return AUDIO_E_ARGUMENT;
    for(unsigned i=0;i<count;i++)if(handles[i]<16 || (i && handles[i-1]>=handles[i]))return AUDIO_E_ARGUMENT;
    if(count)memcpy(s->peer_events,handles,count*sizeof(*handles));
    s->peer_event_count=count;s->event=event;s->event_user=user;return AUDIO_OK;
}
audio_result audio_ssap_notify(audio_ssap *s,uint16_t handle,const uint8_t *p,uint16_t n)
{
    if(!context(s) || s->polling)return AUDIO_E_CONTEXT;
    if(!ready(s))return AUDIO_E_STATE;
    if(n>AUDIO_SSAP_MESSAGE || (n && !p))return AUDIO_E_ARGUMENT;
    int found=0;
    for(unsigned i=0;i<s->member_count;i++)if(s->members[i].handle==handle && s->members[i].category==4)found=1;
    if(!found)return AUDIO_E_ARGUMENT;
    if((uint32_t)n+6u>s->mtu && !s->fragment_supported)return AUDIO_E_UNSUPPORTED;
    return enqueue(s,AUDIO_SSAP_NTF,handle,p,n);
}
audio_result audio_ssap_catalog(audio_ssap *s,const audio_ssap_member *members,uint8_t count,audio_ssap_found found,void *user)
{
    if(!context(s) || s->polling)return AUDIO_E_CONTEXT;
    if(!ready(s) || s->found || s->pending)return AUDIO_E_STATE;
    if(!found || count>AUDIO_SSAP_MEMBERS || (count && !members) || 2u+9u*count>s->mtu)return AUDIO_E_ARGUMENT;
    for(unsigned i=0;i<count;i++)if(members[i].handle<16 || !members[i].uuid ||
        (members[i].category!=3 && members[i].category!=4) || (i && members[i-1].handle>=members[i].handle))return AUDIO_E_ARGUMENT;
    if(count)memcpy(s->members,members,count*sizeof(*members));
    s->member_count=count;s->found=found;s->found_user=user;return AUDIO_OK;
}
audio_result audio_ssap_discover(audio_ssap *s,uint8_t type,uint16_t first,uint16_t last,uint64_t now)
{
    if(!context(s) || s->polling)return AUDIO_E_CONTEXT;
    if(!ready(s) || !s->found)return AUDIO_E_STATE;
    if(s->pending)return AUDIO_E_BUSY;
    if((type!=4 && type!=5) || !first || last<first || s->mtu<11 || now<s->now_ms || now>UINT64_MAX-AUDIO_SSAP_REQUEST_MS)return AUDIO_E_ARGUMENT;
    uint8_t range[4];put16(range,first);put16(range+2,last);
    audio_result r=enqueue(s,4,first,range,4);
    if(r!=AUDIO_OK)return r;
    s->tx[(s->tx_head+s->tx_count-1u)%AUDIO_SSAP_QUEUE].error=type;
    s->pending=1;s->pending_opcode=4;s->pending_handle=first;s->request_sent=0;
    s->discovery_type=type;s->discovery_end=last;s->request_deadline_ms=now+AUDIO_SSAP_REQUEST_MS;s->now_ms=now;
    return AUDIO_OK;
}
static void discovery_packet(audio_ssap *s,const uint8_t *p,uint16_t n)
{
    if(p[0]==4) {
        if(s->peer_pending) { fault(s,AUDIO_E_DATA);return; }
        if(n!=6) { error_reply(s,4,0,1);return; }
        uint16_t first=le16(p+2),last=le16(p+4);
        if(!first || last<first) { error_reply(s,4,first,4);return; }
        unsigned mode=(p[1]>>3)&3u;
        if(mode==3) { error_reply(s,4,first,2);return; }
        uint8_t reply[9*AUDIO_SSAP_MEMBERS];uint16_t length=0;
        for(unsigned i=0;i<s->member_count && mode!=1;i++) {
            const audio_ssap_member *m=&s->members[i];
            if(m->category!=(p[1]&7u)-1u || m->handle<first || m->handle>last)continue;
            put16(reply+length,m->handle);put16(reply+length+2,m->uuid);
            memset(reply+length+4,0,5);length=(uint16_t)(length+9u);
        }
        if(!length) { error_reply(s,4,first,11);return; }
        if(enqueue(s,5,0,reply,length)!=AUDIO_OK) { fault(s,AUDIO_E_RESOURCE);return; }
        s->peer_pending=1;s->peer_deadline_ms=s->now_ms+AUDIO_SSAP_REQUEST_MS;
    } else {
        if(!s->pending || s->pending_opcode!=4 || !s->request_sent)return;
        if(n<11 || p[1]!=3 || (n-2u)%9u || (n-2u)/9u>AUDIO_SSAP_MEMBERS) { fault(s,AUDIO_E_DATA);return; }
        audio_ssap_member members[AUDIO_SSAP_MEMBERS];unsigned count=(n-2u)/9u;
        for(unsigned i=0;i<count;i++) {
            const uint8_t *v=p+2+9*i;
            members[i]=(audio_ssap_member){le16(v),le16(v+2),(uint8_t)(s->discovery_type-1u)};
            if(members[i].handle<s->pending_handle || members[i].handle>s->discovery_end || !members[i].uuid ||
                (i && members[i-1].handle>=members[i].handle) || v[4] || v[5] || v[6] || v[7] || v[8]) { fault(s,AUDIO_E_DATA);return; }
        }
        s->pending=0;s->request_sent=0;
        s->found(s->found_user,s->generation,s->discovery_type,AUDIO_OK,0,members,(uint8_t)count);
    }
}
static void dispatch(audio_ssap *s,uint8_t op,uint16_t handle,const uint8_t *p,uint16_t n)
{
    if (op==AUDIO_SSAP_RSP) {
        if (s->pending && s->pending_opcode==AUDIO_SSAP_REQ && s->request_sent) complete(s,AUDIO_OK,0,p,n);
        return;
    }
    if (op==AUDIO_SSAP_REQ && s->peer_pending) { fault(s,AUDIO_E_DATA); return; }
    /* Do not perform a method's side effects if its result cannot be owned. */
    if (op==AUDIO_SSAP_REQ && s->tx_count==AUDIO_SSAP_QUEUE) { fault(s,AUDIO_E_RESOURCE); return; }
    uint8_t error=handle?s->ops.access(s->ops.user,handle):4;
    if (!ready(s)) return;
    uint16_t length=AUDIO_SSAP_MESSAGE;
    uint32_t serial=s->response_serial;
    if (!error) {
        s->invoking=1;s->invoking_command=op==AUDIO_SSAP_CMD;s->invoking_handle=handle;
        error=s->ops.method(s->ops.user,handle,op==AUDIO_SSAP_CMD,p,n,s->reply,&length);
        s->invoking=0;
    }
    if (!ready(s) || op==AUDIO_SSAP_CMD) return;
    if(s->response_serial!=serial) {
        if(error) { fault(s,AUDIO_E_DATA);return; } /* invalid callback contract */
        s->peer_pending=1;s->peer_deadline_ms=s->now_ms+AUDIO_SSAP_REQUEST_MS;return;
    }
    if (!error && (length>AUDIO_SSAP_MESSAGE || (!s->fragment_supported && (uint32_t)length+2u>s->mtu))) error=5;
    s->peer_pending=1; s->peer_deadline_ms=s->now_ms+AUDIO_SSAP_REQUEST_MS;
    if (error) error_reply(s,op,handle,error);
    else if (enqueue(s,AUDIO_SSAP_RSP,handle,s->reply,length)!=AUDIO_OK) fault(s,AUDIO_E_RESOURCE);
}
static void event_list(audio_ssap *s,const uint8_t *p,uint16_t n)
{
    /* Validate the WHOLE list before any side effects: a malformed tail must
     * not partially change an audio session. No response to a notification. */
    unsigned pos=0;
    if(!n) { fault(s,AUDIO_E_DATA);return; }
    while(pos<n) {
        if(n-pos<4 || !le16(p+pos) || le16(p+pos+2)>n-pos-4u) { fault(s,AUDIO_E_DATA);return; }
        pos+=4u+le16(p+pos+2);
    }
    pos=0;
    while(pos<n && ready(s)) {
        uint16_t handle=le16(p+pos),length=le16(p+pos+2);
        for(unsigned i=0;i<s->peer_event_count;i++)if(s->peer_events[i]==handle) {
            s->event(s->event_user,s->generation,handle,p+pos+4,length);break;
        }
        pos+=4u+length;
    }
}
static void notification(audio_ssap *s,const uint8_t *p,uint16_t n)
{
    audio_ssap_assembly *a=&s->notification;
    if(p[0]!=AUDIO_SSAP_NTF) { fault(s,AUDIO_E_UNSUPPORTED);return; }
    uint8_t fragment=p[1]&3u;
    if(fragment==3) {
        if(a->active) { fault(s,AUDIO_E_DATA);return; }
        event_list(s,p+2,(uint16_t)(n-2u));return;
    }
    if(!s->fragment_supported) { fault(s,AUDIO_E_UNSUPPORTED);return; }
    if(fragment==0) {
        if(a->active) { fault(s,AUDIO_E_DATA);return; }
        a->active=1;a->length=0;a->deadline_ms=s->now_ms+AUDIO_SSAP_FRAGMENT_MS;
    } else if(!a->active) { fault(s,AUDIO_E_DATA);return; }
    unsigned length=n-2u;
    if(!length || (unsigned)a->length+length>sizeof(a->data)) { fault(s,AUDIO_E_DATA);return; }
    memcpy(a->data+a->length,p+2,length);a->length=(uint16_t)(a->length+length);
    if(fragment==2) { a->active=0;event_list(s,a->data,a->length); }
}
static void consume(audio_ssap *s,const uint8_t *p,uint16_t n)
{
    uint8_t op=p[0]&0x7fu;
    if(op==AUDIO_SSAP_NTF) { notification(s,p,n);return; }
    if (p[0]==4 || p[0]==5) { discovery_packet(s,p,n);return; }
    if (p[0]==1) {
        if (n==6 && p[2]==s->pending_opcode && s->pending && s->request_sent &&
            le16(p+3)==s->pending_handle && p[5]) complete(s,AUDIO_E_DATA,p[5],NULL,0);
        return;
    }
    if (op==AUDIO_SSAP_REQ && s->peer_pending) { fault(s,AUDIO_E_DATA); return; }
    if (p[0]&0x80u) { error_reply(s,p[0],0,2); return; }
    if (n<2) { error_reply(s,op,0,1); return; }
    /* Base-format reserved bits are ignored on RX; always zero on TX. */
    uint8_t fragment=p[1]&3u;
    audio_ssap_assembly *a=&s->assembly[op-AUDIO_SSAP_CMD];
    unsigned head=op==AUDIO_SSAP_RSP?2u:4u;
    uint16_t handle=head==4 && n>=4?le16(p+2):0;
    if (fragment==3) {
        if (n<head) { error_reply(s,op,0,1); return; }
        if (a->active) { a->active=0; error_reply(s,op,handle,1); return; }
        dispatch(s,op,handle,p+head,(uint16_t)(n-head)); return;
    }
    /* Only opcode/control repeat. The handle belongs to the reassembled
     * logical payload, NOT to every continuation fragment. */
    uint16_t length=(uint16_t)(n-2u);
    if (!s->fragment_supported) { error_reply(s,op,handle,0x10); return; }
    if (fragment==0) {
        if (a->active) { a->active=0; error_reply(s,op,handle,1); return; }
        a->active=1; a->opcode=op; a->handle=handle; a->length=0;
        a->deadline_ms=s->now_ms+AUDIO_SSAP_FRAGMENT_MS;
    } else if (!a->active) {
        error_reply(s,op,0,1); return;
    }
    unsigned prefix=op==AUDIO_SSAP_RSP?0u:2u;
    if ((uint32_t)a->length+length>AUDIO_SSAP_MESSAGE+prefix) {
        a->active=0; error_reply(s,op,a->handle,5); return;
    }
    if (length) memcpy(a->data+a->length,p+2,length);
    a->length=(uint16_t)(a->length+length);
    if (prefix && a->length>=2) a->handle=le16(a->data);
    if (fragment==2) {
        a->active=0;
        if (a->length<prefix) { error_reply(s,op,0,1); return; }
        dispatch(s,op,a->handle,a->data+prefix,(uint16_t)(a->length-prefix));
    }
}
static void transmit(audio_ssap *s)
{
    if (!s->tx_count) return;
    audio_ssap_tx *t=&s->tx[s->tx_head]; uint8_t packet[AUDIO_SSAP_MTU]; uint16_t n;
    if(t->deferred)return; /* reserved final response, never an empty success */
    uint16_t take=0; int last=1;
    packet[0]=t->opcode;
    if (t->opcode==1) {
        packet[1]=0; packet[2]=t->request_opcode; put16(packet+3,t->handle); packet[5]=t->error; n=6;
    } else if(t->opcode==4 || t->opcode==5) {
        packet[1]=t->opcode==4?t->error:3;
        if(t->length)memcpy(packet+2,t->data,t->length);
        n=(uint16_t)(t->length+2u);
    } else {
        uint16_t prefix=t->opcode==AUDIO_SSAP_NTF?4:(t->opcode==AUDIO_SSAP_RSP?0:2);
        uint16_t total=(uint16_t)(t->length+prefix);
        uint16_t capacity=(uint16_t)(s->mtu-2u), remain=(uint16_t)(total-t->offset);
        take=remain>capacity?capacity:remain; last=take==remain;
        packet[1]=(uint8_t)(total<=capacity?3:(!t->offset?0:(last?2:1)));
        if(t->opcode==AUDIO_SSAP_NTF)packet[1]|=4u;
        for (uint16_t i=0;i<take;++i) {
            uint16_t pos=(uint16_t)(t->offset+i);
            packet[2u+i]=pos>=prefix?t->data[pos-prefix]:
                (pos<2?(uint8_t)(t->handle>>(pos*8u)):(uint8_t)(t->length>>((pos-2u)*8u)));
        }
        n=(uint16_t)(2u+take);
    }
    audio_result r=s->ops.send(s->ops.user,packet,n);
    if (r==AUDIO_E_BUSY || r==AUDIO_E_NO_CREDIT) return;
    if (r!=AUDIO_OK) { fault(s,r); return; }
    if (last) {
        if (t->opcode==AUDIO_SSAP_REQ || t->opcode==4) s->request_sent=1;
        if (t->opcode==AUDIO_SSAP_RSP || t->opcode==1 || t->opcode==5) s->peer_pending=0;
        memset(t,0,sizeof(*t)); s->tx_head=(uint8_t)((s->tx_head+1u)%AUDIO_SSAP_QUEUE); --s->tx_count;
    } else t->offset=(uint16_t)(t->offset+take);
}
audio_result audio_ssap_transport_failed(audio_ssap *s,audio_result error)
{
    if (!context(s)) return AUDIO_E_CONTEXT;
    if (!s->active || s->closing) return AUDIO_E_STATE;
    if (error==AUDIO_OK) return AUDIO_E_ARGUMENT;
    if (s->transport_error==AUDIO_OK) s->transport_error=error;
    return AUDIO_OK;
}
audio_result audio_ssap_poll(audio_ssap *s,uint64_t now)
{
    if (!context(s) || s->polling) return AUDIO_E_CONTEXT;
    if (!s->active) return AUDIO_E_STATE;
    if (now<s->now_ms || now>UINT64_MAX-AUDIO_SSAP_REQUEST_MS) return AUDIO_E_ARGUMENT;
    s->now_ms=now; s->polling=1;
    if (s->closing) {
        s->active=0;
        if (s->pending) complete(s,AUDIO_E_CANCELLED,0,NULL,0);
        memset(s->rx,0,sizeof(s->rx)); memset(s->tx,0,sizeof(s->tx)); memset(s->assembly,0,sizeof(s->assembly));
        memset(&s->notification,0,sizeof(s->notification));
        s->rx_count=0; s->tx_count=0; s->peer_pending=0; s->deferred_serial=0; s->polling=0; return AUDIO_OK;
    }
    if (s->transport_error!=AUDIO_OK) fault(s,s->transport_error);
    if (s->pending && now>=s->request_deadline_ms) fault(s,AUDIO_E_TIMEOUT);
    if (s->peer_pending && now>=s->peer_deadline_ms) fault(s,AUDIO_E_TIMEOUT);
    if (s->notification.active && now>=s->notification.deadline_ms) fault(s,AUDIO_E_TIMEOUT);
    for (unsigned i=0;i<3 && ready(s);++i) {
        audio_ssap_assembly *a=&s->assembly[i];
        if (a->active && now>=a->deadline_ms) {
            a->active=0;
            if (a->opcode==AUDIO_SSAP_RSP && s->pending) fault(s,AUDIO_E_TIMEOUT);
            else error_reply(s,a->opcode,a->handle,0x13);
        }
    }
    unsigned budget=s->rx_count;
    while (budget-- && ready(s)) {
        audio_ssap_packet *p=&s->rx[s->rx_head];
        consume(s,p->data,p->length);
        s->rx_head=(uint8_t)((s->rx_head+1u)%AUDIO_SSAP_QUEUE); --s->rx_count;
    }
    if (ready(s)) transmit(s);
    s->polling=0; return s->faulted?AUDIO_E_STATE:AUDIO_OK;
}
