#!/usr/bin/env bash
# Run the actual owner and its v2 decoder offline. All Controller replies are simulated.
set -euo pipefail
cd "$(dirname "$0")/../../.."
p=tools/ws63_audio/hi3372_peer
h=../hi3372/headset/include
m=../hi3372/microphone/include/middleware/services/bts/sle
c=src/application/ws63/ws63_audio
out=${1:?supply a new output directory}
mkdir "$out"
common=(-std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined
  -DHI3372_STOCK_ACB_OFFSET -DHI3372_STOCK_ACB_OFFSET_PHASE_CONTROL
  -DHI3372_STOCK_PEER_SCHEDULE -DHI3372_STOCK_PEER_GFSK_2M -DHI3372_NATIVE_LABEL_CONTROL
  -DHI3372_NATIVE_FIXED_GROUP -DHI3372_NATIVE_OPEN_CONTROL -DHI3372_TRACE_MEMBER_HCI
  -I"$h" -I"$h/osal" -I"$m" -I"$c/core" -I"$c/include" -I"$p/sdu" "$p/test_peer_iso_controller.c")
"${CC:-clang}" "${common[@]}" -DHI3372_NATIVE_HOST_SDU -DHI3372_PEER_CONTROL "$p/sdu/pcm_path.c" -o "$out/paths"
"${CC:-clang}" "${common[@]}" -o "$out/member"
export ASAN_OPTIONS=${ASAN_OPTIONS:-detect_leaks=0}
for variant in paths member; do
    for scenario in ok missing-ingress foreign keep-row label-rejected label-timeout label-foreign label-missing-parameters; do
        "$out/$variant" "member-$scenario"
        echo "$variant member-$scenario PASS"
    done
done
for s in ok api-reject status-reject wrong-handle missing anonymous duplicate late bad-wire drop-remove wrong-dir \
    down-before down-after-rx down-after-tx down-bad-status down-old-id down-bad-completion \
    down-stale down-reused down-delayed down-live-row down-on-setup; do
    "$out/paths" "path-$s" > "$out/$s.bin"
    rc=0
    python3 "$p/host_path_evidence.py" "$out/$s.bin" > "$out/$s.json" || rc=$?
    case "$s" in
        ok|down-after-tx) test "$rc" = 0 ;;
        *) test "$rc" = 1 && test -s "$out/$s.json" || exit 1 ;;
    esac
    echo "path-$s PASS"
done
