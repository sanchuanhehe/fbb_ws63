"""Passive record ABI/predicate/parser boundaries, not hardware or RF proof."""
import contextlib,copy,io,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from prehost_failure_evidence import passive_timeout_observation,passive_entry_contract
from test_normal_stop import selected as normal_selected
from pcm_profile import periodic_body_profile,periodic_body_capture_profile

def selected(node=1):return dict(normal_selected(node),pcm_body_psk4m_version=1,pcm_psk4m_experiment=True)

def contract():
    return dict(version=1,disc_entry=0x300000,callers=[dict(return_pc=0x300100)],mask=0x3fffffff,half=0x20000000,
        memory_fields={'handle44':(44,2),'timeout70':(70,2),'interval84':(84,4),'flag96':(96,1),'last120':(120,4)})

def raw(used=1):
    def line(tag,values):return ('[AUDIOCTRL] '+tag+' '+' '.join(f'{k}={v}' for k,v in values.items())+'\n').encode()
    data=line('ACB_TIMEOUT_SCOPE',dict(version=1,generation=1,armed=1,capacity=4,used=used,omitted=0,invalid=0,scope='first-retired-native-reason28',irq=0))
    for i in range(used):
        data+=line('ACB_TIMEOUT_REG',dict(version=1,index=i,generation=1,ra=0x300100,a0=0xa10000,a1=28,a2=480,a3=0x3fffffff,a4=(-484)&0x3fffffff,a5=1000,a6=0x20000000,a7=123,mstatus=0x1880,sp=0xa70000,irq=0))
        data+=line('ACB_TIMEOUT_ENV',dict(version=1,index=i,generation=1,handle44=1,timeout70=500,interval84=80,flag96=0,last120=1000,irq=0))
    return data

class PassiveTimeout(unittest.TestCase):
    def test_exact_original_operands_and_unexercised_have_no_cause_or_PCM_claim(self):
        for used in (0,1,4):
            q=passive_timeout_observation(raw(used),contract());self.assertTrue(q['complete'])
            self.assertEqual(q['exercised'],bool(used));self.assertEqual(q['original_initial_predicate_matches'],bool(used))
            self.assertFalse(q['natural_failure_proven']);self.assertFalse(q['full_acceptance'])
        self.assertEqual(q['records'][0]['original_forward_delta_ticks'],484)
    def test_wrong_caller_flag_or_operands_are_complete_but_not_original_initial_predicate(self):
        for old,new in ((b'ra=3145984',b'ra=3145986'),(b'flag96=0',b'flag96=1'),
                        (b'a2=480',b'a2=481'),(b'last120=1000',b'last120=1001'),
                        (b'mstatus=6272',b'mstatus=6280'),(b'sp=10944512',b'sp=10944516')):
            with self.subTest(old=old):
                self.assertIn(old,raw());q=passive_timeout_observation(raw().replace(old,new),contract())
                self.assertTrue(q['complete']);self.assertFalse(q['original_initial_predicate_matches'])
    def test_overflow_duplicate_stale_truncated_and_width_are_not_complete(self):
        for data in (b'',raw()+raw(),raw().replace(b'used=1',b'used=2'),raw().replace(b'omitted=0',b'omitted=1'),
                     raw().replace(b'invalid=0',b'invalid=1'),raw().replace(b'armed=1',b'armed=0'),
                     raw().replace(b'capacity=4',b'capacity=8'),raw().replace(b'index=0',b'index=1'),
                     raw().replace(b'flag96=0',b'flag96=256'),raw().replace(b'index=0',b'index=0 index=0'),
                     raw().replace(b'last120=1000',b'last120=x'),raw()[:-2]):
            with self.subTest(data=data[-90:]),self.assertRaises(ValueError):passive_timeout_observation(data,contract())
    def test_explicit_pair_scope_and_no_output_before_bad_CLI_rejection(self):
        b=dict(selected(),native_acb_timeout_version=1)
        periodic_body_profile(b)
        periodic_body_capture_profile({'23121301':b,'23121305':dict(selected(2),native_acb_timeout_version=1)})
        for value in (True,2,'1',None):
            with self.assertRaises(ValueError):periodic_body_profile(dict(b,native_acb_timeout_version=value))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':b,'23121305':selected(2)})
        import build_audio
        with tempfile.TemporaryDirectory() as d,contextlib.redirect_stderr(io.StringIO()),patch('sys.argv',['build_audio.py','invalid','--artifact-root',d,'--native-acb-timeout']):
            with self.assertRaises(SystemExit):build_audio.main()
            self.assertFalse(any(Path(d).iterdir()))
    def test_entry_sequence_preserves_integer_arguments_and_always_delegates(self):
        regs=('ra','a0','a1','a2','a3','a4','a5','a6','a7','t0','t1','t2','t3','t4','t5','t6')
        ins=[('addi','sp,sp,-80')]+[('sw',f'{r},{i*4}(sp)') for i,r in enumerate(regs)]
        ins += [('csrr','t0,mstatus'),('sw','t0,64(sp)'),('addi','t0,sp,80'),('sw','t0,68(sp)'),('sw','zero,72(sp)'),('sw','zero,76(sp)'),('mv','a0,sp'),('jal','300200 <ws63_acb_timeout_capture>')]
        ins += [('lw',f'{r},{i*4}(sp)') for i,r in enumerate(regs)]+[('addi','sp,sp,80'),('j','300300 <native_evt_task_gle_acb_disc_without_terminate>')]
        body=[(0x300000+i*4,op,arg) for i,(op,arg) in enumerate(ins)]
        self.assertTrue(passive_entry_contract(body)['unconditional_native_tail'])
        for i in range(len(body)):
            bad=copy.deepcopy(body);bad[i]=(bad[i][0],'nop','')
            with self.subTest(i=i),self.assertRaises(ValueError):passive_entry_contract(bad)

if __name__=='__main__':unittest.main()
