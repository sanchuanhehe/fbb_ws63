"""Local adapter receipt witnesses; fixtures never prove RF/Controller timing."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from service_timing_evidence import sdu_receipt_observation,selection_freshness_observation,main


def fixture():
    def row(tag,**fields):return ('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in fields.items())+'\n').encode()
    data=row('SERVICE_SDU_RECEIPT_SCOPE',version=1,parent=7,stream=19,attempts=3,assigned=3,
        entry_late=0,clock_late=1,accepted=1,rejected=2,accepted_samples=1,rejected_samples=2,
        omitted=0,capacity=8,boundary='controller-adapter-claim',irq=0)
    for kind,slot,ticket,before,observed,target,opening,cutoff,result in (
        (0,0,91,1000,1100,5,900,1200,0),
        (1,0,92,2000,12000,6,1900,2500,-8),
        (1,1,93,21000,21100,7,20900,21500,-5)):
        data+=row('SERVICE_SDU_RECEIPT',version=1,kind=kind,slot=slot,parent=7,stream=19,ticket=ticket,
            before_us=before,after_us=before+1,observed_us=observed,assigned=1,target=target,
            opening_us=opening,cutoff_us=cutoff,result=result,irq=0)
        if kind==0:
            data+=row('SERVICE_T_CAPTURE',slot=slot,kind=0,generation=7,source_generation=19,ticket=ticket,
                counter=target,observed_us=observed)
            data+=row('SERVICE_T_WINDOW',slot=slot,kind=0,generation=7,counter=target,after_us=opening,through_us=cutoff)
        else:
            data+=row('SERVICE_REJECT',slot=slot,generation=7,source_generation=19,ticket=ticket,
                observed_us=observed,result=result,stage=2 if result==-8 else 3,flags=3 if result==-8 else 7,
                target=0 if result==-8 else target,after_us=0 if result==-8 else opening,through_us=0 if result==-8 else cutoff)
    return data


class SduReceipt(unittest.TestCase):
    @staticmethod
    def fresh_fixture(invalid=False):
        raw=fixture()
        raw=raw.replace(b'cutoff_us=21500 result=-5',b'cutoff_us=21500 result=-11' if invalid else b'cutoff_us=21500 result=-8')
        raw=raw.replace(b'observed_us=21100 result=-5 stage=3 flags=7',b'observed_us=21100 result=-11 stage=2 flags=3' if invalid else b'observed_us=21100 result=-8 stage=2 flags=3')
        raw+=('[AUDIOPCM] SERVICE_SELECTION_FRESHNESS version=1 parent=7 stream=19 checked=2 late='+
            str(int(not invalid))+' invalid='+str(int(invalid))+' saturated=0 scope=selected-before-publish irq=0\n').encode()
        raw+=b'[AUDIOPCM] SERVICE_REJECT_SCOPE generation=7 source_generation=19 publish=0\n'
        raw+=(b'[AUDIOPCM] SERVICE_REJECT_FRONTIER version=1 slot=1 generation=7 source_generation=19 ticket=93 selected_us='+
            (b'0' if invalid else b'21600')+b' irq=0\n')
        return raw

    def test_fresh_guard_is_separate_from_claim_clock_and_native_refusal(self):
        for invalid,expected in ((False,'SELECTION_WORK_AFTER_LOAD_CUTOFF'),(True,'SELECTION_CLOCK_INVALID')):
            raw=self.fresh_fixture(invalid);q=sdu_receipt_observation(raw,7,19)
            self.assertTrue(q['observation_pass'],q)
            self.assertEqual(q['samples'][-1]['classification'],expected)
            self.assertEqual(q['record']['clock_late'],1)
            self.assertTrue(selection_freshness_observation(raw,7,19,1)['observation_pass'])
            self.assertFalse(q['full_acceptance'])
        self.assertNotIn('selection_freshness',sdu_receipt_observation(fixture(),7,19))

    def test_false_cutoff_missing_identity_or_counter_does_not_pass(self):
        raw=self.fresh_fixture()
        one=next(l for l in raw.splitlines(keepends=True) if b'SERVICE_SELECTION_FRESHNESS ' in l)
        for bad in (raw.replace(one,b''),raw+one,raw.replace(b'selected_us=21600',b'selected_us=21500'),
                    raw.replace(b'selected_us=21600',b'selected_us=21499'),
                    raw.replace(b'selected_us=21600',b'selected_us=0'),
                    raw.replace(one,one.replace(b'parent=7',b'parent=8')),
                    raw.replace(b'checked=2 late=1',b'checked=3 late=1'),
                    raw.replace(b'late=1 invalid=0',b'late=0 invalid=0'),
                    raw.replace(b'saturated=0',b'saturated=1'),
                    raw.replace(b'ticket=93 selected_us=',b'ticket=94 selected_us=')):
            self.assertFalse(sdu_receipt_observation(bad,7,19)['observation_pass'],bad[-250:])
        self.assertFalse(selection_freshness_observation(raw,7,19,0)['observation_pass'])
        for version in (True,2,None):
            with self.assertRaises(ValueError):selection_freshness_observation(raw,7,19,version)

    def test_claim_identity_and_clock_wait_not_rf_result(self):
        q=sdu_receipt_observation(fixture(),7,19)
        self.assertTrue(q['observation_pass'],q)
        self.assertTrue(q['all_attempts_recorded'])
        self.assertEqual([v['classification'] for v in q['samples']],
            ['READY_AT_CLOCK_RETURN','CLOCK_WORK_AFTER_LOAD_CUTOFF','NATIVE_OR_LATER_REFUSAL'])
        self.assertEqual(q['samples'][1]['claim_to_clock_return_us'],9999)
        self.assertFalse(q['full_acceptance']);self.assertFalse(q['physical_bound_verified'])

    def test_entry_late_distinct_from_clock_wait(self):
        raw=fixture().replace(b'entry_late=0 clock_late=1',b'entry_late=1 clock_late=0').replace(
            b'ticket=92 before_us=2000 after_us=2001',b'ticket=92 before_us=3000 after_us=3001')
        q=sdu_receipt_observation(raw,7,19)
        self.assertTrue(q['observation_pass'],q)
        self.assertEqual(q['samples'][1]['classification'],'ADAPTER_CLAIM_AFTER_LOAD_CUTOFF')

    def test_missing_duplicate_generation_clock_and_moved_target_fail(self):
        raw=fixture();line=next(v for v in raw.splitlines(keepends=True) if b'SERVICE_SDU_RECEIPT version=1 kind=1 slot=0' in v)
        bad=(b'',raw.replace(line,b''),raw+line,raw.replace(b'omitted=0',b'omitted=1'),
            raw.replace(b'before_us=1000 after_us=1001',b'before_us=1002 after_us=1001'),
            raw.replace(b'observed_us=1100 assigned=1 target=5',b'observed_us=1100 assigned=1 target=6'),
            raw.replace(b'kind=1 slot=0 parent=7 stream=19',b'kind=1 slot=0 parent=7 stream=20'),
            raw.replace(b'boundary=controller-adapter-claim',b'boundary=source-generation'),
            raw.replace(b'capacity=8',b'capacity=16'),raw.replace(b'irq=0',b'irq=1',1),
            raw.replace(b'cutoff_us=2500 result=-8',b'cutoff_us=2500 result=0'),
            raw.replace(b'SERVICE_T_WINDOW slot=0 kind=0 generation=7 counter=5',b'SERVICE_T_WINDOW slot=0 kind=0 generation=7 counter=6'),
            raw.replace(b'after_us=1001 observed_us=1100',b'after_us=1200 observed_us=1100'))
        for data in bad:
            with self.subTest(data=data[-100:]):self.assertFalse(sdu_receipt_observation(data,7,19)['observation_pass'])

    def test_strict_schema_and_no_fabricated_unassigned_identity(self):
        raw=fixture()
        for bad in (raw.replace(b'kind=0 slot=0',b'kind=0 kind=0 slot=0'),
                    raw.replace(b'kind=0 slot=0',b'kind=0 slot=0 private=1'),
                    raw.replace(b'assigned=1 target=5',b'assigned=0 target=5'),
                    raw.replace(b'clock_late=1',b'clock_late=0'),
                    raw.replace(b'ticket=93 before_us',b'ticket=92 before_us')):
            self.assertFalse(sdu_receipt_observation(bad,7,19)['observation_pass'])
        for args in ((True,19),(7,False),(0,19),(7,2**32)):
            with self.assertRaises(ValueError):sdu_receipt_observation(raw,*args)

    def test_bounded_omission_is_never_full_attribution(self):
        original=fixture().splitlines(keepends=True)
        rows=[v for v in original if b'kind=0' in v]
        scope=(b'[AUDIOPCM] SERVICE_SDU_RECEIPT_SCOPE version=1 parent=7 stream=19 attempts=5 assigned=5 '
            b'entry_late=0 clock_late=0 accepted=5 rejected=0 accepted_samples=4 rejected_samples=0 omitted=1 '
            b'capacity=8 boundary=controller-adapter-claim irq=0\n')
        for i in range(4):
            for row in rows:scope+=row.replace(b'slot=0',f'slot={i}'.encode()).replace(b'ticket=91',f'ticket={91+i}'.encode())
        result=sdu_receipt_observation(scope,7,19)
        self.assertTrue(result['observation_pass'],result)
        self.assertEqual(len(result['samples']),4)
        self.assertFalse(result['all_attempts_recorded']);self.assertFalse(result['full_acceptance'])
        self.assertFalse(sdu_receipt_observation(scope.replace(b'omitted=1',b'omitted=0'),7,19)['observation_pass'])

    def test_cli_read_only_separate_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'uart.bin';path.write_bytes(fixture());output=io.StringIO()
            with contextlib.redirect_stdout(output):code=main(['sdu-receipt',str(path),'--parent','7','--generation','19'])
            result=json.loads(output.getvalue());self.assertEqual(code,0)
            self.assertTrue(result['observation_pass']);self.assertFalse(result['full_acceptance'])
            self.assertEqual(path.read_bytes(),fixture());self.assertEqual(list(Path(tmp).iterdir()),[path])


if __name__=='__main__':unittest.main()
