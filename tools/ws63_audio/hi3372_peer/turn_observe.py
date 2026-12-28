"""One TURN observation of the installed RS01 G. No image or layout changes."""
import sys
from types import SimpleNamespace

import restart_slots_observe as rs
from restart_slots_observe import (release, g, deploy, CONTROLLER, RECORD, image, references,
                                   slots, fields, need, read, sha)
from restart_slots_observe import o as media

W = media.ART/'hi3372-turn-20261228'
SOURCE = rs.W/'operator.tcl'
ORIGINAL = '13ab502b753cda98a71003f68f510d74a3df23448225daffc5fa13fa2ac57af5'
PROFILE = '07d5a4a10323d0a6a20d324f9ee63efe1c31c4a69182c4d03ce02fb55be6ccb3'
ISOLATE = 'a53490ca07240e5b370690b129bf1f2dfbe6c9915e0f262bebf5b21b39307cf0'
READER = 'd1d2dad2b96f5e4b1768df50a9288043bddf15ee236b61d5f995ae48deadec80'
OPERATOR = 'e01dfbc591ce36a54356beffc4ff3dca683bcfac5e17f65033ec2913002e590c'


def _scope(trial):
    need(trial == W == media.ART/'hi3372-turn-20261228' and W.resolve() == W and
         rs.W == release.W == media.RS01 and W != rs.W, 'wrong TURN fixture')


def spec():
    return SimpleNamespace(tcl=W/'operator.tcl', name='turn-retained-2x300')


def _program(rows):
    text = release.read(SOURCE, ORIGINAL)
    need(text == rs._program(rows) and text.count(rs.W.name.encode()) == 1,
         'unexpected installed observer')
    text = text.replace(rs.W.name.encode(), W.name.encode())
    need(release.sha(text) == PROFILE, 'TURN Tcl mismatch')
    return text


def program():
    _scope(W)
    return _program(rs.objects())


def layout(trial):
    _scope(trial)
    rows = rs.objects()
    need(read(spec().tcl) == _program(rows), 'changed TURN observer')
    return rows


def isolation():
    """Exact single PMU command used before the B idle sample. No application loader."""
    script = media.stock.isolate_program(media, media.BMIC)
    need(release.sha(script) == ISOLATE, 'changed isolated G restart')
    return script


# Private copies only. Neither the original path dispatch nor any old file changes.
# All methods inspecting trial identity or timestamps run on the new root.
o = release._profile(media, OPERATOR, (
    'profile','g_signed','g_image','environment','preflight','layout','log_proof','idle_state',
    'raw_witness','snapshot','require_armed','arm_digest','marker_info','observe','window_witness'),
    RS01=W, _rs01=lambda:sys.modules[__name__])
for name in ('get','absent','outdir','once','no_abort','read','sha'):
    setattr(o, name, getattr(media, name))
_witness = release._profile(rs.old, rs.READER, ('armed','raw_witness'),
    W=W, _scope=_scope, _template=rs._template, references=references, o=o)
armed, raw_witness = _witness.armed, _witness.raw_witness
_checked = release._profile(rs, READER, ('records','extract'),
    W=W, _scope=_scope, o=o, spec=spec, raw_witness=raw_witness)
records, extract = _checked.records, _checked.extract
