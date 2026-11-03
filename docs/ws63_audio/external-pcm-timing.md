# External digital PCM timing: mapping and implementation contract

2026-11-04. Active M0–M5 measurement work package; 320B/10ms,60ms receive buffer,
normal SSAP/ISO, standard PCM and full acceptance requirements are unchanged.
The first milestone established probe mapping. A firmware measurement candidate
is now implemented and host/SDK tested below; **external PCM results remain pending**. Endpoint is digital sink consume,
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

## Remaining firmware and analysis work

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


## Measurement candidate implementation (base f01af69ee, not yet flashed)

`--pcm-gpio-trace` explicitly selects one3000ms320B/10ms session, with or without
normal security. It rejects reuse/recovery/reconfiguration/wrong-key/fault fixtures
and mismatched capture manifests before creating a run. Default firmware has no
GPIO trace object or marker. Installed mapping-test firmware remains1f7ae96f6.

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
