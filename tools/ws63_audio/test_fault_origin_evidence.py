import unittest
from fault_origin_evidence import observation,classify

def fixture(origin=1):
 t=3000000 if origin!=2 else 0;clock=int(origin!=2);pending=int(origin==3);state=5 if origin==3 else 4
 return (f'[AUDIOPCM] END fault=-8\r\n[AUDIOPCM] FIRST_FAILURE generation=2 result=-8 observed_us=3000027\r\n'
  f'[AUDIOPCM] CORE_FAULT version=1 parent=1 session=1 read=0 seen=1 generation=2 token=6 origin={origin} result=-8 state={state} operation=4 clock_valid={clock} observed_us={t} last_rx_us=2000000 streaming_since_us=1950000 poll_time_us=2999000 operation_deadline_us=3000000 irq=0\r\n'
  f'[AUDIOPCM] CORE_FAULT_RX version=1 parent=1 generation=2 accepted=65 delivered=65 highest=331 next=333 tx_used=0 rx_used=0 credits=2 pending={pending} dispatched=1 completed=0 polling=0 radio_lost=0 rebuffering=0 have_playout=1 have_highest=1 deadline_expired={pending} scope=core-first-fault-pre-cleanup-not-native-or-air irq=0\r\n').encode()
class FaultOrigin(unittest.TestCase):
 def test_tx_order_is_a_local_unclocked_poll_fault(self):
  raw=(fixture(2).replace(b'origin=2',b'origin=4').replace(b'-8',b'-11')
       .replace(b'polling=0',b'polling=1').replace(b'tx_used=0',b'tx_used=1').replace(b'credits=2',b'credits=1')
       +b'[AUDIOPCM] EVENT type=3 op=4 result=-11 state=7 sync=3 generation=2\n')
  q=classify(raw,1)
  self.assertTrue(q['observation_pass'],q)
  self.assertEqual(q['classification'],'TX_ORDER')
  self.assertFalse(q['STOP_request_pending'] or q['control_deadline_expired'] or q['full_acceptance'])
  empty=raw.replace(b'tx_used=1',b'tx_used=0').replace(b'credits=1',b'credits=2')
  for corrupt in (empty,raw.replace(b'origin=4',b'origin=5'),raw.replace(b'polling=1',b'polling=0'),
                  raw.replace(b'-11',b'-8'),raw.replace(b'clock_valid=0',b'clock_valid=1'),
                  raw.replace(b'deadline_expired=0',b'deadline_expired=1'),raw.replace(b'observed_us=0',b'observed_us=1')):
   self.assertEqual(classify(corrupt,1)['classification'],'UNKNOWN')
 def test_FAULT_STOP_fallback_is_not_a_STOP_timeout(self):
  raw=fixture().replace(b'operation=4',b'operation=3')+b'[AUDIOPCM] EVENT type=3 op=4 result=-8 state=7 sync=3 generation=2\r\n'
  q=classify(raw,1);self.assertTrue(q['observation_pass'],q)
  self.assertEqual(q['classification'],'RX_WATCHDOG');self.assertEqual(q['notification_operation_semantics'],'DEFAULT_FAULT_NOTIFICATION')
  self.assertFalse(q['STOP_request_pending']);self.assertFalse(q['control_deadline_expired']);self.assertFalse(q['full_acceptance'])
  self.assertEqual(observation(raw,1,1),observation(raw.replace(b'op=4',b'op=5'),1,1))
  for a,b in ((b'op=4',b'op=3'),(b'pending=0',b'pending=1'),(b'generation=2\r\n',b'generation=3\r\n'),
              (b'type=3 op=',b'type=0 op='),(b'result=-8 state=7',b'result=-3 state=7')):
   self.assertFalse(classify(raw.replace(a,b),1)['observation_pass'],a)
  self.assertFalse(classify(raw+raw,1)['observation_pass']);self.assertFalse(classify(raw+b'[AUDIOPCM] EVENT type=3 op=4',1)['observation_pass']);self.assertFalse(classify(fixture(),1)['observation_pass'])
  unknown=classify(fixture(),1);self.assertIsNone(unknown['STOP_request_pending']);self.assertIsNone(unknown['control_deadline_expired'])
 def test_classification_uses_setter_and_pending_not_the_word_timeout(self):
  for origin,name in ((1,'RX_WATCHDOG'),(2,'BACKEND_NOTICE'),(3,'CONTROL_TIMEOUT_RESULT')):
   raw=fixture(origin)+b'[AUDIOPCM] EVENT type=3 op=4 result=-8 state=7 sync=3 generation=2\n';q=classify(raw,1)
   self.assertTrue(q['observation_pass'],q);self.assertEqual(q['classification'],name)
   self.assertEqual(q['STOP_request_pending'],origin==3)
   self.assertEqual(q['notification_operation_semantics'],'PENDING_OPERATION' if origin==3 else 'DEFAULT_FAULT_NOTIFICATION')
  raw=fixture(3).replace(b'operation_deadline_us=3000000',b'operation_deadline_us=4000000').replace(b'deadline_expired=1',b'deadline_expired=0')+b'[AUDIOPCM] EVENT type=3 op=4 result=-8 state=7 sync=3 generation=2\n'
  q=classify(raw,1);self.assertTrue(q['observation_pass']);self.assertFalse(q['control_deadline_expired'])
  for bad in (True,False,0,-1,'1',2**32):
   with self.assertRaises(ValueError):classify(raw,bad)
 def test_readonly_CLI_does_not_enter_retained_STOP_review(self):
  import json,subprocess,sys,tempfile
  from pathlib import Path
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);build=root/'build';build.mkdir();manifest=build/'manifest.json'
   manifest.write_text(json.dumps(dict(pcm_core_fault_diag_version=1)))
   raw=b'[AUDIOPCM] BOOT fixture\n[AUDIOCTRL] BOOT fixture\n'+fixture().replace(b'operation=4',b'operation=3')+b'[AUDIOPCM] EVENT type=3 op=4 result=-8 state=7 sync=3 generation=2\n'
   uart=root/'selected.uart.bin';uart.write_bytes(raw)
   cmd=[sys.executable,str(Path(__file__).with_name('host_failure_evidence.py')),str(uart),'--build',str(build),'--parent','1','--core-origin']
   result=subprocess.run(cmd,capture_output=True,text=True);self.assertEqual(result.returncode,0,result.stderr)
   self.assertEqual(json.loads(result.stdout)['classification'],'RX_WATCHDOG')
   for bad in (0,True,None,'1'):
    manifest.write_text(json.dumps(dict(pcm_core_fault_diag_version=bad)))
    self.assertEqual(subprocess.run(cmd,capture_output=True).returncode,1)
   self.assertEqual(subprocess.run(cmd+['--source-prefix-budget'],capture_output=True).returncode,2)
 def test_actual_setters_and_deadline_distinction(self):
  for origin in (1,2,3):
   r=observation(fixture(origin),1,1);self.assertTrue(r['observation_pass'],r);self.assertTrue(r['core_origin_available']);self.assertFalse(r['full_acceptance'])
  data=fixture(3).replace(b'operation_deadline_us=3000000',b'operation_deadline_us=4000000').replace(b'deadline_expired=1',b'deadline_expired=0')
  self.assertTrue(observation(data,1,1)['observation_pass'])
 def test_unexercised_legacy_and_missing(self):
  self.assertTrue(observation(b'',1)['observation_pass']);self.assertFalse(observation(fixture(),1)['observation_pass'])
  normal=b'[AUDIOPCM] END fault=0\n[AUDIOPCM] FIRST_FAILURE generation=0 result=0 observed_us=0\n'
  r=observation(normal,1,1);self.assertTrue(r['observation_pass']);self.assertFalse(r['exercised']);self.assertFalse(r['core_origin_available'])
  self.assertFalse(observation(b'',1,1)['observation_pass']);self.assertFalse(observation(fixture()*2,1,1)['observation_pass'])
 def test_no_forged_clock_owner_age_or_state(self):
  for a,b in ((b'parent=1',b'parent=2'),(b'seen=1',b'seen=0'),(b'origin=1',b'origin=4'),(b'last_rx_us=2000000',b'last_rx_us=2000001'),(b'clock_valid=1',b'clock_valid=0'),(b'observed_us=3000000',b'observed_us=3000028'),(b'rx_used=0',b'rx_used=13'),(b'credits=2',b'credits=1'),(b'accepted=65',b'accepted=64'),(b'irq=0',b'irq=1')):
   self.assertFalse(observation(fixture().replace(a,b),1,1)['observation_pass'],a)
  for v in (True,2,'1'):
   with self.assertRaises(ValueError):observation(fixture(),1,v)
 def test_explicit_unavailable_is_not_known_origin(self):
  data=(b'[AUDIOPCM] END fault=-3\n[AUDIOPCM] FIRST_FAILURE generation=2 result=-3 observed_us=3000027\n'
   b'[AUDIOPCM] CORE_FAULT version=1 parent=1 session=1 read=-4 seen=0 generation=0 token=0 origin=0 result=0 state=0 operation=0 clock_valid=0 observed_us=0 last_rx_us=0 streaming_since_us=0 poll_time_us=0 operation_deadline_us=0 irq=0\n'
   b'[AUDIOPCM] CORE_FAULT_RX version=1 parent=1 generation=0 accepted=0 delivered=0 highest=0 next=0 tx_used=0 rx_used=0 credits=0 pending=0 dispatched=0 completed=0 polling=0 radio_lost=0 rebuffering=0 have_playout=0 have_highest=0 deadline_expired=0 scope=core-first-fault-pre-cleanup-not-native-or-air irq=0\n')
  r=observation(data,1,1);self.assertTrue(r['observation_pass'],r);self.assertFalse(r['core_origin_available'])
  self.assertFalse(observation(data.replace(b'accepted=0',b'accepted=1'),1,1)['observation_pass'])
 def test_paired_typed_profile(self):
  from test_rx_controller_clock import candidate
  from pcm_profile import periodic_body_profile,periodic_body_capture_profile
  a=dict(candidate(1),pcm_core_fault_diag_version=1);b=dict(candidate(2),pcm_core_fault_diag_version=1)
  self.assertEqual(periodic_body_profile(a)['core_fault_diag_version'],1)
  periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2)})
  for v in (True,2,'1'):
   with self.assertRaises(ValueError):periodic_body_profile(dict(a,pcm_core_fault_diag_version=v))
  with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2,pcm_core_fault_diag_version=0)})
