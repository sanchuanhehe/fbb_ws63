"""Synthetic TURN accounting. Never run board commands."""
from copy import deepcopy
import os
from unittest import TestCase
from unittest import skipUnless
from unittest.mock import patch
from test_restart_turn import dual
import turn_result as report


class TestTurnReport(TestCase):
    @classmethod
    def setUpClass(cls):
        data,result,led=dual()
        with patch.object(report.turn.ledger,'summarize',return_value=led):
            cls.full=report.turn.crosscheck(data,result)

    def test_missing_vs_consumed(self):
        x=deepcopy(self.full)
        t=x['tickets'][1]
        t.update(g_dli=None,g_consumed=False,retire_delta=1,retire_event=t['event']+1)
        x['tickets'][301]['g_consumed']=False
        a,b=report.report(x)['windows']
        self.assertEqual(a['tx']['cross/clean_zero']['g_missing'],[t['event']])
        self.assertEqual(sum(k['g_consumed'] for k in b['tx'].values()),299)
        self.assertEqual(sum(k['g_callback'] for k in b['tx'].values()),300)
        self.assertEqual(report.report(self.full)['events'],670)

    def test_no_inference_from_meeting_clock_or_another_head(self):
        r=dict(first_minus_deadline_ticks=-1,mode=1,other_head=True,selected_predicate=None)
        self.assertEqual(report.disposition(r),'early_not_visited')
        self.assertEqual(report.disposition(r|dict(selected_predicate=1)),'early_true')
        self.assertEqual(report.disposition(r|dict(selected_predicate=0)),'early_false')
        self.assertEqual(report.disposition(r|dict(first_minus_deadline_ticks=0)),'due_no_predicate')
        for bad in (dict(mode=0,selected_predicate=1),dict(selected_predicate=False),
                    dict(selected_predicate=0,first_minus_deadline_ticks=0)):
            self.assertRaises(ValueError,report.disposition,r|bad)

    def test_wrong_g_identity_or_ticket(self):
        for bad in (dict(g_dli=2),dict(g_dli=None),dict(ticket=2),dict(generation=2),
                    dict(category='0x8001/0'),dict(first_event=300),dict(retire_delta=2)):
            x=deepcopy(self.full)
            x['tickets'][0].update(bad)
            with self.subTest(bad=bad):
                self.assertRaises(ValueError,report.report,x)

    def test_failed_scope_cannot_upgrade_or_cross_boot(self):
        u=b'first'
        receipt=dict(failed_window=True,normal_release=False,reusable=False,media_pass=False,
                     t_prefix=report.turn.sha256(u).hexdigest())
        for wrong in (dict(failed_window=False),dict(normal_release=True),dict(media_pass=True),
                      dict(reusable=True),dict(t_prefix=report.turn.sha256(u+b'second').hexdigest())):
            with self.subTest(wrong=wrong),patch.object(report.turn,'decode') as called:
                self.assertRaises(ValueError,report.assemble,u,receipt|wrong,None,None)
                called.assert_not_called()

    def test_full_exit_is_not_a_fault_prefix(self):
        self.assertRaises(ValueError,report.turn_media.station_media,b'[AUDIOCTRL] END bound=1\n')


class TestTurnArchive(TestCase):
    """Opt in to replay of the actual pinned observation. No target access."""
    @skipUnless(os.environ.get('WS63_TURN_ARCHIVE')=='1','requires local TURN archive')
    def test_known_fault(self):
        m=report.turn_media
        row,d,u=m.records()
        self.assertFalse(row['confirmed'])
        t,ready,child=m.station_media(u)
        a=m.associate(d.__getitem__,u,t,ready,child)
        m.hops(u,a,729)
        for old,new,call in [
                (b'pdu=b2002108000038c7',b'pdu=b2002108000039c7',lambda b:m.associate(d.__getitem__,b,t,ready,child)),
                (b'peer=eeef339b8d5c wire_map',b'peer=eeef339b8d5d wire_map',lambda b:m.associate(d.__getitem__,b,t,ready,child)),
                (b'checks=729 updates=0',b'checks=728 updates=0',lambda b:m.hops(b,a,729)),
                (b'[AUDIOPCM] TX_LEDGER ',b'[AUDIOPCM] OLD_TX_LEDGER ',m.station_media),
                (b'term_ack=1',b'term_ack=0',m.station_media),
                (b'sync0=58126',b'sync0=58127',lambda b:m.hops(b,a,729))]:
            with self.subTest(field=old):
                self.assertIn(old,u)
                self.assertRaises(ValueError,call,u.replace(old,new,1))
