#!/usr/bin/env python3
"""Read-only, hash-pinned native IOB dispatch audit. No device access."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

from prepare_overlay import LIB, PIN, ROOT, TOOL
from provenance import repository_state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', help='new artifacts/ws63-audio subdirectory')
    args = parser.parse_args()
    if Path(args.name).name != args.name or args.name in ('.', '..'):
        parser.error('new directory name required')
    if hashlib.sha256(LIB.read_bytes()).hexdigest() != PIN:
        raise RuntimeError('Controller changed; re-audit before interpreting tables')
    out = ROOT/'artifacts/ws63-audio'/args.name
    out.mkdir(parents=True, exist_ok=False)

    def run(tool, *argv):
        return subprocess.check_output([TOOL/('riscv32-linux-musl-'+tool), *argv])

    def obj(name):
        path = out/name
        path.write_bytes(run('ar', 'p', LIB, name))
        (out/(name+'.asm')).write_bytes(run('objdump', '-dr', path))
        (out/(name+'.data')).write_bytes(run('objdump', '-sr', path))
        return path

    def section(path, name):
        dest = out/(path.name+name+'.bin')
        subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
            '-O', 'binary', '--only-section='+name, path, dest], check=True)
        return dest.read_bytes()

    table_obj = obj('evt_task_gle_acb_fsm_tbl.c.obj')
    table = section(table_obj, '.rodata.g_gle_llcp_desc_tbl')
    if len(table) != 46*6:
        raise RuntimeError('Unexpected LLCP table size')
    descriptors = [{'opcode': f'0x{op:04x}', 'native_total_bytes': length,
                    'destination_module': module, 'flags_raw': flags}
                   for op, length, module, flags in struct.iter_unpack('<HBBH', table)]
    lm_obj = obj('lm_gle_acb_fsm_tbl.c.obj')
    lm_table = section(lm_obj, '.rodata.g_lm_gle_acb_conn_tbl')
    relocs = run('objdump', '-r', '-j', '.rodata.g_lm_gle_acb_conn_tbl', lm_obj).decode()
    targets = {int(offset, 16): target for offset, target in
               re.findall(r'^([0-9a-f]+)\s+R_RISCV_32\s+(\S+)$', relocs, re.M)}
    actions = {event: targets.get(offset+4) for offset in range(0, len(lm_table), 8)
               for event, _ in [struct.unpack_from('<II', lm_table, offset)]}
    nm = run('nm', '-A', LIB).decode()
    (out/'controller-symbols.txt').write_text(nm)
    for name in ('lm_gle_iob.c.obj', 'evt_task_gle_acb.c.obj',
                 'evt_task_gle_acb_isr.c.obj', 'hci_gle.c.obj', 'lm_gle_acb_srv_imb.c.obj'):
        obj(name)
    setup = run('objdump', '-dr', '-j', '.text.lm_gle_img_tnode_setup_act',
                out/'lm_gle_acb_srv_imb.c.obj').decode()
    setup_calls = sorted(set(re.findall(r'R_RISCV_CALL\s+(\S+)', setup)))
    for target in ('lm_gle_tnode_img_setup', 'lm_gle_imb_send_connect_req_evt',
                   'lm_gle_acb_create_tnode_imb_srv'):
        assert target in setup_calls
    evidence = {}
    sizes = {0x1e: 4, 0x22: 56, 0x23: 52, 0x24: 52, 0x25: 3, 0x26: 9}
    for op, payload in sizes.items():
        d = next((d for d in descriptors if d['opcode'] == f'0x{op:04x}'), None)
        evidence[f'0x{op:04x}'] = {
            'standard_v2_2_payload_bytes': payload,
            'standard_plus_native_3byte_envelope': payload+3,
            'native_descriptor': d,
            'connected_acb_action': actions.get(0x60000 | op),
            'length_matches': d is not None and d['native_total_bytes'] == payload+3,
        }
    callers = {name: [line for line in nm.splitlines()
                     if re.search(r'\sU '+name+r'$', line)]
               for name in ('lm_gle_iob_start_master', 'lm_gle_iob_start_slave')}
    # Pin facts rather than treating absence as successful feature support.
    assert evidence['0x0022']['native_descriptor']['native_total_bytes'] == 60
    assert evidence['0x0022']['connected_acb_action'] == 'lm_gle_img_tnode_setup_act'
    assert not any(callers.values())
    assert all(evidence[f'0x{op:04x}']['native_descriptor'] is None
               for op in range(0x23, 0x27))
    result = {
        'scope': 'STATIC ABI ONLY; no radio, scheduling or normal ISO pass',
        'repository': repository_state(), 'library_sha256': PIN,
        'standard': 'T/XS10002-2025 V2.2.0 sections7.3.2.32,37..41',
        'facts_match_pinned_baseline': True, 'normal_iso_ready': False,
        'descriptors': descriptors, 'required_operations': evidence,
        'archive_external_start_callers': callers,
        'native_0x22_action_calls': setup_calls,
        'limitations': ['No ROM-wide function-pointer reachability proof',
            'No HCI command-group audit or timing/admission proof',
            'No negotiated peer IDs or hardware termination ACK proof'],
    }
    (out/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    (out/'audit_iob_abi.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps({'facts_match_pinned_baseline': True, 'normal_iso_ready': False,
                      'result': str(out/'result.json')}, indent=2))


if __name__ == '__main__':
    main()
