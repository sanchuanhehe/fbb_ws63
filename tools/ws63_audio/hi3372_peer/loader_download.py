"""Prepare or install the frozen FangGe ACPU through the normal Hi3372 resident signed loader."""
import argparse
import binascii
import json
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from flash_span import SECTOR, START, check_readback, images, sha
from loader_upload import (APPLICATION_WINDOWS, CAP_SPAN, CONFIG_SPAN, CONTROLLER_SPAN, HOST_PATH_SPAN,
                           CCM_SELECTOR_SPAN, GROUP_INSTALL_SPAN, HOST_START_SPAN, HOST_TAIL_SPAN, MEDIA_SPAN,
                           MEMBER_TRACE_SPAN, SOURCE_SPAN, SPAN)

XIP = 0x70000000
LOADER = "17bdfb240dc2e5b8ff5dbaa0c98b60adb1355c2ca467c6dfe03608a1775c8d03"
ITEM = struct.Struct("<32sIIIII")
MAGIC = 0xdeadbeef
FOTA = 0x670000
ERASED = b"\xff" * 4096
SAMPLE = (b"FangGe Hi3372 FOTA spare sector data readback\n" * 90).ljust(4096, b".")[:4096]


def required(condition, message):
    if not condition:
        raise ValueError(message)


def package_image(package, image, window=SPAN):
    required(window in APPLICATION_WINDOWS, "unknown application window")
    magic, crc, count, size = struct.unpack_from("<IHHI", package)
    end = 12 + 2 * ITEM.size
    required((magic, count, size) == (0xefbeaddf, 2, len(package)) and
             binascii.crc_hqx(package[6:end], 0) == crc, "bad SDK package header")
    last = end
    for index, (kind, address, erase, filename) in enumerate((
            (0, 0, 0x10000, b"loaderboot_signed.bin"), (1, XIP + START, window, b"application_signed.bin"))):
        name, offset, length, addr, span, typ = ITEM.unpack_from(package, 12 + index * ITEM.size)
        required((name.rstrip(b"\0"), addr, span, typ) == (filename, address, erase, kind) and
                 offset >= last and length > 0 and offset + length <= size, "wrong FWPKG item")
        last = offset + length
        data = package[offset:last]
        if kind == 0:
            required(sha(data) == LOADER, "wrong RAM loader in FWPKG")
        else:
            required(length == window and data == image, "application span or preserved tail differs")
    return image


HOST_TAIL_RELEASE = "stock-native-media-tail-309"
HOST_TAIL_PARENT = "stock-native-media-clock-309"
HOST_FAULT_RELEASE = "stock-native-media-fault-309"
HOST_START_RELEASE = "stock-native-media-start-309"
HOST_HANDOFF_RELEASE = "stock-native-media-handoff-309"
HOST_LEAD_RELEASE = "stock-native-media-rx-lead-309"
HOST_CANCEL_RELEASE = "stock-native-media-host-cancel-309"
HOST_DISPATCH_RELEASE = "stock-native-media-tx-dispatch-309"
GROUP_INSTALL_RELEASE = "stock-native-media-group-install-309"
MEMBER_CLOCK_RELEASE = "stock-native-media-member-clock-309"
MEMBER_HISTORY_RELEASE = "stock-native-media-member-history-309"
MEMBER_QUEUE_RELEASE = "stock-native-media-member-queue-309"
MEMBER_AUTH_RELEASE = "stock-native-media-member-auth-309"
CCM_SELECTOR_RELEASE = "stock-native-media-ccm-selector-309"
# The isolated parent pair reuses the exact CDC1 span. Neither candidate
# belongs to the media chain or introduces an erase-window expansion.
PROTECTION_ONE = "stock-parent-protection-1-309"
PROTECTION_ZERO = "stock-parent-protection-0-309"
PROTECTION_PREDECESSORS = {PROTECTION_ONE: CCM_SELECTOR_RELEASE, PROTECTION_ZERO: PROTECTION_ONE}
PROTECTION_SUCCESSORS = {prior: name for name, prior in PROTECTION_PREDECESSORS.items()}
PROTECTION_WINDOWS = {
    CCM_SELECTOR_RELEASE: "376e14e3008e50409f497296c87a342bf64b8ff8ba5b7c6f402c4b05303c1b39",
    PROTECTION_ONE: "983ca6fef96a8729cceed6af7ffa5105ca473043c6f2815c94d12f6c26a2e0a3",
    PROTECTION_ZERO: "c650dbd465d7bb4dd248262785285fe6b402fc2a2ea43b0b266e6a06082cb697",
}
PROTECTION_PACKAGES = {
    CCM_SELECTOR_RELEASE: "6a6846604694630c97025416d5be4b335cbf6ae876429496b2b12d6da9126a2c",
    PROTECTION_ONE: "44eeafeb83849aea43e14fa6cf02ae9462443ae0d5fc2102e00a9e751b94eb8e",
    PROTECTION_ZERO: "b0a36dc4973c767ef5eb9b7cd7ef50bd93a8c562b7efe175982789e641fa7723",
}
# Only the verified G0 whole-window predecessor leads to this media candidate.
# Keep the two parent-only profiles and their no-SSAP metadata distinct.
MEDIA_STAGES_RELEASE = "stock-native-media-stages-309"
MEDIA_STAGES_ITEMS = {
    "install": dict(fwpkg="880965d994a5b27cbfcf05cd51c330dda995b3583d6292a5d1ecc848d56ac29d",
                    transferred="e8a1f8d328e67d1dc038305fa0c87f6cd23251585a06ee684c47aa4f6dd20a72"),
    "restore": dict(fwpkg=PROTECTION_PACKAGES[PROTECTION_ZERO], transferred=PROTECTION_WINDOWS[PROTECTION_ZERO]),
}
MEMBER_EVENTS_RELEASE = "stock-native-media-member-events-309"
MEMBER_EVENTS_ITEMS = {
    "install": dict(fwpkg="ace54bea1718cb33d4fbd8300bbedfdb405a95f0f8af6920e123b334dac62b36",
                    transferred="662cdc3b176142955022926f767a785470926c15ff1d1032ab64973fa514cd36"),
    "restore": dict(MEDIA_STAGES_ITEMS["install"]),
}
SAME_MEMBER_RELEASE = "stock-native-media-same-member-309"
SAME_MEMBER_ITEMS = {
    "install": dict(fwpkg="0e30425f72a37a05c27227857ecbaad1df4dd35c0fa3fd98eb7983d2596e5566",
                    transferred="c3cf4be3762582acaf6a1ab3a84827bd80d14b8230a093689c02040683c1760c"),
    "restore": dict(MEMBER_EVENTS_ITEMS["install"]),
}
MEDIA_STAGES_ARCHIVE = Path(__file__).resolve().parents[3] / "artifacts/ws63-audio/hi3372-media-stages-20261217"
MEMBER_EVENTS_ARCHIVE = MEDIA_STAGES_ARCHIVE.with_name("hi3372-member-events-20261228")
MEDIA_EXPANSIONS = {HOST_TAIL_SPAN: HOST_TAIL_RELEASE, HOST_START_SPAN: HOST_START_RELEASE,
                    GROUP_INSTALL_SPAN: GROUP_INSTALL_RELEASE, CCM_SELECTOR_SPAN: CCM_SELECTOR_RELEASE}
PARENT_WINDOWS = {CAP_SPAN: SPAN, CONFIG_SPAN: CAP_SPAN, SOURCE_SPAN: CONFIG_SPAN, CONTROLLER_SPAN: SOURCE_SPAN,
                  MEMBER_TRACE_SPAN: CONTROLLER_SPAN, HOST_PATH_SPAN: MEMBER_TRACE_SPAN, MEDIA_SPAN: HOST_PATH_SPAN,
                  HOST_TAIL_SPAN: MEDIA_SPAN, HOST_START_SPAN: HOST_TAIL_SPAN, GROUP_INSTALL_SPAN: HOST_START_SPAN,
                  CCM_SELECTOR_SPAN: GROUP_INSTALL_SPAN}
# Only these installations export the additional sectors independently in
# the same P2 session before reading and comparing the entire preimage.
LIVE_EXTENSION_WINDOWS = (HOST_PATH_SPAN, MEDIA_SPAN, *MEDIA_EXPANSIONS)
RESTORE_RELEASES = {SPAN: "native-connect-309-r1", CAP_SPAN: "native-discover-309-r1",
                    CONFIG_SPAN: "native-caps-309-r1", SOURCE_SPAN: "native-configure-source-309-r2",
                    CONTROLLER_SPAN: "native-iso-group-309-r2", MEMBER_TRACE_SPAN: "native-open-309-r1",
                    HOST_PATH_SPAN: "stock-peer-gfsk-2m-from-local-update", MEDIA_SPAN: "stock-host-path-guard-309",
                    HOST_TAIL_SPAN: HOST_TAIL_PARENT, HOST_START_SPAN: HOST_FAULT_RELEASE,
                    GROUP_INSTALL_SPAN: HOST_CANCEL_RELEASE, CCM_SELECTOR_SPAN: MEMBER_AUTH_RELEASE}
RELEASES = Path(__file__).with_name("fangge-acpu-releases.json")
PINNED_MEDIA_SUCCESSORS = {"stock-native-media-icb-309": "stock-native-media-down-309",
                           "stock-native-media-down-309": "stock-native-media-flow-309",
                           "stock-native-media-flow-309": "stock-native-media-clock-309",
                           HOST_TAIL_RELEASE: HOST_FAULT_RELEASE,
                           HOST_START_RELEASE: HOST_HANDOFF_RELEASE,
                           HOST_HANDOFF_RELEASE: HOST_LEAD_RELEASE,
                           HOST_LEAD_RELEASE: HOST_DISPATCH_RELEASE,
                           HOST_DISPATCH_RELEASE: HOST_CANCEL_RELEASE,
                           GROUP_INSTALL_RELEASE: MEMBER_CLOCK_RELEASE,
                           MEMBER_CLOCK_RELEASE: MEMBER_HISTORY_RELEASE,
                           MEMBER_HISTORY_RELEASE: MEMBER_QUEUE_RELEASE,
                           MEMBER_QUEUE_RELEASE: MEMBER_AUTH_RELEASE,
                           PROTECTION_ZERO: MEDIA_STAGES_RELEASE,
                           MEDIA_STAGES_RELEASE: MEMBER_EVENTS_RELEASE,
                           MEMBER_EVENTS_RELEASE: SAME_MEMBER_RELEASE}
MEDIA_SAME_WINDOW = {"stock-native-media-icb-309": "stock-native-media-309",
                     **{child: parent for parent, child in PINNED_MEDIA_SUCCESSORS.items()}}
# After each expansion, require its entire readback for the next same-window
# transfer. No byte of the installed predecessor is a stock extension.
MEDIA_RESTORE_SPANS = {parent: MEDIA_SPAN for parent in MEDIA_SAME_WINDOW.values()}
MEDIA_RESTORE_SPANS.update({HOST_TAIL_RELEASE: HOST_TAIL_SPAN, HOST_START_RELEASE: HOST_START_SPAN,
                            HOST_HANDOFF_RELEASE: HOST_START_SPAN, HOST_LEAD_RELEASE: HOST_START_SPAN,
                            HOST_DISPATCH_RELEASE: HOST_START_SPAN, GROUP_INSTALL_RELEASE: GROUP_INSTALL_SPAN,
                            MEMBER_CLOCK_RELEASE: GROUP_INSTALL_SPAN, MEMBER_HISTORY_RELEASE: GROUP_INSTALL_SPAN,
                            MEMBER_QUEUE_RELEASE: GROUP_INSTALL_SPAN, PROTECTION_ZERO: CCM_SELECTOR_SPAN,
                            MEDIA_STAGES_RELEASE: CCM_SELECTOR_SPAN, MEMBER_EVENTS_RELEASE: CCM_SELECTOR_SPAN})


def controller_followup(profiles, candidate, predecessor=None):
    digest = sha(candidate)
    for release, label in ((MEMBER_CLOCK_RELEASE, "member clock"), (MEMBER_HISTORY_RELEASE, "member history"),
                           (MEMBER_QUEUE_RELEASE, "member queue"), (MEMBER_AUTH_RELEASE, "member auth"),
                           (CCM_SELECTOR_RELEASE, "CCM selector"), (PROTECTION_ONE, "G1 parent"),
                           (PROTECTION_ZERO, "G0 parent"), (MEDIA_STAGES_RELEASE, "media stages"),
                           (MEMBER_EVENTS_RELEASE, "member events"), (SAME_MEMBER_RELEASE, "same member")):
        if profiles.get(release, {}).get("signed_sha256") == digest:
            required(all(name == release or profile.get("signed_sha256") != digest
                         for name, profile in profiles.items()), f"ambiguous {label} signed release")
    for reverse in ('native-incoming-open-309-r2-from-stock-2m','stock-peer-gfsk-2m-from-local-update'):
        target = profiles.get(reverse)
        if target and predecessor is not None and digest == target['signed_sha256'] and (
                sha(predecessor) == profiles[target['predecessor']]['signed_sha256']):
            return reverse
    for name in ("native-controller-group-309-r2", "native-controller-group-309-r3", "native-controller-group-309-r4",
                 "native-controller-group-309-r5", "native-controller-group-309-r6", "native-open-309-r1",
                 "native-member-hci-309-r1", "native-member-label-309-r1", "native-member-label-309-r2",
                 "native-member-standard-309-r1", "native-incoming-open-309-r1", "native-incoming-open-309-r2",
                 "native-incoming-b0-isolated-309", "native-incoming-label-observe-309",
                 "native-incoming-member-readiness-309",
                 "native-incoming-label-response-309",
                 "local-features-r1", "standard-fixed-309-r1", "standard-fixed-address-isolated-309",
                 "vendor-fixed-address-isolated-309", "vendor-open-capture-309", "stock-acb-offset-309-r2",
                 "stock-acb-offset-phase-309", "stock-acb-offset-phase-309-r2", "stock-peer-schedule-309-r1",
                 "stock-peer-gfsk-2m-309-r1", "stock-local-update-309", "stock-host-path-309",
                 "stock-host-path-guard-309", "stock-native-media-309", *MEDIA_SAME_WINDOW, *MEDIA_EXPANSIONS.values(),
                 *PROTECTION_PREDECESSORS):
        if profiles.get(name, {}).get("signed_sha256") == digest:
            return name
    raise ValueError("unrecognized signed Controller group follow-up")


def release_spans(backup, candidate, predecessor, from_discover=False, from_caps=False, from_configure=False,
                  from_source=False, from_duplex=False, from_native_parent=False, from_native_group=False,
                  from_controller_group=False, predecessor_window=None):
    profiles = json.loads(RELEASES.read_text())
    name = "native-connect-309-r1" if predecessor is None else "native-discover-309-r1"
    if from_discover:
        required(predecessor is not None, "full signed discovery predecessor required")
        name = "native-caps-309-r1"
    if from_caps:
        required(predecessor is not None and not from_discover, "full signed capabilities predecessor required")
        name = "native-configure-source-309-r2"
    if from_configure:
        required(predecessor is not None and not (from_discover or from_caps), "full signed CONFIGURE predecessor required")
        name = "native-publish-source-309-r2"
    if from_source:
        required(predecessor is not None and not (from_discover or from_caps or from_configure),
                 "full signed source identity predecessor required")
        name = "native-configure-sink-309-r2"
    if from_duplex:
        required(predecessor is not None and not (from_discover or from_caps or from_configure or from_source),
                 "full signed duplex predecessor required")
        name = "native-parent-10ms-r1"
    if from_native_parent:
        required(predecessor is not None and not (from_discover or from_caps or from_configure or from_source or from_duplex),
                 "full signed 10 ms parent predecessor required")
        name = "native-iso-group-309-r2"
    if from_native_group:
        required(predecessor is not None and not any((from_discover, from_caps, from_configure, from_source,
                                                      from_duplex, from_native_parent)),
                 "full signed native Host group predecessor required")
        name = "native-controller-group-309-r1"
    if from_controller_group:
        required(predecessor is not None and not any((from_discover, from_caps, from_configure, from_source,
                                                      from_duplex, from_native_parent, from_native_group)),
                 "full signed Controller group predecessor required")
        name = controller_followup(profiles, candidate, predecessor)
    target = profiles[name]
    required(len(candidate) == target["signed_bytes"], "wrong signed release length")
    original, installed = images(backup, candidate, target["signed_sha256"])
    same_window = from_source or from_duplex or from_native_parent or (from_controller_group and not target.get("extra_sector"))
    expected_windows = {"native-caps-309-r1": CAP_SPAN, "native-configure-source-309-r2": CONFIG_SPAN,
                        "native-publish-source-309-r2": SOURCE_SPAN, "native-configure-sink-309-r2": SOURCE_SPAN,
                        "native-parent-10ms-r1": SOURCE_SPAN, "native-iso-group-309-r2": SOURCE_SPAN,
                        "native-controller-group-309-r1": CONTROLLER_SPAN, "native-controller-group-309-r2": CONTROLLER_SPAN,
                        "native-controller-group-309-r3": CONTROLLER_SPAN, "native-controller-group-309-r4": CONTROLLER_SPAN,
                        "native-controller-group-309-r5": CONTROLLER_SPAN, "native-controller-group-309-r6": CONTROLLER_SPAN,
                        "native-open-309-r1": CONTROLLER_SPAN, "native-member-hci-309-r1": MEMBER_TRACE_SPAN,
                        "native-member-label-309-r1": MEMBER_TRACE_SPAN, "native-member-label-309-r2": MEMBER_TRACE_SPAN,
                        "native-member-standard-309-r1": MEMBER_TRACE_SPAN, "native-incoming-open-309-r1": MEMBER_TRACE_SPAN,
                        "native-incoming-open-309-r2": MEMBER_TRACE_SPAN,
                        "native-incoming-b0-isolated-309": MEMBER_TRACE_SPAN,
                        "native-incoming-label-observe-309": MEMBER_TRACE_SPAN,
                        "native-incoming-member-readiness-309": MEMBER_TRACE_SPAN,
                        "native-incoming-label-response-309": MEMBER_TRACE_SPAN,
                        "native-incoming-open-309-r2-from-stock-2m": MEMBER_TRACE_SPAN, "local-features-r1": MEMBER_TRACE_SPAN,
                        "standard-fixed-309-r1": MEMBER_TRACE_SPAN,
                        "standard-fixed-address-isolated-309": MEMBER_TRACE_SPAN,
                        "vendor-fixed-address-isolated-309": MEMBER_TRACE_SPAN,
                        "vendor-open-capture-309": MEMBER_TRACE_SPAN,
                        "stock-acb-offset-309-r2": MEMBER_TRACE_SPAN,
                        "stock-acb-offset-phase-309": MEMBER_TRACE_SPAN,
                        "stock-acb-offset-phase-309-r2": MEMBER_TRACE_SPAN,
                        "stock-peer-schedule-309-r1": MEMBER_TRACE_SPAN,
                        "stock-peer-gfsk-2m-309-r1": MEMBER_TRACE_SPAN,
                        "stock-peer-gfsk-2m-from-local-update": MEMBER_TRACE_SPAN,
                        "stock-local-update-309": MEMBER_TRACE_SPAN, "stock-host-path-309": HOST_PATH_SPAN,
                        "stock-host-path-guard-309": HOST_PATH_SPAN, "stock-native-media-309": MEDIA_SPAN,
                        **{child: CCM_SELECTOR_SPAN for child in PROTECTION_PREDECESSORS},
                        **{child: window for window, child in MEDIA_EXPANSIONS.items()},
                        **{child: MEDIA_RESTORE_SPANS[parent] for child, parent in MEDIA_SAME_WINDOW.items()}}
    window = expected_windows.get(name, SPAN)
    if name in PROTECTION_PREDECESSORS:
        required(same_window and target["predecessor"] == PROTECTION_PREDECESSORS[name] and
                 target.get("preserve_predecessor_window") is True and target.get("predecessor_window_sha256"),
                 "parent diagnostic requires the complete pinned predecessor")
    elif name in MEDIA_SAME_WINDOW:
        required(same_window and target["predecessor"] == MEDIA_SAME_WINDOW[name] and
                 target.get("predecessor_window_sha256") and not target.get("preserve_predecessor_window"),
                 "native media requires its exact same-window predecessor")
    elif window == MEDIA_SPAN or window in MEDIA_EXPANSIONS:
        prior = "Host guard" if window == MEDIA_SPAN else RESTORE_RELEASES[window]
        required(target["predecessor"] == RESTORE_RELEASES[window] and target.get("extra_sector") is True
                 and target.get("predecessor_window_sha256") and not target.get("preserve_predecessor_window"),
                 f"native media requires the pinned full {prior} predecessor and stock extension")
    if target.get("preserve_predecessor_window"):
        required(same_window and predecessor is not None and target.get("predecessor_window_sha256") and
                 len(original) <= window, "shorter release requires its verified full predecessor window")
        original = backup[:window]
    required(len(original) == window, "release differs from its fixed erase window")
    if predecessor is None:
        return original, installed
    parent = profiles[target["predecessor"]]
    required(len(predecessor) == parent["signed_bytes"], "wrong signed predecessor length")
    parent_window = window if same_window else PARENT_WINDOWS.get(window, SPAN)
    if expected := target.get("predecessor_window_sha256"):
        # A shorter previous image preserved bytes from its own predecessor.
        # Use the exact proven full window instead of recreating that tail.
        required(predecessor_window is not None and len(predecessor_window) == parent_window and
                 sha(predecessor) == parent["signed_sha256"] and predecessor_window[:len(predecessor)] == predecessor and
                 sha(predecessor_window) == expected,
                 "full pinned predecessor readback required")
        before = predecessor_window
    else:
        _, before = images(backup, predecessor, parent["signed_sha256"])
        required(len(before) == parent_window, "predecessor differs from the approved erase window")
    before += original[parent_window:]
    after = candidate + before[len(candidate):]
    if name in PROTECTION_PREDECESSORS:
        check_protection_window(target["predecessor"], before, sha(after), sha(candidate), sha(predecessor),
                                window - len(candidate), profiles)
    if name == MEDIA_STAGES_RELEASE:
        required(sha(before[len(candidate):]) == target["preserved_tail_sha256"],
                 "wrong G0 media stages tail")
    if name == MEMBER_EVENTS_RELEASE:
        required(sha(before[len(candidate):]) == target.get("preserved_tail_sha256"),
                 "wrong member events inherited tail")
    if name == SAME_MEMBER_RELEASE:
        required(sha(before[len(candidate):]) == target.get("preserved_tail_sha256"),
                 "wrong same member inherited tail")
    if name in PINNED_MEDIA_SUCCESSORS.values():
        check_media_window(target["predecessor"], sha(before), sha(after), sha(candidate),
                           sha(predecessor), window - len(candidate), profiles)
    if name in MEDIA_EXPANSIONS.values():
        check_expanded_window(before, sha(after), sha(candidate), sha(predecessor), window - len(candidate))
    return before, after


def check_protection_window(restore_target, before, after_sha, candidate_sha, predecessor_sha, tail, profiles=None):
    """Accept only CDC1 -> G1 -> G0. Recover by restoring the preceding full B4 image."""
    if profiles is None:
        profiles = json.loads(RELEASES.read_text())
    required(restore_target in PROTECTION_SUCCESSORS, "unknown parent diagnostic predecessor")
    name = PROTECTION_SUCCESSORS[restore_target]
    target, parent = profiles[name], profiles[restore_target]
    mode = int(name == PROTECTION_ONE)
    required(len(before) == CCM_SELECTOR_SPAN == 296 * SECTOR and START == 0x2d000 and
             target["predecessor"] == restore_target and target.get("preserve_predecessor_window") is True and
             "extra_sector" not in target and type(target.get("parent_protection_mode")) is int and
             target["parent_protection_mode"] == mode and target["signed_bytes"] == 1145376 and
             parent["signed_bytes"] == (1208976 if mode else 1145376) and
             sha(before[:parent["signed_bytes"]]) == predecessor_sha == parent["signed_sha256"] and
             sha(before) == target["predecessor_window_sha256"] == parent["installed_window_sha256"] ==
             PROTECTION_WINDOWS[restore_target] and candidate_sha == target["signed_sha256"] and
             after_sha == target["installed_window_sha256"] == PROTECTION_WINDOWS[name] and
             type(tail) is int and tail == len(before) - target["signed_bytes"] == 67040 and
             sha(before[-tail:]) == target["preserved_tail_sha256"],
             "wrong parent diagnostic image, predecessor, mode, or inherited tail")
    return dict(version=1, mode=mode, mic=True, ssap=False, media=False,
                preserved_tail_sha256=target["preserved_tail_sha256"])


def check_protection_packages(restore_target, items):
    required(items == {action: dict(fwpkg=PROTECTION_PACKAGES[name], transferred=PROTECTION_WINDOWS[name])
                       for action, name in (("install", PROTECTION_SUCCESSORS[restore_target]),
                                            ("restore", restore_target))},
             "wrong parent install or restore FWPKG")


def check_protection_readback(path, expected):
    # In particular, a generated prediction of the G1 tail cannot stand
    # in for the complete G1 installation receipt or an independent export.
    from loader_boot import receipt
    from loader_upload import verify_export
    if path.name == "after.bin":
        receipt(path.parent, path.with_name("before.bin").read_bytes(), expected, CCM_SELECTOR_SPAN)
    else:
        check_readback(verify_export(path, START, CCM_SELECTOR_SPAN), expected, "parent diagnostic predecessor")


def check_media_stages_readback(path, expected):
    """Only the sealed MEDIA_STAGES installation may precede MEMBER_EVENTS."""
    _sealed_media_readback(path, expected, MEDIA_STAGES_ARCHIVE, "media stages",
                           "bc94ad766bde16f1fb6d68893230617222e77c999a35300886301e2fa4b46fba")


def check_member_events_readback(path, expected):
    """Only the sealed MEMBER_EVENTS installation may precede SAME_MEMBER."""
    _sealed_media_readback(path, expected, MEMBER_EVENTS_ARCHIVE, "member events",
                           "26f9f12d4f87313e9aa12f122352bc492bc66daca2e156236c950494b8a31848")


def _sealed_media_readback(path, expected, archive, label, seal_sha):
    required(path is not None and path.absolute() == path.resolve() ==
             archive / "flash3372/after.bin", f"original {label} after.bin required")
    seal = (archive / "SHA256SUMS").read_bytes()
    required(sha(seal) == seal_sha, f"wrong {label} archive")
    for name in ("before.bin", "before-extension.bin", "after.bin", "events.jsonl", "rx.uart", "tx.uart"):
        entry = f"{sha(path.with_name(name).read_bytes())}  ./flash3372/{name}".encode()
        required(entry in seal.splitlines(), f"unsealed {label} receipt: " + name)
    check_protection_readback(path, expected)


def check_expanded_window(original, installed_sha, candidate_sha, predecessor_sha, tail):
    """Each pinned expansion inherits exactly one additional stock sector."""
    window = len(original)
    required(window in MEDIA_EXPANSIONS, "unknown expanded media window")
    parent_window = PARENT_WINDOWS[window]
    restore = RESTORE_RELEASES[window]
    profiles = json.loads(RELEASES.read_text())
    target, parent = profiles[MEDIA_EXPANSIONS[window]], profiles[restore]
    required(window - parent_window == SECTOR and target["predecessor"] == restore and
             target.get("extra_sector") is True and not target.get("preserve_predecessor_window") and
             sha(original[:parent_window]) == target["predecessor_window_sha256"] == parent["installed_window_sha256"] and
             sha(original[parent_window:]) == target["extension_sha256"] and
             sha(original) == target["restore_window_sha256"] and installed_sha == target["installed_window_sha256"] and
             candidate_sha == target["signed_sha256"] and predecessor_sha == parent["signed_sha256"] and
             type(tail) is int and 0 <= tail == window - target["signed_bytes"] < SECTOR,
             "wrong media readback, extension or expanded release")


def check_media_window(restore_target, before_sha, after_sha, candidate_sha, predecessor_sha, tail, profiles=None):
    if profiles is None:
        profiles = json.loads(RELEASES.read_text())
    target = profiles[PINNED_MEDIA_SUCCESSORS[restore_target]]
    parent = profiles[restore_target]
    if restore_target == PROTECTION_ZERO:
        required(START == 0x2d000 and CCM_SELECTOR_SPAN == 296 * SECTOR and
                 parent["signed_bytes"] == 1145376 and target["signed_bytes"] == 1210736 and
                 predecessor_sha == "a0589223995baca5ea662ff30645768a8f5a6f85c54abce0e63d2af025de7f56" and
                 candidate_sha == "1b87eb542972af1442f8dfcee6f2d5314c694f2dc0e2e56a84e5cd1f876388d5" and
                 before_sha == MEDIA_STAGES_ITEMS["restore"]["transferred"] and
                 after_sha == MEDIA_STAGES_ITEMS["install"]["transferred"] and
                 "extra_sector" not in target and "parent_protection_mode" not in target and
                 "preserve_predecessor_window" not in target and tail == 1680,
                 "wrong G0 to media stages pair")
    if restore_target == MEDIA_STAGES_RELEASE:
        required(START == 0x2d000 and CCM_SELECTOR_SPAN == 296 * SECTOR and
                 parent["signed_bytes"] == 1210736 and target["signed_bytes"] == 1211968 and
                 predecessor_sha == "1b87eb542972af1442f8dfcee6f2d5314c694f2dc0e2e56a84e5cd1f876388d5" and
                 candidate_sha == "37b3b44bf042a2d1f2be18b699c4a9a87e7664054220054d5a63a8a6c57ed623" and
                 before_sha == MEMBER_EVENTS_ITEMS["restore"]["transferred"] and
                 after_sha == MEMBER_EVENTS_ITEMS["install"]["transferred"] and tail == 448 and
                 target.get("preserved_tail_sha256") == "ad948f3d279d42aeebf35cfdca0a9692de056c8286104fc0c96fc728f61a9c07"
                 and not {"extra_sector", "parent_protection_mode", "preserve_predecessor_window"}.intersection(target),
                 "wrong media stages to member events pair")
    if restore_target == MEMBER_EVENTS_RELEASE:
        required(START == 0x2d000 and CCM_SELECTOR_SPAN == 296 * SECTOR and
                 parent["signed_bytes"] == 1211968 and target["signed_bytes"] == 1211312 and
                 predecessor_sha == "37b3b44bf042a2d1f2be18b699c4a9a87e7664054220054d5a63a8a6c57ed623" and
                 candidate_sha == "d7d52052003cd76bda8be7ca5b608747299da0049ed87fe74470060d3931e861" and
                 before_sha == SAME_MEMBER_ITEMS["restore"]["transferred"] and
                 after_sha == SAME_MEMBER_ITEMS["install"]["transferred"] and tail == 1104 and
                 target.get("preserved_tail_sha256") == "fd4926971abd21ea2b4f2663677554fa80133f61d9ed56565a9f855d0bd8024b"
                 and not {"extra_sector", "parent_protection_mode", "preserve_predecessor_window"}.intersection(target),
                 "wrong member events to same member pair")
    required(restore_target == target["predecessor"] and
             candidate_sha == target["signed_sha256"] and
             predecessor_sha == parent["signed_sha256"] and
             type(tail) is int and 0 <= tail == MEDIA_RESTORE_SPANS[restore_target] - target["signed_bytes"] < SECTOR and
             before_sha == target["predecessor_window_sha256"] and
             (restore_target == "stock-native-media-icb-309" or
              before_sha == parent.get("installed_window_sha256")) and
             after_sha and after_sha == target.get("installed_window_sha256"),
             "wrong media install or restore identity")


def prepare(sdk, out, original, installed, candidate, predecessor, predecessor_readback,
            extension_readback=None, offline=False, same_window_predecessor=None):
    window = len(original)
    expanded = window > SPAN
    parent_window = window if same_window_predecessor else PARENT_WINDOWS.get(window, SPAN)
    required(not same_window_predecessor or
             ((window in (SOURCE_SPAN, CONTROLLER_SPAN, MEMBER_TRACE_SPAN, HOST_PATH_SPAN) or
               window == MEDIA_RESTORE_SPANS.get(same_window_predecessor) or
               (window == CCM_SELECTOR_SPAN and same_window_predecessor in PROTECTION_SUCCESSORS)) and
              extension_readback is None and not offline),
             "predecessor must match the same whole application window")
    required(expanded or (not offline and extension_readback is None), "extra evidence applies only to an expanded candidate")
    if window in MEDIA_EXPANSIONS and window != HOST_TAIL_SPAN:
        required(predecessor_readback is not None and len(predecessor_readback) == parent_window,
                 "full predecessor readback required even for offline preparation")
    if expanded:
        if extension_readback is not None:
            required(predecessor_readback is not None and len(predecessor_readback) == parent_window,
                     "split evidence requires the full previous B4 export")
            check_readback(extension_readback, original[parent_window:], "extension", START + parent_window)
            predecessor_readback += extension_readback
        if predecessor_readback is not None:
            required(len(predecessor_readback) in (parent_window, window), "incomplete predecessor evidence")
            check_readback(predecessor_readback, original[:len(predecessor_readback)], "discovery predecessor")
        # The backup predicts the extension but cannot confirm it on the
        # live board. apply() must read it separately before the full B4.
        pending = (window in LIVE_EXTENSION_WINDOWS and not same_window_predecessor and
                   predecessor_readback is not None and len(predecessor_readback) == parent_window)
        required(offline or pending or (predecessor_readback is not None and len(predecessor_readback) == window),
                 "current B4 export covering the additional sectors is required")
    elif predecessor is not None:
        required(predecessor_readback is not None, "complete loader readback of installed predecessor required")
        check_readback(predecessor_readback, original, "predecessor readback")
    if same_window_predecessor in PROTECTION_SUCCESSORS:
        required(predecessor and original.startswith(predecessor) and installed == candidate + original[len(candidate):],
                 "wrong signed parent predecessor or inherited bytes")
        protection = check_protection_window(same_window_predecessor, original, sha(installed), sha(candidate),
                                             sha(predecessor), window - len(candidate))
    elif same_window_predecessor in PINNED_MEDIA_SUCCESSORS:
        required(window == MEDIA_RESTORE_SPANS[same_window_predecessor] and
                 predecessor is not None and original.startswith(predecessor) and
                 installed == candidate + original[len(candidate):], "wrong full media predecessor or preserved tail")
        check_media_window(same_window_predecessor, sha(original), sha(installed),
                           sha(candidate), sha(predecessor), window - len(candidate))
    elif window in MEDIA_EXPANSIONS:
        required(predecessor and original.startswith(predecessor) and installed == candidate + original[len(candidate):],
                 "wrong signed predecessor or preserved extension")
        check_expanded_window(original, sha(installed), sha(candidate), sha(predecessor), window - len(candidate))
    loader = sdk / "interim_binary/socmn2/boot/loaderboot_signed.bin"
    required(sha(loader.read_bytes()) == LOADER, "wrong SDK loader")
    packer = sdk.resolve() / "tools/pkg/packet_create.py"
    required(sha(packer.read_bytes()) == "bad2ce67bda41d7408e7a92c410f0e610a8e58bdefa8bc86bd0f1dc9b747b6b9",
             "unexpected SDK FWPKG packer")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    result = {"start": START, "end": START + window, "xip": XIP + START, "tail": window - len(candidate),
              "loader_sha256": LOADER, "signed_candidate_sha256": sha(candidate), "items": {}}
    if predecessor is not None:
        result["signed_predecessor_sha256"] = sha(predecessor)
        result["predecessor_readback_sha256"] = sha(predecessor_readback) if predecessor_readback is not None else None
        result["restore_target"] = same_window_predecessor or RESTORE_RELEASES[window]
        if same_window_predecessor in PROTECTION_SUCCESSORS:
            result["parent_protection"] = protection
        if expanded:
            result["offline_only"] = offline
            result["readback_bytes"] = len(predecessor_readback) if predecessor_readback is not None else 0
            if pending:
                result["pending_extension"] = dict(offset=START + parent_window, size=window-parent_window,
                                                    expected_sha256=sha(original[parent_window:]))
            (out / "expected-predecessor.bin").write_bytes(original)
            (out / "expected-extension.bin").write_bytes(original[parent_window:])
        sectors = [{"offset": START + i, "before_sha256": sha(original[i:i + SECTOR]),
                    "after_sha256": sha(installed[i:i + SECTOR])} for i in range(0, window, SECTOR)]
        (out / "sectors.json").write_text(json.dumps(sectors, indent=2) + "\n")
    with tempfile.TemporaryDirectory() as tmp:
        # The SDK packer opens inputs rb+. Keep the released SDK read-only.
        loader_copy = Path(tmp) / loader.name
        loader_copy.write_bytes(loader.read_bytes())
        app = Path(tmp) / "application_signed.bin"
        for action, data in (("install", installed), ("restore", original)):
            app.write_bytes(data)
            pkg = (out / f"{action}.fwpkg").resolve()
            subprocess.run([sys.executable, str(packer), "-packet", str(pkg),
                            f"{loader_copy}|0|0x10000|0", f"{app}|{XIP + START:#x}|{window:#x}|1"],
                           check=True, stdout=subprocess.DEVNULL, cwd=tmp)
            packed = pkg.read_bytes()
            package_image(packed, data, window)
            result["items"][action] = {"fwpkg": sha(packed), "transferred": sha(data)}
    if same_window_predecessor in PROTECTION_SUCCESSORS:
        check_protection_packages(same_window_predecessor, result["items"])
    if same_window_predecessor == PROTECTION_ZERO:
        required(result["items"] == MEDIA_STAGES_ITEMS, "unexpected media stages install or restore FWPKG")
    if same_window_predecessor == MEDIA_STAGES_RELEASE:
        required(result["items"] == MEMBER_EVENTS_ITEMS, "unexpected member events install or restore FWPKG")
    if same_window_predecessor == MEMBER_EVENTS_RELEASE:
        required(result["items"] == SAME_MEMBER_ITEMS, "unexpected same member install or restore FWPKG")
    (out / "manifest.json").write_text(json.dumps(result, indent=2) + "\n")


def download_command(scratch=False, window=SPAN):
    # Channel.h::SEBOOT_DOWNLOAD_FLASHIMAGE, type=1 ordinary flash, sector erase.
    required(window in APPLICATION_WINDOWS and not (scratch and window != SPAN), "unknown download window")
    addr, length = (FOTA, len(ERASED)) if scratch else (START, window)
    cmd = struct.pack("<IHBBIIIBB", MAGIC, 24, 0xd2, 0x2d, XIP + addr, length, length, 0, 0xff)
    return cmd + struct.pack("<H", binascii.crc_hqx(cmd, 0))


def packet(seq, payload):
    required(len(payload) in (128, 1024), "wrong YMODEM block size")
    head = bytes((1 if len(payload) == 128 else 2, seq & 255, (~seq) & 255))
    return head + payload + struct.pack(">H", binascii.crc_hqx(payload, 0))


def acknowledged(line, seconds, ignore_c=False):
    response = line.take(1, seconds)
    if ignore_c and response == b"C":
        response = line.take(1, seconds)
    required(response == b"\x06", f"YMODEM block not acknowledged ({response.hex()})")


def d2_ready(line, note):
    """Consume bounded UART diagnostic text, then the current loader's framed reply and C."""
    deadline = time.monotonic() + 35
    text = bytearray()
    accepted = False

    def log_text():
        if text:
            note("loader-diagnostic", text=text.decode("ascii"))
            text.clear()

    for _ in range(2048):
        remaining = deadline - time.monotonic()
        required(remaining > 0, "D2 readiness deadline expired")
        ch = line.take(1, remaining)
        if ch == b"\xef":
            log_text()  # A binary boundary also ends a preceding unterminated line.
            frame = ch + line.take(11, min(remaining, 3))
            required(frame[:8] == bytes.fromhex("efbeadde0c00e11e") and
                     binascii.crc_hqx(frame[:10], 0) == int.from_bytes(frame[10:], "little"),
                     "invalid D2 ACK " + frame.hex())
            note("command-response", result=frame[8], detail=frame[9])
            required(frame[8] == 0x5a, "loader refused D2 " + frame.hex())
            required(not accepted, "duplicate D2 response")
            accepted = True
            continue
        if ch in (b"\r", b"\n"):
            log_text()
            continue
        if accepted and not text and ch == b"C":
            # Pinned loader emits a raw C after its binary success response.
            # A line such as "CRC..." received at this boundary stays text.
            try:
                following = line.take(1, min(remaining, 0.1))
            except TimeoutError:
                return
            required(0x20 <= following[0] < 0x7f or following in (b"\r", b"\n"),
                     "unexpected byte after D2 request")
            text.extend(ch)
            if following in (b"\r", b"\n"):
                log_text()
            else:
                text.extend(following)
            continue
        required(0x20 <= ch[0] < 0x7f or ch == b"\t", "unexpected D2 reply " + ch.hex())
        required(len(text) < 256, "D2 diagnostic line exceeds bound")
        text.extend(ch)
    raise ValueError("D2 diagnostics exceed total byte limit")


def transmit(line, image, note, scratch=False, window=SPAN):
    if scratch:
        required(image in (SAMPLE, ERASED), "unknown FOTA diagnostic bytes")
    else:
        required(len(image) == window, "wrong application span")
    line.send(download_command(scratch, window))
    note("d2-command-sent")
    d2_ready(line, note)
    note("loader-ready")
    filename = b"scratch.bin" if scratch else b"application_signed.bin"
    metadata = filename + b"\0" + hex(len(image)).encode("ascii")
    line.send(packet(0, metadata.ljust(128, b"\0")))
    acknowledged(line, 4)
    for i in range(0, len(image), 1024):
        seq = i // 1024 + 1
        line.send(packet(seq, image[i:i+1024]))
        acknowledged(line, 5, ignore_c=(i == 0))
        if seq % 128 == 0:
            note("data-acknowledged", bytes=i+1024)
    note("all-data-acknowledged", bytes=len(image))
    line.send(b"\x04")
    response = line.take(1, 6)
    for _ in range(2):
        if response != b"\x06":
            break
        response = line.take(1, 6)
    required(response == b"C", "missing end-of-batch request")
    line.send(packet(0, bytes(128)))
    acknowledged(line, 5)
    result = line.ack(35)
    # Vendor tests the result byte. Keep the detail verbatim; a CRC-checked
    # success response on this resident loader can carry the marker 0xa5.
    required(result[0] == 0x5a, f"loader reported {result!r}")
    note("loader-completed", result=result[0], detail=result[1])


def verify_package_manifest(result, original, action, packed, after, *, same_window_predecessor=None):
    window = len(original)
    observed = original
    diagnostic = same_window_predecessor in PROTECTION_SUCCESSORS
    required(diagnostic == ("parent_protection" in result) and
             diagnostic == (result.get("restore_target") in PROTECTION_SUCCESSORS),
             "parent diagnostic requires an explicit matching profile")
    if any(result.get("restore_target") == RESTORE_RELEASES[n] for n in MEDIA_EXPANSIONS):
        required(window in MEDIA_EXPANSIONS and result["restore_target"] == RESTORE_RELEASES[window],
                 "expanded restore requires its full additional sector")
    if MEDIA_RESTORE_SPANS.get(result.get("restore_target")) in MEDIA_EXPANSIONS:
        required(same_window_predecessor == result["restore_target"], "wrong same-window media restore target")
    if same_window_predecessor in MEDIA_RESTORE_SPANS:
        required(window == MEDIA_RESTORE_SPANS[same_window_predecessor],
                 "media predecessor requires the full media window")
    if diagnostic:
        items = result.get("items", {})
        check_protection_packages(same_window_predecessor, items)
        expected = check_protection_window(same_window_predecessor, original,
                                           items.get("install", {}).get("transferred"),
                                           result.get("signed_candidate_sha256"),
                                           result.get("signed_predecessor_sha256"), result.get("tail"))
        required(action in ("install", "restore") and result.get("start") == START and
                 result.get("end") == START + window and result.get("xip") == XIP + START and
                 result.get("loader_sha256") == LOADER and items.get("restore", {}).get("transferred") == sha(original)
                 and json.dumps(result["parent_protection"], sort_keys=True) == json.dumps(expected, sort_keys=True),
                 "unverified parent diagnostic package or restore target")
    elif window == MEDIA_SPAN or window in MEDIA_EXPANSIONS:
        required((same_window_predecessor is None or same_window_predecessor in MEDIA_RESTORE_SPANS) and
                 result.get("restore_target") == (same_window_predecessor or RESTORE_RELEASES[window])
                 and result.get("start") == START and result.get("end") == START + window
                 and result.get("xip") == XIP + START and result.get("loader_sha256") == LOADER,
                 "native media requires the fixed install range and exact restore target")
        if window in MEDIA_EXPANSIONS and same_window_predecessor is None:
            items = result.get("items", {})
            required(items.get("restore", {}).get("transferred") == sha(original),
                     "wrong expanded media restore target")
            check_expanded_window(original, items.get("install", {}).get("transferred"),
                                  result.get("signed_candidate_sha256"), result.get("signed_predecessor_sha256"),
                                  result.get("tail"))
        elif same_window_predecessor in PINNED_MEDIA_SUCCESSORS:
            items = result.get("items", {})
            required(items.get("restore", {}).get("transferred") == sha(original), "wrong media preimage")
            check_media_window(same_window_predecessor, sha(original), items.get("install", {}).get("transferred"),
                               result.get("signed_candidate_sha256"), result.get("signed_predecessor_sha256"),
                               result.get("tail"))
    if same_window_predecessor == PROTECTION_ZERO:
        required(action in ("install", "restore") and result["items"] == MEDIA_STAGES_ITEMS,
                 "wrong media stages install or restore FWPKG")
    if same_window_predecessor == MEDIA_STAGES_RELEASE:
        required(action in ("install", "restore") and result["items"] == MEMBER_EVENTS_ITEMS,
                 "wrong member events install or restore FWPKG")
    if same_window_predecessor == MEMBER_EVENTS_RELEASE:
        required(action in ("install", "restore") and result["items"] == SAME_MEMBER_ITEMS,
                 "wrong same member install or restore FWPKG")
    if same_window_predecessor:
        required("pending_extension" not in result and result.get("restore_target") == same_window_predecessor,
                 "same-window release requires exact predecessor and no extension")
    if "pending_extension" in result:
        parent_window = PARENT_WINDOWS.get(window)
        required(window in LIVE_EXTENSION_WINDOWS and result["pending_extension"] == dict(
            offset=START + parent_window, size=window - parent_window,
            expected_sha256=sha(original[parent_window:])),
            "unexpected pending extension")
        observed = original[:parent_window]
    required(result.get("offline_only") is False and result.get("readback_bytes") == len(observed) and
             result.get("predecessor_readback_sha256") == sha(observed) and
             result["items"][action]["fwpkg"] == sha(packed) and
             result["items"][action]["transferred"] == sha(after), "unverified capability release package")


def apply(line, upload, action, original, installed, pkg, out, partial=None, window=SPAN):
    before, after = (original, installed) if action == "install" else (installed, original)
    required(len(before) == len(after) == window, "incorrect installation/restore span")
    package_image(pkg, after, window)
    if partial is not None:
        required(action == "restore" and len(partial) == window, "partial restore input requires the exact erase span")
        before = partial
    out.mkdir(mode=0o700, exist_ok=False)
    with (out / "events.jsonl").open("x", buffering=1) as events:
        def note(stage, **data):
            print(json.dumps({"stage": stage, **data}), file=events, flush=True)
        try:
            extra = {}
            if window in LIVE_EXTENSION_WINDOWS and action == "install":
                # A separate P2 export and a subsequent whole-span read must
                # both agree with the pinned extension before any D2 command.
                parent_window = PARENT_WINDOWS[window]
                address = START + parent_window
                extension = upload(line, address, window - parent_window)
                (out / "before-extension.bin").write_bytes(extension)
                check_readback(extension, before[parent_window:], "before extension", address)
                extra = dict(extension_offset=address, extension_bytes=len(extension), extension_sha256=sha(extension))
            initial = upload(line, START, window)
            (out / "before.bin").write_bytes(initial)
            check_readback(initial, before, "before")
            note("preimage-confirmed", sha256=sha(initial), **extra)
            transmit(line, after, note, window=window)
            actual = upload(line, START, window)
            (out / "after.bin").write_bytes(actual)
            check_readback(actual, after, "after")
            note("readback-confirmed", sha256=sha(actual), bytes=len(actual))
            return actual
        except BaseException as exc:
            note("stopped", error=str(exc))
            raise
        finally:
            (out / "rx.uart").write_bytes(line.rx)
            (out / "tx.uart").write_bytes(line.tx)


def main():
    if sys.argv[1:2] == ["scratch"]:
        return scratch_cli(sys.argv[2:])
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("backup", type=Path)
    p.add_argument("candidate", type=Path)
    source = p.add_mutually_exclusive_group()
    source.add_argument("--from-connect", type=Path, metavar="PREDECESSOR_SIGNED",
                        help="use the pinned native-connect → native-discover pair")
    source.add_argument("--from-discover", type=Path, metavar="PREDECESSOR_SIGNED",
                        help="use the pinned native-discover → native-caps pair and its 282-sector window")
    source.add_argument("--from-caps", type=Path, metavar="PREDECESSOR_SIGNED",
                        help="use the pinned native-caps → source CONFIGURE pair and its 283-sector window")
    source.add_argument("--from-configure", type=Path, metavar="PREDECESSOR_SIGNED",
                        help="use the pinned source CONFIGURE → source identity pair and its 284-sector window")
    source.add_argument("--from-source", type=Path, metavar="PREDECESSOR_SIGNED",
                        help="use the pinned source identity → duplex CONFIGURE pair in the same 284 sectors")
    source.add_argument("--from-duplex", type=Path, metavar="PREDECESSOR_SIGNED",
                        help="use the pinned duplex CONFIGURE → 10 ms native parent pair in the same 284 sectors")
    source.add_argument("--from-native-parent", type=Path, metavar="PREDECESSOR_SIGNED",
                        help="use the pinned 10 ms native parent → native group pair in the same 284 sectors")
    source.add_argument("--from-native-group", type=Path, metavar="PREDECESSOR_SIGNED",
                        help="use the pinned Host native group → Controller group pair with one extra sector")
    source.add_argument("--from-controller-group", type=Path, metavar="PREDECESSOR_SIGNED",
                        help="use a pinned Controller group follow-up and its recorded erase window")
    sub = p.add_subparsers(dest="command", required=True)
    build = sub.add_parser("prepare")
    build.add_argument("sdk", type=Path)
    build.add_argument("out", type=Path)
    build.add_argument("--predecessor-readback", type=Path, help="complete B4 export of the corresponding installed predecessor")
    build.add_argument("--extension-readback", type=Path, help="current B4 export of exactly the added sectors")
    build.add_argument("--offline-only", action="store_true", help="prepare non-deployable capability packs pending B4 evidence")
    run = sub.add_parser("apply")
    run.add_argument("action", choices=("install", "restore"))
    run.add_argument("package", type=Path)
    run.add_argument("out", type=Path)
    run.add_argument("--verified-partial", type=Path, help="restore only, forensic full-span export from this failed write")
    run.add_argument("--boot-out", type=Path, help="explicitly issue a normal reset after full readback in the same session")
    run.add_argument("--predecessor-readback", type=Path,
                     help="pinned prior B4 window for releases which inherited earlier image bytes")
    reset = sub.add_parser("boot", help="re-export the verified installed image, then issue one normal reset")
    reset.add_argument("action", choices=("install", "restore"))
    reset.add_argument("receipt", type=Path, help="complete receipt directory from the matching apply operation")
    reset.add_argument("out", type=Path)
    reset.add_argument("--predecessor-readback", type=Path, help="pinned prior B4 window")
    args = p.parse_args()
    candidate = args.candidate.read_bytes()
    source_path = (args.from_controller_group or args.from_native_group or args.from_native_parent or
                   args.from_duplex or args.from_source or args.from_configure or
                   args.from_caps or args.from_discover or args.from_connect)
    predecessor = source_path.read_bytes() if source_path is not None else None
    readback = args.predecessor_readback
    original, installed = release_spans(args.backup.read_bytes(), candidate, predecessor,
                                        from_discover=bool(args.from_discover),from_caps=bool(args.from_caps),
                                        from_configure=bool(args.from_configure),from_source=bool(args.from_source),
                                        from_duplex=bool(args.from_duplex),from_native_parent=bool(args.from_native_parent),
                                        from_native_group=bool(args.from_native_group),
                                        from_controller_group=bool(args.from_controller_group),
                                        predecessor_window=readback.read_bytes() if readback else None)
    window = len(original)
    same_window_predecessor = ('native-parent-10ms-r1' if args.from_native_parent else
                               'native-configure-sink-309-r2' if args.from_duplex else
                               'native-publish-source-309-r2' if args.from_source else None)
    if args.from_controller_group:
        profiles = json.loads(RELEASES.read_text())
        profile = profiles[controller_followup(profiles, candidate, predecessor)]
        if not profile.get("extra_sector"):
            same_window_predecessor = profile["predecessor"]
    parent_window = window if same_window_predecessor else PARENT_WINDOWS.get(window, SPAN)
    expanded = window > SPAN
    needs_full_receipt = (same_window_predecessor in PROTECTION_SUCCESSORS or
                          same_window_predecessor in (PROTECTION_ZERO, MEDIA_STAGES_RELEASE, MEMBER_EVENTS_RELEASE))
    if same_window_predecessor == MEDIA_STAGES_RELEASE:
        check_media_stages_readback(readback, original)
    elif same_window_predecessor == MEMBER_EVENTS_RELEASE:
        check_member_events_readback(readback, original)
        # This pair only permits rollback from the proven complete SAME_MEMBER image.
        required(getattr(args, "verified_partial", None) is None, "no partial preimage for same member")
    elif needs_full_receipt:
        check_protection_readback(readback, original)
    if args.command == "prepare":
        if args.predecessor_readback is not None and predecessor is None:
            p.error("--predecessor-readback requires a predecessor release")
        observed = args.predecessor_readback.read_bytes() if args.predecessor_readback is not None else None
        extra = None
        if same_window_predecessor and args.extension_readback is not None:
            p.error("the predecessor uses the same verified window")
        if expanded:
            from loader_boot import receipt
            from loader_upload import verify_export
            path = args.predecessor_readback
            if path is not None and not needs_full_receipt:
                if path.name == "after.bin":
                    receipt(path.parent, path.with_name("before.bin").read_bytes(), original[:parent_window], parent_window)
                else:
                    verify_export(path, START, len(observed))
            if args.extension_readback is not None:
                extra = verify_export(args.extension_readback, START + parent_window, window - parent_window)
        elif args.extension_readback is not None:
            p.error("--extension-readback requires an expanded release")
        prepare(args.sdk, args.out, original, installed, candidate, predecessor, observed, extra, args.offline_only,
                same_window_predecessor=same_window_predecessor)
    else:
        from loader_boot import boot, receipt
        from loader_upload import Line, upload
        from rom_handshake import p2_port
        before, after = (original, installed) if args.action == "install" else (installed, original)
        if args.command == "boot":
            receipt(args.receipt, before, after, window)
            with p2_port() as fd:
                boot(Line(fd), before, after, args.receipt, args.out, upload=upload, window=window)
            return
        if args.boot_out and (args.boot_out.exists() or args.out.resolve() == args.boot_out.resolve() or
                              args.verified_partial is not None):
            p.error("--boot-out requires a fresh output directory and a regular transfer")
        partial = args.verified_partial.read_bytes() if args.verified_partial else None
        packed = args.package.read_bytes()
        if expanded:
            result = json.loads(args.package.with_name("manifest.json").read_text())
            verify_package_manifest(result, original, args.action, packed, after,
                                    same_window_predecessor=same_window_predecessor)
        with p2_port() as fd:
            line = Line(fd)
            verified = apply(line, upload, args.action, original, installed, packed, args.out, partial, window)
            if args.boot_out:
                boot(line, before, after, args.out, args.boot_out, verified=verified, window=window)


def scratch_test(line, upload, out, recover_from=None):
    """Once per invocation, on a resident signed loader. No retry while its FSM is unknown."""
    out.mkdir(mode=0o700, exist_ok=False)
    with (out / "events.jsonl").open("x", buffering=1) as events:
        def note(stage, **data):
            print(json.dumps({"stage": stage, **data}), file=events, flush=True)
        try:
            before = upload(line, FOTA, len(ERASED))
            (out / "before.bin").write_bytes(before)
            if recover_from is None:
                required(before == ERASED, "FOTA sector not erased; no write issued")
                note("original-erased", offset=FOTA, sha256=sha(before))
                transmit(line, SAMPLE, note, scratch=True)
                seen = upload(line, FOTA, len(ERASED))
                (out / "pattern.bin").write_bytes(seen)
                required(len(seen) == len(ERASED), "incomplete export; loader state unconfirmed")
                matched = seen == SAMPLE
                note("pattern-read", matches=matched, sha256=sha(seen))
            else:
                required(len(recover_from) == len(ERASED) and before == recover_from,
                         "recovery export did not match the saved failed-sector evidence")
                matched = False
                note("recovery-preimage-confirmed", sha256=sha(before))
                if before == ERASED:
                    note("already-restored")
                    return
            transmit(line, ERASED, note, scratch=True)
            restored = upload(line, FOTA, len(ERASED))
            (out / "restored.bin").write_bytes(restored)
            required(restored == ERASED, "FOTA readback after restore differs")
            note("original-restored", sha256=sha(restored))
            required(matched or recover_from is not None, "data mismatch; FOTA restoration verified")
        except BaseException as exc:
            note("stopped", error=str(exc))
            raise
        finally:
            (out / "rx.uart").write_bytes(line.rx)
            (out / "tx.uart").write_bytes(line.tx)


def scratch_cli(argv):
    p = argparse.ArgumentParser(description="One fixed 4 KiB ordinary-data FOTA read/write/restore probe.")
    p.add_argument("readiness", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--recover-from", type=Path, help="freshly exported full sector after an interrupted probe")
    a = p.parse_args(argv)
    evidence = json.loads(a.readiness.read_text())
    fota = evidence["fota"]
    required(evidence["probe"] == "F35E19CFB4F465E2EED7E97A8CEE09F0" and
             fota["recognized_requested_update"] is False and fota["sector_matches_erased"] is True and
             int(fota["candidate_sector_offset"], 16) == FOTA and fota["size"] == len(ERASED),
             "wrong board or FOTA sector evidence")
    from loader_upload import Line, upload
    from rom_handshake import p2_port
    prior = a.recover_from.read_bytes() if a.recover_from else None
    with p2_port() as fd:
        scratch_test(Line(fd), upload, a.out, prior)


if __name__ == "__main__":
    main()
