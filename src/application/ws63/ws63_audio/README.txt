WS63 PCM audio component — incomplete integration candidate
===========================================================

Public API: include/ws63_audio.h; private backend: ws63_audio_backend.h.
Portable core: lifecycle, PCM capability/configuration, bounded ownership,
fragment assembly and digital sink/clock models. Native adapter: pinned WS63
IOB RX ownership and LLCP termination repairs. platform/ws63_platform.c still
advertises no verified backend capabilities; normal requests are UNSUPPORTED.
This is not a production PCM release, normal ISO proof or T/XS30022 certification.

Maintained scope, stage results and open gates: docs/ws63_audio/implementation-status.txt.
Native ABI and original evidence: docs/ws63_audio/native-iob-abi.txt.
Tool usage/dependencies/hardware side effects: tools/ws63_audio/README.txt.
Raw evidence/source snapshots/firmware/logs: ignored artifacts/ws63-audio/.

From repository root:
  python3 tools/ws63_audio/test_host.py NEW_RUN --sanitize
  python3 tools/ws63_audio/build_audio.py NEW_BUILD
  python3 tools/ws63_audio/build_audio.py NEW_DIAGNOSTIC_BUILD --repair-probe
The build tools never flash. SDK integration is a separate source milestone.
Host tests do not prove radio negotiation, encryption or hardware acceptance.
Repair-probe builds preserve r40 source and use experimental anchors/IB payloads;
only the new native queue delivers application callbacks. Test records <=640B.

All code here is a new local implementation against local standards and the
pinned library/ROM ABI. No complete OpenHarmony or Hi3322 runtime was copied.
