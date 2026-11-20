"""Fixed original callback metadata; modeled input, no device/air evidence."""
import copy
import unittest
from unittest.mock import patch
from event_fence_evidence import anomaly,anomaly_linked

def line(tag,row):return ('[AUDIOCTRL] '+tag+' '+' '.join(f'{k}={v}' for k,v in row.items())+'\r\n').encode()
def fixture(exercised=True):
 f=dict(version=1,parent=7,child=2,role=0,handle=1,installation=3,result=0,next=5,settled=5,normal=4 if exercised else 5,late=int(exercised),skipped=0,cancelled=0,active=0,fault=0,pending=0,completed=0,irq=0)
 h=dict(version=1,parent=7,role=0,handle=1,installation=3,result=0,seen=int(exercised),capacity=1,omitted=0,saturated=0,valid=int(exercised),completed=int(exercised),kind=int(exercised),event=3 if exercised else 0,group=3 if exercised else 0,group_valid=int(exercised),next=4 if exercised else 0,settled=3 if exercised else 0,pending=int(exercised),completed_before=0,active_before=int(exercised),native_result=0,active_after=0,cpu_time_valid=0,irq=0)
 c=dict(version=1,parent=7,installation=3,captured_parent=7,captured_installation=3,captured_role=0,captured_handle=1,program_event=3,local=1234,fine=20,remote=5678,matched=1,map_valid=1,revision=2,effective=1000,reference=5,age_us=100,lease_sequence=1,lease_held=1,lease_intent=1,map='ffffffffffffffffff0f',scope='last-program-snapshot-not-callback-time',irq=0)
 if not exercised:
  for k in c:
   if k not in ('version','parent','installation','scope','map','irq'):c[k]=0
  c['map']='00000000000000000000'
 return f,h,c

def data(f):return b''.join(line(t,r) for t,r in zip(('NATIVE_EVENT_FENCE','NATIVE_EVENT_ANOMALY','NATIVE_EVENT_ANOMALY_CONTEXT'),f))

class NativeEventAnomaly(unittest.TestCase):
 def test_normal_zero_record_and_first_non_normal_are_not_qualification(self):
  for exercised in (False,True):
   r=anomaly(data(fixture(exercised)),7,2,0,1);self.assertTrue(r['observation_pass'],r)
   self.assertEqual(r['exercised'],exercised);self.assertEqual(r['all_native_events_normal'],not exercised)
   self.assertFalse(r['callback_CPU_time_available']);self.assertFalse(r['full_acceptance'])
  self.assertTrue(anomaly(b'',7,2,0,0)['observation_pass'])
  self.assertFalse(anomaly(data(fixture()),7,2,0,0)['observation_pass'])
 def test_exact_owner_wrap_and_explicit_unmatched_program_snapshot(self):
  f,h,c=fixture();f.update(next=65541,settled=65541,normal=65540);h.update(group=65539,settled=65539,next=65540)
  r=anomaly(data((f,h,c)),7,2,0,1);self.assertTrue(r['observation_pass'],r);self.assertEqual(r['record']['event'],3)
  c.update(matched=0,program_event=4);r=anomaly(data((f,h,c)),7,2,0,1)
  self.assertTrue(r['observation_pass']);self.assertFalse(r['program_context_matches'])
 def test_missing_duplicate_wrong_generation_result_or_counter_fails_closed(self):
  raw=data(fixture());row=line('NATIVE_EVENT_ANOMALY',fixture()[1])
  for bad in (raw.replace(row,b''),raw+row,raw.replace(b'captured_parent=7',b'captured_parent=8'),raw.replace(b'cpu_time_valid=0',b'cpu_time_valid=1'),raw.replace(b'group=3',b'group=2'),raw.replace(b'saturated=0',b'saturated=1'),raw.replace(b'seen=1',b'seen=2'),raw.replace(b'completed=1',b'completed=0'),raw.replace(b'matched=1',b'matched=2'),raw.replace(b'next=4',b'next=2'),raw.replace(b'active_before=1',b'active_before=2')):
   self.assertFalse(anomaly(bad,7,2,0,1)['observation_pass'])
  for version in (True,2,'1'):
   with self.assertRaises(ValueError):anomaly(raw,7,2,0,version)
 def test_profile_pair_and_linked_capture_boundaries(self):
  from test_rx_controller_clock import candidate
  from pcm_profile import periodic_body_profile,periodic_body_capture_profile
  a=dict(candidate(1),native_event_anomaly_version=1);b=dict(candidate(2),native_event_anomaly_version=1)
  self.assertEqual(periodic_body_profile(a)['native_event_anomaly_version'],1)
  periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2)})
  with self.assertRaises(ValueError):periodic_body_profile(dict(a,native_event_anomaly_version=True))
  with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2,native_event_anomaly_version=0)})
  ret=[(0,'ret','')];call=lambda name:[(0,'jal','ra,100 <'+name+'>')]
  code={'event_anomaly_enter':ret,'ws63_native_iob_event_enter':call('event_anomaly_enter'),'ws63_native_iob_event_leave':call('ws63_native_event_complete'),'ws63_native_iob_event_anomaly_read':ret,'event_anomaly_report':call('ws63_native_iob_event_anomaly_read')}
  layout=dict(functions=[dict(name=n) for n in code])
  with patch('kernel_context_evidence.image_layout',return_value=layout),patch('kernel_context_evidence.selected_functions',return_value={n:dict(instructions=v) for n,v in code.items()}):self.assertTrue(all(anomaly_linked('fixture','fixture-root')['checks'].values()))
  for bad in ('uapi_tcxo_get_us','osal_printk','fsm_send_basic_msg'):
   modified=copy.deepcopy(code);modified['event_anomaly_enter']=call(bad)
   with patch('kernel_context_evidence.image_layout',return_value=layout),patch('kernel_context_evidence.selected_functions',return_value={n:dict(instructions=v) for n,v in modified.items()}),self.assertRaises(ValueError):anomaly_linked('fixture','fixture-root')

if __name__=='__main__':unittest.main()
