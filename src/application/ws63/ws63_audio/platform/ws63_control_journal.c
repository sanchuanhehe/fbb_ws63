#include "ws63_control_journal.h"
#include "ws63_audio_backend.h"
#include "ws63_native_deadline.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <string.h>
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
#include "ws63_trace_hex.h"
#endif
extern audio_result audio_service_session_report_ready(uint32_t);
#if defined(WS63_AUDIO_PCM_BODY_PERIODIC) || defined(WS63_AUDIO_PCM_GFSK2M_STOP_JOURNAL)
extern audio_result audio_service_session_reports_ready(uint32_t);
#endif
typedef struct {
    uint64_t captured;
    uint32_t generation;
    ws63_control_kind kind;
    union {
        audio_event event;
        ws63_control_stack stack;
        struct {
            uint32_t epoch;
            uint16_t handle,length,reply_length;
            uint8_t opcode,error,value[6],reply[6],ap1,ap2;
        } wire;
    } data;
} ws63_control_record;
static struct {
    audio_context *context;
    long owner;
    uint64_t begin_us,last_us;
    uint32_t parent,generation,used,dropped,invalid,clock_errors,next;
    uint8_t bound,busy,flushed,saturated,started;
    ws63_control_record records[WS63_CONTROL_JOURNAL_CAPACITY];
} journal;
static audio_result context(void)
{
    if(osal_in_interrupt() || (journal.bound && journal.owner!=osal_get_current_tid()) || journal.busy)
        return AUDIO_E_CONTEXT;
    return journal.bound?AUDIO_OK:AUDIO_E_STATE;
}
static void count(uint32_t *v)
{ if(*v==UINT32_MAX)journal.saturated=1;else ++*v; }
audio_result ws63_control_journal_begin(audio_context *core,uint32_t parent,uint32_t generation)
{
    if(osal_in_interrupt() || journal.busy || (journal.bound && journal.owner!=osal_get_current_tid()))return AUDIO_E_CONTEXT;
    if(!core || !parent || !generation)return AUDIO_E_ARGUMENT;
    if(journal.bound && journal.parent==parent && journal.context==core && !journal.flushed)
        return generation==journal.generation?AUDIO_OK:AUDIO_E_STALE;
    if(journal.bound && (!journal.flushed || parent<=journal.parent))return AUDIO_E_BUSY;
    if(audio_get_state(core)!=AUDIO_DISCONNECTED || audio_backend_generation(core)!=generation)return AUDIO_E_STATE;
    memset(&journal,0,sizeof(journal));journal.context=core;journal.parent=parent;journal.generation=generation;
    journal.owner=osal_get_current_tid();journal.bound=1;
    journal.begin_us=journal.last_us=uapi_tcxo_get_us();
    if(!journal.begin_us)count(&journal.clock_errors);
    return AUDIO_OK;
}
static ws63_control_record *reserve(ws63_control_kind kind,uint32_t generation)
{
    if(journal.flushed || journal.started){count(&journal.invalid);return NULL;}
    if(journal.used==WS63_CONTROL_JOURNAL_CAPACITY){count(&journal.dropped);return NULL;}
    ws63_control_record *r=&journal.records[journal.used++];
    r->kind=kind;r->generation=generation;r->captured=uapi_tcxo_get_us();
    if(!r->captured || r->captured<journal.last_us)count(&journal.clock_errors);
    else journal.last_us=r->captured;
    return r;
}
audio_result ws63_control_journal_event(uint32_t parent,const audio_event *e)
{
    audio_result c=context();if(c!=AUDIO_OK)return c;
    if(parent!=journal.parent){count(&journal.invalid);return AUDIO_E_STALE;}
    if(!e || !e->generation || e->type!=AUDIO_EVENT_COMPLETE || e->operation>AUDIO_RELEASE) {
        count(&journal.invalid);return AUDIO_E_ARGUMENT;
    }
    ws63_control_record *r=reserve(WS63_CONTROL_EVENT,e->generation);if(!r)return AUDIO_E_RESOURCE;
    r->data.event=*e;journal.generation=e->generation;return AUDIO_OK;
}
audio_result ws63_control_journal_stack(const ws63_control_stack *s)
{
    audio_result c=context();if(c!=AUDIO_OK)return c;
    if(!s || s->phase>9 || s->point>1){count(&journal.invalid);return AUDIO_E_ARGUMENT;}
    ws63_control_record *r=reserve(WS63_CONTROL_STACK,journal.generation);if(!r)return AUDIO_E_RESOURCE;
    r->data.stack=*s;return AUDIO_OK;
}
audio_result ws63_control_journal_wire(ws63_control_kind kind,uint32_t parent,uint32_t generation,uint16_t handle,
    uint32_t epoch,uint8_t opcode,uint8_t error,const uint8_t *value,uint16_t length,
    const uint8_t *reply,uint16_t reply_length)
{
    audio_result c=context();if(c!=AUDIO_OK)return c;
    if(parent!=journal.parent){count(&journal.invalid);return AUDIO_E_STALE;}
#ifdef WS63_AUDIO_PCM_GFSK2M_STOP_JOURNAL
    if((kind!=WS63_CONTROL_MEDIA_REQUEST && kind!=WS63_CONTROL_MEDIA_REPLY) ||
       opcode!=4 || generation!=journal.generation || !epoch) {
        count(&journal.invalid);return AUDIO_E_ARGUMENT;
    }
#endif
    if(kind<WS63_CONTROL_LOCAL || kind>WS63_CONTROL_IMMEDIATE ||
       (opcode!=3 && opcode!=4) || length>6 || reply_length>6 ||
       (length && !value) || (reply_length && !reply) ||
       (kind!=WS63_CONTROL_LOCAL && kind!=WS63_CONTROL_IMMEDIATE && reply_length)) {
        count(&journal.invalid);return AUDIO_E_ARGUMENT;
    }
    ws63_control_record *r=reserve(kind,generation);if(!r)return AUDIO_E_RESOURCE;
    r->data.wire.epoch=epoch;r->data.wire.handle=handle;r->data.wire.opcode=opcode;r->data.wire.error=error;
    r->data.wire.length=length;r->data.wire.reply_length=reply_length;
    if(length)memcpy(r->data.wire.value,value,length);
    if(reply_length)memcpy(r->data.wire.reply,reply,reply_length);
    return AUDIO_OK;
}
audio_result ws63_control_journal_immediate(uint32_t parent,uint32_t generation,uint16_t handle,uint8_t opcode,uint8_t error,
    uint8_t ap1,uint8_t ap2,const uint8_t *p,uint16_t n,const uint8_t *reply,uint16_t m)
{
    audio_result r=ws63_control_journal_wire(WS63_CONTROL_IMMEDIATE,parent,generation,handle,0,opcode,error,p,n,reply,m);
    if(r==AUDIO_OK) {
        journal.records[journal.used-1].data.wire.ap1=ap1;journal.records[journal.used-1].data.wire.ap2=ap2;
    }
    return r;
}
#ifndef WS63_AUDIO_IOB_RETIRED_TRACE
static void bytes(const uint8_t *p,uint16_t n)
{ for(uint16_t i=0;i<n;i++)osal_printk("%02x",p[i]); }
#endif
static __attribute__((noinline)) void render(const ws63_control_record *r)
{
    if(r->kind==WS63_CONTROL_EVENT) {
        const audio_event *e=&r->data.event;
        osal_printk("[AUDIOPCM] EVENT type=%u op=%u result=%d state=%u sync=%u generation=%u irq=0\r\n",
            e->type,e->operation,e->result,e->state,e->sync,e->generation);return;
    }
    if(r->kind==WS63_CONTROL_STACK) {
        const ws63_control_stack *s=&r->data.stack;
        osal_printk("[AUDIOPCM] HOST_STACK_PHASE phase=%u point=%u tid=%u size=%u peak=%u current=%u overflow=%u irq=0\r\n",
            s->phase,s->point,s->tid,s->size,s->peak,s->current,s->overflow);return;
    }
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
    char value[13],reply[13];
    if(!ws63_trace_hex(value,sizeof(value),r->data.wire.value,r->data.wire.length) ||
       !ws63_trace_hex(reply,sizeof(reply),r->data.wire.reply,r->data.wire.reply_length)) {
        count(&journal.invalid);return; /* Evidence failure, never repaired text. */
    }
    switch(r->kind) {
    case WS63_CONTROL_LOCAL:
        osal_printk("[AUDIOCTRL] SERVICE_LOCAL opcode=%u error=%u request=%s response=%s irq=0\r\n",
            r->data.wire.opcode,r->data.wire.error,value,reply);break;
    case WS63_CONTROL_REMOTE_CALL:
        osal_printk("[AUDIOCTRL] SERVICE_REMOTE_CALL opcode=%u handle=%u value=%s irq=0\r\n",
            r->data.wire.opcode,r->data.wire.handle,value);break;
    case WS63_CONTROL_REMOTE_REPLY:
        osal_printk("[AUDIOCTRL] SERVICE_REMOTE_REPLY opcode=%u handle=%u value=%s irq=0\r\n",
            r->data.wire.opcode,r->data.wire.handle,value);break;
    case WS63_CONTROL_MEDIA_REQUEST:
        osal_printk("[AUDIOCTRL] SERVICE_MEDIA_REQUEST handle=%u epoch=%u error=%u value=%s irq=0\r\n",
            r->data.wire.handle,r->data.wire.epoch,r->data.wire.error,value);break;
    case WS63_CONTROL_MEDIA_REPLY:
        osal_printk("[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=%u error=%u value=%s irq=0\r\n",
            r->data.wire.epoch,r->data.wire.error,value);break;
    case WS63_CONTROL_IMMEDIATE:
        osal_printk("[AUDIOCTRL] PCM_CONFIG_SERVE handle=%u error=%u ap1=%u ap2=%u request=%s response=%s irq=0\r\n",
            r->data.wire.handle,r->data.wire.error,r->data.wire.ap1,r->data.wire.ap2,value,reply);break;
    default:count(&journal.invalid);break;
    }
#else
    switch(r->kind) {
    case WS63_CONTROL_LOCAL:
        osal_printk("[AUDIOCTRL] SERVICE_LOCAL opcode=%u error=%u request=",r->data.wire.opcode,r->data.wire.error);break;
    case WS63_CONTROL_REMOTE_CALL:
        osal_printk("[AUDIOCTRL] SERVICE_REMOTE_CALL opcode=%u handle=%u value=",r->data.wire.opcode,r->data.wire.handle);break;
    case WS63_CONTROL_REMOTE_REPLY:
        osal_printk("[AUDIOCTRL] SERVICE_REMOTE_REPLY opcode=%u handle=%u value=",r->data.wire.opcode,r->data.wire.handle);break;
    case WS63_CONTROL_MEDIA_REQUEST:
        osal_printk("[AUDIOCTRL] SERVICE_MEDIA_REQUEST handle=%u epoch=%u error=%u value=",r->data.wire.handle,r->data.wire.epoch,r->data.wire.error);break;
    case WS63_CONTROL_MEDIA_REPLY:
        osal_printk("[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=%u error=%u value=",r->data.wire.epoch,r->data.wire.error);break;
    case WS63_CONTROL_IMMEDIATE:
        osal_printk("[AUDIOCTRL] PCM_CONFIG_SERVE handle=%u error=%u ap1=%u ap2=%u request=",
            r->data.wire.handle,r->data.wire.error,r->data.wire.ap1,r->data.wire.ap2);break;
    default:return;
    }
    bytes(r->data.wire.value,r->data.wire.length);
    if(r->kind==WS63_CONTROL_LOCAL || r->kind==WS63_CONTROL_IMMEDIATE) {
        osal_printk(" response=");bytes(r->data.wire.reply,r->data.wire.reply_length);
    }
    osal_printk(" irq=0\r\n");
#endif
}
audio_result ws63_control_journal_flush(uint32_t parent)
{
    audio_result c=context();if(c!=AUDIO_OK)return c;
    if(parent!=journal.parent)return AUDIO_E_STALE;
    if(journal.flushed)return AUDIO_OK;
    if(audio_get_state(journal.context)!=AUDIO_DISCONNECTED)return AUDIO_E_BUSY;
#if defined(WS63_AUDIO_PCM_BODY_PERIODIC) || defined(WS63_AUDIO_PCM_GFSK2M_STOP_JOURNAL)
    c=audio_service_session_reports_ready(parent); /* includes actual parent retirement */
#else
    c=audio_service_session_report_ready(parent);
#endif
    if(c!=AUDIO_OK)return c;
    c=ws63_native_deadline_quiescent();if(c!=AUDIO_OK)return c;
    journal.busy=1;
    if(!journal.started) {
        journal.started=1;
        osal_printk("[AUDIOPCM] CONTROL_JOURNAL version=2 parent=%u generation=%u begin_us=%llu records=%u capacity=%u record_bytes=%u dropped=%u invalid=%u clock_errors=%u saturated=%u batch_records=1 gate=disconnected-media-released-control-local-idle-timer-quiescent scope=deferred-control-occurrence-order irq=0\r\n",
            journal.parent,journal.generation,(unsigned long long)journal.begin_us,journal.used,
            WS63_CONTROL_JOURNAL_CAPACITY,(unsigned)sizeof(ws63_control_record),journal.dropped,journal.invalid,journal.clock_errors,journal.saturated);
    } else if(journal.next<journal.used) {
        uint32_t i=journal.next++;
        const ws63_control_record *r=&journal.records[i];
        int wire=r->kind>=WS63_CONTROL_LOCAL;
        osal_printk("[AUDIOPCM] CONTROL_RECORD version=2 parent=%u seq=%u kind=%u generation=%u captured_us=%llu opcode=%u bytes=%u reply_bytes=%u irq=0\r\n",
            journal.parent,i,r->kind,r->generation,(unsigned long long)r->captured,
            wire?r->data.wire.opcode:0,wire?r->data.wire.length:0,wire?r->data.wire.reply_length:0);
        render(r);
    } else {
        osal_printk("[AUDIOPCM] CONTROL_JOURNAL_END version=2 parent=%u records=%u dropped=%u invalid=%u clock_errors=%u saturated=%u irq=0\r\n",
            journal.parent,journal.used,journal.dropped,journal.invalid,journal.clock_errors,journal.saturated);
        journal.flushed=1;
    }
    journal.busy=0;return journal.flushed?AUDIO_OK:AUDIO_E_BUSY;
}
