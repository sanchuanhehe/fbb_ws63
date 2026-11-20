"""Fixed original callback metadata; modeled input, no device/air evidence."""
import copy
import unittest
from unittest.mock import patch
from event_fence_evidence import anomaly,anomaly_linked,cancel_trace,cancel_linked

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
 def test_historical_inline_context_link_audit_remains_supported(self):
  ret=[(0,'ret','')];call=lambda n:[(0,'jal','ra,100 <'+n+'>')]
  code={'event_anomaly_enter':ret,'ws63_native_iob_event_enter':call('event_anomaly_enter'),'ws63_native_iob_event_leave':call('ws63_native_event_complete'),'ws63_native_iob_event_anomaly_read':ret,'event_anomaly_report':call('ws63_native_iob_event_anomaly_read')}
  layout=dict(functions=[dict(name=n) for n in code])
  with patch('kernel_context_evidence.image_layout',return_value=layout),patch('kernel_context_evidence.selected_functions',return_value={n:dict(instructions=v) for n,v in code.items()}):
   result=anomaly_linked('legacy','fixture');self.assertTrue(all(result['checks'].values()));self.assertNotIn('shared_context',result['checks'])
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
  code={'event_anomaly_enter':call('event_snapshot_context'),'event_snapshot_context':ret,'ws63_native_iob_event_enter':call('event_anomaly_enter'),'ws63_native_iob_event_leave':call('ws63_native_event_complete'),'ws63_native_iob_event_anomaly_read':ret,'event_anomaly_report':call('ws63_native_iob_event_anomaly_read')}
  layout=dict(functions=[dict(name=n) for n in code])
  with patch('kernel_context_evidence.image_layout',return_value=layout),patch('kernel_context_evidence.selected_functions',return_value={n:dict(instructions=v) for n,v in code.items()}):self.assertTrue(all(anomaly_linked('fixture','fixture-root')['checks'].values()))
  for bad in ('uapi_tcxo_get_us','osal_printk','fsm_send_basic_msg'):
   modified=copy.deepcopy(code);modified['event_anomaly_enter']=call(bad)
   with patch('kernel_context_evidence.image_layout',return_value=layout),patch('kernel_context_evidence.selected_functions',return_value={n:dict(instructions=v) for n,v in modified.items()}),self.assertRaises(ValueError):anomaly_linked('fixture','fixture-root')

def cancel_fixture(exercised=True):
 f=dict(version=1,parent=7,child=2,role=0,handle=1,installation=3,result=0,next=6,settled=6,normal=4 if exercised else 6,late=0,skipped=0,cancelled=2 if exercised else 0,active=0,fault=0,pending=0,completed=0,irq=0)
 h=dict(version=1,parent=7,child=2,role=0,handle=1,installation=3,result=0,seen=2 if exercised else 0,used=2 if exercised else 0,capacity=2,omitted=0,saturated=0,cpu_time_valid=0,irq=0)
 data=line('NATIVE_EVENT_FENCE',f)+line('NATIVE_CANCEL_SCOPE',h)
 if exercised:
  for slot in (0,1):
   group=2+slot*2
   r=dict(version=1,slot=slot,parent=7,installation=3,role=0,handle=1,ordinal=slot+1,kind=3,valid=1,completed=1,event=group,group=group,group_valid=1,next=group,settled=group,pending=0,completed_before=0,active_before=0,active_after=0,original_result=0,adapter_result=0,info_word0=1200+slot*80,env80=slot,irq=0)
   c=dict(version=1,slot=slot,parent=7,installation=3,program_event=group-1,local=1000+slot*80,fine=20,remote=1000+slot*80,matched=0,map_valid=1,revision=2,effective=1000,reference=5,age_us=100,lease_sequence=1,lease_held=0,lease_intent=0,map='ffffffffffffffffff0f',irq=0)
   data+=line('NATIVE_CANCEL',r)+line('NATIVE_CANCEL_CONTEXT',c)
 return data

class NativeCancelTrace(unittest.TestCase):
 def test_two_program_receipts_are_not_completion_or_PCM_result(self):
  for used in (False,True):
   r=cancel_trace(cancel_fixture(used),7,2,0,1);self.assertTrue(r['observation_pass'],r)
   self.assertEqual(len(r['samples']),2 if used else 0);self.assertFalse(r['full_acceptance'])
  r=cancel_trace(cancel_fixture(),7,2,0,1)
  self.assertFalse(r['samples'][0]['native_stop_bit_set']);self.assertTrue(r['samples'][1]['native_stop_bit_set'])
  self.assertTrue(all(not q['CPU_time_available'] for q in r['samples']))
 def test_wrap_and_capacity_overflow_are_explicit(self):
  d=cancel_fixture().replace(b'next=6 settled=6 normal=4',b'next=65542 settled=65542 normal=65540')
  for group in (2,4):
   d=d.replace(f'group={group} group_valid=1 next={group} settled={group}'.encode(),f'group={group+65536} group_valid=1 next={group+65536} settled={group+65536}'.encode())
  self.assertTrue(cancel_trace(d,7,2,0,1)['observation_pass'])
  d=cancel_fixture().replace(b'next=6 settled=6 normal=4',b'next=7 settled=7 normal=4').replace(b'cancelled=2',b'cancelled=3').replace(b'seen=2',b'seen=3').replace(b'omitted=0',b'omitted=1')
  r=cancel_trace(d,7,2,0,1);self.assertTrue(r['checks']['bounded_counts']);self.assertFalse(r['observation_pass']);self.assertFalse(r['all_cancellations_captured'])
 def test_missing_duplicate_owner_bad_receipt_and_unselected_reject(self):
  d=cancel_fixture();self.assertTrue(cancel_trace(b'',7,2,0,0)['observation_pass']);self.assertFalse(cancel_trace(d,7,2,0,0)['observation_pass'])
  for old,new in ((b'seen=2',b'seen=1'),(b'completed=1',b'completed=0'),(b'original_result=0',b'original_result=-7'),(b'adapter_result=0',b'adapter_result=-1'),(b'cpu_time_valid=0',b'cpu_time_valid=1'),(b'saturated=0',b'saturated=1'),(b'ordinal=2',b'ordinal=1'),(b'kind=3',b'kind=1'),(b'group=2',b'group=3'),(b'pending=0 completed_before=0 active_before=0',b'pending=1 completed_before=0 active_before=1'),(b'matched=0',b'matched=1'),(b'env80=0',b'env80=4294967296'),(b'used=2',b'used=3')):
   self.assertFalse(cancel_trace(d.replace(old,new),7,2,0,1)['observation_pass'],old)
  self.assertFalse(cancel_trace(d+d,7,2,0,1)['observation_pass']);self.assertFalse(cancel_trace(d,8,2,0,1)['observation_pass'])
  self.assertFalse(cancel_trace(d.replace(b'[AUDIOCTRL] NATIVE_CANCEL version=1 slot=1',b'[AUDIOCTRL] WRONG version=1 slot=1'),7,2,0,1)['observation_pass'])
  for version in (True,'1',2):
   with self.assertRaises(ValueError):cancel_trace(d,7,2,0,version)
 def test_profile_pair_keeps_legacy_default_and_old_anomaly_criterion(self):
  from test_rx_controller_clock import candidate
  from pcm_profile import periodic_body_profile,periodic_body_capture_profile
  a=dict(candidate(1),native_cancel_trace_version=1);b=dict(candidate(2),native_cancel_trace_version=1)
  self.assertEqual(periodic_body_profile(a)['native_cancel_trace_version'],1)
  self.assertNotIn('native_cancel_trace_version',periodic_body_profile(candidate(1)))
  periodic_body_capture_profile({'23121301':a,'23121305':b})
  with self.assertRaises(ValueError):periodic_body_profile(dict(a,native_cancel_trace_version=True))
  with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':dict(b,native_cancel_trace_version=0)})
  f,h,c=fixture(False);f.update(normal=3,cancelled=2)
  self.assertFalse(anomaly(data((f,h,c)),7,2,0,1)['all_native_events_normal'])
 def test_link_edges_and_all_capture_helpers_have_no_extra_clock_dispatch(self):
  ret=[(0,'ret','')];call=lambda name:[(0,'jal','ra,100 <'+name+'>')]
  code={'cancel_observation_enter':call('event_snapshot_context'),'cancel_observation_leave':ret,'event_snapshot_context':ret,'evt_task_gle_iob_cancel_cbk':call('native_evt_task_gle_iob_cancel_cbk')+call('cancel_observation_enter')+call('cancel_observation_leave'),'ws63_native_iob_cancel_read':ret,'cancel_report':call('ws63_native_iob_cancel_read')}
  layout=dict(functions=[dict(name=n) for n in code])
  def audit(q):
   with patch('kernel_context_evidence.image_layout',return_value=layout),patch('kernel_context_evidence.selected_functions',return_value={n:dict(instructions=v) for n,v in q.items()}):return cancel_linked('fixture','fixture-root')
  self.assertTrue(all(audit(code)['checks'].values()))
  for target in ('cancel_observation_enter','cancel_observation_leave','event_snapshot_context'):
   for bad in ('uapi_tcxo_get_us','osal_printk','fsm_send_basic_msg'):
    q=copy.deepcopy(code);q[target]+=call(bad)
    with self.assertRaises(ValueError):audit(q)

if __name__=='__main__':unittest.main()
