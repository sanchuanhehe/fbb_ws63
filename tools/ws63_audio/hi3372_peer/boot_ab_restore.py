"""Offline G restoration evidence for the single START A/B pair. No device access."""
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import same_member_g as g
from same_member_g import need, read, sha, fields, absent, ART, ROOT, PROBE, PACK, SIZE

BASE = ART/'hi3372-boot-ab-20261228'
INSTALL = BASE/'g-restore'
PREVIOUS, FULL = g.FULL, g.PREVIOUS
SIGNED = '37b3b44bf042a2d1f2be18b699c4a9a87e7664054220054d5a63a8a6c57ed623'
RESTORE = 'ace54bea1718cb33d4fbd8300bbedfdb405a95f0f8af6920e123b334dac62b36'
SEAL = '222b325073839912f23969e402b4062bfa1a1d7c269dac8fb05cb7aa8c62ebfe'


def artifacts():
    """Validate the archived pair and original install. No claim about live flash."""
    rows = read(g.INSTALL/'SHA256SUMS',SEAL).decode('ascii').splitlines()
    for line in rows:
        digest,name = line.split('  ./')
        read(g.INSTALL/name,digest)
    prior = g.receipt()
    fields(prior,flash_sha256=PREVIOUS,previous_sha256=FULL,signed=g.SIGNED,
           plan_sha256='988a9d14c04e5eeaf37911c36697d14a869b463de59f560566409d7bca1929e7')
    need(read(g.BEFORE,FULL).startswith(read(g.BASE,SIGNED)),'MEMBER_EVENTS signed image')
    read(PACK/'restore.fwpkg',RESTORE)
    return dict(flash_sha256=FULL,previous_sha256=PREVIOUS,signed=SIGNED,manifest_sha256=g.MANIFEST,
                restore_sha256=RESTORE,prior_install_seal=SEAL)


def _armed():
    raw = read(BASE/'armed.sha256')
    need(raw.strip(),'missing A/B freeze')
    return sha(raw)


def preflight():
    need(Path.cwd()==ROOT and BASE.resolve()==BASE and INSTALL==BASE/'g-restore','wrong G restore root')
    absent(BASE,'g-restore','media-abort.json')
    read(g.OWNERS,'21dfa1e37421425f030dbece6add45306c1a919b852dd290700bf5e4e42942c7')
    g.rom.check_image(read(g.LOADER))
    return dict(**artifacts(),armed_sha256=_armed())


def _action():
    armed = _armed()
    need(read(INSTALL/'g-action-used')==(armed+'\n').encode(),'missing or different A/B action')
    return armed


def ram():
    _action()
    absent(BASE,'media-abort.json')
    absent(INSTALL,'flash3372','first-boot','installed','flash3372.log')
    return g._ram(INSTALL/'ram-loader')


def _transfer(proof):
    # restore has precisely B4(full current), D2(full previous), B4(full previous).
    # Only install has a separate extension-sector read.
    absent(proof,'before-extension.bin')
    before, after = read(proof/'before.bin',PREVIOUS),read(proof/'after.bin',FULL)
    need(before==read(g.INSTALL/'flash3372/after.bin',PREVIOUS) and after==read(g.BEFORE,FULL),
         'G restore before or after differs')
    g.boot.receipt(proof,before,after,SIZE)
    events = [json.loads(line) for line in read(proof/'events.jsonl').splitlines()]
    line = g._Replay(proof)
    need(g.up.upload(line,g.d.START,SIZE)==before,'initial full B4')
    replay = [dict(stage='preimage-confirmed',sha256=PREVIOUS)]
    g.d.transmit(line,after,lambda stage,**data: replay.append(dict(stage=stage,**data)),window=SIZE)
    need(g.up.upload(line,g.d.START,SIZE)==after,'final full B4')
    replay.append(dict(stage='readback-confirmed',sha256=FULL,bytes=SIZE))
    need(replay==events,'unexpected G restore event ledger')
    return after,line.finish()


def complete():
    out = dict(**artifacts(),armed_sha256=_action())
    owners = [read(INSTALL/name) for name in ('owners-3372.log','owners-before-g.log','owners-after-g.log')]
    need(owners[0]==owners[1]==owners[2] and
         re.fullmatch(rb'HSLink=/dev/bus/usb/\d+/\d+, 309=/dev/bus/usb/\d+/\d+ P2=/dev/ttyUSB\d+ 309_uart=/dev/ttyUSB\d+\n',
                      owners[0]),'G/T owner mapping changed')
    out.update(g._ram(INSTALL/'ram-loader'))
    proof = INSTALL/'flash3372'
    after,pending = _transfer(proof)
    out.update(g._boot(INSTALL/'first-boot',proof,after,pending))
    return out


def receipt():
    need(read(INSTALL/'installed')==read(INSTALL/'g-action-used'),'no verified G restore')
    return complete()


if __name__=='__main__':
    actions = dict(artifacts=artifacts,preflight=preflight,ram=ram,complete=complete,receipt=receipt)
    if not sys.flags.isolated or not sys.dont_write_bytecode or len(sys.argv)!=2 or sys.argv[1] not in actions:
        raise SystemExit('use python3 -I -B for one offline restore check')
    print(json.dumps(actions[sys.argv[1]](),sort_keys=True))
