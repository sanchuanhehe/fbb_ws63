#!/usr/bin/env python3
"""Offline Host-owned business budget review; no admission or device access."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from audit_airtime import expected as psk_airtime
from secure_pcm_evidence import _row
from wake_budget_evidence import _body, _sites, logical_tail_sites


def linked_business_review(assembly,build=None,version=2,buffer_version=0,frame_version=0):
    if type(version) is not int or version not in (2,3,4,5):raise ValueError('explicit link review version')
    if type(buffer_version) is not int or buffer_version not in (0,1):raise ValueError('explicit buffer review version')
    if type(frame_version) is not int or frame_version not in (0,1):raise ValueError('explicit frame review version')
    if version==5 and (buffer_version!=1 or frame_version!=1):
        raise ValueError('strict BODY link requires buffer and frame owners')
    names = ('work_open', 'review_business', 'ws63_native_tx_capacity_get',
             'ws63_radio_planner_review', 'audio_radio_review', 'evaluate',
             'ws63_radio_candidate_query', 'audio_iob_business_measure',
             'ws63_radio_planner_finish', 'radio_review_report', 'radio_review_wire',
             'audio_iob_tx_lease_measure', 'audio_iob_resource_measure', 'radio_lease_report')
    if version>=3:names+=('audio_iob_rx_lease_measure','radio_rx_lease_report','radio_rx_pool_report')
    if buffer_version:names+=('audio_iob_buffer_measure','radio_buffer_report','audio_iob_plan_build')
    if frame_version:names+=('radio_frame_report','audio_iob_periodic_extent_get')
    selected=None
    if build is not None:
        from kernel_context_evidence import image_layout,selected_functions
        selected=selected_functions(image_layout(build),assembly,names)
        bodies={n:v['instructions'] for n,v in selected.items()}
    else:bodies = {name: _body(assembly, name) for name in names} # synthetic fixture only
    capacity,capacity_thunks=logical_tail_sites(bodies['review_business'],'ws63_native_tx_capacity_get')
    pools,pool_thunks=logical_tail_sites(bodies['audio_iob_tx_lease_measure'],'audio_iob_resource_measure')
    edge = lambda a, b: bool(_sites(bodies[a], b))
    checks = dict(normal_open_calls_review=edge('work_open', 'review_business'),
        two_live_capacity_reads=len(capacity) == 2,
        owning_host_review=edge('review_business', 'ws63_radio_planner_review'),
        live_parent_recheck=edge('review_business', 'ws63_native_llcp_parent_validate'),
        matching_review_finish=edge('review_business', 'ws63_radio_planner_finish'),
        explicit_diagnostic_selector=edge('ws63_radio_planner_review', 'audio_radio_review'),
        selector_calls_evaluator=edge('audio_radio_review', 'evaluate'),
        actual_business_budget=edge('ws63_radio_candidate_query', 'audio_iob_business_measure'),
        frozen_wire_report=edge('radio_review_report', 'radio_review_wire'),
        actual_cross_group_query=edge('ws63_radio_candidate_query', 'audio_iob_tx_lease_measure'),
        separate_native_public_pools=len(pools) == 2,
        frozen_lease_report=edge('radio_review_report', 'radio_lease_report'))
    rx_pool_thunks=[]
    if version>=3:
        rx_pools,rx_pool_thunks=logical_tail_sites(bodies['audio_iob_rx_lease_measure'],'audio_iob_resource_measure')
        reports,_=logical_tail_sites(bodies['radio_rx_lease_report'],'radio_rx_pool_report')
        checks.update(actual_rx_cross_group_query=edge('ws63_radio_candidate_query','audio_iob_rx_lease_measure'),
            three_distinct_rx_pool_calculations=len(rx_pools)==3,
            frozen_rx_lease_report=edge('radio_review_report','radio_rx_lease_report'),
            three_rx_pool_reports=len(reports)==3)
    # This is a selected-symbol witness. Indirect query dispatch, whole-program
    # CFG, ROM, scheduling time and complete absence of side effects are NOT proven.
    forbidden = re.compile(r'<[^>]*(?:malloc|calloc|btos_new|fsm_event|printk|channel_open|iob_start|tx_submit)[^>]*>')
    pure = ('ws63_radio_planner_review', 'ws63_radio_candidate_query',
            'audio_radio_review', 'evaluate', 'audio_iob_business_measure',
            'ws63_radio_planner_finish', 'ws63_native_tx_capacity_get',
            'audio_iob_tx_lease_measure', 'audio_iob_resource_measure')
    if version>=3:pure+=('audio_iob_rx_lease_measure',)
    checks['selected_budget_bodies_no_install_alloc_print_enqueue'] = all(
        not forbidden.search(arg) for name in pure for _, _, arg in bodies[name])
    if buffer_version:
        checks.update(plan_buffer_contract=edge('audio_iob_plan_build','audio_iob_buffer_measure'),
            business_buffer_contract=edge('audio_iob_business_measure','audio_iob_buffer_measure'),
            frozen_buffer_report=edge('radio_review_report','radio_buffer_report'),
            measured_buffer_report=edge('radio_buffer_report','audio_iob_buffer_measure'),
            buffer_measure_no_install_alloc_print_enqueue=not any(forbidden.search(arg) for _,_,arg in bodies['audio_iob_buffer_measure']))
    if frame_version:
        checks.update(frozen_frame_report=edge('radio_review_report','radio_frame_report'),
            candidate_frame_extent=edge('ws63_radio_candidate_query','audio_iob_periodic_extent_get'),
            business_frame_extent=edge('audio_iob_business_measure','audio_iob_periodic_extent_get'),
            frame_measure_no_install_alloc_print_enqueue=not any(forbidden.search(arg) for _,_,arg in bodies['audio_iob_periodic_extent_get']))
    if not all(checks.values()):
        raise ValueError('business review link witness failed: ' + repr(checks))
    return dict(scope='selected ELF call edges and bounded local tail thunks; indirect planner dispatch is covered by C models, not proven here',
                checks=checks,selected=selected,thunks=dict(capacity=capacity_thunks,pools=pool_thunks,rx_pools=rx_pool_thunks),
                full_acceptance=False, execution_authorized=False)


def ctrl_rows(data, tag, fields):
    marker = b'[AUDIOCTRL] ' + tag.encode() + b' '
    lines = [v for v in data.splitlines() if v.startswith(marker)]
    if len(lines) != data.count(marker):
        raise ValueError('malformed marker ' + tag)
    result = [_row(v + b'\n', tag, fields, 'CTRL') for v in lines]
    if any(v is None for v in result):
        raise ValueError('malformed fields ' + tag)
    if tag == 'RADIO_REVIEW_WIRE':
        for line, record in zip(lines, result):
            match=re.search(rb'(?:^| )wire=([0-9a-f]{112})(?: |$)',line)
            if not match:raise ValueError('complete canonical hex review wire required')
            record['wire']=match[1].decode()  # leading zeroes even if hex is all decimal digits
    return result


def decode_wire(hexadecimal):
    raw = bytes.fromhex(hexadecimal)
    if len(raw) != 56:
        raise ValueError('complete56B ESTABLISH required')
    value = int.from_bytes(raw, 'little'); offset = 0; result = {}
    # Independent LSB field reader. Widths are the version-pinned standard wire
    # schema, not native C struct offsets or the requested build's slot table.
    fields = [('set_id',8),('group_id',8),('instant',32),('group_interval',16),
        ('event_interval',16),('intra_us',16),('inter_us',16),('events',8),
        ('anchor_delay_us',24),('reference_delay_us',24),('slot',3),('_r0',2),
        ('receiver_order',1),('first_adaptation',1),('second_adaptation',1),
        ('first_id',24),('second_id',24),('first_frame',4),('second_frame',4),
        ('first_bw',2),('second_bw',2),('first_pilot',2),('second_pilot',2),
        ('first_sdu',12),('second_sdu',12),('first_period_us',20),('second_period_us',20),
        ('first_pdu',11),('second_pdu',11),('first_max_time',9),('second_max_time',9),
        ('first_new_packets',4),('second_new_packets',4),('first_crc',32),('second_crc',32),
        ('first_flush',8),('second_flush',8),('first_crc_type',1),('second_crc_type',1),
        ('first_feedback',6),('second_feedback',3),('_r1',5)]
    for name, width in fields:
        result[name] = value >> offset & ((1 << width) - 1); offset += width
    if offset != 448 or result['_r0'] or result['_r1'] or result['slot'] != 4:
        raise ValueError('invalid/reserved ESTABLISH fields')
    return result


# Stable IDs are intentionally independent of the C table and dense row indices.
# Values are frame, bandwidth code, pilot and CRC type for both directions.
REVIEW_PHY={1:(0,0,3,0),2:(1,2,2,0),3:(0,1,3,0)}

def accepted_kind(wire,prefix):
    phy=tuple(wire[prefix+k] for k in ('frame','bw','pilot','crc_type'))
    return next((k for k,v in REVIEW_PHY.items() if v==phy),None)

def frame_us(kind, storage):
    if type(kind) is not int or kind not in REVIEW_PHY or type(storage) is not int or not 0 < storage <= 2047:
        raise ValueError('PHY storage capacity')
    if kind==2:return psk_airtime((storage,0,10,2,2))[-1]
    # FT1 ramp is fixed. Only the on-air bits scale with GFSK symbol rate.
    return 10+(32+40+storage*8+24)//(2 if kind==3 else 1)


def periodic_extent(sdu,pdu,layout):
    """Independent v1 length arithmetic; NOT a WS63 framing-owner/RF proof."""
    if (set(layout)!={'version','linked','type_index','mic'} or any(type(v) is not int for v in layout.values()) or
        layout['version']!=1 or layout['linked'] not in (0,1) or layout['type_index'] not in (0,1) or
        layout['mic'] not in (0,4) or type(sdu) is not int or type(pdu) is not int or
        not 0<sdu<=4095 or not 0<pdu<=2047):raise ValueError('explicit periodic layout')
    outer=2*layout['linked']+2*layout['type_index'];data=pdu-outer-3
    if data<=0:raise ValueError('PDU cannot hold periodic DATA')
    fragments=(sdu+data-1)//data
    if not 0<fragments<=15:raise ValueError('bounded periodic fragments')
    body=min(sdu,data)+3
    return dict(sdu=sdu,pdu_limit=pdu,data=data,body=body,pdu=body+outer,
        body_mic=body+layout['mic'],phy=body+outer+layout['mic'],outer=outer,fragments=fragments)


def single_body_possible(wire, resource, business, layouts):
    """Necessary single-event geometry only, independent of capacity and leases."""
    group=wire['group_interval']*125
    if wire['events']!=1 or wire['first_flush']!=1 or wire['second_flush']!=1:
        return False
    for d,prefix in enumerate(('first_','second_')):
        b=business[d ^ resource['first_direction']]
        if not b['enabled'] or not 1<=b['periods']<=4 or group not in [b[f'p{i}'] for i in range(b['periods'])]:
            return False
        samples,part=divmod(b['rate']*group,1000000)
        if not samples or part or b['bits'] not in (16,24) or b['channels']<=0:
            raise ValueError('invalid normalized PCM alternative')
        size=samples*(b['bits']//8)*b['channels']
        limit=min(wire[prefix+'pdu'],resource['max_pdu'])
        try:
            extent=periodic_extent(size,limit,layouts[d])
        except ValueError:
            # The accepted layout was already checked. The new demand or
            # clamped limit cannot fit even the bounded periodic geometry.
            return False
        if extent['fragments']!=1:return False
    return True


def calculate(wire, resource, business, candidate,buffer_layout=0,frame_layouts=None,*,rejection=None,strict=False,checked_input=None):
    """Conditional arithmetic only; cannot attest bounds, leases or peer support.

    v1 runtime observation supports the owner's one requested period/direction.
    No table of old13/23/46 slot constants is used in candidate calculations.
    """
    if checked_input is not None:checked_input.clear()
    try:
        if type(buffer_layout) is not int or buffer_layout not in (0,1):raise ValueError('buffer layout')
        if frame_layouts is not None and (len(frame_layouts)!=2 or frame_layouts[0]!=frame_layouts[1] or
            buffer_layout!=0 or frame_layouts[0]['mic']!=resource['mic']):raise ValueError('one complete-PDU contract')
        first = resource['first_direction']; group = resource['group']*125
        if type(candidate) is not int or candidate not in REVIEW_PHY or first not in (0,1) or group <= 0:
            raise ValueError('candidate/direction/group')
        margins=[]; periods=[]; sizes=[]; fragments=[]; counts=[]; airtime=[]; extents=[]
        for d, prefix in enumerate(('first_', 'second_')):
            b = business[d ^ first]
            if b['periods'] != 1 or not b['enabled'] or b['bits'] not in (16,24):
                raise ValueError('v1 observer needs one signedLE PCM period/direction')
            period=b['p0']; numerator=b['rate']*b['bits']*b['channels']*period
            if period <= 0 or numerator % 8000000 or group % period:
                raise ValueError('nonintegral demand/period')
            size=numerator//8000000; old_pdu=wire[prefix+'pdu']; old_sdu=wire[prefix+'sdu']
            kind=accepted_kind(wire,prefix)
            if not kind or (frame_layouts is None and old_pdu < old_sdu) or wire[prefix+'adaptation']:
                raise ValueError('unsupported accepted catalog entry')
            accepted_phy=periodic_extent(old_sdu,old_pdu,frame_layouts[d])['phy'] if frame_layouts else old_pdu+resource['mic']
            gap=wire['inter_us' if d else 'intra_us']
            margin=wire[prefix+'max_time']-(frame_us(kind,accepted_phy)+gap+124)//125
            if margin < 0:
                raise ValueError('accepted offset below complete airtime')
            margins.append(margin);pdu=min(old_pdu if frame_layouts else size+old_pdu-old_sdu,resource['max_pdu'])
            extent=periodic_extent(size,pdu,frame_layouts[d]) if frame_layouts else None
            if extent:extents.append(extent)
            count=group//period;fragment=extent['fragments'] if extent else (size+pdu-1)//pdu
            if buffer_layout==1 and size>pdu:raise ValueError('unsupported native fragmented input mapping')
            required=(size if buffer_layout==1 else pdu)+resource['mic']
            if (not 0<size<=resource['max_sdu'] or not 0<pdu<=2047 or
                pdu+resource['mic']>2047 or required>resource['buffer']):
                raise ValueError('SDU/PDU/buffer')
            if b['security'] and resource['mic'] != 4:
                raise ValueError('MIC capacity')
            if not 0<count*fragment<=15 or count*fragment>resource['pdus'+str(d)] or count>resource['sdus'+str(d)]:
                raise ValueError('live PDU/SDU snapshot capacity')
            airtime.append(frame_us(candidate,extent['phy'] if extent else pdu+resource['mic']));periods.append(period)
            sizes.append(size);fragments.append(fragment);counts.append(count)
        ticks=[(airtime[d]+wire['inter_us' if d else 'intra_us']+124)//125+margins[d] for d in range(2)]
        # Reservations are a floor for this post-install review, independent
        # of new PDUs. 15 is the adapter review cap, not a wire field width.
        if not 1<=wire['events']<=15:raise ValueError('unsupported reservation')
        event=sum(ticks); nse=max(wire['events'],counts[0]*fragments[0],counts[1]*fragments[1])
        occupied=nse*event*125
        parent=resource['parent_ticks']*125; phase=resource['phase_us']; advance=resource['advance']*125
        if (any(v>511 for v in ticks) or wire['group_interval'] != resource['group'] or
            not resource['parent_ticks'] or resource['group']%resource['parent_ticks'] or
            resource['anchor_us'] != wire['anchor_delay_us'] or resource['reference_us'] != wire['reference_delay_us'] or
            occupied+resource['parent_busy']*125+resource['guard_before']+resource['guard_after']>group or
            phase < resource['parent_busy']*125+advance+resource['guard_before'] or
            phase+occupied+resource['guard_after']>parent):
            raise ValueError('slot/parent phase/guard capacity')
        # The service model can still time out. Preserve the checked local
        # fragment size separately from any unissued feasibility quote.
        if checked_input is not None and extents:
            checked_input['tx_body']=extents[first]['body']
        for d in range(2):
            b=business[d ^ first]
            if b.get('origin',0)==1 and b.get('specified',0)!=15:
                return dict(timing_unknown=True,direction=d,service_reason=10)
        bounds=[];phases={}
        for d,prefix in enumerate(('first_','second_')):
            b=business[d ^ first]; period=periods[d]; count=counts[d]; fragment=fragments[d]
            source_span=(count-1)*period+resource['reference_us']
            # v5 MCS10 checks the LAST producer deadline before evaluating
            # any receive-side SDU. A playout failure may coexist with it.
            if strict and candidate==2:
                last_submit=(resource['ready_phase_us']+resource['jitter_us']+
                             resource['source_bound_us']-resource['reference_us'])
                if last_submit>resource['cutoff_us']:
                    if rejection is not None:
                        rejection.update(reason='source_setup',direction=d,sdu=count-1,
                            latest_submit_us=last_submit,cutoff_us=resource['cutoff_us'])
                    raise ValueError('last source setup misses cutoff')
            phase_lo=phase_hi=0
            if b.get('origin',0)==1:
                starts=[((s+1)*fragment-1)*event*125+(ticks[0]*125 if d else 0) for s in range(count)]
                targets=[resource['anchor_us']+(wire[prefix+'flush']-1)*group+s*period for s in range(count)]
                phase_lo=min(a-t for a,t in zip(starts,targets))
                phase_hi=max(a+airtime[d]+resource['host_bound_us']-t for a,t in zip(starts,targets))
                phases['min'+str(d)+'_us']=phase_lo;phases['max'+str(d)+'_us']=phase_hi
            maximum=0
            for s in range(count):
                ready=-source_span+resource['ready_phase_us']+s*period
                delivery=resource['anchor_us']+(wire[prefix+'flush']-1)*group+s*period
                radio_end=((s+1)*fragment-1)*event*125+(ticks[0]*125 if d else 0)+airtime[d]
                consume=delivery+b['sink_us']+(phase_hi+b['consume_response_us'] if b.get('origin',0)==1 else 0)
                bound=consume-ready+resource['jitter_us']+resource['clock_error_us']
                if b.get('origin',0)==1 and b['delivery_response_us']+resource['clock_error_us']>=phase_lo+b['sink_us']:
                    raise ValueError('formal callback reaches earliest playback too late')
                latest_submit=ready+resource['jitter_us']+resource['source_bound_us']
                if latest_submit>resource['cutoff_us']:
                    if rejection is not None:
                        rejection.update(reason='source_setup',direction=d,latest_submit_us=latest_submit,
                            cutoff_us=resource['cutoff_us'],frame_us=airtime,ticks=ticks)
                    raise ValueError('source setup misses cutoff')
                complete=radio_end+resource['host_bound_us']+resource['clock_error_us']
                if strict and complete>=delivery:
                    if rejection is not None:
                        rejection.update(reason='completion',direction=d,sdu=s,complete_us=complete,delivery_us=delivery)
                    raise ValueError('owned completion must precede delivery')
                if complete>delivery or not 0<bound<=b['deadline_us']:
                    raise ValueError('source/cutoff/delivery/consume deadline')
                maximum=max(maximum,bound)
            bounds.append(maximum)
        # Quote lengths and deadlines are in logical localTX/RX order; slot and
        # frame arrays remain radio first/second. This matters on the T role.
        result=dict(period0=periods[first],period1=periods[1-first],bytes0=sizes[first],bytes1=sizes[1-first],
            frame0_us=airtime[0],frame1_us=airtime[1],first=ticks[0],second=ticks[1],event=event,nse=nse,
            bn0=counts[0]*fragments[0],bn1=counts[1]*fragments[1],
            reserve_us=occupied+advance+resource['parent_busy']*125+resource['guard_before']+resource['guard_after'],
            horizon_us=group,bound0_us=bounds[first],bound1_us=bounds[1-first])
        if phases:result['completion_phases']=phases
        if extents:result['frame_extents']=extents
        return result
    except (ValueError,ZeroDivisionError,KeyError,TypeError):
        return None


LEASE_FIELDS=('slot candidate result known retire_us take_us callback_us native_capacity native_unavailable '
    'public_capacity public_unavailable native_peak public_peak native_hold_us public_hold_us '
    'native_phase_us public_phase_us native_fits public_fits irq')
RX_LEASE_FIELDS='slot candidate result known records_per_event native_hold_us periodic_release_us public_hold_us irq'
RX_POOL_FIELDS='slot candidate layer capacity unavailable peak hold_us phase_us fits irq'


def lease_observation(record, candidate, resource):
    """v2 on-device policy deliberately has NO safe-retirement upper bound.

    Reject invented zero holds or a fake peak/pass. Positive declared-policy
    calculations have separate C/independent-enumeration tests; this observed
    firmware does not yet have permission to claim a calibrated lease bound.
    """
    if (record['known'] or any(record[k] for k in ('retire_us','take_us','callback_us',
        'public_unavailable','native_peak','public_peak','native_hold_us',
        'public_hold_us','native_phase_us','public_phase_us','native_fits','public_fits','irq')) or
        record['native_capacity'] != 2 or
        record['native_unavailable'] != 2-resource['pdus'+str(resource['first_direction'])] or
        record['public_capacity'] != 8 or record['result'] != (-4 if candidate['feasible'] else -3)):
        raise ValueError('unknown safe-retirement bounds must not become zero holds or a resource proof')
    return dict(status='UNKNOWN' if candidate['feasible'] else 'NOT_EVALUATED',record=record,
        native_credit_bound_verified=False,public_pool_bound_verified=False,execution_authorized=False)


def rx_lease_observation(record,pools,candidate,resource):
    """v3 retains unknown arrival, callback and complete snapshot evidence.

    A cold input value0 is not a measured public pool occupancy or a timing
    bound. Even explicitly declared ideal-policy models confer no execution.
    """
    if (any(record[k] for k in ('known','records_per_event','native_hold_us','periodic_release_us','public_hold_us','irq')) or
        record['result']!=(-4 if candidate['feasible'] else -3) or [p['layer'] for p in pools]!=[0,1,2]):
        raise ValueError('unknown RX arrival/retirement/snapshot must remain unknown')
    receive=1-resource['first_direction']
    unavailable=[12-resource['pdus'+str(receive)],12-resource['sdus'+str(receive)],0]
    for layer,pool in enumerate(pools):
        if (pool['capacity']!=12 or pool['unavailable']!=unavailable[layer] or not 0<=pool['unavailable']<=12 or
            any(pool[k] for k in ('peak','hold_us','phase_us','fits','irq'))):
            raise ValueError('RX pools must retain separate partial counts without a fabricated fit')
    return dict(status='UNKNOWN' if candidate['feasible'] else 'NOT_EVALUATED',record=record,pools=pools,
        arrival_bound_verified=False,complete_snapshot_verified=False,execution_authorized=False)


def business_review_observation(data, parent, role, accepted_wire=None,version=None,buffer_version=0,frame_version=0,
                                catalog_version=1,native_version=0,*,periodic_build=None):
    checks={}; errors=[]; samples=[]; scope=None
    try:
        scope_rows=ctrl_rows(data,'RADIO_REVIEW_SCOPE','version parent reviews samples omitted unavailable input_error busy max_us bounds_verified execute irq')
        if len(scope_rows)!=1:raise ValueError('one review scope required')
        scope=scope_rows[0]
        if type(catalog_version) is not int or catalog_version not in (1,2):
            raise ValueError('typed radio catalog version')
        if type(native_version) is not int or native_version not in (0,1,2):
            raise ValueError('typed native review version')
        if type(frame_version) is not int or frame_version not in (0,1):raise ValueError('typed frame contract version')
        layouts=ctrl_rows(data,'RADIO_FRAME_LAYOUT','version slot direction layout_version linked type_index mic owner_verified execute irq')
        extents=ctrl_rows(data,'RADIO_FRAME_EXTENT','version slot candidate direction sdu pdu_limit data body pdu body_mic phy outer fragments irq')
        if not frame_version and (layouts or extents):raise ValueError('frame metadata requires explicit schema')
        if type(buffer_version) is not int or buffer_version not in (0,1):raise ValueError('typed buffer contract version')
        buffers=ctrl_rows(data,'RADIO_BUFFER_CONTRACT','version slot layout result mic phy0 native0 phy1 native1 capacity header_owner_known irq')
        if not buffer_version and buffers:raise ValueError('legacy metadata cannot reinterpret native buffer bytes')
        checks['bounded_host_owner']=scope['version'] in (1,2,3,4,5) and (version is None or scope['version']==version) and scope['parent']==parent and 0<scope['samples']<=4 and (
            scope['reviews']==scope['samples']+scope['omitted'] and scope['samples']==min(4,scope['reviews']) and
            scope['unavailable']==scope['input_error']==scope['busy']==scope['bounds_verified']==scope['execute']==scope['irq']==0)
        records=ctrl_rows(data,'RADIO_REVIEW','slot parent epoch revision resource result fresh reference start_us end_us until_us candidates selected execute irq')
        inputs=ctrl_rows(data,'RADIO_REVIEW_INPUT','slot first_direction tx_max buffer pdus0 pdus1 sdus0 sdus1 group phase_us advance anchor_us reference_us source_bound_us host_bound_us clock_error_us security_ready max_sdu max_pdu mic parent_ticks parent_busy guard_before guard_after ready_phase_us jitter_us cutoff_us irq')
        businesses=ctrl_rows(data,'RADIO_BUSINESS','slot direction enabled rate bits channels periods p0 p1 p2 p3 deadline_us sink_us bandwidth security irq')
        rows=ctrl_rows(data,'RADIO_REVIEW_ROW','slot candidate evaluated admitted reasons calls feasible model stage decision period0 period1 bytes0 bytes1 frame0_us frame1_us first second event nse bn0 bn1 reserve_us horizon_us bound0_us bound1_us proofs irq')
        wires=ctrl_rows(data,'RADIO_REVIEW_WIRE','slot result bytes irq')
        leases=ctrl_rows(data,'RADIO_TX_LEASE',LEASE_FIELDS)
        rx_leases=ctrl_rows(data,'RADIO_RX_LEASE',RX_LEASE_FIELDS)
        rx_pools=ctrl_rows(data,'RADIO_RX_POOL',RX_POOL_FIELDS)
        timing_inputs=ctrl_rows(data,'RADIO_TIMING_INPUT','slot direction origin specified complete_bound_us delivery_response_us consume_response_us clock_error_us irq')
        strict=scope['version']==5
        if strict:
            if (version,buffer_version,frame_version,native_version)!=(5,1,1,2) or accepted_wire is None:
                raise ValueError('v5 requires the accepted periodic BODY and length evidence')
            from pcm_profile import periodic_review_policy
            policy,sink,limit=periodic_review_policy(periodic_build)
        else:
            if periodic_build is not None:raise ValueError('strict policy with legacy record')
            policy=dict(source_bound_us=3000,host_bound_us=3000,clock_error_us=0,ready_phase_us=250,
                        jitter_us=0,cutoff_us=-1000)
        poll_fields=' poll_limit_us poll_result' if strict else ''
        timing_results=ctrl_rows(data,'RADIO_TIMING_RESULT',
            'slot candidate valid reason direction sdu min0_us max0_us min1_us max1_us'+poll_fields+' irq')
        if scope['version']<4 and (timing_inputs or timing_results):raise ValueError('older review cannot reinterpret receive-origin times')
        if not strict and any('poll_limit_us' in t or 'poll_result' in t for t in timing_results):
            raise ValueError('legacy timing record cannot contain a poll verdict')
        if scope['version']>=4:
            if ([(v['slot'],v['direction']) for v in timing_inputs]!=[(v['slot'],v['direction']) for v in businesses] or
                [(v['slot'],v['candidate']) for v in timing_results]!=[(v['slot'],v['candidate']) for v in rows]):
                raise ValueError('missing/duplicate/out-of-order receive timing records')
            businesses=ctrl_rows(data,'RADIO_BUSINESS','slot direction enabled rate bits channels periods p0 p1 p2 p3 deadline_us sink_us bandwidth security schema origin irq')
            for b,t in zip(businesses,timing_inputs):
                if b['schema']!=2 or b['origin']!=t['origin'] or t['origin']!=1 or t['specified']&~15 or t['irq'] or any(
                    not 0<=t[k]<2**32 for k in ('specified','complete_bound_us','delivery_response_us','consume_response_us','clock_error_us')):
                    raise ValueError('explicit versioned receive-origin policy required')
                b.update(specified=t['specified'],delivery_response_us=t['delivery_response_us'],consume_response_us=t['consume_response_us'])
        if scope['version']==1 and leases:raise ValueError('v1 cannot silently contain v2 lease results')
        if scope['version']>=2 and [(v['slot'],v['candidate']) for v in leases]!=[(v['slot'],v['candidate']) for v in rows]:
            raise ValueError('missing/duplicate/out-of-order cross-group lease results')
        if scope['version']<3 and (rx_leases or rx_pools):raise ValueError('older review cannot silently contain v3 RX results')
        if scope['version']>=3 and ([(v['slot'],v['candidate']) for v in rx_leases]!=[(v['slot'],v['candidate']) for v in rows] or
            [(v['slot'],v['candidate'],v['layer']) for v in rx_pools]!=[(v['slot'],v['candidate'],d) for v in rows for d in range(3)]):
            raise ValueError('missing/duplicate/out-of-order RX lease or layer records')
        n=scope['samples']
        if frame_version and [(v['slot'],v['direction']) for v in layouts]!=[(i,d) for i in range(n) for d in range(2)]:
            raise ValueError('missing/duplicate/out-of-order frame layouts')
        seen_extents=[]
        if buffer_version and [q['slot'] for q in buffers]!=list(range(n)):
            raise ValueError('missing/duplicate/out-of-order buffer contract')
        checks['unique_frozen_records']=all([v['slot'] for v in group]==list(range(n)) for group in (records,inputs,wires)) and len(businesses)==2*n and len(rows)==sum(v['candidates'] for v in records)
        if not checks['unique_frozen_records']:raise ValueError('missing/duplicate/out-of-order review records')
        previous=0;max_time=0
        for slot,(r,resource,w) in enumerate(zip(records,inputs,wires)):
            if (r['parent']!=parent or not previous<r['epoch']==r['revision']==r['resource']<2**32 or
                r['result']!=0 or r['fresh']!=1 or not 0<r['reference']<2**32 or
                not 0<r['start_us']<=r['end_us']<=r['until_us']<=r['start_us']+100000 or
                r['selected'] or r['execute'] or r['irq'] or w['result'] or w['irq'] or w['bytes']!=56):
                raise ValueError('stale/unowned/authorized review')
            previous=r['epoch'];max_time=max(max_time,r['end_us']-r['start_us'])
            wire=decode_wire(w['wire'])
            frame_layouts=None
            if frame_version:
                values=[v for v in layouts if v['slot']==slot]
                if any(v['version']!=1 or v['irq'] or v['owner_verified'] or v['execute'] for v in values):
                    raise ValueError('frame model cannot claim owner/execution proof')
                frame_layouts=[dict(version=v['layout_version'],linked=v['linked'],type_index=v['type_index'],mic=v['mic']) for v in values]
                if frame_layouts[0]!=frame_layouts[1]:raise ValueError('mixed frame interpretation')
                if not frame_layouts[0]['version']:
                    if any(frame_layouts[0].values()):raise ValueError('opaque contract has hidden framing fields')
                    frame_layouts=None
                else:
                    for d,prefix in enumerate(('first_','second_')):
                        periodic_extent(wire[prefix+'sdu'],wire[prefix+'pdu'],frame_layouts[d])
                    if frame_layouts[0]['mic']!=resource['mic']:raise ValueError('frame MIC differs from same resource snapshot')
            if native_version==2 and not frame_layouts:
                raise ValueError('native BODY input requires explicit periodic geometry')
            if buffer_version:
                q=buffers[slot]
                expected_buffer=dict(version=1,slot=slot,layout=0 if frame_layouts else 1,result=0,mic=resource['mic'],
                    phy0=wire['first_pdu']+resource['mic'],native0=wire['first_pdu' if frame_layouts else 'first_sdu']+resource['mic'],
                    phy1=wire['second_pdu']+resource['mic'],native1=wire['second_pdu' if frame_layouts else 'second_sdu']+resource['mic'],
                    capacity=resource['buffer'],header_owner_known=0,scope='lengths-not-framing-or-airtime-proof',irq=0)
                if (q!=expected_buffer or resource['mic'] not in (0,4) or any(
                    (not frame_layouts and wire[p+'sdu']>wire[p+'pdu']) or q['phy'+str(i)]>2047
                    for i,p in enumerate(('first_','second_')))):
                    raise ValueError('native and PHY lengths require distinct exact accounting')
            if slot==0 and accepted_wire is not None and bytes.fromhex(w['wire'])!=accepted_wire:
                raise ValueError('first review differs from accepted transaction')
            if resource['first_direction']!=role or resource['advance']!=(4 if role else 0) or resource['irq']:
                raise ValueError('logical/radio direction owner mismatch')
            if any(resource[k]!=v for k,v in policy.items()):
                raise ValueError('unrecognized periodic bound policy' if strict else 'unrecognized v1 DECLARED bound policy')
            b=[v for v in businesses if v['slot']==slot]
            if [v['direction'] for v in b]!=[0,1] or any(v['irq'] for v in b):
                raise ValueError('business direction records')
            if strict and any(v['specified']!=15 or v['sink_us']!=sink or v['delivery_response_us']!=2000 or
                              v['consume_response_us']!=1000 for v in b):
                raise ValueError('wrong periodic receive budget')
            if scope['version']>=4 and any(v['complete_bound_us']!=resource['host_bound_us'] or
                v['clock_error_us']!=resource['clock_error_us'] for v in timing_inputs if v['slot']==slot):
                raise ValueError('timing inputs disagree with the same owned resource snapshot')
            candidates=[v for v in rows if v['slot']==slot]
            ids=[v['candidate'] for v in candidates]
            catalogs=([1],[1,2]) if catalog_version==1 else ([1,3],[1,2,3])
            if len(ids)!=r['candidates'] or ids not in catalogs:
                raise ValueError('catalog candidate identity')
            peers=[accepted_kind(wire,p) for p in ('first_','second_')]
            if any(k not in ids for k in peers):
                raise ValueError('accepted PHY missing from this catalog')
            # Older images forced a one-event trial and lacked these independent
            # blockers. Preserve the old observation, including failures.
            review_wire=wire if native_version else dict(wire,events=1)
            native_missing=native_version and (wire['events']!=1 or wire['first_flush']!=1 or wire['second_flush']!=1 or
                any(v['periods']==1 and v['p0']!=wire['group_interval']*125 for v in b))
            if strict:
                native_missing=not single_body_possible(wire,resource,b,frame_layouts)
            # ws63_service_channel supplies the build's fixed AUDIO_MAX_SDU
            # as max_sdu. The live EM block and tx_max are different limits.
            ceiling_missing=native_version and frame_layouts and any(
                min(wire[p+'pdu'],resource['max_pdu'])>resource['max_sdu'] for p in ('first_','second_'))
            for c in candidates:
                if strict:
                    timing=next(v for v in timing_results if v['slot']==slot and v['candidate']==c['candidate'])
                    # The earlier decision can be bounded from callback availability
                    # only in the sufficient direction. Do not infer a late packet.
                    poll=-3 if not c['feasible'] else (0 if b[1]['delivery_response_us']<limit else -4)
                    if timing['poll_limit_us']!=limit or timing['poll_result']!=poll:
                        raise ValueError('local RX dispatch deadline or conditional result disagrees')
                lease=None;rx_lease=None
                if scope['version']>=2:
                    record=next(v for v in leases if v['slot']==slot and v['candidate']==c['candidate'])
                    lease=lease_observation(record,c,resource)
                if scope['version']>=3:
                    record=next(v for v in rx_leases if v['slot']==slot and v['candidate']==c['candidate'])
                    pools=[v for v in rx_pools if v['slot']==slot and v['candidate']==c['candidate']]
                    rx_lease=rx_lease_observation(record,pools,c,resource)
                if c['admitted'] or c['proofs'] or c['irq'] or c['evaluated']!=c['calls'] or not 0<=c['feasible']<=c['calls']<=1:
                    raise ValueError('false admission/proof or unbounded query')
                if not c['reasons'] & (1<<4):raise ValueError('missing unverified-evidence rejection')
                if not c['calls']:
                    if c['feasible'] or c['model']==0:raise ValueError('unevaluated candidate reported feasible')
                    if strict and (timing['valid'] or timing['irq'] or any(timing[k] for k in
                            ('reason','direction','sdu','min0_us','max0_us','min1_us','max1_us'))):
                        raise ValueError('unevaluated candidate cannot claim a timing witness')
                    continue
                if (native_missing or ceiling_missing) and not c['reasons']&(1<<2):
                    raise ValueError('missing independent native batch or complete-PDU rejection')
                rejection={};checked={}
                expected=calculate(review_wire,resource,b,c['candidate'],1 if buffer_version and not frame_layouts else 0,
                                   frame_layouts,rejection=rejection,strict=strict,checked_input=checked)
                if strict and c['candidate']==2:
                    # v5 MCS10 makes one query. review_business snapshots both
                    # local counts from the same two credits. RX is independent.
                    if (not 0<=resource['pdus'+str(role)]==resource['sdus'+str(role)]<=2 or
                        not 0<resource['tx_max']<=min(2047,resource['buffer'])-resource['mic']):
                        raise ValueError('inconsistent local TX snapshot')
                    if expected and (c['stage'] or timing['direction'] or timing['sdu']):
                        raise ValueError('feasible MCS10 row retains a failure location')
                    if rejection.get('reason')=='source_setup' and (
                        timing['reason'],timing['direction'],timing['sdu'])!=(7,rejection['direction'],rejection['sdu']):
                        raise ValueError('MCS10 source cutoff lacks its direction or last SDU')
                    # Both observed leases above are unknown or unevaluated.
                    # Only a real local BODY overflow can add RESOURCE on
                    # success or a service timeout. Earlier errors stand alone.
                    if expected or (c['stage']==7 and c['model']==-8):
                        if ('tx_body' not in checked or
                            bool(c['reasons']&(1<<8))!=(checked['tx_body']>resource['tx_max'])):
                            raise ValueError('MCS10 local BODY resource rejection mismatch')
                if rejection and (c['model'],c['stage'],c['decision'])!=(-8,7,7):
                    raise ValueError('completion must retain its service timeout' if rejection['reason']=='completion'
                                     else 'source setup must retain its service timeout')
                if expected and 'frame_extents' in expected:
                    for d,e in enumerate(expected['frame_extents']):
                        key=(slot,c['candidate'],d);matches=[v for v in extents if (v['slot'],v['candidate'],v['direction'])==key]
                        wanted=dict(version=1,slot=slot,candidate=c['candidate'],direction=d,**e,irq=0)
                        if matches!=[wanted]:raise ValueError('independent frame extent mismatch')
                        seen_extents.append(key)
                        # The model measures the DATA actually offered. The
                        # native plan checks each retained maximum plus MIC.
                        if native_version==2 and e['pdu']<e['pdu_limit']:
                            full=frame_us(c['candidate'],e['pdu_limit']+resource['mic'])
                            slot_us=125*expected['second' if d else 'first']
                            if (full+wire['inter_us' if d else 'intra_us']>slot_us
                                    and not c['reasons']&(1<<2)):
                                raise ValueError('missing native slot rejection for retained PDU ceiling')
                timing=None
                if scope['version']>=4:
                    timing=next(v for v in timing_results if v['slot']==slot and v['candidate']==c['candidate'])
                    if (timing['irq'] or timing['valid']!=c['feasible'] or not 0<=timing['reason']<=11 or
                        timing['direction'] not in (0,1) or not 0<=timing['sdu']<15 or
                        any(not -(2**63)<=timing[k]<2**63 for k in ('min0_us','max0_us','min1_us','max1_us')) or
                        not timing['valid'] and any(timing[k] for k in ('min0_us','max0_us','min1_us','max1_us'))):
                        raise ValueError('malformed or invented completion phase witness')
                    if rejection.get('reason')=='completion' and (
                        timing['reason'],timing['direction'],timing['sdu'])!=(8,rejection['direction'],rejection['sdu']):
                        raise ValueError('strict completion rejection lacks its direction or SDU')
                    if expected and expected.get('timing_unknown'):
                        if (c['feasible'] or c['model']!=-4 or c['stage']!=7 or c['decision']!=10 or
                            not c['reasons']&(1<<10) or timing['reason']!=10 or timing['direction']!=expected['direction'] or timing['sdu']):
                            raise ValueError('unspecified Host/clock response must remain UNKNOWN')
                        samples.append(dict(slot=slot,candidate=c['candidate'],model_feasible=False,
                            timing_unknown=True,recomputed=expected,record=c,lease=lease,rx_lease=rx_lease,timing=timing))
                        continue
                if bool(expected)!=bool(c['feasible']) or (c['model']==0)!=bool(expected):
                    raise ValueError('independent model feasibility mismatch')
                if expected:
                    if any(c[k]!=v for k,v in expected.items() if k not in ('completion_phases','frame_extents')):raise ValueError('independent full budget mismatch')
                    if 'completion_phases' in expected and (not timing or timing['reason'] or
                        any(timing[k]!=v for k,v in expected['completion_phases'].items())):
                        raise ValueError('independent absolute completion-axis envelope mismatch')
                    # v2 reserves software BODY bytes before MIC on the local TX
                    # direction. Historic v0/v1 decisions compared PCM alone.
                    tx_input=expected['frame_extents'][role]['body'] if native_version==2 else expected['bytes0']
                    decision=10
                    if native_missing or expected['nse']!=1 or expected['bn0']!=1 or expected['bn1']!=1:decision=2
                    elif tx_input>resource['tx_max']:decision=8
                    else:
                        if peers!=[c['candidate']]*2 or any(expected['bytes'+str(d)]!=wire[('first_' if d^role==0 else 'second_')+'sdu'] or
                            expected['period'+str(d)]!=wire[('first_' if d^role==0 else 'second_')+'period_us'] for d in range(2)):
                            decision=3
                    if c['decision']!=decision or not c['reasons'] & (1<<c['decision']):
                        raise ValueError('conditional result must retain actual rejection')
                elif c['decision'] not in (6,7,8,11) or not c['reasons'] & (1<<c['decision']):
                    raise ValueError('missing capacity/deadline/resource rejection')
                samples.append(dict(slot=slot,candidate=c['candidate'],model_feasible=bool(expected),
                    recomputed=expected,record=c,lease=lease,rx_lease=rx_lease,timing=timing,rejection=rejection))
        checks['lifetime_max_covers_prefix']=scope['max_us']>=max_time and (scope['omitted']>0 or scope['max_us']==max_time)
        checks['independent_full_budget']=True
        if native_version:checks['native_batch_and_complete_pdu_accounted']=True
        if scope['version']>=2:checks['explicit_unknown_cross_group_bounds']=True
        if scope['version']>=3:checks['three_rx_layers_keep_unknown_bounds']=True
        if strict:checks['strict_completion_and_dispatch_recomputed']=bool(samples)
        if buffer_version:checks['explicit_native_vs_phy_buffer_contract']=True
        if frame_version:
            if len(seen_extents)!=len(extents) or any((v['slot'],v['candidate'],v['direction']) not in seen_extents for v in extents):
                raise ValueError('unexpected/duplicate frame extent')
            checks['independent_periodic_frame_contract']=True
    except (ValueError,KeyError,TypeError,OverflowError) as error:
        errors.append(str(error))
    return dict(scope='Host shadow review from actual configured PCM/live reserved capacities; declared bounds and ideal clock only',
        observation_pass=all(checks.values()) and bool(checks) and not errors,checks=checks,record=scope,
        samples=samples,errors=errors,catalog_version=catalog_version,execution_authorized=False,physical_bound_verified=False,full_acceptance=False)


def map_review(run,map_path):
    """Normal GFSK review from independently rechecked map/wire identity.

    This is deliberately NOT the PSK PHY-register path: a map witness does
    not verify actual airtime or the generator of any protocol header.
    """
    from channel_map_evidence import campaign as map_campaign
    from pcm_profile import campaign_profile
    from secure_pcm_evidence import campaign_boot_epoch
    run=Path(run);map_path=Path(map_path);campaign=run/'campaign.json'
    manifest=json.loads(campaign.read_text());expected=manifest['expected_boards'];campaign_profile(expected)
    saved=json.loads(map_path.read_text());actual=map_campaign(run)
    if saved!=actual or actual['pair']['observation_pass'] is not True or set(actual['boards'])!=set(expected):
        raise ValueError('map evidence must exactly match independent UART/wire recomputation')
    boards={}
    for serial,build in expected.items():
        role=build['node']-1;uart=run/(serial+'.uart.bin')
        data,selection=campaign_boot_epoch(uart,campaign,role)
        identity=actual['boards'][serial]['header'];plan=actual['boards'][serial]['plan'];inputs=actual['inputs'][serial]
        if (selection['has_failure_or_exception'] or identity['role']!=role or
            hashlib.sha256(uart.read_bytes()).hexdigest()!=inputs['raw_sha256'] or
            hashlib.sha256(data).hexdigest()!=inputs['selected_sha256']):
            raise ValueError('budget and map need the same clean boot/parent/role/UART')
        boards[serial]=dict(business_review_observation(data,identity['parent'],role,bytes.fromhex(plan['wire']),
            version=build['radio_business_review_version'],buffer_version=build.get('radio_buffer_contract_version',0),
            frame_version=build.get('radio_frame_contract_version',0),
            catalog_version=build.get('radio_review_catalog_version',1),
            native_version=build.get('radio_native_review_version',0)),
            provenance=selection)
    return dict(input_kind='first-event-map-and-frozen-wire-not-PHY-readback',
        campaign_sha256=hashlib.sha256(campaign.read_bytes()).hexdigest(),
        map_sha256=hashlib.sha256(map_path.read_bytes()).hexdigest(),map_recomputed_match=True,
        tool_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),boards=boards,
        observation_pass=all(b['observation_pass'] for b in boards.values()),
        physical_bound_verified=False,execution_authorized=False,full_acceptance=False)


def main():
    from pcm_profile import campaign_profile
    from secure_pcm_evidence import campaign_child_epoch
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--phy',type=Path,help='existing explicit PSK native PHY-register evidence')
    source.add_argument('--map',type=Path,help='normal GFSK/PCM first-event map and frozen wire; NOT PHY proof')
    args=parser.parse_args()
    try:
        if args.map is not None:
            result=map_review(args.run,args.map)
            print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1
        campaign=args.run/'campaign.json';manifest=json.loads(campaign.read_text());expected=manifest['expected_boards']
        campaign_profile(expected);phy=json.loads(args.phy.read_text())
        digest=hashlib.sha256(campaign.read_bytes()).hexdigest()
        if phy['campaign_sha256']!=digest or set(phy['boards'])!=set(expected):raise ValueError('unmatched campaign')
        boards={}
        for serial,build in expected.items():
            version=build.get('radio_business_review_version')
            if type(version) is not int or version not in (1,2,3,4,5):raise ValueError('explicit review revision required')
            role=build['node']-1;data,provenance=campaign_child_epoch(args.run/(serial+'.uart.bin'),campaign,role)
            observed=phy['boards'][serial]
            if observed['provenance']!=provenance or observed['register_observation_pass'] is not True:
                raise ValueError('PHY evidence owner/readback mismatch')
            parent=observed['child']['records']['child']['generation']
            boards[serial]=dict(business_review_observation(data,parent,role,bytes.fromhex(observed['wire']),version,
                buffer_version=build.get('radio_buffer_contract_version',0),frame_version=build.get('radio_frame_contract_version',0),
                catalog_version=build.get('radio_review_catalog_version',1),
                native_version=build.get('radio_native_review_version',0)),provenance=provenance)
        result=dict(campaign_sha256=digest,phy_sha256=hashlib.sha256(args.phy.read_bytes()).hexdigest(),
            tool_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),boards=boards,
            observation_pass=all(b['observation_pass'] for b in boards.values()),full_acceptance=False)
    except (OSError,ValueError,KeyError,TypeError) as error:
        result=dict(observation_pass=False,error=str(error),full_acceptance=False)
    print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
