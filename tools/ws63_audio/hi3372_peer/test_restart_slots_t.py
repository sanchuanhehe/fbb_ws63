"""Only archived and synthetic files. No probe, reset, UART or SDK build."""
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import restart_slots_t as t


class Witness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p=t.plan()
        cls.prior=t.get(t.PRIOR/'installed.json')
        cls.image=t.read(t.PRIOR/t.READ/'application.bin')
        cls.nonce='ad'*16

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()/t.TRIAL.name
        self.root.mkdir()
        self.enterContext(patch.object(t,'TRIAL',self.root))
        self.enterContext(patch.object(t,'plan',return_value=self.p))
        self.run_mock=self.enterContext(patch.object(t.subprocess,'run',side_effect=AssertionError('operator')))
        self.owners=self.enterContext(patch.object(t,'_owners',side_effect=AssertionError('ownership')))
        for obj,key in ((t.d,'_serial_transfer'),(t.d,'collect_boot'),(t.d,'owner_guard'),
                        (t.d.t,'Session'),(t.d.t,'reset_command')):
            self.enterContext(patch.object(obj,key,side_effect=AssertionError('hardware')))
        self.enterContext(patch.object(t.secrets,'token_hex',return_value=self.nonce))
        t.once(self.root/'t-plan.json',self.p)
        self.bound=t.binding()
        self.out=self.root/t.READ
        self.tag,self.cmd,self.cfg=t._batch(self.bound,self.nonce)
        self.log=(f'CODE_BEGIN=running\ndumped 1679360 bytes in 111.123s (synthetic)\n'
                  f'Dump image success!\n{self.tag}\nCODE_END=running\nshutdown command invoked\n').encode()

    def mock_process(self,cmd,*,stdout,stderr,timeout):
        self.assertEqual((cmd,stderr,timeout),(self.cmd,subprocess.STDOUT,240))
        self.assertEqual(t.read(self.out/'readback.cfg'),self.cfg)
        (self.out/'application.bin').write_bytes(self.image)
        stdout.write(self.log)
        return SimpleNamespace(returncode=0)

    def start_mock(self):
        self.run_mock.side_effect=self.mock_process
        self.owners.side_effect=(b'fixture',b'fixture')
        return t._read_once(self.p,self.bound)

    def test_rq01_readiness(self):
        self.assertEqual(self.p['prior_t_quiet'],'fault_parked_not_reusable')
        self.assertFalse(self.p['same_boot_reuse'] or self.p['prior_normal_release'])
        self.assertTrue(self.p['fresh_boot_required'])
        self.assertEqual((self.p['ap1_reads'],self.p['installs'],self.p['resets']),(1,0,0))
        self.assertEqual((self.p['length'],self.p['pad'],self.p['unchanged_tail']),(1674816,448,4096))
        self.assertEqual(self.p['prior_ap1'],self.prior['t_result_sha256'])
        self.assertIn(b'adapter serial 23121309\n',self.cfg)
        self.assertEqual(self.cfg.count(b'ws63_ap1_dump '),1)
        self.assertIn(b' 0x230000 0x19a000\n',self.cfg)
        self.assertFalse(any(s in self.cfg for s in (b'reset',b'halt',b'write_memory',b'mww ',b'mwb ')))
        self.assertNotIn('boot',self.p)

    def test_single_fresh_read(self):
        result=self.start_mock()
        self.assertEqual(self.owners.call_count,2)
        self.assertEqual(result,t.verified_install())
        self.assertEqual(result['t_flash_sha256'],self.prior['t_flash_sha256'])
        self.assertNotEqual(result['t_result_sha256'],self.prior['t_result_sha256'])
        self.assertTrue(t.get(self.out/'result.json')['previous_verified_prefix'])
        with self.assertRaises(ValueError):
            t._read_once(self.p,self.bound)
        self.run_mock.assert_called_once()
        (self.root/'boot309').mkdir()
        with self.assertRaises(ValueError):
            t.verified_install()

    def test_old_nonces_and_denied_steps(self):
        for step in t.STEPS:
            with self.assertRaises(ValueError):
                t._batch(self.bound,t.get(t.PRIOR/step/'result.json')['nonce'])
        for action in ('readback','freeze','install','restore','window','preimage'):
            with self.assertRaises(ValueError):
                t.run(action)
        self.run_mock.assert_not_called()

    def test_bad_bytes(self):
        self.start_mock()
        for i in (0,0x197000,t.shared.LENGTH,t.shared.SPAN,len(self.image)-1,None):
            data=self.image[:-1] if i is None else self.image[:i]+bytes([self.image[i]^1])+self.image[i+1:]
            self.rewrite(data,self.log)
            with self.assertRaises(ValueError):
                t.verified_install()

    def rewrite(self,data,log):
        (self.out/'application.bin').write_bytes(data)
        (self.out/'openocd.log').write_bytes(log)
        result=t.shared.proof(t.READ,self.bound,self.nonce,self.image,data,log,0,target=t._target())
        (self.out/'result.json').write_bytes(t.canonical(result))

    def test_bad_trace_even_with_matched_log_hash(self):
        self.start_mock()
        for log in (self.log.replace(b'BEGIN=running',b'BEGIN=halted'),
                    self.log.replace(b'END=running',b'END=halted'),self.log+b'READBACK_FAILED=1\n',
                    self.log.replace(b'1679360',b'1679359'),self.log+b'Dump image success!\n',
                    self.log.replace(b'shutdown command invoked',b''),self.log+b'Error: aborted\n',
                    t.read(t.PRIOR/t.READ/'openocd.log')):
            self.rewrite(self.image,log)
            with self.assertRaises(ValueError):
                t._verify(self.p,self.bound)

    def test_wrong_probe_and_receipts(self):
        self.start_mock()
        for file in (self.out/'readback.cfg',self.out/'command.json',self.out/'result.json',
                     self.root/'installed.json',self.root/'t-plan.json'):
            saved=t.read(file)
            file.write_bytes(saved.replace(b'23121309',b'23121305') if b'23121309' in saved else b'[]')
            with self.assertRaises(ValueError):
                t.verified_install()
            file.write_bytes(saved)

    def test_interruption_preserves_attempt(self):
        self.owners.side_effect=(b'fixture',b'fixture')
        self.run_mock.side_effect=subprocess.TimeoutExpired(self.cmd,240)
        with self.assertRaises(subprocess.TimeoutExpired):
            t._read_once(self.p,self.bound)
        self.assertEqual(self.owners.call_count,2)
        self.assertTrue((self.out/'command.json').is_file())
        self.assertFalse((self.root/'installed.json').exists())
        with self.assertRaises(ValueError):
            t._preflight()
        self.run_mock.assert_called_once()

    def test_changed_owner(self):
        self.owners.side_effect=(b'fixture',b'changed')
        self.run_mock.side_effect=self.mock_process
        with self.assertRaises(ValueError):
            t._read_once(self.p,self.bound)
        self.assertFalse((self.root/'installed.json').exists())
        self.run_mock.assert_called_once()


if __name__=='__main__':
    unittest.main()
