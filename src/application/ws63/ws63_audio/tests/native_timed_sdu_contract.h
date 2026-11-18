/* Isolated RV32 receipt -> actual timing/SDU/native owner -> pinned TXPD.
 * Parent task clock/producer input, allocator, MIC and retirement are fixtures.
 * No board mode, RF framing or calibrated-clock capability is enabled. */
#include "ws63_service_timing.h"
#include "ws63_native_llcp.h"
static ws63_service_timing timed;
static unsigned timed_kind;
uint32_t ws63_contract_timed_version,ws63_contract_timed_values[12];
uint64_t ws63_contract_timed_records[2][12];
uint64_t ws63_contract_timed_rejection[14];
audio_result ws63_native_llcp_task_clock(uint16_t acb,uint32_t parent,ws63_radio_task_sample *out)
{
    assert(!irq && !depth && !acb && parent==11 && out);
    /* Counter99 starts5ms after the declared sample. Renew by one event for
     * the retained-owner second submission. These are synthetic inputs. */
    uint32_t tick=1360u+(uint32_t)((clock_us-1000000u)/125u);
    *out=(ws63_radio_task_sample){.reference={.generation=timed_kind==80?12u:11u,
        .sequence=1,.remote_tick=tick,.local_tick=tick,.interval_ticks=80,.observed_us=clock_us},
        .local_tick=tick,.remote={tick,0},.before_us=clock_us,.after_us=clock_us};
    if(timed_kind==78)clock_us+=5000u; /* Host acquisition crossed fixed cutoff. */
    return AUDIO_OK;
}
static void timed_sdu_pipeline(unsigned kind,unsigned arg)
{
    assert(kind>=77 && kind<=82 && arg<=1);timed_kind=kind;clock_us=1000000;counter=100;ws63_contract_counter_checks=0;
    native_profile(1);p16(env+100,80);p16(ws63_test_em+g_em_comm_sed_offset+196+168,(uint16_t)(arg?0x800:0));
    assert(ws63_native_tx_open(1,11,323)==AUDIO_OK);
    memcpy(ws63_contract_before,ws63_test_em+64,28);pattern(periodic_sdu,320);
    const audio_iob_wire accepted={.instant=1000,.group_interval=80,.first_sdu=320,
        .first_pdu=327,.first_period_us=10000,.first_new_packets=1,.first_flush=1,
        .reference_delay_us=7375,.anchor_delay_us=10000};
    const unsigned runs=kind==82?2u:1u;unsigned retired_count=0;
    for(unsigned index=0;index<runs;index++) {
        if(index) {
            assert(ws63_native_tx_pause(1,11)==AUDIO_OK && ws63_native_tx_resume(1,11)==AUDIO_OK);
            clock_us=1010000;counter=101;
        }
        /* Observe the declared upcoming group without the old harness's
         * automatic next-group advance. Later loading is the SAME group;
         * this does not emulate a physical event scheduler or retarget SDUs. */
        uint64_t declared_counter=counter;fixture_program();counter=declared_counter;assert(model_count==0);
        const ws63_service_tx_sdu request={.geometry={320,kind==79?160:320},.data=periodic_sdu,
            .generated_us=clock_us,.deadline_us=clock_us+100000,.parent=11,.generation=21u+index,
            .ticket=99u+index,.part_ticket={1u+index,0},.handle=1,.length=320};
        uint64_t *row=ws63_contract_timed_records[index];row[0]=request.generation;row[1]=request.ticket;
        audio_result result=ws63_service_timing_submit_periodic(&timed,0,&accepted,1,94,&pair_tx_sdus,&request);
        ws63_contract_timed_values[0]=(uint32_t)result;
        assert(!timed.busy && !timed.borrowed_publish && !timed.borrowed_publish_user && !timed.borrowed_receipt);
        if(kind==78 || kind==79 || kind==80) {
            assert(result==(kind==78?AUDIO_E_TIMEOUT:kind==79?AUDIO_E_UNSUPPORTED:AUDIO_E_STALE));
            assert(ws63_service_tx_quiet(&pair_tx_sdus)==AUDIO_OK);
            if(kind!=79) {
                assert(timed.rejection_used==1);
                const ws63_service_timing_rejection *q=&timed.rejection[0];
                const uint64_t rejected[]={q->receipt.before_us,q->receipt.after_us,q->observed_us,q->selected_us,
                    q->finished_us,q->current,q->target,q->after_us,q->through_us,q->stage,q->flags,
                    q->receipt_assigned,(uint32_t)q->result,(uint32_t)q->raw_result};
                memcpy(ws63_contract_timed_rejection,rejected,sizeof(rejected));
                assert(q->receipt.before_us==1000000 && q->receipt.after_us==1000000 &&
                    q->current==99 && q->stage==WS63_REJECT_SELECT && q->flags==3);
                if(kind==78)assert(q->receipt_assigned && q->target==99 && q->after_us==997626 &&
                    q->through_us==1003874 && q->observed_us==1005000);
                else assert(!q->receipt_assigned && !q->target && q->observed_us==1000000);
            }
            for(unsigned n=512;n<3576;n++)assert(ws63_test_em[n]==0xa5);
            break;
        }
        assert(result==AUDIO_OK && timed.tx_used==index+1u);
        const ws63_service_timing_sample *sample=&timed.tx[index];
        row[2]=sample->receipt.before_us;row[3]=sample->receipt.after_us;row[4]=sample->current_counter;
        row[5]=sample->choice.counter;row[6]=sample->choice.after_us;row[7]=sample->choice.through_us;
        assert(row[2]==1000000u+index*10000u && row[3]==row[2] && row[4]==99u+index && row[5]==row[4]);
        assert(row[6]==997626u+index*10000u && row[7]==1003874u+index*10000u);
        if(kind==81)assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
        else {program();assert(programs==index+1u && model_count==1);last_node=model_prog[0];returned(0,0);}
        ws63_native_tx_result value;assert(ws63_native_tx_take(1,11,&value)==AUDIO_OK);
        assert(value.source_generation==request.generation && value.ticket==request.part_ticket[0] && value.length==323 &&
            value.collection_valid && value.collect_after_us==row[6] && value.collect_through_us==row[7] &&
            value.targeted && value.target_wire_counter==row[5] && value.accepted_valid && value.accepted_us==row[2]);
        assert(value.result==(kind==81?AUDIO_E_CANCELLED:AUDIO_E_TX_UNCONFIRMED));
        row[8]=value.accepted_us;row[9]=value.target_wire_counter;row[10]=value.wire_counter;row[11]=(uint32_t)value.result;
        ws63_service_tx_completion done;assert(ws63_service_tx_collected(&pair_tx_sdus,&value,&done)==AUDIO_OK &&
            done.ready && done.generation==request.generation && done.ticket==request.ticket && done.result==value.result);
        ++retired_count;assert(ws63_service_tx_quiet(&pair_tx_sdus)==AUDIO_OK);
    }
    ws63_native_tx_stats stats;ws63_native_tx_stats_get(&stats);
    ws63_contract_timed_values[1]=timed.tx_attempts;ws63_contract_timed_values[2]=timed.tx_accepted;
    ws63_contract_timed_values[3]=timed.tx_rejected;ws63_contract_timed_values[4]=timed.receipt_assigned;
    ws63_contract_timed_values[5]=timed.receipt_clock_late;ws63_contract_timed_values[6]=retired_count;
    ws63_contract_timed_values[7]=stats.free;ws63_contract_timed_values[8]=stats.queued;
    ws63_contract_timed_values[9]=stats.inflight;ws63_contract_timed_values[10]=(uint32_t)(ws63_service_tx_quiet(&pair_tx_sdus)==AUDIO_OK);
    ws63_contract_timed_values[11]=(uint32_t)(!timed.busy && !timed.borrowed_publish && !timed.borrowed_publish_user && !timed.borrowed_receipt);
    assert(stats.free==2 && !stats.queued && !stats.inflight && !stats.invalid && !stats.counter_faults);
    retired_close();clean();assert(ws63_contract_restores==2 && !depth && !irq);ws63_contract_timed_version=1;
}
