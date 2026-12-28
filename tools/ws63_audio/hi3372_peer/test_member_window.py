"""Read-only fixtures. Never invoke OpenOCD, the ROM loader or RF collection."""
import copy
import json
import tempfile
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

import media_observe as o
import member_window as w


class MemberWindow(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)/'ws63-audio'
        root.mkdir()
        trial=root/w.WINDOW.name
        setup=root/w.SETUP.name
        for mod,name,val in ((o,'MEMBER',trial),(w,'WINDOW',trial),(w,'SETUP',setup)):
            pin=patch.object(mod,name,val)
            pin.start()
            self.addCleanup(pin.stop)
        trial.mkdir()
        setup.mkdir()
        for name,body in w.operators(o).items():
            (setup/name).write_bytes(body)
        w.spec().tcl.write_bytes(w.program(o))
        self.row=w.expected(o)
        self.plan=trial/'plan.json'
        self.plan.write_text(json.dumps(self.row))

    def test_scope_and_old_mapping(self):
        state=o.static_check(w.WINDOW)
        rec=state['objects']
        self.assertEqual(48,len(rec))
        self.assertEqual(set(w.EXTRA),set(rec)-set(o.layout()))
        for k,(s,_,z) in o.layout().items():
            self.assertEqual((s,z),rec[k][::2])
        self.assertEqual(w.SIGNED,state['signed'])
        self.assertEqual(w.ELF,state['elf'])
        self.assertEqual(o.plan(w.WINDOW)['trial'],w.WINDOW.name)
        self.assertTrue(o.plan(o.RX_LABEL))
        self.assertTrue(all(s.endswith(' 192') for s in state['tcl']))
        self.assertEqual(w.spec().full,o.profile(o.RX_LABEL).full)
        self.assertEqual(self.row['readback_309_expected'],w.spec().full)

    def test_modified_gate(self):
        for k,v in [('member_events_version',True),('retry',1),('ws63_preimage_sha256',o.FULL),
                    ('signed',o.SIGNED),('interval_us',5000),('nominal_frames',10)]:
            self.plan.write_text(json.dumps(self.row|{k:v}))
            with self.assertRaises(ValueError):
                o.plan(w.WINDOW)
        bad=copy.deepcopy(self.row)
        bad['passive_iq_auxiliary']['attempts']=2
        self.plan.write_text(json.dumps(bad))
        with self.assertRaises(ValueError):
            o.plan(w.WINDOW)
        w.spec().tcl.write_bytes(o.read(o.TCL))
        with self.assertRaises(ValueError):
            w.verify_build(o)

    def test_install_launcher(self):
        for name,body in w.operators(o).items():
            if name.endswith('.sh'):
                subprocess.run(['bash','-n'],input=body,check=True)
        install=(w.SETUP/'g-install.sh').read_text()
        self.assertIn('stock-native-media-stages-309',install)
        self.assertIn('.tail==448',install)
        self.assertIn('m.t_install(t)',install)
        self.assertNotIn('rx-label-check',(w.SETUP/'observe.sh').read_text())
        self.assertEqual(install.count('apply install'),1)
        for p,v in w.PINS.items():
            if p.suffix=='.fwpkg':
                self.assertIn(v,install)
        with self.assertRaises(ValueError):
            o.operation(o.RX_LABEL,'window')

    def test_unknown_archive_is_not_exit(self):
        with patch.object(w,'ISOLATED',w.SETUP):
            with self.assertRaises((ValueError,OSError)):
                w.prior(o)

    def test_sibling_toolchain(self):
        rows=w.checklist(o,o.PINS)
        self.assertIn('  ../hs-openocd-hi3372/',rows)
        subprocess.run(['sha256sum','--quiet','-c','-'],input=rows,text=True,cwd=o.ROOT,check=True)

if __name__=='__main__':
    unittest.main()
