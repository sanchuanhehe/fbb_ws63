"""Explicit BODY clock-provider admission and async-prefix timing boundaries."""
import re,unittest
from pcm_profile import periodic_body_profile
from test_relay_source import selected_relay
from test_tx_accept_prefix import fixture,irq_fixture
from test_wake_budget_evidence import line
from service_timing_evidence import tx_accept_prefix_observation,tx_irq_cost_observation


def selected():
    return dict(selected_relay(),pcm_controller_clock_provider_version=1,
        pcm_controller_clock_capture_version=2,pcm_body_controller_version=1,pcm_ready_project_version=1)


def trace(irq=False):
    d=irq_fixture() if irq else fixture()
    for i in range(4):
        b=i*10000
        old=f'before_us={b+1150} after_us={b+1160}'.encode()
        d=d.replace(old,f'before_us={b+900} after_us={b+910}'.encode())
        d+=line('SERVICE_T_REFERENCE',slot=i,kind=0,generation=7,
            owner=7,sequence=3,observed_us=b+500,role=0).encode()
        d+=line('SERVICE_T_CONTROLLER',version=1,kind=0,slot=i,parent=7,generation=19,token=10+i,
            result=0,reason=0,valid=1,now_us=b+1120,before_us=b+900,after_us=b+910,
            sequence=3,reference=3,current_reference=3,local=10,seen=3,stored=3,invalid=0,irq=0).encode()
    return d


class BodyController(unittest.TestCase):
    def test_manifest_selects_both_existing_versions_and_exact_body_owner(self):
        self.assertEqual(periodic_body_profile(selected())['controller_clock_provider_version'],1)
        self.assertEqual(periodic_body_profile(selected_relay())['controller_clock_provider_version'],0)
        for k,v in (('pcm_controller_clock_provider_version',True),('pcm_controller_clock_provider_version',2),
                    ('pcm_controller_clock_capture_version',1),('pcm_body_controller_version',0),
                    ('pcm_ready_project_version',0),('pcm_pre_tx_ingress_version',0)):
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):periodic_body_profile(dict(selected(),**{k:v}))
        with self.assertRaises(ValueError):periodic_body_profile(dict(selected_relay(),pcm_controller_clock_capture_version=1))

    def test_async_sample_is_not_relabelled_as_current_host_transaction(self):
        q=tx_accept_prefix_observation(trace(),7,19,1,clock_provider=1)
        self.assertTrue(q['observation_pass'],q);self.assertFalse(q['full_acceptance'])
        p=q['records'][0];self.assertLess(p['clock']['after_us'],p['receipt']['before_us'])
        self.assertEqual(p['clock_window'],dict(begin_us=1120,end_us=1200))
        self.assertEqual(p['wall_us']['receipt_to_clock'],19);self.assertEqual(p['wall_us']['clock_bracket'],80)
        self.assertEqual(p['wall_us']['clock_return'],0);self.assertEqual(sum(p['wall_us'].values()),479)
        self.assertFalse(tx_accept_prefix_observation(trace(),7,19,1)['observation_pass'])
        with self.assertRaises(ValueError):tx_accept_prefix_observation(trace(),7,19,1,clock_provider=True)
        q=tx_accept_prefix_observation(trace(True),7,19,1,clock_provider=1)
        self.assertTrue(tx_irq_cost_observation(trace(True),7,19,1,q)['observation_pass'])

    def test_missing_old_reference_bad_token_and_stale_copy_are_failures(self):
        d=trace();p=next(l for l in d.splitlines(keepends=True) if b'SERVICE_T_CONTROLLER ' in l)
        ref=next(l for l in d.splitlines(keepends=True) if b'SERVICE_T_REFERENCE ' in l)
        for bad in (d.replace(ref,b''),d+ref,d.replace(ref,ref.replace(b'generation=7',b'generation=8')),
                    d.replace(ref,ref.replace(b'owner=7',b'owner=8')),d.replace(p,b''),d+p,d.replace(p,p.replace(b'token=10',b'token=11')),
                    d.replace(p,p.replace(b'current_reference=3',b'current_reference=4')),
                    d.replace(p,p.replace(b'generation=19',b'generation=18')),
                    d.replace(p,p.replace(b'now_us=1120',b'now_us=17000')),
                    d.replace(p,p.replace(b'irq=0',b'irq=1'))):
            self.assertFalse(tx_accept_prefix_observation(bad,7,19,1,clock_provider=1)['observation_pass'])
