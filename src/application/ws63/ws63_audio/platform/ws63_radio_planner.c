#include "ws63_radio_planner.h"
#include <string.h>

static audio_admit_reason rejected(audio_result r,audio_iob_business_stage stage)
{
    if(r==AUDIO_E_RESOURCE)return AUDIO_ADMIT_RESOURCE;
    if(r==AUDIO_E_BUSY)return AUDIO_ADMIT_UNKNOWN;
    if(stage==AUDIO_BUSINESS_BUDGET_STORAGE)return AUDIO_ADMIT_NATIVE;
    if(stage==AUDIO_BUSINESS_BUDGET_SERVICE)return AUDIO_ADMIT_DEADLINE;
    if(r==AUDIO_E_STALE)return AUDIO_ADMIT_STALE;
    if(r==AUDIO_E_ARGUMENT || r==AUDIO_E_DATA)return AUDIO_ADMIT_MALFORMED;
    return AUDIO_ADMIT_CAPACITY;
}
static audio_result slot_margin(const audio_iob_wire *a,unsigned d,uint8_t mic,
    const audio_iob_periodic_layout *layout,uint16_t *out)
{
    uint32_t pdu=d?a->second_pdu:a->first_pdu;
    if(pdu>2047 || pdu+mic>2047)return AUDIO_E_DATA;
    audio_iob_direction phy={.frame=(uint8_t)(d?a->second_frame:a->first_frame),
        .bandwidth=(uint8_t)(d?a->second_bw:a->first_bw),.pilot=(uint8_t)(d?a->second_pilot:a->first_pilot),
        .crc_type=(uint8_t)(d?a->second_crc_type:a->first_crc_type),
        .feedback=(uint8_t)(d?a->second_feedback:a->first_feedback),
        .pdu_max=(uint16_t)pdu,.storage_bytes=(uint16_t)(pdu+mic)};
    if(layout && layout->version) {
        audio_iob_periodic_extent extent;
        audio_result r=audio_iob_periodic_extent_get((uint16_t)(d?a->second_sdu:a->first_sdu),
            (uint16_t)pdu,layout,&extent);
        if(r!=AUDIO_OK)return r;
        phy.pdu_max=extent.pdu_bytes;phy.storage_bytes=extent.phy_data_bytes;
    }
    uint32_t time=0;audio_result r=audio_ws63_radio_airtime(NULL,&phy,&time);
    if(r!=AUDIO_OK)return r;
    uint64_t minimum=((uint64_t)time+(d?a->inter_us:a->intra_us)+124u)/125u;
    uint32_t actual=d?a->second_max_time:a->first_max_time;
    if(actual<minimum || actual-minimum>UINT16_MAX)return AUDIO_E_DATA;
    *out=(uint16_t)(actual-minimum);return AUDIO_OK;
}
static int peer_phy(const audio_iob_wire *a,const audio_ws63_radio_entry *m)
{
    return a->first_frame==m->frame && a->second_frame==m->frame &&
           a->first_bw==m->bandwidth && a->second_bw==m->bandwidth &&
           a->first_pilot==m->pilot && a->second_pilot==m->pilot &&
           a->first_crc_type==m->crc_type && a->second_crc_type==m->crc_type;
}
/* Necessary for this adapter, never proof of execution. The candidate
 * retains the accepted group and FT. If a direction cannot offer even one
 * period equal to the group, no period pair can use our single-SDU path.
 * Keep this missing evidence even if timing or capacity fails first.
 * audio_radio_review validates the contract after building the catalog. */
static int native_batch_possible(const audio_iob_wire *a,const audio_business_contract *business)
{
    if(a->events!=1 || a->first_flush!=1 || a->second_flush!=1)return 0;
    for(unsigned d=0;d<2;d++) {
        const audio_business_direction *b=&business->direction[d];
        if(!b->enabled || b->period_count>AUDIO_BUSINESS_PERIODS)return 0;
        unsigned i=0;
        while(i<b->period_count && b->period_us[i]!=a->group_interval*125u)++i;
        if(i==b->period_count)return 0;
    }
    return 1;
}
static audio_admit_reason ws63_radio_candidate_query(void *user,const audio_radio_query *q,audio_radio_quote *quote)
{
    ws63_radio_planner *p=user;const ws63_radio_review_input *in=&p->input;
    size_t count,index=0;
    const audio_ws63_radio_entry *catalog=audio_ws63_radio_catalog(&count);
    while(index<count && catalog[index].kind+1u!=q->candidate->id)++index;
    if(index>=count || index>=WS63_RADIO_ROWS)return AUDIO_ADMIT_MALFORMED;
    const audio_ws63_radio_entry *mode=&catalog[index];
    ws63_radio_review_row *row=&p->current->rows[index];++row->calls;
    const audio_iob_wire *a=&in->accepted;p->trial=*a;
    p->trial.first_frame=p->trial.second_frame=mode->frame;
    p->trial.first_bw=p->trial.second_bw=mode->bandwidth;
    p->trial.first_pilot=p->trial.second_pilot=mode->pilot;
    p->trial.first_crc_type=p->trial.second_crc_type=mode->crc_type;
#ifdef WS63_AUDIO_PCM_PSK4M
    /* A legacy storage check may fail before processing slot two. Retain
     * missing peer coverage for either enabled direction of every pair. */
    if(mode->kind==AUDIO_WS63_RADIO_PSK4M_MCS10) {
        for(unsigned d=0;d<2;d++) {
            unsigned logical=d?1u-in->first_direction:in->first_direction;
            if(!q->business->normalized.direction[logical].enabled)continue;
            const audio_business_period *b=&q->business->direction[logical].period[q->period_index[logical]];
            if(b->sdu_bytes!=(d?a->second_sdu:a->first_sdu) ||
               b->period_us!=(d?a->second_period_us:a->first_period_us)) {
                p->current->decisions[index].reasons|=1u<<AUDIO_ADMIT_PEER;
                break;
            }
        }
    }
#endif
    /* Legacy preserves its accepted quota/headroom policy. Explicit framing
     * keeps the accepted complete-PDU ceiling, including fragmented profiles;
     * the core derives THIS business demand's DATA/body/PHY shape. Do not
     * borrow old_pdu-old_sdu as a guessed header or scale old slot counts. */
    for(unsigned d=0;d<2;d++) {
        unsigned logical=d?1u-in->first_direction:in->first_direction;
        const audio_business_period *b=&q->business->direction[logical].period[q->period_index[logical]];
        uint32_t old_sdu=d?a->second_sdu:a->first_sdu,old_pdu=d?a->second_pdu:a->first_pdu;
        if(!in->frame_layout[d].version && old_pdu<old_sdu) {
            row->model_result=AUDIO_E_UNSUPPORTED;row->error.stage=AUDIO_BUSINESS_BUDGET_STORAGE;
            row->error.direction=(uint8_t)d;row->decision=AUDIO_ADMIT_NATIVE;
            return AUDIO_ADMIT_NATIVE;
        }
        uint64_t size=in->frame_layout[d].version?old_pdu:(uint64_t)b->sdu_bytes+old_pdu-old_sdu;
        if(size>in->limits.max_pdu)size=in->limits.max_pdu;
        /* Only one normalized period per direction can equal the group.
         * A fragmented SDU at that period rules out every pair for the
         * single-packet BODY adapter, even if a budget fails before service.
         * Keep evaluating to retain the independent capacity/lease reason. */
        if(in->tx_body_input && b->period_us==a->group_interval*125u &&
           b->sdu_bytes>p->fragment_data_limit[d])
            p->native_body_blocked=1;
        if(d)p->trial.second_pdu=(uint32_t)size;else p->trial.first_pdu=(uint32_t)size;
    }
    /* A post-reservation review must not drop accepted opportunities.
     * The business core increases NSE for new demand and derives BN
     * independently. Extra events are not a retry guarantee. */
    p->trial.first_new_packets=p->trial.second_new_packets=15;
    audio_iob_business_request request={.query=q,.profile=&p->trial,.limits=in->limits,.parent=in->parent,
        .first_direction=in->first_direction,.max_events=15};
    for(unsigned d=0;d<2;d++)request.layout[d]=in->frame_layout[d].version?&in->frame_layout[d]:NULL;
    memcpy(request.source,in->source,sizeof(request.source));
    memcpy(request.available_new_pdus,in->available_pdus,sizeof(request.available_new_pdus));
    memcpy(request.available_sdu_slots,in->available_sdus,sizeof(request.available_sdu_slots));
    audio_iob_business_error error={0};
    audio_result r=slot_margin(a,0,in->limits.mic_bytes,request.layout[0],&request.extra_ticks[0]);
    if(r==AUDIO_OK)r=slot_margin(a,1,in->limits.mic_bytes,request.layout[1],&request.extra_ticks[1]);
    if(r==AUDIO_OK)r=audio_iob_business_measure(&request,&p->workspace,&p->budget,&error);
    else error.stage=AUDIO_BUSINESS_BUDGET_AIRTIME;
    memset(p->frame_extent,0,sizeof(p->frame_extent));
    for(unsigned d=0;r==AUDIO_OK && d<2;d++)if(request.layout[d]) {
        r=audio_iob_periodic_extent_get((uint16_t)(d?p->budget.wire.second_sdu:p->budget.wire.first_sdu),
            (uint16_t)(d?p->budget.wire.second_pdu:p->budget.wire.first_pdu),request.layout[d],&p->frame_extent[d]);
        if(r!=AUDIO_OK){error.stage=AUDIO_BUSINESS_BUDGET_STORAGE;error.direction=(uint8_t)d;}
    }
#ifdef WS63_AUDIO_PCM_PSK4M
    /* SERVICE reached both checked fragment layouts. A missing timing
     * bound or missed deadline still leaves the local BODY size known.
     * Use only this normalized TX request and its clamped DATA ceiling.
     * Failed budget outputs and unmeasured leases remain unavailable. */
    if(error.stage==AUDIO_BUSINESS_BUDGET_SERVICE && (r==AUDIO_E_BUSY || r==AUDIO_E_TIMEOUT) &&
       mode->kind==AUDIO_WS63_RADIO_PSK4M_MCS10 && in->tx_body_input) {
        uint32_t bytes=q->business->direction[0].period[q->period_index[0]].sdu_bytes;
        uint16_t limit=p->fragment_data_limit[in->first_direction];
        if((bytes<limit?bytes:limit)+AUDIO_IOB_PERIODIC_BODY_HEAD>in->tx_maximum_sdu)
            p->current->decisions[index].reasons|=1u<<AUDIO_ADMIT_RESOURCE;
    }
#endif
    audio_admit_reason decision=rejected(r,error.stage);
    audio_result lease_result=AUDIO_E_STATE;
    audio_iob_tx_lease_budget lease={.submit_result=AUDIO_E_STATE};
    audio_result rx_lease_result=AUDIO_E_STATE;
    audio_iob_rx_lease_budget *rx_lease=&p->rx_lease_work;
    memset(rx_lease,0,sizeof(*rx_lease));
    if(r==AUDIO_OK) {
        const audio_iob_business_budget *b=&p->budget;
        lease_result=audio_iob_tx_lease_measure(&p->workspace.service,&b->service,
            in->first_direction,&in->tx_lease,&p->lease_workspace,&lease);
        if(lease_result!=AUDIO_OK)lease.submit_result=lease_result;
        rx_lease_result=audio_iob_rx_lease_measure(&p->workspace.service,&b->service,
            1u-in->first_direction,&in->rx_lease,&p->lease_workspace,rx_lease);
        *quote=(audio_radio_quote){.planner_version=1,.evidence_id=AUDIO_WS63_RADIO_CATALOG_VERSION,
            .business_revision=b->business_revision,.candidate_id=b->candidate_id,.candidate_version=b->candidate_version,
            .snapshot=b->snapshot,.reservation_us=(uint32_t)b->parent.reservation_ticks*125u+
                in->limits.parent_reserved_us+in->limits.guard_us,.horizon_us=b->wire.group_interval*125u,
            .proofs=0}; /* conditional arithmetic does not certify execution */
        decision=AUDIO_ADMIT_UNKNOWN; /* declared bounds/peak leases are NOT verified */
        for(unsigned d=0;d<2;d++) {
            unsigned logical=d?1u-in->first_direction:in->first_direction;
            const audio_iob_service_direction *s=&b->service.direction[d];
            if(s->max_ready_to_consume_us>UINT32_MAX)return AUDIO_ADMIT_DEADLINE;
            quote->period_us[logical]=d?b->wire.second_period_us:b->wire.first_period_us;
            quote->sdu_bytes[logical]=d?b->wire.second_sdu:b->wire.first_sdu;
            quote->ready_to_consume_bound_us[logical]=(uint32_t)s->max_ready_to_consume_us;
            if(s->sdus!=1 || s->fragments!=1 || b->wire.events!=1 ||
               (d?b->wire.second_flush:b->wire.first_flush)!=1)decision=AUDIO_ADMIT_NATIVE;
        }
        /* The quote measures actual DATA. audio_iob_plan_build must still
         * fit the negotiated maximum plus MIC. Collect additional reasons
         * per PHY across period pairs in this review's zeroed record. */
        if(in->tx_body_input && decision==AUDIO_ADMIT_UNKNOWN) {
            for(unsigned d=0;d<2;d++) {
                const audio_iob_periodic_extent *e=&p->frame_extent[d];
                uint16_t spare;
                if(e->pdu_bytes<e->pdu_limit &&
                   slot_margin(&b->wire,d,in->limits.mic_bytes,NULL,&spare)!=AUDIO_OK) {
                    p->current->decisions[index].reasons|=1u<<AUDIO_ADMIT_NATIVE;
                    break;
                }
            }
        }
        /* Match ws63_service_sdu prepare_part: native input holds DATA and
         * the software BODY head, excluding outer fields and MIC. Direction 0
         * in the quote is local TX; extents follow G/T radio order. */
        uint32_t input_bytes=in->tx_body_input?p->frame_extent[in->first_direction].body_bytes:quote->sdu_bytes[0];
        if(decision==AUDIO_ADMIT_UNKNOWN && input_bytes>in->tx_maximum_sdu)decision=AUDIO_ADMIT_RESOURCE;
        /* A capacity shortage must not disguise an already-known unsupported
         * native execution mode as a temporary resource problem. Keep both
         * findings in their separate records, with native rejection primary. */
        if(decision==AUDIO_ADMIT_UNKNOWN) {
            if(lease_result==AUDIO_OK && (!lease.native.fits || !lease.public_tx.fits ||
               lease.submit_result==AUDIO_E_RESOURCE))decision=AUDIO_ADMIT_RESOURCE;
            else if(lease_result!=AUDIO_OK && lease_result!=AUDIO_E_BUSY)decision=AUDIO_ADMIT_MALFORMED;
            else if(rx_lease_result==AUDIO_OK && (!rx_lease->native.fits ||
                !rx_lease->periodic.fits || !rx_lease->public_rx.fits))decision=AUDIO_ADMIT_RESOURCE;
            else if(rx_lease_result!=AUDIO_OK && rx_lease_result!=AUDIO_E_BUSY)decision=AUDIO_ADMIT_MALFORMED;
        }
#ifdef WS63_AUDIO_PCM_PSK4M
        /* Multi-SDU 4 MHz BODY reviews still have an exact local input
         * requirement and may have complete lease measurements. Preserve
         * known shortages in the per-PHY mask without replacing NATIVE or
         * interpreting missing lease evidence as an exhausted pool. */
        if(decision==AUDIO_ADMIT_NATIVE && mode->kind==AUDIO_WS63_RADIO_PSK4M_MCS10 &&
           in->tx_body_input && (input_bytes>in->tx_maximum_sdu ||
            (lease_result==AUDIO_OK && (!lease.native.fits || !lease.public_tx.fits ||
                lease.submit_result==AUDIO_E_RESOURCE)) ||
            (rx_lease_result==AUDIO_OK && (!rx_lease->native.fits ||
                !rx_lease->periodic.fits || !rx_lease->public_rx.fits))))
            p->current->decisions[index].reasons|=1u<<AUDIO_ADMIT_RESOURCE;
#endif
        /* Existing accepted PHY/configuration is the ONLY known peer scope. */
        if(decision==AUDIO_ADMIT_UNKNOWN && (!peer_phy(a,mode) ||
           b->wire.first_sdu!=a->first_sdu || b->wire.second_sdu!=a->second_sdu ||
           b->wire.first_period_us!=a->first_period_us || b->wire.second_period_us!=a->second_period_us))
            decision=AUDIO_ADMIT_PEER;
        ++row->feasible;
    }
    if(row->calls==1 || (r==AUDIO_OK && row->feasible==1)) {
        row->model_result=r;row->error=error;row->decision=decision;
        row->lease_result=lease_result;row->lease=lease;
        row->rx_lease_result=rx_lease_result;row->rx_lease=*rx_lease;
        if(r==AUDIO_OK) {
            /* The poll decision precedes callback availability. A bound
             * below the deadline is sufficient. Equality does not establish
             * either success or a miss. Use local RX in both radio roles. */
            const audio_iob_service_policy *rx=&p->workspace.service.direction[1u-in->first_direction];
            if(rx->complete_before_delivery && rx->playout_origin==AUDIO_PLAYOUT_FROM_COMPLETION)
                row->poll_result=rx->delivery_response_us<AUDIO_WS63_PERIODIC_DISPATCH_WINDOW_US?
                    AUDIO_OK:AUDIO_E_BUSY;
            memcpy(row->frame_extent,p->frame_extent,sizeof(row->frame_extent));
            row->quote=*quote;row->frame_us[0]=p->budget.frame_us[0];row->frame_us[1]=p->budget.frame_us[1];
            row->first_ticks=(uint16_t)p->budget.wire.first_max_time;row->second_ticks=(uint16_t)p->budget.wire.second_max_time;
            row->event_ticks=(uint16_t)p->budget.wire.event_interval;row->events=(uint8_t)p->budget.wire.events;
            row->new_pdus[0]=(uint8_t)p->budget.wire.first_new_packets;row->new_pdus[1]=(uint8_t)p->budget.wire.second_new_packets;
            for(unsigned d=0;d<2;d++) {
                row->completion_phase_min_us[d]=p->budget.service.direction[d].completion_phase_min_us;
                row->completion_phase_max_us[d]=p->budget.service.direction[d].completion_phase_max_us;
            }
        }
    }
    return decision;
}
static audio_result frame_contract(const ws63_radio_review_input *in,uint16_t data_limit[2])
{
    const audio_iob_periodic_layout *layout=in->frame_layout;
    const audio_iob_periodic_layout opaque={0};
    if(in->tx_body_input>1 || (in->tx_body_input && !layout[0].version))return AUDIO_E_ARGUMENT;
    if(memcmp(&layout[0],&layout[1],sizeof(*layout)))return AUDIO_E_UNSUPPORTED;
    if(!layout[0].version)return memcmp(layout,&opaque,sizeof(opaque))?AUDIO_E_ARGUMENT:AUDIO_OK;
    if(layout[0].version!=1 || in->accepted.first_adaptation || in->accepted.second_adaptation ||
       in->limits.buffer_layout!=AUDIO_IOB_BUFFER_COMPLETE_PDU)return AUDIO_E_UNSUPPORTED;
    if(layout[0].mic_bytes!=in->limits.mic_bytes)return AUDIO_E_SECURITY;
    for(unsigned d=0;d<2;d++) {
        audio_iob_periodic_extent extent;
        uint16_t pdu=(uint16_t)(d?in->accepted.second_pdu:in->accepted.first_pdu);
        audio_result r=audio_iob_periodic_extent_get((uint16_t)(d?in->accepted.second_sdu:in->accepted.first_sdu),
            pdu,&layout[d],&extent);
        if(r!=AUDIO_OK)return r;
        /* Reuse the checked layout. The live clamp only removes DATA
         * capacity, never outer or adaptation fields. MIC is outside PDU. */
        uint32_t limit=pdu<in->limits.max_pdu?pdu:in->limits.max_pdu;
        uint32_t overhead=pdu-extent.data.max_fragment_data_bytes;
        data_limit[d]=limit>overhead?(uint16_t)(limit-overhead):0;
    }
    return AUDIO_OK;
}
#ifdef WS63_AUDIO_PCM_SOURCE_SLACK
/* Same declared +/- projection as source_window() and preceding dispatch
 * exclusion as ws63_service_timing.c. The serialized job including handoff
 * must fit after previous_latest + response and before next_earliest.
 * Logical RX is direction 1 in either radio role. Check only the necessary
 * width, never infer phase, cutoff, runtime response or chip capability. */
static int no_host_window(const audio_business_contract *business)
{
    const audio_business_direction *rx=&business->direction[1];
    if(!rx->enabled || !business->direction[0].enabled)return 0;
    const uint32_t needed=AUDIO_WS63_PERIODIC_SOURCE_WORK_US+AUDIO_WS63_PERIODIC_HANDOFF_US+
        AUDIO_WS63_PERIODIC_RESPONSE_US+2u*AUDIO_WS63_PERIODIC_CLOCK_US;
    for(unsigned i=0;i<rx->period_count;i++)if(rx->period_us[i]>=needed)return 0;
    return 1;
}
#endif
audio_result ws63_radio_planner_review(ws63_radio_planner *p,const ws63_radio_review_input *in,
    const audio_business_contract *business)
{
    if(!p || !in || !business || in->first_direction>1 || !in->snapshot.peer_epoch ||
       !in->snapshot.configuration_epoch || in->limits.user || in->limits.airtime!=audio_ws63_radio_airtime)
        return AUDIO_E_ARGUMENT;
    if(p->busy)return AUDIO_E_CONTEXT;
    uint8_t encoded[AUDIO_IOB_WIRE_MAX];size_t length=0;
    audio_result checked=audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&in->accepted,encoded,sizeof(encoded),&length);
    if(checked!=AUDIO_OK)return checked; /* validate before narrowing direction fields */
    uint16_t data_limit[2]={0};
    checked=frame_contract(in,data_limit);if(checked!=AUDIO_OK)return checked;
    if((p->generation && p->generation!=in->snapshot.peer_epoch) || in->snapshot.configuration_epoch<=p->last_epoch)
        return AUDIO_E_STALE;
    size_t count=0;
    const audio_ws63_radio_entry *catalog=audio_ws63_radio_catalog(&count);
    if(!count || count>WS63_RADIO_ROWS || p->reviews==UINT32_MAX)return AUDIO_E_RESOURCE;
    p->busy=1;p->input=*in;p->generation=in->snapshot.peer_epoch;p->last_epoch=in->snapshot.configuration_epoch;++p->reviews;
    p->current=p->used<WS63_RADIO_REVIEWS?&p->records[p->used++]:&p->discard;
    if(p->current==&p->discard)++p->omitted;
    ws63_radio_review_record *record=p->current;memset(record,0,sizeof(*record));
    for(unsigned i=0;i<WS63_RADIO_ROWS;i++) {
        record->rows[i].model_result=AUDIO_E_BUSY;record->rows[i].decision=AUDIO_ADMIT_UNKNOWN;
        record->rows[i].lease_result=AUDIO_E_STATE;
        record->rows[i].lease.submit_result=AUDIO_E_STATE;
        record->rows[i].rx_lease_result=AUDIO_E_STATE;
        record->rows[i].poll_result=AUDIO_E_STATE;
    }
    record->business=*business;record->input=*in;record->snapshot=in->snapshot;record->reference_sequence=in->reference_sequence;
    record->group_ticks=in->accepted.group_interval;record->phase_us=in->parent.phase_us;
    record->anchor_us=in->accepted.anchor_delay_us;record->reference_us=in->accepted.reference_delay_us;
    audio_radio_candidate candidates[WS63_RADIO_ROWS];
    unsigned common=AUDIO_RADIO_STANDARD;
    if(native_batch_possible(&in->accepted,business))common|=AUDIO_RADIO_NATIVE;
    /* Explicit layouts retain min(negotiated PDU, max_pdu) in each query.
     * COMPLETE_PDU storage checks that ceiling plus MIC, even if the actual
     * packet is shorter and the physical EM block is larger. Keep the
     * airtime/timing evaluation and independent primary rejection intact. */
    if(in->frame_layout[0].version && in->limits.max_pdu>AUDIO_WS63_NATIVE_BUFFER_BEFORE_MIC &&
       (in->accepted.first_pdu>AUDIO_WS63_NATIVE_BUFFER_BEFORE_MIC ||
        in->accepted.second_pdu>AUDIO_WS63_NATIVE_BUFFER_BEFORE_MIC))
        common&=~(unsigned)AUDIO_RADIO_NATIVE;
    for(size_t i=0;i<count;i++) {
        const audio_ws63_radio_entry *m=&catalog[i];
        unsigned evidence=common;
        if(peer_phy(&in->accepted,m))evidence|=AUDIO_RADIO_PEER;
        candidates[i]=(audio_radio_candidate){m->kind+1u,AUDIO_WS63_RADIO_CATALOG_VERSION,
            (uint8_t)(1u<<m->bandwidth),(uint8_t)evidence};
    }
    audio_radio_policy policy={.version=1,.allowed_bandwidths=7,.include_unverified=1};
    record->count=(uint8_t)count;p->native_body_blocked=0;
    memcpy(p->fragment_data_limit,data_limit,sizeof(data_limit));
    record->result=audio_radio_review(business,candidates,count,&policy,&in->snapshot,in->snapshot.captured_us,
        ws63_radio_candidate_query,p,&p->selection);
    if(record->result==AUDIO_OK) {
#ifdef WS63_AUDIO_PCM_SOURCE_SLACK
        /* Only after normalization succeeds. Keep independent earlier
         * rejections and do not charge another period's failure to this PHY. */
        int blocked=in->tx_body_input && no_host_window(business);
#endif
        for(unsigned i=0;i<count;i++) {
#ifdef WS63_AUDIO_PCM_SOURCE_SLACK
            if(blocked && candidates[i].bandwidth_mhz==4 && p->selection.candidate[i].evaluated)
                p->selection.candidate[i].reasons|=1u<<AUDIO_ADMIT_DEADLINE;
#endif
            if(p->native_body_blocked)p->selection.candidate[i].reasons|=1u<<AUDIO_ADMIT_NATIVE;
            p->selection.candidate[i].reasons|=record->decisions[i].reasons;
            record->decisions[i]=p->selection.candidate[i];
        }
        record->selected=p->selection.selected;record->execution_authorized=p->selection.execution_authorized;
    }
    /* No pointer to caller-owned input/business survives this call. */
    return record->result;
}
audio_result ws63_radio_planner_finish(ws63_radio_planner *p,uint32_t generation,uint32_t epoch,uint64_t end,int fresh)
{
    if(!p || !p->busy || !p->current)return AUDIO_E_STATE;
    if(generation!=p->generation || epoch!=p->last_epoch)return AUDIO_E_STALE;
    ws63_radio_review_record *r=p->current;r->finished_us=end;
    r->fresh=(uint8_t)(fresh && end>=r->snapshot.captured_us && end<=r->snapshot.valid_until_us);
    if(end>=r->snapshot.captured_us && end-r->snapshot.captured_us>p->maximum_us)
        p->maximum_us=end-r->snapshot.captured_us;
    if(!r->fresh){r->selected=r->execution_authorized=0;r->result=AUDIO_E_STALE;}
    p->current=NULL;p->busy=0;return r->result;
}
