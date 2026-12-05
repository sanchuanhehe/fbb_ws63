/* One composed actual-C chain, not board/RF validation. Native alloc/producer
 * constructor/return and control completion are fixtures. No second sender. */
#define WS63_PAIR_TEST_MAIN pair_unit_models
#define WS63_PAIR_DYNAMIC_PAYLOAD 1
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
#define osal_irq_restore fixture_irq_restore
#endif
#include "test_native_tx_pair.c"
#undef osal_irq_restore
#include "audio_internal.h"
#include "audio_iob_frame.h"
#include "audio_iob_collect.h"
#include "ws63_service_tx.h"
#include "ws63_audio_periodic.h"
#include "ws63_radio_planner.h"
#include "ws63_service_timing.h"
static audio_context core;
static audio_periodic_rx rx;
static ws63_service_tx tx_sdus;
static uint8_t pcm[320],bodies[2][163];
static uint32_t public_ticket,public_generation;
static unsigned app_received,app_consumed,app_sent,retirements;
static unsigned use_window,direction_first;
static ws63_service_timing timing;
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
static uint64_t bridge_irq_us;
static int interrupt_before_body_prepared;
void (*g_pfnUsrTskSwitchHook)(uint32_t,uint32_t);
void LOS_TaskSwitchHookReg(void (*hook)(uint32_t,uint32_t))
{assert(depth);g_pfnUsrTskSwitchHook=hook;}
void osal_irq_restore(unsigned key)
{
    fixture_irq_restore(key);
    if(interrupt_before_body_prepared && !depth && !irq && g_pfnUsrTskSwitchHook && !timing.busy) {
        extern void OsIntConsumeTimeEnter(uint32_t,uint32_t),OsIntConsumeTimeExit(uint32_t,uint32_t);
        interrupt_before_body_prepared=0;
        irq=1;OsIntConsumeTimeEnter(78,10078);clock_us+=10000;
        OsIntConsumeTimeExit(78,10078);irq=0;
    }
}
#ifdef WS63_AUDIO_PCM_TX_REJECT_COST
int ws63_kernel_task_read(uint32_t id,ws63_kernel_task *out)
{ assert(depth);(void)id;*out=(ws63_kernel_task){0};return 0; }
#endif
#endif
static audio_result bridge_clock_result=AUDIO_OK;
static uint64_t bridge_clock_delay,delivery_due,playout_due;
static unsigned bridge_reentry;
static uint32_t derived_frame_us[2];
static audio_iob_wire accepted_wire;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
static audio_iob_wire cutover_after;
static audio_iob_collect_cutover cutover;
#endif
audio_result ws63_native_llcp_task_clock(uint16_t acb,uint32_t generation,audio_radio_task_sample *out)
{
    assert(!irq && !depth && !acb && generation==11);
    if(bridge_reentry && timing.borrowed_publish) {
        const ws63_service_tx_sdu nested={.geometry={320,320},.data=pcm,.parent=11,.generation=1,
            .ticket=700,.part_ticket={701,0},.handle=1,.length=320};
        uint32_t attempts=timing.tx_attempts;const audio_iob_sdu_receipt *claim=timing.borrowed_receipt;
        assert(timing.busy && claim && timing.borrowed_publish && timing.borrowed_publish_user &&
            ws63_service_timing_submit_periodic(&timing,0,&accepted_wire,1,0,&tx_sdus,&nested)==AUDIO_E_CONTEXT &&
            timing.busy && timing.borrowed_receipt==claim && timing.tx_attempts==attempts);
    }
    if(bridge_clock_result!=AUDIO_OK)return bridge_clock_result;
    *out=(audio_radio_task_sample){.reference={.generation=11,.sequence=4,.remote_tick=1288,.local_tick=1288,
        .observed_us=989000,.interval_ticks=80},.remote={1288,0},.local_tick=1288,.before_us=989995,.after_us=989999};
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
    /* Synthetic IRQ input only, not a real dispatcher/timing measurement. */
    extern void OsIntConsumeTimeEnter(uint32_t,uint32_t),OsIntConsumeTimeExit(uint32_t,uint32_t);
    if(timing.borrowed_publish) {
        irq=1;OsIntConsumeTimeEnter(77,10077);clock_us+=20;bridge_irq_us+=20;
        OsIntConsumeTimeExit(77,10077);irq=0;
    }
#endif
    clock_us+=bridge_clock_delay;return AUDIO_OK;
}
static unsigned pdu_count=2,body_size=163;
static uint64_t native_base=98,native_origin=88;
static uint64_t receipt_before,receipt_after,clock_origin;
static audio_iob_pair_collect_window collection;
static audio_iob_periodic_extent mapped;
static ws63_radio_planner radio;
static audio_iob_wire accepted_wire={.slot=4,.receiver_order=1,.instant=1000,.group_interval=80,.first_period_us=10000,.second_period_us=10000,
    .first_sdu=320,.second_sdu=320,.first_pdu=167,.second_pdu=167,.first_new_packets=2,.second_new_packets=2,
    .first_flush=1,.second_flush=1,.anchor_delay_us=8000,.reference_delay_us=6000,
    .event_interval=26,.events=2,.first_max_time=13,.second_max_time=13,.intra_us=125,.inter_us=125,
    .first_pilot=3,.second_pilot=3,.first_feedback=26,.second_feedback=7};
static void review_geometry(const audio_iob_periodic_layout *layout,unsigned role)
{
    ws63_radio_review_input in={.accepted=accepted_wire,.first_direction=(uint8_t)role,
        .frame_layout={*layout,*layout},.tx_maximum_sdu=320,.security_ready=1,
        .available_pdus={2,2},.available_sdus={2,2},.snapshot={11,1,1,1000000,1100000},
        .limits={.airtime=audio_ws63_radio_airtime,.max_sdu=4095,.max_pdu=2043,.buffer_bytes=2047,
            .mic_bytes=layout->mic_bytes,.frame_mask=AUDIO_WS63_RADIO_FRAME_MASK,
            .bandwidth_mask=AUDIO_WS63_RADIO_BW_MASK,.pilot_mask=AUDIO_WS63_RADIO_PILOT_MASK,
            .crc_mask=1,.parent_reserved_us=1000,.guard_us=1500},
        .parent={.group_ticks=80,.parent_ticks=80,.parent_busy_ticks=8,.advance_ticks=(uint16_t)(role?4:0),
            .phase_us=2500,.before_us=1000,.after_us=500},
        .tx_lease={.native_capacity=2,.public_capacity=8},
        .rx_lease={.native_capacity=12,.periodic_capacity=12,.public_capacity=12}};
    audio_business_contract demand={.schema_version=1,.revision=1,.security_required=(uint8_t)(layout->mic_bytes!=0),
        .required_bandwidth_mhz=1,.quality_locked=1};
    for(unsigned d=0;d<2;d++) {
        in.source[d]=(audio_iob_business_source){.ready_phase_us=250,.submit_us=500,.host_us=500,.producer_cutoff_us=-1000};
        demand.direction[d]=(audio_business_direction){.enabled=1,.sample_rate_hz=16000,.valid_bits=16,.channels=1,
            .signed_samples=1,.little_endian=1,.period_count=1,.period_us={10000},.preferred_period_us=10000,
            .deadline_us=100000,.playout_target_us=60000,.burst_sdu_limit=1};
    }
    assert(ws63_radio_planner_review(&radio,&in,&demand)==AUDIO_OK);
    assert(ws63_radio_planner_finish(&radio,11,1,1000001,1)==AUDIO_OK);
    const ws63_radio_review_record *r=&radio.records[0];
    assert(r->rows[0].feasible && r->rows[0].decision==(pdu_count==2?AUDIO_ADMIT_NATIVE:AUDIO_ADMIT_UNKNOWN) && r->rows[0].quote.proofs==0 &&
        !r->selected && !r->execution_authorized && r->rows[0].new_pdus[role]==pdu_count);
    /* This explicit diagnostic mode uses the actual stored candidate geometry
     * through production TX/RX/core below. It does NOT bypass the above native
     * rejection or authorize the unproven ordinary Controller BODY mode. */
    mapped=r->rows[0].frame_extent[role];
    assert(mapped.data.max_fragment_data_bytes==320u/pdu_count && mapped.fragments==pdu_count &&
        mapped.pdu_bytes==body_size+4 && mapped.phy_data_bytes==body_size+4u+layout->mic_bytes);
}
static void derive_wire(const audio_iob_periodic_layout *layout)
{
    /* Fixed-event INITIAL candidate, not an in-place change to a live link.
     * The normal control/native acceptance is still a fixture in this test. */
    audio_iob_service_request request={.wire=&accepted_wire,.geometry={&mapped.data,&mapped.data}};
    for(unsigned d=0;d<2;d++) {
        const audio_iob_direction phy={.sdu_max=320,.pdu_max=mapped.pdu_bytes,.storage_bytes=mapped.phy_data_bytes,
            .frame=0,.bandwidth=0,.pilot=3,.crc_type=0,.feedback=(uint8_t)(d?7:26)};
        assert(audio_ws63_radio_airtime(NULL,&phy,&request.frame_us[d])==AUDIO_OK);
        request.direction[d]=(audio_iob_service_policy){.first_ready_phase_us=2000,.source_jitter_us=250,
            .submit_bound_us=1000,.producer_cutoff_us=-1000,.host_bound_us=500,.clock_error_us=250,
            .deadline_us=100000,.burst_sdu_limit=1,.event_count=1,.playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION,
            .receive_buffer_us=60000,.delivery_response_us=100,.consume_response_us=100,.timing_specified=AUDIO_SERVICE_RX_ALL};
        derived_frame_us[d]=request.frame_us[d];
    }
    const audio_iob_timing_limits limits={.version=1,.quantum_us=125,.anchor_max_us=20000,.reference_max_us=20000};
    audio_iob_service_timing selected;
    assert(audio_iob_service_derive(&request,&limits,&selected,NULL)==AUDIO_OK && selected.reference_us==4250 && selected.anchor_us!=8000);
    accepted_wire.anchor_delay_us=selected.anchor_us;accepted_wire.reference_delay_us=selected.reference_us;
    uint8_t packet[AUDIO_IOB_WIRE_MAX];size_t length=0;audio_iob_wire decoded;
    assert(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&accepted_wire,packet,sizeof(packet),&length)==AUDIO_OK && length==56 &&
        audio_iob_wire_decode(AUDIO_IOB_ESTABLISH,packet,length,&decoded)==AUDIO_OK && decoded.anchor_delay_us==selected.anchor_us &&
        decoded.reference_delay_us==selected.reference_us);
    accepted_wire=decoded;
    /* Use a generation phase INSIDE the same derived collection window.
     * No fake receipt at a later group after clock/Host work. */
    audio_radio_task_sample sample;assert(ws63_native_llcp_task_clock(0,11,&sample)==AUDIO_OK);
    const audio_radio_task_limits projection={1000000,0,0,1};audio_iob_collect_window choice;
    assert(audio_iob_collect_at_origin(&accepted_wire,direction_first,0,&sample,11,clock_us,&projection,5,1000,&choice)==AUDIO_OK);
    clock_origin=choice.group.earliest_us-selected.reference_us+2000u;clock_us=clock_origin;
    /* The declared source/clock envelope must include this conditional model
     * projection span;100us would understate its coarse-clock quantization. */
    assert(choice.group.latest_us-choice.group.earliest_us<=250 &&
        clock_origin-(choice.group.latest_us-selected.reference_us)>=1750 &&
        clock_origin-(choice.group.earliest_us-selected.reference_us)<=2250);
    assert(layout->mic_bytes==0 || layout->mic_bytes==4);
}
static uintptr_t core_lock(void *u) { (void)u;return osal_irq_lock(); }
static void core_unlock(void *u,uintptr_t key) { (void)u;osal_irq_restore((unsigned)key); }
static int core_isr(void *u) { (void)u;return (int)irq; }
static uint64_t core_clock(void *u) { (void)u;return clock_us; }
static audio_result rx_clock(void *u,uint64_t *out) { (void)u;*out=clock_us;return AUDIO_OK; }
static audio_result control(void *u,audio_operation op,uint32_t g,uint32_t token,const audio_pcm_format *f)
{
    (void)u;(void)op;(void)f;assert(!irq && !depth);
    assert(audio_backend_complete(&core,g,token,AUDIO_OK)==AUDIO_OK);return AUDIO_OK;
}
static audio_result transmit_sdu(void *u,uint32_t g,uint32_t ticket,const uint8_t *p,uint16_t n,uint64_t due)
{
    (void)u;assert(!depth && !irq && n==320 && !memcmp(p,pcm,320));
    const audio_iob_periodic_geometry geometry=mapped.data;
    ws63_native_tx_input pair_input[2];
    for(unsigned fragment=0;use_window<2 && fragment<2;fragment++) {
        size_t written=0;
        assert(audio_iob_periodic_sdu_encode(&geometry,0,fragment,p,n,
            bodies[fragment],sizeof(bodies[fragment]),&written)==AUDIO_OK && written==163);
        assert(bodies[fragment][0]==(fragment?6:2) && bodies[fragment][1]==5 && !bodies[fragment][2]);
        pair_input[fragment]=(ws63_native_tx_input){.data=bodies[fragment],.ticket=101u+fragment,.length=(uint16_t)written};
    }
    uint64_t generated=0;assert(audio_backend_tx_origin(&core,g,ticket,&generated)==AUDIO_OK);
    const ws63_service_tx_plan plan={.parent=11,.generation=g,.ticket=ticket,.part={{101,163},{102,163}},.count=2};
    ws63_service_tx_lease lease;
    if(use_window<2)assert(ws63_service_tx_prepare(&tx_sdus,&plan,&lease)==AUDIO_OK);
    audio_result result;
    if(use_window>=5) {
        const ws63_service_tx_sdu request={.geometry=geometry,.data=p,.generated_us=generated,.deadline_us=due,
            .parent=11,.generation=g,.ticket=ticket,.part_ticket={101,0},.handle=1,.length=n};
        if(use_window==7) {public_ticket=ticket;public_generation=g;}
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
        if(use_window>=9)result=ws63_service_timing_submit_periodic_cutover(&timing,0,&cutover,direction_first,&tx_sdus,&request);
        else
#endif
        result=ws63_service_timing_submit_periodic(&timing,0,&accepted_wire,direction_first,0,&tx_sdus,&request);
        assert(!timing.busy && !timing.borrowed_publish && !timing.borrowed_publish_user && !timing.borrowed_receipt);
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
        assert(!timing.cutover);
#endif
        if(result!=AUDIO_OK)fprintf(stderr,"TIMED_BODY_REJECT result=%d stage=%u current=%llu ticks=%u flags=%u assigned=%u receipt=%llu..%llu target=%llu observed=%llu now=%llu\n",
            result,timing.rejection[timing.rejection_used-1u].stage,
            (unsigned long long)timing.rejection[timing.rejection_used-1u].current,timing.rejection[timing.rejection_used-1u].group_ticks,
            timing.rejection[timing.rejection_used-1u].flags,timing.rejection[timing.rejection_used-1u].receipt_assigned,
            (unsigned long long)timing.rejection[timing.rejection_used-1u].receipt.before_us,(unsigned long long)timing.rejection[timing.rejection_used-1u].receipt.after_us,
            (unsigned long long)timing.rejection[timing.rejection_used-1u].target,(unsigned long long)timing.rejection[timing.rejection_used-1u].observed_us,
            (unsigned long long)clock_us);
        if(result==AUDIO_OK || use_window==7) {
            collection.group=timing.choice;collection.first_pdu_counter=timing.choice.counter;
            collection.received_before_us=timing.tx_used?timing.tx[0].receipt.before_us:timing.rejection[timing.rejection_used-1u].receipt.before_us;
            collection.received_after_us=collection.received_before_us;
            assert(collection.received_before_us==clock_origin+500 && collection.group.counter==5);
        }
    } else if(use_window) {
        const audio_radio_task_sample sample={.reference={.generation=11,.sequence=4,.remote_tick=1288,.local_tick=1288,
            .observed_us=989000,.interval_ticks=80},.remote={1288,0},.local_tick=1288,.before_us=989995,.after_us=989999};
        const audio_radio_task_limits limits={1000000,0,0,1};
        const audio_iob_pair_collect_request request={.wire=&accepted_wire,.sample=&sample,.limits=&limits,.geometry=geometry,.group_origin=0,
            .first_pdu_origin=88,.group_counter=5,.received_before_us=receipt_before,.received_after_us=receipt_after,
            .now_us=clock_us,.generation=11,.setup_us=1000,.first=(uint8_t)direction_first};
        if(pdu_count==1) {
            assert(audio_iob_collect_at_origin(&accepted_wire,direction_first,0,&sample,11,clock_us,&limits,5,1000,
                &collection.group)==AUDIO_OK);
            collection.first_pdu_counter=native_base;collection.received_before_us=receipt_before;
            collection.received_after_us=receipt_after;
        } else assert(audio_iob_collect_pair_at(&request,&collection)==AUDIO_OK);
        assert(collection.first_pdu_counter==native_base &&
            collection.group.counter==5 && generated==1000000 && clock_us==1000500);
        const ws63_native_tx_pair_window window={.target={collection.first_pdu_counter,
            collection.group.after_us,collection.group.through_us,1},
            .received_before_us=collection.received_before_us,.received_after_us=collection.received_after_us};
        if(use_window>=2) {
            const ws63_service_tx_sdu sdu={.geometry=geometry,.data=p,.window=&window,
                .generated_us=generated,.deadline_us=due,.parent=11,.generation=g,.ticket=ticket,
                .part_ticket={101,102},.handle=1,.length=n,.sdu_in_group=0};
            result=ws63_service_tx_submit_periodic(&tx_sdus,&sdu);
        } else result=ws63_native_tx_submit_pair_window(1,11,pair_input,g,generated,due,&window);
    } else result=ws63_native_tx_submit_pair(1,11,pair_input,g,generated,due);
    if(result==AUDIO_OK){if(use_window<2)assert(ws63_service_tx_publish(&tx_sdus,&lease)==AUDIO_OK);public_ticket=ticket;public_generation=g;}
    else if(use_window<2)assert(ws63_service_tx_abort(&tx_sdus,&lease)==AUDIO_OK);
    return result;
}
static void receive_sdu(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    (void)u;assert(!depth && !irq && rx.busy && info->length==320 && info->status==AUDIO_RX_VALID);
    assert(!memcmp(p,pcm,320));assert(audio_backend_receive(&core,h,p,info)==AUDIO_OK);
}
static void app_rx(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    (void)u;assert(!depth && !irq && h.id==2 && info->length==320 && info->sequence==(use_window>=2?5:49) &&
        info->status==AUDIO_RX_VALID && !memcmp(p,pcm,320));++app_received;
}
static void app_sink(void *u,const uint8_t *p,uint16_t n,uint16_t seq,uint64_t due,int missing)
{
    (void)u;assert(!depth && !irq && !missing && n==320 && seq==(use_window>=2?5:49) && due<=clock_us &&
        !memcmp(p,pcm,320));++app_consumed;
}
static void app_tx(void *u,audio_stream_handle h,uint32_t ticket,audio_result result)
{
    (void)u;assert(!depth && !irq && retirements==(use_window==7?0:pdu_count) && h.id==1 && ticket==public_ticket &&
        result==(use_window==7?AUDIO_E_TIMEOUT:use_window==6?AUDIO_E_CANCELLED:AUDIO_E_TX_UNCONFIRMED));++app_sent;
}
static void operation(audio_operation op)
{
    audio_pcm_format format=audio_pcm_default_format();
    assert(audio_request(&core,op,op==AUDIO_CONFIGURE?&format:NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK);
}
/* Read-only preflight errors and a real acquisition refusal must leave
 * native payload/descriptors and SDU metadata untouched; all loans return. */
static void bridge_rejections(void)
{
    ws63_service_tx_sdu r={.geometry={320,320},.data=pcm,.generated_us=clock_us,.deadline_us=clock_us+100000,
        .parent=11,.generation=1,.ticket=900,.part_ticket={901,0},.handle=1,.length=320};
    ws63_native_tx_pair_window fitted={0};
    memcpy(em_before,ws63_test_em,sizeof(em_before));ws63_service_tx saved=tx_sdus;
    for(unsigned which=0;which<10;which++) {
        ws63_service_tx_sdu invalid=r;ws63_service_tx *owner=&tx_sdus;audio_result expected=AUDIO_E_ARGUMENT;
        if(which==0){irq=1;expected=AUDIO_E_CONTEXT;}
        else if(which==1){timing.busy=1;expected=AUDIO_E_CONTEXT;}
        else if(which==2)invalid.window=&fitted;
        else if(which==3){invalid.geometry.max_fragment_data_bytes=160;expected=AUDIO_E_UNSUPPORTED;}
        else if(which==4){invalid.sdu_in_group=1;expected=AUDIO_E_UNSUPPORTED;}
        else if(which==5){invalid.part_ticket[1]=902;expected=AUDIO_E_UNSUPPORTED;}
        else if(which==6)invalid.data=(const uint8_t *)&timing;
        else if(which==7)owner=(ws63_service_tx *)(void *)&timing;
        else if(which==8)invalid.length=321;
        else invalid.part_ticket[0]=0;
        assert(ws63_service_timing_submit_periodic(&timing,0,&accepted_wire,direction_first,0,owner,&invalid)==expected);
        irq=0;timing.busy=0;
        assert(!timing.borrowed_publish && !timing.borrowed_publish_user && !timing.borrowed_receipt &&
            !memcmp(em_before,ws63_test_em,sizeof(em_before)) && !memcmp(&saved,&tx_sdus,sizeof(saved)) && !stats().submitted);
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
        assert(!g_pfnUsrTskSwitchHook && !timing.borrowed_probe);
#endif
    }
    ws63_service_tx_sdu oversized=r;oversized.length=321;
    audio_iob_wire wrong=accepted_wire;
    if(direction_first)--wrong.first_sdu;
    else --wrong.second_sdu;
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
    assert(ws63_irq_cost_begin(99,99,99)==AUDIO_OK);
#endif
    assert(ws63_service_timing_submit_periodic(&timing,0,&wrong,direction_first,0,&tx_sdus,&oversized)==AUDIO_E_DATA);
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
    assert(ws63_irq_cost_end(99,99,99,NULL,NULL)==AUDIO_OK && !timing.borrowed_probe);
#endif
    assert(!timing.borrowed_publish && !timing.borrowed_publish_user && !timing.borrowed_receipt &&
        !memcmp(em_before,ws63_test_em,sizeof(em_before)) && !memcmp(&saved,&tx_sdus,sizeof(saved)) && !stats().submitted);
    /* A distinct unaccepted request, not a retry of the public PCM below. */
    bridge_clock_result=AUDIO_E_BUSY;
    assert(ws63_service_timing_submit_periodic(&timing,0,&accepted_wire,direction_first,0,&tx_sdus,&r)==AUDIO_E_BUSY);
    assert(!timing.busy && !timing.borrowed_publish && !timing.borrowed_publish_user && !timing.borrowed_receipt &&
        !memcmp(em_before,ws63_test_em,sizeof(em_before)) && !memcmp(&saved,&tx_sdus,sizeof(saved)) && !stats().submitted);
    bridge_clock_result=AUDIO_OK;
    timing.borrowed_receipt=(const audio_iob_sdu_receipt *)(const void *)&r;
    assert(ws63_service_timing_submit(&timing,0,1,11,&accepted_wire,direction_first,0,1,901,pcm,320,clock_us,clock_us+100000)==AUDIO_E_CONTEXT);
    timing.borrowed_receipt=NULL;
}
int main(int argc,char **argv)
{
    assert(argc==2 || argc==3);unsigned role=(unsigned)strtoul(argv[1],NULL,10);assert(role<2);
    use_window=argc==3?(unsigned)strtoul(argv[2],NULL,10):0;assert(use_window<=10);direction_first=1u-role;
#ifndef WS63_AUDIO_IOB_MEDIA_UPDATE
    assert(use_window<=8);
#endif
    setup();clock_origin=use_window?1000000:1000;clock_us=clock_origin;
    if(use_window>=4) {
        retired_close();live=present=1;native_profile(1);assert(ws63_native_tx_open(1,11,323)==AUDIO_OK);
        pdu_count=1;body_size=323;native_base=99;native_origin=94;
        accepted_wire.first_pdu=accepted_wire.second_pdu=327;accepted_wire.events=1;
        accepted_wire.first_new_packets=accepted_wire.second_new_packets=1;
        accepted_wire.first_max_time=accepted_wire.second_max_time=24;accepted_wire.event_interval=48;
    }
    if(use_window>=5) {
        /* Actual producer observes an EMPTY previous group; the fixture then
         * advances to the next real group. Never program the same group twice. */
        p16(env+100,80);p16(env+102,0);counter=5;produce_current_group();counter=6;native_base=5;native_origin=0;
        bridge_reentry=1;
        if(use_window==7) {
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
            interrupt_before_body_prepared=1;
#else
            bridge_clock_delay=10000;
#endif
        }
    }
    const audio_iob_periodic_layout layout={1,1,1,
#ifdef WS63_AUDIO_PCM_SECURE
        4
#else
        0
#endif
    };
    assert(audio_iob_periodic_extent_get(320,(uint16_t)accepted_wire.first_pdu,&layout,&mapped)==AUDIO_OK &&
        mapped.data.max_fragment_data_bytes==320u/pdu_count && mapped.body_bytes==body_size && mapped.fragments==pdu_count);
    if(use_window>=3)review_geometry(&layout,role);
    if(use_window==8)derive_wire(&layout);
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    if(use_window>=9) {
        cutover_after=accepted_wire;cutover_after.instant=use_window==9?1481:1401;
        cutover=(audio_iob_collect_cutover){&accepted_wire,&cutover_after,0,use_window==9?6:5,1};
        ws63_service_tx_sdu request={.geometry=mapped.data,.data=pcm,.parent=11,.generation=1,
            .ticket=900,.part_ticket={901,0},.handle=1,.length=320,.generated_us=clock_us,.deadline_us=clock_us+100000};
        memcpy(em_before,ws63_test_em,sizeof(em_before));ws63_service_tx saved=tx_sdus;
        unsigned attempts=timing.tx_attempts;
        /* No unsupported geometry may reach clock/native publication, and a
         * new accepted axis cannot load before its owner's real arm. */
        ++cutover_after.first_max_time;
        assert(ws63_service_timing_submit_periodic_cutover(&timing,0,&cutover,direction_first,&tx_sdus,&request)==AUDIO_E_UNSUPPORTED &&
            timing.tx_attempts==attempts && !timing.cutover);
        --cutover_after.first_max_time;
        if(use_window==10) {
            cutover.new_tx_ready=0;
            assert(ws63_service_timing_submit_periodic_cutover(&timing,0,&cutover,direction_first,&tx_sdus,&request)==AUDIO_E_BUSY &&
                !timing.cutover && !timing.borrowed_publish);
            cutover.new_tx_ready=1;
        }
        assert(!memcmp(&saved,&tx_sdus,sizeof(saved)) && !memcmp(em_before,ws63_test_em,sizeof(em_before)) && !stats().submitted);
    }
#endif
    for(unsigned i=0;i<320;i++)pcm[i]=(uint8_t)(i*37u+role*91u+11u);
    const audio_backend backend={.capabilities=AUDIO_BACKEND_REQUIRED|(use_window>=5?AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT:0),.tx_credits=(uint8_t)(use_window>=2?1:2),.lock=core_lock,
        .unlock=core_unlock,.in_isr=core_isr,.now_us=core_clock,.request=control,.transmit=transmit_sdu};
    const audio_callbacks callbacks={.receive=app_rx,.consume=app_sink,.sent=app_tx};
    assert(audio_core_init(&core,&backend,&callbacks)==AUDIO_OK);
    operation(AUDIO_DISCOVER);operation(AUDIO_CONFIGURE);operation(AUDIO_ENABLE);operation(AUDIO_START);
    audio_stream_handle tx,receive;assert(audio_get_streams(&core,&tx,&receive)==AUDIO_OK);
    if(use_window==5)bridge_rejections();
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
    /* The real BN1 service uses the same public/part ticket. Mode5 retains
     * the intentionally different fixture IDs: failed observation must never
     * replace a successfully accepted business result. */
    if(use_window!=5)core.ticket=100;
#endif
    uint32_t ticket=0;receipt_before=clock_us;assert(audio_submit(&core,tx,pcm,320,clock_us,&ticket)==AUDIO_OK);
    receipt_after=clock_us;if(use_window)clock_us+=500; /* Host waiting is NOT a new SDU receipt */
    if(use_window>=2)memset(bodies,0xa5,sizeof(bodies));
    assert(audio_poll(&core)==AUDIO_OK && ticket==public_ticket);
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
    if(use_window!=7 && use_window>=5) {
        assert(timing.tx_used==1 && timing.tx_accepted==1);
        const ws63_service_timing_sample *q=&timing.tx[0];
        assert(q->selected_us>=q->observed_us && q->finished_us>=q->selected_us);
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
        assert(q->irq_result==AUDIO_OK && q->irq_cost.valid && q->irq_cost.total_us==20 &&
            q->irq_cost.calls==1 && q->irq_cost.completed==1 && q->irq_cost.maximum_irq==77 &&
            q->irq_cost.end_us==q->finished_us && q->irq_cost.parent==11 &&
            q->irq_cost.generation==q->stream_generation && q->irq_cost.ticket==q->ticket);
        assert(q->receipt.after_us<=q->irq_cost.begin_us && q->irq_cost.begin_us<=q->body_prepared_us &&
            q->body_prepared_us<=q->observed_us && !timing.borrowed_probe);
#endif
        if(use_window==5)assert(q->native_read==AUDIO_E_STALE && !q->native.valid);
        else assert(q->native_read==AUDIO_OK && q->native.valid==1 && q->native.flags==15 &&
            q->native.result==AUDIO_OK && q->native.ticket==q->ticket &&
            q->native.source_generation==q->stream_generation && q->native.generation==11 &&
            q->native.enter_us>=q->selected_us && q->native.locked_us>=q->native.enter_us &&
            q->native.eligible_us>=q->native.locked_us && q->native.copied_us>=q->native.eligible_us &&
            q->native.published_us>=q->native.copied_us && q->native.unlock_us>=q->native.published_us &&
            q->finished_us>=q->native.unlock_us);
    }
#endif
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
    /* Both accepted and rejected paths must close the private observation,
     * independently of Controller/public pool and completion ownership. */
    assert(ws63_irq_cost_begin(99,99,99)==AUDIO_OK);
    assert(ws63_irq_cost_end(99,99,99,NULL,NULL)==AUDIO_OK);
#endif
    if(use_window==7) {
#ifdef WS63_AUDIO_PCM_TX_REJECT_COST
        const ws63_service_timing_rejection *reject=&timing.rejection[0];
        assert(reject->irq_result==AUDIO_OK && reject->irq_cost.valid && reject->irq_cost.total_us==10020 &&
            reject->irq_cost.maximum_irq==78 && !interrupt_before_body_prepared &&
            reject->irq_cost.parent==11 && reject->irq_cost.generation==public_generation &&
            reject->irq_cost.ticket==public_ticket && reject->irq_cost.end_us==reject->finished_us && !g_pfnUsrTskSwitchHook);
        assert(reject->receipt.after_us<=reject->irq_cost.begin_us && reject->irq_cost.begin_us<=reject->body_prepared_us &&
            reject->body_prepared_us<=reject->observed_us && !timing.borrowed_probe);
        assert(reject->receipt.after_us<=reject->through_us && reject->through_us<reject->body_prepared_us);
#endif
        assert(!core.stats.tx_used && core.stats.credits==backend.tx_credits && app_sent==1 && !app_received &&
            !stats().submitted && ws63_service_tx_quiet(&tx_sdus)==AUDIO_OK && timing.rejection_used==1 &&
            timing.rejection[0].receipt_assigned && timing.rejection[0].target==5 && timing.rejection[0].result==AUDIO_E_TIMEOUT);
        operation(AUDIO_STOP);operation(AUDIO_RELEASE);retired_close();
        puts("TIMED_BODY_MODEL expired immutable receipt: no retarget, native submit/copy0, no RX; native clock/transport are fixtures");return 0;
    }
    assert(core.stats.tx_used==1 && core.stats.credits==backend.tx_credits-1u);
    if(use_window==6) {
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
        ws63_native_tx_result cancelled=take(101,AUDIO_E_CANCELLED);++retirements;
        ws63_service_tx_completion completed;
        assert(ws63_service_tx_collected(&tx_sdus,&cancelled,&completed)==AUDIO_OK && completed.ready &&
            completed.result==AUDIO_E_CANCELLED && stats().free==2 && ws63_service_tx_quiet(&tx_sdus)==AUDIO_OK);
        assert(audio_backend_tx_done(&core,completed.generation,completed.ticket,completed.result)==AUDIO_OK);
        assert(audio_poll(&core)==AUDIO_OK && !core.stats.tx_used && core.stats.credits==backend.tx_credits && app_sent==1 && !app_received);
        operation(AUDIO_STOP);operation(AUDIO_RELEASE);retired_close();
        puts("TIMED_BODY_MODEL stop before programming: native safe cancel/take + SDU metadata + public credit closed, no RX");return 0;
    }
    if(use_window>=2) {
        uint32_t rejected_ticket=0xa5;
        assert(audio_submit(&core,tx,pcm,320,clock_origin,&rejected_ticket)==AUDIO_E_NO_CREDIT && rejected_ticket==0xa5);
    }
    if(use_window>=2)for(unsigned n=0;n<sizeof(bodies);n++)assert(((uint8_t *)bodies)[n]==0xa5);
    memset(bodies,0xa5,sizeof(bodies)); /* native owns both copies */
    produce_current_group();assert(stats().programmed==pdu_count && stats().inflight==pdu_count);
    if(use_window==8)clock_us=collection.group.group.latest_us+
        (direction_first?0u:accepted_wire.first_max_time*125u)+derived_frame_us[direction_first?0:1]+500u;
    const uint64_t completed_at=clock_us;
    const audio_callbacks assembly_cb={.receive=receive_sdu};
    assert((use_window>=5?audio_periodic_init_budgeted(&rx,receive,mapped.data.max_sdu_bytes,mapped.data.max_fragment_data_bytes,
        &assembly_cb,rx_clock,NULL,60000):audio_periodic_init_timed(&rx,receive,mapped.data.max_sdu_bytes,mapped.data.max_fragment_data_bytes,
        &assembly_cb,rx_clock,NULL))==AUDIO_OK);
    for(unsigned reversed=0;reversed<pdu_count;reversed++) {
        unsigned fragment=pdu_count-1u-reversed;uint16_t offset=u16(buffers[fragment]+4);
        /* Fixture transport hands over the still-owned constructed bytes.
         * Expected identity is one SDU/group, BN2, actual native base98. */
        if(use_window>=2) {
            audio_iob_periodic_identity identity;
            const audio_iob_wire *rx_wire=&accepted_wire;uint64_t rx_group_origin=0;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
            if(use_window==10){rx_wire=&cutover_after;rx_group_origin=cutover.new_origin;}
#endif
            assert(audio_iob_periodic_identify_geometry_at(rx_wire,direction_first,&mapped.data,native_origin,rx_group_origin,native_base,(uint8_t)fragment,&identity)==AUDIO_OK &&
                identity.sdu==5 && identity.fragment==fragment && identity.counter==native_base+fragment);
            if(use_window>=5) {
                assert(ws63_service_timing_project(&timing,0,11,identity.delivery)==AUDIO_OK);
                delivery_due=timing.projected.latest_us;
                const audio_delivery_projection projection={.earliest_us=timing.projected.earliest_us,.latest_us=delivery_due,
                    .protocol_tick=identity.delivery.coarse,.protocol_fine_us=identity.delivery.fine_us,
                    .mapping_sequence=timing.clock.reference.sequence,.schedule_epoch=1,.kind=AUDIO_DELIVERY_CONDITIONAL_PROJECTION};
                assert(audio_periodic_push_identified(&rx,receive.generation,&identity,
                    ws63_test_em+offset,body_size,delivery_due,delivery_due+2000,&projection)==AUDIO_OK && !app_received);
            } else assert(audio_periodic_push_identified(&rx,receive.generation,&identity,
                ws63_test_em+offset,body_size,clock_origin+10000,clock_origin+12000,NULL)==AUDIO_OK);
        } else assert(audio_periodic_push_framed(&rx,receive.generation,98u+fragment,0,
            ws63_test_em+offset,163,clock_origin+10000,clock_origin+12000,NULL)==AUDIO_OK);
    }
    ws63_service_tx_completion done;
    if(pdu_count==2) {
        finish(1);ws63_native_tx_result b=take(102,AUDIO_E_TX_UNCONFIRMED);++retirements;
        assert(ws63_service_tx_collected(&tx_sdus,&b,&done)==AUDIO_OK && !done.ready &&
            ws63_service_tx_quiet(&tx_sdus)==AUDIO_E_BUSY && stats().free==1);
        assert(core.stats.tx_used==1 && core.stats.credits==backend.tx_credits-1u && !app_sent);
        if(use_window>=2){uint32_t refused=0xa5;assert(audio_submit(&core,tx,pcm,320,clock_origin,&refused)==AUDIO_E_NO_CREDIT && refused==0xa5);}
        assert(b.source_generation==public_generation && b.wire_counter==native_base+1u);
        if(use_window)assert(b.targeted && b.target_wire_counter==collection.first_pdu_counter+1u &&
            b.collect_through_us==collection.group.through_us);
    }
    finish(0);ws63_native_tx_result a=take(101,AUDIO_E_TX_UNCONFIRMED);++retirements;
    assert(a.source_generation==public_generation && a.wire_counter==native_base && stats().free==2);
    if(use_window)assert(a.targeted && a.target_wire_counter==collection.first_pdu_counter && a.generated_us==clock_origin &&
        a.copy_begin_us==clock_origin+500
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
            +bridge_irq_us /* only the synthetic IRQ actually invoked by bridge_clock */
#endif
            && a.accepted_us<=collection.group.through_us &&
        a.collect_after_us==collection.group.after_us && a.collect_through_us==collection.group.through_us);
    /* Actual production metadata join, after BOTH native credits are free.
     * This bridge/transport fixture still does not activate board framing. */
    assert(ws63_service_tx_collected(&tx_sdus,&a,&done)==AUDIO_OK && done.ready &&
        done.generation==public_generation && done.ticket==public_ticket &&
        done.result==AUDIO_E_TX_UNCONFIRMED && ws63_service_tx_quiet(&tx_sdus)==AUDIO_OK);
    assert(audio_backend_tx_done(&core,done.generation,done.ticket,done.result)==AUDIO_OK);
    for(unsigned i=0;i<pdu_count;i++)memset(ws63_test_em+u16(buffers[i]+4),0xa5,body_size);
    if(use_window>=5) {
        clock_us=delivery_due-1u;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && !app_received && !rx.stats.delivered);
    }
    clock_us=use_window>=5?delivery_due:clock_origin+10000;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && rx.stats.delivered==1);
    assert(audio_poll(&core)==AUDIO_OK && app_received==1 && app_sent==1 && !app_consumed &&
        !core.stats.tx_used && core.stats.credits==backend.tx_credits);
    if(use_window>=5) {
        playout_due=core.next_playout;
        assert(playout_due==completed_at+60000u && playout_due!=delivery_due+60000u &&
            core.stats.receive_budget_anchors==1 && !core.stats.receive_budget_invalid && !core.stats.callback_in_isr);
    }
    clock_us=use_window>=5?playout_due:clock_origin+70000;assert(audio_poll(&core)==AUDIO_OK && app_consumed==1 && !core.stats.rx_used);
    if(use_window>=5)puts("TIMED_BODY_MODEL complete SDU receipt -> standard BODY -> actual native owner (constructor/transport fixtures) -> identified reassembly -> conditional r1 poll -> formal core callback -> completion-budget absolute sink; no RF/calibrated bound claim");
    if(use_window==8)printf("DERIVED_BODY_MODEL A=%u R=%u gen=%llu receipt=%llu complete=%llu delivery=%llu consume=%llu; declared/fixture clock bounds only\n",
        accepted_wire.anchor_delay_us,accepted_wire.reference_delay_us,(unsigned long long)clock_origin,
        (unsigned long long)collection.received_before_us,(unsigned long long)completed_at,
        (unsigned long long)delivery_due,(unsigned long long)playout_due);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);operation(AUDIO_STOP);operation(AUDIO_RELEASE);
    retired_close();assert(!depth && !irq);return 0;
}
