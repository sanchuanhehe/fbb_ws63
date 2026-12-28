"""One encrypted FangGe G / 309 T observation after the independent T check.

The application in G is deliberately unchanged. No flashing or comparison
command is available here. The shared media operator owns reset and retirement.
"""
import argparse
import json
import os
from pathlib import Path
from types import SimpleNamespace
import subprocess

import ac2_install as install
import member_window as previous

WINDOW = install.ART/'hi3372-ac2-order-20261228'
SETUP = install.SETUP
ISOLATED = install.ART/'hi3372-member-events-isolation-20261228'
PRIOR_PLAN = '92baad4d023ffed6ba9fb1d9395eb26d45269b0be4f05055458a5339f491e4e4'
PRIOR_G = 'bd5435dfc724f224d65daa4402cd4c47c509fd7d9e58e53738a7246b151cc56b'
FIRST = '77e08c000282518accb2625a80d16b6369adb2e1b5670b01052381ec74728fe3'
CHECK = '4deb3fb64c79dd0a16c226330383ac6f04cb3df099ae8ee0138a85ad366ac448'


def spec():
    info = json.loads(install.read(install.TRIAL/'plan.json'))['candidate']
    install.check(install.sha(install.canonical(info)) == install.FROZEN, 'different install build')
    return SimpleNamespace(**(info | dict(
        build=install.BUILD, version=7, marker='AC2_ORDER', name='media-ac2-order-7',
        before=install.BEFORE, end=install.SCOPE[1], tcl=WINDOW/'operator.tcl',
        setting=dict(previous.spec().setting, vendor_receipt_ac2_order_version=1))))


def t_install(o):
    o.need(type(CHECK) is str and len(CHECK)==64, 'standalone T check not pinned')
    t = spec()
    r = install.media_receipt(CHECK)
    o.fields(r, image=t.signed, package_sha256=t.package, readback_sha256=t.full,
             verified_scope=[0x230000,t.end], candidate_and_package_contract=install.CONTRACT)
    return dict(t_result_sha256=o.sha(install.TRIAL/'readback309/result.json'),
                t_signed_sha256=t.signed, t_flash_sha256=t.full)


def prior(o):
    last = previous.WINDOW
    ack = ISOLATED/'isolation.json'
    o.need(o.sha(ack)==PRIOR_G and o.sha(ISOLATED/'SHA256SUMS')==install.ISOLATION and
           o.sha(last/'plan.json')==PRIOR_PLAN and o.sha(last/'operator.tcl')==o.get(last/'plan.json')['tcl_sha256'],
           'different predecessor')
    o.fields(o.get(ack),trial=last.name, manifest=o.sha(last/'SHA256SUMS'), plan_sha256=PRIOR_PLAN,
             prior_receipt_sha256=o.sha(last/'observed-3372/result.json'),
             t_receipt_sha256=o.sha(last/'observe/result.json'), serial=o.g.PROBE,
             objects=48, code_witnesses=2, snapshot_verified=True, normal_release=False,
             quarantine=True, media_pass=False, same_boot_reuse=False, probe_exit=0,
             t_accounted=True, t_public_balanced=True)
    o.fields(o.get(last/'observed-3372/result.json'),confirmed=True,g_parent_down=True,
             flash_sha256=previous.FULL,snapshot_verified=True)
    o.fields(o.get(last/'passive-transition/result.json'),complete=True,restored=True,plan_sha256=PRIOR_PLAN)
    return dict(prior_ack=PRIOR_G, prior_g_receipt=o.sha(last/'observed-3372/result.json'))


def program(o):
    # static_check regenerates this exact table from the G ELF before arming.
    # The live announcement has a 500 ms validity window. Rehash the pinned
    # Tcl here, rather than starting readelf during the marker check.
    raw = install.read(previous.WINDOW/'operator.tcl',
                       '58441a6d54ca9ad754c4ba554e0662a62b06d8afc0ad585165184a8a19a71e84')
    prefix = previous.WINDOW.name.encode()
    o.need(raw.count(prefix)==1, 'G Tcl changed')
    return raw.replace(prefix, WINDOW.name.encode())


def operators(o):
    result = {}
    for name,digest in [('observe.sh','5b59162ec80d1abc0294f9356abb13aa560c65757ef66f23ca45f65f24ed69c4'),
                        ('receiver-once.py','be5f7011d9e1e2369ff49235260a694fcac424302f3509506da717cd3f9b3c2b')]:
        src = previous.SETUP/name
        o.need(o.sha(src)==digest, 'changed predecessor operator')
        text = o.read(src).decode()
        for old,new in [(previous.SETUP,SETUP),(previous.WINDOW,WINDOW)]:
            o.need(text.count(old.name)==1, 'operator path mismatch')
            text = text.replace(old.name,new.name)
        if name=='observe.sh':
            o.need(text.count('member_window.py" ready')==1, 'operator stage mismatch')
            text = text.replace('member_window.py" ready','ac2_window.py" ready')
        result[name] = text.encode()
    return result


def expected(o):
    a = t_install(o)
    t = spec()
    o.need(o.sha(o.TOOLS/'coupler_ft1_first.py')==FIRST and o.read(t.tcl)==program(o),
           'changed RF selection or G readout')
    for name,body in operators(o).items():
        o.need(o.read(SETUP/name)==body, 'changed active operator')
    previous_proof = prior(o)
    p = o.get(previous.WINDOW/'plan.json')
    p.update(ws63_trial=WINDOW.name, hi3372_trial=WINDOW.name, media_stages_version=7,
             ws63_deployment=install.TRIAL.name, hi3372_original_deployment=previous.WINDOW.name,
             ws63_reused=True, hi3372_reused=True, ws63_source_revision=install.SOURCE,
             prior_t_window=previous.WINDOW.name, prior_window=previous.WINDOW.name,
             prior_t_verified=a['t_result_sha256'], t_install_sha256=CHECK,
             ws63_preimage_sha256=t.before, ws63_signed=t.signed, ws63_package=t.package,
             readback_309_expected=t.full, ws63_elf=t.elf, vendor_receipt_ac2_order_version=1,
             g_entry_sha256=o.sha(o.SELF), tcl_sha256=o.sha(t.tcl), member_profile_sha256=o.sha(Path(previous.__file__)),
             t_entry_sha256=o.sha(o.PEER/'observe_309.py'), media_t_deploy_sha256=o.sha(install.SELF),
             ac2_entry_sha256=o.sha(o.PEER/'media_ac2.py'), order_profile_sha256=o.sha(Path(__file__)),
             iq_entry_sha256=o.sha(o.TOOLS/'passive_transition.py'), rf_selection_sha256=FIRST,
             operator=o.sha(SETUP/'receiver-once.py'), observer_sha256=o.sha(SETUP/'observe.sh'),
             link_gate='Same installed EO01 G after isolated restart. Verified AC2_ORDER T. Two fresh media boots.',
             rf_gate='One dual capture. First strict T position only. Reject ambiguity or late verifier. No reselection.',
             **previous_proof)
    return p


def verify_plan(o):
    path = WINDOW/'plan.json'
    p = o.get(path)
    o.need(install.canonical(p)==install.canonical(expected(o)), 'changed AC2_ORDER plan')
    o.fields(p, role_order='FangGe G / WS63 23121309 T', controller=o.g.HI3372_CONTROLLER_PIN,
             rounds=1,retry=0,capture_seconds=30,nominal_frames=300,interval_us=10000,
             pcm_bytes=320,receive_first_us=400000,pcm_receive_cache_ms=60,stock_bandwidth=1,
             diagnostic_only=True,performance_eligible=False,same_boot_reuse=False,
             flash_range=[0x2d000,0x155000],ws63_flash_range=install.SCOPE,**spec().setting)
    o.iq.check_auxiliary(p,required=True)
    return dict(trial=WINDOW.name,plan_sha256=o.sha(path),g_entry_sha256=o.sha(o.SELF),
                tcl_sha256=o.sha(spec().tcl),hi3372_signed_sha256=previous.SIGNED,
                hi3372_elf_sha256=previous.ELF,controller_sha256=o.g.HI3372_CONTROLLER_PIN,serial=o.g.PROBE)


def t_receipt(o):
    o.no_abort(WINDOW)
    o.board_inputs(WINDOW,verify_plan(o)|prior(o)|o.g_install(WINDOW))
    return install.media_receipt(CHECK)


def freeze(o):
    o.need(Path.cwd()==o.ROOT and WINDOW.resolve()==WINDOW and SETUP.resolve()==SETUP, 'wrong workspace')
    t_install(o)
    prior(o)
    o.g_install(previous.WINDOW)
    generated = operators(o)
    tcl = program(o)
    WINDOW.mkdir(mode=0o700)
    for name,data in generated.items():
        with (SETUP/name).open('xb') as f:
            f.write(data)
    subprocess.run(['bash','-n',str(SETUP/'observe.sh')],check=True)
    with spec().tcl.open('xb') as f:
        f.write(tcl)
    check = o.static_check(WINDOW)
    row = expected(o)
    o.once(WINDOW/'plan.json',row)
    o.iq.requires_receiver(WINDOW,row)
    proof = verify_plan(o)
    inputs = set(o.PINS) | set(previous.PINS) | {
        WINDOW/'plan.json',spec().tcl,ISOLATED/'isolation.json',ISOLATED/'SHA256SUMS',
        previous.WINDOW/'flash3372/after.bin', previous.WINDOW/'plan.json',
        SETUP/'install-check.json',install.ART/'hi3372-ccm-dual-window-20261216/check-owners.sh'}
    inputs.update(SETUP/n for n in generated)
    inputs.update(install.TRIAL/n for n in install.inventory())
    inputs.update(install.BUILD/n for n in ('manifest.json','ws63-audio-sign.bin','ws63-audio-app.fwpkg','ws63-audio.elf'))
    inputs.update(o.PEER/n for n in ('ac2_install.py','ac2_window.py','member_window.py','media_observe.py',
        'observe_309.py','early_owner.py','member_events.py','rx_edge.py','media_ac2.py','loader_download.py',
        'fangge-acpu-releases.json','deploy_309.py','rom_loader.py','member_history.py','member_queue.py',
        'ac2_evidence.py','auth_choice.py','media_txpd.py','ccm_evidence.py'))
    inputs.update(o.TOOLS/n for n in ('passive_transition.py','passive_rx2.py','hardware_session.py',
                                      'runtime_image.py','coupler_rf.py','coupler_ft1_first.py'))
    with (SETUP/'armed.sha256').open('x') as f:
        f.write(previous.checklist(o,inputs))
    return dict(**proof,objects=len(check['objects']),preflight=check['tcl'],armed=o.sha(SETUP/'armed.sha256'))


if __name__=='__main__':
    import media_observe as o
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['freeze','ready'])
    os.umask(0o077)
    if parser.parse_args().stage=='freeze':
        result = freeze(o)
    else:
        subprocess.run(['sha256sum','--quiet','-c',str(SETUP/'armed.sha256')],check=True)
        result = t_receipt(o)
    print(json.dumps(result,indent=2))
