"""One new PH01 G window on the verified FT2/P0 T. No second launch or automatic recovery."""
import fcntl
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
import ft2_p0_window as parent
import ft2_p0_join as history
import ft2_phase_observe as r
from ft2_phase_observe import W, INSTALL, deploy, release, o, g, fields, need, read, sha, PROFILE
from ft2_p0_window import (t, d, q, prev, turn, SERIAL, G_SECS, T_SECS, TX, BOUND, TURN, P0, canonical,
                           READY, OBSERVED)
from ft2_p0_media import review as frozen_review

BASE = '396fbd7d40c39d3da0abd21ecd1b96e0c9223a6c3ebf08926c674b6e9e6a4ffe'
BASE_ARM = '1e338667fee4d1127e44713320f6cd7fe6567af84e4fbb3fd03ef87194833d6a'
CONTROL = '22f98de80723149864bdb5f1a3a80ac0ab0181766817961567a93472092013bd'
SOURCE = '328de4032eb2792905391b6864b6849aa69322d8'
SETUP = o.ART/'hi3372-ft2-phase-setup-20261228'
ARM, TCL, PLAN = SETUP/'armed.sha256', W/'operator.tcl', W/'plan.json'
READERS = frozenset(path for module in tuple(sys.modules.values())
                    if (source:=getattr(module,'__file__',None))
                    and (path:=Path(source)).is_relative_to(o.TOOLS)
                    and path.suffix=='.py' and not path.name.startswith('test_'))


def predecessor():
    """Only the completed lifecycle is a prerequisite. Its media and SED failures remain."""
    report = json.loads(release.read(history.RESULT/'census.json', CONTROL))
    fields(report, trial=parent.W.name, plan=history.PLAN, original_sha256=history.FROZEN,
           inputs_sha256=history.INPUTS, original_release=None, original_media=None, g_sed_verified=False,
           independent_lifecycle_complete=True, full_acceptance=False, media_pass=False, reusable=False)
    # Re-read the actual P0 UART and 52 immutable objects, not just a saved boolean.
    fresh = history.join()
    need(canonical(fresh) == canonical(report), 'P0 census changed')
    fields(fresh['g_group']['controller'], retired=True)
    fields(fresh['media']['t_credit'], queued=0, inflight=0, done=0, free=2, collected=600)
    fields(fresh['raw_lifecycle'], t_normal_exit=True, g_member_retired=True, g_host_paths_removed=True)
    need(t.MEDIA == parent.W and t.TRIAL != W and parent.W != W and sha(t.TRIAL/'t-plan.json') == BOUND,
         'wrong T installation or repeated P0')
    fields(o.get(t.TRIAL/'t-plan.json'), trial=t.TRIAL.name, vendor_ft2_p0=True, vendor_ft2_profile=P0,
           serial=SERIAL, elf=t.RELEASE['elf'], package=TX.PACKAGE, signed=TX.IMAGE,
           expected_readback=TX.WHOLE, vendor_turn_version=1, pcm_retired_output_pacing_version=1)


def static():
    r._scope(W)
    need(W == deploy.W and INSTALL == deploy.INSTALL and TCL == r.spec().tcl and
         SETUP.resolve() == SETUP and SERIAL == t.SERIAL == '23121309' and G_SECS == 30 and
         T_SECS == 60 and t.sha(r.program()) == PROFILE and
         release.read(release.BUILD/'source-commit') == (SOURCE+'\n').encode(), 'PH01 scope')
    for path, digest in o.PINS.items():
        need(sha(path) == digest, 'changed dependency '+str(path))
    predecessor()
    release.arguments(deploy.PACK, 'install')
    m = release.manifest()
    fields(m, connect_309=True, target_309_address_sdk_order='026300000309',
           native_controller_group_309=True, native_open_control_309=True, host_sdu=True,
           native_controller_group_opcode='0x2811')
    fields(m['native_host_paths'], owner='member', directions=[0,1], path_id=0)
    fields(m['rx_lead'], lead_us=400000, source_frames=300)
    fields(m['media_restart'], version=2, windows=2, handoff_bytes=400, tx_psn_base=[0,None],
           retained_member=True, frames_per_window=300, ramp_offset=[0,4])
    fields(m['restart_queue'], version=1, bytes=648, accepted=[1,9], min_slack_us=2000)
    fields(m['restart_slots'], version=1, bytes=64, window=2, psn_base='runtime', sectors=297)
    fields(m['tx_dispatch'], version=2, bytes=336, link_sha256=release.AUDIT)
    refs = r.references()
    need(set(refs) == {'acpu','bt'} and all(len(x)==72 for x in refs.values()), 'G identity')
    return deploy.fixed()


# Same stimulus, install receipts and physical guards. The older contract binds
# the T to its own original readback and boot, never to the new G firmware.
base_contract = release._profile(parent, BASE, ('contract',), W=W, HERE=HERE, static=static,
    o=o, r=r, release=release, PROFILE=PROFILE).contract


def contract():
    doc = base_contract()
    fields(doc, rounds=1, retry=0, opens=1, starts=2, stops=2, releases=1, t_installs=0,
           iq_captures=0, pcm_bytes=320, nominal_frames=[300,300], receive_first_us=400000,
           vendor_ft2_profile=P0, protection='required', delivery_min_per_mille=999,
           t_reset_required=True, same_boot_reuse=False, local_dispatch_limit_us=2000)
    return doc | dict(source_phase_version=1, g_source=SOURCE, control_plan=history.PLAN,
         control_ledger=CONTROL, f2p2_version=2, phase_positions=[1,9,250,270,290],
         phase_limit_us=14000, bracket_limit_us=4000, single_sample_limit_us_exclusive=2000,
         require=doc['require']+[
            'One adjacent member START edge before the original first lead, no PSN override',
            'Report all source positions, pre/post flags, queue progress and failed evidence',
            'Require G sync64 plus protected PID, T PHY, actual receive counts and normal retirement',
            'Keep old review result, actual source spans, no automatic repeat, no claim of RF'])


def seal():
    paths = {HERE, PLAN, TCL, r.SOURCE, r.base.SOURCE, parent.ARM, deploy.g.OWNERS, deploy.g.LOADER,
             history.RESULT/'census.json', history.RESULT/'frozen-review.json', release.BUILD/'SHA256SUMS',
             release.BUILD/'second-audit.json', release.BUILD/'source-commit', release.BUILD/'build-check.json'}
    for line in release.read(parent.ARM, BASE_ARM).decode().splitlines():
        digest, name = line.split('  ',1)
        need(sha(Path(name)) == digest, 'changed previous input '+name)
        paths.add(Path(name))
    paths.update(READERS)
    paths.update(release.predecessor_files())
    paths.update(t.evidence_files())
    paths.update(deploy.PACK.iterdir())
    paths.update(r.BUILD/n for n in ('application.bin','application.elf','application_signed.bin',
                                    'application.map','dispatch-link.json','manifest.json'))
    return ''.join(f'{sha(p)}  {p}\n' for p in sorted(paths)).encode()


def check():
    need(read(ARM) == seal() and read(TCL) == r.program(), 'changed PH01 participants')
    need(read(PLAN) == canonical(contract()), 'changed PH01 plan')
    return dict(o.get(PLAN),plan_sha256=sha(PLAN),armed_sha256=sha(ARM))


lane = release._profile(prev.old, prev.WINDOW, ('fresh','before_g','freeze','installed','ready','gate_t',
    'paired'), W=W, INSTALL=INSTALL, SETUP=SETUP, ARM=ARM, TCL=TCL, PLAN=PLAN, HERE=HERE,
    r=r, o=o, deploy=deploy, release=release, PROFILE=PROFILE, tx=TX, T_SECS=T_SECS, check=check,
    contract=contract, seal=seal, expected_t=parent.expected_t)
lane.expected_t = parent.expected_t
paired_ops = release._profile(turn, TURN, ('_only','paired','_paired_window'), W=W, o=o, r=r,
    base=lane, READY=READY, OBSERVED=OBSERVED, ready=lane.ready, deploy=deploy, release=release, PLAN=PLAN)
retired = release._profile(prev.old, prev.WINDOW, ('retired',), W=W, o=o, paired=paired_ops.paired).retired


def review():
    info, raw = paired_ops.paired()
    need(q.quiet_t(raw) is True, 'no T terminal proof')
    report, objects = r.extract(W, 'retired', info|dict(t_quiet='connected_then_disconnected'))
    fields(report, confirmed=True, g_parent_down=True)
    need(len(objects)==53, 'incomplete G evidence')
    return dict(trial=W.name, plan_sha256=info['plan_sha256'], t_slice_sha256=t.sha(raw),
                g_retired=sha(o.outdir(W,'retired')/'result.json'), objects=len(objects),
                reusable=False, rf=None, retained=r.evidence(objects),
                result=frozen_review(objects.__getitem__,raw))


def run(action):
    need(Path.cwd()==o.ROOT and HERE==o.PEER/'ft2_phase_window.py' and Path(__file__).absolute()==HERE
         and sys.flags.isolated and sys.flags.dont_write_bytecode and not sys.flags.optimize, 'operator context')
    offline = {'static':static,'contract':contract,'check':check,'before-g':lane.before_g,
               'installed':lane.installed,'ready':lane.ready,'review':review}
    if action in offline:
        return offline[action]()
    need(__name__=='__main__' and action in ('freeze','install-g','idle','window','retired'), 'unknown stage')
    with (o.PEER/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
        if action=='freeze':
            d.absent(W, SETUP, INSTALL/'g-action-used')
            contract()
            W.mkdir(mode=0o700)
            SETUP.mkdir(mode=0o700)
            return lane.freeze()
        d.owner_guard()
        if action=='install-g':
            return deploy.install(lane.before_g()['plan_sha256'],lane.before_g)
        if action=='idle':
            lane.fresh()
            o.absent(W,'hi3372-boot-records')
            return o.snapshot(W,'idle',lane.installed())
        if action=='window':
            return paired_ops._paired_window()
        return retired()


if __name__=='__main__':
    need(len(sys.argv)==2, 'select one PH01 stage')
    os.umask(0o077)
    print(json.dumps(run(sys.argv[1]),sort_keys=True))
