#!/usr/bin/env python3
"""Read-only verification of the explicitly diagnostic native fragment fixture.

No flashing/reset. A passing result is NOT RF fragmentation or PCM acceptance.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
from pcm_session_evidence import pcm_boot_epoch


def check_trace(raw):
    data,_=pcm_boot_epoch(raw)
    def row(marker):
        found=list(re.finditer(rb'\[AUDIOCTRL\] '+marker+rb' ([^\r\n]*)\r?\n',data))
        return (dict((k.decode(),v.decode()) for k,v in re.findall(rb'(\w+)=([^\s]+)',found[0][1])),found[0].start()) if len(found)==1 else ({},-1)
    probe,p=row(b'HCI_FRAGMENT_PROBE')
    retired,r=row(b'HCI_FRAGMENT_RETIRED')
    result,e=row(b'HCI_FRAGMENT_PROBE_RESULT')
    hci,_=row(b'HCI_QUEUE_RETIRED')
    releases=list(re.finditer(rb'\[AUDIOPCM\] EVENT type=0 op=5 result=0 state=0 [^\r\n]*irq=0\r?\n',data))
    def integer(fields,key):
        try:return int(fields[key])
        except (KeyError,ValueError):return -1
    checks={
        'single_ordered_records':0<=p<r<e,
        'after_real_audio_release':len(releases)==1 and releases[0].start()<p,
        'diagnostic_first_fragment':all(probe.get(k)==v for k,v in {'retained':'1','payload_bytes':'4','fragment_flag':'1','scope':'native-only','irq':'0'}.items()),
        'native_nonempty_clear':integer(retired,'removes')>=1 and all(retired.get(k)==v for k,v in {'nonempty':'1','cleared':'1','faults':'0','scope':'single-link-removal','irq':'0'}.items()),
        'original_payload_and_node_free':all(result.get(k)==v for k,v in {'attempted':'1','retained':'1','payload_free':'1','node_free':'1','during_remove':'2','pass':'1','scope':'native-only','irq':'0'}.items()),
        'same_observed_host_task':integer(hci,'consumer')>0 and probe.get('tid')==retired.get('tid')==hci.get('consumer'),
        'hci_queue_quiet':all(hci.get(k)=='0' for k in ('pending','invalid','context_errors','rejected')),
        'no_audio_restart_after_injection':p>=0 and not re.search(rb'\[AUDIOPCM\] (?:SAMPLE |EVENT type=0 op=3 result=0 state=4 )',data[p:]),
    }
    return {'pass':all(checks.values()),'checks':checks,'probe':probe,'retirement':retired,'free_result':result,'hci':hci}


def verify(run):
    campaign=json.loads((run/'campaign.json').read_text())
    original=json.loads((run/'control-result.json').read_text())
    boards={};files={}
    def pin(p):files[str(p)]=hashlib.sha256(p.read_bytes()).hexdigest()
    pin(run/'campaign.json');pin(run/'control-result.json')
    for sn,expected in campaign['expected_boards'].items():
        uart=run/(sn+'.uart.bin');pin(uart);b=check_trace(uart.read_bytes())
        build=Path(expected['build']);manifest=json.loads((build/'manifest.json').read_text())
        pin(build/'manifest.json');pin(build/'ws63-audio-sign.bin')
        b['checks']['diagnostic_manifest']=expected.get('hci_fragment_probe') is True and manifest.get('hci_fragment_probe') is True
        b['checks']['firmware_hash_matches']=files[str(build/'ws63-audio-sign.bin')]==expected['image_sha256']==manifest['files']['ws63-audio-sign.bin']['sha256']
        b['checks']['not_pcm_acceptance']=original.get('pass') is False and original.get('boards',{}).get(sn,{}).get('checks',{}).get('pcm_no_diagnostic_substitute') is False
        b['pass']=all(b['checks'].values());boards[sn]=b
    return {'scope':'diagnostic native retention/deallocation only; NOT RF fragmentation, PCM delivery, automatic recovery or M0-M5 acceptance',
            'pass':len(boards)==2 and all(b['pass'] for b in boards.values()),'boards':boards,'files':files,
            'original_combined_pcm_pass':original.get('pass'),'verifier_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path);parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args();result=verify(args.run)
    with args.output.open('x') as out:json.dump(result,out,indent=2);out.write('\n')
    print(json.dumps({'pass':result['pass'],'scope':result['scope']}))
    raise SystemExit(0 if result['pass'] else 1)


if __name__=='__main__':main()
