import unittest
from fault_origin_evidence import observation

def fixture(origin=1):
 t=3000000 if origin!=2 else 0;clock=int(origin!=2);pending=int(origin==3);state=5 if origin==3 else 4
 return (f'[AUDIOPCM] END fault=-8\r\n[AUDIOPCM] FIRST_FAILURE generation=2 result=-8 observed_us=3000027\r\n'
  f'[AUDIOPCM] CORE_FAULT version=1 parent=1 session=1 read=0 seen=1 generation=2 token=6 origin={origin} result=-8 state={state} operation=4 clock_valid={clock} observed_us={t} last_rx_us=2000000 streaming_since_us=1950000 poll_time_us=2999000 operation_deadline_us=3000000 irq=0\r\n'
  f'[AUDIOPCM] CORE_FAULT_RX version=1 parent=1 generation=2 accepted=65 delivered=65 highest=331 next=333 tx_used=0 rx_used=0 credits=2 pending={pending} dispatched=1 completed=0 polling=0 radio_lost=0 rebuffering=0 have_playout=1 have_highest=1 deadline_expired={pending} scope=core-first-fault-pre-cleanup-not-native-or-air irq=0\r\n').encode()
class FaultOrigin(unittest.TestCase):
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
