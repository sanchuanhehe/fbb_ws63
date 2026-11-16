#!/usr/bin/env python3
"""Read-only same-ISO secure baseline STOP/START evidence, not M4/M5 acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import re

ID='version index point result parent generation native_epoch crypto_epoch rx_epoch acb handle role associated streaming receiving transmitting stopped before_us after_us'.split()
TX='version index point generation submitted programmed collected descriptor wire have used paused free queued inflight done index0 index1 offset0 offset1'.split()


def linked(disassembly):
    """Selected actual call edges only; no whole-path/runtime/crypto claim."""
    from build_audio import cold_control_call_witness as edge
    pairs=(('event','retained_capture'),
        ('retained_capture','audio_service_session_pcm_retained'),
        ('audio_service_session_pcm_retained','ws63_service_channel_retained'),
        ('ws63_service_channel_retained','ws63_native_tx_checkpoint_get'),
        ('ws63_service_channel_retained','ws63_native_iob_secure'),
        ('ws63_native_tx_checkpoint_get','__wrap_osal_irq_lock'),
        ('ws63_native_tx_checkpoint_get','__wrap_osal_irq_restore'))
    checks={f'{a}->{b}':edge(disassembly,a,b) for a,b in pairs}
    if not all(checks.values()):raise RuntimeError('retained restart checkpoint edge missing: '+str(checks))
    return dict(scope='selected linked task checkpoint/security/IRQ edges, not full call-chain, cipher or runtime proof',checks=checks)


def observation(data,version,windows):
    if type(version) is not int or version not in (0,1):raise ValueError('typed retained restart version required')
    result=dict(version=version,input_sha256=hashlib.sha256(data).hexdigest(),full_acceptance=False,
        cipher_or_nonce_proven=False,header_owner_proven=False,standard_sdu_identity_proven=False)
    if not version:return dict(result,selected=False,observation_pass=b'[AUDIOPCM] RETAINED_' not in data)
    def rows(tag,names):
        pat=rb'^\[AUDIOPCM\] RETAINED_'+tag.encode()+b' '+b' '.join(n.encode()+(rb'=(-?\d+)' if n=='result' else rb'=(\d+)') for n in names)+rb' irq=0\r?$'
        return [dict(zip(names,map(int,m))) for m in re.findall(pat,data,re.M)]
    scopes=rows('SCOPE','version capacity seen overflow'.split());ids=rows('ID',ID);tx=rows('TX',TX)
    order=re.findall(rb'^\[AUDIOPCM\] RETAINED_([A-Z]+) ',data,re.M)
    checks=dict(complete=(scopes==[dict(version=1,capacity=4,seen=4,overflow=0)] and len(ids)==len(tx)==4 and
        order==[b'SCOPE']+[v for _ in range(4) for v in (b'ID',b'TX')] and data.count(b'[AUDIOPCM] RETAINED_')==9),
        boundary_identity=False,retained_iso=False,native_resources=False,counter_continuity=False,window_binding=False)
    if not checks['complete']:return dict(result,selected=True,checks=checks,ids=ids,tx=tx,observation_pass=False)
    expected=[(0,0),(0,1),(1,0),(1,1)]
    checks['boundary_identity']=([(v['index'],v['point']) for v in ids]==expected and
        [(v['index'],v['point']) for v in tx]==expected and all(v['version']==1 and v['result']==0 and
            0<v['parent']<2**32 and 0<v['generation']<2**32 and 0<v['native_epoch']<2**32 and
            0<v['crypto_epoch']<2**32 and 0<v['rx_epoch']<2**32 and v['role'] in (0,1) and
            0<=v['acb']<65536 and 0<=v['handle']<65536 and v['acb']!=v['handle'] and
            v['stopped']==v['point'] and v['associated']==3 and
            v['streaming']==(0 if v['point'] else 3) and v['receiving']==v['transmitting']==1-v['point'] and
            0<v['before_us']<=v['after_us']<2**64 for v in ids))
    checks['retained_iso']=(all(tuple(v[k] for k in ('parent','native_epoch','crypto_epoch','acb','handle','role'))==
        tuple(ids[0][k] for k in ('parent','native_epoch','crypto_epoch','acb','handle','role')) for v in ids) and
        ids[0]['generation']==ids[1]['generation']<ids[2]['generation']==ids[3]['generation'] and
        ids[0]['rx_epoch']<=ids[1]['rx_epoch']<ids[2]['rx_epoch']<=ids[3]['rx_epoch'] and
        all(ids[i]['after_us']<=ids[i+1]['before_us'] for i in range(3)))
    checks['native_resources']=all(v['version']==1 and v['generation']==i['parent'] and v['paused']==i['point'] and
        v['free']==2 and v['queued']==v['inflight']==v['done']==0 and
        all(0<=v[k]<65536 for k in ('index0','index1','offset0','offset1')) and v['index0']!=v['index1'] and
        v['offset0']!=v['offset1'] and v['offset0']%4==v['offset1']%4==0 and
        all(v[k]==tx[0][k] for k in ('index0','index1','offset0','offset1')) and
        0<=v['programmed']<=v['submitted']==v['collected']<2**32 and v['have'] in (0,1) and
        0<=v['descriptor']<2**39 and 0<=v['wire']<2**39 and
        ((v['used']==1 and v['descriptor']==v['wire']+1) if v['have'] else
            v['used']==v['descriptor']==v['wire']==v['programmed']==0) for i,v in zip(ids,tx))
    checks['counter_continuity']=(all(tx[1][k]==tx[2][k] for k in
        ('submitted','programmed','collected','descriptor','wire','have','used')) and
        tx[1]['programmed']>tx[0]['programmed'] and tx[3]['programmed']>tx[2]['programmed'] and
        tx[1]['have']==tx[3]['have']==1 and tx[3]['wire']>tx[1]['wire'] and
        tx[3]['descriptor']>tx[1]['descriptor'] and
        all(tx[i]['submitted']<=tx[i+1]['submitted'] for i in range(3)))
    if len(windows)==2:
        checks['window_binding']=all(w['generation']==a['generation']==z['generation'] and w['parent']==a['parent'] and
            0<w['request_us']<=a['before_us']<=a['after_us']<=w['start_us'] and
            w['start_us']<=z['before_us']<=z['after_us']<=w['end_us'] for w,a,z in
            ((windows[0],ids[0],ids[1]),(windows[1],ids[2],ids[3])))
    return dict(result,selected=True,checks=checks,ids=ids,tx=tx,observation_pass=all(checks.values()))


def campaign(path):
    from pcm_profile import campaign_profile
    from secure_pcm_evidence import campaign_boot_epoch,child_install_observation
    from stop_tail_evidence import campaign as tail_campaign
    from channel_map_evidence import campaign as map_campaign
    path=Path(path);m=json.loads((path/'campaign.json').read_text());campaign_profile(m['expected_boards'])
    tails=tail_campaign(path);maps=map_campaign(path);boards={}
    for serial,e in m['expected_boards'].items():
        if e.get('pcm_retained_restart_version')!=1:raise ValueError('explicit retained secure baseline required')
        build=json.loads((Path(e['build'])/'manifest.json').read_text())
        if type(build.get('pcm_retained_restart_version')) is not int or build['pcm_retained_restart_version']!=1:
            raise ValueError('matching typed retained restart build required')
        data,selection=campaign_boot_epoch(path/(serial+'.uart.bin'),path/'campaign.json',e['node']-1)
        windows=tails['boards'][serial]['restart']['timing']['records']['CYCLE_TIME']
        proof=observation(data,1,windows)
        child=child_install_observation(data,proof['ids'][0]['role'] if proof.get('ids') else 0)
        c=child.get('records',{}).get('child');i=proof['ids'][0] if proof.get('ids') else {}
        bound=bool(c and child['observation_pass'] and all(c[k]==i.get(v) for k,v in
            (('generation','parent'),('epoch','crypto_epoch'),('acb','acb'),('iob','handle'),('role','role'))))
        boards[serial]=dict(selection=selection,retained=proof,child=child,child_identity_bound=bound,
            stop_and_callbacks=tails['boards'][serial],observation_pass=bool(proof['observation_pass'] and bound and
                tails['boards'][serial]['observation_pass'] and not selection['has_failure_or_exception']))
    original=json.loads((path/'control-result.json').read_text())
    return dict(scope='two completed secure320B streams reuse one local ISO/crypto owner, resources/counter continuity and formal callback witnesses only; no RF/cipher/recovery/quality/M5 acceptance',
        boards=boards,map_pair=maps['pair'],original_control_pass=original['pass'],
        observation_pass=bool(len(boards)==2 and maps['pair']['observation_pass'] and all(v['observation_pass'] for v in boards.values())),full_acceptance=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('campaign',type=Path);a=p.parse_args()
    try:q=campaign(a.campaign)
    except (OSError,ValueError,KeyError,TypeError,IndexError) as e:q=dict(error=str(e),observation_pass=False,full_acceptance=False)
    print(json.dumps(q,indent=2));raise SystemExit(0 if q['observation_pass'] else 1)
