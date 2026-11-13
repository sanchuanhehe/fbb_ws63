import unittest
from event_fence_evidence import board,FIELDS

IDENTITY=dict(parent=9,child=7,role=0,handle=1,installation=3)


def fixture(**changes):
    row=dict(version=1,**IDENTITY,result=0,next=10,settled=10,normal=7,late=1,skipped=1,
             cancelled=1,active=0,fault=0,pending=0,completed=0,irq=0)
    row.update(changes)
    return ('[AUDIOCTRL] NATIVE_EVENT_FENCE '+' '.join(f'{k}={row[k]}' for k in FIELDS)+'\r\n').encode()


class EventReceipts(unittest.TestCase):
    def test_actual_complete_receipts_only(self):
        x=board(fixture(),IDENTITY);self.assertTrue(x['observation_pass']);self.assertFalse(x['full_acceptance'])

    def test_missing_duplicate_malformed_or_wrong_owner(self):
        for raw in (b'',fixture()+fixture(),fixture().replace(b'next=10',b'next=bad'),fixture(installation=4)):
            with self.subTest(raw=raw):self.assertFalse(board(raw,IDENTITY)['observation_pass'])

    def test_error_pending_partial_and_bad_equations_fail(self):
        for change in (dict(fault=-11),dict(result=-3),dict(irq=1),dict(version=2),dict(settled=9),dict(active=1,pending=1),
                       dict(completed=1),dict(normal=8),dict(next=0,settled=0),dict(next=2**64,settled=2**64),dict(normal=-1)):
            with self.subTest(change=change):self.assertFalse(board(fixture(**change),IDENTITY)['observation_pass'])

    def test_legacy_absence_does_not_become_safe_retirement(self):
        self.assertFalse(board(b'[AUDIOCTRL] CURRENT_MAP version=1\r\n',IDENTITY)['observation_pass'])


if __name__=='__main__':unittest.main()
