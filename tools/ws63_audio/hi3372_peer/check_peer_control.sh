#!/usr/bin/env bash
# Offline, real 0614/0605 publisher with a simulated SDK and separate CM replay.
set -euo pipefail
cd "$(dirname "$0")/../../.."
out=${1:?supply a new output directory}
mkdir "$out"
p=tools/ws63_audio/hi3372_peer
h=../hi3372/headset/include
m=../hi3372/microphone/include/middleware/services/bts/sle
w=src/application/ws63/ws63_audio
flags=(-std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined
    -I"$h" -I"$h/osal" -I"$h/middleware/services/bts/sle" -I"$m" -I"$w/core" -I"$w/include")
export ASAN_OPTIONS=${ASAN_OPTIONS:-detect_leaks=0}
"${CC:-clang}" "${flags[@]}" "$p/test_peer_source_identity.c" -o "$out/source"
"$out/source"
flags+=(-DHI3372_PEER_CONTROL "$w/core/audio_service_wire.c" "$w/core/audio_pcm.c")
"${CC:-clang}" "${flags[@]}" "$p/test_peer_source_identity.c" -o "$out/control"
"$out/control"
"${CC:-clang}" "${flags[@]}" -DHI3372_DISCOVER_SERVICES "$p/test_peer_services.c" \
    "$p/peer_connect.c" "$w/core/audio_device_info.c" -o "$out/services"
for scenario in {a..n}; do
    "$out/services" "$scenario" > "$out/$scenario.bin"
    test "$(wc -c < "$out/$scenario.bin")" -eq 144
done
echo '14 CM scenarios passed'
