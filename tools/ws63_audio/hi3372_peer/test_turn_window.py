"""Synthetic host gates and sealed RS01 captures only. No probe, UART or SDK."""
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import turn_window as w


class Guard(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()/'ws63-audio'/w.W.name
        self.root.mkdir(parents=True)
        for obj,func in ((w.d,'owner_guard'), (w.deploy,'install'), (w.g,'p2_port'),
                         (w.g,'require_free_retired_probe'), (w.o,'snapshot')):
            self.enterContext(patch.object(obj,func,side_effect=AssertionError('hardware')))

    def test_frozen_retirement_and_remaining_reference(self):
        self.assertTrue(w.prior()['prior_normal_release'])
        review = w.o.get(w.prev.SETUP/'rs-review.json')
        ledger = w.o.get(w.ARCHIVES[-1][0]/'receipt.json')
        j=review['result']['joint']
        for row,name in ((j['g']['credit_tail']['samples']['after'],'pending'),
                         (j['t']['ledger']['custody'],'borrowed'), (j['t']['ledger']['tx_drain'],'held'),
                         (j['t']['ledger']['rx_drain'],'held'), (j['t']['ledger']['custody'],'active_bindings')):
            with patch.dict(row,{name:1}):
                self.assertRaises(ValueError,w._retired,review,ledger)
        with patch.dict(j['g']['windows'][1]['checks'],stop=False):
            self.assertRaises(ValueError,w._retired,review,ledger)

    def test_missing_pin_or_operator(self):
        with patch.object(w,'BOUND',None):
            self.assertRaises(ValueError,w.static)
        self.assertEqual(w.prev.T_SECS,42)
        self.assertNotEqual(w.W,w.prev.W)
        self.assertEqual(w.base.paired.__code__,w.prev.old.paired.__code__)
        self.assertEqual(w.o.observe.__code__,w.media.observe.__code__)
        self.assertEqual(w.r.extract.__code__,w.prev.r.extract.__code__)
        self.assertEqual(w.retired.__code__,w.prev.old.retired.__code__)
        with patch.dict(w.retired.__globals__,paired=lambda:({},b'bad T')):
            self.assertRaises(ValueError,w.retired)
        w.o.snapshot.assert_not_called()

    def test_old_or_still_announcing_install(self):
        t=w.target
        for name in ('boot309','readback309'):
            (self.root/name).mkdir()
        (self.root/'boot309/23121309.uart.bin').write_bytes(b'boot')
        (self.root/'readback309/result.json').write_bytes(b'example')
        (self.root/'installed.json').write_bytes(b'example')
        boot=dict(serial=w.SERIAL, confirmed=True, stop_callback=True, removal_callback=True,
                  connection_seen=False, parent_timeout_stage=14, pairing_events=0,
                  authentication_events=0, primary_requests=0, uart_sha256=t.sha(b'boot'))
        row=dict(trial=self.root.name,serial=w.SERIAL,plan_sha256='7'*64,elf=t.ELF,package=t.PACKAGE,
                 t_signed_sha256=t.IMAGE,t_flash_sha256=t.WHOLE,read_scope=t.READ_SCOPE,application_scope=t.SCOPE,
                 prior_plan=w.OLD_PLAN, prior_normal_release=True, prior_t_quiet='connected_then_disconnected',
                 fresh_boot_required=True, same_boot_reuse=False, retries=0, iq_captures=0, media_session=False,
                 vendor_turn_version=1, pre_reads=2, ap1_reads=3, fangge_actions=0,
                 build=t.BUILD.name,source=t.SOURCE,signed=t.IMAGE,manifest=t.MANIFEST,
                 expected_readback=t.WHOLE,length=t.LENGTH,application=t.AFTER,
                 complete_readback=True,installs=1,t_result_sha256=t.sha(b'example'),boot=boot)
        with (patch.object(w,'W',self.root), patch.object(w,'BOUND','7'*64),
              patch.object(w,'static',return_value={}), patch.object(t,'verified_install',return_value=row)):
            p=w.contract()
            self.assertEqual([p[k] for k in ('g_installs','g_idle_restarts','g_marker_restarts',
                't_capture_seconds','g_capture_seconds','retry','opens','starts','stops','releases','iq_captures')],
                [0,1,1,52,30,0,1,2,2,1,0])
            self.assertEqual(p['source_ms'],[3000,3000])
            for key,v in (('trial',w.prev.W.name),('installs',0),('complete_readback',False),
                          ('read_scope',[0x230000,0x3ca000]),('t_result_sha256','0'*64)):
                with patch.dict(row,{key:v}):
                    self.assertRaises(ValueError,w.contract)
            for key,v in (('connection_seen',True),('stop_callback',False),
                          ('removal_callback',False),('primary_requests',1)):
                with patch.dict(boot,{key:v}):
                    self.assertRaises(ValueError,w.contract)

    def test_read_profile_and_live_extents(self):
        # Private TURN paths. Only the completed RS01 records are copied, never any real TURN output.
        mod='offline_turn_reader'
        spec=importlib.util.spec_from_file_location(mod,w.r.__file__)
        r=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,{mod:r}),patch.object(w.media,'ART',self.root.parent):
            spec.loader.exec_module(r)
            self.assertEqual(r.W,self.root)
            r.spec().tcl.write_bytes(r.program())
            self.assertEqual((r.sha(r.spec().tcl),r.release.sha(r.isolation())),(r.PROFILE,r.ISOLATE))
            for stage in ('idle','boot','retired'):
                self.assertEqual(r.o.preflight(self.root,stage),'MEDIA_VALID '+stage+' 200')
            for stage in ('idle','retired'):
                dst=r.o.outdir(self.root,stage)
                shutil.copytree(w.o.outdir(w.prev.W,stage),dst)
                raw=r.raw_witness(self.root,stage)
                row=r.o.get(dst/'result.json')
                w.fields(row,**raw)
                if stage=='idle':
                    path=dst/'restart-slots.bin'
                    path.write_bytes(b'1'*64)
                    self.assertRaises(ValueError,r.raw_witness,self.root,stage)
                else:
                    self.assertTrue(raw['g_parent_down'])
                    (dst/'alien.bin').touch()
                    self.assertRaises(ValueError,r.raw_witness,self.root,stage)
            r.spec().tcl.write_bytes(r.read(r.SOURCE))
            self.assertRaises(ValueError,r.layout,self.root)

    def test_collector_margin_does_not_change_retirement(self):
        # Synthetic diagnostic padding at the real post-close insertion point. Never used as a TURN result.
        raw=w.read(w.prev.W/'observe/23121309.uart.bin')
        pos=raw.index(b'[AUDIOPCM] TX_LEDGER ')
        pad=(b'[AUDIOPCM] TX_PD10_SCOPE version=1 parent=1 epoch=1 handle=1 rows=600 omitted=0 '
             b'returned=600 m000=600 m080=0 m100=0 m180=0 irq=0\r\n'
             b'[AUDIOPCM] RX_TURN version=1 parent=1 handle=1 install=1 count=768 capacity=768 '
             b'errors=0 overflow=0 words=6 irq=0\r\n')
        pad+=b''.join(f'[AUDIOPCM] RX_TURN_BLOCK offset={e} data='.encode()+b'0'*144+b'\r\n'
                      for e in range(0,768,6))
        full=raw[:pos]+pad+raw[pos:]
        self.assertTrue(w.q.quiet_t(full))
        self.assertTrue(w.q.read_t(full)['retire_track']['complete'])
        self.assertFalse(w.q.quiet_t(full[:-1024]))
        self.assertGreater(len(pad)*10/115200,2)

    def test_frozen_binding_and_preexisting_lease(self):
        setup=self.root.parent/'setup'
        setup.mkdir()
        build=self.root.parent/'test-build'
        build.mkdir()
        for name in ('manifest.json','driver-command.json','query-responder-link-audit.json',
                     'rx-event-link-audit.json',
                     'ws63-audio.elf','ws63-audio-sign.bin','ws63-audio-app.fwpkg','loaderboot.bin'):
            (build/name).write_bytes(b'fixture')
        for name in w.INSTALLED:
            (self.root/name).write_bytes(b'fixture')
        installed={p for p in self.root.iterdir()}
        arm=setup/'armed.sha256'
        with (patch.object(w,'W',self.root),patch.object(w,'SETUP',setup),patch.object(w,'ARM',arm),
              patch.object(w,'TCL',self.root/'operator.tcl'),patch.object(w,'PLAN',self.root/'plan.json'),
              patch.object(w.r,'_scope'),patch.object(w.r,'program',return_value=b'fixture'),
              patch.object(w.target,'BUILD',build),patch.object(w.target,'evidence_files',return_value=installed),
              patch.object(w.o,'preflight',return_value='fixture'),
              patch.object(w,'contract',return_value={'trial':self.root.name})):
            frozen=w.freeze()
            self.assertEqual(frozen['armed_sha256'],w.sha(arm))
            self.assertRaises(ValueError,w.freeze)
            self.assertEqual(w.check()['plan_sha256'],frozen['plan_sha256'])
            for file in (self.root/'boot309',build/'manifest.json',w.TCL,w.PLAN,arm):
                original=file.read_bytes()
                file.write_bytes(original+b'!')
                self.assertRaises(ValueError,w.check)
                file.write_bytes(original)
            (self.root/'g-isolate').mkdir()
            self.assertRaises(ValueError,w.idle)
            w.d.owner_guard.assert_not_called()

    def test_quiet_boot_witness_and_duration(self):
        dst=self.root/'g-isolate'
        shutil.copytree(w.media.BOOT_PAIR[1]/'g-isolate',dst)
        op=w.o.get(dst/'operation.json')
        row=w.o.get(dst/'result.json')
        info=dict(plan_sha256='5'*64)
        op.update(**info,previous=w.OLD_SEAL)
        (dst/'operation.json').write_bytes(w.canonical(op))
        row.update(**info,operation=w.sha(dst/'operation.json'))
        with patch.object(w,'W',self.root):
            (dst/'result.json').write_bytes(w.canonical(row))
            self.assertEqual(w._isolation(info)['g_quiet_stop_ns'],row['stop_rx'])
            for key,value in (('exit',1),('stop_rx',row['start_rx']+29_999_999_999),('operation','0'*64)):
                (dst/'result.json').write_bytes(w.canonical(row|{key:value}))
                self.assertRaises(ValueError,w._isolation,info)

    def _simulate(self, double):
        for name in w.READY:
            (self.root/name).mkdir()
        seen, stop = [],threading.Event()
        info=dict(plan_sha256='1'*64,t_result_sha256='2'*64)
        def owners(root,key):
            (root/key).write_bytes(b'fixture')
        def observe(root,proof):
            stage=w.o.outdir(root,'boot')
            stage.mkdir()
            mark=time.monotonic_ns()
            w.o.once(stage/'tcl-preflight.json',dict(window=root.name,stage='before-init',armed_ns=mark,
                     flags=w.r.spec().name,signed=w.release.SIGNED,tcl_sha256=w.PROFILE,
                     plan_sha256=proof['plan_sha256']))
            w.o.once(stage/'armed',mark)
            if double:
                self.assertTrue(stop.wait(2))
                time.sleep(.02)
                raise ValueError('G failed too')
        def capture(out,state,gate,marker):
            gate()
            self.assertIs(marker,w.prev.old.common.marker)
            self.assertEqual(out,self.root/'observe')
            self.assertEqual((state['installation'],state['image'],state['window_seconds'],state['iq_captures']),
                             (self.root.name,w.target.IMAGE,52,0))
            seen.append(state['nominal_source_ms'])
            if double:
                stop.set()
                raise ValueError('first T failure')
        with (patch.object(w,'W',self.root), patch.object(w.r,'_scope'), patch.object(w.r,'armed'),
              patch.dict(w.base.fresh.__globals__,W=self.root), patch.object(w,'ready',return_value=info),
              patch.object(w.deploy,'owners',side_effect=owners),patch.object(w.o,'observe',side_effect=observe),
              patch.object(w.prev.old.common,'capture_session',side_effect=capture)):
            if double:
                with self.assertRaisesRegex(ValueError,'first T failure'):
                    w._paired_window()
                faults=w.o.get(self.root/'observe-attempt/failures.json')
                self.assertEqual([f['side'] for f in faults],['T','G'])
                self.assertEqual(w.o.get(self.root/'observe-exits.json'),dict(fangge=None,ws63=None))
            else:
                self.assertIsNone(w._paired_window()['normal_release'])
                self.assertEqual(w.o.get(self.root/'observe-exits.json'),dict(fangge=0,ws63=0))
            self.assertRaises(ValueError,w._paired_window)
            self.assertEqual(seen,[[3000,3000]])

    def test_one_attempt(self):
        self._simulate(False)

    def test_first_error_survives_other_observer(self):
        self._simulate(True)


if __name__=='__main__':
    unittest.main()
