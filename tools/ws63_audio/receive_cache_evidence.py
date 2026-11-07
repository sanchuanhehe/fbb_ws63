#!/usr/bin/env python3
"""Selected SSAP/cache contract observation; no device access or latency waiver."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from pcm_profile import receive_cache_policy,format_contract
from secure_pcm_evidence import _row
from service_config_evidence import codec,qos,metadata


def configuration(raw,fmt,ms):
    if raw[:2]!=bytes((1,2)):raise ValueError('two-AP full CONFIGURE required')
    position=2;aps=[]
    for _ in range(2):
        if position+3>len(raw):raise ValueError('truncated AP header')
        ap=raw[position];n=int.from_bytes(raw[position+1:position+3],'little');position+=3
        if n!=67 or position+n>len(raw):raise ValueError('complete selected PCM/QoS/metadata required')
        item=raw[position:position+n];position+=n
        if (ap not in (1,2) or ap in aps or item[:37]!=b'\1'+codec(fmt['interval_us'],fmt) or
                item[37:53]!=b'\2'+qos(fmt['interval_us'],ms,fmt['sdu_bytes']) or
                not item[-1] or item[53:]!=b'\3'+metadata(item[-1])):
            raise ValueError('actual configuration differs from selected format/cache')
        aps.append(ap)
    if position!=len(raw) or set(aps)!={1,2}:raise ValueError('extra/duplicate AP data')
    return aps


def observation(data,build):
    result=dict(scope='selected build, accepted SSAP bytes, BOOT and bounded receive samples agree; not all-frame/physical latency acceptance',
                observation_pass=False,full_acceptance=False,configurations=[],samples=[],sent=[],served=[])
    try:
        policy=receive_cache_policy(build);fmt=format_contract(build)
        boot=_row(data,'BOOT','node bytes period_us buffer_us duration_us','PCM')
        if boot is None or boot['buffer_us']!=policy['buffer_us'] or boot['bytes']!=fmt['sdu_bytes'] or boot['period_us']!=fmt['interval_us']:
            raise ValueError('unique actual BOOT format/cache differs from build')
        node=build.get('node',build.get('control_node'))
        if node is not None and (type(node) is not int or node!=boot['node']):raise ValueError('BOOT node differs from explicit input')
        h=_row(data,'RECEIVE_CACHE_PROFILE','version buffer_ms irq','PCM')
        if policy['version']:
            if h is None or h['version']!=1 or h['buffer_ms']!=policy['buffer_ms'] or h['irq'] or h.get('source')!='build-profile':
                raise ValueError('explicit cache profile declaration missing/different')
        elif h is not None or b'] RECEIVE_CACHE_PROFILE ' in data:raise ValueError('unexpected experimental cache declaration')
        binding=_row(data,'PCM_CONFIG_BIND','generation','CTRL')
        ready=data.find(b'[AUDIOCTRL] SERVICE_CHANNEL_READY ')
        if binding is None or binding['generation']<=0 or ready<0:raise ValueError('single configured parent and normal native readiness required')
        for line in data.splitlines():
            if line.startswith(b'[AUDIOCTRL] SERVICE_LOCAL opcode=1 '):
                m=re.fullmatch(rb'\[AUDIOCTRL\] SERVICE_LOCAL opcode=1 error=0 request=([0-9a-f]+) response=010201000200 irq=0\r?',line)
                kind='local'
            elif line.startswith(b'[AUDIOCTRL] SERVICE_REMOTE_CALL opcode=1 '):
                m=re.fullmatch(rb'\[AUDIOCTRL\] SERVICE_REMOTE_CALL opcode=1 handle=\d+ value=([0-9a-f]+) irq=0\r?',line)
                kind='sent'
            elif line.startswith(b'[AUDIOCTRL] PCM_CONFIG_SERVE ') and b' request=01' in line:
                m=re.fullmatch(rb'\[AUDIOCTRL\] PCM_CONFIG_SERVE handle=\d+ error=0 ap1=7 ap2=7 request=([0-9a-f]+) response=010201000200 irq=0\r?',line)
                kind='served'
            else:continue
            if m is None:raise ValueError('malformed/rejected selected configuration record')
            if data.find(line)>=ready:raise ValueError('configuration evidence is not before native readiness')
            raw=bytes.fromhex(m[1].decode());aps=configuration(raw,fmt,policy['buffer_ms'])
            result['configurations'].append(dict(kind=kind,aps=aps,hex=raw.hex()))
            if kind in ('sent','served'):result[kind].append(raw.hex())
        if not result['configurations'] or not any(c['kind'] in ('local','served') for c in result['configurations']):
            raise ValueError('no actual accepted SSAP configuration evidence')
        fields='version parent generation frame seq metadata buffer_us complete_valid complete_before_us complete_after_us target_us dispatch_us callback_us consumed due_us consume_enter_us validated_us projection schedule_epoch mapping irq'
        for line in data.splitlines():
            if not line.startswith(b'[AUDIOPCM] RECEIVE_TIME '):continue
            sample=_row(line+b'\n','RECEIVE_TIME',fields,'PCM')
            if (sample is None or sample['version']!=1 or sample['buffer_us']!=policy['buffer_us'] or
                    sample['parent']!=binding['generation'] or
                    sample['metadata'] not in (2,3) or sample['complete_valid']!=1 or sample['irq'] or
                    not sample['complete_before_us']<=sample['complete_after_us']<=sample['callback_us'] or
                    sample['consumed'] not in (0,1)):
                raise ValueError('copied receive metadata inconsistent with accepted cache')
            sample=dict(sample,anchor_delta_us=sample['due_us']-sample['complete_before_us']-policy['buffer_us'] if sample['consumed'] else None)
            result['samples'].append(sample)
        if not 0<len(result['samples'])<=4:raise ValueError('bounded actual receive witnesses required')
        if build.get('pcm_timed_restart_version')==1 and {s['generation'] for s in result['samples']}!={1,2}:
            raise ValueError('both normal stream generations need actual cache witnesses')
        result.update(observation_pass=True,policy=policy,format=fmt,node=boot['node'])
    except (ValueError,KeyError,TypeError) as error:result['error']=str(error)
    return result


def pair(g_data,t_data,g_build,t_build):
    g,t=observation(g_data,g_build),observation(t_data,t_build)
    passed=(g['observation_pass'] and t['observation_pass'] and g['policy']==t['policy'] and g['format']==t['format'] and
        g['node']==1 and t['node']==2 and g['sent']==t['served'] and t['sent']==g['served'] and bool(g['sent'] or t['sent']))
    return dict(scope='normal peer CONFIGURE bytes plus each endpoint cache witnesses; no E2E/quality/recovery waiver',
        observation_pass=bool(passed),boards={'g':g,'t':t},full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('g_uart',type=Path);p.add_argument('t_uart',type=Path)
    p.add_argument('g_manifest',type=Path);p.add_argument('t_manifest',type=Path);a=p.parse_args()
    data=[p.read_bytes() for p in (a.g_uart,a.t_uart)];build=[json.loads(p.read_text()) for p in (a.g_manifest,a.t_manifest)]
    result=pair(*data,*build);result['inputs']={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (a.g_uart,a.t_uart,a.g_manifest,a.t_manifest)}
    print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1
if __name__=='__main__':raise SystemExit(main())
