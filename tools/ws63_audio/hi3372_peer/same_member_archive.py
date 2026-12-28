"""Offline replay of the sealed d0554c685 fault. No current-state or deployment decision."""
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import member_exit as archive
import same_member_review as review
from media_observe import fields, get, need, read, sha

w, fault, g = review.window, review.fault, review.g
W, S = w.W, w.SETUP
R = W.parent/'hi3372-same-member-result-20261228'
OPERATOR = '7c4fa147421113b9322c5124657e2f60a5edd0cf'
PREFIX = 'tools/ws63_audio/hi3372_peer/'
SEALS = ((S, '9846a2480efa5e8818654ce6e25fb156211f66241496bd642eb7776f4d2c3b89', 30),
         (W, '09a9c30d5be13a3725cb4dc117d98059c80425b5da538a6c96e733d423e317d0', 137),
         (R, 'c1354cdff798b14954a72b530002da4f512014a12060fda700a1aec8f3a15689', 6))


def original_tools():
    # Absolute paths in the sealed list are labels. Never open the old SDK or external operator.
    rows = [line.split('  ', 1) for line in read(w.ARMED).decode().splitlines()]
    need(len(rows) == 79 and [n+': OK' for _, n in rows] == read(R/'armed-replay.check').decode().splitlines(),
         'missing original verification')
    local = {n.split('/fbb_ws63/', 1)[1]: d for d, n in rows if '/fbb_ws63/' in n}
    tools = {n: d for n, d in local.items() if n.startswith('tools/')}
    need(len(local) == 71 and len(tools) == 37, 'wrong operator scope')
    fields(get(R/'operator-source.json'), commit=OPERATOR, tools=tools)
    for name, digest in local.items():
        if name in tools:
            data = subprocess.check_output(['/usr/bin/git', '--no-replace-objects', 'cat-file', 'blob',
                                            OPERATOR+':'+name], cwd=w.ROOT, timeout=5,
                env=dict(PATH='/usr/bin:/bin', GIT_NO_LAZY_FETCH='1', GIT_ALLOW_PROTOCOL='', GIT_OPTIONAL_LOCKS='0'))
            need(archive._sha(data) == digest, 'changed original tool '+name)
        else:
            need(name.startswith('artifacts/ws63-audio/') and '..' not in Path(name).parts, 'external artifact')
            archive._file(w.ROOT/name, digest)
    return tools


def records(stage, layout, proof):
    out = w.o.outdir(W, stage)
    info, row = get(out/(stage+'-operation.json')), get(out/'result.json')
    fields(info, **proof, stage=stage, confirmed=False)
    fields(row, **(info | dict(confirmed=stage == 'idle')), snapshot_exit=0, snapshot_verified=True,
           snapshot_log_sha256=w.o.log_proof(out, stage))
    data = {k: archive._file(out/(k+'.bin'), row[k+'_sha256']) for k in layout}
    need(len(data) == 48 and all(len(data[k]) == v[2] for k, v in layout.items()), 'G read extents')
    for core in ('acpu', 'bt'):
        code = archive._file(out/(core+'-live-code-info.bin'), row[core+'_live_code_info_sha256'])
        need(len(code) == 72 and code == read(out/(core+'-expected-code-info.bin')), 'G code witness')
    w.records(out, stage)
    if stage == 'idle':
        w.o.idle_state(out)
    return row, data


def proof_of_fault():
    for folder, seal, count in SEALS:
        archive._inventory(folder, seal, count)
    tools, plan = original_tools(), get(W/'plan.json')
    fields(plan, trial=W.name, operator=tools[PREFIX+'same_member_window.py'],
           g_entry_sha256=tools[PREFIX+'media_observe.py'], tcl_sha256=sha(w.TCL),
           signed=w.fg.SIGNED, ws63_signed=w.tx.IMAGE, ws63_serial='23121309', opens=1, rounds=1, retry=0)
    t = get(S/'t-verified.json')
    fields(t, serial=plan['ws63_serial'], complete_readback=True, image=plan['ws63_signed'],
           verified_scope=plan['ws63_read'], readback_sha256=plan['t_flash_sha256'])
    fields(get(S/'g-verified.json'), signed=plan['signed'], flash_sha256=plan['fangge_after'])
    info = get(S/'before-g.json') | get(S/'g-verified.json') | dict(t_flash_sha256=t['readback_sha256'],
                                                                 t_result_sha256=sha(S/'t-verified.json'))
    fields(info, trial=W.name, plan_sha256=sha(W/'plan.json'), serial=plan['serial'], armed_sha256=sha(w.ARMED),
           g_entry_sha256=plan['g_entry_sha256'], tcl_sha256=plan['tcl_sha256'], hi3372_elf_sha256=plan['elf'])
    rows = w.layout()
    idle, _ = records('idle', rows, info)
    flashed = archive._file(w.fg.INSTALL/'flash3372/after.bin', plan['fangge_after'])
    need(flashed[256:328] == read(W/'hi3372-boot-records/acpu-live-code-info.bin'), 'wrong archived G image')
    info['idle_sha256'] = sha(W/'hi3372-boot-records/result.json')
    raw = read(W/'observe/23121309.uart.bin')
    tx = get(W/'observe/result.json')
    fields(tx, serial=t['serial'], image=t['image'], installation_receipt=info['t_result_sha256'],
           readback_sha256=t['readback_sha256'], plan_sha256=info['plan_sha256'], uart_sha256=archive._sha(raw),
           boot_count=1, start_seen=True, query_media=True, iq_captures=0)
    fields(tx['reset_boundary'], offset=0, uart_offsets={'23121309': 0})
    fields(get(W/'observe-exits.json'), ws63=0, fangge=0)
    need(read(W/'owners-before.log') == read(W/'owners-after.log') and
         read(S/'paired-gate.log').splitlines()[-1] == ('ValueError: '+fault.GATE).encode(), 'original gate')
    proof = info | w.o.window_witness(W, info, raw, 0) | dict(failed_window=True, window_error=fault.GATE,
        t_quiet='fault_parked_not_reusable', fault_lines=fault.fault_exit(raw))
    fields(get(S/'fault-proof.json'), **proof)
    end, data = records('retired', rows, get(S/'fault-proof.json'))
    fields(end, g_parent_down=True, same_boot_reuse=False, normal_release=None, media_pass=None,
           g_phase='disconnected', g_disconnect_reason=16, acpu_live_code_info_sha256=idle['acpu_live_code_info_sha256'],
           bt_live_code_info_sha256=idle['bt_live_code_info_sha256'])
    need(idle['record_capture_ns'] < end['pmu_launch_ns'] < get(fault.BASE/'window.json')['window_end_monotonic_ns']
         < end['record_capture_ns'], 'capture order')
    fields(g.decode_connection(data['connection']), phase_name='disconnected', generation=1, connected_generation=1,
           connected=1, disconnected=1, conn_id=1, disconnect_id=1, disconnect_reason=16,
           address_sdk=plan['ws63_address'], unmatched_callbacks=0, cleanup_timeout=0)
    return raw, data, plan


def parked(data):
    fields(g.native_group_record(data['native-group']), generation=1, connection=1, set=8, group=0,
           phase=7, deinit_rc=0xffffffff, creates=1, host_new=1, removes=0, host_gone=0, wrong=0)
    fields(g.native_member_record(data['native-member']), generation=1, connection=1, set=8, label=0,
           handle=162, up=1, down=1, last_reason=16, host_linked=1, host_clear=0, foreign=0)
    fields(g.host_path_record(data['host-paths'], guarded=True), generation=1, connection=1,
           handle=162, group_handle=0, pending=0, conflicts=0, ready=True, retired=False)
    fields(g.native_open_record(data['native-open']), pending=0, released=0, member_retired=0)
    c = g.native_controller_record(data['native-controller'])
    fields(c, version=5, generation=1, connection=1, group_handle=0, member_handle=162, set_done=1, set_status=0,
           remove_rc=0xffffffff, remove_done=0, remove_status=0xffffffff, remove_len=0, conflict=0)
    fields(c['remove_transport'], calls=0, returns=0, length=0, status=None)
    for name in ('remove_ingress', 'remove_result'):
        fields(c[name], events=0, length=0, prefix=None, reason=0)


def replay():
    raw, data, plan = proof_of_fault()
    parked(data)
    joint = review.combined(data.__getitem__, raw)
    joint['fault_only'] = review.fault_ledgers(joint, raw, data.__getitem__)
    joint['earlier_axes'] = {
        'v8': review.reference('input', 'a2755438f7295995cd6364570e1b7c3a1f6853feb9095e0f1f8847c6b8adc02d'),
        'v9': review.reference('timing', '9072c20f0adee3d18746bb07d7a6c284d4e042a663c506a22db9fb95ea35d91d')}
    joint['observation'] = dict(failed_window=True, normal_release=False, media_pass=False,
        receipt=sha(fault.BASE/'result.json'), g_parent_down=True, decode_error=None)
    fields(get(R/'observer.json'), **joint['observation'])
    joint['evidence'] = dict(trial=W.name, plan_sha256=sha(W/'plan.json'), snapshot_sha256=sha(fault.BASE/'result.json'),
        reset_slice_sha256=archive._sha(raw), uart_sha256=archive._sha(raw), g_signed=plan['signed'], t_signed=plan['ws63_signed'])
    encoded = (json.dumps(joint, sort_keys=True, indent=2, allow_nan=False)+'\n').encode()
    need(encoded == read(R/'fault-joint.json'), 'different fault joint')
    return dict(scope='sealed historical evidence only', trial=W.name, operator=OPERATOR, git_tools=37,
        archive_inputs=34, external_receipts_only=8, fault_joint_sha256=archive._sha(encoded),
        parent_down=True, t_fault_parked=True, group_remove_calls=0, group_removed=False,
        g_paths_cancelled=True, g_paths_remove_verified=False, g_owner_slots_verified=False, g_group_phase=7,
        plan_sha256=joint['evidence']['plan_sha256'], snapshot_sha256=joint['evidence']['snapshot_sha256'],
        g_final_credit=joint['fault_only']['g_final_credit'], t_final_credit=2, g_member_credit_before_down=False,
        normal_release=False, media_pass=False, same_boot_reuse=False, current_state_verified=False,
        reset_authorized=False, write_authorized=False)


if __name__ == '__main__':
    if not sys.flags.isolated or not sys.dont_write_bytecode or sys.argv[1:] != ['--fault']:
        raise SystemExit('use python3 -I -B same_member_archive.py --fault')
    print(json.dumps(replay(), sort_keys=True, indent=2))
