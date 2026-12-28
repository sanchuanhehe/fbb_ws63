#!/usr/bin/bash
# A/B G only. One return to the sealed MEMBER_EVENTS image. No retries.
set -euo pipefail
set -C
umask 077
[[ $# == 0 && -z "${PYTHONOPTIMIZE:-}" && "$PWD" == "$(pwd -P)" ]]
p=$PWD/tools/ws63_audio/hi3372_peer
[[ ! -L "$0" && "$(realpath -e -- "$0")" == "$p/boot_ab_restore.sh" ]]
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
unset PYTHONPATH PYTHONHOME PYTHONSAFEPATH
a=$PWD/artifacts/ws63-audio
base=$a/hi3372-boot-ab-20261228
t=$base/g-restore
owners=$a/hi3372-ccm-dual-window-20261216/check-owners.sh
loader=$PWD/../hi3372/headset/interim_binary/socmn2/boot/loaderboot_signed.bin
debug=$PWD/../hs-openocd-hi3372
bin=$debug/output/hi3372-validation/chip-reset-linux-x64/openocd-linux-x64
serial=F35E19CFB4F465E2EED7E97A8CEE09F0
backup=$a/hi3372-peer-profile-20261205/original-acpu/acpu-partition.bin
previous=$a/hi3372-member-events-sdk-20261228/controlled/application_signed.bin
candidate=$a/hi3372-same-member-g-sdk-20261228/linked/application_signed.bin
before=$a/hi3372-member-events-20261228/flash3372/after.bin
pack=$a/hi3372-same-member-g-install-20261228/verified-pack
exec 7<"$0"
flock -n 7
[[ -s "$base/armed.sha256" && ! -L "$base/armed.sha256" && ! -e "$t" && ! -L "$t" ]]
armed=$(sha256sum -- "$base/armed.sha256")
check_frozen() {
    [[ "$armed" == "$(sha256sum -- "$base/armed.sha256")" ]]
    sha256sum --quiet --strict -c "$base/armed.sha256"
}
check_frozen
python3 -I -B "$p/boot_ab.py" before-restore
python3 -I -B "$p/boot_ab_restore.py" preflight
mkdir -- "$t"
bash "$owners" >"$t/owners-3372.log" 2>&1
check_frozen
bash "$owners" >"$t/owners-before-g.log" 2>&1
cmp "$t/owners-3372.log" "$t/owners-before-g.log"
printf '%s\n' "${armed%% *}" >"$t/g-action-used"
listener=
finish() {
    local rc=$?
    if [[ -n "$listener" ]]; then wait "$listener" || rc=1; fi
    if [[ ! -e "$t/owners-after-g.log" ]]; then
        bash "$owners" >"$t/owners-after-g.log" 2>&1 || rc=1
    fi
    exit "$rc"
}
trap finish EXIT
python3 -B "$p/rom_loader.py" "$loader" "$t/ram-loader" --seconds 33 >"$t/rom-loader.log" 2>&1 &
listener=$!
for ((i=0; i<100; i++)); do
    [[ ! -f "$t/ram-loader/handshake/armed" ]] || break
    kill -0 "$listener"
    sleep 0.05
done
[[ -s "$t/ram-loader/handshake/armed" ]]
kill -0 "$listener"
pmu_rc=0
"$bin/openocd" -f "$bin/cmsis-dap.cfg" -c "adapter serial $serial; set HI3372_MCPU_DEBUG 1" \
    -f "$debug/opensource/openocd/tcl/target/hi3372.cfg" \
    -c 'adapter speed 100; reset_config none; gdb_port disabled; tcl_port disabled; telnet_port disabled; init; echo [hi3372_chip_reset run]; shutdown' \
    >"$t/ram-loader/pmu.log" 2>&1 || pmu_rc=$?
printf '%s\n' "$pmu_rc" >"$t/ram-loader/pmu.exit"
wait "$listener"
listener=
# A DAP disconnect after request_sent is separate from the P2 loader receipt.
python3 -I -B "$p/boot_ab_restore.py" ram
check_frozen
python3 -B "$p/loader_download.py" "$backup" "$candidate" --from-controller-group "$previous" \
    apply restore "$pack/restore.fwpkg" "$t/flash3372" --predecessor-readback "$before" \
    --boot-out "$t/first-boot" >"$t/flash3372.log" 2>&1
bash "$owners" >"$t/owners-after-g.log" 2>&1
python3 -I -B "$p/boot_ab_restore.py" complete
printf '%s\n' "${armed%% *}" >"$t/installed"
