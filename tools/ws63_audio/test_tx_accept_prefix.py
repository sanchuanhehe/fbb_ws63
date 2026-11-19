"""Accepted TX prefix ownership and clock joins; no hardware verdict."""
import copy
import unittest
from service_timing_evidence import tx_accept_prefix_observation
from test_body_restart_evidence import restart_build
from pcm_profile import periodic_body_profile,periodic_body_capture_profile


def fixture():
    rows=[]
    def row(tag,**fields):rows.append(('[AUDIOPCM] '+tag+' '+' '.join(k+'='+str(v) for k,v in fields.items())+'\n').encode())
    row('SERVICE_ACCEPT_FRONTIER_SCOPE',version=1,parent=7,generation=19,accepted=9,samples=4,omitted=5,capacity=4,scope='task-wall-not-CPU-or-RF',irq=0)
    for i in range(4):
        d=i*10000
        row('SERVICE_ACCEPT_FRONTIER',version=1,slot=i,parent=7,generation=19,ticket=10+i,selected_us=d+1300,finished_us=d+1580,read=0,irq=0)
        row('SERVICE_ACCEPT_NATIVE',version=1,slot=i,generation=7,source_generation=19,ticket=10+i,handle=1,serial=20+i,valid=1,flags=15,result=0,enter_us=d+1400,locked_us=d+1401,eligible_us=d+1480,copied_us=d+1520,published_us=d+1540,unlock_us=d+1550,irq=0)
        row('SERVICE_SDU_RECEIPT',version=1,kind=0,slot=i,parent=7,stream=19,ticket=10+i,before_us=d+1100,after_us=d+1101,observed_us=d+1200,assigned=1,target=90+i,opening_us=d+1000,cutoff_us=d+2000,result=0,irq=0)
        row('SERVICE_T_CAPTURE',slot=i,kind=0,generation=7,source_generation=19,ticket=10+i,current=89+i,counter=90+i,observed_us=d+1200,before_us=d+1150,after_us=d+1160,local=10,remote=10,fine=0,irq=0)
        row('TX_ACCEPT',slot=i,generation=7,source_generation=19,ticket=10+i,valid=1,copy_begin_us=d+1480,before_us=d+1520,after_us=d+1540,deadline_us=d+9000,bytes=323,irq=0)
    return b''.join(rows)


class AcceptedTxPrefix(unittest.TestCase):
    def test_actual_same_ticket_join_and_wall_partition(self):
        q=tx_accept_prefix_observation(fixture(),7,19,1)
        self.assertTrue(q['observation_pass'],q)
        w=q['records'][0]['wall_us']
        self.assertEqual(w,dict(receipt_to_clock=49,clock_bracket=10,clock_return=40,selection=100,
            selected_to_native=100,entry_to_lock=1,native_guard=79,copy=40,publication=20,native_finish=10,publisher_return=30))
        self.assertEqual(sum(w.values()),479);self.assertTrue(q['prefix_only']);self.assertFalse(q['full_acceptance'])

    def test_missing_mixed_stale_corrupt_or_backward_records_are_not_evidence(self):
        raw=fixture()
        bad=[raw.replace(b'ticket=10 ',b'ticket=99 ',1),raw.replace(b'read=0 ',b'read=-3 ',1),
            raw.replace(b'copied_us=1520',b'copied_us=1500',1),raw.replace(b'selected_us=1300',b'selected_us=1700',1),
            raw.replace(b'flags=15',b'flags=7',1),raw.replace(b'source_generation=19',b'source_generation=18',1),
            raw.replace(b'samples=4',b'samples=3',1),raw.replace(b'omitted=5',b'omitted=4',1),
            raw+raw.splitlines(keepends=True)[1],b''.join(x for x in raw.splitlines(keepends=True) if not x.startswith(b'[AUDIOPCM] TX_ACCEPT ')),
            raw.replace(b'irq=0',b'irq=1',1)]
        for data in bad:
            with self.subTest(data=data[:160]):self.assertFalse(tx_accept_prefix_observation(data,7,19,1)['observation_pass'])
        self.assertFalse(tx_accept_prefix_observation(raw,8,19,1)['observation_pass'])
        self.assertFalse(tx_accept_prefix_observation(raw,7,20,1)['observation_pass'])

    def test_explicit_revision_legacy_absence_and_pairing(self):
        self.assertTrue(tx_accept_prefix_observation(b'',7,19,0)['observation_pass'])
        self.assertFalse(tx_accept_prefix_observation(fixture(),7,19,0)['observation_pass'])
        self.assertFalse(tx_accept_prefix_observation(b'',7,19,1)['observation_pass'])
        a=dict(restart_build(1),pcm_tx_accept_frontier_version=1);b=dict(restart_build(2),pcm_tx_accept_frontier_version=1)
        self.assertEqual(periodic_body_profile(a)['accept_frontier_version'],1)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        for value in (True,'1',2):
            with self.subTest(value=value),self.assertRaises(ValueError):periodic_body_profile(dict(a,pcm_tx_accept_frontier_version=value))
        with self.assertRaises(ValueError):periodic_body_profile(dict(a,pcm_tx_native_frontier_version=0))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':restart_build(2)})
        with self.assertRaises(ValueError):tx_accept_prefix_observation(fixture(),7,19,True)
