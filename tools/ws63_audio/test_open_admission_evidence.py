"""Counterexamples for observation completeness; never modeled hardware PASS."""
import unittest
from open_admission_evidence import board


def fixture():
    p='version=1 parent=1 epoch=1'
    lines=[f'[AUDIOCTRL] OPEN_ADMISSION_SCOPE {p} role=0 acb=0 deadline_us=2001000 checks=2 waits=2 first=1 terminal=1 last_stage=4 last_result=-4 last_us=2000 overflow=0 saturated=0 irq=0']
    lines += [f'[AUDIOCTRL] OPEN_ADMISSION_STAGE {p} stage={i} count={2 if i==4 else 0} irq=0' for i in range(11)]
    for slot,observed in ((0,1000),(1,2001000)):
        lines += [f'[AUDIOCTRL] OPEN_ADMISSION_SAMPLE {p} slot={slot} stage=4 result={-4 if slot==0 else -8} observed_us={observed} probe=0 sent=0 received=0 acked=0 held=0 native=0 token_parent=0 scope=0 procedure=0 serial=0 irq=0',
            f'[AUDIOCTRL] OPEN_ADMISSION_MAP {p} slot={slot} captured_us={observed} generation=1 acb=0 role=0 live=1 dead=0 closing=0 binding_fault=0 map_fault=0 timeline_fault=-4 ready=-4 revision=1 effective=900 count=0 truncated=0 approved=0 settled=0 pending=0 sed_valid=1 queued=1 acked=0 late=0 failed=0 lm=06000000000000000000 sed=03000000000000000000 irq=0',
            f'[AUDIOCTRL] OPEN_ADMISSION_REFERENCE {p} slot={slot} reference=0 reference_us=0 invalid=0 check_valid=1 check_us=900 phase=0 reference_result=-4 record_result=-4 tx_pending=0 tx_acked=0 lease=0 ingress=0 open_held=0 irq=0']
    return ('\n'.join(lines)+'\n').encode()


class Evidence(unittest.TestCase):
    def test_complete_failure_evidence_is_not_a_link_pass(self):
        r=board(fixture());self.assertTrue(r['observation_complete']);self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['diagnoses'][0]['kind'],'recorded_timeline_fault')
        self.assertEqual(r['samples'][1]['result'],-8)

    def test_missing_or_contradictory_rows_fail(self):
        raw=fixture()
        for a,b in ((b'overflow=0',b'overflow=1'),(b'saturated=0',b'saturated=1'),
                    (b'probe=0',b'probe=-3'),(b'irq=0',b'irq=1'),(b'checks=2',b'checks=3'),
                    (b'generation=1',b'generation=2'),(b'last_stage=4',b'last_stage=11'),
                    (b'dead=0',b'dead=1'),(b'captured_us=1000',b'captured_us=999'),
                    (b'check_us=900',b'check_us=9999999'),(b'count=0 truncated',b'count=5 truncated')):
            with self.subTest(a=a):self.assertFalse(board(raw.replace(a,b))['observation_complete'])
        self.assertFalse(board(raw+raw)['observation_complete'])
        for line in raw.splitlines():
            self.assertFalse(board(raw.replace(line+b'\n',b'',1))['observation_complete'])
        self.assertFalse(board(b'')['observation_complete'])

    def test_current_map_is_not_invented_timeline(self):
        raw=fixture().replace(b'timeline_fault=-4',b'timeline_fault=0').replace(b'revision=1 effective=900',b'revision=0 effective=0')
        r=board(raw);self.assertTrue(r['observation_complete'])
        self.assertEqual(r['diagnoses'][0]['kind'],'no_trusted_timeline_at_capture')
        self.assertFalse(r['full_acceptance'])


if __name__=='__main__':unittest.main()
