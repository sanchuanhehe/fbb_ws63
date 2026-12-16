"""CDC1 public synthetic vectors and manifest boundary tests; no probes or private data."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import coupler_ft1_cdc as c
from test_coupler_ft1 import frame, waveform


class RestoredControls(unittest.TestCase):
    @staticmethod
    def capture():
        from passive_rx2 import DUAL_PROFILE
        saved = dict(in_voltage_sampling_frequency='30720000', in_voltage_rf_bandwidth='18000000',
                     out_altvoltage0_RX_LO_frequency='2400000000', in_voltage1_gain_control_mode='slow_attack',
                     in_voltage1_hardwaregain='65.000000 dB', out_altvoltage1_TX_LO_powerdown='0', ensm_mode='fdd')
        active = dict(saved, in_voltage1_gain_control_mode='manual', in_voltage1_hardwaregain='0.000000 dB',
                      out_altvoltage1_TX_LO_powerdown='1')
        rf = dict(port='B_BALANCED', hz=c.ft.RATE, bandwidth=10000000)

        def layout():
            return dict(inputs=[dict(rf,mode='slow_attack',gain_db=67), dict(rf,mode='manual',gain_db=0)])
        return dict(configured=True, restored=True, dual_profile=DUAL_PROFILE.copy(),
                    before=saved, actual=active, after=dict(saved,in_voltage1_hardwaregain='69.000000 dB'),
                    scan_before=['0']*4, scan_after=['0']*4, configured_dual=layout(), after_dual=layout(),
                    buffer_length_before='4096', buffer_length_after='4096')

    def test_restore_and_telemetry_are_both_retained(self):
        verdict = c.ft.restored_controls(self.capture())
        self.assertTrue(verdict['settings_restored'])
        self.assertFalse(verdict['identical_snapshots'])
        self.assertEqual((verdict['gain_before'],verdict['gain_after']),('65.000000 dB','69.000000 dB'))

    def test_manual_or_changed_control_never_passes(self):
        for stage, field, value in [('actual','in_voltage1_hardwaregain','1.000000 dB'),
                                    ('before','in_voltage1_gain_control_mode','manual'),
                                    ('after','ensm_mode','alert'), ('after','in_voltage1_hardwaregain','NaN'),
                                    ('after','in_voltage_rf_bandwidth','10000000')]:
            meta = self.capture()
            meta[stage][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                c.ft.restored_controls(meta)

    def test_post_readback_masks_and_active_ports(self):
        for patch in [dict(restored=False),dict(scan_after=['1']*4),dict(buffer_length_after='8192')]:
            with self.assertRaises(ValueError):
                c.ft.restored_controls(dict(self.capture(),**patch))
        for stage in ('configured_dual','after_dual'):
            meta = self.capture()
            meta[stage]['inputs'][1]['gain_db'] = 1
            with self.assertRaises(ValueError):
                c.ft.restored_controls(meta)


class Inputs(unittest.TestCase):
    def test_no_self_enrollment_or_copied_window(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(c.follower, 'ROOT', Path(temp)):
            root = Path(temp)/'artifacts/ws63-audio'/c.WINDOW
            root.mkdir(parents=True)
            plan = root/'plan.json'
            plan.write_bytes(b'{}')
            stamp = f'{c.ft.sha(plan)}  ./plan.json\n'
            path = root/'SHA256SUMS'
            path.write_text(stamp)
            with patch.object(c,'INPUT_SEAL',None), self.assertRaises(ValueError):
                c.seal(root)
            with patch.object(c,'INPUT_SEAL',c.ft.sha(path)), patch.object(c,'PLAN_SHA256',c.ft.sha(plan)):
                self.assertEqual(c.seal(root)('plan.json'),plan)
                for bad in [root.parent/'elsewhere',root.parent/'hi3372-tx-wire-gated-window-20261213']:
                    with self.assertRaises(ValueError):
                        c.seal(bad)
                plan.write_bytes(b'{ }')
                with self.assertRaises(ValueError):
                    c.seal(root)('plan.json')
                plan.write_bytes(b'{}')
                path.write_text(stamp+stamp)
                with patch.object(c,'INPUT_SEAL',c.ft.sha(path)), self.assertRaises(ValueError):
                    c.seal(root)

    def test_distinct_plan(self):
        import passive_transition as t
        pins = dict(CCM_DUAL_TRIAL=c.WINDOW, CCM_SELECTOR_SIGNED='1'*64,
                    CCM_SELECTOR_ELF='2'*64, CCM_SELECTOR_AFTER='3'*64,
                    FANGGE_VENDOR_CCM_PAIR=('4'*64,'5'*64))
        self.enterContext(patch.multiple(c.follower,create=True,**pins))
        gate = self.enterContext(patch.object(c.follower,'check_ccm_dual_plan',create=True))
        aux = dict(required_before_boot=True, enabled_if_ready=True, attempts=1, repeat=0,
                   scans=c.ft.SCANS, channels=['RX1 antenna','RX2 309 coupler'], center_hz=2441000000,
                   rate=c.ft.RATE, bandwidth_hz=10000000, boot=t.BOOT,serial=t.DEVICE,trigger_delay_ns=t.DELAY_NS)
        p = dict(ccm_dual_version=1, ws63_trial=c.WINDOW, signed='1'*64, elf='2'*64, fangge_after='3'*64,
                 ws63_signed='4'*64, ws63_package='5'*64, role_order='FangGe G / WS63 23121309 T',
                 rounds=1, retry=0, vendor_rxpd_window_version=1, vendor_tx_retire_version=1,
                 diagnostic_only=True, performance_eligible=False, pcm_bytes=320, interval_us=10000,
                 stock_bandwidth=1, receive_first_us=400000, passive_iq_auxiliary=aux)
        c.check_plan(p)
        gate.assert_called_once_with(p)
        for change in [dict(tx_wire_version=1),dict(ws63_trial='other'),dict(retry=1),dict(ws63_package='6'*64),
                       dict(ccm_dual_version=True),dict(passive_iq_auxiliary=dict(aux,attempts=2)),
                       dict(passive_iq_auxiliary=dict(aux,rate=8000000)),dict(pcm_bytes=323),
                       dict(elf='9'*64),dict(fangge_after='0'*64),dict(signed='7'*64),
                       dict(passive_iq_auxiliary=dict(aux,boot='stale'))]:
            with self.assertRaises(ValueError):
                c.check_plan(dict(p,**change))
        gate.side_effect = ValueError('not frozen')
        with self.assertRaisesRegex(ValueError,'not frozen'):
            c.check_plan(p)

    def test_selector_extent_and_retained_tail(self):
        signed, tail = b'R' * 1_208_976, b'X' * 3440
        after = signed + tail
        before = b'Q' * len(signed) + tail
        plan = dict(signed=hashlib.sha256(signed).hexdigest(), fangge_after=hashlib.sha256(after).hexdigest())
        with patch.multiple(c.follower,create=True,CCM_SELECTOR_SIGNED=plan['signed'],
                            CCM_SELECTOR_AFTER=plan['fangge_after']):
            c.check_g_readback(before,after,plan)
            for a,b in [(before,after[:-1]),(before[:-1]+b'Y',after),(before,b'M'+after[1:])]:
                with self.assertRaises(ValueError):
                    c.check_g_readback(a,b,plan)

    def test_installed_and_initial_crc_stay_distinct(self):
        g = dict(g_generation=2,g_connection=1,g_handle=162,external_set=8,label=0,
                 member_slot=0,pid='599fd9',t_acb=3,instant=49960)
        m = dict(identity=dict(parent=1,child=4,handle=1,role=1,installation=1),group_ticks=80,
                 anchor=49960, sync_word=c.ft.encode(0x599fd9,0))
        raw = (b'[AUDIOCTRL] QUERY_VENDOR_CHILD generation=1 epoch=4 handle=1 pid=599fd9 installed=1 '
               b'scheduled=1 phy_result=0 sed_crc=0041e4 expected_crc=0041e4\n'
               b'[AUDIOCTRL] QUERY_VENDOR_CRC generation=1 epoch=4 handle=1 result=0 diff=0 saturated=0 '
               b'valid=3 checks=9 before=0041e4 after=0041e4 latest=0041e4\n'
               b'[AUDIOCTRL] QUERY_VENDOR_RADIO_CRC generation=1 acb=3 initial=9d3c67 raw_g=a99d3c67 '
               b'raw_t=a99d3c67\n[AUDIOCTRL] QUERY_VENDOR_RADIO generation=1 acb=3 pid=599fd9 frame=0 '
               b'bw=1 slot_g=13 slot_t=13 result=0 period_g=10000 period_t=10000 pdu_g=327 pdu_t=327\n')
        self.assertEqual(c.ft.radio_identity(raw,m,g)['crc_inputs'],dict(installed=0x41e4,b0=0x9d3c67))
        for before,after in [(b'epoch=4',b'epoch=3'),(b'pid=599fd9',b'pid=599fc9'),
                             (b'latest=0041e4',b'latest=9d3c67'),(b'initial=9d3c67',b'initial=0041e4'),
                             (b'slot_t=13',b'slot_t=14'),(b'frame=0',b'frame=1')]:
            with self.assertRaises(ValueError):
                c.ft.radio_identity(raw.replace(before,after,1),m,g)
        with self.assertRaises(ValueError):
            c.ft.radio_identity(raw,dict(m,sync_word=0),g)


class Scan(unittest.TestCase):
    def setUp(self):
        self.sync = 0x1517339b
        self.crc = {'installed':0x89734b,'b0':0x123456}
        self.table = [dict(event=i,seed=64+16*i,t_rf=42,g_rf=dict(hold=42,alias=26),
                           descriptor={'kind':'test'},g_tick=80*i,revision=1)
                      for i in (0,1)]
        self.row = self.make(1)
        self.other = self.make(2)

    def make(self,ch,*,body=bytes(324),seed=64,start=256,initial='installed'):
        bits = frame(self.sync,seed,body,self.crc[initial])
        r = c.ft.decode(bits,self.sync,self.crc)
        return dict(r,start=start,centre_mhz=2444,channel=ch,inspected_scans=r.get('frame_scans',736))

    def summary(self, rows):
        with patch.object(c.ft,'first_pd',return_value=[]):
            return c.summarize(rows,self.table,None)

    def test_scan_bounds_and_exposure(self):
        out = self.summary([self.row, self.other])
        self.assertEqual((out['data_views'],out['data_packets'],out['dual_same_scan']),(2,1,1))
        p, = out['packets']
        span = p['span']
        self.assertEqual((span['opaque_start']-span['prefix_start'],span['crc24_start']-span['opaque_start'],
                          span['end']-span['crc24_start']),(736,324*64,192))
        self.assertEqual(span['end']-span['prefix_start'],21664)
        self.assertEqual(out['conditional_slots'],[])
        self.assertFalse(out['mic_verified'])
        self.assertFalse(out['count_bound'])
        self.assertIn(hashlib.sha256(bytes(324)).hexdigest(), json.dumps(out))
        self.assertNotIn(bytes(324).hex(),json.dumps(out))
        for broken in (dict(start=c.ft.SCANS-50),dict(inspected_scans=736),dict(frame_scans=21700)):
            with self.assertRaises(ValueError):
                c.extent(dict(self.row,**broken))

    def test_not_deduplicated_on_similar_time_or_length(self):
        for other in [self.make(2,start=257),self.make(2,body=b'x'+bytes(323)),
                      self.make(2,initial='b0'),self.make(2,seed=80)]:
            result = self.summary([self.row,other])
            self.assertEqual(result['dual_same_scan'],0)
            self.assertEqual(result['data_packets'],2)
        with self.assertRaises(ValueError):
            self.summary([self.row,self.row])
        with self.assertRaises(ValueError):
            self.summary([dict(self.row,centre_mhz=2448)])

    def test_alternative_crc_does_not_qualify_installed_or_empty(self):
        out = self.summary([self.make(1,initial='b0'),self.make(2,body=b'')])
        self.assertEqual(out['data_packets'],1)
        self.assertEqual(out['installed_candidates'],0)
        self.assertEqual(out['direct_fits'],[])
        self.assertNotIn('opaque_start',out['packets'][1]['span'])

    def test_folded_alias_and_conditional_slots(self):
        other = self.make(2,start=256+160000+26000,seed=80)
        out = self.summary([self.row,other])
        self.assertEqual(len(out['direct_fits']),1)
        self.assertGreater(len(out['modulo16_fits']),1)
        self.assertFalse(out['conditional_slots'])
        for row in self.table:
            del row['g_rf']['alias']
        out = self.summary([self.row,other])
        self.assertEqual([(s['role'],s['event']) for s in out['conditional_slots']],[('G',0),('T',1)])
        self.assertEqual(out['rf_to_pd_joins'],0)

    def test_same_scan_on_mock_iq_without_payload_hint(self):
        bits = frame(self.sync,64,bytes(range(200)),self.crc['installed'])
        x = waveform(self.sync,bits,256,c.ft.MAX_FRAME,tone=3.01)
        rows = c.ft.dual_scan({1:x,2:x},dict(sync=self.sync,crc_inputs=self.crc),1)
        result = self.summary(rows)
        self.assertEqual((result['dual_same_scan'],result['data_packets']),(1,1))
        self.assertEqual(result['packets'][0]['length'],200)


if __name__ == '__main__':
    unittest.main()
