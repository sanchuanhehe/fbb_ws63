/* Actual control callback/trace functions; SDK/clock/retirement are fixtures. */
#define TEST_PARENT_ENTRY 1
#define main legacy_control_models
#include "test_control_stop.c"
#undef main
static unsigned connections_posted;
audio_result audio_service_properties_post_connection(uint16_t conn,int connected,uint32_t gen)
{ if(conn==7){assert(connected && gen==5);return AUDIO_OK;}
  assert(conn==19 && (connected==0 || connected==1) && gen==generation);++connections_posted;return AUDIO_OK; }
int main(void)
{
    assert(legacy_control_models()==0);
    reset();memset(&parent_entry,0,sizeof(parent_entry));memset(&mailbox,0,sizeof(mailbox));
    generation=7;stage=4;clock_us=100;connections_posted=0;
    sle_addr_t peer={.type=0};memcpy(peer.addr,pcm_peer,6);
    connection(19,&peer,SLE_ACB_STATE_CONNECTED,0,0);
    assert(connections_posted==1 && mailbox.connected && parent_entry.used==1);
    assert(parent_entry.rows[0].kind==PE_CONNECTION && parent_entry.rows[0].a==1 &&
        parent_entry.rows[0].b==0 && parent_entry.rows[0].at==100 && parent_entry.rows[0].connected==0);
    stage=5;clock_us=200;ssap_exchange_info_t p={.mtu_size=251};info(0,19,&p,2);
    assert(parent_entry.used==2 && parent_entry.rows[1].kind==PE_INFO && parent_entry.rows[1].a==2 &&
        parent_entry.rows[1].b==251 && parent_entry.rows[1].connected==1);
    clock_us=300;connection(19,&peer,SLE_ACB_STATE_DISCONNECTED,0,28);
    assert(!mailbox.connected && parent_entry.used==3 && parent_entry.rows[2].b==28);
    fail_prehost_parent_down(1,0);assert(stage==99 && parent_entry.used==4 && parent_entry.rows[3].kind==PE_FAILURE);
    capture_parent=1;parent_print_calls=0;parent_entry_report();
    assert(parent_entry.reported && parent_print_calls==5 && strstr(parent_record,"kind=5"));
    parent_entry_report();assert(parent_print_calls==5);
    parent_entry_mark(PE_RETURN,UINT16_MAX,0,0);assert(parent_entry.used==4 && !parent_entry.omitted);
    capture_parent=0;memset(&parent_entry,0,sizeof(parent_entry));
    irq=1;parent_entry_mark(PE_CONNECTION,19,1,0);assert(parent_entry.invalid==1 && !parent_entry.used);irq=0;
    clock_us=0;parent_entry_mark(PE_REQUEST,UINT16_MAX,0,0);
    assert(parent_entry.zero_clock==1 && parent_entry.used==1 && !parent_entry.rows[0].at);
    clock_us=400;
    for(unsigned i=0;i<10;i++)parent_entry_mark(PE_RETURN,UINT16_MAX,i,0);
    assert(parent_entry.used==8 && parent_entry.omitted==3 && parent_entry.rows[0].kind==PE_REQUEST &&
        parent_entry.rows[7].a==6);
    parent_entry.omitted=UINT32_MAX;parent_entry_mark(PE_RETURN,UINT16_MAX,0,0);
    assert(parent_entry.omitted==UINT32_MAX && parent_entry.used==8);
    puts("actual parent request/callback/info/failure prefix, bounded copy and cold freeze PASS; no RF/causality proof");
    return 0;
}
