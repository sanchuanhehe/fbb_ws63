#!/usr/bin/env python3
"""One frozen normal-IOB301/309 round with passive RX2, no automatic retry.

Requires the qualified OEM RAM receiver already handed over and the explicit
309 authorization/backup receipts. Restores same-boot receiver attributes; final
309 application/production E310 restoration belongs to the outer experiment.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from coupler_rf import ROOT, prepared_precontrol, trigger_context
from control_campaign import both_native_ready, current_boot
from passive_rx2 import reference_module, Remote, Receiver
from periodic_native_snapshot import capture_pair_resources

VENV = '/home/sanchuanhehe/.hs-fbb/venv/bin/python3'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('experiment', type=Path)
    parser.add_argument('index', type=int, choices=(1, 2, 3, 4))
    parser.add_argument('--repaired',action='store_true',help='newly authorized8db/MCS/prearmed matrix; old freeze remains separate')
    parser.add_argument('--installed-receipts',type=Path,help='repaired only: exact already installed serial/metadata mapping, no duplicate flash')
    parser.add_argument('--prepared-from',type=Path,
                        help='only first acquisition after the preserved pre-UART fixed-pair admission failure; reuse verified images/precontrol, no reflash')
    args = parser.parse_args()
    experiment = args.experiment.resolve()
    if not experiment.is_relative_to(ROOT/'artifacts/ws63-audio'):
        raise ValueError('existing audio experiment directory required')
    plan = json.loads((experiment/'fixed-rf-plan.json').read_text())
    authorization=json.loads((experiment/'authorization.json').read_text())
    if args.repaired:
        if (authorization.get('authorization_reply')!='允许上述候选、范围和固定实验及恢复' or
            plan.get('source_commit')!='8db91df31' or plan.get('prearmed_train')!=dict(version=1,chunks=16,samples_per_chunk=8388608,start_before_campaign=True)):
            raise ValueError('exact authorized repaired scope/train required')
    elif authorization.get('reply') != '允许烧录':
        raise ValueError('explicit recorded309 authorization required')
    if args.installed_receipts and not args.repaired:raise ValueError('installed receipts only in repaired scope')
    if args.index > 1:
        prior = json.loads((experiment/f'round-{args.index-1:02d}/result.json').read_text())
        if prior.get('safe_for_next_round') is not True:
            raise ValueError('previous fixed round not safe; never retry or skip it')
    backup=json.loads((experiment/('backup-verification.json' if args.repaired else '309-backup-verification.json')).read_text())
    if not backup.get('matches_original_factory_backup'):
        raise ValueError('fresh original309 backup required')
    if args.repaired:
        from coupler_rf import image_contract
        if backup.get('double_read') is not True or backup.get('end_exclusive')!='0x3d8000':
            raise ValueError('expanded double backup required')
        for name in ('309-a-app.bin','309-b-app.bin'):
            image_contract((experiment/name).read_bytes(),restore=True,repaired=True)
    row = plan['rounds'][args.index-1]
    out = experiment/f'round-{args.index:02d}'
    out.mkdir(exist_ok=False)
    shutil.copy2(__file__, out/'driver.py')
    reference_path = Path('/home/sanchuanhehe/Documents/opensparklink/sparklink-hw/scripts/hardware/ws63_rx2_capture.py')
    reference = reference_module(reference_path)
    (out/'reference.executed.py').write_bytes(reference._ws63_pinned_source)
    (out/'adapter.executed.py').write_bytes(Path(__file__).with_name('passive_rx2.py').read_bytes())
    state = dict(plan=row, source_ms_requested_per_stream=3000, observation_seconds=40,
                 commands=[], flashes={}, triggers=[], hardware_retries=0,
                 RF_packets_decoded=0, exact_TX_RF_RX_joins=0,
                 safe_for_next_round=False, full_acceptance=False)
    prepared = None
    if args.prepared_from is not None:
        parent = args.prepared_from.resolve()
        if args.index != 1 or not parent.is_relative_to(ROOT/'artifacts/ws63-audio'):
            raise ValueError('only the first never-started acquisition can reuse preparation')
        prepared = json.loads((parent/'result.json').read_text())
        if (prepared.get('campaign_exit') != 2 or prepared.get('triggers') != [] or
            Path(prepared['campaign']).exists() or
            'two authorized explicit periodic BODY capture builds required' not in (parent/'campaign.log').read_text() or
            prepared['plan'] != row or not prepared['resources']['resources_quiet'] or
            not prepared['resources']['CPU_resumed']):
            raise ValueError('not the exact pre-UART preparation failure; do not retry a media trial')
        state.update(prepared_from=str(parent),flashes=prepared['flashes'],
                     preparation_failure_retained=True,no_reflash=True)
    def save():
        (out/'result.json').write_text(json.dumps(state, indent=2)+'\n')
    def run(label, command):
        record = dict(label=label, command=command, terminal=False)
        state['commands'].append(record)
        with (out/(label+'.log')).open('xb') as log:
            process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
            record['pid'] = process.pid
            save()
            record.update(exit=process.wait(), terminal=True)
        save()
        if record['exit']:
            raise RuntimeError(label+' failed; no retry')
    builds = {m['node']:ROOT/m['build'] for m in plan['images']} if args.repaired else {node: ROOT/f'artifacts/ws63-audio/build-idle-timeout-a-node{node}-20261121-r1' for node in (1, 2)}
    frozen = json.loads((ROOT/'artifacts/ws63-audio/rf-coupler-readiness-20261121-r1/ws63-309-readiness.json').read_text())
    state['images'] = {}
    for node, build in builds.items():
        original = next(c for c in (plan['images'] if args.repaired else frozen['candidates']) if c['node'] == node)
        manifest = json.loads((build/'manifest.json').read_text())
        if manifest['control_node'] != node:
            raise ValueError('frozen node identity mismatch before device access')
        checks = {}
        for name in ('ws63-audio-sign.bin', 'ws63-audio.elf', 'ws63-audio-app.fwpkg',
                     'controller-overlay/libbgtp.a', 'host-overlay/libbth_gle.a'):
            checks[name] = hashlib.sha256((build/name).read_bytes()).hexdigest()
            if checks[name] != manifest['files'][name]['sha256']:
                raise ValueError('frozen file mismatch before device access: '+name)
        if checks['ws63-audio-sign.bin'] != (original['files']['ws63-audio-sign.bin'] if args.repaired else original['signed_sha256']):
            raise ValueError('candidate differs from pre-authorized RF freeze')
        state['images'][node] = dict(build=str(build), files=checks,
                                    manifest_sha256=hashlib.sha256((build/'manifest.json').read_bytes()).hexdigest(),
                                    original_controller_sha256='017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f' if args.repaired else original['controller_sha256'])
    receiver_output = out/'receiver'
    receiver_output.mkdir()
    ssh = SimpleNamespace(known_hosts=experiment/'known_hosts-oem', host='192.168.5.210',
                          identity=Path('/home/sanchuanhehe/Documents/opensparklink/sparklink-hw/build/evidence/e310-development-credentials/id_ed25519'))
    receiver = Receiver(Remote(reference, ssh, receiver_output, Path(f'/tmp/ws63-coupler-{args.index}.sock')),
                        reference, receiver_output, json.loads((experiment/'oem-boot-id.json').read_text())['boot_id'],prearmed_train=args.repaired)
    process = None
    train_pool=train=None
    capture_error = None
    save()
    try:
        receiver.prepare(plan['iq'])
        port = receiver.remote.text(f'cat {receiver.phy}/in_voltage1_rf_port_select')
        state['RX2_rf_port_select'] = port
        if port != 'B_BALANCED':
            raise RuntimeError('RX2 port differs from the qualified reference; no source programming')
        (out/'iio-before.txt').write_bytes(receiver.remote.run('iio_info').stdout)
        save()
        if prepared:
            before=json.loads((args.prepared_from/'receiver/receiver.json').read_text())
            state['precontrol_reused']=prepared_precontrol(before,receiver.boot_id,receiver.state['actual'])
            state['precontrol_caveat']='precontrol precedes provisioning wait, not immediately adjacent; background stationarity/calibration not proven'
            requests=[{'serial':sn,'build':builds[node],'flash_record':Path(state['flashes'][sn])/'metadata.json'} for sn,node in ((row['T'],1),(row['G'],2))]
            q=capture_pair_resources(requests,out/'prepared-resources',body_restart=True,
                                     fault_public=True,crypto_worker=True,coupler_rf=True)
            if not q['resources_quiet'] or not q['CPU_resumed']:
                raise RuntimeError('prepared actual resources not quiet; no acquisition reset')
            save()
        else:receiver.capture('pre', 1048576)
        installed=json.loads(args.installed_receipts.read_text()) if args.installed_receipts else {}
        for sn,path in installed.items():
            if sn not in (row['G'],row['T']):raise ValueError('foreign installed receipt')
            f=json.loads(Path(path).read_text());node=2 if sn==row['G'] else 1
            if f.get('serial')!=sn or f.get('image_sha256')!=state['images'][node]['files']['ws63-audio-sign.bin'] or f.get('flash_exit')!=0 or f.get('reset_exit')!=0:
                raise ValueError('installed receipt differs from frozen role image')
            state['flashes'][sn]=str(Path(path).parent)
        for node, sn in (() if prepared else ((2, row['G']), (1, row['T']))):
            if sn in installed:continue
            destination = out/('flash-'+sn)
            command = [VENV, 'tools/iso_probe/serial_flash.py', sn, str(builds[node]),
                    str(destination), '--entry', 'ws63-audio', '--baud', '460800',
                    '--flasher', str(ROOT/'artifacts/ws63-audio/host-tools-20261120-r1/hisiflash')]
            if sn == '23121309':command.append('--coupler-rf')
            if sn == '23121309' and args.repaired:command.append('--coupler-rf-repaired')
            run('flash-'+sn, command)
            state['flashes'][sn] = str(destination)
            save()
        if args.repaired:
            if len(installed)<2:
                # New autonomous images may execute before the audited reset.
                # Observe their natural retirement; do not reset live resources.
                from hardware_session import Session
                startup=out/'provisioning-observation';startup.mkdir()
                with Session(startup,coupler_rf=True) as session:session.collect(20)
                state['provisioning_observation']='20s UART only, no media verdict; source duration not inferred'
            requests=[dict(serial=sn,build=builds[node],flash_record=Path(state['flashes'][sn])/'metadata.json') for sn,node in ((row['T'],1),(row['G'],2))]
            before=capture_pair_resources(requests,out/'before-media',body_restart=True,fault_public=True,crypto_worker=True,coupler_rf=True)
            if not before['resources_quiet'] or not before['CPU_resumed']:raise RuntimeError('unquiet installed pair, no reset/media')
        name = f'control-coupler-{"repaired-" if args.repaired else ""}{args.index:02d}-g{row["G"][-3:]}-20261121-r1'
        campaign = ROOT/'artifacts/ws63-audio'/name
        state['campaign'] = str(campaign)
        command = [VENV, 'tools/ws63_audio/control_campaign.py', name, '--node1-build', str(builds[1]),
            '--node2-build', str(builds[2]), '--client-serial', row['T'], '--coupler-rf',
            '--periodic-body-capture', '--seconds', '40', '--full-window']
        if args.repaired:
            train_pool=ThreadPoolExecutor(max_workers=1)
            train=train_pool.submit(receiver.capture_train)
            # Receiver is exclusively owned by this worker until it returns.
            # Wait for the actual first SSH capture process, not a UART journal.
            while True:
                if train.done():train.result();raise RuntimeError('train ended before campaign; do not fabricate coverage')
                try:
                    launch=json.loads((receiver_output/'pending-process.json').read_text())
                    if not launch['terminal'] and 'iio_readdev ' in launch['command'] and 'prearm-00' in launch['command']:
                        state['prearmed_launch']=launch;save();break
                except (FileNotFoundError,json.JSONDecodeError):pass
                time.sleep(.01)
        with (out/'campaign.log').open('xb') as log:
            process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
            state['campaign_pid'] = process.pid
            state['campaign_command'] = command
            save()
            while process.poll() is None:
                if args.repaired:time.sleep(.02);continue
                try:
                    manifest = json.loads((campaign/'campaign.json').read_text())
                    offsets = manifest['reset_offsets']
                    completed = [r['serial'] for r in manifest['reset_events'] if r.get('exit') == 0]
                    if set(completed) != {row['G'], row['T']}:
                        time.sleep(.02)
                        continue
                    raw = {sn: (campaign/(sn+'.uart.bin')).read_bytes() for sn in completed}
                    current = {sn: current_boot(value, offsets[sn], True) for sn, value in raw.items()}
                    first = both_native_ready(current)
                    second = all(re.search(rb'\[AUDIOPCM\] EVENT type=0 op=3 result=0 state=4 sync=\d+ generation=2 irq=0\r?\n', b) for b in current.values())
                    label = 'media-one' if not state['triggers'] and first else (
                        'media-two' if len(state['triggers']) == 1 and second else None)
                    if label:
                        trigger = dict(label=label, observed_unix_ns=time.time_ns(),
                            UART_offsets={sn: len(b) for sn, b in raw.items()},
                            canonical_reset_offsets=offsets,
                            predicate='paired-live-native-READY' if label == 'media-one' else 'both-public-START-generation2',
                            scope='host trigger, not calibrated radio/sample timestamp',
                            evidence_boundary=trigger_context(label,json.loads((builds[1]/'manifest.json').read_text())))
                        state['triggers'].append(trigger)
                        save()
                        receiver.capture(label, 8388608)
                        if receiver.state['captures'][-1]['summary']['clipping_fraction']:
                            raise RuntimeError('ADC clipping observed; stop fixed matrix after retirement')
                except (FileNotFoundError, json.JSONDecodeError):
                    pass
                except Exception as error:
                    capture_error = repr(error)
                    state['capture_error'] = capture_error
                    save()
                    break
                time.sleep(.02)
            # Keep observing the SAME process to terminal state, even if RF failed.
            state['campaign_exit'] = process.wait()
        if train is not None:
            try:train.result()
            except Exception as error:capture_error=repr(error);state['capture_error']=capture_error
            finally:train_pool.shutdown(wait=True)
            state['prearmed_chunks_complete']=sum(c['label'].startswith('prearm-') and c['complete'] for c in receiver.state['captures'])
        requests = [{'serial':sn, 'build':builds[node], 'flash_record':Path(state['flashes'][sn])/'metadata.json'}
                    for sn, node in ((row['T'], 1), (row['G'], 2))]
        quiet = capture_pair_resources(requests, out/'resources', body_restart=True,
                                      fault_public=True, crypto_worker=True, coupler_rf=True)
        state['resources'] = quiet
        save()
        if not quiet['resources_quiet'] or not quiet['CPU_resumed']:
            raise RuntimeError('unresolved pair resources; no next round or forced free')
        if not capture_error:
            receiver.capture('post', 1048576)
        result = json.loads((campaign/'control-result.json').read_text())
        state['original_quality_pass'] = result['pass']
        checks = dict(resources=quiet['resources_quiet'] and quiet['CPU_resumed'],
                      live_maps=result['live_maps']['observation_pass'],
                      campaign_process=state['campaign_exit'] in (0, 1),
                      media_windows=(state.get('prearmed_chunks_complete')==16 if args.repaired else len(state['triggers']) == 2) and not capture_error)
        if args.repaired:
            checks['IQ_unclipped']=all(not c['summary']['clipping_fraction'] for c in receiver.state['captures'] if c.get('complete'))
        for sn, board in result['boards'].items():
            checks[sn+'_board_safety'] = not board.get('error') and all(v for k, v in board['checks'].items() if k not in ('periodic_chain', 'formal_delivery'))
            checks[sn+'_content'] = board['formal']['checks']['callback_crc']
            event = board['timing']['native_event_anomaly']
            checks[sn+'_native_events'] = event['observation_pass'] and event['all_native_events_normal']
        state['checks'] = checks
        state['safe_for_next_round'] = all(checks.values())
    except BaseException as error:
        state['error'] = repr(error)
        raise
    finally:
        if process is not None and process.poll() is None:
            state['campaign_exit']=process.wait() # never abandon a live source collector
        if train_pool is not None:
            try:train.result()
            except Exception as error:
                state['capture_error']=repr(error);state['safe_for_next_round']=False
            finally:train_pool.shutdown(wait=True)
        try:
            receiver.restore()
            state['receiver_restored'] = receiver.state['restored']
        except BaseException as error:
            state['receiver_restore_error'] = repr(error)
            state['safe_for_next_round'] = False
            raise
        finally:
            save()
    print(json.dumps({k: state.get(k) for k in ('plan','triggers','checks','safe_for_next_round','receiver_restored','original_quality_pass')}, indent=2))


if __name__ == '__main__':
    main()
