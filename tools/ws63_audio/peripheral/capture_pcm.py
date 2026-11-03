#!/usr/bin/env python3
"""Capture DSLogic before the existing two-board nRESET PCM campaign; never flash."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
from run import ROOT,wait_capture_ready
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pcm_profile import campaign_profile


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('name');p.add_argument('--campaign-name',required=True)
    p.add_argument('--node1-build',type=Path,required=True);p.add_argument('--node2-build',type=Path,required=True)
    p.add_argument('--client-serial',choices=('23121301','23121305'),required=True)
    p.add_argument('--capture-binary',type=Path,required=True)
    p.add_argument('--resources',type=Path,default=Path.home()/'.local/share/DSView/res')
    a=p.parse_args()
    for name in (a.name,a.campaign_name):
        if Path(name).name!=name or name in ('.','..'):p.error('two new artifact directory names required')
        if (ROOT/'artifacts/ws63-audio'/name).exists():p.error('output already exists')
    if a.name==a.campaign_name:p.error('separate capture and campaign directories required')
    builds=[b.resolve() for b in (a.node1_build,a.node2_build)]
    manifests={str(n):json.loads((b/'manifest.json').read_text()) for n,b in enumerate(builds,1)}
    if not all(m.get('pcm_gpio_trace_experiment') is True for m in manifests.values()):p.error('GPIO trace builds required')
    campaign_profile(manifests)
    out=ROOT/'artifacts/ws63-audio'/a.name;out.mkdir()
    capture_cmd=[str(a.capture_binary.resolve()),str(a.resources),'DSLogic U3Pro32','60',str(out/'capture.raw')]
    campaign_cmd=[sys.executable,str(ROOT/'tools/ws63_audio/control_campaign.py'),a.campaign_name,
                  '--node1-build',str(builds[0]),'--node2-build',str(builds[1]),
                  '--client-serial',a.client_serial,'--seconds','45','--full-window']
    record={'scope':'single analyzer capture enclosing authorized normal two-board nRESET; no flash',
            'capture_command':capture_cmd,'campaign_command':campaign_cmd,'full_acceptance':False}
    with (out/'capture.log').open('x') as caplog,(out/'campaign-driver.log').open('x') as driverlog:
        capture=subprocess.Popen(capture_cmd,stdout=caplog,stderr=subprocess.STDOUT)
        try:
            wait_capture_ready(capture,out/'capture.log')
            record['campaign_start_monotonic']=time.monotonic()
            # The original campaign validates selected images and owns UART/reset.
            # Exit1 is retained; a completed FAIL is not an instruction to retry.
            record['campaign_rc']=subprocess.run(campaign_cmd,stdout=driverlog,stderr=subprocess.STDOUT).returncode
            record['campaign_end_monotonic']=time.monotonic()
        finally:
            record['capture_rc']=capture.wait()
            (out/'run.json').write_text(json.dumps(record,indent=2)+'\n')
    print(out)
    return int(record.get('campaign_rc')!=0 or record['capture_rc']!=0)


if __name__=='__main__':raise SystemExit(main())
