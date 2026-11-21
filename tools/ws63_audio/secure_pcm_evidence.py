#!/usr/bin/env python3
"""Offline child-install/wrong-key observations; never changes control-result or certifies M4."""
import argparse
import hashlib
import json
from pathlib import Path
import re


def _row(data,tag,fields,subsystem=None):
    if subsystem not in (None,'PCM','CTRL'):
        raise ValueError('subsystem must be PCM or CTRL')
    marker=tag.encode()+b' '
    prefix=rb'\[AUDIO'+(b'(?:PCM|CTRL)' if subsystem is None else subsystem.encode())+rb'\] '
    lines=re.findall(rb'^'+prefix+re.escape(marker)+rb'([^\r\n]+)\r?$',data,re.M)
    if len(lines)!=1 or len(re.findall(prefix+re.escape(marker),data))!=1:return None
    pairs=re.findall(rb'(\w+)=([^\s]+)',lines[0]);r={}
    for k,v in pairs:
        key=k.decode()
        if key in r:return None
        r[key]=int(v) if re.fullmatch(rb'-?\d+',v) else v.decode('ascii','replace')
    return r if all(type(r.get(k)) is int for k in fields.split()) else None


def child_install_observation(data,role):
    """One normal child lifetime. Bits/install checks are not air/MIC proof."""
    if type(role) is not int or role not in (0,1):raise ValueError('role must be G0/T1')
    c=_row(data,'CHILD_CRYPTO_RETIRED','result generation epoch id acb iob role attempted installed retired parent_protection child_protection counters_zero install_result task_checks isr_checks live_failures first_live_failure saturated irq')
    a=_row(data,'PARENT_AUTH_CONFIRMED','generation acb auth encrypted protection irq')
    m=_row(data,'PARENT_MATERIAL_READY','generation acb algorithm key_seen iv_seen sealed irq')
    p=_row(data,'PARENT_MATERIAL_RETIRED','generation fault cleared irq')
    end=_row(data,'PARENT_AUTH_RETIRED','generation fault notification_error irq')
    checks={
        'complete_single_records':all(r is not None for r in (c,a,m,p,end)),
        'one_child_lifetime':bool(c and c['result']==c['install_result']==c['irq']==0 and
            c['attempted']==c['installed']==c['retired']==1 and c['role']==role and
            0<c['epoch']<2**32 and 0<c['id']<=0xffffff and 0<=c['acb']<65535 and
            0<=c['iob']<65535 and c['acb']!=c['iob']),
        'protected_installation':bool(c and c['parent_protection']==c['child_protection']==0xf00 and c['counters_zero']==1),
        'task_and_isr_guards_exercised':bool(c and 0<c['task_checks']<2**32 and 0<c['isr_checks']<2**32 and
            c['live_failures']==c['first_live_failure']==c['saturated']==0),
        'normal_parent_material':bool(a and m and a['auth']==a['encrypted']==1 and a['protection']==0xf00 and
            m['algorithm'] in (0,1) and m['key_seen']==m['iv_seen']==m['sealed']==1 and a['irq']==m['irq']==0),
        'retired_without_normalizing_fault':bool(p and end and p['cleared']==1 and
            p['fault']==p['irq']==end['fault']==end['notification_error']==end['irq']==0),
    }
    checks['same_parent']=bool(c and 0<c['generation']<2**32 and all(r and r['generation']==c['generation'] for r in (a,m,p,end)) and
                               a['acb']==m['acb']==c['acb'])
    tags=(b'PARENT_MATERIAL_READY ',b'PARENT_AUTH_CONFIRMED ',b'CHILD_CRYPTO_RETIRED ',b'PARENT_MATERIAL_RETIRED ',b'PARENT_AUTH_RETIRED ')
    positions=[data.find(t) for t in tags]
    checks['ordered_retirement']=all(n>=0 for n in positions) and positions==sorted(set(positions))
    return {'scope':'normal child installation/readback, live guard calls and resource retirement only; NOT air cipher/MIC, packet count, formal PCM delivery, secure reuse or M4 acceptance',
            'role':role,'checks':checks,'observation_pass':all(checks.values()),'full_acceptance':False,
            'records':{'child':c,'auth':a,'material':m,'private':p,'retired':end}}

def wrong_key_observation(data,role,target_role):
    if any(type(v) is not int or v not in (0,1) for v in (role,target_role)):
        raise ValueError('roles must be G0/T1')
    def row(tag,fields):return _row(data,tag,fields)
    fault=row('PCM_KEY_FAULT_SCOPE','target_role installs child_only experiment irq')
    auth=row('PARENT_AUTH_CONFIRMED','auth encrypted protection')
    end=row('END','node submitted received bad duplicate consumed zero irq')
    tx=row('TX_LEDGER','valid submitted programmed returned cancelled expired collected free queued inflight done irq')
    rx=row('RX_NATIVE','descriptors errors queued delivered released used overflow invalid stale error_or')
    retired=row('SERVICE_CHANNEL_RETIRED','native tx rx associated queued inflight rx_used txpd buffers term_failed term_ack term_rx irq')
    private=row('PARENT_MATERIAL_RETIRED','cleared fault irq')
    checks={
        'explicit_role_injection':bool(fault and fault['target_role']==target_role and fault['installs']==int(role==target_role) and fault['child_only']==fault['experiment']==1 and fault['irq']==0),
        'authenticated_parent':bool(auth and auth['auth']==auth['encrypted']==1 and auth['protection']==0xf00),
        'actual_tx_attempts':bool(tx and tx['valid']==1 and tx['programmed']>0),
        'native_rx_errors_observed':bool(rx and rx['descriptors']>0 and rx['errors']>0 and rx['error_or']>0),
        'no_formal_payload_delivery':bool(end and end['received']==end['bad']==end['duplicate']==end['consumed']==0 and end['irq']==0),
        'no_native_payload_delivery':bool(rx and rx['queued']==rx['delivered']==rx['released']==rx['used']==rx['overflow']==rx['invalid']==rx['stale']==0),
        'credits_reconciled':bool(tx and tx['submitted']==tx['collected'] and tx['returned']==tx['programmed'] and tx['free']==2 and tx['queued']==tx['inflight']==tx['done']==0 and tx['irq']==0),
        'native_resources_retired':bool(retired and all(retired[k]==0 for k in 'native tx rx associated queued inflight rx_used txpd buffers term_failed irq'.split()) and retired['term_ack']+retired['term_rx']>0),
        'private_material_retired':bool(private and private['cleared']==1 and private['fault']==private['irq']==0),
    }
    return {'scope':'wrong-child-key rejection observation only; not MIC-bit attribution, isolated MIC corruption, full security, recovery or M0-M5 acceptance',
            'role':role,'target_role':target_role,'checks':checks,'observation_pass':all(checks.values()),
            'records':{'fault':fault,'auth':auth,'end':end,'tx':tx,'rx':rx,'retired':retired,'private':private},
            'full_acceptance':False}


def wrong_key_fault_exit_observation(data,role,target_role):
    """Separate fault-exit contract; preserve the original normal-exit verdict."""
    normal=wrong_key_observation(data,role,target_role)
    def row(tag,fields):return _row(data,tag,fields)
    retired=row('SERVICE_CHANNEL_FAULT_RETIRED','generation epoch fault native_fault owner_fault state native_retired native tx rx associated queued inflight rx_used txpd buffers tx_queued tx_inflight tx_done parent_alive irq')
    control=row('FAULT_CONTROL_RETIRED','generation irq')
    pools=row('REARM_POOLS','parent tx_used rx_used credits native_rx txpd buffers queued inflight completed irq')
    rearm=row('REARM_RETIRED','session parent fault tx_used rx_used credits core_generation irq')
    private=normal['records']['private'];auth=normal['records']['auth'];tx=normal['records']['tx']
    end=row('END','node fault received bad duplicate consumed irq')
    checks={k:v for k,v in normal['checks'].items() if k not in ('native_resources_retired','private_material_retired')}
    checks.update({
        'fault_identity_preserved':bool(retired and retired['state']==6 and retired['epoch']>0 and retired['native_retired']==1 and min(retired[k] for k in ('fault','native_fault','owner_fault'))<0 and end and end.get('fault',0)<0 and end['node']==role+1),
        'actual_native_resources_zero':bool(retired and all(retired[k]==0 for k in 'native tx rx associated queued inflight rx_used txpd buffers tx_queued tx_inflight tx_done parent_alive irq'.split())),
        'control_fault_retired':bool(control and control.get('state')=='faulted' and control['irq']==0),
        'public_and_native_pools_zero':bool(pools and pools['credits']==2 and all(pools[k]==0 for k in 'tx_used rx_used native_rx txpd buffers queued inflight completed irq'.split())),
        'endpoint_parked':bool(rearm and rearm['fault']<0 and rearm['session']>0 and rearm['core_generation']>rearm['session'] and rearm['tx_used']==rearm['rx_used']==rearm['irq']==0 and rearm['credits']==2 and rearm.get('state')=='parked'),
        'private_copy_cleared_after_fault':bool(private and private['cleared']==1 and private['fault']<0 and private['irq']==0),
    })
    generation=retired['generation'] if retired else 0
    checks['same_parent_generation']=bool(generation>0 and all(r and type(r.get(k)) is int and r[k]==generation for r,k in ((auth,'generation'),(tx,'generation'),(control,'generation'),(pools,'parent'),(rearm,'parent'),(private,'generation'))))
    tags=(b'SERVICE_CHANNEL_FAULT_RETIRED ',b'FAULT_CONTROL_RETIRED ',b'REARM_POOLS ',b'REARM_RETIRED ')
    positions=[data.find(t) for t in tags]
    checks['retirement_before_rearm']=all(p>=0 for p in positions) and positions==sorted(set(positions))
    return {'scope':'wrong-child-key rejection followed by proven fault retirement; not normal session success, automatic recovery, full SM retirement or M4 acceptance',
            'contract':'fault-exit-v1','role':role,'target_role':target_role,'checks':checks,
            'observation_pass':all(checks.values()),'full_acceptance':False,
            'normal_exit_observation_pass':normal['observation_pass'],
            'records':{**normal['records'],'fault_retired':retired,'control':control,'pools':pools,'rearm':rearm}}


def fault_source_observation(data,expected_period_us=None):
    """Frozen local generation times only, never observed-window or E2E time."""
    fields=('version parent session generation period_us fault generated first_index last_index first_us last_us '
        'stop_observed_us stop_kind clock_errors captured_us emitted_us slot capacity dropped irq')
    q=_row(data,'FAULT_SOURCE_RUN',fields,'PCM')
    capture=_row(data,'RETIRED_REPORT_CAPTURE','session parent captured_us stored held dropped irq','PCM')
    rearm=_row(data,'REARM_RETIRED','session parent fault core_generation tx_used rx_used credits irq','PCM')
    parent=_row(data,'PARENT_AUTH_RETIRED','generation fault notification_error irq','CTRL')
    end=_row(data,'END','node fault submitted irq','PCM')
    checks=dict(typed_complete=False,bounded_record=False,same_retired_owner=False,
        source_counts=False,local_clock_order=False,after_safe_retirement=False)
    if q and capture and rearm and parent and end:
        checks['typed_complete']=(set(q)==set(fields.split())|{'scope'} and q['version']==1 and
            q['scope']=='frozen-local-generation-completion-not-observation-window' and
            all(0<=q[k]<2**32 for k in ('parent','session','generation','period_us','generated','first_index','last_index',
                'stop_kind','clock_errors','slot','capacity','dropped','irq')) and
            all(0<=q[k]<2**64 for k in ('first_us','last_us','stop_observed_us','captured_us','emitted_us')))
        checks['bounded_record']=(q['capacity'] in (1,2) and 0<=q['slot']<capture['held']<=q['capacity'] and
            q['dropped']==capture['dropped']==0 and capture['stored']==1)
        checks['same_retired_owner']=(0<q['parent']==capture['parent']==rearm['parent']==parent['generation']<2**32 and
            0<q['session']==capture['session']==rearm['session'] and q['fault']==rearm['fault']==end['fault']<0 and
            q['captured_us']==capture['captured_us'] and rearm.get('state')=='parked' and
            rearm['credits']==2 and rearm['tx_used']==rearm['rx_used']==rearm['irq']==parent['irq']==end['irq']==0 and
            parent['fault']<0 and parent['notification_error']==0)
        count=q['generated']
        checks['source_counts']=(count>=end['submitted']>=0 and
            (0<q['generation']<rearm['core_generation'] and q['first_index']<=q['last_index'] and
                q['last_index']-q['first_index']+1>=count if count else
                q['generation']<rearm['core_generation'] and q['first_index']==q['last_index']==q['first_us']==q['last_us']==0))
        checks['local_clock_order']=(q['period_us']>0 and (expected_period_us is None or
            type(expected_period_us) is int and q['period_us']==expected_period_us) and
            q['clock_errors']==q['irq']==0 and 1<=q['stop_kind']<=5 and
            0<q['stop_observed_us']<=q['captured_us']<=q['emitted_us'] and
            (0<q['first_us']<=q['last_us']<=q['stop_observed_us'] if count else True))
        tags=(b'RETIRED_REPORT_CAPTURE ',b'REARM_RETIRED ',b'PARENT_AUTH_RETIRED ',b'FAULT_SOURCE_RUN ')
        positions=[data.find(t) for t in tags]
        checks['after_safe_retirement']=all(n>=0 for n in positions) and positions==sorted(set(positions))
    passed=all(checks.values());exercised=bool(q and q['generated'])
    return dict(scope='local post-generator first/last completion and first observed close; not source CPU, nominal run, radio/E2E or full acceptance',
        record=q,checks=checks,observation_pass=passed,source_exercised=exercised,
        completion_span_us=q['last_us']-q['first_us'] if passed and exercised else None,
        first_completion_to_close_us=q['stop_observed_us']-q['first_us'] if passed and exercised else None,
        status='OBSERVED_LOCAL_SOURCE_TIMES' if passed and exercised else 'NOT_EXERCISED' if passed else 'FAIL_OR_MISSING',
        calibrated_e2e_proved=False,full_acceptance=False)


def fault_stream_observation(data,expected_period_us=None):
    """Versioned per-stream history; do not change the historical v1 verdict.

    Existing endpoint cumulative counters are differenced at completed STOP
    boundaries. The final partial stream is frozen before rearm clears cycles.
    Callback CRC values are metadata here, not independently validated content.
    """
    legacy=fault_source_observation(data,expected_period_us)
    checks={k:v for k,v in legacy['checks'].items() if k!='source_counts'}
    checks.update(history_complete=False,source_counts=False,callback_metadata=False)
    result=dict(contract='fault-stream-history-v1',legacy_source_observation_pass=legacy['observation_pass'],
        legacy=legacy,checks=checks,full_acceptance=False,automatic_recovery_proven=False,
        calibrated_e2e_proved=False,callback_content_CRC_verified=False)
    try:
        def rows(tag,fields,scope=None,crc=False):
            marker=b'[AUDIOPCM] '+tag.encode()+b' '
            lines=re.findall(rb'^'+re.escape(marker)+rb'[^\r\n]+\r?\n',data,re.M)
            if len(lines)!=data.count(marker):raise ValueError('truncated or malformed '+tag)
            out=[]
            for line in lines:
                q=_row(line,tag,fields,'PCM')
                keys=set(fields.split())|({'scope'} if scope else set())|({'crc'} if crc else set())
                if not q or set(q)!=keys:raise ValueError('typed exact fields required for '+tag)
                if crc:
                    match=re.search(rb' crc=([0-9a-f]{8}) ',line)
                    if not match:raise ValueError('exact CRC metadata required')
                    q['crc']=int(match[1],16)
                for k in fields.split():
                    if not 0<=q[k]<(2**64 if k.endswith('_us') else 2**32):
                        raise ValueError('out of range '+tag+'.'+k)
                if q['version']!=1 or q['irq'] or scope and q['scope']!=scope:
                    raise ValueError('version/context/scope mismatch in '+tag)
                out.append(q)
            return out
        scopes=rows('FAULT_STREAM_SCOPE','version parent session rows completed capacity overflow invalid captured_us emitted_us irq',
            'frozen-existing-cycles-before-rearm')
        streams=rows('FAULT_STREAM_RUN','version parent session index generation completed period_us bytes request_us start_us end_us generated first_index last_index first_us last_us stop_observed_us stop_kind clock_errors submitted_total received_total consumed_total zero_total rejected_total skipped_total samples irq',
            'endpoint-cumulative-at-stream-boundary')
        callbacks=rows('FAULT_STREAM_CALLBACK','version parent session index slot generation seq frame bytes capture_us irq',crc=True)
        if len(scopes)!=1:raise ValueError('one frozen stream scope required')
        h=scopes[0];q=legacy['record'];end=_row(data,'END','submitted received consumed zero rejected skipped irq','PCM')
        if not q or not end:raise ValueError('original current source and lifetime END required')
        if (h['capacity'] not in (2,3) or not 1<=h['rows']==len(streams)<=h['capacity'] or
            h['overflow'] or h['invalid'] or h['parent']!=q['parent'] or h['session']!=q['session'] or
            h['captured_us']!=q['captured_us'] or h['emitted_us']!=q['emitted_us']):
            raise ValueError('complete bounded same-owner snapshot required')
        previous=None;deltas=[];totals={k:0 for k in ('submitted','received','consumed','zero','rejected','skipped')}
        for i,s in enumerate(streams):
            if (s['index']!=i or s['parent']!=h['parent'] or s['session']!=h['session'] or not s['generation'] or
                s['completed'] not in (0,1) or s['completed']!=(1 if i<h['completed'] else 0) or
                not 0<s['period_us'] or expected_period_us is not None and s['period_us']!=expected_period_us or
                s['bytes']!=320 or not 0<s['request_us']<=s['start_us']<=s['end_us']<=h['captured_us'] or
                s['clock_errors'] or not 1<=s['stop_kind']<=5 or s['samples']>4 or
                not s['start_us']<=s['stop_observed_us']<=s['end_us'] or
                previous and (s['generation']<=previous['generation'] or s['request_us']<previous['end_us'])):
                raise ValueError('ordered valid stream boundaries required')
            n=s['generated']
            if n:
                if (s['last_index']<s['first_index'] or s['last_index']-s['first_index']+1<n or
                    not s['start_us']<=s['first_us']<=s['last_us']<=s['stop_observed_us']):
                    raise ValueError('actual source completion extent required')
            elif any(s[k] for k in ('first_index','last_index','first_us','last_us')):
                raise ValueError('empty source cannot claim a duration')
            delta={k:s[k+'_total']-totals[k] for k in totals}
            if any(v<0 for v in delta.values()) or delta['submitted']>n:
                raise ValueError('per-stream source/cumulative accounting mismatch')
            deltas.append(dict(index=i,generation=s['generation'],**delta,
                source_completion_span_us=s['last_us']-s['first_us'] if n else None))
            totals={k:s[k+'_total'] for k in totals};previous=s
        if h['completed'] not in (len(streams)-1,len(streams)) or any(totals[k]!=end[k] for k in totals):
            raise ValueError('all endpoint counts must be covered through the frozen END')
        last=streams[-1]
        if any(last[k]!=q[k] for k in ('generation','period_us','generated','first_index','last_index','first_us','last_us','stop_observed_us','stop_kind','clock_errors')):
            raise ValueError('last stream must equal the unchanged legacy source record')
        checks['source_counts']=True
        if len(callbacks)!=sum(s['samples'] for s in streams):raise ValueError('missing or extra callback metadata')
        at=0
        for s,d in zip(streams,deltas):
            if s['samples']>d['received']:raise ValueError('sample count exceeds formal callback count')
            for slot in range(s['samples']):
                c=callbacks[at];at+=1
                if (c['index']!=s['index'] or c['slot']!=slot or c['parent']!=h['parent'] or c['session']!=h['session'] or
                    c['generation']!=s['generation'] or c['bytes']!=s['bytes'] or c['seq']>=65536 or
                    not s['request_us']<=c['capture_us']<=s['end_us']):
                    raise ValueError('same-generation formal callback extent required')
        checks['callback_metadata']=True
        tags=(b'FAULT_SOURCE_RUN ',b'FAULT_STREAM_SCOPE ',b'FAULT_STREAM_RUN ')
        positions=[data.find(b'[AUDIOPCM] '+t) for t in tags]
        if positions!=sorted(set(positions)) or any(n<0 for n in positions):
            raise ValueError('history must follow original safe-retirement source export')
        checks['history_complete']=True
        return dict(result,observation_pass=all(checks.values()),scope_record=h,streams=streams,
            callback_metadata=callbacks,stream_deltas=deltas,
            scope='frozen local source extents and endpoint cumulative STOP/fault boundaries; not RF/quality, source CPU, per-ticket native mapping or E2E')
    except (ValueError,TypeError,KeyError,IndexError) as error:
        return dict(result,observation_pass=False,error=str(error))


def campaign_boot_epoch(uart, campaign, role, *, entry='pcm'):
    """Recorded reset/unique boot only; failure flag is NOT protocol acceptance."""
    from pcm_session_evidence import pcm_boot_epoch
    uart=Path(uart).resolve();campaign=Path(campaign).resolve()
    if type(role) is not int or role not in (0,1):raise ValueError('role must be G0/T1')
    if uart.parent!=campaign.parent or not uart.name.endswith('.uart.bin'):
        raise ValueError('UART must be the campaign serial file')
    serial=uart.name.removesuffix('.uart.bin')
    manifest=json.loads(campaign.read_text())
    expected=manifest.get('expected_boards',{}).get(serial,{})
    if entry not in ('pcm','peer-discovery'):raise ValueError('unknown capture entry')
    if expected.get('node')!=role+1:
        raise ValueError('campaign PCM node/role mismatch')
    if entry=='pcm' and (not expected.get('pcm_session_audit') or expected.get('peer_discovery_only') is True):
        raise ValueError('campaign PCM node/role mismatch')
    if entry=='peer-discovery' and (type(expected.get('peer_discovery_version')) is not int or
        expected['peer_discovery_version']!=1 or expected.get('peer_discovery_only') is not True or
        expected.get('pcm_session_audit') is not False or manifest.get('reset_boundary_version')!=1):
        raise ValueError('explicit peer-only entry and held-reset proof required')
    raw=uart.read_bytes();offset=manifest.get('reset_offsets',{}).get(serial)
    if type(offset) is not int or not 0<=offset<len(raw):raise ValueError('invalid reset offset')
    revision=manifest.get('reset_boundary_version',0)
    if type(revision) is not int or revision not in (0,1):raise ValueError('invalid reset boundary version')
    if revision:
        boundary=manifest.get('reset_boundaries',{}).get(serial,{})
        events=[e for e in manifest.get('reset_events',[]) if e.get('serial')==serial]
        try:log=(campaign.parent/(serial+'.reset.log')).read_bytes()
        except OSError as error:raise ValueError('missing held-reset command log') from error
        if (type(boundary.get('version')) is not int or boundary.get('version')!=1 or
            type(boundary.get('offset')) is not int or boundary.get('offset')!=offset or
            boundary.get('uart_offsets',{}).get(serial)!=offset or len(events)!=1 or events[0].get('exit')!=0 or
            type(boundary.get('held_observed_s')) not in (int,float) or type(boundary.get('quiet_observed_s')) not in (int,float) or
            not 0.5<=boundary['held_observed_s']<2.5 or not 0.2<=boundary['quiet_observed_s']<=boundary['held_observed_s'] or
            log.count(b'CAPTURE_RESET_ASSERTED')!=1 or log.count(b'CAPTURE_RESET_RELEASED')!=1 or
            log.find(b'CAPTURE_RESET_ASSERTED')>=log.find(b'CAPTURE_RESET_RELEASED')):
            raise ValueError('unverified held-reset UART boundary')
    reset=raw[offset:];data,start=pcm_boot_epoch(reset)
    if start is None:raise ValueError('one PCM/control boot required after reset')
    marker=f'[AUDIOCTRL] BOOT ws63-audio-control-node-{role+1} '.encode()
    if marker not in data:raise ValueError('actual control node mismatch')
    return data,{'serial':serial,'reset_offset':offset,'pcm_epoch_offset':offset+start,
        'uart_sha256':hashlib.sha256(raw).hexdigest(),
        'campaign_sha256':hashlib.sha256(campaign.read_bytes()).hexdigest(),
        'selected_sha256':hashlib.sha256(data).hexdigest(),
        'scope':'explicit recorded reset and unique boot; original UART/results preserved',
        'has_failure_or_exception':any(tag in reset for tag in (b'[AUDIOCTRL] FAIL',b'APP|exception:',b'SP error!'))}


def campaign_child_epoch(uart,campaign,role):
    """Strict successful-lifetime selection; preserve the existing rejection."""
    data,provenance=campaign_boot_epoch(uart,campaign,role)
    if provenance.pop('has_failure_or_exception'):
        raise ValueError('failure/exception in reset window')
    return data,provenance


def campaign_fault_epoch(uart,campaign,role,target_role):
    """Explicit wrong-child-key fault boot; FAIL stays visible, exceptions fail.

    Select only the recorded reset/unique boot. This does not reinterpret the
    existing normal or fault-exit predicates, nor accept a generic failed run.
    """
    from verify_evidence import verify
    if type(target_role) is not int or target_role not in (0,1):raise ValueError('target must be G0/T1')
    data,provenance=campaign_boot_epoch(uart,campaign,role)
    metadata=json.loads(Path(campaign).read_text());expected=metadata['expected_boards'][provenance['serial']]
    build=Path(expected['build']);manifest=build/'manifest.json';m=json.loads(manifest.read_text())
    source_versions=[q.get('pcm_fault_source_version',0) for q in (expected,m)]
    if any(type(v) is not int or v not in (0,1) for v in source_versions) or len(set(source_versions))!=1:
        raise ValueError('matching typed fault-source metadata revision required')
    source_periods=[q.get('pcm_period_us') for q in (expected,m)]
    if source_versions[0] and (any(type(v) is not int or v<=0 for v in source_periods) or len(set(source_periods))!=1):
        raise ValueError('matching actual source period required')
    if (not verify(manifest,'build')['pass'] or type(m.get('control_node')) is not int or m['control_node']!=role+1 or
        any(type(q.get('pcm_wrong_key_role')) is not int or q['pcm_wrong_key_role']!=target_role or
            q.get('pcm_secure_experiment') is not True for q in (expected,m)) or
        expected.get('image_sha256')!=m['files']['ws63-audio-sign.bin']['sha256']):
        raise ValueError('verified matching wrong-child-key build and capture required')
    reset=Path(uart).read_bytes()[provenance['reset_offset']:]
    provenance.update(selection_contract='wrong-child-key-fault-reset-v1',target_role=target_role,
        fault_source_version=source_versions[0],
        fault_source_period_us=source_periods[0] if source_versions[0] else None,
        build_manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),
        reset_window_exception_absent=not any(t in reset for t in (b'APP|exception:',b'SP error!')))
    return data,provenance


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('uart',type=Path)
    p.add_argument('--fault-exit',action='store_true',help='separate strict fault retirement contract; keeps normal-exit verdict')
    p.add_argument('--child-install',action='store_true',help='normal child installation/guard/retirement observation only')
    p.add_argument('--campaign',type=Path,help='child-install or explicit wrong-key fault-exit: verify build and recorded reset/unique boot')
    p.add_argument('--role',type=int,choices=(0,1),required=True)
    p.add_argument('--target-role',type=int,choices=(0,1));a=p.parse_args()
    if a.child_install and (a.fault_exit or a.target_role is not None):p.error('child-install excludes wrong-key options')
    if not a.child_install and a.target_role is None:p.error('wrong-key observation requires --target-role')
    if a.campaign and not (a.child_install or a.fault_exit):p.error('campaign selection requires child-install or explicit fault-exit')
    provenance=None
    try:
        if a.campaign:
            data,provenance=(campaign_child_epoch(a.uart,a.campaign,a.role) if a.child_install else
                campaign_fault_epoch(a.uart,a.campaign,a.role,a.target_role))
        else:data=a.uart.read_bytes()
    except (OSError,ValueError) as error:p.error(str(error))
    result=child_install_observation(data,a.role) if a.child_install else (wrong_key_fault_exit_observation if a.fault_exit else wrong_key_observation)(data,a.role,a.target_role)
    if provenance:
        result['selection']=provenance
        if a.fault_exit:
            result['selection_checks']={'reset_window_exception_absent':provenance['reset_window_exception_absent']}
            if provenance['fault_source_version']==1:
                result['fault_source']=fault_source_observation(data,provenance['fault_source_period_us'])
                result['selection_checks']['declared_fault_source_complete']=result['fault_source']['observation_pass']
            result['observation_pass'] &= all(result['selection_checks'].values())
    print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1



def child_failure_observation(data):
    """Exact local rejection boundary, never a MIC/air/key-error verdict."""
    r=_row(data,'CHILD_CRYPTO_FAILURE','version result generation epoch failures first reason origin_at_first final_origin first_us first_irq irq')
    c=_row(data,'CHILD_CRYPTO_RETIRED','result generation epoch live_failures first_live_failure saturated irq')
    checks=dict(single_records=bool(r and c),owner=False,partition=False,boundary=False)
    if r and c:
        origins={0,1,10,11,12,13,14}
        checks['owner']=(r['version']==1 and r['result']==c['result']==r['irq']==c['irq']==0 and
            0<r['generation']==c['generation']<2**32 and 0<r['epoch']==c['epoch']<2**32 and
            r.get('scope')=='first-local-rejection-not-MIC-or-air')
        checks['partition']=(0<=r['failures']<2**32 and r['failures']==c['live_failures'] and
            r['first']==c['first_live_failure'] and c['saturated']==0)
        checks['boundary']=(r['origin_at_first'] in origins and r['final_origin'] in origins and
            r['first_irq'] in (0,1) and (r['failures']>0 and -15<=r['first']<0 and
                r['reason'] in {20,21,22,*range(30,40)} and 0<r['first_us']<2**64 or
                r['failures']==0 and all(r[k]==0 for k in ('first','reason','origin_at_first','first_us','first_irq'))))
    return dict(scope='retired first local rejection; final origin may occur later and does not replace origin_at_first',
        record=r,live=c,checks=checks,observation_pass=all(checks.values()),full_acceptance=False,physical_bound_verified=False)


def identity_cache_observation(data):
    """Owner-lifetime memoization only: a hit is NOT security/air success."""
    r=_row(data,'CRYPTO_IDENTITY_CACHE','version result generation epoch installed hits misses rejected clears irq')
    c=_row(data,'CHILD_CRYPTO_RETIRED','result generation epoch installed retired task_checks isr_checks live_failures saturated irq')
    checks=dict(single_records=bool(r and c),owner=False,bounded=False,partition=False,retirement=False)
    if r and c:
        checks['owner']=(r['version']==1 and r['result']==c['result']==r['irq']==c['irq']==0 and
            0<r['generation']==c['generation']<2**32 and 0<r['epoch']==c['epoch']<2**32 and
            r.get('scope')=='owner-lifetime-identity-not-security-or-air-result')
        checks['bounded']=(all(0<=r[k]<2**32 for k in ('installed','hits','misses','rejected','clears')) and
            all(0<=c[k]<2**32 for k in ('installed','retired','task_checks','isr_checks','live_failures')) and c['saturated']==0)
        checks['partition']=(r['hits']+r['misses']+r['rejected']==c['task_checks']+c['isr_checks'])
        # Failed partial installs may publish then erase the identity while the
        # original installed counter stays zero. Do not turn this into success.
        checks['retirement']=(c['installed']<=r['installed'] and c['retired']<=r['clears']<=r['installed'])
    return dict(scope='quiet same-parent cache use/erasure ledger, not measured duration, successful security checks or PCM delivery',
        records=dict(cache=r,live=c),checks=checks,observation_pass=all(checks.values()),
        normal_hit_only=bool(all(checks.values()) and r['hits']>0 and r['misses']==r['rejected']==c['live_failures']==0),
        full_acceptance=False,physical_bound_verified=False)

def retained_identity_observation(data,version,windows,native,retained):
    """Two completed STOP snapshots and final erasure; not security/air success.

    Consumes the already validated cycle/native/retained views produced from
    this same boot by the normal BODY lifecycle observer. Public source
    generations differ; the installed child crypto epoch must stay unchanged.
    """
    result=dict(version=version,full_acceptance=False,physical_bound_verified=False)
    try:
        if type(version) is not int or version not in (0,1):raise ValueError('typed retained identity revision required')
        marker=b'[AUDIOPCM] CYCLE_IDENTITY '
        if not version:return dict(result,selected=False,observation_pass=marker not in data)
        if len(windows)!=2 or not native.get('observation_pass') or not retained.get('observation_pass'):
            raise ValueError('complete normal two-stream native/retained receipts required')
        final=identity_cache_observation(data)
        if not final['observation_pass'] or not final['normal_hit_only']:raise ValueError('normal owned final cache ledger required')
        cache=final['records']['cache'];live=final['records']['live']
        fields='version index parent generation result epoch acb handle before_us after_us valid tuple_valid installs hits misses rejected clears task isr saturated irq'
        lines=re.findall(rb'^\[AUDIOPCM\] CYCLE_IDENTITY [^\r\n]+\r?\n',data,re.M)
        if len(lines)!=data.count(marker) or len(lines)!=2:raise ValueError('exactly two cold identity checkpoints required')
        checkpoints=[];last=None
        for index,(line,w,n) in enumerate(zip(lines,windows,native['records']['CYCLE_NATIVE'])):
            q=_row(line,'CYCLE_IDENTITY',fields,'PCM')
            stopped=[a for a in retained['ids'] if a['index']==index and a['point']==1]
            if not q or set(q)!=set((fields+' scope').split()) or len(stopped)!=1:raise ValueError('complete checkpoint fields/retained owner required')
            a=stopped[0]
            if any(type(q[k]) is not int or not 0<=q[k]<2**32 for k in fields.split() if not k.endswith('_us')):
                raise ValueError('bounded checkpoint scalars required')
            if (q['version']!=1 or q['index']!=index or q['result'] or q['irq'] or
                q['parent']!=w['parent'] or q['parent']!=cache['generation'] or q['generation']!=w['generation'] or
                q['epoch']!=a['crypto_epoch'] or q['epoch']!=cache['epoch'] or q['acb']!=a['acb'] or q['handle']!=a['handle'] or
                q['valid']!=1 or q['tuple_valid']!=1 or q['installs']!=1 or
                any(q[k] for k in ('misses','rejected','clears','saturated')) or not q['task'] or not q['isr'] or
                q['hits']!=q['task']+q['isr'] or q['scope']!='paused-ISO-counters-not-security' or
                not 0<w['end_us']<=n['captured_us']<=q['before_us']<=q['after_us']<2**64 or
                index==0 and q['after_us']>=windows[1]['request_us']):
                raise ValueError('same installed owner, paused-copy interval and cache accounting required')
            if last and (any(q[k]!=last[k] for k in ('parent','epoch','acb','handle','installs','clears')) or
                q['generation']<=last['generation'] or q['hits']<=last['hits'] or q['task']<=last['task'] or q['isr']<=last['isr']):
                raise ValueError('same child across different source generations with real check progress required')
            checkpoints.append(q);last=q
        if (len(checkpoints)!=2 or any(cache[k]!=1 for k in ('installed','clears')) or
            any(live[k]!=1 for k in ('installed','retired')) or
            any(last[k]>live[v] for k,v in (('task','task_checks'),('isr','isr_checks'))) or last['hits']>cache['hits']):
            raise ValueError('final single installation/erasure and monotonic check counts required')
        return dict(result,selected=True,observation_pass=True,checkpoints=checkpoints,final=final,
            scope='two paused-source boundaries on one installed child; counters may include ISO gaps, not per-PCM security or delivery')
    except (ValueError,TypeError,KeyError) as error:return dict(result,selected=bool(version),observation_pass=False,error=str(error))


if __name__=='__main__':raise SystemExit(main())
