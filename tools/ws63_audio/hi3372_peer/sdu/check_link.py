"""Check the two real demo_bmic_rx FSM handler addresses in a linked RV32 ELF."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def check(elf, tools):
    def read(tool, *args):
        return subprocess.check_output([tools / tool, *args, elf], text=True)

    symbols = {parts[2]: int(parts[0], 16)
               for row in read("llvm-nm", "--defined-only").splitlines()
               if len(parts := row.split()) == 3}
    rows = []
    for kind, expected in (("icb", "__wrap_hci_tl_gle_recv_icb_data_proc"),
                           ("imb", "hci_tl_gle_recv_imb_data_proc")):
        producer = "hci_tl_recv_data_buff_gle_" + kind
        asm = read("llvm-objdump", "-d", "--disassemble-symbols=" + producer)
        # The pinned product builds a1 using this LUI/ADDI pair and passes
        # it to the original FSM. A changed producer requires another audit.
        targets = re.findall(r"\blui\s+a1, (\d+)\b.*?\baddi\s+a1, a1, (-?\d+)\b"
                             r".*?\bjal\s+ra, [^\n]*fsm_event_func_external", asm, flags=re.S)
        if len(targets) != 1:
            raise ValueError(f"unrecognized FSM handler construction in {producer}")
        high, low = map(int, targets[0])
        address = ((high << 12) + low) & 0xffffffff
        if symbols.get(expected) != address:
            raise ValueError(f"{producer} installs {address:#x}, expected {expected}")
        rows.append({"producer": producer, "handler": expected, "address": hex(address)})
    return {"elf_sha256": hashlib.sha256(elf.read_bytes()).hexdigest(), "registrations": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    parser.add_argument("llvm_tools", type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.elf, args.llvm_tools), indent=2))
