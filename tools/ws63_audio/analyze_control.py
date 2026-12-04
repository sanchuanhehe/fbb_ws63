#!/usr/bin/env python3
"""Offline strict control-path checks; never promotes a control result to PCM."""
import argparse
from pcm_profile import selected,expected_wire,wire_matches,source_lead,campaign_profile,format_contract
from pcm_observation_evidence import observation_checks, tx_raw_observation, connection_notification_observation, native_counter_observation, radio_sync_observation, hci_timer_observation
from service_config_evidence import config_checks, config_pair_matches
from service_event_evidence import event_checks, event_pair_matches
from service_channel_evidence import channel_checks, channel_pair_matches
from pcm_restart_evidence import restart_observation
from pcm_session_evidence import duration_observation, application_stop_checks, pcm_session_checks, pcm_session_pair_matches, fault_pool_checks, tx_credit_checks, tx_notification_checks, cadence_observation, deadline_observation, fault_deadline_checks, rx_phase_observation, rx_error_observation, pcm_boot_epoch, rx_tracking_observation
from pcm_session_evidence import start_fault_observation
from lifecycle_evidence import property_checks, property_pair_matches, service_db_checks, service_db_pair_matches, tx_timing_checks, pcm_source_checks, pcm_retirement_checks
import json
import hashlib
from parent_timeout import timeout_observation
from parent_update_evidence import update_observation
from commissioning import protocol_checks, POLICY, open_timing_observation
from startup import isolated_host_binding, paired_startup, startup_observation
from pathlib import Path
import re
from syncword_reference import expected as syncword_expected
from lifecycle_evidence import lifecycle_checks, pcm_pdu_checks, periodic_sdu_checks, periodic_pair_matches, channel_owner_checks
from map_evidence import event_map_checks, event_map_pair_matches, map_transaction_checks, map_pair_matches, classification_checks, live_map_checks


def native_sed_map(protocol):
    """Independent bit selection from pinned lm_gle_acb_llcp_map_to_sed_map.
    Native mapping excludes input bits0/22 and only consumes through bit77.
    This is an ABI reference, not a general standard channel-map validator.
    """
    if len(protocol)!=10: raise ValueError('ten-byte native protocol map required')
    src=int.from_bytes(protocol,'little')
    bits=[i for i in range(1,78) if i!=22]
    return sum(((src>>bit)&1)<<n for n,bit in enumerate(bits)).to_bytes(10,'little')


def parent_context_checks(data,node,role,acb,references,interval_ticks=80):
    if type(interval_ticks) is not int or interval_ticks not in (80,160):raise ValueError("unknown parent observation interval")
    pattern=(rb'PARENT sample=(\d+) acb=(\d+) generation=(\d+) role=(\d+) seq=(\d+) '
             rb'interval=(\d+) duration88=(\d+) duration92=(\d+) timeout_native=(\d+) addr_type=(\d+) '
             rb'peer=([0-9a-f]{12}) wire_map=([0-9a-f]{20}) sed_map=([0-9a-f]{20})'
             rb'(?: protection=(\d+) map_pending=(\d+))? revalidated=1 prior_result=(-?\d+) irq=0\r?\n')
    names=('sample','acb','generation','role','sequence','interval','duration88','duration92','timeout_native','addr_type')
    rows=[]
    for row in re.findall(pattern,data):
        values=dict(zip(names,map(int,row[:10])))
        values.update(zip(('peer','wire_map','sed_map'),(x.decode() for x in row[10:13])))
        if row[13]:values.update(protection=int(row[13]),map_pending=int(row[14]))
        values['prior_result']=int(row[15])
        rows.append(values)
    checks={'parent_count':len(rows)==2 and data.count(b'PARENT ')==2,
            'parent_fields':False,'parent_maps':False,'parent_revalidation':False,
            'parent_configuration_fields':False,
            'parent_retired':len(re.findall(rb'PARENT_RETIRED result=-3\r?\n',data))==1 and data.count(b'PARENT_RETIRED ')==1}
    if len(rows)==2 and len(references)==2:
        # Old captures do not contain these native-compared fields. Preserve
        # their old checks; never invent values or explain a stale result from
        # missing evidence. Mixed/invalid new records fail closed.
        extended=['protection' in p for p in rows]
        checks['parent_configuration_fields']=(not any(extended) or all(extended) and all(
            0<=p['protection']<=0x0f00 and not p['protection']&~0x0f00 and
            p['map_pending'] in (0,1) for p in rows))
        checks['parent_fields']=all(
            p['sample']==n+1 and p['acb']==acb and p['generation']==1 and p['role']==role and
            p['sequence']==references[n]['sequence'] and p['interval']==references[n]['interval']==interval_ticks and
            0<p['duration88']<=interval_ticks and 0<p['duration92']<=interval_ticks and p['timeout_native']>0 and
            p['addr_type']==0 and p['peer']==f'0263000000{3-node:02x}' for n,p in enumerate(rows))
        checks['parent_maps']=all(int(p['sed_map'],16)!=0 and
            native_sed_map(bytes.fromhex(p['wire_map'])).hex()==p['sed_map'] for p in rows)
        stable=tuple(k for k in rows[0] if k not in ('sample','sequence','prior_result'))
        changed=any(rows[0][k]!=rows[1].get(k) for k in stable)
        checks['parent_revalidation']=rows[0]['prior_result']==0 and rows[1]['prior_result']==(-7 if changed else 0)
    return checks,rows


def iob_reject_payload(instant, establish=False):
    """Test profile, independent standard448-bit packing; no C codec import."""
    if establish:return expected_wire(instant)
    fields=[(1,8),(1,8),(instant,32),(80,16),(46 if establish else 80,16),(125,16),(125,16),(1,8),
            (0,24),(0,24),(4,3),(0,2),(1,1),(0,1),(0,1),
            (0x123456,24),(0x123456,24),(0,4),(0,4),(0,2),(0,2),(3,2),(3,2),
            (320,12),(320,12),(10000,20),(10000,20),(327 if establish else 320,11),(327 if establish else 320,11),
            (23 if establish else 24,9),(23 if establish else 24,9),(1,4),(1,4),(0x555555,32),(0x555555,32),
            (1,8),(1,8),(0,1),(0,1),(26,6),(7,3),(0,5)]
    value=0;shift=0
    for field,width in fields:
        assert 0<=field<2**width
        value|=field<<shift;shift+=width
    assert shift==448
    return value.to_bytes(56,'little')


def analyze(out, *, result_path=None, write_result=True):
    manifest=json.loads((out/'campaign.json').read_text()); boards={}
    if manifest.get('termination_reason') == 'observation_active':
        raise ValueError('capture has no terminal observation record')
    if manifest.get('periodic_body_capture_version',0):
        if manifest.get('periodic_body_fault_capture_version',0):
            from body_fault_evidence import campaign
            result=campaign(out)
            if write_result:(result_path or out/'control-result.json').write_text(json.dumps(result,indent=2)+'\n')
            return result
        from service_timing_evidence import periodic_body_capture
        result=periodic_body_capture(out)
        if write_result:(result_path or out/'control-result.json').write_text(json.dumps(result,indent=2)+'\n')
        return result
    if manifest.get('body_transport_capture_version',0) or any(
            b.get('pcm_body_transport_version',0) or b.get('pcm_body_observation_version',0)
            for b in manifest['expected_boards'].values()):
        # Keep ordinary PCM interpretation and its historical gates intact.
        # The explicitly scoped observer reports BODY witnesses separately;
        # aggregate/standard-RF acceptance always remains false here.
        from body_transport_evidence import analyze_capture
        result=analyze_capture(out)
        if write_result:(result_path or out/'control-result.json').write_text(json.dumps(result,indent=2)+'\n')
        return result
    if any(b.get('pcm_1440_session_experiment',False) for b in manifest['expected_boards'].values()):
        # The legacy aggregate embeds16bit capability/sample assumptions. Do
        # not run it on24bit frames, silently skip its gates, or lose the report
        # to an exception. The separately scoped observer has its own evidence.
        campaign_profile(manifest['expected_boards'])
        cache_inputs={}
        for serial,b in manifest['expected_boards'].items():
            uart=out/(serial+'.uart.bin')
            boards[serial]={'node':b['node'],'pcm_format':format_contract(b),
                'checks':{'aggregate_format_coverage':False},'pass':False,
                'uart_sha256':hashlib.sha256(uart.read_bytes()).hexdigest() if uart.exists() else None}
            if b.get('pcm_receive_cache_profile_version',0):
                from receive_cache_evidence import observation as cache_observation
                selected_raw,_=pcm_boot_epoch((uart.read_bytes() if uart.exists() else b'')[manifest.get('reset_offsets',{}).get(serial,0):])
                selected_raw=selected_raw or b''
                cache=cache_observation(selected_raw,b)
                boards[serial]['receive_cache_observation']=cache
                boards[serial]['checks']['pcm_receive_cache_consistency']=cache['observation_pass']
                cache_inputs[b['node']]=(selected_raw,b)
        result={'scope':'1440B candidate capture retained; legacy16bit aggregate coverage is NOT implemented',
            'pass':False,'analysis_supported':False,'full_acceptance':False,'boards':boards,
            'public_pcm_pair_matches':None,'candidate_observer':'tools/ws63_audio/phy_evidence.py',
            'reason':'Use separate explicit-format callback/CRC/resource observations; these do not satisfy aggregate M0-M5 acceptance.'}
        if set(cache_inputs)=={1,2}:
            from receive_cache_evidence import pair as cache_pair
            result['receive_cache_pair_observation']=cache_pair(cache_inputs[1][0],cache_inputs[2][0],cache_inputs[1][1],cache_inputs[2][1])
        destination=out/'control-result.json' if result_path is None else Path(result_path)
        if write_result:destination.write_text(json.dumps(result,indent=2)+'\n')
        return result
    expected_boards = manifest['expected_boards']
    if any('sle_only_boot_version' in board for board in expected_boards.values()):
        paired_startup(expected_boards)
    for sn,expected in expected_boards.items():
        period_us,size,experimental=selected(expected)
        lead_us=source_lead(expected)
        configured=bool(expected.get('service_channel_audit'))
        pcm_session=bool(expected.get('pcm_session_audit'))
        path=out/f'{sn}.uart.bin'; raw=path.read_bytes() if path.exists() else b''
        marker=f'[AUDIOCTRL] BOOT ws63-audio-control-node-{expected["node"]}'.encode()
        raw=raw[manifest.get('reset_offsets',{}).get(sn,0):]
        start=raw.find(marker); data=raw[start:] if start>=0 else b''
        pcm_raw,pcm_offset=pcm_boot_epoch(raw) if pcm_session else (raw,None)
        cleanup=re.findall(rb'END expected_rejection=1 bound=1 native_disconnect=1 detach_failed=0 rx=(\d+) tx=(\d+) scope=control-only',data)
        checks={
            'public_pcm_evidence_supported':(configured and b'[AUDIOPCM]' in raw) if pcm_session else b'[AUDIOPCM]' not in raw,
            'expected_boot':start>=0 and raw.count(b'[AUDIOCTRL] BOOT')==1,
            'no_failure':b'[AUDIOCTRL] FAIL' not in raw and b'APP|exception:' not in raw and b'SP error!' not in raw and 'error' not in manifest,
            'connected':bool(re.search(rb'CONNECTION id=\d+ state=1 reason=\d+ irq=0',data)),
            'info':bool(re.search(rb'INFO client=0 conn=\d+ status=0x0 mtu=251',data)),
            'discovery':bool(re.search(rb'DISCOVERY client=0 conn=\d+ status=0x(?:0|b|8000610b)\r?\n',data)),
            'native_bound':bool(re.search(rb'BOUND lcid=\d+ generation=1 host_tid=\d+',data)),
            'method_submitted':len(re.findall(rb'METHOD_SUBMIT lcid=\d+ handle=65535 accepted=1',data))==1,
            'method_peer_error':data.count(b'METHOD_COMPLETE ')==1 and len(re.findall(rb'METHOD_COMPLETE generation=1 handle=65535 result=-11 peer_error=4 len=0 expected_rejection=1 irq=0',data))==1,
            'native_cleanup':len(cleanup)==1 and all(int(n)>=2 for n in cleanup[0]),
        }
        if expected.get('pcm_commissioning') is not None:
            checks['pcm_commission_policy_supported']=pcm_session and expected['pcm_commissioning']==POLICY
            # This version actually omits the diagnostic transaction; do not
            # report it as passed. All real PCM method/wire checks below remain.
            del checks['method_submitted'];del checks['method_peer_error']
            checks.update(protocol_checks(data))
        if expected.get('owned_hci_timer_audit'):
            checks['owned_hci_timers_retired']=hci_timer_observation(raw)['pass']
        if expected.get('pcm_startup')=='ready-gate':
            checks['startup_prerequisites_observed']=startup_observation(raw)['pass']
        if expected.get('parent_timeout_ms') is not None:
            timeout=timeout_observation(raw,expected['parent_timeout_ms'])
            checks['initial_parent_timeout_observed']=timeout['pass']
        if pcm_session:
            from pcm_session_evidence import playout_wake_observation
            checks['playout_wake_contract']=playout_wake_observation(pcm_raw,expected.get('pcm_playout_wake_version',0))['observation_pass']
            # Current explicit secure entry enforces REQUIRED; retain the
            # independent secure acceptance blocker below. A label alone is
            # never proof of authentication/MIC or valid PCM. Old candidates
            # retain their archived analyzer/results, not a rewritten PASS.
            security='required-experimental' if expected.get('pcm_secure_experiment') else 'plaintext'
            boot=(f'[AUDIOPCM] BOOT ws63-audio-pcm-session-1 node={expected["node"]} bytes={size} period_us={period_us} buffer_us=60000 duration_us={expected.get("pcm_duration_ms",3000)*1000} security={security} time=LOCAL').encode()
            checks['public_pcm_boot']=raw.count(boot)==raw.count(b'[AUDIOPCM] BOOT ')==1
            checks['pcm_boot_epoch']=pcm_offset is not None
        observation_valid,observation_row=observation_checks(data,expected.get('pcm_observation_audit',False))
        checks.update(observation_valid)
        checks['pcm_observation_flags']=not expected.get('pcm_observation_audit') or bool(expected.get('pcm_pdu_audit'))
        timing_row={}
        if expected.get("tx_timing_audit") or b"PCM_TX_TIME " in data:
            time_checks,timing_row=tx_timing_checks(data);checks.update(time_checks)
        checks.update(pcm_source_checks(data,expected.get("pcm_prefill_audit",False),expected.get("pcm_source_stall_audit",False),timing_row))
        service_row={}
        checks['service_db_manifest']=bool(expected.get('service_db_audit'))==bool(b'SERVICE_DB_' in data)
        if expected.get('service_db_audit'):
            service_checks,service_row=service_db_checks(data,expected.get("service_properties_audit",False),expected.get("service_config_audit",False),pcm_session and expected.get("pcm_commissioning")==POLICY);checks.update(service_checks)
        if expected.get('parent_auth_ssap_recheck') or b'SECURITY_TRAFFIC parent_auth_ssap_recheck=' in data:
            checks['parent_secure_ssap_manifest']=bool(expected.get('parent_auth_ssap_recheck'))==(b'SECURITY_TRAFFIC parent_auth_ssap_recheck=1 ' in data)
        if expected.get('parent_auth_existing_key') or b'SECURITY_ENTRY existing_authenticated_parent=' in data:
            checks['parent_auth_entry_manifest']=bool(expected.get('parent_auth_existing_key'))==(b'SECURITY_ENTRY existing_authenticated_parent=1 ' in data)
        property_row={}
        checks['property_manifest']=bool(expected.get('service_properties_audit'))==bool(b'PCM_PROPERTY_' in data)
        if expected.get('service_properties_audit'):
            # Initial discovery remains exact. Every post-close serve is checked
            # separately by the opt-in secure traffic observer, never discarded.
            property_data=data.partition(b'[AUDIOCTRL] PCM_CONFIG_CLOSE ')[0] if expected.get('parent_auth_ssap_recheck') else data
            property_valid,property_row=property_checks(property_data,expected.get("service_config_audit",False),configuration_readbacks=not configured,maximum_sdu=size);checks.update(property_valid)
        config_row={}
        checks['config_manifest']=bool(expected.get('service_config_audit'))==bool(b'PCM_CONFIG_' in data)
        if expected.get('service_config_audit') and not configured:
            checks['config_flags']=bool(expected.get('service_properties_audit') and expected.get('service_db_audit'))
            config_valid,config_row=config_checks(data,service_row,property_row,expected.get('service_event_audit',False));checks.update(config_valid)
        event_row={}
        checks['channel_owner_manifest']=bool(expected.get('channel_owner_audit'))==bool(b'IOB_OWNER_' in data)
        if expected.get('channel_owner_audit'):
            checks['channel_owner_flags']=bool(expected.get('iob_establish_audit'))
            checks.update(channel_owner_checks(data))
        checks['event_manifest']=bool(expected.get('service_event_audit'))==bool(
            re.search(rb'PCM_EVENT_(?!BIND )',data) if configured else b'PCM_EVENT_' in data)
        if expected.get('service_event_audit'):
            checks['event_flags']=bool(expected.get('service_config_audit'))
            event_valid,event_row=event_checks(data,service_row);checks.update(event_valid)
        if expected.get('syncword_audit'):
            vectors=syncword_expected()
            signature=(f"SYNCWORD vectors={vectors['vectors']} hash={vectors['hash']} "
                       f"rejected_fsk={vectors['rejected_fsk']} mismatch=0 irq=0 scope=local-ABI").encode()
            checks['syncword_native_abi']=(data.count(b'SYNCWORD ')==1 and data.count(signature)==1)
        native_role=None;native_acb=None;isolated_host=None
        if expected.get('llcp_binding_audit'):
            boot_policy = expected.get('sle_only_boot_version', 0)
            binding = []
            if type(boot_policy) is int and boot_policy == 2:
                isolated_host = isolated_host_binding(data, expected['node'])
                if isolated_host is not None:
                    binding = [(isolated_host['acb'], isolated_host['role'])]
            elif type(boot_policy) is int and boot_policy in (0, 1):
                binding=re.findall(rb'LLCP_BOUND acb=(\d+) role=([01]) generation=1 host_tid=15',data)
            checks['llcp_binding']=len(binding)==1
            if len(binding)==1: native_acb,native_role=map(int,binding[0])
            count=1 if expected.get('iob_reject_audit') else 0
            tx,rx=(int(native_role==0),int(native_role==1)) if expected.get('iob_establish_audit') or configured else (count,count)
            checks['llcp_cleanup']=len(re.findall(f'LLCP_END close=0 destroyed=1 queued=0 submitted={tx} received={rx}'.encode(),data))==1
            events=2 if expected.get('iob_establish_audit') or configured else (3 if count else 1)
            checks['llcp_fault_context']=len(re.findall(rb'LLCP_EVENT generation=1 event=3 opcode=0 result=-3 irq=0',data))==1 and data.count(b'LLCP_EVENT ')==events
        channel_row={}
        checks['configured_manifest']=configured==bool(b'SERVICE_CHANNEL_' in data)
        if configured:
            checks['configured_flags']=all(expected.get(k) for k in ('service_config_audit','service_properties_audit','service_db_audit','llcp_binding_audit')) and not any(expected.get(k) for k in ('iob_establish_audit','iob_reject_audit','pcm_pdu_audit','service_event_audit'))
            checker=pcm_session_checks if pcm_session else channel_checks
            # PCM BOOT precedes the control BOOT marker; retain its phase-audit
            # contract while still slicing at the actual reset boundary.
            options={'diagnostic_build':bool(expected.get('hci_fragment_probe')),'period_us':period_us} if pcm_session else {}
            extra,channel_row=checker(pcm_raw if pcm_session else data,expected['node'],native_role,service_row,property_row,**options);checks.update(extra)
            if experimental:checks['pcm_radio_wire']=wire_matches(channel_row.get('wire',''),period_us)
            binary=bytes.fromhex(channel_row.get('wire',''));instant=int.from_bytes(binary[2:6],'little')
            checks['configured_radio_profile']=len(binary)==56 and instant<2**30 and binary==expected_wire(instant,period_us)
            checks['configured_ack_or_indication']=len(re.findall(f'LLCP_EVENT generation=1 event={1 if native_role==0 else 0} opcode=34 result=0 irq=0'.encode(),data))==1
        iob_payload=None
        if expected.get('iob_reject_audit'):
            role=native_role
            wire=re.findall(rb'IOB_WIRE direction=(tx|rx) opcode=34 payload=([0-9a-f]{112})\r?\n',data)
            checks['iob_wire_profile']=False
            if len(wire)==1 and data.count(b'IOB_WIRE ')==1 and role in (0,1):
                direction,payload=wire[0];binary=bytes.fromhex(payload.decode())
                instant=int.from_bytes(binary[2:6],'little')
                checks['iob_wire_profile']=(direction==(b'tx' if role==0 else b'rx') and
                    instant<2**30 and binary==iob_reject_payload(instant))
                iob_payload=payload.decode()
            ack=34 if role==0 else 3
            checks['iob_actual_ack']=len(re.findall(f'LLCP_EVENT generation=1 event=1 opcode={ack} result=0 irq=0'.encode(),data))==1
            event=2 if role==0 else 0
            checks['iob_peer_event']=len(re.findall(f'LLCP_EVENT generation=1 event={event} opcode=34 result=0 irq=0'.encode(),data))==1
            rejection=(b'IOB_REJECT_RECEIVED request=34 reason=14 irq=0' if role==0 else
                       b'IOB_REJECT_SUBMIT request=34 reason=14 native_start=0')
            checks['iob_explicit_rejection']=data.count(rejection)==1
            checks['iob_no_start_result']=data.count(f'IOB_REJECT_END role={role} tx_acked=1 peer_rejected={1 if role==0 else 0} native_start=0 irq=0'.encode())==1
        checks['parent_loss_manifest_consistent']=not expected.get('iob_parent_loss_audit') or bool(expected.get('iob_establish_audit'))
        lifecycle={}
        checks['lifecycle_manifest_consistent']=(bool(expected.get('iob_establish_audit'))==(b'IOB_PROFILE ' in data))
        checks['pcm_pdu_manifest']=bool(expected.get('pcm_pdu_audit'))==(b'PCM_PDU_OPEN ' in data or b'PCM_PDU_RESULT ' in data or b'PCM_PDU_FAULT ' in data)
        checks['pcm_pdu_flags']=not expected.get('pcm_pdu_audit') or bool(expected.get('iob_establish_audit') and not expected.get('iob_parent_loss_audit') and not expected.get('live_map_audit') and not expected.get('map_update_audit'))
        checks.update(pcm_retirement_checks(data,expected.get('pcm_retirement_audit',False)))
        checks['pcm_retirement_flags']=not expected.get('pcm_retirement_audit') or bool(expected.get('pcm_pdu_audit'))
        periodic={}
        checks['periodic_sdu_manifest']=bool(expected.get('periodic_sdu_audit'))==(b'PCM_SDU_RESULT ' in data)
        checks['periodic_sdu_flags']=not expected.get('periodic_sdu_audit') or bool(expected.get('pcm_pdu_audit'))
        if expected.get('periodic_sdu_audit'):
            extra,periodic=periodic_sdu_checks(data);checks.update(extra)
        if expected.get('iob_establish_audit'):
            checks['lifecycle_audit_flags']=bool(expected.get('llcp_binding_audit')) and not expected.get('iob_reject_audit')
            extra,lifecycle=lifecycle_checks(data,native_role,bool(expected.get('iob_parent_loss_audit')),bool(expected.get('pcm_pdu_audit')))
            checks.update(extra)
            if expected.get('pcm_pdu_audit'):
                checks.update(pcm_pdu_checks(data,native_role))
            wire=re.findall(rb'IOB_WIRE direction=(tx|rx) opcode=34 payload=([0-9a-f]{112})\r?\n',data)
            checks['iob_wire_profile']=False
            if len(wire)==1 and data.count(b'IOB_WIRE ')==1:
                direction,payload=wire[0];binary=bytes.fromhex(payload.decode())
                instant=int.from_bytes(binary[2:6],'little')
                checks['iob_wire_profile']=(direction==(b'tx' if native_role==0 else b'rx') and
                    instant<2**30 and binary==iob_reject_payload(instant,True))
                iob_payload=payload.decode()
                checks['iob_start_instant']=lifecycle.get('start',{}).get('remote')==instant
        references=[]
        if expected.get('radio_reference_audit'):
            pattern=(rb'CLOCK_REFERENCE sample=(\d+) generation=(\d+) role=(\d+) seq=(\d+) event=(\d+) '
                     rb'remote=(\d+) local=(\d+) fine=(\d+) interval=(\d+) age_us=(\d+) instant=(\d+) '
                     rb'delay_us=(\d+) projected=(\d+) projected_fine=(\d+) quality=uncalibrated irq=0\r?\n')
            names=('sample','generation','role','sequence','event','remote','local','fine','interval','age_us',
                   'instant','delay_us','projected','projected_fine')
            references=[dict(zip(names,map(int,row))) for row in re.findall(pattern,data)]
            checks['radio_reference_count']=len(references)==2 and data.count(b'CLOCK_REFERENCE ')==2
            checks['radio_reference_math']=False;checks['radio_reference_advances']=False
            if len(references)==2:
                checks['radio_reference_math']=all(
                    r['sample']==n+1 and r['generation']==1 and r['role']==native_role and r['sequence']>0 and
                    0<=r['event']<=65535 and 0<=r['remote']<2**30 and 0<=r['local']<2**30 and
                    r['fine']<125 and r['interval']==period_us//125 and r['age_us']<=100000 and
                    (r['role']==1 or (r['remote']==r['local'] and r['fine']==0)) and
                    (r['instant']-r['remote'])%(2**30)==800 and r['delay_us']==37 and
                    r['projected']*125+r['projected_fine']==
                        (r['local']*125+r['fine']+800*125+37)%((2**30)*125) and r['projected_fine']<125
                    for n,r in enumerate(references))
                first,last=references
                # One second between samples; require ongoing native observations,
                # not two reads of the same initial predicted/latched fields.
                checks['radio_reference_advances']=(last['sequence']>first['sequence'] and
                    0<(last['event']-first['event'])%65536<32768 and
                    4000<(last['remote']-first['remote'])%(2**30)<24000 and
                    4000<(last['local']-first['local'])%(2**30)<24000)
            checks['radio_reference_retired']=len(re.findall(rb'CLOCK_RETIRED result=-3\r?\n',data))==1
        parents=[]
        if expected.get('parent_context_audit'):
            parent_checks,parents=parent_context_checks(data,expected['node'],native_role,native_acb,references,period_us//125)
            checks.update(parent_checks)
        map_rows=[]
        if expected.get('map_transaction_audit'):
            map_checks,map_rows=map_transaction_checks(data,native_role,parents,references)
            checks.update(map_checks)
        if expected.get('map_update_audit'):
            checks.update(classification_checks(data,native_role,map_rows))
        live_samples=[]
        if expected.get('live_map_audit'):
            checks['live_map_manifest']=bool(expected.get('iob_establish_audit') and not expected.get('iob_parent_loss_audit') and not expected.get('map_update_audit'))
            live_checks,live_samples,map_rows=live_map_checks(data,native_role,native_sed_map)
            checks.update(live_checks)
        checks['restart_manifest']=bool(expected.get('pcm_restart_experiment'))==(b'restart=1' in pcm_raw)
        if expected.get('pcm_reconfigure_experiment') or b'pcm_reconfigure=1' in data:
            checks['reconfiguration_manifest']=bool(expected.get('pcm_reconfigure_experiment'))==(b'pcm_reconfigure=1' in data)
            # Single-channel checks cannot certify two normal OPEN/RELEASE
            # transactions under one parent. Retain raw capture until the
            # dedicated multi-channel ledger exists; never borrow baseline pass.
            checks['pcm_reconfiguration_evidence_supported']=False
        if expected.get('pcm_period_switch_experiment') or b'pcm_period_switch=1' in data:
            checks['period_switch_manifest']=bool(expected.get('pcm_period_switch_experiment'))==(b'pcm_period_switch=1' in data) and bool(expected.get('pcm_reconfigure_experiment'))
            checks['pcm_period_switch_acceptance_supported']=False
        boards[sn]={'node':expected['node'],'service_db':service_row,'properties':property_row,'native_role':native_role,'checks':checks,'pass':all(checks.values())}
        if isolated_host is not None:
            boards[sn]['isolated_host_binding'] = isolated_host
        if expected.get('pcm_receive_cache_profile_version',0) or isinstance(pcm_raw,bytes) and b'] RECEIVE_CACHE_PROFILE ' in pcm_raw:
            from receive_cache_evidence import observation as cache_observation
            cache=cache_observation(pcm_raw or b'',expected)
            boards[sn]['receive_cache_observation']=cache
            checks['pcm_receive_cache_consistency']=cache['observation_pass']
        if expected.get('initial_parent_interval_us') is not None and pcm_session and not expected.get('pcm_period_switch_experiment'):
            boards[sn]['parent_update_observation']=update_observation(raw,expected['initial_parent_interval_us'],native_role,period_us)
        if expected.get('pcm_period_switch_experiment'):
            from parent_update_evidence import period_switch_observation
            boards[sn]['period_switch_parent_observation']=period_switch_observation(raw,native_role)
        if expected.get('pcm_secure_experiment'):
            checks['secure_pcm_acceptance_implemented']=False
            boards[sn]['secure_pcm_scope']='Experimental capture only; secure wire/install/MIC observation not yet integrated; retain legacy checks without waiving any gate'
        if expected.get('parent_fresh_pair_experiment') or b'[AUDIOCTRL] SECURITY_FRESH_PAIR ' in data:
            from parent_auth_evidence import observe_fresh_pair,observe_security_queue
            checks['fresh_pair_manifest']=(expected.get('parent_fresh_pair_experiment') is True and
                expected.get('pcm_secure_experiment') is True and
                data.count(b'[AUDIOCTRL] SECURITY_FRESH_PAIR enabled=1 ')==1)
            boards[sn]['fresh_pair_observation']=observe_fresh_pair(data)
            boards[sn]['security_command_observation']=observe_security_queue(data)
            checks['fresh_pair_selected_contract']=boards[sn]['fresh_pair_observation']['pass']
            checks['fresh_pair_command_retirement']=boards[sn]['security_command_observation']['pass']
        if expected.get('parent_auth_after_pcm_experiment'):
            from parent_auth_evidence import observe_parent_auth
            boards[sn]['parent_auth_observation']=observe_parent_auth(data,expected['node'],expected.get('parent_auth_existing_key',False))
            if expected.get('parent_auth_native_material') or b'[AUDIOCTRL] PARENT_MATERIAL_' in data:
                from parent_auth_evidence import observe_native_material
                checks['parent_material_manifest']=bool(expected.get('parent_auth_native_material'))
                boards[sn]['parent_material_observation']=observe_native_material(data,boards[sn]['parent_auth_observation'])
                checks['parent_material']=boards[sn]['parent_material_observation']['pass']
            if expected.get('parent_auth_ssap_recheck'):
                from parent_auth_evidence import observe_secure_ssap
                boards[sn]['parent_secure_ssap_observation']=observe_secure_ssap(data,property_row,boards[sn]['parent_auth_observation'],size)
                checks['parent_secure_ssap']=boards[sn]['parent_secure_ssap_observation']['pass']
        if configured:boards[sn]['service_channel']=channel_row
        if pcm_session:
            boards[sn]['pcm_session']=channel_row
            if expected.get('pcm_rx_state_audit') or b'[AUDIOPCM] RX_STATE_REJECT ' in pcm_raw:
                from pcm_observation_evidence import rx_state_observation
                boards[sn]['rx_state_observation']=rx_state_observation(pcm_raw)
                checks['pcm_rx_state_partition']=boards[sn]['rx_state_observation']['pass']
            if expected.get('pcm_media_loss_node')==expected['node']:
                from pcm_recovery_evidence import observe_media_loss
                boards[sn]['media_loss_observation']=observe_media_loss(pcm_raw,expected['node'])
            if expected.get('pcm_stop_test_node'):
                boards[sn]['application_stop_observation']=application_stop_checks(pcm_raw,expected['node'],expected['pcm_stop_test_node'],service_row,expected.get('pcm_preinit_stop_probe',False))
            if expected.get('pcm_restart_experiment'):
                boards[sn]['restart_observation']=restart_observation(pcm_raw,expected['node'])
            if expected.get('pcm_reconfigure_experiment'):
                from pcm_reconfigure_evidence import reconfiguration_observation
                boards[sn]['reconfiguration_observation']=reconfiguration_observation(
                    pcm_raw,expected['node'],expected.get('pcm_duration_ms'),expected.get('pcm_period_switch_experiment',False))
            boards[sn]['pcm_epoch_offset']=None if pcm_offset is None else manifest.get('reset_offsets',{}).get(sn,0)+pcm_offset
            if expected.get('pcm_duration_explicit'):
                boards[sn]['duration_observation']=duration_observation(pcm_raw,expected['node'],expected.get('pcm_duration_ms'),period_us)
            boards[sn]['tx_credit_observation']=tx_credit_checks(pcm_raw)
            if expected.get('pcm_tx_storage_version',0) or b'[AUDIOPCM] PCM_TX_STORAGE ' in pcm_raw:
                from pcm_session_evidence import native_tx_storage_observation
                boards[sn]['tx_storage_observation']=native_tx_storage_observation(pcm_raw,expected)
                checks['pcm_owned_tx_storage']=boards[sn]['tx_storage_observation']['observation_pass']
            if b'[AUDIOPCM] CONSUMPTION ' in pcm_raw:
                from pcm_observation_evidence import consumption_observation
                boards[sn]['consumption_observation']=consumption_observation(pcm_raw)
            if b'[AUDIOPCM] PLAYOUT_SAMPLE' in pcm_raw:
                from pcm_observation_evidence import playout_sample_observation
                boards[sn]['playout_sample_observation']=playout_sample_observation(pcm_raw)
            if b'[AUDIOPCM] PLAYOUT_CLOCK ' in pcm_raw or expected.get('pcm_playout_tracking_experiment'):
                from pcm_observation_evidence import playout_clock_observation
                boards[sn]['playout_clock_observation']=playout_clock_observation(pcm_raw,
                    expected.get('pcm_playout_tracking_experiment',False),period_us)
            if b'[AUDIOPCM] SOURCE_REJECT_SCOPE ' in pcm_raw:
                from pcm_observation_evidence import source_rejection_observation
                boards[sn]['source_rejection_observation']=source_rejection_observation(pcm_raw,
                    'lead5ms20' if expected.get('pcm_source_5ms_lead_experiment') else 'half',
                    observed_origin=expected.get('pcm_tx_origin_audit',False))
            if b'[AUDIOPCM] TX_RESIDENCY ' in raw or b'tx_residency=1' in raw:
                from pcm_observation_evidence import tx_residency_observation
                boards[sn]['tx_residency_observation']=tx_residency_observation(pcm_raw,period_us)
            if b'TX_STARTUP_SCOPE ' in pcm_raw or b'SOURCE_SAMPLE ' in pcm_raw:
                from pcm_observation_evidence import startup_timing_observation
                boards[sn]['startup_timing_observation']=startup_timing_observation(pcm_raw,period_us)
            if b'[AUDIOPCM] SOURCE_ORIGIN ' in pcm_raw or b'pcm_source_policy=' in raw or expected.get('pcm_source_5ms_lead_experiment'):
                from pcm_observation_evidence import source_origin_observation
                boards[sn]['source_origin_observation']=source_origin_observation(pcm_raw,period_us,lead_us)
                if b'pcm_source_policy=' in raw or expected.get('pcm_source_5ms_lead_experiment'):
                    checks['pcm_source_policy']=boards[sn]['source_origin_observation']['pass']
            if b'TX_RAW_SCOPE ' in pcm_raw or b'TX_RAW_SOURCE ' in pcm_raw:
                boards[sn]['tx_raw_observation']=tx_raw_observation(pcm_raw)
                boards[sn]['radio_sync_observation']=radio_sync_observation(pcm_raw)
                if b'NATIVE_COUNTER ' in pcm_raw:
                    boards[sn]['native_counter_observation']=native_counter_observation(pcm_raw)
            if b'CONNECTION_RETIRED ' in pcm_raw:
                boards[sn]['connection_notification_observation']=connection_notification_observation(pcm_raw)
            boards[sn]['tx_notification_observation']=tx_notification_checks(pcm_raw)
            if b'[AUDIOPCM] SOURCE_TIMING ' in raw or b'[AUDIOPCM] RX_NATIVE ' in raw:
                boards[sn]['cadence_observation']=cadence_observation(pcm_raw,period_us)
            if b'[AUDIOPCM] DEADLINE ' in raw or b'deadline_signals=' in raw:
                boards[sn]['deadline_observation']=deadline_observation(pcm_raw,expected.get('pcm_source_timer_version',0))
            if b'[AUDIOPCM] RX_PHASE ' in raw or b'rx_phase=1' in raw:
                boards[sn]['rx_phase_observation']=rx_phase_observation(pcm_raw)
            if b'[AUDIOPCM] RX_ERROR ' in raw or b'rx_error=1' in raw:
                boards[sn]['rx_error_observation']=rx_error_observation(pcm_raw)
            if b'[AUDIOPCM] RX_TRACK ' in raw or b'rx_track=1' in raw:
                boards[sn]['rx_tracking_observation']=rx_tracking_observation(pcm_raw,native_role)
            if b'[AUDIOPCM] START_FAULT ' in raw or b'start_fault=1' in raw:
                boards[sn]['start_fault_observation']=start_fault_observation(pcm_raw,native_role)
        if expected.get('pcm_commissioning') is not None:boards[sn]['diagnostic_method_test']='not executed in protocol-only PCM'
        if expected.get('iob_open_lead_events') is not None:boards[sn]['open_timing']=open_timing_observation(raw,expected['iob_open_lead_events'],experimental)
        if expected.get('pcm_startup')=='ready-gate':boards[sn]['boot_prerequisites']=startup_observation(raw)
        if expected.get('owned_hci_timer_audit'):boards[sn]['owned_hci_timers']=hci_timer_observation(raw)
        if observation_row: boards[sn]['pcm_observation']=observation_row
        if config_row: boards[sn]['service_config']=config_row
        if event_row: boards[sn]['service_events']=event_row
        if lifecycle: boards[sn]['lifecycle']=lifecycle
        checks['event_map_manifest']=bool(expected.get('event_map_audit'))==bool(b'IOB_EVENT_MAPS ' in data)
        if expected.get('event_map_audit'):
            extra,event_maps=event_map_checks(data,native_role,lifecycle);checks.update(extra)
            boards[sn]['event_maps']=event_maps
        boards[sn]['pass']=all(checks.values())
        if timing_row: boards[sn]['tx_timing']=timing_row
        if periodic: boards[sn]['periodic_sdu']=periodic
        if parents: boards[sn]['parent_contexts']=parents
        if map_rows: boards[sn]['map_transactions']=map_rows
        if live_samples: boards[sn]['live_map_samples']=live_samples
        if references: boards[sn]['radio_references']=references
        if iob_payload: boards[sn]['iob_establish_payload']=iob_payload
    role_audit=any(e.get('llcp_binding_audit') for e in manifest['expected_boards'].values())
    opposite_roles=not role_audit or sorted(b['native_role'] for b in boards.values() if b['native_role'] is not None)==[0,1]
    iob_audit=any(e.get('iob_reject_audit') or e.get('iob_establish_audit') for e in manifest['expected_boards'].values())
    payloads=[b.get('iob_establish_payload') for b in boards.values()]
    same_iob=not iob_audit or (len(payloads)==2 and all(payloads) and payloads[0]==payloads[1])
    establish=any(e.get('iob_establish_audit') for e in manifest['expected_boards'].values())
    maps=[b.get('lifecycle',{}).get('map') for b in boards.values()]
    same_map=not establish or (len(maps)==2 and all(maps) and maps[0]==maps[1])
    map_audit=any(e.get('map_transaction_audit') or e.get('live_map_audit') for e in manifest['expected_boards'].values())
    same_transaction=not map_audit or map_pair_matches(boards)
    sdu_audit=any(e.get('periodic_sdu_audit') for e in manifest['expected_boards'].values())
    same_sdu=not sdu_audit or periodic_pair_matches(boards)
    service_audit=any(e.get('service_db_audit') for e in manifest['expected_boards'].values())
    same_service=not service_audit or service_db_pair_matches(boards)
    property_audit=any(e.get('service_properties_audit') for e in manifest['expected_boards'].values())
    same_properties=not property_audit or property_pair_matches(boards)
    config_audit=any(e.get('service_config_audit') and not e.get('service_channel_audit') for e in manifest['expected_boards'].values())
    same_config=not config_audit or config_pair_matches(boards)
    event_audit=any(e.get('service_event_audit') for e in manifest['expected_boards'].values())
    same_events=not event_audit or event_pair_matches(boards)
    event_map_audit=any(e.get('event_map_audit') for e in manifest['expected_boards'].values())
    same_event_maps=not event_map_audit or event_map_pair_matches(boards)
    configured_audit=any(e.get('service_channel_audit') for e in manifest['expected_boards'].values())
    pcm_audit=any(e.get('pcm_session_audit') for e in manifest['expected_boards'].values())
    channel_pair=pcm_session_pair_matches if pcm_audit else channel_pair_matches
    same_channel=not configured_audit or (all(e.get('service_channel_audit') for e in manifest['expected_boards'].values()) and channel_pair(boards))
    pcm_flags=not pcm_audit or (all(e.get('pcm_session_audit') for e in manifest['expected_boards'].values()) and
        len({(selected(e),source_lead(e)) for e in manifest['expected_boards'].values()})==1)
    result={'scope':'two-board standard control transactions and native cleanup; optional normal IOB lifecycle / periodic PCM PDU exercise; NOT full PCM service/M1/security/full SLE regression',
            'pass':len(boards)==2 and all(b['pass'] for b in boards.values()) and opposite_roles and same_iob and same_map and same_transaction and same_sdu and same_service and same_properties and same_config and same_events and same_event_maps and same_channel and pcm_flags,
            'public_pcm_pair_matches':same_channel if pcm_audit else None,
            'configured_channel_pair_matches':same_channel if configured_audit else None,
            'service_event_pair_matches':same_events if event_audit else None,
            'service_config_pair_matches':same_config if config_audit else None,
            'service_db_pair_matches':same_service if service_audit else None,
            'property_pair_matches':same_properties if property_audit else None,
            'periodic_counter_pair_matches':same_sdu if sdu_audit else None,
            'native_map_transaction_matches':same_transaction if map_audit else None,
            'iob_event_maps_match':same_event_maps if event_map_audit else None,
            'iob_start_maps_match':same_map if establish else None,
            'iob_reject_payload_matches':same_iob if iob_audit else None,
            'opposite_native_roles':opposite_roles if role_audit else None,'boards':boards}
    if any(e.get('pcm_reconfigure_experiment') for e in manifest['expected_boards'].values()):
        from pcm_reconfigure_evidence import reconfiguration_pair_observation
        result['reconfiguration_pair_observation']=reconfiguration_pair_observation(boards)
    injection=manifest.get('fault_injection')
    if injection:
        result['fault_pool_observation']={}
        for sn in manifest['expected_boards']:
            if sn==injection.get('serial'):continue
            raw=(out/f'{sn}.uart.bin').read_bytes()[manifest.get('reset_offsets',{}).get(sn,0):]
            observation=fault_pool_checks(raw)
            observation['checks']['actual_peer_reset']=injection.get('executed') is True and injection.get('exit')==0
            observation['pass']=all(observation['checks'].values())
            result['fault_pool_observation'][sn]=observation
            if b'fault_deadline=1' in raw or b'[AUDIOPCM] FAULT_DEADLINE ' in raw:
                timer=fault_deadline_checks(raw)
                timer['checks']['actual_peer_reset']=observation['checks']['actual_peer_reset']
                timer['pass']=all(timer['checks'].values())
                result.setdefault('fault_deadline_observation',{})[sn]=timer
        # Deliberately do not modify result['pass']: normal protocol gates stand.
    destination=out/'control-result.json' if result_path is None else Path(result_path)
    if write_result:destination.write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path)
    p.add_argument('--output',type=Path,help='write a separate reanalysis result, preserving the original campaign verdict')
    p.add_argument('--read-only',action='store_true',help='recompute without writing any result file')
    a=p.parse_args()
    if a.read_only and a.output:p.error('--read-only cannot write --output')
    r=analyze(a.run,result_path=a.output,write_result=not a.read_only)
    print(json.dumps(r,indent=2));raise SystemExit(0 if r['pass'] else 1)
