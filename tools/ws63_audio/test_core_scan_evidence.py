import subprocess
import sys
import unittest
from pathlib import Path
from core_scan_evidence import observation
from pcm_profile import campaign_profile,coordinator_revisions
from test_late_complete_evidence import profile

MARK=b'[AUDIOPCM] CORE_SCAN version=1 quantum=4 tx_slots=8 rx_slots=12 scope=bounded-slot-state-only irq=0\n'


class CoreScanEvidence(unittest.TestCase):
    def test_marker_is_only_selection_and_explicit_version(self):
        self.assertTrue(observation(MARK,1)['observation_pass']);self.assertFalse(observation(MARK,1)['full_acceptance'])
        self.assertTrue(observation(b'',0)['observation_pass']);self.assertFalse(observation(MARK,0)['observation_pass'])
        for raw in (b'',MARK+MARK,MARK.replace(b'quantum=4',b'quantum=12'),MARK.replace(b'irq=0',b'irq=1'),
            MARK.replace(b'tx_slots=8',b'tx_slots=9'),MARK.replace(b'version=1',b'version=2')):
            self.assertFalse(observation(raw,1)['observation_pass'])
        for version in (True,None,2,'1'):
            with self.assertRaises(ValueError):observation(MARK,version)

    def test_paired_selection_does_not_advertise_new_radio_or_budgets(self):
        p=dict(profile(),pcm_post_phase_version=1,pcm_host_history_version=1,pcm_core_scan_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,1440,False))
        self.assertEqual(coordinator_revisions(p)['pcm_core_scan_version'],1)
        self.assertEqual(coordinator_revisions({})['pcm_core_scan_version'],0)
        for value in (0,True,None,2,'1'):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,pcm_core_scan_version=value)})
        for changes in ({'pcm_secure_experiment':False},{'pcm_host_history_version':0},{'pcm_rx_task_dispatch_version':0}):
            bad=dict(p,**changes)
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})

    def test_build_rejects_stray_flag_before_output_or_device_work(self):
        name='unused-core-scan-dependency-model'
        out=Path(__file__).resolve().parents[2]/'artifacts/ws63-audio'/name
        self.assertFalse(out.exists())
        r=subprocess.run([sys.executable,str(Path(__file__).with_name('build_audio.py')),name,'--pcm-core-scan'],capture_output=True,text=True)
        self.assertEqual(r.returncode,2);self.assertIn('requires secure task RX',r.stderr);self.assertFalse(out.exists())


def scan_fixture(count,tx):
    code=[('mv','s2,a0'),('mv','s1,a2'),('mv','s0,a1'),('bltui',f's0,{count},18 <body>'),('ret',''),
        ('jal','ra,900 <lock>'),('sw','a0,0(s1)'),('addi','a3,s0,4'),('lbu','a4,0(a5)')]
    if tx:code.append(('andi','a4,a4,253'))
    code.extend([('beqi','a4,1,10 <return>'),('addi','s0,s0,1'),('beq','s0,a3,0 <unlock-path>'),('bnei',f's0,{count},30 <state>'),('jal','ra,910 <unlock>'),('j','10 <head>')])
    result=[(i*4+16,o,v) for i,(o,v) in enumerate(code)]
    load=next(a for a,o,_ in result if o=='lbu');unlock=next(a for a,o,v in result if '<unlock>' in v);lock=next(a for a,o,v in result if '<lock>' in v)
    return [(a,o,v.replace('18 <body>',f'{lock:x} <body>').replace('0 <unlock-path>',f'{unlock:x} <unlock-path>').replace('30 <state>',f'{load:x} <state>')) for a,o,v in result]


class CoreScanLink(unittest.TestCase):
    def test_bounded_loop_and_original_key_primitive_only(self):
        from core_scan_evidence import _bounded_scan
        for count,tx in ((8,True),(12,False)):
            code=scan_fixture(count,tx);self.assertTrue(_bounded_scan(code,count,tx))
            for old,new in (('a3,s0,4','a3,s0,8'),('a0,0(s1)','a0,4(s1)'),('s0,s0,1','s0,s0,2'),
                            ('ra,910 <unlock>','ra,910 <application>'),('s1,a2','s1,a1')):
                self.assertFalse(_bounded_scan([(a,o,v.replace(old,new)) for a,o,v in code],count,tx))
            self.assertFalse(_bounded_scan(code+[(999,'jalr','a5')],count,tx))
            self.assertFalse(_bounded_scan(code+[(999,'li','a3,99')],count,tx))


if __name__=='__main__':unittest.main()
