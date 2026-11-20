import unittest
from tx_clock_evidence import observation,miss


def line(tag,**values):
    return ('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in values.items())+'\r\n').encode()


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
