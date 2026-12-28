"""RQ01 T transport. Synthetic receipts live in a temporary directory only. No I/O with devices."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import rq01_install as rq


class Install(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/rq.TRIAL.name
        self.root.mkdir()
        self.enterContext(patch.object(rq,'TRIAL',self.root))
        for obj,name in ((rq.d,'owner_guard'),(rq.old,'serial_target'),(rq.d,'_serial_transfer'),
                         (rq.d,'collect_boot'),(rq.shared.subprocess,'run'),(rq.shared.subprocess,'Popen')):
            self.enterContext(patch.object(obj,name,side_effect=AssertionError('hardware path')))
        self.p = rq.profile()
        rq.ab.once(self.root/'t-plan.json',self.p.plan)
        self.bound = rq.binding(self.p)
        self.port = rq.ab.get(rq.ab.B/'flash309/metadata.json')['flash'][2]

    def sample(self,i,*,raw=None,nonce=None,stop='running'):
        step = rq.STEPS[i]
        folder = self.root/step
        folder.mkdir()
        p = self.p
        expected = p.before if i<2 else p.after
        data = expected if raw is None else raw
        nonce = nonce or str(i+1)*32
        tag,cmd,cfg = rq.shared.ap1_spec(step,self.bound,nonce,target=p.ap)
        generated = rq.d.t.ap1_read_command(rq.SERIAL,{'application':(0x230000,0x19a000)},folder,
                                            read_commands=('echo '+tag,))
        self.assertEqual((cmd,cfg),(generated,(folder/'readback.cfg').read_bytes()))
        self.assertNotIn(b'reset',cfg)
        log = f'CODE_BEGIN=running\nDump image success!\n{tag}\nCODE_END={stop}\n'.encode()
        (folder/'application.bin').write_bytes(data)
        (folder/'openocd.log').write_bytes(log)
        rq.d.t.receipt(folder/'command.json',cmd)
        row = rq.shared.proof(step,self.bound,nonce,expected,data,log,0,target=p.ap)
        rq.d.t.receipt(folder/'result.json',row)
        return row

    def flash_fixture(self):
        self.sample(0)
        self.sample(1)
        meta = rq.transfer(self.p,self.bound,self.port)
        out = self.root/'flash309'
        out.mkdir()
        for f in ('reset.log','flash.log','devices.json'):
            (out/f).write_bytes(rq.read(rq.shared.TRIAL/'flash309'/f))
        rq.d.t.receipt(out/'metadata.json',dict(meta,phase='finished',terminal=True,reset_exit=0,flash_exit=0))
        boot = self.root/'boot309'
        boot.mkdir()
        for f in ('devices.json','timeline.json','23121309.uart.bin'):
            (boot/f).write_bytes(rq.read(rq.shared.TRIAL/'boot309'/f))
        prior = rq.ab.get(rq.shared.TRIAL/'boot309/result.json')
        rq.d.t.receipt(boot/'result.json',dict(prior,plan_sha256=self.bound))

    def test_old_and_new_limits(self):
        p = self.p
        self.assertEqual((p.plan['length'],p.plan['pad'],p.plan['unchanged_tail']),(1674816,448,4096))
        self.assertEqual((p.plan['installs'],p.plan['pre_reads'],p.plan['retries']),(1,2,0))
        self.assertEqual((p.ap.before,p.ap.after),(rq.BEFORE,rq.shared.WHOLE))
        self.assertEqual(p.before[0x197000:],p.after[0x197000:])
        self.assertEqual(p.after[0x199000-448:0x199000],b'\xff'*448)
        self.assertNotEqual(p.plan['guard_sha256'],p.plan['prior_guard_sha256'])
        self.assertFalse(p.plan['automatic_restore'])
        self.assertEqual(rq.execute('plan'),p.plan)

    def test_replay_requires_retirement_and_full_prior(self):
        with patch.object(rq.bmic_exit,'normal_t',return_value={}):
            with self.assertRaisesRegex(ValueError,'t_normal'):
                rq.previous()
        before,b,r = rq.previous()
        for i in (0,0x197000,0x198000,0x199000):
            changed = before[:i]+bytes([before[i]^1])+before[i+1:]
            with patch.object(rq,'previous',return_value=(changed,b,r)):
                with self.assertRaises(ValueError):
                    rq.profile()

    def test_reject_replayed_preimage(self):
        self.sample(0)
        self.sample(1,nonce='1'*32)
        with self.assertRaisesRegex(ValueError,'differ'):
            rq.transfer(self.p,self.bound,self.port)
        self.assertFalse((self.root/'flash309').exists())

    def test_short_read_and_halt(self):
        self.sample(0,raw=self.p.before[:0x197000])
        self.sample(1,stop='halted')
        for step in rq.STEPS[:2]:
            with self.assertRaises(ValueError):
                rq.shared.command_check(step,self.bound,self.p.before,target=self.p.ap)

    def test_preflight_and_argv(self):
        rq.preflight('preimage')
        with self.assertRaises(ValueError):
            rq.preflight('install')
        self.sample(0)
        self.sample(1)
        rq.preflight('install')
        meta = rq.transfer(self.p,self.bound,self.port)
        self.assertEqual(meta['flash'][-1],str(rq.BUILD/rq.d.PKG))
        self.assertEqual(meta['application_end'],0x3c9000)
        self.assertEqual(len(set(meta['preimages'])),2)
        self.assertEqual(meta['preimage_sha256'],rq.BEFORE)
        other = rq.old.command(self.port,rq.ab.profile(rq.ab.B))
        with patch.object(rq.old,'command',return_value=other),self.assertRaises(ValueError):
            rq.transfer(self.p,self.bound,self.port)
        with self.assertRaises(ValueError):
            rq.transfer(self.p,self.bound,self.port+'-other')
        for name in ('observe','boot309','flash309','installed.json','readback309'):
            extra = self.root/name
            extra.touch()
            with self.assertRaises(ValueError):
                rq.preflight('install')
            extra.unlink()
        (self.root/'t-plan.json').write_text('{}')
        with self.assertRaises(ValueError):
            rq.transfer(self.p,self.bound,self.port)

    def test_synthetic_terminal_binds_new_ap1(self):
        self.flash_fixture()
        self.sample(2)
        result = rq.verified(self.p,self.bound)
        self.assertEqual(result['t_result_sha256'],rq.sha(rq.read(self.root/'readback309/result.json')))
        self.assertNotEqual(result['t_result_sha256'],result['prior_ap1'])
        self.assertEqual(result['t_flash_sha256'],rq.shared.WHOLE)
        rq.ab.once(self.root/'installed.json',result)
        self.assertEqual(result,rq.verified_install())
        with self.assertRaises(FileExistsError):
            rq.ab.once(self.root/'installed.json',result)
        (self.root/'readback309/application.bin').write_bytes(self.p.before)
        with self.assertRaises(ValueError):
            rq.verified_install()

    def test_changed_last_byte(self):
        self.flash_fixture()
        raw = self.p.after
        end = self.sample(2,raw=raw[:-1]+bytes([raw[-1]^1]))
        self.assertFalse(end['guard_page_matches'])
        with self.assertRaises(ValueError):
            rq.verified(self.p,self.bound)

    def test_replayed_final_nonce(self):
        self.flash_fixture()
        self.sample(2,nonce='1'*32)
        with self.assertRaisesRegex(ValueError,'readback'):
            rq.verified(self.p,self.bound)

    def test_isolated_boot_and_live_path_denial(self):
        self.flash_fixture()
        self.assertTrue(rq.isolated_boot(self.p,self.bound)['confirmed'])
        path = self.root/'boot309/23121309.uart.bin'
        data = path.read_bytes()
        with self.assertRaises(ValueError):
            rq.d.boot_status(data+b'\n[AUDIOCTRL] CONNECTION id=0\n')
        with self.assertRaises(ValueError):
            rq.window.marker(data.replace(b'windows=2',b'windows=1'))
        for action in ('freeze','preimage','install','restore'):
            with self.assertRaisesRegex(ValueError,'context'):
                rq.execute(action)


if __name__=='__main__':
    unittest.main()
