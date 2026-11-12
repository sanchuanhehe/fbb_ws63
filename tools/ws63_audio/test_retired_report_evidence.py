"""Public completion/control-idle report counterexamples, no RF claims."""
import unittest
from channel_map_evidence import retired_report

EXPECTED=dict(pcm_session_audit=True,service_channel_audit=True,pcm_retired_report_version=1)
IDENT=dict(parent=1,child=1,role=0,handle=1,installation=2)
COMPLETE=b'[AUDIOPCM] EVENT type=0 op=5 result=0 state=0 sync=0 generation=3 irq=0\n'
BULK=b'[AUDIOPCM] TX_RAW_SCOPE generation=1 returned=300 overflow=0 irq=0\n'
SCOPE=b'[AUDIOCTRL] RETIRED_DETAIL_SCOPE version=1 parent=1 child=1 role=0 handle=1 installation=2 captured_us=1000 begin_us=1100 end_us=3101100 parent_result=0 map_result=0 dropped=0 released=1 idle=1 irq=0\n'


class Evidence(unittest.TestCase):
    def test_report_wall_time_does_not_define_release_deadline(self):
        self.assertTrue(retired_report(COMPLETE+BULK+SCOPE,EXPECTED,IDENT)[0])
        self.assertFalse(retired_report(BULK+COMPLETE+SCOPE,EXPECTED,IDENT)[0])
        self.assertFalse(retired_report(BULK+SCOPE,EXPECTED,IDENT)[0])
        self.assertFalse(retired_report(COMPLETE+SCOPE+BULK,EXPECTED,IDENT)[0])

    def test_missing_duplicate_overflow_bad_clock_or_owner_fails(self):
        good=COMPLETE+BULK+SCOPE
        for a,b in ((b'parent=1',b'parent=2'),(b'child=1',b'child=2'),(b'role=0',b'role=1'),
                    (b'installation=2',b'installation=3'),(b'captured_us=1000',b'captured_us=1200'),
                    (b'end_us=3101100',b'end_us=1099'),(b'map_result=0',b'map_result=-7'),
                    (b'parent_result=0',b'parent_result=-7'),(b'dropped=0',b'dropped=1'),
                    (b'released=1',b'released=0'),(b'idle=1',b'idle=0'),(b'irq=0',b'irq=1')):
            with self.subTest(a=a):self.assertFalse(retired_report(good.replace(a,b),EXPECTED,IDENT)[0])
        self.assertFalse(retired_report(good+SCOPE,EXPECTED,IDENT)[0])
        self.assertFalse(retired_report(b'',EXPECTED,IDENT)[0])

    def test_typed_policy_and_legacy_keep_separate_results(self):
        good=COMPLETE+BULK+SCOPE
        self.assertFalse(retired_report(good,{},IDENT)[0])
        self.assertTrue(retired_report(COMPLETE+BULK,{},IDENT)[0])
        self.assertFalse(retired_report(good,dict(EXPECTED,pcm_retired_report_version=True),IDENT)[0])
        self.assertFalse(retired_report(good,dict(EXPECTED,pcm_cold_control_version=1),IDENT)[0])


if __name__=='__main__':unittest.main()
