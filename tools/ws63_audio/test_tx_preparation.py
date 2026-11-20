"""BODY input wall partition, strict owner/clock coverage; no media verdict."""
import unittest
from tx_acceptance_evidence import preparation_observation
from test_tx_accept_prefix import fixture as accepted
from test_wake_budget_evidence import line
from test_relay_source import selected_relay
from pcm_profile import periodic_body_profile


def fixture():
    raw=accepted()+line('SERVICE_REJECT_SCOPE',generation=7,source_generation=19,samples=2).encode()
    for slot in range(4):
        d=slot*10000
        raw+=line('SERVICE_TX_PREPARE',version=1,kind=0,slot=slot,parent=7,generation=19,ticket=10+slot,
            read=0,valid=1,input_enter_us=d+1320,input_exit_us=d+1380,clocks=2,irq=0).encode()
    for slot,stage in ((0,3),(1,1)):
        ticket=100+slot; native=stage==3
        raw+=line('SERVICE_REJECT',slot=slot,generation=7,source_generation=19,ticket=ticket,stage=stage,result=-4,finished_us=3000,irq=0).encode()
        raw+=line('SERVICE_REJECT_FRONTIER',version=1,slot=slot,generation=7,source_generation=19,ticket=ticket,selected_us=1300 if native else 0,irq=0).encode()
        raw+=line('SERVICE_REJECT_NATIVE',version=1,slot=slot,generation=7,source_generation=19,ticket=ticket,
            read=0 if native else -3,valid=int(native),flags=1 if native else 0,result=-4 if native else 0,
            enter_us=2500 if native else 0,locked_us=2501 if native else 0,unlock_us=2600 if native else 0,irq=0).encode()
        raw+=line('SERVICE_TX_PREPARE',version=1,kind=1,slot=slot,parent=7,generation=19,ticket=ticket,read=0 if native else -3,
            valid=int(native),input_enter_us=1320 if native else 0,input_exit_us=2400 if native else 0,clocks=2,irq=0).encode()
    return raw


class Preparation(unittest.TestCase):
    def test_compiled_contract_requires_the_selected_lock_shape(self):
        from tx_acceptance_evidence import preparation_compiled_valid
        old=dict(checks=dict.fromkeys(('two_input_clocks one_metadata_lock one_metadata_restore original_owner_submit selected_order cold_report_no_clock').split(),True))
        new=dict(version=2,checks=dict.fromkeys(('one_input_entry_clock no_metadata_lock no_metadata_restore original_owner_submit one_actual_owner_lock freeze_after_lock freeze_no_nested_lock_restore freeze_no_indirect_alloc_log_queue cold_report_no_clock').split(),True))
        self.assertTrue(preparation_compiled_valid(old,1));self.assertTrue(preparation_compiled_valid(new,2))
        self.assertFalse(preparation_compiled_valid(new,1));self.assertFalse(preparation_compiled_valid(old,2))
        for p in (dict(new,version=True),dict(new,checks=dict(new['checks'],no_metadata_restore=1)),
                dict(new,checks={k:v for k,v in new['checks'].items() if k!='freeze_after_lock'})):
            self.assertFalse(preparation_compiled_valid(p,2))

    def test_partition_and_precopy_rejection_are_separate_from_media(self):
        r=preparation_observation(fixture(),7,19,1)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance']);self.assertFalse(r['CPU_bound'])
        self.assertEqual(r['records'][0]['wall_us'],dict(service_prepare_us=20,input_check_restore_us=60,handoff_us=20))
        self.assertEqual(r['records'][4]['selected_to_native_us'],1200)
        self.assertEqual(r['records'][5]['classification'],'NO_NATIVE_PUBLICATION_CALL')

    def test_single_lock_interleaves_metadata_and_owner_without_faking_old_order(self):
        from secure_pcm_evidence import _row
        lines=[]
        for line_ in fixture().splitlines(keepends=True):
            if b'] SERVICE_TX_PREPARE ' in line_:
                p=_row(line_,'SERVICE_TX_PREPARE','','PCM')
                exit_us=(p['slot']*10000+1420 if p['kind']==0 else 2520) if p['valid'] else 0
                line_=line_.replace(b'version=1',b'version=2').replace(f"input_exit_us={p['input_exit_us']}".encode(),f'input_exit_us={exit_us}'.encode()).replace(b'irq=0',b'scope=input-freeze-inside-native-owner irq=0')
            if b'] SERVICE_REJECT_NATIVE ' in line_ and b'flags=1 ' in line_:
                line_=line_.replace(b'locked_us=2501',b'locked_us=2501 eligible_us=2540')
            lines.append(line_)
        raw=b''.join(lines);r=preparation_observation(raw,7,19,2)
        self.assertTrue(r['observation_pass'],r)
        q=r['records'][0];self.assertEqual(q['partition_end'],'input_freeze')
        self.assertEqual(q['wall_us'],dict(service_prepare_us=20,input_forward_us=80,native_lock_wait_us=1,input_freeze_us=19))
        self.assertEqual(q['selected_to_eligible_us'],180)
        self.assertFalse(preparation_observation(raw,7,19,1)['observation_pass'])
        for bad in (raw.replace(b'input_exit_us=1420',b'input_exit_us=1400',1),
                    raw.replace(b'input_exit_us=1420',b'input_exit_us=1481',1),
                    raw.replace(b'input_exit_us=1420',b'input_exit_us=0',1),
                    raw.replace(b'scope=input-freeze-inside-native-owner',b'scope=task-wall-includes-IRQ-restore',1)):
            self.assertFalse(preparation_observation(bad,7,19,2)['observation_pass'])

    def test_missing_duplicate_stale_invalid_or_backward_is_not_evidence(self):
        raw=fixture();p=next(l for l in raw.splitlines(keepends=True) if b'SERVICE_TX_PREPARE ' in l)
        for bad in (raw.replace(p,b''),raw+p,
                    raw.replace(p,p.replace(b'parent=7',b'parent=8')),
                    raw.replace(p,p.replace(b'generation=19',b'generation=18')),
                    raw.replace(p,p.replace(b'ticket=10',b'ticket=11')),
                    raw.replace(p,p.replace(b'kind=0',b'kind=2')),
                    raw.replace(p,p.replace(b'version=1',b'version=2')),
                    raw.replace(p,p.replace(b'input_enter_us=1320',b'input_enter_us=0')),
                    raw.replace(p,p.replace(b'input_exit_us=1380',b'input_exit_us=1500')),
                    raw.replace(p,p.replace(b'clocks=2',b'clocks=1')),
                    raw.replace(p,p.replace(b'irq=0',b'irq=1')),
                    raw.replace(b'ticket=101 read=-3 valid=0 input_enter_us=0',b'ticket=101 read=-3 valid=0 input_enter_us=1'),
                    raw.replace(b'flags=15 result=0',b'flags=15 result=-4',1)):
            with self.subTest(bad=bad[-300:]):self.assertFalse(preparation_observation(bad,7,19,1)['observation_pass'])

    def test_typed_selection_and_legacy_absence(self):
        b=selected_relay()
        self.assertEqual(periodic_body_profile(dict(b,pcm_tx_prepare_version=1))['tx_prepare_version'],1)
        self.assertEqual(periodic_body_profile(b)['tx_prepare_version'],0)
        for v in (True,2,'1',None):
            with self.assertRaises(ValueError):periodic_body_profile(dict(b,pcm_tx_prepare_version=v))
            self.assertFalse(preparation_observation(fixture(),7,19,v)['observation_pass'])
        self.assertFalse(preparation_observation(fixture(),7,19,0)['observation_pass'])
        self.assertTrue(preparation_observation(b'',7,19,0)['observation_pass'])
