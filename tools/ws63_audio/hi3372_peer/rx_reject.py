"""Isolated FangGe G rejection observation on the installed TX_DISPATCH pair.

No application or RF changes. The single stop is after a stock error decision.
Only --preflight (G retained records) and --capture (one intrusive G boot)
access hardware. The ordinary observer and all AP0-only gates stay separate.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import time

import observe_309 as t
import observe_3372 as g
from iob_control_evidence import (RX_LENGTH, SETUP_MANIFEST, require, rx_length_field,
                                  rx_length_program, sha)

TRIAL = g.ARTIFACTS/t.REJECT_TRIAL
PROOF = g.ARTIFACTS/t.TX_DISPATCH_TRIAL/'flash3372'
APPLICATION = g.ARTIFACTS/'hi3372-icb-lifecycle-20261213/sdk/application.elf'
SCRIPT = Path(__file__).with_suffix('.tcl')
LENGTH = g.ARTIFACTS/RX_LENGTH
IDLE = '2b4b739b86fb2c02df11fd5ec3eb719387f32f96a184cf40aaa39357bb328599'
SEALED = '8741dd1642299306f1c189eb77a6a2501242e30f70dd09c39ba716512b197b96'


def load(path):
    return json.loads(path.read_bytes())


def check_inputs():
    require(TRIAL.resolve()==TRIAL and not (TRIAL/'passive-transition').exists(), 'unexpected window')
    t.check_reject_plan(load(TRIAL/'plan.json'))
    prior = g.ARTIFACTS/t.INSTALL_CHECK_TRIAL
    require(sha((prior/'SHA256SUMS').read_bytes())==SETUP_MANIFEST and
            sha((LENGTH/'after/result.json').read_bytes())==IDLE, 'changed prior window')
    g.check_rx_base_retirement(prior/'observed-3372')
    require(g.service_install(PROOF,APPLICATION)==g.HOST_DISPATCH_RELEASE and
            sha(APPLICATION.read_bytes())==t.HOST_DISPATCH_ELF and
            sha(g.BMIC_CONTROLLER.read_bytes())==t.reject_plan()['controller'], 'wrong G release')
    rx_length_program((LENGTH/'session.log').read_text())
    return t.verified_announcer(TRIAL)


def check_idle(folder):
    prior = load(LENGTH/'after/result.json')
    g._handoff_witnesses(folder, PROOF, prior['hashes'], g.HOST_DISPATCH_LAYOUT, 39)
    conn = g.decode_connection((folder/'connection.bin').read_bytes())
    require(conn['phase_name']=='no_match' and not conn['connected'] and not conn['generation'],
            'G not idle after the isolated code read')


def preflight():
    check_inputs()
    require(not any((TRIAL/name).exists() for name in ('observe','observed-3372')), 'already started')
    folder = TRIAL/'preflight3372'
    folder.mkdir(mode=0o700)
    hashes = g.collect_identified_records(folder, g.HOST_DISPATCH_LAYOUT, PROOF)
    check_idle(folder)
    t.receipt(folder/'result.json',dict(hashes=hashes,completed_ns=time.monotonic_ns()))


def environment(out):
    return g.debug_environment(out,'reject-once',g.HOST_DISPATCH_LAYOUT)


def tcl_check(out):
    # The deployed Jim interpreter checks the exact signed layout before T resets.
    args = [str(g.BIN/'openocd'),'-c','noinit','-f',str(SCRIPT),'-c','reject_preflight','-c','shutdown']
    r = subprocess.run(args, env=environment(out),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=10)
    (out/'pre-init.log').write_bytes(r.stdout)
    require(r.returncode==0 and r.stdout.splitlines().count(b'REJECT_PREFLIGHT_OK')==1, 'G Tcl preflight')


def capture():
    identity = check_inputs()
    check_idle(TRIAL/'preflight3372')
    age = time.monotonic_ns()-load(TRIAL/'preflight3372/result.json')['completed_ns']
    require(0 <= age < 120_000_000_000 and not (TRIAL/'observe').exists(), 'stale preflight or old T boot')
    out = TRIAL/'observed-3372'
    out.mkdir(mode=0o700)
    prior, raw = bytearray(), bytearray()
    log = out/'rejection.log'
    state = dict(ws63=identity, signed=t.HOST_DISPATCH_SIGNED,layout=g.HOST_DISPATCH_LAYOUT,
                 diagnostic_only=True,performance_eligible=False,rf_samples=0)
    try:
        tcl_check(out)
        with g.p2_port() as fd:
            armed = time.monotonic_ns()
            t.receipt(out/'tcl-preflight.json',dict(window=TRIAL.name,flags='rx-reject-1',
                      armed_ns=armed,stage='before-init',signed=state['signed'],
                      tcl_sha256=sha(SCRIPT.read_bytes()),plan_sha256=sha((TRIAL/'plan.json').read_bytes())))
            (out/'armed').write_text(str(armed)+'\n')
            g.wait_for_announcement(fd,prior,TRIAL/'observe/announce-request.json',armed,state)
            args = g.probe_command(log,SCRIPT)+['-c','reject_boot']
            with subprocess.Popen(args,env=environment(out),stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL) as proc:
                end = time.monotonic()+30
                while time.monotonic()<end:
                    g.collect(fd,raw,min(0.1,end-time.monotonic()))
                state['boot_exit'] = proc.wait(timeout=5)
        trace = log.read_text(errors='replace')
        state['trace_sha256'] = sha(log.read_bytes())
        # Preserve the tail on a missed trigger only when the shared helper
        # positively confirmed restoration. Never reset or release on a timeout.
        require(trace.count('OFFSET_TRACE cleanup=running')==1 and
                re.search(r'^REJECT_AFTER=.*authenticated 1 allrunning 1 allhalted 0',trace,re.M),
                'rejection trace did not confirm running cores')
        state.update(g.collect_identified_records(out,g.HOST_DISPATCH_LAYOUT,PROOF),snapshot_exit=0)
        require(state['boot_exit']==0 and trace.splitlines().count('REJECT_OK')==1, 'no G rejection sample')
    except Exception as error:
        state['error'] = str(error)
        raise
    finally:
        (out/'uart.bin').write_bytes(raw)
        (out/'pre-event.uart').write_bytes(prior)
        t.receipt(out/'result.json',state)


def decode_branch(log):
    lines = [s for s in log.splitlines() if s.startswith(('REJECT_', 'OFFSET_TRACE'))]
    require(re.findall(r'Using CMSIS-DAPv2 interface .* serial=(\w+)',log)==[g.PROBE] and
            len(lines)==7 and lines[0]=='REJECT_PREFLIGHT_OK' and lines[2]=='REJECT_RESET=confirmed' and
            lines[4]=='OFFSET_TRACE cleanup=running' and lines[6]=='REJECT_OK' and
            not re.search('^Error:',log,re.M) and all(
              re.match('REJECT_'+tag+r'=DMSTATUS 0x[0-9a-f]+ authenticated 1 allrunning 1 allhalted 0\b',lines[i])
              for tag,i in (('BEFORE',1),('AFTER',5))), 'unconfirmed single rejection or resume')
    match = re.fullmatch(
        r'REJECT_PD pc=0x3d16a member=(0x\w+) group=(0x\w+) ids=000001000200 group_ids=0008 '
        r'pool=(0x\w+) pd=(0x\w+) index=(\d+) status=(\d+) mask=(\d+) raw=([0-9a-f]{16}) '
        r'again=([0-9a-f]{16}) fields=([0-9a-f]{52}) sed=([0-9a-f]{12}) read_ms=(\d+)',lines[3])
    require(match,'incomplete descriptor receipt')
    member,group,pool,pd,index,status,masked = (int(x,0) for x in match.groups()[:7])
    require(all(0x10000<=a<=0x20000-n and a%4==0 for a,n in ((member,480),(group,116))) and
            (member+480<=group or group+116<=member) and pool%4==0 and 0x3a24<=pool and
            0<=index<=255 and pd==0x59810000+pool+index*72 and pd+72<=0x59829a68,
            'foreign member, pool or RXPD')
    def field(s,off,n):
        return int.from_bytes(bytes.fromhex(s)[off:off+n],'little')
    raw,again,fields,sed = match.groups()[7:11]
    require(raw==again and field(raw,0,2)==status and (status & 0x8001)==0x8000 and
            (status & 0x3b3f)==masked!=0, 'unstable or unrelated RX rejection')
    control = field(sed,0,2)
    length = rx_length_field(field(raw,6,2),clean=False,rx_mic=bool(control & 0x400))
    return dict(member=member,group=group,pool=pool,pd=pd,index=index,status=status,mask=masked,
                length=length,rx_tick=field(raw,2,4)&0x3fffffff,control=control,sync=field(sed,2,4),
                event=field(fields,0,4),schedule=field(fields,4,4),last_clean=field(fields,8,4),
                reference=field(fields,12,4),counts_before=[field(fields,i,2) for i in range(16,26,2)],
                read_ms=int(match[12]),matched_tx_ticket=None,rf_packet=None,performance_eligible=False)


def correlate(edge, tx, instant, period, sync):
    """Compare event identities only. An RX rejection contains no accepted SDU."""
    sample = tx['samples'][0]
    native, selected = sample['native'], sample['installed']
    tick = (instant + period * edge['event']) & 0x3fffffff
    require(tx['complete'] and sample['checks'].get('selected') and all(sample['checks'].values()) and
            native['ticket'] == sample['ticket'] == 1 and native['bytes'] == 320 and
            edge['control'] & 0xf00 == 0xf00 and edge['sync'] == sync and
            edge['schedule'] == tick, 'unverified first TX or unrelated rejection schedule')
    return dict(first_tx=sample, reject=edge, nominal_tick=tick,
                same_event=native['event'] == selected['cb'] == selected['event'] == edge['event'],
                same_numeric_length=sample['words']['w24'] == edge['length']['raw13'],
                unique_packet=False, air_delivery=None, integrity_verdict=None)


def review():
    """Reopen the immutable failure. This decoder never admits another trial."""
    import media_evidence as media

    require(sha((TRIAL/'SHA256SUMS').read_bytes()) == SEALED, 'wrong rejection window')
    subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'], cwd=TRIAL, check=True)
    out = TRIAL/'observed-3372'
    def read(name):
        return (out/(name+'.bin')).read_bytes()
    obs, receipt = load(out/'result.json'), load(TRIAL/'observe/result.json')
    data = (TRIAL/'observe/23121309.uart.bin').read_bytes()
    offset = receipt['reset_boundary']['offset']
    marker = obs['marker']
    require(obs['ws63'] == check_inputs() and obs['layout'] == g.HOST_DISPATCH_LAYOUT and
            obs['boot_exit'] == obs['snapshot_exit'] == obs['rf_samples'] == 0 and
            obs['trace_sha256'] == sha((out/'rejection.log').read_bytes()) and
            receipt['boot_count'] == 1 and receipt['uart_sha256'] == sha(data) and
            receipt['readback_sha256'] == t.INSTALL_CHECK_READBACK and
            marker['serial'] == receipt['serial'] == '23121309' and
            offset <= marker['uart_offset'] and data.startswith(marker['text'].encode(), marker['uart_offset']) and
            0 <= obs['marker_seen_ns'] - marker['receipt_monotonic_ns'] <= 500000000 and
            obs['marker_seen_ns'] <= obs['pmu_launch_ns'], 'unbound G/T receipts')
    g._handoff_witnesses(out, PROOF, obs, g.HOST_DISPATCH_LAYOUT, 39)
    edge = decode_branch((out/'rejection.log').read_text())
    uart = data[offset:]
    report, _, tx, plan, sync = media.paired_media(read, uart)
    match = correlate(edge,tx,plan['anchor'],plan['group'],sync)
    return dict(window=TRIAL.name, manifest=SEALED, binding=report.pop("binding"),
                start=report.pop("start"), event=match, **report)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--preflight',action='store_true')
    mode.add_argument('--capture',action='store_true')
    mode.add_argument('--plan',action='store_true')
    mode.add_argument('--decode',action='store_true')
    mode.add_argument('--review',action='store_true')
    args = parser.parse_args()
    if args.plan:
        print(json.dumps(t.reject_plan(),indent=2))
    elif args.preflight:
        preflight()
    elif args.capture:
        capture()
    elif args.decode:
        print(json.dumps(decode_branch((TRIAL/'observed-3372/rejection.log').read_text()),indent=2))
    elif args.review:
        print(json.dumps(review(),indent=2))
