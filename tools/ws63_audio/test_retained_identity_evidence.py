"""Validated-view/row fixtures; not native Controller or hardware proof."""
import unittest
from pathlib import Path
from unittest.mock import patch
from secure_pcm_evidence import retained_identity_observation
from retained_restart_evidence import observation
from test_retained_restart_evidence import fixture,WINDOWS
from test_crypto_identity_evidence import cache_trace

def sample():
    raw=fixture()+cache_trace().replace(b'generation=7',b'generation=1').replace(b'epoch=2',b'epoch=7')
    for index,(generation,stamp,count) in enumerate(((1,1520,5),(2,3520,10))):
        raw+=(f'[AUDIOPCM] CYCLE_IDENTITY version=1 index={index} parent=1 generation={generation} result=0 epoch=7 acb=0 handle=1 before_us={stamp} after_us={stamp+1} valid=1 tuple_valid=1 installs=1 hits={count*2} misses=0 rejected=0 clears=0 task={count} isr={count} saturated=0 scope=paused-ISO-counters-not-security irq=0\n').encode()
    native=dict(observation_pass=True,records={'CYCLE_NATIVE':[dict(captured_us=1510),dict(captured_us=3510)]})
    return raw,native,observation(raw,1,WINDOWS)

class RetainedIdentity(unittest.TestCase):
    def test_clock_audit_requires_the_actual_ROM_symbol_and_two_direct_calls(self):
        from parent_auth_evidence import linked_retained_identity
        name='ws63_parent_crypto_identity_progress_read'
        symbol='1: 0010d34a 0 NOTYPE GLOBAL DEFAULT ABS uapi_tcxo_get_us\n'
        code=[(0x1000,'jal16','10d34a <uapi_tcxo_get_us>'),(0x1010,'jal16','10d34a <uapi_tcxo_get_us>')]
        def inspect(text,body):
            with patch('kernel_context_evidence.image_layout',return_value={}),patch(
                'kernel_context_evidence.selected_functions',return_value={name:dict(instructions=body)}),patch(
                'subprocess.check_output',return_value=text),patch('build_audio.cold_control_call_witness',return_value=True):
                return linked_retained_identity('',Path('/tmp/not-an-image'))
        self.assertTrue(all(inspect(symbol,code)['checks'].values()))
        for text,body in ((symbol,code[:1]),(symbol.replace('NOTYPE','OBJECT'),code),
            (symbol.replace('ABS','4'),code),(symbol.replace('10d34a','10d34c'),code),
            (symbol,[(a,'jalr',b) for a,_,b in code])):
            with self.subTest(text=text,body=body),self.assertRaises(ValueError):inspect(text,body)

    def inspect(self,raw=None):
        data,native,retained=sample()
        return retained_identity_observation(data if raw is None else raw,1,WINDOWS,native,retained)

    def test_retained_epoch_is_distinct_from_changing_source_generations(self):
        r=self.inspect();self.assertTrue(r['observation_pass'],r)
        self.assertEqual([x['generation'] for x in r['checkpoints']],[1,2])
        self.assertEqual([x['epoch'] for x in r['checkpoints']],[7,7]);self.assertFalse(r['full_acceptance'])
        self.assertFalse(r['physical_bound_verified'])

    def test_ownership_time_counters_clear_and_reinstall_fail_closed(self):
        raw=sample()[0]
        for old,new in ((b'index=1 parent=1 generation=2 result=0 epoch=7',b'index=1 parent=1 generation=1 result=0 epoch=7'),
            (b'epoch=7 acb=0',b'epoch=5 acb=0'),(b'tuple_valid=1',b'tuple_valid=0'),
            (b'valid=1 tuple',b'valid=2 tuple'),(b'installs=1 hits',b'installs=2 hits'),
            (b'clears=0 task',b'clears=1 task'),(b'hits=20',b'hits=19'),
            (b'before_us=1520',b'before_us=1500'),(b'after_us=1521',b'after_us=2000'),
            (b'saturated=0 scope=paused',b'saturated=1 scope=paused'),(b'parent=1 generation=2 result=0',b'parent=1 generation=2 result=-10')):
            with self.subTest(new=new):self.assertFalse(self.inspect(raw.replace(old,new))['observation_pass'])
        row=raw.splitlines(keepends=True)[-1]
        for data in (raw+row,raw.replace(row,b'')):
            self.assertFalse(self.inspect(data)['observation_pass'])

    def test_unselected_rows_and_unvalidated_dependencies_do_not_pass(self):
        raw,native,retained=sample()
        self.assertFalse(retained_identity_observation(raw,0,WINDOWS,native,retained)['observation_pass'])
        self.assertTrue(retained_identity_observation(b'',0,[],{}, {})['observation_pass'])
        self.assertFalse(retained_identity_observation(raw,1,WINDOWS,dict(observation_pass=False),retained)['observation_pass'])
        for version in (True,'1',2):self.assertFalse(retained_identity_observation(raw,version,WINDOWS,native,retained)['observation_pass'])

if __name__=='__main__':unittest.main()
