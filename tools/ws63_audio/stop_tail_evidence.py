#!/usr/bin/env python3
"""Read-only local STOP-tail accounting; not RF/PCM/M5 acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from pcm_session_evidence import pcm_boot_epoch
from secure_pcm_evidence import _row
from tx_drain_evidence import campaign as drain_campaign
from verify_evidence import verify

FIELDS=('version generation token policy phase eligible consumed cancel_before cancel_after expired result '
        'native_quiet associated clock_valid accepted_us deadline_us tx_retired_us tail_done_us consume_us '
        'consume_due_us tardiness_max_us completed_us restarted_us released_us irq')
FAILURE_FIELDS=('version result generation token seen overflow reason seq axis_seq period_us have_axis due_valid '
    'slot_state quality time_error_us epoch missed decision_us poll_us previous_sink_us axis_due_us frame_due_us '
    'arrival_us reference_us drain_deadline_us previous_consume_us irq')
HOST_FIELDS=('version generation token result captured_us entered_us enqueue_begin_us enqueue_end_us previous_exit_us '
    'stage_begin_us wait_begin_us wait_return_us post previous_post running stage stage_post wait_sequence irq')
TIMER_FIELDS=('version generation token result due_us armed_us fire_due_us fire_us timer_generation timer_token '
    'active armed fault fire_generation fire_token irq')


def stop_failure(data,*,tag='STOP_FAILURE',tail_tag='STOP_TAIL',require_host=False):
    """Actual first core decision only. Valid evidence can describe failed STOP.

    Completion-time Host/timer state is explicitly later: only interval/identity
    matches are reported, never IRQ/CPU causality or a guaranteed wake budget.
    Missing historical rows remain UNKNOWN; no policy/legacy result is waived.
    """
    q=_row(data,tag,FAILURE_FIELDS,'PCM');tail=_row(data,tail_tag,FIELDS,'PCM')
    host=_row(data,tag+'_HOST',HOST_FIELDS,'PCM');timer=_row(data,tag+'_TIMER',TIMER_FIELDS,'PCM')
    checks=dict(typed_record=False,stop_identity=False,counted_first=False,decision_consistent=False,
        host_timer_evidence=False)
    classification='UNKNOWN';same_post=False;matching_timer=False;parts={}
    if q and tail:
        checks['typed_record']=(set(q)==set(FAILURE_FIELDS.split())|{'scope'} and
            q['version']==1 and q['result']==q['irq']==0 and q['scope']=='first-core-stop-decision' and
            all(type(v) is int and 0<=v<2**64 for k,v in q.items() if k not in ('scope','result')) and
            all(q[k]<2**32 for k in 'generation token seen overflow period_us time_error_us epoch'.split()) and
            all(q[k]<65536 for k in ('seq','axis_seq')) and
            q['have_axis'] in (0,1) and q['due_valid'] in (0,1) and q['quality'] in (0,1))
        checks['stop_identity']=(q['generation']==tail['generation'] and q['token']==tail['token'] and
            0<q['generation'] and 0<q['token'])
        checks['counted_first']=(q['seen']<2**32-1 and q['overflow']==max(0,q['seen']-1) and
            q['seen']<=tail['eligible'] and q['seen']>=tail['expired'] and not q['overflow'])
        if not q['seen']:
            empty='reason seq axis_seq period_us have_axis due_valid slot_state quality time_error_us epoch missed decision_us poll_us previous_sink_us axis_due_us frame_due_us arrival_us reference_us drain_deadline_us previous_consume_us'.split()
            checks['decision_consistent']=all(q[k]==0 for k in empty) and tail['expired']==0 and tail['result']!=-8
            checks['host_timer_evidence']=not host and not timer and not data.count(('[AUDIOPCM] '+tag+'_HOST ').encode()) and not data.count(('[AUDIOPCM] '+tag+'_TIMER ').encode())
            if checks['decision_consistent']:classification='NO_RECORDED_LOCAL_TAIL_FAILURE'
        else:
            d=(q['seq']-q['axis_seq'])&65535;delta=d if d<32768 else d-65536
            projected=q['axis_due_us']+delta*q['period_us']
            axis_ok=(q['have_axis']==1 and q['period_us']>0 and delta!=-32768 and
                q['due_valid']==1 and 0<=projected<2**64 and q['frame_due_us']==projected)
            ordered=(tail['accepted_us']<=q['decision_us']<=tail['tail_done_us']<=tail['completed_us'] and
                0<q['poll_us']<=q['decision_us'] and q['drain_deadline_us']==tail['deadline_us'] and
                q['slot_state']==2 and q['previous_sink_us']<=q['decision_us'])
            reason_ok=False
            frame_expired=(q['decision_us']<q['arrival_us'] or q['decision_us']-q['arrival_us']>100000 or
                (q['quality']==1 and (q['reference_us']>q['decision_us'] or q['time_error_us']>100000 or
                    q['decision_us']-q['reference_us']>100000-q['time_error_us'])))
            if q['reason']==1:
                reason_ok=(axis_ok and q['decision_us']>=q['axis_due_us'] and
                    q['missed']==(q['decision_us']-q['axis_due_us'])//q['period_us'] and
                    delta<q['missed'] and tail['expired']>0)
                classification='LOCAL_PLAY_CURSOR_SKIPPED_FORMAL_TAIL'
            elif q['reason']==2:
                reason_ok=axis_ok and frame_expired and q['decision_us']>=q['frame_due_us'] and tail['expired']>0
                classification='LOCAL_FRAME_DEADLINE_REJECTED_TAIL'
            elif q['reason']==3:
                reason_ok=q['decision_us']>=q['drain_deadline_us'] and tail['cancel_after']>0
                classification='LOCAL_DRAIN_LIMIT_CANCELLED_TAIL'
            elif q['reason']==4:
                reason_ok=axis_ok and tail['consumed']>0 and (frame_expired or
                    q['decision_us']<q['frame_due_us'] or q['decision_us']>=q['drain_deadline_us'])
                classification='CONSUMED_TAIL_RETURNED_OUTSIDE_LOCAL_LIMIT'
            checks['decision_consistent']=ordered and reason_ok and tail['result']==-8
            def meta_ok(m,fields,scope):
                return bool(m and set(m)==set(fields.split())|{'scope'} and m['scope']==scope and
                    m['version']==1 and m['result']==m['irq']==0 and
                    (m['generation'],m['token'])==(q['generation'],q['token']) and
                    all(type(v) is int and 0<=v<(2**64 if k.endswith('_us') else 2**32)
                        for k,v in m.items() if k not in ('scope','result')))
            host_ok=meta_ok(host,HOST_FIELDS,'stop-completion-snapshot-not-decision')
            timer_ok=meta_ok(timer,TIMER_FIELDS,'stop-completion-last-timer-not-causal')
            checks['host_timer_evidence']=(host_ok and timer_ok) if require_host else True
            if host_ok:
                same_post=bool(host['running']==1 and host['post']>0 and
                    0<host['entered_us']<=q['poll_us']<=q['decision_us']<=host['captured_us'])
                if same_post:
                    parts=dict(host_entry_to_core_poll_us=q['poll_us']-host['entered_us'],
                        core_poll_to_decision_us=q['decision_us']-q['poll_us'],
                        previous_host_exit_to_entry_us=host['entered_us']-host['previous_exit_us']
                            if 0<host['previous_exit_us']<=host['entered_us'] else None)
            if timer_ok:
                matching_timer=bool(axis_ok and timer['fire_generation']==q['generation'] and
                    timer['fire_token']>0 and timer['fire_due_us']==q['axis_due_us'] and timer['fire_us']>0)
                if matching_timer and same_post and timer['fire_us']<=host['entered_us']:
                    parts['matched_fire_to_host_entry_us']=host['entered_us']-timer['fire_us']
    decision_proved=all(checks[k] for k in ('typed_record','stop_identity','decision_consistent'))
    if not decision_proved:classification='UNKNOWN'
    at_accept=None
    if decision_proved and q['seen'] and q['have_axis'] and q['due_valid']:
        at_accept=dict(version=1,accepted_minus_frame_due_us=tail['accepted_us']-q['frame_due_us'],
            first_decision_after_accept_us=q['decision_us']-tail['accepted_us'],
            cursor_already_expired=(tail['accepted_us']>=q['frame_due_us']+q['period_us']) if q['reason']==1 else None,
            scope='local axis at STOP acceptance; not a task/IRQ cause')
    return dict(version=1,checks=checks,record=q,tail=tail,host=host,timer=timer,first_decision_proved=decision_proved,
        at_stop_accept=at_accept,
        classification=classification,completion_snapshot_same_host_post=same_post,
        last_firing_matches_original_axis=matching_timer,local_wall_time_parts=parts,
        evidence_complete=all(checks.values()),stop_policy_pass=board(data,tag=tail_tag)['observation_pass'],
        root_cause='UNKNOWN: local branch is not a scheduler/IRQ or radio cause',full_acceptance=False)


def failure_observation(data,*,restart=False,require_host=False):
    last=stop_failure(data,require_host=require_host)
    if not restart:return dict(version=1,last=last,evidence_complete=last['evidence_complete'],full_acceptance=False)
    names=('CYCLE_STOP_TAIL','CYCLE_STOP_FAILURE','CYCLE_STOP_FAILURE_HOST','CYCLE_STOP_FAILURE_TIMER')
    rows={n:re.findall(rb'^\[AUDIOPCM\] '+n.encode()+rb' [^\r\n]+\r?$',data,re.M) for n in names}
    # Attach metadata by historical generation/token, never nearest timestamps.
    combined=[];matched_meta={n:0 for n in names[2:]}
    for i,line in enumerate(rows['CYCLE_STOP_FAILURE']):
        identity=_row(line,'CYCLE_STOP_FAILURE',FAILURE_FIELDS,'PCM')
        selected=[line]+rows['CYCLE_STOP_TAIL'][i:i+1]
        if identity:
            for tag,fields in ((names[2],HOST_FIELDS),(names[3],TIMER_FIELDS)):
                matching=[x for x in rows[tag] if (lambda m: m and
                    (m['generation'],m['token'])==(identity['generation'],identity['token']))(_row(x,tag,fields,'PCM'))]
                selected+=matching;matched_meta[tag]+=len(matching)
        combined.append(stop_failure(b'\n'.join(selected),tag='CYCLE_STOP_FAILURE',tail_tag='CYCLE_STOP_TAIL',require_host=require_host))
    complete=(len(combined)==len(rows['CYCLE_STOP_TAIL'])==2 and
        all(len(rows[n])==data.count(('[AUDIOPCM] '+n+' ').encode()) for n in names) and
        all(matched_meta[n]==len(rows[n]) for n in names[2:]) and
        all(c['evidence_complete'] for c in combined) and last['evidence_complete'] and
        combined[-1]['record']==last['record'])
    return dict(version=1,cycles=combined,last=last,evidence_complete=complete,full_acceptance=False)


def board(data,*,tag='STOP_TAIL',retained=False):
    q=_row(data,tag,FIELDS,'PCM')
    checks=dict(complete_versioned_record=False,tail_accounted=False,native_and_tail_finished=False,
                original_local_time_order=False,policy_result=False,release_observed=False)
    if q:
        checks['complete_versioned_record']=(set(q)==set(FIELDS.split())|{'scope'} and q['version']==1 and
            q['scope']=='core-last-stop-not-peer-or-air' and q['irq']==0 and q['clock_valid']==1 and
            all(type(q[k]) is int and 0<=q[k]<2**32 for k in
                'generation token eligible consumed cancel_before cancel_after expired'.split()) and
            all(0<=q[k]<2**64 for k in q if k.endswith('_us')) and
            0<q['generation']<2**32-2 and q['token']>0 and q['eligible']<=12)
        checks['tail_accounted']=(q['eligible']==q['consumed']+q['cancel_after']+q['expired'])
        checks['native_and_tail_finished']=(q['native_quiet']==1 and q['phase']==2 and
            q['completed_us']>=max(q['tail_done_us'],q['tx_retired_us'])>0)
        checks['original_local_time_order']=(0<q['accepted_us']<=q['tail_done_us']<=q['completed_us'] and
            q['accepted_us']<=q['tx_retired_us']<=q['completed_us'] and
            q['accepted_us']<q['deadline_us']<=q['accepted_us']+100000 and
            (not q['consumed'] or q['accepted_us']<=q['consume_us']<=q['tail_done_us']) and
            (not q['consumed'] or 0<q['consume_due_us']<=q['consume_us']) and
            (not q['consumed'] or q['tardiness_max_us']>=q['consume_us']-q['consume_due_us']))
        checks['policy_result']=((q['policy']==0 and q['result']==0 and q['consumed']==q['eligible'] and
            q['cancel_after']==q['expired']==0 and (not q['consumed'] or q['consume_us']<q['deadline_us'])) or
            (q['policy']==1 and q['result']==-9 and q['consumed']==q['expired']==0))
        checks['release_observed']=(q['associated']==0 and q['released_us']>=q['completed_us']>0 and
            (not q['restarted_us'] or q['completed_us']<=q['restarted_us']<=q['released_us']))
        if retained:
            checks['release_observed']=(q['associated']==1 and q['released_us']==0 and
                q['restarted_us']>=q['completed_us']>0)
    return dict(version=1,checks=checks,record=q,observation_pass=all(checks.values()),full_acceptance=False)


def cycle_tails(data,windows):
    """Two declared complete STOP windows. First retains path through START.

    The caller also verifies real service/native lifecycle, public generations,
    formal callback witnesses, source times and owned-copy ledgers. No RF gate
    is replaced by this receiver-local policy observation.
    """
    lines=re.findall(rb'^\[AUDIOPCM\] CYCLE_STOP_TAIL [^\r\n]+\r?$',data,re.M)
    rows=[board(line,tag='CYCLE_STOP_TAIL',retained=i==0) for i,line in enumerate(lines)]
    checks=dict(two_complete_rows=len(rows)==data.count(b'[AUDIOPCM] CYCLE_STOP_TAIL ')==len(windows)==2,
        tail_policies=all(r['observation_pass'] for r in rows),window_identity=False,
        retained_start=False,last_stop_matches=False)
    if checks['two_complete_rows'] and all(r['record'] for r in rows):
        a,z=(r['record'] for r in rows)
        checks['window_identity']=all(r['record']['generation']==w['generation'] and
            w['start_us']<=r['record']['accepted_us']<=r['record']['completed_us']<=w['end_us']
            for r,w in zip(rows,windows)) and 0<a['generation']<z['generation'] and a['token']<z['token']
        checks['retained_start']=(a['completed_us']<=a['restarted_us']<=windows[1]['start_us'] and
            a['restarted_us']>=windows[1].get('request_us',windows[1]['start_us']))
        checks['last_stop_matches']=board(data)['record']==z
    return dict(version=1,checks=checks,cycles=rows,observation_pass=all(checks.values()),full_acceptance=False)


def timed_tail_observation(data,expected,manifest):
    """Explicit new high-format contract; old baseline1s/320B checks unchanged.

    Reuse the actual typed native observer, including normal wire, independent
    CRCs, original time windows and new RXPD/copy custody. Never reinterpret a
    legacy capture that lacks the declared native row. This is NOT PCM quality.
    """
    from pcm_restart_evidence import timed_restart_observation,restart_observation
    required={'pcm_timed_restart_version':1,'pcm_cycle_time_version':2,'native_rx_custody_version':1,
        'pcm_receive_budget_version':1,'native_rx_drain_version':1}
    if any(type(q.get(k)) is not int or q[k]!=v for q in (expected,manifest) for k,v in required.items()):
        raise ValueError('typed matching timed1440B/custody1 STOP contract required')
    if (type(expected.get('node')) is not int or expected['node'] not in (1,2) or
        type(manifest.get('control_node')) is not int or manifest['control_node']!=expected['node'] or
        any(q.get(k) is not True for q in (expected,manifest) for k in
            ('pcm_session_audit','pcm_restart_experiment','pcm_secure_experiment','pcm_service_timing_experiment')) or
        expected.get('pcm_format')!=manifest.get('pcm_format')):
        raise ValueError('actual paired high PCM format/node required')
    timed=timed_restart_observation(data,expected['node'],manifest['pcm_format'],
        start_budget_version=manifest.get('pcm_start_budget_version',0),cold_control_version=manifest.get('pcm_cold_control_version',0),
        pending_start_version=manifest.get('pcm_pending_start_rx_version',0),start_hold_version=manifest.get('pcm_start_hold_version',0),
        start_hold_node=manifest.get('pcm_start_hold_node'),start_hold_us=manifest.get('pcm_start_hold_us',0),native_custody_version=1,cycle_reject_version=manifest.get('pcm_cycle_tx_reject_version',0))
    tails=cycle_tails(data,timed['timing']['records']['CYCLE_TIME']);end=timed['endpoint']
    child=timed['child_install'];parents=timed['records']['CYCLE_NATIVE']
    checks={'typed_normal_wire_and_owned_windows':timed['observation_pass'],
        'actual_format_callback_witnesses':timed['selected_pcm_witnesses'],
        'actual_child_installation':bool(child['observation_pass'] and len(parents)==2 and
            all(p['parent']==child['records']['child']['generation'] for p in parents)),
        'both_stop_tails':tails['observation_pass'],
        'formal_callbacks_without_content_duplicate_fault':bool(end and end['received']>0 and
            end['fault']==end['bad']==end['duplicate']==end['irq']==0),
        'explicit_native_custody':bool(timed['rx_balance'].get('native_custody') and
            timed['rx_balance']['native_custody']['observation_pass'])}
    return dict(version=3,scope='typed1440B STOP/START custody and tail observations, NOT PCM quality/E2E/M5',
        checks=checks,timing=timed['timing'],tails=tails,endpoint=end,typed_timed=timed,
        original_restart=restart_observation(data,expected['node']),observation_pass=all(checks.values()),full_acceptance=False)


def cancel_observation(data,node,tails,mode_version=1):
    """Explicit local policy exercise; does not reinterpret any missing mode."""
    if type(node) is not int or node not in (1,2):raise ValueError('typed endpoint node required')
    if type(mode_version) is not int or mode_version not in (1,2):raise ValueError('typed local CANCEL revision required')
    count='streams' if mode_version==2 else 'restart'
    fields=f'version node local_policy peer_policy {count} irq'
    q=_row(data,'STOP_CANCEL_SCOPE',fields,'PCM')
    wanted=1 if node==1 else 0
    checks=dict(explicit_scope=bool(q and set(q)==set(fields.split())|{'scope'} and
        q['version']==mode_version and q['node']==node and q['local_policy']==wanted and q['peer_policy']==q['irq']==0 and
        q[count]==(2 if mode_version==2 else 1) and q['scope']=='local-initiator-only'),
        actual_policy=False,nonempty_tail_exercised=False)
    records=[x['record'] for x in tails.get('cycles',[])]
    if len(records)==2 and all(records):
        checks['actual_policy']=all(x['policy']==wanted for x in records)
        checks['nonempty_tail_exercised']=all(x['eligible']>0 and
            (not wanted or x['cancel_after']==x['eligible'] and x['consumed']==x['expired']==0 and x['result']==-9)
            for x in records)
    return dict(version=1,checks=checks,record=q,observation_pass=all(checks.values()),full_acceptance=False)


def campaign(path):
    path=Path(path);meta=json.loads((path/'campaign.json').read_text());boards={}
    scope2=bool(meta['expected_boards']) and all(e.get('pcm_restart_experiment') is True for e in meta['expected_boards'].values())
    native=drain_campaign(path,stop_once=True,stop_scope_version=2 if scope2 else 1)
    for serial,expected in meta['expected_boards'].items():
        build=Path(expected['build'])/'manifest.json'
        manifest=json.loads(build.read_text())
        cancel=expected.get('pcm_stop_cancel_version',0)
        if (type(cancel) is not int or cancel not in (0,1,2) or
            type(manifest.get('pcm_stop_cancel_version',0)) is not int or
            manifest.get('pcm_stop_cancel_version',0)!=cancel):
            raise ValueError('typed matching local CANCEL mode required')
        if (not verify(build,'build')['pass'] or type(expected.get('pcm_stop_tail_version')) is not int or
            expected['pcm_stop_tail_version']!=1 or type(manifest.get('pcm_stop_tail_version')) is not int or
            manifest['pcm_stop_tail_version']!=1):
            raise ValueError('verified explicit STOP tail version1 build/capture required')
        raw=(path/(serial+'.uart.bin')).read_bytes()
        data,_=pcm_boot_epoch(raw[meta.get('reset_offsets',{}).get(serial,0):])
        if (hashlib.sha256(raw).hexdigest()!=native['inputs'][serial]['raw_sha256'] or
            hashlib.sha256(data).hexdigest()!=native['inputs'][serial]['selected_sha256']):
            raise ValueError('UART changed between native and public tail reviews')
        boards[serial]=board(data)
        restart=expected.get('pcm_restart_experiment',False)
        if type(restart) is not bool or manifest.get('pcm_restart_experiment',False) is not restart:
            raise ValueError('typed matching restart mode required')
        failure_version=expected.get('pcm_stop_failure_version',0)
        if (type(failure_version) is not int or failure_version not in (0,1) or
            type(manifest.get('pcm_stop_failure_version',0)) is not int or
            manifest.get('pcm_stop_failure_version',0)!=failure_version):
            raise ValueError('typed matching STOP failure revision required')
        if failure_version:
            failure=failure_observation(data,restart=restart,require_host=manifest.get('pcm_r1_failures_audit') is True)
            boards[serial]['failure_evidence']=failure
            boards[serial]['checks']['actual_stop_failure_evidence']=failure['evidence_complete']
            boards[serial]['observation_pass'] &= failure['evidence_complete']
        custody=expected.get('native_rx_custody_version',0)
        if (type(custody) is not int or custody not in (0,1) or
            type(manifest.get('native_rx_custody_version',0)) is not int or
            manifest.get('native_rx_custody_version',0)!=custody):
            raise ValueError('typed matching native RX custody revision required')
        if custody:
            from rx_custody_evidence import observe
            parent=_row(data,'SERVICE_CHANNEL_RETIRED','generation','CTRL')
            proof=observe(data,custody,parent['generation']) if parent else None
            boards[serial]['native_custody']=proof
            boards[serial]['checks']['native_descriptor_and_copy_retirement']=bool(proof and proof['observation_pass'])
            boards[serial]['observation_pass'] &= boards[serial]['checks']['native_descriptor_and_copy_retirement']
        if restart and expected.get('pcm_timed_restart_version')==1 and custody:
            boards[serial]['restart']=timed_tail_observation(data,expected,manifest)
            boards[serial]['observation_pass'] &= boards[serial]['restart']['observation_pass']
        elif restart:
            from pcm_restart_evidence import cycle_time_observation,restart_observation,cycle_sample_observation
            if (type(expected.get('pcm_cycle_time_version')) is not int or type(manifest.get('pcm_cycle_time_version')) is not int or
                expected['pcm_cycle_time_version']!=2 or manifest['pcm_cycle_time_version']!=2):
                raise ValueError('explicit cycle-time version2 required')
            timing=cycle_time_observation(data,2,semantics_version=2)
            legacy=restart_observation(data,expected['node'])
            witnesses=cycle_sample_observation(data,expected['node'],timing['records']['CYCLE_TIME'])
            tails=cycle_tails(data,timing['records']['CYCLE_TIME'])
            required=('advertised','rows','sample_rows','lifecycle','no_fault','generations','time_bounds',
                'retirement','emission','wire_restarts','response_before_start','stop_responses','one_native_lifecycle')
            checks={k:legacy['checks'].get(k) is True for k in required}
            end=_row(data,'END','node fault submitted received bad duplicate sent tx_error consumed irq','PCM')
            checks['formal_callbacks']=bool(end and end['node']==expected['node'] and
                end['fault']==end['bad']==end['duplicate']==end['irq']==0 and
                len(legacy['cycles'])==2 and all(r['delta']['received']>0 and not r['bad'] and not r['duplicate']
                    for r in legacy['cycles']) and end['received']==legacy['cycles'][-1]['received'] and
                end['consumed']==legacy['cycles'][-1]['consumed'] and end['sent']+end['tx_error']==end['submitted'])
            checks['two_owned_time_windows']=timing['observation_pass']
            checks['both_stop_tails']=tails['observation_pass']
            checks['callback_witnesses_v2']=witnesses['observation_pass']
            baseline=expected.get('pcm_baseline_journal_version',0)
            if (type(baseline) is not int or baseline not in (0,1) or
                type(manifest.get('pcm_baseline_journal_version',0)) is not int or
                manifest.get('pcm_baseline_journal_version',0)!=baseline):
                raise ValueError('typed matching baseline journal mode required')
            journal=None
            if baseline:
                if (expected.get('pcm_cold_control_version',0)!=0 or manifest.get('pcm_cold_control_version',0)!=0 or
                    type(expected.get('pcm_retired_report_version')) is not int or
                    expected['pcm_retired_report_version'] not in (2,3) or
                    type(manifest.get('pcm_retired_report_version')) is not int or
                    manifest['pcm_retired_report_version']!=expected['pcm_retired_report_version']):
                    raise ValueError('baseline journal requires typed matching parent-retired output2/3; old2 retains its original failure')
                from control_journal_evidence import control_journal_observation
                journal=control_journal_observation(data,timing['records']['CYCLE_TIME'],[],version=2,baseline=True)
                checks['baseline_control_journal']=journal['observation_pass']
            boards[serial]['restart']=dict(version=2,checks=checks,timing=timing,tails=tails,endpoint=end,witnesses=witnesses,
                original_restart=legacy,observation_pass=all(checks.values()),full_acceptance=False)
            if journal is not None:boards[serial]['restart']['control_journal']=journal
            boards[serial]['observation_pass'] &= boards[serial]['restart']['observation_pass']
        elif b'[AUDIOPCM] CYCLE_STOP_TAIL ' in data:
            raise ValueError('unexpected cycle tail records in single-stream capture')
        if cancel:
            if not restart:raise ValueError('CANCEL mode requires two actual stream windows')
            proof=cancel_observation(data,expected['node'],boards[serial]['restart']['tails'],cancel)
            boards[serial]['cancel_mode']=proof
            boards[serial]['checks']['explicit_local_stop_policy']=proof['observation_pass']
            boards[serial]['observation_pass'] &= proof['observation_pass']
        elif b'[AUDIOPCM] STOP_CANCEL_SCOPE ' in data:
            raise ValueError('undeclared local CANCEL scope')
    return dict(scope=__doc__,source=str(path.resolve()),native=native,boards=boards,
        original_control_pass=native['original_control_pass'],
        observation_pass=len(boards)==2 and native['observation_pass'] and all(q['observation_pass'] for q in boards.values()),
        full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('campaign',type=Path);a=p.parse_args()
    try:result=campaign(a.campaign)
    except (OSError,ValueError,KeyError,TypeError) as error:
        result=dict(observation_pass=False,error=str(error),full_acceptance=False)
    print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
