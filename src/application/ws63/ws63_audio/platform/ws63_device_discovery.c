#include "ws63_device_discovery.h"
#include "soc_osal.h"
#include "tcxo.h"
#include "ws63_native_work.h"
#include <string.h>
typedef struct {
    uint64_t captured_us;
    uint32_t generation,status,handle;
    uint8_t kind,seek,event,data_status,length,type,address[6],rssi;
    uint8_t payload[AUDIO_DI_INPUT_MAX];
} discovery_message;
static struct {
    audio_discovery owner;
    long task;
    unsigned initialized,busy,reported,fault_reported,late_reported,head,used;
    uint32_t report_drops,control_drops,invalid,irq_callbacks,connections;
    uint64_t first_callback_us,last_callback_us;
    discovery_message messages[8],work;
    audio_discovery_candidate candidate;
#ifdef WS63_AUDIO_DEVICE_CONNECT
    ws63_discovered_peer selected; /* value-only selection scratch, no second candidate pool */
#endif
    uint8_t announce[28],response[AUDIO_DI_NAME_MAX+2];
    sle_addr_t local_addr;
    size_t announce_length,response_length;
    uint32_t last_api,configure_api;
#ifdef WS63_AUDIO_DEVICE_SERVER
    unsigned normal_server,start_published;
#endif
    struct {
        uint32_t report_drops,control_drops,invalid,irq_callbacks,connections;
        uint64_t first_us,last_us;
    } emitted;
} discovery;
static void inc(uint32_t *p) {if(*p!=UINT32_MAX)++*p;}
static void post(unsigned seek,audio_discovery_action kind,uint32_t handle,uint32_t status,
                 const sle_seek_result_info_t *r)
{
    unsigned key=osal_irq_lock();
    if(!discovery.initialized){osal_irq_restore(key);return;}
    if(osal_in_interrupt())inc(&discovery.irq_callbacks);
    if((!kind && (!r || (r->data_length && !r->data))) ||
       discovery.used>=8 || (!kind && discovery.used>=6)) {
        if(kind)inc(&discovery.control_drops);else inc(&discovery.report_drops);
        osal_irq_restore(key);ws63_native_work_notify_control();return;
    }
    discovery_message *m=&discovery.messages[(discovery.head+discovery.used)%8];
    memset(m,0,sizeof(*m));m->captured_us=uapi_tcxo_get_us();
    if(!discovery.first_callback_us)discovery.first_callback_us=m->captured_us;
    discovery.last_callback_us=m->captured_us;
    m->generation=discovery.owner.generation;m->seek=(uint8_t)seek;m->kind=(uint8_t)kind;
    m->handle=handle;m->status=status;
    if(!kind) {
        m->event=r->event_type;m->data_status=r->data_status;m->length=r->data_length;
        m->type=r->addr.type;memcpy(m->address,r->addr.addr,6);m->rssi=r->rssi;
        if(m->length)memcpy(m->payload,r->data,m->length);
    }
    ++discovery.used;osal_irq_restore(key);ws63_native_work_notify_control();
}
static void seek_on(errcode_t s){post(1,AUDIO_DISCOVERY_START,1,s,NULL);}
static void seek_off(errcode_t s){post(1,AUDIO_DISCOVERY_STOP,1,s,NULL);}
static void found(sle_seek_result_info_t *r){post(1,0,1,0,r);}
static void announce_on(uint32_t h,errcode_t s){post(0,AUDIO_DISCOVERY_START,h,s,NULL);}
static void announce_off(uint32_t h,errcode_t s){post(0,AUDIO_DISCOVERY_STOP,h,s,NULL);}
static void announce_removed(uint32_t h,errcode_t s){post(0,AUDIO_DISCOVERY_REMOVE,h,s,NULL);}
static void announce_terminal(uint32_t h){post(0,AUDIO_DISCOVERY_TERMINAL,h,0,NULL);}
void ws63_device_discovery_callbacks(sle_announce_seek_callbacks_t *c)
{
    c->seek_enable_cb=seek_on;c->seek_disable_cb=seek_off;c->seek_result_cb=found;
    c->announce_enable_cb=announce_on;c->announce_disable_cb=announce_off;
    c->announce_remove_cb=announce_removed;c->announce_terminal_cb=announce_terminal;
}
int ws63_device_discovery_started(void){return discovery.initialized!=0;}
audio_result ws63_device_discovery_cancel(void)
{
    if(!discovery.initialized)return AUDIO_E_STATE;
    if(osal_in_interrupt() || discovery.task!=osal_get_current_tid() || discovery.busy)return AUDIO_E_CONTEXT;
    audio_result r=audio_discovery_cancel(&discovery.owner,uapi_tcxo_get_us());
    if(r==AUDIO_OK)ws63_native_work_notify_control();
    return r;
}
void ws63_device_discovery_connection_seen(void)
{unsigned k=osal_irq_lock();inc(&discovery.connections);osal_irq_restore(k);}
#ifdef WS63_AUDIO_DEVICE_CONNECT
static audio_result selection_ready(void)
{
    if(!discovery.initialized)return AUDIO_E_STATE;
    if(osal_in_interrupt() || discovery.task!=osal_get_current_tid() || discovery.busy)return AUDIO_E_CONTEXT;
    if(discovery.owner.fault)return discovery.owner.fault;
    if(discovery.owner.mode!=AUDIO_DISCOVERY_SEEK || discovery.owner.phase!=AUDIO_DISCOVERY_QUIET ||
       !discovery.owner.done_us || discovery.owner.disabled!=1 || discovery.owner.cancelled)return AUDIO_E_STATE;
    unsigned k=osal_irq_lock();
    int pending=discovery.used!=0,failed=discovery.control_drops!=0 || discovery.connections!=0;
    osal_irq_restore(k);
    return failed?AUDIO_E_STATE:pending?AUDIO_E_BUSY:AUDIO_OK;
}
static int selected_alias(const void *p,size_t n)
{
    uintptr_t a=(uintptr_t)p,b=(uintptr_t)&discovery;
    return n>UINTPTR_MAX-a || (a<b+sizeof(discovery) && b<a+n);
}
audio_result ws63_device_discovery_select(ws63_discovered_peer *out)
{
    if(!out || selected_alias(out,sizeof(*out)))return AUDIO_E_ARGUMENT;
    audio_result r=selection_ready();if(r!=AUDIO_OK)return r;
    uint64_t now=uapi_tcxo_get_us();int have=0;
    for(unsigned i=0;i<AUDIO_DISCOVERY_CAPACITY;i++) {
        r=audio_discovery_get(&discovery.owner,i,now,&discovery.candidate);
        if(r==AUDIO_E_STATE || r==AUDIO_E_STALE)continue;
        if(r!=AUDIO_OK)return r;
        r=audio_discovery_select(&discovery.owner,i,discovery.candidate.generation,
            discovery.candidate.revision,now,&discovery.candidate);
        if(r==AUDIO_E_UNSUPPORTED || r==AUDIO_E_STALE)continue;
        if(r!=AUDIO_OK)return r;
        const audio_discovery_candidate *c=&discovery.candidate;
        /* Current binding accepts public addresses. Not a standard prohibition
         * on other address types, and a name alone never makes a candidate. */
        if(c->address_type)continue;
        const uint8_t self[6]={2,0x63,0,0,0,1};if(!memcmp(c->address,self,6))continue;
        if(have && (c->rssi<discovery.selected.rssi || (c->rssi==discovery.selected.rssi &&
            memcmp(c->address,discovery.selected.address.addr,6)>=0)))continue;
        discovery.selected=(ws63_discovered_peer){.selected_us=now,.generation=c->generation,
            .announce_us=c->announce_us,.response_us=c->response_length?c->response_us:0,
            .revision=c->revision,.address={.type=0},.rssi=c->rssi,.index=(uint8_t)i};
        memcpy(discovery.selected.address.addr,c->address,6);have=1;
    }
    r=selection_ready();if(r!=AUDIO_OK)return r;
    if(!have)return AUDIO_E_UNSUPPORTED;
    *out=discovery.selected;return AUDIO_OK;
}
audio_result ws63_device_discovery_validate(const ws63_discovered_peer *peer)
{
    if(!peer || selected_alias(peer,sizeof(*peer)))return AUDIO_E_ARGUMENT;
    audio_result r=selection_ready();if(r!=AUDIO_OK)return r;
    uint64_t now=uapi_tcxo_get_us();
    if(!peer->selected_us || now<peer->selected_us || now-peer->selected_us>=AUDIO_DISCOVERY_TTL_US ||
       peer->address.type)return AUDIO_E_STALE;
    r=audio_discovery_select(&discovery.owner,peer->index,peer->generation,peer->revision,now,&discovery.candidate);
    if(r!=AUDIO_OK)return r;
    return discovery.candidate.announce_us==peer->announce_us &&
        (discovery.candidate.response_length?discovery.candidate.response_us:0)==peer->response_us &&
        discovery.candidate.address_type==peer->address.type &&
        !memcmp(discovery.candidate.address,peer->address.addr,6)?AUDIO_OK:AUDIO_E_STALE;
}
#endif
static __attribute__((noinline)) audio_result discovery_begin_owned(uint32_t generation,unsigned node,uint16_t parent_interval,uint16_t parent_timeout,
    uint32_t run_us,sle_announce_gt_role_t role,unsigned normal_server,const sle_addr_t *local_addr)
{
    if(osal_in_interrupt() || discovery.busy)return AUDIO_E_CONTEXT;
    if(discovery.initialized || (node!=1 && node!=2))return AUDIO_E_STATE;
    if((unsigned)role>SLE_ANNOUNCE_ROLE_G_NO_NEGO || (normal_server && node!=2) ||
       !local_addr || local_addr->type!=SLE_ADDRESS_TYPE_PUBLIC)return AUDIO_E_ARGUMENT;
    audio_pcm_format format;audio_device_stream_types streams;
    audio_result r=audio_device_pcm_baseline(&format,&streams);if(r!=AUDIO_OK)return r;
    r=audio_device_info_encode(&streams,(const uint8_t *)"WS63AUDIO",9,
        discovery.announce,sizeof(discovery.announce),&discovery.announce_length,
        discovery.response,sizeof(discovery.response),&discovery.response_length);
    if(r!=AUDIO_OK)return r;
    r=audio_discovery_begin(&discovery.owner,generation,node==1?AUDIO_DISCOVERY_SEEK:AUDIO_DISCOVERY_ANNOUNCE,
        1,uapi_tcxo_get_us(),run_us,&streams);
    if(r!=AUDIO_OK)return r;
    unsigned publish=osal_irq_lock();
#ifdef WS63_AUDIO_DEVICE_SERVER
    discovery.normal_server=normal_server;
#else
    (void)normal_server;
#endif
    discovery.local_addr=*local_addr;
    discovery.task=osal_get_current_tid();discovery.initialized=1;osal_irq_restore(publish);
    errcode_t native;
    if(node==1) {
        sle_seek_param_t p={0};p.seek_phys=1;p.seek_type[0]=SLE_SEEK_ACTIVE;
        p.seek_interval[0]=800;p.seek_window[0]=800;p.filter_duplicates=0;
        native=sle_set_seek_param(&p);
    } else {
        sle_announce_param_t p={0};p.own_addr=discovery.local_addr;
        p.announce_handle=1;p.announce_mode=SLE_ANNOUNCE_MODE_CONNECTABLE_SCANABLE;
        p.announce_gt_role=(uint8_t)role;p.announce_level=SLE_ANNOUNCE_LEVEL_NORMAL;
        p.announce_channel_map=7;p.announce_interval_min=p.announce_interval_max=800;
        p.conn_interval_min=p.conn_interval_max=parent_interval;p.conn_supervision_timeout=parent_timeout;
        native=sle_set_announce_param(1,&p);
        if(!native) {
            sle_announce_data_t data={.announce_data=discovery.announce,.announce_data_len=(uint16_t)discovery.announce_length,
                .seek_rsp_data=discovery.response,.seek_rsp_data_len=(uint16_t)discovery.response_length};
            native=sle_set_announce_data(1,&data);
        }
    }
    discovery.last_api=discovery.configure_api=native;
    if(native) {
        discovery.owner.fault=AUDIO_E_DATA;discovery.owner.cancelled=1;
        if(node==1) {discovery.owner.pending=0;discovery.owner.phase=AUDIO_DISCOVERY_QUIET;}
        else {
            discovery.owner.pending=AUDIO_DISCOVERY_REMOVE;
            discovery.owner.phase=AUDIO_DISCOVERY_REMOVING;
        }
    }
    return AUDIO_OK; /* failure is asynchronous until cleanup is accounted */
}
audio_result ws63_device_discovery_begin(uint32_t generation,unsigned node,uint16_t parent_interval,uint16_t parent_timeout)
{
    const sle_addr_t local_addr={.type=SLE_ADDRESS_TYPE_PUBLIC,.addr={2,0x63,0,0,0,(uint8_t)node}};
    return discovery_begin_owned(generation,node,parent_interval,parent_timeout,node==1?3000000u:6000000u,
        SLE_ANNOUNCE_ROLE_T_CAN_NEGO,0,&local_addr);
}
#ifdef WS63_AUDIO_DEVICE_SERVER
audio_result ws63_device_discovery_begin_server(uint32_t generation,uint16_t parent_interval,
    uint16_t parent_timeout,sle_announce_gt_role_t role,const sle_addr_t *local_addr)
{ return discovery_begin_owned(generation,2,parent_interval,parent_timeout,15000000u,role,1,local_addr); }
int ws63_device_discovery_parent_admit(uint32_t generation)
{
    unsigned key=osal_irq_lock();
    int requested=generation && discovery.initialized && discovery.normal_server &&
        discovery.owner.generation==generation && discovery.start_published;
    osal_irq_restore(key);return requested;
}
audio_result ws63_device_discovery_server_quiet(uint32_t generation)
{
    if(osal_in_interrupt() || discovery.task!=osal_get_current_tid() || discovery.busy)return AUDIO_E_CONTEXT;
    if(!discovery.initialized || !discovery.normal_server)return AUDIO_E_STATE;
    if(generation!=discovery.owner.generation)return AUDIO_E_STALE;
    if(discovery.owner.fault)return discovery.owner.fault;
    unsigned key=osal_irq_lock();unsigned queued=discovery.used;
    unsigned damaged=discovery.control_drops || discovery.connections;osal_irq_restore(key);
    if(damaged)return AUDIO_E_STATE;
    if(queued || discovery.owner.phase!=AUDIO_DISCOVERY_QUIET)return AUDIO_E_BUSY;
    return discovery.owner.enabled==1 && discovery.owner.removed==1 && !discovery.owner.cancelled?
        AUDIO_OK:AUDIO_E_STATE;
}
audio_result ws63_device_discovery_server_stopped(uint32_t generation)
{
    audio_result r=ws63_device_discovery_server_quiet(generation);
    if(r!=AUDIO_OK)return r;
    const audio_discovery *d=&discovery.owner;
    return d->starts==1 && d->stops==1 && d->disabled==1 && !d->terminated && d->removes==1 &&
        !d->foreign && !d->stale && !discovery.invalid?AUDIO_OK:AUDIO_E_STATE;
}
audio_result ws63_device_discovery_server_radio_retired(uint32_t generation)
{
    if(osal_in_interrupt() || discovery.task!=osal_get_current_tid() || discovery.busy)return AUDIO_E_CONTEXT;
    if(!discovery.initialized || !discovery.normal_server)return AUDIO_E_STATE;
    if(generation!=discovery.owner.generation)return AUDIO_E_STALE;
    unsigned key=osal_irq_lock();
    unsigned damaged=discovery.control_drops || discovery.connections;
    unsigned ready=!discovery.used && discovery.owner.phase==AUDIO_DISCOVERY_QUIET && discovery.owner.removed==1;
    osal_irq_restore(key);
    if(damaged)return AUDIO_E_STATE;
    return ready?AUDIO_OK:AUDIO_E_BUSY;
}
#endif
audio_result ws63_device_discovery_poll(void)
{
    if(!discovery.initialized)return AUDIO_E_STATE;
    if(osal_in_interrupt() || discovery.task!=osal_get_current_tid() || discovery.busy)return AUDIO_E_CONTEXT;
    discovery.busy=1;
    for(unsigned i=0;i<8;i++) {
        unsigned key=osal_irq_lock();
        if(!discovery.used){osal_irq_restore(key);break;}
        discovery.work=discovery.messages[discovery.head];discovery.head=(discovery.head+1)%8;--discovery.used;
        osal_irq_restore(key);
        const discovery_message *m=&discovery.work;uint64_t now=uapi_tcxo_get_us();
        if(m->seek!=(unsigned)(discovery.owner.mode==AUDIO_DISCOVERY_SEEK) || m->handle>255) {
            inc(&discovery.invalid);continue;
        }
        if(m->kind) {
            (void)audio_discovery_event(&discovery.owner,m->generation,(audio_discovery_action)m->kind,
                (uint8_t)m->handle,m->status,now);
        } else if(now>=m->captured_us && now-m->captured_us<AUDIO_DISCOVERY_TTL_US) {
            int16_t rssi=m->rssi<128?(int16_t)m->rssi:(int16_t)((int)m->rssi-256);
#ifdef WS63_AUDIO_DEVICE_CONNECT
            (void)audio_discovery_report_captured(&discovery.owner,m->generation,m->address,m->type,rssi,
                m->event,m->data_status,m->payload,m->length,m->captured_us,now);
#else
            (void)audio_discovery_report(&discovery.owner,m->generation,m->address,m->type,rssi,
                m->event,m->data_status,m->payload,m->length,now);
#endif
        } else inc(&discovery.invalid);
    }
    unsigned shared=osal_irq_lock();
    uint32_t control_drops=discovery.control_drops,connections=discovery.connections;
    osal_irq_restore(shared);
    if(control_drops) {
        if(!discovery.owner.fault)discovery.owner.fault=AUDIO_E_RESOURCE;
        discovery.owner.cancelled=1;
    }
    if(connections) {
        if(!discovery.owner.fault)discovery.owner.fault=AUDIO_E_STATE;
        discovery.owner.cancelled=1;
    }
    (void)audio_discovery_poll(&discovery.owner,uapi_tcxo_get_us());
    audio_discovery_action action;
    if(audio_discovery_take(&discovery.owner,&action)==AUDIO_OK) {
        errcode_t r;
#ifdef WS63_AUDIO_DEVICE_SERVER
        if(discovery.normal_server && action==AUDIO_DISCOVERY_START) {
            unsigned k=osal_irq_lock();discovery.start_published=1;osal_irq_restore(k);
        }
#endif
        if(discovery.owner.mode==AUDIO_DISCOVERY_SEEK)r=action==AUDIO_DISCOVERY_START?sle_start_seek():sle_stop_seek();
        else r=action==AUDIO_DISCOVERY_START?sle_start_announce(1):
            action==AUDIO_DISCOVERY_STOP?sle_stop_announce(1):sle_remove_announce(1);
        discovery.last_api=r;(void)audio_discovery_accepted(&discovery.owner,action,r);
#ifdef WS63_AUDIO_DEVICE_SERVER
        if(discovery.normal_server && action==AUDIO_DISCOVERY_START && r) {
            unsigned k=osal_irq_lock();discovery.start_published=0;osal_irq_restore(k);
        }
#endif
    }
    discovery.busy=0;
    if(discovery.reported && discovery.owner.fault && !discovery.late_reported) {
        discovery.late_reported=1;
        osal_printk("[AUDIODISC] LATE_FAULT generation=%u phase=%u fault=%d irq=0\r\n",
            discovery.owner.generation,discovery.owner.phase,discovery.owner.fault);
    }
    return discovery.owner.fault?discovery.owner.fault:
        discovery.owner.phase==AUDIO_DISCOVERY_QUIET?AUDIO_OK:AUDIO_E_BUSY;
}
static void hex(const uint8_t *p,size_t n)
{for(size_t i=0;i<n;i++)osal_printk("%02x",p[i]);}
void ws63_device_discovery_report(void)
{
    if(!discovery.initialized || osal_in_interrupt() || discovery.task!=osal_get_current_tid() || discovery.busy)return;
    if(discovery.owner.phase!=AUDIO_DISCOVERY_QUIET) {
        if(discovery.owner.fault && !discovery.fault_reported) {
            discovery.fault_reported=1;
            osal_printk("[AUDIODISC] FAULT generation=%u phase=%u fault=%d pending=%u taken=%u accepted=%u retained=1 irq=0\r\n",
                discovery.owner.generation,discovery.owner.phase,discovery.owner.fault,
                discovery.owner.pending,discovery.owner.taken,discovery.owner.accepted);
        }
        return;
    }
    if(discovery.reported)return;
    unsigned key=osal_irq_lock();
    if(discovery.used){osal_irq_restore(key);return;}
    discovery.reported=1;
    discovery.emitted.report_drops=discovery.report_drops;
    discovery.emitted.control_drops=discovery.control_drops;discovery.emitted.invalid=discovery.invalid;
    discovery.emitted.irq_callbacks=discovery.irq_callbacks;discovery.emitted.connections=discovery.connections;
    discovery.emitted.first_us=discovery.first_callback_us;discovery.emitted.last_us=discovery.last_callback_us;
    osal_irq_restore(key);
    audio_discovery *d=&discovery.owner;
#ifdef WS63_AUDIO_DEVICE_CONNECT
#define DISCOVERY_VERSION "2"
#define DISCOVERY_NO_CONNECT "0"
#elif defined(WS63_AUDIO_DEVICE_SERVER)
#define DISCOVERY_VERSION "3"
#define DISCOVERY_NO_CONNECT "0"
#else
#define DISCOVERY_VERSION "1"
#define DISCOVERY_NO_CONNECT "1"
#endif
    osal_printk("[AUDIODISC] SCOPE version=" DISCOVERY_VERSION " generation=%u mode=%u phase=%u fault=%d starts=%u enabled=%u stops=%u disabled=%u terminated=%u removes=%u removed=%u reports=%u partial=%u invalid=%u capacity=%u stale=%u updates=%u saturated=%u queued=%u report_drops=%u control_drops=%u ingress_invalid=%u irq_callbacks=%u connections=%u last_api=%u configure_api=%u native_status=%u no_connect=" DISCOVERY_NO_CONNECT " irq=0\r\n",
        d->generation,d->mode,d->phase,d->fault,d->starts,d->enabled,d->stops,d->disabled,d->terminated,d->removes,d->removed,
        d->reports,d->partial,d->invalid,d->capacity,d->stale,d->updates,d->saturated,discovery.used,
        discovery.emitted.report_drops,discovery.emitted.control_drops,discovery.emitted.invalid,discovery.emitted.irq_callbacks,discovery.emitted.connections,discovery.last_api,discovery.configure_api,d->native_status);
    osal_printk("[AUDIODISC] TIME begin=%llu active=%llu stop=%llu stopped=%llu removed=%llu done=%llu callback_first=%llu callback_last=%llu scope=local-processing-and-ingress-not-RF irq=0\r\n",
        (unsigned long long)d->began_us,(unsigned long long)d->active_us,(unsigned long long)d->stop_us,
        (unsigned long long)d->stopped_us,(unsigned long long)d->removed_us,(unsigned long long)d->done_us,
        (unsigned long long)discovery.emitted.first_us,(unsigned long long)discovery.emitted.last_us);
    const sle_addr_t *address=&discovery.local_addr;
    osal_printk("[AUDIODISC] LOCAL type=%u address=%02x%02x%02x%02x%02x%02x announce=",
        address->type,address->addr[0],address->addr[1],address->addr[2],address->addr[3],address->addr[4],address->addr[5]);
    hex(discovery.announce,discovery.announce_length);
    osal_printk(" response=");hex(discovery.response,discovery.response_length);osal_printk(" irq=0\r\n");
    unsigned selected=0;
    for(unsigned i=0;i<AUDIO_DISCOVERY_CAPACITY;i++) {
        if(audio_discovery_get(d,i,uapi_tcxo_get_us(),&discovery.candidate)!=AUDIO_OK)continue;
        const audio_discovery_candidate *c=&discovery.candidate;
        unsigned eligible=audio_discovery_select(d,i,c->generation,c->revision,uapi_tcxo_get_us(),&discovery.candidate)==AUDIO_OK;
        if(eligible)++selected;
        osal_printk("[AUDIODISC] CANDIDATE index=%u generation=%u revision=%u type=%u address=",i,c->generation,c->revision,c->address_type);
        hex(c->address,6);osal_printk(" rssi=%d event=%u services=%u streams=%u transmit=%u receive=%u eligible=%u announce=",
            c->rssi,c->announce_event,c->info.services,c->info.streams.supported,c->info.streams.transmit,c->info.streams.receive,eligible);
        hex(c->payload,c->announce_length);osal_printk(" response=");hex(c->payload+c->announce_length,c->response_length);
        osal_printk(" name=");hex(c->info.name,c->info.name_length);osal_printk(" irq=0\r\n");
    }
    osal_printk("[AUDIODISC] END eligible=%u scope=radio-discovery-only-not-PCM-capability-or-connection irq=0\r\n",selected);
}
