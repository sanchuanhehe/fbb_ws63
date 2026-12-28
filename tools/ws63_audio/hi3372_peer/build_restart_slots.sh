#!/usr/bin/env bash
# Build the retained-member RS01 candidate only. No probe, console or board.
set -euo pipefail
cd "$(dirname "$0")/../../.."
out=${1:?supply a new SDK candidate output directory}
rev=$(git rev-parse --verify "${2:-HEAD}^{commit}")
test ! -e "$out"
base=cfcb22153ade1b67e92abbd4ae4aa975db946c0d
f=tools/ws63_audio/hi3372_peer
s=src/application/ws63/ws63_audio
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
# Retain RQ01's peer_connect.c, PCM implementation and original SDK inputs.
git archive "$base" -- "$s" "$f" | tar -xf - -C "$stage"
printf 'base=%s\noverlay=%s\n' "$base" "$rev"
for i in peer_member_events.h peer_services.c peer_iso_group.c peer_iso_group.h \
    peer_install_check.h peer_configure.c peer_local_audio.c peer_local_audio.h \
    peer_source_identity.c peer_source_identity.h build.py flash_span.py fota.py \
    sdu/pcm_media.c sdu/pcm_media.h sdu/pcm_sdu.c sdu/pcm_sdu.h sdu/check_link.py; do
    git show "$rev:$f/$i" > "$stage/$f/$i"
    sha256sum "$stage/$f/$i"
done
sha256sum "$stage/$f/peer_connect.c" "$stage/$s/core/audio_pcm.c"
python3 -B "$stage/$f/build.py" ../hi3372/headset "$out" \
    --native-label-control --target-309-address 026300000309 \
    --stock-acb-offset --stock-acb-offset-phase-control --stock-peer-schedule-control \
    --stock-peer-gfsk-2m --host-sdu --peer-control --native-media --rx-lead \
    --tx-dispatch --retire-host-drop --check-group-install --member-clock \
    --member-remote-features --media-restart --restart-queue --restart-slots -j8
