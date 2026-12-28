"""Independent, sealed fault-isolation check for the single MEMBER_EVENTS window.

The offline layout action reads the frozen plan, operator and historical sources
only. It does not inspect an active capture or authorize a probe operation.
"""
import argparse
import fcntl
import hashlib
from functools import reduce
from operator import or_
from types import SimpleNamespace
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode = True
SELF = Path(__file__).resolve()
PEER = SELF.parent
# The one permitted reread is closed. For offline replay verify the actual
# operator archived before the AC2_ORDER media changes, not today's verifier.
RELEASE = PEER.parents[2]/'artifacts/ws63-audio/hi3372-ac2-order-setup-20261228/install-release/tools/ws63_audio/hi3372_peer'
READER = '94914a8477872afda310120bbcd3c3f1ec5435ffd0f85eaa362f4e8781e1c46b'
sys.path.insert(0, str(PEER))
import media_stages_exit as legacy
from media_stages_exit import o, fields, need

TRIAL = o.ART/'hi3372-member-events-20261228'
OUT = o.ART/'hi3372-member-events-isolation-20261228'
REVIEW = o.ART/'hi3372-member-exit-review-20261228'
OLD = o.ART/'hi3372-rx-label-snapshot-review-20261228'
PLAN = '92baad4d023ffed6ba9fb1d9395eb26d45269b0be4f05055458a5339f491e4e4'
ENTRY = '9f79e6d5b36408274127c9dd432af0f4a7ce5ade901bea9e89ac003429f42d2c'
TCL = '58441a6d54ca9ad754c4ba554e0662a62b06d8afc0ad585165184a8a19a71e84'
TEMPLATE = 'ba7428e47e39a3d5c3ce7a9996a9ada6cac24f2223ffc060f6c9ec6e301dd12f'
PROGRAM = 'afff09c2ecf2de51f4ba1a63b12cb4a6c7e0ad5c48594d770d9925570bccc516'
SIGNED = '37b3b44bf042a2d1f2be18b699c4a9a87e7664054220054d5a63a8a6c57ed623'
ELF = 'ca7f32a8456458f6d06ec00d68d58e1ed00645a2975c9cf5c96c5291ad2c16cd'
FULL = '662cdc3b176142955022926f767a785470926c15ff1d1032ab64973fa514cd36'
EXTRA = {'member-events': ('hi3372_pcm_event_record', 0x60008a2c, 96),
         'early-owner': ('hi3372_early_owner', 0x60011918, 1440)}
PROBE = 'F35E19CFB4F465E2EED7E97A8CEE09F0'
SEAL = '26f9f12d4f87313e9aa12f122352bc492bc66daca2e156236c950494b8a31848'
SETUP_SEAL = 'fe44961c813586854363c62b2fb5892f3e3f3fc4ab2258f2242169a06c246ea1'
DECODE = '03be0bbdc8a26555b7e8d716d0db5545c423e572b93261620ba2fae39c7ae0d3'
G_RECEIPT = '1b00d6990a31a2a09f18191f55a6f2fa7804f01b48808942f7a7e9277299904d'
T_RECEIPT = '99ecebacda3bed766cf692bc9b156c7c038bf89d4c371627e6ca223ad9d69c55'
PARKED = TRIAL/'observed-3372'
RESULT = o.ART/'hi3372-member-events-result-20261228/raw-decode.json'


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _file(path, expected=None):
    need(path.is_file() and path.resolve() == path and path.stat().st_nlink == 1,
         'missing, redirected or shared file '+path.name)
    data = path.read_bytes()
    need(expected is None or _sha(data) == expected, 'changed '+path.name)
    return data


def _declarations(program):
    start = program.index(b'set objects {\n')
    return program[start:program.index(b'\n}\n', start)+3]


def _rows(text):
    rows = {}
    for line in _declarations(text).decode('ascii').splitlines()[1:-1]:
        match = re.fullmatch(r' +([\w-]+) +(\w+) +(0x[0-9a-f]{8}) (\d+)', line)
        need(match, 'unexpected object declaration')
        key, name, address, size = match.groups()
        need(key not in rows, 'duplicate object')
        rows[key] = (name, int(address, 16), int(size))
    expected = o.layout() | EXTRA
    need(len(rows) == 48 and list(rows) == list(expected) and
         all(rows[k][::2] == v[::2] for k, v in expected.items()) and
         all(rows[k] == v for k, v in EXTRA.items()), 'wrong G read set')
    regions = sorted((a, a+n) for _, a, n in rows.values())
    need(0x60000000 <= regions[0][0] and regions[-1][1] <= 0x60020000 and
         all(left[1] <= right[0] for left, right in zip(regions, regions[1:])) and
         sum(n for _, _, n in rows.values()) == 20971, 'bad member read extent')
    return rows


def _program():
    """Reuse the exact earlier lease, read, comparison and release paths."""
    original = _file(OLD/'records.tcl.template', TEMPLATE)
    operator = _file(TRIAL/'operator.tcl', TCL)
    _rows(operator)
    table = _declarations(operator)
    # The archive's old addresses must *all* be replaced, including 15 moves.
    expected = original.replace(o.RX_LABEL.name.encode(), TRIAL.name.encode())
    expected = expected.replace(o.member.ISOLATED.name.encode(), OUT.name.encode())
    expected = expected.replace(o.SIGNED.encode(), SIGNED.encode()).replace(_declarations(original), table)
    # Independently regenerate the isolation-only code from its pinned builder.
    window = legacy.ExitWindow(TRIAL, OUT, '', PLAN, ENTRY, 0)
    base = legacy._program(window)
    program = base.replace(o.SIGNED.encode(), SIGNED.encode()).replace(_declarations(base), table)
    need(_sha(program) == PROGRAM and program == expected and
         program.count(table) == 1 and program.count(SIGNED.encode()) == 1 and
         program.count(b'hi3372_debug_release') == 1 and
         not any(s in program for s in (b'chip_reset', b'PMU=', b'mww ', b'mwb ', b'write_memory')),
         'changed isolation program')
    return program


def layout():
    """Static validation independent of live state and of the future trial seal."""
    need(TRIAL == o.MEMBER == o.member.WINDOW and o.SELF == PEER/'media_observe.py' and
         legacy.SELF == PEER/'media_stages_exit.py' and o.g.PROBE == PROBE and
         (o.member.SIGNED, o.member.ELF, o.member.FULL) == (SIGNED, ELF, FULL),
         'wrong observer, trial or application')
    plan = json.loads(_file(TRIAL/'plan.json', PLAN))
    fields(plan, hi3372_trial=TRIAL.name, ws63_trial=TRIAL.name, g_entry_sha256=ENTRY,
           signed=SIGNED, elf=ELF, fangge_after=FULL, tcl_sha256=TCL, media_stages_version=6,
           member_events_version=1, early_owner_version=1, member_history_points=44, member_gap_us=80000,
           ws63_reused=True, ws63_deployment=o.RX_LABEL.name, hi3372_reused=False,
           controller=o.g.HI3372_CONTROLLER_PIN, role_order='FangGe G / WS63 23121309 T',
           retry=0, rounds=1, diagnostic_only=True, performance_eligible=False, same_boot_reuse=False)
    _file(o.member.SETUP/'work/hi3372_peer/media_observe.py', ENTRY)
    _file(RELEASE/'member_exit.py', READER)
    _file(PEER/'member_window.py', plan['member_profile_sha256'])
    _file(legacy.SELF, 'ddc5d34f3f5004f92031a1576bc7cbf6d2c5ac79a4cc83031129e297df7cb492')
    rows = _rows(_file(TRIAL/'operator.tcl', TCL))
    moved = [n for n, (_, addr, _) in o.layout().items() if rows[n][1] != addr]
    return dict(trial=TRIAL.name, plan_sha256=PLAN, signed=SIGNED, elf=ELF, tcl_sha256=TCL,
                program_sha256=_sha(_program()), objects=len(rows), objects_bytes=20971,
                code_witnesses=2, code_bytes=144, segments=50, moved=moved, read_started=False)


def _trace(raw, nonce, rows, idle, prior):
    """Match the ordered probe and 50 complete transfers, independent of folder naming."""
    text = raw.decode('ascii')
    need(re.fullmatch('[0-9a-f]{32}', nonce) and re.findall(r'serial=(\S+)', text) == [PROBE]
         and 'PMU=' not in text and 'Error:' not in text, 'wrong lease or probe')
    lines = text.splitlines()
    markers = [s for s in lines if s.startswith(('BEFORE=', 'AFTER=', 'STAGES_EXIT=', 'PEER_STAGE_OK=',
                                                'dumped ', 'Dump image success!', 'adapter speed: '))]
    state = r'=DMSTATUS 0x[0-9a-fA-F]+ authenticated 1 allrunning 1 allhalted 0(?: .*|$)'
    need(len(markers) == 107 and markers[0] == 'adapter speed: 100 kHz' and
         re.fullmatch('BEFORE'+state, markers[1]) and markers[2] == 'STAGES_EXIT='+nonce and
         markers[3] == 'adapter speed: 4000 kHz' and markers[-3] == 'adapter speed: 100 kHz' and
         re.fullmatch('AFTER'+state, markers[-2]) and markers[-1] == 'PEER_STAGE_OK=isolation',
         'missing running state, unexpected transfer count or incorrect operation order')
    sizes = [72, 72]+[n for _, _, n in rows.values()]
    for i, size in enumerate(sizes):
        need(re.fullmatch(r'dumped '+str(size)+r' bytes in \d+(?:\.\d+)?s .*', markers[4+i*2]) and
             markers[5+i*2] == 'Dump image success!', 'wrong transfer '+str(i))

    def timings(data):
        return re.findall(rb'(?m)^dumped \d+ bytes in (\d+(?:\.\d+)?)s ', data)
    traces = [tuple(timings(data)) for data in (idle, prior, raw)]
    need(len(set(traces)) == 3 and all(len(t) == 50 for t in traces), 'copied or incomplete read trace')
    return _sha(raw)


def _compare_records(rows, fresh, prior, receipt):
    """All objects and both live/expected code pairs must match the first parked bytes."""
    def same(name, size):
        v = fresh(name)
        need(len(v) == size and v == prior(name), 'different '+name)
        return _sha(v)

    hashes = {name+'_sha256': same(name+'.bin', z) for name, (_, _, z) in rows.items()}
    for core in ('acpu', 'bt'):
        live = same(core+'-live-code-info.bin', 72)
        need(live == same(core+'-expected-code-info.bin', 72), 'wrong code witness '+core)
        hashes[core+'_live_code_info_sha256'] = live
    need(len(hashes) == 50, 'incomplete comparison')
    fields(receipt, **hashes)
    return hashes


def _inventory(root, seal, count):
    """No manifest-supplied paths outside root, aliases, shared files or unchecked extras."""
    need(root.resolve() == root and root.is_dir() and re.fullmatch('[0-9a-f]{64}', seal),
         'missing pinned archive')
    manifest = root/'SHA256SUMS'
    lines = _file(manifest, seal).decode('utf-8').splitlines()
    indexed = {}
    for line in lines:
        want, name = line.split('  ', 1)
        name = name.removeprefix('./')
        need(name and Path(name).as_posix() == name and not Path(name).is_absolute() and
             '..' not in Path(name).parts and re.fullmatch('[0-9a-f]{64}', want), 'invalid manifest row')
        indexed[root/name] = want
    actual = {p for p in root.rglob('*') if p != manifest and (p.is_symlink() or not p.is_dir())}
    need(len(lines) == len(indexed) == count and set(indexed) == actual, 'incomplete archive inventory')
    for p, digest in indexed.items():
        need(p.is_file() and p.resolve() == p and p.stat().st_nlink == 1, 'redirected evidence '+p.name)
        with p.open('rb') as source:
            need(hashlib.file_digest(source, 'sha256').hexdigest() == digest, 'changed evidence '+p.name)


def _isolation_names(rows, *, final):
    names = {key+'.bin' for key in rows}
    names.update(f'{core}-{kind}-code-info.bin' for core in ('acpu', 'bt') for kind in ('live', 'expected'))
    names.update(('operation.json', 'records.tcl', 'records.log', 'records-console.log'))
    if final:
        names.update(('result.json', 'isolation.json'))
    return names


def _compare_snapshot(prior, rows, read, parked, idle_log):
    """Independent reader over a new folder, the parked originals and the earlier idle trace."""
    operation = read('operation.json')
    op = json.loads(operation)
    need(set(op) == set(prior) | {'nonce', 'entry_sha256', 'program_sha256'}, 'unexpected lease fields')
    fields(op, **prior, entry_sha256=READER, program_sha256=PROGRAM)
    need(read('records.tcl') == _program(), 'different reader')
    fields(prior, trial=TRIAL.name, plan_sha256=PLAN, serial=PROBE, objects=48, code_witnesses=2,
           quarantine=True, normal_release=False, media_pass=False, same_boot_reuse=False,
           snapshot_verified=False)
    receipt = parked('result.json')
    need(_sha(receipt) == prior['prior_receipt_sha256'], 'different parked receipt')
    log = _trace(read('records.log'), op['nonce'], rows, idle_log, parked('records.log'))
    hashes = _compare_records(rows, read, parked, json.loads(receipt))
    return hashes, dict(prior, snapshot_verified=True, snapshot_log_sha256=log,
                        operation_sha256=_sha(operation), probe_exit=0)


def _reference(plan):
    """Run the previously sealed RX_LABEL predicate verbatim against its unchanged T build."""
    review = o.ART/'hi3372-rx-label-exit-review-20261228'
    _inventory(review, 'ec8213231c88b07469f0ca5abbb5269212fbb7e04567f6b7279825e200426012', 4)
    spec = importlib.util.spec_from_file_location('_rx_label_fault', review/'fault_shape.py')
    orig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(orig)
    t = o.stock.RX_LABELLED
    fields(plan, ws63_elf=t.elf, ws63_signed=t.signed, ws63_package=t.package)
    manifest = json.loads(_file(t.build/'manifest.json', t.manifest))
    symbols = manifest['files']['symbols.txt']['sha256']
    edges = orig.linked_edges(_file(t.build/'ws63-audio.elf', t.elf), _file(t.build/'symbols.txt', symbols),
                              t.elf, symbols)
    return orig, edges


def _legacy_fault(evidence, active, plan):
    orig, edges = _reference(plan)
    labels, coverage = orig.rx_observation(evidence, active, plan)
    return orig.fault_shape(evidence, active, edges), labels, coverage


def _predispatch_fault(r, active, pcs):
    """Only MEMBER_EVENTS. Preserve the RX_LABEL 2f4b9d1a G and retirement checks.

    This T generation balances 99 public submissions with 98 actual dispatches
    and one cancellation before dispatch. No native ticket is assigned to it.
    """
    import tx_retire_track as track
    fields(r,normal_release=False,same_boot_reuse=False,media_pass=None,performance_eligible=False,
           owner=[1,1,0,1],errors={'order':'incomplete first two A4 calls or member return'})
    fields(r['fangge_checks'],same_member=True,open_member=True,dual_path=True,start_reply=True,
           reverse_start=True,suite_binding=True,suite_both_ac2=True,suite_both_ac1=False,
           first_order=False,retired=False,member_credit=False,credit_snapshot=False,stop=False)
    fields(r['terminal_loss'],fault_remove=True,quarantine=True,a4_reconciled=True,disposition='not_exercised')
    fields(r['opening'],released=0,member_retired=0,pending=0)
    fields(r['paths'],ready=True,retired=False,pending=0,conflicts=0)
    fields(r['fault_owners'],same_member=True,both_cancelled=True,group_counts=[0,0],list_empty=True,
           flags=dict(stop=True,cancel=True,invalid=False))
    fields(r['reverse'],generation=1,conn=1,phase=5)
    n=r['fangge']['accepted']
    need(type(n) is int and n==69,'different G acceptance span')
    fields(r['fangge'],generation=1,conn=1,member=162,retired=0,fault=1,valid=0,balanced=False,
           generated=n,callbacks=0,consumed=0,tx_indices=list(range(n)),initial_credit=16)
    fields(r['media_completions'],seen=n+2,foreign=2,accepted=n,member_events=n,returns=n,raw_total=n,
           paired=n-1,applied=n-1,conflict=1,balanced=False)
    fields(r['loss_tail'],checked=1,returned=1,first_bad=0,reconciled=True)
    tail=r['credit_tail']
    fields(tail,consistent=True,order='down_before_event',delta_observed=True,down_reason=16,
           ordinal=n,raw_total=n,last_count=1,down_count=1)
    for key,index,pending,events in (('down',2*n-1,1,n-1),('before',2*n,1,n),('after',2*n+1,0,n)):
        fields(tail['samples'][key],order=index,flags=171,pending=pending,credit=16-pending,row_conn=65535,
               row_state=0,member_events=events,raw_total=events,returns=n-pending)
    fields(r['boundary'],complete=True,identity=dict(generation=1,conn=1,member=162,set=8,slot=0))
    samples=r['boundary']['samples']
    auth=tuple(samples[k]['authorized'] for k in ('source_linked','duplex_exit','local_stop_exit','peer_stop_exit'))
    need(auth in ((1,0,0,0),(1,1,1,0)), 'unreviewed authority edge')
    for i,key in enumerate(('source_linked','duplex_exit','local_stop_exit','peer_stop_exit')):
        fields(samples[key],phase=i+1,authorized=int(auth[i]),linked=1,stopping=int(i>=2),stopped=0,
               entries=0,in_flight=0,global_credit=16,generation=int(i>0),member=162 if i else 0)
    fields(r['methods'],generation=1,conn=1,member=162,started=1,stopped=0,closed=0,
           remote_stop=0,stop_submit_confirmed=False)
    fields(r['methods']['stop'],responses=0,rc=0 if auth[2] else 0xffffffff)

    w=r['ws63']
    fields(w,rxpd_accounted=True,boundary_accounted=True,length_accounted=True)
    end,=w['END']
    run,=w['FAULT_SOURCE_RUN']
    ledger,=w['TX_LEDGER']
    final=w['fault_tx_final']
    rec=final['record']
    import media_evidence as media
    # Independent public and native totals. Reject the earlier post-dispatch
    # case and any attempt to move an unconfirmed ticket to "completed".
    need(final == media.fault_tx_final(active), 'different T public retirement input')
    fields(final, accounted=True, native_retired=True, public_balanced=True, same_source=True,
           cancelled_before_dispatch=1)
    fields(rec, version=1, parent=1, session=1, generation=1, slot=0, initial_used=0,
           submitted=99, dispatch=98, invalid=0, completed=0, unconfirmed=98,
           expired=0, cancelled=1, failed=0, irq=0)
    fields(end,node=2,fault=-8,submitted=99,skipped=0,rejected=0,received=0,bad=0,duplicate=0,
           sent=0,tx_error=99,consumed=0,zero=0,irq=0)
    fields(run,version=1,parent=1,session=1,generation=1,slot=0,period_us=10000,fault=-8,generated=99,
           first_index=0,last_index=98,stop_kind=4,clock_errors=0,dropped=0,capacity=2,irq=0,
           captured_us=rec['captured_us'])
    t = rec['dispatch']
    fields(w['RXPD_SCOPE'][0], generation=1, handle=1, descriptors=116, missing=0, overflow=0, irq=0)
    fields(track.old.row(active,'TX_RESIDENCY_ORIGIN','generation source_generation ticket valid'),
           generation=1,source_generation=1,ticket=t,valid=1,irq=0)
    fields(ledger,generation=1,valid=1,submitted=t,programmed=t,returned=t,collected=t,
           free=2,queued=0,inflight=0,done=0,cancelled=0,expired=0,security=0,irq=0)
    fields(track.old.row(active,'TX_RAW_SCOPE','generation returned overflow'),generation=1,returned=t,overflow=0)
    rows=track.decode(active,dict(parent=1,source=1,epoch=1,handle=1),t)
    need(all(a['event']<b['event'] for a,b in zip(rows,rows[1:])) and
         (rows[0]['event'], rows[-1]['event'], rows[-1]['retire_event']) == (14,111,112) and
         rows[-1]['event']-rows[0]['event']+1==t and
         all(x['retire_event']<w['RXPD_SCOPE'][0]['descriptors'] for x in rows) and
         all(x['flags']==255 for x in rows) and
         all(sum(x['observed']==k for x in rows)==ledger[k] for k in track.old.BINS),
         'unreviewed track, bins or owner')
    fields(ledger,last8=rows[-1]['r8'],last10=rows[-1]['r10'])
    prefix=b'[AUDIOPCM] TX_RAW_SOURCE '
    sources=[track.old.row(line,'TX_RAW_SOURCE','slot pc context samples b13_00 b13_01 b13_10 b13_11 or8 or10')
             for line in active.splitlines(keepends=True) if line.startswith(prefix)]
    need(len(sources)==active.count(prefix)==1,'unexpected retirement sources')
    for i,part in enumerate((rows,)):
        fields(sources[i],slot=i,pc=pcs[i],context=2*i,samples=len(part),b13_00=len(part),
               b13_01=0,b13_10=0,b13_11=0,or8=reduce(or_,(v['r8'] for v in part)),
               or10=reduce(or_,(v['r10'] for v in part)),irq=0)
    fields(r['tx_selection'],complete=True,handle=1,epoch=1,scope=dict(parent=1,generation=1,count=4,irq=0))
    for row,start in zip(rows[:4],r['tx_selection']['samples'],strict=True):
        fields(start,ticket=row['ticket'],event=row['event'],retire_delta=row['retire_delta'])
        fields(start['descriptor'],pd=row['pd'])
        fields(start['installed'],head=row['head'])
        fields(start['words'],pc=pcs[0],ctx=0,r8=row['r8'],r10=row['r10'],retire_event=row['retire_event'])
    drained='native tx rx associated queued inflight rx_used txpd buffers tx_queued tx_inflight tx_done parent_alive'
    service=track.old.row(active,'SERVICE_CHANNEL_FAULT_RETIRED',
                          'generation epoch fault native_fault owner_fault state native_retired '+drained,'CTRL')
    fields(service,generation=1,epoch=1,fault=-8,native_fault=-9,owner_fault=0,state=6,native_retired=1,
           irq=0,**dict.fromkeys(drained.split(),0))
    fields(track.old.row(active,'PARENT_MATERIAL_RETIRED','generation fault cleared','CTRL'),
           generation=1,fault=-9,cleared=1,irq=0)
    fields(track.old.row(active,'PARENT_AUTH_RETIRED','generation fault notification_error','CTRL'),
           generation=1,fault=-9,notification_error=0,irq=0)
    need(b'RF_COMPARE' not in active and b'PCMRF' not in active,'crossed later comparison')
    rearm,=w['REARM_RETIRED']
    fields(rearm,session=1,parent=1,fault=-8,submitted=99,received=0,tx_used=0,
           rx_used=0,credits=2,core_generation=2,irq=0)
    custody,=w['RX_CUSTODY']
    fields(custody,parent=1,result=0,binds=1,unbinds=1,active_bindings=0,borrowed=0,queued=0,
           used=0,quarantined=0,invalid=0,saturated=0,irq=0)
    need(r['ws63_pools']==dict(parent=1,tx_used=0,rx_used=0,credits=2,native_rx=0,txpd=0,
         buffers=0,queued=0,inflight=0,completed=0,irq=0),'unsettled T pools')
    return dict(g_accepted=n, g_authority=list(auth), t_submitted=99, t_returned=t,
                t_before_dispatch_cancelled=1, t_after_dispatch_cancelled=0,
                t_unconfirmed=98, t_accounted=True, t_public_balanced=True,
                normal_release=False, same_boot_reuse=False, media_pass=False,
                snapshot_verified=False, quarantine=True)


def _retired_g(fetch):
    fields(o.g.decode_connection(fetch('connection')), phase_name='disconnected', connected=1,
           disconnected=1, generation=1, connected_generation=1, conn_id=1, disconnect_id=1,
           address_sdk=o.T_ADDRESS, unmatched_callbacks=0, cleanup_timeout=0, disconnect_reason=16)
    for key, decode in (('services', o.g.decode_services), ('configuration', o.g.decode_configuration),
                        ('source-identity', o.g.source_record)):
        row = decode(fetch(key))
        fields(row, generation=1, active=0)
        need(row.get('connection', row.get('conn')) == 1, 'different G service owner')
    fields(o.g.native_group_record(fetch('native-group')), initialized=True, generation=1,
           connection=1, phase=8, set=8, creates=1, removes=1, wrong=0, host_new=1, host_gone=1)
    fields(o.g.native_member_record(fetch('native-member')), initialized=True, generation=1,
           connection=1, set=8, label=0, handle=162, create_rc=0, last_state=2, up=1, down=1,
           failed=0, last_reason=16, foreign=0, host_linked=1, host_clear=0)
    fields(o.g.native_open_record(fetch('native-open')), generation=1, connection=1, pending=0,
           opened=1, member_up=1, invalid=0, released=0, member_retired=0)
    fields(o.g.host_path_record(fetch('host-paths'), guarded=True), generation=1, connection=1,
           set=8, label=0, handle=162, ready=True, retired=False, pending=0, conflicts=0)


def _saved_readout(stage, info, rows):
    folder = o.outdir(TRIAL, stage)
    receipt = o.get(folder/'result.json')
    fields(receipt, **info, stage=stage, confirmed=True, snapshot_verified=True, snapshot_exit=0,
           snapshot_log_sha256=o.log_proof(folder, stage))
    need('record_decode_error' not in receipt, 'incomplete G decode')
    # Reproduce the two witnesses from the sealed G application and the
    # previous same-controller quarantine. Offline checks never require a probe.
    acpu = _file(TRIAL/'flash3372/after.bin', FULL)[o.g.CODE_INFO]
    bt = _file(o.member.ISOLATED/'bt-live-code-info.bin',
               '6b4fec7cecd0a5ff132414ea29d521d9792956614b0bd6ef520afd0dce17bc5e')
    for core, witness in (('acpu', acpu), ('bt', bt)):
        need(len(witness) == 72 and _file(folder/(core+'-live-code-info.bin')) ==
             _file(folder/(core+'-expected-code-info.bin')) == witness, 'different '+core+' image')
        fields(receipt, **{core+'_live_code_info_sha256': _sha(witness)})
    for key, (_, _, size) in rows.items():
        data = _file(folder/(key+'.bin'), receipt[key+'_sha256'])
        need(len(data) == size, 'wrong saved extent '+key)
        if stage == 'idle' and key in EXTRA:
            need(not any(data), 'stale '+key)
    o.g.read_objects(folder, o.g.CCM_SELECTOR_LAYOUT)
    if stage == 'idle':
        o.idle_state(folder)
    return receipt


def _install(plan):
    """Verify the loader, full G readback, earlier isolation and current T AP1 lease."""
    _inventory(o.member.ISOLATED, '55ea75e3a2d076c36217507bae1fb13776a071e3f99928c5685013e093b2246a', 56)
    proof, boot = TRIAL/'flash3372', TRIAL/'first-boot'
    before, after = _file(proof/'before.bin', o.FULL), _file(proof/'after.bin', FULL)
    size = o.member.SIZE
    need(len(before) == len(after) == o.G_SIZE and _sha(after[:size]) == SIGNED and
         after[size:] == before[size:], 'G signed application or retained tail')
    o.g.verify_loader_receipt(proof, before, after, o.G_SIZE)
    role = SimpleNamespace(full=FULL, span=o.G_SIZE, layout=o.g.CCM_SELECTOR_LAYOUT)
    boot_rx = o.g.normal_boot(boot, proof, role)
    fields(o.get(boot/'result.json'), same_session_install_readback=True, reset_issued=True,
           reset_acknowledged=True, capture_full=False)
    info = dict(trial=TRIAL.name, plan_sha256=PLAN, g_entry_sha256=ENTRY, tcl_sha256=TCL,
                hi3372_signed_sha256=SIGNED, hi3372_elf_sha256=ELF, controller_sha256=plan['controller'],
                serial=PROBE, flash_sha256=FULL, previous_sha256=o.FULL, signed=SIGNED, boot_rx=boot_rx,
                boot_sha256=o.sha(boot/'result.json'), events_sha256=o.sha(proof/'events.jsonl'))
    info.update(o.member.prior(o))
    info.update(o.t_install(TRIAL))
    fields(info, t_flash_sha256=plan['readback_309_expected'], t_signed_sha256=plan['ws63_signed'])
    return info


def _replay(fetch, uart, offset, plan):
    from early_owner import observe_peer
    active = uart[offset:]
    replay = o.analyse(fetch, active, ac2=True)
    reference, edges = _reference(plan)
    labels, _ = reference.rx_observation(replay, active, plan)
    fault = _predispatch_fault(replay, active, edges)
    replay.update(observe_peer(fetch, active, replay, replay))
    replay['errors'].update(replay['peer_errors'])
    replay['rx_labels'] = o.bind_labels(uart, offset, plan, replay['tx_selection'])
    fields(labels, complete=True, no_opportunity=False, ambiguous=0, irq=0,
           sampled_nonempty=5, paired_nonempty=5)
    need(labels == replay['rx_labels'], 'inconsistent T RX_LABEL replay')
    replay.update(trial=TRIAL.name, window_verified=True, plan_sha256=PLAN,
                  g_receipt_sha256=G_RECEIPT, t_receipt_sha256=T_RECEIPT)
    need(json.loads(json.dumps(replay)) == json.loads(_file(RESULT, DECODE)),
         'paired replay differs from sealed raw decode')
    return fault


def check():
    """Read only sealed prerequisites. No new snapshot or operation decision."""
    summary = layout()
    _inventory(TRIAL, SEAL, 206)
    _inventory(o.member.SETUP, SETUP_SEAL, 391)
    plan = o.get(TRIAL/'plan.json')
    o.no_abort(TRIAL)
    fields(o.get(TRIAL/'observe-exits.json'), fangge=0, ws63=0)
    need(o.read(TRIAL/'rf.exit').strip() == b'0', 'unfinished passive recording')
    fields(o.get(TRIAL/'passive-transition/result.json'), plan_sha256=PLAN, complete=True, restored=True)
    observation = TRIAL/'observe'
    o.t._check_fault_exit(observation, _file(observation/'result.json', T_RECEIPT), o.profile(TRIAL).full)
    uart, offset, quiet = o.t_window(TRIAL)
    need(quiet == 'connected_then_disconnected', 'no T disconnect')
    info = _install(plan)
    rows = _rows(_program())
    _saved_readout('idle', info, rows)
    info['idle_sha256'] = o.sha(o.outdir(TRIAL, 'idle')/'result.json')
    receipt = _saved_readout('retired', info, rows)
    fields(receipt, **o.window_witness(TRIAL, info, uart, offset), same_boot_reuse=False,
           g_parent_down=True, g_disconnect_reason=16, g_phase='disconnected', t_quiet=quiet)
    _file(PARKED/'result.json', G_RECEIPT)

    def fetch(name):
        return _file(PARKED/(name+'.bin'))

    _retired_g(fetch)
    result = _replay(fetch, uart, offset, plan)
    return dict(result, trial=TRIAL.name, manifest=SEAL, setup_manifest=SETUP_SEAL,
                plan_sha256=PLAN, prior_receipt_sha256=G_RECEIPT, t_receipt_sha256=T_RECEIPT,
                raw_decode_sha256=DECODE, serial=PROBE, objects=summary['objects'], code_witnesses=2)


def _review(mark):
    need(isinstance(mark, str) and re.fullmatch('[0-9a-f]{64}', mark), 'missing review SHA256')
    _inventory(REVIEW, mark, len(_file(REVIEW/'SHA256SUMS', mark).splitlines()))
    need(_file(REVIEW/'records.tcl.template', PROGRAM) == _program(), 'unreviewed reader')
    fields(o.get(REVIEW/'operator.json'), entry_sha256=_sha(_file(RELEASE/'member_exit.py',READER)), program_sha256=PROGRAM,
           plan_sha256=PLAN, archive_sha256=SEAL, setup_sha256=SETUP_SEAL, decode_sha256=DECODE)


def _prior(mark):
    _review(mark)
    result = check()
    need(result == o.get(REVIEW/'check-first.json'), 'changed offline gate')
    return dict(result, review_sha256=mark)


def _output(*, final, sealed=False):
    names = _isolation_names(_rows(_program()), final=final)
    if sealed:
        names.add('SHA256SUMS')
    need(OUT.resolve() == OUT and OUT.is_dir() and {p.name for p in OUT.iterdir()} == names and
         all(p.is_file() and p.resolve() == p and p.stat().st_nlink == 1 for p in OUT.iterdir()),
         'missing, extra or redirected isolation output')


def _compare(prior):
    return _compare_snapshot(prior, _rows(_program()), lambda n: _file(OUT/n),
                             lambda n: _file(PARKED/n), _file(o.outdir(TRIAL, 'idle')/'records.log'))


def verify(mark, *, sealing=False):
    """Host-only comparison of one independent operation and its complete file inventory."""
    prior = _prior(mark)
    _output(final=True, sealed=not sealing)
    if not sealing:
        seal = _sha(_file(OUT/'SHA256SUMS'))
        _inventory(OUT, seal, 58)
    hashes, proof = _compare(prior)
    fields(dict(result=o.get(OUT/'result.json'), isolation=o.get(OUT/'isolation.json')),
           result=hashes, isolation=proof)
    return proof if sealing else dict(proof, isolation_manifest=seal)


def _operator_static():
    """Operator only. Retain the installed tool, SDK, ELF, controller and AP1 checks."""
    for line in _file(o.member.SETUP/'armed.sha256').decode().splitlines():
        digest, name = line.split('  ', 1)
        path = Path(os.path.abspath(o.ROOT/name))
        need(not Path(name).is_absolute() and
             ('..' not in Path(name).parts or o.PINS.get(path) == digest), 'invalid frozen path')
        need(o.sha(path) == digest, 'changed armed input '+name)
    static = o.static_check(TRIAL)
    need(static['objects'] == _rows(_program()) and static['code_info'] == {'acpu':72, 'bt':72},
         'unverified installed objects')
    info = o.board_inputs(TRIAL, o.plan(TRIAL) | o.prior(TRIAL) | o.g_install(TRIAL))
    fields(o.get(PARKED/'result.json'), **info, **o.raw_witness(TRIAL, 'retired'))


def _owners():
    guard = o.ART/'hi3372-ccm-dual-window-20261216/check-owners.sh'
    _file(guard, '21dfa1e37421425f030dbece6add45306c1a919b852dd290700bf5e4e42942c7')
    subprocess.run(['bash', str(guard)], stdout=sys.stderr, check=True)
    o.g.require_free_retired_probe()


def _run_once(args, env, log):
    # Never kill a reader during its release sequence. A timeout is still a
    # failure, even if the process subsequently exits normally.
    with subprocess.Popen(args, env=env, stdout=log, stderr=subprocess.STDOUT,
                          start_new_session=True) as proc:
        try:
            rc = proc.wait(timeout=45)
        except subprocess.TimeoutExpired:
            proc.wait()
            raise
        need(rc == 0, 'probe failed, confirm return to running')


def reread(mark):
    """Only the operator may explicitly request this one read after independent review."""
    need(_sha(_file(SELF)) == READER,'archived reader is offline only')
    need(sys.flags.isolated and sys.dont_write_bytecode and Path.cwd() == o.ROOT and
         Path(__file__).absolute() == SELF == o.PEER/'member_exit.py' and
         OUT.resolve() == OUT == o.ART/'hi3372-member-events-isolation-20261228',
         'use python3 -I -B at the project root')
    _review(mark)
    with o.SELF.open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        o.absent(OUT.parent, OUT.name)
        prior = _prior(mark)
        fields(prior, snapshot_verified=False, quarantine=True, media_pass=False,
               normal_release=False, same_boot_reuse=False)
        _operator_static()
        program = _program()
        nonce = os.urandom(16).hex()
        env = dict(PATH=os.environ['PATH'], LANG='C', LC_ALL='C', PEER_STAGE='isolation',
                   READOUT=str(OUT), MEDIA_SIGNED=SIGNED, STAGES_EXIT=nonce)
        _owners()
        OUT.mkdir(mode=0o700)
        for core in ('acpu','bt'):
            name = core+'-expected-code-info.bin'
            with (OUT/name).open('xb') as f:
                f.write(_file(PARKED/name))
        script = OUT/'records.tcl'
        with script.open('xb') as f:
            f.write(program)
        operation = dict(prior, nonce=nonce, entry_sha256=_sha(_file(SELF)), program_sha256=PROGRAM)
        o.once(OUT/'operation.json', operation)
        args = o.g.probe_command(OUT/'records.log', script)
        with (OUT/'records-console.log').open('xb') as log:
            _review(mark)
            need(o.get(OUT/'operation.json') == operation and OUT.resolve() == OUT, 'changed operation')
            _file(script, PROGRAM)
            o.absent(OUT, 'records.log')
            _owners()
            try:
                _run_once(args, env, log)
            finally:
                _owners()
        _output(final=False)
        need(_prior(mark) == prior, 'changed trial or review')
        hashes, proof = _compare(prior)
        o.once(OUT/'result.json', hashes)
        o.once(OUT/'isolation.json', proof)
        need(verify(mark, sealing=True) == proof, 'fresh isolation mismatch')
        items = sorted(OUT.iterdir())
        need(len(items) == 58, 'unexpected output count')
        with (OUT/'SHA256SUMS').open('x') as f:
            for item in items:
                f.write(_sha(_file(item))+'  '+item.name+'\n')
        return verify(mark)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('layout','check','verify','reread'), nargs='?', default='layout')
    parser.add_argument('--review-sha256')
    args = parser.parse_args()
    mark = args.review_sha256
    if args.action == 'layout':
        result = layout()
    elif args.action == 'check':
        result = dict(_prior(mark) if mark is not None else check(), read_started=False,
                      program_sha256=PROGRAM, entry_sha256=_sha(_file(SELF)))
    elif args.action == 'verify':
        result = verify(mark)
    else:
        result = reread(mark)
    print(json.dumps(result, indent=2))
