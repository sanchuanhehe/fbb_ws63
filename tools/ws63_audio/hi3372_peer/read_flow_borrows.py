"""Read two FangGe local cancellation flags after a captured, terminal media loss.

Offline by default. --collect briefly halts the application CPU after the
bounded radio trial. No reset, flash, BCPU access or recovery command.
"""
import argparse
import os
from pathlib import Path
import json
from struct import Struct
import subprocess

import observe_3372 as board
from media_evidence import review

WITNESSES = ('acpu-live-code-info', 'bt-live-code-info', 'native-member',
             'host-paths', 'media', 'media-completions')
TRIAL = board.ARTIFACTS / 'hi3372-media-flow-20261213'


def fault_borrows(raw, owner):
    """Decode the pinned 28 B demo_bmic_rx C path. No Controller retirement inference."""
    row = Struct('<IHBxBBHH2xIIB3x')
    if (len(raw) != row.size * 2 or owner.get('version') != 2 or
            not owner['ready'] or owner['retired'] or owner['pending'] or owner['conflicts'] or
            not all(op['confirmed'] for op in owner['operations'][:2]) or
            any(op['submitted'] for op in owner['operations'][2:])):
        raise ValueError('expected two established paths without removal')
    expected = (owner['generation'], owner['connection'], owner['label'], 0, owner['set'],
                owner['group_handle'], owner['handle'])
    flags = {}
    for direction, name in enumerate(('tx', 'rx')):
        values = row.unpack_from(raw, row.size * direction)
        if values[:-1] != expected + (direction, 2) or values[-1] > 1:
            raise ValueError('other owner, direction, state or non-boolean path flag')
        flags[name] = bool(values[-1])
    return dict(cancelled=flags, both_closed=all(flags.values()),
                scope='local path borrows only, not native removal or member retirement')


def evidence(root):
    current = root/'observed-3372'
    image = board.service_install(root/'flash3372', root/'fangge/application.elf')
    if image != board.HOST_FLOW_RELEASE or json.loads((root/'observe-exits.json').read_text()) != dict(ws63=0, fangge=0):
        raise ValueError('requires a completed observation with the pinned flow release')
    info = board.local_feature_image_witnesses((root/'flash3372/after.bin').read_bytes(),
                                               board.BMIC_CONTROLLER.read_bytes())
    if any((current/f'{core}-live-code-info.bin').read_bytes() != raw for core,raw in info.items()):
        raise ValueError('wrong original code-info')
    fg = review(root)['fangge']
    owner = board.host_path_record((current/'host-paths.bin').read_bytes(), guarded=True)
    member = board.native_member_record((current/'native-member.bin').read_bytes())
    if not (fg and fg['fault'] and not fg['retired'] and owner['initialized'] and
            owner['ready'] and not owner['retired'] and not owner['pending'] and not owner['conflicts'] and
            all(op['confirmed'] for op in owner['operations'][:2]) and
            not any(op['submitted'] for op in owner['operations'][2:]) and
            member['initialized'] and member['up']==member['down']==1 and not member['foreign'] and
            (fg['generation'],fg['conn'],fg['member'])==(owner['generation'],owner['connection'],owner['handle']) and
            all(member[k]==owner[k] for k in ('generation','connection','set','label','handle'))):
        raise ValueError('no matching terminal media loss with two retained paths')
    return owner


def collect(root, out):
    if root != TRIAL.resolve():
        raise ValueError('the supplemental read is limited to the original flow trial')
    out.mkdir(mode=0o700, exist_ok=False)
    cmd = [str(board.BIN/'openocd'), '-l', str(out/'records.log'), '-f', str(board.BIN/'cmsis-dap.cfg'),
           '-c', f'adapter serial {board.PROBE}; set HI3372_MCPU_DEBUG 1',
           '-f', str(board.SDK/'opensource/openocd/tcl/target/hi3372.cfg'),
           '-c', 'gdb_port disabled; tcl_port disabled; telnet_port disabled; reset_config none',
           '-f', str(Path(__file__).with_suffix('.tcl').resolve())]
    subprocess.run(cmd, check=True, env={**os.environ, 'READOUT':str(out),
        'PEER_PROOF':str(root/'observed-3372'), 'PEER_SIGNED_SHA256':board.HOST_FLOW_SIGNED})


def replay(root, out, owner):
    if 'PEER_BORROWS_OK=1' not in (out/'records.log').read_text().splitlines():
        raise ValueError('missing post-read running state')
    for name in WITNESSES:
        file = name+'.bin'
        if (out/file).read_bytes() != (root/'observed-3372'/file).read_bytes():
            raise ValueError(f'{name} changed since the window')
    return fault_borrows((out/'borrows.bin').read_bytes(), owner)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    parser.add_argument('--collect', action='store_true', help='read the stopped session once using HSLink')
    args = parser.parse_args()
    root = args.trial.resolve()
    owner = evidence(root)
    out = root/'post-loss'
    if args.collect:
        collect(root, out)
    result = replay(root, out, owner)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['both_closed'] else 1)
