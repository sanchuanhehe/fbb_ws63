"""Build the Hi3372 demo_bmic_rx ACPU discovery candidate in a disposable SDK copy."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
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


def _restart_slot_profile(signed):
    # The partition bounds are a build check only. The old release and its
    # approved erase/readback window must never expand as a side effect.
    from flash_span import PARTITION_SIZE, PRODUCT_VERSION, SECTOR, START, signed_image
    if not 0 < len(signed) <= PARTITION_SIZE:
        raise ValueError("restart slots exceed the FangGe ACPU partition")
    signed_image(signed, False, PRODUCT_VERSION)
    sectors = (len(signed)+SECTOR-1)//SECTOR
    return dict(version=1, bytes=64, window=2, psn_base="runtime", diagnostic_only=True,
                partition_start=START, partition_bytes=PARTITION_SIZE, signed_bytes=len(signed),
                sector_bytes=SECTOR, sectors=sectors, tail_bytes=sectors*SECTOR-len(signed))


def build(sdk, output, jobs, ssap_db=False, host_sdu=False, connect_309=False, discover=False,
          capabilities=False, configure=False, publish_source=False, configure_sink=False, native_parent=False,
          native_group=False, native_controller_group=False, native_fixed_group=False, native_open_control=False,
          trace_member_hci=False, native_label_control=False, native_standard_create=False, native_incoming_control=False,
          local_feature_control=False, standard_fixed_group=False, target_309_address=None, stock_acb_offset=False,
          stock_acb_offset_phase_control=False, stock_peer_schedule_control=False, stock_peer_gfsk_2m=False,
          observe_incoming_label=False, incoming_member_readiness=False, incoming_label_response=False,
          local_label_update=False, peer_control=False, native_media=False, rx_lead=False, tx_dispatch=False,
          retire_host_drop=False, check_group_install=False, member_clock=False, member_remote_features=False,
          member_history=False, member_queue=False, member_auth=False, ccm_selector=False,
          parent_protection=None, member_events=False, media_restart=False, restart_queue=False,
          restart_slots=False, *, stock_peer_ft2_2m=False, stock_peer_ft2_2m_p0=False,
          first_phase=False, restart_edge=False):
    if restart_edge and not first_phase:
        raise ValueError("restart edge requires first phase")
    if first_phase and not stock_peer_ft2_2m_p0:
        raise ValueError("first phase requires the retained FT2/P0 group")
    ft2 = stock_peer_ft2_2m or stock_peer_ft2_2m_p0
    if ft2 and (stock_peer_gfsk_2m or (stock_peer_ft2_2m and stock_peer_ft2_2m_p0)
                or not restart_slots or not stock_peer_schedule_control):
        raise ValueError("FT2 requires the exclusive RS01 stock peer schedule")
    stock_media_2m = stock_peer_gfsk_2m or ft2
    if restart_slots and not restart_queue:
        raise ValueError("restart slots require the observed restart queue profile")
    if restart_queue and not (media_restart and member_remote_features and check_group_install
                              and tx_dispatch and rx_lead and retire_host_drop):
        raise ValueError("restart queue requires the retained, observed G member and guarded retirement")
    if media_restart:
        if (not (member_clock and native_label_control and native_media and stock_media_2m)
                or target_309_address != "026300000309" or parent_protection is not None
                or native_standard_create or native_incoming_control or local_label_update
                or member_history or member_queue or member_auth or ccm_selector or member_events):
            raise ValueError("retained START requires the fixed 309 G member clock and dual Host paths")
        bt = sdk / "interim_binary/socmn2/bt/standard-socmn2-bt-bmic/bt_signed.bin"
        if sha(bt) != "79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36":
            raise ValueError("unexpected retained member Controller")
    if member_events and (not ccm_selector or not native_label_control or not native_media or
                          native_standard_create or native_incoming_control or local_label_update or
                          parent_protection is not None):
        raise ValueError("member events need the outbound protected 309 media/label profile")
    if parent_protection is not None:
        if (type(parent_protection) is not int or parent_protection not in (0, 1)
                or target_309_address != "026300000309" or any((
                    ssap_db, host_sdu, discover, capabilities, configure, publish_source, configure_sink,
                    native_parent, native_group, native_controller_group, native_fixed_group, native_open_control,
                    trace_member_hci, native_label_control, native_standard_create, native_incoming_control,
                    local_feature_control, standard_fixed_group, stock_acb_offset, stock_acb_offset_phase_control,
                    stock_peer_schedule_control, stock_peer_gfsk_2m, observe_incoming_label, incoming_member_readiness,
                    incoming_label_response, local_label_update, peer_control, native_media, rx_lead, tx_dispatch,
                    retire_host_drop, check_group_install, member_clock, member_remote_features, member_history,
                    member_queue, member_auth, ccm_selector))):
            raise ValueError('isolated parent protection requires only the dedicated 309 peer and MIC')
        bt = sdk / 'interim_binary/socmn2/bt/standard-socmn2-bt-bmic/bt_signed.bin'
        if sha(bt) != '79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36':
            raise ValueError('unexpected parent Controller')
        discover = True  # reuse CM ownership, no SSAP in the dedicated branch
    if ccm_selector and (not member_auth or target_309_address != "026300000309" or not stock_peer_gfsk_2m):
        raise ValueError("selector requires the 2 MHz MEMBER_AUTH G with the fixed 309 peer")
    if member_auth and (not member_queue or native_incoming_control):
        raise ValueError("member auth requires the outbound MEMBER_QUEUE profile")
    if member_queue and not member_history:
        raise ValueError("member queue requires the MEMBER_HISTORY profile")
    if member_history and not member_remote_features:
        raise ValueError("member history requires the bound CM feature profile")
    if member_remote_features and not member_clock:
        raise ValueError("remote features require the isolated MEMBER_CLOCK profile")
    if member_clock and not check_group_install:
        raise ValueError("member clock requires the four authenticated GROUP_INSTALL observations")
    if check_group_install and not retire_host_drop:
        raise ValueError("installation sampling requires the pinned HOST_CANCEL profile")
    if retire_host_drop and not tx_dispatch:
        raise ValueError("terminal Host cancellation requires both TX dispatch observers")
    if tx_dispatch and not rx_lead:
        raise ValueError("TX dispatch observation is scoped to the authenticated RX_LEAD profile")
    if rx_lead and not native_media:
        raise ValueError("RX lead only applies to a normal authenticated media START")
    if native_media and not peer_control:
        raise ValueError("native media requires the authenticated peer-control owner")
    if peer_control and (not host_sdu or not stock_media_2m or local_label_update or ssap_db):
        raise ValueError("peer control requires the single-owner guarded 309 Host path profile")
    if local_label_update and not stock_peer_gfsk_2m:
        raise ValueError("local label update requires the isolated 309 GFSK member profile")
    if incoming_label_response and not incoming_member_readiness:
        raise ValueError("label response requires the pinned incoming member readiness trial")
    if incoming_member_readiness and not observe_incoming_label:
        raise ValueError("member readiness requires the pinned incoming label observation")
    if observe_incoming_label and (not native_incoming_control or target_309_address != "026300000309"):
        raise ValueError("incoming label observation requires the isolated 309 incoming control trial")
    if native_incoming_control and (native_label_control or native_standard_create or trace_member_hci):
        raise ValueError("incoming OPEN cannot run the outgoing member or label test")
    native_label_control = native_label_control or native_standard_create
    trace_member_hci = trace_member_hci or native_label_control or incoming_label_response
    native_open_control = native_open_control or trace_member_hci or native_incoming_control
    if stock_acb_offset and (not native_label_control or native_incoming_control or native_standard_create or
                             target_309_address != '026300000309'):
        raise ValueError("stock ACB offset requires the isolated 309 stock member control trial")
    if stock_acb_offset_phase_control and not stock_acb_offset:
        raise ValueError("ACB phase control requires the original offset command")
    if stock_peer_schedule_control and not stock_acb_offset_phase_control:
        raise ValueError("peer schedule control requires the same offset and isolated OPEN baseline")
    if stock_peer_gfsk_2m and not stock_peer_schedule_control:
        raise ValueError("2 MHz GFSK is limited to the registered stock peer control")
    if standard_fixed_group and (native_open_control or native_fixed_group):
        raise ValueError("the standard fixed group trial is separate from stock group or OPEN")
    native_fixed_group = native_fixed_group or native_open_control or standard_fixed_group
    native_controller_group = native_controller_group or native_fixed_group
    if native_controller_group and (ssap_db or (host_sdu and (not stock_media_2m or local_label_update))):
        raise ValueError("the Controller group trial needs exclusive ISO callback ownership")
    native_group = native_group or native_controller_group
    native_parent = native_parent or native_group
    configure_sink = configure_sink or native_parent
    publish_source = publish_source or configure_sink
    configure = configure or publish_source
    capabilities = capabilities or configure
    discover = discover or capabilities
    connect_309 = connect_309 or discover
    if target_309_address is not None:
        if (not connect_309 or not re.fullmatch('[0-9a-fA-F]{12}', target_309_address) or
                target_309_address.lower() in ('000000000000', 'ffffffffffff', 'eeef339b8d5c')):
            raise ValueError('target 309 address must be a distinct public peer in SDK array order')
        target_309_address = target_309_address.lower()
    if local_feature_control and (connect_309 or ssap_db or host_sdu):
        raise ValueError("local feature control requires the standalone radio owner")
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
        flags = []
        if local_feature_control:
            for name in ("peer_local_features.c", "peer_local_features.h"):
                shutil.copyfile(HERE / name, main / name)
            add_at(main / "CMakeLists.txt", "    ${CMAKE_CURRENT_SOURCE_DIR}/peer.c",
                   "    ${CMAKE_CURRENT_SOURCE_DIR}/peer.c\n    ${CMAKE_CURRENT_SOURCE_DIR}/peer_local_features.c")
            add_at(main / "peer.c", '#include "soc_osal.h"',
                   '#define HI3372_LOCAL_FEATURE_CONTROL 1\n#include "soc_osal.h"')
            flags.extend(("-Wl,--wrap=hci_data_send", "-Wl,--wrap=hci_tl_gle_recv_event_proc",
                          "-Wl,--wrap=gle_hci_command_remove"))
        if connect_309:
            cm = discovery.with_name("sle_connection_manager.h")
            if sha(cm) != "0c3bf05fc1a472eacfba5464d2d7009639f256ded59f878e4b3be497379ff05b":
                raise ValueError("unsupported companion SLE connection header")
            shutil.copyfile(cm, main / cm.name)
            for name in ("peer_connect.c", "peer_connect.h"):
                shutil.copyfile(HERE / name, main / name)
            add_at(main / "CMakeLists.txt", "    ${CMAKE_CURRENT_SOURCE_DIR}/peer.c",
                   "    ${CMAKE_CURRENT_SOURCE_DIR}/peer.c\n    ${CMAKE_CURRENT_SOURCE_DIR}/peer_connect.c")
            add_at(main / "peer.c", '#include "soc_osal.h"', '#define HI3372_PCM_CONNECT_309 1\n#include "soc_osal.h"')
        if discover:
            for name in ("peer_services.c", "peer_services.h"):
                shutil.copyfile(HERE / name, main / name)
            add_at(main / "CMakeLists.txt", "    ${CMAKE_CURRENT_SOURCE_DIR}/peer_connect.c",
                   "    ${CMAKE_CURRENT_SOURCE_DIR}/peer_connect.c\n    ${CMAKE_CURRENT_SOURCE_DIR}/peer_services.c")
            add_at(main / "peer_connect.c", '#include "peer_connect.h"',
                   '#define HI3372_DISCOVER_SERVICES 1\n#include "peer_connect.h"')
        if capabilities:
            for name in ("peer_capabilities.c", "peer_capabilities.h"):
                shutil.copyfile(HERE / name, main / name)
            for name in ("audio_service_peer.c", "audio_service_peer.h", "audio_service_config.h"):
                shutil.copyfile(AUDIO / "core" / name, main / name)
            add_at(main / "peer_services.c", '#include "peer_services.h"',
                   '#define HI3372_READ_CAPABILITIES 1\n#include "peer_services.h"')
            add_at(main / "CMakeLists.txt", "    ${CMAKE_CURRENT_SOURCE_DIR}/peer_services.c",
                   "    ${CMAKE_CURRENT_SOURCE_DIR}/peer_services.c\n    ${CMAKE_CURRENT_SOURCE_DIR}/peer_capabilities.c\n"
                   "    ${CMAKE_CURRENT_SOURCE_DIR}/audio_service_peer.c")
        if configure:
            for name in ("peer_configure.c", "peer_configure.h"):
                shutil.copyfile(HERE / name, main / name)
            for name in ("audio_service_config.c", "audio_receive_cache_profile.h"):
                shutil.copyfile(AUDIO / "core" / name, main / name)
            for source in ("peer_services.c", "peer_capabilities.c"):
                add_at(main / source, '#include "peer_capabilities.h"',
                       '#define HI3372_CONFIGURE_SOURCE 1\n#include "peer_capabilities.h"')
            add_at(main / "CMakeLists.txt", "    ${CMAKE_CURRENT_SOURCE_DIR}/peer_capabilities.c",
                   "    ${CMAKE_CURRENT_SOURCE_DIR}/peer_capabilities.c\n    ${CMAKE_CURRENT_SOURCE_DIR}/peer_configure.c\n"
                   "    ${CMAKE_CURRENT_SOURCE_DIR}/audio_service_config.c")
        if publish_source:
            for name in ("peer_source_identity.c","peer_source_identity.h"):
                shutil.copyfile(HERE / name,main / name)
            add_at(main / "peer_services.c", '#include "peer_services.h"',
                   '#define HI3372_PUBLISH_SOURCE 1\n#include "peer_services.h"')
            add_at(main / "CMakeLists.txt","    ${CMAKE_CURRENT_SOURCE_DIR}/peer_configure.c",
                   "    ${CMAKE_CURRENT_SOURCE_DIR}/peer_configure.c\n    ${CMAKE_CURRENT_SOURCE_DIR}/peer_source_identity.c")
        if configure_sink:
            for source in ("peer_capabilities.c", "peer_configure.c"):
                add_at(main / source, '#include "peer_configure.h"',
                       '#define HI3372_CONFIGURE_SINK 1\n#include "peer_configure.h"')
        if target_309_address:
            initializer = ', '.join(f'0x{byte:02x}' for byte in bytes.fromhex(target_309_address))
            add_at(main / 'peer_connect.c', '#include "peer_connect.h"',
                   f'#define HI3372_TARGET_309_BYTES {initializer}\n#include "peer_connect.h"')
        if parent_protection is not None:
            for name in ('peer_protection_request.c', 'peer_protection_request.h'):
                shutil.copyfile(HERE / name, main / name)
            add_at(main / 'CMakeLists.txt', '    ${CMAKE_CURRENT_SOURCE_DIR}/peer_services.c',
                   '    ${CMAKE_CURRENT_SOURCE_DIR}/peer_services.c\n'
                   '    ${CMAKE_CURRENT_SOURCE_DIR}/peer_protection_request.c')
            for source in ('peer_connect.c', 'peer_services.c', 'peer_protection_request.c'):
                path = main / source
                path.write_text('#define HI3372_PROTECTION_REQUEST 1\n'
                                f'#define HI3372_PROTECTION_MODE {parent_protection}\n' + path.read_text())
            flags.append('-Wl,--wrap=gle_aa_enable_encryption')
        if native_parent or parent_protection is not None:
            add_at(main / "peer_connect.c", '#include "peer_connect.h"',
                   '#define HI3372_NATIVE_PARENT_10MS 1\n#include "peer_connect.h"')
        if native_group:
            for name in ("peer_iso_group.c", "peer_iso_group.h"):
                shutil.copyfile(HERE / name, main / name)
            for source in ("peer_capabilities.c", "peer_configure.c"):
                add_at(main / source, '#include "peer_configure.h"',
                       '#define HI3372_NATIVE_ISO_GROUP 1\n#include "peer_configure.h"')
            add_at(main / "CMakeLists.txt", "    ${CMAKE_CURRENT_SOURCE_DIR}/peer_configure.c",
                   "    ${CMAKE_CURRENT_SOURCE_DIR}/peer_configure.c\n    ${CMAKE_CURRENT_SOURCE_DIR}/peer_iso_group.c")
            flags.extend(("-Wl,--wrap=gle_dm_iso_create_group_info", "-Wl,--wrap=gle_dm_iso_rmv_group_info"))
        if native_controller_group:
            for source, header in (("peer_capabilities.c", "peer_configure.h"),
                                   ("peer_configure.c", "peer_configure.h"), ("peer_iso_group.c", "peer_iso_group.h")):
                include = f'#include "{header}"'
                add_at(main / source, include, '#define HI3372_NATIVE_CONTROLLER_GROUP 1\n' + include)
            flags.extend(("-Wl,--wrap=gle_dm_iso_update_group_info", "-Wl,--wrap=gle_hci_cmd_send_proc",
                          "-Wl,--wrap=gle_hci_command_remove", "-Wl,--wrap=hci_data_send",
                          "-Wl,--wrap=hci_tl_gle_recv_event_proc"))
        if native_fixed_group:
            add_at(main / "peer_iso_group.c", '#include "peer_iso_group.h"',
                   '#define HI3372_NATIVE_FIXED_GROUP 1\n#include "peer_iso_group.h"')
        if stock_peer_gfsk_2m:
            add_at(main / "peer_iso_group.c", '#include "peer_iso_group.h"',
                   '#define HI3372_STOCK_PEER_GFSK_2M 1\n#include "peer_iso_group.h"')
        if ft2:
            flag = "HI3372_STOCK_PEER_FT2_2M_P0" if stock_peer_ft2_2m_p0 else "HI3372_STOCK_PEER_FT2_2M"
            add_at(main / "peer_iso_group.c", '#include "peer_iso_group.h"',
                   f'#define {flag} 1\n#include "peer_iso_group.h"')
        if standard_fixed_group:
            add_at(main / "peer_iso_group.c", '#include "peer_iso_group.h"',
                   '#define HI3372_STANDARD_FIXED_GROUP 1\n#include "peer_iso_group.h"')
        if native_open_control:
            for source, header in (("peer_capabilities.c", "peer_configure.h"),
                                   ("peer_configure.c", "peer_configure.h"), ("peer_iso_group.c", "peer_iso_group.h")):
                include = f'#include "{header}"'
                add_at(main / source, include, '#define HI3372_NATIVE_OPEN_CONTROL 1\n' + include)
        if trace_member_hci:
            add_at(main / "peer_iso_group.c", '#include "peer_iso_group.h"',
                   '#define HI3372_TRACE_MEMBER_HCI 1\n#include "peer_iso_group.h"')
        if native_label_control:
            add_at(main / "peer_iso_group.c", '#include "peer_iso_group.h"',
                   '#define HI3372_NATIVE_LABEL_CONTROL 1\n#include "peer_iso_group.h"')
        if local_label_update:
            add_at(main / "peer_iso_group.c", '#include "peer_iso_group.h"',
                   '#define HI3372_LOCAL_LABEL_UPDATE 1\n#include "peer_iso_group.h"')
        if native_standard_create:
            add_at(main / "peer_iso_group.c", '#include "peer_iso_group.h"',
                   '#define HI3372_NATIVE_STANDARD_CREATE 1\n#include "peer_iso_group.h"')
        if stock_acb_offset:
            for source, include in (("peer.c", '#include "soc_osal.h"'),
                                    ("peer_iso_group.c", '#include "peer_iso_group.h"')):
                defines = '#define HI3372_STOCK_ACB_OFFSET 1\n'
                if stock_acb_offset_phase_control:
                    defines += '#define HI3372_STOCK_ACB_OFFSET_PHASE_CONTROL 1\n'
                add_at(main / source, include, defines + include)
        if stock_peer_schedule_control:
            for source, include in (("peer_connect.c", '#include "peer_connect.h"'),
                                    ("peer_iso_group.c", '#include "peer_iso_group.h"')):
                add_at(main / source, include, '#define HI3372_STOCK_PEER_SCHEDULE 1\n' + include)
        if native_incoming_control:
            for source, header in (("peer_capabilities.c", "peer_capabilities.h"),
                                   ("peer_configure.c", "peer_configure.h"), ("peer_iso_group.c", "peer_iso_group.h"),
                                   ("peer_services.c", "peer_services.h")):
                include = f'#include "{header}"'
                add_at(main / source, include, '#define HI3372_NATIVE_INCOMING_CONTROL 1\n' + include)
        if observe_incoming_label:
            for source, header in (("peer_capabilities.c", "peer_capabilities.h"), ("peer_iso_group.c", "peer_iso_group.h")):
                include = f'#include "{header}"'
                add_at(main / source, include, '#define HI3372_INCOMING_LABEL_OBSERVE 1\n' + include)
        if incoming_member_readiness:
            add_at(main / "peer_configure.c", '#include "peer_configure.h"',
                   '#define HI3372_INCOMING_MEMBER_READINESS 1\n#include "peer_configure.h"')
        if incoming_label_response:
            add_at(main / "peer_iso_group.c", '#include "peer_iso_group.h"',
                   '#define HI3372_INCOMING_LABEL_RESPONSE 1\n#include "peer_iso_group.h"')
        libs = stage / "interim_binary/socmn2/libs/bluetooth/bth/demo_bmic_rx"
        original = {f.name: sha(f) for f in (libs / "libsle_service.a", libs / "libbth_gle.a", libs / "libbt_all.a", libs / "libbg_common.a")}
        if native_controller_group or local_feature_control:
            image = stage / "interim_binary/socmn2/bt/standard-socmn2-bt-bmic/bt_signed.bin"
            if (original["libbth_gle.a"] != "b770a1dcf59fda2093624e87f38f586d2b53b0ee3ab387b4536d9034df330780" or
                    sha(image) != "79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36"):
                raise ValueError("the native Controller ABI applies only to the reviewed Host and BT image")
        if local_feature_control and original["libbt_all.a"] != "91796991462c37eaad5e11ac62cafd194a375ac21d43492e67c1c31f48a52a4c":
            raise ValueError("unsupported Hi3372 DLI event ABI")
        if ssap_db:
            from ssap.overlay import enable
            flags.extend(enable(stage, main, AUDIO, add_at))
        if native_controller_group and host_sdu:
            for source, header in (("peer_configure.c", "peer_configure.h"), ("peer_iso_group.c", "peer_iso_group.h")):
                include = f'#include "{header}"'
                add_at(main / source, include, '#define HI3372_NATIVE_HOST_SDU 1\n' + include)
        if peer_control:
            for name in ("peer_local_audio.c", "peer_local_audio.h"):
                shutil.copyfile(HERE / name, main / name)
            for name in ("audio_service_owner.c", "audio_service_owner.h"):
                shutil.copyfile(AUDIO / "core" / name, main / name)
            for name in ("peer_local_audio", "peer_source_identity", "peer_services", "peer_configure", "peer_iso_group"):
                include = f'#include "{name}.h"'
                add_at(main / (name + ".c"), include, '#define HI3372_PEER_CONTROL 1\n' + include)
            add_at(main / "CMakeLists.txt", "    ${CMAKE_CURRENT_SOURCE_DIR}/peer_source_identity.c",
                   "    ${CMAKE_CURRENT_SOURCE_DIR}/peer_source_identity.c\n    ${CMAKE_CURRENT_SOURCE_DIR}/peer_local_audio.c\n"
                   "    ${CMAKE_CURRENT_SOURCE_DIR}/audio_service_owner.c")
        if host_sdu:
            if original["libbg_common.a"] != "c74300be9ddb4f8be81076703cca6d6965931b9907f4e24b74db1357681da6c2":
                raise ValueError("unsupported Hi3372 Host work completion ownership")
            if original["libbt_all.a"] != "91796991462c37eaad5e11ac62cafd194a375ac21d43492e67c1c31f48a52a4c":
                raise ValueError("unsupported Hi3372 DLI demultiplexer")
            if original["libbth_gle.a"] != "b770a1dcf59fda2093624e87f38f586d2b53b0ee3ab387b4536d9034df330780":
                raise ValueError("unsupported Hi3372 Host SDU library")
            for name in ("pcm_sdu.c", "pcm_sdu.h", "pcm_path.c", "pcm_path.h", "pcm_path_native.h"):
                shutil.copyfile(HERE / "sdu" / name, main / name)
            add_at(main / "CMakeLists.txt", "    ${CMAKE_CURRENT_SOURCE_DIR}/peer.c",
                   "    ${CMAKE_CURRENT_SOURCE_DIR}/peer.c\n    ${CMAKE_CURRENT_SOURCE_DIR}/pcm_sdu.c\n    ${CMAKE_CURRENT_SOURCE_DIR}/pcm_path.c")
            flags.append("-Wl,--wrap=hci_tl_gle_recv_icb_data_proc")
            # Keep the actual local path request, result and owner-facing lifecycle
            # in the candidate for ABI inspection, even before it has a live AS.
            for symbol in ("pcm_path_setup", "pcm_path_remove", "pcm_path_result", "pcm_path_cancel",
                           "pcm_sdu_bind", "pcm_sdu_stop", "pcm_sdu_retired"):
                flags.append("-Wl,-u,hi3372_" + symbol)
        if (ssap_db or native_media) and host_sdu:
            if original["libsle_service.a"] != "cb8a73d394ad5ac1887560516f8ca447db61ebcc5a8e4fbe4b14f8d4afd01e7d":
                raise ValueError("unsupported SSF parent-connection to device mapping")
            for name in ("pcm_media.c", "pcm_media.h", "pcm_media_native.h"):
                shutil.copyfile(HERE / "sdu" / name, main / name)
            add_at(main / "CMakeLists.txt", "    ${CMAKE_CURRENT_SOURCE_DIR}/pcm_sdu.c",
                   "    ${CMAKE_CURRENT_SOURCE_DIR}/pcm_sdu.c\n    ${CMAKE_CURRENT_SOURCE_DIR}/pcm_media.c")
            if native_media:
                for name in ("peer_local_audio", "peer_source_identity", "peer_configure", "peer_iso_group",
                             "pcm_sdu", "pcm_media"):
                    src = main / (name + ".c")
                    lead = "#define HI3372_RX_LEAD 1\n" if rx_lead and name == "peer_local_audio" else ""
                    restart = "#define HI3372_MEDIA_RESTART 1\n" if media_restart else ""
                    if ft2 and name == "peer_local_audio":
                        restart += "#define HI3372_FT2_SED 1\n"
                        if first_phase:
                            restart += "#define HI3372_FT2_SYNC64 1\n#define HI3372_FIRST_PHASE 1\n"
                            if restart_edge:
                                restart += "#define HI3372_RESTART_EDGE 1\n"
                            shutil.copyfile(HERE / "peer_first_phase.h", main / "peer_first_phase.h")
                    if restart_queue and name == "peer_local_audio":
                        restart += "#define HI3372_RESTART_QUEUE 1\n"
                    if restart_slots and name in ("peer_local_audio", "peer_iso_group"):
                        restart += "#define HI3372_RESTART_SLOTS 1\n"
                    src.write_text("#define HI3372_NATIVE_MEDIA 1\n" + lead + restart + src.read_text())
                if check_group_install:
                    shutil.copyfile(HERE / "peer_install_check.h", main / "peer_install_check.h")
                    add_at(main / "peer_local_audio.c", "#define HI3372_NATIVE_MEDIA 1",
                           "#define HI3372_NATIVE_MEDIA 1\n#define HI3372_CHECK_GROUP_INSTALL 1")
                if member_clock:
                    if member_history:
                        add_at(main / "peer_local_audio.c", "#define HI3372_CHECK_GROUP_INSTALL 1",
                               "#define HI3372_CHECK_GROUP_INSTALL 1\n#define HI3372_MEMBER_HISTORY 1" +
                               ("\n#define HI3372_MEMBER_QUEUE 1" if member_queue else ""))
                    if member_auth:
                        add_at(main / "peer_local_audio.c", "#define HI3372_MEMBER_QUEUE 1",
                               "#define HI3372_MEMBER_QUEUE 1\n#define HI3372_MEMBER_AUTH 1" +
                               ("\n#define HI3372_CCM_SELECTOR 1" if ccm_selector else ""))
                        add_at(main / "peer_services.c", "#define HI3372_PEER_CONTROL 1",
                               "#define HI3372_PEER_CONTROL 1\n#define HI3372_MEMBER_QUEUE 1\n#define HI3372_MEMBER_AUTH 1")
                        if member_events:
                            shutil.copyfile(HERE / "peer_member_events.h", main / "peer_member_events.h")
                            for name in ("peer_services.c", "peer_iso_group.c", "peer_local_audio.c"):
                                path = main / name
                                path.write_text("#define HI3372_MEMBER_EVENTS 1\n" + path.read_text())
                    if member_remote_features:
                        add_at(main / "peer_connect.c", '#include "peer_connect.h"',
                               '#define HI3372_MEMBER_CLOCK 1\n#define HI3372_MEMBER_REMOTE_FEATURES 1\n'
                               '#include "peer_connect.h"')
                    shutil.copyfile(HERE / "peer_media_rate.h", main / "peer_media_rate.h")
                    for name in ("peer_local_audio.c", "peer_source_identity.c"):
                        add_at(main / name, "#define HI3372_NATIVE_MEDIA 1",
                               "#define HI3372_NATIVE_MEDIA 1\n#define HI3372_MEMBER_CLOCK 1")
                if tx_dispatch:
                    add_at(main / "peer_iso_group.c", "#define HI3372_NATIVE_MEDIA 1",
                           "#define HI3372_NATIVE_MEDIA 1\n#define HI3372_TRACE_TX_DISPATCH 1" +
                           ("\n#define HI3372_RETIRE_HOST_DROP 1" if retire_host_drop else ""))
                    flags.extend(("-Wl,--wrap=gle_iso_send_data_handle",
                                  "-Wl,--wrap=gle_hci_internal_imb_data_send"))
            else:
                flags.extend(("-Wl,-u,hi3372_pcm_media_sink_start", "-Wl,-u,hi3372_pcm_media_start_respond",
                              "-Wl,-u,hi3372_pcm_media_submit"))
        if flags:
            add_at(stage / "build/cmake/build_linker.cmake", "    ${LINKFLAGS}\n",
                   "    ${LINKFLAGS}\n" + "\n".join("    " + flag for flag in flags) + "\n")
        build_in(stage, jobs, output, original, ssap_db, host_sdu, connect_309, discover, capabilities, configure,
                 publish_source, configure_sink, native_parent, native_group, native_controller_group,
                 native_fixed_group, native_open_control, trace_member_hci, native_label_control, native_standard_create,
                 native_incoming_control, local_feature_control, standard_fixed_group, target_309_address,
                 stock_acb_offset, stock_acb_offset_phase_control, stock_peer_schedule_control, stock_peer_gfsk_2m,
                 observe_incoming_label, incoming_member_readiness, incoming_label_response, local_label_update,
                 peer_control, native_media, rx_lead, tx_dispatch, retire_host_drop, check_group_install, member_clock,
                 member_remote_features, member_history, member_queue, member_auth, ccm_selector, parent_protection,
                 member_events, media_restart, restart_queue, restart_slots,
                 ft2_pilot=(0 if stock_peer_ft2_2m_p0 else 2) if ft2 else None, first_phase=first_phase,
                 restart_edge=restart_edge)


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


def build_in(stage, jobs, output, original, ssap_db, host_sdu, connect_309, discover, capabilities, configure,
             publish_source, configure_sink, native_parent, native_group, native_controller_group, native_fixed_group,
             native_open_control, trace_member_hci, native_label_control, native_standard_create, native_incoming_control,
             local_feature_control=False, standard_fixed_group=False, target_309_address=None, stock_acb_offset=False,
             stock_acb_offset_phase_control=False, stock_peer_schedule_control=False, stock_peer_gfsk_2m=False,
             observe_incoming_label=False, incoming_member_readiness=False, incoming_label_response=False,
             local_label_update=False, peer_control=False, native_media=False, rx_lead=False, tx_dispatch=False,
             retire_host_drop=False, check_group_install=False, member_clock=False, member_remote_features=False,
             member_history=False, member_queue=False, member_auth=False, ccm_selector=False, parent_protection=None,
             member_events=False, media_restart=False, restart_queue=False, restart_slots=False, *, ft2_pilot=None,
             first_phase=False, restart_edge=False):
    if restart_edge and not first_phase:
        raise ValueError("restart edge requires first phase")
    if first_phase and ft2_pilot != 0:
        raise ValueError("first phase requires FT2/P0")
    if ft2_pilot is not None and (type(ft2_pilot) is not int or ft2_pilot not in (0, 2) or
                                  stock_peer_gfsk_2m or not restart_slots or not stock_peer_schedule_control):
        raise ValueError("invalid FT2 pilot or conflicting retained-slot profile")
    cmd = [sys.executable, "build.py", "demo_bmic_rx", f"-j{jobs}", "-nhso", "-nparse"]
    with (output / "build.log").open("w") as log:
        subprocess.run(cmd, cwd=stage, env={**os.environ, "CCACHE_DIR": str(stage / "ccache")},
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    built = stage / "output/socmn2/acore/demo_bmic_rx"
    if tx_dispatch:
        # The local ownership boundary depends on the linked OEM consumer,
        # not on a symbol name or a pending-credit sample alone.
        llvm = stage / "tools/bin/compiler/bisheng_25_09_1/BiSheng-llvm-15.0.4-riscv-x86-linux-25.09.1/bin"
        try:
            with (output / "dispatch-link.json").open("w") as link:
                subprocess.run([sys.executable, str(HERE / "sdu/check_link.py"), str(built / "application.elf"),
                                str(llvm), "--native-media", "--first-tx", "--fault-group",
                                "--tx-handoff", "--tx-dispatch"] + (["--retire-host-drop"] if retire_host_drop else [])
                               + (["--media-restart"] if media_restart else [])
                               + (["--restart-queue"] if restart_queue else [])
                               + (["--restart-slots"] if restart_slots else [])
                               + (["--stock-peer-ft2-2m"] if ft2_pilot is not None else [])
                               + (["--first-phase"] if first_phase else [])
                               + (["--restart-edge"] if restart_edge else []),
                               stdout=link,check=True)
        except subprocess.CalledProcessError:
            # The temporary SDK disappears on exit. Preserve the rejected
            # linked input without publishing a flashable release.
            rejected = output / "link-rejected"
            rejected.mkdir()
            for name in ("application.elf","application.map"):
                shutil.copyfile(built / name,rejected / name)
            raise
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
    if restart_slots:
        slot_profile = _restart_slot_profile(signed)
    if publish_source:
        mapping = (built / "application.map").read_text()
        symbols = ["hi3372_source_identity_start", "hi3372_source_identity_record", "hi3372_source_identity_wait"]
        if peer_control:
            symbols.extend(("hi3372_control_record", "hi3372_control_authorized_locked",
                            "hi3372_ap_read_record", "hi3372_local_audio_record", "ssaps_send_response",
                            "hi3372_local_ap_read_locked", "hi3372_local_accept", "hi3372_local_prepare",
                            "hi3372_peer_iso_paths_current", "hi3372_local_associate", "hi3372_local_release",
                            "ssaps_add_method_event_sync", "ssaps_register_service_callbacks",
                            "ssaps_send_method_response"))
        if native_media:
            symbols.extend(("hi3372_media_record", "hi3372_media_methods", "hi3372_pcm_media_sink_start",
                            "hi3372_pcm_sdu_commit_start_locked",
                            "hi3372_pcm_media_submit", "hi3372_control_media_finish", "sle_iso_send_data",
                            "__wrap_hci_tl_gle_recv_icb_data_proc", "hi3372_first_icb",
                            "hi3372_media_boundary", "hi3372_pcm_sdu_sample_locked", "hi3372_first_tx_icb",
                            "hi3372_tx_handoff"))
            if rx_lead:
                symbols.extend(("hi3372_rx_lead", "hi3372_media_loss_tail"))
            if check_group_install:
                symbols.append("hi3372_install_check")
            if member_clock:
                symbols.extend(("hi3372_member_rate","hi3372_member_samples","share_record_message_get_ctrl"))
                if member_remote_features:
                    symbols.append("hi3372_member_remote_features")
                if member_history:
                    symbols.append("hi3372_member_history")
                if member_events:
                    symbols.extend(("hi3372_pcm_event_record", "hi3372_early_owner"))
            if tx_dispatch:
                symbols.extend(("hi3372_tx_dispatch", "hi3372_tx_first_order", "__wrap_gle_iso_send_data_handle",
                                "__wrap_gle_hci_internal_imb_data_send"))
            if media_restart:
                symbols.extend(("hi3372_first_media_record", "hi3372_first_media_methods",
                                "hi3372_first_media_boundary", "hi3372_first_rx_lead",
                                "hi3372_control_media_restart_locked", "hi3372_pcm_sdu_restart",
                                "hi3372_peer_media_restart_locked", "hi3372_local_rearm"))
                if restart_queue:
                    symbols.append("hi3372_restart_queue")
                    if restart_slots:
                        symbols.append("hi3372_restart_slots")
                        if ft2_pilot is not None:
                            symbols.extend(("hi3372_ft2_events", "hi3372_ft2_sed"))
                            if first_phase:
                                symbols.append("hi3372_first_phase")
                                if restart_edge:
                                    symbols.append("hi3372_restart_probe")
        if configure_sink:
            symbols.extend(("hi3372_configure_sink", "hi3372_pcm_sink_config_record"))
        if native_parent:
            symbols.append("hi3372_pcm_native_parent_record")
        if native_group and not native_incoming_control:
            symbols.extend(("hi3372_pcm_iso_group_record", "hi3372_peer_iso_group_reserve", "hi3372_peer_iso_group_retire",
                            "__wrap_gle_dm_iso_create_group_info", "__wrap_gle_dm_iso_rmv_group_info"))
        if native_controller_group and not native_incoming_control:
            symbols.extend(("hi3372_pcm_iso_controller_record", "hi3372_peer_iso_group_program",
                            "__wrap_gle_dm_iso_update_group_info", "__wrap_gle_hci_cmd_send_proc",
                            "__wrap_gle_hci_command_remove", "__wrap_hci_data_send",
                            "__wrap_hci_tl_gle_recv_event_proc"))
            if host_sdu:
                symbols.extend(("hi3372_pcm_iso_paths_record", "hi3372_peer_iso_paths_open",
                                "hi3372_peer_iso_paths_close", "__wrap_hci_tl_gle_recv_icb_data_proc",
                                "sle_iso_set_data_path", "sle_iso_remove_data_path", "sle_iso_get_link_hdl"))
            if native_fixed_group:
                symbols.append("pack_hci_gle_par" if standard_fixed_group else "sle_iso_set_group_param_v1")
            if native_open_control:
                symbols.extend(("hi3372_peer_run_open", "hi3372_pcm_iso_open_record", "hi3372_pcm_iso_member_record",
                                "pack_hci_gle_par" if native_standard_create else "sle_iso_create_member_connection"))
            if trace_member_hci:
                symbols.append("hi3372_pcm_member_hci_record")
            if native_label_control:
                symbols.append("sle_iso_start_member_label_delivery")
        if native_incoming_control:
            symbols.extend(("hi3372_peer_run_open", "hi3372_pcm_iso_open_record", "hi3372_pcm_iso_member_record",
                            "hi3372_peer_iso_incoming_arm", "hi3372_pcm_iso_incoming_record",
                            "sle_iso_connect_response", "__wrap_hci_tl_gle_recv_event_proc"))
        if observe_incoming_label:
            symbols.extend(("hi3372_peer_iso_arm_label_observation", "hi3372_pcm_iso_incoming_label_record"))
        if local_label_update:
            symbols.extend(("sle_iso_update_member_label", "gle_iso_update_label_handle", "gle_aa_iso_update_label"))
        if incoming_label_response:
            symbols.extend(("gle_aa_iso_update_label", "gle_send_fsm_msg_proc", "hi3372_pcm_member_hci_record",
                            "hi3372_pcm_iso_label_response_record", "__wrap_gle_hci_cmd_send_proc",
                            "__wrap_hci_data_send", "__wrap_gle_hci_command_remove"))
        if stock_acb_offset:
            symbols.extend(("hi3372_peer_apply_stock_acb_offset", "hi3372_pcm_acb_offset_record", "sle_set_acb_offset"))
        if stock_acb_offset_phase_control:
            symbols.append("hi3372_peer_stock_acb_offset_phase_retired")
        if stock_peer_schedule_control:
            symbols.extend(("hi3372_pcm_peer_schedule_record", "sle_set_peer_device_addr_with_type",
                            "sle_clear_peer_device_addr_with_type"))
        for symbol in symbols:
            if not any(line.split()[-1:] == [symbol] for line in mapping.splitlines()):
                raise ValueError(f"source-identity entry missing from the linked ACPU: {symbol}")
    names = ["application.bin", "application_signed.bin", "application.elf", "application.map"]
    for name in names:
        shutil.copyfile(built / name, output / name)
    libs = stage / "interim_binary/socmn2/libs/bluetooth/bth/demo_bmic_rx"
    files = [libs / f for f in ("libsle_service.a", "libbth_saf.a", "libbth_gle.a")]
    files += [stage / "interim_binary/socmn2/bt/standard-socmn2-bt-bmic/bt_signed.bin",
              stage / "interim_binary/socmn2/audio/socmn2_bmic_rx/dsp_signed.bin"]
    sources = [HERE / n for n in ("peer.c", "capability.c", "capability.h", "build.py")]
    if connect_309:
        sources += [HERE / n for n in ("peer_connect.c", "peer_connect.h")]
    if discover:
        sources += [HERE / n for n in ("peer_services.c", "peer_services.h")]
    if parent_protection is not None:
        sources += [HERE / n for n in ('peer_protection_request.c', 'peer_protection_request.h')]
        linked = (built / 'application.map').read_text()
        for name in ('hi3372_pcm_protection_record', 'hi3372_pcm_parent_protection_record',
                     '__wrap_gle_aa_enable_encryption', 'hi3372_pcm_native_parent_record'):
            if name not in linked:
                raise ValueError('missing parent protection diagnostic symbol ' + name)
    if capabilities:
        sources += [HERE / n for n in ("peer_capabilities.c", "peer_capabilities.h")]
    if configure:
        sources += [HERE / n for n in ("peer_configure.c", "peer_configure.h")]
    if native_group:
        sources += [HERE / n for n in ("peer_iso_group.c", "peer_iso_group.h")]
    if local_feature_control:
        sources += [HERE / n for n in ("peer_local_features.c", "peer_local_features.h")]
    if publish_source:
        sources += [HERE / n for n in ("peer_source_identity.c","peer_source_identity.h")]
    if peer_control:
        sources += [HERE / n for n in ("peer_local_audio.c", "peer_local_audio.h")]
    if ssap_db:
        sources += [HERE / "ssap" / n for n in ("overlay.py", "service_db.c", "service_db.h")]
    if host_sdu:
        sources += [HERE / "sdu" / n for n in ("pcm_sdu.c", "pcm_sdu.h", "pcm_path.c", "pcm_path.h", "pcm_path_native.h")]
    if (ssap_db or native_media) and host_sdu:
        sources += [HERE / "sdu" / n for n in ("pcm_media.c", "pcm_media.h", "pcm_media_native.h")]
    if check_group_install:
        sources.append(HERE / "peer_install_check.h")
    if first_phase:
        sources.append(HERE / "peer_first_phase.h")
    if member_events:
        sources.append(HERE / "peer_member_events.h")
    if member_clock:
        sources.append(HERE / "peer_media_rate.h")
    if restart_slots:
        sources.extend((HERE / "sdu/check_link.py", HERE / "flash_span.py", HERE / "fota.py"))
    copied = stage / "application/melody/demo_bmic_rx/main"
    manifest = {"target": "demo_bmic_rx", "command": cmd, "sdk": {
        str(f.relative_to(stage)): sha(f) for f in files}, "output": {
            name: sha(output / name) for name in names},
        "ssap_db": ssap_db, "host_sdu": host_sdu, "original_archives": original,
        "core_inputs": {p.name: sha(p) for p in copied.glob("audio_*") if p.is_file()},
        "public_header": sha(copied / "ws63_audio.h"),
        "native_discovery_header": sha(copied / "sle_device_discovery.h"),
        "overlay": {str(p.relative_to(HERE)): sha(p) for p in sources}}
    manifest["connect_309"] = connect_309
    if connect_309:
        manifest["target_309_address_sdk_order"] = target_309_address or "026300000002"
    manifest["discover_services_309"] = discover and parent_protection is None
    if parent_protection is not None:
        manifest['parent_protection'] = dict(version=1, mode=parent_protection, mic=True,
                                             parent_interval_ticks=80, ssap=False, media=False)
    if local_feature_control:
        manifest["local_features_dli"] = "0x0403"
    if capabilities:
        manifest["read_capabilities_309"] = True
    if configure:
        manifest["configure_source_309"] = True
    if publish_source:
        manifest["publish_source_identity"] = True
    if configure_sink:
        manifest["configure_sink_309"] = True
    if native_parent:
        manifest["native_parent_10ms"] = True
    if native_group:
        manifest["native_iso_group_309"] = True
    if native_controller_group and not native_incoming_control:
        manifest["native_controller_group_309"] = True
        if host_sdu:
            manifest["native_host_paths"] = {"owner": "member", "path_id": 0, "directions": [0, 1],
                                             "format_candidate": 0, "completion_slots": [8, 9]}
        if peer_control:
            manifest["peer_control"] = {"server_owner": "source_identity", "service": 0x0605,
                                        "method": 0x1017, "event": 0x1018, "ap": [0x1015, 0x1016],
                                        "media_enabled": native_media}
            if rx_lead:
                manifest["rx_lead"] = {"version": 1, "lead_us": 400000, "source_frames": 300,
                                       "diagnostic_only": True, "direction": "FangGe RX before local TX"}
            if tx_dispatch:
                manifest["tx_dispatch"] = {"version": 2 if media_restart else 1,
                                           "bytes": 336 if media_restart else 216, "diagnostic_only": True,
                                           "link_sha256": sha(output / "dispatch-link.json")}
                if media_restart:
                    manifest["media_restart"] = {"version": 1, "windows": 2, "retained_member": True,
                                                 "frames_per_window": 300, "tx_psn_base": [0, 300],
                                                 "ramp_offset": [0, 4], "handoff_bytes": 400,
                                                 "diagnostic_only": True}
                    if restart_queue:
                        manifest["restart_queue"] = {"version": 1, "bytes": 648, "windows": 2,
                                                     "accepted": [1, 9], "min_slack_us": 2000,
                                                     "diagnostic_only": True}
                    if restart_slots:
                        # No constant or historical second-window transport PSN.
                        manifest["media_restart"].update(version=2, tx_psn_base=[0, None])
                        manifest["restart_slots"] = slot_profile
                manifest["tx_first_order"] = {"version": 1, "bytes": 76, "diagnostic_only": True,
                                              "a4_entries": 2, "member_returns": 1}
                if retire_host_drop:
                    manifest["terminal_host_cancel"] = {"version": 1, "maximum": 1,
                                                        "fault_removal_only": True}
                if check_group_install:
                    manifest["group_install_check"] = {"version": 1, "bytes": 256, "points": 4,
                                                       "diagnostic_only": True}
                if member_clock:
                    manifest["member_clock"] = {"version": 1, "selection": "sdk-shared-at-arm",
                                                "rate_bytes": 72, "sample_bytes": 320, "points": 4,
                                                "diagnostic_only": True}
                    if member_remote_features:
                        manifest["member_remote_features"] = {"version": 1, "bytes": 64, "diagnostic_only": True}
                    if member_history:
                        manifest["member_history"] = {"version": 1, "bytes": 7792 if member_queue else 7400, "points": 44,
                                                      "gap_us": 80000, "diagnostic_only": True}
                        if member_queue:
                            manifest["member_queue"] = {"version": 1, "offset": 7400, "bytes": 392,
                                                        "points": 8, "reads": 2, "diagnostic_only": True}
        if member_auth:
            manifest["member_history"]["bytes"] = 7800
            manifest["member_auth"] = {"version": 1, "offset": 7792, "bytes": 8, "diagnostic_only": True}
            if ccm_selector:
                manifest["ccm_selector"] = {"version": 1, "bytes": 736, "points": 8, "reads": 2,
                                            "diagnostic_only": True}
            if member_events:
                manifest["member_events"] = {"version": 1, "bytes": 96, "early_bytes": 1440,
                                             "points": 8, "reads": 2, "diagnostic_only": True}
        manifest["native_controller_group_opcode"] = "0x2802" if standard_fixed_group else (
            "0x2811" if native_fixed_group else "0x2801")
    if native_open_control:
        manifest["native_open_control_309"] = True
    if trace_member_hci:
        manifest["native_member_hci_trace"] = 1
    if native_label_control:
        manifest["native_member_label_before_create"] = True
    if native_standard_create:
        manifest["native_member_create_opcode"] = "0x2803"
    if stock_acb_offset:
        manifest["livemic_acb_offset_raw"] = 40
        manifest["livemic_acb_offset_requires_retired_controller_completion"] = not stock_acb_offset_phase_control
    if stock_acb_offset_phase_control:
        manifest["livemic_acb_offset_phase_control_after_native_timeout"] = True
    if stock_peer_schedule_control:
        manifest["livemic_peer_schedule_control"] = {"set": "0xfc20", "clear": "0xfc22", "type": 1, "group": 8}
    if stock_peer_gfsk_2m:
        manifest["stock_peer_phy_control"] = {"frame": 0, "bandwidth": 1, "pilot": 3, "scope": "pre_installation"}
    if ft2_pilot is not None:
        manifest["stock_peer_phy_control"] = {"frame": 1, "bandwidth": 1, "mcs": 6, "pilot": ft2_pilot,
                                               "scope": "pre_installation"}
        manifest["ft2_events"] = {"version": 1, "bytes": 96, "diagnostic_only": True,
                                  "symbol": "hi3372_ft2_events", "dli": [0x61, 0x62]}
        manifest["ft2_sed"] = {"version": 2 if first_phase else 1, "bytes": 96, "points": 4, "symbol": "hi3372_ft2_sed",
                               "first_window_only": True, "diagnostic_only": True}
        if first_phase:
            manifest["first_phase"] = {"version": 1, "bytes": 536, "symbol": "hi3372_first_phase",
                                       "first_window_only": True, "points": [1,9,250,270,290], "lead_us": 400000}
        if restart_edge:
            manifest["restart_probe"] = dict(version=2, bytes=248, symbol="hi3372_restart_probe",
                                              attempts=2, limit_us=2000, second_window_only=True)
    if native_incoming_control:
        manifest["native_incoming_open_control_309"] = True
        manifest["parent_pairing_initiator"] = "native-G-309"
    if observe_incoming_label:
        manifest["native_incoming_label_observation"] = {"event": "0x0061", "arm": "before_duplex_configure"}
    if local_label_update:
        manifest["local_label_update"] = {"api": "sle_iso_update_member_label", "type": 0,
                                           "slot": 0, "attempts": 1, "trigger": "linked_local_member"}
    if incoming_member_readiness:
        manifest["native_incoming_member_readiness"] = {"acceptance": "stock_0x2805", "ssap_open": False,
                                                         "label_update": incoming_label_response}
    if connect_309:
        manifest["native_connection_header"] = sha(copied / "sle_connection_manager.h")
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sdk", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("-j", type=int, default=8)
    p.add_argument("--ssap-db", action="store_true", help="link the pinned standard SSF database adapter")
    p.add_argument("--host-sdu", action="store_true", help="link the pinned Host DLI SDU adapter")
    p.add_argument("--connect-309", action="store_true", help="connect once to the observed standard WS63 309 endpoint")
    p.add_argument("--target-309-address", metavar="12HEX",
                   help="address of the isolated test peer, six bytes in SLE SDK array order")
    p.add_argument("--discover-services-309", action="store_true", help="enable native pairing and remote primary-service discovery after connection")
    p.add_argument('--parent-protection', type=int, choices=(0,1),
                   help='isolated pre-service 309 pairing only, combined (0) or integrity only (1)')
    p.add_argument("--read-capabilities-309", action="store_true", help="read authenticated AP and PCM capabilities on the discovered peer")
    p.add_argument("--configure-source-309", action="store_true", help="discover and configure the authenticated peer's selected PCM source")
    p.add_argument("--publish-source-identity", action="store_true", help="also publish encrypted and authenticated source identity on the same native SSAP stack")
    p.add_argument("--configure-sink-309", action="store_true", help="configure the discovered sink after the peer reads our live source instance")
    p.add_argument("--native-parent-10ms", action="store_true", help="request 80/80 parent ticks before connection and record the actual local role")
    p.add_argument("--native-iso-group", action="store_true", help="use one real local unicast set for both CONFIGUREs and verify Host retirement")
    p.add_argument("--native-controller-group", action="store_true", help="program and retire one Controller ISO group after accepted duplex CONFIGURE")
    p.add_argument("--native-fixed-controller-group", action="store_true",
                   help="test the stock fixed 0x2811 group path for 320 B/10 ms after duplex CONFIGURE")
    p.add_argument("--standard-fixed-controller-group", action="store_true",
                   help="observe one standard fixed 0x2802 group for 320 B/10 ms, without OPEN")
    p.add_argument("--native-open-control", action="store_true",
                   help="use the stock fixed group and verify real SSAP OPEN, ISO member and RELEASE without media")
    p.add_argument("--trace-member-hci", action="store_true",
                   help="record the native member and preceding security command boundaries without copying security payloads")
    p.add_argument("--native-label-control", action="store_true",
                   help="require the stock asynchronous group member label report before starting member creation")
    p.add_argument("--native-standard-create-control", action="store_true",
                   help="exercise one standard 0x2803 after the same fixed group and asynchronous label report")
    p.add_argument("--native-incoming-open-control", action="store_true",
                   help="act as radio T and confirm a real matching incoming IOB request after duplex configuration")
    p.add_argument("--observe-incoming-label", action="store_true",
                   help="observe the stock 0x0061 receive and callback before configuring the isolated 309 peer")
    p.add_argument("--incoming-member-readiness", action="store_true",
                   help="check stock T member acceptance after duplex CONFIGURE in the isolated B2 trial")
    p.add_argument("--incoming-label-response", action="store_true",
                   help="submit one stock responder 0x2810 after matched incoming IOB readiness")
    p.add_argument("--local-feature-control", action="store_true",
                   help="read the Controller's local standard features after SLE enable, without scanning")
    p.add_argument("--stock-acb-offset", action="store_true",
                   help="apply the stock LiveMic RX raw offset 40 before the isolated 309 scan")
    p.add_argument("--stock-acb-offset-phase-control", action="store_true",
                   help="allow the isolated B2 phase control after verified native timeout retirement")
    p.add_argument("--stock-peer-schedule-control", action="store_true",
                   help="use the verified stock LiveMic address registration and retirement around protected OPEN")
    p.add_argument("--stock-peer-gfsk-2m", action="store_true",
                   help="request symmetric 2 MHz GFSK in the registered stock peer group control")
    p.add_argument("--stock-peer-ft2-2m-p0", action="store_true",
                   help="RS01 only, request symmetric frame type 2 at 2 MHz, MCS6 and 4:1 pilots")
    p.add_argument("--restart-edge", action="store_true", help="allow one verified START-only re-read at restart")
    p.add_argument("--first-phase", action="store_true",
                   help="FT2/P0 only, align first source origin to a measured member START")
    p.add_argument("--local-label-update", action="store_true",
                   help="issue one public IOB label update after the local group member is linked")
    p.add_argument("--peer-control", action="store_true",
                   help="publish management method/event on the same guarded 0614 server, no media START")
    p.add_argument("--media-restart", action="store_true",
                   help="two 300-frame windows, one retained protected member, terminal RELEASE once")
    p.add_argument("--restart-queue", action="store_true",
                   help="record only four idle-time queue observations over two retained starts")
    p.add_argument("--restart-slots", action="store_true",
                   help="diagnostic only: separate second START transport PSN from the PCM ramp index")
    p.add_argument("--native-media", action="store_true",
                   help="one authenticated dual START, 300 x 320B at 10ms, STOP and RELEASE")
    p.add_argument("--rx-lead", action="store_true",
                   help="diagnostic only: after dual START serve RX for 400 ms before local generation")
    p.add_argument("--tx-dispatch", action="store_true",
                   help="RX_LEAD only: track Host and HCI FSM execution before the A4 handoff")
    p.add_argument("--retire-host-drop", action="store_true",
                   help="TX_DISPATCH only: account for one proven terminal local cancellation after DOWN")
    p.add_argument("--check-group-install", action="store_true",
                   help="HOST_CANCEL only: four local protected group checks in the AS task")
    p.add_argument("--member-clock", action="store_true",
                   help="GROUP_INSTALL only: freeze published SDK rate at media arm and record member counters")
    p.add_argument("--member-remote-features", action="store_true",
                   help="MEMBER_CLOCK only: record the existing CM reports without an extra request")
    p.add_argument("--member-history", action="store_true",
                   help="Requires the bound CM profile. Read member status slots in existing idle intervals")
    p.add_argument("--member-auth", action="store_true",
                   help="MEMBER_QUEUE G only. Record the public CM indications and first SDU queue bracket")
    p.add_argument("--ccm-selector", action="store_true",
                   help="Protected MEMBER_AUTH G only. Sample masked public selectors in the existing task")
    p.add_argument("--member-events", action="store_true",
                   help="Protected 309 G-side diagnostics. Observe member event parameters and early RX counters")
    p.add_argument("--member-queue", action="store_true",
                   help="MEMBER_HISTORY only. Observe the first eight queue transitions in the same snapshots")
    a = p.parse_args()
    build(a.sdk.resolve(), a.output.resolve(), a.j, a.ssap_db, a.host_sdu, a.connect_309,
          a.discover_services_309, a.read_capabilities_309, a.configure_source_309, a.publish_source_identity,
          a.configure_sink_309, a.native_parent_10ms, a.native_iso_group, a.native_controller_group,
          a.native_fixed_controller_group, a.native_open_control, a.trace_member_hci, a.native_label_control,
          a.native_standard_create_control, a.native_incoming_open_control, a.local_feature_control,
          a.standard_fixed_controller_group, a.target_309_address, a.stock_acb_offset, a.stock_acb_offset_phase_control,
          a.stock_peer_schedule_control, a.stock_peer_gfsk_2m, a.observe_incoming_label, a.incoming_member_readiness,
          a.incoming_label_response, a.local_label_update, a.peer_control, a.native_media, a.rx_lead,
          a.tx_dispatch, a.retire_host_drop, a.check_group_install, a.member_clock, a.member_remote_features,
          a.member_history, a.member_queue, a.member_auth, a.ccm_selector, a.parent_protection, a.member_events,
          a.media_restart, a.restart_queue, a.restart_slots,
          stock_peer_ft2_2m_p0=a.stock_peer_ft2_2m_p0, first_phase=a.first_phase,
          restart_edge=a.restart_edge)
