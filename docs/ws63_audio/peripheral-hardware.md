# WS63 external audio module: wiring and isolated identity evidence

2026-11-03; source base `de10bbcdd`. This is peripheral inventory and a limited
I2C identity milestone. Digital PCM M0–M5 remains incomplete and takes priority.
No I2S playback/recording, audio quality, encrypted PCM, or timing acceptance is
claimed here. No SDK rebuild, firmware flash or reset occurred during this work.

## 2026-11-04 probe wiring update

The earlier **not connected** statement below is historical, superseded by the
user's new wiring and explicit confirmation of probe GND connected to both boards.
Two isolated GPIO08 trials independently confirm CH24 ->23121305 and
CH25 ->23121301. Each trial has exactly three pulses on the selected channel and
none on the other; both targets restore GPIO08 input. No flash/reset occurred.
See [external PCM timing](external-pcm-timing.md) for raw paths, electrical scope,
reproduction, error limits and the still-unimplemented frame-timing work package.
These pulses establish mapping only; PCM end-to-end latency remains unmeasured.

## Confirmed board identity

**Audio module is on J-Link23121301**, independently established by reads on
GPIO15/16: seven-bit address0x18 ACK, registers FD=83, FE=11, FF=01,00=1F (hex).
Address0x19 NACK. Repeated with the checked-in tool: identical values.
Board23121305 returns NACK at both0x18/0x19. The positive identity response is the
basis for the mapping; USB port order/replug time is not used.

At the earlier 2026-11-03 milestone the user clarified that the logic analyzer was **not connected to WS63**.
The earlier statement that one board had analyzer probes is superseded. Therefore
neither a board-to-analyzer nor a GPIO-to-channel map is established. Earlier
no-edge captures are retained, not reinterpreted as a successful mapping.

Known UART mapping from tools/iso_probe/devices.json:

| J-Link | UART by-path suffix | Observed tty | External module |
|---|---|---|---|
|23121301|pci-0000:c7:00.4-usb-0:1.2:1.0-port0|ttyUSB1|ES8311 identity confirmed|
|23121305|pci-0000:c7:00.4-usb-0:1.1:1.0-port0|ttyUSB0|no ACK at these addresses|

TTY numbers are observations, not stable identifiers. Authorized devices remain
these two serials; do not operate other J-Links.

## Wiring supplied by user and cross-checked with board schematic

Board: vendor/HiHope_NearLink_DK_WS63E_V03/doc/hardware/HIHOPE_NEARLINK_DK_3863E_V03.pdf,
page1 (rendered and visually inspected). No Arduino default pin assignment used.

|Module|Board header|WS63 signal|
|---|---|---|
|5V/VIN|J5-3|USB_5V|
|GND|J5-2|GND|
|MCLK|J5-7|GPIO07|
|BCLK/SCLK|J6-9|GPIO10|
|LRCK/WS|J6-8|GPIO11|
|DIN/DSDIN|J6-7|GPIO09, WS63 output|
|DOUT/ASDOUT|J6-13|GPIO12, WS63 input|
|SCL|J6-14|GPIO16, I2C1 / UART1_RX|
|SDA|J6-15|GPIO15, I2C1 / UART1_TX|
|PA_EN/CTRL|not wired|onboard strap not physically inspected|

SWD GPIO13/14, reset and GPIO04 debug enable are unchanged. User identified brand
鹿小班 and confirmed speaker and microphone connected. Physical module revision,
speaker impedance/power and microphone assembly details remain unconfirmed.

## Module circuit evidence, distinct from physical measurements

Official resource page https://www.xinlucity.com/?s=resourcedetail/index/id/145.html
linked the documents downloaded into the evidence directory below. `vendor-downloads.json`
retains exact URLs/SHA256; no licensed vendor PDF is added to Git.

The published module schematic (SHA256
`7e1ef4e1c5a309963088ffcd10606c2a4d29b1d71ed374c30daa27281357e390`)
was rendered and visually inspected. It shows:

- 5V input feeding NS4150B and SC662K-3.3V LDO; ES8311 supply rails on3V3.
- SCL R1 and SDA R2 each2.2kΩ to3V3, not5V.
- ES8311 CE grounded, consistent with responding address0x18.
- NS4150B CTRL R10=10kΩ to3V3; R11-to-GND unpopulated. Default enabled in this
 schematic; changing R10 to R11 selects shutdown. No host PA control connected.
- ZTS6216 microphone connects analog output through C2 to MIC1P, powered from
 ADCVREF/VMIC. Do not call this a verified digital microphone merely because the
 manual's introduction uses that phrase.
- Speaker differential amplifier outputs go to FPC1; do not treat an output as GND.

The manual is V1.0,2025.10. ES8311 datasheet pin table confirms MCLK and DSDIN inputs,
ASDOUT output, SCLK/LRCK bidirectional (slave/master dependent). Its I2C section
specifies0x18/0x19 by CE and pointer-write/repeated-START register reads. Local
Hi3372/NuttX and HS-FBB headers identify FD/FE/FF as ID1/ID2/version. HS-FBB's
separate `ES8311_CHIP_ID=0x21D` macro does not match the actual FD/FE bytes and is
not used to reject/rename the measured83/11 response.

These published circuits have not been physically matched to every component
on the user's module. J-Link reports target3.300V; this is its target reference,
not a measurement of module VIN, codec rail, pull-up voltage or speaker power.

## Actual mux conflict and isolation boundary

AP1 reads on both boards before testing: GPIO07/09/10/11/12 mux0;15/16 mux1,
17/18 mux1. g_hso_uart read1; debug/AT0. Driver source and installed ELF show HSO
selects UART1 via NV3003/fallback1. Thus GPIO15/16 are currently UART1, not I2C1.

The identity script requires GPIO direction input and no GPIO hardware/IRQ owner,
then temporarily switches only15/16 mux to GPIO and drives I2C low by output-enable;
high means released input. It does not run uapi_i2c or configure codec playback.
At every completed run both mux values restore1 and GPIO directions restore FF.
No I2S clocks, codec reset/config write, PA enable, flash or target reset is used.
The register pointer changes for reads, which is an explicit bus operation.

This is not a persistent fix: future I2C/I2S firmware must give15/16 exclusive
ownership, stop/re-route HSO and check startup/boot stages. Do not run I2C while
UART1 owns the pins. Ordinary digital PCM currently uses UART0 for observation;
its wireless acceptance remains separate from external module bring-up.

## Evidence, commands and limits

Root `artifacts/ws63-audio/peripheral-inventory-20261103-r1/`:
- USB/process inventories, original pinmux/GPIO read logs, installed-log-uart-init.asm.
- vendor-page.html, vendor-downloads.json, four original PDFs/text extracts.
- i2c301-r1.gpio.log and i2c305-r1.gpio.log: ACK/register/restore observations.
- map301/map305 spare and MCLK/DIN captures: all32channels static; software
 readback confirms GPIO high/low on MCLK/DIN. One additional301 GPIO10/11 trial
 also saw no edges and restored input; these bidirectional pins are deliberately
 excluded from the formal generic pulse allowlist. Later00=1F read is consistent
 with codec reset/slave state; no generic assumption about bidirectional pins.
- map301-timing-r1: analyzer readback1MHz,RLEfalse; start606392.129566,
 end606412.131364 monotonicseconds, DUT launched606392.199248. Sampling overlap
 was verified. Lack of edges is now explained by user-confirmed absent probes.

Reproduction with formal tools (successful repeat):

```sh
python3 tools/ws63_audio/peripheral/run.py peripheral-identity-301-20261103-r2 \
  --serial 23121301 --operation i2c \
  --capture-binary artifacts/ws63-audio/peripheral-inventory-20261103-r1/dslogic_capture
python3 tools/ws63_audio/peripheral/inspect_capture.py \
  artifacts/ws63-audio/peripheral-identity-301-20261103-r2/capture.raw
```

Use a NEW directory name on another run. This existing r2 directory has run.json,
dut.log, capture.log/raw and offline capture-inspection.json. Both process exits0;
FD/FE/FF/00=83/11/01/1F repeated, both pin mux/direction restored. Capture contains
20,000,768 samples per channel at configured1MHz, all32channels have zero edges.
No attached-probe validation is claimed. Analyzer is DSLogic U3Pro32 (USB6.3,
2a0e:002c); USB2.5/2a0e:002b is DSCope U3P100, not a second logic analyzer.

The C helper builds with -Wall -Wextra -Werror. Two offline tests check actual
cross-channel64-bit layout, bit order, pulse crossing a word boundary and
truncated/empty rejection. These tests are not hardware audio acceptance.

Installed PCM firmware was unchanged: G305 wrong-key image SHA256
`6b77dae6f56ca0acaab75da10a689dfc2ca8100f7e84ad16b5a70923faa5d345`, T301 image
`509713787ab61dbbe3b23582b382d21f1f6b6722eb201059ee6be1ce90d4cf3b` (prior
campaign provenance, not reread full Flash this round). New fault-retirement
candidate from de10bbcdd is still unflashed at this milestone.

Next: preserve current PCM baseline, test candidate fault retirement; integrate
exclusive peripheral pin ownership in a separate build before I2C1/I2S smoke.
MCLK/BCLK/LRCK frequency/format, local low-volume playback, capture, speaker/load,
physical voltage checks and probe channel mapping remain unverified. Peripheral
work does not relax PCM callback/content/latency/security/recovery/long-test gates.
