#define HI3372_NATIVE_CONTROLLER_GROUP 1
#include "peer_iso_group.c"
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>

enum scenario { SUCCESS, WRONG_ROLE, REQUEST_REFUSED, SET_TIMEOUT, FOREIGN_COMPLETION,
                SET_REJECTED, WRONG_MEMBER, REMOVE_REJECTED, NO_RETIREMENT, WRONG_PROFILE_COUNT };
static enum scenario mode;
static const native_iso_callbacks *callbacks;
static uint8_t node[68];
static bool live;
static unsigned host_retires, commands, completions, clocks, transport_calls, ingress_calls;
#define SET_OPCODE_LOW (SET_GROUP_OPCODE & 0xff)
#ifdef HI3372_STOCK_ACB_OFFSET
enum { OFFSET_OK, OFFSET_API_ERROR, OFFSET_STATUS_ONLY, OFFSET_REJECTED, OFFSET_NO_RETIRE,
       OFFSET_FOREIGN_RETIRE, OFFSET_TRANSPORT_ERROR, OFFSET_PAYLOAD_CONFLICT,
       OFFSET_NATIVE_TIMEOUT, OFFSET_LATE_TIMEOUT, OFFSET_BAD_TIMEOUT, OFFSET_FOREIGN_TIMEOUT };
static unsigned offset_case, offset_calls;
static uint8_t offset_command[28]={[4]=0x0b,[5]=0xfc};
static uint8_t other_offset_command[28]={[4]=0x0b,[5]=0xfc};

static void fixture_offset_complete(uint8_t *command,uint8_t type,uint8_t status,bool retire)
{
    uint8_t raw[]={type,0,4,0,0x0b,0xfc,1,status};
    native_event_message event={.begin=raw,.end=raw+sizeof(raw)};
    __wrap_hci_tl_gle_recv_event_proc(1,2,&event);
    if (retire) __wrap_gle_hci_command_remove(command,raw+4,4,0);
}

static void fixture_offset_timeout(void)
{
    uint8_t raw[]={13,0,0x0b,0xfc,0,0};
    if (offset_case==OFFSET_BAD_TIMEOUT) raw[0]=12;
    __wrap_gle_hci_command_remove(offset_case==OFFSET_FOREIGN_TIMEOUT?other_offset_command:offset_command,
                                  raw,sizeof(raw),0x102);
}

uint32_t sle_set_acb_offset(uint32_t offset)
{
    assert(offset==40);
    ++offset_calls;
    if (offset_case==OFFSET_API_ERROR)return 9;
    uint8_t payload[]={5,1,40,0,0,0};
    if (offset_case==OFFSET_PAYLOAD_CONFLICT)payload[2]=80;
    __wrap_gle_hci_cmd_send_proc(offset_command,payload,sizeof(payload),0);
    if (offset_case==OFFSET_PAYLOAD_CONFLICT)return 0;
    if (offset_case>=OFFSET_NATIVE_TIMEOUT) {
        if (offset_case!=OFFSET_LATE_TIMEOUT) fixture_offset_timeout();
        return 0;
    }
    if (offset_case==OFFSET_STATUS_ONLY)fixture_offset_complete(offset_command,1,0,true);
    else fixture_offset_complete(offset_case==OFFSET_FOREIGN_RETIRE?other_offset_command:offset_command,
                                 2,offset_case==OFFSET_REJECTED?6:0,offset_case!=OFFSET_NO_RETIRE);
    return 0;
}

static void exercise_offset(const char *name)
{
    const char *cases[]={"offset-ok","offset-api-error","offset-status-only","offset-rejected",
                          "offset-no-retire","offset-foreign-retire","offset-transport-error","offset-payload-conflict",
                          "offset-native-timeout","offset-late-timeout","offset-bad-timeout","offset-foreign-timeout"};
    while (offset_case<sizeof(cases)/sizeof(cases[0]) && strcmp(cases[offset_case],name)) ++offset_case;
    assert(offset_case<sizeof(cases)/sizeof(cases[0]));
    assert(hi3372_peer_apply_stock_acb_offset()==(offset_case==OFFSET_OK));
    assert(acb_offset.raw==40 && offset_calls==1 && acb_offset.ready==(offset_case==OFFSET_OK));
#ifdef HI3372_STOCK_ACB_OFFSET_PHASE_CONTROL
    assert(hi3372_peer_stock_acb_offset_phase_retired()==
           (offset_case==OFFSET_NATIVE_TIMEOUT || offset_case==OFFSET_LATE_TIMEOUT));
    assert(acb_offset.ready==(offset_case==OFFSET_OK));
#endif
    if (offset_case==OFFSET_NO_RETIRE || offset_case==OFFSET_FOREIGN_RETIRE) {
        assert(acb_offset.polls==RESERVE_WAIT_MS/POLL_MS && !acb_offset.retirement.events);
        fixture_offset_complete(offset_command,2,0,true);
        assert(!acb_offset.ready && acb_offset.retirement.events==1);
    }
    assert(!hi3372_peer_apply_stock_acb_offset() && offset_calls==1);
}
#endif
#ifdef HI3372_STOCK_PEER_SCHEDULE
enum { SCHEDULE_OK, SCHEDULE_API_ERROR, SCHEDULE_STATUS_ONLY, SCHEDULE_NO_RETIRE,
       SCHEDULE_FOREIGN, SCHEDULE_TIMEOUT, SCHEDULE_BAD_WIRE, SCHEDULE_CLEAR_REJECTED,
       SCHEDULE_PARENT_LIVE, SCHEDULE_GROUP_LIVE, SCHEDULE_BAD_GROUP };
static unsigned schedule_case, schedule_set_calls, schedule_clear_calls;
static uint8_t peer_set_node[28]={[4]=0x20,[5]=0xfc}, peer_clear_node[28]={[4]=0x22,[5]=0xfc};
static uint8_t foreign_schedule_node[28]={[4]=0x20,[5]=0xfc};
static const uint8_t schedule_addr[]={2,0x63,0,0,3,9};

static uint32_t fixture_schedule_command(uint16_t group, uint8_t type, const sle_addr_t *peer, bool setting)
{
    assert(group==8 && type==1 && peer->type==SLE_ADDRESS_TYPE_PUBLIC);
    assert(!memcmp(peer->addr,schedule_addr,sizeof(schedule_addr)));
    uint8_t *node=setting?peer_set_node:peer_clear_node;
    uint8_t body[]={2,0x63,0,0,3,9,1,0,8,0};
    if (setting && schedule_case==SCHEDULE_API_ERROR) return 6;
    __wrap_gle_hci_cmd_send_proc(node,body,sizeof(body),0);
    if (setting && schedule_case==SCHEDULE_TIMEOUT) {
        const uint8_t timeout[]={13,0,0x20,0xfc,0,0};
        uint8_t raw[sizeof(timeout)];
        memcpy(raw,timeout,sizeof(raw));
        __wrap_gle_hci_command_remove(node,raw,sizeof(raw),0x102);
        return 0;
    }
    uint8_t raw[]={2,0,4,0,node[4],0xfc,1,0};
    if (setting && schedule_case==SCHEDULE_STATUS_ONLY) raw[0]=1;
    if (!setting && schedule_case==SCHEDULE_CLEAR_REJECTED) raw[7]=6;
    native_event_message event={.begin=raw,.end=raw+sizeof(raw)};
    __wrap_hci_tl_gle_recv_event_proc(1,2,&event);
    if (setting && schedule_case==SCHEDULE_NO_RETIRE) return 0;
    if (setting && schedule_case==SCHEDULE_FOREIGN) node=foreign_schedule_node;
    __wrap_gle_hci_command_remove(node,raw+4,4,0);
    return 0;
}

uint32_t sle_set_peer_device_addr_with_type(uint16_t group,uint8_t type,const sle_addr_t *peer)
{
    ++schedule_set_calls;
    return fixture_schedule_command(group,type,peer,true);
}

uint32_t sle_clear_peer_device_addr_with_type(uint16_t group,uint8_t type,const sle_addr_t *peer)
{
    ++schedule_clear_calls;
    return fixture_schedule_command(group,type,peer,false);
}

static void exercise_schedule(const char *name)
{
    const char *cases[]={"schedule-ok","schedule-api-error","schedule-status-only","schedule-no-retire",
                         "schedule-foreign","schedule-timeout","schedule-bad-wire","schedule-clear-rejected",
                         "schedule-parent-live","schedule-group-live","schedule-bad-group"};
    while (schedule_case<sizeof(cases)/sizeof(cases[0]) && strcmp(cases[schedule_case],name)) ++schedule_case;
    assert(schedule_case<sizeof(cases)/sizeof(cases[0]));
    bool ready=schedule_case==SCHEDULE_OK || schedule_case>=SCHEDULE_CLEAR_REJECTED;
    assert(!hi3372_peer_schedule_register(0,schedule_addr));
    assert(hi3372_peer_schedule_register(7,schedule_addr)==ready);
    assert(!hi3372_peer_schedule_register(7,schedule_addr) && schedule_set_calls==1);
    hi3372_peer_schedule_finish(8,true);
    assert(!schedule_clear_calls);
    if (schedule_case==SCHEDULE_BAD_GROUP) {
        uint8_t set, member;
        record.phase=GROUP_READY;
        record.generation=7;
        record.conn=1;
        record.set=9;
        assert(!hi3372_peer_iso_group_ids(7,1,&set,&member));
        record.set=8;
        assert(hi3372_peer_iso_group_ids(7,1,&set,&member) && set==8 && !member);
        record.phase=GROUP_RETIRED;
    }
    if (schedule_case==SCHEDULE_GROUP_LIVE) record.phase=GROUP_PROGRAMMED;
    const bool cleared=schedule_case==SCHEDULE_OK || schedule_case==SCHEDULE_STATUS_ONLY ||
                       schedule_case==SCHEDULE_TIMEOUT || schedule_case==SCHEDULE_BAD_GROUP ||
                       schedule_case==SCHEDULE_CLEAR_REJECTED;
    hi3372_peer_schedule_finish(7,schedule_case!=SCHEDULE_PARENT_LIVE);
    assert(schedule_clear_calls==cleared);
    assert(peer_schedule.clear.success==(cleared && schedule_case!=SCHEDULE_CLEAR_REJECTED));
    assert(peer_schedule.cleanup_blocked==(!cleared && schedule_case!=SCHEDULE_API_ERROR));
    hi3372_peer_schedule_finish(7,false);
    assert(schedule_clear_calls==cleared);
}
#endif
#ifdef HI3372_NATIVE_INCOMING_CONTROL
static bool incoming_role;
static unsigned incoming_responses;

const uint8_t *gle_dm_iso_get_group_info_by_conn_id(uint8_t set,uint16_t parent,uint8_t type)
{
    assert(set==1 && parent==1 && type==0);
    return live?node:NULL;
}

const uint8_t *gle_dm_iso_get_member_info_from_group_by_member_hdl(const uint8_t *group,uint16_t handle)
{
    assert(group==node);
    return read16(group+18)==handle?group+16:NULL;
}

uint32_t sle_iso_connect_response(uint8_t type,uint8_t set,const native_group_member *member,uint16_t reason)
{
    assert(type==0 && set==1 && member->parent==1 && member->id==1 && reason==0);
    ++incoming_responses;
    node[17]=MEMBER_HOST_LINKED;
    uint8_t info[]={1,0,1};
    callbacks->state_changed(set,type,info,MEMBER_UP,0);
    return 0;
}

static void fixture_incoming_event(uint8_t type,uint8_t set)
{
    const uint8_t wire[]={type,0,6,0,1,0,0xa2,0,set,1};
    native_event_message event={.begin=wire,.end=wire+sizeof(wire)};
    __wrap_hci_tl_gle_recv_event_proc(1,2,&event);
}

#ifdef HI3372_INCOMING_LABEL_RESPONSE
static bool delayed_stale_work;
static unsigned label_calls, label_allocated, label_freed;

void *btos_new(size_t size) { ++label_allocated; return malloc(size); }
void btos_free(void *payload) { ++label_freed; free(payload); }

void gle_aa_iso_update_label(const uint8_t *params,const uint16_t *handle,uint8_t type)
{
    const uint8_t expected[]={1,1,0,0};
    assert(type==0 && *handle==0xa2 && !memcmp(params,expected,sizeof(expected)));
    ++label_calls;
}

uint32_t gle_send_fsm_msg_proc(const native_label_work *work)
{
    assert(work->target==0x02040000 && work->event==6 && work->priority==3 &&
           work->length==sizeof(incoming_label_request));
    if(delayed_stale_work)live=false;
    work->handler(NULL,6,work->payload);
    if(delayed_stale_work)live=true;
    return 0;
}
#endif

static void exercise_incoming(const audio_as_sle_qos *qos,const char *name)
{
    incoming_role=strcmp(name,"incoming-wrong-role")!=0;
#ifdef HI3372_INCOMING_LABEL_OBSERVE
    uint8_t wire[]={INCOMING_LABEL_REPORT,0,12,0,0,0,1,0,0xff,0,1,1,0x28,0,0xab,0xcd};
    native_event_message event={.begin=wire,.end=wire+sizeof(wire)};
    __wrap_hci_tl_gle_recv_event_proc(1,2,&event);
    assert(!label_observation.ingress && ingress_calls==1);
    assert(hi3372_peer_iso_arm_label_observation(7,1)==incoming_role);
    assert(!hi3372_peer_iso_arm_label_observation(7,1));
    if(incoming_role) {
        --wire[2];
        __wrap_hci_tl_gle_recv_event_proc(1,2,&event);
        assert(!label_observation.ingress && ingress_calls==2);
        ++wire[2];
        __wrap_hci_tl_gle_recv_event_proc(1,2,&event);
        assert(label_observation.ingress==1 && label_observation.ingress_length==12);
        assert(!memcmp(label_observation.ingress_prefix,wire+4,10) && ingress_calls==3);
        uint8_t info[]={1,0,1};
        callbacks->label_report(1,0,info,wire+4,0);
        callbacks->label_report(2,0,NULL,NULL,7);
        assert(label_observation.reports==2 && label_observation.set==1 && label_observation.type==0 &&
               label_observation.info_present && label_observation.report_conn==1 && label_observation.label==1 &&
               label_observation.parameters_present && !label_observation.status);
        assert(!incoming.generation && !incoming_responses && !commands);
    } else {
        assert(!callbacks && label_observation.register_rc==UINT32_MAX);
    }
#endif
    assert(hi3372_peer_iso_incoming_arm(7,1,qos)==incoming_role);
    if(!incoming_role) {
        assert(incoming.role==SLE_LINK_ROLE_G && incoming.register_rc==UINT32_MAX);
        return;
    }
    live=true;
    node[0]=1;
    node[2]=1;
    node[16]=1;
    node[17]=INCOMING_WAITING;
    node[18]=0xa2;
    node[20]=1;
    uint8_t request[]={1,0,1};
    if(!strcmp(name,"incoming-imb")) {
        fixture_incoming_event(IMB_MEMBER_REQUEST,1);
        callbacks->connect_request(1,1,request);
    } else {
        fixture_incoming_event(IOB_MEMBER_REQUEST,!strcmp(name,"incoming-foreign")?2:1);
    }
    if(strcmp(name,"incoming-no-callback") && strcmp(name,"incoming-imb")) {
        callbacks->connect_request(1,0,request);
    }
    if(!strcmp(name,"incoming-duplicate"))callbacks->connect_request(1,0,request);
    if(!strcmp(name,"incoming-early-state"))callbacks->state_changed(1,0,request,MEMBER_FAILED,1);
    if(!strcmp(name,"incoming-conflicting-imb"))fixture_incoming_event(IMB_MEMBER_REQUEST,1);
    if(!strcmp(name,"incoming-unowned"))node[2]=0;
    bool accepted=!strcmp(name,"incoming-ok");
#ifdef HI3372_INCOMING_LABEL_RESPONSE
    delayed_stale_work=!strcmp(name,"incoming-label-stale");
    accepted|=delayed_stale_work;
#endif
    assert(hi3372_peer_iso_member_open(7,1)==accepted);
    assert(incoming_responses==(unsigned)accepted && incoming.linked==(unsigned)accepted);
#ifdef HI3372_INCOMING_LABEL_RESPONSE
    assert(label_allocated==(unsigned)accepted && label_freed==label_allocated);
    assert(label_calls==(unsigned)(accepted && !delayed_stale_work));
    if(accepted)assert(label_response.worker==1 && label_response.resolved==label_calls);
#endif
    assert(!hi3372_peer_iso_member_retire(7,1));
    if(accepted) {
        callbacks->state_changed(1,0,request,MEMBER_DOWN,0x16);
        assert(!hi3372_peer_iso_member_retire(7,1));
        live=false;
        assert(hi3372_peer_iso_member_retire(7,1));
    }
    assert(!commands && incoming.cleared==(unsigned)accepted);
}
#endif

#ifdef HI3372_NATIVE_OPEN_CONTROL
enum { MEMBER_FIXTURE_OK, MEMBER_FIXTURE_NO_INGRESS, MEMBER_FIXTURE_FOREIGN, MEMBER_FIXTURE_KEEP_ROW,
       MEMBER_FIXTURE_BAD_LABEL, MEMBER_FIXTURE_NO_LABEL, MEMBER_FIXTURE_FOREIGN_LABEL, MEMBER_FIXTURE_NO_LABEL_INFO,
       MEMBER_FIXTURE_STANDARD_REJECTED, MEMBER_FIXTURE_STANDARD_MISSING, MEMBER_FIXTURE_STANDARD_UNRETIRED };
static unsigned member_case, member_requests;
#ifdef HI3372_NATIVE_LABEL_CONTROL
#ifdef HI3372_LOCAL_LABEL_UPDATE
static unsigned updates, update_mode;
uint32_t sle_iso_update_member_label(uint8_t type,uint8_t set,uint8_t count,
                                     const native_group_member *member,uint8_t slot)
{
    assert(type==0 && set==8 && count==1 && member->parent==1 && member->id==0 && slot==0);
    assert(member_receipt.up==1 && member_receipt.host_linked && !member_receipt.foreign);
    assert(member_requests==1 && ++updates==1);
    if(update_mode==1)return 3;
    if(!update_mode)member_trace_locked(MEMBER_TRACE_RETIRE,MEMBER_UPDATE_HOST,NULL,0,0);
    return 0;
}
#endif
#ifdef HI3372_FT2_PILOT
/* Public indications only. Deliberately non-round sync fields detect substitution. */
#ifdef HI3372_STOCK_PEER_FT2_2M_P0
enum { TEST_PILOT=0 };
#else
enum { TEST_PILOT=2 };
#endif
static const uint8_t test_label[36]={0,1,0,5,1,8,0,40,0,80,0,0,80,0,0,1,1,1,1,1,0,1,1,6,6,1,1,
                                     64,1,64,1,71,1,71,1,1};
static const uint8_t test_up[35]={0,0,1,0,5,1,0x45,0x09,0,0x21,0x09,0,80,0,0,80,0,0,
                                  1,1,6,6,TEST_PILOT,TEST_PILOT,1,1,1,1,1,71,1,71,1,40,0};
static void ft2_emit(uint8_t type,const uint8_t *body,unsigned n)
{
    uint8_t wire[40]={type,0,(uint8_t)n,0};
    unsigned before=ingress_calls;
    memcpy(wire+4,body,n);
    native_event_message event={.begin=wire,.end=wire+n+4};
    __wrap_hci_tl_gle_recv_event_proc(1,2,&event);
    assert(ingress_calls==before+1 && !memcmp(wire+4,body,n));
}
static void ft2_test_first(void)
{
    assert(ft2.magic==0x31325446 && ft2.generation==7 && ft2.conn==1 && ft2.handle==0x105 &&
           ft2.set==8 && !ft2.reserved && !ft2.seen && !ft2.invalid);
    ft2_emit(0x39,test_up,35);
    assert(!ft2.seen && !ft2.invalid);
    __typeof__(ft2) empty=ft2;
    ft2_emit(0x62,test_up,35);
    assert(ft2.invalid==2);
    ft2=empty;
    ft2_emit(0x61,test_label,35);
    assert(ft2.invalid==1 && ft2.rows[0].length==35);
    ft2=empty;
    ++member_trace.generation;
    ft2_emit(0x61,test_label,36);
    --member_trace.generation;
    assert(ft2.invalid==1);
    for(unsigned i=0;i<7;i++) {
        ft2=empty;
        uint8_t bad[36];
        memcpy(bad,test_label,36);
        bad[i]^=1;
        ft2_emit(0x61,bad,36);
        assert(ft2.invalid==1);
    }
    ft2=empty;
    ft2_emit(0x61,test_label,36);
    assert(ft2.seen==1 && !ft2.invalid && ft2.rows[0].type==0x61 && ft2.rows[0].length==36 &&
           !memcmp(ft2.rows[0].body,test_label,36));
}
static void ft2_test_second(void)
{
    __typeof__(ft2) first=ft2;
    ft2_emit(0x62,test_up,34);
    assert(ft2.invalid==2);
    ft2=first;
    ft2_emit(0x62,test_up,35);
    assert(ft2.seen==3 && !ft2.invalid && ft2.rows[1].type==0x62 && ft2.rows[1].length==35 &&
           !memcmp(ft2.rows[1].body,test_up,35) && !ft2.rows[1].body[35]);
    __typeof__(ft2) both=ft2;
    ft2_emit(0x62,test_label,36);
    assert(ft2.invalid==2 && !memcmp(ft2.rows,both.rows,sizeof(ft2.rows)));
    ft2=both;
}
#endif
static unsigned label_requests;
uint32_t sle_iso_start_member_label_delivery(uint8_t type,uint8_t set,uint8_t count,const native_group_member *member)
{
    assert(type==0 && set==8 && count==1 && member->parent==1 && member->id==0);
    assert(!member_requests);
    ++label_requests;
#ifdef HI3372_FT2_PILOT
    if(member_case==MEMBER_FIXTURE_OK)ft2_test_first();
#endif
    if (member_case!=MEMBER_FIXTURE_NO_LABEL) {
        uint8_t info[]={member_case==MEMBER_FIXTURE_FOREIGN_LABEL?2:1,0,0};
        uint8_t params=0;
        callbacks->label_report(set,type,info,member_case==MEMBER_FIXTURE_NO_LABEL_INFO?NULL:&params,
                                member_case==MEMBER_FIXTURE_BAD_LABEL?0x0b:0);
    }
    return 0;
}
#endif
#if defined(HI3372_TRACE_MEMBER_HCI) && !defined(HI3372_NATIVE_STANDARD_CREATE)
static void member_command_boundaries(void)
{
    unsigned offset=member_trace.used;
    uint8_t secret_body[27];
    memset(secret_body,0xa7,sizeof(secret_body)); /* synthetic marker, never retained */
    uint8_t frame[32]={0xa1,0x28,0x1c,27,0};
    memcpy(frame+5,secret_body,sizeof(secret_body));
    uint8_t node_header[28]={[4]=0x28,[5]=0x9c};
    __wrap_gle_hci_cmd_send_proc(node_header,secret_body,sizeof(secret_body),0);
    assert(__wrap_hci_data_send(frame,sizeof(frame))==0);
    uint8_t raw[]={1,0,4,0,0x28,0x1c,1,0x0b};
    native_event_message event={.begin=raw,.end=raw+sizeof(raw)};
    __wrap_hci_tl_gle_recv_event_proc(1,2,&event);
    __wrap_gle_hci_command_remove(node_header,secret_body,sizeof(secret_body),0x0b);
    assert(member_trace.used==offset+5 && member_trace.entries[offset+3].detail==0x0b0001);
    for (unsigned i=offset;i<member_trace.used;++i) {
        assert(!member_trace.entries[i].captured);
        assert(!memcmp(member_trace.entries[i].prefix,(uint8_t[8]){0},8));
    }
    uint8_t create[]={0xa1,0x12,0x28,7,0,8,0,1,5,1,1,0};
    assert(!__wrap_hci_data_send(create,sizeof(create)));
    assert(member_trace.entries[offset+5].captured==7 &&
           !memcmp(member_trace.entries[offset+5].prefix,create+5,7));
}
#endif

static void member_bound(uint8_t set,uint8_t type)
{
    node[17]=6;
    node[20]=1;
    node[21]=0;
    uint8_t info[]={member_case==MEMBER_FIXTURE_FOREIGN?2:1,0,0};
    callbacks->state_changed(set,type,info,MEMBER_UP,0);
}

#ifdef HI3372_NATIVE_STANDARD_CREATE
void *pack_hci_gle_par(uint32_t opcode,uint8_t owner_class)
{
    assert(opcode==0x0062a803 && owner_class==0x55);
    static uint8_t header[32]={[4]=0x03,[5]=0xa8,[6]=0x62,[24]=8};
    return header;
}

void gle_hci_cmd_send_proc(void *command,const uint8_t *body,uint16_t length,uint32_t owner)
{
    __wrap_gle_hci_cmd_send_proc(command,body,length,owner);
}
#else
uint32_t sle_iso_create_member_connection(uint8_t type,uint8_t set,uint8_t count,
                                         const native_group_member *member,uint8_t group_mode)
{
    assert(type==0 && set==8 && count==1 && member->parent==1 && member->id==0 && group_mode==0);
    ++member_requests;
#ifdef HI3372_FT2_PILOT
    if(member_case==MEMBER_FIXTURE_OK)ft2_test_second();
#endif
#ifdef HI3372_TRACE_MEMBER_HCI
    member_command_boundaries();
#endif
    member_bound(set,type);
    return 0;
}
#endif

#ifdef HI3372_NATIVE_HOST_SDU
enum { PATH_OK, PATH_API_REJECT, PATH_STATUS_REJECT, PATH_WRONG_HANDLE, PATH_MISSING,
       PATH_ANONYMOUS, PATH_DUPLICATE, PATH_LATE, PATH_BAD_WIRE, PATH_DROP_REMOVE, PATH_WRONG_DIR,
       PATH_DOWN_BEFORE, PATH_DOWN_AFTER_RX, PATH_DOWN_AFTER_TX, PATH_DOWN_BAD_STATUS,
       PATH_DOWN_OLD_ID, PATH_DOWN_BAD_COMPLETION, PATH_DOWN_STALE, PATH_DOWN_REUSED,
       PATH_DOWN_DELAYED, PATH_DOWN_LIVE_ROW, PATH_DOWN_ON_SETUP,
       PATH_LOST_PARENT, PATH_LOST_MEMBER };
static unsigned path_mode, path_requests;

uint32_t sle_iso_get_link_hdl(uint8_t type,uint8_t set,const struct hi3372_pcm_member *id,
                              uint16_t *group,uint16_t *member)
{
    assert(!type && set==8 && !id->member && id->connection==1);
    *group=read16(node+4);
    *member=read16(node+18)+(path_mode==PATH_WRONG_HANDLE);
    return 0;
}

static void path_down(void)
{
    callbacks->state_changed(8,0,(uint8_t[]){1,0,0},MEMBER_DOWN,0x10);
    if(path_mode==PATH_DOWN_LIVE_ROW)return;
    node[17]=0;
    node[20]=node[21]=0xff;
    if(path_mode==PATH_DOWN_REUSED)node[18]=6;
    if(path_mode==PATH_DOWN_STALE)++member_receipt.generation;
}

static uint32_t fixture_path(bool remove,uint8_t type,uint8_t set,const struct hi3372_pcm_member *id,uint8_t dir)
{
    assert(dir<2 && type==0 && set==8 && id && !id->member && id->connection==1);
    assert(callbacks->path_set && callbacks->path_removed);
    ++path_requests;
    if(!remove && dir==1 && path_mode==PATH_API_REJECT)return 3;
    const uint8_t opcode=remove?14:13;
    uint8_t wire[18]={0xa1,opcode,0x28,remove?3:13,0,5,1,dir};
    if(path_mode==PATH_BAD_WIRE && !remove)wire[8]=1;
    assert(!__wrap_hci_data_send(wire,5+wire[3]));
    if((remove && path_mode==PATH_DROP_REMOVE) || (!remove && path_mode==PATH_MISSING))return 0;
    uint8_t status=!remove && (path_mode==PATH_ANONYMOUS || (path_mode==PATH_STATUS_REJECT && dir==1)) ? 0x0b : 0;
    if(remove && path_mode==PATH_DOWN_BAD_STATUS)status=0x0c;
    uint8_t raw[]={2,0,6,0,opcode,0x28,1,status,5,1};
    if(remove && path_mode==PATH_DOWN_BAD_COMPLETION)raw[8]=6;
    native_event_message event={.begin=raw,.end=raw+sizeof(raw)};
    __wrap_hci_tl_gle_recv_event_proc(1,2,&event);
    uint8_t identity[]={1,0,0};
    if(remove) {
        if(path_mode==PATH_DOWN_OLD_ID)identity[0]=2;
        if(path_mode==PATH_DOWN_DELAYED)return 0;
        if(path_mode==PATH_DOWN_BEFORE)path_down();
        callbacks->path_removed(set,type,identity,dir,status);
        if((path_mode>=PATH_DOWN_AFTER_RX && path_mode<PATH_DOWN_ON_SETUP) &&
           ((path_mode==PATH_DOWN_AFTER_TX)==(dir==HI3372_PCM_TX)))path_down();
    } else {
        if(path_mode==PATH_LATE)return 0;
        callbacks->path_set(set,type,path_mode==PATH_ANONYMOUS?NULL:identity,
                            path_mode==PATH_WRONG_DIR?1-dir:dir,status);
        if(path_mode==PATH_DOWN_ON_SETUP)path_down();
        if(path_mode==PATH_DUPLICATE)callbacks->path_set(set,type,identity,dir,status);
    }
    return 0;
}

uint32_t sle_iso_set_data_path(uint8_t type,uint8_t set,const struct hi3372_pcm_member *id,
                               const struct native_path_config *cfg)
{
    assert(!cfg->path_id && !cfg->format && !cfg->company && !cfg->vendor &&
           !cfg->delay_us && !cfg->config_bytes && !cfg->config);
    return fixture_path(false,type,set,id,cfg->direction);
}
uint32_t sle_iso_remove_data_path(uint8_t type,uint8_t set,const struct hi3372_pcm_member *id,uint8_t direction)
{
    return fixture_path(true,type,set,id,direction);
}

#ifdef HI3372_NATIVE_MEDIA
static bool authorized,media_irq;
static const char *handoff_case;
static bool cancel_during_handoff;
static bool fault_closed,fault_quiet;
static unsigned loss_removes;
static const char *loss_mode;
static const char *series_case;
#ifdef HI3372_TRACE_TX_DISPATCH
static uint32_t terminal_source[TX_PROBE_WORDS];
static bool terminal_case;
#ifdef HI3372_MEDIA_RESTART
static const char *restart_case;
/* Test coordinates are 0..599, independent of both SDK PSNs and padded masks. */
static uint16_t second_base=300;
static uint16_t restart_psn(unsigned frame)
{
    assert(frame<600);
    return frame<300?frame:second_base+(frame-300);
}
static uint32_t restart_accepted;
static bool corrupt_middle,inspect_loan;
static unsigned active_checks;
static bool restart_gate(void);
#endif
bool hi3372_local_fault_tx_matches_locked(const hi3372_local_tx_mask *bits)
{
    return terminal_case && bits && !memcmp(terminal_source,bits,sizeof(terminal_source));
}
#endif
bool hi3372_configure_fault_closed_locked(uint32_t gen,uint16_t conn)
{ return fault_closed && gen==7 && conn==1; }
bool hi3372_local_fault_quiet_locked(uint32_t gen,uint16_t conn,uint16_t member,
    uint32_t *accepted,uint32_t *initial_credit)
{
    if(!fault_quiet || gen!=7 || conn!=1 || member!=0x105)return false;
    *accepted=series_case?13:3;
#ifdef HI3372_TRACE_TX_DISPATCH
    if(terminal_case)*accepted=12;
#ifdef HI3372_MEDIA_RESTART
    if(restart_case)*accepted=restart_accepted;
#endif
#endif
    *initial_credit=16;
    return true;
}
static uint8_t icb_credit;
uint8_t gle_tx_icb_data_num_get(void) { return icb_credit; }
bool hi3372_control_authorized_locked(uint32_t gen,uint16_t conn)
{ return authorized && gen==7 && conn==1; }
uint64_t hi3372_media_now_us(void) { return 100001; }
int osal_in_interrupt(void) { return media_irq; }

enum completion_case { NO_COMPLETIONS, VALID_COMPLETIONS, INVALID_COMPLETIONS };
static enum completion_case completion_case;
enum completion_action { NO_EVENT, NO_CHANGE, APPLY_COUNT, CREDIT_ONLY, LOSE_ROW, REPLACE_GENERATION,
                         DOWN_THEN_APPLY, REENTER_COUNT };
static enum completion_action completion_action;
enum tail_case { NO_TAIL, NORMAL_TAIL, DOWN_BEFORE_TAIL, DOWN_INSIDE_TAIL, PARENT_LOST_TAIL,
                 REUSED_TAIL, REBOUND_TAIL, REPUBLISHED_TAIL, MISSING_TAIL, IRQ_TAIL, DUPLICATE_TAIL,
                 NO_DELTA_TAIL, STALE_TAIL, SATURATED_TAIL };
static enum tail_case tail_case;

/* Local 0x2811 row is cleared before the ISO notification in CLOCK's ELF. */
static void clear_then_down(void)
{
    node[17]=0;
    node[20]=node[21]=0xff;
    callbacks->state_changed(8,0,(uint8_t[]){1,0,0},MEMBER_DOWN,0x10);
}

static bool drained(uint16_t handle,uint32_t accepted,uint32_t initial)
{
    uint32_t observed=UINT32_MAX;
    unsigned k=osal_irq_lock();
    bool ok=hi3372_peer_media_drained_locked(7,1,handle,accepted,initial,&observed);
    osal_irq_restore(k);
    assert(observed==icb_credit);
    return ok;
}

static void completed_event(uint16_t,uint8_t,unsigned,enum completion_action);
static void fixture_completed(native_event_message *message)
{
    uint8_t count=message->end-message->begin==7?message->begin[6]:0;
    /* The original receiver frees both objects before dispatch. */
    free((void *)message->begin);
    free(message);
    if(completion_action==REENTER_COUNT) {
        completed_event(0x105,1,7,APPLY_COUNT);
        completion_action=APPLY_COUNT;
    }
    if(completion_action==DOWN_THEN_APPLY)clear_then_down();
    if(completion_action==APPLY_COUNT || completion_action==DOWN_THEN_APPLY) {
        if(count>node[6])count=node[6];
        node[6]-=count;
        icb_credit+=count;
    } else if(completion_action==CREDIT_ONLY)++icb_credit;
    else if(completion_action==LOSE_ROW)live=false;
    else if(completion_action==REPLACE_GENERATION)++member_receipt.generation;
    if(completion_case==VALID_COMPLETIONS && !node[6]) {
        /* The original FSM has restored global credit but not yet returned. */
        assert(icb_credit==8 && !drained(0x105,3,8));
    }
#ifdef HI3372_MEDIA_RESTART
    if(inspect_loan) {
        assert(!restart_gate() && !restart_first.accepted);
        active_checks|=1;
    }
#endif
    completion_action=NO_EVENT;
}

static void completed_event(uint16_t handle,uint8_t count,unsigned bytes,enum completion_action action)
{
    uint8_t raw[]={9,0,3,0,(uint8_t)handle,(uint8_t)(handle>>8),count,0};
    assert(bytes<=sizeof(raw));
    uint8_t *data=malloc(bytes);
    native_event_message *event=malloc(sizeof(*event));
    assert(data && event);
    memcpy(data,raw,bytes);
    *event=(native_event_message){.begin=data,.end=data+bytes};
    unsigned before=ingress_calls;
    completion_action=action;
    __wrap_hci_tl_gle_recv_event_proc(1,2,event);
    assert(ingress_calls==before+(action==REENTER_COUNT?2u:1u) && completion_action==NO_EVENT);
}

/* SED_STAMP-shaped fixture. Only one group retirement attempt per case.
 * The intermediate snapshots are synthetic, not reconstructed hardware data. */
static void exercise_late_series(uint16_t handle)
{
    bool batched=!strcmp(series_case,"batched");
    bool ok=!strcmp(series_case,"ok") || batched;
    bool gap=!strcmp(series_case,"gap"), row=!strcmp(series_case,"row");
    bool nested=!strcmp(series_case,"nested"), missing=!strcmp(series_case,"missing");
    bool over=!strcmp(series_case,"over"), delta=!strcmp(series_case,"delta");
    assert(ok || gap || row || nested || missing || over || delta);
    authorized=true;
    node[6]=13;icb_credit=3;
    completed_event(handle,2,7,APPLY_COUNT);
    clear_then_down();
    assert(credit_tail.down.order==3 && credit_tail.down.pending==11 && credit_tail.down.credit==5);
    authorized=false;
    if(batched) {
        completed_event(handle,3,7,APPLY_COUNT);
        completed_event(handle,8,7,APPLY_COUNT);
    } else for(unsigned i=0;i<11;++i) {
        if(i==4 && missing)continue;
        if(i==4 && gap)--icb_credit;
        if(i==4 && row)node[18]^=1;
        enum completion_action action=APPLY_COUNT;
        if(i==4 && nested)action=REENTER_COUNT;
        if(i==4 && delta)action=NO_CHANGE;
        completed_event(handle,i==10 && over?2:1,7,action);
        if(i==4 && gap)++icb_credit;
        if(i==4 && row)node[18]^=1;
        if(i==4 && delta) { --node[6];++icb_credit; }
        if(i==4 && nested)++i;
    }
    assert(!drained(handle,13,16) && !paths.retired && !loss_removes);
    unsigned late_events=batched?2u:(missing?10u:11u);
    assert(media_completions.paired==1 && media_completions.applied==2 &&
           media_completions.conflict==late_events);
    if(!missing && !over) {
        assert(!node[6] && icb_credit==16 && media_completions.raw_total==13 &&
               media_completions.member_events==1+late_events && media_completions.returns==1+late_events);
        if(!ok)assert(lost_tail.first_bad==6 && lost_tail.checked==4);
    }
    if(ok)assert(!lost_tail.first_bad && lost_tail.checked==late_events && lost_tail.returned==11 &&
                 credit_tail.before.order==2+2*late_events && credit_tail.after.order==3+2*late_events);
    assert(hi3372_peer_media_cancel_lost_locked(7,1,true));
    fault_closed=fault_quiet=true;
    assert(!hi3372_peer_iso_group_retire(7,1));
    assert(loss_removes==(unsigned)ok && live!=ok && !host_retires &&
           record.phase==(ok?GROUP_REMOVED_AFTER_LOSS:GROUP_PROGRAMMED));
    assert(!paths.retired && !member_receipt.host_clear && !paths.operations[2].submitted &&
           !paths.operations[3].submitted && !hi3372_peer_iso_group_reserve(8,2));
}

static void exercise_credit_tail(uint16_t handle)
{
    const typeof(credit_tail) *t=&credit_tail;
    assert(t->magic==0x54434350 && t->version==1 && t->size==172 && t->generation==7 &&
           t->conn==1 && t->set==8 && !t->slot && t->member_handle==handle && t->group_handle==0x99);
    authorized=true;
    node[6]=3;
    icb_credit=13;
    completed_event(handle,2,7,APPLY_COUNT);
    assert(t->before.order==1 && t->after.order==2 && !t->down.order && !t->conflict);
    assert(t->before.flags==(TAIL_OWNER|TAIL_AUTH|TAIL_LIVE|TAIL_ROW|TAIL_LINKED));
    assert(t->before.pending==3 && t->before.credit==13 &&
           t->after.pending==1 && t->after.credit==15);
    enum completion_action action=APPLY_COUNT;
    switch(tail_case) {
        case NORMAL_TAIL:break;
        case DOWN_INSIDE_TAIL:action=DOWN_THEN_APPLY;break;
        case PARENT_LOST_TAIL:authorized=false;break;
        case IRQ_TAIL:media_irq=true;break;
        case MISSING_TAIL:action=LOSE_ROW;break;
        case STALE_TAIL:action=REPLACE_GENERATION;break;
        case SATURATED_TAIL:tail_order=UINT32_MAX-1;break;
        case REPUBLISHED_TAIL:
            assert(__wrap_gle_dm_iso_update_group_info(node,0x99,1,&handle));
            break;
        default:
            clear_then_down();
            assert(!hi3372_peer_media_live_locked(7,1,8,0,handle));
            if(tail_case==REUSED_TAIL)node[18]++;
            if(tail_case==REBOUND_TAIL) { node[17]=6;node[20]=1;node[21]=0; }
            if(tail_case==DUPLICATE_TAIL)clear_then_down();
            if(tail_case==NO_DELTA_TAIL)action=NO_CHANGE;
            if(tail_case==DOWN_BEFORE_TAIL)
                assert(hi3372_peer_media_cancel_lost_locked(7,1,false));
            break;
    }
    completed_event(handle,1,7,action);
    media_irq=false;
    /* Observation saturation cannot block valid live receipts. */
    assert(drained(handle,3,16)==(tail_case==NORMAL_TAIL || tail_case==SATURATED_TAIL));
    assert(t->ordinal==2 && t->raw_total==3 && t->last_count==1);
    assert(t->before.member_events==2 && t->after.member_events==2 &&
           t->before.returns==1 && t->after.returns==2 &&
           t->before.raw_total==3 && t->after.raw_total==3);
    const credit_point *b=&t->before,*a=&t->after,*d=&t->down;
    if(tail_case==NORMAL_TAIL) {
        clear_then_down();
        assert(!drained(handle,3,16));
        assert(media_completions.applied==3 && !media_completions.conflict);
        assert(b->order==3 && a->order==4 && d->order==5 && d->returns==2);
        assert(!d->pending && d->credit==16 && !t->conflict && d->flags&TAIL_CLEARED);
    } else if(tail_case==DOWN_BEFORE_TAIL || tail_case==DOWN_INSIDE_TAIL ||
              tail_case==NO_DELTA_TAIL) {
        bool inside=tail_case==DOWN_INSIDE_TAIL;
        assert(!t->conflict && t->down_count==1 && t->down_reason==0x10);
        assert(b->order==(inside?3u:4u) && d->order==(inside?4u:3u) && a->order==5);
        assert(d->member_events==(inside?2u:1u) && d->returns==1 && d->raw_total==(inside?3u:2u));
        assert(d->pending==1 && d->credit==15 && d->row_conn==UINT16_MAX && !d->row_state);
        assert(d->flags==(TAIL_DOWN|TAIL_OWNER|TAIL_AUTH|TAIL_ROW|TAIL_CLEARED));
        assert(b->flags&(inside?TAIL_LIVE:TAIL_CLEARED));
        assert(b->pending==1 && b->credit==15 && (a->flags&TAIL_CLEARED));
        assert(((a->flags&TAIL_CANCELLED)!=0)==(tail_case==DOWN_BEFORE_TAIL));
        assert(a->pending==(action==NO_CHANGE) && a->credit==(action==NO_CHANGE?15u:16u));
        assert(media_completions.conflict==1 && media_completions.applied==2 &&
               media_completions.last.flags==(inside?1u:0u));
    } else if(tail_case==PARENT_LOST_TAIL) {
        assert(!d->order && !t->conflict && media_completions.conflict==1);
        assert(b->flags==(TAIL_OWNER|TAIL_ROW|TAIL_LINKED) && a->flags==b->flags);
        assert(b->pending==1 && !a->pending && b->credit==15 && a->credit==16);
    } else if(tail_case==IRQ_TAIL) {
        assert(b->flags==TAIL_IRQ && a->flags==TAIL_IRQ && !a->credit && !b->pending);
    } else if(tail_case==MISSING_TAIL) {
        assert(b->flags&TAIL_LIVE && (a->flags&TAIL_MISSING) && !a->credit);
        live=true;
        completed_event(handle,1,7,NO_CHANGE);
        assert(t->conflict && (a->flags&TAIL_CONFLICT) && !a->credit);
    } else if(tail_case==SATURATED_TAIL) {
        assert(t->saturated && a->order==UINT32_MAX && b->order==UINT32_MAX);
    } else {
        assert(t->conflict && (a->flags&TAIL_CONFLICT) && !a->credit && !a->pending);
        if(tail_case==DUPLICATE_TAIL)assert(t->down_count==2 && d->order==3);
        if(tail_case==STALE_TAIL)assert(b->flags&TAIL_LIVE);
    }
    assert(!paths.retired && !paths.operations[2].submitted && !paths.operations[3].submitted &&
           !member_receipt.host_clear && !host_retires);
}

static void exercise_drain_gate(uint16_t handle)
{
    typeof(media_completions) *r=&media_completions;
    uint32_t observed;
    assert(!node[6] && icb_credit==8 && drained(handle,3,8));
    assert(!hi3372_peer_media_drained_locked(6,1,handle,3,8,&observed));
    assert(!hi3372_peer_media_drained_locked(7,2,handle,3,8,&observed));
    assert(!hi3372_peer_media_drained_locked(7,1,handle,3,8,NULL));
    assert(!drained(handle+1,3,8) && !drained(handle,4,8) && !drained(handle,2,8));
    assert(!drained(handle,3,7));
    authorized=false;
    assert(!drained(handle,3,8));
    authorized=true;
    live=false;
    assert(!drained(handle,3,8));
    live=true;
    node[6]=1;
    assert(!drained(handle,3,8));
    node[6]=0;
    uint32_t *fields[]={&r->missing,&r->conflict,&r->clamped,&r->malformed,&r->saturated,
        &r->delta_error,&r->irq,&r->zero,&r->member_events,&r->returns,&r->paired,
        &r->raw_total,&r->applied,&r->last.after_pending,&r->last.flags,&r->last.applied};
    for(unsigned i=0;i<sizeof(fields)/sizeof(*fields);++i) {
        *fields[i]^=1;
        assert(!drained(handle,3,8));
        *fields[i]^=1;
    }
    assert(drained(handle,3,8));
}

/* Real group owner and wrapped Host completions, simulated AS/CM gates.
 * Every rejected snapshot must leave the group untouched. */
static void exercise_loss(void)
{
    assert(live && !host_retires && !record.removes && !loss_removes);
    if(!host_path[0].cancelled)assert(hi3372_peer_media_cancel_lost_locked(7,1,false));
    authorized=false;
    assert(!hi3372_peer_iso_group_retire(7,1) && live);
    fault_closed=true;
    assert(!hi3372_peer_iso_group_retire(7,1) && live);
    fault_quiet=true;
    assert(!hi3372_peer_iso_group_retire(8,1) && !hi3372_peer_iso_group_retire(7,2));
    authorized=true;
    assert(!hi3372_peer_iso_group_retire(7,1) && live);
    authorized=false;
    media_irq=true;
    assert(!hi3372_peer_iso_group_retire(7,1) && live);
    media_irq=false;
    assert(lost_group_quiet_locked(7,1));
    uint32_t *required[]={&paths.pending,&paths.operations[2].submitted,&paths.operations[3].submitted,
        &paths.conflicts,&controller.remove_len,&controller.remove_done,&member_receipt.down,
        &member_receipt.host_clear,&credit_tail.down.order,&credit_tail.conflict,&credit_tail.saturated,
        &media_completions.conflict,&media_completions.returns,&media_completions.raw_total,
        &media_completions.applied,&media_completions.paired,&media_completions.malformed,
        &media_completions.saturated,&media_completions.irq,&media_completions.last_count};
    for(unsigned i=0;i<sizeof(required)/sizeof(*required);++i) {
        *required[i]^=1;
        assert(!hi3372_peer_iso_group_retire(7,1) && live && !loss_removes);
        *required[i]^=1;
    }
    node[6]=1;
    assert(!hi3372_peer_iso_group_retire(7,1) && live);
    node[6]=0;
    --icb_credit;
    assert(!hi3372_peer_iso_group_retire(7,1) && live);
    ++icb_credit;
    node[18]^=1;
    assert(!hi3372_peer_iso_group_retire(7,1) && live);
    node[18]^=1;
    if(tail_case==DOWN_BEFORE_TAIL) {
        credit_tail.before.credit=16;
        assert(!hi3372_peer_iso_group_retire(7,1) && live);
        credit_tail.before.credit=15;
    }
    assert(lost_group_quiet_locked(7,1) && !loss_removes);
    assert(!hi3372_peer_iso_group_retire(7,1));
    bool removed=!strcmp(loss_mode,"late") || !strcmp(loss_mode,"drained");
    assert(record.phase==(removed?GROUP_REMOVED_AFTER_LOSS:GROUP_FAULT));
    assert(loss_removes==1 && !host_retires && !paths.retired && !member_receipt.host_clear);
    assert(!paths.operations[2].submitted && !paths.operations[3].submitted && icb_credit==16);
    assert(!hi3372_peer_iso_group_retire(7,1) && loss_removes==1);
    if(!strcmp(loss_mode,"timeout")) {
        callbacks->removed(8,0,0);
        assert(record.phase==GROUP_FAULT && !controller.remove_done && live);
        assert(!hi3372_peer_iso_group_retire(7,1) && loss_removes==1);
    }
    assert(!hi3372_peer_iso_group_reserve(8,2));
}

static void exercise_completions(uint16_t handle)
{
    typeof(media_completions) *r=&media_completions;
    authorized=true;
    assert(r->magic==0x39434350 && r->version==1 && r->size==160 && !r->seen);
    assert(r->generation==7 && r->conn==1 && r->set==8 && !r->slot &&
           r->member_handle==handle && r->group_handle==0x99);
    icb_credit=8;
    assert(drained(handle,0,8) && !drained(handle,1,8));
    node[6]=3;
    icb_credit=5;
    if(completion_case==VALID_COMPLETIONS) {
        completed_event(handle,2,7,APPLY_COUNT);
        completed_event(handle,1,7,APPLY_COUNT);
        assert(!memcmp(r->first_wire,(uint8_t[]){9,0,3,0,5,1,2,0},8));
        assert(r->first.flags==7 && r->first.before_pending==3 && r->first.before_credit==5 &&
               r->first.after_pending==1 && r->first.after_credit==7 && r->first.applied==2);
        assert(r->last.flags==7 && r->last.before_pending==1 && r->last.before_credit==7 &&
               !r->last.after_pending && r->last.after_credit==8 && r->last.applied==1 && r->last_count==1);
        assert(r->seen==2 && r->member_events==2 && r->raw_total==3 && r->returns==2 &&
               r->paired==2 && r->applied==3 && !r->delta_error && !r->conflict && !r->missing);
        exercise_drain_gate(handle);
        return;
    }
    completed_event(handle,1,2,NO_CHANGE);
    completed_event(handle,1,6,NO_CHANGE);
    completed_event(handle,1,8,NO_CHANGE);
    completed_event(handle|0x1000,1,7,NO_CHANGE); /* no A4 masking */
    completed_event(r->group_handle,1,7,NO_CHANGE);
    assert(r->seen==5 && r->foreign==1 && r->group_only==1 && r->malformed==3 && !r->member_events);
    completed_event(handle,4,7,APPLY_COUNT);
    assert(r->first.flags==15 && r->clamped==1 && r->raw_total==4 && r->applied==3);
    completed_event(handle,0,7,NO_CHANGE);
    assert(r->zero==1 && r->paired==2 && !r->last.applied);
    node[6]=1;
    completed_event(handle,1,7,CREDIT_ONLY);
    assert(r->delta_error==1 && r->last.flags==3 && !r->last.applied);
    completed_event(handle,1,7,LOSE_ROW);
    assert(r->missing==1 && r->last.flags==1);
    live=true;
    completed_event(handle,1,7,REPLACE_GENERATION);
    assert(r->conflict==1 && r->last.flags==1);
    completed_event(handle,1,7,NO_CHANGE);
    assert(r->conflict==2 && !r->last.flags);
    --member_receipt.generation;
    ++node[4];
    completed_event(handle,1,7,NO_CHANGE);
    assert(r->conflict==3 && !r->last.flags);
    --node[4];
    media_irq=true;
    completed_event(handle,1,7,NO_CHANGE);
    media_irq=false;
    assert(r->irq==1 && r->missing==2 && r->last.flags==16);
    assert(r->member_events==8 && r->returns==8 && r->paired==2 && r->applied==3);
    r->raw_total=UINT32_MAX-1;
    completed_event(handle,2,7,NO_CHANGE);
    assert(r->saturated && r->raw_total==UINT32_MAX && r->first.applied==3);
    node[6]=0;
}

static void exercise_lost_gate(uint16_t handle)
{
    authorized=true;
    const struct hi3372_pcm_path *tx=hi3372_peer_iso_borrow(7,1,8,0,handle,HI3372_PCM_TX);
    const struct hi3372_pcm_path *rx=hi3372_peer_iso_borrow(7,1,8,0,handle,HI3372_PCM_RX);
    assert(tx && rx && !hi3372_peer_media_cancel_lost_locked(7,1,false));
    assert(!hi3372_peer_media_cancel_lost_locked(7,1,true)); /* authenticated parent still current */
    bool parent_down=path_mode==PATH_LOST_PARENT;
    if(parent_down) {
        authorized=false;
        assert(!hi3372_peer_media_cancel_lost_locked(7,1,false)); /* auth loss alone */
    } else path_down();
    assert(!hi3372_peer_media_cancel_lost_locked(6,1,parent_down));
    assert(!hi3372_peer_media_cancel_lost_locked(7,2,parent_down));
    media_irq=true;
    assert(!hi3372_peer_media_cancel_lost_locked(7,1,parent_down));
    media_irq=false;
    paths.pending=3;
    assert(!hi3372_peer_media_cancel_lost_locked(7,1,parent_down));
    paths.pending=0;
    paths.conflicts=1;
    assert(!hi3372_peer_media_cancel_lost_locked(7,1,parent_down));
    paths.conflicts=0;
    ++member_receipt.generation;
    assert(!hi3372_peer_media_cancel_lost_locked(7,1,parent_down));
    --member_receipt.generation;
    ++member_receipt.id;
    assert(!hi3372_peer_media_cancel_lost_locked(7,1,parent_down));
    --member_receipt.id;
    ++host_path[1].link.group;
    assert(!hi3372_peer_media_cancel_lost_locked(7,1,parent_down));
    --host_path[1].link.group;
    ++host_path[1].member_handle;
    assert(!hi3372_peer_media_cancel_lost_locked(7,1,parent_down));
    --host_path[1].member_handle;
    assert(!tx->cancelled && !rx->cancelled);
    assert(hi3372_peer_media_cancel_lost_locked(7,1,parent_down));
    assert(tx->cancelled && rx->cancelled && tx->state==HI3372_PATH_READY && rx->state==HI3372_PATH_READY);
    assert(!hi3372_peer_media_live_locked(7,1,8,0,handle));
    assert(!hi3372_pcm_path_current(tx,7,HI3372_PCM_TX) && !hi3372_pcm_path_current(rx,7,HI3372_PCM_RX));
    assert(!hi3372_peer_iso_borrow(7,1,8,0,handle,HI3372_PCM_TX));
    assert(!hi3372_peer_iso_borrow(7,1,8,0,handle,HI3372_PCM_RX));
    assert(path_requests==2 && paths.ready && !paths.retired && !paths.pending && !member_receipt.host_clear);
    callbacks->path_removed(8,0,(uint8_t[]){1,0,0},1,0); /* unsolicited late callback */
    assert(paths.conflicts==1 && !paths.retired && !paths.operations[3].matched);
    assert(!hi3372_peer_iso_member_retire(7,1) && !hi3372_peer_iso_group_retire(7,1));
}

static void make_ramp(uint8_t *p,uint16_t psn)
{
    p[5]=(uint8_t)psn;
    p[6]=(uint8_t)(psn>>8);
    for(unsigned i=0;i<160;++i) {
        unsigned value=0x1001+psn*160u+i;
#ifdef HI3372_MEDIA_RESTART
        if(psn>=second_base)value=0x1005+(psn-second_base)*160u+i;
        if(psn==second_base && corrupt_middle && i==79)value^=1u;
#endif
        p[9+2*i]=(uint8_t)value;
        p[10+2*i]=(uint8_t)(value>>8);
    }
}

#ifdef HI3372_TRACE_TX_DISPATCH
static const char *dispatch_case;
static unsigned host_visits,hci_visits;
static bool dispatch_skip,dispatch_send,complete_inside_a4;
static int expected_event;

/* The real SDK uses two tasks/messages. This fixture dispatches synchronously
 * but destroys the buffer before the callback returns, including refusal. */
void __real_gle_hci_internal_imb_data_send(void *instance,uint8_t event,void *data)
{
    assert(instance==node && event==expected_event);
    ++hci_visits;
    if(dispatch_send) {
        uint8_t a4[329]={0xa4,(uint8_t)paths.handle,(uint8_t)(paths.handle>>8),68,1,0,0,64,1};
        uint16_t psn=read16((uint8_t *)data+22);
        unsigned rc=0;
#ifdef HI3372_RESTART_SLOTS
        if(restart_case && psn>=second_base && !strcmp(restart_case,"cross"))++psn;
        if(path_mode==PATH_DROP_REMOVE)rc=19;
#endif
        make_ramp(a4,psn);
        assert(__wrap_hci_data_send(a4,sizeof(a4))==rc);
#ifdef HI3372_MEDIA_RESTART
        if(inspect_loan) {
            assert(handoff.returned_count==1 && !restart_gate() && !restart_first.accepted);
            active_checks|=4;
        }
#endif
    }
    free(data);
}

void __real_gle_iso_send_data_handle(void *instance,uint8_t event,void *data)
{
    assert(instance==node && event==expected_event);
    ++host_visits;
    if(dispatch_skip)free(data);
    else __wrap_gle_hci_internal_imb_data_send(instance,event,data);
}

static void visit_tx(uint16_t psn,unsigned fault)
{
    uint8_t *d=calloc(1,fault==1?4:346);
    assert(d);
    d[0]=86;d[1]=1;d[2]=fault==1?12:13;
    if(fault!=1) {
        d[17]=fault==2?9:8;d[20]=1;
        d[22]=(uint8_t)psn;d[23]=(uint8_t)(psn>>8);
        d[24]=fault==3?63:64;d[25]=1;
    }
    expected_event=fault==4?2:1;
    __wrap_gle_iso_send_data_handle(node,expected_event,d);
}

#ifdef HI3372_MEDIA_RESTART
/* The actual AS owner is a separate test unit. Here it freezes the two
 * source masks, with a fresh 300-bit index space for each START. */
static void restart_source(unsigned psn)
{
    unsigned w=psn/300,i=psn%300;
    assert(w<2 && !(terminal_source[10*w+i/32]&(1u<<(i%32))));
    terminal_source[10*w+i/32]|=1u<<(i%32);
    ++restart_accepted;
}

static void restart_visit(unsigned psn)
{
    restart_source(psn);
    visit_tx(restart_psn(psn),0);
    assert(icb_credit && node[6]<16);
    --icb_credit;
    ++node[6];
}

static void restart_window(unsigned base,bool sparse)
{
    for(unsigned i=0;i<300;++i) {
        if(sparse && i!=0 && i!=31 && i!=32 && i!=288 && i!=299)continue;
        restart_visit(base+i);
        if(node[6]==8 || i==299 || !strcmp(restart_case,"late-return"))
            completed_event(paths.handle,node[6],7,APPLY_COUNT);
    }
    assert(!node[6] && icb_credit==16 && media_completions.raw_total==restart_accepted &&
           media_completions.applied==restart_accepted && drained(paths.handle,restart_accepted,16));
}

static bool restart_gate(void)
{
    return hi3372_peer_media_restart_locked(7,1,paths.handle,restart_accepted,16);
}

#ifdef HI3372_RESTART_SLOTS
/* Check all 16-bit wire values, including the unbound interval between
 * restart and the source clock's single freeze. Never index rejected IDs. */
static void slot_geometry(unsigned base,unsigned pos)
{
    for(unsigned n=0;n<=UINT16_MAX;++n) {
        bool ok=base!=UINT16_MAX && n>=base && n-base<300;
        assert(probe_invalid(n)==!ok);
        if(ok)assert(probe_position(n)==pos+(n-base));
    }
}

static void slot_reject(uint32_t gen,uint16_t conn,uint16_t member,uint16_t base)
{
    const typeof(restart_first) r=restart_first;
    const typeof(dispatch) d=dispatch;
    const typeof(handoff) h=handoff;
    const typeof(media_completions) m=media_completions;
    const typeof(credit_tail) t=credit_tail;
    const typeof(paths) p=paths;
    unsigned pending=node[6],credit=icb_credit,tx=transport_calls,k=osal_irq_lock();
    assert(!hi3372_peer_media_slots_locked(gen,conn,member,base));
    osal_irq_restore(k);
    assert(!memcmp(&r,&restart_first,sizeof(r)) && !memcmp(&d,&dispatch,sizeof(d)) &&
           !memcmp(&h,&handoff,sizeof(h)) && !memcmp(&m,&media_completions,sizeof(m)) &&
           !memcmp(&t,&credit_tail,sizeof(t)) && !memcmp(&p,&paths,sizeof(p)) &&
           transport_calls==tx && node[6]==pending && icb_credit==credit);
}

static void slot_bind(uint16_t member)
{
    slot_geometry(UINT16_MAX,0);
    slot_reject(6,1,member,second_base);
    slot_reject(7,2,member,second_base);
    slot_reject(7,1,member+1,second_base);
    slot_reject(7,1,member,0);
    slot_reject(7,1,member,299);
    slot_reject(7,1,member,UINT16_MAX-299);
    slot_reject(7,1,member,UINT16_MAX);
    media_irq=true;slot_reject(7,1,member,second_base);media_irq=false;
    authorized=false;slot_reject(7,1,member,second_base);authorized=true;
    node[6]=1;slot_reject(7,1,member,second_base);node[6]=0;
    icb_credit=15;slot_reject(7,1,member,second_base);icb_credit=16;
    uint32_t *bad[]={&paths.conflicts,&credit_tail.conflict,&media_completions.returns,
                     &terminal_source[0],&dispatch.returned[0],&handoff.late[0]};
    for(unsigned i=0;i<sizeof(bad)/sizeof(*bad);++i) {
        *bad[i]^=1u;
        slot_reject(7,1,member,second_base);
        *bad[i]^=1u;
    }
    slot_geometry(UINT16_MAX,0);
    unsigned k=osal_irq_lock();
    assert(hi3372_peer_media_slots_locked(7,1,member,second_base));
    osal_irq_restore(k);
    slot_reject(7,1,member,second_base);
    slot_reject(7,1,member,second_base==300?301:300);
    slot_geometry(second_base,320);
}

/* These diagnostic wrappers forward the original calls even on bad
 * input. Only the call counts and malformed counters may advance. */
static void slot_invalid(uint16_t psn)
{
    typeof(dispatch) d=dispatch;
    typeof(handoff) h=handoff;
    ++d.host_calls;++d.hci_calls;d.malformed+=2;
    ++h.seen;++h.malformed;
    unsigned tx=transport_calls;
    visit_tx(psn,0);
    assert(transport_calls==tx+1 && !memcmp(&d,&dispatch,sizeof(d)) &&
           !memcmp(&h,&handoff,sizeof(h)) && !node[6] && icb_credit==16);
}

static bool slot_fault(uint16_t handle,uint32_t first)
{
    bool cross=!strcmp(restart_case,"cross"),err=!strcmp(restart_case,"error");
    if(!strcmp(restart_case,"stale-return")) {
        typeof(handoff) h=handoff;
        ++h.conflict;
        handoff_return(299,19);
        assert(!memcmp(&h,&handoff,sizeof(h)) && !drained(handle,first,16));
        return true;
    }
    if(!strcmp(restart_case,"gap")) {
        const uint16_t bad[]={299,300,second_base-1,second_base+300,UINT16_MAX};
        for(unsigned i=0;i<sizeof(bad)/sizeof(*bad);++i)slot_invalid(bad[i]);
        assert(!drained(handle,first,16));
        return true;
    }
    if(!cross && !err && strcmp(restart_case,"late"))return false;
    if(err)path_mode=PATH_DROP_REMOVE;
    cancel_during_handoff=!cross && !err;
    restart_source(331);
    visit_tx(second_base+31,0);
    uint32_t bit=1u<<31;
    assert(dispatch.host[10]==bit && dispatch.hci[10]==bit && dispatch.returned[10]==bit);
    if(cross) {
        assert(dispatch.missed==1 && dispatch.first_psn==second_base+31u &&
               !handoff.entered[10] && handoff.entered[11]==1 && handoff.ok[11]==1);
    } else {
        assert(!dispatch.missed && handoff.entered[10]==bit);
        assert(handoff.ok[10]==(err?0:bit) && handoff.error[10]==(err?bit:0));
        assert(handoff.first_error_rc==(err?19u:0u) && handoff.late[10]==(err?0:bit));
    }
    assert(!tx_settled_locked(first+1,16,false));
    assert(!drained(handle,first+1,16) && !restart_gate() && !paths.retired);
    return true;
}
#endif

static void restart_loss(bool terminal)
{
    loss_mode="terminal";
    /* The retained-member failure had 389 live returns. Keep the sparse
     * and truncated cases as independent coverage of the same gates. */
    bool late=!strcmp(restart_case,"late-return");
    if(late) {
        for(unsigned i=300;i<390;++i) {
            restart_visit(i);
            if(i<389)completed_event(paths.handle,1,7,APPLY_COUNT);
        }
        assert(node[6]==1 && icb_credit==15 && media_completions.returns==389);
    } else {
        restart_visit(300);restart_visit(331);restart_visit(332);
        completed_event(paths.handle,2,7,APPLY_COUNT);
    }
    clear_then_down();
    authorized=dispatch_send=false;
    if(late) {
        assert(hi3372_peer_media_cancel_lost_locked(7,1,true));
        fault_closed=fault_quiet=true;
        assert(!lost_group_quiet_locked(7,1));
    }
    completed_event(paths.handle,1,7,APPLY_COUNT);
    assert(icb_credit==16 && !node[6] && lost_tail.checked==1 && lost_tail.returned==1);
    if(late) {
        assert(credit_tail.down.order==779 && credit_tail.before.order==780 && credit_tail.after.order==781);
        assert(media_completions.returns==390 && media_completions.applied==389 &&
               media_completions.paired==389 && media_completions.conflict==1);
        fault_closed=false;assert(!lost_group_quiet_locked(7,1));fault_closed=true;
        fault_quiet=false;assert(!lost_group_quiet_locked(7,1));fault_quiet=true;
        node[6]=1;assert(!lost_group_quiet_locked(7,1));node[6]=0;
        lost_tail.checked=0;assert(!lost_group_quiet_locked(7,1));lost_tail.checked=1;
        assert(!loss_removes && live && record.phase==GROUP_PROGRAMMED);
    } else assert(hi3372_peer_media_cancel_lost_locked(7,1,true));
    fault_closed=fault_quiet=true;
    if(terminal) {
        restart_source(599);
        assert(!lost_group_quiet_locked(7,1));
        visit_tx(restart_psn(599),0);
        assert(dispatch.first_psn==restart_psn(599) && dispatch.missed==1 && handoff.entered_count+1==restart_accepted);
#ifndef HI3372_RETIRE_HOST_DROP
        assert(!lost_group_quiet_locked(7,1));
        assert(!hi3372_peer_iso_group_retire(7,1) && !loss_removes && live);
        return;
#endif
    }
    assert(lost_group_quiet_locked(7,1));
    uint32_t *required[]={&terminal_source[0],&terminal_source[10],&dispatch.host[10],&dispatch.returned[19],
        &handoff.ok[10],&handoff.late[10],&media_completions.applied,&restart_accepted};
    for(unsigned i=0;i<sizeof(required)/sizeof(*required);++i) {
        *required[i]^=1u;
        assert(!lost_group_quiet_locked(7,1));
        *required[i]^=1u;
    }
    if(terminal) {
        dispatch.first_psn=299;
        assert(!lost_group_quiet_locked(7,1));
        dispatch.first_psn=restart_psn(599);
#ifdef HI3372_RESTART_SLOTS
        dispatch.first_psn|=1u<<16;
        assert(!lost_group_quiet_locked(7,1));
        dispatch.first_psn=restart_psn(599);
#endif
    }
    assert(lost_group_quiet_locked(7,1));
    assert(!hi3372_peer_iso_group_retire(7,1) && loss_removes==1 && !live);
    assert(record.phase==GROUP_REMOVED_AFTER_LOSS && !paths.retired && !member_receipt.host_clear);
    assert(!hi3372_peer_iso_group_retire(7,1) && loss_removes==1);
}

/* Return true only when the existing normal path/member/group retirement
 * fixture should run. All rejected cases retain their original ownership. */
static bool exercise_restart(uint16_t handle)
{
    assert(sizeof(handoff)==400 && sizeof(dispatch)==336 && TX_PROBE_WORDS==20);
    assert(handoff.version==2 && dispatch.version==2 && !restart_first.accepted);
    terminal_case=authorized=dispatch_send=true;
    icb_credit=16;
    assert(!restart_gate());
#ifdef HI3372_RESTART_SLOTS
    second_base=!strcmp(restart_case,"full")?UINT16_MAX-300:
                !strcmp(restart_case,"sparse")?300:347;
    slot_geometry(0,0);
#endif
    bool full=!strcmp(restart_case,"full") || !strcmp(restart_case,"late-return");
    if(!strcmp(restart_case,"inflight")) {
        restart_source(299);
        inspect_loan=complete_inside_a4=true;
        node[6]=1;icb_credit=15;
        visit_tx(299,0);
        inspect_loan=false;
        assert(active_checks==7 && restart_gate() && restart_first.accepted==1);
#ifdef HI3372_RESTART_SLOTS
        slot_bind(handle);
#endif
        restart_window(300,true);
        assert(first_order.a4[1].psn==second_base);
        return true;
    }
    restart_window(0,!full);
    uint32_t first=restart_accepted;
    assert(first==(full?300u:5u) && first_tx.returned && !first_tx.rc && first_tx.length==329);
    assert(handoff.entered[9]&(1u<<11));
    assert(!hi3372_peer_media_restart_locked(6,1,handle,first,16));
    assert(!hi3372_peer_media_restart_locked(7,2,handle,first,16));
    assert(!hi3372_peer_media_restart_locked(7,1,handle+1,first,16));
    assert(!hi3372_peer_media_restart_locked(7,1,handle,first-1,16));
    assert(!hi3372_peer_media_restart_locked(7,1,handle,first,15));
    media_irq=true;assert(!restart_gate());media_irq=false;
    authorized=false;assert(!restart_gate());authorized=true;
    node[6]=1;assert(!restart_gate());node[6]=0;
    uint32_t *bad[]={&paths.conflicts,&paths.pending,&media_completions.returns,
        &media_completions.applied,&media_completions.missing,&credit_tail.conflict,
        &terminal_source[0],&terminal_source[10],&dispatch.returned[0],&dispatch.hci[0],
        &handoff.entered[0],&handoff.returned_count,&handoff.first_error_rc,&handoff.late[0]};
    for(unsigned i=0;i<sizeof(bad)/sizeof(*bad);++i) {
        *bad[i]^=1u;
        assert(!restart_gate() && !restart_first.accepted && !restart_first.credit);
        *bad[i]^=1u;
    }
#ifdef HI3372_RESTART_SLOTS
    slot_reject(7,1,handle,second_base); /* First credit ledger is settled, STOP gate has not run. */
#endif
    if(!strcmp(restart_case,"future")) {
        visit_tx(second_base,0);
        assert(dispatch.malformed==2 && handoff.malformed==1 && !handoff.entered[10]);
        assert(!restart_gate() && !restart_first.accepted);
        return false;
    }
    if(!strcmp(restart_case,"cancel")) {
        authorized=false;
        assert(hi3372_peer_media_cancel_lost_locked(7,1,true));
        assert(!restart_gate() && !restart_first.accepted && !paths.retired);
        return false;
    }
    const typeof(first_order) order=first_order;
    const typeof(first_tx) a4=first_tx;
    uint32_t events=media_completions.member_events;
    assert(restart_gate() && restart_first.accepted==first && restart_first.credit==16);
    assert(!restart_gate() && paths.ready && !paths.retired && path_requests==2);
    assert(media_completions.member_events==events && media_completions.applied==first);
#ifdef HI3372_RESTART_SLOTS
    if(!strcmp(restart_case,"unbound")) {
        slot_invalid(300);
        slot_invalid(second_base);
        slot_invalid(second_base+299);
        slot_reject(7,1,handle,second_base);
        assert(!drained(handle,first,16));
        return false;
    }
    slot_bind(handle);
    if(slot_fault(handle,first))return false;
#endif
    if(!strcmp(restart_case,"loss") || !strcmp(restart_case,"terminal") ||
       !strcmp(restart_case,"late-return")) {
        restart_loss(!strcmp(restart_case,"terminal"));
        return false;
    }
    if(!strcmp(restart_case,"old") || !strcmp(restart_case,"over")) {
        visit_tx(!strcmp(restart_case,"old")?299:second_base+300,0);
        assert(dispatch.malformed==2 && handoff.malformed==1 && handoff.entered_count==first);
        assert(!drained(handle,first,16));
        return false;
    }
    if(!strcmp(restart_case,"content") || !strcmp(restart_case,"duplicate")) {
        restart_visit(300);
        if(!strcmp(restart_case,"duplicate"))visit_tx(second_base,0);
        completed_event(handle,1,7,APPLY_COUNT);
        assert(handoff.conflict==corrupt_middle && handoff.duplicates==!corrupt_middle);
        assert(!drained(handle,first+1,16) && !restart_gate() && !paths.retired);
        return false;
    }
    assert(full || !strcmp(restart_case,"sparse"));
    restart_window(300,!full);
    assert(restart_accepted==2*first && handoff.entered_count==2*first && handoff.returned_count==2*first);
    assert(handoff.entered[10]&1u && handoff.entered[19]&(1u<<11));
    assert(!memcmp(terminal_source,dispatch.host,sizeof(terminal_source)) &&
           !memcmp(terminal_source,dispatch.hci,sizeof(terminal_source)) &&
           !memcmp(terminal_source,dispatch.returned,sizeof(terminal_source)) &&
           !memcmp(terminal_source,handoff.ok,sizeof(terminal_source)));
    assert(media_completions.member_events==2*events && media_completions.returns==2*events);
    assert(!memcmp(&order,&first_order,sizeof(order)) && !memcmp(&a4,&first_tx,sizeof(a4)));
    assert(!drained(handle,first,16) && !drained(handle,2*first,15));
    assert(!restart_gate() && restart_first.accepted==first);
    /* Keep the popcount and all compared masks equal while moving one bit
     * into the per-window tail padding. It must still fail closed. */
    for(unsigned j=9;j<20;j+=10) {
        uint32_t *m[]={terminal_source,dispatch.host,dispatch.hci,dispatch.returned,handoff.entered,handoff.ok};
        for(unsigned i=0;i<6;++i)m[i][j]^=3u<<11;
        assert(!drained(handle,2*first,16));
        for(unsigned i=0;i<6;++i)m[i][j]^=3u<<11;
    }
    assert(drained(handle,2*first,16));
    return true;
}
#endif

/* Recreate the RX_REJECT ordering using real AS owner checks and HCI
 * wrappers. Controller completions and the SDK's message free are fixtures. */
static void exercise_terminal(void)
{
    const uint16_t handle=paths.handle;
    terminal_case=true;
    loss_mode="terminal";
    terminal_source[0]=0x3ffu|(3u<<29);
    authorized=dispatch_send=true;
    icb_credit=16;
    for(unsigned i=0;i<10;++i)visit_tx(i,0);
    visit_tx(29,0);
    node[6]=11;
    icb_credit=5;
    completed_event(handle,4,7,APPLY_COUNT);
    assert(first_order.event9==23 && first_order.entered_at_event9==11 &&
           first_order.returned_at_event9==11);
    clear_then_down();
    authorized=dispatch_send=false;
    for(unsigned i=0;i<7;++i)completed_event(handle,1,7,APPLY_COUNT);
    assert(icb_credit==16 && !node[6] && lost_tail.checked==7 && lost_tail.returned==7);
    assert(hi3372_peer_media_cancel_lost_locked(7,1,true));
    fault_closed=fault_quiet=true;
    assert(!lost_group_quiet_locked(7,1) && !loss_removes);
    visit_tx(30,0);
    assert(dispatch.missed==1 && dispatch.first_psn==30 && handoff.seen==11);
    assert(!lost_credit_settled_locked(12,16) && lost_credit_settled_locked(11,16));
#ifdef HI3372_RETIRE_HOST_DROP
    assert(lost_group_quiet_locked(7,1));
    uint32_t *required[]={&terminal_source[0],&dispatch.host[0],&dispatch.hci[0],&dispatch.returned[0],
        &dispatch.missed,&dispatch.first_psn,&dispatch.first_flags,&dispatch.down_at_return,
        &dispatch.first_pending,&dispatch.first_credit,&dispatch.first_state,&dispatch.overflow,
        &dispatch.duplicates,&dispatch.irq,&dispatch.foreign,&dispatch.conflict,&dispatch.malformed,
        &dispatch.generation,&dispatch.host_calls,&dispatch.hci_calls,&handoff.entered[0],
        &handoff.ok[0],&handoff.error[0],&handoff.late[0],&handoff.first_error_rc,
        &handoff.returned_count,&handoff.overflow,&handoff.member,&media_completions.raw_total,
        &credit_tail.after.credit,&credit_tail.down.pending,&lost_tail.checked,&lost_tail.first_bad};
    for(unsigned i=0;i<sizeof(required)/sizeof(*required);++i) {
        *required[i]^=1;
        assert(!hi3372_peer_iso_group_retire(7,1) && !loss_removes && live);
        *required[i]^=1;
    }
    /* Same totals, but the missing frame is not the final PSN. */
    dispatch.first_psn=29;
    handoff.entered[0]=handoff.ok[0]=terminal_source[0]^(1u<<29);
    assert(!lost_group_quiet_locked(7,1));
    dispatch.first_psn=30;
    handoff.entered[0]=handoff.ok[0]=terminal_source[0]^(1u<<30);
    assert(lost_group_quiet_locked(7,1));
    assert(!hi3372_peer_iso_group_retire(7,1) && loss_removes==1 && !live);
    assert(record.phase==GROUP_REMOVED_AFTER_LOSS && !host_retires && !paths.retired);
    assert(!hi3372_peer_iso_group_retire(7,1) && loss_removes==1);
#else
    assert(!hi3372_peer_iso_group_retire(7,1) && !loss_removes && live && record.phase==GROUP_PROGRAMMED);
#endif
    assert(media_completions.raw_total==11 && media_completions.applied==4 &&
           media_completions.conflict==7 && icb_credit==16 && !member_receipt.host_clear);
}

/* Same synthetic group row and member completion in each case. The fixture
 * supplies pending independently; this does not assert SDK scheduling. */
static void exercise_first_order(void)
{
    bool before=!strcmp(dispatch_case,"order-before");
    bool inside=!strcmp(dispatch_case,"order-inside");
    assert(before || inside || !strcmp(dispatch_case,"order-after"));
    assert(first_order.magic==0x314f3441 && first_order.version==1 && first_order.size==76 &&
           first_order.generation==7 && first_order.conn==1 && first_order.set==8 &&
           !first_order.slot && first_order.member==paths.handle && first_order.group_handle==0x99);
    completed_event(0x99,1,7,NO_CHANGE);
    assert(!first_order.event9);
    visit_tx(31,0);
    assert(first_order.hci.psn==31 && first_order.hci.flags==7 &&
           first_order.hci.state==MEMBER_HOST_LINKED && !first_order.hci.pending &&
           first_order.hci.credit==16);
    assert(!first_order.a4[1].enter && !first_order.a4[1].leave);
    node[6]=2;
    icb_credit=14;
    if(before)completed_event(paths.handle,1,7,APPLY_COUNT);
    complete_inside_a4=inside;
    visit_tx(0,0);
    if(!before && !inside)completed_event(paths.handle,1,7,APPLY_COUNT);
    assert(!complete_inside_a4 && media_completions.first.flags==7 &&
           media_completions.first.before_pending==2 && media_completions.first.before_credit==14 &&
           media_completions.first.after_pending==1 && media_completions.first.after_credit==15);
    assert(first_order.a4[0].psn==31 && first_order.a4[0].enter==1 && first_order.a4[0].leave==2);
    assert(first_order.a4[1].psn==0 && first_order.a4[1].enter==(before?4:3) &&
           first_order.a4[1].leave==((before || inside)?5:4));
    assert(first_order.event9==(before?3:inside?4:5) &&
           first_order.entered_at_event9==(before?1:2) &&
           first_order.returned_at_event9==((before || inside)?1:2));
    typeof(first_order) saved=first_order;
    completed_event(paths.handle,1,7,APPLY_COUNT);
    visit_tx(32,0);
    assert(!memcmp(&saved,&first_order,sizeof(saved)) && !node[6] && icb_credit==16);
    assert(handoff.entered_count==3 && handoff.returned_count==3 && media_completions.applied==2);
}

static void exercise_dispatch(void)
{
    if(!strcmp(dispatch_case,"terminal")) { exercise_terminal();return; }
    assert(dispatch.generation==7 && dispatch.member==paths.handle);
    authorized=true;
    icb_credit=16;
    dispatch_send=true;
    if(!strncmp(dispatch_case,"order-",6)) { exercise_first_order();return; }
    bool full=!strcmp(dispatch_case,"full");
    unsigned count=full?300:95;
    for(unsigned i=0;i<count;++i)visit_tx(i,0);
    assert(host_visits==count && hci_visits==count && handoff.entered_count==count &&
           !dispatch.missed && !dispatch.conflict && !dispatch.duplicates);
    assert(!first_order.event9 && first_order.a4[0].psn==0 && first_order.a4[0].enter==1 &&
           first_order.a4[0].leave==2 && first_order.a4[1].psn==1 &&
           first_order.a4[1].enter==3 && first_order.a4[1].leave==4);
    if(full)return;
    dispatch_send=false;
    if(!strcmp(dispatch_case,"invalid")) {
        for(unsigned i=1;i<=4;i++)visit_tx(95,i);
        visit_tx(300,0);
        media_irq=true;visit_tx(95,0);media_irq=false;
        visit_tx(31,0);
        dispatch.generation++;visit_tx(95,0);dispatch.generation--;
        assert(host_visits==103 && hci_visits==103 && dispatch.malformed==8 &&
               dispatch.foreign==2 && dispatch.irq==2 && dispatch.duplicates==2 && dispatch.conflict==2);
        dispatch.host_calls=UINT32_MAX;dispatch_inc(&dispatch.host_calls);
        assert(dispatch.overflow && dispatch.host_calls==UINT32_MAX);
        return;
    }
    if(!strcmp(dispatch_case,"down"))clear_then_down();
    else if(!strcmp(dispatch_case,"no-credit"))icb_credit=0;
    else if(!strcmp(dispatch_case,"no-hci"))dispatch_skip=true;
    else if(!strcmp(dispatch_case,"unobserved"))return;
    else assert(!strcmp(dispatch_case,"linked"));
    visit_tx(95,0);
    assert(host_visits==96 && hci_visits==(dispatch_skip?95:96) && handoff.entered_count==95);
    if(dispatch_skip)assert(!dispatch.missed);
    else {
        assert(dispatch.missed==1 && dispatch.first_psn==95 && dispatch.first_credit==icb_credit);
        assert(dispatch.first_flags==(member_receipt.down?11:7));
        assert(dispatch.first_state==(member_receipt.down?0:6));
        assert(dispatch.down_at_return==member_receipt.down);
    }
}
#endif

static void exercise_handoff(uint16_t handle)
{
    uint8_t p[329]={0xa4,(uint8_t)handle,(uint8_t)(handle>>8),68,1,0,0,64,1};
    authorized=true;
    unsigned before=transport_calls;
    if(!strcmp(handoff_case,"full")) {
        for(unsigned i=0;i<300;i++) {
            make_ramp(p,i);
            assert(!__wrap_hci_data_send(p,sizeof(p)));
            assert(handoff.ok[i/32]&(1u<<(i%32)));
        }
        assert(handoff.returned_count==300 && handoff.seen==300 && !handoff.conflict &&
               !handoff.late_count && !handoff.duplicates && !handoff.overflow);
    } else if(!strcmp(handoff_case,"error")) {
        make_ramp(p,299);
        assert(__wrap_hci_data_send(p,sizeof(p))==19);
        assert(handoff.error[9]==(1u<<11) && handoff.first_error_rc==19 && !handoff.ok[9]);
    } else if(!strcmp(handoff_case,"lost")) {
        make_ramp(p,31);
        cancel_during_handoff=true;
        assert(!__wrap_hci_data_send(p,sizeof(p)));
        make_ramp(p,32);
        assert(!__wrap_hci_data_send(p,sizeof(p)));
        assert(handoff.late_count==2 && handoff.late[0]==(1u<<31) && handoff.late[1]==1);
        assert(handoff.ok[0]==(1u<<31) && handoff.ok[1]==1 && !handoff.conflict);
        authorized=true;
    } else {
        assert(!strcmp(handoff_case,"invalid"));
        assert(!__wrap_hci_data_send(p,1));
        make_ramp(p,300);
        assert(!__wrap_hci_data_send(p,sizeof(p)));
        make_ramp(p,0);
        const unsigned fields[]={1,2,3,7};
        for(unsigned i=0;i<4;++i) {
            unsigned n=fields[i];
            p[n]^=n==2?0x40:1;
            assert(!__wrap_hci_data_send(p,sizeof(p)));
            p[n]^=n==2?0x40:1;
        }
        media_irq=true;
        p[327]^=1;
        assert(!__wrap_hci_data_send(p,sizeof(p)));
        media_irq=false;
        assert(!__wrap_hci_data_send(p,sizeof(p)));
        assert(handoff.foreign==1 && handoff.malformed==5 && handoff.irq==1 &&
               handoff.conflict==1 && handoff.duplicates==1 && handoff.entered_count==1);
        uint32_t saturated=UINT32_MAX;
        handoff_inc(&saturated);
        assert(handoff.overflow && saturated==UINT32_MAX);
    }
    assert(handoff.entered_count==handoff.returned_count && transport_calls-before==handoff.seen);
}

static void exercise_first_tx(uint16_t handle)
{
    uint8_t p[329]={0xa4,(uint8_t)handle,(uint8_t)(handle>>8),68,1,2,0,64,1};
    make_ramp(p,2);
    unsigned before=transport_calls;
    assert(!__wrap_hci_data_send(p,2));
    assert(!__wrap_hci_data_send(p,sizeof(p)));
    authorized=true;
    p[1]^=1;
    assert(!__wrap_hci_data_send(p,sizeof(p)));
    p[1]^=1;
    assert(!first_tx.length && first_tx.foreign==1 && first_tx.unowned==1 && first_tx.short_id==1);
    uint32_t expected=path_mode==PATH_DROP_REMOVE?19:0;
    assert(__wrap_hci_data_send(p,sizeof(p))==expected);
    assert(first_tx.length==sizeof(p) && first_tx.returned && first_tx.rc==expected &&
           first_tx.generation==7 && first_tx.member==handle && !memcmp(first_tx.dli,p,sizeof(p)));
    p[5]=4;
    assert(__wrap_hci_data_send(p,sizeof(p))==expected);
    assert(first_tx.dli[5]==2 && transport_calls==before+5);
}
#endif

static bool exercise_paths(void)
{
    assert(!hi3372_peer_iso_paths_open(6,1) && !hi3372_peer_iso_paths_open(7,2));
    assert(!path_requests);
    bool both=path_mode==PATH_OK || path_mode==PATH_DROP_REMOVE ||
              path_mode==PATH_LOST_PARENT || path_mode==PATH_LOST_MEMBER ||
              (path_mode>=PATH_DOWN_BEFORE && path_mode<PATH_DOWN_ON_SETUP);
    assert(hi3372_peer_iso_paths_open(7,1)==both);
#ifdef HI3372_PEER_CONTROL
    uint16_t bound=UINT16_MAX;
    assert(!hi3372_peer_iso_paths_current(6,1,8,0,&bound));
    assert(!hi3372_peer_iso_paths_current(7,2,8,0,&bound));
    assert(!hi3372_peer_iso_paths_current(7,1,8,1,&bound));
    assert(!hi3372_peer_iso_paths_current(7,1,7,0,&bound));
    assert(bound==UINT16_MAX);
    assert(hi3372_peer_iso_paths_current(7,1,8,0,&bound)==both);
    if(both)assert(bound==member_receipt.handle);
    else assert(bound==UINT16_MAX);
#ifdef HI3372_NATIVE_MEDIA
    if(both) {
        assert(hi3372_peer_media_live_locked(7,1,8,0,bound));
        assert(!hi3372_peer_media_live_locked(6,1,8,0,bound));
        assert(!hi3372_peer_media_live_locked(7,1,8,1,bound));
        assert(!hi3372_peer_media_live_locked(7,1,8,0,bound+1));
#ifdef HI3372_TRACE_TX_DISPATCH
#ifdef HI3372_MEDIA_RESTART
        if(restart_case && !exercise_restart(bound))return false;
#endif
        if(dispatch_case) { exercise_dispatch();return false; }
#endif
        if(handoff_case)exercise_handoff(bound);
#ifdef HI3372_MEDIA_RESTART
        else if(restart_case)assert(restart_first.accepted && !paths.retired);
#endif
        else if(path_mode==PATH_OK || path_mode==PATH_DROP_REMOVE)exercise_first_tx(bound);
        if(series_case) { exercise_late_series(bound);return false; }
        if(tail_case) { exercise_credit_tail(bound);return false; }
        if(completion_case)exercise_completions(bound);
        if(path_mode==PATH_LOST_PARENT || path_mode==PATH_LOST_MEMBER) {
            exercise_lost_gate(bound);
            return false;
        }
    }
#endif
#endif
    assert(!hi3372_peer_iso_paths_open(7,1));
    assert(!hi3372_peer_iso_paths_close(7,2) && !hi3372_peer_iso_paths_close(6,1));
    assert(!hi3372_peer_iso_member_retire(7,1) && !hi3372_peer_iso_group_retire(7,1));
    if(path_mode==PATH_LATE)callbacks->path_set(8,0,(uint8_t[]){1,0,0},0,0);
    bool quiet=path_mode==PATH_OK || path_mode==PATH_API_REJECT || path_mode==PATH_STATUS_REJECT ||
               path_mode==PATH_WRONG_HANDLE || path_mode==PATH_BAD_WIRE || path_mode==PATH_DOWN_AFTER_TX;
    assert(hi3372_peer_iso_paths_close(7,1)==quiet);
#ifdef HI3372_PEER_CONTROL
    assert(!hi3372_peer_iso_paths_current(7,1,8,0,&bound));
#endif
#ifdef HI3372_NATIVE_MEDIA
    assert(!hi3372_peer_media_live_locked(7,1,8,0,bound));
#endif
    assert(paths.ready==both && paths.retired==quiet);
    if(path_mode==PATH_DOWN_DELAYED) {
        path_down();
        callbacks->path_removed(8,0,(uint8_t[]){1,0,0},1,0);
        assert(paths.operations[3].timed_out);
    }
    if(path_mode>=PATH_DOWN_BEFORE && path_mode<PATH_DOWN_ON_SETUP) {
        const path_operation *rx=&paths.operations[3];
        assert(member_receipt.down==1 && !member_receipt.foreign);
        bool rx_settled=path_mode==PATH_DOWN_AFTER_RX || path_mode==PATH_DOWN_AFTER_TX;
        assert((rx->result==HI3372_PATH_CONFIRMED)==rx_settled);
        assert((host_path[1].state==HI3372_PATH_REMOVED)==rx_settled);
        assert((paths.pending==0)==rx_settled);
        if(path_mode==PATH_DOWN_AFTER_TX) {
            assert(path_requests==4 && paths.operations[2].removal_phase==PATH_REMOVE_SETTLED_AFTER_DOWN);
        } else {
            assert(path_requests==3 && !paths.operations[2].submitted && !paths.retired);
        }
        if(path_mode==PATH_DOWN_BEFORE)assert(rx->removal_phase==PATH_REMOVE_NOT_LIVE);
        if(path_mode==PATH_DOWN_AFTER_RX)assert(rx->removal_phase==PATH_REMOVE_SETTLED_AFTER_DOWN);
    }
    if(path_mode==PATH_DOWN_ON_SETUP)assert(paths.pending==1 && path_requests==1 && !paths.ready);
    if(path_mode==PATH_OK) {
        assert(path_requests==4);
        for(unsigned i=0;i<4;++i)assert(paths.operations[i].result==HI3372_PATH_CONFIRMED);
    }
    if(path_mode==PATH_API_REJECT || path_mode==PATH_STATUS_REJECT)
        assert(path_requests==3 && host_path[0].state==HI3372_PATH_REMOVED);
    if(path_mode==PATH_LATE || path_mode==PATH_MISSING)assert(paths.operations[0].timed_out);
    if(path_mode==PATH_WRONG_HANDLE)assert(!path_requests);
    return quiet;
}
#endif

static void exercise_member(const audio_as_sle_qos *qos)
{
    assert(hi3372_peer_iso_group_program(7,1,qos));
    /* The old group test deliberately injects ambiguous raw completions.
     * A native OPEN requires one genuine result and one matching ingress. */
    assert(!hi3372_peer_iso_member_open(7,1) && !member_requests);
    memset(&controller.set_result,0,sizeof(controller.set_result));
    uint8_t raw[]={SET_OPCODE_LOW,0x28,1,0,8,1,5,1};
    command_sample(&controller.set_result,raw,sizeof(raw),0);
    if (member_case!=MEMBER_FIXTURE_NO_INGRESS)
        command_sample(&controller.set_ingress,raw,sizeof(raw),2);
    node[20]=node[21]=0xff;
    assert(!hi3372_peer_iso_member_open(8,1) && !member_requests);
    bool linked=member_case==MEMBER_FIXTURE_OK || member_case==MEMBER_FIXTURE_KEEP_ROW;
#ifdef HI3372_LOCAL_LABEL_UPDATE
    unsigned before=clocks;
#endif
    assert(hi3372_peer_iso_member_open(7,1)==linked);
#ifdef HI3372_LOCAL_LABEL_UPDATE
    assert(updates==(unsigned)linked);
    if(linked) {
        const member_trace_row *last=&member_trace.entries[member_trace.used-1];
        assert(last->stage==MEMBER_TRACE_UPDATE_RETURN && last->detail==(update_mode==1?3u:0u));
        assert(clocks-before==(update_mode==2 ? LABEL_WAIT_MS/POLL_MS : 0));
    }
#endif
    if (member_case==MEMBER_FIXTURE_NO_INGRESS) {
        assert(!member_requests && !member_receipt.generation);
        return;
    }
#ifdef HI3372_NATIVE_LABEL_CONTROL
    assert(label_requests==1 && !label.pending);
    if (member_case>=MEMBER_FIXTURE_BAD_LABEL && member_case<=MEMBER_FIXTURE_NO_LABEL_INFO) {
        assert(!member_requests && member_receipt.create_rc==UINT32_MAX);
        assert(!hi3372_peer_iso_group_retire(7,1) && live);
        return;
    }
#endif
    assert(member_requests==1 && member_receipt.handle==0x105);
    assert(!hi3372_peer_iso_member_open(7,1));
    assert(!hi3372_peer_iso_group_retire(7,1) && live);
#ifdef HI3372_NATIVE_STANDARD_CREATE
    if(member_case>=MEMBER_FIXTURE_STANDARD_REJECTED) {
        bool terminal=member_case==MEMBER_FIXTURE_STANDARD_REJECTED;
        assert(hi3372_peer_iso_member_retire(7,1)==terminal);
        assert(hi3372_peer_iso_group_retire(7,1)==terminal && live!=terminal);
        return;
    }
#endif
#ifdef HI3372_NATIVE_HOST_SDU
    bool path_quiet=!linked || exercise_paths();
#ifdef HI3372_TRACE_TX_DISPATCH
    if(dispatch_case)return;
#ifdef HI3372_MEDIA_RESTART
    if(restart_case && !path_quiet)return;
#endif
#endif
#ifdef HI3372_NATIVE_MEDIA
    if(tail_case || series_case)return;
#endif
#endif
    uint8_t info[]={1,0,0};
    if(!member_receipt.down)callbacks->state_changed(8,0,info,MEMBER_DOWN,0x16);
    if (member_case!=MEMBER_FIXTURE_KEEP_ROW) {
        node[17]=0;
        node[20]=node[21]=0xff;
    }
    assert(!hi3372_peer_iso_member_retire(7,2));
    bool retired=member_case==MEMBER_FIXTURE_OK;
#ifdef HI3372_NATIVE_HOST_SDU
    retired=retired && path_quiet;
#endif
    assert(hi3372_peer_iso_member_retire(7,1)==retired);
    assert(hi3372_peer_iso_group_retire(7,1)==retired && live!=retired);
#ifdef HI3372_TRACE_MEMBER_HCI
    unsigned initial=member_trace.used;
    for (unsigned i=0;i<MEMBER_TRACE_LIMIT;++i) member_trace_locked(MEMBER_TRACE_SENT,MEMBER_CREATE_DLI,NULL,0,0);
    assert(member_trace.used==MEMBER_TRACE_LIMIT && member_trace.overflow==initial);
#endif
}
#endif

unsigned osal_irq_lock(void) { return 0; }
void osal_irq_restore(unsigned irq) { assert(!irq); }
unsigned long osal_msleep(unsigned int ms)
{
    assert(ms == 10);
    ++clocks;
#ifdef HI3372_STOCK_ACB_OFFSET_PHASE_CONTROL
    if (offset_calls && offset_case==OFFSET_LATE_TIMEOUT && clocks==2000/POLL_MS) fixture_offset_timeout();
#endif
    return 0;
}
const uint8_t *gle_dm_iso_get_group_info(uint8_t set, uint8_t type)
{
    return live && set == 8 && type == 0 ? node : NULL;
}
uint8_t *__real_gle_dm_iso_create_group_info(uint8_t set,uint8_t count,uint8_t type,uint8_t origin)
{
    assert(!live && set == 8 && count == 1 && type == 0 && origin == 0);
    node[0]=set; node[1]=type; node[2]=origin; node[3]=count; live=true;
    return node;
}
void __real_gle_dm_iso_rmv_group_info(uint8_t set,uint8_t type)
{
    assert(live && set == 8 && type == 0);
    live=false;
}
uint32_t sle_iso_init_group(uint8_t type,uint8_t count,uint8_t *set,uint8_t *member)
{
    *set=8; *member=0;
    assert(__wrap_gle_dm_iso_create_group_info(*set,count,type,0) == node);
    return 0;
}
uint32_t sle_iso_deinit_group(uint8_t type,uint8_t set)
{
    ++host_retires;
    __wrap_gle_dm_iso_rmv_group_info(set,type);
    return 0;
}
errcode_t sle_get_connect_role(uint16_t conn,uint8_t *role)
{
    assert(conn == 1);
#ifdef HI3372_NATIVE_INCOMING_CONTROL
    *role=incoming_role ? SLE_LINK_ROLE_T : SLE_LINK_ROLE_G;
#else
    *role=mode==WRONG_ROLE ? 1 : SLE_LINK_ROLE_G;
#endif
    return 0;
}
uint32_t sle_iso_register_callbacks(const native_iso_callbacks *table)
{
    assert(!callbacks && table->configured && table->removed);
    callbacks=table;
    return 0;
}
void __real_gle_hci_cmd_send_proc(void *command,const uint8_t *body,uint16_t length,uint32_t owner)
{
#ifdef HI3372_STOCK_PEER_SCHEDULE
    if (command==peer_set_node || command==peer_clear_node) {
        assert(length==10 && !owner);
        uint8_t frame[15]={0xa1,((uint8_t *)command)[4],0xfc,10,0};
        memcpy(frame+5,body,length);
        if (schedule_case==SCHEDULE_BAD_WIRE) frame[5]^=1;
        assert(__wrap_hci_data_send(frame,sizeof(frame))==0);
        return;
    }
#endif
#ifdef HI3372_STOCK_ACB_OFFSET
    if (command==offset_command) {
        assert(length==6 && !owner);
        uint8_t frame[]={0xa1,0x0b,0xfc,6,0,0,0,0,0,0,0};
        memcpy(frame+5,body,length);
        assert(__wrap_hci_data_send(frame,sizeof(frame))==(offset_case==OFFSET_TRANSPORT_ERROR?19u:0u));
        return;
    }
#endif
#ifdef HI3372_TRACE_MEMBER_HCI
    if (command && read16((uint8_t *)command+4)==MEMBER_SECURITY_HOST) {
        assert(body && length==27 && owner==0);
        return;
    }
#endif
    assert(command && body && length && owner==8);
#ifdef HI3372_NATIVE_STANDARD_CREATE
    if(read16((uint8_t *)command+4)==MEMBER_STANDARD_HOST) {
        const uint8_t expected[]={8,1,5,1,1,0};
        assert(length==sizeof(expected) && !memcmp(body,expected,sizeof(expected)));
        ++member_requests;
        uint8_t frame[]={0xa1,0x03,0x28,6,0,8,1,5,1,1,0};
        assert(__wrap_hci_data_send(frame,sizeof(frame))==0);
        if(member_case!=MEMBER_FIXTURE_STANDARD_MISSING) {
            uint8_t status=member_case>=MEMBER_FIXTURE_STANDARD_REJECTED?0x0b:0;
            uint8_t raw[]={1,0,4,0,3,0x28,1,status};
            native_event_message event={.begin=raw,.end=raw+sizeof(raw)};
            __wrap_hci_tl_gle_recv_event_proc(1,2,&event);
            if(!status)member_bound(8,0);
            else if(member_case!=MEMBER_FIXTURE_STANDARD_UNRETIRED) {
                uint8_t removed[]={status,0,0xee,0,0,0};
                __wrap_gle_hci_command_remove(command,removed,sizeof(removed),status);
            }
        }
        return;
    }
#endif
    if (((uint8_t *)command)[4]==SET_OPCODE_LOW && mode!=WRONG_PROFILE_COUNT) {
#if defined(HI3372_STANDARD_FIXED_GROUP)
        const uint8_t standard[]={8,0x10,0x27,0,0x10,0x27,0,1,1,40,0,0,1,0,1,0,1,
            0x40,1,0x40,1,0x47,1,0x47,1,0,0,0,0,0,0,3,3,1,1};
#elif defined(HI3372_NATIVE_FIXED_GROUP)
#ifdef HI3372_FT2_PILOT
        const uint8_t standard[]={8,0,0x10,0x27,0,0x10,0x27,0,1,1,40,0,0,1,0,1,0,1,
            0x40,1,0x40,1,0x47,1,0x47,1,1,1,1,1,6,6,TEST_PILOT,TEST_PILOT,1,1};
#elif defined(HI3372_STOCK_PEER_GFSK_2M)
        const uint8_t standard[]={8,0,0x10,0x27,0,0x10,0x27,0,1,1,40,0,0,1,0,1,0,1,
            0x40,1,0x40,1,0x47,1,0x47,1,0,0,1,1,0,0,3,3,1,1};
#else
        const uint8_t standard[]={8,0,0x10,0x27,0,0x10,0x27,0,1,1,40,0,0,1,0,1,0,1,
            0x40,1,0x40,1,0x47,1,0x47,1,0,0,0,0,0,0,3,3,1,1};
#endif
#else
        const uint8_t standard[]={8,0x10,0x27,0,0x10,0x27,0,0,1,0,20,0,20,0,1,0,0x40,1,0x40,1,0,0};
#endif
        assert(length==sizeof(standard) && !memcmp(body,standard,sizeof(standard)));
    }
#ifndef HI3372_STANDARD_FIXED_GROUP
    if (mode==SUCCESS || mode==SET_TIMEOUT)
#endif
    {
        uint8_t frame[TRANSPORT_WIRE]={0xa1,((uint8_t *)command)[4],0x28,(uint8_t)length,0};
        memcpy(frame+5,body,length);
        assert(__wrap_hci_data_send(frame,length+5)==0);
    }
    ++commands;
}
void __real_gle_hci_command_remove(void *command,uint8_t *body,uint16_t length,uint32_t reason)
{
    assert(command && (body || reason) && length);
    ++completions;
}
uint32_t __real_hci_data_send(const uint8_t *wire,uint16_t length)
{
#ifdef HI3372_NATIVE_MEDIA
    if(wire && length && wire[0]==0xa4) {
        ++transport_calls;
        if(cancel_during_handoff)authorized=false;
#ifdef HI3372_TRACE_TX_DISPATCH
        if(complete_inside_a4) {
            complete_inside_a4=false;
            completed_event(paths.handle,1,7,APPLY_COUNT);
#ifdef HI3372_MEDIA_RESTART
            if(inspect_loan) {
                assert(media_completions.applied==1 && !restart_gate() && !restart_first.accepted);
                active_checks|=2;
            }
#endif
        }
#endif
        return path_mode==PATH_DROP_REMOVE && length==329 && authorized &&
               read16(wire+1)==member_receipt.handle?19:0;
    }
#endif
    assert(wire && length>=6);
    ++transport_calls;
#ifdef HI3372_STOCK_ACB_OFFSET
    if (read16(wire+1)==ACB_OFFSET_COMMAND && offset_case==OFFSET_TRANSPORT_ERROR)return 19;
#endif
    return 0;
}
void __real_hci_tl_gle_recv_event_proc(uint32_t fsm,uint32_t event,native_event_message *message)
{
    assert(fsm==1 && event==2 && message);
    ++ingress_calls;
#ifdef HI3372_NATIVE_MEDIA
    if(completion_action!=NO_EVENT)fixture_completed(message);
#endif
}
bool __real_gle_dm_iso_update_group_info(uint8_t *group,uint16_t handle,uint8_t count,const uint16_t *members)
{
    assert(group==node && count==1);
    node[4]=(uint8_t)handle; node[5]=(uint8_t)(handle>>8);
    node[18]=(uint8_t)members[0]; node[19]=(uint8_t)(members[0]>>8);
    return true;
}
#ifdef HI3372_STANDARD_FIXED_GROUP
static uint8_t standard_command[28]={[4]=SET_OPCODE_LOW,[5]=0x28,[24]=8};

void *pack_hci_gle_par(uint32_t opcode,uint8_t owner_class)
{
    assert(opcode==0x2802 && owner_class==55);
    return mode==REQUEST_REFUSED ? NULL : standard_command;
}

void gle_hci_cmd_send_proc(void *command,const uint8_t *body,uint16_t length,uint32_t owner)
{
    assert(command==standard_command && owner==8 && length==35);
    __wrap_gle_hci_cmd_send_proc(command,body,length,owner);
    if (mode==SET_TIMEOUT) return;
    uint8_t raw[]={2,0,8,0,SET_OPCODE_LOW,0x28,1,0,8,1,5,1};
    if (mode==SET_REJECTED) raw[7]=0x0f;
    if (mode==WRONG_PROFILE_COUNT) raw[9]=2;
    native_event_message event={.begin=raw,.end=raw+sizeof(raw)};
    __wrap_hci_tl_gle_recv_event_proc(1,2,&event);
    __wrap_gle_hci_command_remove(command,raw+4,8,0);
    if (mode==FOREIGN_COMPLETION) return;
    if (mode==SET_REJECTED) {
        __wrap_gle_dm_iso_rmv_group_info(8,0);
        callbacks->configured(8,0,0,NULL,raw[7]);
        return;
    }
    uint16_t handle=0x105;
    assert(__wrap_gle_dm_iso_update_group_info(node,0x99,1,&handle));
    const native_group_member member={.parent=UINT16_MAX,.id=mode==WRONG_MEMBER ? 1 : 0};
    callbacks->configured(8,0,1,&member,0);
}
#else
#ifdef HI3372_NATIVE_FIXED_GROUP
uint32_t sle_iso_set_group_param_v1(uint8_t type,uint8_t set,const native_group_profile *p,uint8_t count,
#else
uint32_t sle_iso_set_group_param_v2(uint8_t type,uint8_t set,const native_group_profile *p,uint8_t count,
#endif
                                   const native_member_profile *m)
{
    assert(callbacks && type==0 && set==8 && count==1 && p->tx_interval==10000 && p->rx_interval==10000);
    assert(p->allocation==1 && !p->adaptation);
    assert(!m->member && m->count==1 && m->qos->tx_max_sdu==320 && m->qos->rx_max_sdu==320);
#ifdef HI3372_NATIVE_FIXED_GROUP
    assert(p->group_interval==40 && p->tx_flush==1 && p->rx_flush==1);
    /* Check the Host input before constructing the mock HCI command. The
     * last two Host fields are not at their HCI offsets. Byte 15 is padding. */
    const uint8_t input[]={0x10,0x27,0,0,0x10,0x27,0,0,40,0,1,1,1,0,0};
    assert(sizeof(input)==offsetof(native_group_profile,host_byte14)+1);
    assert(!memcmp(p,input,sizeof(input)));
    assert(m->qos->tx_max_pdu==327 && m->qos->rx_max_pdu==327 && m->qos->events==1);
#ifdef HI3372_FT2_PILOT
    assert(m->qos->tx_frame==1 && m->qos->rx_frame==1 && m->qos->tx_bw==1 && m->qos->rx_bw==1);
    assert(m->qos->tx_mcs==6 && m->qos->rx_mcs==6 && m->qos->tx_pilot==TEST_PILOT && m->qos->rx_pilot==TEST_PILOT);
#else
    assert(!m->qos->tx_frame && !m->qos->rx_frame &&
           m->qos->tx_bw==FIXED_CONTROL_BANDWIDTH && m->qos->rx_bw==FIXED_CONTROL_BANDWIDTH);
    assert(!m->qos->tx_mcs && !m->qos->rx_mcs && m->qos->tx_pilot==3 && m->qos->rx_pilot==3);
#endif
    assert(m->qos->tx_bn==1 && m->qos->rx_bn==1);
    uint8_t body[]={8,0,0x10,0x27,0,0x10,0x27,0,1,1,40,0,0,1,0,1,0,1,
        0x40,1,0x40,1,0x47,1,0x47,1,m->qos->tx_frame,m->qos->rx_frame,m->qos->tx_bw,m->qos->rx_bw,
        m->qos->tx_mcs,m->qos->rx_mcs,m->qos->tx_pilot,m->qos->rx_pilot,1,1};
    if (mode==WRONG_PROFILE_COUNT) body[15]=2;
#else
    assert(p->tx_latency==20 && p->rx_latency==20);
    assert(!m->qos->tx_rtn && !m->qos->rx_rtn);
    uint8_t body[]={8,0x10,0x27,0,0x10,0x27,0,0,1,0,20,0,20,0,1,1,0,0x40,1,0x40,1,0,0};
    if (mode==WRONG_PROFILE_COUNT) body[14]=2;
#endif
    if (mode==REQUEST_REFUSED) return 7;
    uint8_t command[]={0,0,0,0,SET_OPCODE_LOW,0x28};
    __wrap_gle_hci_cmd_send_proc(command,body,sizeof(body),8);
#ifndef HI3372_NATIVE_FIXED_GROUP
    assert(body[15]==1 && body[16]==0 && body[17]==0x40);
#endif
    if (mode==SUCCESS) {
        uint8_t native[28]={[4]=SET_OPCODE_LOW,[5]=0x28,[24]=9};
        uint8_t result[]={SET_OPCODE_LOW,0x28,1,0,8,1,4,5,6,7,8,9,10,11};
        __wrap_gle_hci_command_remove(native,result,sizeof(result),0);
        assert(!controller.set_result.events);
        native[24]=8;
        __wrap_gle_hci_command_remove(native,result,sizeof(result),0);
        result[3]=0xff;
        __wrap_gle_hci_command_remove(native,result,sizeof(result),6);
    }
    if (mode==SET_TIMEOUT) return 0;
    if (mode==SET_REJECTED || mode==WRONG_PROFILE_COUNT) {
        __wrap_gle_dm_iso_rmv_group_info(set,type);
        callbacks->configured(set,type,0,NULL,3);
        return 0;
    }
    if (mode==FOREIGN_COMPLETION) {
        callbacks->configured(9,type,1,NULL,0);
        return 0;
    }
    uint16_t handle=0x105;
    assert(__wrap_gle_dm_iso_update_group_info(node,0x99,1,&handle));
    const native_group_member member={.parent=UINT16_MAX,.id=mode==WRONG_MEMBER ? 1 : 0};
    callbacks->configured(set,type,1,&member,0);
    return 0;
}
#endif
uint32_t sle_iso_remove_group(uint8_t type,uint8_t set)
{
    uint8_t command[]={0,0,0,0,4,0x28};
    __wrap_gle_hci_cmd_send_proc(command,&set,1,8);
#ifdef HI3372_NATIVE_MEDIA
    if(loss_mode) {
        assert(!loss_removes++ && !type && set==8 && live && !node[6]);
        if(!strcmp(loss_mode,"timeout"))return 0;
        uint8_t raw[]={2,0,5,0,4,0x28,1,0,set};
        uint8_t native[28]={[4]=4,[5]=0x28,[24]=set};
        if(!strcmp(loss_mode,"reject"))raw[7]=0xf;
        native_event_message event={.begin=raw,.end=raw+sizeof(raw)};
        if(strcmp(loss_mode,"no-ingress"))__wrap_hci_tl_gle_recv_event_proc(1,2,&event);
        if(!strcmp(loss_mode,"duplicate"))__wrap_hci_tl_gle_recv_event_proc(1,2,&event);
        if(!strcmp(loss_mode,"wrong-set"))++raw[8];
        __wrap_gle_hci_command_remove(native,raw+4,5,0);
        if(strcmp(loss_mode,"row-present"))__wrap_gle_dm_iso_rmv_group_info(set,type);
        callbacks->removed(set,type,raw[7]);
        return 0;
    }
#endif
    if (mode==SUCCESS) {
        uint8_t native[28]={[4]=4,[5]=0x28,[24]=8};
        __wrap_gle_hci_command_remove(native,NULL,1,6);
    }
    if (mode!=REMOVE_REJECTED && mode!=NO_RETIREMENT)
        __wrap_gle_dm_iso_rmv_group_info(set,type);
    callbacks->removed(set,type,mode==REMOVE_REJECTED ? 3 : 0);
    return 0;
}

int main(int argc,char **argv)
{
    const char *cases[]={"ok","wrong-role","request-refused","set-timeout","foreign-completion",
                         "set-rejected","wrong-member","remove-rejected","no-retirement","wrong-profile-count"};
    assert(argc==2);
#ifdef HI3372_STOCK_PEER_SCHEDULE
    if (!strncmp(argv[1],"schedule-",9)) {
        exercise_schedule(argv[1]);
        return 0;
    }
    if (strncmp(argv[1],"offset-",7)) {
        assert(hi3372_peer_schedule_register(7,schedule_addr));
        /* The remaining counters in this fixture describe group activity. */
        completions=transport_calls=ingress_calls=0;
    }
#endif
#ifdef HI3372_STOCK_ACB_OFFSET
    if (!strncmp(argv[1],"offset-",7)) {
        exercise_offset(argv[1]);
        return 0;
    }
#endif
    audio_as_sle_qos qos={.set_id=8,.interval_us=10000,.transport_ms=20,.buffer_ms=40,.maximum_sdu=320};
#ifdef HI3372_NATIVE_INCOMING_CONTROL
    if(!strncmp(argv[1],"incoming-",9)) {
        qos.set_id=qos.group_id=1;
        exercise_incoming(&qos,argv[1]);
        return 0;
    }
#endif
#ifdef HI3372_NATIVE_OPEN_CONTROL
#ifdef HI3372_LOCAL_LABEL_UPDATE
    if (!strcmp(argv[1],"update-refused") || !strcmp(argv[1],"update-timeout")) {
        update_mode=!strcmp(argv[1],"update-refused")?1:2;
        assert(hi3372_peer_iso_group_reserve(7,1));
        exercise_member(&qos);
        return 0;
    }
#endif
#ifdef HI3372_NATIVE_HOST_SDU
#ifdef HI3372_NATIVE_MEDIA
#ifdef HI3372_TRACE_TX_DISPATCH
#ifdef HI3372_MEDIA_RESTART
    if(!strncmp(argv[1],"restart-",8)) {
        restart_case=argv[1]+8;
        corrupt_middle=!strcmp(restart_case,"content");
        path_mode=PATH_OK;
        assert(hi3372_peer_iso_group_reserve(7,1));
        exercise_member(&qos);
        if(!strcmp(restart_case,"full") || !strcmp(restart_case,"sparse") ||
           !strcmp(restart_case,"inflight")) {
            assert(!live && paths.retired && member_receipt.host_clear && path_requests==4);
            assert(record.phase==GROUP_RETIRED);
        } else assert(!paths.retired && path_requests==2);
        assert(fwrite(&dispatch,sizeof(dispatch),1,stdout)==1);
        assert(fwrite(&handoff,sizeof(handoff),1,stdout)==1);
        assert(fwrite(&media_completions,sizeof(media_completions),1,stdout)==1);
        return 0;
    }
#endif
    if(!strncmp(argv[1],"dispatch-",9)) {
        dispatch_case=argv[1]+9;
        path_mode=PATH_OK;
        assert(hi3372_peer_iso_group_reserve(7,1));
        exercise_member(&qos);
        assert(fwrite(&dispatch,sizeof(dispatch),1,stdout)==1);
        assert(fwrite(&handoff,sizeof(handoff),1,stdout)==1);
        if(!strncmp(dispatch_case,"order-",6)) {
            assert(fwrite(&media_completions,sizeof(media_completions),1,stdout)==1);
            assert(fwrite(&first_order,sizeof(first_order),1,stdout)==1);
        }
        return 0;
    }
#endif
    if(!strncmp(argv[1],"handoff-",8)) {
        handoff_case=argv[1]+8;
        path_mode=!strcmp(handoff_case,"error")?PATH_DROP_REMOVE:PATH_OK;
        assert(hi3372_peer_iso_group_reserve(7,1));
        exercise_member(&qos);
        assert(fwrite(&handoff,sizeof(handoff),1,stdout)==1);
        return 0;
    }
    if(!strncmp(argv[1],"loss-series-",12)) {
        series_case=argv[1]+12;
        loss_mode="series";
        assert(hi3372_peer_iso_group_reserve(7,1));
        exercise_member(&qos);
        return 0;
    }
    if(!strncmp(argv[1],"loss-",5)) {
        loss_mode=argv[1]+5;
        tail_case=!strcmp(loss_mode,"drained")?NORMAL_TAIL:DOWN_BEFORE_TAIL;
        assert(hi3372_peer_iso_group_reserve(7,1));
        exercise_member(&qos);
        exercise_loss();
        return 0;
    }
    if(!strncmp(argv[1],"tail-",5)) {
        const char *cases[]={"","normal","down","inside","parent","reused","rebound","republished",
                             "missing","irq","duplicate","no-delta","stale","saturated"};
        tail_case=1;
        while(tail_case<=SATURATED_TAIL && strcmp(argv[1]+5,cases[tail_case]))++tail_case;
        assert(tail_case<=SATURATED_TAIL && hi3372_peer_iso_group_reserve(7,1));
        exercise_member(&qos);
        assert(fwrite(&media_completions,sizeof(media_completions),1,stdout)==1);
        assert(fwrite(&credit_tail,sizeof(credit_tail),1,stdout)==1);
        return 0;
    }
    if(!strcmp(argv[1],"completed") || !strcmp(argv[1],"completed-invalid")) {
        completion_case=!strcmp(argv[1],"completed")?VALID_COMPLETIONS:INVALID_COMPLETIONS;
        assert(hi3372_peer_iso_group_reserve(7,1));
        exercise_member(&qos);
        assert(!live && paths.retired);
        if(completion_case==INVALID_COMPLETIONS) {
            completed_event(member_receipt.handle,1,7,NO_CHANGE);
            assert(media_completions.conflict==4 && media_completions.returns==10);
        }
        assert(fwrite(&media_completions,sizeof(media_completions),1,stdout)==1);
        return 0;
    }
#endif
    if(!strncmp(argv[1],"path-",5)) {
        const char *cases[]={"path-ok","path-api-reject","path-status-reject","path-wrong-handle",
            "path-missing","path-anonymous","path-duplicate","path-late","path-bad-wire","path-drop-remove","path-wrong-dir",
            "path-down-before","path-down-after-rx","path-down-after-tx","path-down-bad-status","path-down-old-id",
            "path-down-bad-completion","path-down-stale","path-down-reused","path-down-delayed","path-down-live-row",
            "path-down-on-setup",
#ifdef HI3372_NATIVE_MEDIA
            "path-lost-parent","path-lost-member",
#endif
        };
        while(path_mode<sizeof(cases)/sizeof(cases[0]) && strcmp(cases[path_mode],argv[1]))++path_mode;
        assert(path_mode<sizeof(cases)/sizeof(cases[0]));
        assert(hi3372_peer_iso_group_reserve(7,1));
        exercise_member(&qos);
        assert(fwrite(&paths,sizeof(paths),1,stdout)==1);
#ifdef HI3372_NATIVE_MEDIA
        assert(fwrite(&first_tx,sizeof(first_tx),1,stdout)==1);
#endif
        return 0;
    }
#endif
    if (!strncmp(argv[1],"member-",7)) {
        const char *member_cases[]={"member-ok","member-missing-ingress","member-foreign","member-keep-row",
#ifdef HI3372_NATIVE_LABEL_CONTROL
            "member-label-rejected","member-label-timeout","member-label-foreign","member-label-missing-parameters",
#endif
#ifdef HI3372_NATIVE_STANDARD_CREATE
            "member-standard-rejected","member-standard-missing","member-standard-unretired",
#endif
        };
        while (member_case<sizeof(member_cases)/sizeof(member_cases[0]) &&
               strcmp(member_cases[member_case],argv[1])) ++member_case;
        assert(member_case<sizeof(member_cases)/sizeof(member_cases[0]));
        assert(hi3372_peer_iso_group_reserve(7,1));
        exercise_member(&qos);
        return 0;
    }
#endif
    unsigned index=0;
    while (index<sizeof(cases)/sizeof(cases[0]) && strcmp(cases[index],argv[1])) ++index;
    assert(index<sizeof(cases)/sizeof(cases[0]));
    mode=(enum scenario)index;
    assert(hi3372_peer_iso_group_reserve(7,1));
    assert(!hi3372_peer_iso_group_program(8,1,&qos) && !commands);
#ifdef HI3372_NATIVE_FIXED_GROUP
    audio_as_sle_qos unsupported=qos;
    unsupported.retransmissions=1;
    assert(!hi3372_peer_iso_group_program(7,1,&unsupported) && !commands && !controller.generation);
#endif
    bool programmed= mode==SUCCESS || mode==REMOVE_REJECTED || mode==NO_RETIREMENT;
    assert(hi3372_peer_iso_group_program(7,1,&qos)==programmed);
    assert(!hi3372_peer_iso_group_program(7,1,&qos));
    assert(!hi3372_peer_iso_group_retire(7,0));
    bool released=mode==SUCCESS || mode==WRONG_ROLE || mode==REQUEST_REFUSED || mode==WRONG_MEMBER;
#ifdef HI3372_STANDARD_FIXED_GROUP
    released=mode==SUCCESS || mode==WRONG_ROLE || mode==REQUEST_REFUSED;
#endif
    assert(hi3372_peer_iso_group_retire(7,1)==released);
    assert(!hi3372_peer_iso_group_retire(7,1));
    assert(host_retires==(unsigned)(mode==WRONG_ROLE || mode==REQUEST_REFUSED));
#ifdef HI3372_STANDARD_FIXED_GROUP
    assert(live != (released || mode==SET_REJECTED));
    if (mode==FOREIGN_COMPLETION || mode==WRONG_PROFILE_COUNT || mode==WRONG_MEMBER)
        assert(controller.set_ingress.events==1 && !controller.set_ingress.body[3] && !controller.remove_len);
#else
    assert(live != (released || mode==SET_REJECTED || mode==WRONG_PROFILE_COUNT));
#endif
    if (mode==SUCCESS) {
        assert(commands==2 && controller.group_handle==0x99 && controller.member_handle==0x105);
        assert(controller.set_len==ORIGINAL_SET_WIRE && controller.sent_len==FORWARDED_SET_WIRE &&
               controller.remove_set==8);
#ifdef HI3372_STANDARD_FIXED_GROUP
        assert(!memcmp(controller.set_wire,controller.sent_wire,FORWARDED_SET_WIRE) &&
               controller.sent_wire[17]==0x40 && controller.sent_wire[12]==1);
        assert(completions==2 && controller.set_result.events==1 && controller.set_ingress.events==1 &&
               standard_fixed_group_applied(8));
#elif defined(HI3372_NATIVE_FIXED_GROUP)
        assert(!memcmp(controller.set_wire,controller.sent_wire,FORWARDED_SET_WIRE) &&
               controller.sent_wire[18]==0x40 && controller.sent_wire[13]==1 &&
               controller.sent_wire[28]==FIXED_CONTROL_BANDWIDTH &&
               controller.sent_wire[29]==FIXED_CONTROL_BANDWIDTH);
#else
        assert(controller.set_wire[17]==0x40 && controller.sent_wire[16]==0x40 && controller.sent_wire[8]==1);
#endif
#ifndef HI3372_STANDARD_FIXED_GROUP
        assert(completions==4 && controller.set_result.events==2 && !controller.set_result.reason &&
               controller.set_result.length==14 && controller.set_result.present && !controller.set_result.body[3] &&
               controller.set_result.body[11]==9);
#endif
        assert(controller.remove_result.events==1 && controller.remove_result.reason==6 &&
               controller.remove_result.length==1 && !controller.remove_result.present);
        assert(transport_calls==2 && controller.set_transport.calls==1 &&
               controller.set_transport.returns==1 && controller.set_transport.length==FORWARDED_SET_WIRE+5 &&
               !controller.set_transport.first_rc &&
               controller.remove_transport.calls==1 && controller.remove_transport.wire[5]==8);
    }
    if (mode==SET_TIMEOUT) {
        uint8_t raw[]={0x02,0xab,8,0,SET_OPCODE_LOW,0x28,1,0,8,1,5,1};
        native_event_message message={.begin=raw,.end=raw+sizeof(raw)-1};
        __wrap_hci_tl_gle_recv_event_proc(1,2,&message);
        assert(!controller.set_ingress.events);
        message.end=raw+sizeof(raw);
        __wrap_hci_tl_gle_recv_event_proc(1,2,&message);
        uint8_t command[28]={[4]=SET_OPCODE_LOW,[5]=0x28,[24]=8};
        __wrap_gle_hci_command_remove(command,raw+4,8,0);
        assert(ingress_calls==2 && completions==1 && controller.set_ingress.events==1 &&
               controller.set_ingress.reason==0xab02 && controller.set_result.events==1 &&
               !controller.set_done && record.phase==GROUP_FAULT && live);
        assert(!hi3372_peer_iso_group_retire(7,1) && !controller.remove_transport.calls);
    }
    if (mode==SET_TIMEOUT || mode==FOREIGN_COMPLETION || mode==NO_RETIREMENT) assert(clocks==50);
}
