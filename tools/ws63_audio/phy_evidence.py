#!/usr/bin/env python3
"""Offline explicit PSK4M wire/native observation; does not change control verdict."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from pcm_profile import expected_wire, campaign_profile,format_contract,event_margin,EVENT_PROFILES
from secure_pcm_evidence import _row, campaign_child_epoch, campaign_boot_epoch, child_install_observation
from syncword_reference import encode, valid
from pcm_observation_evidence import layered_pcm_observation,pcm_storage_observation,pcm_open_preflight_observation,pcm1440_observation,native_rx_flow_observation
from rx_event_evidence import native_rx_events_observation
from pcm_observation_evidence import native_tx_counter_observation,native_tx_origin_observation,source_credit_observation,radio_task_clock_observation
from rx_identity_evidence import rx_identity_observation,rx_task_window_observation
from tx_acceptance_evidence import acceptance_observation,copy_observation
from service_timing_evidence import service_timing_observation,failed_service_timing_observation
from wake_budget_evidence import wake_observation,rejection_observation


def field_observation(data, role,pcm1440=False,pcm_format=None,wide_event=False,margin_mode=None,timing_required=False,service_timing=False,*,body_delays_us=None):
    if type(pcm1440) is not bool:raise ValueError('explicit1440B session flag required')
    if type(timing_required) is not bool or timing_required and not pcm1440:
        raise ValueError('explicit1440B raw timing observation flag required')
    if body_delays_us is not None and (type(body_delays_us) is not tuple or len(body_delays_us)!=2 or
        any(type(v) is not int or not 0<v<=20000 or v%125 for v in body_delays_us) or
        body_delays_us[1]>=10000 or pcm1440 or timing_required or service_timing or wide_event or margin_mode not in (None,'none')):
        raise ValueError('periodic320B BODY requires explicit aligned A/R and unchanged PSK4M geometry')
    selected={'pcm_1440_wide_event_experiment':wide_event}
    if margin_mode is not None:selected['pcm_1440_event_margin']=margin_mode
    margin=event_margin(selected)
    if margin!='none' and not pcm1440:raise ValueError('explicit1440B event-margin selection required')
    names='result generation profile checks mismatches format_tx format_rx bw_tx bw_rx sed92 sed126 sed154 sed168 sync0 sync1 sync2 sync3 irq'
    p=_row(data,'PHY_OBSERVE',names)
    g=_row(data,'PUBLICATION_GUARD','generation epoch result checks stage published expected_ref current_ref anchor clock lead expected_coarse expected_fine projected_coarse projected_fine irq')
    child=child_install_observation(data,role)
    c=child['records']['child']
    # Require the complete task record, not a substring assembled across rows.
    wire=re.findall(rb'\[AUDIOCTRL\] SERVICE_CHANNEL_READY generation=(\d+) epoch=(\d+) role=([01]) handle=\d+ associated=3 tx=1 rx=1 observed_generation=\d+ status=\d+ irq=0 wire=([0-9a-f]{112}) map=[0-9a-f]{20}\r?\n',data)
    checks={'single_phy_record':p is not None,'normal_child_retirement':child['observation_pass'],
            'single_ready_wire':len(wire)==data.count(b'SERVICE_CHANNEL_READY ')==1,
            'owned_profile':False,'installed_fields':False,'psk_syncword':False,'exact_wire':False,
            'publication_complete':False,'publication_projection':False,'publication_lead':False}
    if body_delays_us is not None:
        ready_owner=_row(data,'SERVICE_CHANNEL_READY','generation epoch role handle',subsystem='CTRL')
        checks['BODY_readback_handle']=bool(p and c and ready_owner and
            type(p.get('handle')) is int and p['handle']==c['iob']==ready_owner['handle'] and
            p['generation']==ready_owner['generation']==c['generation'] and
            ready_owner['epoch']==c['epoch'] and ready_owner['role']==role)
    if p and c:
        checks['owned_profile']=(p['result']==p['irq']==p['mismatches']==0 and p['profile']==1 and
            p['generation']==c['generation'] and 3<=p['checks']<2**32)
        registers=('sed92','sed126','sed154','sed168','sync0','sync1','sync2','sync3')
        checks['installed_fields']=(all(0<=p[k]<65536 for k in registers) and
            p['format_tx']==p['format_rx']==2 and p['bw_tx']==p['bw_rx']==4 and
            p['sed92']&0x6707==0x6404 and p['sed126']&0x3f==0x3b and
            p['sed154']&0xe000==0x4000 and p['sed168']&0xc00==0x800)
        if 0<c['id']<=0xffffff:
            word=encode(c['id'],1)
            checks['psk_syncword']=valid(word,1) and all(p['sync'+str(i)]==(word>>(16*i))&65535 for i in range(4))
        if len(wire)==1 and 0<c['id']<=0xffffff:
            gen,epoch,actual_role,payload=wire[0];binary=bytes.fromhex(payload.decode())
            expected=expected_wire(int.from_bytes(binary[2:6],'little'),psk4m=True,logical_id=c['id'],pcm1440=pcm1440,wide_event=wide_event,margin_mode=margin,service_timing=service_timing)
            if body_delays_us is not None:
                expected=expected[:15]+body_delays_us[0].to_bytes(3,'little')+body_delays_us[1].to_bytes(3,'little')+expected[21:]
            checks['exact_wire']=(int(gen)==c['generation'] and int(epoch)==c['epoch'] and int(actual_role)==role and
                binary==expected)
    if g and c:
        checks['publication_complete']=(g['generation']==c['generation'] and g['epoch']==c['epoch'] and
            g['result']==g['irq']==0 and g['checks']==2 and g['stage']==6 and g['published']==1 and
            0<g['expected_ref']<=g['current_ref']<2**32)
        checks['publication_projection']=(0<=g['expected_coarse']==g['projected_coarse']<2**30 and
            0<=g['expected_fine']==g['projected_fine']<125 and
            g['anchor']==(g['expected_coarse']-(4 if role else 0))&0x3fffffff)
        if not role and len(wire)==1:
            checks['publication_projection'] &= (g['expected_coarse']==int.from_bytes(bytes.fromhex(wire[0][3].decode())[2:6],'little') and g['expected_fine']==0)
        checks['publication_lead']=(0<=g['clock']<2**30 and 0<=g['anchor']<2**30 and
            9<=g['lead']<=8000 and g['lead']==(g['anchor']-g['clock'])&0x3fffffff)
    timing=None
    if timing_required:
        timing=_row(data,'RADIO_BUDGET','result generation handle checks role valid env_group env_event env_first env104 env108 env_events sed100 sed156 sed98 sed62 sed91 irq',subsystem='PCM')
        _,first,second=EVENT_PROFILES[margin];event=first+second;reserve=event+(4 if role else 0)
        checks['raw_timing_matches']=bool(timing and p and c and
            timing['result']==timing['irq']==0 and timing['valid']==1 and timing['role']==role and
            timing['generation']==p['generation']==c['generation'] and
            timing['handle']==p.get('handle')==c['iob'] and timing['checks']==p['checks'] and
            timing['env_group']==80 and timing['env_event']==event and timing['env_first']==first and
            timing['env104']==timing['env108']==reserve and timing['env_events']==1 and
            timing['sed100']==event and timing['sed156']&511==first and
            timing['sed98']==0x1101 and timing['sed62']&8191==1 and 0<=timing['sed91']<256 and
            all(0<=timing[k]<65536 for k in ('sed100','sed156','sed98','sed62')))
    result={'scope':'requested wire and bounded native readback with child retirement; NOT RF certification, throughput, latency, recovery or M4/M5 acceptance',
            'register_observation_pass':all(checks.values()),'checks':checks,'phy':p,'child':child,'publication':g,
            'open_preflight':pcm_open_preflight_observation(data,c['generation'],c['epoch'])
                if c and all(0<c[k]<2**32 for k in ('generation','epoch')) else None,
            'pcm1440':pcm1440_observation(data,role,pcm_format) if pcm1440 else None,
            'reference_advance_exercised':bool(g and g['current_ref']>g['expected_ref']),
            'wire':wire[0][3].decode() if len(wire)==1 else None,'full_acceptance':False}
    # Historical manifests retain their exact output and verdict. Only an
    # explicit new build contract requires the new raw record; never generate
    # installed values by re-encoding the requested wire row.
    if timing_required:
        result['timing_observation']=timing
        result['timing_uninterpreted_fields']=['sed91']
        # Installation writes sed91=NSE, but the last runtime observation can
        # differ (first2 hardware:0 on both roles). It is NOT an invariant
        # installed-NSE mirror. Preserve the raw byte without assigning a
        # counter meaning; compare NSE through env346/SED62, not this byte.
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('run',type=Path);args=p.parse_args()
    campaign=args.run/'campaign.json';manifest=json.loads(campaign.read_text());expected=manifest['expected_boards']
    campaign_profile(expected)
    if len(expected)!=2 or not all(b.get('pcm_psk4m_experiment') is True for b in expected.values()):
        p.error('two explicit PSK4M candidate builds required; never infer the candidate from UART')
    boards={}
    for serial,b in expected.items():
        role=b['node']-1;uart=args.run/(serial+'.uart.bin')
        boot_data=None;selection=None
        # Storage is a separate observation even if the later OPEN fails.
        # Boot selection flags that failure; strict PHY/child still rejects it.
        try:
            boot_data,selection=campaign_boot_epoch(uart,campaign,role)
            reset=uart.read_bytes()[selection['reset_offset']:]
            storage=pcm_storage_observation(reset,b.get('pcm_pool_capacity_bytes',640),
                'pcm1440-experimental' if b.get('pcm_1440_session_experiment',False) else 'unchanged')
            storage['selection']=selection
        except (ValueError,KeyError) as error:
            storage={'observation_pass':False,'error':str(error),'full_acceptance':False}
        try:
            data,provenance=campaign_child_epoch(uart,campaign,role)
            large=b.get('pcm_1440_session_experiment',False)
            boards[serial]=dict(field_observation(data,role,large,format_contract(b) if large else None,
                                b.get('pcm_1440_wide_event_experiment',False),b.get('pcm_1440_event_margin'),
                                b.get('pcm_native_radio_timing_observation',False),b.get('pcm_service_timing_experiment',False)),provenance=provenance,
                                layered_pcm=layered_pcm_observation(data,role))
        except (ValueError,KeyError) as error:
            boards[serial]={'register_observation_pass':False,'error':str(error)}
            if (b.get('pcm_1440_session_experiment') is True and boot_data is not None and
                selection.get('has_failure_or_exception') is True):
                # Keep the normal-child rejection above. A failed epoch can
                # still contain real callbacks/CRC witnesses; expose them as
                # failed-capture diagnostics, never as a successful lifetime.
                boards[serial]['failed_capture']={
                    'scope':'recorded failed boot diagnostics; NOT normal retirement or pair acceptance',
                    'selection':selection,'full_acceptance':False,
                    'pcm1440':pcm1440_observation(boot_data,role,format_contract(b)),
                    'layered_pcm':layered_pcm_observation(boot_data,role)}
                if b.get('pcm_service_timing_experiment') is True:
                    boards[serial]['failed_capture']['service_timing']=failed_service_timing_observation(boot_data,role,b.get('pcm_source_budget_experiment',False),b.get('pcm_controller_clock_provider_version',0))
        boards[serial]['storage']=storage
        if b.get('pcm_crypto_identity_cache_version',0)==1:
            from secure_pcm_evidence import identity_cache_observation
            boards[serial]['identity_cache']=identity_cache_observation(boot_data or b'')
        elif b'[AUDIOCTRL] CRYPTO_IDENTITY_CACHE ' in (boot_data or b''):
            raise ValueError('undeclared crypto identity cache record')
        if b.get('pcm_native_rx_flow_observation') is True and boot_data is not None:
            boards[serial]['native_rx_flow']=dict(native_rx_flow_observation(boot_data),selection=selection)
        if b.get('pcm_native_rx_event_observation') is True and boot_data is not None:
            boards[serial]['native_rx_events']=dict(native_rx_events_observation(boot_data,role),selection=selection)
        if any(b.get(k) is True for k in ('pcm_tx_counter_window_audit','pcm_tx_origin_audit','pcm_radio_task_clock_audit','pcm_rx_identity_audit')):
            # The formal executable profiles STILL admit new=1. A future
            # multi-PDU build must version its metadata/SDU mapping separately.
            child=boards[serial].get('child',{}).get('records',{}).get('child')
            if child and type(child.get('generation')) is int and 0<child['generation']<2**32:
                if b.get('pcm_tx_counter_window_audit') is True:
                    boards[serial]['native_tx_counter']=dict(native_tx_counter_observation(boot_data or b'',1,child['generation']),selection=selection)
                if b.get('pcm_tx_origin_audit') is True:
                    boards[serial]['native_tx_origin']=dict(native_tx_origin_observation(boot_data or b'',child['generation']),selection=selection)
                if b.get('pcm_radio_task_clock_audit') is True:
                    boards[serial]['radio_task_clock']=dict(radio_task_clock_observation(boot_data or b'',child['generation'],role),selection=selection)
                if b.get('pcm_rx_identity_audit') is True:
                    wire=boards[serial].get('wire')
                    if wire:
                        boards[serial]['rx_identity']=dict(rx_identity_observation(boot_data or b'',child['generation'],child['epoch'],role,bytes.fromhex(wire)),selection=selection)
                    else:boards[serial]['rx_identity']={'observation_pass':False,'error':'no owned accepted wire','full_acceptance':False}
                if b.get('pcm_rx_task_window_audit') is True:
                    wire=boards[serial].get('wire')
                    if wire:
                        boards[serial]['rx_task_window']=dict(rx_task_window_observation(boot_data or b'',child['generation'],child['epoch'],role,bytes.fromhex(wire),b.get('pcm_controller_clock_provider_version',0)),selection=selection)
                    else:boards[serial]['rx_task_window']={'observation_pass':False,'error':'no owned accepted wire','full_acceptance':False}
                if b.get('pcm_source_credit_audit') is True:
                    scope=_row(boot_data or b'','TX_STARTUP_SCOPE','parent generation count irq','PCM')
                    if scope and scope['parent']==child['generation'] and 0<scope['generation']<2**32:
                        boards[serial]['source_credit']=dict(source_credit_observation(boot_data or b'',child['generation'],scope['generation']),selection=selection)
                    else:boards[serial]['source_credit']={'observation_pass':False,'error':'no owned stream scope','full_acceptance':False}
                if b.get('pcm_tx_acceptance_audit') is True:
                    scope=_row(boot_data or b'','TX_STARTUP_SCOPE','parent generation count irq','PCM')
                    if scope and scope['parent']==child['generation'] and 0<scope['generation']<2**32:
                        boards[serial]['tx_acceptance']=dict(acceptance_observation(boot_data or b'',child['generation'],scope['generation'],b['pcm_sdu_bytes']),selection=selection)
                    else:boards[serial]['tx_acceptance']={'observation_pass':False,'error':'no owned native acceptance stream','full_acceptance':False}
                if b.get('pcm_tx_checked_copy_experiment') is True:
                    boards[serial]['tx_copy']=dict(copy_observation(boot_data or b'',child['generation']),selection=selection)
                if b.get('pcm_service_timing_experiment') is True:
                    stream=_row(boot_data or b'','TX_STARTUP_SCOPE','parent generation count irq','PCM')
                    wire=boards[serial].get('wire')
                    if stream and stream['parent']==child['generation'] and stream['irq']==0 and wire:
                        boards[serial]['service_timing']=dict(service_timing_observation(boot_data or b'',
                            child['generation'],stream['generation'],child['epoch'],role,bytes.fromhex(wire),b.get('pcm_source_budget_experiment',False),b.get('pcm_controller_clock_provider_version',0)),selection=selection)
                        if b.get('pcm_wake_budget_audit') is True:
                            boards[serial]['wake_budget']=dict(wake_observation(boot_data or b'',stream['generation']),selection=selection)
                            boards[serial]['service_rejections']=dict(rejection_observation(boot_data or b'',child['generation'],
                                stream['generation'],role,bytes.fromhex(wire),b.get('pcm_tx_rejection_semantics_version',0),
                                b.get('pcm_clock_failure_capture_version',0),b.get('pcm_clock_deadline_policy_version',0),b.get('pcm_controller_clock_provider_version',0),b.get('pcm_sdu_receipt_version',0)),selection=selection)
                    else:boards[serial]['service_timing']={'observation_pass':False,'error':'no owned service stream/wire','full_acceptance':False}
                late=b.get('pcm_late_complete_version',0)
                if late or any(tag in (boot_data or b'') for tag in (b'LATE_COMPLETE_POLICY ',b'PERIODIC_LATE_POLICY ',b'R1_FAILURE_SCOPE version=2')):
                    from service_timing_evidence import late_complete_observation
                    stream=_row(boot_data or b'','TX_STARTUP_SCOPE','parent generation irq','PCM')
                    if type(late) is int and late==1 and stream and stream['parent']==child['generation'] and stream['irq']==0:
                        boards[serial]['late_complete']=dict(late_complete_observation(boot_data or b'',child['generation'],
                            stream['generation'],b.get('pcm_late_response_us'),b.get('pcm_late_clock_error_us'),
                            b.get('pcm_late_retirement_version',0)),selection=selection)
                    else:boards[serial]['late_complete']={'observation_pass':False,'error':'undeclared policy or missing owner','full_acceptance':False}
            else:
                for flag,key in (('pcm_tx_counter_window_audit','native_tx_counter'),('pcm_tx_origin_audit','native_tx_origin'),('pcm_source_credit_audit','source_credit'),('pcm_radio_task_clock_audit','radio_task_clock'),('pcm_rx_identity_audit','rx_identity'),('pcm_rx_task_window_audit','rx_task_window')):
                    if b.get(flag) is True:boards[serial][key]={'observation_pass':False,'error':'no owned child generation','full_acceptance':False}
        rx_status=b.get('pcm_rx_status_version',0)
        if rx_status or b'RX_STATUS' in (boot_data or b'') or b'rx_status=' in (boot_data or b''):
            from pcm_session_evidence import rx_status_observation
            child=boards[serial].get('child',{}).get('records',{}).get('child',{})
            boards[serial]['rx_status']=dict(rx_status_observation(boot_data or b'',rx_status,child.get('generation'),child.get('iob')),selection=selection)
        flush=b.get('pcm_tx_flush_version',0)
        if flush or b'TX_FLUSH_POLICY ' in (boot_data or b''):
            from service_timing_evidence import tx_flush_observation
            boards[serial]['tx_flush']=dict(tx_flush_observation(boot_data or b'',flush),selection=selection)
    result={'scope':__doc__,'boards':boards,'register_pair_pass':all(b['register_observation_pass'] for b in boards.values()),
            'full_acceptance':False,'campaign_sha256':hashlib.sha256(campaign.read_bytes()).hexdigest()}
    result['storage_pair_match']=all(b.get('storage',{}).get('observation_pass',False) for b in boards.values())
    if any('late_complete' in b for b in boards.values()):
        result['late_complete_pair_accounted']=all(b.get('late_complete',{}).get('observation_pass',False) for b in boards.values())
    if any('rx_status' in b for b in boards.values()):
        result['rx_status_pair_observed']=all(b.get('rx_status',{}).get('observation_consistent',False) for b in boards.values())
    if any('tx_flush' in b for b in boards.values()):
        result['tx_flush_pair_observed']=all(b.get('tx_flush',{}).get('observation_pass',False) for b in boards.values())
    if all(b.get('pcm_crypto_identity_cache_version',0)==1 for b in expected.values()):
        result['identity_cache_pair_observed']=all(b.get('identity_cache',{}).get('observation_pass',False) for b in boards.values())
    if all(b.get('pcm_tx_counter_window_audit') is True for b in expected.values()):
        result['tx_counter_pair_observed']=all(b.get('native_tx_counter',{}).get('observation_pass',False) for b in boards.values())
    if all(b.get('pcm_tx_origin_audit') is True for b in expected.values()):
        result['tx_origin_pair_observed']=all(b.get('native_tx_origin',{}).get('observation_pass',False) for b in boards.values())
    if all(b.get('pcm_source_credit_audit') is True for b in expected.values()):
        result['source_credit_pair_integrity']=all(b.get('source_credit',{}).get('observation_pass',False) for b in boards.values())
    if all(b.get('pcm_radio_task_clock_audit') is True for b in expected.values()):
        result['radio_task_clock_pair_observed']=all(b.get('radio_task_clock',{}).get('observation_pass',False) for b in boards.values())
    if all(b.get('pcm_rx_identity_audit') is True for b in expected.values()):
        result['rx_identity_pair_observed']=all(b.get('rx_identity',{}).get('observation_pass',False) for b in boards.values())
    if all(b.get('pcm_rx_task_window_audit') is True for b in expected.values()):
        result['rx_task_window_pair_observed']=all(b.get('rx_task_window',{}).get('observation_pass',False) for b in boards.values())
    if all(b.get('pcm_tx_acceptance_audit') is True for b in expected.values()):
        result['tx_acceptance_pair_observed']=all(b.get('tx_acceptance',{}).get('observation_pass',False) for b in boards.values())
    if all(b.get('pcm_tx_checked_copy_experiment') is True for b in expected.values()):
        result['tx_copy_pair_observed']=all(b.get('tx_copy',{}).get('observation_pass',False) for b in boards.values())
    if all(b.get('pcm_service_timing_experiment') is True for b in expected.values()):
        result['service_timing_pair_observed']=all(b.get('service_timing',{}).get('observation_pass',False) for b in boards.values())
    if all(b.get('pcm_wake_budget_audit') is True for b in expected.values()):
        result['wake_budget_pair_observed']=all(b.get('wake_budget',{}).get('observation_pass',False) for b in boards.values())
        result['rejection_pair_observed']=all(b.get('service_rejections',{}).get('observation_pass',False) for b in boards.values())
    result['preflight_pair_pass']=all(bool(b.get('open_preflight') and b['open_preflight'].get('observation_pass'))
                                      for b in boards.values())
    result['pcm1440_pair_observed']=all(bool(b.get('pcm1440') and b['pcm1440'].get('observation_pass'))
        for b in boards.values()) if all(b.get('pcm_1440_session_experiment',False) for b in expected.values()) else None
    directions=[]
    if (len(boards)==2 and all(b.get('layered_pcm',{}).get('accounting_consistent') for b in boards.values()) and
        {b['layered_pcm']['role'] for b in boards.values()}=={0,1} and
        len({b.get('wire') for b in boards.values()})==1 and all(b.get('wire') for b in boards.values())):
        for sender,board in boards.items():
            receiver=next(s for s in boards if s!=sender)
            tx=board['layered_pcm']['records']['TX_LEDGER']
            rx=boards[receiver]['layered_pcm']['records']
            directions.append({'sender':sender,'receiver':receiver,'sender_role':board['layered_pcm']['role'],
                'programmed':tx['programmed'],'peer_native_nonempty':rx['RX_NATIVE']['queued'],
                'count_difference':tx['programmed']-rx['RX_NATIVE']['queued'],
                'peer_native_error_descriptors':rx['RX_NATIVE']['errors'],
                'peer_formal_callbacks':rx['END']['received'],'peer_valid_consumption':rx['END']['consumed'],
                'scope':'aggregate count comparison only; NOT per-SDU loss attribution or delivery ratio denominator'})
    result['direction_counts']=directions
    original=args.run/'control-result.json'
    if original.exists():
        control=json.loads(original.read_text());result['original_control_sha256']=hashlib.sha256(original.read_bytes()).hexdigest()
        result['original_control_pass']=control.get('pass')
        result['formal_pcm_pair_samples_match']=control.get('public_pcm_pair_matches')
        result['formal_pcm_observations']={s:b.get('pcm_session') for s,b in control.get('boards',{}).items()}
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['register_pair_pass'] and result['pcm1440_pair_observed'] is not False and
                     result.get('tx_counter_pair_observed',True) and result.get('tx_origin_pair_observed',True) and
                     result.get('source_credit_pair_integrity',True) and result.get('radio_task_clock_pair_observed',True) and
                     result.get('rx_identity_pair_observed',True) and result.get('rx_task_window_pair_observed',True) and
                     result.get('tx_acceptance_pair_observed',True) and result.get('tx_copy_pair_observed',True) and
                     result.get('service_timing_pair_observed',True) and result.get('wake_budget_pair_observed',True) and
                     result.get('rejection_pair_observed',True) and result.get('identity_cache_pair_observed',True) and
                     result.get('tx_flush_pair_observed',True) and result.get('rx_status_pair_observed',True) else 1)


if __name__=='__main__':main()
