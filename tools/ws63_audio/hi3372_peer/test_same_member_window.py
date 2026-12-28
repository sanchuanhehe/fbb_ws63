"""Offline exercise of the sealed two-start window. No device or probe is opened."""
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

import same_member_window as w
import same_member_archive as a


class Retained(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'ws63-audio'
        self.root.mkdir()
        self.base = self.root/w.W.name
        install = self.root/'empty-install'
        install.mkdir()
        for owner,name,value in (
            (w,'W',self.base),(w.o,'RETAINED',self.base),(w.fg,'TRIAL',self.base),
            (w.fg,'INSTALL',install),(w,'TCL',self.base/'operator.tcl'),
            (w,'ARMED',self.root/'armed.sha256')):
            p = patch.object(owner,name,value)
            p.start()
            self.addCleanup(p.stop)

    def script(self):
        self.base.mkdir()
        w.TCL.write_bytes(w.program())

    def test_freeze_and_refuse_changed_inputs(self):
        # Use the actual pinned build, UART boot and readback, but a temporary
        # operator and witness. Exercise the G preflight even after deployment.
        self.assertRaisesRegex(ValueError,'changed 309 plan',w.tx.binding)
        # Keep just the three source blobs verified by original_tools. They
        # are read as plan inputs, never imported or executed.
        paths = (w.tx.SELF,w.SELF,w.o.SELF)
        sources = {}
        git, read = subprocess.check_output, Path.read_bytes
        def remember(argv,**kw):
            raw = git(argv,**kw)
            path = w.ROOT/argv[-1].removeprefix(a.OPERATOR+':')
            if path in paths:
                sources[path] = raw
            return raw
        with patch.object(w,'ARMED',a.S/'armed.sha256'), patch.object(subprocess,'check_output',remember):
            a.original_tools()
        self.assertEqual(set(sources),set(paths))
        def historical(path):
            return sources[path] if path in sources else read(path)
        with patch.object(Path,'read_bytes',historical), \
             patch.object(w,'inputs',side_effect=lambda:[w.SELF,w.TCL,self.base/'plan.json']):
            frozen = w.freeze()
            self.assertEqual(w.read(self.base/'plan.json'),w.read(a.W/'plan.json'))
            self.assertEqual(frozen['preflight'],['MEDIA_VALID '+s+' 192' for s in ('idle','boot','retired')])
            self.assertEqual(w.before_g()['plan_sha256'],frozen['plan_sha256'])
            self.assertRaises(ValueError,w.freeze)
            (self.base/'observe-attempt').mkdir()
            self.assertRaises(ValueError,w.before_g)
            p = self.base/'plan.json'
            p.write_bytes(w.canonical(w.get(p)|dict(starts=1)))
            w.ARMED.write_bytes(w.seal())
            self.assertRaises(ValueError,w.check)

    def test_tcl_pre_init(self):
        self.script()
        wrapper = self.root/'dry.tcl'
        wrapper.write_text('proc init {} {puts reached;exit 0}\nsource [lindex $argv 0]\n')
        def reached(stage):
            return subprocess.run(['tclsh',str(wrapper),str(w.TCL)],capture_output=True,
                env=w.o.environment(self.base,stage),timeout=5).stdout==b'reached\n'
        idle = w.o.outdir(self.base,'idle')
        obs = w.o.outdir(self.base,'boot')
        idle.mkdir()
        obs.mkdir()
        self.assertFalse(reached('idle'))
        (idle/'idle-operation.json').touch()
        self.assertTrue(reached('idle'))
        self.assertFalse(reached('boot'))
        (self.base/'observe').mkdir()
        for name in ('boot-operation.json','mode-g-start.json','armed'):
            (obs/name).touch()
        (self.base/'observe/announce-request.json').touch()
        (idle/'result.json').touch()
        self.assertTrue(reached('boot'))
        self.assertFalse(reached('idle'))
        (obs/'window.json').touch()
        (obs/'retired-operation.json').touch()
        (self.base/'observe/result.json').touch()
        self.assertFalse(reached('retired'))
        (self.base/'observe-exits.json').touch()
        self.assertTrue(reached('retired'))
        self.assertFalse(reached('boot'))

    def test_real_309_session_before_enter(self):
        self.base.mkdir()
        live = w.session_t(self.base)
        self.assertEqual(w.get(self.base/'fixture.json'),w.d.rf.mapping())
        self.assertEqual(w.get(self.base/'devices.json'),live.mapping)
        self.assertEqual(list(live.mapping),[w.SERIAL])
        self.assertEqual(live.ports,{})
        self.assertRaises(ValueError,w.session_t,self.base)

    def test_idle_fixed_objects(self):
        # Previous real idle objects with the new versioned BSS extents.
        self.script()
        idle = w.o.outdir(self.base,'idle')
        idle.mkdir()
        for name,(_,_,n) in w.layout().items():
            if name in w.NEW or name in ('tx-handoff','tx-dispatch'):
                raw = bytes(n)
            else:
                raw = w.read(w.o.outdir(w.PREVIOUS,'idle')/(name+'.bin'))
            self.assertEqual(len(raw),n,name)
            (idle/(name+'.bin')).write_bytes(raw)
        w.records(idle,'idle')
        w.o.idle_state(idle)
        (idle/'first-media.bin').write_bytes(b'x'+bytes(959))
        self.assertRaises(ValueError,w.records,idle,'idle')
        (idle/'tx-handoff.bin').write_bytes(b'x'+bytes(399))
        self.assertRaises(ValueError,w.o.idle_state,idle)

    def test_actual_announce_stale_gate_and_no_v9(self):
        self.script()
        out = self.base/'observe'
        obs = w.o.outdir(self.base,'boot')
        out.mkdir()
        obs.mkdir()
        raw = w.read(w.tx.TRIAL/'boot309'/f'{w.SERIAL}.uart.bin')
        pos = raw.index(w.t.ANNOUNCE)
        w.marker(raw[:pos])
        self.assertRaises(ValueError,w.marker,raw[:pos].replace(w.MARKER,w.MARKER+b' stale'))
        self.assertRaises(ValueError,w.marker,w.read(w.PREVIOUS/'observe'/f'{w.SERIAL}.uart.bin'))
        w.once(self.base/'plan.json',{})
        (self.base/'observe-attempt').mkdir()
        w.once(self.base/'observe-attempt/owner.json',dict(pid=os.getpid(),plan=w.sha(self.base/'plan.json')))
        arm = time.monotonic_ns()
        gate = dict(window=self.base.name,flags=w.spec().name,tcl_sha256=w.sha(w.TCL),
                    signed=w.fg.SIGNED,stage='before-init',armed_ns=arm,plan_sha256=w.sha(self.base/'plan.json'))
        w.once(obs/'armed',arm)
        w.once(obs/'tcl-preflight.json',gate)
        (out/'23121309.uart.bin').write_bytes(raw[:pos+len(w.t.ANNOUNCE)])
        mark = dict(serial=w.SERIAL,uart_offset=pos,text=w.t.ANNOUNCE.decode(),receipt_monotonic_ns=arm-1)
        path = out/'announce-request.json'
        w.once(path,mark)
        self.assertRaises(ValueError,w.o.marker_info,self.base,arm,gate)
        self.assertFalse((obs/'mode-g-start.json').exists())
        fresh = mark|dict(receipt_monotonic_ns=time.monotonic_ns())
        path.write_bytes(w.canonical(fresh))
        self.assertEqual(w.o.marker_info(self.base,arm,gate)['marker'],fresh)
        self.assertFalse(w.q.quiet_t(w.read(w.PREVIOUS/'observe'/f'{w.SERIAL}.uart.bin')))


if __name__=='__main__':
    unittest.main()
