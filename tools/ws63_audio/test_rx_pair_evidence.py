"""Original ISR argument diagnostics. Synthetic evidence, no hardware claims."""
import unittest
from pcm_profile import periodic_body_profile,periodic_body_capture_profile
from rx_clock_evidence import observation
from test_rx_controller_clock import candidate,data
from test_controller_clock_evidence import row


def rejected(condition=3,before=100,after=1101,coarse=10,sequence=2,failures=1):
    raw=data(failures).replace(f'empty={failures}'.encode(),b'empty=0').replace(b'pair=0',f'pair={failures}'.encode())
    raw=raw.replace(b'reason=1 valid=0',b'reason=4 valid=0').replace(b'sequence=0 reference=0',f'sequence={sequence} reference=0'.encode())
    raw=raw.replace(b'seen=0 stored=0 invalid=0',f'seen={sequence+1} stored={sequence} invalid=1'.encode())
    for slot in range(min(4,failures)):
        raw+=row('RX_PAIR_REJECT',version=1,slot=slot,parent=7,stream=2,counter=slot+5,condition=condition,
            seen=sequence+1,sequence=sequence,coarse=coarse,before_us=before,after_us=after,irq=0)
    return raw


class PairEvidence(unittest.TestCase):
    def test_exact_first_predicate_and_original_error_preserved(self):
        for condition,before,after,coarse in ((1,0,100,10),(2,100,99,10),(3,100,1101,10),(4,100,100,2**30)):
            result=observation(rejected(condition,before,after,coarse),7,version=3,pair_version=1)
            self.assertTrue(result['observation_pass'],result)
            self.assertFalse(result['full_acceptance'])
            self.assertEqual(result['pair_rejections']['prefix'][0]['record']['condition'],condition)
        # At the sequence guard, stored count has saturated; synthetic test only.
        raw=rejected(5,100,100,10).replace(b'seen=3 stored=2 invalid=1',b'seen=4294967295 stored=4294967295 invalid=0').replace(
            b'sequence=2',b'sequence=4294967295').replace(b'seen=3 sequence=',b'seen=4294967295 sequence=')
        self.assertTrue(observation(raw,7,version=3,pair_version=1)['observation_pass'])

    def test_missing_duplicate_forged_old_or_undeclared_fails(self):
        raw=rejected()
        for a,b in ((b'condition=3',b'condition=2'),(b'after_us=1101',b'after_us=1100'),
            (b'coarse=10',b'coarse=4294967296'),(b'RX_PAIR_REJECT',b'MISSING'),
            (b'condition=3 seen=3',b'condition=3 seen=4'),(b'counter=5 condition',b'counter=6 condition'),
            (b'before_us=100 after_us=1101',b'before_us=0 after_us=1101'),(b'condition=3 seen',b'condition=x seen')):
            with self.subTest(a=a):self.assertFalse(observation(raw.replace(a,b),7,version=3,pair_version=1)['observation_pass'])
        self.assertFalse(observation(raw+raw.splitlines()[-1]+b'\n',7,version=3,pair_version=1)['observation_pass'])
        self.assertFalse(observation(raw,7,version=3)['observation_pass'])
        for version,pair in ((1,1),(2,1),(3,True),(3,2)):
            with self.assertRaises(ValueError):observation(raw,7,version=version,pair_version=pair)

    def test_no_pair_and_overflow_do_not_invent_evidence(self):
        self.assertTrue(observation(data(),7,version=3,pair_version=1)['observation_pass'])
        result=observation(rejected(failures=7),7,version=3,pair_version=1)
        self.assertTrue(result['observation_pass'],result)
        self.assertFalse(result['all_failure_details_complete'])
        self.assertEqual(len(result['pair_rejections']['prefix']),4)
        # Legacy metadata remains byte-for-byte compatible when not selected.
        self.assertNotIn('pair_rejections',observation(data(),7,version=3))

    def test_paired_typed_owner_and_legacy_manifest(self):
        a=dict(candidate(1),pcm_rx_pair_diag_version=1);b=dict(candidate(2),pcm_rx_pair_diag_version=1)
        self.assertEqual(periodic_body_profile(a)['rx_pair_diag_version'],1)
        self.assertNotIn('rx_pair_diag_version',periodic_body_profile(candidate()))
        periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2)})
        for v in (True,2,-1):
            with self.assertRaises(ValueError):periodic_body_profile(dict(a,pcm_rx_pair_diag_version=v))
        with self.assertRaises(ValueError):periodic_body_profile(dict(a,pcm_rx_controller_clock_version=0,pcm_rx_controller_capture_version=0,pcm_rx_clock_trace_version=1))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(candidate(2),node=2)})


if __name__=='__main__':unittest.main()
