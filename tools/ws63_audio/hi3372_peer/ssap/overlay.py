"""Enable the pinned SSF audio DB in a disposable headset SDK copy."""
import hashlib
import subprocess
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
OBJECT = "ssf_ssaps.c.obj"
GETTER = "bs_ssaps_get_handle_with_item_id"
ORIGINAL_OBJECT = "6a224bd56ed8bdcbebdc4219333c01a80ce90830b81b1fc82b1e45f0d8307674"


def enable(stage, main, audio, add_at):
    libs = stage / "interim_binary/socmn2/libs/bluetooth/bth/demo_bmic_rx/libsle_service.a"
    tool, = (stage / "tools/bin/compiler").glob("*/*/bin/llvm-objcopy")
    ar = tool.with_name("llvm-ar")
    raw = subprocess.check_output([ar, "p", libs, OBJECT])
    if hashlib.sha256(raw).hexdigest() != ORIGINAL_OBJECT:
        raise ValueError("unsupported Hi3372 SSF native handle database")
    member = stage / OBJECT
    member.write_bytes(raw)
    subprocess.run([tool, "--globalize-symbol", GETTER, member], check=True)
    symbols = subprocess.check_output([tool.with_name("llvm-nm"), member], text=True)
    if " T " + GETTER not in symbols:
        raise ValueError("SSF handle getter is not linkable")
    subprocess.run([ar, "rs", libs, member], check=True)
    for name in ("service_db.c", "service_db.h"):
        shutil.copyfile(HERE / name, main / name)
    for name in ("audio_service_owner.c", "audio_service_owner.h", "audio_service_config.c",
                 "audio_service_config.h", "audio_receive_cache_profile.h"):
        shutil.copyfile(audio / "core" / name, main / name)
    add_at(main / "CMakeLists.txt", "    ${CMAKE_CURRENT_SOURCE_DIR}/peer.c",
           "    ${CMAKE_CURRENT_SOURCE_DIR}/peer.c\n" + "\n".join(
               "    ${CMAKE_CURRENT_SOURCE_DIR}/" + name for name in
               ("service_db.c", "audio_service_config.c", "audio_service_owner.c")))
    # Retain integration calls in the SDK link even before a real owner is ready.
    # Linker -u only retains functions. The discovery-only boot never calls them.
    return ["-Wl,-u," + name for name in (
        "hi3372_pcm_install_service", "hi3372_pcm_resolve_handles", "hi3372_pcm_encode_group",
        "hi3372_pcm_read_source_identity",
        "hi3372_pcm_read_ap", "hi3372_pcm_configure_respond", "hi3372_pcm_capability_reply", "bs_sle_ssaps_register_server",
        "bs_sle_ssaps_unregister_server", "bs_ssap_service_handle_msg")]
