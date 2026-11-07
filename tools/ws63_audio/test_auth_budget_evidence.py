"""Synthetic AUTH timing/partition adversaries; no device or latency pass."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from auth_budget_evidence import observation
from pcm_profile import campaign_profile,coordinator_revisions
from test_late_complete_evidence import profile
from test_wake_budget_evidence import line


def fixture(*,zero=False,invalid=False):
    t=[10000]*8 if zero else [10000,10005,10100,10200,11800,11810,11820,11900]
    if invalid:t[4]=0
    summary=dict(version=1,parent=9,attempts=1,valid=0 if invalid else 1,invalid=int(invalid),reentered=0,
        confirmed=1,waiting=0,other=0,media_valid=0 if invalid else 1,saturated=0,
        inner_max_us=0 if invalid or zero else 1815,outer_max_us=0 if invalid or zero else 1900,
        outer_call=0 if invalid else 1,**{f'b{i}':int(not invalid and i==(0 if zero else 4)) for i in range(8)},
        full_call_clock_reads=8,scope='parent-lifetime-phase8-confirmed-observed-IRQ-intervals',irq=0)
    text=line('AUTH_BUDGET',**summary).replace('[AUDIOPCM]','[AUDIOCTRL]')
    for kind in (0,1):
        empty=invalid and kind==1
        sample=dict(version=1,parent=9,kind=kind,call=0 if empty else 1,phase=0 if empty else 8,
            before=0 if empty else 3,after=0 if empty else 3,result=0,mask=0 if empty else 255,
            invalid=0 if empty else 3 if invalid else 0,**{f't{i}':0 if empty else t[i] for i in range(8)},
            scope='selected-local-call-sites-not-pure-CPU',irq=0)
        text+=line('AUTH_BUDGET_SAMPLE',**sample).replace('[AUDIOPCM]','[AUDIOCTRL]')
    return text.encode()


class AuthBudgetEvidence(unittest.TestCase):
    def test_clock_intervals_are_local_observations(self):
        r=observation(fixture(),9,1);self.assertTrue(r['observation_pass'],r);self.assertTrue(r['timing_complete'])
        self.assertEqual([r['intervals'][0][k] for k in ('inner_observed_us','outer_wall_us','queues_us','observe_us','seal_us')],[1815,1900,100,1600,10])
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['intervals'][0]['pure_cpu'])

    def test_zero_clock_resolution_is_measured_not_an_empty_maximum(self):
        r=observation(fixture(zero=True),9,1);self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['summary']['outer_max_us'],0);self.assertEqual(r['summary']['outer_call'],1)
        self.assertEqual(r['records'][1]['call'],1)

    def test_bad_observer_clock_does_not_fabricate_complete_timing(self):
        r=observation(fixture(invalid=True),9,1);self.assertTrue(r['observation_pass'],r);self.assertFalse(r['timing_complete']);self.assertFalse(r['intervals'])
        self.assertFalse(observation(fixture().replace(b't4=11800',b't4=0'),9,1)['observation_pass'])

    def test_missing_duplicate_owner_mask_clock_and_partitions_rejected(self):
        raw=fixture()
        for old,new in ((b'attempts=1',b'attempts=2'),(b'media_valid=1',b'media_valid=0'),(b'b4=1',b'b4=2'),
                        (b'phase=8',b'phase=9'),(b'mask=255',b'mask=239'),(b't4=11800',b't4=100'),
                        (b'inner_max_us=1815',b'inner_max_us=1814'),(b'outer_max_us=1900',b'outer_max_us=1800'),
                        (b'parent=9',b'parent=8'),(b'irq=0',b'irq=1'),(b'full_call_clock_reads=8',b'full_call_clock_reads=7')):
            self.assertFalse(observation(raw.replace(old,new),9,1)['observation_pass'],(old,new))
        lines=raw.splitlines(keepends=True)
        for data in (b''.join(lines[:-1]),raw+lines[-1],raw+lines[0],raw+b'[AUDIOCTRL] AUTH_BUDGET_UNAVAILABLE version=1 parent=9 result=-4 irq=0\n'):
            self.assertFalse(observation(data,9,1)['observation_pass'])

    def test_selection_types_and_pairing_secure_dependency(self):
        self.assertTrue(observation(b'',9,0)['observation_pass']);self.assertFalse(observation(fixture(),9,0)['observation_pass'])
        for version,parent in ((True,9),(2,9),(1,True),(1,0)):
            with self.assertRaises(ValueError):observation(fixture(),parent,version)
        b=dict(profile(),pcm_auth_budget_version=1)
        self.assertEqual(campaign_profile({'a':b,'b':dict(b)}),(10000,1440,False))
        self.assertEqual(coordinator_revisions(b)['pcm_auth_budget_version'],1)
        for other in (dict(b,pcm_auth_budget_version=0),dict(b,pcm_auth_budget_version=True),dict(b,pcm_secure_experiment=False)):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':other})

    def test_irq_callback_veneer_requires_real_executable_map_bounds(self):
        from parent_auth_evidence import rom_callback_edge
        asm='0014cea8 <__wrap_osal_irq_lock>:\n  14cea8: 0000006f j a0ea20 <osal_irq_lock>\n'
        layout={'sections':[dict(index='8',flags='AX',address=0x14cea8,size=4)]}
        symbols=' 20: 0014cea8 0 FUNC GLOBAL DEFAULT 8 __wrap_osal_irq_lock\n'
        mapping=' .osal_irq_lock.romcall.text\n 0x000000000014cea8 0x4 x/librom_callback.a(rom_callback.S.obj)\n'
        caller=[(100,'jal16','14cea8 <__wrap_osal_irq_lock>')];target={'address':0xa0ea20}
        def check(a=asm,l=layout,s=symbols,m=mapping):
            return rom_callback_edge(a,l,s,m,caller,target,'osal_irq_lock','__wrap_osal_irq_lock',0x14cea8)['pass_']
        self.assertTrue(check())
        self.assertFalse(check(m=mapping.replace('0x4','0x8')))
        self.assertFalse(check(s=symbols.replace('0 FUNC','4 FUNC')))
        self.assertFalse(check(s=symbols.replace('FUNC','OBJECT')))
        self.assertFalse(check(l={'sections':[dict(index='8',flags='A',address=0x14cea8,size=4)]}))
        self.assertFalse(check(a=asm.replace('<osal_irq_lock>','<other>')))

    def test_standalone_cli_and_builder_dependency_are_read_only(self):
        with tempfile.TemporaryDirectory() as name:
            d=Path(name);(d/'manifest.json').write_text(json.dumps({'pcm_auth_budget_version':1}));(d/'selected.bin').write_bytes(fixture())
            cmd=[sys.executable,str(Path(__file__).with_name('auth_budget_evidence.py')),str(d/'selected.bin'),'--build',str(d),'--parent','9']
            r=subprocess.run(cmd,capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr);self.assertTrue(json.loads(r.stdout)['observation_pass'])
            out='auth-budget-missing-dependency-'+d.name
            r=subprocess.run([sys.executable,str(Path(__file__).with_name('build_audio.py')),out,'--pcm-auth-budget'],capture_output=True,text=True)
            self.assertNotEqual(r.returncode,0);self.assertIn('--pcm-auth-budget requires --pcm-secure',r.stderr)
            self.assertFalse((Path(__file__).resolve().parents[2]/'artifacts/ws63-audio'/out).exists())
