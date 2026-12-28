"""Offline paired-gain guards. All device state, clocks and scans are fixtures."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import passive_fixed as fixed
import passive_rx2 as rf
from test_passive_rx2 import BOOT, IQ, PHY, ADC, DualDevice

SERIAL = '0123456789abcdef'
PROFILE = dict(serial=SERIAL, rx1_gain_db=40, rx2_gain_db=0)
N = 65537


class FixedDevice(DualDevice):
    def __init__(self):
        super().__init__()
        self.serial = SERIAL
        self.attrs.update(in_voltage_sampling_frequency='30720000',in_voltage_rf_bandwidth='18000000',
                          out_altvoltage0_RX_LO_frequency='2400000000',ensm_mode='fdd',
                          in_voltage0_gain_control_mode='slow_attack',in_voltage0_hardwaregain='61',
                          in_voltage1_gain_control_mode='slow_attack',in_voltage1_hardwaregain='69')
        self.columns = (0,1,2,3)
        self.mask = ['0']*4
        self.length = '4096'
        self.on_read = self.on_idle = None
        self.ports = ['B_BALANCED','B_BALANCED']
        self.limits = ['[-3 1 71]']*2

    def info(self):
        self.adc_rate = int(self.attrs['in_voltage_sampling_frequency'])
        self.rx1_mode = self.attrs['in_voltage0_gain_control_mode']
        if self.drift:
            self.adc_rate = 2000000
        data = super().info().replace('21.000000 dB',self.attrs['in_voltage0_hardwaregain']+' dB')
        result = ['\thw_serial: '+self.serial]
        n = 0
        for line in data.splitlines():
            if 'rf_port_select value:' in line:
                line = line.replace(self.port, self.ports[n])
                result.extend(['\t\t\t\tattr 80: gain_control_mode_available value: manual fast_attack slow_attack hybrid',
                               '\t\t\t\tattr 81: hardwaregain_available value: '+self.limits[n]])
                n+=1
            result.append(line)
        return '\n'.join(result)

    def run(self, cmd, **kw):
        result = super().run(cmd, **kw)
        if 'iio_readdev ' in cmd and self.on_read:
            self.on_read(self)
        if cmd.endswith('/in_voltage1_gain_control_mode') and 'printf %s slow_attack ' in cmd and self.on_idle:
            self.on_idle(self)
        return result


@patch.object(rf, 'DUAL_SAMPLES', N)
class FixedTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.device = FixedDevice()
        self.r = self.receiver(self.device)

    def receiver(self, d):
        return fixed.FixedDualReceiver(d,None,self.out,BOOT,**PROFILE)

    def snapshot(self):
        return json.loads((self.out/'receiver.json').read_text())

    def test_one_joint_read_two_fixed_modes_and_idle_recovery(self):
        d = self.device
        before = dict(d.attrs)
        self.r.prepare(IQ)
        self.assertEqual(d.writes[0],('out_altvoltage1_TX_LO_powerdown','1'))
        self.assertEqual(d.writes[3:7],[('in_voltage0_gain_control_mode','manual'),
                        ('in_voltage0_hardwaregain','40'),('in_voltage1_gain_control_mode','manual'),
                        ('in_voltage1_hardwaregain','0')])
        self.r.capture('transition',N)
        with self.assertRaises(ValueError): self.r.capture('transition',N)
        d.on_idle = lambda hw: hw.attrs.update(in_voltage0_hardwaregain='67',in_voltage1_hardwaregain='65')
        self.r.restore()
        self.r.restore()
        s=self.snapshot()
        self.assertTrue(s['restored'] and s['captures'][0]['complete'])
        self.assertEqual(s['version'],3)
        self.assertEqual(s['dual_profile'],fixed.fixed_dual_profile(40,0))
        for stage in ('inventory_dual','configured_dual','armed_dual','after_dual','restored_dual'):
            m = s[stage]
            self.assertTrue((self.out/f'iio-{stage}.txt').is_file())
            self.assertEqual([i['port'] for i in m['inputs']],['B_BALANCED']*2)
            if stage in ('inventory_dual','restored_dual'):
                self.assertEqual([i['mode'] for i in m['inputs']],['slow_attack']*2)
            else:
                self.assertEqual([i['mode'] for i in m['inputs']],['manual']*2)
                self.assertEqual([i['gain_db'] for i in m['inputs']],[40,0])
        self.assertEqual([i['gain_db'] for i in s['restored_dual']['inputs']],[67,65])
        self.assertEqual(len([c for c in d.calls if 'iio_readdev ' in c]),1)
        self.assertEqual([k for k,v in d.writes if k.endswith('hardwaregain')],
                         ['in_voltage0_hardwaregain','in_voltage1_hardwaregain'])
        self.assertTrue(all(d.attrs[k]==v for k,v in before.items() if not k.endswith('hardwaregain')))
        self.assertEqual((d.mask,d.length),(['0']*4,'4096'))
        self.assertFalse(any('rf_port_select' in c for c in d.calls))
        for c in d.calls:
            if 'printf %s ' in c:
                self.assertIn(BOOT,c)
                self.assertEqual(c.count('/buffer/enable'),2)

    def test_wrong_plan_and_identity_refused_before_mutation(self):
        for change in (dict(dual=False),dict(serial=''),dict(rx1_gain_db=-4),dict(rx1_gain_db=72),
                       dict(rx1_gain_db=0.5),dict(rx2_gain_db=True),dict(rx2_gain_db=1)):
            with self.assertRaises(ValueError):
                fixed.FixedDualReceiver(self.device,None,self.out,BOOT,**dict(PROFILE,**change))
        with self.assertRaises(ValueError): self.r.prepare(dict(IQ,manual_gain_db=15))
        self.assertFalse(self.device.writes)
        for change in (lambda d: setattr(d,'serial','abcdef0123456789'),
                        lambda d: setattr(d,'columns',(1,0,2,3)),
                        lambda d: d.ports.__setitem__(1,'A_BALANCED'),
                        lambda d: d.limits.__setitem__(0,'[-3 1 60]'),
                        lambda d: d.attrs.update(in_voltage0_gain_control_mode='manual'),
                        lambda d: d.attrs.update(in_voltage1_gain_control_mode='manual'),
                        lambda d: setattr(d,'length','8192')):
            d=FixedDevice()
            change(d)
            with self.assertRaises((ValueError,RuntimeError)): self.receiver(d).prepare(IQ)
            self.assertFalse(d.writes)

    def test_idle_only_and_old_parser_unchanged(self):
        self.r.inspect(IQ)
        self.r.restore()
        self.assertFalse(self.device.writes)
        text=self.device.info()
        self.assertEqual(fixed.fixed_layout(text,PHY,ADC,serial=SERIAL,gains=None),rf.dual_inventory(text,PHY,ADC))
        self.assertEqual(rf.DUAL_PROFILE['rx1_gain_mode'],'slow_attack')
        with self.assertRaises(ValueError): fixed.fixed_layout(text,PHY,ADC,serial=SERIAL,gains=(40,0))
        self.r.prepare(IQ)
        with self.assertRaises(ValueError): rf.dual_inventory(self.device.info(),PHY,ADC)
        self.r.restore()

    def test_wrong_value_or_port_before_read_refuses_dma(self):
        for change in (lambda d: d.attrs.update(in_voltage0_hardwaregain='39'),
                        lambda d: d.attrs.update(in_voltage1_hardwaregain='1'),
                        lambda d: d.attrs.update(in_voltage0_gain_control_mode='slow_attack'),
                        lambda d: d.ports.__setitem__(0,'A_BALANCED'),
                        lambda d: setattr(d,'columns',(1,0,2,3))):
            d=FixedDevice()
            r=self.receiver(d)
            r.prepare(IQ)
            change(d)
            with self.assertRaises((ValueError,RuntimeError)): r.capture('transition',N)
            self.assertFalse(any('iio_readdev ' in cmd for cmd in d.calls))

    def test_changed_gain_after_dma_keeps_both_originals(self):
        self.r.prepare(IQ)
        self.device.on_read=lambda d: d.attrs.update(in_voltage0_hardwaregain='41')
        with self.assertRaises(RuntimeError): self.r.capture('transition',N)
        self.assertTrue((self.out/'transition.iq16').is_file())
        row,=self.snapshot()['captures']
        self.assertIn('invalid_after',row)
        self.assertFalse(row['complete'] or row['remote_deleted'])
        self.r.restore()
        self.assertTrue(self.snapshot()['restored'])

    def test_partial_writes_retire_both_agcs_without_replaying_live_gain(self):
        for n in range(1,10):
            d=FixedDevice()
            d.fail_write=n
            r=self.receiver(d)
            with self.assertRaises(RuntimeError): r.prepare(IQ)
            self.assertTrue(self.snapshot()['mutated'])
            self.assertIn('inventory_dual',self.snapshot())
            r.restore()
            self.assertTrue(self.snapshot()['restored'])
            self.assertFalse(any(k.endswith('hardwaregain') and v in ('61','69') for k,v in d.writes))

    def test_idle_layout_failure_never_publishes_restored(self):
        for change in (lambda d: d.attrs.update(in_voltage0_gain_control_mode='manual'),
                        lambda d: d.ports.__setitem__(1,'A_BALANCED'),
                        lambda d: setattr(d,'mask',['1']*4),
                        lambda d: setattr(d,'length','128')):
            d=FixedDevice()
            r=self.receiver(d)
            r.prepare(IQ)
            d.on_idle=change
            with self.assertRaises((ValueError,RuntimeError)): r.restore()
            self.assertFalse(r.state['restored'] or self.snapshot()['restored'])

    def test_stale_or_active_owner_blocks_all_restoration_writes(self):
        for key,value in (('boot','stale'),('pending',True),('owner',True),('buffer','1')):
            d=FixedDevice()
            r=self.receiver(d)
            r.prepare(IQ)
            writes=list(d.writes)
            setattr(d,key,value)
            with self.assertRaises(RuntimeError): r.restore()
            self.assertEqual(d.writes,writes)
            self.assertFalse(self.snapshot()['restored'])


if __name__ == '__main__':
    unittest.main()
