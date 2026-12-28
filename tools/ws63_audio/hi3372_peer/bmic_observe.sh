#!/bin/bash
# One paired window. No SDR, no flasher, no rerun.
set -euo pipefail
umask 077
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
[[ -z "${PYTHONOPTIMIZE:-}" ]]
p=$PWD/tools/ws63_audio/hi3372_peer
a=$PWD/artifacts/ws63-audio
base=$a/hi3372-bmic-timing-bound-setup-20261228
t=$a/hi3372-bmic-timing-20261228
cdc=$a/hi3372-ccm-dual-window-20261216
[[ "$0" -ef "$p/bmic_observe.sh" ]]
exec 7<"$0"
flock -n 7
[[ ! -e "$t/observe-attempt" && ! -e "$t/readback-verification.log" ]]
sha256sum --quiet -c "$base/armed.sha256"
python3 -B "$p/bmic_window.py" ready > "$t/readback-verification.log" 2>&1
mkdir "$t/observe-attempt"
bash "$cdc/check-owners.sh" > "$t/pre-window.log" 2>&1
python3 -B "$p/media_observe.py" window "$t" > "$t/observe_3372.log" 2>&1 &
observer=$!
trap 'if [[ -n "$observer" ]]; then wait "$observer" || true; fi' EXIT
for ((i=0;i<350;i++)); do
    test ! -f "$t/observed-3372/armed" || break
    kill -0 "$observer"
    sleep 0.05
done
[[ -f "$t/observed-3372/armed" && -s "$t/observed-3372/tcl-preflight.json" ]]
kill -0 "$observer"
ws_rc=0
fg_rc=0
python3 -B "$p/observe_309.py" "$t" "$t/observe" --label-status-parent-window > "$t/observe_309.log" 2>&1 || ws_rc=$?
wait "$observer" || fg_rc=$?
observer=''
trap - EXIT
printf '{"ws63":%d,"fangge":%d}\n' "$ws_rc" "$fg_rc" > "$t/observe-exits.json"
bash "$cdc/check-owners.sh" > "$t/owners-after.log" 2>&1
(( ws_rc == 0 && fg_rc == 0 ))
