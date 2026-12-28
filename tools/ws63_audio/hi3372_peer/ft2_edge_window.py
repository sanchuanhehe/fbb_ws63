"""One retained-member FT2 comparison. No retries or IQ, PH01 remains closed."""
import fcntl
import json
import os
from pathlib import Path
import sys

HERE=Path(__file__).resolve()
sys.path.insert(0,str(HERE.parent))
import ft2_phase_window as ph
import ft2_phase_result as previous
import ft2_edge_observe as r
from ft2_edge_observe import W, INSTALL, deploy, release, o, fields, need, read, sha, PROFILE
from ft2_phase_window import (parent, prev, turn, t, d, q, TX, T_SECS, TURN, READY, OBSERVED,
                              canonical, frozen_review)

SOURCE='4c228cfa4b6cc83a7fd037e88a4ac3af672e6e5e'
PREV='991fbedf841f1f5d51c078c0fdbf57a730b6d142205c7e38884f2edc8560a912'
PREV_ARM='ddb654a15053a0daf13b61684e9fe86f285f227b1a56a5fe61b1d629a8965282'
CONTROL='cd016e006e09f82798ea92b9c8c9f969393c3d06acc452f0e9e65b53e2b4d97c'
REPORT=previous.RESULT/'joint.json'
SETUP=o.ART/'hi3372-ft2-edge-setup-20261228'
ARM,TCL,PLAN=SETUP/'armed.sha256',W/'operator.tcl',W/'plan.json'
READERS=frozenset(path for module in tuple(sys.modules.values())
                  if (source:=getattr(module,'__file__',None)) and (path:=Path(source)).is_relative_to(o.TOOLS)
                  and path.suffix=='.py' and not path.name.startswith('test_'))


def predecessor():
    retained=json.loads(release.read(REPORT,CONTROL))
    fields(retained,trial=ph.W.name,plan=release.PRIOR_PLAN,inputs=release.PRIOR_SEAL,
           full_acceptance=False,media_pass=False,reuse=False,rf=None)
    need(canonical(previous.review())==canonical(retained),'PH01 raw evidence changed')
    fields(retained['lifecycle'],g_member_retired=True,g_host_paths_removed=True,
           t_credit_restored=True,t_normal_exit=True,t_two_drains_and_retired=True,
           t_release_reply_and_channel_retired=True,t_tx_retire_track=False)
    fields(retained['resources'],credit_16=True,down_matches_baseline=True,retired=True,
           member_credit=True,final_event_before_down=True,release_reply=True)
    fields(retained['t_credit'],queued=0,inflight=0,done=0,free=2,collected=342)
    need(len({ph.W,W,parent.W,t.TRIAL})==4 and t.MEDIA==parent.W,'changed T or reused trial')


scope=release._profile(ph,PREV,('static',),W=W,INSTALL=INSTALL,TCL=TCL,SETUP=SETUP,SOURCE=SOURCE,
    deploy=deploy,r=r,release=release,o=o,PROFILE=PROFILE,predecessor=predecessor)
static=scope.static
base_contract=release._profile(parent,ph.BASE,('contract',),W=W,HERE=HERE,static=static,
    o=o,r=r,release=release,PROFILE=PROFILE).contract
phase=release._profile(ph,PREV,('contract','seal'),HERE=HERE,W=W,PLAN=PLAN,TCL=TCL,ARM=ARM,
    SOURCE=SOURCE,base_contract=base_contract,r=r,o=o,release=release,deploy=deploy,READERS=READERS,
    parent=ph,BASE_ARM=PREV_ARM,PROFILE=PROFILE)


def contract():
    doc=phase.contract()
    fields(doc,control_plan=ph.history.PLAN,control_ledger=ph.CONTROL,g_source=SOURCE,
           source_phase_version=1,pcm_receive_cache_ms=60,interval_us=10000,
           source_ms=[3000,3000],t_installs=0,iq_captures=0,retry=0)
    return doc | dict(previous_plan=release.PRIOR_PLAN,previous_result=CONTROL,
        restart_probe=release.PROBE,require=doc['require']+[
            'Keep raw restart reads. Only one START change may trigger a second pair within 2000 us total',
            'Require full same-member two-way content, consumption, safe retirement and both 300-frame windows'])


def seal():
    extra=(REPORT,previous.RESULT/'conditions.json',previous.RESULT/'input.sha256')
    return phase.seal()+''.join(f'{sha(p)}  {p}\n' for p in extra).encode()


def check():
    need(read(ARM)==seal() and read(TCL)==r.program(),'changed RS02 participants')
    need(read(PLAN)==canonical(contract()),'changed RS02 plan')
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
    need(len(objects)==54, 'incomplete G evidence')
    return dict(trial=W.name, plan_sha256=info['plan_sha256'], t_slice_sha256=t.sha(raw),
                g_retired=sha(o.outdir(W,'retired')/'result.json'), objects=len(objects),
                reusable=False, rf=None, retained=r.evidence(objects),
                result=frozen_review(objects.__getitem__,raw))


def run(action):
    need(Path.cwd()==o.ROOT and HERE==o.PEER/'ft2_edge_window.py' and Path(__file__).absolute()==HERE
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
    need(len(sys.argv)==2, 'select one RS02 stage')
    os.umask(0o077)
    print(json.dumps(run(sys.argv[1]),sort_keys=True))
