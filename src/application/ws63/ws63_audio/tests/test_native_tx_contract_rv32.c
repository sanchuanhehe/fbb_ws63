/* Function-level QEMU composition, NEVER linked into board firmware.
 * Actual ws63_native_tx.c + original Controller017a TXPD constructors.
 * Allocator/clock/MIC query/list/retirement remain explicit fixtures. */
#define WS63_TX_PREFIX_TEST 1
#define main unused_host_models
#define evt_task_gle_iob_prog_tx_node unused_model_program_node
#define evt_task_gle_iob_init_txpd unused_model_init_txpd
#define em_alloc_gle_pri_tx_buff fixture_buffer_alloc
#define em_free_gle_pri_tx_buff fixture_buffer_free
#ifdef WS63_TX_CONTRACT_REAL_COUNTERS
/* Replace arithmetic stubs by the ORIGINAL Controller functions. Only the
 * declared device-memory inputs are fixtures; no production symbol override. */
#define evt_task_gle_iob_cal_basecnt unused_model_cal_basecnt
#define evt_task_gle_iob_get_base unused_model_get_base
#define program fixture_program_unseeded
#else
#define program fixture_program
#endif
#include "test_native_tx.c"
#undef main
#undef evt_task_gle_iob_prog_tx_node
#undef evt_task_gle_iob_init_txpd
#undef em_alloc_gle_pri_tx_buff
#undef em_free_gle_pri_tx_buff
#undef program
#ifdef WS63_TX_CONTRACT_REAL_COUNTERS
#undef evt_task_gle_iob_cal_basecnt
#undef evt_task_gle_iob_get_base
extern uint64_t evt_task_gle_iob_cal_basecnt(uint8_t,uint8_t,void *);
extern uint64_t evt_task_gle_iob_get_base(uint16_t,unsigned);
#endif
#include "ws63_pcm_layout.h"
#include "audio_iob_frame.h"
#include "audio_iob_plan.h"
#include "ws63_audio_periodic.h"
#include "ws63_service_tx.h"

uint16_t g_em_comm_sed_offset=3420; /* SED3616..3812, outside BOTH1532B TX blocks */
volatile uint32_t ws63_contract_counter_checks;
#ifdef WS63_TX_CONTRACT_REAL_COUNTERS
static void native_counter_seed(uint64_t wire,unsigned count)
{
    assert(count && count<=2 && wire<(UINT64_C(1)<<39) && !(wire%count));
    /* START's post-increment software group input is INDEPENDENT from the
     * installed SED TX base. This seeds declared memory, not a running ES/EEQ. */
    uint64_t group=wire/count+1u;
    p16(env+164,(uint16_t)group);
    uint32_t lo=(uint32_t)(group>>16),hi=(uint32_t)(group>>48);
    memcpy(env+232,&lo,4);memcpy(env+236,&hi,4);
    uint8_t *sed=ws63_test_em+g_em_comm_sed_offset+196;
    p16(sed+64,(uint16_t)wire);p16(sed+66,(uint16_t)(wire>>16));sed[68]=(uint8_t)((wire>>32)|0x80u);
    uint64_t rx=wire^UINT64_C(0x1555555555);
    p16(sed+70,(uint16_t)rx);p16(sed+72,(uint16_t)(rx>>16));sed[74]=(uint8_t)((rx>>32)|0x80u);
}
static void fixture_program(void)
{
    native_counter_seed(counter-env[353],env[353]);fixture_program_unseeded();
}
static void native_counter_boundaries(void)
{
    const uint64_t values[]={0,2,65534,65536,UINT64_C(0xfffffffe),UINT64_C(0x100000000),
        (UINT64_C(1)<<39)-4u,(UINT64_C(1)<<39)-2u};
    uint8_t saved_env[sizeof(env)],saved_sed[196];
    uint8_t *sed=ws63_test_em+g_em_comm_sed_offset+196;
    memcpy(saved_env,env,sizeof(env));memcpy(saved_sed,sed,sizeof(saved_sed));
    for(unsigned count=1;count<=2;count++)for(unsigned i=0;i<sizeof(values)/sizeof(values[0]);i++) {
        uint64_t wire=values[i];native_counter_seed(wire,count);
        uint8_t before_env[sizeof(env)],before_sed[196];
        memcpy(before_env,env,sizeof(env));memcpy(before_sed,sed,sizeof(before_sed));
        assert(evt_task_gle_iob_get_base(1,0)==wire);
        assert(evt_task_gle_iob_get_base(1,1)==(wire^UINT64_C(0x1555555555)));
        assert(evt_task_gle_iob_cal_basecnt(1,(uint8_t)count,env)==wire+count);
        assert(!memcmp(before_env,env,sizeof(env)) && !memcmp(before_sed,sed,sizeof(before_sed)));
        ++ws63_contract_counter_checks;
    }
    memcpy(env,saved_env,sizeof(env));memcpy(sed,saved_sed,sizeof(saved_sed));
}
#endif
volatile uint32_t ws63_contract_status,ws63_contract_line,ws63_contract_case;
volatile uint32_t ws63_contract_offset,ws63_contract_raw,ws63_contract_length;
volatile uint32_t ws63_contract_captures,ws63_contract_restores;
volatile uint32_t ws63_contract_submit_result,ws63_contract_unchanged;
uint8_t ws63_contract_overlap_before[322],ws63_contract_overlap_after[322];
uint8_t ws63_contract_payload[1443],ws63_contract_pd[28],ws63_contract_before[28];
volatile uint32_t ws63_contract_input_version;
/* Software-composition inputs, NEVER an enabled WS63 wire-mode selection.
 * The test explicitly supplies an adaptation body as opaque native data.
 * A real backend must first prove whether silicon generates/strips that body. */
volatile uint32_t ws63_contract_sdu_length,ws63_contract_body_length;
volatile uint32_t ws63_contract_fragment,ws63_contract_ordinal,ws63_contract_decoded;
static uint8_t periodic_sdu[1440],periodic_body[1443];
uint8_t ws63_contract_pair_body[2][163],ws63_contract_pair_pd[2][28];
uint32_t ws63_contract_pair_values[8];
uint64_t ws63_contract_pair_window[10];
uint32_t ws63_contract_sdu_completed[3];
uint32_t ws63_contract_direct_values[2];
uint64_t ws63_contract_rx_identity[4]; /* base, PDU origin, logical SDU, callback sequence */
uint16_t ws63_contract_layout[7]; /* explicit model extents; not board readback */
static ws63_service_tx pair_tx_sdus;
static uint32_t pair_public_ticket=99,pair_public_generation=21;
static uint8_t pair_input_body[2][163];
static audio_periodic_rx pair_receiver;
static unsigned pair_received;
static void pattern(uint8_t *,unsigned);
static void program(void);
static void direct_window(const ws63_native_tx_pair_window *);
static void pair_snapshot_close(void);
static void no_credit_debt(unsigned,unsigned);
static void complete(void);
static void pair_complete(unsigned bound)
{
    while(model_count){last_node=model_prog[0];returned(0,0);}
    for(unsigned n=0;n<2;n++) {
        ws63_native_tx_result r;assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==n+1u);
        if(bound) {
            assert(r.targeted && r.collection_valid && r.collect_after_us==ws63_contract_pair_window[1] &&
                r.collect_through_us==ws63_contract_pair_window[2]);
            ws63_contract_pair_window[5+n]=r.target_wire_counter;
            ws63_contract_pair_window[7+n]=r.wire_counter;ws63_contract_pair_window[9]=r.accepted_us;
        }
        ws63_service_tx_completion done;
        assert(ws63_service_tx_collected(&pair_tx_sdus,&r,&done)==AUDIO_OK && done.ready==(n==1));
        if(done.ready) {
            assert(done.generation==pair_public_generation && done.ticket==pair_public_ticket);
            ++ws63_contract_sdu_completed[0];ws63_contract_sdu_completed[1]=done.ticket;
            ws63_contract_sdu_completed[2]=(uint32_t)done.result;
        }
    }
    assert(ws63_service_tx_quiet(&pair_tx_sdus)==AUDIO_OK);
}
static void clean(void);
static audio_result pair_clock(void *u,uint64_t *out) { (void)u;*out=clock_us;return AUDIO_OK; }
static void pair_receive(void *u,audio_stream_handle stream,const uint8_t *pcm,const audio_rx_info *info)
{
    (void)u;assert(!irq && !depth && stream.generation==21 && stream.id==2 && pair_receiver.busy &&
        info->status==AUDIO_RX_VALID && info->length==320 && !memcmp(pcm,periodic_sdu,320) &&
        info->sequence==(uint16_t)ws63_contract_rx_identity[2]);
    ws63_contract_rx_identity[3]=info->sequence;++pair_received;
}
static void pair_program(void)
{
    unsigned before=programs;fixture_program();assert(programs==before+2);
    for(unsigned n=0;n<2;n++) {
        const uint8_t *pd=ws63_test_em+64+28u*n;uint16_t offset=u16(buffers[n]+4);
        ws63_pcm_layout_meta m={.index=(uint16_t)n,.length=163,.buffer_offset=offset,
            .raw_length=(uint16_t)(u16(pd+24)&0x7ffu)};
        ws63_pcm_layout_capture(WS63_LAYOUT_TX,&m,ws63_test_em+offset,g_em_size-offset);
        memcpy(ws63_contract_pair_body[n],ws63_test_em+offset,163);
        memcpy(ws63_contract_pair_pd[n],pd,28);
    }
}
static void pair_decode(uint64_t base)
{
    const audio_callbacks cb={.receive=pair_receive};
    assert(audio_periodic_init_timed(&pair_receiver,(audio_stream_handle){21,2},320,160,
        &cb,pair_clock,NULL)==AUDIO_OK);
    const audio_iob_wire accepted={.instant=1000,.group_interval=80,.first_sdu=320,
        .first_pdu=167,.first_period_us=10000,.first_new_packets=2,.first_flush=1};
    const audio_iob_periodic_layout layout={1,1,1,0};audio_iob_periodic_extent mapped;
    assert(audio_iob_periodic_extent_get(320,167,&layout,&mapped)==AUDIO_OK);
    ws63_contract_rx_identity[0]=base;ws63_contract_rx_identity[1]=88;
    for(unsigned reversed=0;reversed<2;reversed++) {
        unsigned n=1u-reversed;
        audio_iob_periodic_identity identity;
        assert(audio_iob_periodic_identify_geometry_at(&accepted,1,&mapped.data,88,0,base,(uint8_t)n,&identity)==AUDIO_OK);
        ws63_contract_rx_identity[2]=identity.sdu;
        assert(audio_periodic_push_identified(&pair_receiver,21,&identity,
            ws63_contract_pair_body[n],163,10000,12000,NULL)==AUDIO_OK);
    }
    clock_us=10000;assert(audio_periodic_poll_timed(&pair_receiver)==AUDIO_OK && pair_received==1);
    assert(audio_periodic_stop(&pair_receiver)==AUDIO_OK);clock_us=1000;
}
static unsigned single_length;
static void single_receive(void *u,audio_stream_handle stream,const uint8_t *pcm,const audio_rx_info *info)
{
    (void)u;assert(!irq && !depth && stream.id==2 && stream.generation==21 && pair_receiver.busy &&
        info->status==AUDIO_RX_VALID && info->length==single_length && info->sequence==5 &&
        !memcmp(pcm,periodic_sdu,single_length));
    ws63_contract_rx_identity[3]=info->sequence;++pair_received;
}
static void single_decode(void)
{
    const audio_callbacks cb={.receive=single_receive};
    assert(audio_periodic_init_timed(&pair_receiver,(audio_stream_handle){21,2},320,320,&cb,pair_clock,NULL)==AUDIO_OK);
    const audio_iob_wire accepted={.instant=1000,.group_interval=80,.first_sdu=320,
        .first_pdu=327,.first_period_us=10000,.first_new_packets=1,.first_flush=1};
    const audio_iob_periodic_geometry geometry={320,320};audio_iob_periodic_identity identity;
    assert(audio_iob_periodic_identify_geometry_at(&accepted,1,&geometry,94,0,99,0,&identity)==AUDIO_OK && identity.sdu==5);
    ws63_contract_rx_identity[0]=99;ws63_contract_rx_identity[1]=94;ws63_contract_rx_identity[2]=5;
    assert(audio_periodic_push_identified(&pair_receiver,21,&identity,ws63_contract_payload,
        (size_t)single_length+3u,10000,12000,NULL)==AUDIO_OK);
    clock_us=10000;assert(audio_periodic_poll_timed(&pair_receiver)==AUDIO_OK && pair_received==1);
    assert(audio_periodic_stop(&pair_receiver)==AUDIO_OK);clock_us=1000;
}
static void single_collect(void)
{
    if(model_count){last_node=model_prog[0];returned(0,0);}
    ws63_native_tx_result value;assert(ws63_native_tx_take(1,11,&value)==AUDIO_OK && value.ticket==1 &&
        value.targeted && value.collection_valid && value.target_wire_counter==ws63_contract_pair_window[0] &&
        value.collect_after_us==ws63_contract_pair_window[1] && value.collect_through_us==ws63_contract_pair_window[2]);
    ws63_contract_pair_window[5]=value.target_wire_counter;
    if(value.raw_valid)ws63_contract_pair_window[7]=value.wire_counter;
    ws63_contract_pair_window[9]=value.accepted_us;
    ws63_service_tx_completion done;assert(ws63_service_tx_collected(&pair_tx_sdus,&value,&done)==AUDIO_OK &&
        done.ready && done.generation==pair_public_generation && done.ticket==pair_public_ticket);
    ++ws63_contract_sdu_completed[0];ws63_contract_sdu_completed[1]=done.ticket;
    ws63_contract_sdu_completed[2]=(uint32_t)done.result;
    assert(ws63_service_tx_quiet(&pair_tx_sdus)==AUDIO_OK);
}
static void single_composition(unsigned kind)
{
    assert(kind>=66 && kind<=74);pattern(periodic_sdu,320);single_length=kind==67?1u:kind==68?0u:320u;
    assert(ws63_native_tx_open(1,11,(uint16_t)(kind==69?322:323))==AUDIO_OK);
    memcpy(ws63_contract_before,ws63_test_em+64,28);
    const audio_iob_periodic_layout layout={1,1,1,(uint8_t)(mic?4:0)};audio_iob_periodic_extent mapped;
    assert(audio_iob_periodic_extent_get(320,327,&layout,&mapped)==AUDIO_OK);
    const uint16_t recorded[]={mapped.pdu_limit,mapped.body_bytes,mapped.pdu_bytes,mapped.body_with_mic_bytes,
        mapped.phy_data_bytes,mapped.data.max_fragment_data_bytes,mapped.fragments};
    memcpy(ws63_contract_layout,recorded,sizeof(recorded));
    ws63_native_tx_pair_window w={.target={99,500,2000,1},.received_before_us=900,.received_after_us=950};
    ws63_service_tx_sdu r={.geometry=mapped.data,.data=single_length?periodic_sdu:NULL,.window=&w,
        .generated_us=900,.deadline_us=10000,.parent=11,.generation=21,.ticket=99,.part_ticket={1,0},.handle=1,
        .length=(uint16_t)single_length};
    if(kind==69)r.length=1;
    if(kind==70)r.data=ws63_test_em+512;
    if(kind==71){for(unsigned n=0;n<3;n++)clock_values[n]=1000u+n;clock_count=3;clock_cursor=0;w.target.through_us=1001;}
    direct_window(&w);audio_result result=ws63_service_tx_submit_periodic(&pair_tx_sdus,&r);
    ws63_contract_pair_values[0]=(uint32_t)result;clock_count=clock_cursor=0;
    if(kind>=69 && kind<=71) {
        assert(result==(kind==69?AUDIO_E_UNSUPPORTED:kind==70?AUDIO_E_ARGUMENT:AUDIO_E_TIMEOUT));
        no_credit_debt(0,0);
        if(kind!=71)for(unsigned n=512;n<3576;n++)assert(ws63_test_em[n]==0xa5);
    } else {
        assert(result==AUDIO_OK);
        if(kind==72){assert(ws63_native_tx_pause(1,11)==AUDIO_OK);single_collect();}
        else {
            program();assert(ws63_contract_captures==1);
            if(kind==73){assert(ws63_native_tx_pause(1,11)==AUDIO_OK);live=present=0;
                assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);}
            else single_decode();
            single_collect();
            if(kind==74) {
                assert(ws63_native_tx_pause(1,11)==AUDIO_OK && ws63_native_tx_resume(1,11)==AUDIO_OK);
                pair_public_ticket=r.ticket=100;pair_public_generation=r.generation=22;
                r.generated_us=10900;r.deadline_us=20000;clock_us=11000;counter=101;
                w=(ws63_native_tx_pair_window){.target={100,10500,12000,1},.received_before_us=10900,.received_after_us=10950};
                direct_window(&w);memcpy(ws63_contract_before,ws63_test_em+64,28);
                assert(ws63_service_tx_submit_periodic(&pair_tx_sdus,&r)==AUDIO_OK);program();single_collect();
            }
        }
    }
    ws63_contract_direct_values[0]=1;ws63_contract_direct_values[1]=(uint32_t)(ws63_service_tx_quiet(&pair_tx_sdus)==AUDIO_OK);
    assert(ws63_contract_direct_values[1]);pair_snapshot_close();
}
static void pair_snapshot_close(void)
{
    ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
    ws63_contract_pair_values[1]=pair_received;ws63_contract_pair_values[2]=s.submitted;
    ws63_contract_pair_values[3]=s.programmed;ws63_contract_pair_values[4]=s.collected;
    ws63_contract_pair_values[5]=s.free;ws63_contract_pair_values[6]=s.queued;
    ws63_contract_pair_values[7]=s.inflight;
    retired_close();clean();assert(ws63_contract_restores==2 && !depth && !irq);
}
static void direct_window(const ws63_native_tx_pair_window *w)
{
    ws63_contract_pair_window[0]=w->target.counter;ws63_contract_pair_window[1]=w->target.after_us;
    ws63_contract_pair_window[2]=w->target.through_us;ws63_contract_pair_window[3]=w->received_before_us;
    ws63_contract_pair_window[4]=w->received_after_us;
}
static void direct_composition(unsigned kind)
{
    assert(kind>=58 && kind<=65);native_profile(2);pattern(periodic_sdu,320);
    memset(pair_input_body,0xd7,sizeof(pair_input_body)); /* must NOT be staging */
    assert(ws63_native_tx_open(1,11,(uint16_t)(kind==59?162:163))==AUDIO_OK);
    memcpy(ws63_contract_before,ws63_test_em+64,28); /* real pre-construction capture */
    ws63_native_tx_pair_window w={.target={98,500,2000,1},.received_before_us=900,.received_after_us=950};
    const audio_iob_periodic_layout layout={1,1,1,
#ifdef WS63_AUDIO_PCM_SECURE
        4
#else
        0
#endif
    };audio_iob_periodic_extent mapped;
    assert(audio_iob_periodic_extent_get(320,167,&layout,&mapped)==AUDIO_OK);
    const uint16_t recorded[]={mapped.pdu_limit,mapped.body_bytes,mapped.pdu_bytes,
        mapped.body_with_mic_bytes,mapped.phy_data_bytes,mapped.data.max_fragment_data_bytes,mapped.fragments};
    memcpy(ws63_contract_layout,recorded,sizeof(recorded));
    ws63_service_tx_sdu r={.geometry=mapped.data,.data=periodic_sdu,.window=&w,
        .generated_us=900,.deadline_us=10000,.parent=11,.generation=21,.ticket=99,.part_ticket={1,2},.handle=1,.length=320};
    if(kind==60)r.data=ws63_test_em+512;
    if(kind==61){for(unsigned n=0;n<4;n++)clock_values[n]=1000u+n;clock_count=4;clock_cursor=0;w.target.through_us=1002;}
    if(kind==65)r.sdu_in_group=32;
    direct_window(&w);audio_result result=ws63_service_tx_submit_periodic(&pair_tx_sdus,&r);
    ws63_contract_pair_values[0]=(uint32_t)result;clock_count=clock_cursor=0;
    if(kind==59 || kind==60 || kind==61 || kind==65) {
        assert(result==(kind==59?AUDIO_E_UNSUPPORTED:kind==61?AUDIO_E_TIMEOUT:AUDIO_E_ARGUMENT));no_credit_debt(0,0);
        if(kind!=61)for(unsigned n=512;n<3576;n++)assert(ws63_test_em[n]==0xa5);
    } else {
        assert(result==AUDIO_OK);
        if(kind==62){assert(ws63_native_tx_pause(1,11)==AUDIO_OK);pair_complete(1);}
        else {
            pair_program();
            if(kind==63){assert(ws63_native_tx_pause(1,11)==AUDIO_OK);live=present=0;
                assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);pair_complete(1);}
            else {pair_decode(98);pair_complete(1);}
            if(kind==64) {
                assert(ws63_native_tx_pause(1,11)==AUDIO_OK && ws63_native_tx_resume(1,11)==AUDIO_OK);
                pair_public_ticket=r.ticket=100;pair_public_generation=r.generation=22;
                r.generated_us=10900;r.deadline_us=20000;clock_us=11000;counter=102;
                w=(ws63_native_tx_pair_window){.target={100,10500,12000,1},.received_before_us=10900,.received_after_us=10950};
                direct_window(&w);assert(ws63_service_tx_submit_periodic(&pair_tx_sdus,&r)==AUDIO_OK);pair_program();pair_complete(1);
            }
        }
    }
    for(unsigned n=0;n<sizeof(pair_input_body);n++)assert(((uint8_t *)pair_input_body)[n]==0xd7);
    ws63_contract_direct_values[0]=1;ws63_contract_direct_values[1]=(uint32_t)(ws63_service_tx_quiet(&pair_tx_sdus)==AUDIO_OK);
    assert(ws63_contract_direct_values[1]);pair_snapshot_close();
}
static void pair_composition(unsigned kind)
{
    unsigned bound=kind>=50;
    native_profile(2);if(kind==49)native_profile(1);
    pattern(periodic_sdu,320);const audio_iob_periodic_geometry geometry={320,160};
    ws63_native_tx_input input[2];
    for(unsigned n=0;n<2;n++) {
        size_t length=0;assert(audio_iob_periodic_sdu_encode(&geometry,0,n,periodic_sdu,320,
            pair_input_body[n],163,&length)==AUDIO_OK && length==163);
        input[n]=(ws63_native_tx_input){.data=pair_input_body[n],.ticket=n+1u,.length=163};
    }
    assert(ws63_native_tx_open(1,11,163)==AUDIO_OK);
    if(kind==43)input[1].length=164;
    if(kind==46){clock_values[0]=1000;clock_values[1]=1001;clock_values[2]=10000;clock_count=3;clock_cursor=0;}
    ws63_native_tx_pair_window window={.target={kind==50?100u:98u,500,2000,1},
        .received_before_us=900,.received_after_us=950};
    if(kind==52 || kind==53) {
        for(unsigned n=0;n<4;n++)clock_values[n]=1000u+n;
        clock_count=4;clock_cursor=0;window.target.through_us=kind==52?1000:1002;
    }
    if(kind==55){window.target.counter=(UINT64_C(1)<<39)-4u;counter=window.target.counter+2u;}
    if(kind==56)window.target.after_us=900;
    if(kind==57)clock_us=2500;
    if(bound) {
        ws63_contract_pair_window[0]=window.target.counter;ws63_contract_pair_window[1]=window.target.after_us;
        ws63_contract_pair_window[2]=window.target.through_us;ws63_contract_pair_window[3]=window.received_before_us;
        ws63_contract_pair_window[4]=window.received_after_us;
    }
    ws63_service_tx_plan plan={.parent=11,.generation=21,.ticket=pair_public_ticket,
        .part={{1,input[0].length},{2,input[1].length}},.count=2};
    ws63_service_tx_lease lease;
    assert(ws63_service_tx_prepare(&pair_tx_sdus,&plan,&lease)==AUDIO_OK);
    audio_result r=bound?ws63_native_tx_submit_pair_window(1,11,input,21,900,10000,&window):
        ws63_native_tx_submit_pair(1,11,input,21,900,10000);
    assert((r==AUDIO_OK?ws63_service_tx_publish(&pair_tx_sdus,&lease):
        ws63_service_tx_abort(&pair_tx_sdus,&lease))==AUDIO_OK);
    ws63_contract_pair_values[0]=(uint32_t)r;clock_count=clock_cursor=0;
    if(kind==43 || kind==46 || kind==49 || kind==52 || kind==53 || kind==56 || kind==57) {
        assert(r==(kind==43?AUDIO_E_ARGUMENT:kind==49?AUDIO_E_UNSUPPORTED:kind==56?AUDIO_E_BUSY:AUDIO_E_TIMEOUT));
        no_credit_debt(0,0);
        if(kind!=46 && kind!=52 && kind!=53)for(unsigned n=512;n<3576;n++)assert(ws63_test_em[n]==0xa5);
    } else {
        assert(r==AUDIO_OK);
        if(kind==51) {
            counter=102;fixture_program();assert(!programs);pair_complete(bound);no_credit_debt(2,0);
        } else if(kind==44) {
            assert(ws63_native_tx_pause(1,11)==AUDIO_OK);pair_complete(bound);no_credit_debt(2,0);
        } else {
            if(kind==50){fixture_program();assert(!programs);counter=102;}
            pair_program();
            for(unsigned n=0;n<2;n++)assert(!memcmp(ws63_contract_pair_body[n],pair_input_body[n],163));
            if(kind==55)pair_complete(bound);
            else if(kind==45) {
                assert(ws63_native_tx_pause(1,11)==AUDIO_OK);live=present=0;
                assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);pair_complete(bound);
            } else {
                pair_decode(bound?window.target.counter:98u);
                pair_complete(bound);
                if(kind==47 || kind==54) {
                    assert(ws63_native_tx_pause(1,11)==AUDIO_OK && ws63_native_tx_resume(1,11)==AUDIO_OK);
                    ++pair_public_ticket;++pair_public_generation;plan.generation=pair_public_generation;plan.ticket=pair_public_ticket;
                    assert(ws63_service_tx_prepare(&pair_tx_sdus,&plan,&lease)==AUDIO_OK);
                    if(bound) {
                        window.target.counter=100;counter=102;
                        assert(ws63_native_tx_submit_pair_window(1,11,input,22,900,10000,&window)==AUDIO_OK);
                        assert(ws63_service_tx_publish(&pair_tx_sdus,&lease)==AUDIO_OK);pair_program();pair_complete(bound);
                    } else {
                        assert(ws63_native_tx_submit_pair(1,11,input,22,900,10000)==AUDIO_OK);
                        assert(ws63_service_tx_publish(&pair_tx_sdus,&lease)==AUDIO_OK);pair_program();pair_complete(bound);
                    }
                }
            }
            no_credit_debt(kind==47 || kind==54?4:2,kind==47 || kind==54?4:2);
        }
    }
    pair_snapshot_close();
}
static uint16_t originals[2];
#ifdef WS63_AUDIO_PCM_TX_PREFIX_MARKER
volatile uint32_t ws63_contract_prefix_used,ws63_contract_prefix_faults;
uint8_t ws63_contract_prefix_snapshot[32]; /* before/marker/retired/after,2x4 each */
#endif

__attribute__((noinline,noreturn)) void ws63_contract_done(void)
{ for(;;)__asm__ volatile ("nop"); }
__attribute__((noreturn)) void __assert_fail(const char *a,const char *b,int line,const char *c)
{ (void)a;(void)b;(void)c;ws63_contract_line=(uint32_t)line;ws63_contract_status=2;ws63_contract_done(); }
void *memcpy(void *d,const void *s,size_t n)
{ uint8_t *a=d;const uint8_t *b=s;for(size_t i=0;i<n;i++)a[i]=b[i];return d; }
void *memset(void *d,int value,size_t n)
{ uint8_t *a=d;for(size_t i=0;i<n;i++)a[i]=(uint8_t)value;return d; }
int memcmp(const void *a,const void *b,size_t n)
{ const uint8_t *x=a,*y=b;for(size_t i=0;i<n;i++)if(x[i]!=y[i])return x[i]<y[i]?-1:1;return 0; }
audio_result ws63_native_iob_secure(uint16_t h,uint32_t gen)
{ assert(depth && h==1 && gen==11);return AUDIO_OK; }
void *em_alloc_gle_pri_tx_buff(void)
{
    uint8_t *p=fixture_buffer_alloc();if(p)originals[p==buffers[0]?0:1]=u16(p+4);return p;
}
void em_free_gle_pri_tx_buff(void *p)
{
    unsigned n=p==buffers[0]?0u:1u;
    assert(u16((uint8_t *)p+4)==originals[n]);++ws63_contract_restores;fixture_buffer_free(p);
}
void *list_tail(const void *q)
{ assert(q==env+252);return model_count?model_prog[model_count-1]:NULL; }
void list_insert_back(void *q,void *node)
{
    assert(q==env+252 && model_count<2 && depth && irq);
#ifdef WS63_AUDIO_PCM_TX_MCS_FROM_SED
    /* Original prog_tx_node must not publish before actual C repairs MCS. */
    assert((ws63_test_em[64+28u*u16((uint8_t *)node+4)+18]&15u)==11u);
#endif
    if(model_count)memcpy(model_prog[model_count-1],&node,sizeof(node));
    memset(node,0,sizeof(node));model_prog[model_count++]=node;last_node=node;++programs;
}
void ws63_pcm_layout_capture(unsigned kind,const ws63_pcm_layout_meta *m,
    const volatile uint8_t *data,size_t available)
{
    assert(kind==WS63_LAYOUT_TX && m && m->length<=sizeof(ws63_contract_payload) && available>=m->length);
    ++ws63_contract_captures;ws63_contract_offset=m->buffer_offset;
    ws63_contract_raw=m->raw_length;ws63_contract_length=m->length;
    for(unsigned i=0;i<m->length;i++)ws63_contract_payload[i]=data[i];
    memcpy(ws63_contract_pd,ws63_test_em+64+28u*m->index,28);
}
static void program(void)
{
    unsigned before=programs;fixture_program();
#ifndef WS63_AUDIO_PCM_LAYOUT_CAPTURE
    /* Formal owner is compiled WITHOUT diagnostic hooks. Observe only after
     * its producer has returned, from the still-owned node published by the
     * real original constructor. No descriptor/PCM write or second sender. */
    if(programs!=before) {
        assert(programs==before+1 && last_node);
        uint16_t index=u16((const uint8_t *)last_node+4),offset=u16(buffers[index]+4);
        const uint8_t *pd=ws63_test_em+64+28u*index;
        ws63_pcm_layout_meta m={.index=index,.length=u16(aux[index]+4),.buffer_offset=offset,
            .raw_length=(uint16_t)(u16(pd+24)&0x7ffu)};
        ws63_pcm_layout_capture(WS63_LAYOUT_TX,&m,ws63_test_em+offset,g_em_size-offset);
    }
#else
    (void)before;
#endif
}
static void clean(void)
{
    ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
    assert(!s.reserved_txpd && !s.reserved_buffers);
    for(unsigned i=0;i<2;i++)assert(!allocated[i] && !buffer_used[i]);
}
static void complete(void)
{
    while(model_count){last_node=model_prog[0];returned(0,0);}
    ws63_native_tx_result r;
    while(ws63_native_tx_take(1,11,&r)==AUDIO_OK)
        assert(r.result==AUDIO_E_TX_UNCONFIRMED || r.result==AUDIO_E_CANCELLED || r.result==AUDIO_E_TIMEOUT);
}
static void pattern(uint8_t *p,unsigned size)
{
    uint32_t seed=0x63fbb831u;
    for(unsigned i=0;i<size;i++){seed=1664525u*seed+1013904223u;p[i]=(uint8_t)(seed>>24);}
}
static void no_credit_debt(unsigned accepted,unsigned programmed)
{
    ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
    assert(s.submitted==accepted && s.programmed==programmed && !s.invalid && !s.counter_faults);
}
static void periodic_composition(unsigned kind)
{
    audio_iob_periodic_geometry g={320,320};
    unsigned fragment=0,ordinal=13,length=320;
    if(kind>=23 && kind<=26){g=(audio_iob_periodic_geometry){640,240};
        fragment=kind==23?0u:kind==24?1u:2u;ordinal=kind==26?31u:7u;
        length=kind==26?1u:640u;}
    if(kind==28){g=(audio_iob_periodic_geometry){1440,1440};length=1440;}
    pattern(periodic_sdu,sizeof(periodic_sdu));
    size_t written=0;
    assert(audio_iob_periodic_sdu_encode(&g,(uint8_t)ordinal,fragment,periodic_sdu,
        length,periodic_body,sizeof(periodic_body),&written)==AUDIO_OK);
    ws63_contract_sdu_length=length;ws63_contract_body_length=(uint32_t)written;
    ws63_contract_fragment=fragment;ws63_contract_ordinal=ordinal;
    /* Raw native input can exceed the PUBLIC business pool; actual block,
     * align4 and MIC bounds still govern storage, not application support. */
    g_em_gle_tx_buff_data_size=(uint16_t)(kind==27?330:1532);
    audio_result opened=ws63_native_tx_open(1,11,(uint16_t)written);
    if(kind==27 && mic){assert(opened==AUDIO_E_UNSUPPORTED);clean();return;}
    assert(opened==AUDIO_OK);
    unsigned offset=u16(buffers[0]+4);
    assert(!(offset&3u));ws63_contract_offset=offset;
    memcpy(ws63_contract_before,ws63_test_em+64,28);
    assert(ws63_native_tx_submit(1,11,1,periodic_body,(uint16_t)written,10000)==AUDIO_OK);
    assert(!memcmp(periodic_body,ws63_test_em+offset,written));
    /* No P-2 write: align the actual BODY start. The business view is +3,
     * which is deliberately not the descriptor address. */
    for(unsigned i=512;i<offset;i++)assert(ws63_test_em[i]==0xa5);
    for(unsigned i=offset+(unsigned)written;i<512u+g_em_gle_tx_buff_data_size;i++)
        assert(ws63_test_em[i]==0xa5);
    if(kind==29){assert(ws63_native_tx_pause(1,11)==AUDIO_OK);complete();no_credit_debt(1,0);goto close;}
    programmed_length=(uint16_t)written;program();
    assert(programs==1 && ws63_contract_captures==1 && !errors);
    assert(ws63_contract_offset==offset && ws63_contract_raw==written+mic*4u);
    assert(u16(ws63_test_em+68)==offset &&
        (u16(ws63_test_em+88)&0x7ffu)==written+mic*4u);
    assert(!memcmp(periodic_body,ws63_contract_payload,written));
    /* A fixture hands the still-owned native bytes to the actual decoder.
     * No RF, RXPD, hardware stripping, reassembly or callback is simulated
     * as successful here; those boundaries have independent test suites. */
    audio_iob_periodic_frame view;
    audio_iob_periodic_shape shape;
    assert(audio_iob_periodic_shape_get(&g,fragment,&shape)==AUDIO_OK);
    assert(audio_iob_periodic_frame_decode(ws63_contract_payload,written,&view)==AUDIO_OK);
    assert(view.sdu_in_group==ordinal && view.segment==shape.segment &&
        view.data==ws63_contract_payload+3 && view.length==written-3u);
    assert(!memcmp(view.data,periodic_sdu+shape.data_offset,view.length));
    ws63_contract_decoded=1;
    if(kind==30){
        unsigned frees=buf_free_calls;
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK);live=present=0;
        assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
        assert(frees==buf_free_calls && u16(buffers[0]+4)==offset);
    }
    complete();no_credit_debt(1,1);
    if(kind==31){
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
        assert(ws63_native_tx_quiescent(1,11)==AUDIO_OK);
        assert(ws63_native_tx_resume(1,11)==AUDIO_OK);
        assert(ws63_native_tx_submit(1,11,2,periodic_body,(uint16_t)written,10000)==AUDIO_OK);
        program();complete();no_credit_debt(2,2);
    }
close:
    retired_close();clean();assert(ws63_contract_restores==2 && !depth && !irq);
}
#ifdef WS63_AUDIO_PCM_TX_PREFIX_MARKER
#define WS63_PREFIX_MARKER_RV32 1
#include "native_prefix_marker_cases.h"
#endif
#ifdef WS63_TX_CONTRACT_FORMAL_CORE
#include "native_pcm_contract.h"
#endif
#ifdef WS63_TX_CONTRACT_TIMED_SDU
#include "native_timed_sdu_contract.h"
#endif
/* One case per fresh VM: immutable capture and static owner are never rearmed
 * by a debugger. arg carries allocation failure step or phase0..3. */
void ws63_contract_run(unsigned kind,unsigned arg)
{
    ws63_contract_case=kind;ws63_contract_input_version=WS63_TX_NATIVE_INPUT_VERSION;
    native_profile(1);p16(env+40,1);
#ifdef WS63_AUDIO_PCM_SECURE
    mic=1;
#endif
    g_em_gle_tx_buff_data_size=(uint16_t)(kind>=20?1532:330);
    memset(ws63_test_em,0xa5,sizeof(ws63_test_em));
    p16(ws63_test_em+g_em_comm_sed_offset+196+168,0x800);
#ifdef WS63_AUDIO_PCM_TX_MCS_FROM_SED
    env[60]=env[61]=2;env[62]=env[63]=4;
    p16(ws63_test_em+g_em_comm_sed_offset+196+92,0x6404);
    p16(ws63_test_em+g_em_comm_sed_offset+196+126,0x3b);
#endif
#ifdef WS63_AUDIO_PCM_TX_PREFIX_MARKER
    assert(kind>=32 && kind<=41);
    if(kind>=32 && kind<=41) {
        memcpy(ws63_contract_before,ws63_test_em+64,28);
        assert(!arg);prefix_case(kind-32);
        const ws63_native_prefix_trace *t=ws63_native_tx_prefix_retired();
        if(t) {
            ws63_contract_prefix_used=1;ws63_contract_prefix_faults=t->faults;
            memcpy(ws63_contract_prefix_snapshot,t->before,8);
            memcpy(ws63_contract_prefix_snapshot+8,t->marker,8);
            memcpy(ws63_contract_prefix_snapshot+16,t->retired,8);
            memcpy(ws63_contract_prefix_snapshot+24,t->after,8);
        }
        goto done;
    }
#elif defined(WS63_AUDIO_PCM_TX_MCS_FROM_SED)
    assert(kind>=22 && kind<=31 && arg==1);
    periodic_composition(kind);goto done;
#elif defined(WS63_TX_CONTRACT_FORMAL_CORE)
    formal_pipeline(kind,arg);goto done;
#elif defined(WS63_TX_CONTRACT_TIMED_SDU)
    timed_sdu_pipeline(kind,arg);goto done;
#elif defined(WS63_TX_CONTRACT_SINGLE_SDU)
    assert(arg<=1);p16(ws63_test_em+g_em_comm_sed_offset+196+168,(uint16_t)(arg?0x800:0));
#ifdef WS63_TX_CONTRACT_REAL_COUNTERS
    if(kind==66 && !arg)native_counter_boundaries();
#endif
    single_composition(kind);goto done;
#elif defined(WS63_TX_CONTRACT_DIRECT_SDU)
#ifdef WS63_TX_CONTRACT_REAL_COUNTERS
    if(kind==58 && !arg)native_counter_boundaries();
#endif
    assert(arg<=1);p16(ws63_test_em+g_em_comm_sed_offset+196+168,(uint16_t)(arg?0x800:0));
    direct_composition(kind);goto done;
#else
    if(kind>=22 && kind<=31){
        assert(arg<=1);p16(ws63_test_em+g_em_comm_sed_offset+196+168,(uint16_t)(arg?0x800:0));
        periodic_composition(kind);goto done;
    }
    if((kind>=42 && kind<=47) || kind==49 || (kind>=50 && kind<=57)) {
        assert(arg<=1);p16(ws63_test_em+g_em_comm_sed_offset+196+168,(uint16_t)(arg?0x800:0));
        pair_composition(kind);goto done;
    }
    uint8_t data[1440];pattern(data,sizeof(data));
    if(kind==9){failed_at=arg;assert(arg>=1 && arg<=4);assert(ws63_native_tx_open(1,11,320)==AUDIO_E_NO_CREDIT);clean();goto done;}
    if(kind==10){
        g_em_gle_tx_buff_data_size=321;assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);clean();goto done;
    }
    if(kind==16){
        g_em_gle_tx_buff_data_size=326;
#if WS63_TX_STORAGE_ALIGNMENT==4u && defined(WS63_AUDIO_PCM_SECURE)
        assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);clean();goto done;
#endif
    }
    if(kind==17){g_em_size=832;assert(ws63_native_tx_open(1,11,320)==AUDIO_E_DATA);clean();goto done;}
    if(kind==14){env[351]=2;assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);clean();goto done;}
    assert(ws63_native_tx_open(1,11,(uint16_t)(kind>=20?1440:320))==AUDIO_OK);
    unsigned offset=u16(buffers[0]+4);ws63_contract_offset=offset;
    memcpy(ws63_contract_before,ws63_test_em+64,28);
    if(kind==11 || kind==18 || kind==19){
        /* Public/native submit cannot borrow its own Controller EM storage.
         * Reject before copying: destination overlaps the preceding source. */
        pattern(ws63_test_em+offset-1,321);
        memcpy(ws63_contract_overlap_before,ws63_test_em+offset-1,322);
        const uint8_t *input=ws63_test_em+(kind==11?offset-1:kind==18?u16(buffers[1]+4):64);
        audio_result r=ws63_native_tx_submit(1,11,1,input,320,10000);
        ws63_contract_submit_result=(uint32_t)r;
        memcpy(ws63_contract_overlap_after,ws63_test_em+offset-1,322);
        ws63_contract_unchanged=(uint32_t)!memcmp(ws63_contract_overlap_before,ws63_contract_overlap_after,322);
        assert(r==AUDIO_E_ARGUMENT && ws63_contract_unchanged);no_credit_debt(0,0);goto close;
    }
    if(kind==3 || kind==4 || kind==12){
        if(kind==12)irq=1;
        audio_result r=ws63_native_tx_submit(1,11,1,data,kind==3?321:320,kind==4?1000:10000);
        irq=0;assert(r==(kind==3?AUDIO_E_ARGUMENT:kind==4?AUDIO_E_TIMEOUT:AUDIO_E_CONTEXT));
        for(unsigned i=0;i<320;i++)assert(ws63_test_em[offset+i]==0xa5);
        no_credit_debt(0,0);goto close;
    }
    unsigned length=kind>=20?1440u:kind==0?1u:kind==1?319u:320u;
    assert(ws63_native_tx_submit(1,11,1,data,(uint16_t)length,10000)==AUDIO_OK);
    assert(!memcmp(data,ws63_test_em+offset,length));
    for(unsigned i=512;i<offset;i++)assert(ws63_test_em[i]==0xa5);
    for(unsigned i=offset+length;i<512u+g_em_gle_tx_buff_data_size;i++)assert(ws63_test_em[i]==0xa5);
    if(kind==6 || kind==21){
        assert(ws63_native_tx_submit(1,11,2,data,(uint16_t)length,10000)==AUDIO_OK);
        assert(ws63_native_tx_submit(1,11,3,data,(uint16_t)length,10000)==AUDIO_E_NO_CREDIT);
        no_credit_debt(2,0);
    }
    if(kind==5){assert(ws63_native_tx_pause(1,11)==AUDIO_OK);complete();goto close;}
    if(kind==8){clock_us=10001;produce_current_group();assert(!programs);complete();goto close;}
    if(kind==15){
        mic=1u-mic;produce_current_group();assert(!programs && errors==1);
        ws63_native_tx_result r;assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.result==AUDIO_E_SECURITY);
        goto close;
    }
    programmed_length=(uint16_t)length;program();
    assert(programs==1 && ws63_contract_captures==1 && !errors);
    assert(ws63_contract_offset==offset && ws63_contract_raw==length+mic*4u);
    assert(u16(ws63_test_em+64+4)==offset && u16(ws63_test_em+64+24)%2048u==length+mic*4u);
    assert(!memcmp(data,ws63_contract_payload,length));
    for(unsigned i=512;i<offset;i++)assert(ws63_test_em[i]==0xa5);
    for(unsigned i=offset+length;i<512u+g_em_gle_tx_buff_data_size;i++)assert(ws63_test_em[i]==0xa5);
    if(kind==7){
        unsigned frees=buf_free_calls;assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
        live=present=0;assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
        assert(frees==buf_free_calls && u16(buffers[0]+4)==offset);
    }
    if(kind==6 || kind==21){
        program();assert(model_count==2 && u16(ws63_test_em+64)==92);
        if(kind==21) {
            unsigned a=u16(buffers[0]+4),b=u16(buffers[1]+4);
            assert(!memcmp(data,ws63_test_em+a,1440) && !memcmp(data,ws63_test_em+b,1440));
            for(unsigned i=512;i<512+3064;i++)
                if((i<a || i>=a+1440u) && (i<b || i>=b+1440u))assert(ws63_test_em[i]==0xa5);
        }
        complete();no_credit_debt(2,2);goto close;
    }
    complete();no_credit_debt(1,1);
    if(kind==13){
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
        assert(ws63_native_tx_quiescent(1,11)==AUDIO_OK);
        assert(ws63_native_tx_resume(1,11)==AUDIO_OK);
        assert(ws63_native_tx_submit(1,11,2,data,320,10000)==AUDIO_OK);
        program();complete();no_credit_debt(2,2);
    }
close:
    retired_close();clean();assert(!depth && !irq);
#endif
done:
    assert(!allocated[0] && !allocated[1] && !buffer_used[0] && !buffer_used[1]);
    ws63_contract_status=1;ws63_contract_done();
}
