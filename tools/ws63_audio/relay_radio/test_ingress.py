"""Synthetic INGRESS lines on the old sealed RESERVE reader's two-START inputs."""
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import pair_counts as pc
import pair_delivery as pair
import ingress as rx


FIFO = (b'[AUDIOPCM] RX_FIFO_WAIT version=1 parent=1 slot=%d stream=%d epoch=%d n=%d err=0 ov=0 '
        b'max_us=%d bins=%d,1,1,1,%d,%d active=1,%d unknown=1 peak=%s irq=0\r\n')
EDGE = (b'[AUDIOPCM] RX_CHECKPOINT version=1 parent=1 slot=%d edge=%d checks=23 empty=%d held=1 play=1 invalid=0 '
        b'ready=%d runs=%d accepted=%d late=0 errors=0 saturated=0 budget=1 irq=0\r\n')
PUBLIC = (b'[AUDIOPCM] RESERVED_RX version=1 parent=1 due=8 advanced=7 late=1 saturated=0 scope=held-passes-after-llcp irq=0\r\n'
          + b''.join(EDGE % (i,e,21-n,n,n,k) for i,e,n,k in
                     [(0,0,7,5),(0,1,0,0),(0,2,0,0),(1,0,0,0),(1,1,1,1),(1,2,1,1)]))


def fixture(data, s):
    g = s == '23121305'
    first = ((253,4028,247,1,2,1,b'24,2,215,216') if g else (259,2388,253,3,0,3,b'33,2,546,547'))
    second = 277 if g else 272
    fifo = FIFO % (0,1,1,*first) + FIFO % (1,2,2,second,3000,second-5,1,1,0,b'67,3,1200,1200')
    data = data.replace(b'[AUDIOPCM] TX_STARTUP_SCOPE',fifo+b'[AUDIOPCM] TX_STARTUP_SCOPE')
    def notify(m):
        return (m[0]+b'[AUDIOPCM] R1_RX_NOTICE '+m[1]+
                b' stage_version=1 notify_stage=5 notify_age_us=12 irq=0\r\n')
    data = re.sub(rb'^\[AUDIOPCM\] R1_RX_WAKE (version=.*? notify_post=\d+) .*\n',notify,data,flags=re.M)
    return re.sub(rb'^\[AUDIOPCM\] RX_AFTER_LLCP .*\n',lambda m:m[0]+PUBLIC,data,flags=re.M)


class TestIngress(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        result,_,builds,raw,_ = pair.load('control-relay-reserve-g305-20261229-r1',
            'deea9827f148662fee2a90df3bfe6ab9e3015cad710d6320ef35521b183f2c83','23121305',
            ('067f5288e864712f52c5a66179cbf7400b14ace91694c157517d61e2a5abf8ad',
             'a51a9720b850582c96a9a1d793cee4016f7f5d7ad7b4bf0297a688730c67d3fb'),memory_prefix=True)
        cls.samples = {}
        for serial,data in raw.items():
            b = result['boards'][serial]
            m = dict(builds[serial], files={**builds[serial]['files'],
                     'source/platform/ws63_service_channel.c':{'sha256':rx.PRODUCER}})
            cls.samples[serial] = (fixture(data,serial),b,m,data,builds[serial])

    def test_legacy_and_two_segments(self):
        for s,(data,b,m,old,build) in self.samples.items():
            self.assertIsNone(rx.audit(old,b,build))
            with self.assertRaises(ValueError):rx.audit(old,b,m)
            with self.assertRaises(ValueError):rx.audit(data,b,build)
            out = rx.audit(data,b,m)
            a,z = out['streams']
            self.assertFalse(out['full_acceptance'])
            self.assertEqual(out['total'],sum(out['bins']))
            self.assertEqual((a['n'],z['n']),(253,277) if s=='23121305' else (259,272))
            self.assertFalse(a['no_unknown_route'])
            self.assertEqual(a['active'][1],len(a['notices']))
            self.assertEqual(out['lifetime']['before_public']['accepted'],5)

    def test_reuse_retirement_without_repairing_it(self):
        for s,(data,b,m,old,build) in self.samples.items():
            policy = m['pcm_service_timing_policy']
            baseline = pc.local(old,b,build,policy)
            patched = pc.local(data,b,m,policy)
            out = patched.pop('ingress')
            self.assertEqual(baseline,patched)
            self.assertEqual(out,rx.audit(data,b,m))
            self.assertEqual(out['admission_omitted'],sum(x['admission_omitted'] for x in out['streams']))
            self.assertEqual(out['streams'][1]['stage_observed'],0)
            if s=='23121305':
                self.assertEqual(patched['strict_board_rejection'],'RX assembler archive cancelled')

    def test_window_turn_and_unknown_publishers(self):
        from queue_slack import PRODUCERS, TIMED_PRODUCERS
        _,b,_,old,m = self.samples['23121305']
        channel = PRODUCERS[1][0]  # WINDOW and TURN share the channel, not the whole publisher.
        self.assertTrue(any(p[0]==channel for p in TIMED_PRODUCERS))
        key = 'source/platform/ws63_service_channel.c'
        legacy = dict(m,files={key:{'sha256':channel}})
        self.assertIsNone(rx.audit(old+PUBLIC.splitlines(keepends=True)[0],b,legacy))
        for tag in (b'RX_FIFO_WAIT',b'R1_RX_NOTICE',b'RX_CHECKPOINT'):
            with self.assertRaises(ValueError):rx.audit(old+tag,b,legacy)
        with self.assertRaises(ValueError):rx.audit(old,b,dict(m,files={key:{'sha256':'0'*64}}))

    def test_bucket_edges_and_peak_capacity(self):
        for high,slot in zip((0,249,250,499,500,999,1000,1999,2000,2999,3000),
                             (0,0,1,1,2,2,3,3,4,4,5),strict=True):
            row = dict(n=1, err=0, ov=0, max_us=high, bins=[int(k==slot) for k in range(6)],
                       active=[1,0],unknown=0,peak=[0,2,4,4])
            rx.population(row,[])
            with self.assertRaises(ValueError):
                rx.population(row,[dict(wait_us=high,route_class='same',raw=[1,2,4,4])])

    def test_route_tokens_and_unknown(self):
        w = dict(valid=1,route=2,state=5,notify_post=3,notify_token=6,take_post=3,take_token=6,cancelled=0)
        self.assertEqual(rx.route(w),'same')
        self.assertEqual(rx.route(dict(w,take_post=4,take_token=7)),'cross')
        self.assertEqual(rx.route(dict(w,route=3,state=1)),'queued_or_write')
        for bad in (dict(valid=0),dict(cancelled=1),dict(state=7),dict(take_token=7),dict(take_post=4),
                    dict(route=5),dict(route=1),dict(notify_post=0)):
            self.assertEqual(rx.route(dict(w,**bad)),'unknown')

    def test_epoch_and_stage_are_distinct(self):
        data,b,m,_,_ = self.samples['23121305']
        from service_timing_evidence import periodic_body_rx_wake_observation
        wake = periodic_body_rx_wake_observation(data,m,1,2,1,b['role'])
        self.assertTrue(wake['observation_pass'])
        r = b['timing']['retained_rx_chain']
        c = r['rows'][0]
        receipt = dict(c['record'],generation=2,epoch=2,native_rx_epoch=2)
        wake['entry_irq']['rows'][0]['record'].update(generation=2,epoch=2)
        wake['rows'][0]['receipt'].update(generation=2,epoch=2)
        t = dict(b['timing'],retained_entry_irq=wake['entry_irq'],
                 retained_rx_chain=dict(r,rows=[dict(c,record=receipt)]))
        data = data.replace(b'R1_RX_NOTICE version=1 slot=2 parent=1 generation=1 epoch=1',
                            b'R1_RX_NOTICE version=1 slot=2 parent=1 generation=2 epoch=2')
        a = {2:r['native_archives'][1]}
        self.assertEqual(rx.notices(data,m,t,wake,a)[0]['epoch'],2)
        data = data.replace(b'notify_stage=5 notify_age_us=12',b'notify_stage=0 notify_age_us=0')
        self.assertIsNone(rx.notices(data,m,t,wake,a)[0]['stage_begin_us'])
        with self.assertRaises(ValueError):rx.notices(data,m,t,wake,{2:dict(a[2],rx_epoch=1)})
        # A sparse prefix can have no admissions. Never infer their stages.
        timing = dict(t,retained_rx_chain=dict(r,rows=[]),retained_entry_irq={'rows':[]})
        empty = dict(wake,captured=0,rows=[],entry_irq=timing['retained_entry_irq'])
        with self.assertRaises(ValueError):rx.notices(data,m,timing,empty,a)
        no_notice = re.sub(rb'^.*R1_RX_NOTICE .*\n',b'',data,flags=re.M)
        self.assertEqual(rx.notices(no_notice,m,timing,empty,a),[])

    def test_reject_bad_records(self):
        data,b,m,_,_ = self.samples['23121305']
        for a,z in ((b'n=277 err=',b'n=530 err='),(b'slot=1 stream=2 epoch=2',b'slot=1 stream=2 epoch=1'),
                    (b'err=0 ov=0',b'err=1 ov=0'),(b'ov=0 max',b'ov=1 max'),
                    (b'max_us=3000 bins=',b'max_us=2999 bins='),(b'bins=247,1,1,1,1,2',b'bins=247,1,1,1,1,1'),
                    (b'active=1,1 unknown=1',b'active=1,0 unknown=1'),(b'peak=67,3',b'peak=67,6'),
                    (b'unknown=1 peak=67,3',b'unknown=0 peak=67,0'),(b'accepted=5 late=0 errors=',b'accepted=8 late=0 errors='),
                    (b'late=1 saturated=0 scope=held',b'late=8 saturated=0 scope=held'),
                    (b'peak=67,3,1200,1200',b'peak=67,3,1201,1200'),
                    (b'unknown=1 peak=67',b'unknown=4294967296 peak=67'),
                    (b'accepted=5 late=0 errors=0 saturated=0',b'accepted=5 late=0 errors=0 saturated=1'),
                    (b'parent=1 slot=0 stream=1 epoch=',b'parent=2 slot=0 stream=1 epoch='),
                    (b'slot=1 edge=2',b'slot=1 edge=1'),(b'slot=0 edge=0',b'slot=1 edge=0'),
                    (b'accepted=5 late=0',b'accepted=5 late=3'),
                    (b'RX_CHECKPOINT version=1 parent=1',b'RX_CHECKPOINT version=1 parent=2'),
                    (b'notify_stage=5',b'notify_stage=23'),(b'notify_age_us=12',b'notify_age_us=1'),
                    (b'notify_age_us=12',b'notify_age_us=4000'),(b'notify_stage=5',b'notify_stage=0'),
                    (b'RX_FIFO_WAIT version=1',b'RX_FIFO_WAIT version=2'),(b'RX_CHECKPOINT',b'MISSING'),
                    (b'R1_RX_NOTICE',b'MISSING'),(b'RX_FIFO_WAIT',b'RX_FIFO_WAIT RX_FIFO_WAIT'),
                    (b'checks=23 empty=14',b'checks=23 empty=13'),(b'budget=1 irq=0',b'budget=2 irq=0'),
                    (b'R1_RX_NOTICE version=1',b'R1_RX_NOTICE version=1 R1_RX_NOTICE'),
                    (b'stage_version=1 notify_stage=5',b'stage_version=2 notify_stage=5'),
                    (b'R1_RX_NOTICE version=1 slot=2',b'R1_RX_NOTICE version=1 slot=3')):
            with self.subTest(a=a,z=z):
                self.assertIn(a,data)
                with self.assertRaises(ValueError):rx.audit(data.replace(a,z,1),b,m)


if __name__ == '__main__':
    unittest.main()
