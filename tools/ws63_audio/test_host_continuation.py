import unittest
from test_wake_budget_evidence import line
from test_body_controller import selected as controller_selected
from test_relay_source import selected_relay
from host_continuation_evidence import observation
from pcm_profile import periodic_body_profile


def fixture(**kw):
    d=dict(version=1,parent=7,read=0,checks=1800,posted=600,executed=599,cancelled=1,deferred=100,
        stale=0,inline=0,overflow=0,deadline=10,receive=10,control=600,queued=0,epoch=2000,limit=1,scope='boot-native-work',irq=0)
    d.update(kw);return line('HOST_CONTINUATION',**d).encode()


class HostContinuation(unittest.TestCase):
    def test_boot_counter_integrity_is_not_media_or_latency(self):
        q=observation(fixture(),7,1);self.assertTrue(q['observation_pass'],q);self.assertFalse(q['full_acceptance'])
        self.assertTrue(observation(fixture(stale=2),7,1)['observation_pass'])
        self.assertTrue(observation(b'',7,0)['observation_pass']);self.assertFalse(observation(fixture(),7,0)['observation_pass'])

    def test_missing_mixed_unbounded_inline_or_unfinished_records_fail(self):
        for kw in (dict(parent=6),dict(read=-2),dict(queued=1),dict(epoch=1199),dict(executed=598),
                   dict(inline=1),dict(overflow=1),dict(limit=2),dict(control=590,deadline=0,receive=0),
                   dict(posted=0,executed=0,cancelled=0),dict(scope='per-packet'),dict(irq=1)):
            self.assertFalse(observation(fixture(**kw),7,1)['observation_pass'],kw)
        self.assertFalse(observation(fixture()+fixture(),7,1)['observation_pass'])
        self.assertFalse(observation(b'',7,1)['observation_pass'])
        for v in (True,'1',2,None):self.assertFalse(observation(fixture(),7,v)['observation_pass'])

    def test_only_selected_original_clock_relay_owner(self):
        base=dict(selected_relay(),pcm_ready_project_version=1,pcm_host_continuation_version=1)
        self.assertEqual(periodic_body_profile(base)['host_continuation_version'],1)
        for key,value in (('pcm_relay_source_version',0),('pcm_source_handoff_version',0),
                          ('pcm_ready_project_version',0),('pcm_host_continuation_version',True)):
            with self.assertRaises(ValueError):periodic_body_profile(dict(base,**{key:value}))
        with self.assertRaises(ValueError):periodic_body_profile(dict(controller_selected(),pcm_host_continuation_version=1))
