import unittest
from source_clock_evidence import compare,observation,sample_window,placement_observation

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

class DeferredTrace(unittest.TestCase):
 def data(self):
  return b'[AUDIOPCM] SOURCE_CLOCK_PLACEMENT version=1 parent=1 stream=2 deferred=1 scope=after-native-result-metadata irq=0\r\n'
 def test_explicit_marker_is_separate_from_old_continuity_and_never_performance_pass(self):
  r=placement_observation(self.data(),1,2,1);self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
  self.assertEqual(observation(fixture(),1,2,1),observation(fixture()+self.data(),1,2,1))
 def test_missing_undeclared_duplicate_wrong_owner_and_extra_fields_reject(self):
  self.assertTrue(placement_observation(b'',1,2,0)['observation_pass'])
  self.assertFalse(placement_observation(self.data(),1,2,0)['observation_pass'])
  for raw in (b'',self.data()*2,self.data().replace(b'parent=1',b'parent=2'),
      self.data().replace(b'deferred=1',b'deferred=0'),self.data().replace(b'irq=0',b'irq=1'),
      self.data().replace(b'irq=0',b'irq=0 invented=1')):
   self.assertFalse(placement_observation(raw,1,2,1)['observation_pass'])
  for value in (True,2,'1'):
   with self.assertRaises(ValueError):placement_observation(self.data(),1,2,value)
 def test_profile_pair_and_conflicting_candidates(self):
  from test_rx_controller_clock import candidate
  from pcm_profile import source_trace_defer_policy,periodic_body_profile,periodic_body_capture_profile
  a=dict(candidate(1),pcm_source_clock_diag_version=1,pcm_source_slack_version=2,
      pcm_prepared_tx_first_version=1,pcm_source_trace_defer_version=1)
  b=dict(candidate(2),node=2,**{k:a[k] for k in ('pcm_source_clock_diag_version',
      'pcm_source_slack_version','pcm_prepared_tx_first_version','pcm_source_trace_defer_version')})
  self.assertEqual(source_trace_defer_policy(a),1)
  self.assertEqual(periodic_body_profile(a)['source_trace_defer_version'],1)
  periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':b})
  for change in ({'pcm_source_trace_defer_version':True},{'pcm_source_slack_version':1},
      {'pcm_source_clock_diag_version':0},{'pcm_idle_timeout_version':1},{'pcm_publish_atomic_version':1}):
   with self.assertRaises(ValueError):source_trace_defer_policy(dict(a,**change))
  with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,pcm_source_trace_defer_version=0)})
 def test_build_selector_rejects_before_sdk_or_device_access(self):
  import build_audio,contextlib,io,json,sys,tempfile
  from pathlib import Path
  from unittest.mock import patch
  args=json.loads((Path(__file__).parent/'configs/pcm-rx-pair-diag.json').read_text())['arguments']+['--pcm-source-slack']
  class Reached(Exception):pass
  with tempfile.TemporaryDirectory() as root,patch.object(build_audio,'ROOT',Path(root)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate','--control-node','1',*args,'--pcm-source-trace-defer']):
   with self.assertRaises(Reached):build_audio.main()
  for bad in (['--pcm-source-trace-defer'],[v for v in args if v!='--pcm-source-slack']+['--pcm-source-trace-defer'],[*args,'--pcm-idle-timeout','--pcm-source-trace-defer']):
   with patch.object(sys,'argv',['build','bad',*bad]),contextlib.redirect_stderr(io.StringIO()):
    with self.assertRaises(SystemExit):build_audio.main()


class DeferredArm(unittest.TestCase):
 def data(self):
  return (b'[AUDIOPCM] SOURCE_ARM_DEFER version=1 parent=1 generation=2 deferred=598 settled=598 cancelled=0 invalid=0 saturated=0 pending=0 before_flush=0 scope=endpoint-lifetime-next-wake-only irq=0\r\n'
    b'[AUDIOPCM] SOURCE_PRIORITY parent=1 generation=2 runs=600\r\n'
    b'[AUDIOPCM] POST_FLUSH_REARM parent=1 generation=2 accepted=700 gated=4 errors=0 saturated=0\r\n')
 def test_complete(self):
  from source_clock_evidence import arm_observation
  r=arm_observation(self.data(),1,2,1);self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
 def test_missing_default_or_tampered(self):
  from source_clock_evidence import arm_observation as f
  self.assertTrue(f(b'',1,2,0)['observation_pass']);self.assertFalse(f(self.data(),1,2,0)['observation_pass']);self.assertFalse(f(b'',1,2,1)['observation_pass'])
  for a,b in ((b'pending=0',b'pending=1'),(b'before_flush=0',b'before_flush=1'),(b'settled=598',b'settled=597'),(b'deferred=598',b'deferred=0'),(b'runs=600',b'runs=597'),(b'accepted=700',b'accepted=597'),(b'invalid=0',b'invalid=1'),(b'irq=0',b'irq=1')):
   self.assertFalse(f(self.data().replace(a,b),1,2,1)['observation_pass'],a)
  self.assertFalse(f(self.data()*2,1,2,1)['observation_pass'])
 def test_cancel_and_typed(self):
  from source_clock_evidence import arm_observation as f
  self.assertTrue(f(self.data().replace(b'settled=598',b'settled=597').replace(b'cancelled=0',b'cancelled=1'),1,2,1)['observation_pass'])
  for v in (True,2,'1'):
   with self.assertRaises(ValueError):f(self.data(),1,2,v)
 def test_profile_pair_and_explicit_CLI(self):
  from test_rx_controller_clock import candidate
  from pcm_profile import periodic_body_profile,periodic_body_capture_profile
  import build_audio,contextlib,io,json,sys,tempfile
  from pathlib import Path
  from unittest.mock import patch
  a=dict(candidate(1),pcm_prepared_tx_first_version=1,pcm_defer_source_arm_version=1)
  b=dict(candidate(2),pcm_prepared_tx_first_version=1,pcm_defer_source_arm_version=1)
  self.assertEqual(periodic_body_profile(a)['defer_source_arm_version'],1)
  periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2)})
  for k,v in (('pcm_defer_source_arm_version',True),('pcm_prepared_tx_first_version',0),('pcm_relay_source_version',0),('pcm_publish_atomic_version',1),('pcm_tx_controller_first_version',1)):
   with self.assertRaises(ValueError):periodic_body_profile(dict(a,**{k:v}))
  with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2,pcm_defer_source_arm_version=0)})
  args=json.loads((Path(__file__).parent/'configs/pcm-rx-pair-diag.json').read_text())['arguments']
  class Reached(Exception):pass
  with tempfile.TemporaryDirectory() as root,patch.object(build_audio,'ROOT',Path(root)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate','--control-node','1',*args,'--pcm-defer-source-arm']):
   with self.assertRaises(Reached):build_audio.main()
  for bad in (['--pcm-defer-source-arm'],[v for v in args if v!='--pcm-prepared-tx-first']+['--pcm-defer-source-arm'],[*args,'--pcm-publish-atomic','--pcm-defer-source-arm']):
   with patch.object(sys,'argv',['build','bad',*bad]),contextlib.redirect_stderr(io.StringIO()):
    with self.assertRaises(SystemExit):build_audio.main()

 def test_actual_link_edge_guard_and_forbidden_helper(self):
  from source_clock_evidence import arm_linked
  from unittest.mock import patch
  names=('source_arm_before_flush','pcm_endpoint_poll_owned','audio_pcm_endpoint_poll_priority','audio_pcm_endpoint_rearm_after_flush','pcm_priority_pass')
  call=lambda target:[(0,'jal','ra,100 <'+target+'>')]
  code=dict(zip(names,(call('arm_stream_deadline'),call(names[0]),call('audio_pcm_endpoint_poll'),call('arm_stream_deadline'),call('audio_ws63_host_flush_submissions')+call(names[3]))))
  selected=lambda layout,asm,wanted:{n:dict(name=n,instructions=code[n]) for n in wanted}
  with patch('kernel_context_evidence.image_layout',return_value=dict(functions=[dict(name=n) for n in names])),patch('kernel_context_evidence.selected_functions',side_effect=selected):
   self.assertTrue(all(arm_linked('',None)['checks'].values()))
   code[names[0]]+=call('uapi_tcxo_get_us')
   with self.assertRaises(ValueError):arm_linked('',None)
