#!/usr/bin/env bash
# Run from repository root. No SDK, device, or captured records.
set -euo pipefail
p=tools/ws63_audio/hi3372_peer
w=src/application/ws63/ws63_audio
q=$(mktemp -d "${TMPDIR:-/tmp}/phase-host.XXXXXXXX")
trap 'rm -rf -- "$q"' EXIT
export TMPDIR="$q"
ulimit -c 0
: >"$q/soc_osal.h" # only fixture declarations are visible
${CC:-clang} -std=gnu11 -Wall -Wextra -Werror -ffunction-sections -Wl,--gc-sections \
    -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all \
    -I"$q" -I"$p" -I"$p/sdu" -I"$w/core" -I"$w/include" \
    "$p/test_peer_first_phase.c" "$w/core/audio_pcm.c" -o "$q/phase"
ASAN_OPTIONS=detect_leaks=0 "$q/phase"
