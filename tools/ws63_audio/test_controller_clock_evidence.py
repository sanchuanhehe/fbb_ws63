import copy
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
import contextlib
import io
from controller_clock_evidence import audit_selected,observation,NAMES


def selected():
    s={n:{'address':0x300000+i*0x100,'instructions':[]} for i,n in enumerate(NAMES)}
    def code(n,rows):s[n]['instructions']=[(s[n]['address']+i*4,op,arg) for i,(op,arg) in enumerate(rows)]
    code('gle_isr',[('nop','')]*5+[('jal16','300100 <__wrap_dts_gle_read_cur_clock>'),('mv','s4,a0')])
    code('__wrap_dts_gle_read_cur_clock',[
        ('l.li','a5,0x300000'),('addi','a5,a5,24'),('beq','a5,ra,300130 <branch>'),
        ('jal16','1000 <osal_in_interrupt>'),('jal16','2000 <uapi_tcxo_get_us>'),
        ('jal16','136576 <dts_gle_read_cur_clock>'),('jal16','2000 <uapi_tcxo_get_us>'),
        ('jal16','300200 <ws63_native_llcp_clock_observed>')])
    code('ws63_native_llcp_clock_observed',[('jal16','1000 <osal_in_interrupt>')])
    code('controller_observe',[('jal16','300300 <ws63_native_llcp_controller_clock>')])
    code('ws63_service_timing_submit',[('jal16','300400 <controller_observe>'),('jal16','300900 <ws63_native_llcp_task_clock_observed>')])
    for n in ('ws63_service_timing_project','ws63_service_timing_origin'):
        code(n,[('jal16','300900 <ws63_native_llcp_task_clock>')]+([('jal16','300400 <controller_observe>')] if n.endswith('project') else []))
    return s


def row(name,**values):return ('[AUDIOPCM] '+name+' '+' '.join(f'{k}={v}' for k,v in values.items())+'\n').encode()


def fixture():
    shared=dict(version=1,parent=10,generation=2,capacity=4,age_limit_us=15000,span_limit_us=1000,execute=0,bound_verified=0,irq=0)
    scopes=b''.join(row('CONTROLLER_CLOCK_SCOPE',**shared,kind=k,calls=1 if k==0 else 0,usable=1 if k==0 else 0,
        empty=0,reference=0,age=0,pair=0,project=0,admission=0,samples=1 if k==0 else 0,
        max_age_us=8990 if k==0 else 0,max_span_us=10 if k==0 else 0) for k in range(2))
    point=row('CONTROLLER_CLOCK_POINT',version=1,kind=0,slot=0,parent=10,generation=2,ticket=55,result=0,reason=0,
        valid=1,now_us=10000,before_us=1000,after_us=1010,sequence=3,reference=3,current_reference=3,local=52,
        seen=3,stored=3,invalid=0,irq=0)
    ref=row('CONTROLLER_CLOCK_REFERENCE',version=1,kind=0,slot=0,parent=10,generation=2,ticket=55,
        remote=11,fine=121,reference_generation=10,sequence=3,event=12,local=50,remote_tick=10,local_fine=4,
        interval=80,observed_us=500,role=1,irq=0)
    return scopes+point+ref


class ControllerClockEvidenceTests(unittest.TestCase):
    def test_cli_rejects_unsafe_scopes_before_build(self):
        import build_audio
        for args in (['--pcm-controller-clock-capture'],
            ['--pcm-controller-clock-capture','--pcm-service-timing','--pcm-clock-deadline']):
            with TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)),\
                patch('sys.argv',['build_audio','unused',*args]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:build_audio.main()
                self.assertEqual(error.exception.code,2)
                self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_exact_native_call_and_return_pc(self):
        r=audit_selected(selected());self.assertTrue(all(r['checks'].values()));self.assertFalse(r['execute'])
        for change in ('return_width','pc','rom','twice','unclaimed','tx','producer','getter'):
            s=copy.deepcopy(selected())
            if change=='return_width':s['gle_isr']['instructions'][-1]=(0x300016,'mv','s4,a0')
            if change=='pc':s['__wrap_dts_gle_read_cur_clock']['instructions'][1]=(0x300104,'addi','a5,a5,22')
            if change=='rom':s['__wrap_dts_gle_read_cur_clock']['instructions'][5]=(0x300114,'jal16','136578 <dts_gle_read_cur_clock>')
            if change=='twice':s['__wrap_dts_gle_read_cur_clock']['instructions'].append((0x300130,'jal16','136576 <dts_gle_read_cur_clock>'))
            if change=='unclaimed':s['gle_isr']['instructions'][5]=(0x300014,'jal16','136576 <dts_gle_read_cur_clock>')
            if change=='tx':s['ws63_service_timing_submit']['instructions'].pop()
            if change=='producer':s['ws63_native_llcp_clock_observed']['instructions'].append((0x300210,'jal16','1000 <printk>'))
            if change=='getter':s['ws63_native_llcp_controller_clock']['instructions'].append((0x300310,'jalr','a5'))
            with self.subTest(change=change),self.assertRaises(ValueError):audit_selected(s)

    def test_async_copy_is_observation_only(self):
        r=observation(fixture());self.assertTrue(r['observation_pass'],r['errors'])
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['physical_bound_verified'])
        self.assertLess(r['points'][0]['after_us'],r['points'][0]['now_us'])

    def test_counter_reference_age_and_integrity_fail_closed(self):
        data=fixture()
        for a,b in ((b'usable=1',b'usable=2'),(b'current_reference=3',b'current_reference=4'),
            (b'now_us=10000',b'now_us=16011'),(b'after_us=1010',b'after_us=2001'),
            (b'fine=121',b'fine=120'),(b'reference_generation=10',b'reference_generation=11'),
            (b'execute=0',b'execute=1'),(b'irq=0',b'irq=1'),(b'valid=1',b'valid=0')):
            with self.subTest(a=a):self.assertFalse(observation(data.replace(a,b))['observation_pass'])
        point=data.split(b'[AUDIOPCM] CONTROLLER_CLOCK_POINT ')[1].split(b'\n')[0]
        self.assertFalse(observation(data+b'[AUDIOPCM] CONTROLLER_CLOCK_POINT '+point+b'\n')['observation_pass'])
        self.assertFalse(observation(data.split(b'[AUDIOPCM] CONTROLLER_CLOCK_REFERENCE ')[0])['observation_pass'])
        self.assertFalse(observation(b'')['observation_pass'])
        self.assertFalse(observation(data+b'[AUDIOPCM] CONTROLLER_CLOCK_POINT broken')['observation_pass'])


if __name__=='__main__':unittest.main()
