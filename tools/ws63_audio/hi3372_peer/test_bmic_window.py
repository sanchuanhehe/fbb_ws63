"""Paired UART/retirement gates. No probe, flash, RF or board launch."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import bmic_window as w
import media_observe as o


class Window(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.trial = Path(tmp.name)/'ws63-audio'/w.WINDOW.name
        self.trial.mkdir(parents=True)
        for obj,attr in ((w,'WINDOW'),(o,'BMIC')):
            patcher = patch.object(obj,attr,self.trial)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.script = w.spec().tcl
        self.script.write_bytes(w.program(o))
        self.p = w.expected(o)
        self.plan = self.trial/'plan.json'
        self.plan.write_text(json.dumps(self.p))

    def test_profiles(self):
        self.assertEqual(w.verify_plan(o)['trial'],self.trial.name)
        self.assertEqual(o.static_check(self.trial)['objects'],o.layout(o.MEMBER))
        self.assertEqual(o.t_install(self.trial)['t_flash_sha256'],w.spec().full)
        self.assertEqual(o.g_image(self.trial),o.g_image(o.MEMBER))
        self.assertEqual(self.p['ws63_flash_range'][1]+4096,self.p['ws63_verified_range'][1])
        self.assertNotIn('passive_iq_auxiliary',self.p)
        self.assertFalse(any(k.startswith('vendor_receipt') for k in self.p))
        self.assertNotIn('receiver-once',w.PAIR.read_text())
        self.assertEqual(w.PAIR.read_text().count('--label-status-parent-window'),1)
        self.assertEqual(o.stock.isolate_program(o,self.trial).count(b'hi3372_chip_reset run'),1)

    def test_v8_is_read_only_and_terminal_proof_is_scoped(self):
        # Replay the real, archived ordering. A missing retirement, wrong order
        # or status change must fail even when a terminal "down" line is present.
        for stage in ('isolate','idle','window','retired'):
            self.assertRaises(ValueError,o.operation,w.INPUT,stage)
        self.assertRaises(ValueError,o.t_window,w.INPUT)
        self.assertEqual(o.plan(w.INPUT)['trial'],w.INPUT.name)
        self.assertEqual(o.t_install(w.INPUT)['t_flash_sha256'],w.input_spec().full)
        self.assertNotEqual(o.t_install(self.trial),o.t_install(w.INPUT))
        self.assertEqual(self.p['prior_window'],w.INPUT.name)
        for key in ('vendor_query_rx_map_version','vendor_flush_first_version'):
            self.assertEqual(self.p[key],1)
            self.plan.write_text(json.dumps(self.p|{key:0}))
            self.assertRaises(ValueError,w.verify_plan,o)
        raw = o.read(w.INPUT/'observe/23121309.uart.bin')
        before = o.get(w.INPUT/'observe/result.json')['reset_boundary']['offset']
        self.assertEqual(o.t_quiet_for_trial(self.trial,raw[before:]),'connected_then_disconnected')
        for old,new in ((b'collected=300',b'collected=299'),
                        (b'PARENT_AUTH_RETIRED',b'PARENT_RETIRE_MISSING'),
                        (b'state=98 down=1',b'state=98 down=0')):
            self.assertIn(old,raw[before:])
            self.assertRaises(ValueError,o.t_quiet_for_trial,self.trial,raw[before:].replace(old,new))

    def test_crossed(self):
        for k,v in [('iq_captures',1),('receive_first_us',0),('same_boot_reuse',True),
                    ('vendor_bmic_input_version',False),('retry',1),('vendor_receipt_version',1),
                    ('controller','0'*64),('t_install_sha256','1'*64),('pcm_bytes',323)]:
            self.plan.write_text(json.dumps(self.p|{k:v}))
            self.assertRaises(ValueError,w.verify_plan,o)
        self.assertRaises(ValueError,o.operation,o.ORDER,'window')
        self.assertRaises(ValueError,o.t.capture,o.ORDER,o.ORDER/'observe',True)

    def test_tcl_actual_preconditions(self):
        # Execute the entire pre-init block, stopping at a mock init. No target commands.
        script = self.trial/'pre-init.tcl'
        script.write_text('proc init {} {puts ready;exit 0}\nsource [lindex $argv 0]\n')
        def reached(stage):
            return subprocess.run(['tclsh',str(script),str(self.script)],capture_output=True,
                    env=o.environment(self.trial,stage),check=False).stdout==b'ready\n'
        g = o.outdir(self.trial,'boot')
        for name in ('observed-3372/boot-operation.json','observed-3372/mode-g-start.json',
                     'hi3372-boot-records/result.json','observe/announce-request.json'):
            f = self.trial/name
            f.parent.mkdir(exist_ok=True)
            f.touch()
        self.assertFalse(reached('boot'))
        (g/'armed').write_text('1')
        self.assertTrue(reached('boot'))
        (self.trial/'passive-transition').mkdir()
        self.assertFalse(reached('boot'))
        (self.trial/'passive-transition').rmdir()
        (g/'retired-operation.json').touch()
        (g/'window.json').touch()
        (self.trial/'observe/result.json').touch()
        self.assertFalse(reached('retired'))
        (self.trial/'observe-exits.json').touch()
        self.assertTrue(reached('retired'))
        self.assertFalse(reached('boot'))

    def test_retirement(self):
        (self.trial/'observe-attempt').mkdir()
        o.require_armed(self.trial)
        (self.trial/'observe').mkdir()
        result = dict(boot_count=1,start_seen=True,query_media=True,window_seconds=30,
                      iq_captures=0,nominal_source_ms=3000,serial='23121309',elapsed_seconds=30.01,
                      installation_receipt=w.CHECK)
        o.once(self.trial/'observe/result.json',result)
        for g,t in [(0,1),(1,0),(0,0)]:
            (self.trial/'observe-exits.json').write_text(json.dumps(dict(fangge=g,ws63=t)))
            self.assertRaises(ValueError,o.require_armed,self.trial)
            if not (g or t):
                w.retired(o)
            else:
                self.assertRaises(ValueError,w.retired,o)
        (self.trial/'observe/result.json').write_text(json.dumps(result|dict(elapsed_seconds=29.99)))
        self.assertRaises(ValueError,w.retired,o)

    def test_no_receipt_profile(self):
        raw = (w.OLD/'observe/23121309.uart.bin').read_bytes()
        self.assertRaises(ValueError,w.marker,raw)
        clean = b'[AUDIO] STARTUP pcm_startup=ready-gate result=0 armed_us=123'
        w.marker(clean)
        self.assertRaises(ValueError,w.marker,clean+clean)
        self.assertRaises(ValueError,w.marker,b'')
