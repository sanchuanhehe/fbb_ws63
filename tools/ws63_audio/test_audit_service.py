import unittest

from audit_service import expected, identities


class ServiceAuditTests(unittest.TestCase):
    def test_exact_two_sdu_trace(self):
        row=expected((5000,2500,8000,1,1000,100,0,0))
        self.assertEqual(row[:8],(0,0,0,0,14700,2,1,2))
        self.assertEqual(row[8:24],(-6600,-6400,350,8000,8000,14700,0,0,
                                   -1600,-1400,1350,13000,13000,14700,1,1))
        self.assertEqual(row[28:36],(-6600,-6400,850,8000,8000,14700,0,0))

    def test_source_window_and_batch_cutoff_are_separate(self):
        self.assertEqual(expected((5000,2500,8000,1,1,100,0,0)),(-2,4,0,0))
        self.assertEqual(expected((5000,0,8000,1,1000,100,0,0)),(-8,7,0,1))

    def test_delivery_does_not_follow_airtime_automatically(self):
        self.assertEqual(expected((5000,2500,0,1,1000,100,0,0)),(-8,8,0,0))

    def test_extra_buffer_can_violate_deadline(self):
        self.assertEqual(expected((5000,2500,8000,2,1000,100,10000,0)),(-8,9,0,0))

    def test_complete_unique_identity_set(self):
        rows=list(identities())
        self.assertEqual(len(rows),2880)
        self.assertEqual(len(set(rows)),2880)
        self.assertEqual(rows[0],(2500,0,0,1,1,0,0,0))
        self.assertEqual(rows[-1],(10000,5000,20000,2,10000,100,10000,1))


if __name__=='__main__':unittest.main()
