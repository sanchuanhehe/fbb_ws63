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
restoration records. The inspector always leaves `gpio_mapping_verified=false`;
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

2026-11-03: user confirmed the logic analyzer is NOT connected to WS63. No further
GPIO mapping is needed until probes are attached. I2C independently identifies
module on23121301; see docs/ws63_audio/peripheral-hardware.md. Keep these tools for
future connected-probe diagnostics, not as a requirement for PCM wireless work.
