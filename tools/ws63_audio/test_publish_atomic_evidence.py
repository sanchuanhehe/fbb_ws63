import unittest
from publish_atomic_evidence import observation
BASE=b'[AUDIOPCM] PUBLISH_ATOMIC_SCOPE version=1 parent=1 calls=598 over_gate=0 invalid=0 maximum_us=201 begin_us=10000 end_us=10201 generation=2 ticket=44 result=0 gate_us=400 payload=320 fragments=1 scope=capacity-to-metadata-return-bracket-not-WCET irq=0\r\n'
class Publication(unittest.TestCase):
 def test_valid(self):self.assertTrue(observation(BASE,1,1)['observation_pass'])
 def test_default_missing(self):self.assertTrue(observation(b'',1,0)['observation_pass']);self.assertFalse(observation(BASE,1,0)['observation_pass'])
 def test_bad_or_incomplete(self):
  for a,b in ((b'parent=1',b'parent=2'),(b'over_gate=0',b'over_gate=1'),(b'invalid=0',b'invalid=1'),(b'end_us=10201',b'end_us=10401'),(b'calls=598',b'calls=0'),(b'fragments=1',b'fragments=2'),(b'irq=0',b'irq=1'),(b'gate_us=400',b'gate_us=500')):
   self.assertFalse(observation(BASE.replace(a,b),1,1)['observation_pass'])
  self.assertFalse(observation(BASE+BASE,1,1)['observation_pass']);self.assertFalse(observation(b'',1,1)['observation_pass'])
 def test_boundary(self):
  for v,expected in ((400,True),(401,False)):
   self.assertEqual(observation(BASE.replace(b'maximum_us=201',f'maximum_us={v}'.encode()).replace(b'end_us=10201',f'end_us={10000+v}'.encode()),1,1)['observation_pass'],expected)
 def test_typed(self):
  for v in (True,2,'1'):
   with self.assertRaises(ValueError):observation(BASE,1,v)
