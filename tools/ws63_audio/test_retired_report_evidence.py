"""Public completion/control-idle report counterexamples, no RF claims."""
import unittest
from channel_map_evidence import retired_report

EXPECTED=dict(pcm_session_audit=True,service_channel_audit=True,pcm_retired_report_version=1)
IDENT=dict(parent=1,child=1,role=0,handle=1,installation=2)
COMPLETE=b'[AUDIOPCM] EVENT type=0 op=5 result=0 state=0 sync=0 generation=3 irq=0\n'
BULK=b'[AUDIOPCM] TX_RAW_SCOPE generation=1 returned=300 overflow=0 irq=0\n'
SCOPE=b'[AUDIOCTRL] RETIRED_DETAIL_SCOPE version=1 parent=1 child=1 role=0 handle=1 installation=2 captured_us=1000 begin_us=1100 end_us=3101100 parent_result=0 map_result=0 dropped=0 released=1 idle=1 irq=0\n'


class Evidence(unittest.TestCase):
    def test_post_parent_emission_requires_frozen_value_identity_and_actual_teardown(self):
        expected=dict(EXPECTED,pcm_retired_report_version=2)
        capture=b'[AUDIOPCM] REPORT_CAPTURE version=2 session=1 parent=1 captured_us=1050 stored=1 capacity=2 dropped=0 irq=0\n'
        down=b'[AUDIOCTRL] CONNECTION id=0 state=2 reason=0 irq=0\n'
        close=b'[AUDIOCTRL] PCM_CONFIG_CLOSE generation=1 active=0 ap1=0 ap2=0 irq=0\n'
        scope=SCOPE.replace(b'version=1',b'version=2').replace(b'idle=1 irq=0',b'idle=1 parent_retired=1 irq=0')
        begin=b'[AUDIOPCM] REPORT_EMIT_BEGIN version=2 session=1 parent=1 captured_us=1050 irq=0\n'
        summary=b'[AUDIOPCM] END node=1 fault=0 submitted=300 irq=0\n'
        end=b'[AUDIOPCM] REPORT_EMIT_END version=2 session=1 parent=1 dropped=0 irq=0\n'
        good=COMPLETE+capture+down+close+BULK+scope+begin+summary+end
        self.assertTrue(retired_report(good,expected,IDENT)[0])
        for row in (COMPLETE,capture,down,close,scope,begin,summary,end):
            with self.subTest(row=row):
                self.assertFalse(retired_report(good.replace(row,b''),expected,IDENT)[0])
        for a,b in ((b'parent_retired=1',b'parent_retired=0'),(b'capacity=2',b'capacity=3'),
                    (b'stored=1',b'stored=0'),(b'dropped=0',b'dropped=1'),
                    (begin,begin.replace(b'1050',b'1051')),(end,end.replace(b'session=1',b'session=2'))):
            with self.subTest(a=a):self.assertFalse(retired_report(good.replace(a,b),expected,IDENT)[0])
        self.assertFalse(retired_report(COMPLETE+capture+BULK+scope+down+close+begin+summary+end,expected,IDENT)[0])
        self.assertFalse(retired_report(good+capture,expected,IDENT)[0])
        self.assertFalse(retired_report(good,EXPECTED,IDENT)[0])
        self.assertFalse(retired_report(COMPLETE+BULK+SCOPE,expected,IDENT)[0])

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
