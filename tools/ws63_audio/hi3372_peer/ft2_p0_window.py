"""One protected FT2/P0 pair. The reviewed T install is separate and precedes this trial."""
import fcntl
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
import ft2_p0_t as t
import ft2_p0_observe as r
import ft2_p0_media
import turn_window as turn
from ft2_p0_observe import W, INSTALL, deploy, release, o, g, fields, need, read, sha, PROFILE
from same_member_window import d, q, SERIAL, G_SECS, canonical

prev = turn.prev
SETUP = o.ART/'hi3372-ft2-p0-setup-20261228'
ARM, TCL, PLAN = SETUP/'armed.sha256', W/'operator.tcl', W/'plan.json'
BOUND = '31d407ac1ffa4b76c568d49a4d96852699e356d97e32649ded92aa226e11fec2'
TURN = 'd470aaf1b335c4025de04a0abbb7a28bbe7fdb316286a612a64076379ecde46d'
T_SECS = 60
TX = SimpleNamespace(IMAGE=t.RELEASE['signed'], PACKAGE=t.RELEASE['package'],
                     WHOLE=t.RELEASE['expected_readback'], sha=t.sha)
P0 = dict(version=1,frame=1,bandwidth=1,mcs=6,pilot=0,pdu=327,mic=4,bn=1,
          flush=1,slots=[11,11],residual_us=223)
# Fix the transitive readers as well. Ignore modules imported later by a host test
# runner or device library so the set does not change between operator stages.
READERS = frozenset(path for module in tuple(sys.modules.values())
                    if (source:=getattr(module,'__file__',None))
                    and (path:=Path(source)).is_relative_to(o.TOOLS)
                    and path.suffix=='.py' and not path.name.startswith('test_'))


def static():
    r._scope(W)
    need(W==deploy.W==t.MEDIA and INSTALL==deploy.INSTALL and TCL==r.spec().tcl and
         SETUP.resolve()==SETUP and SERIAL==t.SERIAL=='23121309' and G_SECS==30 and
         t.sha(r.program())==PROFILE and sha(t.TRIAL/'t-plan.json')==BOUND,'FT2 fixture')
    fields(o.get(t.TRIAL/'t-plan.json'),trial=t.TRIAL.name,vendor_ft2_p0=True,vendor_ft2_profile=P0,
           serial=SERIAL,elf=t.RELEASE['elf'],package=TX.PACKAGE,signed=TX.IMAGE,
           expected_readback=TX.WHOLE,vendor_turn_version=1,pcm_retired_output_pacing_version=1)
    for path,digest in o.PINS.items():
        need(sha(path)==digest,'changed debug dependency '+str(path))
    release.arguments(deploy.PACK,'install')
    m=json.loads(release.read(r.BUILD/'manifest.json',release.MANIFEST))
    fields(m,connect_309=True,target_309_address_sdk_order='026300000309',
           native_controller_group_309=True,native_open_control_309=True,
           host_sdu=True,native_controller_group_opcode='0x2811')
    fields(m['stock_peer_phy_control'],frame=1,bandwidth=1,mcs=6,pilot=0,scope='pre_installation')
    fields(m['native_host_paths'],owner='member',directions=[0,1],path_id=0)
    fields(m['rx_lead'],lead_us=400000,source_frames=300)
    fields(m['media_restart'],version=2,windows=2,handoff_bytes=400,tx_psn_base=[0,None],
           retained_member=True,frames_per_window=300,ramp_offset=[0,4])
    fields(m['restart_queue'],version=1,bytes=648,accepted=[1,9],min_slack_us=2000)
    fields(m['restart_slots'],version=1,bytes=64,window=2,psn_base='runtime',sectors=297)
    fields(m['tx_dispatch'],version=2,bytes=336,link_sha256=release.AUDIT)
    fields(m['ft2_events'],bytes=96,dli=[97,98],diagnostic_only=True)
    fields(m['ft2_sed'],bytes=96,points=4,first_window_only=True,diagnostic_only=True)
    refs=r.references()
    need(set(refs)=={'acpu','bt'} and all(len(x)==72 for x in refs.values()),'G code references')
    return deploy.fixed()


def installation(row):
    fields(row,trial=t.TRIAL.name,serial=SERIAL,plan_sha256=BOUND,
           source=t.RELEASE['source'],elf=t.RELEASE['elf'],t_signed_sha256=TX.IMAGE,
           t_result_sha256=sha(t.TRIAL/'readback309/result.json'),t_flash_sha256=TX.WHOLE,
           read_scope=[0x230000,0x3cc000],application_scope=[0x230000,0x3cb000],
           complete_readback=True,installs=1,ap1_reads=3,resets=1,retries=0,
           iq_captures=0,fangge_actions=0,media_session=False,same_boot_reuse=False,
           prior_normal_release=False,prior_watch_retired=False,prior_g_no_peer=True,
           raw_restore_only=True,automatic_restore=False,discovery_retired=True,
           prebind_retired=True,partial_control_retired=True,stage=99,timeout_preserved=True,
           parent_seen=False,normal_release=False,media_pass=None)
    need(row['boot']['uart_sha256']==sha(t.TRIAL/'boot309'/f'{SERIAL}.uart.bin'),'wrong isolated boot')


def contract():
    bound=static()
    row=t.verified_install()
    installation(row)
    # Only take the reviewed application stimulus from RS01. No old board receipt
    # or physical parameter is inherited by this installation.
    ref=json.loads(release.read(prev.PLAN,turn.OLD_PLAN))
    stimulus=dict(rounds=1,retry=0,iq_captures=0,opens=1,starts=2,stops=2,releases=1,
                  pcm_bytes=320,nominal_frames=[300,300],source_ms=[3000,3000],interval_us=10000,
                  tx_psn_base=[0,prev.BASE],second_psn_base_range=[300,65235],ramp_offset=[0,4],
                  receive_first_us=400000,pcm_receive_cache_ms=60,delivery_min_per_mille=999,
                  accepted_samples=[1,9],min_slack_us=2000,protection='required',
                  diagnostic_only=True,performance_eligible=False)
    fields(ref,trial=prev.W.name,serial=g.PROBE,**stimulus)
    return dict(trial=W.name,operator=sha(HERE),g_entry_sha256=sha(o.SELF),tcl_sha256=PROFILE,
                serial=g.PROBE,role_order='FangGe G / WS63 23121309 T',**bound,
                hi3372_elf_sha256=release.ELF,hi3372_signed_sha256=release.SIGNED,
                controller_sha256=r.CONTROLLER,flash_range=[0x2d000,0x156000],g_package=release.INSTALL,
                g_restore=release.RESTORE,g_installs=1,ws63_serial=SERIAL,ws63_address='026300000309',
                ws63_source=row['source'],ws63_package=TX.PACKAGE,ws63_elf=row['elf'],
                t_plan_sha256=BOUND,t_signed_sha256=TX.IMAGE,t_flash_sha256=TX.WHOLE,
                t_install_sha256=sha(t.TRIAL/'installed.json'),t_result_sha256=row['t_result_sha256'],
                t_installs=0,t_read_scope=row['read_scope'],t_reset_required=True,same_boot_reuse=False,
                g_capture_seconds=G_SECS,t_capture_seconds=T_SECS,captures_include_iq=False,
                stock_bandwidth=1,method='vendor B0/B2',phy_frame_type=2,vendor_ft2_profile=P0,
                vendor_turn_version=1,local_dispatch_limit_us=2000,**stimulus,
                require=ref['require']+['0x2811, 0x61/62, B0/B2, live map, protected installation and PD fields',
                    'no media verdict from configuration, SED, diagnostic counters or packet candidates',
                    'no retry on failure, separate fault review on incomplete retirement'])


def seal():
    """Freeze all reviewed operator inputs, not the ongoing serial streams."""
    paths={HERE,PLAN,TCL,prev.ARM,r.SOURCE,deploy.g.OWNERS,deploy.g.LOADER,release.BUILD/'SHA256SUMS',
           release.PRIOR/'SHA256SUMS',release.PRIOR/'flash3372/after.bin'}
    for line in release.read(prev.ARM,turn.OLD_ARM).decode().splitlines():
        digest,name=line.split('  ',1)
        path=Path(name)
        need(sha(path)==digest,'changed inherited participant '+name)
        paths.add(path)
    paths.update(READERS)
    paths.update(t.evidence_files())
    paths.update(deploy.PACK.iterdir())
    paths.update(r.BUILD/n for n in ('application.bin','application.elf','application_signed.bin',
                                    'application.map','dispatch-link.json','manifest.json'))
    paths.update(t.BUILD/n for n in ('manifest.json','driver-command.json','query-responder-link-audit.json',
                                    'rx-event-link-audit.json','ws63-audio.elf','ws63-audio-sign.bin',
                                    'ws63-audio-app.fwpkg','loaderboot.bin'))
    paths.update(o.PEER/n for n in ('ft2_read.py','ft2_p0_g.py','ft2_p0_release.py','ft2_p0_observe.py',
                                  'ft2_p0_t.py','ft2_p0_budget.py','ft2_p0_group.py','ft2_p0_media.py',
                                  'turn_media.py','turn_observe.py','restart_turn.py','restart_slots_window.py',
                                  'restart_slots_ledger.py','query_rx_map.py','rq01_retirement.py'))
    paths.update(o.TOOLS/n for n in ('channel_map_evidence.py','business_review_evidence.py',
                                  'pcm_restart_evidence.py','pcm_session_evidence.py',
                                  'tx_drain_evidence.py','rx_custody_evidence.py','stop_tail_evidence.py'))
    for name,digest in o.get(t.TRIAL/'t-plan.json')['operators'].items():
        hits=[p/name for p in (o.PEER,o.TOOLS) if (p/name).is_file() and sha(p/name)==digest]
        need(len(hits)==1,'unresolved T dependency '+name)
        paths.update(hits)
    return ''.join(f'{sha(p)}  {p}\n' for p in sorted(paths)).encode()


def check():
    need(read(ARM)==seal() and read(TCL)==r.program(),'changed FT2/P0 participants')
    need(read(PLAN)==canonical(contract()),'changed FT2/P0 plan')
    return dict(o.get(PLAN),plan_sha256=sha(PLAN),armed_sha256=sha(ARM))


# T's receipt belongs to the isolated install, not the later paired capture.
expected_t=release._profile(prev.old,prev.WINDOW,('expected_t',),W=t.TRIAL,tx=TX,T_SECS=T_SECS).expected_t
lane=release._profile(prev.old,prev.WINDOW,('fresh','before_g','freeze','installed','ready','gate_t',
                    'paired'),W=W,INSTALL=INSTALL,SETUP=SETUP,ARM=ARM,TCL=TCL,
                    PLAN=PLAN,HERE=HERE,r=r,o=o,deploy=deploy,release=release,PROFILE=PROFILE,
                    tx=TX,T_SECS=T_SECS,check=check,contract=contract,seal=seal,expected_t=expected_t)
lane.expected_t=expected_t
READY={'plan.json','operator.tcl','hi3372-boot-records'}
OBSERVED=READY|(turn.OBSERVED-turn.READY)
paired_ops=release._profile(turn,TURN,('_only','paired','_paired_window'),W=W,o=o,r=r,base=lane,
                            READY=READY,OBSERVED=OBSERVED,ready=lane.ready,
                            deploy=deploy,release=release,PLAN=PLAN)
retired=release._profile(prev.old,prev.WINDOW,('retired',),W=W,o=o,paired=paired_ops.paired).retired


def review():
    info,raw=paired_ops.paired()
    need(q.quiet_t(raw) is True,'no normal T terminal proof')
    report,objects=r.extract(W,'retired',info|dict(t_quiet='connected_then_disconnected'))
    fields(report,confirmed=True,g_parent_down=True)
    need(len(objects)==52,'incomplete G observations')
    return dict(trial=W.name,plan_sha256=info['plan_sha256'],g_retired=sha(o.outdir(W,'retired')/'result.json'),
                objects=len(objects),t_slice_sha256=t.sha(raw),reusable=False,rf=None,
                result=ft2_p0_media.review(objects.__getitem__,raw))


def run(action):
    need(Path.cwd()==o.ROOT and HERE==o.PEER/'ft2_p0_window.py' and Path(__file__).absolute()==HERE
         and sys.flags.isolated and sys.flags.dont_write_bytecode and not sys.flags.optimize,'operator context')
    offline={'static':static,'contract':contract,'check':check,'before-g':lane.before_g,
             'installed':lane.installed,'ready':lane.ready,'review':review}
    if action in offline:
        return offline[action]()
    need(__name__=='__main__' and action in ('freeze','install-g','idle','window','retired'),'unknown stage')
    with (o.PEER/'deploy_309.py').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if action=='freeze':
            d.absent(W,SETUP,INSTALL/'g-action-used')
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
    need(len(sys.argv)==2,'select one FT2/P0 stage')
    os.umask(0o077)
    print(json.dumps(run(sys.argv[1]),sort_keys=True))
