"""Prepare or compare the physical ACPU erase span for the identified FangGe board. Offline only."""

import argparse
import hashlib
import json
from pathlib import Path

from fota import require, signed_image


SECTOR = 4096
START = 0x2D000
PARTITION_SIZE = 0x1E0000
STOCK = "aab3cb4e403647cfce854482d110534a2c6dfea3a47728d8bb31c66c60fa37a6"
PRODUCT_VERSION = "1.1.10.00"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def images(backup, candidate, expected_hash):
    require(len(backup) == PARTITION_SIZE and sha(backup) == STOCK, "wrong original partition")
    require(0 < len(candidate) <= len(backup) and sha(candidate) == expected_hash,
            "wrong candidate length or hash")
    signed_image(backup, True, PRODUCT_VERSION)
    signed_image(candidate, False, PRODUCT_VERSION)
    require(backup[:0x100] == candidate[:0x100] and backup[0x100:0x124] == candidate[0x100:0x124],
            "candidate and original ACPU product headers differ")
    end = (len(candidate) + SECTOR - 1) // SECTOR * SECTOR
    return backup[:end], candidate + backup[len(candidate):end]


def check_readback(actual, expected, path, base=START):
    if len(actual) != len(expected):
        raise ValueError(f"{path}: read {len(actual)} bytes, expected {len(expected)}")
    if actual != expected:
        offset = next(i for i, (a, b) in enumerate(zip(actual, expected)) if a != b)
        raise ValueError(f"{path}: first differing NOR offset {base + offset:#x}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("sha256", help="frozen candidate hash")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--prepare", type=Path, metavar="NEW_DIRECTORY")
    action.add_argument("--compare", choices=("candidate", "original"))
    parser.add_argument("--readback", type=Path, action="append", default=[])
    args = parser.parse_args()
    if bool(args.readback) != bool(args.compare):
        parser.error("--compare requires at least one --readback; --prepare accepts none")
    candidate = args.candidate.read_bytes()
    original, installed = images(args.backup.read_bytes(), candidate, args.sha256)
    report = {
        "physical_offset": START, "exclusive_end": START + len(installed), "sector_bytes": SECTOR,
        "sector_count": len(installed) // SECTOR, "signed_bytes": len(candidate),
        "signed_sha256": args.sha256, "whole_original_acpu_sha256": STOCK,
        "preserved_final_sector_bytes": len(installed) - len(candidate),
        "original_span_sha256": sha(original), "candidate_span_sha256": sha(installed),
    }
    if args.prepare:
        args.prepare.mkdir(mode=0o700, exist_ok=False)
        (args.prepare / "original-span.bin").write_bytes(original)
        (args.prepare / "candidate-span.bin").write_bytes(installed)
        (args.prepare / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    else:
        expected = installed if args.compare == "candidate" else original
        for path in args.readback:
            check_readback(path.read_bytes(), expected, path)
        report["compared_as"] = args.compare
        report["files_matching_exactly"] = [str(p) for p in args.readback]
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
