"""Offline G rejection checks, never open a device."""
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

import rx_reject as edge
from rx_reject import t, g


def example():
    status='DMSTATUS 0x000c0c82 authenticated 1 allrunning 1 allhalted 0'
    raw=struct.pack('<HIH',0x8090,0xc0000002,0x4144).hex()
    fields=struct.pack('<4I5H',13,49000,48932,201,0,2,0,0,11).hex()
    return '\n'.join((
        f'Info : Using CMSIS-DAPv2 interface fixture serial={g.PROBE}',
        'REJECT_PREFLIGHT_OK','REJECT_BEFORE='+status,'REJECT_RESET=confirmed',
        'REJECT_PD pc=0x3d16a member=0x1a880 group=0x1b000 ids=000001000200 group_ids=0008 '
        'pool=0x8000 pd=0x59818048 index=1 status=32912 mask=16 '
        f'raw={raw} again={raw} fields={fields} sed=000f34127856 read_ms=12',
        'OFFSET_TRACE cleanup=running','REJECT_AFTER='+status,'REJECT_OK'))


class RejectionWindow(unittest.TestCase):
    def test_rejection_match_is_bounded_to_the_event(self):
        raw = edge.decode_branch(example())
        sample = dict(checks=dict(selected=True),ticket=1,native=dict(ticket=1,event=13,bytes=320),
                      installed=dict(cb=13,event=13),words=dict(w24=324))
        tx = dict(complete=True,samples=[sample])
        # Reconstructed instant may wrap the 30-bit parent counter.
        def correlate(row):
            return edge.correlate(row,tx,47960,80,0x56781234)
        result = correlate(raw)
        self.assertTrue(result['same_event'] and result['same_numeric_length'])
        self.assertFalse(result['unique_packet'])
        self.assertIsNone(result['integrity_verdict'])
        self.assertIsNone(result['air_delivery'])
        wrapped = edge.correlate(dict(raw,schedule=0),tx,(1<<30)-1040,80,0x56781234)
        self.assertEqual(wrapped['nominal_tick'],0)
        self.assertFalse(correlate(dict(raw,event=12,schedule=48920))['same_event'])
        sample['words']['w24'] = 327
        self.assertFalse(correlate(raw)['same_numeric_length'])
        for overrides in (dict(sync=123),dict(control=0),dict(schedule=49001)):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                correlate(dict(raw,**overrides))
        sample['checks']['selected'] = False
        with self.assertRaises(ValueError):
            correlate(raw)

    @unittest.skipUnless((edge.TRIAL/'SHA256SUMS').is_file() and edge.APPLICATION.is_file(),
                         'no sealed single-hit window')
    def test_sealed_rejection_does_not_prove_air_or_retirement(self):
        report = edge.review()
        self.assertTrue(report['start'])
        self.assertEqual((report['binding']['instant'],report['event']['nominal_tick']),(49000,50040))
        self.assertFalse(report['normal_release'] or report['business_pass'] or report['rf_samples'])
        self.assertTrue(report['event']['same_event'])
        self.assertEqual(report['event']['reject']['length']['raw13'],324)
        self.assertIsNone(report['event']['reject']['length']['effective_payload'])
        g_side, t_side = report['fangge'], report['ws63']
        self.assertEqual((g_side['endpoint']['valid'], t_side['END'][0]['received']),(0,0))
        self.assertEqual(g_side['dispatch']['returned_without_a4'],[30])
        self.assertEqual((g_side['completed']['raw_total'],g_side['group']['removes']),(11,0))
        self.assertFalse(g_side['loss']['reconciled'] or t_side['fault_tx_final']['accounted'])
        self.assertEqual(report['ws63_pools']['credits'],2)
        self.assertEqual(report['ws63_retained']['PARENT_AUTH_RETIRED'][0]['fault'],'-9')

    def test_preserve_raw_error_and_never_subtract_mic(self):
        s=edge.decode_branch(example())
        self.assertEqual((s['mask'],s['rx_tick'],s['sync'],s['event']),(16,2,0x56781234,13))
        self.assertEqual(s['counts_before'],[0,2,0,0,11])
        self.assertEqual(s['length']['raw13'],324)
        self.assertIsNone(s['length']['getter_result'])
        self.assertIsNone(s['rf_packet'])
        self.assertIsNone(s['matched_tx_ticket'])
        self.assertFalse(s['performance_eligible'])
        for word in (0,4,320,327,1137):
            log=example().replace('4441 ',struct.pack('<H',word).hex()+' ')
            self.assertEqual(edge.decode_branch(log)['length']['raw13'],word)

    def test_reject_crossed_rows_and_failed_restore(self):
        data=example()
        for old,new in [(g.PROBE,'wrong'),('0x3d16a','0x3d1b0'),('member=0x1a880','member=0x1affc'),
                        ('000001000200','000001000300'),('0008 ','0009 '),('pool=0x8000','pool=0x8004'),
                        ('pd=0x59818048','pd=0x5981804c'),('index=1','index=2'),('mask=16','mask=8'),
                        ('status=32912','status=32913'),('again=90','again=80'),('cleanup=running','cleanup=lost'),
                        ('REJECT_OK','REJECT_FAILED'),('allrunning 1','allrunning 0')]:
            self.assertIn(old,data)
            with self.subTest(old=old), self.assertRaises(ValueError):
                edge.decode_branch(data.replace(old,new,1))
        with self.assertRaises(ValueError):
            edge.decode_branch(data+data)

    def test_plan_is_separate_from_authenticated_AP0_only_windows(self):
        p=t.reject_plan()
        t.check_reject_plan(p)
        self.assertEqual(t._readback_binding(edge.TRIAL),
                         (t.INSTALL_CHECK_TRIAL,t.INSTALL_CHECK_READBACK,'RX_REJECT_AP1'))
        self.assertNotIn(t.REJECT_TRIAL,t.B2_MAP_WINDOWS)
        for k,v in (('hits',2),('rounds',True),('rf_samples',1),('flash',True),('pcm_bytes',323),
                    ('receive_first_us',0),('pc',0x3d1b0),('performance_eligible',True),
                    ('ws63_signed',p['signed']),('live_map_version',1)):
            with self.subTest(k=k), self.assertRaises(ValueError):
                t.check_reject_plan(dict(p,**{k:v}))
        with self.assertRaises(ValueError):
            t.check_installation_plan(p)

    def test_tcl_probe_and_guard(self):
        result=subprocess.run(['tclsh',str(edge.SCRIPT.with_name('test_rx_reject.tcl'))],
                              check=True,capture_output=True,text=True)
        self.assertIn('REJECT_FIXTURE_OK',result.stdout.splitlines())
        if (g.BIN/'openocd').is_file():
            with tempfile.TemporaryDirectory() as tmp:
                out=Path(tmp)/t.REJECT_TRIAL/'observed-3372'
                out.mkdir(parents=True)
                edge.tcl_check(out)
                with self.assertRaises(ValueError):
                    edge.tcl_check(out.parent)

    @unittest.skipUnless((edge.LENGTH/'after/result.json').exists() and edge.APPLICATION.is_file(),
                         'idle exit or G reference firmware missing')
    def test_predecessor_record_witnesses(self):
        edge.check_idle(edge.LENGTH/'after')
        self.assertEqual(g.service_install(edge.PROOF,edge.APPLICATION),g.HOST_DISPATCH_RELEASE)
        old=g.ARTIFACTS/t.INSTALL_CHECK_TRIAL
        self.assertEqual(t.verified_announcer(old)['readback_sha256'],t.INSTALL_CHECK_READBACK)
        self.assertEqual(json.loads((old/'plan.json').read_bytes())['signed'],t.reject_plan()['signed'])
        with self.assertRaises(ValueError):
            edge.check_idle(old/'observed-3372')
