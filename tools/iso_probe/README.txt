WS63 historical ISO diagnostic/regression tools
=================================================

Preserved r40 source: src/application/ws63/ws63_liteos_application/iso_probe.c
and ws63_iob_rx / ws63_imb_rx adapters. They remain diagnostic fixtures, separate
from ws63_audio. Historical ABI/version/experiment notes moved without loss to
 docs/ws63_audio/iso-probe-history.txt. Do not infer normal ISO or PCM acceptance.

Run from repository root. Python3 and pyserial are needed for UART tools;
builds use the installed SDK RISC-V toolchain and ~/.hs-fbb/venv. Reset/flash
need installed hs-openocd/J-Link access; serial_flash also needs hisiflash.
Inputs: source, firmware package or captured logs as appropriate. All outputs
are new directories under ignored artifacts/ws63-iso unless an explicit output
path is supplied. Existing runs/backups must not be overwritten.

Core regression entries (preserved and versioned):
  python3 tools/iso_probe/build_probe.py NEW_BUILD
    Builds r40 ELF/map/signed image/FWPKG/source+hash manifest. No device access.
  python3 tools/iso_probe/serial_flash.py SERIAL BUILD_DIR NEW_OUTPUT_DIR
    Writes application at0x230000 and resets via J-Link nRESET. Saves flash log.
  python3 tools/iso_probe/reset_pin.py SERIAL NEW_OUTPUT_DIR
    Pulses J-Link nRESET and captures startup. Never use while flashing.
  python3 tools/iso_probe/dual_baseline.py NEW_RUN --connect --node-addresses
    Runs both-direction ordinary SLE announce/scan/connect/close/resource tests.
  python3 tools/iso_probe/analyze_baseline.py RUN
    Offline audit of peer matches, closures, resource return and idle IRQ.
  python3 tools/iso_probe/iob_pair.py NEW_RUN --firmware r40 --appnarrow
    Experimental paired-anchor bidirectional IOB; --master 23121305 exchanges G/T. May reset boards on failure. Saves raw UART,
    timeline, parsed data; invokes application analyzer. See --help for modes.
  python3 tools/iso_probe/analyze_iob_app.py RUN
    Offline 16B application callback sequence/CRC audit, excludes snapshots.
  python3 tools/iso_probe/analyze_iob_business.py RUN
    Offline business-mode length/payload/reassembly/rate audit. Not PCM protocol.
  python3 tools/iso_probe/test_iob_rx.py --name NEW_HOST_RUN
  python3 tools/iso_probe/test_imb_rx.py --name NEW_HOST_RUN
    Compile actual adapters against fake OS/native/EM; no hardware access.

UART mapping: versioned devices.json, copied from the captured initial mapping;
WS63_DEVICES=/absolute/config.json overrides it after a verified topology change.
Shared devices.py validates the authorized pair and saves the selected mapping
with each new hardware run. No dependency on an unversioned initial artifact is
required. Only boards23121301/23121305 are permitted. Mapping validation reads
configuration, not devices; it cannot detect physically swapped UART cables.
Check configuration handling offline: python3 tools/iso_probe/test_devices.py
IOB pair first learns ACB timing, disconnects it, then creates experimental IOB.
Neither paired anchors nor queue submission proves normal ISO negotiation.
The new native repair diagnostic is built with tools/ws63_audio/build_audio.py
--repair-probe. Its limits, build selectors and analyzer are documented there.

Other pre-existing scripts remain in this directory for historical campaigns.
They were not deleted, renamed or silently included in this native RX milestone.
Use the historical notes to resolve their dependencies before later cleanup.

serial_flash.py also accepts --entry ws63-audio to consume the independently
built ws63-audio-app.fwpkg/ws63-audio-sign.bin. Default remains iso-probe. Both
entries use the same explicit authorized serial, nRESET and application0x230000
flow; metadata records selected entry and input image/package hashes. The audio
control campaign/build instructions are in tools/ws63_audio/README.txt.

serial_flash.py --flasher /absolute/path/hisiflash selects an existing executable
explicitly. Package/image, hisiflash and OpenOCD availability are checked before
USB mapping or nRESET; a missing binary causes a parser error without device
actions. Metadata includes the selected flasher SHA-256. Freeze a known tool
copy for long campaigns rather than relying on another project's target/debug
build surviving cleanup. This does not validate flasher internals or change
application-partition/reset authorization. Audio's no-device guard tests are
python3 -m unittest discover -s tools/ws63_audio -p test_serial_flash_preflight.py.

serial_flash.py waits for actual reset/flasher process termination; it no longer
terminates a live flasher at300s. metadata.json is persisted with reset_pid,
flash_pid, phase and terminal=false while work is active, then records real
exit codes/terminal=true. An interrupted observation leaves that receipt for
checking the same processes; do not restart flashing/resetting based on age or
missing final output. No extra device, partition, UART or nRESET action is added.
Offline lifecycle fixtures (no hardware):
  python3 -m unittest discover -s tools/iso_probe -p test_serial_flash.py -v
These verify request ordering, interrupted live receipt retention without
kill/reset, and refusing to start the flasher after missing reset assertion.

serial_flash.py default scope stays301/305. The separately user-authorized
--coupler-rf ws63-audio scope permits301/309 ONLY for exact old9ecfbd1b PCM
images and matching original FWPKG hashes; no other309 image/entry accepted.
It DOES nRESET and application programming, waits for the same real flasher
terminal state without timeout kill/retry. See tools/ws63_audio/README.txt
for the fixed experiment/backup/restore contract. No devices.json expansion.
