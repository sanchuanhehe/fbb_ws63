#!/usr/bin/env bash
# From fbb_ws63 root. Standalone build/archive only. No install, probe or UART.
set -euo pipefail
umask 077
if (( $# < 2 || $# > 3 )); then echo 'usage: build_ft2_g.sh NEW_SDK_ROOT FT2_COMMIT [--first-phase|--restart-edge]' >&2; exit 2; fi
mode=p0
extra=()
headers=()
if (( $# == 3 )); then
    case "$3" in
        --first-phase) mode=phase; extra=("$3") ;;
        --restart-edge) mode=edge; extra=(--first-phase "$3") ;;
        *) exit 2 ;;
    esac
    headers=(peer_first_phase.h)
fi
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
f=tools/ws63_audio/hi3372_peer
s=src/application/ws63/ws63_audio
base=cfcb22153ade1b67e92abbd4ae4aa975db946c0d
sdk=../hi3372/headset
llvm="$sdk/tools/bin/compiler/bisheng_25_09_1/BiSheng-llvm-15.0.4-riscv-x86-linux-25.09.1/bin"
[[ -d "$f" && -d "$s" && -x "$llvm/llvm-objdump" && -f "$here/ft2_g_guard.py" ]]
# A new direct child only. Never open a log in any old archive.
[[ $(realpath -e -- "$(dirname -- "$1")") == "$(realpath -e artifacts/ws63-audio)" ]]
[[ $(basename -- "$1") =~ ^hi3372-[A-Za-z0-9._-]+$ && ! -e "$1" && ! -L "$1" ]]
[[ "$2" =~ ^[0-9a-f]{9,40}$ ]]
rev=$(git rev-parse --verify "$2^{commit}")
[[ $rev =~ ^[0-9a-f]{40}$ && $rev == "$2"* ]]
mkdir -- "$1"
out=$(realpath -e -- "$1")
printf '%s\n' "$rev" > "$out/source-commit"
cp -- "$here/build_ft2_g.sh" "$here/ft2_g_guard.py" "$out/"
stage=$(mktemp -d /tmp/hi3372-ft2-stage.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
{
    printf 'base=%s\noverlay=%s\n' "$base" "$rev"
    git archive "$base" -- "$s" "$f" | tar -xf - -C "$stage"
    for i in peer_member_events.h peer_services.c peer_iso_group.c peer_iso_group.h \
        peer_install_check.h peer_configure.c peer_local_audio.c peer_local_audio.h \
        peer_source_identity.c peer_source_identity.h build.py flash_span.py fota.py \
        sdu/pcm_media.c sdu/pcm_media.h sdu/pcm_sdu.c sdu/pcm_sdu.h sdu/check_link.py "${headers[@]}"; do
        git show "$rev:$f/$i" > "$stage/$f/$i"
        sha256sum "$stage/$f/$i"
    done
    sha256sum "$stage/$f/peer_connect.c" "$stage/$s/core/audio_pcm.c"
    python3 -IB "$out/ft2_g_guard.py" prepare "$stage" "$out" "$mode" > "$out/inputs.json"
    python3 -B "$stage/$f/build.py" "$sdk" "$out/bounded" \
        --native-label-control --target-309-address 026300000309 \
        --stock-acb-offset --stock-acb-offset-phase-control --stock-peer-schedule-control \
        --stock-peer-ft2-2m-p0 --host-sdu --peer-control --native-media --rx-lead \
        --tx-dispatch --retire-host-drop --check-group-install --member-clock \
        --member-remote-features --media-restart --restart-queue --restart-slots "${extra[@]}" -j8
    python3 -B "$stage/$f/sdu/check_link.py" "$out/bounded/application.elf" "$llvm" \
        --native-media --first-tx --fault-group --tx-handoff --tx-dispatch \
        --retire-host-drop --media-restart --restart-queue --restart-slots \
        --stock-peer-ft2-2m "${extra[@]}" > "$out/second-audit.json"
    cmp "$out/second-audit.json" "$out/bounded/dispatch-link.json"
    python3 -IB "$out/ft2_g_guard.py" verified "$stage" "$out" "$mode" > "$out/build-check.json"
} > "$out/bounded.log" 2>&1
(cd "$out" && sha256sum source-commit build_ft2_g.sh ft2_g_guard.py inputs.json \
    bounded.log bounded/* second-audit.json build-check.json > SHA256SUMS && sha256sum -c --quiet SHA256SUMS)
