import unittest
from source_distribution_evidence import observation,policy
from pcm_profile import periodic_body_capture_profile
from test_source_handoff import selected


class SourceDistributionTests(unittest.TestCase):
    def fixture(self):
        windows=[dict(parent=7,generation=i+1) for i in range(2)]
        transport=[dict(tx_attempts=4) for _ in range(2)]
        budgets=[];phases=[];sources=[]
        for i in range(2):
            budgets.append(dict(version=1,index=i,parent=7,generation=i+1,result=0,jobs=5,complete=3,partial=2,invalid=0,saturated=0,total_us=6300,irq=0,scope='due-to-Host-exit-existing-stamps'))
            sources.append(dict(version=2,index=i,generation=i+1,generated=5,first_index=0,last_index=4,first_us=100000,last_us=140000,stop_observed_us=200000,stop_kind=2,clock_errors=0,irq=0,scope='actual-generation-completion-local'))
            for p in range(6):
                value=(p+1)*100;b=1 if value<250 else 2 if value<500 else 3
                phases.append(dict(version=1,index=i,parent=7,generation=i+1,phase=p,count=3,sum_us=value*3,min_us=value,max_us=value,irq=0,scope='local-wall-not-CPU-or-IRQ-cause',**{'b'+str(j):3 if j==b else 0 for j in range(8)}))
        return budgets,phases,sources,windows,transport

    def encode(self,b,p,s):
        return ''.join('[AUDIOPCM] '+t+' '+' '.join(f'{k}={v}' for k,v in r.items())+'\n' for t,rr in [('CYCLE_SOURCE_BUDGET',b),('CYCLE_SOURCE_PHASE',p),('CYCLE_SOURCE',s)] for r in rr).encode()

    def test_populations_and_legacy(self):
        b,p,s,w,t=self.fixture();raw=self.encode(b,p,s);q=observation(raw,w,t,1)
        self.assertTrue(q['observation_pass']);self.assertFalse(q['complete_population'])
        self.assertFalse(observation(raw,w,t,0)['observation_pass']);self.assertTrue(observation(b'',w,t,0)['observation_pass'])
        for r in b:r['jobs']=3;r['partial']=0
        for r in s:r['generated']=3
        for r in t:r['tx_attempts']=3
        self.assertTrue(observation(self.encode(b,p,s),w,t,1)['complete_population'])

    def test_bad_budget_and_cross_owner(self):
        for k,v in [('index',1),('generation',2),('parent',8),('result',-3),('jobs',6),('complete',4),('invalid',1),('saturated',1),('irq',1),('total_us',6301),('scope','CPU')]:
            b,p,s,w,t=self.fixture();b[0][k]=v
            with self.subTest(k=k):self.assertFalse(observation(self.encode(b,p,s),w,t,1)['observation_pass'])
        b,p,s,w,t=self.fixture();t[0]['tx_attempts']=6
        self.assertFalse(observation(self.encode(b,p,s),w,t,1)['observation_pass'])

    def test_bad_phase_bounds_and_bins(self):
        for k,v in [('phase',1),('index',1),('count',2),('parent',8),('generation',2),('sum_us',301),('min_us',400),('max_us',99),('b1',2),('b7',1),('irq',1),('scope','RF'),('sum_us',2**64)]:
            b,p,s,w,t=self.fixture();p[0][k]=v
            with self.subTest(k=k):self.assertFalse(observation(self.encode(b,p,s),w,t,1)['observation_pass'])

    def test_no_missing_duplicate_or_reordered_records(self):
        b,p,s,w,t=self.fixture()
        for q in (p[:-1],p+[p[0]],[p[1],p[0]]+p[2:]):
            self.assertFalse(observation(self.encode(b,q,s),w,t,1)['observation_pass'])
        self.assertFalse(observation(self.encode(b+b[:1],p,s),w,t,1)['observation_pass'])
        self.assertFalse(observation(self.encode(b,p,s)+b'[AUDIOPCM] CYCLE_SOURCE_PHASE broken\n',w,t,1)['observation_pass'])

    def test_paired_policy(self):
        b=dict(selected(),pcm_relay_source_version=1,pcm_post_phase_version=1,pcm_source_job_version=2,pcm_source_distribution_version=1)
        self.assertEqual(policy(b),1)
        for k in ('pcm_body_restart_version','pcm_relay_source_version','pcm_post_phase_version','pcm_source_job_version'):
            with self.subTest(k=k),self.assertRaises(ValueError):policy(dict(b,**{k:0}))
        for v in (True,-1,2,'1',None):
            with self.subTest(v=v),self.assertRaises(ValueError):policy(dict(b,pcm_source_distribution_version=v))
            with self.assertRaises(ValueError):observation(b'',[],[],v)
        from test_relay_source import selected_relay
        a=dict(selected_relay(1),pcm_post_phase_version=1,pcm_source_distribution_version=1)
        other=dict(selected_relay(2),pcm_post_phase_version=1,pcm_source_distribution_version=1)
        periodic_body_capture_profile({'23121301':a,'23121305':other})
        # Normal paired owner versions are checked before any RF operation.
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':dict(other,pcm_source_distribution_version=0)})


if __name__=='__main__':unittest.main()
