"""Build and inspect one demo_bmic_rx ACPU HID FOTA container. Offline only."""

import argparse
import configparser
import hashlib
import json
import lzma
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

FORMAT = Path("build/config/target_config/socmn2/fota")
BUILDER = Path("build/script/build_upg_pkg.py")
VERSION = Path("application/melody/demo_bmic_rx/include/build_version_info.h")
SDK_INPUTS = (BUILDER, FORMAT / "fota_format_st.py", FORMAT / "fota.cfg",
              Path("tools/bin/lzma_tool/lzma_tool"), Path("tools/bin/sign_tool/sign_tool_pltuni"))
ACPU = 0x4B0F2D2D
FOTA = 0xCB8D154E


def digest(data):
    return hashlib.sha256(data).digest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def word(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def signed_image(data, from_partition, version):
    require(len(data) >= 0x300, "short ACPU image")
    require((word(data, 0), word(data, 8), word(data, 0x100), word(data, 0x108)) ==
            (0x4B0F2D1E, 256, ACPU, 512), "unexpected product ACPU header")
    size = word(data, 0x124)
    require(0 < size <= len(data) - 0x300, "invalid code length")
    require(from_partition or len(data) == 0x300 + size, "unexpected bytes after signed ACPU")
    image = data[:0x300 + size]
    require(digest(image[0x300:]) == image[0x128:0x148], "ACPU body digest mismatch")
    require(digest(image[:0xC0]) == image[0xC0:0xE0], "stock ACPU key-area digest mismatch")
    require(digest(image[0x100:0x280]) == image[0x280:0x2A0], "stock ACPU code-info digest mismatch")
    require(b"\0" + version.encode("ascii") + b"\0" in image[0x300:], "product version absent from image")
    return image


def inspect(package, expected, version):
    require(len(package) >= 720, "truncated FOTA header")
    for base in (0, 256):
        require(struct.unpack_from("<4I", package, base) == (FOTA, 0x10000, 256, 32),
                "unexpected FOTA key/info format")
        require(digest(package[base:base + 192]) == package[base + 192:base + 224],
                "FOTA key/info digest mismatch")
    require(word(package, 24) == 0x2A13C856, "unexpected FOTA algorithm")
    require(word(package, 328) == 1, "expected exactly one FOTA image")
    require(package[336:448].split(b"\0", 1)[0] == version.encode("ascii"), "FOTA version mismatch")
    table, table_len = struct.unpack_from("<2I", package, 288)
    require((table, table_len) == (512, 48), "unexpected FOTA table")
    require(digest(package[table:table + table_len]) == package[296:328], "FOTA table digest mismatch")
    image_id, header, item_size = struct.unpack_from("<3I", package, table)
    require(image_id == ACPU and header == table + table_len and header + item_size == len(package),
            "invalid partition entry or unaccounted bytes")
    magic, ident, start, size = struct.unpack_from("<4I", package, header)
    require((magic, ident, start) == (0x464F5451, ACPU, header + 160) and start + size == len(package),
            "invalid application header or length")
    require(digest(package[header:start]) == package[table + 12:table + 44], "application header digest mismatch")
    compressed = package[start:]
    require(digest(compressed) == package[header + 16:header + 48], "compressed content digest mismatch")
    require(word(package, header + 84) == len(expected), "expanded length mismatch")
    require((word(package, header + 96), word(package, header + 100)) == (0x3C7896E1, 0),
            "expected SOCMN2 LZMA without re-encryption")
    require(compressed[13:16] == bytes(3), "invalid SDK LZMA padding")
    decoder = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE, memlimit=32 << 20)
    result = decoder.decompress(compressed[:13] + compressed[16:], max_length=len(expected) + 1)
    require(result == expected and decoder.eof and len(decoder.unused_data) < 16 and
            not any(decoder.unused_data), "expanded payload differs from entire signed input")
    return {
        "fota_sha256": digest(package).hex(), "fota_size": len(package), "image_count": 1,
        "image_id": hex(image_id), "acpu_signed_sha256": digest(expected).hex(),
        "acpu_signed_size": len(expected), "acpu_code_sha256": digest(expected[0x300:]).hex(),
        "product_version": version, "outer_key_algorithm": hex(word(package, 24)),
        "fota_key_version": word(package, 36), "fota_info_version": word(package, 272),
        "fota_image_version": word(package, header + 88),
        "inner_key_version": word(expected, 36), "inner_code_version": word(expected, 0x110),
        "integrity": "SDK SignSuite 4 SHA-256 key/info areas and image hash chain, exact LZMA expansion",
        "device_acceptance": "not tested",
    }


# Same build_upg_pkg.begin and user_firmware_version input as demo_bmic_rx/build_demo.py.
# Isolate SDK side effects (chmod, intermediate LZMA files, and relative paths).
RUN = """
from pathlib import Path
from types import SimpleNamespace
import sys
sys.path.insert(0, 'build/script')
from build_upg_pkg import begin
root = Path.cwd()
fmt = root / 'build/config/target_config/socmn2/fota'
begin(SimpleNamespace(app_name='melody_demo_bmic_rx_update', upg_format_path=str(fmt),
      base=str(fmt / 'fota.cfg'), temp_dir=str(root / 'temp'), old_images='',
      new_images=str(root / 'application_signed.bin') + '=application', output_dir=str(root),
      type=0, sign_tool=0, user_firmware_version=sys.argv[1]))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--partition-backup", action="store_true", help="extract declared signed ACPU from full backup")
    args = parser.parse_args()
    sdk, out = args.sdk.resolve(), args.out.resolve()
    require(out != sdk and sdk not in out.parents, "output must be outside the reference SDK")
    data = args.source.read_bytes()
    require(digest(data).hex() == args.source_sha256.lower(), "source SHA-256 mismatch")
    match = re.search(r'^#define\s+VERSION_STRING\s+"([^"]+)"', (sdk / VERSION).read_text(), re.MULTILINE)
    require(match is not None, "missing product version")
    version = match.group(1)
    image = signed_image(data, args.partition_backup, version)
    cfg = configparser.ConfigParser()
    cfg.read(sdk / FORMAT / "fota.cfg")
    require(cfg["SIGN_CFG"]["SignSuite"] == "4", "only SDK default SignSuite 4 is supported by this inspector")
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="hi3372-audio-fota-") as name:
        stage = Path(name)
        for rel in SDK_INPUTS:
            (stage / rel).parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(sdk / rel, stage / rel)
        (stage / "application_signed.bin").write_bytes(image)
        with (out / "build.log").open("wb") as log:
            subprocess.run([sys.executable, "-B", "-c", RUN, version], cwd=stage, check=True,
                           stdout=log, stderr=subprocess.STDOUT)
        pkg = stage / "melody_demo_bmic_rx_update.fwpkg"
        report = inspect(pkg.read_bytes(), image, version)
        shutil.copyfile(pkg, out / pkg.name)
    report["source_sha256"] = digest(data).hex()
    report["signed_source_from_partition"] = args.partition_backup
    report["sdk_inputs"] = {str(p): digest((sdk / p).read_bytes()).hex() for p in (*SDK_INPUTS, VERSION)}
    (out / "verify.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report["fota_sha256"], out / pkg.name)


if __name__ == "__main__":
    main()
