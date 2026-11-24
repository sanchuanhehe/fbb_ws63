import unittest
from tx_clock_evidence import observation,miss,timeout_fallback


def line(tag,**values):
    return ('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in values.items())+'\r\n').encode()


def retired_scope(streams):
    result=b''
    for i,(attempts,accepted) in enumerate(streams):
        result+=line('CYCLE_TX_REJECT',version=1,index=i,parent=7,generation=i+1,valid=1,
                     attempts=attempts,accepted=accepted,rejected=attempts-accepted,irq=0)
    attempts,accepted=streams[-1]
    return result+line('SERVICE_TIMING_SCOPE',generation=7,source_generation=len(streams),attempts=attempts,accepted=accepted)


def fixture(route=2,result=-7,reason=2):
    scope=dict(version=1,parent=7,generation=2,calls=1,copy=int(route==1),host=int(route==2),blocked=int(route==3),host_failed=0,
        usable=0,empty=0,reference=0,age=0,pair=0,project=0,admission=0,age_limit_us=15000,span_limit_us=1000,bound_verified=0,lifetime='parent',irq=0)
    scope[('usable','empty','reference','age','pair','project','admission')[reason]]=1
    r=dict(version=1,kind=0,slot=0,parent=7,generation=2,ticket=8,route=route,copy_result=result,host_result=0 if route==2 else -2,irq=0)
    stamp=dict(version=1,kind=0,slot=0,parent=7,generation=2,token=8,result=result,reason=reason,valid=int(route==1),now_us=1000000,before_us=999900,after_us=999910,sequence=3,reference=4,current_reference=4,local=1288,seen=3,stored=3,invalid=0,irq=0)
    cap=dict(kind=0,slot=0,generation=7,source_generation=2,ticket=8,before_us=999900,after_us=999910,local=1288,observed_us=1000000,irq=0)
    ref=dict(kind=0,slot=0,generation=7,owner=7,sequence=4,role=0,observed_us=999800)
    return line('TX_CLOCK_SCOPE',**scope)+line('TX_CLOCK_ROUTE',**r)+line('TX_CLOCK_COPY',**stamp)+line('SERVICE_T_CAPTURE',**cap)+line('SERVICE_T_REFERENCE',**ref)


class TxClock(unittest.TestCase):
    def test_retained_copy_samples_keep_their_earlier_clock_bracket(self):
        from service_timing_evidence import tx_accept_prefix_observation
        scope=retired_scope([(250,120),(250,120)])
        ledger=line('TX_CLOCK_TIMEOUT_FALLBACK',version=1,parent=7,attempted=1,usable=1,published=1,
                    saturated=0,first_stream=2,first_ticket=42,first_counter=4,scope='owned-T-body-local-timer-not-air',irq=0)
        prefix=line('SERVICE_ACCEPT_FRONTIER_SCOPE',version=1,parent=7,generation=2,accepted=1,samples=1,
                    omitted=0,capacity=4,scope='task-wall-not-CPU-or-RF',irq=0)
        prefix+=line('SERVICE_ACCEPT_FRONTIER',version=1,slot=0,parent=7,generation=2,ticket=42,
                     selected_us=1260,finished_us=1400,read=0,irq=0)
        prefix+=line('SERVICE_ACCEPT_NATIVE',version=1,slot=0,generation=7,source_generation=2,ticket=42,
                     handle=1,serial=3,valid=1,flags=15,result=0,enter_us=1270,locked_us=1280,
                     eligible_us=1290,copied_us=1300,published_us=1320,unlock_us=1350,irq=0)
        prefix+=line('SERVICE_SDU_RECEIPT',version=1,kind=0,slot=0,parent=7,stream=2,ticket=42,before_us=1100,
                     after_us=1120,observed_us=1250,assigned=1,target=4,opening_us=1000,cutoff_us=1500,result=0,irq=0)
        prefix+=line('SERVICE_T_CAPTURE',kind=0,slot=0,generation=7,source_generation=2,ticket=42,current=3,
                     counter=4,observed_us=1250,before_us=900,after_us=920,local=21,remote=16,fine=20,irq=0)
        prefix+=line('SERVICE_T_REFERENCE',kind=0,slot=0,generation=7,owner=7,sequence=8,role=1,observed_us=800,irq=0)
        prefix+=line('TX_ACCEPT',slot=0,generation=7,source_generation=2,ticket=42,valid=1,copy_begin_us=1290,
                     before_us=1300,after_us=1320,deadline_us=1500,bytes=323,irq=0)
        marker=line('TX_TIMEOUT_COPY_POINT',version=1,kind=0,slot=0,parent=7,stream=2,ticket=42,query_us=1240,irq=0)
        result=tx_accept_prefix_observation(prefix+marker,7,2,1,tx_fallback=1)
        self.assertTrue(result['observation_pass'],result['errors'])
        self.assertEqual(result['records'][0]['clock_window'],dict(begin_us=1240,end_us=1250))
        self.assertEqual(result['records'][0]['clock']['after_us'],920)
        self.assertFalse(tx_accept_prefix_observation(prefix,7,2,1,tx_fallback=1)['observation_pass'])
        self.assertTrue(timeout_fallback(scope+ledger+prefix+marker,7,1,1)['observation_pass'])
        self.assertFalse(timeout_fallback(scope+ledger+prefix,7,1,1)['observation_pass'])
        for bad in (marker+marker,marker.replace(b'query_us=1240',b'query_us=112'),marker.replace(b'ticket=42',b'ticket=41')):
            self.assertFalse(timeout_fallback(scope+ledger+prefix+bad,7,1,1)['observation_pass'])

    def test_timeout_copy_only_accounts_owned_t_publications(self):
        scope=retired_scope([(250,120),(1,0)])
        marker=line('TX_CLOCK_TIMEOUT_FALLBACK',version=1,parent=7,attempted=14,usable=11,published=5,
                    saturated=0,first_stream=1,first_ticket=42,first_counter=4,
                    scope='owned-T-body-local-timer-not-air',irq=0)
        result=timeout_fallback(scope+marker,7,1,1)
        self.assertTrue(result['observation_pass'])
        self.assertEqual(result['record']['first_ticket'],42)
        self.assertEqual(result['retired_tx_totals'],dict(attempts=251,accepted=120))
        self.assertFalse(result['full_acceptance'])
        self.assertFalse(timeout_fallback(scope+marker,7,0,1)['observation_pass'])
        self.assertFalse(timeout_fallback(scope+marker,7,1,0)['observation_pass'])
        self.assertFalse(timeout_fallback(scope,7,1,1)['observation_pass'])
        self.assertFalse(timeout_fallback(scope+marker+marker,7,1,1)['observation_pass'])
        for old,new in ((b'published=5',b'published=12'),(b'usable=11',b'usable=15'),(b'attempted=14',b'attempted=252'),
                        (b'first_ticket=42',b'first_ticket=0'),(b'parent=7',b'parent=8'),(b'saturated=0',b'saturated=1'),
                        (b'first_stream=1',b'first_stream=3'),(b'first_stream=1',b'first_stream=2')):
            self.assertFalse(timeout_fallback(scope+marker.replace(old,new),7,1,1)['observation_pass'])
        for old,new in ((b'index=1',b'index=0'),(b'rejected=130',b'rejected=129'),(b'source_generation=2',b'source_generation=3')):
            self.assertFalse(timeout_fallback(scope.replace(old,new)+marker,7,1,1)['observation_pass'])

    def test_fallback(self):self.assertTrue(observation(fixture(),7,1)['observation_pass'])
    def test_copy(self):self.assertTrue(observation(fixture(1,0,0),7,1)['observation_pass'])
    def test_unknown_or_project_no_fallback(self):
        for result,reason in ((-7,5),(-3,6),(-12,6),(-4,2)):
            self.assertFalse(observation(fixture(2,result,reason),7,1)['observation_pass'])
    def test_stamp_identity(self):
        b=fixture(1,0,0)
        for old,new in ((b'current_reference=4',b'current_reference=5'),(b'token=8',b'token=9'),(b'before_us=999900',b'before_us=999000')):
            self.assertFalse(observation(b.replace(old,new,1),7,1)['observation_pass'])
    def test_duplicates_partial_undeclared(self):
        b=fixture()
        self.assertFalse(observation(b+b,7,1)['observation_pass'])
        self.assertFalse(observation(b.replace(b'route=2',b'route=x'),7,1)['observation_pass'])
        self.assertFalse(observation(b,7,0)['observation_pass'])
        self.assertTrue(observation(b'',7,0)['observation_pass'])
    def test_ledger(self):self.assertFalse(observation(fixture().replace(b'calls=1',b'calls=2'),7,1)['observation_pass'])
    def test_reason_whitelist(self):
        self.assertEqual([(r,c) for r in (-4,-7,-3) for c in range(7) if miss(r,c)],[(-4,1),(-4,4),(-7,2),(-7,3)])
    def test_typed_version(self):
        for v in (True,'1',2):
            with self.assertRaises(ValueError):observation(b'',7,v)
