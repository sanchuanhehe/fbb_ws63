#include "audio_service_properties.h"
#include "audio_service_wire.h"
#include "ws63_native_service.h"
#include "soc_osal.h"
#include <string.h>
enum { COUNT=8, READ_QUEUE=4 };
static const uint16_t ids[COUNT]={0x1015,0x1016,0x1019,0x101a,0x1077,0x101f,0x1020,0x1078};
typedef struct { uint16_t conn;ssaps_req_read_cb_t request;errcode_t status; } pending_read;
static struct {
    uint16_t provisional,local[COUNT],remote[COUNT],first[2],last[2],conn;
    uint8_t started,submitted,ready,connected,phase,discovered,reading,read_done,index;
    uint8_t head,count,failed,read_length,read_bytes[32];
    errcode_t start_status,discovery_status,read_status;
    pending_read queue[READ_QUEUE];
} properties;
extern void uuid_setu2(sle_uuid_t *,uint16_t);
static sle_uuid_t uuid(uint16_t value) { sle_uuid_t u;uuid_setu2(&u,value);return u; }
static uint16_t number(const sle_uuid_t *u)
{ return u->len==2?(uint16_t)(u->uuid[14]|((uint16_t)u->uuid[15]<<8)):0; }
static int index_of(uint16_t value)
{ for(unsigned i=0;i<COUNT;i++)if(ids[i]==value)return (int)i;return -1; }
static audio_result add(uint8_t server,uint16_t service,uint16_t service_uuid,unsigned first,unsigned end)
{
    for(unsigned i=first;i<end;i++) {
        audio_result r=ws63_native_service_prepare(service_uuid,ids[i],WS63_SERVICE_PROPERTY);
        if(r!=AUDIO_OK)return r;
        ssaps_property_info_t info={.uuid=uuid(ids[i]),.permissions=SSAP_PERMISSION_READ|SSAP_PERMISSION_AUTHORIZATION_NEED,
            .operate_indication=SSAP_OPERATE_INDICATION_BIT_READ};
        uint16_t provisional;
        if(ssaps_add_property_sync(server,service,&info,&provisional))return AUDIO_E_RESOURCE;
    }
    return AUDIO_OK;
}
audio_result audio_service_properties_access(uint8_t server,uint16_t service)
{ return add(server,service,0x0605,0,2); }
audio_result audio_service_properties_ready(uint8_t server)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(properties.failed)return AUDIO_E_DATA;
    if(properties.ready)return AUDIO_OK;
    if(!properties.submitted) {
        sle_uuid_t service=uuid(0x0606);
        if(ssaps_add_service_sync(server,&service,true,&properties.provisional))return AUDIO_E_RESOURCE;
        audio_result r=add(server,properties.provisional,0x0606,2,COUNT);if(r!=AUDIO_OK)return r;
        properties.submitted=1;
        if(ssaps_start_service(server,properties.provisional))return AUDIO_E_RESOURCE;
        return AUDIO_E_BUSY;
    }
    if(!properties.started)return AUDIO_E_BUSY;
    if(properties.start_status)return AUDIO_E_RESOURCE;
    for(unsigned i=0;i<COUNT;i++) {
        audio_result r=ws63_native_service_resolve(i<2?0x0605:0x0606,ids[i],&properties.local[i]);
        if(r!=AUDIO_OK)return r;
        osal_printk("[AUDIOCTRL] PCM_PROPERTY_LOCAL uuid=%04x handle=%u irq=%d\r\n",ids[i],properties.local[i],osal_in_interrupt());
    }
    properties.ready=1;return AUDIO_OK;
}
int audio_service_properties_started(uint8_t server,uint16_t handle,errcode_t status)
{
    (void)server;
    if(!properties.submitted || handle!=properties.provisional)return 0;
    unsigned k=osal_irq_lock();
    if(properties.started)properties.failed=1;
    properties.start_status=status;properties.started=1;osal_irq_restore(k);return 1;
}
void audio_service_properties_connection(uint16_t conn,int connected)
{ unsigned k=osal_irq_lock();properties.conn=conn;properties.connected=(uint8_t)(connected!=0);osal_irq_restore(k); }
void audio_service_properties_service(const ssapc_find_service_result_t *p,errcode_t status)
{
    if(!p || status)return;
    uint16_t id=number(&p->uuid);if(id!=0x0605 && id!=0x0606)return;
    unsigned i=id==0x0605?0u:1u,k=osal_irq_lock();
    if(properties.first[i] || !p->start_hdl || p->end_hdl<=p->start_hdl)properties.failed=1;
    properties.first[i]=p->start_hdl;properties.last[i]=p->end_hdl;osal_irq_restore(k);
    osal_printk("[AUDIOCTRL] PCM_PROPERTY_SERVICE uuid=%04x first=%u last=%u irq=%d\r\n",id,p->start_hdl,p->end_hdl,osal_in_interrupt());
}
void audio_service_properties_found(uint8_t client,uint16_t conn,ssapc_find_property_result_t *p,errcode_t status)
{
    (void)client;
    unsigned k=osal_irq_lock();
    int i=p?index_of(number(&p->uuid)):-1;
    unsigned range=properties.phase==1?0u:1u;
    if(status || !p || conn!=properties.conn || (properties.phase!=1 && properties.phase!=2) || i<0 ||
       (range==0)!=(i<2) || properties.remote[i] || p->handle<=properties.first[range] ||
       p->handle>properties.last[range] || p->operate_indication!=1 || p->descriptors_count)properties.failed=1;
    else properties.remote[i]=p->handle;
    osal_irq_restore(k);
}
void audio_service_properties_discovered(uint8_t client,uint16_t conn,ssapc_find_structure_result_t *p,errcode_t status)
{
    (void)client;
    if(!p || p->type!=SSAP_FIND_TYPE_PROPERTY)return;
    unsigned k=osal_irq_lock();
    if(conn!=properties.conn || properties.discovered || (properties.phase!=1 && properties.phase!=2))properties.failed=1;
    properties.discovered=1;properties.discovery_status=status;osal_irq_restore(k);
}
void audio_service_properties_read(uint8_t client,uint16_t conn,ssapc_handle_value_t *p,errcode_t status)
{
    (void)client;
    unsigned k=osal_irq_lock();
    /* SDK explicitly reserves read_data.handle/type; serialize one request and
     * correlate by active connection/pending phase instead of trusting them. */
    if(!properties.reading || properties.read_done || conn!=properties.conn || !p ||
       p->data_len>sizeof(properties.read_bytes) || (p->data_len && !p->data))properties.failed=1;
    else { properties.read_length=(uint8_t)p->data_len;if(p->data_len)memcpy(properties.read_bytes,p->data,p->data_len); }
    properties.read_status=status;properties.read_done=1;osal_irq_restore(k);
}
void audio_service_properties_request(uint8_t server,uint16_t conn,ssaps_req_read_cb_t *p,errcode_t status)
{
    (void)server;
    unsigned k=osal_irq_lock();
    if(!p || properties.count==READ_QUEUE)properties.failed=1;
    else {
        unsigned tail=(properties.head+properties.count)%READ_QUEUE;
        properties.queue[tail]=(pending_read){conn,*p,status};++properties.count;
    }
    osal_irq_restore(k);
}
static audio_result value(unsigned i,const uint16_t *handles,uint8_t *out,size_t *length)
{
    if(i<2)return audio_as_encode_unconfigured_ap((uint8_t)(i+1u),(uint8_t)(i+1u),out,32,length);
    if(i==2 || i==5)return audio_as_encode_group(i==2?1:2,handles[i+1],handles[i+2],out,32,length);
    if(i==3 || i==6)return audio_as_encode_capability(320,1,out,32,length);
    out[0]=1;out[1]=out[2]=out[3]=0;*length=4;return AUDIO_OK;
}
audio_result audio_service_properties_poll(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();
    if(properties.failed) { osal_irq_restore(k);return AUDIO_E_DATA; }
    if(!properties.count) { osal_irq_restore(k);return AUDIO_OK; }
    pending_read read=properties.queue[properties.head];
    properties.head=(uint8_t)((properties.head+1u)%READ_QUEUE);--properties.count;
    int connected=properties.connected && read.conn==properties.conn;osal_irq_restore(k);
    uint8_t response[32],error=0;size_t length=0;unsigned i;
    for(i=0;i<COUNT;i++)if(properties.local[i]==read.request.handle)break;
    if(!read.request.need_rsp)return AUDIO_OK; /* native handled unclaimed normal read */
    if(read.status || !connected || !properties.ready)error=9;
    else if(i==COUNT)error=4;
    else if(read.request.type!=SSAP_PROPERTY_TYPE_VALUE || !read.request.need_authorize)error=6;
    else if(value(i,properties.local,response,&length)!=AUDIO_OK)error=5;
    audio_result r=ws63_native_service_respond(read.request.request_id,error,response,(uint16_t)length);
    osal_printk("[AUDIOCTRL] PCM_PROPERTY_SERVE handle=%u request=%u status=%u length=%u result=%d irq=%d\r\n",
        read.request.handle,read.request.request_id,error,(unsigned)length,r,osal_in_interrupt());
    return r;
}
audio_result audio_service_properties_peer(uint8_t client,uint16_t conn)
{
    if(properties.failed)return AUDIO_E_DATA;
    if(properties.phase==4)return AUDIO_OK;
    if(!properties.phase || (properties.phase==1 && properties.discovered)) {
        unsigned range=properties.phase?1u:0u;
        if(properties.phase && properties.discovery_status && properties.discovery_status!=0x0b)return AUDIO_E_DATA;
        if(!properties.first[range])return AUDIO_E_DATA;
        ssapc_find_structure_param_t find={.type=SSAP_FIND_TYPE_PROPERTY,.start_hdl=properties.first[range],.end_hdl=properties.last[range]};
        properties.discovered=0;properties.phase=(uint8_t)(range+1u);
        if(ssapc_find_structure(client,conn,&find))return AUDIO_E_RESOURCE;
        return AUDIO_E_BUSY;
    }
    if(properties.phase==1 || (properties.phase==2 && !properties.discovered))return AUDIO_E_BUSY;
    if(properties.phase==2) {
        if(properties.discovery_status && properties.discovery_status!=0x0b)return AUDIO_E_DATA;
        for(unsigned i=0;i<COUNT;i++)if(!properties.remote[i])return AUDIO_E_DATA;
        properties.phase=3;
    }
    if(properties.reading) {
        if(!properties.read_done)return AUDIO_E_BUSY;
        uint8_t expected[32];size_t length=0;
        audio_result r=value(properties.index,properties.remote,expected,&length);
        if(r!=AUDIO_OK || properties.read_status || length!=properties.read_length || memcmp(expected,properties.read_bytes,length))return AUDIO_E_DATA;
        osal_printk("[AUDIOCTRL] PCM_PROPERTY_READ uuid=%04x handle=%u length=%u value=",ids[properties.index],properties.remote[properties.index],(unsigned)length);
        for(unsigned i=0;i<length;i++)osal_printk("%02x",properties.read_bytes[i]);
        osal_printk(" irq=%d\r\n",osal_in_interrupt());
        ++properties.index;properties.reading=properties.read_done=0;
    }
    if(properties.index==COUNT) { properties.phase=4;return AUDIO_OK; }
    properties.reading=1;
    if(ssapc_read_req(client,conn,properties.remote[properties.index],SSAP_PROPERTY_TYPE_VALUE))return AUDIO_E_RESOURCE;
    return AUDIO_E_BUSY;
}
