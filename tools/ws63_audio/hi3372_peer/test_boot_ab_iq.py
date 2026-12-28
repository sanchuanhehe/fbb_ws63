"""One simulated dual buffer. No network, RF receiver, serial or reset."""
from contextlib import ExitStack
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import boot_ab_iq as iq
from test_passive_fixed import FixedDevice, SERIAL, BOOT, N

class BootIQ(unittest.TestCase):
    def setUp(self):
        s=ExitStack()
        self.addCleanup(s.close)
        base=Path(s.enter_context(tempfile.TemporaryDirectory()))
        self.w=base/'arm-a'
        self.out=self.w/'passive-transition'
        self.out.mkdir(parents=True)
        for module,key,val in [(iq,'TRIALS',(self.w,)),(iq,'ARMED',base/'armed'),(iq,'arm',lambda t:'a'),
                               (iq.rf,'DUAL_SAMPLES',N),(iq.rf,'DUAL_BYTES',8*N),
                               (iq.pt,'DEVICE',SERIAL),(iq.pt,'BOOT',BOOT)]:
            s.enter_context(patch.object(module,key,val))
        iq.ARMED.write_bytes(b'model only')
        self.spec=iq.profile()
        iq.once(self.out/'plan.json',self.spec)
        iq.once(self.w/'plan.json',dict(ws63_trial=self.w.name,hi3372_trial=self.w.name,
                boot_arm='a',pair_sha256=iq.sha(iq.read(iq.ARMED)),signed='fixture',
                passive_iq_auxiliary=iq.auxiliary(),iq_captures=1,rounds=1,retry=0))
        self.device=FixedDevice()
        self.rx=iq.Receiver(self.device,None,self.out,BOOT,serial=SERIAL,rx1_gain_db=40,rx2_gain_db=0)
        self.rx.frozen=iq.sha(iq.read(self.w/'plan.json'))

    def fire(self,*_):
        with patch.object(iq.pt,'_require_lease') as lease:
            iq.require_armed(self.w)
            lease.assert_called_once()
        return {'request_monotonic_ns':1}

    def window(self,trigger):
        with patch.object(iq.pt,'trigger',side_effect=trigger):
            iq.pt.run_window(self.w,self.rx,self.spec['iq'],frozen_sha=self.rx.frozen)

    def test_readback_and_restore(self):
        self.window(self.fire)
        self.assertEqual(sum('iio_readdev ' in cmd for cmd in self.device.calls),1)
        proof=iq.recorded(self.w)
        self.assertTrue(proof['restored'])
        self.assertFalse(proof['rf_identity_verified'])
        with self.assertRaises(ValueError):
            iq.require_armed(self.w)
        (self.out/'iio-after_dual.txt').write_text('missing configuration')
        with self.assertRaises(ValueError):
            iq.recorded(self.w)

    def test_changed_plan_inhibits_dma_and_restores(self):
        def changed(*args):
            stamp=self.fire()
            (self.w/'plan.json').write_bytes(b'{}')
            return stamp
        with self.assertRaises(ValueError):
            self.window(changed)
        self.assertEqual(sum('iio_readdev ' in cmd for cmd in self.device.calls),0)
        self.assertTrue(iq.get(self.out/'result.json')['restored'])

    def test_automatic_gain_is_not_accepted(self):
        def wrong_gain(*args):
            (self.out/'plan.json').write_bytes(iq.pt.PROFILE.read_bytes())
            self.fire(*args)
        with self.assertRaisesRegex(ValueError,'ADC profile'):
            self.window(wrong_gain)
        self.assertTrue(iq.get(self.out/'result.json')['restored'])
