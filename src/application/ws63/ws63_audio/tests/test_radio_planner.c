/* Real reviewer/budget/catalog, value-only fabricated live snapshots. No RF. */
#include "ws63_radio_planner.h"
#include "ws63_radio_review_pcm.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static ws63_radio_planner state;
static ws63_radio_review_input input;
static audio_business_contract business;
static void setup(unsigned role)
{
    memset(&state,0,sizeof(state));memset(&input,0,sizeof(input));memset(&business,0,sizeof(business));
#ifdef WS63_AUDIO_PCM_PSK4M
    const unsigned bytes=1440,rate=48000,bits=24,first=14,second=13,frame=1,bw=2,pilot=2,anchor=8000;
#else
    const unsigned bytes=320,rate=16000,bits=16,first=24,second=24,frame=0,bw=0,pilot=3,anchor=10000;
#endif
    input.accepted=(audio_iob_wire){.slot=4,.set_id=1,.group_id=1,.instant=3220,.group_interval=80,
        .event_interval=first+second,.events=1,.receiver_order=1,.intra_us=125,.inter_us=125,
        .anchor_delay_us=anchor,.reference_delay_us=6000,.first_id=0x123456,.second_id=0x123456,
        .first_frame=frame,.second_frame=frame,.first_bw=bw,.second_bw=bw,.first_pilot=pilot,.second_pilot=pilot,
        .first_sdu=bytes,.second_sdu=bytes,.first_pdu=bytes+7,.second_pdu=bytes+7,
        .first_period_us=10000,.second_period_us=10000,.first_max_time=first,.second_max_time=second,
        .first_new_packets=1,.second_new_packets=1,.first_flush=1,.second_flush=1,
        .first_feedback=26,.second_feedback=7};
    input.limits=(audio_iob_limits){.airtime=audio_ws63_radio_airtime,.max_sdu=4095,.max_pdu=2043,
        .buffer_bytes=2047,.mic_bytes=4,.frame_mask=AUDIO_WS63_RADIO_FRAME_MASK,
        .bandwidth_mask=AUDIO_WS63_RADIO_BW_MASK,.pilot_mask=AUDIO_WS63_RADIO_PILOT_MASK,
        .crc_mask=1,.parent_reserved_us=1000,.guard_us=1500};
    input.parent=(audio_iob_parent_window){.group_ticks=80,.parent_ticks=80,.parent_busy_ticks=8,
        .advance_ticks=(uint16_t)(role?4:0),.phase_us=2500,.before_us=1000,.after_us=500};
    input.snapshot=(audio_radio_snapshot){7,9,1,10000,110000};input.first_direction=(uint8_t)(role?1:0);
    input.available_pdus[role]=input.available_sdus[role]=2;
    input.available_pdus[1u-role]=input.available_sdus[1u-role]=12;
    input.tx_maximum_sdu=4095;input.security_ready=1;input.reference_sequence=22;
    input.tx_lease=(audio_iob_tx_lease_policy){.native_capacity=2,.public_capacity=8};
    input.rx_lease=(audio_iob_rx_lease_policy){.native_capacity=12,.periodic_capacity=12,.public_capacity=12};
    business=(audio_business_contract){.schema_version=1,.revision=1,.security_required=1,.quality_locked=1};
    for(unsigned d=0;d<2;d++) {
        business.direction[d]=(audio_business_direction){.enabled=1,.sample_rate_hz=rate,
            .valid_bits=(uint8_t)bits,.channels=1,.signed_samples=1,.little_endian=1,.period_count=1,
            .period_us={10000},.preferred_period_us=10000,.deadline_us=100000,.playout_target_us=60000,.burst_sdu_limit=1};
        input.source[d]=(audio_iob_business_source){.ready_phase_us=250,.submit_us=3000,.host_us=3000,.producer_cutoff_us=-1000};
    }
}
static void run(void)
{
    assert(ws63_radio_planner_review(&state,&input,&business)==AUDIO_OK && state.busy);
    assert(ws63_radio_planner_finish(&state,7,input.snapshot.configuration_epoch,10500,1)==AUDIO_OK && !state.busy);
}
static void public_submit_gate(unsigned role)
{
    setup(role);input.tx_lease.known=AUDIO_TX_LEASE_ALL;
    input.tx_lease.callback_us=15000;
    run();unsigned row=state.records[0].count-1u;
    const ws63_radio_review_row *q=&state.records[0].rows[row];
    assert(q->lease_result==AUDIO_OK && q->lease.submit_result==AUDIO_E_BUSY &&
        q->decision==AUDIO_ADMIT_UNKNOWN && !state.records[0].execution_authorized);
    input.tx_lease.submit=(audio_submit_credit){17,2,0};
    ++input.snapshot.configuration_epoch;run();q=&state.records[1].rows[row];
    assert(q->lease_result==AUDIO_OK && q->lease.native.fits && q->lease.public_tx.fits &&
        q->lease.public_tx.peak_units==3 && q->lease.submit_result==AUDIO_E_RESOURCE &&
        q->decision==AUDIO_ADMIT_RESOURCE && !state.records[1].selected && !state.records[1].execution_authorized);
    /* Two current copies, one backend stream. Do not charge them again
     * against this same periodic stream's peak. No execution authority. */
    input.tx_lease.callback_us=5000;input.tx_lease.submit.owned=2;
    ++input.snapshot.configuration_epoch;run();q=&state.records[2].rows[row];
    assert(q->lease.public_tx.peak_units==2 && q->lease.submit_result==AUDIO_OK &&
        q->decision==AUDIO_ADMIT_UNKNOWN && !q->quote.proofs && !state.records[2].execution_authorized);
    assert(!state.records[1].input.tx_lease.submit.owned && state.records[1].input.tx_lease.submit.generation==17 &&
        state.records[1].rows[row].lease.submit_result==AUDIO_E_RESOURCE);
    input.tx_lease.known=0;
    ++input.snapshot.configuration_epoch;run();q=&state.records[3].rows[row];
    assert(q->lease_result==AUDIO_E_BUSY && q->lease.submit_result==AUDIO_E_BUSY &&
        q->decision==AUDIO_ADMIT_UNKNOWN && !state.records[3].execution_authorized);
}
#ifdef WS63_AUDIO_PCM_PSK4M
static void stereo_request(unsigned role)
{
    setup(role);
    business.required_bandwidth_mhz=4;
    for(unsigned d=0;d<2;d++) {
        business.direction[d].channels=2;business.direction[d].period_us[0]=5000;
        business.direction[d].preferred_period_us=5000;business.direction[d].deadline_us=30000;
        business.direction[d].playout_target_us=10000;
    }
}
/* Bridge this exact two-SDU review to the codec, the deployed CONFIGURE
 * and the static OPEN gates. Raw wire representability is not admission. */
static void stereo_service_boundary(void)
{
    const ws63_radio_review_record *record=&state.records[0];
    audio_pcm_format pair[2];
    /* Here only this single query reached the budget scratch wire. */
    assert(record->rows[1].calls==1 && record->input.first_direction==1);
    assert(ws63_radio_review_pcm(record,1,pair)==AUDIO_OK);
    audio_as_configuration ap[2]={0};
    for(unsigned d=0;d<2;d++) {
        const audio_pcm_format *f=&pair[d];
        assert(f->sample_rate_hz==48000 && f->bits==24 && f->channels==2 &&
            f->interval_us==5000 && f->sdu_bytes==1440);
        uint8_t item[37]={1,0,0,0,0,0,30};size_t n=0;
        assert(audio_pcm_encode_config(f,item+7,30,&n)==AUDIO_OK && n==30);
        assert(audio_pcm_validate(f)==AUDIO_E_UNSUPPORTED);
        audio_as_configuration current={.present=4,.metadata_length=1,.metadata={3}},next;
        audio_as_outcome o;
        assert(audio_as_plan_configure(&current,AUDIO_WS63_PCM_CAPACITY,item,sizeof(item),&next,&o)==AUDIO_OK);
        assert(o.code==5 && o.length==1 && o.information[0]==2 && !memcmp(&current,&next,sizeof(next)));
        ap[d]=(audio_as_configuration){.present=AUDIO_AS_CONFIGURED,.format=*f,
            .qos={.interval_us=f->interval_us,.maximum_sdu=f->sdu_bytes,.set_id=1,.group_id=1,
                .transport_ms=AUDIO_WS63_TRANSPORT_MS,.buffer_ms=AUDIO_WS63_BUFFER_MS}};
        assert(audio_as_sle_qos_valid(&ap[d].qos));
        uint8_t bytes[67],sentinel[67];memset(sentinel,0xa5,sizeof(sentinel));memcpy(bytes,sentinel,sizeof(bytes));n=95;
        assert(audio_as_encode_pcm_configuration(f,&ap[d].qos,1,bytes,sizeof(bytes),&n)==AUDIO_E_UNSUPPORTED);
        assert(n==95 && !memcmp(bytes,sentinel,sizeof(bytes)));
        audio_iob_periodic_budget demand;
        assert(audio_iob_periodic_measure(&state.budget.wire,d==record->input.first_direction,&demand)==AUDIO_OK);
        assert(demand.sdus_per_group==2 && demand.pdus_per_sdu==1 && demand.required_new_pdus==2);
    }
    assert(audio_ws63_pcm_pair(ap)==AUDIO_E_UNSUPPORTED);
    /* A 5ms SDU does not imply a 40-tick parent. Keep the same 2x27
     * occupied ticks, guard, advance and busy interval in this contrast. */
    audio_iob_parent_window w=record->input.parent;
    w.occupied_us=state.budget.geometry.occupied_us;
    audio_iob_parent_phase_range range;
    assert(w.parent_ticks==80 && audio_iob_parent_phase_bounds(&w,&range)==AUDIO_OK &&
        range.first_tick==20 && range.last_tick==22);
    w.parent_ticks=(uint16_t)(pair[0].interval_us/125u);
    assert(w.parent_ticks==40 && audio_iob_parent_phase_bounds(&w,&range)==AUDIO_E_RESOURCE);
    assert(!record->selected && !record->execution_authorized && !record->rows[1].quote.proofs);
    /* In particular, do not publish local TX if RX no longer matches. */
    ws63_radio_review_record bad=*record;audio_pcm_format before[2];memcpy(before,pair,sizeof(pair));
    ++bad.rows[1].quote.sdu_bytes[1];
    assert(ws63_radio_review_pcm(&bad,1,pair)==AUDIO_E_STALE && !memcmp(pair,before,sizeof(pair)));
    bad=*record;++bad.rows[1].quote.snapshot.resource_epoch;
    assert(ws63_radio_review_pcm(&bad,1,pair)==AUDIO_E_STALE);
    bad=*record;++bad.rows[1].quote.period_us[0];
    assert(ws63_radio_review_pcm(&bad,1,pair)==AUDIO_E_STALE);
    bad=*record;bad.execution_authorized=1;
    assert(ws63_radio_review_pcm(&bad,1,pair)==AUDIO_E_STATE);
    bad=*record;bad.fresh=0;
    assert(ws63_radio_review_pcm(&bad,1,pair)==AUDIO_E_STALE);
    assert(ws63_radio_review_pcm(record,0,pair)==AUDIO_E_STATE);
    assert(ws63_radio_review_pcm(record,record->count,pair)==AUDIO_E_ARGUMENT);
}
/* An accepted PHY alone is not peer evidence for a different SDU or
 * period. The primary failure and the adapter admission are independent. */
static void peer_scope(unsigned role)
{
    const unsigned peer=1u<<AUDIO_ADMIT_PEER;
    const audio_radio_reference reference={.generation=7,.sequence=22,.role=(uint8_t)role,
        .interval_ticks=80,.local_tick=2800,.remote_tick=2800,.observed_us=10000};
    stereo_request(role);run();
    const ws63_radio_review_record *r=&state.records[0];
    assert(r->rows[1].feasible==1 && r->rows[1].decision==AUDIO_ADMIT_NATIVE &&
        (r->decisions[1].reasons&peer) && !r->decisions[1].admitted &&
        !r->selected && !r->execution_authorized && !r->rows[1].quote.proofs);
    /* Same 1440B SDU, but changing 10ms to 5ms consumes both exchanges.
     * The real plan may not commit a two-SDU group even in the large pool. */
    audio_iob_limits lim=input.limits;lim.max_sdu=AUDIO_MAX_SDU;
    audio_iob_plan plan,old;
    memset(&plan,0xa5,sizeof(plan));
#ifdef WS63_AUDIO_PCM_1440_POOL
    assert(audio_iob_plan_build(&input.accepted,(uint8_t)role,&reference,7,10000,&lim,&plan)==AUDIO_OK);
#endif
    memcpy(&old,&plan,sizeof(old));
    assert(audio_iob_plan_build(&state.budget.wire,(uint8_t)role,&reference,7,10000,&lim,&plan)==AUDIO_E_UNSUPPORTED);
    assert(!memcmp(&old,&plan,sizeof(old)));
    /* No, first, or second short legacy quota crossed with no, first,
     * or second radio-direction change. An early quota failure must not
     * suppress a missing peer scope in the as-yet uncosted direction. */
    for(unsigned short_slot=0;short_slot<3;short_slot++)for(unsigned changed=0;changed<3;changed++) {
        setup(role);business.required_bandwidth_mhz=4;
        if(short_slot==1) {
            input.accepted.first_pdu=1439;
            input.accepted.first_new_packets=input.accepted.events=2;
        } else if(short_slot==2) {
            input.accepted.second_pdu=1439;
            input.accepted.second_new_packets=input.accepted.events=2;
        }
        if(changed) {
            unsigned logical=changed==1?role:1u-role;
            business.direction[logical].sample_rate_hz=16000;
            business.direction[logical].valid_bits=16;
        }
        run();
        assert(!!(r->decisions[1].reasons&peer)==!!changed && !r->decisions[1].admitted &&
            !r->selected && !r->execution_authorized && !r->rows[1].quote.proofs);
        if(short_slot) {
            assert(r->rows[1].decision==AUDIO_ADMIT_NATIVE && !r->rows[1].feasible &&
                r->rows[1].error.stage==AUDIO_BUSINESS_BUDGET_STORAGE &&
                r->rows[1].error.direction==short_slot-1);
        } else {
            assert(r->rows[1].feasible==1 &&
                r->rows[1].decision==(changed?AUDIO_ADMIT_PEER:AUDIO_ADMIT_UNKNOWN));
        }
    }
    /* A second event by itself does not change SDU/period evidence. */
    setup(role);input.accepted.events=2;run();
    assert(r->rows[1].decision==AUDIO_ADMIT_NATIVE && !(r->decisions[1].reasons&peer));
    /* Change one length at the old period. Keep the resource rejection. */
    setup(role);business.required_bandwidth_mhz=4;
    business.direction[role].sample_rate_hz=16000;business.direction[role].valid_bits=16;
    input.tx_maximum_sdu=319;run();
    assert(r->rows[1].decision==AUDIO_ADMIT_RESOURCE && (r->decisions[1].reasons&peer) &&
        !r->selected && !r->execution_authorized);
    /* Per-candidate reasons include a failed 2.5ms alternative. The same
     * candidate's retained first feasible 10ms quote remains unchanged. */
    setup(role);business.required_bandwidth_mhz=4;
    business.direction[role].period_count=2;business.direction[role].period_us[1]=2500;
    run();
    assert(r->rows[1].calls==2 && r->rows[1].feasible==1 && (r->decisions[1].reasons&peer) &&
        r->rows[1].quote.period_us[role]==10000 && r->rows[1].decision==AUDIO_ADMIT_UNKNOWN &&
        !r->selected && !r->execution_authorized);
}
/* A 4 MHz two-SDU BODY quote keeps the native refusal and the
 * independent local resource findings for this same review. */
static void native_batch_resources(unsigned role)
{
    const unsigned resource=1u<<AUDIO_ADMIT_RESOURCE;
    for(unsigned large=0;large<3;large++) {
        stereo_request(role);
        input.accepted.anchor_delay_us=5500;input.accepted.reference_delay_us=6500;
        input.limits.buffer_bytes=1451;input.limits.max_sdu=1440;input.limits.max_pdu=1447;
        input.limits.buffer_layout=AUDIO_IOB_BUFFER_COMPLETE_PDU;
        input.tx_body_input=1;business.schema_version=AUDIO_BUSINESS_RECEIVE_VERSION;
        for(unsigned d=0;d<2;d++) {
            input.frame_layout[d]=(audio_iob_periodic_layout){1,1,1,4};
            business.direction[d].playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;
            if(d!=large && large<2) {
                business.direction[d].channels=1;
                if(role==d)input.accepted.first_sdu=720;else input.accepted.second_sdu=720;
            }
            input.source[d]=(audio_iob_business_source){
                .ready_phase_us=AUDIO_WS63_PERIODIC_READY_PHASE_US,.jitter_us=AUDIO_WS63_PERIODIC_READY_JITTER_US,
                .submit_us=500,.host_us=2000,.clock_error_us=250,.producer_cutoff_us=-1000,
                .delivery_response_us=2000,.consume_response_us=1000,.timing_specified=AUDIO_SERVICE_RX_ALL,
                .complete_before_delivery=1};
        }
        for(unsigned i=0;i<4;i++,++input.snapshot.configuration_epoch) {
            input.tx_maximum_sdu=(uint16_t)(i?1443:1442);
            if(i==2) {
                input.tx_lease.known=AUDIO_TX_LEASE_ALL; /* declared ideal retirement */
                input.tx_lease.submit=(audio_submit_credit){17,2,0};
            } else if(i==3) {
                input.tx_lease.known=0;
                input.rx_lease=(audio_iob_rx_lease_policy){.records_per_event=1,.native_hold_us=500,
                    .periodic_release_us=2000,.public_hold_us=60000,.native_capacity=12,
                    .periodic_capacity=12,.public_capacity=12,.known=AUDIO_RX_LEASE_ALL};
            }
            run();
            const ws63_radio_review_record *record=&state.records[i];
            const ws63_radio_review_row *v=&record->rows[1];
            assert(v->feasible==1 && v->events==2 && v->decision==AUDIO_ADMIT_NATIVE &&
                (record->decisions[1].reasons&(1u<<AUDIO_ADMIT_NATIVE)) &&
                v->frame_extent[role].body_bytes==(large==1?723u:1443u) &&
                v->frame_extent[1u-role].body_bytes==(large==0?723u:1443u));
            if(i==2)assert(v->lease_result==AUDIO_OK && v->lease.native.peak_units==4 &&
                !v->lease.native.fits && v->lease.public_tx.fits && v->lease.submit_result==AUDIO_E_RESOURCE);
            else assert(v->lease_result==AUDIO_E_BUSY);
            if(i==3)assert(v->rx_lease_result==AUDIO_OK && v->rx_lease.public_rx.peak_units==13 &&
                v->rx_lease.native.fits && v->rx_lease.periodic.fits && !v->rx_lease.public_rx.fits);
            else assert(v->rx_lease_result==AUDIO_E_BUSY);
            assert(!!(record->decisions[1].reasons&resource)==(i>1 || (!i && large!=1)));
            assert(!(record->decisions[0].reasons&resource) && !record->selected &&
                   !record->execution_authorized && !v->quote.proofs);
        }
    }
}
static void rejected_service(audio_iob_service_reason reason,unsigned sdu)
{
    assert(state.used<WS63_RADIO_REVIEWS);
    run();
    const ws63_radio_review_record *record=&state.records[state.used-1u];
    const ws63_radio_review_row *r=&record->rows[1];
    int unknown=reason==AUDIO_SERVICE_TIMING_UNKNOWN;
    assert(record->fresh && record->anchor_us==8000 && record->reference_us==6000 &&
        !record->rows[0].calls && record->business.security_required && record->input.limits.mic_bytes==4);
    assert(r->calls==1 && !r->feasible && r->model_result==(unknown?AUDIO_E_BUSY:AUDIO_E_TIMEOUT));
    assert(r->error.stage==AUDIO_BUSINESS_BUDGET_SERVICE && r->error.service.reason==reason &&
        r->error.service.direction==0 && r->error.service.sdu==sdu);
    /* The service rejection is primary. Timing inputs cannot repair a
     * 5ms-only business on this 10ms, single-SDU-per-group adapter. */
    assert(record->decisions[1].reasons&(1u<<AUDIO_ADMIT_NATIVE));
    assert(r->decision==(unknown?AUDIO_ADMIT_UNKNOWN:AUDIO_ADMIT_DEADLINE) &&
        (record->decisions[1].reasons&(1u<<r->decision)) && !record->decisions[1].admitted);
    assert(r->lease_result==AUDIO_E_STATE && r->rx_lease_result==AUDIO_E_STATE &&
        !r->quote.proofs && !record->selected && !record->execution_authorized);
    ++input.snapshot.configuration_epoch;
}
/* Check a known local input shortage even when SERVICE cannot finish.
 * A 640 B SDU in two fragments still needs only 323 B per local input. */
static void service_input_limit(unsigned role)
{
    for(unsigned profile=0;profile<3;profile++) {
        stereo_request(role);
        input.limits.buffer_layout=AUDIO_IOB_BUFFER_COMPLETE_PDU;
        business.schema_version=AUDIO_BUSINESS_RECEIVE_VERSION;
        if(profile) {
            input.accepted.first_sdu=input.accepted.second_sdu=320;
            input.accepted.first_pdu=input.accepted.second_pdu=327;
            input.accepted.first_max_time=input.accepted.second_max_time=4;
            input.accepted.event_interval=8;
        }
        for(unsigned d=0;d<2;d++) {
            input.frame_layout[d]=(audio_iob_periodic_layout){1,1,1,4};
            audio_business_direction *b=&business.direction[d];
            b->playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;
            if(profile) {
                b->channels=1;b->valid_bits=16;b->period_us[0]=b->preferred_period_us=10000;
                b->sample_rate_hz=profile==2 && !d?32000u:16000u;
            }
        }
        unsigned needed=profile?323u:1443u;
        for(unsigned i=0;i<3;i++) {
            input.tx_body_input=(uint8_t)(i!=2);
            input.tx_maximum_sdu=(uint16_t)(needed-(i!=1));
            run();++input.snapshot.configuration_epoch;
            const ws63_radio_review_record *r=&state.records[i];
            const ws63_radio_review_row *v=&r->rows[1];
            assert(!v->feasible && v->error.stage==AUDIO_BUSINESS_BUDGET_SERVICE &&
                v->error.service.reason==AUDIO_SERVICE_TIMING_UNKNOWN && v->decision==AUDIO_ADMIT_UNKNOWN);
            assert(v->lease_result==AUDIO_E_STATE && v->rx_lease_result==AUDIO_E_STATE &&
                !v->quote.proofs && !r->execution_authorized && !r->selected);
            assert(!!(r->decisions[1].reasons&(1u<<AUDIO_ADMIT_RESOURCE))==(i==0));
            assert(!(r->decisions[0].reasons&(1u<<AUDIO_ADMIT_RESOURCE)));
        }
        input.tx_body_input=1;
        if(!profile) {
            input.tx_maximum_sdu=1440;
            for(unsigned d=0;d<2;d++) {
                input.source[d].timing_specified=AUDIO_SERVICE_RX_ALL;
                input.source[d].delivery_response_us=AUDIO_WS63_PERIODIC_RESPONSE_US;
                input.source[d].consume_response_us=AUDIO_WS63_PERIODIC_CONSUME_US;
                input.source[d].clock_error_us=AUDIO_WS63_PERIODIC_CLOCK_US;
            }
            rejected_service(AUDIO_SERVICE_PLAYOUT,0);
            assert(state.records[3].decisions[1].reasons&(1u<<AUDIO_ADMIT_RESOURCE));
        } else if(profile==1) {
            /* The other direction needs 323 B. This local 160 B SDU fits. */
            business.direction[0].sample_rate_hz=8000;
            input.tx_maximum_sdu=163;
            run();
            assert(state.records[3].rows[1].error.stage==AUDIO_BUSINESS_BUDGET_SERVICE &&
                !(state.records[3].decisions[1].reasons&(1u<<AUDIO_ADMIT_RESOURCE)));
        }
    }
}
static void native_batch_scope(unsigned role)
{
    /* Synthetic post-reservation input. Preserve both opportunities for
     * one new SDU. An extra event does not promise a retry. */
    setup(role);input.accepted.events=2;
    input.tx_lease.known=AUDIO_TX_LEASE_ALL; /* ideal retirement, no RF claim */
    input.tx_lease.submit=(audio_submit_credit){17,2,0};run();
    const ws63_radio_review_record *record=&state.records[0];
    const ws63_radio_review_row *row=&record->rows[1];
    assert(row->feasible && row->events==2 && row->new_pdus[0]==1 && row->new_pdus[1]==1 &&
        row->quote.reservation_us==9250u+role*500u && row->decision==AUDIO_ADMIT_NATIVE &&
        !row->quote.proofs && !record->selected && !record->execution_authorized);
    assert(row->lease_result==AUDIO_OK && row->lease.submit_result==AUDIO_OK &&
        row->lease.public_tx.peak_units==2 && row->lease.native.longest_hold_us==10529u+role*1750u);
    /* A third opportunity cannot disappear when rebuilding the quota. */
    input.accepted.events=3;++input.snapshot.configuration_epoch;run();
    row=&state.records[1].rows[1];
    assert(!row->feasible && row->error.stage==AUDIO_BUSINESS_BUDGET_SLOTS &&
        (state.records[1].decisions[1].reasons&(1u<<AUDIO_ADMIT_NATIVE)));
    for(unsigned d=0;d<2;d++) {
        setup(role);
        if(d)input.accepted.second_flush=2;else input.accepted.first_flush=2;
        input.tx_lease.known=AUDIO_TX_LEASE_ALL;input.tx_lease.callback_us=15000;
        input.tx_lease.submit=(audio_submit_credit){17,2,0};
        run();row=&record->rows[1];
        assert(row->feasible && row->events==1 && row->decision==AUDIO_ADMIT_NATIVE &&
            row->lease_result==AUDIO_OK && row->lease.submit_result==AUDIO_E_RESOURCE &&
            row->quote.ready_to_consume_bound_us[d^role]==83750 &&
            row->quote.ready_to_consume_bound_us[1u-(d^role)]==73750 &&
            !row->quote.proofs && !record->selected && !record->execution_authorized);
    }
    /* One direction may have no eligible period. A second, compatible
     * alternative must not inherit a blanket exclusion from the first. */
    setup(role);business.required_bandwidth_mhz=4;
    business.schema_version=AUDIO_BUSINESS_RECEIVE_VERSION;
    for(unsigned d=0;d<2;d++)business.direction[d].playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;
    audio_business_direction *b=&business.direction[role];
    b->period_us[0]=b->preferred_period_us=5000;
    run();assert(record->rows[1].decision==AUDIO_ADMIT_UNKNOWN &&
        (record->decisions[1].reasons&(1u<<AUDIO_ADMIT_NATIVE)));
    b->period_count=2;b->period_us[1]=10000;++input.snapshot.configuration_epoch;run();
    record=&state.records[1];
    assert(record->rows[1].calls==2 && !record->rows[1].feasible &&
        (record->decisions[1].reasons&(1u<<AUDIO_ADMIT_UNKNOWN)) &&
        !(record->decisions[1].reasons&(1u<<AUDIO_ADMIT_NATIVE)) && !record->execution_authorized);
    /* The catalog precheck runs before the core validates period_count. */
    setup(role);business.direction[role].period_count=AUDIO_BUSINESS_PERIODS+1u;
    assert(ws63_radio_planner_review(&state,&input,&business)==AUDIO_E_ARGUMENT);
    assert(ws63_radio_planner_finish(&state,7,1,10500,1)==AUDIO_E_ARGUMENT && !state.busy);
}
/* The 320 B, 4 MHz periodic profile. Only the local receiver's declared
 * response or completion budget varies. No new clock or resource proof. */
static void strict_receiver(unsigned role)
{
    setup(role);
    input.accepted.first_sdu=input.accepted.second_sdu=320;
    input.accepted.first_pdu=input.accepted.second_pdu=327;
    input.accepted.first_max_time=input.accepted.second_max_time=4;
    input.accepted.event_interval=8;
    input.accepted.anchor_delay_us=3125;input.accepted.reference_delay_us=6500;
    input.tx_body_input=1;input.tx_maximum_sdu=323;
    input.limits.max_sdu=640;input.limits.max_pdu=647;input.limits.buffer_bytes=1528;
    business.schema_version=AUDIO_BUSINESS_RECEIVE_VERSION;
    for(unsigned d=0;d<2;d++) {
        input.frame_layout[d]=(audio_iob_periodic_layout){1,1,1,4};
        business.direction[d].sample_rate_hz=16000;business.direction[d].valid_bits=16;
        business.direction[d].playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;
        input.source[d]=(audio_iob_business_source){
            .ready_phase_us=AUDIO_WS63_PERIODIC_READY_PHASE_US,.jitter_us=AUDIO_WS63_PERIODIC_READY_JITTER_US,
            .submit_us=AUDIO_WS63_PERIODIC_HANDOFF_US,.host_us=2000,.clock_error_us=250,
            .producer_cutoff_us=-1000,.delivery_response_us=1999,.consume_response_us=1000,
            .timing_specified=AUDIO_SERVICE_RX_ALL,.complete_before_delivery=1};
    }
    for(unsigned i=0;i<4;i++) {
        input.source[1].delivery_response_us=1999u+i;
        if(i==3)input.source[1].host_us=role?2525u:2025u;
        run();++input.snapshot.configuration_epoch;
        const ws63_radio_review_record *r=&state.records[i];
        const ws63_radio_review_row *v=&r->rows[1];
        assert(!r->execution_authorized && !r->selected && !v->quote.proofs);
        if(i==3) {
            assert(!v->feasible && v->decision==AUDIO_ADMIT_DEADLINE && v->model_result==AUDIO_E_TIMEOUT &&
                   v->poll_result==AUDIO_E_STATE && v->error.service.reason==AUDIO_SERVICE_DELIVERY &&
                   v->error.service.direction==1u-role && v->error.service.sdu==0);
        } else {
            assert(v->feasible==1 && v->decision==AUDIO_ADMIT_UNKNOWN && v->frame_us[0]==350 &&
                   v->frame_us[1]==350 && v->poll_result==(i?AUDIO_E_BUSY:AUDIO_OK));
        }
    }
}
/* A second period matching the group is useful only if both normalized
 * SDUs fit the actual directional ceilings as single BODY packets. */
static void native_body_alternatives(unsigned role)
{
    const unsigned flag=1u<<AUDIO_ADMIT_NATIVE;
    for(unsigned wide=0;wide<2;wide++) {
        stereo_request(role);
        input.accepted.first_sdu=input.accepted.second_sdu=320;
        input.accepted.first_pdu=input.accepted.second_pdu=327;
        input.accepted.first_max_time=input.accepted.second_max_time=4;
        input.accepted.event_interval=8;input.accepted.anchor_delay_us=3125;input.accepted.reference_delay_us=6500;
        input.tx_body_input=1;input.tx_maximum_sdu=323;
        input.limits.max_sdu=AUDIO_MAX_SDU;input.limits.max_pdu=AUDIO_MAX_SDU+7;
        input.limits.buffer_bytes=1528;input.limits.buffer_layout=AUDIO_IOB_BUFFER_COMPLETE_PDU;
        business.schema_version=AUDIO_BUSINESS_RECEIVE_VERSION;
        for(unsigned d=0;d<2;d++) {
            audio_business_direction *b=&business.direction[d];
            b->period_us[1]=10000;b->period_count=2;b->playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;
            input.frame_layout[d]=(audio_iob_periodic_layout){1,1,1,4};
        }
        uint8_t buf[AUDIO_BUSINESS_RECEIVE_CANONICAL_BYTES];size_t n=0;
        assert(audio_business_encode(&business,buf,sizeof(buf),&n)==AUDIO_OK && n==sizeof(buf));
        run();
        const ws63_radio_review_record *r=&state.records[0];
        assert(r->rows[1].calls==4 && !r->rows[1].feasible && !r->selected && !r->execution_authorized);
        assert((r->decisions[1].reasons&flag) && (r->decisions[1].reasons&(1u<<r->rows[1].decision)));
        /* Missing response bounds stop the model before native evaluation.
         * 320 and 160 bytes need 327 and 167 in the corresponding radio order. */
        for(unsigned d=0;d<2;d++) {
            audio_business_direction *b=&business.direction[d];
            b->channels=1;b->valid_bits=16;b->sample_rate_hz=d==wide?16000:8000;
        }
        unsigned first=wide==role;
        input.accepted.first_sdu=first?320:160;input.accepted.second_sdu=first?160:320;
        input.accepted.first_pdu=first?327:167;input.accepted.second_pdu=first?167:327;
        ++input.snapshot.configuration_epoch;run();
        r=&state.records[1];
        assert(r->rows[1].calls==4 && !r->rows[1].feasible && !(r->decisions[1].reasons&flag));
        ++input.snapshot.configuration_epoch;input.limits.max_pdu=326;run();
        r=&state.records[2];
        assert((r->decisions[1].reasons&flag) && !r->execution_authorized);
        ++input.snapshot.configuration_epoch;input.limits.max_pdu=327;run();
        assert(!(state.records[3].decisions[1].reasons&flag));
    }
}
static void stereo_receive_budget(unsigned role)
{
    /* Use only the geometry, declared source/Host times and pool ceilings of
     * control-cache20-b20-g301-20261107-r1 (mono10ms, A8/R6). The stereo
     * request is hypothetical. No retiming, peer agreement or installation. */
    stereo_request(role);
    input.tx_maximum_sdu=input.limits.max_sdu=1440;
    input.limits.max_pdu=1447;input.limits.buffer_bytes=1528;
    input.limits.buffer_layout=AUDIO_IOB_BUFFER_SINGLE_SDU;
    business.schema_version=AUDIO_BUSINESS_RECEIVE_VERSION;
    for(unsigned d=0;d<2;d++)business.direction[d].playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;
    rejected_service(AUDIO_SERVICE_TIMING_UNKNOWN,0);
    /* Apply the periodic response assumptions to the same 3ms Host model.
     * At 3375us against 13000us the second opportunity leaves only 375us
     * for dispatch and clock error. 10ms is a model input only. */
    for(unsigned d=0;d<2;d++) {
        input.source[d].timing_specified=AUDIO_SERVICE_RX_ALL;
        input.source[d].delivery_response_us=AUDIO_WS63_PERIODIC_RESPONSE_US;
        input.source[d].consume_response_us=AUDIO_WS63_PERIODIC_CONSUME_US;
        input.source[d].clock_error_us=AUDIO_WS63_PERIODIC_CLOCK_US;
    }
    rejected_service(AUDIO_SERVICE_PLAYOUT,0);
    /* A 20ms cache clears that check but the first direction alone needs
     * 10750 + 1404 + 3000 + 20000 + 1000 + 250 = 36404us from ready. */
    for(unsigned d=0;d<2;d++)business.direction[d].playout_target_us=20000;
    rejected_service(AUDIO_SERVICE_DEADLINE,0);
    /* Independently apply the periodic producer envelope. Its last SDU can
     * be ready at -1000us, leaving no handoff before the -1000us cutoff. */
    for(unsigned d=0;d<2;d++) {
        input.source[d].ready_phase_us=AUDIO_WS63_PERIODIC_READY_PHASE_US;
        input.source[d].jitter_us=AUDIO_WS63_PERIODIC_READY_JITTER_US;
        input.source[d].submit_us=AUDIO_WS63_PERIODIC_HANDOFF_US;
    }
    rejected_service(AUDIO_SERVICE_SOURCE_SETUP,1);
}
#endif
static void accepted_slots(void)
{
    for(unsigned d=0;d<2;d++) {
        unsigned pdu=d?input.accepted.second_pdu:input.accepted.first_pdu;
        audio_iob_direction phy={.pdu_max=(uint16_t)pdu,.storage_bytes=(uint16_t)(pdu+input.limits.mic_bytes),
            .frame=(uint8_t)input.accepted.first_frame,.bandwidth=(uint8_t)input.accepted.first_bw,
            .pilot=(uint8_t)input.accepted.first_pilot};
        uint32_t us=0;assert(audio_ws63_radio_airtime(NULL,&phy,&us)==AUDIO_OK);
        unsigned ticks=(us+125u+124u)/125u;
        if(d)input.accepted.second_max_time=ticks;else input.accepted.first_max_time=ticks;
    }
    input.accepted.event_interval=input.accepted.first_max_time+input.accepted.second_max_time;
}
#ifdef WS63_AUDIO_PCM_PSK4M
/* Same retained PDU in the measured quote and the real native plan. The
 * shorter DATA is legal business input, not a supported PCM service claim. */
static void native_slot_ceiling(unsigned role)
{
    const unsigned native=1u<<AUDIO_ADMIT_NATIVE;
    const audio_radio_reference reference={.generation=7,.sequence=22,.role=(uint8_t)role,
        .interval_ticks=80,.local_tick=2800,.remote_tick=2800,.observed_us=10000};
    for(unsigned mic=0;mic<=4;mic+=4)for(unsigned short_mask=0;short_mask<4;short_mask++) {
        setup(role);business.required_bandwidth_mhz=4;
        business.security_required=(uint8_t)(mic!=0);
        input.accepted.first_sdu=input.accepted.second_sdu=320;
        input.accepted.first_pdu=input.accepted.second_pdu=327;
        input.limits.max_sdu=AUDIO_MAX_SDU;input.limits.max_pdu=AUDIO_MAX_SDU+7u;
        input.limits.mic_bytes=(uint8_t)mic;input.limits.buffer_bytes=(uint16_t)(AUDIO_MAX_SDU+mic);
        input.limits.buffer_layout=AUDIO_IOB_BUFFER_COMPLETE_PDU;
        input.tx_body_input=1;input.tx_maximum_sdu=323;
        for(unsigned d=0;d<2;d++) {
            input.frame_layout[d]=(audio_iob_periodic_layout){1,1,1,(uint8_t)mic};
            business.direction[d].sample_rate_hz=short_mask&(1u<<d)?8000u:16000u;
            business.direction[d].valid_bits=16;
        }
        accepted_slots();
        for(unsigned spare=0;spare<2;spare++) {
            audio_iob_plan plan;
            assert(audio_iob_plan_build(&input.accepted,(uint8_t)role,&reference,7,10000,&input.limits,&plan)==AUDIO_OK);
            run();
            const ws63_radio_review_record *record=&state.records[spare];
            const ws63_radio_review_row *row=&record->rows[1];
            int blocked=short_mask && !spare;
            assert(row->feasible && row->decision==(short_mask?AUDIO_ADMIT_PEER:AUDIO_ADMIT_UNKNOWN) &&
                !record->selected && !record->execution_authorized && !row->quote.proofs);
            for(unsigned d=0;d<2;d++) {
                unsigned small=!!(short_mask&(1u<<(d^role)));
                assert(row->frame_extent[d].pdu_limit==327 && row->frame_extent[d].pdu_bytes==(small?167u:327u));
            }
            assert(audio_iob_plan_build(&state.budget.wire,(uint8_t)role,&reference,7,10000,&input.limits,&plan)==
                (blocked?AUDIO_E_UNSUPPORTED:AUDIO_OK));
            assert(!!(record->decisions[1].reasons&native)==blocked);
            assert(!(record->decisions[0].reasons&native));
            ++input.accepted.first_max_time;++input.accepted.second_max_time;
            input.accepted.event_interval+=2;++input.snapshot.configuration_epoch;
        }
    }
}
static void native_input_limit(unsigned role)
{
    for(unsigned small=0;small<2;small++)for(unsigned mic=0;mic<=4;mic+=4) {
        setup(role);business.required_bandwidth_mhz=4;
        input.limits.mic_bytes=(uint8_t)mic;business.security_required=(uint8_t)(mic!=0);
        input.limits.buffer_layout=AUDIO_IOB_BUFFER_COMPLETE_PDU;
        input.frame_layout[0]=input.frame_layout[1]=(audio_iob_periodic_layout){1,1,1,(uint8_t)mic};
        /* Keep opposite demand different. Local TX is second on T. */
        unsigned short_direction=small?0u:1u;
        business.direction[short_direction].sample_rate_hz=16000;business.direction[short_direction].valid_bits=16;
        unsigned tx=small?320u:1440u;
        if(role==short_direction)input.accepted.first_sdu=320;else input.accepted.second_sdu=320;
        /* Explicit geometry alone cannot infer the native owner. */
        input.tx_maximum_sdu=(uint16_t)tx;run();
        assert(state.records[0].rows[1].decision==AUDIO_ADMIT_UNKNOWN);
        input.tx_body_input=1;
        for(unsigned n=1;n<=3;n++) {
            ++input.snapshot.configuration_epoch;input.tx_maximum_sdu=(uint16_t)(tx+n);run();
            const ws63_radio_review_record *record=&state.records[n];
            const ws63_radio_review_row *row=&record->rows[1];
            assert(row->feasible && row->frame_extent[role].body_bytes==tx+3 &&
                row->quote.sdu_bytes[0]==tx && row->quote.sdu_bytes[1]!=tx);
            assert(row->decision==(n==3?AUDIO_ADMIT_UNKNOWN:AUDIO_ADMIT_RESOURCE) &&
                !!(record->decisions[1].reasons&(1u<<AUDIO_ADMIT_RESOURCE))==(n!=3));
            assert(!record->selected && !record->execution_authorized);
        }
    }
    setup(role);input.tx_body_input=1;
    assert(ws63_radio_planner_review(&state,&input,&business)==AUDIO_E_ARGUMENT && !state.used);
    input.tx_body_input=2;
    assert(ws63_radio_planner_review(&state,&input,&business)==AUDIO_E_ARGUMENT && !state.used);
}
static void native_ceiling(unsigned role)
{
    const audio_radio_reference reference={.generation=7,.sequence=22,.role=(uint8_t)role,
        .interval_ticks=80,.local_tick=1600,.remote_tick=1600,.observed_us=10000};
    /* The declared maximum, not the size of this packet, reaches the
     * installer's buffer check. Isolate the gate with a single small SDU. */
    for(unsigned mic=0;mic<=4;mic+=4)for(unsigned over=0;over<=2;over++) {
        setup(role);
        input.limits.mic_bytes=(uint8_t)mic;input.limits.buffer_bytes=1528;
        input.limits.buffer_layout=AUDIO_IOB_BUFFER_COMPLETE_PDU;
        business.security_required=(uint8_t)(mic!=0);business.required_bandwidth_mhz=4;
        input.frame_layout[0]=input.frame_layout[1]=(audio_iob_periodic_layout){1,1,1,(uint8_t)mic};
        input.accepted.first_sdu=input.accepted.second_sdu=320;
        input.accepted.first_pdu=AUDIO_MAX_SDU+(over==1);
        input.accepted.second_pdu=AUDIO_MAX_SDU+(over==2);
        for(unsigned d=0;d<2;d++) {
            business.direction[d].sample_rate_hz=16000;business.direction[d].valid_bits=16;
            uint16_t required=0;
            assert(audio_iob_buffer_measure(320,d?input.accepted.second_pdu:input.accepted.first_pdu,
                (uint8_t)mic,AUDIO_IOB_BUFFER_COMPLETE_PDU,&required)==AUDIO_OK);
            assert((required>AUDIO_MAX_SDU+mic)==(over==1u+d));
        }
        accepted_slots();
        input.limits.max_sdu=input.tx_maximum_sdu=AUDIO_MAX_SDU;
        input.limits.max_pdu=AUDIO_MAX_SDU+7u;
        audio_iob_plan plan;
        assert(audio_iob_plan_build(&input.accepted,(uint8_t)role,&reference,7,10000,&input.limits,&plan)==AUDIO_OK);
        audio_iob_limits fixed=input.limits;
        fixed.buffer_bytes=(uint16_t)(AUDIO_MAX_SDU+mic);
        audio_iob_plan saved;memcpy(&saved,&plan,sizeof(saved));
        assert(audio_iob_plan_build(&input.accepted,(uint8_t)role,&reference,7,10000,&fixed,&plan)==
            (over?AUDIO_E_UNSUPPORTED:AUDIO_OK));
        if(over)assert(!memcmp(&saved,&plan,sizeof(saved)));
        run();
        const ws63_radio_review_record *record=&state.records[0];
        const ws63_radio_review_row *row=&record->rows[1];
        assert(row->feasible && row->frame_extent[0].pdu_bytes==327 && row->frame_extent[1].pdu_bytes==327 &&
            row->model_result==AUDIO_OK && row->decision==AUDIO_ADMIT_UNKNOWN);
        assert(!!(record->decisions[1].reasons&(1u<<AUDIO_ADMIT_NATIVE))==!!over);
        assert(!record->selected && !record->execution_authorized);
        if(over) { /* candidate query clamps the retained quota to limits.max_pdu */
            ++input.snapshot.configuration_epoch;input.limits.max_pdu=AUDIO_MAX_SDU;run();
            assert(state.records[1].rows[1].feasible &&
                !(state.records[1].decisions[1].reasons&(1u<<AUDIO_ADMIT_NATIVE)));
        }
    }
#ifdef WS63_AUDIO_PCM_1440_POOL
    /* Hold BN1 and the legacy 10 ms 1440-byte wire fixed to isolate just
     * storage accounting, below the independent 320-byte profile guard. */
    setup(role);
    audio_iob_limits lim=input.limits;lim.max_sdu=1440;lim.max_pdu=1447;
    lim.buffer_layout=AUDIO_IOB_BUFFER_SINGLE_SDU;lim.buffer_bytes=1444;
    audio_iob_plan mono;
    assert(audio_iob_plan_build(&input.accepted,(uint8_t)role,&reference,7,10000,&lim,&mono)==AUDIO_OK);
    assert(mono.tx.buffer_bytes==1444 && mono.tx.storage_bytes==1451);
    input.limits=lim;run();
    assert(state.records[0].rows[1].feasible && !(state.records[0].decisions[1].reasons&(1u<<AUDIO_ADMIT_NATIVE)));
    lim.buffer_layout=AUDIO_IOB_BUFFER_COMPLETE_PDU;
    assert(audio_iob_plan_build(&input.accepted,(uint8_t)role,&reference,7,10000,&lim,&mono)==AUDIO_E_UNSUPPORTED);
    lim.buffer_bytes=1450;
    assert(audio_iob_plan_build(&input.accepted,(uint8_t)role,&reference,7,10000,&lim,&mono)==AUDIO_E_UNSUPPORTED);
    lim.buffer_bytes=1451; /* model-only counterfactual */
    assert(audio_iob_plan_build(&input.accepted,(uint8_t)role,&reference,7,10000,&lim,&mono)==AUDIO_OK);
    assert(mono.tx.buffer_bytes==1451 && mono.rx.buffer_bytes==1451);
#endif
    /* A timed 5 ms stereo query may fail before resource analysis.
     * Keep that cause in addition to the fixed native storage limit. */
    stereo_request(role);input.limits.buffer_bytes=1528;
    input.limits.buffer_layout=AUDIO_IOB_BUFFER_COMPLETE_PDU;
    input.frame_layout[0]=input.frame_layout[1]=(audio_iob_periodic_layout){1,1,1,4};
    business.schema_version=AUDIO_BUSINESS_RECEIVE_VERSION;
    for(unsigned d=0;d<2;d++)business.direction[d].playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;
    rejected_service(AUDIO_SERVICE_TIMING_UNKNOWN,0);
    assert(state.records[0].decisions[1].reasons&(1u<<AUDIO_ADMIT_NATIVE));
}
#endif
static void framed(void)
{
    for(unsigned role=0;role<2;role++)for(unsigned secure=0;secure<2;secure++) {
        setup(role);
        input.limits.mic_bytes=(uint8_t)(secure?4:0);business.security_required=(uint8_t)secure;
        input.frame_layout[0]=input.frame_layout[1]=(audio_iob_periodic_layout){1,1,1,(uint8_t)(secure?4:0)};
#ifdef WS63_AUDIO_PCM_PSK4M
        const unsigned row=1,bytes=1440,quota=727;
        business.required_bandwidth_mhz=4;
#else
        const unsigned row=0,bytes=320,quota=167;
        business.required_bandwidth_mhz=1;
#endif
        input.accepted.first_pdu=input.accepted.second_pdu=quota;
        for(unsigned d=0;d<2;d++){input.source[d].host_us=500;input.source[d].submit_us=500;}
        /* The same complete-PDU ceiling is smaller than the SDU. Legacy
         * opaque cannot interpret it; explicit framing derives two DATA PDUs.
         * Do not claim the existing native BN1 gate supports those two. */
        accepted_slots();
        ws63_radio_review_input original=input;run();
        const ws63_radio_review_record *record=&state.records[0];const ws63_radio_review_row *r=&record->rows[row];
        assert(r->feasible==1 && r->model_result==AUDIO_OK && r->decision==AUDIO_ADMIT_NATIVE &&
            r->new_pdus[0]==2 && r->new_pdus[1]==2 && !record->selected && !record->execution_authorized);
        for(unsigned d=0;d<2;d++)assert(r->frame_extent[d].data.max_sdu_bytes==bytes &&
            r->frame_extent[d].data.max_fragment_data_bytes==bytes/2 && r->frame_extent[d].body_bytes==bytes/2+3 &&
            r->frame_extent[d].pdu_bytes==quota && r->frame_extent[d].phy_data_bytes==quota+input.limits.mic_bytes &&
            r->frame_extent[d].body_with_mic_bytes==bytes/2+3+input.limits.mic_bytes && r->frame_extent[d].fragments==2);
        assert(!memcmp(&input,&original,sizeof(input)) &&
            !memcmp(record->input.frame_layout,original.frame_layout,sizeof(input.frame_layout)));
        /* All stored views are VALUES. Reusing caller input/workspace cannot
         * change the completed query's geometry, lease identity or layout. */
        static ws63_radio_review_record saved;saved=*record;
        input.snapshot.configuration_epoch++;input.frame_layout[0]=input.frame_layout[1]=(audio_iob_periodic_layout){0};run();
        assert(!memcmp(&saved,&state.records[0],sizeof(saved)) && !state.records[1].rows[row].feasible &&
            state.records[1].rows[row].decision==AUDIO_ADMIT_NATIVE);
        for(unsigned d=0;d<2;d++)assert(!state.records[1].rows[row].frame_extent[d].pdu_bytes);
        /* Same format can use a larger complete PDU for a single body. */
        input=original;input.snapshot.configuration_epoch=3;
        input.accepted.first_pdu=input.accepted.second_pdu=bytes+7;accepted_slots();run();
        r=&state.records[2].rows[row];assert(r->feasible && r->frame_extent[0].fragments==1 &&
            r->frame_extent[0].body_bytes==bytes+3 && r->frame_extent[0].pdu_bytes==bytes+7 &&
            !state.records[2].execution_authorized);
        /* Fixed accepted ceiling, shorter BUSINESS demand: no padding to the
         * quota, no stale old_pdu-old_sdu and no reinterpretation as DATA. */
        input.snapshot.configuration_epoch=4;
        for(unsigned d=0;d<2;d++)business.direction[d].sample_rate_hz/=2;
        run();r=&state.records[3].rows[row];assert(r->feasible && r->frame_extent[0].fragments==1 &&
            r->frame_extent[0].pdu_limit==bytes+7 && r->frame_extent[0].pdu_bytes==bytes/2+7 &&
            r->frame_extent[0].data.max_sdu_bytes==bytes/2 && !state.records[3].execution_authorized);
    }
    /* Reject format ambiguity before consuming a review/epoch or publishing
     * partial state. These are permanent contract errors, not credit BUSY. */
    for(unsigned kind=0;kind<7;kind++) {
        setup(0);input.frame_layout[0]=input.frame_layout[1]=(audio_iob_periodic_layout){1,1,1,4};
        audio_result expected=AUDIO_E_UNSUPPORTED;
        switch(kind) {
        case 0:input.frame_layout[1].version=0;break;
        case 1:input.frame_layout[1].linked=0;break;
        case 2:input.frame_layout[0].version=input.frame_layout[1].version=2;break;
        case 3:input.frame_layout[0].mic_bytes=input.frame_layout[1].mic_bytes=0;expected=AUDIO_E_SECURITY;break;
        case 4:input.limits.buffer_layout=AUDIO_IOB_BUFFER_SINGLE_SDU;break;
        case 5:input.accepted.first_adaptation=1;break;
        default:input.frame_layout[0].version=input.frame_layout[1].version=0;expected=AUDIO_E_ARGUMENT;break;
        }
        assert(ws63_radio_planner_review(&state,&input,&business)==expected && !state.busy &&
            !state.reviews && !state.last_epoch && !state.used);
    }
    puts("Value-owned frame layout -> radio/service/leases: MODEL ONLY, native/proof gates retained");
}
#ifdef WS63_AUDIO_VENDOR_GFSK2M
static void vendor_review(void)
{
    /* 309 hi3372-native-install-309-20261213 RADIO_REVIEW_INPUT.
     * This is the internal B0/B2 translation, not a captured standard LLCP. */
    static const uint8_t translated[]={
        0x08,0x00,0x38,0xbd,0x00,0x00,0x50,0x00,0x1a,0x00,0x7d,0x00,0x7d,0x00,
        0x01,0x00,0x00,0x00,0x00,0x00,0x00,0x24,0xf5,0xad,0x5b,0xf5,0xad,0x5b,
        0x00,0xf5,0x40,0x01,0x14,0x10,0x27,0x00,0x71,0x02,0x47,0x39,0x4a,0x83,
        0x06,0x11,0xf1,0x2b,0x00,0x00,0xf1,0x2b,0x00,0x00,0x01,0x01,0x68,0x07
    };
    setup(1);
    assert(audio_iob_wire_decode(AUDIO_IOB_ESTABLISH,translated,sizeof(translated),&input.accepted)==AUDIO_OK);
    input.limits.max_sdu=640;input.limits.max_pdu=647;input.limits.buffer_bytes=1528;
    input.limits.buffer_layout=AUDIO_IOB_BUFFER_SINGLE_SDU;
    input.tx_maximum_sdu=320;input.parent.phase_us=5000;
    ws63_radio_review_input original=input;
    run();
    ws63_radio_review_record *r=&state.records[0];
    assert(r->count==2 && r->decisions[0].candidate_id==1 && r->decisions[1].candidate_id==3);
    assert(!r->selected && !r->execution_authorized && !memcmp(&original,&input,sizeof(input)));
    for(unsigned i=0;i<r->count;i++) {
        const ws63_radio_review_row *row=&r->rows[i];
        printf("translated id=%u calls=%u model=%d stage=%u service=%u decision=%u reasons=%u\n",
            r->decisions[i].candidate_id,row->calls,row->model_result,row->error.stage,
            row->error.service.reason,row->decision,r->decisions[i].reasons);
    }
    assert(r->rows[0].calls==1 && !r->rows[0].feasible && r->rows[1].calls==1);
    assert(!r->anchor_us && !r->reference_us && r->rows[0].error.stage==AUDIO_BUSINESS_BUDGET_PARENT);
    assert(!r->rows[1].feasible && r->rows[1].model_result==AUDIO_E_TIMEOUT &&
        r->rows[1].error.stage==AUDIO_BUSINESS_BUDGET_SERVICE &&
        r->rows[1].error.service.reason==AUDIO_SERVICE_SOURCE_SETUP &&
        r->rows[1].decision==AUDIO_ADMIT_DEADLINE);
    /* Neither a later radio nor a larger buffer repairs a missed source cutoff. */
    assert(ws63_radio_planner_review(&state,&input,&business)==AUDIO_E_STALE);
    /* Independent synthetic time contract. Review both directions and require
     * a sparse ID even when the policy filters out the first row. */
    for(unsigned role=0;role<2;role++) {
        setup(role);
        input.accepted.first_bw=input.accepted.second_bw=1;
        input.accepted.first_max_time=input.accepted.second_max_time=13;
        input.accepted.event_interval=26;input.parent.phase_us=5000;
        business.required_bandwidth_mhz=2;run();
        r=&state.records[0];ws63_radio_review_row *row=&r->rows[1];
        assert(!r->rows[0].calls && row->calls==1 && row->feasible==1);
        assert(row->quote.candidate_id==3 && row->quote.candidate_version==2 &&
            row->frame_us[0]==1382 && row->frame_us[1]==1382 && row->first_ticks==13 &&
            row->second_ticks==13 && row->event_ticks==26 && row->events==1);
        assert(row->decision==AUDIO_ADMIT_UNKNOWN && !row->quote.proofs && !r->execution_authorized);
        input.frame_layout[0]=input.frame_layout[1]=(audio_iob_periodic_layout){1,1,1,4};
        input.snapshot.configuration_epoch++;run();
        row=&state.records[1].rows[1];
        assert(row->feasible && row->quote.candidate_id==3 && row->frame_extent[0].phy_data_bytes==331 &&
            row->frame_extent[1].fragments==1 && !state.records[1].execution_authorized);
        input.accepted.second_bw=0;input.accepted.second_max_time=24;
        input.accepted.event_interval=37;input.snapshot.configuration_epoch++;run();
        row=&state.records[2].rows[1];
        assert(row->decision==AUDIO_ADMIT_PEER && !state.records[2].execution_authorized);
        business.required_bandwidth_mhz=4;input.snapshot.configuration_epoch++;run();
        r=&state.records[3];
        assert(!r->rows[0].calls && !r->rows[1].calls && !r->execution_authorized);
        setup(role);
        input.accepted.first_bw=input.accepted.second_bw=1;
        input.accepted.first_max_time=input.accepted.second_max_time=13;
        input.accepted.event_interval=26;input.parent.phase_us=5000;
        input.limits.buffer_bytes=323;
        run();r=&state.records[0];
        assert(!r->rows[1].feasible && !r->execution_authorized);
    }
}
#endif
int main(int argc,char **argv)
{
#ifdef WS63_AUDIO_VENDOR_GFSK2M
    if(argc==2 && !strcmp(argv[1],"--vendor")){vendor_review();return 0;}
#endif
    if(argc==2 && !strcmp(argv[1],"--framed")){framed();return 0;}
    for(unsigned role=0;role<2;role++) {
        setup(role);ws63_radio_review_input saved_input=input;audio_business_contract saved_business=business;run();
        assert(!memcmp(&input,&saved_input,sizeof(input)) && !memcmp(&business,&saved_business,sizeof(business)));
        ws63_radio_review_record *r=&state.records[0];
#ifdef WS63_AUDIO_PCM_PSK4M
        unsigned row=1;const unsigned reservation=5875u+role*500u;
#else
        unsigned row=0;const unsigned reservation=8500u+role*500u;
#endif
        assert(r->rows[row].feasible==1 && r->rows[row].model_result==AUDIO_OK &&
            r->rows[row].quote.reservation_us==reservation && r->rows[row].quote.proofs==0);
        assert(r->fresh && !r->selected && !r->execution_authorized && state.maximum_us==500);
        assert(r->rows[row].decision==AUDIO_ADMIT_UNKNOWN && r->snapshot.resource_epoch==9);
        assert(r->rows[row].lease_result==AUDIO_E_BUSY); /* unknown is not a zero hold */
        assert(r->rows[row].rx_lease_result==AUDIO_E_BUSY && !r->rows[row].rx_lease.native.fits);
        assert(ws63_radio_planner_review(&state,&input,&business)==AUDIO_E_STALE);
        static ws63_radio_review_record first;first=*r;
        for(unsigned epoch=2;epoch<=7;epoch++) {input.snapshot.configuration_epoch=epoch;business.revision=epoch;run();}
        assert(state.reviews==7 && state.used==4 && state.omitted==3 && !memcmp(&first,&state.records[0],sizeof(first)));
    }
    for(unsigned role=0;role<2;role++)public_submit_gate(role);
    setup(0);input.available_pdus[0]=0;run();
    for(unsigned row=0;row<WS63_RADIO_ROWS;row++)if(state.records[0].rows[row].calls)
        assert(!state.records[0].rows[row].feasible && state.records[0].rows[row].model_result!=AUDIO_OK);
    /* Proven single-SDU native storage differs from the complete PHY model.
     * Tight input memory must not remove protocol/MIC airtime or grant AUTO. */
    for(unsigned role=0;role<2;role++) {
        setup(role);input.limits.buffer_layout=AUDIO_IOB_BUFFER_SINGLE_SDU;
#ifdef WS63_AUDIO_PCM_PSK4M
        input.limits.buffer_bytes=1444;const unsigned row=1,frame_us=1404;
#else
        input.limits.buffer_bytes=324;const unsigned row=0,frame_us=2754;
#endif
        run();assert(state.records[0].rows[row].feasible &&
            state.records[0].rows[row].frame_us[0]==frame_us && !state.records[0].execution_authorized);
        setup(role);input.limits.buffer_layout=AUDIO_IOB_BUFFER_SINGLE_SDU;
        input.limits.buffer_bytes=(uint16_t)(input.accepted.first_sdu+3u);run();
        assert(!state.records[0].rows[row].feasible &&
            state.records[0].rows[row].error.stage==AUDIO_BUSINESS_BUDGET_CAPACITY);
    }
    setup(0);assert(ws63_radio_planner_review(&state,&input,&business)==AUDIO_OK);
    assert(ws63_radio_planner_finish(&state,8,1,10500,1)==AUDIO_E_STALE && state.busy);
    assert(ws63_radio_planner_finish(&state,7,1,110001,1)==AUDIO_E_STALE && !state.busy && !state.records[0].fresh);
    setup(0);input.accepted.first_frame=256;
    assert(ws63_radio_planner_review(&state,&input,&business)==AUDIO_E_ARGUMENT && !state.reviews);
    /* The SAME business/PHY geometry remains feasible but cross-group native
     * holds exhaust credit. A different public pool can independently reject. */
    setup(0);input.tx_lease.known=AUDIO_TX_LEASE_ALL;input.tx_lease.take_us=20001;run();
    unsigned local_row=state.records[0].count-1u;
    ws63_radio_review_row *lease_row=&state.records[0].rows[local_row];
    assert(lease_row->model_result==AUDIO_OK && lease_row->lease_result==AUDIO_OK &&
        !lease_row->lease.native.fits && lease_row->decision==AUDIO_ADMIT_RESOURCE && !state.records[0].selected);
    setup(0);input.tx_lease.known=AUDIO_TX_LEASE_ALL;input.tx_lease.callback_us=100000;run();
    lease_row=&state.records[0].rows[state.records[0].count-1u];
    assert(lease_row->lease.native.fits && !lease_row->lease.public_tx.fits &&
        lease_row->decision==AUDIO_ADMIT_RESOURCE && !state.records[0].execution_authorized);
    /* Each RX layer can reject independently while the SAME radio geometry
     * and instantaneous PDU/SDU snapshot still fit. No capacity is borrowed. */
    for(unsigned role=0;role<2;role++)for(unsigned layer=0;layer<3;layer++) {
        setup(role);
        input.rx_lease=(audio_iob_rx_lease_policy){.records_per_event=1,.native_hold_us=500,
            .periodic_release_us=2000,.public_hold_us=60000,.native_capacity=12,
            .periodic_capacity=12,.public_capacity=12,.known=AUDIO_RX_LEASE_ALL};
        if(layer==0)input.rx_lease.native_hold_us=130000;
        if(layer==1)input.rx_lease.periodic_release_us=130000;
        if(layer==2)input.rx_lease.public_hold_us=130000;
        run();lease_row=&state.records[0].rows[state.records[0].count-1u];
        assert(lease_row->model_result==AUDIO_OK && lease_row->rx_lease_result==AUDIO_OK &&
            lease_row->decision==AUDIO_ADMIT_RESOURCE && !state.records[0].selected && !state.records[0].execution_authorized);
        if(layer==0)assert(!lease_row->rx_lease.native.fits && lease_row->rx_lease.periodic.fits && lease_row->rx_lease.public_rx.fits);
        if(layer==1)assert(lease_row->rx_lease.native.fits && !lease_row->rx_lease.periodic.fits);
        if(layer==2)assert(lease_row->rx_lease.native.fits && lease_row->rx_lease.periodic.fits && !lease_row->rx_lease.public_rx.fits);
    }
#ifdef WS63_AUDIO_PCM_PSK4M
    /* Legacy delivery-origin model. Two 1440B SDUs per group fit the
     * conditional geometry. The current native BN1 gate still rejects it. */
    stereo_request(1);
    run();ws63_radio_review_row *r=&state.records[0].rows[1];
    assert(state.records[0].rows[0].calls==0 && r->feasible==1 && r->events==2 &&
        r->new_pdus[0]==2 && r->new_pdus[1]==2 && r->decision==AUDIO_ADMIT_NATIVE);
    assert(r->quote.sdu_bytes[0]==1440 && r->quote.period_us[0]==5000 && r->quote.reservation_us==9750);
    assert(r->quote.sdu_bytes[1]==1440 && r->quote.period_us[1]==5000 && input.limits.mic_bytes==4 &&
        r->frame_us[0]==1404 && r->frame_us[1]==1404 && r->first_ticks==14 && r->second_ticks==13 && r->event_ticks==27);
    assert(state.budget.geometry.occupied_us==6750 && state.budget.geometry.reserved_us==9250 &&
        state.budget.parent.before_slack_us==0 && state.budget.parent.after_slack_us==250);
    stereo_service_boundary();
    /* Both exchanges already carry new data. A third complete exchange
     * cannot fit even before charging the parent and guards. */
    audio_iob_slot_request retry=state.workspace.slots;audio_iob_slot_budget extra;
    ++retry.events;assert(audio_iob_slots_measure(&retry,&extra)==AUDIO_E_DATA);
    assert(r->lease_result==AUDIO_E_BUSY && r->rx_lease_result==AUDIO_E_BUSY);
    assert(!state.records[0].selected && !state.records[0].execution_authorized);
    /* Same final business, fresh epoch, explicit ideal declared lease bounds.
     * Geometry/service fit but this conservative reservation peaks at4, not the
     * snapshot's two new-PDU slots. This still grants no execution authority. */
    input.tx_lease.submit=(audio_submit_credit){17,2,0};
    input.snapshot.configuration_epoch++;input.tx_lease.known=AUDIO_TX_LEASE_ALL;run();
    r=&state.records[1].rows[1];
    assert(r->model_result==AUDIO_OK && r->lease_result==AUDIO_OK && r->lease.native.peak_units==4 &&
        !r->lease.native.fits && r->lease.public_tx.peak_units==4 && r->lease.public_tx.fits &&
        r->lease.submit_result==AUDIO_E_RESOURCE &&
        r->decision==AUDIO_ADMIT_NATIVE && !state.records[1].selected && !state.records[1].execution_authorized);
    for(unsigned role=0;role<2;role++) {
        peer_scope(role);
        strict_receiver(role);stereo_receive_budget(role);native_batch_scope(role);native_body_alternatives(role);
        native_ceiling(role);native_input_limit(role);native_slot_ceiling(role);native_batch_resources(role);
        service_input_limit(role);
    }
    setup(1);business.required_bandwidth_mhz=4;
    business.direction[0].sample_rate_hz=16000;business.direction[0].valid_bits=16;
    run();r=&state.records[0].rows[1];
    assert(r->feasible==1 && r->quote.sdu_bytes[0]==320 && r->quote.sdu_bytes[1]==1440 &&
        state.budget.wire.first_sdu==1440 && state.budget.wire.second_sdu==320 && r->decision==AUDIO_ADMIT_PEER);
    /* Logical TX is 320B even when it is the SECOND radio slot. */
    audio_pcm_format projection[2];
    assert(ws63_radio_review_pcm(&state.records[0],1,projection)==AUDIO_OK);
    assert(projection[0].sdu_bytes==320 && projection[1].sdu_bytes==1440 &&
        projection[0].interval_us==10000 && projection[1].channels==1);
    assert(audio_ws63_pcm_format_supported(&projection[0])==AUDIO_OK &&
        audio_ws63_pcm_format_supported(&projection[1])==AUDIO_E_UNSUPPORTED);
    setup(0);input.limits.buffer_bytes=1450;run();assert(!state.records[0].rows[1].feasible);
    setup(0);input.limits.buffer_layout=AUDIO_IOB_BUFFER_SINGLE_SDU;
    for(unsigned d=0;d<2;d++)business.direction[d].channels=2; /*2880B/10ms*/
    run();r=&state.records[0].rows[1];
    assert(!r->feasible && r->error.stage==AUDIO_BUSINESS_BUDGET_STORAGE &&
        r->decision==AUDIO_ADMIT_NATIVE && !state.records[0].execution_authorized);
#endif
    setup(0);business.schema_version=AUDIO_BUSINESS_RECEIVE_VERSION;
    for(unsigned d=0;d<2;d++)business.direction[d].playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;
    run();ws63_radio_review_row *timed=&state.records[0].rows[state.records[0].count-1u];
    assert(timed->model_result==AUDIO_E_BUSY && timed->error.stage==AUDIO_BUSINESS_BUDGET_SERVICE &&
        timed->error.service.reason==AUDIO_SERVICE_TIMING_UNKNOWN && timed->decision==AUDIO_ADMIT_UNKNOWN && !timed->feasible);
    for(unsigned d=0;d<2;d++) {
        input.source[d].timing_specified=AUDIO_SERVICE_RX_ALL;
        input.source[d].delivery_response_us=100;input.source[d].consume_response_us=250;
    }
    input.snapshot.configuration_epoch++;run();timed=&state.records[1].rows[state.records[1].count-1u];
    assert(timed->model_result==AUDIO_OK && timed->feasible && timed->completion_phase_min_us[0]<0 &&
        timed->quote.ready_to_consume_bound_us[0]<73750 && !state.records[1].execution_authorized);
    puts("Host-owned conditional business review: MODEL ONLY; no admission, RF, AUTO or switch acceptance");return 0;
}
