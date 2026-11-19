#!/usr/bin/env python3
"""Read-only running PCM phase/old-prefix observations; not full PCM/AUTO acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from empty_update_evidence import board as common_board,pair,rows
from channel_map_evidence import campaign as map_campaign
from event_fence_evidence import campaign as fence_campaign
from pcm_profile import campaign_profile,selected,periodic_body_capture_profile
from update_install_evidence import linked
from verify_evidence import verify
from secure_pcm_evidence import campaign_boot_epoch

PREFIX=('version index generation rx_epoch cookie through wire native_next native_tx old_queued old_inflight old_done '
        'old_collected later_queued later_inflight later_done rx_old rx_later tx_before tx_after rx_before rx_after '
        'formal_group formal_us irq').split()


def selected_uart(path,serial,expected):
    """Use the SAME reset/PCM epoch as the map, resource and callback readers.

    The common PCM reader selects PCM BOOT, before AUDIOCTRL BOOT, and checks
    the entire reset slice for failures (including bytes before PCM BOOT).
    Cutting again at the control marker changes its evidence identity. Keep
    the common selector's separate failure flag and raw hash.
    """
    if type(expected.get('node')) is not int or expected['node'] not in (1,2):
        raise ValueError('typed PCM node required')
    path=Path(path)
    return campaign_boot_epoch(path/(serial+'.uart.bin'),path/'campaign.json',expected['node']-1)


def board(data,identity,open_wire,*,sdu,reservation_us,retirement_version=0,body_return_version=0):
    if type(body_return_version) is not int or body_return_version not in (0,1) or body_return_version and retirement_version!=2:
        raise ValueError('BODY deferred return requires exact application-return contract')
    if type(retirement_version) is not int or retirement_version not in (0,1,2):
        raise ValueError('typed post-retirement witness version required')
    result=common_board(data,identity,open_wire,media=True,sdu=sdu,reservation_us=reservation_us)
    checks=result['checks'];checks['media_prefix_and_supply']=False
    try:
        p=rows(data,'IOB_UPDATE_MEDIA_PREFIX',PREFIX+(['barrier_us'] if retirement_version else []));result['prefix']=p
        checks['media_prefix_and_supply']=(len(p)==2 and [x['index'] for x in p]==[0,1] and
            len({x['generation'] for x in p})==len({x['rx_epoch'] for x in p})==len({x['cookie'] for x in p})==1 and
            all(x['version']==(retirement_version+1) and x['irq']==0 and 0<x['generation']<2**32 and 0<x['cookie']<2**32 and
                0<x['rx_epoch']==q['rx_epoch']<2**32 and x['through']==n['last_old'] and
                x['through']<x['wire']<2**39 and x['native_next']==x['native_tx']==x['wire']+1 and
                x['old_queued']==x['old_inflight']==x['old_done']==x['rx_old']==0 and x['old_collected']==1 and
                0<=x['later_queued']+x['later_inflight']+x['later_done']<=2 and
                all(x[k]>=0 for k in ('later_queued','later_inflight','later_done')) and 0<=x['rx_later']<=12 and
                0<=x['tx_before']<x['tx_after']<2**32 and 0<=x['rx_before']<x['rx_after']<2**32 and
                q['origin']<=x['formal_group']<2**39 and 0<n['programmed_us']<=x['formal_us']<=q['radio_us']
                for x,q,n in zip(p,result['applied'],result['native'])))
        if retirement_version:
            checks['post_retirement_formal_witness']=(len(p)==2 and all(
                0<q['completed_us']<=x['barrier_us']<=x['formal_us']<=q['radio_us']<2**64
                for x,q in zip(p,result['applied'])))
    except (ValueError,KeyError,TypeError) as error:result['media_error']=str(error)
    result['retirement_version']=retirement_version
    result['application_return_witness_available']=retirement_version==2
    result['observation_pass']=bool(result['observation_pass'] and checks['media_prefix_and_supply'] and
        (not retirement_version or checks.get('post_retirement_formal_witness',False)))
    result['application_return_witness']=retirement_version==2 and result['observation_pass']
    if body_return_version:
        q=rows(data,'IOB_UPDATE_BODY_RETURN','version index generation rx_epoch group queued_us checked_us scope irq'.split(),strings=('scope',))
        result['body_return']=q
        checks['BODY_deferred_formal_return']=(len(q)==2 and data.count(b'scope=exact-core-return-query-not-callback-timestamp irq=0')==2 and
            all(a['version']==1 and a['index']==i and a['generation']==p['generation'] and a['rx_epoch']==p['rx_epoch'] and
                a['group']==p['formal_group'] and p['barrier_us']<=a['queued_us']<=a['checked_us']==p['formal_us'] and a['irq']==0
                for i,(a,p) in enumerate(zip(q,result.get('prefix',[])))) and len(result.get('prefix',[]))==2)
        result['observation_pass']=bool(result['observation_pass'] and checks['BODY_deferred_formal_return'])
        result['application_return_witness']=result['observation_pass']
        result['formal_time_scope']='queued/checked bound a matching callback-return observation; checked is not its precise timestamp or E2E latency'
    result['pcm_acceptance']=result['auto_acceptance']=False
    return result


def campaign(path):
    path=Path(path);meta=json.loads((path/'campaign.json').read_text())
    body=any(b.get('pcm_body_media_update_version',0) for b in meta['expected_boards'].values())
    (periodic_body_capture_profile if body else campaign_profile)(meta['expected_boards'])
    maps=map_campaign(path);fences=fence_campaign(path);boards={};selection={}
    for serial,expected in meta['expected_boards'].items():
        build=Path(expected['build']);m=json.loads((build/'manifest.json').read_text())
        if (not verify(build/'manifest.json','build')['pass'] or
            type(expected.get('iob_media_update_phase_version')) is not int or expected['iob_media_update_phase_version']!=1 or
            type(m.get('iob_media_update_phase_version')) is not int or m.get('iob_media_update_phase_version')!=1 or
            type(m.get('iob_update_empty_phase_version')) is not int or m.get('iob_update_empty_phase_version')!=0 or
            m.get('pcm_session_audit') is not True):raise ValueError('explicit verified running-media update builds required')
        version=m.get('service_channel_selected_parent_version',0)
        if (type(version) is not int or version not in ((2,) if body else (0,1)) or
            type(expected.get('service_channel_selected_parent_version',0)) is not int or
            expected.get('service_channel_selected_parent_version',0)!=version):
            raise ValueError('typed matching selected-parent witness version required')
        retirement=m.get('iob_media_retirement_version',0)
        if (type(retirement) is not int or retirement not in (0,1,2) or
            type(expected.get('iob_media_retirement_version',0)) is not int or
            expected.get('iob_media_retirement_version',0)!=retirement):
            raise ValueError('typed matching post-retirement media witness version required')
        if body and (type(m.get('pcm_body_media_update_version')) is not int or m['pcm_body_media_update_version']!=1):
            raise ValueError('explicit BODY MEDIA build/expected scope mismatch')
        body_return=m.get('pcm_body_media_return_version',0)
        if type(body_return) is not int or body_return not in (0,1) or expected.get('pcm_body_media_return_version',0)!=body_return:
            raise ValueError('matching typed BODY callback-return version required')
        linked((build/'linked.asm').read_text(),media=True,selected_parent=bool(version),application_return=retirement==2,body_periodic=body,body_return=bool(body_return))
        data,proof=selected_uart(path,serial,expected);selection[serial]=proof
        if (proof['uart_sha256']!=maps['inputs'][serial]['raw_sha256'] or
            hashlib.sha256(data).hexdigest()!=maps['inputs'][serial]['selected_sha256']):raise ValueError('UART changed between reviews')
        identity=maps['boards'][serial]['header'];plan=maps['boards'][serial]['plan']
        opened=re.findall(rb'SERVICE_CHANNEL_READY [^\r\n]* wire=([0-9a-f]{112}) map=',data)
        if not identity or not plan or len(opened)!=1:raise ValueError('actual owner/plan and unique OPEN required')
        boards[serial]=board(data,identity,opened[0].decode(),sdu=selected(m)[1],reservation_us=plan['reservation'],retirement_version=retirement,body_return_version=body_return)
    paired=pair(boards)
    return dict(scope=__doc__,source=str(path.resolve()),inputs=maps['inputs'],boards=boards,
        selection=selection,original_control_pass=maps['original_control_pass'],initial_live_map=maps['pair']['observation_pass'],
        final_native_retirement=fences['observation_pass'],pair_phase_and_map_match=paired,
        observation_pass=maps['pair']['observation_pass'] and fences['observation_pass'] and paired and
            not any(p['has_failure_or_exception'] for p in selection.values()),
        full_acceptance=False,pcm_acceptance=False,auto_acceptance=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('campaign',type=Path);args=parser.parse_args()
    try:result=campaign(args.campaign)
    except (OSError,ValueError,KeyError,TypeError) as error:result=dict(observation_pass=False,error=str(error),full_acceptance=False)
    print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
