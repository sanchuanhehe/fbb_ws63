#!/usr/bin/env python3
"""Create a hash-pinned weak-symbol overlay; never modify the vendor archive.

--wrap alone cannot reliably replace same-object defined calls. Weakening only
the four audited definitions lets the new strong source definitions win while
keeping every relocation/call site. The final ELF must be inspected separately.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / 'src/protocol/bt/controller/bgtp/ws63-liteos-app/libbgtp.a'
TOOL = ROOT / 'src/tools/bin/compiler/riscv/cc_riscv32_musl_105/cc_riscv32_musl/bin'
PIN = '017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f'
REPAIRS = {
    'evt_task_gle_iob.c.obj': ['evt_task_gle_iob_process_rx_content_isr'],
    'lm_gle_iob_disc.c.obj': ['lm_gle_send_llcp_iob_terminate_ind', 'lm_gle_iob_send_terminate_process'],
    'evt_task_gle_acb_isr.c.obj': ['evt_task_gle_acb_tx_ack_tx_node'],
}


def prepare(out):
    digest = hashlib.sha256(LIB.read_bytes()).hexdigest()
    if digest != PIN:
        raise RuntimeError('Controller ABI hash changed; re-audit before overlaying')
    out.mkdir(parents=True, exist_ok=False)
    archive = out / 'libbgtp.a'
    shutil.copy2(LIB, archive)
    for name, symbols in REPAIRS.items():
        obj = out / name
        obj.write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-ar', 'p', LIB, name]))
        (out/(name+'.before.asm')).write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-objdump','-dr',obj]))
        subprocess.run([TOOL/'riscv32-linux-musl-objcopy', *['--weaken-symbol='+s for s in symbols], obj], check=True)
        subprocess.run([TOOL/'riscv32-linux-musl-ar','r',archive,obj], check=True)
    symbols = subprocess.check_output([TOOL/'riscv32-linux-musl-nm','-S',archive], text=True)
    for names in REPAIRS.values():
        for name in names:
            matches = [line for line in symbols.splitlines() if line.endswith(' '+name) and ' W ' in line]
            if len(matches) != 1:
                raise RuntimeError('Overlay symbol binding mismatch: '+name)
    (out/'manifest.json').write_text(json.dumps({
        'original': str(LIB), 'original_sha256': digest, 'repairs': REPAIRS,
        'overlay_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
        'scope': 'link-time replacement, not evidence of on-air interoperability',
    }, indent=2)+'\n')
    assert hashlib.sha256(LIB.read_bytes()).hexdigest() == PIN
    return archive


if __name__ == '__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('output', type=Path)
    print(prepare(parser.parse_args().output.resolve()))
