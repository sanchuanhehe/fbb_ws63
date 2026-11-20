import unittest
from source_clock_evidence import compare,observation,sample_window

def line(name,row):
 return ('[AUDIOPCM] '+name+' '+' '.join(f'{k}={v}' for k,v in row.items())+'\r\n').encode()

def fixture():
 base=dict(version=1,parent=1,stream=2,counter=100,tick=1000,earliest_us=99874,latest_us=100011,group_ticks=80,irq=0)
 scope=dict(version=1,parent=1,stream=2,active=1,attempts=3,compared=3,failed=0,saturated=0,records=3,capacity=3,distinct=3,omitted=0,bad_ticket=0,bad_result=0,physical_bound=0,irq=0,scope='last-source-stream-projected-groups')
 data=line('SOURCE_CLOCK_SCOPE',scope)+line('SOURCE_CLOCK_BASE',base)+line('SERVICE_SDU_RECEIPT_SCOPE',dict(parent=1,stream=2,assigned=3))+line('SERVICE_T_WINDOW',dict(kind=1,counter=100,group=1000,earliest_us=99874,latest_us=100011))
 for slot,shift in enumerate((-500,1000,0)):
  counter=101+slot;tick=1000+(counter-100)*80;cpu=100000+(counter-100)*10000+shift
  sample=dict(version=1,slot=slot,parent=1,stream=2,ticket=slot+1,before_us=cpu,after_us=cpu+10,local=tick,remote=tick,fine=0,reference_parent=1,sequence=1,event=10+slot,ref_local=tick,ref_remote=tick,ref_fine=0,interval=80,ref_observed_us=cpu-100,role=0,irq=0)
  window=sample_window(sample,tick)
  point=dict(version=1,slot=slot,parent=1,stream=2,ticket=slot+1,counter=counter,tick=tick,earliest_us=window['earliest_us'],latest_us=window['latest_us'],generated_us=cpu-100,receipt_before_us=cpu-50,receipt_after_us=cpu-20,observed_us=cpu+20,irq=0)
  point.update(compare(base,point));data+=line('SOURCE_CLOCK_POINT',point)+line('SOURCE_CLOCK_SAMPLE',sample)
 return data

class SourceClock(unittest.TestCase):
 def test_raw_projection_independent_counts_and_extrema(self):
  r=observation(fixture(),1,2,1);self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance']);self.assertEqual(r['points'][0]['lower_us'],-637)
 def test_known_phase_is_not_clock_motion(self):
  a=dict(counter=1,tick=100,earliest_us=100000,latest_us=100140,group_ticks=80)
  b=dict(counter=2,tick=181,earliest_us=110125,latest_us=110265)
  self.assertEqual(compare(a,b),dict(expected_earliest_us=110125,expected_latest_us=110265,lower_us=-140,upper_us=140,phase_us=125))
  for groups in (300,8640000,13421773):
   b.update(counter=1+groups,tick=(100+groups*80-1)%2**30,earliest_us=100000+groups*10000-125,latest_us=100140+groups*10000-125)
   self.assertEqual(compare(a,b)['lower_us'],-140)
 def test_invalid_whole_phase_stale_range(self):
  a=dict(counter=1,tick=100,earliest_us=100000,latest_us=100140,group_ticks=80)
  for b in (dict(counter=0,tick=100,earliest_us=100000,latest_us=100140),dict(counter=1,tick=180,earliest_us=100000,latest_us=100140)):
   with self.assertRaises(ValueError):compare(a,b)
 def test_default_and_typed(self):
  self.assertTrue(observation(b'',1,2,0)['observation_pass']);self.assertFalse(observation(fixture(),1,2,0)['observation_pass'])
  for version in (True,'1',2):
   with self.assertRaises(ValueError):observation(b'',1,2,version)
 def test_missing_duplicate_tamper_and_wrong_owner(self):
  data=fixture();self.assertFalse(observation(b'',1,2,1)['observation_pass']);self.assertFalse(observation(data+data,1,2,1)['observation_pass'])
  for old,new in ((b'assigned=3',b'assigned=4'),(b'failed=0',b'failed=1'),(b'distinct=3',b'distinct=2'),(b'omitted=0',b'omitted=1'),(b'physical_bound=0',b'physical_bound=1'),(b'lower_us=-637',b'lower_us=-636'),(b'before_us=109500',b'before_us=109501'),(b'reference_parent=1',b'reference_parent=2'),(b'earliest_us=99874',b'earliest_us=99875'),(b'phase_us=0',b'phase_us=125'),(b'irq=0',b'irq=1')):
   self.assertFalse(observation(data.replace(old,new),1,2,1)['observation_pass'],old)
  self.assertFalse(observation(data,2,2,1)['observation_pass']);self.assertFalse(observation(data,1,3,1)['observation_pass'])
