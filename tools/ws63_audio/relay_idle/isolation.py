"""DUE fault isolation observations only. No change to any previous decision.

offline checks only archived files. plan, verify and capture are
deliberately unavailable without the original, reviewed discovery after sample.
capture additionally needs the exact reviewed digest and a one-use destination.
Run from the repository with python3 -I -B. The investigator must separately
check the native command receipt, authority, ownership and recovery boundary.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time
from types import SimpleNamespace

SELF = Path(__file__).resolve()
HERE = SELF.parent
ROOT = Path.cwd()
G, T = '23121305', '23121301'
DISC = ROOT / 'tools/ws63_audio/relay_idle/discovery.py'
DISC_SHA = 'b59378aaca7fde10da20c48da3fb7775d3b78071d8db8f1bd33e9a159af73646'
SOURCE_SHA = 'bd35960a40d08c9c19ba60aef7136a6b57bf6a03616fe5a6d4685e6bd5150a44'
LAYOUT_SHA = '5bcec865f559f6a78281cbdb61998f600ba9c2e49ea380ab732c8c713126ec92'
STOP_SHA = 'c5bdafd145746c64230bdfeb233185bd47a865cd88520610ca74c6415bf44e4e'
AFTER_SHA = '57b3b8e5a4ff582edd4f2095d9e27145d39625db3f50b8e2b1e4c4989c391341'
COMMAND_SHA = 'b4574042206ccf4234b29d5f3832022ba661f5f2fe32b55cc63f67fda8b2c4d1'
NOMINAL_FAILURE = 'RTC/host brackets inconsistent or ambiguous'
T_PRIOR = '60a572f322654e90ee1ff4d017a6b3943b7150c22e700b431ba02e7c284d5d69'
NO = dict(can_start=False, can_send=False, can_reset=False, can_deploy=False,
          watch_retirement_proven=False, radio_quiet_proven=False, normal_exit_proven=False,
          physical_exclusivity_proven=False, clock_continuity_proven=False,
          owner_context_proven=False, native_tl_lookup_proven=False,
          software_retirement_proven=False, full_current_image_proven=False,
          fault_recovery_authorized=False, command_receipt_verified=False, strict_quiet_proven=False)


def need(ok, why):
    if not ok:
        raise ValueError(why)


def pin(path, digest):
    need(path == path.resolve() and path.is_file(), str(path))
    raw = path.read_bytes()
    need(hashlib.sha256(raw).hexdigest() == digest, 'changed ' + path.name)
    scope = dict(__file__=str(path), __name__='pinned_' + path.stem)
    exec(compile(raw, str(path), 'exec'), scope)
    return SimpleNamespace(**scope)


d = pin(DISC, DISC_SHA)
a = pin(HERE / 'fields.py', SOURCE_SHA)
LAYOUT = d.A / 'relay-due-calibrated-review-20261228/layout.json'
layout = json.loads(d.read(LAYOUT, LAYOUT_SHA))
F = layout['fields']


def groups():
    # Coalesce only adjacent, named scalars of identical width in the same object.
    # No padding or neighbouring fields. The local task ID is compared in Tcl only.
    runs = []
    for k, v in sorted(F.items(), key=lambda item: (item[1]['check'] != 'host', item[1]['address'])):
        width = 1 if v['check'] == 'array_zero8' else min(4, v['size'])
        count = v['size'] // width
        addr = v['address']
        base, extent = v['extent']
        need(v['size'] == count * width and addr % width == 0 and 0 < count <= 32 and
             0xa00000 <= base <= addr and addr + v['size'] <= base + extent <= 0xa60000, k)
        if (not runs or addr != runs[-1]['address'] + runs[-1]['count'] * width or
                runs[-1]['width'] != width or v['extent'] != runs[-1]['extent'] or
                count > 1 or runs[-1]['count'] >= 8 or runs[-1]['count'] != len(runs[-1]['names'])):
            runs.append(dict(address=addr, width=width, count=0, extent=v['extent'], names=[]))
        runs[-1]['names'].append(k)
        runs[-1]['count'] += count
    need(len(F) == 181 and runs[0]['names'] == ['task_work_host_tid'], 'field set')
    return runs


RUNS = groups()
ORDER = tuple(k for r in RUNS for k in r['names'])
EXACT = dict(zero=0, one=1, two=2, seven=7, stop_callback=0x2549e2, result_callback=0x255366)
MASKS = dict(empty_pair='$x != 0', nonempty_pair='$x == 0', array_zero8='$x != 0',
             no_exhaustion32='$x == 4294967295')
# Boolean faults, zero/one/two task relations, and bounded public history.
# The history fields never imply a duty to clear a healthy retained flag.
U32 = (1 << 32) - 1


def limits(sn, k):
    mode = F[k]['check']
    if k == 'boot_hz':
        return 30000, 35000  # guard the wrap bound, not a measured tolerance
    if mode in EXACT or mode in MASKS or mode == 'host':
        return 0, 0
    if mode == 'worker_or_zero':
        if k == 'ssap_bindings_0_task':
            return 1, 1
        if k.startswith('ssap') or (k == 'svc_channel_task' and sn == G):
            return 0, 0
        if k == 'svc_channel_task':
            return 1, 1
        return 0, 1
    need(mode in ('stop', 'history', 'watch'), 'unknown check')
    if sn == G:
        expected = int(k in ('app_mailbox_seek_stopped', 'ssap_bindings_0_watching',
                             'ssap_bindings_0_watch_generation'))
        return expected, expected
    if k.startswith('ssap_stats_prebind_'):
        return 0, U32 - 1
    if k in ('svc_channel_native_build_retained', 'svc_channel_native_native_retired',
             'props_properties_bound', 'ssap_bindings_0_detach_requested',
             'ssap_bindings_0_watch_closing'):
        return 0, 1
    if k == 'app_attempt_acquired':
        return 0, 63
    if k == 'app_completed_cycles':
        return 0, 3
    expected = int(k in ('app_bound', 'ssap_bindings_0_watch_generation',
                         'ssap_bindings_0_watch_lcid_known', 'props_properties_generation',
                         'svc_channel_generation', 'svc_owner_generation'))
    return expected, expected


def special(sn, vals):
    if sn == G:
        return []
    issues = []
    if vals['app_attempt_acquired'] & 57 != 57:
        issues.append('missing service ownership history')
    if vals['svc_channel_native_build_retained'] and not vals['svc_channel_native_native_retired']:
        issues.append('native build not retired')
    # Prebind counters are not a credit equation. A queued event may be delivered after bind.
    return issues


def instructions(sn):
    code = ['set isolated ""', 'set problem 0']
    index = {}
    for r in RUNS:
        n, w = r['count'], 8 * r['width']
        code += [f"set v [read_memory {hex(r['address'])} {w} {n}]",
                 'if {[llength $v] != %d} {error "ISO_SIZE"}' % n,
                 'foreach x $v {if {$x < 0 || $x > %d} {error "ISO_RANGE"}}' % ((1 << w) - 1)]
        for j, k in enumerate(r['names']):
            mode = F[k]['check']
            index[k] = 'f' + str(len(index))
            x = index[k]
            if mode in MASKS:
                code += ['set %s 0' % x, 'foreach x $v {if {%s} {set %s 1}}' % (MASKS[mode], x)]
            else:
                raw = '[lindex $v %d]' % j
                if mode == 'host':
                    code += ['set task ' + raw]
                    expr = '$task <= 0 || $task > 2147483647'
                elif mode == 'worker_or_zero':
                    expr = '%s == 0 ? 0 : (%s == $task ? 1 : 2)' % (raw, raw)
                elif mode in EXACT:
                    expr = raw + ' != ' + str(EXACT[mode])
                else:
                    need(mode in ('history', 'watch', 'stop'), k)
                    expr = raw + ' + 0'
                code += ['set %s [expr {%s}]' % (x, expr)]
            lo, hi = limits(sn, k)
            code += ['append isolated "|$%s"' % x,
                     'if {$%s < %d || $%s > %d} {set problem 1}' % (x, lo, x, hi)]
    if sn == T:
        code += ['if {($%s & 57) != 57 || ($%s && !$%s)} {set problem 1}' %
                 tuple(index[k] for k in ('app_attempt_acquired', 'svc_channel_native_build_retained',
                                          'svc_channel_native_native_retired'))]
    code += ['if {$i > 0 && $isolated ne $isoprev} {set problem 1}', 'set isoprev $isolated',
             'echo "ISO_POINT %s $i$isolated"' % sn]
    return code


def prior(sn, owner, review):
    need(sn in (G, T), 'scope')
    original = d.read(d.OLD / sn / 'readback.cfg', d.PREVIOUS if sn == G else T_PRIOR)
    orig = original.decode().splitlines()
    need(orig[1] == 'adapter serial ' + sn and orig[6] == 'set WS63_FLASH 0' and
         orig[12] == 'if {[catch {' and orig[-8] == '} dump_error]} {' and orig[-9] == 'sleep 1200',
         'legacy envelope')
    base = review.plans[sn]['read_commands']
    # Only import the original running proof and owner template. The AT diagnostic
    # extension in the older capture is deliberately excluded at its exact boundary.
    old = orig[13:-9]
    first, final = old.index('set state ""'), old.index('echo "DISC_META %s $i$state"' % sn)
    need(old[:first] + old[final + 1:] == base, 'unrelated historical script')
    def get(name):
        return a.sealed(d.OLD, d.HISTORY, sn + '/' + name)
    need(get('readback.cfg') == original, 'prior')
    before, during, after = (json.loads(get(k + '.json')) for k in ('before', 'during', 'after'))
    stamps = ownership(sn, owner, before, during, after)
    raw = get('probe.log')
    report = review.inspect(sn, raw.decode(), after['status'])
    need(report['stopped'] == (sn == G) and len(report['rows']) == (1 if sn == G else 3), 'prior shape')
    return dict(before=orig[:13], after=orig[-9:], base=base, history=report, stamps=stamps)


def ownership(sn, owner, start, during, end):
    need(sn in (G, T) and type(end['status']) is int and end['status'] == 0, 'exit')
    pid = end['pid']
    need(type(pid) is int and pid > 1, 'observer')
    stamps = []
    for observation, live in ((start['state'], False), (during, True), (end['state'], False)):
        owner.compare(observation['live'], observation['topology'], observation['bridge'],
                      serial=sn if live else None, observer_pid=pid if live else None)
        stamp = observation['stamp']
        need(type(stamp) is int and stamp > 0 and (not stamps or stamps[-1] < stamp), 'host chronology')
        stamps.append(stamp)
    return stamps


def config(sn, old, anchor):
    # If the original public state differs, stop before the extension. Never turn
    # a legacy stop into an extra point. Exact equality uses only printed masks.
    keys = list(old['history']['rows'][0]['fields'])
    need(set(anchor) == set(keys) and all(type(x) is int and 0 <= x <= U32 for x in anchor.values()),
         'anchor fields')
    if sn == G:
        desired = dict(cached_stage=99, cached_pcm_watch=1, handle_past_only=65535)
        for k, val in anchor.items():
            need(val in ((0, 1) if k in ('cached_lm_scan', 'cached_event_scan') else (desired.get(k, 0),)),
                 'unexpected G after stop ' + k)
    else:
        need(sn == T and anchor == old['history']['rows'][-1]['fields'], 'T predecessor')
    prefix = ''.join('|' + k + '=' + str(anchor[k]) for k in keys)
    code = old['base'].copy()
    j = code.index('if {[llength $v] != 1} {error "OWNER_SIZE_end_history"}') - 1
    need(code[j] == 'set v [read_memory 0x400000a0 32 1]', 'history bracket')
    code[j:j] = ['if {$line ne "%s"} {echo "ISO_CHANGED %s $i$line"; error "ISO_SCOPE"}' %
                 (prefix, sn)] + instructions(sn)
    j = code.index('set prev $line')
    code.insert(j, 'if {$problem} {error "ISO_PUBLIC_MISMATCH"}')
    body = ('\n'.join(old['before'] + code + old['after']) + '\n').encode()
    need(not re.search(rb'(?im)\b(?:halt|resume|reset|program|load_image|write_memory|mww|mwh|mwb|exec)\b',
                       body) and body.count(b'read_memory ') == 44 + len(RUNS) and
         body.count(b'targets WS63.ap1') == 1 and b'DISC_META' not in body, 'read-only closure')
    return body


def shape(sn, full=False):
    owner, review, _ = d.helpers()
    old = prior(sn, owner, review)
    need(a.provenance(sn) == layout['provenance'][sn], 'signed anchors changed')
    if full:
        need(json.loads(json.dumps(a.dwarf(sn))) == F, 'DWARF reproduction')
    witness = review.plans[sn]
    signed = layout['provenance'][sn]
    need(witness['bytes_per_point'] == 423 and witness['read_ops_per_point'] == 44, 'base shape')
    need(witness['reads'][3]['expect'] == [26 if sn == G else 24], 'history')
    # The two current image witnesses are samples, separate from the previous full read.
    app = d.read(d.A / 'relay-pairs-post-guard-ap1-20261228' / sn / 'application.bin', signed['application'])
    for x in witness['reads'][:2]:
        pos = int(x['at'], 16) - 0x230000
        need(x['width'] == 8 and x['n'] == 32 and list(app[pos:pos + 32]) == x['expect'], 'image witness')
    extent = [(int(x['at'], 16), x['width'], x['n']) for x in witness['reads']]
    checks = [(r['address'], r['width'] * 8, r['count']) for r in RUNS]
    details = dict(fields=len(F), prior_ops=44, extra_ops=len(RUNS), reads=44 + len(RUNS),
                   bytes=423 + sum(v['size'] for v in F.values()), maximum_points=1 if sn == G else 3,
                   predecessor=old['history']['result'], historical_application=signed['application'],
                   historical_signed=signed['signed'], historical_elf=signed['elf'],
                   required_history=witness['reads'][3]['expect'][0], board=sn)
    return old, details, extent[:-2] + checks + extent[-2:]


def checked_config(sn, old, anchor, whitelist):
    script = config(sn, old, anchor)
    selected = [(int(addr, 16), int(w), int(n)) for addr, w, n in
                re.findall(rb'\[read_memory (0x[0-9a-f]+) (\d+) (\d+)\]', script)]
    need(selected == whitelist, 'non-whitelisted read')
    return script


def offline():
    result = {}
    for sn in G, T:
        old, details, whitelist = shape(sn, full=True)
        anchor = old['history']['rows'][-1]['fields'].copy()
        if sn == G:
            anchor.update(es_primary=0, es_primary_count=0)
        checked_config(sn, old, anchor, whitelist)
        result[sn] = details
    return dict(archived_only=True, current_devices_observed=False, fields_sha=LAYOUT_SHA, details=result, **NO)


def assess(sn, raw, review, reference):
    text = raw.decode('ascii', 'strict')
    need(text.endswith('shutdown command invoked\n') and text.count('shutdown command invoked') == 1 and
         'DISC_META' not in text and 'G_UART' not in text, 'incomplete or foreign transcript')
    need('ISO_CHANGED' not in text and 'ISO_PUBLIC_MISMATCH' not in text, 'unmatched extension')
    original = review.inspect(sn, text, 0)
    points = original['rows']
    need(len(points) == (1 if sn == G else 3) and original['stopped'] == (sn == G), 'original boundary')
    markers = [line for line in text.splitlines() if line.startswith(('OWNER_', 'CODE_', 'ISO_'))]
    need(markers.pop(0) == 'CODE_BEGIN=running', 'start')
    fail = []
    for i, row in enumerate(points):
        prefix, *numbers = markers.pop(0).split('|')
        need(prefix == 'ISO_POINT %s %d' % (sn, i) and len(numbers) == len(ORDER), 'partial or wrong point')
        need(markers.pop(0).startswith('OWNER_POINT %s %d|' % (sn, i)), 'missing adjacent owner')
        need(row['fields'] == reference, 'predecessor drift')
        vals = {}
        for k, n in zip(ORDER, numbers, strict=True):
            m = F[k]['check']
            maximum = ((1 << (F[k]['size'] * 8)) - 1 if m in ('history', 'stop', 'watch') else
                       2 if m == 'worker_or_zero' else 1)
            need(re.fullmatch(r'0|[1-9][0-9]{0,9}', n) and int(n) <= maximum, 'invalid projected scalar ' + k)
            vals[k] = int(n)
            low, high = limits(sn, k)
            if not low <= vals[k] <= high:
                fail.append(k)
        fail.extend(special(sn, vals))
        row['projected'] = vals
        row['indicators'] = dict(
            tl_header_null=(vals['tl_empty'] == 0), connection_header_null=(vals['conn_empty'] == 0),
            module_header_present=(vals['cs_registered'] == 0),
            manager_idle=(vals['scan_active'] == 0), stop_callback_state=vals['app_mailbox_seek_stopped'],
            retained_watch_count=sum(vals['ssap_bindings_%d_watching' % i] for i in (0, 1)),
            binding0_host_relation=vals['ssap_bindings_0_task'],
            no_tx_reservations_observed=not any(
                vals['tx_path_slots_%d_%s' % (i, attr)] for i in (0, 1) for attr in ('node', 'buffer', 'state')),
            no_rx_packet_observed=not any(vals['rx_packets_%d_used' % i] for i in range(20)))
        if i and vals != points[i - 1]['projected']:
            fail.append('changed public ownership')
        if 'rtc' in row['review']:
            fail.append('rtc')
    need(markers == (['OWNER_STOP %s 0' % sn] if sn == G else []) + ['CODE_END=running'], 'trailing markers')
    return dict(sn=sn, samples=points, unresolved=fail, original_result=original['result'],
                original_stop=original['stopped'], log_sha256=d.sha(raw),
                diagnosis='faulted watch remains' if sn == G else 'T predecessor comparison',
                sampled_masks_only=True, non_atomic=True, **NO)


def destination(sn):
    need(sn in (G, T), 'board')
    return d.A / ('relay-due-isolation-' + sn + '-20261228')


def bracket(end, prev, begin, stamps, hz):
    """RTC low word versus two host observations. Bound the ambiguity before subtracting."""
    minimum, maximum = stamps[0] - prev[-1], stamps[-1] - prev[0]
    low, high = minimum * hz // 10**9, (maximum * hz + 10**9 - 1) // 10**9
    observed = (begin - end) & U32
    valid = (30000 <= hz <= 35000 and 0 < minimum <= maximum and
             maximum * 35000 < (U32 + 1) * 10**9 and 0 < low <= observed <= high <= U32)
    return dict(hz=hz, observed=observed, low=low, high=high, matches=valid,
                minimum_ns=minimum, maximum_ns=maximum)


def qualified_stop():
    """Keep the archived 32768 Hz failure. Permit only a separate read-only investigation."""
    stop = pin(HERE / 'stopscan.py', STOP_SHA)
    command = stop.replay(stop.command_plan(), stop.COMMAND)
    need(d.read(stop.COMMAND / 'report.json', COMMAND_SHA) == d.json_bytes(command) and
         command['single_host_write'] and command['uart']['isolated_ok'], 'missing stop receipt')
    before, g = d.verify('before'), d.verify('after')
    need(d.sha(d.json_bytes(g)) == AFTER_SHA and g['observation_checks'] == [NOMINAL_FAILURE] and
         g['original_result'] == 'needs_review' and not before['observation_checks'] and
         before['owner_sample_ns'][-1] < command['started'] < command['closed'] < g['owner_sample_ns'][0] and
         len(g['rows']) == 1 and g['rows'][0]['metadata']['stop'] == 1 and
         g['rows'][0]['metadata']['active'] == 0 and g['rows'][0]['metadata']['received'] == 15,
         'unexpected archived stop observation')
    # Prior boot values corroborate scale only. They do not identify the current boot.
    clocks = []
    for fn, sha in (
        ('control-relay-due-g305-20261217-r1/23121305.uart.bin',
         'ad7bcf6983a534d8292142c3058a3d82d7f8d0a4f9de6eef8dafacc027d5b20e'),
        ('relay-due-window-20261217/board/new/23121305/solo.uart.bin',
         '1d4699237fe07364399380552425fc265dbcf77309d22702a1252eded85d0ae4')):
        hz, = re.findall(rb'\bclock_hz=(\d+)\b', d.read(d.A / fn, sha))
        clocks.append(int(hz))
    older = prior(G, *d.helpers()[:2])
    spans = [(older['history']['rows'][-1]['end'], older['stamps'], before),
             (before['rows'][-1]['end'], before['owner_sample_ns'], g)]
    review = [[bracket(end, prev, later['rows'][0]['begin'], later['owner_sample_ns'], hz)
               for hz in [32768, *clocks]] for end, prev, later in spans]
    need(all([r['matches'] for r in row] == [False, True, True] for row in review),
         'no independent historical rate support')
    return g, review


def plan(sn):
    old, details, whitelist = shape(sn)
    g, review = qualified_stop()
    if sn == G:
        ref, times = g['rows'][0], g['owner_sample_ns']
    else:
        ref, times = old['history']['rows'][-1], old['stamps']
    anchor = ref['fields']
    cfg = checked_config(sn, old, anchor, whitelist)
    data = dict(scope='non-atomic public diagnostic projection only', observations=details, serial=sn,
                discovery_after=d.sha(d.json_bytes(g)), discovery=DISC_SHA, old=d.HISTORY, driver=d.DRIVERS,
                stop_script=STOP_SHA, stop_command=COMMAND_SHA, nominal_failure=g['observation_checks'],
                other_boot_rates=review,
                fields=LAYOUT_SHA, generator=SOURCE_SHA, script=d.sha(d.read(SELF)), config=d.sha(cfg),
                required_prior=anchor, reference_end=ref['end'], reference_ns=times,
                g_observation_ended_ns=g['owner_sample_ns'][-1], output=str(destination(sn)), **NO)
    return data, cfg


def argv(sn):
    return [str(d.HS / 'openocd'), '-s', str(d.HS), '-f', str(destination(sn) / 'readback.cfg')]


def state(fd, owner, watch, sn, pid=None):
    # Same exact identity, two-probe and six-node exclusion as d.state(). The
    # original helper hardcodes G during capture. Only that role varies here.
    need(sn in (G, T), 'observer board')

    def exclusive():
        need(os.path.samestat(os.fstat(fd), d.A.stat()), 'directory identity')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True

    def who(paths):
        need(all(stat.S_ISCHR(os.stat(p).st_mode) for p in paths), 'device type')
        result = subprocess.run(['/usr/bin/fuser', *paths], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return result.returncode, result.stdout

    proof = watch.snapshot_from(lambda: d.inventory(owner), exclusive, who)
    topo = ''.join(f'{port} {name} ' + (Path('/sys/bus/usb/devices') / port / name).read_text()
                   for port in ('7-1.1', '7-1.2') for name in ('busnum', 'devnum', 'idVendor', 'idProduct'))
    bridges = list(owner.extra)
    holders = watch.device_owners(bridges, *who(bridges))
    owner.compare(proof, topo, holders, serial=sn if pid is not None else None, observer_pid=pid)
    return dict(stamp=time.monotonic_ns(), live=proof, topology=topo, bridge=holders)


def clock_check(result, specs, stamps):
    point = result['samples'][0]
    args = specs['reference_end'], specs['reference_ns'], point['begin'], stamps
    current = bracket(*args, point['projected']['boot_hz'])
    if not (stamps[0] > specs['g_observation_ended_ns'] and current['matches']):
        result['unresolved'].append('counter/host brackets inconsistent or ambiguous')
    result.update(counter=current, nominal=bracket(*args, 32768), owner_sample_ns=stamps)


def verify(sn, recording=False):
    out = destination(sn)
    specs, cfg = plan(sn)
    need(d.read(out / 'plan.json') == d.json_bytes(specs) and d.read(out / 'readback.cfg') == cfg,
         'read plan changed')
    for name, h in (('isolation.py', specs['script']), ('fields.py', SOURCE_SHA), ('layout.json', LAYOUT_SHA)):
        d.read(out / name, h)
    owner, review, _ = d.helpers()
    start, during, end = (d.load(out / n) for n in ('before.json', 'during.json', 'after.json'))
    need(start['argv'] == argv(sn) and start['config'] == specs['config'], 'command')
    stamps = ownership(sn, owner, start, during, end)
    report = assess(sn, d.read(out / 'probe.log'), review, specs['required_prior'])
    clock_check(report, specs, stamps)
    report.update(observer_pid=end['pid'], evidence={name: d.sha(d.read(out / name)) for name in
                  ('plan.json', 'readback.cfg', 'before.json', 'during.json', 'after.json',
                   'isolation.py', 'fields.py', 'layout.json')})
    if recording:
        d.save(out / 'report.json', report)
    need(d.read(out / 'report.json') == d.json_bytes(report), 'different review')
    return report


def capture(sn, digest):
    need(sys.flags.isolated and sys.dont_write_bytecode and __debug__ and
         not any(k in os.environ for k in ('WS63_DEVICES', 'OPENOCD_SCRIPTS', 'LD_PRELOAD')),
         'isolated reviewed environment')
    specs, cfg = plan(sn)
    need(d.sha(d.json_bytes(specs)) == digest, 'plan mismatch')
    for name, checksum in d.DRIVERS.items():
        d.read(d.HS / name, checksum)
    out = destination(sn)
    need(out == out.resolve() and not out.exists() and not out.is_symlink(), 'already attempted')
    owner, _, watch = d.helpers()
    fd = os.open(d.A, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        state(fd, owner, watch, sn)
        out.mkdir(mode=0o700)
        d.save(out / 'plan.json', specs)
        d.save(out / 'readback.cfg', cfg)
        for name, h in (('isolation.py', specs['script']), ('fields.py', SOURCE_SHA), ('layout.json', LAYOUT_SHA)):
            d.save(out / name, d.read(LAYOUT if name == 'layout.json' else HERE / name, h))
        cmd = argv(sn)
        initial = state(fd, owner, watch, sn)
        d.save(out / 'before.json', dict(state=initial, argv=cmd,
                                         config=d.sha(d.read(out / 'readback.cfg', specs['config']))))
        need(initial['stamp'] > specs['g_observation_ended_ns'] and
             0 < initial['stamp'] - specs['reference_ns'][0] < (U32 * 10**9 // 35000), 'prior ordering')
        log = out / 'probe.log'
        with log.open('xb') as sink:
            proc = subprocess.Popen(cmd, cwd=d.HS, stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.STDOUT)
            try:
                for _ in range(100):
                    if proc.poll() is not None:
                        break
                    if b'CODE_BEGIN=running' in log.read_bytes():
                        sample = state(fd, owner, watch, sn, proc.pid)
                        need(proc.poll() is None, 'lost observer')
                        d.save(out / 'during.json', sample)
                        break
                    time.sleep(.01)
            finally:
                status = proc.wait()
                d.save(out / 'after.json', dict(status=status, pid=proc.pid, state=state(fd, owner, watch, sn)))
            need((out / 'during.json').is_file(), 'missing live observer')
        return verify(sn, recording=True)
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    sub.add_parser('offline')
    for name in ('plan', 'verify', 'capture'):
        p = sub.add_parser(name)
        p.add_argument('board', choices=[G, T])
        if name == 'capture':
            p.add_argument('--reviewed-read-plan', required=True)
    args = parser.parse_args()
    if args.operation == 'offline':
        report = offline()
    elif args.operation == 'plan':
        specs, _ = plan(args.board)
        report = dict(plan=specs, digest=d.sha(d.json_bytes(specs)))
    elif args.operation == 'verify':
        report = verify(args.board)
    else:
        report = capture(args.board, args.reviewed_read_plan)
    sys.stdout.buffer.write(d.json_bytes(report))
    if report.get('unresolved'):
        raise SystemExit(2)


if __name__ == '__main__':
    main()
