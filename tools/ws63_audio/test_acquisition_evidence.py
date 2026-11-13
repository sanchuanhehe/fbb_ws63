import unittest
from channel_map_evidence import acquisition_failure,acquisition_normalization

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

    def test_versioned_closed_endpoint_keeps_legacy_failure_semantics(self):
        self.assertTrue(acquisition_failure(raw(),IDENTITY)['decision_observed'])
        self.assertFalse(acquisition_failure(raw(version=2),IDENTITY)['decision_observed'])
        self.assertTrue(acquisition_failure(raw(version=2,fine=126),IDENTITY)['decision_observed'])
        self.assertTrue(acquisition_failure(raw(version=2,reason=16,instant=1),IDENTITY)['decision_observed'])
        self.assertTrue(acquisition_failure(raw(version=2,reason=32,result=-13),IDENTITY)['decision_observed'])
        self.assertFalse(acquisition_failure(raw(version=3),IDENTITY)['decision_observed'])

    def test_request_and_actual_future_event_remain_separate(self):
        q=dict(version=2,**IDENTITY,result=0,observed=1,event=2,coarse=1324,fine=85,accepted=1,fault=0,irq=0)
        encode=lambda x:('[AUDIOCTRL] ACQUISITION_NORMALIZED '+' '.join(f'{k}={v}' for k,v in x.items())+'\n').encode()
        expected=dict(acquisition_normalization_version=2)
        r=acquisition_normalization(encode(q),expected,IDENTITY,[])
        self.assertTrue(r['record_valid'] and r['normalized_request_observed']);self.assertFalse(r['programmed_event_observed'])
        event=dict(IDENTITY,counter=2,local=1324,local_fine=85,native=0,after=1,lm_after=1)
        self.assertTrue(acquisition_normalization(encode(q),expected,IDENTITY,[event])['programmed_event_observed'])
        for key,value in (('counter',3),('local',1323),('local_fine',84),('installation',5),('after',0),('native',-1)):
            self.assertFalse(acquisition_normalization(encode(q),expected,IDENTITY,[dict(event,**{key:value})])['programmed_event_observed'])
        for change in (dict(role=0),dict(version=1),dict(irq=1),dict(accepted=0),dict(fine=125),dict(observed=2),dict(installation=9)):
            self.assertFalse(acquisition_normalization(encode(dict(q,**change)),expected,IDENTITY,[event])['record_valid'])
        self.assertFalse(acquisition_normalization(encode(q)+encode(q),expected,IDENTITY,[event])['record_valid'])
        self.assertFalse(acquisition_normalization(b'',expected,IDENTITY,[])['record_valid'])
        self.assertTrue(acquisition_normalization(b'',{},IDENTITY,[])['record_valid'])
        self.assertFalse(acquisition_normalization(encode(q),{},IDENTITY,[])['record_valid'])


if __name__=='__main__':unittest.main()
