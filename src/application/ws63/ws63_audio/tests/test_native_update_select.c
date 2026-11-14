/* Actual selector + wire/update preparation, modeled cursor/lifecycle only.
 * Real native-cursor integration is also in test_native_config.c. */
#include "ws63_native_iob_update.h"
#include "audio_iob_update.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static ws63_native_channel channel;
static ws63_native_iob_update selector;
static ws63_iob_schedule_position positions[2];
static unsigned calls,in_irq,mutation,reenter;
static long task=15;
static audio_result read_result;
int osal_in_interrupt(void) { return (int)in_irq; }
long osal_get_current_tid(void) { return task; }
audio_result ws63_native_iob_schedule_position(uint16_t handle,uint32_t gen,uint32_t installation,
    ws63_iob_schedule_position *out)
{
    assert(handle==4 && gen==9 && installation==3 && calls<2);
    if(read_result)return read_result;
    *out=positions[calls++];
    if(reenter) {
        audio_iob_wire unused;uint64_t ordinal;
        assert(ws63_native_iob_update_choose(&selector,&channel.wire,1,7,&unused,&ordinal)==AUDIO_E_CONTEXT);
    }
    if(mutation && calls==1) {
        if(mutation==1)channel.stop_requested=1;
        if(mutation==2)++channel.epoch;
        if(mutation==3)++channel.build.map_installation;
    }
    return AUDIO_OK;
}
static audio_iob_wire old_wire(void)
{
    return (audio_iob_wire){.set_id=2,.group_id=3,.instant=AUDIO_RADIO_MASK-77u,.slot=4,
        .group_interval=80,.event_interval=46,.events=1,.intra_us=125,.inter_us=125,
        .receiver_order=1,.first_id=0x123456,.second_id=0x123456,
        .first_sdu=320,.second_sdu=320,.first_pdu=320,.second_pdu=320,
        .first_period_us=10000,.second_period_us=10000,.first_max_time=23,.second_max_time=23,
        .first_new_packets=1,.second_new_packets=1,.first_flush=1,.second_flush=1,
        .first_feedback=26,.second_feedback=7};
}
static void setup(unsigned role,uint64_t next)
{
    memset(&selector,0,sizeof(selector));calls=in_irq=mutation=reenter=0;task=15;read_result=AUDIO_OK;
    channel=(ws63_native_channel){.state=WS63_CHANNEL_LINK_READY,.task=15,.generation=9,
        .epoch=7,.handle=4,.acb=0,.owned=1,.wire=old_wire()};
    channel.plan.config=(ws63_native_iob_config){.generation=9,.parent_acb=0,.role=(uint8_t)role,.group_ticks=80};
    channel.build.map_installation=3;
    positions[0]=positions[1]=(ws63_iob_schedule_position){.next_group=next,.tx_counter=next+100u,
        .generation=9,.installation=3,.handle=4,.parent_acb=0,.role=(uint8_t)role,.next_event=(uint16_t)next};
}
static void bind(void)
{
    const ws63_iob_update_window w={1,8,32};
    assert(ws63_native_iob_update_select_bind(&selector,&channel,&w)==AUDIO_OK && calls==1);calls=0;
}
static audio_iob_wire indication(uint64_t ordinal)
{
    return (audio_iob_wire){.set_id=2,.group_id=3,.tag=7,
        .instant=(uint32_t)((channel.wire.instant+ordinal*channel.wire.group_interval)&AUDIO_RADIO_MASK),
        .update_offset=channel.wire.group_interval};
}
static void reject_choose(audio_result expected)
{
    audio_iob_wire out,canary;memset(&canary,0xa5,sizeof(canary));out=canary;uint64_t ordinal=UINT64_MAX;
    audio_result actual=ws63_native_iob_update_choose(&selector,&channel.wire,1,7,&out,&ordinal);
    if(actual!=expected)fprintf(stderr,"choose actual=%d expected=%d calls=%u next=%llu role=%u mutation=%u\n",
        actual,expected,calls,(unsigned long long)positions[0].next_group,positions[0].role,mutation);
    assert(actual==expected);
    assert(!memcmp(&out,&canary,sizeof(out)) && ordinal==UINT64_MAX && !selector.busy);
}
static void reject_resolve(const audio_iob_wire *u,audio_result expected)
{
    uint64_t ordinal=UINT64_MAX;
    assert(ws63_native_iob_update_resolve(&selector,&channel.wire,1,u,&ordinal)==expected &&
        ordinal==UINT64_MAX && !selector.busy);
}
static audio_iob_update_owner completed(uint64_t last,uint32_t period)
{
    audio_iob_update_owner o={.generation=9,.iso_epoch=7,.revision=selector.revision+1u,
        .procedure_revision=selector.revision,.bound=1,.finished=1,.applied=1,.prepared_valid=1,
        .identity_floor_valid=1,.armed=1,.sent=1,.acked=1,.sequence=selector.control_sequence+1u,
        .received=channel.plan.config.role,.origin_group=last+1u,.tag=7,.role=channel.plan.config.role};
    selector.control_sequence=o.sequence;selector.control_acked=1;
    o.tx_opcode=selector.control_opcode=o.role?AUDIO_IOB_UPDATE_REQ:AUDIO_IOB_UPDATE_IND;
    o.ops.user=&selector;o.current=channel.wire;
    uint32_t at=(uint32_t)((channel.wire.instant+(last-selector.origin_group)*channel.wire.group_interval)&AUDIO_RADIO_MASK);
    o.indication=(audio_iob_wire){.set_id=2,.group_id=3,.tag=7,.instant=at,.update_offset=channel.wire.group_interval};
    o.current.instant=(at+channel.wire.group_interval)&AUDIO_RADIO_MASK;o.current.group_interval=period;
    o.prepared.establish=o.current;o.prepared.last_old_group=last;o.prepared.last_old_tick=at;o.prepared.effective_tick=o.current.instant;
    o.observed=(audio_iob_update_readback){.generation=9,.iso_epoch=7,.old_revision=selector.revision,
        .new_revision=o.revision,.effective_tick=o.current.instant,.last_old_group=last,
        .tx_identity_before=last+100u,.tx_identity_after=last+101u,.rx_identity_before=last+1000u,.rx_identity_after=last+1001u};
    size_t bytes=0;assert(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&o.current,o.observed.establish,56,&bytes)==AUDIO_OK);
    o.tx_identity_floor=last+101u;o.rx_identity_floor=last+1001u;
    channel.origin_group=o.origin_group;channel.wire=o.current;channel.plan.config.group_ticks=(uint16_t)period;
    channel.plan.plan.negotiated=o.current;channel.plan.plan.generation=9;channel.plan.plan.group_ticks=(uint16_t)period;
    positions[0].next_group=positions[1].next_group=last+2u;
    positions[0].next_event=positions[1].next_event=(uint16_t)(last+2u);
    positions[0].tx_counter=positions[1].tx_counter=last+102u;calls=0;
    return o;
}
static void commits(void)
{
    const uint64_t old_groups[]={108,65540,(UINT64_C(1)<<30)+17};
    for(unsigned role=0;role<2;role++)for(unsigned j=0;j<3;j++) {
        setup(role,old_groups[j]-8u);bind();audio_iob_update_owner o=completed(old_groups[j],160);
        assert(ws63_native_iob_update_commit(&selector,&o)==AUDIO_OK && selector.revision==2 && selector.origin_group==old_groups[j]+1u && o.finished);
        audio_iob_wire u;uint64_t ordinal=0;calls=0;
        uint32_t expected=(o.current.instant+9u*160u)&AUDIO_RADIO_MASK;
        if(!role) {
            assert(ws63_native_iob_update_choose(&selector,&channel.wire,2,7,&u,&ordinal)==AUDIO_OK && ordinal==old_groups[j]+10u && u.instant==expected);
        } else {
            u=(audio_iob_wire){.set_id=2,.group_id=3,.tag=7,.instant=expected,.update_offset=160};
            assert(ws63_native_iob_update_resolve(&selector,&channel.wire,2,&u,&ordinal)==AUDIO_OK && ordinal==old_groups[j]+10u);
        }
        /* A second completed incarnation preserves the GLOBAL counter. */
        o=completed(old_groups[j]+10u,80);
        assert(ws63_native_iob_update_commit(&selector,&o)==AUDIO_OK && selector.revision==3 && selector.origin_group==old_groups[j]+11u);
        calls=0;assert(ws63_native_iob_update_commit(&selector,&o)==AUDIO_E_STALE && !calls);
        calls=0;positions[0].next_group=selector.origin_group-1u;positions[0].next_event=(uint16_t)positions[0].next_group;
        if(!role)assert(ws63_native_iob_update_choose(&selector,&channel.wire,3,7,&u,&ordinal)==AUDIO_E_DATA);
    }
    setup(1,100);bind();audio_iob_update_owner unsolicited=completed(108,160);
    unsolicited.sent=unsolicited.acked=0;unsolicited.tx_opcode=0;
    selector.control_sequence=0;selector.control_acked=0;selector.control_opcode=0;
    assert(ws63_native_iob_update_commit(&selector,&unsolicited)==AUDIO_OK);
    for(unsigned mutation_kind=0;mutation_kind<31;mutation_kind++) {
        setup(0,100);bind();audio_iob_update_owner o=completed(108,160);
        audio_result expected=AUDIO_E_DATA;
        switch(mutation_kind) {
        case 0:o.active=1;expected=AUDIO_E_BUSY;break;
        case 1:o.finished=0;expected=AUDIO_E_BUSY;break;
        case 2:o.result=AUDIO_E_TIMEOUT;expected=AUDIO_E_STATE;break;
        case 3:o.applied=0;expected=AUDIO_E_STATE;break;
        case 4:o.generation++;expected=AUDIO_E_STALE;break;
        case 5:o.origin_group++;expected=AUDIO_E_STALE;break;
        case 6:o.revision++;expected=AUDIO_E_STALE;break;
        case 7:o.prepared.last_old_tick++;break;
        case 8:o.observed.establish[10]^=1;break;
        case 9:channel.wire.first_sdu--;expected=AUDIO_E_STALE;break;
        case 10:channel.plan.plan.negotiated.first_sdu--;expected=AUDIO_E_STALE;break;
        case 11:positions[0].next_group=109;positions[0].next_event=109;expected=AUDIO_E_BUSY;break;
        case 12:positions[0].tx_counter=200;expected=AUDIO_E_BUSY;break;
        case 13:positions[1].next_group=109;positions[1].next_event=109;break;
        case 14:positions[1].tx_counter=200;break;
        case 15:mutation=1;expected=AUDIO_E_STATE;break;
        case 16:mutation=2;expected=AUDIO_E_STALE;break;
        case 17:selector.control_owned=1;expected=AUDIO_E_BUSY;break;
        case 18:task=16;expected=AUDIO_E_CONTEXT;break;
        case 19:in_irq=1;expected=AUDIO_E_CONTEXT;break;
        case 20:o.indication.instant++;break;
        case 21:o.indication.update_offset++;break;
        case 22:o.tx_identity_floor++;break;
        case 23:o.rx_identity_floor++;break;
        case 24:o.armed=0;expected=AUDIO_E_STATE;break;
        case 25:o.acked=0;expected=AUDIO_E_STATE;break;
        case 26:o.sequence++;expected=AUDIO_E_STALE;break;
        case 27:selector.control_acked=0;expected=AUDIO_E_STALE;break;
        case 28:selector.control_opcode=0x25;expected=AUDIO_E_STALE;break;
        case 29:o.needs_parent_close=1;expected=AUDIO_E_STATE;break;
        default:channel.origin_group++;expected=AUDIO_E_STALE;break;
        }
        ws63_native_iob_update before=selector;
        assert(ws63_native_iob_update_commit(&selector,&o)==expected && !memcmp(&selector,&before,sizeof(selector)));
    }
}
int main(int argc,char **argv)
{
    if(argc==2 && !strcmp(argv[1],"commit")) {commits();return 0;}assert(argc==1);
    const uint64_t nexts[]={1,65535,65536,(UINT64_C(1)<<30)/80u+37u,UINT64_C(50000000)};
    for(unsigned i=0;i<sizeof(nexts)/sizeof(nexts[0]);i++) {
        setup(0,nexts[i]);bind();audio_iob_wire u;uint64_t selected=0;
        assert(ws63_native_iob_update_choose(&selector,&channel.wire,1,7,&u,&selected)==AUDIO_OK && calls==2);
        audio_iob_wire expected=indication(nexts[i]+8u);
        assert(selected==nexts[i]+8u && !memcmp(&u,&expected,sizeof(u)));
        audio_iob_wire p=channel.wire;p.tag=7;audio_iob_update_preparation prepared;
        assert(audio_iob_update_prepare(&channel.wire,selected,AUDIO_IOB_PARAMETERS_REQ,&p,&u,&prepared)==AUDIO_OK &&
            prepared.last_old_group==selected && prepared.effective_tick==((u.instant+80u)&AUDIO_RADIO_MASK));
        setup(1,nexts[i]);bind();selected=0;
        assert(ws63_native_iob_update_resolve(&selector,&channel.wire,1,&u,&selected)==AUDIO_OK && selected==nexts[i]+8u && calls==2);
        /* Peer offset is preserved, never replaced by local choose policy. */
        u.update_offset=160;calls=0;
        assert(ws63_native_iob_update_resolve(&selector,&channel.wire,1,&u,&selected)==AUDIO_OK && u.update_offset==160);
    }
    /* Every position in T's window, endpoints included; no wrapped division. */
    for(uint64_t i=1;i<=32;i++) {
        setup(1,65536);bind();audio_iob_wire u=indication(65536u+i);uint64_t n=0;
        assert(ws63_native_iob_update_resolve(&selector,&channel.wire,1,&u,&n)==AUDIO_OK && n==65536u+i);
    }
    for(unsigned side=0;side<2;side++) {
        setup(side,100);bind();audio_iob_wire u=indication(100);
        if(side)reject_resolve(&u,AUDIO_E_STALE);else reject_resolve(&u,AUDIO_E_STATE);
        calls=0;u=indication(133);if(side)reject_resolve(&u,AUDIO_E_STALE);
    }
    setup(1,100);bind();reject_choose(AUDIO_E_STATE);
    for(unsigned which=1;which<=3;which++) {
        setup(0,100);bind();mutation=which;
        reject_choose(which==1?AUDIO_E_STATE:AUDIO_E_STALE);
    }
    setup(0,100);bind();positions[1].next_group=108;positions[1].next_event=108;
    reject_choose(AUDIO_E_BUSY); /* selected108 now violates minimum1 */
    setup(0,100);bind();positions[1].next_group=99;positions[1].next_event=99;reject_choose(AUDIO_E_DATA);
    setup(0,100);bind();positions[1].tx_counter=0;reject_choose(AUDIO_E_DATA);
    setup(0,100);bind();positions[1].installation=4;reject_choose(AUDIO_E_DATA);
    setup(0,100);bind();positions[1].role=1;reject_choose(AUDIO_E_DATA);
    setup(0,100);bind();positions[1].next_event=0;reject_choose(AUDIO_E_DATA);
    setup(0,100);bind();read_result=AUDIO_E_BUSY;reject_choose(AUDIO_E_BUSY);
    setup(0,UINT64_MAX-1u);bind();reject_choose(AUDIO_E_DATA);
    setup(0,UINT64_MAX/80u);bind();reject_choose(AUDIO_E_DATA);
    setup(0,100);bind();task=16;reject_choose(AUDIO_E_CONTEXT);
    setup(0,100);bind();in_irq=1;reject_choose(AUDIO_E_CONTEXT);
    setup(0,100);bind();reenter=1;
    audio_iob_wire out;uint64_t n=0;
    assert(ws63_native_iob_update_choose(&selector,&channel.wire,1,7,&out,&n)==AUDIO_OK && n==108);
    setup(0,100);bind();channel.wire.first_sdu=319;reject_choose(AUDIO_E_STALE);
    setup(0,100);bind();channel.origin_group=33;reject_choose(AUDIO_E_STALE);
    setup(0,100);bind();channel.plan.config.group_ticks=160;reject_choose(AUDIO_E_STALE);
    setup(0,100);bind();assert(ws63_native_iob_update_choose(&selector,&channel.wire,2,7,&out,&n)==AUDIO_E_STALE);
    setup(0,100);bind();assert(ws63_native_iob_update_choose(&selector,&channel.wire,1,16,&out,&n)==AUDIO_E_ARGUMENT);
    setup(0,100);bind();audio_iob_wire before=channel.wire;
    assert(ws63_native_iob_update_choose(&selector,&channel.wire,1,7,&channel.wire,&n)==AUDIO_E_ARGUMENT && !memcmp(&channel.wire,&before,sizeof(before)));
    assert(ws63_native_iob_update_choose(&selector,&channel.wire,1,7,&out,(uint64_t *)&out)==AUDIO_E_ARGUMENT);
    setup(1,100);bind();audio_iob_wire u=indication(108);u.group_id=4;reject_resolve(&u,AUDIO_E_STALE);
    setup(1,100);bind();u=indication(108);u.update_offset=8000;reject_resolve(&u,AUDIO_E_UNSUPPORTED);
    setup(1,100);bind();u=indication(108);u.tag=16;reject_resolve(&u,AUDIO_E_DATA);
    /* Bind fails atomically, and a live binding is never silently reused. */
    const ws63_iob_update_window invalids[]={{0,8,32},{2,1,32},{1,33,32},{1,8,65}};
    for(unsigned i=0;i<sizeof(invalids)/sizeof(invalids[0]);i++) {
        setup(0,1);assert(ws63_native_iob_update_select_bind(&selector,&channel,&invalids[i])==AUDIO_E_ARGUMENT && !selector.bound && !selector.channel);
    }
    setup(0,1);bind();const ws63_iob_update_window w={1,8,32};
    assert(ws63_native_iob_update_select_bind(&selector,&channel,&w)==AUDIO_E_BUSY);
    setup(0,1);channel.origin_group=33;assert(ws63_native_iob_update_select_bind(&selector,&channel,&w)==AUDIO_E_STALE && !selector.bound);
    setup(0,1);channel.wire.slot=3;assert(ws63_native_iob_update_select_bind(&selector,&channel,&w)==AUDIO_E_UNSUPPORTED);
    setup(0,1);channel.state=WS63_CHANNEL_STOPPING;assert(ws63_native_iob_update_select_bind(&selector,&channel,&w)==AUDIO_E_STATE && !selector.bound);
    setup(0,1);read_result=AUDIO_E_BUSY;assert(ws63_native_iob_update_select_bind(&selector,&channel,&w)==AUDIO_E_BUSY && !selector.bound);
    puts("native update selection: real-ordinal window, roles, wrap, stale computation and atomic outputs PASS (MODEL ONLY)");
    return 0;
}
