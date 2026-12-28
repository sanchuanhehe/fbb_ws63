"""Real ABI and sealed V9 replay with dummy Tcl init. Absolutely no hardware action."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import boot_ab_media as m

class Paired(unittest.TestCase):
    def test_both_responders_and_signed_g(self):
        with tempfile.TemporaryDirectory() as tmp:
            for t in m.TRIALS:
                p=Path(tmp)/t.name
                p.write_bytes(m.program(t))
                with patch.object(m.spec(t),'tcl',p):
                    r=m.o.static_check(t)
                    self.assertEqual(len(r['objects']),48)
                    self.assertEqual(sum(x[2] for x in r['objects'].values()),20971)
                    self.assertEqual(r['signed'],m.recovery.SIGNED)
                    self.assertEqual(r['tcl'],['MEDIA_VALID '+s+' 192' for s in ('idle','boot','retired')])

    def test_program_refuses_missing_or_closed_receiver(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'ws63-audio'/m.A.name
            out=root/'observed-3372'
            path=root/'operator.tcl'
            for folder in (out,root/'hi3372-boot-records',root/'observe',root/'passive-transition'):
                folder.mkdir(parents=True)
            path.write_bytes(m.program(m.A))
            stub=root/'test.tcl'
            stub.write_text('proc init {} {puts reached;exit 0}\nsource [lindex $argv 0]\n')
            def ready():
                env=m.o.environment(m.A,'boot')|dict(READOUT=str(out))
                return subprocess.run(['tclsh',str(stub),str(path)],env=env,capture_output=True,
                                      timeout=5).stdout==b'reached\n'
            for name in ('mode-g-start.json','boot-operation.json'):
                (out/name).touch()
            for name in ('hi3372-boot-records/result.json','observe/announce-request.json'):
                (root/name).touch()
            self.assertFalse(ready())
            (root/'passive-transition/armed.json').touch()
            self.assertTrue(ready())
            (root/'passive-transition/result.json').touch()
            self.assertFalse(ready())

    def test_same_single_start_and_capture(self):
        a,b=[m.template(t) for t in m.TRIALS]
        for k in ('controller','fangge_after','signed','elf','interval_us','receive_first_us','nominal_frames',
                  'pcm_bytes','dispatch_gate_us','pcm_receive_cache_ms','source_period_us',
                  'passive_iq_auxiliary','iq','dual_iq','pair_sha256','stock_bandwidth','vendor_ac2_version',
                  'vendor_query_rx_map_version','vendor_flush_first_version'):
            self.assertEqual(a[k],b[k],k)
        self.assertEqual(a['readback_309_expected'],b['ws63_preimage_sha256'])
        self.assertEqual([a['sle_only_boot_version'],b['sle_only_boot_version']],[0,2])
        self.assertEqual(a['iq_captures'],1)
        self.assertNotEqual(a['tcl_sha256'],b['tcl_sha256'])
        self.assertNotEqual(a['ws63_signed'],b['ws63_signed'])
        self.assertEqual(m.program(m.A).replace(m.A.name.encode(),m.B.name.encode()),m.program(m.B))

    def test_v9_reset_slice_and_real_counters(self):
        # Only the previous authenticated window is replayed. Never attribute it to an arm.
        t=m.o.BMIC
        full,off,stage=m.o.t_window(t)
        self.assertEqual(stage,'connected_then_disconnected')
        pos=m.get(t/'observe/announce-request.json')['uart_offset']
        m.o.bmic.marker(full[off:pos])
        positions=m.bmic_exit.normal_t(full[off:])
        # Recompute the extra normal-exit summary field from V9's own bytes.
        old=t/'observed-3372/result.json'
        get=m.get
        with patch.object(m,'traces',return_value=(
                dict(plan_sha256=m.V9,t_window_sha256=m.sha(t/'observe/result.json'),t_normal=positions),full[off:])), \
             patch.object(m,'get',side_effect=lambda p:get(p)|dict(t_normal=positions) if p==old else get(p)), \
             patch.object(m,'sha',side_effect=lambda p:'fixture' if p==m.MEDIA else m.o.sha(p)):
            # The historical record has extra fields. Still compare every raw witness.
            summary,layers=m.terminal(t)
        self.assertTrue(summary['release'])
        self.assertFalse(layers['fangge_checks']['callbacks'])
        self.assertFalse(layers['ws63_checks']['callbacks'])
        self.assertEqual(layers['peer_errors'],{})
        self.assertEqual(layers['fangge']['valid'],266)
        end,=layers['ws63']['END']
        self.assertEqual(end['received'],255)

    def test_no_arm_after_an_owner_or_receipt_fault(self):
        with patch.object(m,'terminal',side_effect=ValueError('missing credit')), \
             patch('boot_ab_roster.capture') as hw:
            with self.assertRaises(ValueError):
                m.tasks(m.A,live=True)
            hw.assert_not_called()
        with tempfile.TemporaryDirectory() as tmp,patch.object(m,'A',Path(tmp)):
            with self.assertRaises((ValueError,FileNotFoundError)):
                m.allow_b()


if __name__=='__main__':
    unittest.main()
