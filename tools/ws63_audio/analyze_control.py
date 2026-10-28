#!/usr/bin/env python3
"""Offline strict control-path checks; never promotes a control result to PCM."""
import argparse
import json
from pathlib import Path
import re


def analyze(out):
    manifest=json.loads((out/'campaign.json').read_text()); boards={}
    for sn,expected in manifest['expected_boards'].items():
        path=out/f'{sn}.uart.bin'; raw=path.read_bytes() if path.exists() else b''
        marker=f'[AUDIOCTRL] BOOT ws63-audio-control-node-{expected["node"]}'.encode()
        raw=raw[manifest.get('reset_offsets',{}).get(sn,0):]
        start=raw.find(marker); data=raw[start:] if start>=0 else b''
        cleanup=re.findall(rb'END expected_rejection=1 bound=1 native_disconnect=1 detach_failed=0 rx=(\d+) tx=(\d+) scope=control-only',data)
        checks={
            'expected_boot':start>=0 and raw.count(b'[AUDIOCTRL] BOOT')==1,
            'no_failure':b'[AUDIOCTRL] FAIL' not in raw and b'APP|exception:' not in raw and 'error' not in manifest,
            'connected':bool(re.search(rb'CONNECTION id=\d+ state=1 reason=\d+ irq=0',data)),
            'info':bool(re.search(rb'INFO client=0 conn=\d+ status=0x0 mtu=251',data)),
            'discovery':bool(re.search(rb'DISCOVERY client=0 conn=\d+ status=0x(?:0|b|8000610b)\r?\n',data)),
            'native_bound':bool(re.search(rb'BOUND lcid=\d+ generation=1 host_tid=\d+',data)),
            'method_submitted':len(re.findall(rb'METHOD_SUBMIT lcid=\d+ handle=65535 accepted=1',data))==1,
            'method_peer_error':data.count(b'METHOD_COMPLETE ')==1 and len(re.findall(rb'METHOD_COMPLETE generation=1 handle=65535 result=-11 peer_error=4 len=0 expected_rejection=1 irq=0',data))==1,
            'native_cleanup':len(cleanup)==1 and all(int(n)>=2 for n in cleanup[0]),
        }
        native_role=None
        if expected.get('llcp_binding_audit'):
            binding=re.findall(rb'LLCP_BOUND acb=(\d+) role=([01]) generation=1 host_tid=15',data)
            checks['llcp_binding']=len(binding)==1
            checks['llcp_cleanup']=len(re.findall(rb'LLCP_END close=0 destroyed=1 queued=0 submitted=0 received=0',data))==1
            checks['llcp_fault_context']=len(re.findall(rb'LLCP_EVENT generation=1 event=3 opcode=0 result=-3 irq=0',data))==1 and data.count(b'LLCP_EVENT ')==1
            if len(binding)==1: native_role=int(binding[0][1])
        boards[sn]={'node':expected['node'],'native_role':native_role,'checks':checks,'pass':all(checks.values())}
    role_audit=any(e.get('llcp_binding_audit') for e in manifest['expected_boards'].values())
    opposite_roles=not role_audit or sorted(b['native_role'] for b in boards.values() if b['native_role'] is not None)==[0,1]
    result={'scope':'two-board standard invalid-handle method round trip and native cleanup; NOT PCM/ISO/full SLE regression',
            'pass':len(boards)==2 and all(b['pass'] for b in boards.values()) and opposite_roles,
            'opposite_native_roles':opposite_roles if role_audit else None,'boards':boards}
    (out/'control-result.json').write_text(json.dumps(result,indent=2)+'\n'); return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);a=p.parse_args();r=analyze(a.run)
    print(json.dumps(r,indent=2));raise SystemExit(0 if r['pass'] else 1)
