import unittest
from event_fence_evidence import event_source
from test_native_event_anomaly import fixture,data,line


def source(exercised=True):
    r=dict(version=1,parent=7,installation=3,result=0,valid=1,joined=1,captured_parent=7,captured_installation=3,
        handle=1,role=0,event=3,fine=20,info0=1234,info4=1250,caller=0x139330,queue_result=0,index=1,capacity=20,
        word0=0x8e000123,word1=0xa0045544,clock_result=0,sequence=20,coarse=1237,before_us=1000000,
        after_us=1000100,captured_us=1000120,saturated=0,label=0,scope='first-LATE-live-IRQ-queue-and-last-native-entry-clock',irq=0)
    if not exercised:
        for k in r:
            if k not in ('version','parent','installation','result','irq','scope'):r[k]=0
    return r


class EventSource(unittest.TestCase):
    def test_complete_source_and_unexercised_are_not_root_or_media_proof(self):
        for used in (False,True):
            raw=data(fixture(used))+line('NATIVE_EVENT_SOURCE',source(used));q=event_source(raw,7,2,0,1)
            self.assertTrue(q['observation_pass'],q);self.assertEqual(q['exercised'],used)
            self.assertFalse(q['root_cause_proven']);self.assertFalse(q['air_result_proven']);self.assertFalse(q['full_acceptance'])
            if used:
                self.assertEqual(q['native_clock_transaction_wall_us'],100);self.assertEqual(q['native_coarse_minus_scheduled_ticks'],3)
        r=source();r['captured_us']+=2000;r['after_us']+=2000
        self.assertEqual(event_source(data(fixture())+line('NATIVE_EVENT_SOURCE',r),7,2,0,1)['native_clock_transaction_wall_us'],2100)

    def test_missing_duplicate_queue_caller_scope_and_clock_fail_closed(self):
        old=data(fixture());row=line('NATIVE_EVENT_SOURCE',source());raw=old+row
        for bad in (old,raw+row,old+row[:-2]):self.assertFalse(event_source(bad,7,2,0,1)['observation_pass'])
        for k,v in (('joined',0),('captured_parent',8),('caller',0x139332),('word0',0x90000123),('queue_result',-3),
                ('index',20),('capacity',0),('clock_result',-5),('sequence',0),('coarse',1<<30),('after_us',999999),
                ('captured_us',1000099),('saturated',1),('info0',1235),('fine',21),('scope','unknown'),('irq',1),('label',1)):
            r=source();r[k]=v
            with self.subTest(key=k):self.assertFalse(event_source(old+line('NATIVE_EVENT_SOURCE',r),7,2,0,1)['observation_pass'])
        self.assertTrue(event_source(old,7,2,0,0)['observation_pass']);self.assertFalse(event_source(raw,7,2,0,0)['observation_pass'])

    def test_build_revision_pairs_existing_owner(self):
        from pcm_profile import periodic_body_capture_profile
        from test_rx_controller_clock import candidate
        b={sn:dict(candidate(n),node=n,pcm_fault_source_version=1,pcm_fault_stream_version=1,pcm_fault_live_version=1,
            pcm_body_host_history_version=1,pcm_host_stage_version=1,pcm_host_history_version=1,pcm_rx_admission_trace_version=1,
            native_event_anomaly_version=1,native_event_source_version=1) for sn,n in [('23121301',1),('23121305',2)]}
        periodic_body_capture_profile(b)
        for k,v in (('native_event_source_version',True),('native_event_source_version',2),('native_event_source_version',0),
                ('native_event_anomaly_version',0),('pcm_fault_live_version',0),('pcm_rx_controller_clock_version',0)):
            bad={k:dict(v) for k,v in b.items()};bad['23121305'][k]=v
            with self.subTest(key=k),self.assertRaises(ValueError):periodic_body_capture_profile(bad)


if __name__=='__main__':unittest.main()
