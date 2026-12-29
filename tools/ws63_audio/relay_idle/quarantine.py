"""Offline DUE fault evidence and IDLE application-only maintenance receipts.

No device entry, authority, retry, media or PAIRS acceptance. Run at the project root.
The supplied site declaration and actual exclusion of peers are operator responsibilities.
"""
from hashlib import sha256
from pathlib import Path
from types import ModuleType
import os
import re

ROOT = Path.cwd()
HERE = ROOT/'tools/ws63_audio/relay_idle'
A = ROOT/'artifacts/ws63-audio'


def pinned(name, digest):
    p = HERE/name
    raw = p.read_bytes()
    if p.resolve() != p or sha256(raw).hexdigest() != digest:
        raise ValueError(name)
    module = ModuleType('archived_'+p.stem)
    module.__file__ = str(p)
    exec(compile(raw, str(p), 'exec'), vars(module))
    return module


solo = pinned('solo.py', '880330961e8027d15ffcc2b697aad4421a82b656cc14741b9fa588bc84a017c1')
w = pinned('due_watch.py', '9b4c71f93d3c2bf66123120a3ec250ad3ebc0f48374a1a728a8d87b9e33ad2ac')
snap = pinned(HERE.parent/'periodic_native_snapshot.py', '59e2a34e50995c8b8ce76862b1b4454c5b1f2f66d48ef61422fb997b0b467f76')
G, T = solo.PAIR
PREVIOUS = A/solo.WINDOW
R = A/'relay-idle-window-20261229'
S = R/'board'
TRIAL = A/'control-relay-idle-g305-20261229-r1'
M = S/'quarantine'
SDK = '88f13fddacb52329358aff26a17ba709dc1f0fcb9faaaa746930310ffcea016f'
WORK = '2cb13bd19c2c8ea5a961fcde450347778c0b72ba15ff6156e69c6cd4f3188989'
HIST = 'b991798edbb8fffb9528ea0381cbb136c4e4a5467e7a3e2ba5a5212d6dc8ec46'
PAIRS = '6fae8d6d718e9b0a1e44ff8bdd9d5bebc85bcf4e7605241565636172ddbac3f2'
LOADER = '15ec28cf80d6e88c3a336954297bb46f7e3e8a74bc9e6f69530be58f8cdddbee'
BASE, END = solo.BEGIN, solo.END
SIZE = END-BASE
PRE = dict(history=(0x400000a0, 4), partition=(0x200380, 256), application=(BASE, SIZE),
           tail=(END-4096, 4096), history_end=(0x400000a0, 4))
POST = {k:PRE[k] for k in ('history', 'application')}
SITE = 'current-305-301-exclusive-peer-isolated-no-other-operation-since-fresh-review'
FAIL = dict(pairs_failed=True, due_strict_failed=True, due_watch_retired=False, due_safe=False,
            old_boot_reuse=False, reset_authorized=False, install_authorized=False, media_authorized=False)
read, need, sha, decode, js = solo.read, solo.need, solo.sha, solo.decode, w.js


def digest(d):
    return sha(js(d))


def load(p):
    return decode(read(p))


def due(path):
    return w.z.a.sealed(w.z.a.DUE, w.z.a.TRACE, 'board/'+path)


def history(sn, name):
    return w.z.a.sealed(A/'relay-pairs-post-guard-ap1-20261228', HIST, sn+'/'+name)


def legacy():
    """Replay immutable evidence. Do not infer the disposition of any particular ticket."""
    w.z.a.sealed(A/solo.OLD, PAIRS, 'board/before-quiet/'+G+'/snapshot.json')
    need({p.name for p in (A/solo.OLD/'board').iterdir()} == {'inventory.json','before-quiet'}, 'PAIRS changed')
    rows = {}
    for sn in solo.PAIR:
        capture = w.z.a.sealed(A/'relay-due-worker-receipts-20261228', WORK, 'capture-'+sn+'.json')
        d = w.check(sn)
        need(js(d) == capture and d['count'] == 2 and d['strict_two_point_worker'] is False
             and d['calibrated']['matches'] is False and d['counts']['prior_post_covered'] is None
             and all(d['counts'][k] is True for k in ('idle_advanced','host_counts_advanced')), 'worker result')
        a,b = d['samples']
        for point in (a,b):
            o, q = point['owner'], point['iso']
            need(not point['scope_changed'] and not any(v for head in point['heads'] for v in head.values())
                 and not any(v for k,v in o.items() if k.startswith('es_') or k in (
                     'lm','pending','faults','cached_adv','cached_connected','cached_acb','cached_link_head'))
                 and not any(q[k] for k in ('tl_empty','conn_empty','scan_active','source_relay_lease',
                     'svc_channel_native_owned','iob_slots_0_used','ssap_bindings_0_link')), 'public activity')
            need(o['cached_stage'] == (99 if sn == G else 98) and o['cached_down'] == int(sn == T)
                 and o['cached_pcm_watch'] == q['ssap_bindings_0_watching'] == int(sn == G)
                 and q['app_mailbox_seek_stopped'] == int(sn == G)
                 and q['iob_slots_0_installed'] == q['svc_channel_native_native_retired'] == int(sn == T),
                 'changed failure')
        first, last = a['worker'][1], b['worker'][0]
        need(last['executed'] > first['posted'] and last['cancelled'] == 0, 'Host progress')
        prior = history(sn,'application.bin')
        need(len(prior) == SIZE and prior == due('new/'+sn+'/application.bin')
             and prior[-4096:] == history(sn,'tail.bin') and history(sn,'history.bin') ==
             history(sn,'history_end.bin') == w.HISTORY[sn].to_bytes(4,'little'),'DUE span')
        rows[sn] = dict(worker_sha256=sha(capture), sampled_until_ns=d['host_ns'][-1],
                        unresolved=d['unresolved'], last_observed_gap=last['posted']-last['executed'],
                        history=w.HISTORY[sn], full=sha(prior), partition=sha(history(sn,'partition.bin')))
    return dict(**FAIL, worker=WORK, post_guard=HIST, pairs=PAIRS, boards=rows)


def plan():
    """No restore package is produced here. Reuse the recorded header for the same 438 sectors."""
    read(ROOT/'tools/iso_probe/serial_flash.py','5b814cd713ae097add71ec473cef9f0aa188e296e6cc5e8270ae91fad47727e9')
    read(ROOT/'tools/iso_probe/devices.py','8f6d5e52142de31ca56edc669e0120a46f53a5406adfc74386698ccccbd3e397')
    read(A/'host-tools-20261120-r1/hisiflash','27d051eeefca072824837f659b84486fae336161c4ed003efc0c3f1e24c906be')
    pins = solo.bindings(A,SDK)
    for sn, pin in pins.items():
        loader = read(A/pin['build']/'loaderboot.bin',LOADER)
        old = due('restore/'+sn+'/restore.fwpkg')
        need(len(old) == 116+len(loader)+16+SIZE+16 and old[116:116+len(loader)] == loader, 'old loader')
        prefix = old[:-SIZE-16]
        payload = history(sn,'application.bin')
        pin['rollback'] = dict(begin=BASE, end=END, loader_sha=LOADER, app_bytes=SIZE, payload_sha=sha(payload),
                               package_sha=sha(prefix+payload+bytes(16)))
    prior=legacy()
    prior['expired']=expired_receipts(prior,pins)
    return dict(version=2, window=R.name, guard_sha256=sha(read(Path(__file__).absolute())),
                order=[G,T], prior=prior, installations=pins, ap1=[list(PRE),list(POST)],
                window_ns=solo.WINDOW_NS, site_required=True, retries=0, **FAIL)


def _candidate(profile, sn):
    return {k:v for k,v in profile['installations'][sn].items() if k!='rollback'}


def _batch(sn, folder, ranges):
    # Reuse precisely the reviewed AP1 renderer in memory. No file is created.
    class Render:
        def __truediv__(self,name):
            return self if name=='readback.cfg' else folder/name
        def __str__(self):
            return str(folder/'readback.cfg')
        def write_text(self,s):
            self.rendered = s.encode()
    sink = Render()
    argv = w.ap1()(sn, ranges, sink)
    return argv, sink.rendered


def _ap1(sn, folder, after, installed=False):
    ranges = POST if installed else PRE
    cmd, cfg = _batch(sn,folder,ranges)
    need(read(folder/'readback.cfg') == cfg,'AP1 operation')
    proc = load(folder/'process.json')
    start, live, end = [load(folder/(k+'.json')) for k in ('before','during','after')]
    need(proc['argv']==cmd and proc['serial']==sn and type(proc['exit']) is int and proc['exit']==0
         and start['argv']==cmd and start['config']==sha(cfg), 'AP1 process')
    stamps = w.z.ownership(sn, w.d.helpers()[0], start, live, end)
    need(type(proc['start_ns']) is type(proc['end_ns']) is int and
         after < stamps[0] <= proc['start_ns'] < stamps[1] < proc['end_ns'] <= stamps[2], 'AP1 chronology')
    text = read(folder/'openocd.log').decode('ascii')
    w.transport(text.splitlines())
    need(text.endswith('shutdown command invoked\n') and text.count('shutdown command invoked')==1
         and not re.search(r'READBACK_FAILED|(?im:^Error\s*:|\bhalted\b|\bresetting\b)',text)
         and re.findall(r'(?m)^CODE_.*$',text)==['CODE_BEGIN=running','CODE_END=running']
         and re.findall(r'(?m)^dumped (\d+) bytes ',text)==[str(size) for _,size in ranges.values()]
         and text.count('Dump image success!')==len(ranges),'AP1 log')
    for k,(_,size) in ranges.items():
        b = read(folder/(k+'.bin'))
        need(len(b)==size and (installed or b==history(sn,k+'.bin')), 'AP1 '+k)
    return dict(end_ns=stamps[-1], stamps=stamps, sha256=digest({p.name:sha(read(p)) for p in folder.iterdir()}))


def _readback_set(folder, stages, profile, start_ns):
    out = {}
    last = start_ns
    for stage in stages:
        out[stage] = {}
        for sn in solo.PAIR:
            row = _ap1(sn,folder/stage/sn,last)
            out[stage][sn] = row
            last = row['end_ns']
    return dict(start_ns=start_ns, end_ns=last, reads=out, profile=digest(profile))


def expired_receipts(prior,pins):
    """Recheck the closed double read. It supplies bytes, never a new clock or site approval."""
    folder=PREVIOUS/'board'
    markers=folder/'quarantine'
    need({p.name for p in PREVIOUS.iterdir()}=={'maintenance.json','board'} and
         {p.name for p in folder.iterdir()}=={'old','confirm','quarantine'} and
         {p.name for p in markers.iterdir()}=={'plan.json','preimages.json'} and
         not os.path.lexists(A/'control-relay-idle-g305-20261228-r1'),'prior window progressed')
    read(PREVIOUS/'maintenance.json','cc5090367485983aad33fba503a37a3c3195b5a853159227ba3bc42e30cbc3c9')
    old=decode(read(markers/'plan.json','88b13b849dc71fe850d405623d1f5980a3a73224fc2e9460565b16b2d83157ab'))
    record=decode(read(markers/'preimages.json','5092957a835a8ab03e636fb7041f340d5ebeb38aa6a26ad58fddb3279867232b'))
    saved=decode(read(A/'relay-idle-maintenance-host-20261228/preimages.out',
                      '5ac55ad76b87fbf5b7fceff8dc9ed0d8bff727d3dd8fc2d2ddf83e0f990c5cc3'))
    need(old['prior']==prior and old['installations']==pins and old['order']==[G,T] and
         record['profile']==digest(old) and record['action']=='preimages' and
         record['preceding']==digest(_prior(old)),'wrong retired preimage identity')
    replay=_readback_set(folder,('old','confirm'),old,record['owner']['stamp'])
    need(dict(replay,review=digest(record))==saved,'retired preimages differ')
    return dict(receipt=digest(saved),end_ns=replay['end_ns'],reads_per_board=2,
                gap_continuity_proven=False,old_approval_reused=False)


def _recovery(profile):
    recorded = load(S/'recovery.json')
    expected = {}
    for sn, pin in profile['installations'].items():
        row = pin['rollback']
        raw = read(S/'restore'/sn/'restore.fwpkg',row['package_sha'])
        need(raw[-SIZE-16:-16] == read(S/'old'/sn/'application.bin',row['payload_sha']) and
             raw[-16:]==bytes(16), 'restore application')
        expected[sn] = row
    need(js(recorded)==js(expected),'both restoration receipts')
    return digest(expected)


def _quiet(sn, pin, folder, receipt):
    """Post-install only, after the original UART terminal and the whole readback."""
    q = load(folder/'quiet.json')
    r = decode(read(folder/'snapshot.json',q['sha256']))
    need(type(r['pid']) is int and r['pid']>1 and q['serial']==r['serial']==sn and r['build']==str(A/pin['build'])
         and r['ELF_sha256']==pin['files']['ws63-audio.elf'] and r['flash_record']==str(receipt)
         and type(r['exit']) is int and not r['exit']
         and all(v is True for v in (q['quiet'],q['live_image'],r['quiet'],r['resumed'],r['source_owner_quiet'],
             r['image_witness']['matches'],*(r[k]['quiet'] for k in ('source_slot','source_account',
                                                                     'source_relay','source_timer')))),'post-boot resources')
    image = read(A/pin['build']/'ws63-audio-sign.bin',solo.SIGNED[sn])
    original = decode(due('ready/'+sn+'/snapshot.json'))
    command = original['command'][:-1]+[str(folder/'snapshot.tcl')]
    names = original['expressions']
    layout = snap.locations(read(folder/'gdb-layout.txt').decode(),names)
    text = read(folder/'openocd.log').decode('ascii')
    v, arrays = snap.observations(text,layout)
    witness = snap.image_witness_result(text,snap.image_witnesses(image))
    need(r['command']==command and r['expressions']==names and r['layout']==layout
         and js(v)==js(r['values']) and arrays==r['arrays'] and r['halt_requested'] is True
         and js(witness)==js(r['image_witness']) and witness['matches']
         and text.count('HALT_REQUESTED=1')==text.count('SNAPSHOT_RESUMED=running')==1
         and text.endswith('shutdown command invoked\n') and not re.search(r'SNAPSHOT_ERROR|(?m:^Error\s*:)',text),
         'IDLE snapshot replay')
    for name in ('source_slot','source_account','source_relay','source_timer'):
        need(js(getattr(snap,name+'_observation')(v))==js(r[name]),'source evidence')
    need(snap.quiet(v) and not any(v[k] for k in ('retired_used','retired_dropped','source_owner_active',
         'source_owner_busy','worker_pending','worker_faults')) and
         v['worker_allocated']==v['worker_freed']==v['worker_deleted']+v['worker_already_gone'],'held resource')
    return q['sha256']


def _installed(profile, sn, stamp, origin):
    pin = _candidate(profile,sn)
    # Retain the complete 84 s read ledger and all old solo.py failures.
    result = solo.evidence(A,sn,pin)
    out, flash = S/'new'/sn, S/'flash'/sn
    proc = load(out/'flash-process.json')
    meta = load(flash/'metadata.json')
    boot = load(out/'solo-window.json')
    before = decode(due('new/'+sn+'/flash-process.json'))['argv']
    before[3:5] = [str(A/pin['build']),str(flash)]
    prior = decode(due('flash/'+sn+'/metadata.json'))
    command = prior['flash'][:-1]+[str(A/pin['build']/'ws63-audio-app.fwpkg')]
    need(proc['argv']==before and meta['flash']==command and meta['reset']==prior['reset']
         and all(type(meta[k]) is int and meta[k]>1 for k in ('reset_pid','flash_pid'))
         and meta['reset_pid']!=meta['flash_pid']
         and meta['flasher_sha256']==prior['flasher_sha256'] and
         all(type(v) is int and v==0 for v in (proc['exit'],meta['reset_exit'],meta['flash_exit']))
         and all(type(proc[k]) is int for k in ('start_ns','end_ns')) and
         stamp<proc['start_ns']<proc['end_ns']<=boot['start_ns'] and proc['start_ns']-origin<3600*10**9,'wrong process or predecessor')
    reset = read(flash/'reset.log')
    need(reset.count(b'RESET_ASSERTED')==reset.count(b'RESET_RELEASED')==1
         and reset.index(b'RESET_ASSERTED')<reset.index(b'RESET_RELEASED')
         and read(flash/'flash.log').count(b'Flashing completed successfully!')==1, 'loader terminal')
    ap = _ap1(sn,out/'read',boot['start_ns']+result['observed_ns'],True)
    for name in ('process.json','application.bin','history.bin'):
        need(read(out/name)==read(out/'read'/name),'inconsistent readback')
    need(load(out/'verify.json')['history']==int.from_bytes(read(out/'history.bin'),'little'),'history')
    quiet = _quiet(sn,pin,S/'ready'/sn,flash/'metadata.json')
    return dict(solo=result, ap1=ap, quiet=quiet, end_ns=ap['end_ns'], receipt=sha(read(flash/'metadata.json')),
                reset_log=sha(reset), flash_log=sha(read(flash/'flash.log')),
                snapshot_log=sha(read(S/'ready'/sn/'openocd.log')),
                transfer=digest(proc), timing=digest(boot), verification=sha(read(out/'verify.json')))


def _review(profile, action, prior, record):
    """Check an independently recorded site declaration. This cannot sense current RF or grant permission."""
    need(set(record)=={'action','profile','preceding','site','owner'} and record['action']==action
         and record['profile']==digest(profile) and record['preceding']==digest(prior)
         and record['site']==SITE, 'unreviewed action, site or sequence')
    state = record['owner']
    w.d.helpers()[0].compare(state['live'],state['topology'],state['bridge'])
    stamp = state['stamp']
    need(type(stamp) is int and stamp>prior['end_ns'], 'stale owner')
    if action!='preimages':
        need(stamp-prior['start_ns'] < 3600*10**9,'expired preflight')
    return stamp


def _profile():
    p = plan()
    need(read(M/'plan.json')==js(p),'changed plan')
    return p


def _prior(p):
    return dict(end_ns=max([v['sampled_until_ns'] for v in p['prior']['boards'].values()]+
                           [p['prior'].get('expired',{}).get('end_ns',0)]),
                evidence=digest(p['prior']))


def _images(p):
    record = load(M/'preimages.json')
    start=_review(p,'preimages',_prior(p),record)
    need(p['version']==2 and p['prior']['expired']['end_ns']<start and
         not os.path.lexists(S/'confirm'),'new AP1 pair required')
    result=_readback_set(S,('old',),p,start)
    need(result['end_ns']-start<3600*10**9,'stale readback')
    return dict(result,review=digest(record))


def preimages():
    """Archived double read plus one new complete AP1 measurement per board, no burn."""
    return _images(_profile())


def _context(p, step):
    if step=='preimages':
        return _prior(p)
    need(step in (G,T,'complete'), 'fixed action')
    context = dict(_images(p), rollback=_recovery(p))
    for sn in solo.PAIR:
        if step==sn:
            break
        record = load(M/(sn+'.json'))
        evidence = _installed(p,sn,_review(p,sn,context,record),context['start_ns'])
        context[sn] = dict(evidence,review=digest(record))
        context['end_ns'] = evidence['end_ns']
    return context


def recovery():
    """The preimage and both full DUE restoration packages must be complete before G."""
    return _context(_profile(),G)


def _unused(step):
    need(step in ('preimages',G,T),'one board per decision')
    existing = {G} if step==T else set()
    for name in ('flash','new','ready'):
        folder = S/name
        if existing:
            need(folder.resolve()==folder and folder.is_dir() and {p.name for p in folder.iterdir()}==existing,'stage or previous attempt')
        else:
            need(not os.path.lexists(folder),'previous attempt')
    forbidden = [S/'used',S/'campaign-process.json',TRIAL,S/'before-quiet']
    if step=='preimages':
        forbidden.extend(S/name for name in ('old','confirm','restore','recovery.json'))
    allowed = {'plan.json'}
    if step!='preimages':
        allowed.add('preimages.json')
    if step==T:
        allowed.add(G+'.json')
    need(not any(os.path.lexists(p) for p in forbidden) and {p.name for p in M.iterdir()}==allowed,
         'used, wrong order or non-quarantine guard')


def preflight(step):
    """Return hashes for the independent reviewer. Never generate the site declaration."""
    _unused(step)
    p = _profile()
    prior = _context(p,step)
    _unused(step)
    return dict(action=step,profile=digest(p),preceding=digest(prior),site_review_required=True,**FAIL)


def before_install(sn, record):
    """Offline check only. First action is 'preimages', then G, then T. Consume outside this module."""
    _unused(sn)
    p = _profile()
    ctx = _context(p,sn)
    stamp = _review(p,sn,ctx,record)
    _unused(sn)
    return dict(step=sn, review=digest(record), stamp=stamp, **FAIL)


def installed():
    """Two actual isolated receipts. No paired-window decision and no retrospective clearance."""
    return dict(receipts=_context(_profile(),'complete'), **FAIL)
