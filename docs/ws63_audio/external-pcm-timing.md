# External digital PCM timing: mapping and implementation contract

2026-11-04. Active M0–M5 measurement work package; 320B/10ms,60ms receive buffer,
normal SSAP/ISO, standard PCM and full acceptance requirements are unchanged.
The first milestone established probe mapping. A firmware measurement candidate
is implemented and host/SDK tested below; the first sparse two-board external
PCM result is recorded below. M5 timing acceptance remains incomplete. Endpoint is digital sink consume,
not ES8311 DAC, I2S arrival, analog output or audible sound.

## Wiring evidence and electrical scope

|Probe|Board|GPIO|Evidence|
|---|---|---|---|
|CH24|ordinary WS63, J-Link23121305|08|isolated three-pulse trial|
|CH25|audio-module WS63, J-Link23121301|08|isolated three-pulse trial|
|Probe GND|both WS63 grounds|GND|user explicitly confirmed this turn; not a continuity-meter measurement|

The prior unconnected-analyzer state is superseded, not erased from historical
records. Audio module identity remains the earlier independent I2C0x18/83:11
result. Shared USB alone was not accepted as evidence of probe grounding.

GPIO08 is not universally free: uart_porting.c assigns mux2 to UART2 RX;
hal_adc_v154.c maps an ADC channel to GPIO08; HCC SPI uses it as handshake and
tiot_board_uart_port_config.h includes it in its UART pin set. Installed PCM has
no endpoint GPIO08 instrumentation. Read-only AP1 preflight on each board found
mux0, direction0xff (input), software-control0 and IRQ-enable0. GPIO bank1 data
was0x18 on305 and0x0c on301 (GPIO08 low). The pulse script rechecks all conditions
before driving, writes bit0 SET/CLEAR only and restores input direction0xff;
mux remains0. This is proof for these idle trials, not an ownership lease for
future firmware or all SDK applications. No UART2/ADC/HCC use may share a future
measurement lease. SWD13/14, debug04 and audio-module pins are not touched.

Board V03 schematic routes VDDIO to3V3; each J-Link reports VTarget3.300V. This is
nominal compatibility, not a GPIO waveform amplitude or rail-integrity measurement.
The [manufacturer product specification](https://www.dreamsourcelab.com/shop/logic-analyzer/dslogic-u3pro32/)
lists operation range-0.9..6V, adjustable threshold0..5V and3.3V logic support.
Capture uses1.5V threshold. Its [datasheet](https://www.dreamsourcelab.com/doc/DSLogic_U3Pro32_Datasheet.pdf)
states acquisition accuracy ±sample interval; at1MHz each edge has stated±1us
acquisition accuracy, a conservative two-edge interval term±2us. This alone is
NOT calibrated absolute timebase accuracy or the complete PCM error bound.
Do not confuse protected input range with normal operating range.

## Actual isolated mapping result

No running hardware campaign/flash/analyzer process was found before use. The
completed fresh-pair campaigns had retired their media. An SDK build was allowed
to finish without intervention; mapping used installed1f7ae96f6 firmware, not the
unflashed parent-observation candidate. Neither board was reset, halted or flashed.

Artifacts under artifacts/ws63-audio/:
- gpio08-preflight-20261104-r1/: both OpenOCD read logs.
- gpio08-map-305-20261104-r1/: capture.raw, capture.log, dut.log, run.json,
  capture-inspection.json, mapping.json. Only CH24 toggles;110ms requested highs
  measured111339,112266,111854us. Inter-pulse lows71153,72206us.
- gpio08-map-301-20261104-r1/: same artifacts. Only CH25 toggles; highs112403,
  111314,111482us, lows71141,72225us.

Each capture contains20,000,768 samples/channel at1MHz,32 channels, non-RLE,
80,003,072 raw bytes. Both tool process exits0; acquisition encloses target
operation; exactly6edges on selected channel and0 on every other channel.
GPIO input restoration and unchanged mux are in DUT logs. Host/OpenOCD sleep and
USB command latency explain why requested pulse widths are not exact timing
calibration. These large signatures identify pins only.

Independent evidence package:artifacts/ws63-audio/gpio08-mapping-evidence-20261104-r1
retains tool/document snapshots, read-only preflight script, three-test result and
26/26 SHA-256 verification (including both raw waveforms). Mapping output has
all nine checks true per board; full_acceptance remains false.

Formal tools: tools/ws63_audio/peripheral/{run.py,gpio_identify.tcl,
dslogic_capture.c,inspect_capture.py,test_capture.py}; README gives dependencies.
Use fresh output names, exclusive idle devices and the existing authorization:

```sh
python3 tools/ws63_audio/peripheral/run.py UNIQUE_NAME --serial 23121305 \
  --operation gpio --pins gpio08 \
  --capture-binary artifacts/ws63-audio/peripheral-inventory-20261103-r1/dslogic_capture
python3 tools/ws63_audio/peripheral/inspect_capture.py \
  artifacts/ws63-audio/UNIQUE_NAME/capture.raw --gpio08-run artifacts/ws63-audio/UNIQUE_NAME
python3 -m unittest discover -s tools/ws63_audio/peripheral -p 'test_*.py'
```

Repeat with23121301 in a separate new directory; never drive both to infer mapping.
The three offline tests include waveform-layout verification and multiple negative
mapping cases. They do not constitute PCM or analog-audio hardware acceptance.

## Original measurement work package (implementation status follows)

1. Add an explicit default-off measurement build with a task-owned GPIO08 lease.
   Recheck mux/direction/IRQ, reject conflicts, retain original state and restore
   only after producer/consumer callbacks and pending marker operations quiesce.
   No generic pin reconfiguration in normal firmware, no change to audio clocks,
   radio slots, credit, buffer depth or PCM payload. Do not run OpenOCD marker
   commands during PCM; markers must originate in the firmware task path.
2. At selected frame generation completion, retain generation/frame identity and
   bounded before/write/after local timestamps around the GPIO edge. Record submit
   entry/return and result separately; failed submission remains failed, even if
   the generation edge already occurred. Map local ticket to the **actual native
   SDU sequence** used in programming; do not assume producer index equals SDU
   sequence. Existing native programmed-counter/ticket path must be audited first.
3. On RX, retain the formal callback identity/time and validation result. On actual
   valid digital sink consumption of that same SDU, emit the endpoint edge and
   retain due/actual time. Missing-frame zero fill, bad content, stale generation,
   late drop and cancellation get explicit records without successful-consume
   markers. This work stays in task context; ISR only supplies bounded existing
   metadata where necessary, never executes endpoint logic or logs per frame.
4. Use a fixed-capacity trace pool and sparse, deterministic selected frames.
   Key records by agreed session identity/local generation mapping, direction,
   extended SDU sequence (including wrap context), stage and local ticket. A local
   generation number alone is not guaranteed identical after asymmetric restart.
   Establish the peer-session mapping from the real accepted channel transaction.
   Exhaustion, collision or missing identity invalidates that sample; do not
   overwrite records or silently pair neighboring pulses.
5. The one-pin event encoding must be independently decodable or carry a complete
   edge-ordinal ledger plus an unambiguous capture/session synchronization pattern.
   Offline verifier must prove no missing/extra edges and bind every accepted edge
   to its retained identity; only then join TX-generation and RX-consumption by
   session+SDU, NEVER by pulse proximity. Simultaneous local TX/RX marker requests,
   minimum edge separation, preemption, wrap and dropped trace records need tests.
   Protocol/encoding choice is pending implementation, not a claimed capability.
6. Acquire both pins with the same analyzer/timebase; report G->T and T->G
   separately. Cross-check external intervals against fitted local TCXO-to-radio
   mappings and their drift/residuals. Never subtract raw unsynchronized clocks.
   Record generation, submission, formal RX and actual consume timestamps, plus
   MMIO marker brackets, preemption widening and instrument sample uncertainty.
   Characterize timebase error and probe/channel skew; unspecified terms cannot
   silently become zero. Give an interval/error upper bound per accepted sample;
   reject ambiguous samples rather than claim a100ms result from nominal timing.
7. Preserve capture configuration/readback, raw waveform, logs, exact ELF/map/bin
   hashes, source commit, observer version, selected-frame counts and excluded
   samples/reasons. Test both directions/role mappings, missed frames, zero fill,
   stop/restart, gaps, slow consumers and timing drift. Keep identity verification,
   firmware models, two-board measurement and full M5 acceptance separate.

Immediate priority remains stable secure PCM and safe resource/recovery semantics.
This measurement work is necessary for the100ms criterion but does not waive
99.9% delivery, hour/day tests, start/stop/fault loops, ordinary SLE or security.


## Measurement candidate implementation (source bf567f0f; build base f01af69ee)

`--pcm-gpio-trace` explicitly selects one3000ms320B/10ms session, with or without
normal security. It rejects reuse/recovery/reconfiguration/wrong-key/fault fixtures
and mismatched capture manifests before creating a run. Default firmware has no
GPIO trace object or marker. The earlier mapping trial used1f7ae96f6; the
measurement hardware trials below use the new explicitly selected candidates.

platform/ws63_pcm_gpio.[ch] owns one task-scoped boot lease,8TX slots/8RX slots
(frame32,64,...256) and20 edge slots. OPEN records actual accepted first_id/instant
and local parent/transaction epoch. START records node/session/stream generation,
requires GPIO08 mux0/input/software/IRQ-off/low, then emits a start edge. Subsequent
selected generation/valid-consume edges toggle GPIO08; end restores low/input.
Every emitted edge has an ordinal,kind,frame,level and before/after TCXO bracket.
Concurrent wrong-task/ISR callers cannot toggle. A pin conflict fails the trial
and does not overwrite another owner's mux/direction. Capacity or chronology
faults invalidate the measurement; a still-owned pin is released even when a
fault prevents recording its last cleanup transition. No heap or PCM buffer held.

Endpoint generation is bracketed around actual audio_pcm_generate; the edge is
immediately after successful generation. Nominal source origin remains separate.
Submit is recorded before/after audio_submit, with actual public ticket/result.
The service task's actual ws63_native_tx_take result joins ticket to programmed
wire_counter/raw_valid. Native retirement remains UNCONFIRMED, NOT air success.
The formal validated RX callback records sequence/time; the validated digital
consume callback records its operation bracket and edge. Zero-fill and bad PCM
produce no successful-consume markers. All marker and report calls are task-only.
Native ISR ABI/SDU bytes are unchanged; no new native ISR trace callback is added.

For this single-PDU row, audio_periodic.c sets public sequence to the low16bits of
counter/fragments, fragments=1. It is not assumed equal to source frame index.
Offline joining requires same captured session/actual accepted channel id+instant,
actual TX counter low16 == peer formal RX sequence, matching deterministic content
frame, valid consume and no reused identity. Local generation numbers are retained
per node; equality of local counters is not used to prove a shared session.
This short fixture does not certify arbitrary generation/sequence-wrap recovery.

The fixed ledger accounts for ALL GPIO edges, including start/cleanup. The reader
rejects missing/extra/orphan edges, wrong levels, duplicate identity, too-close
edges, malformed records and inconsistent local-time/edge relations. It fits a
feasible affine mapping separately for each node using only that board's brackets
and the common analyzer samples. It does NOT pair neighboring pulses across pins.

For an accepted pair, let E be external consume-edge minus generation-edge.
Each operation-to-edge delay is bounded by its operation/write timestamps and
local timestamp quantization, converted by the feasible local scale interval.
Nominal operation latency interval is E + generation-delay - consume-delay, with
an additional conservative2sample uncertainty. No direct subtraction of separate
board clocks is performed. The report includes local generation, submit, formal
RX and consumption times, clock-scale ppm intervals and per-sample exclusions.
Absolute analyzer timebase error, pad propagation and interchannel skew are still
uncharacterized, so `latency_100ms_acceptance=false` and `full_acceptance=false`.
Finite affine consistency is not proof of a universal clock drift/error bound.
Timestamp calls add task work even on unselected frames; measure against the
unchanged baseline rather than assume zero instrumentation perturbation.

Reports are bounded and emitted at endpoint report time, not on each live frame.
A fault report first seals/releases the marker lease and preserves failure; a
faulted trace cannot yield successful timing. Endpoint/radio recovery remains
separately gated; this fixture does not reopen it or change STOP ownership.

Validation at this implementation milestone:
- host-gpio-trace-20261104-r2:133/133 ASan+UBSan groups PASS. Actual endpoint hooks
  plus real platform model cover task/ISR refusal, pin conflicts/restoration,
  selected ticket/counter joins, wrong sequence, rejected submission, duplicate
  completion, zero/bad consume exclusion and bounded storage.
-71 existing profile/control/security tool tests PASS;7 peripheral/timing tests
  PASS. Negative waveform/identity/clock/manifest cases do not become success.
- build-gpio-trace-node1-20261104-r2 and node2-r1 SDK/link audits PASS.
  Signed node1:997bfcaab540d1433a5ff4ec62ec0e4ddaf518362c19fcbb5f928487f089386a
  Signed node2:026374cf7808a79504fd781ef7c256402c8667884020fe05e656198a1b97aa69
- build-gpio-default-node1-20261104-r1 default plaintext SDK PASS; marker absent.
- stack-gpio-trace-20261104-r1:component SRAM84448B/writable84434B (+1392B),
  non-SRAM code/RO135455B, selected OPEN2480B unchanged. Trace entry frames16..80B;
  not a measured full task peak, dynamic/vendor/EM budget or hardware PCM result.

Build with the existing fresh-pair command in fresh-pairing.txt plus
`--pcm-gpio-trace`; choose unused artifact names. Formal capture tool
peripheral/capture_pcm.py starts60s DSLogic acquisition before delegating the
normal45s two-board nRESET campaign; it never flashes and never retries a FAIL.
peripheral/pcm_timing.py re-analyzes real control/callback evidence into a separate
file before accepting sample joins; original FAIL remains unchanged. See the
peripheral README for complete commands and dependencies. Raw capture and
candidate files remain artifacts; mapping verification alone still is not latency.

Implementation evidence: artifacts/ws63-audio/gpio-trace-implementation-evidence-20261104-r1/
contains frozen tool/source snapshots, build integrity checks and test outputs;
index verification matched305/305 files. This records pre-hardware validation;
subsequent captures and results must be recorded separately.


## First external PCM hardware trial — 2026-11-04

Source bf567f0f; builds were made before that commit, with dirty base f01af69ee.
The original manifests retain that provenance. Implementation evidence
commit-receipt.json verifies390 corresponding source snapshot files against the
committed tree; it does not rewrite build provenance. Both authorized application
flashes succeeded, with the exact signed hashes above:
flash-gpio-trace-305-20261104-r1 and flash-gpio-trace-301-20261104-r1.
Node1/G/client=23121305/CH24; node2/T/server=23121301/CH25.

Evidence directories under artifacts/ws63-audio/:
- control-gpio-pcm-20261104-r1: original UART, reset, campaign and control-result.
- gpio-pcm-capture-20261104-r1: capture.raw/log, run.json, campaign-driver.log,
  timing.json and separately re-evaluated timing-enclosed.json/control report.

The analyzer acquired60,000,256 samples/channel at nominal1MHz,32channels,
non-RLE,240,001,024bytes, capture exit0. Capture start617079698494us precedes
campaign start617079712517us; campaign end617125969259us precedes capture
end617139700035us (host monotonic times, NOT DUT latency clocks).
The original45s campaign completed with exit1/overall FAIL; no automatic retry.
Both nodes report the same accepted channel id1/instant26500, one boot/session,
18 physical edges matching18 task ledger entries, fault0 and restored input1.
The selected8 frames32..256 in each direction have actual native counter matches,
formal valid RX and actual valid digital consumption; none of these16 is excluded.
No claim is made about unselected frames from sparse GPIO samples.

|Direction|Valid matched samples|GPIO interval, nominal ms|Conservative operation bracket, nominal ms|
|---|---:|---:|---:|
|305 G ->301 T|8|68.654..69.661|68.626..69.701|
|301 T ->305 G|8|72.533..73.384|72.510..73.434|

The last column is the min lower/max upper bound across measured samples, using
local operation/MMIO brackets and conservative±2sample acquisition error. It is
NOT a calibrated absolute error bound. Generation-marker delay upper bounds are
52us/54us for source G/T; consume-marker delay upper bounds47us/39us for sinkT/G.
Preemption/operation work is included conservatively by each stored bracket;
these sparse observed maxima are not a universal interrupt-latency guarantee.

Clock fits over the short marker interval give analyzer-us/local-TCXO-us scale:
G0.9999836725..0.9999892967 (-16.328..-10.703ppm relative to nominal analyzer),
T0.9999708058..0.9999796123 (-29.195..-20.387ppm). This independently avoids
subtracting unsynchronized board clocks. Absolute analyzer frequency error,
physical pad propagation and channel skew remain uncharacterized. The existing
radio CLOCK_REFERENCE records are earlier/different samples and have no paired
TCXO/MMIO anchor here; they are NOT sufficient to verify the entire TCXO-to-radio
mapping. Matched live radio-reference/time bracketing and longer drift validation
remain outstanding. Both latency_100ms_acceptance and full_acceptance stay false.

Formal PCM counts (G/T respectively):submitted300/304, received299/300,
consumed293/297; bad0/0, duplicate0/0, zero0/0, reordered0/0, overflow0/0.
G native received304: service stopped4, public STOPPING rejected1, accepted299;
accepted299=consumed293+cancel-after6. T accepted300=consumed297+cancel-after3.
Cancellation/STOPPING loss is not successful delivery or successful consumption.
Native RX errors0/0; native TX returned/collected300/304, free2 each, queued/
inflight/DONE0. Public TX completion remains UNCONFIRMED (legacy tx_error300/304,
sent0/0), despite independently verified peer PCM. Public TX/RX used0/0 each;
cleanup/ownership/callback gates pass. Host stack peak2968/8192 on both nodes,
overflow0; not coverage of every security/exception path.

Fresh-pair evidence confirms parent auth1/encryption1/protection3840 after initial
0/0; selected SM timers created/deleted/freed4 each, pending0, timeout not exercised.
The older generic pcm_session scope string still says plaintext, but BOOT declares
required-experimental security and fresh-pair records establish the actual parent
state; do not infer plaintext from that legacy report label or full encrypted PCM
acceptance from parent state alone. Existing secure wire/MIC acceptance gate is
still incomplete. Original false checks on both boards:initial_parent_timeout_observed,
pcm_tx_success,configured_radio_profile,secure_pcm_acceptance_implemented. They
remain in the raw result; this measurement does not alter any acceptance gate.

Offline verifier additionally checks that the completed capture encloses the
selected campaign, rejecting wrong paths/names, failed captures and out-of-window
runs.8 peripheral tests PASS; reanalysis of this original capture retains8+8
matched samples and the original global FAIL. No hardware rerun is needed for
this evidence-only strengthening. Normal source/credit/window/buffer/PCM are unchanged.


## Role-exchanged hardware trial

The same two binaries were swapped without source/radio/PCM changes:
flash-gpio-trace-301-20261104-r2 installs node1/G/client on301/CH25;
flash-gpio-trace-305-20261104-r2 installs node2/T/server on305/CH24.
Both flash/reset exits0. Fixed physical probe mapping remains unchanged.
Capture/campaign directories are gpio-pcm-capture-20261104-r2 and
control-gpio-pcm-20261104-r2; timing-enclosed.json is the independent waveform/
identity reanalysis, with a separate original-control reanalysis. Acquisition is
again60s/1MHz/32channels; both18-edge ledgers, session id1/instant26580, clean
trace lease restoration and selected campaign enclosure verify. All8+8 selected
same-frame chains match; no selected sample is excluded. Original global FAIL
and the same four failed checks above remain unchanged.

|Direction|Valid matched samples|GPIO interval, nominal ms|Conservative operation bracket, nominal ms|
|---|---:|---:|---:|
|301 G ->305 T|8|69.396..70.162|69.370..70.215|
|305 T ->301 G|8|72.045..73.557|72.011..73.601|

Sample timing statistics (nominal GPIO interval, microseconds):

|Trial/direction|Mean|Max-minus-min|Population standard deviation|
|---|---:|---:|---:|
|r1 G->T|69129.00|1007|338.88|
|r1 T->G|72950.75|851|273.76|
|r2 G->T|69878.50|766|260.25|
|r2 T->G|72417.75|1512|445.87|

Only8 sparse samples per direction/trial: these spreads are not an all-frame
jitter bound or statistical long-run guarantee. Both trials show a direction
asymmetry after swapping physical boards, but they do not identify its cause.
In r2 the generation-marker upper bracket reaches237us (G frame224), versus48us
for T; generation-completion to submit is30..217us(G),25..33us(T). The expanded
bracket retains possible preemption/work; do not discard it as an outlier.
FormalRX-to-consume for selected frames spans60064..60188us
at T and59893..61231us at G. In r1 these ranges were59757..60453us(T),
59755..60411us(G), with generation-to-submit27..32us(G),27..41us(T).

The r2 external/local scale intervals follow physical boards consistently:
node1/3010.9999721003..0.9999775448, node2/3050.9999805717..0.9999906234.
This is another finite-fit observation, NOT proof of physical oscillator accuracy,
calibration of radio time or a universal drift model. The unmeasured pad/timebase/
skew terms remain open in both trials; no100ms/M5 acceptance is declared.

Actual r2 G/T counts:submitted300/305, formal received300/300, valid consumed294/297;
bad/duplicate/zero/reordered/overflow0 each. G nativequeued305 splits into
service-stopped4, publicSTOPPING-rejected1, accepted300; accepted=294consumed+6cancelled.
T accepted300=297consumed+3cancelled. Native credit returned/collected300/305,
free2 per board; queued/inflight/DONE0; public TX/RX pools0. All reported TX
outcomes remain UNCONFIRMED. Host stack peak3252/8192(G) and2968/8192(T), nooverflow.
Fresh parent auth/encryption and selected SM timer retirement pass as in r1.

A real anomaly remains:301/G nativeRX errors1, first/or0x8081, event8/scheduled8,
row n9, rx timestamp invalid; existing masked counter1. All other nativeRX errors
are0 this trial. This is preserved in RX_ERROR_ROW and ownership records, not
renamed CRC/MIC, erased by averaging or claimed explained by the GPIO code.
It precedes the selected sparse frames but does not prove no effect on unselected
traffic. Startup/empty-event/error classification still requires investigation.

Evidence package:artifacts/ws63-audio/gpio-pcm-hardware-evidence-20261104-r1
retains both captures, raw UART, exact candidate/flash manifests, current tool
snapshots and replay checks via a SHA-256 index. Reproduce using the unchanged
capture command recorded in each run.json (requires authorized resets) or run
pcm_timing.py on the retained artifacts with a NEW output path (read-only).
Use verify_evidence.py index on its index.json for file integrity only.

Remaining: full live TCXO/radio/external cross-calibration and physical error
bounds, longer/sustained and fault/stop/restart/slow-consumer timing coverage,
ordinary SLE/security acceptance, existing raw RX/TX unknowns and all original
M0-M5 delivery/latency/resource/recovery/hour/day gates. This milestone verifies
32 actual sparse generation-to-valid-consume pairs across two role mappings,
not the entire digital PCM goal and not I2S/ES8311/speaker output.
