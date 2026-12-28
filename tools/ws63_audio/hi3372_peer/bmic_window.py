"""One authenticated G/T run without an SDR operator, after isolated 309 deployment."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace

import ac2_install as archive
import member_window as member

WINDOW = archive.ART/'hi3372-bmic-timing-20261228'
INPUT = archive.ART/'hi3372-bmic-input-20261228'
INPUT_SETUP = archive.ART/'hi3372-bmic-input-setup-20261228'
SETUP = archive.ART/'hi3372-bmic-timing-bound-setup-20261228'
ISOLATED = archive.ART/'hi3372-ac2-order-isolation-20261228'
OLD = archive.ART/'hi3372-ac2-order-20261228'
PRIOR_PLAN = 'c4303f9ccb7dd37c7039efd0d34588efe0a1986dbb782a36e157f6410fdb9ad4'
PRIOR_G = '1a1314bc4acdee09ac4044403b90097605010b4deddd233f2d5288128aac5e94'
TCL = '02a54b20206b3895120bd164ad565ed3ee7642e07f6161240e131fbe76d77847'
CHECK = '37554109dd645a4ff6f428ad988defe3e078ba50860b634f2c363f6e565ed62c'
INPUT_CHECK = 'ba6993fba7e96f61ea8a618b78daa87046388781c1f03d5346bbf488d2a01364'
RELEASE = INPUT_SETUP/'install-release/tools/ws63_audio/hi3372_peer'
INPUT_CODE = archive.ART/'hi3372-bmic-timing-setup-20261228/input-release/tools/ws63_audio/hi3372_peer'
PAIR = Path(__file__).with_name('bmic_observe.sh')
SETTING = dict(vendor_bmic_input_version=1,vendor_ac2_version=1,vendor_rx_guard_version=1,
               vendor_rx_label_version=1,vendor_link_check_version=1,vendor_iv_last_version=1)


def input_spec():
    import bmic_install as i
    return SimpleNamespace(build=i.BUILD,version=8,marker='BMIC_INPUT',name='media-bmic-input-8',
        before=i.BEFORE,full=i.WHOLE,signed=i.IMAGE,package=i.PACKAGE,manifest=i.MANIFEST,
        elf=i.ELF,length=i.LENGTH,end=i.SCOPE[1],tcl=INPUT/'operator.tcl',setting=SETTING)


def spec():
    import bmic_install as i
    c = i.TIMING
    return SimpleNamespace(build=c.BUILD,version=9,marker='BMIC_TIMING',name='media-bmic-timing-9',
        before=c.BEFORE,full=c.WHOLE,signed=c.IMAGE,package=c.PACKAGE,manifest=c.MANIFEST,
        elf=c.ELF,length=c.LENGTH,end=i.SCOPE[1],tcl=WINDOW/'operator.tcl',
        setting=dict(SETTING,vendor_query_rx_map_version=1,vendor_flush_first_version=1))


def receipt(*, historical=False):
    import bmic_install as i
    # Exact pre/post scope includes the *untouched* trailing sector. Never
    # substitute the shorter signed file hash for the actual AP1 readback.
    c = i.ARCHIVED if historical else i.TIMING
    checked = i.read(c.SETUP/'install-check.json',INPUT_CHECK if historical else CHECK)
    r = json.loads(checked)
    i.check(i.canonical(r)==checked and r['plan_sha256']==i.binding(c) and
            r['complete_readback'] is True and r['media_assessed'] is False and
            r['application_sha256']==c.AFTER and r['readback_sha256']==c.WHOLE and
            r['verified_scope']==i.READ_SCOPE and r['application_scope']==i.SCOPE and
            r['image']==c.IMAGE and r['package_sha256']==c.PACKAGE and len(r['evidence'])==19,
            'wrong T installation receipt')
    for name,digest in r['evidence'].items():
        i.read(c.TRIAL/name,digest)
    return r


def t_install(o, *, historical=False):
    r = receipt(historical=historical)
    return dict(t_result_sha256=r['evidence']['readback309/result.json'],
                t_signed_sha256=r['image'],t_flash_sha256=r['readback_sha256'])


def prior(o):
    import bmic_install as i
    i.prior_release()
    input_plan(o)
    return dict(prior_ack=i.TERMINAL,prior_g_receipt=o.sha(INPUT/'observed-3372/result.json'))


def input_prior(o):
    import bmic_install as i
    ack = ISOLATED/'isolation.json'
    o.need(o.sha(ack)==PRIOR_G and o.sha(ISOLATED/'SHA256SUMS')==i.ISOLATION and
           o.sha(OLD/'plan.json')==PRIOR_PLAN and o.sha(OLD/'operator.tcl')==TCL,
           'wrong prior isolation')
    o.fields(o.get(ack),trial=OLD.name,manifest=o.sha(OLD/'SHA256SUMS'),plan_sha256=PRIOR_PLAN,
             prior_receipt_sha256=o.sha(OLD/'observed-3372/result.json'),
             t_receipt_sha256=o.sha(OLD/'observe/result.json'),serial=o.g.PROBE,
             objects=48,code_witnesses=2,snapshot_verified=True,normal_release=False,
             quarantine=True,media_pass=False,same_boot_reuse=False,probe_exit=0,
             t_accounted=True,t_public_balanced=True,t_watch_retired=True,g_parent_down=True)
    o.fields(o.get(OLD/'observed-3372/result.json'),confirmed=True,g_parent_down=True,
             flash_sha256=member.FULL,snapshot_verified=True)
    o.fields(o.get(OLD/'passive-transition/result.json'),complete=True,restored=True,plan_sha256=PRIOR_PLAN)
    return dict(prior_ack=PRIOR_G,prior_g_receipt=o.sha(OLD/'observed-3372/result.json'))


def program(o, *, historical=False):
    """Same controller witnesses, read set and reset. Use actual G/T leases, no RF proxies."""
    text = archive.read(OLD/'operator.tcl',TCL).decode()
    for old,new in ((OLD.name,INPUT.name if historical else WINDOW.name),
                    ('$root passive-transition armed.json','$out armed'),
                    ('[file exists [file join $root passive-transition result.json]]',
                     '[file exists [file join $root passive-transition]]'),
                    ('![file isfile [file join $root passive-transition result.json]]',
                     '![file isfile [file join $root observe-exits.json]]')):
        o.need(text.count(old)==1,'unexpected historical Tcl')
        text = text.replace(old,new)
    return text.encode()


def no_rf(o):
    o.absent(WINDOW,'passive-transition','passive-inventory','rf.exit','rf.log','media-abort.json',
             'mode-abort.json','live-map-go')


def armed(o):
    no_rf(o)
    o.need((WINDOW/'observe-attempt').is_dir() and not (WINDOW/'observe-attempt').is_symlink(),
           'no paired observation lease')
    o.absent(WINDOW,'observe-exits.json','observed-3372/window.json','observed-3372/result.json')


def retired(o):
    o.fields(o.get(WINDOW/'observe-exits.json'),ws63=0,fangge=0)
    t = o.get(WINDOW/'observe/result.json')
    o.fields(t,boot_count=1,start_seen=True,query_media=True,window_seconds=30,
             iq_captures=0,nominal_source_ms=3000,serial='23121309')
    o.need(30<=t['elapsed_seconds']<60 and t['installation_receipt']==CHECK,'short or foreign T window')
    no_rf(o)


def marker(uart):
    # This profile has the authenticated child installer and no deferred RF verifier.
    # A marker authorizes the existing G boot only. Negotiation is checked afterwards.
    archive.check(not any(x in uart for x in (b' RF_KAT ',b' RF_IMPORT_KAT ',b' RF_MEDIA_KAT ',
                  b' RF_RECEIPTS ',b' RF_COMPARE ')) and
                  uart.count(b'[AUDIO] STARTUP pcm_startup=ready-gate result=0 ')==1,
                  'wrong T startup profile')


def t_receipt(o):
    armed(o)
    o.board_inputs(WINDOW,verify_plan(o)|prior(o)|o.g_install(WINDOW))
    r = receipt()
    return dict(image=r['image'],package_sha256=r['package_sha256'],readback_sha256=r['readback_sha256'],
                installation_receipt=CHECK,installation=r['trial'],iq_captures=0)


def archived_plan(o):
    """Replay the sealed v7 identity. Do not hash v8 live sources into old receipts."""
    p = o.get(OLD/'plan.json')
    o.need(o.sha(OLD/'plan.json')==PRIOR_PLAN and o.sha(OLD/'operator.tcl')==TCL,
           'unsealed AC2_ORDER window')
    o.fields(p, g_entry_sha256=o.sha(RELEASE/'media_observe.py'),
             t_entry_sha256=o.sha(RELEASE/'observe_309.py'),
             ac2_entry_sha256=o.sha(RELEASE/'media_ac2.py'),
             order_profile_sha256=o.sha(RELEASE/'ac2_window.py'),
             media_t_deploy_sha256=o.sha(RELEASE/'ac2_install.py'),
             tcl_sha256=TCL,signed=member.SIGNED,elf=member.ELF,
             controller=o.g.HI3372_CONTROLLER_PIN,media_stages_version=7)
    o.iq.check_auxiliary(p,required=True)
    return dict(trial=OLD.name,plan_sha256=PRIOR_PLAN,g_entry_sha256=p['g_entry_sha256'],
                tcl_sha256=TCL,hi3372_signed_sha256=member.SIGNED,hi3372_elf_sha256=member.ELF,
                controller_sha256=o.g.HI3372_CONTROLLER_PIN,serial=o.g.PROBE)


def input_plan(o):
    # Reproduce the prior identity against its sealed v8 operators and readback.
    import bmic_install as i
    path = INPUT/'plan.json'
    p = o.get(path)
    o.need(o.sha(path)=='7e00b0781cf07096694ca4dab2cf44731ed0414cef3264577558f33c4003aeed' and
           o.read(INPUT/'operator.tcl')==program(o,historical=True),'unsealed v8 plan')
    o.fields(p,media_stages_version=8,controller=o.g.HI3372_CONTROLLER_PIN,ws63_trial=INPUT.name,
             signed=member.SIGNED,elf=member.ELF,tcl_sha256=o.sha(INPUT/'operator.tcl'),
             g_entry_sha256=o.sha(INPUT_CODE/'media_observe.py'),t_entry_sha256=o.sha(INPUT_CODE/'observe_309.py'),
             media_t_deploy_sha256=o.sha(i.V8_OPERATOR),bmic_profile_sha256=o.sha(INPUT_CODE/'bmic_window.py'),
             ac2_entry_sha256=o.sha(INPUT_CODE/'media_ac2.py'),observer_sha256=o.sha(INPUT_CODE/'bmic_observe.sh'),
             t_install_sha256=INPUT_CHECK,ws63_signed=i.IMAGE,ws63_package=i.PACKAGE,
             readback_309_expected=i.WHOLE,ws63_application_sha256=i.AFTER,
             prior_t_verified=t_install(o,historical=True)['t_result_sha256'],**input_prior(o),**SETTING)
    return dict(trial=INPUT.name,plan_sha256=o.sha(path),g_entry_sha256=p['g_entry_sha256'],
                tcl_sha256=p['tcl_sha256'],hi3372_signed_sha256=member.SIGNED,
                hi3372_elf_sha256=member.ELF,controller_sha256=p['controller'],serial=o.g.PROBE)


def timing_operator(name):
    path = archive.ART/'hi3372-bmic-timing-bound-setup-20261228/window-release/tools/ws63_audio/hi3372_peer'/name
    archive.read(path,{'media_observe.py':'ccb81bec90c4a635da6fb388eb00b94432a04c22f38b52a9baa3f23c3e65b633',
                       'bmic_window.py':'655b4ee4c1d10c35f234d8bb4e41a5f70881049d2b91951162a7aa5465cb17ac'}[name])
    return path


def expected(o):
    import bmic_install as i
    t = spec()
    prior_verified = prior(o)
    detail = t_install(o)
    o.need(o.read(t.tcl)==program(o),'different timing program')
    # Start from the actual v8 plan. Inherit the radio, media and release criteria unchanged.
    p = o.get(INPUT/'plan.json')
    p.update(ws63_trial=WINDOW.name,hi3372_trial=WINDOW.name,media_stages_version=t.version,
             ws63_deployment=i.TIMING.TRIAL.name,ws63_source_revision=i.TIMING.SOURCE,
             prior_t_window=INPUT.name,prior_window=INPUT.name,prior_t_verified=detail['t_result_sha256'],
             t_install_sha256=CHECK,ws63_preimage_sha256=t.before,ws63_signed=t.signed,ws63_package=t.package,
             readback_309_expected=t.full,ws63_elf=t.elf,ws63_flash_range=i.SCOPE,ws63_verified_range=i.READ_SCOPE,
             ws63_application_sha256=i.TIMING.AFTER,g_entry_sha256=o.sha(o.g_entry(WINDOW)),tcl_sha256=o.sha(t.tcl),
             member_profile_sha256=o.sha(Path(member.__file__)),t_entry_sha256=o.sha(o.PEER/'observe_309.py'),
             media_t_deploy_sha256=o.sha(i.SELF),ac2_entry_sha256=o.sha(o.PEER/'media_ac2.py'),
             bmic_profile_sha256=o.sha(timing_operator('bmic_window.py') if
                 WINDOW==archive.ART/'hi3372-bmic-timing-20261228' else Path(__file__)),observer_sha256=o.sha(PAIR),
             normal_retirement_reader=o.sha(o.PEER/'bmic_exit.py'),
             timing_gate='Require both retired callback map and first in-flight clock. Neither proves ACK.',
             **prior_verified,**t.setting)
    return p


def verify_plan(o):
    import bmic_install as i
    path = WINDOW/'plan.json'
    p = o.get(path)
    o.need(i.canonical(p)==i.canonical(expected(o)),'changed timing plan')
    o.fields(p,role_order='FangGe G / WS63 23121309 T',controller=o.g.HI3372_CONTROLLER_PIN,
             rounds=1,retry=0,capture_seconds=30,nominal_frames=300,interval_us=10000,
             pcm_bytes=320,receive_first_us=400000,pcm_receive_cache_ms=60,stock_bandwidth=1,
             diagnostic_only=True,performance_eligible=False,same_boot_reuse=False,iq_captures=0,
             hi3372_original_deployment=member.WINDOW.name,ws63_reused=True,hi3372_reused=True,
             signed=member.SIGNED,elf=member.ELF,flash_range=[0x2d000,0x155000],
             ws63_flash_range=i.SCOPE,ws63_verified_range=i.READ_SCOPE,**spec().setting)
    return dict(trial=WINDOW.name,plan_sha256=o.sha(path),g_entry_sha256=p['g_entry_sha256'],
                tcl_sha256=o.sha(spec().tcl),hi3372_signed_sha256=member.SIGNED,
                hi3372_elf_sha256=member.ELF,controller_sha256=o.g.HI3372_CONTROLLER_PIN,serial=o.g.PROBE)


def freeze(o):
    import bmic_install as i
    import deploy_309 as d
    o.need(Path.cwd()==o.ROOT and WINDOW.resolve()==WINDOW and SETUP.resolve()==SETUP,'wrong workspace')
    o.absent(SETUP,'armed.sha256')
    t_install(o)
    prior(o)
    o.g_install(member.WINDOW)
    subprocess.run(['bash','-n',str(PAIR)],check=True)
    WINDOW.mkdir(mode=0o700)
    with spec().tcl.open('xb') as out:
        out.write(program(o))
    check = o.static_check(WINDOW)
    o.once(WINDOW/'plan.json',expected(o))
    proof = verify_plan(o)
    inputs = set(o.PINS) | set(member.PINS) | set(d.PINS) | {
        WINDOW/'plan.json',spec().tcl,ISOLATED/'isolation.json',ISOLATED/'SHA256SUMS',PAIR,
        member.WINDOW/'flash3372/after.bin',member.WINDOW/'plan.json',OLD/'operator.tcl',
        OLD/'plan.json',OLD/'observed-3372/result.json',OLD/'observe/result.json',
        SETUP/'install-plan.json',SETUP/'install-check.json',i.PREVIOUS_RESULT/'paired.json',i.PREVIOUS_RESULT/'terminal-verified.json',
        INPUT/'plan.json',INPUT/'operator.tcl',INPUT/'observed-3372/result.json',i.FAILED/'SHA256SUMS',
        o.PEER/'bmic_exit.py',i.V8_OPERATOR,INPUT_SETUP/'install-check.json'}
    inputs.update(i.TIMING.TRIAL/n for n in receipt()['evidence'])
    inputs.update(i.TIMING.BUILD/n for n in ('manifest.json',d.APP,d.PKG,'ws63-audio.elf'))
    inputs.update(o.PEER/n for n in ('bmic_window.py','bmic_install.py','ac2_install.py','ac2_window.py',
        'member_window.py','media_observe.py','observe_309.py','early_owner.py','member_events.py',
        'rx_edge.py','media_ac2.py','loader_download.py','fangge-acpu-releases.json','deploy_309.py',
        'rom_loader.py','member_history.py','member_queue.py','ac2_evidence.py','auth_choice.py',
        'media_txpd.py','ccm_evidence.py'))
    inputs.update(o.t.HS/n for n in archive.HS_PINS)
    with (SETUP/'armed.sha256').open('x') as f:
        f.write(member.checklist(o,inputs))
    return dict(**proof,objects=len(check['objects']),preflight=check['tcl'],armed=o.sha(SETUP/'armed.sha256'))


if __name__=='__main__':
    import media_observe as o
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('stage',choices=['freeze','ready'])
    os.umask(0o077)
    if parser.parse_args().stage=='freeze':
        result = freeze(o)
    else:
        subprocess.run(['sha256sum','--quiet','-c',str(SETUP/'armed.sha256')],check=True)
        no_rf(o)
        o.absent(WINDOW,'observe-attempt','observe','observed-3372')
        result = o.board_inputs(WINDOW,verify_plan(o)|prior(o)|o.g_install(WINDOW))
    print(json.dumps(result,indent=2))
