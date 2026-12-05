"""Build the Hi3372 demo_bmic_rx ACPU discovery candidate in a disposable SDK copy."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
AUDIO = HERE.parents[2] / "src/application/ws63/ws63_audio"


def add_at(text_file, anchor, new):
    text = text_file.read_text()
    if text.count(anchor) != 1:
        raise ValueError(f"unexpected SDK entry in {text_file}: {anchor}")
    text_file.write_text(text.replace(anchor, new))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(sdk, output, jobs):
    if output.is_relative_to(sdk) or sdk.is_relative_to(output):
        raise ValueError("SDK and output must be separate directories")
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="pcm3372-") as tmp:
        stage = Path(tmp)
        subprocess.run(["rsync", "-a", "--exclude=/output", "--exclude=/tools/bin/compiler/",
                        str(sdk) + "/", str(stage) + "/"], check=True)
        (stage / "tools/bin/compiler").symlink_to(sdk / "tools/bin/compiler", target_is_directory=True)
        main = stage / "application/melody/demo_bmic_rx/main"
        discovery = sdk.parent / "microphone/include/middleware/services/bts/sle/sle_device_discovery.h"
        native = sdk / "interim_binary/socmn2/libs/bluetooth/bth/demo_bmic_rx/libbth_gle.a"
        if sha(native) != "b770a1dcf59fda2093624e87f38f586d2b53b0ee3ab387b4536d9034df330780":
            raise ValueError("unsupported Hi3372 discovery stack")
        if sha(discovery) != "a6b8a403b949609c8a7a13efe09dac1b72c2d44c6fdf6f9b297a80a345cf0961":
            raise ValueError("unexpected Hi3372 discovery header from SDK companion package")
        shutil.copyfile(discovery, main / "sle_device_discovery.h")
        compile_in(main)
        build_in(stage, jobs, output)


def compile_in(main):
    stage = main.parents[3]
    # Give the diagnostic receiver exclusive SLE discovery ownership on this build.
    # Stock BMIC keeps its services, board init and tasks, but cannot acquire
    # the same radio for the LiveMic product path (or report a false ready).
    add_at(stage / "application/ux/solution/bg/sle/ux_bs_sle.c",
           "    ret = bs_sle_set_config(transmit_mode);",
           "    return UX_ERR_BG_INVALID_PROTOCOL; /* PCM interop candidate owns the radio */\n"
           "    ret = bs_sle_set_config(transmit_mode);")
    for name in ("audio_device_info.c", "audio_device_info.h", "audio_pcm.c", "audio_pcm_pattern.h",
                 "audio_service_wire.c", "audio_service_wire.h"):
        shutil.copyfile(AUDIO / "core" / name, main / name)
    shutil.copyfile(AUDIO / "include/ws63_audio.h", main / "ws63_audio.h")
    for name in ("peer.c", "capability.c", "capability.h"):
        shutil.copyfile(HERE / name, main / name)
    add_at(main / "CMakeLists.txt", "    ${CMAKE_CURRENT_SOURCE_DIR}/main.c",
           "    ${CMAKE_CURRENT_SOURCE_DIR}/main.c\n" + "\n".join(
               f"    ${{CMAKE_CURRENT_SOURCE_DIR}}/{f}" for f in
               ("peer.c", "capability.c", "audio_device_info.c", "audio_service_wire.c", "audio_pcm.c")))
    add_at(main / "CMakeLists.txt", "    app_private_inc_list\n",
           "    app_private_inc_list\n    ${CMAKE_CURRENT_SOURCE_DIR}\n"
           "    ${CMAKE_SOURCE_DIR}/include/middleware/services/bts/sle\n"
           "    ${CMAKE_SOURCE_DIR}/protocol/bt/host/include/sle/sle_service\n")
    add_at(main / "thread_init.c", "    ux_at_cmd_init();",
           "    ux_at_cmd_init();\n    extern void hi3372_pcm_peer_init(void);\n    hi3372_pcm_peer_init();")


def build_in(stage, jobs, output):
    cmd = [sys.executable, "build.py", "demo_bmic_rx", f"-j{jobs}", "-nhso", "-nparse"]
    with (output / "build.log").open("w") as log:
        subprocess.run(cmd, cwd=stage, env={**os.environ, "CCACHE_DIR": str(stage / "ccache")},
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    built = stage / "output/socmn2/acore/demo_bmic_rx"
    cfg = stage / "build/config/target_config/socmn2/sign_cfg"
    with (output / "sign.log").open("w") as log:
        subprocess.run([sys.executable, str(cfg / "change_sign_cfg.py"), "-base",
                        str(cfg / "app.cfg"), "-temp_dir", "output/socmn2/conf/app.cfg",
                        "-input", str(built / "application.bin"), "-output",
                        str(built / "application_signed.bin"), "-type", "0"],
                       cwd=stage, stdout=log, stderr=subprocess.STDOUT, check=True)
    signed = (built / "application_signed.bin").read_bytes()
    raw = (built / "application.bin").read_bytes()
    if len(signed) < 768 + len(raw) or signed[768:768+len(raw)] != raw:
        raise ValueError("signed ACPU body disagrees with the candidate")
    names = ["application.bin", "application_signed.bin", "application.elf", "application.map"]
    for name in names:
        shutil.copyfile(built / name, output / name)
    libs = stage / "interim_binary/socmn2/libs/bluetooth/bth/demo_bmic_rx"
    files = [libs / f for f in ("libsle_service.a", "libbth_saf.a", "libbth_gle.a")]
    files += [stage / "interim_binary/socmn2/bt/standard-socmn2-bt-bmic/bt_signed.bin",
              stage / "interim_binary/socmn2/audio/socmn2_bmic_rx/dsp_signed.bin"]
    manifest = {"target": "demo_bmic_rx", "command": cmd, "sdk": {
        str(f.relative_to(stage)): sha(f) for f in files}, "output": {
            name: sha(output / name) for name in names},
        "native_discovery_header": sha(stage / "application/melody/demo_bmic_rx/main/sle_device_discovery.h"),
        "overlay": {p.name: sha(p) for p in sorted(HERE.glob("*")) if p.suffix in (".py", ".h", ".c")}}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sdk", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("-j", type=int, default=8)
    a = p.parse_args()
    build(a.sdk.resolve(), a.output.resolve(), a.j)
