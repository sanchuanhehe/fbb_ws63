"""Owner-domain routing; actual receipts replayed independently from hardware."""
import unittest
from unittest.mock import patch
import test_parameter_evidence as fixtures
from test_relay_source import selected_relay
from service_timing_evidence import periodic_body_rx_chain_observation as observe

class RetainedBodyChain(unittest.TestCase):
    def fixture(self):
        data,_,f,c=fixtures.AdmissionChain.fixture()
        failure=f['failure'];failure['observation_pass']=True
        failure['records']['failures'][0]['group']=9
        data+=b'[AUDIOPCM] RX_IDENTITY_SCOPE generation=91 origin=0 irq=0\n'
        data+=b'[AUDIOCTRL] SERVICE_CHANNEL_READY wire='+b'00'*56+b'\n'
        native=dict(observation_pass=True,records=dict(CYCLE_NATIVE=[dict(parent=91,generation=1,native_epoch=4,rx_epoch=11),dict(parent=91,generation=2,native_epoch=4,rx_epoch=12)]))
        windows=dict(observation_pass=True,records=dict(CYCLE_TIME=[dict(generation=1),dict(generation=2)]))
        return data,failure,c['child_install'],native,windows
    def run_chain(self,*,owner=2,mutate=lambda n:None,stream=2):
        data,f,c,n,w=self.fixture();mutate(n)
        wire={d+'_'+k:1 for d in ('first','second') for k in ('new_packets','flush')}
        with patch('wake_budget_evidence.r1_failure_observation',return_value=f) as verify,patch(
            'secure_pcm_evidence.child_install_observation',return_value=c),patch(
            'parameter_evidence.decode_wire',return_value=wire),patch(
            'pcm_restart_evidence.cycle_native_observation',return_value=n),patch(
            'pcm_restart_evidence.cycle_time_observation',return_value=w):
            q=observe(data,selected_relay(),91,stream,4,0,owner_revision=owner)
            if owner==2 and q['observation_pass']:self.assertEqual(verify.call_args.kwargs,dict(owner_revision=2,expected_cycles=2))
            return q
    def test_first_stream_uses_explicit_native_to_RX_archive_and_keeps_legacy_FAIL(self):
        r=self.run_chain();self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['owner_semantics_version'],2)
        self.assertEqual((r['rows'][0]['record']['generation'],r['rows'][0]['native_epoch'],r['rows'][0]['record']['native_rx_epoch']),(1,4,11))
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['all_failure_causes_proven'])
        self.assertFalse(self.run_chain(owner=1)['observation_pass'])
    def test_rejects_missing_or_changed_archive_and_wrong_final_owner(self):
        for mutate in (lambda n:n.update(observation_pass=False),
            lambda n:n['records']['CYCLE_NATIVE'][0].update(rx_epoch=4),
            lambda n:n['records']['CYCLE_NATIVE'][0].update(native_epoch=11),
            lambda n:n['records']['CYCLE_NATIVE'][0].update(parent=92),
            lambda n:n['records']['CYCLE_NATIVE'].pop()):
            self.assertFalse(self.run_chain(mutate=mutate)['observation_pass'])
        self.assertFalse(self.run_chain(stream=1)['observation_pass'])
        self.assertFalse(self.run_chain(owner=True)['observation_pass'])

if __name__=='__main__':unittest.main()
