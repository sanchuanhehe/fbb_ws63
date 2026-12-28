"""Offline AC2_ORDER fixtures. No SDK, probe, serial device or subprocess."""
from contextlib import ExitStack
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ac2_install as a


class Install(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        block = patch('subprocess.Popen', side_effect=AssertionError('unexpected command'))
        block.start()
        cls.addClassCleanup(block.stop)
        # The real deployment must reject the later observers. Exercise the
        # old state machine offline with the same pinned release bytes, and
        # only the shared decoding helpers. Popen is forbidden above.
        import deploy_309 as d
        import member_exit as parked
        cls.d, cls.parked = d, parked
        for name,digest in a.PINS.items():
            a.read(parked.RELEASE/name,digest)
        helpers = patch.object(a,'operator',return_value=(d,parked))
        helpers.start()
        cls.addClassCleanup(helpers.stop)
        cls.info, cls.new = a.frozen()
        cls.old = a.prior()
        cls.original = a.read(cls.d.RX_LABEL/'boot309/23121309.uart.bin')
        # The inserted line is synthetic. This never claims an actual AC2_ORDER boot.
        cls.boot = cls.original.replace(a.LONG,a.IMPORT+b'\r\n'+a.LONG)

    def test_identity(self):
        self.assertRaises(ValueError,a.pins)
        self.assertEqual(a.execute('identity')['identity_sha256'],a.FROZEN)
        self.assertEqual(a.execute('plan')['candidate'],self.info)
        self.assertEqual((len(self.old),len(self.new)),(0x198000,0x198000))
        self.assertEqual(self.new[-960:],b'\xff'*960)
        self.assertNotEqual(self.old,self.new)
        with patch.object(a,'FROZEN','0'*64):
            self.assertRaises(ValueError,a.execute,'plan')
        for name,pin in a.HS_PINS.items():
            self.d.read(self.d.t.HS/name,pin)

    def test_frozen_profile(self):
        manifest = json.loads(a.read(a.BUILD/'manifest.json'))
        driver = json.loads(a.read(a.BUILD/'driver-command.json'))
        for changed in [dict(vendor_receipt_ac2_order_version=True),dict(vendor_receipt_ac2_order_version=0),
                        dict(vendor_ac1_version=1),dict(pcm_period_us=9000),dict(vendor_rx_label_version=0),
                        dict(query_native_auth=False),dict(pcm_secure_experiment=False)]:
            self.assertRaises(ValueError,a.profile,dict(manifest,**changed),driver)
        altered = deepcopy(driver)
        altered['argv'].pop()
        self.assertRaises(ValueError,a.profile,dict(manifest,driver_command=altered),altered)

    def test_prior_quarantine(self):
        proof = dict(json.loads(a.read(self.parked.OUT/'isolation.json')),isolation_manifest=a.ISOLATION)
        for change in ({'t_accounted':False},{'snapshot_verified':False},{'media_pass':True},
                       {'normal_release':True},{'same_boot_reuse':True},{'objects':46},
                       {'t_unconfirmed':0},{'t_before_dispatch_cancelled':0},{'isolation_manifest':'0'*64}):
            with patch.object(self.parked,'verify',return_value=dict(proof,**change)), \
                 patch.object(self.d,'verify_ap1',side_effect=AssertionError('prior accepted')):
                self.assertRaises(ValueError,a.prior)

    def test_three_public_tests(self):
        self.assertTrue(a.cold_gate(self.boot)[1]['public_ac2'])
        for bad in [self.original, self.boot.replace(a.IMPORT,b''),self.boot.replace(a.LONG,b''),
                    self.boot.replace(a.SHORT,b''),self.boot.replace(b'public_ac2=1',b'public_ac2=0'),
                    self.boot.replace(a.IMPORT,a.IMPORT[:-1]+b'1'),self.boot.replace(b'body_sha=1',b'body_sha=0'),
                    self.boot.replace(a.SHORT+b'\r\n'+a.IMPORT,a.IMPORT+b'\r\n'+a.SHORT),
                    self.boot.replace(a.IMPORT+b'\r\n'+a.LONG,a.LONG+b'\r\n'+a.IMPORT),
                    self.boot+a.IMPORT+b'\r\n',self.boot+self.boot,self.boot+b'RF_COMPARE']:
            self.assertRaises(ValueError,a.public_kats,bad)

    def test_cold_boot_is_idle(self):
        for bad in (self.boot.replace(b'stage=14',b'stage=1'),self.boot.replace(b'event:3 status:0',b''),
                    self.boot.replace(b'event:4 status:0',b'event:4 status:1'),
                    self.boot.replace(b'event:5 status:0',b''),self.boot.replace(b'auth_events=0',b'auth_events=1'),
                    self.boot+b'[AUDIOCTRL] CONNECTION id=1\r\n',self.boot+b'[AUDIOPCM] START x\r\n',
                    self.boot+b'[AUDIOCTRL] RF_RECEIPTS ignored\r\n'):
            self.assertRaises(ValueError,a.cold_gate,bad)

    def test_ap1_identity(self):
        bound,nonce = 'e'*64,'2'*32
        tag = a.marker(True,bound,nonce)
        log = ('CODE_BEGIN=running\nDump image success!\n'+tag+'\nCODE_END=running\n').encode()
        def proof(trace=log,rc=0):
            return a.ap1_record(True,self.info,bound,nonce,self.old,self.old,trace,rc)
        self.assertTrue(proof()['cpu_running_before_and_after'])
        for wrong in (log.replace(b'BEGIN=running',b'BEGIN=halted'),log.replace(b'END=running',b'END=halted'),
                      log+log,log+b'READBACK_FAILED=1\n',log.replace(b'PREIMAGE_',b'')):
            self.assertFalse(proof(wrong)['cpu_running_before_and_after'])
        self.assertFalse(proof(rc=1)['cpu_running_before_and_after'])
        self.assertRaises(ValueError,a.marker,0,bound,nonce)

    def test_wrong_physical_path(self):
        with patch.object(a,'SELF',a.PEER/'draft.py'), \
             patch.object(self.parked,'_owners',side_effect=AssertionError('no ownership access')):
            self.assertRaises(ValueError,a.physical_gate,self.info,'e'*64)

    def simulate(self, failure=None):
        """Run the production order in a temporary directory with all I/O mocked at device boundaries."""
        d = self.d
        calls = []
        field = d.rf.mapping()[a.SERIAL]['uart']
        real_resolve = Path.resolve
        def resolve(path,*args,**kw):
            if str(path)==field:
                return Path('/dev/ttyUSB99')
            if str(path).startswith('/dev/'):
                raise AssertionError('device path touched')
            return real_resolve(path,*args,**kw)

        def readback(argv,*,stdout,stderr,timeout):
            pre = not calls
            out = a.apdir(pre)
            tag, = [s[5:] for s in (out/'readback.cfg').read_text().splitlines() if s.startswith('echo AC2_ORDER_')]
            self.assertEqual(argv,a.ap1_command(pre,tag)[0])
            data = self.old if pre else self.new
            if failure==('old' if pre else 'new'):
                data = data[:-1]+b'!'
            (out/'application.bin').write_bytes(data)
            stdout.write(('CODE_BEGIN=running\nDump image success!\n'+tag+'\nCODE_END=running\n').encode())
            calls.append('pre' if pre else 'post')
            return SimpleNamespace(returncode=0)

        reset,flash = a.flash_command('/dev/ttyUSB99')
        flash_log = a.read(d.RX_LABEL/'flash309/flash.log').replace(
            str(d.stock.RX_LABELLED.length).encode(),str(self.info['length']).encode())
        class Process:
            def __init__(self,argv,*,stdout,stderr):
                self.pid = 9001
                self.log = stdout
                self.reset = argv==reset
                if self.reset:
                    calls.append('reset')
                    self.log.write(b'RESET_ASSERTED\n')
                    if failure=='late':
                        self.log.write(b'RESET_RELEASED\n')
                    self.log.flush()
                elif argv==flash:
                    calls.append('flash')
                    self.log.write(flash_log)
                else:
                    raise AssertionError('unexpected subprocess')
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def poll(self):return None
            def wait(self):
                if self.reset and failure!='release':
                    self.log.write(b'RESET_RELEASED\n')
                return int(failure=='flash' and not self.reset)

        uart = self.original if failure=='missing_import' else self.boot
        class Passive:
            def __init__(self,out,*,coupler_rf):
                if not coupler_rf:raise AssertionError('wrong mapping')
                self.out = out
                self.mapping = d.rf.mapping(out)
            def __enter__(self):
                if set(self.mapping)!={a.SERIAL}:raise AssertionError('unexpected UART')
                return self
            def __exit__(self,*args):
                d.t.receipt(self.out/'timeline.json',[])
            def collect(self,seconds):
                if seconds!=30.0:raise AssertionError('wrong duration')
                calls.append('listen')
                (self.out/(a.SERIAL+'.uart.bin')).write_bytes(uart)

        with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
            root = Path(tmp).resolve()
            setup,trial = root/a.SETUP.name,root/a.TRIAL.name
            setup.mkdir()
            trial.mkdir()
            stack.enter_context(patch.multiple(a,TRIAL=trial,SETUP=setup))
            stack.enter_context(patch.object(a,'prior',return_value=self.old))
            stack.enter_context(patch.object(a,'physical_gate'))
            stack.enter_context(patch.object(a.fcntl,'flock'))
            stack.enter_context(patch.object(a.subprocess,'Popen',Process))
            stack.enter_context(patch.object(a.subprocess,'run',readback))
            stack.enter_context(patch.object(d.t,'Session',Passive))
            stack.enter_context(patch.object(Path,'resolve',resolve))
            stack.enter_context(patch.object(Path,'is_char_device',return_value=True))
            record = a.canonical(a.plan(self.info))
            (setup/'install-plan.json').write_bytes(record)
            (trial/'plan.json').write_bytes(record)
            if failure=='plan':
                (setup/'install-plan.json').write_bytes(record+b' ')
                self.assertRaises(ValueError,a.execute,'preimage')
                self.assertEqual(calls,[])
                return
            if failure=='old':
                self.assertRaises(ValueError,a.execute,'preimage')
                self.assertRaises(ValueError,a.execute,'install')
                self.assertEqual(calls,['pre'])
                return
            a.execute('preimage')
            self.assertRaises(ValueError,a.execute,'preimage')
            if failure:
                self.assertRaises(ValueError,a.execute,'install')
                self.assertRaises(ValueError,a.execute,'install')
                expected = ['pre','reset']
                if failure!='late':expected.append('flash')
                if failure not in ('late','flash'):expected.append('listen')
                if failure=='new':expected.append('post')
                self.assertEqual(calls,expected)
                return
            result = a.execute('install')
            self.assertEqual(calls,['pre','reset','flash','listen','post'])
            self.assertRaises(ValueError,a.execute,'install')
            self.assertEqual(result,a.execute('check'))
            self.assertEqual(len(result['evidence']),19)
            raw = a.canonical(result)
            (setup/'install-check.json').write_bytes(raw)
            with patch.object(a,'operator',side_effect=AssertionError('live dependency in sealed check')):
                self.assertEqual(a.media_receipt(a.sha(raw))['readback_sha256'],self.info['full'])
                self.assertRaises(ValueError,a.media_receipt,'0'*64)
                (a.apdir(False)/'application.bin').write_bytes(self.old)
                self.assertRaises(ValueError,a.media_receipt)
                self.assertEqual(calls,['pre','reset','flash','listen','post'])

    def test_sequence_and_sealed_receipt(self):
        self.simulate()

    def test_failures_never_retry(self):
        for fault in ('plan','old','late','flash','release','missing_import','new'):
            with self.subTest(fault=fault):
                self.simulate(fault)


if __name__=='__main__':
    unittest.main(verbosity=2)
