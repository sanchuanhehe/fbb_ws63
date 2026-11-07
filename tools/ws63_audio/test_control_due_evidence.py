"""Completed-boundary counterexamples. Models/metadata are not RF evidence."""
import unittest
from pcm_profile import campaign_profile,service_timing_policy
from test_service_timing_evidence import selected_build
from test_wake_budget_evidence import line
from relay_budget_evidence import control_due_observation
from wake_budget_evidence import host_stage_observation
from test_host_stage_evidence import stages
from unittest.mock import patch
from relay_budget_evidence import linked_control_due


def fixture(empty=False):
    return ''.join(line('CONTROL_DUE',version=1,generation=19,boundary=i,
        checks=10,runs=0 if empty else i+1,busy=0,errors=0,max_us=0 if empty else 100+i,
        scope='guarded-held-rx-no-rearm',irq=0) for i in range(2)).encode()


class ControlDueEvidence(unittest.TestCase):
    def test_two_bounded_rows_never_quality_acceptance(self):
        r=control_due_observation(fixture(),19);self.assertTrue(r['observation_pass'],r)
        self.assertTrue(r['exercised']);self.assertFalse(r['full_acceptance'])
        r=control_due_observation(fixture(True),19);self.assertTrue(r['observation_pass'],r);self.assertFalse(r['exercised'])

    def test_missing_duplicate_owner_clock_context_counts_rejected(self):
        raw=fixture();row=raw.splitlines(True)[0]
        for bad in (raw+row,raw.replace(row,b''),raw.replace(b'boundary=0',b'boundary=1'),
            raw.replace(b'generation=19',b'generation=20'),raw.replace(b'version=1',b'version=2'),
            raw.replace(b'checks=10 runs=1',b'checks=0 runs=1'),raw.replace(b'runs=1 busy=0',b'runs=1 busy=2'),
            raw.replace(b'errors=0 max_us=100',b'errors=1 max_us=100'),raw.replace(b'max_us=100',b'max_us=0'),
            raw.replace(b'irq=0',b'irq=1')):
            with self.subTest(bad=bad):self.assertFalse(control_due_observation(bad,19)['observation_pass'])

    def test_new_stage_policy_is_explicit_old_policy_cannot_claim_new_sites(self):
        raw=stages().replace(b'HOST_STAGE_POLICY version=1 sites=22',b'HOST_STAGE_POLICY version=2 sites=24')
        raw=raw.replace(b'post=11 stage=5',b'post=11 stage=23').replace(b'post=12 stage=19',b'post=12 stage=24')
        r=host_stage_observation(raw,7,19);self.assertTrue(r['observation_pass'],r)
        self.assertEqual([v['classification'] for v in r['samples']][:2],['control-after-llcp','control-after-auth'])
        for bad in (raw.replace(b'version=2 sites=24',b'version=1 sites=22'),raw.replace(b'version=2 sites=24',b'version=2 sites=22')):
            self.assertFalse(host_stage_observation(bad,7,19)['observation_pass'])

    @staticmethod
    def build():
        return dict(selected_build(),pcm_wake_budget_audit=True,pcm_source_budget_experiment=True,
            pcm_service_timing_policy=service_timing_policy(True),pcm_source_jobs_audit=True,
            pcm_r1_failures_audit=True,pcm_relay_budget_audit=True,pcm_rx_notification_audit=True,
            pcm_due_service_experiment=True,pcm_due_service_stage='entry',pcm_host_stage_version=2,
            pcm_due_priority_version=1,pcm_due_guard_trace_version=1,pcm_control_due_version=1,pcm_secure_experiment=True)

    def test_typed_pair_requires_guard_and_new_policy(self):
        b=self.build();campaign_profile({'a':b,'b':dict(b)})
        for change in ({'pcm_control_due_version':True},{'pcm_control_due_version':2},{'pcm_control_due_version':0},
            {'pcm_host_stage_version':1},{'pcm_due_priority_version':0}):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,**change)})

    def test_actual_link_boundary_witnesses_fail_closed(self):
        code={'ws63_audio_control_poll':[(10,'jal','ra,100 <ws63_native_llcp_poll>'),
            (18,'li','a0,0'),(20,'jal','ra,200 <audio_pcm_endpoint_service_control>'),(30,'jal','ra,300 <ws63_parent_auth_poll>'),
            (38,'li','a0,1'),(40,'jal','ra,200 <audio_pcm_endpoint_service_control>'),(50,'ret','')],
            'audio_pcm_endpoint_service_control':[(200,'jal','ra,400 <endpoint_due_pass>')],
            'endpoint_due_pass':[(400,'jal','ra,500 <audio_service_session_channel_poll_due>'),
                (410,'jal','ra,600 <audio_ws63_host_poll>')]}
        def audit(c):
            with patch('kernel_context_evidence.image_layout',return_value={}),patch(
                'kernel_context_evidence.selected_functions',return_value={n:dict(instructions=v) for n,v in c.items()}):
                return linked_control_due('',None)
        self.assertTrue(all(audit(code)['checks'].values()))
        for name,mutate in (('ws63_audio_control_poll',lambda c:c[1:]),('ws63_audio_control_poll',lambda c:[v for v in c if v[0]!=40]),
            ('ws63_audio_control_poll',lambda c:[(a,o,'a0,0') if a==38 else (a,o,v) for a,o,v in c]),
            ('audio_pcm_endpoint_service_control',lambda c:[]),('endpoint_due_pass',lambda c:c[:1]),
            ('audio_pcm_endpoint_service_control',lambda c:c+[(210,'jal','ra,700 <arm_stream_deadline>')])):
            bad={n:list(v) for n,v in code.items()};bad[name]=mutate(bad[name])
            with self.assertRaises(ValueError):audit(bad)

    def test_observed_auth_wrapper_requires_actual_original_flow(self):
        code={'ws63_audio_control_poll':[(10,'jal','ra,100 <ws63_native_llcp_poll>'),
            (18,'li','a0,0'),(20,'jal','ra,200 <audio_pcm_endpoint_service_control>'),
            (30,'jal','ra,700 <auth_budget_poll>'),(38,'li','a0,1'),
            (40,'jal','ra,200 <audio_pcm_endpoint_service_control>'),(50,'ret','')],
            'audio_pcm_endpoint_service_control':[(200,'jal','ra,400 <endpoint_due_pass>')],
            'endpoint_due_pass':[(400,'jal','ra,500 <audio_service_session_channel_poll_due>'),(410,'jal','ra,600 <audio_ws63_host_poll>')],
            'auth_budget_poll':[(700,'jal','ra,800 <ws63_parent_auth_budget_phase>'),
                (710,'jal','ra,810 <uapi_tcxo_get_us>'),(720,'j','820 <ws63_parent_auth_poll>')]}
        def audit(c,enabled=True):
            with patch('kernel_context_evidence.image_layout',return_value={}),patch(
                'kernel_context_evidence.selected_functions',return_value={n:dict(instructions=v) for n,v in c.items()}):
                return linked_control_due('',None,auth_budget=enabled)
        self.assertTrue(all(audit(code)['checks'].values()))
        for drop in (700,710,720):
            bad={n:list(v) for n,v in code.items()};bad['auth_budget_poll']=[v for v in bad['auth_budget_poll'] if v[0]!=drop]
            with self.assertRaises(ValueError):audit(bad)
        with self.assertRaises(ValueError):audit(code,False)
        with self.assertRaises(ValueError):linked_control_due('',None,auth_budget=1)

    def test_shared_auth_tail_is_joined_at_caller_not_tail_address(self):
        code={'ws63_audio_control_poll':[(10,'jal','ra,100 <ws63_native_llcp_poll>'),
            (18,'li','a0,0'),(20,'jal','ra,200 <audio_pcm_endpoint_service_control>'),(30,'jal','ra,64 <ws63_audio_control_poll+0x50>'),
            (38,'li','a0,1'),(40,'jal','ra,200 <audio_pcm_endpoint_service_control>'),(50,'ret',''),
            (60,'jal','ra,64 <ws63_audio_control_poll+0x50>'),(62,'ret',''),
            (100,'mv','a2,a1'),(102,'mv','a1,a0'),(104,'mv','a0,s4'),(106,'j','12c <ws63_parent_auth_poll>')],
            'audio_pcm_endpoint_service_control':[(200,'jal','ra,400 <endpoint_due_pass>')],
            'endpoint_due_pass':[(400,'jal','ra,500 <audio_service_session_channel_poll_due>'),
                (410,'jal','ra,600 <audio_ws63_host_poll>')]}
        def audit(c):
            with patch('kernel_context_evidence.image_layout',return_value={}),patch(
                'kernel_context_evidence.selected_functions',return_value={n:dict(instructions=v) for n,v in c.items()}):
                return linked_control_due('',None)
        r=audit(code);self.assertEqual(r['parent_auth'],[30]);self.assertEqual(len(r['parent_auth_outlines']),2)
        for bad_insn in ((102,'sw','a1,0(a0)'),(102,'mv','sp,a0'),(102,'jalr','a5')):
            bad={n:list(v) for n,v in code.items()};bad['ws63_audio_control_poll'][-3]=bad_insn
            with self.assertRaises(ValueError):audit(bad)
