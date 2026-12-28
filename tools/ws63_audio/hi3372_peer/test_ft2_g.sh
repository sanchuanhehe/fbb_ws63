#!/usr/bin/env bash
# Host fixtures only. No board, SDK compilation, signing or radio.
set -euo pipefail
P=tools/ws63_audio/hi3372_peer
Q=$(mktemp -d /tmp/ws63-ft2-g.XXXXXXXX)
trap 'rm -rf -- "$Q"' EXIT
export TMPDIR="$Q" CCACHE_DISABLE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$P:tools/ws63_audio"
python3 -B "$P/test_restart_slots_build.py" -v
python3 -B "$P/test_ft2_read.py" -v
python3 -B "$P/test_ft2_sync64.py" -v
H=../hi3372/headset/include
M=../hi3372/microphone/include/middleware/services/bts/sle
C=src/application/ws63/ws63_audio
common=(-std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined
 -DHI3372_STOCK_ACB_OFFSET -DHI3372_STOCK_ACB_OFFSET_PHASE_CONTROL -DHI3372_STOCK_PEER_SCHEDULE
 -DHI3372_NATIVE_LABEL_CONTROL -DHI3372_NATIVE_FIXED_GROUP -DHI3372_NATIVE_OPEN_CONTROL -DHI3372_TRACE_MEMBER_HCI
 -DHI3372_NATIVE_HOST_SDU -DHI3372_PEER_CONTROL -DHI3372_NATIVE_MEDIA -DHI3372_TRACE_TX_DISPATCH
 -DHI3372_MEDIA_RESTART -DHI3372_RETIRE_HOST_DROP -DHI3372_RESTART_SLOTS
 -I"$P" -I"$H" -I"$H/osal" -I"$M" -I"$C/core" -I"$C/include" -I"$P/sdu" "$P/test_peer_iso_controller.c" "$P/sdu/pcm_path.c")
for phy in FT2 P0 GFSK; do
 flag="-DHI3372_STOCK_PEER_${phy}_2M"
 if [[ $phy == P0 ]]; then flag="-DHI3372_STOCK_PEER_FT2_2M_P0"; fi
 /usr/bin/clang "${common[@]}" "$flag" -o "$Q/$phy"
 for c in ok wrong-role request-refused set-timeout foreign-completion set-rejected wrong-member remove-rejected no-retirement wrong-profile-count member-ok member-missing-ingress member-foreign member-keep-row member-label-rejected member-label-timeout member-label-foreign member-label-missing-parameters; do
    "$Q/$phy" "$c" >/dev/null
 done
 for c in full sparse inflight future cancel old over content duplicate terminal loss late-return unbound gap cross error late stale-return; do
    "$Q/$phy" "restart-$c" >"$Q/$phy-$c.bin"
 done
 echo "$phy host configuration/member 18, restart 18"
done
for src in "$Q"/FT2-*.bin; do
 cmp "$src" "$Q/GFSK-${src##*/FT2-}"
 cmp "$src" "$Q/P0-${src##*/FT2-}"
done
echo '18 simulated retained-window dispatch, handoff and completion receipts identical'
for phy in FT2 P0 GFSK; do
 flag="-DHI3372_STOCK_PEER_${phy}_2M"
 if [[ $phy == P0 ]]; then flag="-DHI3372_STOCK_PEER_FT2_2M_P0"; fi
 /usr/bin/clang "${common[@]}" "$flag" -fno-sanitize=all -Os -o "$Q/$phy-noasan"
 "$Q/$phy-noasan" restart-full > "$Q/$phy-noasan-full.bin"
 cmp "$Q/$phy-full.bin" "$Q/$phy-noasan-full.bin"
done
nm -S "$Q/P0-noasan" | grep ' 0000000000000060 b hi3372_ft2_events$'
nm -S "$Q/FT2-noasan" | grep ' 0000000000000060 b hi3372_ft2_events$'
if nm -S "$Q/GFSK-noasan" | grep 'hi3372_ft2_events'; then exit 1; fi
echo '96B witness in the uninstrumented host binary only for FT2'
for opt in -DHI3372_STOCK_PEER_GFSK_2M -UHI3372_RESTART_SLOTS -DHI3372_MEMBER_EVENTS -UHI3372_TRACE_MEMBER_HCI; do
 if /usr/bin/clang "${common[@]}" -DHI3372_STOCK_PEER_FT2_2M "$opt" -fsyntax-only > "$Q/reject.log" 2>&1; then exit 1; fi
 grep -q 'FT2 is reserved' "$Q/reject.log"
done
echo '4 invalid C profiles rejected'
if /usr/bin/clang "${common[@]}" -DHI3372_STOCK_PEER_FT2_2M -DHI3372_STOCK_PEER_FT2_2M_P0 -fsyntax-only > "$Q/pilot-reject.log" 2>&1; then exit 1; fi
grep -q 'Select exactly one FT2 pilot profile' "$Q/pilot-reject.log"
echo 'dual FT2 pilot profile correctly refused'

common=(-std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined
 -DHI3372_MEMBER_CLOCK -DHI3372_CHECK_GROUP_INSTALL -DHI3372_MEDIA_RESTART -DHI3372_RESTART_QUEUE -DHI3372_RESTART_SLOTS
 -I"$P" -I"$H" -I"$H/osal" -I"$H/middleware/services/bts/sle" -I"$M" -I"$C/core" -I"$C/include"
 -I"$H/../middleware/chips/socmn2/include/shared" -I"$H/../drivers/chips/socmn2/include/shared"
 "$P/test_peer_install_check.c")
for variant in original ft2 sync64 edge; do
 opts=()
 if [[ $variant != original ]]; then opts=(-DHI3372_FT2_SED=1); fi
 if [[ $variant == sync64 || $variant == edge ]]; then opts+=(-DHI3372_FT2_SYNC64=1); fi
 if [[ $variant == edge ]]; then opts+=(-DHI3372_RESTART_EDGE=1); fi
 /usr/bin/clang "${common[@]}" "${opts[@]}" -o "$Q/sed-$variant"
 "$Q/sed-$variant"
 /usr/bin/clang "${common[@]}" "${opts[@]}" -fno-sanitize=all -Os -o "$Q/sed-$variant-os"
 "$Q/sed-$variant-os"
done
nm -S "$Q/sed-ft2-os" | grep ' 0000000000000060 b hi3372_ft2_sed$'
nm -S "$Q/sed-sync64-os" | grep ' 0000000000000060 b hi3372_ft2_sed$'
for flags in '-DHI3372_FT2_SYNC64=1' '-DHI3372_FT2_SED=1 -DHI3372_FT2_SYNC64=0'; do
 read -ra opts <<< "$flags"
 if /usr/bin/clang "${common[@]}" "${opts[@]}" -fsyntax-only > "$Q/reject.log" 2>&1; then exit 1; fi
 grep -q 'F2P2 requires the explicit FT2 SED observer' "$Q/reject.log"
done
if nm -S "$Q/sed-original-os" | grep 'hi3372_ft2_sed'; then exit 1; fi
echo '96B SED witness for FT2 only'
