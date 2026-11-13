import unittest
from channel_map_evidence import acquisition_failure

IDENTITY=dict(parent=1,child=2,role=1,handle=3,installation=4)


def raw(**changes):
    q=dict(version=1,**IDENTITY,observed=1,reason=4,result=-11,coarse=1234,fine=125,instant=2,
        scheduled_event=0,completed_event=0,window=80,step=1,have_schedule=1,pending=0,sed_valid=1,irq=0);q.update(changes)
    return ('[AUDIOCTRL] ACQUISITION_FAULT '+' '.join(f'{k}={v}' for k,v in q.items())+'\n').encode()


class AcquisitionEvidence(unittest.TestCase):
    def test_fine_boundary_is_observed_reason_not_proven_hardware_cause(self):
        q=acquisition_failure(raw(),IDENTITY);self.assertTrue(q['decision_observed']);self.assertEqual(q['reasons'],['fine_range']);self.assertFalse(q['full_acceptance'])

    def test_multiple_guards_and_native_error(self):
        q=acquisition_failure(raw(reason=12,pending=1),IDENTITY)
        self.assertTrue(q['decision_observed']);self.assertEqual(q['reasons'],['fine_range','pending_window'])
        self.assertTrue(acquisition_failure(raw(reason=32,fine=20,result=-13),IDENTITY)['decision_observed'])
        self.assertTrue(acquisition_failure(raw(reason=16,fine=20,instant=0,scheduled_event=65535),IDENTITY)['decision_observed'])

    def test_missing_stale_duplicate_or_inconsistent_fields_never_explain_fault(self):
        for data in (b'',raw()+raw(),raw(parent=9),raw(irq=1),raw(reason=0),raw(result=-8),raw(step=0),
                     raw(fine=124),raw(reason=32,fine=20,result=-6),raw(reason=64),raw(observed=0),raw(coarse=2**30)):
            with self.subTest(raw=data):self.assertFalse(acquisition_failure(data,IDENTITY)['decision_observed'])

    def test_absent_capture_is_explicit_and_not_a_success(self):
        q=raw(observed=0,reason=0,result=0,coarse=0,fine=0,instant=0,scheduled_event=0,completed_event=0,window=0,step=0,have_schedule=0,pending=0,sed_valid=0)
        r=acquisition_failure(q,IDENTITY);self.assertTrue(all(r['checks'].values()));self.assertFalse(r['decision_observed'])


if __name__=='__main__':unittest.main()
