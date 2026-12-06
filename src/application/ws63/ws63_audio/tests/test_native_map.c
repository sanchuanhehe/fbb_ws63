#include "ws63_native_map.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static uint8_t env[300],lm[128],svc[48],data[24],node[28],params[24],message[40],packet[17];
_Alignas(4) uint8_t ws63_test_em[65536];
static uint8_t tx_nodes[25][16],*tx_head;
uint8_t g_em_ble_txcntl_desc_cnt=1,g_em_comm_txpd_desc_count_extra=24,g_em_comm_tx_buff_data_s_count=3;
uint16_t g_em_comm_txpd_desc_offset=64,g_em_comm_tx_buff_data_s_offset=1024,g_em_comm_tx_buff_data_s_size=260;
uint8_t g_max_nb_active_link=2;
uint16_t g_em_comm_sed_offset=2048;
static uint8_t sed_type=7;
uint32_t g_em_size=256;
static unsigned locks,irq,add_calls,refresh_calls,phase_calls,ack_calls,ind_calls,set_calls,late_ack_calls,records;
static int present=1,service=1,linked,fail_alloc,ind_mode,refresh_mismatch;
static unsigned requests,deferred;
static unsigned initial_enters,initial_leaves;
static unsigned observed_actions;
static uint8_t observed_action;
static unsigned tx_refresh_marks;
static unsigned rx_actions;
void ws63_native_llcp_map_tx_refreshed(uint16_t h,void *e,uintptr_t token,uint32_t instant,uint16_t payload)
{ assert(h==1 && e==env && token==(uintptr_t)svc && instant==900 && payload==16 && locks);++tx_refresh_marks; }
void ws63_native_llcp_map_ack_action(uint16_t h,void *e,void *l,uintptr_t token,uint8_t action)
{
    assert(h==1 && e==env && l==lm && token==(uintptr_t)svc && locks && !data[0]);
    ++observed_actions;observed_action=action;
}
void ws63_native_llcp_map_rx_action(uint16_t h,const void *e,const void *l,const uint8_t *p)
{
    assert(h==1 && e==env && l==lm && p==message+20 && locks && lm[52]==1);
    assert(p[0]==WS63_MAP_IND && p[2]==WS63_MAP_IND_BYTES-3 && p[3]==0x33);
    ++rx_actions;
}
uint32_t ws63_native_llcp_initial_map_enter(uint16_t a,void *l,const void *m)
{ assert(a==1 && l==lm && m==message);++initial_enters;return 1; }
void ws63_native_llcp_initial_map_leave(uint32_t scope,int result)
{ assert(scope==1 && result==2);++initial_leaves; }
int ws63_native_llcp_initial_map_compare(const void *a,const void *b,size_t n,int result)
{ assert(a && b && n==10);assert((result==0)==(memcmp(a,b,n)==0));return result; }
int ws63_native_llcp_open_map_defer(uint16_t a,void *l,void *m)
{assert(a==1 && l==lm && m==message);return irq?0:(int)deferred;}
int native_lm_gle_req_map_upd_act(void *m)
{assert(m==message);++requests;return 2;}
static ws63_map_phase last_phase;
static uint32_t last_instant;
static uintptr_t last_token;
static int last_approved;
static uint8_t last_old[10],last_new[10];
static void put16(uint8_t *p,uint16_t v) { p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8); }
static void put32(uint8_t *p,uint32_t v)
{ for(unsigned i=0;i<4;i++) p[i]=(uint8_t)(v>>(8*i)); }
static uint32_t get32(const uint8_t *p)
{ return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
unsigned osal_irq_lock(void) { return locks++; }
void osal_irq_restore(unsigned k) { assert(locks==k+1);locks=k; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return 15; }
void *ws63_test_map_pointer(uint32_t p)
{ assert(p<=27);return p>=3?tx_nodes[p-3]:p==1?data:p==2?node:NULL; }
void *evt_task_comm_env_get(uint16_t h) { assert(h==1);return present?env:NULL; }
uint8_t em_get_sed_type(uint16_t h) { assert(locks && h==1);return sed_type; }
void *lm_comm_get_desc_env(uint16_t h) { assert(h==1);return present?lm:NULL; }
void *lm_gle_acb_fsm_find_srv(void *p,uint32_t id)
{ assert(p==lm && id==0x4b0001);return service?svc:NULL; }
void *list_head(const void *p)
{ assert(locks && (p==env+244 || p==env+232));return p==env+232?tx_head:(linked?node:NULL); }
const void *hw_em_tx_desc_get_txpd_node(void) { assert(locks);return tx_nodes; }
void ws63_native_llcp_map_record(uint16_t acb,void *e,void *l,uintptr_t token,
    ws63_map_phase phase,uint32_t instant,const uint8_t *old_map,const uint8_t *new_map,int approved)
{
    assert(acb==1 && e==env && l==lm && locks);
    ++records;last_phase=phase;last_instant=instant;last_token=token;last_approved=approved;
    if(old_map) memcpy(last_old,old_map,10);
    if(new_map) memcpy(last_new,new_map,10);
}
void native_evt_task_gle_acb_add_instant_prog(uint16_t h,const void *p)
{ assert(h==1 && p==params);++add_calls;if(!fail_alloc) { memcpy(node+4,p,24);linked=1; } }
void native_evt_task_gle_acb_refresh_map_instant(void *e,void *p)
{
    assert(e==env && (p==packet || p==ws63_test_em+16));++refresh_calls;
    put32((uint8_t *)p+13,900);
    if(linked && !refresh_mismatch) put32(node+12,900);
}
void native_lm_gle_acb_map_instant_prog_cbk(uint32_t id,uint8_t phase)
{ assert(id==0x4b0001);++phase_calls;if(!phase) linked=0; }
int native_lm_gle_map_ind_ack_act(void *p)
{ assert(p==message);++ack_calls;data[0]=1;return 7; }
int native_lm_gle_llcp_chnl_map_ind_act(void *p)
{
    assert(p==message);++ind_calls;
    if(ind_mode==2) {
        memcpy(lm+95,message+23,10);lm_gle_acb_set_map(lm,1);
    }
    return ind_mode==1?1:0; /* invalid and accepted-immediate both return0 */
}
void native_lm_gle_acb_set_map(void *p,uint16_t h) { assert(p==lm && h==1);++set_calls; }
int native_lm_gle_map_ind_ack_instant_past_act(void *p)
{
    assert(p==message);++late_ack_calls;data[0]=1;lm_gle_acb_set_map(lm,1);
    service=0;return 11;
}
static void map_txpd(void)
{
    const unsigned k=osal_irq_lock();
    ws63_map_txpd_snapshot s;
    g_em_size=2048;
    uint8_t *first=ws63_test_em+g_em_comm_txpd_desc_offset+28;
    uint8_t *match=first+28;
    uint8_t *p=ws63_test_em+g_em_comm_tx_buff_data_s_offset;
    for(unsigned i=0;i<25;i++)put16(tx_nodes[i]+4,(uint16_t)i);
    put16(first+10,0x80);put16(match+8,0x2000);put16(match+10,0x84);
    put16(match+4,g_em_comm_tx_buff_data_s_offset);
    put16(p,WS63_MAP_IND);p[2]=0x80;memcpy(p+3,data+12,10);put32(p+13,950);
    ws63_native_map_txpd_snapshot(env,950,data+12,&s);
    assert(s.state==WS63_MAP_TXPD_COMPLETE && !s.walked && !s.matches);
    tx_head=tx_nodes[1];put32(tx_head,5);
    ws63_native_map_txpd_snapshot(env,950,data+12,&s);
    assert(s.state==WS63_MAP_TXPD_COMPLETE && s.walked==2 && s.matches==1 && s.position==1 &&
        s.index==2 && s.payload==1024 && s.descriptor==120 && s.head_index==1 && s.head_status10==0x80 &&
        s.status8==0x2000 && s.status10==0x84);
    ws63_native_map_txpd_snapshot(env,951,data+12,&s);
    assert(s.state==WS63_MAP_TXPD_COMPLETE && s.walked==2 && !s.matches);
    p[6]^=1;ws63_native_map_txpd_snapshot(env,950,data+12,&s);
    assert(s.state==WS63_MAP_TXPD_COMPLETE && !s.matches);p[6]^=1;
    put16(match+4,1026);ws63_native_map_txpd_snapshot(env,950,data+12,&s);
    assert(s.state==WS63_MAP_TXPD_COMPLETE && !s.matches);put16(match+4,1024);
    put32(tx_nodes[2],4);ws63_native_map_txpd_snapshot(env,950,data+12,&s);
    assert(s.state==WS63_MAP_TXPD_INVALID && s.walked==2 && s.matches==1);
    tx_head=node;ws63_native_map_txpd_snapshot(env,950,data+12,&s);
    assert(s.state==WS63_MAP_TXPD_INVALID && !s.walked && !s.matches);
    tx_head=tx_nodes[1];
    for(unsigned i=1;i<18;i++)put32(tx_nodes[i],i+4);
    ws63_native_map_txpd_snapshot(env,950,data+12,&s);
    assert(s.state==WS63_MAP_TXPD_LIMIT && s.walked==WS63_MAP_TXPD_SCAN_MAX && s.matches==1);
    g_em_size=1500;ws63_native_map_txpd_snapshot(env,950,data+12,&s);
    assert(s.state==WS63_MAP_TXPD_INVALID && !s.walked);
    g_em_size=256;osal_irq_restore(k);
}
static void map_tx_cursor(void)
{
    unsigned k=osal_irq_lock();ws63_map_tx_cursor row={0};
    g_em_size=4096;
    put16(ws63_test_em+2048+196+22,120);put16(env+116,65535);
    put16(ws63_test_em+120+4,1024);put16(ws63_test_em+120+10,0x808);
    ws63_native_map_tx_cursor(env,&row);
    assert(row.valid && row.pointer==120 && row.event==65535 && !row.reference &&
        row.selected_valid && row.selected_payload==1024 && row.selected_status10==0x808);
    row=(ws63_map_tx_cursor){0};
    put16(ws63_test_em+2048+196+22,122);ws63_native_map_tx_cursor(env,&row);
    assert(row.valid && row.pointer==122 && !row.selected_valid && !row.selected_payload);
    row=(ws63_map_tx_cursor){0};
    put16(env+44,2);ws63_native_map_tx_cursor(env,&row);assert(!row.valid);put16(env+44,1);
    sed_type=9;ws63_native_map_tx_cursor(env,&row);assert(!row.valid);sed_type=7;
    g_em_size=2048+196+195;ws63_native_map_tx_cursor(env,&row);assert(!row.valid);
    g_em_size=256;osal_irq_restore(k);
}
int main(void)
{
    put16(env+44,1);put32(svc+36,1);put32(data+8,800);
    memset(lm+95,0x11,10);memset(data+12,0x22,10);
    put16(params,0x13);put32(params+4,720);put32(params+8,800);
    put32(params+12,0x4b0001);params[16]=1;
    put32(message+12,1);put16(packet,0x13);
    assert(lm_gle_req_map_upd_act(message)==2 && requests==1);
    deferred=1;assert(lm_gle_req_map_upd_act(message)==1 && requests==1);
    irq=1;assert(lm_gle_req_map_upd_act(message)==2 && requests==2);irq=0;deferred=0;
    assert(initial_enters==2 && initial_leaves==2); /* deferred path did not execute native twice */
    uint8_t candidate[10]={0};assert(ws63_initial_map_compare(candidate,candidate,10)==0);
    assert(ws63_initial_map_compare(candidate,"0123456789",10)!=0);
    evt_task_gle_acb_add_instant_prog(1,params);
    assert(add_calls==1 && records==1 && last_phase==WS63_MAP_QUEUED && last_instant==800 &&
           last_token==(uintptr_t)svc && !last_approved && !memcmp(last_old,lm+95,10));
    /* Internal envelope byte2 is not assumed to be a payload length. */
    packet[2]=0x80;memcpy(packet+3,data+12,10);
    irq=1;evt_task_gle_acb_refresh_map_instant(env,packet);irq=0;
    assert(refresh_calls==1 && last_phase==WS63_MAP_REFRESH && last_instant==900 && get32(data+8)==800);
    memcpy(ws63_test_em+16,packet,sizeof(packet));
    irq=1;evt_task_gle_acb_refresh_map_instant(env,ws63_test_em+16);irq=0;
    assert(refresh_calls==2 && last_phase==WS63_MAP_REFRESH_EM && last_instant==900 && tx_refresh_marks==1);
    ws63_test_em[16+6]^=1u; /* same opcode and instant, different map */
    evt_task_gle_acb_refresh_map_instant(env,ws63_test_em+16);
    assert(refresh_calls==3 && last_phase==WS63_MAP_FAILED);
    ws63_test_em[16+6]^=1u;
    g_em_size=32; /* only 16 accessible bytes at this otherwise valid pointer */
    evt_task_gle_acb_refresh_map_instant(env,ws63_test_em+16);
    assert(refresh_calls==4 && last_phase==WS63_MAP_FAILED);
    g_em_size=12;
    evt_task_gle_acb_refresh_map_instant(env,ws63_test_em+16);
    assert(refresh_calls==5 && last_phase==WS63_MAP_FAILED && tx_refresh_marks==1);
    g_em_size=256;
    put32(message+12,0x4b0001);
    assert(lm_gle_map_ind_ack_act(message)==7 && ack_calls==1 && last_phase==WS63_MAP_ACK &&
           last_approved && last_instant==0 && observed_actions==1 && observed_action==WS63_MAP_ACK_BEFORE_INSTANT);
    irq=1;lm_gle_acb_map_instant_prog_cbk(0x4b0001,1);
    assert(last_phase==WS63_MAP_PRE && last_instant==900 && linked);
    lm_gle_acb_map_instant_prog_cbk(0x4b0001,0);irq=0;
    assert(last_phase==WS63_MAP_EFFECTIVE && last_instant==900 && !linked && phase_calls==2);
    /* Silent native allocation failure is observed as failure, not queued. */
    fail_alloc=1;evt_task_gle_acb_add_instant_prog(1,params);
    assert(last_phase==WS63_MAP_FAILED && add_calls==2);fail_alloc=0;
    /* Native callback/data still run for unrelated instant opcodes. */
    unsigned before=records;put16(params,0x12);evt_task_gle_acb_add_instant_prog(1,params);
    assert(records==before && add_calls==3);put16(params,0x13);
    evt_task_gle_acb_add_instant_prog(1,params);
    refresh_mismatch=1;evt_task_gle_acb_refresh_map_instant(env,packet);
    assert(last_phase==WS63_MAP_FAILED);refresh_mismatch=0;
    /* Corrupt/duplicate/cyclic list cannot make unbounded observation work. */
    put32(node,2);evt_task_gle_acb_refresh_map_instant(env,packet);
    assert(last_phase==WS63_MAP_FAILED);put32(node,0);
    /* Real late G ACK is captured inside set_map, before native frees service. */
    lm[52]=0;data[0]=0;
    assert(lm_gle_map_ind_ack_instant_past_act(message)==11 && late_ack_calls==1 &&
           last_phase==WS63_MAP_ACK && last_approved && !service &&
           observed_actions==2 && observed_action==WS63_MAP_ACK_AFTER_INSTANT);
    /* T rejects/deferred messages are not accepted merely because action returned. */
    lm[52]=1;put16(message+20,WS63_MAP_IND);message[22]=WS63_MAP_IND_BYTES-3;
    memset(message+23,0x33,10);put32(message+33,950);before=records;
    ind_mode=0;assert(lm_gle_llcp_chnl_map_ind_act(message)==0 && records==before);
    ind_mode=1;assert(lm_gle_llcp_chnl_map_ind_act(message)==1 && records==before);
    uint8_t old[10];memcpy(old,lm+95,10);
    ind_mode=2;assert(lm_gle_llcp_chnl_map_ind_act(message)==0);
    assert(last_phase==WS63_MAP_LATE && last_instant==950 && last_approved &&
           !memcmp(last_old,old,10) && !memcmp(last_new,message+23,10));
    assert(ind_calls==3 && rx_actions==3 && set_calls==2);
    before=records;lm_gle_acb_set_map(lm,1);assert(records==before && set_calls==3);
    present=0;evt_task_gle_acb_add_instant_prog(1,params);assert(records==before);
    map_txpd();map_tx_cursor();
    assert(!locks);
    puts("Native map producers PASS; models only, no child map or RF claim");return 0;
}
