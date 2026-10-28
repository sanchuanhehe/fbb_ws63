WS63 audio build and verification tools
======================================

Run from the repository root. New run names must not already exist. Generated
files go under artifacts/ws63-audio/<name>; no outputs belong in tools/.
Stage status, ABI notes and acceptance limits: docs/ws63_audio/.

Host verification (no device access)
  python3 tools/ws63_audio/test_host.py host-example
  python3 tools/ws63_audio/test_host.py host-sanitized-example --sanitize
Needs Python 3, CMake, GCC; --sanitize uses /usr/bin/clang and ASan/UBSan.
Inputs: component source and tests. Outputs: source snapshot, compiler/test
logs, JUnit XML, result.json with source hashes and Git provenance. LeakSanitizer
is disabled for this environment's ptrace restriction. Tests exercise host
models and native ABI stubs; passing them does not establish RF acceptance.

Firmware build (no flashing, reset or device access)
  python3 tools/ws63_audio/build_audio.py audio-example
  python3 tools/ws63_audio/build_audio.py native-rx-example --repair-probe
  python3 tools/ws63_audio/build_audio.py resource-example --repair-probe --resource-audit
Needs the installed SDK RISC-V compiler and /home/sanchuanhehe/.hs-fbb/venv.
Inputs: component, SDK, pinned libbgtp.a; repair mode also uses the preserved
iso_probe and IOB/IMB adapters. Outputs: source/config snapshot, ELF, map, signed
application, loader/app FWPKG, linked assembly, build log and SHA256 manifest.
The build shares src/output with SDK builds: do not run two SDK builds at once.
It invalidates generated application/CMake caches when changing entry points.
It never modifies the original Controller archive or original device backups.

prepare_overlay.py creates the hash-pinned Controller copy used by the builder.
make_repair_probe.py generates a diagnostic source copy; never edits r40.
provenance.py records base commit and dirty state for both test and build tools.
Full source snapshots/hashes, not the base commit alone, identify dirty builds.

The normal audio candidate still has incomplete SSAP/ISO backend integration.
The repair probe tests native RX task delivery using experimental anchors and
IB test payloads. It is not normal ISO negotiation or standard PCM acceptance.
Only <=640-byte native records are supported by this repair candidate.
--resource-audit selects r42resource and adds task-context read-only resource
snapshots to ISOSTAT after SLE is ready. Fields cover free TX buffers/TXPD,
active SED/events, heap status/usage and native RX queue ownership. Heap and
Controller samples are separate observations, not an atomic combined snapshot.
This flag requires --repair-probe; the original r41 generated source remains
byte-identical when the option is omitted. No build command resets or flashes.

Hardware regression uses existing tools/iso_probe/ entries (see its README):
  python3 tools/iso_probe/serial_flash.py SERIAL BUILD_DIR NEW_OUTPUT_DIR
  python3 tools/iso_probe/reset_pin.py SERIAL NEW_OUTPUT_DIR
  python3 tools/iso_probe/iob_pair.py RUN --firmware r41native --appnarrow
  python3 tools/iso_probe/iob_pair.py RUN --firmware r41native --appnarrow --master 23121305
  python3 tools/iso_probe/dual_baseline.py RUN --connect
Flasher writes the application at 0x230000 and resets; reset_pin pulses nRESET.
Pair/baseline tests change radio state and may reset on fault. UART mapping is
machine-specific, in versioned tools/iso_probe/devices.json. Override with
WS63_DEVICES after verifying a topology change. Only authorized
boards 23121301 and 23121305 are used. Do not interrupt a running flash/test.

Independent native RX audit (offline; no device access)
  python3 tools/ws63_audio/analyze_native_rx.py RUN
  python3 tools/ws63_audio/test_native_analyzer.py
Reuses the preserved 16B application CRC/sequence analyzer, then additionally
checks the NEW native queue's detach/release/occupancy counters and generation.
Writes native-rx-observations.json beside the raw pair logs. A missing frame
fails full-sequence acceptance even if ownership checks pass. Native counters
are cumulative since boot; the analyzer does not invent per-run counter deltas.
These checks do not prove PCM negotiation, encrypted RX or peer termination.
