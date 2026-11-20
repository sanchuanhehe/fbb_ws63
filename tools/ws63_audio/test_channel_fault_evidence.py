import unittest,tempfile,json,hashlib
from pathlib import Path
from channel_fault_evidence import observation,resolve_sites

def fixture(reason=3):
 dead=int(reason==1);closing=int(reason==2);fault=-6 if reason==3 else 0;observed=255 if reason<6 else 9 if reason==6 else 2
 return (f'[AUDIOPCM] END fault=-3\n'
  f'[AUDIOCTRL] CHANNEL_FIRST_FAILURE version=1 parent=1 stream=1 child=1 seen=1 site=123 result=-3 backend_at_first=0 backend_abort=49 ready=1 closing=0 working=0 receiving=1 transmitting=1 owner_active=1 parent_read=0 scope=first-channel-fail-before-mutation-no-clock irq=0\n'
  f'[AUDIOCTRL] CHANNEL_FIRST_PARENT version=1 parent=1 seen=1 reason={reason} binding_fault={fault} acb=0 dead={dead} closing={closing} role=1 observed={observed} trigger_irq=1 scope=first-controller-false-not-resampled-not-air irq=0\n').encode()
class ChannelFault(unittest.TestCase):
 def test_seven_actual_predicate_shapes_and_no_root_claim(self):
  for reason in range(1,8):
   r=observation(fixture(reason),1,1);self.assertTrue(r['observation_pass'],r);self.assertTrue(r['channel_site_available']);self.assertFalse(r['full_acceptance'])
 def test_legacy_normal_and_missing_do_not_acquire_success(self):
  self.assertTrue(observation(b'',1)['observation_pass']);self.assertFalse(observation(fixture(),1)['observation_pass'])
  r=observation(b'[AUDIOPCM] END fault=0\n',1,1);self.assertTrue(r['observation_pass']);self.assertFalse(r['exercised']);self.assertFalse(r['channel_site_available'])
  self.assertFalse(observation(b'[AUDIOPCM] END fault=-3\n',1,1)['observation_pass']);self.assertFalse(observation(fixture()*2,1,1)['observation_pass'])
 def test_reject_wrong_owner_short_circuit_or_overwritten_site(self):
  for a,b in ((b'parent=1',b'parent=2'),(b'ready=1',b'ready=2'),(b'site=123',b'site=0'),(b'reason=3',b'reason=8'),(b'binding_fault=-6',b'binding_fault=0'),(b'observed=255',b'observed=7'),(b'backend_at_first=0',b'backend_at_first=48'),(b'trigger_irq=1',b'trigger_irq=2'),(b'irq=0',b'irq=1')):
   self.assertFalse(observation(fixture().replace(a,b),1,1)['observation_pass'],a)
 def test_parent_unavailable_keeps_channel_site_without_guessing_predicate(self):
  d=fixture().replace(b'parent_read=0',b'parent_read=-4');i=d.index(b'[AUDIOCTRL] CHANNEL_FIRST_PARENT')
  d=d[:i]+b'[AUDIOCTRL] CHANNEL_FIRST_PARENT version=1 parent=0 seen=0 reason=0 binding_fault=0 acb=0 dead=0 closing=0 role=0 observed=0 trigger_irq=0 scope=first-controller-false-not-resampled-not-air irq=0\n'
  self.assertTrue(observation(d,1,1)['observation_pass']);self.assertFalse(observation(d.replace(b'seen=0 reason=0',b'seen=1 reason=0'),1,1)['observation_pass'])
 def test_site_resolution_uses_hashed_saved_sources(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);files={}
   for path,call in [('platform/ws63_service_channel.c','fail'),('app/audio_session_backend.c','fault')]:
    p=root/'source'/path;p.parent.mkdir(parents=True);p.write_text('line1\nreturn '+call+'(s,r);\n');files['source/'+path]={'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
   (root/'manifest.json').write_text(json.dumps({'files':files}));r=observation(fixture().replace(b'site=123',b'site=2').replace(b'backend_abort=49',b'backend_abort=2'),1,1);self.assertEqual(len(resolve_sites(r,root)),2)
   (root/'source/platform/ws63_service_channel.c').write_text('newer source\n')
   with self.assertRaises(ValueError):resolve_sites(r,root)
 def test_typed_paired_profile(self):
  from test_rx_controller_clock import candidate
  from pcm_profile import periodic_body_profile,periodic_body_capture_profile
  a=dict(candidate(1),pcm_core_fault_diag_version=1,pcm_channel_fault_diag_version=1);b=dict(candidate(2),pcm_core_fault_diag_version=1,pcm_channel_fault_diag_version=1)
  self.assertEqual(periodic_body_profile(a)['channel_fault_diag_version'],1);periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2)})
  for v in (True,2,'1'):
   with self.assertRaises(ValueError):periodic_body_profile(dict(a,pcm_channel_fault_diag_version=v))
  with self.assertRaises(ValueError):periodic_body_profile(dict(a,pcm_core_fault_diag_version=0))
  with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2,pcm_channel_fault_diag_version=0)})
