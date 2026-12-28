/* Real T owner + dispatcher/clock observer. EM, scheduler and vendor calls are fixtures. */
#define main unused_owner_cases
#include "test_native_tx.c"
#undef main
#include "ws63_vendor_turn.h"
#include "soc_osal.h"
uint16_t g_em_comm_sed_offset=1852;
static uintptr_t caller;
static unsigned dispatch_calls,clock_calls,walk_calls,test_calls,code,scenario;
static uint8_t info[10],other[10];
static void *earlier;
extern uint32_t __wrap_dts_gle_read_cur_clock(void);
uintptr_t ws63_test_clock_caller(void) { return caller; }
uint32_t __real_dts_gle_read_cur_clock(void) { ++clock_calls;return 0x3ffffffcu; }
void evt_task_gle_iob_statistics(void *arg) { (void)arg;assert(0); }
audio_result ws63_native_iob_secure(uint16_t h,uint32_t gen)
{ assert(depth && h==1 && gen==11);return AUDIO_OK; }
static void clock_at(uintptr_t pc)
{
    caller=pc;unsigned n=clock_calls;
    assert(__wrap_dts_gle_read_cur_clock()==0x3ffffffcu && clock_calls==n+1);
}
int native_evt_task_gle_iob_isr_cbk(uint8_t event,void *task,const void *data)
{
    assert(!depth && data==info);++dispatch_calls;
    if(task!=env || event<8 || event>10)return 29;
    uint16_t e=u16(info+8);
    p16(env+148,e);
    if(event==10 || event==9) {
        unsigned k=osal_irq_lock();
        ws63_turn_rx_locked(task,11,e,(uint16_t)(event==9?0x8081u:0x80c8u),
                            (uint16_t)(event==9?0:324u<<5));
        osal_irq_restore(k);
    }
    if(event!=10)clock_at((uintptr_t)evt_task_gle_iob_statistics+WS63_TURN_STAT_RETURN);
    if(scenario==1)assert(evt_task_gle_iob_isr_cbk(8,other,info)==29);
    return 0;
}
unsigned native_evt_task_gle_iob_status(void *node)
{
    assert(!depth && node==last_node);++test_calls;
    return code;
}
unsigned native_evt_task_gle_iob_flush_and_free_txnode(void *task,unsigned mode)
{
    assert(!depth && mode<=1u);++walk_calls;
    clock_at((uintptr_t)native_evt_task_gle_iob_flush_and_free_txnode+WS63_TX_FLUSH_CLOCK_RETURN);
    if(task!=env)return 43;
    if(scenario==7)p16(env+84,9);
    if(scenario==2)assert(evt_task_gle_iob_flush_and_free_txnode(other,0)==43);
    if(earlier) {
        void *current=last_node;
        last_node=earlier;returned(128,128);last_node=current;earlier=NULL;
    }
    if(mode) {
        unsigned rc=evt_task_gle_iob_status(last_node);
        assert(rc==code);
        if(rc==1)returned(128,256);
        else earlier=last_node;
    }
    return 37;
}
static void submit(unsigned e,unsigned ticket)
{
    uint8_t pcm[320];memset(pcm,0x63,sizeof(pcm));
    p16(env+148,(uint16_t)e);
    assert(ws63_native_tx_submit(1,11,ticket,pcm,320,10000)==AUDIO_OK);
    program();
    unsigned idx=u16((uint8_t *)last_node+4);
    uint16_t pd=(uint16_t)(64u+28u*idx);
    p16(aux[idx]+8,7);p16(ws63_test_em+2048+22,pd);
    p16(ws63_test_em+pd+4,u16(buffers[idx]+4));p16(ws63_test_em+pd+24,324);
    irq=1;ws63_native_tx_observe_installed(env,11,(uint16_t)e,0);irq=0;
}
static void dispatch(unsigned e,uint8_t event)
{
    p16(info+8,(uint16_t)e);irq=1;
    assert(evt_task_gle_iob_isr_cbk(event,env,info)==0);
    irq=0;
}
static void take(unsigned ticket)
{
    ws63_native_tx_result r;
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==ticket && r.result==AUDIO_E_TX_UNCONFIRMED);
    unsigned expected=(scenario>=7 && ticket>1)?0x9ffeu:0x9ffdu;
    assert(r.raw_valid && r.pd.first_flush==expected && r.pd.clock_sampled && r.pd.observed==1);
}
int main(int argc,char **argv)
{
    assert(argc==2);
    scenario=(unsigned)(argv[1][0]-'0');
    native_profile(1);mic=1;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    p16(env+84,8);ws63_turn_arm_locked(env,1,11,4);
    assert(!ws63_turn_closed(11,1));
    assert(evt_task_gle_iob_isr_cbk(5,env,info)==29);
    assert(evt_task_gle_iob_isr_cbk(10,other,info)==29);
    submit(0,1);dispatch(0,9);
    clock_at((uintptr_t)evt_task_gle_iob_statistics+2);
    assert(evt_task_gle_iob_flush_and_free_txnode(other,1)==43);
    assert(evt_task_gle_iob_flush_and_free_txnode(env,1)==37);
    assert(earlier==last_node);
    if(scenario==8)p16(env+84,9);
    submit(1,2);dispatch(1,10);dispatch(1,8);
    code=1;assert(evt_task_gle_iob_flush_and_free_txnode(env,1)==37);
    take(1);take(2);
    submit(2,3);dispatch(2,9);
    assert(evt_task_gle_iob_flush_and_free_txnode(env,0)==37);
    returned(0,128);take(3);
    if(!scenario || scenario==8) {
        assert(walk_calls==4 && clock_calls==8 && dispatch_calls==6 && test_calls==2);
    }
    if(scenario==3)dispatch(2,9);
    if(scenario==4)dispatch(768,9);
    if(scenario==5)ws63_turn_arm_locked(other,1,12,5);
    if(scenario==6)ws63_turn_retire_locked(env,12,4);
    ws63_turn_retire_locked(env,11,4);
    irq=1;assert(!ws63_turn_closed(11,1));irq=0;
    assert(!ws63_turn_closed(11,2) && !ws63_turn_closed(12,1));
    const ws63_turn_log *l=ws63_turn_closed(11,1);
    assert(l && l->count==3 && l->installation==4 && !depth);
    if(!scenario) {
        const uint16_t want[3][6]={{0x8081,0xc000,0x4000,4,0x1c01,0x9ffd},
            {0x80c8,0xb944,0x4000,4,0xac02,0x9ffd},{0x8081,0xc000,0x4000,4,0x0803,0x9ffd}};
        assert(!l->errors && !l->overflow && !memcmp(l->rows,want,sizeof(want)));
    } else if(scenario==8)assert(!l->errors && l->rows[0][5]==0x9ffdu && l->rows[1][5]==0x9ffeu);
    else if(scenario==4)assert(l->overflow);
    else assert(l->errors);
    retired_close();
    return 0;
}
