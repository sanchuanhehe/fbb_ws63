WS63 PCM audio component — incomplete integration candidate
===========================================================

Applications use include/ws63_audio.h. The Host owns the private backend,
initialization and worker. The service-channel build with secure PCM enforces
security admission and supplies two TX credits. Builds without that backend
reject normal requests under the required security policy. Hardware acceptance,
interoperability and T/XS 30022 certification remain open.

See examples/pcm_terminal/README.md for a public-header-only PCM application
and its host regression. The firmware entry keeps its existing endpoint.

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
