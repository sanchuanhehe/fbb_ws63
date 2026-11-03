# Isolated WS63 peripheral identity and probe diagnostics

These tools are separate from wireless PCM acceptance. They require an idle,
already booted board and exclusive ownership of J-Link/DSLogic. Do not run during
PCM, flashing, another OpenOCD session or DSView capture. No firmware is flashed,
no reset/halt is requested. `run.py` DOES temporarily modify target GPIO registers;
it does not establish permission to operate another device.

Dependencies: installed OpenOCD WS63 build and its jlink.cfg/ws63.cfg, GCC,
pkg-config, GLib, locally packaged libsigrok4DSL 1.3.2 (DSView commit 2e9e2c8),
Python3; NumPy only for offline capture inspection/tests. DSView library source
and licensing remain in the installation; the capture helper is GPL-3.0-or-later.

Build into an ignored artifact directory (choose a new directory):

```sh
mkdir -p artifacts/ws63-audio/peripheral-tools
export PKG_CONFIG_PATH="$HOME/.local/lib64/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
gcc -std=gnu11 -Wall -Wextra -Werror tools/ws63_audio/peripheral/dslogic_capture.c \
  -o artifacts/ws63-audio/peripheral-tools/dslogic_capture \
  $(pkg-config --cflags --libs libsigrok4DSL)
```

The capture executable accepts RESOURCE_DIR DEVICE_NAME SECONDS NEW_RAW_PATH.
Zero seconds enumerates only. Nonzero captures configure the selected analyzer
(stream mode, 1MHz, 1.5V threshold, all available channels, max60seconds); no DUT
commands are issued by that executable. It loads the analyzer's installed
firmware resources if required. Do not overwrite an earlier raw file. The
32-channel U3Pro32 produces roughly4MB/s, with64 consecutive sample bits per
channel in each cross-channel block. This is NOT interleaved uint32 samples.

Combined20second capture and target operation:

```sh
python3 tools/ws63_audio/peripheral/run.py UNIQUE_NAME --serial 23121301 \
  --operation i2c --capture-binary artifacts/ws63-audio/peripheral-tools/dslogic_capture
python3 tools/ws63_audio/peripheral/inspect_capture.py \
  artifacts/ws63-audio/UNIQUE_NAME/capture.raw
python3 -m unittest discover -s tools/ws63_audio/peripheral -p 'test_*.py'
```

Outputs: `run.json` with commands/serial/monotonic interval/process status,
`dut.log`, `capture.log`, `capture.raw`. Exit0 only means tool processes succeeded,
not that a device answered or any probe matched. Check explicit ACK/register and
restoration records. Without `--gpio08-run`, the inspector leaves `gpio_mapping_verified=false`;
its edge counts are observations, never automatic proof of wiring. Capture
end/start timestamps must enclose the DUT interval before using a negative result.

`--operation gpio` defaults to GPIO00/01/02/03/06/08, or `--pins mclk-din` selects
07/09 only. The latter is specific to the documented module input wiring: no
BCLK/LRCK are driven. Each pin must already be GPIO input, software-controlled,
with IRQ disabled. Three pulses are30+10*pin milliseconds high,70ms low; mux is
unchanged and direction/restorable observed level restored. This does not claim
access to a hidden output latch while the pad is input. GPIO04/05/10–18 are not
allowed in this formal pulse tool; no SWD, reset, DOUT, I2C or PA pin is driven.

`i2c_identity.tcl` temporarily isolates GPIO15/16 from UART1, uses direction
switching for open-drain (never drives high), probes only0x18/0x19, then reads
0xFD/FE/FF/00 with pointer write + repeated START. It writes no codec configuration.
SCL stretch waiting is bounded. It restores original mux/direction and observed
output state, including the original UART1 ownership. This is not an I2C1
controller-driver test or persistent pin configuration. A codec pointer changes
as part of reading. NACK on both addresses is recorded, not converted into an
ES8311 detection. An I2C error remains an error even after cleanup.

Tcl scripts can be run without an analyzer after loading jlink.cfg, explicitly
selecting serial23121301/23121305, disabling OpenOCD server ports/flash, and loading
ws63.cfg; see the exact command in a recorded `run.json`. The wrapper never kills
OpenOCD while it may own temporarily modified pins. Physical disconnect/process
termination can prevent restoration; inspect and restore explicitly in that case.

2026-11-04: the user connected CH24 to ordinary board GPIO08, CH25 to audio board
GPIO08 and explicitly confirmed common probe GND with both boards. Independent
three-pulse trials confirm23121305/CH24 and23121301/CH25. Prior unconnected captures
remain historical; do not reuse their zero-edge result as a current mapping.

Use `--operation gpio --pins gpio08` to select ONLY GPIO08 (same runtime idle-input
checks/restoration as above). After a new isolated capture, offline verification:

```sh
python3 tools/ws63_audio/peripheral/inspect_capture.py \
  artifacts/ws63-audio/UNIQUE_NAME/capture.raw \
  --gpio08-run artifacts/ws63-audio/UNIQUE_NAME
```

This verifies six alternating edges with three80–160ms highs and50–120ms gaps,
selected serial/channel, quiet opposite board channel, runtime input restoration,
complete20s capture,1MHz/non-RLE readback and capture enclosing DUT operation.
It is an identity signature with host/J-Link jitter, NOT a precision timing source.
JSON contains mapping checks; nonzero exit means mapping was not established.
A generic raw inspection without accompanying run/logs never claims identity.
Tests include wrong channel/pin selection, missing pulses/restoration, failed or
non-overlapping acquisition, wrong rate/RLE and extra edges on the opposite board.
No additional device actions are performed by this offline verifier.
See docs/ws63_audio/external-pcm-timing.md for future PCM frame marker requirements;
current OpenOCD pulses must NOT be used as PCM generation/consumption timestamps.


# Experimental PCM frame timing

Build both node images with `build_audio.py --pcm-gpio-trace` and the explicit
3000ms baseline session flags (see docs/ws63_audio/external-pcm-timing.md).
This flag drives GPIO08 only after runtime ownership checks; normal builds do not.
Install using the existing authorized application-partition flash tool first.
Only use the already verified CH24=23121305 / CH25=23121301 wiring and common GND.
The module's shared acquisition-ready helper is reused by mapping and PCM capture.

```sh
/home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/ws63_audio/peripheral/capture_pcm.py NEW_CAPTURE \
  --campaign-name NEW_CAMPAIGN --client-serial 23121305 \
  --node1-build artifacts/ws63-audio/NODE1_BUILD \
  --node2-build artifacts/ws63-audio/NODE2_BUILD \
  --capture-binary artifacts/ws63-audio/peripheral-inventory-20261103-r1/dslogic_capture
python3 tools/ws63_audio/peripheral/pcm_timing.py \
  artifacts/ws63-audio/NEW_CAMPAIGN artifacts/ws63-audio/NEW_CAPTURE \
  --output artifacts/ws63-audio/NEW_CAPTURE/timing.json
```

capture_pcm.py configures60s1MHz32-channel acquisition (~240MB), waits for the
started event, then delegates nRESET/UART capture to control_campaign.py (45s
full window). It does not flash, halt, directly modify pins or retry failed runs.
It validates matching selected build manifests before device operation. Inputs:
two installed candidate manifests, selected G serial, capture executable/resources.
Outputs: separate capture/raw/log/run.json and unmodified normal campaign outputs.
Exit1 preserves a terminal overall campaign FAIL; it is not a retry instruction.

pcm_timing.py is read-only with respect to hardware/original logs. Dependencies:
Python3/NumPy and existing control analyzer modules. It writes NEW timing.json
and timing-control-reanalysis.json; existing outputs are refused. It checks the
formal session/callback chain and whole edge ledger before matching real SDU
identities across boards. Reported intervals use nominal analyzer time and marker
brackets; absolute timebase/pad/skew uncertainty is unresolved. It always keeps
full_acceptance/latency_100ms_acceptance false. No per-frame console output, PCM
payload changes, private application headers, adjacency matching or ISR callbacks.
The eight offline tests exercise raw layout, mapping, failed capture selection,
capture/campaign time enclosure, actual SDU identity, unsynchronized local clocks,
excluded consume and malformed
waveforms; they are not hardware timing results.
