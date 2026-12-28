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
clock_flags=(-DHI3372_MEMBER_CLOCK -I"$h/../middleware/chips/socmn2/include/shared"
    -I"$h/../drivers/chips/socmn2/include/shared")
export ASAN_OPTIONS=${ASAN_OPTIONS:-detect_leaks=0}
"${CC:-clang}" "${flags[@]}" "$p/test_peer_install_check.c" -o "$out/install-check"
"$out/install-check"
"${CC:-clang}" "${flags[@]}" "${clock_flags[@]}" "$p/test_peer_install_check.c" -o "$out/member-check"
"$out/member-check"
"${CC:-clang}" "${flags[@]}" "${clock_flags[@]}" -DHI3372_CHECK_GROUP_INSTALL \
    -DHI3372_MEDIA_RESTART -DHI3372_RESTART_QUEUE "$p/test_peer_install_check.c" -o "$out/restart-queue"
"$out/restart-queue"
"${CC:-clang}" "${flags[@]}" "${clock_flags[@]}" -DHI3372_CHECK_GROUP_INSTALL \
    -DHI3372_MEDIA_RESTART -DHI3372_RESTART_QUEUE -DHI3372_RESTART_SLOTS \
    "$p/test_peer_install_check.c" -o "$out/restart-slots"
"$out/restart-slots"
"${CC:-clang}" "${flags[@]}" "${clock_flags[@]}" -DHI3372_PEER_CONTROL -DHI3372_CHECK_GROUP_INSTALL \
    -DHI3372_MEMBER_HISTORY -DHI3372_MEMBER_QUEUE -DHI3372_MEMBER_AUTH -DHI3372_CCM_SELECTOR \
    "$p/test_ccm_selector.c" -o "$out/ccm-check"
"$out/ccm-check"
"${CC:-clang}" "${flags[@]}" "${clock_flags[@]}" -DHI3372_PEER_CONTROL -DHI3372_CHECK_GROUP_INSTALL \
    -DHI3372_MEMBER_HISTORY -DHI3372_MEMBER_QUEUE -DHI3372_MEMBER_AUTH -DHI3372_CCM_SELECTOR \
    -DHI3372_MEMBER_EVENTS "$p/test_ccm_selector.c" -o "$out/early-check"
"$out/early-check"
"${CC:-clang}" "${flags[@]}" "$p/test_member_events.c" -o "$out/member-events"
"$out/member-events"
"${CC:-clang}" "${flags[@]}" "$p/test_peer_source_identity.c" -o "$out/source"
"$out/source"
flags+=(-DHI3372_PEER_CONTROL "$w/core/audio_service_wire.c" "$w/core/audio_pcm.c"
    "$w/core/audio_service_peer.c" "$w/core/audio_service_config.c")
"${CC:-clang}" "${flags[@]}" "$p/test_peer_source_identity.c" -o "$out/control"
"$out/control"
"${CC:-clang}" "${flags[@]}" -DHI3372_NATIVE_MEDIA "$p/test_peer_source_identity.c" -o "$out/control-media"
"$out/control-media"
"${CC:-clang}" "${flags[@]}" "${clock_flags[@]}" -DHI3372_NATIVE_MEDIA "$p/test_peer_source_identity.c" -o "$out/control-clock"
"$out/control-clock"
restart_flags=(-DHI3372_NATIVE_MEDIA -DHI3372_MEDIA_RESTART)
for mode in app clock; do
    extra=()
    if [[ $mode == clock ]]; then extra=("${clock_flags[@]}"); fi
    "${CC:-clang}" "${flags[@]}" "${extra[@]}" "${restart_flags[@]}" \
        "$p/test_peer_source_identity.c" -o "$out/control-restart-$mode"
    "$out/control-restart-$mode"
done
# This target exercises RX and the AS owner. It has no native TX backend.
"${CC:-clang}" "${flags[@]}" "${restart_flags[@]}" -I"$p/sdu" -ffunction-sections -Wl,--gc-sections \
    "$w/core/audio_service_owner.c" "$p/sdu/test_pcm_sdu.c" "$p/sdu/pcm_sdu.c" \
    "$p/sdu/pcm_media.c" "$p/sdu/pcm_path.c" -o "$out/retained-sink"
"$out/retained-sink"
"${CC:-clang}" "${flags[@]}" -DHI3372_DISCOVER_SERVICES "$p/test_peer_services.c" \
    "$p/peer_connect.c" "$w/core/audio_device_info.c" -o "$out/services"
for scenario in {a..n}; do
    "$out/services" "$scenario" > "$out/$scenario.bin"
    test "$(wc -c < "$out/$scenario.bin")" -eq 144
done
echo '14 CM scenarios passed'
"${CC:-clang}" "${flags[@]}" -DHI3372_CONFIGURE_SINK -DHI3372_NATIVE_ISO_GROUP \
    -DHI3372_NATIVE_CONTROLLER_GROUP -DHI3372_NATIVE_OPEN_CONTROL -DHI3372_NATIVE_HOST_SDU \
    "$p/test_peer_configure.c" "$w/core/audio_service_owner.c" -o "$out/ap"
"$out/ap"
echo '10 configured AP and path scenarios passed'
media_flags=("${flags[@]}" -DHI3372_CONFIGURE_SINK -DHI3372_NATIVE_ISO_GROUP
    -DHI3372_NATIVE_CONTROLLER_GROUP -DHI3372_NATIVE_OPEN_CONTROL -DHI3372_NATIVE_HOST_SDU
    -DHI3372_NATIVE_MEDIA -pthread -I"$p/sdu" "$p/test_peer_configure.c" "$w/core/audio_service_owner.c"
    "$p/sdu/pcm_sdu.c" "$p/sdu/pcm_media.c")
"${CC:-clang}" "${media_flags[@]}" -o "$out/native-media"
"${CC:-clang}" "${media_flags[@]}" -DHI3372_RX_LEAD -o "$out/rx-lead"
"${CC:-clang}" "${media_flags[@]}" -DHI3372_RX_LEAD -DHI3372_MEDIA_RESTART -o "$out/restart"
for scenario in full old no-stop changed credit stale silent reply no-final; do
    "$out/restart" "restart-$scenario" > "$out/restart-$scenario.bin"
    echo "retained media $scenario PASS"
done
for scenario in reverse-early reverse-during path-remove path-cancel-failed path-rollback \
                open-before open-at open-after stop-before stop-at stop-after stop-wake stop-back \
                release-before release-at release-after stop-publish start-clock-back; do
    for binary in native-media rx-lead; do
        "$out/$binary" "$scenario" > "$out/$binary-$scenario.bin"
        echo "$binary method $scenario PASS"
    done
done
for scenario in free-before free-at free-late free-no-clock free-clock-back free-last-sleep \
                drain-before drain-at drain-late sink-future sink-retry sink-edge sink-cancel sink-last \
                sink-before sink-at sink-after sink-clock-back \
                sink-down sink-parent tail-down tail-parent drain-down drain-parent final-down final-parent \
                tail-stale tail-other tail-late; do
    for binary in native-media rx-lead; do
        "$out/$binary" "$scenario" > "$out/$binary-$scenario.bin"
        echo "$binary STOP $scenario PASS"
    done
done
for scenario in a b d h l pending-success pending-failed pending-stop; do
    "$out/rx-lead" "$scenario" > "$out/rx-lead-$scenario.bin"
    echo "RX before local TX $scenario PASS"
done
export PYTHONPATH="tools/ws63_audio:$p${PYTHONPATH:+:$PYTHONPATH}"
for scenario in {a..r} pending-success pending-failed pending-stop; do
    d="$out/boundary-$scenario"
    mkdir "$d"
    "$out/native-media" "$scenario" > "$d/fixture.bin"
    test "$(wc -c < "$d/fixture.bin")" -eq 1556
    head -c 544 "$d/fixture.bin" > "$d/media-boundary.bin"
    dd if="$d/fixture.bin" of="$d/local-audio.bin" bs=1 skip=544 count=52 status=none
    tail -c 960 "$d/fixture.bin" > "$d/media.bin"
    python3 "$p/media_evidence.py" --boundary-only "$d" > "$d/decoded.json"
    echo "native media $scenario PASS"
done
for scenario in fresh refused silent wrong-ap duplicate unauthorized expired \
                changed-member late reverse no-path second-silent other-reason \
                local-failure old-reply recheck-expired; do
    d="$out/start-$scenario"
    mkdir "$d"
    "$out/native-media" "$scenario" > "$d/media-methods.bin"
    test "$(wc -c < "$d/media-methods.bin")" -eq 144
    echo "native START $scenario PASS"
done
