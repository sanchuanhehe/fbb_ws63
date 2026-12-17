#!/usr/bin/env python3
"""Offline-only, fail-closed paired WS63 2 MHz secure opaque diagnostic.

Checks recorded observations only. It never changes an original control
verdict, verifies RF, assigns ACK/MIC semantics, or grants M0-M5 acceptance.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zlib

import channel_map_evidence as maps
from pcm_observation_evidence import consumption_observation, pcm_open_preflight_observation
from pcm_review import report_contract, source_contract
import pcm_session_evidence as pcm
from rx_identity_evidence import rx_identity_observation
from secure_pcm_evidence import _row, campaign_boot_epoch, child_install_observation
from syncword_reference import encode, valid

from gfsk2m_profile import PROFILE, FORMAT, REQUIRED, _matches, profile, installed_profile

INVALID = (ValueError, TypeError, AttributeError, KeyError, IndexError, ArithmeticError, OSError)


def _numbers(data, tag, keys, hex_fields=(), *, subsystem='PCM'):
    """One complete row. The diagnostic prints CRC in hex even if all digits."""
    marker = b'[AUDIO' + subsystem.encode() + b'] ' + tag.encode() + b' '
    names = keys.split()
    pattern = b' '.join(k.encode() + (rb'=([0-9a-f]{6})' if k in hex_fields else rb'=(-?\d+)')
                        for k in names)
    m = re.search(rb'^' + re.escape(marker) + pattern + rb'\r?\n', data, re.M)
    if m is None or data.count(marker) != 1:
        return {}
    return {k: int(v, 16 if k in hex_fields else 10) for k, v in zip(names, m.groups())}


def _ordered(data, *markers):
    positions = [data.find(x) for x in markers]
    return all(data.count(x) == 1 for x in markers) and positions == sorted(set(positions))


def suite_selection(data,node,child):
    """CM selection, native setter and SED observations have distinct encodings."""
    c, a, m = (child['records'].get(k) or {} for k in ('child','auth','material'))
    policy = b'[AUDIOCTRL] PCM_GFSK2M_POLICY '
    suite = b'[AUDIOCTRL] PCM_GFSK2M_SUITE '
    readback = b'[AUDIOCTRL] PCM_GFSK2M_SELECTORS '
    selected = _numbers(data,'PCM_GFSK2M_SUITE',
        'version generation node conn acb cipher kdf integrity protection irq',subsystem='CTRL')
    observed = _numbers(data,'PCM_GFSK2M_SELECTORS',
        'version generation epoch acb iob role parent child checks diffs irq',subsystem='CTRL')
    ordered = [b'[AUDIOCTRL] PAIR_REMOVE_CONFIRMED ']
    if node==2:ordered.append(policy)
    ordered.extend([b'[AUDIOCTRL] READY ',b'[AUDIOCTRL] PARENT_AUTH_REQUEST ',suite,
                    b'[AUDIOCTRL] PARENT_MATERIAL_READY ',b'[AUDIOCTRL] PARENT_AUTH_CONFIRMED '])
    policy_ok = (policy not in data if node==1 else
        re.search(rb'^\[AUDIOCTRL\] PCM_GFSK2M_POLICY version=1 generation=1 query=1c07 '
                  rb'status=0 masks=01010302 readback=1 irq=0\r?$',data,re.M) is not None)
    request = _row(data,'PARENT_AUTH_REQUEST','generation conn acb initiator accepted irq','CTRL') or {}
    checks = dict(
        cold_policy=policy_ok and _ordered(data,*ordered),
        negotiated=bool(selected and _matches(selected,dict(version=1,generation=1,node=node,
            cipher=1,kdf=1,integrity=0,protection=0xf00,irq=0)) and
            0<=selected['conn']<65535 and 0<=selected['acb']<65535 and
            _matches(request,dict(generation=1,conn=selected['conn'],acb=selected['acb'],
                    initiator=int(node==1),accepted=1,irq=0)) and
            _matches(a,dict(generation=1,conn=selected['conn'],acb=selected['acb'],auth=1,encrypted=1,
                protection=0xf00,auth_seen=1,pair_seen=1,api=0,auth_status=0,pair_status=0,irq=0))),
        native=bool(selected and _matches(m,dict(generation=1,acb=selected['acb'],algorithm=0,
                                               key_seen=1,iv_seen=1,sealed=1,irq=0))),
        selectors=bool(observed and selected and _ordered(data,readback,b'[AUDIOCTRL] CHILD_CRYPTO_RETIRED ') and
            child['observation_pass'] and _matches(observed,dict(version=1,generation=1,epoch=c['epoch'],
                acb=selected['acb'],iob=c['iob'],role=node-1,parent=0x1400,child=0x1400,diffs=0,irq=0)) and
            c['acb']==selected['acb'] and 1<observed['checks']==c['task_checks']+1<2**32-1))
    return dict(checks=checks,selected=selected,readback=observed,observation_pass=all(checks.values()))


def packet_selection(report,kind):
    """Only parse an existing validated, redacted first packet envelope."""
    if not report.get('observation_pass'):return None
    sed=bytes.fromhex(report['captures'][kind])
    if len(sed)!=196:return None
    return {'protection':int.from_bytes(sed[4:6],'little')&0xf00,
            'selector':int.from_bytes(sed[14:16],'little')&0x3c00}


def readback_rows(data):
    """One complete pair of last observations, without reinterpreting duplicate fields."""
    phy = _numbers(data, 'PHY_OBSERVE', 'result generation profile checks mismatches format_tx format_rx bw_tx bw_rx sed92 sed126 sed154 sed168 sync0 sync1 sync2 sync3 handle irq')
    budget = _numbers(data, 'RADIO_BUDGET', 'result generation handle checks role valid env_group env_event env_first env104 env108 env_events sed100 sed156 sed98 sed62 sed91 irq')
    return phy, budget


def native_gfsk2m(phy):
    return bool(phy and phy['profile'] == 2 and 0 < phy['checks'] < 2**32-1 and
                phy['mismatches'] == phy['format_tx'] == phy['format_rx'] == 0 and phy['bw_tx'] == phy['bw_rx'] == 1 and
                all(0 <= phy[k] < 65536 for k in ('sed92','sed126','sed154','sed168')) and
                phy['sed92'] & 0x6707 == 0x101 and phy['sed168'] & 0xc00 == phy['sed154'] & 0xe000 == 0)


def slot_registers(budget):
    return bool(budget and budget['sed100'] == 26 and 0 <= budget['sed156'] < 65536 and
                budget['sed156'] & 511 == 13 and budget['sed98'] == 0x1101 and
                0 <= budget['sed62'] < 65536 and budget['sed62'] & 8191 == 1 and
                0 <= budget['sed91'] < 256)


def physical(data, mapped):
    """The negotiated FT1/PHY and local register observations are distinct."""
    h, plan, first = (mapped[k] for k in ('header', 'plan', 'first'))
    wire = maps.pcm_gfsk2m_wire(plan['wire'])
    role, parent, epoch, handle = (h[k] for k in ('role', 'parent', 'child', 'handle'))
    sync = encode(wire['first_id'], 0)
    reserve = 26 + 4*role
    preflight = pcm_open_preflight_observation(data, parent, epoch)
    opening = _row(data, 'OPEN_TIMING', 'generation epoch role iob_open_lead_events seen queued_us proposed_us accepted_us constructed_us ready_us reference instant irq', 'PCM') or {}
    phy, budget = readback_rows(data)
    crc = _numbers(data, 'PCM_GFSK2M_CRC', 'version generation epoch handle result valid before_event after_event before after latest checks diff saturated irq', ('before','after','latest'))
    guard = _numbers(data, 'PUBLICATION_GUARD', 'generation epoch result checks stage published expected_ref current_ref anchor clock lead expected_coarse expected_fine projected_coarse projected_fine irq')
    pre = _numbers(data, 'PRECONSTRUCT_REFERENCE', 'version generation epoch result reason expected_ref current_ref expected_coarse expected_fine projected_coarse projected_fine final_reason irq')
    retry = _numbers(data, 'PRECONSTRUCT_RETRY', 'version generation epoch count first_result first_reason expected_ref current_ref expected_coarse expected_fine projected_coarse projected_fine irq')
    checks = dict(
        retired_order=_ordered(data, b'[AUDIOPCM] EVENT type=0 op=5 ', b'[AUDIOCTRL] PCM_CONFIG_CLOSE ',
            b'[AUDIOCTRL] CHANNEL_MAP_SCOPE ', b'[AUDIOPCM] OPEN_PREFLIGHT ', b'[AUDIOPCM] PHY_OBSERVE ',
            b'[AUDIOPCM] PCM_GFSK2M_CRC ', b'[AUDIOPCM] RADIO_BUDGET ', b'[AUDIOPCM] PUBLICATION_GUARD ',
            b'[AUDIOPCM] PRECONSTRUCT_REFERENCE ', b'[AUDIOPCM] PRECONSTRUCT_RETRY ',
            b'[AUDIOCTRL] PCM_GFSK2M_MAP ', b'[AUDIOCTRL] RETIRED_DETAIL_SCOPE '),
        owned_preflight=preflight['observation_pass'],
        epoch=parent == epoch == 1 and 0 <= handle < 256 and
            all(row.get('generation') == parent and row.get('irq') == 0 for row in
                (opening, phy, crc, budget, guard, pre, retry)) and
            all(row.get('epoch') == epoch for row in (opening, crc, guard, pre, retry)) and
            all(row.get('handle') == handle and row.get('result') == 0 for row in (phy, crc, budget)),
        standard_open=bool(opening and opening.get('radio_profile') == PROFILE and
            opening['role'] == role and opening['seen'] == (29 if role else 31) and
            opening['instant'] == wire['instant'] == plan['anchor'] and opening['iob_open_lead_events'] == 20 and
            0 < opening['queued_us'] <= opening['accepted_us'] <= opening['constructed_us'] <= opening['ready_us'] < 2**64 and
            ((opening['proposed_us'] == opening['reference'] == 0) if role else
             (opening['queued_us'] <= opening['proposed_us'] <= opening['accepted_us'] and
              0 <= opening['reference'] <= maps.MASK))),
        native_gfsk2m=native_gfsk2m(phy),
        child_sync=bool(phy and valid(sync, 0) and phy['sync0'] == sync & 65535 and
            phy['sync1'] == sync >> 16 and phy['sync2'] == phy['sync3'] == 0),
        crc_observations=bool(crc and phy and crc['version'] == 1 and crc['valid'] == 3 and
            crc['before_event'] == crc['after_event'] == first['counter'] and
            crc['before'] == crc['after'] == crc['latest'] == wire['first_crc'] and
            crc['checks'] == phy['checks'] + 2 < 2**32-1 and crc['diff'] == crc['saturated'] == 0),
        slot_readback=bool(budget and phy and budget['role'] == role and budget['valid'] == 1 and
            budget['checks'] == phy['checks'] and budget['env_group'] == 80 and budget['env_events'] == 1 and
            budget['env_event'] == 26 and budget['env_first'] == 13 and slot_registers(budget) and
            budget['env104'] == budget['env108'] == reserve and plan['reservation'] == reserve*125),
        publish_guard=bool(guard and pre and retry and guard['result'] == pre['result'] == pre['reason'] == pre['final_reason'] == 0 and
            pre['version'] == retry['version'] == 1 and 0 <= retry['count'] < 2**32-1 and
            guard['checks'] == 2 and guard['stage'] == 6 and guard['published'] == 1 and
            0 < pre['expected_ref'] == guard['expected_ref'] <= pre['current_ref'] <= guard['current_ref'] < 2**32 and
            0 <= pre['expected_coarse'] == pre['projected_coarse'] == guard['expected_coarse'] == guard['projected_coarse'] < 2**30 and
            0 <= pre['expected_fine'] == pre['projected_fine'] == guard['expected_fine'] == guard['projected_fine'] < 125 and
            (role == 1 or (guard['expected_coarse'] == plan['anchor'] and guard['expected_fine'] == 0)) and
            guard['anchor'] == (guard['expected_coarse'] - 4*role) & maps.MASK and
            0 <= guard['clock'] <= maps.MASK and 9 <= guard['lead'] <= 8000 and
            guard['lead'] == (guard['anchor'] - guard['clock']) & maps.MASK))
    return dict(checks=checks, observation_pass=all(checks.values()), wire=wire, phy=phy, crc=crc,
                budget=budget, publication=guard, retries=retry.get('count'), preflight=preflight['checks'])


def _sed_match(sed_hex, event, mapped, wire):
    """Only non-sensitive PHY/map fields of the redaction-checked envelope."""
    h, first = mapped['header'], mapped['first']
    ordinal = (event - first['counter']) % 65536
    if not (len(sed_hex) == 392 and 0 <= event < 65536 and ordinal < h['events'] < 32768):
        return False
    rows = [first] + mapped['changes']
    if any(r['group_index'] != (r['counter'] - first['counter']) % 65536 for r in rows):
        return False
    selected = [r['live'] for r in rows if r['group_index'] <= ordinal][-1]

    def field(offset, length=2):
        return int.from_bytes(bytes.fromhex(sed_hex[2*offset:2*(offset+length)]), 'little')

    actual = b''.join((field(i) & (0x7fff if i == 140 else 0xffff)).to_bytes(2, 'little')
                      for i in (28, 30, 32, 138, 140))
    return bool(actual.hex() == selected and field(16) & 0x8080 == 0x8000 and
            field(140) & 0x8000 and not field(186) & 0x80 and
            field(6, 4) == encode(wire['first_id'], 0) and field(10, 3) == wire['first_crc'] and
            field(92) & 0x6707 == 0x101 and field(168) & 0xc00 == field(154) & 0xe000 == 0 and
            field(98) == 0x1101 and field(100) == 26 and field(156) & 511 == 13)


def envelopes(data, node, mapped, session, *, ac1=False):
    """A bounded, first native TX and RX. Expose neither EM nor PCM dumps."""
    h = mapped['header']
    tx = pcm.native_tx_envelope_observation(data, node, 1)
    rx = pcm.native_rx_envelope_observation(data, node, 1)
    result = dict(tx_observed=tx['observation_pass'], rx_observed=rx['observation_pass'])
    if ac1:
        result['first_selection'] = dict(tx=packet_selection(tx,'7'),rx=packet_selection(rx,'1'))
    for name, report in (('tx', tx), ('rx', rx)):
        owner = report.get('owner') or {}
        result[name] = {k: owner[k] for k in ('generation','epoch','source_generation','handle','role',
            'ticket','length','raw','counter','event','control','status') if k in owner}
    result['observation_pass'] = False
    if not (result['tx_observed'] and result['rx_observed']):
        return result
    a, b = tx['owner'], rx['owner']
    t = tx['timing']
    result['tx']['event'] = t['callback_event']
    descriptor = bytes.fromhex(tx['captures']['5'])
    if len(descriptor) < 26:
        return result
    result['tx']['pd_length'] = int.from_bytes(descriptor[24:26], 'little') & 2047
    id_report = rx_identity_observation(data, h['parent'], h['child'], h['role'],
                                        bytes.fromhex(session['wire']))
    ids = id_report['records']['RX_IDENTITY']
    samples = session['samples']
    wire = maps.pcm_gfsk2m_wire(session['wire'])
    # Native words only. A descriptor field is not an RF timestamp or proof
    # that the payload was sent. Compare residues within this local role.
    word = int.from_bytes(descriptor[22:24], 'little')
    delta = (word - wire['instant'] - t['callback_event'] * 80) & 0xffff
    result['tx'].update(pd22=word, pd22_minus_group=delta,
                        pd22_minus_slot=(delta - 13*h['role']) & 0xffff)
    checks = dict(
        same_installation=all(o['generation'] == h['parent'] and o['role'] == h['role'] and
            o['handle'] == h['handle'] and o['length'] == 320 for o in (a,b)) and
            b['epoch'] == h['child'] and b['raw'] == result['tx']['pd_length'] == 324,
        first_tx=a['source_generation'] == a['ticket'] == 1 and
            a['counter'] == t['callback_event'] == t['env_event'],
        tx_capture=_sed_match(tx['captures']['7'], t['callback_event'], mapped, wire),
        rx_capture=_sed_match(rx['captures']['1'], b['event'], mapped, wire),
        checked_identity=id_report['observation_pass'] and id_report['record']['seen'] == session['counts']['received'],
        rx_first_four=id_report['integrity_pass'] and len(ids) == len(samples) == 4 and
            b['event'] == b['counter'] == ids[0]['native_event'] and b['control'] == ids[0]['control'] and
            all(i['bytes'] == 320 and i['counter'] == i['native_event'] == s['sequence'] == b['counter'] + j
                and s['frame'] == j for j, (i,s) in enumerate(zip(ids, samples))))
    return dict(result, checks=checks, observation_pass=all(checks.values()))


def _boot(data, node):
    # duration_observation historically requires plaintext. Keep that result
    # intact and independently demand this exact protected, single-stream boot.
    marker = b'[AUDIOPCM] BOOT '
    prefix = marker + (f'ws63-audio-pcm-session-1 node={node} bytes=320 period_us=10000 '
        'buffer_us=60000 duration_us=1000000 security=required-experimental time=LOCAL ').encode()
    return bool(data.count(marker) == 1 and re.search(rb'^' + re.escape(prefix) +
        rb'stack_phases=1 fault_deadline=1 rx_phase=1 rx_error=1 rx_status=1 rx_track=1 start_fault=1 '
        rb'tx_residency=1 deferred_trace=1 trace_origin=start rx_ledger=1 restart=0 pcm_duration_ms=1000 '
        rb'pcm_source_policy=half pcm_playout_policy=fixed\r?\n', data, re.M))


def _retired(data, mapped, node, session, expected, status):
    duration = pcm.duration_observation(data, node, 1000)
    credit = pcm.tx_credit_checks(data)
    notify = pcm.tx_notification_checks(data)
    consumed = consumption_observation(data)
    h = mapped['header']
    counts, stats = session['counts'], session['stats']
    ledger = credit['ledgers'][0] if len(credit['ledgers']) == 1 else {}
    outcomes = notify['outcomes'][0] if len(notify['outcomes']) == 1 else {}
    source = source_contract(data, expected, h['parent'], 1)
    run = source['runtime'].get('source') or {}
    report = report_contract(data, expected, h, session['rx_ownership']['checks'].get('public_summary'))
    bad = _numbers(data, 'BAD_PCM_SCOPE', 'rx consume capacity irq')
    checks = dict(
        normal_order=_ordered(data, b'SERVICE_CHANNEL_BIND ', b'SERVICE_CHANNEL_READY ',
            b'[AUDIOPCM] EVENT type=0 op=2 ', b'[AUDIOPCM] EVENT type=0 op=3 ',
            b'[AUDIOPCM] EVENT type=0 op=4 ', b'SERVICE_CHANNEL_RETIRED ',
            b'[AUDIOPCM] EVENT type=0 op=5 ', b'[AUDIOPCM] REPORT_CAPTURE ', b'PCM_CONFIG_CLOSE ',
            b'RETIRED_DETAIL_SCOPE ', b'[AUDIOPCM] REPORT_EMIT_BEGIN ', b'[AUDIOPCM] END ',
            b'[AUDIOPCM] STATS ', b'[AUDIOPCM] REPORT_EMIT_END ', b'[AUDIOCTRL] END '),
        disconnect=bool(re.search(rb'^\[AUDIOCTRL\] END bound=1 native_disconnect=1 detach_failed=0 rx=[1-9]\d* tx=[1-9]\d* scope=pcm-control\r?\n', data, re.M)),
        report_v2=report['observation_consistent'],
        duration_and_protected_boot=_boot(data,node) and all(v for k,v in duration['checks'].items() if k != 'one_boot'),
        source_span=source['observation_consistent'] and run['first_index'] == 0 and
            run['last_index'] + 1 == run['generated'] == counts['submitted'],
        endpoint_content=bad == dict(rx=0,consume=0,capacity=2,irq=0) and
            not re.search(rb'\[AUDIOPCM\] BAD_PCM ', data) and
            counts['bad'] == counts['duplicate'] == counts['zero'] == counts['rejected'] == counts['skipped'] == 0 and
            stats['rx_overflow'] == stats['rx_late'] == stats['rx_duplicate'] == stats['rx_reordered'] == 0 and
            100 <= counts['received'] == counts['consumed'],
        digital_consumption=consumed['pass'] and consumed['no_zero_fill'] and consumed['no_skipped_consumption'] and
            consumed['rows'][0]['consumed'] == counts['consumed'],
        native_rx=status['observation_consistent'] and status['distribution_complete'] and
            status['header']['descriptors'] == session['rx_ownership']['rows']['RX_NATIVE']['descriptors'] > 0 and
            status['header']['missing_done'] == status['header']['errors'] == 0,
        native_credits=credit['pass'] and ledger['generation'] == h['parent'] and
            ledger['submitted'] == ledger['programmed'] == ledger['returned'] == ledger['collected'] == counts['submitted'] and
            ledger['free'] == stats['credits'] == 2,
        outcomes_accounted=notify['pass'] and bool(outcomes) and outcomes['completed'] == counts['sent'] and
            outcomes['unconfirmed'] == counts['tx_error'] and outcomes['expired'] == outcomes['cancelled'] == outcomes['failed'] == 0)
    return dict(checks=checks, observation_pass=all(checks.values()), tx_ledger=ledger, tx_outcomes=outcomes,
        callback_samples=session['samples'], endpoint_counts=counts, stats=stats,
        rx_native=session['rx_ownership']['rows']['RX_NATIVE'], rx_service=session['rx_ownership']['rows']['RX_SERVICE'],
        rx_public=session['rx_ownership']['rows']['RX_PUBLIC'],
        source=run, source_span_us=(run['last_us'] - run['first_us'] if run else None),
        legacy_duration=duration['checks'], retired_v2=report['checks'])


def stop_pair(data, parent, method, session):
    """One responder STOP. Match copied occurrences, without rewriting UART or a legacy verdict."""
    from control_journal_evidence import control_journal_observation
    from stop_tail_evidence import board as tail_evidence
    journal=control_journal_observation(data,[],[],version=2,baseline=True,
                                        expected_parent=parent,stop_only=True)
    audit=tail_evidence(data)
    tail=audit['record']
    records=journal.get('records',[])
    rows=dict(journal=journal.get('observation_pass') is True, wire=False, occurrence=False,
              original_order=False, retired=False)
    result=dict(checks=rows,journal=journal,tail=audit,observation_pass=False,full_acceptance=False)
    if not rows['journal'] or not tail:
        return result
    req,rsp=records
    rows['tail_binding']=all(v for k,v in audit['checks'].items() if k!='policy_result')
    ctrl=b'[AUDIOCTRL] '
    ev=b'[AUDIOPCM] EVENT type=0 op='
    def request(epoch,value):
        return ctrl+f'SERVICE_MEDIA_REQUEST handle={method} epoch={epoch} error=0 value={value} irq=0'.encode()
    def reply(epoch,value):
        return ctrl+f'SERVICE_MEDIA_REPLY epoch={epoch} error=0 value={value} irq=0'.encode()
    # The ordinary wire checker still checks CONFIGURE, OPEN, START and
    # RELEASE bytes. Fail closed on a retry, crossed epoch or missing half.
    rows['wire']=(req['text'].encode()==request(3,'04020102') and
                  rsp['text'].encode()==reply(3,'040201000200') and
                  len(session['served'])==len(session['responses'])==5 and
                  session['served'][-3:]==['030102','050201010201','04020102'] and
                  session['responses'][-3:]==['03010200','050201000200','040201000200'])
    rows['occurrence']=(tail['generation']==tail['version']==tail['clock_valid']==1 and
        tail['token']==5 and not (tail['irq'] or tail['policy'] or tail['restarted_us']) and
        0<journal['header']['begin_us']<req['captured_us']<=tail['accepted_us']<=tail['completed_us'] and
        req['captured_us']<rsp['captured_us']<tail['completed_us']<tail['released_us']<2**64)
    rows['original_order']=_ordered(data,ctrl+b'PCM_CONFIG_SERVE handle='+str(method).encode()+b' error=0 ap1=7 ap2=7 request=01',
        ev+b'1 ',ev+b'2 ',request(2,'030102'),reply(2,'03010200'),
        ctrl+b'SERVICE_REMOTE_REPLY opcode=3 handle='+str(method).encode()+b' value=03010200 irq=0',
        ev+b'3 ',ev+b'4 ',request(4,'050201010201'),ctrl+b'SERVICE_CHANNEL_RETIRED ',
        reply(4,'050201000200'),ev+b'5 ')
    rows['retired']=_ordered(data,ev+b'5 ',b'[AUDIOPCM] REPORT_CAPTURE ',ctrl+b'PCM_CONFIG_CLOSE ',
        b'[AUDIOPCM] CONTROL_JOURNAL ',req['text'].encode(),rsp['text'].encode(),
        b'[AUDIOPCM] CONTROL_JOURNAL_END ',ctrl+b'RETIRED_DETAIL_SCOPE ',b'[AUDIOPCM] REPORT_EMIT_BEGIN ')
    result['observation_pass']=all(rows.values())
    if result['observation_pass']:
        # Only the two original deferred observations move. Preserve both
        # printed arrays and every raw aggregate failure in the report.
        for k in ('served','responses'):
            values=session[k]
            result[k]=values[:3]+[values[4],values[3]]
    return result


def board(data, expected):
    """Parse independent layers even on a partial capture. No deployment verdict."""
    checks = dict(declared=False, child=False, mapped=False, physical=False,
                  service=False, lifecycle=False, retired=False, first_envelopes=False)
    result = dict(checks=checks, observation_pass=False, full_acceptance=False)
    missing = result['unavailable'] = {}

    def observe(name, callback):
        try:
            result[name] = callback()
        except INVALID as error:
            missing[name] = type(error).__name__
        return result.get(name, {})

    try:
        checks['declared'] = profile(expected)
        node = result['node'] = expected['node']
        if type(node) is not int or node not in (1,2):
            return result
        role = node - 1
        mapped = observe('mapped', lambda: maps.board(data, expected))
        checks['mapped'] = bool(mapped and mapped['observation_complete'] and
                                mapped['checks'].get('pcm_gfsk2m_map') is True)
        phy = observe('physical', lambda: physical(data,mapped))
        checks['physical'] = phy.get('observation_pass') is True
        child = child_install_observation(data, role)
        result['child_checks'] = child['checks']
        ac1 = expected.get('pcm_gfsk2m_ac1_version')==1
        if ac1:
            checks['suite'] = observe('suite',lambda:suite_selection(data,node,child)).get('observation_pass') is True
        elif any(b'PCM_GFSK2M_'+k in data for k in (b'SUITE',b'POLICY',b'SELECTORS')):
            checks['suite']=False
        h, lease = mapped.get('header'), mapped.get('binding')
        c = child['records']['child']
        checks['child'] = bool(child['observation_pass'] and h and lease and phy and
            c['generation'] == h['parent'] and c['epoch'] == h['child'] and
            c['role'] == h['role'] == role and c['acb'] == lease['acb'] and
            c['iob'] == h['handle'] and c['id'] == phy['wire']['first_id'])
        if h:
            # A failed stream may have no 320 B callback. Keep the original
            # descriptor signatures without assigning them an error name.
            status = observe('rx_status', lambda: pcm.rx_status_observation(data,1,h['parent'],h['handle']))
            checks['rx_status'] = status.get('observation_consistent') is True
        bind = _row(data, 'PCM_CONFIG_BIND', 'generation method peer_method local_media peer_media irq', 'CTRL') or {}
        checks['service'] = bool(bind and bind['generation'] == bind['local_media'] == bind['peer_media'] == 1 and
            bind['irq'] == 0 and 0 < bind['method'] < 65536 and 0 < bind['peer_method'] < 65536 and
            bind.get('scope') == 'configured-native-channel-partial-MCP')
        service = result['service'] = dict(local_method=bind.get('method'), peer_method=bind.get('peer_method'))
        legacy, session = pcm.pcm_session_checks(data,node,role,service,bind)
        result['legacy_pcm_checks'] = legacy
        # The historical verdict remains unchanged. The three ordering gates
        # are checked against the explicit v2 contract. A local return is not ACK.
        separate = {'pcm_ordering','pcm_deferred_trace','pcm_rx_ownership','pcm_tx_success'}
        result['pcm_session'] = {k:session[k] for k in
            ('wire','map','calls','replies','served','responses','counts') if k in session}
        if 'pcm_gfsk2m_stop_journal_version' in expected:
            stop=observe('stop_journal',lambda:stop_pair(data,h['parent'],bind['method'],session))
            checks['stop_journal']=bool(node==2 and ac1 and checks['declared'] and
                stop.get('observation_pass') and legacy.get('pcm_service_wire') and
                legacy.get('pcm_public_lifecycle') and legacy.get('pcm_final_response_order') is False)
            if checks['stop_journal']:
                separate.add('pcm_final_response_order')
                result['printed_service_order']={k:session[k] for k in ('served','responses')}
                for k in result['printed_service_order']:result['pcm_session'][k]=stop[k]
        elif b'[AUDIOPCM] CONTROL_JOURNAL' in data:
            checks['stop_journal']=False
        checks['lifecycle'] = all(v for k,v in legacy.items() if k not in separate)
        result['endpoint_counts'] = session.get('counts')
        retired = observe('retired', lambda: _retired(data,mapped,node,session,expected,result['rx_status']))
        checks['retired'] = retired.get('observation_pass') is True
        evidence = observe('envelopes', lambda: envelopes(data,node,mapped,session,ac1=ac1))
        if ac1:
            for direction in ('tx','rx'):
                checks['first_'+direction+'_selector'] = _matches(evidence.get('first_selection',{}).get(direction),
                                                                dict(protection=0xf00,selector=0x1400))
        checks['first_envelopes'] = evidence.get('observation_pass') is True
        result['observation_pass'] = not missing and all(checks.values())
    except INVALID as error:
        missing['board'] = type(error).__name__
    return result


def pair(a,b):
    checks = dict(both_boards=False, maps=False, full_parent=False, methods=False,
                  request_response=False, first_in_both_directions=False)
    result = dict(checks=checks, observation_pass=False, all_submissions_consumed=False,
                  tx_success=False, full_acceptance=False, air_verified=False)
    try:
        g,t = sorted((a,b), key=lambda item:item['node'])
        checks['both_boards'] = g['node'] == 1 and t['node'] == 2 and g['observation_pass'] and t['observation_pass']
        if 'suite' in g or 'suite' in t:
            checks['same_suite']=all(x.get('suite',{}).get('observation_pass') is True for x in (g,t))
        comparison = result['map_pair'] = maps.pair(g['mapped'],t['mapped'])
        checks['maps'] = comparison['observation_pass'] and comparison['initial_plan_map_match']
        peers = ((g,t),(t,g))
        checks['methods'] = all(src['service']['local_method'] == dst['service']['peer_method'] for src,dst in peers)
        checks['request_response'] = pcm.pcm_session_pair_matches({1:g,2:t})
        delta = result['submitted_minus_peer_consumed'] = {
            str(src['node']):src['retired']['endpoint_counts']['submitted'] - dst['retired']['endpoint_counts']['consumed']
            for src,dst in peers}
        result['all_submissions_consumed'] = checks['both_boards'] and checks['request_response'] and all(v == 0 for v in delta.values())
        result['tx_success'] = checks['both_boards'] and all(x['legacy_pcm_checks']['pcm_tx_success'] for x in (g,t))

        checks['full_parent'] = comparison.get('pcm_gfsk2m_parent_match') is True
        checks['first_in_both_directions'] = all(
            src['envelopes']['tx']['counter'] == dst['envelopes']['rx']['counter'] ==
            dst['retired']['callback_samples'][0]['sequence'] and
            src['envelopes']['tx']['pd_length'] == dst['envelopes']['rx']['raw'] == 324 for src,dst in peers)
        # Local diagnostic and stricter all-submission/confirmed-TX gates are separate.
        result['observation_pass'] = all(checks.values())
    except INVALID as error:
        result['incomplete'] = type(error).__name__
    return result


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _first_native(data, board):
    """Read only the checked prefix. Never copy controller trailers to the report."""
    n = board['node']
    checks = board['checks']
    evidence = board['envelopes']['checks']
    if not (all(checks[k] for k in ('declared','child','mapped','physical','service')) and
            checks.get('suite',True) and board['legacy_pcm_checks']['pcm_callback_digests'] and
            all(evidence[k] for k in ('same_installation','first_tx','tx_capture','rx_capture','rx_first_four'))):
        raise ValueError('missing local identity')
    layout = pcm.native_layout_observation(data,n)
    if not layout['complete'] or len(layout['records']) != 2:
        raise ValueError('layout')
    ends = {}
    for kind,name,decode,pdi,si in ((0,'tx',pcm.native_tx_envelope_observation,'5','7'),
                                    (1,'rx',pcm.native_rx_envelope_observation,'0','1')):
        # The shared parsers check controller ownership, PD readback, address
        # bounds, SED redaction and equality to the corresponding layout row.
        packet = decode(data,n,1)
        selection = packet_selection(packet,si)
        if (not selection or selection['protection'] != 0xf00 or
                selection['selector'] not in (0,0x1400) or ('suite' in board and selection['selector']!=0x1400)):
            raise ValueError('unprotected or incomplete')
        pd, sed = (bytes.fromhex(packet['captures'][key]) for key in (pdi,si))
        row, = (r for r in layout['records'] if r['kind'] == kind)
        if (row['generation'] != 1 or row['epoch'] != kind or row['ticket'] != 1-kind or
                row['length'] != 320 or row['raw'] != 324 or
                row['counter'] != row['event'] or row['event'] != int.from_bytes(sed[76:78],'little')):
            raise ValueError('event or extent')
        fields = dict(**selection, group=row['event'], pd=packet['memory']['pd'],
                      bases=[int.from_bytes(sed[i:i+6],'little') & ((1<<39)-1) for i in (64,70)])
        if kind:
            fields.update(pd2=row['status'],pd4=row['control'],pd24_bit6=(pd[24]>>6)&1,
                          pd26=int.from_bytes(pd[26:28],'little'))
        else:
            m = packet['memory']
            fields.update(B=m['block'],P0=m['original'],F=m['offset'],D=m['offset'],
                          pd2_low5=pd[2]&31,pd8=int.from_bytes(pd[8:10],'little'),
                          pd24=int.from_bytes(pd[24:26],'little'))
        ends[name] = fields, bytes.fromhex(row['bytes_hex'][:640])
    ends['callback'] = board['retired']['callback_samples'][0]
    return ends


def _compare_native(source_node, source, receiver):
    tx, before = source['tx']
    rx, after = receiver['rx']
    cb = receiver['callback']
    base = {1:0x1001,2:0x8002}[source_node]
    expected = b''.join((base+i).to_bytes(2,'little') for i in range(160))
    checks = dict(group=tx['group']==rx['group']==cb['sequence'],
        observed_bases=tx['bases'][0]==tx['group'] and rx['bases'][1]==rx['group'],
        selector=tx['selector']==rx['selector'], length=(tx['pd24']&2047)==(rx['pd26']>>5)==324,
        aligned=tx['B']+2==tx['P0']==tx['F']-2 and tx['D']==tx['F'] and tx['F']%4==0,
        first_pattern=before==after==expected,
        callback=cb['frame']==0 and cb['crc32']==f'{zlib.crc32(expected):08x}')
    return dict(tx=tx,rx=rx,callback=cb,checks=checks,matched=all(checks.values()))


def native_first(report, records):
    """A separate first-packet comparison, independent of whole-stream phase and STOP."""
    out = dict(scope='Opaque GFSK 2 MHz. First checked PCM bytes and callback digest only. '
                     'No physical TX selection, RF, actual engine count, MIC, timing or sink verdict.',
               matched=False,directions={})
    try:
        gates = report['comparison']['checks']
        if not (report['capture_complete'] and all(gates[k] for k in
                ('full_parent','maps','methods','request_response','first_in_both_directions')) and
                gates.get('same_suite',True)):
            raise ValueError('unbound pair')
        ends = {}
        for sn, n in (('23121301',1),('23121305',2)):
            b = report['boards'][sn]
            if not report['inputs'][sn]['matched'] or b['node'] != n:
                raise ValueError('unbound image')
            ends[n] = _first_native(records[sn],b)
        out['directions'] = {str(n):_compare_native(n,ends[n],ends[3-n]) for n in (1,2)}
        out['matched'] = all(item['matched'] for item in out['directions'].values())
    except INVALID as error:
        out['incomplete'] = type(error).__name__
    return out


def _descriptor_phase(row, startup, instant, interval):
    """One RX_PHASE_ROW. The native fine counter still counts down."""
    event = row['event']
    if not (row['rx_timestamp_valid'] and event == row['scheduled'] == row['n'] - 1):
        raise ValueError('invalid or discontinuous descriptor')
    bound = event < 4
    if bound:
        m = startup[event]
        # The map projection starts one tick before the event. Check
        # this directly for the overlapping startup observations.
        for key, field in (('event','counter'),('local','local'),('fine','local_fine'),
                           ('remote','remote'),('remote_fine','remote_fine'),('ref','ref'),('age_us','age')):
            if row[key] != m[field]:
                raise ValueError('map and RX descriptor disagree')
        if maps._delta(m['local'],m['begin']) != 1 or m['local_fine'] != m['begin_fine']:
            raise ValueError('map lead changed')
    local = maps._delta(row['rx'],row['local'])*125 + 125 - row['rx_fine'] - row['fine']
    group = (instant+interval*event) & maps.MASK
    shift = maps._delta(row['remote'],group)*125 + row['remote_fine'] + 125
    return dict(event=event,reference=row['ref'],startup_bound=bound,from_event_us=local,
                event_offset_us=shift,phase_us=local+shift)


def _prefix_phase(r, stamp, capture, ref):
    """The ISR already reversed raw_fine for RX_IDENTITY_TIME."""
    from rx_identity_evidence import conditional_task_window
    if stamp['reference']!=ref['sequence']:
        raise ValueError('task reference changed')
    conditional_task_window(capture,ref,r['delivery'],r['delivery_fine'])
    displacement = maps._delta(stamp['raw'],ref['local'])*125 + stamp['raw_fine'] - ref['fine']
    phase = maps._delta(ref['remote'],r['group_start'])*125 + displacement
    if abs(displacement)>1000000 or phase!=stamp['phase_us']:
        raise ValueError('signed phase disagrees with task projection')
    return phase


def _receive_phase(data, board):
    from rx_identity_evidence import rx_task_window_observation
    mapped = board['mapped']
    h = mapped['header']
    role = h['role']
    raw = bytes.fromhex(mapped['plan']['wire'])
    wire = maps.pcm_gfsk2m_wire(mapped['plan']['wire'])
    if not (role == board['node']-1 and all(board['checks'][k] for k in ('declared','child','mapped','physical'))):
        raise ValueError('unbound GFSK phase')
    args = data, h['parent'], h['child'], role, raw
    identity = rx_identity_observation(*args)
    tasks = rx_task_window_observation(*args,diagnose_phase=True)
    native = pcm.rx_phase_observation(data)
    if not (identity['integrity_pass'] and native['pass'] and
            all(ok for name,ok in tasks['checks'].items() if name!='owned_identity') and
            tasks['observation_pass']==identity['observation_pass']):
        raise ValueError('incomplete phase observations')
    meta, = native['headers']
    scope = identity['record']
    if not (meta['generation']==h['parent'] and meta['group_ticks']==80 and meta['event_step']==1 and
            4<=meta['descriptors']<=h['events']<65536 and scope['mapped']==scope['event_match']==
            scope['sed_match']==scope['derived']==scope['seen']<=meta['descriptors']):
        raise ValueError('invalid phase coverage')
    prefix = []
    # Negative values are retained. Arithmetic integrity does not establish
    # origin, clock accuracy, or a physical RF timestamp.
    i, t = identity['records'], tasks['records']
    for r, stamp, capture, ref in zip(i['RX_IDENTITY'],i['RX_IDENTITY_TIME'],t['RX_TASK_CAPTURE'],
                                      t['RX_TASK_REFERENCE'],strict=True):
        if not (r['native_event']==r['sed_group']==r['group']<h['events'] and
                (not prefix or r['group']>prefix[-1]['event'])):
            raise ValueError('unbound task-to-identity reference')
        phase = _prefix_phase(r,stamp,capture,ref)
        prefix.append(dict(event=r['group'],reference=ref['sequence'],phase_us=phase))
    rows = [_descriptor_phase(row,mapped['startup'],wire['instant'],meta['group_ticks']) for row in native['rows']]
    in_group = sum(0<=p['phase_us']<meta['group_ticks']*125 for p in prefix)
    if not in_group<=scope['phase_in_group']<=scope['mapped']-len(prefix)+in_group:
        raise ValueError('contradictory prefix and lifetime phase counts')
    return dict(role=role,original_origin_pass=identity['observation_pass'],in_group=scope['phase_in_group'],
                mapped=scope['mapped'],nominal_receive_offset_us=0 if role else wire['first_max_time']*125,
                prefix=prefix,descriptors=rows)


def receive_phase(report, records):
    out = dict(replayed=False, boards={}, full_acceptance=False,
               scope='Signed local phase, WS63 GFSK only. First four recorded RX identities and sparse '
                     'descriptor rows can differ. No RF timestamp, MIC, calibrated delay or origin override.')
    try:
        if not report['capture_complete'] or not report['comparison']['checks']['maps']:
            raise ValueError('unbound map comparison')
        for sn in ('23121301','23121305'):
            if not report['inputs'][sn]['matched']:
                raise ValueError('unbound application')
            out['boards'][sn] = _receive_phase(records[sn],report['boards'][sn])
        out['replayed'] = True
    except INVALID as error:
        out['incomplete'] = type(error).__name__
    return out


def campaign(path, *, first=False, phase=False):
    root = Path(path)
    result = dict(scope='Offline WS63/WS63 opaque diagnostic only. '
        'Four independent callback CRCs per peer plus endpoint validation counts. TX return is not confirmation. '
        'No RF, MIC, clock, FangGe, M0-M5, performance or firmware deployment verdict.',
        observation_pass=False, strict_pass=False, full_acceptance=False, boards={}, inputs={})
    records = {}
    try:
        raw = (root/'campaign.json').read_bytes()
        campaign_hash = result['campaign_sha256'] = _sha(raw)
        meta = json.loads(raw)
        original = (root/'control-result.json').read_bytes()
        result['original_control_sha256'] = _sha(original)
        result['original_control_pass'] = json.loads(original)['pass']
        expected = meta['expected_boards']
        if set(expected) != {'23121301','23121305'}:
            raise ValueError('the recorded WS63 test pair is required')
        capture = _matches(meta, dict(gfsk2m_capture_version=1,reset_boundary_version=1,full_window_requested=True,
            termination_reason='observation_deadline')) and 'fault_injection' not in meta
        result['capture_complete'] = capture
        for sn,e in expected.items():
            data, provenance = campaign_boot_epoch(root/(sn+'.uart.bin'),root/'campaign.json',e['node']-1)
            if first or phase:
                records[sn] = data
            result['inputs'][sn] = provenance
            result['boards'][sn] = board(data,e)
            build = Path(e['build'])
            manifest = (build/'manifest.json').read_bytes()
            actual = json.loads(manifest)
            image = (build/'ws63-audio-sign.bin').read_bytes()
            image_hash = _sha(image)
            if 'pcm_gfsk2m_version' in e:
                installed_profile(actual,image)
            provenance['build_manifest_sha256'] = _sha(manifest)
            provenance['image_sha256'] = image_hash
            provenance['matched'] = (profile(actual,'control_node') and actual['control_node'] == e['node'] and
                actual.get('pcm_gfsk2m_ac1_version')==e.get('pcm_gfsk2m_ac1_version') and
                actual.get('pcm_gfsk2m_stop_journal_version')==e.get('pcm_gfsk2m_stop_journal_version') and
                ('pcm_gfsk2m_stop_journal_version' not in e or sn=='23121305') and
                image_hash == e['image_sha256'] == actual['files']['ws63-audio-sign.bin']['sha256'] and
                e.get('build_manifest_sha256') == _sha(manifest) and
                campaign_hash == provenance['campaign_sha256'] and not provenance['has_failure_or_exception'])
        comparison = result['comparison'] = pair(*result['boards'].values())
        result['observation_pass'] = capture and comparison['observation_pass'] and all(
            item['matched'] for item in result['inputs'].values())
        result['strict_pass'] = (result['observation_pass'] and comparison['all_submissions_consumed'] and
            comparison['tx_success'] and result['original_control_pass'] is True)
    except INVALID as error:
        result['incomplete'] = type(error).__name__
    finally:
        for one in result['boards'].values():
            one.pop('pcm_session',None)
    if phase:
        result['receive_phase'] = receive_phase(result,records)
    if first:
        result['first_native'] = native_first(result,records)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('campaign', type=Path)
    parser.add_argument('--first-native',action='store_true',help='also compare both first native PCM vectors')
    parser.add_argument('--receive-phase',action='store_true',help='also cross-check signed local phase against native and task records')
    args = parser.parse_args()
    review = campaign(args.campaign,first=args.first_native,phase=args.receive_phase)
    print(json.dumps(review, indent=2, sort_keys=True))
    ok = (review['strict_pass'] and (not args.receive_phase or review['receive_phase']['replayed']) and
          (not args.first_native or review['first_native']['matched']))
    raise SystemExit(0 if ok else 1)
