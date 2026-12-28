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
"${CC:-clang}" "${common[@]}" -DHI3372_NATIVE_HOST_SDU -DHI3372_PEER_CONTROL -DHI3372_NATIVE_MEDIA \
    -DHI3372_TRACE_TX_DISPATCH "$p/sdu/pcm_path.c" -o "$out/first-tx"
export PYTHONPATH="tools/ws63_audio:$p${PYTHONPATH:+:$PYTHONPATH}"
"$out/first-tx" dispatch-terminal >"$out/terminal-quarantine.bin"
"${CC:-clang}" "${common[@]}" -DHI3372_NATIVE_HOST_SDU -DHI3372_PEER_CONTROL -DHI3372_NATIVE_MEDIA \
    -DHI3372_TRACE_TX_DISPATCH -DHI3372_RETIRE_HOST_DROP "$p/sdu/pcm_path.c" -o "$out/host-drop"
"$out/host-drop" dispatch-terminal >"$out/terminal-accounted.bin"
cmp "$out/terminal-quarantine.bin" "$out/terminal-accounted.bin"
echo "Verified single Host cancellation, unchanged dispatch and A4 receipts"
for disposition in quarantine accounted; do
    extra=()
    if [[ $disposition == accounted ]]; then extra=(-DHI3372_RETIRE_HOST_DROP); fi
    "${CC:-clang}" "${common[@]}" -DHI3372_NATIVE_HOST_SDU -DHI3372_PEER_CONTROL -DHI3372_NATIVE_MEDIA \
        -DHI3372_TRACE_TX_DISPATCH -DHI3372_MEDIA_RESTART "${extra[@]}" "$p/sdu/pcm_path.c" \
        -o "$out/restart-$disposition"
    for scenario in full sparse inflight future cancel old over content duplicate terminal loss late-return; do
        "$out/restart-$disposition" "restart-$scenario" > "$out/restart-$disposition-$scenario.bin"
        echo "restart $disposition $scenario PASS"
    done
    "${CC:-clang}" "${common[@]}" -DHI3372_NATIVE_HOST_SDU -DHI3372_PEER_CONTROL -DHI3372_NATIVE_MEDIA \
        -DHI3372_TRACE_TX_DISPATCH -DHI3372_MEDIA_RESTART -DHI3372_RESTART_QUEUE=1 \
        -DHI3372_CHECK_GROUP_INSTALL=1 -DHI3372_MEMBER_CLOCK=1 -DHI3372_RESTART_SLOTS=1 "${extra[@]}" "$p/sdu/pcm_path.c" -o "$out/slots-$disposition"
    for scenario in full sparse inflight future cancel old over content duplicate terminal loss late-return \
                    unbound gap cross error late stale-return; do
        "$out/slots-$disposition" "restart-$scenario" > "$out/slots-$disposition-$scenario.bin"
        echo "slots $disposition $scenario PASS"
    done
done
for phase in before inside after; do
    "$out/first-tx" "dispatch-order-$phase" > "$out/order-$phase.bin"
done
python3 -B - "$out" <<'PY'
import json, sys
from pathlib import Path
from media_evidence import media_completions
from tx_handoff import decode_dispatch, decode_first_order, decode_handoff
root = Path(sys.argv[1])
paths = dict(initialized=True, ready=True, conflicts=0, generation=7, connection=1, set=8, label=0,
             handle=0x105, group_handle=0x99)
fg = dict(generation=7, conn=1, member=0x105, accepted=3, linked=1, retired=0, tx_indices=[0,31,32])
legacy = set()
for phase in ('before', 'inside', 'after'):
    raw = (root / f'order-{phase}.bin').read_bytes()
    legacy.add(raw[:616])
    c = media_completions(raw[456:616], paths, fg)
    h = decode_handoff(raw[216:456], paths, fg, c)
    v = decode_first_order(raw[616:], h, decode_dispatch(raw[:216], h), c)
    assert v['second_call_phase'] == phase and v['first_hci_pending'] == 0
    assert v['member_pending'] == 2 and v['exceeds_upper'] == (phase != 'after')
    assert v['completion_psn'] is None and v['actual_txpd'] is None and v['mic'] is None
    (root / f'order-{phase}.json').write_text(json.dumps(v, indent=2)+'\n')
assert len(legacy) == 1
print('A4 local order with byte-identical dispatch, transport and credit records PASS')
PY
for scenario in full unobserved no-hci no-credit down linked invalid; do
    "$out/first-tx" "dispatch-$scenario" > "$out/dispatch-$scenario.bin"
    python3 -B - "$out/dispatch-$scenario.bin" "$scenario" <<'PY' > "$out/dispatch-$scenario.json"
import json, sys
from pathlib import Path
from tx_handoff import decode_dispatch, decode_handoff
raw = Path(sys.argv[1]).read_bytes()
case = sys.argv[2]
paths = dict(initialized=True,ready=True,conflicts=0,generation=7,connection=1,set=8,label=0,
             handle=0x105,group_handle=0x99)
n = 300 if case=='full' else 96
fg = dict(generation=7,conn=1,member=0x105,accepted=n,linked=1,tx_indices=list(range(n)))
a4 = decode_handoff(raw[216:],paths,fg)
v = decode_dispatch(raw[:216],a4)
assert v['comparable']==(case!='invalid')
if case=='invalid':
    assert v['overflow'] and v['returned_without_a4'] is None
else:
    assert v['sdk_before_host']==([95] if case=='unobserved' else [])
    assert v['host_before_hci']==([95] if case=='no-hci' else [])
    assert not v['hci_without_return']
    assert v['returned_without_a4']==([95] if case in ('down','linked','no-credit') else [])
    if v['returned_without_a4']:
        first = v['first_observation']
        assert first['state']==(0 if case=='down' else 6)
        assert first['down_on_entry']==(case=='down')
        assert first['credit']==(0 if case=='no-credit' else 16)
print(json.dumps(v,indent=2))
PY
    echo "TX dispatch $scenario PASS"
done
for scenario in full error lost invalid; do
    "$out/first-tx" "handoff-$scenario" > "$out/handoff-$scenario.bin"
    python3 -B - "$out/handoff-$scenario.bin" "$scenario" <<'PY' > "$out/handoff-$scenario.json"
import json, sys
from pathlib import Path
from tx_handoff import decode_handoff
v=decode_handoff(Path(sys.argv[1]).read_bytes())
assert v and not v['complete'] and v['sdk_missing'] is None
case=sys.argv[2]
if case=='full':
    assert v['entered']==v['returned_ok']==list(range(300)) and v['checks']['clean']
elif case=='error':
    assert v['returned_error']==[299] and v['first_error_rc']==19
elif case=='lost':
    assert v['late']==v['returned_ok']==[31,32] and not v['checks']['clean']
else:
    assert v['overflow'] and v['malformed']==5 and v['duplicates']==1 and v['irq']==1
print(json.dumps(v,indent=2))
PY
    echo "A4 handoff $scenario PASS"
done
for scenario in completed completed-invalid; do
    "$out/first-tx" "$scenario" > "$out/$scenario.bin"
    test "$(wc -c < "$out/$scenario.bin")" -eq 160
    echo "ICB $scenario PASS"
done
for scenario in normal down inside parent reused rebound republished missing irq duplicate no-delta stale saturated; do
    "$out/first-tx" "tail-$scenario" > "$out/tail-$scenario.bin"
    test "$(wc -c < "$out/tail-$scenario.bin")" -eq 332
    echo "ICB tail-$scenario PASS"
done
for scenario in late drained timeout reject no-ingress duplicate wrong-set row-present; do
    "$out/first-tx" "loss-$scenario"
    echo "ICB loss-$scenario PASS"
done
for scenario in ok batched gap delta row missing nested over; do
    "$out/first-tx" "loss-series-$scenario"
    echo "ICB loss-series-$scenario PASS"
done
"$out/first-tx" path-down-before > "$out/media-down.bin"
echo "path-media-down PASS"
for scenario in lost-parent lost-member; do
    "$out/first-tx" "path-$scenario" > "$out/$scenario.bin"
    echo "path-$scenario PASS"
done
for scenario in ok drop-remove; do
    "$out/first-tx" "path-$scenario" > "$out/tx-$scenario.bin"
    python3 - "$out/tx-$scenario.bin" "$scenario" <<'PY' > "$out/tx-$scenario.json"
import json, sys
from pathlib import Path
from media_evidence import first_tx_icb, host_path_record
raw=Path(sys.argv[1]).read_bytes()
v=first_tx_icb(raw[260:],host_path_record(raw[:260],guarded=True))
assert v['complete_vector'] and v['ramp_index']==2 and v['psn_matches_ramp']
assert v['transport_return']==(0 if sys.argv[2]=='ok' else 19)
print(json.dumps(v,indent=2))
PY
    echo "first TX $scenario PASS"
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
