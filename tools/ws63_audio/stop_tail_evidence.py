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


def campaign(path):
    path=Path(path);meta=json.loads((path/'campaign.json').read_text());boards={}
    scope2=bool(meta['expected_boards']) and all(e.get('pcm_restart_experiment') is True for e in meta['expected_boards'].values())
    native=drain_campaign(path,stop_once=True,stop_scope_version=2 if scope2 else 1)
    for serial,expected in meta['expected_boards'].items():
        build=Path(expected['build'])/'manifest.json'
        manifest=json.loads(build.read_text())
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
        if restart:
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
