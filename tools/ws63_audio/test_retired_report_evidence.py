"""Public completion/control-idle report counterexamples, no RF claims."""
import unittest
import re
from channel_map_evidence import retired_report

EXPECTED=dict(pcm_session_audit=True,service_channel_audit=True,pcm_retired_report_version=1)
IDENT=dict(parent=1,child=1,role=0,handle=1,installation=2)
COMPLETE=b'[AUDIOPCM] EVENT type=0 op=5 result=0 state=0 sync=0 generation=3 irq=0\n'
BULK=b'[AUDIOPCM] TX_RAW_SCOPE generation=1 returned=300 overflow=0 irq=0\n'
SCOPE=b'[AUDIOCTRL] RETIRED_DETAIL_SCOPE version=1 parent=1 child=1 role=0 handle=1 installation=2 captured_us=1000 begin_us=1100 end_us=3101100 parent_result=0 map_result=0 dropped=0 released=1 idle=1 irq=0\n'


def deferred_fixture():
    from test_control_journal_evidence import fixture_v2
    journal,_,_=fixture_v2()
    journal=re.sub(rb'^\[AUDIOPCM\] CYCLE_START_HANDLER [^\n]+\n',b'',journal,flags=re.M)
    capture=b'[AUDIOPCM] REPORT_CAPTURE version=3 session=1 parent=7 captured_us=300001 stored=1 capacity=2 dropped=0 irq=0\n'
    down=b'[AUDIOCTRL] CONNECTION id=0 state=2 reason=0 irq=0\n'
    close=b'[AUDIOCTRL] PCM_CONFIG_CLOSE generation=7 active=0 ap1=0 ap2=0 irq=0\n'
    scope=(SCOPE.replace(b'version=1 parent=1',b'version=3 parent=7').replace(b'captured_us=1000',b'captured_us=299999')
        .replace(b'begin_us=1100',b'begin_us=310000').replace(b'end_us=3101100',b'end_us=1000000')
        .replace(b'idle=1 irq=0',b'idle=1 parent_retired=1 irq=0'))
    begin=b'[AUDIOPCM] REPORT_EMIT_BEGIN version=3 session=1 parent=7 captured_us=300001 irq=0\n'
    end=b'[AUDIOPCM] REPORT_EMIT_END version=3 session=1 parent=7 dropped=0 irq=0\n'
    data=capture+down+close+journal+BULK+scope+begin+b'[AUDIOPCM] END node=1 fault=0 submitted=300 irq=0\n'+end
    expected=dict(EXPECTED,pcm_retired_report_version=3,pcm_baseline_journal_version=1,pcm_restart_experiment=True)
    return data,expected,dict(IDENT,parent=7)


class Evidence(unittest.TestCase):
    def test_deferred_release_requires_declared_source_contract_not_relabelled_old_output(self):
        data,expected,identity=deferred_fixture()
        self.assertTrue(retired_report(data,expected,identity)[0])
        # Old V2 remains false when the actual RELEASE text follows capture.
        old=data.replace(b'REPORT_CAPTURE version=3',b'REPORT_CAPTURE version=2').replace(
            b'REPORT_EMIT_BEGIN version=3',b'REPORT_EMIT_BEGIN version=2').replace(
            b'REPORT_EMIT_END version=3',b'REPORT_EMIT_END version=2').replace(
            b'RETIRED_DETAIL_SCOPE version=3',b'RETIRED_DETAIL_SCOPE version=2')
        self.assertFalse(retired_report(old,dict(expected,pcm_retired_report_version=2),identity)[0])
        self.assertFalse(retired_report(old,expected,identity)[0])
        for change in (dict(pcm_baseline_journal_version=True),dict(pcm_baseline_journal_version=0),
                       dict(pcm_restart_experiment=False),dict(pcm_cold_control_version=2)):
            self.assertFalse(retired_report(data,dict(expected,**change),identity)[0])

    def test_deferred_release_clock_owner_parent_retirement_and_complete_copy_are_mandatory(self):
        data,expected,identity=deferred_fixture()
        changes=((b'captured_us=300001',b'captured_us=299999'),(b'parent_retired=1',b'parent_retired=0'),
            (b'parent=7',b'parent=8'),(b'dropped=0',b'dropped=1'),(b'capacity=48',b'capacity=49'),
            (b'captured_us=300000',b'captured_us=300002'),(b'seq=0',b'seq=1'),
            (b'op=5 result=0 state=0',b'op=5 result=-8 state=0'),(b'clock_errors=0',b'clock_errors=1'),
            (b'parent_result=0',b'parent_result=-7'),(b'map_result=0',b'map_result=-7'))
        for a,b in changes:
            changed=data.replace(a,b);self.assertNotEqual(data,changed)
            self.assertFalse(retired_report(changed,expected,identity)[0],(a,b))
        for tag in (b'CONTROL_RECORD ',b'CONTROL_JOURNAL_END ',b'PCM_CONFIG_CLOSE ',b'REPORT_CAPTURE '):
            line=next(l for l in data.splitlines(True) if tag in l)
            self.assertFalse(retired_report(data.replace(line,b''),expected,identity)[0],tag)
            self.assertFalse(retired_report(data+line,expected,identity)[0],tag)
        down=next(l for l in data.splitlines(True) if b'CONNECTION ' in l)
        self.assertFalse(retired_report(data.replace(down,b'')+down,expected,identity)[0])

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
