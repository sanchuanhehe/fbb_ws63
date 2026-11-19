"""Per-job partial identities, not attribution from aggregate count equality."""
import re
import unittest
from test_relay_source import fixture as relay_fixture,selected_relay
from test_wake_budget_evidence import line
from wake_budget_evidence import post_phase_observation,source_flush_observation,rows
from relay_source_evidence import partials
from pcm_profile import periodic_body_profile


def fixture(accepted=False):
    raw=relay_fixture(post=True,retained=True)
    if not accepted:
        raw=raw.replace(b'END submitted=600 rejected=0',b'END submitted=599 rejected=1').replace(
            b'CYCLE index=1 generation=19 submitted=600 rejected=0',b'CYCLE index=1 generation=19 submitted=599 rejected=1')
    base=post_phase_observation(raw,7,19,relay_version=1,retained_cycles=2)
    assert base['observation_pass'],base
    text=line('SOURCE_FLUSH_SCOPE',version=1,parent=7,generation=19,completed=300,profiled=299,partial=1,
        invalid=0,samples=4,capacity=4,omitted=296,max_backend_us=10,max_tx_us=10,max_rx_us=10,max_tail_us=10,
        extra_clocks=3,scope='same-source-flush-wall-not-CPU',irq=0)
    for x in base['prefix']:
        p=x['record'];b=p['flush_enter_us']
        text+=line('SOURCE_FLUSH_SAMPLE',version=1,**{k:p[k] for k in ('slot','parent','generation','post','index','ticket')},steps=3,error=0,backend_us=b+5,tx_us=b+15,rx_us=b+25,irq=0)
    for x in base['failures']:
        p=x['record'];b=p['flush_enter_us']
        text+=line('R1_SOURCE_FLUSH',version=1,**{k:p[k] for k in ('slot','post','kind','source_post','parent','generation','index','ticket')},steps=3 if p['kind'] else 0,error=0,backend_us=b+2 if b else 0,tx_us=b+4 if b else 0,rx_us=b+6 if b else 0,irq=0)
    due=base['prefix'][0]['record']['generation_enter_us']+540000
    generated=due+300
    text+=line('SOURCE_PARTIAL_SCOPE',version=1,parent=7,generation=19,seen=1,samples=1,overflow=0,capacity=4,irq=0)
    text+=line('SOURCE_PARTIAL_SAMPLE',version=1,slot=0,read=0,parent=7,generation=19,index=54,
        ticket=900 if accepted else 0,post=150,valid=1,steps=0,mask=7,result=0 if accepted else -5,
        flush_result=0,due_us=due,generated_us=generated,host_enter_us=generated+10,host_exit_us=generated+1500,irq=0)
    if not accepted:
        text+=line('SOURCE_REJECT',slot=0,generation=19,index=54,result=-5,generated_us=generated,due_us=0,irq=0)
        text+=line('RELAY_REJECT_PLAN',version=1,slot=0,parent=7,generation=19,index=54,result=-5,
            generated_us=generated,planned_us=due,irq=0)
    return raw+text.encode()


class RelayPartial(unittest.TestCase):
    def observe(self,data,version=1):
        return source_flush_observation(data,7,19,1,relay_version=1,retained_cycles=2,partial_revision=version)

    def test_exact_rejection_at_same_returned_job_not_just_same_count(self):
        r=self.observe(fixture());self.assertTrue(r['observation_pass'],r)
        self.assertFalse(r['legacy_observation_pass']);self.assertFalse(r['all_jobs_profiled'])
        self.assertTrue(r['all_accepted_jobs_profiled']);self.assertFalse(r['full_acceptance'])
        p=r['partial_identity']['records'][0]
        self.assertEqual(p['classification'],'PUBLIC_REJECTED_NO_NEW_COPY');self.assertEqual(p['record']['index'],54)
        self.assertFalse(self.observe(fixture(),0)['observation_pass'])

    def test_accepted_job_cannot_be_excused_by_a_partial_witness(self):
        r=self.observe(fixture(accepted=True));self.assertFalse(r['observation_pass'],r)
        self.assertFalse(r['all_accepted_jobs_profiled'])
        self.assertEqual(r['partial_identity']['records'][0]['classification'],'ACCEPTED_JOB_INCOMPLETE_FLUSH')

    def test_missing_conflicting_stale_or_overflow_cannot_close_by_counts(self):
        raw=fixture();p=next(l for l in raw.splitlines(keepends=True) if b'SOURCE_PARTIAL_SAMPLE ' in l)
        plan=next(l for l in raw.splitlines(keepends=True) if b'RELAY_REJECT_PLAN ' in l)
        for bad in (raw.replace(p,b''),raw+p,raw.replace(plan,b''),raw+plan,
                    raw.replace(p,p.replace(b'parent=7',b'parent=8')),raw.replace(p,p.replace(b'generation=19',b'generation=18')),
                    raw.replace(p,p.replace(b'index=54',b'index=55')),raw.replace(p,p.replace(b'valid=1',b'valid=0')),
                    raw.replace(p,p.replace(b'read=0',b'read=-4')),raw.replace(p,p.replace(b'steps=0',b'steps=3')),
                    raw.replace(b'seen=1 samples=1 overflow=0',b'seen=2 samples=1 overflow=1')):
            self.assertFalse(self.observe(bad)['observation_pass'])

    def test_typed_manifest_and_no_undeclared_records(self):
        self.assertEqual(periodic_body_profile(dict(selected_relay(),pcm_source_partial_version=1))['source_partial_version'],1)
        for value in (True,2,'1',None):
            with self.assertRaises(ValueError):periodic_body_profile(dict(selected_relay(),pcm_source_partial_version=value))
        for version in (True,2,'1',None):
            self.assertFalse(self.observe(fixture(),version)['observation_pass'])
        self.assertFalse(partials(fixture(),7,19,0)['observation_pass'])
