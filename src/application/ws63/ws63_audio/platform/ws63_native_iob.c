#ifdef WS63_AUDIO_PCM_LAYOUT_CAPTURE
#include "ws63_pcm_layout.h"
#endif
/* New local implementation against libbgtp SHA256 017a773c...f6ddc7f.
 * Native ABI evidence: artifacts/ws63-audio/native-abi. No foreign SDK structs.
 * This repairs transport ownership and emits real LLCP terminate requests.
 * It does NOT fabricate SDU sequence/status from diagnostic payload bytes.
 * Standard DLI/ISO adaptation remains above the raw native receive boundary. */
#include "ws63_native_iob.h"
#include "ws63_vendor_turn.h"
#ifdef WS63_AUDIO_VENDOR_CCM_SELECTOR
#include "ws63_ccm_selector.h"
#endif
#include "ws63_native_work.h"
#include "soc_osal.h"
#include <stddef.h>
#include <string.h>
#if defined(WS63_AUDIO_PCM_1440_SESSION) || defined(WS63_AUDIO_PCM_ZERO_TRACE) || defined(WS63_AUDIO_PCM_RX_ADMISSION_TRACE)
#include "tcxo.h"
#endif
#if defined(WS63_AUDIO_PCM_1440_SESSION) || defined(WS63_AUDIO_PCM_RX_CHECKED_COPY)
/* Pinned ROM memcpy_s@0x10aeb4, also called by native em_rd@0x137c5e.
 * Both sizes are 32-bit size_t in this ABI. Unlike em_rd's error logger,
 * propagate a checked-copy failure without publishing a partial record. */
extern int memcpy_s(void *destination,size_t capacity,const void *source,size_t length);
_Static_assert(offsetof(ws63_native_rx,payload)%4u==0,"owned RX payload alignment");
#endif
#ifdef WS63_AUDIO_LLCP
#include "ws63_native_llcp.h"
#include "ws63_native_iob_config.h"
#include "ws63_native_map.h"
#endif

#ifdef WS63_AUDIO_NATIVE_TEST
extern uint8_t ws63_test_em[];
#define EM_BASE ((uintptr_t)ws63_test_em)
#else
#define EM_BASE ((uintptr_t)0x49010000u)
_Static_assert(sizeof(void *)==4, "WS63 native ABI requires 32-bit pointers");
#endif

extern void *evt_task_comm_env_get(uint16_t handle);
extern void *lm_comm_get_desc_env(uint16_t handle);
extern uint8_t em_get_sed_type(uint16_t handle);
extern uint16_t em_get_rx_buff_offset(uint8_t index);
extern uint16_t evt_task_gle_get_rx_length(uint16_t handle, uint8_t index);
extern void em_free_gle_rx_desc(uint8_t index);
extern void *fsm_msg_alloc(uint16_t length);
extern void fsm_msg_buf_free(void *payload);
extern void fsm_send_msg(uint32_t source, uint32_t destination, uint32_t event, void *payload);
extern void fsm_send_basic_msg(uint32_t source, uint32_t destination, uint32_t event);
extern void evt_task_gle_acb_llcp_ack(uint32_t fsm_id, uint16_t opcode);
extern int __real_lm_gle_llcp_terminate_act(void *message);
extern void fsm_trans_state_ext(void *env, uint8_t state, uint16_t line);
extern void lm_gle_iob_del_all_srv_fsm(void *env);
extern void fsm_msg_restore_to_head_ext(void *list, uint8_t task, uint16_t line);
extern void btc_timer_set(uint32_t event, uint32_t destination, uint32_t duration);
extern int __real_hci_gle_rx_icb_data(void *message, uint16_t length);
extern uint32_t g_em_size;
extern uint16_t g_em_gle_rx_desc_offset, g_em_comm_rx_buff_size;
extern uint16_t g_em_comm_sed_offset;
extern uint64_t evt_task_gle_iob_get_base(uint16_t handle,unsigned receive);
extern uint8_t g_em_gle_rx_desc_count, g_em_comm_rx_buff_count, g_max_nb_active_link;

typedef struct {
    void *env,*lm,*parent_env;
    uint32_t generation, logical_id,cookie,stream_epoch;
    long rx_task;
    uint32_t rx_sequence,rx_pause_epoch;
    uint16_t iob, acb;
    uint8_t active, terminating,dead,parent_dead,observed,stop_requested,cascade_queued,terminal;
    uint8_t rx_paused,rx_held,rx_kind,rx_stop;
    ws63_native_iob_observation observation;
    audio_result fault;
} binding;
static binding links[2];
#ifdef WS63_AUDIO_QUERY_MEDIA
/* The linked parser tail-calls the content ISR synchronously. Pair only
 * inside that invocation. Never retain a descriptor or read EM on return. */
typedef struct {
    ws63_rx_boundary counts;
    uint16_t event,raw;
    uint8_t index,active,seen,queried;
} rx_call;
static rx_call calls[sizeof(links)/sizeof(links[0])];

/* 0 unavailable, 1/2 clean zero/nonzero raw length, 3..10 index the
 * existing masked-status / raw-length bins in first-seen order. */
static uint8_t rxpd_classify(ws63_rx_boundary *s,const ws63_rxpd_word *sample)
{
    if(!(sample->status&0x8000u)) { ++s->missing_done;return 0; }
    if(!(sample->status&0x3b3fu))return (sample->word>>5)?2:1;
    for(unsigned i=0;i<s->used;i++) {
        ws63_rxpd_bin *bin=&s->errors[i];
        if(!((bin->first.status^sample->status)&0x3b3fu) && (bin->first.word>>5)==(sample->word>>5)) {
            ++bin->count;
            return (uint8_t)(3u+i);
        }
    }
    if(s->used==WS63_QUERY_RXPD_BINS) { ++s->overflow;return 0; }
    unsigned i=s->used++;
    s->errors[i]=(ws63_rxpd_bin){*sample,s->descriptors,1};
    return (uint8_t)(3u+i);
}

/* The original length query only covers accepted descriptors. Save raw
 * error metadata separately under the existing binding lock. No payload,
 * no extra Controller query and no access to an RXPD after dispatch. */
static void rxpd_observe(const binding *b,uint16_t event,uint8_t index,
                         uint16_t status,uint16_t word)
{
    ws63_rx_boundary *s=&calls[b-links].counts;
    if(s->cookie!=b->cookie || s->descriptors==UINT32_MAX) { s->ambiguous=1;return; }
    uint32_t pos=s->descriptors++;
    ws63_rxpd_word sample={event,status,word,index};
    if(pos<WS63_QUERY_RXPD_HEAD)s->head[pos]=sample;
    uint8_t code=rxpd_classify(s,&sample);
    ws63_rxpd_track *t=&s->track;
    if(!pos)t->first=event;
    else if(event!=(uint16_t)(t->last+1u))++t->discontinuities;
    t->last=event;
    /* A full prefix never wraps. Keep the histogram and count all later
     * descriptors, including any gap or duplicate after the prefix. */
    if(pos<WS63_QUERY_RXPD_EVENTS)
        t->packed[pos/2u]|=(uint8_t)(code<<((pos&1u)*4u));
}

static rx_call *rx_begin(const binding *b,uint16_t event,uint8_t index,uint16_t raw)
{
    rx_call *call=&calls[b-links];
    ws63_rx_boundary *s=&call->counts;
    if(call->active) { s->ambiguous=1;return NULL; }
    if(s->cookie!=b->cookie) { s->ambiguous=1;return NULL; }
    if(s->valid==UINT32_MAX) { s->ambiguous=1;return NULL; }
    ++s->valid;
    if(!raw)++s->zero;
    else if(raw<4)++s->shorter;
    else if(raw==4)++s->four;
    else {
        if(!s->larger) { s->first_length=raw;s->first_event=event; }
        ++s->larger;
    }
    call->event=event;call->index=index;call->seen=0;call->active=1;
    call->raw=raw;call->queried=0;
    return call;
}

/* Only the pinned IOB parser relocation calls here. Its own zero test
 * receives the unmodified return. Never make an extra MIC or length query. */
uint16_t ws63_query_iob_rx_length(uint16_t handle,uint8_t index)
{
    uint16_t value=evt_task_gle_get_rx_length(handle,index);
    unsigned k=osal_irq_lock();
    for(unsigned i=0;i<sizeof(calls)/sizeof(calls[0]);++i) {
        rx_call *call=&calls[i];
        if(!call->active || links[i].iob!=handle)continue;
        ws63_rx_boundary *s=&call->counts;
        if(call->queried || call->index!=index || links[i].cookie!=s->cookie) {
            s->ambiguous=1;
            continue;
        }
        call->queried=1;
        if(!s->queried) {
            s->first_query_event=call->event;s->first_raw=call->raw;s->first_returned=value;
        }
        ++s->queried;
        if(!value)++s->returned_zero;
        else if(!s->first_nonzero) { s->first_nonzero=value;s->first_nonzero_event=call->event; }
        if(value==call->raw)++s->unchanged;
        else if((uint32_t)value+4u==call->raw)++s->minus_four;
        else ++s->other;
    }
    osal_irq_restore(k);
    return value;
}

static void rx_dispatch(void *env,uint16_t event,uint8_t index,int routed)
{
    for(unsigned i=0;i<sizeof(calls)/sizeof(calls[0]);++i) {
        rx_call *call=&calls[i];
        if(!call->active || links[i].env!=env)continue;
        if(call->counts.cookie!=links[i].cookie || call->seen ||
           call->index!=index || call->event!=event) {
            call->counts.ambiguous=1;
            continue;
        }
        call->seen=1;
        if(routed)++call->counts.forwarded;
        else ++call->counts.unowned;
    }
}

audio_result ws63_native_iob_rx_boundary_read(uint16_t handle,uint32_t generation,
                                             ws63_rx_boundary *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out || !generation)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();
    const rx_call *found=NULL;
    audio_result result=AUDIO_E_STALE;
    for(unsigned i=0;i<sizeof(calls)/sizeof(calls[0]);++i) {
        if(links[i].iob!=handle || links[i].generation!=generation)continue;
        if(found || calls[i].active) { result=AUDIO_E_BUSY;break; }
        found=&calls[i];
        if(found->counts.cookie==links[i].cookie && links[i].cookie)result=AUDIO_OK;
    }
    if(result==AUDIO_OK)*out=found->counts;
    osal_irq_restore(k);return result;
}
#endif
static ws63_native_rx queue[AUDIO_RX_SLOTS];
static ws63_native_stats stats;
static ws63_native_rx_custody custody;
static void custody_count(uint32_t *value)
{ if(*value!=UINT32_MAX)++*value;else custody.saturated=1; }
#ifdef WS63_AUDIO_PCM_1440_SESSION
static ws63_native_rx_flow rx_flow;
static struct {
    ws63_native_rx_events stats;
    ws63_native_rx_event rows[WS63_RX_EVENT_SAMPLES];
    uint8_t ready[WS63_RX_EVENT_SAMPLES];
} rx_events;
static void flow_count(uint32_t *value)
{ if(*value!=UINT32_MAX)++*value;else rx_flow.saturated=1; }
static void flow_stamp(uint64_t *first,uint64_t *last,uint64_t now)
{ if(!*first)*first=now;*last=now; }
#endif
static uint16_t head, tail;
static uint8_t initialized, polling;
static uint32_t next_cookie;
static ws63_native_rx_callback callback;
static void *callback_user;
static uint16_t u16(const volatile uint8_t *p) { return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
static uint32_t u32(const uint8_t *p) { return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
static binding *find(uint16_t h)
{
    for (unsigned i=0;i<2;i++) { if (links[i].active && links[i].iob==h) { return &links[i]; } }
    return NULL;
}
static int parent_live(const binding *b)
{
    if(b->acb==UINT16_MAX) return 1;
    if(b->parent_dead || evt_task_comm_env_get(b->acb)!=b->parent_env) return 0;
#ifdef WS63_AUDIO_LLCP
    if(!ws63_native_llcp_parent_alive(b->acb,b->generation)) return 0;
#endif
    return 1;
}
static int child_live(const binding *b)
{
    return !b->dead && evt_task_comm_env_get(b->iob)==b->env &&
        (!b->lm || lm_comm_get_desc_env(b->iob)==b->lm) && em_get_sed_type(b->iob)==9;
}
#ifdef WS63_AUDIO_PCM_1440_SESSION
static unsigned callback_gate(const binding *b,const ws63_native_rx *r)
{
    if(!b)return WS63_RX_GATE_BINDING;
    if(b->fault)return WS63_RX_GATE_FAULT;
    if(b->stop_requested)return WS63_RX_GATE_STOP;
    if(b->rx_paused)return WS63_RX_GATE_PAUSED;
    if(b->generation!=r->generation)return WS63_RX_GATE_GENERATION;
    if(!child_live(b))return WS63_RX_GATE_CHILD;
    if(!parent_live(b))return WS63_RX_GATE_PARENT;
    return WS63_RX_GATE_ADMIT;
}
#endif
audio_result ws63_native_iob_rx_flow_read(ws63_native_rx_flow *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_PCM_1440_SESSION
    unsigned k=osal_irq_lock();audio_result r=initialized?AUDIO_OK:AUDIO_E_STATE;
    if(r==AUDIO_OK)*out=rx_flow;
    osal_irq_restore(k);return r;
#else
    return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result ws63_native_iob_rx_events_read(unsigned index,ws63_native_rx_events *out,
    ws63_native_rx_event *sample)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out)return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_PCM_1440_SESSION
    unsigned k=osal_irq_lock();audio_result r=!initialized?AUDIO_E_STATE:
        sample && index>=rx_events.stats.used?AUDIO_E_ARGUMENT:
        sample && !rx_events.ready[index]?AUDIO_E_BUSY:AUDIO_OK;
    if(r==AUDIO_OK) { *out=rx_events.stats;if(sample)*sample=rx_events.rows[index]; }
    osal_irq_restore(k);return r;
#else
    (void)index;(void)sample;return AUDIO_E_UNSUPPORTED;
#endif
}
#ifdef WS63_AUDIO_PCM_1440_SESSION
extern uint8_t em_get_gle_rx_desc(void);
extern int native_evt_task_gle_iob_evt_cbk(void *,const void *);
extern int native_evt_task_gle_iob_rx_cbk(void *,const void *);
extern int native_evt_task_gle_iob_isr_cbk(uint8_t,void *,const void *);
typedef struct { unsigned index;uint32_t cookie; } event_token;
_Static_assert(sizeof(ws63_native_rx_event_point)==12 && sizeof(ws63_native_rx_event)==64,
    "bounded native RX observation ABI changed");
static void event_count(uint32_t *value)
{ if(*value!=UINT32_MAX)++*value;else rx_events.stats.saturated=1; }
/* Only aligned bounded EM halfwords; no payload access or free-list action. */
static const volatile uint16_t *event_sed(uint16_t id)
{
    uint32_t offset=(uint32_t)g_em_comm_sed_offset+196u*id;
    return id<g_max_nb_active_link && !(offset&1u) && offset<=g_em_size && g_em_size-offset>=196u?
        (const volatile uint16_t *)(EM_BASE+offset):NULL;
}
static void event_point(binding *b,ws63_native_rx_event_point *p)
{
    const uint8_t *env=b->env;p->valid=1;
    if(b->fault)p->valid|=32u;
    if(b->stop_requested)p->valid|=64u;
    if(parent_live(b))p->valid|=128u;
    p->processed=env[46];p->env_event=u16(env+148);
    const volatile uint16_t *s=event_sed(b->iob);
    if(s) { p->total=(uint8_t)(s[42]>>8);p->valid|=2u; }
    s=event_sed(u16(env+56));
    if(s) { p->secondary=(uint8_t)(s[2]>>12);p->valid|=4u; }
    p->cursor=em_get_gle_rx_desc();
    uint32_t offset=(uint32_t)g_em_gle_rx_desc_offset+72u*p->cursor;
    if(p->cursor>=g_em_gle_rx_desc_count || (offset&1u) || offset>g_em_size || g_em_size-offset<72u)return;
    const volatile uint16_t *pd=(const volatile uint16_t *)(EM_BASE+offset);
    p->pd_status=pd[1];p->pd_length=(uint16_t)(pd[13]>>5);
    p->buffer=(uint8_t)pd[17];p->valid|=8u;
    if(p->pd_status==pd[1])p->valid|=16u;
}
static event_token event_begin(unsigned kind,void *task,const void *info)
{
    event_token token={WS63_RX_EVENT_SAMPLES,0};unsigned k=osal_irq_lock();
    binding *b=task?find(u16(task)):NULL;
    if(b && child_live(b)) {
        event_count(&rx_events.stats.calls[kind]);uint32_t count=rx_events.stats.calls[kind];
        if(count<=20u || count%32u==0) {
            if(rx_events.stats.used<WS63_RX_EVENT_SAMPLES) {
                token.index=rx_events.stats.used++;token.cookie=b->cookie;
                ws63_native_rx_event *r=&rx_events.rows[token.index];
                r->entered_us=uapi_tcxo_get_us();r->generation=b->generation;r->handle=b->iob;r->ordinal=count;
                r->kind=(uint8_t)kind;r->role=((const uint8_t *)b->env)[42];r->origin_irq=(uint8_t)!!osal_in_interrupt();
                r->info_valid=(uint8_t)(info!=NULL);if(info)r->event=u16((const uint8_t *)info+8);
                event_point(b,&r->before);
            } else event_count(&rx_events.stats.overflow);
        } else event_count(&rx_events.stats.skipped);
    }
    osal_irq_restore(k);return token;
}
static void event_end(event_token token)
{
    if(token.index>=WS63_RX_EVENT_SAMPLES)return;
    unsigned k=osal_irq_lock();ws63_native_rx_event *r=&rx_events.rows[token.index];
    binding *b=find(r->handle);
    if(b && b->cookie==token.cookie && b->generation==r->generation && child_live(b)) {
        r->post_owner=1;event_point(b,&r->after);
    } else event_count(&rx_events.stats.invalid_post);
    r->left_us=uapi_tcxo_get_us();rx_events.ready[token.index]=1;
    osal_irq_restore(k);
}
int evt_task_gle_iob_evt_cbk(void *task,const void *info)
{
    event_token token=event_begin(WS63_RX_EVENT_END,task,info);
#ifdef WS63_AUDIO_LLCP
    ws63_iob_event_token fence=ws63_native_iob_event_enter(task,info,WS63_EVENT_NORMAL);
#endif
    int result=native_evt_task_gle_iob_evt_cbk(task,info);
#ifdef WS63_AUDIO_LLCP
    ws63_native_iob_event_leave(&fence,result);
#endif
    event_end(token);return result;
}
int evt_task_gle_iob_rx_cbk(void *task,const void *info)
{
    event_token token=event_begin(WS63_RX_EVENT_DATA,task,info);
    int result=native_evt_task_gle_iob_rx_cbk(task,info);event_end(token);return result;
}
int evt_task_gle_iob_isr_cbk(uint8_t event,void *task,const void *info)
{
    if(event>=5 && event<=10 && task) {
        unsigned k=osal_irq_lock();binding *b=find(u16(task));
        if(b && child_live(b))event_count(&rx_events.stats.dispatch[event-5u]);
        osal_irq_restore(k);
    }
    return native_evt_task_gle_iob_isr_cbk(event,task,info);
}
#endif
void ws63_native_iob_fail(uint16_t iob,uint32_t generation,audio_result reason)
{
    if(reason==AUDIO_OK) return;
    unsigned k=osal_irq_lock();binding *b=find(iob);
    if(b && b->generation==generation && child_live(b) && !b->fault) {
        b->fault=reason;++stats.runtime_faults;
    }
    osal_irq_restore(k);
}
audio_result ws63_native_iob_terminal(uint16_t iob,uint32_t generation,uint8_t *flags)
{
    if(!flags)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();binding *b=find(iob);
    audio_result r=!b?AUDIO_E_STATE:b->generation!=generation?AUDIO_E_STALE:b->fault;
    if(b && b->generation==generation)*flags=b->terminal;
    osal_irq_restore(k);return r;
}
int ws63_native_iob_tx_live(uint16_t iob,uint32_t generation)
{
    unsigned k=osal_irq_lock();binding *b=find(iob);
    int live=b && b->acb!=UINT16_MAX && b->generation==generation && !b->fault && !b->stop_requested &&
        child_live(b) && parent_live(b);
    osal_irq_restore(k);return live;
}
/* IRQ-excluded component-copy lifetime only. The borrowed tail remains in the
 * ring's used prefix until callback return, so scanning includes that loan. */
static int rx_overlap(const void *a,size_t an,const void *b,size_t bn)
{ uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;return x<=y?y-x<an:x-y<bn; }
static binding *rx_owner(uint16_t handle,uint32_t generation,audio_result *r)
{
    binding *b=find(handle);
    *r=!b?AUDIO_E_STATE:b->generation!=generation?AUDIO_E_STALE:
        b->rx_task!=osal_get_current_tid()?AUDIO_E_CONTEXT:AUDIO_OK;
    return *r==AUDIO_OK?b:NULL;
}
static audio_result rx_quiet(const binding *b)
{
    if(stats.used>AUDIO_RX_SLOTS)return AUDIO_E_DATA;
    for(unsigned n=0;n<stats.used;n++) {
        const ws63_native_rx *p=&queue[(tail+n)%AUDIO_RX_SLOTS];
        if(p->handle==b->iob)return p->generation==b->generation?AUDIO_E_BUSY:AUDIO_E_DATA;
    }
    return AUDIO_OK;
}
static int rx_healthy(const binding *b)
{ return !b->fault && !b->stop_requested && !b->terminating && child_live(b) && parent_live(b); }
audio_result ws63_native_iob_rx_fault_read(uint16_t h,uint32_t g,ws63_rx_fault_state *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!g || !out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r;binding *b=rx_owner(h,g,&r);
    if(b) {
        if(rx_overlap(out,sizeof(*out),links,sizeof(links)) || rx_overlap(out,sizeof(*out),queue,sizeof(queue)) ||
           rx_overlap(out,sizeof(*out),&stats,sizeof(stats)) || rx_overlap(out,sizeof(*out),&custody,sizeof(custody)))r=AUDIO_E_ARGUMENT;
        else if(head>=AUDIO_RX_SLOTS || tail>=AUDIO_RX_SLOTS || stats.used>AUDIO_RX_SLOTS ||
                head!=(tail+stats.used)%AUDIO_RX_SLOTS)r=AUDIO_E_DATA;
        if(r==AUDIO_OK) {
            memset(out,0,sizeof(*out));
            out->generation=g;out->epoch=b->stream_epoch;out->cookie=b->cookie;out->task=(uint32_t)b->rx_task;
            out->fault=b->fault;out->handle=h;out->parent=b->acb;out->head=head;out->tail=tail;
            out->active=b->active;out->paused=b->rx_paused;out->held=b->rx_held;out->stop=b->rx_stop;
            out->stopping=b->stop_requested;out->dead=b->dead;out->parent_dead=b->parent_dead;out->polling=polling;
            out->stats=stats;
            /* Same IRQ scope; this reader only fills derived custody gauges. */
            (void)ws63_native_iob_rx_custody_read(&out->custody);
            for(unsigned n=0;n<stats.used;n++)if(n<2 || n+1u==stats.used) {
                uint16_t i=(uint16_t)((tail+n)%AUDIO_RX_SLOTS);const ws63_native_rx *p=&queue[i];
                ws63_rx_fault_point *q=&out->point[out->points++];
                q->native_base=p->native_base;q->generation=p->generation;q->epoch=p->stream_epoch;
                q->slot=i;q->handle=p->handle;q->length=p->length;q->event=p->native_event;
                q->group=p->group_counter;q->status=p->status;q->metadata_valid=p->metadata_valid;
#if defined(WS63_AUDIO_PCM_ZERO_TRACE) || defined(WS63_AUDIO_PCM_RX_ADMISSION_TRACE)
                q->enqueue_before_us=p->enqueue_before_us;q->enqueue_after_us=p->enqueue_after_us;q->dequeued_us=p->dequeued_us;
#endif
            }
        }
    }
    osal_irq_restore(k);return r;
}
static binding *rx_token(const ws63_native_rx_drain *t,audio_result *r)
{
    binding *b=rx_owner(t->handle,t->generation,r);
    if(b && (t->cookie!=b->cookie || !b->rx_held || t->sequence!=b->rx_sequence ||
       t->epoch!=b->rx_pause_epoch || t->kind!=b->rx_kind))*r=AUDIO_E_STALE;
    return *r==AUDIO_OK?b:NULL;
}
static int rx_token_valid(const ws63_native_rx_drain *t)
{ return t && t->generation && t->cookie && t->sequence && t->kind<=WS63_RX_DRAIN_UPDATE; }
audio_result ws63_native_iob_rx_pause(uint16_t h,uint32_t g)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!g)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r;binding *b=rx_owner(h,g,&r);
    if(b) { if(!b->rx_paused)b->rx_pause_epoch=b->stream_epoch;b->rx_paused=b->rx_stop=1; }
    osal_irq_restore(k);return r;
}
audio_result ws63_native_iob_rx_drain_begin(uint16_t h,uint32_t g,unsigned kind,ws63_native_rx_drain *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!g || !out || kind>WS63_RX_DRAIN_UPDATE)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r;binding *b=rx_owner(h,g,&r);
    if(b) {
        if(rx_overlap(out,sizeof(*out),links,sizeof(links)) || rx_overlap(out,sizeof(*out),queue,sizeof(queue)) ||
           rx_overlap(out,sizeof(*out),&stats,sizeof(stats)))r=AUDIO_E_ARGUMENT;
        else if(b->rx_held)r=AUDIO_E_BUSY;
        else if(b->rx_sequence==UINT32_MAX)r=AUDIO_E_RESOURCE;
        else if(kind==WS63_RX_DRAIN_UPDATE && (b->rx_paused || !rx_healthy(b)))r=AUDIO_E_STATE;
        if(r==AUDIO_OK) {
            if(!b->rx_paused)b->rx_pause_epoch=b->stream_epoch;
            b->rx_paused=b->rx_held=1;b->rx_kind=(uint8_t)kind;b->rx_stop=(uint8_t)(kind==WS63_RX_DRAIN_STOP);
            ++b->rx_sequence;
            *out=(ws63_native_rx_drain){.generation=g,.cookie=b->cookie,.sequence=b->rx_sequence,
                .epoch=b->rx_pause_epoch,.handle=h,.kind=(uint8_t)kind};
        }
    }
    osal_irq_restore(k);return r;
}
audio_result ws63_native_iob_rx_drain_quiescent(const ws63_native_rx_drain *t)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!rx_token_valid(t))return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r;binding *b=rx_token(t,&r);
    if(b)r=b->rx_paused?rx_quiet(b):AUDIO_E_STATE;
    osal_irq_restore(k);return r;
}
audio_result ws63_native_iob_rx_drain_end(const ws63_native_rx_drain *t,int resume)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!rx_token_valid(t) || (resume!=0 && resume!=1))return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r;binding *b=rx_token(t,&r);
    if(b)r=b->rx_paused?rx_quiet(b):AUDIO_E_STATE;
    if(r==AUDIO_OK && resume && (t->kind!=WS63_RX_DRAIN_UPDATE || b->rx_stop || !rx_healthy(b) ||
       b->stream_epoch<=b->rx_pause_epoch))r=AUDIO_E_STATE;
    if(r==AUDIO_OK) { b->rx_held=0;if(resume)b->rx_paused=0; }
    osal_irq_restore(k);return r;
}
audio_result ws63_native_iob_rx_resume(uint16_t h,uint32_t g)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!g)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r;binding *b=rx_owner(h,g,&r);
    if(b) {
        if(b->rx_held)r=AUDIO_E_BUSY;
        else if(!rx_healthy(b))r=AUDIO_E_STATE;
        else if(!b->rx_paused)r=AUDIO_OK;
        else if(b->stream_epoch<=b->rx_pause_epoch)r=AUDIO_E_STALE;
        else r=rx_quiet(b);
        if(r==AUDIO_OK)b->rx_paused=b->rx_stop=0;
    }
    osal_irq_restore(k);return r;
}

audio_result ws63_native_iob_rx_prefix_read(uint16_t h,uint32_t g,uint32_t epoch,
    uint32_t cookie,uint64_t through,ws63_native_rx_prefix *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!g || !epoch || !out || through>=(UINT64_C(1)<<39)-1u)return AUDIO_E_ARGUMENT;
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) || (defined(WS63_AUDIO_NATIVE_TEST) && !defined(WS63_RX_PREFIX_STUB_TEST))
    unsigned k=osal_irq_lock();audio_result r;binding *b=rx_owner(h,g,&r);
    ws63_native_rx_prefix v={.through_wire_counter=through,.generation=g,.epoch=epoch,.handle=h};
    if(b) {
        /* Never let the output overwrite native state or a borrowed payload. */
        if(rx_overlap(out,sizeof(*out),links,sizeof(links)) || rx_overlap(out,sizeof(*out),queue,sizeof(queue)) ||
           rx_overlap(out,sizeof(*out),&stats,sizeof(stats)) ||
           rx_overlap(out,sizeof(*out),b->env,368u) || (b->lm && rx_overlap(out,sizeof(*out),b->lm,100u)) ||
           (b->parent_env && rx_overlap(out,sizeof(*out),b->parent_env,368u)))r=AUDIO_E_ARGUMENT;
        else if((cookie && cookie!=b->cookie) || epoch!=b->stream_epoch)r=AUDIO_E_STALE;
        else if(b->rx_paused || b->rx_held || !rx_healthy(b))r=AUDIO_E_STATE;
        else if(b->acb==UINT16_MAX)r=AUDIO_E_UNSUPPORTED;
        else if(head>=AUDIO_RX_SLOTS || tail>=AUDIO_RX_SLOTS || stats.used>AUDIO_RX_SLOTS ||
                head!=(tail+stats.used)%AUDIO_RX_SLOTS)r=AUDIO_E_DATA;
        if(r==AUDIO_OK) {
            v.cookie=b->cookie;
            for(unsigned n=0;n<stats.used;n++) {
                const ws63_native_rx *p=&queue[(tail+n)%AUDIO_RX_SLOTS];
                if(p->handle!=h) { ++v.foreign_copies;continue; }
                if(p->generation!=g || p->stream_epoch!=epoch) { r=AUDIO_E_STALE;break; }
                if(p->metadata_valid!=1 || p->native_base>=(UINT64_C(1)<<39)) { r=AUDIO_E_DATA;break; }
                if(p->native_base<=through)++v.old_copies;else ++v.later_copies;
            }
        }
        if(r==AUDIO_OK)*out=v;
    }
    osal_irq_restore(k);return r;
#else
    (void)h;(void)cookie;return AUDIO_E_UNSUPPORTED;
#endif
}

audio_result ws63_native_iob_rx_epoch(uint16_t iob,uint32_t generation,uint32_t epoch)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();binding *b=find(iob);
    audio_result r=!b?AUDIO_E_STATE:b->generation!=generation?AUDIO_E_STALE:
        !epoch?AUDIO_E_ARGUMENT:epoch<=b->stream_epoch?AUDIO_E_STALE:
        polling?AUDIO_E_BUSY:!child_live(b) || !parent_live(b) || b->stop_requested?AUDIO_E_STATE:b->fault;
    if(r==AUDIO_OK)b->stream_epoch=epoch;
    osal_irq_restore(k);return r;
}
void ws63_native_iob_retire(uint16_t iob)
{
    unsigned k=osal_irq_lock();binding *b=find(iob);
    if(b && !b->dead) { b->dead=1;++stats.retired; }
    osal_irq_restore(k);
}
void ws63_native_iob_retire_all(void)
{
    unsigned k=osal_irq_lock();
    for(unsigned i=0;i<2;i++) if(links[i].active && !links[i].dead) { links[i].dead=1;++stats.retired; }
    osal_irq_restore(k);
}
void ws63_native_iob_parent_retire(uint16_t acb,int complete)
{
    unsigned k=osal_irq_lock();
    for(unsigned i=0;i<2;i++) {
        binding *b=&links[i];
        if(!b->active || b->acb!=acb) continue;
        if(!complete) b->parent_dead=1;
        else if(b->parent_dead && evt_task_comm_env_get(acb)!=b->parent_env) {
            b->terminating=0;
        }
    }
    osal_irq_restore(k);
}
audio_result ws63_native_iob_init(ws63_native_rx_callback cb, void *user)
{
    if (!cb) { return AUDIO_E_ARGUMENT; }
    if (osal_in_interrupt()) { return AUDIO_E_CONTEXT; }
    unsigned int k=osal_irq_lock();
    if (initialized) { osal_irq_restore(k); return AUDIO_E_STATE; }
    callback=cb; callback_user=user; initialized=1; osal_irq_restore(k); return AUDIO_OK;
}
audio_result ws63_native_iob_bind(uint16_t iob,uint16_t acb,uint32_t id,uint32_t gen)
{
    if (osal_in_interrupt()) { return AUDIO_E_CONTEXT; }
    if (iob>=g_max_nb_active_link || acb>=g_max_nb_active_link || iob==acb || id>0xffffff || !gen) {
        return AUDIO_E_ARGUMENT;
    }
    unsigned int k=osal_irq_lock();
    uint8_t *env=evt_task_comm_env_get(iob);
    if (!initialized || find(iob) || !env || env[6]!=0x83 || em_get_sed_type(iob)!=9 ||
        !evt_task_comm_env_get(acb) || !lm_comm_get_desc_env(iob)) { osal_irq_restore(k); return AUDIO_E_STATE; }
#ifdef WS63_AUDIO_LLCP
    if(!ws63_native_llcp_parent_alive(acb,gen)) { osal_irq_restore(k);return AUDIO_E_STATE; }
#endif
    if(next_cookie==UINT32_MAX) { osal_irq_restore(k);return AUDIO_E_RESOURCE; }
    for(unsigned i=0;i<2;i++) if(links[i].active && links[i].acb==acb && links[i].logical_id==id) {
        osal_irq_restore(k);return AUDIO_E_BUSY;
    }
    for (unsigned i=0;i<2;i++) {
        if (!links[i].active) {
            links[i]=(binding){.env=env,.lm=lm_comm_get_desc_env(iob),.parent_env=evt_task_comm_env_get(acb),
                .generation=gen,.logical_id=id,.cookie=++next_cookie,.rx_task=osal_get_current_tid(),.iob=iob,.acb=acb,.active=1};
#ifdef WS63_AUDIO_QUERY_MEDIA
            memset(&calls[i],0,sizeof(calls[i]));
            calls[i].counts.cookie=links[i].cookie;
#endif
            custody_count(&custody.binds);
            osal_irq_restore(k); return AUDIO_OK;
        }
    }
    osal_irq_restore(k); return AUDIO_E_RESOURCE;
}
audio_result ws63_native_iob_bind_rx(uint16_t iob,uint32_t gen)
{
    if (osal_in_interrupt()) { return AUDIO_E_CONTEXT; }
    if (iob>=g_max_nb_active_link || !gen) { return AUDIO_E_ARGUMENT; }
    unsigned int k=osal_irq_lock(); uint8_t *env=evt_task_comm_env_get(iob);
    if (!initialized || find(iob) || !env || env[6]!=0x83 || em_get_sed_type(iob)!=9) {
        osal_irq_restore(k); return AUDIO_E_STATE;
    }
    if(next_cookie==UINT32_MAX) { osal_irq_restore(k);return AUDIO_E_RESOURCE; }
    for (unsigned i=0;i<2;i++) {
        if (!links[i].active) {
            links[i]=(binding){.env=env,.lm=lm_comm_get_desc_env(iob),.generation=gen,
                .cookie=++next_cookie,.rx_task=osal_get_current_tid(),.iob=iob,.acb=UINT16_MAX,.active=1};
#ifdef WS63_AUDIO_QUERY_MEDIA
            memset(&calls[i],0,sizeof(calls[i]));
            calls[i].counts.cookie=links[i].cookie;
#endif
            custody_count(&custody.binds);osal_irq_restore(k);return AUDIO_OK;
        }
    }
    osal_irq_restore(k); return AUDIO_E_RESOURCE;
}
audio_result ws63_native_iob_unbind(uint16_t handle)
{
    if (osal_in_interrupt()) { return AUDIO_E_CONTEXT; }
    unsigned int k=osal_irq_lock(); binding *b=find(handle);
    if (!b) { osal_irq_restore(k); return AUDIO_E_STATE; }
#ifdef WS63_AUDIO_LLCP
    extern int ws63_native_tx_attached(uint16_t,uint32_t);
    if(ws63_native_tx_attached(handle,b->generation)) { osal_irq_restore(k);return AUDIO_E_BUSY; }
#endif
    /* End-event acknowledgment and descriptor destruction must precede unbind.
     * Do not detach during a callback. Only copies for this handle can keep
     * it reserved once the shared poll and its native owners have retired. */
    if (evt_task_comm_env_get(handle) || lm_comm_get_desc_env(handle) || polling || b->terminating || b->rx_held) {
        osal_irq_restore(k); return AUDIO_E_BUSY;
    }
    audio_result r=rx_quiet(b);
    if(r==AUDIO_OK) { b->active=0;custody_count(&custody.unbinds); }
    osal_irq_restore(k);return r;
}

audio_result ws63_native_iob_stop(uint16_t iob,uint32_t generation,uint8_t reason,int signal_peer)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(!generation || (signal_peer!=0 && signal_peer!=1)) return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=find(iob);audio_result result=AUDIO_OK;
    if(!b || !child_live(b)) result=AUDIO_E_STATE;
    else if(b->generation!=generation) result=AUDIO_E_STALE;
    else if(b->stop_requested) result=AUDIO_E_BUSY;
    else if(signal_peer && (b->acb==UINT16_MAX || !parent_live(b))) result=AUDIO_E_STATE;
    uint32_t cookie=b?b->cookie:0;osal_irq_restore(k);
    if(result!=AUDIO_OK) return result;
    uint8_t *p=fsm_msg_alloc(1);if(!p) return AUDIO_E_RESOURCE;*p=reason;
    k=osal_irq_lock();b=find(iob);
    if(!b || b->cookie!=cookie || !child_live(b) || b->stop_requested || (signal_peer && !parent_live(b))) {
        osal_irq_restore(k);fsm_msg_buf_free(p);return AUDIO_E_STALE;
    }
    b->stop_requested=1;
    fsm_send_msg(0x200000u|iob,0x200000u|iob,signal_peer?0xb0049u:0xb004au,p);
    osal_irq_restore(k);return AUDIO_OK;
}

audio_result ws63_native_iob_observed(uint16_t iob,uint32_t generation,ws63_native_iob_observation *out)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(!out || !generation) return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();binding *b=find(iob);audio_result r=AUDIO_OK;
    if(!b) r=AUDIO_E_STATE;
    else if(b->generation!=generation) r=AUDIO_E_STALE;
    else if(!child_live(b) || !parent_live(b)) r=AUDIO_E_STATE;
    else if(b->fault) r=b->fault;
    else if(!b->observed) r=AUDIO_E_BUSY;
    else *out=b->observation;
    osal_irq_restore(k);return r;
}

#ifdef WS63_AUDIO_LLCP
extern void native_evt_task_gle_iob_connection_established(void *,uint8_t);
extern audio_result ws63_native_iob_sync_acquired(void *);
extern audio_result ws63_native_iob_schedule_acquire_gate(void *);
#ifdef WS63_AUDIO_VENDOR_RXPD_WINDOW
/* Same checked slot and binding lock as rxpd_observe. Before the edge only
 * the four look-back positions rotate. Freeze after four more descriptors.
 * No length/base query and no retained EM address. */
static __attribute__((noinline)) ws63_rx_edge *rxpd_edge(ws63_rx_boundary *s,const volatile uint8_t *pd,uint16_t event,
    uint8_t index,uint16_t status,uint16_t word,uint32_t coarse,uint16_t fine_raw)
{
    uint32_t n=s->descriptors;
    if(s->ambiguous || !n)return NULL;
    if(!s->edge_first && (word>>5))s->edge_first=n; /* word already zero unless DONE */
    ws63_rx_edge *r=NULL;
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
    /* The normal ring remains unchanged. A late first occurrence gets its
     * own slot, never another read or another dispatch of the same PD. */
    unsigned code=status&0xbb3fu;
    if((word>>5) && (code==0x8008u || code==0x8010u)) {
        unsigned at=(code==0x8008u)?0u:1u;
        if(!s->labels.first[at]) {
            s->labels.first[at]=n;
            r=&s->labels.extra[at];
        }
    }
#endif
    if(n<=WS63_RX_EDGE_HEAD)r=&s->edge[n-1u];
    else if(!s->edge_first)r=&s->edge[WS63_RX_EDGE_HEAD+(n-1u)%WS63_RX_EDGE_SIDE];
    else if(n-s->edge_first<=WS63_RX_EDGE_SIDE)
        r=&s->edge[WS63_RX_EDGE_HEAD+WS63_RX_EDGE_SIDE+(n-s->edge_first)];
    if(!r)return NULL;
    r->n=n;r->event=event;r->index=index;r->status=status;r->word=word;
    r->control=(status&0x8000u)?u16(pd+4):0;
    r->coarse=coarse;r->fine_raw=fine_raw;
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
    r->before=(ws63_rx_guard){0};r->after=(ws63_rx_guard){0};
    r->raw12=r->raw14=r->raw24=0;r->label=0;
#endif
    return r;
}
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
/* The wrapper checked the live owner, table extent and DONE. Use only the
 * same index before native code can recycle it. No payload pointer or EM
 * address is retained. Matching observations are not an atomic snapshot. */
static __attribute__((noinline)) void rx_label_sample(ws63_rx_edge *out,const volatile uint8_t *pd)
{
    uint16_t a=u16(pd+12),b=u16(pd+14),c=u16(pd+24);
    if(u16(pd+12)!=a || u16(pd+14)!=b || u16(pd+24)!=c ||
       u16(pd+26)!=out->word || u16(pd+2)!=out->status) {
        out->label=2;return;
    }
    out->raw12=a;out->raw14=b;out->raw24=c;out->label=1;
}
/* Bracket only the retained edge on this one protected T. The two reads
 * need not be atomic. No RXPD or TXPD dereference, even at the first point.
 * Keep the public SED event alongside the selection and guard bits. */
static __attribute__((noinline)) void rx_guard_sample(ws63_rx_guard *out,const binding *b)
{
    uint32_t off=(uint32_t)g_em_comm_sed_offset+196u*b->iob;
    if(b->iob>=g_max_nb_active_link || (off&1u) || off>g_em_size || g_em_size-off<196u)return;
    const volatile uint16_t *s=(const volatile uint16_t *)(EM_BASE+off);
    if((s[0]&31u)!=5u)return;
    const volatile uint8_t *e=b->env;
    out->clock=s[38];out->head=s[11];
    unsigned flags=(s[82]&31u)|128u;
    if(e[264])flags|=32u;
    if(e[265])flags|=64u;
    out->flags=(uint8_t)flags;
}
#endif
#endif
extern audio_result ws63_native_iob_sync_track(void *,uint16_t,uint32_t,uint16_t);
extern void ws63_native_iob_rx_phase_record(void *,uint16_t,uint16_t,uint32_t,uint16_t);
extern void native_evt_task_gle_iob_process_rx_desc_isr(void *,uint8_t,uint16_t);
void evt_task_gle_iob_process_rx_desc_isr(void *env,uint8_t index,uint16_t event_count)
{
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
    ws63_rx_edge *edge=NULL;
    uint32_t guard_cookie=0,guard_n=0,guard_generation=0;
#endif
#ifdef WS63_AUDIO_QUERY_MEDIA
    rx_call *call=NULL;
#endif
    unsigned k=osal_irq_lock();binding *b=env?find(u16((const uint8_t *)env+40)):NULL;
    if(b && b->env==env) {
        uint32_t offset=(uint32_t)g_em_gle_rx_desc_offset+72u*index;
        if(index>=g_em_gle_rx_desc_count || offset>g_em_size || g_em_size-offset<72u) {
            ++stats.quarantined;ws63_native_iob_fail(b->iob,b->generation,AUDIO_E_DATA);
            osal_irq_restore(k);return;
        }
        const volatile uint8_t *pd=(const volatile uint8_t *)(EM_BASE+offset);
        uint16_t status=u16(pd+2);
#ifdef WS63_AUDIO_PCM_1440_SESSION
        flow_stamp(&rx_flow.first_descriptor_us,&rx_flow.last_descriptor_us,uapi_tcxo_get_us());
        flow_count(&rx_flow.descriptors);rx_flow.last_descriptor_event=event_count;
#endif
#ifdef WS63_AUDIO_VENDOR_RXPD_WINDOW
        uint16_t fine_raw=(uint16_t)(u16(pd+16)&0x3ffu);
        uint32_t coarse=u16(pd+18)|((uint32_t)(u16(pd+20)&0x3fffu)<<16);
        ws63_native_iob_rx_phase_record(env,event_count,status,coarse,fine_raw);
#else
        ws63_native_iob_rx_phase_record(env,event_count,status,
            u16(pd+18)|((uint32_t)(u16(pd+20)&0x3fffu)<<16),(uint16_t)(u16(pd+16)&0x3ffu));
#endif
#ifdef WS63_AUDIO_QUERY_MEDIA
        uint16_t word=(status&0x8000u)?u16(pd+26):0;
        rxpd_observe(b,event_count,index,status,word);
#ifdef WS63_AUDIO_VENDOR_TURN
        ws63_turn_rx_locked(env,b->generation,event_count,status,word);
#endif
#ifdef WS63_AUDIO_VENDOR_RXPD_WINDOW
        ws63_rx_edge *selected=rxpd_edge(&calls[b-links].counts,pd,event_count,index,status,word,coarse,fine_raw);
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
        edge=selected;
#else
        (void)selected;
#endif
#endif
#endif
        ++stats.rx_descriptors;stats.last_rx_status=status;
        if(!(status&0x8000u))++stats.rx_missing_done;
        if(status&0x3b3fu)++stats.rx_masked;
        if(!(status&0x8000u) || (status&0x3b3fu)) {
            if(!stats.rx_error_frames)stats.rx_first_error=status;
            stats.rx_error_or|=status;++stats.rx_error_frames;
        }
        const int rx_owner_live=!b->fault && child_live(b) && parent_live(b);
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
        if(edge && rx_owner_live && !b->stop_requested && !b->terminating && (status&0x8000u)) {
            guard_cookie=b->cookie;guard_generation=b->generation;guard_n=edge->n;
            rx_label_sample(edge,pd);
            rx_guard_sample(&edge->before,b);
        }
#endif
#ifdef WS63_AUDIO_VENDOR_CCM_SELECTOR
        /* Reuse the normal admission check once. Include nonempty DONE
         * descriptors with native errors, without reading their buffers. */
        if(word>>5)ws63_ccm_selector_pd_locked(b->generation,b->iob,env,WS63_CCM_RX,
            event_count,index,rx_owner_live?pd:NULL,(uint16_t)(word>>5));
#endif
        if(rx_owner_live && (status&0x8000u) &&
           !(status&0x3b3fu) && !((const uint8_t *)env)[265]) {
            ++stats.valid_frames;
#ifdef WS63_AUDIO_QUERY_MEDIA
            call=rx_begin(b,event_count,index,(uint16_t)(word>>5));
#endif
#if defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_ENABLED)
            if(!b->stop_requested) {
                audio_result tr=ws63_native_iob_sync_track(env,event_count,
                    u16(pd+18)|((uint32_t)(u16(pd+20)&0x3fffu)<<16),(uint16_t)(u16(pd+16)&0x3ffu));
                if(tr!=AUDIO_OK)ws63_native_iob_fail(b->iob,b->generation,tr);
            }
#endif
        }
    }
    osal_irq_restore(k);
    /* Native full parser still owns descriptor release and content dispatch. */
    native_evt_task_gle_iob_process_rx_desc_isr(env,index,event_count);
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
    /* b and edge refer to fixed local slots. The parser owns release and may
     * have removed the member, nested another receipt or recycled either slot.
     * Revalidate both owners under lock before reading any Controller state. */
    if(guard_cookie) {
        k=osal_irq_lock();
        if(b->active && b->cookie==guard_cookie && b->generation==guard_generation &&
           b->env==env && !b->fault && !b->stop_requested && !b->terminating &&
           edge->n==guard_n && edge->event==event_count && edge->index==index &&
           calls[b-links].counts.cookie==guard_cookie && calls[b-links].counts.descriptors==guard_n &&
           !calls[b-links].counts.ambiguous &&
           child_live(b) && parent_live(b))
            rx_guard_sample(&edge->after,b);
        osal_irq_restore(k);
    }
#endif
#ifdef WS63_AUDIO_QUERY_MEDIA
    if(call) {
        k=osal_irq_lock();
        if(!call->seen)++call->counts.no_content;
        call->active=0;
        osal_irq_restore(k);
    }
#endif
}
/* The original descriptor ISR calls this BEFORE its full error mask check.
 * Do not narrow the acquisition window or publish readiness on CRC/MIC errors.
 * Still execute the native transition once for valid owned frames, and retain
 * exact original behavior for links outside this adapter. */
void evt_task_gle_iob_connection_established(void *env,uint8_t index)
{
    unsigned k=osal_irq_lock();binding *b=env?find(u16((const uint8_t *)env+40)):NULL;
    if(!b || b->env!=env) {
        osal_irq_restore(k);native_evt_task_gle_iob_connection_established(env,index);return;
    }
    uint32_t offset=(uint32_t)g_em_gle_rx_desc_offset+72u*index;
    if(b->fault || !child_live(b) || !parent_live(b) || index>=g_em_gle_rx_desc_count ||
       offset>g_em_size || g_em_size-offset<72) { ++stats.invalid_observation;osal_irq_restore(k);return; }
    const volatile uint8_t *pd=(const volatile uint8_t *)(EM_BASE+offset);
    uint16_t status=u16(pd+2),fine=(uint16_t)(u16(pd+16)&0x3ffu);
    if(!(status&0x8000u) || (status&0x3b3fu) || ((const uint8_t *)env)[265] || fine>125) {
        ++stats.invalid_observation;osal_irq_restore(k);return;
    }
    ws63_native_iob_observation observed={b->generation,
        u16(pd+18)|((uint32_t)(u16(pd+20)&0x3fffu)<<16),(uint16_t)(125u-fine),status};
    if(observed.fine==125) {observed.fine=0;observed.coarse=(observed.coarse+1u)&AUDIO_RADIO_MASK;}
    /* No descriptor release/retention here: original RX caller owns it. */
    if(ws63_native_iob_schedule_acquire_gate(env)!=AUDIO_OK) { osal_irq_restore(k);return; }
    native_evt_task_gle_iob_connection_established(env,index);
    audio_result sync=ws63_native_iob_sync_acquired(env);
    if(sync!=AUDIO_OK) { ws63_native_iob_fail(b->iob,b->generation,sync);osal_irq_restore(k);return; }
    if(!b->observed) { b->observed=1;b->observation=observed;++stats.valid_observation; }
    osal_irq_restore(k);
}
#endif

/* IRQ lock held. Copy before release. Invalid descriptor/buffer indexes are
 * quarantined: handing them to the ROM free-list would corrupt its allocator. */
static void release_rx_descriptor(uint8_t index)
{
    em_free_gle_rx_desc(index);++stats.released;custody_count(&custody.freed);
}
static void receive_descriptor(binding *b, uint8_t index, uint16_t requested, int check_length,
                               uint16_t event_count,int event_known)
{
    custody_count(&custody.offered);
    uint32_t offset=g_em_gle_rx_desc_offset+72u*index;
    if (index>=g_em_gle_rx_desc_count || offset>g_em_size || g_em_size-offset<72) {
        stats.invalid++; stats.quarantined++;custody_count(&custody.quarantined);return;
    }
    const volatile uint8_t *pd=(const volatile uint8_t *)(EM_BASE+offset);
    uint16_t status=u16(pd+2);
    if (!(status&0x8000) || pd[34]>=g_em_comm_rx_buff_count) {
        stats.invalid++; stats.quarantined++;custody_count(&custody.quarantined);return;
    }
    /* The FSM may outlive its original native environment. Validate ownership
     * before consulting length/environment, but still release a valid owned PD. */
    if(b->rx_paused) {
        ++stats.rx_paused_descriptors;custody_count(&custody.blocked);release_rx_descriptor(index);return;
    }
    /* A start/counter fault can precede the Host's cascade. The descriptor
     * is still ours to release, but there is no longer an RX consumer. */
    if(b->fault || b->stop_requested || !child_live(b) || !parent_live(b)) {
        ++stats.stale_rx;custody_count(&custody.stale);release_rx_descriptor(index);return;
    }
    uint16_t length=evt_task_gle_get_rx_length(b->iob,index);
#ifdef WS63_RX_WAKE_TRACE
    ws63_native_rx *published=NULL;
#else
    unsigned published=0;
#endif
    uint32_t data_offset=em_get_rx_buff_offset(pd[34]);
    const uint8_t *env=b->env;
    if ((status&0x3b3f) || env[265] || !length || length>WS63_NATIVE_RX_BYTES ||
        length>g_em_comm_rx_buff_size || data_offset>g_em_size || length>g_em_size-data_offset ||
        (check_length && requested!=length)) { stats.invalid++;custody_count(&custody.invalid); }
    else if (stats.used==AUDIO_RX_SLOTS) { stats.overflow++;custody_count(&custody.full); }
    else {
        ws63_native_rx *record=&queue[head];
        record->metadata_valid=0;record->native_base=0;record->native_event=0;
        record->group_counter=0;record->air_control=u16(pd+4);
        uint32_t sed_offset=(uint32_t)g_em_comm_sed_offset+196u*b->iob;
        if(event_known && b->acb!=UINT16_MAX && sed_offset<=g_em_size && g_em_size-sed_offset>=196u) {
            const volatile uint8_t *s=(const volatile uint8_t *)(EM_BASE+sed_offset);
            record->native_base=evt_task_gle_iob_get_base(b->iob,1);
            record->group_counter=u16(s+76);record->native_event=event_count;
            record->metadata_valid=1;
        }
        record->generation=b->generation;record->stream_epoch=b->stream_epoch;
        record->handle=b->iob; record->length=length; record->status=status;
        record->coarse=u16(pd+18)|((uint32_t)(u16(pd+20)&0x3fff)<<16);
        uint16_t fine=(uint16_t)(u16(pd+16)&0x3ff);
        /* Preserve an invalid timestamp marker; do not claim a calibrated time. */
        record->fine=fine<=125 ? (uint16_t)(125-fine) : UINT16_MAX;
        const volatile uint8_t *data=(const volatile uint8_t *)(EM_BASE+data_offset);
#if defined(WS63_AUDIO_PCM_1440_SESSION) || defined(WS63_AUDIO_PCM_RX_CHECKED_COPY)
        /* All EM index/range/length and owner checks above remain mandatory.
         * Native EM reads use this same checked ROM boundary. The copy is
         * synchronous and complete before freeing the descriptor; no borrowed
         * EM pointer or partially copied record reaches the Host task. */
        if(memcpy_s(record->payload,sizeof(record->payload),(const void *)data,length)!=0) {
            ++stats.invalid;custody_count(&custody.invalid);release_rx_descriptor(index);return;
        }
#else
        for (uint16_t i=0;i<length;i++) { record->payload[i]=data[i]; }
#endif
#ifdef WS63_AUDIO_PCM_1440_SESSION
        if(!rx_flow.queued) {
            rx_flow.first_generation=b->generation;rx_flow.first_handle=b->iob;
            rx_flow.first_event=event_count;rx_flow.first_length=length;
        }
        flow_stamp(&rx_flow.first_queue_us,&rx_flow.last_queue_us,uapi_tcxo_get_us());
        flow_count(&rx_flow.queued);
#endif
#ifdef WS63_AUDIO_PCM_LAYOUT_CAPTURE
        ws63_pcm_layout_meta m={.generation=b->generation,.epoch=b->stream_epoch,
            .handle=b->iob,.index=index,.buffer_offset=(uint16_t)data_offset,
            .pd_buffer_offset=pd[34],.raw_length=(uint16_t)(u16(pd+26)>>5),
            .length=length,.status=status,.control=record->air_control,.event=event_count,
            .counter=record->native_base};
        size_t available=g_em_size-data_offset;
        if(available>g_em_comm_rx_buff_size)available=g_em_comm_rx_buff_size;
        ws63_pcm_layout_capture(WS63_LAYOUT_RX,&m,data,available);
#ifdef WS63_AUDIO_PCM_RX_ENVELOPE
        ws63_pcm_rx_identity_capture(&m,record->group_counter,env[42],record->metadata_valid,pd,72u);
        /* Snapshot the SAME checked first PCM copy while its owned RXPD is
         * still valid. No guessed header bytes, pointer chasing or RX skip. */
        if(ws63_pcm_rx_envelope_wanted()) {
            ws63_pcm_rx_envelope_meta envelope_meta={.layout=m,.em_size=g_em_size,
                .pd=offset,.sed=sed_offset,.buffer_size=g_em_comm_rx_buff_size,
                .sed_group=record->group_counter,.role=env[42],.metadata_valid=record->metadata_valid,
                .env264=env[264],.env265=env[265]};
            ws63_pcm_rx_envelope_capture(&envelope_meta,(const volatile uint8_t *)EM_BASE);
        }
#endif
#endif
#if defined(WS63_AUDIO_PCM_RX_ADMISSION_TRACE) || defined(WS63_AUDIO_PCM_ZERO_TRACE)
        record->dequeued_us=0;
        record->enqueue_before_us=uapi_tcxo_get_us();
#endif
        head=(uint16_t)((head+1u)%AUDIO_RX_SLOTS); stats.used++; stats.queued++;custody_count(&custody.copied);
#if defined(WS63_AUDIO_PCM_RX_ADMISSION_TRACE) || defined(WS63_AUDIO_PCM_ZERO_TRACE)
        record->enqueue_after_us=uapi_tcxo_get_us();
#endif
        if (stats.used>stats.high_water) { stats.high_water=stats.used; }
#ifdef WS63_RX_WAKE_TRACE
        published=record;
#else
        published=1;
#endif
    }
    release_rx_descriptor(index);
    /* Storage and descriptor ownership are settled before making the Host
     * runnable. The existing one-waiter event is bounded and coalesces; all
     * enqueue and formal PCM/application work remain on the owning task. */
#ifdef WS63_RX_WAKE_TRACE
    /* Both ingress paths hold the FIFO lock from copy to notification.
     * Bind the actual branch to this slot before another IRQ can publish. */
    if(published) {
        ws63_rx_wake_trace *receipt=&published->wake;
        uint32_t before=ws63_native_work_rx_notice_locked(receipt);
#ifdef WS63_RX_NOTIFY_STAGE
        published->notify_stage=ws63_native_work_rx_stage_locked(receipt,published->enqueue_after_us,
            &published->notify_age_us);
#endif
        ws63_native_work_notify_receive();
        receipt->route=ws63_native_work_rx_route_locked(before);
    }
#else
    if(published)ws63_native_work_notify_receive();
#endif
}

void evt_task_gle_iob_process_rx_content_isr(void *env,uint8_t index,uint16_t event_count)
{
    unsigned int k=osal_irq_lock();
    binding *b=env ? find(u16((const uint8_t *)env+40)) : NULL;
    int routed=b && b->env==env && child_live(b) && parent_live(b);
#ifdef WS63_AUDIO_QUERY_MEDIA
    rx_dispatch(env,event_count,index,routed);
#endif
    if (routed) { receive_descriptor(b,index,0,0,event_count,1); }
    else {
        /* Preserve original disposal for unowned IOB links. Other protocols do
         * not acquire a second consumer. This function is only called for the
         * descriptor validated by the native caller. */
        em_free_gle_rx_desc(index);
    }
    osal_irq_restore(k);
}

int __wrap_hci_gle_rx_icb_data(void *message,uint16_t transport_length)
{
    if (!message) { return -1; }
    const uint8_t *m=message; unsigned int k=osal_irq_lock(); binding *b=find(u16(m+12));
    if (!b) { osal_irq_restore(k); return __real_hci_gle_rx_icb_data(message,transport_length); }
    /* Alternative native FSM path: caller returns2, transferring FSM ownership.
     * Header20..25 is handle/length/RXPD; not contiguous PCM. Only IOB binds are
     * intercepted. IMB has a different two-byte air prefix and is untouched. */
    uint16_t length=u16(m+22);
    if (transport_length!=(uint32_t)length+4) { length=UINT16_MAX; }
    /* This alternative FSM envelope has no verified event counter. */
    receive_descriptor(b,m[24],length,1,0,0);
    osal_irq_restore(k); fsm_msg_buf_free((uint8_t *)message+20); return 0;
}

#ifdef WS63_AUDIO_LLCP
static int cascade_pending(const binding *b)
{
    return b->active && (b->parent_dead || b->fault) && !b->cascade_queued;
}

/* Parent destruction is observed in native context. Enqueue local cleanup
 * only from this task worker, with an allocation-time identity recheck.
 * A prior peer-stop request may be in WAIT_ACK: the formal FSM extension
 * accepts local stop there, cancels its timer and never fabricates an ACK. */
static void cascade_parent_loss(void)
{
    for(unsigned n=0;n<2;n++) {
        unsigned k=osal_irq_lock();binding *b=&links[n];
        if(!cascade_pending(b) || !child_live(b)) {
            osal_irq_restore(k);continue;
        }
        uint32_t cookie=b->cookie;uint16_t handle=b->iob;osal_irq_restore(k);
        uint8_t *p=fsm_msg_alloc(1);
        if(!p) { k=osal_irq_lock();++stats.cascade_alloc_failed;osal_irq_restore(k);continue; }
        *p=0x16;
        k=osal_irq_lock();b=find(handle);
        if(!b || b->cookie!=cookie || !cascade_pending(b) || !child_live(b)) {
            osal_irq_restore(k);fsm_msg_buf_free(p);continue;
        }
        b->stop_requested=1;b->cascade_queued=1;
        fsm_send_msg(0x200000u|handle,0x200000u|handle,0xb004a,p);
        if(b->parent_dead) ++stats.cascade_queued;else ++stats.fault_stops;
        osal_irq_restore(k);
    }
}
#endif

audio_result ws63_native_iob_poll_budget(unsigned maximum)
{
    if (osal_in_interrupt()) { return AUDIO_E_CONTEXT; }
    if(maximum>AUDIO_RX_SLOTS)return AUDIO_E_ARGUMENT;
    unsigned int k=osal_irq_lock();
    if (!initialized || polling) {
#ifdef WS63_AUDIO_PCM_1440_SESSION
        if(initialized && polling)flow_count(&rx_flow.busy);
#endif
        osal_irq_restore(k); return AUDIO_E_STATE;
    }
#ifdef WS63_AUDIO_PCM_1440_SESSION
    flow_count(&rx_flow.polls);
    flow_stamp(&rx_flow.first_poll_us,&rx_flow.last_poll_us,uapi_tcxo_get_us());
#endif
#if defined(WS63_AUDIO_PCM_RX_WAKE_DRAIN) && defined(WS63_AUDIO_LLCP)
    /* Single-record ingress probes also run before TX. If both bindings are
     * clear of pending cleanup and the shared FIFO has no borrowed record,
     * acknowledge only the RX reason in this same interrupt-lock interval.
     * Any later publication owns its own wake. Pending cleanup keeps the
     * full identity check and retry path even with an empty FIFO. */
    if(maximum==1 && !stats.used && !custody.borrowed &&
       !cascade_pending(&links[0]) && !cascade_pending(&links[1])) {
        (void)ws63_native_work_receive_drained();
        osal_irq_restore(k);
        return AUDIO_OK;
    }
#endif
    polling=1; osal_irq_restore(k);
#ifdef WS63_AUDIO_LLCP
    cascade_parent_loss();
#endif
    for (unsigned n=0;n<maximum;n++) {
        k=osal_irq_lock();
        if (!stats.used) { osal_irq_restore(k); break; }
        ws63_native_rx *r=&queue[tail];binding *b=find(r->handle);
        /* This is callback admission. Retirement may race an already admitted
         * callback; polling pins the copied record until return. Stop must wait
         * for unbind/quiescence, not treat retire() as synchronous completion. */
#ifdef WS63_AUDIO_PCM_1440_SESSION
        unsigned gate=callback_gate(b,r);int deliver=gate==WS63_RX_GATE_ADMIT;
        uint64_t at=uapi_tcxo_get_us();flow_count(&rx_flow.dequeued);
#if defined(WS63_AUDIO_PCM_RX_ADMISSION_TRACE) || defined(WS63_AUDIO_PCM_ZERO_TRACE)
        r->dequeued_us=at;
#endif
        flow_stamp(&rx_flow.first_dequeue_us,&rx_flow.last_dequeue_us,at);
        rx_flow.last_gate=(uint8_t)gate;
        if(deliver) {
            flow_count(&rx_flow.admitted);flow_stamp(&rx_flow.first_admit_us,&rx_flow.last_admit_us,at);
        } else {
            if(!rx_flow.stale)rx_flow.first_stale_gate=(uint8_t)gate;
            flow_count(&rx_flow.stale);flow_stamp(&rx_flow.first_stale_us,&rx_flow.last_stale_us,at);
        }
#else
        int deliver=b && !b->fault && !b->stop_requested && !b->rx_paused && b->generation==r->generation && child_live(b) && parent_live(b);
#if defined(WS63_AUDIO_PCM_ZERO_TRACE) || defined(WS63_AUDIO_PCM_RX_ADMISSION_TRACE)
        r->dequeued_us=uapi_tcxo_get_us();
#endif
#endif
#ifdef WS63_RX_WAKE_TRACE
        if(deliver)ws63_native_work_rx_take_locked(&r->wake);
#endif
        custody.borrowed=(uint32_t)(deliver!=0);
        osal_irq_restore(k);
        if(deliver) callback(r,callback_user);
        k=osal_irq_lock(); tail=(uint16_t)((tail+1u)%AUDIO_RX_SLOTS); stats.used--;
        custody.borrowed=0;custody_count(&custody.copy_retired);
        if(deliver) ++stats.delivered;
        else {
            custody_count(&custody.copy_cancelled);
            ++stats.stale_rx;
            if(b && b->generation==r->generation && b->rx_paused)++stats.rx_paused_copies;
        }
        osal_irq_restore(k);
    }
    k=osal_irq_lock(); polling=0;
#ifdef WS63_AUDIO_PCM_RX_WAKE_DRAIN
    /* A budget-limited poll is NOT an empty FIFO proof. All bindings share
     * this queue. Keep callback custody through retirement; a new IRQ after
     * this atomic check/ack publishes its own RX reason and ordinary wake. */
    if(!stats.used && !custody.borrowed)(void)ws63_native_work_receive_drained();
#endif
    osal_irq_restore(k); return AUDIO_OK;
}
audio_result ws63_native_iob_poll(void)
{ return ws63_native_iob_poll_budget(AUDIO_RX_SLOTS); }
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
static int rx_head(uint16_t handle,uint32_t parent,uint32_t epoch,uint64_t *counter,uint64_t *queued_us)
{
    if(osal_in_interrupt())return 0;
    unsigned key=osal_irq_lock();
    const ws63_native_rx *r=&queue[tail];
    int matches=initialized && !polling && stats.used &&
        r->handle==handle && r->generation==parent && r->stream_epoch==epoch;
    if(counter && matches)*counter=r->metadata_valid==1 && r->native_base<(UINT64_C(1)<<39) &&
        !(r->air_control&0xf8u)?r->native_base:UINT64_MAX;
#ifdef WS63_RX_NOTIFY_STAGE
    if(queued_us && matches)*queued_us=r->enqueue_after_us;
#else
    (void)queued_us;
#endif
    osal_irq_restore(key);
    return matches;
}
int ws63_native_iob_rx_head_matches(uint16_t handle,uint32_t parent,uint32_t epoch)
{ return rx_head(handle,parent,epoch,NULL,NULL); }
#ifdef WS63_AUDIO_PCM_TX_RESERVE
int ws63_native_iob_rx_head_counter(uint16_t handle,uint32_t parent,uint32_t epoch,uint64_t *counter,uint64_t *queued_us)
{ return rx_head(handle,parent,epoch,counter,queued_us); }
#endif
#endif
void ws63_native_iob_stats(ws63_native_stats *out)
{ if (out) { unsigned int k=osal_irq_lock(); *out=stats; osal_irq_restore(k); } }
audio_result ws63_native_iob_rx_custody_read(ws63_native_rx_custody *out)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!out)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result result=AUDIO_E_STATE;
    if(initialized) {
        *out=custody;out->queued=stats.queued;out->delivered=stats.delivered;out->used=stats.used;
        out->active_bindings=(uint32_t)links[0].active+(uint32_t)links[1].active;result=AUDIO_OK;
    }
    osal_irq_restore(k);return result;
}

void lm_gle_send_llcp_iob_terminate_ind(uint16_t iob,uint8_t reason)
{
    binding snapshot; unsigned int k=osal_irq_lock(); binding *b=find(iob);
    if (!b || b->acb==UINT16_MAX || !child_live(b) || !parent_live(b)) { stats.terminate_failed++; osal_irq_restore(k); return; }
    snapshot=*b; osal_irq_restore(k);
    /* Same native LLCP envelope as lm_gle_send_llcp_terminate_ind:
     * opcode(LE16), internal control byte, logical-link-id(LE24), reason.
     * Standard on-air opcode0x001E and payload4 bytes, T/XS10002 §7.3.2.32.
     * The parent ACB transports signaling, source remains the IOB LM FSM. */
    uint8_t *p=fsm_msg_alloc(7);
    if (!p) { k=osal_irq_lock(); stats.terminate_failed++; osal_irq_restore(k); return; }
    p[0]=0x1e; p[1]=0; p[2]=0;
    p[3]=(uint8_t)snapshot.logical_id; p[4]=(uint8_t)(snapshot.logical_id>>8);
    p[5]=(uint8_t)(snapshot.logical_id>>16); p[6]=reason;
    k=osal_irq_lock(); b=find(iob);
    if (!b || b->cookie!=snapshot.cookie || b->terminating || !child_live(b) || !parent_live(b)) {
        stats.terminate_failed++; osal_irq_restore(k); fsm_msg_buf_free(p); return;
    }
    b->terminating=1;
    fsm_send_msg(0x200000u|iob,0x2d0000u|snapshot.acb,0xb0006,p);
    stats.terminate_queued++; osal_irq_restore(k);
}

void lm_gle_iob_send_terminate_process(void *env,uint16_t iob,uint8_t reason)
{
    if (!env || env!=lm_comm_get_desc_env(iob)) { return; }
    /* Install WAIT_TX_ACK and timer BEFORE enqueue, so a rapid ACK cannot race
     * the transition. Native ACK/timeout handlers still end the scheduler and
     * wait for0xb004b before deleting environment/SED. No direct destruction. */
    fsm_trans_state_ext(env,77,109);
    lm_gle_iob_del_all_srv_fsm(env);
    fsm_msg_restore_to_head_ext((uint8_t *)env+24,42,111);
    btc_timer_set(0xb0044,u32(env),u16((const uint8_t *)env+58));
    lm_gle_send_llcp_iob_terminate_ind(iob,reason);
}

/* The stock ACK table routes opcode0x1e to the ACB LM, regardless of PID.
 * Inspect the actually ACKed TXPD before its native tx-node free. An IOB
 * termination must acknowledge the IOB FSM, not tear down its parent ACB.
 * Other LLCP/data traffic retains the native behavior exactly. */
void evt_task_gle_acb_tx_ack_tx_node(void *env,void *node,const void *txpd,uint32_t fsm_id)
{
    const uint8_t *n=node, *pd=txpd;
    if (!n || !pd) { return; }
    const uint8_t *kind;
#ifdef WS63_AUDIO_NATIVE_TEST
    /* A test fixture uses a native pointer stored at offset12 on a 64-bit host. */
    memcpy(&kind,n+12,sizeof(kind));
#else
    kind=(const uint8_t *)(uintptr_t)u32(n+12);
#endif
    if (!kind || *kind!=1) { return; }
    uint32_t offset=u16(pd+4);
    if (offset>g_em_size || g_em_size-offset<7) { return; }
    const volatile uint8_t *p=(const volatile uint8_t *)(EM_BASE+offset);
#ifdef WS63_AUDIO_LLCP
    size_t ack_available=g_em_size-offset;
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
    uint16_t vendor_length=0;
    if(u16(p)==0xb0)vendor_length=WS63_VENDOR_B0_BYTES;
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
    if(u16(p)==0xb2)vendor_length=WS63_VENDOR_B2_BYTES;
#endif
    if(vendor_length) {
        /* This must be an actual ACB node carrying the full plaintext PDU. */
        if((fsm_id&0xffff0000u)!=0x002d0000u || u16(kind+2)!=vendor_length)
            ack_available=0;
        else if(ack_available>vendor_length)ack_available=vendor_length;
    }
#endif
    if(ws63_native_llcp_ack(env,(uint16_t)fsm_id,p,ack_available)) { return; }
#endif
    uint16_t opcode=u16(p);
#ifdef WS63_AUDIO_LLCP
    if(opcode==WS63_MAP_IND && (fsm_id&0xffff0000u)==0x002d0000u) {
        /* Native TX metadata +2 is the length before fill_txpd adds the MIC. */
        size_t available=u16(kind+2)==WS63_MAP_IND_BYTES?g_em_size-offset:0;
        ws63_native_llcp_map_tx_ack(env,(uint16_t)fsm_id,p,available);
    }
#endif
    if (opcode==0x1e) {
        uint32_t id=p[3]|((uint32_t)p[4]<<8)|((uint32_t)p[5]<<16);
        unsigned int k=osal_irq_lock();
        for (unsigned i=0;i<2;i++) {
            binding *b=&links[i];
            if (b->active && b->acb==(uint16_t)fsm_id && b->logical_id==id) {
                if(b->parent_env!=env) { ++stats.late_terminate_ack;osal_irq_restore(k);return; }
                uint16_t iob=b->iob;int pending=b->terminating;b->terminating=0;
                if(pending) { ++stats.terminate_acked;b->terminal|=2; }
                if(pending && child_live(b) && parent_live(b)) fsm_send_basic_msg(fsm_id,0x200000u|iob,0xb0048);
                else ++stats.late_terminate_ack;
                osal_irq_restore(k);return;
            }
        }
        osal_irq_restore(k);
    }
    evt_task_gle_acb_llcp_ack(fsm_id,opcode);
}

int __wrap_lm_gle_llcp_terminate_act(void *message)
{
    if (!message) { return 0; }
    const uint8_t *m=message;
    /* Invoked after the native LLCP table's length/role/security checks.
     * Its 7-byte envelope begins at FSM payload+20. */
    uint32_t id=m[23]|((uint32_t)m[24]<<8)|((uint32_t)m[25]<<16);
    uint16_t acb=u16(m+12), target=UINT16_MAX;uint32_t cookie=0;
    unsigned int k=osal_irq_lock();
    for (unsigned i=0;i<2;i++) {
        binding *b=&links[i];
        if (b->active && b->acb==acb && b->logical_id==id) {
            /* A retired owned PID must never fall through to ACB termination. */
            if(!child_live(b) || !parent_live(b)) { ++stats.terminate_failed;osal_irq_restore(k);return 0; }
            target=b->iob;cookie=b->cookie;break;
        }
    }
    osal_irq_restore(k);
    if (target==UINT16_MAX) { return __real_lm_gle_llcp_terminate_act(message); }
    uint8_t *p=fsm_msg_alloc(7);
    if (!p) { k=osal_irq_lock(); stats.terminate_failed++; osal_irq_restore(k); return 0; }
    memcpy(p,m+20,7);
    k=osal_irq_lock();binding *b=find(target);
    if(!b || b->cookie!=cookie || b->acb!=acb || b->logical_id!=id ||
       !child_live(b) || !parent_live(b)) {
        ++stats.terminate_failed;osal_irq_restore(k);fsm_msg_buf_free(p);return 0;
    }
    /* 0x6004c is the LOCAL legacy IOB FSM event, never an on-air opcode.
     * Sending opcode0x004c on air would mean a different operation in V2.2. */
    b->terminal|=1;
    fsm_send_msg(u32(m+8),0x200000u|target,0x6004c,p);
    stats.terminate_received++; osal_irq_restore(k);
    return 0; /* native dispatcher releases the original message once */
}
